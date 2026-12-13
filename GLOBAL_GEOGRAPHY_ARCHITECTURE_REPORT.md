# AgroPulse-AI — Global Agricultural Geographical Intelligence Architecture & Coverage Report

**Generated:** 2026-12-13  
**Phase Scope:** Phase 3C.8 Global Geography & Spatial-Crop Architecture Deliverable  
**Zero-Fabrication Rule Applied:** Every geographical entry, code, coordinate, and link carries an explicit verification status. No country codes, subdivisions, electoral constituencies, or coordinates were invented.

---

## 1. Architectural Separation Principle

Global geographical intelligence in AgroPulse-AI strictly isolates **three independent spatial hierarchies** plus non-hierarchical postal overlays:

1. **Administrative Hierarchy (`admin_areas` indexed by `admin_level_definitions`)**
   - Variable sovereign depth (country-configured levels 1..N rather than hardcoding every country to State -> District).
2. **Electoral Geography (`electoral_constituencies` + `electoral_admin_mapping`)**
   - Strictly separated from administrative districts and agricultural markets. Modeled as many-to-many spatial overlaps with `admin_areas` because Parliamentary (Lok Sabha / congressional) and Assembly constituencies frequently cross district boundaries.
3. **Agricultural Geography (`agricultural_markets` & `agro_climatic_zones`)**
   - Physical trading yards (APMCs, Mandis, Rythu Bazars, wholesale terminals, grain depots) and ICAR/USDA agro-climatic production zones anchored to ISO country + observed admin keys without merging district identities into mandi identities.
4. **Non-Hierarchical Overlays:** Postal/ZIP/PIN codes are treated as auxiliary metadata—never authoritative administrative parents.

---

## 2. Canonical Relational Schema Design

### Core Tables
1. `world_countries`: `country_iso2 (PK)`, `official_name`, `country_iso3 (NULL if unverified)`, `numeric_code (NULL if unverified)`, `iso_status`, `iso_source`, `admin_coverage_status`, `electoral_coverage_status`, `agricultural_market_status`.
2. `admin_level_definitions`: `(country_iso2, level_order) PK`, `level_code`, `level_label`, `authority_entity`, `mandatory`.
3. `admin_areas`: `area_id (PK)`, `country_iso2`, `level_order`, `parent_area_id`, `canonical_name`, `official_local_code` (e.g., LGD / FIPS / IBGE / INSEE / ASGS / KNBS), `geo_status`.
4. `electoral_constituencies`: `constituency_id (PK)`, `country_iso2`, `chamber_type`, `constituency_name`, `delimitation_year`, `geo_status`.
5. `electoral_admin_mapping`: `(constituency_id, area_id) PK`, `overlap_type` (`contains | intersects`), `geo_status`.
6. `agricultural_markets`: `market_id (PK)`, `country_iso2`, `admin_level_1`, `admin_level_2`, `market_name`, `lat`, `lng`, `coordinate_granularity` (`exact_yard | district_centroid | none`), `geo_status`.
7. `agro_climatic_zones`: `zone_id (PK)`, `country_iso2`, `zone_name`, `framework`, `geo_status`.
8. Spatial-Crop Linkage: `market_observations (country -> state -> district -> market -> canonical_crop_id -> arrival_date)`.

---

## 3. Verified Data Inventory & Status Breakdown

Exact metrics verified from [backend/services/global_geo_registry.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/global_geo_registry.py) and generated deliverables in `backend/data/geo/`:

### A. Sovereign Country Registry (`backend/data/geo/world_countries.json`)
- **Total Canonical Entries:** **249** ISO 3166-1 alpha-2 countries/territories loaded directly from local IANA TZ Database `tzdata/zoneinfo/iso3166.tab`.
- **ISO Verification Status:** `VERIFIED` for all `249` `alpha-2` codes and official short names (`country_iso3` & `numeric_code` intentionally left `null` rather than invented).
- **Market / Admin Coverage Tiers Across Countries:**
  - `IN` (India): `admin_coverage_status = PARTIALLY_VERIFIED`, `agricultural_market_status = VERIFIED`, `price_data_status = VERIFIED_HISTORICAL_AND_DAILY_AGMARKNET`, `electoral_coverage_status = SOURCE_UNAVAILABLE`.
  - `US`, `BR`, `FR`, `AU`, `KE` (`worldLocations.json` seeded markets): `admin_coverage_status = PARTIALLY_VERIFIED`, `agricultural_market_status = PARTIALLY_VERIFIED`, `price_data_status = SYNTHETIC_DEMO_ONLY`, `electoral_coverage_status = SOURCE_UNAVAILABLE`.
  - Remaining **243** sovereign countries/territories: `admin_coverage_status = SOURCE_UNAVAILABLE`, `agricultural_market_status = SOURCE_UNAVAILABLE`, `price_data_status = NO_SOURCE_DATA`.

### B. Country-Specific Administrative Hierarchies (`backend/data/geo/admin_level_definitions.json`)
- **India (`IN`):** `State / Union Territory` -> `District` -> `Subdistrict / Tehsil / Taluk / Mandal` -> `CD Block / Mandal Parishad` -> `Village / Gram Panchayat / Municipality / ULB` + non-hierarchical `PIN Code` overlay (LGD authoritative model).
- **United States (`US`):** `State / Federal District / Territory` -> `County / Parish / Borough` -> `City / Town / CDP` + `ZIP Code`.
- **Brazil (`BR`):** `Federative Unit (Estado / DF)` -> `Municipality` -> `Sub-Municipal District` + `CEP`.
- **France (`FR`):** `Region` -> `Department` -> `Commune` + `Code Postal`.
- **Australia (`AU`):** `State / Territory` -> `Local Government Area (LGA) / ASGS SA2-SA4` + `Postcode`.
- **Kenya (`KE`):** `County` -> `Sub-County` -> `Ward` + `Kenya Postal Code`.
- **Global Default Fallback:** `admin_level_1 -> admin_level_2 -> admin_level_3`.

