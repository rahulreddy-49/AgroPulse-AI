# AgroPulse-AI — Phase 2 P4.1 Workstream 1 Report

**Module / Workstream:** Phase 2 P4.1 — `Data Lab & Admin` — **Workstream 1 (`Backend Governance, Security Hardening & Telemetry Contracts`)**  
**Starting Baseline Commit (`HEAD == origin/main`):** `7e01f8b5c1d5e3d361ee191b86b0a7e6a6b596b1`  
**Status:** **Workstream 1 Complete (Workstreams 2–4 / `/admin` Frontend Strictly Gated; Figma Page 11 Unchanged)**  

---

## 1. Security Defects Addressed (`S1–S4`, `1F`)

- **S1 — Audit Logging on Privileged Uploads & `data.gov.in` Ingest (`backend/main.py`):**
  - Updated `require_admin_api_key(request)` to return the resolved actor dictionary (`api_key_admin` or authenticated `PLATFORM_ADMIN` user) without changing `401`/`403`/`503` pre-auth denial semantics.
  - Added single-event structured audit logging via `_safe_record_admin_audit(...)` for:
    - `POST /upload` (`ADMIN_ML_UPLOAD`: `SUCCESS` on retrain; `FAILED` on authenticated size/format/hash-mismatch/schema/training failures; never records secrets, Bearer tokens, API keys, raw CSV rows, or turns a failed HTTP error into success if audit logging raises).
    - `POST /upload/preview` (`ADMIN_ML_UPLOAD_PREVIEW`: `SUCCESS` and `FAILED` outcomes).
    - `POST /admin/ingest/data-gov` (`ADMIN_DATA_GOV_INGEST`) and `POST /admin/ingest/data-gov/historical` (`ADMIN_DATA_GOV_HISTORICAL_INGEST`): logs bounded filter/count metadata (`ingest_status`, `fetched`, `accepted`, `inserted`, `rejected`, `quarantined`) for both `SUCCESS` and `FAILED` outcomes without logging `DATA_GOV_API_KEY` or raw records.
  - Preserved `audit_logs` HTTP verb immutability (`405`) and invalid-key `PERMISSION_DENIED` logging.
- **S2 — Consistent Origin & CSRF Policy Across Admin Mutations (`backend/main.py`):**
  - Hardened `_validate_cookie_request_origin(request)` so `X-Forwarded-Proto` is honored only when the direct client peer IP belongs to configured `trusted_proxy_networks` (never trusting `X-Forwarded-Host` or arbitrary forwarded headers).
  - Applied `verify_admin_mutation_origin` (`_validate_admin_mutation_csrf_and_origin`) uniformly across: `POST/PATCH /admin/users*`, `POST /upload`, `POST /upload/preview`, `POST /admin/ingest/data-gov*`, `POST /geo/enrichment/{dry-run,dry-run-csv}`, `POST /geo/enrichment/batches/{id}/{approve,rollback}`, `POST /geo/acquisition/pilot-run`, and `POST /geo/reconciliation/review-queue/{id}/{assign,resolve,rollback}`.
  - Authentication-mode rules enforced cleanly:
    - Explicit non-cookie clients (`Authorization: Bearer` or `X-Admin-API-Key`) without `Origin`/`Referer` and without cookies succeed cleanly.
    - Whenever `Origin` or `Referer` is present (even alongside Bearer or API keys), untrusted origins, `"null"`, `"*"`, and untrusted referers fail with `HTTP 403`.
    - Cookie-carrying requests lacking explicit `Bearer`/`X-Admin-API-Key` must satisfy Origin + double-submit `X-CSRF-Token` (`403` otherwise) and still fail `401` on admin auth because admin endpoints never authenticate via cookies alone.
- **S3 — Bounded Streaming CSV Protection on `POST /geo/enrichment/dry-run-csv` (`backend/main.py`, `backend/services/geospatial_intel_service.py`):**
  - Replaced unbounded `await file.read()` with shared streaming `_read_bounded_csv_bytes(...)` (`UPLOAD_CHUNK_BYTES = 64 KB`), enforcing the preserved `MAX_CSV_BYTES = 2 MiB` limit BEFORE full allocation/parsing (`HTTP 413`), validating `.csv` extension and `ALLOWED_CSV_CONTENT_TYPES` (`HTTP 400`), rejecting `\x00` null bytes (`HTTP 422`), and enforcing `market_id` or `market_name` header presence in `parse_csv_enrichment_rows(...)`.
- **S4 — Admin Rate Limiting (`backend/services/rate_limiter.py`, `backend/main.py`):**
  - Added configurable sliding-window policies `admin_mutation` (`30/min` default, `RATE_LIMIT_ADMIN_MUTATION_PER_MINUTE`) and `admin_read` (`120/min` default, `RATE_LIMIT_ADMIN_READ_PER_MINUTE`) reusing `RateLimiter` (`429` + `RateLimit-*` + `Retry-After` headers).
  - Kept `GET /admin/metrics` exempt from `rate_limit_admin_read` so diagnostic metrics remain inspectable when an external Redis store is degraded (`test_p12`), and preserved `upload` (`5/min`). Rate limiting remains documented honestly as **process-local** locally until Redis is provisioned (`P5.1`).

