# FAOSTAT Licensing and Rights Clarification Request (Draft Only — Not Sent)

**Document Status:** `DRAFT_READY_FOR_MANUAL_REVIEW` (`EXTERNAL_MESSAGES_SENT = 0`)
**Intended Phase Gate:** Required before any FAOSTAT data download for persistent ingestion or production deployment.
**Current AgroPulse-AI Ingestion State:** `BLOCKED_PENDING_CLEARANCE` (zero FAOSTAT bulk records ingested; zero FAOSTAT records in SQLite or ML models).

---

## 1. Verified Official Contact Channels

| Channel | Value | Verification Evidence | Role |
| :--- | :--- | :--- | :--- |
| Primary Rights & Licensing Email | `copyright@fao.org` | Verified (`HTTP 200`, Cloudflare-encoded `data-cfemail`) on `https://www.fao.org/contact-us/terms/en/` ("All queries on rights and licenses should be addressed to `copyright@fao.org`") | Primary recipient for `FAO-Q1` through `FAO-Q7` commercial/licensing/Section 1 & Section 2 queries |
| Online Licensing Submission Form | `https://www.fao.org/contact-us/licence-request/en/` | Verified (`HTTP 200`, title `Licence request`), linked directly from `https://www.fao.org/contact-us/terms/en/` | Optional parallel form submission if email directs to online intake |
| FAOSTAT Statistics Division Team | `faostat@fao.org` | Verified (`HTTP 200`) across all 13 scoped datasets in `https://bulks-faostat.fao.org/production/datasets_E.json` (`Statistics Division (ESS)`) | CC / dataset metadata & statistical provenance queries (`FAO-Q3`, `FAO-TECH-1`) |

---

## 2. Draft Email (Ready for Human Review Before Sending)

**To:** `copyright@fao.org`
**Cc:** `faostat@fao.org`
**Subject:** Licensing and Statistical Database Terms Clarification Request — FAOSTAT Datasets in AgroPulse-AI Software Platform

Dear FAO Copyright and Licensing Team (cc: FAO Statistics Division — FAOSTAT),

I am writing to request written clarification regarding the licensing terms, intended-use boundaries, and third-party rights identification for selected FAOSTAT statistical datasets prior to any integration into **AgroPulse-AI**, an agricultural market-intelligence software project currently under development (no FAOSTAT records have been ingested or deployed in production).

### 1. Project Context & Honest Scope Description
- **Project Name:** AgroPulse-AI (independent software development project; no corporate affiliation, partnership, or institutional endorsement by FAO is claimed or implied).
- **Intended Role of FAOSTAT Data:**
  - Normalized internal analytics storage inside a private relational database (no public bulk-CSV or raw dataset mirror).
  - Attributed visual analytics and macro context charts alongside other public agricultural data sources (strictly respecting FAO attribution, `No Endorsement`, and non-misrepresentation clauses).
  - Derived indicators and crop benchmarks (for example, national production context, annual producer price trends, yield, and harvested area comparisons).
  - Potential future supervised machine-learning feature engineering and model training (if explicitly confirmed permissible).
  - Potential future commercial operation of the AgroPulse-AI web platform and/or read-only application APIs serving derived insights and attributed statistics.
- **No Raw Dataset Redistribution:** AgroPulse-AI does not intend to redistribute, resell, mirror, or publish standalone downloadable exports of raw FAOSTAT bulk archives.

### 2. Specific FAOSTAT Datasets Under Review
Primary analytical interest (currently gated pending your clarification):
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

Our legal review relies on:
- FAO Statistical Database Terms of Use (`https://www.fao.org/contact-us/terms/db-terms-of-use/en/`, Sections 1–5 and Annex 1)
- FAO Website Terms and Conditions (`https://www.fao.org/contact-us/terms/en/`)
- Creative Commons Attribution 4.0 International (`https://creativecommons.org/licenses/by/4.0/legalcode.en`)

Could you please provide written clarification on the following specific points?

1. **`FAO-Q1` (Internal Commercial Analytics & Derived ML Models):**
   Under the FAO Statistical Database Terms of Use (`db-terms-of-use/en/`, Section 1) and Website Terms (`terms/en/`), does "commercial use" or "for resale and other commercial use rights" restrict:
   - (a) using FAOSTAT `CC BY 4.0` datasets internally within a commercial SaaS analytics platform to compute derived indicators, benchmarks, and visualizations displayed with full attribution; and
   - (b) using FAOSTAT data as historical training features for machine-learning models whose learned weights generate commercial crop-price/yield forecasts without exposing raw FAOSTAT records?
   If a separate commercial licence or fee applies, could you clarify the applicable process and threshold?

