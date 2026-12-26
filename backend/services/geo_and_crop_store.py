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
        conn.execute("PRAGMA busy_timeout = 15000;")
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

                CREATE TABLE IF NOT EXISTS boundary_geometries (
                    geom_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    adm_level TEXT NOT NULL,
                    area_id TEXT,
                    feature_name TEXT NOT NULL,
                    shape_id TEXT NOT NULL DEFAULT '',
                    geom_type TEXT NOT NULL,
                    crs TEXT NOT NULL DEFAULT 'EPSG:4326',
                    bbox_json TEXT NOT NULL,
                    centroid_lat REAL,
                    centroid_lng REAL,
                    vertex_count INTEGER NOT NULL DEFAULT 0,
                    ring_count INTEGER NOT NULL DEFAULT 0,
                    is_valid INTEGER NOT NULL DEFAULT 0,
                    validation_error TEXT,
                    geometry_format TEXT NOT NULL,
                    geometry_version TEXT NOT NULL DEFAULT '',
                    geojson_geometry TEXT NOT NULL,
                    checksum_sha256 TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (country_iso2) REFERENCES world_countries(country_iso2),
                    FOREIGN KEY (source_id) REFERENCES geo_sources(source_id)
                );

                CREATE INDEX IF NOT EXISTS idx_boundary_geoms_country_level
                    ON boundary_geometries(country_iso2, adm_level, is_valid);
                CREATE INDEX IF NOT EXISTS idx_boundary_geoms_area
                    ON boundary_geometries(area_id);

                CREATE TABLE IF NOT EXISTS agro_climatic_zones (
                    zone_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    zone_name TEXT NOT NULL,
                    authority TEXT NOT NULL,
                    states_json TEXT NOT NULL DEFAULT '[]',
                    has_geometry INTEGER NOT NULL DEFAULT 0,
                    geometry_status TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS weather_stations_geo (
                    station_id TEXT PRIMARY KEY,
                    country_iso2 TEXT NOT NULL,
                    station_name TEXT NOT NULL,
                    linked_market_id TEXT,
                    linked_area_id TEXT,
                    weather_provider TEXT NOT NULL,
                    lat REAL,
                    lng REAL,
                    coordinate_status TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS spatial_relationships (
                    rel_id TEXT PRIMARY KEY,
                    source_entity_type TEXT NOT NULL,
                    source_entity_id TEXT NOT NULL,
                    target_entity_type TEXT NOT NULL,
                    target_entity_id TEXT NOT NULL,
                    relationship_type TEXT NOT NULL,
                    method TEXT NOT NULL,
                    confidence TEXT NOT NULL,
                    geometry_verified INTEGER NOT NULL DEFAULT 0,
                    source_id TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_spatial_rel_src
                    ON spatial_relationships(source_entity_type, source_entity_id);
                CREATE INDEX IF NOT EXISTS idx_spatial_rel_tgt
                    ON spatial_relationships(target_entity_type, target_entity_id);

                CREATE TABLE IF NOT EXISTS country_coverage_stages (
                    country_iso2 TEXT PRIMARY KEY,
                    official_name TEXT NOT NULL,
                    sovereignty_class TEXT NOT NULL,
                    stage_registry_only INTEGER NOT NULL DEFAULT 1,
                    stage_source_discovered INTEGER NOT NULL DEFAULT 0,
                    stage_dataset_downloaded INTEGER NOT NULL DEFAULT 0,
                    stage_dataset_imported INTEGER NOT NULL DEFAULT 0,
                    stage_geometry_validated INTEGER NOT NULL DEFAULT 0,
                    stage_admin_hierarchy_validated INTEGER NOT NULL DEFAULT 0,
                    stage_settlements_imported INTEGER NOT NULL DEFAULT 0,
                    stage_spatially_linked INTEGER NOT NULL DEFAULT 0,
                    highest_stage TEXT NOT NULL,
                    adm0_polygons INTEGER NOT NULL DEFAULT 0,
                    adm1_polygons INTEGER NOT NULL DEFAULT 0,
                    adm2_polygons INTEGER NOT NULL DEFAULT 0,
                    admin_units_count INTEGER NOT NULL DEFAULT 0,
                    settlement_units_count INTEGER NOT NULL DEFAULT 0,
                    spatial_links_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (country_iso2) REFERENCES world_countries(country_iso2)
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
        boundary_available: Optional[bool] = None,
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
        if boundary_available is True:
            clauses.append("EXISTS (SELECT 1 FROM boundary_geometries bg WHERE bg.area_id = admin_areas.area_id AND bg.is_valid = 1)")
        elif boundary_available is False:
            clauses.append("NOT EXISTS (SELECT 1 FROM boundary_geometries bg WHERE bg.area_id = admin_areas.area_id AND bg.is_valid = 1)")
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
        admin_level_2: Optional[str] = None,
        admin_area_id: Optional[str] = None,
        crop_id: Optional[str] = None,
        has_coordinates: Optional[bool] = None,
        verification_status: Optional[str] = None,
        search: Optional[str] = None,
        bbox: Optional[Tuple[float, float, float, float]] = None,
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
        if admin_level_2:
            clauses.append("LOWER(admin_level_2) LIKE ?")
            params.append(f"%{admin_level_2.strip().lower()}%")
        if admin_area_id:
            clauses.append("admin_area_id = ?")
            params.append(admin_area_id)
        if has_coordinates is True:
            clauses.append("lat IS NOT NULL AND lng IS NOT NULL")
        elif has_coordinates is False:
            clauses.append("(lat IS NULL OR lng IS NULL)")
        if verification_status:
            clauses.append("verification_status = ?")
            params.append(verification_status)
        if search:
            clauses.append("(LOWER(market_name) LIKE ? OR LOWER(admin_level_2) LIKE ? OR LOWER(admin_level_1) LIKE ?)")
            q = f"%{search.strip().lower()}%"
            params.extend([q, q, q])
        if bbox is not None:
            min_lng, min_lat, max_lng, max_lat = bbox
            clauses.append("lat IS NOT NULL AND lng IS NOT NULL AND lng >= ? AND lng <= ? AND lat >= ? AND lat <= ?")
            params.extend([min_lng, max_lng, min_lat, max_lat])
        if crop_id:
            clauses.append(
                """
                EXISTS (
                    SELECT 1 FROM market_observations mo
                    WHERE mo.verification_status = 'verified_official'
                      AND (mo.canonical_crop_id = ? OR LOWER(mo.commodity) = LOWER(?))
                      AND (
                          mo.canonical_market_id = agricultural_markets.market_id
                          OR (
                              LOWER(mo.state) = LOWER(agricultural_markets.admin_level_1)
                              AND LOWER(mo.district) = LOWER(agricultural_markets.admin_level_2)
                              AND LOWER(mo.market) = LOWER(agricultural_markets.market_name)
                          )
                      )
                )
                """
            )
            params.extend([crop_id.strip().lower(), crop_id.strip()])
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

    def query_admin_level_summary(self, *, country_iso2: str) -> dict:
        iso2 = country_iso2.strip().upper()
        with self._connect() as conn:
            defs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM admin_level_definitions WHERE country_iso2 = ? ORDER BY level_order",
                    (iso2,),
                ).fetchall()
            ]
            actuals = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT a.level_order, a.level_code, COUNT(*) AS unit_count,
                           SUM(CASE WHEN EXISTS (
                               SELECT 1 FROM boundary_geometries bg
                               WHERE bg.area_id = a.area_id AND bg.is_valid = 1
                           ) THEN 1 ELSE 0 END) AS with_boundary_count
                    FROM admin_areas a
                    WHERE a.country_iso2 = ?
                    GROUP BY a.level_order, a.level_code
                    ORDER BY a.level_order, unit_count DESC
                    """,
                    (iso2,),
                ).fetchall()
            ]
            poly_levels = {
                str(r[0]): int(r[1])
                for r in conn.execute(
                    "SELECT adm_level, COUNT(*) FROM boundary_geometries WHERE country_iso2 = ? AND is_valid = 1 GROUP BY 1",
                    (iso2,),
                ).fetchall()
            }
        return {
            "country_iso2": iso2,
            "defined_schema_levels": defs,
            "available_admin_levels": actuals,
            "boundary_polygon_counts": poly_levels,
        }

    def query_area_relationships(self, *, area_id: str) -> dict:
        with self._connect() as conn:
            parent_links = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT r.relationship_type, r.parent_area_id, a.official_name AS parent_name,
                           a.level_code AS parent_level_code, a.local_code AS parent_local_code, r.verification_status
                    FROM admin_area_relationships r
                    JOIN admin_areas a ON a.area_id = r.parent_area_id
                    WHERE r.child_area_id = ?
                    ORDER BY r.relationship_type, a.official_name
                    """,
                    (area_id,),
                ).fetchall()
            ]
            child_links = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT r.relationship_type, r.child_area_id, a.official_name AS child_name,
                           a.level_code AS child_level_code, a.local_code AS child_local_code, r.verification_status
                    FROM admin_area_relationships r
                    JOIN admin_areas a ON a.area_id = r.child_area_id
                    WHERE r.parent_area_id = ?
                    ORDER BY r.relationship_type, a.official_name
                    LIMIT 200
                    """,
                    (area_id,),
                ).fetchall()
            ]
        return {"area_id": area_id, "parent_relationships": parent_links, "child_relationships": child_links}

    def upsert_boundary_geometries_batch(
        self,
        geometries: Sequence[dict],
        *,
        batch_size: int = 250,
    ) -> dict:
        """Store validated polygon/multipolygon boundaries strictly separated from admin metadata."""
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        area_updates: List[Tuple[str, Optional[float], Optional[float], str]] = []

        with self._write_lock, self._connect() as conn:
            for start in range(0, len(geometries), batch_size):
                chunk = geometries[start : start + batch_size]
                for g in chunk:
                    exists = conn.execute(
                        "SELECT 1 FROM boundary_geometries WHERE geom_id = ?",
                        (g["geom_id"],),
                    ).fetchone()
                    conn.execute(
                        """
                        INSERT INTO boundary_geometries (
                            geom_id, country_iso2, adm_level, area_id, feature_name, shape_id,
                            geom_type, crs, bbox_json, centroid_lat, centroid_lng,
                            vertex_count, ring_count, is_valid, validation_error,
                            geometry_format, geometry_version, geojson_geometry,
                            checksum_sha256, source_id, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(geom_id) DO UPDATE SET
                            country_iso2 = excluded.country_iso2,
                            adm_level = excluded.adm_level,
                            area_id = COALESCE(excluded.area_id, boundary_geometries.area_id),
                            feature_name = excluded.feature_name,
                            shape_id = excluded.shape_id,
                            geom_type = excluded.geom_type,
                            crs = excluded.crs,
                            bbox_json = excluded.bbox_json,
                            centroid_lat = excluded.centroid_lat,
                            centroid_lng = excluded.centroid_lng,
                            vertex_count = excluded.vertex_count,
                            ring_count = excluded.ring_count,
                            is_valid = excluded.is_valid,
                            validation_error = excluded.validation_error,
                            geometry_format = excluded.geometry_format,
                            geometry_version = excluded.geometry_version,
                            geojson_geometry = excluded.geojson_geometry,
                            checksum_sha256 = excluded.checksum_sha256,
                            source_id = excluded.source_id,
                            updated_at = excluded.updated_at
                        """,
                        (
                            g["geom_id"],
                            g["country_iso2"],
                            g["adm_level"],
                            g.get("area_id"),
                            g["feature_name"],
                            g.get("shape_id", ""),
                            g["geom_type"],
                            g.get("crs", "EPSG:4326"),
                            json.dumps(g["bbox"]),
                            g.get("centroid_lat"),
                            g.get("centroid_lng"),
                            int(g.get("vertex_count") or 0),
                            int(g.get("ring_count") or 0),
                            1 if g.get("is_valid") else 0,
                            g.get("validation_error"),
                            g["geometry_format"],
                            g.get("geometry_version", ""),
                            g["geojson_geometry"]
                            if isinstance(g["geojson_geometry"], str)
                            else json.dumps(g["geojson_geometry"], separators=(",", ":")),
                            g["checksum_sha256"],
                            g["source_id"],
                            now_iso,
                        ),
                    )
                    if g.get("area_id") and g.get("is_valid"):
                        area_updates.append(
                            (
                                g["geom_id"],
                                g.get("centroid_lat"),
                                g.get("centroid_lng"),
                                g["area_id"],
                            )
                        )
                    if exists:
                        updated += 1
                    else:
                        inserted += 1

            for geom_id, clat, clng, area_id in area_updates:
                conn.execute(
                    """
                    UPDATE admin_areas
                    SET geometry_ref_id = ?,
                        centroid_lat = COALESCE(centroid_lat, ?),
                        centroid_lng = COALESCE(centroid_lng, ?)
                    WHERE area_id = ?
                    """,
                    (geom_id, clat, clng, area_id),
                )
        return {"inserted": inserted, "updated": updated, "total": len(geometries)}

    def upsert_agro_climatic_zones(self, zones: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for z in zones:
                conn.execute(
                    """
                    INSERT INTO agro_climatic_zones (
                        zone_id, country_iso2, zone_name, authority, states_json,
                        has_geometry, geometry_status, source_id, verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(zone_id) DO UPDATE SET
                        zone_name = excluded.zone_name,
                        authority = excluded.authority,
                        states_json = excluded.states_json,
                        has_geometry = excluded.has_geometry,
                        geometry_status = excluded.geometry_status,
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        z["zone_id"],
                        z["country_iso2"],
                        z["zone_name"],
                        z["authority"],
                        json.dumps(z.get("states", []), ensure_ascii=False),
                        1 if z.get("has_geometry") else 0,
                        z.get("geometry_status", "GEOMETRY_UNAVAILABLE"),
                        z["source_id"],
                        z["verification_status"],
                        now_iso,
                    ),
                )
        return len(zones)

    def upsert_weather_stations_geo(self, stations: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for s in stations:
                conn.execute(
                    """
                    INSERT INTO weather_stations_geo (
                        station_id, country_iso2, station_name, linked_market_id, linked_area_id,
                        weather_provider, lat, lng, coordinate_status, source_id,
                        verification_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(station_id) DO UPDATE SET
                        station_name = excluded.station_name,
                        linked_market_id = excluded.linked_market_id,
                        linked_area_id = excluded.linked_area_id,
                        weather_provider = excluded.weather_provider,
                        lat = excluded.lat,
                        lng = excluded.lng,
                        coordinate_status = excluded.coordinate_status,
                        source_id = excluded.source_id,
                        verification_status = excluded.verification_status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        s["station_id"],
                        s["country_iso2"],
                        s["station_name"],
                        s.get("linked_market_id"),
                        s.get("linked_area_id"),
                        s["weather_provider"],
                        s.get("lat"),
                        s.get("lng"),
                        s["coordinate_status"],
                        s["source_id"],
                        s["verification_status"],
                        now_iso,
                    ),
                )
        return len(stations)

    def upsert_spatial_relationships_batch(
        self,
        relationships: Sequence[dict],
        *,
        batch_size: int = 1000,
    ) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        with self._write_lock, self._connect() as conn:
            for start in range(0, len(relationships), batch_size):
                chunk = relationships[start : start + batch_size]
                for rel in chunk:
                    exists = conn.execute(
                        "SELECT 1 FROM spatial_relationships WHERE rel_id = ?",
                        (rel["rel_id"],),
                    ).fetchone()
                    conn.execute(
                        """
                        INSERT INTO spatial_relationships (
                            rel_id, source_entity_type, source_entity_id, target_entity_type,
                            target_entity_id, relationship_type, method, confidence,
                            geometry_verified, source_id, verification_status, notes, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(rel_id) DO UPDATE SET
                            source_entity_type = excluded.source_entity_type,
                            source_entity_id = excluded.source_entity_id,
                            target_entity_type = excluded.target_entity_type,
                            target_entity_id = excluded.target_entity_id,
                            relationship_type = excluded.relationship_type,
                            method = excluded.method,
                            confidence = excluded.confidence,
                            geometry_verified = excluded.geometry_verified,
                            source_id = excluded.source_id,
                            verification_status = excluded.verification_status,
                            notes = excluded.notes,
                            updated_at = excluded.updated_at
                        """,
                        (
                            rel["rel_id"],
                            rel["source_entity_type"],
                            rel["source_entity_id"],
                            rel["target_entity_type"],
                            rel["target_entity_id"],
                            rel["relationship_type"],
                            rel["method"],
                            rel["confidence"],
                            1 if rel.get("geometry_verified") else 0,
                            rel["source_id"],
                            rel["verification_status"],
                            rel.get("notes", ""),
                            now_iso,
                        ),
                    )
                    if exists:
                        updated += 1
                    else:
                        inserted += 1
        return {"inserted": inserted, "updated": updated, "total": len(relationships)}

    def upsert_country_coverage_stages_batch(self, rows: Sequence[dict]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for r in rows:
                conn.execute(
                    """
                    INSERT INTO country_coverage_stages (
                        country_iso2, official_name, sovereignty_class,
                        stage_registry_only, stage_source_discovered, stage_dataset_downloaded,
                        stage_dataset_imported, stage_geometry_validated,
                        stage_admin_hierarchy_validated, stage_settlements_imported,
                        stage_spatially_linked, highest_stage,
                        adm0_polygons, adm1_polygons, adm2_polygons,
                        admin_units_count, settlement_units_count, spatial_links_count, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(country_iso2) DO UPDATE SET
                        official_name = excluded.official_name,
                        sovereignty_class = excluded.sovereignty_class,
                        stage_registry_only = excluded.stage_registry_only,
                        stage_source_discovered = excluded.stage_source_discovered,
                        stage_dataset_downloaded = excluded.stage_dataset_downloaded,
                        stage_dataset_imported = excluded.stage_dataset_imported,
                        stage_geometry_validated = excluded.stage_geometry_validated,
                        stage_admin_hierarchy_validated = excluded.stage_admin_hierarchy_validated,
                        stage_settlements_imported = excluded.stage_settlements_imported,
                        stage_spatially_linked = excluded.stage_spatially_linked,
                        highest_stage = excluded.highest_stage,
                        adm0_polygons = excluded.adm0_polygons,
                        adm1_polygons = excluded.adm1_polygons,
                        adm2_polygons = excluded.adm2_polygons,
                        admin_units_count = excluded.admin_units_count,
                        settlement_units_count = excluded.settlement_units_count,
                        spatial_links_count = excluded.spatial_links_count,
                        updated_at = excluded.updated_at
                    """,
                    (
                        r["country_iso2"],
                        r["official_name"],
                        r["sovereignty_class"],
                        1 if r.get("REGISTRY_ONLY", True) else 0,
                        1 if r.get("SOURCE_DISCOVERED") else 0,
                        1 if r.get("DATASET_DOWNLOADED") else 0,
                        1 if r.get("DATASET_IMPORTED") else 0,
                        1 if r.get("GEOMETRY_VALIDATED") else 0,
                        1 if r.get("ADMIN_HIERARCHY_VALIDATED") else 0,
                        1 if r.get("SETTLEMENTS_IMPORTED") else 0,
                        1 if r.get("SPATIALLY_LINKED") else 0,
                        r["highest_stage"],
                        int(r.get("adm0_polygons") or 0),
                        int(r.get("adm1_polygons") or 0),
                        int(r.get("adm2_polygons") or 0),
                        int(r.get("admin_units_count") or 0),
                        int(r.get("settlement_units_count") or 0),
                        int(r.get("spatial_links_count") or 0),
                        now_iso,
                    ),
                )
        return len(rows)

    def query_boundaries(
        self,
        *,
        country_iso2: Optional[str] = None,
        adm_level: Optional[str] = None,
        area_id: Optional[str] = None,
        geom_id: Optional[str] = None,
        search: Optional[str] = None,
        bbox: Optional[Tuple[float, float, float, float]] = None,
        valid_only: bool = True,
        include_geometry: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        if adm_level:
            clauses.append("adm_level = ?")
            params.append(adm_level.upper())
        if area_id:
            clauses.append("area_id = ?")
            params.append(area_id)
        if geom_id:
            clauses.append("geom_id = ?")
            params.append(geom_id)
        if search:
            clauses.append("LOWER(feature_name) LIKE ?")
            params.append(f"%{search.strip().lower()}%")
        if bbox is not None:
            min_lng, min_lat, max_lng, max_lat = bbox
            clauses.append(
                "centroid_lng IS NOT NULL AND centroid_lat IS NOT NULL "
                "AND centroid_lng >= ? AND centroid_lng <= ? AND centroid_lat >= ? AND centroid_lat <= ?"
            )
            params.extend([min_lng, max_lng, min_lat, max_lat])
        if valid_only:
            clauses.append("is_valid = 1")
        where_sql = " AND ".join(clauses)
        cols = (
            "*"
            if include_geometry
            else "geom_id, country_iso2, adm_level, area_id, feature_name, shape_id, "
            "geom_type, crs, bbox_json, centroid_lat, centroid_lng, vertex_count, "
            "ring_count, is_valid, validation_error, geometry_format, geometry_version, "
            "checksum_sha256, source_id, updated_at"
        )
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM boundary_geometries WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT {cols} FROM boundary_geometries WHERE {where_sql} ORDER BY country_iso2, adm_level, feature_name LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["bbox"] = json.loads(d.pop("bbox_json", "[]"))
            d["is_valid"] = bool(d["is_valid"])
            if include_geometry and "geojson_geometry" in d:
                d["geometry"] = json.loads(d.pop("geojson_geometry"))
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "include_geometry": include_geometry, "items": items}

    def query_coverage_stages(
        self,
        *,
        highest_stage: Optional[str] = None,
        country_iso2: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if highest_stage:
            clauses.append("highest_stage = ?")
            params.append(highest_stage.upper())
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM country_coverage_stages WHERE {where_sql}", params).fetchone()[0]
            summary_rows = conn.execute(
                "SELECT highest_stage, COUNT(*) FROM country_coverage_stages GROUP BY 1"
            ).fetchall()
            rows = conn.execute(
                f"SELECT * FROM country_coverage_stages WHERE {where_sql} ORDER BY country_iso2 LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["stages"] = {
                "REGISTRY_ONLY": bool(d.pop("stage_registry_only")),
                "SOURCE_DISCOVERED": bool(d.pop("stage_source_discovered")),
                "DATASET_DOWNLOADED": bool(d.pop("stage_dataset_downloaded")),
                "DATASET_IMPORTED": bool(d.pop("stage_dataset_imported")),
                "GEOMETRY_VALIDATED": bool(d.pop("stage_geometry_validated")),
                "ADMIN_HIERARCHY_VALIDATED": bool(d.pop("stage_admin_hierarchy_validated")),
                "SETTLEMENTS_IMPORTED": bool(d.pop("stage_settlements_imported")),
                "SPATIALLY_LINKED": bool(d.pop("stage_spatially_linked")),
            }
            items.append(d)
        return {
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "stage_distribution": {str(r[0]): int(r[1]) for r in summary_rows},
            "items": items,
        }

    def query_spatial_relationships(
        self,
        *,
        source_entity_type: Optional[str] = None,
        source_entity_id: Optional[str] = None,
        target_entity_type: Optional[str] = None,
        relationship_type: Optional[str] = None,
        geometry_verified: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if source_entity_type:
            clauses.append("source_entity_type = ?")
            params.append(source_entity_type)
        if source_entity_id:
            clauses.append("source_entity_id = ?")
            params.append(source_entity_id)
        if target_entity_type:
            clauses.append("target_entity_type = ?")
            params.append(target_entity_type)
        if relationship_type:
            clauses.append("relationship_type = ?")
            params.append(relationship_type)
        if geometry_verified is not None:
            clauses.append("geometry_verified = ?")
            params.append(1 if geometry_verified else 0)
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM spatial_relationships WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM spatial_relationships WHERE {where_sql} ORDER BY relationship_type, source_entity_id LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["geometry_verified"] = bool(d["geometry_verified"])
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

