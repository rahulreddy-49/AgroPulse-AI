# AGROPULSE-AI — PHASE 3B.1: DATA PROVENANCE & TRANSPARENCY REPORT

**Phase:** 3B.1 — Data Provenance & Transparency Implementation  
**Scope:** Backend Pydantic schemas & API endpoints, frontend provenance types/helpers & UI disclosures, and automated tests.  
**Important Scope Notice:** No live external agricultural market feeds (AGMARKNET / eNAM / data.gov.in) were integrated, no external datasets were downloaded, and the ML model was **not** retrained.

---

## 1. Files Changed

### Backend (Modified / Created)
- `backend/schemas/prediction.py` (modified) — Added `DataClassification` enum (`LIVE_MARKET_PRICE`, `HISTORICAL_OBSERVATION`, `MODEL_PREDICTION`, `ESTIMATED_VALUE`, `SYNTHETIC_DEMO_DATA`), standard disclaimer constants, and provenance fields (`data_classification`, `source_name`, `as_of_date`, `is_synthetic`, `disclaimer`) across `PredictionOutput`, `WeatherData`, `MarketPriceResponse`, `MarketData`, and `ModelInfoResponse`.
- `backend/services/ml_service.py` (modified) — Added `CropPriceModel.get_provenance(for_model_info=...)` and included `data_classification`, `source_name`, `as_of_date`, `is_synthetic`, and `disclaimer` in `predict()` outputs without touching `.joblib` files.
- `backend/services/weather_service.py` (modified) — Annotated Open-Meteo success payloads as non-synthetic live external weather data (`is_synthetic=False`, `source="open-meteo-live"`, `data_classification=None`, `as_of_date=current.time`) and hardcoded `_fallback_weather()` payloads as `SYNTHETIC_DEMO_DATA` (`is_synthetic=True`, `as_of_date=None`).
- `backend/services/ai_service.py` (modified) — Added provenance fields to `ArbitrageResponse` and `get_arbitrage()` (`SYNTHETIC_DEMO_DATA`, `is_synthetic=True`, `as_of_date=None`).
- `backend/main.py` (modified) — Populated provenance metadata on `/model-info`, `/market-price`, and `/market-data`.
- `backend/tests/test_data_provenance.py` (created) — Added 4 unit tests covering price/arbitrage endpoints, `/predict` + `/model-info` synthetic disclosure, weather fallback, and mocked Open-Meteo live responses.

### Frontend (Modified / Created)
- `frontend/src/utils/provenance.ts` (created) — Shared TypeScript interfaces, exact UI label constants, and fail-closed provenance resolvers (`resolveMarketProvenance`, `resolvePredictionProvenance`, `resolveWeatherProvenance`). Missing/omitted metadata never resolves as live data.
- `frontend/src/api/service.ts` (modified) — Typed API functions using the shared provenance response interfaces.
- `frontend/src/services/demoService.ts` (modified) — Added explicit `SYNTHETIC_DEMO_DATA` / `MODEL_PREDICTION` provenance fields to `getDemoMarketData`, `getDemoWeatherData`, and `getDemoPrediction`.
- `frontend/src/components/MarketCharts.tsx` (modified) — Replaced misleading `'Live Calibrated Engine'` badge with provenance-driven badge (`Synthetic Demo Data — Not Real Market Prices` when synthetic or unverified).
- `frontend/src/components/ArbitragePanel.tsx` (modified) — Added `Synthetic Demo Data — Not Real Market Prices` badge + explicit disclaimer banner and relabeled `"Lowest Regional Quote"` / `"Highest Regional Realization"` / `"Net Arbitrage Profit"` to `"Simulated Low Hub"` / `"Simulated High Hub"` / `"Simulated Net Spread"`.
- `frontend/src/components/PredictionCard.tsx` (modified) — Updated training-source and result badges to display `ML Prediction — Trained on Synthetic Data` and surfaced `sourceName`, `asOfDate`, and `disclaimer`.
- `frontend/src/components/ProfitSimulator.tsx` (modified) — Relabeled `"Spot Benchmark"` as `"Demo Spot Input"`, added `Synthetic Demo Data — Not Real Market Prices` badge, and added explicit notice that results are arithmetic illustrations only with no guaranteed profit or financial recommendation.
- `frontend/src/components/WeatherPanel.tsx` (modified) — Replaced `'Live Telemetry'` / `'Regional Model'` with `Live External Weather Data` (for verified Open-Meteo responses) and `Weather Fallback — Estimated Demo Data` (for backend fallback, Demo Mode, or missing provenance).
- `frontend/src/pages/Dashboard.tsx` (modified) — Replaced `"Real-Time Price Vectors"`, `"Market Posture Summary"`, and `"Est. ROI"` claims with provenance-aware synthetic disclosure labels and wired `marketData` provenance props into `MarketCharts` and `ProfitSimulator`.
- `frontend/tests/dataProvenance.test.mjs` (created) — Added tests verifying fail-closed missing-metadata behavior and rendered UI labels across all updated components.

