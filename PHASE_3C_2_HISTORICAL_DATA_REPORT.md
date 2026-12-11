# AGROPULSE-AI — PHASE 3C.2: HISTORICAL AGMARKNET DATA COLLECTION REPORT

**Date:** 2026-12-12 IST (`2026-12-11` UTC)  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Verify live accessibility, schema, date span, pagination, and filtering of historical AGMARKNET resource `35985678-0d79-46b4-9ed6-6f13308a1d24`, implement a safe bounded incremental collector with explicit provenance preservation and malformed-record persistence, execute a bounded historical pilot (`<= 500` records), and audit coverage and quality without retraining `.joblib` models or altering `.env`.

---

## 1. Historical Resource Accessibility and HTTP Result

Tested directly against `https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24` using `DATA_GOV_API_KEY` from `backend/.env` (length `56`; zero secrets exposed or logged):

- **HTTP Status:** **`200 OK`** (`application/json`)
- **Total Indexed Records (`total`):** **`83,645,159`**
- **Supported Filter & Sort Controls Observed Live:**
  - `filters[Arrival_Date]=DD/MM/YYYY` — **Exact-date equality works** (`10/12/2026` -> `18,762` rows, `11/12/2026` -> `2` rows, `10/12/2025` -> `19,321` rows, `10/12/2024` -> `19,627` rows).
  - `filters[State]` & `filters[Commodity]` — Exact-value filters work (`Maharashtra` -> `6,621,772` rows, `Wheat` -> `3,570,085` rows).
  - **Range operator limitation:** `filters[Arrival_Date][gte]`, `filters[Arrival_Date][lte]`, and `filters[Arrival_Date.gte]` do **not** work; `data.gov.in` silently returns `0` records (`total: None` or `0`).
  - `sort[Arrival_Date]=asc` and `sort[Arrival_Date]=desc` — **Both work** across the full index.
  - Declared `order` fields: `Market`, `Commodity`; declared `field_exposed`: `State`, `District`, `Commodity`, `Arrival_Date` (`format: dd-MM-yyyy`).
- **Pagination Behavior Observed Live:**
  - `limit=100` (`count=100`), `limit=500` (`count=500`), and `limit=1000` (`count=1000`) all returned `HTTP 200`.
  - `offset=9995, limit=5` and `offset=10000, limit=5` succeeded, whereas deep offset `offset=83645149` failed silently (`HTTP 200, total=None, count=0`).

---

## 2. Resource ID, Source Details, and Schema Differences

- **Resource UUID:** `35985678-0d79-46b4-9ed6-6f13308a1d24`
- **Portal Title / Description:** `Variety-wise Daily Market Prices Data of Commodity`
- **Publisher (`org`):** `['Ministry of Agriculture and Farmers Welfare', 'Department of Agriculture and Farmers Welfare', 'Directorate of Marketing and Inspection (DMI)']`
- **Metadata Timestamps:** `created_date: 2023-09-19T06:43:03Z`, `updated_date: 2026-12-10T23:33:59Z`, `active: 1`
- **Schema vs. Current Daily Resource (`9ef84268-d588-465a-a308-a864a43d0070`):**
  - Unlike `9ef84268-...` (lowercase snake_case JSON fields with numeric double prices), `35985678-...` uses **Title/PascalCase keys**: `Arrival_Date`, `Commodity`, `Commodity_Code` *(extra identifier)*, `District`, `Grade`, `Market`, `Max_Price`, `Min_Price`, `Modal_Price`, `State`, `Variety`.
  - Historic rows serialize `Min_Price`/`Max_Price`/`Modal_Price` as JSON strings (`"2862"`), while recent December 2026 rows serialize them as JSON integers/floats (`4200`, `6.35`).
  - Arrival quantity/tonnage fields remain **absent** in `35985678-...`.

---

## 3. Earliest and Latest Arrival Dates Verified

- **Source-Wide Span Verified via `sort[Arrival_Date]=asc` / `desc`:**
  - **Earliest date in `35985678-...`:** **`2001-01-10`** (`10/01/2001`)
  - **Latest date in `35985678-...`:** **`2026-12-11`** (`11/12/2026`, `2` early Malappuram rows as of `2026-12-10T23:33:59Z`, preceded by full daily batch `2026-12-10` with `18,762` rows)
- **Pilot DB Ingestion Date Coverage (`2026-12-06` to `2026-12-11`):**
  - `earliest_arrival_date`: **`2026-12-06`**
  - `latest_arrival_date`: **`2026-12-11`**

---

## 4. Pipeline Implementation & Bounded Pilot Ingestion Statistics

