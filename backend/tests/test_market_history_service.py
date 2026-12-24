import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

import main as app_main
from schemas.prediction import DataClassification
from services.market_price_service import MONTHLY_AGGREGATION_METHOD, MarketPriceService
from services.market_repository import MarketRepository
from services.market_validator import validate_batch


class MarketHistoryServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "market_history_test.db"
        self.repo = MarketRepository(db_path=self.db_path)
        self.svc = MarketPriceService(repository=self.repo)
        self.orig_svc = app_main.market_price_service
        app_main.market_price_service = self.svc
        self.client = TestClient(app_main.app)

        ref_today = date(2026, 12, 18)
        batch = validate_batch(
            [
                # Variety 1: Finger / Local (3 distinct dates + 2 same-day quotes on 2026-12-05, gap Dec 5 -> Dec 18)
                {
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "market": "Nizamabad APMC",
                    "commodity": "Turmeric",
                    "variety": "Finger",
                    "grade": "Local",
                    "arrival_date": "01/11/2026",
                    "min_price": "13500",
                    "max_price": "14500",
                    "modal_price": "14000",
                },
                {
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "market": "Nizamabad APMC",
                    "commodity": "Turmeric",
                    "variety": "Finger",
                    "grade": "Local",
                    "arrival_date": "05/12/2026",
                    "min_price": "14200",
                    "max_price": "15200",
                    "modal_price": "14800",
                },
                {
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "market": "Nizamabad APMC",
                    "commodity": "Turmeric",
                    "variety": "Finger",
                    "grade": "Local",
                    "arrival_date": "18/12/2026",
                    "min_price": "15000",
                    "max_price": "16500",
                    "modal_price": "15800",
                },
                # Different variety in same mandi: Bulb / Local (must NEVER be mixed with Finger)
                {
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "market": "Nizamabad APMC",
                    "commodity": "Turmeric",
                    "variety": "Bulb",
                    "grade": "Local",
                    "arrival_date": "18/12/2026",
                    "min_price": "11000",
                    "max_price": "12000",
                    "modal_price": "11500",
                },
                # Single-observation state fallback (for Telangana Rice)
                {
                    "state": "Telangana",
                    "district": "Suryapet",
                    "market": "Huzurnagar APMC",
                    "commodity": "Paddy(Common)",
                    "variety": "Other",
                    "grade": "FAQ",
                    "arrival_date": "11/12/2026",
                    "min_price": "2400",
                    "max_price": "2500",
                    "modal_price": "2461",
                },
                # Today's live observation
                {
                    "state": "Punjab",
                    "district": "Fazilka",
                    "market": "Abohar APMC",
                    "commodity": "Wheat",
                    "variety": "Other",
                    "grade": "FAQ",
                    "arrival_date": "18/12/2026",
                    "min_price": "2600",
                    "max_price": "2750",
                    "modal_price": "2680",
                },
            ],
            source_dataset_id="35985678-0d79-46b4-9ed6-6f13308a1d24",
            source_name="data.gov.in AGMARKNET Historical",
            verification_status="verified_official",
            reference_date=ref_today,
        )
        self.repo.upsert_observations(batch.accepted)

        # Insert second observation on identical date (2026-12-05) with different grade/variety=Finger/Local
        # Note DB uniqueness is (arrival_date, state, district, market, commodity, variety, grade)
        # so same-date quote with distinct variety/grade OR distinct commodity alias preserves independently
        same_day_alias = validate_batch(
            [
                {
                    "state": "Telangana",
                    "district": "Nizamabad",
                    "market": "Nizamabad APMC",
                    "commodity": "Turmeric",
                    "variety": "Finger",
                    "grade": "FAQ",
                    "arrival_date": "05/12/2026",
                    "min_price": "14600",
                    "max_price": "15400",
                    "modal_price": "15000",
                }
            ],
            source_dataset_id="9ef84268-d588-465a-a308-a864a43d0070",
            source_name="data.gov.in AGMARKNET Daily",
            verification_status="verified_official",
            reference_date=ref_today,
        )
        self.repo.upsert_observations(same_day_alias.accepted)

    def tearDown(self):
        app_main.market_price_service = self.orig_svc
        self.tmp_dir.cleanup()

    def test_exact_variety_and_grade_filtering_never_mixes_series(self):
        res = self.svc.get_market_price(
            crop="Turmeric",
            country="India",
            state="Telangana",
            district="Nizamabad",
            market="Nizamabad APMC",
            variety="Finger",
            grade="Local",
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(res["selected_variety"], "Finger")
        self.assertEqual(res["selected_grade"], "Local")
        self.assertFalse(res["series_disambiguation_required"])
        self.assertEqual(len(res["available_series"]), 3)
        self.assertEqual(res["total_observations"], 3)
        self.assertEqual(res["distinct_dates_count"], 3)
        # Chronological ordering without mixing Bulb (11500)
        dates = [pt["arrival_date"] for pt in res["daily_series"]]
        self.assertEqual(dates, ["2026-11-01", "2026-12-05", "2026-12-18"])
        self.assertEqual([pt["modal_price"] for pt in res["daily_series"]], [14000.0, 14800.0, 15800.0])

        # Traceable monthly arithmetic average: Nov=14000, Dec=(14800+15800)/2=15300
        self.assertEqual(res["monthly_aggregation_method"], MONTHLY_AGGREGATION_METHOD)
        self.assertEqual(len(res["monthly_prices"]), 2)
        self.assertEqual(res["monthly_prices"][0]["price_inr"], 14000.0)
        self.assertEqual(res["monthly_prices"][0]["observation_count"], 1)
        self.assertEqual(res["monthly_prices"][1]["price_inr"], 15300.0)
        self.assertEqual(res["monthly_prices"][1]["observation_count"], 2)
        self.assertEqual(res["monthly_prices"][1]["min_price"], 14200.0)
        self.assertEqual(res["monthly_prices"][1]["max_price"], 16500.0)

    def test_unqualified_multi_series_flags_disambiguation_without_averaging(self):
        res = self.svc.get_market_price(
            crop="Turmeric",
            country="India",
            state="Telangana",
            district="Nizamabad",
            market="Nizamabad APMC",
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertTrue(res["series_disambiguation_required"])
        self.assertEqual(res["selected_variety"], "Finger")
        self.assertEqual(res["selected_grade"], "Local")
        # Must NOT average Bulb 11500 with Finger 15800 on 2026-12-18
        self.assertEqual(res["price_per_quintal"], 15800.0)

    def test_same_date_distinct_live_record_classification_and_single_obs_volatility(self):
        # Finger/FAQ from daily resource on 2026-12-05 -> single observation
        res = self.svc.get_market_price(
            crop="Turmeric",
            country="India",
            state="Telangana",
            district="Nizamabad",
            market="Nizamabad APMC",
            variety="Finger",
            grade="FAQ",
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(res["total_observations"], 1)
        self.assertEqual(res["distinct_dates_count"], 1)
        self.assertFalse(res["volatility_available"])
        self.assertEqual(res["trend"], "Insufficient History")
        self.assertEqual(res["daily_series"][0]["data_classification"], DataClassification.LIVE_MARKET_PRICE.value)

    def test_empty_series_bowenpally_no_synthetic_and_explicit_state_aggregate(self):
        exact_empty = self.svc.get_market_price(
            crop="Rice",
            country="India",
            state="Telangana",
            district="Hyderabad",
            market="Bowenpally Market",
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(exact_empty["provenance_status"], "no_verified_market_data")
        self.assertFalse(exact_empty["is_synthetic"])
        self.assertEqual(exact_empty["daily_series"], [])
        self.assertTrue(exact_empty["state_aggregate_available"])

        agg = self.svc.get_market_price(
            crop="Rice",
            country="India",
            state="Telangana",
            district="Hyderabad",
            market="Bowenpally Market",
            allow_state_aggregate=True,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(agg["data_classification"], DataClassification.ESTIMATED_VALUE)
        self.assertTrue(agg["is_state_aggregate"])
        self.assertEqual(agg["price_per_quintal"], 2461.0)
        self.assertEqual(len(agg["daily_series"]), 1)

    def test_pagination_date_filters_and_invalid_inputs(self):
        page1 = self.svc.get_market_price(
            crop="Turmeric",
            country="India",
            state="Telangana",
            district="Nizamabad",
            market="Nizamabad APMC",
            variety="Finger",
            grade="Local",
            limit=2,
            offset=0,
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(page1["total_observations"], 3)
        self.assertEqual(page1["returned_observations"], 2)
        self.assertTrue(page1["has_more"])

        filtered = self.svc.get_market_price(
            crop="Turmeric",
            country="India",
            state="Telangana",
            district="Nizamabad",
            market="Nizamabad APMC",
            variety="Finger",
            grade="Local",
            date_from="2026-12-01",
            date_to="2026-12-10",
            allow_state_aggregate=False,
            allow_synthetic_fallback=False,
        )
        self.assertEqual(filtered["total_observations"], 1)
        self.assertEqual(filtered["daily_series"][0]["arrival_date"], "2026-12-05")

        bad_date_resp = self.client.get(
            "/market-price",
            params={"crop": "Turmeric", "date_from": "not-a-date"},
        )
        self.assertEqual(bad_date_resp.status_code, 400)

        reversed_range_resp = self.client.get(
            "/market-price",
            params={"crop": "Turmeric", "date_from": "2026-12-18", "date_to": "2026-11-01"},
        )
        self.assertEqual(reversed_range_resp.status_code, 400)

    def test_recommended_series_discovery_and_chat_replies(self):
        all_rec = self.client.get("/market/recommended-series")
        self.assertEqual(all_rec.status_code, 200)
        body = all_rec.json()
        self.assertGreaterEqual(body["verified_crop_count"], 2)
        cids = [c["canonical_crop_id"] for c in body["verified_crops"]]
        self.assertIn("turmeric", cids)
        self.assertIn("rice", cids)

        rice_rec = self.client.get("/market/recommended-series", params={"crop": "Rice"})
        self.assertEqual(rice_rec.status_code, 200)
        rice_body = rice_rec.json()
        self.assertTrue(rice_body["has_verified_data"])
        self.assertEqual(rice_body["matches"][0]["market"], "Huzurnagar APMC")

        none_rec = self.client.get("/market/recommended-series", params={"crop": "Rhodes Grass"})
        self.assertEqual(none_rec.status_code, 200)
        self.assertFalse(none_rec.json()["has_verified_data"])
        self.assertEqual(none_rec.json()["matches"], [])

        from services.groq_service import GroqService, _clean_llm_output
        svc = GroqService()
        self.assertEqual(_clean_llm_output("<think>internal</think>Final crop answer."), "Final crop answer.")
        hi_reply = svc._local_chat_reply("hi", {"crop": "Turmeric", "location": "Nizamabad"})
        best_crop_reply = svc._local_chat_reply("which is best crop to produce", {"crop": "Turmeric", "location": "Nizamabad"})
        self.assertNotEqual(hi_reply, best_crop_reply)
        self.assertIn("Hello", hi_reply)
        self.assertIn("Choosing the Best Crop", best_crop_reply)


if __name__ == "__main__":
    unittest.main()
