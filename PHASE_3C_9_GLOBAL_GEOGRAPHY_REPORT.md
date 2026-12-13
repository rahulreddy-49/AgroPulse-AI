# AgroPulse-AI — Phase 3C.9 Global Geography & India LGD Data Completion Report

**Generated:** 2026-12-13T15:28:40.693005+00:00  
**SQLite Database Integrity:** `ok` | Size: `31,551,488` bytes | SHA256: `CBC58DA4B38ED3F83CE380654BAC6E001171CF30C3D4A13C2ED265498A16D11F`  
**Structured Deliverables:** [`PHASE_3C_9_GEOGRAPHY_COVERAGE.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_9_GEOGRAPHY_COVERAGE.json), [`PHASE_3C_9_SOURCE_LICENSE_REGISTER.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_9_SOURCE_LICENSE_REGISTER.json)

---

## 1. Global Country & Territory Registry (`world_countries`)

Built from official IANA `tzdata iso3166.tab` (249 codes, Public Domain) enriched with GeoNames `countryInfo.txt` (252 rows, CC BY 4.0):

| Classification | Verification Status | Count | Notes |
| :--- | :--- | :---: | :--- |
| `sovereign_state` | `VERIFIED` | **194** | Sovereign UN / independent states with ISO alpha-2, alpha-3, numeric code, capital & currency |
| `dependent_territory` | `VERIFIED` | **49** | Explicit `parent_country_iso2` attribution (`GB`, `US`, `FR`, `NL`, `DK`, `NO`, `AU`, `NZ`, `FI`) |
| `special_territory` | `VERIFIED` | **6** | `AQ`, `EH`, `HK`, `MO`, `PS`, `TW` — not falsely forced as generic sovereign states |
| `disputed_or_former` | `PARTIALLY_VERIFIED` | **3** | Temporary / legacy codes (`XK`, `AN`, `CS`) |
| **Total Global Registry Entries** | — | **252** | Zero duplicates; zero invented codes |

*(Full 252-entry country-by-country breakdown is persisted in `PHASE_3C_9_GEOGRAPHY_COVERAGE.json` and queryable via paginated `GET /geo/countries`.)*

---

## 2. Administrative Hierarchy Across Countries (`admin_areas`)

Variable-depth hierarchy (`admin_level_definitions` covering custom schemas for `IN`, `US`, `BR`, `FR`, `AU`, `KE`, plus `DEFAULT`):

| Country ISO2 | Level | Level Code | Verification Status | Rows Imported |
| :---: | :---: | :--- | :--- | :---: |
| `AU` | 1 | `state_territory` | `PARTIALLY_VERIFIED` | 1 |
| `AU` | 2 | `lga` | `PARTIALLY_VERIFIED` | 2 |
| `BR` | 1 | `state` | `PARTIALLY_VERIFIED` | 2 |
| `BR` | 2 | `municipality` | `PARTIALLY_VERIFIED` | 4 |
| `FR` | 1 | `region` | `PARTIALLY_VERIFIED` | 2 |
| `FR` | 2 | `department` | `PARTIALLY_VERIFIED` | 2 |
| `IN` | 1 | `state_ut` | `VERIFIED` | 36 |
| `IN` | 2 | `district` | `VERIFIED` | 790 |
| `IN` | 3 | `subdistrict` | `VERIFIED` | 7112 |
| `IN` | 4 | `block` | `VERIFIED` | 7391 |
| `IN` | 5 | `district_panchayat` | `VERIFIED` | 698 |
| `IN` | 5 | `gram_panchayat` | `VERIFIED` | 12760 |
| `IN` | 5 | `panchayat_body` | `VERIFIED` | 596 |
| `IN` | 5 | `traditional_local_body` | `VERIFIED` | 14163 |
| `IN` | 5 | `urban_local_body` | `VERIFIED` | 5050 |
| `IN` | 5 | `village` | `VERIFIED` | 11450 |
| `KE` | 1 | `county` | `PARTIALLY_VERIFIED` | 2 |
| `KE` | 2 | `subcounty` | `PARTIALLY_VERIFIED` | 2 |
| `US` | 1 | `state` | `PARTIALLY_VERIFIED` | 3 |
| `US` | 2 | `county` | `PARTIALLY_VERIFIED` | 7 |

