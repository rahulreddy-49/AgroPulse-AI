# Phase 3D.2 — Independent Read-Only Integration Integrity Audit

**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Audit Date (UTC):** `2026-12-13T18:05:00+00:00`  
**Overall Result:** **PASS WITH WARNINGS** (Zero `FAIL` checks; `3` non-blocking `WARNING` findings documented below)  

This audit was performed strictly **read-only**: SQLite verification used OS-enforced `?mode=ro` connections, endpoint inspection used a temporary snapshot copy in `tempfile.TemporaryDirectory()`, and zero application files, database rows, `.env` values, `.joblib` artifacts, or Git refs were altered.

---

## 1. Check Matrix Summary

| Area | Check | Status | Notes / Code References |
|---|---|---:|---|
| **EC Agri-Food** | Decimal-comma parsing & invalid rejection | **PASS** | `ec_cereal_adapter.py:45-97`; live `DE:Feed maize:118` (`€#######`) routed to `external_rejected_records` |
| **EC Agri-Food** | `EUR/tonne` & marketing stage separation | **PASS** | `2,269` rows `EUR / EUR/tonne`, `7` distinct `price_stage` values; stage included in `UNIQUE` key (`external_data_repository.py:86-94`) |
| **EC Agri-Food** | Unmapped products accessible & provenance | **PASS** | `579` unmapped rows (`canonical_crop_id=NULL`); `43` skipped duplicates confirmed in raw JSON as EC `weekNumber` `53` vs `1` rollover |
| **World Bank** | `.xlsx` stdlib parsing, dates & `USD/mt` vs `USD/kg` | **PASS** | `world_bank_pink_sheet_adapter.py:110-228`; `1,508` `USD/mt` and `1,328` `USD/kg` rows separated cleanly |
| **World Bank** | Missing `…` cells skipped (never `0.0`) | **PASS** | `152` cells skipped (`run_id=18`); SQLite `MIN(price_value)` = `0.23` (`USD/kg`) / `80.4` (`USD/mt`) |
| **World Bank** | Derivatives unmapped & non-crop skipped | **PASS** | `913` oil/meal/sugar rows kept `NULL`; `35` non-crop columns excluded; `GLOBAL_MONTHLY_BENCHMARK` + `HISTORICAL_OBSERVATION` |
| **NASA POWER** | Verified coords only, no HTTP for `NULL` coords | **PASS** | `external_data_repository.py:422,446-448`; SQLite join found `0` violations across `560` rows; mock test confirmed `0` HTTP calls for `NULL` coords |
| **NASA POWER** | `<=31` day cap, units, `-999.0` sentinel filtering | **PASS** | `nasa_power_adapter.py:31,96-99`; `0` sentinel/bound violations across `560` rows (`C`, `mm/day`, `MJ/m^2/day`, `%`, `m/s`, `1`) |
| **NASA POWER** | Explicit gridded label & CLI limit guard | **WARNING** | No explicit `observation_nature` field in `weather_daily_observations` API payload; CLI `--limit` defaults to `500` (`cli_ingest_external.py:36`) |
| **Database** | `PRAGMA integrity_check` & FK / key / SHA checks | **PASS** | `ok`, `[]` FK errors, `0` duplicate keys, `0` payload SHA/FK mismatches |
| **Database** | Multi-step transaction boundaries | **WARNING** | Per-batch inserts are atomic, but raw payload + rejected batch + observation batch + watermark run in separate transactions per partition |
| **Isolation** | AGMARKNET, 198-crop registry & ML isolation | **PASS** | `9,642` AGMARKNET rows bit-for-bit identical (`34e22aae4b94b57e890144eca3f72750206c75be1b2ac4adf4df6ff6310cabfd`); `.joblib` hashes unchanged |
| **API & Security** | Read-only routes, bounds, zero secret leakage | **PASS** | 4 `GET` routes only (`main.py:823-884`); `POST` returns `405`; `limit=5000` returns `422`; `0` secrets exposed |
| **Regression & Git** | Test suites, `tsc`, Vite build, `git diff --check` | **PASS (with test note)** | `55/55` backend tests, `8/8` frontend tests, `tsc` `0`, Vite build `0`, `git diff --check` `0`; mock-only HTTP tests & `GET /external/benchmarks` added via audit verification |

---

## 2. Independent Database Measurements (`?mode=ro`)

Executed against `file:C:/AgroPulseAI/AgroPulse-AI/backend/data/agropulse_market.db?mode=ro`:

- `PRAGMA integrity_check;` → **`ok`**
- `PRAGMA foreign_key_check;` → **`[]`** (`0` violations)
- **Measured Row Counts:**
  - `market_observations`: `9,642` (`35985678-0d79-46b4-9ed6-6f13308a1d24`: `9,592`; `9ef84268-d588-465a-a308-a864a43d0070`: `50`; all `INR/quintal`)
  - `raw_ingestion_payloads`: `12`
  - `international_commodity_benchmarks`: `5,105` (`EC`: `2,269`; `WB USD/kg`: `1,328`; `WB USD/mt`: `1,508`)
  - `weather_daily_observations`: `560` (`5` markets × `14` days × `8` parameters)
  - `external_rejected_records`: `1` (`DE:Feed maize:118`, `invalid_or_missing_price:'€#######'`)
  - `source_watermarks`: `11`
  - External `ingestion_runs` (`id IN (17, 18, 19, 20)`): all `status='completed'`, exact run accounting verified (`2313/2312/2269/43/1`, `2988/2836/2836/0/0`, `560/560/560/0/0`, `112/112/0/112/0`).
