# FAOSTAT Licensing and Rights Clarification Request (Draft Only — Not Sent)

**Document Status:** `DRAFT_READY_FOR_MANUAL_REVIEW` (`EXTERNAL_MESSAGES_SENT = 0`)
**Intended Phase Gate:** Required before any FAOSTAT data download for persistent ingestion or production deployment.
**Current AgroPulse-AI Ingestion State:** `BLOCKED_PENDING_CLEARANCE` (zero FAOSTAT bulk records ingested; zero FAOSTAT records in SQLite or ML models).

---

## 1. Verified Official Contact Channels

| Channel | Value | Verification Evidence | Documented Role |
| :--- | :--- | :--- | :--- |
| **Primary Legal & Licensing Recipient** | `copyright@fao.org` | Verified (`HTTP 200`, Cloudflare-encoded `data-cfemail`) on `https://www.fao.org/contact-us/terms/en/` ("All queries on rights and licenses should be addressed to `copyright@fao.org`") | Primary legal recipient for all `FAO-Q1` through `FAO-Q7` licensing, commercial-use, Section 1, and Section 2 inquiries |
| **Primary Online Intake Alternative** | `https://www.fao.org/contact-us/licence-request/en/` | Verified (`HTTP 200`, title `Licence request`), linked directly from `https://www.fao.org/contact-us/terms/en/` | Official online Licence Request Form (primary alternative or parallel submission channel alongside `copyright@fao.org`) |
| **Optional Secondary Technical Contact** | `faostat@fao.org` | Verified (`HTTP 200`) in `https://bulks-faostat.fao.org/production/datasets_E.json` (`Statistics Division (ESS)` team metadata) | **Technical dataset metadata contact only** (not documented as legal-licensing authority; use separately or strictly as optional technical query for `FAO-TECH-1` only) |

---

## 2. Draft Legal Clarification Email (Ready for Human Review Before Sending)

**To:** `copyright@fao.org` *(also submit or cross-reference via `https://www.fao.org/contact-us/licence-request/en/` if instructed)*
**Optional Secondary Technical Note (`FAO-TECH-1` only, separate or as directed):** `faostat@fao.org` *(do not treat ESS as legal licensing authority)*
**Subject:** Written Licensing & Statistical Database Terms Clarification Request — FAOSTAT Datasets in AgroPulse-AI Software Platform

Dear FAO Copyright and Licensing Team,

I am writing to request written clarification regarding the licensing terms, intended-use boundaries, and third-party rights identification for selected FAOSTAT statistical datasets prior to any integration into **AgroPulse-AI**, an agricultural market-intelligence software project currently under development (no FAOSTAT records have been ingested or deployed in production).

### 1. Project Context & Honest Scope Description
- **Project Name:** AgroPulse-AI (independent software development project; no corporate affiliation, partnership, or institutional endorsement by FAO is claimed or implied).
- **Intended Role of FAOSTAT Data:**
  - Normalized internal analytics storage inside a private relational database (no public bulk-CSV or raw dataset mirror).
  - Attributed visual analytics and macro context charts alongside other public agricultural data sources (strictly respecting FAO DB Terms Section 3 Attribution, Section 4 No Endorsement, and non-misrepresentation rules).
  - Derived indicators and crop benchmarks (for example, national production context, annual producer price trends, yield, and harvested area comparisons).
  - Potential future supervised machine-learning feature engineering and model training (if explicitly confirmed permissible).
  - Potential future commercial operation of the AgroPulse-AI web platform and/or read-only application APIs serving derived insights and attributed statistics (strictly without promotional claims or implied FAO endorsement).
- **No Raw Dataset Redistribution:** AgroPulse-AI does not intend to redistribute, resell, mirror, or publish standalone downloadable exports of raw FAOSTAT bulk archives.

### 2. Specific FAOSTAT Datasets Under Review
Primary analytical interest (currently gated pending your written clarification):
1. `QCL` — Production: Crops and livestock products
2. `PP` — Prices: Producer Prices
3. `RL` — Land, Inputs and Sustainability: Land Use
4. `FBS` — Food Balances: Food Balances (2010-)
5. `QI` — Production: Production Indices
6. `QV` — Production: Value of Agricultural Production
7. `ESB` — Land, Inputs and Sustainability: Cropland Nutrient Balance