---

## 2. Workstream 1E & 1F — New Governance Read APIs & Non-Mutating CSV Preview

Implemented cleanly in `backend/services/admin_governance_service.py` and wired in `backend/main.py`:

| Method & Endpoint | Permission Dependency | Key Contract & Boundaries |
| :--- | :--- | :--- |
| `GET /admin/governance/overview` | `ADMIN_SECURITY_MANAGE` (`allow_admin_api_key=True`, `admin_read` limit) | Aggregated user counts by role/status, audit counts (`total`, `denied`, `failed`), `?mode=ro` market coverage summary, P1.9 backlog & enrichment batch counts, `/model-info` snapshot, statistical `153`-series summary, and safe operational readiness. |
| `GET /admin/config/operational` | `ADMIN_SECURITY_MANAGE` (`allow_admin_api_key=True`, `admin_read` limit) | `CONFIGURED` / `NOT_CONFIGURED` / `UNAVAILABLE` indicators for admin key, JWT signing key, `DATA_GOV_API_KEY`, Groq/Gemini configured model IDs & `quota_telemetry: "UNAVAILABLE"`, `background_scheduler: "NOT_CONFIGURED"`, `smtp_password_reset: "NOT_CONFIGURED"`, `faostat: "UNAVAILABLE"`. Zero secrets returned. |
| `GET /admin/data-dictionary` | `ADMIN_INGEST_SOURCE` (`allow_admin_api_key=True`, `admin_read` limit) | Documented schemas & units across AGMARKNET (`INR/quintal`), EC (`EUR/tonne`), World Bank (`USD/mt`, `USD/kg`), NASA POWER (`°C`, `mm/day`, `%`, `m/s`, `index (0-1)`), Open-Meteo (`km/h` vs NASA `m/s`), and CSV retraining inputs, with `direct_cross_unit_comparison_allowed: false` & `conversion_required: true`. |
| `GET /admin/quality/market-records` | `ADMIN_INGEST_SOURCE` (`allow_admin_api_key=True`, `admin_read` limit) | Read-only (`?mode=ro`, `PRAGMA query_only = ON`) paginated (`limit 1..100`) access to `quarantined_records` / `rejected_records` with `reason_summary`, explicit `read_only: true`, `auto_repair_enabled: false`, and no raw payload blobs. |
| `POST /upload/preview` | `verify_admin_mutation_origin` + `require_admin_api_key` + `rate_limit_upload` | Uses `_read_bounded_csv_bytes` + `crop_model._validate_and_prepare_dataframe` to return `valid`, `sha256`, `total_valid_rows`, `<= 5` sample rows, `value_ranges`, `training_executed: false`, `artifacts_modified: false`. `POST /upload` now also supports optional `expected_csv_sha256` (`HTTP 409` mismatch protection) while preserving existing callers. |

---

## 3. Files Created & Modified (Workstream 1 Only)

1. `backend/services/admin_governance_service.py` (new read-only governance, dictionary & non-mutating CSV preview module)
2. `backend/services/rate_limiter.py` (added `admin_mutation` and `admin_read` policies)
3. `backend/services/geospatial_intel_service.py` (CSV header requirement check for `market_id` / `market_name`)
4. `backend/main.py` (audit events, origin/CSRF policy, bounded CSV streaming helper, admin rate limits, Workstream 1E & 1F routes)
5. `backend/tests/test_p41_admin_governance.py` (new focused P4.1 governance & security test suite)
6. `docs/PHASE_2_P4_1_WORKSTREAM_1_REPORT.md` (this report)

*(Zero `/admin` frontend files edited; zero Phase 2C `docs/audits/phase_2c/` files edited or committed.)*

---

## 4. Verification Results & Protected Integrity

- **Focused P4.1 Suite (`python -m unittest tests/test_p41_admin_governance.py -v`):** **`6 / 6` passed** (`33.929s`, `0` failed, `0` skipped — tested against isolated temp `AppDatabase` and isolated temp `CropPriceModel`).
- **Complete Backend Regression Suite (`python -m unittest discover -s tests -p "test_*.py"`):** **`207 / 207` passed** (`391.713s`, `0` failed, `0` skipped).
- **Hygiene (`git diff --check`):** Passed cleanly (`0` errors).
- **Protected Assets (`6 / 6` SHA-256 Unchanged):**
  - `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
  - `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
  - `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
  - `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`

---

## 5. Remaining Limitations & Gated Next Scope

- Rate limiting (`InMemorySlidingWindowStore`) and HTTP metrics (`RuntimeMetricsRegistry`) remain **process-local**; multi-worker enforcement requires Redis (`P5.1`).
- Automated `.joblib` version history / rollback, `/admin` UI tabs (`Users`, `Audit Logs`, `Sources`, `Data Quality`, `Operational Metrics`), and legacy `Dashboard.tsx?tab=upload` cleanup remain gated for **Workstreams 2–4**.
- Pre-authentication denials without an identified actor (`HTTP 401` / `503`) do not create actor audit records; invalid API keys and unauthorized roles (`HTTP 403`) record `PERMISSION_DENIED`.
