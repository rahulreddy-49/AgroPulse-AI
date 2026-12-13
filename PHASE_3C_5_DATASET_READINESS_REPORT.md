# AGROPULSE-AI — PHASE 3C.5: HISTORICAL DATASET QUALITY & ML READINESS AUDIT

**Audit Date:** 2026-12-13
**Scope:** Strictly read-only inspection and quantitative readiness audit of SQLite market observations (`backend/data/agropulse_market.db`), repository/validator/ingestion/price services (`market_repository.py`, `market_validator.py`, `market_ingest_service.py`, `market_price_service.py`, `/market/coverage`), crop/mandi registries, and existing ML artifacts (`backend/models/*.joblib`).
**Constraints Confirmed:** No ML models trained, no `.joblib` files modified, no database rows altered or deleted, no code/environment changes made, and no Git commit or push performed during this audit pass.

---

## Executive Summary

Across **1,015** genuine AGMARKNET observations stored in `backend/data/agropulse_market.db` (**965** historical records from resource `35985678-0d79-46b4-9ed6-6f13308a1d24` and **50** daily records from resource `9ef84268-d588-465a-a308-a864a43d0070`), **0 crops are currently `TRAINING_READY`** for production real-world ML price forecasting:

- **`TRAINING_READY`:** **0**
- **`PILOT_READY`:** **1** (`wheat` — **180** rows across **60** distinct dates, **170-day** span, **4** states, **2** deep mandi panel series of **30** and **28** dates)
- **`EXPLORATORY`:** **13** (`chickpea_chana`, `groundnut`, `pigeonpea_tur`, `cassava`, `ivy_gourd_tindora`, `potato`, `green_gram_moong`, `ridge_gourd`, `turmeric`, `radish`, `soybean`, `rice`, `maize`)
- **`NOT_READY`:** **35** (crops/unverified entries with `<= 12` rows, `<= 3` distinct dates, or unverified registry mapping such as `papaya` and `pumpkin`)
- **`NON_CROP_EXCLUDED`:** **6** non-crop / livestock / fuel commodities present in raw AGMARKNET records (`Firewood`, `Cow`, `Fish`, `Goat`, `Ox`, `She Buffalo` totaling **59** rows)

High-row-count vegetables and pulses such as `chickpea_chana` (**79** rows), `groundnut` (**67** rows), `cassava` (**64** rows), and `potato` (**56** rows) are predominantly cross-sectional snapshots concentrated into **2 to 5 days** across many mandis rather than longitudinal time series. Reusing the existing synthetic `RandomForestRegressor` (`R² = 0.9582` on **1,200** synthetic uniform rows) or naively training on the current dataset would suffer from severe temporal sparsity, geographic fragmentation (**488 of 634** mandis appear on only **1** date), unflagged unit anomalies (per-kg/piece quotes stored under `INR/quintal`), and random train/test leakage.

---

## 1. Database Inventory

All counts below were queried directly against `backend/data/agropulse_market.db` in read-only URI mode (`?mode=ro`):

| Metric | Measured Count | Notes / Breakdown |
| :--- | :---: | :--- |
| Total genuine observations (`market_observations`) | **1,015** | Zero synthetic demo rows included |
| Historical resource (`35985678-0d79-46b4-9ed6-6f13308a1d24`) | **965** | Date range `2025-11-03` to `2026-12-11` |
| Daily resource (`9ef84268-d588-465a-a308-a864a43d0070`) | **50** | Single date `2026-12-11` |
| Distinct arrival dates | **68** | First: `2025-11-03`; Last: `2026-12-11` |
| Distinct states / UTs | **21** | Includes minor source variants (`Keralam`, `Chattisgarh`) |
| Distinct districts | **258** | Preserved as reported by AGMARKNET |
| Distinct mandis (`(state, district, market)`) | **634** | **15** rows (`9` distinct mandis) matched to `canonical_market_id`; **1,000** rows unresolved |
| Distinct raw `commodity` strings | **57** | Normalized into **55** canonical/raw crop audit groups |
| Distinct stored non-null `canonical_crop_id` values | **32** | Plus `NULL` on rows stored before Phase 3C.1/3C.3 alias additions |
| Dynamic `crop_registry` status across stored rows | — | Verified crops: **901** rows (**41** raw strings); Needs Review (`resolve_crop`): **12** rows (**6** strings); Unmapped agricultural (`Papaya`, `Pumpkin`): **41** rows (**2** strings); Non-crop / unresolved in base lookup (`Firewood`, livestock, `basil`, `buttery`): **61** rows (**8** strings); Combined `non_crop` group in audit: **59** rows (**6** strings) + **2** rows (`basil`, `buttery` — `needs_review`) |
| `verification_status` values | **1,015** | 100% `verified_official` |
| `price_unit` values | **1,015** | 100% labelled `INR/quintal` (5 rows show suspected unit mismatch) |
| `quarantined_records` | **2** | Duplicate captures of `Manawar APMC / Maize / 2026-12-06` (`Min=6.35, Max=2700`) across repeated runs #3 & #4 |
| `rejected_records` | **0** | No malformed/invalid-ordering rows stored in rejected audit table |
| `unmapped_markets` registry entries | **626** | Unresolved mandis tracked cleanly without guessing coordinates |
| `ingestion_runs` | **14** | 2 daily runs + 12 historical runs |
| `collection_partitions` | **8** | **1** `complete` partition (91 rows); **7** `partial` (`subdivision_suggested=1`) |
| Read Path (`/market/coverage` & `market_price_service.py`) | **Verified** | Read-only `/market/coverage` exposes live DB counts, completeness, unmapped counts, and missing-data diagnostics without turning absent observations into zero prices; daily feed only qualifies as `LIVE_MARKET_PRICE` on exact `latest_date == today`, while all archive rows resolve as `HISTORICAL_OBSERVATION` or `ESTIMATED_VALUE` |

---

## 2. Crop-Wise ML Readiness Table

Readiness classification is grouped strictly by canonical agricultural entity (distinct crops are never pooled). Every single commodity observed across the **1,015** records is itemized below (**55** distinct groups spanning all **57** raw commodity strings):

