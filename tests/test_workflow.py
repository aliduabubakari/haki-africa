"""Tests for generation controls and experiment reproducibility."""

import copy
import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from haki_africa.evaluation import check_evaluation_support, confusion_summary
from haki_africa.generation import generate_cohort
from haki_africa.notebook import export_notebook
from haki_africa.runner import run_experiment
from haki_africa.specs import Experiment, load_design


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "ghana-jhs-rare-outcome.json"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.spec, self.card = load_design(EXAMPLE)

    def test_exact_cells_and_paired_feature_draws(self):
        arms = list(self.spec.training_arms.items())
        cohorts = [
            generate_cohort(self.card, counts, cohort_id=name, role="training", seed=201)
            for name, counts in arms
        ]
        for (_, targets), (rows, audit) in zip(arms, cohorts):
            counts = Counter((r["recorded_sex"], str(r["non_continuation"])) for r in rows)
            for group, cell in targets.items():
                for label, requested in cell.items():
                    self.assertEqual(counts[group, label], requested)
                    self.assertEqual(audit["cells"][group][label]["achieved"], requested)
            self.assertEqual(len({row["row_id"] for row in rows}), len(rows))
        def first_cell_examples(rows):
            cell = sorted((row for row in rows if row["recorded_sex"] == "female"
                           and row["non_continuation"] == 1),
                          key=lambda row: int(row["row_id"].rsplit("-", 1)[1]))
            return [tuple(row[name] for name in self.spec.prediction_features) for row in cell[:10]]

        self.assertEqual(first_cell_examples(cohorts[0][0]), first_cell_examples(cohorts[1][0]))

    def test_negative_counts_and_undefined_reweighting(self):
        design = self.spec.model_dump(mode="json")
        name = next(iter(design["training_arms"]))
        design["training_arms"][name]["female"]["0"] = -1
        with self.assertRaises(ValidationError):
            Experiment.model_validate(design)
        design["training_arms"][name]["female"]["0"] = 0
        with self.assertRaisesRegex(ValueError, "empty cell"):
            check_evaluation_support(Experiment.model_validate(design))
        self.assertIsNone(confusion_summary([0, 0], [0, 1])["true_positive_rate"])

    def test_reference_invariant_and_notebook_replays_offline(self):
        design = self.spec.model_dump(mode="json")
        design["seed_roles"]["paired_training_replicates"] = [201]
        spec = Experiment.model_validate(design)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = run_experiment(spec, self.card, root / "run")
            changed = copy.deepcopy(design)
            name = next(iter(changed["training_arms"]))
            changed["training_arms"][name]["female"]["1"] += 11
            second = run_experiment(Experiment.model_validate(changed), self.card, root / "second",
                                    with_models=False)
            self.assertEqual(first["reference_fingerprints"], second["reference_fingerprints"])
            self.assertEqual(first["artifacts"]["datasets/reference_test.csv"],
                             second["artifacts"]["datasets/reference_test.csv"])
            self.assertNotEqual(first["artifacts"]["generation-report.json"],
                                second["artifacts"]["generation-report.json"])
            self.assertEqual(first["row_origin"], "simulated")
            self.assertEqual(first["reference_statistics"][0]["source_kind"], "observed_survey_aggregate")
            results = json.loads((root / "run/model-results.json").read_text())
            self.assertEqual(len(results["comparisons"]), 4)
            for comparison in results["comparisons"]:
                self.assertEqual(comparison["test_fingerprint"], first["reference_fingerprints"]["test"])
                group = comparison["by_group"]
                self.assertEqual(comparison["signed_gaps"]["male"]["true_positive_rate"],
                                 group["male"]["true_positive_rate"] - group["female"]["true_positive_rate"])
            bundle = root / "bundle"
            export_notebook(spec, self.card, bundle)
            notebook = json.loads((bundle / "experiment.ipynb").read_text())
            start = Path.cwd()
            try:
                os.chdir(bundle)
                context = {}
                with patch("socket.socket.connect", side_effect=AssertionError("network use")):
                    for cell in notebook["cells"]:
                        if cell["cell_type"] == "code":
                            exec("".join(cell["source"]), context)
            finally:
                os.chdir(start)
            self.assertEqual((bundle / context["output"] / "model-results.json").read_bytes(),
                             (root / "run/model-results.json").read_bytes())
