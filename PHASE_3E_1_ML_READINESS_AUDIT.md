# Phase 3E.1 — Real-World Crop Price Forecasting Readiness Audit

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Branch / Initial HEAD:** `main` @ `9dd15cbf9d0a2d30064dc09c831ce271545149a2`
**Execution Mode:** Strict Read-Only ML & Dataset Audit (`?mode=ro` SQLite, zero DB/model/code changes)

---

## Mandatory Final Status Block

- **`ML_READINESS_AUDIT = COMPLETED`**
- **`PRODUCTION_DATABASE_MODIFIED = FALSE`**
- **`MODEL_RETRAINING = NOT_AUTHORIZED`**
- **`MODEL_FILES_MODIFIED = FALSE`**
- **`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`**
- **`FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`**
- **`LIVE_EXTERNAL_IMPORTS = NOT_EXECUTED`**

---

## 1. Executive Answers to the Six Audit Questions

1. **Which crops have sufficient real historical price observations?**
   - **Zero** crops out of `198` currently reach `STRONGER_CANDIDATE` (`>= 100` distinct observation dates) because the entire database only spans **`90` distinct arrival dates** (`2024-06-06` to `2026-12-11`).
   - Only **`wheat`** qualifies as `MODERATE` (`4,503` rows, `74` unique dates, `max_gap_days = 302`) and **`turmeric`** qualifies as `LIMITED` (`79` rows, `22` unique dates, `max_gap_days = 879`). **`59` crops** are `EXPLORATORY` (`< 20` dates), and **`137` canonical crops** have **`0` observations**.
2. **Which markets and geographic regions have usable historical coverage?**
   - Only **`2` crop × market × variety × grade series** reach `>= 20` distinct dates (`wheat` at **Abohar APMC, Fazilka, Punjab** `Other/FAQ` = `31` dates; `wheat` at **Nawanshahar APMC, Punjab** `Medium/FAQ` = `29` dates). Next strongest is **Nizamabad APMC, Telangana** (`turmeric` `Finger/Local` = `17` dates, `Bulb/Local` = `12` dates). Out of `2,276` observed AGMARKNET `(state, district, market)` tuples, median depth is **`2.0` dates/market** and `695` markets have only **`1`** observation.
3. **Which features can legitimately be used for forecasting?**
   - Only features strictly realized **before or at** prediction cutoff `t`: lagged `modal_price` (`t-1`, `t-2`, ...), strictly shifted rolling price / `(max - min)` spread stats (`<= cutoff_t`), crop/variety/grade/market identifiers, deterministic calendar encodings, and strictly lagged external context. Contemporaneous `min_price`, `max_price`, same-day/future market rows, and synthetic `demand` / hash tiers are strictly prohibited (**`NOT_SAFE_FOR_FORECASTING`**). Arrival quantities do **not** exist in either AGMARKNET source schema (`arrival_quantity_available_in_db = false`).
4. **Can weather and external benchmark data be aligned without introducing leakage?**
   - Architecturally yes using strict cutoff-lagged joins (`weather <= cutoff_t`, World Bank prior completed month, EC prior completed ISO week), **but empirically severely restricted right now**: NASA POWER covers only `5` markets × `14` days (`2026-11-15..2026-11-28`, `560` rows), yielding just **`13` exact `(canonical_market_id, arrival_date)` matches** out of `9,642` market rows (and `9,441` of `9,642` rows lack a linked `canonical_market_id`).
5. **What forecasting horizons are supportable today?**
   - **Exploratory `h = 1` next-observed-market-day forecasting** ONLY on the top `2–4` densest series (`Abohar APMC` Wheat `31` dates, `Nawanshahar APMC` Wheat `29` dates, `Nizamabad APMC` Turmeric `17`/`12` dates) using simple naive/rolling baselines and tiny chronological splits (`NO` multi-week or multi-season ML generalization claim is supportable yet).
6. **What additional data is needed before a reliable real-world ML model can be trained?**
   - Targeted dense chronological backfill (`>= 100–250+` consecutive/frequent market days over `12–24+` months) for anchor `(crop, market, variety, grade)` series, mandi-to-`canonical_market_id` entity resolution for `2,239` unlinked market tuples, matching NASA POWER historical coordinate backfills, and arrival quantity ingestion where supported.

