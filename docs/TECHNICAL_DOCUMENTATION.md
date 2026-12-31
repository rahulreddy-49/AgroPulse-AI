# AgroPulse-AI — Consolidated Technical Documentation

**Architecture Revision Commit Baseline:** `d382a378dc37edee502ff69209b6b1ad01c4f537`

---

## 1. System & Codebase Architecture

### 1.1 Frontend Architecture (`frontend/`)
- **Entry & Routing (`src/App.tsx`):** `BrowserRouter` routes `/` (`LandingPage` eager load), `/dashboard` (`Dashboard` lazy load), `/explorer` (`GlobalExplorerPage` lazy load), and `/forecasts` (`StatisticalForecastPage` lazy load) wrapped in `<Suspense>`.
- **Bundle Splitting (`frontend/vite.config.ts`):** `manualChunks` cleanly separates `vendor-react`, `vendor-charts` (`recharts`/`d3-*`), `vendor-maps` (`leaflet*`), `vendor-motion` (`framer-motion`), and `vendor-ui` (`lucide-react`/`@headlessui`), yielding a `9.75 kB` (`3.69 kB` gzip) entry chunk and `390.96 kB` (`113.71 kB` gzip) max chunk with zero `>500 kB` warnings.
- **API & Provenance Layer:** `src/utils/apiConfig.ts` enforces fail-closed `VITE_API_URL` validation in Vite production builds (blocking empty, loopback, or credentialed URLs and redacting secrets); `src/utils/provenance.ts` maps backend provenance fields to UI badges without defaulting unknown payloads to real market labels; `src/api/statisticalForecastService.ts` implements `AbortSignal` cancellation, page deduplication, and `has_more` history completeness checks (`<=50` pages / `10,000` observations guard).

### 1.2 Backend Architecture (`backend/`)
- **Entrypoint (`backend/main.py`):** `create_app()` mounts `CORSMiddleware` (explicit `ALLOWED_ORIGINS` without `*`), `ai_router` (`/api/ai`), process timing header (`X-Process-Time`), and `lifespan()` enforcing `configure_logging()`, `validate_production_config(strict=is_strict_env())` (for `ENV=production|prod|staging`), and `crop_model.load_all()`.
- **API Surface Groups (`40+` endpoints):**
  - Health & Readiness: `/health`, `/health/ready`
  - Forecasting & Provenance: `/forecast/statistical/coverage`, `/forecast/statistical/series`, `/forecast/statistical/{market_id}/{crop_id}`, `/model-info`, `/predict`, `/upload`, `/sample-csv`
  - Market & Registry: `/market/observations`, `/market/coverage`, `/market/universal-coverage`, `/registry/summary`, `/crops/registry`, `/crops/discovery`, `/market-price`, `/market-data`
  - Geography: `/geo/countries`, `/geo/hierarchy`, `/geo/administrative-units`, `/geo/boundaries`, `/geo/admin-levels`, `/geo/area-relationships`, `/geo/coverage-stages`, `/geo/spatial-links`, `/geo/coverage`, `/geo/electoral`, `/geo/markets`
  - External Benchmarks & Climate: `/external/sources/status`, `/external/benchmarks`, `/external/weather/daily`, `/external/import-runs`, `/weather`, `/advice`, `/chat`

---

## 2. SQLite Schema & Data Model (`backend/data/agropulse_market.db`)

SQLite (`174,952,448` bytes / `166.85 MiB`, `30` tables, `PRAGMA foreign_keys = ON`):
- **Core AGMARKNET & Ingestion Tracking (`MarketRepository`):**
  - `market_observations` (`12,427` rows; indexed by `idx_obs_crop_date`, `idx_obs_geo_crop_date`, `idx_obs_market_id_crop`, `idx_obs_arrival_date`), `quarantined_records` (`110`), `rejected_records` (`88`), `unmapped_markets` (`2,272`), `ingestion_runs` (`48`), `collection_partitions` (`262`).
- **Crop & Geography Registries (`CropRegistry`, `MandiRegistry`, `GeoAndCropStore`, `GlobalGeographyRegistry`):**
  - `crop_registry_catalog` (`198` crops across `12` categories), `crop_discovery_queue` (`72`), `world_countries` (`252`), `admin_areas` (`243,716` across `6` countries), `admin_area_relationships` (`62,355`), `admin_level_definitions` (`22`), `boundary_geometries` (`5,714`), `geo_geometries` (`199`), `geo_sources` (`9`), `geo_import_runs` (`13`), `electoral_constituencies` (`4,659`), `agricultural_markets` (`2,361`; `133` coordinate-verified), `spatial_relationships` (`3,027`).
- **Isolated External Data (`ExternalDataRepository`):**
  - `international_commodity_benchmarks` (`5,105`), `weather_daily_observations` (`10,285`), `weather_stations_geo` (`2,361`), `raw_ingestion_payloads` (`54`), `external_rejected_records` (`76`), `source_watermarks` (`13`), `ingestion_partition_outcomes` (`42`).

---

## 3. External Adapters & Ingestion Design

Implemented under `backend/services/external_adapters/`:
- `ec_cereal_adapter.py`: Unauthenticated REST JSON parser (`EU EUR/tonne`), preserving distinct market stages and handling decimal commas.
- `world_bank_pink_sheet_adapter.py`: Parses Pink Sheet series preserving `USD/mt` vs `USD/kg` separation, rejecting non-crop derivatives and skipping blank cells cleanly.
- `nasa_power_adapter.py`: Queries ONLY coordinate-verified markets within bounded `<=31`-day windows (`default=5`, `auto_max=10`, `explicit_max=25`), annotating every row `is_direct_station_measurement = false` (gridded agroclimatology).
- Partitioned `raw_ingestion_payloads` + atomic SQL transaction watermarks ensure failed partitions never advance watermarks prematurely.

---

## 4. Forecasting Engine, Cache & SQLite Concurrency

### 4.1 `StatisticalForecastService` (`backend/services/statistical_forecast_service.py`)
- Purely causal past-only walk-forward selector over `naive_last` and `rolling_mean_3` at horizons `h in {1, 3, 7}`.
- Strict composite identity `(market_id, crop_id, variety, grade)` avoids silent averaging; ambiguous requests raise `ValueError -> HTTP 400`.
- Eligibility requires `>=50` valid rows, max tail gap `<=14` days over trailing window, and `>=20` comparable validation origins. Empirical intervals compute unweighted `p10`/`p90` forecast residuals without clamping negative lower errors.

### 4.2 Bounded Catalog Caching (`TTLCache`)
- `TTLCache(maxsize=128, ttl=60.0)` protected by `threading.RLock` + per-key `_inflight_locks` single-flight coalescing.
- Cache keys include `_get_db_fingerprint()` = `(str(resolved), db.st_mtime_ns, db.st_size, wal.st_mtime_ns, wal.st_size)`. Exceptions bypass cache storage and clean `_inflight_locks`.
- Multi-worker note: caches are strictly process-local; cross-worker updates rely on filesystem `.db`/`.db-wal` stat invalidation bounded worst-case by the `60s` TTL.

### 4.3 SQLite Connection & Lock Safety
- Repository writes use `_write_lock` (`threading.Lock`) + `timeout=15.0` + `PRAGMA busy_timeout = 15000` + `PRAGMA foreign_keys = ON`.
- Forecast reads open `?mode=ro` URI connections with `timeout=15.0`, `PRAGMA busy_timeout = 15000`, and `PRAGMA query_only = ON`.
- Production repo DB remains in `delete` journal mode (`166.85 MiB` protected hash); isolated staging tests verified switching host copies to `WAL` + `synchronous=NORMAL` improves write median latency from `619.85 ms -> 4.06 ms` while preserving concurrent snapshot backups.

---

## 5. Model Artifacts, Config, CI/CD, Backup & Monitoring

- **Legacy ML Model (`ml_service.py`):** Loads immutable `.joblib` v2 artifacts (`crop_price_v2.joblib`, `scaler_v2.joblib`, `metadata_v2.joblib`) from `MODEL_STORAGE_PATH` (default `backend/models/`). Thread-safe `_train_lock` + `_state_lock`.
- **Configuration Validation:** `ENV=staging|production` enforces explicit `ALLOWED_ORIGINS`, `>=16`-char non-placeholder `ADMIN_API_KEY` & `SECRET_KEY`, valid `MARKET_DB_PATH` (or `AGROPULSE_DB_PATH`), disabled `/docs`/`/redoc`/`/openapi.json` (unless `ENABLE_API_DOCS=true`), and `LOG_LEVEL`.
- **CI/CD (`.github/workflows/ci.yml`):** Least-privilege (`contents: read`) `backend-ci` (Python `3.12`, `requirements.txt`, `pip check`, `unittest`, `/health` smoke check) and `frontend-ci` (Node `22`, `npm ci`, `npm audit --audit-level=moderate`, unit tests, `tsc`, non-localhost `vite build` hygiene scan). Note: `requirements-lock.txt` contains Windows `win32_setctime==1.2.0`, so Linux CI installs cross-platform `requirements.txt`.
- **Backup, Recovery & Monitoring (`deploy/`):** Uses online `sqlite3.Connection.backup()` (`flock` mutex, `integrity_check`, `foreign_key_check`, `.gz` + `.sha256` manifest, syslog/alert hook) paired with `/health/ready` (`503` on missing DB) and `healthcheck-agropulse.sh.template` backup-age assertions.
- **Architectural Limitations:** SQLite restricts deployment to single-host persistent local block storage (`--workers 1` recommended for `<=1 GB` RAM); uncached per-series `/forecast` recomputes walk-forward errors on each request (`595 ms` p95 at 10 concurrent WAL clients, `1,860 ms` p95 at 20 clients); `agropulse_market.db` in git workspace must stay untouched unless intentionally migrated on an isolated host.

---

## 6. P0.1 Shared Frontend Foundation (`frontend/src/`)

