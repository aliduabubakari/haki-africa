"""Aggregate dataset profiles before an experiment is submitted."""

import json
import logging
from functools import lru_cache
from importlib.resources import files

from ..data_profile import profile_records
from ..generation import generate_cohort
from ..specs import Categorical
from ..mics_audit import SOURCE_URL, audit_rows, load_rows
from ..mics_household import AUDIT_LEVELS, HOUSEHOLD_FIELDS, add_household_context
from .config import file_digest
from .designs import PLAYGROUND_ARM, PLAYGROUND_TRAINING_SEED


log = logging.getLogger(__name__)
MICS_FIELDS = (
    {"key": "school_age", "name": "Age at the start of the school year", "kind": "numeric", "unit": "years",
     "description": "Age in years at the start of the school year."},
    {"key": "residence", "name": "Area of residence", "kind": "categorical", "levels": AUDIT_LEVELS["residence"],
     "description": "Urban or rural area as recorded in MICS (HH6). Ghana’s population-based definition classifies localities with fewer than 5,000 residents as rural."},
    {"key": "wealth_quintile", "name": "Household wealth quintile", "kind": "categorical",
     "levels": AUDIT_LEVELS["wealth_quintile"],
     "description": "One of five national groups based on household assets and living conditions (WINDEX5). The groups rank relative wealth in the 2017/18 survey."},
    {"key": "household_head_education", "name": "Household head’s education", "kind": "categorical",
     "levels": {"00": "Pre-primary or none", "01": "Primary", "02": "Junior secondary",
                "03": "Senior secondary", "04": "Higher education"},
     "description": "Reported level of education of the household head."},
)
SIMULATED_FEATURE_NAMES = {
    "age_at_decision": "Age at the prediction date",
    "term_1_attendance_rate": "First-term attendance",
    "travel_time_category": "Travel time to school",
}
SIMULATED_FEATURE_UNITS = {"age_at_decision": "years", "term_1_attendance_rate": "percent"}
SIMULATED_FEATURE_LEVELS = {"travel_time_category": {"short": "Short", "medium": "Medium", "long": "Long"}}
MICS_OUTCOMES = {"0": "Attended", "1": "Had not attended"}


def _study_fields(group, outcome, outcomes, features):
    return [
        {"key": group, "name": "Recorded sex", "kind": "categorical", "role": "group",
         "levels": {"female": "Female", "male": "Male"}},
        {"key": outcome, "name": "School outcome", "kind": "categorical", "role": "outcome", "levels": outcomes},
        *({**feature, "role": "feature"} for feature in features),
    ]


def _simulation_features(card, names):
    return [
        {"key": name, "name": SIMULATED_FEATURE_NAMES.get(name, name), "description": card.features[name].description,
         "kind": "categorical" if isinstance(card.features[name].by_label["0"], Categorical) else "numeric",
         **({"unit": SIMULATED_FEATURE_UNITS[name]} if name in SIMULATED_FEATURE_UNITS else {}),
         **({"levels": SIMULATED_FEATURE_LEVELS[name]} if name in SIMULATED_FEATURE_LEVELS else {})}
        for name in names
    ]


def simulation_profile(card, cells, template, *, detailed=False):
    features = _simulation_features(card, template["prediction_features"])
    profile = {
        "source": {"name": "Haki Africa Ghana JHS 1 scenario", "version": card.scenario_version},
        "row_origin": card.row_origin,
        "population": card.population,
        "outcome": card.outcome_definition,
        "outcome_labels": {"0": "Continued", "1": "Did not continue"},
        "group_field": "Recorded sex",
        "group_use": "Used to compare outcomes and model results. Some adjustments also use recorded sex to choose a cutoff when making a prediction.",
        "counts": cells,
        "quality": {"unknown_group": 0, "unknown_outcome": 0, "excluded": 0},
        "predictors": [{"name": feature["name"], "description": feature["description"]} for feature in features],
        "notes": [
            "The training mix is a scenario setting. The generated predictors use assumptions about age, attendance, and travel.",
            "The model uses separate simulated data to choose cutoffs and evaluate results. Their outcome proportions are anchored to MICS aggregate counts.",
        ],
        "splits": {
            "description": "Simulated records used by the Playground.",
            "parts": [{"name": "Training", "role": "fit", "counts": cells},
                      {"name": "Cutoff selection", "role": "validation", "counts": template["reference_cohorts"]["validation"]},
                      {"name": "Test", "role": "test", "counts": template["reference_cohorts"]["test"]}],
        },
        "experiment_available": True,
    }

    if detailed:
        rows, _ = generate_cohort(card, cells, cohort_id=f"train_{PLAYGROUND_ARM}_1",
                                  role="training", seed=PLAYGROUND_TRAINING_SEED)
        fields = _study_fields(card.audit_attribute, card.outcome, profile["outcome_labels"], features)
        profile["eda"] = profile_records(rows, fields, group_key=card.audit_attribute)
    return profile