---

## 2. Real-World Market Dataset Audit (`market_observations`)

Verified via read-only `?mode=ro` queries in [`PHASE_3E_1_CROP_DATASET_COVERAGE.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_CROP_DATASET_COVERAGE.json) and [`PHASE_3E_1_MARKET_TEMPORAL_COVERAGE.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_MARKET_TEMPORAL_COVERAGE.json):

| Metric | Verified Value | Audit Notes |
| :--- | :--- | :--- |
| **Total Observations** | **`9,642`** | `9,592` historical (`35985678-...`) + `50` daily (`9ef84268-...`); `100%` `verified_official` |
| **Arrival Date Span & Density** | `2024-06-06` to `2026-12-11` (`90` distinct dates) | Sparse multi-month clusters (`2024-06` = `3,314`; `2025` = `1,947`; `2026` = `4,381`) |
| **Currency & Price Unit** | `100%` **`INR/quintal`** (`0` violations) | Zero missing prices; `0` violations of `min_price <= modal_price <= max_price`; range `300.0..100,000.0` (median `2,575.0`) |
| **Crops Covered** | **`61`** of `198` canonical crops observed (`137` have `0` rows) | Plus `61` rows with `canonical_crop_id IS NULL` (`unmapped/needs review`) |
| **Geographic & Market Coverage** | `20` states, `378` state-district pairs, `2,276` source `(state, district, market)` tuples (`2,210` market names) | **Only `28` `canonical_market_id`s (`37` tuples, `201` rows)** linked to `agricultural_markets`; `9,441` rows unlinked (`canonical_market_id IS NULL`) |
| **Variety / Grade Same-Day Multiplicity** | **`971`** groups (`1,348` extra rows) share `(date, state, district, market, crop)` | Distinct varieties/grades (`34` varieties in Wheat) MUST NOT be blindly averaged or mixed across train/test cutoffs |
| **Market Sparsity** | Median **`2.0` rows** & **`2.0` dates** per market (`695` single-row markets) | Only `26` markets have `>= 20` rows; **`0` markets** have `>= 50` rows |
| **Arrival Quantity Field** | **ABSENT (`false`)** | Neither `market_observations` nor raw AGMARKNET JSON payloads (`raw_payload_json`) contain arrival tonnage |

---

## 3. Preliminary Screening Classification (`198`-Crop Reconciliation)

*Disclaimer: Thresholds below (`EXPLORATORY <20`, `LIMITED 20–49`, `MODERATE 50–99`, `STRONGER_CANDIDATE >=100` distinct dates) are preliminary screening buckets only — NOT proof of ML sufficiency without series continuity and market depth.*

| Screening Category | Crop Count | Key Crops & Series Caveats |
| :--- | :---: | :--- |
| **`STRONGER_CANDIDATE`** (`>= 100` dates) | **`0`** | None (entire dataset only covers `90` distinct dates). |
| **`MODERATE`** (`50–99` dates) | **`1`** | **`wheat`** (`4,503` obs, `74` dates, `max_gap=302d`, `1,164` markets, max single series `31` dates at `Abohar APMC`). |
| **`LIMITED`** (`20–49` dates) | **`1`** | **`turmeric`** (`79` obs, `22` dates, `max_gap=879d`, `23` markets, top series `17` dates at `Nizamabad APMC`). |
| **`EXPLORATORY`** (`1–19` dates) | **`59`** | Top volume: `cassava` (`963` obs / `11` dates), `chickpea_chana` (`674` / `8`), `groundnut` (`253` / `8`), `pigeonpea_tur` (`195` / `8`), `maize` (`227` / `7`), `mustard` (`134` / `6`), `potato` (`125` / `6`), etc. Unsuitable for time-series forecasting today. |
| **`ZERO_OBSERVATIONS`** | **`137`** | Preserved in the `198`-crop canonical registry with `0` observations. |

---

## 4. Target Variable, Leakage Audit & Synthetic Model Findings

