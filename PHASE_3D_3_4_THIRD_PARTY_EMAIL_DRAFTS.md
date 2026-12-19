# Third-Party Rights-Holder Clarification Drafts (Draft Only — Not Sent)

**Document Status:** `DRAFT_READY_FOR_MANUAL_REVIEW` (`EXTERNAL_MESSAGES_SENT = 0`)
**Compliance Boundary:** No external contact has been initiated. Neither `Flag = 'X'` nor `UNKNOWN` provenance is treated as proof of third-party copyright ownership; drafts below seek explicit written source-rights clarification only where official metadata/notices indicate non-FAO third-party materials or licensing restrictions may apply.

---

## 1. Outreach Justification Assessment (Who Should vs Should Not Be Contacted First)

| Rights Holder / Organization | Related FAOSTAT Datasets | Direct Contact Justified Right Now? | Official Contact Verification | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **Eurostat** (Statistical Office of the EU / Publications Office) | Specific Eurostat-originating series referenced inside `RP`, `RFN`, `TCLI` *(do NOT generalize to all rows or all datasets hosted by Eurostat)* | **YES — Narrowed & Scoped** | `VERIFIED_OFFICIAL_CONTACT`: `op-copyright@publications.europa.eu` (`https://ec.europa.eu/eurostat/help/copyright-notice`, `HTTP 200`); `estat-user-support@ec.europa.eu` (`https://ec.europa.eu/eurostat/en/contact-us/user-support`, `HTTP 200`) | Commercial reuse of Eurostat material is generally permitted under `CC BY 4.0` without a written licence, **except** for third-party-origin data, non-EU/EFTA/candidate-country data, and specified declaring-country trade series (LI, CH 1995+; AT 8-digit CN). Targeted clarification confirms applicability only to specific Eurostat-derived components. |
| **International Fertilizer Association (IFA)** & non-IFA fertilizer providers | Fertilizer series originating from IFA within `RFN` (22,699 `Flag = 'X'`) and `RFB` (`UNMEASURED_METADATA_ONLY`); non-IFA contributors kept separate | **YES — Only if IFA-origin data is in scope; NO for non-IFA sources** | `VERIFIED_OFFICIAL_CONTACT` (IFA): `statistics@fertilizer.org` (`https://ifastat.org/how-to-access/data-licence-agreement`, `HTTP 200`); `ifa@fertilizer.org` (`https://www.fertilizer.org/about-ifa/contact-us/`, `HTTP 200`, Clause `18` IFA Secretariat). Non-IFA contributors: `CONTACT_DETAILS_UNVERIFIED`. | IFA Data Licence Agreement treats `IFA Data` as `Confidential Information` (Clause `1.1`), permits AI training only strictly internally without third-party availability (Clause `3.6`), prohibits commercial exploitation without express written permission (Clause `4.1`), and claims derivative rights (Clause `5.1`). Must NOT be assumed to cover unrelated fertilizer contributors. |
| **United Nations Statistics Division (UNSD) / UN Comtrade** | Specific UNSD/Comtrade-derived indicators inside `TCLI` (`MANUAL_REVIEW_REQUIRED`); `TCL` remains `BLOCKED` | **YES — Secondary / Hold Until Email Verified** | `CONTACT_DETAILS_UNVERIFIED (DIRECT_EMAIL)`: Web portals verified `HTTP 200` (`https://comtrade.un.org/en/license-agreement`, `https://www.un.org/en/about-us/copyright`, `https://www.un.org/en/contact-us-0`, `https://data.un.org/Host.aspx?Content=UNdataUse`), direct email not exposed in static HTML (`Host.aspx?Content=contact` `HTTP 500`, `unstats.un.org/unsd/contact.htm` `HTTP 404`). | UN Terms (`un.org/en/about-us/terms-of-use`) grant personal non-commercial download by default and UN Comtrade enforces its own License Agreement. Direct email/ticket verification required before dispatch; `TCL` remains `BLOCKED` and out of scope. |
| **International Monetary Fund (IMF)** | `CP` (`BLOCKED`) | **NO — Deferred (Out of Scope)** | `CONTACT_DETAILS_UNVERIFIED` (`https://www.imf.org/external/terms.htm` returned `HTTP 403 Forbidden`) | `CP` is classified `BLOCKED` and outside AgroPulse-AI agricultural scope. |
| **OECD** | `CP` (`BLOCKED`) | **NO — Deferred (Out of Scope)** | `CONTACT_DETAILS_UNVERIFIED` (`https://www.oecd.org/en/about/terms-conditions.html` returned `HTTP 403 Forbidden`) | `CP` is classified `BLOCKED` and outside AgroPulse-AI agricultural scope. |

