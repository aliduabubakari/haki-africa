"""Request contracts and simulation planning shared by API clients."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import Field

from ..methods import Mitigation, Objective, advise_methods
from ..models import DEFAULT_ESTIMATOR, Estimator
from ..specs import Contract, Experiment


PLAYGROUND_ARM = "custom_playground"
PLAYGROUND_TRAINING_SEED = 201


class Design(Contract):
    rows: Annotated[int, Field(ge=200, le=5000)] = 1542
    female_share: Annotated[float, Field(ge=5, le=95)] = 50.4
    female_rate: Annotated[float, Field(ge=0, le=80)] = 10.0
    male_rate: Annotated[float, Field(ge=0, le=80)] = 10.0
    estimator: Estimator = DEFAULT_ESTIMATOR
    fairness_objective: Objective = "explore"
    group_at_prediction: bool = False
    method: Literal["recommend", "all_eligible"] | Mitigation = "recommend"
    mitigation: bool | None = None  # Compatibility with the original Playground request.


class ObservedDesign(Contract):
    cohort: Literal["jhs1", "jhs12"] = "jhs1"
    target_percent: Annotated[float, Field(ge=5, le=40)] = 10.0
    ctgan: bool = False
    estimator: Estimator = DEFAULT_ESTIMATOR
    profile_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    household_context: bool = False
    household_profile_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None


def _count(size, percent):
    return int((size * Decimal(str(percent)) / 100).to_integral_value(rounding=ROUND_HALF_UP))


def cell_targets(design):
    female = _count(design.rows, design.female_share)
    cells = {}
    for group, size, rate in (("female", female, design.female_rate),
                              ("male", design.rows - female, design.male_rate)):
        positive = _count(size, rate)
        cells[group] = {"0": size - positive, "1": positive}
    return cells


def method_selection(design, cells, template):
    advice = advise_methods(
        objective=design.fairness_objective, training_arms={PLAYGROUND_ARM: cells},
        validation=template["reference_cohorts"]["validation"],
        group_at_prediction=design.group_at_prediction,
    )
    mode = "none" if design.mitigation is False else design.method
    if mode == "all_eligible":
        selected = [option["id"] for option in advice["options"] if option["available"]]
    elif mode == "recommend":
        selected = list(dict.fromkeys(["none", advice["recommended"]])) if advice["recommended"] else []
    else:
        selected = list(dict.fromkeys(["none", mode]))
    return {**advice, "selected": selected}

def design_spec(design, template):
    cells = cell_targets(design)
    options = method_selection(design, cells, template)
    if not options["selected"]:
        raise ValueError(options["reason"])
    spec_data = {
        **template,
        "training_arms": {PLAYGROUND_ARM: cells},
        "seed_roles": {**template["seed_roles"], "paired_training_replicates": [PLAYGROUND_TRAINING_SEED]},
        "model_comparisons": [{"estimator": design.estimator, "mitigation": method}
                              for method in options["selected"]],
        "fairness_objective": design.fairness_objective,
        "group_at_prediction": design.group_at_prediction,
        "reference_statistics": [
            {**stat, "applies_to": [p for p in stat["applies_to"] if p.startswith("reference_cohorts.")]}
            for stat in template["reference_statistics"]
        ],
        "notes": ["Playground training counts are hypothetical. MICS proportions anchor the simulated reference cohorts."],
    }
    return Experiment.model_validate(spec_data)
