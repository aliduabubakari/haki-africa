"""Regression tests for durable claims, recovery, and artifact publication."""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from haki_africa.backend.api import create_app
from haki_africa.backend.config import Settings
from haki_africa.backend.jobs import LEASE_SECONDS, MAX_PENDING, JobStore, QueueFull


class BackendTests(unittest.TestCase):
    def test_expired_claim_is_recovered_and_old_worker_cannot_commit(self):
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / "jobs.sqlite3"
            api = JobStore(database)
            job_id = api.submit("simulation", {"example": True})
            now = time.time()
            first = api.claim(now)
            restarted = JobStore(database)
            self.assertIsNone(restarted.claim(now + LEASE_SECONDS / 2))
            second = restarted.claim(now + LEASE_SECONDS + 1)
            self.assertEqual(second["id"], job_id)
            self.assertEqual(second["payload"], {"example": True})
            self.assertNotEqual(first["token"], second["token"])
            self.assertFalse(api.finish(job_id, first["token"], artifacts={"old": "discard"}))
            self.assertTrue(restarted.finish(job_id, second["token"], artifacts={"new": "publish"}))
            self.assertEqual(restarted.get(job_id)["artifacts"], {"new": "publish"})
            self.assertEqual(restarted.get(job_id)["attempts"], 2)

    def test_bounded_queue_counts_persistent_work(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "jobs.sqlite3"
            queue = JobStore(path)
            for _ in range(MAX_PENDING):
                queue.submit("simulation", {})
            restarted = JobStore(path)
            with self.assertRaises(QueueFull):
                restarted.submit("simulation", {})

    def test_api_restart_preserves_queue_results_and_downloads(self):
        with tempfile.TemporaryDirectory() as work:
            settings = Settings(Path(work))
            with TestClient(create_app(settings), base_url="http://localhost") as client:
                self.assertEqual(client.get("/api/health").json()["storage"], "filesystem")
                result = client.post("/api/runs", json={"rows": 200, "method": "none"})
                self.assertEqual(result.status_code, 202)
                job_id = result.json()["id"]
                self.assertEqual(client.get(f"/api/runs/{job_id}").json()["status"], "queued")
                self.assertEqual(client.get(f"/api/runs/{job_id}/artifacts/metrics").status_code, 404)
            with TestClient(create_app(settings, embedded_worker=True), base_url="http://localhost") as client:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    report = client.get(f"/api/runs/{job_id}").json()
                    if report["status"] in ("complete", "failed"):
                        break
                    time.sleep(0.1)
                self.assertEqual(report["status"], "complete", report)
                self.assertTrue(report["baseline_comparable"])
                self.assertEqual(len(report["results"]["comparisons"]), 1)
            # A fresh API needs neither the previous process nor an embedded worker to serve the results.
            with TestClient(create_app(settings), base_url="http://localhost") as client:
                self.assertEqual(client.get("/api/runs?limit=1").json()["runs"][0]["id"], job_id)
                self.assertEqual(client.get(f"/api/runs/{job_id}").json(), report)
                metrics = client.get(f"/api/runs/{job_id}/artifacts/metrics").content
                self.assertEqual(json.loads(metrics), report["results"])
                self.assertEqual(hashlib.sha256(metrics).hexdigest(), report["artifacts"]["metrics"]["sha256"])
                bundle = client.get(f"/api/runs/{job_id}/artifacts/bundle").content
                with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
                    self.assertIn("datasets/reference_test.csv", archive.namelist())
                    self.assertIn("notebook/experiment.ipynb", archive.namelist())
                    self.assertIn("notebook/replay.py", archive.namelist())
                    dataset = client.get(f"/api/runs/{job_id}/artifacts/dataset-reference_test")
                    self.assertEqual(dataset.content, archive.read("datasets/reference_test.csv"))
                    notebook = client.get(f"/api/runs/{job_id}/artifacts/ipynb")
                    self.assertEqual(notebook.content, archive.read("notebook/experiment.ipynb"))
                replay = Path(work) / "downloaded"
                replay.mkdir()
                for kind in ("script", "experiment", "scenario"):
                    fetched = client.get(f"/api/runs/{job_id}/artifacts/{kind}")
                    self.assertEqual(fetched.status_code, 200)
                    (replay / report["artifacts"][kind]["filename"]).write_bytes(fetched.content)
                subprocess.run([sys.executable, str(replay / "replay.py"), "--output", str(replay / "out")],
                               check=True, cwd=Path(work))
                self.assertEqual((replay / "out/model-results.json").read_bytes(), metrics)
                self.assertEqual(client.get(f"/api/runs/{job_id}/artifacts/unknown").status_code, 404)
