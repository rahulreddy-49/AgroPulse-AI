# Phase 3E.4 — Residual Forecasting & Controlled Weather Ablation Report

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Branch / Initial HEAD:** `main` @ `571e389e7ef54de24f89b009f0994b2aa0c7a82e`

---

## Mandatory Final Safety Status

- `REAL_WORLD_OBSERVATIONS_ONLY = TRUE`
- `SYNTHETIC_PRODUCTION_DATA = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `PRODUCTION_DATABASE_MODIFIED = FALSE`
- `PRODUCTION_MODEL_MODIFIED = FALSE`
- `PRODUCTION_INFERENCE_MODIFIED = FALSE`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`

---

## 1. Executive Verdict & Key Answers

Phase 3E.4 evaluated residual-target forecasting (`naive_last_residual` and `rolling_mean_3_residual`) and controlled NASA POWER agroclimatology ablations (`W0..W4`) across the exact paired Phase 3E.3 evaluation origins for the two isolated Nizamabad Turmeric series (`Finger / Local`, `159` folds; `Bulb / Local`, `150` folds).

1. **Residual modeling vs Direct-Price Random Forest:** Residual modeling decisively outperformed Phase 3E.3's direct-price `RandomForestRegressor` (`872.38 -> 716.62` on Finger; `1055.08 -> 887.03` on Bulb), confirming that forecasting residual adjustments avoids tree-extrapolation failure.
2. **Residual models vs `naive_last` (`740.42` Finger / `1033.93` Bulb):** Regularized linear residual models (`ridge_a1` on `naive_last_residual` and `ridge_a1`/`ridge_a10`/`ridge_a100` on `rolling_mean_3_residual`) beat `naive_last` on both series in aggregate MAE.
3. **Residual models vs `rolling_mean_3` (`723.39` Finger / `929.03` Bulb):** **NO model achieves a statistically consistent or fold-reliable improvement over `rolling_mean_3`.** Although `ridge_a1` (`naive_last_residual`) edges `rolling_mean_3` slightly (`+0.94%` Finger, `+3.59%` Bulb) and `ridge_a10` (`rolling_mean_3_residual`) reaches `+4.52%` on Bulb (`-0.43%` worse on Finger), **only `46.7%–55.3%` of folds improve**, monthly performance flips signs across seasons, and **100% of 7-fold circular moving-block bootstrap 95% confidence intervals cross zero** -> verdict **`INSUFFICIENT_EVIDENCE`**.
4. **Weather value & operational admissibility (`W1..W4`):** **Gridded NASA POWER weather features degraded or failed to improve Ridge residual forecasts relative to price-only `W0`** across every configuration, and historical per-day publication timestamps do not exist (`weather_timing_verified = False`). **`W0` remains the ONLY operationally admissible configuration** (`W1..W4` are exploratory only).
5. **Evidence verdict for next phase:** Keep **`rolling_mean_3`** as the strongest honest operational baseline (`zero_residual`), do **NOT** promote residual ML models to production, and prioritize expanding multi-year historical market coverage & market-specific supply signals before pursuing heavier ML architectures.

---

## 2. Phase 3E.3 Baseline Reproduction (`baseline_reproduction.json`)

Replayed Phase 3E.3 from read-only SQLite (`EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`) and verified bit-for-bit fold and metric match (`reproduced_exact_folds = True`, `reproduced_exact_metrics = True`):

| Series ID | Eval Folds | Naive MAE (`INR/qtl`) | Rolling Mean 3 MAE | Direct RF MAE | Zero-Residual Check |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `turmeric_nizamabad_finger_local` | `159` | `740.4214` | `723.3857` | `872.3790` | Exact (`<= 1e-4`) |
| `turmeric_nizamabad_bulb_local` | `150` | `1033.9333` | `929.0311` | `1055.0813` | Exact (`<= 1e-4`) |

---

## 3. Residual Target Distribution Stability (`PHASE_3E_4_RESIDUAL_MODEL_METRICS.json`)

Predicting residuals reduced target standard deviation substantially compared to raw `modal_price` levels across all `<= 14`-day transitions:

- **Finger / Local (`raw_price_stdev = 3146.21`):**
  - `naive_last_residual` (`218` transitions): mean `14.45`, median `-9.50`, stdev `1148.87` (**`-63.48%`** vs raw), range `[-5450.0, +4650.0]`.
  - `rolling_mean_3_residual` (`216` transitions): mean `28.80`, median `12.17`, stdev `1034.85` (**`-67.11%`** vs raw), range `[-4183.33, +3316.33]`.
- **Bulb / Local (`raw_price_stdev = 2871.12`):**
  - `naive_last_residual` (`209` transitions): mean `16.12`, median `-20.00`, stdev `1500.79` (**`-47.73%`** vs raw), range `[-7666.0, +6210.0]`.
  - `rolling_mean_3_residual` (`207` transitions): mean `20.01`, median `84.00`, stdev `1259.61` (**`-56.13%`** vs raw), range `[-6973.67, +2815.0]`.

---

## 4. Price-Only (`W0`) Residual Benchmark Results & Paired Fold Comparison

