# AgroPulse-AI — Forecasting Benchmarks Summary (Phases 3E.1 – 3E.6)

Canonical machine-readable experiment files remain preserved in `backend/experiments/phase_3e_3/`, `phase_3e_4/`, `phase_3e_5/`, and `phase_3e_6/`.

## 1. Phase 3E.3 — Single-Series Causal Walk-Forward Baseline
Reproducible runner: `backend/cli_run_benchmark_3e3.py` (`walk_forward_benchmark.py`).
- **Turmeric Nizamabad Finger/Local (`rolling_mean_3` best):** `naive_last` MAE `740.42` (`3.16%` MdAPE) vs `rolling_mean_3` MAE **`723.39`** (`3.08%` MdAPE, `+2.30%` MAE gain); RF baseline `872.38` (`-17.82%`).
- **Turmeric Nizamabad Bulb/Local (`rolling_mean_3` best):** `naive_last` MAE `1,033.93` vs `rolling_mean_3` MAE **`929.03`** (`+10.15%`).
- **Wheat Abohar Other/FAQ (`naive_last` best):** `naive_last` MAE **`31.05`** (`0.39%` MdAPE); rolling means degraded accuracy (`-10.25%` to `-18.76%`).
- **Wheat Nawanshahar Medium/FAQ:** `rolling_mean_5` MAE **`43.52`** (`+32.20%`), `rolling_mean_3` `51.51` (`+19.76%`) vs `naive_last` `64.20`.

## 2. Phase 3E.4 — Residual Forecasting & Weather Feature Ablation
Reproducible runner: `backend/cli_run_benchmark_3e4.py` (`residual_benchmark.py`).
- Tested Ridge (`alpha=1, 10, 100`) and shallow RandomForest (`rf_residual_d3`) predicting price residuals with lagged NASA POWER weather features vs `rolling_mean_3`.
- **Finding:** Every ML/weather configuration either degraded MAE or yielded 95% paired block-bootstrap confidence intervals including zero (`INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` / `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3`). Weather features were excluded from production statistical forecasts.

## 3. Phase 3E.5 & 3E.6 — Multi-Market Multi-Horizon Validation & API Contract
Reproducible runner: `backend/cli_run_benchmark_3e5.py` (`multi_horizon_benchmark.py`).
- **Wheat Stronger Candidates (`8` series):**
  - `h=1`: Mean naive MAE `52.81` vs `rolling_mean_3` **`49.81`** (`beats naive 5/8`, `CI95 excl-0: 2/8`)
  - `h=3`: Mean naive MAE `62.70` vs `rolling_mean_3` **`58.84`** (`beats naive 6/8`, `CI95 excl-0: 5/8`)
  - `h=7`: Mean naive MAE `76.69` vs `rolling_mean_3` **`70.99`** (`beats naive 7/8`, `CI95 excl-0: 6/8`)
- **Production Rules Locked (`StatisticalForecastService`):** Minimum `50` valid observations, max trailing gap `<=14` days, `>=20` comparable walk-forward origins, strict `(market_id, crop_id, variety, grade)` isolation, `1%` conservative selection threshold favoring `naive_last`, and empirical `p10–p90` intervals. Current eligible production series: `12` at `h=1,3` and `11` at `h=7` across `153` linked series (`3,120` verified linked observations).
