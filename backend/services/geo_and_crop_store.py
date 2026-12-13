from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from services.market_repository import get_market_db_path


class GeoAndCropStore:
    """
    Normalized SQLite store for universal crop taxonomy, dynamic commodity discovery,
    global country/territory metadata, variable-depth administrative hierarchies,
    separated electoral constituencies, agricultural markets, separated geometry refs,
    and transactional/idempotent import checkpoints.
    """

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else get_market_db_path()
        self._write_lock = threading.Lock()
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS geo_sources (
                    source_id TEXT PRIMARY KEY,
                    source_name TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    license TEXT NOT NULL,
                    attribution_required INTEGER NOT NULL DEFAULT 1,
                    commercial_use_allowed INTEGER,
                    country_scope TEXT NOT NULL DEFAULT 'GLOBAL',
                    admin_level_scope TEXT NOT NULL DEFAULT '',
                    dataset_release TEXT NOT NULL DEFAULT '',
                    reference_date TEXT,
                    downloaded_at TEXT,
                    checksum_sha256 TEXT,
                    byte_size INTEGER NOT NULL DEFAULT 0,
                    record_count INTEGER NOT NULL DEFAULT 0,
                    import_status TEXT NOT NULL DEFAULT 'NOT_IMPORTED',
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS geo_import_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    country_iso2 TEXT NOT NULL DEFAULT '',
                    admin_level TEXT NOT NULL DEFAULT '',
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    rows_seen INTEGER NOT NULL DEFAULT 0,
                    rows_inserted INTEGER NOT NULL DEFAULT 0,
                    rows_updated INTEGER NOT NULL DEFAULT 0,
                    rows_skipped INTEGER NOT NULL DEFAULT 0,
                    checkpoint_cursor INTEGER NOT NULL DEFAULT 0,
                    checksum_sha256 TEXT,
                    error_message TEXT,
                    FOREIGN KEY (source_id) REFERENCES geo_sources(source_id)
                );

                CREATE TABLE IF NOT EXISTS world_countries (
                    country_iso2 TEXT PRIMARY KEY,
                    country_iso3 TEXT,
                    numeric_code TEXT,
                    official_name TEXT NOT NULL,
                    common_name TEXT NOT NULL,
                    alt_names_json TEXT NOT NULL DEFAULT '[]',
                    sovereignty_class TEXT NOT NULL,
                    parent_country_iso2 TEXT,
                    continent TEXT,
                    capital TEXT,
                    currency_code TEXT,
                    geoname_id TEXT,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admin_level_definitions (
                    country_iso2 TEXT NOT NULL,
                    level_order INTEGER NOT NULL,
                    level_code TEXT NOT NULL,
                    level_label TEXT NOT NULL,
                    local_authority_entity TEXT NOT NULL DEFAULT '',
                    mandatory INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (country_iso2, level_order)
                );

                CREATE TABLE IF NOT EXISTS geo_geometries (
                    geometry_ref_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    adm_level TEXT NOT NULL,
                    boundary_id TEXT NOT NULL,
                    boundary_year TEXT,
                    canonical_label TEXT NOT NULL DEFAULT '',
                    license TEXT NOT NULL,
                    gj_download_url TEXT NOT NULL,
                    simplified_url TEXT NOT NULL DEFAULT '',
                    local_cache_path TEXT,
                    checksum_sha256 TEXT,
                    storage_status TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admin_areas (
                    area_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    level_order INTEGER NOT NULL,
                    level_code TEXT NOT NULL,
                    parent_area_id TEXT,
                    official_name TEXT NOT NULL,
                    local_code TEXT,
                    census_2001_code TEXT,
                    census_2011_code TEXT,
                    alt_names_json TEXT NOT NULL DEFAULT '[]',
                    local_body_type TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    valid_from TEXT,
                    valid_to TEXT,
                    boundary_version TEXT NOT NULL DEFAULT '',
                    source_date TEXT,
                    geometry_ref_id TEXT,
                    centroid_lat REAL,
                    centroid_lng REAL,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (country_iso2) REFERENCES world_countries(country_iso2)
                );

                CREATE INDEX IF NOT EXISTS idx_admin_areas_country_level
                    ON admin_areas(country_iso2, level_order, official_name);
                CREATE INDEX IF NOT EXISTS idx_admin_areas_parent
                    ON admin_areas(parent_area_id);
                CREATE INDEX IF NOT EXISTS idx_admin_areas_local_code
                    ON admin_areas(country_iso2, local_code);

                CREATE TABLE IF NOT EXISTS admin_area_relationships (
                    child_area_id TEXT NOT NULL,
                    parent_area_id TEXT NOT NULL,
                    relationship_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (child_area_id, parent_area_id, relationship_type),
                    FOREIGN KEY (child_area_id) REFERENCES admin_areas(area_id),
                    FOREIGN KEY (parent_area_id) REFERENCES admin_areas(area_id)
                );

                CREATE TABLE IF NOT EXISTS electoral_constituencies (
                    constituency_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    state_name TEXT NOT NULL,
                    state_code TEXT NOT NULL DEFAULT '',
                    constituency_type TEXT NOT NULL,
                    official_name TEXT NOT NULL,
                    official_code TEXT NOT NULL DEFAULT '',
                    reserved_category TEXT NOT NULL DEFAULT '',
                    official_authority TEXT NOT NULL,
                    boundary_version TEXT NOT NULL DEFAULT '',
                    effective_dates TEXT,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (country_iso2) REFERENCES world_countries(country_iso2)
                );

                CREATE INDEX IF NOT EXISTS idx_electoral_country_state
                    ON electoral_constituencies(country_iso2, constituency_type, state_name);

                CREATE TABLE IF NOT EXISTS electoral_admin_mapping (
                    constituency_id TEXT NOT NULL,
                    area_id TEXT NOT NULL,
                    mapping_scope TEXT NOT NULL,
                    overlap_type TEXT NOT NULL DEFAULT 'intersects',
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    PRIMARY KEY (constituency_id, area_id, mapping_scope),
                    FOREIGN KEY (constituency_id) REFERENCES electoral_constituencies(constituency_id),
                    FOREIGN KEY (area_id) REFERENCES admin_areas(area_id)
                );

                CREATE TABLE IF NOT EXISTS agricultural_markets (
                    market_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    admin_area_id TEXT,
                    admin_level_1 TEXT NOT NULL,
                    admin_level_2 TEXT NOT NULL DEFAULT '',
                    market_name TEXT NOT NULL,
                    market_type TEXT NOT NULL DEFAULT 'apmc_mandi',
                    aliases_json TEXT NOT NULL DEFAULT '[]',
                    lat REAL,
                    lng REAL,
                    coordinate_granularity TEXT NOT NULL DEFAULT 'none',
                    is_seed INTEGER NOT NULL DEFAULT 0,
                    agmarknet_verified INTEGER NOT NULL DEFAULT 0,
                    observation_count INTEGER NOT NULL DEFAULT 0,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (country_iso2) REFERENCES world_countries(country_iso2)
                );

                CREATE INDEX IF NOT EXISTS idx_agri_markets_country_adm1
                    ON agricultural_markets(country_iso2, admin_level_1, admin_level_2);

                CREATE TABLE IF NOT EXISTS crop_registry_catalog (
                    crop_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    aliases_json TEXT NOT NULL DEFAULT '[]',
                    local_names_json TEXT NOT NULL DEFAULT '[]',
                    official_agmarknet_names_json TEXT NOT NULL DEFAULT '[]',
                    accepted_units_json TEXT NOT NULL DEFAULT '[]',
                    price_unit TEXT NOT NULL,
                    season TEXT NOT NULL DEFAULT 'Unknown',
                    mapping_confidence TEXT NOT NULL,
                    mapping_status TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    provenance TEXT NOT NULL DEFAULT '',
                    evidence_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS crop_discovery_queue (
                    raw_commodity_norm TEXT PRIMARY KEY,
                    raw_commodity TEXT NOT NULL,
                    discovered_from TEXT NOT NULL,
                    discovered_date TEXT NOT NULL,
                    sample_count INTEGER NOT NULL DEFAULT 1,
                    classification TEXT NOT NULL,
                    suggested_crop_id TEXT,
                    mapping_confidence TEXT NOT NULL DEFAULT 'unverified',
                    resolution_status TEXT NOT NULL,
                    evidence_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                """
            )

    def register_source(self, source: dict) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO geo_sources (
                    source_id, source_name, source_url, license, attribution_required,
                    commercial_use_allowed, country_scope, admin_level_scope, dataset_release,
                    reference_date, downloaded_at, checksum_sha256, byte_size, record_count,
                    import_status, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    source_name = excluded.source_name,
                    source_url = excluded.source_url,
                    license = excluded.license,
                    attribution_required = excluded.attribution_required,
                    commercial_use_allowed = excluded.commercial_use_allowed,
                    country_scope = excluded.country_scope,
                    admin_level_scope = excluded.admin_level_scope,
                    dataset_release = excluded.dataset_release,
                    reference_date = excluded.reference_date,
                    downloaded_at = COALESCE(excluded.downloaded_at, geo_sources.downloaded_at),
                    checksum_sha256 = COALESCE(excluded.checksum_sha256, geo_sources.checksum_sha256),
                    byte_size = CASE WHEN excluded.byte_size > 0 THEN excluded.byte_size ELSE geo_sources.byte_size END,
                    record_count = CASE WHEN excluded.record_count > 0 THEN excluded.record_count ELSE geo_sources.record_count END,
                    import_status = excluded.import_status,
                    notes = excluded.notes
                """,
                (
                    source["source_id"],
                    source["source_name"],
                    source["source_url"],
                    source["license"],
                    1 if source.get("attribution_required", True) else 0,
                    None if source.get("commercial_use_allowed") is None else (1 if source["commercial_use_allowed"] else 0),
                    source.get("country_scope", "GLOBAL"),
                    source.get("admin_level_scope", ""),
                    source.get("dataset_release", ""),
                    source.get("reference_date"),
                    source.get("downloaded_at"),
                    source.get("checksum_sha256"),
                    int(source.get("byte_size") or 0),
                    int(source.get("record_count") or 0),
                    source.get("import_status", "NOT_IMPORTED"),
                    source.get("notes", ""),
                ),
            )

    def upsert_countries_batch(self, countries: Sequence[dict]) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        with self._write_lock, self._connect() as conn:
            for c in countries:
                exists = conn.execute(
                    "SELECT 1 FROM world_countries WHERE country_iso2 = ?",
                    (c["country_iso2"],),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO world_countries (
                        country_iso2, country_iso3, numeric_code, official_name, common_name,
                        alt_names_json, sovereignty_class, parent_country_iso2, continent,
                        capital, currency_code, geoname_id, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(country_iso2) DO UPDATE SET
                        country_iso3 = COALESCE(excluded.country_iso3, world_countries.country_iso3),
                        numeric_code = COALESCE(excluded.numeric_code, world_countries.numeric_code),
                        official_name = excluded.official_name,
                        common_name = excluded.common_name,
                        alt_names_json = excluded.alt_names_json,
                        sovereignty_class = excluded.sovereignty_class,
                        parent_country_iso2 = excluded.parent_country_iso2,
                        continent = COALESCE(excluded.continent, world_countries.continent),
                        capital = COALESCE(excluded.capital, world_countries.capital),
                        currency_code = COALESCE(excluded.currency_code, world_countries.currency_code),
                        geoname_id = COALESCE(excluded.geoname_id, world_countries.geoname_id),
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        c["country_iso2"],
                        c.get("country_iso3"),
                        c.get("numeric_code"),
                        c["official_name"],
                        c.get("common_name") or c["official_name"],
                        json.dumps(c.get("alt_names", []), ensure_ascii=False),
                        c["sovereignty_class"],
                        c.get("parent_country_iso2"),
                        c.get("continent"),
                        c.get("capital"),
                        c.get("currency_code"),
                        c.get("geoname_id"),
                        c["source_id"],
                        c["verification_status"],
                        now_iso,
                    ),
                )
                if exists:
                    updated += 1
                else:
                    inserted += 1
        return {"inserted": inserted, "updated": updated, "total": len(countries)}

    def upsert_admin_level_definitions(self, country_iso2: str, levels: Sequence[dict]) -> int:
        with self._write_lock, self._connect() as conn:
            for lvl in levels:
                conn.execute(
                    """
                    INSERT INTO admin_level_definitions (
                        country_iso2, level_order, level_code, level_label, local_authority_entity, mandatory
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(country_iso2, level_order) DO UPDATE SET
                        level_code = excluded.level_code,
                        level_label = excluded.level_label,
                        local_authority_entity = excluded.local_authority_entity,
                        mandatory = excluded.mandatory
                    """,
                    (
                        country_iso2,
                        int(lvl["level"]),
                        lvl["code"],
                        lvl["label"],
                        lvl.get("authority_entity") or lvl.get("lgd_entity") or "",
                        1 if lvl.get("mandatory") else 0,
                    ),
                )
        return len(levels)

    def upsert_geometries_batch(self, rows: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for g in rows:
                conn.execute(
                    """
                    INSERT INTO geo_geometries (
                        geometry_ref_id, country_iso2, adm_level, boundary_id, boundary_year,
                        canonical_label, license, gj_download_url, simplified_url,
                        local_cache_path, checksum_sha256, storage_status, source_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(geometry_ref_id) DO UPDATE SET
                        boundary_year = excluded.boundary_year,
                        canonical_label = excluded.canonical_label,
                        license = excluded.license,
                        gj_download_url = excluded.gj_download_url,
                        simplified_url = excluded.simplified_url,
                        local_cache_path = COALESCE(excluded.local_cache_path, geo_geometries.local_cache_path),
                        checksum_sha256 = COALESCE(excluded.checksum_sha256, geo_geometries.checksum_sha256),
                        storage_status = excluded.storage_status,
                        source_id = excluded.source_id,
                        updated_at = excluded.updated_at
                    """,
                    (
                        g["geometry_ref_id"],
                        g["country_iso2"],
                        g["adm_level"],
                        g["boundary_id"],
                        g.get("boundary_year"),
                        g.get("canonical_label", ""),
                        g["license"],
                        g["gj_download_url"],
                        g.get("simplified_url", ""),
                        g.get("local_cache_path"),
                        g.get("checksum_sha256"),
                        g["storage_status"],
                        g["source_id"],
                        now_iso,
                    ),
                )
        return len(rows)

    def upsert_admin_areas_batch(
        self,
        areas: Sequence[dict],
        *,
        relationships: Sequence[dict] = (),
        batch_size: int = 1000,
    ) -> dict:
        """Transactional bounded-batch idempotent upsert preserving referential & rollback safety."""
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        rel_count = 0

        with self._write_lock, self._connect() as conn:
            for start in range(0, len(areas), batch_size):
                chunk = areas[start : start + batch_size]
                for a in chunk:
                    exists = conn.execute(
                        "SELECT 1 FROM admin_areas WHERE area_id = ?",
                        (a["area_id"],),
                    ).fetchone()
                    conn.execute(
                        """
                        INSERT INTO admin_areas (
                            area_id, country_iso2, level_order, level_code, parent_area_id,
                            official_name, local_code, census_2001_code, census_2011_code,
                            alt_names_json, local_body_type, is_active, valid_from, valid_to,
                            boundary_version, source_date, geometry_ref_id,
                            centroid_lat, centroid_lng, source_id, verification_status, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(area_id) DO UPDATE SET
                            parent_area_id = COALESCE(excluded.parent_area_id, admin_areas.parent_area_id),
                            official_name = excluded.official_name,
                            local_code = COALESCE(excluded.local_code, admin_areas.local_code),
                            census_2001_code = COALESCE(excluded.census_2001_code, admin_areas.census_2001_code),
                            census_2011_code = COALESCE(excluded.census_2011_code, admin_areas.census_2011_code),
                            alt_names_json = excluded.alt_names_json,
                            local_body_type = COALESCE(NULLIF(excluded.local_body_type, ''), admin_areas.local_body_type),
                            is_active = excluded.is_active,
                            valid_from = COALESCE(excluded.valid_from, admin_areas.valid_from),
                            valid_to = COALESCE(excluded.valid_to, admin_areas.valid_to),
                            boundary_version = COALESCE(NULLIF(excluded.boundary_version, ''), admin_areas.boundary_version),
                            source_date = COALESCE(excluded.source_date, admin_areas.source_date),
                            geometry_ref_id = COALESCE(excluded.geometry_ref_id, admin_areas.geometry_ref_id),
                            centroid_lat = COALESCE(excluded.centroid_lat, admin_areas.centroid_lat),
                            centroid_lng = COALESCE(excluded.centroid_lng, admin_areas.centroid_lng),
                            source_id = excluded.source_id,
                            verification_status = excluded.verification_status,
                            updated_at = excluded.updated_at
                        """,
                        (
                            a["area_id"],
                            a["country_iso2"],
                            int(a["level_order"]),
                            a["level_code"],
                            a.get("parent_area_id"),
                            a["official_name"],
                            a.get("local_code"),
                            a.get("census_2001_code"),
                            a.get("census_2011_code"),
                            json.dumps(a.get("alt_names", []), ensure_ascii=False),
                            a.get("local_body_type", ""),
                            1 if a.get("is_active", True) else 0,
                            a.get("valid_from"),
                            a.get("valid_to"),
                            a.get("boundary_version", ""),
                            a.get("source_date"),
                            a.get("geometry_ref_id"),
                            a.get("centroid_lat"),
                            a.get("centroid_lng"),
                            a["source_id"],
                            a["verification_status"],
                            now_iso,
                        ),
                    )
                    if exists:
                        updated += 1
                    else:
                        inserted += 1

            for rel in relationships:
                conn.execute(
                    """
                    INSERT INTO admin_area_relationships (
                        child_area_id, parent_area_id, relationship_type, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(child_area_id, parent_area_id, relationship_type) DO UPDATE SET
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        rel["child_area_id"],
                        rel["parent_area_id"],
                        rel["relationship_type"],
                        rel["source_id"],
                        rel["verification_status"],
                        now_iso,
                    ),
                )
                rel_count += 1

        return {"inserted": inserted, "updated": updated, "relationships": rel_count}

    def upsert_electoral_batch(self, rows: Sequence[dict]) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        with self._write_lock, self._connect() as conn:
            for e in rows:
                exists = conn.execute(
                    "SELECT 1 FROM electoral_constituencies WHERE constituency_id = ?",
                    (e["constituency_id"],),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO electoral_constituencies (
                        constituency_id, country_iso2, state_name, state_code, constituency_type,
                        official_name, official_code, reserved_category, official_authority,
                        boundary_version, effective_dates, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(constituency_id) DO UPDATE SET
                        state_name = excluded.state_name,
                        state_code = excluded.state_code,
                        official_name = excluded.official_name,
                        official_code = excluded.official_code,
                        reserved_category = excluded.reserved_category,
                        official_authority = excluded.official_authority,
                        boundary_version = excluded.boundary_version,
                        effective_dates = excluded.effective_dates,
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        e["constituency_id"],
                        e["country_iso2"],
                        e["state_name"],
                        e.get("state_code", ""),
                        e["constituency_type"],
                        e["official_name"],
                        e.get("official_code", ""),
                        e.get("reserved_category", ""),
                        e["official_authority"],
                        e.get("boundary_version", ""),
                        e.get("effective_dates"),
                        e["source_id"],
                        e["verification_status"],
                        now_iso,
                    ),
                )
                if exists:
                    updated += 1
                else:
                    inserted += 1
        return {"inserted": inserted, "updated": updated}

    def upsert_markets_batch(self, markets: Sequence[dict]) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        with self._write_lock, self._connect() as conn:
            for m in markets:
                exists = conn.execute(
                    "SELECT 1 FROM agricultural_markets WHERE market_id = ?",
                    (m["market_id"],),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO agricultural_markets (
                        market_id, country_iso2, admin_area_id, admin_level_1, admin_level_2,
                        market_name, market_type, aliases_json, lat, lng, coordinate_granularity,
                        is_seed, agmarknet_verified, observation_count, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(market_id) DO UPDATE SET
                        admin_area_id = COALESCE(excluded.admin_area_id, agricultural_markets.admin_area_id),
                        admin_level_1 = excluded.admin_level_1,
                        admin_level_2 = excluded.admin_level_2,
                        market_name = excluded.market_name,
                        market_type = excluded.market_type,
                        aliases_json = excluded.aliases_json,
                        lat = COALESCE(excluded.lat, agricultural_markets.lat),
                        lng = COALESCE(excluded.lng, agricultural_markets.lng),
                        coordinate_granularity = excluded.coordinate_granularity,
                        is_seed = MAX(agricultural_markets.is_seed, excluded.is_seed),
                        agmarknet_verified = MAX(agricultural_markets.agmarknet_verified, excluded.agmarknet_verified),
                        observation_count = excluded.observation_count,
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        m["market_id"],
                        m["country_iso2"],
                        m.get("admin_area_id"),
                        m["admin_level_1"],
                        m.get("admin_level_2", ""),
                        m["market_name"],
                        m.get("market_type", "apmc_mandi"),
                        json.dumps(m.get("aliases", []), ensure_ascii=False),
                        m.get("lat"),
                        m.get("lng"),
                        m.get("coordinate_granularity", "none"),
                        1 if m.get("is_seed") else 0,
                        1 if m.get("agmarknet_verified") else 0,
                        int(m.get("observation_count") or 0),
                        m["source_id"],
                        m["verification_status"],
                        now_iso,
                    ),
                )
                if exists:
                    updated += 1
                else:
                    inserted += 1
        return {"inserted": inserted, "updated": updated}

    def upsert_crop_catalog_batch(self, crops: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for c in crops:
                conn.execute(
                    """
                    INSERT INTO crop_registry_catalog (
                        crop_id, display_name, category, aliases_json, local_names_json,
                        official_agmarknet_names_json, accepted_units_json, price_unit, season,
                        mapping_confidence, mapping_status, classification, provenance, evidence_note, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(crop_id) DO UPDATE SET
                        display_name = excluded.display_name,
                        category = excluded.category,
                        aliases_json = excluded.aliases_json,
                        local_names_json = excluded.local_names_json,
                        official_agmarknet_names_json = excluded.official_agmarknet_names_json,
                        accepted_units_json = excluded.accepted_units_json,
                        price_unit = excluded.price_unit,
                        season = excluded.season,
                        mapping_confidence = excluded.mapping_confidence,
                        mapping_status = excluded.mapping_status,
                        classification = excluded.classification,
                        provenance = excluded.provenance,
                        evidence_note = excluded.evidence_note,
                        updated_at = excluded.updated_at
                    """,
                    (
                        c["crop_id"],
                        c["display_name"],
                        c["category"],
                        json.dumps(c.get("aliases", []), ensure_ascii=False),
                        json.dumps(c.get("local_names", []), ensure_ascii=False),
                        json.dumps(c.get("official_agmarknet_names", []), ensure_ascii=False),
                        json.dumps(c.get("accepted_units", []), ensure_ascii=False),
                        c["price_unit"],
                        c.get("season", "Unknown"),
                        c["mapping_confidence"],
                        c["mapping_status"],
                        c["classification"],
                        c.get("provenance", ""),
                        c.get("evidence_note", ""),
                        now_iso,
                    ),
                )
        return len(crops)

    def upsert_discovery_queue(self, items: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for it in items:
                conn.execute(
                    """
                    INSERT INTO crop_discovery_queue (
                        raw_commodity_norm, raw_commodity, discovered_from, discovered_date,
                        sample_count, classification, suggested_crop_id, mapping_confidence,
                        resolution_status, evidence_note, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(raw_commodity_norm) DO UPDATE SET
                        raw_commodity = excluded.raw_commodity,
                        discovered_from = excluded.discovered_from,
                        sample_count = MAX(crop_discovery_queue.sample_count, excluded.sample_count),
                        classification = excluded.classification,
                        suggested_crop_id = COALESCE(excluded.suggested_crop_id, crop_discovery_queue.suggested_crop_id),
                        mapping_confidence = excluded.mapping_confidence,
                        resolution_status = excluded.resolution_status,
                        evidence_note = excluded.evidence_note,
                        updated_at = excluded.updated_at
                    """,
                    (
                        it["raw_commodity_norm"],
                        it["raw_commodity"],
                        it["discovered_from"],
                        it["discovered_date"],
                        int(it.get("sample_count") or 1),
                        it["classification"],
                        it.get("suggested_crop_id"),
                        it.get("mapping_confidence", "unverified"),
                        it["resolution_status"],
                        it.get("evidence_note", ""),
                        now_iso,
                    ),
                )
        return len(items)

    def record_geo_import_run(
        self,
        *,
        source_id: str,
        country_iso2: str = "",
        admin_level: str = "",
        status: str,
        rows_seen: int = 0,
        rows_inserted: int = 0,
        rows_updated: int = 0,
        rows_skipped: int = 0,
        checkpoint_cursor: int = 0,
        checksum_sha256: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO geo_import_runs (
                    source_id, country_iso2, admin_level, started_at, finished_at, status,
                    rows_seen, rows_inserted, rows_updated, rows_skipped, checkpoint_cursor,
                    checksum_sha256, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    country_iso2,
                    admin_level,
                    now_iso,
                    now_iso,
                    status,
                    rows_seen,
                    rows_inserted,
                    rows_updated,
                    rows_skipped,
                    checkpoint_cursor,
                    checksum_sha256,
                    error_message,
                ),
            )

    def query_countries(
        self,
        *,
        sovereignty_class: Optional[str] = None,
        verification_status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if sovereignty_class:
            clauses.append("sovereignty_class = ?")
            params.append(sovereignty_class)
        if verification_status:
            clauses.append("verification_status = ?")
            params.append(verification_status)
        if search:
            clauses.append("(LOWER(official_name) LIKE ? OR LOWER(common_name) LIKE ? OR LOWER(country_iso2) = ? OR LOWER(COALESCE(country_iso3,'')) = ?)")
            q = f"%{search.strip().lower()}%"
            s_exact = search.strip().lower()
            params.extend([q, q, s_exact, s_exact])
        where_sql = " AND ".join(clauses)
        order_sql = "country_iso2"
        order_params: List[Any] = []
        if search:
            order_sql = "CASE WHEN LOWER(country_iso2) = ? OR LOWER(COALESCE(country_iso3,'')) = ? THEN 0 ELSE 1 END, country_iso2"
            s_exact = search.strip().lower()
            order_params = [s_exact, s_exact]
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM world_countries WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM world_countries WHERE {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [*params, *order_params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["alt_names"] = json.loads(d.pop("alt_names_json", "[]"))
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

    def query_administrative_units(
        self,
        *,
        country_iso2: Optional[str] = None,
        level_order: Optional[int] = None,
        level_code: Optional[str] = None,
        parent_area_id: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        if level_order is not None:
            clauses.append("level_order = ?")
            params.append(int(level_order))
        if level_code:
            clauses.append("level_code = ?")
            params.append(level_code)
        if parent_area_id:
            clauses.append("parent_area_id = ?")
            params.append(parent_area_id)
        if search:
            clauses.append("(LOWER(official_name) LIKE ? OR LOWER(COALESCE(local_code,'')) = ?)")
            params.extend([f"%{search.strip().lower()}%", search.strip().lower()])
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM admin_areas WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM admin_areas WHERE {where_sql} ORDER BY country_iso2, level_order, official_name LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["alt_names"] = json.loads(d.pop("alt_names_json", "[]"))
            d["is_active"] = bool(d["is_active"])
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

    def query_electoral(
        self,
        *,
        country_iso2: Optional[str] = None,
        state_name: Optional[str] = None,
        constituency_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        if state_name:
            clauses.append("LOWER(state_name) LIKE ?")
            params.append(f"%{state_name.strip().lower()}%")
        if constituency_type:
            clauses.append("constituency_type = ?")
            params.append(constituency_type.lower())
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM electoral_constituencies WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM electoral_constituencies WHERE {where_sql} ORDER BY country_iso2, state_name, constituency_type, official_name LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return {"total": int(total), "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}

    def query_markets(
        self,
        *,
        country_iso2: Optional[str] = None,
        admin_level_1: Optional[str] = None,
        verification_status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        if admin_level_1:
            clauses.append("LOWER(admin_level_1) LIKE ?")
            params.append(f"%{admin_level_1.strip().lower()}%")
        if verification_status:
            clauses.append("verification_status = ?")
            params.append(verification_status)
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM agricultural_markets WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM agricultural_markets WHERE {where_sql} ORDER BY observation_count DESC, market_name LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["aliases"] = json.loads(d.pop("aliases_json", "[]"))
            d["is_seed"] = bool(d["is_seed"])
            d["agmarknet_verified"] = bool(d["agmarknet_verified"])
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

