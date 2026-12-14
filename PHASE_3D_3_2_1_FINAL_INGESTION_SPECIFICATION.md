# AgroPulse-AI — Phase 3D.3.2.1: Final Locked FAOSTAT Ingestion & Compliance Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **LOCKED SPECIFICATION (DOCUMENTATION ONLY)** — Zero database ingestion, zero DDL execution, zero runtime code/ML/`.joblib`/`.env` edits, zero commits/pushes.  
**Normative Companion Artifacts:**
- [`PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json`](./PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json)
- [`PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json`](./PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json)
- [`PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json)
- [`PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql`](./PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql)
- [`PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json)

---

## 1. Domain & Provenance Isolation Lock

1. Future FAOSTAT ingestion tables (`faostat_crop_production_stats`, `faostat_crop_area_yield_stats`, `faostat_producer_prices`) are **strictly isolated** from:
   - `market_observations` (Indian daily APMC mandi quotes in `INR/quintal`),
   - `international_commodity_benchmarks` (EC Agri-Food weekly cereal benchmarks & World Bank Pink Sheet monthly indices), and
   - `weather_daily_observations` (NASA POWER gridded daily agroclimatology).
2. All ingested FAOSTAT rows carry `data_classification = 'HISTORICAL_OBSERVATION'` and retain verbatim FAOSTAT source identifiers (`area_code`, `area_m49`, `item_code`, `cpc_code`, `element_code`, `unit`, `flag`, `note`, `dataset_date_update`, `payload_id`, `payload_sha256`, `import_run_id`).

---

## 2. Exact Country Reconciliation Specification (`244` `QCL` Area Codes)

Per [`PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json`](./PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json), every source `Area Code` occurs **once** in a mutually exclusive classification:

| Classification | `QCL` Count | `PP` Count | Rule |
|---|---:|---:|---|
| **`MATCHED_CURRENT_COUNTRY`** | **188** | **179** | Active `sovereign_state` matched via M49 (`numeric_code`) to `world_countries`. |
| **`MATCHED_TERRITORY`** | **14** | **13** | `10` dependent territories + `4` special territories (`HK`, `MO`, `PS`, `TW` in QCL). |
| **`HISTORICAL_ENTITY`** | **7** | **6** | Dissolved historical entities (`15`, `51`, `62`, `186` [`CS`], `206`, `228`, `248`). Never overwrite modern countries. |
| **`REGIONAL_AGGREGATE`** | **35** | **35** | **`351 China`** (`< 5000` composite over `41`, `96`, `128`, `214`) + `34` `>= 5000` supranational aggregates. Excluded from atomic country summations. |
| **`UNMATCHED` / `MANUAL_REVIEW_REQUIRED`** | **0** | **0** | All areas strictly reconciled (`188 + 14 + 7 + 35 = 244`; `< 5000` = `188 + 14 + 7 + 1 = 210`). |

---

## 3. Hardened `198`-Crop Crosswalk Lock

Per [`PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json`](./PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json), zero `VERIFIED_EXACT_MATCH` crops require manual review:

- **`VERIFIED_EXACT_MATCH` (`64`):** Unambiguous primary raw-crop joins (including `rice -> 27` strictly raw paddy `CPC '0113`; `cotton -> 328` strictly unginned seed cotton excluding `767` lint / `329` cottonseed; `banana -> 486`; `tea -> 667` excluding `674`/`675`).
- **`PROVISIONAL_REQUIRES_VERIFICATION` (`4`):**
  1. **`garlic` (`406 Green garlic`, `CPC '01252`):** Downgraded from `VERIFIED_EXACT_MATCH`! While India `QCL` reports `3.21M–3.32M t` (`Flag='A'`), FAOSTAT defines Item `406` as *Green garlic* (`CPC '01252`), and India `PP` `406` nominal currency rows carry `Flag='X'` (`1991: 7703 LCU / 338.7 USD`). Hold provisional until written FAO clarification (`FAO-Q5`) confirms cured dry-bulb inclusion.
  2. **`mustard` (`292 Mustard seed`)** & **`rapeseed` (`270 Rape or colza seed`):** Empirical `QCL` confirms India reports **`0` rows for `292`** and **`13.26M t` (`2024`) under `270`**. Hold provisional until Indian rapeseed-vs-mustard disaggregation is resolved.
  3. **`taro` (`136 Taro`):** Held provisional alongside `colocasia_arbi` pending internal AgroPulse taxonomy harmonization without double-counting.
