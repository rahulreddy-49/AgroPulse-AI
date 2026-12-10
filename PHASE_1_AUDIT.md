# AgroPulse-AI — Phase 1 Complete Project Audit (Read-Only)

**Audit Scope:** Full-stack architectural, functional, ML/AI, dependency, security, performance, and offline-readiness audit of `C:\AgroPulseAI\AgroPulse-AI`.  
**Constraint:** Read-only inspection; no existing source files, configurations, models, or packages were modified. No API keys or secrets are exposed in this report.

---

## 1. Project Architecture

### 1.1 High-Level Stack
- **Frontend:** React `19.2.4`, TypeScript (transpiled by Vite, no `tsc` package installed), Vite `7.3.2`, Tailwind CSS `4.2.0` (`@tailwindcss/postcss`), Framer Motion `12.34.2`, Recharts `3.7.0`, React-Leaflet `5.0.0` (+ Leaflet `1.9.4`, `leaflet-draw`, `leaflet-geometryutil`, CDN `leaflet.heat`), React-Select `5.10.2`, React-Dropzone `15.0.0`, Axios `1.16.0`, React Router `7.13.0`, Lucide React `0.575.0`.
- **Backend:** FastAPI `0.136.1`, Uvicorn `0.46.0`, Pydantic `2.13.3` / `pydantic-settings 2.14.0`, HTTPX `0.28.1`, Cachetools `7.1.1`, Loguru `0.7.3`, Python-Multipart `0.0.27`, Python-Dotenv `1.2.2`.
- **ML Engine:** Scikit-Learn `1.8.0` (`RandomForestRegressor`, `StandardScaler`), Pandas `3.0.2`, NumPy `2.4.4`, Joblib `1.5.3`. Serialized artifacts stored locally in `backend/models/` (`crop_price_v2.joblib` — `13.15 MB`, `scaler_v2.joblib` — `967 B`, `metadata_v2.joblib` — `136 B`).
- **AI Integrations:** Groq SDK `1.2.0` (`llama-3.3-70b-versatile`) and deprecated `google-generativeai 0.8.6` (`gemini-2.0-flash`), plus built-in deterministic fallback synthesizers.
- **External APIs (Client & Server):**
  - Backend: Open-Meteo Geocoding & Forecast APIs (`geocoding-api.open-meteo.com`, `api.open-meteo.com`), Groq API, Google Generative Language API.
  - Frontend: `ipapi.co` (landing page location hint), OpenStreetMap tiles, ArcGIS World Imagery tiles, EOX `s2cloudless-2020_3857` WMS NDVI layer, OpenStreetMap Nominatim reverse geocoding, `openweathermap.org` / `cdn-icons-png.flaticon.com` weather icons, `cdn.jsdelivr.net` for `leaflet.heat`.
- **Persistence:** None (no relational database, no Redis, no user accounts). State lives in process memory (`TTLCache`, singleton `crop_model`), static JSON files, and local `.joblib` files.

### 1.2 Directory Structure
```text
AgroPulse-AI/
├── .gitignore
├── README.md
├── backend/
│   ├── .env                 # TRACKED IN GIT (Security Issue)
│   ├── .env.example
│   ├── main.py              # FastAPI app, routes, middleware, lifespan
│   ├── requirements.txt     # Unpinned package list
│   ├── models/              # crop_price_v2.joblib, scaler_v2.joblib, metadata_v2.joblib
│   ├── schemas/prediction.py
│   └── services/
│       ├── ai_service.py    # /api/ai/detect-disease & /api/ai/market-arbitrage
│       ├── gemini_service.py
│       ├── groq_service.py
│       ├── ml_service.py    # CropPriceModel + CROP_BENCHMARKS_INR
│       └── weather_service.py
└── frontend/
    ├── index.html
    ├── package.json
    ├── eslint.config.js     # Only lints *.js/*.jsx (misses all *.ts/*.tsx)
    ├── tsconfig.json
    ├── tsconfig.node.json
    ├── vite.config.ts       # Has /api proxy rewrite conflict
    └── src/
        ├── App.tsx
        ├── api/service.ts
        ├── components/      # 12 UI components
        ├── data/            # crops.json, worldLocations.json
        ├── pages/           # LandingPage.tsx, Dashboard.tsx
        ├── services/demoService.ts
        └── utils/formatters.ts
```