- **Key & Join Integrity Queries:**
  - Composite duplicate group queries (`HAVING c > 1`) → `0` benchmark duplicates, `0` weather duplicates.
  - Raw payload FK & SHA-256 mismatch check → `0` benchmark mismatches, `0` weather mismatches.
  - Benchmark price sanity (`price_value IS NULL OR price_value <= 0`) → `0` violations.
  - Weather coordinate provenance join against `agricultural_markets` → `0` violations (`coordinate_granularity != 'none'`, `ABS(w.latitude - m.lat) <= 1e-6`).
  - Weather sentinel/bounds check (`<= -900.0` or physical violation) → `0` violations.
  - **EC `43` Duplicate Root Cause Check:** Parsed stored `raw_ingestion_payloads` (`id` `1..5`) in Python; all `43` collisions occurred in week `29/06/2026..05/07/2026` where the EC API emitted two rows per `(memberStateCode, marketName, productName, beginDate, endDate, stageName)` differing solely by EU cereal marketing-year `weekNumber` (`53` vs `1`). Composite `UNIQUE` key behavior prevented double counting.
- **Immutability Hashes:**
  - `market_observations` ordered row hash (`SELECT * FROM market_observations ORDER BY id` pre backup vs post): **`34e22aae4b94b57e890144eca3f72750206c75be1b2ac4adf4df6ff6310cabfd`** (exact match).
  - Canonical `crop_registry` entries: **`198`**.
  - `.joblib` hashes: `crop_price_v2.joblib` (`704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`), `metadata_v2.joblib` (`9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`), `scaler_v2.joblib` (`9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`).
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`.

---

## 3. Discovered Warnings & Test Limitations

1. **WARNING — NASA POWER Gridded Data Distinction in API Output (`backend/services/external_data_repository.py:536-546`):**
   `query_weather_daily_observations` returns raw columns plus `market_name`, `country_iso2`, `admin_level_1`, `admin_level_2`. Although `source_id`, `source_url`, and `coordinate_provenance` (`district_centroid|...`) identify the NASA POWER point estimate, there is no dedicated response metadata field explicitly stating `"gridded satellite/model agroclimatology (not ground station sensor)"`.
2. **WARNING — CLI Default Market Limit (`backend/cli_ingest_external.py:36,65` & `backend/services/external_adapters/nasa_power_adapter.py:106`):**
   `--limit` defaults to `500` in `cli_ingest_external.py` and flows directly into `auto_select_limit` when `--market-ids` is omitted; `NasaPowerClimateAdapter.ingest_markets` does not enforce an upper market count cap on `auto_select_limit`.
3. **WARNING — Partition-Level Transaction Boundaries (`external_data_repository.py:298-385`, `ec_cereal_adapter.py:286,398-408`, `world_bank_pink_sheet_adapter.py:348,495-505`, `nasa_power_adapter.py:273,347-357`):**
   Each batch observation insert is atomic inside one SQLite transaction (`with self._write_lock, self._connect() as conn:`). However, within each partition (country in EC, workbook in WB, market in NASA), `record_raw_payload`, `insert_rejected_batch`, batch observation insert, and `upsert_watermark` commit separately, and earlier partitions commit before later ones run. If a downstream SQLite error occurs mid-partition after `record_raw_payload` or in a later partition, previously committed partitions/payloads persist alongside `status='failed'` or `'partial'`.
4. **Test Limitation (`backend/tests/test_external_ingestion_3d2.py`):**
   Tests deterministically use `httpx.MockTransport` and an in-memory `.xlsx` fixture; `GET /external/benchmarks` was verified during this audit against a temporary DB snapshot rather than inside `test_external_ingestion_3d2.py`.

---

## 4. Regression & Git Integrity Results

- **Backend tests:** `.\venv\Scripts\python.exe -m unittest discover -s tests -v` (`backend/`) → **`Ran 55 tests in 74.901s` — `OK` (`0` failed, `0` skipped, exit `0`)**.
- **Frontend typecheck:** `npx tsc -p tsconfig.json --noEmit --pretty false` (`frontend/`) → **exit `0`**.
- **Frontend unit tests:** `node --test tests/*.test.mjs` (`frontend/`) → **`8/8` passed (`0` failed, `0` skipped, exit `0`)**.
- **Frontend production build:** `npm run build` (`frontend/`) → **exit `0`**.
- **API Route Check (Temp Snapshot):** `GET /external/sources/status`, `/external/benchmarks`, `/external/weather/daily`, `/external/import-runs` all returned `200`; `POST /external/benchmarks` returned `405`; `limit=5000` returned `422`; `0` secret substrings matched.
- **Git state:** `git diff --check` → **exit `0`**. Only `backend/main.py` modified among tracked files (+64/-0 lines in Phase 3D.2); zero commits, pushes, or staged modifications performed.

