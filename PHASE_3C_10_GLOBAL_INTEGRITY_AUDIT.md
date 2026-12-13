# AgroPulse-AI — Phase 3C.10 Global Registry Integrity & Data Validation Audit

**Audit Type:** STRICT READ-ONLY Verification of Phase 3C.9  
**Audit Date:** 2026-12-13  
**SQLite Database Audited:** `backend/data/agropulse_market.db` (`PRAGMA integrity_check = ok`, Size: `31,551,488` bytes, SHA256 unchanged pre/post-audit: `CBC58DA4B38ED3F83CE380654BAC6E001171CF30C3D4A13C2ED265498A16D11F`)  
**Companion Structured Audit Artifacts:**
- [`PHASE_3C_10_COUNTRY_COVERAGE_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_COUNTRY_COVERAGE_AUDIT.json)
- [`PHASE_3C_10_INDIA_LGD_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_INDIA_LGD_AUDIT.json)
- [`PHASE_3C_10_CROP_INTEGRITY_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_CROP_INTEGRITY_AUDIT.json)
- [`PHASE_3C_10_MARKET_ELECTORAL_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_MARKET_ELECTORAL_AUDIT.json)

---

## 1. Executive Verdict

All **core relational, referential, non-fabrication, and layer-separation invariants PASS** (`PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0 violations`, `0` orphan parent units across `60,073` `admin_areas` rows, `0` leaked electoral rows in admin tables, `0` fabricated coordinates across `2,234` unseeded AGMARKNET markets, `0` cross-crop alias collisions across `198` crops).

At the same time, this audit identifies **6 explicit data-completeness & edge-reconciliation findings** (Section 10) that must remain transparently disclosed and prioritized cleanly rather than masked behind passing tests.

---

## 2. Global Country & Territory Audit (`world_countries`)

Verified against IANA `tzdata/zoneinfo/iso3166.tab` (249 codes) and GeoNames `countryInfo.txt` (252 rows):

| Metric / Invariant | Verified Audit Result | Status |
| :--- | :---: | :--- |
| Total Entries in `world_countries` | **252** | PASS |
| Unique `country_iso2` | **252 / 252** (`0` duplicates) | PASS |
| Unique Non-Null `country_iso3` | **252 / 252** (`0` missing, `0` duplicates) | PASS |
| Unique Non-Null `numeric_code` | **252 / 252** (`0` missing, `0` duplicates) | PASS |
| Duplicate Official Names | **0** | PASS |
| Invalid / Missing Dependent Territory Parent Links | **0** (`bad_parents = []`) | PASS |

### Breakdown by Classification (`sovereignty_class`)
- `sovereign_state` (`VERIFIED`): **194**
- `dependent_territory` (`VERIFIED`, valid `parent_country_iso2` linked to `GB`, `US`, `FR`, `NL`, `DK`, `NO`, `AU`, `NZ`, `FI`): **49**
- `special_territory` (`VERIFIED`: `AQ`, `EH`, `HK`, `MO`, `PS`, `TW`): **6**
- `disputed_or_former` (`PARTIALLY_VERIFIED`: `XK`, `AN`, `CS`): **3**

---

## 3. Global Administrative Geography Coverage (`A..G` Stages & 198 geoBoundaries)

