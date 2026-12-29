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
import services.auth_service as auth_service_mod
from services.app_db import AppDatabase, backup_sqlite_database, enable_wal_mode, probe_sqlite_state
from services.auth_service import AuthService, create_access_token, decode_access_token, hash_password, verify_password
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
        self.assertEqual(status["schema_version"], 7)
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
        self.assertEqual(reverted, [7, 6, 5, 4, 3, 2, 1])
        self.assertEqual(disp_db.get_schema_version(), 0)
        reapplied = disp_db.ensure_migrated()
        self.assertEqual(reapplied, [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(disp_db.get_schema_version(), 7)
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

        # Fresh login + logout CSRF & Origin validation + session/JWT revocation
        login2 = self.client.post(
            "/auth/login",
            json={"email": "farmerone@example.com", "password": "StrongPassword99"},
        )
        self.assertEqual(login2.status_code, 200)
        access_2 = login2.json()["access_token"]
        refresh_2 = login2.cookies.get("agropulse_refresh")
        csrf_login2 = login2.json()["csrf_token"]
        self.assertTrue(refresh_2)

        # Missing or invalid CSRF on /auth/logout must fail 403 WITHOUT revoking active session
        self.assertEqual(self.client.post("/auth/logout").status_code, 403)
        self.assertEqual(
            self.client.post("/auth/logout", headers={"X-CSRF-Token": "wrong-csrf-token"}).status_code,
            403,
        )
        # Untrusted or null Origin must fail 403 on /auth/refresh and /auth/logout WITHOUT revoking session
        self.assertEqual(
            self.client.post(
                "/auth/refresh",
                headers={"X-CSRF-Token": csrf_login2, "Origin": "https://evil.example"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/auth/logout",
                headers={"X-CSRF-Token": csrf_login2, "Origin": "null"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {access_2}"}).status_code,
            200,
        )

        # Valid logout with trusted Origin + CSRF revokes refresh session AND invalidates access JWT
        logout = self.client.post(
            "/auth/logout",
            headers={"X-CSRF-Token": csrf_login2, "Origin": "http://localhost:5173"},
        )
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {access_2}"}).status_code,
            401,
        )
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

    def test_p03_argon2id_legacy_rehash_and_strict_production_fail_closed(self) -> None:
        # Active runtime uses Argon2id by default
        pw_hash = hash_password("ArgonStrongPass123")
        self.assertTrue(pw_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password("ArgonStrongPass123", pw_hash))
        self.assertFalse(verify_password("WrongPass123", pw_hash))

        # Seed a user with a legacy scrypt hash (simulating pre-Argon2id account)
        with patch.object(auth_service_mod, "_ARGON2", None):
            with patch.dict(os.environ, {"ENV": "development"}, clear=False):
                legacy_hash = hash_password("LegacyScryptPass99")
            self.assertTrue(legacy_hash.startswith("scrypt$"))

            # Strict staging/production must fail closed when Argon2id is unavailable
            with patch.dict(os.environ, {"ENV": "production"}, clear=False):
                with self.assertRaises(RuntimeError):
                    hash_password("ProdPass99")
                cfg = app_main.get_production_config_status()
                self.assertFalse(cfg["valid"])
                self.assertIn("ARGON2_CFFI", cfg["missing_or_invalid_vars"])

        reg = self.client.post(
            "/auth/register",
            json={"email": "legacyuser@example.com", "password": "TempPassword99", "display_name": "Legacy User"},
        )
        self.assertEqual(reg.status_code, 201)
        uid = reg.json()["id"]
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (legacy_hash, uid))

        # Login with legacy scrypt password succeeds AND atomically rehashes to Argon2id
        login_res = self.client.post(
            "/auth/login",
            json={"email": "legacyuser@example.com", "password": "LegacyScryptPass99"},
        )
        self.assertEqual(login_res.status_code, 200)
        with self.app_db.connect(write=False) as conn:
            stored = conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()["password_hash"]
        self.assertTrue(stored.startswith("$argon2id$"))
        self.assertTrue(verify_password("LegacyScryptPass99", stored))

        # Subsequent login works cleanly with the upgraded Argon2id hash
        login_again = self.client.post(
            "/auth/login",
            json={"email": "legacyuser@example.com", "password": "LegacyScryptPass99"},
        )
        self.assertEqual(login_again.status_code, 200)

    def test_p03_origin_strict_policy_password_change_isolation_bootstrap_api_key_and_audit_immutability(self) -> None:
        # 1. Missing Origin+Referer rejected in production; untrusted Referer rejected always
        login_reg = self.client.post(
            "/auth/register",
            json={"email": "originuser@example.com", "password": "OriginPassword99", "display_name": "Origin User"},
        )
        self.assertEqual(login_reg.status_code, 201)
        uid = login_reg.json()["id"]
        login_res = self.client.post(
            "/auth/login",
            json={"email": "originuser@example.com", "password": "OriginPassword99"},
        )
        self.assertEqual(login_res.status_code, 200)
        tok = login_res.json()["access_token"]
        csrf = login_res.json()["csrf_token"]
        refresh_cookie = login_res.cookies.get("agropulse_refresh")

        self.assertEqual(
            self.client.post(
                "/auth/refresh",
                headers={"X-CSRF-Token": csrf, "Referer": "https://attacker.example/csrf"},
            ).status_code,
            403,
        )
        with patch.dict(os.environ, {"ENV": "production"}, clear=False):
            self.assertEqual(
                self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code,
                403,
            )
            self.assertEqual(
                self.client.post("/auth/logout", headers={"X-CSRF-Token": csrf}).status_code,
                403,
            )

        # 2. Password change: wrong current password -> 403, valid change -> 200 & invalidates old JWT + refresh
        bad_cp = self.client.post(
            "/auth/change-password",
            headers={"Authorization": f"Bearer {tok}"},
            json={"current_password": "WrongCurrent99", "new_password": "NewStrongPassword99"},
        )
        self.assertEqual(bad_cp.status_code, 403)
        self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code, 200)

        ok_cp = self.client.post(
            "/auth/change-password",
            headers={"Authorization": f"Bearer {tok}"},
            json={"current_password": "OriginPassword99", "new_password": "NewStrongPassword99"},
        )
        self.assertEqual(ok_cp.status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code, 401)
        self.client.cookies.set("agropulse_refresh", refresh_cookie)
        self.client.cookies.set("agropulse_csrf", csrf)
        self.assertEqual(self.client.post("/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code, 401)
        self.client.cookies.clear()
        self.assertEqual(
            self.client.post("/auth/login", json={"email": "originuser@example.com", "password": "OriginPassword99"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post("/auth/login", json={"email": "originuser@example.com", "password": "NewStrongPassword99"}).status_code,
            200,
        )

        # 3. Registration role-escalation payload ignored + non-admin denied admin endpoints
        esc = self.client.post(
            "/auth/register",
            json={
                "email": "escalate@example.com",
                "password": "EscalatePassword99",
                "display_name": "Escalator",
                "role": "PLATFORM_ADMIN",
                "account_status": "ACTIVE",
            },
        )
        self.assertEqual(esc.status_code, 201)
        self.assertEqual(esc.json()["role"], "FARMER")
        esc_tok = self.client.post(
            "/auth/login",
            json={"email": "escalate@example.com", "password": "EscalatePassword99"},
        ).json()["access_token"]
        self.assertEqual(
            self.client.post(
                "/admin/users",
                headers={"Authorization": f"Bearer {esc_tok}"},
                json={"email": "x@example.com", "password": "Password123", "display_name": "X", "role": "PLATFORM_ADMIN"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/admin/users/{uid}/status",
                headers={"Authorization": f"Bearer {esc_tok}"},
                json={"account_status": "DEACTIVATED"},
            ).status_code,
            403,
        )

        # 4. Cross-user workspace preference isolation (injected user_id ignored)
        put_esc = self.client.put(
            "/workspace/preferences",
            headers={"Authorization": f"Bearer {esc_tok}"},
            json={"user_id": uid, "theme": "dark", "preferred_language": "hi"},
        )
        self.assertEqual(put_esc.status_code, 200)
        self.assertEqual(put_esc.json()["user_id"], esc.json()["id"])

        tok_new = self.client.post(
            "/auth/login",
            json={"email": "originuser@example.com", "password": "NewStrongPassword99"},
        ).json()["access_token"]
        origin_prefs = self.client.get(
            "/workspace/preferences",
            headers={"Authorization": f"Bearer {tok_new}"},
        ).json()
        self.assertEqual(origin_prefs["user_id"], uid)
        self.assertEqual(origin_prefs["theme"], "system")
        self.assertEqual(origin_prefs["preferred_language"], "en")

        # 5. Admin API-key boundaries & safe PERMISSION_DENIED audit logging
        bad_key = "SUPER_SECRET_WRONG_KEY_VALUE_12345"
        self.assertEqual(
            self.client.get("/admin/users", headers={"X-Admin-API-Key": bad_key}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/external/import-runs", headers={"X-Admin-API-Key": bad_key}).status_code,
            403,
        )
        # Valid API key cannot access user-scoped endpoints
        self.assertEqual(
            self.client.get("/auth/me", headers={"X-Admin-API-Key": "p02-test-admin-api-key-9999"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/workspace/preferences", headers={"X-Admin-API-Key": "p02-test-admin-api-key-9999"}).status_code,
            401,
        )
        # Unconfigured ADMIN_API_KEY returns 503
        with patch.dict(os.environ, {"ADMIN_API_KEY": ""}, clear=False):
            self.assertEqual(
                self.client.get("/admin/users", headers={"X-Admin-API-Key": "anything"}).status_code,
                503,
            )

        # Verify invalid key string was NEVER stored in audit_logs
        audits = self.client.get(
            "/admin/audit-logs",
            headers={"X-Admin-API-Key": "p02-test-admin-api-key-9999"},
        ).json()
        self.assertNotIn(bad_key, str(audits))
        denied_paths = {
            e["resource_id"]
            for e in audits["items"]
            if e["action"] == "PERMISSION_DENIED" and e["outcome"] == "DENIED"
        }
        self.assertIn("/admin/users", denied_paths)
        self.assertIn("/external/import-runs", denied_paths)

        # 6. Single-admin bootstrap guard
        admin1 = self.auth_svc.bootstrap_admin(
            email="primaryadmin@example.com",
            password="PrimaryAdminPass99",
            display_name="Primary Admin",
        )
        self.assertEqual(admin1["role"], "PLATFORM_ADMIN")
        # Same-email repeat does not overwrite display_name or password
        admin1_repeat = self.auth_svc.bootstrap_admin(
            email="primaryadmin@example.com",
            password="DifferentPass999",
            display_name="Overwritten Name",
        )
        self.assertEqual(admin1_repeat["id"], admin1["id"])
        self.assertEqual(admin1_repeat["display_name"], "Primary Admin")
        # Different-email repeat rejected by default
        with self.assertRaises(PermissionError):
            self.auth_svc.bootstrap_admin(
                email="rogueadmin@example.com",
                password="RogueAdminPass99",
                display_name="Rogue Admin",
            )
        # Existing non-admin email refused
        with self.assertRaises(PermissionError):
            self.auth_svc.bootstrap_admin(
                email="escalate@example.com",
                password="EscalatePassword99",
                allow_additional=True,
            )
        # Explicit allow_additional=True creates second admin
        admin2 = self.auth_svc.bootstrap_admin(
            email="backupadmin@example.com",
            password="BackupAdminPass99",
            display_name="Backup Admin",
            allow_additional=True,
        )
        self.assertEqual(admin2["role"], "PLATFORM_ADMIN")
        self.assertNotEqual(admin2["id"], admin1["id"])

        # 7. Audit-log immutability (mutation HTTP verbs rejected with 405)
        for method in ("DELETE", "PATCH", "PUT", "POST"):
            resp = self.client.request(
                method,
                "/admin/audit-logs",
                headers={"X-Admin-API-Key": "p02-test-admin-api-key-9999"},
            )
            self.assertEqual(resp.status_code, 405)


if __name__ == "__main__":
    unittest.main()
