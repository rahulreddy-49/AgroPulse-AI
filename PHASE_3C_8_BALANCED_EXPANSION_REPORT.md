# AgroPulse-AI — Phase 3C.8: Balanced Multi-Crop Historical Expansion, Universal Crop Coverage & Global Geo Report

**Generated:** 2026-12-13  
**Database:** `backend/data/agropulse_market.db` (`PRAGMA integrity_check = ok`, Size: `8,892,416` bytes, SHA256: `EF8C1396433BF5551B4354597F79D1E608E771C7AD08349DDB0CE2C6DC0443E9`)  
**Pre-Run Backup:** `backend/data/agropulse_market.db.pre_3c8_backup.db` (`PRAGMA integrity_check = ok`, Size: `5,505,024` bytes, SHA256: `0E29FB4E36E3B30392742F5ED23DB23BE7BAEF1B5EF5B3AF421A669763CD98B7`)

---

## 1. Initial vs. Final Database Statistics

| Metric | Pre-Phase 3C.8 Baseline | Post-Phase 3C.8 Actual | Net Change |
| :--- | :---: | :---: | :---: |
| **Total Curated Observations (`market_observations`)** | 6,036 | **9,642** | **+3,606** |
| Historical Resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`) | 5,986 | **9,592** | **+3,606** |
| Daily Resource (`9ef84268-d588-465a-a308-a864a43d0070`) | 50 | **50** | 0 (preserved intact) |
| **Quarantined Records (`quarantined_records`)** | 8 | **109** | +101 |
| **Rejected Records (`rejected_records`)** | 1 | **88** | +87 |
| **Distinct Arrival Dates** | 86 | **90** | +4 dates |
| **Temporal Span** | `2025-04-04` .. `2026-12-11` | **`2024-06-06` .. `2026-12-11`** | **3 Years (`2024`, `2025`, `2026`), 17 Months** |
| **Distinct States / UTs Observed** | 20 | **20** | Maintained |
| **Distinct Districts Observed** | 311 | **378** | +67 districts |
| **Distinct Source Mandi Names (`market`)** | 1,587 | **2,210** | +623 market names |
| **Distinct Market Tuples (`state\|district\|market`)** | 1,647 | **2,276** | +629 unique mandis |
| **Observations with Canonical Market ID** | 140 (23 distinct IDs) | **201 (28 distinct IDs)** | +61 matched rows (+5 yards) |
| **Unmapped Markets Table (`unmapped_markets`)** | 1,619 | **2,277** | +658 |
| **Tracked Collection Partitions (`collection_partitions`)** | 68 (37 complete, 31 partial) | **255 (217 complete, 38 partial, 0 failed)** | +187 partitions |
| **Distinct Canonical Crops Observed in DB** | 47 | **61** | **+14 crops with real data** |

---

## 2. Insertion-Boundary Quota & Concurrency Enforcement Design

Quota guarantees are enforced at **two independent layers**:

1. **Planner Coordinator Layer ([BudgetCoordinator](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/market_expansion_planner.py#L97-L202))**:
   - Uses an `asyncio.Lock` to serialize budget checks/reserves across concurrent or overlapping executions.
   - Enforces `global_max_inserts <= 5000`, `global_max_partitions <= 200`, `default_crop_cap <= 400`, and `wheat_cap <= 300`.
2. **Database Insertion-Boundary Layer ([MarketRepository.upsert_observations_bounded](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/market_repository.py#L368-L485) + [MarketIngestService.execute_partition_checkpointed](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py#L914-L1350))**:
   - Wrapped with `threading.Lock` inside a single SQLite transaction per page.
   - Evaluates each validated page event in exact response order:
     - Checks `existing is None` BEFORE executing `INSERT INTO market_observations`.
     - **Duplicates, updates, quarantined records, and rejected records do NOT consume new-insert budget.**
     - Halts mid-page immediately before inserting any new observation once `inserted >= max_new_inserts` or `crop_caps[crop_id] <= 0`.
     - Advances `next_offset` and `fetched_count` **strictly by `processed_raw_count`** (never `len(page_records)` when stopped mid-page) and leaves the partition checkpointed as `status = 'partial'` so zero unprocessed records are lost on resume.

---

## 3. Initial Targets, Actual Inserts & Budget Redistribution

- **Global Safety Limits Configured:** `max_new_inserts = 5,000`, `max_partitions = 200`, `max_per_crop = 400`, `max_wheat_inserts = 300`.
- **Actual Execution Totals ([PHASE_3C_8_COLLECTION_MANIFEST.json](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_8_COLLECTION_MANIFEST.json)):**
  - `stopped_reason`: `plan_exhausted` (after 193 executed partitions; 7 queued partitions cleanly skipped when `chickpea_chana` and `potato` reached their exact `400`-row cap!)
  - `partitions_attempted`: **193** (`<= 200`)
  - `fetched`: **3,857** | `inserted`: **3,606** (`<= 5,000`) | `duplicates`: **63** | `quarantined`: **101** | `rejected`: **87** | `warnings`: **76**
  - `wheat` net new inserts: **224** (`<= 300` — strictly enforced!)
  - **60** explicit crop exhaustion / unused-budget return entries recorded in `budget_summary.redistribution_log` when crops completed their allocated partitions below their target cap.

---

## 4. Constraint Compliance Verification Checklist

| Constraint | Required Limit | Verified Phase 3C.8 Actual | Status |
| :--- | :---: | :---: | :--- |
| Global new inserts across run | `<= 5,000` | **3,606** | PASS |
| Attempted collection partitions | `<= 200` | **193** | PASS |
| Max new inserts per non-Wheat crop | `<= 400` | **400** (`chickpea_chana`, `potato`) | PASS |
| Max new inserts for Wheat (`Priority C`) | `<= 300` | **224** | PASS |
| Mid-page overshoot prevention & safe checkpointing | Unit-tested + boundary verified | Tested on 6-row mixed dup/quar/rej page (`next_offset=5`) | PASS |
| Duplicates / quarantined / rejected non-counting | Must not consume budget | Verified (`63` dups + `101` quar + `87` rej outside `3,606` inserts) | PASS |

---

## 5. Before vs. After Crop-Wise Observations & ML Readiness

| Crop (`crop_id`) | Tier | Pre-3C.8 Obs | New Inserts | Post-3C.8 Obs | Distinct Dates | Months / Years | States | Mandis | Pairs `>=5d` | Readiness |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `wheat` | C | 4,279 | +224 | **4,503** | 74 | 17 / 3 | 4 | 1,164 | 189 | **TRAINING_READY** |
| `cassava` | A | 796 | +167 | **963** | 11 | 5 / 1 | 2 | 253 | 85 | `EXPLORATORY` |
| `chickpea_chana` | A | 274 | +400 | **674** | 8 | 3 / 3 | 3 | 424 | 0 | `EXPLORATORY` |
| `potato` | A | 56 | +400 | **456** | 4 | 2 / 2 | 5 | 326 | 0 | `EXPLORATORY` |
| `soybean` | A | 25 | +283 | **308** | 6 | 2 / 2 | 4 | 223 | 0 | `EXPLORATORY` |
| `rice` | A | 24 | +271 | **295** | 6 | 2 / 2 | 6 | 186 | 0 | `EXPLORATORY` |
| `groundnut` | A | 67 | +186 | **253** | 8 | 2 / 2 | 5 | 134 | 0 | `EXPLORATORY` |
| `maize` | A | 22 | +205 | **227** | 7 | 2 / 2 | 3 | 141 | 0 | `EXPLORATORY` |
| `pigeonpea_tur` | A | 66 | +129 | **195** | 8 | 3 / 3 | 6 | 147 | 0 | `EXPLORATORY` |
| `eggplant` | B | 0 | +133 | **133** | 1 | 1 / 1 | 2 | 133 | 0 | `NOT_READY` |
| `okra` | B | 0 | +131 | **131** | 1 | 1 / 1 | 2 | 131 | 0 | `NOT_READY` |
| `bottle_gourd` | B | 0 | +121 | **121** | 1 | 1 / 1 | 2 | 121 | 0 | `NOT_READY` |
| `green_gram_moong` | A | 54 | +64 | **118** | 5 | 2 / 2 | 4 | 97 | 0 | `EXPLORATORY` |
| `pumpkin` | B | 11 | +100 | **111** | 2 | 2 / 2 | 8 | 111 | 0 | `NOT_READY` |
| `mustard` | B | 5 | +90 | **95** | 4 | 2 / 2 | 2 | 94 | 0 | `EXPLORATORY` |
| `radish` | A | 29 | +54 | **83** | 5 | 2 / 2 | 10 | 61 | 0 | `EXPLORATORY` |
| `turmeric` | A | 45 | +34 | **79** | 22 | 3 / 2 | 3 | 23 | 2 | `EXPLORATORY` |
| `cauliflower` | B | 0 | +78 | **78** | 1 | 1 / 1 | 2 | 78 | 0 | `NOT_READY` |
| `ridge_gourd` | B | 52 | +17 | **69** | 5 | 2 / 2 | 8 | 60 | 0 | `EXPLORATORY` |
| `onion` | B | 5 | +55 | **60** | 4 | 2 / 2 | 2 | 59 | 0 | `EXPLORATORY` |
| `ivy_gourd_tindora` | B | 59 | 0 | **59** | 4 | 1 / 1 | 2 | 51 | 0 | `EXPLORATORY` |
| `tomato` | B | 0 | +56 | **56** | 1 | 1 / 1 | 2 | 55 | 0 | `NOT_READY` |
| `sorghum` | B | 1 | +53 | **54** | 2 | 2 / 2 | 1 | 52 | 0 | `NOT_READY` |
| `cotton` | B | 0 | +49 | **49** | 1 | 1 / 1 | 2 | 49 | 0 | `NOT_READY` |
| `cumin` | B | 0 | +48 | **48** | 1 | 1 / 1 | 2 | 48 | 0 | `NOT_READY` |

Additional newly populated / expanded Priority B crops: `cabbage` (34), `pearl_millet` (32), `cucumber` (30), `garlic` (27), `bitter_gourd` (25), `guar_seed` (25), `lemon` (16), `coriander_leaves` (15), `drumstick_moringa` (13), `spinach` (12), `sesame_til` (9), `beetroot` (6), `coriander` (5), `snake_gourd` (3), `fenugreek` (2), `peas` (2), `carrot` (1), `mango` (1).

---

## 6. Temporal, State & Mandi Coverage Improvements

Yearly distribution in `market_observations`:
- **2024:** **3,314** observations across **4** arrival dates (`2024-06-06`..), covering **41** canonical crops (newly opened 2024 baseline!).
- **2025:** **1,947** observations across **7** dates covering **3** crops.
- **2026:** **4,381** observations across **79** dates covering **47** crops.
- **Mandi Panel Depth:** `wheat` reached **189** mandis with `>= 5` distinct dates (meeting `TRAINING_READY` criteria alongside 17 months and 3 years); `cassava` has **85** multi-date mandis (`>= 5` dates); `turmeric` reached **22** distinct dates with **2** mandis at `>= 5` dates. Exploratory crops (`chickpea_chana`, `potato`, `soybean`, `rice`, `groundnut`, `maize`, `pigeonpea_tur`, `mustard`, `onion`, `radish`) achieved high cross-sectional mandi breadth across 2–3 years; their Priority Next step is collecting repeating dates within those same mandis to build panel length (`>= 15` distinct dates per crop).

---

## 7. Crop Registry, Universal Coverage Matrix & Source Discovery

- Replaced static 17-crop planner list with **Universal Registry-Driven Planning** in [market_expansion_planner.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/market_expansion_planner.py) and [universal_crop_coverage.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/universal_crop_coverage.py).
- Preserved all **193** existing crops in [frontend/src/data/crops.json](file:///C:/AgroPulseAI/AgroPulse-AI/frontend/src/data/crops.json) and added **2** newly discovered genuine citrus crops (`Lemon`, `Lime`) from live historical AGMARKNET (`2024-06-15`) -> **195** total canonical crops across 12 categories (`0` duplicates).
- Added confirmed AGMARKNET aliases for `ashwagandha`, `beetroot`, `spinach`, `drumstick_moringa` (`Drumstick`), `snake_gourd` (`Snakeguard`), `guar_seed` (`Guar Seed(Cluster Beans Seed)`), `bell_pepper` (`Capsicum`), `rice` (`Paddy(Basmati)`), `lentil_masoor` (`Lentil(Masur)(Whole)` prioritized for exact query match), and promoted unambiguous `okra`, `eggplant`, `bottle_gourd`, `cauliflower`, `cumin` to `verified`. Added `"Wood"` to `NON_CROP_AGMARKNET_COMMODITIES` and `"Banana - Green"`, `"Mango(Raw-Ripe)"`, `"Sweet Pumpkin"` to ambiguous review queue.
- **Universal Matrix Totals ([PHASE_3C_8_UNIVERSAL_CROP_MATRIX.json](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_8_UNIVERSAL_CROP_MATRIX.json)):**
  - Total Canonical Crops Tracked: **195** (`61` with observations, `134` with zero observations)
  - Status Counts: `PARTIALLY_COLLECTED = 59`, `NO_SOURCE_DATA_FOUND = 3`, `NEEDS_MAPPING_REVIEW = 133`, `SOURCE_QUERY_FAILED = 0`
  - Readiness Counts: `TRAINING_READY = 1`, `PILOT_READY = 0`, `EXPLORATORY = 17`, `NOT_READY = 177`

---

## 8. Quarantine & Rejection Audit Summary

- **Quarantined (`+101`, total `109`):** Dominated by non-quintal unit reports caught safely by the commodity-median guard (`LOW_MODAL_REFERENCE_RATIO = 0.125x`), e.g. Tamil Nadu `Tapioca` quoted around ₹25–50/kg vs ₹3,250/qtl median (`n=963`), and `Coriander(Leaves)` quoted around ₹17–25/bundle vs ₹1,500/qtl median (`n=28`).
- **Rejected (`+87`, total `88`):** Strictly rejected AGMARKNET source rows with invalid price ordering (`0 < min <= modal <= max`), such as `Bengal Gram(Gram)(Whole)` with `min=6000, modal=10255, max=6510` and `Arhar` with `min=3000, modal=12250, max=3000`. All source payloads are preserved in `rejected_records` and `quarantined_records`.

---

## 9. Partition Execution & API Reliability

- **Attempted Partitions:** **193** (`102` completed non-empty, `78` completed empty-source, `13` partial, `0` failed, `7` budget-skipped).
- **HTTP Fetch Statuses:** `193/193` `ok` (`0` auth errors, `0` 429 rate-limits, `0` failed timeouts during live run using `AgroPulseAI-ExpansionEngine/1.0` + `1.25s` inter-request pacing).

---

## 10. Global Geography Architecture Integration Summary

Delivered full Global Geography Layer modules and artifacts (see [GLOBAL_GEOGRAPHY_ARCHITECTURE_REPORT.md](file:///C:/AgroPulseAI/AgroPulse-AI/GLOBAL_GEOGRAPHY_ARCHITECTURE_REPORT.md) and `backend/data/geo/`):
- **249** ISO 3166-1 alpha-2 countries/territories (`IANA tzdata iso3166.tab`)
- Variable-depth **country-specific administrative schemas** (`IN`, `US`, `BR`, `FR`, `AU`, `KE`, plus global fallback)
- Strictly separated **electoral geography layer** (`SOURCE_UNAVAILABLE` — zero fabricated constituencies)
- **90** seeded canonical markets + **15** ICAR Agro-Climatic Zones + verified source/licensing register (`GODL-India`, `CC BY 4.0`, `IANA Public Domain`, `GADM` excluded for commercial restriction).
- Integrated read-only endpoints `/market/universal-coverage` and `/geo/hierarchy` added to [backend/main.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/main.py).

---

## 11. Verification, Model Artifacts & Git Integrity

- **Backend Unit Tests:** `python -m unittest discover -s tests -p "test_*.py" -v` -> **Ran 45 tests in 57.911s — OK** (`0` failures, `0` errors).
- **Frontend Unit Tests:** `node --test tests/*.test.mjs` -> **5 tests — 5 passed, 0 failed**.
- **TypeScript Check:** `npx tsc -b --pretty false` -> **Exit 0** (compiler temp files removed cleanly).
- **Frontend Production Build:** `npm run build` -> **Exit 0** (built cleanly in `33.79s`).
- **Model `.joblib` SHA256 Verification (Byte-for-Byte Unchanged, No ML Retraining Performed):**
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
- **Git Patch Hygiene:** `git diff --check` -> **Exit 0**; no commits, pushes, or Git history rewrites performed.

### Changed & Created Project Files
- Modified: `backend/services/market_validator.py`, `backend/services/market_repository.py`, `backend/services/market_ingest_service.py`, `backend/services/crop_registry.py`, `backend/services/market_expansion_planner.py`, `backend/main.py`, `backend/tests/test_market_pipeline.py`, `frontend/src/data/crops.json`.
- Created: `backend/services/universal_crop_coverage.py`, `backend/services/global_geo_registry.py`, `PHASE_3C_8_COLLECTION_MANIFEST.json`, `PHASE_3C_8_UNIVERSAL_CROP_MATRIX.json`, `PHASE_3C_8_BALANCED_EXPANSION_REPORT.md`, `GLOBAL_GEOGRAPHY_ARCHITECTURE_REPORT.md`, `backend/data/geo/*.json`, and DB backup `backend/data/agropulse_market.db.pre_3c8_backup.db`.

---

## 12. Recommended Next Phase

1. **Longitudinal Mandi-Panel Deepening:** Target consecutive historical dates (`2024`–`2026`) within already-covered mandis for Priority A & exploratory crops (`chickpea_chana`, `potato`, `soybean`, `rice`, `groundnut`, `maize`, `pigeonpea_tur`, `mustard`, `onion`) to move them from `EXPLORATORY` to `PILOT_READY` (`>= 15` distinct dates & `>= 5` multi-date mandis).
2. **Real-Data Wheat Pilot Modeling:** Begin isolated temporal validation experiments (`wheat` now qualifies as `TRAINING_READY` with `4,503` observations across `74` dates / `17` months / `189` multi-date mandis) without replacing the baseline synthetic UI model until validated.
3. **LGD India & GeoBoundaries Ingestion:** Ingest official LGD subdistrict/tehsil/taluk/block/village codes (`GODL-India`) to move India's district/subdistrict hierarchy from `PARTIALLY_VERIFIED` / `SOURCE_UNAVAILABLE` to `VERIFIED`.

