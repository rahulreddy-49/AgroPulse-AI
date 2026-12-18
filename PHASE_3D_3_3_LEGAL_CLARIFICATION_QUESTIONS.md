# AgroPulse-AI — Phase 3D.3: Clarification Questions for FAO & Third-Party Rightsholders

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Status:** **DRAFT QUESTIONS ONLY — DO NOT SEND WITHOUT EXPLICIT AUTHORIZATION**

> [!CAUTION]
> Per Phase 3D.3 constraints, **no email or external portal inquiry has been sent**. Do NOT dispatch these questions externally until approved by Rahul / legal counsel.

---

## 1. Ready-to-Send Questions for FAO (`faostat@fao.org` / FAO Copyright & Licensing)

1. **`FAO-Q1` — Commercial SaaS Subscriptions vs. Section 1 Commercial-Promotion Ban (Activities `D`, `F`, `H`, `I`, `L`, `N`, `O`):**
   *AgroPulse-AI is a digital agricultural platform proposing to store verified historical FAOSTAT `QCL` and `PP` series in an isolated backend database and display attributed macro production and farm-gate producer-price charts alongside domestic Indian market prices across free and paid SaaS tiers.*
   Under Section 1 (*Prohibited uses*) of the [FAO Statistical Database Terms of Use](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) (*"shall not be used for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services (s)"*), does displaying attributed FAOSTAT tables/charts inside a commercial or freemium SaaS application trigger Section 1 even if FAO's name, datasets, and logo are never used in advertisements, landing pages, or promotional claims?

2. **`FAO-Q2` — ML Model Feature Training & Commercial Forecasting Predictions (Activities `J`, `K`):**
   Does FAO treat extracting derived national macro statistics (crop yield, production volume, harvested area, annual producer price indices from `QCL` and `PP`) as input features inside machine-learning forecasting models deployed in a commercial platform as a permitted CC BY 4.0 adaptation under Sections 1, 3, and 5, and what model-card / UI attribution wording is required?

3. **`FAO-Q3` — Row-Level Ownership of `Flag = 'X'` Series (`QCL`, `PP`, `RL`, `RFN`, `RP`):**
   Our audit identified `Flag = 'X'` (*"Figure/Value from external organization"*) across `QCL` (`111,118` rows; `83,290` annotated `"Unofficial figure"`), `PP` (`4,649` rows; blank `Note`), `RL` (`9,289` rows; forestry/irrigation), `RFN` (`22,699` rows; `"Data sourced from another international organization"` / `"Eurostat"`), and `RP` (`7,333` rows; `"Taken from Eurostat sales database"`). Which exact `Flag = 'X'` subsets constitute Section 2 third-party copyright works requiring direct permission from external owners before internal database retention, UI display, or derived ML use?

4. **`FAO-Q4` — Multi-Source Provenance Badges, API Responses & Section 3/4 Compliance (Activities `H`, `N`, `O`):**
   When displaying attributed FAO-owned (`Flag != 'X'`) `QCL` and `PP` statistics adjacent to Indian APMC mandi quotes, is displaying Section 3's citation (`FAO. [YYYY]. FAOSTAT: [Dataset Name]. [Accessed on DD Month YYYY]. [URL] Licence: CC-BY-4.0.`) plus Section 4's non-endorsement statement in UI cards, downloadable reports, and API metadata fields sufficient without additional licensing review?

5. **`FAO-Q5` — `QCL` Item `406` (`Green garlic`, `CPC '01252`) Scope for India:**
   For India (`2022–2024`: ~`387k–393k ha`, `3.21M–3.32M t`, `Flag = 'A'`), can FAO Statistics Division confirm whether Item `406` represents India's official aggregate bulb garlic production and farm-gate prices rather than strictly immature fresh-stem green garlic?

6. **`FAO-Q6` — Public API Exposition & Derived Non-`X` Transformation Boundary (Activities `M`, `N`):**
   Does publishing computed multi-year national averages or country-level ratios derived solely from `Flag != 'X'` `QCL`/`PP` observations via an API violate any FAO Database Term if attribution and modification notices are included in every API payload?

7. **`FAO-Q7` — Archival Integrity vs. Transient Processing of Mixed Bulk Archives (Activities `A`, `C`, `E`):**
   Because official bulk archives (`QCL.zip`, `PP.zip`, `RL.zip`) bundle both FAO-compiled series (`Flag = 'A'/'E'/'I'`) and Section 2 external series (`Flag = 'X'`), does transient in-memory filtering that discards all `Flag = 'X'` values and purges temporary ZIPs immediately conform cleanly to Section 2?

---

## 2. Targeted Clarification Questions for Third-Party Rightsholders (`RFN`, `RP`, `RFB`, `TCLI`, `TCL`, `CP`)

1. **`EXT-Q1` — Eurostat (`RP`, `RFN`, `RFB`, `TCL`, `TCLI`):**
   Under the [Eurostat Copyright Notice](https://ec.europa.eu/eurostat/help/copyright-notice) (Commission Decision 2011/833/EU / CC BY 4.0), confirm whether specific agricultural chemical/fertilizer (`RP` pesticide sales, `RFN` nutrient data) and trade flows embedded inside FAOSTAT carry pure EU copyright eligible for attributed commercial reuse, or contain underlying EU Member State / private industry third-party restrictions excluded under Eurostat's general exceptions.

2. **`EXT-Q2` — International Fertilizer Organizations / IFA (`RFN`, `RFB`):**
   Verify which organization(s) supplied the `21,462` `RFN` rows noted `"Data sourced from another international organization"` (`Flag = 'X'`), and whether [IFASTAT](https://ifastat.org/) or other industry associations restrict downstream commercial SaaS storage, analytical derivation, or API display via member-only Data Licence Agreements.

3. **`EXT-Q3` — UNSD / UN Comtrade (`TCL`, `TCLI`, `CP`):**
   Clarify whether agricultural merchandise trade series compiled from UNSD inside FAOSTAT `TCL` / `TCLI` fall under free [UNdata Terms of Use](https://data.un.org/Host.aspx?Content=UNdataUse) or commercial/bulk [UN Comtrade License Agreements](https://www.un.org/en/about-us/terms-of-use) requiring a separate subscription or redistribution license for AgroPulse-AI.

4. **`EXT-Q4` — IMF, OECD, BCEAO, ECCB & ILO (`CP` — currently excluded as `BLOCKED`):**
   Should future scope ever revisit national/food CPI benchmarks (`CP`), written commercial-reuse clearance must be obtained directly from IMF (`copyright@imf.org`, direct terms page returned `HTTP 403` during automated check), OECD (direct page `HTTP 403`), UNCTAD, and regional central banks (`BCEAO`, `ECCB`). Until then, `CP` stays strictly excluded (`BLOCKED`).
