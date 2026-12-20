"""Phase 3E.10 tests for production environment hardening and thread-safe catalog caching."""

from __future__ import annotations

import concurrent.futures
import contextlib
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.market_repository import MarketRepository
from services.statistical_forecast_service import StatisticalForecastService


class Phase3E10ProductionHardeningTests(unittest.TestCase):
    def test_production_config_validation_fails_closed_without_exposing_secrets(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": "",
                "ADMIN_API_KEY": "super-secret-value-not-for-logs",
                "SECRET_KEY": "another-secret-not-for-logs",
            },
            clear=False,
        ):
            status = app_main.get_production_config_status()
            self.assertFalse(status["valid"])
            self.assertEqual(status["missing_or_invalid_vars"], ["ALLOWED_ORIGINS"])
            with self.assertRaises(RuntimeError) as ctx:
                app_main.validate_production_config(strict=True)
            msg = str(ctx.exception)
            self.assertIn("ALLOWED_ORIGINS", msg)
            self.assertNotIn("super-secret-value", msg)
            self.assertNotIn("another-secret", msg)

        # Placeholder keys rejected in production
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["https://agropulse.example.com"]',
                "ADMIN_API_KEY": "change_this_to_a_strong_admin_api_key",
                "SECRET_KEY": "change_this_to_a_random_secret_key",
            },
            clear=False,
        ):
            status = app_main.get_production_config_status()
            self.assertFalse(status["valid"])
            self.assertIn("ADMIN_API_KEY", status["missing_or_invalid_vars"])
            self.assertIn("SECRET_KEY", status["missing_or_invalid_vars"])

        # Wildcard CORS rejected
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["*"]',
                "ADMIN_API_KEY": "valid-prod-admin-key-999999",
                "SECRET_KEY": "valid-prod-secret-key-999999",
            },
            clear=False,
        ):
            self.assertEqual(app_main.get_allowed_origins(), [])
            self.assertFalse(app_main.get_production_config_status()["valid"])

    def test_docs_exposure_and_startup_by_environment(self) -> None:
        # Development enables /docs and /redoc
        with patch.dict(os.environ, {"ENV": "development"}, clear=False):
            c_dev = TestClient(app_main.create_app())
            self.assertEqual(c_dev.get("/docs").status_code, 200)
            self.assertEqual(c_dev.get("/redoc").status_code, 200)

        # Production disables /docs and /redoc unless ENABLE_API_DOCS=true
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["https://agropulse.example.com"]',
                "ADMIN_API_KEY": "valid-prod-admin-key-999999",
                "SECRET_KEY": "valid-prod-secret-key-999999",
                "ENABLE_API_DOCS": "false",
            },
            clear=False,
        ):
            with TestClient(app_main.create_app()) as c_prod:
                self.assertEqual(c_prod.get("/health").status_code, 200)
                self.assertEqual(c_prod.get("/docs").status_code, 404)
                self.assertEqual(c_prod.get("/redoc").status_code, 404)
                self.assertEqual(c_prod.get("/openapi.json").status_code, 404)


