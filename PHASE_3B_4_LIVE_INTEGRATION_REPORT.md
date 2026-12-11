# AGROPULSE-AI — PHASE 3B.4: LIVE DATA INTEGRATION VERIFICATION REPORT

**Verification Date:** 2026-12-11 UTC (`2026-12-12 00:00–00:04 IST`)  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Controlled end-to-end verification of `data.gov.in` / AGMARKNET & CEDA credentials, schema validation, SQLite storage, read-path provenance resolution, and automated tests without modifying ML models, `.joblib` artifacts, API keys, or UI components.

---

## 1. Files Inspected and Modified

- **Inspected (Read-Only):**
  - `PHASE_3B_3_DATA_PIPELINE_REPORT.md`
  - `backend/.env` (verified key presence/length only: `DATA_GOV_API_KEY` length `56`, `CEDA_API_KEY` length `64`, `ADMIN_API_KEY` and `MARKET_DB_PATH` not set; zero secrets printed or logged)
  - `backend/services/market_ingest_service.py`
  - `backend/services/market_validator.py`
  - `backend/services/market_repository.py`
  - `backend/services/market_price_service.py`
  - `backend/main.py` & `backend/tests/test_market_pipeline.py`
- **Source Files Modified:** **None** (`0` Python, TypeScript, config, or `.joblib` files changed; runtime verification created the gitignored local SQLite store `backend/data/agropulse_market.db` with `50` live curated records).
- **Report Created:** `PHASE_3B_4_LIVE_INTEGRATION_REPORT.md`

---

## 2. AGMARKNET (`data.gov.in`) Authentication and Connectivity Result

- **Resource Tested:** `9ef84268-d588-465a-a308-a864a43d0070` (*Current Daily Price of Various Commodities from Various Markets (Mandi)*)
- **Authentication Result:** **SUCCESS (`HTTP 200 OK`)** using `DATA_GOV_API_KEY` from `backend/.env`.
- **Dataset Metadata Returned Live:**
  - `title`: `Current Daily Price of Various Commodities from Various Markets (Mandi)`
  - `org`: `['Ministry of Agriculture and Farmers Welfare', 'Department of Agriculture and Farmers Welfare']`
  - `total`: `18020` available records
  - `updated_date`: `2026-12-11T18:00:53Z`
- **Pagination Check:** `offset=0, limit=5` (`STATUS=200`, `count=5`) vs `offset=5, limit=5` (`STATUS=200`, `count=5`) returned **disjoint records (`PAGINATION_DISJOINT: True`, `overlap: 0`)**.

---

## 3. CEDA Authentication and Connectivity Result

- **API Base:** `https://api.ceda.ashoka.edu.in/v1` using `CEDA_API_KEY` from `backend/.env`.
- **Auth Mechanism Verified:** `Authorization: Bearer <CEDA_API_KEY>` succeeded (`HTTP 200 OK`).
- **Endpoints Tested (Read-Only Inspection Only):**
  - `GET /agmarknet/commodities` -> **`200`** (`{"output":{"type":"success","message":"Data exists","data":[...]}}`, `453` official AGMARKNET commodity definitions, e.g., `{'commodity_id': 1, 'commodity_name': 'Wheat'}`, `{'commodity_id': 2, 'commodity_name': 'Paddy(Dhan)(Common)'}`).
  - `GET /agmarknet/geographies` -> **`200`** (`640` Census-aligned district entries, e.g., `{"census_state_id": 1, "census_state_name": "Jammu & Kashmir", "census_district_id": 1, "census_district_name": "Kupwara"}`).
- **Licensing & Integration Decision:**
  - Automated `GET` checks to `https://ceda.ashoka.edu.in/terms-of-use/` and `https://ceda.ashoka.edu.in/data-portal/` returned `HTTP 403`; institutional CEDA usage policies emphasize academic, research, and non-commercial analytics unless formal commercial redistribution approval is obtained.
  - Because CEDA commodity series originate from AGMARKNET and full commercial terms were not verifiable from automated responses, **no CEDA ingestion code was added and zero CEDA rows were written to `agropulse_market.db`**, avoiding overwriting or double-counting AGMARKNET observations.

---

## 4. Actual Response Fields and Formats (`data.gov.in`)

Observed `field` schema definitions and live record Python runtime types (`offset=0, limit=5`):