def _outcome_counts(audit_groups):
    return {
        group: {"0": audit_groups[group]["attended"], "1": audit_groups[group]["non_attendance"]}
        for group in ("female", "male")
    }


@lru_cache(maxsize=4)
def _local_audit(path, digest):
    from ..observed import load_ghana_mics

    audit = audit_rows(load_rows(path), test_fraction=0.2, seed=42)
    counts = _outcome_counts(audit["cohort_by_recorded_sex"])
    usable = sum(sum(values.values()) for values in counts.values())
    eda = None
    if usable:
        rows = [
            {"recorded_sex": row["group"], "attendance": row["label"], **{
                key: (int(value) if key == "school_age" else value) if value != "missing" else None
                for key, value in row["features"].items()
            }}
            for row in load_ghana_mics(path, grades=(1,))
        ]
        fields = _study_fields("recorded_sex", "attendance", MICS_OUTCOMES, MICS_FIELDS)
        eda = profile_records(rows, fields, group_key="recorded_sex")
        if eda["row_count"] != usable:
            raise ValueError("The audit and benchmark produced different cohort sizes")

    if file_digest(path) != digest:
        raise ValueError("The survey file changed during profiling")
    return audit, eda


@lru_cache(maxsize=4)
def _household_profile(path, digest, household, household_digest):
    from ..observed import load_ghana_mics

    enriched, provenance = add_household_context(load_ghana_mics(path, grades=(1,)), household, household_digest)
    if file_digest(path) != digest or file_digest(household) != household_digest:
        raise ValueError("A local survey file changed during profiling")
    rows = [{"recorded_sex": row["group"], **{
        field["key"]: None if (value := row["features"][field["key"]]) == "missing" else value
        for field in HOUSEHOLD_FIELDS
    }} for row in enriched]
    fields = [{"key": "recorded_sex", "name": "Recorded sex", "kind": "categorical", "role": "group"},
              *({**field, "role": "feature"} for field in HOUSEHOLD_FIELDS)]
    eda = profile_records(rows, fields, group_key="recorded_sex", preview_limit=0)
    eda["fields"] = eda["fields"][1:]
    return {**provenance, "eda": eda}


def observed_profile(path, household=None):
    eda = None
    context = None
    context_error = None
    if path is None:
        resource = files("haki_africa.scenarios").joinpath("ghana-mics-jhs1-audit.json")
        audit = json.loads(resource.read_text(encoding="utf-8"))
        digest = audit["input_sha256"]
    else:
        digest = file_digest(path)
        audit, eda = _local_audit(path, digest)
        if household is not None and eda is not None:
            try:
                context = _household_profile(path, digest, household, file_digest(household))
            except (OSError, ValueError, ImportError) as exc:
                log.warning("Could not profile Ghana MICS household context: %s", exc)
                context_error = "Check that the configured household file is from the same Ghana MICS release."
    groups = audit["cohort_by_recorded_sex"]
    counts = _outcome_counts(groups)
    total_usable = sum(sum(values.values()) for values in counts.values())
    split = audit["diagnostic_household_split"]
    return {
        "source": {"name": "Ghana MICS 2017/18", "url": SOURCE_URL, "version": audit["source_id"],
                   "sha256": digest, "profile_basis": "local_audit" if path else "bundled_audit"},
        "row_origin": audit["row_origin"],
        "population": "Survey respondents who attended JHS 1 in the prior school year",
        "outcome": "Whether the respondent had attended school in the current school year by the survey interview date.",
        "outcome_labels": MICS_OUTCOMES,
        "group_field": "Recorded sex",
        "group_use": "Used to report results by group and to adjust how some methods train.",
        "counts": counts,
        "quality": {
            "unknown_group": groups["unknown"]["eligible"],
            "unknown_outcome": sum(group["unknown_attendance"] for group in groups.values()),
            "excluded": sum(group["eligible"] for group in groups.values()) - total_usable,
        },
        "predictors": [{"name": field["name"], "description": field["description"]} for field in MICS_FIELDS],
        "eda": eda,
        "household_context": context,
        "household_context_error": context_error,
        "notes": [
            "Some household characteristics were measured at the interview. The observed comparison is retrospective.",
        ],
        "weighted_rates": {group: groups[group]["descriptive_weighted_non_attendance_rate"] for group in counts},
        "splits": {
            "description": "A diagnostic split by household from the cohort audit. The observed benchmark uses its own survey-cluster folds.",
            "parts": [{"name": "Diagnostic training", "role": "fit", "counts": _outcome_counts(split["train_by_recorded_sex"])},
                      {"name": "Diagnostic test", "role": "test", "counts": _outcome_counts(split["test_by_recorded_sex"])}],
        } if split else None,
        "experiment_available": path is not None and total_usable > 0,
    }