- **Semantic Design Tokens (`src/styles/tokens.css` imported via `src/index.css`):** Implements `--ap-*` CSS custom properties across `:root` (Light Mode) and `html.dark` (Dark Mode) covering surfaces (`--ap-bg-canvas`, `--ap-bg-surface`, `--ap-bg-subtle`), text (`--ap-text-primary`, `--ap-text-secondary`, `--ap-text-muted`, `--ap-text-inverse`), borders (`--ap-border-subtle`, `--ap-border-strong`), domain accents (`teal`, `orange`, `coral`, `violet`, `gold`, `blue`), status tokens, font stacks (`Plus Jakarta Sans`, `Inter` + Noto Indic fallbacks, `JetBrains Mono`), spacing/radii scales, shadows, `--ap-focus-ring`, breakpoints, and `prefers-reduced-motion` support.
- **Theme Management (`src/context/ThemeContext.tsx` & `index.html`):** Reads `localStorage.getItem('agropulse.theme')` (`'light' | 'dark'`), falls back to OS `prefers-color-scheme` cleanly without forcing `class="dark"` in HTML, and applies `html.dark` synchronously before initial paint to prevent theme flash.
- **Unified Navigation (`src/config/navigation.ts`):** Single centralized array (`AGROPULSE_MODULES`, `12` entries) powering the Desktop sidebar (`248px`), Tablet compact rail (`72px`), Mobile sticky bottom bar (`4` primary tabs + `More` overflow `DetailSheet` covering remaining modules without duplication), and Global Search quick-jump modal inside `src/components/layout/AppShell.tsx`. All mobile interactive controls enforce `>=44px` touch targets and keyboard/Escape accessibility.
- **Core UI Primitives (`src/components/ui/`):** Reusable token-bound `Button`, `IconButton`, `Card`, `Badge`, `DataStateBanner`, `FormField`, `SelectControl`, `LoadingState`, `EmptyState`, `ErrorState`, `ConfirmDialog`, `ResponsiveTable`, and `DetailSheet`.
- **Dynamic Runtime Metadata (`src/api/runtimeMetadata.ts`, `src/hooks/useRuntimeMetadata.ts`, `src/components/layout/RuntimeMetadataBar.tsx`):** Fetches `/health`, `/model-info`, and `/market/coverage` dynamically with `AbortController` + sequence-ID cancellation guards, exposing `loading`, `ready`, `unavailable`, and `error` states explicitly without hardcoding specimen metrics (`v2.0.0`) or exposing secrets.
- **Routing (`src/App.tsx`):** Preserves `/`, `/dashboard` (plus `/workspace` and `?tab=` deep links), `/explorer`, and `/forecasts` (wrapped cleanly inside `AppShell`), adds `/admin` (`DataLabAdminShellPage`), adds explicit planned module routes (`PlannedModulePage`) for `P1–P3` modules, and adds `*` (`NotFoundPage`).
- **Verification Commands:** `cd frontend && node --test tests/*.test.mjs && npx tsc --noEmit && npm run lint && npm run build && npm audit --omit=dev`.

---

## 7. P0.2 Database Reliability, Identity, 7-Role RBAC & Audit Foundation

