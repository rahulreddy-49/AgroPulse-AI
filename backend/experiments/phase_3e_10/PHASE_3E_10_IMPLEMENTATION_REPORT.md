# Phase 3E.10 — Production Hardening, Dependency Remediation & Catalog Performance Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase:** `3E.10` — Production Hardening, Dependency Remediation & Catalog Performance  
**Starting HEAD:** `97c2271996984181d1000d7660a194035a80074a`  
**Date:** `2026-12-20`  
**Policy Locks:** `REAL_MARKET_DATA_ONLY = TRUE`, `SYNTHETIC_PRICE_GENERATION = PROHIBITED`, `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`, `TEMPORAL_LEAKAGE = PROHIBITED`, `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`, `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`, `DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`

---

## 1. Executive Summary & Files Changed

| File | Action | Purpose |
|---|---|---|
| `frontend/src/utils/apiConfig.ts` | Created | Fail-closed production `VITE_API_URL` validator rejecting missing, invalid, credential/query-bearing, or loopback URLs without exposing secret tokens |
| `frontend/src/api/service.ts` | Modified | Integrated `resolveApiConfig()` and fail-closed Axios request guard; retained localhost fallback strictly in non-production builds |
| `frontend/src/pages/Dashboard.tsx` | Modified | Replaced hardcoded `localhost:8000` error string with `API_BASE_URL` |
| `frontend/tests/apiConfig.test.mjs` | Created | Tests for dev default, prod URL validation, missing prod URL, loopback blocking, same-origin proxy opt-in, and secret redaction |
| `frontend/package.json`, `frontend/package-lock.json` | Modified | Controlled Group A (`axios`, `react-router-dom`) + Group B semver (`vite` -> `7.3.8`, lockfile transitives) upgrades eliminating all 19 npm advisories (`0` remaining) |
| `backend/requirements.txt`, `backend/requirements-lock.txt` | Modified / Created | Pinned all 15 direct runtime dependencies to verified Python `3.12.10` versions and generated full 60-line transitive `requirements-lock.txt` |
| `backend/main.py` | Modified | Added `is_production_env()`, `get_production_config_status()`, `validate_production_config(strict=...)` on `ENV=production` startup, placeholder key rejection, and environment-aware `/docs`, `/redoc`, `/openapi.json` gating |
| `backend/services/statistical_forecast_service.py` | Modified | Added bounded per-worker `cachetools.TTLCache(maxsize=128, ttl=60.0)` with `threading.RLock`, single-flight per-key lock coalescing, automatic SQLite file+WAL fingerprint invalidation, `invalidate_cache()`, and `get_cache_stats()` |
| `backend/tests/test_phase3e10_hardening_and_cache.py` | Created | Tests for production config fail-closed validation, `/docs` toggling, cache hits/misses/TTL expiration/invalidation/DB change, concurrent single-flight coalescing, error non-caching, and prod DB cached-vs-uncached parity |
| `backend/experiments/phase_3e_10/*` | Created | 5 Phase 3E.10 hardening, security, performance, dependency, and deployment configuration deliverables |

---

## 2. Summary of Hardening & Performance Improvements

- **Frontend Production URL Safety:** Built `frontend/dist` with `VITE_API_URL=https://api.example.invalid` verified `0` occurrences of `localhost:8000` (`DIST_CLEAN_NO_LOCALHOST_FALLBACK`).
- **npm Vulnerabilities:** Reduced from `19` (`2` critical, `12` high, `3` moderate, `2` low) -> **`0` (`0` across all severities across `328` packages)**.
- **Python Reproducibility:** `pip check` reports `No broken requirements found`; direct packages pinned in `backend/requirements.txt` and full environment recorded in `backend/requirements-lock.txt`. *(Known limitation: clean-room temporary venv PyPI install hit DNS `NameResolutionError` resolving `files.pythonhosted.org` for `cffi-2.1.1`; full clean-room network installation should be verified in target CI/CD).*
- **Statistical Catalog Latency (`PHASE_3E_10_PERFORMANCE_COMPARISON.json`):**
  - `/forecast/statistical/coverage` p95 improved from `462.63 ms` -> **`5.49 ms`** (**84.3x**).
  - `/forecast/statistical/series?limit=200` p95 improved from `415.54 ms` -> **`15.25 ms`** (**27.2x**).
  - `10` concurrent clients (`50` mixed requests) p95 dropped from `12,071.06 ms` -> **`697.09 ms`** (**17.3x**), wall time `28,853.57 ms` -> **`2,853.64 ms`** (`0.0%` errors).
  - Single-worker in-process TTL cache architecture and per-worker multi-process semantics documented explicitly.

---

## 3. Full Verification & Protected Hash Integrity

- **Backend Unittest Suite:** `.\venv\Scripts\python.exe -m unittest discover -s tests -v` -> **`Ran 99 tests in 104.961s — OK`** (`exit 0`, zero failures/skips)
- **Frontend Unit Tests:** `node --test tests/*.test.mjs` -> **`17 / 17 passed`** (`600.529ms`, `exit 0`)
- **TypeScript Check:** `npx tsc -p tsconfig.json --noEmit --pretty false` -> `exit 0`
- **Production Build:** `VITE_API_URL=https://api.example.invalid npm run build` -> `exit 0` (`25.65s`, zero `localhost:8000` fallback in `dist/`)
- **npm Audit:** `0 vulnerabilities` (`exit 0`)
- **Diff Hygiene:** `git diff --check` -> `exit 0`
- **Protected SHA-256 Hashes (100% Unchanged):**
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`