- **Geometry Reference Isolation (`geo_geometries`):** `198` country ADM1 metadata references stored separately (`[{'adm_level': 'ADM1', 'storage_status': 'OUTDATED', 'count': 1}, {'adm_level': 'ADM1', 'storage_status': 'REMOTE_REFERENCE_VERIFIED', 'count': 197}]`). Zero duplicated GeoJSON blobs inside `admin_areas`.
- **International Detailed Administrative Boundaries (`ADM2+` outside India seed):** `SOURCE_AVAILABLE` in external GeoBoundaries (`198` ADM1 references indexed) & GeoNames, deliberately NOT blindly downloaded in full village bulk.

---

## 3. India Maximum Official Detail (`india_lgd_08dec2026`, `GODL-India`)

Note on Direct Official Portal Access: `https://lgdirectory.gov.in/downloadDirectory.do` returned HTTP 200 with CAPTCHA (`has_captcha=True`). In strict compliance with security rules, we did not bypass the portal CAPTCHA and instead verified & imported official GODL-India snapshots published from LGD (`08Dec2026`, SHA256-verified).

### A. Official All-India LGD States & Union Territories (`36` / 36 Constitutional Units)

| # | LGD State Code | Official English Name | Type | Census 2001 | Census 2011 | Version | Status |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | `35` | Andaman And Nicobar Islands | union_territory | 35 | 35 | `LGD_v1` | `VERIFIED` |
| 2 | `28` | Andhra Pradesh | state | 28 | 28 | `LGD_v2` | `VERIFIED` |
| 3 | `12` | Arunachal Pradesh | state | 12 | 12 | `LGD_v1` | `VERIFIED` |
| 4 | `18` | Assam | state | 18 | 18 | `LGD_v1` | `VERIFIED` |
| 5 | `10` | Bihar | state | 10 | 10 | `LGD_v1` | `VERIFIED` |
| 6 | `4` | Chandigarh | union_territory | 4 | 4 | `LGD_v1` | `VERIFIED` |
| 7 | `22` | Chhattisgarh | state | 22 | 22 | `LGD_v1` | `VERIFIED` |
| 8 | `7` | Delhi | union_territory | 7 | 7 | `LGD_v1` | `VERIFIED` |
| 9 | `30` | Goa | state | 30 | 30 | `LGD_v1` | `VERIFIED` |
| 10 | `24` | Gujarat | state | 24 | 24 | `LGD_v1` | `VERIFIED` |
| 11 | `6` | Haryana | state | 6 | 6 | `LGD_v1` | `VERIFIED` |
| 12 | `2` | Himachal Pradesh | state | 2 | 2 | `LGD_v1` | `VERIFIED` |
| 13 | `1` | Jammu And Kashmir | union_territory | 1 | 1 | `LGD_v3` | `VERIFIED` |
| 14 | `20` | Jharkhand | state | 20 | 20 | `LGD_v1` | `VERIFIED` |
| 15 | `29` | Karnataka | state | 29 | 29 | `LGD_v1` | `VERIFIED` |
| 16 | `32` | Kerala | state | 32 | 32 | `LGD_v1` | `VERIFIED` |
| 17 | `37` | Ladakh | union_territory | 0 | 0 | `LGD_v1` | `VERIFIED` |
| 18 | `31` | Lakshadweep | union_territory | 31 | 31 | `LGD_v1` | `VERIFIED` |
| 19 | `23` | Madhya Pradesh | state | 23 | 23 | `LGD_v1` | `VERIFIED` |
| 20 | `27` | Maharashtra | state | 27 | 27 | `LGD_v1` | `VERIFIED` |
| 21 | `14` | Manipur | state | 14 | 14 | `LGD_v1` | `VERIFIED` |
| 22 | `17` | Meghalaya | state | 17 | 17 | `LGD_v1` | `VERIFIED` |
| 23 | `15` | Mizoram | state | 15 | 15 | `LGD_v1` | `VERIFIED` |
| 24 | `13` | Nagaland | state | 13 | 13 | `LGD_v1` | `VERIFIED` |
| 25 | `21` | Odisha | state | 21 | 21 | `LGD_v1` | `VERIFIED` |
| 26 | `34` | Puducherry | union_territory | 34 | 34 | `LGD_v1` | `VERIFIED` |
| 27 | `3` | Punjab | state | 3 | 3 | `LGD_v1` | `VERIFIED` |
| 28 | `8` | Rajasthan | state | 8 | 8 | `LGD_v1` | `VERIFIED` |
| 29 | `11` | Sikkim | state | 11 | 11 | `LGD_v1` | `VERIFIED` |
| 30 | `33` | Tamil Nadu | state | 33 | 33 | `LGD_v1` | `VERIFIED` |
| 31 | `36` | Telangana | state | 0 | 0 | `LGD_v1` | `VERIFIED` |
| 32 | `38` | The Dadra And Nagar Haveli And Daman And Diu | union_territory | 0 | 0 | `LGD_v1` | `VERIFIED` |
| 33 | `16` | Tripura | state | 16 | 16 | `LGD_v1` | `VERIFIED` |
| 34 | `9` | Uttar Pradesh | state | 9 | 9 | `LGD_v1` | `VERIFIED` |
| 35 | `5` | Uttarakhand | state | 5 | 5 | `LGD_v1` | `VERIFIED` |
| 36 | `19` | West Bengal | state | 19 | 19 | `LGD_v1` | `VERIFIED` |

