# Phase 3E.5 — Multi-Market Wheat Expansion & Multi-Horizon Statistical Benchmarking Report

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Branch / Initial HEAD:** `main` @ `860f8d2d77a8be6c48fac80561676e3c4cd870e0`

---

## Mandatory Final Safety Status

- `REAL_MARKET_DATA_ONLY = TRUE`
- `SYNTHETIC_PRICE_GENERATION = PROHIBITED`
- `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Executive Summary & Empirical Answers

Phase 3E.5 verified, linked, and acquired official AGMARKNET Wheat history (`35985678-0d79-46b4-9ed6-6f13308a1d24`) across four Madhya Pradesh / Uttar Pradesh APMC markets (**Badnawar APMC**, **Banthara APMC**, **Bijawar APMC**, **Begamganj APMC**), expanding active real-world market records from **`10,152 -> 12,427` (`+2,275` verified Wheat rows)**, and benchmarked pure statistical baselines (`naive_last`, `rolling_mean_3`, `rolling_mean_5`, `rolling_mean_7`) across observation horizons **`h=1`**, **`h=3`**, and **`h=7`** without raw cross-market price pooling or complex ML models.

1. **Does wheat forecasting generalize across markets?** **YES.** Across `8` `STRONGER_CANDIDATE` Wheat series (`>= 100` dates) in MP & UP, `rolling_mean_3` achieves `1.22%` MdAPE (`₹49.81` unweighted MAE) at `h=1` vs `3.75%` MdAPE on Nizamabad Turmeric, outperforming `naive_last` on `5/8` (`h=1`), `6/8` (`h=3`), and `7/8` (`h=7`) series.
2. **Do `h=3` and `h=7` remain useful or collapse?** They **degrade smoothly and stay operationally useful** across the 8 anchor Wheat series: unweighted mean `rolling_mean_3` MAE moves from `₹49.81` (`1.22%` MdAPE, `medCal=1.0d`) at `h=1` -> `₹58.84` (`1.53%`, `medCal=3–5d`) at `h=3` -> `₹70.99` (`1.96%`, `medCal=7–13d`) at `h=7`. At `h=7`, `rolling_mean_3` outperforms `naive_last` with non-zero-crossing 95% block-bootstrap CIs on **`6/8` series** because smoothing cancels single-day mandi noise.
3. **Do rolling averages remain competitive outside Nizamabad?** **YES for higher-volume FAQ benchmarks (`rolling_mean_3/5/7`), while MSP-flat or step-priced Non-FAQ sub-series (`Bijawar Wheat Non-FAQ`, `Banthara Medium FAQ`) favor `naive_last`.** Thus, a future Statistical Baseline Service should select per-series between `rolling_mean_3` and `naive_last` using walk-forward validation rather than hardcoding a single rule globally.

---

## 2. Exact Source Verification (`PHASE_3E_5_MARKET_SOURCE_COVERAGE.json`)

Re-querying `35985678-0d79-46b4-9ed6-6f13308a1d24` with exact `filters[Commodity]=Wheat` confirmed that the Phase 3E.2 preliminary numbers (`554, 708, 627, 829`) are indeed exact **Wheat-only** counts for `<Name> APMC` (`2025-11-01..2026-12-18`), distinct from all-commodity market totals and historical pre-Nov-2025 non-APMC market names:

| Market Name | State / District | Exact `Wheat` API Total (`APMC`) | All-Commodity API Total | Exact `APMC` Date Span | Within-Batch Same-Date-Var-Grade Dups/Conflicts | Separate Legacy Non-APMC Name (`Not Merged`) |
| :--- | :--- | :---: | :---: | :--- | :---: | :--- |
| `Badnawar APMC` | MP / Dhar | **`554`** (`343` dates) | `4,175` | `2025-11-01..2026-12-18` | `28` (`28` price conflicts) | `Badnawar` (`5,703` Wheat, `2007..2025-11-01`) |
| `Banthara APMC` | UP / Lucknow | **`708`** (`360` dates) | `4,507` | `2025-11-01..2026-12-17` | `137` (`13` ident + `65+` conflicts) | `Banthara` (`1,544` Wheat, `2017..2024-11-20`) |
| `Bijawar APMC` | MP / Chhatarpur | **`627`** (`312` dates) | `1,528` | `2025-11-01..2026-12-18` | `135` (`45` conflicts) | `Bijawar` (`1,964` Wheat, `2018..2022-06-10`) |
| `Begamganj APMC` | MP / Raisen | **`829`** (`290` dates) | `5,523` | `2025-11-01..2026-12-18` | `240` (conflicting daily lots) | `Begamganj` (`5,716` Wheat, `2007..2025-11-04`) |

- **Unavailable Window Documentation:** Querying `<Name> APMC` over `2024-01-01..2025-10-31` yields `0` rows because AGMARKNET transitioned portal market identifiers to `<Name> APMC` on `2025-11-01`. Legacy non-APMC rows were strictly NOT merged.

---

## 3. Authoritative Market Identity & Acquisition Counts (`PHASE_3E_5_MARKET_LINKAGE_AUDIT.json`)

All four markets matched exact `agmarknet_verified = 1` entries in `agricultural_markets` and valid `geoboundaries_gbopen` LGD district polygons (`coordinates = district_centroid`):

- `Badnawar APMC` -> `IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc` (`IN_LGD_DT_403` Dhar, `(22.576365, 75.0949)`): Pass 1+2 fetched `554`, accepted `526`, **inserted `514`**, skipped `39` duplicates, **`1` quarantined** (`2026-05-02`: intraday spread `23.0..2570.0`, `ratio > 20x`), linked `528` total observations. Idempotency rerun (`100` rows): **`0` inserted, `0` updated, `100` duplicates**.
- `Banthara APMC` -> `IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc` (`IN_LGD_DT_162` Lucknow, `(26.8305, 80.88996)`): Pass 1+2 fetched `708`, accepted `643`, **inserted `628`**, skipped `80` duplicates, linked `645` total observations.
- `Bijawar APMC` -> `IN_AGMARKNET_madhya_pradesh_chhatarpur_bijawar_apmc` (`IN_LGD_DT_398` Chhatarpur, `(24.759255, 79.71069)`): Pass 1+2 fetched `627`, accepted `582`, **inserted `561`**, skipped `66` duplicates, linked `584` total observations.
- `Begamganj APMC` -> `IN_AGMARKNET_madhya_pradesh_raisen_begamganj_apmc` (`IN_LGD_DT_421` Raisen, `(23.26509, 78.07946)`): Pass 1+2 fetched `829`, accepted `590`, **inserted `572`**, `1` updated at partition boundary, skipped `256` duplicates, linked `594` total observations.
- **Total Active DB (`market_observations`):** `10,152 -> 12,427` (`+2,275` verified records; `0` rejected; `1` quarantined).

---

## 4. Multi-Horizon (`h=1, 3, 7`) Statistical Benchmarks & Cross-Market Comparison (`PHASE_3E_5_CROSS_MARKET_COMPARISON.json`)

Using uniform `initial_training_window = 30` across all Wheat series (`W=60` on Nizamabad Turmeric anchors), excluding any path containing an individual step gap `> 14` days, and requiring `min_eval_predictions >= 20`:

### A. Wheat `STRONGER_CANDIDATE` (`8` MP/UP Series, Zero Pooling)
- **At `h = 1` (`medCal = 1.0d`):** Mean Naive MAE `₹52.81` (`1.16%` MdAPE) vs Mean `rm3` MAE **`₹49.81`** (`1.22%` MdAPE, MASE `1.62`); `rm3` beats Naive on **`5/8`** (`CI95` excludes zero on **`2/8`**).
  - Leaders: `Badnawar Wheat FAQ` (`rm3=89.01` vs `naive=103.52`, `+14.01%`, `CI=[-23.94,-6.08]`, `rm7=88.22`), `Bijawar Mill Quality FAQ` (`39.42` vs `45.08`, `+12.55%`, `CI=[-11.68,-0.38]`), `Begamganj Wheat Non-FAQ` (`56.29` vs `61.30`, `+8.19%`), `Begamganj Wheat FAQ` (`59.70` vs `63.36`, `+5.78%`), `Banthara Dara FAQ` (`48.89` vs `50.04`, `+2.29%`).
  - Step-regime Naive winners: `Bijawar Mill Quality Non-FAQ` (`naive=30.69` vs `rm3=33.19`), `Bijawar Wheat Non-FAQ` (`21.91` vs `23.88`), `Banthara Other FAQ` (`46.57` vs `48.11`).
- **At `h = 3` (`medCal = 3.0d–5.0d`):** Mean Naive MAE `₹62.70` (`1.56%`) vs Mean `rm3` MAE **`₹58.84`** (`1.53%`, MASE `2.00`); `rm3` beats Naive on **`6/8`** (**`5/8` with 95% block-bootstrap CIs strictly `< 0`**: `Badnawar Wheat FAQ`, `Banthara Dara FAQ`, `Bijawar Mill Quality FAQ`, `Begamganj Wheat Non-FAQ`, `Begamganj Wheat FAQ`).
- **At `h = 7` (`medCal = 7.0d–13.0d`):** Mean Naive MAE `₹76.69` (`2.14%`) vs Mean `rm3` MAE **`₹70.99`** (`1.96%`, MASE `2.63`); `rm3` beats Naive on **`7/8`** (**`6/8` with 95% block-bootstrap CIs strictly `< 0`**, adding `Bijawar Mill Quality Non-FAQ` `+6.49%`, `CI=[-8.07,-0.40]`).

### B. Wheat `MODERATE` (`4` Series: `Badnawar Lokwan`, `Banthara Medium`, `Abohar Other`, `Nawanshahar Medium`)
- High heterogeneity due to gaps (`24d–67d`) and MSP flatness: at `h=3`, `Banthara Medium FAQ` favors `naive_last` (`9.47` vs `rm3=11.89`), while `Nawanshahar Medium` (`47.84` vs `69.29`) and `Badnawar Lokwan` (`84.42` vs `136.02`) favor `rolling_mean_3`. At `h=7`, all 4 `MODERATE` series' 95% CIs cross zero or favor `naive` (`0/4` `CI95` exclusions -> `INSUFFICIENT_EVIDENCE`).

### C. Nizamabad Turmeric Reference (`2` Series, `W=60`)
- Error grows cleanly (`826.21 -> 1030.95 -> 1324.22 INR/qtl`; `3.75% -> 5.21% -> 6.47%` MdAPE), with `rolling_mean_3` / `rolling_mean_5` edging `naive_last` on `2/2` series at every horizon (though wide volatility keeps 95% CIs spanning zero).

---

## 5. Data Integrity, Tests & Protected Hashes (`PHASE_3E_5_DATA_INTEGRITY_REPORT.json`)

- **Pre-3E.5 Verified Backup:** `backend/data/agropulse_market.db.pre_3e5_backup.db` (`SHA-256: EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`, `PRAGMA integrity_check = ok`).
- **Post-3E.5 Production DB (`agropulse_market.db`):** `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, `0` composite duplicates across `12,427` rows, authorized SHA-256 `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`.
- **Protected Hashes *(100% Unchanged)*:**
  - `crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`
