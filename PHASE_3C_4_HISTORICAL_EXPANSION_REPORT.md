# AGROPULSE-AI — PHASE 3C.4: HISTORICAL DATASET EXPANSION & LIVE API VALIDATION REPORT

**Date:** 2026-12-12 IST (`07:27–07:53` UTC)  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Empirically validate live `api.data.gov.in` historical AGMARKNET (`35985678-0d79-46b4-9ed6-6f13308a1d24`) filter, sorting, pagination, latency, and repeatability behavior; implement persistent partition tracking (`collection_partitions`), resume safety, and crop-category/date-state coverage extensions; execute a bounded expansion pilot (`<= 500` new records) across `>= 30` historical dates, multiple states, pulses/dals, and crop categories without retraining ML models or altering `.joblib` / `.env`.

---

## 1. Initial Database Baseline (Measured Before Phase 3C.4)

Verified directly against `backend/data/agropulse_market.db`:
- **Daily resource (`9ef84268-d588-465a-a308-a864a43d0070`):** **`50`** rows (`2026-12-11`)
- **Historical resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`):** **`495`** rows (`2026-12-06` to `2026-12-11`)
- **Combined Baseline Total:** **`545`** observations
- **Audit Tables Baseline:** `quarantined_records = 2`, `rejected_records = 0`, `unmapped_markets = 350`, `ingestion_runs = 5`.

---

## 2. Live API Verification Results (`35985678-0d79-46b4-9ed6-6f13308a1d24`)

Executed live read-only probes using `DATA_GOV_API_KEY` from `backend/.env` (length `56`; zero credentials printed or exposed):

| Probe | Query Filters / Sort / Limit | HTTP | Latency | Reported `total` | Returned `recs` | Date Sample Observed |
|---|---|---:|---:|---:|---:|---|
| Basic index check | `limit=5` | `200` | `2.21s` | `83,667,873` | `5` | `21/03/2006..25/04/2006` (`updated: 2026-12-11T23:31:55Z`) |
| Exact date | `Arrival_Date=10/12/2026`, `limit=5` | `200` | `0.24s` | `22,347` | `5` | `10/12/2026` |
| State filter | `State=Punjab`, `limit=5` | `200` | `0.41s` | `6,412,741` | `5` | `03/04/2010..06/05/2010` |
| Commodity filter (Tur) | `Commodity=Arhar (Tur/Red Gram)(Whole)`, `limit=5` | `200` | `0.18s` | `987,907` | `5` | `22/03/2010..28/04/2010` |
| Commodity filter (Chana) | `Commodity=Bengal Gram(Gram)(Whole)`, `limit=5` | `200` | `0.23s` | `1,568,709` | `5` | `21/03/2009..29/12/2009` |
| Date + State + Commodity | `10/12/2026` + `Maharashtra` + `Wheat`, `limit=50` | `200` | `0.16s` | `91` | `50` | `10/12/2026` |
| State + Commodity + Date DESC | `Punjab` + `Wheat`, `sort[Arrival_Date]=desc`, `sort[Market]=asc`, `limit=50` | `200` | `0.32s` | `60,803` | `50` | `01/10/2026..03/12/2026` |
| Unfiltered Date DESC | `sort[Arrival_Date]=desc`, `sort[Market]=asc`, `limit=10` | `200` | `1.00s` | `83,667,873` | `10` | `11/12/2026..12/12/2026` |
| Sorted Date Page (`100`) | `05/12/2026`, `sort[Market]=asc`, `limit=100` | `200` | `0.22s` | `19,934` | `100` | `05/12/2026` |
| Burst / Heavy Sort / `limit=500` | Unthrottled multi-page `Maharashtra / 05/12` + `limit=500` + `offset=100000` | `ReadTimeout` | `21–48s` | — | — | Upstream rate tarpit cooldown (`~12–15 min`) before recovering to `HTTP 200` |

---

## 3. Repeatability Test Results (Complete Source-Field Signatures)

1. **Complete Single-Page Partition (`10/12/2026 + Maharashtra + Wheat`, `total=91 <= limit=100` with `sort[Market]=asc&sort[Commodity]=asc`):**
   - Run 1 vs. Run 2: `len1=91`, `len2=91`, `unique=91`, **`ORDER_EQ=True`, `SET_EQ=True` (`100%` identical record set and order).**
2. **Complete Multi-Page Partition (`10/12/2026 + Maharashtra + Wheat`, `total=91` fetched across `limit=50` x 2 pages with `sort[Market,Commodity]`):**
   - Run 1 vs. Run 2: `len1=91 (91 unique)`, `len2=91 (91 unique)`, **`ORDER_EQ=False`, `SET_EQ=True`, `MATCHES_1PAGE=True`** — proving complete multi-page exhaustion with `sort[Market,Commodity]` returns `100%` of the partition cleanly, even though tie-broken sequence inside identical `(Market, Commodity)` groups can swap slightly.
3. **Partial Single-Page Sorted Slice (`10/12/2026 + MP + Bengal Gram`, `100` of `122` rows with `sort[Market,Commodity]`):**
   - Run 1 vs. Run 2: `len1=100`, `len2=100`, **`ORDER_EQ=False`, `SET_EQ=True`**.
4. **Partial Multi-Page Unsorted Slice (`05/12/2026 + Maharashtra`, `25` x 3 pages = `75` of `1,261` rows WITHOUT `sort`):**
   - Run 1 vs. Run 2: **`EXACT_SEQ_MATCH=False`, `EXACT_SET_MATCH=False`, `OVERLAP=52/75`** (`23` rows missed/shifted across identical retries).

---

## 4. Supported Filters and Sorting Summary

- **Verified Working Filters:** `filters[Arrival_Date]=DD/MM/YYYY` (exact equality), `filters[State]`, `filters[Commodity]`, and compound `filters[Arrival_Date] + filters[State] + filters[Commodity]` or `filters[State] + filters[Commodity]`.
- **Verified Working Sorting:** `sort[Arrival_Date]=asc|desc`, `sort[Market]=asc`, `sort[Commodity]=asc`.
- **Unsupported / Unreliable Patterns:** Date range operators (`[gte]`/`[lte]`) return empty; `limit=500` + compound shard sorting or tight unspaced bursts (> ~15 calls without pause) can trigger silent multi-minute `ReadTimeout` throttling instead of HTTP `429`.

---

## 5. Root Cause of Remaining Pagination Limitations

1. `(Market, Commodity)` is **not a globally unique row key** (multiple `Variety` and `Grade` combinations exist per market/commodity/day), so multi-page offsets inside partial unsorted/tied slices can reorder rows sharing the same `(Market, Commodity)`.
2. Compound multi-field sorting (`sort[Market] + sort[Commodity]`) over large unsorted/state-wide shards + unspaced request bursts trigger upstream gateway throttling (`ReadTimeout`).

---

## 6. Controlled Partitioning Strategy Implemented

Implemented in [market_repository.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py) (`collection_partitions` table), [market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py), and [main.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/main.py):
- **Partition Identity & Subdivision:** `build_partition_key(...)` uniquely identifies each `(resource_id, date|range, state, commodity, sort)`. When `api_total > 500` (`HARD_MAX_HISTORICAL_RECORDS_PER_RUN`) or `> 10,000`, `subdivision_suggested=True` recommends finer `(Arrival_Date, State, Commodity)` slicing rather than claiming partial completeness.
- **Resume & Skip Safety:** Interrupted `partial`/`failed` runs store `next_offset`, `fetched_count`, and `api_total` in `collection_partitions`. Passing `resume=True` restarts cleanly from `next_offset`; `skip_completed_partitions=True` skips already-`complete` partitions without redundant HTTP traffic.
- **Honest Completeness Separation:** Sub-partitions filtered by `state` or `commodity` can be marked `complete` in `collection_partitions` **only for that sub-partition**, while the full calendar date stays `partial` until an unfiltered full-day partition completes (`_entry_is_subpartition_filtered()`).
- **Rate Pacing:** `inter_request_delay_seconds` (`1.2s` + `1.5s` between live calls) prevented API throttling completely across all 8 pilot expansion partitions (`0` timeouts in `task-1408`).

---

## 7. Dates and States Covered (Final Curated DB)

- **Distinct Dates Observed:** **`68`** *(exceeds the `>= 30` date target)*
- **Date Range:** **`2025-11-03` to `2026-12-11`** (`2025-11: 55`, `2026-06: 4`, `2026-07: 10`, `2026-08: 17`, `2026-09: 13`, `2026-10: 5`, `2026-11: 31`, `2026-12: 880`)
- **States / UTs Covered:** **`21`** (`Madhya Pradesh: 243`, `Maharashtra: 187`, `Tamil Nadu: 150`, `Uttar Pradesh: 116`, `Punjab: 74`, `Gujarat: 58`, `Rajasthan: 52`, `Telangana: 51`, `Keralam: 35`, `Odisha: 12`, `Karnataka: 7`, `West Bengal: 7`, plus 9 additional states/UTs)
- **Districts Covered:** **`258`** | **Distinct Mandis Observed:** **`634`** (`9` matched canonical `worldLocations.json` hubs across `15` matched rows; `624` regional APMCs safely tracked unresolved, `0` invented coordinates).

---

## 8. Commodity and Crop-Category Coverage

- **Total Raw Commodities Observed:** **`57`** (**`47`** canonical crop IDs matched across **`954` (`94.0%`)** observations)
- **Category Breakdown (`9` of `12` Catalogue Categories Covered; `crops.json` Preserved at `193` Entries):**
  - `vegetables`: **`235`** obs (`15` crops)
  - `cereals_and_millets`: **`231`** obs (`6` crops — including `Wheat: 180`, `Paddy(Common): 24`, `Maize: 22`)
  - `pulses_and_dals`: **`216`** obs (`7` crops — `Bengal Gram: 79`, `Arhar/Tur: 55` + `11` variants, `Green Gram/Moong: 54`, `Black Gram: 8`, `Kabuli Chana: 4`, `Lentil: 3`, `Lak(Teora): 2`)
  - `oilseeds`: **`103`** obs (`5` crops — `Groundnut: 67`, `Soyabean: 25`, `Mustard: 5`, `Linseed: 4`, `Sesamum: 2`)
  - `regional_and_less_common_crops`: **`65`** obs (`2` crops — `Tapioca -> cassava: 64`, `Elephant Yam: 1`)
  - `spices_and_condiments`: **`53`** obs (`5` crops — `Turmeric: 45`, `Corriander seed: 4`, `Chili Red: 1`, `Ginger(Dry): 1`, `Methi Seeds: 1`)
  - `fruits`: **`49`** obs (`5` crops)
  - `medicinal_and_aromatic_crops`: **`1`** (`Isabgul(Psyllium)`)
  - `plantation_and_beverage_crops`: **`1`** (`Copra`)
- **Explicit Non-Crop & Unresolved Separation:** `6` classified `non_crop` commodities (`59` rows: `Firewood: 53`, livestock: `5`, `Fish: 1`), `8` `needs_review` strings (`Corriander seed`, `Bajra`, `Sesamum`, `Ginger(Dry)`, `buttery`, `Chili Red`, `basil`, `Green Chilli`), and **`0` remaining unmapped crop strings**.

---

## 9. Controlled Expansion Pilot Ingestion Statistics (`470` Newly Inserted <= `500`)

Executed strictly under the `<= 500` new-insert ceiling (`+91` initial + `+379` multi-date/state expansion = **`+470` newly inserted**, baseline `545` -> **`1,015`**):

| Partition / Execution (`35985678-...`) | Fetched | Accepted | Inserted | Duplicates | Status & Completeness | Date Span Retrieved |
|---|---:|---:|---:|---:|---|---|
| `date=2026-12-10\|state=Maharashtra\|commodity=Wheat` *(Run #6)* | `91` | `91` | **`91`** | `0` | **`complete`** (`91 / 91`) | `2026-12-10` |
| `repeat_skip_check` *(same partition, `skip_completed=True`, Run #7)* | `0` | `0` | **`0`** | `0` | **`complete` (skipped cleanly)** | — |
| `state=Punjab\|commodity=Wheat` (`desc`, Run #8) | `60` | `60` | **`60`** | `0` | `partial` (`60 / 60,803`) | `2026-06-24..2026-12-10` |
| `state=Madhya Pradesh\|commodity=Bengal Gram(Gram)(Whole)` (Run #9) | `60` | `60` | **`59`** | `1` | `partial` (`60 / 295,365`) | `2026-12-11` |
| `state=Maharashtra\|commodity=Arhar (Tur/Red Gram)(Whole)` (Run #10) | `55` | `55` | **`55`** | `0` | `partial` (`55 / 301,365`) | `2025-11-03..2025-11-04` |
| `state=Rajasthan\|commodity=Green Gram(Moong)(Whole)` (Run #11) | `50` | `50` | **`50`** | `0` | `partial` (`50 / 8,382`) | `2026-12-10..2026-12-11` |
| `state=Gujarat\|commodity=Groundnut` (Run #12) | `55` | `55` | **`55`** | `0` | `partial` (`55 / 205,809`) | `2026-12-10..2026-12-11` |
| `state=Uttar Pradesh\|commodity=Potato` (Run #13) | `55` | `55` | **`55`** | `0` | `partial` (`55 / 834,165`) | `2026-12-11` |
| `state=Telangana\|commodity=Turmeric` (Run #14) | `45` | `45` | **`45`** | `0` | `partial` (`45 / 24,847`) | `2026-11-18..2026-12-11` |
| **Phase 3C.4 Pilot Total** | **`471`** | **`471`** | **`470`** | **`1`** | **`0` rejected, `0` quarantined** | **`2025-11-03..2026-12-11`** |

---

## 10. Complete, Partial, and Failed Partition / Date Counts

- **Tracked `collection_partitions` (`8` total):** **`1` complete**, **`7` partial** (`subdivision_suggested=1`), **`0` failed**.
- **Calendar Date Completeness (`68` dates with data):** **`0` full-day complete**, **`68` partial** *(because all stored dates come either from sub-day slices or single-state/crop sub-partitions)*, **`0` failed**.

---

## 11. Duplicate and Data-Quality Statistics

- **`1` cross-batch duplicate detected cleanly** (`Madhya Pradesh / Bengal Gram`, keeping existing verified record untouched; `0` overwritten rows).
- **Zero existing observations deleted or altered** (`50` Phase 3B.4 daily records remain untouched; note automatic UTC midnight rollover cleanly transitioned their read classification on `2026-12-12` from `LIVE_MARKET_PRICE` to `HISTORICAL_OBSERVATION`).
- **Cumulative Audit Tables:** `quarantined_records = 2` (Manawar Maize outliers preserved from Phase 3C.2), `rejected_records = 0`.

---

## 12. Final SQLite Database Counts (`agropulse_market.db`)

- **Total Verified Observations:** **`1,015`**
  - Historical resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`): **`965`**
  - Daily resource (`9ef84268-d588-465a-a308-a864a43d0070`): **`50`**
