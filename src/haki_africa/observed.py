"""Local Ghana MICS loading and leakage-aware assessment on observed outcomes."""

import math
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import average_precision_score, balanced_accuracy_score, roc_curve
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from .backend.config import file_digest
from .evaluation import _group_weights, confusion_summary
from .fitted import fit_generator, sample_fitted
from .mics_audit import SOURCE_ID, SOURCE_URL
from .mics_household import AUDIT_LEVELS, HOUSEHOLD_FIELDS, add_household_context, positive_integer, read_mics_columns
from .models import DEFAULT_ESTIMATOR, Estimator, make_estimator
from .runner import new_output, write_json
from .notebook import observed_notebook
from .replay import observed_script
from .specs import canonical_hash


FEATURES = ("school_age", "residence", "wealth_quintile", "household_head_education")
GROUPS = ("female", "male")
METHODS = ("observed", "reweighted", "resampling", "copula", "ctgan")
MIN_AUDIT_CASES = 5


def load_ghana_mics(path, grades):
    fields = ("HH1", "HH2", "HL1", "HL4", "ED9", "ED15", "ED16A", "ED16B",
              "SCHAGE", "HH6", "WINDEX5", "HELEVEL")
    records = []
    seen = set()
    for values in read_mics_columns(path, fields):
        cluster, household, member, sex, now, before, level, grade, age, area, wealth, head = values
        if not (before == 1 and level == 3 and grade in grades and now in (1, 2) and sex in (1, 2)):
            continue
        if not all(map(positive_integer, (cluster, household, member))):
            raise ValueError("Invalid cluster, household or member key in the selected cohort")
        person = (int(cluster), int(household), int(member))
        if person in seen:
            raise ValueError("Duplicate household-member key in the selected cohort")
        seen.add(person)

        def category(value, allowed):
            return f"{int(value):02}" if value in allowed else "missing"

        records.append({
            "person": person,
            "cluster": person[0],
            "group": "male" if sex == 1 else "female",
            "label": int(now == 2),
            "features": dict(zip(FEATURES, (
                category(age, range(5, 26)), category(area, (1, 2)), category(wealth, range(1, 6)),
                category(head, range(0, 9)),
            ))),
        })
    if not records:
        raise ValueError("No eligible observed records")
    return sorted(records, key=lambda row: row["person"])


def _splits(rows, folds, seed):
    joint = [2 * (row["group"] == "male") + row["label"] for row in rows]
    clusters = [row["cluster"] for row in rows]
    return StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=seed).split(
        np.zeros(len(rows)), joint, clusters
    )


def _count(rows):
    counts = Counter((row["group"], row["label"]) for row in rows)
    return {group: {str(label): counts[group, label] for label in (0, 1)} for group in GROUPS}


def _augment(rows, method, target, seed, epochs, feature_names):
    if method in ("observed", "reweighted"):
        return rows, {}
    counts = _count(rows)
    additions = {group: max(0, math.ceil(target * c["0"] / (1 - target)) - c["1"])
                 for group, c in counts.items()}
    if not any(additions.values()):
        return rows, additions
    generator = fit_generator(method, rows, feature_names, seed=seed, epochs=epochs)
    added, _ = sample_fitted(generator, {(group, 1): count for group, count in additions.items()}, seed=seed)
    return rows + added, additions


def _fit(train, validation, test, method, seed, estimator):
    model = Pipeline([("features", DictVectorizer()), ("model", make_estimator(estimator, seed=seed))])
    labels = [row["label"] for row in train]
    weights = (
        {"model__sample_weight": _group_weights([row["group"] for row in train], labels)}
        if method == "reweighted" else {}
    )
    model.fit([r["features"] for r in train], labels, **weights)
    validation_scores = model.predict_proba([r["features"] for r in validation])[:, 1]
    fpr, tpr, thresholds = roc_curve([r["label"] for r in validation], validation_scores)
    threshold = float(max((t - f, v) for f, t, v in zip(fpr, tpr, thresholds) if math.isfinite(v))[1])
    scores = model.predict_proba([r["features"] for r in test])[:, 1]
    decisions = [int(score >= threshold) for score in scores]
    return threshold, scores, decisions