- **Tests:** `4/4` new Phase 3E.5 offline tests + **`87/87` full backend unittest suite OK** (`exit 0`).

---

## 6. Evidence-Based Recommendation for Next Phase (Phase 3E.6)

The multi-market, multi-horizon (`h=1, 3, 7`) evidence proves that **`rolling_mean_3` and `naive_last` generalize reliably across verified MP/UP Wheat markets** (`< 2%` MdAPE even 7 observations ahead, with `6/8` `STRONGER_CANDIDATE` Wheat series showing consistent 95%-CI improvements over naive at `h=7`), **and** that optimal choice (`rolling_mean_3` vs `naive_last`) depends on series microstructure (FAQ smoothed vs Non-FAQ/MSP stepped).

**Recommended Phase 3E.6:** Build an **honest, provenance-first Statistical Baseline Forecasting Service (`RollingBaselineForecaster`)** in the backend (and optional isolated read-only comparison view/API if desired, without replacing legacy `v2.0.0` silently!) that serves real-world historical statistical forecasts (`h=1, 3, 7`, empirical walk-forward MAE/MdAPE intervals, explicit `SYNTHETIC_DEMO` vs `REAL_STATISTICAL_BASELINE` separation, and automatic fallback to `INSUFFICIENT_DATA` on sparse markets like `<50` observations).
