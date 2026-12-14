# AgroPulse-AI — Phase 3D.3.2: FAOSTAT Licensing Resolution, Third-Party Flag Audit & Ingestion Readiness Report

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Base Commit:** `0d7209b` (`main`)  
**Phase Mode:** **DISCOVERY & DESIGN ONLY** — Zero database ingestion, zero DDL migrations, zero source/adapter/ML/`.joblib`/`.env` edits, zero external FAO communications, zero commits/pushes.  
**Report Timestamp (UTC):** `2026-12-14T16:50:00+00:00`

**Phase 3D.3.2.1 Status:** **HISTORICAL BASELINE — AUTHORITATIVE CORRECTIONS LOCKED IN [`PHASE_3D_3_2_1_FINAL_AUDIT_CORRECTIONS_REPORT.md`](./PHASE_3D_3_2_1_FINAL_AUDIT_CORRECTIONS_REPORT.md)**

> [!WARNING]
> **Phase 3D.3.2.1 Corrections Notice (Preserving Historical Record):** Subsequent independent verification (`Phase 3D.3.2.1`) resolved six audit corrections without deleting this historical report:
> 1. **Country Arithmetic:** `186 Serbia and Montenegro` (`CS`) was double-counted in `203 + 8 = 211`. Authoritative zero-overlap totals for all `244` `QCL` Area Codes are `188 MATCHED_CURRENT_COUNTRY` + `14 MATCHED_TERRITORY` + `7 HISTORICAL_ENTITY` + `35 REGIONAL_AGGREGATE` = `244` ([`PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json`](./PHASE_3D_3_2_1_COUNTRY_RECONCILIATION.json)).
> 2. **Crop Crosswalk:** `garlic` (`406`), `mustard` (`292`), `rapeseed` (`270`), and `taro` (`136`) moved from `VERIFIED_EXACT_MATCH` to **`PROVISIONAL_REQUIRES_VERIFICATION`** (`64 VERIFIED_EXACT_MATCH + 4 PROVISIONAL_REQUIRES_VERIFICATION + 54 AMBIGUOUS_AGGREGATE_ITEM + 38 UNRESOLVED_BASKET_OR_DERIVATIVE + 38 NOT_COVERED = 198`, zero `VERIFIED_EXACT_MATCH` crops requiring manual review — [`PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json`](./PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json)).
> 3. **`Flag = 'X'` Storage:** Storing numeric third-party `value` rows in any quarantine table is prohibited; use metadata-only `faostat_third_party_rights_audit` ([`PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_1_THIRD_PARTY_RIGHTS_GATING.json)).
> 4. **Producer Price & Currency Semantics:** Removed universal `FARM_GATE_OR_FIRST_SALE` default and universal `SLC` preference (`SLC` still fails hyperinflation/pre-Euro comparability — [`PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md`](./PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md)).
> 5. **Commercial Rights Gates:** Commercial SaaS, AI recommendations, commercial ML, and redistribution remain strictly **`BLOCKED` / `WRITTEN_CLARIFICATION_REQUIRED`** ([`PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_1_SOURCE_ELIGIBILITY_MATRIX.json)).

> [!IMPORTANT]
> **Compliance Scope Disclaimer:** This assessment documents factual licensing text, schema properties, and engineering controls derived strictly from official FAO legal pages, FAOSTAT catalogue metadata (`datasets_E.json`), and local archive inspections (`QCL`, `PP`, `RFN`, `RL`, `RP`). **This report is NOT formal legal advice.** Where clauses are ambiguous or commercial rights overlap with FAO promotional restrictions, formal written clarification from FAO (or qualified legal counsel review) is required before production commercial rollout.

---

## 1. Executive Summary & Legal Position

