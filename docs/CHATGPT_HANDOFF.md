# AgroPulse-AI — Self-Contained ChatGPT Handoff Document

> **Mandatory Instruction for Future ChatGPT Assistants:**
> "Future ChatGPT assistants must independently evaluate claims, preserve real-data provenance, never invent results, never assume deployment authorization, never retrain the model without permission, and preserve the zero-cost hosting requirement."

---

## 1. Project Identity, Repository & Baseline
- **Project:** **AgroPulse-AI** (Agricultural Market Intelligence & Causal Price Forecasting Platform)
- **GitHub Repository:** `https://github.com/rahulreddy-49/AgroPulse-AI`
- **Starting Baseline Commit Before Cleanup:** `d382a378dc37edee502ff69209b6b1ad01c4f537` (`main`, pushed; cleanup edits uncommitted pending review per `GIT_COMMIT_CREATED = FALSE`)
- **Completion Status:** Development, forecasting verification, security hardening, CI/CD, isolated staging validation, and repository cleanup complete (**not deployed publicly**).

## 2. Technology Stack & Architecture
- **Frontend:** React `19.2`, TypeScript `7.0`, Vite `7.3`, Tailwind CSS `4.2`, Recharts `3.7`, React-Leaflet `5.0`, Framer Motion, Axios (`frontend/tests`: `17` unit tests). Built with lazy route splitting (`9.75 kB` `/` entry chunk; `390.96 kB` max chunk `vendor-charts`; `0` npm vulnerabilities; fail-closed `VITE_API_URL`).
- **Backend:** Python `3.12`, FastAPI `0.136`, Uvicorn (`--workers 1` recommended for SQLite), SQLite3, Scikit-Learn `1.8`, Pandas, NumPy, Joblib, Cachetools `TTLCache` (`backend/tests`: `106` unit tests). Strict CORS + HMAC admin upload auth + fail-closed `ENV=staging|production` startup + `/health` & `/health/ready` separation (`227.87 MB` single-worker RSS).

## 3. Implemented Features
*(Clarification: The features below have been implemented and locally tested, but the application has not been publicly deployed or released.)*
- **Verified Implemented Features:** Real-data Statistical Forecasting (`/forecasts`, `h=1,3,7`), Global Agricultural Explorer (`/explorer`), Open-Meteo Live Weather (`/weather`), Authenticated CSV Upload & Model Reload (`/upload`), Read/Write Data Provenance Layer, Health/Readiness Probes.
- **Simulated / Partial Features (Explicitly Disclosed):** Legacy `/predict` (`synthetic_baseline` RF `v2.0.0`), `/market-price` & `/api/ai/market-arbitrage` (`SYNTHETIC_DEMO_DATA`), `/api/ai/detect-disease` (deterministic keyword/hash placeholder over 5 static diseases), AI Tutor (`/chat`, falls back to deterministic rules without valid Groq/Gemini keys). Multi-language voice input/translation is `NOT_IMPLEMENTED`.

## 4. Database, Geography, Crop Registry & Real Data Sources
- **SQLite Store (`backend/data/agropulse_market.db`, `174,952,448` bytes, `30` tables):**
  - `market_observations`: **`12,427`** genuine AGMARKNET rows (`12,377` historical `2024-06-06`–`2026-12-18` + `50` daily `2026-12-11`; `3,120` linked across `153` verified series -> `12` eligible at `h=1,3`, `11` at `h=7`).
  - `crop_registry_catalog`: **`198`** canonical crops across **`12`** categories (`121` verified AGMARKNET alias mappings).
  - Geography: **`252`** world countries/territories (`194` sovereign, `49` dependent, `6` special, `3` disputed/former), **`243,716`** admin areas across `6` countries (deep India LGD), **`5,714`** validated GeoJSON polygons, **`2,361`** agricultural markets (**`133`** coordinate-verified; `2,228` lack coords).
  - External Tables (strictly segregated): **`2,269`** EC Agri-Food Cereals (`EUR/tonne`), **`2,836`** World Bank Pink Sheet (`USD/mt`/`USD/kg`), **`10,285`** NASA POWER gridded agroclimatology (`is_direct_station_measurement = false`).
