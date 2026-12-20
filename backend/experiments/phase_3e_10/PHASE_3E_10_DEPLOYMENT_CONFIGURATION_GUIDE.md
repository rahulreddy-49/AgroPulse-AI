# Phase 3E.10 — Platform-Neutral Deployment Configuration Guide

**Status:** Configuration specification ONLY.  
**Notice:** **A production hosting provider has NOT yet been selected, and NO hosting configuration has been deployed (`DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`).**

---

## 1. Persistent Storage & File Availability (Critical Architecture Constraint)

- **SQLite and model files require persistent block storage.** `backend/data/agropulse_market.db` (`166.85 MB`) and `backend/models/*.joblib` are NOT stored on Git (`.db` is gitignored).
- **Ephemeral filesystems (e.g., stateless containers without persistent mounts or serverless functions) are unsuitable** for the current SQLite-backed deployment architecture and would lose market, geographic, and model artifacts on restart.
- Mount a persistent volume at `/app/backend/data` (and `/app/backend/models` or bake immutable v2 `.joblib` artifacts into the verified container image with startup SHA-256 verification).

---

## 2. Required Environment Variable Names (Never Commit Values)

### Backend (`ENV=production` fails closed at startup unless all below are valid)
- `ENV`: Set to `production`
- `ALLOWED_ORIGINS`: Explicit JSON array or comma-separated HTTPS origin allowlist (e.g., `["https://app.example.com"]`); wildcard `*` is stripped and disallowed
- `ADMIN_API_KEY`: High-entropy secret (`>= 16` chars, non-placeholder) protecting `/upload` and `/admin/ingest/*`
- `SECRET_KEY`: High-entropy application secret (`>= 16` chars, non-placeholder)
- `DATA_GOV_API_KEY`: Official data.gov.in AGMARKNET API credential
- `GROQ_API_KEY` / `GEMINI_API_KEY`: AI service credentials (server-side only)
- `ENABLE_API_DOCS`: Optional; keep `false` (default) in production so `/docs`, `/redoc`, `/openapi.json` return `404`
- `MAX_UPLOAD_BYTES`: Optional CSV upload limit (defaults to `5242880` bytes)

### Frontend (Vite Build-Time Configuration)
- `VITE_API_URL`: Explicit HTTPS URL of the deployed FastAPI backend (e.g., `https://api.example.com`). Production builds fail closed at runtime and block API requests if `VITE_API_URL` is missing, invalid, embeds credentials/queries, or points to localhost/loopback.
- `VITE_ALLOW_SAME_ORIGIN_PROXY`: Optional `true` ONLY when a reverse proxy forwards `/forecast`, `/market`, `/geo`, `/predict`, etc. from the exact same origin.

---

## 3. Build & Start Commands

- **Backend Start Command:**
  ```bash
  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2
  ```
  *(Note: Statistical catalog TTL caches are bounded per-worker in-process with `60s` TTL and automatic SQLite file+WAL fingerprint invalidation.)*
- **Frontend Production Build Command:**
  ```bash
  VITE_API_URL="https://<your-api-origin>" npm ci && VITE_API_URL="https://<your-api-origin>" npm run build
  ```

---

## 4. SPA Rewrite, Health Check, Backup & Rollback Requirements

- **SPA Route Rewrite:** Static host or reverse proxy serving `frontend/dist/` MUST rewrite unknown routes (`/* -> /index.html`, HTTP `200`) so browser refreshes on `/forecasts`, `/explorer`, and `/dashboard` resolve cleanly.
- **Health Check:** Poll `GET /health` expecting HTTP `200` with `"status": "healthy"` and `"model_loaded": true`.
- **Scheduled Backup Strategy:** Execute online SQLite `sqlite3.Connection.backup()` off the persistent volume on a regular schedule to durable object storage and verify `PRAGMA integrity_check = ok` and `PRAGMA foreign_key_check = []`.
- **Rollback Readiness:** Retain previous verified Git release tag (`97c2271` / `343d8c7`), `.joblib` SHA-256 baseline hashes, pre-deploy SQLite backup, and secret manager values as documented in `backend/experiments/phase_3e_9/PHASE_3E_9_DEPLOYMENT_ROLLBACK_PLAN.md`.
