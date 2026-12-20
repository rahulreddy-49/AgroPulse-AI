# AgroPulse-AI — Phase 3E.13 Isolated Staging Application & Performance Validation Report

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Environment Mode:** Isolated `ENV=staging`, Single Uvicorn Worker (`--workers 1`), Isolated WAL SQLite Copy (`12,428` verified observations including `+1` controlled staging write), Custom `MODEL_STORAGE_PATH` copy, Static `frontend/dist` SPA Loopback Preview Server  
**Data Disclosure:** All records in the isolated staging database are copies of verified real production AGMARKNET/external observations (`+1` controlled test write on `2026-12-19` inside temp DB only; zero synthetic prices, zero production DB mutations).  
**Evidence:** [run_phase_3e_13_staging_validation.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_13/run_phase_3e_13_staging_validation.py) | [phase_3e_13_measurements.json](file:///c:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_13/phase_3e_13_measurements.json)

---

## 1. Functional, SPA & Connectivity Verification Results

| Validation Check | Status / Result | Evidence |
| :--- | :---: | :--- |
| Staging Cold Startup (`ENV=staging`, `MODEL_STORAGE_PATH`, WAL DB) | **PASS** (`3,720.80 ms`) | `/health/ready` returned `200` cleanly |
| `GET /health` | **`200`** (`healthy`) | `app_ready=true`, `database_ready=true`, `forecast_service_ready=true`, `model_loaded=true` (`v2.0.0`, `synthetic_baseline`) |
| `GET /health/ready` | **`200`** (`ready`) | Distinguishes DB/app readiness from model readiness |
| `GET /forecast/statistical/coverage` | **`200`** | Served verified coverage summary |
| `GET /forecast/statistical/series?limit=25` | **`200`** | Served eligible series catalog |
| `GET /forecast/statistical/{market}/{crop}` (`h=1`, `h=3`, `h=7`) | **`200` / `200` / `200`** | All 3 causal horizons verified (`Banthara APMC / Wheat / Dara / FAQ`) |
| `GET /geo/countries`, `GET /geo/markets?limit=10`, `GET /crops/registry?limit=10` | **`200` / `200` / `200`** | Paginated `50` countries (`252` total), markets, and `198` canonical crops |
| Static Frontend SPA Routing (`/`, `/dashboard`, `/forecasts`, `/explorer`) | **`200` / `200` / `200` / `200`** | Served `frontend/dist/index.html` cleanly with `<div id="root">` |
| CORS Preflight (`Origin: http://127.0.0.1:<fe_port>`) vs Disallowed (`https://evil.untrusted.example`) | **`200` allowed / `400` blocked** | Echoed exact `Access-Control-Allow-Origin` ONLY for allowlisted frontend origin (`null` for untrusted origin) |
| API Docs Suppression (`ENV=staging`, `ENABLE_API_DOCS=false`) | **`404` / `404` / `404`** | `/docs`, `/redoc`, `/openapi.json` disabled |
| Error Handling Guardrails | **PASS** | Unknown series `404`, bad horizon `h=99` -> `400`, `/upload` without key -> `401`, `/upload` bad key -> `403` |
| Shutdown & Restart Recovery | **PASS** | Shutdown `2.58 ms`, `PRAGMA integrity_check=[("ok",)]`, restart `3,729.57 ms`, `coverage = 3,121` |

---

## 2. Single-Worker WAL Staging Performance Validation vs. Acceptance Targets

| Endpoint / Metric | Requests (OK/Fail) | p50 (ms) | p95 (ms) | Max (ms) | Throughput (req/s) | Target | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Cold Start to `/health/ready` | `1` (`200`) | — | **`3,720.80`** (`3.72 s`) | `3,720.80` | — | Accounted in `30s` probe | **PASS** |
| Warm `/forecast/statistical/coverage` | `30 / 0` (`0%` fail) | `2.10` | **`12.54`** | `19.78` | `294.37` | `p95 <= 500 ms` | **PASS** |
| Warm `/forecast/statistical/series?limit=50` | `30 / 0` (`0%` fail) | `8.79` | **`32.41`** | `33.66` | `79.55` | `p95 <= 500 ms` | **PASS** |
| Forecast (`h=1,3,7`), `1` client | `25 / 0` (`0%` fail) | `26.59` | `64.33` | `161.91` | `27.44` | `< 1%` error rate | **PASS** |
| Forecast (`h=1,3,7`), `5` clients | `40 / 0` (`0%` fail) | `170.28` | `219.77` | `234.96` | `30.39` | `< 1%` error rate | **PASS** |
| Forecast (`h=1,3,7`), `10` clients | `60 / 0` (`0%` fail) | `248.28` | **`595.33`** | `603.27` | `32.11` | `p95 <= 1,500 ms` | **PASS** |
| HTTP Failure Rate (All `185` Perf Reqs) | `185 / 0` | — | **`0.0%`** | — | — | `< 1.0%` | **PASS** |
| Worker Process RSS & Peak RSS | `2` PIDs (shim + worker) | **`227.87 MB`** | **`239.38 MB`** peak | — | `10.55 s` CPU | Fits `>= 512 MB` / `1–2 GB` VM | **PASS** |
| SQLite Integrity & Lock Errors | `0` lock/busy errors | — | — | — | — | `0` corruptions / lost rows | **PASS** |

> **Honest Caveat:** Loopback Windows validation reflects local host speed without WAN TLS overhead or remote Linux disk I/O jitter. Re-run `10`-client soak tests on the actual provisioned Linux VPS upon staging deployment authorization.
