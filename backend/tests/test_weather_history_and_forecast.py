import gc
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

import main as app_main
from services.external_data_repository import ExternalDataRepository
from services.weather_service import weather_cache


class WeatherHistoryAndForecastTests(unittest.TestCase):
    def setUp(self):
        weather_cache.clear()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_weather.db"
        self.repo = ExternalDataRepository(db_path=self.db_path)
        self._seed_db()

        self.orig_repo = app_main.external_data_repository
        app_main.external_data_repository = self.repo
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.external_data_repository = self.orig_repo
        weather_cache.clear()
        try:
            self.client.close()
        except Exception:
            pass
        gc.collect()
        self.tmp_dir.cleanup()

    def _seed_db(self):
        conn = sqlite3.connect(self.db_path)
        try:
            self._populate_seed_rows(conn)
            conn.commit()
        finally:
            conn.close()

    def _populate_seed_rows(self, conn: sqlite3.Connection):
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agricultural_markets (
                    market_id TEXT PRIMARY KEY,
                    country_iso2 TEXT,
                    admin_area_id TEXT,
                    admin_level_1 TEXT,
                    admin_level_2 TEXT,
                    market_name TEXT,
                    market_type TEXT,
                    aliases_json TEXT,
                    lat REAL,
                    lng REAL,
                    coordinate_granularity TEXT,
                    is_seed INTEGER,
                    agmarknet_verified INTEGER,
                    observation_count INTEGER,
                    source_id TEXT,
                    verification_status TEXT,
                    updated_at TEXT
                )
                """
            )
            conn.execute(
                """
                INSERT INTO agricultural_markets (
                    market_id, country_iso2, admin_level_1, admin_level_2, market_name, lat, lng, coordinate_granularity
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "india_telangana_nizamabad_nizamabad-turmeric-yard",
                    "IN",
                    "Telangana",
                    "Nizamabad",
                    "Nizamabad Turmeric Yard",
                    18.6725,
                    78.0941,
                    "district_centroid",
                ),
            )
            conn.execute(
                """
                INSERT INTO agricultural_markets (
                    market_id, country_iso2, admin_level_1, admin_level_2, market_name, lat, lng, coordinate_granularity
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                    "IN",
                    "Uttar Pradesh",
                    "Lucknow",
                    "Banthara APMC",
                    26.8305,
                    80.88996,
                    "district_centroid",
                ),
            )
            conn.execute(
                """
                INSERT INTO raw_ingestion_payloads (
                    source_id, request_signature, payload_sha256, http_status, fetched_at, content_type, raw_payload, validation_result
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "climate_nasa_power_agroclimatology",
                    "test_signature_nizamabad",
                    "dummysha256",
                    200,
                    "2026-12-16T00:00:00Z",
                    "application/json",
                    "{}",
                    "VALIDATED",
                ),
            )
            payload_id = conn.execute("SELECT id FROM raw_ingestion_payloads LIMIT 1").fetchone()[0]

            rows_day1 = [
                ("T2M", 26.4, "C"),
                ("T2M_MAX", 31.8, "C"),
                ("T2M_MIN", 20.1, "C"),
                ("PRECTOTCORR", 2.4, "mm/day"),
                ("RH2M", 68.0, "%"),
                ("WS10M", 3.1, "m/s"),
                ("GWETROOT", 0.54, "1"),
            ]
            # Day 2 deliberately omits PRECTOTCORR, WS10M, GWETROOT to verify nulls never become zero
            rows_day2 = [
                ("T2M", 27.1, "C"),
                ("T2M_MAX", 32.5, "C"),
                ("T2M_MIN", 21.0, "C"),
            ]
            rows_day3 = [
                ("T2M", 25.0, "C"),
                ("PRECTOTCORR", 0.0, "mm/day"),
            ]

            for obs_date, day_rows in [("2026-12-10", rows_day1), ("2026-12-11", rows_day2), ("2026-12-12", rows_day3)]:
                for param, val, unit in day_rows:
                    conn.execute(
                        """
                        INSERT INTO weather_daily_observations (
                            source_id, market_id, latitude, longitude, observation_date, parameter_name,
                            value, unit, coordinate_provenance, payload_id, payload_sha256,
                            fetch_timestamp, source_url, validation_status,
                            measurement_type, data_representation, observation_method, is_direct_station_measurement
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            "climate_nasa_power_agroclimatology",
                            "india_telangana_nizamabad_nizamabad-turmeric-yard",
                            18.6725,
                            78.0941,
                            obs_date,
                            param,
                            val,
                            unit,
                            "district_centroid|country=IN|lat=18.6725,lng=78.0941",
                            payload_id,
                            "dummysha256",
                            "2026-12-16T00:00:00Z",
                            "https://power.larc.nasa.gov/api/temporal/daily/point",
                            "VALIDATED",
                            "GRIDDED_SATELLITE_AND_REANALYSIS_MODEL",
                            "Gridded agroclimatology",
                            "NASA POWER Daily Point API",
                            0,
                        ),
                    )

    def test_exact_market_history_pivot_and_null_preservation(self):
        resp = self.client.get(
            "/weather/history",
            params={"market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()

        self.assertEqual(body["canonical_market_id"], "india_telangana_nizamabad_nizamabad-turmeric-yard")
        self.assertEqual(body["market_name"], "Nizamabad Turmeric Yard")
        self.assertFalse(body["is_direct_station_measurement"])
        self.assertEqual(body["source_type"], "gridded_satellite_model_agroclimatology")
        self.assertEqual(body["coordinate_source"], "district_centroid")
        self.assertIn("district centroid", body["coordinate_disclosure"].lower())
        self.assertEqual(body["observation_count"], 3)
        self.assertEqual(body["returned_dates"], 3)
        self.assertEqual(body["date_range"], {"start": "2026-12-10", "end": "2026-12-12"})
        self.assertIsNone(body["empty_reason"])

        series = body["daily_series"]
        self.assertEqual([d["date"] for d in series], ["2026-12-10", "2026-12-11", "2026-12-12"])
        self.assertEqual(series[0]["temp_avg_c"], 26.4)
        self.assertEqual(series[0]["rainfall_mm"], 2.4)
        self.assertEqual(series[0]["root_wetness"], 0.54)

        # Missing metrics on day 2 MUST remain null, NOT 0
        self.assertEqual(series[1]["temp_max_c"], 32.5)
        self.assertIsNone(series[1]["rainfall_mm"])
        self.assertIsNone(series[1]["humidity_pct"])
        self.assertIsNone(series[1]["wind_ms"])
        self.assertIsNone(series[1]["root_wetness"])
        # Explicit 0.0 rainfall on day 3 stays 0.0
        self.assertEqual(series[2]["rainfall_mm"], 0.0)

    def test_market_without_nasa_anchor_does_not_substitute_other_market(self):
        resp = self.client.get(
            "/weather/history",
            params={"market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["canonical_market_id"], "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc")
        self.assertEqual(body["market_name"], "Banthara APMC")
        self.assertEqual(body["observation_count"], 0)
        self.assertEqual(body["daily_series"], [])
        self.assertIsNotNone(body["empty_reason"])
        self.assertIn("never substituted", body["empty_reason"].lower())

        unknown = self.client.get("/weather/history", params={"market_id": "non_existent_market"})
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.json()["observation_count"], 0)
        self.assertTrue(unknown.json()["empty_reason"])

    def test_date_filters_pagination_and_validation_errors(self):
        filtered = self.client.get(
            "/weather/history",
            params={
                "market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                "date_from": "2026-12-11",
                "limit": 1,
                "offset": 0,
            },
        )
        self.assertEqual(filtered.status_code, 200)
        body = filtered.json()
        self.assertEqual(body["observation_count"], 2)
        self.assertEqual(body["returned_dates"], 1)
        self.assertTrue(body["pagination"]["has_more"])
        self.assertEqual(body["daily_series"][0]["date"], "2026-12-12")

        bad_date = self.client.get(
            "/weather/history",
            params={"market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard", "date_from": "12-2026"},
        )
        self.assertEqual(bad_date.status_code, 400)

        bad_range = self.client.get(
            "/weather/history",
            params={
                "market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                "date_from": "2026-12-12",
                "date_to": "2026-12-10",
            },
        )
        self.assertEqual(bad_range.status_code, 400)

        empty_id = self.client.get("/weather/history", params={"market_id": "   "})
        self.assertEqual(empty_id.status_code, 400)

    def test_open_meteo_seven_day_forecast_and_explicit_coordinates(self):
        forecast_resp = MagicMock()
        forecast_resp.json.return_value = {
            "timezone": "Asia/Kolkata",
            "current": {
                "time": "2026-12-24T09:30",
                "temperature_2m": 26.8,
                "relative_humidity_2m": 58,
                "weather_code": 2,
                "wind_speed_10m": 8.4,
            },
            "daily": {
                "time": [f"2026-12-{24 + i:02d}" for i in range(7)],
                "temperature_2m_max": [30.1, 30.5, 31.0, 29.8, 28.9, 29.2, 30.0],
                "temperature_2m_min": [16.2, 16.5, 17.0, 17.1, 16.0, 15.8, 16.1],
                "precipitation_sum": [0.0, 0.0, 1.2, 4.6, 0.0, 0.0, 0.3],
                "weather_code": [1, 2, 3, 61, 1, 0, 2],
                "uv_index_max": [6, 6, 5, 4, 7, 7, 6],
                "sunrise": ["2026-12-24T06:44"] * 7,
                "sunset": ["2026-12-24T17:48"] * 7,
            },
        }
        async_client = AsyncMock()
        async_client.get = AsyncMock(return_value=forecast_resp)
        async_ctx = MagicMock()
        async_ctx.__aenter__ = AsyncMock(return_value=async_client)
        async_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("services.weather_service.httpx.AsyncClient", return_value=async_ctx):
            resp = self.client.get(
                "/weather",
                params={
                    "location": "Nizamabad",
                    "lat": 18.6725,
                    "lng": 78.0941,
                    "coordinate_source": "district_centroid",
                },
            )

        self.assertEqual(resp.status_code, 200)
        wx = resp.json()
        # Skipped geocoding call because explicit coords were passed (only 1 httpx call)
        self.assertEqual(async_client.get.await_count, 1)
        self.assertEqual(wx["forecast_status"], "LIVE_FORECAST")
        self.assertEqual(wx["coordinate_source"], "district_centroid")
        self.assertEqual(wx["resolved_latitude"], 18.6725)
        self.assertEqual(wx["resolved_longitude"], 78.0941)
        self.assertEqual(wx["timezone"], "Asia/Kolkata")
        self.assertEqual(len(wx["forecast_daily"]), 7)
        self.assertEqual(wx["forecast_daily"][3]["condition"], "Light Rain")
        self.assertEqual(wx["forecast_daily"][3]["precipitation_mm"], 4.6)

    def test_open_meteo_failure_marks_forecast_unavailable_without_fake_curve(self):
        with patch("services.weather_service.httpx.AsyncClient", side_effect=RuntimeError("Timeout")):
            resp = self.client.get("/weather", params={"location": "Nizamabad"})

        self.assertEqual(resp.status_code, 200)
        wx = resp.json()
        self.assertTrue(wx["is_synthetic"])
        self.assertEqual(wx["data_classification"], "SYNTHETIC_DEMO_DATA")
        self.assertEqual(wx["forecast_status"], "FORECAST_UNAVAILABLE")
        self.assertEqual(wx["forecast_daily"], [])
        self.assertIn("unavailable", wx["forecast_error"].lower())


if __name__ == "__main__":
    unittest.main()
