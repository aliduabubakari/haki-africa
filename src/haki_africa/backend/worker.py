"""Consume durable jobs. Training and publishing run outside HTTP request handlers."""

import logging
import shutil
import signal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from ..models import DEFAULT_ESTIMATOR
from ..notebook import export_notebook
from ..runner import run_experiment
from ..specs import Experiment, Scenario
from .jobs import LEASE_SECONDS, JobStore
from .storage import make_store, publish


log = logging.getLogger(__name__)
POLL_SECONDS = 0.4


def _process(settings, job, work):
    payload = job["payload"]
    destination = work / "run"
    metadata = {}
    if job["kind"] == "simulation":
        spec = Experiment.model_validate(payload["experiment"])
        scenario = Scenario.model_validate(payload["scenario"])
        manifest = run_experiment(spec, scenario, destination)
        export_notebook(spec, scenario, destination / "notebook")
        notebook = Path(shutil.make_archive(str(work / "notebook"), "zip", destination / "notebook"))
        artifacts = {
            "metrics": destination / "model-results.json", "audit": destination / "generation-report.json",
            "manifest": destination / "manifest.json", "notebook": notebook,
            "script": destination / "notebook/replay.py", "ipynb": destination / "notebook/experiment.ipynb",
            "experiment": destination / "experiment.json", "scenario": destination / "scenario.json",
            **{f"dataset-{path.stem}": path for path in sorted((destination / "datasets").glob("*.csv"))},
        }
        metadata["baseline_comparable"] = (
            manifest["reference_fingerprints"]["test"] == payload["baseline_test_fingerprint"]
        )
    elif job["kind"] == "observed":
        from ..observed import METHODS, run_observed

        source = settings.observed_source
        if source is None:
            raise ValueError("Configure the local MICS household-member file to replay this run.")
        household = settings.observed_household if payload.get("household_context") else None
        if payload.get("household_context") and household is None:
            raise ValueError("Configure the companion MICS household file to replay this run.")
        run_observed(
            source, destination, grades=(1,) if payload["cohort"] == "jhs1" else (1, 2),
            methods=METHODS if payload["ctgan"] else METHODS[:-1],
            target=payload["target_percent"] / 100, epochs=60, estimator=payload.get("estimator", DEFAULT_ESTIMATOR),
            household_source=household, source_sha256=payload["source_sha256"],
            household_sha256=payload.get("household_sha256"),
        )
        artifacts = {"metrics": destination / "observed-results.json",
                     "notebook": destination / "observed-experiment.ipynb",
                     "script": destination / "replay.py"}
    else:
        raise ValueError("Unsupported job kind.")
    # The simulation archive contains its CSVs. The observed archive contains aggregates and replay code.
    artifacts["bundle"] = Path(shutil.make_archive(str(work / "run"), "zip", destination))
    return artifacts, metadata


def execute_job(settings, jobs, store, job):
    stop = Event()

    def heartbeat():
        while not stop.wait(LEASE_SECONDS / 3):
            try:
                if not jobs.renew(job["id"], job["token"]):
                    return
            except Exception:
                log.exception("Could not renew lease for job %s", job["id"])

    lease = Thread(target=heartbeat, daemon=True)
    lease.start()
    try:
        try:
            with TemporaryDirectory(prefix="haki-attempt-") as directory:
                paths, metadata = _process(settings, job, Path(directory))
                if not jobs.renew(job["id"], job["token"]):
                    return
                artifacts = publish(store, job, paths)
            if jobs.finish(job["id"], job["token"], artifacts=artifacts, metadata=metadata):
                log.info("Completed %s job %s", job["kind"], job["id"])
        except (ValueError, ModuleNotFoundError) as exc:
            jobs.finish(job["id"], job["token"], detail=str(exc))
        except Exception:
            log.exception("Job %s failed", job["id"])
            jobs.finish(job["id"], job["token"], detail="The run could not be completed. Check the worker logs.")
    finally:
        stop.set()
        lease.join()


def serve_jobs(settings, jobs, store, stop):
    while not stop.is_set():
        try:
            if store.ready():
                break
        except Exception as exc:
            log.warning("Waiting for artifact storage: %s", type(exc).__name__)
        stop.wait(2)
    while not stop.is_set():
        try:
            job = jobs.claim()
            if job is not None:
                execute_job(settings, jobs, store, job)
                continue
        except Exception:
            log.exception("Worker queue operation failed")
            stop.wait(2)
        stop.wait(POLL_SECONDS)


def run_worker(settings):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    jobs = JobStore(settings.state / "jobs.sqlite3")
    store = make_store(settings)
    log.info("Worker started with %s artifact storage", store.name)
    serve_jobs(settings, jobs, store, stop)