### B. Telangana Deep Priority Verification (`State Code = 36`)

| Geographic Layer | Verified Official Count | Notes |
| :--- | :---: | :--- |
| Telangana Official LGD Districts | **33** | All 33 official districts (`501` Adilabad through new districts) |
| Telangana Official Mandals / Subdistricts | **621** | Linked via `parent_area_id` to verified district LGD codes |
| Telangana Gram Panchayats & PRI Local Bodies | **12760** GPs (+ MPs/ZPs) | Includes 565 Mandal Panchayats & 31 Zilla Parishads |
| Telangana Official LGD Villages | **11450** | Imported from `villages.08Dec2026.csv` filtered strictly to `State Code = 36` |
| Many-to-Many `village_to_gram_panchayat` Links (`admin_area_relationships`) | **15691** | Proves non-1:1 village-to-panchayat relationships cleanly without fabrication |

### C. Explicit Unimported / Deferred Tiers (Honest Gap Accounting)
- **Non-Telangana Villages & Rural Local Bodies (~600k Indian villages nationwide):** Marked `SOURCE_AVAILABLE` / deferred from blind bulk import so the application remains responsive; schema and batch importer support incremental state-by-state import cleanly.
- **ULB/Rural Wards:** Schema & relationships supported cleanly (`urban_local_body_wards` / `pri_local_body_wards` available in upstream LGD archive when needed).

---

## 4. Electoral Constituencies Layer (`electoral_constituencies` — Strictly Isolated)

Electoral boundaries and constituencies are never inserted into `admin_areas`:

| Country ISO2 | Constituency Type | Verification Status | Count |
| :---: | :--- | :--- | :---: |
| `IN` | `assembly` | `VERIFIED` | 4116 |
| `IN` | `parliamentary` | `VERIFIED` | 543 |

- Authority: Election Commission of India / Official LGD Constituency Registry (`08Dec2026`).
- Note: Constituency-to-village/local-body spatial overlap mapping schema (`electoral_admin_mapping`) is provisioned; cross-mapping files are flagged `SOURCE_AVAILABLE` (deferred cleanly).

