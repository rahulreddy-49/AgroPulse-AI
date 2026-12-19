"""Deterministic offline unit tests for Phase 3E.4 residual forecasting & weather ablation."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.residual_benchmark import (
    ResidualConfig,
    compute_baseline_value,
    compute_lagged_weather_features,
    evaluate_residual_model_suite,
    moving_block_bootstrap_paired_diff,
)
from services.walk_forward_benchmark import BenchmarkConfig, run_series_walk_forward


def _make_synthetic_rows(count: int = 50, base: float = 12000.0) -> list[dict]:
    """Synthetic test-only price series (never inserted into SQLite or real-world outputs)."""
    cur = date(2026, 2, 1)
    rows = []
    for i in range(count):
        p = base + (i * 12.0) + ((i % 3) * 40.0)
        rows.append(
            {
                "id": i + 1,
                "arrival_date": (cur + timedelta(days=i)).isoformat(),
                "state": "TestState",
                "district": "TestDistrict",
                "market": "Test APMC",
                "commodity": "Turmeric",
                "variety": "Finger",
                "grade": "Local",
                "canonical_crop_id": "turmeric",
                "canonical_market_id": "test_mkt",
                "min_price": p - 300.0,
                "max_price": p + 300.0,
                "modal_price": p,
                "price_unit": "INR/quintal",
                "source_dataset_id": "synthetic_test",
                "source_name": "synthetic_test",
                "ingested_at": "2026-12-19T00:00:00Z",
                "verification_status": "verified_official",
            }
        )
    return rows


def _make_synthetic_weather(start: str = "2026-01-01", days: int = 120) -> dict:
    d0 = date.fromisoformat(start)
    vals = {}
    for i in range(days):
        ds = (d0 + timedelta(days=i)).isoformat()
        vals[("T2M", ds)] = 28.0 + (i % 5)
        vals[("PRECTOTCORR", ds)] = 1.5 if i % 4 == 0 else 0.0
        vals[("RH2M", ds)] = 55.0 + (i % 6)
    return {"values": vals}


class Phase3E4ResidualBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = {
            "series_id": "synthetic_3e4_turmeric",
            "tier": "TEST_FIXTURE",
            "canonical_crop_id": "turmeric",
            "canonical_market_id": "test_mkt",
            "market_display": "Test APMC",
            "variety": "Finger",
            "grade": "Local",
            "expected_unit": "INR/quintal",
            "initial_training_window": 30,
        }
        self.b_cfg = BenchmarkConfig(
            min_training_observations=20,
            default_initial_training_window=30,
            min_eval_predictions=10,
            min_tree_training_samples=20,
        )
        self.r_cfg = ResidualConfig(
            ridge_alphas=(10.0,),
            rf_n_estimators=20,
            rf_max_depth=3,
            rf_min_samples_leaf=5,
            block_bootstrap_block_size=5,
            block_bootstrap_samples=200,
        )

    def test_residual_target_and_zero_residual_exact_reproduction(self) -> None:
        rows = _make_synthetic_rows(50)
        res_3e3 = run_series_walk_forward(rows, self.spec, self.b_cfg)
        res_3e4 = evaluate_residual_model_suite(rows, self.spec, self.b_cfg, self.r_cfg, weather_ablation_key="W0")

        # Verify residual calculation on Fold 0
        f0 = res_3e4["formulations"]["rolling_mean_3_residual"]["folds"][0]
        expected_base = sum(r["modal_price"] for r in rows[27:30]) / 3.0
        self.assertAlmostEqual(f0["baseline_prediction"], expected_base, places=4)
        self.assertAlmostEqual(f0["actual_residual"], rows[30]["modal_price"] - expected_base, places=4)

        # Zero-residual matches naive_last and rolling_mean_3 bit-for-bit
        naive_mae_3e3 = res_3e3["models"]["naive_last"]["mae"]
        rm3_mae_3e3 = res_3e3["models"]["rolling_mean_3"]["mae"]
        self.assertAlmostEqual(
            res_3e4["formulations"]["naive_last_residual"]["models"]["zero_residual"]["mae"],
            naive_mae_3e3,
            places=4,
        )
        self.assertAlmostEqual(
            res_3e4["formulations"]["rolling_mean_3_residual"]["models"]["zero_residual"]["mae"],
            rm3_mae_3e3,
            places=4,
        )

    def test_causal_features_and_no_future_leakage_across_ridge_and_tree(self) -> None:
        rows = _make_synthetic_rows(50)
        rows_pert = [dict(r) for r in rows]
        for j in range(36, 50):
            rows_pert[j]["modal_price"] = 888888.0

        res_base = evaluate_residual_model_suite(rows, self.spec, self.b_cfg, self.r_cfg)
        res_pert = evaluate_residual_model_suite(rows_pert, self.spec, self.b_cfg, self.r_cfg)

        f_base = res_base["formulations"]["rolling_mean_3_residual"]["folds"]
        f_pert = res_pert["formulations"]["rolling_mean_3_residual"]["folds"]
        # First 6 folds (origins 29..34, targets 30..35) MUST be 100% identical despite perturbations >= idx 36
        for idx in range(6):
            self.assertEqual(f_base[idx]["models"], f_pert[idx]["models"])

    def test_ridge_and_tree_preprocessing_fitted_inside_training_folds(self) -> None:
        rows = _make_synthetic_rows(45)
        fit_sizes: list[int] = []
        from sklearn.preprocessing import StandardScaler as RealScaler

        orig_fit_transform = RealScaler.fit_transform

        def spy_fit_transform(self_s, X, y=None, **kw):
            fit_sizes.append(len(X))
            return orig_fit_transform(self_s, X, y, **kw)

        specs = [{"id": "zero_residual", "kind": "zero"}, {"id": "ridge_a10", "kind": "ridge", "alpha": 10.0}]
        with patch.object(RealScaler, "fit_transform", autospec=True, side_effect=spy_fit_transform):
            res = evaluate_residual_model_suite(
                rows, self.spec, self.b_cfg, self.r_cfg, model_specs=specs, formulations=("rolling_mean_3_residual",)
            )
        n_folds = res["formulations"]["rolling_mean_3_residual"]["n_valid_folds"]
        self.assertEqual(len(fit_sizes), n_folds)
        self.assertTrue(all(s < len(rows) for s in fit_sizes))
        self.assertEqual(fit_sizes, sorted(fit_sizes))

    def test_weather_lag_availability_sentinel_rejection_and_no_interpolation(self) -> None:
        wx = _make_synthetic_weather("2026-01-01", 80)
        # Inject -999.0 fill sentinel on 2026-02-26 and remove 2026-02-27
        wx["values"][("T2M", "2026-02-26")] = -999.0
        del wx["values"][("PRECTOTCORR", "2026-02-27")]

        # Cutoff for origin=2026-03-02 with lag=4 is 2026-02-26 -> window [2026-02-20..2026-02-26] -> missing sentinel!
        feats_missing, status_missing = compute_lagged_weather_features(wx["values"], "2026-03-02", lag_days=4, window_days=7)
        self.assertIsNone(feats_missing)
        self.assertIn("incomplete_window", status_missing)

        # Earlier origin 2026-02-28 -> cutoff 2026-02-24 -> complete clean window [2026-02-18..2026-02-24]
        feats_ok, status_ok = compute_lagged_weather_features(wx["values"], "2026-02-28", lag_days=4, window_days=7)
        self.assertIsNotNone(feats_ok)
        self.assertIn("complete_window", status_ok)

        # End-to-end weather ablation excludes missing evaluation origin explicitly without interpolating
        rows = _make_synthetic_rows(45)
        res_wx = evaluate_residual_model_suite(
            rows,
            self.spec,
            self.b_cfg,
            self.r_cfg,
            weather_data=wx,
            weather_ablation_key="W4",
            model_specs=[{"id": "zero_residual", "kind": "zero"}, {"id": "ridge_a10", "kind": "ridge", "alpha": 10.0}],
            formulations=("rolling_mean_3_residual",),
        )
        form_res = res_wx["formulations"]["rolling_mean_3_residual"]
        self.assertGreaterEqual(len(form_res["weather_missing_excluded_folds"]), 1)

    def test_paired_comparison_bootstrap_outlier_insufficient_and_reproducibility(self) -> None:
        # Moving block bootstrap
        boot = moving_block_bootstrap_paired_diff([-10.0, -5.0, -2.0, 1.0] * 10, block_size=5, n_boot=300, seed=42)
        self.assertIn("ci_95_low", boot)
        self.assertLess(boot["ci_95_low"], boot["ci_95_high"])

        # Insufficient data
        short_rows = _make_synthetic_rows(15)
        res_short = evaluate_residual_model_suite(short_rows, self.spec, self.b_cfg, self.r_cfg)
        self.assertEqual(res_short["conclusion"], "INELIGIBLE")

        # Reproducibility + outlier preservation sensitivity
        rows = _make_synthetic_rows(50)
        rows[35]["max_price"] = 171735.0
        r1 = evaluate_residual_model_suite(rows, self.spec, self.b_cfg, self.r_cfg, formulations=("rolling_mean_3_residual",))
        r2 = evaluate_residual_model_suite(rows, self.spec, self.b_cfg, self.r_cfg, formulations=("rolling_mean_3_residual",))
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))

        # Removing row 35 reduces folds by 1 without modifying original rows list
        rows_wo = [r for i, r in enumerate(rows) if i != 35]
        r_wo = evaluate_residual_model_suite(rows_wo, self.spec, self.b_cfg, self.r_cfg, formulations=("rolling_mean_3_residual",))
        self.assertEqual(len(rows), 50)
        self.assertEqual(
            r1["formulations"]["rolling_mean_3_residual"]["n_valid_folds"] - 1,
            r_wo["formulations"]["rolling_mean_3_residual"]["n_valid_folds"],
        )


if __name__ == "__main__":
    unittest.main()
