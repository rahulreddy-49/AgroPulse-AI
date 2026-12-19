# Phase 3E.2 — Targeted Real-World Data Densification & Market-Coordinate Linkage Report

**Project:** AgroPulse-AI (`C:\AgroPulseAI\AgroPulse-AI`)
**Branch / Initial HEAD:** `main` @ `d92cd95b825f5e13f3b9c92a5c1a820f81a526e9`

---

## Mandatory Final Safety Status

- **`PHASE_3E_2 = COMPLETED`** *(validated across tests, integrity checks, and zero-leakage provenance audits)*
- **`REAL_MARKET_DATA_ONLY = TRUE`**
- **`SYNTHETIC_PRICE_GENERATION = PROHIBITED`**
- **`ML_MODEL_RETRAINING = NOT_AUTHORIZED`**
- **`MODEL_FILES_MODIFIED = FALSE`**
- **`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`**
- **`FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`**

---

## 1. Executive Summary & Source Diagnostics

Phase 3E.2 resolved market-coordinate identities for the Punjab wheat candidate mandis (`Abohar APMC` and `Nawanshahar APMC`), diagnosed and fixed a Windows socket-binding timeout in `MarketIngestService._build_default_client` (plus added optional `District` / `Market` filter support to `sync_historical_resource`), acquired **all verified historical observations available from `data.gov.in` (`35985678-0d79-46b4-9ed6-6f13308a1d24`)** for the four prioritized candidate series, and backfilled **`14` chronological `<= 31`-day NASA POWER gridded weather chunks (`2025-11-01..2026-12-18`)** across all three target markets.

- **AGMARKNET Market Rows:** `9,642 -> 10,152` (`+510` verified official observations inserted; `89` pre-existing duplicates skipped cleanly; `0` rejected; `0` synthetic rows).
- **Live Idempotency Verification:** Re-running exact `Abohar APMC` acquisition fetched `95` rows with `0` inserts and `95` duplicates skipped.
- **NASA POWER Gridded Weather:** `560 -> 10,285` rows (`+9,725` inserted across `8` parameters, `410` valid days `2025-11-01..2026-12-15`; `75` `-999.0` fill-sentinel cells on unreleased tail dates `2026-12-16..2026-12-18` rejected cleanly without synthetic gap-filling; `is_direct_station_measurement = False`).
- **Exact Market-to-Weather Alignment Overlap:** Increased from **`13` rows -> `593` exact `(canonical_market_id, arrival_date)` matches**.

---

## 2. Verified Market Identity & Coordinate Linkage (`PHASE_3E_2_MARKET_LINKAGE_AUDIT.json`)

Implemented `MarketRepository.link_verified_agricultural_markets(...)` using strict exact matches against `agmarknet_verified = 1` rows in `agricultural_markets` and valid `geoboundaries_gbopen` polygons in `boundary_geometries`:

1. **`Abohar APMC` (`Punjab`, `Fazilka`) -> `IN_AGMARKNET_punjab_fazilka_abohar_apmc`:**
   - LGD / Geometry proof: `IN_LGD_DT_651` (`Fazilka`, `parent Punjab IN_LGD_ST_3`; `IN_LGD_SD_238 Abohar`), valid Polygon (`shape_id = 76128533B7291413308870`), centroid **`(30.375615, 74.19189)`** (`district_centroid`). Linked `95` observations cleanly.
2. **`Nawanshahar APMC` (`Punjab`, `Nawanshahr`) -> `IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc`:**
   - LGD / Geometry proof: `IN_LGD_DT_40` (`Shahid Bhagat Singh Nagar`, `parent Punjab IN_LGD_ST_3`; `IN_LGD_SD_218 Nawanshahr`), valid Polygon (`shape_id = 76128533B14984770113274`), centroid **`(31.126875, 76.15331)`** (`district_centroid`). Linked `73` observations cleanly.
3. **`Nizamabad APMC` (`Telangana`, `Nizamabad`) -> `india_telangana_nizamabad_nizamabad-turmeric-yard`:**
   - Preserved existing verified linkage (`18.6725, 78.0941`, `district_centroid`); now links `431` Turmeric observations cleanly.
4. All remaining `2,237` unresolved AGMARKNET source market tuples were kept explicitly unlinked (`NULL`).

---

## 3. Target Series Coverage Before vs After (`PHASE_3E_2_FORECASTING_SERIES_READINESS.json`)

