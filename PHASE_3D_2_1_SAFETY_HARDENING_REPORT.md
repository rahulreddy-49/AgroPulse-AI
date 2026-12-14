# AgroPulse-AI — Phase 3D.2.1: External Ingestion Safety & Provenance Hardening Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Base Commit:** `main` at `79441ea` *(No staging, commits, or pushes executed)*  
**Completed (UTC):** `2026-12-13T18:45:00+00:00`  

---

## 1. Scope & Initial State

Phase 3D.2.1 resolved all three non-blocking warnings from `PHASE_3D_2_INDEPENDENT_VERIFICATION_AUDIT.md` without adding new data sources, altering ML models/features, modifying `.env` or frontend UI, or triggering new live ingestion runs.

- **Initial Git State:** Clean relative to commit `79441ea` (`main` synced with `origin/main`).
- **Pre-3D.2.1 DB Backup:** `backend/data/agropulse_market.db.pre_3d2_1_backup.db` (`SHA-256`: `F73B35A97BA3E88DF7D1826DA795228006E0B57A76265F49450BEC274F9E5B04`).

---

## 2. Files Changed & Created

| File | Purpose of Change |
|---|---|
| `backend/services/external_data_repository.py` | Added non-destructive `ALTER TABLE` provenance migration on `weather_daily_observations`, unique deduplication index `idx_ext_rejected_unique` on `external_rejected_records`, `ingestion_partition_outcomes` table, atomic per-partition transaction methods, explicit `provenance` response metadata on `/external/weather/daily` & `/external/sources/status`, and `partition_outcomes` on `/external/import-runs`. |
| `backend/services/external_adapters/base.py` | Added `redact_sensitive_text()` and scrubbed HTTP/transport error strings. |
| `backend/services/external_adapters/nasa_power_adapter.py` | Exported `DEFAULT_AUTO_MARKETS=5`, `MAX_AUTO_MARKETS=10`, `MAX_EXPLICIT_MARKETS=25`; enforced strict bounds without clamping in `validate_market_limits()`; emitted explicit gridded provenance fields; switched to atomic per-market commits & explicit `outcome_classification`. |
| `backend/services/external_adapters/ec_cereal_adapter.py` | Switched to atomic per-country partition commits, blocked watermark advancement on truncated slices (`partial_truncated`), tracked `succeeded_countries`/`failed_countries`, and scrubbed errors. |
| `backend/services/external_adapters/world_bank_pink_sheet_adapter.py` | Switched to atomic partition commits, blocked watermark advancement if truncated by `max_rows`, and scrubbed errors. |
| `backend/services/external_adapters/__init__.py` | Re-exported NASA limit constants (`DEFAULT_AUTO_MARKETS`, `MAX_AUTO_MARKETS`, `MAX_EXPLICIT_MARKETS`, `MAX_DATE_RANGE_DAYS`). |
| `backend/cli_ingest_external.py` | Replaced shared default `--limit 500` with source-specific defaults (`500` for EC, `5` for NASA) and explicit CLI validation rejecting `--limit > 10` or `<= 0` and `--market-ids > 25` or empty before invoking adapters. |
| `backend/tests/test_external_ingestion_3d2_1.py` | Added deterministic offline test suite covering schema migration & API provenance, adapter + CLI bounds, partial failure/resume, truncation watermark guard, rollback without orphans, rejection deduplication, and credential scrubbing. |

---

## 3. Resolution Evidence for Each Audit Warning

### Warning 1 — NASA POWER Gridded Model Provenance
- **Schema & Backward Compatibility:** `weather_daily_observations` now defines `measurement_type` (`GRIDDED_SATELLITE_AND_REANALYSIS_MODEL`), `data_representation`, `observation_method`, and `is_direct_station_measurement` (`0` / `False`). Verified read-only on live SQLite DB that all `560` existing rows carry these exact values without altering existing numeric measurements or deleting rows.
- **API Responses:** `GET /external/weather/daily` returns both top-level `provenance` metadata and boolean `is_direct_station_measurement: false` on every item; `GET /external/sources/status` exposes `nasa_power_provenance`. Verified against a TempDir snapshot copy (preserving `200` OK and backward-compatible keys).

