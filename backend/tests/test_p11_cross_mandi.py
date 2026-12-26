"""
P1.1 Real Cross-Mandi Market Intelligence & Price Spread Tests.
"""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.cross_mandi_service import CrossMandiIntelligenceService
from services.market_repository import MarketRepository
from services.rate_limiter import RateLimitConfig, RateLimiter


class P11CrossMandiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp_dir.name) / "test_p11_market.db"
        self.repo = MarketRepository(db_path=self.db_path)
        self._seed_fixture_db()

        self.svc = CrossMandiIntelligenceService(db_path=self.db_path)
        self.orig_svc = app_main.cross_mandi_service
        app_main.cross_mandi_service = self.svc
        self.app = app_main.create_app()
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        app_main.cross_mandi_service = self.orig_svc
        self.tmp_dir.cleanup()

    def _seed_fixture_db(self) -> None:
        with self.repo._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agricultural_markets (
                    market_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    admin_area_id TEXT,
                    admin_level_1 TEXT NOT NULL,
                    admin_level_2 TEXT NOT NULL DEFAULT '',
                    market_name TEXT NOT NULL,
                    market_type TEXT NOT NULL DEFAULT 'apmc_mandi',
                    aliases_json TEXT NOT NULL DEFAULT '[]',
                    lat REAL,
                    lng REAL,
                    coordinate_granularity TEXT NOT NULL DEFAULT 'none',
                    is_seed INTEGER NOT NULL DEFAULT 0,
                    agmarknet_verified INTEGER NOT NULL DEFAULT 0,
                    observation_count INTEGER NOT NULL DEFAULT 0,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            markets = [
                ("MKT_SANGLI", "IN", None, "Maharashtra", "Sangli", "APMC Sangli", 16.8524, 74.5815, "city", "agmarknet", "VERIFIED"),
                ("MKT_NIZAMABAD", "IN", None, "Telangana", "Nizamabad", "APMC Nizamabad", 18.6725, 78.0941, "city", "agmarknet", "VERIFIED"),
                ("MKT_NO_COORDS", "IN", None, "Madhya Pradesh", "Sehore", "APMC Sehore", None, None, "none", "agmarknet", "VERIFIED"),
                ("MKT_STALE", "IN", None, "Rajasthan", "Kota", "APMC Kota", 25.2138, 75.8648, "city", "agmarknet", "VERIFIED"),
            ]
            for mid, iso, aid, s, d, n, lat, lng, gran, src, ver in markets:
                conn.execute(
                    """
                    INSERT INTO agricultural_markets (
                        market_id, country_iso2, admin_area_id, admin_level_1, admin_level_2,
                        market_name, lat, lng, coordinate_granularity, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2026-12-18T00:00:00Z')
                    """,
                    (mid, iso, aid, s, d, n, lat, lng, gran, src, ver),
                )

            obs = [
                # Wheat / Dara / FAQ across 3 fresh markets (including INR/kg conversion & duplicate row!)
                ("2026-12-10", "Maharashtra", "Sangli", "APMC Sangli", "Wheat", "Dara", "FAQ", "wheat", "MKT_SANGLI", 3000, 3400, 3200, "INR/quintal", "2026-12-10T01:00:00Z"),
                ("2026-12-09", "Maharashtra", "Sangli", "APMC Sangli", "Wheat", "Dara", "FAQ", "wheat", "MKT_SANGLI", 2950, 3350, 3100, "INR/quintal", "2026-12-09T01:00:00Z"),
                # Duplicate same date/market/variety/grade with newer ingested_at should deduplicate cleanly
                ("2026-12-10", "Telangana", "Nizamabad", "APMC Nizamabad", "Wheat", "Dara", "FAQ", "wheat", "MKT_NIZAMABAD", 27.0, 29.0, 28.0, "INR/kg", "2026-12-10T02:00:00Z"),
                ("2026-12-10", "Madhya Pradesh", "Sehore", "APMC Sehore", "Wheat", "Dara", "FAQ", "wheat", "MKT_NO_COORDS", 2500, 2700, 2600, "INR/quintal", "2026-12-10T01:00:00Z"),
                # Different variety (Sharbati / FAQ) must stay strictly separated
                ("2026-12-10", "Maharashtra", "Sangli", "APMC Sangli", "Wheat", "Sharbati", "FAQ", "wheat", "MKT_SANGLI", 4100, 4500, 4300, "INR/quintal", "2026-12-10T01:00:00Z"),
                # Incompatible unit (INR/piece) on separate date must be rejected & excluded
                ("2026-12-09", "Telangana", "Nizamabad", "APMC Nizamabad", "Wheat", "Dara", "FAQ", "wheat", "MKT_NIZAMABAD", 12, 15, 14, "INR/piece", "2026-12-09T01:00:00Z"),
                # Older observation outside 14d pair gap (2026-11-20 is 20 days before 2026-12-10)
                ("2026-11-20", "Rajasthan", "Kota", "APMC Kota", "Wheat", "Dara", "FAQ", "wheat", "MKT_STALE", 2400, 2550, 2500, "INR/quintal", "2026-11-20T01:00:00Z"),
                # Single-market crop (insufficient for cross-mandi comparison)
                ("2026-12-10", "Maharashtra", "Sangli", "APMC Sangli", "Rice", "Basmati", "FAQ", "rice", "MKT_SANGLI", 6000, 6500, 6200, "INR/quintal", "2026-12-10T01:00:00Z"),
                # All-incompatible-unit crop
                ("2026-12-10", "Maharashtra", "Sangli", "APMC Sangli", "Coconut", "Other", "FAQ", "coconut", "MKT_SANGLI", 20, 30, 25, "INR/piece", "2026-12-10T01:00:00Z"),
                # Stale 2024 crop
                ("2024-06-06", "Maharashtra", "Sangli", "APMC Sangli", "Eggplant", "Local", "FAQ", "eggplant", "MKT_SANGLI", 1200, 1600, 1400, "INR/quintal", "2024-06-06T01:00:00Z"),
                ("2024-06-06", "Telangana", "Nizamabad", "APMC Nizamabad", "Eggplant", "Local", "FAQ", "eggplant", "MKT_NIZAMABAD", 1500, 1900, 1700, "INR/quintal", "2024-06-06T01:00:00Z"),
            ]
            for row in obs:
                conn.execute(
                    """
                    INSERT INTO market_observations (
                        arrival_date, state, district, market, commodity, variety, grade,
                        canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                        price_unit, source_dataset_id, source_name, ingested_at, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'test_src', 'Test AGMARKNET', ?, 'verified_official')
                    """,
                    row,
                )

            # Bypass CHECK constraint in a disposable copy? No, insert invalid modal_price via temp table without check?
            # Actually market_observations has CHECK(min_price > 0), so test non-positive via SQLite without check in dedicated test!

    def test_comparable_spread_unit_conversion_coords_and_exclusions(self) -> None:
        resp = self.client.get("/markets/compare", params={"crop": "wheat", "freshness_days": 30})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()

        self.assertEqual(body["status"], "AVAILABLE")
        self.assertEqual(body["query_context"]["variety"], "Dara")
        self.assertEqual(body["query_context"]["grade"], "FAQ")
        self.assertEqual(body["query_context"]["matched_unit"], "INR/quintal")
        self.assertFalse(body["provenance"]["is_synthetic"])
        self.assertEqual(body["provenance"]["data_classification"], "HISTORICAL_OBSERVATION")

        # Spread calculations across 4 markets in 30d window:
        # Sangli=3200, Nizamabad=2800 (converted 28 INR/kg -> 2800 INR/quintal), Sehore=2600, Kota=2500
        summary = body["spread_summary"]
        self.assertEqual(summary["comparable_market_count"], 4)
        self.assertEqual(summary["highest_price"], 3200.0)
        self.assertEqual(summary["highest_market_name"], "APMC Sangli")
        self.assertEqual(summary["lowest_price"], 2500.0)
        self.assertEqual(summary["lowest_market_name"], "APMC Kota")
        self.assertEqual(summary["absolute_spread"], 700.0)
        self.assertEqual(summary["percentage_spread"], 28.0)
        self.assertAlmostEqual(summary["mean_price"], 2775.0, places=2)
        self.assertAlmostEqual(summary["median_price"], 2700.0, places=2)

        # Incompatible INR/piece & Sharbati variety disclosed in exclusions
        exclusions_text = " ".join(body["exclusions"])
        self.assertIn("INR/piece", exclusions_text)
        self.assertIn("Sharbati", " ".join(g["variety"] for g in body["available_variety_groups"]))
        self.assertIn("differed by more than 14 day(s)", exclusions_text)

        # Opportunity pairs: Kota (2026-11-20) excluded from 14d pairing with 2026-12-10;
        # Sangli <-> Nizamabad has verified coords -> distance_km > 0;
        # Sangli <-> Sehore has unverified Sehore coords -> distance_km is None!
        opps = body["opportunities"]
        self.assertTrue(len(opps) >= 2)
        verified_pair = next(
            o for o in opps if o["origin_market_name"] == "APMC Nizamabad" and o["destination_market_name"] == "APMC Sangli"
        )
        self.assertEqual(verified_pair["observed_price_difference"], 400.0)
        self.assertEqual(verified_pair["geographic_confidence"], "VERIFIED_BOTH")
        self.assertIsNotNone(verified_pair["distance_km"])
        self.assertIn("not net profit", verified_pair["profit_disclaimer"].lower())

        unverified_pair = next(
            o for o in opps if o["origin_market_name"] == "APMC Sehore" and o["destination_market_name"] == "APMC Sangli"
        )
        self.assertEqual(unverified_pair["geographic_confidence"], "VERIFIED_ONE")
        self.assertIsNone(unverified_pair["distance_km"])

    def test_variety_rejection_incompatible_units_freshness_insufficient_and_validation(self) -> None:
        # 1. Explicit single-market variety returns INSUFFICIENT_DATA (< 2 markets)
        sharbati = self.client.get("/markets/compare", params={"crop": "wheat", "variety": "Sharbati", "freshness_days": 30})
        self.assertEqual(sharbati.status_code, 200)
        self.assertEqual(sharbati.json()["status"], "INSUFFICIENT_DATA")

        # 2. Non-existent variety returns NO_MATCH with available cohorts
        missing_var = self.client.get("/markets/compare", params={"crop": "wheat", "variety": "NonExistentVar"})
        self.assertEqual(missing_var.status_code, 200)
        self.assertEqual(missing_var.json()["status"], "NO_MATCH")
        self.assertTrue(len(missing_var.json()["available_variety_groups"]) >= 2)

        # 3. All-incompatible-unit crop rejected cleanly
        coconut = self.client.get("/markets/compare", params={"crop": "coconut", "freshness_days": 30})
        self.assertEqual(coconut.status_code, 200)
        self.assertEqual(coconut.json()["status"], "INSUFFICIENT_DATA")
        self.assertIn("incompatible price units", coconut.json()["status_reason"].lower())

        # 4. Freshness window excludes 2024 eggplant at 30d, includes at 1095d
        egg_30 = self.client.get("/markets/compare", params={"crop": "eggplant", "freshness_days": 30})
        self.assertEqual(egg_30.status_code, 200)
        self.assertEqual(egg_30.json()["status"], "INSUFFICIENT_DATA")

        egg_hist = self.client.get("/markets/compare", params={"crop": "eggplant", "freshness_days": 1095})
        self.assertEqual(egg_hist.status_code, 200)
        self.assertEqual(egg_hist.json()["status"], "AVAILABLE")
        self.assertEqual(egg_hist.json()["spread_summary"]["absolute_spread"], 300.0)

        # 5. Date range validation errors -> 400
        self.assertEqual(
            self.client.get("/markets/compare", params={"crop": "wheat", "date_from": "2026-12-15", "date_to": "2026-12-01"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/markets/compare", params={"crop": "wheat", "date_from": "bad-date"}).status_code,
            400,
        )

    def test_duplicate_dedup_invalid_prices_commodities_trends_and_rate_limit(self) -> None:
        # Insert duplicate & zero/negative rows in a schema without CHECK constraint to verify defensive filtering & dedup
        no_check_db = Path(self.tmp_dir.name) / "nocheck.db"
        conn = sqlite3.connect(str(no_check_db))
        conn.executescript(
            """
            CREATE TABLE agricultural_markets (
                market_id TEXT PRIMARY KEY, country_iso2 TEXT, admin_area_id TEXT, admin_level_1 TEXT,
                admin_level_2 TEXT, market_name TEXT, lat REAL, lng REAL, coordinate_granularity TEXT,
                source_id TEXT, verification_status TEXT, updated_at TEXT
            );
            CREATE TABLE market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                arrival_date TEXT, state TEXT, district TEXT, market TEXT, commodity TEXT,
                variety TEXT, grade TEXT, canonical_crop_id TEXT, canonical_market_id TEXT,
                min_price REAL, max_price REAL, modal_price REAL, price_unit TEXT,
                source_dataset_id TEXT, source_name TEXT, ingested_at TEXT, verification_status TEXT
            );
            INSERT INTO market_observations VALUES
              (1, '2026-12-10', 'S1', 'D1', 'M1', 'Maize', 'Yellow', 'FAQ', 'maize', NULL, 2000, 2200, 2100, 'INR/quintal', 'src', 'AGMARKNET', '2026-12-10T01:00:00Z', 'verified_official'),
              (2, '2026-12-10', 'S1', 'D1', 'M1', 'Maize', 'Yellow', 'FAQ', 'maize', NULL, 2000, 2200, 2150, 'INR/quintal', 'src', 'AGMARKNET', '2026-12-10T05:00:00Z', 'verified_official'),
              (3, '2026-12-10', 'S2', 'D2', 'M2', 'Maize', 'Yellow', 'FAQ', 'maize', NULL, 2400, 2600, 2500, 'INR/quintal', 'src', 'AGMARKNET', '2026-12-10T01:00:00Z', 'verified_official'),
              (4, '2026-12-10', 'S3', 'D3', 'M3', 'Maize', 'Yellow', 'FAQ', 'maize', NULL, 0, 100, -50, 'INR/quintal', 'src', 'AGMARKNET', '2026-12-10T01:00:00Z', 'verified_official');
            """
        )
        conn.commit()
        conn.close()

        nc_svc = CrossMandiIntelligenceService(db_path=no_check_db)
        res = nc_svc.compare_markets(crop="maize", freshness_days=30)
        self.assertEqual(res["status"], "AVAILABLE")
        # Latest duplicate id=2 (2150) kept over id=1 (2100); invalid negative row id=4 excluded
        self.assertEqual(res["spread_summary"]["comparable_market_count"], 2)
        self.assertEqual(res["spread_summary"]["lowest_price"], 2150.0)
        self.assertEqual(res["spread_summary"]["highest_price"], 2500.0)
        self.assertEqual(res["spread_summary"]["absolute_spread"], 350.0)
        self.assertIn("Deduplicated 1 duplicate", " ".join(res["exclusions"]))
        self.assertIn("Excluded 1 observation(s)", " ".join(res["exclusions"]))

        # Commodities and trends endpoints
        comm = self.client.get("/markets/compare/commodities").json()
        self.assertGreaterEqual(comm["total"], 2)
        trends = self.client.get("/markets/compare/trends", params={"crop": "wheat", "freshness_days": 30}).json()
        self.assertEqual(trends["status"], "AVAILABLE")
        self.assertGreaterEqual(len(trends["series"]), 2)

        # Rate limiting enforcement (2 allowed, 3rd -> 429)
        app_main.cross_mandi_service = self.svc
        limited_app = app_main.create_app()
        limited_app.state.rate_limiter = RateLimiter(RateLimitConfig(market_compare_limit=2))
        rl_client = TestClient(limited_app)
        self.assertEqual(rl_client.get("/markets/compare", params={"crop": "wheat"}).status_code, 200)
        self.assertEqual(rl_client.get("/markets/compare", params={"crop": "wheat"}).status_code, 200)
        blocked = rl_client.get("/markets/compare", params={"crop": "wheat"})
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked.headers)

        # Missing DB returns 503 cleanly
        app_main.cross_mandi_service = CrossMandiIntelligenceService(db_path=Path(self.tmp_dir.name) / "missing.db")
        self.assertEqual(self.client.get("/markets/compare", params={"crop": "wheat"}).status_code, 503)


if __name__ == "__main__":
    unittest.main()