### A. `TRAINING_READY` Crops (**0**)

*None. No crop currently meets minimum multi-year/seasonal span, temporal depth, and multi-mandi longitudinal thresholds.*

### B. `PILOT_READY` Crops (**1**)

| Canonical ID / Crop | Mapping Status | Obs | Distinct Dates | Date Range | Span (d) | Max Consec (d) | Mandis (Pairs >=5d) | States | Mean Modal | Median Modal | Min / Max Modal | Std Dev (CV%) | Spread >=3x |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `wheat` (Wheat) | `verified` | 180 | 60 | `2026-06-24`..`2026-12-11` | 170 | 5 | 111 (**2**) | 4 | 2,819.81 | 2,747.50 | 2,296 / 4,550 | 321.21 (11.4%) | 0 |

### C. `EXPLORATORY` Crops (**13**)

| Canonical ID / Crop | Mapping Status | Obs | Distinct Dates | Date Range | Span (d) | Max Consec (d) | Mandis (Pairs >=5d) | States | Mean Modal | Median Modal | Min / Max Modal | Std Dev (CV%) | Spread >=3x |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `chickpea_chana` (Chickpea (Chana)) | `verified` | 79 | 4 | `2026-12-07`..`2026-12-11` | 4 | 3 | 64 (0) | 1 | 6,755.00 | 6,900.00 | 2,900 / 8,001 | 677.50 (10.0%) | 0 |
| `groundnut` (Groundnut) | `verified` | 67 | 5 | `2026-12-07`..`2026-12-11` | 4 | 5 | 55 (0) | 3 | 7,352.68 | 7,130.00 | 5,523 / 10,775 | 1,030.63 (14.0%) | 0 |
| `pigeonpea_tur` (Pigeonpea (Tur)) | `verified` | 66 | 6 | `2025-11-03`..`2026-12-11` | 403 | 2 | 57 (0) | 4 | 7,003.29 | 6,719.00 | 5,600 / 10,300 | 1,099.33 (15.7%) | 0 |
| `cassava` (Cassava / Tapioca) | `verified` | 64 | 3 | `2026-12-06`..`2026-12-09` | 3 | 2 | 52 (0) | 2 | 3,443.75 | 3,400.00 | 1,750 / 5,500 | 725.09 (21.1%) | 0 |
| `ivy_gourd_tindora` (Ivy Gourd / Thondekai) | `verified` | 59 | 4 | `2026-12-07`..`2026-12-10` | 3 | 4 | 51 (0) | 2 | 4,133.90 | 4,000.00 | 2,100 / 6,000 | 677.24 (16.4%) | 0 |
| `potato` (Potato) | `verified` | 56 | 2 | `2026-12-07`..`2026-12-11` | 4 | 1 | 54 (0) | 2 | 645.01 | 600.00 | 346.56 / 1,500 | 193.50 (30.0%) | 0 |
| `green_gram_moong` (Green Gram (Moong)) | `verified` | 54 | 3 | `2026-12-08`..`2026-12-11` | 3 | 2 | 40 (0) | 2 | 7,566.67 | 7,750.00 | 5,300 / 8,400 | 654.80 (8.7%) | 0 |
| `ridge_gourd` (Ridge Gourd) | `verified` | 52 | 4 | `2026-12-07`..`2026-12-10` | 3 | 4 | 45 (0) | 8 | 4,413.65 | 4,500.00 | 1,400 / 7,000 | 1,255.74 (28.5%) | 1 |
| `turmeric` (Turmeric) | `verified` | 45 | 18 | `2026-11-18`..`2026-12-11` | 23 | 5 | 4 (**2**) | 1 | 15,485.40 | 17,136.00 | 4,279 / 23,755 | 5,642.84 (36.4%) | 6 |
| `radish` (Radish / Raddish) | `verified` | 32 | 3 | `2026-12-08`..`2026-12-10` | 2 | 3 | 28 (0) | 10 | 1,112.22 | 1,125.00 | **13** / 2,200 | 598.44 (53.8%) | 3 |
| `soybean` (Soybean / Soyabean) | `verified` | 25 | 4 | `2026-12-07`..`2026-12-11` | 4 | 3 | 24 (0) | 3 | 7,185.64 | 7,176.00 | 6,800 / 7,435 | 155.52 (2.2%) | 0 |
| `rice` (Rice / Paddy(Common)) | `verified` | 24 | 4 | `2026-12-07`..`2026-12-11` | 4 | 3 | 18 (0) | 5 | 3,765.54 | 4,125.00 | 1,940 / 4,860 | 1,044.95 (27.8%) | 0 |
| `maize` (Maize) | `verified` | 22 | 3 | `2026-12-07`..`2026-12-11` | 4 | 2 | 19 (0) | 2 | 2,672.59 | 2,667.50 | 2,400 / 2,900 | 136.51 (5.1%) | 0 |

*Note on `pigeonpea_tur`:* Although its earliest/latest span reads **403 days** (`2025-11-03` to `2026-12-11`), all **66** observations fall into just **6** dates split between two isolated bursts (**2025-11** and **2026-12**) with zero intermediate months and zero mandis observed on `>= 5` dates.
*Note on `turmeric`:* Turmeric has genuine variety dispersion (`Finger` vs `Bulb` at Nizamabad; `Grade Range-2/3` vs `FAQ` at Warangal) concentrated exclusively in **1** state (**Telangana**, **4** mandis), resulting in `CV = 36.4%`.

### D. `NOT_READY` Crops (**35**)

