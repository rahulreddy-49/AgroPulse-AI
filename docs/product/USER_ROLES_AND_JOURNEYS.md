# AgroPulse-AI — User Roles, Shared Workspace & AI Intelligence Specification

**Baseline Commit:** `96a18025cf9bd3681b6ba6a4f3ee810987314c8d`

---

## 1. Shared Core: "My Agricultural Workspace"

Rather than building isolated mini-apps for every role, all users anchor in one contextual **`My Agricultural Workspace`** header/home surface whose saved state personalizes dashboards, alerts, and AI answers:

- **Primary Geographic Anchor:** Country (`world_countries`) -> State/Province (`ADM1`) -> District (`ADM2`) -> Optional Block/Village (`admin_areas`) -> Preferred Mandi (`agricultural_markets`).
- **Followed Crops & Specs:** Multi-crop watch list from `198`+ canonical crops including optional `(variety, grade)` focus (e.g., `Turmeric • Finger / Local` or `Wheat • Dara / FAQ`).
- **Followed Markets:** Up to N pinned nearby/destination mandis showing latest verified observation date, unit, and `"Unavailable"` disclosures honestly when uncollected.
- **Weather & Climate Strip:** Cached 7-day Open-Meteo summary + frost/rain/heat triggers + NASA POWER district wetness indicator (`when anchored`).
- **Saved Economic Scenarios & Lots:** Saved Profit Simulator / Budget sheets, pre-mandi Lot prep cards, and hold-vs-sell comparisons.
- **Decision Feed & Personalized Alerts:** Prioritized cards combining market anomalies (`rising >=5%`), rain-at-harvest alerts, and scheme/insurance deadline reminders (strictly labeled with source timestamp).
- **Persistence Architecture Note:** Currently zero user accounts exist (`local-only browser state`); personalized multi-device Workspace persistence requires adding a lightweight User/Workspace persistence layer in P1.

---

## 2. Seven User Roles & End-to-End Journeys

### 2.1 Farmer
- **Primary Goal:** Maximize net profit per acre and avoid weather/disease loss or distress selling.
- **Core Journey (`Daily Check & Sell Decision`):**
  1. Opens Workspace -> immediately sees today's/latest verified local mandi price + causal 1–7 day direction (`when eligible`), 7-day spray/harvest rain alert, and Crop Stage reminder.
  2. Receives harvest bid offer at gate -> opens **Bid / Arbitrage Comparator** -> sees nearby mandis' net prices after tractor/truck cost (`e.g. hold vs dispatch`).
  3. Spots leaf spots -> captures leaf photo + 3 quick symptoms in **Plant Health Triage** -> sees suspected risk/uncertainty, biological/chemical safe spray PHI info, and one-tap **Helpline / KVK Escalation**.
  4. Plans next season -> enters Soil Health Card values in **Soil Lab / Fertilizer Calculator** + tests **Crop Planning & Break-Even Budget** + checks **PMFBY / PM-KISAN Scheme Checklist**.

### 2.2 Trader
- **Primary Goal:** Source quality lots efficiently across mandis and capture genuine cross-market spreads net of freight/mandi fees.
- **Core Journey (`Cross-Mandi Sourcing & Quality Spread`):**
  1. Filters Markets by commodity + specific `(variety, grade)` across multiple districts/states (`Market Intelligence` + `/explorer`).
  2. Compares historical price dispersion (`min / modal / max`), volatility index, and causal 3-step/7-step forecasts.
  3. Evaluates **Inter-State & Intra-State Spread Matrix** net of truckload cost (`10 MT` rates) and warehousing holding cost, while inspecting verified mandi coordinates & onboarding rules (`e-NAM` unified license reminders).

