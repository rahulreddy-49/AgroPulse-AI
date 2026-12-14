# AgroPulse-AI — Phase 3D.3.2: Final FAOSTAT Ingestion Readiness & Data Quality Architecture Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DOCUMENTATION ONLY** — Zero SQLite tables created, zero schema migrations applied, zero ingestion scripts added, zero `.joblib` or `.env` changes.  
**Predecessor Design:** [`PHASE_3D_3_1_FUTURE_INGESTION_DESIGN.md`](./PHASE_3D_3_1_FUTURE_INGESTION_DESIGN.md)

**Locked Successor Specification:** [`PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md`](./PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md) & [`PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql`](./PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql)

> [!WARNING]
> **Superseded Draft Schema Notice:** This Phase 3D.3.2 draft is preserved as part of the engineering audit trail. Its SQL schema and validation bullets have been superseded by [`PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql`](./PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql) and [`PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md`](./PHASE_3D_3_2_1_FINAL_INGESTION_SPECIFICATION.md) (adding all 21 revision-log fields, removing numeric `value` storage for `Flag='X'`, replacing `FARM_GATE_OR_FIRST_SALE` with `price_stage_status`, removing universal `SLC` preference, and locking commercial licensing to `BLOCKED`).

---

## 1. Strict Domain & Provenance Isolation Guarantee

FAOSTAT domains represent **annual/monthly national macro aggregates** (`tonnes`, `hectares`, `kg/ha`, national annual farm-gate prices in `LCU`/`SLC`/`USD`, unitless `PPI`). When Phase 3D.4 implements ingestion:

- **NEVER insert FAOSTAT records** into:
  - `market_observations` (India AGMARKNET daily APMC mandi quotes in `INR/quintal`),
  - `international_commodity_benchmarks` (EC Agri-Food weekly cereal quotes & World Bank Pink Sheet export indices), or
  - `weather_daily_observations` (NASA POWER gridded daily agroclimatology).
- Every persisted FAOSTAT row must retain `data_classification = 'HISTORICAL_OBSERVATION'`, verbatim `flag` (`A`/`E`/`I`/`B`/`P`), `note`, `area_code`, `area_m49`, `item_code`, `cpc_code`, `element_code`, `unit`, `payload_id`, `payload_sha256`, and `dataset_date_update` metadata linked cleanly to `raw_ingestion_payloads`, `ingestion_runs`, `ingestion_partition_outcomes`, `external_rejected_records`, and `source_watermarks`.

---

## 2. Historical Revision, Partition Atomicity & Coverage-Drop Guard (`Step 7`)

### 2.1 Explicit `faostat_revision_log` Schema Design
FAOSTAT periodically updates historical official/estimated figures across bulk `DateUpdate` releases (e.g., `Flag = 'P'` or `'E'` transitioning to `'A'`, or backward value corrections). Naive `INSERT OR IGNORE` silently discards FAO revisions when `payload_sha256` changes.

```sql
-- DESIGN SPECIFICATION ONLY (DO NOT EXECUTE IN PHASE 3D.3.2)
CREATE TABLE IF NOT EXISTS faostat_revision_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,           -- e.g. 'faostat_crop_production_stats', 'faostat_producer_prices'
    record_key TEXT NOT NULL,           -- deterministic composite key e.g. 'area=100|item=27|elem=5510|year=2023|month=NA'
    old_value REAL,
    old_flag TEXT,
    old_unit TEXT,
    old_payload_id INTEGER REFERENCES raw_ingestion_payloads(id),
    old_payload_sha256 TEXT,
    new_value REAL NOT NULL,
    new_flag TEXT NOT NULL,
    new_unit TEXT NOT NULL,
    new_payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    new_payload_sha256 TEXT NOT NULL,
    dataset_date_update TEXT NOT NULL,  -- DateUpdate from datasets_E.json / release manifest
    revised_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_faostat_rev_table_key
    ON faostat_revision_log (table_name, record_key, revised_at DESC);
```

