# AGROPULSE-AI — PHASE 3C.3: DATA RELIABILITY, MAPPING & COVERAGE IMPROVEMENTS REPORT

**Date:** 2026-12-12 IST (`2026-12-11` UTC)  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Diagnose and harden historical AGMARKNET pagination determinism and date-window completeness, classify all remaining unmapped crops/non-crop labels and state/mandi variants without inventing entities, audit quarantined records (`Manawar APMC / Maize`), expose read-only SQLite historical coverage & 4-state availability analysis, align frontend provenance labels for verified observations, and validate end-to-end without ML retraining or altering `.joblib` / `.env`.

---

## 1. Root Cause of Unstable Pagination (`data.gov.in`)

During Phase 3C.2 (`35985678-0d79-46b4-9ed6-6f13308a1d24`), Pilot Run 1 (`per_date_limit=80`, `2026-12-06..2026-12-11`) inserted `401` observations, whereas repeating the exact same call (Pilot Run 2) yielded `307` duplicates plus `94` different observations.

**Verified Root Causes:**
1. **Unsorted Exact-Date Sub-Sampling:** `Exact-Date` queries sent `filters[Arrival_Date]=DD/MM/YYYY` with `limit=80` (out of ~18,000–19,000 rows per day) **without specifying `sort[Market]` or `sort[Commodity]`** (the two sort keys officially declared in resource metadata `ORDER`). `api.data.gov.in` runs over an Elasticsearch shard cluster (`agmarknet_new`), so unsorted partial slices reflect mutable shard hit ordering across retries.
2. **Undetected Partial Boundaries & Early Stop Gap:** Previously, `ingestion_runs` did not track `payload["total"]` per queried date (`api_total`), nor did the pagination loop exit immediately when `date_collected >= api_total_int` on page boundaries (`len(page_records) == page_limit`), leaving partial vs. complete date windows undistinguished.
3. **API Availability & Multi-Filter Timeout Limitation Observed Live (`03:22 IST` / `21:52 UTC`):** Live benchmark calls to `api.data.gov.in` (`no_sort_06_12`, `sort_market_06_12`, `sort_arrival_date_desc`, `sort_arrival_and_market`) all hit `35s` `ReadTimeout` / `ConnectTimeout` during that off-hours upstream maintenance/latency window.

---

## 2. Changes Made to Historical Ingestion

Implemented in [market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py) and [market_repository.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py):

1. **Supported Deterministic Sorting by Default:** `sync_historical_resource(..., deterministic_sort=True)` appends `sort[Market]=asc` and `sort[Commodity]=asc` on exact-date queries (the exact fields declared in `ORDER`), and appends `sort[Market]=asc` as secondary sort on `sort[Arrival_Date]` sweeps (`ordering_mode="sorted_market_commodity"` / `"sorted_arrival_date_*"`).
2. **Explicit Partial vs. Complete Date-Window Tracking:** Every queried date inspects `payload.get("total")` (`api_total`) and sets `"status": "complete"` **only** when `fetch_status == "ok"` and the full partition was exhausted (`len(page_records) < page_limit` or `date_collected >= api_total_int`). Capped/truncated slices (`per_date_limit`, `max_records`, `max_pages`, `MAX_API_OFFSET=10000`, or HTTP errors) are explicitly marked `"partial"` with reasons stored in `ingestion_runs.window_complete`, `date_completeness_json`, and `ordering_mode`.
3. **Page-Boundary Exhaustion Fix:** Stopped redundant trailing requests once `date_collected >= api_total_int` (Case A) or `len(raw_records) >= api_total_int` (Case B).
4. **Daily Resource Priority Preserved:** Maintained `UNIQUE(arrival_date, state, district, market, commodity, variety, grade)` and read-path ordering (`9ef84268-...` daily ticker preferred over `35985678-...` historical archive on identical date).

---

## 3. Determinism Assessment & Honest Evidence

