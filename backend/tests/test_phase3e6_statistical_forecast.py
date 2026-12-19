"""Comprehensive offline unit and API tests for Phase 3E.6 Statistical Baseline Forecast Service.

Uses small explicit in-memory / TemporaryDirectory synthetic SQLite fixtures only;
never modifies production SQLite or production .joblib models.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.statistical_forecast_service import (
    StatisticalForecastConfig,
    StatisticalForecastService,
)


def _make_obs(
    count: int = 65,
    start: str = "2026-01-01",
    base: float = 2400.0,
    crop_id: str = "wheat",
    crop_name: str = "Wheat",
    market_id: str = "mkt_badnawar",
    market_name: str = "Badnawar APMC",
    variety: str = "Wheat",
    grade: str = "FAQ",
    unit: str = "INR/quintal",
    step_days: int = 1,
    gap_after_idx: dict[int, int] | None = None,
    osc_amplitude: float = 40.0,
) -> list[dict]:
    """Synthetic test-only fixture rows (never persisted to production DB)."""
    gap_after_idx = gap_after_idx or {}
    cur = date.fromisoformat(start)
    rows = []
    for i in range(count):
        price = base + (i * 3.0) + (((i % 2) * 2 - 1) * osc_amplitude)
        rows.append(
            {
                "id": i + 1,
                "arrival_date": cur.isoformat(),
                "state": "Madhya Pradesh",
                "district": "Dhar",
                "market": market_name,
                "commodity": crop_name,
                "variety": variety,
                "grade": grade,
                "canonical_crop_id": crop_id,
                "canonical_market_id": market_id,
                "min_price": max(1.0, price - 50.0),
                "max_price": price + 50.0,
                "modal_price": price,
                "price_unit": unit,
                "source_dataset_id": "35985678-0d79-46b4-9ed6-6f13308a1d24",
                "source_name": "synthetic_test_fixture",
                "ingested_at": "2026-12-19T00:00:00Z",
                "verification_status": "verified_official",
            }
        )
        cur += timedelta(days=gap_after_idx.get(i, step_days))
    return rows


def _create_fixture_db(db_path: Path, all_rows: list[dict]) -> None:
    with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            """
            CREATE TABLE market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                arrival_date TEXT NOT NULL,
                state TEXT NOT NULL,
                district TEXT NOT NULL,
                market TEXT NOT NULL,
                commodity TEXT NOT NULL,
                variety TEXT NOT NULL DEFAULT '',
                grade TEXT NOT NULL DEFAULT '',
                canonical_crop_id TEXT,
                canonical_market_id TEXT,
                min_price REAL NOT NULL,
                max_price REAL NOT NULL,
                modal_price REAL NOT NULL,
                price_unit TEXT NOT NULL,
                source_dataset_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                ingested_at TEXT NOT NULL,
                verification_status TEXT NOT NULL
            )
            """
        )
        for r in all_rows:
            conn.execute(
                """
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                    price_unit, source_dataset_id, source_name, ingested_at, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["arrival_date"], r["state"], r["district"], r["market"], r["commodity"],
                    r["variety"], r["grade"], r["canonical_crop_id"], r["canonical_market_id"],
                    r["min_price"], r["max_price"], r["modal_price"], r["price_unit"],
                    r["source_dataset_id"], r["source_name"], r["ingested_at"], r["verification_status"],
                ),
            )


