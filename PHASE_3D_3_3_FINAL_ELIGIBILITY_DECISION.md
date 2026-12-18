# AgroPulse-AI — Phase 3D.3: Dual-Gate Eligibility Framework & Final Decision

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Base Commit:** `f7b273b786c4b18cbf025cb0f80e07129f16c37e` (`main`)

```text
RIGHTS_CLASSIFICATION_REVIEW = PRELIMINARY_REFINEMENT_COMPLETE
FAOSTAT_LEGAL_APPROVAL       = NOT_GRANTED
FAOSTAT_INGESTION_STATUS     = BLOCKED_PENDING_CLEARANCE
```

---

## 1. Independent Dual-Gate Decision Model & 12-Attribute Record Evaluation

Every FAOSTAT operation requires satisfying **two independent, non-overridable gates**:

`APPROVED_EXECUTION = DATASET_GATE(dataset_code, intended_use) AND RECORD_GATE(record_evidence_12, intended_use)`

### Mandatory 12-Attribute Evidence-Based Record Model
Each record MUST be evaluated on documented evidence across all `12` attributes (`never fabricating missing values`):
1. `dataset_code` | 2. `item_and_element_identifiers` | 3. `statistical_flag` | 4. `source_organization` | 5. `source_provenance` | 6. `dataset_license` | 7. `third_party_license` | 8. `attribution_requirements` | 9. `redistribution_permissions` | 10. `intended_use` | 11. `evidence_url` | 12. `verification_date`.

Outputs MUST keep **five status axes strictly distinct**: `STATISTICAL_FLAG_STATUS`, `PROVENANCE_STATUS`, `OWNERSHIP_STATUS`, `LICENSING_STATUS`, and `USE_ELIGIBILITY_STATUS`.

---

## 2. STATISTICAL FLAGS ARE NOT LEGAL RIGHTS DETERMINATIONS

1. **Statistical provenance (`A`, `E`, `I`, `M`, `L`, `X`, `B`, `P`) is NEVER a copyright determination or license grant.**
2. **`Flag = 'X'` Rule:** `Flag = 'X'` alone NEVER triggers `RIGHTS_DENIED` and NEVER proves third-party copyright where `source_organization` is absent (`OWNERSHIP_STATUS = UNKNOWN_OWNERSHIP`, `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING`). Only where external provenance is identified without resolved terms (`RFN`, `RP`, `TCLI`) does `THIRD_PARTY_RIGHTS_UNVERIFIED` apply.
3. **Non-Promotion & Non-Uniformity:** `Flag = 'A'` or `'E'` NEVER overrides an unresolved dataset gate, and one record's verified license never automatically extends to other rows in the same dataset.

### Illustrative Scenarios *(Synthetic Examples — Not Real Observations)*
- **`Flag X` with unknown ownership:** Blank `Note` / `'Unofficial figure'` with zero named owner -> `OWNERSHIP_STATUS = UNKNOWN_OWNERSHIP`, `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING` (not `RIGHTS_DENIED`, still blocked from ingestion).
- **`Flag X` with confirmed third-party ownership:** Explicit named external organization (`Eurostat`, etc.) -> `OWNERSHIP_STATUS = CONFIRMED_THIRD_PARTY_OWNER`; governed by documented third-party license terms or held at `THIRD_PARTY_RIGHTS_UNVERIFIED` / `MANUAL_REVIEW_REQUIRED` until verified.
- **`Flag A` with unresolved dataset licensing:** Official flag `'A'` inside a `LICENSE_REVIEW_PENDING` dataset -> `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING` (`DATASET_GATE` vetoes ingestion).
- **`Flag E` with confirmed dataset and record authorization (hypothetical future unlocked run):** Dataset in `ELIGIBLE_FOR_APPROVED_INTERNAL_USE` AND record explicitly `RIGHTS_VERIFIED_FOR_INTERNAL_USE` -> approved ONLY for isolated non-commercial internal storage (never commercial/public use).
- **Missing provenance:** Missing `source_organization` or `evidence_url` -> kept strictly unresolved (`UNKNOWN_OWNERSHIP`, `LICENSE_REVIEW_PENDING`); never fabricated.
- **Expired or revoked authorization:** Policy hash change (`COMP-13`) or rightsholder revocation -> immediate transition to `RIGHTS_EXPIRED_OR_REVOKED` + `COMPLIANCE_HALT`.

