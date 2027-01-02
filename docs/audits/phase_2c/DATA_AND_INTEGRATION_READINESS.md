# AgroPulse-AI — Data, Model, AI & Security Readiness Audit

**Inspection Basis:** Direct read-only queries against `backend/data/agropulse_market.db` (`?mode=ro`), `backend/models/*.joblib`, `backend/services/*.py`, and `deploy/production.backend.env.template`.

---

## 1. Verified Database Inventory (`agropulse_market.db`)

SQLite currently has **`30` tables** operating in **`journal_mode = delete`** (must migrate to **`WAL`** before multi-worker or higher-concurrency production):

| Domain | Table(s) | Exact Row Count Verified | Coverage & Known Limitations |
| :--- | :--- | :---: | :--- |
| **Indian Mandi Spot & History** | `market_observations` | **`12,427`** | Verified official AGMARKNET (`2024-06-06` to `2026-12-18`, `418` distinct arrival dates, `20` states, `73` commodities). Unit: `INR/quintal` (`₹/qtl`). Arrival tonnage is unavailable in `data.gov.in` payload. `quarantined_records`: `110`; `rejected_records`: `88`; `ingestion_runs`: `48`. |
| **Statistical Forecast Eligible Subset** | `market_observations` (verified market+crop+variety+grade linked) | **`3,120`** across **`153` series** | `h=1`: **`12`** `FORECAST_AVAILABLE`, `3` `GAP_EXCLUSION`, `138` `INSUFFICIENT_DATA` (`<50` obs).<br>`h=3`: **`12`** `FORECAST_AVAILABLE`, `3` `GAP_EXCLUSION`, `138` `INSUFFICIENT_DATA`.<br>`h=7`: **`11`** `FORECAST_AVAILABLE`, `3` `GAP_EXCLUSION`, `1` `INSUFFICIENT_VALIDATION_EVIDENCE`, `138` `INSUFFICIENT_DATA`. |
| **External Market Benchmarks** | `international_commodity_benchmarks` | **`5,105`** | **EC Agri-Food Cereal:** `2,269` rows (`2026-01-05` to `2026-11-30`, `EUR/tonne`, marketing stages preserved).<br>**World Bank Pink Sheet:** `2,836` rows (`2020-01-01` to `2026-11-01`, `USD/mt` & `USD/kg` kept separate). Never merged with Indian INR spot quotes. `external_rejected_records`: `76`; `source_watermarks`: `13`. |
| **Weather & Agroclimatology** | `weather_daily_observations` | **`10,285`** | **NASA POWER gridded satellite (`0.5°×0.625°`)** covering **`7` distinct market anchors** (`2025-11-01` to `2026-12-15`; `is_direct_station_measurement = false`). Live 7-day forecasts come separately from Open-Meteo (`10m` `TTLCache`). |
| **Global Geography & Admin Hierarchy** | `world_countries`, `country_coverage_stages`, `admin_areas`, `boundary_geometries`, `electoral_constituencies` | `252` countries<br>`243,716` admin units<br>`5,714` geometries<br>`4,659` electoral | Stage breakdown: **`234` `GEOMETRY_VALIDATED`**, **`6` `SPATIALLY_LINKED`** (`IN`, `US`, `BR`, `FR`, `KE`, `AU`), **`12` `REGISTRY_ONLY`**. Electoral constituencies (`543` Parl + `4,116` Asm) strictly separated from admin aggregation. |
| **Markets & Crop Catalog** | `agricultural_markets`, `crop_registry_catalog`, `crop_discovery_queue` | `2,361` markets<br>`198` crops<br>`72` queued | **Only `133 / 2,361` markets have verified `lat/lng` coordinates** (`2,228` lack coordinates and MUST remain unpinned). `unmapped_markets`: `2,272`. |
| **Blocked / Unimplemented Feeds** | FAOSTAT, Kisan Suvidha directories, e-NAM transactions | **`0` rows** | `FAOSTAT` blocked cleanly pending written FAO clearance + Flag `X` third-party rights audit. Rural directories (`dealers`, `labs`, `warehouses`, `vet`, `IPM`) not yet licensed/ingested. |

---

## 2. ML & Statistical Model Artifacts Verification (`backend/models/`)

Inspected directly via read-only `joblib.load()` and SHA-256 verification:

