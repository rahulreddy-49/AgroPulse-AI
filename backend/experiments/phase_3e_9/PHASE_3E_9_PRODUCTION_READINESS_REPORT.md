# Phase 3E.9 — Production Readiness, Security & Deployment Rehearsal Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase:** `3E.9` — Production Readiness, Security & Deployment Rehearsal  
**Starting HEAD:** `343d8c792c14b5ce5c2bfc6190f7f292000476f7`  
**Date:** `2026-12-20`  
**Final Readiness Classification:** **`READY_WITH_RECORDED_LIMITATIONS`**  
**Policy Locks:** `REAL_MARKET_DATA_ONLY = TRUE`, `SYNTHETIC_PRICE_GENERATION = PROHIBITED`, `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`, `TEMPORAL_LEAKAGE = PROHIBITED`, `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`, `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`, `DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`

---

## 1. Security Findings & Severity Summary

Full machine-readable findings are recorded in [`PHASE_3E_9_SECURITY_AUDIT.json`](./PHASE_3E_9_SECURITY_AUDIT.json).

- **Secrets & Git Hygiene:** `0` hardcoded secret hits across `297` tracked files; only `backend/.env.example` is tracked (real `.env`, `*.db`, `*.sqlite` gitignored). Frontend source and built `dist/` bundle contain zero private API keys (`DataUpload.tsx` only reads user-entered `X-Admin-API-Key` and clears it in `finally`).
- **CORS:** `get_allowed_origins()` strips wildcard `*`, sets `allow_credentials=False`, restricts methods to `GET, POST, OPTIONS`, and fails closed (`[]`) when `ENV=production` without `ALLOWED_ORIGINS`.
- **Classified Findings:**
  - `HIGH` (`SEC-3E9-01`): `frontend/src/api/service.ts` defaults `API_BASE_URL` to `'http://localhost:8000'` in built bundle (`index-B0wtiAAd.js`) unless `VITE_API_URL` is provided at Vite build time.
  - `HIGH` (`SEC-3E9-02`): `npm audit` reported `19` advisories (`2` critical in build/dev tool `vite`, `12` high including runtime `axios` 1.13.6 and `react-router-dom` 7.13.0, `3` moderate, `2` low).
  - `MEDIUM` (`SEC-3E9-03`): Local `backend/.env` only configures external API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `DATA_GOV_API_KEY`, `CEDA_API_KEY`); target host must configure `ENV=production`, explicit HTTPS `ALLOWED_ORIGINS`, and `ADMIN_API_KEY`.
  - `MEDIUM` (`SEC-3E9-04`): `backend/requirements.txt` (`15` lines) lacks pinned `==` versions against current runtime (`fastapi 0.136.1`, `scikit-learn 1.8.0`, `numpy 2.4.4`, `joblib 1.5.3`).
  - `MEDIUM` (`SEC-3E9-05`): `/docs` and `/redoc` remain unconditionally enabled in `create_app()` regardless of `ENV`.
  - `LOW` (`SEC-3E9-06`): Pre-existing `<head>` CDN script `leaflet-heat.js` in `frontend/index.html` logs `L is not defined` outside `/forecasts`.
  - `INFORMATIONAL` (`SEC-3E9-07`): `google-generativeai` upstream deprecation warning in `backend/services/gemini_service.py`.

---

## 2. Configuration & Hosting / Persistent Storage Assessment

- **Hosting Manifests Absent:** Repository currently contains no `Dockerfile`, `render.yaml`, `vercel.json`, `Procfile`, `railway.json`, or GitHub Actions workflows.
- **Persistent SQLite Requirement:** `backend/data/agropulse_market.db` is `166.85 MB` (`174,952,448` bytes) and gitignored (`*.db`). Ephemeral container filesystems or serverless functions are unsuitable and would wipe SQLite market, geographic (`243,716` `admin_areas`, `5,714` `boundary_geometries`), and `.joblib` artifacts across restarts. A persistent block volume + scheduled `.backup()` snapshots is required.
- **SPA Routing Fallback:** Static hosting for `frontend/dist` must configure a wildcard rewrite (`/* -> /index.html`, HTTP `200`) so browser refreshes on `/forecasts`, `/explorer`, and `/dashboard` succeed without HTTP `404`.

---

## 3. Backend Reliability & API Contract Results

All tested endpoints returned expected HTTP statuses with zero stack trace or filesystem path leaks (`X-Process-Time` header active):
- `GET /health` -> `200` (`121` bytes)
- `GET /model-info` -> `200` (`601` bytes)
- `GET /forecast/statistical/coverage` -> `200` (`1,481` bytes)
- `GET /forecast/statistical/series?limit=200` -> `200` (`101,714` bytes)
- `GET /forecast/statistical/IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc/wheat?variety=Dara&grade=FAQ` -> `200` (`7,121` bytes)
- Invalid `h=2` (`400`), ambiguous sub-series (`400`), missing series (`404`), `limit=500` on `/market/observations` (`422`), SQL injection test (`200`, `total=0`), `/geo/countries` (`200`), `/geo/markets` (`200`), `/geo/coverage` (`200`), `/crops/registry` (`200`), and legacy `POST /predict` (`200`, `is_synthetic=true`, `MODEL_PREDICTION`) all behaved safely.

---

## 4. Database Backup & Restore Rehearsal Evidence

