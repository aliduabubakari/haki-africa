"""Audit cohort support in the Ghana MICS 2017/18 household-member file."""

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path


REQUIRED_COLUMNS = ("HH1", "HH2", "HL1", "HL4", "ED15", "ED16A", "ED16B", "ED9", "HHWEIGHT")
SEX = {1: "male", 2: "female"}
ATTENDANCE = {1: "attended", 2: "non_attendance"}
SOURCE_ID = "GHA_2017_MICS_v01_M"
SOURCE_URL = "https://microdata.statsghana.gov.gh/index.php/catalog/111"


def summarize(members):
    weights = [
        row["HHWEIGHT"]
        for row in members
        if row["ED9"] in ATTENDANCE
        and row["HHWEIGHT"] is not None
        and math.isfinite(row["HHWEIGHT"])
        and row["HHWEIGHT"] > 0
    ]
    labels = Counter(ATTENDANCE.get(row["ED9"], "unknown") for row in members)
    invalid_weights = labels["attended"] + labels["non_attendance"] - len(weights)
    weighted_rate = None
    if weights and not invalid_weights:
        weighted_rate = sum(row["HHWEIGHT"] for row in members if row["ED9"] == 2) / sum(weights)
    return {
        "eligible": len(members),
        "attended": labels["attended"],
        "non_attendance": labels["non_attendance"],
        "unknown_attendance": labels["unknown"],
        "households_with_non_attendance": len({
            (row["HH1"], row["HH2"]) for row in members if row["ED9"] == 2
        }),
        "known_outcomes_with_invalid_weights": invalid_weights,
        "descriptive_weighted_non_attendance_rate": weighted_rate,
    }


def by_sex(members):
    groups = defaultdict(list)
    for row in members:
        groups[SEX.get(row["HL4"], "unknown")].append(row)
    return {group: summarize(groups[group]) for group in ("male", "female", "unknown")}


def audit_rows(rows, test_fraction, seed, grades=(1,)):
    prior_attendance = [row for row in rows if row["ED15"] == 1]
    prior_jhs = [row for row in prior_attendance if row["ED16A"] == 3]
    cohort = [row for row in prior_jhs if row["ED16B"] in grades]
    known = [row for row in cohort if row["HL4"] in SEX and row["ED9"] in ATTENDANCE]
    households = sorted({(row["HH1"], row["HH2"]) for row in known})
    diagnostic_split = None
    if len(households) >= 2:
        random.Random(seed).shuffle(households)
        test_size = min(len(households) - 1, max(1, round(len(households) * test_fraction)))
        test_households = set(households[:test_size])
        train, test = [], []
        for row in known:
            target = test if (row["HH1"], row["HH2"]) in test_households else train
            target.append(row)
        diagnostic_split = {
            "seed": seed,
            "requested_test_fraction_of_households": test_fraction,
            "train_households": len(households) - test_size,
            "test_households": test_size,
            "train_by_recorded_sex": by_sex(train),
            "test_by_recorded_sex": by_sex(test),
        }
    return {
        "audit_schema_version": 1,
        "source_id": SOURCE_ID,
        "row_origin": "observed_survey",
        "outcome": "retrospective_school_non_attendance_by_survey_interview",
        "cohort_codes": {"ED15": 1, "ED16A": 3, "ED16B": sorted(set(grades))},
        "positive_outcome_code": {"ED9": 2},
        "input_rows": len(rows),
        "prior_year_attended_any_level": len(prior_attendance),
        "prior_year_jhs_all_grades": len(prior_jhs),
        "prior_year_jhs_unknown_grade": sum(row["ED16B"] not in (1, 2, 3) for row in prior_jhs),
        "cohort_by_recorded_sex": by_sex(cohort),
        "diagnostic_household_split": diagnostic_split,
    }


def load_rows(path):
    import pyreadstat

    reader = {".sav": pyreadstat.read_sav, ".dta": pyreadstat.read_dta}.get(path.suffix.lower())
    if reader is None:
        raise ValueError("Use the Ghana MICS household-member .sav or .dta file")
    try:
        _, metadata = reader(path, metadataonly=True, output_format="dict")
    except (pyreadstat.ReadstatError, pyreadstat.PyreadstatError) as exc:
        raise ValueError("Could not read the Ghana MICS file") from exc
    column_names = {name.upper(): name for name in metadata.column_names}
    missing = sorted(set(REQUIRED_COLUMNS) - column_names.keys())
    if missing:
        raise ValueError("Missing Ghana MICS household-member columns: " + ", ".join(missing))
    names = [column_names[name] for name in REQUIRED_COLUMNS]
    try:
        values, _ = reader(path, usecols=names, output_format="dict")
    except (pyreadstat.ReadstatError, pyreadstat.PyreadstatError) as exc:
        raise ValueError("Could not read the Ghana MICS household-member fields") from exc
    rows = [
        dict(zip(REQUIRED_COLUMNS, fields, strict=True))
        for fields in zip(*(values[name] for name in names), strict=True)
    ]
    person_keys = set()
    for row in rows:
        key = (row["HH1"], row["HH2"], row["HL1"])
        if any(value is None or not math.isfinite(value) or value <= 0 for value in key):
            raise ValueError("The file has an invalid cluster, household or person key.")
        if key in person_keys:
            raise ValueError("The file contains duplicated cluster, household and person keys.")
        person_keys.add(key)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("household_members", type=Path, help="Local, authorised copy of hl.sav")
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--prior-grades", type=int, choices=(1, 2), nargs="+", default=[1])
    args = parser.parse_args()
    if not 0 < args.test_fraction < 1:
        parser.error("--test-fraction must be between 0 and 1")
    if not args.household_members.is_file():
        parser.error("Supply the local Ghana MICS 2017/18 household-member file, hl.sav.")
    try:
        rows = load_rows(args.household_members)
        report = audit_rows(rows, args.test_fraction, args.seed, args.prior_grades)
        digest = hashlib.sha256()
        with args.household_members.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        report["input_sha256"] = digest.hexdigest()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))