**Idempotent Update Logic:**
1. Check `payload_sha256`: if identical to the latest `completed` payload for that partition, short-circuit (`duplicate_archive_skipped`).
2. Inside the partition transaction (`BEGIN ... COMMIT`):
   - If the composite unique key does not exist -> `INSERT` new row (`inserted_count += 1`).
   - If the composite unique key exists AND `(old_value, old_flag, old_unit) == (new_value, new_flag, new_unit)` -> skip cleanly (`unchanged_duplicate_count += 1`).
   - If `(old_value, old_flag, old_unit) != (new_value, new_flag, new_unit)` -> `INSERT` immutable old→new audit row into `faostat_revision_log` AND `UPDATE` target row (`revised_count += 1`).

### 2.2 Transactional Partition Boundaries & Rollback
Consistent with Phase 3D.2.1 safety hardening in [`backend/services/external_data_repository.py`](./backend/services/external_data_repository.py):
- Bulk CSV ingestion runs in bounded logical partitions (e.g., `(source_id, year_window)` such as `5-year` chunks or `(source_id, area_code_batch)`), keeping SQLite lock hold times bounded.
- **Per-Partition Atomic Transaction:** Each partition inserts its manifest row in `raw_ingestion_payloads` (without storing multi-MB ZIP binary blobs in SQLite TEXT), writes all accepted inserts/updates, writes `faostat_revision_log` entries, logs invalid records to `external_rejected_records`, writes `ingestion_partition_outcomes`, and advances `source_watermarks` **inside one SQLite transaction**.
- Any exception, validation breach, or disk/constraint failure rolls back that partition cleanly, leaving zero partial rows or advanced watermarks, and logs an isolated `failed` outcome on `ingestion_runs` / `ingestion_partition_outcomes`.

### 2.3 Empty Strings (`Flag M / L`) vs. Legitimate Zeros (`Flag A`) & Coverage-Drop Guard
- **Strict Blank Check:** Inspect `(row["Value"] or "").strip() == ""` **before** numeric parsing. If empty (primarily `Flag = 'M'` — `94,355` rows in `QCL`, or `'L'`), increment `missing_values_skipped` and **do NOT coerce to `0.0`** (legitimate zero production/area like Afghanistan almonds `1961–1963` appears explicitly as `'0.000000'` with `Flag = 'A'`).
- **Pre-Commit Coverage-Drop Guard:** Compare accepted non-empty row counts per `(source_id, year_window)` or `(source_id, area_code='100')` against the previous completed archive baseline (`DateUpdate`). If row coverage drops by `> 10%`, emit a `COVERAGE_DROP_WARNING` flag on `ingestion_runs`, require explicit override flag (`--allow-coverage-drop`) before advancing watermarks, and abort partition commit in automated scheduled runs.

---

## 3. Target Logical SQLite Architecture (`Step 9` — Strictly Documentation)

### 3.1 Reused Infrastructure Tables
- `raw_ingestion_payloads`: Store bulk ZIP metadata JSON in `raw_payload` (`{"archive_url": ..., "zip_bytes": ..., "date_update": ..., "main_csv": ..., "sha256": ...}`), keeping SQLite lean instead of embedding `32 MB` blobs.
- `ingestion_runs`, `ingestion_partition_outcomes`, `source_watermarks`, `external_rejected_records`: Reused identically with `source_id IN ('faostat_qcl', 'faostat_pp', 'faostat_rl')`.

### 3.2 Country Reconciliation & Anti-Double-Count Enforcement
Before any row enters a FAOSTAT target table, classify `(area_code, area_m49)` strictly per [`PHASE_3D_3_2_COUNTRY_CURRENCY_SEMANTICS.json`](./PHASE_3D_3_2_COUNTRY_CURRENCY_SEMANTICS.json):
- `is_regional_aggregate = 1` when `area_code >= 5000` (`34` entities: `World`, `Asia`, etc.) OR `area_code == 351` (`China` aggregate over `41`, `96`, `128`, `214`).
- `is_historical_former_entity = 1` when `area_code IN (15, 51, 62, 186, 206, 228, 248)` (`Belgium-Luxembourg`, `Czechoslovakia`, `Ethiopia PDR`, `Serbia and Montenegro`, `Sudan (former)`, `USSR`, `Yugoslav SFR`).
- `country_iso2 TEXT` (nullable) joined deterministically via UN M49 (`world_countries.numeric_code`), remaining `NULL` for historical/aggregate entities.

