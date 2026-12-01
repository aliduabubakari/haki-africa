"""Exercise the optional MICS household join, paired results, and replay contract."""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pandas as pd
import pyreadstat

from haki_africa.backend.api import create_app
from haki_africa.backend.config import Settings, file_digest
from haki_africa.observed import run_observed


def write_survey(root):
    members, households = [], []
    for cluster in range(1, 25):
        area = 1 + cluster % 2
        wealth = 1 if cluster <= 22 else 5
        households.append({"HH1": cluster, "HH2": 1, "HH6": area, "windex5": wealth,
                           "HH48": 2 + cluster % 7, "HC13": 9 if cluster == 1 else 1 + cluster % 2})
        for sex in (1, 2):
            for member in range(1, 5):
                members.append({"HH1": cluster, "HH2": 1, "HL1": member + 10 * sex, "HL4": sex,
                                "ED9": 2 if member == 1 else 1, "ED15": 1, "ED16A": 3, "ED16B": 1,
                                "schage": 12 + member % 2, "HH6": area, "windex5": wealth, "helevel": 1,
                                "hhweight": 1})
    member_path, household_path = root / "hl.sav", root / "hh.sav"
    pyreadstat.write_sav(pd.DataFrame(members), member_path)
    pyreadstat.write_sav(pd.DataFrame(households), household_path)
    return member_path, household_path


class HouseholdTests(unittest.TestCase):
    def test_profile_job_and_exports_preserve_the_same_test_cohort(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            member, household = write_survey(root)
            settings = Settings(root / "state", observed_source=member, observed_household=household)
            with TestClient(create_app(settings, embedded_worker=True), base_url="http://localhost") as client:
                profile = client.get("/api/datasets/mics-jhs1").json()
                context = profile["household_context"]
                self.assertEqual(context["join"], {"keys": ["HH1", "HH2"], "matched": 192, "total": 192,
                                                  "missing": {"household_size": 0, "home_internet": 8}})
                self.assertEqual(context["source"]["sha256"], file_digest(household))
                self.assertEqual(context["eda"]["first_records"], [])
                self.assertNotIn("home_internet", profile["eda"]["first_records"][0])
                self.assertEqual(client.post("/api/observed-runs", json={
                    "household_context": True, "household_profile_sha256": "0" * 64,
                }).status_code, 409)
                queued = client.post("/api/observed-runs", json={
                    "household_context": True, "target_percent": 40, "profile_sha256": profile["source"]["sha256"],
                    "household_profile_sha256": context["source"]["sha256"],
                })
                self.assertEqual(queued.status_code, 202)
                run_path = f"/api/runs/{queued.json()['id']}"
                deadline = time.monotonic() + 30
                while True:
                    job = client.get(run_path).json()
                    if job["status"] in ("complete", "failed") or time.monotonic() >= deadline:
                        break
                    time.sleep(.1)
                self.assertEqual(job["status"], "complete", job.get("detail"))
                report = job["results"]
                before, after = report["comparisons"][0], report["household_context"]["comparisons"][0]
                self.assertEqual(before["by_attribute"]["wealth_quintile"]["Richest"]["positives"], 4)
                self.assertIsNone(after["by_attribute"]["wealth_quintile"]["Richest"]["true_positive_rate"])
                self.assertEqual(before["by_attribute"]["residence"]["Urban"]["rows"],
                                 after["by_attribute"]["residence"]["Urban"]["rows"])
                download = client.get(f"{run_path}/artifacts/bundle")
                with ZipFile(io.BytesIO(download.content)) as bundle:
                    self.assertEqual(set(bundle.namelist()), {"observed-results.json", "observed-experiment.ipynb", "replay.py"})
                    full = json.loads(bundle.read("observed-results.json"))
                    for current, enriched in zip(full["comparisons"], full["household_context"]["comparisons"], strict=True):
                        self.assertEqual([fold["observed_test_fingerprint"] for fold in current["folds"]],
                                         [fold["observed_test_fingerprint"] for fold in enriched["folds"]])
                    notebook = json.loads(bundle.read("observed-experiment.ipynb"))
                    self.assertIn(context["source"]["sha256"], notebook["cells"][1]["source"])
                    compile(notebook["cells"][1]["source"], "notebook", "exec")
                    script = bundle.read("replay.py")
                    self.assertIn(b"--household", script)
                    compile(script, "replay.py", "exec")

    def test_unavailable_or_inconsistent_household_source(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            member, household = write_survey(root)
            settings = Settings(root / "state", observed_source=member)
            with TestClient(create_app(settings), base_url="http://localhost") as client:
                self.assertEqual(client.post("/api/observed-runs", json={"household_context": True}).status_code, 409)
                self.assertEqual(client.post("/api/observed-runs", json={}).status_code, 202)
            data, _ = pyreadstat.read_sav(household)
            data.loc[0, "windex5"] = 2
            pyreadstat.write_sav(data, household)
            with self.assertRaisesRegex(ValueError, "files disagree"):
                run_observed(member, root / "invalid", household_source=household)
            self.assertFalse((root / "invalid").exists())
