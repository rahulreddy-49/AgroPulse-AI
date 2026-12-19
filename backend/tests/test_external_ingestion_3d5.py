"""Phase 3D.5 deterministic offline reliability, truncation, retry, and provenance tests."""

from __future__ import annotations

import contextlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx
from fastapi.testclient import TestClient

import main as app_main
from services.external_adapters import (
    EC_CEREAL_SOURCE_ID,
    EcAgriFoodCerealAdapter,
    NASA_POWER_SOURCE_ID,
    NasaPowerClimateAdapter,
    WB_PINK_SHEET_SOURCE_ID,
    WorldBankPinkSheetAdapter,
)
from services.external_adapters.base import NON_RETRYABLE_STATUS_CODES, fetch_bytes_with_backoff
from services.external_data_repository import (
    ExternalDataRepository,
    NASA_DATA_REPRESENTATION,
    NASA_MEASUREMENT_TYPE,
    NASA_OBSERVATION_METHOD,
)
from tests.test_external_ingestion_3d2 import _build_minimal_pink_sheet_xlsx, _create_base_tables


class Phase3D5ReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test_phase3d5.db")
        _create_base_tables(self.db_path)
        self.repo = ExternalDataRepository(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    # Section 2: NASA POWER Provenance & Validation
    # ------------------------------------------------------------------
    def test_nasa_gridded_vs_unavailable_measurement_provenance(self) -> None:
        def nasa_ok(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "header": {"fill_value": -999.0},
                    "parameters": {"T2M": {"units": "C"}},
                    "properties": {"parameter": {"T2M": {"20261115": 23.4}}},
                },
            )

        adapter = NasaPowerClimateAdapter(repository=self.repo, transport=httpx.MockTransport(nasa_ok))
        res = adapter.ingest_markets(
            market_ids=["india_maharashtra_nagpur_kalamna"],
            start_date="2026-11-15",
            end_date="2026-11-15",
            parameters=["T2M"],
        )
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["provenance"]["measurement_type"], NASA_MEASUREMENT_TYPE)
        self.assertIs(res["provenance"]["is_direct_station_measurement"], False)

        # Seed a non-NASA row missing provenance strings to confirm API keeps them UNAVAILABLE
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute(
                """
                INSERT INTO weather_daily_observations (
                    source_id, market_id, latitude, longitude, observation_date,
                    parameter_name, value, unit, coordinate_provenance,
                    measurement_type, data_representation, observation_method,
                    is_direct_station_measurement, payload_id, payload_sha256,
                    fetch_timestamp, source_url, validation_status
                ) VALUES (
                    'unverified_weather_source', 'india_maharashtra_nagpur_kalamna',
                    21.1458, 79.0882, '2026-11-14', 'T2M', 21.0, 'C', 'UNAVAILABLE',
                    '', '', '', 0, NULL, 'sha_unverified', '2026-12-01T00:00:00Z',
                    'https://example.invalid/weather', 'VALIDATED'
                )
                """
            )

        prev_repo = app_main.external_data_repository
        try:
            app_main.external_data_repository = self.repo
            client = TestClient(app_main.app)
            resp = client.get("/external/weather/daily")
            self.assertEqual(resp.status_code, 200)
            payload = resp.json()
            self.assertEqual(payload["total"], 2)
            by_source = {item["source_id"]: item for item in payload["items"]}

            nasa_item = by_source[NASA_POWER_SOURCE_ID]
            self.assertEqual(nasa_item["measurement_type"], NASA_MEASUREMENT_TYPE)
            self.assertEqual(nasa_item["data_representation"], NASA_DATA_REPRESENTATION)
            self.assertEqual(nasa_item["observation_method"], NASA_OBSERVATION_METHOD)
            self.assertIs(nasa_item["is_direct_station_measurement"], False)
            self.assertNotIn("station_id", nasa_item)

            unknown_item = by_source["unverified_weather_source"]
            self.assertEqual(unknown_item["measurement_type"], "UNAVAILABLE")
            self.assertEqual(unknown_item["data_representation"], "UNAVAILABLE")
            self.assertEqual(unknown_item["observation_method"], "UNAVAILABLE")
            self.assertIs(unknown_item["is_direct_station_measurement"], False)
        finally:
            app_main.external_data_repository = prev_repo

    # ------------------------------------------------------------------
    # Section 3: World Bank Pink Sheet Truncation & Watermark Safety
    # ------------------------------------------------------------------
    def test_world_bank_truncation_resume_unmapped_and_failure_recovery(self) -> None:
        xlsx_bytes = _build_minimal_pink_sheet_xlsx()
        xlsx_path = Path(self.tmp.name) / "wb_fixture.xlsx"
        xlsx_path.write_bytes(xlsx_bytes)

        adapter = WorldBankPinkSheetAdapter(repository=self.repo)

        # Invalid max_rows <= 0 rejected loudly
        for bad_max in (0, -3, True):
            with self.assertRaises(ValueError):
                adapter.ingest(local_xlsx_path=str(xlsx_path), max_rows=bad_max)  # type: ignore[arg-type]

        # 1) Deliberately truncated import (max_rows=3 out of 5 valid cells in 2025-01..2025-02)
        trunc_res = adapter.ingest(
            local_xlsx_path=str(xlsx_path),
            date_from="2025-01",
            date_to="2025-12",
            max_rows=3,
        )
        self.assertEqual(trunc_res["status"], "partial")
        self.assertEqual(trunc_res["outcome_classification"], "partial")
        self.assertIs(trunc_res["is_truncated"], True)
        self.assertEqual(trunc_res["validated"], 3)
        self.assertEqual(trunc_res["inserted"], 3)
        self.assertIs(trunc_res["watermark_advanced"], False)
        self.assertEqual(trunc_res["ingested_period_span"], "2025-01..2025-01")

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            wm = conn.execute(
                "SELECT * FROM source_watermarks WHERE source_id = ?",
                (WB_PINK_SHEET_SOURCE_ID,),
            ).fetchall()
            self.assertEqual(wm, [])
            part = conn.execute(
                "SELECT status, watermark_advanced FROM ingestion_partition_outcomes WHERE run_id = ?",
                (trunc_res["run_id"],),
            ).fetchone()
            self.assertEqual(part[0], "partial_truncated")
            self.assertEqual(part[1], 0)

        # 2) Re-run complete import after truncated run -> duplicates=3, newly inserted=2, watermark advances
        full_res = adapter.ingest(
            local_xlsx_path=str(xlsx_path),
            date_from="2025-01",
            date_to="2025-12",
        )
        self.assertEqual(full_res["status"], "completed")
        self.assertEqual(full_res["outcome_classification"], "success")
        self.assertIs(full_res["is_truncated"], False)
        self.assertEqual(full_res["validated"], 5)
        self.assertEqual(full_res["inserted"], 2)
        self.assertEqual(full_res["duplicates"], 3)
        self.assertIs(full_res["watermark_advanced"], True)
        self.assertEqual(full_res["missing_cells_skipped"], 1)
        self.assertEqual(full_res["ingested_period_span"], "2025-01..2025-02")

        # 3a) max_rows=5 on 2025-01..2025-02 stops before 2025M02's 2 remaining invalid cells -> accurately partial!
        partial_before_invalid = adapter.ingest(
            local_xlsx_path=str(xlsx_path),
            date_from="2025-01",
            date_to="2025-12",
            max_rows=5,
        )
        self.assertEqual(partial_before_invalid["status"], "partial")
        self.assertIs(partial_before_invalid["is_truncated"], True)
        self.assertEqual(partial_before_invalid["rejected"], 0)
        self.assertIs(partial_before_invalid["watermark_advanced"], False)

        # 3b) Exact-boundary max_rows=3 on 2025-01..2025-01 (exactly 3 valid cells, zero unprocessed cells) -> complete!
        exact_res = adapter.ingest(
            local_xlsx_path=str(xlsx_path),
            date_from="2025-01",
            date_to="2025-01",
            max_rows=3,
        )
        self.assertEqual(exact_res["status"], "completed")
        self.assertIs(exact_res["is_truncated"], False)
        self.assertEqual(exact_res["duplicates"], 3)
        self.assertIs(exact_res["watermark_advanced"], True)

        # 4) Verify unmapped derivative visibility & currency/unit separation via API
        prev_repo = app_main.external_data_repository
        try:
            app_main.external_data_repository = self.repo
            client = TestClient(app_main.app)
            unmapped_resp = client.get(
                "/external/benchmarks",
                params={"source_id": WB_PINK_SHEET_SOURCE_ID, "mapping_status": "UNMAPPED_SOURCE_PRODUCT"},
            )
            self.assertEqual(unmapped_resp.status_code, 200)
            unmapped_items = unmapped_resp.json()["items"]
            self.assertEqual(len(unmapped_items), 2)
            names = {i["original_product_name"]: i for i in unmapped_items}
            self.assertEqual(names["Soybean oil"]["measurement_unit"], "USD/mt")
            self.assertEqual(names["Sugar, world"]["measurement_unit"], "USD/kg")
            self.assertIsNone(names["Soybean oil"]["canonical_crop_id"])
            self.assertIsNone(names["Sugar, world"]["canonical_crop_id"])
        finally:
            app_main.external_data_repository = prev_repo

    def test_world_bank_failure_during_import_and_recovery(self) -> None:
        fresh_db = str(Path(self.tmp.name) / "wb_failure.db")
        _create_base_tables(fresh_db)
        fresh_repo = ExternalDataRepository(db_path=fresh_db)
        adapter = WorldBankPinkSheetAdapter(repository=fresh_repo)

        # Corrupt XLSX raises without corrupting watermarks/benchmarks
        bad_xlsx = Path(self.tmp.name) / "corrupt.xlsx"
        bad_xlsx.write_bytes(b"NOT_A_VALID_XLSX_ARCHIVE")
        with self.assertRaises(Exception):
            adapter.ingest(local_xlsx_path=str(bad_xlsx), date_from="2025-01")

        # Mid-commit SQLite failure rolls back partition atomically and leaves no watermark
        good_xlsx = Path(self.tmp.name) / "good.xlsx"
        good_xlsx.write_bytes(_build_minimal_pink_sheet_xlsx())
        with patch.object(fresh_repo, "_insert_benchmarks_on_conn", side_effect=RuntimeError("Simulated DB crash")):
            with self.assertRaises(RuntimeError):
                adapter.ingest(local_xlsx_path=str(good_xlsx), date_from="2025-01")

        with contextlib.closing(sqlite3.connect(fresh_db)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM international_commodity_benchmarks").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_watermarks").fetchone()[0], 0)
            failed_runs = conn.execute("SELECT COUNT(*) FROM ingestion_runs WHERE status = 'failed'").fetchone()[0]
            self.assertEqual(failed_runs, 2)

        # Clean recovery run inserts all 5 records and advances watermark cleanly
        rec_res = adapter.ingest(local_xlsx_path=str(good_xlsx), date_from="2025-01", date_to="2025-12")
        self.assertEqual(rec_res["status"], "completed")
        self.assertEqual(rec_res["inserted"], 5)
        self.assertIs(rec_res["watermark_advanced"], True)

    # ------------------------------------------------------------------
    # Section 4: Shared HTTP Retry, Timeout, Fail-Fast & Partition Recovery
    # ------------------------------------------------------------------
    def test_http_retry_timeout_exhausted_and_non_retryable_fail_fast(self) -> None:
        with patch("services.external_adapters.base.time.sleep", return_value=None):
            # 1) HTTP 200 immediate success
            r200 = fetch_bytes_with_backoff(
                "https://example.invalid/ok",
                transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=b"[]")),
            )
            self.assertTrue(r200.ok)
            self.assertEqual(r200.attempts, 1)

            # 2) Transient 5xx followed by 200
            cnt_502 = 0

            def h502(_r: httpx.Request) -> httpx.Response:
                nonlocal cnt_502
                cnt_502 += 1
                return httpx.Response(502, text="Bad Gateway") if cnt_502 < 2 else httpx.Response(200, content=b"[]")

            r502 = fetch_bytes_with_backoff("https://example.invalid/502", transport=httpx.MockTransport(h502))
            self.assertTrue(r502.ok)
            self.assertEqual(r502.attempts, 2)

            # 3) Timeout followed by 200
            cnt_to = 0

            def h_timeout(req: httpx.Request) -> httpx.Response:
                nonlocal cnt_to
                cnt_to += 1
                if cnt_to == 1:
                    raise httpx.ReadTimeout("timed out", request=req)
                return httpx.Response(200, content=b"[]")

            r_to = fetch_bytes_with_backoff("https://example.invalid/timeout", transport=httpx.MockTransport(h_timeout))
            self.assertTrue(r_to.ok)
            self.assertEqual(r_to.attempts, 2)

            # 4) Exhausted 503 retries
            r503 = fetch_bytes_with_backoff(
                "https://example.invalid/503",
                max_retries=2,
                transport=httpx.MockTransport(lambda _r: httpx.Response(503, text="Still Down")),
            )
            self.assertFalse(r503.ok)
            self.assertEqual(r503.attempts, 3)
            self.assertEqual(r503.status_code, 503)

            # 5) All non-retryable codes fail fast in 1 attempt + redact secrets
            for code in sorted(NON_RETRYABLE_STATUS_CODES):
                calls = 0

                def h_non_retry(_r: httpx.Request, sc: int = code) -> httpx.Response:
                    nonlocal calls
                    calls += 1
                    return httpx.Response(sc, text=f"Error?api_key=TOPSECRET_{sc} Bearer tok_{sc}")

                res_nr = fetch_bytes_with_backoff(
                    f"https://example.invalid/{code}",
                    transport=httpx.MockTransport(h_non_retry),
                )
                self.assertFalse(res_nr.ok)
                self.assertEqual(calls, 1, f"HTTP {code} should never retry")
                self.assertEqual(res_nr.attempts, 1)
                self.assertNotIn(f"TOPSECRET_{code}", res_nr.error_message or "")
                self.assertNotIn(f"tok_{code}", res_nr.error_message or "")
                self.assertIn("[REDACTED]", res_nr.error_message or "")

    def test_malformed_payloads_and_multi_partition_status_semantics(self) -> None:
        def ec_multi(req: httpx.Request) -> httpx.Response:
            state = req.url.params.get("memberStateCodes")
            if state == "FR":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "memberStateCode": "FR",
                            "beginDate": "12/01/2026",
                            "endDate": "18/01/2026",
                            "price": "€210,15",
                            "unit": "TONNES",
                            "weekNumber": 3,
                            "productName": "Milling wheat",
                            "marketName": "Rouen",
                            "stageName": "Delivered",
                        }
                    ],
                )
            if state == "DE":
                return httpx.Response(200, text="{malformed-json")
            if state == "IT":
                return httpx.Response(200, json={"unexpected": "object_not_list"})
            return httpx.Response(403, text="Forbidden")

        adapter = EcAgriFoodCerealAdapter(repository=self.repo, transport=httpx.MockTransport(ec_multi))
        res = adapter.ingest(member_state_codes=["FR", "DE", "IT", "ES"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["outcome_classification"], "partial")
        self.assertEqual(res["countries_succeeded"], 1)
        self.assertEqual(res["countries_failed"], 3)

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            wms = {r[0]: r[1] for r in conn.execute("SELECT partition_key, last_completed_date FROM source_watermarks").fetchall()}
            self.assertEqual(wms, {"member_state:FR": "2026-01-18"})

        # All-fail run returns 'failed' and advances zero watermarks
        res_all_fail = adapter.ingest(member_state_codes=["DE", "IT"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res_all_fail["status"], "failed")
        self.assertEqual(res_all_fail["outcome_classification"], "failed")

    # ------------------------------------------------------------------
    # Section 5: EC Agri-Food Regression Tests
    # ------------------------------------------------------------------
    def test_ec_regression_decimal_comma_eur_tonne_mapping_stages_and_bounds(self) -> None:
        payload = [
            {
                "memberStateCode": "FR",
                "beginDate": "19/01/2026",
                "endDate": "25/01/2026",
                "price": "1 234,56 €",
                "unit": "TONNES",
                "weekNumber": 4,
                "productName": "Milling wheat",
                "marketName": "Rouen",
                "stageName": "Free On Board - Incoterm",
            },
            {
                "memberStateCode": "FR",
                "beginDate": "19/01/2026",
                "endDate": "25/01/2026",
                "price": "€219,40",
                "unit": "TONNES",
                "weekNumber": 4,
                "productName": "Feed maize",
                "marketName": "Bordeaux",
                "stageName": "Rendu Port - Delivered",
            },
            {
                "memberStateCode": "FR",
                "beginDate": "19/01/2026",
                "endDate": "25/01/2026",
                "price": "€310,00",
                "unit": "TONNES",
                "weekNumber": 4,
                "productName": "Durum wheat",
                "marketName": "Port-La-Nouvelle",
                "stageName": "Rendu Port - Delivered",
            },
            {
                "memberStateCode": "FR",
                "beginDate": "19/01/2026",
                "endDate": "25/01/2026",
                "price": "0",
                "unit": "TONNES",
                "weekNumber": 4,
                "productName": "Oats",
                "marketName": "Rouen",
                "stageName": "Ex-Works",
            },
            "not_a_dict_entry",
        ]

        adapter = EcAgriFoodCerealAdapter(
            repository=self.repo,
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=payload)),
        )

        for bad_bound in (0, -1, True):
            with self.assertRaises(ValueError):
                adapter.ingest(member_state_codes=["FR"], max_records_per_country=bad_bound)  # type: ignore[arg-type]

        # Truncated single-country run MUST return run-level status='partial' and skip watermark
        res_trunc = adapter.ingest(member_state_codes=["FR"], max_records_per_country=1)
        self.assertEqual(res_trunc["status"], "partial")
        self.assertEqual(res_trunc["outcome_classification"], "partial")
        self.assertIs(res_trunc["countries"][0]["is_truncated"], True)
        self.assertIs(res_trunc["countries"][0]["watermark_advanced"], False)

        # Full run processes all 5 elements -> 3 valid benchmarks (EUR/tonne), 2 rejected
        res_full = adapter.ingest(member_state_codes=["FR"], max_records_per_country=100)
        self.assertEqual(res_full["status"], "completed")
        self.assertEqual(res_full["validated"], 3)
        self.assertEqual(res_full["inserted"], 2)  # 1 already inserted in truncated pass
        self.assertEqual(res_full["duplicates"], 1)
        self.assertEqual(res_full["rejected"], 2)

        q = self.repo.query_international_benchmarks(source_id=EC_CEREAL_SOURCE_ID, limit=10)
        for item in q["items"]:
            self.assertEqual(item["currency"], "EUR")
            self.assertEqual(item["measurement_unit"], "EUR/tonne")
            self.assertNotIn("INR", item["measurement_unit"])

        # AGMARKNET isolation preserved untouched
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
