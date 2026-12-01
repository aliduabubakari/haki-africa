"""Fit preprocessing and postprocessing on their own splits and assess shared test cases."""

import math
import random
from collections import Counter, defaultdict
from statistics import mean

from .methods import METHODS, ineligibility
from .specs import Categorical


def _rate(numerator, denominator):
    return numerator / denominator if denominator else None


def confusion_summary(labels, decisions):
    counts = Counter(zip(labels, decisions))
    tn, fp, fn, tp = (counts[pair] for pair in ((0, 0), (0, 1), (1, 0), (1, 1)))
    total = tn + fp + fn + tp
    return {
        "rows": total, "positives": tp + fn, "negatives": tn + fp,
        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        "selection_rate": _rate(tp + fp, total),
        "true_positive_rate": _rate(tp, tp + fn),
        "false_negative_rate": _rate(fn, tp + fn),
        "false_positive_rate": _rate(fp, tn + fp),
        "precision": _rate(tp, tp + fp),
    }


def _group_weights(groups, labels):
    group_counts = Counter(groups)
    label_counts = Counter(labels)
    cells = Counter(zip(groups, labels))
    size = len(labels)
    # Weight each observed joint cell toward P(group) P(label) in training.
    return [group_counts[group] * label_counts[label] / (size * cells[group, label])
            for group, label in zip(groups, labels)]


def resample_joint(rows, group_key, label_key, seed):
    """Approximate group-label independence while preserving both observed totals exactly."""
    cells = defaultdict(list)
    for row in rows:
        cells[row[group_key], row[label_key]].append(row)
    groups = sorted({group for group, _ in cells})
    group_sizes = {group: len(cells[group, 0]) + len(cells[group, 1]) for group in groups}
    positives = sum(len(cells[group, 1]) for group in groups)
    allocations = {group: divmod(group_sizes[group] * positives, len(rows)) for group in groups}
    targets = {group: pair[0] for group, pair in allocations.items()}
    ranked = sorted(groups, key=lambda group: (-allocations[group][1], group))
    for group in ranked[:positives - sum(targets.values())]:
        targets[group] += 1
    rng = random.Random(seed)
    sampled = []
    for group in groups:
        for label, count in ((0, group_sizes[group] - targets[group]), (1, targets[group])):
            source = cells[group, label]
            sampled.extend(rng.sample(source, count) if count <= len(source) else rng.choices(source, k=count))
    rng.shuffle(sampled)
    return sampled


def check_evaluation_support(spec):
    """Reject designs that cannot fit or tune the requested comparisons."""
    cohorts = [("reference_test", spec.reference_cohorts.test)]
    if spec.threshold_policy == "max_balanced_accuracy":
        cohorts.append(("reference_validation", spec.reference_cohorts.validation))
    for name, counts in cohorts:
        if not all(sum(c[label] for c in counts.values()) for label in ("0", "1")):
            raise ValueError(f"{name} requires both outcome labels to run model comparisons")
    for method in spec.model_comparisons:
        blocker = ineligibility(method.mitigation, training_arms=spec.training_arms,
                                validation=spec.reference_cohorts.validation,
                                group_at_prediction=spec.group_at_prediction)
        if blocker:
            raise ValueError(blocker)


def fairness_differences(groups):
    """Calculate unsigned max-minus-min group gaps and keep unsupported gaps null."""
    def difference(metric):
        rates = [row[metric] for row in groups.values()]
        return max(rates) - min(rates) if rates and None not in rates else None

    selection, tpr, fpr = (difference(metric) for metric in
                           ("selection_rate", "true_positive_rate", "false_positive_rate"))
    return {
        "demographic_parity_difference": selection,
        "equal_opportunity_difference": tpr,
        "false_positive_rate_difference": fpr,
        "equalized_odds_difference": max(tpr, fpr) if tpr is not None and fpr is not None else None,
    }


def _fairlearn_decisions(model, constraint, validation, validation_labels, validation_groups,
                         test, test_groups, seed):
    try:
        from fairlearn.postprocessing import ThresholdOptimizer
    except ModuleNotFoundError as exc:
        raise ValueError("Install Haki Africa with the 'fairness' extra for threshold optimization") from exc
    policy = ThresholdOptimizer(
        estimator=model, constraints=constraint, objective="balanced_accuracy_score",
        prefit=True, predict_method="predict_proba",
    )
    policy.fit(validation, validation_labels, sensitive_features=validation_groups)
    return policy.predict(test, sensitive_features=test_groups, random_state=seed)


