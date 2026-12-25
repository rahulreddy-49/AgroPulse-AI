# AgroPulse-AI — Agricultural Feature Master Blueprint

**Baseline Commit:** `96a18025cf9bd3681b6ba6a4f3ee810987314c8d`
**Audit Principle:** Every existing feature below was verified directly against `frontend/src/`, `backend/main.py`, `backend/services/`, and read-only SQLite tables (`backend/data/agropulse_market.db`). No feature is assumed implemented from component names alone.

---

## 1. Comprehensive Existing Feature Audit

### Status Definitions
- **IMPLEMENTED AND VERIFIED:** End-to-end wired, tested cleanly in automated suites and live verification with truthful provenance.
- **IMPLEMENTED WITH LIMITATIONS:** Functional and verified on supported paths, constrained by data density, geocoding coverage, compute latency, or external quota limits.
- **DEMO OR SIMULATED:** Deterministic formula/heuristic/mock output intentionally labeled `SYNTHETIC_DEMO_DATA` or `heuristic_simulation`.
- **PARTIALLY IMPLEMENTED:** Scaffolding, backend table, or static sub-workflow exists, but full end-to-end user capability or verified real-data backing is incomplete.
- **NOT IMPLEMENTED:** No production implementation exists in current repository.
- **BLOCKED BY DATA OR EXTERNAL ACCESS:** Technically designed or discovered, but halted due to missing legal clearance or absent API authorization.

### 1.1 Existing Frontend & End-to-End Capability Matrix