---

## 2. Backend Schema Changes

Defined in `backend/schemas/prediction.py`:

```python
class DataClassification(str, Enum):
    LIVE_MARKET_PRICE = "LIVE_MARKET_PRICE"
    HISTORICAL_OBSERVATION = "HISTORICAL_OBSERVATION"
    MODEL_PREDICTION = "MODEL_PREDICTION"
    ESTIMATED_VALUE = "ESTIMATED_VALUE"
    SYNTHETIC_DEMO_DATA = "SYNTHETIC_DEMO_DATA"
```

Provenance fields added consistently across `PredictionOutput`, `MarketPriceResponse`, `MarketData`, `ModelInfoResponse`, `WeatherData`, and `backend/services/ai_service.py` `ArbitrageResponse`:
- `data_classification`: `DataClassification` (or `Optional[DataClassification]` on `WeatherData`, where non-price live Open-Meteo responses set `None` and fallback weather sets `SYNTHETIC_DEMO_DATA`)
- `source_name`: `str`
- `as_of_date`: `Optional[str] = None` (nullable; populated from persisted model `last_updated` or Open-Meteo `current.time`, left `None` for formulaic/fallback outputs)
- `is_synthetic`: `bool`
- `disclaimer`: `Optional[str]`

Existing fields (`training_source`, `is_synthetic` on `ModelInfoResponse` / `PredictionOutput`, and `source` on `WeatherData`) were preserved for backwards compatibility.

---

## 3. API Classification Mapping

| Endpoint | `data_classification` | `is_synthetic` | `source_name` | `as_of_date` | Summary Disclosure |
|---|---|---|---|---|---|
| `POST /predict` (synthetic model) | `MODEL_PREDICTION` | `True` | `AgroPulse RandomForest (Synthetic Baseline)` | `metadata["last_updated"]` | ML Prediction — Trained on Synthetic Data |
| `POST /predict` (`uploaded_csv` model) | `MODEL_PREDICTION` | `False` | `AgroPulse RandomForest (Uploaded CSV Dataset)` | `metadata["last_updated"]` | Uploaded CSV ML prediction; not a live mandi quote |
| `GET /model-info` (synthetic model) | `MODEL_PREDICTION` | `True` | `AgroPulse RandomForest (Synthetic Baseline)` | `metadata["last_updated"]` | Retains `training_source` & synthetic accuracy warning |
| `GET /market-price` | `SYNTHETIC_DEMO_DATA` | `True` | `AgroPulse Formulaic Market Simulator` | `None` | Synthetic Demo Data — Not Real Market Prices |
| `GET /market-data` | `SYNTHETIC_DEMO_DATA` | `True` | `AgroPulse Formulaic Market Simulator` | `None` | Synthetic Demo Data — Not Real Market Prices |
| `GET /api/ai/market-arbitrage` | `SYNTHETIC_DEMO_DATA` | `True` | `AgroPulse Static APMC Hub Simulator` | `None` | Synthetic Demo Data — Not Real Market Prices |
| `GET /weather` (Open-Meteo live) | `None` | `False` | `Open-Meteo Geocoding & Forecast API` | Open-Meteo `current.time` | Live External Weather Data (`source="open-meteo-live"`) |
| `GET /weather` (fallback) | `SYNTHETIC_DEMO_DATA` | `True` | `AgroPulse Weather Fallback Simulator` | `None` | Weather Fallback — Estimated Demo Data (`source="regional-model"`) |