### Warning 2 — Bounded NASA Market Selection Limits
- **Single Source of Truth:** `DEFAULT_AUTO_MARKETS = 5`, `MAX_AUTO_MARKETS = 10`, `MAX_EXPLICIT_MARKETS = 25`, `MAX_DATE_RANGE_DAYS = 31`.
- **Dual Enforcement:** Rejected without clamping or truncation inside both `NasaPowerClimateAdapter.validate_market_limits()` (`ValueError`) and `cli_ingest_external.py` (`SystemExit(2)`), while keeping zero HTTP requests for missing-coordinate markets.

### Warning 3 — Partial Failure Accounting, Atomic Rollback & Safe Resume
- Detailed in [PHASE_3D_2_1_TRANSACTION_AND_RESUME_DESIGN.md](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3D_2_1_TRANSACTION_AND_RESUME_DESIGN.md).
- Proven via deterministic unit tests (`test_atomic_rollback_leaves_no_orphan_payloads_or_rejections`, `test_partial_failure_watermark_resume_and_no_duplicate_rejections`): failed partition writes roll back `raw_ingestion_payloads`, `external_rejected_records`, `weather_daily_observations`/`international_commodity_benchmarks`, and `source_watermarks`, while previously completed partitions stay committed under `status="partial"` and resume without duplicate observations, payloads, or rejected records.

---

## 4. Before / After Integrity Comparison

| Metric / Artifact | Before 3D.2.1 (from Backup) | After 3D.2.1 Migration | Status |
|---|---|---|---|
| `market_observations` count | `9,642` | `9,642` | Unchanged |
| `market_observations` ordered SHA-256 | `34e22aae4b94b57e890144eca3f72750206c75be1b2ac4adf4df6ff6310cabfd` | `34e22aae4b94b57e890144eca3f72750206c75be1b2ac4adf4df6ff6310cabfd` | Exact Match |
| `international_commodity_benchmarks` count | `5,105` | `5,105` | Unchanged |
| `weather_daily_observations` count | `560` | `560` | Preserved (+4 metadata cols) |
| `canonical_crop_registry` entries | `198` | `198` | Unchanged |
| `PRAGMA integrity_check` / `foreign_key_check` | `ok` / `[]` | `ok` / `[]` | Verified |
| `crop_price_v2.joblib` SHA-256 | `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5` | `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5` | Unchanged |
| `metadata_v2.joblib` SHA-256 | `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC` | `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC` | Unchanged |
| `scaler_v2.joblib` SHA-256 | `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9` | `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9` | Unchanged |
| `backend/.env` SHA-256 | `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC` | `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC` | Unchanged |
| `agropulse_market.db` SHA-256 | `F73B35A97BA3E88DF7D1826DA795228006E0B57A76265F49450BEC274F9E5B04` | `50FE42DF984E875515C896579016ACA3834A8C8EC5D8C4D4415DFC093F7C86E3` | Migrated cleanly |

---

## 5. Verification Results (Latest Post-Edit Run)

| Check Command | Scope | Outcome | Exit Code |
|---|---|---|---:|
| `.\venv\Scripts\python.exe -m unittest discover -s tests -v` (`backend/`) | Full backend suite incl. 3D.2 + 3D.2.1 tests | `Ran 59 tests in 78.194s` — `OK` (`0` failed, `0` skipped) | `0` |
| `npx tsc -p tsconfig.json --noEmit --pretty false` (`frontend/`) | Frontend TypeScript check | Clean pass | `0` |
| `node --test tests/*.test.mjs` (`frontend/`) | Frontend unit suite | `8/8` passed (`0` failed, `0` skipped) | `0` |
| `npm run build` (`frontend/`) | Production Vite bundle | Built cleanly | `0` |
| `git diff --check` | Whitespace/patch cleanliness | Clean | `0` |

---

## 6. Known Limitations

- **Historical Pre-3D.2.1 Run Rows (`id` `17..20`):** Prior ingestion runs completed during Phase 3D.2 predated `ingestion_partition_outcomes`, so `ingestion_partition_outcomes` has `0` historical rows until new runs execute (no synthetic backfill performed).
- **World Bank Workbook Window Scope:** World Bank ingestion operates as a single workbook pass (`monthly_prices_global`), bounded optionally by `date_from`/`date_to` and `max_rows`.
- **Offline Mock Verification:** Phase 3D.2.1 behavior was verified deterministically with mocked HTTP transports and temporary SQLite databases without executing new live external requests.

