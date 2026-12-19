# Phase 3E.8 — Backend API & Historical Observation Retrieval Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase:** `3E.8` — End-to-End Forecasting QA & Historical Data Completeness  
**Starting HEAD:** `4d24fce607aa268bd046d07767331f5654bf140f`  
**Date:** `2026-12-19`  
**Policy Locks:** `REAL_MARKET_DATA_ONLY = TRUE`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Root Cause of Historical Retrieval Limitation

1. Previously, `GET /market/observations` (`backend/main.py`) and `MarketRepository.query_observations` (`backend/services/market_repository.py`) accepted `crop_id`, `canonical_market_id`, `state`, `district`, `market`, `date_from`, `date_to`, `limit`, and `offset`, **without `canonical_crop_id`, `variety`, or `grade` filter parameters**.
2. Live production database audit showed busy `(canonical_market_id, canonical_crop_id)` pairs spanning multiple sub-series:
   - `IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc` + `wheat`: `643` combined verified rows across `8` sub-series (`Dara / FAQ = 376`).
   - `IN_AGMARKNET_madhya_pradesh_raisen_begamganj_apmc` + `wheat`: `589` combined verified rows across `12` sub-series.
   - `IN_AGMARKNET_madhya_pradesh_chhatarpur_bijawar_apmc` + `wheat`: `582` combined verified rows across `7` sub-series.
   - `IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc` + `wheat`: `526` combined verified rows across `9` sub-series.
3. Because the frontend previously paginated up to `6` pages (`1,200` combined rows) and filtered `variety`/`grade` client-side, a market/crop exceeding `1,200` combined rows across varieties would omit older records of an exact `(variety, grade)` series while appearing complete.

---

## 2. Exact Backend Changes Implemented

- **`backend/services/market_repository.py` (`MarketRepository.query_observations`):**
  - Added optional parameterized SQL filters:
    - `canonical_crop_id` -> `canonical_crop_id = ?`
    - `variety` -> `COALESCE(variety, '') = ?`
    - `grade` -> `COALESCE(grade, '') = ?`
  - Filters execute inside SQLite `WHERE` **before** `COUNT(*)` and `LIMIT ? OFFSET ?`.
  - Preserved exact backward compatibility when callers pass only `crop_id` without `canonical_crop_id`/`variety`/`grade`.
  - Preserved `verification_status = 'verified_official'` and deterministic ordering (`ORDER BY arrival_date DESC, id DESC`).
  - Added additive pagination metadata: `returned_count`, `has_more`, `next_offset` (preserving `total`, `limit`, `offset`, `items`).
- **`backend/main.py` (`GET /market/observations`):**
  - Added optional query parameters `canonical_crop_id: Optional[str]`, `variety: Optional[str]`, `grade: Optional[str]` passed directly to `query_observations`.
- **`backend/tests/test_phase3e8_observations_api.py`:**
  - Added isolated `TemporaryDirectory` SQLite API tests covering exact combined filtering before pagination, equal-date tie-breaking (`id DESC`), blank `variety`/`grade` preservation, SQL injection parameterization safety, unverified record exclusion, backward compatibility, and multi-page retrieval across `1,350` target rows (+`300` sibling rows) with `0` duplicates and `0` omissions.

---

## 3. Production vs. Fixture API & Performance Measurements

- **Real Production Database (`agropulse_market.db`, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`):**
  - `GET /forecast/statistical/coverage` -> HTTP `200` (`930.78 ms`, `153` series)
  - `GET /forecast/statistical/series?limit=200` -> HTTP `200` (`401.82 ms`, `153` total)
  - `GET /forecast/statistical/IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc/wheat?variety=Dara&grade=FAQ` -> HTTP `200` (`203.85 ms`, `h=1` forecast `2988.3867`)
  - `GET /market/observations` on largest verified production series (`Banthara APMC | wheat | Dara | FAQ`):
    - `total_reported`: `376`, `unique_collected`: `376`, `duplicates`: `0`, `missing`: `0`, `pages_fetched`: `2`, elapsed: `149.83 ms`, `complete = true`.
  - Invalid horizon (`h=2`) -> HTTP `400` (`"Unsupported horizon h=2; supported horizons are 1, 3, 7."`)
  - Empty observation lookup -> HTTP `200` (`total = 0`)
- **Isolated Synthetic Pagination Fixture (`test_phase3e8_observations_api.py`):**
  - `1,350` matching observations (+`300` sibling variety records) across `7` pages (`limit=200`): `1,350` unique collected, `0` duplicates, `0` omissions, strictly sorted.

---

## 4. Regression & Protected Hash Verification

- `.\venv\Scripts\python.exe -m unittest tests.test_phase3e8_observations_api -v` -> `Ran 2 tests in 1.801s — OK` (exit `0`)
- `.\venv\Scripts\python.exe -m unittest discover -s tests -v` -> `Ran 94 tests in 2490.057s — OK` (exit `0`)
- Phase 3E.6 forecasting service, legacy `/predict`, and Phase 3E.3–3E.6 artifacts remain untouched.
- Protected SHA-256 hashes verified unchanged:
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`
