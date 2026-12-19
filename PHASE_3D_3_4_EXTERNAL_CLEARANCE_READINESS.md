# External Clearance Readiness Assessment & Unblock Sequence (Phase 3D.3.4 / Refined 3D.4.1)

**Document Status:** `READY_FOR_MANUAL_REVIEW`
**Current System Gate:** `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED` | `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`
**Sent External Outreach Count:** `0` (`EXTERNAL_MESSAGES_SENT = 0`)

---

## 1. Current Dataset & Rights-Holder Readiness Matrix

All 13 Phase 3D.3 dataset classifications and verified `Flag = 'X'` baselines remain **100% unchanged**:

| Priority Tier | Datasets | Existing Classification | Verified `Flag = 'X'` Count | Required External Clearances | Contact Readiness Status | Remaining Technical / Legal Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Core Crop/Price/Land)** | `QCL`, `PP`, `RL` | `LICENSE_REVIEW_PENDING` | `QCL: 111,118`; `PP: 4,649`; `RL: 9,289` | FAO Legal/Copyright (`copyright@fao.org` / Licence Request Form; `faostat@fao.org` secondary technical only for `FAO-TECH-1`) covering `FAO-Q1`–`FAO-Q7` | `VERIFIED_OFFICIAL_CONTACT` | Written FAO reply required on DB Terms Section 1 (`"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services(s)"`) vs `CC BY 4.0` / Web Terms (`FAO-Q1`/`Q2`), Section 2 third-party mapping (`FAO-Q3`), storage/API boundaries (`FAO-Q5`–`Q7`). |
| **Tier 2 (Macro Agricultural Context)** | `FBS`, `QI`, `QV`, `ESB` | `LICENSE_REVIEW_PENDING` | `UNMEASURED_METADATA_ONLY` | FAO Legal/Copyright (`copyright@fao.org` / Licence Request Form) covering `FAO-Q1`–`FAO-Q7` + per-dataset `HEAD`/schema verification | `VERIFIED_OFFICIAL_CONTACT` | Same FAO written answers + post-clearance authorized inspection of third-party contributor coverage inside each bulk archive. |
| **Tier 3A (Agri-Input External Mix)** | `RP`, `RFN`, `RFB` | `MANUAL_REVIEW_REQUIRED` | `RFN: 22,699`; `RP: 7,333`; `RFB: UNMEASURED_METADATA_ONLY` | FAO (`FAO-Q3` contributor breakdown) + **Eurostat** (scoped strictly to Eurostat-owned series after country-origin/trade filters) + **IFA** (only for IFA-origin data; Clauses `1.1`, `3.6`, `4.1`, `5.1`, `9.4`) + non-IFA national contributors | `VERIFIED_OFFICIAL_CONTACT` (FAO, Eurostat, IFA); `CONTACT_DETAILS_UNVERIFIED` (non-IFA national contributors) | Must verify IFA Membership/written authorization prerequisite & Clauses `3.6`/`4.1`/`5.1` (`statistics@fertilizer.org`, `ifa@fertilizer.org`); enforce Eurostat non-EU/EFTA & LI/CH/AT exclusions (`op-copyright@publications.europa.eu`); identify non-IFA sources via `FAO-Q3`. |
| **Tier 3B (Trade Indicators)** | `TCLI` | `MANUAL_REVIEW_REQUIRED` | `UNMEASURED_METADATA_ONLY` | FAO (`FAO-Q3`) + **UNSD / UN Comtrade** + **Eurostat** (only for Eurostat-derived EU series) | `CONTACT_DETAILS_UNVERIFIED (DIRECT_EMAIL)` for UNSD/Comtrade (web portals verified `HTTP 200`); `VERIFIED_OFFICIAL_CONTACT` for FAO & Eurostat | Obtain direct UNSD/UN Comtrade licensing contact via `comtrade.un.org/en/license-agreement` / `un.org/en/contact-us-0`, then request commercial/ML clearance. |
| **Tier 4 (Blocked / Deferred)** | `CP`, `TCL` | `BLOCKED` | `UNMEASURED_METADATA_ONLY` | `CP`: FAO + **IMF** + **OECD**; `TCL`: FAO + **UNSD / UN Comtrade** | `CONTACT_DETAILS_UNVERIFIED` (IMF `HTTP 403`; OECD `HTTP 403`; UNSD direct email unverified) | **Explicitly deferred & excluded** from initial ingestion roadmap; remain `BLOCKED` permanently unless scope later expands and full rights are obtained. |

---

## 2. Step-by-Step External Unblock Sequence

1. **Manual Review of Polished Outreach Package (Human Gate):**
   Rahul reviews `PHASE_3D_3_4_FAO_CLARIFICATION_EMAIL.md`, `PHASE_3D_3_4_THIRD_PARTY_EMAIL_DRAFTS.md`, `PHASE_3D_3_4_PERMISSION_EVIDENCE_REQUIREMENTS.md`, and `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json`, replaces `[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING]`, and confirms scope.
2. **Primary Outreach — Dispatch FAO Legal Inquiry First:**
   Send the finalized FAO legal email strictly to `copyright@fao.org` and/or submit via `https://www.fao.org/contact-us/licence-request/en/` (send `FAO-TECH-1` to `faostat@fao.org` separately only if needed). Update `sent_status` and send date in `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` only after dispatch.