| Candidate Series (`Crop / Market / Variety / Grade`) | Dates Before -> After | Date Span | Max Gap | Median Gap | Eligible `h=1` Transitions (`<=14d`) | Transitions w/ Prior NASA Weather | Preliminary Bucket After |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **`turmeric` / Nizamabad APMC / `Finger` / `Local`** | `17 -> 219` | `2025-11-06..2026-12-18` | `11d` | `1.0d` | **`218`** (`144` exact `1d`) | **`217`** | **`STRONGER_CANDIDATE`** |
| **`turmeric` / Nizamabad APMC / `Bulb` / `Local`** | `12 -> 210` | `2025-11-06..2026-12-18` | `11d` | `1.0d` | **`209`** (`135` exact `1d`) | **`208`** | **`STRONGER_CANDIDATE`** |
| **`wheat` / Abohar APMC / `Other` / `FAQ`** | `31 -> 95` | `2025-11-19..2026-10-06` | `29d` | `1.0d` | **`92`** (`49` exact `1d`) | **`92`** | **`MODERATE`** *(Wheat crop overall -> `STRONGER_CANDIDATE`)* |
| **`wheat` / Nawanshahar APMC / `Medium` / `FAQ`** | `29 -> 73` | `2025-11-07..2026-12-18` | `67d` | `1.0d` | **`67`** (`37` exact `1d`) | **`66`** | **`MODERATE`** |

### Honest Source Limitations Observed
- Official `data.gov.in` historical resource `35985678-0d79-46b4-9ed6-6f13308a1d24` returned records starting **November 2025** (`2025-11-19` Abohar, `2025-11-07` Nawanshahar, `2025-11-04` Nizamabad); `2024-01..2025-10` dates were not present in the API response for those markets.
- `Abohar APMC` has `95` total historical records in the upstream API (so `100+` on that single Punjab market is physically limited by the source, whereas **Nizamabad Turmeric `Finger/Local` (`219` dates) and `Bulb/Local` (`210` dates)** exceeded `200+` dates!).
- On `2026-07-07` (`Nizamabad APMC` Turmeric `Finger/Local`), the official upstream payload reported `min_price=10079`, `modal_price=13540`, `max_price=171735`, triggering a legitimate `wide_intraday_spread: ratio=17.04x` warning — confirming again why `modal_price` is much cleaner than `max_price`.
- Read-only probes (`limit=2`) of the secondary MP/UP wheat cluster confirmed high historical counts (`Badnawar APMC`: `554`, `Banthara APMC`: `708`, `Bijawar APMC`: `627`, `Begamganj APMC`: `829`), documented as a ready follow-up option if a `200+`-date single-market wheat anchor is needed later.

---

## 4. Verification Summary & Protected File Hashes (`PHASE_3E_2_DATA_INTEGRITY_REPORT.json`)

- **Pre-3E.2 Verified Backup:** `backend/data/agropulse_market.db.pre_3e2_backup.db` (`SHA-256: 50FE42DF984E875515C896579016ACA3834A8C8EC5D8C4D4415DFC093F7C86E3`, `integrity=ok`).
- **Post-3E.2 Production DB (`agropulse_market.db`):** `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, `0` composite duplicates in `market_observations` (`10,152` rows) or `weather_daily_observations` (`10,285` rows), new authorized SHA-256 `EEC5920A76E70B7F1ECD0D278027303E5E7C85DC11085AC907858411EF2EB18C`.
- **Protected `.joblib` & `.env` Hashes *(100% unchanged)*:**
  - `crop_price_v2.joblib`: `704A301DFE0BAFE13B9B9B63A7578440E6892B500CBC7CF99AB05139AD3E67B5`
  - `metadata_v2.joblib`: `9230C51D162E138ACE40CA576FC15834C64F2FEB2200C33B10392615D5D70EEC`
  - `scaler_v2.joblib`: `9787A81B58CE48C555DC97D9FD723A6EB6949B57A939497AF5ADC2EEE296F3E9`
  - `backend/.env`: `DFCB601BFE4B8C85E81F328796283E04613FBB255F8380D98182C824F0BDBFFC`
- **Backend Tests (`.\venv\Scripts\python.exe -m unittest discover -s tests -v`):** **`68/68` OK** (`+3` new Phase 3E.2 unit tests in `backend/tests/test_phase3e2_densification.py`).
- **Git Diff Check:** `exit 0`, zero whitespace errors.
