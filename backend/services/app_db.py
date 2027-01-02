"""
Application identity, session, workspace-preference, and audit SQLite repository
(`agropulse_app.db`), isolated strictly from agricultural market data (`agropulse_market.db`).
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Callable, Iterator, List, Optional, TypeVar

T = TypeVar("T")


def _run_with_locked_retry(fn: Callable[[], T], *, max_retries: int = 2, base_delay: float = 0.02) -> T:
    """Bounded retry ONLY for transient SQLite locked/busy errors on idempotent operations."""
    attempt = 0
    while True:
        try:
            return fn()
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if attempt < max_retries and ("locked" in msg or "busy" in msg):
                time.sleep(base_delay * (2**attempt))
                attempt += 1
                continue
            raise


DEFAULT_APP_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "agropulse_app.db"


def get_app_db_path() -> Path:
    configured = (os.getenv("APP_DB_PATH") or os.getenv("AGROPULSE_APP_DB_PATH") or "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_APP_DB_PATH


@dataclass(frozen=True)
class MigrationStep:
    version: int
    name: str
    up_sql: str
    down_sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.up_sql.encode("utf-8")).hexdigest()


MIGRATION_001_UP = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (
        role IN (
            'FARMER',
            'TRADER',
            'FPO',
            'AGRICULTURAL_BUSINESS',
            'RESEARCHER',
            'AGRICULTURAL_ADVISOR',
            'PLATFORM_ADMIN'
        )
    ),
    account_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (
        account_status IN ('ACTIVE', 'DEACTIVATED', 'SUSPENDED')
    ),
    token_version INTEGER NOT NULL DEFAULT 1,
    consent_accepted_at TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_role_status ON users (role, account_status);

CREATE TABLE IF NOT EXISTS user_sessions (
    id TEXT PRIMARY KEY,
    family_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    refresh_token_hash TEXT NOT NULL UNIQUE,
    csrf_token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    replaced_by_session_id TEXT,
    created_at TEXT NOT NULL,
    user_agent_summary TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions (user_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_sessions_family ON user_sessions (family_id);

CREATE TABLE IF NOT EXISTS user_workspace_preferences (
    user_id TEXT PRIMARY KEY,
    theme TEXT NOT NULL DEFAULT 'system' CHECK (theme IN ('system', 'light', 'dark')),
    preferred_language TEXT NOT NULL DEFAULT 'en',
    default_country_iso2 TEXT NOT NULL DEFAULT 'IN',
    default_state TEXT NOT NULL DEFAULT '',
    default_district TEXT NOT NULL DEFAULT '',
    default_market_id TEXT NOT NULL DEFAULT '',
    dashboard_layout TEXT NOT NULL DEFAULT 'standard' CHECK (dashboard_layout IN ('standard', 'compact')),
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    actor_user_id TEXT,
    actor_role TEXT NOT NULL DEFAULT 'ANONYMOUS',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED', 'FAILED')),
    metadata_json TEXT NOT NULL DEFAULT '{}',
    correlation_id TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs (actor_user_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs (action, outcome);
"""

MIGRATION_001_DOWN = """
DROP TABLE IF EXISTS audit_logs;
DROP TABLE IF EXISTS user_workspace_preferences;
DROP TABLE IF EXISTS user_sessions;
DROP TABLE IF EXISTS users;
"""

MIGRATION_002_UP = """
CREATE TABLE IF NOT EXISTS farm_economics_scenarios (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    crop_id TEXT NOT NULL,
    market_id TEXT NOT NULL DEFAULT '',
    scenario_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_econ_user_updated ON farm_economics_scenarios (user_id, updated_at DESC);
"""

MIGRATION_002_DOWN = """
DROP TABLE IF EXISTS farm_economics_scenarios;
"""

MIGRATION_003_UP = """
CREATE TABLE IF NOT EXISTS user_saved_markets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    canonical_market_id TEXT NOT NULL,
    followed_crop_id TEXT NOT NULL DEFAULT '',
    preferred_variety TEXT NOT NULL DEFAULT '',
    preferred_grade TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, canonical_market_id, followed_crop_id, preferred_variety, preferred_grade)
);

CREATE INDEX IF NOT EXISTS idx_saved_markets_user ON user_saved_markets (user_id, display_order ASC, updated_at DESC);

CREATE TABLE IF NOT EXISTS user_saved_crops (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    canonical_crop_id TEXT NOT NULL,
    preferred_variety TEXT NOT NULL DEFAULT '',
    preferred_grade TEXT NOT NULL DEFAULT '',
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, canonical_crop_id, preferred_variety, preferred_grade)
);

CREATE INDEX IF NOT EXISTS idx_saved_crops_user ON user_saved_crops (user_id, display_order ASC, updated_at DESC);

CREATE TABLE IF NOT EXISTS user_dashboard_layouts (
    user_id TEXT PRIMARY KEY,
    layout_version INTEGER NOT NULL DEFAULT 1,
    widgets_json TEXT NOT NULL,
    display_prefs_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_recent_activity (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    activity_type TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_recent_activity_user_time ON user_recent_activity (user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_recent_activity_dedup ON user_recent_activity (user_id, activity_type, resource_type, resource_id);
"""

