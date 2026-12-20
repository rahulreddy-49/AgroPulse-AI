"""Phase 3E.12 operational readiness, DB-health honesty, and SQLite safety tests."""

from __future__ import annotations

import concurrent.futures
from contextlib import closing
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.market_repository import MarketRepository, get_market_db_path
from services.statistical_forecast_service import StatisticalForecastService


class Phase3E12OperationalReadinessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp_dir.name) / "ops_test.db"
        self.repo = MarketRepository(db_path=self.db_path)
        start = date(2026, 1, 1)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            for i in range(55):
                modal = 2400.0 + (i % 7) * 20.0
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
                        "phase_3e12_test_fixture",
                        (start + timedelta(days=i)).isoformat(),
                        "Uttar Pradesh",
                        "Lucknow",
                        "Banthara APMC",
                        "Wheat",
                        "Dara",
                        "FAQ",
                        "wheat",
                        "mkt_banthara",
                        modal - 20.0,
                        modal + 20.0,
                        modal,
                        "INR/quintal",
                        "verified_official",
                        "2026-12-20T00:00:00+00:00",
                    ),
                )
            conn.commit()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_health_distinguishes_database_and_model_readiness(self) -> None:
        missing_db = Path(self.tmp_dir.name) / "does_not_exist.db"
        valid_svc = StatisticalForecastService(db_path=self.db_path)
        missing_svc = StatisticalForecastService(db_path=missing_db)

        with TestClient(app_main.create_app()) as client:
            with patch.object(app_main, "statistical_forecast_service", missing_svc):
                h_resp = client.get("/health")
                self.assertEqual(h_resp.status_code, 200)
                h_body = h_resp.json()
                self.assertEqual(h_body["status"], "degraded")
                self.assertTrue(h_body["app_ready"])
                self.assertFalse(h_body["database_ready"])
                self.assertFalse(h_body["forecast_service_ready"])
                self.assertIsNotNone(h_body["database_error"])
                self.assertNotIn("does_not_exist.db", h_body["database_error"])

                r_resp = client.get("/health/ready")
                self.assertEqual(r_resp.status_code, 503)
                self.assertEqual(r_resp.json()["status"], "unavailable")
                self.assertFalse(r_resp.json()["database_ready"])

            with patch.object(app_main, "statistical_forecast_service", valid_svc):
                with patch.object(app_main.crop_model, "model", None):
                    deg_resp = client.get("/health")
                    self.assertEqual(deg_resp.status_code, 200)
                    deg_body = deg_resp.json()
                    self.assertEqual(deg_body["status"], "degraded")
                    self.assertTrue(deg_body["database_ready"])
                    self.assertFalse(deg_body["model_loaded"])

                    # /health/ready distinguishes DB/app readiness from legacy model readiness
                    rdy_resp = client.get("/health/ready")
                    self.assertEqual(rdy_resp.status_code, 200)
                    self.assertTrue(rdy_resp.json()["database_ready"])
                    self.assertFalse(rdy_resp.json()["model_loaded"])

    def test_production_config_blocks_misconfigured_market_db_path_safely(self) -> None:
        bad_db = Path(self.tmp_dir.name) / "nonexistent_prod_secret_path.db"
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["https://agropulse.example.com"]',
                "ADMIN_API_KEY": "valid-prod-admin-key-999999",
                "SECRET_KEY": "valid-prod-secret-key-999999",
                "MARKET_DB_PATH": str(bad_db),
            },
            clear=False,
        ):
            status = app_main.get_production_config_status()
            self.assertFalse(status["valid"])
            self.assertEqual(status["missing_or_invalid_vars"], ["MARKET_DB_PATH"])
            with self.assertRaises(RuntimeError) as ctx:
                app_main.validate_production_config(strict=True)
            self.assertIn("MARKET_DB_PATH", str(ctx.exception))
            self.assertNotIn("valid-prod-admin-key", str(ctx.exception))
            self.assertNotIn("valid-prod-secret-key", str(ctx.exception))

    def test_get_market_db_path_supports_primary_and_fallback_env_var(self) -> None:
        with patch.dict(os.environ, {"MARKET_DB_PATH": "/tmp/a.db", "AGROPULSE_DB_PATH": "/tmp/b.db"}, clear=False):
            self.assertEqual(get_market_db_path(), Path("/tmp/a.db"))
        with patch.dict(os.environ, {"MARKET_DB_PATH": "", "AGROPULSE_DB_PATH": "/tmp/b.db"}, clear=False):
            self.assertEqual(get_market_db_path(), Path("/tmp/b.db"))

    def test_readonly_forecast_connection_enforces_query_only_and_busy_timeout(self) -> None:
        svc = StatisticalForecastService(db_path=self.db_path)
        conn = svc._open_readonly()
        try:
            self.assertEqual(conn.execute("PRAGMA busy_timeout;").fetchone()[0], 15000)
            self.assertEqual(conn.execute("PRAGMA query_only;").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM market_observations;")
        finally:
            conn.close()

    def test_wal_concurrent_reads_writes_and_online_backup_integrity(self) -> None:
        svc = StatisticalForecastService(db_path=self.db_path, cache_ttl_seconds=0.0)
        errors: list[str] = []
        stop = threading.Event()

        def reader() -> None:
            while not stop.is_set():
                try:
                    svc.get_series_forecasts(
                        market_id="mkt_banthara",
                        crop_id="wheat",
                        variety="Dara",
                        grade="FAQ",
                        horizons=[1, 3, 7],
                    )
                except Exception as exc:
                    errors.append(str(exc))

        readers = [threading.Thread(target=reader, daemon=True) for _ in range(4)]
        for t in readers:
            t.start()

        with closing(sqlite3.connect(self.db_path, timeout=15.0)) as wconn:
            wconn.execute("PRAGMA busy_timeout = 15000;")
            with wconn:
                wconn.execute(
                    """
                    INSERT INTO market_observations (
                        source_dataset_id, source_name, arrival_date, state, district, market,
                        commodity, variety, grade, canonical_crop_id, canonical_market_id,
                        min_price, max_price, modal_price, price_unit, verification_status, ingested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "35985678-0d79-46b4-9ed6-6f13308a1d24",
                        "phase_3e12_test_fixture",
                        "2026-03-10",
                        "Uttar Pradesh",
                        "Lucknow",
                        "Banthara APMC",
                        "Wheat",
                        "Dara",
                        "FAQ",
                        "wheat",
                        "mkt_banthara",
                        2450.0,
                        2520.0,
                        2490.0,
                        "INR/quintal",
                        "verified_official",
                        "2026-12-20T00:00:00+00:00",
                    ),
                )

        backup_file = Path(self.tmp_dir.name) / "wal_backup.db"
        with closing(sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True, timeout=15.0)) as src:
            with closing(sqlite3.connect(backup_file)) as dst:
                src.backup(dst)

        stop.set()
        for t in readers:
            t.join(timeout=5)

        self.assertEqual(errors, [])
        with closing(sqlite3.connect(backup_file)) as check_conn:
            self.assertEqual(check_conn.execute("PRAGMA integrity_check;").fetchall(), [("ok",)])
            self.assertEqual(check_conn.execute("PRAGMA foreign_key_check;").fetchall(), [])
            self.assertEqual(check_conn.execute("SELECT COUNT(*) FROM market_observations;").fetchone()[0], 56)


if __name__ == "__main__":
    unittest.main()