### 3.3 Domain-Separated Target Tables (SQL Specification Only)

```sql
-- DESIGN SPECIFICATION ONLY (DO NOT EXECUTE IN PHASE 3D.3.2)

-- 1. Production Volume (`QCL` Element 5510, Unit 't')
CREATE TABLE IF NOT EXISTS faostat_crop_production_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_qcl',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    is_regional_aggregate INTEGER NOT NULL CHECK (is_regional_aggregate IN (0, 1)),
    is_historical_former_entity INTEGER NOT NULL CHECK (is_historical_former_entity IN (0, 1)),
    item_code INTEGER NOT NULL,
    cpc_code TEXT NOT NULL,
    original_item_name TEXT NOT NULL,
    canonical_crop_id TEXT,             -- populated ONLY for VERIFIED_EXACT_MATCH
    crosswalk_status TEXT NOT NULL,
    element_code INTEGER NOT NULL CHECK (element_code = 5510),
    year INTEGER NOT NULL CHECK (year BETWEEN 1961 AND 2100),
    unit TEXT NOT NULL CHECK (unit = 't'),
    value REAL NOT NULL CHECK (value >= 0 AND typeof(value) IN ('real', 'integer')),
    flag TEXT NOT NULL CHECK (flag IN ('A', 'E', 'I', 'B', 'P')),  -- Flag 'X' quarantined / excluded!
    is_third_party_restricted INTEGER NOT NULL DEFAULT 0 CHECK (is_third_party_restricted = 0),
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE(area_code, item_code, element_code, year)
);

-- 2. Harvested Area & Physical Yield (`QCL` Element 5312 'ha' & 5412 'kg/ha')
CREATE TABLE IF NOT EXISTS faostat_crop_area_yield_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_qcl',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    is_regional_aggregate INTEGER NOT NULL CHECK (is_regional_aggregate IN (0, 1)),
    is_historical_former_entity INTEGER NOT NULL CHECK (is_historical_former_entity IN (0, 1)),
    item_code INTEGER NOT NULL,
    cpc_code TEXT NOT NULL,
    original_item_name TEXT NOT NULL,
    canonical_crop_id TEXT,
    crosswalk_status TEXT NOT NULL,
    element_code INTEGER NOT NULL CHECK (element_code IN (5312, 5412)),
    year INTEGER NOT NULL CHECK (year BETWEEN 1961 AND 2100),
    unit TEXT NOT NULL CHECK (
        (element_code = 5312 AND unit = 'ha') OR
        (element_code = 5412 AND unit = 'kg/ha')
    ),
    value REAL NOT NULL CHECK (value >= 0 AND typeof(value) IN ('real', 'integer')),
    flag TEXT NOT NULL CHECK (flag IN ('A', 'E', 'I', 'B', 'P')),
    is_third_party_restricted INTEGER NOT NULL DEFAULT 0 CHECK (is_third_party_restricted = 0),
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE(area_code, item_code, element_code, year)
);

-- 3. Farm-Gate Producer Prices & PPI (`PP` Elements 5530/5531/5532/5539)
CREATE TABLE IF NOT EXISTS faostat_producer_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_pp',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    is_regional_aggregate INTEGER NOT NULL CHECK (is_regional_aggregate IN (0, 1)),
    is_historical_former_entity INTEGER NOT NULL CHECK (is_historical_former_entity IN (0, 1)),
    item_code INTEGER NOT NULL,
    cpc_code TEXT NOT NULL,
    original_item_name TEXT NOT NULL,
    canonical_crop_id TEXT,
    crosswalk_status TEXT NOT NULL,
    element_code INTEGER NOT NULL CHECK (element_code IN (5530, 5531, 5532, 5539)),
    element_name TEXT NOT NULL,
    year INTEGER NOT NULL CHECK (year BETWEEN 1991 AND 2100),
    months_code INTEGER NOT NULL CHECK (months_code = 7021 OR (months_code BETWEEN 7001 AND 7012)),
    months_label TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (
        (element_code = 5530 AND unit = 'LCU') OR
        (element_code = 5531 AND unit = 'SLC') OR
        (element_code = 5532 AND unit = 'USD') OR
        (element_code = 5539 AND unit = 'INDEX_2014_2016_100')
    ),
    value REAL NOT NULL CHECK (value >= 0 AND typeof(value) IN ('real', 'integer')),
    flag TEXT NOT NULL CHECK (flag IN ('A', 'E', 'I', 'B', 'P')),
    price_stage_status TEXT NOT NULL DEFAULT 'SOURCE_DEFINED_UNVERIFIED', -- Superseded by Phase 3D.3.2.1 (NO universal FARM_GATE_OR_FIRST_SALE default)
    is_real_inflation_adjusted INTEGER NOT NULL DEFAULT 0 CHECK (is_real_inflation_adjusted = 0),
    is_third_party_restricted INTEGER NOT NULL DEFAULT 0 CHECK (is_third_party_restricted = 0),
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE(area_code, item_code, element_code, year, months_code)
);

-- 4. Metadata-Only Audit Log for Excluded Flag = 'X' Third-Party Series (Value column removed per Phase 3D.3.2.1)
-- Authoritative DDL in PHASE_3D_3_2_1_REVISION_LOG_SCHEMA.sql (`faostat_third_party_rights_audit`)
CREATE TABLE IF NOT EXISTS faostat_third_party_rights_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    area_code INTEGER NOT NULL,
    item_code INTEGER NOT NULL,
    element_code INTEGER NOT NULL,
    year INTEGER NOT NULL,
    months_code INTEGER NOT NULL DEFAULT 7021,
    flag TEXT NOT NULL CHECK (flag = 'X'),
    rights_verification_status TEXT NOT NULL DEFAULT 'THIRD_PARTY_RIGHTS_UNVERIFIED',
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    imported_at TEXT NOT NULL,
    UNIQUE(source_id, area_code, item_code, element_code, year, months_code)
);
```

