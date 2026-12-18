# AgroPulse-AI — Phase 3D.3: Clarification Questions for FAO & Third-Party Rightsholders

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`
**Status:** **DRAFT QUESTIONS ONLY — DO NOT SEND WITHOUT EXPLICIT AUTHORIZATION**

> [!CAUTION]
> Per Phase 3D.3 constraints, **no email or external portal inquiry has been sent**. Do NOT dispatch these questions externally until approved by Rahul / legal counsel.

---

## 1. Ready-to-Send Questions for FAO (`faostat@fao.org` / FAO Copyright & Licensing)

*Refined Principle (**STATISTICAL FLAGS ARE NOT LEGAL RIGHTS DETERMINATIONS**): Questions below strictly separate statistical provenance (`STATISTICAL_FLAG_STATUS`, `PROVENANCE_STATUS`) from ownership (`OWNERSHIP_STATUS`) and licensing (`LICENSING_STATUS`), avoiding any assumption that `Flag = 'X'` establishes ownership or denial on its own.*

1. **`FAO-Q1` — Commercial SaaS Subscriptions vs. Section 1 Commercial-Promotion Ban (Activities `D`, `F`, `H`, `I`, `L`, `N`, `O`):**
   *AgroPulse-AI is a digital agricultural platform proposing to store verified historical FAOSTAT `QCL` and `PP` series in an isolated backend database and display attributed macro production and farm-gate producer-price charts alongside domestic Indian market prices across free and paid SaaS tiers.*
   Under Section 1 (*Prohibited uses*) of the [FAO Statistical Database Terms of Use](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) (*"shall not be used for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services (s)"*), does displaying attributed FAOSTAT tables/charts inside a commercial or freemium SaaS application trigger Section 1 even if FAO's name, datasets, and logo are never used in advertisements, landing pages, or promotional claims?

2. **`FAO-Q2` — ML Model Feature Training & Commercial Forecasting Predictions (Activities `J`, `K`):**
   Does FAO treat extracting derived national macro statistics (crop yield, production volume, harvested area, annual producer price indices from `QCL` and `PP`) as input features inside machine-learning forecasting models deployed in a commercial platform as a permitted CC BY 4.0 adaptation under Sections 1, 3, and 5, and what model-card / UI attribution wording is required?

3. **`FAO-Q3` — Distinguishing `OWNERSHIP_STATUS` Across `Flag = 'X'` Series (`QCL`, `PP`, `RL`, `RFN`, `RP`):**
   Our provenance audit observed `Flag = 'X'` (*"Figure/Value from external organization"*) in five verified archives (`QCL`: `111,118` rows where `83,290` carry `Note = 'Unofficial figure'` and `27,828` carry blank `Note`; `PP`: `4,649` blank `Note`; `RL`: `9,289` blank `Note`; `RFN`: `22,699` where `21,462` cite `'Data sourced from another international organization'` and `107` cite `'Data sourced from Eurostat'`; `RP`: `7,333` including `'Taken from Eurostat sales database'`). Because `Flag = 'X'` alone does not identify the copyright owner when `Note` is blank or `'Unofficial figure'`, can FAO identify which exact series carry third-party copyright under Section 2 vs. public/non-copyrighted unofficial estimates?

4. **`FAO-Q4` — Multi-Source Provenance Badges, API Responses & Section 3/4 Compliance (Activities `H`, `N`, `O`):**
   When displaying attributed FAO-owned non-`X` `QCL` and `PP` statistics adjacent to Indian APMC mandi quotes, is displaying Section 3's citation (`FAO. [YYYY]. FAOSTAT: [Dataset Name]. [Accessed on DD Month YYYY]. [URL] Licence: CC-BY-4.0.`) plus Section 4's non-endorsement statement in UI cards, downloadable reports, and API metadata fields sufficient without additional licensing review?

5. **`FAO-Q5` — `QCL` Item `406` (`Green garlic`, `CPC '01252`) Scope for India:**
   For India (`2022–2024`: ~`387k–393k ha`, `3.21M–3.32M t`, `Flag = 'A'`), can FAO Statistics Division confirm whether Item `406` represents India's official aggregate bulb garlic production and farm-gate prices rather than strictly immature fresh-stem green garlic?

6. **`FAO-Q6` — Public API Exposition & Derived Transformation Boundary (Activities `M`, `N`):**
   Does publishing computed multi-year national averages or country-level ratios derived solely from verified non-restricted `QCL`/`PP` observations via an API violate any FAO Database Term if attribution and modification notices are included in every API payload?

7. **`FAO-Q7` — Transient Filtering & Cleanup-Before-Commit Handling of Mixed Bulk Archives (Activities `A`, `C`, `E`):**
   Because official bulk archives (`QCL.zip`, `PP.zip`, `RL.zip`) bundle series of varying provenance (`Flag = 'A'/'E'/'I'` and `Flag = 'X'`), does transient streaming that strips unresolved `Flag = 'X'` / third-party rows prior to storage and purges temporary ZIPs cleanly satisfy Section 2?

---

## 2. Targeted Clarification Questions for Third-Party Rightsholders (`RFN`, `RP`, `RFB`, `TCLI`, `TCL`, `CP`)

1. **`EXT-Q1` — Eurostat (`RP`, `RFN`, `RFB`, `TCL`, `TCLI`):**
   Under the [Eurostat Copyright Notice](https://ec.europa.eu/eurostat/help/copyright-notice) (verified `HTTP 200`, Commission Decision 2011/833/EU / CC BY 4.0), confirm whether Eurostat agricultural chemical/fertilizer (`RP` pesticide sales, `RFN` nutrient data) and trade series re-disseminated inside FAOSTAT are EU-owned under CC BY 4.0 or contain underlying Member State / private-sector third-party copyright exclusions.

2. **`EXT-Q2` — International Fertilizer Organizations / IFA (`RFN`, `RFB`):**
   Identify the partner organization(s) behind the `21,462` `RFN` rows noted `'Data sourced from another international organization'`, and clarify whether [IFASTAT](https://ifastat.org/) (whose full Data Licence Agreement is member-gated behind `ifastat.org`) or other organizations restrict commercial SaaS storage, analytical derivation, or API display.

3. **`EXT-Q3` — UNSD / UN Comtrade (`TCL`, `TCLI`, `CP`):**
   Clarify whether agricultural merchandise trade series compiled from UNSD inside FAOSTAT `TCL` / `TCLI` fall under free [UNdata Terms of Use](https://data.un.org/Host.aspx?Content=UNdataUse) (`HTTP 200`) or commercial/bulk [UN Comtrade License Agreements](https://www.un.org/en/about-us/terms-of-use) requiring a separate subscription/redistribution license for AgroPulse-AI.

4. **`EXT-Q4` — IMF, OECD, BCEAO, ECCB & ILO (`CP` — currently `BLOCKED`):**
   Should future scope ever revisit national/food CPI benchmarks (`CP`), direct verification & commercial-reuse clearance must be obtained from IMF (`copyright@imf.org` — terms page returned `HTTP 403` during automated check), OECD (`HTTP 403`), UNCTAD, and regional central banks (`BCEAO`, `ECCB`). Until then, `CP` remains strictly `BLOCKED`.
