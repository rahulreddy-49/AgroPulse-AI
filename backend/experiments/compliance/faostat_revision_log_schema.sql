-- =============================================================================
-- AgroPulse-AI — Phase 3D.3.2.1: FAOSTAT Isolated Schema & Revision Log DDL
-- =============================================================================
-- STATUS: DESIGN SPECIFICATION ONLY — DO NOT EXECUTE AGAINST agropulse_market.db
-- Strictly preserves separation from:
--   * market_observations (India AGMARKNET daily APMC quotes)
--   * international_commodity_benchmarks (EC Agri-Food & World Bank Pink Sheet)
--   * weather_daily_observations (NASA POWER gridded agroclimatology)
-- =============================================================================


-- -----------------------------------------------------------------------------
-- 1. APPEND-ONLY HISTORICAL REVISION LOG (ALL 21 REQUIRED AUDIT FIELDS)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS faostat_revision_log (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL CHECK (
        table_name IN (
            'faostat_crop_production_stats',
            'faostat_crop_area_yield_stats',
            'faostat_producer_prices'
        )
    ),
    record_primary_key TEXT NOT NULL,            -- deterministic key e.g. 'area=100|item=27|elem=5510|year=2023|month=7021'
    old_value REAL,                              -- NULL for initial creation or audit marker; prior numeric value on revision
    new_value REAL NOT NULL,
    old_unit TEXT,
    new_unit TEXT NOT NULL,
    old_flag TEXT,
    new_flag TEXT NOT NULL,
    old_note TEXT,
    new_note TEXT NOT NULL DEFAULT '',
    old_payload_id INTEGER REFERENCES raw_ingestion_payloads(id),
    new_payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    old_payload_hash TEXT,
    new_payload_hash TEXT NOT NULL,
    old_dataset_date_update TEXT,
    new_dataset_date_update TEXT NOT NULL,
    old_run_id INTEGER REFERENCES ingestion_runs(id),
    new_run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    revision_timestamp TEXT NOT NULL,            -- ISO-8601 UTC timestamp
    revision_sequence INTEGER NOT NULL CHECK (revision_sequence >= 1),
    revision_action TEXT NOT NULL DEFAULT 'REVISION_UPDATE' CHECK (
        revision_action IN ('INITIAL_INSERT', 'REVISION_UPDATE', 'APPROVED_STATE_RESTORE')
    ),
    UNIQUE (table_name, record_primary_key, revision_sequence)
);

CREATE INDEX IF NOT EXISTS idx_faostat_rev_lookup
    ON faostat_revision_log (table_name, record_primary_key, revision_sequence DESC);

CREATE INDEX IF NOT EXISTS idx_faostat_rev_run
    ON faostat_revision_log (new_run_id, revision_timestamp DESC);

-- Prevent accidental mutation or deletion of historical audit entries:
CREATE TRIGGER IF NOT EXISTS trg_faostat_rev_no_update
BEFORE UPDATE ON faostat_revision_log
BEGIN
    SELECT RAISE(ABORT, 'faostat_revision_log is append-only; updates are prohibited');
END;

CREATE TRIGGER IF NOT EXISTS trg_faostat_rev_no_delete
BEFORE DELETE ON faostat_revision_log
BEGIN
    SELECT RAISE(ABORT, 'faostat_revision_log is append-only; deletions are prohibited');
END;


-- -----------------------------------------------------------------------------
-- 2. METADATA-ONLY FLAG='X' THIRD-PARTY RIGHTS AUDIT (NO VALUES PERSISTED!)
-- -----------------------------------------------------------------------------
-- CRITICAL SAFEGUARD: Unverified third-party numeric values MUST NOT be copied
-- into any quarantine or audit table. Store ONLY audit pointer metadata.
CREATE TABLE IF NOT EXISTS faostat_third_party_rights_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_code TEXT NOT NULL,
    source_record_identifier TEXT NOT NULL,      -- composite area|item|element|year|months_code ONLY
    source_flag TEXT NOT NULL CHECK (source_flag = 'X'),
    source_organization TEXT,                    -- populated ONLY when explicitly named in metadata/note
    source_payload_hash TEXT NOT NULL,
    import_run_id INTEGER REFERENCES ingestion_runs(id),
    review_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        review_status IN ('PENDING', 'UNDER_REVIEW', 'RESOLVED')
    ),
    rights_verification_status TEXT NOT NULL DEFAULT 'THIRD_PARTY_RIGHTS_UNVERIFIED' CHECK (
        rights_verification_status IN (
            'THIRD_PARTY_RIGHTS_UNVERIFIED',
            'RIGHTS_VERIFIED_FOR_INTERNAL_USE',
            'RIGHTS_VERIFIED_FOR_DISPLAY',
            'RIGHTS_VERIFIED_FOR_REDISTRIBUTION',
            'RIGHTS_DENIED',
            'MANUAL_REVIEW_REQUIRED'
        )
    ),
    decision_rationale TEXT NOT NULL,
    recorded_at_utc TEXT NOT NULL,
    UNIQUE (dataset_code, source_record_identifier, source_payload_hash)
);


