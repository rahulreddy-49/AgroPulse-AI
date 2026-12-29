# AgroPulse-AI — P1.9 Human Market Identity Resolution Policy

**Date:** 2026-12-29  
**Applies To:** `market_identity_review_queue` (`491` `PENDING` items -> `973` referenced canonical markets)  
**Design Invariant:** **Trust over coverage speed.** Never automatically merge canonical markets, never delete rows in `agricultural_markets`, and never invent or silently downgrade `VERIFIED` coordinates.

---

## 1. Non-Negotiable Safety Rules

1. **Zero Destructive Mutation of `agropulse_market.db`:** Canonical rows (`agricultural_markets`), historical observations (`market_observations`), and boundaries remain strictly read-only. Duplicate or alias conclusions live strictly in `agropulse_app.db` (`v7`).
2. **No Auto-Merging by Coordinate or String Proximity:** Sharing Bhuvan coordinates (`102 DUPLICATE_COORDS_OR_SAME_GEOMETRY` items) or sharing normalized market names (`362 AMBIGUOUS_TWIN` items) never triggers automatic equivalence or batch coordinate assignment.
3. **Zero Silent Downgrades or Overwrites:** An existing `VERIFIED` record in `market_coordinate_verifications` cannot be overwritten by a review resolution unless explicitly flagged and resolved via `SOURCE_CONFLICT` with higher-precedence evidence and pre-image snapshot archival.
4. **Honest Backlog Preservation:** Unresolved or insufficient-evidence items (`NEEDS_MORE_EVIDENCE`, `GEOMETRY_RECHECK`, `SOURCE_CONFLICT`, `UNRESOLVED`) MUST remain clearly reported as unresolved backlog — never hidden or counted as verified coverage.
5. **Mandatory Rationale & Explicit Confirmation:** Every resolution call requires a non-empty, sanitized `resolution_note` (min `10` chars, CSV-formula-injection safe) and explicit human confirmation in the UI (`ConfirmDialog` / Mobile confirmation sheet).
6. **Atomic Transaction + Pre-Image Rollback:** Review resolution and any resulting coordinate verification batch update MUST execute inside a single serialized database transaction lock with a pre-image row saved in `market_identity_review_resolutions`.

---

## 2. Explicit P1.9 Review Outcomes & Evidence Matrix

The legacy 4-value status set (`APPROVED_MATCH`, `APPROVED_CANDIDATE`, `REJECTED`, `DEFERRED`) expands into **6 explicit semantic outcomes** mapped cleanly as follows:

| P1.9 Outcome | Required Target Selection | Mandatory Evidence Before Submission | Side Effects on `agropulse_app.db` | Rollback Support |
| :--- | :--- | :--- | :--- | :--- |
| **`CONFIRMED_DISTINCT`** | Single validated `matched_market_id` from `candidate_market_ids` (or verified canonical lookup) | External Bhuvan facility confirms a **distinct physical mandi yard** matching the chosen canonical market name/district, **passes stored LGD district polygon containment** (or documented verified boundary check), and **does not duplicate** an already-verified coordinate without explanation. | Atomically records `market_identity_review_resolutions`, marks queue item `CONFIRMED_DISTINCT`, and (when `apply_coordinates=true` + WGS84 valid + geometry valid) stages + approves a `VERIFIED` (`market_point`) coordinate batch preserving pre-image. | Full atomic rollback restores prior queue row **and** rolls back linked enrichment batch (`market_coordinate_verifications` restored to pre-image). |
| **`CONFIRMED_DUPLICATE`** | Primary surviving `matched_market_id` + explicit secondary duplicate/alias ID(s) listed in structured metadata | Evidence confirms the Bhuvan/AGMARKNET candidates refer to the **same physical APMC/sub-yard alias** (e.g., `"Babra"` and `"Babra APMC"` in the same taluk), OR multiple Bhuvan points collapse onto one identical market. | Records explicit duplicate/alias link in `market_identity_review_resolutions` (`metadata_json`) without deleting either canonical row in `agropulse_market.db`. Coordinate assignment stays **withheld** unless a separate single-point verification is explicitly approved. | Full rollback restores queue item to `PENDING` and clears duplicate-resolution status cleanly. |
| **`NEEDS_MORE_EVIDENCE`** | Optional tentative candidate ID(s); `matched_market_id` remains unset/advisory | Twin ambiguity or district/market name divergence cannot be safely settled from current Bhuvan `mandis.gpkg`, LGD polygons, or AGMARKNET strings alone. Requires external field verification or official state committee confirmation. | Marks queue item `NEEDS_MORE_EVIDENCE` (counted under open unresolved backlog, never counted as resolved verification). Records reviewer note & requested evidence checklist. | Re-openable / rollbackable to `PENDING` cleanly. |
| **`GEOMETRY_RECHECK`** | Candidate ID(s) preserved | Point lies outside the stored LGD district boundary (`27` cases, e.g., post-2016 district split) OR shares identical coordinates (`102` cases) and needs polygon vintage audit or spatial re-validation before coordinates can be trusted. | Marks item `GEOMETRY_RECHECK`; **blocks** coordinate pin promotion (`PIN_ELIGIBLE` strictly withheld). Appears in Geometry Investigation queue. | Restorable to `PENDING` or promoted later once polygon/coordinate check succeeds. |
| **`SOURCE_CONFLICT`** | Conflicting `matched_market_id` + conflicting source ID/reference | External coordinate contradicts an already-verified coordinate (`> 5 km` or different district), or two trusted sources disagree materially on location/identity. | Marks item `SOURCE_CONFLICT`, preserves existing `VERIFIED` point untouched (zero downgrade), and flags market in `CONFLICTED` / escalation audit view. | Restorable cleanly via pre-image history. |
| **`UNRESOLVED`** | Preserved `candidate_market_ids` | Item cannot be matched or disambiguated after reasonable review (e.g., discontinued market or unmapped legacy name). Explicitly retained as unmapped. | Marks item `UNRESOLVED`; removes from active `"PENDING"` triage filter while keeping it visible in `"Unresolved / Archived Backlog"` telemetry so total coverage metrics stay honest. | Restorable to `PENDING` via one-click audit rollback. |