- **`AMBIGUOUS_AGGREGATE_ITEM` (`54`):** `mint` (`748 Peppermint, spearmint` vs *M. arvensis*), `8` Indian millets (`79`), `4` dry beans (`176`), `chickpea_chana` (`191`), `colocasia_arbi`, `711` seed spices, etc. — kept strictly unjoined (`canonical_crop_id = NULL`).
- **`UNRESOLVED_BASKET_OR_DERIVATIVE` (`38`):** Processed derivatives (`copra` vs `249` raw coconut) and `n.e.c.` baskets.
- **`NOT_COVERED_IN_FAOSTAT_QCL_PP` (`38`):** Fodder, medicinal/aromatic, and specialty crops.

---

## 4. `Flag = 'X'` Zero-Value-Storage Audit Policy

1. **Default Rejection/Exclusion:** Any observation with `Flag = 'X'` (*Figure/Value from external organization*) **MUST NOT** be inserted into core FAOSTAT tables (`CHECK (flag IN ('A', 'E', 'I', 'B', 'P'))`).
2. **Zero Numeric Value Storage:** Unlike Phase 3D.3.2's rejected `faostat_flag_x_quarantine` concept, **no third-party numeric values may be persisted in any quarantine or audit table**. Only non-value metadata (`audit_id`, `dataset_code`, `source_record_identifier`, `source_flag='X'`, explicitly named `source_organization`, `source_payload_hash`, `import_run_id`, `review_status`, `rights_verification_status`, `decision_rationale`, `recorded_at_utc`) enters `faostat_third_party_rights_audit`.
3. **Granular Rights States:** Separate per-dataset decisions across `THIRD_PARTY_RIGHTS_UNVERIFIED`, `RIGHTS_VERIFIED_FOR_INTERNAL_USE`, `RIGHTS_VERIFIED_FOR_DISPLAY`, `RIGHTS_VERIFIED_FOR_REDISTRIBUTION`, `RIGHTS_DENIED`, and `MANUAL_REVIEW_REQUIRED`. Permission for one track never unlocks another.

---

## 5. Producer Price (`PP`) Stage Classification Correction

**Removed Unsafe Default:** The universal `DEFAULT 'FARM_GATE_OR_FIRST_SALE'` specification from Phase 3D.3.2 is **completely withdrawn**. National questionnaire point-of-first-sale boundaries vary by country and commodity, and `5539` (PPI) is a dimensionless index rather than a transaction price.

**Required Schema States (`price_stage_status`):**
- **`SOURCE_DEFINED`**: Verified explicit stage wording exists for the specific element/series in official FAO metadata (`source_stage_text` populated). For `5530/5531/5532`, FAOSTAT dataset description specifies *"prices received by farmers for primary crops, live animals and livestock primary products as collected at the point of initial sale (prices paid at the farm gate)"* at domain summary level, yet country-commodity variations lack per-row stage columns in `PP.csv`.
- **`SOURCE_DEFINED_UNVERIFIED`**: Domain metadata asserts farm-gate / initial-sale definition (`5530`, `5531`, `5532`), **but per-country / per-commodity point-of-sale fidelity has NOT been verified at row level** (assigned default for `5530/5531/5532` in schema DDL!).
- **`UNKNOWN`**: Any external or ambiguous price row lacking documented stage basis.
- **`NOT_APPLICABLE`**: Assigned strictly to **`5539`** (*Producer Price Index 2014-2016 = 100*).

**Invariants:**
- Preserve verbatim `element_name`, `element_code`, `unit`, `year`, `months_code`, `flag`, and `note` (noting `PP.csv` omits a `Note` column -> empty string `''`).
- **NEVER interpolate monthly quotes from annual `Months Code = 7021`** (critical for India, which has `5,665` annual rows and `0` monthly rows).

---

## 6. Currency Semantics Correction (`LCU`, `SLC`, `USD`, `5539`)

