# AgroPulse-AI — Phase 3D.3: Dual-Gate Eligibility Framework & Final Decision

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Base Commit:** `76e4fb801ca473addf160f400884bd122cc2c6e2` (`main`)

```text
LEGAL_REVIEW_STATUS      = PRELIMINARY_REVIEW_COMPLETE
FAOSTAT_LEGAL_APPROVAL   = NOT_GRANTED
FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE
```

---

## 1. Non-Overridable Dual-Gate Decision Model

Every future FAOSTAT dataset ingestion, internal retention, UI display, ML feature extraction, or export MUST satisfy **both independent gates simultaneously**:

`effective_authorization = dataset_gate(dataset_code, intended_use) AND record_gate(flag, source_org, note, record_rights, intended_use)`

### Core Non-Inference Invariants
1. **No Dataset Promotion from Record Flags:** A dataset MUST NEVER enter `ELIGIBLE_FOR_APPROVED_INTERNAL_USE` merely because individual records carry `Flag = 'A'` or `Flag = 'E'`.
2. **No Record Promotion from Dataset License:** A record carrying `Flag = 'X'` (or missing documented clearance) MUST NEVER become eligible merely because the parent dataset carries CC BY 4.0 wording.
3. **No Auto-Authorization of Statistical Quality Flags:** `Flag = 'A'` (*Official figure*), `'E'` (*Estimated*), `'I'` (*Imputed*), `'B'`, or `'P'` denote **statistical provenance ONLY** — NEVER legal permission grants.
4. **No Inferred Rights from Distribution Format or URL Accessibility:** Identical `.zip` / Normalized CSV bulk formatting across `69` `datasets_E.json` datasets (`0` dataset-level license override keys) confers ZERO license equivalence.

---

## 2. Canonical Seven-State Eligibility Outcomes & Transition Rules

| Outcome State | Meaning & Scope | Required Preconditions Before Entering / Leaving State | Permitted Operations Currently |
|---|---|---|---|
| **`ELIGIBLE_FOR_REVIEW`** | Dataset/metadata has passed initial URL/catalogue identification and awaits structured legal/technical provenance review. | Requires HTTP 200 verification, schema audit (`datasets_E.json` + CSV inspection if authorized), and zero active compliance halts. | Read-only discovery/audit ONLY; **zero** production ingestion. |
| **`ELIGIBLE_FOR_APPROVED_INTERNAL_USE`** | **Locked future target state** allowing isolated, non-`X` internal R&D / private backend storage ONLY (never grants commercial, public display, ML monetization, or redistribution rights). | **ALL 7 prerequisites required:** (1) written legal/governance approval; (2) verified commercial-boundary decision (`FAO-Q1`/`FAO-Q2` where platform is commercial); (3) formal retention schedule replacing `RETENTION_POLICY_PENDING`; (4) verified transient `Flag = 'X'` stripping; (5) verified 13-stage cleanup-before-commit mechanism; (6) primary+fallback incident stores operational; (7) domain isolation from `market_observations`/external feeds. | Currently held by **`0` datasets** (`NOT_GRANTED`). |
| **`LICENSE_REVIEW_PENDING`** | Baseline unresolved governance/legal clarification state (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`). | Transitions to `ELIGIBLE_FOR_APPROVED_INTERNAL_USE` ONLY upon satisfying all 7 prerequisites above; transitions to `RIGHTS_DENIED` or `COMPLIANCE_HALT` on adverse legal response or policy violation. | **Zero** production ingestion; fail closed. |
| **`THIRD_PARTY_RIGHTS_UNVERIFIED`** | Applies globally to every `Flag = 'X'` record across all datasets AND datasets heavily compiled from third-party institutions (`RFN`, `RP`, `RFB`, `TCLI` carry `MANUAL_REVIEW_REQUIRED` at dataset level; `CP`, `TCL` remain `BLOCKED`). | May leave ONLY if original third-party owner issues explicit written verification covering the exact `intended_use`; otherwise transitions permanently to `RIGHTS_DENIED`. | **Zero** value storage, **zero** display, **zero** ML use, **zero** export. |
| **`RIGHTS_DENIED`** | Explicit legal/contractual exclusion or out-of-scope rejection (`CP`, `TCL` blocked at dataset level; unconsented `Flag = 'X'` values; denied external series). | Cannot be overridden by CLI `--force` flags or dataset-level permissions. | Permanently blocked. |
| **`RIGHTS_EXPIRED_OR_REVOKED`** | Triggered automatically if a previously granted FAO/third-party authorization expires, terms change (`policy_version_hash` drift per `COMP-13`), or FAO modifies/discontinues terms under DB Terms Sec. 5. | Immediately blocks new downloads & invalidates downstream caches until full re-review returns dataset to an approved state or `RIGHTS_DENIED`. | Fails closed (`0` downloads, watermarks frozen). |
| **`COMPLIANCE_HALT`** | Emergency fail-closed lock activated on ephemeral cleanup failure, torn/corrupt/conflicting JSONL (`CORRUPT_FALLBACK_RECORD_DETECTED`, `INCIDENT_RECONCILIATION_CONFLICT`), `INCIDENT_PERSISTENCE_FAILURE`, or startup-default ambiguous crash recovery (`PHASE_3D_3_2_7`). | Requires full startup reconciliation, verified orphan purge, and documented operator resolution + acknowledgement (`resolution_status = RESOLVED`). | Fails closed globally for affected dataset (`0` downloads, `0` DB writes, `0` watermarks). |

---

## 3. Final Phase 3D.3 Clearance Decision Summary

1. **Zero Current Legal Approval:** **No FAOSTAT dataset is cleared for production ingestion, database persistence, UI display, ML training, paid SaaS integration, or redistribution at this time.**
2. **Baseline Classifications Preserved (`13` Datasets):**
   - `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB` -> **`LICENSE_REVIEW_PENDING`** (all commercial/redistribution gates **`BLOCKED`**)
   - `RFN`, `RP`, `RFB`, `TCLI` -> **`MANUAL_REVIEW_REQUIRED`** (external org/Eurostat/UNSD third-party risk)
   - `CP`, `TCL` -> **`BLOCKED`** (prohibited out-of-scope & multi-agency third-party terms)
3. **Preserved `Flag = 'X'` Record Ban:** Verified `Flag = 'X'` subsets (`QCL: 111,118`, `PP: 4,649`, `RL: 9,289`, `RFN: 22,699`, `RP: 7,333`) remain permanently classified **`THIRD_PARTY_RIGHTS_UNVERIFIED`** / **`RIGHTS_DENIED`** for numerical storage, display, or redistribution.
4. **Immediate Next Prerequisite Before Any Code or Ingestion:** Rahul / legal counsel should dispatch [PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md](./PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md) (`FAO-Q1`–`FAO-Q7`), ratify a formal retention policy replacing `RETENTION_POLICY_PENDING`, and implement the hardened Phase 3D.3.2.6/3.2.7 compliance controls (`COMP-01`–`15`, `INC-01`–`17`, `MEM-01`–`10`) **before** any FAOSTAT ingestion is enabled.
