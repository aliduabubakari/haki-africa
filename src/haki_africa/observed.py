"""Local Ghana MICS loading and leakage-aware assessment on observed outcomes."""

import hashlib
import math
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import mean

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, balanced_accuracy_score, roc_curve
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline

from .evaluation import _group_weights, confusion_summary
from .fitted import fit_generator, sample_fitted
from .runner import new_output, write_json
from .notebook import observed_notebook
from .replay import observed_script
from .specs import canonical_hash


FEATURES = ("school_age", "residence", "wealth_quintile", "household_head_education")
GROUPS = ("female", "male")
METHODS = ("observed", "reweighted", "resampling", "copula", "ctgan")
MICS_URL = "https://microdata.statsghana.gov.gh/index.php/catalog/111"


def load_ghana_mics(path, grades):
    import pyreadstat

    reader = {".sav": pyreadstat.read_sav, ".dta": pyreadstat.read_dta}.get(path.suffix.lower())
    if reader is None:
        raise ValueError("Use the Ghana MICS household-member .sav or .dta file")
    fields = ("HH1", "HH2", "HL1", "HL4", "ED9", "ED15", "ED16A", "ED16B",
              "SCHAGE", "HH6", "WINDEX5", "HELEVEL")
    _, metadata = reader(path, metadataonly=True, output_format="dict")
    names = {col.upper(): col for col in metadata.column_names}
    missing = set(fields) - names.keys()
    if missing:
        raise ValueError(f"Missing Ghana MICS fields: {', '.join(sorted(missing))}")
    raw, _ = reader(path, usecols=[names[col] for col in fields], output_format="dict")
    records = []
    seen = set()
    for values in zip(*(raw[names[col]] for col in fields)):
        cluster, household, member, sex, now, before, level, grade, age, area, wealth, head = values
        if not (before == 1 and level == 3 and grade in grades and now in (1, 2) and sex in (1, 2)):
            continue
        if any(v is None or not math.isfinite(v) or v <= 0 for v in (cluster, household, member)):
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


def _augment(rows, method, target, seed, epochs):
    if method in ("observed", "reweighted"):
        return rows, {}
    counts = _count(rows)
    additions = {group: max(0, math.ceil(target * c["0"] / (1 - target)) - c["1"])
                 for group, c in counts.items()}
    if not any(additions.values()):
        return rows, additions
    generator = fit_generator(method, rows, FEATURES, seed=seed, epochs=epochs)
    added, _ = sample_fitted(generator, {(group, 1): count for group, count in additions.items()}, seed=seed)
    return rows + added, additions


def _fit(train, validation, test, method, seed):
    model = make_pipeline(DictVectorizer(), LogisticRegression(max_iter=1000, random_state=seed))
    labels = [row["label"] for row in train]
    weights = (
        {"logisticregression__sample_weight": _group_weights([row["group"] for row in train], labels)}
        if method == "reweighted" else {}
    )
    model.fit([r["features"] for r in train], labels, **weights)
    validation_scores = model.predict_proba([r["features"] for r in validation])[:, 1]
    fpr, tpr, thresholds = roc_curve([r["label"] for r in validation], validation_scores)
    threshold = float(max((t - f, v) for f, t, v in zip(fpr, tpr, thresholds) if math.isfinite(v))[1])
    scores = model.predict_proba([r["features"] for r in test])[:, 1]
    decisions = [int(score >= threshold) for score in scores]
    return threshold, scores, decisions


def evaluate_observed(rows, *, methods, folds=3, seed=42, target=0.1, epochs=100):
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
            training, additions = _augment(fit, method, target, fold_seed, epochs)
            threshold, scores, decisions = _fit(training, validation, test, method, fold_seed)
            run_rows[method].append({
                "fold": fold, "threshold": threshold, "fit_before": _count(fit),
                "fit_after": _count(training), "added_positives_by_group": additions,
                "observed_test_fingerprint": split["test"]["fingerprint"],
                "average_precision": float(average_precision_score(labels, scores)),
                "balanced_accuracy": float(balanced_accuracy_score(labels, decisions)),
            })
            observations[method].extend(zip((row["group"] for row in test), labels, decisions))

    if len(held_out_people) != len(rows):
        raise RuntimeError("Some observed records were never evaluated")

    comparisons = []
    for method in methods:
        details = run_rows[method]
        pool = observations[method]
        groups = {}
        for group in GROUPS:
            records = [pair for sex, *pair in pool if sex == group]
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
        })
    return {"splits": splits, "comparisons": comparisons}


def run_observed(source, output, *, grades=(1,), methods=METHODS[:-1], folds=3, seed=42, target=0.1, epochs=100):
    path = Path(source)
    rows = load_ghana_mics(path, grades)
    report = evaluate_observed(rows, methods=methods, folds=folds, seed=seed, target=target, epochs=epochs)
    report.update({
        "schema_version": 1,
        "source": {"id": "GHA_2017_MICS_v01_M", "url": MICS_URL,
                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
        "row_origin": "observed_survey",
        "cohort": {"prior_jhs_grades": list(grades), "counts": _count(rows)},
        "outcome": "Retrospective non-attendance in the current school year by the interview date",
        "predictors": list(FEATURES),
        "protocol": {"folds": folds, "seed": seed, "split_group": "survey_cluster", "target_positive_rate": target,
                     "threshold": "maximum balanced accuracy on separate development clusters",
                     "ctgan_epochs": epochs if "ctgan" in methods else None,
                     "metrics": "unweighted; utility averaged equally over folds; group errors pooled out of fold"},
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
        write_json(destination / "observed-experiment.ipynb",
                   observed_notebook(grades, methods, folds, seed, target, epochs, path.suffix.lower()))
        (destination / "replay.py").write_text(
            observed_script(grades, methods, folds, seed, target, epochs), encoding="utf-8"
        )
    return report