| Crop / Raw Key | Mapping Status | Obs | Dates | Mandis | States | Earliest..Latest | Min / Median / Max Modal (INR) | Primary Blocking Reason |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `papaya` (Papaya) | `unmapped` | 30 | 2 | 29 | 8 | `2026-12-06`..`2026-12-08` | **15** / 3,250 / 4,750 | Registry `unmapped` + 2 dates + 15 INR/qtl outliers |
| `sapota_chikoo` (Sapota) | `verified` | 12 | 2 | 12 | 5 | `2026-12-06`..`2026-12-08` | 3,000 / 4,375 / 7,000 | `< 20` obs, only 2 dates |
| `pumpkin` (Pumpkin) | `unmapped` | 11 | 1 | 11 | 8 | `2026-12-10`..`2026-12-10` | 700 / 1,500 / 2,800 | Registry `unmapped` + single date (`11` obs) |
| `black_gram_urad` | `verified` | 8 | 2 | 7 | 1 | `2026-12-07`..`2026-12-09` | 5,970 / 6,852.5 / 8,890 | Insufficient rows (`8`), 2 dates, 1 state |
| `banana` | `verified` | 5 | 2 | 4 | 1 | `2026-12-07`..`2026-12-11` | 4,100 / 5,400 / 8,500 | Insufficient rows (`5`), 2 dates |
| `mustard` | `verified` | 5 | 3 | 4 | 1 | `2026-12-07`..`2026-12-09` | 8,050 / 8,560 / 9,000 | Insufficient rows (`5`), 3 dates |
| `onion` | `verified` | 5 | 3 | 5 | 2 | `2026-12-07`..`2026-12-11` | 2,200 / 2,550 / 2,640 | Insufficient rows (`5`), 3 dates |
| `peas` | `verified` | 5 | 2 | 5 | 1 | `2026-12-08`..`2026-12-09` | 2,450 / 3,210 / 3,375 | Insufficient rows (`5`), 2 dates |
| `coriander` | `needs_review` | 4 | 2 | 4 | 3 | `2026-12-06`..`2026-12-09` | 11,000 / 13,952.5 / 18,800 | Needs review + 4 rows |
| `coriander_leaves` | `verified` | 4 | 2 | 4 | 1 | `2026-12-07`..`2026-12-11` | 12,400 / 13,315 / 14,000 | Insufficient rows (`4`) |
| `kabuli_chana` | `verified` | 4 | 3 | 4 | 1 | `2026-12-08`..`2026-12-11` | 7,400 / 9,175.5 / 9,951 | Insufficient rows (`4`) |
| `linseed` | `verified` | 4 | 3 | 4 | 1 | `2026-12-07`..`2026-12-11` | 9,399 / 9,993.5 / 10,411 | Insufficient rows (`4`) |
| `garlic` | `verified` | 3 | 2 | 3 | 1 | `2026-12-07`..`2026-12-08` | 4,000 / 9,360.94 / 10,000 | Insufficient rows (`3`) |
| `lentil_masoor` | `verified` | 3 | 3 | 3 | 1 | `2026-12-07`..`2026-12-09` | 4,290 / 5,730 / 6,800 | Insufficient rows (`3`) |
| `pearl_millet` | `needs_review` | 3 | 3 | 3 | 2 | `2026-12-07`..`2026-12-09` | 2,635 / 2,652 / 2,950 | Needs review + 3 rows |
| `cabbage` | `verified` | 2 | 1 | 2 | 1 | `2026-12-11`..`2026-12-11` | 3,300 / 3,875 / 4,450 | Insufficient rows (`2`), 1 date |
| `carrot` | `verified` | 2 | 2 | 2 | 2 | `2026-12-07`..`2026-12-11` | 1,000 / 2,175 / 3,350 | Insufficient rows (`2`) |
| `chili_pepper` | `needs_review` | 2 | 2 | 2 | 2 | `2026-12-09`..`2026-12-11` | 1,200 / 11,350 / 21,500 | Green vs Red Chili mixed (`CV=126.5%`), 2 rows |
| `lathyrus_khesari` | `verified` | 2 | 2 | 2 | 1 | `2026-12-07`..`2026-12-09` | 3,250 / 3,360 / 3,470 | Insufficient rows (`2`) |
| `sesame_til` | `needs_review` | 2 | 2 | 2 | 1 | `2026-12-08`..`2026-12-09` | 14,131 / 14,666 / 15,201 | Needs review + 2 rows |
| `RAW:basil` | `needs_review` | 1 | 1 | 1 | 1 | `2026-12-11` | 10,000 | Single row + unverified |
| `RAW:buttery` | `needs_review` | 1 | 1 | 1 | 1 | `2026-12-08` | 4,210 | Single row + ambiguous raw term |
| `amaranthus_greens` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 5,000 | Single row |
| `apple` | `verified` | 1 | 1 | 1 | 1 | `2026-12-09` | 7,000 | Single row |
| `bitter_gourd` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 7,200 | Single row |
| `copra` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 14,500 | Single row |
| `cucumber` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 2,350 | Single row |
| `elephant_foot_yam` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 5,300 | Single row |
| `fenugreek` | `verified` | 1 | 1 | 1 | 1 | `2026-12-09` | 7,300 | Single row |
| `ginger` | `needs_review` | 1 | 1 | 1 | 1 | `2026-12-08` | 4,500 | Single row (dry vs fresh review) |
| `green_beans` | `verified` | 1 | 1 | 1 | 1 | `2026-12-07` | 10,505 | Single row |
| `isabgol` | `verified` | 1 | 1 | 1 | 1 | `2026-12-07` | 17,001 | Single row |
| `kodo_millet` | `verified` | 1 | 1 | 1 | 1 | `2026-12-07` | 2,470 | Single row |
| `orange` | `verified` | 1 | 1 | 1 | 1 | `2026-12-08` | 6,000 | Single row |
| `sorghum` | `verified` | 1 | 1 | 1 | 1 | `2026-12-11` | 6,000 | Single row |

### E. `NON_CROP_EXCLUDED` Items (**6**, **59** rows excluded from crop ML)

| Raw Commodity | Obs | Dates | Mandis | States | Modal Range (INR) | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `Firewood` | 53 | 4 | 46 | 1 | 300 – 600 | Forest/fuel product; excluded from crop ML |
| `Cow` | 2 | 2 | 2 | 2 | 50,000 – 60,000 | Livestock (`INR/head`), not crop quintal pricing |
| `Fish` | 1 | 1 | 1 | 1 | 8,000 | Fisheries product |
| `Goat` | 1 | 1 | 1 | 1 | 7,000 (Max 32,500) | Livestock (`INR/head`), Odisha |
| `Ox` | 1 | 1 | 1 | 1 | 27,000 | Livestock |
| `She Buffalo` | 1 | 1 | 1 | 1 | 100,000 | Livestock |

