"""Phase 2 P5.1 Workstream 2 — Admin Users & Audit Logs Server-Side Filtering Tests."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.rate_limiter import RateLimitConfig, RateLimiter
from services.rbac import Role


class P51Workstream2AdminFilteringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_dir.name)
        self.app_db = AppDatabase(db_path=self.tmp_root / "test_p51_w2_app.db")
        self.auth_svc = AuthService(app_db=self.app_db)

        self.admin = self.auth_svc.bootstrap_admin(
            email="w2_root_admin@agropulse.local",
            password="AdminPassword!52",
            display_name="Root Governance Admin",
        )
        self.farmer = self.auth_svc.register_farmer(
            email="w2_farmer_one@agropulse.local",
            password="FarmerPassword!52",
            display_name="Kamala Devi",
        )
        self.trader = self.auth_svc.create_user_by_admin(
            email="w2_trader_two@agropulse.local",
            password="TraderPassword!52",
            display_name="Ramesh Trader 100%",
            role=Role.TRADER.value,
            actor_id=self.admin["id"],
            actor_role=Role.PLATFORM_ADMIN.value,
        )
        self.suspended_advisor = self.auth_svc.create_user_by_admin(
            email="w2_advisor_three@agropulse.local",
            password="AdvisorPassword!52",
            display_name="Dr_Under_Score",
            role=Role.AGRICULTURAL_ADVISOR.value,
            actor_id=self.admin["id"],
            actor_role=Role.PLATFORM_ADMIN.value,
        )
        self.auth_svc.update_user_status(
            target_user_id=self.suspended_advisor["id"],
            new_status="SUSPENDED",
            actor_id=self.admin["id"],
            actor_role=Role.PLATFORM_ADMIN.value,
        )

        self.admin_token = self.auth_svc.authenticate_and_create_session(
            email="w2_root_admin@agropulse.local",
            password="AdminPassword!52",
        )["access_token"]
        self.farmer_token = self.auth_svc.authenticate_and_create_session(
            email="w2_farmer_one@agropulse.local",
            password="FarmerPassword!52",
        )["access_token"]

        self.patches = [
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.dict(os.environ, {"ADMIN_API_KEY": "p51-w2-admin-key-123456"}, clear=False),
        ]
        for p in self.patches:
            p.start()

        self.app = app_main.create_app()
        self.app.state.rate_limiter = RateLimiter(config=RateLimitConfig(backend="memory", enabled=False))
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        self.tmp_dir.cleanup()

    def test_admin_users_server_filtering_pagination_and_sql_injection_safety(self) -> None:
        hdrs = {"Authorization": f"Bearer {self.admin_token}"}

        # 1. Search by email, display_name (including literal % and _), and exact id
        by_email = self.client.get("/admin/users?search=W2_TRADER", headers=hdrs)
        self.assertEqual(by_email.status_code, 200)
        self.assertEqual(by_email.json()["total"], 1)
        self.assertEqual(by_email.json()["items"][0]["id"], self.trader["id"])
        self.assertNotIn("password_hash", by_email.json()["items"][0])

        by_name_pct = self.client.get("/admin/users?search=100%25", headers=hdrs)
        self.assertEqual(by_name_pct.status_code, 200)
        self.assertEqual(by_name_pct.json()["total"], 1)
        self.assertEqual(by_name_pct.json()["items"][0]["display_name"], "Ramesh Trader 100%")

        by_name_underscore = self.client.get("/admin/users?search=Dr_Under", headers=hdrs)
        self.assertEqual(by_name_underscore.status_code, 200)
        self.assertEqual(by_name_underscore.json()["total"], 1)
        self.assertEqual(by_name_underscore.json()["items"][0]["id"], self.suspended_advisor["id"])

        by_id = self.client.get(f"/admin/users?search={self.farmer['id'][:10]}", headers=hdrs)
        self.assertEqual(by_id.status_code, 200)
        self.assertEqual(by_id.json()["total"], 1)
        self.assertEqual(by_id.json()["items"][0]["id"], self.farmer["id"])

        # 2. Role-only, status-only, and combined filters
        by_role = self.client.get("/admin/users?role=FARMER", headers=hdrs)
        self.assertEqual(by_role.status_code, 200)
        self.assertEqual(by_role.json()["total"], 1)
        self.assertEqual(by_role.json()["items"][0]["role"], "FARMER")

        by_status = self.client.get("/admin/users?account_status=SUSPENDED", headers=hdrs)
        self.assertEqual(by_status.status_code, 200)
        self.assertEqual(by_status.json()["total"], 1)
        self.assertEqual(by_status.json()["items"][0]["id"], self.suspended_advisor["id"])

        combined = self.client.get(
            "/admin/users?search=agropulse.local&role=TRADER&account_status=ACTIVE",
            headers=hdrs,
        )
        self.assertEqual(combined.status_code, 200)
        self.assertEqual(combined.json()["total"], 1)
        self.assertEqual(combined.json()["items"][0]["id"], self.trader["id"])

        # Empty result set
        empty = self.client.get("/admin/users?role=FPO&account_status=SUSPENDED", headers=hdrs)
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["total"], 0)
        self.assertEqual(empty.json()["items"], [])

        # SQL-injection-like input behaves as literal substring (returns 0 instead of leaking all)
        sqli = self.client.get("/admin/users?search=' OR 1=1 --", headers=hdrs)
        self.assertEqual(sqli.status_code, 200)
        self.assertEqual(sqli.json()["total"], 0)
        self.assertEqual(sqli.json()["items"], [])

        # Wildcard '%' literal search returns only '100%', NOT all 4 users
        pct_literal = self.client.get("/admin/users?search=%25", headers=hdrs)
        self.assertEqual(pct_literal.status_code, 200)
        self.assertEqual(pct_literal.json()["total"], 1)

        # Invalid role / invalid status rejected cleanly with HTTP 400
        self.assertEqual(self.client.get("/admin/users?role=SUPERUSER", headers=hdrs).status_code, 400)
        self.assertEqual(self.client.get("/admin/users?account_status=DELETED", headers=hdrs).status_code, 400)

        # Pagination accuracy & determinism
        p1 = self.client.get("/admin/users?account_status=ACTIVE&limit=2&offset=0", headers=hdrs).json()
        p2 = self.client.get("/admin/users?account_status=ACTIVE&limit=2&offset=2", headers=hdrs).json()
        self.assertEqual(p1["total"], 3)
        self.assertEqual(p2["total"], 3)
        self.assertEqual(len(p1["items"]), 2)
        self.assertEqual(len(p2["items"]), 1)
        all_ids = [u["id"] for u in p1["items"] + p2["items"]]
        self.assertEqual(len(set(all_ids)), 3)

    def test_admin_audit_logs_filtering_timezone_validation_and_rbac(self) -> None:
        # Unauthorized & non-admin blocked cleanly
        self.assertEqual(self.client.get("/admin/audit-logs?outcome=DENIED").status_code, 401)
        self.assertEqual(self.client.get("/admin/users?role=FARMER").status_code, 401)
        self.assertEqual(
            self.client.get(
                "/admin/audit-logs?outcome=DENIED",
                headers={"Authorization": f"Bearer {self.farmer_token}"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/admin/users?search=root",
                headers={"Authorization": f"Bearer {self.farmer_token}"},
            ).status_code,
            403,
        )

        # Seed deterministic audit rows across multiple timestamps and actors
        with self.app_db.connect(write=True) as conn:
            conn.execute("DELETE FROM audit_logs;")
            rows = [
                ("evt_a", "2027-01-01T08:00:00.000000+00:00", self.admin["id"], "PLATFORM_ADMIN", "ADMIN_USER_CREATE", "user", "u_1", "SUCCESS", "{}", "c1"),
                ("evt_b", "2027-01-01T20:00:00.000000+00:00", self.farmer["id"], "FARMER", "PERMISSION_DENIED", "endpoint", "/admin/users", "DENIED", "{}", "c2"),
                ("evt_c", "2027-01-02T04:00:00.000000+00:00", self.admin["id"], "PLATFORM_ADMIN", "ADMIN_ML_UPLOAD", "ml_model", "v2.1.0", "FAILED", "{}", "c3"),
                ("evt_d", "2027-01-02T04:00:00.000000+00:00", self.admin["id"], "PLATFORM_ADMIN", "ADMIN_ACCOUNT_STATUS_CHANGE", "user", self.suspended_advisor["id"], "SUCCESS", "{}", "c4"),
            ]
            conn.executemany(
                "INSERT INTO audit_logs (id, timestamp, actor_user_id, actor_role, action, resource_type, resource_id, outcome, metadata_json, correlation_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

        hdrs = {"Authorization": f"Bearer {self.admin_token}"}

        # Individual and combined exact filters
        denied = self.client.get("/admin/audit-logs?outcome=DENIED", headers=hdrs).json()
        self.assertEqual(denied["total"], 1)
        self.assertEqual(denied["items"][0]["id"], "evt_b")

        by_actor = self.client.get(f"/admin/audit-logs?actor_user_id={self.admin['id']}&outcome=SUCCESS&resource_type=user", headers=hdrs).json()
        self.assertEqual(by_actor["total"], 2)
        # Equal timestamp tie-broken deterministically by id ASC (evt_d at 04:00 before evt_a at 08:00 prev day)
        self.assertEqual([i["id"] for i in by_actor["items"]], ["evt_d", "evt_a"])

        # Timezone offset conversion: 2027-01-02T01:30:00+05:30 == 2027-01-01T20:00:00+00:00 (matches evt_b, evt_c, evt_d)
        tz_win = self.client.get(
            "/admin/audit-logs?from=2027-01-02T01:30:00%2B05:30&to=2027-01-02T09:30:00%2B05:30",
            headers=hdrs,
        ).json()
        self.assertEqual(tz_win["total"], 3)
        self.assertEqual({i["id"] for i in tz_win["items"]}, {"evt_b", "evt_c", "evt_d"})

        # Date-only window 2027-01-01..2027-01-01 covers full UTC day cleanly
        day1 = self.client.get("/admin/audit-logs?from=2027-01-01&to=2027-01-01", headers=hdrs).json()
        self.assertEqual(day1["total"], 2)
        self.assertEqual([i["id"] for i in day1["items"]], ["evt_b", "evt_a"])

        # Validation: malformed ISO dates, non-existent calendar dates, invalid outcome, reversed range -> HTTP 400
        self.assertEqual(self.client.get("/admin/audit-logs?from=not-a-date", headers=hdrs).status_code, 400)
        self.assertEqual(self.client.get("/admin/audit-logs?to=2027-02-30", headers=hdrs).status_code, 400)
        self.assertEqual(self.client.get("/admin/audit-logs?outcome=UNKNOWN", headers=hdrs).status_code, 400)
        self.assertEqual(
            self.client.get("/admin/audit-logs?from=2027-01-05&to=2027-01-01", headers=hdrs).status_code,
            400,
        )

        # SQL injection in actor_user_id / resource_type safely returns empty without error
        sqli_audit = self.client.get("/admin/audit-logs?resource_type='; DROP TABLE audit_logs; --", headers=hdrs)
        self.assertEqual(sqli_audit.status_code, 200)
        self.assertEqual(sqli_audit.json()["total"], 0)

        # X-Admin-API-Key also works identically
        key_res = self.client.get(
            "/admin/audit-logs?resource_type=ml_model&outcome=FAILED",
            headers={"X-Admin-API-Key": "p51-w2-admin-key-123456"},
        )
        self.assertEqual(key_res.status_code, 200)
        self.assertEqual(key_res.json()["total"], 1)
        self.assertEqual(key_res.json()["items"][0]["id"], "evt_c")

    def test_large_dataset_query_plans_and_indexes_preserve_schema_v7(self) -> None:
        # Preserve schema_version == 7 compatibility
        self.assertEqual(self.app_db.get_schema_version(), 7)

        # Populate 600 synthetic users and 1,500 synthetic audit logs cleanly in temp DB
        now_iso = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self.app_db.connect(write=True) as conn:
            conn.executemany(
                "INSERT INTO users (id, email, display_name, password_hash, role, account_status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'hash', ?, ?, ?, ?)",
                [
                    (
                        f"u_bulk_{i:04d}",
                        f"bulk_user_{i:04d}@agropulse.local",
                        f"Bulk User {i}",
                        "FARMER" if i % 3 else "TRADER",
                        "ACTIVE" if i % 5 else "SUSPENDED",
                        f"2026-12-{(i % 28) + 1:02d}T10:00:00.000000+00:00",
                        now_iso,
                    )
                    for i in range(600)
                ],
            )
            conn.executemany(
                "INSERT INTO audit_logs (id, timestamp, actor_user_id, actor_role, action, resource_type, resource_id, outcome, metadata_json, correlation_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', '')",
                [
                    (
                        f"evt_bulk_{i:04d}",
                        f"2026-12-{(i % 28) + 1:02d}T12:{i % 60:02d}:00.000000+00:00",
                        f"u_bulk_{i % 25:04d}",
                        "FARMER",
                        "AUTH_LOGIN" if i % 2 == 0 else "PERMISSION_DENIED",
                        "endpoint" if i % 3 else "user",
                        f"res_{i}",
                        "DENIED" if i % 4 == 0 else "SUCCESS",
                    )
                    for i in range(1500)
                ],
            )

        with self.app_db.connect(write=False) as conn:
            # Verify EXPLAIN QUERY PLAN uses indexes without TEMP B-TREE sorting for indexed filters
            plans = {
                "users_default": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM users ORDER BY created_at DESC, id ASC LIMIT 25 OFFSET 0"
                ).fetchall(),
                "users_role_status": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM users WHERE role = 'FARMER' AND account_status = 'ACTIVE' ORDER BY created_at DESC, id ASC LIMIT 25 OFFSET 0"
                ).fetchall(),
                "users_status": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM users WHERE account_status = 'SUSPENDED' ORDER BY created_at DESC, id ASC LIMIT 25 OFFSET 0"
                ).fetchall(),
                "audit_outcome": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM audit_logs WHERE outcome = 'DENIED' ORDER BY timestamp DESC, id ASC LIMIT 50 OFFSET 0"
                ).fetchall(),
                "audit_resource": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM audit_logs WHERE resource_type = 'endpoint' ORDER BY timestamp DESC, id ASC LIMIT 50 OFFSET 0"
                ).fetchall(),
                "audit_actor": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM audit_logs WHERE actor_user_id = 'u_bulk_0001' ORDER BY timestamp DESC, id ASC LIMIT 50 OFFSET 0"
                ).fetchall(),
                "audit_date_range": conn.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM audit_logs WHERE timestamp >= '2026-12-10T00:00:00+00:00' AND timestamp <= '2026-12-20T23:59:59+00:00' ORDER BY timestamp DESC, id ASC LIMIT 50 OFFSET 0"
                ).fetchall(),
            }
            for label, plan_rows in plans.items():
                details = " | ".join(str(r[-1]) for r in plan_rows)
                self.assertIn("USING INDEX", details, f"{label} expected index usage, got: {details}")
                self.assertNotIn("TEMP B-TREE", details, f"{label} unexpectedly sorted in temp B-tree: {details}")

        # Measure real API latency on 1,500+ audit records & 600+ users
        hdrs = {"Authorization": f"Bearer {self.admin_token}"}
        t0 = time.perf_counter()
        u_res = self.client.get("/admin/users?search=bulk_user_05&role=FARMER&account_status=ACTIVE&limit=25&offset=0", headers=hdrs)
        u_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(u_res.status_code, 200)
        self.assertLess(u_ms, 500.0)

        t1 = time.perf_counter()
        a_res = self.client.get(
            "/admin/audit-logs?outcome=DENIED&resource_type=endpoint&from=2026-12-10&to=2026-12-20&limit=50&offset=0",
            headers=hdrs,
        )
        a_ms = (time.perf_counter() - t1) * 1000.0
        self.assertEqual(a_res.status_code, 200)
        self.assertGreater(a_res.json()["total"], 0)
        self.assertLess(a_ms, 500.0)


if __name__ == "__main__":
    unittest.main()
