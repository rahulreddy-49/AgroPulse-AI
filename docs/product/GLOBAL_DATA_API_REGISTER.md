# Global Agricultural Intelligence & Data / API Master Register

**Baseline Commit:** `96a18025cf9bd3681b6ba6a4f3ee810987314c8d`
**Audit Standard:** Every source is marked strictly with its real verification status (`VERIFIED_ACTIVE`, `IMPLEMENTED_LIMITED`, `BLOCKED_LEGAL`, `EXCLUDED_POLICY`, `REQUIRES_INVESTIGATION`, `INTERNAL_CALCULATION`). AgroPulse-AI **never** invents unverified API endpoints, agreements, or data coverage.

---

## 1. Global Feature Domains Beyond India

### 1.1 Global Market Intelligence
- **Country-Specific Markets & Historical Series:** Isolated ingestion pipelines storing `(country_iso2, currency, unit, stage_name, observation_start_date, observation_end_date)` per country without cross-converting into `INR/quintal` unless using an explicitly verified FX table.
- **International Benchmarks Active Today:**
  - EU Member State weekly cereal market prices (`EUR/tonne`, delivery stages kept separate — `2,269` rows across `5` EU countries, `2026-01-05`–`2026-12-06`).
  - World Bank Pink Sheet global monthly commodity series (`USD/mt`, `USD/kg` — `2,836` rows, `2020-01-01`–`2026-11-30`).
- **Planned Global Additions (`REQUIRES_INVESTIGATION`):** USDA AMS/NASS domestic wholesale/farm-gate series, CONAB (Brazil), ABARES (Australia), Kenya KAMIS/RATIN, Eurostat, and bilateral trade parity insights (UN Comtrade, subject to terms verification).
- **Market Arrivals & Volumes:** Currently unavailable from `data.gov.in` AGMARKNET daily/historical resources; future market onboarding must explicitly mark `arrival_qty_available = true|false`.

### 1.2 Global Farm Economics
- **Cost of Cultivation & Budgeting Engine (`INTERNAL_CALCULATION` + verified local inputs):**
  - Parameterized crop enterprise budgets (`Land prep, seed, basal/split NPK, crop protection, irrigation power, labor days, harvest/bagging, transport, mandi fee/commission`).
  - **Break-Even Price:** `(Total Cost per Acre) / Expected Yield (qtl/acre)` (clearly separating cash out-of-pocket cost vs imputed family labor/land rent).
  - **Scenario Matrix:** Combines cost budget with verified `p10` (downside), median/current modal, and `p90` (upside) market price bands when eligible.

### 1.3 Climate & Crop Intelligence
- **Short-Range Weather (`Open-Meteo`):** Live 7-day forecast + UV + wind + precipitation risk cleanly cached (`10m` TTL) globally.
- **Historical Agroclimatology (`NASA POWER`):** Daily `PRECTOTCORR` (mm/day) and `GWETROOT` (soil wetness index), strictly labeled `gridded satellite/model-derived`, `is_direct_station_measurement = false`. Currently covers `7` markets (`2025-11-01`–`2026-12-15`); expandable batch-by-batch to the remaining `126` geocoded markets (`31`-day safe windowing already enforced).
- **Crop Suitability & Crop-Stage Calendars (`KISAN SUVIDHA + GLOBAL`):** Sowing/harvest window overlays combining thermal/moisture bands with soil pH/EC profiles (only marked verified when matched against ICAR / national extension agronomy tables).

### 1.4 Global Data Explorer Hierarchy
Drill-down path cleanly tracks data readiness at every geographic tier (`country_coverage_stages` in SQLite):
- **Level 0 — Country (`252` entries):** `234` `GEOMETRY_VALIDATED`, `6` `SPATIALLY_LINKED`, `12` `REGISTRY_ONLY`.
- **Level 1–2 — State / District (`4,738` ADM1 + `735` ADM2 geometries):** Progressive national geometry import; `193` additional geoBoundaries ADM1 refs documented as metadata-only awaiting verified import.
- **Level 3–5 — Subdistrict / Block / Mandal / Gram Panchayat / Village (`243,716` `admin_areas`):** Deep India LGD coverage (`243,689` rows across India, including Telangana mandals/villages/GPs) + initial samples in `US (10)`, `BR (6)`, `FR (4)`, `KE (4)`, `AU (3)`.
- **Market / Benchmark Layer (`2,361` markets):** `133` coordinate-verified pins; `2,228` listed with explicit missing-coordinate disclosure.
- **Electoral Layer (`4,659` constituencies):** `543` parliamentary + `4,116` assembly boundaries kept strictly isolated from agricultural hierarchy aggregation.