def _audit(pool, field, levels):
    groups = defaultdict(list)
    for row, label, decision in pool:
        groups[levels.get(row["features"].get(field), "Unknown")].append((label, decision))
    results = {}
    for name in (*levels.values(), "Unknown"):
        records = groups[name]
        if not records:
            continue
        summary = confusion_summary(*zip(*records))
        if summary["positives"] < MIN_AUDIT_CASES:
            for metric in ("true_positive_rate", "false_negative_rate"):
                summary[metric] = None
        if summary["negatives"] < MIN_AUDIT_CASES:
            summary["false_positive_rate"] = None
        results[name] = summary
    return results


def evaluate_observed(rows, *, methods, folds=3, seed=42, target=0.1, epochs=100,
                      estimator: Estimator = DEFAULT_ESTIMATOR, feature_names=FEATURES):
    """Evaluate paired splits; generators see only the fit subset of each fold."""
    if not methods or any(method not in METHODS for method in methods) or len(set(methods)) != len(methods):
        raise ValueError("Select distinct observed benchmark methods")
    if not 2 <= folds <= 10 or not 0 < target <= 0.5 or not 1 <= epochs <= 1000:
        raise ValueError("Use 2–10 folds, a target above 0 and at most 0.5, and 1–1000 GAN epochs")
    run_rows = {method: [] for method in methods}
    observations = {method: [] for method in methods}
    splits = []
    held_out_people = set()

    for fold, (development, holdout) in enumerate(_splits(rows, folds, seed), start=1):
        candidates = [rows[i] for i in development]
        fit_indices, val_indices = next(iter(_splits(candidates, 3, seed + fold)))
        fit = [candidates[i] for i in fit_indices]
        validation = [candidates[i] for i in val_indices]
        test = [rows[i] for i in holdout]
        held_out_ids = {r["person"] for r in test}
        if held_out_people & held_out_ids:
            raise RuntimeError("An observed record entered more than one test fold")
        held_out_people.update(held_out_ids)
        cohorts = {"fit": fit, "validation": validation, "test": test}
        cluster_sets = [{r["cluster"] for r in part} for part in cohorts.values()]
        if len(set.union(*cluster_sets)) != sum(map(len, cluster_sets)):
            raise RuntimeError(f"Fold {fold} does not keep clusters separate")
        for name, part in cohorts.items():
            if len({r["label"] for r in part}) != 2:
                raise ValueError(f"Fold {fold} {name} lacks one outcome class")
        if "reweighted" in methods and any(n == 0 for counts in _count(fit).values() for n in counts.values()):
            raise ValueError(f"Fold {fold} has an empty fit cell for reweighting")
        split = {
            name: {"clusters": len({r["cluster"] for r in part}), "counts": _count(part),
                   "fingerprint": canonical_hash([r["person"] for r in part])}
            for name, part in cohorts.items()
        }
        splits.append({"fold": fold, **split})
        labels = [r["label"] for r in test]
        for method in methods:
            fold_seed = seed + 100 * fold
            training, additions = _augment(fit, method, target, fold_seed, epochs, feature_names)
            threshold, scores, decisions = _fit(training, validation, test, method, fold_seed, estimator)
            run_rows[method].append({
                "fold": fold, "threshold": threshold, "fit_before": _count(fit),
                "fit_after": _count(training), "added_positives_by_group": additions,
                "observed_test_fingerprint": split["test"]["fingerprint"],
                "average_precision": float(average_precision_score(labels, scores)),
                "balanced_accuracy": float(balanced_accuracy_score(labels, decisions)),
            })
            observations[method].extend(zip(test, labels, decisions))

    if len(held_out_people) != len(rows):
        raise RuntimeError("Some observed records were never evaluated")

    comparisons = []
    for method in methods:
        details = run_rows[method]
        pool = observations[method]
        groups = {}
        for group in GROUPS:
            records = [pair for row, *pair in pool if row["group"] == group]
            groups[group] = confusion_summary([r[0] for r in records], [r[1] for r in records])
        gaps = {}
        for metric in ("true_positive_rate", "false_positive_rate", "selection_rate"):
            male, female = (groups[group][metric] for group in ("male", "female"))
            gaps[metric] = male - female if male is not None and female is not None else None
        comparisons.append({
            "method": method,
            "added_row_origin": {
                "resampling": "observed_resampled", "copula": "synthetic_fitted", "ctgan": "synthetic_fitted",
            }.get(method),
            "overall": {metric: mean(r[metric] for r in details)
                        for metric in ("average_precision", "balanced_accuracy")},
            "by_group": groups, "signed_gaps_male_minus_female": gaps, "folds": details,
            "by_attribute": {field: _audit(pool, field, levels) for field, levels in AUDIT_LEVELS.items()},
        })
    return {"splits": splits, "comparisons": comparisons}


