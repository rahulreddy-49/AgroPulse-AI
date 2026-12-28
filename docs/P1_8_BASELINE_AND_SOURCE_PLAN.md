# AgroPulse-AI P1.8 — Expanded Verified Market Coverage: Baseline Audit, Visual Reference Inventory & Source Plan

**Milestone:** P1.8 (Phase 0 Audit, Phase 1 Visual Reference Pack, Phase 2 Trusted Source Discovery & Staged Expansion Plan)  
**Baseline Git Reference:** `21e7a9b0613fa72634c1e620438af2f506fb7c77` (`HEAD == origin/main` prior to P1.8 commits)  
**Schema Version:** `agropulse_app.db` Schema v6 (`PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`)  
**Protected Assets:** Unchanged (`agropulse_market.db` read-only `DELETE` mode, `crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`, `.env`)

---

## 1. Phase 0 — Initial Audit & Database Baseline

### 1.1 Git & Protected Asset Integrity
All protected baseline artifacts match their verified SHA-256 checksums before P1.8 edits:
- `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
- `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
- `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6` (`12,427` market observations; `2,361` canonical markets: `2,327` India + `34` global hubs)
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
- `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0` (`3,327` NRSC/ISRO Bhuvan mandi records in EPSG:4326)
- All 6 untracked Phase 2C audit files in `docs/audits/phase_2c/` remain preserved.

### 1.2 Baseline Market Coordinate Coverage (`agropulse_app.db` v6)
From live `market_coordinate_verifications`, `geo_enrichment_batches`, and `GeospatialIntelligenceService.get_coverage_summary()`:
- **Total Canonical Markets:** `2,361` (`2,327` India + `34` non-India global hubs)
- **VERIFIED (`market_point`):** **`92`** (`3.90%` of total; `3.95%` of India) — all `92` loaded exclusively from `ISRO Bhuvan Agricultural Markets (India Geodata 2026-12)` under approved batch `geobatch_4df47898bc7f42`:
  - **Punjab:** `51 / 164` (`4` centroid-only, `109` unlocated)
  - **Gujarat:** `20 / 143` (`6` centroid-only, `117` unlocated)
  - **Karnataka:** `17 / 50` (`8` centroid-only, `25` unlocated)
  - **Telangana:** `4 / 26` (`11` centroid-only, `11` unlocated)
- **UNVERIFIED (Centroid Reference Only):** `126` (`92` India hubs + `34` international seed hubs)
- **CANDIDATE:** `0` applied (`1` row staged in `DRY_RUN` test batch `geobatch_b4433a1ee0cd42` for `IN_AGMARKNET_gujarat_amreli_babra`)
- **CONFLICTED:** `0`
- **UNLOCATED:** `2,143`
- **Source Contribution Breakdown:** `data_gov_in_agmarknet`: `2,149` text-only rows; `agropulse_world_locations_seed`: `120` seed rows; `ISRO Bhuvan Agricultural Markets (India Geodata 2026-12)`: `92` verified facility-point rows (`2,149 + 120 + 92 = 2,361`).

### 1.3 Reconciliation of P1.7 Counts (`102` vs `100` vs `59`)
Direct SQLite inspection of `geo_pilot_runs` (`pilot_3eda8241f34c4b`) and `market_identity_review_queue` confirms why those three counts differ without any contradiction:
- **Queue Rows (`100` `PENDING` items):** `market_identity_review_queue` groups external-to-canonical conflicts once per matched `(district, normalized_market_name)` group:
  - **`51` `AMBIGUOUS_TWIN` queue rows** (Punjab `28`, Gujarat `23`) — summing `candidate_market_ids_json` across those `51` rows equals **`102` canonical market IDs** (e.g., *Bagasara* vs *Bagasara APMC* sharing one Bhuvan coordinate).
  - **`49` `GEOMETRY_REJECTED` queue rows** (Telangana `8`, Karnataka `10`, Gujarat `20`, Punjab `11`) — summing `candidate_market_ids_json` across those `49` rows equals **`59` canonical market IDs** (`10` rows / `13` canonical IDs rejected for falling outside stored district boundary polygons such as Telangana post-2016 district splits; `39` rows / `46` canonical IDs rejected for `same_geometry=1` or `coord_duplicate_count > 1`).
- **Conclusion:** `51 + 49 = 100` distinct review queue items govern `102 + 59 = 161` affected canonical markets safely held from silent promotion.

---

## 2. Phase 1 — Visual Reference Pack Inventory

Extracted `AgroPulse_AI_Visual_References.zip` (`227,235` bytes) into `docs/design/visual-references/` and visually inspected all 7 files:

