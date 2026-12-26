"""Deterministic unit and integration tests for Phase 3D.2 external data ingestion."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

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
from services.external_data_repository import ExternalDataRepository


def _create_base_tables(db_path: str) -> None:
    """Create minimal shared prerequisite tables (agricultural_markets, ingestion_runs, market_observations)."""
    with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ingestion_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_dataset_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL,
                fetched_count INTEGER NOT NULL DEFAULT 0,
                accepted_count INTEGER NOT NULL DEFAULT 0,
                inserted_count INTEGER NOT NULL DEFAULT 0,
                updated_count INTEGER NOT NULL DEFAULT 0,
                rejected_count INTEGER NOT NULL DEFAULT 0,
                duplicate_count INTEGER NOT NULL DEFAULT 0,
                quarantined_count INTEGER NOT NULL DEFAULT 0,
                date_from TEXT,
                date_to TEXT,
                window_complete INTEGER NOT NULL DEFAULT 0,
                date_completeness_json TEXT,
                ordering_mode TEXT NOT NULL DEFAULT '',
                error_message TEXT
            );

            CREATE TABLE IF NOT EXISTS agricultural_markets (
                market_id TEXT PRIMARY KEY,
                country_iso2 TEXT NOT NULL,
                admin_level_1 TEXT NOT NULL,
                admin_level_2 TEXT NOT NULL,
                market_name TEXT NOT NULL,
                lat REAL,
                lng REAL,
                coordinate_granularity TEXT NOT NULL,
                observation_count INTEGER NOT NULL DEFAULT 0,
                is_seed INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_crop_id TEXT,
                commodity_source_name TEXT NOT NULL,
                state_name TEXT NOT NULL,
                district_name TEXT NOT NULL,
                market_name TEXT NOT NULL,
                arrival_date TEXT NOT NULL,
                modal_price REAL NOT NULL,
                source_dataset_id TEXT NOT NULL
            );

            INSERT INTO agricultural_markets (
                market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                lat, lng, coordinate_granularity, observation_count, is_seed
            ) VALUES
                ('india_maharashtra_nagpur_kalamna', 'IN', 'Maharashtra', 'Nagpur', 'Kalamna Market Yard', 21.1458, 79.0882, 'district_centroid', 38, 0),
                ('india_telangana_unmapped_no_coords', 'IN', 'Telangana', 'Unknown', 'No Coords Mandi', NULL, NULL, 'none', 4, 0);

            INSERT INTO market_observations (
                canonical_crop_id, commodity_source_name, state_name, district_name,
                market_name, arrival_date, modal_price, source_dataset_id
            ) VALUES ('wheat', 'Wheat', 'Maharashtra', 'Nagpur', 'Kalamna Market Yard', '2026-01-10', 2650.0, 'agmarknet');
            """
        )


def _col_num_to_letters(idx: int) -> str:
    res = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res = chr(65 + rem) + res
    return res


def _build_minimal_pink_sheet_xlsx() -> bytes:
    """Construct an in-memory .xlsx matching the World Bank Monthly Prices sheet layout."""
    shared_strings: list[str] = []
    ss_index: dict[str, int] = {}

    def intern(val: str) -> int:
        if val not in ss_index:
            ss_index[val] = len(shared_strings)
            shared_strings.append(val)
        return ss_index[val]

    grid: dict[int, dict[int, tuple[str, str]]] = {
        5: {
            1: ("s", str(intern("Period"))),
            2: ("s", str(intern("Wheat, US SRW"))),
            3: ("s", str(intern("Rice, Thai 5% "))),
            4: ("s", str(intern("Soybean oil"))),
            5: ("s", str(intern("Sugar, world"))),
            6: ("s", str(intern("Crude oil, average"))),
        },
        6: {
            1: ("s", str(intern("Unit"))),
            2: ("s", str(intern("($/mt)"))),
            3: ("s", str(intern("($/mt)"))),
            4: ("s", str(intern("($/mt)"))),
            5: ("s", str(intern("($/kg)"))),
            6: ("s", str(intern("($/bbl)"))),
        },
        7: {
            1: ("s", str(intern("1960M01"))),
            2: ("n", "62.4"),
            3: ("s", str(intern("…"))),
            4: ("n", "180.0"),
            5: ("n", "0.08"),
            6: ("n", "1.63"),
        },
        8: {
            1: ("s", str(intern("2025M01"))),
            2: ("n", "245.1"),
            3: ("s", str(intern("…"))),  # Missing value must NOT become 0.0
            4: ("n", "1050.5"),
            5: ("n", "0.42"),
            6: ("n", "78.2"),
        },
        9: {
            1: ("s", str(intern("2025M02"))),
            2: ("n", "251.3"),
            3: ("n", "485.0"),
            4: ("s", str(intern("invalid_text"))),  # Rejected cleanly
            5: ("n", "-0.10"),  # Negative rejected cleanly
            6: ("n", "76.1"),
        },
    }

    row_xml_parts: list[str] = []
    for r_idx in sorted(grid.keys()):
        cell_xml = []
        for c_idx in sorted(grid[r_idx].keys()):
            ctype, val = grid[r_idx][c_idx]
            ref = f"{_col_num_to_letters(c_idx)}{r_idx}"
            if ctype == "s":
                cell_xml.append(f'<c r="{ref}" t="s"><v>{escape(val)}</v></c>')
            else:
                cell_xml.append(f'<c r="{ref}"><v>{escape(val)}</v></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cell_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'
    )
    ss_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">'
        + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared_strings)
        + "</sst>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Monthly Prices" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/sharedStrings.xml", ss_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