Every one of the `252` country/territory entries is audited across strict stage separation in [`PHASE_3C_10_COUNTRY_COVERAGE_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_COUNTRY_COVERAGE_AUDIT.json):

| Stage | Definition | Country Count | Scope Covered |
| :---: | :--- | :---: | :--- |
| **A** | Country registry entry only (no external ADM1 ref or local admin data) | **54** | Non-independent territories / unindexed small territories |
| **B** | Administrative dataset discovered (geoBoundaries `ADM1` metadata or seed) | **198** | `198` countries indexed in `geo_geometries` + `6` seed countries |
| **C** | Administrative dataset downloaded / locally present | **6** | `IN` (LGD `08Dec2026`), `AU`, `BR`, `FR`, `KE`, `US` (`worldLocations.json` seed) |
| **D** | Administrative units imported (`admin_areas > 0`) | **6** | `IN` (60,046 units), `US` (10), `BR` (6), `FR` (4), `KE` (4), `AU` (3) |
| **E** | Official administrative units `VERIFIED` | **1** | `IN` (official LGD Dec 2026; other 5 countries remain `PARTIALLY_VERIFIED` seed) |
| **F** | Actual GeoJSON / Shapefile boundary geometry imported | **0** | Metadata URLs only in `geo_geometries`; **zero polygons imported locally** |
| **G** | Detailed settlement / village data imported | **1** | `IN` — specifically **Telangana (`State Code 36`) only** (`11,450` villages) |

### Audit of the 198 `geoBoundaries` ADM1 Entries (`geo_geometries`)
- Total references: **198** (`0` unmatched country ISO2 codes)
- Verified source URL & non-empty license string: **198 / 198**
- **Metadata only (`local_cache_path IS NULL`):** **198 / 198**
- Downloaded or imported polygon geometries: **0**
- Outdated boundary flag: **1** (`gb_IN_ADM1` flagged `OUTDATED` because GeoBoundaries India `ADM1` is `boundaryYearRepresented=2011` prior to Telangana 2014 & Ladakh/J&K 2019).

---

## 4. India Official LGD Audit & Telangana Reconciliation

### A. CSV Row vs. SQLite Import Reconciliation (`08Dec2026` LGD Snapshot)

| Administrative Level | CSV Raw Rows | Unique LGD Codes in CSV | SQLite Imported | Delta & Verified Cause |
| :--- | :---: | :---: | :---: | :--- |
| `state_ut` (Level 1) | 36 | 36 | **36** | Exact match |
| `district` (Level 2) | 790 | 790 | **790** | Exact match |
| `subdistrict` (Level 3) | 7,112 | 7,112 | **7,112** | Exact match |
| `block` (Level 4) | 7,407 | 7,391 | **7,391** | **16 multi-district CD blocks** share the same LGD `Development Block Code` across split districts |
| `district_panchayat` (Level 5) | 740 | 698 | **698** | **42 duplicate `District Panchayat Code` rows** in upstream CSV collapsed cleanly on primary PK |
| `urban_local_body` (Level 5) | 5,050 | 5,050 | **5,050** | Exact match |
| `traditional_local_body` (Level 5) | 14,163 | 14,163 | **14,163** | Exact match |

### B. Telangana Deep Priority Verification (`State Code = 36`) & Overlap Accounting
- **Telangana Official Counts:** **33** Districts, **621** Mandals (`subdistrict`), **11,450** Villages, **12,760** Gram Panchayats (+ 565 Mandal Panchayats & 31 Zilla Parishads), **15,691** `village_to_gram_panchayat` links.
- **Overlap vs. National Totals:**
  - Telangana's **33 Districts** and **621 Mandals** ARE subsets of the **790** national Districts and **7,112** national Subdistricts (`0` overlap double-counting inside `admin_areas`).
  - Telangana's **11,450 Villages** and **12,760 Gram Panchayats** represent **100%** of current `village` and `gram_panchayat` rows in SQLite because non-Telangana villages (~600k nationwide) are deliberately deferred.
- **Parent-Child & Cardinality Integrity:**
  - Orphan `parent_area_id` references across all `60,073` `admin_areas`: **0**
  - Villages in Telangana linked cleanly to verified Telangana Mandals: **11,450 / 11,450** (`0` unmatched)
  - Orphan rows in `admin_area_relationships`: **0**
  - **Many-to-Many Proof:** **3,639** Telangana villages map to `> 1` Gram Panchayat, **2,001** Gram Panchayats contain `> 1` village, and **1,133** urban/uninhabited villages have `0` rural GP links (belonging to Urban Local Bodies instead).
  - Duplicate LGD `local_code` within any `level_code`: **0**; Placeholder Census `'00'`/`'00000'` codes: **0**.

---

## 5. Electoral Constituencies Registry Audit (`electoral_constituencies`)

- **Total Records:** **4,659** (`543` `parliamentary` + `4,116` `assembly`), **4,659** unique `constituency_id`s.
- **Provenance & State Alignment:** `0` missing `official_authority` / `boundary_version` / `source_id` / `effective_dates`; `0` invalid LGD `state_code` links.
- **Layer Separation:** **0** electoral records leaked into `admin_areas`.
- **Homonymous Assembly Names (`12` verified pairs within states):** Bihar (`Kalyanpur`, `Pipra`), West Bengal (`Bishnupur`), Gujarat (`Mahuva`, `Mandvi`, `Mangrol`, `Jetpur`, `Kalol`), Andhra Pradesh (`Gannavaram`, `Prathipadu`), Tamil Nadu (`Tiruppattur`), Rajasthan (`Shahpura`) — verified as genuine distinct reserved/geographical ECI seats distinguished cleanly by official `Assembly Constituency Code`.
- **Gap:** `electoral_admin_mapping = 0` (`constituencies_mapping_pri` / `urban` crosswalk remains unimported / `SOURCE_AVAILABLE`).

---

## 6. Agricultural Markets Audit (`agricultural_markets`)

- **Total Markets Audited:** **2,361** (`0` duplicate normalized tuples, `0` bad `admin_area_id` foreign keys):
  - **2,234** India observed AGMARKNET markets (`VERIFIED`, `is_seed=0`, `lat=NULL, lng=NULL, coordinate_granularity='none'`, **0 fabricated coordinates**).
  - **93** India canonical seed hubs (`28` AGMARKNET-matched `VERIFIED` + `65` `PARTIALLY_VERIFIED`, `coordinate_granularity='district_centroid'`).
  - **34** International seed hubs (`AU` 4, `BR` 8, `FR` 4, `KE` 4, `US` 14 — all `PARTIALLY_VERIFIED`, district centroids only, synthetic demo price context).
- **Administrative Linking Precision:**
  - **1,838** (`77.8%`) markets linked cleanly down to verified **District (`level 2`)** `area_id`.
  - **523** (`22.2%`) markets linked conservatively to **State (`level 1`)** fallback because raw AGMARKNET strings reflect pre-bifurcation or variant district spellings (zero unsafe fuzzy district guesses).

---

## 7. Universal Crop Integrity Audit (`198` Crops & `77` Unresolved)

- **Catalogue Consistency:** `198` in-memory `CropRegistry` entries == `198` rows in `crop_registry_catalog` SQLite == `198` entries in `PHASE_3C_9_CROP_MAPPING_AUDIT.json` (`0` missing, `0` extra, `0` observation count mismatches across `9,642` rows).
- **Cross-Crop Alias Safety:** `0` alias token collisions across distinct `crop_id`s. *(Minor hygiene finding: 4 crops — `lentil_masoor`, `green_gram_moong`, `black_gram_urad`, `green_beans` — each list two spacing-equivalent variants within their own `official_agmarknet_names` tuple.)*
- **Non-Crop Isolation:** **0** non-crop observations (`Firewood`, `Wood`, livestock, aquaculture) leaked into verified canonical crops.
- **Unresolved `77` Cases Breakdown ([`PHASE_3C_10_CROP_INTEGRITY_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_10_CROP_INTEGRITY_AUDIT.json)):**
  - **`3` Held in `NEEDS_REVIEW`:** `coconut` (mixed ₹/1000 nuts vs ₹/quintal), `ginger` (`Ginger(Green)` vs `Ginger(Dry)`), `chili_pepper` (`Green Chilli` vs dried `Chili Red`/`Dry Chillies`).
  - **`74` Registered `UNKNOWN`:** Remaining fodder grasses (14), specialty medicinal/aromatic herbs (21), minor millets/pseudocereals/regional crops (15), temperate/exotic fruits & specialty crops (24) with no verified official AGMARKNET string.