class Phase3E6StatisticalForecastTests(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = StatisticalForecastService()

    def test_chronological_sort_invalid_rows_and_no_valid_observations(self) -> None:
        rows = _make_obs(60)
        # Inject invalid rows (bad date, zero price, negative price, None price)
        invalid_rows = [
            {**rows[0], "arrival_date": "bad-date"},
            {**rows[1], "modal_price": 0.0},
            {**rows[2], "modal_price": -100.0},
            {**rows[3], "modal_price": None},
        ]
        # Reverse valid rows to verify deterministic chronological sorting
        res_sorted = self.svc.forecast_from_observations(
            rows, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="fixed"
        )
        res_rev_with_bad = self.svc.forecast_from_observations(
            list(reversed(rows)) + invalid_rows,
            canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="fixed",
        )
        self.assertEqual(res_sorted["forecast_value"], res_rev_with_bad["forecast_value"])
        self.assertEqual(res_rev_with_bad["source_provenance"]["data_classification"], "HISTORICAL_OBSERVATION")
        self.assertFalse(res_rev_with_bad["source_provenance"]["is_synthetic"])

        # All invalid -> NO_VALID_OBSERVATIONS
        res_no_valid = self.svc.forecast_from_observations(
            invalid_rows, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        self.assertEqual(res_no_valid["status"], "NO_VALID_OBSERVATIONS")
        self.assertIsNone(res_no_valid["forecast_value"])

        # Mixed units -> safely rejected
        mixed = list(rows)
        mixed[10] = {**mixed[10], "price_unit": "USD/mt"}
        res_mixed = self.svc.forecast_from_observations(
            mixed, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        self.assertEqual(res_mixed["status"], "INSUFFICIENT_DATA")
        self.assertIn("mixed price units", res_mixed["ineligibility_reason"].lower())

    def test_eligibility_49_vs_50_and_gap_exclusion(self) -> None:
        rows_49 = _make_obs(49)
        r49 = self.svc.forecast_from_observations(
            rows_49, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        self.assertEqual(r49["status"], "INSUFFICIENT_DATA")
        self.assertIsNone(r49["forecast_value"])

        # 50 obs: proceeds past >=50 check! h=1 has 20 validation origins (>=20 -> FORECAST_AVAILABLE),
        # while h=3 (18 origins < 20) and h=7 (14 origins < 20) return INSUFFICIENT_VALIDATION_EVIDENCE
        rows_50 = _make_obs(50)
        r50_h1 = self.svc.forecast_from_observations(
            rows_50, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        r50_h3 = self.svc.forecast_from_observations(
            rows_50, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=3
        )
        r50_h7 = self.svc.forecast_from_observations(
            rows_50, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=7
        )
        self.assertEqual(r50_h1["status"], "FORECAST_AVAILABLE")
        self.assertEqual(r50_h1["validation_origin_count"], 20)
        # 20 calibration errors < 30 min_calibration_errors -> interval UNAVAILABLE!
        self.assertEqual(r50_h1["prediction_interval_status"], "UNAVAILABLE_INSUFFICIENT_ERRORS")
        self.assertIsNone(r50_h1["prediction_interval_lower"])
        self.assertEqual(r50_h3["status"], "INSUFFICIENT_VALIDATION_EVIDENCE")
        self.assertEqual(r50_h7["status"], "INSUFFICIENT_VALIDATION_EVIDENCE")

        # Insufficient history for horizon when initial_training_window > N - h - 1
        cfg_high_w = StatisticalForecastConfig(min_observations=50, initial_training_window=48)
        svc_hw = StatisticalForecastService(config=cfg_high_w)
        r_hist = svc_hw.forecast_from_observations(
            rows_50, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=7
        )
        self.assertEqual(r_hist["status"], "INSUFFICIENT_HISTORY_FOR_HORIZON")

        # Tail >14-day gap triggers GAP_EXCLUSION cleanly (no silent bridging)
        rows_gap = _make_obs(65, gap_after_idx={63: 18})
        r_gap = self.svc.forecast_from_observations(
            rows_gap, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        self.assertEqual(r_gap["status"], "GAP_EXCLUSION")
        self.assertIsNone(r_gap["forecast_value"])

    def test_exact_forecasts_causal_selection_ties_and_reproducibility(self) -> None:
        # High oscillation -> rolling_mean_3 decisively beats naive_last
        rows_osc = _make_obs(70, osc_amplitude=100.0, step_days=2)
        res_h1 = self.svc.forecast_from_observations(
            rows_osc, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="ts"
        )
        self.assertEqual(res_h1["status"], "FORECAST_AVAILABLE")
        self.assertEqual(res_h1["selected_method"], "rolling_mean_3")
        self.assertEqual(res_h1["selection_status"], "VALIDATED_WINNER")
        expected_rm3 = sum(r["modal_price"] for r in rows_osc[-3:]) / 3.0
        self.assertAlmostEqual(res_h1["forecast_value"], expected_rm3, places=4)
        self.assertEqual(res_h1["estimated_target_calendar_days_median"], 2.0)

        # Constant series -> exact MAE tie (0.0 vs 0.0) -> conservative fallback to naive_last
        rows_const = _make_obs(65, osc_amplitude=0.0)
        for r in rows_const:
            r["modal_price"] = 2500.0
        r_tie = self.svc.forecast_from_observations(
            rows_const, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="ts"
        )
        self.assertEqual(r_tie["selected_method"], "naive_last")
        self.assertEqual(r_tie["selection_status"], "CONSERVATIVE_FALLBACK_EXACT_TIE")
        self.assertAlmostEqual(r_tie["forecast_value"], 2500.0, places=4)

        # Monotonic linear trend -> naive_last is closer than 3-day lagged average
        rows_trend = _make_obs(65, osc_amplitude=0.0)
        for i, r in enumerate(rows_trend):
            r["modal_price"] = 2000.0 + i * 25.0
        r_trend = self.svc.forecast_from_observations(
            rows_trend, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="ts"
        )
        self.assertEqual(r_trend["selected_method"], "naive_last")
        self.assertEqual(r_trend["selection_status"], "VALIDATED_WINNER")
        self.assertAlmostEqual(r_trend["forecast_value"], rows_trend[-1]["modal_price"], places=4)

        # Reproducibility
        res_h1_again = self.svc.forecast_from_observations(
            rows_osc, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1, generated_at="ts"
        )
        self.assertEqual(json.dumps(res_h1, sort_keys=True), json.dumps(res_h1_again, sort_keys=True))

    def test_empirical_error_bands_quantiles_and_negative_lower_bound(self) -> None:
        # 68 rows: first 62 oscillate 300 -> 50 -> 50 so negative residuals appear in p10,
        # final 6 rows steady at 50.0 so forecast at origin is 50.0 and 50.0 + q10 < 0.0.
        rows = _make_obs(68, base=50.0, osc_amplitude=0.0)
        for i in range(62):
            rows[i]["modal_price"] = 300.0 if i % 3 == 0 else 50.0
        for i in range(62, 68):
            rows[i]["modal_price"] = 50.0
        res = self.svc.forecast_from_observations(
            rows, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=1
        )
        self.assertEqual(res["status"], "FORECAST_AVAILABLE")
        self.assertEqual(res["prediction_interval_status"], "AVAILABLE_EMPIRICAL_QUANTILE")
        self.assertGreaterEqual(res["interval_error_sample_count"], 30)
        self.assertLess(res["prediction_interval_lower"], 0.0)  # Verified NOT silently clamped to 0!

        # Verify exact empirical quantile arithmetic for rolling_mean_3 on an oscillating fixture
        rows_osc = _make_obs(70, base=2400.0, osc_amplitude=100.0)
        res_osc = self.svc.forecast_from_observations(
            rows_osc, canonical_crop_id="wheat", market_id="mkt", variety="Wheat", grade="FAQ", horizon_steps=3
        )
        self.assertEqual(res_osc["selected_method"], "rolling_mean_3")
        self.assertEqual(res_osc["interval_error_sample_count"], len(rows_osc) - 30 - 2)
        # Manually compute out-of-sample signed errors for rolling_mean_3 at h=3
        modals = [r["modal_price"] for r in rows_osc]
        oos_errs = [modals[k + 3] - sum(modals[k - 2 : k + 1]) / 3.0 for k in range(29, len(modals) - 3)]
        exp_low = res_osc["forecast_value"] + float(np.percentile(oos_errs, 10.0, method="linear"))
        exp_high = res_osc["forecast_value"] + float(np.percentile(oos_errs, 90.0, method="linear"))
        self.assertAlmostEqual(res_osc["prediction_interval_lower"], exp_low, places=3)
        self.assertAlmostEqual(res_osc["prediction_interval_upper"], exp_high, places=3)

    def test_sqlite_isolation_and_fastapi_endpoints(self) -> None:
        rows_faq = _make_obs(70, variety="Wheat", grade="FAQ", osc_amplitude=80.0)
        rows_nonfaq = _make_obs(65, variety="Wheat", grade="Non-FAQ", base=2100.0, osc_amplitude=0.0)
        rows_short = _make_obs(35, market_id="mkt_short", market_name="Short APMC", variety="Local", grade="FAQ")

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "api_test.db"
            _create_fixture_db(db, rows_faq + rows_nonfaq + rows_short)
            test_svc = StatisticalForecastService(db_path=db)

            with patch.object(app_main, "statistical_forecast_service", test_svc):
                client = TestClient(app_main.app)

                # 1. Series list & filters
                r_list = client.get("/forecast/statistical/series")
                self.assertEqual(r_list.status_code, 200)
                body_list = r_list.json()
                self.assertEqual(body_list["total"], 3)

                r_elig = client.get("/forecast/statistical/series?eligible_only=true")
                self.assertEqual(r_elig.status_code, 200)
                self.assertEqual(r_elig.json()["total"], 2)

                # 2. Coverage endpoint consistency
                r_cov = client.get("/forecast/statistical/coverage")
                self.assertEqual(r_cov.status_code, 200)
                cov = r_cov.json()
                self.assertEqual(cov["total_verified_linked_series"], 3)
                self.assertEqual(cov["series_meeting_min_50_observations"], 2)
                self.assertEqual(cov["series_below_min_50_observations"], 1)
                self.assertEqual(cov["horizon_status_breakdown"]["h=1"]["FORECAST_AVAILABLE"], 2)
                self.assertEqual(cov["horizon_status_breakdown"]["h=1"]["INSUFFICIENT_DATA"], 1)

                # 3. Valid explicit variety & grade
                r_ok = client.get("/forecast/statistical/mkt_badnawar/wheat?variety=Wheat&grade=FAQ&h=1,3")
                self.assertEqual(r_ok.status_code, 200)
                ok_data = r_ok.json()
                self.assertEqual(ok_data["requested_horizons"], [1, 3])
                self.assertEqual(ok_data["forecasts"]["h=1"]["status"], "FORECAST_AVAILABLE")
                self.assertEqual(ok_data["forecasts"]["h=3"]["status"], "FORECAST_AVAILABLE")
                self.assertNotIn("C:\\", r_ok.text)
                self.assertNotIn("SELECT", r_ok.text)

                # 4. Ambiguous variety/grade (multiple exist -> 400)
                r_amb = client.get("/forecast/statistical/mkt_badnawar/wheat")
                self.assertEqual(r_amb.status_code, 400)
                self.assertIn("AMBIGUOUS_SERIES", r_amb.json()["detail"])

                # 5. Insufficient data (< 50 obs -> 200 with INSUFFICIENT_DATA)
                r_short = client.get("/forecast/statistical/mkt_short/wheat")
                self.assertEqual(r_short.status_code, 200)
                self.assertEqual(r_short.json()["forecasts"]["h=1"]["status"], "INSUFFICIENT_DATA")
                self.assertIsNone(r_short.json()["forecasts"]["h=1"]["forecast_value"])

                # 6. Invalid horizon -> 400
                r_bad_h = client.get("/forecast/statistical/mkt_badnawar/wheat?variety=Wheat&grade=FAQ&h=5")
                self.assertEqual(r_bad_h.status_code, 400)

                # 7. Missing series -> 404
                r_miss = client.get("/forecast/statistical/unknown_mkt/wheat")
                self.assertEqual(r_miss.status_code, 404)


if __name__ == "__main__":
    unittest.main()