- **Separated Application Database (`backend/data/agropulse_app.db` via `backend/services/app_db.py`):**
  - Strictly isolated from agricultural observations (`agropulse_market.db`, which preserves its byte-identical repository baseline in `delete` mode while staging/host copies support verified WAL via `enable_wal_mode()` + `sqlite3.Connection.backup()`).
  - Applies `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, `PRAGMA busy_timeout = 15000`, `PRAGMA foreign_keys = ON`, verifying the active journal pragma directly.
  - Managed through versioned idempotent transactions in `schema_migrations` (`001_initial_p02_identity_rbac_audit` with tested forward + `rollback_migration` downgrade paths).
  - **WAL Sidecar & Backup/Recovery Rules:** Never delete `.wal` or `.shm` sidecar files while SQLite connections are active; backups use `backup_sqlite_database()` (`sqlite3.Connection.backup()` + `PRAGMA integrity_check` + `PRAGMA foreign_key_check`), and restoration occurs only offline to a stopped instance.
- **Authentication & Session Security (`backend/services/auth_service.py`):**
  - Passwords hashed with **Argon2id** (`argon2-cffi==25.1.0`, `Type.ID`, `time_cost=3`, `memory_cost=65536` KiB, `parallelism=4`, `hash_len=32`, `salt_len=16`; `>=10` chars + letter + digit). Staging and production fail closed (`RuntimeError` in `ensure_password_hasher_ready()` and `get_production_config_status()`) if `argon2-cffi` is unavailable; legacy `scrypt$` hashes remain verifiable and are atomically rehashed to Argon2id upon successful login (`AUTH_PASSWORD_REHASH`).
  - Short-lived (`15 min`) HS256 JWT access tokens validated on `alg`, `iss`, `aud`, `sub`, `exp`, `nbf`, and live `token_version` + `account_status`; production/staging requires `>=16`-char `SECRET_KEY`.
  - Rotating opaque refresh sessions (`user_sessions`, SHA-256 hashed) delivered via `HttpOnly; SameSite=Lax` cookie (`Secure` in `staging|production`) paired with CSRF header (`X-CSRF-Token`) AND `Origin`/`Referer` validation (`_validate_cookie_request_origin`: rejects `null`, `*`, and untrusted origins with `403`, and fails closed on absent `Origin`/`Referer` in `staging|production`) on both `/auth/refresh` and `/auth/logout`, plus family-level replay revocation.
  - Logout (`revoke_session`), password change (`change_password`), and admin role/status changes increment `users.token_version` and revoke refresh session families so previously issued access JWTs and refresh tokens fail immediately server-side.
  - Password email reset returns explicit `HTTP 501 NOT_CONFIGURED` until an authorized SMTP provider is integrated.
- **Administrator Bootstrap (`backend/cli_bootstrap_admin.py`):** Deliberate one-time CLI reading `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` (no hardcoded passwords or public admin defaults). Enforces a global single-admin bootstrap guard: refuses to overwrite/promote existing accounts and refuses creating additional `PLATFORM_ADMIN` accounts unless `--allow-additional-admin` is explicitly passed on the CLI.
- **7-Role Capability RBAC (`backend/services/rbac.py`):** `FARMER`, `TRADER`, `FPO`, `AGRICULTURAL_BUSINESS`, `RESEARCHER`, `AGRICULTURAL_ADVISOR`, `PLATFORM_ADMIN`. Public registration strictly assigns `FARMER`; admin operations require `Permission.ADMIN_*` via JWT OR compatible `X-Admin-API-Key` (`_verify_admin_api_key_or_raise` records safe `PERMISSION_DENIED` audit events on invalid keys without logging raw key material).
- **Endpoint Classification:**
  - *Public Read/Analysis:* `/`, `/health*`, `/model-info`, `/market/*`, `/forecast/statistical/*`, `/geo/*`, `/crops/*`, `/weather*`, `/external/sources/status`, `/external/benchmarks`, `/external/weather/daily`, `/predict`, `/advice`, `/chat`, `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`.
  - *Authenticated Own-Resource:* `/auth/me`, `/auth/change-password`, `/workspace/preferences`.
  - *Privileged Admin Only (`PLATFORM_ADMIN` or `X-Admin-API-Key`):* `/upload`, `/admin/ingest/*`, `/external/import-runs`, `/admin/users*`, `/admin/audit-logs`, `/admin/db/reliability`.
- **Production Prerequisites Remaining:** Host Redis provisioning (`RATE_LIMIT_BACKEND=redis`), TLS termination, off-host encrypted backups, SMTP setup for password reset, and explicit `SECRET_KEY` secret-store injection.

---

## 8. P1.1 Real Cross-Mandi Market Intelligence

- **Comparison Engine (`backend/services/cross_mandi_service.py` & `backend/schemas/market_comparison.py`):**
  - Reads strictly from SQLite `agropulse_market.db` (`?mode=ro`, `PRAGMA query_only = ON`) using existing indexed lookups (`idx_obs_crop_date` + `sqlite_autoindex_agricultural_markets_1` verified via `EXPLAIN QUERY PLAN`).
  - **Commodity & Variety/Grade Matching:** Resolves canonical crops via `crop_registry` (with exact normalized commodity fallback for unmapped labels) and keeps distinct `(variety, grade)` cohorts strictly separated (`available_variety_groups`) rather than merging incompatible grades.
  - **Unit Normalization & Data Hygiene:** Converts only valid mass-price units (`INR/quintal`, `INR/kg` x100, `INR/tonne` x0.1) to `INR/quintal`; excludes unsupported/non-mass units (`INR/piece`, etc.), invalid/non-positive prices, and duplicate `(arrival_date, state, district, market, variety, grade)` records via SQL `ROW_NUMBER()` deduplication.
  - **Freshness, Date Alignment & Distance Honesty:** Anchors configurable `freshness_days` (default `30` days, max `1825`) against `date_to` or dataset max date, bounds opportunity pairing via `max_pair_date_gap_days` (default `14` days), and computes Haversine `distance_km` ONLY when both markets have verified finite `lat`/`lng` in `agricultural_markets` (`distance_km = None` otherwise).
  - **Non-Profit Framing:** Separates `observed_price_difference` ("Potential price opportunity") from net profit (`profit_disclaimer`: freight, mandi commission, grading, and spoilage deferred to P1.3 Farm Economics).
- **Public API Endpoints (`backend/main.py`):**
  - `GET /markets/compare/commodities` — lists multi-mandi comparable crops with observation counts and date ranges.
  - `GET /markets/compare` — returns KPIs (`highest`, `lowest`, `mean`, `median`, `absolute_spread`, `percentage_spread`), ranked markets, opportunity pairs, historical trend series, exclusions, and provenance (`rate_limit_market_compare`, default 60/min).
  - `GET /markets/compare/trends` — returns multi-mandi historical observation curves.
- **Frontend Module (`frontend/src/pages/MarketComparisonPage.tsx` & `frontend/src/components/markets/CrossMandiIntelligenceView.tsx`):**
  - Serves `/markets/compare` inside `AppShell` and replaces simulated arbitrage in live `Dashboard.tsx` (`!isDemo`), while retaining simulated demo mode strictly under `?mode=demo`.
  - **Not Yet Supported in P1.1:** Freight/transport cost calculation, commission/fee deductions, net profit estimation, and non-India global live mandi feeds (deferred to P1.3+).

---

## 9. P1.2 — Production Data Reliability, Caching & Observability

P1.2 hardens multi-worker readiness, SQLite operational safety, forecast result caching, and runtime observability without altering protected market data (`agropulse_market.db`) or baseline ML artifacts (`v2.1.0`).

### 9.1 Redis Shared Rate Limiting & Multi-Worker Policy
- **Environment Variables:** `RATE_LIMIT_BACKEND` (`memory` or `redis`), `RATE_LIMIT_REDIS_URL` / `REDIS_URL` (supporting `redis://` and `rediss://`), `RATE_LIMIT_MULTI_WORKER` (`true`/`false`), `UVICORN_WORKERS` / `WEB_CONCURRENCY`, `RATE_LIMIT_REDIS_CONNECT_TIMEOUT_SECONDS`, `RATE_LIMIT_REDIS_SOCKET_TIMEOUT_SECONDS`, `RATE_LIMIT_REDIS_MAX_RETRIES`, and `RATE_LIMIT_REDIS_BREAKER_SECONDS`.
- **Single-Worker vs Multi-Worker Behavior:** Single-worker local setups may use process-local `InMemorySlidingWindowStore` (`scope: "process-local"`). Strict staging/production environments configured with `UVICORN_WORKERS > 1` or `RATE_LIMIT_MULTI_WORKER=true` require a valid `RATE_LIMIT_REDIS_URL` (`get_production_config_status()` / `validate_production_config()`).
- **Failure & Circuit Breaker Semantics:** `RedisSlidingWindowStore` enforces bounded timeouts (`1.5s` default), 1 retry, and a circuit breaker cooldown (`2.0s` default) that fails closed (`HTTP 503` + `Retry-After: 5`) when `RATE_LIMIT_FAIL_CLOSED=true` rather than falling back silently to per-worker memory.

### 9.2 SQLite Reliability, WAL Policies & Backup/Restore
- **Database Isolation & Journal Modes:**
  - `backend/data/agropulse_app.db` (users, RBAC, sessions, preferences, audit logs) runs in SQLite `WAL` mode with `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 15000`, transient `database is locked` retries (`_run_with_locked_retry()`), and `AppDatabase.checkpoint_wal(mode="PASSIVE")`.
  - `backend/data/agropulse_market.db` (AGMARKNET historical observations & coverage tables) remains strictly read-only in `DELETE` journal mode so existing `12,427` market observations stay intact. Repositories (`external_data_repository.py`, `geo_and_crop_store.py`, `cross_mandi_service.py`) configure `PRAGMA busy_timeout = 15000`.
- **Online Backup & Offline Restore:** `backup_sqlite_database(src_path, dst_path)` executes SQLite's online backup API and verifies `PRAGMA integrity_check == 'ok'`. Offline restore must be performed while Uvicorn workers are stopped: verify backup integrity, replace the target `.db` (and remove stale `-wal`/`-shm` sidecars if restoring a WAL database), then start workers.

### 9.3 Forecast Result Caching (`backend/services/forecast_cache.py`)
- **Configuration:** `FORECAST_CACHE_TTL_SECONDS` (default `120.0`, validated non-negative) and `FORECAST_CACHE_MAXSIZE` (default `256`, bounded `1..10000`).
- **Deterministic Keys & Namespace Isolation:** `ForecastResultCache` derives SHA-256 keys under `agropulse:fcache:<namespace>:<digest>`, completely isolated from rate-limit keys (`agropulse:rl:*`).
  - `StatisticalForecastService.get_series_forecasts()` keys on `market_id`, `crop_id`, `variety`, `grade`, `horizons`, database observation watermark (`_get_db_fingerprint()`), `STATISTICAL_FORECAST_LOGIC_VERSION`, and service config.
  - `CropPriceModel.predict()` keys on `crop_name`, `rainfall`, `temperature`, `demand`, `region_id`, `version`, `training_source`, `last_updated`, and artifact fingerprint.
- **Invalidation & Safety:** Explicit `invalidate()` bumps the key epoch and clears in-memory entries (invoked automatically on `load_all()`, `_fit_and_persist()`, and `StatisticalForecastService.invalidate_cache()`). Errors or `None` returns are never cached; Redis cache exceptions fall back cleanly to live computation and increment `backend_errors`.

### 9.4 Observability Endpoints & Readiness Probes (`backend/main.py` & `backend/services/observability.py`)
- `GET /health` — Non-failing process liveness summary (`status: "healthy" | "degraded"`, non-secret dependency statuses, `rate_limiter.scope`, `forecast_cache` stats, `external_providers.status: "degraded_fallback_supported"`). Consumed safely by `frontend/src/api/runtimeMetadata.ts` and `RuntimeMetadataBar.tsx`.
- `GET /health/ready` — Strict readiness probe returning `HTTP 200` (`status: "ready"`) or `HTTP 503` (`status: "unavailable"`) based on `market_db`, `app_db`, mandatory Redis `ping_store()`, and strict `production_config` (while reporting `ml_model` readiness separately).
- `GET /admin/metrics` — Protected operational telemetry endpoint requiring `Permission.ADMIN_SECURITY_MANAGE` or `X-Admin-API-Key`, backed by bounded-cardinality `RuntimeMetricsRegistry` (`http`, `database`, `forecasts`, `external_provider_failures`, and cache stats; no secrets or filesystem paths exposed).

### 9.5 Remaining Production Prerequisites & Verification Scope
- Staging/production hosts must still provision TLS termination, a dedicated Redis instance (`rediss://` or network-isolated ACL), log/alert forwarding on `/health/ready` and `/admin/metrics`, and scheduled `backup_sqlite_database` cron backups.
- **Disclaimer:** All automated tests and checks executed in this milestone validate code behavior and local integration only; **implementation verification does not constitute production deployment or operational certification.**

---

## 10. P1.3 — Real Farm Economics & Profit Intelligence

P1.3 introduces a deterministic, source-grounded Farm Economics calculation engine (`backend/services/farm_economics_service.py`), a strict unit & currency conversion module (`backend/services/economics_units.py`), authenticated user-owned scenario persistence (`agropulse_app.db` Migration `v2`), and the responsive `/farm-economics` UI inside `AppShell`.

### 10.1 Formulas & Accounting Definitions
All calculations operate strictly on explicitly normalized units (`acre`, `quintal`, `INR/quintal`) and separate cash expenses from non-cash/allocated costs (such as family labour or owned equipment):
- **Harvested & Marketable Production (`quintal`):**
  - When explicit `harvested_quantity` is supplied: converted cleanly to `quintal`.
  - Otherwise from area & expected yield: `area_in_yield_unit * expected_yield`, converted to `quintal`.
  - Net Marketable Quantity: `gross_harvest_quintals * (1 - loss_percentage / 100)`.
- **Cost Aggregation (`cultivation` vs `selling`):**
  - `total_cultivation_cost = cultivation_cash_cost + (cultivation_non_cash_cost if include_non_cash else 0)`
  - `total_selling_cost = selling_cash_cost + (selling_non_cash_cost if include_non_cash else 0)`
  - `total_cost = total_cultivation_cost + total_selling_cost`
- **Revenue, Margins & Break-Even (Before Financing & Taxes):**
  - `gross_revenue = quantity_expected_to_sell_quintals * expected_price_per_quintal`
  - `gross_margin_before_selling = gross_revenue - total_cultivation_cost`
  - `net_estimated_return = gross_revenue - total_cost` (net return **before** interest, financing, insurance payouts, and income taxes)
  - `cost_per_quintal = total_cost / gross_harvest_quintals` (`None` if production quantity is `0` or missing -> `calculation_status: "INCOMPLETE"`)
  - `break_even_price_per_quintal = total_cost / quantity_expected_to_sell_quintals` (`None` if selling quantity is `0` or missing)
  - `net_return_per_acre = net_estimated_return / area_acres`
  - `profit_margin_pct = (net_estimated_return / gross_revenue) * 100` (`None` when `gross_revenue <= 0`)

### 10.2 Unit & Currency Conversion Policy (`economics_units.py`)
- **Area:** Supports `acre` and `hectare` (`1 hectare = 10000 / 4046.8564224 ≈ 2.47105381 acres`). Regional non-universal units (`bigha`, `katha`, `guntha`, etc.) are explicitly rejected rather than guessed.
- **Mass & Price Units:** Supports `kg`, `quintal` (`100 kg`), `tonne`/`metric_tonne` (`1000 kg`), and compatible currency denominators (`INR/quintal`, `INR/kg`, `INR/tonne`). Preserves original values and units while displaying canonical equivalents.
- **Currencies:** Supports `INR`, `USD`, `EUR` without inventing exchange rates; cross-currency conversion fails explicitly unless a positive user-declared exchange factor is supplied.

### 10.3 Source Provenance, Cross-Mandi Integration & Known Limitations
- **Provenance Tags:** Every price and expense input carries an explicit classification (`USER_INPUT`, `PLATFORM_OBSERVATION`, `PLATFORM_FORECAST`, `EXTERNAL_REFERENCE`, or `ASSUMPTION`).
- **No Fabricated Cost Benchmarks:** Official district-level government Cost-of-Cultivation datasets are currently not bundled in SQLite; `platform_reference_cost_status` reports `UNAVAILABLE_USER_INPUT_REQUIRED`, and blank scenarios start with zero prefilled expenses.
- **Cross-Mandi Preview (`POST /economics/cross-mandi-preview`):** Pairs scenario expenses against verified AGMARKNET observations (`P1.1`), withholds net-profit market rankings when per-market transport/mandi costs are missing, and states explicitly: *"A higher observed market price does not necessarily produce a higher net farm return."*

### 10.4 Scenario Persistence, RBAC & Ownership (`agropulse_app.db` v2)
- `APP_MIGRATIONS` v2 (`farm_economics_scenarios`) stores saved user scenarios strictly in `agropulse_app.db`, preserving read-only `agropulse_market.db`.
- Endpoints (`POST /economics/calculate`, `POST /economics/compare-scenarios`, `POST /economics/cross-mandi-preview`, `GET/POST/PUT/DELETE /economics/scenarios*`, `POST /economics/scenarios/{id}/duplicate`) require valid JWT auth, sanitize text descriptions, reject negative/incompatible inputs (`HTTP 422`), enforce strict `user_id` ownership (`HTTP 403` + `DENIED` audit log on cross-user access), and emit audit events on scenario CRUD actions.

---

## 11. P1.4 — Saved User Workspace & Personalization

P1.4 extends AgroPulse's existing identity (`agropulse_app.db`), seven-role RBAC (`Permission.OWN_PREFERENCES_READ` / `OWN_PREFERENCES_WRITE`), Cross-Mandi registry (`agropulse_market.db` read-only), and Farm Economics persistence (`v2`) into a personalized agricultural workspace (`/workspace` & `/dashboard`).

### 11.1 Workspace Data Model & Migration (`agropulse_app.db` v3)
- `APP_MIGRATIONS` v3 (`003_p14_user_workspace_personalization`) adds four user-owned tables with `FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE` and explicit indexes:
  - `user_saved_markets` — Stores `canonical_market_id`, optional `followed_crop_id`, `preferred_variety`, `preferred_grade`, `notes`, and `display_order`, enforcing uniqueness on `(user_id, canonical_market_id, followed_crop_id, preferred_variety, preferred_grade)`. Never invents missing coordinates or prices; live coordinates and latest observation snapshots are resolved dynamically from read-only `agropulse_market.db`.
  - `user_saved_crops` — Stores `canonical_crop_id`, optional verified `preferred_variety` / `preferred_grade`, `is_default` (`0`/`1`), and `display_order`, enforcing atomic single-default-crop uniqueness per user.
  - `user_dashboard_layouts` — Stores `layout_version`, ordered/toggled widget entries (`widgets_json`), and `display_prefs_json` (`density`), extending `user_workspace_preferences` without creating a separate preferences database.
  - `user_recent_activity` — Bounded (`MAX_RECENT_ACTIVITY_PER_USER = 25`), deduplicated activity entries per user.
- **No Duplication of Scenarios or Observations:** Saved Farm Economics scenarios continue residing exclusively in `farm_economics_scenarios` (`v2`) and are referenced by ID in `/workspace/overview`.

### 11.2 Approved Dashboard Widget Registry & Constraints
The backend enforces a canonical widget registry (`MAX_DASHBOARD_WIDGETS = 9`), rejecting unknown or duplicate `widget_id`s with `HTTP 422`:
- `favourite_markets`, `my_crops`, `cross_mandi_opportunities`, `market_price_trends`, `forecast_summary`, `weather_summary`, `farm_economics_scenarios`, `recent_activity`, `data_coverage_summary`.
- Unauthenticated visitors and users without a saved layout receive the existing default Dashboard experience; customized layouts render live widget cards in user order on `/dashboard`.

### 11.3 Recent Activity Retention & Privacy Policy
- **Tracked Event Pairs Only:** `VIEW_COMMODITY -> crop`, `OPEN_MARKET_COMPARISON -> market_comparison`, `OPEN_MARKET_DETAIL -> market`, and `OPEN_ECONOMICS_SCENARIO -> farm_economics_scenario` (verifying scenario ownership before tracking).
- **Privacy & Scrubbing:** Rejects unsupported event types, scrubs sensitive metadata keys (`password`, `token`, `secret`, `api_key`, `cookie`, `url`, `http://`, `https://`), never logs raw tokens/requests, deduplicates identical entries by refreshing `updated_at`, prunes beyond the 25-entry retention ceiling, and supports owner-only history clearing (`DELETE /workspace/activity`).

### 11.4 Workspace APIs & Ownership Enforcement (`backend/main.py`)
- `GET /workspace/overview` & `GET /workspace/catalog/markets` (rate-limited canonical search).
- `GET/POST /workspace/markets`, `GET/PATCH/DELETE /workspace/markets/{record_id}`, `POST /workspace/markets/reorder`.
- `GET/POST /workspace/crops`, `PATCH/DELETE /workspace/crops/{record_id}`, `POST /workspace/crops/{record_id}/default`, `POST /workspace/crops/reorder`.
- `GET/PUT /workspace/dashboard-layout`, `POST /workspace/dashboard-layout/reset`.
- `GET/POST/DELETE /workspace/activity`.
- All endpoints derive `user_id` exclusively from verified JWT claims (Pydantic models enforce `extra="forbid"` to reject client-supplied `user_id`), enforce object-level ownership (`HTTP 403` + `DENIED` audit events on cross-user access), and support full transactional migration rollback (`v3 -> v2` preserving users and Farm Economics scenarios).

## 12. P1.5 — Marketplace Preparation & Trade Workflows

P1.5 converts `/marketplace` into an authenticated **Internal Pre-Mandi Trade Preparation Workspace** (`MARKET_PREP_WORKFLOW` permission: allowed for `FARMER`, `TRADER`, `FPO`, `PLATFORM_ADMIN`; denied with `HTTP 403` for `RESEARCHER`, `AGRICULTURAL_BUSINESS`, `AGRICULTURAL_ADVISOR`). AgroPulse explicitly classifies these workflows as user-entered internal preparation records — **not** an authorized e-NAM transaction, live bidding, escrow clearing, statutory transit permit, or WDRA-verified warehouse directory.

### 12.1 Persistence Schema & Migration (`agropulse_app.db` v4)
`APP_MIGRATIONS` v4 (`004_p15_marketplace_preparation`) adds five user-owned tables with `FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE`, lot FKs, and indexes:
- `marketplace_produce_lots` — Canonical crop (`crop_registry`), optional verified variety/grade, quantity + canonical mass unit (`quintal`/`kg`/`tonne`, normalized to quintals via `economics_units`), optional harvest date, optional canonical target market, farm location, and lot status (`DRAFT`, `READY`, `DISPATCHED`, `ARCHIVED`).
- `marketplace_dispatch_notes` — Linked internal dispatch preparation records (`source_location`, `destination_location`, optional canonical `destination_market_id`, quantity + normalized quintals, `planned_dispatch_date`, vehicle/packaging/handling notes, status, and `"INTERNAL_PREPARATION_DOCUMENT_NOT_OFFICIAL_ENAM"` classification).
- `marketplace_buyer_offers` — Manual unverified user-entered buyer offers with offered price/unit (`INR/quintal`, `INR/kg`, `INR/tonne`), quantity, deductions list (`OfferDeductionItem[]`), explicit `deductions_confirmed` flag, optional AGMARKNET benchmark comparison (`observed_market_benchmark` + `price_diff_vs_observed_inr_quintal` derived dynamically from read-only `agropulse_market.db`), and net realization calculation.
- `marketplace_logistics_plans` — Lot-linked logistics cost lines (`transport`, `loading`, `unloading`, `packaging`, `handling`, `storage`, `other`) with currency and `costs_complete` boolean.
- `marketplace_warehouse_plans` — User-entered storage intent (`warehouse_name`, location, quantity, `duration_days` 1–1825, optional user-entered `estimated_charge` + basis, `"USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY"` classification).

### 12.2 Net Realization & Missing-Cost Withholding Rules
- When calculating offer `estimated_net_realization`:
  - `gross_offer_value` = `normalized_price_per_quintal × normalized_quintals`.
  - **Fail-Closed Withholding:** `estimated_net_realization` remains `None` (`net_realization_status = "WITHHELD_INCOMPLETE_COSTS"`) unless BOTH:
    1. `deductions_confirmed = True`, AND
    2. At least one logistics plan on the same lot has `costs_complete = True` and matching currency.
  - Only when both prerequisites hold does the backend compute `estimated_net_realization = gross_offer_value - total_deductions - total_logistics_cost` (`net_realization_status = "ESTIMATED_USER_INPUTS"`).

### 12.3 Marketplace Preparation APIs & Ownership (`backend/main.py`)
- `GET /marketplace/prep/overview?include_archived=false|true`
- `GET/POST /marketplace/prep/lots`, `PATCH/DELETE /marketplace/prep/lots/{lot_id}`
- `GET/POST /marketplace/prep/dispatches`, `PATCH/DELETE /marketplace/prep/dispatches/{dispatch_id}`
- `GET/POST /marketplace/prep/offers`, `DELETE /marketplace/prep/offers/{offer_id}`
- `GET/POST /marketplace/prep/logistics`, `DELETE /marketplace/prep/logistics/{plan_id}`
- `GET/POST /marketplace/prep/warehouses`, `DELETE /marketplace/prep/warehouses/{plan_id}`
- All schemas enforce `extra="forbid"`, derive `user_id` exclusively from verified JWT claims, enforce object-level ownership (`HTTP 403` + `DENIED` audit log), and support full migration rollback (`v4 -> v3`) preserving users, Farm Economics scenarios, and Workspace personalization data.

## 13. P1.6 — Verified Market Geospatial Intelligence

P1.6 establishes an auditable coordinate verification, provenance, quality audit, and controlled enrichment pipeline across the **2,361** canonical markets in read-only `agropulse_market.db` without mutating historical AGMARKNET observations (`12,427` rows, `DELETE` mode), protected ML artifacts, or centroid-only baselines.

### 13.1 Geospatial Architecture & Coordinate Status Model (`agropulse_app.db` v5)
- **Immutable Market Registry (`agropulse_market.db`):** Read-only canonical baseline (`agricultural_markets`, `admin_areas`, `boundary_geometries`, `market_observations`). Baseline audit confirms `2,361` total markets (`2,327` India AGMARKNET/seed, `34` international seed hubs), `0` point-verified coordinates, `133` `district_centroid` seed/legacy references, `2,228` unlocated markets, `702` same-district normalized-name candidate duplicate groups, and `275` state-only India LGD administrative links.
- **Verification Overlay (`MIGRATION_005_UP` in `agropulse_app.db`):** Stores point-level verification overrides and staging batches across three tables (`market_coordinate_verifications`, `geo_enrichment_batches`, `geo_enrichment_staged_items`), leaving `agropulse_market.db` unchanged.
- **Exact Verification Statuses:** Every market resolves cleanly to one of `VERIFIED`, `CANDIDATE`, `UNVERIFIED`, `CONFLICTED`, or `UNLOCATED`. District/state centroids remain classified as `UNVERIFIED` (`CENTROID_ONLY`) and are never promoted automatically to `VERIFIED` market points.
- **Provenance Requirements:** Every overlay record stores `market_id`, `lat`, `lng`, `source_name`, `source_reference`, `verification_method`, `verified_at`, `verification_status`, `confidence_classification`, `coordinate_granularity`, `evidence_strength`, and conflicting candidates (`candidate_coords_json`).

### 13.2 Controlled Enrichment Workflow, Rollback & Administrative Controls
- **Dry-Run -> Review -> Explicit Approval -> Rollback:** Admin-only (`Permission.ADMIN_INGEST_SOURCE`) endpoints accept structured JSON (`/geo/enrichment/dry-run`) or UTF-8 `.csv` uploads (`/geo/enrichment/dry-run-csv`), validate WGS84 ranges (`[-90, 90]` / `[-180, 180]`), reject `(0, 0)` null-island coordinates and spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`), check polygon containment (`boundary_geometries`) when available, detect within-batch duplicates, hold divergent (`> 5 km`) coordinates as `CONFLICT_HOLD`, and prevent weaker evidence from overwriting `VERIFIED` records.
- **Transactional Approval & Rollback:** `POST /geo/enrichment/batches/{batch_id}/approve` atomically applies eligible staged updates with pre-image snapshots (`previous_record_json`), while `POST /geo/enrichment/batches/{batch_id}/rollback` restores every market to its exact prior state and records `GEO_ENRICHMENT_DRY_RUN` / `GEO_ENRICHMENT_APPROVE` / `GEO_ENRICHMENT_ROLLBACK` audit logs.

### 13.3 Geospatial Read APIs & Coverage Limitations (`backend/main.py`)
- `GET /geo/markets/coverage` — Dynamically computed coverage counts, verified vs centroid vs unlocated totals, India AGMARKNET vs Global seed split, source/freshness breakdown, state totals, and data quality counts.
- `GET /geo/markets/verified` — Filtered/paginated markets with `verified_only` toggle, crop/state/district/bbox filtering, coordinate provenance, and latest observed AGMARKNET prices.
- `GET /geo/markets/{market_id}/provenance` & `GET /geo/markets/compare-distance` — Computes Haversine straight-line distance **only** when both markets hold `VERIFIED` `market_point` coordinates; withholds distance otherwise and never infers transport costs or travel time.
- `GET /geo/markets/quality-issues` — Paginated audit of same-district normalized duplicates, state-only LGD links, non-canonical state spellings, centroids, conflicts, and unlocated markets.
- **Coverage Disclosure:** Unless an authorized point-level coordinate dataset is explicitly staged and approved by a `PLATFORM_ADMIN`, the verified point count accurately reports `0` (`newly_verified_coordinates_count = 0`), with existing `133` district centroids available strictly under an explicit non-verified centroid toggle.

## 14. P1.7 — Trusted Market Data Acquisition & Geospatial Verification

P1.7 operationalizes P1.6's verification overlay (`agropulse_app.db` v6) by cataloging audited public sources, implementing conservative bijective market-identity reconciliation with a human review queue, executing an approved 4-state India pilot, and exposing dynamic Recharts analytics without lowering verification standards.

### 14.1 Source Catalog & Identity Review Schema (`agropulse_app.db` v6)
- `MIGRATION_006_UP` adds three tables preserving all `v1`–`v5` tables and keeping `agropulse_market.db` immutable:
  - `geo_source_catalog` — Stores verified metadata, official URLs, owners, licenses, coordinate precision, last update dates, API key requirements, and documented limitations (`isro_bhuvan_mandis_iom`, `agmarknet_datagov_prices`, `enam_portal_directory`, `pmgsy_geosadak_datameet`, `bolbhav_mandi_map`, `agropulse_world_seed`).
  - `market_identity_review_queue` — Captures non-1:1 matches (`AMBIGUOUS_TWIN`, `CANDIDATE_HIGH`, `GEOMETRY_REJECTED`, `CONFLICTING_ADMIN`, `UNMATCHED`) with candidate canonical `market_id` lists for human administrator resolution (`APPROVED_MATCH`, `APPROVED_CANDIDATE`, `REJECTED`, `DEFERRED`).
  - `geo_pilot_runs` — Logs pilot reconciliation states, per-state match counts, staged batch IDs, and actor user IDs.

### 14.2 Reconciliation Policy & 4-State India Pilot (`backend/services/market_acquisition_service.py`)
- Reads NRSC/ISRO Bhuvan Agricultural Markets (`data/geo/bhuvan_mandis_2026_12.gpkg.zip`, SHA-256 verified `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`, `3,327` records).
- Stages strictly **1:1 bijective matches** where `check_state == 0`, `same_geometry == 0`, coordinates are globally unique (`coord_duplicate_count == 1`), and WGS84 coordinates pass stored polygon containment (`point_in_geometry`).
- Ambiguous normalized twins (e.g., `Babra` vs `Babra APMC`) and post-2016 district boundary splits are never auto-merged or auto-verified; they remain in `market_identity_review_queue` until explicitly resolved.
- Pilot across **Telangana (4), Karnataka (17), Gujarat (20), Punjab (51)** yielded **92 newly verified market-point coordinates** (`0 -> 92`, `3.9%` of `2,361` total markets), while holding `102` ambiguous canonical entries and rejecting `59` shared/out-of-boundary geometry rows.

### 14.3 Acquisition APIs & Analytics UI (`backend/main.py`, `/explorer`, `/admin/data`)
- `GET /geo/sources/catalog` & `GET /geo/markets/analytics` (Recharts state coverage, verification status breakdown, review outcomes, batch history).
- Admin-only (`Permission.ADMIN_INGEST_SOURCE` + audit logging): `GET/POST /geo/reconciliation/review-queue`, `POST /geo/reconciliation/review-queue/{review_id}/resolve`, `GET /geo/acquisition/pilots`, `POST /geo/acquisition/pilot-run`, and `POST /geo/enrichment/dry-run-csv`.
- Detailed source research, matching rules, and pilot tables are documented in [P1_7_SOURCE_AND_PILOT_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/P1_7_SOURCE_AND_PILOT_REPORT.md).

## 15. P1.8 — Expanded Verified Market Coverage, Freshness Monitoring & Farmer Explorer

P1.8 expands AgroPulse's verified point-level market footprint across India without lowering 1:1 coordinate reconciliation standards, separates India AGMARKNET coverage from global structural seed hubs, introduces deterministic source freshness classification, and delivers farmer-centric Desktop and Mobile Explorer improvements backed by Figma Page 13 (`61:4`).

### 15.1 Two-Cohort Coverage Expansion & Zero-Downgrade Guard (`geospatial_intel_service.py`, `market_acquisition_service.py`)
- **Cohort A (`pilot_3f529d7fe70c42` -> batch `geobatch_1e1b922d25d844`, `APPROVED`):** Added **+82** strict 1:1 Bhuvan facility coordinates across Rajasthan (`36`), West Bengal (`21`), Odisha (`7`), Kerala (`5`), Tamil Nadu (`4`), Haryana (`3`), Andhra Pradesh (`3`), Assam (`1`), Tripura (`1`), and Delhi (`1`), raising cumulative verified markets from `92` to `174` while preserving all `92` P1.7 records byte-for-byte.
- **Cohort B (`pilot_621aafff1f0342` -> batch `geobatch_c42fad33dd264f`, `APPROVED`):** Added **+123** verified points across Maharashtra (`49`), Madhya Pradesh (`48`), and Uttar Pradesh (`26`), reaching **297 verified markets (`12.76%` of 2,327 India AGMARKNET mandis; `12.58%` of 2,361 platform markets)** across **17 Indian States/UTs** while preserving all `174` prior verifications byte-for-byte.
- **Idempotency & Conflict Protection:** Repeated pilot runs mark already-verified markets as `SKIPPED_ALREADY_VERIFIED` cleanly; `approve_batch()` blocks coordinate degradation or overwriting existing `VERIFIED` coordinates via `CONFLICT_HOLD`; `PilotRunRequest.states` supports up to `25` states (`max_length=25`).

### 15.2 Freshness Monitoring, Rejection Classification & Tamil Nadu Gap Documentation
- **7-Source Catalog & Freshness Classification (`classify_source_freshness()`):** Classifies `geo_source_catalog` entries dynamically as `CURRENT`, `AGING`, `STALE`, `UNAVAILABLE`, or `UNKNOWN`. Adds `tn_agrimarketing_dir` (*Tamil Nadu Agricultural Marketing Board & Regulated Markets Directory*, `RESEARCHED_TN_GAP`, `UNAVAILABLE`) documenting the `257`-market Tamil Nadu 1:1 gap without synthetic matching.
- **Review Queue Diagnostics & Extended Filtering (`GET /geo/reconciliation/review-queue`):** Classifies `129` `GEOMETRY_REJECTED` backlog items via `classify_geometry_rejection_reason()` (`102` `DUPLICATE_COORDS_OR_SAME_GEOMETRY` affecting `146` canonical markets; `27` `OUTSIDE_STORED_DISTRICT_POLYGON` affecting `40` canonical markets) alongside `362` `AMBIGUOUS_TWIN` items (`491` `PENDING` total). Supports filtering by `status`, `match_type`, `pilot_state`, `pilot_district`, `rejection_category`, `search`, and returns `available_states`.
- **Analytics Telemetry (`GET /geo/markets/analytics`):** Adds `milestone_coverage_progression` (`0 -> 92 -> 174 -> 297`), `rejection_breakdown_series`, and `source_freshness_series`.

### 15.3 Farmer Explorer UI, Contrast Accessibility & Visual Design Parity
- **Frontend Modules (`/explorer`, `/admin/data`):** `IndianAgriVisualBanner.tsx` surfaces India (`297 / 2,327`, `12.76%`) vs Platform (`297 / 2,361`, `12.58%`) metrics and `Location != Live Price` honesty; `GlobalExplorerPage.tsx` raises verified map pin capacity (`limit: 500`) with State/District/Search/Crop filters; `VerifiedGeoAnalyticsSection.tsx` adds state filtering, milestone progression `AreaChart`, rejection `BarChart`, and Source Freshness table; `MarketIntelligencePanel.tsx` displays `Price Freshness` (`latest_observed_at`); `GeoEnrichmentAdminCard.tsx` exposes Cohort presets and paginated multi-filter queue review with confirmation dialogs. `frontend/src/index.css` maps `.text-emerald-950`, `.text-teal-950`, `.text-rose-950`, and `.text-emerald-700` to accessible high-contrast foregrounds in `.dark` mode.
- **Design & Evidence Index:** Figma Page 13 (`13 — P1.8 Expanded Market Coverage`, `61:4`) contains `29` top-level frames and `22` exported PNGs under `docs/evidence/p1_8/figma/`; `11` verified live Chrome screenshots (`1440×900`, `1024×768`, `390×844`, `320×700` Light/Dark) reside under `docs/evidence/p1_8/`. Full breakdown is recorded in [P1_8_SOURCE_AND_COVERAGE_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/P1_8_SOURCE_AND_COVERAGE_REPORT.md).

## 16. P1.9 — Human Market Identity Resolution, Atomic Engine & Reviewer Workspace

P1.9 converts the `491` `PENDING` geospatial identity & geometry review items (`973` referenced canonical markets) into an atomic, auditable human review workflow backed by schema `v7`, reversible pre-image snapshots, side-by-side identity comparison, stored polygon inspection, Figma Page 14 (`71:10`), and responsive Desktop/Tablet/Mobile Web/App-style interfaces.

### 16.1 Schema v7 & Single-Transaction Resolution Engine (`app_db.py`, `geospatial_intel_service.py`, `market_acquisition_service.py`)
- **Additive Schema `v7` (`MIGRATION_007_UP` / `MIGRATION_007_DOWN` in `agropulse_app.db`):** Rebuilds `market_identity_review_queue` cleanly with all 6 semantic P1.9 outcomes (`CONFIRMED_DISTINCT`, `CONFIRMED_DUPLICATE`, `NEEDS_MORE_EVIDENCE`, `GEOMETRY_RECHECK`, `SOURCE_CONFLICT`, `UNRESOLVED`) plus assignment (`assigned_to_user_id`, `priority_tier`, `rejection_category`, `duplicate_group_ids_json`, optimistic `version`, `updated_at`) while preserving legacy status compatibility. Adds `market_identity_review_operations`, `market_identity_review_resolutions` (pre/post snapshots & rollback history), and `market_identity_duplicate_links` (non-destructive duplicate mapping leaving `agropulse_market.db` untouched).
- **Atomic Resolution & Rollback:** `GeospatialIntelligenceService` exposes shared single-connection helpers (`stage_dry_run_in_conn`, `approve_batch_in_conn`, `rollback_batch_in_conn`) invoked inside `resolve_review_item()` and `rollback_review_item()` under one serialized `_write_lock` + `BEGIN IMMEDIATE` transaction. Enforces `expected_version` (`HTTP 409`), `idempotency_key` deduplication, strict canonical existence & candidate-set validation, dynamic canonical state/country validation, non-placeholder human rationale (`>= 8` descriptive chars), geometry containment protection, and failure-injection recovery (`reconcile_interrupted_operations()`).

### 16.2 Review Operations APIs & Security (`main.py`)
- `GET /geo/reconciliation/review-queue` (extended with `assigned_to_user_id`, `priority_tier`, `sort_by`), `GET /geo/reconciliation/review-queue/{review_id}/context` (canonical candidate comparison, prices, `<= 5 km` proximity, sibling collisions, stored district/state GeoJSON polygons & containment diagnostics), `POST .../assign`, `POST .../resolve`, `POST .../rollback`, and `GET /geo/reconciliation/review-history`.
- Protected by `Permission.ADMIN_INGEST_SOURCE`, `audit_logs` (`GEO_IDENTITY_REVIEW_ASSIGN`, `GEO_IDENTITY_REVIEW_RESOLVE`, `GEO_IDENTITY_REVIEW_ROLLBACK`), and Origin/Referer/CSRF validation (`_validate_admin_mutation_csrf_and_origin`). Analytics (`GET /geo/markets/analytics`) surfaces dynamic `review_queue_analytics` (ageing `<24h | 1–7d | >7d`, state backlog, workload, resolution/reversal counts).

### 16.3 Reviewer Workspace UI, Figma Page 14 & Verification
- **Frontend (`/admin`):** `IdentityResolutionWorkspace.tsx`, `ReviewPolygonPreviewMap.tsx`, and `p19ReviewHelpers.ts` deliver SLA telemetry, 8-control filtering/sorting, side-by-side candidate cards, React-Leaflet stored polygon preview, mandatory rationale confirmation (`ConfirmDialog` / mobile `DetailSheet`), audit timeline & one-click rollback, plus mobile app-style tabs (`Queue | Compare | Polygon | History`) safely formatting FastAPI `422` error arrays via `formatApiError()`.
- **Figma & QA Index:** Figma Page 14 (`14 — P1.9 Human Identity Resolution`, `71:10`) spans `21` top-level nodes (`20` PNG exports under `docs/evidence/p1_9/figma/`); `8` authenticated live Chrome QA screenshots (`1440×900`, `1024×768`, `390×844`, `320×700` Light/Dark) reside under `docs/evidence/p1_9/`. Full metrics and test results are documented in [P1_9_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/P1_9_IMPLEMENTATION_REPORT.md).

## 17. Phase 2 Stage 2.1 — Unified Design Foundation, Visual Assets & Three-Experience AppShell

Stage 2.1 standardizes AgroPulse-AI's semantic token layer, original agricultural visual assets, shared UI primitive library, and synchronized Desktop/Tablet/Mobile Web/Mobile App-Style shell architecture without altering backend logic or individual module business flows (deferred to Stages 2.2+).

### 17.1 Extended Semantic Tokens & Original Visual Assets (`tokens.css`, `assets/agri/`)
- Extends [`frontend/src/styles/tokens.css`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/styles/tokens.css) with `--ap-shadow-nav`, `--ap-surface-glass`, `--ap-bg-hero-emerald`, `--ap-bg-hero-sky`, 6 semantic crop accents (`--ap-crop-grain`..`--ap-crop-horticulture`), and `--ap-shell-max-mobile-app: 430px`.
- Establishes [`frontend/src/assets/agri/cropVisuals.ts`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/assets/agri/cropVisuals.ts), [`ASSET_MANIFEST.md`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/assets/agri/ASSET_MANIFEST.md), and [`AgriVisualAsset.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/AgriVisualAsset.tsx) providing original Light/Dark-safe SVG commodity emblems and domain hero banners without third-party assets or baked-in numbers.

### 17.2 Shared Cross-Module Primitives & `320px` Card Header Fix (`components/ui/`)
- Adds `PageHeader.tsx`, `KpiCard.tsx`, `ChartContainer.tsx`, `FilterBar.tsx` (`FilterBar` + `TabBar`), and `RadialProgressRing.tsx` (`semicircle` and `circle`, clamped `[0, 100]%`).
- Fixes the `320px` `Open Global Explorer` header wrapping clip carried forward from P1.9 via `Card.tsx` (`flex-wrap items-center gap-2 min-w-0 max-w-full w-full sm:w-auto`) and `GeoEnrichmentAdminCard.tsx` (`sm:whitespace-nowrap break-words`).

### 17.3 Synchronized Three-Experience Shell (`ShellContext.tsx`, `navigation.ts`, `AppShell.tsx`)
- Supports `'web'` mode (Desktop `248px` sidebar at `1440px`, Tablet `72px` compact rail at `1024px`, Mobile Web `4 + More` sticky bar at `390px`/`320px`) alongside `'mobile_app'` mode (`AgroPulse Kisan App` emerald top bar, centered `430px` phone preview on desktop viewports with single-column `main` responsive overrides in `index.css`, and sticky `fixed md:sticky bottom-0` 5-tab farmer navigation: `Home`, `Markets`, `Farm`, `Marketplace`, `Assistant`).
- Strictly excludes administrative routes (`/admin`) from the farmer Mobile App bottom bar and filters directory/search access dynamically through `getVisibleModules(hasPermission)`.
- **Figma & QA Index:** Figma Page 15 (`15 — Phase 2 Unified Platform Design Foundation`, `74:4`) includes `14` top-level nodes (`14` PNGs under `docs/evidence/phase_2/stage_2_1/figma/`); `7` live multi-experience Chrome QA screenshots reside under `docs/evidence/phase_2/stage_2_1/`. Full breakdown is documented in [PHASE_2_STAGE_2_1_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_1_IMPLEMENTATION_REPORT.md).

## 18. Phase 2 Stage 2.2 — Farmer Dashboard & Farm Management Redesign

Stage 2.2 modernizes `/dashboard` onto Stage 2.1's `AppShell` and adds `FarmerDashboardOverview` anchored on real Workspace, AGMARKNET, Open-Meteo, Farm Economics, and Marketplace Prep APIs without fabricating crop acreage, yields, or profit margins.

### 18.1 Farmer Dashboard Modules & Pure Derivation Helpers (`FarmerDashboardOverview.tsx`, `farmerDashboardHelpers.ts`)
- **Greeting, Micro-Weather & Readiness Hero:** Combines time-based greeting, configured farm location vs active mandi focus, live `getWeather()` snapshot (`°C`, humidity, wind speed, `WeatherConditionIcon`), and 4-pillar `RadialProgressRing` readiness indicator.
- **Data-Backed KPIs, Crops & Yield Boundary:** `deriveFarmDashboardKpis()`, `aggregateCropDistribution()` (Recharts `PieChart`), `extractUserProductionEntries()`, and `buildFarmSetupChecklist()` strictly distinguish `AGMARKNET Observed`, `User Profile`, `User Input`, `Incomplete Inputs` (`Withheld`), and `Setup Required`, showing guided onboarding or explicit planned disclosures when user records are absent.
- **Shell & Responsive Parity (`Dashboard.tsx`):** Eliminates legacy duplicate sidebar/drawer code in `Dashboard.tsx`, wraps all `?tab=` routes inside `<AppShell>`, adds a horizontal `My Crops` carousel inside `isMobileAppShell`, and wraps `TabBar` controls cleanly (`xl:flex-row xl:flex-wrap`) across `1440px`, `1024px`, `390px`, and `320px`.
- **Figma & QA Index:** Figma Page 16 (`16 — Phase 2.2 Farmer Dashboard & Farm Management`, `78:4`) spans `10` top-level nodes (`10` PNGs under `docs/evidence/phase_2/stage_2_2/figma/`); `7` live Chrome QA renders reside under `docs/evidence/phase_2/stage_2_2/`. Full report in [PHASE_2_STAGE_2_2_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_2_IMPLEMENTATION_REPORT.md).

## 19. Phase 2 Stage 2.3 — Market Intelligence, Multi-Mandi Comparison & Farm Economics Redesign

Stage 2.3 promotes `/markets` off `PlannedModulePage`, upgrades multi-mandi comparison responsiveness on `/markets/compare`, and modernizes `/farm-economics` around Reference 02 financial KPI cards and interactive expense composition visuals without modifying backend formulas or duplicating financial arithmetic.

### 19.1 Standalone Market Intelligence & Multi-Mandi Comparison (`/markets`, `/markets/compare`)
- **Standalone Market Intelligence (`MarketIntelligencePage.tsx`, `MarketIntelligenceView.tsx`, `marketIntelligenceHelpers.ts`):** Surfaces platform dataset coverage KPIs, searchable commodity & strict separated variety/grade selectors, Reference 02 headline spot card with freshness classification (`FRESH`/`RECENT`/`STALE`/`UNKNOWN`), clickable mandi cards, Recharts historical trajectory curves (`MarketCharts`), native-currency external benchmarks (`BenchmarkReferenceCards`), and authenticated `/workspace/markets` bookmarking. Updates [`App.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/App.tsx) and [`navigation.ts`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/config/navigation.ts) (`markets.status = 'implemented'`).
- **Comparison Responsive Parity (`MarketComparisonPage.tsx`, `CrossMandiIntelligenceView.tsx`):** Wraps `/markets/compare` in Stage 2.1 `<PageHeader>` and introduces `md:hidden` mobile mandi comparison cards paired with the `hidden md:block` desktop `ResponsiveTable`, preserving existing `CrossMandiIntelligenceView` hook ordering and strict variety/unit/transport exclusions.

### 19.2 Farm Economics Redesign & Analytics (`FarmEconomicsView.tsx`, `phase2Stage23MarketsEconomics.test.mjs`)
- **Financial Summary & Charts:** Integrates `<PageHeader>` (`heroScene="farm-panorama"`, crop `AgriVisualAsset`), accessible `<TabBar>`, Reference 02 `3×2` `<KpiCard>` summary grid (`Withheld / Incomplete` when `calculation_status !== 'COMPLETE'`), `<ChartContainer>` Revenue vs Expense `BarChart`, Recharts **Expense Category Breakdown (`PieChart` Donut)** derived directly from `costBreakdownChartData`, and Break-Even `LineChart`.
- **Verification & Design Evidence Index:** Passes `81 / 81` frontend tests (including `phase2Stage23MarketsEconomics.test.mjs`), `0` tsc/eslint/npm-audit errors, and `185 / 185` backend tests with `6 / 6` baseline SHA-256 matches. Figma Page 17 (`17 — Phase 2.3 Market Intelligence & Farm Economics`, `81:6`) contains `9` section groups (`899` editable nodes, `0` complete-UI rasters, `9` PNGs in `docs/evidence/phase_2/stage_2_3/figma/`); `10` live Chrome QA renders reside under `docs/evidence/phase_2/stage_2_3/`. Full breakdown in [PHASE_2_STAGE_2_3_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_3_IMPLEMENTATION_REPORT.md).

## 20. Phase 2 Stage 2.4 — Weather & Climate Intelligence (`Partially Complete — Figma Page 18 Deferred`)

Stage 2.4 promotes `/weather` off `PlannedModulePage`, introduces `/climate-history`, hardens synthetic weather fallback handling in both Dashboard (`WeatherPanel`) and standalone experiences (`WeatherIntelligenceView`), and enforces strict meteorological provenance across Open-Meteo and NASA POWER data sources without schema migrations or invented endpoints.

### 20.1 Data Integrity, Freshness & Fallback Elimination (`weatherIntelligenceHelpers.ts`, `WeatherPanel.tsx`)
- **Timestamp & Cache Age Separation:** `buildWeatherTimestampMeta()` and `evaluateLiveWeatherPayload()` distinguish Open-Meteo `observationTimestamp` (`as_of_date`), preserved client `retrievalTimestampIso`, cache age thresholds (`FRESH <= 15m`, `RECENT 16–120m`, `STALE > 120m`, `UNAVAILABLE`), and `forecastValidStart..forecastValidEnd`.
- **Upstream Fallback Rejection:** Live mode detects `is_synthetic === true` or `source === 'regional-model'` and refuses to display synthetic `_fallback_weather` numbers; retains last real in-memory observation with visible age + `Retry Live Fetch`, or renders `Live Open-Meteo Weather Unavailable` when uncached.

### 20.2 Standalone Routes, Conservative Awareness & Historical Boundaries (`WeatherIntelligenceView.tsx`, `WeatherGraphs.tsx`)
- **Routes (`App.tsx`, `navigation.ts`, `WeatherIntelligencePage.tsx`):** `/weather` (`overview`) and `/climate-history` (`historical`) share one `AppShell` module with Reference 03 atmospheric hero, 4 weather KPIs, permission-aware browser geolocation fallback, `LocationSelector`, saved workspace mandis, and quick selectors for the **7 verified NASA POWER anchors** (`410d` / `14d`).
- **Explicit Unavailable & Separation Disclosures:** Clearly marks **Hourly Forecast**, feels-like, pressure, cloud cover %, and rain probability % unavailable (`WeatherGraphs.tsx` updated with `isAnimationActive={false}` so 410-day SVG paths render immediately). Separates deterministic conservative field awareness (never `"Safe to Spray"`, auto-suppressed on stale/missing telemetry) from `/advice` `AI-Generated Estimate` panels and marks client-computed climate totals as `Derived from NASA POWER Gridded Series`.
- **Verification & Figma Backlog:** Passes `85 / 85` frontend tests (including `phase2Stage24Weather.test.mjs`), `0` tsc/eslint/npm-audit errors, `185 / 185` backend tests, `6 / 6` baseline SHA-256 matches, and `11` live Chrome QA renders (`docs/evidence/phase_2/stage_2_4/live_*.png`; commits `4bc60df`, `acb8b36`, `15eb7cb`, `4dc6169`). **Figma Page 18 (`18 — Phase 2.4 Weather & Climate Intelligence`)** is **DEFERRED** pending Education account (`24eg107c49@anurag.edu.in`) reconnect in Antigravity Plugins Manager. Full report in [PHASE_2_STAGE_2_4_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_4_IMPLEMENTATION_REPORT.md).

## 21. Phase 2 Stage 2.5 — Crop & Soil Intelligence (`Code/QA Complete — Figma Page 19 Deferred`)

Stage 2.5 promotes `/crop-soil` off `PlannedModulePage` into a standalone `AppShell` module backed strictly by the 198-crop canonical registry, user-entered Soil Health Card inputs, transparent fertilizer nutrient carrier arithmetic, 7-anchor NASA POWER root-zone wetness, heuristic `DiseaseScanner`, and cultural IPM education.

### 21.1 Data Integrity, SHC Screening & Fertilizer Math (`cropSoilHelpers.ts`)
- **Catalog Classification Boundaries:** Strictly isolates `VERIFIED_CROP` (`121`), `NEEDS_REVIEW` (`3`), and `UNKNOWN` (`74`) across `GET /crops/registry` and `GET /crops/discovery` without conflation.
- **SHC Conversions & Nutrient Formulas:** Unentered lab fields stay `"Withheld — Enter Lab Values"`. Distinguishes elemental `P` vs `P₂O₅` (`× 2.2914`) and `K` vs `K₂O` (`× 1.2046`), avoids auto-prescribing lime/gypsum from pH alone, and computes `Urea (46% N)`, `SSP (16% P₂O₅)`, `DAP (18% N + 46% P₂O₅)` (with automatic 18% N credit deduction from Urea), and `MOP (60% K₂O)` strictly from explicit user-entered target doses.

### 21.2 Standalone Module & Guardrails (`CropSoilIntelligenceView.tsx`, `CropSoilIntelligencePage.tsx`)
- **Routes & Reuse (`App.tsx`, `navigation.ts`):** Maps `/crop-soil` (`cropSoil.status = 'implemented'`) while preserving `/dashboard?tab=ai-health` (`DiseaseScanner.tsx` `"Heuristic Simulation — Not Verified Pathology CV Model"`).
- **Honest Boundary Disclosures:** Enforces exact 7-anchor `GWETROOT` matching via `NASA_POWER_VERIFIED_ANCHOR_IDS` (`Gridded Index != Probe`), explicit `Field Parcel Boundaries & NDVI Telemetry Unavailable`, and educational IPM guides requiring KVK/CIBRC verification.
- **Verification & Figma Backlog:** Passes `89 / 89` frontend tests (`phase2Stage25CropSoil.test.mjs`), `0` tsc/eslint/npm-audit errors, `185 / 185` backend tests, `6 / 6` baseline SHA-256 matches, and `10` live Chrome QA renders (`docs/evidence/phase_2/stage_2_5/live_*.png`; commits `f8f514b`, `b4915ec`, `1397d1a`). **Figma Page 19 (`19 — Phase 2.5 Crop & Soil Intelligence`)** remains **DEFERRED** pending Education account reconnect. Full report in [PHASE_2_STAGE_2_5_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_5_IMPLEMENTATION_REPORT.md).

## 22. Phase 2 Stage 2.6 — Rural Services & Kisan Suvidha (`Partially Complete — Figma Page 20 Deferred`)

Stage 2.6 promotes `/services` off `PlannedModulePage` into a public, non-fabricated **Rural Services & Kisan Suvidha** workspace integrated inside `AppShell`, keeping unimplemented rural facility directories and live government scheme APIs honestly disclosed without backend schema churn or fabricated provider data.

### A. Product Architecture
- **Route & Shell Integration (`frontend/src/App.tsx`, `frontend/src/config/navigation.ts`, `RuralServicesPage.tsx`):** Promotes `/services` to lazy `<RuralServicesPage />`, marks `services.status = 'implemented'`, and omits `requiredPermission` so educational references and offline utilities work without sign-in across Desktop (`1440px`), Tablet (`1024px`), Mobile Web (`390px` / `320px`), and Mobile App-Style (`?shell=mobile_app`) shells.
- **13-Category Structure:** Partitioned into **4 Independent Utilities** (`kcc-helpline-hub`, `pmfby-estimator-loss-prep`, `post-harvest-pre-mandi-checklist`, `bilingual-field-glossary`), **6 Directory / Knowledge Modules** (`input-dealers-directory`, `soil-testing-labs-directory`, `cold-storage-wdra-directory`, `kvk-extension-directory`, `veterinary-livestock-care`, `govt-schemes-navigator`), and **3 Consent / Preparation Workflows** (`consent-gated-call-composer`, `pmfby-claim-readiness-handoff`, `facility-notes-vs-verified-gate`).

### B. Domain Engine (`frontend/src/utils/ruralServicesHelpers.ts`)
- **Zero-Side-Effect Type Model:** Exports strongly typed union classes (`CapabilityClassification`, `ServiceAvailabilityStatus`, `DataClassification`, `VerificationReviewStatus`, `HelperOperationStatus`) instead of ambiguous booleans.
- **PMFBY Statutory Ceiling (`estimatePmfbyFarmerPremiumCeiling`):** Applies statutory maximum farmer-share caps (`2.0%` `KHARIF_FOOD_OILSEED`, `1.5%` `RABI_FOOD_OILSEED`, `5.0%` `ANNUAL_COMMERCIAL_HORTICULTURAL`) strictly labeled as indicative maximum ceilings (`isExactPayablePremium: false`, `actuarialRateInrPercent: null`, `coverageConfirmed: false`), rejecting empty (`insufficient_information`) and `0`/negative/`NaN`/`Infinity`/ambiguous category inputs (`invalid_input`).
- **KCC & Helpline References:** Records Ministry-verified `1800-180-1551` (`6:00 AM–10:00 PM`, `22` local/official languages, verified `2026-12-31`), `14447` (`pmfby.gov.in`), and `1962` DAHD Mobile Veterinary Units (`pib.gov.in`), with pure whitespace-normalizing `formatKccCallBrief()`.
- **Schemes, Checklists & Localization:** Curates `7` central `.gov.in` schemes (`pm-kisan`, `pmfby`, `kcc-miss`, `soil-health-card`, `e-nam`, `pm-kusum`, `agriculture-infrastructure-fund`), `7` non-prescriptive educational checklist families (including verified DAC/ICAR soil sampling depth `0–15 cm` annual / `30–60 cm` orchards), and `translateServiceLabel()` across `'en' | 'hi' | 'te'` with deterministic English fallback.

### C. UI Architecture (`frontend/src/components/services/RuralServicesView.tsx`)
- Reuses shared UI primitives (`PageHeader` with `heroScene="farm-panorama"`, `DataStateBanner`, `KpiCard`, `Card`, `Badge`, `TabBar`, `FilterBar`, `FormField`, `SelectControl`, `DetailSheet`, `Button`, `EmptyState`) aligned with Reference 04 and References 01/02/03/05/06.
- Exposes quick-access 4-tile utilities (`min-[360px]:grid-cols-2 lg:grid-cols-4`), inline KCC card + opt-in Call-Prep `DetailSheet`, searchable 7-scheme Explorer with explicit `Needs Review` tags, separate PMFBY Calculator & Loss-Intimation cards, 5 `Live Directory Unavailable` cards, Category 13 personal facility note boundary check, and EN/HI/TE glossary.

### D. Navigation Integration (`frontend/src/components/services/servicesNavigationMeta.ts`)
- **4 Coherent Farmer Journeys:** *(1) Before Selling Produce*, *(2) Soil & Crop Support*, *(3) Post-Harvest & Storage Preparation*, *(4) Agricultural Support & Helpline Context*.
- **5 Authoritative Destination Contracts & Context-Free Privacy:** Links via clean React Router `<Link>` transitions to `/weather` (plus sibling `/climate-history`), `/crop-soil`, `/marketplace` (`ProtectedRoute` required), `/markets/compare`, and `/farm-economics` with zero query parameters (`containsSensitiveUrlLeakage()` verified) and natural browser `Back` navigation.

### E. Data Availability & Provenance
- **Verified Static References:** Helpline numbers (`1800-180-1551`, `14447`, `1962`), PMFBY statutory caps (`2%`/`1.5%`/`5%`), official central `.gov.in` scheme URLs (`verificationDate: 2026-12-31`), and Soil Health Card `0–15 cm` / `30–60 cm` sampling guidelines.
- **User-Entered Data & Prep Workflows:** Pre-call context inputs, local loss checklists, and optional personal facility notes tagged `USER_ENTERED_NOT_VERIFIED_DIRECTORY` (`isVerifiedGovernmentRecord: false`).
- **External Official Portals Only:** Outbound links navigate off-platform to `pmkisan.gov.in`, `pmfby.gov.in`, `fasalrin.gov.in`, `soilhealth.dac.gov.in`, `enam.gov.in`, `pmkusum.mnre.gov.in`, `agriinfra.dac.gov.in`, `wdra.gov.in`, and `kvk.icar.gov.in`.
- **Unavailable Live Directories & Prohibited Operations:** Zero live records for agro-input dealers, soil labs, WDRA/NHB cold storages, KVK offices, or veterinary clinics (`UNAVAILABLE_LIVE_DIRECTORY`); zero official government claim submission, policy lookup, DBT/e-KYC status, pesticide dosage prescribing, or livestock medical diagnosis.

### F. PMFBY & Government Limitations
- Clearly separates statutory maximum farmer-share ceiling (`sum insured × cap %`) from actual payable premium (which may be lower when bidded district actuarial rates are below the cap).
- Explicitly warns that actuarial rates, notified Insurance Units (`IU`), and District Scales of Finance are not fetched dynamically.
- Distinguishes the conditional **72-hour individual loss intimation** guidance from the **maximum 14-day cut-and-spread post-harvest drying coverage window**, preventing misrepresentation of 14 days as an intimation deadline.

### G. Privacy & Security
- `createDefaultCallContextConsent()` initializes all opt-in flags (`hasExplicitUserConsent`, `includeCrop`, `includeLocation`, `includeGrowthStage`, `includeWeatherSummary`) to `false`; `composeConsentedCallBrief()` never silently pulls workspace/geolocation data, strips personal identifiers / policy IDs, and transmits nothing (`transmitted: false`).
- `/marketplace` retains existing `ProtectedRoute requiredPermission="MARKET_PREP_WORKFLOW"` enforcement; anonymous visitors accessing `/marketplace` from `/services` redirect cleanly to `/login`.

### H. Testing & Evidence
- **Frontend Tests:** `100 / 100` passing (`node --test tests/*.test.mjs`, including `11 / 11` Stage 2.6 tests across `phase2Stage26Services.test.mjs`, `phase2Stage26ServicesUI.test.mjs`, and `phase2Stage26ServicesIntegration.test.mjs`).
- **Quality Gates:** `npx tsc --noEmit` (`0` errors), `npm run lint` (`0` errors), `npm run build` (`vite build`, `2996` modules in `46.63 s`), `npm audit --omit=dev` (`0` vulnerabilities).
- **Backend Regression:** `python -m unittest discover -s tests -p "test_*.py"` passed `185 / 185` (`314.271 s`, `0` schema/API changes).
- **Visual & Responsive Evidence (`27` PNGs):** Verified `1440×900` Light/Dark, `1024×768` Tablet (`scrollWidth === 1024`), `390×844` Mobile Web Light/Dark, `320×700` Narrow Mobile Light & Telugu (`scrollWidth === 320`), `?shell=mobile_app` (`390×844` Light/Dark/Telugu), KCC Consent Drawer, PMFBY invalid-input rejection (`-500`), and all 5 handoffs + browser `Back` across `docs/evidence/phase_2/stage_2_6/workstream_2/`, `workstream_3/`, and `workstream_4/`.

### I. Known Limitations
- No live rural facility directories (dealers, soil labs, cold storages, KVKs, veterinary clinics) or global directory coverage; no live PMFBY, PM-KISAN DBT, e-KYC, or e-NAM transaction APIs; state-specific scheme rules remain flagged `NEEDS_REVIEW`.
- **Deferred Figma Backlog:** Figma Pages **18** (`Weather & Climate`), **19** (`Crop & Soil`), and **20** (`08 — Rural Services & Kisan Suvidha`) in [`Tr4IOGOReXXiRbXMjXwFIU`](https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU) remain **DEFERRED** pending re-authentication of the Education account (`24eg107c49@anurag.edu.in`). Full closure report in [PHASE_2_STAGE_2_6_IMPLEMENTATION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_6_IMPLEMENTATION_REPORT.md).

## 23. Phase 2 Stage 2.7 Workstream 2 — Source-Grounded AI Agricultural Assistant (`/assistant`, Figma Deferred)

Stage 2.7 Workstreams 1–2 replace the `/assistant` placeholder with a source-grounded agricultural decision workspace backed deterministically by `POST /chat/grounded` (`backend/schemas/grounded_assistant.py`, `assistant_safety.py`, `assistant_context_service.py`, `grounded_assistant_service.py`), leaving legacy `POST /chat` backward-compatible.

- **Dedicated Workspace & Navigation (`GroundedAssistantPage.tsx`, `GroundedAssistantView.tsx`, `GroundedConsentPanel.tsx`, `GroundedResponseCard.tsx`, `App.tsx`, `navigation.ts`):** Promotes `/assistant` to lazy `<GroundedAssistantPage />` (`assistant.status = 'implemented'`), unblocking Tab 5 (`Assistant`) of the `?shell=mobile_app` 5-tab bar without refactoring `Dashboard.tsx`. Legacy `AITutor.tsx` adds a clean link to `/assistant` and removes stale demo disease-dosage wording.
- **Granular Consent & Zero Persistence (`assistantService.ts`, `groundedAssistantHelpers.ts`):** All 7 scopes (`crop_context`, `location_context`, `market_context`, `weather_context`, `soil_context`, `economics_context`, `scheme_context`) initialize strictly `false` in session React state only (`0` `localStorage`, `sessionStorage`, or chat-history DB writes). Disabled scopes are stripped before network transmission.
- **Four-Part Epistemic UI & Review Preservation:** Separately renders **1. Verified Data** (`VERIFIED_OFFICIAL`, `LIVE_EXTERNAL_FORECAST`, `GRIDDED_CLIMATOLOGY`, and all 7 Stage 2.6 scheme references with separate `Portal: Verified` vs `Eligibility: Needs Review` / `Required Docs: Needs Review` badges), **2. User Inputs & Derived Calculations** (`USER_ENTERED_DATA` vs `DETERMINISTIC_CALCULATION`), **3. AI Explanation** with isolated runtime telemetry badge, and **4. Unknown Gaps & Next Steps**.
- **Languages & Verification:** Supports English (`en`), Hindi (`hi`), and Telugu (`te`). Verified with `104 / 104` frontend unit tests, `0` tsc/eslint/npm-audit errors, `vite build` (`27.49 s`), `201 / 201` backend tests, and `11` Chromium screenshots (`docs/evidence/phase_2/stage_2_7/workstream_2/`). Figma updates for Page `09` remain **DEFERRED** alongside Pages `18–20` due to `figma_figma` plugin sign-in unavailable (`24eg107c49@anurag.edu.in`). Full Workstream 2 report in [PHASE_2_STAGE_2_7_WORKSTREAM_2_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_7_WORKSTREAM_2_REPORT.md).

### 23.1 Workstream 3 — Legacy Tutor Alignment, Accessibility & Security Hardening
- **Legacy `AITutor` Alignment (`AITutor.tsx`):** Removed the floating chatbot drawer popup in `mode="floating"` (`fixed bottom-20 md:bottom-6 right-4 z-30` single `/assistant` link pill clear of mobile bottom sticky nav) and added a prominent migration banner inside `mode="embedded"` (`/dashboard?tab=tutor`), eliminating competing chatbot overlays without refactoring `Dashboard.tsx`.
- **Accessibility & Focus Trap (`StateViews.tsx`, `assistant/*.tsx`):** Added capture-phase `Escape`, initial panel focus, `Tab`/`Shift+Tab` modal focus trapping, and `previousFocusRef` restoration inside `DetailSheet`; moved composer off mobile sticky overlay (`sm:sticky`); added polite `role="status"` live announcements; marked decorative Lucide icons `aria-hidden="true"`.
- **In-Flight Epoch & E2E Proof (`GroundedAssistantView.tsx`, `phase2Stage27Assistant.test.mjs`):** Added `sessionEpochRef` and `inFlightConsentCount` locking; inspected actual Chrome DevTools `POST /chat/grounded` JSON payloads across Journeys A (`0/7` default), B (`market_context: true` only), C (schemes `NEEDS_REVIEW`), D (`language: "hi"`), and E (Offline/Retry/Reset/`390px` Dark/`320px` Light); passed `105 / 105` unit tests, `0` tsc/eslint/audit errors, `vite build` (`26.18 s` initial QA build; `20.80 s` post-whitespace fix), and `7` Workstream 3 PNGs ([PHASE_2_STAGE_2_7_WORKSTREAM_3_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_7_WORKSTREAM_3_REPORT.md)).

### 23.2 Workstream 4 — Final Verification & Stage 2.7 Milestone Closure (`PARTIALLY COMPLETE — Figma Deferred`)
- **Live Keyboard Evidence Gap Closed (`docs/evidence/phase_2/stage_2_7/workstream_4/`):** Verified `DetailSheet` `Tab` forward wrap, `Shift+Tab` reverse wrap, `Escape` dismissal, and `focusable focused` focus restoration onto the opener `Consent (0/7)` button on live Chromium viewports `390×844` and `320×700` with `0` uncaught JS/React errors (`01_detailsheet_keyboard_390.png`, `02_detailsheet_keyboard_320.png`).
- **Consolidated Cross-Workstream Regression:** Fresh Workstream 4 runs passed `16 / 16` focused Stage 2.7 backend tests (`2.727 s`), `201 / 201` full backend suite (`202.851 s`), `105 / 105` frontend tests (`1936.39 ms`), `0` TypeScript errors, `0` ESLint errors, `vite build` (`19.83 s`), `0` production npm vulnerabilities, `6 / 6` protected asset SHA-256 matches, and `6 / 6` untouched Phase 2C audit docs.
- **Figma & Final Classification:** `figma_figma` remains unauthenticated (`24eg107c49@anurag.edu.in`), so Figma Page `09` (`AI Agricultural Assistant`) and carry-over Pages `18–20` remain **DEFERRED**. Stage 2.7 is formally closed as **`PARTIALLY COMPLETE`** (Code, Security & QA complete; Figma documentation deferred) in [PHASE_2_STAGE_2_7_FINAL_CLOSURE_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PHASE_2_STAGE_2_7_FINAL_CLOSURE_REPORT.md).