---

## 2. Individual Clarification Drafts (`EXT-Q1` to `EXT-Q4`)

### Draft A — Eurostat / Publications Office of the European Union
- **To:** `op-copyright@publications.europa.eu` *(cc: `estat-user-support@ec.europa.eu`)*
- **Contact Verification Status:** `VERIFIED_OFFICIAL_CONTACT` (`https://ec.europa.eu/eurostat/help/copyright-notice` & `https://ec.europa.eu/eurostat/en/contact-us/user-support`, both `HTTP 200`)
- **Subject:** Narrowed Clarification on Exceptions, Country-Origin Filtering & Citation Format — Eurostat-Derived Agricultural Components in AgroPulse-AI

Dear Copyright Unit (Publications Office of the European Union) and Eurostat User Support Team,

I am writing to clarify boundary conditions under the Eurostat Copyright Notice (`https://ec.europa.eu/eurostat/help/copyright-notice`) for **AgroPulse-AI**, an agricultural market-intelligence software project currently under development (no Eurostat or FAOSTAT agricultural-input datasets are presently stored or deployed in production).

- **Narrowed Data Scope:** Only those specific agricultural pesticide, nutrient, or agri-trade indicator series within AgroPulse-AI's future evaluation scope (`RP`, `RFN`, `TCLI` contexts) that are explicitly confirmed to originate from **Eurostat** (we do *not* assume all observations in `RP`, `RFN`, or `TCLI`, nor all datasets hosted by Eurostat, share identical rights or originate from Eurostat).
- **Acknowledged Eurostat Published Rules & Exceptions:** We have reviewed `https://ec.europa.eu/eurostat/help/copyright-notice` and note that while Eurostat generally permits commercial and non-commercial reuse without a written licence when acknowledged, explicit exceptions exclude:
  1. Third-party-origin copyright material and non-Eurostat co-publications/data sources;
  2. Data relating to countries **outside EU Member States, EFTA Member States, and official EU acceding and candidate countries** (which must be eliminated prior to commercial reuse);
  3. Specified declaring-country trade data originating from **Liechtenstein and Switzerland** (1995 onwards; `HS`, `SITC`, `BEC`, `NSTR`, and national commodity classifications); and
  4. Specified **eight-digit Combined Nomenclature** trade data declared by **Austria**.
  We understand these exceptions apply specifically to the covered Eurostat material and must not be generalized across unrelated datasets.
- **Intended Usage & Compliance Citation:** Private normalized analytics storage (with automated exclusion of the exceptions listed above prior to commercial use), attributed analytics charts, potential future ML feature engineering, and potential commercial SaaS/API analytics (no raw bulk mirroring). Standard datasets will cite `Source: [DOI of Eurostat dataset], [access date]`; customized/harmonized views will cite `Source: [Eurostat dataset datacode link], [access date]` alongside clear modification disclosure and a Eurostat non-responsibility disclaimer.
- **Clarification Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Verification of Exception-Free Subsets):** Once third-party-origin data, non-EU/EFTA/candidate-country records, and the specified LI/CH/AT declaring-country trade series are deterministically filtered out, do any additional restrictions apply to commercial SaaS display, private database storage, or ML feature training on remaining Eurostat-owned agricultural input indicators?
  2. **`EXT-Q2` (Identifying Third-Party Components):** For Eurostat-disseminated pesticide (`aei_*`) and nutrient tables (or Eurostat-origin components redistributed via FAOSTAT), how can an ingestion pipeline programmatically identify any non-Eurostat / third-party-restricted sub-rows beyond footnote/metadata notices?
  3. **`EXT-Q3` (Citation & Modification Disclosure in UI / APIs):** Does displaying `Source: [DOI or Eurostat dataset datacode link], [access date]`, stating taxonomy/unit normalization modifications, and including a non-responsibility disclaimer inside dashboard panels and API metadata satisfy Eurostat's attribution rules?
  4. **`EXT-Q4` (External Propagation of Eurostat Restrictions via Secondary Feeds):** Where Eurostat-origin agricultural series are retrieved via an intermediary dissemination platform (such as FAOSTAT) rather than directly from Eurostat Data Browser, do the same country-origin and LI/CH/AT trade exclusions apply?

