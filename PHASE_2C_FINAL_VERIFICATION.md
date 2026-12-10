# AgroPulse-AI — Phase 2C Final Security Verification (Read-Only)

**Scope:** Read-only post-implementation audit of Phase 2C (`POST /upload` authentication, secret isolation, Data Lab frontend state, fail-closed posture, CORS, and ML metric transparency).  
**Constraints Respected:** No existing files, environment configs, Git history, or model artifacts were modified. No secret values were printed or exposed.

---

## 1. Verification Summary Matrix

| # | Check | Result | Finding / Status |
| :--- | :--- | :--- | :--- |
| 1 | `ADMIN_API_KEY` read only by backend from environment | **PASS** | `backend/main.py:52` reads `os.getenv("ADMIN_API_KEY", "").strip()`; frontend never reads it from env. |
| 2 | No `ADMIN_API_KEY` hardcoded or exposed in frontend, Vite env, `dist/`, or Git | **PASS** | No `.env*` in `frontend/`; `dist/` only contains input placeholder text `"Enter server ADMIN_API_KEY..."`; `git ls-files` tracks only `backend/.env.example`. |
| 3 | Security implications of Data Lab UI key entry | **RISK** | Browser SPA entry exposes a long-lived static root secret to XSS, malicious extensions, DevTools inspection, and lack of per-user audit/expiry. |
| 4 | Local `backend/.env` contains `ADMIN_API_KEY`? | **NO (`False`)** | Local `backend/.env` currently defines only `GROQ_API_KEY` and `GEMINI_API_KEY`; `/upload` fails closed (`503`) until configured. |
| 5 | Hosting provider env configuration required in production? | **YES** | `backend/.env` is untracked/ignored by `.gitignore`; production hosts must inject `ADMIN_API_KEY` via provider secrets/env settings. |
| 6 | Frontend sends key only in `X-Admin-API-Key` header | **PASS** | `frontend/src/api/service.ts:68` attaches `X-Admin-API-Key` only; not placed in URL params, `FormData`, storage, or logs. |
| 7 | Admin key cleared from React state after upload or reset? | **FAIL (Risk)** | `DataUpload.tsx` retains `adminKey` in `useState('')` after both `handleUpload()` completion and `resetState()`. |
| 8 | Backend fails closed when `ADMIN_API_KEY` is missing | **PASS** | Read-only `TestClient` verification returned HTTP `503` (`Model retraining is disabled until ADMIN_API_KEY is configured on the server.`). |
| 9 | Remaining CORS security concerns | **RISK** | `backend/main.py:88-96` uses `allow_origins=["*"]` + `allow_credentials=True` + `allow_headers=["*"]` + `allow_methods=["*"]`. |
| 10 | Model metrics clearly distinguished from real-world accuracy? | **FAIL (Risk)** | `Dashboard.tsx:449` (`ML Model R²: 95.8%`) and `PredictionCard.tsx:294` (`Model Confidence`) do not disclose that `v2.0.0` is trained on synthetic data. |

---

## 2. Detailed Verification Findings

### Check 1 & 2: Backend Isolation & Zero Secret Exposure
- **Backend Env Lookup:** Only `backend/main.py:52` reads `os.getenv("ADMIN_API_KEY", "").strip()` inside `require_admin_api_key()`.
- **Frontend & Build Output (`frontend/dist/assets/index-Da8gG-cO.js`):**
  - `frontend/` contains no `.env` / `.env.*` files.
  - Searching `frontend/src/` and `frontend/dist/assets/` for `ADMIN_API_KEY`, `VITE_ADMIN`, and `test-admin-secret-key` confirmed **zero** hardcoded keys (`test-admin-secret-key` in `dist/` = `False`). The only match in `dist/` is the UI placeholder attribute: `placeholder:"Enter server ADMIN_API_KEY..."`.
- **Git-Tracked Files (`git ls-files`):** Only `backend/.env.example` (containing placeholder `ADMIN_API_KEY=change_this_to_a_strong_admin_api_key`) is tracked. The test fixture string `test-admin-secret-key` appears solely in `backend/tests/test_upload_security.py` inside `unittest.mock.patch.dict`.

### Check 3: Security Implications of Collecting `ADMIN_API_KEY` in the Data Lab UI
- **XSS & Dependency Risk:** Any cross-site scripting flaw or compromised npm package in the browser can read React state or intercept `X-Admin-API-Key` during `axios.post`.
- **Browser & Endpoint Exposure:** Browser extensions, DevTools network logs, or physical access to an unlocked browser tab can inspect the entered secret.
- **No Identity or Revocation Granularity:** Sharing one static `ADMIN_API_KEY` across operators provides no per-user attribution, no RBAC, and no automatic session expiry (rotating it invalidates access for everyone simultaneously).

