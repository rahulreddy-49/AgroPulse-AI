# Phase 3E.6 — Provenance-Aware Statistical Baseline Forecasting Implementation Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase:** `3E.6` — Backend Statistical Baseline Forecasting Service & Read-Only API  
**Date:** `2026-12-19`  
**Policy Locks:** `REAL_MARKET_DATA_ONLY = TRUE`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Executive Summary

Phase 3E.6 implements a stateless, read-only, provenance-aware statistical baseline forecasting service and FastAPI HTTP endpoints backed exclusively by verified historical AGMARKNET observations in `backend/data/agropulse_market.db`.

Across the verified linked database (`3,120` verified official linked observations across `153` `(crop, market, variety, grade)` series):
- **`15` series** meet the `>= 50` valid observation gate (`138` series return `INSUFFICIENT_DATA`).
- **`12` series** produce `FORECAST_AVAILABLE` at `h=1` and `h=3`, and **`11` series** at `h=7`.
- **`3` series** with `>= 50` observations are correctly blocked at origin by the `> 14`-day trailing step-gap guard (`GAP_EXCLUSION`): Bijawar Wheat Non-FAQ (`tail_gaps: [31, 14]`), Badnawar Lokwan FAQ (`tail_gaps: [44, 17]`), and Badnawar Wheat Non-FAQ (`tail_gaps: [8, 19]`).
- **`1` series** (`Nawanshahar APMC | Wheat | Medium | FAQ`, `N=73`) is eligible at `h=1` (`37` origins) and `h=3` (`31` origins), and accurately excluded at `h=7` with `INSUFFICIENT_VALIDATION_EVIDENCE` (`19 < 20` valid past-only origins).
- Conservative fallback (`< 1%` relative MAE margin -> `naive_last`) triggers naturally on real production data (`Turmeric | Nizamabad APMC | Finger | Local` at `h=1, 3` and `Wheat | Banthara APMC | Other | FAQ` at `h=3`).

---

## 2. Files Added / Modified

| File | Role | Scope |
|---|---|---|
| `backend/schemas/statistical_forecast.py` | Pydantic schemas (`StatisticalHorizonForecast`, `StatisticalMultiHorizonResponse`, `StatisticalSeriesListResponse`, `StatisticalCoverageResponse`) | Phase 3E.6 API contracts |
| `backend/services/statistical_forecast_service.py` | Read-only SQLite URI `?mode=ro` causal statistical baseline service (`naive_last` vs `rolling_mean_3`, walk-forward validation, p10–p90 empirical OOS intervals) | Core Phase 3E.6 service |
| `backend/main.py` | Added `/forecast/statistical/series`, `/forecast/statistical/coverage`, `/forecast/statistical/{market_id}/{crop_id}` endpoints | Backend HTTP exposure |
| `backend/tests/test_phase3e6_statistical_forecast.py` | 5 unit and FastAPI `TestClient` tests covering sorting/invalid rows, 49 vs 50 eligibility & gap exclusion, exact causal math/ties, negative interval lower bounds without clamping, and DB/API isolation | Automated verification |
| `backend/experiments/phase_3e_6/*` | 6 Phase 3E.6 specification, coverage, validation, contract, integrity, and implementation deliverables | Audit evidence |

No frontend files, legacy ML services (`backend/services/ml_service.py`), `.joblib` artifacts, `.env`, production SQLite contents, or Phase 3E.3–3E.5 artifacts were modified.

---

## 3. Verified Live Coverage Breakdown

| Horizon | `FORECAST_AVAILABLE` | `GAP_EXCLUSION` | `INSUFFICIENT_VALIDATION_EVIDENCE` | `INSUFFICIENT_DATA` | Total Series |
|---|---:|---:|---:|---:|---:|
| `h=1` (1 obs step) | 12 | 3 | 0 | 138 | 153 |
| `h=3` (3 obs steps) | 12 | 3 | 0 | 138 | 153 |
| `h=7` (7 obs steps) | 11 | 3 | 1 | 138 | 153 |

---

## 4. Production Series Validation Snapshot (`N >= 50`)