Detailed in [`PHASE_3E_1_TARGET_AND_LEAKAGE_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_TARGET_AND_LEAKAGE_AUDIT.json):
- **Recommended Target:** **`modal_price` (`INR/quintal`)** for next available market event (`h = 1` within bounded gap `<= 14` days initially) scoped by homogeneous series `(canonical_crop_id, market_key, variety, grade)`. `min_price` and `max_price` describe the *same* trading event as `modal_price` and are strictly excluded from prediction-time inputs (**`NOT_SAFE_FOR_FORECASTING`**).
- **Existing Random Forest `v2.0.0` (`backend/services/ml_service.py` + `metadata_v2.joblib`):**
  - Inspected directly: `MAE = 139.3`, `RMSE = 178.67`, **`R² = 0.9582`**, `samples = 1,200`, `features = ["rainfall", "temperature", "demand", "region_id"]`.
  - **Provenance & Limitation:** Trained on `1,200` synthetic samples generated from `np.random.default_rng(42)` and a deterministic quadratic formula, evaluated via random `80/20` `train_test_split`, then multiplied at inference by a hardcoded `29`-crop dictionary (`CROP_BENCHMARKS_INR`) or ASCII hash fallback (`crop_base / 3300.0`). **`R² = 0.9582` reflects synthetic curve fitting ONLY and MUST NOT be represented as real-world forecasting accuracy.**

---

## 5. External Dataset Alignment Readiness

Verified in [`PHASE_3E_1_EXTERNAL_FEATURE_READINESS.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_EXTERNAL_FEATURE_READINESS.json):
- **NASA POWER (`560` rows, `5` verified markets, `14` days `2026-11-15..2026-11-28`, `8` parameters):** Strictly gridded satellite/reanalysis agroclimatology (`is_direct_station_measurement = False`, `0` ground sensors). Overlaps `136` AGMARKNET rows across those `5` markets overall and **only `13` exact `(market_id, arrival_date)` pairs** today (`AVAILABLE_WITH_LIMITATIONS`).
- **World Bank Pink Sheet (`2,836` rows, `36` series, `2020-01-01..2026-11-30`, monthly `USD/mt` & `USD/kg`):** `15` mapped canonical crops (`9` overlap observed AGMARKNET crops: `banana`, `cotton`, `groundnut`, `maize`, `orange`, `rice`, `sorghum`, `soybean`, `wheat`), `11` processed oil/meal/sugar derivatives unmapped. Appropriate **only** as prior-month lagged global macro context without USD->INR target conversion (`AVAILABLE_WITH_LIMITATIONS`).
- **EC Agri-Food (`2,269` rows, `5` EU countries `DE/ES/FR/IT/PL`, `7` marketing stages, `2026-01-05..2026-12-06`, weekly `EUR/tonne`):** `3` mapped canonical crops (`barley`, `maize`, `wheat`, `2` overlapping AGMARKNET), `8` unmapped/excluded (`Durum wheat`, oats/rye/triticale/bran variants). Appropriate **only** as separate EU international wholesale context (`AVAILABLE_WITH_LIMITATIONS`).

---

## 6. Cross-Deliverable Links & Baseline Protection
- Deliverables created: [`PHASE_3E_1_ML_READINESS_AUDIT.md`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_ML_READINESS_AUDIT.md), [`PHASE_3E_1_CROP_DATASET_COVERAGE.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_CROP_DATASET_COVERAGE.json), [`PHASE_3E_1_MARKET_TEMPORAL_COVERAGE.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_MARKET_TEMPORAL_COVERAGE.json), [`PHASE_3E_1_EXTERNAL_FEATURE_READINESS.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_EXTERNAL_FEATURE_READINESS.json), [`PHASE_3E_1_TARGET_AND_LEAKAGE_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_TARGET_AND_LEAKAGE_AUDIT.json), [`PHASE_3E_1_FORECASTING_ROADMAP.md`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_FORECASTING_ROADMAP.md).
- Production SQLite (`agropulse_market.db`), `.joblib` models, and `.env` hashes remain bit-for-bit unchanged.
