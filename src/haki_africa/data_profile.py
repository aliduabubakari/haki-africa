"""Profile tabular records using an explicit list of study fields."""

from bisect import bisect_right
from collections import Counter
import math
from statistics import median


def _value(value, kind):
    if kind == "numeric":
        return value if type(value) in (int, float) and math.isfinite(value) else None
    return None if value is None or value == "" else str(value)


def _bins(values, field):
    if field["kind"] == "categorical":
        order = {value: index for index, value in enumerate(field.get("levels", {}))}
        categories = sorted(set(values), key=lambda value: (order.get(value, len(order)), value))
        return [{"value": value} for value in categories], {value: index for index, value in enumerate(categories)}.get

    low, high = min(values), max(values)
    size = 1 if low == high else 8
    edges = [low + (high - low) * index / size for index in range(size)] + [high]
    return [{"lower": a, "upper": b} for a, b in zip(edges, edges[1:])], (
        lambda value: bisect_right(edges[1:-1], value)
    )


def _field_profile(field, rows, group_key, group_counts):
    key = field["key"]
    present = [row for row in rows if row[key] is not None]
    by_group = Counter(row[group_key] for row in present)
    values = [row[key] for row in present]
    bins = []
    summary = None
    if values:
        bins, find_bin = _bins(values, field)
        for part in bins:
            part.update(count=0, by_group=dict.fromkeys(group_counts, 0))
        for row in present:
            part = bins[find_bin(row[key])]
            part["count"] += 1
            if row[group_key] is not None:
                part["by_group"][row[group_key]] += 1
        if field["kind"] == "numeric":
            summary = {"minimum": min(values), "median": median(values), "maximum": max(values)}
    return {
        **field,
        "present": len(values),
        "missing": len(rows) - len(values),
        "distinct": len(set(values)),
        "summary": summary,
        "distribution": bins,
        "groups": {
            group: {"total": total, "present": by_group[group], "missing": total - by_group[group]}
            for group, total in group_counts.items()
        },
    }


def profile_records(rows, fields, *, group_key, preview_limit=5):
    """Return bounded row previews, field counts and distributions on a common scale."""
    projected = [
        {field["key"]: _value(row.get(field["key"]), field["kind"]) for field in fields}
        for row in rows
    ]
    group_counts = Counter(row[group_key] for row in projected if row[group_key] is not None)
    return {
        "row_count": len(projected),
        "rows_with_missing": sum(any(value is None for value in row.values()) for row in projected),
        "first_records": projected[:preview_limit],
        "fields": [_field_profile(field, projected, group_key, group_counts) for field in fields],
    }