**Withdrawn Universal `SLC` Claim:** Phase 3D.3.2's blanket rule *"Use 5531 (SLC) for longitudinal local-currency price series continuity"* is **withdrawn**. While `SLC` (`5531`) scales historical series by currency redenomination factors (e.g., Argentina 1991 `743,170 LCU -> 74.3 SLC`, France 1995 `846.0 FRF -> 129.0 EUR`, Zimbabwe 1995 `2,250.0 -> 6.2`), **`SLC` does NOT resolve historical comparability** because:
1. Pre-Euro `SLC` series (`France`, `Germany`) reflect backward irrevocable FX locks (`6.55957 FRF/EUR`), not pre-1999 tradable Euro market prices.
2. High-inflation regimes (`Zimbabwe` 1995–2008+, `Türkiye` 1995–2005) still exhibit extreme nominal price spikes and Purchasing Power shifts even after redenomination scaling.
3. All nominal currency elements (`5530`, `5531`, `5532`) remain **nominal** (`is_real_inflation_adjusted = 0`).

**Mandatory Rules:**
- Store raw `5530 LCU`, `5531 SLC`, `5532 USD`, and unitless `5539` (`INDEX_2014_2016_100`) separately without silent conversion.
- Preserve `original_currency_classification`, `historical_currency_context`, and verified `redenomination_metadata_json` where known (never fabricated).
- **Any future currency-converted derivative view** must log all 8 provenance fields in `faostat_currency_conversion_log`: `original_amount`, `original_currency`, `converted_amount`, `target_currency`, `exchange_rate_source`, `exchange_rate_date_or_period`, `conversion_methodology`, and `conversion_provenance_json` — using verified FX feeds only.

---

## 7. Historical Revision Log & Atomic Rollback Architecture

Full SQL specification lives in [`PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql`](./PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql):
- **21 Required Columns in `faostat_revision_log`:** `revision_id`, `table_name`, `record_primary_key`, `old_value`, `new_value`, `old_unit`, `new_unit`, `old_flag`, `new_flag`, `old_note`, `new_note`, `old_payload_id`, `new_payload_id`, `old_payload_hash`, `new_payload_hash`, `old_dataset_date_update`, `new_dataset_date_update`, `old_run_id`, `new_run_id`, `revision_timestamp`, and deterministic `revision_sequence` (`UNIQUE (table_name, record_primary_key, revision_sequence)`).
- **Immutability:** Append-only enforcement (`BEFORE UPDATE` & `BEFORE DELETE` abort triggers). Approved-state restoration creates a **new compensating `APPROVED_STATE_RESTORE` revision record** rather than rewriting history.
- **Skipping & Deduplication:** Short-circuit identical archive `payload_sha256` runs; skip rows where `(value, unit, flag, note)` are unchanged.
- **Missing `M`/`L` vs. True Zero (`Flag A`):** Skip empty `Value == ""` strings before numeric cast; preserve legitimate `0.000000` (`Flag='A'`).

---

## 8. Commercial Licensing & Rights Gating Lock

Per [`PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json):
- **8 Mandatory Gate States:** `TECHNICALLY_VERIFIED`, `LICENSE_REVIEW_PENDING`, `WRITTEN_CLARIFICATION_REQUIRED`, `ELIGIBLE_FOR_APPROVED_INTERNAL_USE`, `ELIGIBLE_FOR_APPROVED_DISPLAY`, `ELIGIBLE_FOR_APPROVED_COMMERCIAL_USE`, `ELIGIBLE_FOR_APPROVED_REDISTRIBUTION`, `BLOCKED`.
- **Blocking Commercial Gate:** Zero FAOSTAT datasets carry `ELIGIBLE_FOR_APPROVED_COMMERCIAL_USE` or `ELIGIBLE_FOR_APPROVED_REDISTRIBUTION`. Monetized SaaS deployment, automated farmer advisory recommendations citing FAOSTAT, commercial ML weights, and public data export remain **`BLOCKED` / `WRITTEN_CLARIFICATION_REQUIRED`** until Rahul obtains written clarification from FAO (`FAO-Q1`–`FAO-Q5`) and legal approval.
- **Identity Protection:** No FAO logo; mandatory Section 3 attribution + Section 4 non-endorsement + `"as-is"` Section 5 notice whenever attributed internal/approved display occurs.