---

## 4. Frontend Labeling Changes

Centralized in `frontend/src/utils/provenance.ts` and rendered across UI modules:

- **`Dashboard.tsx` & `MarketCharts.tsx`:** Metric cards, `"Simulated Market Price Vectors"`, `"Market Posture Summary (Demo Simulation)"`, and chart footers display **`Synthetic Demo Data — Not Real Market Prices`** instead of `"Real-Time Price Vectors"` or `"Live Calibrated Engine"`.
- **`ArbitragePanel.tsx`:** Displays **`Synthetic Demo Data — Not Real Market Prices`**, surfaces the backend/demo disclaimer banner, and labels quotes/margins as simulated (`Simulated Low Hub / qtl`, `Simulated High Hub / qtl`, `Simulated Net Spread`).
- **`PredictionCard.tsx`:** Displays **`ML Prediction — Trained on Synthetic Data`** in the header and forecast card alongside `sourceName`, `asOfDate`, and `disclaimer`.
- **`ProfitSimulator.tsx`:** Labels input rate as **`Demo Spot Input`**, attaches **`Synthetic Demo Data — Not Real Market Prices`**, and states clearly below `"Illustrative Net Result (Demo Calculation)"` that figures are arithmetic illustrations only with no guaranteed profit or financial recommendation.
- **`WeatherPanel.tsx`:** Displays **`Live External Weather Data`** only when `source === 'open-meteo-live'`, `is_synthetic === false`, `data_classification !== 'SYNTHETIC_DEMO_DATA'`, and not Demo Mode; displays **`Weather Fallback — Estimated Demo Data`** otherwise (including missing provenance).

---

## 5. Tests and Results

1. **Backend Unit Tests:** `cd backend && .\venv\Scripts\python.exe -m unittest discover -s tests -v`
   - **Result:** **20 tests ran in 55.045s — OK (20 passed, 0 failed)** across `test_cors_and_metadata.py`, `test_upload_security.py`, and `test_data_provenance.py`.
2. **Frontend Unit Tests:** `cd frontend && node --test tests\*.test.mjs`
   - **Result:** **5 tests ran in 216.776ms — 5 passed, 0 failed, 0 skipped** (`dataProvenance.test.mjs` + `dataUploadSecurity.test.mjs`).
3. **Frontend Production Build:** `cd frontend && npm run build`
   - **Result:** Succeeded cleanly (`✓ built in 5.26s`, `2980 modules transformed`).
4. **ESLint Check on Modified Files:** `cd frontend && npx eslint <modified files>`
   - **Result:** Exited `0` (`0 errors`, 9 ignore warnings on config). Note: standalone `tsc` is not installed in `frontend/package.json`.

---

## 6. Before/After Examples of API Responses

### `/market-price?crop=Rice`
**Before:**
```json
{
  "crop": "Rice",
  "market": "Bowenpally Market, Hyderabad",
  "price_per_quintal": 3248.26,
  "highest_price_inr": 3687.07,
  "lowest_price_inr": 3010.83,
  "volatility": 6.6,
  "demand_index": 7.0,
  "trend": "Stable",
  "monthly_prices": [...]
}
```
**After (Observed Output):**
```json
{
  "crop": "Rice",
  "market": "Bowenpally Market, Hyderabad",
  "price_per_quintal": 3248.26,
  "highest_price_inr": 3687.07,
  "lowest_price_inr": 3010.83,
  "volatility": 6.6,
  "demand_index": 7.0,
  "trend": "Stable",
  "data_classification": "SYNTHETIC_DEMO_DATA",
  "source_name": "AgroPulse Formulaic Market Simulator",
  "as_of_date": null,
  "is_synthetic": true,
  "disclaimer": "Synthetic Demo Data — Not Real Market Prices. Generated mathematically around reference benchmarks.",
  "monthly_prices": [...]
}
```

