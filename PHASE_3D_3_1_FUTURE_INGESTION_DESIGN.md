# AgroPulse-AI — Phase 3D.3.1: Future FAOSTAT Ingestion & Data Quality Architecture (Design Only)

**Status:** **DOCUMENTATION ONLY** — Zero tables, migrations, adapters, or scripts created in Phase 3D.3.1.

---

## 1. Architectural Principles

1. **Strict Domain Isolation:** FAOSTAT datasets (`QCL`, `PP`, optional `RL`/`RFN`/`RP`) represent **macro country-year statistics** (`tonnes`, `hectares`, `kg/ha`, national annual farm-gate prices) and **must NOT** be inserted into `market_observations` (Indian daily APMC mandi quotes), `international_commodity_benchmarks` (weekly EU cereals / monthly World Bank benchmarks), or `weather_daily_observations`.
2. **Preserve Verbatim Provenance:** Store exact `area_code`, `area_m49`, `item_code`, `cpc_code`, `element_code`, `unit`, `flag`, `year`, and `months_code`, paired with the bulk ZIP SHA-256 and `payload_id -> raw_ingestion_payloads(id)`.
3. **Conservative Crop Join:** Join to `canonical_crop_id` (`NULL`-able) **only** for `VERIFIED_EXACT_MATCH` items (`68` crops). Ambiguous aggregates (`79 Millet`, `176 Beans, dry`, `191 Chick peas, dry`, `571 Mangoes...`) keep `canonical_crop_id = NULL` and `mapping_status = 'AMBIGUOUS_AGGREGATE_ITEM'`, preventing silent pollution of crop-specific ML features.
4. **Preserve Non-Country Aggregates Separately or Filter Explicitly:** Only ingest sovereign country/territory entities (`area_code < 5000`, `210` in `QCL`) into country tables—or flag `area_code >= 5000` explicitly as `is_regional_aggregate = 1`—so regional totals (`World`, `Asia`) never double-count inside global summations.

---

## 2. Proposed Isolated SQLite Tables (Logical Design)

### 2.1 `raw_ingestion_payloads` (Reuse Existing Table)
- Archive bulk ZIP metadata manifest (`source_id` e.g. `'faostat_qcl'`, `'faostat_pp'`, `request_signature` with archive filename & `DateUpdate`, `payload_sha256` of ZIP bytes, `http_status`, `fetched_at`, `import_run_id`, `validation_result`).
- Do **not** store multi-megabyte raw ZIP binary blobs inside SQLite TEXT columns.

### 2.2 `ingestion_runs` & `ingestion_partition_outcomes` (Reuse Existing Tables)
- Partition logically by `(source_id, year_window)` or `(source_id, area_code_chunk)` so resumable batching works deterministically.
- Track `completed` / `partial` / `failed`, `fetched_count`, `accepted_count`, `inserted_count`, `duplicate_count`, `rejected_count`, and watermark advancement via `source_watermarks`.

### 2.3 `faostat_crop_production_stats` (Production Quantities from `QCL`)
Stores `Element Code = 5510` (`Production`, unit `t`) strictly for verified crop items (excluding livestock slaughter/milk/oils unless separated).
- **Primary Key:** `id INTEGER PRIMARY KEY AUTOINCREMENT`
- **Unique Constraint:** `UNIQUE(area_code, item_code, element_code, year)`
- **Required Fields:** `source_id TEXT NOT NULL`, `area_code INTEGER NOT NULL`, `area_m49 TEXT NOT NULL`, `area_name TEXT NOT NULL`, `is_regional_aggregate INTEGER NOT NULL CHECK (is_regional_aggregate IN (0,1))`, `item_code INTEGER NOT NULL`, `cpc_code TEXT NOT NULL`, `original_item_name TEXT NOT NULL`, `canonical_crop_id TEXT` (nullable), `mapping_status TEXT NOT NULL`, `element_code INTEGER NOT NULL`, `year INTEGER NOT NULL`, `unit TEXT NOT NULL` (`'t'`), `value REAL NOT NULL CHECK (value >= 0)`, `flag TEXT NOT NULL`, `note TEXT NOT NULL DEFAULT ''`, `data_classification TEXT NOT NULL` (`'HISTORICAL_OBSERVATION'`), `payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id)`, `payload_sha256 TEXT NOT NULL`, `imported_at TEXT NOT NULL`.

### 2.4 `faostat_crop_area_yield_stats` (Harvested Area & Yield from `QCL`)
Separates land area (`Element Code = 5312`, `ha`) and physical productivity yield (`Element Code = 5412`, `kg/ha`) into dedicated columns or normalized typed rows so units (`ha` vs `kg/ha`) cannot be summed inadvertently.
- **Primary Key:** `id INTEGER PRIMARY KEY AUTOINCREMENT`
- **Unique Constraint:** `UNIQUE(area_code, item_code, element_code, year)`
- **Required Fields:** Same country, item, CPC, canonical crop (`NULL` if ambiguous), `year`, `element_code` (`5312` or `5412`), `unit` (`'ha'` or `'kg/ha'`), `value REAL NOT NULL CHECK (value >= 0)`, `flag`, `payload_id INTEGER REFERENCES raw_ingestion_payloads(id)`, `payload_sha256`.

