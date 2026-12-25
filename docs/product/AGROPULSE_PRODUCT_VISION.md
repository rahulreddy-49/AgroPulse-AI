# AgroPulse-AI — Product Vision & Platform Definition

**Baseline Commit:** `96a18025cf9bd3681b6ba6a4f3ee810987314c8d` (`main`, Milestone 6.3 accepted)
**Document Classification:** Product Planning Blueprint Only (No Code, Schema, Model, or Figma Changes)

---

## 1. Platform Identity

- **Product Name:** AgroPulse-AI
- **Positioning:** **Global Agricultural Decision Intelligence Platform**
- **Core Promise:** **From agricultural data to smarter decisions.**
- **Initial Product Reality & Progressive Horizon:**
  - AgroPulse-AI already possesses a multi-country architectural foundation (`252` ISO country/territory entries, `198` canonical crops, isolated external international benchmark tables, and React/FastAPI route separation).
  - Genuine, verified daily/historical spot price depth currently centers on **India (`12,427` AGMARKNET rows across `20` states/UTs)** plus **European Commission Cereal Prices (`2,269` rows across `5` countries)**, **World Bank Pink Sheet monthly global benchmarks (`2,836` rows)**, and **NASA POWER daily gridded agroclimatology (`10,285` rows across `7` anchor markets)**.
  - Global expansion follows **honest country-by-country verified onboarding**—never fabricating domestic mandi coverage where only ADM0/ADM1 boundaries or international commodity benchmarks exist.

---

## 2. Strategic Differentiation & Non-Negotiable Trust Principles

Agricultural stakeholders face two recurring platform failures: (1) fragmented single-purpose tools (separate price portals, weather apps, advisory helplines, and farm calculators), and (2) opaque "black-box AI" products that hallucinate live crop prices, blend wholesale and export units, or extrapolate synthetic predictions across missing markets.

AgroPulse-AI differentiates itself through **five invariant engineering & product principles**:

1. **Strict Provenance & Truth Separation:** Every price, forecast, weather observation, and AI recommendation carries explicit source classification (`LIVE_MARKET_PRICE`, `HISTORICAL_OBSERVATION`, `MODEL_PREDICTION`, `ESTIMATED_VALUE`, `SYNTHETIC_DEMO_DATA`). Placeholder/demo modules (`?mode=demo`, legacy `/predict` RF v2.0/v2.1, `/api/ai/detect-disease`, `/api/ai/market-arbitrage`) are never misrepresented as verified official reality.
2. **Causal & Unit Discipline:** Forecasts strictly enforce past-only walk-forward evaluation (`h=1, 3, 7` steps), `(crop, market, variety, grade)` isolation, eligibility gating (`>=50` observations, `<=14`-day tail gap rule, `>=20` validation origins), and strict unit/currency boundaries (`INR/quintal`, `EUR/tonne`, `USD/mt`, `USD/kg`).
3. **Honest Empty & Partial States:** When a mandi lacks verified coordinates (`2,228 / 2,361`), a crop lacks sufficient observations (`138 / 153` linked series), or external rights are unapproved (`FAOSTAT = BLOCKED_PENDING_CLEARANCE`), the interface states the exact boundary clearly instead of substituting zero or synthetic curves.
4. **India Depth + Unified Ecosystem:** Combines everyday farmer utility (**Kisan Suvidha** workflows: weather alerts, plant protection, soil health guidance, input dealers, storage/cold chains, veterinary & insurance/scheme navigation) and structured trade intelligence (**e-NAM** workflows: lot prep, quality/grade norms, discovery, transport/warehousing, price comparison—distinctly separating info/prep from regulated financial transactions) within one platform.
5. **Decision Intelligence First:** Connects market price history, weather windows, soil/crop protection, farm economics, and provenance-grounded AI guidance directly into actionable farmer/trader decisions (`when to sell`, `which mandi`, `harvest timing`, `input budgeting`).

---

## 3. Target Audiences

| Audience | Core Needs | Primary Platform Surfaces |
| :--- | :--- | :--- |
| **Farmers** | Understand fair mandi prices today & trends, check farm weather & disease risk, find nearby inputs/soil labs/cold storage, access scheme & insurance info, plan profitable harvest/sales in simple local language. | My Agricultural Workspace (`/dashboard`), Forecasts (`/forecasts`), Crop Protection, Soil/Inputs/Storage, Weather, Schemes, AI Tutor |
| **Traders** | Compare multi-mandi price spreads and net margins after transport, verify variety/grade pricing, inspect lot/assaying/e-NAM readiness, track arrivals/supply shifts. | Market Intelligence, Marketplace Discovery & Lot/Arbitrage Tools, Forecasts (`/forecasts`), Global Explorer (`/explorer`) |
| **Farmer Producer Organizations (FPOs)** | Aggregate member produce batches, coordinate bulk cold storage & transport logistics, advise groups on crop mix and pooled mandi dispatch timing, track scheme/procurement eligibility. | FPO Workspace Tools, Market Intelligence, Storage & Logistics Directory, Scheme Guidance, Weather & Crop Planning |
| **Agricultural Businesses (Agri-Inputs, Processors, Exporters)** | Monitor regional commodity price trends, supply-zone seasonality, export/international benchmark spreads (EC/World Bank), and geo-administrative coverage. | Global Explorer (`/explorer`), International Benchmarks, Statistical Forecasts (`/forecasts`), Climate & Crop Risk Views |
| **Researchers** | Inspect verified multi-country observations, statistical backtest metrics (`MASE`, `MAE`, `p10–p90`), geography/crop crosswalks, data completeness gaps, and methodology provenance without leakage. | Data Explorer (`/explorer`), Forecasts Methodology & Series Coverage (`/forecasts`), Market Completeness (`/market/coverage`), Research Data Access |
| **Agricultural Advisors / Extension Officers** | Diagnose field risks using verified localized climate/agronomy data, review farmer context, explain crop-stage advisories, and escalate uncertain disease/soil cases safely. | Advisor / Field Intelligence View, AI Strategy Tutor, Weather & Soil Intelligence, Plant Protection Reference |
| **Platform Administrators** | Monitor service/DB readiness, ingestion runs, quarantine logs, rate-limit health, legal gating (`FAOSTAT`, `CEDA`), and authorized CSV model administration (`ADMIN_API_KEY`). | Administration Workspace, Ingestion Audit, Readiness Health (`/health`, `/health/ready`), CSV Data Lab (`/upload`) |

---

## 4. Product Success Model

AgroPulse-AI's success is measured by **trustworthy decision coverage**, not vanity row counts or synthetic accuracy metrics:
- **Zero Provenance Leakage:** `100%` of charts, cards, and AI answers distinguish verified historical data, causal estimates, live external APIs, and heuristic simulations.
- **Decision Completeness:** Covering all `13` Kisan Suvidha utility categories, `18` e-NAM digital marketplace lifecycle capabilities, global commodity/climate/economic analytics, and `7` role journeys through a single coherent IA.
- **Honest External Boundaries:** Never claiming direct government transaction execution, live soil-lab booking, or regulated trading without explicit official API integration and authorization.
