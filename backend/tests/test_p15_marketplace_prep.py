"""P1.5 Marketplace Preparation & Trade Workflows comprehensive test suite."""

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
from services.workspace_service import SavedCropCreateRequest, WorkspacePersonalizationService


class P15MarketplacePrepTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.app_db_path = Path(self.tmp_dir.name) / "p15_app.db"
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
        return self._login(client, email, "StrongPassword!123")

    def _login(self, client: TestClient, email: str, password: str) -> tuple[dict, dict]:
        login = client.post(
            "/auth/login",
            json={"email": email, "password": password},
        )
        self.assertEqual(login.status_code, 200)
        body = login.json()
        return body["user"], {"Authorization": f"Bearer {body['access_token']}"}

    def test_auth_rbac_lot_dispatch_offer_logistics_warehouse_and_ownership(self) -> None:
        # Bootstrap admin so we can create a RESEARCHER user to verify MARKET_PREP_WORKFLOW RBAC denial
        admin = self.auth_svc.bootstrap_admin(
            email="admin_p15@example.com",
            password="StrongPassword!123",
        )
        self.auth_svc.create_user_by_admin(
            email="researcher_p15@example.com",
            password="StrongPassword!123",
            display_name="Research Analyst",
            role="RESEARCHER",
            actor_id=admin["id"],
            actor_role=admin["role"],
        )

        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
        ):
            app = app_main.create_app()
            client = TestClient(app)

            # 1. Unauthenticated requests fail closed with 401
            self.assertEqual(client.get("/marketplace/prep/overview").status_code, 401)
            self.assertEqual(client.get("/marketplace/prep/lots").status_code, 401)
            self.assertEqual(client.post("/marketplace/prep/lots", json={}).status_code, 401)
            self.assertEqual(client.get("/marketplace/prep/dispatches").status_code, 401)
            self.assertEqual(client.get("/marketplace/prep/offers").status_code, 401)
            self.assertEqual(client.get("/marketplace/prep/logistics").status_code, 401)
            self.assertEqual(client.get("/marketplace/prep/warehouses").status_code, 401)

            # 2. RESEARCHER denied with 403 on MARKET_PREP_WORKFLOW routes
            _, hdr_res = self._login(client, "researcher_p15@example.com", "StrongPassword!123")
            self.assertEqual(client.get("/marketplace/prep/overview", headers=hdr_res).status_code, 403)
            self.assertEqual(
                client.post(
                    "/marketplace/prep/lots",
                    json={"canonical_crop_id": "wheat", "quantity": 10, "quantity_unit": "quintal"},
                    headers=hdr_res,
                ).status_code,
                403,
            )

            user_a, hdr_a = self._register_and_login(client, "farmer_a_p15@example.com", "Farmer A")
            _, hdr_b = self._register_and_login(client, "farmer_b_p15@example.com", "Farmer B")

            # 3. Client-supplied user_id rejected strictly with 422 (extra="forbid")
            self.assertEqual(
                client.post(
                    "/marketplace/prep/lots",
                    json={
                        "user_id": "spoofed-id",
                        "canonical_crop_id": "wheat",
                        "quantity": 10,
                        "quantity_unit": "quintal",
                    },
                    headers=hdr_a,
                ).status_code,
                422,
            )

            # Unverified crop / bad mass unit rejected strictly with 422
            self.assertEqual(
                client.post(
                    "/marketplace/prep/lots",
                    json={"canonical_crop_id": "unobtanium", "quantity": 10, "quantity_unit": "quintal"},
                    headers=hdr_a,
                ).status_code,
                422,
            )
            self.assertEqual(
                client.post(
                    "/marketplace/prep/lots",
                    json={"canonical_crop_id": "wheat", "quantity": 10, "quantity_unit": "bushel"},
                    headers=hdr_a,
                ).status_code,
                422,
            )

            # Create canonical produce lot for Farmer A in tonnes -> normalized to 20.0 quintals
            lot_res = client.post(
                "/marketplace/prep/lots",
                json={
                    "canonical_crop_id": "turmeric",
                    "variety": "Finger",
                    "grade": "Local",
                    "quantity": 2.0,
                    "quantity_unit": "tonne",
                    "harvest_date": "2026-12-20",
                    "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                    "farm_location": "Nizamabad Plot 4",
                    "quality_notes": "Sun dried under 12pct moisture",
                    "status": "READY",
                },
                headers=hdr_a,
            )
            self.assertEqual(lot_res.status_code, 201)
            lot = lot_res.json()
            lot_id = lot["id"]
            self.assertEqual(lot["normalized_quintals"], 20.0)
            self.assertEqual(lot["status"], "READY")

            # User B cannot read overview containing A's lot, update A's lot, or delete A's lot (403 + DENIED audit)
            self.assertEqual(client.get("/marketplace/prep/overview", headers=hdr_b).json()["lots"], [])
            self.assertEqual(
                client.patch(f"/marketplace/prep/lots/{lot_id}", json={"status": "ARCHIVED"}, headers=hdr_b).status_code,
                403,
            )
            self.assertEqual(client.delete(f"/marketplace/prep/lots/{lot_id}", headers=hdr_b).status_code, 403)

            # 4. Dispatch preparation & lot ownership check
            self.assertEqual(
                client.post(
                    "/marketplace/prep/dispatches",
                    json={
                        "lot_id": lot_id,
                        "source_location": "B Yard",
                        "destination_location": "Mandi",
                        "dispatch_quantity": 5,
                        "quantity_unit": "quintal",
                        "planned_dispatch_date": "2026-12-29",
                    },
                    headers=hdr_b,
                ).status_code,
                403,
            )
            disp_res = client.post(
                "/marketplace/prep/dispatches",
                json={
                    "lot_id": lot_id,
                    "source_location": "Nizamabad Farm Shed",
                    "destination_location": "Nizamabad Mandi Yard",
                    "destination_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                    "dispatch_quantity": 1000,
                    "quantity_unit": "kg",
                    "planned_dispatch_date": "2026-12-29",
                    "vehicle_details": "Mini Truck TS-16",
                    "packaging_notes": "20 bags x 50kg",
                    "handling_notes": "Keep dry",
                    "status": "READY",
                },
                headers=hdr_a,
            )
            self.assertEqual(disp_res.status_code, 201)
            disp = disp_res.json()
            self.assertEqual(disp["normalized_quintals"], 10.0)
            self.assertEqual(disp["document_classification"], "INTERNAL_PREPARATION_DOCUMENT_NOT_OFFICIAL_ENAM")
            self.assertIn("not an official e-nam", disp["disclaimer"].lower())

            patch_disp = client.patch(
                f"/marketplace/prep/dispatches/{disp['id']}",
                json={"status": "DISPATCHED"},
                headers=hdr_a,
            )
            self.assertEqual(patch_disp.status_code, 200)
            self.assertEqual(patch_disp.json()["status"], "DISPATCHED")

            # 5. Manual Buyer Offer evaluation: unit conversions & missing-cost withholding
            # Offer 1: 26 INR/kg (= 2600 INR/quintal), 500 kg (= 5.0 quintals), gross = 13,000 INR
            # Deductions unconfirmed & no complete logistics plan -> net realization MUST be withheld!
            ofr1_res = client.post(
                "/marketplace/prep/offers",
                json={
                    "lot_id": lot_id,
                    "buyer_reference": "Manual Buyer #1",
                    "offered_price": 26,
                    "price_unit": "INR/kg",
                    "currency": "INR",
                    "offered_quantity": 500,
                    "quantity_unit": "kg",
                    "offer_date": "2026-12-27",
                    "deductions": [{"label": "Commission", "amount": 250, "currency": "INR"}],
                    "deductions_confirmed": False,
                    "reference_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
                },
                headers=hdr_a,
            )
            self.assertEqual(ofr1_res.status_code, 201)
            ofr1 = ofr1_res.json()
            self.assertEqual(ofr1["normalized_price_per_quintal"], 2600.0)
            self.assertEqual(ofr1["normalized_quintals"], 5.0)
            self.assertEqual(ofr1["gross_offer_value"], 13000.0)
            self.assertEqual(ofr1["total_deductions"], 250.0)
            self.assertIsNotNone(ofr1["observed_market_benchmark"])
            self.assertIsNotNone(ofr1["price_diff_vs_observed_inr_quintal"])
            self.assertIsNone(ofr1["estimated_net_realization"])
            self.assertEqual(ofr1["net_realization_status"], "WITHHELD_INCOMPLETE_COSTS")
            self.assertGreaterEqual(len(ofr1["missing_cost_requirements"]), 2)

            # Offer 2: 27000 INR/tonne (= 2700 INR/quintal), 1 tonne (= 10 quintals), deductions confirmed,
            # BUT logistics plan is still incomplete -> still withheld!
            self.assertEqual(
                client.post(
                    "/marketplace/prep/logistics",
                    json={
                        "lot_id": lot_id,
                        "title": "Partial Haulage Draft",
                        "currency": "INR",
                        "costs": [{"category": "transport", "description": "Truck", "amount": 1200, "currency": "INR"}],
                        "costs_complete": False,
                    },
                    headers=hdr_a,
                ).status_code,
                201,
            )
            ofr2_res = client.post(
                "/marketplace/prep/offers",
                json={
                    "lot_id": lot_id,
                    "buyer_reference": "Manual Buyer #2",
                    "offered_price": 27000,
                    "price_unit": "INR/tonne",
                    "currency": "INR",
                    "offered_quantity": 1.0,
                    "quantity_unit": "tonne",
                    "offer_date": "2026-12-27",
                    "deductions": [{"label": "Commission + Weighment", "amount": 500, "currency": "INR"}],
                    "deductions_confirmed": True,
                },
                headers=hdr_a,
            )
            self.assertEqual(ofr2_res.status_code, 201)
            ofr2 = ofr2_res.json()
            self.assertEqual(ofr2["normalized_price_per_quintal"], 2700.0)
            self.assertEqual(ofr2["normalized_quintals"], 10.0)
            self.assertEqual(ofr2["gross_offer_value"], 27000.0)
            self.assertIsNone(ofr2["estimated_net_realization"])
            self.assertEqual(ofr2["net_realization_status"], "WITHHELD_INCOMPLETE_COSTS")

            # Add a complete INR logistics plan (transport 1500 + loading 300 = 1800)
            log_res = client.post(
                "/marketplace/prep/logistics",
                json={
                    "lot_id": lot_id,
                    "title": "Complete Mandi Logistics",
                    "currency": "INR",
                    "costs": [
                        {"category": "transport", "description": "Truck haulage", "amount": 1500, "currency": "INR"},
                        {"category": "loading", "description": "Labour", "amount": 300, "currency": "INR"},
                    ],
                    "costs_complete": True,
                },
                headers=hdr_a,
            )
            self.assertEqual(log_res.status_code, 201)
            self.assertEqual(log_res.json()["total_logistics_cost"], 1800.0)

            # Re-fetch offers: ofr2 now computes net realization (27000 - 500 - 1800 = 24700),
            # while ofr1 remains WITHHELD because deductions_confirmed is still False
            offers_after = {o["id"]: o for o in client.get("/marketplace/prep/offers", headers=hdr_a).json()["offers"]}
            self.assertEqual(offers_after[ofr1["id"]]["net_realization_status"], "WITHHELD_INCOMPLETE_COSTS")
            self.assertIsNone(offers_after[ofr1["id"]]["estimated_net_realization"])
            self.assertEqual(offers_after[ofr2["id"]]["net_realization_status"], "ESTIMATED_USER_INPUTS")
            self.assertEqual(offers_after[ofr2["id"]]["applied_logistics_cost"], 1800.0)
            self.assertEqual(offers_after[ofr2["id"]]["estimated_net_realization"], 24700.0)

            # User B cannot access or delete A's dispatch/offer/logistics
            self.assertEqual(client.delete(f"/marketplace/prep/dispatches/{disp['id']}", headers=hdr_b).status_code, 403)
            self.assertEqual(client.delete(f"/marketplace/prep/offers/{ofr1['id']}", headers=hdr_b).status_code, 403)
            self.assertEqual(client.delete(f"/marketplace/prep/logistics/{log_res.json()['id']}", headers=hdr_b).status_code, 403)

            # 6. Warehouse preparation validation & explicit non-WDRA provenance
            self.assertEqual(
                client.post(
                    "/marketplace/prep/warehouses",
                    json={
                        "lot_id": lot_id,
                        "warehouse_name": "Bad Duration",
                        "planned_quantity": 5,
                        "quantity_unit": "quintal",
                        "duration_days": 0,
                    },
                    headers=hdr_a,
                ).status_code,
                422,
            )
            wh_res = client.post(
                "/marketplace/prep/warehouses",
                json={
                    "lot_id": lot_id,
                    "warehouse_name": "Private Gramin Godown",
                    "warehouse_location": "Nizamabad Outer Ring",
                    "planned_quantity": 10,
                    "quantity_unit": "quintal",
                    "duration_days": 45,
                    "storage_conditions": "Cool dry pallets",
                    "estimated_charge": None,
                    "currency": "INR",
                    "charge_basis": "Pending quote",
                },
                headers=hdr_a,
            )
            self.assertEqual(wh_res.status_code, 201)
            wh = wh_res.json()
            self.assertIsNone(wh["estimated_charge"])
            self.assertEqual(wh["directory_provenance"], "USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY")
            self.assertEqual(client.delete(f"/marketplace/prep/warehouses/{wh['id']}", headers=hdr_b).status_code, 403)

            # Archive lot hides from default overview and shows when include_archived=true
            self.assertEqual(
                client.patch(f"/marketplace/prep/lots/{lot_id}", json={"status": "ARCHIVED"}, headers=hdr_a).status_code,
                200,
            )
            self.assertEqual(len(client.get("/marketplace/prep/overview", headers=hdr_a).json()["lots"]), 0)
            self.assertEqual(
                len(client.get("/marketplace/prep/overview?include_archived=true", headers=hdr_a).json()["lots"]),
                1,
            )

            # Verify DENIED audit events recorded for cross-user access attempts
            with self.app_db.connect() as conn:
                denied_rows = conn.execute(
                    "SELECT COUNT(*) FROM audit_logs WHERE action LIKE 'MARKETPLACE_%' AND outcome = 'DENIED'"
                ).fetchone()[0]
                self.assertGreaterEqual(denied_rows, 5)
            _ = user_a

    def test_v4_migration_and_rollback_preserve_v1_v2_v3_and_market_db(self) -> None:
        u = self.auth_svc.register_farmer(
            email="mig_p15@example.com",
            password="StrongPassword!123",
            display_name="Migration Farmer",
        )
        econ = FarmEconomicsScenarioStore(app_db=self.app_db)
        sc = econ.create_for_user(
            u["id"],
            FarmEconomicsScenarioInput(
                title="Pre-v4 Economics",
                farm_details=FarmDetailsInput(farm_area=1.5, area_unit="acre", crop_id="wheat"),
                yield_production=YieldProductionInput(expected_yield=15),
                revenue_assumptions=RevenueAssumptionInput(expected_selling_price=2500),
            ),
        )
        ws = WorkspacePersonalizationService(app_db=self.app_db)
        ws.add_saved_crop(u["id"], SavedCropCreateRequest(canonical_crop_id="wheat", is_default=True))

        self.assertEqual(self.app_db.get_schema_version(), 7)
        reverted = self.app_db.rollback_migration(target_version=3)
        self.assertEqual(reverted, [7, 6, 5, 4])
        self.assertEqual(self.app_db.get_schema_version(), 3)

        # User, Farm Economics scenario (v2), and Saved Crop (v3) survive v4 rollback intact
        self.assertIsNotNone(econ.get_owned(sc["id"], u["id"]))
        self.assertEqual(len(ws.list_saved_crops(u["id"])), 1)

        reapplied = self.app_db.ensure_migrated()
        self.assertEqual(reapplied, [4, 5, 6, 7])
        self.assertEqual(self.app_db.get_schema_version(), 7)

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