Secondary provenance-scoped datasets (held strictly separate until third-party provenance and permissions are verified):
- `RFN` (Fertilizers by Nutrient), `RP` (Pesticides Use), `RFB` (Fertilizers by Product), `TCLI` (Trade: Crops and livestock products indicators). *(Macro/trade datasets `CP` and `TCL` are currently excluded from scope.)*

---

### 3. Explicit Written Clarification Questions (`FAO-Q1` to `FAO-Q7`)

Our compliance review distinguishes each governing provision separately:
- **FAO Statistical Database Terms of Use (`https://www.fao.org/contact-us/terms/db-terms-of-use/en/`):**
  - *Section 1 (Prohibited uses):* prohibits use `"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services(s)"`, implied FAO endorsement, de-anonymization, or falsification/misrepresentation.
  - *Section 2 (Third party exceptions):* excludes datasets or parts of datasets belonging to third parties unless original provider consent or compatible terms are verified.
  - *Section 3 (Attribution):* specifies mandatory citation wording alongside `CC BY 4.0`.
  - *Section 4 (No endorsement):* prohibits representing that FAO participated in, sponsored, approved, or endorsed the user's use or reproduction.
  - *Annex 1:* explicitly identifies **FAOSTAT** among covered corporate statistical databases.
- **Incorporated FAO Web Content Terms (`https://www.fao.org/contact-us/terms/en/`):** incorporated verbatim via Section 7 of the Database Terms; separately states that requests for translation/adaptation rights and `"for resale and other commercial use rights"` should be addressed to `copyright@fao.org` or the Licence Request Form.
- **Creative Commons Attribution 4.0 International (`https://creativecommons.org/licenses/by/4.0/legalcode.en`).**

Could you please provide written clarification on the following specific points?

1. **`FAO-Q1` (Internal Commercial Analytics, Commercial SaaS Separation from Enterprise Promotion & Derived ML Models):**
   Under FAO Statistical Database Terms of Use **Section 1** (`"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services(s)"`) and the incorporated **Website Terms** (`"for resale and other commercial use rights"`):
   - (a) Does displaying attributed FAOSTAT statistics and derived benchmarks inside an interactive commercial SaaS analytics platform constitute prohibited `"promotion of a commercial enterprise and/or its product(s) or services(s)"` under Database Terms Section 1, even where no promotional claims or FAO endorsement are made?
   - (b) Does using FAOSTAT Annex 1 datasets internally to train machine-learning forecasting models whose learned parameters support commercial crop-price/yield insights (without exposing raw FAOSTAT archives) require a separate commercial licence from `copyright@fao.org`?
   If a separate commercial licence or fee applies, could you clarify the applicable process and threshold?

2. **`FAO-Q2` (Precedence Between DB Terms Section 1, Incorporated Web Terms & CC BY 4.0):**
   Where the FAO Statistical Database Terms of Use license Annex 1 datasets (including `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`) under `CC BY 4.0` as complemented by Database Terms **Section 1** (prohibiting use `"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services(s)"` and implied endorsement) and **Section 7** (incorporating the Website Terms regarding resale and other commercial use rights), do Section 1 and the incorporated Website Terms restrict commercial SaaS operation or ML feature use that `CC BY 4.0` alone would otherwise permit?

3. **`FAO-Q3` (Definitive Identification of Third-Party Data — Section 2):**
   Database Terms **Section 2** states that `CC BY 4.0` does not extend to third-party-owned datasets or parts of datasets, placing verification responsibility on the user. Statistical flags in FAOSTAT (such as `Flag = 'X'`, *Figure from external organization*) identify source compilation provenance rather than legal copyright ownership. How can an automated user reliably determine which specific datasets, series, or records in `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`, `RFN`, `RP`, `RFB`, and `TCLI` fall under Section 2 third-party restrictions versus FAO's `CC BY 4.0` grant? Specifically:
   - Is a machine-readable third-party rights metadata table or element/country attribution list available?
   - Does FAO maintain an authoritative mapping indicating when external-source series (whether flagged `X` or otherwise) remain usable under compatible terms versus requiring direct third-party clearance?