| Feature | Frontend Route / Component | Backend Endpoint / Service | Database / Dataset Dependency | Actual Data Source | Classification | Current Limitations & Supporting Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Landing Page** | `/` (`LandingPage.tsx`) | Optional `/health` indirect; `ipapi.co` client hint | None required | Static UI + optional browser IP hint fallback | `IMPLEMENTED AND VERIFIED` | Clean route navigation to `/dashboard`, `/explorer`, `/forecasts`; `milestone5Stabilization.test.mjs` verified direct `/forecasts` routing & CLS stability. |
| **Enterprise Dashboard Shell** | `/dashboard` (`Dashboard.tsx`) | `/market-price`, `/market/recommended-series`, `/external/benchmarks` | `market_observations`, `international_commodity_benchmarks` | AGMARKNET SQLite + EC/World Bank benchmarks (+ `?mode=demo` explicit sandbox) | `IMPLEMENTED WITH LIMITATIONS` | `3,120` verified-linked observations cover mostly Wheat/Turmeric; selected unlinked crops/mandis return empty series or opt-in demo fallback; `Slow 3G` 15s axios timeout noted on heavy initial load during QA. |
| **Market Intelligence Charts & Presets** | `MarketCharts.tsx`, `BenchmarkReferenceCards.tsx` | `/market-price`, `/market/coverage`, `/external/benchmarks`, `/market/observations` | `market_observations` (`12,427` rows), `international_commodity_benchmarks` (`5,105` rows) | Official AGMARKNET (`INR/qtl`), EC Cereals (`EUR/tonne`), World Bank (`USD/mt`, `USD/kg`) | `IMPLEMENTED WITH LIMITATIONS` | Supports Daily History, Monthly Avg, Price Spread, single-point bar; arrival quantities unavailable in AGMARKNET `data.gov.in` API; EC covers 5 EU states (`2,269` rows); WB global (`2,836` rows). Verified in `dataProvenance.test.mjs`. |
| **Statistical Crop Price Forecasts** | `/forecasts` (`StatisticalForecastPage.tsx` + `components/forecast/*`) | `/forecast/statistical/coverage`, `/series`, `/{market_id}/{crop_id}` (`statistical_forecast_service.py`) | `market_observations` (`3,120` linked rows across `153` series) | AGMARKNET historical (`35985678-0d79-46b4-9ed6-6f13308a1d24`) | `IMPLEMENTED WITH LIMITATIONS` | Only `12 / 153` series qualify at `h=1,3` (`11 / 153` at `h=7`; `138` insufficient `<50` obs, `3` gap-excluded); recomputes walk-forward backtest on read (`p95 ~595ms @10c`, `1.86s @20c`); verified by `statisticalForecast.test.mjs`. |
| **Legacy ML Crop Price Predictor** | `PredictionCard.tsx` (`/dashboard`) | `POST /predict` (`ml_service.py`, `crop_price_v2.joblib`, rate-limited `30/min`) | Local `.joblib` artifacts (`v2.1.0` uploaded synthetic-format CSV) | Synthetic formula-generated / legacy CSV (labeled `is_synthetic=true`) | `DEMO OR SIMULATED` | Real-data ML training is not authorized; features (`rainfall, temp, demand, region_id`) do not learn from real AGMARKNET variety-grade series; rate-limit protected (`6.3`). |
| **Weather & Climate Intelligence** | `WeatherPanel.tsx`, `WeatherGraphs.tsx` (`/dashboard`, `/forecasts`) | `GET /weather` (`weather_service.py`, `10m` TTL), `GET /weather/history` (`external_data_repository.py`) | `weather_daily_observations` (`10,285` NASA POWER rows) | Live Open-Meteo API + NASA POWER (`PRECTOTCORR`, `GWETROOT`) + offline fallback simulator | `IMPLEMENTED WITH LIMITATIONS` | NASA POWER only covers **`7` distinct markets** (`2025-11-01`–`2026-12-15`) and is gridded (`is_direct_station_measurement=false`), not direct station telemetry; fallback simulator badged `SYNTHETIC_DEMO_DATA`. |
| **GeoSpatial Intelligence Center** | `GeoIntelligenceMap.tsx` (`/dashboard`) | `/crops/registry`, `/geo/markets`, `/market/observations`, `/external/weather/daily` | `agricultural_markets`, `weather_daily_observations`, `market_observations` | SQLite geo/market tables + NASA POWER + OSM/Esri/EOX true-color tiles | `IMPLEMENTED WITH LIMITATIONS` | Only `133 / 2,361` markets have verified lat/lng; NDVI intentionally disabled (true-color satellite only); Milestone 6.2 (`81ccfcb`) fixed `AbortError`/stale-race guards. |
| **Global Agricultural Explorer** | `/explorer` (`GlobalExplorerPage.tsx`, `explorer/*`) | `/geo/countries`, `/administrative-units`, `/boundaries`, `/coverage-stages`, `/geo/electoral`, `/geo/markets`, `/crops/registry`, `/market/universal-coverage` | `world_countries` (`252`), `admin_areas` (`243,716`), `boundary_geometries` (`5,714`), `electoral_constituencies` (`4,659`), `crop_registry_catalog` (`198`), `agricultural_markets` (`2,361`) | Natural Earth, geoBoundaries, India LGD, Telangana GP/village records, AGMARKNET | `IMPLEMENTED WITH LIMITATIONS` | Deep admin units (`243,689` IN + `27` across US/BR/FR/KE/AU); `234` countries have `GEOMETRY_VALIDATED` ADM0 polygons, `193` ADM1 geoBoundaries remain metadata-only (`6` geometry sets); `2,228` markets unmapped for coords. |
| **Farm Profit Simulator** | `ProfitSimulator.tsx` (`/dashboard`) | Client-side computation fed by active market/predicted price | Active UI price state | Active selected price × acres × yield − transport | `DEMO OR SIMULATED` | Uses simplified illustrative inputs without real cost-of-cultivation, seed/fertilizer/labor schedules, credit interest, or mandi cess/commission; `en-IN` INR formatting & disclaimer verified. |
| **AI Strategy Tutor** | `AITutor.tsx` (`/dashboard`) | `POST /chat`, `GET /advice` (`groq_service.py`, `gemini_service.py`, rate-limited `10/min`) | Verified AGMARKNET crop summary query in `groq_service.py` + `weather_service` | Groq REST (`llama/qwen` models) -> Gemini REST fallback -> deterministic `_local_chat_reply` / `_local_agronomic_synthesis` | `IMPLEMENTED WITH LIMITATIONS` | Reused Gemini `AsyncClient` fixed (`98684dd`), `/chat` grounded against fabricating `₹` prices, `139`/`149` unit tests pass; however live Gemini hit `4.5s` timeout (`~11.14s` `/advice` total), zero chat persistence, no voice/i18n. |
| **Crop Disease Scanner** | `DiseaseScanner.tsx` (`/dashboard`) | `POST /api/ai/detect-disease` (`ai_service.py`) | None (in-memory `DISEASES[5]`) | Deterministic filename keyword + SHA-256 byte-hash over `5` canned templates | `DEMO OR SIMULATED` | Explicit disclosure banner (`No Computer-Vision Model`) implemented; image >`10 MB` check works, but **zero real pathology CV inference exists**. |
| **Market Arbitrage Finder** | `ArbitragePanel.tsx` (`/dashboard`) | `GET /api/ai/market-arbitrage` (`ai_service.py`) | None (static `APMC_HUBS[8]`) | Seeded PRNG over `8` hardcoded hubs + static `₹0.85/qtl-km` freight estimate | `DEMO OR SIMULATED` | In-tab `CropSelector` + race guard added in Milestone 5, labeled `SYNTHETIC_DEMO_DATA`, **does not query real `market_observations`**. |
| **Data Lab (CSV Retraining)** | `DataUpload.tsx` (`/dashboard`) | `POST /upload`, `GET /sample-csv` (`rate_limited 5/min`, `require_admin_api_key`) | Writes isolated uploaded model only when valid `ADMIN_API_KEY` provided | Owner-supplied CSV (`rainfall,temp,demand,region_id,price`) | `IMPLEMENTED WITH LIMITATIONS` | Security, `5 MB` streaming cap, MIME/null-byte validation, rate limit (`5/min`), and zero browser secret persistence verified; retrains **synthetic schema only**, not real AGMARKNET time-series models. |
| **Authentication & Admin Governance** | No login UI; in-request `X-Admin-API-Key` input in `DataUpload.tsx` | `require_admin_api_key`, `GET /health*`, `GET /model-info`, `GET /external/import-runs`, `services/rate_limiter.py` | Local `.env` `ADMIN_API_KEY`, `SECRET_KEY`, optional Redis store | Server env vars + `hmac.compare_digest` + sliding-window limiter (`M6.3`) | `PARTIALLY IMPLEMENTED` | Strong single-admin key & sliding-window rate limiting on `/chat`, `/predict`, `/advice`, `/upload` (`Proxy-header` hardened); **no multi-user RBAC accounts, user auth/JWT, or admin dashboard UI**. |
| **FAOSTAT Global Food & Trade Data** | None (blocked cleanly) | Blocked (`compliance/` specs only) | `backend/experiments/compliance/` (`0` FAOSTAT rows in DB) | FAOSTAT (`QCL`, `PP`, `RL`, `RFN`, `RP`, etc.) | `BLOCKED BY DATA OR EXTERNAL ACCESS` | **`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`**; written clarification from FAO required before ingestion. |
| **Kisan Suvidha & e-NAM Transaction Workflows** | Partial info equivalents only | None for e-NAM/Kisan Suvidha APIs | None | None integrated | `NOT IMPLEMENTED` | Covered cleanly across `KISAN_SUVIDHA_COVERAGE_MATRIX.md` and `ENAM_COVERAGE_MATRIX.md`. |

