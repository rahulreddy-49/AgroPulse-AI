# Phase 2 — P5.1: Production Readiness & Reliability Engineering
## Workstream 1: Reliability Snapshot & Health-Path Decoupling Report (`P4.1-DEF-09`)

**Milestone:** Phase 2 — P5.1 Workstream 1 (`Reliability Snapshot & Health-Path Decoupling`)

**Scope:** Resolving `P4.1-DEF-09` cleanly without altering ML artifacts, database contents, or environment secrets

**Date:** 2027-01-02

**Status:** **Implemented, Tested & Live Browser QA Verified** *(Pending ChatGPT W1 review before W2)*

---

## 1. Summary of Architecture & Code Changes

### 1.1 Fast Liveness & Non-Blocking Snapshot Architecture ([db_reliability_service.py](backend/services/db_reliability_service.py))
- Added `DatabaseReliabilityService` to completely decouple fast SQLite liveness/readiness checks from expensive `PRAGMA integrity_check` / `PRAGMA foreign_key_check` scans:
  - **Lightweight Probes (`probe_app_fast`, `probe_market_fast`):** Execute fast read-only SQLite checks (`PRAGMA query_only = ON`, `PRAGMA journal_mode`, `SELECT 1 FROM sqlite_master LIMIT 1`, `SELECT 1 FROM market_observations LIMIT 1`) with **zero** `PRAGMA integrity_check` or `PRAGMA foreign_key_check`.
  - **Explicit Snapshot State Machine:**
    - `NOT_CHECKED` — Initial state on cold startup before any scan completes (never fabricated as healthy).
    - `RUNNING` — Active background integrity scan in progress (deduplicated single-flight thread lock prevents concurrent duplicate scans).
    - `HEALTHY` — Both `agropulse_app.db` (`integrity == "ok"`, `foreign_key_issues == 0`) and `agropulse_market.db` (`integrity == "ok"`, `foreign_key_issues == 0`) verified within `DB_RELIABILITY_SNAPSHOT_TTL_SECONDS` (`900s` default; measured via monotonic clock).
    - `STALE` — Prior `HEALTHY` scan exceeded TTL (`age_seconds > ttl_seconds`, `stale: True`, `fresh: False`), preventing old results from masquerading as fresh health.
    - `FAILED` — Failed integrity check, FK violation, DB error, or shutdown interruption (`ScanInterruptedOnShutdown`); retains `FAILED` state even past TTL until a new scan succeeds cleanly. Errors are sanitized so filesystem paths and credentials are never leaked.
  - **Safe Background Execution & Lifecycle:** Runs `PRAGMA integrity_check` inside daemon background threads using read-only URI connections (`?mode=ro`, `PRAGMA busy_timeout = 10000`, `PRAGMA query_only = ON`) with bounded retry (`_run_with_locked_retry`) and per-run shutdown cancellation tokens (`shutdown(timeout_seconds=2.0)` in FastAPI `lifespan`).

### 1.2 FastAPI & AppDatabase Integration ([main.py](backend/main.py), [app_db.py](backend/services/app_db.py), [admin_governance_service.py](backend/services/admin_governance_service.py))
- Added `AppDatabase.get_lightweight_status()` (read-only mode, `journal_mode`, `schema_version`, `wal_size_bytes`, zero `PRAGMA integrity_check`) while hardening `probe_sqlite_state()` with `PRAGMA busy_timeout = 10000`, `PRAGMA query_only = ON`, and locked-retry handling.
- Updated `probe_app_database()`, `GET /health`, `GET /health/ready`, `GET /admin/governance/overview`, and `GET /admin/db/reliability` so **none** of them block on synchronous `PRAGMA integrity_check`.
- Added `POST /admin/db/reliability/scan` (`HTTP 202`, guarded by `Permission.ADMIN_SECURITY_MANAGE`, `rate_limit_admin_mutation`, `allow_admin_api_key=True`) to schedule non-blocking background verification with deduplication and immutable `ADMIN_DB_RELIABILITY_SCAN` audit logging.

### 1.3 Admin Console Presentation ([AdminOperationalMetricsSection.tsx](frontend/src/components/admin/AdminOperationalMetricsSection.tsx), [AdminOverviewSection.tsx](frontend/src/components/admin/AdminOverviewSection.tsx))
- Extended [types/admin.ts](frontend/src/types/admin.ts), [adminService.ts](frontend/src/api/adminService.ts), and [adminConsoleHelpers.ts](frontend/src/components/admin/adminConsoleHelpers.ts) with `DbReliabilitySnapshot`, `triggerAdminDbReliabilityScan()`, `badgeToneForSnapshotStatus()`, and `formatSnapshotFreshness()`.
- **Operational Metrics (`?section=metrics`):** Surfaces snapshot state (`NOT_CHECKED`, `RUNNING`, `HEALTHY`, `STALE`, `FAILED`), `Last Verified` timestamp & duration, TTL freshness, failure messages, honest App/Market DB integrity values (`Not checked` vs `ok`), a **`Verify Integrity`** action button, and cleanup-safe polling only while `scan_state === 'RUNNING'`.
- **Overview (`?section=overview`):** Added a compact **SQLite Integrity Snapshot** row inside `System & Source Posture` displaying exact snapshot status and freshness without executing scans on page load.