Full details in [`PHASE_3E_9_BACKUP_RESTORE_REPORT.md`](./PHASE_3E_9_BACKUP_RESTORE_REPORT.md):
- Online SQLite `.backup()` completed in `4,559.82 ms`; restore copy completed in `253.40 ms`.
- Backup and restored SHA-256 matched (`EE9ACBA70C878F115300FF6C4F7CD72FBDCA73E4B10F207E76431464B85610F3`).
- Restored `PRAGMA integrity_check = ["ok"]`, `PRAGMA foreign_key_check = []`.
- 100% row-count parity verified across all 8 audited core tables (`market_observations: 12,427`, `agricultural_markets: 2,361`, `crop_registry_catalog: 198`, `world_countries: 252`, `admin_areas: 243,716`, `boundary_geometries: 5,714`, `international_commodity_benchmarks: 5,105`, `weather_daily_observations: 10,285`) and identical `market_observations` aggregate checksum (`45267081.53`).

---

## 5. API Performance, Bounded Concurrency & Resource Measurements

Full benchmark dataset in [`PHASE_3E_9_PERFORMANCE_RESULTS.json`](./PHASE_3E_9_PERFORMANCE_RESULTS.json) *(local ephemeral Uvicorn benchmarks; zero production telemetry)*:
- **Process Memory:** Backend RSS `216.25 MB` (`234.04 MB` peak).
- **Single-Endpoint Latency (`n=15` sequential):**
  - `/forecast/statistical/coverage`: avg `449.70 ms`, p95 `462.63 ms`, `0%` errors
  - `/forecast/statistical/series?limit=200`: avg `383.92 ms`, p95 `415.54 ms`, `0%` errors
  - `/forecast/statistical/.../wheat?variety=Dara&grade=FAQ`: avg `58.12 ms`, p95 `61.07 ms`, `0%` errors
  - `/market/observations` (exact page 1): avg `55.24 ms`, p95 `57.97 ms`, `0%` errors
  - `/geo/coverage`: avg `222.95 ms`, p95 `226.08 ms`, `0%` errors
- **Bounded Concurrency (mixed statistical routes, `0%` errors across all runs):**
  - `1` client (`10` reqs): avg `270.16 ms`, p95 `456.19 ms`, wall `4,252.25 ms`
  - `5` clients (`25` reqs): avg `1,762.72 ms`, p95 `4,402.37 ms`, wall `12,233.66 ms`
  - `10` clients (`50` reqs): avg `4,687.96 ms`, p95 `12,071.06 ms`, wall `28,853.57 ms`
  *(Finding: `/coverage` and `/series` recompute walk-forward metrics synchronously across all eligible series per call, queueing under concurrent load on 1 worker.)*

---

## 6. Frontend Build & Browser Warning Findings

- **Build Metrics:** `frontend/dist` total size `1,541,104` bytes (`1.47 MB`); largest JS chunk `index-B0wtiAAd.js` (`1,173.92 KB` / `372.56 KB` gzip); lazy route `StatisticalForecastPage-DRWA0UdB.js` (`81.85 KB` / `21.86 KB` gzip).
- **Fixed Recharts Mount Warning:** Added `minWidth={0} minHeight={288} initialDimension={{ width: 640, height: 288 }}` to `ResponsiveContainer` in `frontend/src/components/forecast/StatisticalHistoryChart.tsx` with regression assertion in `frontend/tests/statisticalForecast.test.mjs`.
- **Pre-existing CDN Warning:** `leaflet-heat.js` `<head>` CDN script in `frontend/index.html` remains documented as `SEC-3E9-06` (`LOW`) without modifying unrelated map components.

---

## 7. Rollback Plan & Operational Checklists

Documented in [`PHASE_3E_9_DEPLOYMENT_ROLLBACK_PLAN.md`](./PHASE_3E_9_DEPLOYMENT_ROLLBACK_PLAN.md) and [`PHASE_3E_9_READINESS_CHECKLIST.md`](./PHASE_3E_9_READINESS_CHECKLIST.md).

---

## 8. Regression & Integrity Verification

- **Backend Unittest Suite:** `.\venv\Scripts\python.exe -m unittest discover -s tests -v` -> `Ran 94 tests in 111.322s — OK` (exit `0`)
- **Frontend Unit Tests:** `node --test tests/*.test.mjs` -> `16 / 16 passed`, `0` failed, `0` skipped (exit `0`)
- **TypeScript Check:** `npx tsc -p tsconfig.json --noEmit --pretty false` -> exit `0`
- **Production Frontend Build:** `npm run build` -> exit `0` (`43.76s`)
- **Protected SHA-256 Hashes (100% Unchanged):**
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`

---

## 9. Remaining Blockers Before Unattended Public Release

1. Provision persistent volume storage, automated SQLite backups, hosting manifests (`Dockerfile` / start commands), and SPA fallback rewrite rules (`/* -> /index.html`).
2. Configure production secrets (`ENV=production`, explicit `ALLOWED_ORIGINS`, `ADMIN_API_KEY`) and build frontend with explicit HTTPS `VITE_API_URL`.
3. Schedule controlled upgrades for reported `npm audit` runtime advisories (`axios`, `react-router-dom`) and pin `backend/requirements.txt` versions.
4. Add short-TTL caching or precomputation for `/forecast/statistical/coverage` and `/series` and run multiple workers for concurrent users.
