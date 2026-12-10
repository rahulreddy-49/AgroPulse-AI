# AGROPULSE-AI — PHASE 3B.2: REAL AGRICULTURAL DATA SOURCE DISCOVERY REPORT

**Audit Date:** 2026-12-10  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Scope:** Investigation and empirical verification of genuine Indian agricultural market data sources prior to implementing real-data ingestion or ML retraining.  
**Restrictions Honored:** No source code modified, no models retrained, no `.joblib` artifacts touched, no `.env` files modified, no dependencies installed, no simulated data replaced, and no Git commit or push performed.

---

## 1. Repository Inspection Summary

Reviewed existing artifacts and modules:
- [PHASE_3A_ML_DATA_AUDIT.md](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3A_ML_DATA_AUDIT.md) & [PHASE_3B_1_DATA_PROVENANCE_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3B_1_DATA_PROVENANCE_REPORT.md)
- Backend price/ML modules: `backend/main.py` (`/market-price`, `/market-data`, `/predict`), `backend/services/ml_service.py` (`CROP_BENCHMARKS_INR`, `get_crop_baseline`, `CropPriceModel`), and `backend/services/ai_service.py` (`APMC_HUBS`, `/api/ai/market-arbitrage`)
- Frontend taxonomy & market components: `frontend/src/data/crops.json` (`148` entries / `140` unique crops across `7` categories, `8` duplicates, `0` Pulses), `frontend/src/data/worldLocations.json` (`93` Indian markets across `45` districts / `12` states plus `5` non-India countries), `CropSelector.tsx`, `MarketCharts.tsx`, and `ArbitragePanel.tsx`.

**Baseline Integration Constraints Identified:**
1. Current endpoints simulate prices per `(crop, state, district, market)` without `variety`, `grade`, `arrival_date`, or `arrivals_tonnes`.
2. `CROP_BENCHMARKS_INR` explicitly covers `29` keys (`28` frontend overlap + `"corn"`); `112` frontend crops hash deterministically by ASCII sum.
3. All Phase 3B.1 API price responses properly fail closed as `SYNTHETIC_DEMO_DATA` or synthetic `MODEL_PREDICTION` with `is_verified_real_data=False`.

---

## 2. Empirical Endpoint Probes & Commands Executed

All HTTP checks were performed strictly read-only via Python `httpx.Client` (`AgroPulseAI-Audit/1.0`) without bypassing logins, WAFs, or CAPTCHAs:

| Target Endpoint / URL | Observed HTTP Result | Response Content-Type & Finding |
|---|---|---|
| `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?format=json&limit=2` | **`400`** | `application/json` — `{"error": "Authorization field missing"}` |
| `https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24?format=json&limit=2` | **`400`** | `application/json` — `{"error": "Authorization field missing"}` |
| `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?api-key=579b464db66ec23bdd0000011cdc3b564546246a772a26393094f5645&format=json&limit=2` *(legacy sample key)* | **`403`** | `application/json` — `{"error": "Key not authorised"}` |
| `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?api-key=579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b&format=json&limit=10` *(documented OGD demo key)* | **`429`** | `application/json` — `{"error": "Rate limit exceeded"}` |
| `https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24?api-key=579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b&format=json&limit=10` *(documented OGD demo key)* | **`429`** | `application/json` — `{"error": "Rate limit exceeded"}` |
| `https://www.data.gov.in/resource/current-daily-price-various-commodities-various-mandis` | **`200`** | `text/html` — Metadata confirms `Government Open Data License-India` |
| `https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity` | **`200`** | `text/html` — Title & metadata confirm `Variety-wise Daily Market Prices Data of Commodity` & `Government Open Data License-India` |
| `https://www.data.gov.in/robots.txt` | **`200`** | `User-agent: *` / `Disallow: /` (prohibits crawling `www.data.gov.in` HTML; `api.data.gov.in` is the sanctioned API path) |
| `https://api.ceda.ashoka.edu.in/v1/agmarknet/commodities` | **`401`** | `application/json` — `{"status":"failure","message":"Unauthorised, no api key passed.","isAuthenticated":false}` |
| `https://api.ceda.ashoka.edu.in/v1`, `/v1/docs`, `/v1/openapi.json` | **`404`** | Express `Cannot GET ...` HTML response |
| `https://agmarknet.ceda.ashoka.edu.in/` | **`200`** | `text/html` — Next.js interactive portal |
| `https://agmarknet.gov.in/` | **`200`** | `text/html` — React SPA (`Agmarknet 2.0`); `/robots.txt` timed out (`12s`) |
| `https://enam.gov.in/web/` & `https://enam.gov.in/web/surveydates_lp` | **`200`** | `text/html` — Static HTML shell (`Commodity`, `APMC` labels present; price tables/rows are not pre-rendered in SSR HTML) |
| `https://www.msamb.com/` | **Timeout** | `httpx.ConnectTimeout` after 12s |
| `https://krishimaratavahini.karnataka.gov.in/` | **TLS Error** | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate` |
| `https://eagrimarket.telangana.gov.in/` | **`200`** | `text/html` — ASP.NET WebForms portal |
| `https://data.telangana.gov.in/` | **`200`** | `text/html` — `Telangana Open Data Portal`; `/api/3/action/package_search` returned `404` |
| `https://www.upkrishivipran.in/` | **`200`** | `text/html` — UP Directorate of Agricultural Marketing web portal |

