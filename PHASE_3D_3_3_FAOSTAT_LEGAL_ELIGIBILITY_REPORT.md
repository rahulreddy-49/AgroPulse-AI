# AgroPulse-AI — Phase 3D.3: Comprehensive FAOSTAT Rights & Intended-Use Clearance Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Base Commit:** `76e4fb801ca473addf160f400884bd122cc2c6e2` (`main`)
**Access / Review Timestamp:** `2026-12-19T00:05:00+05:30` (`2026-12-18T18:35:00Z`)

> [!IMPORTANT]
> **Not Legal Advice & No Ingestion Authorized:** This document is a factual engineering and licensing clearance assessment built strictly from official web legal notices, FAOSTAT catalogue metadata, and verified archive inspections. It does **not** constitute formal legal advice, grants zero ingestion permission, and makes zero production code or database changes.

```text
LEGAL_REVIEW_STATUS      = PRELIMINARY_REVIEW_COMPLETE
FAOSTAT_LEGAL_APPROVAL   = NOT_GRANTED
FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE
```

---

## 1. Verified Official Licensing Sources & Unreachable Endpoints (`PHASE_3D_3_3_OFFICIAL_SOURCE_REGISTER.json`)

Live read-only verification performed `2026-12-18T18:34:00Z–18:35:00Z`:
- **Legally Binding Terms Verified (`HTTP 200`):**
  1. [**FAO Statistical Database Terms of Use**](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) — Governs FAOSTAT (`Annex 1`) via CC BY 4.0 complemented by Additional Terms Sections 1–6: bars enterprise promotion/endorsement/falsification/de-anonymization (`Sec. 1`), excludes third-party works (`Sec. 2`), mandates exact citation (`Sec. 3`), bars implied endorsement (`Sec. 4`), and provides no warranty (`Sec. 5`).
  2. [**FAO General Website Terms and Conditions**](https://www.fao.org/contact-us/terms/en/) — Defers statistical databases to DB Terms; prohibits using the FAO logo without written permission.
  3. [**Creative Commons Attribution 4.0 International Legal Code**](https://creativecommons.org/licenses/by/4.0/legalcode.en) — Base open license (`Sections 2 & 3`) granting worldwide share/adapt rights with attribution and no downstream DRM, **narrowed for FAOSTAT by FAO's binding Section 1 & Section 2 Additional Terms**.
  4. [**Eurostat Copyright Notice**](https://ec.europa.eu/eurostat/help/copyright-notice) — Permits commercial & non-commercial reuse of EU-owned Eurostat statistics (`CC BY 4.0` / Decision 2011/833/EU) with source citation and modification notice, while excluding third-party works and logos.
  5. [**UNdata Terms of Use**](https://data.un.org/Host.aspx?Content=UNdataUse) & [**UN General Terms of Use**](https://www.un.org/en/about-us/terms-of-use) — UNdata permits free reuse with reference; general UN terms restrict redistribution unless governed by specific trade/database agreements (`UN Comtrade`).
- **Explanatory / Portal Metadata Verified (`HTTP 200`):**
  6. [**FAOSTAT Production Catalogue (`datasets_E.json`)**](https://bulks-faostat.fao.org/production/datasets_E.json) — Exposes `12` metadata keys (`DatasetCode`..`FileLocation`), containing **zero per-dataset license override keys**. Notably, `ESB` refreshed `DateUpdate` to `2026-12-15T00:00:00` upstream since Phase 3D.3.1's `2026-12-14` snapshot.
  7. [**IFASTAT Portal**](https://ifastat.org/) — Reachable (`HTTP 200`); detailed fertilizer data governed by IFA Data Licence Agreement restrictions against non-member redistribution.
- **Explicitly Unreachable During Automated Retrieval (`HTTP 401` / `403`):**
  8. [**FAO Open Data Licensing Policy PDF (`ca7570en.pdf`)**](https://www.fao.org/3/ca7570en/ca7570en.pdf) — Returned **`HTTP 401`** on direct download; summarized via search index only (`EXPLANATORY_DOCUMENTATION`).
  9. [**IMF Copyright and Usage**](https://www.imf.org/en/About/copyright-and-terms) — Returned **`HTTP 403 Forbidden`**; search summary indicates commercial reuse requires explicit permission via `copyright@imf.org` (`UNRESOLVED_INTERPRETATION`).
  10. [**OECD Terms and Conditions**](https://www.oecd.org/en/about/terms-conditions.html) — Returned **`HTTP 403 Forbidden`**; search summary indicates `CC BY 4.0` excluding third-party content (`UNRESOLVED_INTERPRETATION`).

---

## 2. Dataset-by-Dataset & Flag-Level Findings (`13` Datasets)

Full machine-readable matrices live in [`PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json`](./PHASE_3D_3_3_DATASET_RIGHTS_MATRIX.json) and [`PHASE_3D_3_3_THIRD_PARTY_RIGHTS_REVIEW.json`](./PHASE_3D_3_3_THIRD_PARTY_RIGHTS_REVIEW.json).
- **Baseline Classifications Preserved Verbatim:**
  - **`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB` -> `LICENSE_REVIEW_PENDING`** (note `FBS`, `QI`, `QV`, `ESB` remain `UNMEASURED_METADATA_ONLY` at CSV row level).
  - **`RFN`, `RP`, `RFB`, `TCLI` -> `MANUAL_REVIEW_REQUIRED`** (heavy third-party international org / Eurostat / UNSD provenance).
  - **`CP`, `TCL` -> `BLOCKED`** (prohibited third-party terms, out-of-scope CPI / prohibitive `17.14M`-row bilateral trade scale).
- **Flag-Level Rights & Preserved `Flag = 'X'` Counts:**
  - `QCL: 111,118` (`83,290` `"Unofficial figure"`), `PP: 4,649` (blank `Note`), `RL: 9,289` (forest/irrigation), `RFN: 22,699` (`21,462` international org + `107` Eurostat), `RP: 7,333` (including `"Taken from Eurostat sales database"`).
  - **Hard Rule:** Under **DB Terms Section 2**, `Flag = 'X'` records are heterogeneous third-party/external values (`THIRD_PARTY_RIGHTS_UNVERIFIED` / `RIGHTS_DENIED`) and MUST NEVER be persisted numerically or exposed while unresolved. Quality flags `'A'`, `'E'`, `'I'`, `'B'`, `'P'` indicate data compilation origin ONLY — never legal permission grants; `'M'` / `'L'` carry `""` missing values and skip before numeric casting.

---

## 3. Use-Case Decisions (`Activities A–O` in `PHASE_3D_3_3_USE_CASE_ELIGIBILITY_MATRIX.json`)

| Activities | Classification | Core Legal / Governance Gate |
|---|---|---|
| **`A` (Download archives), `B` (In-memory parse), `G` (Internal R&D)** | **`POTENTIALLY_PERMITTED`** | Compatible under CC BY 4.0 + DB Terms for strictly internal non-commercial R&D on verified non-`X` subsets **once internal governance unlocks `QCL`/`PP`/`RL`**; currently blocked in production. |
| **`C` (Temporary local storage)** | **`PERMITTED_SUBJECT_TO_CONDITIONS`** | Only inside an isolated ephemeral workspace purged & verified strictly before DB commit, and **zero** persistent storage of unfiltered mixed ZIPs. |
| **`E` (Raw payload retention), `M` (Redistributing raw/transformed datasets)** | **`PROHIBITED_UNDER_IDENTIFIED_TERMS`** | Persisting or redistributing unfiltered mixed archives or datasets carrying unverified `Flag = 'X'` / third-party rows violates Section 2 precautions; global redistribution gate stays `BLOCKED`. |
| **`D` (Long-term SQLite), `F` (Normalized obs), `H` (Display values), `I` (Derived charts), `J` (ML training), `K` (Commercial ML predictions), `L` (Paid subscriptions), `N` (Public APIs), `O` (Reports)** | **`WRITTEN_CLARIFICATION_REQUIRED`** | Blocked pending: (1) formal organizational approval + retention schedule (`RETENTION_POLICY_PENDING`); (2) written FAO clarification (`FAO-Q1`–`FAO-Q7`) on DB Terms Section 1 promotional tension for commercial SaaS/ML/reports/APIs and Section 3/4 UI attribution; and (3) zero `Flag = 'X'` contamination. |

---

## 4. Recommended Safe Architecture & Next Prerequisites

1. **Maintain Complete Freeze Until Cleared:** Keep `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`. Zero FAOSTAT rows or tables may enter `agropulse_market.db`.
2. **Dispatch Approved Written Inquiries First:** Have Rahul / legal counsel send [`PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md`](./PHASE_3D_3_3_LEGAL_CLARIFICATION_QUESTIONS.md) (`FAO-Q1`–`FAO-Q7`, plus `EXT-Q1`–`EXT-Q4` if third-party datasets `RFN`/`RP`/`TCLI` are ever pursued).
3. **Require Dual-Gate + Pre-Commit Cleanup Implementation:** Any future adapter approved after legal sign-off MUST implement the Phase 3D.3.2.7 specification (`COMP-01`–`COMP-15`, `INC-01`–`INC-17`, `MEM-01`–`MEM-10`, canonical 14-field incident schema + separate `faostat_incident_dedup_state`, 12-step JSONL durability, 13-stage `GENERATOR_CLOSE -> ... -> DB_COMMIT` sequence) and isolate `QCL`/`PP`/`RL` completely from Indian APMC (`market_observations`), World Bank, EC Agri-Food, and NASA POWER tables.
