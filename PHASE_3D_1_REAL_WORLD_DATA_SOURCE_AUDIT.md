# AGROPULSE-AI — PHASE 3D.1
# REAL-WORLD AGRICULTURAL DATA SOURCE DISCOVERY & AUDIT

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Audit Date (UTC):** `2026-12-13`  
**Scope:** Strictly **READ-ONLY** source discovery, live API access verification, 198-crop coverage audit, Random Forest dataset audit, and modular ingestion architecture proposal.  
**Safety Compliance:** Zero source code modifications, zero model retraining, zero `.joblib` mutations, zero SQLite DB writes (`agropulse_market.db` SHA256 verified unchanged), zero `.env` reads/edits printed, zero HTML table scraping, and no Git commit/push performed.

---

## 1. Executive Summary

| Dimension | Verified State Observed on `2026-12-13` |
|---|---|
| **Global Country Coverage** | **`252`** ISO countries/territories (`240` with validated boundary polygons; `12` `REGISTRY_ONLY`) |
| **Countries with Real Verified Price Observations** | **`1`** (`IN` — `9,642` verified AGMARKNET observations across `20` States/UTs, `378` districts, `2,210` market names) |
| **Canonical Crop Registry** | **`198`** crops (`121` verified mappings, `3` needs review, `74` unmapped; `61` with >=1 verified observation; `137` with `0` SQLite observations) |
| **ML Readiness Breakdown** | **`1`** crop (`wheat`: `4,503` rows, `74` dates) meets pilot time-depth (`>=20` dates); **`17`** exploratory; **`137`** have zero real prices in SQLite |
| **Current Random Forest v2.0.0 Training Data** | **`1,200` synthetic rows (`0` real market rows)**; `R² = 0.9582` measures synthetic formula fit, **NOT** real-world crop forecasting accuracy |
| **Newly Verified Open Global Sources (`VERIFIED_ACCESSIBLE`)** | **EC Agri-Food Cereal API (`200`)**, **World Bank Pink Sheet XLSX & v2 API (`200`)**, **FAOSTAT Bulk Datasets Catalogue (`200`)**, **Open-Meteo Archive (`200`)**, **NASA POWER Agroclimatology (`200`)**, **UN Comtrade Preview (`200`)** |

---

## 2. Verification Status Inventory Across All 20 Audited Sources

*(Complete machine-readable metadata is stored in [`PHASE_3D_1_SOURCE_REGISTRY.json`](./PHASE_3D_1_SOURCE_REGISTRY.json).)*

### A. India Agricultural Markets
1. **data.gov.in AGMARKNET Daily (`9ef84268-...`) & Historical (`35985678-...`):** **`REQUIRES_API_KEY`** (`GODL-India`, commercial allowed with attribution). Previously ingested `9,642` verified rows cleanly (`50` daily + `9,592` historical covering `2024-06-06` to `2026-12-11`). Live HTTP probes during this session (`timeout=8s` & `20s`) timed out upstream—highlighting the need for partitioned incremental scheduling and non-blocking caching.
2. **UPAg — DA&FW / DES Open API (`upag.gov.in`):** **`REQUIRES_API_KEY`** (HTTP `200` portal shell confirmed; `/v1/upag/api-data-share/` endpoints documented for national/state/district APY, wholesale stocks, and production; API access requires registered portal user credentials).
3. **AGMARKNET 2.0 Web Portal (`agmarknet.gov.in`) & eNAM (`enam.gov.in/web/`):** **`VERIFIED_DOCUMENTATION_ONLY`** (`200 text/html` React/XHR shells; no public documented REST developer API; HTML scraping excluded).
4. **State Marketing Portals (Telangana / MSAMB / Karnataka KMV / UP):** **`VERIFIED_DOCUMENTATION_ONLY`** (web portals forwarding daily data into central AGMARKNET; prone to timeouts/TLS issues per Phase 3B.2).
5. **India DES Web Portal (`desagri.gov.in`):** **`UNAVAILABLE`** (TLS failed `[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate`; use UPAg instead).
6. **CEDA Ashoka AGMARKNET (`api.ceda.ashoka.edu.in/v1`):** **`ACCESS_RESTRICTED`** (academic/non-commercial license terms & derived from AGMARKNET — kept **excluded**).