-- -----------------------------------------------------------------------------
-- 3. CORE FAOSTAT TABLES (STRICTLY Flag != 'X' AND NO UNSAFE DEFAULTS)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS faostat_crop_production_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_qcl',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    country_reconciliation_class TEXT NOT NULL CHECK (
        country_reconciliation_class IN (
            'MATCHED_CURRENT_COUNTRY',
            'MATCHED_TERRITORY',
            'HISTORICAL_ENTITY',
            'REGIONAL_AGGREGATE'
        )
    ),
    item_code INTEGER NOT NULL,
    cpc_code TEXT NOT NULL,
    original_item_name TEXT NOT NULL,
    canonical_crop_id TEXT,                      -- populated ONLY for VERIFIED_EXACT_MATCH
    crosswalk_status TEXT NOT NULL,
    element_code INTEGER NOT NULL CHECK (element_code = 5510),
    year INTEGER NOT NULL CHECK (year BETWEEN 1961 AND 2100),
    unit TEXT NOT NULL CHECK (unit = 't'),
    value REAL NOT NULL CHECK (value >= 0 AND typeof(value) IN ('real', 'integer')),
    flag TEXT NOT NULL CHECK (flag IN ('A', 'E', 'I', 'B', 'P')),
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    import_run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    imported_at TEXT NOT NULL,
    UNIQUE (area_code, item_code, element_code, year)
);

CREATE TABLE IF NOT EXISTS faostat_crop_area_yield_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_qcl',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    country_reconciliation_class TEXT NOT NULL CHECK (
        country_reconciliation_class IN (
            'MATCHED_CURRENT_COUNTRY',
            'MATCHED_TERRITORY',
            'HISTORICAL_ENTITY',
            'REGIONAL_AGGREGATE'
        )
    ),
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
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    import_run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    imported_at TEXT NOT NULL,
    UNIQUE (area_code, item_code, element_code, year)
);

CREATE TABLE IF NOT EXISTS faostat_producer_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL DEFAULT 'faostat_pp',
    area_code INTEGER NOT NULL,
    area_m49 TEXT NOT NULL,
    area_name TEXT NOT NULL,
    country_iso2 TEXT,
    country_reconciliation_class TEXT NOT NULL CHECK (
        country_reconciliation_class IN (
            'MATCHED_CURRENT_COUNTRY',
            'MATCHED_TERRITORY',
            'HISTORICAL_ENTITY',
            'REGIONAL_AGGREGATE'
        )
    ),
    item_code INTEGER NOT NULL,
    cpc_code TEXT NOT NULL,
    original_item_name TEXT NOT NULL,
    canonical_crop_id TEXT,
    crosswalk_status TEXT NOT NULL,
    element_code INTEGER NOT NULL CHECK (element_code IN (5530, 5531, 5532, 5539)),
    element_name TEXT NOT NULL,                  -- preserved verbatim e.g. 'Producer Price (LCU/tonne)'
    year INTEGER NOT NULL CHECK (year BETWEEN 1991 AND 2100),
    months_code INTEGER NOT NULL CHECK (months_code = 7021 OR (months_code BETWEEN 7001 AND 7012)),
    months_label TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (
        (element_code = 5530 AND unit = 'LCU') OR
        (element_code = 5531 AND unit = 'SLC') OR
        (element_code = 5532 AND unit = 'USD') OR
        (element_code = 5539 AND unit = 'INDEX_2014_2016_100')
    ),
    original_currency_classification TEXT NOT NULL CHECK (
        (element_code = 5530 AND original_currency_classification = 'HISTORICAL_LOCAL_CURRENCY_NOMINAL') OR
        (element_code = 5531 AND original_currency_classification = 'STANDARD_LOCAL_CURRENCY_NOMINAL') OR
        (element_code = 5532 AND original_currency_classification = 'USD_OFFICIAL_RATE_NOMINAL') OR
        (element_code = 5539 AND original_currency_classification = 'UNITLESS_PRICE_INDEX')
    ),
    historical_currency_context TEXT,            -- nullable JSON/text preserving pre-redenomination currency code where verified
    redenomination_metadata_json TEXT,           -- nullable verified redenomination factor/effective date; NEVER invented
    price_stage_status TEXT NOT NULL CHECK (
        (element_code = 5539 AND price_stage_status = 'NOT_APPLICABLE') OR
        (element_code IN (5530, 5531, 5532) AND price_stage_status IN ('SOURCE_DEFINED', 'SOURCE_DEFINED_UNVERIFIED', 'UNKNOWN'))
    ),
    price_stage_source_text TEXT,                -- nullable documented methodology wording; NO universal FARM_GATE_OR_FIRST_SALE default!
    is_real_inflation_adjusted INTEGER NOT NULL DEFAULT 0 CHECK (is_real_inflation_adjusted = 0),
    value REAL NOT NULL CHECK (value >= 0 AND typeof(value) IN ('real', 'integer')),
    flag TEXT NOT NULL CHECK (flag IN ('A', 'E', 'I', 'B', 'P')),
    note TEXT NOT NULL DEFAULT '',
    data_classification TEXT NOT NULL DEFAULT 'HISTORICAL_OBSERVATION',
    dataset_date_update TEXT NOT NULL,
    payload_id INTEGER NOT NULL REFERENCES raw_ingestion_payloads(id),
    payload_sha256 TEXT NOT NULL,
    import_run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    imported_at TEXT NOT NULL,
    UNIQUE (area_code, item_code, element_code, year, months_code)
);


