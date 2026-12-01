"""Public entry points for local and hosted clients."""

import csv
import hashlib
import json
import platform
import shutil
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

from .evaluation import check_evaluation_support, evaluate
from .generation import generate_cohort
from .methods import METHODS, advise_methods
from .specs import canonical_hash


@contextmanager
def new_output(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.mkdir()
    try:
        yield path
    except BaseException:
        shutil.rmtree(path)
        raise


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def _write_csv(path, rows, card):
    fields = ["row_id", card.audit_attribute, card.outcome, *sorted(card.features)]
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run_experiment(spec, card, output, *, with_models=True):
    """Persist one reproducible experiment and return its manifest."""
    if with_models:
        check_evaluation_support(spec)

    seeds = spec.seed_roles
    audits = {}
    comparisons = []
    with new_output(output) as destination:
        datasets = destination / "datasets"
        datasets.mkdir()

        def emit(cohort_id, counts, *, role, seed):
            rows, audit = generate_cohort(card, counts, cohort_id=cohort_id, role=role, seed=seed)
            path = datasets / f"{cohort_id}.csv"
            _write_csv(path, rows, card)
            audits[cohort_id] = {
                **audit, "role": role, "seed": seed, "artifact": f"datasets/{path.name}",
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            return rows

        validation = emit("reference_validation", spec.reference_cohorts.validation,
                          role="validation", seed=seeds.reference_validation)
        test = emit("reference_test", spec.reference_cohorts.test, role="test", seed=seeds.reference_test)
        for name, counts in sorted(spec.training_arms.items()):
            for repeat, seed in enumerate(seeds.paired_training_replicates, start=1):
                cohort_id = f"train_{name}_{repeat}"
                training = emit(cohort_id, counts, role="training", seed=seed)
                if with_models:
                    for method in spec.model_comparisons:
                        metrics = evaluate(spec, card, training, validation, test, method.mitigation, method.estimator, seed=seed)
                        comparisons.append({
                            "training_arm": name,
                            "training_cohort": cohort_id,
                            "replicate": repeat,
                            "method": method.model_dump(),
                            "test_fingerprint": audits["reference_test"]["fingerprint"],
                            **metrics,
                        })

        spec_data = spec.model_dump(mode="json")
        card_data = card.model_dump(mode="json")
        write_json(destination / "experiment.json", spec_data)
        write_json(destination / "scenario.json", card_data)
        write_json(destination / "generation-report.json", {"schema_version": 1, "cohorts": audits})
        if with_models:
            write_json(destination / "model-results.json", {
                "schema_version": 1, "evaluation_origin": card.row_origin, "comparisons": comparisons,
            })
        dependencies = ["pydantic", "numpy", "scipy", "scikit-learn"] if with_models else ["pydantic"]
        if with_models and any(METHODS[m.mitigation].constraint for m in spec.model_comparisons):
            dependencies.append("fairlearn")
        manifest = {
            "schema_version": 1,
            "execution": "run" if with_models else "generate",
            "row_origin": card.row_origin,
            "scenario_evidence_level": card.evidence_level,
            "reference_statistics": spec_data["reference_statistics"],
            "scenario": {"id": card.scenario_id, "version": card.scenario_version,
                         "fingerprint": canonical_hash(card_data)},
            "experiment_fingerprint": canonical_hash(spec_data),
            "reference_fingerprints": {
                key: audits[f"reference_{key}"]["fingerprint"] for key in ("validation", "test")
            },
            "seed_roles": seeds.model_dump(),
            "fairness_method_selection": {
                **advise_methods(objective=spec.fairness_objective, training_arms=spec.training_arms,
                                 validation=spec.reference_cohorts.validation,
                                 group_at_prediction=spec.group_at_prediction),
                "group_at_prediction": spec.group_at_prediction,
                "selected": [method.model_dump() for method in spec.model_comparisons],
            },
            "environment": {
                "haki_africa": version("haki-africa"),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "packages": {name: version(name) for name in dependencies},
            },
            "artifacts": {
                path.relative_to(destination).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(destination.rglob("*")) if path.is_file()
            },
        }
        write_json(destination / "manifest.json", manifest)
    return manifest