---

## 3. Mandi-Wise and Geographic Coverage

- **Total distinct mandis (`(state, district, market)`):** **634** across **21** states/UTs and **258** districts.
- **Registry Resolution Rate:** Only **15 observations** (**9 unique market keys**: `APMC Baramati`, `Baramati`, `APMC Solapur`, `Vikarabad APMC`, `Khanna APMC`, `Rajpura APMC`, `Bowenpally APMC`, `Fatehabad APMC`, `Sealdah Koley Market APMC`) have non-null `canonical_market_id`; **1,000 observations** (`98.5%`) have `canonical_market_id = NULL` and **626** distinct unresolved market entries are logged in `unmapped_markets`.
- **Per-Mandi Observation Depth Distribution (`634` mandis):**
  - `1 observation`: **445** mandis (`70.2%`)
  - `2–4 observations`: **173** mandis (`27.3%`)
  - `5–9 observations`: **11** mandis (`1.7%`)
  - `10+ observations`: **5** mandis (`0.8%`)
- **Per-Mandi Distinct-Date Depth Distribution (`634` mandis):**
  - `1 date`: **488** mandis (`77.0%`)
  - `2–4 dates`: **142** mandis (`22.4%`)
  - `5–9 dates`: **1** mandi (`0.2%` — `Warangal APMC`: 7 dates)
  - `10+ dates`: **3** mandis (`0.5%` — `Abohar APMC`: 30 dates, `Nawanshahar APMC`: 28 dates, `Nizamabad APMC`: 17 dates)

### Top 10 Mandis by Observation Count

| State | District | Market | Obs | Distinct Dates | Distinct Crops |
| :--- | :--- | :--- | :---: | :---: | :---: |
| Punjab | Fazilka | Abohar APMC | 30 | 30 | 1 (`Wheat`) |
| Telangana | Nizamabad | Nizamabad APMC | 29 | 17 | 1 (`Turmeric` — Bulb/Finger) |
| Punjab | Nawanshahr | Nawanshahar APMC | 28 | 28 | 1 (`Wheat`) |
| Telangana | Warangal | Warangal APMC | 12 | 7 | 2 (`Turmeric`, etc.) |
| Madhya Pradesh | Neemuch | Neemuch APMC | 10 | 3 | 8 |
| Madhya Pradesh | Mandsaur | Mandsaur APMC | 8 | 3 | 6 |
| Madhya Pradesh | Ratlam | Jaora APMC | 7 | 3 | 6 |
| Keralam | Kasargod | Kanjangadu Market | 6 | 1 | 5 |
| Madhya Pradesh | Vidisha | Ganjbasoda APMC | 6 | 3 | 5 |
| Madhya Pradesh | Damoh / Indore / Morena / Raisen / Ratlam | *(6 APMCs tied)* | 5 each | 3–4 | 2–5 |

### State-Wise Coverage

| State / UT | Obs | Districts | Mandis | Distinct Commodities | Distinct Dates |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Madhya Pradesh | 243 | 44 | 118 | 33 | 6 |
| Maharashtra | 187 | 35 | 145 | 18 | 8 |
| Tamil Nadu | 150 | 33 | 92 | 6 | 5 |
| Uttar Pradesh | 116 | 50 | 99 | 9 | 6 |
| Punjab | 74 | 13 | 17 | 5 | 59 |
| Gujarat | 58 | 17 | 50 | 4 | 4 |
| Rajasthan | 52 | 14 | 37 | 3 | 4 |
| Telangana | 51 | 8 | 9 | 4 | 19 |
| Keralam *(Kerala spelling variant)* | 35 | 10 | 25 | 9 | 6 |
| Odisha | 12 | 8 | 11 | 4 | 3 |
| Karnataka | 7 | 7 | 7 | 4 | 4 |
| West Bengal | 7 | 3 | 5 | 2 | 4 |
| Haryana | 6 | 5 | 5 | 2 | 3 |
| Goa | 4 | 1 | 1 | 3 | 2 |
| Himachal Pradesh / Uttarakhand | 3 each | 2 each | 3 each | 2 each | 2 / 3 |
| NCT of Delhi / Tripura | 2 each | 1 / 2 | 1 / 2 | 2 / 1 | 2 / 1 |
| Andaman & Nicobar / Assam / Chattisgarh | 1 each | 1 each | 1 each | 1 each | 1 each |

### Multi-Date Crop-Mandi Pairs (`total = 801`, `>= 2 dates = 85`, `>= 5 dates = 4`)

Only **4** of **801** crop-mandi pairs (`0.5%`) contain 5 or more distinct arrival dates:
1. `('wheat', 'Punjab', 'Fazilka', 'Abohar APMC')`: **30** dates (`2026-06-24`..`2026-10-06`, span **104d**, max consecutive run **4d**, zero `>=25%` daily jumps)
2. `('wheat', 'Punjab', 'Nawanshahr', 'Nawanshahar APMC')`: **28** dates (`2026-07-30`..`2026-12-10`, span **133d**, max consecutive run **4d**, zero `>=25%` daily jumps)
3. `('turmeric', 'Telangana', 'Nizamabad', 'Nizamabad APMC')`: **17** dates (**29** rows across `Bulb` and `Finger` varieties, `2026-11-18`..`2026-12-10`, span **22d**, max consecutive **5d**)
4. `('turmeric', 'Telangana', 'Warangal', 'Warangal APMC')`: **6** dates for Turmeric (**11** rows across `Bulb`/`Finger` and grades `FAQ`/`Grade Range-2`/`Grade Range-3`, `2026-11-19`..`2026-12-09`, span **20d**)

---

## 4. Monthly, Yearly, and Temporal Coverage