### Backend Architecture Enhancements (`<= 500` Cap)
- [market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py): Added `sync_historical_resource(...)` (`HARD_MAX_HISTORICAL_RECORDS_PER_RUN = 500`, `HARD_MAX_HISTORICAL_PAGES = 20`, `MAX_API_OFFSET = 10000`, `timeout >= 25.0s`), supporting exact `filters[Arrival_Date]` multi-day sweeps (`<= 30` days) and sorted `sort[Arrival_Date]` sweeps with early boundary cutoff, zero retries on `400/401/403/429`, and bounded backoff (`max_retries=2`) on transient `5xx`/timeouts.
- [market_validator.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_validator.py): Added `RejectedMarketRecord` and `[date_from, date_to]` boundary checks (`out_of_range` tracking separated from schema-malformed rejections).
- [market_repository.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py): Added `rejected_records` persistence table (so malformed records are never silently discarded), forward-compatible schema migration on `ingestion_runs` (`inserted_count`, `updated_count`, `date_from`, `date_to`), and date-span/source summary in `get_stats()`.
- [market_price_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_price_service.py): Ensured observations from `35985678-...` are always labeled **`HISTORICAL_OBSERVATION`** (`is_synthetic=False`, `is_verified_real_data=True`), never mislabeled `LIVE_MARKET_PRICE`.
- [main.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/main.py): Added `POST /admin/ingest/data-gov/historical` gated by `require_admin_api_key`.

### Pilot Run Counts (`date_from="2026-12-06"`, `date_to="2026-12-11"`, `per_date_limit=80`, `max_records=450`)

| Execution Run | Status | Fetched | Accepted | Inserted | Updated | Rejected | Duplicates | Quarantined |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Pilot Run 1** (`2026-12-06..2026-12-11`, 6 pages) | `success` | `402` | `401` | **`401`** | `0` | `0` | `0` | **`1`** |
| **Pilot Run 2** (same window re-query, 6 pages) | `success` | `402` | `401` | **`94`** *(shard slice diff)* | `0` | `0` | **`307`** | **`1`** |
| **Pilot Run 3** (complete single date `target_dates=["2026-12-11"]`) | `success` | `2` | `2` | **`0`** | `0` | `0` | **`2`** | `0` |

- **Stored Historical Observations (`source_dataset_id = 35985678-...`):** **`495`** *(stays cleanly within the `<= 500` pilot cap)*
- **Combined Database Total (`market_observations`):** **`545`** (`50` Phase 3B.4 daily observations + `495` Phase 3C.2 historical observations)
- **Phase 3B.4 Baseline Preservation:** Verified **100% unchanged** (`id <= 50`: all 50 daily observations match field-for-field before and after historical pilot).

---

## 5. Distinct Geographic and Crop Coverage

### Historical Resource Pilot Subset (`495` rows)
- **Distinct Commodities Reported:** **`45`** (`27` matched to canonical crop IDs across **`205` (`41.4%`)** rows; `18` unmapped commodity labels across **`290`** rows)
- **Distinct Mandis:** **`330`** (`5` exact canonical hubs matching `worldLocations.json` across `6` rows; `325` additional regional APMCs tracked safely in `unmapped_markets`)
- **Distinct States / UTs:** **`20`**
- **Distinct Districts:** **`177`**

### Combined Curated Database (`545` rows across `9ef84268-...` + `35985678-...`)
- **Total Verified Observations:** **`545`**
- **Distinct Raw Commodities:** **`55`** (**`31`** canonical `crop_id`s matched)
- **Distinct Mandis:** **`354`**
- **Distinct States / UTs:** **`21`** (`350` unmapped market rows across daily + historical streams tracked cleanly)
- **Distinct Districts:** **`185`**

---

## 6. Crop-Wise and Mandi-Wise Coverage Breakdown

- **By Arrival Date (`495` historical rows):**
  - `2026-12-06`: `79` rows (`9` crops, `69` markets)
  - `2026-12-07`: `90` rows (`25` crops, `71` markets)
  - `2026-12-08`: `114` rows (`27` crops, `102` markets)
  - `2026-12-09`: `130` rows (`24` crops, `117` markets)
  - `2026-12-10`: `80` rows (`4` crops, `80` markets)
  - `2026-12-11`: `2` rows (`1` crop, `2` markets)