### `POST /predict` (`crop_name="Wheat"`)
**Before:** Returned `predicted_price_inr`, `trend`, `confidence_score`, `model_version`, `crop_name`, `feature_importance`, `price_range_min`, `price_range_max`, `recommendation`, `training_source`, `is_synthetic`.  
**After (Observed Output):**
```json
{
  "predicted_price_inr": 3088.43,
  "trend": "Rising",
  "confidence_score": 0.93,
  "model_version": "2.0.0",
  "crop_name": "Wheat",
  "feature_importance": {
    "rainfall": 0.2251,
    "temperature": 0.2545,
    "demand": 0.4899,
    "region_id": 0.0305
  },
  "price_range_min": 2949.45,
  "price_range_max": 3227.41,
  "recommendation": "Projected price for Wheat exceeds its reference tier (₹2,450/qtl). Estimate derived from synthetic baseline model + crop tier multiplier (not trained on live mandi history).",
  "training_source": "synthetic_baseline",
  "data_classification": "MODEL_PREDICTION",
  "source_name": "AgroPulse RandomForest (Synthetic Baseline)",
  "as_of_date": "2026-12-09T22:47:50.162068",
  "is_synthetic": true,
  "disclaimer": "ML Prediction — Trained on Synthetic Data. Forecast relies on synthetic baseline data and crop reference tiers, not live mandi history."
}
```

### `GET /api/ai/market-arbitrage?crop=Onion` (Observed Output Summary)
Added `"data_classification": "SYNTHETIC_DEMO_DATA"`, `"source_name": "AgroPulse Static APMC Hub Simulator"`, `"as_of_date": null`, `"is_synthetic": true`, `"disclaimer": "Synthetic Demo Data — Not Real Market Prices. Calculated from static hub multipliers and simulated freight rates."`.

---

## 7. Remaining Limitations

1. **Zero Real Agricultural Data Yet:** Market benchmarks, 12-month charts, APMC arbitrage spreads, and the baseline ML model remain synthetic/simulated until external data ingestion and retraining in later phases.
2. **Crop Coverage & Taxonomy Drift Unchanged:** `crops.json` still has 8 cross-category duplicates and 0 Pulses, 112 frontend crops still rely on ASCII-sum hashing in `get_crop_baseline()`, and `LocationSelector` is not yet wired to `/predict` `region_id` (scheduled for subsequent Phase 3B steps).
3. **`/api/ai/detect-disease` Remains Heuristic:** Leaf disease scanner still hashes/matches filenames rather than running a vision CNN (out of scope for Phase 3B.1 provenance).
4. **Live Weather Network Access in Unit Tests:** `/weather` live Open-Meteo parsing was verified using mocked `httpx.AsyncClient` responses rather than live internet requests during tests.

---

## 8. Git Status

Observed `git status --short` (no commit or push performed):

```text
D  backend/__pycache__/main.cpython-314.pyc
 M backend/main.py
D  backend/schemas/__pycache__/__init__.cpython-314.pyc
D  backend/schemas/__pycache__/prediction.cpython-314.pyc
 M backend/schemas/prediction.py
D  backend/services/__pycache__/__init__.cpython-314.pyc
D  backend/services/__pycache__/ml_service.cpython-314.pyc
D  backend/services/__pycache__/weather_service.cpython-314.pyc
 M backend/services/ai_service.py
 M backend/services/ml_service.py
 M backend/services/weather_service.py
 M frontend/src/api/service.ts
 M frontend/src/components/ArbitragePanel.tsx
 M frontend/src/components/MarketCharts.tsx
 M frontend/src/components/PredictionCard.tsx
 M frontend/src/components/ProfitSimulator.tsx
 M frontend/src/components/WeatherPanel.tsx
 M frontend/src/pages/Dashboard.tsx
 M frontend/src/services/demoService.ts
?? PHASE_2D_REPOSITORY_CLEANUP_REPORT.md
?? PHASE_3A_ML_DATA_AUDIT.md
?? POST_PUSH_VERIFICATION.md
?? backend/tests/test_data_provenance.py
?? frontend/src/utils/provenance.ts
?? frontend/tests/dataProvenance.test.mjs
```

