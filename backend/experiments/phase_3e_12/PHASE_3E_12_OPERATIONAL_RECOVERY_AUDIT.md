# AgroPulse-AI — Phase 3E.12 Operational, Health & Recovery Audit

**Phase:** 3E.12 — Forecast Service Performance & Production Deployment Gate  
**Baseline Commit:** `62397b9685f70c81810b6b81d686ec4395ad8b05`

---

## 1. Health Checks & Honest Readiness Hardening

### 1.1 Implemented Hardening (`backend/main.py` & `backend/services/market_repository.py`)
1. **`probe_market_database()` & Enhanced `GET /health`:**
   - `/health` now probes `statistical_forecast_service.db_path` read-only (`?mode=ro`, `PRAGMA query_only = ON`, `SELECT 1 FROM market_observations LIMIT 1`) rather than unconditionally returning `"healthy"`.
   - Reports distinct status booleans separating **application readiness**, **database/forecast readiness**, and **legacy synthetic ML model readiness**:
     - `"app_ready"`: `true`
     - `"database_ready"`: `bool`
     - `"forecast_service_ready"`: `bool`
     - `"model_loaded"`: `bool` (legacy RandomForest artifact check)
     - `"database_error"`: sanitized type/status message or `null` (never exposes filesystem paths or secrets)
     - `"status"`: `"healthy"` only when `database_ready and model_loaded`, otherwise `"degraded"`.
2. **Strict Orchestrator Readiness Probe (`GET /health/ready`):**
   - Returns HTTP **`200`** (`status: "ready"`) when `database_ready` is true (preserving statistical forecast availability even if legacy model state differs), and HTTP **`503`** (`status: "unavailable"`) when the SQLite market database is unavailable.
3. **Production DB Configuration Guard (`get_production_config_status()` & `get_market_db_path()`):**
   - `get_market_db_path()` now honors `MARKET_DB_PATH` cleanly and falls back to `AGROPULSE_DB_PATH` if configured, aligning code with `deploy/backend.env.template`.
   - In `ENV=production`, if `MARKET_DB_PATH` / `AGROPULSE_DB_PATH` is explicitly configured to a missing or empty/unreadable DB file, `validate_production_config(strict=True)` blocks startup cleanly (`RuntimeError` referencing only variable name `MARKET_DB_PATH`, zero secret values exposed).

---

## 2. Isolated Operational & Failure Verification (`test_phase3e12_readiness.py` & 2-Worker Rehearsal)

| Check / Failure Scenario | Test Mechanism | Observed Result |
| :--- | :--- | :--- |
| Database Missing / Unavailable | `test_health_distinguishes_database_and_model_readiness` (patched non-existent DB) | `/health` -> `200` (`status="degraded"`, `database_ready=false`, `forecast_service_ready=false`, path masked); `/health/ready` -> **`503`** (`unavailable`) |
| Legacy Model Unloaded w/ Valid DB | `test_health_distinguishes_database_and_model_readiness` (`crop_model.model=None`) | `/health` -> `status="degraded"`, `database_ready=true`, `model_loaded=false`; `/health/ready` -> `200` (`database_ready=true`, `model_loaded=false`) |
| Missing/Wrong `MARKET_DB_PATH` in Prod | `test_production_config_blocks_misconfigured_market_db_path_safely` | Startup blocked (`RuntimeError`), `missing_or_invalid_vars=['MARKET_DB_PATH']`, **0 secrets logged** |
| Missing `ALLOWED_ORIGINS` / Placeholders | `test_phase3e10_hardening_and_cache.py` | Fails closed (`RuntimeError`), wildcard `*` stripped, `/docs`, `/redoc`, `/openapi.json` return `404` when `ENV=production` |
| Read-Only Forecast SQL Enforcement | `test_readonly_forecast_connection_enforces_query_only_and_busy_timeout` | `PRAGMA query_only = 1`, `PRAGMA busy_timeout = 15000`; `DELETE` raises `OperationalError` |
| Env Var Fallback Resolution | `test_get_market_db_path_supports_primary_and_fallback_env_var` | `MARKET_DB_PATH` prioritized, `AGROPULSE_DB_PATH` supported |
| Shutdown & Restart DB Recovery | `run_phase_3e_12_audits.py` (2-worker WAL shutdown + cold restart) | Shutdown left `PRAGMA integrity_check = [("ok",)]`; restarted in **`8,055.19 ms`**, `/health = 200`, `coverage = 3121` |
| Frontend Prod `VITE_API_URL` Guard | `apiConfig.test.mjs` + dist scan (`LOC_HITS=0`) | Blocks empty/loopback/credentialed URLs in prod; `dist` contains `0` `localhost:8000` fallbacks |

---

## 3. Documented Startup Ordering Note

- Because `backend/main.py` instantiates `MarketPriceService()` at module import time (`MarketRepository().init_schema()`), production scripts **must set `MARKET_DB_PATH` in the process environment before importing `main` / starting Uvicorn** (as standard in `systemd` `EnvironmentFile` and PaaS runtime env vars). Failing to pre-set it defaults to `backend/data/agropulse_market.db`, while configuring a bad explicit path in `ENV=production` fails closed inside `lifespan` via `validate_production_config(strict=True)`.
