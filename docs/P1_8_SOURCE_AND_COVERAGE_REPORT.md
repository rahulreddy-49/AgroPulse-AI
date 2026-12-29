# AgroPulse-AI — P1.8 Expanded Verified Market Coverage & Freshness Report

**Date:** 2026-12-29  
**Milestone:** Phase 1.8 (P1.8) — Expanded Verified Market Coverage, Source Freshness Monitoring & Farmer Explorer  
**Database Preservation:** Read-only baseline `agropulse_market.db` untouched (`2,361` markets, `12,427` observations, `DELETE` mode, SHA-256 `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`). All P1.8 verifications stored additively inside `agropulse_app.db` (`v6`).

---

## 1. Executive Coverage Progression

| Milestone | Batch ID | Scope | Added Verified Points | Cumulative Verified Points | India Coverage (`2,327`) | Platform Coverage (`2,361`) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **Baseline (Seed)** | `baseline` | Historical `worldLocations` + unlocated AGMARKNET | `0` | `0` | `0.00%` | `0.00%` |
| **P1.7 (4-State Pilot)** | `geobatch_4df47898bc7f42` | Punjab (`51`), Gujarat (`20`), Karnataka (`17`), Telangana (`4`) | `+92` | `92` | `3.95%` | `3.90%` |
| **P1.8 Cohort A** | `geobatch_1e1b922d25d844` | Pilot `pilot_3f529d7fe70c42` across 10 States/UTs | `+82` | `174` | `7.48%` | `7.37%` |
| **P1.8 Cohort B** | `geobatch_c42fad33dd264f` | Pilot `pilot_621aafff1f0342` across MH, MP, UP | `+123` | **`297`** | **`12.76%`** | **`12.58%`** |

- **Zero-Downgrade Guarantee:** Every prior P1.7 (`92`) and Cohort A (`82`) verified point remained unchanged byte-for-byte across subsequent approvals. `approve_batch()` blocks weaker evidence or divergent coordinates via `CONFLICT_HOLD`.
- **Centroids & Unlocated Honesty:** `117` district/city centroid references (`83` India + `34` global hubs across AU, BR, FR, KE, US) remain classified strictly as `UNVERIFIED`, while `1,947` Indian mandis remain `UNLOCATED` without fabrication.
- **Verified Coordinates != Live Price Coverage:** Observed AGMARKNET prices independently cover `2,262` of `2,327` Indian mandis (`12,427` rows, latest observation date `2026-12-18`).

---

## 2. State-by-State Coverage Breakdown (17 Verified Indian States/UTs)

| State / UT | Milestone Cohort | Total Mandis | Verified Points | Centroid-Only (Unverified) | Unlocated | Verified % |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Punjab** | P1.7 | `164` | `51` | `4` | `109` | `31.10%` |
| **Maharashtra** | Cohort B | `555` | `49` | `8` | `498` | `8.83%` |
| **Madhya Pradesh** | Cohort B | `417` | `48` | `8` | `361` | `11.51%` |
| **Rajasthan** | Cohort A | `148` | `36` | `6` | `106` | `24.32%` |
| **Uttar Pradesh** | Cohort B | `406` | `26` | `6` | `374` | `6.40%` |
| **West Bengal** | Cohort A | `83` | `21` | `6` | `56` | `25.30%` |
| **Gujarat** | P1.7 | `143` | `20` | `6` | `117` | `13.99%` |
| **Karnataka** | P1.7 | `50` | `17` | `8` | `25` | `34.00%` |
| **Odisha** | Cohort A | `11` | `7` | `0` | `4` | `63.64%` |
| **Kerala** | Cohort A | `25` | `5` | `0` | `20` | `20.00%` |
| **Telangana** | P1.7 | `26` | `4` | `11` | `11` | `15.38%` |
| **Tamil Nadu** | Cohort A | `266` | `4` | `7` | `255` | `1.50%` |
| **Haryana** | Cohort A | `11` | `3` | `6` | `2` | `27.27%` |
| **Andhra Pradesh** | Cohort A | `10` | `3` | `7` | `0` | `30.00%` |
| **Tripura** | Cohort A | `2` | `1` | `0` | `1` | `50.00%` |
| **Assam** | Cohort A | `1` | `1` | `0` | `0` | `100.00%` |
| **Delhi** | Cohort A | `1` | `1` | `0` | `0` | `100.00%` |

---

## 3. Source Freshness Registry (7 Audited Sources)