class Phase3D2ExternalAdaptersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test_phase3d2.db")
        _create_base_tables(self.db_path)
        self.repo = ExternalDataRepository(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_ec_cereal_parsing_stage_separation_unmapped_rejection_and_idempotency(self) -> None:
        sample_payload = [
            {
                "memberStateCode": "FR",
                "memberStateName": "France",
                "beginDate": "12/01/2026",
                "endDate": "18/01/2026",
                "price": "€211,15",
                "unit": "TONNES",
                "weekNumber": 3,
                "productName": "Breadmaking common wheat",
                "marketName": "Rouen",
                "stageName": "Rendu Port - Delivered",
                "referencePeriod": "18/01/2026",
            },
            {
                "memberStateCode": "FR",
                "memberStateName": "France",
                "beginDate": "12/01/2026",
                "endDate": "18/01/2026",
                "price": "€1.205,50",
                "unit": "TONNES",
                "weekNumber": 3,
                "productName": "Breadmaking common wheat",
                "marketName": "Rouen",
                "stageName": "Free On Board - Incoterm",
                "referencePeriod": "18/01/2026",
            },
            {
                "memberStateCode": "FR",
                "memberStateName": "France",
                "beginDate": "12/01/2026",
                "endDate": "18/01/2026",
                "price": "€305,58",
                "unit": "TONNES",
                "weekNumber": 3,
                "productName": "Durum wheat",
                "marketName": "La Pallice",
                "stageName": "Rendu Port - Delivered",
                "referencePeriod": "18/01/2026",
            },
            {
                "memberStateCode": "FR",
                "memberStateName": "France",
                "beginDate": "12/01/2026",
                "endDate": "18/01/2026",
                "price": "N/A",
                "unit": "TONNES",
                "weekNumber": 3,
                "productName": "Feed barley",
                "marketName": "Rouen",
                "stageName": "Rendu Port - Delivered",
                "referencePeriod": "18/01/2026",
            },
        ]

        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, json=sample_payload, headers={"content-type": "application/json"})
        )
        adapter = EcAgriFoodCerealAdapter(repository=self.repo, transport=transport)

        res1 = adapter.ingest(member_state_codes=["FR"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res1["status"], "completed")
        self.assertEqual(res1["fetched"], 4)
        self.assertEqual(res1["validated"], 3)
        self.assertEqual(res1["inserted"], 3)
        self.assertEqual(res1["rejected"], 1)
        self.assertEqual(res1["unmapped_observations"], 1)

        # Verify distinct stages kept separate, EUR/tonne unit, decimal comma math, Durum unmapped
        q = self.repo.query_international_benchmarks(source_id=EC_CEREAL_SOURCE_ID, limit=10)
        self.assertEqual(q["total"], 3)
        stages = {item["price_stage"]: item for item in q["items"] if item["original_product_name"] == "Breadmaking common wheat"}
        self.assertEqual(len(stages), 2)
        self.assertAlmostEqual(stages["Rendu Port - Delivered"]["price_value"], 211.15)
        self.assertAlmostEqual(stages["Free On Board - Incoterm"]["price_value"], 1205.50)
        self.assertEqual(stages["Rendu Port - Delivered"]["currency"], "EUR")
        self.assertEqual(stages["Rendu Port - Delivered"]["measurement_unit"], "EUR/tonne")
        self.assertEqual(stages["Rendu Port - Delivered"]["canonical_crop_id"], "wheat")

        durum = [item for item in q["items"] if item["original_product_name"] == "Durum wheat"][0]
        self.assertIsNone(durum["canonical_crop_id"])
        self.assertEqual(durum["mapping_status"], "UNMAPPED_SOURCE_PRODUCT")

        # Verify rejected row & payload provenance & AGMARKNET isolation
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rej = conn.execute("SELECT * FROM external_rejected_records WHERE source_id = ?", (EC_CEREAL_SOURCE_ID,)).fetchall()
            self.assertEqual(len(rej), 1)
            self.assertIn("invalid_or_missing_price", rej[0]["reason"])
            agm_count = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            self.assertEqual(agm_count, 1)

        # Re-run exact payload -> zero new rows inserted
        res2 = adapter.ingest(member_state_codes=["FR"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res2["inserted"], 0)
        self.assertEqual(res2["duplicates"], 3)

    def test_ec_429_does_not_retry_and_503_retries_cleanly(self) -> None:
        calls_429 = 0

        def handler_429(_req: httpx.Request) -> httpx.Response:
            nonlocal calls_429
            calls_429 += 1
            return httpx.Response(429, text="Too Many Requests")

        adapter_429 = EcAgriFoodCerealAdapter(repository=self.repo, transport=httpx.MockTransport(handler_429))
        res_429 = adapter_429.ingest(member_state_codes=["DE"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(calls_429, 1)  # Zero retry loops on 429
        self.assertEqual(res_429["status"], "failed")

        calls_503 = 0

        def handler_503(_req: httpx.Request) -> httpx.Response:
            nonlocal calls_503
            calls_503 += 1
            if calls_503 == 1:
                return httpx.Response(503, text="Service Unavailable")
            return httpx.Response(200, json=[], headers={"content-type": "application/json"})

        adapter_503 = EcAgriFoodCerealAdapter(repository=self.repo, transport=httpx.MockTransport(handler_503))
        res_503 = adapter_503.ingest(member_state_codes=["DE"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(calls_503, 2)
        self.assertEqual(res_503["status"], "completed")

    def test_world_bank_xlsx_missing_sentinels_derivatives_and_idempotency(self) -> None:
        xlsx_bytes = _build_minimal_pink_sheet_xlsx()
        xlsx_path = Path(self.tmp.name) / "pink_sheet_fixture.xlsx"
        xlsx_path.write_bytes(xlsx_bytes)

        adapter = WorldBankPinkSheetAdapter(repository=self.repo)
        res = adapter.ingest(local_xlsx_path=str(xlsx_path), date_from="2025-01", date_to="2025-12")
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["months_matched"], 2)
        self.assertEqual(res["months_outside_window"], 1)  # 1960M01 excluded
        self.assertEqual(res["missing_cells_skipped"], 1)  # Rice 2025M01 '…' skipped cleanly
        self.assertEqual(res["rejected"], 2)  # Soybean oil 2025M02 invalid_text + Sugar -0.10
        self.assertEqual(res["validated"], 5)
        self.assertEqual(res["inserted"], 5)

        q = self.repo.query_international_benchmarks(source_id=WB_PINK_SHEET_SOURCE_ID, limit=20)
        self.assertEqual(q["total"], 5)
        for item in q["items"]:
            # Ensure missing value was NEVER coerced to 0.0
            self.assertGreater(item["price_value"], 0.0)
            self.assertEqual(item["currency"], "USD")
            self.assertIn(item["measurement_unit"], ("USD/mt", "USD/kg"))

        oil_rows = [i for i in q["items"] if i["original_product_name"] == "Soybean oil"]
        self.assertEqual(len(oil_rows), 1)
        self.assertIsNone(oil_rows[0]["canonical_crop_id"])
        self.assertEqual(oil_rows[0]["mapping_status"], "UNMAPPED_SOURCE_PRODUCT")
        self.assertEqual(oil_rows[0]["unmapped_reason"], "PROCESSED_COMMODITY_DERIVATIVE")

        # Idempotent second run
        res2 = adapter.ingest(local_xlsx_path=str(xlsx_path), date_from="2025-01", date_to="2025-12")
        self.assertEqual(res2["inserted"], 0)
        self.assertEqual(res2["duplicates"], 5)

    def test_nasa_power_verified_coord_guard_sentinel_filtering_and_api_routes(self) -> None:
        http_calls: list[str] = []

        def nasa_handler(request: httpx.Request) -> httpx.Response:
            http_calls.append(str(request.url))
            payload = {
                "header": {"fill_value": -999.0},
                "parameters": {
                    "T2M": {"units": "C"},
                    "PRECTOTCORR": {"units": "mm/day"},
                    "RH2M": {"units": "%"},
                },
                "properties": {
                    "parameter": {
                        "T2M": {"20261115": 24.5, "20261116": -999.0},
                        "PRECTOTCORR": {"20261115": 0.0, "20261116": 3.4},
                        "RH2M": {"20261115": 58.2, "20261116": 145.0},  # 145% physically invalid -> rejected
                    }
                },
            }
            return httpx.Response(200, json=payload, headers={"content-type": "application/json"})

        adapter = NasaPowerClimateAdapter(repository=self.repo, transport=httpx.MockTransport(nasa_handler))

        # Date window > 31 days must fail fast
        with self.assertRaises(ValueError):
            adapter.ingest_markets(
                market_ids=["india_maharashtra_nagpur_kalamna"],
                start_date="2026-10-01",
                end_date="2026-11-15",
            )

        res = adapter.ingest_markets(
            market_ids=[
                "india_maharashtra_nagpur_kalamna",
                "india_telangana_unmapped_no_coords",
            ],
            start_date="2026-11-15",
            end_date="2026-11-16",
            parameters=["T2M", "PRECTOTCORR", "RH2M"],
        )
        # Only 1 HTTP call (the verified market); NULL-coord market MUST NOT make HTTP calls
        self.assertEqual(len(http_calls), 1)
        self.assertEqual(res["markets_queried"], 1)
        self.assertEqual(res["markets_blocked"], 1)
        self.assertEqual(res["validated"], 4)
        self.assertEqual(res["inserted"], 4)
        # 1 blocked market + (-999.0 sentinel + RH2M=145.0 out-of-bounds) = 3 rejected records
        self.assertEqual(res["rejected"], 3)

        # Idempotent repeat run on valid market
        res2 = adapter.ingest_markets(
            market_ids=["india_maharashtra_nagpur_kalamna"],
            start_date="2026-11-15",
            end_date="2026-11-16",
            parameters=["T2M", "PRECTOTCORR", "RH2M"],
        )
        self.assertEqual(res2["inserted"], 0)
        self.assertEqual(res2["duplicates"], 4)

        # Verify FastAPI read-only endpoints + DB FK / PRAGMA integrity
        prev_repo = app_main.external_data_repository
        try:
            app_main.external_data_repository = self.repo
            client = TestClient(app_main.app)

            st_resp = client.get("/external/sources/status")
            self.assertEqual(st_resp.status_code, 200)
            st_data = st_resp.json()
            self.assertEqual(st_data["weather_daily_observations"][0]["source_id"], NASA_POWER_SOURCE_ID)
            self.assertEqual(st_data["weather_daily_observations"][0]["observations"], 4)

            wx_resp = client.get("/external/weather/daily", params={"parameter_name": "T2M"})
            self.assertEqual(wx_resp.status_code, 200)
            wx_data = wx_resp.json()
            self.assertEqual(wx_data["total"], 1)
            self.assertEqual(wx_data["items"][0]["unit"], "C")

            with patch.dict(os.environ, {"ADMIN_API_KEY": "test-external-audit-key"}, clear=False):
                runs_resp = client.get(
                    "/external/import-runs",
                    params={"source_id": NASA_POWER_SOURCE_ID},
                    headers={"X-Admin-API-Key": "test-external-audit-key"},
                )
            self.assertEqual(runs_resp.status_code, 200)
            self.assertGreaterEqual(runs_resp.json()["total"], 2)
        finally:
            app_main.external_data_repository = prev_repo

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
