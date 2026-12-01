"""HTTP API and the bundled local Playground shell."""

import json
import logging
from contextlib import asynccontextmanager
from importlib.metadata import version
from importlib.resources import files
from importlib.util import find_spec
from threading import Event, Thread
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..evaluation import check_evaluation_support
from ..models import DEFAULT_ESTIMATOR, model_options
from ..specs import Scenario
from .config import Settings, file_digest
from .designs import Design, ObservedDesign, cell_targets, design_spec, method_selection
from .jobs import JobStore, QueueFull
from .profiles import observed_profile, simulation_profile
from .storage import make_store, read_json, run_prefix
from .worker import serve_jobs


log = logging.getLogger(__name__)
RESOURCES = files("haki_africa.playground")
BASELINE = RESOURCES.joinpath("baseline")
ASSETS = {"style.css": "text/css", "app.js": "text/javascript"}
LEGACY_DOWNLOADS = {
    "simulation": {"metrics": "model-results.json", "audit": "generation-report.json",
                   "manifest": "manifest.json", "notebook": "notebook.zip"},
    "observed": {"metrics": "observed-results.json", "notebook": "observed-experiment.ipynb"},
}


def observed_view(candidate):
    if candidate.get("row_origin") != "observed_survey" or "comparisons" not in candidate:
        raise ValueError("Provide an aggregate observed report from haki-africa observe")
    result = {key: candidate[key] for key in ("row_origin", "outcome", "cohort", "protocol", "interpretation")}
    result["estimator"] = candidate.get("estimator", DEFAULT_ESTIMATOR)
    keys = ("method", "added_row_origin", "overall", "by_group", "signed_gaps_male_minus_female", "by_attribute")
    result["comparisons"] = [{key: row[key] for key in keys if key in row} for row in candidate["comparisons"]]
    if "source" in candidate:
        result["source"] = {key: candidate["source"][key] for key in ("id", "url", "sha256") if key in candidate["source"]}
    if context := candidate.get("household_context"):
        result["household_context"] = {
            **{key: context[key] for key in ("source", "join", "fields", "timing")},
            "comparisons": [{key: row[key] for key in keys if key in row} for row in context["comparisons"]],
        }
    return result


