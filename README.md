# AgroPulse-AI — Agricultural Market Intelligence & Causal Price Forecasting Platform

**AgroPulse-AI** is a full-stack agricultural market intelligence, geospatial exploration, and crop-price analytics platform combining a **FastAPI + SQLite + Scikit-Learn** backend with a **React + TypeScript + Vite** frontend. It integrates genuine Indian AGMARKNET mandi history, global administrative/market registries, external benchmark/climate feeds (EC Agri-Food, World Bank Pink Sheet, NASA POWER, Open-Meteo), and causal past-only statistical price forecasting (`h=1, 3, 7` observation steps) alongside strict data-provenance transparency.

> **Current Status:** Development & validation complete up to isolated staging readiness (`READY_FOR_AUTHORIZED_STAGING` under strict single-worker persistence rules); **no live deployment or public release has been executed** (`DEPLOYMENT_EXECUTED = FALSE`). The project maintains a **zero-cost hosting requirement** unless explicitly authorized otherwise.

---

## 1. Problem Statement & Objectives

### Problem Statement
Smallholder farmers and agri-planners in India lack accessible tooling that clearly separates verified government mandi observations from heuristic or synthetic estimates, respects crop-variety-grade heterogeneity, prevents temporal leakage in forecasting, and avoids black-box price claims where sparse market history cannot support statistical reliability.

### Core Objectives
1. **Strict Provenance Transparency:** Explicitly label every output as `LIVE_MARKET_PRICE`, `HISTORICAL_OBSERVATION`, `MODEL_PREDICTION`, `ESTIMATED_VALUE`, or `SYNTHETIC_DEMO_DATA`.
2. **Real Market Data Pipeline:** Ingest, validate, and deduplicate genuine AGMARKNET observations and verified external benchmarks (`EC Agri-Food`, `World Bank`, `NASA POWER`) with quarantine/rejection audit trails.
3. **Causal Statistical Forecasting:** Deliver leak-free, past-only walk-forward baseline forecasts (`naive_last` vs `rolling_mean_3`) across `h=1, 3, 7` steps strictly isolated by `(crop, market, variety, grade)` with explicit eligibility gating (`>=50` observations, `<=14`-day tail gap rule, `>=20` validation origins).
4. **Global Geography & Crop Registry:** Unify a canonical `198`-crop catalog across `12` agronomic categories with `252` countries/territories, `243,716` administrative units, `5,714` boundary polygons, and `2,361` agricultural markets.

---

## 2. Key Features

- **Statistical Crop Price Forecasting (`/forecasts`):** Verified series coverage explorer, explicit `(variety, grade)` disambiguation, causal walk-forward selection between `naive_last` and `rolling_mean_3` (`1%` conservative tie rule), empirical p10–p90 out-of-sample error ranges, proportional calendar history charts, and transparent unavailable-state handling across 7 backend eligibility statuses.
- **Global Agricultural Intelligence Explorer (`/explorer`):** Hierarchical country -> admin division -> boundary polygon -> agricultural market exploration via Leaflet (`133` coordinate-verified markets mapped, missing-coordinate markets reported honestly).
- **Dashboard (`/dashboard`) & Sandbox Showcase (`?mode=demo`):**
  - Live **Open-Meteo Weather Intelligence** (`TTLCache` + automatic regional fallback clearly badged).
  - Legacy **ML Price Predictor & Profit Simulator** explicitly badged as synthetic-baseline `MODEL_PREDICTION` (`is_synthetic=true`).
  - Interactive **Location Picker**, **Spatial Overlay Map**, **Cross-Mandi Arbitrage Simulator**, **Leaf Disease Screening**, **AI Agronomy Tutor** (Groq/Gemini with rule-based fallback), and admin-key-gated **CSV Dataset Retraining**.

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React `19.2`, TypeScript `7.0`, Vite `7.3`, Tailwind CSS `4.2`, React Router `7.18`, Recharts `3.7`, React-Leaflet `5.0` (`Leaflet 1.9`, `leaflet-draw`, `leaflet.markercluster`, `leaflet.heat`), Framer Motion `12.34`, Axios `1.22`, Lucide React |
| **Backend** | Python `3.12`, FastAPI `0.136`, Uvicorn, Pydantic v2, SQLite3 (`WAL` ready), Scikit-Learn `1.8`, Pandas, NumPy, Joblib, Cachetools (`TTLCache`), HTTPX, Loguru |
| **Testing & CI** | Python `unittest` (`106` tests), Node built-in test runner `node --test` (`17` suites), TypeScript `tsc`, GitHub Actions (`ubuntu-latest`, Python `3.12` + Node `22`) |

---

## 4. System Architecture