*(The `D` entries on `*.cpython-314.pyc` are pre-existing staged index changes from Phase 2D.)*

---

## 9. Model Artifact Integrity Verification

All three `.joblib` artifacts in `backend/models/` remain completely untouched with identical byte sizes and timestamps:

| File | Length (Bytes) | LastWriteTime | Status |
|---|---:|---|---|
| `backend/models/crop_price_v2.joblib` | `13148337` | `09-12-2026 22:47:50` | Unchanged |
| `backend/models/metadata_v2.joblib` | `136` | `09-12-2026 22:47:50` | Unchanged |
| `backend/models/scaler_v2.joblib` | `967` | `09-12-2026 22:47:50` | Unchanged |


---

## 10. Final Verification Addendum

Verified without modifying application features, `.joblib` artifacts, `.env`, or Git history:

### 10.1 TypeScript Compiler Check (`npx tsc -b --pretty false`)
- **Command:** `cd c:\AgroPulseAI\AgroPulse-AI\frontend; npx tsc -b --pretty false`
- **Exit Code:** `1`
- **Exact Output:**
  ```text
  This is not the tsc command you are looking for

  To get access to the TypeScript compiler, tsc, from the command line either:

  - Use npm install typescript to first add TypeScript to your project before using npx
  - Use yarn to avoid accidentally running code from un-installed packages
  ```
- **Inspection & Root Cause (Unresolved Issue):** `typescript` is not declared in `frontend/package.json` (`devDependencies` / `dependencies`), and `frontend/node_modules/typescript` does not exist (`Test-Path .\node_modules\typescript` returned `False`). Standalone `tsc -b` type-checking against `frontend/tsconfig.json` and `frontend/tsconfig.node.json` therefore cannot execute until `typescript` is installed. (Production bundling via Vite `esbuild` in `npm run build` compiles TypeScript syntax and succeeded, though without semantic type checking.)

### 10.2 Git Diff Whitespace & Secret Tracking Checks
- **Command:** `cd c:\AgroPulseAI\AgroPulse-AI; git diff --check`
- **Exit Code:** `0` (no whitespace errors or malformed patches; Git emitted standard CRLF/LF working-copy line-ending notices only).
- **Command:** `git ls-files *.env* .env* backend/.env*`
- **Exit Code:** `0`
- **Exact Output:** Only `backend/.env.example` is tracked; no real `.env` files or secrets were added to Git tracking.
- **No commit, push, or Git history rewrite occurred.**

### 10.3 Live API Endpoint & Frontend Label Alignment Verification
Executed via `TestClient(app_main.app)` (`backend/venv/Scripts/python.exe`, exit code `0`) and verified against `frontend/src/utils/provenance.ts` resolvers (`node`, exit code `0`):