def create_app(settings=None, *, embedded_worker=False):
    """Build the API. Docker uses a separate worker; local Playground can embed one."""
    settings = settings or Settings.from_env()
    jobs = JobStore(settings.state / "jobs.sqlite3")
    store = make_store(settings)
    historical = json.loads(BASELINE.joinpath("model-results.json").read_text(encoding="utf-8"))
    baseline_fingerprint = json.loads(BASELINE.joinpath("manifest.json").read_text(
        encoding="utf-8"))["reference_fingerprints"]["test"]
    card = Scenario.model_validate_json(BASELINE.joinpath("scenario.json").read_text(encoding="utf-8"))
    template = json.loads(BASELINE.joinpath("experiment.json").read_text(encoding="utf-8"))
    observed = observed_view(json.loads(settings.observed_report.read_text(encoding="utf-8"))) if settings.observed_report else None

    @asynccontextmanager
    async def lifecycle(_app):
        if not embedded_worker:
            yield
            return
        stop = Event()
        worker = Thread(target=serve_jobs, args=(settings, jobs, store, stop), daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join(timeout=10)

    app = FastAPI(title="Haki Africa Backend", version=version("haki-africa"), lifespan=lifecycle)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.get("/", include_in_schema=False)
    def home():
        return Response(RESOURCES.joinpath("index.html").read_text(encoding="utf-8"), media_type="text/html")

    @app.get("/assets/{name}", include_in_schema=False)
    def assets(name: str):
        if name not in ASSETS:
            raise HTTPException(404)
        return Response(RESOURCES.joinpath(name).read_text(encoding="utf-8"), media_type=ASSETS[name])

    @app.get("/api/health")
    def health():
        try:
            jobs.ping()
            if not store.ready():
                raise OSError("storage not ready")
        except Exception as exc:
            log.warning("Backend readiness check failed: %s", type(exc).__name__)
            raise HTTPException(503, detail="Run store is unavailable") from exc
        return {"status": "ok", "storage": store.name, "version": app.version}

    @app.get("/api/context")
    def context():
        return {
            "scenario": card.model_dump(mode="json"), "baseline": historical,
            "baseline_test_fingerprint": baseline_fingerprint,
            "observed": observed, "observed_run_enabled": settings.observed_source is not None,
            "observed_household_enabled": settings.observed_household is not None,
            "models": model_options(),
            "observed_ctgan_enabled": find_spec("ctgan") is not None and find_spec("torch") is not None,
        }

    @app.post("/api/preview")
    def preview(design: Design):
        cells = cell_targets(design)
        return {"cells": cells, "methods": method_selection(design, cells, template),
                "profile": simulation_profile(card, cells, template)}

    @app.post("/api/datasets/simulated")
    def simulated_dataset(design: Design):
        return simulation_profile(card, cell_targets(design), template, detailed=True)

    @app.get("/api/datasets/mics-jhs1")
    def mics_jhs1():
        try:
            return JSONResponse(observed_profile(settings.observed_source, settings.observed_household),
                                headers={"Cache-Control": "private, no-store"})
        except (OSError, ValueError, ImportError) as exc:
            log.warning("Could not profile Ghana MICS JHS 1: %s", type(exc).__name__)
            raise HTTPException(503, detail="Check the configured Ghana MICS file and try again.") from exc

    def submit_job(kind, payload):
        try:
            key = jobs.submit(kind, payload)
        except QueueFull as exc:
            raise HTTPException(429, detail=str(exc)) from exc
        return {"id": key, "status": "queued"}

    @app.post("/api/runs", status_code=202)
    def submit(design: Design):
        try:
            spec = design_spec(design, template)
            check_evaluation_support(spec)
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return submit_job("simulation", {"experiment": spec.model_dump(mode="json"),
                                         "scenario": card.model_dump(mode="json"),
                                         "baseline_test_fingerprint": baseline_fingerprint})

    @app.post("/api/observed-runs", status_code=202)
    def submit_observed(design: ObservedDesign):
        if settings.observed_source is None:
            raise HTTPException(409, detail="Configure a local MICS file to enable observed comparisons")
        household = settings.observed_household if design.household_context else None
        if design.household_context and household is None:
            raise HTTPException(409, detail="Configure the companion Ghana MICS household file to add household context.")
        try:
            digest = file_digest(settings.observed_source)
            household_digest = file_digest(household) if household is not None else None
        except OSError as exc:
            raise HTTPException(503, detail="A configured local MICS file is unavailable.") from exc
        if ((design.profile_sha256 is not None and design.profile_sha256 != digest) or
                (design.household_profile_sha256 is not None and design.household_profile_sha256 != household_digest)):
            raise HTTPException(409, detail="A survey file changed after you explored it. Reopen Explore data and use the updated profile.")
        return submit_job("observed", {
            **design.model_dump(exclude={"profile_sha256", "household_profile_sha256"}),
            "source_sha256": digest, "household_sha256": household_digest,
        })

    @app.get("/api/runs")
    def list_runs(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        return {"runs": jobs.list(limit, offset), "limit": limit, "offset": offset,
                "clearable_simulations": jobs.clearable_simulations()}

    @app.delete("/api/runs/simulated")
    def clear_simulations():
        ids, active = jobs.begin_simulation_cleanup()
        cleared = 0
        pending = 0
        for key in ids:
            try:
                if store.name == "filesystem":
                    directory = (store.root / run_prefix(key)).resolve()
                    if any(path and path.resolve().is_relative_to(directory)
                           for path in (settings.observed_source, settings.observed_report, settings.observed_household)):
                        raise ValueError("Run directory contains a configured observed data file")
                store.delete_run(key)
                cleared += jobs.finish_simulation_cleanup(key)
            except Exception:
                pending += 1
                log.exception("Could not clear simulation run %s", key)
        return {"cleared": cleared, "pending_cleanup": pending, "active_simulations": active}

    def legacy(key):
        directory = settings.state / key
        for kind, names in LEGACY_DOWNLOADS.items():
            if all((directory / filename).is_file() for filename in names.values()):
                return kind, directory, names
        raise HTTPException(404, detail="Run not found")

    @app.get("/api/runs/{run_id}")
    def status(run_id: UUID):
        key = run_id.hex
        record = jobs.get(key)
        if record and record["status"] == "deleting":
            raise HTTPException(404, detail="Run not found")
        try:
            if record is None:
                kind, directory, names = legacy(key)
                old_result = json.loads((directory / names["metrics"]).read_text(encoding="utf-8"))
                response = {"id": key, "kind": kind, "status": "complete",
                            "results": observed_view(old_result) if kind == "observed" else old_result}
                if kind == "simulation":
                    reference = json.loads((directory / names["manifest"]).read_text(encoding="utf-8"))
                    response["baseline_comparable"] = reference["reference_fingerprints"]["test"] == baseline_fingerprint
                return response
            artifacts = record.pop("artifacts")
            metadata = record.pop("metadata")
            if record["status"] == "complete":
                result = read_json(store, artifacts["metrics"])
                record["results"] = observed_view(result) if record["kind"] == "observed" else result
                record["artifacts"] = {
                    kind: {k: v for k, v in artifact.items() if k != "key"}
                    for kind, artifact in artifacts.items()
                }
                record.update(metadata)
            return record
        except HTTPException:
            raise
        except Exception as exc:
            log.exception("Could not load results for job %s", key)
            raise HTTPException(503, detail="Saved artifacts are unavailable") from exc

    @app.get("/api/runs/{run_id}/artifacts/{kind}")
    def artifact(run_id: UUID, kind: str):
        key = run_id.hex
        record = jobs.get(key)
        if record is None:
            _, directory, names = legacy(key)
            if kind not in names:
                raise HTTPException(404)
            return FileResponse(directory / names[kind], filename=names[kind])
        if record["status"] != "complete" or kind not in record["artifacts"]:
            raise HTTPException(404)
        entry = record["artifacts"][kind]
        try:
            stream = store.open(entry["key"])
        except Exception as exc:
            log.exception("Could not open artifact for job %s", key)
            raise HTTPException(503, detail="Saved artifact is unavailable") from exc

        def chunks():
            with stream:
                yield from iter(lambda: stream.read(1024 * 1024), b"")

        return StreamingResponse(
            chunks(), media_type=entry["media_type"],
            headers={"Content-Disposition": f'attachment; filename="{entry["filename"]}"',
                     "Content-Length": str(entry["size"])},
        )

    return app
