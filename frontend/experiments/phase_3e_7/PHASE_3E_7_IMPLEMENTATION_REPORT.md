# Phase 3E.7 — Statistical Forecasting Dashboard Integration Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase:** `3E.7` — Statistical Forecasting Dashboard Integration (Frontend Only)  
**Starting HEAD:** `3bedfffd562c0e7150489ff1d83899b11aefcaa4`  
**Date:** `2026-12-19`  
**Policy Locks:**  
- `REAL_MARKET_DATA_ONLY = TRUE`
- `SYNTHETIC_PRICE_GENERATION = PROHIBITED`
- `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Files Changed / Added

| File | Action | Purpose |
|---|---|---|
| `frontend/src/types/statisticalForecast.ts` | Created | TypeScript contracts matching Phase 3E.6 FastAPI Pydantic models (`StatisticalCoverageResponse`, `StatisticalSeriesListResponse`, `StatisticalMultiHorizonResponse`, `StatisticalHorizonForecast`, `VerifiedSeriesObservation`) |
| `frontend/src/api/statisticalForecastService.ts` | Created | Dedicated read-only statistical forecasting API client integrating `/forecast/statistical/coverage`, `/forecast/statistical/series`, `/forecast/statistical/{market_id}/{crop_id}`, and `/market/observations` with strict validation, `AbortSignal`, error normalization (`400`, `404`, `422`, `500`, network/invalid response), and exact variety/grade filtering |
| `frontend/src/utils/statisticalForecastHelpers.ts` | Created | Plain-language metadata for all 7 eligibility statuses, method/selection explanations, proportional UTC timestamp chart builder (`buildChartPayload`), exact series disambiguation helpers, and empirical interval disclaimer |
| `frontend/src/components/forecast/StatisticalCoverageSummary.tsx` | Created | Verified coverage metrics, eligible vs insufficient vs gap-excluded cards, per-horizon counts (`h=1, 3, 7`), date range, and source dataset provenance |
| `frontend/src/components/forecast/StatisticalForecastResultCard.tsx` | Created | Prominent point estimate card, validation MAEs with units, conservative fallback indicators, empirical p10–p90 interval display with disclaimer, and explicit unavailable cards for all 7 eligibility statuses without zero substitution |
| `frontend/src/components/forecast/StatisticalHistoryChart.tsx` | Created | Recharts `ComposedChart` plotting genuine verified historical modal prices on a proportional time axis (`type="number"`, `scale="time"`), preserving calendar gaps, and plotting eligible forecast points + p10–p90 interval band distinctly |
| `frontend/src/components/forecast/StatisticalMethodTransparencyPanel.tsx` | Created | Side-by-side explanation of `naive_last`, `rolling_mean_3`, past-only walk-forward selection, 1% conservative tie/inconclusive rule, and separation from legacy synthetic ML predictions |
| `frontend/src/pages/StatisticalForecastPage.tsx` | Created | Dedicated dashboard orchestrating coverage summary, exact Crop -> Market -> Variety & Grade selectors with explicit ambiguity disambiguation, `h=1/3/7` horizon switcher, result card, history chart, retry/loading/error states, and stale-response cancellation |
| `frontend/src/App.tsx` | Modified | Added lazy-loaded standalone `/forecasts` route |
| `frontend/src/pages/Dashboard.tsx` | Modified | Added `statistical-forecast` (`Statistical Forecasts`) sidebar tab keeping legacy `prediction` tab separate and unchanged |
| `frontend/src/pages/GlobalExplorerPage.tsx` | Modified | Added `Statistical Forecasts` navigation link to `/forecasts` |
| `frontend/tests/statisticalForecast.test.mjs` | Created | Automated frontend unit tests covering API client, error handling, cancellation, exact selection/disambiguation, all 7 eligibility statuses, negative intervals, historical chart spacing, and coverage summary |

---

## 2. API Endpoints & Consumed Response Fields

1. `GET /forecast/statistical/coverage`:
   - `total_verified_linked_observations`, `total_verified_linked_series`, `series_meeting_min_50_observations`, `series_below_min_50_observations`, `horizon_status_breakdown` (`h=1`, `h=3`, `h=7`), `source_dataset_ids`, `earliest_observation_date`, `latest_observation_date`, `forecast_availability_note`, `source_provenance`.
2. `GET /forecast/statistical/series` (paginated `limit=200`, `offset`):
   - `total`, `items[]` (`series_id`, `canonical_crop_id`, `crop_name`, `market_id`, `market_name`, `state`, `district`, `variety`, `grade`, `valid_observation_count`, `first_observation_date`, `last_observation_date`, `price_unit`, `overall_eligible`, `horizon_statuses`).
3. `GET /forecast/statistical/{market_id}/{crop_id}?variety=...&grade=...&h=1,3,7`:
   - `forecasts["h=1" | "h=3" | "h=7"]` (`status`, `ineligibility_reason`, `forecast_origin_date`, `latest_observation_date`, `latest_observed_modal_price`, `forecast_value`, `currency`, `price_unit`, `selected_method`, `selection_status`, `validation_origin_count`, `naive_last_validation_mae`, `rolling_mean_3_validation_mae`, `validation_date_range`, `prediction_interval_status`, `prediction_interval_lower`, `prediction_interval_upper`, `interval_error_sample_count`, `interval_calibration_date_range`, `historical_observation_count`, `estimated_target_calendar_days_median`, `calendar_estimate_disclaimer`, `source_provenance`).
4. `GET /market/observations` (paginated read-only query filtered strictly client-side on `verification_status === 'verified_official'`, exact `variety`, exact `grade`, finite `modal_price > 0`, sorted chronologically ascending):
   - Used to populate verified historical observations on the Recharts price chart without fabricating or interpolating missing dates.

---

## 3. Eligibility, Disambiguation & Provenance Controls

- **All 7 backend eligibility states handled explicitly:** `FORECAST_AVAILABLE`, `INSUFFICIENT_DATA`, `INSUFFICIENT_VALIDATION_EVIDENCE`, `INSUFFICIENT_HISTORY_FOR_HORIZON`, `GAP_EXCLUSION`, `NO_VALID_OBSERVATIONS`, `SERIES_NOT_FOUND`. Unavailable forecasts display `"Point Estimate: Unavailable"` (never `0` or `₹0`) and the backend diagnostic reason.
- **No silent auto-selection when ambiguous:** When multiple `(variety, grade)` series exist for a `(crop, market)`, `StatisticalForecastPage` clears `variety`/`grade` and displays explicit disambiguation buttons listing every sub-series and observation count.
- **Horizon semantics:** Buttons explicitly display `h=1 observation step`, `h=3 observation steps`, and `h=7 observation steps` with inline clarification that steps represent verified market records, not fixed calendar days.
- **Empirical error range transparency:** Displayed only when `prediction_interval_status === "AVAILABLE_EMPIRICAL_QUANTILE"`, with verbatim warning: `"Historical out-of-sample forecast-error range. This is an empirical range, not a guarantee or formal confidence interval."` Negative lower bounds are preserved un-clamped.

---

## 4. Responsive Design & Accessibility Verification

- Light canvas (`#FAF9F6`) with white `border-stone-200` cards and multi-colour hierarchy (indigo, amber, teal, rose, violet, slate) matching `GlobalExplorerPage`.
- Mobile/tablet/desktop responsive Tailwind grid breakpoints (`grid-cols-1`, `sm:grid-cols-2`, `md:grid-cols-3`, `lg:grid-cols-12`, `xl:grid-cols-4`) and `overflow-x-hidden`.
- Accessible `<label htmlFor>` bindings on all `<select>` elements, `aria-pressed` on horizon buttons, `role="alert"` / `role="status"` live announcements, and `focus-visible:ring-2` keyboard focus rings.

