"""Classifiers that support probability scores and training sample weights."""

from typing import Literal, get_args


Estimator = Literal["logistic_regression", "decision_tree", "random_forest", "gradient_boosting"]
DEFAULT_ESTIMATOR: Estimator = "logistic_regression"
ESTIMATORS = get_args(Estimator)
MODEL_INFO = {
    "logistic_regression": ("Logistic regression", "Combines inputs into a single score using learned weights."),
    "decision_tree": ("Decision tree", "Uses a series of if–then rules to make predictions."),
    "random_forest": ("Random forest", "Averages the predictions of many trees trained on different samples."),
    "gradient_boosting": ("Gradient boosting", "Builds trees in sequence to improve on earlier predictions."),
}


def model_options():
    return [{"id": name, "label": MODEL_INFO[name][0], "description": MODEL_INFO[name][1]} for name in ESTIMATORS]


def make_estimator(estimator: Estimator, *, seed: int):
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier

    classifiers = {
        "logistic_regression": (LogisticRegression, {"max_iter": 1000}),
        "decision_tree": (DecisionTreeClassifier, {"max_depth": 4, "min_samples_leaf": 5}),
        "random_forest": (RandomForestClassifier, {"n_estimators": 80, "min_samples_leaf": 5, "n_jobs": 1}),
        "gradient_boosting": (GradientBoostingClassifier, {"n_estimators": 80, "max_depth": 2, "min_samples_leaf": 5}),
    }
    try:
        classifier, options = classifiers[estimator]
    except KeyError as exc:
        raise ValueError(f"Unknown estimator: {estimator}") from exc
    return classifier(random_state=seed, **options)