| Key (`id`) | Portal Name | Declared OGD Type | Observed Python JSON Type | Live Sample Value & Format Notes |
|---|---|---|---|---|
| `state` | `State` | `keyword` | `str` | `"Maharashtra"`, `"Telangana"`, `"Keralam"` *(regional state spelling variance observed)* |
| `district` | `District` | `keyword` | `str` | `"Nagpur"`, `"Suryapet"`, `"Gadag"` |
| `market` | `Market` | `keyword` | `str` | `"APMC Kamthi "` *(trailing whitespace present; normalized cleanly by `normalize_text()`)* |
| `commodity` | `Commodity` | `keyword` | `str` | `"Carrot"`, `"Wheat"`, `"Paddy(Common)"`, `"Red gram/Arhar/Tur(whole)"`, `"Green Gram(Moong)(Whole)"`, `"Cucumbar(Kheera)"`, `"Fish"` |
| `variety` | `Variety` | `keyword` | `str` | `"Other"` |
| `grade` | `Grade` | `keyword` | `str` | `"Local"` |
| `arrival_date` | `Arrival_Date` | `date` | `str` | `"11/12/2026"` (`DD/MM/YYYY`, strictly parsed by `%d/%m/%Y` -> `"2026-12-11"`) |
| `min_price` | `Min_x0020_Price` | `double` | `int` *(JSON number)* | `3000` (`₹/Quintal`) |
| `max_price` | `Max_x0020_Price` | `double` | `int` *(JSON number)* | `3500` (`₹/Quintal`) |
| `modal_price` | `Modal_x0020_Price` | `double` | `int` *(JSON number)* | `3350` (`₹/Quintal`) |

*(Note: Arrival volume / quantity fields are absent in `9ef84268-d588-465a-a308-a864a43d0070`.)*

---

## 5. Records Fetched, Accepted, Rejected, Duplicated and Quarantined

Bounded verification runs executed through `MarketIngestService.sync_data_gov_resource(max_records=50, start_offset=0)`:

- **Run 1 (Initial Live Ingestion into `backend/data/agropulse_market.db`):**
  - `status`: `"success"`
  - `fetched`: **`50`**
  - `accepted`: **`50`** (`inserted`: **`50`**, `updated`: `0`)
  - `rejected`: **`0`**
  - `duplicates`: **`0`**
  - `quarantined`: **`0`**
- **Run 2 (Idempotent Re-Sync Verification on Same 50-Record Window):**
  - `status`: `"success"`
  - `fetched`: **`50`**
  - `accepted`: **`50`** (`inserted`: **`0`**, `updated`: `0`)
  - `rejected`: **`0`**
  - `duplicates`: **`50`**
  - `quarantined`: **`0`**

---

## 6. SQLite Insertion and Retrieval Verification

Inspected `backend/data/agropulse_market.db` after both runs:
- **Tables Created:** `market_observations`, `quarantined_records`, `unmapped_markets`, `ingestion_runs`, `sqlite_sequence`.
- **Observation Totals:** `50` total rows, `50` `verified_observations` (`verification_status='verified_official'`, `source_dataset_id='9ef84268-d588-465a-a308-a864a43d0070'`), `0` quarantined, `30` unique unmapped mandis tracked cleanly in `unmapped_markets` (e.g., `APMC Kamthi`, `Ahirora APMC`, `Huzurnagar APMC`, `Rona APMC`, `Panisagar APMC`).
- **Registry Coverage Inside the 50 Live Rows:**
  - `canonical_crop_id` matched **`33` / `50` (`66%`)** rows (`Wheat`, `Maize`, `Bengal Gram(Gram)(Whole)` -> `chickpea_chana`, `Carrot`, `Onion`, `Banana`, `Cabbage`, `Groundnut`, `Soyabean`, `Green Chilli`, `Bitter gourd`, `Jowar(Sorghum)`).
  - `canonical_crop_id` remained `null` on **`17` / `50` (`34%`)** due to live AGMARKNET spelling variants (`Paddy(Common)`, `Green Gram(Moong)(Whole)`, `Red gram/Arhar/Tur(whole)`, `Cucumbar(Kheera)`, `Coriander(Leaves)`, `Kabuli Chana(Chickpeas-White)`, `Copra`, `Amaranthus`, `Elephant Yam(Suran)/Amorphophallus`, `Linseed`, `basil`, `Fish`) — handled safely without guessed merges.
  - `canonical_market_id` remained `null` (`0 / 50` exact hits with `worldLocations.json`) because the first `50` alphabetical/page-1 records came from smaller rural/regional APMCs not yet in `worldLocations.json`. Even so, SQLite lookup by exact normalized `(state, district, market)` successfully retrieved local observations!
- **Negative / Safety Controls (Verified via Isolated Unit Tests in `test_market_pipeline.py`):** Confirmed invalid `min > modal` ordering rejection, `NaN` rejection, future-date rejection, outlier quarantine into `quarantined_records`, and non-overwrite of `verified_official` rows by `unverified` payloads without inserting fake rows into `agropulse_market.db`.

