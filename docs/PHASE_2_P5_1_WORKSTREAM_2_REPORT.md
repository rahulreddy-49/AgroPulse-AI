# Phase 2 — P5.1: Production Readiness & Reliability Engineering
## Workstream 2: Admin Users & Audit Logs Server-Side Filtering Report (`P4.1-DEF-04`, `P4.1-DEF-05`)

**Milestone:** Phase 2 — P5.1 Workstream 2 (`Admin Users & Audit Logs Server-Side Filtering`)

**Scope:** Resolving `P4.1-DEF-04` (`GET /admin/users`) & `P4.1-DEF-05` (`GET /admin/audit-logs`) with justified SQLite indexes, query-plan verification, and frontend integration

**Date:** 2027-01-02

**Status:** **Implemented, Tested & Live Browser QA Verified** *(Pending ChatGPT W2 review before W3)*

---

## 1. Implementation Summary

### 1.1 Backend Query Engine & Validation ([auth_service.py](backend/services/auth_service.py), [main.py](backend/main.py))
- **Admin Users (`GET /admin/users` — `P4.1-DEF-04`):**
  - Added bounded, parameterized server-side filters: `search` (`max_length=120`, literal `LIKE ? ESCAPE '\'` across `LOWER(email)`, `LOWER(display_name)`, and `LOWER(id)`), `role` (`parse_role` exact validation), and `account_status` (`ACTIVE`, `DEACTIVATED`, `SUSPENDED` exact validation).
  - Returns exact `total` count over the combined `WHERE` clause, deterministic ordering (`ORDER BY created_at DESC, id ASC`), and existing `_public_user_dict` projection (never exposing `password_hash`, secrets, or token internals).
  - Invalid `role` or `account_status` returns `HTTP 400`. SQL-injection-like payloads (`' OR 1=1 --`) and wildcard characters (`%`, `_`, `\`) behave safely as escaped literal substrings.
- **Admin Audit Logs (`GET /admin/audit-logs` — `P4.1-DEF-05`):**
  - Extended server-side filtering alongside existing `action`: added `outcome` (`SUCCESS`, `DENIED`, `FAILED`), `actor_user_id`, `resource_type`, and ISO-8601 date-range bounds (`from` and `to`).
  - `_parse_audit_iso_bound` supports date-only `YYYY-MM-DD` (start/end of UTC day) and full ISO-8601 timestamps with `Z` or timezone offsets (`+05:30`, `-04:00`), normalizing to UTC microsecond ISO strings matching `_insert_audit_in_txn`.
  - Rejects invalid calendar dates (`2027-02-30`), malformed timestamps (`not-a-date`), invalid `outcome`, and reversed date ranges (`from > to`) with `HTTP 400`.
  - Deterministic ordering (`ORDER BY timestamp DESC, id ASC`) with append-only immutability intact.

### 1.2 SQLite Index Optimization & Schema Preservation ([app_db.py](backend/services/app_db.py))
- Inspected existing `users` and `audit_logs` schemas and `EXPLAIN QUERY PLAN` output on live `agropulse_app.db`.
- Added `_ensure_runtime_query_indexes(conn)` inside `AppDatabase.ensure_migrated()` (`CREATE INDEX IF NOT EXISTS`, preserving `schema_version == 7` and `MIGRATION_001`–`007` checksums cleanly):
  - `users`: `idx_users_created_id`, `idx_users_status_created`, `idx_users_role_status_created`
  - `audit_logs`: `idx_audit_timestamp_id`, `idx_audit_outcome_time`, `idx_audit_resource_time`, `idx_audit_action_time`, `idx_audit_actor_time`
- **Verified `EXPLAIN QUERY PLAN` on Live `agropulse_app.db` (zero temp B-tree sorting):**
  - `users_default`: `SCAN users USING INDEX idx_users_created_id`
  - `users_role_status`: `SEARCH users USING INDEX idx_users_role_status_created (role=? AND account_status=?)`
  - `audit_outcome`: `SEARCH audit_logs USING INDEX idx_audit_outcome_time (outcome=?)`
  - `audit_resource`: `SEARCH audit_logs USING INDEX idx_audit_resource_time (resource_type=?)`
  - `audit_date_window`: `SEARCH audit_logs USING INDEX idx_audit_timestamp_id (timestamp>?)`

### 1.3 Frontend Integration & URL Sync ([adminService.ts](frontend/src/api/adminService.ts), [AdminUsersAccessSection.tsx](frontend/src/components/admin/AdminUsersAccessSection.tsx), [AdminAuditLogsSection.tsx](frontend/src/components/admin/AdminAuditLogsSection.tsx), [DataLabAdminShellPage.tsx](frontend/src/pages/DataLabAdminShellPage.tsx))
- Connected server-side filter parameters across `fetchAdminUsers` and `fetchAdminAuditLogs` with clean `AbortSignal` support and `250ms` debouncing for text/date inputs.
- Automatically resets `offset` to `0` on any filter change and adds explicit **Reset Filters / Reset All Filters** controls and empty states.
- Implemented client-side ISO date/range validation (`validateAuditDateRangeFilter` in [adminConsoleHelpers.ts](frontend/src/components/admin/adminConsoleHelpers.ts)) rendering an **Invalid Audit Filter Parameters** error banner alongside backend `HTTP 400` validation.
- Syncs section filters via optional URL query parameters (`u_search`, `u_role`, `u_status`, `a_action`, `a_outcome`, `a_actor`, `a_resource`, `a_from`, `a_to`, limits/offsets) with per-field diff tracking so browser Back/Forward restores prior filters without clobbering concurrent debounced inputs.

---

## 2. Verification Suite & Query Performance (`W2-01` – `W2-13`)

- **Backend Full Regression Suite:** `python -m unittest discover -s tests -p "test_*.py"` — **`215 / 215` tests passed (`161.860s`)**.
- **Focused W2 Tests ([test_p51_admin_filtering_w2.py](backend/tests/test_p51_admin_filtering_w2.py)):** **`3 / 3` tests passed (`5.514s`)**, covering:
  - Search across `email`, `display_name` (literal `%` and `_`), `id`, `role`, `account_status`, combined filters, pagination determinism, empty results, invalid filter `HTTP 400`, SQL-injection literal safety, `401`/`403`/`200` RBAC enforcement.
  - Audit filtering across `action`, `outcome`, `actor_user_id`, `resource_type`, UTC/timezone-offset ISO windows (`+05:30`), date-only ranges, malformed/reversed `HTTP 400`, and `EXPLAIN QUERY PLAN` index checks on 600 synthetic users & 1,500 synthetic audit logs (`< 500ms`, `schema_version == 7` preserved).
- **Frontend Verification (Post-Final-Edit):**
  - `node --test tests/*.test.mjs`: **`139 / 139` tests passed (`2090.2312ms`)**, including `3` new tests in [p51Workstream2AdminFiltering.test.mjs](frontend/tests/p51Workstream2AdminFiltering.test.mjs)
  - `npx tsc --noEmit`: `0` errors
  - `npm run lint`: `0` errors/warnings
  - `npm run build`: passed in `18.80s` (`3,011` modules)
  - `npm audit --omit=dev`: `0` vulnerabilities

---

## 3. Live Chrome QA Evidence (`docs/evidence/phase_2/p5_1/workstream_2/`)

Verified live against updated FastAPI (`http://127.0.0.1:8000`) & Vite (`http://localhost:5173`) with `0` console exceptions and `overflowPx: 0` across `1440×900` Light/Dark and `390×844` Mobile:
- `01_p51_w2_users_filtered_1440_light.png` — Users tab combined server filtering (`u_role=PLATFORM_ADMIN`, `u_status=ACTIVE`, `u_search=qa_p19` → `1 Users`) + verified browser Back restoration (`?section=users&u_role=PLATFORM_ADMIN`).
- `02_p51_w2_audit_filtered_1440_light.png` — Audit Logs tab combined server filtering (`a_outcome=DENIED`, `a_resource=endpoint`, `a_from=2026-01-01`, `a_to=2027-12-31`, live `GET /admin/audit-logs?limit=50&offset=0&outcome=DENIED&resource_type=endpoint&from=2026-01-01&to=2027-12-31`).
- `03_p51_w2_audit_invalid_range_1440_light.png` — Explicit invalid-range error state (`from=2027-01-05`, `to=2027-01-01`).
- `04_p51_w2_audit_filtered_1440_dark.png` — Dark Mode Audit Logs view with active `DENIED` server filter.

---

## 4. Protected Asset Checksums (`6 / 6` Verified Unchanged)

- `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
- `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
- `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
