"""Phase 3E.13 unit tests for staging strict config parity, MODEL_STORAGE_PATH, and LOG_LEVEL."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.ml_service import CropPriceModel, MODEL_DIR, get_model_storage_dir


class Phase3E13StagingReadinessTests(unittest.TestCase):
    def test_staging_env_enforces_strict_fail_closed_security_and_docs_hiding(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ENV": "staging",
                "ALLOWED_ORIGINS": "",
                "ADMIN_API_KEY": "staging-secret-key-not-logged-999999",
                "SECRET_KEY": "staging-app-secret-not-logged-999999",
            },
            clear=False,
        ):
            status = app_main.get_production_config_status()
            self.assertEqual(status["env"], "staging")
            self.assertFalse(status["valid"])
            self.assertFalse(status["api_docs_enabled"])
            self.assertEqual(status["missing_or_invalid_vars"], ["ALLOWED_ORIGINS"])
            self.assertEqual(app_main.get_allowed_origins(), [])
            with self.assertRaises(RuntimeError) as ctx:
                app_main.validate_production_config(strict=True)
            self.assertNotIn("staging-secret-key", str(ctx.exception))

        # Valid staging config allows startup cleanly with /docs disabled
        with patch.dict(
            os.environ,
            {
                "ENV": "staging",
                "ALLOWED_ORIGINS": '["https://staging.agropulse.example"]',
                "ADMIN_API_KEY": "staging-secret-key-not-logged-999999",
                "SECRET_KEY": "staging-app-secret-not-logged-999999",
                "ENABLE_API_DOCS": "false",
            },
            clear=False,
        ):
            with TestClient(app_main.create_app()) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                self.assertEqual(client.get("/docs").status_code, 404)
                self.assertEqual(client.get("/openapi.json").status_code, 404)

    def test_model_storage_path_env_override_loads_without_mutating_repo_artifacts(self) -> None:
        import hashlib
        import joblib

        with patch.dict(os.environ, {"MODEL_STORAGE_PATH": ""}, clear=False):
            self.assertEqual(get_model_storage_dir(), MODEL_DIR)

        prod_hashes = {
            fname: hashlib.sha256((MODEL_DIR / fname).read_bytes()).hexdigest()
            for fname in ("crop_price_v2.joblib", "scaler_v2.joblib", "metadata_v2.joblib")
        }

        isolated_version = "9.9.9-isolated-test"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            custom_dir = Path(tmpdir) / "models"
            custom_dir.mkdir(parents=True, exist_ok=True)

            # Seed an isolated synthetic baseline inside tmpdir rather than copying or assuming production version
            seeded = CropPriceModel(model_dir=custom_dir, auto_init=True)
            seeded_meta = dict(seeded.metadata)
            seeded_meta["version"] = isolated_version
            seeded_meta["samples"] = 42
            joblib.dump(seeded_meta, custom_dir / "metadata_v2.joblib")

            with patch.dict(os.environ, {"MODEL_STORAGE_PATH": str(custom_dir)}, clear=False):
                self.assertEqual(get_model_storage_dir(), custom_dir)
                m = CropPriceModel(auto_init=False)
                m.load_all()
                self.assertEqual(m.model_dir, custom_dir)
                self.assertIsNotNone(m.model)
                self.assertIsNotNone(m.scaler)
                self.assertEqual(m.version, isolated_version)
                self.assertEqual(int(m.metadata["samples"]), 42)
                pred = m.predict(crop_name="Wheat", rainfall=650.0, temperature=24.0, demand=7.0, region_id=12)
                self.assertGreater(pred["predicted_price_inr"], 0.0)

        # Verify repository production model artifacts remained completely unmodified
        for fname, before_sha in prod_hashes.items():
            after_sha = hashlib.sha256((MODEL_DIR / fname).read_bytes()).hexdigest()
            self.assertEqual(after_sha, before_sha, f"Production artifact {fname} was unexpectedly mutated")


if __name__ == "__main__":
    unittest.main()
