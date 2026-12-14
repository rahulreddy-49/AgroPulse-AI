# AgroPulse-AI — Phase 3D.3.1: FAOSTAT Dataset Discovery & Schema Audit

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Branch / Base Commit:** `main` at `0d7209b`  
**Audit Date (UTC):** `2026-12-14` (`datasets_E.json` & bulk downloads verified `2026-12-14T16:16:36Z–16:17:11Z`)  
**Phase Mode:** **READ-ONLY DISCOVERY** — Zero ingestion code written, zero database migrations, zero model/crop/env edits, zero commits/pushes.

---

## 1. Executive Summary

- **Live Catalogue Verified:** Queried official FAOSTAT bulk catalogue `https://bulks-faostat.fao.org/production/datasets_E.json` (`HTTP 200`, `69` total official datasets).
- **Five Bulk Archives Downloaded & Parsed End-to-End (`VERIFIED_DOWNLOAD_AND_CONTENT`):**
  1. **`QCL` — Production: Crops and livestock products** (`33,921,825` bytes ZIP, `4,209,110` measured rows, `1961–2024`, `244` areas [`210` countries `Area Code < 5000` + `34` regional aggregates], `301` items, India: `26,432` rows across `186` items, `1961–2024`). **Critical schema correction:** live `QCL` CSV uses **`kg/ha`** (`Element Code 5412`), **NOT** legacy `hg/ha`, and **`94,355` missing rows** (`Flag='M'`) carry empty strings `""`.
  2. **`PP` — Prices: Producer Prices** (`11,684,078` bytes ZIP, `1,319,583` measured rows, `1991–2025`, `182` areas, `235` items). **Critical schema discovery:** `PP` contains BOTH `Annual value` (`Months Code 7021`, `943,447` rows) AND monthly quotes (`7001–7012` since 2010), **but India reports ONLY `Annual value (7021)`** (`5,665` rows across `74` nominal price items and `122` PPI index items, `1991–2025`). Element `5539` (`Producer Price Index 2014-2016 = 100`) is unitless and must never be treated as currency.
  3. **`RFN` — Fertilizers by Nutrient** (`2,030,532` bytes ZIP, `256,304` rows, `1961–2024`).
  4. **`RL` — Land Use** (`2,970,716` bytes ZIP, `421,850` rows, `1961–2025`).
  5. **`RP` — Pesticides Use** (`760,053` bytes ZIP, `104,650` rows, `1990–2024`).
- **Eight Shortlisted Archives Verified via `HEAD` & Metadata (`VERIFIED_METADATA_ONLY`):** `FBS` (`64.8 MB`), `TCL` (`273.5 MB`), `TCLI` (`535 KB`), `QI` (`16.2 MB`), `QV` (`30.3 MB`), `CP` (`2.1 MB`), `RFB` (`2.8 MB`), `ESB` (`8.0 MB`) — all returned `HTTP 200`.

---

## 2. Dataset Catalogue & Download Verification Evidence

*(Full machine-readable metadata is in [`PHASE_3D_3_1_DATASET_CATALOGUE.json`](./PHASE_3D_3_1_DATASET_CATALOGUE.json) and raw schema statistics in [`PHASE_3D_3_1_SCHEMA_ANALYSIS.json`](./PHASE_3D_3_1_SCHEMA_ANALYSIS.json).)*