---

## 2. Master Data, API & Integration Register

### 2.1 Active & Verified Sources (Currently in Repository)

| ID / Source Name | Category | Publisher / Provider | Coverage | Data Type | Access Method & Auth | License & Usage Restrictions | Refresh | History in DB | Reliability & Fallback | Verification Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGMARKNET Daily & Historical** (`9ef84268...`, `35985678...`) | Official Govt | Open Gov Data Platform India (`data.gov.in`) / MoA&FW | India (`20` states, `73` commodities) | Spot & historical wholesale mandi prices (`INR/qtl`) | HTTPS REST JSON; server `DATA_GOV_API_KEY` | NDSAP Open Data with attribution; no HTML scraping | Daily / On-demand partition ingest | `12,427` rows (`2024-06-06`–`2026-12-18`) | Upstream rate-limited / transient timeouts; quarantined validator + SQLite cache fallback | `VERIFIED_ACTIVE` |
| **EC Agri-Food Cereal Prices** | Official Regional Gov | European Commission (`api.tech.ec.europa.eu`) | EU (`5` active states ingested) | Weekly market stage cereal prices (`EUR/tonne`) | Public unauthenticated HTTPS REST JSON | EU Open Data / Commission reuse attribution; keep stages separate | Weekly | `2,269` rows (`2026-01-05`–`2026-12-06`) | Reliable; strict EUR unit isolation in `international_commodity_benchmarks` | `VERIFIED_ACTIVE` |
| **World Bank Pink Sheet** | Multilateral Open | World Bank Commodity Markets | Global (`USD/mt`, `USD/kg`) | Monthly international commodity price benchmarks | Public HTTPS XLSX download (`wb_pink_sheet`) | World Bank Open Data CC BY 4.0 w/ attribution; exclude non-crops & derivatives | Monthly | `2,836` rows (`2020-01-01`–`2026-11-30`) | High reliability; never shown as local spot mandi price | `VERIFIED_ACTIVE` |
| **NASA POWER Agroclimatology** | Govt Research | NASA Langley (`power.larc.nasa.gov`) | Global gridded (`7` markets ingested) | Daily precipitation (`mm/day`) & root wetness (`0–1`) | Public unauthenticated HTTPS REST (`31d` max window) | NASA Open Science; strict non-station gridded provenance required | Daily (batch CLI) | `10,285` rows (`2025-11-01`–`2026-12-15`) | Reliable within max `25` explicit markets; empty disclosure when unanchored | `VERIFIED_ACTIVE` |
| **Open-Meteo Weather & Geocoding** | Open Service | Open-Meteo (`api.open-meteo.com`) | Global | Live weather & 7-day forecast + district centroids | Public HTTP/HTTPS REST JSON (`10m` `TTLCache`) | Open-Meteo CC BY 4.0 non-commercial / evaluate commercial tier for scale (`REQUIRES_INVESTIGATION` at public launch) | Real-time (`10m` cache) | Live cache only | Offline fallback simulator explicitly badged `SYNTHETIC_DEMO_DATA` | `VERIFIED_ACTIVE` |
| **Global Boundaries & India LGD** | Open / Govt | Natural Earth, geoBoundaries (`CC BY 4.0`), LGD India | `252` countries (`243,716` admin units) | Admin hierarchies, ISO codes, `5,714` GeoJSON polygons | Bulk archive import -> SQLite | Preserve attribution per `source_licensing_register.json` | Periodic batch | Current snapshot | `234` validated ADM0; `193` ADM1 metadata-only | `VERIFIED_ACTIVE` |
| **Groq & Gemini AI REST Providers** | Commercial LLM API | Groq Cloud & Google AI Gemini REST | Global | NLG strategy synthesis & chat replies (`httpx` lifecycle `M6.1`) | Server `GROQ_API_KEY` + `GEMINI_API_KEY` (rate-limited `/chat` & `/advice`) | Commercial SaaS quotas (`429` cooldown + `4.5s` timeout); never invent prices | Real-time (`<=11s`) | Stateless | Deterministic built-in agronomic synthesis (`_local_chat_reply`) | `IMPLEMENTED_LIMITED` |

