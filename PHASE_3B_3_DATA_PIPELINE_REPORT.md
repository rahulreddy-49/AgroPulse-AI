# AGROPULSE-AI — PHASE 3B.3: DATA PIPELINE & REGISTRY FOUNDATION REPORT

**Date:** 2026-12-10  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Build canonical crop & mandi registries, SQLite market-price repository, validation/quarantine utilities, bounded asynchronous `data.gov.in` ingestion client, and provenance-aware market-price resolution read path without retraining ML models or altering `.joblib` artifacts.

---

## 1. Files Inspected and Modified / Created

### Files Inspected
- Prior reports: `PHASE_3A_ML_DATA_AUDIT.md`, `PHASE_3B_1_DATA_PROVENANCE_REPORT.md`, `PHASE_3B_2_AGRICULTURAL_DATA_SOURCE_REPORT.md`
- Backend: `backend/main.py`, `backend/schemas/prediction.py`, `backend/services/ml_service.py`, `backend/services/ai_service.py`, `backend/.env.example`, `backend/.env` (`DATA_GOV_API_KEY` presence check only)
- Frontend & repo: `frontend/src/data/crops.json`, `frontend/src/data/worldLocations.json`, `frontend/src/components/CropSelector.tsx`, `frontend/src/pages/Dashboard.tsx`, `frontend/src/utils/provenance.ts`, `.gitignore`

### Files Created
- `backend/services/crop_registry.py` — Canonical crop registry with alias & AGMARKNET commodity mapping.
- `backend/services/mandi_registry.py` — Canonical mandi registry built from `worldLocations.json` with ambiguity & unmapped tracking.
- `backend/services/market_validator.py` — Reusable observation normalization, strict date/numeric/ordering validation, duplicate detection, and outlier quarantine.
- `backend/services/market_repository.py` — SQLite curated storage repository with composite uniqueness and audit tables.
- `backend/services/market_ingest_service.py` — Bounded async `data.gov.in` ingestion service with rate-limit/auth/timeout safeguards.
- `backend/services/market_price_service.py` — Multi-tier market read path (`LIVE_MARKET_PRICE` -> `HISTORICAL_OBSERVATION` -> `ESTIMATED_VALUE` -> `SYNTHETIC_DEMO_DATA`).
- `backend/tests/test_market_pipeline.py` — Automated unit tests covering registries, validator, SQLite repository, mocked `data.gov.in` error handling, and market read resolution.

### Files Modified
- `.gitignore` — Added `*.db`, `*.db-wal`, `*.db-shm`, `*.sqlite`, `*.sqlite3` exclusions.
- `backend/.env.example` — Documented `DATA_GOV_API_KEY` and `MARKET_DB_PATH` placeholders (no secrets added).
- `backend/schemas/prediction.py` — Added `provenance_status`, `is_verified_real_data`, `price_unit`, `canonical_crop_id`, and `canonical_market_id` optional defaults to `MarketPriceResponse`.
- `backend/main.py` — Routed `/market-price` through `market_price_service`, added read-only `GET /registry/summary`, and added admin-authenticated `POST /admin/ingest/data-gov`.
- `frontend/src/data/crops.json` — Added `"pulses"` (`5` Indian pulses) and removed duplicate cross-category crop entries (`144` unique crops across `8` groups).
- `frontend/src/pages/Dashboard.tsx` — Preserved synthetic badges while ensuring verified curated prices display `"Market Price"`, `"Price Volatility"`, and `"N/A"` when `demand_index` is absent (`0` in AGMARKNET data).
- `frontend/tests/dataProvenance.test.mjs` — Added checks for deduplicated `crops.json` + pulses and `HISTORICAL_OBSERVATION` resolution.

---

## 2. Architecture and SQLite Database Schema

```text
data.gov.in API (9ef84268 / 35985678, DATA_GOV_API_KEY in backend/.env)
        │  [Manual / Admin-triggered: POST /admin/ingest/data-gov]
        ▼
market_ingest_service.py (bounded httpx.AsyncClient, no 429 retry loops)
        │
        ▼
market_validator.py (DD/MM/YYYY + ISO, finite >0 prices, 0 < min <= modal <= max,
        │            batch deduplication, outlier quarantine)
        ▼
market_repository.py (SQLite: MARKET_DB_PATH / backend/data/agropulse_market.db)
  ├── market_observations (UNIQUE(arrival_date, state, district, market, commodity, variety, grade))
  ├── quarantined_records (flagged price spikes / spread anomalies, raw JSON preserved)
  ├── unmapped_markets    (unmatched / ambiguous AGMARKNET market tuples for review)
  └── ingestion_runs      (audit counts: fetched, accepted, rejected, duplicate, quarantined)
        │
        ▼
market_price_service.py -> GET /market-price
  1. Exact verified mandi for today          -> LIVE_MARKET_PRICE
  2. Exact verified mandi (< today)          -> HISTORICAL_OBSERVATION (never labeled live)
  3. Same-state verified aggregate           -> ESTIMATED_VALUE
  4. Missing / non-India / empty curated DB  -> SYNTHETIC_DEMO_DATA (existing fallback preserved)
```

---

## 3. Crop and Mandi Mapping Coverage