- **Total Distinct Dates:** **68** spanning `2025-11-03` to `2026-12-11` (**404 calendar days**; `68 / 404 = 16.8%` calendar coverage).
- **Critical Multi-Month Absence:** **Zero** observations exist from **`2025-11-05` through `2026-06-23`** (**231 consecutive missing calendar days**, ~7.6 months covering Rabi harvest and spring marketing). Additionally, between `2026-10-07` and `2026-11-14`, **39 consecutive days** are uncollected.
- **Collection Partition Completeness (`collection_partitions`):** Of **8** tracked historical partitions, only **1** single-day partition (`date=2026-12-10 | state=Maharashtra | commodity=Wheat`, `api_total = 91`, `fetched = 91`) is `complete`. The remaining **7** commodity/state sweeps hit the per-run cap (`45–60` rows fetched out of `api_total` ranging from `8,382` to `834,165`) and are explicitly flagged `partial` (`subdivision_suggested = 1`). Missing dates therefore indicate **uncollected partitions**, NOT zero market arrivals or zero prices.

### Yearly Breakdown

| Year | Observations | Distinct Dates | Distinct Raw Commodities | Distinct `(State\|District\|Mandi)` |
| :---: | :---: | :---: | :---: | :---: |
| `2025` | 55 | 2 (`2025-11-03`, `2025-11-04`) | 1 (`Arhar (Tur/Red Gram)(Whole)`) | 46 |
| `2026` | 960 | 66 | 56 | 588 |

### Monthly & Source Breakdown

| Month | Resource ID | Observations | Distinct Dates | Distinct Commodities | Distinct `(State\|Market)` | Focus / Reality |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `2025-11` | Historical (`35985678`) | 55 | 2 | 1 | 46 | Only `Arhar (Tur/Red Gram)(Whole)` |
| `2026-06` | Historical (`35985678`) | 4 | 4 | 1 | 1 | `Wheat` at `Abohar APMC` only |
| `2026-07` | Historical (`35985678`) | 10 | 10 | 1 | 3 | `Wheat` only |
| `2026-08` | Historical (`35985678`) | 17 | 16 | 1 | 2 | `Wheat` only |
| `2026-09` | Historical (`35985678`) | 13 | 11 | 1 | 2 | `Wheat` only |
| `2026-10` | Historical (`35985678`) | 5 | 4 | 1 | 2 | `Wheat` (`2026-10-01`..`2026-10-06`) only |
| `2026-11` | Historical (`35985678`) | 31 | 11 | 2 | 6 | Almost exclusively Telangana `Turmeric` + 2 rows other |
| `2026-12` | Historical (`35985678`) | **830** | 10 | 46 | 565 | **81.8%** of entire dataset is concentrated in `2026-12-01..11` |
| `2026-12` | Daily (`9ef84268`) | **50** | 1 (`2026-12-11`) | 24 | 30 | Single-day Phase 3B.4 pilot batch |

*Critical Finding:* **86.7% (`880 / 1,015`)** of the entire database falls within a single **11-day window (`2026-12-01` to `2026-12-11`)**. Almost every crop outside `Wheat` and `Turmeric` lacks multi-week history.

---

## 5. Missingness and Data-Quality Analysis

1. **Null / Negative / Ordering Violations:**
   - `null_min = 0`, `null_max = 0`, `null_modal = 0`, and `0 < min_price <= modal_price <= max_price` holds across all **1,015** stored rows (`bad_order = 0`).
2. **Zero-Spread Reporting (`min_price == modal_price == max_price`):**
   - Present in **283 of 1,015 rows (`27.9%`)** — **265 / 965** (`27.5%`) in historical data and **18 / 50** (`36.0%`) in daily data. While AGMARKNET mandis legitimately report single fixed clearing prices when thin volume clears at one rate, treating zero-spread prices as normal intraday range variance distorts uncertainty/volatility estimation.
3. **Generic / Unspecified Variety and Grade:**
   - `variety IN ('Other', '')`: **389 rows (`38.3%`)** (**372** historical, **17** daily).
   - `grade IN ('Local', '')`: **288 rows (`28.4%`)** (**284** historical, **4** daily).
   - Where specific varieties exist (e.g., `Turmeric` `Finger` vs `Bulb`), pooling across varieties produces artificial bimodal daily modal swings (**`₹14,775` vs `₹23,755`** on `2026-11-20` at `Nizamabad APMC`).
4. **Unit Inconsistency Labelled `INR/quintal`:**
   - Every stored row has `price_unit = "INR/quintal"`, yet **5 accepted rows** have modal prices of **`₹13.00` to `₹30.00`**:
     - `APMC Pune` (`Maharashtra`), `Raddish`, `2026-12-09` & `2026-12-10`: `min=6.0, modal=13.0, max=20.0`
     - `Diglipur Vegetable Market (Subhashgram)` (`Andaman and Nicobar`), `Raddish`, `2026-12-08`: `min=20.0, modal=30.0, max=50.0`
     - `Mapusa APMC` (`Goa`), `Papaya`, `2026-12-06` & `2026-12-08`: `min=10.0, modal=15.0, max=25.0`
   - Against median prices of **`₹1,125/qtl`** (`Raddish`) and **`₹3,250/qtl`** (`Papaya`), these are almost certainly **per-kg or per-piece** quotes reported under quintal metadata in AGMARKNET. Because `validate_batch()` in `backend/services/market_validator.py:320-346` does not pass `commodity_median_ref`, its `0.125x` (`12.5%` of median) outlier check (`market_validator.py:252-256`) never fired.
5. **Unverified Crop Specs (`Papaya` & `Pumpkin`) and Non-Uniform State/Market Naming:**
   - `Papaya` (30 rows) and `Pumpkin` (11 rows) exist in stored `canonical_crop_id` values and `crops.json`, yet `crop_registry.resolve_crop()` currently classifies them as `mapping_status = "unmapped"` (`41` rows total). Because `crop_registry` mapping certainty is incomplete, both were held in `NOT_READY`.
   - `canonical_crop_id` is `NULL` on several rows stored before Phase 3C.1/3C.3 alias additions (e.g., `Tapioca`: 64, `Thondekai`: 59, `Ridgeguard(Tori)`: 52, `Raddish`: 32, `Chikoos(Sapota)`: 12), even though dynamic `crop_registry` now resolves them (`901` verified rows dynamically). Future ML extraction must resolve via live registry or re-sync read queries cleanly rather than trusting historical `NULL` columns.
   - `Keralam` (35 rows) and `Chattisgarh` (1 row) are reported under non-standard spelling variants relative to canonical Indian state names (`Kerala`, `Chhattisgarh`).