| File | Format / Dimensions | Visual Patterns Observed & Target AgroPulse-AI Modules |
|---|---|---|
| `01_farm_dashboard_and_crop_overview.webp` | WEBP, `975×756` | Clean top greeting + weather pill, aerial crop plot/field boundary cards, semi-circular crop readiness gauge, horizontal crop distribution bars, and farmer-friendly mobile cards (**Workspace Dashboard, Mobile Farmer Home/Weather/Crop Details**). |
| `02_market_intelligence_and_farm_economics.webp` | WEBP, `1057×460` | Multi-region crop pricing header + clear unit callouts (`₹/qtl`), multi-series arrival/trend line chart, structured revenue/expense/net-profit KPI tiles and breakdown donut (**Market Intelligence, Farm Economics**). |
| `03_weather_and_crop_soil_intelligence.webp` | WEBP, `962×387` | High-contrast hero weather card + 7-day precip bar chart + hazard alert strips, plus parcel-level interactive soil map with pH/water gauge widgets and GIS layer switcher (**Weather & Climate, Crop & Soil Intelligence**). |
| `04_digital_marketplace_and_ai_assistant.webp` | WEBP, `970×402` | Clean 4-screen mobile commerce flow (crop photo grid, live price trend + historical table, lot/order status badges) and conversational AI chat cards with quick prompt pills (**Marketplace Prep, AI Strategy Assistant, Mobile Buyer/Farmer Screens**). |
| `05_global_explorer_and_data_lab_admin.webp` | WEBP, `976×447` | Dark ocean choropleth/point world map paired with synchronized production/export charts, alongside clean observability sidebar, radial Data Quality/Schema Coverage gauges, and chronological source-ingestion activity stream (**Global Explorer, P1.8 State Coverage Analytics, Data Lab & Admin**). |
| `06_farm_management_dashboard_full_reference.webp` | WEBP, `997×621` | Full desktop agriculture workspace layout combining weather widget, multi-segment production arc gauge, area-chart tooltip callouts, annotated crop photography card, task status table, and harvest list (**Desktop Farmer Overview & Responsive Layout Hierarchy**). |
| `README_REFERENCE_GUIDE.md` | Markdown (`1,609` B) | Usage rules: treat references as structural inspiration only; never copy external logos/brand names; preserve AgroPulse-AI tokens and live API provenance. |

---

## 3. Phase 2 — Trusted Source Discovery & All-India Coverage Analysis

### 3.1 Cataloged Geospatial & Market Sources (`geo_source_catalog`)
1. **ISRO Bhuvan Agricultural Markets (India Geodata `2026-12` release)** — `FACILITY_POINT_EPSG4326`, `3,327` records across all major Indian states/UTs (`SHA-256: 6ED5E7B4...`). Compilation CC0 1.0 + NRSC/ISRO Bhuvan origin terms + DataMeet CC BY 4.0 outlines; attribution retained per record.
2. **data.gov.in AGMARKNET Daily & Historical Price APIs (`9ef84268` / `35985678`)** — `NONE_TEXT_ONLY`, GODL-India license, authoritative source for `2,327` India markets & `12,427` price observations (`0` coordinates).
3. **e-NAM National Agriculture Market Directory (`enam.gov.in`)** — `INDIRECT_APP_ONLY`, SFAC/MoA&FW; directory verification only, no public bulk WGS84 dataset for automated import.
4. **PMGSY-III GeoSadak Rural Facilities (`datameet/pmgsy-geosadak`)** — `RURAL_FACILITY_POINT`, secondary rural infrastructure archive (`geosadak-pmgsy.nic.in` unreachable); does not cleanly separate regulated APMCs without manual verification.
5. **Gramhal Foundation Bolbhav Mandi & Location Hierarchy** — `NONE_ADMIN_MAPPING_ONLY`, Open Repository License; useful Hindi/English alias dictionary for Phase 4 twin/alias resolution, no coordinates.
6. **AgroPulse-AI `worldLocations.json`** — `DISTRICT_CENTROID_ONLY` (`126` centroids); strictly kept unverified.

### 3.2 Dry Audit Across All 21 Active Indian AGMARKNET States (`bhuvan_mandis_2026_12.gpkg.zip` vs `agropulse_market.db`)
Running the strict P1.7 filter (`check_state == 0`, `same_geometry == 0`, `coord_duplicate_count == 1`, exact `(district, normalized_market_name)` 1:1 bijection, and `point_in_geometry` containment against `boundary_geometries`) across **all 21 Indian states with canonical markets (`2,327` markets)** shows:

| Cohort / State | Canonical | LGD Linked | Bhuvan Total | Bhuvan Clean | Strict 1:1 Polygon OK | Held Twins (`AMBIGUOUS`) | Geometry Rejected | Unmatched |
|---|---|---|---|---|---|---|---|---|
| **P1.7 Completed Pilot (4 States)** | **383** | **383** | **889** | **645** | **92 (Already Verified)** | **102** | **59** | **130** |
| — Punjab | 164 | 164 | 189 | 162 | 51 *(Preserved)* | 56 | 12 | 45 |
| — Gujarat | 143 | 143 | 321 | 205 | 20 *(Preserved)* | 46 | 28 | 49 |
| — Karnataka | 50 | 50 | 193 | 147 | 17 *(Preserved)* | 0 | 10 | 23 |
| — Telangana | 26 | 26 | 186 | 131 | 4 *(Preserved)* | 0 | 9 | 13 |
| **P1.8 Cohort A — Low-Twin High-Clarity States** | **426** | **426** | **803** | **613** | **+75 Candidates** | **40** | **17** | **294** |
| — Rajasthan | 148 | 148 | 162 | 114 | **+36** | 38 | 14 | 60 |
| — West Bengal | 83 | 83 | 78 | 74 | **+21** | 2 | 2 | 58 |
| — Odisha | 11 | 11 | 103 | 88 | **+7** | 0 | 1 | 3 |
| — Kerala | 25 | 25 | 95 | 89 | **+5** | 0 | 0 | 20 |
| — Haryana | 11 | 11 | 149 | 127 | **+3** | 0 | 0 | 8 |
| — Andhra Pradesh | 10 | 10 | 271 | 182 | **+3** | 0 | 1 | 6 |
| — Other Clean States (TN `266` / KL / AS / TR / DL) | 270 | 270 | 274 | 245 | **+7** *(TN 4, AS 1, TR 1, DL 1)* | 0 | 5 | 258 |
| **P1.8 Cohort B — High-Volume Twin & District Review States** | **1,378** | **1,378** | **855** | **747** | **+123 Candidates** | **645** | **104** | **506** |
| — Maharashtra | 555 | 555 | 361 | 320 | **+49** | 228 | 40 | 238 |
| — Madhya Pradesh | 417 | 417 | 236 | 216 | **+48** | 233 | 23 | 113 |
| — Uttar Pradesh | 406 | 406 | 258 | 211 | **+26** | 184 | 41 | 155 |
| **Non-Candidate Small/Zero-Match States (HP, UK, CG, GA)** | 8 | 8 | 250 | 198 | 0 | 0 | 1 | 7 |
| **ALL INDIA TOTAL (21 States)** | **2,327** | **2,327** | **2,953*** | **2,328** | **297 (92 + 205)** | **787** | **187** | **1,056** |

*\*Note: Remaining `374` Bhuvan records lie in states/UTs with zero canonical markets in `agropulse_market.db` (e.g., Bihar, Jharkhand, J&K).*

---

## 4. Recommended Staged P1.8 Expansion Plan (Awaiting Review Approval)

1. **Preserve P1.7 Baseline (`92` verified points in `geobatch_4df47898bc7f42`):** Enforce read-only immutability checks in test assertions so existing verified markets are never modified or downgraded during P1.8 batches.
2. **Audit & Resolve Existing 100 Review Queue Items:** Expose batch-safe & individual resolution workflows in Data Lab & Admin (plus investigation of the `10` polygon-split Telangana/Karnataka rejections and `39` duplicate-geometry flags) without auto-merging any of the `51` Gujarat/Punjab twins.
3. **Staged Cohort A Expansion First (`Rajasthan, West Bengal, Odisha, Kerala, Haryana, Andhra Pradesh, Tamil Nadu, Assam, Tripura, Delhi`):** Stage clean 1:1 polygon-verified Bhuvan points (`+82` clean 1:1 points across Cohort A + minor states) through `DRY_RUN` -> Admin review -> explicit `APPROVED` batch, logging ambiguous twins (`40`) and geometry rejections (`22`) into `market_identity_review_queue`.
4. **Staged Cohort B Expansion (`Maharashtra, Madhya Pradesh, Uttar Pradesh`) After Cohort A Review:** High twin density (`645` canonical markets with duplicate `APMC` vs plain-name slugs in `agropulse_market.db`) makes strict dry-run + alias normalization + human queue gating mandatory (`+123` clean 1:1 candidates + queued review items).
5. **Farmer-Facing Explorer, Real Charts, Figma Page 13 (`13 — P1.8 Expanded Market Coverage`) & Multi-Viewport QA:** Upgrade Explorer & Admin UI with authentic agricultural/crop imagery, state coverage comparison, source freshness/monitoring, Recharts milestone & state breakdowns, full Figma Page 13 (`A–J` across Desktop, Tablet, Mobile Web, and Farmer Mobile App Light/Dark), and Playwright/Chrome live screenshots (`docs/evidence/p1_8/`).
