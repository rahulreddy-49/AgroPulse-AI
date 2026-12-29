"""P1.3 Real Farm Economics & Profit Intelligence comprehensive test suite."""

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
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.economics_units import (
    HECTARE_TO_ACRE,
    UnitConversionError,
    compute_harvest_quintals_from_yield,
    convert_amount_currency,
    convert_area,
    convert_area_to_acres,
    convert_mass,
    convert_price_to_per_quintal,
)
from services.farm_economics_service import (
    CostLineItem,
    FarmDetailsInput,
    FarmEconomicsScenarioInput,
    RevenueAssumptionInput,
    YieldProductionInput,
    calculate_farm_economics,
    compare_farm_scenarios,
    evaluate_cross_mandi_illustrative_scenarios,
)


def _sample_scenario(
    *,
    crop_id: str = "wheat",
    area: float = 2.0,
    area_unit: str = "acre",
    expected_yield: float | None = 20.0,
    yield_unit: str = "quintal/acre",
    harvested_qty: float | None = None,
    expected_price: float | None = 2500.0,
    price_unit: str = "INR/quintal",
    sell_qty: float | None = None,
    cult_items: list[dict] | None = None,
    sell_items: list[dict] | None = None,
    currency: str = "INR",
    price_source: str = "USER_INPUT",
    obs_date: str | None = None,
) -> FarmEconomicsScenarioInput:
    return FarmEconomicsScenarioInput(
        title="Wheat Test Scenario",
        currency=currency,
        farm_details=FarmDetailsInput(
            country="India",
            state="Telangana",
            district="Nizamabad",
            farm_area=area,
            area_unit=area_unit,
            crop_id=crop_id,
            cultivation_season="Rabi",
        ),
        cultivation_costs=[
            CostLineItem(**c)
            for c in (
                cult_items
                if cult_items is not None
                else [
                    {"category": "seeds", "description": "Seed", "total_cost": 15000.0, "expense_type": "cash"},
                    {"category": "fertilizers", "description": "Fertilizer", "total_cost": 15000.0, "expense_type": "cash"},
                    {"category": "labour", "description": "Family labour allocated", "total_cost": 10000.0, "expense_type": "non_cash"},
                ]
            )
        ],
        yield_production=YieldProductionInput(
            expected_yield=expected_yield,
            yield_unit=yield_unit,
            harvested_quantity=harvested_qty,
            loss_percentage=0.0,
        ),
        selling_expenses=[
            CostLineItem(**s)
            for s in (
                sell_items
                if sell_items is not None
                else [
                    {"category": "transportation", "description": "Tractor freight", "total_cost": 6000.0},
                    {"category": "loading", "description": "Loading & weighing", "total_cost": 4000.0},
                ]
            )
        ],
        revenue_assumptions=RevenueAssumptionInput(
            expected_selling_price=expected_price,
            price_unit=price_unit,
            currency=currency,
            price_source_classification=price_source,
            source_observation_date=obs_date,
            quantity_expected_to_sell=sell_qty,
        ),
    )


class P13UnitConversionTests(unittest.TestCase):
    def test_area_mass_price_conversions_and_rejections(self):
        # Acre <-> Hectare
        self.assertAlmostEqual(convert_area_to_acres(1.0, "hectare"), HECTARE_TO_ACRE, places=5)
        self.assertAlmostEqual(convert_area(1.0, "hectare", "acre"), 2.471054, places=4)
        self.assertAlmostEqual(convert_area(2.471054, "acre", "hectare"), 1.0, places=4)

        # Kilogram / Quintal / Metric Tonne
        self.assertEqual(convert_mass(1.0, "tonne", "quintal"), 10.0)
        self.assertEqual(convert_mass(250.0, "kg", "quintal"), 2.5)
        self.assertEqual(convert_mass(2.5, "quintal", "kg"), 250.0)

        # Price normalization (INR/kg -> INR/quintal, INR/tonne -> INR/quintal)
        self.assertEqual(convert_price_to_per_quintal(25.0, "INR/kg", "INR"), 2500.0)
        self.assertEqual(convert_price_to_per_quintal(25000.0, "INR/tonne", "INR"), 2500.0)

        # Yield * Area across hectare/acre compatibility
        qtl = compute_harvest_quintals_from_yield(1.0, "hectare", 2.0, "tonne/hectare")
        self.assertAlmostEqual(qtl, 20.0, places=4)

        # Reject non-universal traditional area units cleanly
        with self.assertRaises(UnitConversionError):
            convert_area_to_acres(2.0, "bigha")

        # Reject incompatible / currency mismatch & never invent FX rate
        with self.assertRaises(UnitConversionError):
            convert_price_to_per_quintal(300.0, "USD/tonne", "INR")
        with self.assertRaises(UnitConversionError):
            convert_amount_currency(100.0, "USD", "INR")
        self.assertEqual(convert_amount_currency(100.0, "USD", "INR", user_declared_rate=84.5), 8450.0)