MIGRATION_003_DOWN = """
DROP TABLE IF EXISTS user_recent_activity;
DROP TABLE IF EXISTS user_dashboard_layouts;
DROP TABLE IF EXISTS user_saved_crops;
DROP TABLE IF EXISTS user_saved_markets;
"""

MIGRATION_004_UP = """
CREATE TABLE IF NOT EXISTS marketplace_produce_lots (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    canonical_crop_id TEXT NOT NULL,
    crop_display_name TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT '',
    grade TEXT NOT NULL DEFAULT '',
    quantity REAL NOT NULL,
    quantity_unit TEXT NOT NULL,
    normalized_quintals REAL NOT NULL,
    harvest_date TEXT NOT NULL DEFAULT '',
    quality_notes TEXT NOT NULL DEFAULT '',
    canonical_market_id TEXT NOT NULL DEFAULT '',
    farm_location TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'READY', 'DISPATCHED', 'ARCHIVED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mkt_lots_user ON marketplace_produce_lots (user_id, status, updated_at DESC);

CREATE TABLE IF NOT EXISTS marketplace_dispatch_notes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    source_location TEXT NOT NULL,
    destination_location TEXT NOT NULL,
    destination_market_id TEXT NOT NULL DEFAULT '',
    dispatch_quantity REAL NOT NULL,
    quantity_unit TEXT NOT NULL,
    normalized_quintals REAL NOT NULL,
    planned_dispatch_date TEXT NOT NULL,
    vehicle_details TEXT NOT NULL DEFAULT '',
    packaging_notes TEXT NOT NULL DEFAULT '',
    handling_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'READY', 'DISPATCHED', 'CANCELLED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (lot_id) REFERENCES marketplace_produce_lots (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mkt_dispatch_user ON marketplace_dispatch_notes (user_id, lot_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS marketplace_buyer_offers (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    buyer_reference TEXT NOT NULL,
    offered_price REAL NOT NULL,
    price_unit TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    normalized_price_per_quintal REAL NOT NULL,
    offered_quantity REAL NOT NULL,
    quantity_unit TEXT NOT NULL,
    normalized_quintals REAL NOT NULL,
    offer_date TEXT NOT NULL,
    valid_until TEXT NOT NULL DEFAULT '',
    deductions_json TEXT NOT NULL DEFAULT '[]',
    total_deductions REAL NOT NULL DEFAULT 0.0,
    conditions_notes TEXT NOT NULL DEFAULT '',
    deductions_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (deductions_confirmed IN (0, 1)),
    reference_market_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ACCEPTED_DRAFT', 'REJECTED', 'EXPIRED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (lot_id) REFERENCES marketplace_produce_lots (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mkt_offers_user ON marketplace_buyer_offers (user_id, lot_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS marketplace_logistics_plans (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    title TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    costs_json TEXT NOT NULL DEFAULT '[]',
    total_logistics_cost REAL NOT NULL DEFAULT 0.0,
    costs_complete INTEGER NOT NULL DEFAULT 0 CHECK (costs_complete IN (0, 1)),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (lot_id) REFERENCES marketplace_produce_lots (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mkt_logistics_user ON marketplace_logistics_plans (user_id, lot_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS marketplace_warehouse_plans (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    warehouse_name TEXT NOT NULL,
    warehouse_location TEXT NOT NULL DEFAULT '',
    planned_quantity REAL NOT NULL,
    quantity_unit TEXT NOT NULL,
    normalized_quintals REAL NOT NULL,
    duration_days INTEGER NOT NULL,
    storage_conditions TEXT NOT NULL DEFAULT '',
    estimated_charge REAL,
    currency TEXT NOT NULL DEFAULT 'INR',
    charge_basis TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PLANNED' CHECK (status IN ('PLANNED', 'STORED', 'RELEASED', 'CANCELLED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (lot_id) REFERENCES marketplace_produce_lots (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mkt_warehouse_user ON marketplace_warehouse_plans (user_id, lot_id, updated_at DESC);
"""

