# AgroPulse-AI — Phase 3E.13 Deployment Configuration & Secret Safety Audit

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Secret Exposure Audit:** **PASS** (zero credentials printed, committed, or bundled)

---

## 1. Environment Variable Inventory (Keys Only — Zero Values Read or Logged)

| Variable | Scope | Staging / Prod Requirement | Safe Default / Failure Mode |
| :--- | :--- | :--- | :--- |
| `ENV` | Backend | `"staging"` or `"production"` | `"development"` locally; both `staging` and `production` enforce strict fail-closed validation |
| `ALLOWED_ORIGINS` | Backend | Explicit HTTPS origin JSON list (`["https://..."]`) | Fails closed `[]` + blocks startup in strict mode; wildcard `*` stripped |
| `ADMIN_API_KEY` | Backend (Secret) | Strong `>= 16`-char random key (separate staging vs prod) | Placeholders rejected; `/upload` returns `503`/`401`/`403`; startup blocked if missing in strict env |
| `SECRET_KEY` | Backend (Secret) | Strong `>= 16`-char random key (separate staging vs prod) | Placeholders rejected; startup blocked if missing in strict env |
| `MARKET_DB_PATH` | Backend | Persistent block disk DB path (`AGROPULSE_DB_PATH` supported as fallback) | Verified pre-startup in strict env; blocks startup without leaking path secrets if missing/empty |
| `MODEL_STORAGE_PATH` | Backend | Persistent/read-only path containing `.joblib` files | Honored by `get_model_storage_dir()` in `ml_service.py` (fixed in Phase 3E.13!) |
| `ENABLE_API_DOCS` | Backend | `"false"` in staging & production | `/docs`, `/redoc`, `/openapi.json` return `404` when false in staging/prod |
| `LOG_LEVEL` | Backend | `"INFO"` (supports `DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`) | Configured cleanly in `configure_logging()` (`main.py`) |
| `MAX_UPLOAD_BYTES` | Backend | `5242880` (`5 MB`) | Streaming size enforcement on `/upload` |
| `DATA_GOV_API_KEY` | Backend (Secret) | Upstream AGMARKNET key (server-side only) | Never sent to frontend |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `CEDA_API_KEY` | Backend (Secret) | Optional upstream AI/market providers | Server-side only |
| `VITE_API_URL` | Frontend (Build-Time) | `https://staging.<domain>/api` or `https://<domain>/api` | Fail-closed if missing/loopback/query-bearing in Vite prod build (`apiConfig.ts`) |
| `VITE_ALLOW_SAME_ORIGIN_PROXY` | Frontend (Build-Time) | `"false"` (or `"true"` only for same-origin `/api` proxy opt-in) | Prevents silent fallback to `localhost:8000` |

---

## 2. Configuration Gaps Closed in Phase 3E.13

1. **`ENV=staging` Security Parity (`backend/main.py`):** Previously `is_production_env()` applied strict CORS, placeholder-secret rejection, and `/docs` hiding only to `ENV=production`/`prod`. Updated via `is_strict_env()` so `ENV=staging` enforces identical fail-closed controls.
2. **`MODEL_STORAGE_PATH` Wiring (`backend/services/ml_service.py`):** Previously `CropPriceModel` ignored `MODEL_STORAGE_PATH`. Added `get_model_storage_dir()` so persistent model mounts (`deploy/*.backend.env.template`) load `.joblib` artifacts from the configured volume.
3. **Separate Staging vs. Production & Complete Linux Templates (`deploy/`):**
   - [staging.backend.env.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/staging.backend.env.template), [production.backend.env.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/production.backend.env.template)
   - [staging.frontend.env.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/staging.frontend.env.template), [production.frontend.env.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/production.frontend.env.template)
   - [agropulse-backend.service.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/agropulse-backend.service.template) (`systemd` hardened `--workers 1` unit)
   - [nginx-spa.conf.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/nginx-spa.conf.template) (TLS 1.2/1.3 reverse proxy, security headers, hidden `.db`/`.env` deny)
   - [backup-sqlite.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/backup-sqlite.sh.template), [healthcheck-agropulse.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/healthcheck-agropulse.sh.template), [logrotate-agropulse.conf.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/logrotate-agropulse.conf.template), [rollback-release.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/rollback-release.sh.template).
4. **No Docker Added:** Host-native `systemd` + `uvicorn` + `nginx` avoids container layer complexity for local-POSIX SQLite persistence and keeps the deployment surface lean.