| Endpoint / Path | Status | Observed API Provenance Fields | Resolved Frontend Label |
|---|---|---|---|
| `GET /model-info` | `200` | `data_classification="MODEL_PREDICTION"`, `is_synthetic=true`, `training_source="synthetic_baseline"`, `source_name="AgroPulse RandomForest (Synthetic Baseline)"`, `as_of_date="2026-12-09T22:47:50.162068"` | `ML Prediction — Trained on Synthetic Data` |
| `POST /predict` | `200` | `data_classification="MODEL_PREDICTION"`, `is_synthetic=true`, `training_source="synthetic_baseline"`, `source_name="AgroPulse RandomForest (Synthetic Baseline)"`, `as_of_date="2026-12-09T22:47:50.162068"` | `ML Prediction — Trained on Synthetic Data` |
| `GET /market-price` | `200` | `data_classification="SYNTHETIC_DEMO_DATA"`, `is_synthetic=true`, `source_name="AgroPulse Formulaic Market Simulator"`, `as_of_date=null` | `Synthetic Demo Data — Not Real Market Prices` |
| `GET /market-data` | `200` | `data_classification="SYNTHETIC_DEMO_DATA"`, `is_synthetic=true`, `source_name="AgroPulse Formulaic Market Simulator"`, `as_of_date=null` | `Synthetic Demo Data — Not Real Market Prices` |
| `GET /api/ai/market-arbitrage` | `200` | `data_classification="SYNTHETIC_DEMO_DATA"`, `is_synthetic=true`, `source_name="AgroPulse Static APMC Hub Simulator"`, `as_of_date=null` | `Synthetic Demo Data — Not Real Market Prices` |
| `GET /weather` *(live Open-Meteo call)* | `200` | `data_classification=null`, `is_synthetic=false`, `source="open-meteo-live"`, `source_name="Open-Meteo Geocoding & Forecast API"`, `as_of_date="2026-12-10T11:30"` | `Live External Weather Data` |
| Weather fallback (`_fallback_weather('Hyderabad')`) | N/A | `data_classification="SYNTHETIC_DEMO_DATA"`, `is_synthetic=true`, `source="regional-model"`, `source_name="AgroPulse Weather Fallback Simulator"`, `as_of_date=null` | `Weather Fallback — Estimated Demo Data` |

### 10.4 Model Artifact Integrity Confirmation
Re-verified via `Get-Item backend\models\*.joblib`:
- `crop_price_v2.joblib`: `13148337` bytes, `09-12-2026 22:47:50` (unchanged)
- `metadata_v2.joblib`: `136` bytes, `09-12-2026 22:47:50` (unchanged)
- `scaler_v2.joblib`: `967` bytes, `09-12-2026 22:47:50` (unchanged)

---

## 11. Final Correction Addendum

Narrowly scoped fixes applied after review (zero datasets downloaded, zero model retraining, zero `.joblib` mutations, and zero commits/pushes):

### 11.1 TypeScript DevDependency & Compiler Verification
- **Command:** `cd c:\AgroPulseAI\AgroPulse-AI\frontend; npm install -D typescript`
  - Added `"typescript": "^7.0.2"` to `frontend/package.json` (`devDependencies`) and updated `frontend/package-lock.json`.
- **Commands & Exact Exit Codes:**
  - `npx tsc -b --pretty false` -> **Exit Code: `2`**
    - Exact error: `tsconfig.node.json(6,25): error TS5108: Option 'moduleResolution=node10' has been removed. Please remove it from your configuration.`
    - Cleanup note: Removed transient `tsc -b` emit files (`vite.config.js`, `vite.config.d.ts`, `tsconfig.node.tsbuildinfo`, `tsconfig.tsbuildinfo`) so working tree stays clean.
  - `npx tsc -p tsconfig.json --noEmit --pretty false` -> **Exit Code: `0`** (zero TypeScript errors across `frontend/src/`).
  - `node --test tests\*.test.mjs` -> **Exit Code: `0`** (5 tests ran: 5 passed, 0 failed).
  - `npm run build` -> **Exit Code: `0`** (`✓ built in 8.39s`).
  - `cd backend; .\venv\Scripts\python.exe -m unittest discover -s tests -v` -> **Exit Code: `0`** (`Ran 21 tests in 55.983s - OK`).
  - `git diff --check` -> **Exit Code: `0`**.

