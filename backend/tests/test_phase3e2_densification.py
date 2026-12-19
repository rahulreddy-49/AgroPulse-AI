"""Deterministic offline unit tests for Phase 3E.2 market linkage, AGMARKNET filters, and NASA chunking."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx

from services.external_adapters import APPROVED_NASA_PARAMETERS, NasaPowerClimateAdapter
from services.external_data_repository import ExternalDataRepository, NASA_MEASUREMENT_TYPE
from services.geo_and_crop_store import GeoAndCropStore
from services.market_ingest_service import DATA_GOV_RESOURCE_HISTORICAL, MarketIngestService, build_partition_key
from services.market_repository import MarketRepository


class Phase3E2DensificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_3e2.db"
        self.geo_store = GeoAndCropStore(db_path=self.db_path)
        self.market_repo = MarketRepository(db_path=self.db_path)
        self.ext_repo = ExternalDataRepository(db_path=self.db_path)

        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(
                """
                INSERT INTO geo_sources (
                    source_id, source_name, source_url, license
                ) VALUES (
                    'geoboundaries_gbopen', 'geoBoundaries', 'https://www.geoboundaries.org', 'CC BY 4.0'
                );
                INSERT INTO world_countries (
                    country_iso2, official_name, common_name, sovereignty_class,
                    source_id, verification_status, updated_at
                ) VALUES (
                    'IN', 'Republic of India', 'India', 'sovereign_state',
                    'iso', 'verified', '2026-12-19T00:00:00Z'
                );
                INSERT INTO admin_areas (
                    area_id, country_iso2, level_order, level_code, parent_area_id,
                    official_name, local_code, source_id, verification_status, updated_at
                ) VALUES (
                    'IN_LGD_DT_651', 'IN', 2, 'district', 'IN_LGD_ST_3',
                    'Fazilka', '651', 'lgd', 'verified', '2026-12-19T00:00:00Z'
                );
                INSERT INTO boundary_geometries (
                    geom_id, country_iso2, adm_level, area_id, feature_name, shape_id,
                    geom_type, crs, bbox_json, centroid_lat, centroid_lng, is_valid,
                    geometry_format, geojson_geometry, checksum_sha256,
                    source_id, updated_at
                ) VALUES (
                    'g_651', 'IN', 'ADM2', 'IN_LGD_DT_651', 'Fazilka', 's_651',
                    'Polygon', 'EPSG:4326', '[74.0,30.2,74.4,30.5]', 30.375615, 74.19189, 1,
                    'GeoJSON', '{"type":"Polygon","coordinates":[[[74.0,30.2],[74.4,30.2],[74.4,30.5],[74.0,30.5],[74.0,30.2]]]}',
                    'chk651', 'geoboundaries_gbopen', '2026-12-19T00:00:00Z'
                );
                INSERT INTO agricultural_markets (
                    market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                    lat, lng, coordinate_granularity, agmarknet_verified, observation_count,
                    source_id, verification_status, updated_at
                ) VALUES (
                    'IN_AGMARKNET_punjab_fazilka_abohar_apmc', 'IN', 'Punjab', 'Fazilka',
                    'Abohar APMC', NULL, NULL, 'none', 1, 0,
                    'agmarknet', 'verified', '2026-12-19T00:00:00Z'
                );
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                    price_unit, source_dataset_id, source_name, ingested_at, verification_status
                ) VALUES (
                    '2026-05-04', 'Punjab', 'Fazilka', 'Abohar APMC', 'Wheat', 'Other', 'FAQ',
                    'wheat', NULL, 2500.0, 2600.0, 2550.0,
                    'INR/quintal', '35985678-0d79-46b4-9ed6-6f13308a1d24', 'hist', '2026-12-19T00:00:00Z', 'verified_official'
                ), (
                    '2026-05-04', 'Punjab', 'Fazilka', 'Fazilka', 'Wheat', 'Other', 'FAQ',
                    'wheat', NULL, 2500.0, 2600.0, 2550.0,
                    'INR/quintal', '35985678-0d79-46b4-9ed6-6f13308a1d24', 'hist', '2026-12-19T00:00:00Z', 'verified_official'
                );
                INSERT INTO unmapped_markets (country, state, district, market, reason, first_seen_at, last_seen_at, seen_count)
                VALUES ('India', 'Punjab', 'Fazilka', 'Abohar APMC', 'unmapped', '2026-12-19', '2026-12-19', 1);
                """
            )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_exact_verified_market_linkage_and_fuzzy_rejection(self) -> None:
        # Reject wrong state/district/market name mismatch instead of fuzzy linking
        with self.assertRaises(ValueError):
            self.market_repo.link_verified_agricultural_markets([
                {
                    "target_market_id": "IN_AGMARKNET_punjab_fazilka_abohar_apmc",
                    "state": "Punjab",
                    "district": "Fazilka",
                    "market_name": "Abohar",  # Not Abohar APMC -> rejected cleanly
                    "admin_area_id": "IN_LGD_DT_651",
                }
            ])

        res = self.market_repo.link_verified_agricultural_markets([
            {
                "target_market_id": "IN_AGMARKNET_punjab_fazilka_abohar_apmc",
                "state": "Punjab",
                "district": "Fazilka",
                "market_name": "Abohar APMC",
                "admin_area_id": "IN_LGD_DT_651",
            }
        ])
        self.assertEqual(res["markets_processed"], 1)
        self.assertEqual(res["observations_backfilled"], 1)
        self.assertEqual(res["unmapped_entries_cleared"], 1)
        detail = res["details"][0]
        self.assertAlmostEqual(detail["lat"], 30.375615)
        self.assertAlmostEqual(detail["lng"], 74.19189)
        self.assertEqual(detail["coordinate_granularity"], "district_centroid")

        # Unrelated market ('Fazilka') must remain explicitly unlinked (NULL)
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            abohar_cid = conn.execute(
                "SELECT canonical_market_id FROM market_observations WHERE market='Abohar APMC'"
            ).fetchone()[0]
            fazilka_cid = conn.execute(
                "SELECT canonical_market_id FROM market_observations WHERE market='Fazilka'"
            ).fetchone()[0]
            self.assertEqual(abohar_cid, "IN_AGMARKNET_punjab_fazilka_abohar_apmc")
            self.assertIsNone(fazilka_cid)

    def test_agmarknet_district_market_filter_idempotency_and_failure_recovery(self) -> None:
        # Backward-compatible partition key when district/market omitted vs scoped when provided
        k_plain = build_partition_key(DATA_GOV_RESOURCE_HISTORICAL, date_from="2025-01-01", date_to="2026-12-18", state="Punjab", commodity="Wheat")
        k_scoped = build_partition_key(DATA_GOV_RESOURCE_HISTORICAL, date_from="2025-01-01", date_to="2026-12-18", state="Punjab", district="Fazilka", market="Abohar APMC", commodity="Wheat")
        self.assertNotIn("district=", k_plain)
        self.assertIn("|district=Fazilka|market=Abohar APMC|", k_scoped)

        captured_params: list[dict] = []
        fail_first = True

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal fail_first
            captured_params.append(dict(request.url.params))
            if fail_first:
                fail_first = False
                return httpx.Response(503, text="Upstream blip")
            return httpx.Response(
                200,
                json={
                    "total": 1,
                    "records": [
                        {
                            "Arrival_Date": "05/05/2026",
                            "State": "Punjab",
                            "District": "Fazilka",
                            "Market": "Abohar APMC",
                            "Commodity": "Wheat",
                            "Variety": "Other",
                            "Grade": "FAQ",
                            "Min_Price": 2510,
                            "Max_Price": 2590,
                            "Modal_Price": 2560,
                        }
                    ],
                },
            )

        svc = MarketIngestService(repository=self.market_repo, max_retries=0)
        with patch.dict(os.environ, {"DATA_GOV_API_KEY": "KEY"}, clear=False):
            r_fail = asyncio.run(
                svc.sync_historical_resource(
                    date_from="2024-01-01",
                    date_to="2026-12-18",
                    state="Punjab",
                    district="Fazilka",
                    market="Abohar APMC",
                    commodity="Wheat",
                    deterministic_sort=False,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                    reference_date=date(2026, 12, 19),
                )
            )
            self.assertEqual(r_fail["status"], "upstream_error")
            self.assertFalse(r_fail["window_complete"])
            self.assertEqual(captured_params[0]["filters[District]"], "Fazilka")
            self.assertEqual(captured_params[0]["filters[Market]"], "Abohar APMC")

            # Clean retry recovers & inserts 1 row
            r_ok = asyncio.run(
                svc.sync_historical_resource(
                    date_from="2024-01-01",
                    date_to="2026-12-18",
                    state="Punjab",
                    district="Fazilka",
                    market="Abohar APMC",
                    commodity="Wheat",
                    deterministic_sort=False,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                    reference_date=date(2026, 12, 19),
                )
            )
            self.assertEqual(r_ok["status"], "success")
            self.assertEqual(r_ok["inserted"], 1)
            self.assertTrue(r_ok["window_complete"])

            # Repeat rerun is idempotent (0 inserted, 1 duplicate)
            r_dup = asyncio.run(
                svc.sync_historical_resource(
                    date_from="2024-01-01",
                    date_to="2026-12-18",
                    state="Punjab",
                    district="Fazilka",
                    market="Abohar APMC",
                    commodity="Wheat",
                    deterministic_sort=False,
                    client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                    reference_date=date(2026, 12, 19),
                )
            )
            self.assertEqual(r_dup["inserted"], 0)
            self.assertEqual(r_dup["duplicates"], 1)

    def test_nasa_power_31_day_chunking_sentinel_gap_and_gridded_provenance(self) -> None:
        self.market_repo.link_verified_agricultural_markets([
            {
                "target_market_id": "IN_AGMARKNET_punjab_fazilka_abohar_apmc",
                "state": "Punjab",
                "district": "Fazilka",
                "market_name": "Abohar APMC",
                "admin_area_id": "IN_LGD_DT_651",
            }
        ])

        def nasa_mock(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "header": {"fill_value": -999.0},
                    "parameters": {p: {"units": "u"} for p in APPROVED_NASA_PARAMETERS},
                    "properties": {
                        "parameter": {
                            p: {"20260504": 25.0 if p != "GWETROOT" else 0.45, "20260505": -999.0}
                            for p in APPROVED_NASA_PARAMETERS
                        }
                    },
                },
            )

        adapter = NasaPowerClimateAdapter(repository=self.ext_repo, transport=httpx.MockTransport(nasa_mock))

        # >31 day window must raise ValueError cleanly
        with self.assertRaises(ValueError):
            adapter.ingest_markets(
                market_ids=["IN_AGMARKNET_punjab_fazilka_abohar_apmc"],
                start_date="2026-04-01",
                end_date="2026-05-05",
            )

        w_res = adapter.ingest_markets(
            market_ids=["IN_AGMARKNET_punjab_fazilka_abohar_apmc"],
            start_date="2026-05-01",
            end_date="2026-05-31",
            parameters=APPROVED_NASA_PARAMETERS,
        )
        self.assertEqual(w_res["status"], "completed")
        self.assertEqual(w_res["inserted"], 8)
        self.assertEqual(w_res["rejected"], 8)  # 2026-05-05 fill sentinel -999.0 rejected without gap-filling
        self.assertEqual(w_res["provenance"]["measurement_type"], NASA_MEASUREMENT_TYPE)
        self.assertIs(w_res["provenance"]["is_direct_station_measurement"], False)


if __name__ == "__main__":
    unittest.main()
