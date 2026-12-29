# AgroPulse-AI — P1.9 Stage 0: Platform Architecture, Identity Resolution & Six-Reference Visual Readiness Audit

**Date:** 2026-12-29  
**Scope:** Read-Only Stage 0 Audit (`P1.9` Market Identity Resolution Readiness + Six-Reference Platform Architecture + `P2.x`/`P3.x` Dependencies)  
**Repository:** `c:\AgroPulseAI\AgroPulse-AI`  
**Branch / Remote Parity:** `main` (`HEAD == origin/main == 1f2c1770133db928e68725dfe8f6ee09b692ac3c`)

---

## 1. Git Baseline & Protected Assets Verification (`Phase 0`)

- **Branch & Remote State:** Local `main` and `origin/main` match at `1f2c1770133db928e68725dfe8f6ee09b692ac3c` (`docs(p1.8): add final technical documentation and coverage report`).
- **Accepted P1.8 Commit Sequence Verified in History:**
  - `79cb086` — P1.8 baseline and source plan (`docs/P1_8_BASELINE_AND_SOURCE_PLAN.md`)
  - `307394c` — Cohort A geospatial expansion & source freshness
  - `f30fbcb` — Cohort B preservation & rollback test assertions
  - `71a6230` — Stage 3 farmer explorer, freshness monitoring & review queue UI
  - `2e2f6e2` — Dark-mode emerald contrast fix & initial live Chrome screenshots
  - `1f9a99c` — Figma Page 13 (`61:4`) PNG exports (`22` files)
  - `c4e7970` — Final live Chrome dark & `320px` screenshots (`11` total PNGs under `docs/evidence/p1_8/`)
  - `1f2c177` — Section 15 technical docs + `P1_8_SOURCE_AND_COVERAGE_REPORT.md`
