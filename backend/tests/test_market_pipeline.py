import asyncio
from datetime import date, timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

import main as app_main
from schemas.prediction import DataClassification
from services.crop_registry import CropRegistry
from services.mandi_registry import CanonicalMandi, MandiRegistry
from services.market_ingest_service import MarketIngestService
from services.market_price_service import MarketPriceService
from services.market_repository import MarketRepository
from services.market_validator import parse_market_date, validate_batch, validate_record


REF_TODAY = date(2026, 12, 10)


class CropAndMandiRegistryTests(unittest.TestCase):
    def test_crop_registry_12_categories_aliases_normalization_and_distinction(self):
        reg = CropRegistry()
        summary = reg.get_summary()
        self.assertEqual(summary["source_duplicates_detected"], [])
        self.assertEqual(len(summary["categories"]), 12)

        # Duplicate aliases / crop_ids must never appear across categories
        all_crops = reg.get_all_crops()
        crop_ids = [c.crop_id for c in all_crops]
        self.assertEqual(len(crop_ids), len(set(crop_ids)))

        # Aliases: Maize/Corn, Mustard/Mustard Seed, and Indian pulses
        self.assertEqual(reg.resolve_crop("Corn").crop_id, reg.resolve_crop("Maize").crop_id)
        self.assertEqual(reg.resolve_crop("Mustard Seed").crop_id, reg.resolve_crop("Mustard").crop_id)
        for pulse_alias in ["Chana", "Tur", "Masoor", "Moong", "Urad", "Kulthi", "Rajma", "Kabuli Chana"]:
            resolved = reg.resolve_crop(pulse_alias)
            self.assertIsNotNone(resolved, f"Expected pulse alias {pulse_alias} to resolve")
            self.assertEqual(resolved.category, "pulses_and_dals")
            self.assertEqual(resolved.price_unit, "INR/quintal")

        # Confirmed AGMARKNET aliases from live Phase 3B.4 data
        self.assertEqual(reg.resolve_agmarknet_commodity("Paddy(Common)")["crop"].crop_id, "rice")
        self.assertEqual(reg.resolve_agmarknet_commodity("Green Gram(Moong)(Whole)")["crop"].crop_id, "green_gram_moong")
        self.assertEqual(reg.resolve_agmarknet_commodity("Red gram/Arhar/Tur(whole)")["crop"].crop_id, "pigeonpea_tur")
        self.assertEqual(reg.resolve_agmarknet_commodity("Cucumbar(Kheera)")["crop"].crop_id, "cucumber")
        self.assertEqual(reg.resolve_agmarknet_commodity("Bengal Gram(Gram)(Whole)")["crop"].crop_id, "chickpea_chana")
        self.assertEqual(reg.resolve_agmarknet_commodity("Kabuli Chana(Chickpeas-White)")["crop"].crop_id, "kabuli_chana")
        self.assertEqual(reg.resolve_agmarknet_commodity("Coriander(Leaves)")["crop"].crop_id, "coriander_leaves")
        self.assertEqual(reg.resolve_agmarknet_commodity("Linseed")["crop"].crop_id, "linseed")
        self.assertEqual(reg.resolve_agmarknet_commodity("Copra")["crop"].crop_id, "copra")
        self.assertEqual(reg.resolve_agmarknet_commodity("Amaranthus")["crop"].crop_id, "amaranthus_greens")
        self.assertEqual(
            reg.resolve_agmarknet_commodity("Elephant Yam(Suran)/Amorphophallus")["crop"].crop_id,
            "elephant_foot_yam",
        )

        # Whitespace and punctuation spacing normalization
        self.assertEqual(reg.resolve_agmarknet_commodity("  Green Gram (Moong) (Whole)  ")["crop"].crop_id, "green_gram_moong")
        self.assertEqual(reg.resolve_agmarknet_commodity("Red gram / Arhar / Tur (whole)")["crop"].crop_id, "pigeonpea_tur")
        self.assertEqual(reg.resolve_agmarknet_commodity("  Paddy (Common) ")["crop"].crop_id, "rice")

        # Similar-but-different crops must NOT merge silently
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Coriander(Leaves)")["crop"].crop_id,
            reg.resolve_crop("Coriander").crop_id,
        )
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Kabuli Chana(Chickpeas-White)")["crop"].crop_id,
            reg.resolve_agmarknet_commodity("Bengal Gram(Gram)(Whole)")["crop"].crop_id,
        )
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Amaranthus")["crop"].crop_id,
            reg.resolve_crop("Rajgira").crop_id,
        )
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Copra")["crop"].crop_id,
            reg.resolve_crop("Coconut").crop_id,
        )
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Elephant Yam(Suran)/Amorphophallus")["crop"].crop_id,
            reg.resolve_crop("Yam").crop_id,
        )

        # Uncertain/ambiguous & non-crop commodities stay needs_review / unmapped
        basil_res = reg.resolve_agmarknet_commodity("basil")
        self.assertEqual(basil_res["status"], "needs_review")
        self.assertIsNone(basil_res["crop"])
        self.assertTrue(basil_res["needs_review"])

        fish_res = reg.resolve_agmarknet_commodity("Fish")
        self.assertEqual(fish_res["status"], "unmapped")
        self.assertTrue(fish_res["needs_review"])

    def test_mandi_registry_matching_mismatch_ambiguity_and_repeat_init(self):
        reg = MandiRegistry()
        reg_repeat = MandiRegistry()
        self.assertEqual(reg.get_summary(), reg_repeat.get_summary())

        hit = reg.resolve_mandi(state="Telangana", district="Hyderabad", market="Bowenpally Market")
        self.assertEqual(hit.status, "matched")
        self.assertEqual(hit.mandi.district, "Hyderabad")
        self.assertEqual(hit.mandi.coordinate_granularity, "district_centroid")

        # Punctuation normalization inside exact district
        punct_hit = reg.resolve_mandi(state="Maharashtra", district="Mumbai", market="Vashi (APMC)")
        self.assertEqual(punct_hit.status, "matched")
        self.assertEqual(punct_hit.mandi.market_name, "Vashi APMC")

        # Stripped suffix inside exact district matches uniquely
        stripped_hit = reg.resolve_mandi(state="Maharashtra", district="Nashik", market="Lasalgaon Onion")
        self.assertEqual(stripped_hit.status, "matched")
        self.assertEqual(stripped_hit.mandi.market_name, "Lasalgaon Onion Market")

        # State / district mismatches must NEVER falsely match
        wrong_state = reg.resolve_mandi(state="Karnataka", district="Hyderabad", market="Bowenpally Market")
        self.assertEqual(wrong_state.status, "unmapped")
        wrong_district = reg.resolve_mandi(state="Telangana", district="Warangal", market="Bowenpally Market")
        self.assertEqual(wrong_district.status, "unmapped")

        # Distinct regional tehsil market inside registered district stays unmapped (never merged into city hub)
        kamthi = reg.resolve_mandi(state="Maharashtra", district="Nagpur", market="APMC Kamthi")
        self.assertEqual(kamthi.status, "unmapped")
        self.assertEqual(reg.get_unmapped_markets()[-1]["reason"], "market_not_in_district_registry")

        # Unmapped district logs district_not_in_registry cleanly
        rona = reg.resolve_mandi(state="Karnataka", district="Gadag", market="Rona APMC")
        self.assertEqual(rona.status, "unmapped")
        self.assertEqual(reg.get_unmapped_markets()[-1]["reason"], "district_not_in_registry")

        # Ambiguous markets sharing stripped name inside same district must NOT pick silently
        reg._markets["in_mh_pune_beta_market"] = CanonicalMandi(
            market_id="in_mh_pune_beta_market",
            country="India",
            state="Maharashtra",
            district="Pune",
            market_name="Baramati Grain Market",
            aliases=("Baramati Grain Market", "baramati"),
            lat=18.5,
            lng=73.8,
            coordinate_granularity="district_centroid",
        )
        ambig = reg.resolve_mandi(state="Maharashtra", district="Pune", market="Baramati")
        self.assertEqual(ambig.status, "ambiguous")
        self.assertEqual(len(ambig.candidate_ids), 2)

    def test_existing_database_observations_preserved_and_readable_via_new_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = MarketRepository(db_path=Path(tmp) / "preserve.db")
            # Insert an unmapped raw observation just as stored before Phase 3C.1 alias expansion
            legacy_row = {
                "state": "Maharashtra",
                "district": "Nagpur",
                "market": "APMC Katol",
                "commodity": "Red gram/Arhar/Tur(whole)",
                "variety": "Other",
                "grade": "FAQ",
                "arrival_date": "11/12/2026",
                "min_price": 8600,
                "max_price": 9000,
                "modal_price": 8850,
            }
            batch = validate_batch(
                [legacy_row],
                source_dataset_id="9ef84268-d588-465a-a308-a864a43d0070",
                source_name="data.gov.in AGMARKNET",
                verification_status="verified_official",
                reference_date=date(2026, 12, 11),
            )
            repo.upsert_observations(batch.accepted, quarantined=batch.quarantined)

            svc = MarketPriceService(repository=repo, crops=CropRegistry(), mandis=MandiRegistry())
            res = svc.get_market_price(
                crop="Pigeonpea (Tur)",
                country="India",
                state="Maharashtra",
                district="Nagpur",
                market="APMC Katol",
                reference_date=date(2026, 12, 12),
            )
            self.assertEqual(res["data_classification"], DataClassification.HISTORICAL_OBSERVATION)
            self.assertEqual(res["price_per_quintal"], 8850.0)
            self.assertTrue(res["is_verified_real_data"])