---

## 2. Feature-by-Feature Mapping & Implementation Status

| Feature | Frontend Component(s) | Client Call (`service.ts`) | Backend Endpoint & Service | Status | Data Nature |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Crop Disease Detection** | `DiseaseScanner.tsx` | `detectCropDisease()` -> `POST /api/ai/detect-disease` | `ai_service.detect_disease()` | **Partially Implemented (Mock Inference)** | Simulated: filename keyword match or SHA-256 byte hash modulo over 5 static `DISEASES` entries |
| **ML Crop Price Prediction** | `PredictionCard.tsx` | `getPrediction()` -> `POST /predict` | `main.predict_price()` -> `ml_service.crop_model.predict()` | **Partially Implemented (Synthetic Model)** | Synthetic formula-trained RF model (`1,200` generated rows) scaled linearly by hardcoded `CROP_BENCHMARKS_INR` |
| **CSV Dataset Upload & Retraining** | `DataUpload.tsx` | `uploadDataset()` -> `POST /upload`; `getSampleCsvUrl()` -> `GET /sample-csv` | `main.upload_dataset()` -> `crop_model.train_on_csv()` | **Partially Implemented (Working Mechanics, Unsafe Architecture)** | Real Scikit-Learn retraining on uploaded CSV, but mutates global singleton unauthenticated and blocks event loop |
| **Market Price & Arbitrage** | `Dashboard.tsx`, `MarketCharts.tsx`, `ArbitragePanel.tsx` | `getSpecificMarketPrice()` -> `GET /market-price`; `getMarketArbitrage()` -> `GET /api/ai/market-arbitrage` | `main.get_market_price()`, `ai_service.get_arbitrage()` | **Simulated** | Hardcoded base prices + seeded PRNG + sine-wave seasonality + 8 static `APMC_HUBS` |
| **Weather Integration** | `WeatherPanel.tsx` | `getWeather()` -> `GET /weather`; `getAdvice()` -> `GET /advice` | `weather_service.fetch_weather_data()`, `get_farming_advice()` | **Working (Real Weather + Fallback)** | **Real** live Open-Meteo geocoding & forecast with 10-min `TTLCache`; deterministic fallback if offline |
| **AI Agronomy Assistant** | `AITutor.tsx`, `WeatherPanel.tsx` | `sendChatMessage()` -> `POST /chat`; `getAdvice()` -> `GET /advice` | `groq_service.py`, `gemini_service.py` | **Degraded / Fallback Active** | Live Groq & Gemini keys in `backend/.env` fail auth (`401`/`400`); responses currently come from rule-based local fallbacks |
| **Farmer Profit Simulator** | `ProfitSimulator.tsx` | None (pure client state) | None | **Working (Client-Only Arithmetic)** | Real formula (`area * yieldPerAcre * effectivePrice - transportCost`), but uses spot market price rather than ML forecast & omits input costs |
| **Search Analytics** | `Dashboard.tsx` (header search box) | None | None | **Partially Implemented (Navigation Helper Only)** | Client-side substring filter over 8 tab names & `crops.json` names (does not query historical prices or analytics) |
| **Maps & Location Selection** | `LocationSelector.tsx`, `LocationMap.tsx`, `GeoIntelligenceMap.tsx` | None to backend (uses `worldLocations.json` + OSM Nominatim) | None | **Partially Implemented (Mixed Real + Simulated)** | Real Leaflet/OSM/ArcGIS/Nominatim + polygon geodesic area; **simulated** rainfall heatmap, crop zones, & nearby market pins; static 2020 EOX NDVI layer |
| **Model Health Metadata** | `Dashboard.tsx` | `getModelInfo()` -> `GET /model-info` | `main.get_model_info()` | **Working** | Reads `metadata_v2.joblib` (`v2.0.0`, `R²=0.9582` on synthetic data) |

