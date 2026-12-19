# Permission Evidence Requirements & Governance Criteria (Phase 3D.3.4 / Refined 3D.4.1)

**Document Status:** `GOVERNANCE_POLICY_READY_FOR_MANUAL_REVIEW`
**Legal Approval State:** `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED` | `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Core Principle: Evidence Before Reclassification
No dataset (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`, `RFN`, `RP`, `RFB`, `TCLI`, `CP`, `TCL`) and no record subset inside AgroPulse-AI may move from `LICENSE_REVIEW_PENDING`, `MANUAL_REVIEW_REQUIRED`, or `BLOCKED` to an ingestion-eligible state (`APPROVED_FOR_INGESTION` or `POTENTIALLY_PERMITTED -> AUTHORIZED`) unless written, traceable, dataset-specific documentary evidence satisfies **every criterion below** and passes an independent compliance review.

---

## 2. Mandatory Evidence Requirements (Per Rights Holder & Dataset)

| Requirement ID | Evidence Dimension | Mandatory Proof Required | Invalidation / Rejection Trigger |
| :--- | :--- | :--- | :--- |
| **`EV-1`** | **Authorized Sender & Authentic Source** | Written email response from a verifiable official licensing authority (`copyright@fao.org` / FAO Licence Request portal; `op-copyright@publications.europa.eu`; IFA Secretariat `@fertilizer.org` per Clause `18`; `@un.org`, etc.), executed official licence agreement, or archived authoritative terms text. Note: technical team emails such as `faostat@fao.org` do **not** establish legal-licensing authority unless explicitly confirmed by FAO Legal/Copyright. | Technical dataset support replies without licensing authority, unofficial blogs, unverified sender domains, or verbal claims. |
| **`EV-2`** | **Explicit Dataset / Series Identification** | Confirmation must explicitly reference the target dataset code/title (e.g., `QCL`, `PP`, `RL`) or explicit third-party series/provider scope. **Permissions do NOT transfer across datasets** (`QCL` clearance never clears `PP`, `RL`, `RFN`, or `RP`; Eurostat commercial reuse does not generalize beyond Eurostat-owned material; IFA clearance never covers unrelated fertilizer contributors). | Generic replies lacking dataset identifiers, or cross-applying one provider's clearance to unrelated contributors. |
| **`EV-3`** | **Use-Case Scope Coverage (5 Axes & Commercial Clauses)** | Explicit written reconciliation covering all intended AgroPulse-AI activities (`A`–`O`): (a) private normalized database storage, (b) attributed UI/API display, (c) derived benchmarks, (d) ML training & **external commercial availability of trained models** (explicitly resolving **FAO DB Terms Section 1** `"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services(s)"`, **Web Terms** resale/commercial provisions, and **IFA Clauses `3.6`, `4.1`, and `5.1`** if IFA data is involved), and (e) commercial SaaS/API operation. | Relying on internal/non-commercial permissions (e.g., IFA Clause `3.2`/`3.6` internal AI) when commercial SaaS (`4.1`) or external model/derivative use (`3.6`/`5.1`) is deployed. |
| **`EV-4`** | **Third-Party Provenance & Component Filtering Rules** | Written answer to `FAO-Q3` / `EXT-Q2` showing deterministic separation at record or series level: **FAO DB Terms Section 2** third-party exceptions; **Eurostat** third-party exclusions, non-EU/EFTA/candidate-country filtering, and LI/CH (`1995+`) / AT (`8-digit CN`) declaring-country trade rules; **IFA** contributor isolation. Both `Flag = 'X'` and non-`X` rows undergo provenance checks — never assume `Flag = 'X'` equals copyright ownership or `non-X` equals clearance. | Assuming `HTTP 200` bulk download or `CC BY 4.0` overrides Section 2 third-party exceptions or Eurostat country-origin rules. |
| **`EV-5`** | **Access Prerequisites, Storage, Parsing & Deletion Certification** | Documented proof of any prerequisite **membership or written access authorization** (e.g., IFA Background / Clause `1.1` + `2.1`), written alignment with `FAO-Q5`/`FAO-Q7`, retention limits, confidentiality handling (**IFA Clause `1.1`**), and post-termination deletion + written certification obligations (**IFA Clauses `4.6` & `9.4`**). | Unauthorized access bypassing membership/written consent or lacking certified-deletion controls where required. |
| **`EV-6`** | **Attribution, Disclaimers, Modification Notices & No-Endorsement** | Exact required citation wording: **FAO DB Terms Section 3** (`"FAO. [YYYY]. [Database: Dataset]. [Accessed on DD Month YYYY]. [URL] Licence: CC-BY-4.0."`) + **Section 4** (`No endorsement`); **Eurostat** DOI / datacode link + access date + modification disclosure + non-responsibility disclaimer; **IFA** Clauses `3.2`/`3.4`/`5.3` source citation & logo conditions. | Missing citation fields, missing modification disclosures, or implied institutional endorsement. |
| **`EV-7`** | **Validity Window, IP Ownership & Fee / Revocation Clauses** | Explicit confirmation of validity duration, commercial fee schedules, derivative-work IP allocation (resolving **IFA Clause `5.1`** derivative ownership), and revocation/takedown obligations (`expiry_or_revocation_conditions`). | Undocumented "silent permission" or unassessed derivative-IP / paid-tier constraints. |
| **`EV-8`** | **Tracker Archival & Independent Review** | Complete update to `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` attaching `evidence_document_reference` (email headers/PDF/official URL + archival SHA-256), followed by **independent verification sign-off** (`independent_review_status = VERIFIED_BY_INDEPENDENT_AUDIT`). | Self-approval by ingestion code, developer override flags, or partial evidence updates. |

---

## 3. Non-Sufficient "False Positives" Explicitly Prohibited

The following must **never** be treated as clearance evidence:
1. Public HTTP 200 accessibility of `https://bulks-faostat.fao.org/production/*.zip` or `datasets_E.json`.
2. Generalized `CC BY 4.0` badges when **FAO DB Terms Section 1** (`"promotion of a commercial enterprise..."`), **Section 2** (third-party data), or **Web Terms** introduce commercial, promotional, or third-party constraints.
3. Eurostat commercial reuse permissions extrapolated without removing third-party content, non-EU/EFTA/candidate countries, or LI/CH/AT declaring-country trade series.
4. IFA internal AI training permission (**Clause `3.6`**) treated as permission for commercial SaaS, external model exposure, or non-IFA derivative ownership (**Clauses `4.1`, `5.1`**).
5. Presence or absence of statistical `Flag = 'X'` by itself without upstream contributor and legal-rights mapping.
6. Oral summaries, AI-generated legal interpretations, or unverified web-search snippets.

---

## 4. Dual-Gate Reclassification Protocol (`DATASET_GATE AND RECORD_GATE`)
Even after valid evidence (`EV-1`–`EV-8`) is archived and independently verified:
1. **`DATASET_GATE`:** Must move explicitly from `BLOCKED_PENDING_CLEARANCE` / `LICENSE_REVIEW_PENDING` / `MANUAL_REVIEW_REQUIRED` -> `AUTHORIZED_FOR_SCOPED_USE` (only for the exact authorized datasets and exact approved use cases `A`–`O`).
2. **`RECORD_GATE`:** Every record during future ingestion MUST still evaluate record-level `source_rights_status` (`AUTHORIZED` vs `REQUIRES_DIRECT_CLEARANCE` vs `UNKNOWN` vs `EXCLUDED`) and drop/exclude unauthorized records *in memory before any persistent write*, strictly following `PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`.