### 2.2 Excluded, Blocked & Planned Investigation Sources

| Candidate Source | Intended Capability | Provider | Coverage | Auth Needed | Legal / Access Status | Required Resolution Before Integration |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **FAOSTAT (`QCL`, `PP`, `RL`, `RFN`, `RP`, etc.)** | Global production, producer prices, fertilizer/land metrics | FAO (`fao.org`) | Global | Public downloads, legal gating | `BLOCKED_LEGAL` (`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`) | Obtain written FAO clarification on commercial use, AI training & `Flag = 'X'` third-party rights; enforce dual-gate + 13-stage cleanup spec. |
| **CEDA Agri-Market API** | Alternative AGMARKNET wrapper | Ashoka University CEDA | India | Bearer token | `EXCLUDED_POLICY` | Excluded due to non-commercial terms ambiguity & AGMARKNET duplicate provenance. |
| **e-NAM Public / Partner APIs** | Lot prices, arrivals, grading norms, bidding/settlement | SFAC / MoA&FW (`enam.gov.in`) | India e-NAM mandis | Unknown / Partner MOU likely | `REQUIRES_INVESTIGATION` | Verify public endpoints vs partner APIs; separate `INFO_ONLY` vs `AUTH_FINANCIAL_OP`. |
| **IMD District Agromet & Warnings** | Extreme weather alerts & AAS advisories | India Meteorological Dept | India districts | Feed/MOU check | `REQUIRES_INVESTIGATION` | Verify official RSS/API license for redistribution. |
| **Soil Health Card (SHC) & Lab Directory** | Soil testing labs + SHC API | DAC&FW (`soilhealth.dac.gov.in`) | India districts | Farmer consent / API MOU for SHC; open list check for labs | `REQUIRES_INVESTIGATION` | Confirm open download license for lab directory; keep manual entry & OCR independent. |
| **PMFBY Crop Insurance Portal** | Season crop notifications & claim rules | MoA&FW (`pmfby.gov.in`) | India districts/crops | API MOU for policy status | `REQUIRES_INVESTIGATION` | Curate public notification rules first; never fake claim submission. |
| **WDRA / NHB Cold Storage Directories** | Registered warehouse & cold chain hubs | WDRA / NHB India | India | Open portal export check | `REQUIRES_INVESTIGATION` | Verify dataset download licensing & verify coordinates cleanly. |
| **Input Dealer & Veterinary Directories** | Licensed dealers & vet hospitals | iFMS / DBTL / DAHD / State Depts | India states | Gov open-data license audit | `REQUIRES_INVESTIGATION` | Ingest only official downloadable datasets without HTML scraping. |
| **Plant-Pathology Vision Dataset / Service** | Real leaf disease classification | Academic/Internal CV Pipeline | Major crops | Model weights & validation dataset | `REQUIRES_INVESTIGATION` | Train/validate real ONNX/PyTorch vision model with uncertainty threshold; replace byte-hash placeholder. |
| **USDA AMS / NASS, CONAB, ABARES, KAMIS** | Phase 2 global spot/wholesale expansion | National agri ministries | US, BR, AU, KE | API key (`NASS`) / public REST | `REQUIRES_INVESTIGATION` | Align units, crop mappings, and license compatibility country-by-country. |
| **Verified Speech STT / TTS Engine** | Multilingual farmer voice Q&A | Bhashini (India Gov) / Web Speech / Open Whisper | Hindi, Telugu, Marathi, Punjabi, Tamil, English, etc. | API key / client capabilities check | `REQUIRES_INVESTIGATION` | Evaluate Bhashini official terms + low-bandwidth fallback before adding UI mic button. |
| **Redis / Managed Key-Value Store** | Multi-worker rate limiting & optional forecast cache | Self-hosted / Managed Redis | Backend infra | `RATE_LIMIT_REDIS_URL` | `IMPLEMENTED_PROTOCOL_UNPROVISIONED` | Provision real Redis instance for multi-worker production (`M6.3` fail-closed store adapter already implemented). |
