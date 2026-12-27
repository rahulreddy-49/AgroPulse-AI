# P1.7 — Trusted Market Data Acquisition & Geospatial Verification Report

## 1. Visual Reference Check (Phase 0 Honesty Disclosure)
- Checked `c:\AgroPulseAI\AgroPulse-AI\docs\design\visual-references\`: folder does **not** exist in the repository (`Test-Path` returned `False`). No visual reference images were fabricated or claimed as inspected; designs reuse existing AgroPulse-AI semantic tokens, typography, and approved Figma library patterns.

## 2. Trusted Source Assessment (Phase 1)

| Source ID | Source Name | Official URL | Owner | Coordinate Precision | Last Updated | License & Commercial Use | Known Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `isro_bhuvan_mandis_iom` | ISRO Bhuvan Agricultural Markets (India Geodata `india-agricultural-markets-2026-12`) | [mandis.gpkg.zip](https://github.com/yashveeeeeeer/india-geodata/releases/download/india-agricultural-markets-2026-12/mandis.gpkg.zip) / [bhuvan.nrsc.gov.in](https://bhuvan.nrsc.gov.in/) | National Remote Sensing Centre (NRSC), ISRO (via Indian Open Maps / DataMeet) | `FACILITY_POINT_EPSG4326` (3,327 records) | 2026-12-17 | CC0 1.0 compilation + NRSC/ISRO Bhuvan origin terms + DataMeet CC BY 4.0 outlines | Direct Bhuvan WFS endpoint currently disabled; snapshot contains 5 `check_state=1` and 621 `same_geometry=1` records excluded from auto-verification; excludes commodity prices. |
| `agmarknet_datagov_prices` | data.gov.in AGMARKNET Price APIs (`9ef84268` / `35985678`) | [api.data.gov.in](https://api.data.gov.in/) | Directorate of Marketing & Inspection (DMI), MoA&FW | `NONE_TEXT_ONLY` | 2026-12-18 | GODL-India (API key required) | Provides authoritative prices & State/District/Market strings (12,427 observations) with zero lat/lng coordinates. |
| `enam_portal_directory` | e-NAM National Agriculture Market Directory | [enam.gov.in](https://enam.gov.in/) | SFAC, MoA&FW | `INDIRECT_APP_ONLY` | 2026-12-01 | Government Public Reference Portal | No single public bulk CSV/REST download with WGS84 coordinates. |
| `pmgsy_geosadak_datameet` | PMGSY-III GeoSadak Rural Facilities (DataMeet Mirror) | [github.com/datameet/pmgsy-geosadak](https://github.com/datameet/pmgsy-geosadak) | MoRD / NRIDA (mirrored by DataMeet) | `RURAL_FACILITY_POINT` (>700k rural POIs) | 2024-01-01 | GODL-India / DataMeet attribution | Official `geosadak-pmgsy.nic.in` DNS unreachable; rural POI taxonomy mixes rural haats & storage without isolating regulated APMCs cleanly. |
| `bolbhav_mandi_map` | Gramhal Foundation Bolbhav Mandi Mapping | [github.com/Gramhal-Foundation/bolbhav-data](https://github.com/Gramhal-Foundation/bolbhav-data) | Gramhal Foundation | `NONE_ADMIN_MAPPING_ONLY` | 2025-01-01 | Open Repository LICENSE | Contains Hindi/English APMC district codes without latitude/longitude columns. |
| `agropulse_world_seed` | AgroPulse-AI `worldLocations.json` Baseline | `local://frontend/src/data/worldLocations.json` | AgroPulse-AI Seed Registry | `DISTRICT_CENTROID_ONLY` | 2026-12-13 | Internal Seed Data | Contains 127 district/city centroids (`93` IN + `34` global); permanently kept `UNVERIFIED` unless superseded by verified point evidence. |

## 3. Market Matching Methodology & Verification Standards (Phases 2–4)
- Reads verified `bhuvan_mandis_2026_12.gpkg.zip` (`SHA-256: 6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`, `3,327` records).
- Normalizes state, district, and market identity strings using `mandi_registry.py` (`STATE_OFFICIAL_ALIASES`, `DISTRICT_OFFICIAL_ALIASES`) and `normalize_market_identity_name` **without modifying or merging canonical `market_id`s**.
- **Strict Promotion Criteria for `EXACT_1TO1` -> `VERIFIED`:**
  1. Both canonical group cardinality and clean Bhuvan group cardinality equal `1` within `(country, normalized_state, normalized_district, normalized_name)`.
  2. Finite WGS84 coordinates, rejecting `(0, 0)` null-island.
  3. Bhuvan flags `check_state == 0`, `same_geometry == 0`, and coordinate uniqueness across all `3,327` source points (`coord_duplicate_count == 1`).
  4. Passes stored WGS84 polygon containment (`point_in_geometry` in `boundary_geometries`).