MIGRATION_004_DOWN = """
DROP TABLE IF EXISTS marketplace_warehouse_plans;
DROP TABLE IF EXISTS marketplace_logistics_plans;
DROP TABLE IF EXISTS marketplace_buyer_offers;
DROP TABLE IF EXISTS marketplace_dispatch_notes;
DROP TABLE IF EXISTS marketplace_produce_lots;
"""

MIGRATION_005_UP = """
CREATE TABLE IF NOT EXISTS market_coordinate_verifications (
    market_id TEXT PRIMARY KEY,
    lat REAL,
    lng REAL,
    source_name TEXT NOT NULL,
    source_reference TEXT NOT NULL DEFAULT '',
    verification_method TEXT NOT NULL,
    verified_at TEXT NOT NULL,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED', 'CANDIDATE', 'UNVERIFIED', 'CONFLICTED', 'UNLOCATED')),
    confidence_classification TEXT NOT NULL,
    coordinate_granularity TEXT NOT NULL CHECK (coordinate_granularity IN ('market_point', 'district_centroid', 'state_centroid', 'none')),
    evidence_strength INTEGER NOT NULL DEFAULT 0,
    candidate_coords_json TEXT NOT NULL DEFAULT '[]',
    conflict_notes TEXT NOT NULL DEFAULT '',
    approved_by_user_id TEXT,
    batch_id TEXT,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mkt_coord_verif_status ON market_coordinate_verifications (verification_status, coordinate_granularity);

CREATE TABLE IF NOT EXISTS geo_enrichment_batches (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_reference TEXT NOT NULL DEFAULT '',
    verification_method TEXT NOT NULL DEFAULT 'ADMIN_CONTROLLED_IMPORT',
    status TEXT NOT NULL CHECK (status IN ('DRY_RUN', 'APPROVED', 'REJECTED', 'ROLLED_BACK')),
    counts_json TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    approved_at TEXT,
    approved_by_user_id TEXT,
    rolled_back_at TEXT,
    rolled_back_by_user_id TEXT,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_geo_batch_status_time ON geo_enrichment_batches (status, created_at DESC);

CREATE TABLE IF NOT EXISTS geo_enrichment_staged_items (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    market_id TEXT NOT NULL DEFAULT '',
    submitted_name TEXT NOT NULL DEFAULT '',
    submitted_state TEXT NOT NULL DEFAULT '',
    submitted_district TEXT NOT NULL DEFAULT '',
    proposed_lat REAL,
    proposed_lng REAL,
    proposed_status TEXT NOT NULL,
    proposed_granularity TEXT NOT NULL,
    confidence_classification TEXT NOT NULL DEFAULT '',
    stage_disposition TEXT NOT NULL,
    validation_reason TEXT NOT NULL DEFAULT '',
    previous_record_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES geo_enrichment_batches (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_geo_staged_batch ON geo_enrichment_staged_items (batch_id, row_number);
CREATE INDEX IF NOT EXISTS idx_geo_staged_market ON geo_enrichment_staged_items (market_id);
"""

MIGRATION_005_DOWN = """
DROP TABLE IF EXISTS geo_enrichment_staged_items;
DROP TABLE IF EXISTS geo_enrichment_batches;
DROP TABLE IF EXISTS market_coordinate_verifications;
"""

MIGRATION_006_UP = """
CREATE TABLE IF NOT EXISTS geo_source_catalog (
    source_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    official_url TEXT NOT NULL,
    data_owner TEXT NOT NULL,
    geographic_coverage TEXT NOT NULL,
    available_fields_json TEXT NOT NULL DEFAULT '[]',
    coordinate_precision TEXT NOT NULL,
    last_updated_date TEXT NOT NULL DEFAULT '',
    license_name TEXT NOT NULL,
    commercial_use_allowed INTEGER,
    attribution_required INTEGER NOT NULL DEFAULT 1,
    update_frequency TEXT NOT NULL DEFAULT '',
    matching_quality_note TEXT NOT NULL DEFAULT '',
    known_limitations TEXT NOT NULL DEFAULT '',
    reliability_tier TEXT NOT NULL DEFAULT 'REFERENCE',
    requires_api_key INTEGER NOT NULL DEFAULT 0,
    acquisition_status TEXT NOT NULL DEFAULT 'ASSESSED',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS market_identity_review_queue (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    external_record_id TEXT NOT NULL,
    external_market_name TEXT NOT NULL,
    external_state TEXT NOT NULL,
    external_district TEXT NOT NULL,
    external_lat REAL,
    external_lng REAL,
    match_classification TEXT NOT NULL CHECK (
        match_classification IN (
            'EXACT_1TO1',
            'CANDIDATE_HIGH',
            'AMBIGUOUS_TWIN',
            'CONFLICTING_ADMIN',
            'GEOMETRY_REJECTED',
            'UNMATCHED'
        )
    ),
    matched_market_id TEXT NOT NULL DEFAULT '',
    candidate_market_ids_json TEXT NOT NULL DEFAULT '[]',
    resolution_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        resolution_status IN ('PENDING', 'APPROVED_MATCH', 'APPROVED_CANDIDATE', 'REJECTED', 'DEFERRED')
    ),
    resolution_note TEXT NOT NULL DEFAULT '',
    resolved_by_user_id TEXT,
    resolved_at TEXT,
    pilot_state TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mkt_review_status ON market_identity_review_queue (resolution_status, match_classification, pilot_state);
CREATE INDEX IF NOT EXISTS idx_mkt_review_ext ON market_identity_review_queue (source_id, external_record_id);

CREATE TABLE IF NOT EXISTS geo_pilot_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    pilot_states_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    batch_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'COMPLETED',
    actor_user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_geo_pilot_time ON geo_pilot_runs (created_at DESC);
"""

