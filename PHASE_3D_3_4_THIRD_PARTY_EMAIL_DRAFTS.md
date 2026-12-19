# Third-Party Rights-Holder Clarification Drafts (Draft Only — Not Sent)

**Document Status:** `DRAFT_READY_FOR_MANUAL_REVIEW` (`EXTERNAL_MESSAGES_SENT = 0`)
**Compliance Boundary:** No external contact has been initiated. Neither `Flag = 'X'` nor `UNKNOWN` provenance is treated as proof of third-party copyright ownership; drafts below seek explicit written source-rights clarification only where official metadata/notices indicate non-FAO third-party materials may exist.

---

## 1. Outreach Justification Assessment (Who Should vs Should Not Be Contacted First)

| Rights Holder / Organization | Related FAOSTAT Datasets | Direct Contact Justified Right Now? | Official Contact Verification | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **Eurostat** (Statistical Office of the EU / Publications Office) | `RP` (Pesticides Use), `RFN` (Fertilizers by Nutrient), `TCLI` (Trade indicators) | **YES — Conditional / Targeted** | `VERIFIED_OFFICIAL_CONTACT`: `op-copyright@publications.europa.eu` (`https://ec.europa.eu/eurostat/help/copyright-notice`, `HTTP 200`); `estat-user-support@ec.europa.eu` (`https://ec.europa.eu/eurostat/en/contact-us/user-support`, `HTTP 200`) | Eurostat states `CC BY 4.0` generally applies *except* third-party material. Clarifying whether commercial analytics/ML on Eurostat agricultural series transmitted via FAOSTAT requires anything beyond Eurostat attribution unblocks EU series in `RP`/`RFN`. |
| **International Fertilizer Association (IFA)** & non-IFA fertilizer providers | `RFN` (22,699 `Flag = 'X'`), `RFB` (`UNMEASURED_METADATA_ONLY`) | **YES — For IFA; NO for unidentified non-IFA sources** | `VERIFIED_OFFICIAL_CONTACT` (IFA): `statistics@fertilizer.org` (`https://ifastat.org/how-to-access/data-licence-agreement`, `HTTP 200`); `ifa@fertilizer.org` (`https://www.fertilizer.org/about-ifa/contact-us/`, `HTTP 200`). Non-IFA national contributors: `CONTACT_DETAILS_UNVERIFIED`. | `ifastat.org` enforces a dedicated Data Licence Agreement. If any `RFN`/`RFB` fertilizer series originate from IFA, direct written permission is essential before ingestion. Unidentified national sources must await FAO `FAO-Q3` response first. |
| **United Nations Statistics Division (UNSD) / UN Comtrade** | `TCLI` (`MANUAL_REVIEW_REQUIRED`), `TCL` (`BLOCKED`) | **YES — Secondary / Hold Until Email Verified** | `CONTACT_DETAILS_UNVERIFIED (DIRECT_EMAIL)`: Web portals verified `HTTP 200` (`https://comtrade.un.org/en/license-agreement`, `https://www.un.org/en/about-us/copyright`, `https://www.un.org/en/contact-us-0`, `https://data.un.org/Host.aspx?Content=UNdataUse`), but no plain email exposed in static HTML (`data.un.org/Host.aspx?Content=contact` returned `HTTP 500`; `unstats.un.org/unsd/contact.htm` returned `HTTP 404`). | UN Terms (`un.org/en/about-us/terms-of-use`) grant personal, non-commercial download by default and UN Comtrade has its own License Agreement. Direct email/portal ticket lookup is required before sending; `TCL` remains `BLOCKED` and excluded from Phase 1 scope. |
| **International Monetary Fund (IMF)** | `CP` (`BLOCKED`) | **NO — Deferred (Out of Scope)** | `CONTACT_DETAILS_UNVERIFIED` (`https://www.imf.org/external/terms.htm` returned `HTTP 403 Forbidden`) | `CP` (Consumer Price Indices) is classified `BLOCKED` in AgroPulse-AI and is not required for crop production, producer price, or land-use analytics. |
| **OECD** | `CP` (`BLOCKED`) | **NO — Deferred (Out of Scope)** | `CONTACT_DETAILS_UNVERIFIED` (`https://www.oecd.org/en/about/terms-conditions.html` returned `HTTP 403 Forbidden`) | `CP` is classified `BLOCKED` and excluded from Phase 1/2 agricultural pipeline scope. Template retained for completeness only. |