---

## 6. Duplicate, Cross-Source Overlap, and Leakage Analysis

### Duplicate & Composite Key Integrity
- **Exact 7-tuple uniqueness (`(arrival_date, state, district, market, commodity, variety, grade)`):** **0 duplicates** across all **1,015** rows.
- **Same `(date, state, district, market, commodity)` with multiple `(variety, grade)`:** **964** distinct 5-tuples yield **1,015** rows (**48** market-crop-day combinations appear twice or more, totaling **51** additional sub-rows). Example: `Nizamabad APMC / Turmeric` reports both `Bulb / Local` and `Finger / Local` on the same day (**`17`** dates -> **`29`** rows), and `Warangal APMC / Turmeric` reports multiple `variety` and `grade` (`FAQ`, `Grade Range-2`, `Grade Range-3`) rows. Any ML dataset using `(crop, mandi, date)` keys without `variety` and `grade` would leak or collide target prices.

### Daily vs. Historical Resource Overlap (`2026-12-11`)
- On **`2026-12-11`**, **187** rows come from historical (`35985678`) and **50** come from daily (`9ef84268`).
- **Exact 7-tuple overlap between sources:** **0** rows.
- **Same `(arrival_date, state, market)` across both sources:** **10 pairings** on `2026-12-11` (across `Anoop Shahar APMC`, `Harsood APMC`, `Badnagar APMC`, `Kannod APMC`, `Haatpipliya APMC`, and `Jaora APMC`), all reporting **different commodities** (e.g., Daily collected `Wheat`/`Maize`/`Soyabean`/`Groundnut`/`basil` at `Jaora APMC`, while Historical partition fetched `Bengal Gram(Gram)(Whole)` at `Jaora APMC`). There is **no cross-source contamination**.

### ML Data Leakage Risks Identified
1. **Random `train_test_split` Leakage:** Splitting `market_observations` randomly puts same-date regional observations (`e.g. 92` wheat mandis on `2026-12-10` or `64` chickpea mandis on `2026-12-11`) into both train and test sets, letting a tree model memorize same-day regional shock prices instead of forecasting out-of-time prices.
2. **Lag / Rolling-Feature Target Leakage:** Computing lags without strict grouping by `(crop, market, variety, grade)` and strict shift `t - k < t_test` would leak future modal prices or across varieties.
3. **Normalization Leakage:** Scaling or computing target encodings (`mean(modal_price | state, market)`) across the full dataset prior to temporal splitting leaks future test-window price levels.
4. **Incompatibility of the Existing 4-Feature Synthetic Model (`CropPriceModel`):**
   - Located in `backend/services/ml_service.py`.
   - Features (`["rainfall", "temperature", "demand", "region_id"]`) are completely absent from AGMARKNET market schema (zero aligned historical weather or demand features exist in SQLite).
   - **Cannot be reused, fine-tuned, or evaluated** against historical AGMARKNET observations.

---

## 7. Outlier and Anomaly Analysis

