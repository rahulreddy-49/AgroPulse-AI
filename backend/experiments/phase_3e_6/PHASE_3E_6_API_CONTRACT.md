# Phase 3E.6 — Statistical Baseline Forecasting API Contract

All endpoints below are read-only (`sqlite3` URI `?mode=ro`), stateless, and implemented in `backend/main.py` using Pydantic response schemas in `backend/schemas/statistical_forecast.py`.

---

## 1. `GET /forecast/statistical/coverage`

Reports verified historical AGMARKNET coverage vs horizon-specific forecast availability.

### Response Model: `StatisticalCoverageResponse` (`200 OK`)

Key fields:
- `total_verified_linked_observations`: `int` (current DB: `3120`)
- `total_verified_linked_series`: `int` (current DB: `153`)
- `series_meeting_min_50_observations`: `int` (current DB: `15`)
- `series_below_min_50_observations`: `int` (current DB: `138`)
- `horizon_status_breakdown`: `Dict[str, Dict[str, int]]` keyed by `"h=1"`, `"h=3"`, `"h=7"`
- `source_dataset_ids`: `List[str]` (`["35985678-0d79-46b4-9ed6-6f13308a1d24"]`)
- `earliest_observation_date`: `Optional[str]` (`"2024-06-06"`)
- `latest_observation_date`: `Optional[str]` (`"2026-12-18"`)
- `forecast_availability_note`: explicit disclaimer clarifying observed coverage vs forecast eligibility
- `source_provenance`: `SourceProvenanceInfo` (`is_synthetic: false`, `is_production_ml_model: false`, `quarantined_ml_model_used: false`)
- `generated_at`: ISO-8601 UTC timestamp

### Error Responses
- `503 Service Unavailable`: verified market observation database file is unavailable.

---

## 2. `GET /forecast/statistical/series`

Lists all verified linked `(canonical_crop_id, market_id, variety, grade)` series and their `h=1, 3, 7` forecast eligibility statuses.

### Query Parameters
| Parameter | Type | Default | Description |
|---|---|---|---|
| `crop_id` | `Optional[str]` | `None` | Exact `canonical_crop_id` filter |
| `market_id` | `Optional[str]` | `None` | Exact `canonical_market_id` filter |
| `variety` | `Optional[str]` | `None` | Exact `variety` filter |
| `grade` | `Optional[str]` | `None` | Exact `grade` filter |
| `eligible_only` | `bool` | `false` | When `true`, returns only series with `>= 1` eligible horizon |
| `limit` | `int` | `50` | Page size (`1 <= limit <= 200`) |
| `offset` | `int` | `0` | Pagination offset (`>= 0`) |

### Response Model: `StatisticalSeriesListResponse` (`200 OK`)

Returns `total`, `limit`, `offset`, `items` (`List[StatisticalSeriesSummary]`), and `source_provenance`.
Each item contains `series_id`, `canonical_crop_id`, `crop_name`, `market_id`, `market_name`, `state`, `district`, `variety`, `grade`, `valid_observation_count`, `first_observation_date`, `last_observation_date`, `price_unit`, `maximum_historical_step_gap_days`, `overall_eligible`, `horizon_statuses`, and `horizon_selected_methods`.

---

## 3. `GET /forecast/statistical/{market_id}/{crop_id}`

Computes and returns causal statistical baseline forecasts (`h=1, 3, 7`) for a single isolated series.

### Path & Query Parameters
| Parameter | Location | Type | Default | Description |
|---|---|---|---|---|
| `market_id` | path | `str` | required | Canonical market ID (e.g., `IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc`) |
| `crop_id` | path | `str` | required | Canonical crop ID (e.g., `wheat`, `turmeric`) |
| `variety` | query | `Optional[str]` | `None` | Exact variety; required if `(market_id, crop_id)` has multiple sub-series |
| `grade` | query | `Optional[str]` | `None` | Exact grade; required if `(market_id, crop_id)` has multiple grades |
| `h` | query | `Optional[str]` | `"1,3,7"` | Comma-separated horizons from `{1, 3, 7}` |

### Response Semantics
- `200 OK` (`StatisticalMultiHorizonResponse`): returned both when forecasts are `FORECAST_AVAILABLE` and when an isolated series exists cleanly but a horizon is `INSUFFICIENT_DATA`, `GAP_EXCLUSION`, `INSUFFICIENT_HISTORY_FOR_HORIZON`, or `INSUFFICIENT_VALIDATION_EVIDENCE` (with `forecast_value: null` and `ineligibility_reason` populated).
- `400 Bad Request`:
  - Unsupported or invalid `h` parameter (e.g., `h=2` -> `"Unsupported horizon h=2; supported horizons are 1, 3, 7."`).
  - Ambiguous `(market_id, crop_id)` when multiple `(variety, grade)` sub-series exist without disambiguation (`AMBIGUOUS_SERIES`, returning available options in detail).
- `404 Not Found`:
  - No verified official observations exist for `(market_id, crop_id)` (or matching `variety`/`grade`).
- `503 Service Unavailable`: SQLite database unavailable.

### Provenance Guarantees
Every response embeds `SourceProvenanceInfo`:
- `data_classification`: `"HISTORICAL_OBSERVATION"`
- `provenance_type`: `"REAL_VERIFIED_AGMARKNET_STATISTICAL_BASELINE"`
- `is_synthetic`: `false`
- `is_production_ml_model`: `false`
- `quarantined_ml_model_used`: `false`
- `verification_status`: `"verified_official"`