---

## 3. Categorized Findings

### 3.1 Verified Working Features
- **FastAPI Lifecycle & Core Endpoints:** Verified via read-only `TestClient` execution — all 11 read-only endpoints (`/health`, `/model-info`, `/predict`, `/weather`, `/market-price`, `/market-data`, `/advice`, `/chat`, `/api/ai/market-arbitrage`, `/sample-csv`, `/api/ai/detect-disease`) return HTTP `200`.
- **Live Open-Meteo Weather Pipeline:** Verified `GET /weather?location=Hyderabad` returns live Open-Meteo telemetry (`open-meteo-live`) and caches subsequent hits via `TTLCache(maxsize=256, ttl=600)`.
- **CSV Retraining Pipeline Mechanics (Code Inspection + Prior Run):** `ml_service.train_on_csv()` validates required columns, supports column aliases, filters invalid numeric rows, requires >=20 rows, and persists versioned `.joblib` artifacts with numeric-only metrics matching `UploadResponse`.
- **Interactive Maps & Polygon Measurement:** `LocationMap.tsx` recenters on coordinate updates and reverse-geocodes map clicks via Nominatim; `GeoIntelligenceMap.tsx` renders OSM/Satellite layers, EOX WMS NDVI overlay, and `leaflet-draw` geodesic hectare calculation.
- **Demo Mode (`?mode=demo`):** Client-side `demoService.ts` decouples simulated showcase browsing from backend availability across Overview, Charts, Weather, ML Price Engine, Arbitrage, Disease Scanner, and AI Tutor.

### 3.2 Partially Implemented Features
- **ML Price Prediction (`ml_service.py`):** Predicts using a 4-feature RandomForest (`rainfall`, `temperature`, `demand`, `region_id`) trained on synthetic formula data, then multiplies output by `CROP_BENCHMARKS_INR[crop] / 3300.0`. Does not model crop-specific weather sensitivity, seasonality/month, soil nutrients, or historical arrivals.
- **Search Analytics (`Dashboard.tsx`):** Header input labeled `"Jump to crop or module..."` only switches tabs or selects a crop; there is no market/commodity/location search or saved analytics queries.
- **Profit Simulator (`ProfitSimulator.tsx`):** Mounted inside the `ML Price Engine` tab below `PricePrediction`, yet `Dashboard.tsx` passes `metrics.avg_price_inr` (spot price) instead of the newly predicted ML price (`predicted_price_inr`). Also omits seed, fertilizer, pesticide, labor, and mandi commission costs.
- **Location Coverage (`worldLocations.json` & `LocationSelector.tsx`):** Curated to 6 countries and ~34 districts (`10.3 KB`). Clicking a location on `LocationMap.tsx` outside `worldLocations.json` causes `LocationSelector.tsx` district/market dropdowns to become disabled (`districtOptions.length === 0`).

### 3.3 Broken / Misconfigured Tooling & External Integrations
1. **External LLM Integrations Failing Auth:** Verified via `TestClient` logs on `GET /advice`:
   - `GroqService`: `Groq API key rejected (401)` — falls back to `build_local_strategy()` / `_local_chat_reply()`.
   - `GeminiService`: `Gemini API key invalid (400)` — falls back to `_local_agronomic_synthesis()`.
   - `google-generativeai 0.8.6` is deprecated and emits a `FutureWarning` on startup (`google.genai` is recommended by Google).
2. **Frontend ESLint Blind to All Source Files:** `frontend/eslint.config.js` sets `files: ['**/*.{js,jsx}']`, while 100% of `frontend/src/` consists of `.ts` and `.tsx` files. Running `npm run lint` passes with 0 errors without checking any application code.
3. **No TypeScript Compiler Installed:** `typescript` is absent from `frontend/package.json` `devDependencies` (cannot run `tsc --noEmit` locally; Vite strips types via esbuild without enforcing type errors).
4. **Vite `/api` Proxy Rewrite Conflict (`frontend/vite.config.ts`):**
   - `vite.config.ts` proxies `/api` to `http://localhost:8000` with `rewrite: (path) => path.replace(/^\/api/, '')`.
   - If `VITE_API_URL=/api` is ever configured, calls to `/api/ai/detect-disease` and `/api/ai/market-arbitrage` would rewrite to `http://localhost:8000/ai/...` and fail with **404 Not Found**.