- **Top Canonical-Matched Crops in Pilot:** `Papaya` (`30`), `Soyabean` -> `soybean` (`23`), `Paddy(Common)` -> `rice` (`22`), `Wheat` -> `wheat` (`21`), `Bengal Gram(Gram)(Whole)` -> `chickpea_chana` (`15`), `Maize` -> `maize` (`15`), `Pumpkin` (`11`), `Groundnut` (`10`), `Red gram/Arhar/Tur(whole)` -> `pigeonpea_tur` (`9`), `Black Gram(Urd Beans)(Whole)` -> `black_gram_urad` (`8`), `Mustard` (`5`), `Corriander seed` -> `coriander` (`4`), `Onion` (`4`), plus `Bajra`, `Banana`, `Garlic`, `Kabuli Chana`, `Lentil(Masur)`, `Linseed`, `Green Gram(Moong)`, `Sesamum`, `Apple`, `Carrot`, `Coriander(Leaves)`, `Ginger(Dry)`, `Orange`, `Potato`.
- **Top Unmapped Commodity Strings Preserved Without Guessing (`290` rows):** `Tapioca` (`64`), `Thondekai` (`59` — regional name for Ivy Gourd), `Firewood` (`53` — non-food forestry commodity), `Ridgeguard(Tori)` (`52`), `Raddish` (`32`), `Chikoos(Sapota)` (`12`), `Green Peas` (`5`), `Lak(Teora)` (`2` — Lathyrus), `Cow` (`2`), `buttery` (`1`), `She Buffalo` (`1`), `Ox` (`1`), `Goat` (`1`), `Methi Seeds` (`1`), `Kodo Millet(Varagu)` (`1`), `Isabgul(Psyllium)` (`1`), `French Beans(Frasbean)` (`1`), `Chili Red` (`1`).
- **Top States Coverage:** `Madhya Pradesh` (`155` rows / `80` markets / `32` crops), `Tamil Nadu` (`150` / `92` / `6`), `Uttar Pradesh` (`56` / `48` / `3`), `Maharashtra` (`35` / `25` / `12`), `Keralam` (`29` / `24` / `5`), `Punjab` (`14`), `Odisha` (`12`), plus `West Bengal`, `Haryana`, `Karnataka`, `Telangana`, `Goa`, `Gujarat`, `Himachal Pradesh`, `Uttarakhand`, `NCT of Delhi`, `Rajasthan`, `Andaman and Nicobar`, `Assam`, `Chattisgarh`.
- **Canonical `worldLocations.json` Mandi Matches (`6` historical rows):** `APMC Solapur` (`Solapur`, `Maharashtra`), `Khanna APMC` (`Ludhiana`, `Punjab`), `Rajpura APMC` (`Patiala`, `Punjab`), `Bowenpally APMC` (`Hyderabad`, `Telangana`), and `Sealdah Koley Market APMC` (`Kolkata`, `West Bengal`).

---

## 7. Missing Values and Real Data-Quality Issues Observed

1. **Real Price Typo Outlier Quarantined:** `Madhya Pradesh / Dhar / Manawar APMC` `Maize` (`2026-12-06`) reported `Min_Price: 6.35`, `Modal_Price: 2500`, `Max_Price: 2700` — flagged by `MAX_INTRADAY_SPREAD_RATIO` (`> 20x`) and quarantined cleanly into `quarantined_records` with full raw JSON preserved rather than polluting `market_observations`.
2. **Unspecified/Generic Variety & Grade:** Out of `495` stored rows, `103` (`20.8%`) carry `Other`/`Unspecified` variety and `211` (`42.6%`) carry `Local`/`Unspecified` grade; `122` (`24.6%`) report zero intraday price spread (`min_price == max_price == modal_price`).
3. **Regional Spelling Variants:** Official API records mix `"Keralam"` (`29` rows) alongside `"Kerala"` (earlier `2025` sample), and `"Chattisgarh"` (`1` row vs `"Chhattisgarh"`). Similarly, livestock (`Cow`, `Ox`, `She Buffalo`, `Goat`) and non-crop commodities (`Firewood`) appear alongside agricultural crops.
4. **No Missing Required Fields or Malformed Dates in Pilot Slice:** `rejected = 0` (`401` accepted + `1` quarantined out of `402` fetched per run).

---

## 8. Duplicate, Idempotency, and Overlap Analysis