class ValidationAndSqliteRepositoryTests(unittest.TestCase):
    def test_date_parsing_numeric_ordering_and_future_rejection(self):
        self.assertEqual(parse_market_date("10/12/2026", reference_date=REF_TODAY), date(2026, 12, 10))
        self.assertEqual(parse_market_date("2026-12-09", reference_date=REF_TODAY), date(2026, 12, 9))

        with self.assertRaises(ValueError):
            parse_market_date("31/02/2026", reference_date=REF_TODAY)

        tomorrow = (REF_TODAY + timedelta(days=1)).strftime("%d/%m/%Y")
        with self.assertRaises(ValueError):
            parse_market_date(tomorrow, reference_date=REF_TODAY)

        # Invalid numeric values & ordering rejected
        base = {
            "state": "Maharashtra",
            "district": "Nashik",
            "market": "Lasalgaon Onion Market",
            "commodity": "Onion",
            "arrival_date": "09/12/2026",
            "min_price": "1500",
            "max_price": "2100",
            "modal_price": "1800",
        }
        bad_order = {**base, "min_price": "2200", "modal_price": "1800", "max_price": "2100"}
        outcome, _, _, reason, _ = validate_record(
            bad_order, source_dataset_id="ds1", source_name="test", reference_date=REF_TODAY
        )
        self.assertEqual(outcome, "rejected")
        self.assertIn("ordering", reason)

        bad_nan = {**base, "modal_price": "NaN"}
        outcome_nan, _, _, _, _ = validate_record(
            bad_nan, source_dataset_id="ds1", source_name="test", reference_date=REF_TODAY
        )
        self.assertEqual(outcome_nan, "rejected")

        # Extreme price outlier quarantined cleanly rather than accepted or silently dropped
        outlier = {**base, "max_price": "950000"}
        outcome_q, _, q_rec, _, _ = validate_record(
            outlier, source_dataset_id="ds1", source_name="test", reference_date=REF_TODAY
        )
        self.assertEqual(outcome_q, "quarantined")
        self.assertIsNotNone(q_rec)

    def test_batch_duplicate_and_sqlite_upsert_provenance_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = MarketRepository(db_path=Path(tmp) / "test.db")
            row = {
                "state": "  Telangana  ",
                "district": "Hyderabad",
                "market": "Bowenpally Market",
                "commodity": "Rice",
                "variety": "Sona Masuri",
                "grade": "FAQ",
                "arrival_date": "08/12/2026",
                "min_price": "3100",
                "max_price": "3500",
                "modal_price": "3300",
            }
            batch = validate_batch(
                [row, dict(row)],
                source_dataset_id="9ef84268",
                source_name="data.gov.in AGMARKNET",
                verification_status="verified_official",
                reference_date=REF_TODAY,
            )
            self.assertEqual(batch.accepted_count, 1)
            self.assertEqual(batch.duplicate_in_batch_count, 1)

            c1 = repo.upsert_observations(batch.accepted, quarantined=batch.quarantined)
            self.assertEqual(c1["inserted"], 1)

            # Re-upserting identical row registers DB duplicate
            c2 = repo.upsert_observations(batch.accepted)
            self.assertEqual(c2["duplicates"], 1)

            # Unverified lower-trust row with different prices must NOT overwrite verified_official row
            unverified_batch = validate_batch(
                [{**row, "modal_price": "9999", "max_price": "10500"}],
                source_dataset_id="user_csv",
                source_name="Unverified Upload",
                verification_status="unverified",
                reference_date=REF_TODAY,
            )
            c3 = repo.upsert_observations(unverified_batch.accepted)
            self.assertEqual(c3["updated"], 0)
            self.assertEqual(c3["duplicates"], 1)

            stored = repo.get_exact_market_observations(
                state="Telangana",
                district="Hyderabad",
                market="Bowenpally Market",
                canonical_crop_id="rice",
            )
            self.assertEqual(len(stored), 1)
            self.assertEqual(stored[0]["modal_price"], 3300.0)
            self.assertEqual(stored[0]["verification_status"], "verified_official")
            self.assertTrue(json.loads(stored[0]["raw_payload_json"])["state"].startswith("  Telangana"))


class IngestionClientAndReadPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "market.db")
        self.price_svc = MarketPriceService(repository=self.repo)
        self.orig_price_svc = app_main.market_price_service
        app_main.market_price_service = self.price_svc
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price_svc
        self.tmp.cleanup()

    def test_missing_api_key_fails_safely_and_does_not_leak_secrets(self):
        ingest = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": ""}, clear=False):
            res = asyncio.run(ingest.sync_data_gov_resource(max_records=10, reference_date=REF_TODAY))
        self.assertEqual(res["status"], "unavailable")
        self.assertIn("not configured", res["message"])

    async def _no_sleep(self, _seconds: float) -> None:
        return None

    def test_ingest_handles_auth_failure_rate_limit_and_malformed_json_without_secret_exposure(self):
        secret = "SUPER_SECRET_GOV_API_KEY_12345"

        # 1. Auth 403 -> immediate stop (1 call, no retry) and zero key leakage
        calls = {"n": 0}

        def auth_handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(403, json={"error": "Key not authorised"})

        async def run_auth():
            async with httpx.AsyncClient(transport=httpx.MockTransport(auth_handler)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                return await svc.sync_data_gov_resource(max_records=50, client=hc, reference_date=REF_TODAY)

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            auth_res = asyncio.run(run_auth())
        self.assertEqual(calls["n"], 1)
        self.assertEqual(auth_res["status"], "auth_failed")
        self.assertNotIn(secret, json.dumps(auth_res))

        # 2. Rate-limit 429 on page 2 -> saves page 1 and aborts immediately without retry loop
        page_calls = {"n": 0}

        def rate_handler(request: httpx.Request) -> httpx.Response:
            page_calls["n"] += 1
            if page_calls["n"] == 1:
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "state": "Punjab",
                                "district": "Ludhiana",
                                "market": "Khanna Grain Market",
                                "commodity": "Wheat",
                                "variety": "PBW",
                                "grade": "FAQ",
                                "arrival_date": "09/12/2026",
                                "min_price": "2400",
                                "max_price": "2550",
                                "modal_price": "2480",
                            },
                            {
                                "state": "Punjab",
                                "district": "Ludhiana",
                                "market": "Khanna Grain Market",
                                "commodity": "Wheat",
                                "variety": "Bad",
                                "grade": "FAQ",
                                "arrival_date": "09/12/2026",
                                "min_price": "2900",
                                "max_price": "2500",
                                "modal_price": "2600",
                            },
                        ]
                    },
                )
            return httpx.Response(429, json={"error": "Rate limit exceeded"})

        async def run_rate():
            async with httpx.AsyncClient(transport=httpx.MockTransport(rate_handler)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                # Force 2nd request by asking for > len(records) while page_limit == 2
                with patch("services.market_ingest_service.MAX_PAGE_LIMIT", 2):
                    return await svc.sync_data_gov_resource(max_records=10, client=hc, reference_date=REF_TODAY)

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            rl_res = asyncio.run(run_rate())
        self.assertEqual(page_calls["n"], 2)
        self.assertEqual(rl_res["status"], "rate_limited")
        self.assertEqual(rl_res["accepted"], 1)
        self.assertEqual(rl_res["rejected"], 1)
        self.assertNotIn(secret, json.dumps(rl_res))

        # 3. Malformed non-JSON response
        def bad_json_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"<html>not-json</html>")

        async def run_bad_json():
            async with httpx.AsyncClient(transport=httpx.MockTransport(bad_json_handler)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                return await svc.sync_data_gov_resource(max_records=10, client=hc, reference_date=REF_TODAY)

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            mal_res = asyncio.run(run_bad_json())
        self.assertEqual(mal_res["status"], "malformed_response")

    def test_market_price_resolution_hierarchy_live_historical_estimated_and_empty_fallback(self):
        # 1. Empty DB -> falls back cleanly to SYNTHETIC_DEMO_DATA
        empty_resp = self.client.get(
            "/market-price",
            params={"crop": "Wheat", "country": "India", "state": "Punjab", "district": "Ludhiana", "market": "Khanna Grain Market"},
        ).json()
        self.assertEqual(empty_resp["data_classification"], DataClassification.SYNTHETIC_DEMO_DATA.value)
        self.assertTrue(empty_resp["is_synthetic"])
        self.assertFalse(empty_resp["is_verified_real_data"])
        self.assertIsNone(empty_resp["as_of_date"])

        # Seed curated observations: one older historical record for Ludhiana, none for Amritsar
        old_row = validate_batch(
            [
                {
                    "state": "Punjab",
                    "district": "Ludhiana",
                    "market": "Khanna Grain Market",
                    "commodity": "Wheat",
                    "variety": "FAQ",
                    "grade": "FAQ",
                    "arrival_date": "2026-11-20",
                    "min_price": "2410",
                    "max_price": "2560",
                    "modal_price": "2490",
                }
            ],
            source_dataset_id="9ef84268",
            source_name="data.gov.in AGMARKNET",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(old_row.accepted)

        # 2. Exact mandi with older date -> MUST be HISTORICAL_OBSERVATION, NEVER labeled LIVE_MARKET_PRICE
        hist_payload = self.price_svc.get_market_price(
            crop="Wheat",
            country="India",
            state="Punjab",
            district="Ludhiana",
            market="Khanna Grain Market",
            reference_date=REF_TODAY,
        )
        self.assertEqual(hist_payload["data_classification"], DataClassification.HISTORICAL_OBSERVATION)
        self.assertFalse(hist_payload["is_synthetic"])
        self.assertTrue(hist_payload["is_verified_real_data"])
        self.assertEqual(hist_payload["as_of_date"], "2026-11-20")
        self.assertEqual(hist_payload["price_per_quintal"], 2490.0)

        # 3. Different mandi in same state -> ESTIMATED_VALUE aggregate
        est_payload = self.price_svc.get_market_price(
            crop="Wheat",
            country="India",
            state="Punjab",
            district="Amritsar",
            market="Bhagtanwala Mandi",
            reference_date=REF_TODAY,
        )
        self.assertEqual(est_payload["data_classification"], DataClassification.ESTIMATED_VALUE)
        self.assertFalse(est_payload["is_synthetic"])
        self.assertEqual(est_payload["as_of_date"], "2026-11-20")

        # 4. Exact mandi matching today's reporting date -> LIVE_MARKET_PRICE
        today_row = validate_batch(
            [
                {
                    "state": "Punjab",
                    "district": "Ludhiana",
                    "market": "Khanna Grain Market",
                    "commodity": "Wheat",
                    "variety": "FAQ",
                    "grade": "FAQ",
                    "arrival_date": "10/12/2026",
                    "min_price": "2450",
                    "max_price": "2600",
                    "modal_price": "2525",
                }
            ],
            source_dataset_id="9ef84268",
            source_name="data.gov.in AGMARKNET",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(today_row.accepted)
        live_payload = self.price_svc.get_market_price(
            crop="Wheat",
            country="India",
            state="Punjab",
            district="Ludhiana",
            market="Khanna Grain Market",
            reference_date=REF_TODAY,
        )
        self.assertEqual(live_payload["data_classification"], DataClassification.LIVE_MARKET_PRICE)
        self.assertFalse(live_payload["is_synthetic"])
        self.assertEqual(live_payload["as_of_date"], "2026-12-10")
        self.assertEqual(live_payload["price_per_quintal"], 2525.0)


if __name__ == "__main__":
    unittest.main()