---

## 5. Agricultural Markets Registry (`agricultural_markets`)

Agricultural markets remain strictly separated from administrative districts and linked safely via `admin_area_id`:

| Country ISO2 | Origin | AGMARKNET Verified | Verification Status | Markets Count |
| :---: | :--- | :---: | :--- | :---: |
| `AU` | Seeded | No | `PARTIALLY_VERIFIED` | 4 |
| `BR` | Seeded | No | `PARTIALLY_VERIFIED` | 8 |
| `FR` | Seeded | No | `PARTIALLY_VERIFIED` | 4 |
| `IN` | Observed AGMARKNET | Yes | `VERIFIED` | 2234 |
| `IN` | Seeded | No | `PARTIALLY_VERIFIED` | 65 |
| `IN` | Seeded | Yes | `VERIFIED` | 28 |
| `KE` | Seeded | No | `PARTIALLY_VERIFIED` | 4 |
| `US` | Seeded | No | `PARTIALLY_VERIFIED` | 14 |

- **Coordinate Transparency:** Only the 127 seeded markets carry pre-existing district-centroid coordinates (`coordinate_granularity = "district_centroid"`). All **2,234** AGMARKNET-discovered observed markets preserve raw source names with `lat = NULL, lng = NULL, coordinate_granularity = "none"` — **zero fabricated coordinates**.

---

## 6. Registered Data Sources, Checksums & Licensing Summary

| Source ID | Source Name | License | Commercial Use | Import Status | Records |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `agropulse_world_locations_seed` | AgroPulse-AI worldLocations.json | Internal Project Seed Data | Yes | `IMPORTED` | 0 |
| `data_gov_in_agmarknet` | data.gov.in AGMARKNET Daily & Historical Markets | Government Open Data License - India (GODL-India) | Yes | `IMPORTED` | 0 |
| `geoboundaries_gbopen` | geoBoundaries Open Political Boundary Database (gbOpen) | Dataset-specific (CC BY 4.0 / CC BY 2.5 IN / ODbL 1.0) | Yes | `IMPORTED_METADATA_ONLY` | 198 |
| `geonames_country_info` | GeoNames countryInfo.txt | Creative Commons Attribution 4.0 (CC BY 4.0) | Yes | `IMPORTED` | 252 |
| `iana_tzdata_iso3166` | IANA TZ Database iso3166.tab | Public Domain (RFC 6557) | Yes | `IMPORTED` | 249 |
| `india_lgd_08dec2026` | India Local Government Directory (LGD) Snapshot 08Dec2026 | Government Open Data License - India (GODL-India) | Yes | `IMPORTED` | 0 |

*(Full source provenance, `geo_import_runs` checkpoints, SHA256 hashes, and excluded non-commercial datasets such as GADM are recorded in [`PHASE_3C_9_SOURCE_LICENSE_REGISTER.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_9_SOURCE_LICENSE_REGISTER.json).)*

---

## 7. API Endpoints Added (Read-Only, Paginated, Filtered)

- `GET /geo/countries` — Paginated sovereign & dependent country/territory registry
- `GET /geo/hierarchy` — Multi-layer global & India LGD summary snapshot
- `GET /geo/administrative-units` — Variable-depth LGD & international administrative units (`country_iso2`, `level_order`, `level_code`, `parent_area_id`, `search`)
- `GET /geo/coverage` — Unified `Country -> Admin Area -> Crop -> Market -> Date` matrix separating all 8 flags
- `GET /geo/electoral` — Strictly separated Parliamentary & Assembly constituencies
- `GET /geo/markets` — Seeded & verified AGMARKNET markets linked to admin districts
- `GET /market/universal-coverage` — All 198 canonical crops across 12 categories
- `GET /crops/registry` — Paginated canonical crop catalog with evidence, local names & units
- `GET /crops/discovery` — Dynamic commodity discovery scan & review queue audit