- **Is repeated ingestion strictly guaranteed deterministic upstream?** **Best-effort where supported; NOT unconditionally guaranteed for partial unexhausted slices on `api.data.gov.in`.**
- **Verified Evidence:**
  - When a full day/partition fits inside the bounded limit (verified live on `2026-12-11` where `api_total=2`: Run 3 returned `fetched=2, inserted=0, updated=0, duplicates=2`) or when mocked/deterministic server sorting honors `(sort[Market], sort[Commodity])` (`Phase3C3ReliabilityAndCoverageTests.test_deterministic_sort_params_and_partial_vs_complete_date_windows`), repeated runs are **100% deterministic (`0` inserts on repeat)** and accurately flagged `window_complete=True`.
  - When requesting a small partial slice (`per_date_limit < api_total`) from `data.gov.in`, we pass `sort[Market]=asc&sort[Commodity]=asc`, **and honestly mark `window_complete=False` (`"partial"`)** because shared `(Market, Commodity)` keys spanning multiple `(Variety, Grade)` rows can still tie-break across shards upstream and because `03:22 IST` API timeouts prevented live post-edit verification of `sort[Market]` latency.

---

## 4. Crop Mapping Improvements and Unresolved Names

Preserved [crops.json](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/data/crops.json) at **`193` unique crops across `12` categories (`0` duplicates)** and updated [crop_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/crop_registry.py):

- **Catalogue Summary (`CropRegistry.get_summary()`):** `193` canonical crops — **`43` verified**, **`21` needs_review**, **`129` unmapped**, plus **`6` classified non-crop labels** and **`2` explicitly ambiguous labels**.
- **Newly Verified AGMARKNET Aliases Added (No Separate Crops Merged):**
  - `Tapioca` (`64` DB rows) -> `Cassava` (`cassava`)
  - `Thondekai` (`59` rows) -> `Ivy Gourd (Tindora)` (`ivy_gourd_tindora`)
  - `Ridgeguard(Tori)` (`52` rows) -> `Ridge Gourd` (`ridge_gourd`)
  - `Raddish` (`32` rows) -> `Radish` (`radish`)
  - `Chikoos(Sapota)` (`12` rows) -> `Sapota (Chikoo)` (`sapota_chikoo`)
  - `Green Peas` (`5` rows) -> `Peas` (`peas` — kept separate from dry pulse `Field Pea (Matar Dry)`)
  - `Lak(Teora)` (`2` rows) -> `Lathyrus (Khesari)` (`lathyrus_khesari`)
  - `Methi Seeds` (`1` row) -> `Fenugreek` (`fenugreek` — kept separate from `Fenugreek Leaves (Methi)`)
  - `Kodo Millet(Varagu)` (`1` row) -> `Kodo Millet` (`kodo_millet`)
  - `Isabgul(Psyllium)` (`1` row) -> `Isabgol` (`isabgol`)
  - `French Beans(Frasbean)` (`1` row) -> `Green Beans` (`green_beans` — kept separate from `Rajma`)
- **Explicitly Separated `non_crop` Labels (`59` DB rows across `6` strings, NOT added to `crops.json`):**
  - Fuelwood (`non_crop_fuel`): `Firewood` (`53`)
  - Livestock (`non_crop_livestock`): `Cow` (`2`), `Ox` (`1`), `She Buffalo` (`1`), `Goat` (`1`)
  - Aquaculture (`non_crop_aquaculture`): `Fish` (`1`)
- **Remaining Unresolved / `needs_review` Strings Across All `545` DB Rows:**
  - `needs_review` (ambiguous or unseparated variety grades): `buttery` (`1`), `basil` (`1`), `Chili Red` (`1`), `Corriander seed` (`4`), `Bajra(Pearl Millet/Cumbu)` (`3`), `Sesamum(Sesame,Gingelly,Til)` (`2`), `Ginger(Dry)` (`1`), `Green Chilli` (`1`).
  - `unmapped_crop_commodities`: **`0`** remaining unmapped crop strings in SQLite (`484 / 486` agricultural rows matched to `46` canonical crop IDs).

---

## 5. Mandi Mapping Improvements and Unresolved Names

Updated [mandi_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/mandi_registry.py) strictly against verified [worldLocations.json](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/data/worldLocations.json) without inventing markets or lat/lng coordinates:

- **Improvements Implemented:**
  - Expanded `STATE_OFFICIAL_ALIASES`: `"chattisgarh" -> "chhattisgarh"`, `"nct of delhi" -> "delhi"`, `"andaman and nicobar" -> "andaman and nicobar islands"`, `"jammu & kashmir" -> "jammu and kashmir"`.
  - Added exact-district collision-verified word-multiset matching (`match_type="token_order"`, checked for 0 collisions across all `worldLocations.json` districts), safely resolving `"RYTHU BAZAR MEHDIPATNAM"` (`Telangana / Hyderabad`) -> `"Mehdipatnam Rythu Bazar"`.