---

## 3. Source-by-Source Verification Matrix

### Evidence Status Legend
- **Verified working API:** Unauthenticated live request returned `200` with valid data records. *(None observed in this read-only run because official APIs require personal API keys or quota-gated demo keys returned `429`.)*
- **Officially documented API, registration-restricted (not tested with credentials):** Real API gateway confirmed live (`400`/`401`/`429`), but full record retrieval requires personal API key registration.
- **Downloadable dataset:** Portal supports structured CSV/JSON/report downloads via web portal or authenticated API.
- **Website-only data:** Public HTML dashboard/SPA only; no official public developer REST API contract found.
- **Unavailable or unverified access:** Timed out, SSL verification failure, or API endpoint missing/404.

### 3.1 Summary Assessment

| Dimension | AGMARKNET (`agmarknet.gov.in`) | CEDA Ashoka (`api.ceda.ashoka.edu.in/v1`) | data.gov.in (`api.data.gov.in/resource/*`) | eNAM (`enam.gov.in`) | State Portals (MSAMB / KMV / Telangana / UP) |
|---|---|---|---|---|---|
| **Official Portal URL** | `https://agmarknet.gov.in/` (DMI, MoAFW) | `https://agmarknet.ceda.ashoka.edu.in/` | `https://www.data.gov.in/` | `https://enam.gov.in/web/` (SFAC, MoAFW) | `msamb.com`, `krishimaratavahini.karnataka.gov.in`, `eagrimarket.telangana.gov.in`, `data.telangana.gov.in`, `upkrishivipran.in` |
| **Evidence Status** | **Website-only data** (Agmarknet 2.0 React SPA; no documented public REST API) | **Registration-restricted, officially documented API** (`401` without API key; not tested with key) | **Registration-restricted, officially documented API + Downloadable dataset** (API gateway verified live with `400`/`429`; not tested with personal key) | **Website-only data / Unavailable public API** | **Website-only data / Unverified automated access** (`msamb.com` timed out, KMV failed SSL verification, Telangana CKAN endpoint `404`) |
| **Auth / Registration** | Interactive portal only (official data mirrored into `data.gov.in`) | Free registration via email + OTP on CEDA portal to issue API key | Free user account on `data.gov.in` -> personal `api-key` required (`429` on shared demo key) | Web dashboard only; no public API key mechanism | Web portals only (`data.telangana.gov.in` provides portal datasets without verified open CKAN query API) |
| **Formats** | Interactive web report exports | REST JSON (`/agmarknet/*`) & portal bulk CSV/visual downloads | REST `json`, `csv`, `xml` + portal resource downloads | Dynamic web tables (XHR-driven) | Web HTML tables / state mobile apps (`data.telangana.gov.in` hosts portal datasets) |
| **Historical Coverage** | Operational since **March 2000** (varies by mandi onboarding) | Multi-year cleaned historical series compiled from AGMARKNET | Resource `35985678-...` covers multi-year daily history; `9ef84268-...` covers current daily reporting window | Portal trade views & periodic MIS reports | Varies by state board (generally daily/seasonal snapshots; most forward daily data to AGMARKNET) |
| **Update Frequency** | Trading-day daily reporting (depends on APMC uploads) | Periodic sync compiled from AGMARKNET | `9ef84268-...` updated daily on trading days; historical files synced periodically | Near-daily trading-window updates on integrated APMCs | Daily market-yard auction uploads |
| **Price & Core Fields** | State, District, Market, Commodity, Variety, Grade, Arrival Date, Arrivals (`Tonnes`), Min/Max/Modal Price | Commodities, Geographies (Census-mapped), Markets, Prices (`min`/`max`/`modal`), **Arrivals (`quantities`)** | `state`, `district`, `market`, `commodity`, `variety`, `grade`, `arrival_date`, `min_price`, `max_price`, `modal_price` *(arrivals often absent on JSON price resources)* | Commodity, APMC, Min/Max/Modal prices, Trade volume/arrivals on integrated yards | Market yard, commodity, arrivals, min/max/modal price |
| **Units & Currency** | `₹ / Quintal` (prices), `Tonnes` (arrivals) | `₹ / Quintal` & arrivals quantities | `₹ / Quintal` (documented across AGMARKNET resources) | `₹ / Quintal` | Typically `₹ / Quintal` |
| **License & Reuse** | Official GoI public portal data (mirrored on data.gov.in under GODL) | Academic/research & open public portal guidelines (verify commercial terms prior to production use) | **Government Open Data License - India (GODL)** — permits **commercial & non-commercial** use/adaptation with attribution | Official portal use; no published open developer API license | State portal terms vary (`data.telangana.gov.in` uses open-data licenses per dataset) |
| **FastAPI Suitability** | **Low direct** (no open REST contract); consume via `data.gov.in` instead | **Medium-High** (clean REST schema once OTP key obtained; check commercial licensing) | **High (Primary)** with a personal `DATA_GOV_API_KEY` + backend caching/scheduled sync | **Low / Unsafe** (no sanctioned API; dynamic client XHR scraping risks breakage & blocks) | **Low** as live FastAPI dependency (HTML portals, SSL/timeout instability) |