- **Same-Key Cross-Resource Overlap:** Between our `50` Phase 3B.4 daily records (`2026-12-11`, `9ef84268-...`) and `495` historical rows (`2026-12-06..2026-12-11`, `35985678-...`), exact SQL join returned **`0` overlapping rows** because the `2` historical `2026-12-11` records were in `Malappuram (Keralam)`, whereas the Phase 3B.4 page-1 slice captured `Kasargod (Keralam)` and 6 other states. Isolated unit testing verified that when both resources report the exact same `(arrival_date, state, district, market, commodity, variety, grade)` and price, `MarketRepository` detects it cleanly as a duplicate without creating duplicate rows or overwriting verified data.
- **Why Pilot Run 2 Inserted `94` Additional Rows (`duplicates=307`):** Because `per_date_limit=80` sampled the first 80 rows out of ~18,000–19,000 daily hits per date without a `sort[Market]` tie-breaker, Elasticsearch shard ordering differed slightly on the second request (`307` identical records deduplicated with `updated=0`, plus `94` additional distinct records from `2026-12-07..09`). Running **Pilot Run 3** on the complete `2026-12-11` partition (`target_dates=["2026-12-11"]`, `total=2`) verified **exact zero-insert idempotency (`inserted=0, updated=0, duplicates=2`)**.

---

## 9. Genuine Multi-Year History Availability Assessment

**Confirmed YES (Empirically Verified via API Queries):**
- `35985678-0d79-46b4-9ed6-6f13308a1d24` genuinely hosts **`83,645,159`** historical records spanning **`2001-01-10` through `2026-12-11`** (`25+` years of AGMARKNET history), verified across direct sample checks on `10/01/2001`, `21/03/2006`, `27/07/2007`, `01/01/2010`, `10/12/2024` (`19,627` rows), `10/12/2025` (`19,321` rows), and `10/12/2026` (`18,762` rows).
- Wait: **not every crop/mandi has continuous daily history** — mandis report only on active trading days and only for commodities traded there.

---

## 10. API Limitations & Recommended Next Steps

### Observed API Limitations
1. **Compound Multi-Filter Timeouts:** Combining 3+ filters (`State` + `District` + `Arrival_Date`) on the 83.6M-row historical index (and filtered `9ef84268-...` queries during peak windows) exceeded a `20–30s` socket `ReadTimeout`. Queries should keep filters minimal (`Arrival_Date` alone, or `State` + `Arrival_Date`) and enforce `timeout >= 25s` with bounded retry limits.
2. **No Server-Side Date Range Operators:** `filters[Arrival_Date]` supports exact-date equality only, not `[gte]/[lte]`, requiring exact-date queues for daily intervals or `sort[Arrival_Date]=desc` with client-side cutoff.
3. **Unordered Shard Pagination Without Tie-Breaker:** When taking partial slices (`limit < total`) for high-volume days without `sort[Market]`, page-1 shard results can vary across retries.
4. **Elasticsearch Deep-Offset Cutoff:** Offsets beyond `~10,000` within large unfiltered result sets fail silently (`count=0`), so historical backfill must partition by `Arrival_Date` or `(Commodity, State)` rather than scanning linear offsets.

### Recommended Next Steps (Phase 3C.3 / Phase 3D)
1. **Expand AGMARKNET Aliases & Non-Crop Exclusion:** Map clean food-crop strings surfaced in the pilot (`Tapioca`, `Thondekai -> Ivy Gourd`, `Ridgeguard(Tori)`, `Raddish`, `Chikoos(Sapota)`, `Green Peas`, `Lak(Teora) -> Lathyrus`, `Kodo Millet(Varagu)`, `Isabgul(Psyllium)`, `Methi Seeds`) and explicitly flag livestock/forestry entries (`Cow`, `Ox`, `She Buffalo`, `Goat`, `Firewood`) plus `"Chattisgarh"` -> `"Chhattisgarh"` normalization.
2. **Deduplicate `quarantined_records` Across Repeats & Add Default `sort[Market]=asc` Tie-Breaker:** Prevent duplicate `quarantined_records` rows on re-runs and stabilize partial per-day slices.
3. **Multi-Year Targeted Commodity Backfill & `TimeSeriesSplit` ML Retraining (Future Phase):** Run bounded multi-year collection (`2021–2026`) stratified on top target food crops (`Wheat`, `Rice/Paddy`, `Maize`, `Soybean`, `Chickpea`, `Mustard`, `Onion`, `Tomato`, `Potato`), align historical Open-Meteo weather features, and train candidate time-series forecasting models cleanly outside synthetic baselines.

---

## 11. Verification Summary & Integrity Checks

- **Backend Unit Tests:** `.\venv\Scripts\python.exe -m unittest discover -s tests -v` -> **`Ran 32 tests — OK`** (`exit code 0`, mocked HTTP transports).
- **`.joblib` Model Artifacts Unchanged:** Verified byte sizes and timestamps intact (`crop_price_v2.joblib`: `13148337` bytes, `metadata_v2.joblib`: `136` bytes, `scaler_v2.joblib`: `967` bytes).
- **Git & Environment Safety:** Zero secrets exposed, `backend/.env` unmodified, zero frontend changes, and no Git commit or push occurred.

