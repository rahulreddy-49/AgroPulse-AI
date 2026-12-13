# AGROPULSE-AI — PHASE 3C.6: DATA QUALITY REMEDIATION & MANDI MAPPING REPORT

**Date:** 2026-12-13
**Scope:** Controlled data-quality remediation of `backend/data/agropulse_market.db`, commodity-specific outlier validation, crop & mandi canonical registry upgrades, variety/grade preservation, and regression testing.
**Strict Constraints Confirmed:** No ML models trained or modified, no `.joblib` artifacts altered, no fabricated market records or coordinates, no `.env` changes, no Git commit/push performed.

---

## 1. Initial vs. Final Database Counts (Baseline Discrepancy Documented)

Baseline inspection ran directly against `backend/data/agropulse_market.db` in read-only mode prior to mutation:

| Metric | Phase 3C.5 Audit Note | Measured Pre-3C.6 DB Baseline | Post-3C.6 Final DB Count | Change / Explanation |
| :--- | :---: | :---: | :---: | :--- |
| Active `market_observations` | 1,015 | **1,015** | **1,010** | `-5` unit-mismatch rows moved to `quarantined_records` |
| Historical resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`) | 965 | **965** | **960** | `-5` reclassified rows |
| Daily resource (`9ef84268-d588-465a-a308-a864a43d0070`) | 50 | **50** | **50** | Unchanged |
| `quarantined_records` | 2 | **2** | **7** | `+5` reclassified (`2` Maize + `3` Raddish + `2` Papaya) |
| `rejected_records` | 0 | **0** | **0** | Unchanged |
| `canonical_market_id IS NOT NULL` | 15 *(dynamic)* | **14** *(stored)* | **67** | **Discrepancy resolved:** `id=185` (`RYTHU BAZAR MEHDIPATNAM`) matched dynamically in registry (15) before backfill while stored column was `NULL` (14); remediation + new aliases raised stored count to **67** |
| Distinct matched canonical market IDs / raw entries | — | 8 / 9 | **15** / **23** | Strictly 1:1 verified APMCs only |
| `canonical_crop_id IS NULL` | — | **307** | **61** | Backfilled **243** genuine crop rows (excluding 3 newly quarantined NULL `Raddish` rows + keeping `59` non-crop + `2` ambiguous `NULL`) |
| `unmapped_crop_commodities` (active DB) | — | `Papaya`, `Pumpkin` (41) | **0** | `Papaya` and `Pumpkin` added & verified |
| `unmapped_markets` table entries | 626 | **626** | **610** | `-16` newly resolved entries removed cleanly inside transaction |
| `PRAGMA integrity_check` | — | `ok` | **`ok`** | Verified healthy |

---

## 2. Five Suspicious Price Records & Final Disposition

All five unit-mismatch anomalies identified in Phase 3C.5 bypassed earlier ingestion because `validate_batch()` never populated `commodity_median_ref` in `backend/services/market_validator.py`. Each record was reclassified into `quarantined_records` inside an atomic SQLite transaction with original `raw_payload_json` preserved intact:

| Original `id` | Arrival Date | State / District / Market | Commodity | Raw Prices (`Min` / `Modal` / `Max`) | Ref Median (`N`) | Ratio | Final Disposition |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| `97` | `2026-12-10` | Maharashtra / Pune / APMC Pune | `Raddish` | `6.0 / 13.0 / 20.0` | `₹1,125.00` (32) | `0.012x` | **Quarantined (`id=3`)** — Raw JSON preserved (`< 0.125x`) |
| `211` | `2026-12-09` | Maharashtra / Pune / APMC Pune | `Raddish` | `6.0 / 13.0 / 20.0` | `₹1,125.00` (32) | `0.012x` | **Quarantined (`id=4`)** — Raw JSON preserved (`< 0.125x`) |
| `254` | `2026-12-08` | Goa / North Goa / Mapusa APMC | `Papaya` | `10.0 / 15.0 / 25.0` | `₹3,250.00` (30) | `0.005x` | **Quarantined (`id=5`)** — Raw JSON preserved (`< 0.125x`) |
| `431` | `2026-12-06` | Goa / North Goa / Mapusa APMC | `Papaya` | `10.0 / 15.0 / 25.0` | `₹3,250.00` (30) | `0.005x` | **Quarantined (`id=6`)** — Raw JSON preserved (`< 0.125x`) |
| `530` | `2026-12-08` | Andaman & Nicobar / N&M Andaman / Diglipur | `Raddish` | `20.0 / 30.0 / 50.0` | `₹1,125.00` (32) | `0.027x` | **Quarantined (`id=7`)** — Raw JSON preserved (`< 0.125x`) |

---

## 3. Price Validation & Ingestion Safeguard Changes

1. **Trusted Commodity-Specific Reference Validation (`backend/services/market_validator.py`):**
   - Added `MIN_REFERENCE_SAMPLES = 5`, `LOW_MODAL_REFERENCE_RATIO = 0.125`, `HIGH_MODAL_REFERENCE_RATIO = 8.0`, and `MAX_WARNING_SPREAD_RATIO = 4.0`.
   - Updated `validate_record()` with `ref_sample_count` and `min_reference_samples`: commodity-median outlier quarantining runs **only for crop commodities** (`crop_status != "non_crop"`) **and only when `ref_sample_count >= 5`** (preventing false-positive quarantines on rare spices or thin cohorts).
   - Updated `validate_batch()` to accept external `commodity_medians` **and** compute a robust fallback batch-internal median when a cold-start batch contains `>= 5` structurally valid rows for a crop without DB history.
   - Separated **Rejection** (missing fields, bad/future date, non-finite/`<=0` prices, `min > modal` or `modal > max`), **Quarantine** (`> 20x` spread, `> 250,000 INR/qtl` crop ceiling, or `< 0.125x` / `> 8.0x` trusted commodity median), and non-blocking **Warnings** (`wide_intraday_spread >= 4x`, `unusual_price_vs_median`, `missing_commodity_reference`) stored on `ValidatedMarketRecord.warnings` & `BatchValidationResult.warnings`.
2. **Ingest & Repository Plumbing (`backend/services/market_repository.py`, `backend/services/market_ingest_service.py`):**
   - Added `MarketRepository.get_commodity_price_baselines(min_samples=5)` to compute median modal prices from verified SQLite observations (excluding `non_crop`).
   - Updated both `sync_data_gov_resource()` and `sync_historical_resource()` to supply `commodity_medians` into `validate_batch()` and return `warnings_count` / `warnings_sample`.
   - Added idempotent transactional `MarketRepository.remediate_observations_and_mappings()`.

---

## 4. Crop Mapping Improvements (`backend/services/crop_registry.py`)

- **Added Missing Specs:** Added `"papaya"` (Fruits: `Papaya`, `Papeeta`, `Papita`; official `("Papaya",)`, `verified`, `INR/quintal`) and `"pumpkin"` (Vegetables: `Pumpkin`, `Kaddu`, `Kashiphal`, `Sitaphal`; official `("Pumpkin",)`, `verified`, `INR/quintal`).
- **Promoted Unambiguous Curated Specs:** Promoted `"coriander"` (`Corriander seed` -> `verified`, strictly distinct from `coriander_leaves`), `"pearl millet"` (`Bajra(Pearl Millet/Cumbu)` -> `verified`), and `"sesame (til)"` (`Sesamum(Sesame,Gingelly,Til)` -> `verified`).
- **Backfilled & Protected Ambiguous/Non-Crop Separation:**
  - Updated **243** previously `NULL` crop rows (`Tapioca`->`cassava`, `Thondekai`->`ivy_gourd_tindora`, `Ridgeguard(Tori)`->`ridge_gourd`, `Raddish`->`radish`, `Chikoos(Sapota)`->`sapota_chikoo`, `Papaya`->`papaya`, `Pumpkin`->`pumpkin`, `Lak(Teora)`->`lathyrus_khesari`, `Green Peas`->`peas`, etc.).
  - Active `market_observations` now resolve **47 canonical crop IDs** across **949 rows** (`946` `verified` + `3` `needs_review` with suggested ID: `Ginger(Dry)`, `Green Chilli`, `Chili Red`), while `59` non-crop rows (`Firewood`, `Cow`, `She Buffalo`, `Ox`, `Goat`, `Fish`) and `2` ambiguous rows (`basil`, `buttery`) intentionally retain `canonical_crop_id = NULL` (`0` unmapped agricultural crops).

---

## 5. Mandi Mapping Improvements (`backend/services/mandi_registry.py`)

Applied state-and-district-scoped matching **strictly to canonical markets already seeded in `frontend/src/data/worldLocations.json`** (zero fabricated market IDs, zero invented lat/lng coordinates, zero district-wide merges):

- **District Spelling Normalization (`DISTRICT_OFFICIAL_ALIASES`):** Added official state-scoped district aliases `("haryana", "hissar") -> "hisar"`, `("maharashtra", "sholapur") -> "solapur"`, `("maharashtra", "ahmednagar") -> "ahilyanagar"`, `("west bengal", "burdwan") -> "bardhaman"`, `("uttar pradesh", "allahabad") -> "prayagraj"`.
- **Verified 1:1 Institutional Aliases (`VERIFIED_MARKET_ALIASES`):**
  - **Telangana (Priority):** `("telangana", "nizamabad", "nizamabad apmc") -> india_telangana_nizamabad_nizamabad-turmeric-yard` (**29 Turmeric observations**), plus backfilled `("telangana", "hyderabad", "rythu bazar mehdipatnam") -> india_telangana_hyderabad_mehdipatnam-rythu-bazar` (**1 observation**), bringing Telangana matched observations from **3** to **33**.
  - **Other Verified District-HQ APMCs:** `APMC Pune` (`Gultekdi Market Yard`), `APMC Manchar` (`Manchar Potato Market`), `APMC Mumbai` (`Vashi APMC`), `APMC Nagpur` & `Nagpur` (`Kalamna Market Yard`), `APMC Lasalgaon` (`Lasalgaon Onion Market`), `Indore APMC` (`Indore Devi Ahilyabai Mandi`), `Bhopal APMC` (`Karond Krishi Upaj Mandi`), `Ujjain APMC` (`Ujjain Soybean Mandi`), `Mysuru APMC` (`Bandipalya APMC`), `Rajkot APMC` (`Rajkot Bedi APMC`), `Gondal APMC` (`Gondal Groundnut Yard`), `Kota APMC` (`Bhamashah Krishi Upaj Mandi`), and `Agra APMC` (`Agra Potato & Grain Yard`).
- **Ambiguous Multi-Yard Safeguards (`AMBIGUOUS_MARKET_ALIASES`):** Explicitly marked `("telangana", "warangal", "warangal apmc")` (between `Enumamula Grain Market` and `Warangal Cotton Market`, 12 rows) and `("uttar pradesh", "lucknow", "lucknow apmc")` (between `Dubagga Mandi` and `Naveen Galla Mandi`, 1 row) as `status="ambiguous"` rather than guessing one yard.
- **Strict Separation Preserved:** Tehsil APMCs (`Katol`, `Kamthi`, `Hingna`, `Barshi`, `Badnagar`, `Sanwer`, `Berasia`, `Nabha`), sub-yards (`Pune(Khadiki)`, `Pune(Moshi)`, `Pune(Pimpri)`, `Indore(F&V)`, `Gondal(Veg.market)`), Tamil Nadu farmers' retail markets (`Uzhavar Sandhai`), and unregistered districts (`Abohar APMC`, `Nawanshahar APMC`, `Kesamudram APMC`) remain cleanly unmapped.

---

## 6. Remaining Unresolved Mappings

Across **633** active mandis in `market_observations`:
- **Matched:** **23** distinct `(state, district, market)` entries mapping to **15** canonical IDs (**67** observation rows).
- **Ambiguous (flagged for disambiguation):** **2** (`Warangal APMC` in Telangana; `Lucknow APMC` in Uttar Pradesh).
- **Unresolved:** **606** active mandis (**610** cumulative entries tracked in `unmapped_markets`, including `ambiguous_multiple_yards: 2`, `district_not_in_registry: 494`, `market_not_in_district_registry: 65`, `state_not_in_registry: 49`).
- **Remaining Unverified Crops:** **5** `needs_review` labels (`basil`, `buttery`, `Ginger(Dry)`, `Green Chilli`, `Chili Red`) totaling **5** rows; **6** `non_crop` categories totaling **59** rows.

---

## 7. Variety and Grade Preservation

- Confirmed SQLite composite unique key remains intact: `UNIQUE(arrival_date, state, district, market, commodity, variety, grade)`.
- Distinct varieties (e.g., `Turmeric` `Bulb` vs `Finger` at `Nizamabad APMC`) and distinct grades (e.g., `Grade Range-2`, `Grade Range-3`, `FAQ` at `Warangal APMC`) remain separate observations rather than collapsing across `(crop, mandi, date)`.
- Re-running `remediate_observations_and_mappings()` verified **0 changes** on repeat execution (`quarantined_reclassified=0`, `crop_ids_updated=0`, `market_ids_updated=0`).

---

## 8. Test Results

Added `Phase3C6DataQualityRemediationTests` in `backend/tests/test_market_pipeline.py` covering all 14 required validation, crop/mandi mapping, variety/grade, deduplication, and quarantine-audit scenarios.

- **Full Backend Test Suite:**
  - Command: `.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v`
  - Result: **`Ran 39 tests in 58.013s — OK`** (0 failures, 0 errors, 0 skipped).
- **Frontend:** No frontend files modified; frontend tests/build not triggered.

---

## 9. Database Backup & Verification Integrity

- **Backup Created Prior to Remediation:** `backend/data/agropulse_market.db.pre_3c6_backup.db` via SQLite online `.backup()` API (**1,015** rows verified prior to transaction).
- **Post-Remediation SQLite Integrity:** `PRAGMA integrity_check` returned **`ok`**.
- **Git Diff Check:** `git diff --check` exited with **`0`**.
- **Model Artifacts Unchanged (`backend/models/*.joblib`):**
  - `crop_price_v2.joblib`: `13,148,337` bytes (SHA256 `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`)
  - `metadata_v2.joblib`: `136` bytes (SHA256 `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`)
  - `scaler_v2.joblib`: `967` bytes (SHA256 `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`)

---

## 10. Remaining Data Quality Limitations & Next Phase Recommendation

1. **Registry Coverage Bottleneck:** `frontend/src/data/worldLocations.json` covers only **12 states / 44 districts / 90 markets**, leaving major AGMARKNET agricultural belts (Punjab's Fazilka/Nawanshahr, MP's Neemuch/Mandsaur/Ratlam/Raisen, Odisha, Kerala, Gujarat's Banaskanth/Amreli) outside the canonical geo registry (**93.4%** of rows remain `canonical_market_id = NULL`).
2. **Temporal Concentration:** Most commodities still cover only 2–11 days in December 2026 (`wheat` remains the lone `PILOT_READY` crop).
3. **Recommended Next Phase:** Expand verified canonical mandi coordinates cleanly for high-volume agricultural hubs (`Abohar APMC`, `Nawanshahar APMC`, `Kesamudram APMC`, major MP/Maharashtra/TN APMCs) from official AGMARKNET/Census/Geo records, then run controlled multi-month historical collection partitions (`wheat`, pulses, `soybean`, `turmeric`) before any Phase 4 model experimentation.