| Code | Official Title | Status | Years | Rows (Measured / Catalog) | Zip Size | Recommended AgroPulse-AI Application |
|---|---|---|---|---:|---:|---|
| **`QCL`** | Production: Crops and livestock products | `VERIFIED_DOWNLOAD_AND_CONTENT` | `1961–2024` | `4,209,110` | `32.35 MB` | Country-level annual production (`t`), harvested area (`ha`), & yield (`kg/ha`) for crop supply baselines & ML macro features |
| **`PP`** | Prices: Producer Prices | `VERIFIED_DOWNLOAD_AND_CONTENT` | `1991–2025` | `1,319,583` | `11.14 MB` | Annual national farm-gate producer prices (`LCU/t`, `SLC/t`, `USD/t`) and price indices (`2014-2016=100`); long-run farm-gate reference |
| **`RFN`** | Land, Inputs and Sustainability: Fertilizers by Nutrient | `VERIFIED_DOWNLOAD_AND_CONTENT` | `1961–2024` | `256,304` | `1.94 MB` | Country NPK (`N`, `P2O5`, `K2O`) agricultural use (`t`, `kg/ha`) contextual input cost/intensity features |
| **`RL`** | Land, Inputs and Sustainability: Land Use | `VERIFIED_DOWNLOAD_AND_CONTENT` | `1961–2025` | `421,850` | `2.83 MB` | Cropland, irrigated area, organic area (`1000 ha`, `%` shares) structural land benchmarks |
| **`RP`** | Land, Inputs and Sustainability: Pesticides Use | `VERIFIED_DOWNLOAD_AND_CONTENT` | `1990–2024` | `104,650` | `0.72 MB` | Country agrochemical application intensity (`t`, `kg/ha`) |
| **`FBS`** | Food Balances (2010-) | `VERIFIED_METADATA_ONLY` | `2010+` | `5,399,213` | `64.8 MB` | National food supply / stock utilization balance macro context |
| **`TCL`** | Trade: Crops and livestock products | `VERIFIED_METADATA_ONLY` | Historical+ | `17,143,873` | `273.5 MB` | Large archive; adopt only via bounded filtered slice if bilateral/national trade balance needed |
| **`QI` / `QV`** | Production Indices / Value of Production | `VERIFIED_METADATA_ONLY` | Historical+ | `1.99M` / `3.39M` | `16.2` / `30.3 MB` | Supplementary national gross output value checks |

---

## 3. 198-Crop Coverage Crosswalk Findings

*(Complete 198-crop audit is in [`PHASE_3D_3_1_CROP_COVERAGE_CROSSWALK.json`](./PHASE_3D_3_1_CROP_COVERAGE_CROSSWALK.json). All `198` canonical crops preserved unchanged.)*

| Crosswalk Classification | Count | Examples & Rationale |
|---|---:|---|
| **`VERIFIED_EXACT_MATCH`** | **68** | `wheat` (`15`), `rice` (`27`), `maize` (`56`), `pigeonpea_tur` (`197`), `lentil_masoor` (`201`), `soybean` (`236`), `groundnut` (`242`), `cotton` (`328 Seed cotton, unginned`), `sugarcane` (`156`), `tea` (`667 Tea leaves`), `coffee` (`656`), `black_pepper` (`687`) |
| **`AMBIGUOUS_AGGREGATE_ITEM`** | **54** | All `8` distinct Indian millets collapsed into `79 Millet`; Desi/Kabuli `chickpea` collapsed into `191`; `moong`/`urad`/`moth`/`rajma` merged in `176 Beans, dry`; `mango`/`guava`/`mangosteen` merged in `571`; `coriander`/`cumin`/`fennel` merged in `711`; Indian gourds grouped in `394`; `carrot` & `turnip` in `426` |
| **`UNRESOLVED_BASKET_OR_DERIVATIVE`** | **38** | Indian vegetables (`amaranthus`, `radish`, `drumstick`, `methi leaves`), regional fruits (`pomegranate`, `sapota`, `amla`, `lychee`), spices (`turmeric`, `ajwain`, `saffron`) grouped into `n.e.c.` baskets (`463`, `603`, `723`), plus semi-processed `copra` |
| **`NOT_COVERED_IN_FAOSTAT_QCL_PP`** | **38** | All `14` fodder crops (`alfalfa`, `berseem`, `napier`, etc.), `21` medicinal/aromatic crops (`ashwagandha`, `isabgol`, `tulsi`, etc.), and `3` specialty crops (`makhana`, `water_chestnut`, `bamboo_shoot`) |
| **Total** | **198** | **Zero canonical IDs added, deleted, or merged** |

---

## 4. Price Semantics Comparison (Strict Non-Mixing Rules)