Thank you for any clarification or applicable dataset-specific notice.

Sincerely,
Rahul Reddy
AgroPulse-AI Project
`[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING]`

---

### Draft B — International Fertilizer Association (IFA)
- **To:** IFA Secretariat — `statistics@fertilizer.org`, `ifa@fertilizer.org`
- **Contact Verification Status:** `VERIFIED_OFFICIAL_CONTACT` (`https://ifastat.org/how-to-access/data-licence-agreement` & `https://www.fertilizer.org/about-ifa/contact-us/`, both `HTTP 200`; Agreement Clause `18` designates the `IFA Secretariat`)
- **Subject:** Membership / Written Commercial & AI-Training Authorization Inquiry — IFA Fertilizer Statistics (`IFASTAT` / `RFN`-`RFB` Scope) in AgroPulse-AI

Dear IFA Secretariat and Statistics Team,

I am conducting pre-ingestion legal and licensing clearance for **AgroPulse-AI**, an agricultural market-intelligence software project currently under development. **Zero IFA or FAOSTAT fertilizer datasets are currently downloaded, stored, or used in AgroPulse-AI**, and no permission is assumed or implied.

- **Reviewed Licence Baseline:** We have reviewed the current **IFASTAT Data Licence Agreement** (`https://ifastat.org/how-to-access/data-licence-agreement`), including:
  - **Background & Clause 1.1:** Access is limited to an **IFA Member** or a party expressly authorized by IFA in writing, and `IFA Data` is designated as **Confidential Information** of IFA.
  - **Clause 2.1:** Any granted licence is strictly limited, non-exclusive, non-transferable, and revocable.
  - **Clause 3.2 & Clause 3.4:** Internal non-commercial use (`3.2`) and public non-commercial use (`3.4` — requiring express written permission, visible attribution, minor extracts, and regional/global/top-5 country aggregation) do not permit commercial operation.
  - **Clause 3.6:** AI model training/fine-tuning is permitted **strictly for Internal Purposes** provided the trained model is **not made available to any third party**; any external use or disclosure for Public Purposes requires prior written consent from IFA.
  - **Clause 4.1:** Commercial copying, downloading, displaying, modifying, storing, redistributing, selling, or exploiting any part of `IFA Data` is prohibited without express written permission of IFA.
  - **Clause 5.1:** IFA retains all rights, title, and interest in `IFA Data`, and any **derivative works or improvements** created using `IFA Data` remain the property of IFA unless otherwise agreed in writing.
  - **Clause 4.6 & Clause 9.4:** Upon termination or breach, all `IFA Data` copies must be deleted with **written certification/confirmation** of deletion.
  - **Clause 18:** Directs questions and requests for permission beyond the Licence to the **IFA Secretariat**.
- **Scope Boundary:** This request applies **exclusively** to fertilizer statistics owned or licensed by IFA (including any IFA-contributed series appearing in FAOSTAT `RFN` / `RFB` if confirmed in scope). It does **not** assume IFA rights cover any unrelated or national fertilizer contributors (`CONTACT_DETAILS_UNVERIFIED` pending separate provenance verification).