class Phase3E10CatalogCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp_dir.name) / "cache_test.db"
        self.repo = MarketRepository(db_path=self.db_path)
        start = date(2026, 1, 1)
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            for i in range(55):
                modal = 2500.0 + (i % 10) * 15.0
                conn.execute(
                    """
                    INSERT INTO market_observations (
                        source_dataset_id, source_name, arrival_date, state, district, market,
                        commodity, variety, grade, canonical_crop_id, canonical_market_id,
                        min_price, max_price, modal_price, price_unit, verification_status, ingested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "35985678-0d79-46b4-9ed6-6f13308a1d24",
                        "data.gov.in AGMARKNET Historical",
                        (start + timedelta(days=i)).isoformat(),
                        "Uttar Pradesh",
                        "Lucknow",
                        "Banthara APMC",
                        "Wheat",
                        "Dara",
                        "FAQ",
                        "wheat",
                        "mkt_banthara",
                        modal - 25.0,
                        modal + 25.0,
                        modal,
                        "INR/quintal",
                        "verified_official",
                        "2026-12-20T00:00:00+00:00",
                    ),
                )
            conn.commit()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_cache_hit_miss_expiration_invalidation_and_db_change(self) -> None:
        svc = StatisticalForecastService(db_path=self.db_path, cache_ttl_seconds=0.25)

        first = svc.get_coverage_summary()
        second = svc.get_coverage_summary()
        self.assertEqual(first["total_verified_linked_observations"], 55)
        self.assertEqual(first["horizon_status_breakdown"], second["horizon_status_breakdown"])
        stats = svc.get_cache_stats()
        self.assertGreaterEqual(stats["hits"], 1)
        self.assertGreaterEqual(stats["misses"], 2)  # coverage + inner series

        # Explicit invalidation clears cached entries
        svc.invalidate_cache()
        self.assertEqual(svc.get_cache_stats()["current_entries"], 0)
        self.assertEqual(svc.get_cache_stats()["invalidations"], 1)

        # Wait past TTL expiration -> triggers fresh miss
        svc.get_coverage_summary()
        misses_before_ttl = svc.get_cache_stats()["misses"]
        time.sleep(0.32)
        svc.get_coverage_summary()
        self.assertGreater(svc.get_cache_stats()["misses"], misses_before_ttl)

        # Modifying SQLite automatically invalidates via file fingerprint without manual call
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO market_observations (
                    source_dataset_id, source_name, arrival_date, state, district, market,
                    commodity, variety, grade, canonical_crop_id, canonical_market_id,
                    min_price, max_price, modal_price, price_unit, verification_status, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "35985678-0d79-46b4-9ed6-6f13308a1d24",
                    "data.gov.in AGMARKNET Historical",
                    "2026-03-10",
                    "Uttar Pradesh",
                    "Lucknow",
                    "Banthara APMC",
                    "Wheat",
                    "Dara",
                    "FAQ",
                    "wheat",
                    "mkt_banthara",
                    2550.0,
                    2600.0,
                    2575.0,
                    "INR/quintal",
                    "verified_official",
                    "2026-12-20T00:00:00+00:00",
                ),
            )
            conn.commit()
        updated = svc.get_coverage_summary()
        self.assertEqual(updated["total_verified_linked_observations"], 56)

    def test_concurrent_cache_misses_coalesce_single_flight_and_errors_not_cached(self) -> None:
        svc = StatisticalForecastService(db_path=self.db_path, cache_ttl_seconds=30.0)
        compute_calls = 0
        orig_compute = svc._compute_coverage_summary

        def counted_compute():
            nonlocal compute_calls
            compute_calls += 1
            time.sleep(0.05)
            return orig_compute()

        with patch.object(svc, "_compute_coverage_summary", side_effect=counted_compute):
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: svc.get_coverage_summary(), range(8)))

        self.assertEqual(len(results), 8)
        self.assertEqual(compute_calls, 1)
        self.assertGreaterEqual(svc.get_cache_stats()["hits"], 7)

        # Transient DB failure must NOT be cached
        svc.invalidate_cache()
        with patch.object(svc, "_compute_coverage_summary", side_effect=sqlite3.OperationalError("simulated lock")):
            with self.assertRaises(sqlite3.OperationalError):
                svc.get_coverage_summary()
        self.assertEqual(svc._inflight_locks, {})
        recovered = svc.get_coverage_summary()
        self.assertEqual(recovered["total_verified_linked_observations"], 55)

    def test_production_db_cached_vs_uncached_parity(self) -> None:
        prod_db = BACKEND_DIR / "data" / "agropulse_market.db"
        if not prod_db.exists():
            self.skipTest("Production DB not present.")
        uncached = StatisticalForecastService(db_path=prod_db, cache_ttl_seconds=0.0)
        cached = StatisticalForecastService(db_path=prod_db, cache_ttl_seconds=60.0)
        c_cov = cached.get_coverage_summary()
        u_cov = uncached.get_coverage_summary()
        self.assertEqual(c_cov["total_verified_linked_observations"], u_cov["total_verified_linked_observations"])
        self.assertEqual(c_cov["total_verified_linked_series"], u_cov["total_verified_linked_series"])
        self.assertEqual(c_cov["horizon_status_breakdown"], u_cov["horizon_status_breakdown"])


if __name__ == "__main__":
    unittest.main()
