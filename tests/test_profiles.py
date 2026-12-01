"""Dataset profiles use the same cohort counts and source as the experiments."""

import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from haki_africa.backend.api import create_app
from haki_africa.backend.config import Settings
from haki_africa.backend.jobs import JobStore
from haki_africa.data_profile import profile_records
from haki_africa.runner import run_experiment
from haki_africa.specs import Experiment, Scenario


class ProfileTests(unittest.TestCase):
    def test_simulation_profile_matches_experiment_training_counts(self):
        with TemporaryDirectory() as work, TestClient(
            create_app(Settings(Path(work))), base_url="http://localhost"
        ) as client:
            design = {"rows": 3000, "female_share": 50, "female_rate": 2, "male_rate": 18}
            profile = client.post("/api/preview", json=design).json()["profile"]
            queued = client.post("/api/runs", json=design)
            self.assertEqual(queued.status_code, 202)
            payload = JobStore(Path(work) / "jobs.sqlite3").claim()["payload"]
            experiment = payload["experiment"]
            self.assertEqual(profile["counts"], experiment["training_arms"]["custom_playground"])
            self.assertEqual(profile["splits"]["parts"][-1]["counts"], experiment["reference_cohorts"]["test"])
            self.assertEqual(profile["row_origin"], "simulated")
            full = client.post("/api/datasets/simulated", json=design).json()["eda"]
            output = Path(work) / "generated"
            run_experiment(Experiment.model_validate(experiment), Scenario.model_validate(payload["scenario"]),
                           output, with_models=False)
            with (output / "datasets/train_custom_playground_1.csv").open(newline="", encoding="utf-8") as file:
                dataset = list(csv.DictReader(file))
            self.assertEqual(len(full["first_records"]), 5)
            self.assertEqual(full["row_count"], len(dataset))
            for actual, expected in zip(full["first_records"], dataset[:5], strict=True):
                self.assertEqual({key: str(value) for key, value in actual.items()},
                                 {key: value for key, value in expected.items() if key != "row_id"})

    def test_bundled_mics_profile_has_audit_counts_but_cannot_run(self):
        with TemporaryDirectory() as work, TestClient(
            create_app(Settings(Path(work))), base_url="http://localhost"
        ) as client:
            profile = client.get("/api/datasets/mics-jhs1").json()
            self.assertEqual(profile["source"]["profile_basis"], "bundled_audit")
            self.assertEqual(profile["counts"], {"female": {"0": 745, "1": 32}, "male": {"0": 742, "1": 23}})
            self.assertFalse(profile["experiment_available"])
            self.assertIsNone(profile["eda"])
            self.assertEqual(profile["splits"]["parts"][-1]["counts"]["female"]["1"], 6)
            self.assertEqual(client.post("/api/observed-runs", json={}).status_code, 409)

    def test_local_profile_and_changed_source_on_submission(self):
        records = [
            {"ED15": 1, "ED16A": 3, "ED16B": 1, "ED9": outcome, "HL4": sex,
             "HHWEIGHT": 1.0, "HH1": 1, "HH2": index}
            for index, (sex, outcome) in enumerate([(1, 1), (2, 2), (2, None), (None, None)], start=1)
        ]
        with TemporaryDirectory() as work:
            source = Path(work) / "local.sav"
            source.write_bytes(b"first survey")
            settings = Settings(Path(work), observed_source=source)
            usable = [
                {"group": "male", "label": 0, "person": (1, 1, 1), "cluster": 1,
                 "features": {"school_age": "13", "household_head_education": "missing"}},
                {"group": "female", "label": 1, "person": (1, 2, 1), "cluster": 1,
                 "features": {"school_age": "14", "household_head_education": "03"}},
            ]
            with (
                patch("haki_africa.backend.profiles.load_rows", return_value=records),
                patch("haki_africa.observed.load_ghana_mics", return_value=usable),
                TestClient(create_app(settings), base_url="http://localhost") as client,
            ):
                profile = client.get("/api/datasets/mics-jhs1").json()
                digest = hashlib.sha256(b"first survey").hexdigest()
                self.assertEqual(profile["source"]["sha256"], digest)
                eda = profile["eda"]
                self.assertEqual(eda["row_count"], 2)
                self.assertEqual(eda["first_records"][0]["school_age"], 13)
                self.assertIsNone(eda["first_records"][0]["household_head_education"])
                self.assertNotIn("person", eda["first_records"][0])
                self.assertNotIn("cluster", eda["first_records"][0])
                self.assertEqual(eda["fields"][-1]["groups"]["male"]["missing"], 1)
                self.assertEqual(profile["quality"], {"unknown_group": 1, "unknown_outcome": 2, "excluded": 2})
                self.assertNotIn(str(source), str(profile))
                self.assertEqual(client.post("/api/observed-runs", json={"profile_sha256": digest}).status_code, 202)
                source.write_bytes(b"replacement survey")
                self.assertEqual(client.post("/api/observed-runs", json={"profile_sha256": digest}).status_code, 409)
                self.assertEqual(len(client.get("/api/runs").json()["runs"]), 1)


    def test_numeric_and_categorical_distributions_use_only_present_records(self):
        fields = [
            {"key": "group", "kind": "categorical"},
            {"key": "number", "kind": "numeric"},
            {"key": "category", "kind": "categorical", "levels": {"B": "Second", "A": "First"}},
        ]
        rows = [
            {"group": "x", "number": 0, "category": "A", "id": 100},
            {"group": "y", "number": 10, "category": "B", "id": 200},
            {"group": "x", "number": float("nan"), "category": "", "id": 300},
        ]
        profile = profile_records(rows, fields, group_key="group")
        self.assertEqual(profile["rows_with_missing"], 1)
        self.assertNotIn("id", profile["first_records"][0])
        numeric, categorical = profile["fields"][1:]
        self.assertEqual(numeric["summary"], {"minimum": 0, "median": 5, "maximum": 10})
        self.assertEqual(numeric["distribution"][0]["by_group"], {"x": 1, "y": 0})
        self.assertEqual(numeric["distribution"][-1]["by_group"], {"x": 0, "y": 1})
        self.assertEqual([bucket["value"] for bucket in categorical["distribution"]], ["B", "A"])
        self.assertEqual(categorical["groups"]["x"], {"total": 2, "present": 1, "missing": 1})
