# AgroPulse-AI — Phase 3E.11 Deployment Architecture Evaluation & Readiness Report

**Phase:** 3E.11 — Deployment Architecture Evaluation & CI/CD Readiness  
**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Starting Baseline HEAD:** `09832586799571018196538ab50b99cdfc1db72b` (`main`)  
**Mode:** Preparation & Validation ONLY (`DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`)

---

## 1. Executive Verdict

AgroPulse-AI is **CONDITIONALLY READY FOR CONTROLLED STAGING / PILOT DEPLOYMENT PREPARATION** once a persistent-volume target host is provisioned, production secrets (`CORS_ORIGINS`, `VITE_API_URL`, `AGROPULSE_RETRAIN_API_KEY`, `DATA_GOV_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`) are injected outside Git, and automated SQLite `.backup()` scheduling is enabled.

**No live deployment, cloud account signup, DNS cutover, database upload, or model retraining was executed in Phase 3E.11.**

---

## 2. Clean-Room Build & CI Verification Summary

| Component | Clean-Room Evidence | Exit Code | Key Metrics |
| :--- | :--- | :---: | :--- |
| **Backend (`requirements-lock.txt`)** | Fresh Python `3.12.10` venv (`agropulse_clean_py_3e11`) | `0` | `60` locked packages installed; `pip check` OK; **`99/99` unit tests OK (`110.570s`)**; `/health` returned `200` |
| **Frontend (`package-lock.json`)** | Fresh `agropulse_clean_fe_3e11` dir (`Node v24.18.0` / `npm 11.16.0`) | `0` | `npm ci` (`327` pkgs, `77.09s`); `0` npm audit vulns; **`17/17` tests OK**; `tsc` OK; Vite build `46.95s` (`0` localhost/secrets in `dist`) |
| **GitHub Actions CI** | `.github/workflows/ci.yml` (`CI_YML_CHECK=OK`) | `0` | `permissions: contents: read`; `backend-ci` (`requirements.txt` cross-platform Linux safe) + `frontend-ci` |

Detailed clean-room logs and the `win32_setctime==1.2.0` Windows lockfile portability finding are documented in [PHASE_3E_11_CI_CD_REPORT.md](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_11/PHASE_3E_11_CI_CD_REPORT.md).

---

## 3. Hosting Architecture Evaluation & Recommendation

Full pricing/constraint research and SQLite architectural matching are recorded in [PHASE_3E_11_HOSTING_COMPARISON.md](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_11/PHASE_3E_11_HOSTING_COMPARISON.md):

- **Option A (Recommended Best-Value Full-Stack Persistence): Single-Region VPS + Block Storage** (e.g., DigitalOcean Droplet `$6–$12/mo` 1–2 GB RAM + Block Volume `$0.10/GiB/mo` + Snapshots `$0.06/GiB/mo`, Nginx serving static `dist/` + systemd `uvicorn --workers 2` + cron `.backup()`). Eliminates stateless eviction risk and supports `--workers 2` (`~216–234 MB` RSS per worker).
- **Option B (Recommended Managed-PaaS Fastest Path): Split Static Frontend + Persistent-Disk Backend** (e.g., Cloudflare Pages / Vercel free static frontend + Render Starter `$7/mo` 512 MB RAM [`1` worker] or Standard `$25/mo` [`2` workers] + Render Persistent Disk `$0.25/GB/mo`, or Fly.io Volumes `$0.15/GB/mo` + Snapshots `$0.08/GB/mo` [first 10 GB free]). Strictly limited to single-instance SQLite writers.
- **Option C (Rejected as Primary Backend Target): Serverless / Ephemeral Containers** — Incompatible with write-capable local SQLite (`agropulse_market.db`, `42.2 MB`, `WAL` mode) and persistent ML `.joblib` artifacts without external DB/object-storage refactoring.

---

## 4. Storage, SQLite Backup & Deployment Templates

Detailed WAL mechanics, backup/restore automation, and failure recovery procedures are documented in [PHASE_3E_11_STORAGE_BACKUP_PLAN.md](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_11/PHASE_3E_11_STORAGE_BACKUP_PLAN.md).

