# AgroPulse-AI — Phase 3D.2: First Verified Real-World Data Integration Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Base Commit / Branch:** `main` (`757f99c`) — *No commits or pushes performed in Phase 3D.2*  
**Date Completed (UTC):** `2026-12-13T17:40:00+00:00`  

---

## 1. Executive Summary

Phase 3D.2 implemented and verified **three independently verified real-world data adapters** and persisted their observations in **isolated, provenance-aware SQLite tables** without modifying or contaminating the existing Indian AGMARKNET `market_observations` dataset (`9,642` rows), canonical crop registry (`198` crops), `.joblib` ML model artifacts (`3` files), `.env` configuration, or frontend UI:

1. **European Commission Agri-Food Cereal Prices (`global_ec_agrifood_cereal_prices`):**
   - `2,313` bounded records fetched across `FR`, `DE`, `ES`, `IT`, `PL` (`2026-01-05` to `2026-12-06`; `5,074` total records available in those five country responses, capped at `500` records/country).
   - `2,312` validated, `2,269` inserted (`1,690` mapped to `wheat`/`barley`/`maize`; `579` preserved with `canonical_crop_id=NULL` as `UNMAPPED_SOURCE_PRODUCT`), `43` in-payload duplicate conflicts skipped, `1` upstream malformed record rejected (`DE:Feed maize:118`, price literal `€#######`) and logged to `external_rejected_records`.
   - All prices strictly preserved in **`EUR/tonne`** across **`7` distinct market stages** (`stageName` never merged).

2. **World Bank Commodity Price Data — The Pink Sheet (`global_worldbank_pink_sheet`):**
   - Live `.xlsx` downloaded cleanly (`workbook_sha256`: `d7a0549513bec7dc4e3d86973f9ff723082cfd045b2c4a3283b6a4088ecc4e14`) and parsed strictly with Python stdlib (`zipfile + xml.etree.ElementTree`, zero new dependencies added).
   - Workbook spans `1960-01` to `2026-11` (`803` months); bounded ingestion covered **`2020-01` to `2026-11`** (`83` months matched, `720` earlier months skipped outside window).
   - Out of `71` series columns: `25` verified primary crop series (`1,923` rows mapped), `11` processed/sugar derivative series (`913` rows stored cleanly as `UNMAPPED_SOURCE_PRODUCT` with `canonical_crop_id=NULL`), `35` non-crop energy/metals/fertilizer/livestock series skipped cleanly.
   - `152` missing cells (`…`) skipped cleanly (never zero-filled). Total `2,836` validated & inserted (`1,508` **`USD/mt`**, `1,328` **`USD/kg`**), `0` rejected.

3. **NASA POWER Agroclimatology Daily Point API (`climate_nasa_power_agroclimatology`):**
   - Strictly enforces **verified SQLite coordinate provenance** (`lat IS NOT NULL AND lng IS NOT NULL AND coordinate_granularity != 'none'`). Any market lacking verified coordinates is blocked before any HTTP call.
   - Initial bounded run (`run_id=19`): `5` coordinate-verified Indian mandis (`Nagpur / Kalamna Market Yard`, `Solapur APMC`, `Nizamabad Turmeric Yard`, `Baramati APMC`, `Karond Krishi Upaj Mandi Bhopal`, all `district_centroid`) across `14` days (`2026-11-15` to `2026-11-28`) × `8` approved parameters (`T2M`, `T2M_MAX`, `T2M_MIN`, `PRECTOTCORR`, `ALLSKY_SFC_SW_DWN`, `RH2M`, `WS10M`, `GWETROOT`) = **`560` fetched, `560` validated, `560` inserted, `0` rejected**.
   - Idempotency rerun (`run_id=20` on Nagpur Kalamna): **`112` fetched, `0` inserted, `112` duplicate conflicts skipped**.

---

## 2. Files Added & Modified