### A. Nizamabad Turmeric — `Finger / Local` (`159` paired folds, `2026-03-11..2026-12-18`)
| Formulation | Model | MAE | RMSE | MASE | MdAPE | vs `rm3` MAE | Folds Improved | Bootstrap 95% CI (Mean Paired Diff) | Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `rm3_residual` | `zero_residual` (`rm3`) | `723.39` | **`1036.03`** | `1.1911` | **`3.08%`** | `0.00%` | — | `[0.00, 0.00]` | `REFERENCE_BASELINE` |
| `rm3_residual` | `ridge_a1` | `720.20` | `1053.97` | `1.1859` | `3.17%` | `+0.44%` | `51.57%` | `[-58.56, +45.67]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `rm3_residual` | `ridge_a10` | `726.52` | `1046.65` | `1.1963` | `3.18%` | `-0.43%` | `50.94%` | `[-44.15, +49.07]` | `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3` |
| `rm3_residual` | `ridge_a100` | `723.21` | `1037.55` | `1.1908` | `3.37%` | `+0.02%` | `49.06%` | `[-29.73, +28.87]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `rm3_residual` | `rf_residual_d3` | `742.23` | `1089.63` | `1.2221` | `3.11%` | `-2.60%` | `50.31%` | `[-26.55, +63.81]` | `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3` |
| `naive_residual` | `zero_residual` (`naive`) | `740.42` | `1160.39` | `1.2192` | `3.16%` | `-2.36%` | `50.31%` | `[-56.57, +98.65]` | `REFERENCE_BASELINE` |
| `naive_residual` | `ridge_a1` | **`716.62`** | `1052.93` | **`1.1800`** | `3.22%` | `+0.94%` | `52.20%` | `[-63.12, +42.68]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `naive_residual` | `ridge_a10` | `716.89` | `1052.83` | `1.1804` | `3.16%` | `+0.90%` | `50.94%` | `[-61.88, +48.17]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `naive_residual` | `rf_residual_d3` | `823.15` | `1202.04` | `1.3554` | `3.64%` | `-13.79%` | `40.88%` | `[+10.29, +182.75]` | `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3` |

### B. Nizamabad Turmeric — `Bulb / Local` (`150` paired folds, `2026-03-09..2026-12-18`)
| Formulation | Model | MAE | RMSE | MASE | MdAPE | vs `rm3` MAE | Folds Improved | Bootstrap 95% CI (Mean Paired Diff) | Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `rm3_residual` | `zero_residual` (`rm3`) | `929.03` | `1376.87` | `1.3188` | **`4.43%`** | `0.00%` | — | `[0.00, 0.00]` | `REFERENCE_BASELINE` |
| `rm3_residual` | `ridge_a1` | `893.89` | `1343.62` | `1.2689` | `4.64%` | `+3.78%` | `49.33%` | `[-113.25, +27.24]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `rm3_residual` | `ridge_a10` | **`887.03`** | **`1331.86`** | **`1.2591`** | `4.54%` | **`+4.52%`** | `49.33%` | `[-113.40, +15.84]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `rm3_residual` | `ridge_a100` | `896.78` | `1340.02` | `1.2730` | `4.49%` | `+3.47%` | `46.67%` | `[-80.91, +9.51]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `rm3_residual` | `rf_residual_d3` | `950.24` | `1416.37` | `1.3489` | `5.04%` | `-2.28%` | `46.67%` | `[-36.83, +79.15]` | `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3` |
| `naive_residual` | `zero_residual` (`naive`) | `1033.93` | `1659.44` | `1.4677` | `4.65%` | `-11.29%` | `48.00%` | `[-18.67, +224.40]` | `REFERENCE_BASELINE` |
| `naive_residual` | `ridge_a1` | `895.67` | `1348.03` | `1.2714` | `4.50%` | `+3.59%` | `50.00%` | `[-111.39, +29.03]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `naive_residual` | `ridge_a10` | `900.30` | `1377.18` | `1.2780` | `4.50%` | `+3.09%` | `55.33%` | `[-112.12, +36.81]` | `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` |
| `naive_residual` | `rf_residual_d3` | `1039.58` | `1618.63` | `1.4757` | `4.93%` | `-11.90%` | `40.00%` | `[+3.61, +214.20]` | `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3` |

- **Monthly & Worst-Fold Instability:** On Finger/Local (`naive_residual + ridge_a1`), `ridge_a1` beat `rm3` in Apr (`-111.3`), Aug (`-81.3`), Dec (`-99.2`) but lost substantially in Jul (`+174.6`) and worsened the worst regime-shift shock (`2026-07-30 -> 2026-07-31`: `abs_error = 4721.36` vs `rm3 = 4183.33`). Similarly, on Bulb/Local (`rm3_residual + ridge_a10`), aggregate gains were concentrated in Nov (`-384.4`) and Dec (`-191.1`) while losing in Apr (`+30.2`), Sep (`+57.2`), and Oct (`+98.4`).

---

## 5. Controlled NASA POWER Weather Ablation & Availability Audit (`PHASE_3E_4_WEATHER_ABLATION_REPORT.json`)