---

## 2. Target Platform Capability Architecture (7 Functional Domains)

Every capability in AgroPulse-AI rolls up into seven integrated domains designed to support **all 7 user roles** without fragmented or duplicated dashboards:

### Domain A — Workspace & Personalized Intelligence
- **My Agricultural Workspace:** Country/state/district/mandi/village focus selector; followed crops (`from 198 canonical crops + discovered commodities`); followed mandis; localized recent observations; active weather alerts; saved profit/budget scenarios; decision timeline & provenance-labeled action recommendations.
- **Role-Adaptive Views:** Single responsive platform shell adapting shortcuts and action cards for Farmers, Traders, FPOs, Agribusinesses, Researchers, Advisors, and Administrators.

### Domain B — Global & Local Market Intelligence
- **Spot, Historical & Benchmark Markets:** Verified Indian mandi spot/historical prices (`AGMARKNET`), European weekly stage-segregated cereal series (`EC Agri-Food`), World Bank monthly international benchmarks (`Pink Sheet`), seasonal arrival & volatility analytics (where arrival data exists), cross-market price discovery, and country-specific market onboarding.
- **Causal Price Forecasting & Market Selection:** Past-only walk-forward baselines (`naive_last` vs `rolling_mean_3`, `p10–p90` empirical error bands) with variety/grade disambiguation, honest eligibility gates, and net-margin destination mandi comparison (`real prices minus real/transparent distance freight`).