```text
React + TypeScript SPA (Vite code-split build: 9.75 kB entry JS)
   │   ├── /            LandingPage
   │   ├── /dashboard   Legacy Predictor, Weather, Charts, Arbitrage, Disease Scanner, AI Tutor
   │   ├── /explorer    Global Geography & Market Registry Explorer
   │   └── /forecasts   Causal Statistical Forecast Dashboard (h=1,3,7)
   ▼ (HTTPS via Nginx /api/ reverse proxy or CORS-allowlisted origin)
FastAPI Backend (Single-Worker Uvicorn recommended for SQLite consistency)
   ├── /health, /health/ready     App, DB & legacy model readiness probes
   ├── /forecast/statistical/*    StatisticalForecastService (TTLCache + DB/WAL fingerprint)
   ├── /market/*, /geo/*, /crops/* Repository & Registry APIs (read-only query_only=ON paths)
   ├── /external/*                Isolated international benchmark & NASA agroclimatology APIs
   └── /predict, /weather, /chat, /upload  Legacy synthetic RF, Open-Meteo, LLM & CSV retraining
   ▼
Persistent Local Storage
   ├── backend/data/agropulse_market.db   SQLite database (30 tables; WAL-tested on staging copy)
   └── backend/models/*.joblib            Legacy v2 RandomForest + StandardScaler + metadata
```

---

## 5. Database, Crop Registry & Geography Overview

- **Canonical Crop Registry:** `198` canonical crops spanning `12` agronomic categories (`crop_registry_catalog`), reconciled with `121` verified AGMARKNET alias clusters while isolating ambiguous/non-crop labels.
- **Global Geography:** `252` sovereign states & territories (`194` sovereign states, `49` dependent territories, `6` special, `3` disputed/former), `243,716` administrative units across `6` countries (deep India LGD coverage), `5,714` imported validated polygons (`boundary_geometries`), and `2,361` agricultural markets (`133` with verified coordinates).
- **Verified Market & External Data (`agropulse_market.db`, `166.85 MiB`):**
  - `market_observations`: **`12,427`** genuine AGMARKNET rows (`12,377` historical `2024-06-06`–`2026-12-18` + `50` daily `2026-12-11`), of which **`3,120`** are verified-linked across **`153`** series (`12` forecast-eligible at `h=1,3`; `11` at `h=7`).
  - `international_commodity_benchmarks`: **`5,105`** rows (`2,269` EC Agri-Food cereals; `2,836` World Bank Pink Sheet).
  - `weather_daily_observations`: **`10,285`** NASA POWER gridded agroclimatology rows (`is_direct_station_measurement = false`).

---

## 6. Data Sources, ML & Forecasting Overview

- **Genuine Data Sources:** `data.gov.in` AGMARKNET (API-key gated), European Commission Agri-Food Cereal API (`EUR/tonne`), World Bank Pink Sheet (`USD/mt`, `USD/kg`), NASA POWER Gridded Agroclimatology, Open-Meteo Live Weather, Natural Earth / geoBoundaries / India LGD.
- **Blocked / Excluded Sources:**
  - **FAOSTAT:** **`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`** / **`FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`** (`0` FAOSTAT rows ingested).
  - **CEDA:** Accessible API metadata inspected only; excluded from automated ingestion due to AGMARKNET derivative duplication & unverified commercial reuse terms.
- **Forecasting Boundary:**
  - Legacy `/predict` serves a **synthetic-trained** RandomForest v2 baseline (`R² = 0.9582` on generated data — **not** real-world accuracy).
  - Production experimental ML retraining is **NOT authorized**. Statistical `/forecast/statistical/*` endpoints run causal past-only walk-forward validation on verified AGMARKNET history; weather features were tested in ablation experiments (`phase_3e_4`) and showed insufficient consistent gain over price-only rolling means (`MASE` ~`0.95` on stronger Wheat candidates).

---

## 7. Installation, Environment Setup & Local Development

### Prerequisites
- Python `3.12+` and Node.js `22+` (`npm 10+`)

### 1. Environment Variables
Copy `backend/.env.example` to `backend/.env` (never commit real secrets):
```bash
# Required for live AGMARKNET ingestion and optional LLM chat:
DATA_GOV_API_KEY=<your_data_gov_key>
GROQ_API_KEY=<optional_groq_key>
GEMINI_API_KEY=<optional_gemini_key>
# Required only when ENV=staging or ENV=production:
ENV=development
ALLOWED_ORIGINS=["http://localhost:5173"]
ADMIN_API_KEY=<min_16_char_random_key_for_upload>
SECRET_KEY=<min_16_char_random_key>
```
For non-dev frontend production builds, set `VITE_API_URL=https://<your-api-domain>`.