class P13EconomicsCalculationEngineTests(unittest.TestCase):
    def test_exact_arithmetic_cash_vs_non_cash_and_provenance(self):
        # ChatGPT core arithmetic verification case:
        # Gross revenue: 1,00,000 (40 qtl * 2500)
        # Cultivation: 40,000 (30,000 cash + 10,000 non-cash)
        # Selling: 10,000 (6,000 transport + 4,000 loading)
        # Total cost: 50,000 -> Net estimated return: 50,000
        sc = _sample_scenario()
        res = calculate_farm_economics(sc)
        m = res["metrics"]
        self.assertEqual(m["calculation_status"], "COMPLETE")
        self.assertEqual(m["total_cultivation_cost"], 40000.0)
        self.assertEqual(m["cultivation_cash_cost"], 30000.0)
        self.assertEqual(m["cultivation_non_cash_cost"], 10000.0)
        self.assertEqual(m["total_selling_cost"], 10000.0)
        self.assertEqual(m["total_cost"], 50000.0)
        self.assertEqual(m["gross_revenue"], 100000.0)
        self.assertEqual(m["net_estimated_return"], 50000.0)
        self.assertEqual(m["net_return_cash_basis"], 60000.0)
        self.assertEqual(m["cost_per_quintal"], 1250.0)
        self.assertEqual(m["break_even_price_per_quintal"], 1250.0)
        self.assertEqual(m["net_return_per_acre"], 25000.0)
        self.assertEqual(m["profit_margin_pct"], 50.0)
        self.assertEqual(res["accounting_basis"], "before_financing_and_taxes")
        self.assertEqual(res["provenance"]["platform_reference_cost_status"], "UNAVAILABLE_USER_INPUT_REQUIRED")

        # Historical vs Forecast provenance distinction warnings
        hist_sc = _sample_scenario(price_source="PLATFORM_OBSERVATION", obs_date="2026-12-18")
        hist_res = calculate_farm_economics(hist_sc)
        self.assertTrue(any("historical platform market observation" in d.lower() for d in hist_res["disclaimers"]))

        fc_sc = _sample_scenario(price_source="PLATFORM_FORECAST", obs_date="2026-12-18")
        fc_res = calculate_farm_economics(fc_sc)
        self.assertTrue(any("statistical forecast" in d.lower() for d in fc_res["disclaimers"]))

    def test_zero_quantity_missing_inputs_negative_costs_and_currency_mismatch(self):
        # Missing yield & price stays INCOMPLETE instead of fabricating 0 revenue
        incomplete = calculate_farm_economics(_sample_scenario(expected_yield=None, expected_price=None))
        self.assertEqual(incomplete["metrics"]["calculation_status"], "INCOMPLETE")
        self.assertIsNone(incomplete["metrics"]["gross_revenue"])
        self.assertIsNone(incomplete["metrics"]["break_even_price_per_quintal"])

        # Zero quantity handles division cleanly without ZeroDivisionError
        zero_qty = calculate_farm_economics(_sample_scenario(expected_yield=0.0, sell_qty=0.0))
        self.assertIsNone(zero_qty["metrics"]["cost_per_quintal"])
        self.assertIsNone(zero_qty["metrics"]["break_even_price_per_quintal"])
        self.assertIsNone(zero_qty["metrics"]["profit_margin_pct"])

        # Negative cost rejected cleanly by Pydantic schema
        with self.assertRaises(ValueError):
            _sample_scenario(cult_items=[{"category": "seeds", "total_cost": -100.0}])

        # Currency mismatch on cost item rejected cleanly
        mismatch_sc = _sample_scenario(cult_items=[{"category": "seeds", "total_cost": 100.0, "currency": "USD"}])
        with self.assertRaises(UnitConversionError):
            calculate_farm_economics(mismatch_sc)

    def test_sensitivity_comparison_and_cross_mandi_non_ranking(self):
        sc_a = _sample_scenario()
        res_a = calculate_farm_economics(sc_a)
        sens = res_a["sensitivity"]
        self.assertEqual(len(sens["selling_price_sensitivity"]), 5)
        self.assertEqual(len(sens["yield_sensitivity"]), 5)
        self.assertEqual(len(sens["transportation_cost_sensitivity"]), 4)
        self.assertEqual(len(sens["cultivation_cost_sensitivity"]), 3)

        # Comparison across two scenarios (different selling price & transport)
        sc_b = _sample_scenario(
            expected_price=2800.0,
            sell_items=[{"category": "transportation", "total_cost": 26000.0}],
        )
        sc_b.title = "Far Mandi Option"
        cmp_res = compare_farm_scenarios([sc_a, sc_b])
        self.assertEqual(cmp_res["scenario_count"], 2)
        self.assertEqual(cmp_res["deltas_vs_first"][1]["gross_revenue_delta_vs_baseline"], 12000.0)
        self.assertEqual(cmp_res["deltas_vs_first"][1]["net_return_delta_vs_baseline"], -4000.0)

        # Cross-mandi preview matches exact CrossMandiIntelligenceService payload shape
        fake_cross_mandi = {
            "canonical_crop_id": "wheat",
            "crop_display_name": "Wheat",
            "markets": [
                {
                    "market_key": "mkt_1",
                    "market_name": "Nizamabad",
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "latest_modal_price": 2550.0,
                    "latest_arrival_date": "2026-12-18",
                    "freshness_status": "FRESH",
                    "coordinates_verified": True,
                    "distance_km": 15.0,
                },
                {
                    "market_key": "mkt_2",
                    "market_name": "Warangal",
                    "state": "Telangana",
                    "district": "Warangal",
                    "latest_modal_price": 2700.0,
                    "latest_arrival_date": "2026-12-18",
                    "freshness_status": "FRESH",
                    "coordinates_verified": False,
                    "distance_km": None,
                },
            ],
        }
        xm_res = evaluate_cross_mandi_illustrative_scenarios(
            sc_a,
            fake_cross_mandi,
            market_transport_overrides_inr={"mkt_1": 2000.0},
        )
        self.assertTrue(xm_res["ranking_withheld_for_incomplete_costs"])
        self.assertIn("higher observed market price does not necessarily produce a higher net farm return", xm_res["notice"].lower())
        self.assertIsNotNone(xm_res["markets"][0]["illustrative_net_return_inr"])
        self.assertIsNone(xm_res["markets"][1]["illustrative_net_return_inr"])