MIGRATION_006_DOWN = """
DROP TABLE IF EXISTS geo_pilot_runs;
DROP TABLE IF EXISTS market_identity_review_queue;
DROP TABLE IF EXISTS geo_source_catalog;
"""

MIGRATION_007_UP = """
CREATE TABLE IF NOT EXISTS market_identity_review_queue_v7 (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    external_record_id TEXT NOT NULL,
    external_market_name TEXT NOT NULL,
    external_state TEXT NOT NULL,
    external_district TEXT NOT NULL,
    external_lat REAL,
    external_lng REAL,
    match_classification TEXT NOT NULL CHECK (
        match_classification IN (
            'EXACT_1TO1',
            'CANDIDATE_HIGH',
            'AMBIGUOUS_TWIN',
            'CONFLICTING_ADMIN',
            'GEOMETRY_REJECTED',
            'UNMATCHED'
        )
    ),
    matched_market_id TEXT NOT NULL DEFAULT '',
    candidate_market_ids_json TEXT NOT NULL DEFAULT '[]',
    resolution_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        resolution_status IN (
            'PENDING',
            'CONFIRMED_DISTINCT',
            'CONFIRMED_DUPLICATE',
            'NEEDS_MORE_EVIDENCE',
            'GEOMETRY_RECHECK',
            'SOURCE_CONFLICT',
            'UNRESOLVED',
            'APPROVED_MATCH',
            'APPROVED_CANDIDATE',
            'REJECTED',
            'DEFERRED'
        )
    ),
    resolution_note TEXT NOT NULL DEFAULT '',
    resolved_by_user_id TEXT,
    resolved_at TEXT,
    pilot_state TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    assigned_to_user_id TEXT REFERENCES users (id) ON DELETE SET NULL,
    assigned_at TEXT,
    priority_tier TEXT NOT NULL DEFAULT 'NORMAL' CHECK (priority_tier IN ('HIGH', 'NORMAL', 'LOW')),
    rejection_category TEXT NOT NULL DEFAULT '',
    duplicate_group_ids_json TEXT NOT NULL DEFAULT '[]',
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);

INSERT INTO market_identity_review_queue_v7 (
    id, source_id, external_record_id, external_market_name, external_state,
    external_district, external_lat, external_lng, match_classification,
    matched_market_id, candidate_market_ids_json, resolution_status,
    resolution_note, resolved_by_user_id, resolved_at, pilot_state, created_at,
    rejection_category, updated_at
)
SELECT
    id, source_id, external_record_id, external_market_name, external_state,
    external_district, external_lat, external_lng, match_classification,
    matched_market_id, candidate_market_ids_json, resolution_status,
    resolution_note, resolved_by_user_id, resolved_at, pilot_state, created_at,
    CASE
        WHEN match_classification = 'GEOMETRY_REJECTED' AND lower(resolution_note) LIKE '%outside stored boundary polygon%' THEN 'OUTSIDE_STORED_DISTRICT_POLYGON'
        WHEN match_classification = 'GEOMETRY_REJECTED' AND (lower(resolution_note) LIKE '%same_geometry%' OR lower(resolution_note) LIKE '%coord_dup%') THEN 'DUPLICATE_COORDS_OR_SAME_GEOMETRY'
        WHEN match_classification = 'GEOMETRY_REJECTED' AND (lower(resolution_note) LIKE '%check_state=1%' OR lower(resolution_note) LIKE '%check_state!=0%') THEN 'CHECK_STATE_MISMATCH'
        WHEN match_classification = 'GEOMETRY_REJECTED' THEN 'GEOMETRY_VALIDATION_FAILED'
        ELSE ''
    END,
    COALESCE(resolved_at, created_at)
FROM market_identity_review_queue;

DROP TABLE market_identity_review_queue;
ALTER TABLE market_identity_review_queue_v7 RENAME TO market_identity_review_queue;

CREATE INDEX IF NOT EXISTS idx_mkt_review_status ON market_identity_review_queue (resolution_status, match_classification, pilot_state);
CREATE INDEX IF NOT EXISTS idx_mkt_review_ext ON market_identity_review_queue (source_id, external_record_id);
CREATE INDEX IF NOT EXISTS idx_mkt_review_assigned ON market_identity_review_queue (assigned_to_user_id, priority_tier, resolution_status);

CREATE TABLE IF NOT EXISTS market_identity_review_operations (
    op_id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    operation_type TEXT NOT NULL,
    idempotency_key TEXT,
    status TEXT NOT NULL CHECK (status IN ('STARTED', 'BATCH_STAGED', 'APPLIED', 'COMPLETED', 'FAILED', 'ROLLED_BACK')),
    payload_json TEXT NOT NULL DEFAULT '{}',
    linked_batch_id TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (review_id) REFERENCES market_identity_review_queue (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mkt_review_op_idem
ON market_identity_review_operations (review_id, idempotency_key)
WHERE idempotency_key IS NOT NULL AND idempotency_key != '';

CREATE TABLE IF NOT EXISTS market_identity_review_resolutions (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    op_id TEXT NOT NULL,
    action_type TEXT NOT NULL CHECK (action_type IN ('RESOLVE', 'ROLLBACK')),
    previous_resolution_status TEXT NOT NULL,
    new_resolution_status TEXT NOT NULL,
    previous_matched_market_id TEXT NOT NULL DEFAULT '',
    new_matched_market_id TEXT NOT NULL DEFAULT '',
    duplicate_market_ids_json TEXT NOT NULL DEFAULT '[]',
    previous_resolution_note TEXT NOT NULL DEFAULT '',
    new_resolution_note TEXT NOT NULL DEFAULT '',
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    applied_batch_id TEXT NOT NULL DEFAULT '',
    actor_user_id TEXT NOT NULL,
    version_before INTEGER NOT NULL,
    version_after INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    rolled_back_at TEXT,
    rolled_back_by_user_id TEXT,
    rollback_reason TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (review_id) REFERENCES market_identity_review_queue (id) ON DELETE CASCADE,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_mkt_res_review ON market_identity_review_resolutions (review_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_mkt_res_actor ON market_identity_review_resolutions (actor_user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS market_identity_duplicate_links (
    id TEXT PRIMARY KEY,
    primary_market_id TEXT NOT NULL,
    duplicate_market_id TEXT NOT NULL,
    review_id TEXT NOT NULL,
    resolution_id TEXT NOT NULL,
    source_id TEXT NOT NULL DEFAULT '',
    evidence_note TEXT NOT NULL DEFAULT '',
    created_by_user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    deactivated_at TEXT,
    deactivated_by_user_id TEXT,
    deactivation_reason TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (review_id) REFERENCES market_identity_review_queue (id) ON DELETE CASCADE,
    FOREIGN KEY (resolution_id) REFERENCES market_identity_review_resolutions (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mkt_dup_active
ON market_identity_duplicate_links (primary_market_id, duplicate_market_id)
WHERE active = 1;
CREATE INDEX IF NOT EXISTS idx_mkt_dup_rev ON market_identity_duplicate_links (review_id, active);
"""