| File | Size (Bytes) | SHA-256 (16-char) | Live Verified Metadata | Audit Finding / Required UI Reconciliation |
| :--- | :---: | :--- | :--- | :--- |
| `crop_price_v2.joblib` | `1,905,665` | `29799bd0ae5b9cec` | Used by legacy `/predict` (`ml_service.py`) | Synthetic-format RandomForest (`rainfall, temperature, demand, region_id`); **NOT trained on live AGMARKNET mandi history**. |
| `scaler_v2.joblib` | `967` | `e99a64f9e1b9e633` | Companion `StandardScaler` | Matched to `crop_price_v2.joblib`. |
| `metadata_v2.joblib` | `168` | `42760668e5e35055` | `version="2.1.0"`, `R2=0.8753`, `MAE=202.48`, `RMSE=254.04`, `samples=160`, `training_source="uploaded_csv"`, `last_updated="2026-12-24T21:06:51.976789"` | **Discrepancy Caught:** Step 12 Figma mockups cited `v2.0.0` (`R² = 0.9582`), while live local disk artifacts are `v2.1.0` (`R² = 0.8753`). Implementation MUST read `/model-info` live rather than hardcoding `v2.0.0`. |

---

## 3. AI Provider Operations & Security Audit

### A. AI Integration Audit (`groq_service.py` & `gemini_service.py`)
- **Verified Model Chains in Code:**
  - `groq_service.py`: `DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")`; `FALLBACK_GROQ_MODELS = ["qwen/qwen3.8-27b", "allam-2-7b", "openai/gpt-oss-120b"]`; request timeout `4.5s`, `max_retries=0`, bounded SQLite price grounding (`?mode=ro`).
  - `gemini_service.py`: `DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")`; `FALLBACK_GEMINI_MODELS = ["gemini-flash-latest", "gemma-4-31b-it"]`; reusable lifecycle `httpx.AsyncClient` (`M6.1`), request timeout `4.5s`, HTTP 401/403 permanent disablement, HTTP 429 `60s` cooldown.
  - **Rule-Based Fallback:** Deterministic `_local_chat_reply` / `_local_agronomic_synthesis` fires reliably within `main.py` `/chat` (`11.0s` budget) and `/advice` (`6.0s` budget), returning explicit `provider` & `fallback_used`.
  - **Figma Discrepancy:** Step 12 Figma showed `openai/gpt-oss-120b` + `gemini-3.8-flash` directly; implementation must expose the actual live env-configured model IDs via a safe non-secret summary endpoint (`never exposing API keys`).

### B. Security, Rate Limiting & Production Prerequisites (`rate_limiter.py` & `main.py`)
- **Implemented Today (`M6.3`):**
  - Sliding-window limiter active on `POST /chat` (`10/min`), `POST /predict` (`30/min`), `GET /advice` (`10/min`), `POST /upload` (`5/min`).
  - `proxy_headers=False` in `main.py` (`--no-proxy-headers` in systemd template) with validated `TRUSTED_PROXY_CIDRS` parser (wildcard `*` and `/0` rejected).
  - Strict CORS (`ALLOWED_ORIGINS` fail-closed in production) + `hmac.compare_digest` on `ADMIN_API_KEY` guarding `/upload` & `/admin/ingest/*` + 5 MB CSV cap + zero browser admin-key persistence.
- **Unprovisioned / Missing Security Prerequisites:**
  1. **No Multi-User Authentication or RBAC:** All 7 roles share an unauthenticated public client; user accounts, consent logs, and audit logs do not exist.
  2. **Redis Multi-Worker Store Unprovisioned:** `RedisSlidingWindowStore` is coded & tested (`rate_limiter.py`), but production needs live `RATE_LIMIT_BACKEND=redis` + `RATE_LIMIT_REDIS_URL`.
  3. **Public Unthrottled Read Endpoints & Missing Audit Log Persistence:** `GET /external/import-runs` is currently public; no `audit_logs` table records admin decisions (`quarantine`, `upload`, `ingest`).
  4. **Production Ops Prerequisites Still Pending:** `PRAGMA journal_mode=WAL`, HTTPS/TLS termination behind Nginx, persistent POSIX volume `/var/lib/agropulse/`, offsite encrypted backup schedule, APM/alerting, and penetration testing.