| Dimension | 1. India AGMARKNET Mandis | 2. FAOSTAT Producer Prices (`PP`) | 3. World Bank Pink Sheet | 4. EC Agri-Food Cereals |
|---|---|---|---|---|
| **Price Meaning** | Wholesale spot auction arrival prices at regulated APMCs (`min`, `modal`, `max`) | National average prices received by farmers at farm gate / first point of sale (`nominal LCU/SLC/USD`, plus `2014-2016=100` PPI) | Global international export / spot / nearby-futures reference benchmarks (FOB/CIF) | EU Member State weekly cereal market quotes across explicit supply stages |
| **Geographic Scope** | Mandi / District / State (`IN`) | Country-level national aggregate | Global benchmark ports / origin grades | Individual EU Member States (`FR`, `DE`, `ES`, `IT`, `PL`, etc.) & port/region markets |
| **Frequency** | Daily arrival-date observations | Annual (`7021`, `1991–2025`; India has ONLY annual) & monthly (`7001–7012` for some non-India countries since 2010) | Monthly (`1960M01–2026M11`) | Weekly (`beginDate`–`endDate`, `weekNumber`) |
| **Currency & Unit** | `INR / quintal` (`100 kg`) | `LCU / tonne`, `SLC / tonne`, `USD / tonne` (nominal), or unitless Index | `USD / mt` (`1000 kg`) and `USD / kg` | `EUR / tonne` |
| **Market Stage** | Primary wholesale auction (mandi) | Farm gate / point of initial sale | International port / exchange benchmark | `7` distinct stages (`Price at farm gate`, `Rendu Port - Delivered`, `FOB`, `Departure from silo`, etc.) |
| **Key Limitations** | Irregular daily sampling, missing small mandis; zero direct join to `2,234` un-geocoded markets | National annual averages mask intra-year volatility & sub-national variation; India stops at annual level; lags real-time markets by 1–2 years | Cannot represent local farm-gate or Indian APMC spot prices | EU market structure/currency (`EUR`) only; marketing-year `weekNumber` 53/1 overlap |

**Hard Rule:** These four series **must NEVER** be merged into one `price` column or labeled interchangeably. Annual FAOSTAT `PP` values **must NEVER** be displayed as live or current mandi prices.

---

## 5. Licensing Audit (`PHASE_3D_3_1_LICENSE_AUDIT.json`)

- **Verified Pages:** `https://www.fao.org/contact-us/terms/db-terms-of-use/en/` (`HTTP 200`) & `https://www.fao.org/contact-us/terms/en/` (`HTTP 200`).
- **License:** **Creative Commons Attribution 4.0 International (`CC BY 4.0`)**, complemented by the **FAO Statistical Database Terms of Use** (FAOSTAT explicitly listed in Annex 1).
- **Commercial & Redistribution Permissions:** CC BY 4.0 permits commercial and non-commercial adaptation/redistribution **subject to FAO's Additional Terms**, which strictly prohibit:
  1. Using datasets in conjunction with **promotion of a commercial enterprise, product, or service**, or stating/implying FAO endorsement.
  2. Falsifying/misrepresenting dataset content or attempting de-anonymization.
  3. Redistributing third-party-owned subsets without verifying third-party terms (`Flag = 'X'` rows carry *Value/Figure from external organization*).
- **Required Citation Format:** `FAO. [YYYY (year of last update)]. [Name of database: Name of dataset OR Name of database]. [Accessed on [DD Month YYYY]]. [URL] Licence: CC-BY-4.0.`

---

## 6. Unresolved Issues & Risks

1. **Historical `QCL` Multi-Domain Contamination:** `QCL` contains livestock stocks, meats, dairy, and processed oils/sugar alongside raw crops (`301` items total), plus `34` supranational `Area Code >= 5000` aggregates (`World`, `Asia`, etc.). Any future ingestion must strictly allowlist verified `Item Code` & country codes (`< 5000`).
2. **`Flag = 'M'` Empty Strings vs `0.0`:** `94,355` empty strings (`""`) in `QCL` denote unavailable/non-applicable values (`Flag='M'`) and must never be cast to `0.0`. (Zero `Value` rows like Afghanistan almonds `1961–1963` have explicit `0.000000` + `Flag='A'`.)
3. **India Nominal vs Index Separation in `PP`:** India has `5,665` `PP` rows (`4,270` index rows `5539` vs `465` nominal currency rows each for `LCU`, `SLC`, `USD`). Future queries must filter strictly by `element_code` (`5530`/`5531`/`5532` vs `5539`).
4. **Third-Party Copyright Subsets (`Flag = 'X'`):** `111,118` rows in `QCL` and `4,649` rows in `PP` carry `Flag='X'` (`Figure from external organization`). Automated ingestion should retain `flag` verbatim so third-party subsets remain auditable under FAO Section 2 Terms.
5. **`LCU` vs `SLC` Transitions:** Currency redenominations cause `LCU` (nominal local currency of the year) and `SLC` (Standard Local Currency, linked to latest local denomination) to diverge in countries that changed currencies (`Zimbabwe`, `Eurozone` pre-1999, etc.). For India (`INR`), `LCU` and `SLC` coincide cleanly (`29485.0` vs `29485.0` verified in `2001`), but schema must keep `element_code` (`5530` vs `5531` vs `5532`) distinct!
