"""Deterministic, lightweight synthetic SQLite fixture for clean CI environments.

Used ONLY when the local gitignored curated `backend/data/agropulse_market.db` is absent
(e.g., GitHub Actions ubuntu-latest runners). Never mutates production databases and never
fabricates 12,427 production rows.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.market_repository import MarketRepository


def has_curated_market_db(db_path: Path | None = None, *, min_observations: int = 1000) -> bool:
    """Return True only when the real curated market SQLite DB is present (not an empty auto-created DB)."""
    target = Path(db_path) if db_path is not None else (BACKEND_DIR / "data" / "agropulse_market.db")
    if not target.exists() or not target.is_file():
        return False
    try:
        conn = sqlite3.connect(f"file:{target.resolve().as_posix()}?mode=ro", uri=True, timeout=5.0)
        try:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='market_observations'"
            ).fetchone()
            if not row:
                return False
            count = int(conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0])
            return count >= min_observations
        finally:
            conn.close()
    except Exception:
        return False


def seed_ci_market_db(db_path: Path) -> dict[str, int]:
    """Create canonical market schema + compact synthetic fixture rows in `db_path` (DELETE journal mode)."""
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()

    # Initialize canonical MarketRepository schema (market_observations, etc.)
    MarketRepository(db_path=target)

    conn = sqlite3.connect(str(target), timeout=15.0)
    try:
        conn.execute("PRAGMA journal_mode = DELETE;")
        conn.executescript(
            """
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
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS weather_daily_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                market_id TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                observation_date TEXT NOT NULL,
                parameter_name TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT NOT NULL,
                coordinate_provenance TEXT NOT NULL,
                payload_id INTEGER,
                payload_sha256 TEXT NOT NULL,
                fetch_timestamp TEXT NOT NULL,
                source_url TEXT NOT NULL,
                validation_status TEXT NOT NULL,
                measurement_type TEXT NOT NULL DEFAULT 'GRIDDED_SATELLITE_AND_REANALYSIS_MODEL',
                data_representation TEXT NOT NULL DEFAULT 'Gridded satellite and reanalysis model agroclimatology interpolated at market coordinates (not a physical mandi ground weather station)',
                observation_method TEXT NOT NULL DEFAULT 'NASA POWER Daily Point API (AG Community gridded agroclimatology)',
                is_direct_station_measurement INTEGER NOT NULL DEFAULT 0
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
                updated_at TEXT NOT NULL
            );
            """
        )

        # Deterministic synthetic markets covering IN (Telangana, Gujarat, Karnataka, MP), US, FR
        # Includes exact Bhuvan matches (Zaheerabad/MEDAK, Tanduru/RANGAREDDY, Vaghai/DANGS),
        # ambiguous twin (Babra + Babra APMC in Amreli), duplicate normalized names,
        # and a state-only admin link (IN_LGD_ST_29) for quality-issue reporting.
        markets = [
            (
                "india_telangana_nizamabad_nizamabad-turmeric-yard",
                "IN", "IN_LGD_DT_516", "Telangana", "Nizamabad", "Nizamabad Turmeric Yard",
                "apmc_mandi", '["Nizamabad Turmeric Yard", "Nizamabad APMC"]',
                18.6725, 78.0941, "district_centroid", 1, 1, 3,
                "ci_synthetic_fixture", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "india_telangana_warangal_enumamula-grain-market",
                "IN", "IN_LGD_DT_522", "Telangana", "Warangal", "Enumamula Grain Market",
                "apmc_mandi", '["Enumamula"]',
                17.9689, 79.5941, "district_centroid", 1, 1, 0,
                "ci_synthetic_fixture", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
                "IN", "IN_LGD_DT_396", "Madhya Pradesh", "Bhopal", "Karond Krishi Upaj Mandi",
                "apmc_mandi", '["Karond Krishi Upaj Mandi", "karond"]',
                23.2599, 77.4126, "district_centroid", 1, 1, 0,
                "ci_synthetic_fixture", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_telangana_medak_zaheerabad",
                "IN", "IN_LGD_DT_512", "Telangana", "Medak", "Zaheerabad",
                "apmc_mandi", '["Zaheerabad"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_telangana_rangareddy_tanduru",
                "IN", "IN_LGD_DT_518", "Telangana", "Rangareddy", "Tanduru",
                "apmc_mandi", '["Tanduru"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_gujarat_dangs_vaghai",
                "IN", "IN_LGD_DT_445", "Gujarat", "Dangs", "Vaghai",
                "apmc_mandi", '["Vaghai"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_gujarat_amreli_babra",
                "IN", "IN_LGD_DT_439", "Gujarat", "Amreli", "Babra",
                "apmc_mandi", '["Babra"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_gujarat_amreli_babra_apmc",
                "IN", "IN_LGD_DT_439", "Gujarat", "Amreli", "Babra APMC",
                "apmc_mandi", '["Babra APMC"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "india_karnataka_bengaluru_yeshwanthpur-apmc",
                "IN", "IN_LGD_ST_29", "Karnataka", "Bengaluru", "Yeshwanthpur APMC",
                "apmc_mandi", '["Yeshwanthpur APMC"]',
                None, None, "none", 0, 1, 0,
                "ci_synthetic_fixture", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_assam_tinsukia_tinsukia_market",
                "IN", "IN_LGD_DT_310", "Assam", "Tinsukia", "Tinsukia Market",
                "apmc_mandi", '["Tinsukia Market"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "IN_AGMARKNET_gujarat_amreli_dhari",
                "IN", "IN_LGD_DT_439", "Gujarat", "Amreli", "Dhari",
                "apmc_mandi", '["Dhari"]',
                None, None, "none", 0, 1, 0,
                "data_gov_in_agmarknet", "VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "united-states_california_fresno_fresno-produce-market",
                "US", None, "California", "Fresno", "Fresno Produce Market",
                "wholesale_hub", '["Fresno Produce Market"]',
                36.7378, -119.7871, "district_centroid", 1, 0, 0,
                "ci_synthetic_fixture", "PARTIALLY_VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
            (
                "france_ile-de-france_paris_rungis-international-market",
                "FR", None, "Ile-de-France", "Paris", "Rungis International Market",
                "wholesale_hub", '["Rungis International Market"]',
                48.8566, 2.3522, "district_centroid", 1, 0, 0,
                "ci_synthetic_fixture", "PARTIALLY_VERIFIED", "2026-12-18T00:00:00+00:00",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO agricultural_markets (
                market_id, country_iso2, admin_area_id, admin_level_1, admin_level_2,
                market_name, market_type, aliases_json, lat, lng, coordinate_granularity,
                is_seed, agmarknet_verified, observation_count, source_id, verification_status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            markets,
        )

        # Deterministic AGMARKNET-schema observations (Turmeric Finger/Local + Wheat Dara/FAQ)
        observations = [
            (
                "2026-12-10", "Telangana", "Nizamabad", "Nizamabad APMC", "Turmeric", "Finger", "Local",
                "turmeric", "india_telangana_nizamabad_nizamabad-turmeric-yard",
                10406.0, 18560.0, 17000.0, "INR/quintal",
                "ci_fixture_agmarknet", "data.gov.in AGMARKNET CI Fixture",
                "2026-12-12T07:48:20+00:00", "verified_official", None,
            ),
            (
                "2026-12-14", "Telangana", "Nizamabad", "Nizamabad APMC", "Turmeric", "Finger", "Local",
                "turmeric", "india_telangana_nizamabad_nizamabad-turmeric-yard",
                10500.0, 18600.0, 17150.0, "INR/quintal",
                "ci_fixture_agmarknet", "data.gov.in AGMARKNET CI Fixture",
                "2026-12-15T07:48:20+00:00", "verified_official", None,
            ),
            (
                "2026-12-18", "Telangana", "Nizamabad", "Nizamabad", "Turmeric", "Finger", "Local",
                "turmeric", "india_telangana_nizamabad_nizamabad-turmeric-yard",
                10600.0, 18750.0, 17200.0, "INR/quintal",
                "ci_fixture_agmarknet", "data.gov.in AGMARKNET CI Fixture",
                "2026-12-18T07:48:20+00:00", "verified_official", None,
            ),
            (
                "2026-12-18", "Madhya Pradesh", "Bhopal", "Karond Krishi Upaj Mandi", "Wheat", "Dara", "FAQ",
                "wheat", "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
                2380.0, 2520.0, 2450.0, "INR/quintal",
                "ci_fixture_agmarknet", "data.gov.in AGMARKNET CI Fixture",
                "2026-12-18T07:48:20+00:00", "verified_official", None,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO market_observations (
                arrival_date, state, district, market, commodity, variety, grade,
                canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                price_unit, source_dataset_id, source_name, ingested_at, verification_status, raw_payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            observations,
        )

        # 3 deterministic NASA POWER gridded weather rows for Bhopal Karond anchor
        weather_rows = [
            (
                "climate_nasa_power_agroclimatology",
                "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
                23.2599, 77.4126, "2026-11-15", "T2M", 22.11, "C",
                "district_centroid|country=IN|lat=23.2599,lng=77.4126",
                "0" * 64, "2026-12-13T17:36:46+00:00",
                "https://power.larc.nasa.gov/api/temporal/daily/point", "VALIDATED",
            ),
            (
                "climate_nasa_power_agroclimatology",
                "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
                23.2599, 77.4126, "2026-11-16", "T2M", 22.05, "C",
                "district_centroid|country=IN|lat=23.2599,lng=77.4126",
                "0" * 64, "2026-12-13T17:36:46+00:00",
                "https://power.larc.nasa.gov/api/temporal/daily/point", "VALIDATED",
            ),
            (
                "climate_nasa_power_agroclimatology",
                "india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi",
                23.2599, 77.4126, "2026-11-17", "PRECTOTCORR", 0.0, "mm/day",
                "district_centroid|country=IN|lat=23.2599,lng=77.4126",
                "0" * 64, "2026-12-13T17:36:46+00:00",
                "https://power.larc.nasa.gov/api/temporal/daily/point", "VALIDATED",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO weather_daily_observations (
                source_id, market_id, latitude, longitude, observation_date,
                parameter_name, value, unit, coordinate_provenance, payload_sha256,
                fetch_timestamp, source_url, validation_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            weather_rows,
        )
        # Minimal India ADM0 bounding polygon so out-of-country coordinates (e.g., London) trigger CONFLICT_HOLD
        conn.execute(
            """
            INSERT INTO boundary_geometries (
                geom_id, country_iso2, adm_level, area_id, feature_name, shape_id,
                geom_type, crs, bbox_json, centroid_lat, centroid_lng,
                vertex_count, ring_count, is_valid, validation_error,
                geometry_format, geometry_version, geojson_geometry, checksum_sha256,
                source_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ci_geom_in_adm0", "IN", "ADM0", "IN_ADM0", "India (CI BBox)", "IN",
                "Polygon", "EPSG:4326", "[68.0, 6.0, 98.0, 38.0]", 22.0, 83.0,
                5, 1, 1, None,
                "geojson", "ci-v1",
                '{"type":"Polygon","coordinates":[[[68.0,6.0],[98.0,6.0],[98.0,38.0],[68.0,38.0],[68.0,6.0]]]}',
                "0" * 64, "ci_synthetic_fixture", "2026-12-18T00:00:00+00:00",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "agricultural_markets": len(markets),
        "market_observations": len(observations),
        "weather_daily_observations": len(weather_rows),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m tests.ci_market_fixture <output_db_path>")
    out = seed_ci_market_db(Path(sys.argv[1]))
    print("CI_MARKET_FIXTURE_READY", out)
