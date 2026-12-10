# AgroPulse-AI — Phase 2C Security Report: Secure ML Retraining Endpoint

**Target Endpoint:** `POST /upload` (`backend/main.py` -> `upload_dataset`)  
**Scope:** Authentication, streaming upload limits, strict CSV/schema/value validation, concurrency locking, atomic model replacement, non-blocking execution, automated backend tests, and frontend compatibility.  
**Constraints Respected:** No database introduced; no secrets exposed; no commits, pushes, or Git history rewrites performed.

---

## 1. Vulnerabilities Identified (Pre-Fix)
1. **Unauthenticated Model Overwrite:** `POST /upload` had no authentication or authorization check, allowing any unauthenticated client to overwrite production ML artifacts (`crop_price_v2.joblib`, `scaler_v2.joblib`, `metadata_v2.joblib`).
2. **Unbounded Memory Read (DoS Vector):** `upload_dataset()` called `await file.read()` with no byte cap, loading arbitrarily large uploads into memory.
3. **Weak CSV & Range Validation:** `train_on_csv()` allowed extreme/non-finite numeric values, constant targets, binary payloads, and >50% malformed rows if at least 20 numeric rows remained.
4. **Concurrency & Partial-Write Corruption Risk:** Simultaneous `/upload` requests lacked locking and wrote directly over `MODEL_PATH`, `SCALER_PATH`, and `METADATA_PATH` sequentially—risking mismatched model/scaler/metadata files or partial writes on failure.
5. **Blocking Async Event Loop:** `upload_dataset` was `async def` yet executed synchronous `pandas.read_csv()` and `RandomForestRegressor.fit()` directly on the asyncio event loop (`n_jobs=-1` also risked worker pool contention across threads on Windows).

---

## 2. Files Changed
- `backend/main.py`:
  - Added `require_admin_api_key` dependency (`X-Admin-API-Key` or `Authorization: Bearer`) using `ADMIN_API_KEY` env var, `hmac.compare_digest`, and fail-closed `503` when `ADMIN_API_KEY` is unset.
  - Added streaming chunked upload reader (`UPLOAD_CHUNK_BYTES = 64 KB`) enforcing `MAX_UPLOAD_BYTES` (default `5 MB`) before reading full payloads, early `Content-Length` rejection, MIME/extension checks, null-byte binary rejection, and `asyncio.to_thread` offloading.
- `backend/services/ml_service.py`:
  - Added `_train_lock` (`threading.Lock`) and `_state_lock` (`threading.RLock`).
  - Added `_validate_and_prepare_dataframe()` enforcing UTF-8 parsing, row limits (`20..100,000`), required columns, `>50%` valid-row ratio, finiteness, agronomic feature bounds, and target variance (`>= 2` distinct prices).
  - Updated `_fit_and_persist()` to perform sanity prediction and serialize to temporary sibling files before atomically promoting via `os.replace()` under `_state_lock`, preserving prior models on any error. Changed `n_jobs=-1` to `n_jobs=1` for thread-safe deterministic execution.
- `backend/.env.example`:
  - Documented `ADMIN_API_KEY` and `MAX_UPLOAD_BYTES` placeholders (plus `GROQ_API_KEY`/`GEMINI_API_KEY` placeholders and non-secret `SECRET_KEY` placeholder).
- `frontend/src/api/service.ts` & `frontend/src/components/DataUpload.tsx`:
  - Updated `uploadDataset(file, adminApiKey?)` to send `X-Admin-API-Key` when provided and added a password input in `DataUpload.tsx`.
- `backend/tests/__init__.py` & `backend/tests/test_upload_security.py`:
  - Added 10 isolated `unittest` integration/security tests covering auth, validation, streaming limits, rollback on failure, and concurrent requests.

---

## 3. Security Measures Implemented
- **Fail-Closed Admin Authentication (`require_admin_api_key`):**
  - Reads `ADMIN_API_KEY` dynamically from environment; returns `503` if unconfigured (never defaults to open access or hardcoded keys).
  - Returns `401` if credentials are missing and `403` on mismatch using constant-time `hmac.compare_digest()`.
  - Runs as a FastAPI route dependency before endpoint execution begins.
- **Streaming Size & Content Enforcement:**
  - Checks `Content-Length` up front and reads in `64 KB` chunks, aborting immediately with `413` if `total_bytes > MAX_UPLOAD_BYTES`.
  - Rejects non-`.csv` filenames (`400`), disallowed `Content-Type` (`400`), empty files (`400`), and binary `\x00` payloads (`422`), cleaning up temporary files in `finally`.
