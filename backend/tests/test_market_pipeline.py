import asyncio
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

import main as app_main
from schemas.prediction import DataClassification
from services.crop_discovery_service import CropDiscoveryService
from services.crop_registry import CropRegistry
from services.geo_and_crop_store import GeoAndCropStore
from services.geo_import_service import GeoImportService
from services.global_geo_registry import GlobalGeographyRegistry
from services.mandi_registry import CanonicalMandi, MandiRegistry
from services.market_expansion_planner import (
    BudgetCoordinator,
    HARD_MAX_INSERTS_PER_CROP,
    HARD_MAX_NEW_INSERTS,
    HARD_MAX_PARTITIONS_PER_PLAN,
    HARD_MAX_WHEAT_INSERTS,
    MarketExpansionPlanner,
)
from services.universal_crop_coverage import (
    UniversalCropCoverageService,
    UniversalCropStatus,
)
from services.market_ingest_service import (
    DATA_GOV_RESOURCE_DAILY,
    DATA_GOV_RESOURCE_HISTORICAL,
    HARD_MAX_HISTORICAL_RECORDS_PER_RUN,
    MarketIngestService,
    build_partition_key,
)
from services.market_price_service import MarketPriceService
from services.market_repository import MarketRepository, _normalize_date_completeness_entries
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

        # Uncertain/ambiguous, non-crop, and unmapped commodities stay separated cleanly
        basil_res = reg.resolve_agmarknet_commodity("basil")
        self.assertEqual(basil_res["status"], "needs_review")
        self.assertIsNone(basil_res["crop"])
        self.assertTrue(basil_res["needs_review"])

        fish_res = reg.resolve_agmarknet_commodity("Fish")
        self.assertEqual(fish_res["status"], "non_crop")
        self.assertIsNone(fish_res["crop"])
        self.assertFalse(fish_res["needs_review"])

        unk_res = reg.resolve_agmarknet_commodity("UnmappedExoticPod")
        self.assertEqual(unk_res["status"], "unmapped")
        self.assertTrue(unk_res["needs_review"])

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


class HistoricalIngestionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "hist.db")
        self.price_svc = MarketPriceService(repository=self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    async def _no_sleep(self, _seconds: float) -> None:
        return None

    def test_historical_schema_parsing_date_filtering_idempotency_and_rejected_persistence(self):
        secret = "HIST_SECRET_DO_NOT_LEAK"
        seen_params: list[dict] = []

        def hist_handler(request: httpx.Request) -> httpx.Response:
            params = dict(request.url.params)
            seen_params.append(params)
            arr_filter = params.get("filters[Arrival_Date]")
            if arr_filter == "10/12/2026":
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "Arrival_Date": "10/12/2026",
                                "Commodity": "Wheat",
                                "Commodity_Code": 1,
                                "District": "Ludhiana",
                                "Grade": "FAQ",
                                "Market": "Khanna Grain Market",
                                "Max_Price": 2650,
                                "Min_Price": 2400,
                                "Modal_Price": 2510,
                                "State": "Punjab",
                                "Variety": "PBW",
                            },
                            {
                                # Missing Commodity + bad price should be persisted into rejected_records, never silently dropped
                                "Arrival_Date": "10/12/2026",
                                "Commodity": "",
                                "District": "Ludhiana",
                                "Grade": "FAQ",
                                "Market": "Khanna Grain Market",
                                "Max_Price": "2650",
                                "Min_Price": "2400",
                                "Modal_Price": "2510",
                                "State": "Punjab",
                                "Variety": "PBW",
                            },
                        ]
                    },
                )
            if arr_filter == "09/12/2026":
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "Arrival_Date": "09/12/2026",
                                "Commodity": "Paddy(Common)",
                                "Commodity_Code": "3",
                                "District": "Hyderabad",
                                "Grade": "FAQ",
                                "Market": "Bowenpally Market",
                                "Max_Price": "3400",
                                "Min_Price": "3100",
                                "Modal_Price": "3250",
                                "State": "Telangana",
                                "Variety": "Common",
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={"records": []})

        async def run_sync():
            async with httpx.AsyncClient(transport=httpx.MockTransport(hist_handler)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                r1 = await svc.sync_historical_resource(
                    date_from="2026-12-09",
                    date_to="2026-12-10",
                    max_records=100,
                    per_date_limit=50,
                    max_pages=5,
                    client=hc,
                    reference_date=REF_TODAY,
                )
                r2 = await svc.sync_historical_resource(
                    date_from="2026-12-09",
                    date_to="2026-12-10",
                    max_records=100,
                    per_date_limit=50,
                    max_pages=5,
                    client=hc,
                    reference_date=REF_TODAY,
                )
                return r1, r2

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            res1, res2 = asyncio.run(run_sync())

        self.assertEqual(res1["status"], "success")
        self.assertEqual(res1["resource_id"], DATA_GOV_RESOURCE_HISTORICAL)
        self.assertEqual(res1["fetched"], 3)
        self.assertEqual(res1["accepted"], 2)
        self.assertEqual(res1["inserted"], 2)
        self.assertEqual(res1["rejected"], 1)
        self.assertEqual(res1["earliest_arrival_date"], "2026-12-09")
        self.assertEqual(res1["latest_arrival_date"], "2026-12-10")
        self.assertNotIn(secret, json.dumps(res1))

        # Exact date filter params sent cleanly
        sent_dates = [p.get("filters[Arrival_Date]") for p in seen_params]
        self.assertIn("10/12/2026", sent_dates)
        self.assertIn("09/12/2026", sent_dates)

        # Idempotent 2nd run must create ZERO duplicates/inserts/updates
        self.assertEqual(res2["inserted"], 0)
        self.assertEqual(res2["updated"], 0)
        self.assertEqual(res2["duplicates"], 2)

        # Malformed/rejected record persisted in rejected_records & audit columns populated in ingestion_runs
        stats = self.repo.get_stats()
        self.assertEqual(stats["total_observations"], 2)
        self.assertEqual(stats["rejected_records"], 2)  # 1 from run1 + 1 from run2
        self.assertEqual(stats["earliest_arrival_date"], "2026-12-09")
        self.assertEqual(stats["latest_arrival_date"], "2026-12-10")
        self.assertEqual(stats["source_dataset_counts"][DATA_GOV_RESOURCE_HISTORICAL], 2)
        self.assertEqual(stats["last_ingestion_run"]["inserted_count"], 0)
        self.assertEqual(stats["last_ingestion_run"]["date_from"], "2026-12-09")
        self.assertEqual(stats["last_ingestion_run"]["date_to"], "2026-12-10")

        # Historical resource observations must NEVER be labeled LIVE_MARKET_PRICE even on reference_date
        hist_res = self.price_svc.get_market_price(
            crop="Wheat",
            country="India",
            state="Punjab",
            district="Ludhiana",
            market="Khanna Grain Market",
            reference_date=REF_TODAY,
        )
        self.assertEqual(hist_res["data_classification"], DataClassification.HISTORICAL_OBSERVATION)
        self.assertFalse(hist_res["is_synthetic"])
        self.assertTrue(hist_res["is_verified_real_data"])
        self.assertIn("Historical", hist_res["source_name"])

    def test_historical_sorted_sweep_early_cutoff_pagination_cap_and_overlap_dedup(self):
        secret = "HIST_SECRET_KEY"
        request_count = {"n": 0}

        def sorted_handler(request: httpx.Request) -> httpx.Response:
            request_count["n"] += 1
            offset = int(request.url.params.get("offset", "0"))
            if offset == 0:
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                # Newer than date_to (should be skipped as out_of_range)
                                "Arrival_Date": "10/12/2026",
                                "Commodity": "Wheat",
                                "District": "Ludhiana",
                                "Grade": "FAQ",
                                "Market": "Khanna Grain Market",
                                "Max_Price": "2600",
                                "Min_Price": "2400",
                                "Modal_Price": "2500",
                                "State": "Punjab",
                                "Variety": "PBW",
                            },
                            {
                                # Inside [2024-01-01 .. 2025-12-31]
                                "Arrival_Date": "15/06/2025",
                                "Commodity": "Wheat",
                                "District": "Ludhiana",
                                "Grade": "FAQ",
                                "Market": "Khanna Grain Market",
                                "Max_Price": "2450",
                                "Min_Price": "2250",
                                "Modal_Price": "2350",
                                "State": "Punjab",
                                "Variety": "PBW",
                            },
                        ]
                    },
                )
            # Page 2 all dates < date_from -> should stop pagination cleanly without page 3
            return httpx.Response(
                200,
                json={
                    "records": [
                        {
                            "Arrival_Date": "01/05/2020",
                            "Commodity": "Wheat",
                            "District": "Ludhiana",
                            "Grade": "FAQ",
                            "Market": "Khanna Grain Market",
                            "Max_Price": "2000",
                            "Min_Price": "1800",
                            "Modal_Price": "1900",
                            "State": "Punjab",
                            "Variety": "PBW",
                        }
                    ]
                },
            )

        async def run_sweep():
            async with httpx.AsyncClient(transport=httpx.MockTransport(sorted_handler)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                # Exceed HARD_MAX_HISTORICAL_RECORDS_PER_RUN intentionally; ensure bounded cap holds
                with patch("services.market_ingest_service.MAX_PAGE_LIMIT", 2):
                    r = await svc.sync_historical_resource(
                        date_from="2024-01-01",
                        date_to="2025-12-31",
                        max_records=9999,
                        max_pages=5,
                        commodity="Wheat",
                        sort_order="desc",
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                # Cross-source overlap check: ingest daily record with identical key from 9ef84268-...
                daily_res = await svc.sync_data_gov_resource(
                    resource_id=DATA_GOV_RESOURCE_DAILY,
                    max_records=10,
                    client=httpx.AsyncClient(
                        transport=httpx.MockTransport(
                            lambda _req: httpx.Response(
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
                                            "arrival_date": "15/06/2025",
                                            "min_price": "2250",
                                            "max_price": "2450",
                                            "modal_price": "2350",
                                        }
                                    ]
                                },
                            )
                        )
                    ),
                    reference_date=REF_TODAY,
                )
                return r, daily_res

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            sweep_res, overlap_daily_res = asyncio.run(run_sweep())

        self.assertEqual(request_count["n"], 2)  # stopped early after page 2 fell before date_from
        self.assertLessEqual(sweep_res["fetched"], HARD_MAX_HISTORICAL_RECORDS_PER_RUN)
        self.assertEqual(sweep_res["accepted"], 1)
        self.assertEqual(sweep_res["out_of_range_skipped"], 2)
        self.assertEqual(sweep_res["inserted"], 1)

        # Daily resource seeing same exact composite key + price detects duplicate cleanly without overwrite
        self.assertEqual(overlap_daily_res["status"], "success")
        self.assertEqual(overlap_daily_res["inserted"], 0)
        self.assertEqual(overlap_daily_res["duplicates"], 1)

    def test_historical_retry_limits_invalid_date_range_and_legacy_db_migration(self):
        # 1. Invalid date range fails fast as bad_request with 0 HTTP calls
        svc = MarketIngestService(repository=self.repo, max_retries=2, sleep_fn=self._no_sleep)
        bad_range = asyncio.run(
            svc.sync_historical_resource(date_from="2026-12-10", date_to="2026-12-01", reference_date=REF_TODAY)
        )
        self.assertEqual(bad_range["status"], "bad_request")
        self.assertEqual(bad_range["pages_fetched"], 0)

        # 2. Upstream 503 retries up to max_retries then stops cleanly without infinite loop
        attempts = {"n": 0}

        def fail_503(_req: httpx.Request) -> httpx.Response:
            attempts["n"] += 1
            return httpx.Response(503, json={"error": "Service unavailable"})

        async def run_503():
            async with httpx.AsyncClient(transport=httpx.MockTransport(fail_503)) as hc:
                return await svc.sync_historical_resource(
                    target_dates=["2026-12-09"],
                    max_records=10,
                    client=hc,
                    reference_date=REF_TODAY,
                )

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            res_503 = asyncio.run(run_503())
        self.assertEqual(attempts["n"], 3)  # 1 initial + 2 retries max
        self.assertEqual(res_503["status"], "upstream_error")

        # 3. Verify pre-existing DB missing new ingestion_runs columns migrates safely in init_schema()
        legacy_path = Path(self.tmp.name) / "legacy.db"
        conn = sqlite3.connect(str(legacy_path))
        conn.execute(
            """
            CREATE TABLE ingestion_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_dataset_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL,
                fetched_count INTEGER NOT NULL DEFAULT 0,
                accepted_count INTEGER NOT NULL DEFAULT 0,
                rejected_count INTEGER NOT NULL DEFAULT 0,
                duplicate_count INTEGER NOT NULL DEFAULT 0,
                quarantined_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT
            );
            """
        )
        conn.commit()
        conn.close()

        migrated_repo = MarketRepository(db_path=legacy_path)
        self.assertIsNotNone(migrated_repo)
        check_conn = sqlite3.connect(str(legacy_path))
        try:
            cols = {
                r[1]
                for r in check_conn.execute("PRAGMA table_info(ingestion_runs)").fetchall()
            }
        finally:
            check_conn.close()
        self.assertTrue(
            {"inserted_count", "updated_count", "date_from", "date_to", "window_complete", "date_completeness_json", "ordering_mode"}.issubset(cols)
        )


