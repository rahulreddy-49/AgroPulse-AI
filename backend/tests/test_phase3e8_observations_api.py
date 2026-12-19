"""Backend API & repository integration tests for Phase 3E.8 exact /market/observations filtering & pagination.

Uses isolated TemporaryDirectory SQLite databases only; never writes to production SQLite.
"""

from __future__ import annotations

import contextlib
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.market_repository import MarketRepository


class Phase3E8ObservationsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp_dir.name) / "test_obs_3e8.db"
        self.repo = MarketRepository(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _insert_rows(self, rows: list[dict]) -> None:
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            for r in rows:
                modal = float(r.get("modal_price", 2600.0))
                min_p = float(r.get("min_price", max(1.0, modal - 50.0)))
                max_p = float(r.get("max_price", modal + 50.0))
                conn.execute(
                    """
                    INSERT INTO market_observations (
                        source_dataset_id, source_name,
                        arrival_date, state, district, market, commodity,
                        variety, grade, canonical_crop_id, canonical_market_id,
                        min_price, max_price, modal_price, price_unit,
                        verification_status, ingested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r.get("source_dataset_id", "35985678-0d79-46b4-9ed6-6f13308a1d24"),
                        r.get("source_name", "data.gov.in AGMARKNET Historical"),
                        r["arrival_date"],
                        r.get("state", "Uttar Pradesh"),
                        r.get("district", "Lucknow"),
                        r.get("market", "Banthara APMC"),
                        r.get("commodity", "Wheat"),
                        r.get("variety", "Dara"),
                        r.get("grade", "FAQ"),
                        r.get("canonical_crop_id", "wheat"),
                        r.get("canonical_market_id", "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc"),
                        min_p,
                        max_p,
                        modal,
                        r.get("price_unit", "INR/quintal"),
                        r.get("verification_status", "verified_official"),
                        "2026-12-19T00:00:00+00:00",
                    ),
                )
            conn.commit()

    def test_exact_filters_applied_before_pagination_and_backward_compatibility(self) -> None:
        rows = [
            # Exact target series: wheat / Banthara / Dara / FAQ (2 rows on equal date via source market label alias)
            {"arrival_date": "2026-12-10", "market": "Banthara APMC", "variety": "Dara", "grade": "FAQ", "modal_price": 2910.0},
            {"arrival_date": "2026-12-10", "market": "Banthara", "variety": "Dara", "grade": "FAQ", "modal_price": 2920.0},
            # Same market & crop, different variety
            {"arrival_date": "2026-12-11", "variety": "Lokwan", "grade": "FAQ", "modal_price": 3000.0},
            # Same market & crop, same variety, different grade
            {"arrival_date": "2026-12-12", "variety": "Dara", "grade": "Non-FAQ", "modal_price": 2800.0},
            # Blank variety / grade series
            {"arrival_date": "2026-12-13", "variety": "", "grade": "", "modal_price": 2750.0},
            # Unverified row must be excluded
            {"arrival_date": "2026-12-14", "variety": "Dara", "grade": "FAQ", "modal_price": 9999.0, "verification_status": "unverified"},
            # Different crop / market
            {"arrival_date": "2026-12-15", "commodity": "Turmeric", "canonical_crop_id": "turmeric", "district": "Nizamabad", "market": "Nizamabad APMC", "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard", "variety": "Finger", "grade": "Local", "modal_price": 16000.0},
        ]
        self._insert_rows(rows)

        with patch.object(app_main.market_price_service, "repository", self.repo):
            client = TestClient(app_main.create_app())

            # Combined exact filters applied BEFORE pagination
            r_exact = client.get(
                "/market/observations",
                params={
                    "canonical_market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                    "canonical_crop_id": "wheat",
                    "variety": "Dara",
                    "grade": "FAQ",
                    "limit": 1,
                    "offset": 0,
                },
            )
            self.assertEqual(r_exact.status_code, 200)
            p1 = r_exact.json()
            self.assertEqual(p1["total"], 2)
            self.assertEqual(p1["returned_count"], 1)
            self.assertTrue(p1["has_more"])
            self.assertEqual(p1["next_offset"], 1)
            self.assertEqual(p1["items"][0]["modal_price"], 2920.0)
            self.assertFalse(p1["items"][0]["is_synthetic"])

            # Page 2 tie-breaker (same date, lower id)
            p2 = client.get(
                "/market/observations",
                params={
                    "canonical_market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                    "canonical_crop_id": "wheat",
                    "variety": "Dara",
                    "grade": "FAQ",
                    "limit": 1,
                    "offset": 1,
                },
            ).json()
            self.assertEqual(p2["total"], 2)
            self.assertFalse(p2["has_more"])
            self.assertIsNone(p2["next_offset"])
            self.assertEqual(p2["items"][0]["modal_price"], 2910.0)
            self.assertNotEqual(p1["items"][0]["id"], p2["items"][0]["id"])

            # Blank variety and grade exact match
            r_blank = client.get(
                "/market/observations",
                params={
                    "canonical_market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                    "canonical_crop_id": "wheat",
                    "variety": "",
                    "grade": "",
                },
            ).json()
            self.assertEqual(r_blank["total"], 1)
            self.assertEqual(r_blank["items"][0]["modal_price"], 2750.0)

            # Empty result & SQL parameterization safety
            r_inj = client.get(
                "/market/observations",
                params={"variety": "' OR '1'='1", "grade": "FAQ"},
            )
            self.assertEqual(r_inj.status_code, 200)
            self.assertEqual(r_inj.json()["total"], 0)
            self.assertEqual(r_inj.json()["items"], [])

            # Existing caller compatibility without variety/grade/canonical_crop_id
            r_legacy = client.get("/market/observations?crop_id=turmeric&district=Nizamabad").json()
            self.assertEqual(r_legacy["total"], 1)
            self.assertEqual(r_legacy["items"][0]["commodity"], "Turmeric")

    def test_large_series_pagination_over_1200_rows_no_duplicates_or_omissions(self) -> None:
        # 1,350 target rows + 300 distracting sibling-variety rows in the same market/crop
        start = date(2022, 1, 1)
        rows = []
        for i in range(1350):
            rows.append(
                {
                    "arrival_date": (start + timedelta(days=i)).isoformat(),
                    "variety": "Dara",
                    "grade": "FAQ",
                    "modal_price": 2500.0 + (i % 200),
                }
            )
        for j in range(300):
            rows.append(
                {
                    "arrival_date": (start + timedelta(days=j)).isoformat(),
                    "variety": "Other",
                    "grade": "FAQ",
                    "modal_price": 2300.0 + j,
                }
            )
        self._insert_rows(rows)

        with patch.object(app_main.market_price_service, "repository", self.repo):
            client = TestClient(app_main.create_app())
            collected_ids = []
            collected_dates = []
            offset = 0
            pages = 0
            while True:
                res = client.get(
                    "/market/observations",
                    params={
                        "canonical_market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
                        "canonical_crop_id": "wheat",
                        "variety": "Dara",
                        "grade": "FAQ",
                        "limit": 200,
                        "offset": offset,
                    },
                )
                self.assertEqual(res.status_code, 200)
                payload = res.json()
                pages += 1
                self.assertEqual(payload["total"], 1350)
                for item in payload["items"]:
                    self.assertEqual(item["variety"], "Dara")
                    self.assertEqual(item["grade"], "FAQ")
                    self.assertEqual(item["verification_status"], "verified_official")
                    self.assertFalse(item["is_synthetic"])
                    collected_ids.append(item["id"])
                    collected_dates.append(item["arrival_date"])
                if not payload["has_more"]:
                    self.assertIsNone(payload["next_offset"])
                    break
                offset = payload["next_offset"]

            self.assertEqual(pages, 7)  # 6 * 200 + 150 = 1,350
            self.assertEqual(len(collected_ids), 1350)
            self.assertEqual(len(set(collected_ids)), 1350)
            # Confirm strict descending order across page boundaries
            self.assertEqual(collected_dates, sorted(collected_dates, reverse=True))


if __name__ == "__main__":
    unittest.main()