- **Metadata & Publication-Timing Audit:** NASA POWER payloads in `raw_ingestion_payloads` contain `fetched_at` timestamps from Dec 2026 (`2026-12-13..2026-12-19`) and **NO per-date historical publication timestamps**. On `2026-12-19T04:25Z`, `T2M`, `PRECTOTCORR`, and `RH2M` returned valid data up to `2026-12-15` and `-999.0` fill sentinels for `2026-12-16..2026-12-18` (observed **4-day** API availability lag; `ALLSKY_SFC_SW_DWN` lagged **5 days** to `2026-12-14`). Because historical pre-Dec-2026 release timing cannot be independently proved, `W1–W4` use a documented `origin_date - 4d` 7-day causal window `[origin-10d..origin-4d]` and are labeled **`EXPLORATORY_UNVERIFIED_PUBLICATION_TIMESTAMP`**. All `159/159` and `150/150` folds had complete lagged weather without interpolation or sentinel conversion.
- **Ablation Results (`rolling_mean_3_residual`):**

| Config | Features | Finger `ridge_a10` MAE | Finger `rf_d3` MAE | Bulb `ridge_a10` MAE | Bulb `rf_d3` MAE |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`W0` *(Admissible)*** | Price-history only | **`726.52`** (`-0.43%` vs `rm3`) | `742.23` (`-2.60%`) | **`887.03`** (`+4.52%` vs `rm3`) | `950.24` (`-2.28%`) |
| `W1` *(Exploratory)* | `W0` + `T2M` | `731.49` (`-1.12%`) | `735.58` (`-1.69%`) | `894.73` (`+3.69%`) | `943.28` (`-1.53%`) |
| `W2` *(Exploratory)* | `W0` + `PRECTOTCORR` | `762.82` (`-5.45%`) | `748.12` (`-3.42%`) | `935.35` (`-0.68%`) | `944.11` (`-1.62%`) |
| `W3` *(Exploratory)* | `W0` + `RH2M` | `725.80` (`-0.33%`) | `738.98` (`-2.16%`) | `888.99` (`+4.31%`) | `949.74` (`-2.23%`) |
| `W4` *(Exploratory)* | `W0` + All 3 (`T2M, PRECTOTCORR, RH2M`) | `744.79` (`-2.96%`) | `730.75` (`-1.02%`) | `932.14` (`-0.33%`) | `933.13` (`-0.44%`) |

**Weather Conclusion:** Adding gridded NASA POWER weather features degrades `Ridge` residual forecasts relative to `W0` and leaves `RF` residual models worse than `rolling_mean_3` (`723.39` / `929.03`). Short-horizon next-market-day price variations are dominated by local arrival/market inertia rather than short-lag regional reanalysis weather.

---

## 6. Outlier Sensitivity (`2026-07-07` Nizamabad Finger/Local — `PHASE_3E_4_OUTLIER_SENSITIVITY.json`)

- **Preserved Production Record:** `2026-07-07` (`min=10079`, `max=171735`, `modal=13540`) remains untouched in SQLite.
- **Sensitivity Check (`159` folds with record vs `158` folds without):** Zero ranking change (`naive_residual + ridge_a1` `716.62 -> 719.33`; `rm3` `723.39 -> 726.95`; `rm3 + ridge_a1` `720.20 -> 723.00`; `rm3 + rf_d3` `742.23 -> 740.02`). Every evidence verdict remains `INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO` or `NO_IMPROVEMENT_OVER_ROLLING_MEAN_3`.

---

## 7. Verification, Tests & Hash Integrity (`PHASE_3E_4_LEAKAGE_AND_REPRODUCIBILITY_AUDIT.json`)

- **Offline Unit Tests (`backend/tests/test_phase3e4_residual_benchmark.py`):** `5/5` passed (`residual target & zero-residual exact check`, `no future leakage`, `in-fold scaler/imputer fit`, `weather lag + sentinel rejection + missingness exclusion`, `bootstrap + sensitivity + reproducibility`).
- **Full Backend Unittest Suite:** `83/83` OK (`exit 0`).
- **Protected Hashes (100% Unchanged):**
  - `backend/data/agropulse_market.db`: `EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`
  - `backend/models/crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `backend/models/metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `backend/models/scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`

---

## 8. Evidence-Based Recommendation for Phase 3E.5

Since **residual ML models (`W0` and `W1–W4`) failed to consistently beat `rolling_mean_3`** across paired folds (all block-bootstrap 95% CIs include zero, `47%–55%` win rate), AgroPulse-AI should **NOT** chase more complex short-horizon price+weather ML tuning right now. Instead, **Phase 3E.5 should lock `rolling_mean_3` / `naive_last` as honest statistical benchmarks (`PHASE_3E_5` baseline calibration & horizon/coverage expansion)** — either evaluating multi-market Wheat generalization (`Badnawar/Banthara/Bijawar/Begamganj` `554–829` historical records identified in Phase 3E.2!) and longer multi-day horizons (`h = 3d, 7d`) OR building a clean baseline calibration & model-card governance layer while explicitly keeping the legacy synthetic `v2.0.0` model quarantined as demo-only.