4. **`FAO-Q4` (Mandatory Attribution Format Across UI Cards, Charts, and Derived Summaries):**
   Database Terms **Section 3** specifies `"FAO. [YYYY (year of last update)]. [Name of database: Name of dataset OR Name of database]. [Accessed on [DD Month YYYY]]. [URL] Licence: CC-BY-4.0."` and **Section 4** requires `No endorsement`. What shortened attribution presentation (plus full citation link/modal, modification notice where AgroPulse-AI aligns crop names or converts units, and no-endorsement notice) satisfies Sections 3–4 and `CC BY 4.0` Section 3 inside space-constrained UI cards, charts, and ML forecast provenance panels?

5. **`FAO-Q5` (Temporary Archive Parsing, Quarantine Isolation, and Normalized Database Storage):**
   Does downloading official FAOSTAT bulk ZIP files (`datasets_E.json`) into a private backend solely to parse CSVs transiently in memory, isolate or exclude unverified / Section 2 third-party-restricted series before persistent storage, and store authorized normalized records and derived aggregates in a private relational database comply with the Database Terms (assuming prior clearance under `FAO-Q1`–`FAO-Q3` and zero public archive mirroring)?

6. **`FAO-Q6` (Authenticated Application APIs Returning Derived or Attributed Statistics):**
   If AgroPulse-AI serves authenticated frontend/API endpoints returning either aggregated/derived analytical benchmarks or limited historical country/crop statistical observations alongside Section 3 attribution and Section 4 no-endorsement disclaimers, does either case constitute impermissible database redistribution under the Database Terms or Website Terms, or is it permitted under `CC BY 4.0` with proper attribution?

7. **`FAO-Q7` (Raw Archive Retention, Deletion, and Derived Artifact Rules):**
   Under Database Terms **Section 5** (FAO's right to modify or discontinue datasets without prior notice) and **Section 7** (amendments), are there mandatory retention limits, deletion rules for temporarily downloaded bulk archives (`*.zip`), or obligations regarding previously computed derived statistics or trained ML model weights if FAO updates, corrects, or withdraws a dataset release?

---

### 4. Optional Separate Technical Inquiry (`FAO-TECH-1` — Secondary Technical Contact Only)
*Note: Send separately to `faostat@fao.org` (FAO Statistics Division — ESS) as a technical metadata inquiry only, NOT as a legal-licensing authority:*
- **`FAO-TECH-1` (`QCL` Item Code Mapping Verification):** During offline schema inspection of `QCL`, commodity item code `406` (`Green garlic`) appeared in bulk codelists; could the FAOSTAT Statistics Division confirm the current authoritative `QCL` Item Code mapping and active status for green garlic and related Allium items?

---

## 3. Requested Written Confirmation Format
To help maintain an auditable compliance record, a brief reply from `copyright@fao.org` (or via the Licence Request Form) addressing `FAO-Q1` through `FAO-Q7` would be greatly appreciated, explicitly confirming:
- Any scope restrictions (`research/non-commercial` vs `commercial SaaS`),
- Whether separate written authorization is needed per dataset (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`), and
- Exact required copyright, attribution, and no-endorsement wording.

Thank you very much for your time and guidance.

Sincerely,
Rahul Reddy
AgroPulse-AI Project
`[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING — REMOVE ANY LOCAL WORKSPACE PATH]`

---

## 4. Pre-Send Manual Review Checklist
- [ ] Replace `[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING]` with Rahul's public contact email.
- [ ] Send legal request strictly to `copyright@fao.org` (and/or submit via `https://www.fao.org/contact-us/licence-request/en/`). Keep `faostat@fao.org` separate as an optional technical inquiry (`FAO-TECH-1` only).
- [ ] Do not alter legal framing (`Flag = 'X'` provenance != ownership; exact Section 1 `"promotion of a commercial enterprise..."` text preserved).
- [ ] Record actual send date and update `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` only after human dispatch.