`classify_source_freshness()` computes deterministic freshness states on `GET /geo/sources/catalog` and `GET /geo/markets/analytics`:

| Source ID | Source Name | Tier / Status | Publication / Latest Date | Freshness Status | Verified Pts |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `isro_bhuvan_mandis_iom` | ISRO Bhuvan Agricultural Markets (India Geodata 2026-12) | `AUTHORITATIVE_GOVERNMENT_ORIGIN` / `PILOT_STAGED` | `2026-12-17` (acq `2026-12-28`) | **`CURRENT`** | `297` |
| `agmarknet_datagov_prices` | data.gov.in AGMARKNET Daily & Historical Price APIs | `OFFICIAL_PRIMARY_PRICE_SOURCE` / `ACTIVE_PRICE_ONLY` | `2026-12-18` | **`CURRENT`** | `0` (prices only) |
| `agropulse_world_seed` | AgroPulse-AI worldLocations Internal Seed Reference | `CENTROID_REFERENCE_ONLY` / `BASELINE_UNVERIFIED` | `2026-12-13` | **`AGING`** | `0` (`117` centroids) |
| `pmgsy_geosadak_datameet` | PMGSY-III GeoSadak Rural Facilities (DataMeet Mirror) | `SECONDARY_GOVERNMENT_ARCHIVE` / `ASSESSED_SECONDARY` | `2024-01-01` | **`STALE`** | `0` |
| `enam_portal_directory` | e-NAM National Agriculture Market Directory | `OFFICIAL_DIRECTORY_NO_BULK_GEO` / `DOCUMENTED_LIMITED` | `2026-12-01` | **`UNAVAILABLE`** | `0` |
| `tn_agrimarketing_dir` | Tamil Nadu Agricultural Marketing Board & Regulated Markets Directory | `OFFICIAL_DIRECTORY_NO_BULK_GEO` / `RESEARCHED_TN_GAP` | `2026-12-28` | **`UNAVAILABLE`** | `0` |
| `bolbhav_mandi_map` | Gramhal Foundation Bolbhav Mandi & Location Hierarchy | `COMMUNITY_ALIAS_REFERENCE` / `ASSESSED_NO_COORDS` | `2025-01-01` | **`UNAVAILABLE`** | `0` |

**Tamil Nadu Directory Gap (`tn_agrimarketing_dir`):** Reconciling Tamil Nadu's `266` AGMARKNET markets against `220` Bhuvan records yields only `4` strict 1:1 facility matches (`5` geometry-rejected, **`257` unmatched**), primarily due to Regulated Market vs APMC naming divergence and Bhuvan sub-district naming. Added cleanly as `RESEARCHED_TN_GAP` without synthetic name guessing.

---

## 4. Identity Review Backlog & Rejection Causes (`491 PENDING`)

Strict 1:1 reconciliation held all non-bijective or failing-containment records inside `market_identity_review_queue` (`491 PENDING` total; `683` canonical duplicate groups logged in data quality):

| Classification / Cause | Queue Items | Canonical Markets Affected | Notes |
| :--- | :---: | :---: | :--- |
| **`AMBIGUOUS_TWIN`** | `362` | `—` | Normalized twin/sibling mandis (e.g., `Babra` vs `Babra APMC`, `Solapur` vs sub-yards) held for human admin adjudication |
| **`GEOMETRY_REJECTED` -> `DUPLICATE_COORDS_OR_SAME_GEOMETRY`** | `102` | `146` | Bhuvan shared facility coordinates or `same_geometry != 0` collisions rejected from automatic 1:1 assignment |
| **`GEOMETRY_REJECTED` -> `OUTSIDE_STORED_DISTRICT_POLYGON`** | `27` | `40` | Points falling outside stored LGD district polygons (e.g., post-2016 district splits) |
| **Total Review Backlog (`PENDING`)** | **`491`** | `—` | Filterable via `/geo/reconciliation/review-queue` by `status`, `match_type`, `pilot_state`, `pilot_district`, `rejection_category`, and `search` |

---

## 5. Engineering, UI & Figma Page 13 (`61:4`) Deliverables