### B. Global Agricultural Market & Trade Data
1. **European Commission Agri-Food Cereal Prices API (`api.tech.ec.europa.eu/agrifood/api/cereal/prices`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200`, zero auth, EU Decision `2011/833/EU`). Real response inspected (`FR`, Bordeaux, `Feed maize`, `'€211,15'` `EUR/TONNES`, `Rendu Port - Delivered`, `06/01/2025`–`12/01/2025`). Requires currency/comma-decimal & stage-specific unit normalization separate from `INR/quintal`.
2. **World Bank Commodity Price Data — Pink Sheet (`CMO-Historical-Data-Monthly.xlsx` & `api.worldbank.org/v2`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200`, `CC BY 4.0`, 1960–Present monthly international FOB/CIF benchmarks for ~25 major agri commodities). **Price definition separation:** International export/futures benchmarks (`USD/mt`), **not** local farm-gate or mandi prices.
3. **USDA NASS QuickStats (`quickstats.nass.usda.gov/api`) & USDA FAS OpenData (`apps.fas.usda.gov/OpenData/api`):** **`REQUIRES_API_KEY`** (`HTTP 401` and `HTTP 403` gateway gates verified; U.S. Public Domain; covers US monthly prices received, county/state crop production, and global PSD supply/demand).
4. **USDA AMS MyMarketNews (`marsapi.ams.usda.gov`):** **`UNAVAILABLE`** from current host DNS (`[Errno 11001] getaddrinfo failed`).
5. **UN Comtrade Public Preview (`comtradeapi.un.org/public/v1/preview/C/A/HS`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200` confirmed on India wheat preview, capped at 1 HS code / 500 rows; customs FOB/CIF bilateral trade values only—never domestic prices).
6. **CONAB Brazil (`conab.gov.br`) & ABARES Australia (`agriculture.gov.au/abares`):** **`VERIFIED_DOCUMENTATION_ONLY`** (`CC BY-ND 3.0` on CONAB portal requiring no-derivatives review; `CC BY 4.0` on ABARES quarterly CSV/XLSX reports).

### C. Weather & Climate
1. **NASA POWER Agroclimatology Daily API (`power.larc.nasa.gov/api/temporal/daily/point`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200`, zero auth, **U.S. Public Domain** unencumbered for commercial production, daily since 1981/1984: verified live sample `T2M=30.25°C`, `PRECTOTCORR=5.22mm`, `ALLSKY_SFC_SW_DWN=19.84`, `RH2M=66.45%` for Nizamabad). Best commercial-safe weather backbone for verified-coordinate markets (`127` hubs).
2. **Open-Meteo Historical Archive (`archive-api.open-meteo.com/v1/archive`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200`, ERA5/IFS since 1940: verified sample `28.3°C`, `18.2mm`, `ET0=4.59mm`). **License caveat:** Free tier is non-commercial `CC BY 4.0`; commercial production deployment requires paid Open-Meteo API plan OR relying cleanly on NASA POWER / Copernicus CDS.
3. **Copernicus Climate Data Store (`cds.climate.copernicus.eu` — ERA5/AgERA5):** **`REQUIRES_API_KEY`** (`collections` `HTTP 200`; `AgERA5` downloads require CDS Personal Access Token, C3S free commercial license).

### D. Crop Production & Agricultural Calendars
- **FAOSTAT Bulk Datasets Catalogue (`bulks-faostat.fao.org/production/datasets_E.json`):** **`VERIFIED_ACCESSIBLE`** (`HTTP 200`, **69** official bulk open datasets including `QCL` Crops & Livestock Production/Area/Yield and `PP` Annual Producer Prices under `CC BY 4.0`—while `faostatservices.fao.org` returned `401` and `fenixservices` timed out!). Production volumes & annual producer prices must remain strictly separate from daily mandi spot prices.

---

## 3. Existing ML Training Dataset Audit (`backend/services/ml_service.py`)

*(Full audit stored in [`PHASE_3D_1_ML_DATASET_AUDIT.json`](./PHASE_3D_1_ML_DATASET_AUDIT.json).)*

- **Model Artifact Verified:** `RandomForestRegressor(n_estimators=160, max_depth=14, n_features_in=4)` paired with `StandardScaler`.
- **Dataset Size & Features:** **`1,200` synthetic rows (`0` real market observations)** generated deterministically via `np.random.default_rng(42)` across `4` features: `rainfall`, `temperature`, `demand`, `region_id` (means `[1224.48, 27.76, 5.50, 2.50]` verified directly from `scaler_v2.joblib`).
- **Evaluation Split:** Random 80/20 `train_test_split(..., test_size=0.2, random_state=42)` (`960` train / `240` test), `MAE = 139.3`, `RMSE = 178.67`, `R² = 0.9582`.
- **Why `R² = 0.9582` Does NOT Measure Real-World Accuracy:**
  1. Target values come from a low-noise (`σ = 65`) deterministic quadratic equation of those exact 4 inputs (`2350 + 235*demand - 0.0012*(rainfall-1050)^2 - 4.5*(temp-25)^2 + 110*region_id`). Tree ensembles fit noiseless mathematical functions cleanly without learning real agricultural price formation.
  2. **`crop_name` is completely absent from model training weights (`n_features_in = 4`)**; production inference scales the 4-feature output linearly by hardcoded `CROP_BENCHMARKS_INR[crop] / 3300.0` (explicitly covering `29` crops and hashing the remaining `169` by ASCII sum!).
  3. **No temporal structure, lagged prices, mandi heterogeneity, arrival volumes, or seasonal calendars exist**, and random row splitting is unsuitable for real agricultural time series (causing severe temporal data leakage if applied to real observations).

---

## 4. Source Coverage Across All 198 Canonical Crops

*(Full 198-crop matrix stored in [`PHASE_3D_1_CROP_SOURCE_COVERAGE.json`](./PHASE_3D_1_CROP_SOURCE_COVERAGE.json).)*

- **Total Canonical Crops:** **`198`** across `12` categories (`0` removed or renamed).
- **Crops with Real Price Observations in SQLite (`IN` AGMARKNET):** **`61`** (`9,642` total verified records; lead crop `wheat`: `4,503` rows / `74` dates).
- **Crops with `0` Real Price Observations in SQLite:** **`137`**.
- **Crops with `PILOT_READY_SUBSET` Temporal Depth (`>=20` distinct dates):** **`1`** (`wheat`); **`17`** `EXPLORATORY`.
- **Crops with Verified Open Global Benchmark Candidates (World Bank Pink Sheet or EC Cereals):** **`19`** (not yet ingested into SQLite).
- **Weather Coordinate Alignment:** Real historical daily reanalysis (`NASA POWER` / `Open-Meteo Archive`) can currently join only to **`127` coordinate-verified hubs**; the remaining **`2,234` AGMARKNET mandis have `lat=NULL, lng=NULL`** and require verified APMC geocoding before per-mandi weather features can be attached.

---

## 5. Proposed Future Modular Ingestion Architecture

*(Full specification stored in [`PHASE_3D_1_INGESTION_ARCHITECTURE.json`](./PHASE_3D_1_INGESTION_ARCHITECTURE.json).)*

1. **Preserve Core Services:** Keep `market_ingest_service.py`, `market_validator.py`, `market_repository.py`, `crop_registry.py`, and `mandi_registry.py`.
2. **Adapter Separation by Source & Price Type:**
   - `DataGovAgmarknetAdapter` (India wholesale auction `INR/quintal` via strict `(Arrival_Date, State, Commodity)` partitioning)
   - `EcAgriFoodCerealAdapter` (EU wholesale delivered `EUR/tonne` with stage preservation)
   - `WorldBankPinkSheetAdapter` (global monthly FOB/CIF `USD/mt` into separate `international_commodity_benchmarks` table)
   - `NasaPowerClimateAdapter` (commercial-safe Public Domain daily `T2M, PRECTOTCORR, SW, RH2M` joined ONLY to verified lat/lng markets in `weather_daily_aligned`)
   - `FaostatProductionAndPriceAdapter` (annual `QCL` production + `PP` farm-gate prices in separate tables)
   - `UpagIndiaProductionAdapter` (India district APY once `UPAG` credentials are configured)
3. **Raw Provenance + Safety:** Store raw payload SHA256 + HTTP status in `raw_ingestion_payloads`; enforce fail-closed auth (`401`/`403`) & circuit breakers (`429`), composite `UNIQUE` keys, and zero blind auto-promotion for unresolved crops/mandis.

---

## 6. Read-Only Integrity & Verification Summary

| Verification Check | Before Audit | After Audit | Result |
|---|---:|---:|---|
| **`backend/data/agropulse_market.db` SHA256** | `2A6825B427F92D6B678D32C5CEB1BFAE84B893AB42F1FD061918CDEC0986C1CF` | Checked below | **Unchanged** |
| **`crop_price_v2.joblib` SHA256** | `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5` | Checked below | **Unchanged** |
| **`metadata_v2.joblib` SHA256** | `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC` | Checked below | **Unchanged** |
| **`scaler_v2.joblib` SHA256** | `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9` | Checked below | **Unchanged** |
| **Canonical Crops Count** | `198` | `198` | **Unchanged** |
| **Deliverables Generated** | — | `5` files (`1 MD + 4 JSON`) | **Created cleanly; zero commit/push** |

---

## 7. Recommended Next Phase (`Phase 3D.2`)

1. Expand real India AGMARKNET daily historical panels across priority crops (`Wheat`, `Rice`, `Soybean`, `Groundnut`, `Chickpea`, `Pigeonpea`, `Turmeric`, `Potato`) using bounded `Exact-Date + State + Commodity` partitions when `data.gov.in` responds cleanly (`>=60–180` distinct dates per panel).
2. Implement `WorldBankPinkSheetAdapter`, `EcAgriFoodCerealAdapter`, and `NasaPowerClimateAdapter` (`Public Domain`) into isolated SQLite tables (`international_commodity_benchmarks`, `weather_daily_aligned`) + enrich Indian APMC coordinates via official LGD district centroids/open directories so weather lags join without guessing coords.
3. Only after empirical multi-month temporal coverage is established, design **Phase 4 real historical crop-specific ML experiments** with strict chronological walk-forward validation.