class P13ApiPersistenceAndOwnershipTests(unittest.TestCase):
    def test_auth_required_ownership_isolation_crud_audit_and_migration_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp) / "p13_app.db"
            iso_db = AppDatabase(db_path=tmp_path)
            iso_auth = AuthService(app_db=iso_db)

            with (
                patch.object(app_main, "app_database", iso_db),
                patch.object(app_main, "auth_service", iso_auth),
            ):
                app = app_main.create_app()
                client = TestClient(app)

                payload = _sample_scenario().model_dump()

                # Unauthenticated access rejected on all /economics routes
                self.assertEqual(client.post("/economics/calculate", json=payload).status_code, 401)
                self.assertEqual(client.get("/economics/scenarios").status_code, 401)
                self.assertEqual(client.post("/economics/scenarios", json=payload).status_code, 401)

                # Register & login User A and User B
                for email, name in [("ownerA@example.com", "Farmer A"), ("otherB@example.com", "Farmer B")]:
                    r = client.post(
                        "/auth/register",
                        json={
                            "email": email,
                            "password": "StrongPassword!123",
                            "display_name": name,
                            "accept_consent": True,
                        },
                    )
                    self.assertEqual(r.status_code, 201)

                tok_a = client.post(
                    "/auth/login",
                    json={"email": "ownerA@example.com", "password": "StrongPassword!123"},
                ).json()["access_token"]
                tok_b = client.post(
                    "/auth/login",
                    json={"email": "otherB@example.com", "password": "StrongPassword!123"},
                ).json()["access_token"]
                hdr_a = {"Authorization": f"Bearer {tok_a}"}
                hdr_b = {"Authorization": f"Bearer {tok_b}"}

                # User A calculates, creates, reads, updates, duplicates
                calc_resp = client.post("/economics/calculate", json=payload, headers=hdr_a)
                self.assertEqual(calc_resp.status_code, 200)
                self.assertEqual(calc_resp.json()["metrics"]["net_estimated_return"], 50000.0)

                create_resp = client.post("/economics/scenarios", json=payload, headers=hdr_a)
                self.assertEqual(create_resp.status_code, 201)
                sc_id = create_resp.json()["id"]

                # HTML script tags sanitized in description/title without raw execution tags
                xss_payload = _sample_scenario().model_dump()
                xss_payload["title"] = '<script>alert("x")</script> Safe Name'
                calc_xss = client.post("/economics/calculate", json=xss_payload, headers=hdr_a)
                self.assertEqual(calc_xss.status_code, 200)
                self.assertNotIn("<script>", calc_xss.json()["title"])

                # Cross-user ownership enforcement: User B cannot list, read, update, duplicate, or delete A's scenario
                self.assertEqual(client.get("/economics/scenarios", headers=hdr_b).json()["scenarios"], [])
                self.assertEqual(client.get(f"/economics/scenarios/{sc_id}", headers=hdr_b).status_code, 403)
                self.assertEqual(client.put(f"/economics/scenarios/{sc_id}", json=payload, headers=hdr_b).status_code, 403)
                self.assertEqual(client.post(f"/economics/scenarios/{sc_id}/duplicate", headers=hdr_b).status_code, 403)
                self.assertEqual(client.delete(f"/economics/scenarios/{sc_id}", headers=hdr_b).status_code, 403)

                # User A can update, duplicate, and delete cleanly
                updated_payload = _sample_scenario(expected_price=2750.0).model_dump()
                upd_resp = client.put(f"/economics/scenarios/{sc_id}", json=updated_payload, headers=hdr_a)
                self.assertEqual(upd_resp.status_code, 200)
                self.assertEqual(upd_resp.json()["evaluation"]["metrics"]["gross_revenue"], 110000.0)

                dup_resp = client.post(
                    f"/economics/scenarios/{sc_id}/duplicate",
                    json={"title": "Cloned Scenario"},
                    headers=hdr_a,
                )
                self.assertEqual(dup_resp.status_code, 201)
                dup_id = dup_resp.json()["id"]
                self.assertNotEqual(dup_id, sc_id)
                self.assertEqual(len(client.get("/economics/scenarios", headers=hdr_a).json()["scenarios"]), 2)

                self.assertEqual(client.delete(f"/economics/scenarios/{dup_id}", headers=hdr_a).status_code, 200)
                self.assertEqual(len(client.get("/economics/scenarios", headers=hdr_a).json()["scenarios"]), 1)

                # Audit logs captured both SUCCESS create/update/dup/delete and DENIED cross-user attempt
                with iso_db.connect(write=False) as conn:
                    actions = [
                        (r["action"], r["outcome"])
                        for r in conn.execute("SELECT action, outcome FROM audit_logs").fetchall()
                    ]
                self.assertIn(("ECONOMICS_SCENARIO_CREATE", "SUCCESS"), actions)
                self.assertIn(("ECONOMICS_SCENARIO_READ", "DENIED"), actions)

            # Versioned schema migration rollback & re-apply down to v1 and back up to current head
            reverted = iso_db.rollback_migration(target_version=1)
            self.assertEqual(reverted, [7, 6, 5, 4, 3, 2])
            self.assertEqual(iso_db.get_schema_version(), 1)
            reapplied = iso_db.ensure_migrated()
            self.assertEqual(reapplied, [2, 3, 4, 5, 6, 7])
            self.assertEqual(iso_db.get_schema_version(), 7)


if __name__ == "__main__":
    unittest.main()
