"""Regression checks for exact fitted draws and held-out observed comparisons."""

import unittest

from haki_africa.fitted import fit_generator, sample_fitted
from haki_africa.observed import FEATURES, evaluate_observed


def observed_fixture():
    rows = []
    for cluster in range(24):
        for group in ("female", "male"):
            for label in (0, 1):
                rows.append({
                    "person": (cluster, group, label), "cluster": cluster, "group": group, "label": label,
                    "features": dict(zip(FEATURES, (
                        str(12 + cluster % 4 + label), str(cluster % 2), str(cluster % 5), str(cluster % 3),
                    ))),
                })
    return rows


class FittedTests(unittest.TestCase):
    def test_generator_draws_are_exact_and_identified(self):
        fit = observed_fixture()
        generator = fit_generator("copula", fit, FEATURES)
        targets = {("female", 1): 29, ("male", 0): 11}
        rows, report = sample_fitted(generator, targets, seed=11)
        self.assertEqual((rows, report), sample_fitted(generator, targets, seed=11))
        self.assertEqual(len(rows), 40)
        self.assertEqual(report["row_origin"], "synthetic_fitted")
        for cell in report["cells"]:
            self.assertEqual(cell["requested"], cell["achieved"])
        for row in rows:
            valid_ages = {item["features"]["school_age"] for item in fit
                          if (item["group"], item["label"]) == (row["group"], row["label"])}
            self.assertIn(row["features"]["school_age"], valid_ages)
        with self.assertRaisesRegex(ValueError, "at least 5"):
            sample_fitted(fit_generator("copula", fit[:4], FEATURES), {("female", 1): 1})

    def test_observed_methods_use_same_test_cases_and_matched_augmentation(self):
        # Make the outcomes rare while retaining several independent clusters per group.
        rows = observed_fixture()
        rows += [
            {**row, "person": (row["cluster"], row["group"], copy)}
            for row in rows if row["label"] == 0 for copy in (2, 3, 4)
        ]
        report = evaluate_observed(rows, methods=["observed", "resampling", "copula"], target=.35)
        reference, resampling, copula = report["comparisons"]
        self.assertEqual(resampling["added_row_origin"], "observed_resampled")
        self.assertEqual(copula["added_row_origin"], "synthetic_fitted")
        for fit, resampled, synthetic in zip(reference["folds"], resampling["folds"], copula["folds"]):
            self.assertEqual(fit["observed_test_fingerprint"], resampled["observed_test_fingerprint"])
            self.assertEqual(fit["observed_test_fingerprint"], synthetic["observed_test_fingerprint"])
            self.assertEqual(resampled["fit_after"], synthetic["fit_after"])
            self.assertTrue(all(n > 0 for n in synthetic["added_positives_by_group"].values()))
        self.assertEqual(copula["by_group"]["female"]["positives"], 24)
        self.assertEqual(copula["by_group"]["male"]["positives"], 24)