- **Blocked/Excluded:** **FAOSTAT (`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`, `BLOCKED_PENDING_CLEARANCE`, `0` rows)**; **CEDA** excluded due to AGMARKNET duplication & unverified commercial reuse terms.

## 5. Forecasting Architecture, Benchmarks & Model Limitations
- **Legacy Model Limitation:** `crop_price_v2.joblib` (`R² = 0.9582`) was trained on `1,200` synthetic formula rows; that score does **not** measure real-world market accuracy. Production ML retraining is `NOT_AUTHORIZED`.
- **Causal Statistical Engine (`StatisticalForecastService`):** Isolates exact `(crop, market, variety, grade)`, rejects ambiguous requests (`400`), uses past-only walk-forward validation (`>=50` rows, `<=14`-day tail gap, `>=20` origins), selects `rolling_mean_3` over `naive_last` only when validation MAE improves `>1%`, and reports unweighted empirical `p10–p90` intervals.
- **Verified Benchmark Highlights (`Phase 3E.3–3E.5`):** Across `8` stronger Wheat candidates (`h=1,3,7`), `rolling_mean_3` improved mean MAE (`49.81 vs 52.81`, `58.84 vs 62.70`, `70.99 vs 76.69`), beating `naive_last` in `5/8`, `6/8`, `7/8` series. Weather-residual ML (`Phase 3E.4`) failed to reliably beat `rolling_mean_3` (block-bootstrap CIs crossed zero).
- **API Latency:** In isolated single-worker WAL staging rehearsal, `coverage p95 = 12.54 ms`, `series p95 = 32.41 ms`, `10`-client forecast `p95 = 595.33 ms` (`0%` failures); however, uncached forecast recomputation reached `1,860.71 ms` p95 at `20` concurrent clients in Phase 3E.12.

## 6. Security, Testing & Development History Summary
- **Security & Testing:** `106/106` backend unit tests pass; `17/17` frontend tests pass; `0` npm advisories; `ENV=staging|production` blocks missing `ALLOWED_ORIGINS`/weak keys/missing DB path and hides `/docs`.
- **Milestones Completed:** Security/provenance cleanup (`1–3B`), deterministic AGMARKNET + 198-crop + global LGD/polygon geography (`3C`), EC/WB/NASA adapters + FAOSTAT dual-gate compliance framework (`3D`), leak-free walk-forward benchmarks + `/forecasts` dashboard (`3E.1–3E.8`), caching + bundle split + CI + isolated WAL staging gate (`3E.9–3E.13`), and master docs/repo cleanup (`README.md`, `docs/*`).

## 7. Key Paths, Outstanding Issues & Deployment Restrictions
- **Zero-Cost Requirement & Deployment Boundaries:** `ZERO_COST_HOSTING_REQUIRED = TRUE`, `DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`, `PAID_INFRASTRUCTURE_CREATED = FALSE`, `DNS_MODIFIED = FALSE`. Free serverless tiers cannot persist `167 MB` writeable SQLite WAL storage; only an Always-Free Linux VM (e.g. Oracle Always Free) or local host safely preserves SQLite without paid infrastructure.
- **Outstanding Issues:** Uncached forecast latency at `>=20` concurrent clients (`1.86 s` p95), repo DB still `delete` mode (needs WAL migration on host copy), `2,228` markets need geocoding, disease scanner & arbitrage are synthetic placeholders, FAOSTAT legal approval ungranted.
- **Key Source Paths:** `README.md`, `backend/main.py`, `backend/services/{statistical_forecast_service.py,market_repository.py,crop_registry.py,global_geo_registry.py,ml_service.py}`, `backend/experiments/{phase_history/,phase_3e_3/,phase_3e_4/,phase_3e_5/,compliance/}`, `frontend/src/{App.tsx,pages/StatisticalForecastPage.tsx,pages/GlobalExplorerPage.tsx,pages/Dashboard.tsx}`, `deploy/`, `.github/workflows/ci.yml`, `docs/`.
- **Benchmark CLI Script Note:** Standalone `cli_run_benchmark_3e3.py`, `cli_run_benchmark_3e4.py`, and `cli_run_benchmark_3e5.py` scripts in `backend/` may write generated experiment outputs to the repository root when manually executed.