- **Ingestion Runs Logged:** **`14`** (`2` daily + `12` historical)
- **Tracked Partitions:** **`8`** (`1` complete, `7` partial)

---

## 13. Test Results

- **Backend Unit Test Suite:** `cd backend; .\venv\Scripts\python.exe -m unittest discover -s tests -v`
  - **Exit Code:** `0` — **`Ran 35 tests in 63.587s — OK`** *(isolated empty temporary SQLite DB in `test_data_provenance.py`, mocked HTTP transports for pipeline/resume/subdivision/coverage tests; zero failures, zero skipped).*
- **Frontend Files:** **`0` frontend application files modified in Phase 3C.4** *(existing Phase 3C.3 frontend edits remained intact and verified earlier).*
- **Diff Whitespace Check:** `git diff --check` -> **Exit Code: `0`**.

---

## 14. `.joblib` Artifact Integrity Verification

All three model files in `backend/models/` remain untouched on disk:
- `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`)
- `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`)
- `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`)

---

## 15. Files Modified and Created

### Modified in Phase 3C.4
- [backend/services/market_repository.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py) — Added `collection_partitions` table & upsert/resume helpers, crop-category & partition completeness breakdown in `get_coverage_summary()`, and sub-partition vs. full-day honesty guards (`_entry_is_subpartition_filtered()`).
- [backend/services/market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py) — Added `build_partition_key()`, `resume` (`next_offset`), `skip_completed_partitions`, `inter_request_delay_seconds`, `subdivision_recommended`, explicit `failed`/`partial`/`complete` window states, and filter metadata on `date_windows`.
- [backend/main.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/main.py) — Exposed `resume` & `skip_completed_partitions` parameters on `POST /admin/ingest/data-gov/historical`.
- [backend/tests/test_market_pipeline.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/tests/test_market_pipeline.py) — Added `Phase3C4PartitionResumeAndExpansionTests` covering interruption resume, skip-completed zero-HTTP bypass, subdivision detection, failed partitions, and `/market/coverage` counts.
- [backend/tests/test_data_provenance.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/tests/test_data_provenance.py) — Isolated `app_main.market_price_service` onto a temporary empty SQLite DB so unit tests stay independent of local database expansion.

