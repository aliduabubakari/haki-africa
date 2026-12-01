"""Regression tests for method selection and shared-test comparisons."""

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from haki_africa.evaluation import fairness_differences, resample_joint
from haki_africa.methods import advise_methods
from haki_africa.runner import run_experiment
from haki_africa.specs import Experiment, load_design


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "ghana-jhs-fairness-methods.json"


class FairnessMethodTests(unittest.TestCase):
    def test_requirements_use_fit_and_validation_and_handle_unseen_group_names(self):
        fit = {"central": {"0": 100, "1": 10}, "coastal": {"0": 100, "1": 12}}
        validation = {"central": {"0": 20, "1": 10}, "coastal": {"0": 20, "1": 10}}
        def recommend(objective, scoring_group):
            return advise_methods(objective=objective, training_arms={"fit": fit},
                                  validation=validation, group_at_prediction=scoring_group)

        self.assertEqual(recommend("demographic_parity", True)["recommended"], "post_demographic_parity")
        self.assertEqual(recommend("equalized_odds", True)["recommended"], "post_equalized_odds")
        self.assertEqual(recommend("equal_opportunity", True)["recommended"], "post_equal_opportunity")
        self.assertIn("prediction time", recommend("equal_opportunity", False)["reason"])
        validation["central"]["1"] = 9
        blocked = recommend("equal_opportunity", True)
        self.assertEqual(blocked["recommended"], "group_label_reweighting")
        self.assertIn("10 positive", blocked["reason"])
        fit["central"]["1"] = 0
        self.assertEqual(recommend("equal_opportunity", True)["recommended"], "none")

    def test_resampling_preserves_both_margins_and_uses_supported_cells(self):
        counts = {("a", 0): 19, ("a", 1): 5, ("b", 0): 7, ("b", 1): 14}
        rows = [{"a": group, "y": label, "id": (group, label, i)}
                for (group, label), n in counts.items() for i in range(n)]
        result = resample_joint(rows, "a", "y", 42)
        self.assertEqual(result, resample_joint(rows, "a", "y", 42))
        self.assertEqual(Counter(r["a"] for r in rows), Counter(r["a"] for r in result))
        self.assertEqual(Counter(r["y"] for r in rows), Counter(r["y"] for r in result))
        self.assertEqual(Counter((r["a"], r["y"]) for r in result),
                         {("a", 0): 14, ("a", 1): 10, ("b", 0): 12, ("b", 1): 9})
        self.assertLessEqual({r["id"] for r in result}, {r["id"] for r in rows})

    def test_undefined_metrics_are_not_zero(self):
        groups = {
            "a": {"selection_rate": 0.1, "true_positive_rate": 0.2, "false_positive_rate": 0.3},
            "b": {"selection_rate": 0.3, "true_positive_rate": None, "false_positive_rate": 0.2},
        }
        gaps = fairness_differences(groups)
        self.assertAlmostEqual(gaps["demographic_parity_difference"], 0.2)
        self.assertIsNone(gaps["equal_opportunity_difference"])
        self.assertIsNone(gaps["equalized_odds_difference"])

    def test_all_methods_fit_same_test_and_postprocessing_keeps_base_ranking(self):
        spec, card = load_design(EXAMPLE)
        draft = spec.model_dump(mode="json")
        arm = "same_marginals_unequal_prevalence"
        draft["training_arms"] = {arm: draft["training_arms"][arm]}
        spec = Experiment.model_validate(draft)
        with tempfile.TemporaryDirectory() as working:
            output = Path(working) / "run"
            manifest = run_experiment(spec, card, output)
            results = json.loads((output / "model-results.json").read_text())["comparisons"]
            self.assertEqual(len(results), 6)
            self.assertEqual({row["test_fingerprint"] for row in results},
                             {manifest["reference_fingerprints"]["test"]})
            baseline = next(row for row in results if row["method"]["mitigation"] == "none")
            post = [row for row in results if row["mitigation_stage"] == "postprocessing"]
            self.assertEqual(len(post), 3)
            for row in post:
                self.assertIsNone(row["threshold"])
                self.assertTrue(row["uses_group_at_prediction"])
                self.assertEqual(row["overall"]["average_precision"], baseline["overall"]["average_precision"])
                self.assertEqual(row["average_precision_score_basis"], "base_model_scores")
                self.assertIsNotNone(row["fairness_differences"]["equalized_odds_difference"])
            self.assertEqual(manifest["fairness_method_selection"]["recommended"], "post_equal_opportunity")
            self.assertIn("fairlearn", manifest["environment"]["packages"])
            draft["group_at_prediction"] = False
            with self.assertRaisesRegex(ValueError, "prediction time"):
                run_experiment(Experiment.model_validate(draft), card, Path(working) / "blocked")

    def test_new_estimators_support_each_method_on_the_same_test_cohort(self):
        spec, card = load_design(EXAMPLE)
        draft = spec.model_dump(mode="json")
        arm = "same_marginals_unequal_prevalence"
        draft["training_arms"] = {arm: draft["training_arms"][arm]}
        methods = [row["mitigation"] for row in draft["model_comparisons"]]
        estimators = ("decision_tree", "gradient_boosting")
        draft["model_comparisons"] = [
            {"estimator": estimator, "mitigation": method}
            for estimator in estimators for method in methods
        ]

        with tempfile.TemporaryDirectory() as working:
            output = Path(working) / "run"
            manifest = run_experiment(Experiment.model_validate(draft), card, output)
            results = json.loads((output / "model-results.json").read_text())["comparisons"]
            self.assertEqual(len(results), len(methods) * len(estimators))
            self.assertEqual({row["test_fingerprint"] for row in results},
                             {manifest["reference_fingerprints"]["test"]})
            for estimator in estimators:
                rows = [row for row in results if row["method"]["estimator"] == estimator]
                self.assertEqual({row["method"]["mitigation"] for row in rows}, set(methods))
                baseline = next(row for row in rows if row["method"]["mitigation"] == "none")
                for row in rows:
                    self.assertIsNotNone(row["fairness_differences"]["equal_opportunity_difference"])
                    if row["mitigation_stage"] == "postprocessing":
                        self.assertEqual(row["overall"]["average_precision"], baseline["overall"]["average_precision"])