def evaluate(spec, card, training, validation, test, mitigation, estimator, seed=None):
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import average_precision_score, balanced_accuracy_score, roc_curve
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler
    except ModuleNotFoundError as exc:
        raise ValueError("Install Haki Africa with the 'ml' extra to run model comparisons") from exc

    features = spec.prediction_features
    categorical = [i for i, name in enumerate(features)
                   if isinstance(card.features[name].by_label["0"], Categorical)]
    numeric = [i for i in range(len(features)) if i not in categorical]

    def predictors(rows):
        # Dict records let name-based selectors preserve numeric dtypes in mixed tables.
        import numpy as np

        matrix = np.empty((len(rows), len(features)), dtype=object)
        for index, row in enumerate(rows):
            matrix[index] = [row[name] for name in features]
        return matrix

    seed = spec.seed_roles.estimator if seed is None else seed
    method = METHODS[mitigation]
    if mitigation == "group_label_resampling":
        training = resample_joint(training, card.audit_attribute, card.outcome, seed)
    train_labels = [r[card.outcome] for r in training]
    fit_args = {}
    if mitigation == "group_label_reweighting":
        fit_args["model__sample_weight"] = _group_weights(
            [r[card.audit_attribute] for r in training], train_labels
        )
    preprocessor = ColumnTransformer([
        ("numeric", StandardScaler(), numeric),
        ("categorical", OneHotEncoder(handle_unknown="ignore"), categorical),
    ])
    if estimator == "random_forest":
        classifier = RandomForestClassifier(n_estimators=80, min_samples_leaf=5,
                                            random_state=spec.seed_roles.estimator, n_jobs=1)
    else:
        classifier = LogisticRegression(max_iter=1000, random_state=spec.seed_roles.estimator)
    pipeline = Pipeline([("features", preprocessor), ("model", classifier)])
    pipeline.fit(predictors(training), train_labels, **fit_args)
    threshold = None
    test_matrix = predictors(test)
    scores = pipeline.predict_proba(test_matrix)[:, 1]
    if method.constraint:
        decisions = _fairlearn_decisions(
            pipeline, method.constraint,
            predictors(validation), [r[card.outcome] for r in validation],
            [r[card.audit_attribute] for r in validation],
            test_matrix, [r[card.audit_attribute] for r in test], seed,
        )
        policy_name = "fairlearn_threshold_optimizer"
    else:
        threshold = 0.5
        if spec.threshold_policy == "max_balanced_accuracy":
            validation_scores = pipeline.predict_proba(predictors(validation))[:, 1]
            fpr, tpr, thresholds = roc_curve([row[card.outcome] for row in validation], validation_scores)
            threshold = float(max((t - f, v) for f, t, v in zip(fpr, tpr, thresholds) if math.isfinite(v))[1])
        decisions = [int(score >= threshold) for score in scores]
        policy_name = spec.threshold_policy

    labels = [row[card.outcome] for row in test]
    groups = {}
    for group in spec.group_order:
        positions = [i for i, row in enumerate(test) if row[card.audit_attribute] == group]
        groups[group] = confusion_summary([labels[i] for i in positions], [decisions[i] for i in positions])

    reference = spec.reference_group_for_signed_gaps
    gaps = {}
    for group, values in groups.items():
        if group == reference:
            continue
        gaps[group] = {
            metric: (values[metric] - groups[reference][metric]
                     if values[metric] is not None and groups[reference][metric] is not None else None)
            for metric in ("selection_rate", "true_positive_rate", "false_positive_rate")
        }

    return {
        "threshold": threshold,
        "threshold_policy": policy_name,
        "mitigation_stage": method.stage,
        "validation_constraint": method.constraint,
        "uses_group_at_prediction": method.constraint is not None,
        "decision_random_seed": seed if method.constraint else None,
        "average_precision_score_basis": "base_model_scores",
        "fairness_differences": fairness_differences(groups),
        "fit_cell_counts": {
            group: {str(label): sum(r[card.audit_attribute] == group and r[card.outcome] == label
                                   for r in training) for label in (0, 1)}
            for group in spec.group_order
        },
        "overall": {
            **confusion_summary(labels, decisions),
            "balanced_accuracy": float(balanced_accuracy_score(labels, decisions)),
            "average_precision": float(average_precision_score(labels, scores)),
            "positive_prevalence": mean(labels),
        },
        "by_group": groups,
        "signed_gaps_reference_group": reference,
        "signed_gaps": gaps,
        "support_warnings": [
            f"{group}: {value['positives']} positive and {value['negatives']} negative test outcomes"
            for group, value in groups.items() if min(value["positives"], value["negatives"]) < 25
        ],
        "undefined_rate_reason": "null indicates no cases in that rate's denominator",
    }
