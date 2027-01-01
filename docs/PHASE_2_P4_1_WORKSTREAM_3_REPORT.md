# AgroPulse-AI — Phase 2 P4.1 Workstream 3 Report

**Module / Workstream:** Phase 2 P4.1 — `Data Lab & Admin` — **Workstream 3 (`User/RBAC Management, Security Audit Log Viewer & Legacy Alignment`)**  
**Starting Baseline Commit (`HEAD == origin/main`):** `3e9f44413ed19dcd0fe7949bb8f5787ca8ba97ca`  
**Boundary:** Frontend implementation, frontend tests, and browser visual QA only (`0` backend files modified; `0` Figma edits; `0` Phase 2C audit document edits; Workstream 4 not started).

---

## 1. Scope Delivered

1. **Users & Access Console Section (`?section=users` — `AdminUsersAccessSection.tsx`):**
   - Server-side paginated directory via `GET /admin/users` (`limit` 10/25/50/100/200, `offset` Prev/Next), displaying safe public fields only (`id`, `display_name`, `email`, `role`, `account_status`, `created_at`, `last_login_at`, and expandable backend-returned `permissions`) — zero password hashes, tokens, or secrets.
   - Explicit page-local search box clearly labeled `"Filter current loaded page by email, name, role, status, or ID..."` (honestly reflecting that `GET /admin/users` does not accept server-side search parameters).
   - **Role Governance (`PATCH /admin/users/{user_id}/role`):** Allows selecting any of the 7 canonical roles (`FARMER`, `TRADER`, `FPO`, `AGRICULTURAL_BUSINESS`, `RESEARCHER`, `AGRICULTURAL_ADVISOR`, `PLATFORM_ADMIN`), flags privilege escalations (`Review Escalation` danger button when promoting to `PLATFORM_ADMIN`), requires explicit `ConfirmDialog` confirmation (`currentRole → nextRole` + escalation/demotion warning), prevents duplicate submissions while `mutating`, refreshes the directory after mutation, and surfaces backend rejections cleanly (including HTTP `400 Cannot demote the last active PLATFORM_ADMIN account.`).
   - **Account Status Governance (`PATCH /admin/users/{user_id}/status`):** Supports `ACTIVE`, `DEACTIVATED`, and `SUSPENDED` transitions with explicit `ConfirmDialog` confirmation, session revocation warning, duplicate-submit lock, directory refresh, and backend last-admin protection error surfacing (`HTTP 400 Cannot deactivate the last active PLATFORM_ADMIN account.`).
   - **User Provisioning (`POST /admin/users`):** Collapsible provisioning form enforcing password-policy guidance (`>=10` chars, letter + digit), explicit `ConfirmDialog` confirmation, and immediate password clearing in `finally`.
   - **7-Role Capability & Last-Admin Guardrail Summary:** Displays understandable role descriptions matching `backend/services/rbac.py`.

2. **Security Audit Logs Section (`?section=audit-logs` — `AdminAuditLogsSection.tsx`):**
   - Strictly read-only, append-only viewer consuming `GET /admin/audit-logs` (`limit` 25/50/100/200, `offset` pagination, server-side exact `action` filter via preset dropdown or custom exact-action override).
   - Explicitly separates server-side `Action` filtering from loaded-page filters (`outcome`: `ALL | SUCCESS | FAILED | DENIED`, plus `actor / resource / correlation / metadata` text filter) so backend limitations are never misrepresented as server-side filtering.
   - Visually distinguishes `SUCCESS` (`verified`), `FAILED` (`error`), and `DENIED` (`blocked`), formats timestamps consistently, renders safe truncated/redacted metadata badges (`formatAuditMetadataEntries`), and includes **zero** edit, delete, or mutation controls.

3. **Navigation, URL History & Permission Guarding (`DataLabAdminShellPage.tsx`):**
   - Preserves all 7 Workstream 2 sections and integrates `Users & Access` (`users`) and `Audit Logs` (`audit-logs`) for 9 total sections.
   - Changed `setSearchParams(nextParams)` to push history entries (removing `{ replace: true }`) so browser **Back / Forward** navigation traverses `?section=` views properly.
   - Passes `hasPermission('ADMIN_USER_MANAGE')` and `hasPermission('ADMIN_AUDIT_READ')` into the new sections so unauthorized users avoid firing unnecessary requests while backend RBAC remains the authoritative guard.

