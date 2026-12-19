# Phase 3E.3 — Walk-Forward Forecasting Benchmark Harness Report

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Branch / Initial HEAD:** `main` @ `6edc7834b4e527bd6a7ca8e49571e6633fd4fff2`

---

## Mandatory Final Safety Status

- `REAL_WORLD_OBSERVATIONS_ONLY = TRUE`
- `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `SYNTHETIC_PRODUCTION_DATA = PROHIBITED`
- `PRODUCTION_MODEL_MODIFIED = FALSE`
- `PRODUCTION_DATABASE_MODIFIED = FALSE`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Executive Summary & Core Empirical Finding

Phase 3E.3 implemented a strictly read-only, leakage-safe expanding-window chronological benchmark harness (`backend/services/walk_forward_benchmark.py` and `backend/cli_run_benchmark_3e3.py`) across the four verified real-world AGMARKNET series (`INR/quintal` `modal_price`, next observed market event within `<= 14` calendar days).

**Key Finding:** On the two long primary Turmeric series (`N=219` Finger/Local, `159` folds; `N=210` Bulb/Local, `150` folds), **simple 3-observation trailing mean (`rolling_mean_3`) outperforms both `naive_last` (`+2.30%` MAE / `+10.72%` RMSE on Finger; `+10.15%` MAE / `+17.03%` RMSE on Bulb) and the causal direct-level `RandomForestRegressor` (`rf_baseline`), which underperforms `naive_last` (`-17.82%` MAE on Finger; `-2.05%` MAE on Bulb) because tree ensembles struggle with trending/regime-shifted price levels.**

This confirms empirically why simple chronological baselines must beat or guide any future ML modeling before considering production adoption.

---

## 2. Recalculated Target-Series Coverage & Quality Gates (`PHASE_3E_3_SERIES_ELIGIBILITY.json`)

All four series were queried strictly read-only from `market_observations` (`SQLite SHA-256: EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`) and kept strictly isolated by `(canonical_crop_id, canonical_market_id, variety, grade)`:

| Series ID | Tier | Rows / Distinct Dates | Span | Max Gap | Gaps `>14d` | Valid Eval Folds (`<=14d`) | Excluded `>14d` | Modal Price Range (`INR/qtl`) | Quality Gate Status |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `turmeric_nizamabad_finger_local` | `PRIMARY_BENCHMARK` | `219 / 219` (`0` dup) | `2025-11-06..2026-12-18` (`407d`) | `11d` | `0` | **`159`** (`W=60`) | `0` | `10,001–24,200` (med `13,695`) | `ELIGIBLE` |
| `turmeric_nizamabad_bulb_local` | `PRIMARY_BENCHMARK` | `210 / 210` (`0` dup) | `2025-11-06..2026-12-18` (`407d`) | `11d` | `0` | **`150`** (`W=60`) | `0` | `9,009–22,551` (med `12,500`) | `ELIGIBLE` |
| `wheat_abohar_other_faq` | `SECONDARY_CANDIDATE` | `95 / 95` (`0` dup) | `2025-11-19..2026-10-06` (`321d`) | `29d` | `2` (`29d`, `25d`) | **`64`** (`W=30`) | `1` | `2,395–2,745` (med `2,585`) | `ELIGIBLE` *(Low-conf secondary)* |
| `wheat_nawanshahar_medium_faq` | `SECONDARY_CANDIDATE` | `73 / 73` (`0` dup) | `2025-11-07..2026-12-18` (`406d`) | `67d` | `5` (up to `67d`) | **`41`** (`W=30`) | `2` | `2,430–2,980` (med `2,595`) | `ELIGIBLE` *(Low-conf secondary)* |

---

## 3. Outlier Investigation (`2026-07-07` Nizamabad Finger/Local)

- **Observation (`id=9905`, `2026-07-07`):** `min_price = 10079.0`, **`max_price = 171735.0`** (`max/min = 17.04x`), `modal_price = 13540.0`.
- **Neighboring Context:** `2026-07-06` (`min=9000, max=17508, modal=13550`) and `2026-07-08` (`min=9009, max=18002, modal=14160`). Thus `max_price=171735.0` is an isolated upstream `max_price` data-entry outlier (~10x expected), while **`modal_price=13540.0` is completely consistent with adjacent market days**.
- **Production Preservation & Sensitivity Analysis:** The record was preserved untouched. Removing `2026-07-07` drops `max_price` range `[10001, 171735] -> [10001, 28506]` and `max_price_stdev` `11081.85 -> 3740.12`, whereas `modal_price_mean` shifts negligibly (`14976.88 -> 14983.47`). Because `min_price` and `max_price` are strictly barred from targets and features, primary benchmark MAE/RMSE shifts only trivially across `159` vs `158` folds (`naive_last` MAE `740.42 -> 744.98`, `rolling_mean_3` MAE `723.39 -> 726.95`, `rf_baseline` MAE `872.38 -> 857.84`), preserving identical model ranking (`rolling_mean_3` best; `rf_baseline` worst).

---

## 4. Walk-Forward Methodology & Eligibility Thresholds

- **Horizon & Target:** Next observed `modal_price` (`INR/quintal`) strictly when `1 <= (evaluation_date - forecast_origin_date).days <= 14`. Any transition `> 14` days is excluded (`excluded_folds`) rather than treated as a one-step forecast.
- **Expanding Window Design (`step = 1`):**
  - Primary Turmeric (`N >= 150`): `initial_training_window = 60` (`55` initial causal supervised pairs `(k -> k+1)` at Fold 0, exceeding `min_tree_training_samples = 40`).
  - Secondary Wheat (`N < 150`): `initial_training_window = 30` (`24` pairs at Fold 0 for Abohar, `23` for Nawanshahar -> both `< 40` threshold). Therefore `rf_baseline` is **`NOT_EVALUATED`** on Wheat (`INSUFFICIENT_EVIDENCE_FOR_ML_CONCLUSION`), and only statistical persistence/smoothing baselines are benchmarked.
- **Seasonal Naive Eligibility:** Marked **`NOT_EVALUATED`** across all four series because maximum calendar spans (`321–407` days) cover less than two complete annual cycles (`< 730` days).
- **RF Preprocessing Scope:** `Pipeline([SimpleImputer(median), StandardScaler(), RandomForestRegressor(n_estimators=50, max_depth=4, min_samples_leaf=5, random_state=42, n_jobs=1)])` is instantiated and fit **inside each expanding chronological fold** on strictly causal origin features (`lag_1_price`, `lag_2_price`, `lag_3_price`, `rolling_mean_3`, `rolling_mean_5`, `rolling_std_5`, `days_since_prev_obs`, `origin_month`).

---

## 5. Per-Series Benchmark Comparison (`PHASE_3E_3_BENCHMARK_METRICS.json`)

### A. Primary Series: `turmeric_nizamabad_finger_local` (`159` folds, `2026-03-11..2026-12-17` -> `2026-03-13..2026-12-18`)
| Model | Status | MAE (`INR/qtl`) | RMSE (`INR/qtl`) | MASE | MAPE | MdAPE | MAE vs Naive |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rolling_mean_3` *(Best)*** | `EVALUATED` | **`723.39`** | **`1036.03`** | **`1.1911`** | `4.52%` | `3.08%` | **`+2.30%`** |
| `naive_last` | `EVALUATED` | `740.42` | `1160.39` | `1.2192` | `4.56%` | `3.16%` | `0.00%` |
| `rolling_mean_5` | `EVALUATED` | `759.31` | `1092.52` | `1.2503` | `4.70%` | `3.25%` | `-2.55%` |
| `rolling_mean_7` | `EVALUATED` | `802.88` | `1151.85` | `1.3220` | `4.94%` | `3.48%` | `-8.44%` |
| `rf_baseline` | `EVALUATED` | `872.38` | `1267.06` | `1.4364` | `5.26%` | `3.70%` | `-17.82%` |
| `seasonal_naive` | `NOT_EVALUATED` | — | — | — | — | — | `< 730d` span |