---

## 8. API Endpoint & Security Audit

All **9** Phase 3C.9 endpoints tested via `TestClient` against an isolated read-only copy of `agropulse_market.db`:

| Endpoint | HTTP | Audited Behavior |
| :--- | :---: | :--- |
| `GET /geo/countries?limit=10&offset=5` & `?search=PR` | 200 | Paginated (`252` total), exact ISO match `PR` -> `dependent_territory`, `parent=US` |
| `GET /geo/hierarchy` | 200 | Live counts match SQLite (`252` countries, `4,659` electoral, `2,361` markets, `198` geoms) |
| `GET /geo/administrative-units` (`IN` district & `ZZ` empty) | 200 | `790` districts for `IN`; clean `total=0, items=[]` for `ZZ` |
| `GET /geo/coverage` (`IN` vs `US`) | 200 | Discloses `VERIFIED` for India observations and explicit `SOURCE_UNAVAILABLE` for `US` (no false completeness!) |
| `GET /geo/electoral` (`parliamentary` & `assembly`) | 200 | Cleanly returns `543` PC and `4,116` AC separately |
| `GET /geo/markets` | 200 | Paginated `2,327` IN + `34` international markets |
| `GET /market/universal-coverage` | 200 | Returns all `198` crops + quarantined + provenance counts |
| `GET /crops/registry` & `GET /crops/discovery` | 200 | Filters cleanly; `72` unique source commodities, `0` credential leaks |