1. **Governing Legal Framework:** FAOSTAT (`ANNEX 1`) is licensed under **Creative Commons Attribution 4.0 International (`CC BY 4.0`)** *subject to* FAO's supplementary [**Statistical Database Terms of Use**](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) and referenced by FAO's general [**Terms and Conditions**](https://www.fao.org/contact-us/terms/en/).
2. **Core Commercial Tension (`CC BY 4.0` vs. Section 1 Additional Terms):** Although CC BY 4.0 generally allows commercial reuse, **Section 1 (*Prohibited uses*)** of the FAO Statistical Database Terms states that datasets:
   > *"shall not be used for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services (s), and/or in any way that suggests that FAO endorses any company, product or service"*
   — and prohibits falsification, misrepresentation, or de-anonymization. Consequently:
   - **Internal R&D, private database archiving, and factual non-X analytics** are **compatible under Section 3 attribution**, subject to strict isolation.
   - **Monetized SaaS tiers, farmer advisory recommendations, public redistribution, and commercial ML pipelines** require explicit disclaimers AND **written clarification from FAO (`FAO-Q1`–`FAO-Q5`)** before public launch.
3. **Heterogeneous Third-Party Risk (`Flag = 'X'`):** Across the five verified archives, `Flag = 'X'` (*"Figure/Value from external organization"*) covers `111,118` rows in `QCL` (`2.64%`), `4,649` in `PP` (`0.35%`), `22,699` in `RFN` (`8.86%`, Eurostat/international organizations), `9,289` in `RL` (`2.20%`, forest/irrigation), and `7,333` in `RP` (`7.01%`, Eurostat sales database). Under **Section 2 (*Third party exceptions*)**, these rows **must NOT be assumed to carry identical licenses** and must be quarantined from public UI display, bulk export, and commercial redistribution unless third-party permissions are explicitly verified.
4. **Data Semantics & Crosswalk Safeguards:**
   - **China `< 5000` Trap:** A naive `Area Code < 5000` filter includes **`351 China`** (`M49 '159`), which aggregates **`41 China; mainland`**, **`96 Hong Kong SAR`**, **`128 Macao SAR`**, and **`214 Taiwan`**, plus **7 former/dissolved entities** (`15 Belgium-Luxembourg`, `51 Czechoslovakia`, `62 Ethiopia PDR`, `186 Serbia and Montenegro`, `206 Sudan (former)`, `228 USSR`, `248 Yugoslav SFR`).
   - **Producer Price (`PP`) Splits:** Element codes `5530 LCU` vs `5531 SLC` diverge across redenominations (e.g., Argentina 1991 Barley `743,170.0 LCU` vs `74.3 SLC`); `5539` (`2014-2016=100`) is a unitless index; **India reports ONLY `Annual value (7021)`** (`5,665` rows, `0` monthly rows).
   - **Crop Crosswalk:** All **198 canonical crops** remain unmerged (`68` `VERIFIED_EXACT_MATCH`, `54` `AMBIGUOUS_AGGREGATE_ITEM`, `38` `UNRESOLVED_BASKET_OR_DERIVATIVE`, `38` `NOT_COVERED_IN_FAOSTAT_QCL_PP`), with targeted safeguards on `mint`, `rice`, `cotton`, `garlic` (`406`), `chickpea_chana`, `8` millets, `4` dry beans, `taro` vs `colocasia_arbi`, and `copra`.

---

## 2. Licensing & Use-Case Evaluation Matrix

*(Full structured evidence is in [`PHASE_3D_3_2_LICENSE_USE_CASE_MATRIX.json`](./PHASE_3D_3_2_LICENSE_USE_CASE_MATRIX.json).)*

**Mandatory FAO Attribution Format (Section 3):**
```text
FAO. [YYYY (year of last update)]. [Name of database: Name of dataset OR Name of database]. [Accessed on [DD Month YYYY]]. [URL] Licence: CC-BY-4.0.
```
**Prohibited Identity Elements (General Terms & Sec. 4):** FAO official logo is strictly prohibited without prior written consent; AgroPulse-AI must display prominent non-endorsement and `"as-is"` liability notices (`Sections 4 & 5`).

| # | Use Case | Relevant Clause & URL | Explicit Interpretation? | Clarification Needed? | Risk | Operational Posture |
|---|---|---|---|---|---|---|
| 1 | **Internal R&D** | DB Terms Preamble (`CC BY 4.0`) + General Terms | **Yes** | No | **LOW** | Permitted with full download/update provenance logging (`UTC`, ZIP `SHA-256`). |
| 2 | **Private Database Storage** | DB Terms Preamble (`download, copy`) | **Yes** | No | **LOW** | Permitted inside isolated FAOSTAT SQLite tables keeping `flag` & `note` verbatim. |
| 3 | **Displaying Attributed Stats** | Sec. 1, 3, 4 ([DB Terms](https://www.fao.org/contact-us/terms/db-terms-of-use/en/)) | **Yes** | **Yes** | **MEDIUM** | Permitted for `Flag != 'X'` if factual/non-promotional; clarify free vs. paid SaaS framing. |
| 4 | **Analytical Insights** | CC BY 4.0 adaptation + Sec. 1 & 3 | **Yes** | No | **LOW-MED** | Permitted for derived trends; label as AgroPulse calculations (`HISTORICAL_OBSERVATION`). |
| 5 | **ML Training (Derived Stats)** | CC BY 4.0 adaptation + Sec. 1 & 5 | **No** *(silent on ML)* | **Yes** | **MEDIUM** | Request FAO confirmation for commercial ML features trained on `QCL`/`PP` macro inputs. |
| 6 | **AgroPulse Recommendations** | Sec. 1, 4 & 5 (No endorsement / liability) | **No** | **Yes** | **MED-HIGH** | Requires unambiguous disclaimer that recommendations are AgroPulse outputs, never FAO advice. |
| 7 | **Commercial Deployment** | Sec. 1 (*commercial promotion* restriction) | **No** | **Yes** | **HIGH** | **Blocking gate for monetized tiers:** Clarify paid SaaS display vs. promotional restriction (`FAO-Q1`). |
| 8 | **Redistribution / Export** | CC BY 4.0 + Sec. 2 (*Third party*) + General Terms | **Yes** | **Yes** | **HIGH** | Strip/quarantine all `Flag = 'X'` rows from exports/APIs until third-party rights verified. |

---

## 3. Ready-to-Send Questions for FAO Clarification (`FAO-Q1`–`FAO-Q5`)

> [!NOTE]
> Per Phase 3D.3.2 constraints, **no external contact was sent**. Rahul can send these exact questions to **FAO Statistics Division (`faostat@fao.org`)** and/or **FAO Copyright & Licensing** (via the online Licence Request Form referenced on [`fao.org/contact-us/terms/en/`](https://www.fao.org/contact-us/terms/en/)) before commercial launch:

1. **`FAO-Q1` (Commercial SaaS Display vs. Section 1):** Does offering a paid or freemium subscription tier in AgroPulse-AI that displays attributed historical `QCL` and `PP` tables/charts alongside Indian market data trigger Section 1's restriction against use *"for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services"*, provided FAO's logo and name are never used in advertisements or marketing claims?
2. **`FAO-Q2` (ML Model Feature Usage):** Under the Statistical Database Terms of Use and CC BY 4.0, is AgroPulse-AI permitted to use derived national macro statistics (annual crop yield, production volume, and farm-gate producer price indices from `QCL` and `PP`) as contextual features inside machine-learning forecasting models deployed in a commercial platform, with mandatory CC-BY-4.0 dataset citation and non-endorsement disclaimers?
3. **`FAO-Q3` (`Flag = 'X'` Row Identification):** `QCL` (`111,118` rows, `83,290` noted `"Unofficial figure"`), `PP` (`4,649` rows, blank `Note`), `RFN` (`22,699` Eurostat/international org rows), `RL` (`9,289` rows), and `RP` (`7,333` Eurostat rows) carry `Flag = 'X'` (*"Figure/Value from external organization"*). Which exact `Flag = 'X'` series constitute Section 2 third-party-owned subsets requiring external rightsholder permission prior to display or redistribution?
4. **`FAO-Q4` (Multi-Source UI Attribution):** When AgroPulse-AI displays selected `QCL` and `PP` macro figures alongside domestic Indian APMC market prices, is a per-card Section 3 provenance badge (`FAO. [YYYY]. FAOSTAT: [Dataset]. [Accessed on DD Month YYYY]. [URL] Licence: CC-BY-4.0.`) plus Section 4 non-endorsement text sufficient?
5. **`FAO-Q5` (`QCL` Item `406` Green Garlic India Definition):** For India (`2022–2024`: `387k–393k ha`, `3.21M–3.32M tonnes`, `Flag='A'`), can FAO confirm that Item `406` (`Green garlic`, `CPC '01252`) captures India's official aggregate bulb garlic production and farm-gate prices, given the absence of a separate dry-bulb garlic item?

---

## 4. Third-Party & Statistical Flag Audit (`Flags.csv`)

*(Full audit in [`PHASE_3D_3_2_THIRD_PARTY_FLAG_AUDIT.json`](./PHASE_3D_3_2_THIRD_PARTY_FLAG_AUDIT.json).)*

| Flag | Official `Flags.csv` Meaning | `QCL` Rows | `PP` Rows | Operational Ingestion & Licensing Rule |
|---|---|---:|---:|---|
| **`A`** | Official figure / Official value | `2,248,147` | `848,790` | Ingest cleanly with official provenance (`CC BY 4.0` + DB Terms). |
| **`E`** | Estimated value | `1,367,933` | `4,225` | Ingest with explicit `flag='E'` provenance tag (FAO methodology estimate). |
| **`I`** | Value imputed by a receiving agency | `387,557` | `461,919` | Ingest with `flag='I'` tag; never equate with official country survey count in ML weights. |
| **`M`** | Missing value; data cannot exist | `94,355` | `0` (`M` count `0` in PP) | Serialized as `""`; **SKIP during parse — NEVER coerce to `0.0`**! |
| **`L`** | Missing value; data exist but not collected | `0` | `0` | Same as `M`: skip empty string `""` before float conversion. |
| **`X`** | Figure/Value from external organization | **`111,118` (`2.64%`)** | **`4,649` (`0.35%`)** | **QUARANTINE under Section 2:** heterogeneous external ownership (`Eurostat`, `UNSD`, `OECD`, unofficial series); blocked from public UI/API redistribution. |
| **`B` / `P`** | Time series break / Provisional value | Metadata | Metadata | Preserve `flag` verbatim; trigger break warnings in lag computation & support `P -> A` revision log. |

**External `Flag = 'X'` Counts in Input Domains:** `RFN` (`22,699` / `8.86%`, explicitly `21,462` *"Data sourced from another international organization"* + `107` *"Data sourced from Eurostat"*), `RL` (`9,289` / `2.20%`, mainly forestry/irrigation), `RP` (`7,333` / `7.01%`, noting Eurostat pesticide sales database). Additionally, `CP` (IMF/UNSD/OECD/BCEAO/ECCB/UNdata/UNCTAD), `TCL`, and `TCLI` (UNSD/Eurostat) rely heavily on non-FAO primary sources per `datasets_E.json`.

---

## 5. Crop Crosswalk Hardening Summary (`198` Canonical Crops)

*(Full per-crop review across all 198 canonical crops is in [`PHASE_3D_3_2_CROP_CROSSWALK_REVIEW.json`](./PHASE_3D_3_2_CROP_CROSSWALK_REVIEW.json).)*

- **Unchanged Totals (Zero Merges):** `68` `VERIFIED_EXACT_MATCH` | `54` `AMBIGUOUS_AGGREGATE_ITEM` | `38` `UNRESOLVED_BASKET_OR_DERIVATIVE` | `38` `NOT_COVERED_IN_FAOSTAT_QCL_PP` (`98` flagged `manual_review_required: true`).
- **Critical Edge Cases Hardened:**
  1. **`mint` vs. `748 Peppermint, spearmint`:** Held **`AMBIGUOUS_AGGREGATE_ITEM`** (`manual_review_required: true`) — Indian *Mentha arvensis* / Pudina is distinct from `M. piperita` / `M. spicata`, and India reports zero `748` rows.
  2. **`rice` (`27`, `CPC '0113`):** Confirmed **raw unmilled paddy** (`217.87M t` in India 2024); must carry stage rule `RAW_PADDY_ONLY_DO_NOT_MIX_WITH_MILLED_RICE`.
  3. **`cotton` (`328`, `CPC '01921.01`):** Confirmed **`Seed cotton, unginned`** (*kapas*); Item **`767 Cotton lint, ginned`** and **`329 Cotton seed`** are strictly excluded.
  4. **`garlic` (`406 Green garlic`, `CPC '01252`):** Empirical India check confirms `387k–393k ha` and `3.21M–3.32M t` (`2022–2024`, `Flag='A'`) report under Item `406`; retained `VERIFIED_EXACT_MATCH` (`Confidence: Medium-High`, `manual_review_required: true`, pending `FAO-Q5`).
  5. **`chickpea_chana`, `8` Indian Millets (`79`), `4` Dry Beans (`176`):** Held **`AMBIGUOUS_AGGREGATE_ITEM`** (`canonical_crop_id = NULL` on FAOSTAT ingest) — Indian crop diversity is strictly preserved.
  6. **`taro` vs. `colocasia_arbi` (`136`):** Internal AgroPulse-AI synonym overlap flagged for Phase 3D.4 taxonomy harmonization without double-counting FAOSTAT `136`.
  7. **`copra` & Processed Items:** Strictly classified **`PROCESSED_OR_SEMI_PROCESSED_DERIVATIVE`** and blocked from joining raw `249 Coconuts, in shell`.

---

## 6. Country Reconciliation & Producer Price (`PP`) Semantics

*(Full machine-readable audit is in [`PHASE_3D_3_2_COUNTRY_CURRENCY_SEMANTICS.json`](./PHASE_3D_3_2_COUNTRY_CURRENCY_SEMANTICS.json).)*

- **Country Reconciliation (`world_countries` `252` vs. `QCL` `244` & `PP` `233`):**
  - `world_countries` (`252`): `194` `sovereign_state`, `49` `dependent_territory`, `6` `special_territory`, `3` `disputed_or_former`.
  - `QCL` has `210` areas with `Area Code < 5000` and `34` supranational aggregates with `Area Code >= 5000`.
  - Reconciling via **UN M49 (`numeric_code`)** matches `202` current countries/territories plus `1` historical (`186 Serbia and Montenegro -> CS`) = `203` M49 matches; **`49` small territories/microstates** in `world_countries` (e.g., `AD`, `AI`, `GU`, `IM`, `JE`) have no `QCL` series.
  - **8 `< 5000` Non-Atomic Traps Caught:**
    1. **`351 China`** (`M49 '159`) aggregates `41 Mainland`, `96 Hong Kong`, `128 Macao`, and `214 Taiwan` — **must carry `is_aggregate_entity = 1` to prevent double-counting China!**
    2. **7 Former/Dissolved Entities `< 5000`:** `15 Belgium-Luxembourg`, `51 Czechoslovakia`, `62 Ethiopia PDR`, `186 Serbia and Montenegro`, `206 Sudan (former)`, `228 USSR`, `248 Yugoslav SFR` — **must carry `is_historical_former_entity = 1`**.
- **Currency & Time Semantics (`PP`):**
  - **`5530 LCU/tonne` vs. `5531 SLC/tonne`:** `LCU` uses un-converted historical nominal currencies; Argentina 1991 shows **`743,170.0 LCU` vs `74.3 SLC`** (10,000:1 redenomination). **Never mix `5530` and `5531`.**
  - **`5532 USD/tonne`:** Exchange-rate-converted nominal USD; cannot mix with `INR/quintal`.
  - **`5539` (`2014-2016 = 100`):** **UNITLESS PPI** (`Unit == ""` in CSV); reject any code path treating it as currency.
  - **`Months Code` Coverage:** `7021 Annual value` (`943,447` rows, `181` areas) vs `7001–7012` monthly since 2010 (`376,136` rows, `134` areas). **India has `5,665` rows ALL under `7021` (`0` monthly rows)** (`465 LCU + 465 SLC + 465 USD + 4,270 PPI`).

---

## 7. Source Eligibility Matrix Summary (`13` Datasets)

*(Full 7-dimension assessment is in [`PHASE_3D_3_2_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_SOURCE_ELIGIBILITY_MATRIX.json). Note: Datasets marked `ELIGIBLE_PENDING_FINAL_APPROVAL` for internal/non-X ingestion simultaneously carry `REQUIRES_WRITTEN_LICENSE_CLARIFICATION` prior to monetized SaaS/commercial product launch per Section 1.)*

| Eligibility Status | Count | Datasets | Summary Rationale |
|---|---:|---|---|
| **`ELIGIBLE_PENDING_FINAL_APPROVAL`** | **3** | `QCL`, `PP`, `RL` | Downloaded & CSV-verified; safe for isolated `Flag != 'X'` ingestion pending final approval & FAO commercial clarification. |
| **`THIRD_PARTY_REVIEW_REQUIRED`** | **3** | `RFN`, `RP`, `TCLI` | Significant third-party international org / Eurostat / UNSD content (`7%–9%` `Flag='X'` in `RFN`/`RP`; external trade feeds in `TCLI`). |
| **`TECHNICAL_VERIFICATION_REQUIRED`** | **5** | `FBS`, `QI`, `QV`, `RFB`, `ESB` | Only `HTTP 200 HEAD` checked in Phase 3D.3.1; full ZIP CSV schema & `Flag='X'` audit still unexecuted. |
| **`NOT_RECOMMENDED`** | **2** | `TCL`, `CP` | `TCL`: prohibitive `273.5 MB` / `17.14M` rows + UNSD/Eurostat external trade licensing. `CP`: aggregate IMF/UNSD/OECD CPI with zero crop signals. |
