import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import joblib

import main as app_main
from services.ml_service import (
    TRAINING_SOURCE_SYNTHETIC,
    TRAINING_SOURCE_UPLOADED,
    CropPriceModel,
)


def make_valid_csv(rows: int = 30) -> bytes:
    rng = random.Random(321)
    lines = ["rainfall,temperature,demand,region_id,price"]
    for _ in range(rows):
        rain = round(rng.uniform(400, 1800), 1)
        temp = round(rng.uniform(15, 38), 1)
        dem = round(rng.uniform(2.0, 9.5), 2)
        reg = rng.randint(0, 5)
        price = round(2350 + dem * 235 - 0.0012 * ((rain - 1050) ** 2) - 4.5 * ((temp - 25) ** 2) + reg * 110, 2)
        lines.append(f"{rain},{temp},{dem},{reg},{price}")
    return "\n".join(lines).encode("utf-8")


class CorsPolicyTests(unittest.TestCase):
    def test_dev_default_allows_vite_origin_and_blocks_unknown(self):
        with patch.dict(os.environ, {"ENV": "development", "ALLOWED_ORIGINS": ""}, clear=False):
            test_app = app_main.create_app()
            client = TestClient(test_app)

            ok_resp = client.options(
                "/predict",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type",
                },
            )
            self.assertEqual(ok_resp.status_code, 200)
            self.assertEqual(ok_resp.headers.get("access-control-allow-origin"), "http://localhost:5173")
            self.assertIsNone(ok_resp.headers.get("access-control-allow-credentials"))

            bad_resp = client.options(
                "/predict",
                headers={
                    "Origin": "https://evil.example",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(bad_resp.status_code, 400)
            self.assertIsNone(bad_resp.headers.get("access-control-allow-origin"))

    def test_production_missing_allowed_origins_fails_closed(self):
        with patch.dict(os.environ, {"ENV": "production", "ALLOWED_ORIGINS": ""}, clear=False):
            self.assertEqual(app_main.get_allowed_origins(), [])
            test_app = app_main.create_app()
            client = TestClient(test_app)

            resp = client.options(
                "/predict",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(resp.status_code, 400)
            self.assertIsNone(resp.headers.get("access-control-allow-origin"))

    def test_production_wildcard_stripped_and_explicit_origin_allowed(self):
        with patch.dict(os.environ, {"ENV": "production", "ALLOWED_ORIGINS": '["*"]'}, clear=False):
            self.assertEqual(app_main.get_allowed_origins(), [])

        with patch.dict(
            os.environ,
            {"ENV": "production", "ALLOWED_ORIGINS": '["https://agropulse.example.com"]'},
            clear=False,
        ):
            test_app = app_main.create_app()
            client = TestClient(test_app)

            allowed = client.get("/health", headers={"Origin": "https://agropulse.example.com"})
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(allowed.headers.get("access-control-allow-origin"), "https://agropulse.example.com")

            blocked = client.options(
                "/upload",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(blocked.status_code, 400)
            self.assertIsNone(blocked.headers.get("access-control-allow-origin"))


class ModelTrainingSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.model_dir = Path(self.tmp_dir.name)
        self.isolated_model = CropPriceModel(model_dir=self.model_dir, auto_init=True)
        self.orig_model = app_main.crop_model
        app_main.crop_model = self.isolated_model
        self.env_patch = patch.dict(os.environ, {"ADMIN_API_KEY": "test-admin-secret-key"}, clear=False)
        self.env_patch.start()
        self.client = TestClient(app_main.app)

    def tearDown(self):
        self.env_patch.stop()
        app_main.crop_model = self.orig_model
        self.tmp_dir.cleanup()

    def test_initial_model_reports_synthetic_baseline_and_persists(self):
        info = self.client.get("/model-info").json()
        self.assertEqual(info["training_source"], TRAINING_SOURCE_SYNTHETIC)
        self.assertTrue(info["is_synthetic"])

        pred = self.client.post(
            "/predict",
            json={"crop_name": "Wheat", "rainfall": 1000, "temperature": 25, "demand": 7.0, "region_id": 1},
        ).json()
        self.assertEqual(pred["training_source"], TRAINING_SOURCE_SYNTHETIC)
        self.assertTrue(pred["is_synthetic"])

        # Reload from disk into a fresh instance to confirm metadata persistence
        reloaded = CropPriceModel(model_dir=self.model_dir, auto_init=False)
        reloaded.load_all()
        self.assertEqual(reloaded.get_training_source(), TRAINING_SOURCE_SYNTHETIC)

    def test_uploaded_csv_updates_source_and_survives_reload(self):
        resp = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("market.csv", make_valid_csv(35), "text/csv")},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["training_source"], TRAINING_SOURCE_UPLOADED)

        info = self.client.get("/model-info").json()
        self.assertEqual(info["training_source"], TRAINING_SOURCE_UPLOADED)
        self.assertFalse(info["is_synthetic"])

        pred = self.client.post(
            "/predict",
            json={"crop_name": "Rice", "rainfall": 1100, "temperature": 26, "demand": 8.0, "region_id": 2},
        ).json()
        self.assertEqual(pred["training_source"], TRAINING_SOURCE_UPLOADED)
        self.assertFalse(pred["is_synthetic"])

        # Reload from disk into a fresh instance to confirm uploaded_csv survives save/load
        reloaded = CropPriceModel(model_dir=self.model_dir, auto_init=False)
        reloaded.load_all()
        self.assertEqual(reloaded.version, "2.1.0")
        self.assertEqual(reloaded.get_training_source(), TRAINING_SOURCE_UPLOADED)

    def test_legacy_metadata_without_training_source_loads_safely(self):
        meta = joblib.load(self.isolated_model.metadata_path)
        meta.pop("training_source", None)
        joblib.dump(meta, self.isolated_model.metadata_path)

        reloaded = CropPriceModel(model_dir=self.model_dir, auto_init=False)
        reloaded.load_all()
        self.assertEqual(reloaded.get_training_source(), TRAINING_SOURCE_SYNTHETIC)


if __name__ == "__main__":
    unittest.main()