Verified via `GET /registry/summary`:
- **Canonical Crop Registry (`crop_registry.py` + deduplicated `frontend/src/data/crops.json`):**
  - `total_canonical_crops`: **`144`** (`0` source duplicates remaining across `8` groups)
  - Indian **Pulses** added: `Chickpea (Chana)`, `Pigeonpea (Tur)`, `Lentil (Masoor)`, `Green Gram (Moong)`, `Black Gram (Urad)` with verified AGMARKNET names (`Bengal Gram(Gram)(Whole)`, `Arhar (Tur/Red Gram)(Whole)`, `Lentil (Masur)(Whole)`, `Green Gram (Moong)(Whole)`, `Black Gram (Urd Beans)(Whole)`).
  - Aliases normalized cleanly: `Maize` / `Corn`, `Mustard` / `Mustard Seed`.
  - Mapping breakdown: **`21` verified**, **`10` needs_review** (e.g., `Barley`, `Sorghum`, `Pearl Millet`, `Finger Millet`, `Sugarcane`, `Ginger`, `Cumin`, `Chili Pepper`, `Black Pepper`, `Cardamom`), **`113` unmapped** (not guessed).
- **Canonical Mandi Registry (`mandi_registry.py` from `worldLocations.json`):**
  - `total_markets`: **`127`** across `6` countries (`93` Indian markets across `45` districts / `12` states).
  - District coordinates annotated explicitly as `coordinate_granularity="district_centroid"` rather than invented mandi-level coordinates.
  - Ambiguity protection blocks silent matching whenever two markets share stripped tokens within a district/state, routing unknowns to `unmapped_markets`.

---

## 4. API Connectivity & Real Fetch Record Counts

- **`DATA_GOV_API_KEY` Inspection:** Checked via `os.getenv('DATA_GOV_API_KEY')` on `backend/.env` — **`DATA_GOV_API_KEY_CONFIGURED= False`** (`LENGTH= 0`).
- **Status:** Because no personal `DATA_GOV_API_KEY` is configured in `backend/.env` (and shared public demo keys are explicitly prohibited), **authenticated live `data.gov.in` fetching could not be executed in Phase 3B.3**.
- **Real Fetch Counts:** `fetched = 0`, `accepted = 0`, `rejected = 0`, `duplicated = 0`, `quarantined = 0` (repository remains cleanly empty until an administrator configures `DATA_GOV_API_KEY` and triggers sync). When empty, `/market-price` cleanly serves the existing synthetic demo fallback classified as `SYNTHETIC_DEMO_DATA`.

---

## 5. Validation and Provenance Behavior

- **Validation (`market_validator.py`):**
  - Strictly parses `%d/%m/%Y` (`DD/MM/YYYY`) and `%Y-%m-%d`; rejects malformed dates and future dates.
  - Rejects booleans, empty strings, `NaN`, `Inf`, non-positive numbers, and violated ordering (`min_price > modal_price` or `modal_price > max_price`).
  - Suspicious anomalies (`max_price > 250,000 INR/qtl` or intraday spread `> 20x` or extreme deviation from reference median) are **quarantined** into `quarantined_records` with original `raw_payload_json` preserved, never silently deleted.
- **SQLite Upsert Protection (`market_repository.py`):**
  - Atomic transaction per batch (`_connect()` context manager cleanly closes SQLite connections on Windows).
  - Never overwrites an existing `verified_official` row with `unverified` data.
- **Ingestion Safety (`market_ingest_service.py`):**
  - Missing key -> `status="unavailable"` safely.
  - HTTP `400`, `401`, `403`, and `429` -> fail/stop immediately without retry loops and without leaking keys in responses or logs.
  - Transient `5xx`/timeouts -> bounded exponential backoff retry.

---

## 6. Test Results

All checks executed cleanly after final code edits:
1. **Backend Unit Tests:** `cd backend; .\venv\Scripts\python.exe -m unittest discover -s tests -v`
   - **Exit Code:** `0` — **28 tests ran in 21.679s — OK** (`test_cors_and_metadata.py`, `test_data_provenance.py`, `test_market_pipeline.py`, `test_upload_security.py` using mocked `httpx` transports; no live network dependency).
2. **Frontend TypeScript Checks:**
   - `npx tsc -b --pretty false` -> **Exit Code: `0`**
   - `npx tsc -p tsconfig.json --noEmit --pretty false` -> **Exit Code: `0`**
3. **Frontend Unit Tests:** `node --test tests\*.test.mjs`
   - **Exit Code:** `0` — **5 passed, 0 failed**.
4. **Frontend Production Build:** `npm run build`
   - **Exit Code:** `0` — `✓ built in 19.85s`.
5. **Diff Whitespace Check:** `git diff --check`
   - **Exit Code:** `0`.

---

## 7. Remaining Limitations and Risks

1. **No Live AGMARKNET Sync Executed Yet:** Awaiting a personal `DATA_GOV_API_KEY` in `backend/.env` before verified `data.gov.in` observations populate `agropulse_market.db`.
2. **`113` Unmapped Crops & Crop Seasonality:** Medicinal/fodder crops and minor fruits/vegetables remain unmapped (`unmapped_crops: 113`) rather than guessed; they continue on synthetic fallback until curated mappings and real observations exist.
3. **Legacy Simulated Endpoints Unchanged by Scope:** `/api/ai/market-arbitrage`, `/market-data`, and `/predict` still use Phase 3B.1 baseline synthetic/ML behavior until Phase 3C (real-data time-series ML retraining & arbitrage wiring).

---

## 8. Integrity & Git Confirmation

- **All three `.joblib` files in `backend/models/` remain unchanged:**
  - `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`)
  - `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`)
  - `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`)
- **No Git commit or push occurred** during Phase 3B.3, and `backend/.env` was not modified.