- **New Backend Modules:**
  - `backend/services/external_data_repository.py` — Isolated SQLite schema (`raw_ingestion_payloads`, `international_commodity_benchmarks`, `weather_daily_observations`, `external_rejected_records`, `source_watermarks`), idempotent batch insertion, verified-coordinate lookup, paginated read queries.
  - `backend/services/external_adapters/__init__.py`
  - `backend/services/external_adapters/base.py` — Bounded `httpx.Client` transport helper (`retries=0` on 400/401/403/404/422/429, exponential backoff only on `5xx`/timeouts) and SHA-256 hashing.
  - `backend/services/external_adapters/ec_cereal_adapter.py` — `EcAgriFoodCerealAdapter` (European decimal comma parser, `EUR/tonne` + stage preservation, strict verified cereal map).
  - `backend/services/external_adapters/world_bank_pink_sheet_adapter.py` — `WorldBankPinkSheetAdapter` (pure-stdlib `.xlsx` parser, `USD/mt` & `USD/kg` preservation, missing-cell guard, primary vs processed classification).
  - `backend/services/external_adapters/nasa_power_adapter.py` — `NasaPowerClimateAdapter` (verified-coordinate guard, `<=31` day bound, `-999.0` fill sentinel + physical bounds rejection).
  - `backend/cli_ingest_external.py` — Manual bounded CLI entrypoint (`--source ec|worldbank|nasa`).
- **Modified Backend API:**
  - `backend/main.py` — Added `external_data_repository` and **read-only** endpoints `GET /external/sources/status`, `GET /external/benchmarks`, `GET /external/weather/daily`, and `GET /external/import-runs`.
- **New Test Suite:**
  - `backend/tests/test_external_ingestion_3d2.py` — Zero-network deterministic unit & API integration tests covering all 3 adapters, retry policies, European decimal commas, `.xlsx` missing-cell semantics, coordinate blocking, sentinel filtering, AGMARKNET isolation, FK integrity, and FastAPI pagination.
- **Reports Generated:**
  - `PHASE_3D_2_REAL_WORLD_INGESTION_REPORT.md`
  - `PHASE_3D_2_SOURCE_IMPORT_SUMMARY.json`
  - `PHASE_3D_2_DATA_VALIDATION_REPORT.json`
  - `PHASE_3D_2_DATABASE_SCHEMA_REPORT.json`
  - `PHASE_3D_2_SOURCE_MAPPING_REPORT.json`

---

## 3. Database Architecture & Integrity Verification

### 3.1 Isolated Schema Summary
| SQLite Table | Purpose | Row Count | Unique Constraints / Foreign Keys |
|---|---|---:|---|
| `raw_ingestion_payloads` | Raw HTTP payload/manifest archive with SHA-256 & HTTP status | `12` | `UNIQUE(source_id, request_signature, payload_sha256)` |
| `international_commodity_benchmarks` | Isolated EC (`EUR/tonne`) & World Bank (`USD/mt`, `USD/kg`) observations | `5,105` | `UNIQUE(source_id, series_code, country_code, market_name, observation_start_date, observation_end_date, price_stage)`, `FK(payload_id) -> raw_ingestion_payloads(id)` |
| `weather_daily_observations` | NASA POWER daily weather strictly anchored to verified coordinates | `560` | `UNIQUE(source_id, market_id, observation_date, parameter_name)`, `FK(payload_id) -> raw_ingestion_payloads(id)` |
| `external_rejected_records` | Invalid prices/sentinels/blocked payloads preserved for audit | `1` | Audited per `import_run_id` |
| `source_watermarks` | Bounded partition watermarks across adapters | `11` | `PRIMARY KEY(source_id, partition_key)` |

### 3.2 Baseline Preservation & Integrity Hashes
- **Pre-3D.2 Database Backup:** `backend/data/agropulse_market.db.pre_3d2_backup.db` (`SHA256`: `2A6825B427F92D6B678D32C5CEB1BFAE84B893AB42F1FD061918CDEC0986C1CF`)
- **Post-3D.2 Database File:** `backend/data/agropulse_market.db` (`SHA256`: `F73B35A97BA3E88DF7D1826DA795228006E0B57A76265F49450BEC274F9E5B04`)
- **AGMARKNET `market_observations` Check:** `9,642` rows before & after; tuple-stream SHA-256 identical (`34e22aae4b94b57e890144eca3f72750206c75be1b2ac4adf4df6ff6310cabfd`).
- **Locked `.joblib` Artifacts Unchanged:**
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
- **`backend/.env` Unchanged:** `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`
- **SQLite Checks:** `PRAGMA integrity_check` = `ok`; `PRAGMA foreign_key_check` = `[]` (0 violations).