---

## 4. Mandatory Validation & Edge-Case Checklist Before First Ingestion (`Phase 3D.4+`)

1. **Allowlist Only Raw Crops (`CPC` Filter):** Exclude `QCL` livestock stocks (`5111`, `5112`, `5114`), meat/milk/eggs, and processed/semi-processed products (`767 Cotton lint`, `216x` oils, `235x` raw sugar, `242x` wine, `51` beer).
2. **Exclude `Flag = 'X'` Values:** Enforced directly by SQL `CHECK (flag IN ('A', 'E', 'I', 'B', 'P'))`; no third-party numeric values may be persisted in any quarantine table (metadata-only `faostat_third_party_rights_audit` per Phase 3D.3.2.1).
3. **India Annual-Only Price Assertion:** Queries feeding India forecasting must filter strictly on `area_code = 100 AND months_code = 7021` and an explicit verified element (`5530`, `5531`, or `5532`), never `5539` (PPI) and never expecting monthly quotes (`7001–7012`).
4. **Preserve Raw Currency Semantics (`LCU`/`SLC`/`USD`):** Do NOT assume `5531 (SLC)` resolves all historical comparability issues; store original `LCU`/`SLC`/`USD` separately and log all 8 FX provenance fields on any derived conversion (per Phase 3D.3.2.1).
5. **Crosswalk Join Enforcement:** Join `canonical_crop_id` strictly using [`PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json`](./PHASE_3D_3_2_1_CROP_CROSSWALK_CORRECTIONS.json) (`64` `VERIFIED_EXACT_MATCH` only; `garlic`, `mustard`, `rapeseed`, `taro` held provisional; `AMBIGUOUS_AGGREGATE_ITEM` keeps `canonical_crop_id = NULL`).
6. **UI Provenance & Disclaimers (`Attribution + No Endorsement`):** Every API endpoint exposing FAOSTAT data must return `source_citation`, `license: "CC-BY-4.0 (subject to FAO Statistical Database Terms of Use)"`, `non_endorsement_notice`, `data_classification: "HISTORICAL_OBSERVATION"`, and `price_stage_status` (`SOURCE_DEFINED_UNVERIFIED` / `UNKNOWN` / `NOT_APPLICABLE`, never universal `FARM_GATE_OR_FIRST_SALE`).
7. **Commercial Gate:** Do **NOT** enable paid commercial SaaS distribution or external public FAOSTAT export endpoints until Rahul receives written clarification from FAO (`FAO-Q1`–`FAO-Q5`) and legal review is recorded.