MIGRATION_007_DOWN = """
DROP TABLE IF EXISTS market_identity_duplicate_links;
DROP TABLE IF EXISTS market_identity_review_resolutions;
DROP TABLE IF EXISTS market_identity_review_operations;

CREATE TABLE IF NOT EXISTS market_identity_review_queue_v6 (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    external_record_id TEXT NOT NULL,
    external_market_name TEXT NOT NULL,
    external_state TEXT NOT NULL,
    external_district TEXT NOT NULL,
    external_lat REAL,
    external_lng REAL,
    match_classification TEXT NOT NULL CHECK (
        match_classification IN (
            'EXACT_1TO1',
            'CANDIDATE_HIGH',
            'AMBIGUOUS_TWIN',
            'CONFLICTING_ADMIN',
            'GEOMETRY_REJECTED',
            'UNMATCHED'
        )
    ),
    matched_market_id TEXT NOT NULL DEFAULT '',
    candidate_market_ids_json TEXT NOT NULL DEFAULT '[]',
    resolution_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        resolution_status IN ('PENDING', 'APPROVED_MATCH', 'APPROVED_CANDIDATE', 'REJECTED', 'DEFERRED')
    ),
    resolution_note TEXT NOT NULL DEFAULT '',
    resolved_by_user_id TEXT,
    resolved_at TEXT,
    pilot_state TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

INSERT INTO market_identity_review_queue_v6 (
    id, source_id, external_record_id, external_market_name, external_state,
    external_district, external_lat, external_lng, match_classification,
    matched_market_id, candidate_market_ids_json, resolution_status,
    resolution_note, resolved_by_user_id, resolved_at, pilot_state, created_at
)
SELECT
    id, source_id, external_record_id, external_market_name, external_state,
    external_district, external_lat, external_lng, match_classification,
    matched_market_id, candidate_market_ids_json,
    CASE resolution_status
        WHEN 'CONFIRMED_DISTINCT' THEN 'APPROVED_MATCH'
        WHEN 'CONFIRMED_DUPLICATE' THEN 'APPROVED_MATCH'
        WHEN 'NEEDS_MORE_EVIDENCE' THEN 'DEFERRED'
        WHEN 'GEOMETRY_RECHECK' THEN 'REJECTED'
        WHEN 'SOURCE_CONFLICT' THEN 'REJECTED'
        WHEN 'UNRESOLVED' THEN 'DEFERRED'
        ELSE resolution_status
    END,
    resolution_note, resolved_by_user_id, resolved_at, pilot_state, created_at
FROM market_identity_review_queue;

DROP TABLE market_identity_review_queue;
ALTER TABLE market_identity_review_queue_v6 RENAME TO market_identity_review_queue;

CREATE INDEX IF NOT EXISTS idx_mkt_review_status ON market_identity_review_queue (resolution_status, match_classification, pilot_state);
CREATE INDEX IF NOT EXISTS idx_mkt_review_ext ON market_identity_review_queue (source_id, external_record_id);
"""