---

## 2. Individual Clarification Drafts (`EXT-Q1` to `EXT-Q4`)

### Draft A — Eurostat / Publications Office of the European Union
- **To:** `op-copyright@publications.europa.eu` (cc: `estat-user-support@ec.europa.eu`)
- **Contact Verification Status:** `VERIFIED_OFFICIAL_CONTACT` (`https://ec.europa.eu/eurostat/help/copyright-notice` & `https://ec.europa.eu/eurostat/en/contact-us/user-support`, both `HTTP 200`)
- **Subject:** Commercial Analytics, Attribution & Third-Party Exception Clarification — Eurostat Agricultural/Input Data in AgroPulse-AI

Dear Eurostat Copyright and User Support Team,

I am preparing compliance clearance for **AgroPulse-AI**, an agricultural intelligence software project currently under development (no Eurostat or FAOSTAT agricultural-input datasets are presently stored or deployed in production).

- **Data Scope:** Agricultural pesticide, fertilizer, and trade-indicator series (`RP`, `RFN`, `TCLI` contexts) where Eurostat is cited as a contributing or underlying source, or directly accessible Eurostat tables covering EU agricultural inputs.
- **Intended Usage:** Private relational database normalization, attributed analytics charts, derived benchmarks, potential future ML feature engineering/training, and potential future commercial SaaS/API operation serving derived analytics (never reselling or mirroring raw bulk archives).
- **Clarification Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Written Permission for Internal Storage, Derived ML & Commercial Display):** Does Eurostat's `CC BY 4.0` copyright notice permit storing normalized Eurostat agricultural series in a private database, using them to train ML forecasting models, and displaying derived/attributed insights inside a commercial web application without a separate commercial licence?
  2. **`EXT-Q2` (Third-Party Exception Identification):** Eurostat's copyright notice excludes material identified as belonging to third parties. How can automated ingestion pipelines reliably detect whether any agricultural-input table (pesticides, fertilizers, agri-trade indicators) contains third-party-restricted sub-records?
  3. **`EXT-Q3` (Attribution & Modification Requirements):** What exact copyright/source notice and modification disclosure satisfies Eurostat's `CC BY 4.0` terms when country codes or crop/input categories are harmonized in AgroPulse-AI?
  4. **`EXT-Q4` (Redistribution & API Boundaries):** If an authenticated AgroPulse-AI API returns derived insights or limited country/year chart series with full Eurostat attribution, is that permissible under Eurostat's reuse policy?

Please let us know any written restrictions, required attribution text, or separate licence schedule that would apply.

Sincerely,
Rahul Reddy (AgroPulse-AI Project)

---

### Draft B — International Fertilizer Association (IFA)
- **To:** `statistics@fertilizer.org`, `ifa@fertilizer.org`
- **Contact Verification Status:** `VERIFIED_OFFICIAL_CONTACT` (`https://ifastat.org/how-to-access/data-licence-agreement` & `https://www.fertilizer.org/about-ifa/contact-us/`, both `HTTP 200`)
- **Subject:** Written Permission & Data Licence Inquiry — Fertilizer Statistics Referenced via FAOSTAT (`RFN`/`RFB`) in AgroPulse-AI

Dear IFA Statistics and Licensing Team,

I am conducting pre-ingestion legal and licensing clearance for **AgroPulse-AI**, an agricultural market-intelligence software project under development (no IFA or FAOSTAT fertilizer datasets are currently ingested or used in production).

- **Data Scope:** Nutrient and product fertilizer statistics where IFA or IFA-contributed national fertilizer statistics appear in FAOSTAT domains `RFN` (*Fertilizers by Nutrient*) and `RFB` (*Fertilizers by Product*), or direct IFASTAT statistical indicators if licensed.
- **Storage, Commercial & Redistribution Context:** Normalized backend analytics storage (no raw dataset redistribution or public export), attributed visualizations, derived agricultural input benchmarks, and potential future ML feature engineering and commercial SaaS/API analytics.
- **Clarification Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Licence Terms & Commercial Scope):** Under the IFASTAT Data Licence Agreement (`https://ifastat.org/how-to-access/data-licence-agreement`), is any commercial analytics display, internal database storage, or ML feature training using IFA-origin fertilizer series permitted only under an explicit paid/written IFA licence?
  2. **`EXT-Q2` (Scope Coverage of FAOSTAT `RFN`/`RFB` Series):** Where IFA-compiled fertilizer statistics are disseminated through FAOSTAT, do IFA licensing restrictions still prohibit downstream database storage, ML training, or commercial analytics display without direct IFA written authorization?
  3. **`EXT-Q3` (Redistribution & API Boundaries):** Are derived agricultural benchmarks or aggregated visualizations considered prohibited redistribution under IFA's licence agreement?
  4. **`EXT-Q4` (Required Attribution, Fee Schedule & Term):** If a commercial or research licence is available, could you provide the applicable terms, attribution requirements, retention conditions, and fee/application process?

