"""Deterministic Phase 3D.2.1 hardening tests: NASA provenance, limits, atomic rollback, partial resume."""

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

import cli_ingest_external
import main as app_main
from services.external_adapters import (
    EC_CEREAL_SOURCE_ID,
    EcAgriFoodCerealAdapter,
    MAX_AUTO_MARKETS,
    MAX_EXPLICIT_MARKETS,
    NASA_POWER_SOURCE_ID,
    NasaPowerClimateAdapter,
)
from services.external_adapters.base import redact_sensitive_text
from services.external_data_repository import (
    ExternalDataRepository,
    NASA_DATA_REPRESENTATION,
    NASA_MEASUREMENT_TYPE,
    NASA_OBSERVATION_METHOD,
)


def _init_prereq_tables(db_path: str, verified_market_count: int = 2) -> list[str]:
    """Create prerequisite schema and seed N verified markets + 1 missing-coord market."""
    verified_ids: list[str] = []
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
            """
        )
        for i in range(verified_market_count):
            mid = f"in_mkt_{i:02d}"
            verified_ids.append(mid)
            conn.execute(
                """
                INSERT INTO agricultural_markets (
                    market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                    lat, lng, coordinate_granularity, observation_count, is_seed
                ) VALUES (?, 'IN', 'Maharashtra', 'Pune', ?, ?, ?, 'district_centroid', ?, 0)
                """,
                (mid, f"Market {i:02d}", 18.5 + i * 0.01, 73.8 + i * 0.01, 100 - i),
            )
        conn.execute(
            """
            INSERT INTO agricultural_markets (
                market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                lat, lng, coordinate_granularity, observation_count, is_seed
            ) VALUES ('in_no_coords', 'IN', 'Telangana', 'Unknown', 'Missing Coords', NULL, NULL, 'none', 10, 0)
            """
        )
    return verified_ids


class Phase3D21HardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "hardening_3d2_1.db")
        self.verified_ids = _init_prereq_tables(self.db_path, verified_market_count=27)
        self.repo = ExternalDataRepository(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_nasa_provenance_migration_and_api_exposure(self) -> None:
        # Simulate pre-3D.2.1 DB lacking the 4 explicit provenance columns on weather_daily_observations
        legacy_db = str(Path(self.tmp.name) / "legacy_3d2.db")
        _init_prereq_tables(legacy_db, verified_market_count=1)
        with contextlib.closing(sqlite3.connect(legacy_db)) as conn, conn:
            conn.executescript(
                """
                CREATE TABLE raw_ingestion_payloads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    request_signature TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    http_status INTEGER NOT NULL,
                    fetched_at TEXT NOT NULL,
                    content_type TEXT NOT NULL DEFAULT '',
                    raw_payload TEXT NOT NULL,
                    import_run_id INTEGER,
                    validation_result TEXT NOT NULL,
                    UNIQUE(source_id, request_signature, payload_sha256)
                );
                CREATE TABLE weather_daily_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    market_id TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    observation_date TEXT NOT NULL,
                    parameter_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    coordinate_provenance TEXT NOT NULL,
                    payload_id INTEGER,
                    payload_sha256 TEXT NOT NULL,
                    fetch_timestamp TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    validation_status TEXT NOT NULL,
                    UNIQUE(source_id, market_id, observation_date, parameter_name),
                    FOREIGN KEY (payload_id) REFERENCES raw_ingestion_payloads(id)
                );
                INSERT INTO raw_ingestion_payloads (
                    source_id, request_signature, payload_sha256, http_status,
                    fetched_at, content_type, raw_payload, import_run_id, validation_result
                ) VALUES ('climate_nasa_power_agroclimatology', 'sig1', 'abc', 200, '2026-12-01T00:00:00Z', 'application/json', '{}', NULL, 'valid_json');
                INSERT INTO weather_daily_observations (
                    source_id, market_id, latitude, longitude, observation_date, parameter_name,
                    value, unit, coordinate_provenance, payload_id, payload_sha256,
                    fetch_timestamp, source_url, validation_status
                ) VALUES (
                    'climate_nasa_power_agroclimatology', 'in_mkt_00', 18.5, 73.8, '2026-11-28',
                    'T2M', 22.1, 'C', 'district_centroid|country=IN|lat=18.5000,lng=73.8000',
                    1, 'abc', '2026-12-01T00:00:00Z', 'https://power.larc.nasa.gov/api/temporal/daily/point', 'VALIDATED'
                );
                """
            )

        migrated_repo = ExternalDataRepository(db_path=legacy_db)
        prev_repo = app_main.external_data_repository
        try:
            app_main.external_data_repository = migrated_repo
            client = TestClient(app_main.app)

            wx_resp = client.get("/external/weather/daily")
            self.assertEqual(wx_resp.status_code, 200)
            wx_json = wx_resp.json()
            self.assertEqual(wx_json["total"], 1)
            self.assertEqual(wx_json["provenance"]["measurement_type"], NASA_MEASUREMENT_TYPE)
            self.assertIs(wx_json["provenance"]["is_direct_station_measurement"], False)
            item = wx_json["items"][0]
            self.assertAlmostEqual(item["value"], 22.1)
            self.assertEqual(item["measurement_type"], NASA_MEASUREMENT_TYPE)
            self.assertEqual(item["data_representation"], NASA_DATA_REPRESENTATION)
            self.assertEqual(item["observation_method"], NASA_OBSERVATION_METHOD)
            self.assertIs(item["is_direct_station_measurement"], False)
            self.assertIn("district_centroid", item["coordinate_provenance"])

            st_resp = client.get("/external/sources/status")
            self.assertEqual(st_resp.status_code, 200)
            self.assertIs(st_resp.json()["nasa_power_provenance"]["is_direct_station_measurement"], False)
        finally:
            app_main.external_data_repository = prev_repo

    def test_nasa_market_selection_limits_cli_and_adapter(self) -> None:
        http_calls: list[str] = []

        def nasa_ok(_req: httpx.Request) -> httpx.Response:
            http_calls.append(str(_req.url))
            return httpx.Response(
                200,
                json={
                    "header": {"fill_value": -999.0},
                    "parameters": {"T2M": {"units": "C"}},
                    "properties": {"parameter": {"T2M": {"20261115": 24.0}}},
                },
            )

        adapter = NasaPowerClimateAdapter(repository=self.repo, transport=httpx.MockTransport(nasa_ok))

        # Excessive, zero, negative, bool limits rejected loudly (never clamped)
        for bad_limit in (MAX_AUTO_MARKETS + 1, 500, 0, -2, True, "5"):
            with self.assertRaises(ValueError):
                adapter.ingest_markets(auto_select_limit=bad_limit)  # type: ignore[arg-type]

        # Explicit empty or > MAX_EXPLICIT_MARKETS rejected loudly (never truncated)
        with self.assertRaises(ValueError):
            adapter.ingest_markets(market_ids=[])
        with self.assertRaises(ValueError):
            adapter.ingest_markets(market_ids=self.verified_ids[: MAX_EXPLICIT_MARKETS + 1])

        # Exact 31-day cap still intact (32 days raises ValueError)
        with self.assertRaises(ValueError):
            adapter.ingest_markets(
                market_ids=["in_mkt_00"],
                start_date="2026-10-01",
                end_date="2026-11-01",
                parameters=["T2M"],
            )

        # CLI enforces limits independently before calling adapter
        for bad_cli in (["--source", "nasa", "--limit", "11"], ["--source", "nasa", "--limit", "0"]):
            with self.assertRaises(SystemExit) as cm:
                cli_ingest_external.main(bad_cli)
            self.assertEqual(cm.exception.code, 2)

        # Maximum allowed auto_select_limit=10 executes exact 10 calls
        http_calls.clear()
        res_auto = adapter.ingest_markets(
            auto_select_limit=MAX_AUTO_MARKETS,
            start_date="2026-11-15",
            end_date="2026-11-15",
            parameters=["T2M"],
        )
        self.assertEqual(res_auto["status"], "completed")
        self.assertEqual(len(http_calls), MAX_AUTO_MARKETS)

        # Missing-coordinate market makes ZERO HTTP calls while valid explicit market (max 25 cap test) runs
        http_calls.clear()
        res_explicit = adapter.ingest_markets(
            market_ids=self.verified_ids[: MAX_EXPLICIT_MARKETS - 1] + ["in_no_coords"],
            start_date="2026-11-15",
            end_date="2026-11-15",
            parameters=["T2M"],
        )
        self.assertEqual(len(http_calls), MAX_EXPLICIT_MARKETS - 1)
        self.assertEqual(res_explicit["status"], "partial")
        self.assertEqual(res_explicit["markets_blocked"], 1)

    def test_partial_failure_watermark_resume_and_no_duplicate_rejections(self) -> None:
        fail_de = True

        def ec_handler(req: httpx.Request) -> httpx.Response:
            state = req.url.params.get("memberStateCodes")
            if state == "FR":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "memberStateCode": "FR",
                            "beginDate": "12/01/2026",
                            "endDate": "18/01/2026",
                            "price": "€210,00",
                            "unit": "TONNES",
                            "weekNumber": 3,
                            "productName": "Milling wheat",
                            "marketName": "Rouen",
                            "stageName": "Rendu Port - Delivered",
                        },
                        {
                            "memberStateCode": "FR",
                            "beginDate": "12/01/2026",
                            "endDate": "18/01/2026",
                            "price": "€#######",  # Invalid -> rejected cleanly
                            "unit": "TONNES",
                            "weekNumber": 3,
                            "productName": "Feed maize",
                            "marketName": "Rouen",
                            "stageName": "Rendu Port - Delivered",
                        },
                    ],
                )
            if state == "DE" and fail_de:
                return httpx.Response(503, text="Upstream temporary outage api_key=SECRET123")
            return httpx.Response(
                200,
                json=[
                    {
                        "memberStateCode": "DE",
                        "beginDate": "19/01/2026",
                        "endDate": "25/01/2026",
                        "price": "€218,50",
                        "unit": "TONNES",
                        "weekNumber": 4,
                        "productName": "Milling wheat",
                        "marketName": "Hamburg",
                        "stageName": "National Average - Not Specified",
                    }
                ],
            )

        adapter = EcAgriFoodCerealAdapter(repository=self.repo, transport=httpx.MockTransport(ec_handler))
        res1 = adapter.ingest(member_state_codes=["FR", "DE"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res1["status"], "partial")
        self.assertEqual(res1["outcome_classification"], "partial")
        self.assertEqual(res1["countries_succeeded"], 1)
        self.assertEqual(res1["countries_failed"], 1)
        self.assertEqual(res1["inserted"], 1)
        self.assertEqual(res1["rejected"], 1)

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            watermarks = {r["partition_key"]: r["last_completed_date"] for r in conn.execute("SELECT * FROM source_watermarks WHERE source_id=?", (EC_CEREAL_SOURCE_ID,))}
            self.assertEqual(watermarks.get("member_state:FR"), "2026-01-18")
            self.assertNotIn("member_state:DE", watermarks)
            outcomes = {r["partition_key"]: r for r in conn.execute("SELECT * FROM ingestion_partition_outcomes WHERE run_id=?", (res1["run_id"],))}
            self.assertEqual(outcomes["member_state:FR"]["status"], "completed")
            self.assertEqual(outcomes["member_state:DE"]["status"], "failed")
            self.assertNotIn("SECRET123", outcomes["member_state:DE"]["error_message"])
            self.assertIn("[REDACTED]", outcomes["member_state:DE"]["error_message"])

        # Resume when DE recovers: FR skipped cleanly (no duplicate obs, payload, or rejected row!)
        fail_de = False
        res2 = adapter.ingest(member_state_codes=["FR", "DE"], begin_date="2026-01-01", end_date="2026-01-31")
        self.assertEqual(res2["status"], "completed")
        self.assertEqual(res2["outcome_classification"], "success")
        self.assertEqual(res2["inserted"], 1)  # Only DE
        self.assertEqual(res2["duplicates"], 1)  # FR skipped
        self.assertEqual(res2["rejected"], 0)
        self.assertEqual(res2["rejected_duplicates_skipped"], 1)

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM external_rejected_records").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM international_commodity_benchmarks").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT last_completed_date FROM source_watermarks WHERE partition_key='member_state:DE'").fetchone()[0],
                "2026-01-25",
            )

        # Bounded truncation prevents watermark advancement
        def ec_trunc(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=[
                    {
                        "memberStateCode": "ES",
                        "beginDate": "26/01/2026",
                        "endDate": "01/02/2026",
                        "price": "€205,00",
                        "unit": "TONNES",
                        "productName": "Barley",
                        "marketName": "Sevilla",
                        "stageName": "Price at farm gate",
                    },
                    {
                        "memberStateCode": "ES",
                        "beginDate": "02/02/2026",
                        "endDate": "08/02/2026",
                        "price": "€207,00",
                        "unit": "TONNES",
                        "productName": "Barley",
                        "marketName": "Sevilla",
                        "stageName": "Price at farm gate",
                    },
                ],
            )

        adapter_trunc = EcAgriFoodCerealAdapter(repository=self.repo, transport=httpx.MockTransport(ec_trunc))
        res_t = adapter_trunc.ingest(member_state_codes=["ES"], max_records_per_country=1)
        self.assertIs(res_t["countries"][0]["watermark_advanced"], False)
        self.assertEqual(res_t["countries"][0]["status"], "partial_truncated")
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            es_wm = conn.execute(
                "SELECT * FROM source_watermarks WHERE partition_key='member_state:ES'"
            ).fetchone()
            self.assertIsNone(es_wm)

    def test_atomic_rollback_leaves_no_orphan_payloads_or_rejections(self) -> None:
        def nasa_two_markets(req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "header": {"fill_value": -999.0},
                    "parameters": {"T2M": {"units": "C"}, "RH2M": {"units": "%"}},
                    "properties": {
                        "parameter": {
                            "T2M": {"20261115": 25.0},
                            "RH2M": {"20261115": 150.0},  # Triggers 1 rejected row per market
                        }
                    },
                },
            )

        adapter = NasaPowerClimateAdapter(repository=self.repo, transport=httpx.MockTransport(nasa_two_markets))
        orig_insert_wx = self.repo._insert_weather_on_conn
        call_num = 0

        def fail_on_second_market(conn, records, *, payload_id=None, batch_size=500):
            nonlocal call_num
            call_num += 1
            if call_num == 2:
                raise RuntimeError("Simulated mid-transaction DB failure token=XYZ999")
            return orig_insert_wx(conn, records, payload_id=payload_id, batch_size=batch_size)

        with patch.object(self.repo, "_insert_weather_on_conn", side_effect=fail_on_second_market):
            res = adapter.ingest_markets(
                market_ids=["in_mkt_00", "in_mkt_01"],
                start_date="2026-11-15",
                end_date="2026-11-15",
                parameters=["T2M", "RH2M"],
            )

        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["markets_succeeded"], 1)
        self.assertIn("[REDACTED]", res["errors"][0])
        self.assertNotIn("XYZ999", res["errors"][0])

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            # Market 1 committed cleanly, Market 2 rolled back ALL raw payloads + rejected rows + weather + watermark!
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM weather_daily_observations").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM raw_ingestion_payloads").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM external_rejected_records").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_watermarks").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT status FROM ingestion_partition_outcomes WHERE partition_key='market:in_mkt_01'").fetchone()[0],
                "failed",
            )
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        self.assertEqual(
            redact_sensitive_text("GET https://example.com?api_key=abc&ok=1 Authorization: Bearer mytok.123"),
            "GET https://example.com?api_key=[REDACTED]&ok=1 Authorization: Bearer [REDACTED]",
        )


if __name__ == "__main__":
    unittest.main()