- Ambiguous normalized twins (e.g., `Babra` vs `Babra APMC`) and post-2016 district boundary reorganizations (e.g., Telangana `Bhainsa` -> Nirmal vs Adilabad) are routed to `market_identity_review_queue` (`AMBIGUOUS_TWIN` / `GEOMETRY_REJECTED`) for human administrator review.

## 4. 4-State India Pilot Results (Phase 5)
Pilot States: **Telangana, Karnataka, Gujarat, Punjab** (`geobatch_4df47898bc7f42`, staged `DRY_RUN`, explicitly approved `APPROVED`):

| Pilot State | Canonical Markets | Bhuvan Source Records | Strict 1:1 Verified (`VERIFIED`) | Ambiguous Twins Held (`AMBIGUOUS_TWIN`) | Geometry / Polygon Rejected (`GEOMETRY_REJECTED`) | Unmatched Canonical |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Telangana | 26 | 186 | **4** | 0 | 9 | 13 |
| Karnataka | 50 | 193 | **17** | 0 | 10 | 23 |
| Gujarat | 143 | 321 | **20** | 46 | 28 | 49 |
| Punjab | 164 | 189 | **51** | 56 | 12 | 45 |
| **Total Pilot** | **383** | **889** | **92** | **102** | **59** | **130** |

- **Platform-Wide Geospatial Coverage Impact (Verified Point Count):**
  - Baseline (P1.6): `0` verified points (`0%`), `133` unverified centroids, `2,228` unlocated (`2,361` total).
  - Post-Pilot (P1.7): **`92` verified facility-point markets (`3.9%`)**, `126` remaining unverified centroids, `2,143` unlocated (`2,361` total), plus `100` structured human-review queue items (`PENDING`).
  - Zero `agropulse_market.db` mutations; historical AGMARKNET observations (`12,427` rows) unchanged.

## 5. Visual QA & Screenshot Evidence (`docs/evidence/p1_7/`)

| Screenshot Filename | Module / View | Viewport | Theme | What Was Verified | Defects |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p17_explorer_verified_map_1440_light.png` | Global Explorer Map | `1440×900` | Light | `Polygons (36)`, `Verified Pins (92)` at overview zoom, unlocated exclusion strip (`2,235 additional markets lack verified coordinates`). | None |
| `p17_market_detail_provenance_1440_light.png` | Market Detail & Provenance | `1440×900` | Light | `Amreli` (`21.603, 71.222 (market_point)`, `BHUVAN_FACILITY_1TO1_RECONCILIATION`) + Haversine vs `Jasdan` (`48.1 km`), 10 AGMARKNET observations. | None |
| `p17_coverage_analytics_1440_light.png` | Coverage Dashboard & Analytics | `1440×900` | Light | Live metrics (`92 (3.9%)`), Recharts Status & State Coverage charts, Identity Review Outcomes (`100`), Source Registry (`6`), Quality Issues (`4,058`). | None |
| `p17_coverage_analytics_1440_dark.png` | Coverage Dashboard & Analytics | `1440×900` | Dark | Full Dark Mode contrast across KPI cards, both Recharts charts, source table, and country matrix. | None |
| `p17_admin_review_and_batches_1440_light.png` | Admin Review Queue & Batches | `1440×900` | Light | Authenticated `PLATFORM_ADMIN` at `/admin`: Review Queue (`100`), approved batch `geobatch_4df47898bc7f42`, 92 staged items preview. | None |
| `p17_admin_dryrun_preview_1440_light.png` | Admin Dry-Run Preview | `1440×900` | Light | Staged `CANDIDATE` row `DRY_RUN` batch with explicit `Approve` workflow without modifying pilot verified counts. | None |
| `p17_coverage_tablet_768_light.png` | Coverage Dashboard (Tablet) | `768×1024` | Light | Clean responsive stacking of Recharts charts and tables at 768px width. | None |
| `p17_mobile_map_390_light.png` | Mobile Explorer Map | `390×844` | Light | Map toolbar (`Verified Pins (92)`), Leaflet canvas, and bottom nav fit cleanly at 390px. | None |
| `p17_mobile_coverage_390_dark.png` | Mobile Coverage (Dark) | `390×844` | Dark | Mobile Dark Mode Recharts charts, review summary, and source registry fit cleanly at 390px. | None |
| `p17_mobile_coverage_320_light.png` | Mobile Coverage (320px) | `320×700` | Light | Recharts charts, KPIs, and horizontal-scroll tables fit inside 320px without page overflow. | None |
| `p17_mobile_markets_320_dark.png` | Mobile Markets & Detail (320px) | `320×700` | Dark | `Amreli` provenance detail and price table fit cleanly inside 320px Dark Mode. | None |