---

## 5. Verification & Test Results

- `npx tsc -b --pretty false` -> Exit code `0` (0 errors)
- `npx tsc -p tsconfig.json --noEmit --pretty false` -> Exit code `0` (0 errors)
- `node --test tests/*.test.mjs` -> Exit code `0` (**14 / 14 tests passed**, 0 failed, 0 skipped: includes 8 existing regression tests + 6 new Phase 3E.7 tests)
- `npm run build` -> Exit code `0` (`vite build` succeeded in `43.57s`, emitted `dist/assets/StatisticalForecastPage-DplhOU-u.js`)
- `git diff --check` -> Exit code `0`

---

## 6. Immutable Backend, Data & Model Verification

`git status --short backend/` returned empty (zero backend, DB, model, `.env`, or Phase 3E.3–3E.6 experiment files modified). Verified SHA-256 hashes remain identical:
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
- `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
- `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
- `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`

---

## 7. Known Limitations

- Chart observations are retrieved via `/market/observations` paginated up to 6 pages (`1,200` records max per `(market_id, crop_id)`) and filtered client-side by `variety` and `grade`; series belonging to markets with `> 1,200` multi-variety records for a single crop would only plot the most recent `1,200` matching market rows unless backend adds optional `variety`/`grade` query parameters in a future phase.
- Browser layout and visual rendering were verified through component tree rendering tests, Tailwind responsive grids, and Vite production bundling; interactive browser live-server walkthroughs against a running FastAPI backend were not executed in this phase.
