"""Observed household context from the companion Ghana MICS 2017/18 file."""

import math
from collections import Counter

from .mics_audit import SOURCE_ID


HOUSEHOLD_URL = "https://catalog.ihsn.org/catalog/10022/data-dictionary/F5?file_name=hh.sav"
AUDIT_LEVELS = {
    "residence": {"01": "Urban", "02": "Rural"},
    "wealth_quintile": {"01": "Poorest", "02": "Second", "03": "Middle", "04": "Fourth", "05": "Richest"},
}
HOUSEHOLD_FIELDS = (
    {"key": "household_size", "name": "Household size", "kind": "categorical",
     "description": "How many people live in the household, grouped as 1–3, 4–6, or 7 or more.",
     "source_field": "HH48", "levels": {"small": "1–3 people", "medium": "4–6 people", "large": "7+ people"}},
    {"key": "home_internet", "name": "Internet access at home", "kind": "categorical",
     "description": "Whether the household reported having internet access at home.",
     "source_field": "HC13", "levels": {"yes": "Yes", "no": "No"}},
)


def read_mics_columns(path, fields):
    import pyreadstat

    reader = {".sav": pyreadstat.read_sav, ".dta": pyreadstat.read_dta}.get(path.suffix.lower())
    if reader is None:
        raise ValueError("Use a Ghana MICS .sav or .dta file")
    try:
        _, metadata = reader(path, metadataonly=True, output_format="dict")
    except pyreadstat.ReadstatError as exc:
        raise ValueError("The configured MICS file could not be read") from exc
    names = {col.upper(): col for col in metadata.column_names}
    missing = set(fields) - names.keys()
    if missing:
        raise ValueError(f"Missing Ghana MICS fields: {', '.join(sorted(missing))}")
    try:
        raw, _ = reader(path, usecols=[names[col] for col in fields], output_format="dict")
    except pyreadstat.ReadstatError as exc:
        raise ValueError("The configured MICS file could not be read") from exc
    return zip(*(raw[names[col]] for col in fields))


def positive_integer(value):
    return value is not None and math.isfinite(value) and value > 0 and value == int(value)


def _size_band(size):
    if not positive_integer(size):
        return "missing"
    if size <= 3:
        return "small"
    return "medium" if size <= 6 else "large"


def add_household_context(rows, path, digest):
    """Keep the original cohort and attach only the two documented household fields."""
    keys = ("HH1", "HH2")
    columns = (*keys, "HH6", "WINDEX5", *(field["source_field"] for field in HOUSEHOLD_FIELDS))
    households = {}
    for cluster, household, area, wealth, size, internet in read_mics_columns(path, columns):
        if not (positive_integer(cluster) and positive_integer(household)):
            raise ValueError("Invalid household key in the MICS household file")
        key = (int(cluster), int(household))
        if key in households:
            raise ValueError("Duplicate household key in the MICS household file")
        households[key] = (area, wealth, _size_band(size), {1: "yes", 2: "no"}.get(internet, "missing"))

    missing = Counter({field["key"]: 0 for field in HOUSEHOLD_FIELDS})
    joined = []
    matched = 0
    for row in rows:
        household = households.get(row["person"][:2])
        values = ("missing", "missing")
        if household is not None:
            matched += 1
            area, wealth, *values = household
            for name, value in (("residence", area), ("wealth_quintile", wealth)):
                observed = row["features"].get(name, "missing")
                if observed != "missing" and positive_integer(value) and observed != f"{int(value):02}":
                    raise ValueError("MICS files disagree on shared residence or wealth fields")
        extra = {field["key"]: value for field, value in zip(HOUSEHOLD_FIELDS, values, strict=True)}
        missing.update(key for key, value in extra.items() if value == "missing")
        joined.append({**row, "features": {**row["features"], **extra}})
    if not matched:
        raise ValueError("No cohort households match the MICS household file")
    return joined, {
        "source": {"id": SOURCE_ID, "name": "Ghana MICS 2017/18 household file (hh)",
                   "url": HOUSEHOLD_URL, "sha256": digest, "row_origin": "observed_survey"},
        "join": {"keys": list(keys), "matched": matched, "total": len(rows), "missing": dict(missing)},
        "fields": list(HOUSEHOLD_FIELDS),
        "timing": "Household characteristics were recorded at the survey interview.",
    }
