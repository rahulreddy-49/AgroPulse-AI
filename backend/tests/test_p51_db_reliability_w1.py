"""Phase 2 P5.1 Workstream 1 — SQLite Reliability Snapshot & Health-Path Decoupling Tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.app_db import AppDatabase, probe_sqlite_state
from services.auth_service import AuthService
from services.db_reliability_service import DatabaseReliabilityService
from services.statistical_forecast_service import StatisticalForecastService
from services.rate_limiter import RateLimitConfig, RateLimiter
from services.rbac import Role


def _create_isolated_market_db(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                arrival_date TEXT NOT NULL,
                commodity TEXT NOT NULL,
                state TEXT NOT NULL,
                market_name TEXT NOT NULL,
                modal_price REAL NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE quarantined_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reason TEXT
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE rejected_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reason TEXT
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE ingestion_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                status TEXT
            );
            """
        )
        conn.execute(
            "INSERT INTO market_observations (arrival_date, commodity, state, market_name, modal_price) "
            "VALUES ('2026-12-18', 'Turmeric', 'Telangana', 'Nizamabad', 16006.0);"
        )
        conn.commit()
    finally:
        conn.close()


class P51Workstream1ReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_dir.name)
        self.app_db = AppDatabase(db_path=self.tmp_root / "test_p51_app.db")
        self.auth_svc = AuthService(app_db=self.app_db)
        self.market_db_path = self.tmp_root / "test_p51_market.db"
        _create_isolated_market_db(self.market_db_path)

        self.admin_user = self.auth_svc.bootstrap_admin(
            email="p51admin@agropulse.local",
            password="AdminPassword!51",
            display_name="P51 Admin",
        )
        self.farmer_user = self.auth_svc.register_farmer(
            email="p51farmer@agropulse.local",
            password="FarmerPassword!51",
            display_name="P51 Farmer",
        )
        self.admin_token = self.auth_svc.authenticate_and_create_session(
            email="p51admin@agropulse.local",
            password="AdminPassword!51",
        )["access_token"]
        self.farmer_token = self.auth_svc.authenticate_and_create_session(
            email="p51farmer@agropulse.local",
            password="FarmerPassword!51",
        )["access_token"]

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_snapshot_lifecycle_dedup_stale_and_failure_latching(self) -> None:
        clock = [1000.0]
        scan_gate = threading.Event()
        scan_calls = {"count": 0}
        market_probe_result = {
            "exists": True,
            "journal_mode": "wal",
            "integrity": "ok",
            "foreign_key_issues": 0,
        }

        def slow_market_probe(_path: Path) -> dict:
            scan_calls["count"] += 1
            scan_gate.wait(timeout=3.0)
            return dict(market_probe_result)

        svc = DatabaseReliabilityService(
            app_db_provider=lambda: self.app_db,
            market_db_path_provider=lambda: self.market_db_path,
            snapshot_ttl_seconds=30.0,
            probe_market_fn=slow_market_probe,
            monotonic_fn=lambda: clock[0],
        )

        # 1. Cold initial state is NOT_CHECKED
        snap0 = svc.get_snapshot()
        self.assertEqual(snap0["status"], "NOT_CHECKED")
        self.assertEqual(snap0["scan_state"], "IDLE")
        self.assertFalse(snap0["fresh"])
        self.assertFalse(snap0["stale"])

        # 2. First trigger starts scan; second concurrent trigger deduplicates cleanly
        r1 = svc.trigger_background_scan(source="test_first")
        r2 = svc.trigger_background_scan(source="test_duplicate")
        self.assertTrue(r1["started"])
        self.assertFalse(r1["already_running"])
        self.assertFalse(r2["started"])
        self.assertTrue(r2["already_running"])
        self.assertEqual(svc.get_snapshot()["status"], "RUNNING")
        self.assertEqual(svc.get_snapshot()["scan_state"], "RUNNING")

        # 3. Release gate -> HEALTHY
        scan_gate.set()
        self.assertTrue(svc.wait_for_scan(timeout_seconds=3.0))
        self.assertEqual(scan_calls["count"], 1)
        healthy = svc.get_snapshot()
        self.assertEqual(healthy["status"], "HEALTHY")
        self.assertTrue(healthy["fresh"])
        self.assertFalse(healthy["stale"])
        self.assertIsNotNone(healthy["last_succeeded_at"])

        # 4. Advance monotonic clock past TTL -> STALE (old HEALTHY cannot pose as fresh)
        clock[0] += 31.0
        stale = svc.get_snapshot()
        self.assertEqual(stale["status"], "STALE")
        self.assertFalse(stale["fresh"])
        self.assertTrue(stale["stale"])

        # 5. Failed scan (with sensitive path/password exception) sets FAILED, sanitizes error,
        # and does not decay into STALE or silently turn HEALTHY
        def failing_market_probe(_path: Path) -> dict:
            raise RuntimeError(r"C:\secret\agropulse_market.db password=topsecret corrupt")

        svc._probe_market_fn = failing_market_probe  # noqa: SLF001
        r3 = svc.trigger_background_scan(source="test_failure")
        self.assertTrue(r3["started"])
        self.assertTrue(svc.wait_for_scan(timeout_seconds=3.0))
        failed = svc.get_snapshot()
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(failed["last_outcome"], "FAILED")
        self.assertFalse(failed["fresh"])
        self.assertFalse(failed["stale"])
        self.assertIsNotNone(failed["error"])
        self.assertNotIn("topsecret", failed["error"])
        self.assertNotIn("agropulse_market.db", failed["error"])

        clock[0] += 5000.0
        still_failed = svc.get_snapshot()
        self.assertEqual(still_failed["status"], "FAILED")
        self.assertFalse(still_failed["fresh"])

    def test_shutdown_interrupts_active_scan_safely(self) -> None:
        gate = threading.Event()

        def slow_app_probe(db: AppDatabase) -> dict:
            gate.wait(timeout=2.0)
            return db.get_reliability_status()

        svc = DatabaseReliabilityService(
            app_db_provider=lambda: self.app_db,
            market_db_path_provider=lambda: self.market_db_path,
            probe_app_fn=slow_app_probe,
        )
        res = svc.trigger_background_scan(source="shutdown_test")
        self.assertTrue(res["started"])
        svc.shutdown(timeout_seconds=1.5)
        gate.set()
        self.assertTrue(svc.wait_for_scan(timeout_seconds=2.0))
        snap = svc.get_snapshot()
        self.assertEqual(snap["scan_state"], "IDLE")
        self.assertEqual(snap["status"], "FAILED")
        self.assertIn("ScanInterruptedOnShutdown", snap["error"] or "")

    def test_health_overview_and_reliability_never_execute_pragma_integrity_check(self) -> None:
        executed_sql: list[str] = []
        orig_connect = sqlite3.connect

        class TracingConnection:
            def __init__(self, inner: sqlite3.Connection) -> None:
                object.__setattr__(self, "_inner", inner)

            def execute(self, sql: str, *args, **kwargs):  # type: ignore[no-untyped-def]
                executed_sql.append(str(sql))
                return object.__getattribute__(self, "_inner").execute(sql, *args, **kwargs)

            def __getattr__(self, name: str):
                return getattr(object.__getattribute__(self, "_inner"), name)

            def __setattr__(self, name: str, value) -> None:  # type: ignore[no-untyped-def]
                setattr(object.__getattribute__(self, "_inner"), name, value)

        def tracing_connect(*args, **kwargs):  # type: ignore[no-untyped-def]
            return TracingConnection(orig_connect(*args, **kwargs))

        svc = DatabaseReliabilityService(
            app_db_provider=lambda: self.app_db,
            market_db_path_provider=lambda: self.market_db_path,
        )
        fc_svc = StatisticalForecastService(db_path=self.market_db_path)

        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.object(app_main, "statistical_forecast_service", fc_svc),
            patch.object(app_main, "db_reliability_service", svc),
            patch.object(app_main.admin_governance_service, "_get_market_db_path", lambda: self.market_db_path),
            patch.dict(os.environ, {"DB_RELIABILITY_STARTUP_SCAN": "false"}, clear=False),
            patch("services.app_db.sqlite3.connect", side_effect=tracing_connect),
            patch("services.db_reliability_service.sqlite3.connect", side_effect=tracing_connect),
            patch("main.sqlite3.connect", side_effect=tracing_connect),
        ):
            app = app_main.create_app()
            with TestClient(app) as client:
                h_resp = client.get("/health")
                self.assertEqual(h_resp.status_code, 200)
                r_resp = client.get("/health/ready")
                self.assertEqual(r_resp.status_code, 200)
                ov_resp = client.get(
                    "/admin/governance/overview",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                )
                self.assertEqual(ov_resp.status_code, 200)
                rel_resp = client.get(
                    "/admin/db/reliability",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                )
                self.assertEqual(rel_resp.status_code, 200)

                # Assert no integrity_check / foreign_key_check executed on ANY of those requests
                expensive = [
                    q for q in executed_sql
                    if "integrity_check" in q.lower() or "foreign_key_check" in q.lower()
                ]
                self.assertEqual(expensive, [])

                # Verify snapshot states & path redaction
                h_snap = h_resp.json()["dependencies"]["db_integrity_snapshot"]
                self.assertEqual(h_snap["status"], "NOT_CHECKED")
                self.assertFalse(h_snap["checks_executed_on_request"])
                self.assertIsNone(rel_resp.json()["market_db"]["integrity"])
                self.assertEqual(ov_resp.json()["db_reliability_snapshot"]["status"], "NOT_CHECKED")
                self.assertNotIn("test_p51_app.db", json.dumps(h_resp.json()))
                self.assertNotIn("test_p51_market.db", json.dumps(rel_resp.json()))

    def test_cold_start_and_concurrent_health_latency_while_scan_blocks(self) -> None:
        block_scan = threading.Event()

        def slow_probe(_target) -> dict:  # type: ignore[no-untyped-def]
            block_scan.wait(timeout=3.0)
            return {
                "exists": True,
                "journal_mode": "wal",
                "integrity": "ok",
                "foreign_key_issues": 0,
            }

        svc = DatabaseReliabilityService(
            app_db_provider=lambda: self.app_db,
            market_db_path_provider=lambda: self.market_db_path,
            probe_market_fn=slow_probe,
        )
        fc_svc = StatisticalForecastService(db_path=self.market_db_path)

        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.object(app_main, "statistical_forecast_service", fc_svc),
            patch.object(app_main, "db_reliability_service", svc),
            patch.object(app_main.admin_governance_service, "_get_market_db_path", lambda: self.market_db_path),
        ):
            app = app_main.create_app()
            with TestClient(app) as client:
                # Start slow background integrity scan
                trigger = client.post(
                    "/admin/db/reliability/scan",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                )
                self.assertEqual(trigger.status_code, 202)
                self.assertTrue(trigger.json()["started"])

                # Cold /health, /health/ready, /admin/governance/overview & 10 parallel /health calls stay sub-second
                latencies_ms: list[float] = []
                for path, hdrs in [
                    ("/health", {}),
                    ("/health/ready", {}),
                    ("/admin/db/reliability", {"Authorization": f"Bearer {self.admin_token}"}),
                    ("/admin/governance/overview", {"Authorization": f"Bearer {self.admin_token}"}),
                ]:
                    t0 = time.perf_counter()
                    resp = client.get(path, headers=hdrs)
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    self.assertEqual(resp.status_code, 200)

                def _hit_health(_i: int) -> float:
                    t_start = time.perf_counter()
                    r = client.get("/health")
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r.json()["dependencies"]["db_integrity_snapshot"]["status"], "RUNNING")
                    return (time.perf_counter() - t_start) * 1000.0

                with ThreadPoolExecutor(max_workers=6) as pool:
                    latencies_ms.extend(list(pool.map(_hit_health, range(12))))

                latencies_ms.sort()
                p95 = latencies_ms[int(0.95 * (len(latencies_ms) - 1))]
                self.assertLess(p95, 1000.0)

                block_scan.set()
                self.assertTrue(svc.wait_for_scan(timeout_seconds=3.0))

    def test_rbac_audit_and_sqlite_contention_real_scan_recovery(self) -> None:
        svc = DatabaseReliabilityService(
            app_db_provider=lambda: self.app_db,
            market_db_path_provider=lambda: self.market_db_path,
        )
        fc_svc = StatisticalForecastService(db_path=self.market_db_path)

        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.object(app_main, "statistical_forecast_service", fc_svc),
            patch.object(app_main, "db_reliability_service", svc),
            patch.object(app_main.admin_governance_service, "_get_market_db_path", lambda: self.market_db_path),
            patch.dict(os.environ, {"ADMIN_API_KEY": "p51-admin-test-key-123456"}, clear=False),
        ):
            app = app_main.create_app()
            app.state.rate_limiter = RateLimiter(config=RateLimitConfig(backend="memory", enabled=True))
            with TestClient(app) as client:
                self.assertEqual(client.post("/admin/db/reliability/scan").status_code, 401)
                self.assertEqual(
                    client.post(
                        "/admin/db/reliability/scan",
                        headers={"Authorization": f"Bearer {self.farmer_token}"},
                    ).status_code,
                    403,
                )

                # Trigger real scan via X-Admin-API-Key while concurrently querying /health and writing audit events
                scan_resp = client.post(
                    "/admin/db/reliability/scan",
                    headers={"X-Admin-API-Key": "p51-admin-test-key-123456"},
                )
                self.assertEqual(scan_resp.status_code, 202)

                for i in range(4):
                    h = client.get("/health")
                    self.assertEqual(h.status_code, 200)
                    self.auth_svc.record_audit_event(
                        actor_user_id=self.admin_user["id"],
                        actor_role="PLATFORM_ADMIN",
                        action="CONCURRENT_CONTENT_PROBE",
                        resource_type="test",
                        resource_id=str(i),
                        outcome="SUCCESS",
                    )

                self.assertTrue(svc.wait_for_scan(timeout_seconds=10.0))
                final_rel = client.get(
                    "/admin/db/reliability",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                )
                self.assertEqual(final_rel.status_code, 200)
                body = final_rel.json()
                self.assertEqual(body["app_db"]["integrity"], "ok")
                self.assertEqual(body["market_db"]["integrity"], "ok")
                self.assertEqual(body["snapshot"]["status"], "HEALTHY")

                audits = client.get(
                    "/admin/audit-logs?action=ADMIN_DB_RELIABILITY_SCAN",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                )
                self.assertEqual(audits.status_code, 200)
                self.assertGreaterEqual(audits.json()["total"], 1)


if __name__ == "__main__":
    unittest.main()