### C. India Administrative Coverage Audit (`backend/data/geo/india_admin_coverage.json`)
- **Expected Constitutional Level 1 Divisions:** 36 (28 States + 8 UTs).
- **States/UTs in Registry/DB:** **21** combined (`20` with verified live/historical AGMARKNET observations; Assam, Bihar, Chattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Karnataka, Keralam, Madhya Pradesh, Maharashtra, NCT of Delhi, Odisha, Punjab, Rajasthan, Tamil Nadu, Telangana, Tripura, Uttar Pradesh, Uttarakhand, West Bengal via seed).
- **Districts Observed in AGMARKNET DB:** **378** (`PARTIALLY_VERIFIED` for trading-district strings; awaiting LGD codes).
- **Subdistrict / Tehsil / Taluk / Mandal:** `SOURCE_UNAVAILABLE` (0 loaded; LGD dataset not yet ingested).
- **Blocks / Gram Panchayats / Villages / ULBs:** `SOURCE_UNAVAILABLE` (0 loaded).
- **LGD Codes Coverage:** `SOURCE_UNAVAILABLE`.

### D. Electoral Constituencies Separation Report (`backend/data/geo/electoral_coverage_report.json`)
- **Status:** `SOURCE_UNAVAILABLE`
- **Parliamentary Constituencies Loaded:** `0`
- **Assembly Constituencies Loaded:** `0`
- **Policy:** Kept strictly separated from `admin_areas` and `agricultural_markets`; no fabricated constituencies or delimitation approximations included.

### E. Agricultural Market & Agro-Climatic Registry (`backend/data/geo/agricultural_markets_geo.json`)
- **Canonical Seeded Markets:** **90** across 6 countries (**56** India markets across 12 states/28 districts; **34** non-India seeded hubs across US/BR/FR/AU/KE) with explicit `coordinate_granularity = "district_centroid"`.
- **Observed AGMARKNET Source Mandi Tuples (`(state, district, market)`):** **2,276** distinct tuples (`2,210` distinct market names).
- **Canonical Matched Mandi Tuples in DB:** **28** distinct canonical market IDs covering **201** observations (remaining resolved tuples flagged explicitly in `unmapped_markets` for verified matching).
- **Agro-Climatic Zones (`IN_ACZ_01`..`IN_ACZ_15`):** All **15** ICAR Agro-Climatic Regions listed as reference taxonomy (`PARTIALLY_VERIFIED` — taxonomy verified, polygon shapefiles awaiting spatial import).

### F. Source & Licensing Register (`backend/data/geo/source_licensing_register.json`)

| Source | Coverage | License | Commercial Use | Ingestion Status |
| :--- | :--- | :--- | :--- | :--- |
| **IANA TZ Database `iso3166.tab`** | Global (`249` ISO 3166-1 alpha-2) | Public Domain (RFC 6557) | Yes | `VERIFIED` |
| **data.gov.in AGMARKNET** | India States/Districts/Mandis/Prices | GODL-India | Yes (with attribution) | `VERIFIED` |
| **AgroPulse `worldLocations.json`** | 6 Countries seeded yards | Project Seed Metadata | Yes | `PARTIALLY_VERIFIED` |
| **India LGD (`lgdirectory.gov.in`)** | India States -> Villages/ULBs + codes | GODL-India (OGD extracts) | Yes (with attribution) | `SOURCE_UNAVAILABLE` |
| **Election Commission of India (ECI)** | Parliamentary & Assembly Boundaries | ECI Public Reference | Verify per shapefile | `SOURCE_UNAVAILABLE` |
| **geoBoundaries** | Global ADM0–ADM2 polygons | CC BY 4.0 / ODbL | Yes (with attribution) | `SOURCE_UNAVAILABLE` |
| **GeoNames** | Global ADM1–ADM4 gazetteer | CC BY 4.0 | Yes (with attribution) | `SOURCE_UNAVAILABLE` |
| **GADM** | Global ADM0–ADM3 boundaries | **Academic / Non-Commercial Only** | **No (Restricted)** | `NOT_APPLICABLE` (Excluded) |

---

## 4. Recommended Next Geo Integration Steps (Without Fabrication)

1. Ingest official **Local Government Directory (LGD)** CSV/JSON extracts from `data.gov.in` / `lgdirectory.gov.in` to populate canonical `lgd_state_code`, `lgd_district_code`, `subdistrict/tehsil/taluk/mandal`, `CD Block`, and `Gram Panchayat` tables.
2. Ingest verified **ISO 3166-1** alpha-3 & numeric metadata (`pycountry` or UN/ISO open table) and **geoBoundaries** (`CC BY 4.0`) ADM1/ADM2 polygons.
3. Import official **Election Commission of India (ECI)** delimitation layers cleanly into `electoral_constituencies` and `electoral_admin_mapping` (strictly isolated from market districts).
4. Expose `/geo/hierarchy` (already implemented as read-only preview in [backend/main.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/main.py#L440-L448)) to drive regional UI selectors cleanly.

