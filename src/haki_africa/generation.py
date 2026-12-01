"""Seeded conditional tabular simulation and data validation."""

import random
from collections import Counter
from statistics import mean

from .specs import Beta, Categorical, Normal, canonical_hash


def _rng(*parts):
    return random.Random(int(canonical_hash(parts), 16))


def _draw(rng, distribution):
    if isinstance(distribution, Normal):
        value = round(rng.gauss(distribution.mean, distribution.sd), distribution.decimals)
        return min(distribution.maximum, max(distribution.minimum, value))
    if isinstance(distribution, Beta):
        return round(rng.betavariate(distribution.alpha, distribution.beta), distribution.decimals)
    categories = sorted(distribution.probabilities)
    weights = [distribution.probabilities[category] for category in categories]
    return rng.choices(categories, weights=weights)[0]


def _feature_summary(values, distribution):
    if isinstance(distribution, Categorical):
        return {"counts": dict(sorted(Counter(values).items()))}
    return {
        "mean": mean(values) if values else None,
        "minimum": min(values, default=None),
        "maximum": max(values, default=None),
    }


def generate_cohort(card, counts, *, cohort_id, role, seed):
    """Generate a cohort and audit its achieved counts and within-cell feature summaries."""
    feature_names = sorted(card.features)
    rows = []
    report = {}
    for group, targets in sorted(counts.items()):
        report[group] = {}
        for label, target in sorted(targets.items()):
            cell = []
            prefix = canonical_hash((card.scenario_id, card.scenario_version, cohort_id, role, seed, group, label))
            for index in range(target):
                cell.append({
                    "row_id": f"{prefix}-{index}",
                    card.audit_attribute: group,
                    card.outcome: int(label),
                })
            summaries = {}
            for name in feature_names:
                feature = card.features[name]
                distribution = feature.by_group.get(group, {}).get(label, feature.by_label[label])
                # Paired training arms share the same stream for each feature within a cell.
                rng = _rng(card.scenario_id, card.scenario_version, role, seed, group, label, name)
                values = [_draw(rng, distribution) for _ in cell]
                for row, value in zip(cell, values):
                    row[name] = value
                summaries[name] = _feature_summary(values, distribution)
            report[group][label] = {"requested": target, "achieved": len(cell), "features": summaries}
            rows.extend(cell)
    _rng(card.scenario_id, card.scenario_version, role, seed, "shuffle").shuffle(rows)
    return rows, {"rows": len(rows), "fingerprint": canonical_hash(rows), "cells": report}