---

## 7. Provenance and Read-Path Verification

Verified live against `MarketPriceService.get_market_price()` backed by the `50` ingested SQLite rows:

| Query Case | Resolved Output Summary | Provenance Check |
|---|---|---|
| **1. Exact verified same-day observation** (`Carrot`, `Nagpur / APMC Kamthi`, `reference_date=2026-12-11`) | `price_per_quintal=3350.0`, `data_classification="LIVE_MARKET_PRICE"`, `is_synthetic=False`, `is_verified_real_data=True`, `as_of_date="2026-12-11"` | Verified same-day reporting classification |
| **2. Same exact row with later reference date** (`Carrot`, `Nagpur / APMC Kamthi`, `reference_date=2026-12-12`) | `price_per_quintal=3350.0`, `data_classification="HISTORICAL_OBSERVATION"`, `is_synthetic=False`, `is_verified_real_data=True`, `as_of_date="2026-12-11"` | Older cached records **never** labeled live |
| **3. Different mandi in same state** (`Carrot`, `Pune / Gultekdi Market Yard`, `reference_date=2026-12-11`) | `price_per_quintal=3350.0`, `data_classification="ESTIMATED_VALUE"`, `is_synthetic=False`, `is_verified_real_data=True`, `source_name="AgroPulse Verified State Aggregate (Maharashtra)"` | Clear state aggregate estimate |
| **4. Unsynced market & crop** (`Wheat`, `Hyderabad / Bowenpally Market`) | `price_per_quintal=2468.86`, `data_classification="SYNTHETIC_DEMO_DATA"`, `is_synthetic=True`, `is_verified_real_data=False`, `as_of_date=None` | Synthetic fallback clearly disclosed |

---

## 8. Test Results (Mocked Automated Checks Executed Cleanly)

All checks passed after live verification:
1. **Backend Unit Tests (`backend/`):** `.\venv\Scripts\python.exe -m unittest discover -s tests -v`
   - **Exit Code:** `0` — **28 tests ran in 53.215s — OK** (mocked HTTP transport, isolated temp DBs; no live network dependency).
2. **Frontend TypeScript Checks (`frontend/`):**
   - `npx tsc -b --pretty false` -> **Exit Code: `0`**
   - `npx tsc -p tsconfig.json --noEmit --pretty false` -> **Exit Code: `0`**
3. **Frontend Unit Tests (`frontend/`):** `node --test tests\*.test.mjs`
   - **Exit Code: `0`** — **5 passed, 0 failed**.
4. **Frontend Production Build (`frontend/`):** `npm run build`
   - **Exit Code: `0`** — `✓ built in 39.10s`.
5. **Diff Check (`repo root`):** `git diff --check`
   - **Exit Code: `0`**.

---

## 9. Remaining Limitations

1. **Observed AGMARKNET Alias Gaps in Live Data:** `9ef84268-...` returned variants absent from `crop_registry.py` (`"Paddy(Common)"`, `"Green Gram(Moong)(Whole)"` without space, `"Red gram/Arhar/Tur(whole)"`, `"Cucumbar(Kheera)"`) and a state spelling variant (`"Keralam"`). Left untouched in Phase 3B.4 per verification-only scope; clean alias expansion should be prioritized before bulk backfill.
2. **Mandi Coverage Gap (`worldLocations.json`):** `worldLocations.json` lists `93` major Indian hubs while `data.gov.in` spans thousands of smaller rural APMCs (`0 / 50` mapped to `canonical_market_id` in the first alphabetical page, though exact `(state, district, market)` lookups still resolve from SQLite).
3. **Missing Arrivals & Commercial CEDA Terms:** `data.gov.in` JSON price resources lack arrival volume; CEDA `terms-of-use` returned `403` to scripted access, so CEDA commercial eligibility remains unconfirmed.
4. **UTC vs. IST Date Boundary:** Because `market_validator` / `market_price_service` use UTC dates (`2026-12-11` when local time is `00:00–05:29 IST` on `2026-12-12`), IST-midnight reporting alignment should be standardized cleanly before production scheduling.

---

## 10. Confirmation that `.joblib` Artifacts Remain Unchanged

All three `.joblib` files in `backend/models/` remain completely unchanged:
- `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`)
- `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`)
- `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`)

---

## 11. Confirmation that No Commit or Push Occurred

No Git commit, push, or history rewrite occurred, zero tracked application files were modified, `backend/.env` was not altered, and no secrets were logged.
