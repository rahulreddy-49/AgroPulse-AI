# AgroPulse-AI — Phase 3D.3: Comprehensive FAOSTAT Rights & Intended-Use Clearance Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Base Commit:** `f7b273b786c4b18cbf025cb0f80e07129f16c37e` (`main`)
**Access / Review Timestamp:** `2026-12-19T00:12:00+05:30` (`2026-12-18T18:35:00Z`)

> [!IMPORTANT]
> **Not Legal Advice & No Ingestion Authorized:** This refined document is an engineering and licensing clearance audit grounded strictly in official legal notices, FAOSTAT catalogue metadata, and verified archive inspections. It is **not** formal legal advice, authorizes zero production ingestion, and makes zero code or database modifications.

```text
RIGHTS_CLASSIFICATION_REVIEW = PRELIMINARY_REFINEMENT_COMPLETE
FAOSTAT_LEGAL_APPROVAL       = NOT_GRANTED
FAOSTAT_INGESTION_STATUS     = BLOCKED_PENDING_CLEARANCE
```

---

## 1. Official Licensing Sources Classified by Verification Tier (`PHASE_3D_3_3_OFFICIAL_SOURCE_REGISTER.json`)

Sources verified on `2026-12-18T18:33:52Z–18:35:00Z` are strictly separated into six categories (`A–F`) so inaccessible webpages are **never** treated as verified legal authority:

- **A. `OFFICIAL_VERIFIED_TERMS` (`HTTP 200` Verified Directly):**
  1. [**FAO Statistical Database Terms of Use**](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) — Governs FAOSTAT (`Annex 1`) via CC BY 4.0 complemented by Additional Terms Sections 1–6: bars enterprise promotion/endorsement/falsification/de-anonymization (`Sec. 1`), clarifies third-party content exceptions where FAO disclaims ownership/warranties (`Sec. 2`), requires attribution (`Sec. 3`), bars endorsement (`Sec. 4`), and disclaims warranties (`Sec. 5`).
  2. [**FAO General Website Terms and Conditions**](https://www.fao.org/contact-us/terms/en/) — Defers statistical databases to DB Terms; prohibits using the FAO logo without prior written consent.
  3. [**Creative Commons CC BY 4.0 Legal Code**](https://creativecommons.org/licenses/by/4.0/legalcode.en) (`2013-11-25`) — Sections 2 & 3 permit sharing/adaptation with attribution; for FAOSTAT these rights are narrowed by FAO's binding DB Terms Sections 1 & 2.
- **B. `OFFICIAL_EXPLANATORY_DOCUMENTATION` (`HTTP 200` Metadata):**
  4. [**FAOSTAT Bulk Production Catalogue (`datasets_E.json`)**](https://bulks-faostat.fao.org/production/datasets_E.json) — Exposes `12` metadata keys (`DatasetCode`..`FileLocation`), showing `ESB` `DateUpdate = 2026-12-15T00:00:00` (historical Phase 3D.3.1 `2025-12-05` snapshot preserved untouched).
- **C. `DATASET_SPECIFIC_RIGHTS_STATEMENTS`:**
  5. **`NONE_IN_CATALOGUE`** — `datasets_E.json` contains **zero** per-dataset license override fields (`DatasetDescription` notes external agencies on `TCL`, `TCLI`, `CP` without attaching enforceable sublicenses).
- **D. `THIRD_PARTY_LICENSE_EVIDENCE` (`HTTP 200` Verified Directly):**
  6. [**Eurostat Copyright Notice**](https://ec.europa.eu/eurostat/help/copyright-notice) — Grants CC BY 4.0 / EU reuse (`Decision 2011/833/EU`) with acknowledgement & modification notice, excluding underlying third-party copyrights and EU logos.
  7. [**UNdata Terms of Use**](https://data.un.org/Host.aspx?Content=UNdataUse) & [**UN General Terms of Use**](https://www.un.org/en/about-us/terms-of-use) — UNdata permits free reuse with reference; general UN terms restrict commercial resale/redistribution absent database-specific agreements (`UN Comtrade`).
- **E. `SEARCH_RESULT_SUMMARIES` (NOT Direct-Page Verified — Restricted/Inaccessible):**
  8. `https://www.fao.org/3/ca7570en/ca7570en.pdf` (**`HTTP 401`**), `https://www.imf.org/en/About/copyright-and-terms` (**`HTTP 403`**), `https://www.oecd.org/en/about/terms-conditions.html` (**`HTTP 403`**), and [`https://ifastat.org/`](https://ifastat.org/) (`HTTP 200` homepage, but full Data Licence Agreement behind member portal). **None of these are treated as directly verified legal text.**
- **F. `UNVERIFIED_ASSUMPTIONS` (Explicitly Rejected):**
  - Assuming CC BY 4.0 overrides FAO DB Terms Sec. 1 or Sec. 2; assuming FAO hosting confers sublicensing rights; assuming `Flag = 'X'` establishes ownership or forces `RIGHTS_DENIED`; assuming `Flag = 'A'/'E'/'I'/'B'/'P'` grants legal permission.

---

## 2. STATISTICAL FLAGS ARE NOT LEGAL RIGHTS DETERMINATIONS

A FAOSTAT `Flag` (`A`, `E`, `I`, `M`, `L`, `X`, `B`, `P`) records **statistical compilation provenance ONLY**. Legal determination MUST evaluate **five orthogonal axes** independently (full matrix in [`PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json`](./PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json) and [`PHASE_3D_3_3_THIRD_PARTY_RIGHTS_REVIEW.json`](./PHASE_3D_3_3_THIRD_PARTY_RIGHTS_REVIEW.json)):

`STATISTICAL_FLAG_STATUS` | `PROVENANCE_STATUS` | `OWNERSHIP_STATUS` | `LICENSING_STATUS` | `USE_ELIGIBILITY_STATUS`

### Core Refined Flag `X` Rules (Preserving Exact Counts: `QCL: 111,118`, `PP: 4,649`, `RL: 9,289`, `RFN: 22,699`, `RP: 7,333`)
1. `Flag = 'X'` alone **NEVER** establishes `RIGHTS_DENIED`, copyright ownership, or definitive third-party restriction.
2. Where row/domain metadata **explicitly identifies an external provider** without verified rights (e.g., `RFN`: `107` Eurostat + `21,462` unnamed international orgs; `RP`: Eurostat sales DB), `LICENSING_STATUS = THIRD_PARTY_RIGHTS_UNVERIFIED`.
3. Where `Flag = 'X'` lacks an identified owner (`QCL`: `83,290` `'Unofficial figure'` + `27,828` blank Note; `PP`: `4,649` blank Note; `RL`: `9,289` blank Note), ownership stays `UNKNOWN_OWNERSHIP` and licensing stays `LICENSE_REVIEW_PENDING` (not falsely claimed third-party owned or `RIGHTS_DENIED`, while remaining blocked from persistence until resolved).
4. `Flag = 'A'`, `'E'`, `'I'`, `'B'`, or `'P'` **never** upgrades an unresolved record/dataset into an approved state.

### Six Illustrative Decision Scenarios *(Non-Fabricated Hypothetical Scenarios)*
1. **`Flag X` with unknown ownership:** Dataset metadata is checked, row carries `Flag = 'X'` and `Note = ""` (`source_organization` unknown). `STATISTICAL_FLAG_STATUS = FLAG_X`, `PROVENANCE_STATUS = UNRESOLVED_ROW_PROVENANCE`, `OWNERSHIP_STATUS = UNKNOWN_OWNERSHIP`, `LICENSING_STATUS = LICENSE_REVIEW_PENDING`, `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING` (held back from production persistence without fabricating ownership or `RIGHTS_DENIED`).
2. **`Flag X` with confirmed third-party ownership:** Row explicitly attributes a third party (`Note = 'Taken from Eurostat sales database'`) whose CC BY 4.0 / EU terms (`200`) vs exclusion rules apply. `OWNERSHIP_STATUS = CONFIRMED_THIRD_PARTY_OWNER`. Until per-series exclusion checks & dataset gate complete, `USE_ELIGIBILITY_STATUS = MANUAL_REVIEW_REQUIRED` / `THIRD_PARTY_RIGHTS_UNVERIFIED`; if commercial terms exclude the tier, transitions to `RIGHTS_DENIED`.
3. **`Flag A` with unresolved dataset licensing:** Record carries `Flag = 'A'` (*Official figure*), while dataset gate remains `LICENSE_REVIEW_PENDING`. Because `DATASET_GATE AND RECORD_GATE` must BOTH pass, `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING` (`0` ingestion).
4. **`Flag E` with confirmed dataset and record authorization (hypothetical future unlocked state):** Both dataset gate (`ELIGIBLE_FOR_APPROVED_INTERNAL_USE` after governance/retention/filtering sign-off) AND record gate (`RIGHTS_VERIFIED_FOR_INTERNAL_USE`) explicitly pass. `USE_ELIGIBILITY_STATUS = ELIGIBLE_FOR_APPROVED_INTERNAL_USE` for isolated non-commercial internal storage ONLY (still tagged `flag='E'`; commercial/display uses stay separately gated).
5. **Missing provenance:** Row lacks `source_organization`, `evidence_url`, or provenance citation. Never fabricate `source_organization`: keep `PROVENANCE_STATUS = UNRESOLVED_ROW_PROVENANCE`, `OWNERSHIP_STATUS = UNKNOWN_OWNERSHIP`, and `USE_ELIGIBILITY_STATUS = LICENSE_REVIEW_PENDING`.
6. **Expired or revoked authorization:** A previously verified third-party consent or FAO notice changes (`policy_version_hash` drift or revocation under DB Terms Sec. 5). Immediate automatic transition to **`RIGHTS_EXPIRED_OR_REVOKED` -> `COMPLIANCE_HALT`** (`0` new downloads, watermarks frozen).

---

## 3. Reconciled 13 Dataset Classifications (`classification_changed = false`)

Every dataset classification from Phases 3D.3.2.2–3D.3.2.7 is retained unchanged with full evidence-based 10-field reconciliation in [`PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json`](./PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json):
- **`LICENSE_REVIEW_PENDING` (`7`):** `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB` (`FBS`/`QI`/`QV`/`ESB` unparsed at CSV level).
- **`MANUAL_REVIEW_REQUIRED` (`4`):** `RFN`, `RP`, `RFB`, `TCLI` (identified external partner/Eurostat/UNSD provenance without cleared sublicenses).
- **`BLOCKED` (`2`):** `CP` (IMF/OECD terms blocked `403` + multi-agency CPI + zero crop value), `TCL` (`273.5 MB` / `17.14M` rows + UNSD/Eurostat trade scope exclusion).

---

## 4. Reassessed 15 Use Cases (`A–O` in `PHASE_3D_3_3_USE_CASE_ELIGIBILITY_MATRIX.json`)

| Activities | Refined Classification | Basis & Unresolved Controls |
|---|---|---|
| **`A` (Download archives), `B` (In-memory parse), `C` (Temp local storage), `G` (Internal R&D)** | **`POTENTIALLY_PERMITTED`** | Theoretical compatibility ONLY for isolated FAO-authorized or separately cleared R&D components once internal dataset governance unlocks; **`0` activities permitted today** (ephemeral purge-before-commit mandatory for `C`, non-zeroization RAM caveat for `B`). |
| **`E` (Raw payload retention), `M` (Dataset redistribution)** | **`WRITTEN_CLARIFICATION_REQUIRED`** *(Component-isolated rule — never blanket prohibited solely for `Flag = 'X'`)* | **Four-part component split:** (1) **Confirmed third-party restrictions** -> `PROHIBITED_UNDER_IDENTIFIED_TERMS` only where verified external terms prohibit retention/redistribution; (2) **Unknown ownership/licence** (`Flag = 'X'` without named owner) -> `WRITTEN_CLARIFICATION_REQUIRED` (`FAO-Q3`); (3) **FAO-authorized content** -> assessed under CC BY 4.0 + DB Terms Sec. 1 & 3 + approved retention schedule (`RETENTION_POLICY_PENDING`); (4) **Mixed archives** -> isolate components cleanly (`0` automatic whole-archive prohibition merely for containing `Flag = 'X'`). Operational persistence & bulk export remain **`BLOCKED`** pending clearance. |
| **`D` (SQLite), `F` (Normalized obs), `H` (Display), `I` (Charts), `J` (ML train), `K` (Commercial ML), `L` (Paid SaaS), `N` (Public APIs), `O` (Reports)** | **`WRITTEN_CLARIFICATION_REQUIRED`** | Blocked pending organizational approval + formal retention schedule (`RETENTION_POLICY_PENDING`) + written FAO replies (`FAO-Q1`–`FAO-Q7`) resolving DB Terms Section 1 commercial-promotion vs CC BY 4.0 tension and Section 3/4 UI attribution. |

---

## 5. Next Required Prerequisites
1. Retain `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`. Zero SQLite/production changes.
2. Dispatch [`PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md`](./PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md) upon explicit approval by Rahul / legal counsel, formalize a retention schedule, and build/test the Phase 3D.3.2.7 compliance controls before authorizing any future ingestion.
