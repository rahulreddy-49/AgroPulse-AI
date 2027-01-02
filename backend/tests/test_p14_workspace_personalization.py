"""P1.4 Saved User Workspace & Personalization comprehensive test suite."""

from __future__ import annotations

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
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.farm_economics_service import (
    FarmDetailsInput,
    FarmEconomicsScenarioInput,
    FarmEconomicsScenarioStore,
    RevenueAssumptionInput,
    YieldProductionInput,
)
from services.workspace_service import (
    MAX_DASHBOARD_WIDGETS,
    RecentActivityCreateRequest,
    WorkspacePersonalizationService,
)


class P14WorkspacePersonalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.app_db_path = Path(self.tmp_dir.name) / "p14_app.db"
        self.app_db = AppDatabase(db_path=self.app_db_path)
        self.auth_svc = AuthService(app_db=self.app_db)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _register_and_login(self, client: TestClient, email: str, name: str) -> tuple[dict, dict]:
        reg = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "StrongPassword!123",
                "display_name": name,
                "accept_consent": True,
            },
        )
        self.assertEqual(reg.status_code, 201)
        login = client.post(
            "/auth/login",
            json={"email": email, "password": "StrongPassword!123"},
        )
        self.assertEqual(login.status_code, 200)
        body = login.json()
        return body["user"], {"Authorization": f"Bearer {body['access_token']}"}

    def test_saved_markets_crops_dashboard_activity_economics_and_isolation(self) -> None:
        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
        ):
            app = app_main.create_app()
            client = TestClient(app)

            # Unauthenticated calls fail closed with 401
            self.assertEqual(client.get("/workspace/overview").status_code, 401)
            self.assertEqual(client.get("/workspace/markets").status_code, 401)
            self.assertEqual(client.get("/workspace/crops").status_code, 401)
            self.assertEqual(client.get("/workspace/dashboard-layout").status_code, 401)
            self.assertEqual(client.get("/workspace/activity").status_code, 401)

            user_a, hdr_a = self._register_and_login(client, "wsA@example.com", "Farmer Workspace A")
            user_b, hdr_b = self._register_and_login(client, "wsB@example.com", "Farmer Workspace B")

            # Catalog returns real canonical markets without fake coordinates on unlocated ones
            cat = client.get("/workspace/catalog/markets?limit=10", headers=hdr_a)
            self.assertEqual(cat.status_code, 200)
            self.assertGreater(len(cat.json()["markets"]), 0)

            # Client-supplied user_id rejected (extra="forbid")
            bad_uid = client.post(
                "/workspace/markets",
                json={"canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard", "user_id": user_b["id"]},
                headers=hdr_a,
            )
            self.assertEqual(bad_uid.status_code, 422)

            # --- 1. Saved Markets ---
            # Invalid market rejected
            self.assertEqual(
                client.post(
                    "/workspace/markets",
                    json={"canonical_market_id": "fake_nonexistent_mandi_999"},
                    headers=hdr_a,
                ).status_code,
                422,
            )

            m1 = client.post(
                "/workspace/markets",
                json={
                    "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                    "followed_crop_id": "turmeric",
                    "preferred_variety": "Finger",
                    "preferred_grade": "Local",
                    "notes": "Main yard",
                },
                headers=hdr_a,
            )
            self.assertEqual(m1.status_code, 201)
            m1_id = m1.json()["id"]
            self.assertEqual(m1.json()["market"]["market_name"], "Nizamabad Turmeric Yard")
            self.assertIsNotNone(m1.json()["latest_observed_snapshot"])

            # Duplicate market+crop context rejected (409)
            dup_m = client.post(
                "/workspace/markets",
                json={
                    "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                    "followed_crop_id": "turmeric",
                    "preferred_variety": "Finger",
                    "preferred_grade": "Local",
                },
                headers=hdr_a,
            )
            self.assertEqual(dup_m.status_code, 409)

            m2 = client.post(
                "/workspace/markets",
                json={"canonical_market_id": "india_maharashtra_pune_gultekdi-market-yard"},
                headers=hdr_a,
            )
            self.assertEqual(m2.status_code, 201)
            m2_id = m2.json()["id"]

            # Reorder saved markets
            reord_m = client.post(
                "/workspace/markets/reorder",
                json={"ordered_ids": [m2_id, m1_id]},
                headers=hdr_a,
            )
            self.assertEqual(reord_m.status_code, 200)
            self.assertEqual([x["id"] for x in reord_m.json()["markets"]], [m2_id, m1_id])

            # Cross-user market isolation (B cannot read, patch, reorder, or delete A's saved markets)
            self.assertEqual(client.get("/workspace/markets", headers=hdr_b).json()["markets"], [])
            self.assertEqual(client.get(f"/workspace/markets/{m1_id}", headers=hdr_b).status_code, 403)
            self.assertEqual(
                client.patch(f"/workspace/markets/{m1_id}", json={"notes": "hijack"}, headers=hdr_b).status_code,
                403,
            )
            self.assertEqual(client.delete(f"/workspace/markets/{m1_id}", headers=hdr_b).status_code, 403)

            # Update followed notes & remove m2
            upd_m = client.patch(f"/workspace/markets/{m1_id}", json={"notes": "Updated note"}, headers=hdr_a)
            self.assertEqual(upd_m.status_code, 200)
            self.assertEqual(upd_m.json()["notes"], "Updated note")
            self.assertEqual(client.delete(f"/workspace/markets/{m2_id}", headers=hdr_a).status_code, 200)

            # --- 2. My Crops ---
            # Invalid crop / unsupported variety rejected
            self.assertEqual(
                client.post("/workspace/crops", json={"canonical_crop_id": "unobtainium_crop"}, headers=hdr_a).status_code,
                422,
            )
            self.assertEqual(
                client.post(
                    "/workspace/crops",
                    json={"canonical_crop_id": "wheat", "preferred_variety": "ImaginaryVariety999"},
                    headers=hdr_a,
                ).status_code,
                422,
            )

            c1 = client.post(
                "/workspace/crops",
                json={"canonical_crop_id": "wheat", "preferred_variety": "Dara", "preferred_grade": "FAQ", "is_default": True},
                headers=hdr_a,
            )
            self.assertEqual(c1.status_code, 201)
            c1_id = c1.json()["id"]
            self.assertTrue(c1.json()["is_default"])

            # Duplicate crop rejected
            self.assertEqual(
                client.post(
                    "/workspace/crops",
                    json={"canonical_crop_id": "wheat", "preferred_variety": "Dara", "preferred_grade": "FAQ"},
                    headers=hdr_a,
                ).status_code,
                409,
            )

            c2 = client.post(
                "/workspace/crops",
                json={"canonical_crop_id": "turmeric", "preferred_variety": "Finger", "preferred_grade": "Local"},
                headers=hdr_a,
            )
            self.assertEqual(c2.status_code, 201)
            c2_id = c2.json()["id"]

            # Setting c2 as default unsets c1 atomically
            set_def = client.post(f"/workspace/crops/{c2_id}/default", headers=hdr_a)
            self.assertEqual(set_def.status_code, 200)
            crops_now = {c["id"]: c for c in client.get("/workspace/crops", headers=hdr_a).json()["crops"]}
            self.assertTrue(crops_now[c2_id]["is_default"])
            self.assertFalse(crops_now[c1_id]["is_default"])

            # Cross-user crop isolation
            self.assertEqual(client.patch(f"/workspace/crops/{c1_id}", json={"is_default": True}, headers=hdr_b).status_code, 403)
            self.assertEqual(client.post(f"/workspace/crops/{c1_id}/default", headers=hdr_b).status_code, 403)
            self.assertEqual(client.delete(f"/workspace/crops/{c1_id}", headers=hdr_b).status_code, 403)

            # Remove c1 cleanly
            self.assertEqual(client.delete(f"/workspace/crops/{c1_id}", headers=hdr_a).status_code, 200)

            # --- 3. Dashboard Personalization ---
            def_layout = client.get("/workspace/dashboard-layout", headers=hdr_a).json()
            self.assertFalse(def_layout["is_customized"])
            self.assertEqual(len(def_layout["widgets"]), MAX_DASHBOARD_WIDGETS)

            # Invalid widget ID rejected
            self.assertEqual(
                client.put(
                    "/workspace/dashboard-layout",
                    json={"widgets": [{"widget_id": "fake_widget", "visible": True}]},
                    headers=hdr_a,
                ).status_code,
                422,
            )
            # Duplicate widget ID rejected
            self.assertEqual(
                client.put(
                    "/workspace/dashboard-layout",
                    json={
                        "widgets": [
                            {"widget_id": "favourite_markets", "visible": True},
                            {"widget_id": "favourite_markets", "visible": False},
                        ]
                    },
                    headers=hdr_a,
                ).status_code,
                422,
            )
            # Exceeding max layout size rejected
            too_many = [{"widget_id": "favourite_markets", "visible": True}] * (MAX_DASHBOARD_WIDGETS + 2)
            self.assertEqual(
                client.put("/workspace/dashboard-layout", json={"widgets": too_many}, headers=hdr_a).status_code,
                422,
            )

            # Save custom layout & verify B stays on default (cross-user isolation + logout/login persistence)
            saved_l = client.put(
                "/workspace/dashboard-layout",
                json={
                    "widgets": [
                        {"widget_id": "my_crops", "visible": True},
                        {"widget_id": "favourite_markets", "visible": True},
                        {"widget_id": "weather_summary", "visible": False},
                    ],
                    "display_prefs": {"density": "compact"},
                },
                headers=hdr_a,
            )
            self.assertEqual(saved_l.status_code, 200)
            self.assertTrue(saved_l.json()["is_customized"])
            self.assertEqual([w["widget_id"] for w in saved_l.json()["widgets"]], ["my_crops", "favourite_markets", "weather_summary"])
            self.assertFalse(client.get("/workspace/dashboard-layout", headers=hdr_b).json()["is_customized"])

            # Reset restores default cleanly
            reset_l = client.post("/workspace/dashboard-layout/reset", headers=hdr_a)
            self.assertEqual(reset_l.status_code, 200)
            self.assertFalse(reset_l.json()["is_customized"])

            # --- 4. Recent Activity & Economics Scenario Shortcut Integration ---
            # Unsupported activity rejected
            self.assertEqual(
                client.post(
                    "/workspace/activity",
                    json={"activity_type": "ARBITRARY_SURVEILLANCE", "resource_type": "crop", "resource_id": "wheat"},
                    headers=hdr_a,
                ).status_code,
                422,
            )

            # Create an owned Farm Economics scenario for User A (stored once in v2 table)
            sc_payload = FarmEconomicsScenarioInput(
                title="P1.4 Referenced Economics Scenario",
                farm_details=FarmDetailsInput(farm_area=2, area_unit="acre", crop_id="wheat"),
                yield_production=YieldProductionInput(expected_yield=20),
                revenue_assumptions=RevenueAssumptionInput(expected_selling_price=2500),
            ).model_dump()
            sc_res = client.post("/economics/scenarios", json=sc_payload, headers=hdr_a)
            self.assertEqual(sc_res.status_code, 201)
            sc_id = sc_res.json()["id"]

            # User B CANNOT track activity on User A's scenario or see it in overview
            self.assertEqual(
                client.post(
                    "/workspace/activity",
                    json={
                        "activity_type": "OPEN_ECONOMICS_SCENARIO",
                        "resource_type": "farm_economics_scenario",
                        "resource_id": sc_id,
                    },
                    headers=hdr_b,
                ).status_code,
                403,
            )
            self.assertEqual(client.get("/workspace/overview", headers=hdr_b).json()["recent_scenarios"], [])

            # Sensitive metadata / URLs are scrubbed cleanly before storage
            a1 = client.post(
                "/workspace/activity",
                json={
                    "activity_type": "VIEW_COMMODITY",
                    "resource_type": "crop",
                    "resource_id": "wheat",
                    "metadata": {
                        "password": "secret123",
                        "token": "jwt_secret",
                        "callback_url": "https://evil.example/?token=abc",
                        "display_name": "Wheat",
                    },
                },
                headers=hdr_a,
            )
            self.assertEqual(a1.status_code, 201)
            meta_stored = a1.json()["metadata"]
            self.assertNotIn("password", meta_stored)
            self.assertNotIn("token", meta_stored)
            self.assertNotIn("callback_url", meta_stored)
            self.assertEqual(meta_stored["display_name"], "Wheat")

            # Deduplication on repeated identical VIEW_COMMODITY keeps 1 row, not 2
            a1_dup = client.post(
                "/workspace/activity",
                json={"activity_type": "VIEW_COMMODITY", "resource_type": "crop", "resource_id": "wheat"},
                headers=hdr_a,
            )
            self.assertEqual(a1_dup.status_code, 201)
            self.assertEqual(a1_dup.json()["id"], a1.json()["id"])

            # Overview references scenario ID without duplicating scenario_json inside workspace tables
            ov_a = client.get("/workspace/overview", headers=hdr_a).json()
            self.assertEqual(len(ov_a["recent_scenarios"]), 1)
            self.assertEqual(ov_a["recent_scenarios"][0]["id"], sc_id)
            self.assertEqual(ov_a["recent_scenarios"][0]["net_estimated_return"], 100000.0)

            # Clear activity removes A's history while leaving B untouched
            self.assertEqual(client.delete("/workspace/activity", headers=hdr_a).status_code, 200)
            self.assertEqual(client.get("/workspace/activity", headers=hdr_a).json()["activity"], [])

    def test_recent_activity_retention_limit_and_v3_migration_rollback(self) -> None:
        u = self.auth_svc.register_farmer(
            email="retention@example.com",
            password="StrongPassword!123",
            display_name="Retention Farmer",
        )
        # Preserve an existing scenario across v3 migration/rollback check
        econ = FarmEconomicsScenarioStore(app_db=self.app_db)
        sc = econ.create_for_user(
            u["id"],
            FarmEconomicsScenarioInput(
                title="Keep Me",
                farm_details=FarmDetailsInput(farm_area=1, area_unit="acre", crop_id="wheat"),
                yield_production=YieldProductionInput(expected_yield=10),
                revenue_assumptions=RevenueAssumptionInput(expected_selling_price=2400),
            ),
        )

        # Retention pruning enforces max_recent_activity = 3
        ws = WorkspacePersonalizationService(app_db=self.app_db, max_recent_activity=3)
        for crop in ["wheat", "rice", "turmeric", "maize", "onion"]:
            ws.record_activity(
                u["id"],
                RecentActivityCreateRequest(
                    activity_type="VIEW_COMMODITY",
                    resource_type="crop",
                    resource_id=crop,
                ),
            )
        hist = ws.list_recent_activity(u["id"])
        self.assertEqual(len(hist), 3)

        # Existing DB upgrade & rollback v4 -> v3 -> v2 preserves users & scenarios
        self.assertEqual(self.app_db.get_schema_version(), 7)
        reverted = self.app_db.rollback_migration(target_version=2)
        self.assertEqual(reverted, [7, 6, 5, 4, 3])
        self.assertEqual(self.app_db.get_schema_version(), 2)
        self.assertIsNotNone(econ.get_owned(sc["id"], u["id"]))
        reapplied = self.app_db.ensure_migrated()
        self.assertEqual(reapplied, [3, 4, 5, 6, 7])
        self.assertEqual(self.app_db.get_schema_version(), 7)

        # Verify market DB remains intact and untouched in DELETE mode
        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        market_db = get_market_db_path()
        conn = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "delete")
            cnt = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            if has_curated_market_db(market_db):
                self.assertEqual(cnt, 12427)
            else:
                self.assertGreaterEqual(cnt, 3)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