### Quarantined & Rejected Audit Tables
- **`rejected_records`: 0 rows.**
- **`quarantined_records`: 2 rows (`id=1` from run #3, `id=2` from run #4 — identical record quarantined twice during pre-3C.3 non-deterministic pilot reruns):**
  - `arrival_date`: `2026-12-06` | `Madhya Pradesh / Dhar / Manawar APMC` | `Maize` (`Variety: Local`, `Grade: FAQ`)
  - Raw values: `Min_Price = 6.35`, `Modal_Price = 2500`, `Max_Price = 2700`
  - Diagnosis: Genuine upstream typo / decimal shift in AGMARKNET source payload (`6.35` instead of `~2400–2600`), caught properly by `MAX_INTRADAY_SPREAD_RATIO = 20.0x` (`425.2x`).

### Accepted Records Requiring Quality Filtering Before Any Future ML Training
`19` accepted rows exhibit intraday spread ratios **`max_price / min_price >= 3.0x`** (`16` are `>= 4.0x`), plus `5` low-modal unit-mismatch rows (`modal_price < ₹100/qtl`):

| Outlier Pattern | Examples Measured | Root Diagnosis | ML Treatment |
| :--- | :--- | :--- | :--- |
| **Extreme `Min_Price` tail (`ratio 12x–15x`)** | `Ratlam APMC / Onion` (`min=200, modal=2300, max=3010`, `15.05x`); `Mandsaur APMC / Soyabean` (`min=500, modal=7200, max=7522`, `15.04x`); `Warangal APMC / Turmeric` (`min=629, modal=8579, max=8579`, `13.64x`); `Shajapur APMC / Onion` (`min=319.32, modal=2640, max=2640`, `8.27x`) | Damaged/substandard lot `min_price` alongside healthy `modal_price` OR `min_price` reporting typo; target `modal_price` itself remains normal | Safe to retain target `modal_price` after manual/IQR review, but **do not use raw `min_price` as clean feature** without spread capping |
| **Extreme `Max_Price` / Livestock (`ratio 4x–9.3x`)** | `Indore APMC / Garlic` (`min=2000, modal=4000, max=17310`, `8.65x`); `Chuliaposi APMC / Goat` (`min=3500, modal=7000, max=32500`, `9.29x`) | Livestock (`Goat`) non-crop, or premium lot tail (`Garlic`) | Exclude livestock (`non_crop`) unconditionally; winsorize/flag `>=5x` intraday spread before training |
| **Unit Mismatch (`modal < ₹100/qtl`)** | `APMC Pune / Raddish` (`min=6, modal=13, max=20` x2); `Mapusa APMC / Papaya` (`min=10, modal=15, max=25` x2); `Diglipur / Raddish` (`min=20, modal=30, max=50`) | Suspected per-kg/per-piece reporting under `INR/quintal` because `validate_batch` omits `commodity_median_ref` | **Must quarantine/exclude** from quintal regression (causes >98% downside error bias & inflates `Radish` `CV` to `53.8%`, `Papaya` to `42.8%`) |
| **Unsplit Multi-Variety Intraday Jumps (`> 25%`)** | `Nizamabad APMC / Turmeric` (`2026-11-20` `Bulb=14,775` vs `Finger=23,755` -> `+60.8%`); `Warangal APMC / Turmeric` (`2026-11-23` `Bulb/FAQ=5,679` vs `Finger/FAQ=8,579` -> `+51.1%`) | Aggregating across `(variety, grade)` conflates distinct economic grades | Model `variety` & `grade` explicitly or stratify series strictly by `(commodity, market, variety, grade)` |

---

## 8. Crop-by-Crop Readiness Classification

No crop may be promoted merely because it has high row volume on a small cluster of dates (for example, `chickpea_chana` has 79 rows across only 4 days in 1 state — strictly **`EXPLORATORY`**). Applying the readiness thresholds defined in Section 9 crop by crop across all **55** canonical/raw audit groups yields:

| Readiness Level | Crop Count | Rows | Exact Members |
| :--- | :---: | :---: | :--- |
| **`TRAINING_READY`** | **0** | 0 | *(None — no crop spans `>= 365 days` across `>= 15` longitudinal mandi panels)* |
| **`PILOT_READY`** | **1** | 180 | `wheat` (60 dates, 170-day span, 4 states, 2 mandis with `>= 28` dates) |
| **`EXPLORATORY`** | **13** | 645 | `chickpea_chana` (79), `groundnut` (67), `pigeonpea_tur` (66), `cassava` (64), `ivy_gourd_tindora` (59), `potato` (56), `green_gram_moong` (54), `ridge_gourd` (52), `turmeric` (45), `radish` (32), `soybean` (25), `rice` (24), `maize` (22) |
| **`NOT_READY`** | **35** | 131 | `papaya` (30 — `unmapped` + ₹15/qtl outliers), `sapota_chikoo` (12), `pumpkin` (11 — `unmapped` + 1 date), `black_gram_urad` (8), `banana` (5), `mustard` (5), `onion` (5), `peas` (5), `coriander` (4), `coriander_leaves` (4), `kabuli_chana` (4), `linseed` (4), `garlic` (3), `lentil_masoor` (3), `pearl_millet` (3), `cabbage` (2), `carrot` (2), `chili_pepper` (2), `lathyrus_khesari` (2), `sesame_til` (2), plus **15** single-row crops/terms (`RAW:basil`, `RAW:buttery`, `amaranthus_greens`, `apple`, `bitter_gourd`, `copra`, `cucumber`, `elephant_foot_yam`, `fenugreek`, `ginger`, `green_beans`, `isabgol`, `kodo_millet`, `orange`, `sorghum`) |
| **`NON_CROP_EXCLUDED`** | **6** | 59 | `Firewood` (53), `Cow` (2), `Fish` (1), `Goat` (1), `Ox` (1), `She Buffalo` (1) — excluded from agricultural crop ML |

---

## 9. Recommended ML Training Thresholds

Explicit criteria governing crop promotion into pilot or full training workflows:

| Readiness Tier | Min Obs | Min Distinct Dates | Min Temporal Span | Min Crop-Mandi Panels (`>= 5` dates) | Missing / Ordering / Unit Integrity | Mapping Confidence |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **`NOT_READY`** | `< 20` *(or mapping unverified)* | `< 3` | Any | Any | Fails verified crop mapping or extreme sparsity | Unmapped / needs review |
| **`EXPLORATORY`** | `>= 20` | `>= 3` | Any | `0+` | Valid `min <= modal <= max`; unit anomalies documented | `verified` crop |
| **`PILOT_READY`** | `>= 100` | `>= 30` | `>= 90 days` (~1 season) | `>= 2` pairs (`>= 10` dates each) | Zero null prices; `>= 2` states; unit anomalies audited | `verified` crop (`>90%` rows) |
| **`TRAINING_READY`** | `>= 1,000` per crop *(or `>= 500` in global cohort)* | `>= 180` | `>= 365 days` (full annual seasonal cycle) | `>= 15` pairs (`>= 30` dates each across `>= 3` states) | `< 1%` unverified unit outliers; explicit `variety`/`grade` retention; `canonical_market_id` coverage documented | `100%` `verified` crop ID |

**Threshold Rationale:**
- **Distinct dates (`>= 180`) & span (`>= 365 days`):** Prevents purely cross-sectional multi-mandi snapshots (e.g., `chickpea_chana` with 79 rows across 4 dates) from qualifying as time-series predictors and forces exposure across Kharif, Rabi, and lean off-seasons.
- **Crop-mandi panel depth (`>= 15` pairs with `>= 30` dates):** Autoregressive lag/rolling features require repeated same-mandi history; single-date mandis (`77.0%` of current markets) cannot sustain lag computation.
- **Mapping & unit integrity:** Prevents silent poisoning from non-quintal unit slips (`Raddish` ₹13/qtl, `Papaya` ₹15/qtl) or ambiguous `unmapped` / `needs_review` slugs (`Papaya`, `Pumpkin`, mixed Green vs Red Chili).

---

## 10. Recommended Real-Data ML Architecture (Design Only — Not Implemented)

### 10.1 Why the Existing `CropPriceModel` (`R² = 0.9582`) Does NOT Prove Real-World Accuracy
Verified directly from `backend/services/ml_service.py` (`CropPriceModel.train_initial_model`, lines 148–202) and `backend/models/metadata_v2.joblib` (`{'MAE': 139.3, 'RMSE': 178.67, 'R2': 0.9582, 'samples': 1200, 'version': '2.0.0', 'last_updated': '2026-12-09T22:47:50.162068'}`):
1. **Deterministic Synthetic Data Generator:** Training data consists of **1,200** synthetic rows sampled uniformly over `rainfall [50, 2000]`, `temperature [10, 42]`, `demand [0.5, 1.5]`, `region_id [0..4]` where target price equals an analytical quadratic equation (`0.42 * (rainfall - 1000)**2 / 1000 ...`) plus small Gaussian noise `N(0, 65)`. Achieving `R² = 0.9582` on a smooth analytical formula with low variance simply shows a 100-tree Random Forest interpolated its own synthetic function.
2. **Non-Temporal Split:** It evaluates using shuffled `train_test_split(..., test_size=0.2, random_state=42)`, which checks interpolation within uniform bounds rather than forecasting unseen future dates.
3. **Hardcoded Multiplier Scaling:** At inference, crop differentiation relies exclusively on `CROP_BENCHMARKS_INR[crop_name] / 3300.0` (only **29** explicit crop benchmarks, with an ASCII character-sum hash fallback `1800 + (crop_hash % 45) * 110` for all other crops). It does not model actual market dynamics, varieties, arrival lags, regional mandi basis, or price seasonality.

### 10.2 Target Architecture for Phase 4 (Future Training After Expansion)

1. **Global Pooled Panel + Per-Crop Evaluation (Graduated by Readiness):**
   - Start with **crop-specific pilot models** for `wheat` (and `turmeric` at state/variety level once expanded), then migrate to a **global gradient-boosted tree model (`LightGBM` / `HistGradientBoostingRegressor`)** grouped within commodity families (Cereals, Pulses, Vegetables, Spices) with target normalization (`log(modal_price)` or crop-centered price residuals) so regional seasonal behavior shares signal across mandis without conflating distinct crops' rupee scales.
2. **Feature Set (Strictly Leak-Free, Causal at Forecast Origin `t`):**
   - **Identity / Structural Categoricals:** `canonical_crop_id`, `state`, `district`, `canonical_market_id` (or normalized market key), `variety`, `grade`. *(Never pool Bulb/Finger or FAQ/Grade Range silently.)*
   - **Calendar & Cyclical Seasonality:** `month` (`sin/cos`), `week_of_year` (`sin/cos`), harvest-window flags (Kharif/Rabi/Zaid), day-of-week.
   - **Lagged Autoregressive Price Features (strictly `t - k >= 1` within same `(crop, market, variety, grade)`):** `lag_1d`, `lag_7d`, `lag_14d`, `lag_30d`, rolling 7d/30d median & IQR, days-since-last-observation (`delta_days` — essential given irregular mandi holidays).
   - **Spatial Basis Anchor:** `state_lag7d_median` and `(mandi_median - state_median)` seasonal basis computed **strictly inside expanding training windows**.
   - **Weather Alignment:** Include lagged/cumulative rainfall and temperature anomalies **only after integrating verified historical weather archives aligned by `(latitude, longitude, arrival_date - lag_window)`**. Do NOT join single-point current `/weather` responses onto historical records.
3. **Validation & Temporal Splitting:**
   - Strictly **walk-forward / expanding-window time splits** (e.g., Train `t <= T0`, Gap/Embargo `>= horizon` days, Validation `T0 + h .. T1`, Holdout Test `> T1`). Zero random `train_test_split`.
4. **Mandatory Baselines:**
   - Every ML model must outperform: (a) **Last-observed mandi `(variety, grade)` price (Persistence Naive)**, and (b) **Rolling 14-day mandi median**. Report error improvement relative to baseline.
5. **Metrics & Stratified Reporting:**
   - Report **MAE (`INR/qtl`)**, **RMSE (`INR/qtl`)**, **MAPE (%)**, and **temporal out-of-sample `R²`**, broken down **per crop, per state, and by zero-spread vs variable-spread rows**.
6. **Calibrated Uncertainty Estimation:**
   - Replace Random Forest raw tree variance with **Conformalized Quantile Regression / Pinball Loss Quantiles (`q10`, `q50`, `q90`)** calibrated on a strictly held-out temporal calibration slice so prediction intervals carry measurable empirical coverage.

---

## 11. Limitations and Next Steps

1. **Extreme Short-Window Skew (Highest Blocker):** With **86.7%** of rows compressed into `2026-12-01..11` and **231** unbroken missing days between `2025-11-04` and `2026-06-24`, zero crops satisfy full-year seasonality (`>= 365 days`).
   - *Next Step:* Use partitioned `(date_from, date_to, state, commodity)` sweeps (starting with smaller daily/weekly complete partitions) on `wheat`, `chickpea_chana`, `pigeonpea_tur`, `soybean`, `rice`, `potato`, and `onion` across all **12 calendar months** until at least 15+ mandis per target crop have `>= 30` longitudinal dates across `>= 12` months.
2. **Unpassed Outlier Check & Unit Normalization:** `validate_batch()` does not pass `commodity_median_ref`, permitting `₹13–30/qtl` unit anomalies (`Raddish`, `Papaya`) into `market_observations`.
   - *Next Step:* Add verified per-crop median floor/ceiling checks in `validate_batch()` (without deleting raw payload audits) so suspected per-kg/per-piece rows route cleanly to `quarantined_records`.
3. **Unverified `Papaya` & `Pumpkin` Specs + Non-Crop Filtering:** Explicit quarantine/exclusion flags should keep `Firewood` and livestock (`Cow`, `Goat`, `Ox`, `Fish`, `She Buffalo`) out of agricultural price ML exports, while `Papaya` and `Pumpkin` registry rules are verified against `crops.json`.
4. **High Unmapped Mandi Rate (`98.5%` rows unresolved to `canonical_market_id`):** Only **15 of 1,015** rows carry a `canonical_market_id`, forcing future lag models to group on normalized `(state, district, market)` strings where spelling drift (e.g. `Keralam` vs `Kerala`, `APMC Baramati` vs `Baramati`) splits time series.
   - *Next Step:* Expand verified `(state, district, market)` alias mappings for the top recurring multi-date mandis (`Abohar APMC`, `Nawanshahar APMC`, `Nizamabad APMC`, `Warangal APMC`, MP/Maharashtra/TN major APMCs).

---

## Verification & Integrity Check

- **Model Artifacts (`.joblib`):** Unchanged (`crop_price_v2.joblib`: 13,148,337 bytes; `metadata_v2.joblib`: 136 bytes; `scaler_v2.joblib`: 967 bytes — timestamp `2026-12-09 22:47:50`).
- **Database Integrity:** Read-only URI mode (`?mode=ro`) used exclusively; total rows unchanged at **1,015** (`ingestion_runs`: 14, `quarantined_records`: 2, `rejected_records`: 0).
- **Git Discipline:** Zero commits, zero pushes, and zero history rewrites performed.