### Domain C — Digital Marketplace & Trade Readiness (e-NAM Inspired)
- **Clear Legal Separation:** Strictly distinguishes **(1) Public Discovery**, **(2) Digital Preparation / Lot & Quality Simulation**, **(3) Future Verified Portal Deep-Links**, and **(4) Authorized Partner Integration** (online bidding, assaying certification, auction clearing, e-payment settlement — **NEVER simulated as live financial execution without official ONDC/e-NAM/APMC credentials**).

### Domain D — Farm Economics, Planning & Risk
- **Cost of Cultivation & Farm Budgeting:** Multi-input cost calculator (seed, fertilizer, labor, irrigation, machinery, transport, APMC fees/commission), revenue scenarios (pessimistic `p10` / median / optimistic `p90` when forecasts exist), break-even yield & break-even price analysis, crop-to-crop profitability comparison, and smart selling vs storage holding comparisons.

### Domain E — Weather, Climate, Soil & Agroclimatology
- **Multi-Source Weather Engine:** Live short-range weather & 7-day forecasts (`Open-Meteo` + configurable IMD weather warnings where accessible), gridded satellite agroclimatology (`NASA POWER` precipitation + root-zone soil wetness cleanly tagged non-station), crop-stage climate windows (sowing, vegetative, flowering, maturity, harvest), and extreme-weather frost/heatwave/flood alerts.
- **Soil Intelligence:** Kisan Suvidha-aligned Soil Health Card parameter interpreter (pH, EC, OC, N, P, K, S, micronutrients with fertilizer dosage math), plus verified Soil Testing Laboratory locator.

### Domain F — Crop Protection, Advisory & Ecosystem Directory
- **Crop Protection & Plant Health:** Real computer-vision pathology triage (replacing current byte-hash heuristic before clinical claims), integrated pest/disease management (IPM) reference library verified by agronomy sources, pesticide safety/PHI (pre-harvest interval) disclosures, and advisor escalation.
- **Rural Services Directory:** Input dealers (seed/fertilizer/pesticide), cold storage & dry warehouses (with fee/holding economics), veterinary hospitals, Pradhan Mantri Fasal Bima Yojana (PMFBY) crop insurance estimator & claim-window guidance, government scheme eligibility directory, and farmer helpline (Kisan Call Center `1800-180-1551` quick access).

### Domain G — Global Spatial Data Explorer, AI Copilot & Platform Administration
- **Global Data Explorer:** Country -> ADM1 -> ADM2 -> Subdistrict/Block/Mandal -> Gram Panchayat/Village -> Electoral Constituency -> Verified Market / Benchmark drill-down with geometry inspection and explicit coverage stage flags (`GEOMETRY_VALIDATED`, `SPATIALLY_LINKED`, `REGISTRY_ONLY`).
- **Provenance-Grounded AI Copilot:** Context-injected assistant with multilingual text & future browser/cloud STT-TTS voice support, crop planning & harvest-timing assistant, document/soil-card parser, strict citation/date/unit enforcement, and zero hallucinated price or scheme guarantees.
- **Administration & Governance Console:** Rate-limit telemetry, Redis/SQLite health (`/health`, `/health/ready`), ingestion & quarantine queues, CSV model management, crop/mandi mapping review, and legal dataset rights enforcement (`FAOSTAT` dual-gate register).

---

## 3. Navigation & Information Architecture Proposal

A unified **2-tier navigation architecture** eliminates duplicate dashboards while keeping farmer daily tasks 1–2 taps away and deep analytical modules logically grouped:

