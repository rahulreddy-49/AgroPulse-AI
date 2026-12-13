# AGROPULSE-AI — PHASE 3C.7: INTELLIGENT HISTORICAL DATA EXPANSION REPORT

**Date:** 2026-12-13
**Scope:** Coverage-driven historical AGMARKNET expansion engine (`backend/services/market_expansion_planner.py`), per-page checkpoint persistence (`backend/services/market_repository.py`), IPv4 + retry/pacing transport reliability (`backend/services/market_ingest_service.py`), bounded live collection pilot, and regression testing.
**Strict Constraints Confirmed:** No additional ingestion run started after final verification, no ML models trained or modified, no `.joblib` artifacts altered, `.env` untouched, no fabricated records, and no Git stage/commit/push performed.

---

## 1. Initial and Final Database Counts

| Metric | Expected Post-3C.6 Note | Actual Pre-3C.7 DB Baseline | Final Post-3C.7 DB Count | Net Change |
| :--- | :---: | :---: | :---: | :---: |
| Active `market_observations` | 1,010 | **1,010** | **6,036** | **`+5,026`** |
| Historical resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`) | 960 | **960** | **5,986** | `+5,026` |
| Daily resource (`9ef84268-d588-465a-a308-a864a43d0070`) | 50 | **50** | **50** | `0` |
| `quarantined_records` | 7 | **7** | **8** | `+1` |
| `rejected_records` | 0 | **0** | **1** | `+1` |
| Missing price fields (`NULL`) | 0 | **0** | **0** | `0` |
| Distinct arrival dates | 68 | **68** | **86** | `+18` |
| Earliest / Latest arrival dates | `2025-11-03`..`2026-12-11` | `2025-11-03`..`2026-12-11` | **`2025-04-04`..`2026-12-11`** | `-213` days earlier earliest date |
| Active States / UTs | 21 *(note from 3C.5)* | **20** *(post-3C.6 quarantine of Diglipur)* | **20** | `0` |
| Active Districts | 258 | **257** | **311** | `+54` |
| Distinct source mandis (`market` / `(state, district, market)`) | 634 | **632 / 633** | **1,636+ / 1,647** | `+1,014` market-district tuples |
| Observations with `canonical_market_id IS NOT NULL` | 67 | **67** (`23` raw markets / `15` IDs) | **140** (`23` canonical IDs) | `+73` |
| `unmapped_markets` audit table entries | 610 | **610** | **1,619** | `+1,009` |
| Tracked `collection_partitions` | 8 | **8** (`1` complete, `7` partial) | **68** (`37` complete, `31` partial) | `+60` |
| Passing backend tests | 39 | **39** | **41** | `+2` test classes added |

---

## 2. Collection Pilot Totals & Safety Limit Confirmation

- **Manifest File:** [PHASE_3C_7_COLLECTION_MANIFEST.json](file:///c:/AgroPulseAI/AgroPulse-AI/PHASE_3C_7_COLLECTION_MANIFEST.json)
- **Pilot Metrics:**
  - `fetched`: **5,256** records
  - `inserted`: **5,026** records
  - `duplicates`: **227** records (skipped idempotently without duplicate inserts)
  - `quarantined`: **1** record (`Chhindwara APMC / Wheat / 2026-05-04`: `Min=82, Modal=2340, Max=2340` — spread ratio `28.5x > 20.0x`; raw JSON preserved in `quarantined_records`)
  - `rejected`: **1** record (`Naugarh, Siddharth Nagar, UP / Wheat / 2025-04-04`: `Min=0, Max=0, Modal=2425`; raw JSON preserved in `rejected_records`)
  - `warnings`: **4** diagnostic validation warnings (`wide_intraday_spread` / `missing_commodity_reference`)
- **Safety Limit Verification & Remediation:**
  - `max_partitions = 200`: **60** partitions attempted (`163` planned) — **strictly respected (`60 <= 200`)**.
  - `max_new_inserts = 5000`: Run halted automatically with `stopped_reason = "max_new_inserts_reached"` right at Partition #60. The final page inserted `100` rows against `74` remaining budget (`5,026` total inserted, `+26` overshoot) because `execute_plan()` used `max(remaining_inserts, page_size)`. Immediately after reviewing this metric, [market_expansion_planner.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_expansion_planner.py) was tightened to `min(per_partition_max_records, remaining_inserts)` and `execute_partition_checkpointed()` in [market_ingest_service.py](file:///c:/AgroPulseAI/AgroPulse-AI/backend/services/market_ingest_service.py) now slices `page_records[:this_limit]` so future runs strictly cap at `<= max_new_inserts`.

---

## 3. Completed, Partial, and Failed Partitions

| Cohort | Planned | Attempted | Completed (Non-Empty) | Completed (Empty Source `total=0`) | Partial (`next_offset` Checkpointed) | Failed | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `wheat` (Priority 1) | 50 | **50** | **23** | **9** | **18** | **0** | Hit per-partition cap (`150` rows / `2` pages) on peak Rabi days (`<= 1,100+` total available) |
| `cassava` (`Tapioca`, Priority 2) | 8 | **8** | **4** | **0** | **4** | **0** | `2026-06` & `2026-11` complete (`80–88` rows); `2026-03` & `2026-09` partial (`100` fetched of `111–178`) |
| `chickpea_chana` (`Bengal Gram`, Priority 2) | 8 | **2** | **0** | **0** | **2** | **0** | `2025-04-07` MP (`100` of `216`, `95` ins) & MH (`100` of `130`, `100` ins) before hitting global insert cap |
| **Total Run** | **163** | **60** | **27** | **9** | **24** | **0** | All 24 partials preserve `next_offset`, `api_total`, `inserted_count`, and `completeness_evidence_json` |

---

## 4. Historical Date Coverage (Before vs. After)

- **Before Phase 3C.7:** `68` distinct dates (`2025-11-03` to `2026-12-11`), with `86.7%` of rows clustered in Dec 1–11, 2026 and a **231-day gap** from `2025-11-05` to `2026-06-23`.
- **After Phase 3C.7:** **`86`** distinct dates (`2025-04-04` to `2026-12-11`, **616-day total span** across **16 calendar months**).
- Added **`18` historical dates** across `2025-04`, `2025-05`, `2025-11`, `2025-12`, and `2026-01..2026-05`, `2026-07`, `2026-09`, `2026-11` (`2025-04-04`, `2025-04-07`, `2025-04-08`, `2025-05-05`, `2025-11-04`, `2025-12-04`, `2026-01-05`, `2026-02-04`, `2026-03-04`, `2026-03-10`, `2026-03-20`, `2026-04-04`, `2026-05-04`, `2026-06-10`, `2026-06-20`, `2026-07-04`, `2026-09-04`, `2026-09-10`, `2026-09-21`, `2026-10-05`, `2026-11-10`, `2026-11-20` including new and overlapping dates).

---

## 5. Monthly and Yearly Coverage Improvements

| Period | Pre-3C.7 Obs (Dates) | Post-3C.7 Obs (Dates) | Distinct Crops | Distinct Mandis |
| :--- | :---: | :---: | :---: | :---: |
| **`2025` (Year Total)** | 55 (2) | **1,822 (7)** | 3 | 758 |
| `2025-04` | 0 | **675 (3)** | 2 | 369 |
| `2025-05` | 0 | **417 (1)** | 1 | 331 |
| `2025-11` | 55 (2) | **423 (2)** | 2 | 347 |
| `2025-12` | 0 | **307 (1)** | 1 | 251 |
| **`2026` (Year Total)** | 955 (66) | **4,214 (79)** | 56 | 1,172 |
| `2026-01` | 0 | **307 (1)** | 1 | 245 |
| `2026-02` | 0 | **242 (1)** | 1 | 194 |
| `2026-03` | 0 | **314 (3)** | 2 | 203 |
| `2026-04` | 0 | **340 (1)** | 1 | 197 |
| `2026-05` | 0 | **464 (1)** | 1 | 300 |
| `2026-06` | 4 (4) | **165 (6)** | 2 | 89 |
| `2026-07` | 10 (10) | **358 (11)** | 1 | 223 |
| `2026-08` | 17 (16) | **17 (16)** | 1 | 2 |
| `2026-09` | 13 (11) | **499 (12)** | 2 | 311 |
| `2026-10` | 5 (4) | **431 (5)** | 1 | 288 |
| `2026-11` | 31 (11) | **202 (12)** | 3 | 100 |
| `2026-12` | 875 (10) | **875 (10)** | 56 | 583 |

---

## 6. Crop-Wise Observation Counts & Readiness Classifications (All 55 Groups)

Post-expansion tier distribution under strict Phase 3C.5 rules (`TRAINING_READY`: `>=1,000` obs, `>=180` dates, `>=365d` span, `>=15` panels `>=30d`, `>=3` states; `PILOT_READY`: `>=100` obs, `>=30` dates, `>=90d` span, `>=2` panels `>=10d`, `>=2` states; `EXPLORATORY`: `>=20` obs, `>=3` dates, `verified` crop):

- **`TRAINING_READY`:** **0**
- **`PILOT_READY`:** **1** (`wheat`)
- **`EXPLORATORY`:** **12** (`cassava`, `chickpea_chana`, `groundnut`, `pigeonpea_tur`, `ivy_gourd_tindora`, `green_gram_moong`, `ridge_gourd`, `turmeric`, `radish`, `soybean`, `rice`, `maize`)
- **`NOT_READY`:** **36** (`potato` at 2 dates + `papaya`, `sapota_chikoo`, `pumpkin`, `black_gram_urad`, and 31 crops with `<10` rows or `needs_review` status)
- **`NON_CROP_EXCLUDED`:** **6** (`Firewood`, `Cow`, `Fish`, `Goat`, `Ox`, `She Buffalo` totaling `59` rows)

| Canonical / Audit Key | Status | Tier | Obs | Dates | Span (d) | Months | Years | States | Mandis (`Pairs >=5d` / `>=30d`) | Median Modal (INR) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `wheat` (Wheat) | `verified` | **`PILOT_READY`** | **4,279** | 73 | 616 | 16 | 2 | 4 | 1,144 (`175` / `1`) | 2,500.0 |
| `cassava` (Cassava / Tapioca) | `verified` | **`EXPLORATORY`** | **796** | 11 | 274 | 5 | 1 | 2 | 214 (`67` / `0`) | 3,250.0 |
| `chickpea_chana` | `verified` | **`EXPLORATORY`** | **274** | 5 | 613 | 2 | 2 | 2 | 217 (`0` / `0`) | 5,700.0 |
| `groundnut` | `verified` | `EXPLORATORY` | 67 | 5 | 4 | 1 | 1 | 3 | 55 (0/0) | 7,130.0 |
| `pigeonpea_tur` | `verified` | `EXPLORATORY` | 66 | 6 | 403 | 2 | 2 | 4 | 57 (0/0) | 6,719.0 |
| `ivy_gourd_tindora` | `verified` | `EXPLORATORY` | 59 | 4 | 3 | 1 | 1 | 2 | 51 (0/0) | 4,000.0 |
| `potato` | `verified` | `NOT_READY` | 56 | 2 | 4 | 1 | 1 | 2 | 54 (0/0) | 600.0 |
| `green_gram_moong` | `verified` | `EXPLORATORY` | 54 | 3 | 3 | 1 | 1 | 2 | 40 (0/0) | 7,750.0 |
| `RAW:Firewood` | `non_crop` | `NON_CROP_EXCLUDED` | 53 | 4 | 3 | 1 | 1 | 1 | 46 (0/0) | 424.21 |
| `ridge_gourd` | `verified` | `EXPLORATORY` | 52 | 4 | 3 | 1 | 1 | 8 | 45 (0/0) | 4,500.0 |
| `turmeric` | `verified` | `EXPLORATORY` | 45 | 18 | 23 | 2 | 1 | 1 | 4 (2/0) | 17,136.0 |
| `radish` | `verified` | `EXPLORATORY` | 29 | 3 | 2 | 1 | 1 | 8 | 26 (0/0) | 1,300.0 |
| `papaya` | `verified` | `NOT_READY` | 28 | 1 | 0 | 1 | 1 | 7 | 28 (0/0) | 3,250.0 |
| `soybean` | `verified` | `EXPLORATORY` | 25 | 4 | 4 | 1 | 1 | 3 | 24 (0/0) | 7,176.0 |
| `rice` | `verified` | `EXPLORATORY` | 24 | 4 | 4 | 1 | 1 | 5 | 18 (0/0) | 4,125.0 |
| `maize` | `verified` | `EXPLORATORY` | 22 | 3 | 4 | 1 | 1 | 2 | 19 (0/0) | 2,667.5 |
| `sapota_chikoo` | `verified` | `NOT_READY` | 12 | 2 | 2 | 1 | 1 | 5 | 12 (0/0) | 4,375.0 |
| `pumpkin` | `verified` | `NOT_READY` | 11 | 1 | 0 | 1 | 1 | 8 | 11 (0/0) | 1,500.0 |
| `black_gram_urad` | `verified` | `NOT_READY` | 8 | 2 | 2 | 1 | 1 | 1 | 7 (0/0) | 6,852.5 |
| `banana`, `mustard`, `onion`, `peas` | `verified` | `NOT_READY` | 5 each | 2–3 | 1–4 | 1 | 1 | 1–2 | 4–5 (0/0) | 2,550–8,560 |
| `coriander`, `coriander_leaves`, `kabuli_chana`, `linseed` | `verified` | `NOT_READY` | 4 each | 2–3 | 3–4 | 1 | 1 | 1–3 | 4 (0/0) | 9,175.5–13,952.5 |
| `garlic`, `lentil_masoor`, `pearl_millet` | `verified` | `NOT_READY` | 3 each | 2–3 | 1–2 | 1 | 1 | 1–2 | 3 (0/0) | 2,652–9,360.94 |
| `cabbage`, `carrot`, `lathyrus_khesari`, `sesame_til` | `verified` | `NOT_READY` | 2 each | 1–2 | 0–4 | 1 | 1 | 1–2 | 2 (0/0) | 2,175–14,666 |
| `chili_pepper` | `needs_review` | `NOT_READY` | 2 | 2 | 2 | 1 | 1 | 2 | 2 (0/0) | 11,350.0 |
| **12 single-row verified** (`amaranthus_greens`, `apple`, `bitter_gourd`, `copra`, `cucumber`, `elephant_foot_yam`, `fenugreek`, `green_beans`, `isabgol`, `kodo_millet`, `orange`, `sorghum`) | `verified` | `NOT_READY` | 1 each | 1 | 0 | 1 | 1 | 1 | 1 (0/0) | 2,350–17,001 |
| **3 single-row needs_review** (`ginger`, `RAW:basil`, `RAW:buttery`) | `needs_review` | `NOT_READY` | 1 each | 1 | 0 | 1 | 1 | 1 | 1 (0/0) | 4,210–10,000 |
| **5 other non-crop** (`RAW:Cow` [2], `Fish` [1], `Goat` [1], `Ox` [1], `She Buffalo` [1]) | `non_crop` | `NON_CROP_EXCLUDED` | 1–2 each | 1–2 | 0–3 | 1 | 1 | 1–2 | 1–2 (0/0) | 7,000–100,000 |

---

## 7. Wheat & Exploratory Crop Coverage Improvements

- **`wheat` (Priority 1):** Expanded **`180 -> 4,279`** observations (`+4,099`), **`60 -> 73`** dates, **`7 -> 16`** months (`2025-04`..`2026-12`), **1 -> 2 calendar years**, and **`2 -> 175`** mandis with `>= 5` distinct dates (`5` mandis at `>= 10` dates: `Abohar APMC` 31d, `Nawanshahar APMC` 29d, `Banthara APMC` 10d, `Bijawar APMC` 10d, `Badnawar APMC` 10d). Still rated **`PILOT_READY`** (not `TRAINING_READY`) because `73 < 180` dates and `1 < 15` panels with `>= 30` dates.
- **`cassava` (`Tapioca`, Priority 2):** Expanded **`64 -> 796`** observations (`+732`), **`3 -> 11`** dates across **`5` months (`2026-03, 06, 09, 11, 12`, 274-day span)**, and **`0 -> 67`** mandis with `>= 5` dates (`Avallapalli(Uzhavar Sandhai )`: `10` dates).
- **`chickpea_chana` (Priority 2):** Expanded **`79 -> 274`** observations (`+195`), extending into `2025-04-07` across **2 states** (`MP`, `Maharashtra`), **2 years (`2025`, `2026`)**, **613-day span**, and **217 mandis**.

---

## 8. Mandi Mapping Changes

| Metric | Pre-3C.7 | Post-3C.7 | Notes |
| :--- | :---: | :---: | :--- |
| Observations with `canonical_market_id` | 67 | **140** | **`+73`** canonical-matched observations (new historical wheat observations at registered district APMCs) |
| Matched distinct canonical market IDs | 15 *(23 raw)* | **23** *(exact=17, alias=122, token_order=1)* | Zero guessed IDs or invented lat/lng |
| Distinct `(state, district, market)` observed | 633 | **1,647** | Expanded primarily in MP (`Ganjbasoda APMC`: 45 obs), UP (`Auraiya APMC`: 35), Punjab (`Abohar APMC`: 31, `Nawanshahar APMC`: 29) |
| Ambiguous / Unresolved in active DB | 2 / 606 | **2 / 1,615** | `Warangal APMC` & `Lucknow APMC` preserved ambiguous; `unmapped_markets` table holds `1,619` tracked rows (`district_not_in_registry`: 1,408; `market_not_in_district_registry`: 159; `state_not_in_registry`: 48) |

---

## 9. API Failures, Retries, and Timeouts

- **Pre-Fix Connectivity Probe Failure:** Default IPv6/plain `httpx.AsyncClient` requests timed out (`ConnectTimeout` / `ReadTimeout` on all 7 initial probe requests after `10–20s`).
- **Post-IPv4 Fix (`local_address='0.0.0.0'` + `AgroPulseAI-Ingest/1.0`):** Every probe and every live pilot request returned **HTTP `200`** cleanly (`0.16s–0.30s` per historical request).
- **Live 60-Partition Run Telemetry (`MANIFEST_ERRS = []`):**
  - `http_failed`: **0**, `rate_limited (429)`: **0**, `auth_failed`: **0**, `timeouts`: **0**, `retries_triggered`: **0**.
  - `total=0` empty seasonal off-peak responses handled cleanly as complete-empty (`9` Wheat partitions).
  - Range filters `[gte]`/`[lte]` confirmed unsupported (`total=None, count=0`); exact `filters[Arrival_Date]=DD/MM/YYYY` worked reliably.

---

## 10. Database Integrity Check & Backup Verification

- **Backup Created Prior to Mutation:** `backend/data/agropulse_market.db.pre_3c7_backup.db`
  - `PRAGMA integrity_check`: **`ok`**
  - Observation / Quarantine / Rejection counts: **`1,010`** / `7` / `0`
  - SHA256: `e5c222484b33fdf5196eb1e0214109d6d281e8f3cf6b0b1899045ce6e04b8648`
- **Live Post-3C.7 Database (`backend/data/agropulse_market.db`):**
  - `PRAGMA integrity_check`: **`ok`** (`OBS: 6036 | HIST: 5986 | DAILY: 50 | QUAR: 8 | REJ: 1`)

---

## 11. Full Backend Test Results

- **Command:** `.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v`
- **Result:** **`Ran 41 tests in 11.663s — OK`** (0 failures, 0 errors, 0 skipped; mocked HTTP transport only).

---

## 12. `.joblib` SHA256 Integrity Verification

Verified byte-for-byte unchanged (`09-12-2026 22:47:50`):
- `backend/models/crop_price_v2.joblib` (`13,148,337` bytes): `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
- `backend/models/metadata_v2.joblib` (`136` bytes): `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
- `backend/models/scaler_v2.joblib` (`967` bytes): `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`

---

## 13. Git Status, Changed Files & `git diff --check`

- **`git diff --check`:** Exit code `0` (zero whitespace/patch errors).
- **Modified Tracked Files (`3` files, `781 insertions`, `15 deletions`):**
  - `M backend/services/market_ingest_service.py`
  - `M backend/services/market_repository.py`
  - `M backend/tests/test_market_pipeline.py`
- **New Untracked Deliverables (`3` files):**
  - `?? backend/services/market_expansion_planner.py`
  - `?? PHASE_3C_7_COLLECTION_MANIFEST.json`
  - `?? PHASE_3C_7_HISTORICAL_DATA_EXPANSION_REPORT.md`
- Nothing staged, committed, or pushed; `backend/.env` and `.joblib` artifacts remain untouched.