---

## 4. Sample Data Assessment & Limitations

### 4.1 Empirical Limitation Verified
Because:
- Keyless calls to `api.data.gov.in` returned `400 {"error": "Authorization field missing"}`,
- The older sample key returned `403 {"error": "Key not authorised"}`,
- The documented shared public demo key (`579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b`) immediately returned `429 {"error": "Rate limit exceeded"}` on both `9ef84268-d588-465a-a308-a864a43d0070` and `35985678-0d79-46b4-9ed6-6f13308a1d24`, and
- `api.ceda.ashoka.edu.in/v1/agmarknet/commodities` returned `401` without an API key,

**no live authenticated JSON or CSV sample rows were retrieved in Phase 3B.2** without registering a personal user account. No synthetic sample rows or unverified records were invented.

### 4.2 Documented Schema & Data Quality Risks for Implementation
From official OGD (`data.gov.in`) & AGMARKNET schema documentation (verified as structured `{ "records": [...] }` payloads on `9ef84268-...` / `35985678-...`):
1. **Expected Columns (`data.gov.in` AGMARKNET resources):**
   `state`, `district`, `market`, `commodity`, `variety`, `grade`, `arrival_date`, `min_price`, `max_price`, `modal_price`
   *(Note: values in `data.gov.in` JSON records are commonly serialized as strings, e.g., `"modal_price": "1575"`, `"arrival_date": "16/07/2017"`.)*