### 2.5 `faostat_producer_prices` (Annual & Monthly Farm-Gate Prices from `PP`)
Stores national producer prices & PPI strictly separate from AGMARKNET daily wholesale prices and World Bank export indices.
- **Primary Key:** `id INTEGER PRIMARY KEY AUTOINCREMENT`
- **Unique Constraint:** `UNIQUE(area_code, item_code, element_code, year, months_code)`
- **Required Fields:** `source_id TEXT NOT NULL`, `area_code INTEGER NOT NULL`, `area_m49 TEXT NOT NULL`, `area_name TEXT NOT NULL`, `item_code INTEGER NOT NULL`, `cpc_code TEXT NOT NULL`, `original_item_name TEXT NOT NULL`, `canonical_crop_id TEXT`, `mapping_status TEXT NOT NULL`, `element_code INTEGER NOT NULL` (`5530`, `5531`, `5532`, `5539`), `element_name TEXT NOT NULL`, `year INTEGER NOT NULL`, `months_code INTEGER NOT NULL` (`7021` annual or `7001–7012` monthly), `months_label TEXT NOT NULL`, `unit TEXT NOT NULL` (`'LCU'`, `'SLC'`, `'USD'`, `'INDEX_2014_2016_100'`), `value REAL NOT NULL CHECK (value >= 0)`, `flag TEXT NOT NULL`, `price_stage TEXT NOT NULL DEFAULT 'FARM_GATE_OR_FIRST_SALE'`, `data_classification TEXT NOT NULL` (`'HISTORICAL_OBSERVATION'`), `payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id)`, `payload_sha256 TEXT NOT NULL`, `imported_at TEXT NOT NULL`.

---

## 3. Update, Missing-Value & Historical Revision Strategy

- **Update / Revision Handling (`DateUpdate` + Explicit Revision Audit):**
  FAOSTAT bulk releases periodically revise historical official figures (`Flag='A'` replacing earlier `Flag='E'` or `'I'` estimates). Instead of `INSERT OR IGNORE` silently dropping FAO revisions when `payload_sha256` changes across releases:
  1. Keep `INSERT OR IGNORE` when `payload_sha256` matches an already ingested archive.
  2. When a newer `DateUpdate` archive changes `(value, unit, flag)` for an existing composite key, record an immutable previous-value audit row in `faostat_revision_log (table_name, record_key, old_value, old_flag, old_payload_id, new_value, new_flag, new_payload_id, revised_at)` before performing an explicit `UPDATE` inside the same ACID partition transaction.
- **Missing-Value Handling:**
  Rows with `Value == ""` (`Flag='M'` or `'L'`) **must be skipped and counted** (`missing_values_skipped`) — **never** coerced to `0.0` (since true reported zero hectares/tonnes carry explicit `'0.000000'` + `Flag='A'`).

---

## 4. Data Quality & Validation Plan

| Validation Rule | Enforcement Mechanism | Action on Failure |
|---|---|---|
| **Duplicate Records** | Composite `UNIQUE` key per table (`area, item, element, year[, months_code]`) | Skip if same `payload_sha256`; revision-audit update if newer release |
| **Unknown Country Codes** | Cross-check `Area Code` & `M49 Code` against archive `AreaCodes.csv` & canonical country registry | Quarantine/reject to `external_rejected_records`; separate `area_code >= 5000` aggregates |
| **Unknown / Mixed Commodity Codes** | Validate `Item Code` against `ItemCodes.csv`; reject `CPC` prefix `'F'` totals & livestock/processed codes unless explicitly targeted | Skip non-crop/processed series safely with summary count |
| **Invalid Years / Months** | Integer `Year` (`1961 <= year <= current_year + 1`); `PP` `Months Code` strictly in `{7021, 7001..7012}` | Route malformed record to `external_rejected_records` |
| **Invalid Numerical Values & Negatives** | Parse strict finite float; verify `value >= 0` (`PP` & `QCL` measured `0` negative rows) | Reject `NaN`, `Inf`, `< 0`, or non-numeric strings |
| **Missing Values (`Flag M / L`)** | Check empty string `""` before float cast | Increment `missing_skipped`; never coerce to `0.0` |
| **Unit & Currency Consistency** | Enforce exact expected `(element_code, unit)` map: `5312->ha`, `5412->kg/ha`, `5510->t`, `5530->LCU`, `5531->SLC`, `5532->USD`, `5539->""` | Reject unexpected unit drift immediately (prevents `kg/ha` vs `hg/ha` silent unit corruption!) |
| **Ambiguous Crop Mappings** | Lookup against `PHASE_3D_3_1_CROP_COVERAGE_CROSSWALK.json` | Set `canonical_crop_id = NULL` & `mapping_status = 'AMBIGUOUS_AGGREGATE_ITEM'` |
| **Processed-Product Contamination** | Deny processed `CPC` items (`216x` oils, `235x` sugar, `242x` wine, `767` cotton lint, `675` retail tea) in raw-crop tables | Exclude or label explicitly non-primary |
| **Unexpected Coverage Drops** | Compare ingested row counts per `(country, year, element)` against previous `DateUpdate` run counts | Emit warning flag on run summary if coverage drops `> 10%` |
