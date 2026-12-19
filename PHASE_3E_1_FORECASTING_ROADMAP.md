# Phase 3E.1 — Real-World Crop Price Forecasting Roadmap

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Prerequisite Audit:** [`PHASE_3E_1_ML_READINESS_AUDIT.md`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3E_1_ML_READINESS_AUDIT.md)
**Policy Constraint:** Zero ML model retraining or FAOSTAT ingestion occurs until verified historical density and compliance gates are met.

---

## 1. Core Empirical Finding: Data Before Modeling
With only **`2` `(crop, market, variety, grade)` series >= 20 dates** (`Wheat @ Abohar APMC Other/FAQ`: `31` dates; `Wheat @ Nawanshahar APMC Medium/FAQ`: `29` dates) and **`0` crops >= 100 dates**, training a multi-crop production ML model today would overfit sparse cross-sectional snapshots and irregular multi-month gaps (`median = 2.0 dates/market`).

**Immediate verdict:** AgroPulse-AI must first build a **dense, anchored historical series collection + naive-baseline benchmarking harness** before promoting any tree-based ML model to production.

---

## 2. Candidate Series & Recommended First Pilot Scope

| Pilot Rank | Series (`Crop / Market / Variety / Grade`) | Observed Dates | Span | Canonical Market Linked? | Validation Feasibility | Required Next Data Step |
| :---: | :--- | :---: | :--- | :--- | :--- | :--- |
| **1** | `wheat` / **Abohar APMC** (Fazilka, Punjab) / `Other` / `FAQ` | `31` | `2026-05-04..2026-10-06` | No (`NULL`) | Exploratory walk-forward (`h=1` market event) | Link `canonical_market_id` + backfill `2024-01..2026-12` daily/weekly dates |
| **2** | `wheat` / **Nawanshahar APMC** (Nawanshahr, Punjab) / `Medium` / `FAQ` | `29` | `2026-05-04..2026-12-10` | No (`NULL`) | Exploratory walk-forward (`h=1` market event) | Link `canonical_market_id` + backfill `2024-01..2026-12` dates |
| **3** | `turmeric` / **Nizamabad APMC** (Nizamabad, Telangana) / `Finger` & `Bulb` / `Local` | `17` / `12` | `2026-11-18..2026-12-10` | **Yes** (`india_telangana_nizamabad_nizamabad-turmeric-yard`, coords verified + NASA POWER ingested!) | Short recent window — expand date window first | Backfill `2024–2026` Nizamabad arrival dates + NASA historical range |
| **4** | `wheat` (MP/UP cluster: `Badnawar APMC`, `Banthara APMC`, `Bijawar APMC`, `Begamganj APMC`) | `10–12` | `2025-11-04..2026-12-11` | No (`NULL`) | Training / exploratory after expansion | Expand exact-date historical partitions across 2024–2026 |

---

## 3. Leakage-Safe Target & Feature Architecture

### A. Formal Target Definition
- **Target `y(s, t_{k+1})`:** Observed `modal_price` (`INR/quintal`) at the next available market event `t_{k+1}` (initially `t_{k+1} - t_k <= 14` days so stale multi-month jumps are never treated as consecutive days) for homogeneous series `s = (canonical_crop_id, market_key, variety, grade)`.
- **Strict Cutoff Guarantee:** Every feature vector `X(s, t_k)` uses ONLY observations with `arrival_date <= t_k` (lagged prices `y(t_k), y(t_{k-1}), ...`), strictly lagged `NASA POWER` gridded weather (`<= t_k`), and strictly prior-period international benchmarks (`World Bank month <= t_k - 1 month`, `EC week <= t_k - 7 days`).
- **Leakage Prohibitions:**
  1. Never include same-day `min_price(t_{k+1})` or `max_price(t_{k+1})` as features (`NOT_SAFE_FOR_FORECASTING`).
  2. Never mix different `(variety, grade)` rows at `t_k` into another grade's prediction without explicit prefix aggregation lagged `<= t_k`.
  3. Never convert `World Bank USD/mt` or `EC EUR/tonne` into domestic INR mandi prices without an audited FX + freight/tariff basis.
  4. Never compute global standardization, missing-value imputation, or target encoding over the full timeline before splitting.

