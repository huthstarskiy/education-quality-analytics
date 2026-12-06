"""Проверка воспроизводимости прогнозов и самостоятельного обучения."""

import numpy as np

from eduquality.models import metrics
from eduquality.training import split_by_year
from tests.common import ApplicationTest


class ModelsTest(ApplicationTest):
    def test_every_artifact_loads(self):
        service = self.services["models"]
        sample = self.services["datasets"].load("experiment").head(12)
        for row in service.list():
            with self.subTest(model=row["id"]):
                labels, scores = service.predict(row["id"], sample)
                self.assertEqual(len(labels), 12)
                self.assertTrue(np.all((scores >= 0) & (scores <= 1)))

    def test_model1_reproduces_heldout_accuracy(self):
        frame = self.services["datasets"].load("experiment")
        frame = frame[frame["target_year"] >= 2024]
        predicted, scores = self.services["models"].predict("model1", frame)
        quality = metrics(frame["risk"], predicted, scores)
        self.assertEqual(quality["matrix"], [[801, 158], [238, 855]])
        self.assertAlmostEqual(quality["accuracy"], .8070, places=4)
        self.assertAlmostEqual(quality["f1"], .8120, places=4)

    def test_forecast_reference_values(self):
        rows, summary = self.services["forecast"].calculate(2025, "model1")
        self.assertEqual(summary["available"], 5)
        self.assertEqual(summary["risk"], 3)
        self.assertEqual(summary["unavailable"], 1)
        by_id = {row["id"]: row for row in rows}
        self.assertAlmostEqual(by_id[1943]["risk_score"] * 100, 75.84, places=2)
        self.assertEqual(by_id[12012795]["predicted_risk"], 0)
        self.assertIsNone(by_id[12012792]["predicted_risk"])

    def test_time_split_and_retraining(self):
        data = self.services["datasets"].load("experiment")
        parts = split_by_year(data, 2022, 2023, 2025)
        self.assertEqual([len(part) for part in parts], [7677, 1035, 2052])
        identifier = self.services["training"].fit("experiment", "model2", 2022, 2023, 2025, None)
        row, model = self.services["models"].load(identifier)
        self.assertFalse(row["bundled"])
        run = self.services["models"].runs(identifier)[0]
        self.assertEqual(run["test_count"], 2052)
        self.assertGreater(run["metrics"]["test"]["accuracy"], 0.7)

    def test_reject_unknown_model_bytes(self):
        with self.assertRaises(ValueError):
            self.services["models"].check_uploaded(b"not a trained model")

    def test_incomplete_dataset_rejected(self):
        from eduquality.datasets import validate_dataset
        data = self.services["datasets"].load("experiment")
        data.loc[0, "risk"] = 1 - data.loc[0, "risk"]
        with self.assertRaises(ValueError):
            validate_dataset(data, self.services["models"].features)