APP_MIGRATIONS: tuple[MigrationStep, ...] = (
    MigrationStep(
        version=1,
        name="001_initial_p02_identity_rbac_audit",
        up_sql=MIGRATION_001_UP,
        down_sql=MIGRATION_001_DOWN,
    ),
    MigrationStep(
        version=2,
        name="002_p13_farm_economics_scenarios",
        up_sql=MIGRATION_002_UP,
        down_sql=MIGRATION_002_DOWN,
    ),
    MigrationStep(
        version=3,
        name="003_p14_user_workspace_personalization",
        up_sql=MIGRATION_003_UP,
        down_sql=MIGRATION_003_DOWN,
    ),
    MigrationStep(
        version=4,
        name="004_p15_marketplace_preparation",
        up_sql=MIGRATION_004_UP,
        down_sql=MIGRATION_004_DOWN,
    ),
    MigrationStep(
        version=5,
        name="005_p16_market_geospatial_intelligence",
        up_sql=MIGRATION_005_UP,
        down_sql=MIGRATION_005_DOWN,
    ),
    MigrationStep(
        version=6,
        name="006_p17_trusted_source_acquisition_and_review",
        up_sql=MIGRATION_006_UP,
        down_sql=MIGRATION_006_DOWN,
    ),
    MigrationStep(
        version=7,
        name="007_p19_human_identity_resolution_operations",
        up_sql=MIGRATION_007_UP,
        down_sql=MIGRATION_007_DOWN,
    ),
)


def probe_sqlite_state(db_path: Path) -> dict:
    """Inspect a SQLite database in read-only mode without creating files."""
    path = Path(db_path)
    if not path.exists() or not path.is_file():
        return {"exists": False, "journal_mode": None, "integrity": None, "foreign_key_issues": None}

    def _probe() -> dict:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10.0)
        try:
            conn.execute("PRAGMA busy_timeout = 10000;")
            conn.execute("PRAGMA query_only = ON;")
            jm = conn.execute("PRAGMA journal_mode;").fetchone()
            ok = conn.execute("PRAGMA integrity_check;").fetchone()
            fk = conn.execute("PRAGMA foreign_key_check;").fetchall()
            return {
                "exists": True,
                "size_bytes": path.stat().st_size,
                "journal_mode": str(jm[0]).lower() if jm else None,
                "integrity": str(ok[0]).lower() if ok else None,
                "foreign_key_issues": len(fk),
            }
        finally:
            conn.close()

    return _run_with_locked_retry(_probe)