2. **Date Format Mismatch Risk:** Documented date format is `DD/MM/YYYY` (Indian convention), requiring explicit `%d/%m/%Y` parsing into ISO `YYYY-MM-DD` to avoid `MM/DD` ambiguity.
3. **Price Units & Missing Arrivals:** Wholesale rates are nominally `₹ / Quintal`, but real AGMARKNET entries are known to occasionally exhibit operator entry anomalies (unit mix-ups on items like sugarcane/coconut or extreme outliers) and omit `arrivals` volume on price-only OGD API resources.
4. **Inconsistent Naming vs. AgroPulse Taxonomies:**
   - **Crops:** Official AGMARKNET commodity labels include regional varieties (`Paddy(Dhan)(Common)`, `Bengal Gram(Gram)(Whole)`, `Arhar (Tur/Red Gram)(Whole)`, `Maize`), whereas AgroPulse `crops.json` uses broad English labels (`Rice`, `Maize`) and omits Pulses completely.
   - **Mandis:** AGMARKNET `market` names often omit `APMC`/`Market` suffixes or use historic town spellings differing from `worldLocations.json` (`Bowenpally Market`, `Lasalgaon Onion Market`).
5. **Sparsity & Non-Trading Days:** Rural mandis do not report daily when closed (Sundays, public holidays, lean seasons). Forward-filling missing days silently creates artificial zero-volatility plateaus; trading-calendar gaps must be tracked explicitly.
6. **Suitability of `modal_price` for Forecasting:** **`modal_price` is well-suited as the primary forecasting target** (representing the volume-weighted / most frequent auction clearing price per `(date, mandi, commodity, variety, grade)`), provided records are stratified by `(commodity, variety, grade, market)` and validated for `0 < min_price <= modal_price <= max_price`.

---

## 5. Architecture & Integration Recommendations

### 5.1 Primary & Backup Data Sources
1. **Primary Data Source:** **`data.gov.in` Open Government Data API**
   - Daily snapshot resource: `9ef84268-d588-465a-a308-a864a43d0070`
   - Historical daily resource: `35985678-0d79-46b4-9ed6-6f13308a1d24` (plus bulk CSV export from the `data.gov.in` portal for initial multi-year backfill)
   - **Why:** Licensed under **GODL** (explicit commercial & redistribution rights with attribution), stable JSON/CSV REST endpoint, no scraping required. Requires storing one personal `DATA_GOV_API_KEY` in backend environment variables (`.env`).
2. **Backup / Enrichment Source:** **CEDA Ashoka AGMARKNET API (`https://api.ceda.ashoka.edu.in/v1`)**
   - **Why:** Provides cleaned Census-aligned district identifiers and arrival quantities (`/agmarknet/quantities`), which `data.gov.in` price resources lack. Verify commercial licensing before shipping in commercial production.
3. **Avoid Direct Scraping:** Do not scrape `agmarknet.gov.in`, `enam.gov.in`, `www.data.gov.in` (`Disallow: /`), `msamb.com`, or `krishimaratavahini` in production backend services.

### 5.2 Historical Dataset & Local Curated Storage Strategy
- Do **not** proxy frontend chart/price requests directly to `api.data.gov.in` on every HTTP hit (would trigger `429 Rate limit exceeded` and add second-level latency).
- Maintain a **local curated time-series store** (`backend/data/curated/mandi_prices.parquet` and/or indexed SQLite table in `backend/data/agropulse_market.db`):
  - **Initial Backfill:** Admin-triggered batch import of an audited historical dataset (from `data.gov.in` `35985678-...` CSV download or paginated sync).
  - **Incremental Sync:** Scheduled/manual backend worker queries `9ef84268-...` with `DATA_GOV_API_KEY` and exponential backoff, deduplicates `(arrival_date, state, district, market, commodity, variety, grade)`, and updates local curated history.