5. **Zero Automated Tests:** No unit, integration, or E2E test suites exist in `backend/` or `frontend/`.

### 3.4 Simulated vs. Real Data Matrix

| Data Domain | Real Data? | Details |
| :--- | :--- | :--- |
| Weather Telemetry (`GET /weather`) | **Yes** (when online) | Open-Meteo Geocoding + Forecast API; falls back to `_fallback_weather` if offline |
| Crop List (`crops.json`) | **Yes** | Curated list of agricultural crops across 7 categories |
| Geographic Catalog (`worldLocations.json`) | **Yes (Partial)** | Curated real Indian/global mandis and coordinates for 6 countries |
| Crop Disease Diagnosis (`/api/ai/detect-disease`) | **No (Simulated)** | Filename keyword match or SHA-256 hash index into 5 static diseases |
| Crop Prices & 12M History (`/market-price`, `/market-data`) | **No (Simulated)** | Hardcoded `CROP_BENCHMARKS_INR` + seeded PRNG + sine-wave formula |
| Arbitrage Spreads & Freight (`/api/ai/market-arbitrage`) | **No (Simulated)** | 8 hardcoded `APMC_HUBS` with fixed multipliers and seeded jitter |
| ML Base Training Dataset (`train_initial_model`) | **No (Synthetic)** | `1,200` rows generated from a synthetic quadratic + linear equation |
| GeoSpatial Overlays (`GeoIntelligenceMap.tsx`) | **No (Simulated)** | Fixed coordinate offsets for rainfall points, suitability circles, and nearby markets |
| NDVI Layer (`GeoIntelligenceMap.tsx`) | **Static External** | EOX `s2cloudless-2020_3857` (2020 cloudless mosaic, not current-week crop health) |
| AI Tutor & Strategy Text | **Currently Rule-Based** | Live Groq/Gemini keys rejected (`401`/`400`); keyword-matched & weather-templated text returned |

---

## 4. Critical Bugs & Schema Mismatches

1. **Double-Scaling Bug After Custom CSV Retraining (`ml_service.py`):**
   - `predict()` scales raw RF output by `get_crop_baseline(crop_name) / 3300.0`.
   - If a user uploads a real CSV for a high- or low-priced crop (e.g., Potato ~₹1,450 or Black Pepper ~₹46,000) via `POST /upload`, `predict()` will apply `crop_base / 3300.0` *on top* of the retrained model's already crop-specific output, distorting predictions severely.
2. **Global Singleton Mutation & Non-Isolated Retraining (`ml_service.py` + `main.py`):**
   - `POST /upload` overwrites `crop_price_v2.joblib`, `scaler_v2.joblib`, and `metadata_v2.joblib` in-place for all users without validation against baseline drift or rollback.
3. **Unused / Redundant Endpoint & Client Function (`GET /market-data` & `getMarketData`):**
   - `GET /market-data` returns `MarketData` (`avg_price_inr`, `monthly_trend`), whereas `GET /market-price` returns `MarketPriceResponse` (`price_per_quintal`, `monthly_prices`). `service.ts` exports `getMarketData()`, which is unused by components.
4. **Disabled Type Safety Across Frontend State (`Dashboard.tsx`, `WeatherPanel.tsx`, `MarketCharts.tsx`):**
   - `useState<any>`, `dataOverride?: any[]`, and un-typed `MetricCard` props hide schema drift between `service.ts` and backend Pydantic models.
5. **Stateless AI Chat (`POST /chat`):**
   - `AITutor.tsx` sends only `{ message, crop, location }` (no conversation `history`), so follow-up questions lose context.