4. **Legacy `Dashboard.tsx?tab=upload` Alignment (`Dashboard.tsx`):**
   - Preserved `VALID_DASHBOARD_TABS` `'upload'` and `isDemo` demo-disabled behavior without redirect loops.
   - Non-demo `Dashboard.tsx?tab=upload` now gates on `hasPermission('ADMIN_ML_UPLOAD')` (showing a safe permission notice with link to `/login` or `/dashboard` if missing) and, for authorized admins, displays an explicit `DataStateBanner` linking to `/admin?section=csv-lab` (`Open Canonical Admin CSV Lab`) directly above the single shared `<DataUpload />` component (preserving `/upload/preview` dry-run and `expected_csv_sha256` confirmation without duplicate upload implementations).

---

## 2. Exact Frontend Files Changed & Created

- `frontend/src/types/admin.ts` *(added `users`/`audit-logs` section IDs and user/audit contracts)*
- `frontend/src/api/adminService.ts` *(added `fetchAdminUsers`, `createAdminUser`, `updateAdminUserRole`, `updateAdminUserStatus`, `fetchAdminAuditLogs`)*
- `frontend/src/components/admin/adminConsoleHelpers.ts` *(added 9-section registry, 7-role metadata, escalation warnings, audit action presets, timestamp/metadata formatters)*
- `frontend/src/components/admin/AdminUsersAccessSection.tsx` *(new)*
- `frontend/src/components/admin/AdminAuditLogsSection.tsx` *(new)*
- `frontend/src/components/ui/StateViews.tsx` *(added focus restoration, `overflow-y-auto`, stacked mobile buttons, and `max-w-[min(28rem,100%)]` on `ConfirmDialog`)*
- `frontend/src/components/layout/AppShell.tsx` *(added `overflow-hidden` on mobile bottom-nav links to preserve `>=44px` touch targets without stretching `320px` bars)*
- `frontend/src/index.css` *(added `width: 100%; max-width: 100%; overflow-x: clip;` on `html` and `body`)*
- `frontend/src/config/navigation.ts` *(updated `admin` `subLabel` and keywords; preserved `status: 'partial'`, `requiredPermission: 'ADMIN_ML_UPLOAD'`)*
- `frontend/src/pages/DataLabAdminShellPage.tsx` *(integrated `users` & `audit-logs`, permission checks, and push-history `?section=` sync)*
- `frontend/src/pages/Dashboard.tsx` *(aligned legacy `?tab=upload` with canonical `/admin?section=csv-lab` banner & permission guard)*
- `frontend/tests/p41AdminConsoleWorkstream2.test.mjs` *(updated section count assertion for preserved Workstream 2 sections)*
- `frontend/tests/p41AdminConsoleWorkstream3.test.mjs` *(new)*
- `docs/evidence/phase_2/p4_1/workstream_3/01_admin_users_1440_light.png` through `07_admin_users_dialog_320_light.png` *(7 new QA screenshots)*
- `docs/PHASE_2_P4_1_WORKSTREAM_3_REPORT.md` *(this report)*

*(Zero backend files modified; zero `.joblib`, `.db`, or `.env` files modified; zero Phase 2C audit documents modified.)*

---

## 3. Verified Backend Endpoints, Permissions & Known Contract Limitations

| Endpoint | Required Permission | Verified Contract & Limitations |
| :--- | :--- | :--- |
| `GET /admin/users` | `ADMIN_USER_MANAGE` (`allow_admin_api_key=True`) | Supports `limit` (`1..200`), `offset` (`>=0`). **Limitation:** no server-side search/role/status query parameters; UI explicitly labels page-local filter. |
| `POST /admin/users` | `ADMIN_USER_MANAGE` + `verify_admin_mutation_origin` + `admin_mutation` limit | Creates user (`201`), enforces password policy (`>=10` chars, letter + digit) and duplicate email (`409`). |
| `PATCH /admin/users/{user_id}/role` | `ADMIN_USER_MANAGE` + `verify_admin_mutation_origin` + `admin_mutation` limit | Updates role, bumps `token_version`, logs `ADMIN_ROLE_CHANGE`, and rejects demoting last active `PLATFORM_ADMIN` (`400`). |
| `PATCH /admin/users/{user_id}/status` | `ADMIN_USER_MANAGE` + `verify_admin_mutation_origin` + `admin_mutation` limit | Updates `account_status` (`ACTIVE`/`DEACTIVATED`/`SUSPENDED`), revokes sessions on non-`ACTIVE`, logs `ADMIN_ACCOUNT_STATUS_CHANGE`, and rejects deactivating last active `PLATFORM_ADMIN` (`400`). |
| `GET /admin/audit-logs` | `ADMIN_AUDIT_READ` (`allow_admin_api_key=True`) | Supports `action` (exact match), `limit` (`1..200`), `offset` (`>=0`). **Limitation:** no server-side `actor`, `outcome`, `date`, or `resource` query parameters; UI restricts outcome/text filters to loaded page. |