---

## 3. Canonical Seven-State Outcomes & Transition Requirements

| Outcome State | Assignment Trigger | Required Transition Preconditions | Current Production Posture |
|---|---|---|---|
| **`ELIGIBLE_FOR_REVIEW`** | Official dataset metadata (`datasets_E.json`) verified (`HTTP 200`), zero compliance halts. | Moves onward ONLY after full CSV/schema & rights audit classifies third-party dependencies. | Read-only audit ONLY. |
| **`ELIGIBLE_FOR_APPROVED_INTERNAL_USE`** | **Future locked internal target** (`DATASET_GATE AND RECORD_GATE` pass for internal non-`X` R&D). | Requires ALL 7 prerequisites: documented legal/governance approval, Section 1 boundary resolution (`FAO-Q1`/`Q2` where applicable), formal retention schedule, transient `Flag = 'X'` filtering, verified 13-stage cleanup-before-commit, primary+fallback incident stores, and table isolation. | Held by **`0` datasets** today. |
| **`LICENSE_REVIEW_PENDING`** | Default baseline for `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB` AND for unknown-ownership `Flag = 'X'` records. | Requires documented governance + legal/FAO clarification (plus CSV inspection for unparsed domains) to unlock or move to `RIGHTS_DENIED`. | Fail closed (`0` ingestion). |
| **`THIRD_PARTY_RIGHTS_UNVERIFIED`** | Records/datasets where external provenance is identified (`RFN`, `RP`, `RFB`, `TCLI`) or suspected (`RFB`) without cleared downstream terms. | Clears ONLY upon written owner verification covering exact `intended_use`; otherwise transitions permanently to `RIGHTS_DENIED`. | Fail closed (`MANUAL_REVIEW_REQUIRED`). |
| **`RIGHTS_DENIED`** | Verified prohibition/exclusion (`CP`, `TCL` dataset blocks; confirmed rightsholder refusal; Section 1/2 violations). | Permanent exclusion (`BLOCKED`); cannot be overridden by `--force` flags or quality flags. | Permanently blocked. |
| **`RIGHTS_EXPIRED_OR_REVOKED`** | License terms drift (`policy_version_hash` change), term expiration, or FAO Sec. 5 withdrawal/modification notice. | Immediately freezes affected dataset & purges ephemeral tasks; requires complete re-clearance from `LICENSE_REVIEW_PENDING`. | Fail closed (`0` downloads). |
| **`COMPLIANCE_HALT`** | Ephemeral cleanup failure, torn/corrupt/conflicting JSONL (`CORRUPT_FALLBACK_RECORD_DETECTED`, `INCIDENT_RECONCILIATION_CONFLICT`), `INCIDENT_PERSISTENCE_FAILURE`, or crash-recovery ambiguity. | Requires orphan sweep verification, primary+fallback incident reconciliation, and explicit operator resolution/acknowledgement. | Globally frozen until resolved. |

---

## 4. Baseline Classifications Preserved (`13` Datasets, `0` Ingestion Permitted)
- **`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`:** `LICENSE_REVIEW_PENDING` (`commercial/redistribution = BLOCKED`; `QCL: 111,118`, `PP: 4,649`, `RL: 9,289` `Flag='X'` held unresolved without fabricating denial or ownership).
- **`RFN`, `RP`, `RFB`, `TCLI`:** `MANUAL_REVIEW_REQUIRED` (`RFN: 22,699`, `RP: 7,333` `Flag='X'` with identified Eurostat/external organization provenance awaiting clearance).
- **`CP`, `TCL`:** `BLOCKED` (out-of-scope multi-agency / `17.14M`-row trade restrictions).
