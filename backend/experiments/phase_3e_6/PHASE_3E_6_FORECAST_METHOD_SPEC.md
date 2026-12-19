# Phase 3E.6 — Statistical Baseline Forecast Method Specification

## 1. Purpose and Scope

`StatisticalForecastService` (`backend/services/statistical_forecast_service.py`) provides deterministic, causal, read-only statistical baseline forecasts strictly from verified official AGMARKNET market observations in `backend/data/agropulse_market.db`.

It operates independently of:
- Quarantined synthetic `.joblib` legacy artifacts (`crop_price_v2.joblib`, `scaler_v2.joblib`, `metadata_v2.joblib`).
- Legacy `/predict` ML inference (`backend/services/ml_service.py`).
- External FAOSTAT sources (`FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`).

---

## 2. Series Isolation and Input Validation

Each target time series is uniquely isolated by the tuple:
- `canonical_crop_id` (non-null)
- `canonical_market_id` (non-null)
- `variety` (normalized via `COALESCE(variety, '')`)
- `grade` (normalized via `COALESCE(grade, '')`)

SQL query filters enforce:
- `verification_status = 'verified_official'`
- `canonical_crop_id IS NOT NULL`
- `canonical_market_id IS NOT NULL`

In-memory filtering and validation (`_filter_and_sort_observations`):
1. Parse `arrival_date` via `date.fromisoformat`. Unparseable dates are counted as invalid and skipped.
2. Parse `modal_price` as finite positive float (`> 0`). Non-finite or `<= 0` prices are skipped.
3. Sort chronologically by `arrival_date ASC` (tie-breaking on `id ASC`).
4. Detect duplicate `arrival_date` records (`meta['duplicate_dates']`) — if any duplicate date remains, reject the series (`INSUFFICIENT_DATA`).
5. Detect mixed or missing `price_unit` (`len(meta['units']) != 1`) — if mixed or absent, reject the series (`INSUFFICIENT_DATA`).
6. Missing calendar dates are never zero-filled, forward-filled, or linearly interpolated.

---

## 3. Horizon Definition

Supported observation-step horizons: `h in {1, 3, 7}`.
- `h` denotes **observation steps** (`t + h` valid non-missing market arrivals in chronological order), **NOT calendar days**.
- `estimated_target_calendar_days_median` reports the empirical median of `(dates[k + h] - dates[k]).days` across valid walk-forward origins, accompanied by an explicit disclaimer that it is not a guaranteed market schedule.

---

## 4. Eligibility Gates

Evaluated in strict sequence at forecast origin `origin_idx = n - 1`:

1. **Minimum Observation Gate (`min_observations = 50`):**
   - If `n < 50`, status = `INSUFFICIENT_DATA`.
2. **Minimum Horizon Window Gate (`initial_training_window + h + 1 = 31 + h`):**
   - If `n < 30 + h + 1`, status = `INSUFFICIENT_HISTORY_FOR_HORIZON`.
3. **Origin Tail Gap Gate (`max_step_gap_days = 14`):**
   - Checks the last 2 step gaps `tail_gaps = gaps[-2:]` at `[origin - 2, origin - 1, origin]`.
   - If any trailing step gap `<= 0` or `> 14` calendar days, status = `GAP_EXCLUSION`.
4. **Past-Only Walk-Forward Origin Count Gate (`min_validation_origins = 20`):**
   - If comparable past-only origins `< 20`, status = `INSUFFICIENT_VALIDATION_EVIDENCE` (`selection_status = INSUFFICIENT_VALIDATION_ORIGINS`).

---

## 5. Causal Past-Only Walk-Forward Validation and Selection

For every candidate origin index `k in range(initial_training_window - 1, origin_idx - h + 1)` (i.e., `k in [29, n - 1 - h]`):
- Every target index `k + h <= n - 1 = origin_idx`, ensuring zero future leakage.
- Path continuity check: all step gaps `dates[k + s + 1] - dates[k + s]` for `s in [0, h - 1]` must lie in `[1, 14]` days.
- Rolling window continuity check: `dates[k] - dates[k - 1]` and `dates[k - 1] - dates[k - 2]` must both lie in `[1, 14]` days so `rolling_mean_3` does not bridge stale pauses.
- Candidate point forecasts at origin `k`:
  - `naive_last`: `y[k]`
  - `rolling_mean_3`: `(y[k - 2] + y[k - 1] + y[k]) / 3.0`
- Errors at valid origin `k`:
  - Signed error: `e_k = y[k + h] - pred_k`
  - Absolute error: `|e_k|`

### Selection Rule

Let `nv_mae` and `rm_mae` be the sample mean absolute errors across the `v_count >= 20` valid origins:
- `mae_diff = abs(nv_mae - rm_mae)`
- `rel_diff = mae_diff / min(nv_mae, rm_mae)` (if `min > 1e-9`, else `0.0`)

1. If `mae_diff <= 1e-6` (`tie_abs_eps`): select `naive_last`, `selection_status = CONSERVATIVE_FALLBACK_EXACT_TIE`.
2. Else if `rel_diff < 0.01` (`inconclusive_rel_margin = 1%`): select `naive_last`, `selection_status = CONSERVATIVE_FALLBACK_INCONCLUSIVE_MARGIN`.
3. Else if `rm_mae < nv_mae`: select `rolling_mean_3`, `selection_status = VALIDATED_WINNER`.
4. Else: select `naive_last`, `selection_status = VALIDATED_WINNER`.

Point forecast at `origin_idx`:
- `naive_last`: `modals[-1]`
- `rolling_mean_3`: `(modals[-3] + modals[-2] + modals[-1]) / 3.0`

---

## 6. Empirical Out-of-Sample Prediction Intervals

Signed residuals `signed_errors` are collected exclusively for the **selected method** over the trailing up to `calibration_max_window = 250` valid walk-forward origins (`calib_errors = signed_errors[-250:]`).

- If `len(calib_errors) < 30` (`min_calibration_errors`):
  - `prediction_interval_status = UNAVAILABLE_INSUFFICIENT_ERRORS`
  - `prediction_interval_lower = None`, `prediction_interval_upper = None`
- If `len(calib_errors) >= 30`:
  - `q_low = numpy.percentile(calib_errors, 10.0, method="linear")`
  - `q_high = numpy.percentile(calib_errors, 90.0, method="linear")`
  - `prediction_interval_status = AVAILABLE_EMPIRICAL_QUANTILE`
  - `prediction_interval_lower = round(point_forecast + q_low, 4)`
  - `prediction_interval_upper = round(point_forecast + q_high, 4)`
  - `interval_method = empirical_oos_residual_quantiles_p10_p90`

Negative lower bounds are preserved verbatim (`point_forecast + q_low`) and are never silently clamped to `0`.