### 2.3 Farmer Producer Organization (FPO)
- **Primary Goal:** Aggregate small farmer lots cleanly to unlock volume pricing, institutional buyers, cold-storage financing (`e-NWR`), and FPO subsidy grants.
- **Core Journey (`Batch Aggregation & Collective Dispatch`):**
  1. Logs member produce lots (`Prep Workflow`: Crop, Variety, Grade estimate, Bags, Quintals, Village).
  2. Compares selling immediately vs pooling `10 MT` transport to higher-paying regional mandi vs booking WDRA cold storage + e-NWR financing guidance.
  3. Tracks member Fertilizer/Seed bulk requirements and applicable **FPO Equity Grant / Cold-Chain Subsidy Schemes**.

### 2.4 Agricultural Business (Input Suppliers, Processors, Exporters)
- **Primary Goal:** Monitor regional supply zones, global benchmark parity (`EC Agri-Food`, `World Bank`), seasonal price volatility, and procurement footprints.
- **Core Journey (`Regional Supply & Benchmark Analysis`):**
  1. Uses **Global Explorer (`/explorer`)** to inspect country-by-country admin divisions, market clusters, and verified coordinate hubs.
  2. Compares Indian domestic commodity trends (`INR/qtl`) alongside European (`EUR/tonne`) and World Bank (`USD/mt`) series cleanly segregated by stage and unit.
  3. Evaluates climate risk (`NASA POWER` rainfall deficits/excess) in core procurement districts.

### 2.5 Researcher
- **Primary Goal:** Audit genuine empirical agricultural data, geographic granularity, causal statistical forecasts, and strict data-provenance boundaries.
- **Core Journey (`Leakage-Free Verification & Coverage Audit`):**
  1. Inspects `/forecasts` **Series Coverage Summary** (`3,120` linked rows, `153` series, `12` eligible at `h=1,3`, `138` insufficient, `3` gap-excluded) and **Method Transparency** (`MAE`, `MASE`, `p10–p90`, 1% conservative naive tie rule).
  2. Inspects `/market/coverage`, `/explorer` **Crop Universe (`198` crops)**, **Country Coverage Stages (`252` entries)**, and external provenance disclosures (`NASA POWER gridded != sensor`, `FAOSTAT = BLOCKED_PENDING_CLEARANCE`).

### 2.6 Agricultural Advisor / Extension Officer
- **Primary Goal:** Give scientifically accurate, stage-appropriate agronomic advice backed by hyperlocal weather, soil data, and verified labels.
- **Core Journey (`Field Consultation & Triage`):**
  1. Switches Workspace district/village to advise a visiting farmer.
  2. Reviews 7-day weather & NASA POWER soil-wetness history alongside **Soil Card N/P/K recommendations** and **IPM Pest Labels (with PHI)**.
  3. Uses **AI Agronomy Assistant** to synthesize structured bullet guidance citing verified inputs, escalating uncertain pathology to KVK lab testing.

### 2.7 Platform Administrator
- **Primary Goal:** Maintain data accuracy, security boundaries, zero secret leaks, reliable multi-worker readiness, and strict legal compliance.
- **Core Journey (`Operations, Ingestion & Compliance Governance`):**
  1. Monitors `/health`, `/health/ready`, Redis/rate-limit telemetry (`M6.3`), and Gemini/Groq cooldown status (`M6.1`).
  2. Inspects AGMARKNET & external ingestion runs (`/external/import-runs`), quarantine/rejected observations, and unmapped crop/mandi queues.
  3. Authorizes controlled CSV operations via `ADMIN_API_KEY` (`/upload`) and enforces `FAOSTAT` dual-gate clearance logs (never enabling blocked datasets silently).

---

## 3. Complete AI & Differentiating Feature Specifications

**Truth & Safety Invariant:** AI outputs must **NEVER** fabricate spot prices, synthetic weather, guaranteed yields, scheme payouts, or unverified diagnoses. All grounded answers expose **source name, observation date, currency/unit, key assumptions, and missing-data disclosures**.