6. **Map/Selector Desync on Arbitrary Map Clicks (`LocationMap.tsx` -> `LocationSelector.tsx`):**
   - Reverse geocoding often returns district names (e.g., municipal zones) absent from `worldLocations.json`, leaving `LocationSelector` dependent dropdowns disabled.
7. **Unused Frontend Packages & Config Mismatches:**
   - `@headlessui/react`, `@heroicons/react`, and `react-leaflet-markercluster` are listed in `frontend/package.json` with 0 imports in `src/`.
   - `backend/.env.example` documents `WEATHER_API_KEY`, `APP_NAME`, `ENV`, `DEBUG`, `PORT`, `HOST`, `SECRET_KEY`, `ALLOWED_ORIGINS`, `MODEL_STORAGE_PATH`, and `VERSION`, none of which are loaded by `backend/main.py` or `weather_service.py`.

---

## 5. Security Issues

1. **CRITICAL — `backend/.env` Tracked in Git Repository:**
   - `git ls-files "*env*"` confirms `backend/.env` is committed and tracked in Git, and root `.gitignore` does **not** ignore `.env` files. API keys in `backend/.env` are exposed in repository history (though currently invalid/revoked).
2. **CRITICAL — Unauthenticated Destructive Model Retraining (`POST /upload`):**
   - Any unauthenticated client can upload a CSV to overwrite production `.joblib` model files and alter predictions globally.
3. **HIGH — Insecure CORS Configuration (`backend/main.py`):**
   - `allow_origins=["*"]` combined with `allow_credentials=True` violates secure CORS best practices for production APIs.
4. **HIGH — Unbounded Memory Upload & Weak File Validation:**
   - `POST /upload` reads the entire uploaded CSV into memory via `await file.read()` with no max file size limit (DoS vector).
   - `POST /api/ai/detect-disease` reads the full upload into RAM *before* checking the `10 MB` limit and checks only `content_type` / extension rather than verifying valid image decoding/magic bytes.
5. **MEDIUM — No Authentication, Authorization, or Rate Limiting:**
   - All endpoints (including LLM-backed `/chat`, `/advice`, `/upload`, `/predict`) are open without rate limiting, exposing external LLM/API quotas to abuse once valid keys are added.
6. **MEDIUM — Unpinned Python Dependencies (`backend/requirements.txt`):**
   - Zero version constraints (`fastapi`, `scikit-learn`, `pandas`, etc.), risking breaking upgrades or supply-chain drift on fresh deploys.
7. **LOW — External CDN Script Without SRI (`frontend/index.html`):**
   - `https://cdn.jsdelivr.net/npm/leaflet.heat@0.2.0/dist/leaflet-heat.js` is loaded without an `integrity` hash even though `leaflet.heat` is installed in `node_modules`.

---

## 6. Performance Problems

1. **Blocking Event Loop on Model Retraining (`main.py` -> `ml_service.py`):**
   - `upload_dataset` is `async def`, yet calls synchronous `crop_model.train_on_csv(tmp_path)` (`pandas.read_csv` + `RandomForestRegressor.fit(n_jobs=-1)`) directly on the asyncio event loop, stalling all concurrent requests.
2. **Measured Slow Cold External Calls (Verified via `TestClient`):**
   - `GET /weather` took **2,265.3 ms** on cache miss due to two sequential Open-Meteo HTTP calls (geocoding followed by forecast) with no persistent/shared cache.
   - `GET /advice` took **1,040.5 ms** on first failure because `groq_service.get_farming_advice` and `gemini_service.get_farming_advice` run sequentially (`await` one after the other) instead of concurrently with `asyncio.gather`.
3. **Oversized Model Artifact (`crop_price_v2.joblib` = `13.15 MB`):**
   - `n_estimators=160, max_depth=14` creates a `13.15 MB` binary tracked in Git; `predict()` loops through all 160 estimators in Python (`63.6 ms` per single prediction).