### Backward Compatibility with P1.7 Legacy Statuses
For API compatibility with existing P1.7 integration tests (`test_p17_market_acquisition.py` / `test_p18_expanded_coverage.py`):
- `"APPROVED_MATCH"` normalizes/maps cleanly alongside `"CONFIRMED_DISTINCT"` (or accepted as legacy alias with optional `legacy_mode` flag in `v7` response while writing explicit audit attribution).
- `"APPROVED_CANDIDATE"` maps to `"NEEDS_MORE_EVIDENCE"` with candidate flag preserved (`CANDIDATE` coordinate tier never promoted to `VERIFIED` pin).
- `"REJECTED"` maps cleanly to `"GEOMETRY_RECHECK"` or `"UNRESOLVED"` depending on `match_classification`, and `"DEFERRED"` maps to `"NEEDS_MORE_EVIDENCE"`.

---

## 3. Target Market Validation Rules (`Server-Side Guardrails`)

Before committing any resolution:
1. **Existence Check:** If `matched_market_id` is supplied, query `agropulse_market.db` (`agricultural_markets`) to verify the market exists (`HTTP 422` if non-existent).
2. **Candidate Containment Check:** For `CONFIRMED_DISTINCT` / `CONFIRMED_DUPLICATE` on `AMBIGUOUS_TWIN`, `matched_market_id` MUST belong to `candidate_market_ids_json` unless an explicit `allow_manual_candidate_override=true` flag + extended rationale is provided and logged.
3. **Geometry Gate for `CONFIRMED_DISTINCT`:** A `GEOMETRY_REJECTED` queue row (`129` items) **cannot** become `VERIFIED` `market_point` unless server-side `point_in_geometry()` passes against stored district/state boundaries OR an explicit polygon-vintage override reason is documented by `PLATFORM_ADMIN` and recorded in `audit_logs`.
4. **Conflict Shield:** If `matched_market_id` already has a `VERIFIED` row in `market_coordinate_verifications` within `<= 50 m`, return idempotent preservation notice; if `> 5 km`, block automatic overwrite and require explicit `SOURCE_CONFLICT` adjudication.

---

## 4. Authorization, Confirmation & Audit Logging Policy

- **Role Boundary:** Only `Permission.ADMIN_INGEST_SOURCE` (`PLATFORM_ADMIN`) can mutate queue status, assign reviewers, confirm resolutions, or execute rollbacks. Farmers, Traders, FPOs, Advisors, and Researchers receive `HTTP 403` + `PERMISSION_DENIED` audit logging if calling admin endpoints directly, and admin panels stay hidden in navigation (`AppShell.tsx`).
- **Audit Log Events (`audit_logs`):**
  - `GEO_IDENTITY_REVIEW_ASSIGN` — Reviewer assignment/unassignment.
  - `GEO_IDENTITY_REVIEW_RESOLVE` — Outcome, target ID, reason, optional linked batch ID, correlation ID.
  - `GEO_IDENTITY_REVIEW_ROLLBACK` — Pre-image restoration ID, actor, rationale.
- **No Fabrication Rule:** Resolution rates, backlog totals, and reviewer counts in analytics (`GET /geo/markets/analytics`) MUST query live `market_identity_review_queue` and `market_identity_review_resolutions` counts directly (`UNRESOLVED` + `NEEDS_MORE_EVIDENCE` + `GEOMETRY_RECHECK` + `SOURCE_CONFLICT` remain clearly distinguishable from `CONFIRMED_DISTINCT`).