-- -----------------------------------------------------------------------------
-- 4. OPTIONAL CURRENCY CONVERSION PROVENANCE LOG (FOR ANY FUTURE DERIVED VIEW)
-- -----------------------------------------------------------------------------
-- Required when converting nominal currencies: never overwrite raw PP rows!
CREATE TABLE IF NOT EXISTS faostat_currency_conversion_log (
    conversion_id INTEGER PRIMARY KEY AUTOINCREMENT,
    pp_record_id INTEGER NOT NULL REFERENCES faostat_producer_prices(id),
    original_amount REAL NOT NULL,
    original_currency TEXT NOT NULL,
    converted_amount REAL NOT NULL,
    target_currency TEXT NOT NULL,
    exchange_rate_source TEXT NOT NULL,
    exchange_rate_date_or_period TEXT NOT NULL,
    conversion_methodology TEXT NOT NULL,
    conversion_provenance_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);


-- -----------------------------------------------------------------------------
-- 5. REFERENCE OPERATIONAL SQL PATTERNS (CHANGE DETECTION / ROLLBACK / RESTORE)
-- -----------------------------------------------------------------------------
-- (A) DUPLICATE IMPORT PREVENTION:
-- Before parsing a downloaded archive, query `raw_ingestion_payloads`:
--   SELECT id, validation_result FROM raw_ingestion_payloads
--   WHERE source_id = :source_id AND payload_sha256 = :zip_sha256 AND validation_result = 'COMPLETED';
-- If present, skip ingestion (`duplicate_archive_skipped`).
--
-- (B) CHANGE DETECTION & ATOMIC REVISION UPDATE (inside BEGIN IMMEDIATE ... COMMIT):
--   1. Lookup existing row by UNIQUE key `(area_code, item_code, element_code, year[, months_code])`.
--   2. If missing -> INSERT target row cleanly (`revision_action = 'INITIAL_INSERT'` optional or count insert).
--   3. If present AND old.(value, unit, flag, note) IS NOT DISTINCT FROM new.(value, unit, flag, note)
--      -> SKIP without touching row or inserting revision log (`unchanged_duplicate_count += 1`).
--   4. If ANY of (value, unit, flag, note) differs:
--      a) Compute `next_seq = COALESCE(MAX(revision_sequence), 0) + 1` for `(table_name, record_primary_key)`.
--      b) INSERT into `faostat_revision_log` capturing ALL old_* (from existing row) AND new_* fields.
--      c) UPDATE target row with new (value, unit, flag, note, dataset_date_update, payload_id, payload_sha256, import_run_id, imported_at).
--
-- (C) FAILURE ROLLBACK:
--   Partition runs wrap payload record, target upserts, `faostat_revision_log` inserts,
--   `faostat_third_party_rights_audit` inserts, `ingestion_partition_outcomes`, and `source_watermarks`
--   inside a SINGLE SQLite transaction (`BEGIN IMMEDIATE ... COMMIT`). On any exception, issue `ROLLBACK;`
--   and record an isolated `FAILED` status in `ingestion_runs` in a separate transaction.
--
-- (D) RESTORING A PRIOR APPROVED RECORD (NON-DESTRUCTIVE COMPENSATING UPDATE):
--   Never delete rows from `faostat_revision_log`. To roll back row R to historical `revision_sequence = :target_seq`:
--     1. Read `(old_value, old_unit, old_flag, old_note, old_payload_id, old_payload_hash, old_dataset_date_update, old_run_id)`
--        (or `new_*` if restoring to the output of `:target_seq`) from `faostat_revision_log`.
--     2. Inside one transaction, append a NEW row (`revision_action = 'APPROVED_STATE_RESTORE'`,
--        `revision_sequence = current_max + 1`, capturing current state in `old_*` and restored state in `new_*`),
--        and UPDATE the target table row to match the restored snapshot.
-- =============================================================================