### Primary Top / Side Rail (`6 Core Pillars + Role Utility`)
1. **Workspace (`/` or `/workspace`)** — Role-personalized Home (`Followed crops & mandis, local weather risk, today's key alerts, quick decisions, continue saved work`).
2. **Markets & Trade (`/markets`)**
   - *Market Intelligence* (Daily/Historical Prices, Benchmarks, Spreads, Seasonal Curves)
   - *Statistical Forecasts* (`/forecasts` causal baselines & eligibility)
   - *Trade & Marketplace* (Mandi Directory, e-NAM Readiness, Transport & Logistics, Warehousing & Arbitrage)
3. **Farm & Economics (`/farm`)**
   - *Profit & Budget Simulator* (Cost of Cultivation, Break-Even, Tranche Selling)
   - *Crop Planning & Harvest Timing* (Suitability & Calendar Windows)
4. **Advisory & Field Care (`/advisory`)**
   - *Weather & Climate Risks* (Open-Meteo Live + NASA POWER Agroclimatology)
   - *Crop Protection & Disease Triage* (IPM Reference + Visual Scanner + Escalation)
   - *Soil Health & Labs* (Soil Card Interpreter + Lab Locator)
5. **Rural Services & Schemes (`/services`)**
   - *Input Dealers, Warehouses & Cold Storage*
   - *Veterinary Care, Crop Insurance & Government Schemes*
   - *Helpline & Local Expert Connect*
6. **Global Explorer & Data (`/explorer`)**
   - *Global Geo & Market Map* (`252` Countries, Boundaries, Markets)
   - *Crop Registry (`198`+) & Coverage Audits*
7. **Contextual Persistent AI Assistant (`Drawer / Split Panel / Full Page`)** — Docked quick-access button across every screen + dedicated full workspace, inheriting current `(country, region, crop, mandi, variety, grade)` context automatically.
8. **Admin / Operator Console (`/admin` — Role-Gated Only)** — Health/Redis, Rate Limits, Ingestion & Quarantine, Crop/Mandi Mapping Review, ML Data Lab (`/upload`).

### Responsive Navigation Behavior
- **Desktop (`>= 1280px`):** Collapsible left vertical navigation rail (`240px` expanded / `72px` icon rail) + sticky top context bar (`Country / Region / Crop / Mandi` switcher + Dark/Light theme + Role indicator + AI Drawer toggle).
- **Tablet (`768px–1279px`):** Compact icon rail or top bar + slide-over context filters + responsive `2-column` grids.
- **Mobile (`<= 767px`):** Bottom sticky tab bar (`5` primary destinations: `Home`, `Markets`, `Advisory`, `AI`, `More`) + top compact location/crop pill + full-height filter drawer (`<= 48px` tap targets, zero horizontal overflow at `320px`).

---

## 4. Cross-Document Architecture Map

| Blueprint Document | Scope |
| :--- | :--- |
| [AGROPULSE_PRODUCT_VISION.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/AGROPULSE_PRODUCT_VISION.md) | Positioning, core trust invariants, audiences & success model |
| [AGROPULSE_FEATURE_MASTER_BLUEPRINT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/AGROPULSE_FEATURE_MASTER_BLUEPRINT.md) | Complete existing audit (`16` subsystems) + target architecture + unified IA |
| [KISAN_SUVIDHA_COVERAGE_MATRIX.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/KISAN_SUVIDHA_COVERAGE_MATRIX.md) | All `13` Kisan Suvidha farmer service workflows, API constraints & offline needs |
| [ENAM_COVERAGE_MATRIX.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/ENAM_COVERAGE_MATRIX.md) | All `18` e-NAM digital marketplace workflows with strict legal/auth boundaries |
| [GLOBAL_DATA_API_REGISTER.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/GLOBAL_DATA_API_REGISTER.md) | Source-by-source API, license, verification & fallback register |
| [USER_ROLES_AND_JOURNEYS.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/USER_ROLES_AND_JOURNEYS.md) | 7 distinct role journeys + shared `My Agricultural Workspace` design |
| [PRODUCT_ROADMAP_AND_PRIORITIES.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/PRODUCT_ROADMAP_AND_PRIORITIES.md) | P0–P3 dependency-aware roadmap + MVP / V1 / Global release slicing |
| [FIGMA_DESIGN_BRIEF.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/product/FIGMA_DESIGN_BRIEF.md) | Complete UI/UX, screen inventory, components, states & provenance brief for Figma |
