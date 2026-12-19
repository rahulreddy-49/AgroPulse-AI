# Permission Evidence Requirements & Governance Criteria (Phase 3D.3.4)

**Document Status:** `GOVERNANCE_POLICY_READY_FOR_MANUAL_REVIEW`
**Legal Approval State:** `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED` | `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Core Principle: Evidence Before Reclassification
No dataset (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`, `RFN`, `RP`, `RFB`, `TCLI`, `CP`, `TCL`) and no record subset inside AgroPulse-AI may move from `LICENSE_REVIEW_PENDING`, `MANUAL_REVIEW_REQUIRED`, or `BLOCKED` to an ingestion-eligible state (`APPROVED_FOR_INGESTION` or `POTENTIALLY_PERMITTED -> AUTHORIZED`) unless written, traceable, dataset-specific documentary evidence satisfies **every criterion below** and passes an independent compliance review.

---

## 2. Mandatory Evidence Requirements (Per Rights Holder & Dataset)

| Requirement ID | Evidence Dimension | Mandatory Proof Required | Invalidation / Rejection Trigger |
| :--- | :--- | :--- | :--- |
| **`EV-1`** | **Authorized Sender & Authentic Source** | Written email response from a verifiable official domain (`@fao.org`, `@ec.europa.eu` / `@publications.europa.eu`, `@fertilizer.org`, `@un.org`, etc.), executed official licence agreement, or archived snapshot of an authoritative official licence/terms document bearing explicit scope grant. | Unofficial third-party blogs, community forum posts, unverified sender domains, or verbal claims. |
| **`EV-2`** | **Explicit Dataset / Series Identification** | Confirmation must explicitly reference the target FAOSTAT dataset code/title (e.g., `QCL`, `PP`, `RL`) or explicit third-party series/provider scope. **Permissions do NOT transfer across datasets** (`QCL` clearance never clears `PP`, `RL`, `RFN`, or `RP`). | Generic goodwill replies lacking dataset identifiers or misidentifying AgroPulse-AI scope. |
| **`EV-3`** | **Use-Case Scope Coverage (5 Axes)** | Explicit written confirmation (or binding open-licence reconciliation against FAO DB Terms Section 1 & Section 2) covering all intended AgroPulse-AI activities: (a) private normalized database storage (`C`/`D`), (b) attributed UI/API analytics display (`E`/`F`/`G`), (c) derived indicators & benchmarks (`H`/`I`/`J`), (d) supervised ML feature training (`K`/`L`), and (e) commercial SaaS / API operation (`M`/`N`/`O`). | Ambiguous replies confirming only "personal academic use" where commercial/SaaS deployment (`M`/`N`/`O`) or ML training (`K`/`L`) is intended. |
| **`EV-4`** | **Third-Party Provenance & Section 2 Separation** | Written answer to `FAO-Q3` / `EXT-Q2` showing how Section 2 third-party rights can be deterministically separated at record or series level (`source_name`, flag metadata, element/country provenance). Both `Flag = 'X'` and non-`X` records obey independent provenance checks — never assume `Flag = 'X'` equals blanket copyright ownership or `non-X` equals universal clearance. | Assuming `HTTP 200` download capability or FAO `CC BY 4.0` cover page overrides third-party copyright restrictions. |
| **`EV-5`** | **Storage, Parsing & Retention Rules** | Written alignment with `FAO-Q5` & `FAO-Q7`: permission to parse downloaded bulk ZIPs transiently, retain approved normalized relational rows, quarantine/exclude unapproved rows without persistent retention, and enforce deletion/revocation requirements on temporary archives (`*.zip`). | Requiring zero caching/storage where relational ingestion is planned without written storage exemption. |
| **`EV-6`** | **Attribution, Disclaimers & Non-Endorsement** | Exact copyright string, dataset citation format, modification notice (when aligning crop taxonomy or converting units), and `No Endorsement` disclaimer matching Section 3 & Section 4 of FAO DB Terms (and corresponding Eurostat/IFA/UNSD terms). | Missing attribution wording or implied institutional affiliation. |
| **`EV-7`** | **Validity Window & Fee / Revocation Clauses** | Explicit confirmation of perpetual vs time-limited authorization, commercial fee thresholds (if any), and revocation/takedown obligations (`expiry_or_revocation_conditions`). | Undocumented "silent permission" or unassessed paid commercial tier restrictions. |
| **`EV-8`** | **Tracker Archival & Independent Review** | Complete update to `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` attaching `evidence_document_reference` (email headers/PDF/official URL + archival SHA-256), followed by **independent verification sign-off** (`independent_review_status = VERIFIED_BY_INDEPENDENT_AUDIT`). | Self-approval by ingestion code, developer override flags, or partial evidence updates. |

---

## 3. Non-Sufficient "False Positives" Explicitly Prohibited

The following must **never** be treated as clearance evidence:
1. Public HTTP 200 accessibility of `https://bulks-faostat.fao.org/production/*.zip` or `datasets_E.json`.
2. Generalized `CC BY 4.0` badges when additional Statistical Database Terms of Use (`db-terms-of-use/en/`) introduce commercial, resale, attribution, or Section 2 exclusions.
3. Presence or absence of statistical `Flag = 'X'` (`Figure from external organization`) by itself without upstream contributor and legal-rights mapping.
4. Oral summaries, AI-generated legal interpretations, or unverified web-search snippets.
5. Clearance granted solely for non-commercial research when AgroPulse-AI commercial/SaaS deployment is active — if only non-commercial clearance is granted, commercial/SaaS modules (`M`/`N`/`O`) MUST remain gated and disabled.

---

## 4. Dual-Gate Reclassification Protocol (`DATASET_GATE AND RECORD_GATE`)
Even after valid evidence (`EV-1`–`EV-8`) is archived and independently verified:
1. **`DATASET_GATE`:** Must move explicitly from `BLOCKED_PENDING_CLEARANCE` / `LICENSE_REVIEW_PENDING` / `MANUAL_REVIEW_REQUIRED` -> `AUTHORIZED_FOR_SCOPED_USE` (only for the exact authorized datasets and exact approved use cases `A`–`O`).
2. **`RECORD_GATE`:** Every record during future ingestion MUST still evaluate record-level `source_rights_status` (`AUTHORIZED` vs `REQUIRES_DIRECT_CLEARANCE` vs `UNKNOWN` vs `EXCLUDED`) and drop/exclude unauthorized records *in memory before any persistent write*, strictly following `PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`.