class Phase3C3ReliabilityAndCoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "cov.db")
        self.orig_price_svc = app_main.market_price_service
        app_main.market_price_service = MarketPriceService(repository=self.repo)
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price_svc
        self.tmp.cleanup()

    async def _no_sleep(self, _seconds: float) -> None:
        return None

    def test_phase3c3_crop_non_crop_and_mandi_token_mapping_precision(self):
        reg = CropRegistry()
        self.assertGreaterEqual(len(reg.get_all_crops()), 193)
        self.assertIsNotNone(reg.get_crop("lemon"))
        self.assertIsNotNone(reg.get_crop("lime"))

        # Confirmed food/medicinal alias resolutions discovered in pilot
        expected_crop_ids = {
            "Tapioca": "cassava",
            "Thondekai": "ivy_gourd_tindora",
            "Ridgeguard(Tori)": "ridge_gourd",
            "Raddish": "radish",
            "Chikoos(Sapota)": "sapota_chikoo",
            "Green Peas": "peas",
            "Lak(Teora)": "lathyrus_khesari",
            "Methi Seeds": "fenugreek",
            "Kodo Millet(Varagu)": "kodo_millet",
            "Isabgul(Psyllium)": "isabgol",
            "French Beans(Frasbean)": "green_beans",
        }
        for raw, cid in expected_crop_ids.items():
            res = reg.resolve_agmarknet_commodity(raw)
            self.assertEqual(res["status"], "verified", msg=raw)
            self.assertEqual(res["crop"].crop_id, cid, msg=raw)

        # Distinct similar crops remain strictly separated
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Green Peas")["crop"].crop_id,
            reg.resolve_crop("Field Pea (Matar Dry)").crop_id,
        )
        self.assertNotEqual(
            reg.resolve_agmarknet_commodity("Methi Seeds")["crop"].crop_id,
            reg.resolve_crop("Fenugreek Leaves (Methi)").crop_id,
        )

        # Uncertain / ambiguous remain needs_review
        self.assertEqual(reg.resolve_agmarknet_commodity("buttery")["status"], "needs_review")
        self.assertEqual(reg.resolve_agmarknet_commodity("Chili Red")["status"], "needs_review")

        # Genuinely non-crop items classified non_crop and NOT resolved as crops
        for nc in ("Firewood", "Cow", "She Buffalo", "Ox", "Goat", "Fish"):
            nc_res = reg.resolve_agmarknet_commodity(nc)
            self.assertEqual(nc_res["status"], "non_crop", msg=nc)
            self.assertIsNone(nc_res["crop"])
            self.assertIsNone(reg.resolve_crop(nc))

        # Mandi state alias & token-order match inside exact district without merging distinct markets
        mreg = MandiRegistry()
        rythu = mreg.resolve_mandi(state="Telangana", district="Hyderabad", market="RYTHU BAZAR MEHDIPATNAM")
        self.assertEqual(rythu.status, "matched")
        self.assertEqual(rythu.match_type, "token_order")
        self.assertEqual(rythu.mandi.market_id, "india_telangana_hyderabad_mehdipatnam-rythu-bazar")

        # Distinct sub-district market must stay unmapped rather than silently merged
        dist_hingna = mreg.resolve_mandi(state="Maharashtra", district="Nagpur", market="APMC Hingna")
        self.assertEqual(dist_hingna.status, "unmapped")

    def test_deterministic_sort_params_and_partial_vs_complete_date_windows(self):
        seen_requests: list[dict] = []

        def mock_api(request: httpx.Request) -> httpx.Response:
            p = dict(request.url.params)
            seen_requests.append(p)
            dt = p.get("filters[Arrival_Date]")
            if dt == "09/12/2026":
                # Simulate full day where total=1 matches fetched=1 -> COMPLETE
                return httpx.Response(
                    200,
                    json={
                        "total": 1,
                        "records": [
                            {
                                "Arrival_Date": "09/12/2026",
                                "Commodity": "Tapioca",
                                "District": "Hyderabad",
                                "Grade": "FAQ",
                                "Market": "RYTHU BAZAR MEHDIPATNAM",
                                "Max_Price": 2800,
                                "Min_Price": 2400,
                                "Modal_Price": 2600,
                                "State": "Telangana",
                                "Variety": "Local",
                            }
                        ],
                    },
                )
            # Simulate partial slice where api total=500 > per_date_limit=1 -> PARTIAL
            return httpx.Response(
                200,
                json={
                    "total": 500,
                    "records": [
                        {
                            "Arrival_Date": "08/12/2026",
                            "Commodity": "Maize",
                            "District": "Dhar",
                            "Grade": "FAQ",
                            "Market": "Manawar APMC",
                            "Max_Price": 2700,
                            "Min_Price": 6.35,  # Quarantined outlier preserved safely
                            "Modal_Price": 2500,
                            "State": "Madhya Pradesh",
                            "Variety": "Local",
                        }
                    ],
                },
            )

        async def run_both():
            async with httpx.AsyncClient(transport=httpx.MockTransport(mock_api)) as hc:
                svc = MarketIngestService(repository=self.repo, sleep_fn=self._no_sleep)
                with patch("services.market_ingest_service.MAX_PAGE_LIMIT", 1):
                    r_full = await svc.sync_historical_resource(
                        target_dates=["2026-12-09"],
                        max_records=10,
                        per_date_limit=5,
                        deterministic_sort=True,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    r_partial = await svc.sync_historical_resource(
                        target_dates=["2026-12-08"],
                        max_records=10,
                        per_date_limit=1,
                        deterministic_sort=True,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                return r_full, r_partial

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_full, r_partial = asyncio.run(run_both())

        # Verified officially supported sort keys were sent
        self.assertEqual(seen_requests[0].get("sort[Market]"), "asc")
        self.assertEqual(seen_requests[0].get("sort[Commodity]"), "asc")
        self.assertTrue(r_full["window_complete"])
        self.assertEqual(r_full["date_windows"][0]["status"], "complete")

        # Partial window with api_total=500 and fetched=1 is NEVER marked complete
        self.assertFalse(r_partial["window_complete"])
        self.assertEqual(r_partial["incomplete_dates_count"], 1)
        self.assertEqual(r_partial["date_windows"][0]["status"], "partial")
        self.assertEqual(r_partial["quarantined"], 1)
        self.assertEqual(r_partial["inserted"], 0)

        # Coverage endpoint summarizes temporal, crop/non-crop, mandi, and 4-state availability semantics cleanly
        cov_full = self.client.get(
            "/market/coverage",
            params={"crop": "Cassava", "state": "Telangana", "district": "Hyderabad", "market": "Mehdipatnam Rythu Bazar", "check_date": "2026-12-09"},
        ).json()
        self.assertEqual(cov_full["total_observations"], 1)
        self.assertEqual(cov_full["availability_check"]["availability_status"], "OBSERVATION_AVAILABLE")
        self.assertEqual(cov_full["mandi_coverage"]["token_order_match_rows"], 1)

        cov_partial = self.client.get(
            "/market/coverage",
            params={"check_date": "2026-12-08"},
        ).json()
        self.assertEqual(cov_partial["availability_check"]["availability_status"], "DATE_NOT_COLLECTED")

        cov_missing_crop = self.client.get(
            "/market/coverage",
            params={"crop": "Wheat", "check_date": "2026-12-09"},
        ).json()
        self.assertEqual(cov_missing_crop["availability_check"]["availability_status"], "DATE_COLLECTED_COMMODITY_UNAVAILABLE")


class Phase3C4PartitionResumeAndExpansionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "part.db")
        self.orig_price_svc = app_main.market_price_service
        app_main.market_price_service = MarketPriceService(repository=self.repo)
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price_svc
        self.tmp.cleanup()

    async def _no_sleep(self, _seconds: float) -> None:
        return None

    def test_partition_resume_after_interruption_subdivision_and_skip_complete(self):
        secret = "PART_SECRET_KEY"
        offsets_seen: list[int] = []
        state = {"phase": 1}

        def handler(request: httpx.Request) -> httpx.Response:
            p = dict(request.url.params)
            off = int(p.get("offset", "0"))
            dt = p.get("filters[Arrival_Date]")
            comm = p.get("filters[Commodity]")

            # Failed partition test (always 503)
            if dt == "01/12/2026":
                return httpx.Response(503, json={"error": "Upstream busy"})

            # Huge partition triggering subdivision hint
            if dt == "02/12/2026":
                return httpx.Response(
                    200,
                    json={
                        "total": 1800,
                        "records": [
                            {
                                "Arrival_Date": "02/12/2026",
                                "Commodity": "Wheat",
                                "District": "Pune",
                                "Grade": "FAQ",
                                "Market": "Baramati APMC",
                                "Max_Price": 2700,
                                "Min_Price": 2500,
                                "Modal_Price": 2600,
                                "State": "Maharashtra",
                                "Variety": "Lokwan",
                            }
                        ],
                    },
                )

            # Resumable 2-page partition (total=2, page size=1): fails on page 2 during phase 1, succeeds in phase 2
            offsets_seen.append(off)
            if off == 0:
                return httpx.Response(
                    200,
                    json={
                        "total": 2,
                        "records": [
                            {
                                "Arrival_Date": "03/12/2026",
                                "Commodity": comm or "Wheat",
                                "District": "Pune",
                                "Grade": "FAQ",
                                "Market": "Baramati APMC",
                                "Max_Price": 2680,
                                "Min_Price": 2480,
                                "Modal_Price": 2580,
                                "State": "Maharashtra",
                                "Variety": "Lokwan",
                            }
                        ],
                    },
                )
            if state["phase"] == 1:
                return httpx.Response(503, json={"error": "Interrupted on page 2"})
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "records": [
                        {
                            "Arrival_Date": "03/12/2026",
                            "Commodity": comm or "Wheat",
                            "District": "Nashik",
                            "Grade": "FAQ",
                            "Market": "Lasalgaon Onion Market",
                            "Max_Price": 2750,
                            "Min_Price": 2550,
                            "Modal_Price": 2650,
                            "State": "Maharashtra",
                            "Variety": "Other",
                        }
                    ],
                },
            )

        async def run_sequence():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as hc:
                svc = MarketIngestService(repository=self.repo, max_retries=0, sleep_fn=self._no_sleep)
                with patch("services.market_ingest_service.MAX_PAGE_LIMIT", 1):
                    # 1. Interrupted run stops after page 1 (offset=0 -> next_offset=1, partial)
                    r_interrupted = await svc.sync_historical_resource(
                        target_dates=["2026-12-03"],
                        state="Maharashtra",
                        commodity="Wheat",
                        max_records=10,
                        max_pages=5,
                        resume=True,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    # 2. Resume run picks up strictly from offset=1 -> finishes partition cleanly as complete!
                    state["phase"] = 2
                    r_resumed = await svc.sync_historical_resource(
                        target_dates=["2026-12-03"],
                        state="Maharashtra",
                        commodity="Wheat",
                        max_records=10,
                        max_pages=5,
                        resume=True,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    # 3. Repeat with skip_completed_partitions=True makes ZERO HTTP calls & skips cleanly
                    calls_before_skip = len(offsets_seen)
                    r_skipped = await svc.sync_historical_resource(
                        target_dates=["2026-12-03"],
                        state="Maharashtra",
                        commodity="Wheat",
                        max_records=10,
                        max_pages=5,
                        skip_completed_partitions=True,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    calls_after_skip = len(offsets_seen)

                    # 4. Subdivision detection & failed partition recording
                    r_subdiv = await svc.sync_historical_resource(
                        target_dates=["2026-12-02"],
                        max_records=1,
                        max_pages=1,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    r_failed = await svc.sync_historical_resource(
                        target_dates=["2026-12-01"],
                        max_records=5,
                        max_pages=1,
                        client=hc,
                        reference_date=REF_TODAY,
                    )
                    return r_interrupted, r_resumed, r_skipped, calls_before_skip, calls_after_skip, r_subdiv, r_failed

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": secret}, clear=False):
            r_int, r_res, r_skip, c_before, c_after, r_sub, r_fail = asyncio.run(run_sequence())

        self.assertEqual(r_int["inserted"], 1)
        self.assertEqual(r_int["date_windows"][0]["status"], "partial")
        self.assertEqual(r_int["date_windows"][0]["next_offset"], 1)

        self.assertEqual(r_res["resumed_from_offset"], 1)
        self.assertEqual(r_res["inserted"], 1)
        self.assertTrue(r_res["window_complete"])
        self.assertEqual(r_res["date_windows"][0]["status"], "complete")
        self.assertEqual(offsets_seen, [0, 1, 1])  # page 0 succeeded, page 1 failed (503), resume started at offset=1!

        self.assertEqual(c_before, c_after)
        self.assertEqual(r_skip["skipped_completed_partitions"], 1)
        self.assertEqual(r_skip["inserted"], 0)

        self.assertTrue(r_sub["subdivision_recommended"])
        self.assertEqual(r_sub["date_windows"][0]["status"], "partial")

        self.assertEqual(r_fail["failed_dates_count"], 1)
        self.assertEqual(r_fail["date_windows"][0]["status"], "failed")

        cov = self.client.get("/market/coverage", params={"check_date": "2026-12-01"}).json()
        self.assertEqual(cov["availability_check"]["partition_status"], "failed")
        self.assertEqual(cov["date_window_completeness"]["complete_partitions_count"], 1)
        self.assertEqual(cov["date_window_completeness"]["partial_partitions_count"], 1)
        self.assertEqual(cov["date_window_completeness"]["failed_partitions_count"], 1)
        self.assertEqual(cov["crop_coverage"]["category_coverage"][0]["category"], "cereals_and_millets")


class Phase3C6DataQualityRemediationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "phase3c6.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _obs(self, *, market="Abohar APMC", state="Punjab", district="Fazilka", commodity="Wheat", variety="Other", grade="FAQ", dt="09/12/2026", mn=2400, md=2500, mx=2600):
        return {
            "State": state,
            "District": district,
            "Market": market,
            "Commodity": commodity,
            "Variety": variety,
            "Grade": grade,
            "Arrival_Date": dt,
            "Min_Price": mn,
            "Modal_Price": md,
            "Max_Price": mx,
        }

    def test_commodity_specific_validation_low_high_valid_unusual_and_missing_ref(self):
        # 1. Missing commodity reference (< 5 reference samples): valid unusual price MUST pass with missing_reference warning
        low_sample_batch = validate_batch(
            [self._obs(commodity="Papaya", mn=10, md=15, mx=25)],
            source_dataset_id="hist",
            source_name="test",
            reference_date=REF_TODAY,
            commodity_medians={"papaya": (3250.0, 2)},  # Only 2 samples < 5 -> untrusted ref
        )
        self.assertEqual(low_sample_batch.accepted_count, 1)
        self.assertEqual(low_sample_batch.quarantined_count, 0)
        self.assertTrue(any("missing_commodity_reference" in w for w in low_sample_batch.accepted[0].warnings))

        # 2. Trusted commodity reference (>= 5 samples): suspicious low AND suspicious high quarantined; valid unusual accepted!
        medians = {"radish": (1125.0, 29), "wheat": (2750.0, 100), "turmeric": (17136.0, 45)}
        mixed = [
            self._obs(market="APMC Pune", state="Maharashtra", district="Pune", commodity="Raddish", mn=6, md=13, mx=20),
            self._obs(market="Diglipur", state="Andaman", district="North", commodity="Raddish", mn=20, md=30, mx=50),
            self._obs(commodity="Wheat", mn=28000, md=30000, mx=32000),  # 10.9x > 8.0x -> quarantined
            self._obs(market="Warangal APMC", state="Telangana", district="Warangal", commodity="Turmeric", variety="Bulb", mn=4000, md=4279, mx=4500),  # 0.25x >= 0.125x -> accepted!
            self._obs(market="Nizamabad APMC", state="Telangana", district="Nizamabad", commodity="Turmeric", mn=15000, md=17000, mx=18000),
            self._obs(market="Indore APMC", state="Madhya Pradesh", district="Indore", commodity="Soyabean", mn=1300, md=7240, mx=7625),  # 5.87x spread -> accepted with wide_intraday_spread warning
        ]
        res = validate_batch(
            mixed,
            source_dataset_id="hist",
            source_name="test",
            reference_date=REF_TODAY,
            commodity_medians=medians,
        )
        self.assertEqual(res.quarantined_count, 3)
        self.assertEqual(res.accepted_count, 3)
        self.assertTrue(any("wide_intraday_spread" in w for rec in res.accepted for w in rec.warnings))

        # 3. Cold-start batch-internal robust median catches Rs.15 Papaya outliers when batch has >= 5 Papaya rows
        cold_batch = [
            self._obs(market=f"Mkt{i}", commodity="Papaya", mn=2800, md=3200 + i * 50, mx=3600)
            for i in range(6)
        ] + [
            self._obs(market="Mapusa APMC", state="Goa", district="North Goa", commodity="Papaya", mn=10, md=15, mx=25)
        ]
        cold_res = validate_batch(
            cold_batch,
            source_dataset_id="hist",
            source_name="test",
            reference_date=REF_TODAY,
        )
        self.assertEqual(cold_res.accepted_count, 6)
        self.assertEqual(cold_res.quarantined_count, 1)
        self.assertEqual(cold_res.quarantined[0].market, "Mapusa APMC")

    def test_crop_registry_papaya_pumpkin_radish_and_ambiguity_safeguards(self):
        reg = CropRegistry()
        for raw, cid in [("Papaya", "papaya"), ("Pumpkin", "pumpkin"), ("Radish", "radish"), ("Raddish", "radish"), ("Corriander seed", "coriander"), ("Bajra(Pearl Millet/Cumbu)", "pearl_millet"), ("Sesamum(Sesame,Gingelly,Til)", "sesame_til")]:
            res = reg.resolve_agmarknet_commodity(raw)
            self.assertEqual(res["status"], "verified", msg=raw)
            self.assertEqual(res["crop"].crop_id, cid, msg=raw)

        self.assertEqual(reg.resolve_crop("Kaddu").crop_id, "pumpkin")
        self.assertEqual(reg.resolve_crop("Mooli").crop_id, "radish")
        self.assertEqual(reg.resolve_crop("Papeeta").crop_id, "papaya")

        # Ambiguous & non-crop labels remain unmerged
        self.assertEqual(reg.resolve_agmarknet_commodity("basil")["status"], "needs_review")
        self.assertEqual(reg.resolve_agmarknet_commodity("buttery")["status"], "needs_review")
        self.assertEqual(reg.resolve_agmarknet_commodity("Chili Red")["status"], "needs_review")
        self.assertEqual(reg.resolve_agmarknet_commodity("Firewood")["status"], "non_crop")
        self.assertEqual(reg.resolve_agmarknet_commodity("Cow")["status"], "non_crop")

    def test_mandi_registry_state_district_aliases_and_strict_separation(self):
        mreg = MandiRegistry()
        # Verified Telangana & district HQ APMC institutional aliases
        niz = mreg.resolve_mandi(state="Telangana", district="Nizamabad", market="Nizamabad APMC")
        self.assertEqual(niz.status, "matched")
        self.assertEqual(niz.mandi.market_id, "india_telangana_nizamabad_nizamabad-turmeric-yard")

        ind = mreg.resolve_mandi(state="Madhya Pradesh", district="Indore", market="Indore APMC")
        self.assertEqual(ind.status, "matched")
        self.assertEqual(ind.mandi.market_id, "india_madhya-pradesh_indore_indore-devi-ahilyabai-mandi")

        pune_hq = mreg.resolve_mandi(state="Maharashtra", district="Pune", market="APMC Pune")
        self.assertEqual(pune_hq.status, "matched")
        self.assertEqual(pune_hq.mandi.market_id, "india_maharashtra_pune_gultekdi-market-yard")

        # Ambiguous multi-yard city names must NEVER silently collapse
        war = mreg.resolve_mandi(state="Telangana", district="Warangal", market="Warangal APMC")
        self.assertEqual(war.status, "ambiguous")
        self.assertEqual(len(war.candidate_ids), 2)

        lko = mreg.resolve_mandi(state="Uttar Pradesh", district="Lucknow", market="Lucknow APMC")
        self.assertEqual(lko.status, "ambiguous")

        # Sub-yards, retail markets, tehsils, and unregistered districts stay cleanly unmapped
        for st, dist, mkt in [
            ("Maharashtra", "Pune", "Pune(Khadiki)"),
            ("Maharashtra", "Nagpur", "APMC Katol"),
            ("Tamil Nadu", "Coimbatore", "Mettupalayam(Uzhavar Sandhai )"),
            ("Telangana", "Mahabubabad", "Kesamudram APMC"),
            ("Punjab", "Fazilka", "Abohar APMC"),
        ]:
            u = mreg.resolve_mandi(state=st, district=dist, market=mkt)
            self.assertEqual(u.status, "unmapped", msg=f"{st}/{dist}/{mkt}")

    def test_multiple_varieties_grades_dedup_and_quarantine_remediation_preservation(self):
        # Multiple varieties and grades on same crop/mandi/date must stay distinct, while exact duplicates deduplicate
        rows = [
            self._obs(market="Nizamabad APMC", state="Telangana", district="Nizamabad", commodity="Turmeric", variety="Bulb", grade="Local", dt="20/11/2026", mn=11009, md=14775, mx=20789),
            self._obs(market="Nizamabad APMC", state="Telangana", district="Nizamabad", commodity="Turmeric", variety="Finger", grade="Local", dt="20/11/2026", mn=12009, md=23755, mx=23755),
            self._obs(market="Warangal APMC", state="Telangana", district="Warangal", commodity="Turmeric", variety="Finger", grade="FAQ", dt="23/11/2026", mn=629, md=8579, mx=8579),
            self._obs(market="Warangal APMC", state="Telangana", district="Warangal", commodity="Turmeric", variety="Finger", grade="Grade Range-2", dt="23/11/2026", mn=5279, md=5279, mx=5279),
        ]
        batch = validate_batch(rows + [dict(rows[0])], source_dataset_id="35985678", source_name="hist", reference_date=REF_TODAY)
        self.assertEqual(batch.accepted_count, 4)
        self.assertEqual(batch.duplicate_in_batch_count, 1)
        ins = self.repo.upsert_observations(batch.accepted)
        self.assertEqual(ins["inserted"], 4)

        # Simulate legacy DB ingestion of 5 normal Radish rows + 1 suspicious Rs.13/qtl Radish row inserted before remediation
        radish_rows = [
            self._obs(market=f"Rkt{i}", state="Punjab", district="Ludhiana", commodity="Raddish", dt=f"0{i+1}/12/2026", mn=800, md=1100 + i * 25, mx=1400)
            for i in range(5)
        ] + [
            self._obs(market="APMC Pune", state="Maharashtra", district="Pune", commodity="Raddish", dt="10/12/2026", mn=6, md=13, mx=20)
        ]
        b_rad = validate_batch(radish_rows, source_dataset_id="hist", source_name="test", reference_date=REF_TODAY)
        # During cold batch, >=5 rows triggered quarantine immediately; verify force-insert legacy quarantine audit via remediation too
        self.assertEqual(b_rad.quarantined_count, 1)

        # Insert raw un-quarantined legacy suspicious record directly to verify remediate_observations_and_mappings preserves raw payload
        raw_pune = json.dumps(radish_rows[-1])
        with self.repo._connect() as conn:
            for r in b_rad.accepted:
                conn.execute(
                    """
                    INSERT INTO market_observations (
                        arrival_date, state, district, market, commodity, variety, grade,
                        canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                        price_unit, source_dataset_id, source_name, ingested_at, verification_status, raw_payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, 'INR/quintal', 'hist', 'test', '2026-12-10T00:00:00Z', 'verified_official', ?)
                    """,
                    (r.arrival_date, r.state, r.district, r.market, r.commodity, r.variety, r.grade, r.min_price, r.max_price, r.modal_price, r.raw_payload_json),
                )
            conn.execute(
                """
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                    price_unit, source_dataset_id, source_name, ingested_at, verification_status, raw_payload_json
                ) VALUES ('2026-12-10', 'Maharashtra', 'Pune', 'APMC Pune', 'Raddish', 'Other', 'FAQ', NULL, NULL, 6.0, 20.0, 13.0, 'INR/quintal', 'hist', 'test', '2026-12-10T00:00:00Z', 'verified_official', ?)
                """,
                (raw_pune,),
            )

        rem = self.repo.remediate_observations_and_mappings()
        self.assertEqual(rem["quarantined_reclassified"], 1)
        self.assertEqual(rem["quarantined_details"][0]["market"], "APMC Pune")
        with self.repo._connect() as conn:
            q_rows = conn.execute("SELECT market, commodity, raw_payload_json, reason FROM quarantined_records").fetchall()
            self.assertEqual(len(q_rows), 1)
            self.assertEqual(json.loads(q_rows[0]["raw_payload_json"])["Modal_Price"], 13)
            self.assertEqual(
                conn.execute("SELECT canonical_market_id FROM market_observations WHERE market='Nizamabad APMC'").fetchone()[0],
                "india_telangana_nizamabad_nizamabad-turmeric-yard",
            )


class Phase3C7IntelligentExpansionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "phase3c7.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _rec(self, dt="15/04/2026", state="Punjab", district="Fazilka", market="Abohar APMC", comm="Wheat", variety="PBW", grade="FAQ", mn=2400, md=2500, mx=2600):
        return {
            "Arrival_Date": dt,
            "State": state,
            "District": district,
            "Market": market,
            "Commodity": comm,
            "Variety": variety,
            "Grade": grade,
            "Min_Price": mn,
            "Modal_Price": md,
            "Max_Price": mx,
        }

    def test_partition_keys_skip_complete_resume_checkpoint_pacing_and_completeness_distinction(self):
        # 1. Deterministic partition key normalization
        k1 = build_partition_key(DATA_GOV_RESOURCE_HISTORICAL, date_str="2026-04-15", state="  Punjab ", commodity="Wheat ")
        k2 = build_partition_key(DATA_GOV_RESOURCE_HISTORICAL, date_str="2026-04-15", state="Punjab", commodity="Wheat")
        self.assertEqual(k1, k2)

        sleep_calls: list[float] = []
        async def record_sleep(sec: float) -> None:
            sleep_calls.append(sec)

        state = {"fail_page2": True}
        seen_offsets: list[int] = []

        def mock_handler(request: httpx.Request) -> httpx.Response:
            p = dict(request.url.params)
            off = int(p.get("offset", "0"))
            seen_offsets.append(off)
            if off == 0:
                return httpx.Response(
                    200,
                    json={
                        "total": 3,
                        "records": [
                            self._rec(market="Abohar APMC"),
                            # Mismatched state record inside filtered partition must be isolated/ignored
                            self._rec(state="Haryana", market="Sirsa APMC"),
                        ],
                    },
                )
            if state["fail_page2"]:
                return httpx.Response(503, json={"error": "Temporary blip"})
            return httpx.Response(
                200,
                json={
                    "total": 3,
                    "records": [self._rec(market="Nawanshahar APMC")],
                },
            )

        # Page 1 succeeds (inserts 1 matched Punjab row, skips mismatched Haryana row), page 2 fails 503 after retry
        svc = MarketIngestService(repository=self.repo, max_retries=1, base_backoff_seconds=0.1, sleep_fn=record_sleep)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_mid = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2026-04-15",
                    state="Punjab",
                    commodity="Wheat",
                    page_size=2,
                    max_records=10,
                    max_pages=5,
                    inter_request_delay_seconds=1.25,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
                    reference_date=REF_TODAY,
                )
            )

        # Mid-partition checkpoint persisted page 1 progress & partial status
        self.assertEqual(r_mid["status"], "partial")
        self.assertEqual(r_mid["inserted"], 1)
        self.assertFalse(r_mid["calendar_date_complete"])
        self.assertEqual(r_mid["completeness_evidence"]["filter_mismatches_skipped"], 1)
        saved = self.repo.get_partition(k1)
        self.assertEqual(saved["status"], "partial")
        self.assertEqual(saved["next_offset"], 2)  # raw page size = 2
        self.assertEqual(saved["inserted_count"], 1)
        # Pacing + retry backoff both invoked
        self.assertTrue(any(s == 1.25 for s in sleep_calls))
        self.assertTrue(any(0.1 <= s <= 0.4 for s in sleep_calls))

        # Resume cleanly -> page 2 succeeds, completes partition, protects calendar-date vs partition scope
        state["fail_page2"] = False
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_done = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2026-04-15",
                    state="Punjab",
                    commodity="Wheat",
                    page_size=2,
                    max_records=10,
                    max_pages=5,
                    inter_request_delay_seconds=1.25,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(r_done["status"], "complete")
        self.assertEqual(r_done["resumed_from_offset"], 2)
        self.assertEqual(r_done["inserted"], 1)
        self.assertFalse(r_done["calendar_date_complete"])  # filtered state+commodity NEVER marks full calendar day complete
        self.assertEqual(r_done["completeness_evidence"]["scope"], "state_commodity_date")

        # Completed partition skipped with 0 HTTP calls on repeat run
        calls_before = len(seen_offsets)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_skip = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2026-04-15",
                    state="Punjab",
                    commodity="Wheat",
                    client=httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertTrue(r_skip["skipped"])
        self.assertEqual(len(seen_offsets), calls_before)

    def test_schema_validation_invalid_quarantine_timeout_and_planner_limits_resume(self):
        # 1. Invalid schema ('total': 'bad-int') -> malformed_response
        svc = MarketIngestService(repository=self.repo, max_retries=0, base_backoff_seconds=0.0)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            bad_schema = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2026-05-01",
                    state="Punjab",
                    commodity="Wheat",
                    client=httpx.AsyncClient(
                        transport=httpx.MockTransport(
                            lambda _req: httpx.Response(200, json={"total": "oops", "records": []})
                        )
                    ),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(bad_schema["fetch_status"], "malformed_response")
        self.assertEqual(bad_schema["status"], "failed")

        # 2. Timeout retries cleanly up to max_retries then exits transient_error
        to_attempts = {"n": 0}
        def timeout_handler(_req: httpx.Request) -> httpx.Response:
            to_attempts["n"] += 1
            raise httpx.ReadTimeout("slow api")

        async def _no_sleep(_s: float) -> None:
            return None

        svc_to = MarketIngestService(repository=self.repo, max_retries=1, base_backoff_seconds=0.0, sleep_fn=_no_sleep)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_to = asyncio.run(
                svc_to.execute_partition_checkpointed(
                    date_str="2026-05-02",
                    state="Punjab",
                    commodity="Wheat",
                    client=httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(to_attempts["n"], 2)
        self.assertEqual(r_to["fetch_status"], "transient_error")

        # 3. Planner builds gap-driven plan, quarantines spread outliers, rejects min=0, enforces insert/partition caps, & resumes after interruption
        planner = MarketExpansionPlanner(repository=self.repo)
        plan = planner.build_plan(max_partitions=15, reference_date=REF_TODAY, priorities=[1, 2])
        self.assertGreater(plan["planned_count"], 0)
        self.assertLessEqual(plan["planned_count"], 15)
        self.assertEqual(plan["planned_partitions"][0]["priority"], 1)  # Wheat prioritized first

        phase_ctrl = {"hit_429_on_second": True, "calls": 0}
        def planner_mock(request: httpx.Request) -> httpx.Response:
            p = dict(request.url.params)
            phase_ctrl["calls"] += 1
            st = p.get("filters[State]", "Punjab")
            cm = p.get("filters[Commodity]", "Wheat")
            dt = p.get("filters[Arrival_Date]", "04/04/2025")
            lim = int(p.get("limit", "100"))
            off = int(p.get("offset", "0"))
            if phase_ctrl["hit_429_on_second"] and phase_ctrl["calls"] == 2:
                return httpx.Response(429, json={"error": "Rate limit"})
            all_recs = [
                self._rec(dt=dt, state=st, market="Mkt A", comm=cm, mn=2400, md=2500, mx=2600),
                self._rec(dt=dt, state=st, market="Mkt B", comm=cm, mn=2450, md=2550, mx=2650),
                # Quarantined spread > 20x
                self._rec(dt=dt, state=st, market="Mkt Q", comm=cm, mn=50, md=2500, mx=2600),
                # Rejected min_price=0
                self._rec(dt=dt, state=st, market="Mkt R", comm=cm, mn=0, md=2500, mx=2600),
            ]
            return httpx.Response(
                200,
                json={
                    "total": len(all_recs),
                    "records": all_recs[off : off + lim],
                },
            )

        svc_fast = MarketIngestService(repository=self.repo, max_retries=0, base_backoff_seconds=0.0, sleep_fn=_no_sleep)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            m1 = asyncio.run(
                planner.execute_plan(
                    ingest_service=svc_fast,
                    max_new_inserts=10,
                    max_partitions=5,
                    inter_request_delay_seconds=0.0,
                    priorities=[1],
                    client=httpx.AsyncClient(transport=httpx.MockTransport(planner_mock)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(m1["stopped_reason"], "halted_on_rate_limited")
        self.assertEqual(m1["totals"]["inserted"], 2)
        self.assertEqual(m1["totals"]["quarantined"], 1)
        self.assertEqual(m1["totals"]["rejected"], 1)

        # Resume after interruption: skips completed partition #1 and honors strict insert limit cap (max_new_inserts=3)
        phase_ctrl["hit_429_on_second"] = False
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            m2 = asyncio.run(
                planner.execute_plan(
                    ingest_service=svc_fast,
                    max_new_inserts=3,
                    max_partitions=5,
                    inter_request_delay_seconds=0.0,
                    priorities=[1],
                    client=httpx.AsyncClient(transport=httpx.MockTransport(planner_mock)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertLessEqual(m2["totals"]["inserted"], 3)
        # Completed Partition #1 must NOT be re-fetched; full-plan check explicitly counts it skipped
        executed_keys_m2 = [r["partition_key"] for r in m2["partition_results"]]
        self.assertNotIn(m1["partition_results"][0]["partition_key"], executed_keys_m2)
        full_plan = planner.build_plan(max_partitions=100, reference_date=REF_TODAY, priorities=[1])
        self.assertGreaterEqual(full_plan["skipped_completed_count"], 1)
        stats = self.repo.get_stats()
        # Partition #1 was skipped (already complete); Partition #2 inserted 2 <= 3 (processing its rejected row Mkt R -> total rejected=2),
        # and Partition #3 stopped at insertion #3 on Mkt A cleanly at the insertion boundary.
        self.assertEqual(stats["quarantined_records"], 2)
        self.assertEqual(stats["rejected_records"], 2)
        self.assertLessEqual(HARD_MAX_NEW_INSERTS, 5000)
        self.assertLessEqual(HARD_MAX_PARTITIONS_PER_PLAN, 200)


class Phase3C8BalancedUniversalAndGeoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "phase3c8.db")
        self.orig_price_svc = app_main.market_price_service
        self.orig_univ = app_main.universal_crop_coverage_service
        self.orig_geo = app_main.global_geo_registry
        app_main.market_price_service = MarketPriceService(repository=self.repo)
        app_main.universal_crop_coverage_service = UniversalCropCoverageService(repository=self.repo)
        app_main.global_geo_registry = GlobalGeographyRegistry(repository=self.repo)
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price_svc
        app_main.universal_crop_coverage_service = self.orig_univ
        app_main.global_geo_registry = self.orig_geo
        self.tmp.cleanup()

    def _rec(self, dt="15/06/2024", state="Maharashtra", district="Pune", market="Mkt 1", comm="Wheat", mn=2400, md=2500, mx=2600):
        return {
            "Arrival_Date": dt,
            "State": state,
            "District": district,
            "Market": market,
            "Commodity": comm,
            "Variety": "FAQ",
            "Grade": "FAQ",
            "Min_Price": mn,
            "Modal_Price": md,
            "Max_Price": mx,
        }

    def test_insertion_boundary_midpage_slice_preserves_unprocessed_records(self):
        async def _no_sleep(_s: float) -> None:
            return None

        svc = MarketIngestService(repository=self.repo, max_retries=0, base_backoff_seconds=0.0, sleep_fn=_no_sleep)
        seed_row = self._rec(dt="18/06/2024", state="Punjab", market="Mkt Dup", comm="Maize")
        val_seed = validate_batch(
            [seed_row],
            source_dataset_id=DATA_GOV_RESOURCE_HISTORICAL,
            source_name="seed",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(val_seed.accepted)

        all_6 = [
            seed_row,                                                                          # idx 0 -> duplicate (0 budget)
            self._rec(dt="18/06/2024", state="Punjab", market="Mkt Quar", comm="Maize", mn=10, md=2500, mx=2600),  # idx 1 -> quarantined (0 budget)
            self._rec(dt="18/06/2024", state="Punjab", market="Mkt Rej", comm="Maize", mn=0, md=2500, mx=2600),    # idx 2 -> rejected (0 budget)
            self._rec(dt="18/06/2024", state="Punjab", market="Mkt New 1", comm="Maize"),      # idx 3 -> insert #1
            self._rec(dt="18/06/2024", state="Punjab", market="Mkt New 2", comm="Maize"),      # idx 4 -> insert #2
            self._rec(dt="18/06/2024", state="Punjab", market="Mkt New 3", comm="Maize"),      # idx 5 -> stopped BEFORE insert #3
        ]

        def mock_api(req: httpx.Request) -> httpx.Response:
            p = dict(req.url.params)
            off = int(p.get("offset", "0"))
            lim = int(p.get("limit", "10"))
            return httpx.Response(200, json={"total": len(all_6), "records": all_6[off : off + lim]})

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            res_1 = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2024-06-18",
                    state="Punjab",
                    commodity="Maize",
                    page_size=10,
                    max_records=50,
                    max_new_inserts=2,
                    inter_request_delay_seconds=0.0,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(mock_api)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(res_1["inserted"], 2)
        self.assertTrue(res_1["budget_stopped"])
        self.assertEqual(res_1["status"], "partial")
        self.assertEqual(res_1["next_offset"], 5)  # Stopped strictly before idx 5 without losing Mkt New 3!

        # Resume with quota=5 -> starts at offset=5, inserts Mkt New 3, and marks complete
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            res_2 = asyncio.run(
                svc.execute_partition_checkpointed(
                    date_str="2024-06-18",
                    state="Punjab",
                    commodity="Maize",
                    page_size=10,
                    max_records=50,
                    max_new_inserts=5,
                    inter_request_delay_seconds=0.0,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(mock_api)),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(res_2["resumed_from_offset"], 5)
        self.assertEqual(res_2["inserted"], 1)
        self.assertEqual(res_2["status"], "complete")

    def test_concurrent_budget_coordinator_wheat_cap_and_redistribution(self):
        async def _no_sleep(_s: float) -> None:
            return None

        svc = MarketIngestService(repository=self.repo, max_retries=0, base_backoff_seconds=0.0, sleep_fn=_no_sleep)
        coord = BudgetCoordinator(global_max_inserts=6, global_max_partitions=10, default_crop_cap=4, wheat_cap=2)

        def concurrent_mock(req: httpx.Request) -> httpx.Response:
            p = dict(req.url.params)
            cm = p.get("filters[Commodity]", "Wheat")
            st = p.get("filters[State]", "Punjab")
            dt = p.get("filters[Arrival_Date]", "18/06/2024")
            recs = [self._rec(dt=dt, state=st, market=f"{cm} Mkt {i}", comm=cm) for i in range(10)]
            return httpx.Response(200, json={"total": 10, "records": recs})

        async def _run_concurrent():
            async with httpx.AsyncClient(transport=httpx.MockTransport(concurrent_mock)) as cl:
                return await asyncio.gather(
                    coord.execute_partition_guarded(
                        svc=svc, crop_id="wheat", date_str="2024-06-18", state="Punjab", commodity="Wheat",
                        page_size=10, max_records=20, max_pages=1, inter_request_delay_seconds=0.0, client=cl, reference_date=REF_TODAY,
                    ),
                    coord.execute_partition_guarded(
                        svc=svc, crop_id="rice", date_str="2024-06-18", state="Telangana", commodity="Paddy(Common)",
                        page_size=10, max_records=20, max_pages=1, inter_request_delay_seconds=0.0, client=cl, reference_date=REF_TODAY,
                    ),
                    coord.execute_partition_guarded(
                        svc=svc, crop_id="maize", date_str="2024-06-18", state="Maharashtra", commodity="Maize",
                        page_size=10, max_records=20, max_pages=1, inter_request_delay_seconds=0.0, client=cl, reference_date=REF_TODAY,
                    ),
                )

        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            asyncio.run(_run_concurrent())

        snap = coord.snapshot()
        self.assertLessEqual(snap["global_inserted"], 6)
        self.assertLessEqual(snap["crop_inserted"].get("wheat", 0), 2)
        self.assertLessEqual(snap["crop_inserted"].get("rice", 0), 4)
        self.assertLessEqual(snap["crop_inserted"].get("maize", 0), 4)

    def test_universal_coverage_matrix_and_balanced_multi_crop_plan(self):
        planner = MarketExpansionPlanner(repository=self.repo)
        plan = planner.build_plan(max_partitions=120, reference_date=REF_TODAY)
        self.assertEqual(plan["planned_count"], 120)
        prios = {p["priority"] for p in plan["planned_partitions"]}
        self.assertEqual(prios, {1, 2, 3})
        self.assertGreaterEqual(plan["planned_distinct_crops"], 30)

        async def _no_sleep(_s: float) -> None:
            return None

        svc = MarketIngestService(repository=self.repo, max_retries=0, base_backoff_seconds=0.0, sleep_fn=_no_sleep)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            exec_res = asyncio.run(
                planner.execute_plan(
                    ingest_service=svc,
                    max_new_inserts=100,
                    max_partitions=5,
                    inter_request_delay_seconds=0.0,
                    client=httpx.AsyncClient(
                        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"total": 0, "records": []}))
                    ),
                    reference_date=REF_TODAY,
                )
            )
        self.assertEqual(exec_res["partitions_completed_empty_source"], 5)
        self.assertEqual(exec_res["totals"]["inserted"], 0)
        self.assertGreater(len(exec_res["budget_summary"]["redistribution_log"]), 0)

        resp = self.client.get("/market/universal-coverage")
        self.assertEqual(resp.status_code, 200)
        matrix = resp.json()
        self.assertGreaterEqual(matrix["total_canonical_crops"], 195)
        self.assertEqual(len(matrix["crops"]), matrix["total_canonical_crops"])
        valid_statuses = {s.value for s in UniversalCropStatus}
        for row in matrix["crops"]:
            self.assertIn(row["collection_status"], valid_statuses)

    def test_global_geography_hierarchy_and_strict_layer_separation(self):
        resp = self.client.get("/geo/hierarchy")
        self.assertEqual(resp.status_code, 200)
        geo = resp.json()
        self.assertEqual(geo["world_countries_count"], 249)
        self.assertEqual(geo["electoral_coverage_report"]["status"], "SOURCE_UNAVAILABLE")
        self.assertEqual(geo["electoral_coverage_report"]["parliamentary_constituencies_loaded"], 0)
        self.assertIn("IN", geo["admin_level_schemas"])
        self.assertIn("US", geo["admin_level_schemas"])
        in_levels = [lvl["code"] for lvl in geo["admin_level_schemas"]["IN"]["levels"]]
        self.assertEqual(in_levels, ["state_ut", "district", "subdistrict", "block", "locality"])
        self.assertEqual(geo["india_admin_coverage"]["subdistrict_tehsil_taluk_mandal_status"], "SOURCE_UNAVAILABLE")
        self.assertGreaterEqual(len(geo["source_and_licensing_register"]), 6)


class Phase3C9UniversalMappingAndGlobalGeoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase3c9.db"
        self.repo = MarketRepository(db_path=self.db_path)
        self.store = GeoAndCropStore(db_path=self.db_path)
        self.orig_price = app_main.market_price_service
        self.orig_store = app_main.geo_and_crop_store
        self.orig_univ = app_main.universal_crop_coverage_service
        self.orig_geo = app_main.global_geo_registry
        self.orig_disc = app_main.crop_discovery_service

        app_main.market_price_service = MarketPriceService(repository=self.repo)
        app_main.geo_and_crop_store = self.store
        app_main.universal_crop_coverage_service = UniversalCropCoverageService(repository=self.repo)
        app_main.global_geo_registry = GlobalGeographyRegistry(repository=self.repo, store=self.store)
        app_main.crop_discovery_service = CropDiscoveryService(store=self.store, repository=self.repo)
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price
        app_main.geo_and_crop_store = self.orig_store
        app_main.universal_crop_coverage_service = self.orig_univ
        app_main.global_geo_registry = self.orig_geo
        app_main.crop_discovery_service = self.orig_disc
        self.tmp.cleanup()

    def test_universal_crop_preservation_review_promotions_ambiguity_and_discovery(self):
        reg = CropRegistry()
        all_crops = reg.get_all_crops()
        self.assertGreaterEqual(len(all_crops), 198)
        crop_ids = [c.crop_id for c in all_crops]
        self.assertEqual(len(crop_ids), len(set(crop_ids)))
        self.assertIsNotNone(reg.get_crop("sweet_lime_mosambi"))
        self.assertIsNotNone(reg.get_crop("round_gourd_tinda"))
        self.assertIsNotNone(reg.get_crop("kohlrabi_knool_khol"))

        # Evidence-promoted official AGMARKNET resolutions
        promoted = {
            "Barley (Jau)": "barley",
            "Ragi (Finger Millet)": "finger_millet",
            "Same/Savi": "little_millet",
            "Kulthi(Horse Gram)": "horse_gram_kulthi",
            "Peas(Dry)": "field_pea_matar_dry",
            "Castor Seed": "castor_seed",
            "Water Melon": "watermelon",
            "Karbuja(Musk Melon)": "muskmelon",
            "Arecanut(Betelnut/Supari)": "arecanut",
            "Mousambi(Sweet Lime)": "sweet_lime_mosambi",
            "Knool Khol": "kohlrabi_knool_khol",
            "Tinda": "round_gourd_tinda",
            "Soanf": "fennel",
            "Ajwan": "ajwain_carom_seeds",
        }
        for raw, expected_id in promoted.items():
            res = reg.resolve_agmarknet_commodity(raw)
            self.assertEqual(res["status"], "verified", msg=raw)
            self.assertEqual(res["classification"], "VERIFIED_ALIAS", msg=raw)
            self.assertEqual(res["crop"].crop_id, expected_id, msg=raw)

        # Ambiguous & unit-heterogeneous crops stay strictly in NEEDS_REVIEW / non-auto-promoted
        for amb in ["Coconut", "Ginger(Green)", "Green Chilli", "Kinnow", "Tamarind Seed", "Squash(Chappal Kadoo)", "Pegeon Pea (Arhar Fali)"]:
            res = reg.resolve_agmarknet_commodity(amb)
            self.assertEqual(res["classification"], "NEEDS_REVIEW", msg=amb)
            self.assertTrue(res["needs_review"], msg=amb)

        self.assertEqual(reg.resolve_agmarknet_commodity("Wood")["classification"], "NON_CROP")

        # Dynamic discovery preserves raw variants, detects duplicates, and does NOT auto-promote unknowns
        disc = CropDiscoveryService(store=self.store, repository=self.repo, crops=reg)
        self.assertEqual(disc.sync_catalog_to_store(), len(all_crops))
        out = disc.discover_from_records(
            [
                ("Green Gram (Moong) (Whole)", 10),
                ("  Green Gram(Moong)(Whole)  ", 5),
                ("Unknown Botanical X", 3),
                ("Firewood", 7),
                ("Coconut", 9),
            ],
            source_name="unit_test_feed",
            discovered_date="2026-12-13",
            persist=True,
        )
        self.assertEqual(len(out["duplicate_variant_groups"]), 1)
        self.assertEqual(out["classification_counts"].get("VERIFIED_ALIAS"), 1)
        self.assertEqual(out["classification_counts"].get("UNKNOWN"), 1)
        self.assertEqual(out["classification_counts"].get("NON_CROP"), 1)
        self.assertEqual(out["classification_counts"].get("NEEDS_REVIEW"), 1)
        self.assertIsNone(reg.resolve_agmarknet_commodity("Unknown Botanical X")["crop"])

    def test_geo_import_idempotency_sovereignty_lgd_electoral_isolation_and_rollback(self):
        # Create minimal realistic LGD & GeoNames fixture files inside tmpdir
        fx = Path(self.tmp.name) / "fx"
        fx.mkdir(parents=True, exist_ok=True)
        gn_file = fx / "countryInfo.txt"
        gn_file.write_text(
            "#ISO\tISO3\tISO-Numeric\tfips\tCountry\tCapital\tArea(in sq km)\tPopulation\tContinent\ttld\tCurrencyCode\tCurrencyName\tPhone\tPostal Code Format\tPostal Code Regex\tLanguages\tgeonameid\tneighbours\tEquivalentFipsCode\n"
            "IN\tIND\t356\tIN\tIndia\tNew Delhi\t3287590\t1352617328\tAS\t.in\tINR\tRupee\t91\t######\t^(\\d{6})$\ten-IN\t1269750\tCN,NP,PK\t\n"
            "US\tUSA\t840\tUS\tUnited States\tWashington\t9629091\t327167434\tNA\t.us\tUSD\tDollar\t1\t#####\t^\\d{5}$\ten-US\t6252001\tCA,MX\t\n"
            "PR\tPRI\t630\tRQ\tPuerto Rico\tSan Juan\t9104\t3195153\tNA\t.pr\tUSD\tDollar\t+1\t#####\t^00[679]\\d{2}$\tes-PR\t4566966\t\t\n"
            "XK\tXKX\t\tKV\tKosovo\tPristina\t10908\t1845300\tEU\t\tEUR\tEuro\t\t\t\tsq\t831053\t\t\n",
            encoding="utf-8",
        )
        gb_file = fx / "gb_all_adm1.json"
        gb_file.write_text(
            json.dumps([
                {
                    "boundaryISO": "IND",
                    "boundaryType": "ADM1",
                    "boundaryID": "IND-ADM1-TEST",
                    "boundaryYearRepresented": "2011",
                    "boundaryCanonical": "States",
                    "boundaryLicense": "Creative Commons Attribution 2.5 India (CC BY 2.5 IN)",
                    "gjDownloadURL": "https://example.org/ind.geojson",
                    "simplifiedGeometryGeoJSON": "https://example.org/ind_simp.geojson",
                }
            ]),
            encoding="utf-8",
        )
        (fx / "states.08Dec2026.csv").write_text(
            "S.No.,State Code,State Version,State Name (In English),State Name (In Local),Census 2001 Code,Census 2011 Code,State or UT\n"
            "1,36,1,TELANGANA,TELANGANA,,00,S\n",
            encoding="utf-8",
        )
        (fx / "districts.08Dec2026.csv").write_text(
            "S.No.,State Code,State Name (In English),District Code,District Name(In English),Census 2001 Code,Census 2011 Code\n"
            "1,36,TELANGANA,514,NALGONDA,23,539\n",
            encoding="utf-8",
        )
        (fx / "subdistricts.08Dec2026.csv").write_text(
            "S.No.,State Code,State Name,District Code,District Name,Sub-district Code,Sub-district Version,Sub-district Name,Census 2001 Code,Census 2011 Code\n"
            "1,36,TELANGANA,514,NALGONDA,6304,2,Adavidevulapalli,,00000\n",
            encoding="utf-8",
        )
        (fx / "pri_local_bodies.08Dec2026.csv").write_text(
            "S.No.,Localbody Type Code,Localbody Type Name,Localbody Code,Localbody Version,Localbody Name (In English),Localbody Name (In Local),Parent Localbody Code,State Code,State Name\n"
            "1,3,Grama Panchayat,90001,1,GP Alpha,,0,36,TELANGANA\n"
            "2,3,Grama Panchayat,90002,1,GP Beta,,0,36,TELANGANA\n",
            encoding="utf-8",
        )
        (fx / "villages.08Dec2026.csv").write_text(
            "S.No.,District Code,District Name (In English),Sub-District Code,Sub-District Name (In English),Village Code,Village Version,Village Name (In English),Village Name (In Local),Village Category,Village Status,Census 2001 Code,Census 2011 Code,Remark,State Code,State Name(In English)\n"
            "1,514,NALGONDA,6304,Adavidevulapalli,571001,1,Test Village,,Rural,Inhabited,,123456,,36,TELANGANA\n",
            encoding="utf-8",
        )
        # Multiple local bodies mapped to one village
        (fx / "gp_mapping.08Dec2026.csv").write_text(
            "S.No.,District Code,District Name (In English),District Census 2011 Code,District Census 2001 Code,Subdistrict Code,Subdistrict Name (In English),Subdistrict Census 2011 Code,Subdistrict Census 2001 Code,Village Code,Village Name (In English),Village Census 2011 Code,Village Census 2001 Code,Local Body Code,Local Body Name (In English),State Code,State Name\n"
            "1,514,NALGONDA,539,23,6304,Adavidevulapalli,,,571001,Test Village,123456,,90001,GP Alpha,36,TELANGANA\n"
            "2,514,NALGONDA,539,23,6304,Adavidevulapalli,,,571001,Test Village,123456,,90002,GP Beta,36,TELANGANA\n",
            encoding="utf-8",
        )
        (fx / "parliament_constituencies.08Dec2026.csv").write_text(
            "S.No.,State Code,State Name,Parliament Constituency Code,Parliament Constituency Name,Assembly Constituency Code,Assembly Constituency Name\n"
            "1,36,TELANGANA,13,NALGONDA,,\n",
            encoding="utf-8",
        )
        (fx / "assembly_constituencies.08Dec2026.csv").write_text(
            "S.No.,State Code,State Name,Parliament Constituency Code,Parliament Constituency Name,Assembly Constituency Code,Assembly Constituency Name\n"
            "1,36,TELANGANA,13,NALGONDA,88,MIRYALAGUDA\n",
            encoding="utf-8",
        )

        # Seed one observed uncoordinated AGMARKNET row to test market linking without fabricating lat/lng
        val = validate_batch(
            [{
                "Arrival_Date": "18/11/2026",
                "State": "Telangana",
                "District": "Nalgonda",
                "Market": "Adavidevulapalli Mandi",
                "Commodity": "Paddy(Common)",
                "Min_Price": 2100,
                "Modal_Price": 2250,
                "Max_Price": 2400,
            }],
            source_dataset_id=DATA_GOV_RESOURCE_HISTORICAL,
            source_name="test",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(val.accepted)

        imp = GeoImportService(store=self.store, repository=self.repo)
        imp.import_admin_level_definitions()
        c_res1 = imp.import_world_countries(geonames_country_info_path=gn_file)
        c_res2 = imp.import_world_countries(geonames_country_info_path=gn_file)  # Idempotency check
        self.assertEqual(c_res2["inserted"], 0)
        self.assertEqual(c_res2["updated"], c_res1["inserted"])

        gb_cnt = imp.import_geoboundaries_metadata(gb_adm1_json_path=gb_file)
        self.assertEqual(gb_cnt, 1)

        lgd1 = imp.import_india_lgd_csv_directory(csv_dir=fx, target_village_state_code="36", release_tag="08Dec2026")
        lgd2 = imp.import_india_lgd_csv_directory(csv_dir=fx, target_village_state_code="36", release_tag="08Dec2026")
        self.assertEqual(lgd1["breakdown"]["telangana_village_gp_links"], 2)
        self.assertEqual(lgd2["admin_import"]["inserted"], 0)
        self.assertEqual(lgd2["electoral_import"]["inserted"], 0)

        mkt_sync = imp.sync_international_seed_and_markets()
        self.assertGreater(mkt_sync["markets_import"]["inserted"], 0)

        # Verify dependent territory vs sovereign vs disputed
        pr = next(c for c in self.store.query_countries(search="PR")["items"] if c["country_iso2"] == "PR")
        self.assertEqual(pr["sovereignty_class"], "dependent_territory")
        self.assertEqual(pr["parent_country_iso2"], "US")
        xk = next(c for c in self.store.query_countries(search="XK")["items"] if c["country_iso2"] == "XK")
        self.assertEqual(xk["sovereignty_class"], "disputed_or_former")

        # Verify many-to-many relationships & electoral strictly excluded from admin_areas
        with self.store._connect() as conn:
            rels_n = conn.execute("SELECT COUNT(*) FROM admin_area_relationships WHERE child_area_id='IN_LGD_VIL_571001'").fetchone()[0]
            self.assertEqual(rels_n, 2)
            elec_in_admin = conn.execute("SELECT COUNT(*) FROM admin_areas WHERE official_name='MIRYALAGUDA'").fetchone()[0]
            self.assertEqual(elec_in_admin, 0)
            outdated_geom = conn.execute("SELECT storage_status, license FROM geo_geometries WHERE geometry_ref_id='gb_IN_ADM1'").fetchone()
            self.assertEqual(outdated_geom["storage_status"], "OUTDATED")
            self.assertIn("CC BY", outdated_geom["license"])
            unseeded_mkt = conn.execute(
                "SELECT lat, lng, coordinate_granularity, admin_area_id FROM agricultural_markets WHERE market_name='Adavidevulapalli Mandi'"
            ).fetchone()
            self.assertIsNone(unseeded_mkt["lat"])
            self.assertIsNone(unseeded_mkt["lng"])
            self.assertEqual(unseeded_mkt["coordinate_granularity"], "none")
            self.assertEqual(unseeded_mkt["admin_area_id"], "IN_LGD_DT_514")

        # Verify SQLite transaction rollback on bad foreign-key relation mid-batch
        before_cnt = self.store.query_administrative_units(country_iso2="IN")["total"]
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.upsert_admin_areas_batch(
                [{
                    "area_id": "IN_ROLLBACK_TEST",
                    "country_iso2": "IN",
                    "level_order": 1,
                    "level_code": "state_ut",
                    "official_name": "Rollback Test",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                }],
                relationships=[{
                    "child_area_id": "IN_ROLLBACK_TEST",
                    "parent_area_id": "NON_EXISTENT_PARENT_FK",
                    "relationship_type": "invalid_fk",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                }],
            )
        after_cnt = self.store.query_administrative_units(country_iso2="IN")["total"]
        self.assertEqual(before_cnt, after_cnt)

        # Verify ALL 9 Phase 11 paginated read-only endpoints + missing-source handling
        self.assertEqual(self.client.get("/geo/countries?limit=2&offset=0").json()["limit"], 2)
        self.assertEqual(self.client.get("/geo/administrative-units?country_iso2=IN&level_code=subdistrict").json()["items"][0]["local_code"], "6304")
        self.assertEqual(self.client.get("/geo/electoral?country_iso2=IN&constituency_type=assembly").json()["total"], 1)
        self.assertEqual(self.client.get("/geo/markets?country_iso2=IN&admin_level_1=Telangana").status_code, 200)
        cov_in = self.client.get("/geo/coverage?country_iso2=IN&crop_id=rice").json()
        self.assertEqual(cov_in["total"], 1)
        self.assertFalse(cov_in["items"][0]["flags"]["historical_coverage_sufficient_for_modeling"])
        cov_zz = self.client.get("/geo/coverage?country_iso2=ZZ").json()
        self.assertEqual(cov_zz["status"], "SOURCE_UNAVAILABLE")
        self.assertGreaterEqual(self.client.get("/crops/registry?classification=VERIFIED_CROP&limit=10").json()["total"], 120)
        self.assertEqual(self.client.get("/crops/discovery").status_code, 200)


class Phase3C11BoundaryAndSpatialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase3c11.db"
        self.repo = MarketRepository(db_path=self.db_path)
        self.store = GeoAndCropStore(db_path=self.db_path)
        self.geo_imp = GeoImportService(store=self.store)
        self.geo_imp.import_world_countries()

        # Wire API app against temporary isolated SQLite DB cleanly
        self.prev_repo = app_main.market_price_service.repository
        self.prev_store = app_main.geo_and_crop_store
        self.prev_geo_reg = app_main.global_geo_registry
        app_main.market_price_service.repository = self.repo
        app_main.geo_and_crop_store = self.store
        app_main.global_geo_registry = GlobalGeographyRegistry(repository=self.repo, store=self.store)
        self.client = TestClient(app_main.app)

    def tearDown(self) -> None:
        app_main.market_price_service.repository = self.prev_repo
        app_main.geo_and_crop_store = self.prev_store
        app_main.global_geo_registry = self.prev_geo_reg
        self.tmp.cleanup()

    def test_geometry_validation_crs_rings_and_point_in_polygon(self) -> None:
        from services.geo_boundary_importer import point_in_geometry, validate_geometry

        valid_poly = {
            "type": "Polygon",
            "coordinates": [[[78.0, 17.0], [79.0, 17.0], [79.0, 18.0], [78.0, 18.0], [78.0, 17.0]]],
        }
        v_ok = validate_geometry(valid_poly, crs_hint="EPSG:4326")
        self.assertTrue(v_ok["is_valid"])
        self.assertEqual(v_ok["bbox"], [78.0, 17.0, 79.0, 18.0])
        self.assertEqual(v_ok["vertex_count"], 5)

        # Reject projected CRS cleanly
        v_proj = validate_geometry(valid_poly, crs_hint="EPSG:3857")
        self.assertFalse(v_proj["is_valid"])
        self.assertIn("EPSG:4326", v_proj["error"])

        # Reject unclosed ring
        unclosed = {
            "type": "Polygon",
            "coordinates": [[[78.0, 17.0], [79.0, 17.0], [79.0, 18.0], [78.0, 18.0]]],
        }
        self.assertFalse(validate_geometry(unclosed)["is_valid"])

        # MultiPolygon + Polygon hole test for Point-in-Polygon
        hole_poly = {
            "type": "Polygon",
            "coordinates": [
                [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]],
                [[3.0, 3.0], [3.0, 7.0], [7.0, 7.0], [7.0, 3.0], [3.0, 3.0]],
            ],
        }
        self.assertTrue(point_in_geometry(1.5, 1.5, hole_poly))
        self.assertFalse(point_in_geometry(5.0, 5.0, hole_poly))  # Inside hole -> outside!
        self.assertFalse(point_in_geometry(12.0, 5.0, hole_poly))

    def test_geopackage_and_shapefile_validators_and_parsers(self) -> None:
        import struct
        from services.geo_boundary_importer import parse_geopackage_features, parse_shapefile_features

        # Build valid EPSG:4326 GeoPackage binary WKB Polygon fixture
        ring = [(78.2, 17.2), (78.8, 17.2), (78.8, 17.8), (78.2, 17.8), (78.2, 17.2)]
        wkb = bytearray(struct.pack("<BII", 1, 3, 1))
        wkb += struct.pack("<I", len(ring))
        for x, y in ring:
            wkb += struct.pack("<dd", x, y)
        gpkg_blob = b"GP\x00\x00" + struct.pack("<i", 4326) + bytes(wkb)

        gpkg_path = Path(self.tmp.name) / "test_bounds.gpkg"
        conn = sqlite3.connect(str(gpkg_path))
        conn.executescript(
            """
            CREATE TABLE gpkg_spatial_ref_sys (srs_name TEXT, srs_id INTEGER PRIMARY KEY, organization TEXT, organization_coordsys_id INTEGER, definition TEXT);
            INSERT INTO gpkg_spatial_ref_sys VALUES ('WGS 84', 4326, 'EPSG', 4326, 'GEOGCS["WGS 84"]');
            CREATE TABLE gpkg_contents (table_name TEXT PRIMARY KEY, data_type TEXT, srs_id INTEGER);
            INSERT INTO gpkg_contents VALUES ('districts', 'features', 4326);
            CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER);
            INSERT INTO gpkg_geometry_columns VALUES ('districts', 'geom', 'POLYGON', 4326);
            CREATE TABLE districts (fid INTEGER PRIMARY KEY, name TEXT, geom BLOB);
            """
        )
        conn.execute("INSERT INTO districts VALUES (1, 'Nizamabad', ?)", (gpkg_blob,))
        conn.commit()
        conn.close()

        gpkg_res = parse_geopackage_features(gpkg_path)
        self.assertEqual(len(gpkg_res["features"]), 1)
        self.assertTrue(gpkg_res["features"][0]["validation"]["is_valid"])
        self.assertEqual(gpkg_res["features"][0]["geometry_format"], "GeoPackage")

        # Build ESRI Shapefile Polygon (type 5) + WGS84 .prj fixture (clockwise ring -> negative signed area)
        shp_pts = [(77.0, 17.0), (77.0, 18.0), (78.0, 18.0), (78.0, 17.0), (77.0, 17.0)]
        rec_content = bytearray()
        rec_content += struct.pack("<iddddii", 5, 77.0, 17.0, 78.0, 18.0, 1, len(shp_pts))
        rec_content += struct.pack("<i", 0)
        for px, py in shp_pts:
            rec_content += struct.pack("<dd", px, py)
        rec_bytes = struct.pack(">ii", 1, len(rec_content) // 2) + bytes(rec_content)
        total_words = (100 + len(rec_bytes)) // 2
        shp_header = (
            struct.pack(">iiiiiii", 9994, 0, 0, 0, 0, 0, total_words)
            + struct.pack("<iidddd", 1000, 5, 77.0, 17.0, 78.0, 18.0)
            + struct.pack("<dddd", 0.0, 0.0, 0.0, 0.0)
        )
        shp_path = Path(self.tmp.name) / "test_bounds.shp"
        shp_path.write_bytes(shp_header + rec_bytes)
        shp_path.with_suffix(".prj").write_text('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984"]]', encoding="utf-8")

        shp_res = parse_shapefile_features(shp_path)
        self.assertEqual(len(shp_res["features"]), 1)
        self.assertTrue(shp_res["features"][0]["validation"]["is_valid"])
        self.assertEqual(shp_res["features"][0]["geometry_format"], "Shapefile")

    def test_boundary_import_lgd_expansion_spatial_links_and_api_pagination(self) -> None:
        from services.geo_boundary_importer import GeoBoundaryImporter
        from services.spatial_relationship_service import SpatialRelationshipService

        csv_dir = Path(self.tmp.name) / "lgd"
        csv_dir.mkdir()
        (csv_dir / "states.08Dec2026.csv").write_text(
            "State Code,State Version,State Name (In English),State Name (In Local),State or UT,Census 2001 Code,Census 2011 Code\n"
            "36,1,Telangana,తెలంగాణ,S,,36\n"
            "28,1,Andhra Pradesh,ఆంధ్ర ప్రదేశ్,S,28,28\n",
            encoding="utf-8",
        )
        (csv_dir / "districts.08Dec2026.csv").write_text(
            "State Code,District Code,District Name(In English),Census 2001 Code,Census 2011 Code\n"
            "36,533,Nizamabad,02,533\n"
            "28,510,Guntur,17,510\n",
            encoding="utf-8",
        )
        (csv_dir / "subdistricts.08Dec2026.csv").write_text(
            "District Code,Sub-district Code,Sub-district Version,Sub-district Name,Census 2001 Code,Census 2011 Code\n"
            "533,6304,1,Bodhan,,\n"
            "510,5060,1,Tenali,,\n",
            encoding="utf-8",
        )
        (csv_dir / "blocks.08Dec2026.csv").write_text(
            "District Code,Development Block Code,Development Block Version,Development Block Name (In English),Development Block Name (In Local)\n"
            "533,9001,1,Cross-District Block,\n"
            "510,9001,1,Cross-District Block,\n",
            encoding="utf-8",
        )
        (csv_dir / "district_panchayats.08Dec2026.csv").write_text(
            "District Code,District Panchayat Code,District Panchayat\n"
            "533,701,Nizamabad ZP\n"
            "510,701,Nizamabad ZP\n",
            encoding="utf-8",
        )
        (csv_dir / "urban_local_bodies.08Dec2026.csv").write_text(
            "State Code,Local Body Code,Local Body Name (In English),Localbody Type Code,Local Body Version,Census 2011 Code\n"
            "28,251001,Guntur Municipal Corporation,1,1,\n",
            encoding="utf-8",
        )
        (csv_dir / "traditional_local_bodies.08Dec2026.csv").write_text("State Code,Local Body Code,Local Body Name (In English),Local Body Level\n", encoding="utf-8")
        (csv_dir / "pri_local_bodies.08Dec2026.csv").write_text(
            "Localbody Type Code,Localbody Type Name,Localbody Code,Localbody Version,Localbody Name (In English),Parent Localbody Code,State Code,State Name\n"
            "3,Gram Panchayat,881001,1,Sangareddy GP,0,28,Andhra Pradesh\n",
            encoding="utf-8",
        )
        (csv_dir / "villages.08Dec2026.csv").write_text(
            "District Code,District Name (In English),Sub-District Code,Village Code,Village Version,Village Name (In English),Village Category,State Code,State Name(In English)\n"
            "510,Guntur,5060,590111,1,Angalakuduru,Rural,28,Andhra Pradesh\n",
            encoding="utf-8",
        )
        (csv_dir / "gp_mapping.08Dec2026.csv").write_text(
            "Village Code,Local Body Code,State Code\n"
            "590111,881001,28\n",
            encoding="utf-8",
        )
        (csv_dir / "parliament_constituencies.08Dec2026.csv").write_text("State Code,State Name,Parliament Constituency Code,Parliament Constituency Name\n", encoding="utf-8")
        (csv_dir / "assembly_constituencies.08Dec2026.csv").write_text("State Code,State Name,Assembly Constituency Code,Assembly Constituency Name\n", encoding="utf-8")

        wards_csv = csv_dir / "urban_local_body_wards.08Dec2026.csv"
        wards_csv.write_text(
            "S.No.,Local Body Code,Local Body Name,Ward Code,Ward Number,Ward Name,State Code,State Name\n"
            "1,251001,Guntur Municipal Corporation,40001,1,Ward No. 1,28,Andhra Pradesh\n",
            encoding="utf-8",
        )

        self.geo_imp.import_india_lgd_csv_directory(csv_dir=csv_dir, target_village_state_code="36")
        self.geo_imp.import_india_lgd_multi_district_links(csv_dir=csv_dir)
        self.geo_imp.import_india_ulb_wards_csv(csv_path=wards_csv)
        ap_res = self.geo_imp.import_india_states_villages_and_pri(csv_dir=csv_dir, state_codes=["28"])
        self.assertEqual(ap_res["village_rows"], 1)
        self.assertEqual(ap_res["gp_links"], 1)

        # Genuine validated AGMARKNET record (unseeded yard -> NULL coords preserved) + seeded market sync
        val = validate_batch(
            [
                {
                    "Arrival_Date": "01/12/2026",
                    "State": "Telangana",
                    "District": "Nizamabad",
                    "Market": "Unknown Small Yard",
                    "Commodity": "Turmeric",
                    "Min_Price": 6000,
                    "Modal_Price": 6800,
                    "Max_Price": 7500,
                }
            ],
            source_dataset_id=DATA_GOV_RESOURCE_DAILY,
            source_name="data.gov.in AGMARKNET",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(val.accepted)
        self.geo_imp.sync_international_seed_and_markets()

        # GeoJSON boundary import (Natural Earth ADM0 + IND ADM2 enclosing Nizamabad seeded coords ~78.09, 18.67)
        b_imp = GeoBoundaryImporter(store=self.store)
        ne_adm0_p = Path(self.tmp.name) / "ne_adm0.geojson"
        ne_adm0_p.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"ISO_A2": "IN", "ADMIN": "India", "ADM0_A3": "IND"},
                            "geometry": {
                                "type": "Polygon",
                                "coordinates": [[[68.0, 6.0], [97.5, 6.0], [97.5, 37.5], [68.0, 37.5], [68.0, 6.0]]],
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        ind_adm2_p = Path(self.tmp.name) / "ind_adm2.geojson"
        ind_adm2_p.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"shapeName": "Nizamabad", "shapeID": "IND-ADM2-NZB"},
                            "geometry": {
                                "type": "Polygon",
                                "coordinates": [[[77.5, 18.2], [78.8, 18.2], [78.8, 19.2], [77.5, 19.2], [77.5, 18.2]]],
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        r1 = b_imp.import_natural_earth_adm0(ne_adm0_p)
        r2 = b_imp.import_natural_earth_adm0(ne_adm0_p)  # Idempotency check
        self.assertEqual(r1["inserted"], 1)
        self.assertEqual(r2["inserted"], 0)
        self.assertEqual(r2["updated"], 1)

        r3 = b_imp.import_geoboundaries_geojson(
            ind_adm2_p,
            country_iso2="IN",
            adm_level="ADM2",
            boundary_id="IND-ADM2-76128533",
            boundary_year="2021",
            license_name="ODbL 1.0",
            source_url="https://example.org/ind_adm2.geojson",
            match_admin_level_order=2,
        )
        self.assertEqual(r3["matched_admin_areas"], 1)

        sp = SpatialRelationshipService(store=self.store)
        sp_res = sp.sync_spatial_relationships()
        self.assertGreaterEqual(sp_res["point_in_polygon_matches"]["adm2"], 1)
        st_res = sp.refresh_country_coverage_stages()
        self.assertEqual(st_res["countries_with_valid_adm0"], 1)

        # Verify unseeded AGMARKNET market preserved NULL coordinates without fabrication
        with self.store._connect() as conn:
            unseeded_wx = conn.execute(
                "SELECT lat, lng, coordinate_status FROM weather_stations_geo WHERE LOWER(station_name) LIKE '%unknown small yard%'"
            ).fetchone()
            self.assertIsNotNone(unseeded_wx)
            self.assertIsNone(unseeded_wx["lat"])
            self.assertIsNone(unseeded_wx["lng"])
            self.assertEqual(unseeded_wx["coordinate_status"], "COORDINATES_UNAVAILABLE")

            # Verify DB integrity & FK check cleanly
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(len(conn.execute("PRAGMA foreign_key_check").fetchall()), 0)

        # Verify Phase 3C.11 paginated read-only API endpoints & default omission of polygon blobs
        b_meta = self.client.get("/geo/boundaries?country_iso2=IN&adm_level=ADM2").json()
        self.assertEqual(b_meta["total"], 1)
        self.assertNotIn("geometry", b_meta["items"][0])

        b_full = self.client.get("/geo/boundaries?country_iso2=IN&adm_level=ADM2&include_geometry=true").json()
        self.assertIn("geometry", b_full["items"][0])

        adm_b = self.client.get("/geo/administrative-units?country_iso2=IN&boundary_available=true").json()
        self.assertEqual(adm_b["items"][0]["area_id"], "IN_LGD_DT_533")

        stages_in = self.client.get("/geo/coverage-stages?country_iso2=IN").json()
        self.assertEqual(stages_in["items"][0]["highest_stage"], "SPATIALLY_LINKED")
        self.assertTrue(stages_in["items"][0]["stages"]["SETTLEMENTS_IMPORTED"])

        stages_zz = self.client.get("/geo/coverage-stages?country_iso2=AE").json()
        self.assertEqual(stages_zz["items"][0]["highest_stage"], "REGISTRY_ONLY")
        self.assertFalse(stages_zz["items"][0]["stages"]["GEOMETRY_VALIDATED"])

        sp_pip = self.client.get("/geo/spatial-links?geometry_verified=true&relationship_type=contained_in_polygon").json()
        self.assertGreaterEqual(sp_pip["total"], 1)


class Phase3C12ExplorerApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase3c12.db"
        self.repo = MarketRepository(db_path=self.db_path)
        self.store = GeoAndCropStore(db_path=self.db_path)
        self.geo_imp = GeoImportService(store=self.store, repository=self.repo)
        self.geo_imp.import_world_countries()
        self.geo_imp.import_admin_level_definitions()

        # Seed genuine official observation + unseeded market + US seeded location cleanly
        val = validate_batch(
            [
                {
                    "Arrival_Date": "01/12/2026",
                    "State": "Telangana",
                    "District": "Nizamabad",
                    "Market": "Bodhan Unseeded APMC",
                    "Commodity": "Turmeric",
                    "Min_Price": 6200,
                    "Modal_Price": 6900,
                    "Max_Price": 7400,
                }
            ],
            source_dataset_id=DATA_GOV_RESOURCE_DAILY,
            source_name="data.gov.in AGMARKNET",
            verification_status="verified_official",
            reference_date=REF_TODAY,
        )
        self.repo.upsert_observations(val.accepted)

        self.store.upsert_admin_areas_batch(
            [
                {
                    "area_id": "IN_LGD_ST_36",
                    "country_iso2": "IN",
                    "level_order": 1,
                    "level_code": "state_ut",
                    "official_name": "Telangana",
                    "local_code": "36",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                },
                {
                    "area_id": "IN_LGD_DT_533",
                    "country_iso2": "IN",
                    "level_order": 2,
                    "level_code": "district",
                    "parent_area_id": "IN_LGD_ST_36",
                    "official_name": "Nizamabad",
                    "local_code": "533",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                },
                {
                    "area_id": "IN_LGD_PRI_8801",
                    "country_iso2": "IN",
                    "level_order": 5,
                    "level_code": "gram_panchayat",
                    "parent_area_id": "IN_LGD_ST_36",
                    "official_name": "Bodhan GP",
                    "local_code": "8801",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                },
                {
                    "area_id": "IN_LGD_VIL_571001",
                    "country_iso2": "IN",
                    "level_order": 5,
                    "level_code": "village",
                    "parent_area_id": "IN_LGD_DT_533",
                    "official_name": "Bodhan Rural",
                    "local_code": "571001",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                },
            ],
            relationships=[
                {
                    "child_area_id": "IN_LGD_VIL_571001",
                    "parent_area_id": "IN_LGD_PRI_8801",
                    "relationship_type": "village_to_gram_panchayat",
                    "source_id": "india_lgd_08dec2026",
                    "verification_status": "VERIFIED",
                }
            ],
        )
        self.geo_imp.sync_international_seed_and_markets()

        from services.geo_boundary_importer import GeoBoundaryImporter

        b_imp = GeoBoundaryImporter(store=self.store)
        ind_adm2 = Path(self.tmp.name) / "ind_adm2.geojson"
        ind_adm2.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"shapeName": "Nizamabad", "shapeID": "IND-ADM2-NZB"},
                            "geometry": {
                                "type": "Polygon",
                                "coordinates": [[[77.5, 18.2], [78.8, 18.2], [78.8, 19.2], [77.5, 19.2], [77.5, 18.2]]],
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        b_imp.import_geoboundaries_geojson(
            ind_adm2,
            country_iso2="IN",
            adm_level="ADM2",
            boundary_id="IND-ADM2-76128533",
            boundary_year="2021",
            license_name="ODbL 1.0",
            source_url="https://example.org/ind_adm2.geojson",
            match_admin_level_order=2,
        )

        self.prev_repo = app_main.market_price_service.repository
        self.prev_store = app_main.geo_and_crop_store
        self.prev_geo_reg = app_main.global_geo_registry
        app_main.market_price_service.repository = self.repo
        app_main.geo_and_crop_store = self.store
        app_main.global_geo_registry = GlobalGeographyRegistry(repository=self.repo, store=self.store)
        self.client = TestClient(app_main.app)

    def tearDown(self) -> None:
        app_main.market_price_service.repository = self.prev_repo
        app_main.geo_and_crop_store = self.prev_store
        app_main.global_geo_registry = self.prev_geo_reg
        self.tmp.cleanup()

    def test_bbox_admin_levels_relationships_market_filters_and_observations(self) -> None:
        # 1. Valid bbox vs outside bbox vs invalid bbox 400
        inside = self.client.get("/geo/boundaries?country_iso2=IN&adm_level=ADM2&bbox=77.0,18.0,79.0,19.5").json()
        self.assertEqual(inside["total"], 1)
        outside = self.client.get("/geo/boundaries?country_iso2=IN&adm_level=ADM2&bbox=10.0,10.0,15.0,15.0").json()
        self.assertEqual(outside["total"], 0)
        bad_bbox = self.client.get("/geo/boundaries?bbox=90.0,20.0,10.0,30.0")
        self.assertEqual(bad_bbox.status_code, 400)

        # 2. Country-specific admin levels without forcing India hierarchy onto other countries
        lv_in = self.client.get("/geo/admin-levels?country_iso2=IN").json()
        lv_us = self.client.get("/geo/admin-levels?country_iso2=US").json()
        lv_ae = self.client.get("/geo/admin-levels?country_iso2=AE").json()
        self.assertIn("village", [x["level_code"] for x in lv_in["available_admin_levels"]])
        self.assertNotIn("village", [x["level_code"] for x in lv_us["available_admin_levels"]])
        self.assertIn("county", [x["level_code"] for x in lv_us["available_admin_levels"]])
        self.assertEqual(lv_ae["available_admin_levels"], [])

        # 3. Area cross-hierarchy relationships (village -> gram panchayat)
        rels = self.client.get("/geo/area-relationships?area_id=IN_LGD_VIL_571001").json()
        self.assertEqual(rels["parent_relationships"][0]["relationship_type"], "village_to_gram_panchayat")

        # 4. Market filtering by crop, has_coordinates, and missing-coord preservation
        mkt_crop = self.client.get("/geo/markets?country_iso2=IN&crop_id=turmeric&has_coordinates=false").json()
        self.assertEqual(mkt_crop["total"], 1)
        self.assertIsNone(mkt_crop["items"][0]["lat"])
        mkt_us = self.client.get("/geo/markets?country_iso2=US&has_coordinates=true").json()
        self.assertGreater(mkt_us["total"], 0)

        # 5. Verified observations endpoint returns genuine provenance & honest empty on US
        obs_in = self.client.get("/market/observations?crop_id=turmeric&district=Nizamabad").json()
        self.assertEqual(obs_in["total"], 1)
        self.assertEqual(obs_in["items"][0]["data_classification"], "LIVE_MARKET_PRICE")
        self.assertFalse(obs_in["items"][0]["is_synthetic"])
        obs_empty = self.client.get("/market/observations?state=Iowa&crop_id=turmeric").json()
        self.assertEqual(obs_empty["total"], 0)


class Milestone1CoverageJsonNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = MarketRepository(db_path=Path(self.tmp.name) / "cov_norm.db")
        self.orig_price_svc = app_main.market_price_service
        app_main.market_price_service = MarketPriceService(repository=self.repo)
        self.client = TestClient(app_main.app)

    def tearDown(self):
        app_main.market_price_service = self.orig_price_svc
        self.tmp.cleanup()

    def test_normalize_date_completeness_entries_variants(self):
        obj_raw = json.dumps({"source_id": "global_ec_agrifood_cereal_prices", "status": "completed", "fetched": 100})
        self.assertEqual(
            _normalize_date_completeness_entries(obj_raw),
            [{"source_id": "global_ec_agrifood_cereal_prices", "status": "completed", "fetched": 100}],
        )

        list_raw = json.dumps([
            {"date": "2026-12-10", "status": "complete", "fetched": 12},
            "ignored-scalar",
            None,
            {},
            {"date": "2026-12-11", "status": "partial", "fetched": 3},
        ])
        self.assertEqual(
            _normalize_date_completeness_entries(list_raw),
            [
                {"date": "2026-12-10", "status": "complete", "fetched": 12},
                {"date": "2026-12-11", "status": "partial", "fetched": 3},
            ],
        )

        for empty_or_invalid in (None, "", "   ", "null", "[]", "{}", '"text"', "123", "{malformed-json"):
            self.assertEqual(_normalize_date_completeness_entries(empty_or_invalid), [])

    def test_market_coverage_handles_mixed_object_list_null_and_malformed_json(self):
        with self.repo._connect() as conn:
            # 0. At least one verified observation on 2026-12-10 so availability_check inspects date_status_map
            conn.execute(
                """
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                    price_unit, source_dataset_id, source_name, ingested_at, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "2026-12-10",
                    "Uttar Pradesh",
                    "Lucknow",
                    "Banthara APMC",
                    "Wheat",
                    "Dara",
                    "FAQ",
                    "wheat",
                    "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                    2400.0,
                    2550.0,
                    2500.0,
                    "INR/quintal",
                    DATA_GOV_RESOURCE_HISTORICAL,
                    "AGMARKNET Historical",
                    "2026-12-18T00:00:00Z",
                    "verified_official",
                ),
            )
            # 1. Valid JSON object representing external ingestion summary (dict, status='completed', no 'date')
            conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, finished_at, status,
                    fetched_count, accepted_count, rejected_count, duplicate_count, quarantined_count,
                    inserted_count, updated_count, date_from, date_to, window_complete, date_completeness_json, ordering_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "global_ec_agrifood_cereal_prices",
                    "EC Agri-Food",
                    "2026-12-18T00:00:00Z",
                    "2026-12-18T00:01:00Z",
                    "completed",
                    2313,
                    2312,
                    1,
                    43,
                    0,
                    2269,
                    0,
                    "2026-01-01",
                    "2026-12-13",
                    0,
                    json.dumps({"source_id": "global_ec_agrifood_cereal_prices", "run_id": 17, "status": "completed", "fetched": 2313}),
                    "external",
                ),
            )
            # 2. Valid JSON object representing a single complete market date window
            conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, status,
                    fetched_count, window_complete, date_completeness_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    DATA_GOV_RESOURCE_HISTORICAL,
                    "AGMARKNET Historical",
                    "2026-12-18T00:02:00Z",
                    "success",
                    42,
                    1,
                    json.dumps({"date": "2026-12-09", "status": "complete", "fetched": 42}),
                ),
            )
            # 3. Valid JSON list of market date windows (partial + failed)
            conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, status,
                    fetched_count, window_complete, date_completeness_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    DATA_GOV_RESOURCE_HISTORICAL,
                    "AGMARKNET Historical",
                    "2026-12-18T00:03:00Z",
                    "partial",
                    15,
                    0,
                    json.dumps([
                        {"date": "2026-12-08", "status": "partial", "fetched": 15},
                        {"date": "2026-12-07", "status": "failed", "fetched": 0},
                    ]),
                ),
            )
            # 4. Valid JSON object missing completeness status (must not invent status='partial'/'complete')
            conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, status,
                    fetched_count, window_complete, date_completeness_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    DATA_GOV_RESOURCE_HISTORICAL,
                    "AGMARKNET Legacy",
                    "2026-12-18T00:04:00Z",
                    "success",
                    0,
                    0,
                    json.dumps({"date": "2026-12-06", "note": "legacy metadata without status"}),
                ),
            )
            # 5. NULL, empty, and malformed JSON runs
            for bad_raw in (None, "", "null", "{not valid json"):
                conn.execute(
                    """
                    INSERT INTO ingestion_runs (
                        source_dataset_id, source_name, started_at, status,
                        fetched_count, window_complete, date_completeness_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        DATA_GOV_RESOURCE_HISTORICAL,
                        "AGMARKNET Historical",
                        "2026-12-18T00:05:00Z",
                        "success",
                        0,
                        0,
                        bad_raw,
                    ),
                )

        resp = self.client.get("/market/coverage")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        dw = data["date_window_completeness"]

        self.assertEqual(data["audit_counts"]["total_ingestion_runs"], 8)
        self.assertEqual(dw["complete_windows_count"], 1)
        self.assertEqual(dw["incomplete_windows_count"], 2)  # external summary + partial list entry
        self.assertEqual(dw["failed_windows_count"], 1)
        self.assertEqual(len(dw["windows"]), 5)  # 1 external dict + 1 single-date dict + 2 list dicts + 1 statusless dict

        # Preserves historical metadata cleanly without inventing date statuses
        # 2026-12-09 complete (from JSON dict), 2026-12-08 partial (from JSON list) + 2026-12-10 observed without window,
        # 2026-12-07 failed (from JSON list), and 2026-12-06 statusless metadata is NOT invented.
        self.assertEqual(dw["complete_dates_count"], 1)
        self.assertEqual(dw["partial_dates_count"], 2)
        self.assertEqual(dw["failed_dates_count"], 1)
        self.assertTrue(any(w.get("source_id") == "global_ec_agrifood_cereal_prices" for w in dw["windows"]))
        statusless_win = next(w for w in dw["windows"] if w.get("date") == "2026-12-06")
        self.assertNotIn("status", statusless_win)

        # check_date against JSON-object complete window and statusless window
        cov_obj_date = self.client.get("/market/coverage", params={"check_date": "2026-12-09"})
        self.assertEqual(cov_obj_date.status_code, 200)
        self.assertEqual(cov_obj_date.json()["availability_check"]["availability_status"], "DATE_COLLECTED_COMMODITY_UNAVAILABLE")

        cov_no_status = self.client.get("/market/coverage", params={"check_date": "2026-12-06"})
        self.assertEqual(cov_no_status.status_code, 200)
        self.assertEqual(cov_no_status.json()["availability_check"]["availability_status"], "DATE_NOT_COLLECTED")


if __name__ == "__main__":
    unittest.main()