4. **Large Frontend Main Bundle (`1,187.31 kB` JS / `368.29 kB` gzipped):**
   - Exceeds Vite's `500 kB` chunk warning because Recharts, Framer Motion, React-Select, `LocationMap`, and `GeoIntelligenceMap` (Leaflet + Leaflet-Draw) are eagerly imported on `Dashboard.tsx`.
5. **Unpaused Background Polling (`Dashboard.tsx`):**
   - Polls `/market-price` every `45s` (`8s` in demo mode) even when the browser tab is hidden.

---

## 7. Missing Integrations & Offline / Low-Bandwidth Assessment

### 7.1 Missing Production Integrations
- **Live Agricultural Market Data:** No integration with Agmarknet, eNAM, data.gov.in, or regional APMC feeds.
- **Real Crop Disease Vision Model:** No TensorFlow/PyTorch/ONNX/Gemini-Vision model for leaf pathology detection.
- **Database & Cache Persistence:** No PostgreSQL/SQLite/Redis for historical prices, user profiles, saved farms, chat history, or shared weather cache.
- **Authentication & Multi-Tenancy:** No JWT/OAuth user accounts, roles, or per-farm saved plots/preferences.
- **Observability & Error Tracking:** No structured JSON logging sink, Prometheus metrics, or Sentry integration.

### 7.2 Offline & Low-Bandwidth Support: **Not Supported**
- **No PWA / Service Worker:** No `manifest.webmanifest`, no `vite-plugin-pwa`, and no asset or API precaching.
- **No Local Persistence:** Nothing is cached in `localStorage` or `IndexedDB`; refreshing offline fails live market/weather/prediction calls.
- **External Network Dependencies:** Relies on online access for OpenStreetMap/ArcGIS/EOX map tiles, Nominatim reverse geocoding, `ipapi.co`, `openweathermap.org` icons, and `cdn.jsdelivr.net` (`leaflet.heat`).
- **Payload Weight:** `1.19 MB` main JS bundle + external tile/icon fetches is heavy for rural 2G/3G mobile networks without code-splitting and compression/caching.

---

## 8. Dependency & Verification Summary (Actually Executed)