---

## 4. Source Mapping Discipline Summary

- **EC Cereals Mapped (`1,690` rows):** `Milling wheat`, `Feed wheat`, `Breadmaking common wheat` → `wheat`; `Feed maize` → `maize`; `Feed barley`, `Malting barley` → `barley`.
- **EC Cereals Unmapped (`579` rows preserved with `canonical_crop_id=NULL`):** `Durum wheat` (`192`), `Milling rye` (`105`), `Triticale` (`77`), `Feed rye` (`58`), `Feed oats` (`56`), `Wheat bran` (`49`), `Milling oats` (`33`), `Rye of breadmaking quality` (`9`). None forced or merged incorrectly into `wheat`/`rye`/`oats`.
- **World Bank Primary Crops Mapped (`1,923` rows across `25` series):** `Wheat, US HRW/SRW` (`wheat`), `Rice` 4 export quotes (`rice`), `Maize` (`maize`), `Barley` (`barley`), `Sorghum` (`sorghum`), `Soybeans` (`soybean`), `Groundnuts` (`groundnut`), `Cotton, A Index` (`cotton`), `Coffee, Arabica/Robusta` (`coffee`), `Tea` 4 series (`tea`), `Cocoa` (`cocoa`), `Banana, Europe/US` (`banana`), `Orange` (`orange`), `Rubber, RSS3/TSR20` (`rubber`), `Tobacco, US import u.v.` (`tobacco` — verified unmanufactured leaf in Pink Sheet `Description` sheet).
- **World Bank Processed Derivatives Unmapped (`913` rows across `11` series):** Vegetable oils (`Coconut oil`, `Groundnut oil **`, `Palm kernel oil`, `Palm oil`, `Rapeseed oil`, `Soybean oil`, `Sunflower oil`), `Soybean meal`, and `Sugar, EU/US/world` retained explicitly with `canonical_crop_id=NULL`.

---

## 5. Verification Results (Latest Post-Edit Run)

| Check Command | Scope | Result | Exit Code |
|---|---|---|---:|
| `.\venv\Scripts\python.exe -m unittest discover -s tests -v` (`backend/`) | Full backend suite including 4 new Phase 3D.2 deterministic adapter/API tests | `Ran 55 tests in 30.407s` — `OK` (`0` failed, `0` skipped) | `0` |
| `npx tsc -p tsconfig.json --noEmit --pretty false` (`frontend/`) | Frontend TypeScript check | Clean pass | `0` |
| `node --test tests/*.test.mjs` (`frontend/`) | Frontend unit tests | `8/8` passed (`0` failed, `0` skipped) | `0` |
| `npm run build` (`frontend/`) | Production Vite bundle | Built cleanly (`dist/`) | `0` |
| `git diff --check` | Patch & whitespace check | Clean | `0` |

---

## 6. Known Limitations & Remaining Scope

- **EC Country & Temporal Scope:** Phase 3D.2 executed a bounded test ingest across `FR`, `DE`, `ES`, `IT`, `PL` (`max_records_per_country=500`, cutting off earlier 2026 weeks for `DE` (`980` avail), `ES` (`1,873` avail), and `IT` (`1,408` avail)). Remaining EU countries and remaining weeks are explicitly recorded as *not yet queried*.
- **World Bank Historical Depth:** Workbook history spans `1960-01` to `2026-11`; bounded ingest loaded `2020-01..2026-11` (`83` months). Earlier `1960-01..2019-12` months can be backfilled on demand without schema changes.
- **NASA POWER Market Depth:** Only `5` coordinate-verified Indian mandis over `14` days (`2026-11-15..2026-11-28`) were ingested in this bounded verification phase. Additional coordinate-verified markets or longer date windows (`<=31` days per API request chunk) remain *not yet queried*. Markets lacking verified coordinates remain blocked by design.
- **Zero-ML-Retraining Scope:** Existing synthetic baseline `.joblib` models and synthetic market endpoints remain isolated from external tables until an explicit future ML training phase.

