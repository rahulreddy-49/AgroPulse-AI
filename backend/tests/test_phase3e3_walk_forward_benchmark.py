"""Deterministic offline unit tests for Phase 3E.3 walk-forward benchmark harness.

Uses small explicit synthetic test fixtures only (clearly labeled); never touches production SQLite
or real-world experimental output directories.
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

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.walk_forward_benchmark import (
    BenchmarkConfig,
    _compute_metrics,
    build_causal_origin_features,
    fetch_series_records,
    run_outlier_sensitivity_analysis,
    run_series_walk_forward,
    sort_observations_chronologically,
    validate_series_quality,
)


def _make_synthetic_fixture_rows(
    count: int = 55,
    start_date: str = "2026-01-01",
    base_price: float = 10000.0,
    step_days: int = 1,
    gap_after_idx: dict[int, int] | None = None,
) -> list[dict]:
    """Build deterministic synthetic test fixture rows (test-only, never inserted into production DB)."""
    gap_after_idx = gap_after_idx or {}
    cur = date.fromisoformat(start_date)
    rows: list[dict] = []
    for i in range(count):
        price = base_price + (i * 15.0) + ((i % 4) * 50.0)
        rows.append(
            {
                "id": i + 1,
                "arrival_date": cur.isoformat(),
                "state": "TestState",
                "district": "TestDistrict",
                "market": "Test APMC",
                "commodity": "Turmeric",
                "variety": "Finger",
                "grade": "Local",
                "canonical_crop_id": "turmeric",
                "canonical_market_id": "test_market_1",
                "min_price": price - 500.0,
                "max_price": price + 500.0,
                "modal_price": price,
                "price_unit": "INR/quintal",
                "source_dataset_id": "synthetic_test_fixture",
                "source_name": "synthetic_test_fixture",
                "ingested_at": "2026-12-19T00:00:00Z",
                "verification_status": "verified_official",
            }
        )
        cur += timedelta(days=gap_after_idx.get(i, step_days))
    return rows


class Phase3E3WalkForwardBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = {
            "series_id": "synthetic_test_turmeric_finger",
            "tier": "TEST_FIXTURE",
            "canonical_crop_id": "turmeric",
            "canonical_market_id": "test_market_1",
            "market_display": "Test APMC",
            "variety": "Finger",
            "grade": "Local",
            "expected_unit": "INR/quintal",
            "initial_training_window": 30,
        }
        self.config = BenchmarkConfig(
            min_training_observations=20,
            default_initial_training_window=30,
            expanding_step=1,
            max_target_gap_days=14,
            min_eval_predictions=10,
            min_tree_training_samples=20,
        )

    def test_chronological_sorting_restores_date_order(self) -> None:
        rows = _make_synthetic_fixture_rows(count=50)
        reversed_rows = list(reversed(rows))
        sorted_rows = sort_observations_chronologically(reversed_rows)
        self.assertEqual([r["arrival_date"] for r in sorted_rows], [r["arrival_date"] for r in rows])

        res_orig = run_series_walk_forward(rows, self.spec, self.config)
        res_rev = run_series_walk_forward(reversed_rows, self.spec, self.config)
        self.assertTrue(res_orig["eligibility"]["input_was_pre_sorted"])
        self.assertFalse(res_rev["eligibility"]["input_was_pre_sorted"])
        self.assertEqual(res_orig["models"], res_rev["models"])

    def test_duplicate_target_date_fails_quality_gate(self) -> None:
        rows = _make_synthetic_fixture_rows(count=50)
        rows[25]["arrival_date"] = rows[24]["arrival_date"]
        elig = validate_series_quality(rows, self.spec, self.config)
        self.assertFalse(elig["eligible"])
        self.assertIn("duplicate_arrival_dates_detected", elig["reasons"])
        self.assertEqual(elig["duplicate_dates"], [rows[24]["arrival_date"]])

    def test_series_isolation_in_sqlite_fetch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "iso.db"
            with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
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
                rows_finger = _make_synthetic_fixture_rows(count=3, base_price=13000.0)
                rows_bulb = _make_synthetic_fixture_rows(count=3, base_price=11000.0)
                for idx, r in enumerate(rows_finger + rows_bulb, start=1):
                    variety = "Finger" if idx <= 3 else "Bulb"
                    conn.execute(
                        """
                        INSERT INTO market_observations VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                        """,
                        (
                            idx, r["arrival_date"], r["state"], r["district"], r["market"],
                            r["commodity"], variety, r["grade"], r["canonical_crop_id"],
                            r["canonical_market_id"], r["min_price"], r["max_price"],
                            r["modal_price"], r["price_unit"], r["source_dataset_id"],
                            r["source_name"], r["ingested_at"], r["verification_status"],
                        ),
                    )
            with contextlib.closing(sqlite3.connect(db_path)) as conn:
                conn.row_factory = sqlite3.Row
                fetched = fetch_series_records(conn, self.spec)
                self.assertEqual(len(fetched), 3)
                self.assertTrue(all(r["variety"] == "Finger" and r["modal_price"] >= 13000.0 for r in fetched))

    def test_14_day_transition_limit_excludes_long_gaps(self) -> None:
        # Inject a 25-day gap between index 35 and 36 (inside evaluation zone)
        rows = _make_synthetic_fixture_rows(count=55, gap_after_idx={35: 25})
        res = run_series_walk_forward(rows, self.spec, self.config)
        self.assertEqual(res["evaluation_window"]["excluded_folds_count"], 1)
        self.assertEqual(res["excluded_folds"][0]["gap_days"], 25)
        self.assertTrue(all(1 <= f["target_gap_days"] <= 14 for f in res["folds"]))

    def test_training_eval_separation_and_no_future_leakage_in_features_and_rf(self) -> None:
        rows = _make_synthetic_fixture_rows(count=55)

        # Build feature guard checks future rows
        with self.assertRaises(ValueError):
            build_causal_origin_features(rows[:10], origin_idx=5)

        # Baseline vs future-perturbed rows after index 34
        rows_perturbed = [dict(r) for r in rows]
        for j in range(36, len(rows_perturbed)):
            rows_perturbed[j]["modal_price"] = 999999.0

        res_base = run_series_walk_forward(rows, self.spec, self.config)
        res_pert = run_series_walk_forward(rows_perturbed, self.spec, self.config)

        # Every fold before target_idx=36 (i.e. fold_index <= 5 -> origin_idx <= 34) MUST have identical predictions
        # (including RF fitted strictly on training pairs ending at origin_idx <= 34)
        for fold_idx in range(6):
            self.assertEqual(
                res_base["folds"][fold_idx]["predictions"],
                res_pert["folds"][fold_idx]["predictions"],
            )
            self.assertLess(
                res_base["folds"][fold_idx]["forecast_origin_date"],
                res_base["folds"][fold_idx]["evaluation_date"],
            )
            self.assertEqual(
                res_base["folds"][fold_idx]["train_end_date"],
                res_base["folds"][fold_idx]["forecast_origin_date"],
            )

    def test_naive_and_rolling_mean_exact_calculations(self) -> None:
        rows = _make_synthetic_fixture_rows(count=45)
        res = run_series_walk_forward(rows, self.spec, self.config)
        f0 = res["folds"][0]
        origin_idx = 29  # initial_training_window - 1
        expected_naive = rows[origin_idx]["modal_price"]
        expected_rm3 = sum(rows[k]["modal_price"] for k in range(origin_idx - 2, origin_idx + 1)) / 3.0
        expected_rm5 = sum(rows[k]["modal_price"] for k in range(origin_idx - 4, origin_idx + 1)) / 5.0
        expected_rm7 = sum(rows[k]["modal_price"] for k in range(origin_idx - 6, origin_idx + 1)) / 7.0
        self.assertAlmostEqual(f0["predictions"]["naive_last"], expected_naive, places=4)
        self.assertAlmostEqual(f0["predictions"]["rolling_mean_3"], expected_rm3, places=4)
        self.assertAlmostEqual(f0["predictions"]["rolling_mean_5"], expected_rm5, places=4)
        self.assertAlmostEqual(f0["predictions"]["rolling_mean_7"], expected_rm7, places=4)

    def test_tree_preprocessing_scaler_fit_inside_each_fold(self) -> None:
        rows = _make_synthetic_fixture_rows(count=45)
        seen_train_lengths: list[int] = []
        from sklearn.preprocessing import StandardScaler as RealScaler

        orig_fit_transform = RealScaler.fit_transform

        def spy_fit_transform(self_scaler, X, y=None, **fit_params):
            seen_train_lengths.append(len(X))
            return orig_fit_transform(self_scaler, X, y, **fit_params)

        with patch.object(RealScaler, "fit_transform", autospec=True, side_effect=spy_fit_transform):
            res = run_series_walk_forward(rows, self.spec, self.config)

        # Must fit scaler once per fold, with strictly growing training count (by 1 each 1-day step)
        self.assertEqual(len(seen_train_lengths), len(res["folds"]))
        self.assertEqual(seen_train_lengths, list(range(seen_train_lengths[0], seen_train_lengths[0] + len(res["folds"]))))
        self.assertLess(seen_train_lengths[-1], len(rows))

    def test_mase_and_zero_near_zero_target_handling(self) -> None:
        # Constant naive denom == 0 -> mase must safely be None
        m_zero_denom = _compute_metrics(
            y_true=[100.0, 120.0],
            y_pred=[110.0, 110.0],
            naive_pred=[100.0, 100.0],
            mase_denom=0.0,
            config=self.config,
        )
        self.assertIsNone(m_zero_denom["mase"])
        self.assertEqual(m_zero_denom["mase_note"], "zero_or_unavailable_naive_scale_denominator")

        # Zero / near-zero actual price -> MAPE and MdAPE omitted safely
        m_zero_target = _compute_metrics(
            y_true=[0.5, 100.0],
            y_pred=[2.0, 110.0],
            naive_pred=[1.0, 100.0],
            mase_denom=10.0,
            config=self.config,
        )
        self.assertIsNone(m_zero_target["mape_pct"])
        self.assertIsNone(m_zero_target["mdape_pct"])
        self.assertIn("zero_or_near_zero_target", m_zero_target["percentage_metric_note"])

        # Valid positive case: MAE = (10+10)/2 = 10, denom = 5 -> MASE = 2.0
        m_valid = _compute_metrics(
            y_true=[100.0, 200.0],
            y_pred=[110.0, 190.0],
            naive_pred=[90.0, 180.0],
            mase_denom=5.0,
            config=self.config,
        )
        self.assertAlmostEqual(m_valid["mae"], 10.0, places=4)
        self.assertAlmostEqual(m_valid["mase"], 2.0, places=4)

    def test_outlier_sensitivity_preserves_original_data_and_reports_both(self) -> None:
        rows = _make_synthetic_fixture_rows(count=50, start_date="2026-06-01")
        anomaly_date = rows[35]["arrival_date"]
        rows[35]["max_price"] = 171735.0
        sens = run_outlier_sensitivity_analysis(rows, self.spec, anomaly_date=anomaly_date, config=self.config)
        self.assertEqual(sens["price_distribution_with_record"]["count"], 50)
        self.assertEqual(sens["price_distribution_without_record"]["count"], 49)
        self.assertEqual(sens["price_distribution_with_record"]["max_price_range"][1], 171735.0)
        self.assertLess(sens["price_distribution_without_record"]["max_price_range"][1], 20000.0)
        self.assertEqual(len(rows), 50)

    def test_insufficient_data_eligibility_and_reproducibility(self) -> None:
        short_rows = _make_synthetic_fixture_rows(count=15)
        res_short = run_series_walk_forward(short_rows, self.spec, self.config)
        self.assertFalse(res_short["eligibility"]["eligible"])
        self.assertEqual(res_short["conclusion"], "INELIGIBLE")

        # Secondary tree-ineligible test (< min_tree_training_samples) and seasonal NOT_EVALUATED (< 730d)
        mid_rows = _make_synthetic_fixture_rows(count=42)
        strict_rf_cfg = BenchmarkConfig(
            min_training_observations=20,
            default_initial_training_window=30,
            min_eval_predictions=10,
            min_tree_training_samples=40,
        )
        res_mid = run_series_walk_forward(mid_rows, self.spec, strict_rf_cfg)
        self.assertEqual(res_mid["models"]["seasonal_naive"]["status"], "NOT_EVALUATED")
        self.assertEqual(res_mid["models"]["rf_baseline"]["status"], "NOT_EVALUATED")

        # Reproducibility across two identical runs
        full_rows = _make_synthetic_fixture_rows(count=55)
        run1 = run_series_walk_forward(full_rows, self.spec, self.config)
        run2 = run_series_walk_forward(full_rows, self.spec, self.config)
        self.assertEqual(json.dumps(run1, sort_keys=True), json.dumps(run2, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