---

## 2. Acceptance Criteria (`AC-01` – `AC-12`) Verification

| ID | Verification Proof | Result |
|---|---|---|
| **AC-01** | `test_health_overview_and_reliability_never_execute_pragma_integrity_check` traces every SQLite statement on `/health` & `/health/ready` (`integrity_check` / `foreign_key_check` count = `0`) | **PASS** |
| **AC-02** | Same SQLite tracer confirms `GET /admin/governance/overview` and `GET /admin/db/reliability` execute `0` integrity scans | **PASS** |
| **AC-03** | Background `POST /admin/db/reliability/scan` executes asynchronously in daemon worker while `/health` stays responsive | **PASS** |
| **AC-04** | Concurrent `trigger_background_scan()` deduplicates under lock (`started: False, already_running: True`, probe invoked once) | **PASS** |
| **AC-05** | Snapshot state machine explicitly distinguishes `NOT_CHECKED`, `RUNNING`, `HEALTHY`, `FAILED`, `STALE` | **PASS** |
| **AC-06** | Advancing monotonic clock beyond `ttl_seconds` transitions `HEALTHY` → `STALE` (`fresh: False, stale: True`) | **PASS** |
| **AC-07** | Failed scan latches `FAILED` with sanitized error and remains `FAILED` past TTL (never decays to `HEALTHY`/`STALE`) | **PASS** |
| **AC-08** | Contention test runs concurrent `/health` reads & audit writes during real background WAL + `delete`-mode `PRAGMA integrity_check` | **PASS** |
| **AC-09** | Backward-compatible `/health`, `/health/ready`, `/admin/db/reliability`, and `/admin/governance/overview` shapes preserved | **PASS** |
| **AC-10** | Dedicated regression suite `backend/tests/test_p51_db_reliability_w1.py` (`5 / 5`) & `frontend/tests/p51Workstream1DbReliability.test.mjs` (`2 / 2`) | **PASS** |
| **AC-11** | Cold startup + live `/health` `first_health_ms = 82.41 ms`, `p95 = 48.61 ms` (15 reqs), `/health/ready = 39.51 ms` while background scan runs (`8249.57 ms` scan duration off-path) | **PASS** |
| **AC-12** | Zero ML/DB/`.env` mutations; all `6 / 6` protected SHA-256 checksums match baseline identically | **PASS** |

---

## 3. Automated Test, Build & Security Results

- **Backend Full Regression Suite:** `python -m unittest discover -s tests -p "test_*.py"` — **`212 / 212` tests passed** (`0` failures, `0` errors).
- **Focused W1 Suite:** `python -m unittest tests.test_p51_db_reliability_w1 -v` — **`5 / 5` tests passed (`10.093s`)**.
- **Frontend Unit Tests:** `node --test tests/*.test.mjs` — **`136 / 136` tests passed (`2162.2535ms`)**.
- **TypeScript / ESLint / Vite / Audit (Post-Final-Edit):**
  - `npx tsc --noEmit`: `0` errors
  - `npm run lint`: `0` errors/warnings
  - `npm run build`: passed in `21.16s` (`3,011` modules)
  - `npm audit --omit=dev`: `0` vulnerabilities

---

## 4. Live Browser QA & Cold-Start Latency Evidence

Captured against live updated FastAPI (`http://127.0.0.1:8000`) & Vite (`http://localhost:5173`) under `docs/evidence/phase_2/p5_1/workstream_1/` (`0` console exceptions, `overflowPx: 0`):
- `01_p51_w1_admin_overview_not_checked_1440_light.png` — Cold Overview showing `Market & App DB (/health): AVAILABLE` and `SQLite Integrity Snapshot: NOT_CHECKED`.
- `02_p51_w1_admin_metrics_not_checked_1440_light.png` — Operational Metrics before manual trigger (`NOT_CHECKED`, `/health` averaging `16.52 ms`, `/health/ready` `10.09 ms`, `Verify Integrity` ready).
- `03_p51_w1_admin_metrics_healthy_1440_light.png` — Post-background-scan state (`HEALTHY`, `Fresh (1s / 900s TTL)`, `Last Verified: 2/1/2027, 2:23:24 pm (8249.57 ms)`, `App DB: wal / ok / Schema v7`, `Market DB: delete / ok`).
- `04_p51_w1_admin_overview_healthy_1440_dark.png` — Dark Mode Overview after badge-wrap fix showing single-line `HEALTHY` pill inside `System & Source Posture`.

---

## 5. Protected Asset Checksums (`6 / 6` Verified Unchanged)

- `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
- `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
- `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