def backup_sqlite_database(src_path: Path, dst_path: Path) -> dict:
    """
    Create an online consistent SQLite backup using sqlite3.Connection.backup()
    and verify integrity_check + foreign_key_check on the backup copy.
    Never overwrites active sidecar files directly.
    """
    src = Path(src_path)
    dst = Path(dst_path)
    if not src.exists():
        raise FileNotFoundError(f"Source database not found: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        raise FileExistsError(f"Refusing to overwrite existing backup file: {dst}")

    src_conn = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=15.0)
    src_conn.execute("PRAGMA busy_timeout = 15000;")
    dst_conn = sqlite3.connect(str(dst), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        ok = dst_conn.execute("PRAGMA integrity_check;").fetchone()
        fk = dst_conn.execute("PRAGMA foreign_key_check;").fetchall()
        if not ok or str(ok[0]).lower() != "ok":
            raise RuntimeError(f"Backup integrity_check failed: {ok}")
        if fk:
            raise RuntimeError(f"Backup foreign_key_check failed: {len(fk)} issue(s)")
        return {
            "source_size": src.stat().st_size,
            "backup_size": dst.stat().st_size,
            "integrity": "ok",
            "foreign_key_issues": 0,
        }
    finally:
        dst_conn.close()
        src_conn.close()


def enable_wal_mode(db_path: Path) -> dict:
    """
    Safely switch a target SQLite database to WAL mode and verify the returned pragma.
    Caller must run backups before invoking on an existing production database.
    """
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"Database does not exist: {path}")
    conn = sqlite3.connect(str(path), timeout=15.0)
    try:
        conn.execute("PRAGMA busy_timeout = 15000;")
        jm = conn.execute("PRAGMA journal_mode = WAL;").fetchone()
        mode = str(jm[0]).lower() if jm else "unknown"
        conn.execute("PRAGMA synchronous = NORMAL;")
        ok = conn.execute("PRAGMA integrity_check;").fetchone()
        if mode != "wal":
            raise RuntimeError(f"SQLite failed to enter WAL mode (active mode={mode!r})")
        return {"journal_mode": mode, "integrity": str(ok[0]).lower() if ok else "unknown"}
    finally:
        conn.close()


