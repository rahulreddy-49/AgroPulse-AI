# Phase 3E.9 — Deployment Rollback & Incident Readiness Plan

**Date:** `2026-12-20`  
**Previous Verified Known-Good Commit:** `343d8c792c14b5ce5c2bfc6190f7f292000476f7` (`origin/main`)  
**Policy Locks:** `REAL_MARKET_DATA_ONLY = TRUE`, `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Protected Artifact & Backup Requirements

Before any future deployment or restart:
1. Record SHA-256 hashes of:
   - `backend/data/agropulse_market.db` (`3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`)
   - `backend/models/crop_price_v2.joblib` (`704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`)
   - `backend/models/metadata_v2.joblib` (`9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`)
   - `backend/models/scaler_v2.joblib` (`9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`)
2. Create an online consistent SQLite backup (`sqlite3.Connection.backup()`) on persistent storage and verify `PRAGMA integrity_check = ok` and `PRAGMA foreign_key_check = []` before cutting over traffic.
3. Verify external environment configuration (`ENV=production`, explicit `ALLOWED_ORIGINS`, `ADMIN_API_KEY`, `VITE_API_URL`, LLM/AGMARKNET keys) is backed up securely in the host secret manager — never in Git.

---

## 2. Rollback Decision & Health-Check Failure Criteria

Trigger immediate rollback if any of the following occur post-deploy:
- `GET /health` returns non-200 or `model_loaded != true` for `> 30` seconds.
- `GET /forecast/statistical/coverage` returns non-200, unexpected `0` series, or `>= 5xx` errors on `> 2%` of requests.
- `GET /market/observations` returns malformed pagination, SQLite lock/error `500`, or cross-origin CORS failures against the deployed frontend origin.
- Browser SPA refresh on `/forecasts` or `/explorer` returns HTTP `404` due to missing static host rewrite rules.
- Unintended modifications to SQLite DB contents or `.joblib` hashes are detected.

---

## 3. Application Rollback Procedure

1. **Halt / Drain Traffic:** Put frontend/reverse proxy in maintenance or shift weighted routing back to the previous healthy release (`343d8c792c14b5ce5c2bfc6190f7f292000476f7`).
2. **Restore Backend Code & Env:** Redeploy container/tag built from commit `343d8c792c14b5ce5c2bfc6190f7f292000476f7`; confirm `ENV=production`, explicit `ALLOWED_ORIGINS`, and `ADMIN_API_KEY` remain intact.
3. **Restore Static Frontend Bundle:** Serve the previous verified `frontend/dist` build artifacts with matching `VITE_API_URL`.
4. **Verify Models & DB Integrity:**
   - Check SHA-256 hashes of `.joblib` files on persistent volume.
   - Run read-only SQLite `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.
   - If the database was corrupted or altered unexpectedly, stop all backend writers, move the bad file aside for forensics, restore the verified pre-deploy SQLite `.backup()` copy, and re-run integrity + row-count verification (`market_observations`, `world_countries`, `agricultural_markets`, `crop_registry_catalog`).
5. **Smoke Verify Endpoints:** Test `/health`, `/forecast/statistical/coverage`, `/forecast/statistical/{market}/{crop}`, `/market/observations`, and browser load on `/forecasts`.
6. **Incident Logging:** Record timestamp (UTC), failing commit/artifact ID, impacted endpoints, error/log signatures (redacting all credentials), DB integrity status, rollback completion time, and follow-up remediation owner.