def run_observed(source, output, *, grades=(1,), methods=METHODS[:-1], folds=3, seed=42, target=0.1,
                 epochs=100, estimator: Estimator = DEFAULT_ESTIMATOR, household_source=None,
                 source_sha256=None, household_sha256=None):
    path = Path(source)
    household = Path(household_source) if household_source is not None else None
    digest = file_digest(path)
    household_digest = file_digest(household) if household is not None else None
    if source_sha256 is not None and digest != source_sha256:
        raise ValueError("The local MICS household-member file differs from the submitted run.")
    if household_sha256 is not None and household_digest != household_sha256:
        raise ValueError("The local MICS household file differs from the submitted run.")
    rows = load_ghana_mics(path, grades)
    options = dict(methods=methods, folds=folds, seed=seed, target=target, epochs=epochs, estimator=estimator)
    if household is not None:
        enriched_rows, context = add_household_context(rows, household, household_digest)
    report = evaluate_observed(rows, **options)
    if household is not None:
        predictors = (*FEATURES, *(field["key"] for field in HOUSEHOLD_FIELDS))
        enriched = evaluate_observed(enriched_rows, **options, feature_names=predictors)
        if report["splits"] != enriched["splits"]:
            raise RuntimeError("The household-context comparison must use identical survey splits")
        report["household_context"] = {**context, "predictors": list(predictors),
                                       "comparisons": enriched["comparisons"]}
    if file_digest(path) != digest or (household is not None and file_digest(household) != household_digest):
        raise ValueError("A local MICS file changed during the benchmark.")
    report.update({
        "schema_version": 1,
        "source": {"id": SOURCE_ID, "url": SOURCE_URL,
                   "sha256": digest},
        "row_origin": "observed_survey",
        "cohort": {"prior_jhs_grades": list(grades), "counts": _count(rows)},
        "outcome": "Retrospective non-attendance in the current school year by the interview date",
        "predictors": list(FEATURES),
        "estimator": estimator,
        "protocol": {"folds": folds, "seed": seed, "split_group": "survey_cluster", "target_positive_rate": target,
                     "threshold": "maximum balanced accuracy on separate development clusters",
                     "ctgan_epochs": epochs if "ctgan" in methods else None,
                     "metrics": "unweighted; utility averaged equally over folds; group errors pooled out of fold",
                     "min_audit_cases": MIN_AUDIT_CASES},
        "environment": {name: version(name) for name in (
            "haki-africa", "numpy", "scipy", "scikit-learn", "pyreadstat",
            *(("ctgan", "torch") if "ctgan" in methods else ()),
        )},
        "interpretation": [
            "A retrospective classification experiment. Some household predictors were measured at interview.",
            "Group gap estimates depend on the small number of real non-attendance observations.",
            "The counts and model summaries are aggregates. Fitted artifacts and generated microdata remain in memory.",
        ],
    })
    with new_output(output) as destination:
        write_json(destination / "observed-results.json", report)
        replay_options = dict(estimator=estimator, source_sha256=digest, household_sha256=household_digest)
        write_json(destination / "observed-experiment.ipynb",
                   observed_notebook(grades, methods, folds, seed, target, epochs, path.suffix.lower(),
                                     household_extension=household.suffix.lower() if household is not None else None,
                                     **replay_options))
        (destination / "replay.py").write_text(
            observed_script(grades, methods, folds, seed, target, epochs, **replay_options), encoding="utf-8"
        )
    return report