- **SQLite Mandi Resolution Audit (`545` observations across `354` distinct mandis):**
  - **Matched Canonical Mandis:** **`6`** (`exact_match_rows`: `0`, `alias_match_rows`: `6`, `token_order_match_rows`: `1`; `0` false merges)
  - **Ambiguous Mandis:** **`0`**
  - **Unresolved Mandis Kept Explicitly for Review:** **`348`** (`district_not_in_registry`: `252`, `state_not_in_registry`: `49`, `market_not_in_district_registry`: `47` distinct sub-district/neighborhood yards such as Tamil Nadu Uzhavar Sandhais, `APMC Hingna`, `APMC Katol`, `Pune(Moshi)`).

---

## 6. Quarantined & Rejected Record Audit

Inspected `quarantined_records` (`2` rows from Pilot Runs 1 & 2) and `rejected_records` (`0` rows):

- **Manawar APMC Audit (`Madhya Pradesh / Dhar / Manawar APMC / Maize / 2026-12-06`):**
  - **Verbatim `raw_payload_json` stored from HTTP response:** `{"Arrival_Date": "06/12/2026", "Commodity": "Maize", "Commodity_Code": 4, "District": "Dhar", "Grade": "FAQ", "Market": "Manawar APMC", "Max_Price": 2700, "Min_Price": 6.35, "Modal_Price": 2500, "State": "Madhya Pradesh", "Variety": "Local"}`.
  - **Diagnosis:** **Source-side AGMARKNET data entry anomaly (`Min_Price: 6.35` JSON float directly in upstream API payload)** — *not* a Python parsing error. It legitimately violates `MAX_INTRADAY_SPREAD_RATIO` (`2700.0 / 6.35 = 425.2x > 20.0x`), whereas modal/max prices (`2500`/`2700`) show typical quintal pricing (~₹2500/qtl).
  - **Policy Preserved:** Validation strictness kept intact, quarantined audit records (`id=1`, `id=2`) preserved untouched, zero rows deleted.

---

## 7. Historical Coverage Statistics & Endpoint (`GET /market/coverage`)

Added `MarketRepository.get_coverage_summary(...)`, `check_market_availability(...)`, and read-only `GET /market/coverage` in [main.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/main.py), exposing live SQLite statistics with explicit 4-state availability semantics (`OBSERVATION_AVAILABLE`, `PARTIAL_DATE_WINDOW`, `DATE_COLLECTED_COMMODITY_UNAVAILABLE`, `DATE_NOT_COLLECTED`, `NO_OBSERVATION_EXISTS`) — never substituting ₹0 for absent dates:

