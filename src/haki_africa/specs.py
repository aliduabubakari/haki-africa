"""Versioned experiment and scenario schemas."""

import hashlib
import json
import math
from importlib.resources import files
from pathlib import Path
from re import fullmatch
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, model_validator

from .methods import Mitigation, Objective


Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Seed = Annotated[int, Field(ge=0, le=2**32 - 1)]
Count = Annotated[int, Field(ge=0)]
Label = Literal["0", "1"]
Cells = dict[Identifier, dict[Label, Count]]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Normal(Contract):
    kind: Literal["normal"]
    mean: float
    sd: Annotated[float, Field(gt=0)]
    minimum: float
    maximum: float
    decimals: Annotated[int, Field(ge=0, le=8)] = 2

    @model_validator(mode="after")
    def bounds(self):
        if not self.minimum < self.maximum or not self.minimum <= self.mean <= self.maximum:
            raise ValueError("expected minimum < maximum and mean between the bounds")
        return self


class Beta(Contract):
    kind: Literal["beta"]
    alpha: Annotated[float, Field(gt=0)]
    beta: Annotated[float, Field(gt=0)]
    decimals: Annotated[int, Field(ge=0, le=8)] = 4


class Categorical(Contract):
    kind: Literal["categorical"]
    probabilities: Annotated[dict[str, Annotated[float, Field(ge=0, le=1)]], Field(min_length=1)]

    @model_validator(mode="after")
    def normalized(self):
        if not math.isclose(sum(self.probabilities.values()), 1, abs_tol=1e-9):
            raise ValueError("categorical probabilities must sum to one")
        return self


Distribution = Annotated[Normal | Beta | Categorical, Field(discriminator="kind")]


class Feature(Contract):
    description: str
    by_label: dict[Label, Distribution]
    by_group: dict[Identifier, dict[Label, Distribution]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def compatible_distributions(self):
        if set(self.by_label) != {"0", "1"}:
            raise ValueError("feature distributions must cover both labels")
        distributions = list(self.by_label.values())
        distributions.extend(d for mapping in self.by_group.values() for d in mapping.values())
        if len({d.kind == "categorical" for d in distributions}) > 1:
            raise ValueError("a feature cannot mix categorical and numeric distributions")
        return self


class Scenario(Contract):
    schema_version: Literal[1]
    scenario_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    scenario_version: Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
    title: str
    geography: str
    population: str
    prediction_cutoff: str
    outcome_definition: str
    evidence_level: Literal["illustrative", "evidence_informed"]
    row_origin: Literal["simulated"]
    assumptions: list[str]
    source_urls: list[str]
    outcome: Identifier
    audit_attribute: Identifier
    groups: Annotated[list[Identifier], Field(min_length=2)]
    features: Annotated[dict[Identifier, Feature], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_columns(self):
        columns = ["row_id", self.outcome, self.audit_attribute, *self.features]
        if len(set(columns)) != len(columns):
            raise ValueError("generated columns must have distinct names")
        if len(set(self.groups)) != len(self.groups):
            raise ValueError("scenario groups must be distinct")
        for feature in self.features.values():
            if set(feature.by_group) - set(self.groups):
                raise ValueError("feature overrides must name existing groups")
        return self


class ReferenceCohorts(Contract):
    validation: Cells
    test: Cells


class SeedRoles(Contract):
    reference_validation: Seed
    reference_test: Seed
    paired_training_replicates: Annotated[list[Seed], Field(min_length=1)]
    estimator: Seed

    @model_validator(mode="after")
    def distinct_seeds(self):
        values = [self.reference_validation, self.reference_test, self.estimator, *self.paired_training_replicates]
        if len(set(values)) != len(values):
            raise ValueError("seed roles and replicate seeds must be distinct")
        return self


class Comparison(Contract):
    estimator: Literal["logistic_regression", "random_forest"]
    mitigation: Mitigation


class ReferenceStatistic(Contract):
    source_kind: Literal["observed_survey_aggregate", "published_observed_aggregate"]
    source_id: str
    source_url: HttpUrl
    description: str
    value: JsonValue
    applies_to: Annotated[list[str], Field(min_length=1)]
    limitation: str


class Experiment(Contract):
    schema_version: Literal[1]
    scenario_id: str
    scenario_version: str
    outcome: Identifier
    positive_label: Literal[1]
    audit_attribute: Identifier
    group_order: Annotated[list[Identifier], Field(min_length=2)]
    reference_group_for_signed_gaps: Identifier
    prediction_features: Annotated[list[Identifier], Field(min_length=1)]
    training_arms: Annotated[dict[Identifier, Cells], Field(min_length=1)]
    reference_cohorts: ReferenceCohorts
    seed_roles: SeedRoles
    model_comparisons: Annotated[list[Comparison], Field(min_length=1)]
    threshold_policy: Literal["fixed_0_5", "max_balanced_accuracy"] = "max_balanced_accuracy"
    fairness_objective: Objective = "explore"
    group_at_prediction: bool = False
    reference_statistics: list[ReferenceStatistic] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_design(self):
        if len(set(self.group_order)) != len(self.group_order):
            raise ValueError("experiment groups must be distinct")
        if self.reference_group_for_signed_gaps not in self.group_order:
            raise ValueError("signed-gap reference group must appear in group_order")
        if len(set(self.prediction_features)) != len(self.prediction_features):
            raise ValueError("prediction features must be distinct")
        if len({(m.estimator, m.mitigation) for m in self.model_comparisons}) != len(self.model_comparisons):
            raise ValueError("model comparisons must be distinct")
        cohorts = {
            "reference_validation": self.reference_cohorts.validation,
            "reference_test": self.reference_cohorts.test,
        }
        for name, counts in [*self.training_arms.items(), *cohorts.items()]:
            if set(counts) != set(self.group_order) or any(set(c) != {"0", "1"} for c in counts.values()):
                raise ValueError(f"{name} must specify counts for both labels in every group")
            if not sum(sum(c.values()) for c in counts.values()):
                raise ValueError(f"{name} cannot be empty")
        return self


def load_design(spec_path, scenario_path=None):
    """Load a spec and match it to an embedded or user-supplied scenario card."""
    spec = Experiment.model_validate_json(Path(spec_path).read_text(encoding="utf-8"))
    if scenario_path is None:
        if not fullmatch(r"[a-z0-9][a-z0-9-]*", spec.scenario_id) or not fullmatch(
            r"\d+\.\d+\.\d+", spec.scenario_version
        ):
            raise ValueError("invalid scenario identifier or version")
        card_path = files("haki_africa.scenarios").joinpath(
            f"{spec.scenario_id}-{spec.scenario_version}.json"
        )
    else:
        card_path = Path(scenario_path)
    card = Scenario.model_validate_json(card_path.read_text(encoding="utf-8"))
    if (spec.scenario_id, spec.scenario_version, spec.outcome, spec.audit_attribute) != (
        card.scenario_id, card.scenario_version, card.outcome, card.audit_attribute
    ):
        raise ValueError("experiment scenario version or columns differ from the scenario card")
    if set(spec.group_order) != set(card.groups) or set(spec.prediction_features) - set(card.features):
        raise ValueError("experiment groups or prediction features do not match the scenario card")
    return spec, card


def canonical_hash(data):
    """Hash UTF-8 JSON with sorted keys and compact separators."""
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
