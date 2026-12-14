# AgroPulse-AI — Phase 3D.3.2.1: Final Audit Corrections Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Base Commit:** `53ebe98` (`main`, untouched cleanly alongside Phase 3D.3.1/3D.3.2 records)  
**Scope:** Independent review corrections across country/currency semantics, 198-crop crosswalk (`Garlic 406`), `Flag = 'X'` non-value metadata audit, 21-field revision log DDL, producer-price stage defaults, currency comparability, commercial licensing gates, and synchronized documentation.

---

## 1. Country Reconciliation: Before vs. After & Arithmetic Discrepancy Root Cause

- **Previous Discrepancy (Phase 3D.3.2):** Reported `210` `QCL` areas `< 5000`, `203` `M49` matches, and `8` anomalies (`203 + 8 = 211 != 210`).
- **Exact Root Cause:** `Area Code 186` (**`Serbia and Montenegro`**, `M49 '891`) matched `world_countries.country_iso2 = 'CS'` (`sovereignty_class = 'disputed_or_former'`), causing it to be counted **twice** — inside the `203` M49 matches AND inside the `8` anomaly/unmatched entries (`+1` overlap).
- **Corrected Exact Partition ([`PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json`](./PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json)):** Every one of the **`244`** unique `QCL` Area Codes appears **exactly once**:

| Classification | `QCL` Count | `PP` Count | Notes |
|---|---:|---:|---|
| `MATCHED_CURRENT_COUNTRY` | **188** | **179** | Active sovereign states verified via M49 `numeric_code`. |
| `MATCHED_TERRITORY` | **14** | **13** | Dependent & special territories (`HK`, `MO`, `PS`, `TW`, etc.). |
| `HISTORICAL_ENTITY` | **7** | **6** | `15`, `51`, `62`, `186 (CS)`, `206`, `228`, `248` — isolated without double-counting. |
| `REGIONAL_AGGREGATE` | **35** | **35** | **`351 China`** (`< 5000` composite over `41`, `96`, `128`, `214`) + `34 >= 5000` regions. |
| `UNMATCHED` / `MANUAL_REVIEW_REQUIRED` | **0** | **0** | Zero residual ambiguities; **`188 + 14 + 7 + 35 = 244`** (`< 5000`: `188 + 14 + 7 + 1 = 210`). |

---

## 2. Garlic (`406 Green garlic`) & `198`-Crop Crosswalk Corrections

- **Previous Inconsistency:** Phase 3D.3.2 marked `garlic` as `VERIFIED_EXACT_MATCH` **while simultaneously** setting `manual_review_required = true` and requesting `FAO-Q5` clarification (`mustard`, `rapeseed`, and `taro` also exhibited edge caveats).
- **Empirical Evidence Verified:**
  - `QCL` India `2022–2024`: Item `406` (`Green garlic`, `CPC '01252`) reports `387k–393k ha` and `3.21M–3.32M tonnes` (`Flag='A'`).
  - `PP` India (`406` nominal prices, e.g. `1991`): `7,703 LCU`, `7,703 SLC`, `338.7 USD` carry **`Flag = 'X'`**, and `5539` PPI carries `Flag = 'E'`.
  - `QCL` India (`292` vs `270`): India reports **`0` rows for `292 Mustard seed`** and **`13,259,142.3 t` (`2024`) under `270 Rape or colza seed`**.
- **Corrected Totals ([`PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json`](./PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json)):**
  - **`VERIFIED_EXACT_MATCH`:** **64** (`0` with `manual_review_required: true`; includes `rice -> 27` paddy-only, `cotton -> 328` unginned seed cotton only, `banana -> 486`, `tea -> 667`).
  - **`PROVISIONAL_REQUIRES_VERIFICATION`:** **4** (`garlic` [Item 406 green vs dry-bulb], `mustard` [Item 292 missing in India], `rapeseed` [Item 270 includes Indian mustard], `taro` [136 synonym collision with `colocasia_arbi`]).
  - **`AMBIGUOUS_AGGREGATE_ITEM`:** **54** (`mint -> 748`, `8` Indian millets -> `79`, `4` dry beans -> `176`, `chickpea_chana -> 191`, `colocasia_arbi`, `711`, etc.).
  - **`UNRESOLVED_BASKET_OR_DERIVATIVE`:** **38** (`copra`, `turmeric`, `n.e.c.` baskets).
  - **`NOT_COVERED_IN_FAOSTAT_QCL_PP`:** **38**.
  - **Total Reconciled:** `64 + 4 + 54 + 38 + 38 = 198` (`198` canonical crops unchanged).