---

## 4. Test Commands, Browser QA & Accessibility Findings

- **TypeScript (`npx tsc --noEmit`):** Passed (`0` errors).
- **ESLint (`npm run lint`):** Passed (`0` errors).
- **Frontend Unit Tests (`node --test tests/*.test.mjs`):** **`116 / 116` passed** (`0` failed, `0` skipped — includes `4` comprehensive Workstream 3 suites in `frontend/tests/p41AdminConsoleWorkstream3.test.mjs`).
- **Vite Production Build (`npm run build`):** Passed (`21.13s`).
- **Browser Visual QA (Chrome DevTools Emulation — not physical devices):**
  - **RBAC Boundary (`1440×900` Light):** Unauthenticated `/dashboard?tab=upload` and authenticated `FARMER` (`qa_p19_farmer@agropulse.local`) on `/dashboard?tab=upload`, `/admin?section=users`, and `/admin?section=audit-logs` rendered `Administrator Permission Required` / `Permission Denied (HTTP 403)` without redirect loops or API leaks.
  - **Live Role Mutation Round-Trip (`1440×900` Light):** Signed in as `PLATFORM_ADMIN` (`qa_p19_reviewer@agropulse.local`), changed `qa_p19_farmer@agropulse.local` `FARMER → TRADER`, verified updated badge + notice, reverted `TRADER → FARMER`, and verified both `ADMIN_ROLE_CHANGE` events appeared at top of `Audit Logs` with safe `previous_role` / `new_role` metadata.
  - **History Navigation (`1440×900` Light):** Verified `Overview` -> `Audit Logs` -> Browser Back -> Overview -> Browser Forward -> Audit Logs (`?section=audit-logs`).
  - **Legacy Upload Alignment (`1440×900` Light):** Verified `/dashboard?tab=upload` shows canonical `/admin?section=csv-lab` banner + shared `DataUpload`, and clicking `Open Canonical Admin CSV Lab` opens `/admin?section=csv-lab`.
  - **Console & Network:** `0` uncaught JS/React console errors/warnings; all API requests returned `200`/`304`.
  - **Accessibility & `320×700` Finding:** `ConfirmDialog` restores opener focus, supports `Escape`, and stacks action buttons vertically on `<640px`. Under `1440×900`, `1024×768`, and `390×844` Dark, all sections render cleanly. Under `320×700` (`isMobile: true` in the Chrome QA profile with an active `Sider` extension and horizontal `ResponsiveTable`), tabbing to the offscreen column-4 `Review Escalation` button pans the mobile visual viewport right (`x ≈ 175px`), clipping the right side of the dialog (`Confirm Role Cha...`) until dismissed via keyboard `Tab` -> `Enter` or `Escape`.
  - **Screenshots (`docs/evidence/phase_2/p4_1/workstream_3/`):**
    1. `01_admin_users_1440_light.png`
    2. `02_admin_users_escalation_dialog_1440_light.png`
    3. `03_admin_audit_logs_1440_light.png`
    4. `04_dashboard_legacy_upload_1440_light.png`
    5. `05_admin_users_tablet_1024_light.png`
    6. `06_admin_audit_mobile_390_dark.png`
    7. `07_admin_users_dialog_320_light.png`

---

## 5. Figma, Protected Assets & Staged Phase 2C Preservation

- **Figma Access:** `figma_figma` remains unauthenticated; zero Figma files inspected or modified.
- **Protected Assets (`6 / 6` SHA-256 Unchanged):** `crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`, `agropulse_market.db`, `bhuvan_mandis_2026_12.gpkg.zip`, `backend/.env`.
- **Staged Phase 2C Documents (`6 / 6` Untouched in `A` State):** All 6 files under `docs/audits/phase_2c/` retain their exact staged state and index blob hashes.