2. **`FAO-Q2` (Precedence Between DB Terms and CC BY 4.0):**
   Where FAO Statistical Database Terms of Use (`db-terms-of-use/en/`) incorporate Website Terms (`terms/en/`) by reference, do Section 1 restrictions (against resale, misleading presentation, or unauthorized commercial exploitation) override the general commercial-reuse grant of `CC BY 4.0` for FAOSTAT datasets listed in Annex 1 (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`)?

3. **`FAO-Q3` (Definitive Identification of Third-Party Data — Section 2):**
   Section 2 states that `CC BY 4.0` does not extend to datasets or parts of datasets belonging to third parties, and asks users to verify source metadata before reuse. Statistical flags in FAOSTAT (such as `Flag = 'X'`, *Figure from external organization*) identify source compilation provenance rather than legal copyright ownership. How can a programmatic user reliably distinguish which specific datasets, series, or records in `QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`, `RFN`, `RP`, `RFB`, and `TCLI` contain third-party copyright-restricted material versus material covered by FAO's `CC BY 4.0` grant? Specifically:
   - Is a machine-readable third-party rights metadata table or element/country attribution list available?
   - Does FAO maintain an authoritative list showing when `Flag = 'X'` records remain `CC BY 4.0`-usable (e.g., UNSD/Eurostat) versus when separate third-party permission is required?

4. **`FAO-Q4` (Mandatory Attribution Format Across UI Cards, Charts, and Derived Summaries):**
   What exact attribution text, URL citation, modification notice (where AgroPulse-AI aligns crop names or converts units), and disclaimer of FAO endorsement satisfy both `CC BY 4.0` Section 3 and the FAO Statistical Database Terms of Use (`Section 3 — Attribution` and `Section 4 — No Endorsement`) inside space-constrained dashboard charts, summary tooltips, and ML forecast provenance panels?

5. **`FAO-Q5` (Temporary Archive Parsing, Quarantine Isolation, and Normalized Database Storage):**
   Does downloading official FAOSTAT bulk ZIP files (`datasets_E.json`) into a private backend solely to:
   - parse CSVs transiently in memory,
   - isolate or exclude unverified / third-party-restricted series before persistent storage, and
   - store authorized normalized records and derived aggregates in a private application database
   comply with the FAO Statistical Database Terms of Use, provided raw bulk archives are not cached indefinitely or mirrored publicly?

6. **`FAO-Q6` (Public-Facing Authenticated Application APIs Returning Derived or Attributed Statistics):**
   If AgroPulse-AI serves authenticated frontend/API endpoints returning:
   - (a) aggregated or derived analytical statistics computed from authorized FAOSTAT records, or
   - (b) individual historical country/crop statistical observations alongside source attribution and disclaimers,
   does either case constitute impermissible database redistribution/re-dissemination under the FAO Terms, or is it permitted under `CC BY 4.0` with proper attribution?

7. **`FAO-Q7` (Raw Archive Retention, Deletion, and Derived Artifact Rules):**
   Are there any mandatory retention limits, deletion obligations for temporarily downloaded bulk archives (`*.zip`), or restrictions on keeping derived statistics/trained model parameters if FAO later updates, corrects, or revokes access to a historical release (and how should dataset release versions/revisions be tracked for compliance)?

### 4. Optional Technical Dataset Clarification (`FAO-TECH-1` — for FAOSTAT ESS Team)
- **`FAO-TECH-1` (`QCL` Item Code Mapping Verification):** During our offline schema inspection of `QCL`, commodity item code `406` (`Green garlic`) appeared in bulk data/codelists; could the FAOSTAT Statistics Division confirm the current authoritative `QCL` Item Code mapping and active status for green garlic and related Allium items so canonical taxonomy crosswalks remain exact?

---

## 3. Requested Written Confirmation Format
To help us maintain an auditable compliance record, a brief reply addressing each question (`FAO-Q1` to `FAO-Q7`) or pointing us to the governing FAO licence agreement/schedule would be greatly appreciated, explicitly noting:
- Any scope restrictions (`research-only` vs `commercial SaaS`),
- Whether separate written authorization is needed per dataset (`QCL`, `PP`, `RL`, `FBS`, `QI`, `QV`, `ESB`), and
- Exact required copyright/attribution wording.

Thank you very much for your time and guidance.

Sincerely,
Rahul Reddy
AgroPulse-AI Project
`C:\AgroPulseAI\AgroPulse-AI` *(local project reference — omit or replace with public contact details prior to sending)*

---

## 4. Pre-Send Manual Review Checklist
- [ ] Replace local workspace path footer with Rahul's preferred public email/contact signature.
- [ ] Confirm whether to submit in parallel via `https://www.fao.org/contact-us/licence-request/en/`.
- [ ] Do not alter legal framing (`Flag = 'X'` provenance != ownership; no raw archive redistribution claimed).
- [ ] Record actual send date and update `PHASE_3D_3_4_AUTHORIZATION_TRACKER.json` only after human dispatch.