---

## 9. Database, Code & Suite Verification Results

- **SQLite `PRAGMA integrity_check`:** `["ok"]` (`0` errors)
- **SQLite `PRAGMA foreign_key_check`:** `0` violations across **18** tables & **24** indexes
- **`git diff --check`:** Exit `0`
- **Backend Suite (`python -m unittest discover -s tests -p "test_*.py"`):** **Ran 47 tests in 28.097s — OK** (`0` failures, `0` skips)
- **Frontend Verification:**
  - `npx tsc -p tsconfig.json --noEmit --pretty false` — Exit `0`
  - `node --test tests/*.test.mjs` — **5/5 passed** (`0` failed)
  - `npm run build` — Exit `0` (`15.22s`)
- **Hash Integrity:** Production `agropulse_market.db` and all three `.joblib` artifacts remained **byte-for-byte unchanged** throughout Phase 3C.10.

---

## 10. Unresolved Issues & Recommended Remediation Priorities

1. **Priority 1 — Historical AGMARKNET District Alias Mapping (`523` State-Only Markets):** Add verified historical-to-LGD district crosswalk aliases (`K.V.Rangareddy`, `Warangal Urban`, pre-split district names) to upgrade safe market->district linking above `77.8%` without guessing.
2. **Priority 2 — Multi-District `Block` (`16`) & `District Panchayat` (`42`) Cross-Links:** Record multi-district Block/ZP secondary parent links in `admin_area_relationships` so all `7,407` block rows and `740` DP rows from official LGD CSVs have explicit parent edges.
3. **Priority 3 — Electoral-to-Admin Spatial Crosswalk & Updated India `ADM1` Polygon Source:** Import ECI/LGD `constituencies_mapping_pri`/`urban` into `electoral_admin_mapping` and replace `OUTDATED` 2011 `gb_IN_ADM1` geometry reference with a post-2019 Survey of India / ODbL/GODL boundary release.
4. **Priority 4 — Crop Registry Tuple Normalization & High-Value Unit Disambiguation:** Deduplicate the `4` same-crop spacing strings in `official_agmarknet_names`, and design explicit sub-commodity splitting (`Ginger(Green)` vs `Ginger(Dry)`, `Green Chilli` vs `Dry Chillies`) so those high-volume `NEEDS_REVIEW` crops can graduate cleanly to historical collection.
5. **Priority 5 — Nationwide India Village & GP Batch Import (On-Demand):** Extend LGD village/GP import beyond Telangana (`State Code 36`) using bounded state-by-state batch jobs when downstream forecasting targets specific agricultural districts.