| Check Executed | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **Python dependency integrity** | `.\venv\Scripts\python.exe -m pip check` | **Passed** (`No broken requirements found.`) |
| **Python outdated check** | `.\venv\Scripts\python.exe -m pip list --outdated` | Observed newer wheels available (`fastapi 0.136.1 -> 0.166.0`, `groq 1.2.0 -> 1.7.0`, `httpx 0.28.1 -> 0.29.0`, `google-ai-generativelanguage 0.6.15 -> 0.12.1`, etc.) |
| **Frontend dependency tree** | `npm ls --depth=0` | **Passed** (all declared packages resolved; 3 packages unused in source) |
| **Frontend lint** | `npm run lint` (`eslint .`) | Exited `0`, **but ineffective** (`eslint.config.js` targets `**/*.{js,jsx}` only, skipping all `.ts`/`.tsx` files) |
| **TypeScript compiler** | `tsc` | **Not installed** in `frontend/package.json` `devDependencies` (not executed) |
| **Automated test suites** | Search for `*test*` / `*spec*` in `backend/` and `frontend/` | **0 test files found** (no `pytest` or `vitest` suite exists) |
| **Read-only Backend API check** | In-process `TestClient` across 11 read-only endpoints | **All 11 returned HTTP `200`** (`GET /weather`: `2265.3 ms` live Open-Meteo; `GET /advice`: `1040.5 ms` using fallback due to `401`/`400` LLM keys; `POST /predict`: `63.6 ms`) |
| **Live Browser DevTools check** | Attempted in earlier turn (`http://localhost:5173`) | **Blocked** (`DevToolsActivePort` not enabled in user's Chrome) |

---

## 9. Recommended Fixes in Priority Order

### P0 — Critical Security & Data Hygiene (Fix Immediately Before Phase 2)
1. **Remove `backend/.env` from Git tracking & rotate keys:** Add `.env` / `.env.*` (except `.env.example`) to `.gitignore`, untrack `backend/.env` (`git rm --cached`), scrub/rotate compromised Groq and Gemini keys, and configure valid secrets via environment/secret manager.
2. **Protect & Isolate `POST /upload`:** Require authentication/admin authorization, enforce streaming/chunked max file size (e.g., `<=5 MB`), move `train_on_csv` off the event loop with `asyncio.to_thread`, and stop mutating the shared baseline model blindly.
3. **Harden CORS & Configuration Loading:** Wire `pydantic-settings` in `backend/core/config.py` using `.env`, restrict `allow_origins` to explicit frontend origins, and add rate limiting (`slowapi` or reverse-proxy limits).

### P1 — Core Functional & ML Integrity
4. **Fix ML Training & Scaling Architecture:** Train on real historical Agmarknet/FAOSTAT crop-price datasets with `crop_name`, `month`/`season`, and location features directly in the model pipeline—eliminating the `CROP_BENCHMARKS_INR` post-scaling distortion bug.
5. **Replace Simulated Endpoints with Real Services:**
   - Wire real market data ingestion (Agmarknet / data.gov.in + PostgreSQL cache) for `/market-price` and `/api/ai/market-arbitrage`.
   - Replace hash-based `/api/ai/detect-disease` with a real vision classifier (Gemini Vision multimodal or PyTorch/ONNX plant-disease model) + strict image decoding (`PIL.Image.verify()`).
   - Migrate `gemini_service.py` from deprecated `google-generativeai` to `google-genai`, enable valid API keys, and pass multi-turn chat history to `/chat`.

### P2 — Frontend Tooling, Types, & UX Consistency
6. **Repair TypeScript & ESLint Tooling:** Add `typescript` to `frontend/package.json`, add `npm run typecheck` (`tsc --noEmit`), and update `eslint.config.js` with `typescript-eslint` so `.ts`/`.tsx` files are actually linted.
7. **Fix Proxy & Type Safety:** Fix `vite.config.ts` `/api` proxy rules (remove path-stripping conflict or use `/api/v1` uniformly), remove `any` types in `Dashboard.tsx`/`WeatherPanel.tsx`/`MarketCharts.tsx`, and remove unused `@headlessui/react`, `@heroicons/react`, and `react-leaflet-markercluster`.
8. **Connect Simulator, Search, & Location UX:** Link `PredictionCard` predicted price directly into `ProfitSimulator` (and add input-cost fields), handle custom map-clicked districts cleanly in `LocationSelector`, and pause polling when `document.hidden` is true.

### P3 — Performance, Testing, & Offline Resilience
9. **Add Automated Test Suites & CI:** Add `pytest` unit/integration tests for all FastAPI endpoints and `vitest` + React Testing Library tests for critical frontend flows.
10. **Performance & Offline PWA:** Run Groq & Gemini calls concurrently (`asyncio.gather`) in `/advice`, bundle `leaflet.heat` locally instead of relying on CDN without SRI, lazy-load `LocationMap`/`GeoIntelligenceMap` + configure Vite `manualChunks`, and add PWA (`vite-plugin-pwa`) + IndexedDB caching for low-bandwidth rural connectivity.

---

## 10. Verified Findings vs. Assumptions
- **Directly Verified:** Directory/file inventory, Git tracking of `backend/.env`, `pip check`, `npm ls --depth=0`, `eslint.config.js` scope (`**/*.{js,jsx}`), absence of `typescript` devDependency, absence of `*test*`/`*spec*` files, `metadata_v2.joblib` contents, all 11 read-only endpoint HTTP `200` responses & latencies, Groq `401` / Gemini `400` log errors, and unused package grep counts.
- **Inferred / Architectural Observations:** Event-loop blocking impact of `train_on_csv` under concurrent load, double-scaling failure mode if a single-crop CSV is uploaded to `/upload`, and 404 risk on `/api/ai/*` if `VITE_API_URL=/api` is used with the current `vite.config.ts` rewrite rule (observed from code reading, not triggered via `POST /upload` or modified `.env` due to read-only constraint).

