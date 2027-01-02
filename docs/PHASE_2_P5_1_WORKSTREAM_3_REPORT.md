# Phase 2 — P5.1: Production Readiness & Reliability Engineering
## Workstream 3: Multi-Worker Infrastructure, Redis Rate Limiting & Security Hardening Report

**Milestone:** Phase 2 — P5.1 Workstream 3 (`Multi-Worker Infrastructure, Redis Rate Limiting & Security Hardening`)

**Scope:** True multi-process worker verification, explicit Redis availability/fallback behavior, defense-in-depth security headers & `/auth/*` rate limiting, and multi-worker deployment templates

**Date:** 2027-01-02

**Status:** **Implemented, Multi-Process Tested & Live Browser QA Verified** *(Pending ChatGPT W3 review before W4)*

---

## 1. Implementation Summary

### 1.1 Redis Availability & Explicit Safe Fallback Policy ([rate_limiter.py](backend/services/rate_limiter.py))
- Preserved strict **fail-closed (`RATE_LIMIT_FAIL_CLOSED=true`)** behavior (`HTTP 503 Retry-After: 5` on Redis outage; `/health/ready` `503 unavailable`) as the default for strict multi-worker deployments.
- Replaced the silent pass-through on `fail_closed=false` with an explicit **degraded memory fallback** (`_fallback_store = InMemorySlidingWindowStore`):
  - Enforces local per-worker sliding-window limits instead of dropping throttling completely.
  - Attaches `X-RateLimit-Mode: degraded-memory-fallback` response headers.
  - Tracks `fallback_active`, `fallback_count`, and clears `shared: true` in `RateLimiter.get_runtime_status()` (`/health`, `/admin/metrics`, `/admin/config/operational`) so telemetry never pretends shared Redis coordination is healthy during degradation.
  - `ping_store()` clears `fallback_active` automatically once Redis recovers cleanly.
- Added dedicated **`auth` endpoint policy** (`DEFAULT_AUTH_LIMIT_PER_MIN = 30`, env `RATE_LIMIT_AUTH_PER_MINUTE`) protecting `POST /auth/login`, `POST /auth/register`, and `POST /auth/refresh` against brute-force flooding.