---

## 3. `Flag = 'X'` Safeguard Correction

- **Withdrawn Design:** Phase 3D.3.2's proposed `faostat_flag_x_quarantine` persisted `value REAL NOT NULL` inside SQLite. A quarantine label does **not** authorize storing third-party-owned numbers.
- **Corrected Design ([`PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json)):** Core tables exclude `Flag = 'X'` (`CHECK (flag IN ('A', 'E', 'I', 'B', 'P'))`), and `faostat_third_party_rights_audit` persists **strictly non-value audit metadata** across explicit dataset-independent states (`THIRD_PARTY_RIGHTS_UNVERIFIED`, `RIGHTS_VERIFIED_FOR_INTERNAL_USE`, `RIGHTS_VERIFIED_FOR_DISPLAY`, `RIGHTS_VERIFIED_FOR_REDISTRIBUTION`, `RIGHTS_DENIED`, `MANUAL_REVIEW_REQUIRED`).

---

## 4. Revision Log Schema Correction

[`PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql`](./PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql) specifies **all 21 required audit fields** (`revision_id`, `table_name`, `record_primary_key`, `old_value`/`new_value`, `old_unit`/`new_unit`, `old_flag`/`new_flag`, `old_note`/`new_note`, `old_payload_id`/`new_payload_id`, `old_payload_hash`/`new_payload_hash`, `old_dataset_date_update`/`new_dataset_date_update`, `old_run_id`/`new_run_id`, `revision_timestamp`, `revision_sequence`), plus append-only triggers, idempotent skipping, transactional rollback, and non-destructive `APPROVED_STATE_RESTORE` recovery.

---

## 5. Producer Price (`PP`) Stage & Currency Corrections

1. **Removed Universal `FARM_GATE_OR_FIRST_SALE` Default:** Replaced with `price_stage_status` constrained to `SOURCE_DEFINED`, `SOURCE_DEFINED_UNVERIFIED` (default for `5530/5531/5532` where dataset docs describe initial sale/farm gate globally but per-row local stage varies), `UNKNOWN`, and `NOT_APPLICABLE` (`5539` PPI index).
2. **Removed Universal `SLC` Preference:** Empirical `PP` checks (`France` 1995 `846.0 FRF -> 129.0 EUR`, `Türkiye` 1995 `8.7455M -> 8.7`, `Zimbabwe` 1995 `2,250 -> 6.2`) confirm `SLC` only removes fixed redenominations and does **not** resolve pre-Euro conversion artifacts or hyperinflationary comparability. Any converted series requires all 8 provenance fields in `faostat_currency_conversion_log`.

---

## 6. Commercial Licensing Rights Gates

[`PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json) enforces distinct 8-state gates (`TECHNICALLY_VERIFIED`, `LICENSE_REVIEW_PENDING`, `WRITTEN_CLARIFICATION_REQUIRED`, `ELIGIBLE_FOR_APPROVED_INTERNAL_USE`, `ELIGIBLE_FOR_APPROVED_DISPLAY`, `ELIGIBLE_FOR_APPROVED_COMMERCIAL_USE`, `ELIGIBLE_FOR_APPROVED_REDISTRIBUTION`, `BLOCKED`). All commercial deployment, commercial ML monetization, advisory recommendations citing FAOSTAT, and redistribution remain **`BLOCKED` / `WRITTEN_CLARIFICATION_REQUIRED`** pending written FAO reply to `FAO-Q1`–`FAO-Q5`.
