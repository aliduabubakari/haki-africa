"""Fairness method catalogue and deterministic eligibility for binary classification."""

from dataclasses import dataclass
from typing import Literal


Mitigation = Literal[
    "none", "group_label_reweighting", "group_label_resampling",
    "post_demographic_parity", "post_equal_opportunity", "post_equalized_odds",
]
Objective = Literal["explore", "demographic_parity", "equal_opportunity", "equalized_odds"]
MIN_POST_VALIDATION_CELL = 10
MIN_RESAMPLING_CELL = 5


@dataclass(frozen=True)
class Method:
    label: str
    stage: str
    description: str
    constraint: str | None = None


METHODS: dict[Mitigation, Method] = {
    "none": Method("Baseline", "baseline", "Train on the original experiment rows."),
    "group_label_reweighting": Method(
        "Group-by-outcome reweighting", "preprocessing",
        "Change how much each training cell counts while keeping all rows.",
    ),
    "group_label_resampling": Method(
        "Group-by-outcome resampling", "preprocessing",
        "Resample training cells toward independence while preserving the total group and label counts.",
    ),
    "post_demographic_parity": Method(
        "Demographic parity", "postprocessing",
        "Adjust thresholds to bring predicted positive rates closer across groups on validation data.",
        "demographic_parity",
    ),
    "post_equal_opportunity": Method(
        "Equality of opportunity", "postprocessing",
        "Adjust thresholds to bring true-positive rates closer across groups on validation data.",
        "true_positive_rate_parity",
    ),
    "post_equalized_odds": Method(
        "Equalized odds", "postprocessing",
        "Adjust thresholds to bring both true-positive and false-positive rates closer across groups on validation data.",
        "equalized_odds",
    ),
}

OBJECTIVE_METHOD: dict[Objective, Mitigation] = {
    "explore": "group_label_reweighting",
    "demographic_parity": "post_demographic_parity",
    "equal_opportunity": "post_equal_opportunity",
    "equalized_odds": "post_equalized_odds",
}


def ineligibility(method: Mitigation, *, training_arms, validation, group_at_prediction):
    """Explain failed prerequisites using fit and validation counts only."""
    definition = METHODS[method]
    for name, counts in training_arms.items():
        if not all(sum(c[label] for c in counts.values()) for label in ("0", "1")):
            return f"{name} requires both outcome labels to run model comparisons."
        if method == "group_label_reweighting" and any(n == 0 for cell in counts.values() for n in cell.values()):
            return f"{name} has an empty cell, so group-label reweighting is undefined."
        if method == "group_label_resampling" and any(
            n < MIN_RESAMPLING_CELL for cell in counts.values() for n in cell.values()
        ):
            return f"{name} needs at least {MIN_RESAMPLING_CELL} training records in every group-by-outcome cell."
    if definition.constraint:
        if not group_at_prediction:
            return "Requires group membership at prediction time."
        if len(validation) < 2 or any(
            n < MIN_POST_VALIDATION_CELL for cell in validation.values() for n in cell.values()
        ):
            return (f"Requires at least {MIN_POST_VALIDATION_CELL} positive and {MIN_POST_VALIDATION_CELL} negative "
                    "validation cases per group for the Playground's threshold policy.")
    return None


def advise_methods(*, objective: Objective, training_arms, validation, group_at_prediction):
    """Recommend a method to try. Held-out outcomes are deliberately outside this interface."""
    options = []
    for method, definition in METHODS.items():
        blocker = ineligibility(method, training_arms=training_arms, validation=validation,
                               group_at_prediction=group_at_prediction)
        options.append({
            "id": method, "label": definition.label, "stage": definition.stage,
            "description": definition.description, "available": blocker is None, "blocker": blocker,
            "requires_group_at_prediction": definition.constraint is not None,
        })
    eligible = {entry["id"]: entry for entry in options if entry["available"]}
    preferred = OBJECTIVE_METHOD[objective]
    recommended = next((method for method in (preferred, "group_label_reweighting", "none")
                        if method in eligible), None)
    if recommended is None:
        reason = "The training cohort needs both outcome labels before any model can run."
    elif recommended == preferred:
        reason = eligible[recommended]["description"]
    else:
        blocker = next(entry["blocker"] for entry in options if entry["id"] == preferred)
        reason = f"{METHODS[preferred].label}: {blocker} Try {METHODS[recommended].label.lower()} as a comparison."
        if objective != "explore":
            reason += " The alternative leaves the requested parity objective unconstrained."
    return {"objective": objective, "recommended": recommended, "reason": reason, "options": options}