If non-IFA external fertilizer contributors are involved in `RFN`/`RFB`, we are treating those separately (`CONTACT_DETAILS_UNVERIFIED`) pending FAO provenance clarification and will not ingest unverified records.

Sincerely,
Rahul Reddy (AgroPulse-AI Project)

---

### Draft C — UN Statistics Division (UNSD) / UN Comtrade (`HOLD UNTIL DIRECT EMAIL / PORTAL CHANNEL VERIFIED`)
- **Target Portal / Recipient:** `CONTACT_DETAILS_UNVERIFIED (DIRECT_EMAIL)` — Verify exact UNSD/UN Comtrade licensing contact inside `https://comtrade.un.org/en/license-agreement` (`HTTP 200`) or `https://www.un.org/en/contact-us-0` (`HTTP 200`) prior to dispatch.
- **Subject:** Commercial Analytics, Storage & Redistribution Clarification — UN Comtrade / UNSD Agricultural Trade Indicators (`TCLI`) in AgroPulse-AI

Dear UN Statistics Division / UN Comtrade Licensing Team,

I am conducting pre-ingestion compliance clearance for **AgroPulse-AI**, an agricultural market-intelligence software project under development (zero UNSD/UN Comtrade/FAOSTAT trade records are currently ingested; bulk bilateral trade `TCL` is excluded/blocked).

- **Data Scope:** Derived agricultural trade indicators (`TCLI` scope where UN Comtrade / UNSD is an upstream contributor) — normalized backend storage, attributed visualizations, potential future ML feature engineering, and potential commercial web/API analytics (no bulk raw trade-table mirror or redistribution).
- **Clarification Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Commercial & ML Scope):** Under UN Terms of Use (`https://www.un.org/en/about-us/terms-of-use`, referencing personal, non-commercial use) and the UN Comtrade License Agreement (`https://comtrade.un.org/en/license-agreement`), what written authorization or commercial subscription/tier is required to store, analyze, and train ML models on UN Comtrade-derived indicators inside a commercial application?
  2. **`EXT-Q2` (Derived Indicators vs Underlying Trade Records):** Do restrictions on redistributing UN Comtrade data apply equally to pre-aggregated indicators (such as `TCLI`) or only to raw/country-pair bilateral records?
  3. **`EXT-Q3` (Attribution & Country Terminology):** What exact copyright/source notice and disclaimer wording (`UN` / `UNSD` / `UN Comtrade`) is mandatory?
  4. **`EXT-Q4` (Storage & Retention):** Are there retention limits or caching restrictions for downloaded/stored analytical subsets?

Sincerely,
Rahul Reddy (AgroPulse-AI Project)

---

### Draft D — IMF & OECD (`DEFERRED / OUT-OF-SCOPE TEMPLATE ONLY — DO NOT SEND`)
- **Status:** `DEFERRED_OUT_OF_SCOPE_DRAFT_TEMPLATE_ONLY` (`CONTACT_DETAILS_UNVERIFIED` — `https://www.imf.org/external/terms.htm` and `https://www.oecd.org/en/about/terms-conditions.html` returned `HTTP 403 Forbidden`; dataset `CP` is already `BLOCKED`).
- **Scope Rule:** Only revisit if AgroPulse-AI adds consumer price index macro-series (`CP`) to future scope and resolves official IMF/OECD licensing contacts through manual browser review.
- **Core Questions (If Ever Activated):** Same `EXT-Q1`–`EXT-Q4` inquiries covering commercial software analytics, internal relational storage, ML training on CPI indices, attribution wording, and exclusion of raw series redistribution.