| # | AI Feature | Implementation Status Today | Inputs Required | Model / Service Dependencies | Verified Data Dependencies | Output Structure | Uncertainty, Safety & Escalation Rules |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Agricultural AI Assistant** | `IMPLEMENTED WITH LIMITATIONS` (`/chat`, `/advice`, Groq -> Gemini -> rule fallback) | User question + active Workspace context (`country, location, crop, weather, verified demand status`) | Groq/Gemini REST (`httpx` managed `M6.1`) + deterministic fallback engine (`_local_chat_reply`) | Live Open-Meteo `/weather`, AGMARKNET summary SQL (`verified_official` rows) | Concise structured guidance + explicit `provider` attribution (`groq`/`gemini`/`rule_based_fallback`) + `"Unavailable"` market honesty | Hard rule against citing unverified `₹` spot prices or `/10` scores; degrades gracefully cleanly inside bounded `11s` budget. |
| **2** | **Multilingual Voice Support** | `NOT IMPLEMENTED` | Spoken farmer query (Hindi, Telugu, Marathi, Punjabi, Tamil, Kannada, English, etc.) + locale | Speech-to-Text (`Bhashini`/Whisper) + Text-to-Speech + i18n glossary (`REQUIRES_INVESTIGATION`) | Multilingual verified `crop_registry_catalog` aliases (`local_names`) | Audio playback + translated plain text + tap-to-verify cited price/weather card | Confirmation chip showing transcribed crop/mandi before executing search; fallback text input offline. |
| **3** | **Crop Image Diagnosis** | `DEMO OR SIMULATED` *(Byte-hash over `5` canned templates; NO CV model active)* | Leaf/stem photo (validated JPG/PNG/WEBP <=`10 MB`) + crop type + symptom answers | Real trained plant-pathology CV classifier (`ONNX`/`PyTorch` future) — **must replace current heuristic** | Expert-curated PlantVillage + regional Indian field-image validation set | Top-2 probable issues + calibrated confidence band + visual match explanation | If confidence `<0.70` or blurred/untrained crop -> refuse confident diagnosis, recommend KVK lab sample + safe cultural hygiene; ban dangerous chemical prescription without human review. |
| **4** | **Pest & Disease IPM Engine** | `NOT IMPLEMENTED` *(Target pairing with Diagnosis #3)* | Crop + growth stage + diagnosed/suspected pest/disease + region | Rule/retrieval engine over verified agronomy tables (`LLM` explanation layer only) | Structured ICAR / CIB&RC approved label dosages & PHI dataset (`REQUIRES_INVESTIGATION`) | Stepwise IPM: (1) Cultural/Mechanical, (2) Biological, (3) Labeled Chemical options w/ PHI days & PPE | Never permit LLM to invent chemical active ingredients or dosage rates; pull dosages strictly from deterministic approved database! |
| **5** | **Crop Planning Assistant** | `NOT IMPLEMENTED` | Location/soil profile (`pH, N/P/K`), season (`Kharif/Rabi/Zaid`), irrigation access, risk tolerance | Multi-factor agronomic & historical price scoring + LLM summary | `NASA POWER` moisture/rain history + ICAR suitability matrix + historical AGMARKNET volatility | Ranked `3–5` suitable crop options showing water need, growing days, historical mandi volatility & break-even | Disclose explicitly that future market prices are uncertain and crop failure/weather risks remain. |
| **6** | **Farm Profit Intelligence** | `DEMO OR SIMULATED` *(Simple Revenue − Transport UI math in `ProfitSimulator.tsx`)* | Area, crop, expected yield range, cost schedule (seed/fert/labor/power), transport rate, storage fees | Deterministic accounting engine + optional statistical `p10–p90` scenarios + LLM narrative | Verified mandi prices (`market_observations`) + `/forecast/statistical/*` intervals (`when eligible`) | Breakdown card: Cash Cost, Gross Revenue (`p10`/`Modal`/`p90`), Net Profit, Break-Even Yield & Break-Even Price (`₹/qtl`) | Clearly label user-entered cost assumptions vs verified historical price anchors; warn if series uses fallback assumptions. |
| **7** | **Harvest Timing Intelligence** | `NOT IMPLEMENTED` | Crop sowing date / maturity window + location + local mandi trend | Agronomic GDD/maturity rules + Open-Meteo 7d rain/humidity + causal 1–7d market forecast | Open-Meteo live 7-day precip/wind + `/forecast/statistical/*` (`naive`/`rolling_mean_3`) | Recommended harvest window (`Harvest Now / Wait 2–4 Days / Rush Before Rain`) with weather vs storage spoilage risk | Never recommend delaying harvest into forecast heavy rain (`>=15mm`) solely for speculative price gain; prioritize crop preservation first. |
| **8** | **Smart Selling & Bid Evaluator** | `NOT IMPLEMENTED` *(Static `ArbitragePanel` exists as `SYNTHETIC_DEMO_DATA`)* | Farmer crop/variety/grade, lot weight (qtl), optional offered bid (`₹/qtl`), home mandi + max travel radius | Deterministic Net-Margin Optimizer + verified forecast check + LLM summary | Verified `market_observations` (`<=7d` freshness filter) + `agricultural_markets` coordinates (`133 -> 2,361`) | Rank: Hold/Sell decision, Offered Bid vs Local Modal delta (`%`), top reachable mandis net of freight/mandi fees | Exclude mandis with stale (`>14d`) prices or missing coordinates cleanly instead of guessing freight or price! |
| **9** | **Real Market Arbitrage Detection** | `DEMO OR SIMULATED` *(Hardcoded 8 `APMC_HUBS` PRNG today)* | Crop, `(variety, grade)` focus, origin district/state, freight assumption (`₹/qtl-km`) | Deterministic spatial graph spread engine replacing static `APMC_HUBS` | `market_observations` joined on `canonical_market_id` + `agricultural_markets` geo coords | Top verified regional & inter-state spread pairs with fresh observation dates, transport deductions & ROI | Refuse to pair incompatible grades (`FAQ` vs `Grade-A`) or mix currencies (`USD` vs `INR`). |
| **10** | **Hyperlocal Farm Intelligence** | `PARTIALLY IMPLEMENTED` *(Telangana LGD mandals/villages imported in SQLite; field polygon measurer on Leaflet)* | Pin/polygon coordinates or LGD Village/Mandal ID | Spatial containment lookup (`admin_areas` + `boundary_geometries`) + gridded NASA/Open-Meteo point query | `admin_areas` (`243,716`), `boundary_geometries` (`5,714`), Open-Meteo, NASA POWER (`7` markets -> expand) | Unified localized card: Panchayat/District context, polygon hectare area, local weather + gridded agroclimatology & nearest verified mandis | Disclose gridded satellite resolution (`NASA POWER` ~0.5° grid != on-farm sensor) & polygon-only area estimation. |
| **11** | **Agricultural Document Understanding (SHC / Mandi Receipt)** | `NOT IMPLEMENTED` | Photo/PDF of Soil Health Card (`N/P/K/pH`) or APMC weighment/auction slip | OCR / Structured Vision Extraction (`schema-validated`) | Canonical `crop_registry_catalog`, `SHC` threshold tables, mandi catalog | Structured editable form pre-filled with extracted fields + human-confirmation step before saving | Always require explicit user verification/edit of OCR numbers before running fertilizer dosage or financial ledger calculations! |
| **12** | **Research & Policy Assistant** | `PARTIALLY IMPLEMENTED` *(`/forecasts` methodology transparency & `/market/coverage` JSON live; AI summary pending)* | Research query on crop price volatility, forecast MASE, geographic data completeness, or policy coverage | Tool-grounded RAG over SQLite audit stats + compliance metadata (`NO hallucinated statistics`) | `StatisticalForecastService`, `/market/coverage`, `/geo/coverage-stages`, external benchmarks | Cited brief with exact DB sample counts, confidence intervals, date ranges, and blocked-source disclosures (`FAOSTAT`) | Enforce strict refusal when queried dataset (`FAOSTAT`) is `BLOCKED_PENDING_CLEARANCE` — state exact missing evidence honestly. |
