import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

import main as app_main
from schemas.prediction import DataClassification
from services import weather_service
from services.market_price_service import MarketPriceService
from services.market_repository import MarketRepository
from services.ml_service import CropPriceModel, TRAINING_SOURCE_SYNTHETIC, TRAINING_SOURCE_UPLOADED

VALID_CLASSIFICATIONS = {item.value for item in DataClassification}


class DataProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.isolated_model = CropPriceModel(model_dir=Path(self.tmp_dir.name), auto_init=True)
        self.orig_model = app_main.crop_model
        self.orig_price_svc = app_main.market_price_service
        app_main.crop_model = self.isolated_model
        app_main.market_price_service = MarketPriceService(
            repository=MarketRepository(db_path=Path(self.tmp_dir.name) / "empty_market.db")
        )
        weather_service.weather_cache.clear()
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.crop_model = self.orig_model
        app_main.market_price_service = self.orig_price_svc
        weather_service.weather_cache.clear()
        self.tmp_dir.cleanup()

    def test_price_and_arbitrage_endpoints_expose_synthetic_classification(self):
        market_resp = self.client.get(
            "/market-price",
            params={"crop": "Wheat", "country": "India", "state": "Punjab", "district": "Ludhiana", "market": "Khanna Grain Market"},
        )
        self.assertEqual(market_resp.status_code, 200)
        market_data = market_resp.json()
        self.assertIn(market_data["data_classification"], VALID_CLASSIFICATIONS)
        self.assertEqual(market_data["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertTrue(market_data["is_synthetic"])
        self.assertIsNone(market_data["as_of_date"])
        self.assertTrue(market_data["source_name"])
        self.assertIn("Not Real Market Prices", market_data["disclaimer"])

        legacy_resp = self.client.get("/market-data", params={"crop": "Rice"})
        self.assertEqual(legacy_resp.status_code, 200)
        legacy_data = legacy_resp.json()
        self.assertEqual(legacy_data["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertTrue(legacy_data["is_synthetic"])
        self.assertIsNone(legacy_data["as_of_date"])
        self.assertIn("Not Real Market Prices", legacy_data["disclaimer"])

        arb_resp = self.client.get("/api/ai/market-arbitrage", params={"crop": "Onion"})
        self.assertEqual(arb_resp.status_code, 200)
        arb_data = arb_resp.json()
        self.assertEqual(arb_data["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertTrue(arb_data["is_synthetic"])
        self.assertIsNone(arb_data["as_of_date"])
        self.assertIn("Not Real Market Prices", arb_data["disclaimer"])

    def test_predict_and_model_info_disclose_synthetic_training(self):
        pred_resp = self.client.post(
            "/predict",
            json={"crop_name": "Wheat", "rainfall": 1000, "temperature": 25, "demand": 7.0, "region_id": 1},
        )
        self.assertEqual(pred_resp.status_code, 200)
        pred = pred_resp.json()
        self.assertEqual(pred["data_classification"], "MODEL_PREDICTION")
        self.assertEqual(pred["training_source"], TRAINING_SOURCE_SYNTHETIC)
        self.assertEqual(pred["provenance_status"], "synthetic")
        self.assertFalse(pred["is_verified_real_data"])
        self.assertTrue(pred["is_synthetic"])
        self.assertIn("Synthetic Data", pred["disclaimer"])
        self.assertIsNone(pred["as_of_date"])
        self.assertTrue(pred["model_updated_at"])

        info_resp = self.client.get("/model-info")
        self.assertEqual(info_resp.status_code, 200)
        info = info_resp.json()
        self.assertEqual(info["data_classification"], "MODEL_PREDICTION")
        self.assertEqual(info["training_source"], TRAINING_SOURCE_SYNTHETIC)
        self.assertEqual(info["provenance_status"], "synthetic")
        self.assertFalse(info["is_verified_real_data"])
        self.assertTrue(info["is_synthetic"])
        self.assertIsNone(info["as_of_date"])
        self.assertTrue(info["model_updated_at"])
        self.assertIn("Synthetic Data", info["disclaimer"])

    def test_uploaded_csv_is_classified_unverified_and_as_of_date_remains_unknown(self):
        rng = random.Random(77)
        lines = ["rainfall,temperature,demand,region_id,price"]
        for _ in range(30):
            rain = round(rng.uniform(400, 1800), 1)
            temp = round(rng.uniform(15, 38), 1)
            dem = round(rng.uniform(2.0, 9.5), 2)
            reg = rng.randint(0, 5)
            price = round(2350 + dem * 235 - 0.0012 * ((rain - 1050) ** 2) - 4.5 * ((temp - 25) ** 2) + reg * 110, 2)
            lines.append(f"{rain},{temp},{dem},{reg},{price}")
        csv_bytes = "\n".join(lines).encode("utf-8")

        with patch.dict(os.environ, {"ADMIN_API_KEY": "test-prov-key"}, clear=False):
            upload_resp = self.client.post(
                "/upload",
                headers={"X-Admin-API-Key": "test-prov-key"},
                files={"file": ("user_data.csv", csv_bytes, "text/csv")},
            )
        self.assertEqual(upload_resp.status_code, 200)
        up = upload_resp.json()
        self.assertEqual(up["training_source"], TRAINING_SOURCE_UPLOADED)
        self.assertEqual(up["provenance_status"], "user_uploaded_unverified")
        self.assertFalse(up["is_verified_real_data"])

        info = self.client.get("/model-info").json()
        self.assertEqual(info["training_source"], TRAINING_SOURCE_UPLOADED)
        self.assertEqual(info["provenance_status"], "user_uploaded_unverified")
        self.assertFalse(info["is_verified_real_data"])
        self.assertFalse(info["is_synthetic"])
        self.assertIsNone(info["as_of_date"])
        self.assertTrue(info["model_updated_at"])
        self.assertIn("Unverified", info["source_name"])

        pred = self.client.post(
            "/predict",
            json={"crop_name": "Wheat", "rainfall": 1000, "temperature": 25, "demand": 7.0, "region_id": 1},
        ).json()
        self.assertEqual(pred["data_classification"], "MODEL_PREDICTION")
        self.assertEqual(pred["provenance_status"], "user_uploaded_unverified")
        self.assertFalse(pred["is_verified_real_data"])
        self.assertIsNone(pred["as_of_date"])
        self.assertTrue(pred["model_updated_at"])
        self.assertIn("Unverified", pred["disclaimer"])

    def test_weather_fallback_is_marked_synthetic_demo_data(self):
        with patch("services.weather_service.httpx.AsyncClient", side_effect=RuntimeError("Network disabled")):
            resp = self.client.get("/weather", params={"location": "Hyderabad"})

        self.assertEqual(resp.status_code, 200)
        wx = resp.json()
        self.assertEqual(wx["source"], "regional-model")
        self.assertEqual(wx["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertTrue(wx["is_synthetic"])
        self.assertIsNone(wx["as_of_date"])
        self.assertIn("Weather Fallback", wx["disclaimer"])

    def test_live_open_meteo_weather_is_not_mislabeled_synthetic(self):
        geo_response = MagicMock()
        geo_response.json.return_value = {
            "results": [
                {
                    "name": "Hyderabad",
                    "admin1": "Telangana",
                    "country": "India",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                }
            ]
        }
        forecast_response = MagicMock()
        forecast_response.json.return_value = {
            "current": {
                "time": "2026-12-10T11:30",
                "temperature_2m": 29.4,
                "relative_humidity_2m": 52,
                "weather_code": 1,
                "wind_speed_10m": 11.2,
            },
            "daily": {
                "uv_index_max": [6],
                "precipitation_sum": [0.0],
                "sunrise": ["2026-12-10T06:34"],
                "sunset": ["2026-12-10T17:43"],
            },
        }

        async_client = AsyncMock()
        async_client.get = AsyncMock(side_effect=[geo_response, forecast_response])
        async_ctx = MagicMock()
        async_ctx.__aenter__ = AsyncMock(return_value=async_client)
        async_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("services.weather_service.httpx.AsyncClient", return_value=async_ctx):
            resp = self.client.get("/weather", params={"location": "Hyderabad"})

        self.assertEqual(resp.status_code, 200)
        wx = resp.json()
        self.assertEqual(wx["source"], "open-meteo-live")
        self.assertFalse(wx["is_synthetic"])
        self.assertIsNone(wx["data_classification"])
        self.assertEqual(wx["source_name"], "Open-Meteo Geocoding & Forecast API")
        self.assertEqual(wx["as_of_date"], "2026-12-10T11:30")
        self.assertIn("Open-Meteo", wx["disclaimer"])


if __name__ == "__main__":
    unittest.main()