- **Working Tree Hygiene:** Clean tracked tree; untracked `docs/audits/` (containing the 6 Phase 2C audit documents) remains untouched.
- **Discrepancy Check (`Reported vs Actual`):** Zero discrepancies in commit hashes, database counts, or protected artifacts; all reported `297` verified markets and `491` pending review items match live SQLite state.
- **Protected Baseline SHA-256 Hashes (Unchanged):**
  - `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
  - `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
  - `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6` (`DELETE` mode)
  - `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
  - `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`

---

## 2. Database & Review Queue Reconciliation (`Phase 2`)

### 2.1 Canonical & Verification Inventory
- **`agropulse_market.db` (Read-Only Canonical Registry, 30 tables):**
  - Total canonical markets (`agricultural_markets`): **`2,361`** (`2,327` India + `34` global structural seed hubs across `AU`, `BR`, `FR`, `KE`, `US`).
  - Baseline embedded coordinates (legacy centroid seeds before P1.6+ overlay): `133` rows (`99` India + `34` global), `2,228` unlocated.
  - Observed wholesale prices (`market_observations`): `12,427` rows covering `2,262` Indian mandis (latest arrival date `2026-12-18`).
- **`agropulse_app.db` (`v6`, 21 tables):**
  - Verified point coordinates (`market_coordinate_verifications`): **`297`** (`verification_status = VERIFIED`, `coordinate_granularity = market_point`, `12.76%` India / `12.58%` Platform).
  - Effective market classification (`GET /geo/markets/coverage`): `297 VERIFIED`, `0 CANDIDATE`, `117 UNVERIFIED` centroids (`83` India + `34` global), `0 CONFLICTED`, `1,947 UNLOCATED`.

### 2.2 Exact Review Queue Reconciliation (`market_identity_review_queue`)

| Metric | Observed Count | Verification Notes |
| :--- | :---: | :--- |
| **Total queue rows** | **`491`** | Matches P1.8 reported pending count `1:1` |
| **`PENDING` items** | **`491`** | `0` items resolved (`APPROVED_*`, `REJECTED`, or `DEFERRED`) |
| **`AMBIGUOUS_TWIN` queue rows** | **`362`** | Reference **`787`** distinct canonical `market_id`s (~`2.17` canonical IDs per row) |
| **`GEOMETRY_REJECTED` queue rows** | **`129`** | Reference **`186`** distinct canonical `market_id`s |
| — `DUPLICATE_COORDS_OR_SAME_GEOMETRY` | `102` | Reference `146` canonical `market_id`s |
| — `OUTSIDE_STORED_DISTRICT_POLYGON` | `27` | Reference `40` canonical `market_id`s |
| **Total unique canonical markets referenced** | **`973`** | `787 + 186`; **`0`** overlap with already-verified `297` markets |
| **Duplicate queue rows** | **`0`** | Verified `0` duplicates on `(source_id, external_record_id)` and `(external_state, external_district, external_market_name, match_classification)` |
| **Source provenance** | `100%` | All `491` rows originate from `source_id = isro_bhuvan_mandis_iom` |

### 2.3 State-Wise & Top District Backlog Distribution

| State / UT | `AMBIGUOUS_TWIN` | `GEOMETRY_REJECTED` | Total `PENDING` |
| :--- | :---: | :---: | :---: |
| **Madhya Pradesh** | `115` | `15` | **`130`** |
| **Uttar Pradesh** | `92` | `23` | **`115`** |
| **Maharashtra** | `84` | `23` | **`107`** |
| **Gujarat** | `23` | `20` | **`43`** |
| **Punjab** | `28` | `11` | **`39`** |
| **Rajasthan** | `19` | `11` | **`30`** |
| **Karnataka** | `0` | `10` | **`10`** |
| **Telangana** | `0` | `8` | **`8`** |
| **Tamil Nadu** | `0` | `5` | **`5`** |
| **West Bengal** | `1` | `1` | **`2`** |
| **Andhra Pradesh** | `0` | `1` | **`1`** |
| **Odisha** | `0` | `1` | **`1`** |
| **Total** | **`362`** | **`129`** | **`491`** |

Top high-backlog districts (`external_state` / `external_district`): Shajapur (MP, `9`), Jalgaon (MH, `9`), Banas Kantha (GJ, `8`), Rajgarh (MP, `8`), Sagar (MP, `8`), Amravati (MH, `8`), Ganganagar (RJ, `8`), Nagpur (MH, `7`), Parbhani (MH, `7`), Hanumangarh (RJ, `7`), Bulandshahar (UP, `7`).

### 2.4 Batch & Pilot Lineage (`geo_pilot_runs` & `geo_enrichment_batches`)
- `pilot_3eda8241f34c4b` (`2026-12-27`, P1.7 4 states) -> batch `geobatch_4df47898bc7f42` (`APPROVED`, `+92` pts) + `100` initial `PENDING` items (`51 AMBIGUOUS_TWIN`, `49 GEOMETRY_REJECTED`).
- `pilot_3f529d7fe70c42` (`2026-12-28`, Cohort A 10 states) -> batch `geobatch_1e1b922d25d844` (`APPROVED`, `+82` pts) + `39` new `PENDING` items.
- `pilot_621aafff1f0342` (`2026-12-28`, Cohort B MH/MP/UP) -> batch `geobatch_c42fad33dd264f` (`APPROVED`, `+123` pts) + `352` new `PENDING` items (`100 + 39 + 352 = 491`).
- `geobatch_b4433a1ee0cd42` (`2026-12-27`) remains an unapplied `DRY_RUN` QA batch (`1 PROPOSED_CANDIDATE`, `0` mutations).

---

## 3. Existing Review Workflow, Code & Integrity Risk Audit

Inspecting `market_acquisition_service.py` (`resolve_review_item`, lines 873–956), `main.py` (lines 2902–2960), `rbac.py`, and `GeoEnrichmentAdminCard.tsx` (lines 180–495) confirms the following implemented controls vs. critical gaps:

| Capability | Current Observed State | Concrete Gap / Security & Integrity Risk |
| :--- | :--- | :--- |
| **RBAC Enforcement** | `Permission.ADMIN_INGEST_SOURCE` required on `/geo/reconciliation/*`, allowed only for `PLATFORM_ADMIN` | Complete; farmers/traders cannot invoke admin routes. No dedicated reviewer/analyst role delegation or workload assignment yet. |
| **Queue Read & Filter** | Supports `resolution_status`, `match_classification`, `pilot_state`, `pilot_district`, `search`, `rejection_category`, `limit/offset` | Sorts statically by `created_at DESC`; lacks sorting by state, candidate count, ageing, or `assigned_to_user_id`. |
| **Transaction Atomicity** | `resolve_review_item()` runs `stage_dry_run_batch()` + `approve_batch()` BEFORE opening the `UPDATE market_identity_review_queue` transaction | **Integrity Risk:** If the queue `UPDATE` fails after `approve_batch()`, verification coordinates commit while the queue item remains `PENDING`. |
| **Target ID Validation** | Checks only `req.matched_market_id.strip() != ""` for `APPROVED_MATCH` / `APPROVED_CANDIDATE` | **Data Risk:** Does NOT check that `matched_market_id` exists in `candidate_market_ids_json` or in `agropulse_market.db`, nor block overwriting an already-verified peer cleanly without conflict handling. |
| **Outcome Granularity** | `ReviewResolutionRequest` restricts status to `APPROVED_MATCH`, `APPROVED_CANDIDATE`, `REJECTED`, `DEFERRED`; UI exposes only Approve/Reject | Cannot distinguish `CONFIRMED_DISTINCT` vs `CONFIRMED_DUPLICATE` vs `NEEDS_MORE_EVIDENCE` vs `GEOMETRY_RECHECK` vs `SOURCE_CONFLICT` vs `UNRESOLVED`. |
| **Review Reason & Notes** | UI hardcodes `notes: "Admin confirmed review action: ..."` (`GeoEnrichmentAdminCard.tsx:218`) | Reviewer rationale is not collected in the UI; cannot audit why a human picked candidate A over B. |
| **Identity Comparison** | Queue card displays only `candidate_market_ids` `<option>` strings (IDs only) | Missing candidate market names, LGD districts/states, observation counts, existing coordinates, and Bhuvan feature properties needed for informed comparison. |
| **Geometry Inspection** | Displays only text badge (`DUPLICATE_COORDS_OR_SAME_GEOMETRY` / `OUTSIDE_STORED_DISTRICT_POLYGON`) | No coordinate map overlay, stored district polygon WKT/GeoJSON check, Haversine delta to polygon centroid, or sibling collision list. |
| **Audit History & Rollback** | `audit_logs` records `GEO_IDENTITY_REVIEW_RESOLVE`; `geo_enrichment_batches` has rollback | **Rollback Gap:** Rejecting, deferring, or marking `CONFIRMED_DUPLICATE` creates no batch pre-image and no `market_identity_review_resolutions` history table, so decisions cannot be undone atomically or inspected as a per-item timeline. |
| **Country / Admin Assumption** | `resolve_review_item()` hardcodes `country_iso2="IN"` inside `EnrichmentRowInput` | Safe for current Indian Bhuvan backlog (`100% IN`), but brittle for future international sources. |

---

## 4. Platform Module Progress & `P2.x` / `P3.x` Readiness (`Phase 5`)

Inspecting `frontend/src/App.tsx`, `frontend/src/config/navigation.ts`, and `frontend/src/components/layout/AppShell.tsx` establishes the true completion breakdown across all 12 approved modules:

| Module Pillar | Route | Observed Code State | Honest Readiness | Key Gaps / Blockers |
| :--- | :--- | :--- | :---: | :--- |
| **01 Dashboard / Workspace** | `/dashboard`, `/workspace` | Live customizable dashboard + saved crops/markets/activity | **85%** | Lacks Ref 01/06 farm crop-imagery cards, weather hero integration, and empty onboarding guide |
| **02 Market Intelligence** | `/markets` | **`/markets` routes to `PlannedModulePage (P1.1)`** with link to `/dashboard?tab=market`; `/forecasts` (`100%`) is separate | **55%** | Dedicated `/markets` route still shows planned placeholder despite working `MarketCharts` & `BenchmarkReferenceCards` on `/dashboard` |
| **03 Market Comparison** | `/markets/compare` | Implemented cross-mandi spread analysis & Haversine comparison | **85%** | Mobile swipeable comparison card UX + multi-mandi overlay chart needed for Ref 02 parity |
| **04 Marketplace Prep** | `/marketplace` | Implemented RBAC-gated CRUD lots, dispatches, buyer offers, logistics & warehouse plans | **80%** | Needs Ref 04 visual crop cards, mobile buyer/seller flow sheets, and bottom-sheet UX |
| **05 Weather & Climate** | `/weather` | Routes to `PlannedModulePage (P2.1)` linking `/dashboard?tab=weather`; backend weather history & 7d forecast live | **60%** | Dedicated route UI migration (`P2.1`) + deterministic Spray/Irrigation rules missing |
| **06 Farm Economics** | `/farm-economics` | Implemented unit-safe cost/revenue/break-even scenarios | **85%** | Needs Ref 02 KPI/expense donut parity on desktop & mobile expandable economics |
| **07 Crop & Soil Intel** | `/crop-soil` | **`PlannedModulePage (P2.3)`**; `/dashboard?tab=ai-health` holds byte-hash heuristic scanner disclaimer | **15%** | No Soil Health Card N/P/K/pH engine, no validated CV pathology model, no parcel polygon table (`P2.x`) |
| **08 Rural Services & Kisan** | `/services` | **`PlannedModulePage (P3.3)`** | **5%** | Needs verified licensing for WDRA/input dealers/labs, KCC `1800-180-1551`, PMFBY rules (`P3.x`) |
| **09 AI Strategy Assistant** | `/assistant` | **`PlannedModulePage (P3.1)`** linking `/dashboard?tab=tutor`; Groq/Gemini chat live | **50%** | Standalone page + 4-part epistemic cards (`Data / Calculated / AI Explains / Gaps`) missing; voice requires STT/TTS clearance |
| **10 Global Explorer** | `/explorer` | Implemented (`297` verified points, `252` countries, LGD navigator, source freshness, `11` QA screenshots) | **90%** | Interactive review-queue inspection belongs in P1.9 workspace; mobile bottom sheet filter refinements pending Phase 2 |
| **11 Data Lab & Admin** | `/admin` | Implemented RBAC-gated admin shell with CSV/ML pipeline & `GeoEnrichmentAdminCard` | **65%** | Requires P1.9 dedicated identity-resolution split view, Ref 05 radial quality gauges & audit feed |

---

## 5. Prioritized Execution Roadmap & Test Strategy

1. **P1.9 Stage 0 (Current — Done here):** Read-only readiness audit, resolution policy, API gap matrix, Figma Page 14 + Six-Reference architectural plan. *(Stop & await approval)*
2. **P1.9 Implementation + Figma Page 14:** `agropulse_app.db` `v7` migration (audit history, assignment, transactional resolution, rollback), extended `/geo/reconciliation/*` endpoints, full Desktop + Mobile Reviewer Workspace, and Figma Page 14 (`14 — P1.9 Human Identity Resolution`).
3. **Phase 2 — Platform-Wide Visual Reference Redesign (`01–06` Refs):** Unify Desktop (`1440px`/`1024px`), Responsive Mobile Web (`390px`/`320px`), and Mobile App-Style Web Shell across `/dashboard`, `/markets`, `/markets/compare`, `/marketplace`, `/weather`, `/farm-economics`, `/assistant`, `/explorer`, and `/admin` — migrating `/markets` (`P1.1`), `/weather` (`P2.1`), and `/assistant` (`P3.1`) off `PlannedModulePage` with zero fabricated metrics.
4. **P2.x — Crop & Soil Intelligence (`P2.3`):** Soil Health Card calculator, IPM safety library, parcel inputs, honest regional availability disclosures.
5. **P3.x — Rural Services & Kisan Suvidha (`P3.3`):** Offline KCC helpline, PMFBY calculator, and licensed government directory integrations.
6. **Final Platform QA:** Full end-to-end automated (`unittest`, `node --test`, `tsc`, `eslint`, `vite build`, `npm audit`), DB integrity/SHA-256 verification, RBAC boundary audit, and live Chrome screenshots across all 3 experiences in Light & Dark modes.

---

## 6. Top Risks & Unresolved Questions
1. **Twin Coordinate Ambiguity (`362` items / `787` canonical IDs):** Many Bhuvan points share names with both an APMC yard and a sub-yard in AGMARKNET (`e.g. Babra` vs `Babra APMC`); approving one without confirming distinct facility vs alias could misattribute price observations.
2. **District Boundary Vintage Splits (`27 OUTSIDE_STORED_DISTRICT_POLYGON` items):** Post-2016 state reorganizations mean some valid mandis fall outside older LGD district geometries; must be investigated visually rather than bypassed.
3. **App Shell Route Debt (`/markets`, `/weather`, `/assistant`):** Keeping live working tabs locked behind `PlannedModulePage` on standalone routes creates cognitive fragmentation against the 6 visual references; Phase 2 should promote those standalone routes cleanly.
4. **Voice & Regional Languages (`P3.x`):** External STT/TTS (e.g., Bhashini) keys and latency budgets remain unverified; Indic text UI should precede unverified voice API claims.
5. **Unresolved Decisions for Approval:**
   - Confirm migrating existing `ReviewResolutionRequest` statuses (`APPROVED_MATCH` / `APPROVED_CANDIDATE` / `REJECTED` / `DEFERRED`) cleanly to the 6 P1.9 outcomes (`CONFIRMED_DISTINCT`, `CONFIRMED_DUPLICATE`, `NEEDS_MORE_EVIDENCE`, `GEOMETRY_RECHECK`, `SOURCE_CONFLICT`, `UNRESOLVED`) with backward compatibility.
   - Confirm whether `PERMISSION.ADMIN_INGEST_SOURCE` remains solely `PLATFORM_ADMIN` for P1.9 or introduces a scoped `DATA_REVIEWER` role later.