class AppDatabase:
    """
    Versioned, WAL-enabled SQLite connection manager for `agropulse_app.db`.
    Uses serialized schema initialization and bounded transactions.
    """

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else get_app_db_path()
        self._migration_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self.verified_journal_mode: str = "unknown"
        self.ensure_migrated()

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE;")
            else:
                conn.execute("PRAGMA query_only = ON;")
            yield conn
            if write and conn.in_transaction:
                conn.execute("COMMIT;")
        except Exception:
            if write and conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def ensure_migrated(self, target_version: Optional[int] = None) -> List[int]:
        """Apply pending idempotent schema migrations inside a serialized lock + transaction."""
        with self._migration_lock, self._write_lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
            conn.row_factory = sqlite3.Row
            applied_now: List[int] = []
            try:
                conn.execute("PRAGMA busy_timeout = 15000;")
                conn.execute("PRAGMA foreign_keys = ON;")
                jm_row = conn.execute("PRAGMA journal_mode = WAL;").fetchone()
                self.verified_journal_mode = str(jm_row[0]).lower() if jm_row else "unknown"
                conn.execute("PRAGMA synchronous = NORMAL;")

                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        checksum TEXT NOT NULL,
                        applied_at TEXT NOT NULL
                    );
                    """
                )
                existing = {
                    int(r["version"]): str(r["checksum"])
                    for r in conn.execute("SELECT version, checksum FROM schema_migrations").fetchall()
                }
                now_iso = datetime.now(timezone.utc).isoformat()
                for step in APP_MIGRATIONS:
                    if target_version is not None and step.version > target_version:
                        continue
                    if step.version in existing:
                        if existing[step.version] != step.checksum:
                            raise RuntimeError(
                                f"Migration checksum mismatch for v{step.version} ({step.name})"
                            )
                        continue
                    conn.executescript_in_txn if False else None
                    # Split cleanly on ';' so it stays within our explicit transaction
                    for stmt in [s.strip() for s in step.up_sql.split(";") if s.strip()]:
                        conn.execute(stmt)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, checksum, applied_at) VALUES (?, ?, ?, ?)",
                        (step.version, step.name, step.checksum, now_iso),
                    )
                    applied_now.append(step.version)
                if 1 in existing or 1 in applied_now:
                    self._ensure_runtime_query_indexes(conn)
                conn.execute("COMMIT;")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()
            return applied_now

    @staticmethod
    def _ensure_runtime_query_indexes(conn: sqlite3.Connection) -> None:
        """Create non-destructive composite indexes for P5.1 W2 server-side admin queries."""
        for ddl in (
            "CREATE INDEX IF NOT EXISTS idx_users_created_id ON users (created_at DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_users_status_created ON users (account_status, created_at DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_users_role_status_created ON users (role, account_status, created_at DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_audit_timestamp_id ON audit_logs (timestamp DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_audit_outcome_time ON audit_logs (outcome, timestamp DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_audit_resource_time ON audit_logs (resource_type, timestamp DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_audit_action_time ON audit_logs (action, timestamp DESC, id ASC);",
            "CREATE INDEX IF NOT EXISTS idx_audit_actor_time ON audit_logs (actor_user_id, timestamp DESC, id ASC);",
        ):
            conn.execute(ddl)

    def rollback_migration(self, target_version: int = 0) -> List[int]:
        """Reversibly downgrade migrations strictly above `target_version` (for verified rollback testing)."""
        with self._migration_lock, self._write_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
            conn.row_factory = sqlite3.Row
            reverted: List[int] = []
            try:
                conn.execute("PRAGMA busy_timeout = 15000;")
                conn.execute("PRAGMA foreign_keys = ON;")
                conn.execute("BEGIN IMMEDIATE;")
                applied = {
                    int(r["version"])
                    for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
                }
                for step in sorted(APP_MIGRATIONS, key=lambda s: s.version, reverse=True):
                    if step.version <= target_version or step.version not in applied:
                        continue
                    for stmt in [s.strip() for s in step.down_sql.split(";") if s.strip()]:
                        conn.execute(stmt)
                    conn.execute("DELETE FROM schema_migrations WHERE version = ?", (step.version,))
                    reverted.append(step.version)
                conn.execute("COMMIT;")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()
            return reverted

    def get_schema_version(self) -> int:
        with self.connect(write=False) as conn:
            row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
            return int(row["v"]) if row else 0

    def checkpoint_wal(self, mode: str = "PASSIVE") -> tuple[int, int, int]:
        """Safely checkpoint WAL pages without deleting sidecar files while DB is active."""
        norm = mode.strip().upper()
        if norm not in {"PASSIVE", "FULL", "RESTART", "TRUNCATE"}:
            raise ValueError(f"Unsupported checkpoint mode: {mode}")

        def _do_checkpoint() -> tuple[int, int, int]:
            with self._write_lock:
                conn = sqlite3.connect(str(self.db_path), timeout=15.0)
                try:
                    conn.execute("PRAGMA busy_timeout = 15000;")
                    row = conn.execute(f"PRAGMA wal_checkpoint({norm});").fetchone()
                    return (int(row[0]), int(row[1]), int(row[2])) if row else (0, 0, 0)
                finally:
                    conn.close()

        return _run_with_locked_retry(_do_checkpoint)

    def get_lightweight_status(self) -> dict:
        """
        Fast, bounded SQLite liveness & schema check for `/health` and `/admin/db/reliability`.
        Does NOT execute expensive `PRAGMA integrity_check` or `PRAGMA foreign_key_check`.
        """
        def _probe_fast() -> dict:
            if not self.db_path.exists() or not self.db_path.is_file():
                raise FileNotFoundError("Application database file is unavailable.")
            with self.connect(write=False) as conn:
                jm = conn.execute("PRAGMA journal_mode;").fetchone()
                sv = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
                conn.execute("SELECT 1 FROM sqlite_master LIMIT 1;").fetchone()
                wal_path = Path(f"{self.db_path}-wal")
                wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0
                return {
                    "ready": True,
                    "journal_mode": str(jm[0]).lower() if jm else "unknown",
                    "schema_version": int(sv[0]) if sv else 0,
                    "wal_size_bytes": wal_bytes,
                }

        return _run_with_locked_retry(_probe_fast)

    def get_reliability_status(self) -> dict:
        def _probe() -> dict:
            with self.connect(write=False) as conn:
                jm = conn.execute("PRAGMA journal_mode;").fetchone()
                sv = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
                ok = conn.execute("PRAGMA integrity_check;").fetchone()
                fk = conn.execute("PRAGMA foreign_key_check;").fetchall()
                wal_path = Path(f"{self.db_path}-wal")
                wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0
                return {
                    "journal_mode": str(jm[0]).lower() if jm else "unknown",
                    "schema_version": int(sv[0]) if sv else 0,
                    "integrity": str(ok[0]).lower() if ok else "unknown",
                    "foreign_key_issues": len(fk),
                    "wal_size_bytes": wal_bytes,
                }

        return _run_with_locked_retry(_probe)