### 2. Run Backend Locally
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate      # Windows (or source venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
python main.py               # Starts Uvicorn on http://127.0.0.1:8000 (/docs enabled in dev)
```

### 3. Run Frontend Locally
```bash
cd frontend
npm install
npm run dev                  # Starts Vite dev server on http://localhost:5173
```

---

## 8. Testing Instructions

```bash
# Backend unit test suite (106 tests)
cd backend
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# Frontend tests, TypeScript check, audit & production bundle build
cd frontend
node --test tests/*.test.mjs
npx tsc -p tsconfig.json --noEmit --pretty false
npm audit
VITE_API_URL=https://api.example.invalid npm run build
```

---

## 9. Core API Overview

| Group | Representative Endpoints | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /health`, `GET /health/ready` | Distinguishes app/DB readiness (`503` if DB unavailable) from legacy model loading |
| **Statistical Forecast** | `GET /forecast/statistical/coverage`, `series`, `{market_id}/{crop_id}` | Real AGMARKNET causal baselines (`h=1,3,7`) & empirical intervals |
| **Markets & Crops** | `GET /market/observations`, `market/coverage`, `crops/registry` | Verified observations, completeness pagination, `198`-crop catalog |
| **Geography** | `GET /geo/countries`, `administrative-units`, `boundaries`, `markets` | Global geography hierarchy, polygons & market spatial linkages |
| **External Data** | `GET /external/sources/status`, `benchmarks`, `weather/daily` | EC Agri-Food, World Bank Pink Sheet & NASA POWER read paths |
| **Legacy & Advisory** | `POST /predict`, `POST /upload`, `GET /weather`, `POST /chat`, `GET /api/ai/market-arbitrage`, `POST /api/ai/detect-disease` | Synthetic baseline ML, admin-gated CSV retrain, Open-Meteo weather, LLM chat, simulated arbitrage & disease heuristic |

---

## 10. Project Directory Structure

```text
AgroPulse-AI/
├── README.md                              # Single authoritative project README
├── .gitignore
├── .github/workflows/ci.yml               # Python 3.12 + Node 22 read-only CI pipeline
├── backend/
│   ├── main.py                            # FastAPI entrypoint, security & readiness gates
│   ├── requirements.txt / requirements-lock.txt
│   ├── .env.example
│   ├── models/                            # Immutable v2 RandomForest .joblib artifacts
│   ├── data/                              # agropulse_market.db + data/geo/ reference manifests
│   ├── schemas/                           # Pydantic v2 API models
│   ├── services/                          # Registries, adapters, forecasting, repository & benchmarks
│   ├── tests/                             # 106 backend unit tests
│   └── experiments/                       # Reproducible benchmark JSONs, scripts & consolidated phase_history/
├── frontend/
│   ├── package.json / package-lock.json
│   ├── vite.config.ts                     # Route & manualChunks vendor bundle splitting
│   ├── src/                               # Pages, components, typed API clients, utils & static catalogs
│   └── tests/                             # 17 frontend unit tests
├── deploy/                                # Staging & production env, systemd, Nginx TLS, backup & rollback templates
└── docs/                                  # Consolidated project, technical, compliance, deployment & handoff docs
```

---

## 11. Known Limitations, Deployment Status & Roadmap

- **Important Limitations:** Live public cloud deployment has **not** occurred; production `agropulse_market.db` (`delete` mode) must be switched to `WAL` on an authorized host copy; forecast endpoints recompute walk-forward metrics on read (`595 ms` p95 at 10 concurrent clients, rising to `1.86 s` p95 at 20 clients); disease scanner (`/api/ai/detect-disease`) and arbitrage (`/api/ai/market-arbitrage`) remain synthetic/heuristic placeholders; `2,228` agricultural markets lack verified coordinates; multi-language voice UI is not implemented.
- **Zero-Cost Hosting Constraint:** The owner requires `$0` hosting; however, persistent write-capable SQLite (`167 MB`) is incompatible with ephemeral serverless free tiers (documented honestly in [docs/DEPLOYMENT_GUIDE.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/DEPLOYMENT_GUIDE.md)).
- **Future Roadmap:** Resolve FAOSTAT written licensing clearance (if desired), add bounded per-series forecast result caching for `>=20` concurrent users, enrich missing mandi coordinates via verified LGD/APMC sources, migrate legacy `/predict` when multi-crop historical data depth justifies real ML training, and replace disease heuristic with a trained vision classifier.

---

## 12. Consolidated Documentation Index

- [**docs/PROJECT_REPORT.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PROJECT_REPORT.md) — Master engineering report, complete feature audit & prioritized change register
- [**docs/PROJECT_HISTORY.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PROJECT_HISTORY.md) — Chronological development milestones from initial audit through Phase 3E.13
- [**docs/TECHNICAL_DOCUMENTATION.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/TECHNICAL_DOCUMENTATION.md) — Architecture, schema, cache, SQLite concurrency, CI & runbooks
- [**docs/DATA_SOURCES_AND_COMPLIANCE.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/DATA_SOURCES_AND_COMPLIANCE.md) — Verified data sources, licensing, provenance & FAOSTAT blockage
- [**docs/DEPLOYMENT_GUIDE.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/DEPLOYMENT_GUIDE.md) — Zero-cost hosting analysis, VPS architecture, WAL migration & backup/recovery
- [**docs/CHATGPT_HANDOFF.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/CHATGPT_HANDOFF.md) — Self-contained context transfer document for future ChatGPT sessions
- [**docs/REPOSITORY_CLEANUP_REPORT.md**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/REPOSITORY_CLEANUP_REPORT.md) & [**REPOSITORY_CLEANUP_INVENTORY.csv**](file:///c:/AgroPulseAI/AgroPulse-AI/docs/REPOSITORY_CLEANUP_INVENTORY.csv) — Full file inventory, audit trail & safe consolidation ledger
