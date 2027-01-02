"""Milestone 3 regression tests for Demand Score, Disease Scanner provenance, IN/US/FR coverage, and Tactical Consistency."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.gemini_service import _local_agronomic_synthesis
from services.groq_service import build_local_strategy
from services.weather_service import get_farming_advice


class Milestone3DataAccuracyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app_main.app)

    def test_advice_does_not_fabricate_demand_score_when_omitted(self) -> None:
        sample_weather = {
            "location": "Nizamabad",
            "temperature": 29.0,
            "humidity": 65,
            "wind_speed": 10.0,
            "rainfall_forecast": 1.5,
            "condition": "Partly Cloudy",
            "condition_icon": "02d",
            "uv_index": 5,
            "risk_level": "Low",
            "sunrise": "06:15 AM",
            "sunset": "06:30 PM",
            "last_updated": "2026-12-24 22:00:00",
        }

        async def mock_groq(weather_data, demand_score=None, trend="Unavailable", crop=None, best_crop=None):
            return build_local_strategy(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

        async def mock_gemini(weather_data, demand_score=None, trend="Unavailable", crop=None, best_crop=None):
            return _local_agronomic_synthesis(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

        with patch.object(app_main, "fetch_weather_data", return_value=sample_weather), \
             patch.object(app_main.groq_service, "get_farming_advice", side_effect=mock_groq), \
             patch.object(app_main.gemini_service, "get_farming_advice", side_effect=mock_gemini):
            resp = self.client.get("/advice", params={"location": "Nizamabad", "trend": "Unavailable", "crop": "Turmeric"})

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertFalse(body["demand_score_provided"])
        self.assertEqual(body["demand_status"], "UNAVAILABLE_IN_AGMARKNET")
        self.assertEqual(body["best_crop_method"], "WEATHER_HEURISTIC_ESTIMATE")
        combined_text = f"{body['advice']} {body['ai_insight']} {body['gemini_insight']} {body['profit_estimation']}"
        self.assertNotIn("7.5/10", combined_text)
        self.assertNotIn("/10", combined_text)
        self.assertIn("unavailable", combined_text.lower())

        # Genuine explicit demand score is respected when explicitly supplied
        explicit = get_farming_advice(sample_weather, demand_score=8.4, trend="Rising", crop="Turmeric")
        self.assertTrue(explicit["demand_score_provided"])
        self.assertEqual(explicit["demand_status"], "VERIFIED_SCORE_PROVIDED")
        self.assertIn("Market Peak Signal", explicit["advice"])

    def test_disease_detector_exposes_explicit_heuristic_simulation_provenance(self) -> None:
        png_1x1 = bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
            "0000000c4944415408d763f8ffff3f0005fe02fea73581840000000049454e44ae426082"
        )
        resp = self.client.post(
            "/api/ai/detect-disease",
            files={"file": ("leaf_sample.png", png_1x1, "image/png")},
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertEqual(payload["provenance_status"], "heuristic_simulation")
        self.assertEqual(payload["detection_method"], "filename_keyword_and_byte_hash_heuristic")
        self.assertTrue(payload["is_synthetic"])
        self.assertFalse(payload["is_verified_vision_model"])
        self.assertIn("heuristic / simulated", payload["disclaimer"].lower())
        self.assertIn("computer-vision", payload["disclaimer"].lower())

    def test_geo_market_counts_for_india_us_and_france_are_consistent(self) -> None:
        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        in_all = self.client.get("/geo/markets", params={"country_iso2": "IN", "limit": 1}).json()["total"]
        us_all = self.client.get("/geo/markets", params={"country_iso2": "US", "limit": 1}).json()["total"]
        fr_all = self.client.get("/geo/markets", params={"country_iso2": "FR", "limit": 1}).json()["total"]
        fr_coords = self.client.get(
            "/geo/markets", params={"country_iso2": "FR", "has_coordinates": "true", "limit": 1}
        ).json()["total"]

        self.assertGreater(in_all, 0)
        self.assertGreater(us_all, 0)
        self.assertGreater(fr_all, 0)
        self.assertEqual(fr_all, fr_coords)

        if has_curated_market_db(get_market_db_path()):
            # Verify India + US + FR do not drop below known imported market baseline
            self.assertGreaterEqual(in_all, 2327)
            self.assertEqual(us_all, 14)
            self.assertEqual(fr_all, 4)
        else:
            # Verify deterministic CI synthetic fixture contract
            self.assertEqual(in_all, 11)
            self.assertEqual(us_all, 1)
            self.assertEqual(fr_all, 1)


if __name__ == "__main__":
    unittest.main()