### Backend & Frontend Implementation
- **Backend:** `geospatial_intel_service.py`, `market_acquisition_service.py`, `main.py`, and `backend/tests/test_p18_expanded_coverage.py`.
- **Frontend:** `IndianAgriVisualBanner.tsx`, `GlobalExplorerPage.tsx` (`limit: 500` map pins + State/District/Search/Crop filters), `VerifiedGeoAnalyticsSection.tsx` (India vs Platform strip, state filter dropdown, Milestone `AreaChart`, Rejection `BarChart`, Source Freshness table), `MarketIntelligencePanel.tsx` (`Price Freshness` metadata), `GeoEnrichmentAdminCard.tsx` (Cohort A/B selectors + paginated multi-filter review queue), `frontend/src/index.css` (dark-mode contrast rules for `.text-emerald-950`, `.text-teal-950`, `.text-rose-950`, `.text-emerald-700`), and `frontend/tests/p18ExpandedCoverage.test.mjs`.

### Figma Page 13 (`13 — P1.8 Expanded Market Coverage`, `pageId: 61:4`)
- Built inside [`Tr4IOGOReXXiRbXMjXwFIU`](https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU) with `29` top-level frames (`0` missing font issues, `0` zero-width text nodes, `0` hardcoded-gap violations), local component tray `62:4` (`P18AgriHeroBanner` `62:5`, `P18SourceFreshnessRow` `62:24`, `P18MobileMandiAppCard` `62:34`), and **22 exported PNGs** in `docs/evidence/p1_8/figma/`:
  - Desktop Light (`1440px`): `63:8` (`A`), `63:140` (`B`), `63:231` (`C`), `63:315` (`D`), `64:223` (`E`), `64:297` (`F`), `64:397` (`G`), `64:487` (`H`)
  - Desktop Dark (`1440px`): `65:429` (`A`), `65:490` (`B`), `65:553` (`C`), `65:583` (`D`), `65:621` (`E`), `65:661` (`F`), `65:704` (`G`), `65:737` (`H`)
  - Tablet (`1024px`): `65:778` (`T1`), `65:822`, `65:863` (`T3`), `65:918`
  - Farmer Mobile Web (`390px` Light/Dark): `65:1379`/`65:1560` (`I`), `65:1429`/`65:1583` (`J`)
  - Farmer App-Style (`390px` Light/Dark): `65:1472`/`65:1599` (`I`), `65:1522`/`65:1618` (`J`)

---

## 6. Verification, Integrity & Live QA Evidence

- **Backend Test Suite:** `python -m unittest discover -s tests -v` -> **`181 / 181 OK`** (`0` failures, `0` skipped, `BACKEND_EXIT=0`).
- **Frontend Verification Chain:** `node --test tests/*.test.mjs` -> **`67 / 67` passed** (`0` failures, `0` skipped), `npx tsc --noEmit` -> `0` errors, `npm run lint` -> `0` errors, `npm run build` -> clean (`39.95s`), `npm audit --omit=dev` -> `0` vulnerabilities.
- **SQLite Integrity & Protected SHA-256 Checksums:**
  - `data/agropulse_market.db` -> `PRAGMA integrity_check`: `ok`, `PRAGMA foreign_key_check`: empty (`[]`), SHA-256 `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`.
  - `data/agropulse_app.db` -> `PRAGMA integrity_check`: `ok`, `PRAGMA foreign_key_check`: empty (`[]`).
  - Protected ML artifacts & source `.gpkg.zip` (`crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`, `.env`, `bhuvan_mandis_2026_12.gpkg.zip`) matched baseline SHA-256 hashes identically.
- **Live Chrome Responsive & Visual QA (`docs/evidence/p1_8/`, 11 screenshots):**
  - Desktop `1440×900` Light/Dark: `p18_explorer_verified_297_1440_light.png`, `p18_market_detail_provenance_1440_light.png`, `p18_coverage_analytics_1440_light.png`, `p18_explorer_map_1440_dark.png`, `p18_coverage_analytics_1440_dark.png` (confirming dark-mode contrast fix on `297 / 2,327 (12.76%)`).
  - Tablet `1024×768` Light: `p18_explorer_tablet_1024_light.png`, `p18_coverage_tablet_1024_light.png`.
  - Mobile `390×844` Light/Dark: `p18_mobile_explorer_390_light.png`, `p18_mobile_coverage_390_dark.png`.
  - Mobile `320×700` Light/Dark: `p18_mobile_markets_320_light.png`, `p18_mobile_map_320_dark.png` (zero horizontal overflow or text clipping).
  - Live console/network sweep (`pageId: 87`): `0` uncaught JS exceptions; `0` `5xx` or unexpected API errors across `279` requests (only expected unauthenticated `401` on `/auth/refresh` & `/auth/me`, aborted stale bbox fetches during map resize, and non-fatal initial Recharts mount warnings).