3. **Scoped Secondary Outreach (Eurostat & IFA — If In Scope):**
   Send `Draft A` to Eurostat (`op-copyright@publications.europa.eu`, cc `estat-user-support@ec.europa.eu`) strictly for confirmed Eurostat-origin agricultural series (enforcing non-EU/EFTA/candidate and LI/CH/AT filters + DOI/datacode citation rules). Send `Draft B` to the IFA Secretariat (`statistics@fertilizer.org`, `ifa@fertilizer.org`) **only if** IFA-origin fertilizer series are needed in scope, and do **not** use IFA-derived data in commercial features without express written authorization covering Clauses `1.1`, `3.6`, `4.1`, `5.1`, and `9.4`.
4. **Hold UNSD / Defer IMF & OECD:**
   Hold `Draft C` (UNSD / UN Comtrade) until an official email or support ticket link inside `comtrade.un.org/en/license-agreement` or `un.org/en/contact-us-0` is verified by browser inspection. Keep IMF and OECD (`CP`) and `TCL` deferred (`BLOCKED`).
5. **Receive Written Replies & Archive Documentary Evidence (`EV-1`–`EV-8`):**
   Record exact response dates, explicit scope permissions (`commercial`, `storage`, `redistribution`, `ml`), attribution mandates, and expiration/revocation rules in `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json`.
6. **Independent Governance Audit (`DATASET_GATE`):**
   Before modifying any Phase 3D.3 eligibility status (`PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json` or Phase 3D.3.2 compliance matrices), perform an independent review verifying `EV-1` through `EV-8` against the evidence archive.
7. **Authorized Compliance Engineering & Testing (`PHASE_3D_3_2_2_COMPLIANCE_TEST_PLAN.md`):**
   Only after written permission is independently verified for at least one Tier 1 dataset (`QCL`/`PP`/`RL`), implement `DATASET_GATE AND RECORD_GATE`, the `cleanup-before-commit` transaction workflow, 14-field incident metadata, and execute the 67 compliance test specifications (`69` unique IDs).

---

## 3. Acceptance Criteria Verification Checklist (`A`–`J`)

| Criterion | Description | Status | Verified Artifact Reference |
| :--- | :--- | :--- | :--- |
| **A** | No actual emails/messages sent externally (`EXTERNAL_MESSAGES_SENT = 0`) | **MET** | `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` (all 13 entries `NOT_SENT`), report lock |
| **B** | Zero FAOSTAT data ingested, zero bulk archives downloaded, zero DB/code/ML changes | **MET** | Baseline SHA-256 & SQLite read-only verification (`9642` rows, `198` crops, `ok`) |
| **C** | Official contact sources verified via live HTTP checks; unverified marked `CONTACT_DETAILS_UNVERIFIED` | **MET** | `copyright@fao.org` + Licence Form primary legal; `faostat@fao.org` secondary technical only; Eurostat & IFA verified `HTTP 200`; UNSD direct email & IMF/OECD `HTTP 403` flagged `CONTACT_DETAILS_UNVERIFIED` |
| **D** | Formal send-ready FAO email covering `FAO-Q1`–`FAO-Q7`, verbatim Sec. 1 promotion wording & DB Terms/Web Terms/CC BY 4.0 separation | **MET** | `PHASE_3D_3_4_FAO_CLARIFICATION_EMAIL.md` |
| **E** | Third-party justification & narrowly scoped drafts covering Eurostat exceptions/citations & IFA Clauses `1.1`–`18` (`EXT-Q1`–`EXT-Q4`) | **MET** | `PHASE_3D_3_4_THIRD_PARTY_EMAIL_DRAFTS.md` |
| **F** | `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` has all 18 fields & `NOT_SENT`/`NO_RESPONSE`/`NOT_AUTHORIZED` | **MET** | Validated JSON with 13 untouched rows covering all FAO & external rights holders |
| **G** | Explicit objective permission-evidence & governance rules (`EV-1`–`EV-8`, non-transferability, independent review) | **MET** | `PHASE_3D_3_4_PERMISSION_EVIDENCE_REQUIREMENTS.md` |
| **H** | External clearance readiness & unblock workflow across all 13 datasets (`Tier 1–4`) | **MET** | `PHASE_3D_3_4_EXTERNAL_CLEARANCE_READINESS.md` (this file) |
| **I** | All 13 Phase 3D.3 classifications, 5 `Flag = 'X'` counts, 15 unauthorized use cases & `PHASE_3D_3_3_*` deliverables preserved unchanged | **MET** | Verified by read-only validation scripts |
| **J** | Exact 4 mandatory final lock values reported truthfully without fabrication | **MET** | `PHASE_3D_3_4_RIGHTS_HOLDER_OUTREACH_REPORT.md` |

---

## 4. Remaining Gaps & Honest Uncertainties

1. **UNSD / UN Comtrade Direct Licensing Email:** Portal URLs (`https://comtrade.un.org/en/license-agreement`, `https://www.un.org/en/contact-us-0`) returned `HTTP 200`, but direct inbox addresses are not exposed in static HTML; flagged `CONTACT_DETAILS_UNVERIFIED` until manual browser check.
2. **IMF & OECD Access Blocks (`HTTP 403`):** Both terms URLs returned `HTTP 403 Forbidden`; kept `CONTACT_DETAILS_UNVERIFIED` and deferred since `CP` is `BLOCKED`.
3. **Non-IFA External Fertilizer Contributors & Unmeasured Datasets:** Until FAO answers `FAO-Q3`, exact downstream third-party holders inside the `8` metadata-only domains (`FBS`, `QI`, `QV`, `RFB`, `ESB`, `TCLI`, `CP`, `TCL`) and non-IFA rows in `RFN` remain unidentified (`CONTACT_DETAILS_UNVERIFIED`).
4. **No Substantive Legal Determination Yet:** Written clarification responses have not yet been sent or received, so `FAOSTAT_LEGAL_APPROVAL` remains strictly `NOT_GRANTED`.