### B. Primary Series: `turmeric_nizamabad_bulb_local` (`150` folds, `2026-03-09..2026-12-17` -> `2026-03-10..2026-12-18`)
| Model | Status | MAE (`INR/qtl`) | RMSE (`INR/qtl`) | MASE | MAPE | MdAPE | MAE vs Naive |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rolling_mean_3` *(Best)*** | `EVALUATED` | **`929.03`** | **`1376.87`** | **`1.3188`** | `6.73%` | `4.43%` | **`+10.15%`** |
| `rolling_mean_5` | `EVALUATED` | `985.31` | `1437.17` | `1.3986` | `7.11%` | `5.42%` | `+4.70%` |
| `rolling_mean_7` | `EVALUATED` | `1022.08` | `1493.58` | `1.4508` | `7.31%` | `5.07%` | `+1.15%` |
| `naive_last` | `EVALUATED` | `1033.93` | `1659.44` | `1.4677` | `7.48%` | `4.65%` | `0.00%` |
| `rf_baseline` | `EVALUATED` | `1055.08` | `1523.15` | `1.4977` | `7.44%` | `5.38%` | `-2.05%` |
| `seasonal_naive` | `NOT_EVALUATED` | — | — | — | — | — | `< 730d` span |

### C. Secondary Lower-Confidence Series (`INSUFFICIENT_EVIDENCE_FOR_ML_CONCLUSION`)
- **`wheat_abohar_other_faq`** (`64` folds, `1` excluded `29d` gap): **`naive_last` best** (MAE **`31.05`**, RMSE `65.07`, MASE `1.1669`, MAPE `1.22%`, MdAPE `0.39%`); `rolling_mean_3` MAE `34.23` (`-10.25%`); `rolling_mean_5` MAE `35.65`; `rolling_mean_7` MAE `36.87`; `rf_baseline` / `seasonal_naive` = `NOT_EVALUATED`.
- **`wheat_nawanshahar_medium_faq`** (`41` folds, `2` excluded gaps up to `67d`): `rolling_mean_5` MAE **`43.52`**, RMSE `63.02`, MASE `2.8301` (`+32.20%` vs `naive_last` MAE `64.20`, MASE `4.1745` — inflated MASE denominator reflects flat MSP-anchored initial training transitions `15.38 INR/qtl` followed by wider post-harvest swings); `rf_baseline` / `seasonal_naive` = `NOT_EVALUATED`.

---

## 6. Leakage Audit & External Feature Readiness (`PHASE_3E_3_LEAKAGE_AUDIT.json`)

- **Zero Temporal Leakage:** Verified across all `414` total folds (`159 + 150 + 64 + 41`) that `train_end_date == forecast_origin_date < evaluation_date`, `1 <= target_gap_days <= 14`, no `min_price`/`max_price`/future features used, and per-fold RF scaling/imputation runs strictly inside training slices.
- **External Feature Readiness (Exploratory Only — Zero Impact on Primary Benchmark):**
  - **NASA POWER (`climate_nasa_power_agroclimatology`, `is_direct_station_measurement=0`):** `100%` (`159/159`, `150/150`, `64/64`, `41/41`) of evaluation origins have valid gridded weather history at `origin_date - 3 days` (`410` days `2025-11-01..2026-12-15`). Reanalysis lag (`2026-12-16..2026-12-18` `-999.0` sentinels) requires enforcing a **`>= 3-day` causal weather lag** in any future weather-ablation phase.
  - **World Bank Pink Sheet (`global_worldbank_pink_sheet`, `USD/mt`):** `166` rows (`2020-01..2026-11`) applicable to `wheat` ONLY with strict completed-month lag (`NOT_APPLICABLE` for `turmeric`).
  - **EC Agri-Food (`global_ec_agrifood_cereal_prices`, `EUR/tonne`):** `761` rows (`2026-01-05..2026-12-06`) across `6` separate `price_stage` definitions applicable to `wheat` ONLY with completed-week lag (`NOT_APPLICABLE` for `turmeric`).

---

## 7. Verification, Tests & Hash Integrity (`PHASE_3E_3_EXPERIMENT_REPRODUCIBILITY.json`)

- **Offline Unit Tests (`backend/tests/test_phase3e3_walk_forward_benchmark.py`):** `10/10` deterministic fixture tests passed (`sorting`, `duplicate_dates`, `series_isolation`, `14d_limit`, `no_future_leakage`, `rolling_mean_exact`, `per_fold_scaler`, `mase_zero_target`, `outlier_sensitivity`, `reproducibility`).
- **Full Backend Unittest Suite:** `78/78` OK (`exit 0`).
- **Protected Hashes (100% Unchanged):**
  - `backend/data/agropulse_market.db`: `EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`

---

## 8. Honest Recommendation for Phase 3E.4

1. Because direct-level `RandomForestRegressor` underperformed `rolling_mean_3` and `naive_last` on both trending Turmeric series (`-17.82%` Finger, `-2.05%` Bulb) due to tree models' inability to extrapolate outside training price bounds, **Phase 3E.4 should benchmark causal residual/return-over-naive models (e.g., Ridge/Huber regression & gradient-boosted residual/delta models predicting `y_{t+1} - y_t` or `rolling_mean_3` residuals, plus controlled ablation with `>= 3-day` lagged NASA POWER agroclimatology)** against `rolling_mean_3` and `naive_last` on the exact same Nizamabad Turmeric walk-forward folds — **NOT** attempt complex deep learning or unvalidated multi-crop production deployment yet.