### 1.2 FastAPI Defense-in-Depth Security Hardening ([main.py](backend/main.py), [admin_governance_service.py](backend/services/admin_governance_service.py))
- Added response security headers directly inside `add_process_time_header` middleware:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: geolocation=(), microphone=(), camera=()`
  - `Cache-Control: no-store` & `Pragma: no-cache` on all `/auth/*` and `/admin/*` responses
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains` when `ENV` is staging/production
- Enforced strict startup blocking in `get_production_config_status()` if `DEBUG=true` is enabled in staging/production (`missing_or_invalid_vars` flags `DEBUG`).
- Exposed `security_headers_enabled`, `auth_rate_limiting_enabled`, and `fallback_active` cleanly in `/admin/config/operational` & `/admin/metrics`.

### 1.3 Multi-Worker Containers & Process Templates ([deploy/](deploy/))
- Added placeholder-only, secret-free multi-worker infrastructure definitions:
  - [backend.Dockerfile](deploy/backend.Dockerfile): Non-root `agropulse` Python 3.12 container running `uvicorn main:app --workers ${UVICORN_WORKERS:-2} --no-proxy-headers`.
  - [frontend.Dockerfile](deploy/frontend.Dockerfile): Multi-stage Vite build -> `nginx:1.27-alpine`.
  - [docker-compose.multiworker.yml.template](deploy/docker-compose.multiworker.yml.template): Internal Redis 7 (`--requirepass`, healthcheck, persistent AOF volume) + multi-worker backend + Nginx TLS proxy.
  - [agropulse-backend-multiworker.service.template](deploy/agropulse-backend-multiworker.service.template): Hardened systemd template requiring `redis.service` with `--workers 2 --no-proxy-headers`.
  - Updated [production.backend.env.template](deploy/production.backend.env.template) with `UVICORN_WORKERS=2`, `RATE_LIMIT_MULTI_WORKER=true`, `RATE_LIMIT_AUTH_PER_MINUTE=30`, and `DB_RELIABILITY_SNAPSHOT_TTL_SECONDS=900`.

### 1.4 Honest Fallback Telemetry UI ([AdminOperationalMetricsSection.tsx](frontend/src/components/admin/AdminOperationalMetricsSection.tsx), [admin.ts](frontend/src/types/admin.ts))
- Added explicit `isFallbackActive` (`Degraded Fallback` warning badge) rendering when `/admin/metrics` or `/admin/config/operational` reports `fallback_active: true`.

---

## 2. True Multi-Process, Fallback & Regression Test Results

- **Backend Full Regression Suite:** `python -m unittest discover -s tests -p "test_*.py"` — **`218 / 218` tests passed (`389.562s`)**.
- **Focused W3 Suite ([test_p51_multiworker_security_w3.py](backend/tests/test_p51_multiworker_security_w3.py)):** **`3 / 3` passed (`8.881s`)**:
  1. `test_two_real_uvicorn_processes_share_redis_rate_limiter_and_headers`: Spawned **two independent OS `uvicorn` processes** (`subprocess.Popen` on distinct loopback ports with `--no-proxy-headers`, isolated temp `APP_DB_PATH` & temp `MODEL_STORAGE_PATH`, and read-only `agropulse_market.db`) sharing an isolated TCP RESP2 sliding-window broker over `127.0.0.1`:
     - Both workers passed `/health/ready` (`200`), returned `shared: true, fallback_active: false`, and emitted `X-Content-Type-Options: nosniff` + `X-Frame-Options: DENY`.
     - Shared cross-process limit (`3/min` across Worker 1 + Worker 2 for `X-Forwarded-For: 198.51.100.77`) tracked `remaining: 2 → 1 → 0`, then rejected request #4 cleanly with `HTTP 429` + `Retry-After`.
     *(Honesty note: local Windows environment has no native `redis-server` daemon installed, so cross-process shared-state testing exercised two real OS Uvicorn processes talking over loopback TCP to an in-repo RESP2 test broker rather than an external native `redis-server` instance.)*
  2. `test_redis_outage_fail_closed_vs_degraded_memory_fallback`: Verified `fail_closed=True` (`HTTP 503 Retry-After: 5`), `fail_closed=False` local memory fallback enforcement (`X-RateLimit-Mode: degraded-memory-fallback`, `HTTP 429` on limit breach, `fallback_active: True` / `shared: False`), and clean recovery on `ping_store()`.
  3. `test_security_headers_auth_rate_limiting_and_strict_config_checks`: Verified `/auth/login` throttling (`HTTP 429 Retry-After`), `Cache-Control: no-store` on `/auth/*` & `/admin/*`, `Strict-Transport-Security` in production, `DEBUG=true` blocking in production, and hardened deploy template hygiene.
- **Frontend Verification (Post-Final-Edit):**
  - `node --test tests/*.test.mjs`: **`140 / 140` tests passed (`2088.2763ms`)**, including [p51Workstream3Security.test.mjs](frontend/tests/p51Workstream3Security.test.mjs)
  - `npx tsc --noEmit`: `0` errors
  - `npm run lint`: `0` errors/warnings
  - `npm run build`: passed in `19.42s` (`3,011` modules)
  - `npm audit --omit=dev`: `0` vulnerabilities

---

## 3. Live Chrome QA & Security Headers Verification (`docs/evidence/phase_2/p5_1/workstream_3/`)

- Verified live `/health` response headers against running `127.0.0.1:8000`:
  `x-content-type-options: nosniff`, `x-frame-options: DENY`, `referrer-policy: strict-origin-when-cross-origin`, `permissions-policy: geolocation=(), microphone=(), camera=()`.
- Captured Light & Dark `1440×900` screenshots on `/admin?section=metrics` with `0` console exceptions and `overflowPx: 0` (`1440×900` Dark & `390×844` Mobile):
  - `01_p51_w3_admin_metrics_1440_light.png`
  - `02_p51_w3_admin_metrics_1440_dark.png`

---

## 4. Protected Asset Checksums (`6 / 6` Verified Unchanged)

- `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
- `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
- `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