- **Stored Date Span:** `2026-12-06` to `2026-12-11` (`6` calendar dates collected, `0` skipped dates inside span; `2026: 545` / `2026-12: 545`).
- **Source Breakdown:** `545` total observations = `495` historical (`35985678-...`) + `50` daily (`9ef84268-...`).
- **Classification Eligibility Breakdown:** `50` `LIVE_MARKET_PRICE`-eligible rows (same-day `9ef84268-...` on `2026-12-11`) and `495` `HISTORICAL_OBSERVATION` rows (`35985678-...`), with dynamic `ESTIMATED_VALUE` and `SYNTHETIC_DEMO_DATA` fallback documented clearly.
- **Geography Coverage:** **`21` states/UTs**, **`185` districts**, **`354` mandis** (led by `Madhya Pradesh`, `Tamil Nadu`, `Uttar Pradesh`, `Maharashtra`, `Keralam`).
- **Date-Window Completeness Tracked:** `0` complete historical windows, `3` explicitly marked `partial` runs (`ingestion_runs` #3, #4, #5 recorded before Phase 3C.3 schema upgrade; future complete runs set `window_complete=1`).

---

## 8. Dashboard & Frontend Verification

Inspected [Dashboard.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/pages/Dashboard.tsx), [MarketCharts.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/MarketCharts.tsx), [ArbitragePanel.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ArbitragePanel.tsx), [PredictionCard.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/PredictionCard.tsx), [ProfitSimulator.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ProfitSimulator.tsx), and [provenance.ts](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/utils/provenance.ts):

- **Fixed Provenance Labeling Mismatches:**
  - `Dashboard.tsx` previously hardcoded `"Simulated Market Price Vectors"`, `"Simulated 12M Range"`, and `"Simulated Trend (Demo)"` even when `marketProvenance.isSynthetic === false`. Updated cleanly to display `"Verified Market Price Vectors"`, `"Observed Price Range"`, `"Observed Trend"`, and `As of {asOfDate}` whenever verified live/historical/estimated data is present, while keeping `"Simulated ..."` for synthetic demo responses.
  - `MarketCharts.tsx` previously rendered `{activeCrop} Demo Series (₹/qtl)` unconditionally; updated to render `{activeCrop} Observed Series (₹/qtl)` and `As of {asOfDate}` for verified non-synthetic payloads.
  - Verified `ProfitSimulator`, `ArbitragePanel`, `PredictionCard`, and `CropSelector` retain strict synthetic/historical separation and allow all 193 crops to stay selectable without fabricating prices.

---

## 9. Backend & Frontend Test Results

1. **Backend Unit Tests (`backend/`):** `.\venv\Scripts\python.exe -m unittest discover -s tests -v`
   - **Exit Code:** `0` — **`Ran 34 tests in 61.957s — OK`** *(all mocked HTTP transports + isolated temporary SQLite DBs; zero failures, zero skipped)*
2. **Frontend TypeScript Checks (`frontend/`):**
   - `npx tsc -b --pretty false` -> **Exit Code: `0`**
   - `npx tsc -p tsconfig.json --noEmit --pretty false` -> **Exit Code: `0`** *(removed 4 temporary tsc-emitted files afterwards)*
3. **Frontend Unit Tests (`frontend/`):** `node --test tests\*.test.mjs`
   - **Exit Code:** `0` — **`5 passed, 0 failed`**
4. **Frontend Production Build (`frontend/`):** `npm run build`
   - **Exit Code:** `0` — `✓ built in 43.84s`
5. **Diff Whitespace Check:** `git diff --check` -> **Exit Code: `0`**

---

## 10. `.joblib` Artifact Integrity Verification

Verified untouched on disk (`backend/models/`):
- `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`)
- `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`)
- `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`)

---

## 11. Modified and Created Files

### Modified
- [backend/main.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/main.py)
- [backend/services/market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py)
- [backend/services/market_repository.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py)
- [backend/services/crop_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/crop_registry.py)
- [backend/services/mandi_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/mandi_registry.py)
- [backend/tests/test_market_pipeline.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/tests/test_market_pipeline.py)
- [frontend/src/pages/Dashboard.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/pages/Dashboard.tsx)
- [frontend/src/components/MarketCharts.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/MarketCharts.tsx)
- [frontend/tests/dataProvenance.test.mjs](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/tests/dataProvenance.test.mjs)

### Created
- [PHASE_3C_3_DATA_RELIABILITY_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3C_3_DATA_RELIABILITY_REPORT.md)

---

## 12. Remaining Limitations

1. **API Nightly Latency & Unverified Live `sort[Market]` Timing:** Live `api.data.gov.in` probes at `03:22 IST` hit `35s` timeouts before executing another live ingestion pass, so `sort[Market]=asc&sort[Commodity]=asc` determinism under live partial load rests on API `ORDER` metadata compliance plus mocked unit tests rather than a live off-hours rerun.
2. **Mandi Hub Coverage (`6 / 354` Mapped):** `worldLocations.json` covers `93` major Indian hubs, leaving `348` smaller regional APMCs & neighborhood Uzhavar Sandhais in SQLite accurately unmapped until an authoritative geocoded mandi master is integrated.
3. **6-Day Curated Depth:** Local SQLite holds `545` rows across `2026-12-06..2026-12-11`; multi-year commodity-filtered backfill (`2021–2026`) remains deferred to the approved real-data collection & ML retraining phase.

---

## 13. Git Status and No-Commit Confirmation

- `git status --short` shows only the 9 modified source/test files above and `?? PHASE_3C_3_DATA_RELIABILITY_REPORT.md`.
- Zero `.env`, secrets, `.db`, or temporary build artifacts are staged or tracked.
- **Explicit confirmation:** No Git commit, push, or history rewrite occurred, no ML models were retrained, and `backend/.env` was not altered.