### Check 4 & 5: Local `backend/.env` & Production Hosting Requirements
- **Local `backend/.env`:** Key inspection (names only) showed `['GROQ_API_KEY', 'GEMINI_API_KEY']` (`Has ADMIN_API_KEY: False`). Local `/upload` is therefore disabled (`503`) by design until an `ADMIN_API_KEY` is intentionally added locally.
- **Production Hosting:** Because `.gitignore` excludes `.env` and `backend/.env` is untracked, `ADMIN_API_KEY` **must** be configured separately in your hosting provider's environment variables/secrets manager (Render, Railway, Azure, Docker, etc.); otherwise `/upload` will fail closed with `503`.

### Check 6 & 7: Frontend Transport Header & React State Retention
- **Header Isolation (`PASS`):** `frontend/src/api/service.ts:61-78` sends the trimmed key strictly in `headers['X-Admin-API-Key']`. It is never appended to query strings, serialized into `FormData`, logged, or persisted to `localStorage`/`sessionStorage`.
- **State Retention (`RISK`):** In `frontend/src/components/DataUpload.tsx`:
  - Line 22: `const [adminKey, setAdminKey] = useState('');`
  - Lines 38–52 (`handleUpload`): sets `status` to `'success'` or `'error'` without calling `setAdminKey('')`.
  - Lines 54–59 (`resetState`): clears `file`, `status`, `message`, and `metrics`, but **does not** call `setAdminKey('')`.
  - As a result, the entered admin key persists in React state (and reappears in the input if the user clicks "Upload Another CSV") until page reload or unmount.

### Check 8: Fail-Closed Behavior When `ADMIN_API_KEY` Is Missing
- **Verified (`PASS`):** Running an in-process `TestClient` `POST /upload` with `ADMIN_API_KEY=""` and `X-Admin-API-Key: any` returned:
  - **Status:** `503`
  - **Body:** `{"detail": "Model retraining is disabled until ADMIN_API_KEY is configured on the server."}`
- Execution stopped in `require_admin_api_key` before reading upload contents or invoking `ml_service`.

### Check 9: Remaining CORS Security Concerns (`backend/main.py:88-96`)
- Current middleware configuration:
  - `allow_origins=["*"]`
  - `allow_credentials=True`
  - `allow_methods=["*"]`
  - `allow_headers=["*"]`
- **Risks:**
  1. Any arbitrary third-party origin open in an operator's browser can send cross-origin requests to the backend and read responses (and `allow_headers=["*"]` permits preflighted `X-Admin-API-Key` headers from any origin).
  2. Combining wildcard `allow_origins=["*"]` with `allow_credentials=True` conflicts with the Fetch/CORS specification and causes inconsistent browser behavior when credentials are introduced.

### Check 10: Model Metric Representation vs. Synthetic Training Data
- **Verified (`RISK`):** `backend/services/ml_service.py:82-115` initializes `v2.0.0` using `1,200` synthetically generated formula rows (`R² = 0.9582`, `MAE = 139.3`, `RMSE = 178.67`).
- Neither `metadata_v2.joblib` nor `ModelInfoResponse` includes a `data_source` / `is_synthetic` field.
- `Dashboard.tsx:448-454` displays `ML Model R² (v2.0.0): 95.8%` and `PredictionCard.tsx:293-298` displays `Model Confidence` (derived from RandomForest tree variance + post-scaled by `CROP_BENCHMARKS_INR`) without informing users that the default model reflects synthetic baseline data rather than audited real-world mandi accuracy.

---

## 3. Recommended Corrections (For Next Phase)
1. **Clear `adminKey` in `DataUpload.tsx`:** Call `setAdminKey('')` in `handleUpload()` (inside `finally` or on success) and inside `resetState()` so the key is not retained in React state after submission or reset.
2. **Replace Shared Browser API Key with User Auth (Future Auth Phase):** Move `/upload` UI access behind short-lived JWT/session authentication with RBAC, reserving static `ADMIN_API_KEY` for backend CLI/automation only.
3. **Restrict CORS Configuration:** Load `ALLOWED_ORIGINS` from environment variables via `pydantic-settings` (defaulting to explicit dev origin `http://localhost:5173`), set `allow_credentials=False` unless explicit cookie origins are configured, and whitelist only required methods/headers.
4. **Label Synthetic vs. Real Model Metrics Explicitly:** Add `training_source` (`"synthetic_baseline"` vs. `"uploaded_csv"`) to `metadata_v2.joblib` and `ModelInfoResponse`, and display a clear `"Synthetic Baseline"` badge next to `R²` and confidence readouts in `Dashboard.tsx` and `PredictionCard.tsx` until trained on verified historical mandi datasets.
5. **Add Edge Body-Size Limits & Rate Limiting:** Enforce reverse-proxy `client_max_body_size` (for chunked uploads before `UploadFile` buffering) and rate-limit `/upload`, `/chat`, and `/advice`.