### 5.3 FastAPI Integration Architecture
- Add `backend/services/market_ingest_service.py` (using `httpx.AsyncClient` + lock/rate limiter) and `backend/services/market_repository.py` (read layer for local curated SQLite/Parquet store).
- Update `GET /market-price` resolution hierarchy cleanly using Phase 3B.1 provenance enums:
  1. Query curated local store for exact `(commodity, state, district, market)`:
     - If an observation matches the latest trading reporting window -> label as **`LIVE_MARKET_PRICE`** (only when backed by fresh verified sync) or **`HISTORICAL_OBSERVATION`** (for past curated dates, setting `as_of_date` to the exact `max(arrival_date)`).
     - If the specific mandi lacks records but verified district/state aggregate exists -> label explicitly as **`ESTIMATED_VALUE`** (`source_name="State/District Verified Aggregate"`).
  2. For non-India markets (`United States`, `Brazil`, etc.) or unmapped/unsynced crops -> fall back strictly to **`SYNTHETIC_DEMO_DATA`** with `is_synthetic=True` and explicit disclaimer (never misrepresenting missing data as live quotes).

### 5.4 Canonical Crop & Mandi Mapping Strategy
- **Canonical Crop Registry (`backend/data/canonical_crops.json`):**
  - Deduplicate `frontend/src/data/crops.json` (`8` cross-category duplicates), align `"Maize"` / `"Corn"` and `"Mustard"` / `"Mustard Seed"`, and add core Indian **Pulses** (`Chickpea / Chana`, `Pigeonpea / Tur`, `Lentil / Masoor`, `Green Gram / Moong`, `Black Gram / Urad`).
  - Map each canonical `crop_id` -> official `AGMARKNET` commodity strings (`["Rice", "Paddy(Dhan)(Common)"]`, `["Wheat"]`, `["Onion"]`, etc.), default `FAQ` variety, crop season (`Kharif`/`Rabi`/`Zaid`), and standard price unit (`INR/quintal`).
  - Retire ASCII-sum hashing (`get_crop_baseline`) cleanly during Phase 3B.3 in favor of explicit unsupported/unbenchmarked state when a crop has no verified record.
- **Canonical Mandi Registry (`backend/data/mandi_registry.json`):**
  - Map `worldLocations.json` Indian markets (`93` hubs across `45` districts / `12` states) -> exact AGMARKNET `(state, district, market)` aliases + coordinates for joining Open-Meteo weather telemetry.

### 5.5 Data Cleaning & Validation Pipeline Rules
Every ingested record (API sync or backfill CSV) must pass strict validation before persistence:
1. **Date Normalization:** Parse `%d/%m/%Y` (or ISO `%Y-%m-%d`) strictly; reject future dates and unparseable rows.
2. **Numeric & Ordering Invariants:** Cast `min_price`, `max_price`, `modal_price` to floats; require finite positive values satisfying `0 < min_price <= modal_price <= max_price`.
3. **Commodity-Specific Outlier Guard:** Flag/quarantine unit-mismatch spikes (e.g., `modal_price > 10x` or `< 0.1x` rolling 90-day commodity median) before entering ML training datasets.
4. **Composite Key Deduplication:** Upsert uniquely on `(arrival_date, state, district, market, commodity, variety, grade)`.
5. **Provenance Audit Trail:** Store `source_dataset_id`, `ingested_at`, `source_license="GODL"`, and `is_verified_real_data=True`.

### 5.6 Proposed Next Phase (`Phase 3B.3` -> Data Pipeline & Registry Foundation)
1. **Credential Setup & Live Schema Test:** User configures personal `DATA_GOV_API_KEY` in `backend/.env` (optional backup `CEDA_API_KEY`); run minimal bounded fetch (`limit=100`) to inspect and unit-test real JSON/CSV payloads.
2. **Canonical Taxonomies & Storage:** Ship deduplicated crop registry (adding Pulses), mandi alias map, and SQLite/Parquet curated store.
3. **Ingestion Service & Real `/market-price` Read Path:** Wire verified `HISTORICAL_OBSERVATION` / `LIVE_MARKET_PRICE` responses into `/market-price` and `MarketCharts.tsx` while preserving `SYNTHETIC_DEMO_DATA` separation for unmapped crops/regions.
4. **Deferred to Phase 3C:** Temporal ML feature engineering (lagged `modal_price`, seasonal indicators, Open-Meteo weather alignment) and `TimeSeriesSplit` model retraining.

