# AgroPulse-AI — Phase 2C.1 Final Security Corrections Report

**Scope:** Final security and transparency corrections following `PHASE_2C_SECURITY_REPORT.md` and `PHASE_2C_FINAL_VERIFICATION.md`: ephemeral React `adminKey` handling, strict environment-driven CORS, synthetic vs. uploaded CSV model transparency, administrator-only Data Lab labeling, and automated verification.  
**Constraints Respected:** Existing model artifacts (`backend/models/*`) preserved intact; no fake real-world datasets generated; no JWT/login system added; no secrets printed; no Git commits, pushes, or history rewrites executed.

---

## 1. Files Changed

### Backend
- `backend/main.py`:
  - Removed wildcard `allow_origins=["*"]` and `allow_credentials=True`.
  - Added `create_app()` factory and `get_allowed_origins()` parsing `ALLOWED_ORIGINS` (JSON array or comma-separated) against `ENV`:
    - Development (`ENV` unset or `development`): defaults to `["http://localhost:5173", "http://127.0.0.1:5173"]`.
    - Production (`ENV=production` / `prod`): **fails closed (`[]`)** if `ALLOWED_ORIGINS` is missing, empty, or contains only `"*"`.
    - Strips any `"*"` wildcard entry explicitly with a warning.
  - Restricted `allow_methods` to `["GET", "POST", "OPTIONS"]`, `allow_headers` to `["Content-Type", "Authorization", "X-Admin-API-Key"]`, and set `allow_credentials=False`.
  - Exposed `training_source` and `is_synthetic` through `/`, `/health`, `/model-info`, `/predict`, and `/upload`.
- `backend/services/ml_service.py`:
  - Added `TRAINING_SOURCE_SYNTHETIC = "synthetic_baseline"` and `TRAINING_SOURCE_UPLOADED = "uploaded_csv"`.
  - Recorded `training_source` in `metadata_v2.joblib` during `train_initial_model()` (`synthetic_baseline`) and `train_on_csv()` (`uploaded_csv`).
  - Updated `load_all()` to preserve existing pre-2C.1 `.joblib` artifacts on disk while inferring `training_source` safely (`synthetic_baseline` for `v2.0.0`, `uploaded_csv` otherwise).
  - Updated `predict()` wording to describe `confidence_score` as RandomForest tree agreement (not calibrated probability) and include `training_source` + `is_synthetic`.
- `backend/schemas/prediction.py`:
  - Added backward-compatible fields with defaults to `PredictionOutput`, `UploadResponse`, and `ModelInfoResponse` (`training_source`, `is_synthetic`).
- `backend/.env.example`:
  - Documented `ENV`, `ALLOWED_ORIGINS` (explicit dev Vite defaults + commented production example), `ADMIN_API_KEY`, and `MAX_UPLOAD_BYTES`.
- `backend/tests/test_cors_and_metadata.py`:
  - Added 6 tests covering dev/prod CORS rules, wildcard rejection, `synthetic_baseline` initial metadata, `uploaded_csv` retraining metadata, persistence across disk reload, and legacy metadata compatibility.

### Frontend
- `frontend/src/components/DataUpload.tsx`:
  - Cleared `adminKey` in `finally` inside `handleUpload()` (after both success and error).
  - Cleared `adminKey` in `resetState()` and `selectFile()` when switching states or files; added `autoComplete="off"`.
  - Added prominent **Administrator Only • Protected Endpoint** badge and temporary shared-key security notice; confirmed zero `localStorage`, `sessionStorage`, or cookie persistence.
- `frontend/src/pages/Dashboard.tsx`:
  - Updated `modelHealth` state to consume `training_source` and `is_synthetic` from `GET /model-info`.
  - Labeled the overview metric card **`Synthetic Baseline Fit (v2.0.0)`** with badge `Synthetic Baseline (Not Live Accuracy)` when `isSynthetic` is true (or `CSV Holdout Fit` + `Uploaded CSV Dataset` after custom CSV upload), removing misleading real-world accuracy framing.
- `frontend/src/components/PredictionCard.tsx`:
  - Added `Synthetic Baseline` / `Uploaded CSV Model` badges, replaced `"Model Confidence"` with **`RF Tree Agreement`** (`Tree consistency score (not calibrated probability)`), and replaced `"95% Confidence Band"` with **`Estimator Tree Spread`**.
- `frontend/src/services/demoService.ts`:
  - Added `training_source: 'synthetic_baseline'` and `is_synthetic: true` to `getDemoPrediction()`.
- `frontend/tests/dataUploadSecurity.test.mjs`:
  - Added 3 Node tests verifying `adminKey` clearing on upload success, upload failure, and `resetState()`, plus static assertions prohibiting browser storage usage.

---

## 2. Tests Executed & Exact Results

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Backend Security, CORS & Metadata Suite** | `.\venv\Scripts\python.exe -m unittest discover -s tests -v` (in `backend/`) | **Passed — `Ran 16 tests in 14.335s`, `OK`** (`10` upload security tests + `6` CORS/metadata persistence tests) |
| **Frontend `DataUpload` Key-Clearing Tests** | `node --test tests/dataUploadSecurity.test.mjs` (in `frontend/`) | **Passed — `3 passed, 0 failed`** (`291.256ms`) |
| **Frontend Production Build** | `npm run build` (in `frontend/`) | **Passed — `exit 0` (`15.43s`)** |
| **Production Model Artifact Check** | `joblib.load('models/metadata_v2.joblib')` | **Intact — `version: 2.0.0`, `R2: 0.9582`, `samples: 1200`** |

---

## 3. Remaining Risks
1. **Temporary Shared `ADMIN_API_KEY` Architecture:** Although `adminKey` is now cleared from React state immediately on every attempt/reset and never stored in browser storage, entering a shared static admin key in a browser SPA remains a temporary mechanism vulnerable to XSS or local browser extensions during the brief submission window; Phase 3+ should replace it with short-lived per-user JWT/session RBAC.
2. **Synthetic Baseline & Post-Scaling Accuracy:** `v2.0.0` remains trained on synthetic baseline data (`1,200` generated rows) plus `CROP_BENCHMARKS_INR` post-scaling until replaced with verified historical mandi datasets (and remember custom CSVs trained for a single crop should avoid post-scaling distortion in a future ML upgrade).
3. **Edge Size Limits & Rate Limiting:** Reverse-proxy `client_max_body_size` and rate limiting on `/upload`, `/chat`, and `/advice` are still recommended for multi-tenant production exposure.
4. **Git History Cleanup Pending:** Old pre-rotation `backend/.env` blobs remain in Git commits prior to `2d9a401` (deferred outside Phase 2C/2C.1).

---

## 4. Deployment Configuration Requirements
Before deploying backend + frontend to production, configure the following environment variables in your hosting provider's secrets/settings (never commit `.env` files):

- **`ENV=production`** — Activates fail-closed CORS behavior (prevents fallback to localhost defaults).
- **`ALLOWED_ORIGINS=["https://your-frontend-domain.com"]`** — Required in production; missing/empty/`["*"]` blocks all cross-origin browser requests.
- **`ADMIN_API_KEY=<strong-random-secret>`** — Required to enable `POST /upload`; when omitted, `/upload` fails closed with HTTP `503`.
- **`MAX_UPLOAD_BYTES=5242880`** — Optional override (defaults to `5 MB`).
- **`GROQ_API_KEY` & `GEMINI_API_KEY`** — Required for live LLM advisor insights (falls back gracefully to built-in rules if unavailable).
- **Frontend (`VITE_API_URL`)** — Set `VITE_API_URL=https://your-backend-domain.com` at frontend build time.

