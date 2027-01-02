"""Phase 2 P4.1 Workstream 1 — Backend Governance, Security Hardening & Telemetry Tests."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.geospatial_intel_service import MAX_CSV_BYTES as GEO_MAX_CSV_BYTES
from services.ml_service import CropPriceModel
from services.rbac import Role
from services.rate_limiter import RateLimitConfig, RateLimiter


def _make_ml_csv(rows: int = 30) -> bytes:
    rng = random.Random(2027)
    lines = ["rainfall,temperature,demand,region_id,price"]
    for _ in range(rows):
        rain = round(rng.uniform(450, 1700), 1)
        temp = round(rng.uniform(16, 36), 1)
        dem = round(rng.uniform(2.5, 9.0), 2)
        reg = rng.randint(0, 5)
        price = round(2350 + dem * 235 + reg * 110, 2)
        lines.append(f"{rain},{temp},{dem},{reg},{price}")
    return "\n".join(lines).encode("utf-8")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class P41Workstream1GovernanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_dir.name)
        self.app_db = AppDatabase(db_path=self.tmp_root / "test_p41_app.db")
        self.auth_svc = AuthService(app_db=self.app_db)
        self.model_dir = self.tmp_root / "models"
        self.isolated_model = CropPriceModel(model_dir=self.model_dir, auto_init=True)

        self.admin = self.auth_svc.bootstrap_admin(
            email="p41_admin@agropulse.local",
            password="AdminStrongPass99",
            display_name="P41 Admin",
        )
        self.farmer = self.auth_svc.register_farmer(
            email="p41_farmer@agropulse.local",
            password="FarmerStrongPass99",
            display_name="P41 Farmer",
        )
        self.researcher = self.auth_svc.create_user_by_admin(
            email="p41_researcher@agropulse.local",
            password="ResearchStrongPass99",
            display_name="P41 Researcher",
            role=Role.RESEARCHER.value,
            actor_id=self.admin["id"],
            actor_role=Role.PLATFORM_ADMIN.value,
        )

        self.env_patch = patch.dict(
            os.environ,
            {
                "ADMIN_API_KEY": "SENTINEL_ADMIN_API_KEY_99887766",
                "SECRET_KEY": "SENTINEL_JWT_SECRET_KEY_1122334455",
                "DATA_GOV_API_KEY": "SENTINEL_DATA_GOV_SECRET_1234",
                "GROQ_API_KEY": "gsk_SENTINEL_GROQ_SECRET_XYZ",
                "GEMINI_API_KEY": "AIzaSENTINEL_GEMINI_SECRET_ABC",
                "ALLOWED_ORIGINS": '["http://localhost:5173","http://127.0.0.1:5173"]',
                "RATE_LIMIT_ENABLED": "true",
                "RATE_LIMIT_ADMIN_MUTATION_PER_MINUTE": "30",
                "RATE_LIMIT_ADMIN_READ_PER_MINUTE": "120",
                "MAX_UPLOAD_BYTES": "65536",
            },
            clear=False,
        )
        self.env_patch.start()

        self.patches = [
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.object(app_main, "crop_model", self.isolated_model),
            # Simulate initialized Groq client without requiring real GROQ_API_KEY in CI runners
            patch.object(app_main.groq_service, "client", object()),
        ]
        for p in self.patches:
            p.start()

        self.app = app_main.create_app()
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        self.env_patch.stop()
        self.tmp_dir.cleanup()

    def _login_headers(self, email: str, password: str) -> tuple[dict[str, str], dict[str, str]]:
        resp = self.client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        return {"Authorization": f"Bearer {body['access_token']}"}, {
            "csrf_token": body["csrf_token"],
            "refresh_cookie": resp.cookies.get("agropulse_refresh") or "",
            "csrf_cookie": resp.cookies.get("agropulse_csrf") or "",
        }

    def test_audit_logging_upload_preview_and_data_gov_ingest_without_secrets(self) -> None:
        hdr_admin, _ = self._login_headers("p41_admin@agropulse.local", "AdminStrongPass99")

        # 1. Capture baseline isolated .joblib hashes before /upload/preview
        m_hash = _sha256_file(self.model_dir / "crop_price_v2.joblib")
        s_hash = _sha256_file(self.model_dir / "scaler_v2.joblib")
        meta_hash = _sha256_file(self.model_dir / "metadata_v2.joblib")

        csv_bytes = _make_ml_csv(28)
        expected_sha = hashlib.sha256(csv_bytes).hexdigest()

        prev_res = self.client.post(
            "/upload/preview",
            headers=hdr_admin,
            files={"file": ("valid_preview.csv", csv_bytes, "text/csv")},
        )
        self.assertEqual(prev_res.status_code, 200)
        prev_body = prev_res.json()
        self.assertTrue(prev_body["valid"])
        self.assertFalse(prev_body["training_executed"])
        self.assertFalse(prev_body["artifacts_modified"])
        self.assertEqual(prev_body["sha256"], expected_sha)
        self.assertEqual(prev_body["total_valid_rows"], 28)
        self.assertLessEqual(len(prev_body["sample_rows"]), 5)
        self.assertEqual(_sha256_file(self.model_dir / "crop_price_v2.joblib"), m_hash)
        self.assertEqual(_sha256_file(self.model_dir / "scaler_v2.joblib"), s_hash)
        self.assertEqual(_sha256_file(self.model_dir / "metadata_v2.joblib"), meta_hash)

        # 2. Mismatched expected_csv_sha256 fails 409 & writes single FAILED audit event
        mismatch = self.client.post(
            "/upload?expected_csv_sha256=" + ("0" * 64),
            headers=hdr_admin,
            files={"file": ("valid_preview.csv", csv_bytes, "text/csv")},
        )
        self.assertEqual(mismatch.status_code, 409)

        # 3. Validation failure (bad columns) returns 422 & records FAILED audit event
        bad_csv = self.client.post(
            "/upload",
            headers=hdr_admin,
            files={"file": ("bad_cols.csv", b"rainfall,temperature\n10,20\n", "text/csv")},
        )
        self.assertEqual(bad_csv.status_code, 422)

        # 4. Confirmed /upload with matching expected_csv_sha256 succeeds (on isolated temp model!)
        ok_upload = self.client.post(
            f"/upload?expected_csv_sha256={expected_sha}",
            headers=hdr_admin,
            files={"file": ("valid_preview.csv", csv_bytes, "text/csv")},
        )
        self.assertEqual(ok_upload.status_code, 200)
        self.assertEqual(ok_upload.json()["model_version"], "2.1.0")

        # 5. Mocked data.gov.in daily & historical ingest success + failure -> single audit event each
        ok_ingest_payload = {
            "status": "success",
            "resource_id": "9ef84268-d588-465a-a308-a864a43d0070",
            "message": "ok",
            "fetched": 5,
            "accepted": 4,
            "inserted": 4,
            "updated": 0,
            "rejected": 1,
            "duplicates": 0,
            "quarantined": 0,
        }
        fail_ingest_payload = {
            "status": "auth_failed",
            "resource_id": "35985678-0d79-46b4-9ed6-6f13308a1d24",
            "message": "upstream 403",
            "fetched": 0,
            "accepted": 0,
            "inserted": 0,
            "updated": 0,
            "rejected": 0,
            "duplicates": 0,
            "quarantined": 0,
        }
        with (
            patch.object(app_main.market_ingest_service, "sync_data_gov_resource", new=AsyncMock(return_value=ok_ingest_payload)),
            patch.object(app_main.market_ingest_service, "sync_historical_resource", new=AsyncMock(return_value=fail_ingest_payload)),
        ):
            r_daily = self.client.post("/admin/ingest/data-gov?state=Telangana", headers=hdr_admin)
            self.assertEqual(r_daily.status_code, 200)

            r_hist = self.client.post("/admin/ingest/data-gov/historical?state=Gujarat", headers=hdr_admin)
            self.assertEqual(r_hist.status_code, 502)

        # Verify audit log integrity & zero secret exposure
        audits = self.auth_svc.query_audit_logs(limit=100)["items"]
        ml_uploads = [a for a in audits if a["action"] == "ADMIN_ML_UPLOAD"]
        self.assertEqual(len(ml_uploads), 3)
        self.assertEqual(sum(1 for a in ml_uploads if a["outcome"] == "SUCCESS"), 1)
        self.assertEqual(sum(1 for a in ml_uploads if a["outcome"] == "FAILED"), 2)

        daily_audits = [a for a in audits if a["action"] == "ADMIN_DATA_GOV_INGEST"]
        self.assertEqual(len(daily_audits), 1)
        self.assertEqual(daily_audits[0]["outcome"], "SUCCESS")

        hist_audits = [a for a in audits if a["action"] == "ADMIN_DATA_GOV_HISTORICAL_INGEST"]
        self.assertEqual(len(hist_audits), 1)
        self.assertEqual(hist_audits[0]["outcome"], "FAILED")

        serialized_audits = str(audits)
        for secret_val in (
            "SENTINEL_ADMIN_API_KEY_99887766",
            "SENTINEL_JWT_SECRET_KEY_1122334455",
            "SENTINEL_DATA_GOV_SECRET_1234",
            "gsk_SENTINEL_GROQ_SECRET_XYZ",
            "AIzaSENTINEL_GEMINI_SECRET_ABC",
        ):
            self.assertNotIn(secret_val, serialized_audits)

    def test_audit_write_failure_does_not_turn_failed_action_into_success(self) -> None:
        hdr_admin, _ = self._login_headers("p41_admin@agropulse.local", "AdminStrongPass99")
        with patch.object(self.auth_svc, "record_audit_event", side_effect=RuntimeError("simulated audit disk failure")):
            resp = self.client.post(
                "/upload",
                headers=hdr_admin,
                files={"file": ("bad_cols.csv", b"bad\n1\n", "text/csv")},
            )
            self.assertEqual(resp.status_code, 422)

    def test_csrf_and_origin_enforcement_across_auth_modes(self) -> None:
        hdr_admin, cookies_info = self._login_headers("p41_admin@agropulse.local", "AdminStrongPass99")
        api_key_hdr = {"X-Admin-API-Key": "SENTINEL_ADMIN_API_KEY_99887766"}

        # 1. Untrusted / null / referer rejected 403 across admin mutations even with valid Bearer or API key
        for bad_hdrs in (
            {**hdr_admin, "Origin": "https://evil.example"},
            {**api_key_hdr, "Origin": "null"},
            {**hdr_admin, "Referer": "https://evil.example/panel"},
        ):
            self.assertEqual(
                self.client.post(
                    "/admin/users",
                    headers=bad_hdrs,
                    json={"email": "newu@example.com", "password": "StrongPassword99", "display_name": "New", "role": "FARMER"},
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    "/upload/preview",
                    headers=bad_hdrs,
                    files={"file": ("p.csv", _make_ml_csv(25), "text/csv")},
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    "/geo/enrichment/dry-run",
                    headers=bad_hdrs,
                    json={"source_name": "Test", "rows": [{"market_id": "m1", "lat": 18.5, "lng": 78.1}]},
                ).status_code,
                403,
            )

        # 2. Trusted Origin with explicit Bearer succeeds
        ok_preview = self.client.post(
            "/upload/preview",
            headers={**hdr_admin, "Origin": "http://localhost:5173"},
            files={"file": ("p.csv", _make_ml_csv(25), "text/csv")},
        )
        self.assertEqual(ok_preview.status_code, 200)

        # 3. Non-browser API-key client without Origin works cleanly
        self.client.cookies.clear()
        ok_key_preview = self.client.post(
            "/upload/preview",
            headers=api_key_hdr,
            files={"file": ("p.csv", _make_ml_csv(25), "text/csv")},
        )
        self.assertEqual(ok_key_preview.status_code, 200)

        # 4. Cookie-only call without explicit Bearer/API-key fails 403 on missing CSRF, and 401 even with CSRF
        self.client.cookies.set("agropulse_refresh", cookies_info["refresh_cookie"])
        self.client.cookies.set("agropulse_csrf", cookies_info["csrf_cookie"])
        no_csrf = self.client.post(
            "/admin/users",
            headers={"Origin": "http://localhost:5173"},
            json={"email": "c@example.com", "password": "StrongPassword99", "display_name": "CookieUser", "role": "FARMER"},
        )
        self.assertEqual(no_csrf.status_code, 403)

        with_csrf_no_bearer = self.client.post(
            "/admin/users",
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": cookies_info["csrf_cookie"]},
            json={"email": "c@example.com", "password": "StrongPassword99", "display_name": "CookieUser", "role": "FARMER"},
        )
        self.assertEqual(with_csrf_no_bearer.status_code, 401)
        self.client.cookies.clear()

    def test_geospatial_csv_streaming_size_limit_and_content_validation(self) -> None:
        hdr_admin, _ = self._login_headers("p41_admin@agropulse.local", "AdminStrongPass99")

        # 1. Oversized (>2 MiB) returns 413 cleanly
        row = b"india_telangana_nizamabad_nizamabad-apmc,18.6725,78.0941,market_point,CANDIDATE,https://bhuvan.nrsc.gov.in\n"
        repeats = (GEO_MAX_CSV_BYTES // len(row)) + 25
        oversized_csv = b"market_id,lat,lng,coordinate_granularity,proposed_status,source_reference\n" + (row * repeats)
        self.assertGreater(len(oversized_csv), GEO_MAX_CSV_BYTES)

        r_413 = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=Oversize_Test",
            headers=hdr_admin,
            files={"file": ("oversize.csv", io.BytesIO(oversized_csv), "text/csv")},
        )
        self.assertEqual(r_413.status_code, 413)

        # 2. Invalid content-type, empty CSV, binary null byte, invalid CSV content
        r_ct = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=CT_Test",
            headers=hdr_admin,
            files={"file": ("bad.csv", b"market_id,lat,lng\nm1,18.1,78.1\n", "application/json")},
        )
        self.assertEqual(r_ct.status_code, 400)

        r_empty = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=Empty_Test",
            headers=hdr_admin,
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        self.assertEqual(r_empty.status_code, 400)

        r_null = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=Null_Test",
            headers=hdr_admin,
            files={"file": ("null.csv", b"market_id,lat,lng\x00\nm1,18.1,78.1\n", "text/csv")},
        )
        self.assertEqual(r_null.status_code, 422)

        r_junk = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=Junk_Test",
            headers=hdr_admin,
            files={"file": ("fake.csv", b'{"not":"csv"}\n', "text/csv")},
        )
        self.assertEqual(r_junk.status_code, 422)

        # 3. Valid small CSV stages dry-run batch cleanly without touching approved records
        before_batches = self.client.get("/geo/enrichment/batches", headers=hdr_admin).json()["batches"]
        r_ok = self.client.post(
            "/geo/enrichment/dry-run-csv?source_name=Bhuvan_Test",
            headers=hdr_admin,
            files={
                "file": (
                    "valid_geo.csv",
                    b"market_id,lat,lng,coordinate_granularity,proposed_status,source_reference\n"
                    b"india_telangana_nizamabad_nizamabad-apmc,18.6725,78.0941,market_point,CANDIDATE,https://bhuvan.nrsc.gov.in\n",
                    "text/csv",
                )
            },
        )
        self.assertEqual(r_ok.status_code, 201)
        self.assertEqual(r_ok.json()["status"], "DRY_RUN")
        self.assertGreater(len(self.client.get("/geo/enrichment/batches", headers=hdr_admin).json()["batches"]), len(before_batches))

    def test_admin_mutation_and_upload_rate_limiting(self) -> None:
        custom_cfg = RateLimitConfig(
            enabled=True,
            window_seconds=60,
            upload_limit=2,
            admin_mutation_limit=2,
            admin_read_limit=10,
        )
        limiter = RateLimiter(custom_cfg)
        limited_app = app_main.create_app(rate_limit_store=limiter.store)
        limited_app.state.rate_limiter = limiter
        limited_client = TestClient(limited_app)

        hdr_admin = {"Authorization": limited_client.post("/auth/login", json={"email": "p41_admin@agropulse.local", "password": "AdminStrongPass99"}).json()["access_token"]}
        hdr_admin = {"Authorization": f"Bearer {hdr_admin['Authorization']}"}

        # 2 allowed admin mutations, 3rd rejected 429
        for idx in range(2):
            res = limited_client.post(
                "/geo/enrichment/dry-run",
                headers=hdr_admin,
                json={"source_name": f"RL_{idx}", "rows": [{"market_id": "m1", "lat": 18.5, "lng": 78.1}]},
            )
            self.assertEqual(res.status_code, 201)
        res_429 = limited_client.post(
            "/geo/enrichment/dry-run",
            headers=hdr_admin,
            json={"source_name": "RL_overflow", "rows": [{"market_id": "m1", "lat": 18.5, "lng": 78.1}]},
        )
        self.assertEqual(res_429.status_code, 429)
        self.assertIn("Retry-After", res_429.headers)

        # Preserve /upload rate limit independently
        for _ in range(2):
            r_up = limited_client.post(
                "/upload/preview",
                headers=hdr_admin,
                files={"file": ("u.csv", _make_ml_csv(22), "text/csv")},
            )
            self.assertEqual(r_up.status_code, 200)
        r_up_429 = limited_client.post(
            "/upload/preview",
            headers=hdr_admin,
            files={"file": ("u.csv", _make_ml_csv(22), "text/csv")},
        )
        self.assertEqual(r_up_429.status_code, 429)

    def test_governance_endpoints_rbac_pagination_unit_isolation_and_read_only_market_quality(self) -> None:
        hdr_admin, _ = self._login_headers("p41_admin@agropulse.local", "AdminStrongPass99")
        hdr_farmer, _ = self._login_headers("p41_farmer@agropulse.local", "FarmerStrongPass99")
        hdr_res, _ = self._login_headers("p41_researcher@agropulse.local", "ResearchStrongPass99")

        endpoints = (
            "/admin/governance/overview",
            "/admin/config/operational",
            "/admin/data-dictionary",
            "/admin/quality/market-records?record_type=quarantined&limit=10",
        )
        for ep in endpoints:
            self.assertEqual(self.client.get(ep).status_code, 401)
            self.assertEqual(self.client.get(ep, headers=hdr_farmer).status_code, 403)
            self.assertEqual(self.client.get(ep, headers=hdr_res).status_code, 403)

        # Governance overview & non-secret config
        ov = self.client.get("/admin/governance/overview", headers=hdr_admin)
        self.assertEqual(ov.status_code, 200)
        ov_body = ov.json()
        self.assertGreaterEqual(ov_body["users_summary"]["total"], 3)
        self.assertIn("market_data_summary", ov_body)
        self.assertIn("service_readiness", ov_body)

        cfg = self.client.get("/admin/config/operational", headers=hdr_admin)
        self.assertEqual(cfg.status_code, 200)
        cfg_body = cfg.json()
        self.assertEqual(cfg_body["admin_api_key_status"], "CONFIGURED")
        self.assertEqual(cfg_body["jwt_signing_key_status"], "CONFIGURED")
        self.assertEqual(cfg_body["data_gov_api_status"], "CONFIGURED")
        self.assertEqual(cfg_body["ai_providers"]["groq"]["status"], "CONFIGURED")
        self.assertEqual(cfg_body["ai_providers"]["gemini"]["status"], "CONFIGURED")
        self.assertEqual(cfg_body["ai_providers"]["groq"]["quota_telemetry"], "UNAVAILABLE")
        self.assertEqual(cfg_body["external_integrations"]["background_scheduler"], "NOT_CONFIGURED")
        self.assertEqual(cfg_body["external_integrations"]["faostat"], "UNAVAILABLE")
        self.assertEqual(cfg_body["rate_limiter"]["scope"], "process-local")

        # Never expose any sentinel secret anywhere in config or overview JSON
        joined_cfg = str(ov_body) + str(cfg_body)
        for s in (
            "SENTINEL_ADMIN_API_KEY_99887766",
            "SENTINEL_JWT_SECRET_KEY_1122334455",
            "SENTINEL_DATA_GOV_SECRET_1234",
            "gsk_SENTINEL_GROQ_SECRET_XYZ",
            "AIzaSENTINEL_GEMINI_SECRET_ABC",
        ):
            self.assertNotIn(s, joined_cfg)

        # Data dictionary enforces strict unit separation
        dd = self.client.get("/admin/data-dictionary", headers=hdr_admin)
        self.assertEqual(dd.status_code, 200)
        dd_body = dd.json()
        self.assertFalse(dd_body["unit_comparability_policy"]["direct_cross_unit_comparison_allowed"])
        self.assertTrue(dd_body["unit_comparability_policy"]["conversion_required"])
        all_units = {u for ds in dd_body["datasets"] for u in ds["unit_standards"]}
        self.assertTrue({"INR/quintal", "EUR/tonne", "USD/mt", "USD/kg"}.issubset(all_units))

        # Bounded pagination & read-only market quality endpoint
        self.assertEqual(
            self.client.get("/admin/quality/market-records?limit=150", headers=hdr_admin).status_code,
            422,
        )
        market_db_path = Path(app_main.market_price_service.repository.db_path)
        market_hash_before = _sha256_file(market_db_path)

        for rtype in ("quarantined", "rejected"):
            q_res = self.client.get(
                f"/admin/quality/market-records?record_type={rtype}&limit=5&offset=0",
                headers=hdr_admin,
            )
            self.assertEqual(q_res.status_code, 200)
            q_body = q_res.json()
            self.assertTrue(q_body["read_only"])
            self.assertFalse(q_body["auto_repair_enabled"])
            self.assertLessEqual(len(q_body["items"]), 5)
            for item in q_body["items"]:
                self.assertNotIn("raw_payload_json", item)
                self.assertIn("reason", item)

        self.assertEqual(_sha256_file(market_db_path), market_hash_before)


if __name__ == "__main__":
    unittest.main()