- **Atomic Model Promotion & Concurrency Safety:**
  - Serializes training via `_train_lock` and reads/swaps via `_state_lock`.
  - Writes to `.tmp.<uuid>` sibling files and atomically swaps with `os.replace()`; failed validation or training leaves existing `.joblib` files and in-memory state untouched.
- **Non-Blocking Execution:**
  - Offloads CPU-bound `crop_model.train_on_csv` via `await asyncio.to_thread(...)`.

---

## 4. Tests Executed & Exact Results
- **Backend Security & Retraining Suite:**
  - Command: `.\venv\Scripts\python.exe -m unittest discover -s tests -v` (in `c:\AgroPulseAI\AgroPulse-AI\backend`, using isolated temporary model directories so production `backend/models/*` remained untouched).
  - Result: **`Ran 10 tests in 5.080s` — `OK` (10 passed, 0 failed):**
    1. `test_upload_fails_closed_when_admin_key_not_configured` (`503`)
    2. `test_upload_requires_auth_header` (`401`)
    3. `test_upload_rejects_invalid_admin_key` (`403`)
    4. `test_upload_accepts_bearer_auth_and_retrains` (`200`, `2.0.0 -> 2.1.0`, `/predict` uses `2.1.0`)
    5. `test_rejects_non_csv_extension_and_content_type` (`400`)
    6. `test_rejects_empty_and_binary_csv` (`400`, `422`)
    7. `test_rejects_missing_columns_insufficient_rows_and_out_of_range` (`422`, preserves `2.0.0`)
    8. `test_rejects_oversized_upload_streaming` (`413`, preserves `2.0.0`)
    9. `test_failed_training_preserves_existing_model` (`422`, artifact bytes & version `2.0.0` preserved)
    10. `test_concurrent_retraining_is_serialized_without_corruption` (3 concurrent `httpx.AsyncClient` uploads -> `[200, 200, 200]`, serialized versions `2.1.0`, `2.2.0`, `2.3.0`)
  - Production model verified intact afterwards (`version: 2.0.0`, `R2: 0.9582`, `samples: 1200`).
- **Frontend Production Build:**
  - Command: `npm run build` (in `c:\AgroPulseAI\AgroPulse-AI\frontend`, executed after `service.ts` and `DataUpload.tsx` edits).
  - Result: **Passed (`exit 0`, built in `20.41s`)**.

---

## 5. Git History Protection Status
- **Existing API Keys:** Previously exposed Groq and Gemini API keys in `backend/.env` were rotated by the user prior to Phase 2B/2C, and old keys must remain revoked at provider dashboards. No key values were exposed in code, tests, logs, or reports.
- **Git History Preservation:** No history-rewriting tools (`git filter-repo`, BFG, rebase, amend, or force-push) were run.
- **Pending Separate Task:** Old versions of `backend/.env` from earlier commits (`fe67881`, `b4e7ba0`, `8173fa0`, before removal in `2d9a401`) still exist in Git repository history; scrubbing historical blobs remains a separate pending task outside Phase 2C.

---

## 6. Remaining Risks & Recommended Next Steps
1. **Configure `ADMIN_API_KEY` Locally When Using Data Lab:** Because `/upload` now fails closed (`503`) when `ADMIN_API_KEY` is absent, set a strong `ADMIN_API_KEY` in local `backend/.env` before retraining via the UI.
2. **FastAPI Multipart Parsing Buffer Note:** FastAPI's `UploadFile` (`SpooledTemporaryFile`) still parses the multipart stream into a spooled temp file on disk before endpoint chunk reading if `Content-Length` is omitted (`chunked` transfer encoding); adding reverse-proxy body-size limits (e.g., Nginx `client_max_body_size 5m`) provides defense-in-depth at the network edge.
3. **Single-Process Lock Scope:** `_train_lock` protects a single Uvicorn worker process; multi-worker deployments (`--workers > 1`) would require a distributed lock or external worker queue + shared artifact storage.
4. **Rate Limiting & CORS Hardening:** Add rate limiting on `/upload`, `/chat`, and `/advice`, and restrict `CORSMiddleware` `allow_origins` via environment settings in the next hardening phase.
5. **Crop-Aware ML Pipeline:** Address the `CROP_BENCHMARKS_INR` post-scaling architecture noted in `PHASE_1_AUDIT.md` so custom CSV retraining reflects true crop-level pricing without linear scaling distortion.