### B. Feature Readiness Tiers
- **`AVAILABLE_AND_VERIFIED`:** `canonical_crop_id`, normalized `variety`, `grade`, `state`, `district`, `market_key`.
- **`AVAILABLE_WITH_LIMITATIONS`:** Lagged `modal_price`, strictly shifted rolling volatility & historical intraday `(max - min)` spread, calendar/seasonality (once dense year-round span exists), NASA POWER gridded agroclimatology (needs coordinate linking + historical date backfill beyond `13` exact overlap rows), lagged World Bank / EC benchmarks.
- **`REQUIRES_NEW_DATA`:** Daily mandi arrival quantities (absent from both AGMARKNET schemas), verified market coordinates for `2,239` unlinked observed market tuples.
- **`NOT_SAFE_FOR_FORECASTING`:** Contemporaneous `min_price`/`max_price`, future rows, synthetic `demand` variable, hash-based `CROP_BENCHMARKS_INR` multiplier.

---

## 4. Validation Strategy & Progressive Modeling Ladder

1. **Temporal Validation Protocol (NO Random Splits):**
   - Use **expanding-window / walk-forward cross-validation** strictly ordered by `arrival_date`: train on `[t_0 .. T_cut]`, predict strictly `[T_cut + gap .. T_cut + window]`, step forward chronologically.
   - Require every candidate series `s` to have `>= 60–100` ordered market events across `>= 2` seasons before making out-of-sample generalization claims.
2. **Progressive Baseline Ladder (Simplest Model First):**
   - **Step 1 — Naive Persistence Baseline:** `y_hat(t_{k+1}) = modal_price(t_k)`.
   - **Step 2 — Rolling Moving Average (`k = 3, 5` events) & Exponential Smoothing:** Simple local trend benchmark.
   - **Step 3 — Seasonal Naive (only after >= 12 months dense history):** Prior-year same-month/week benchmark.
   - **Step 4 — Interpretable Linear / Tree Regressors (`Ridge`, `HistGradientBoostingRegressor` / `LightGBM`):** Evaluate lag + weather + macro features **only if** walk-forward `MAE`, `RMSE`, and `MASE` beat Step 1 (`MASE < 1.0`) consistently across folds! Random Forest is **not** assumed optimal by default.
3. **Evaluation Metrics:** Report **MAE (`INR/quintal`)**, **RMSE (`INR/quintal`)**, **sMAPE (%)**, and **MASE (Mean Absolute Scaled Error vs Naive Persistence)** alongside out-of-sample fold counts and gap distributions.

---

## 5. Recommended Next Implementation Phases

- **Phase 3E.2 — Targeted Historical Series Densification & Market-Coordinate Linkage (Data Only, No Model Training):**
  1. Link top active AGMARKNET markets (`Abohar APMC`, `Nawanshahar APMC`, MP/UP wheat belt, Telangana/MH turmeric/cotton/pulses yards) to `agricultural_markets.market_id` with verified coordinates.
  2. Use the resumable AGMARKNET engine to collect dense historical dates (`2024–2026`) specifically for `wheat`, `turmeric`, `onion`/`tomato`/`potato`/`maize`/`chickpea_chana`/`soybean` across anchor mandis until multiple series exceed `100+` distinct chronological dates.
  3. Backfill matching `NASA POWER` gridded agroclimatology windows (`<= 31`-day safe chunks) strictly for those verified anchor markets.
- **Phase 3E.3 — Offline Walk-Forward Baseline & Feature Harness (No Production Replacement Until Validated):**
  Build reproducible Python walk-forward evaluation (`Naive` -> `Rolling Mean` -> `HistGradientBoosting` / `Ridge`) on verified anchor series, measuring `MAE`, `RMSE`, `sMAPE`, and `MASE` without replacing `crop_price_v2.joblib` until an independently audited model beats naive baselines cleanly.
