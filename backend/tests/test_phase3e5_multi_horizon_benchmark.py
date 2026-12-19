"""Deterministic offline unit tests for Phase 3E.5 multi-market & multi-horizon benchmarks."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx

from services.geo_and_crop_store import GeoAndCropStore
from services.market_ingest_service import DATA_GOV_RESOURCE_HISTORICAL, MarketIngestService
from services.market_repository import MarketRepository
from services.multi_horizon_benchmark import (
    MultiHorizonConfig,
    audit_series_quality_and_horizons,
    build_cross_market_comparison,
    run_multi_horizon_series_benchmark,
)
from services.walk_forward_benchmark import fetch_series_records


def _make_wheat_fixture(
    count: int = 50,
    start: str = "2026-01-01",
    base: float = 2400.0,
    market: str = "Badnawar APMC",
    market_id: str = "mkt_badnawar",
    variety: str = "Wheat",
    grade: str = "FAQ",
    gap_after_idx: dict[int, int] | None = None,
) -> list[dict]:
    """Synthetic test-only Wheat fixture (never persisted into production SQLite)."""
    gap_after_idx = gap_after_idx or {}
    cur = date.fromisoformat(start)
    rows = []
    for i in range(count):
        price = base + (i * 5.0) + ((i % 3) * 15.0)
        rows.append(
            {
                "id": i + 1,
                "arrival_date": cur.isoformat(),
                "state": "Madhya Pradesh",
                "district": "Dhar",
                "market": market,
                "commodity": "Wheat",
                "variety": variety,
                "grade": grade,
                "canonical_crop_id": "wheat",
                "canonical_market_id": market_id,
                "min_price": price - 50.0,
                "max_price": price + 50.0,
                "modal_price": price,
                "price_unit": "INR/quintal",
                "source_dataset_id": "synthetic_test",
                "source_name": "synthetic_test",
                "ingested_at": "2026-12-19T00:00:00Z",
                "verification_status": "verified_official",
            }
        )
        cur += timedelta(days=gap_after_idx.get(i, 1))
    return rows


class Phase3E5MultiHorizonBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = {
            "series_id": "synthetic_wheat_badnawar_faq",
            "cohort": "TEST_FIXTURE",
            "canonical_crop_id": "wheat",
            "canonical_market_id": "mkt_badnawar",
            "market_display": "Badnawar APMC",
            "state": "Madhya Pradesh",
            "district": "Dhar",
            "variety": "Wheat",
            "grade": "FAQ",
            "initial_training_window": 20,
        }
        self.cfg = MultiHorizonConfig(
            wheat_initial_training_window=20,
            max_step_gap_days=14,
            min_eval_predictions=10,
            bootstrap_block_size=5,
            bootstrap_samples=200,
        )

    def test_observation_step_horizons_h1_h3_h7_and_14d_gap_exclusion(self) -> None:
        # 50 rows with gap=2 days between index 30->31 (so h=3 & h=7 span >h calendar days cleanly)
        # AND gap=20 days between index 35->36 (so any h=1,3,7 path crossing 35->36 MUST be excluded!)
        rows = _make_wheat_fixture(50, gap_after_idx={30: 2, 35: 20})
        res = run_multi_horizon_series_benchmark(rows, self.spec, self.cfg)

        h1 = res["horizons"]["h=1"]
        h3 = res["horizons"]["h=3"]
        h7 = res["horizons"]["h=7"]
        self.assertEqual(h1["n_excluded_folds"], 1)  # only 35->36 excluded
        self.assertEqual(h3["n_excluded_folds"], 3)  # origins 33, 34, 35 cross 35->36
        self.assertEqual(h7["n_excluded_folds"], 7)  # origins 29..35 cross 35->36

        # Verify fold crossing gap=2 at 30->31 shows observation_steps=3 != calendar_days=4!
        f3_early = [f for f in h3["folds"] if f["forecast_origin_date"] == rows[29]["arrival_date"]][0]
        self.assertEqual(f3_early["horizon_steps"], 3)
        self.assertEqual(f3_early["calendar_days_horizon"], 4)

    def test_baseline_exactness_expanding_chronology_mase_and_insufficient_data(self) -> None:
        rows = _make_wheat_fixture(50)
        res = run_multi_horizon_series_benchmark(rows, self.spec, self.cfg)
        h3 = res["horizons"]["h=3"]
        f0 = h3["folds"][0]
        origin_idx = 19  # initial_training_window - 1
        self.assertEqual(f0["actual_modal_price"], rows[origin_idx + 3]["modal_price"])
        self.assertAlmostEqual(f0["predictions"]["naive_last"], rows[origin_idx]["modal_price"], places=4)
        self.assertAlmostEqual(
            f0["predictions"]["rolling_mean_3"],
            sum(r["modal_price"] for r in rows[origin_idx - 2 : origin_idx + 1]) / 3.0,
            places=4,
        )
        self.assertAlmostEqual(
            f0["predictions"]["rolling_mean_5"],
            sum(r["modal_price"] for r in rows[origin_idx - 4 : origin_idx + 1]) / 5.0,
            places=4,
        )
        self.assertAlmostEqual(
            f0["predictions"]["rolling_mean_7"],
            sum(r["modal_price"] for r in rows[origin_idx - 6 : origin_idx + 1]) / 7.0,
            places=4,
        )
        self.assertEqual(h3["models"]["seasonal_naive"]["status"], "NOT_EVALUATED")

        # Constant training window -> zero MASE denom -> mase safely None
        const_rows = _make_wheat_fixture(35)
        for r in const_rows[:25]:
            r["modal_price"] = 2500.0
        res_const = run_multi_horizon_series_benchmark(const_rows, self.spec, self.cfg)
        self.assertIsNone(res_const["horizons"]["h=1"]["models"]["naive_last"]["mase"])

        # Short series -> INSUFFICIENT_DATA
        short_rows = _make_wheat_fixture(25)
        elig_short = audit_series_quality_and_horizons(short_rows, self.spec, self.cfg)
        self.assertFalse(elig_short["eligible_any_horizon"])
        self.assertEqual(elig_short["horizon_eligibility"]["h=7"]["status"], "INSUFFICIENT_DATA")

    def test_no_cross_market_leakage_and_series_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "iso_3e5.db"
            with contextlib.closing(sqlite3.connect(db)) as conn, conn:
                conn.execute(
                    """
                    CREATE TABLE market_observations (
                        id INTEGER PRIMARY KEY, arrival_date TEXT, state TEXT, district TEXT,
                        market TEXT, commodity TEXT, variety TEXT, grade TEXT,
                        canonical_crop_id TEXT, canonical_market_id TEXT,
                        min_price REAL, max_price REAL, modal_price REAL, price_unit TEXT,
                        source_dataset_id TEXT, source_name TEXT, ingested_at TEXT, verification_status TEXT
                    )
                    """
                )
                r1 = _make_wheat_fixture(5, base=2500.0, market="Badnawar APMC", market_id="mkt_a")
                r2 = _make_wheat_fixture(5, base=9500.0, market="Banthara APMC", market_id="mkt_b")
                for idx, r in enumerate(r1 + r2, start=1):
                    conn.execute(
                        "INSERT INTO market_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            idx, r["arrival_date"], r["state"], r["district"], r["market"], r["commodity"],
                            r["variety"], r["grade"], r["canonical_crop_id"], r["canonical_market_id"],
                            r["min_price"], r["max_price"], r["modal_price"], r["price_unit"],
                            r["source_dataset_id"], r["source_name"], r["ingested_at"], r["verification_status"],
                        ),
                    )
            with contextlib.closing(sqlite3.connect(db)) as conn:
                conn.row_factory = sqlite3.Row
                fetched_a = fetch_series_records(conn, {**self.spec, "canonical_market_id": "mkt_a"})
                self.assertEqual(len(fetched_a), 5)
                self.assertTrue(all(x["modal_price"] < 3000.0 for x in fetched_a))

        # Cross-market summary keeps unweighted market rows separate
        r_full_a = run_multi_horizon_series_benchmark(_make_wheat_fixture(110, market_id="mkt_a"), {**self.spec, "cohort": "MP_UP_EXPANSION"}, self.cfg)
        cm = build_cross_market_comparison([r_full_a])
        self.assertEqual(cm["wheat_stronger_candidates_summary"]["h=1"]["series_evaluated_count"], 1)

    def test_reproducibility_and_ingest_pagination_recovery_idempotency(self) -> None:
        rows = _make_wheat_fixture(45)
        run1 = run_multi_horizon_series_benchmark(rows, self.spec, self.cfg)
        run2 = run_multi_horizon_series_benchmark(rows, self.spec, self.cfg)
        self.assertEqual(json.dumps(run1, sort_keys=True), json.dumps(run2, sort_keys=True))

        # Exact linkage + pagination + transient 503 failure recovery + idempotency
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ingest_3e5.db"
            GeoAndCropStore(db_path=db)
            repo = MarketRepository(db_path=db)
            with contextlib.closing(sqlite3.connect(db)) as conn, conn:
                conn.execute("PRAGMA foreign_keys = ON;")
                conn.executescript(
                    """
                    INSERT INTO geo_sources (source_id, source_name, source_url, license)
                    VALUES ('geoboundaries_gbopen', 'geoBoundaries', 'https://geoboundaries.org', 'CC BY 4.0');
                    INSERT INTO world_countries (country_iso2, official_name, common_name, sovereignty_class, source_id, verification_status, updated_at)
                    VALUES ('IN', 'Republic of India', 'India', 'sovereign_state', 'iso', 'verified', '2026-12-19T00:00:00Z');
                    INSERT INTO admin_areas (area_id, country_iso2, level_order, level_code, parent_area_id, official_name, local_code, source_id, verification_status, updated_at)
                    VALUES ('IN_LGD_DT_403', 'IN', 2, 'district', 'IN_LGD_ST_23', 'Dhar', '403', 'lgd', 'verified', '2026-12-19T00:00:00Z');
                    INSERT INTO boundary_geometries (geom_id, country_iso2, adm_level, area_id, feature_name, shape_id, geom_type, crs, bbox_json, centroid_lat, centroid_lng, is_valid, geometry_format, geojson_geometry, checksum_sha256, source_id, updated_at)
                    VALUES ('g_403', 'IN', 'ADM2', 'IN_LGD_DT_403', 'Dhar', 's_403', 'Polygon', 'EPSG:4326', '[74.5,22.2,75.5,23.0]', 22.576365, 75.0949, 1, 'GeoJSON', '{"type":"Polygon","coordinates":[[[74.5,22.2],[75.5,22.2],[75.5,23.0],[74.5,23.0],[74.5,22.2]]]}', 'chk403', 'geoboundaries_gbopen', '2026-12-19T00:00:00Z');
                    INSERT INTO agricultural_markets (market_id, country_iso2, admin_level_1, admin_level_2, market_name, lat, lng, coordinate_granularity, agmarknet_verified, observation_count, source_id, verification_status, updated_at)
                    VALUES ('IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc', 'IN', 'Madhya Pradesh', 'Dhar', 'Badnawar APMC', NULL, NULL, 'none', 1, 0, 'agmarknet', 'VERIFIED', '2026-12-19T00:00:00Z');
                    """
                )

            link_res = repo.link_verified_agricultural_markets(
                [{"target_market_id": "IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc", "state": "Madhya Pradesh", "district": "Dhar", "market_name": "Badnawar APMC", "admin_area_id": "IN_LGD_DT_403"}]
            )
            self.assertTrue(link_res["details"][0]["coords_updated"])

            calls = {"n": 0}
            async def handler(request: httpx.Request) -> httpx.Response:
                calls["n"] += 1
                self.assertEqual(request.url.params.get("filters[Market]"), "Badnawar APMC")
                self.assertEqual(request.url.params.get("filters[Commodity]"), "Wheat")
                if calls["n"] == 1:
                    return httpx.Response(503, text="Upstream busy")
                off = int(request.url.params.get("offset", "0"))
                if off > 0:
                    return httpx.Response(200, json={"total": 2, "records": []})
                return httpx.Response(
                    200,
                    json={
                        "total": 2,
                        "records": [
                            {"Arrival_Date": "18/12/2026", "State": "Madhya Pradesh", "District": "Dhar", "Market": "Badnawar APMC", "Commodity": "Wheat", "Variety": "Wheat", "Grade": "FAQ", "Min_Price": 2400, "Max_Price": 2600, "Modal_Price": 2500},
                            {"Arrival_Date": "17/12/2026", "State": "Madhya Pradesh", "District": "Dhar", "Market": "Badnawar APMC", "Commodity": "Wheat", "Variety": "Wheat", "Grade": "FAQ", "Min_Price": 2390, "Max_Price": 2590, "Modal_Price": 2490},
                        ],
                    },
                )

            async def run_ingest():
                svc = MarketIngestService(repository=repo, base_backoff_seconds=0.0, max_retries=1)
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cli:
                    r1 = await svc.sync_historical_resource(
                        resource_id=DATA_GOV_RESOURCE_HISTORICAL,
                        date_from="2026-11-01", date_to="2026-12-18",
                        state="Madhya Pradesh", district="Dhar", market="Badnawar APMC", commodity="Wheat",
                        client=cli, inter_request_delay_seconds=0.0,
                    )
                    r2 = await svc.sync_historical_resource(
                        resource_id=DATA_GOV_RESOURCE_HISTORICAL,
                        date_from="2026-11-01", date_to="2026-12-18",
                        state="Madhya Pradesh", district="Dhar", market="Badnawar APMC", commodity="Wheat",
                        skip_completed_partitions=False, client=cli, inter_request_delay_seconds=0.0,
                    )
                    return r1, r2

            with patch.dict("os.environ", {"DATA_GOV_API_KEY": "test_key"}):
                r1, r2 = asyncio.run(run_ingest())
            self.assertEqual(r1["inserted"], 2)
            self.assertEqual(r2["inserted"], 0)
            self.assertEqual(r2["duplicates"], 2)


if __name__ == "__main__":
    unittest.main()