### 11.2 User-Uploaded CSV Unverified Provenance Distinction
- **Schemas (`backend/schemas/prediction.py`):** Added `provenance_status` (`"synthetic"` | `"user_uploaded_unverified"`) and `is_verified_real_data: bool = False` to `PredictionOutput`, `ModelInfoResponse`, and `UploadResponse`.
- **Service (`backend/services/ml_service.py`):** Uploaded CSV retraining (`training_source == "uploaded_csv"`) no longer implies verified real data; it emits `provenance_status="user_uploaded_unverified"`, `is_verified_real_data=False`, `source_name="AgroPulse RandomForest (User-Uploaded CSV — Unverified Provenance)"`, and an unverified-provenance disclaimer while preserving existing `/predict` scoring and `is_synthetic=False` differentiation from `synthetic_baseline`.
- **Frontend (`frontend/src/utils/provenance.ts`, `PredictionCard.tsx`, `Dashboard.tsx`, `DataUpload.tsx`):** Updated `resolvePredictionProvenance` so `uploaded_csv` resolves to **`ML Prediction — User-Uploaded CSV (Unverified)`** unless `is_verified_real_data === true && provenance_status === 'verified_real_data'`. Updated `DataUpload.tsx` post-upload badge to include `(Unverified Provenance)`.

### 11.3 `as_of_date` vs. `model_updated_at` Semantics
- Separated model artifact timestamp from agricultural observation date in `PredictionOutput`, `ModelInfoResponse`, `CropPriceModel.get_provenance()`, `main.py`, `provenance.ts`, and `PredictionCard.tsx`:
  - `model_updated_at`: holds `metadata["last_updated"]` (e.g., `"2026-12-09T22:47:50.162068"`).
  - `as_of_date`: set to `None` whenever actual agricultural observation dates cannot be established (`synthetic_baseline` and unverified `uploaded_csv`), and rendered distinctly in `PredictionCard.tsx` (`Model Updated: ... • Observation Date: Unknown` when `asOfDate` is null).

### 11.4 Observed Post-Correction `/model-info` and `/predict` Payloads
- `GET /model-info`: `data_classification="MODEL_PREDICTION"`, `provenance_status="synthetic"`, `is_verified_real_data=false`, `is_synthetic=true`, `as_of_date=null`, `model_updated_at="2026-12-09T22:47:50.162068"`.
- `POST /predict` (`crop_name="Wheat"`): `data_classification="MODEL_PREDICTION"`, `provenance_status="synthetic"`, `is_verified_real_data=false`, `is_synthetic=true`, `as_of_date=null`, `model_updated_at="2026-12-09T22:47:50.162068"`.

### 11.5 Model Artifact Integrity Confirmation
- `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`) — unchanged.
- `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`) — unchanged.
- `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`) — unchanged.

---

## 12. TypeScript Configuration Addendum

- **Compiler Version:** TypeScript `Version 7.0.2` (`npx tsc --version`)
- **Configuration Change (`frontend/tsconfig.node.json`):**
  - Updated `"moduleResolution"` from `"Node"` (removed in TypeScript 7, which triggered `error TS5108`) to `"Bundler"`, matching `frontend/tsconfig.json`.
  - Added `"skipLibCheck": true` (matching `frontend/tsconfig.json`) so third-party definitions inside `node_modules/vite/dist/node/*.d.ts` do not fail without `@types/node`.
  - Preserved `frontend/tsconfig.json`, project references, and all existing application compiler settings.
- **Verification Commands & Exact Exit Codes:**
  - `npx tsc -b --pretty false` (`frontend/`) -> **Exit Code: `0`**
  - `npx tsc -p tsconfig.json --noEmit --pretty false` (`frontend/`) -> **Exit Code: `0`**
  - `node --test tests\*.test.mjs` (`frontend/`) -> **Exit Code: `0`** (`5 passed, 0 failed`)
  - `npm run build` (`frontend/`) -> **Exit Code: `0`** (`✓ built in 6.10s`)
- **Temporary Compiler-Generated Files Cleanup:** Removed transient `tsc -b` outputs (`frontend/vite.config.js`, `frontend/vite.config.d.ts`, `frontend/tsconfig.node.tsbuildinfo`, `frontend/tsconfig.tsbuildinfo`), verified absent via `git status --short`.
- **Integrity Confirmation:** Application features, provenance logic, API behavior, `.joblib` artifacts (`crop_price_v2.joblib`: `13148337` bytes, `metadata_v2.joblib`: `136` bytes, `scaler_v2.joblib`: `967` bytes), and Git history remain untouched; no commit or push was performed.