### Preserved Uncommitted Work from Prior Phase 3C.3
- [backend/services/crop_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/crop_registry.py), [backend/services/mandi_registry.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/mandi_registry.py), [frontend/src/pages/Dashboard.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/pages/Dashboard.tsx), [frontend/src/components/MarketCharts.tsx](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/MarketCharts.tsx), [frontend/tests/dataProvenance.test.mjs](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/tests/dataProvenance.test.mjs), [PHASE_3C_3_DATA_RELIABILITY_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3C_3_DATA_RELIABILITY_REPORT.md).

### Created
- [PHASE_3C_4_HISTORICAL_EXPANSION_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3C_4_HISTORICAL_EXPANSION_REPORT.md)

---

## 16. Remaining Limitations

1. **No Full-Day Complete Calendar Dates Yet:** Full days in `35985678-...` contain ~`18,000–22,347` records, exceeding `MAX_API_OFFSET=10,000` without `(State, Commodity)` subdivision (`complete_dates_count = 0`, `partial_dates_count = 68`).
2. **Upstream Rate Tarpit on Burst / `limit=500`:** Tight unspaced queries and `limit=500` compound sorts can trigger `12–15 min` silent `ReadTimeout` throttling on `api.data.gov.in`; spacing requests (`>= 1.2s`) and keeping small `(date, state, commodity)` partitions (`<= 100` rows/page) resolved cleanly.
3. **Sparse Depth on Older Years (`2001–2024`):** Current `1,015`-row curated pilot covers `68` dates across `2025-11`–`2026-12`; building a multi-year time-series training corpus requires running scheduled bounded `(State, Commodity)` backfills over additional `2021–2025` partitions cleanly.

---

## 17. Git Status & No-Commit Confirmation

- `git status --short` contains only intended modified backend/frontend source & test files plus the Phase 3C.3 and Phase 3C.4 reports (`backend/.env` and `*.db` remain ignored and untracked).
- **No Git commit, push, or history rewrite occurred**, no ML models were retrained, and `backend/.env` was not altered.