Deployment-ready placeholder templates (containing **zero secrets**) created under `deploy/`:
- [backend.env.template](file:///C:/AgroPulseAI/AgroPulse-AI/deploy/backend.env.template) — `AGROPULSE_DB_PATH`, `CORS_ORIGINS`, `AGROPULSE_RETRAIN_API_KEY`, `DATA_GOV_API_KEY`, `CEDA_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `PORT`
- [frontend.env.template](file:///C:/AgroPulseAI/AgroPulse-AI/deploy/frontend.env.template) — `VITE_API_URL` build-time origin requirement
- [nginx-spa.conf.template](file:///C:/AgroPulseAI/AgroPulse-AI/deploy/nginx-spa.conf.template) — SPA fallback (`try_files $uri $uri/ /index.html`), `/api/` proxy, security headers, gzip
- [backup-sqlite.sh.template](file:///C:/AgroPulseAI/AgroPulse-AI/deploy/backup-sqlite.sh.template) — Online Python `sqlite3.Connection.backup()` + `PRAGMA integrity_check` + atomic staging + retention pruning

Operational pre/post-launch verification, `/health` & systemd/Nginx monitoring, and `git` + SQLite rollback runbook are documented in [PHASE_3E_11_OPERATIONAL_READINESS_CHECKLIST.md](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_11/PHASE_3E_11_OPERATIONAL_READINESS_CHECKLIST.md).

---

## 5. Pre-Deployment Rehearsal & Protected Artifact Integrity

### 5.1 Live Rehearsal Evidence (`task-4927`)
- **Health Smoke Test:** `TestClient(main.create_app())` `GET /health` -> HTTP `200`, `model_loaded: True`, `model_version: '2.0.0'`.
- **SQLite Backup & Restore Drill (`REHEARSAL_BACKUP_OK`):**
  - Online `.backup()` completed in **`2614.91 ms`** (`~2.61 s`)
  - Restored copy verified in **`233.93 ms`**
  - Backup SHA-256: `EE9ACBA70C878F115300FF6C4F7CD72FBDCA73E4B10F207E76431464B85610F3`
  - Verified row parity: `market_observations = 12,427`
  - `PRAGMA integrity_check` = `[('ok',)]`, `PRAGMA foreign_key_check` = `[]`
- **Git Rollback Checkpoints Verified:** Current `0983258`, Phase 3E.9 `97c2271`, Phase 3E.8 `343d8c7`.

### 5.2 Protected File SHA-256 Verification (Unchanged)
| Protected Artifact | SHA-256 Hash |
| :--- | :--- |
| `backend/data/agropulse_market.db` | `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6` |
| `backend/models/crop_price_v2.joblib` | `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5` |
| `backend/models/metadata_v2.joblib` | `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC` |
| `backend/models/scaler_v2.joblib` | `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9` |
| `backend/.env` | `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC` |

---

## 6. Known Limitations & Post-Rehearsal Boundaries

1. **Windows Lockfile vs. Linux CI:** `backend/requirements-lock.txt` pins `win32_setctime==1.2.0`; Linux CI cleanly uses `backend/requirements.txt` (15 cross-platform pinned deps).
2. **Memory Sizing for Workers:** With ~`216–234 MB` RSS per FastAPI worker (`CropPriceEngine` + dataset loaders), `512 MB` RAM PaaS tiers must run `1` worker; `--workers 2` requires `>= 1 GB` RAM.
3. **Frontend Bundle Chunk Warning:** Main JS chunk (`index-B-2EraUR.js`, `1,225.64 kB` raw / `380.78 kB` gzip) builds cleanly without error, though dynamic code-splitting (`manualChunks`) remains an optional future optimization.
4. **FAOSTAT Status:** `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`; only already-verified local sources (`AGMARKNET`, `EC Agri-Food`, `World Bank Pink Sheet`, `NASA POWER`) are served.
5. **Production ML Forecasting Boundary:** Legacy runtime `/predict` remains explicitly labeled `synthetic_baseline` (`MODEL_PREDICTION`, `is_synthetic=true`), while experimental Phase 3E real-data forecasting artifacts stay isolated under `backend/experiments/` until authorized.

---

## 7. Authoritative Governance State

- `REAL_MARKET_DATA_ONLY = TRUE`
- `SYNTHETIC_PRICE_GENERATION = PROHIBITED`
- `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`
- `DEPLOYMENT_EXECUTED = FALSE`
- `PUBLIC_RELEASE_EXECUTED = FALSE`