- **Explicit Written Clarification & Permission Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Membership / Access Prerequisite):** Given Background and Clauses `1.1`/`2.1`, must AgroPulse-AI (or Rahul Reddy) first obtain **IFA Membership** or a separate **express written authorization** before accessing or licensing any IFA-contributed `IFA Data` (including via third-party statistical compilations)?
  2. **`EXT-Q2` (Express Written Permission Scope — Commercial SaaS, Storage & Derived Works):** If IFA Data were licensed for future use, what express written licence agreement and fee schedule would be required to permit:
     - (a) **Long-term normalized relational storage** (Clause `4.1`);
     - (b) **Commercial SaaS display** and authenticated read-only **APIs/redistribution** boundaries for attributed country/nutrient indicators (Clauses `3.4`, `4.1`, `4.2`);
     - (c) **Machine-learning training AND external commercial availability of trained models** (waiving or licensing beyond Clause `3.6`'s strictly-internal limitation); and
     - (d) Clear intellectual property allocation for **derived benchmarks, analytics, and improvements** rather than automatic IFA ownership under Clause `5.1`?
  3. **`EXT-Q3` (FAOSTAT `RFN`/`RFB` Series Boundaries):** Where IFA-compiled fertilizer statistics are disseminated through FAOSTAT (`RFN` / `RFB`), do Clauses `1.1`, `3.6`, `4.1`, and `5.1` restrict downstream database storage, ML model training, external forecast APIs, and commercial display absent express written permission from IFA?
  4. **`EXT-Q4` (Retention, Deletion Certification & Attribution Terms):** Under Clauses `3.2`, `3.4`, `4.6`, `5.3`, and `9.4`, what exact attribution wording (including whether IFA name/logo citation permission applies), retention duration, and post-termination deletion/certification terms govern an authorized commercial or research licence?

Please let us know whether an external/commercial data licence is available for software analytics platforms like AgroPulse-AI and what process applies through the IFA Secretariat.

Sincerely,
Rahul Reddy
AgroPulse-AI Project
`[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING]`

---

### Draft C — UN Statistics Division (UNSD) / UN Comtrade (`HOLD UNTIL DIRECT EMAIL / PORTAL CHANNEL VERIFIED`)
- **Target Portal / Recipient:** `CONTACT_DETAILS_UNVERIFIED (DIRECT_EMAIL)` — Verify exact UNSD/UN Comtrade licensing contact inside `https://comtrade.un.org/en/license-agreement` (`HTTP 200`) or `https://www.un.org/en/contact-us-0` (`HTTP 200`) prior to dispatch.
- **Subject:** Commercial Analytics, Storage & Redistribution Clarification — UN Comtrade / UNSD Agricultural Trade Indicators (`TCLI`) in AgroPulse-AI

Dear UN Statistics Division / UN Comtrade Licensing Team,

I am conducting pre-ingestion compliance clearance for **AgroPulse-AI**, an agricultural market-intelligence software project under development (zero UNSD/UN Comtrade/FAOSTAT trade records are currently ingested; bulk bilateral trade `TCL` is excluded/blocked).

- **Data Scope:** Specific UN Comtrade / UNSD-originating derived agricultural trade indicators within `TCLI` scope (normalized backend storage, attributed visualizations, potential future ML feature engineering, and potential commercial web/API analytics; no bulk raw trade-table mirror or redistribution).
- **Clarification Questions (`EXT-Q1`–`EXT-Q4`):**
  1. **`EXT-Q1` (Commercial & ML Scope):** Under UN Terms of Use (`https://www.un.org/en/about-us/terms-of-use`) and the UN Comtrade License Agreement (`https://comtrade.un.org/en/license-agreement`), what written authorization or commercial subscription/tier is required to store, analyze, and train ML models on UN Comtrade-derived indicators inside a commercial application?
  2. **`EXT-Q2` (Derived Indicators vs Underlying Trade Records):** Do restrictions on redistributing UN Comtrade data apply equally to pre-aggregated indicators (such as `TCLI`) or only to raw/country-pair bilateral records?
  3. **`EXT-Q3` (Attribution & Country Terminology):** What exact copyright/source notice and disclaimer wording (`UN` / `UNSD` / `UN Comtrade`) is mandatory?
  4. **`EXT-Q4` (Storage & Retention):** Are there retention limits or caching restrictions for downloaded/stored analytical subsets?

Sincerely,
Rahul Reddy
AgroPulse-AI Project
`[INSERT PUBLIC REPLY EMAIL / CONTACT SIGNATURE BEFORE SENDING]`

---

### Draft D — IMF & OECD (`DEFERRED / OUT-OF-SCOPE TEMPLATE ONLY — DO NOT SEND`)
- **Status:** `DEFERRED_OUT_OF_SCOPE_DRAFT_TEMPLATE_ONLY` (`CONTACT_DETAILS_UNVERIFIED` — `https://www.imf.org/external/terms.htm` and `https://www.oecd.org/en/about/terms-conditions.html` returned `HTTP 403 Forbidden`; dataset `CP` is already `BLOCKED`).
- **Scope Rule:** Only revisit if AgroPulse-AI adds consumer price index macro-series (`CP`) to future scope and resolves official IMF/OECD licensing contacts through manual browser review.
- **Core Questions (If Ever Activated):** Same `EXT-Q1`–`EXT-Q4` inquiries covering commercial software analytics, internal relational storage, ML training on CPI indices, attribution wording, and exclusion of raw series redistribution.