| Crop | Market | Variety / Grade | `N` | `h=1` Status / Method / Forecast (MAE_n vs MAE_r) | `h=3` Status / Method / Forecast | `h=7` Status / Method / Forecast |
|---|---|---|---:|---|---|---|
| Wheat | Banthara APMC | Dara / FAQ | 376 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2988.3867` (`50.0374` vs `48.8903`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2988.3867` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2988.3867` |
| Wheat | Badnawar APMC | Wheat / FAQ | 330 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2853.3333` (`103.5167` vs `89.01`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2853.3333` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2853.3333` |
| Wheat | Begamganj APMC | Wheat / Non-FAQ | 289 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2663.3333` (`61.305` vs `56.2857`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2663.3333` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2663.3333` |
| Wheat | Bijawar APMC | Mill Quality / Non-FAQ | 287 | `FORECAST_AVAILABLE` / `naive_last` / `2662.0` (`30.6926` vs `33.1855`) | `FORECAST_AVAILABLE` / `naive_last` / `2662.0` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2677.3333` |
| Wheat | Begamganj APMC | Wheat / FAQ | 277 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2661.6667` (`63.3603` vs `59.6964`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2661.6667` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2661.6667` |
| Turmeric | Nizamabad APMC | Finger / Local | 219 | `FORECAST_AVAILABLE` / `naive_last` (inconclusive fallback) / `16006.0` (`738.7778` vs `738.4903`) | `FORECAST_AVAILABLE` / `naive_last` (inconclusive fallback) / `16006.0` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `17004.0` |
| Turmeric | Nizamabad APMC | Bulb / Local | 210 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `14908.3333` (`961.4111` vs `878.9241`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `14908.3333` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `14908.3333` |
| Wheat | Bijawar APMC | Mill Quality / FAQ | 164 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2533.3333` (`44.9375` vs `39.5052`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2533.3333` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2533.3333` |
| Wheat | Banthara APMC | Other / FAQ | 152 | `FORECAST_AVAILABLE` / `naive_last` / `2750.41` (`46.5698` vs `48.1132`) | `FORECAST_AVAILABLE` / `naive_last` (inconclusive fallback) / `2750.41` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2749.59` |
| Wheat | Bijawar APMC | Wheat / Non-FAQ | 105 | `GAP_EXCLUSION` (tail `[31, 14]`) | `GAP_EXCLUSION` | `GAP_EXCLUSION` |
| Wheat | Abohar APMC | Other / FAQ | 95 | `FORECAST_AVAILABLE` / `naive_last` / `2680.0` (`29.871` vs `31.3817`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2700.0` | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2700.0` |
| Wheat | Badnawar APMC | Lokwan / FAQ | 84 | `GAP_EXCLUSION` (tail `[44, 17]`) | `GAP_EXCLUSION` | `GAP_EXCLUSION` |
| Wheat | Nawanshahar APMC | Medium / FAQ | 73 | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2798.3333` (`61.0541` vs `53.0541`) | `FORECAST_AVAILABLE` / `rolling_mean_3` / `2798.3333` | `INSUFFICIENT_VALIDATION_EVIDENCE` (`19` origins `< 20`) |
| Wheat | Banthara APMC | Medium / FAQ | 70 | `FORECAST_AVAILABLE` / `naive_last` / `2550.0` (`5.125` vs `7.0`) | `FORECAST_AVAILABLE` / `naive_last` / `2550.0` | `FORECAST_AVAILABLE` / `naive_last` / `2550.0` |
| Wheat | Badnawar APMC | Wheat / Non-FAQ | 60 | `GAP_EXCLUSION` (tail `[8, 19]`) | `GAP_EXCLUSION` | `GAP_EXCLUSION` |

---

## 5. Integrity, Smoke Checks, and Protected Hashes

- **SQLite Integrity:** `PRAGMA integrity_check` = `["ok"]`; `PRAGMA foreign_key_check` = `[]`.
- **Database Rows:** `12,427` total `market_observations`, `3,120` verified official linked observations.
- **API Smoke Tests:**
  - `GET /forecast/statistical/coverage` -> `200 OK`
  - `GET /forecast/statistical/series?eligible_only=true&limit=100` -> `200 OK` (`12` eligible series)
  - `GET /forecast/statistical/IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc/wheat?h=2` -> `400 Bad Request`
  - `GET /forecast/statistical/IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc/wheat` (missing variety/grade) -> `400 Bad Request`
  - `GET /forecast/statistical/nonexistent_market/nonexistent_crop` -> `404 Not Found`
- **Protected File SHA-256 Verification (100% Unchanged):**
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`

---

## 6. Test Verification Results

- **Phase 3E.6 Focused Suite:** `.\venv\Scripts\python.exe -m unittest tests.test_phase3e6_statistical_forecast -v` -> `Ran 5 tests in 0.454s — OK` (exit code `0`).
- **Full Backend Unittest Suite:** `.\venv\Scripts\python.exe -m unittest discover -s tests -v` -> `Ran 92 tests in 164.767s — OK` (exit code `0`, zero failures/skips).

