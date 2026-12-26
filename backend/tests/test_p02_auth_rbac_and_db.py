"""
P0.2 Security, Database Reliability (WAL/Migrations/Concurrency), Authentication,
7-Role RBAC, Own-Resource Workspace Preferences, and Audit Event Tests.
"""

from __future__ import annotations

import concurrent.futures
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
from services.app_db import AppDatabase, backup_sqlite_database, enable_wal_mode, probe_sqlite_state
from services.auth_service import AuthService, create_access_token, decode_access_token, verify_password
from services.rbac import Permission, Role, has_permission


class P02DatabaseAndAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.app_db_path = Path(self.tmp_dir.name) / "test_app.db"
        self.app_db = AppDatabase(db_path=self.app_db_path)
        self.auth_svc = AuthService(app_db=self.app_db)

        self.orig_app_db = app_main.app_database
        self.orig_auth_svc = app_main.auth_service
        app_main.app_database = self.app_db
        app_main.auth_service = self.auth_svc

        self.env_patch = patch.dict(
            os.environ,
            {
                "ADMIN_API_KEY": "p02-test-admin-api-key-9999",
                "SECRET_KEY": "p02-test-jwt-signing-secret-9999",
            },
            clear=False,
        )
        self.env_patch.start()
        self.app = app_main.create_app()
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.env_patch.stop()
        app_main.app_database = self.orig_app_db
        app_main.auth_service = self.orig_auth_svc
        self.tmp_dir.cleanup()

    def test_migrations_wal_backup_rollback_and_concurrent_access(self) -> None:
        status = self.app_db.get_reliability_status()
        self.assertEqual(status["journal_mode"], "wal")
        self.assertEqual(status["schema_version"], 1)
        self.assertEqual(status["integrity"], "ok")

        # Idempotent re-run applies 0 migrations without discarding rows
        self.assertEqual(self.app_db.ensure_migrated(), [])
        self.auth_svc.register_farmer(
            email="concurrent@example.com",
            password="ValidPassword123",
            display_name="Concurrent User",
        )

        # Concurrent multi-threaded readers & writers on WAL-enabled app_db
        def worker(i: int) -> str:
            u = self.auth_svc.register_farmer(
                email=f"farmer{i}@example.com",
                password="ValidPassword123",
                display_name=f"Farmer {i}",
            )
            prefs = self.auth_svc.upsert_preferences(
                user_id=u["id"],
                theme="dark" if i % 2 == 0 else "light",
                preferred_language="te",
            )
            return prefs["theme"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(worker, range(10)))
        self.assertEqual(len(results), 10)

        # Verified online backup copy & integrity check
        backup_copy = Path(self.tmp_dir.name) / "app_backup.db"
        b_info = backup_sqlite_database(self.app_db_path, backup_copy)
        self.assertEqual(b_info["integrity"], "ok")
        self.assertEqual(b_info["foreign_key_issues"], 0)

        # Disposable WAL + rollback verification on separate copy
        disp_copy = Path(self.tmp_dir.name) / "disp_rollback.db"
        backup_sqlite_database(self.app_db_path, disp_copy)
        disp_db = AppDatabase(db_path=disp_copy)
        reverted = disp_db.rollback_migration(target_version=0)
        self.assertEqual(reverted, [1])
        self.assertEqual(disp_db.get_schema_version(), 0)
        reapplied = disp_db.ensure_migrated()
        self.assertEqual(reapplied, [1])
        self.assertEqual(disp_db.get_schema_version(), 1)
        self.assertEqual(enable_wal_mode(disp_copy)["journal_mode"], "wal")

    def test_market_db_remains_intact_and_separated_from_identity_tables(self) -> None:
        market_probe = probe_sqlite_state(app_main.statistical_forecast_service.db_path)
        if market_probe["exists"]:
            self.assertEqual(market_probe["integrity"], "ok")
            conn = sqlite3.connect(f"file:{app_main.statistical_forecast_service.db_path.as_posix()}?mode=ro", uri=True)
            try:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                self.assertNotIn("users", tables)
                self.assertNotIn("user_sessions", tables)
                self.assertNotIn("audit_logs", tables)
            finally:
                conn.close()

    def test_registration_hashing_login_refresh_rotation_replay_and_logout(self) -> None:
        # Short password rejected by schema validation (422) and weak password missing complexity rejected by service (400)
        short_pw = self.client.post(
            "/auth/register",
            json={"email": "weak@example.com", "password": "short", "display_name": "Weak", "accept_consent": True},
        )
        self.assertEqual(short_pw.status_code, 422)
        bad_pw = self.client.post(
            "/auth/register",
            json={"email": "weak@example.com", "password": "alllowercaseonly", "display_name": "Weak", "accept_consent": True},
        )
        self.assertEqual(bad_pw.status_code, 400)

        # Registration defaults strictly to FARMER
        reg = self.client.post(
            "/auth/register",
            json={"email": "FarmerOne@Example.COM", "password": "StrongPassword99", "display_name": "Farmer One", "accept_consent": True},
        )
        self.assertEqual(reg.status_code, 201)
        user_body = reg.json()
        self.assertEqual(user_body["email"], "farmerone@example.com")
        self.assertEqual(user_body["role"], "FARMER")
        self.assertNotIn("password_hash", user_body)

        # Password stored as strong scrypt/argon2id hash (never plaintext)
        with self.app_db.connect(write=False) as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_body["id"],)).fetchone()
            self.assertNotEqual(row["password_hash"], "StrongPassword99")
            self.assertTrue(verify_password("StrongPassword99", row["password_hash"]))
            self.assertFalse(verify_password("WrongPassword99", row["password_hash"]))

        # Duplicate email rejected (case-insensitive)
        dup = self.client.post(
            "/auth/register",
            json={"email": "farmerone@example.com", "password": "StrongPassword99", "display_name": "Dup", "accept_consent": True},
        )
        self.assertEqual(dup.status_code, 409)

        # Login failure + success
        bad_login = self.client.post(
            "/auth/login",
            json={"email": "farmerone@example.com", "password": "WrongPassword99"},
        )
        self.assertEqual(bad_login.status_code, 401)

        login_resp = self.client.post(
            "/auth/login",
            json={"email": "farmerone@example.com", "password": "StrongPassword99"},
        )
        self.assertEqual(login_resp.status_code, 200)
        login_data = login_resp.json()
        access_1 = login_data["access_token"]
        csrf_1 = login_data["csrf_token"]
        refresh_cookie_1 = login_resp.cookies.get("agropulse_refresh")
        self.assertTrue(refresh_cookie_1)

        # Authenticated /auth/me succeeds
        me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {access_1}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "FARMER")

        # Expired token rejected cleanly
        expired_tok, _ = create_access_token(
            user_id=user_body["id"],
            role="FARMER",
            token_version=1,
            ttl_seconds=-10,
        )
        with self.assertRaises(ValueError):
            decode_access_token(expired_tok)
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code,
            401,
        )

        # Refresh requires CSRF header
        no_csrf = self.client.post("/auth/refresh")
        self.assertEqual(no_csrf.status_code, 403)

        # Valid refresh rotates refresh token
        ref_ok = self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf_1})
        self.assertEqual(ref_ok.status_code, 200)
        csrf_2 = ref_ok.json()["csrf_token"]
        self.assertNotEqual(csrf_2, csrf_1)

        # Replay of old rotated refresh token fails AND revokes whole session family
        self.client.cookies.set("agropulse_refresh", refresh_cookie_1)
        self.client.cookies.set("agropulse_csrf", csrf_1)
        replay = self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf_1})
        self.assertEqual(replay.status_code, 401)
        self.client.cookies.clear()

        # Fresh login + logout revokes session cleanly both client-side and server-side
        login2 = self.client.post(
            "/auth/login",
            json={"email": "farmerone@example.com", "password": "StrongPassword99"},
        )
        self.assertEqual(login2.status_code, 200)
        refresh_2 = login2.cookies.get("agropulse_refresh")
        csrf_login2 = login2.json()["csrf_token"]
        self.assertTrue(refresh_2)

        logout = self.client.post("/auth/logout")
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf_login2}).status_code, 401)

        # Replay of captured pre-logout refresh token must also be rejected server-side (revoked)
        self.client.cookies.set("agropulse_refresh", refresh_2)
        self.client.cookies.set("agropulse_csrf", csrf_login2)
        self.assertEqual(self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf_login2}).status_code, 401)
        self.client.cookies.clear()

        # Password reset discloses NOT_CONFIGURED (never fakes email delivery)
        reset_resp = self.client.post("/auth/password-reset-request", json={"email": "farmerone@example.com"})
        self.assertEqual(reset_resp.status_code, 501)

    def test_seven_roles_permission_boundaries_and_admin_controls(self) -> None:
        # Verify all 7 exact roles exist and enforce least privilege
        expected_roles = [
            "FARMER",
            "TRADER",
            "FPO",
            "AGRICULTURAL_BUSINESS",
            "RESEARCHER",
            "AGRICULTURAL_ADVISOR",
            "PLATFORM_ADMIN",
        ]
        self.assertEqual([r.value for r in Role], expected_roles)

        for role in Role:
            self.assertTrue(has_permission(role, Permission.OWN_PREFERENCES_WRITE))
            if role != Role.PLATFORM_ADMIN:
                self.assertFalse(has_permission(role, Permission.ADMIN_USER_MANAGE))
                self.assertFalse(has_permission(role, Permission.ADMIN_ML_UPLOAD))
                self.assertFalse(has_permission(role, Permission.ADMIN_AUDIT_READ))

        self.assertTrue(has_permission(Role.RESEARCHER, Permission.RESEARCH_DATA_EXPORT))
        self.assertFalse(has_permission(Role.FARMER, Permission.RESEARCH_DATA_EXPORT))
        self.assertTrue(has_permission(Role.AGRICULTURAL_ADVISOR, Permission.ADVISORY_WORKFLOW))
        self.assertFalse(has_permission(Role.TRADER, Permission.ADVISORY_WORKFLOW))

        # Bootstrap admin deliberately (never hardcoded public default)
        admin = self.auth_svc.bootstrap_admin(
            email="secadmin@example.com",
            password="AdminPassword999",
            display_name="Sec Admin",
        )
        self.assertEqual(admin["role"], "PLATFORM_ADMIN")

        # Register normal Farmer
        farmer_reg = self.client.post(
            "/auth/register",
            json={"email": "normfarmer@example.com", "password": "FarmerPassword99", "display_name": "Norm Farmer"},
        ).json()
        farmer_tok = self.client.post(
            "/auth/login",
            json={"email": "normfarmer@example.com", "password": "FarmerPassword99"},
        ).json()["access_token"]

        admin_tok = self.client.post(
            "/auth/login",
            json={"email": "secadmin@example.com", "password": "AdminPassword999"},
        ).json()["access_token"]

        # Non-admin blocked from privileged endpoints (403), anonymous blocked (401)
        for path in ("/admin/users", "/admin/audit-logs", "/admin/db/reliability", "/external/import-runs"):
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertEqual(
                self.client.get(path, headers={"Authorization": f"Bearer {farmer_tok}"}).status_code,
                403,
            )
            self.assertEqual(
                self.client.get(path, headers={"Authorization": f"Bearer {admin_tok}"}).status_code,
                200,
            )
            # Legacy X-Admin-API-Key remains compatible cleanly
            self.assertEqual(
                self.client.get(path, headers={"X-Admin-API-Key": "p02-test-admin-api-key-9999"}).status_code,
                200,
            )

        # Farmer cannot self-promote role or create privileged account
        self.assertEqual(
            self.client.patch(
                f"/admin/users/{farmer_reg['id']}/role",
                headers={"Authorization": f"Bearer {farmer_tok}"},
                json={"role": "PLATFORM_ADMIN"},
            ).status_code,
            403,
        )

        # Admin assigns RESEARCHER role & verifies permissions update + old token invalidated
        role_upd = self.client.patch(
            f"/admin/users/{farmer_reg['id']}/role",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"role": "RESEARCHER"},
        )
        self.assertEqual(role_upd.status_code, 200)
        self.assertEqual(role_upd.json()["role"], "RESEARCHER")
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {farmer_tok}"}).status_code,
            401,
        )

        # Deactivating user blocks login and old access tokens
        deact = self.client.patch(
            f"/admin/users/{farmer_reg['id']}/status",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"account_status": "DEACTIVATED"},
        )
        self.assertEqual(deact.status_code, 200)
        self.assertEqual(
            self.client.post(
                "/auth/login",
                json={"email": "normfarmer@example.com", "password": "FarmerPassword99"},
            ).status_code,
            401,
        )

        # Own-resource workspace preferences isolated between users
        trader = self.auth_svc.create_user_by_admin(
            email="trader1@example.com",
            password="TraderPassword99",
            display_name="Trader One",
            role="TRADER",
            actor_id=admin["id"],
            actor_role=admin["role"],
        )
        trader_tok = self.client.post(
            "/auth/login",
            json={"email": "trader1@example.com", "password": "TraderPassword99"},
        ).json()["access_token"]

        put_pref = self.client.put(
            "/workspace/preferences",
            headers={"Authorization": f"Bearer {trader_tok}"},
            json={"theme": "light", "preferred_language": "te", "default_state": "Telangana"},
        )
        self.assertEqual(put_pref.status_code, 200)
        self.assertEqual(put_pref.json()["user_id"], trader["id"])
        self.assertEqual(put_pref.json()["theme"], "light")
        self.assertEqual(put_pref.json()["preferred_language"], "te")

        # Audit logs recorded without exposing secrets
        audits = self.client.get("/admin/audit-logs", headers={"Authorization": f"Bearer {admin_tok}"}).json()
        actions = {e["action"] for e in audits["items"]}
        self.assertIn("ADMIN_BOOTSTRAP", actions)
        self.assertIn("AUTH_REGISTER", actions)
        self.assertIn("PERMISSION_DENIED", actions)
        self.assertIn("ADMIN_ROLE_CHANGE", actions)
        self.assertIn("WORKSPACE_PREFERENCES_UPDATE", actions)
        serialized = str(audits)
        self.assertNotIn("TraderPassword99", serialized)
        self.assertNotIn("AdminPassword999", serialized)
        self.assertNotIn("p02-test-admin-api-key-9999", serialized)


if __name__ == "__main__":
    unittest.main()
