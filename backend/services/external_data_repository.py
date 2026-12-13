from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Sequence

from services.market_repository import get_market_db_path


class ExternalDataRepository:
    """
    Isolated SQLite repository for Phase 3D.2 verified external data sources:
    - international_commodity_benchmarks (EC Agri-Food Cereal & World Bank Pink Sheet)
    - weather_daily_observations (NASA POWER Daily Agroclimatology for verified coords only)
    - raw_ingestion_payloads (SHA256 reproducibility & credential-free HTTP provenance)
    - external_rejected_records & source_watermarks

    Strictly separated from Indian AGMARKNET `market_observations`. Never modifies
    existing AGMARKNET observations, crop registry definitions, or `.joblib` models.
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
                CREATE TABLE IF NOT EXISTS raw_ingestion_payloads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    request_signature TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    http_status INTEGER NOT NULL,
                    fetched_at TEXT NOT NULL,
                    content_type TEXT NOT NULL DEFAULT '',
                    raw_payload TEXT NOT NULL,
                    import_run_id INTEGER,
                    validation_result TEXT NOT NULL,
                    UNIQUE(source_id, request_signature, payload_sha256)
                );

                CREATE INDEX IF NOT EXISTS idx_raw_payloads_source_time
                    ON raw_ingestion_payloads (source_id, fetched_at DESC);

                CREATE TABLE IF NOT EXISTS international_commodity_benchmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    series_code TEXT NOT NULL,
                    original_product_name TEXT NOT NULL,
                    canonical_crop_id TEXT,
                    mapping_status TEXT NOT NULL,
                    unmapped_reason TEXT,
                    country_code TEXT NOT NULL DEFAULT 'GLOBAL',
                    market_name TEXT NOT NULL DEFAULT '',
                    observation_start_date TEXT NOT NULL,
                    observation_end_date TEXT NOT NULL,
                    reference_period TEXT NOT NULL,
                    price_value REAL NOT NULL CHECK (price_value >= 0),
                    currency TEXT NOT NULL,
                    measurement_unit TEXT NOT NULL,
                    price_stage TEXT NOT NULL DEFAULT '',
                    benchmark_type TEXT NOT NULL,
                    data_classification TEXT NOT NULL,
                    payload_id INTEGER,
                    payload_sha256 TEXT NOT NULL,
                    fetch_timestamp TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    validation_status TEXT NOT NULL,
                    UNIQUE(
                        source_id,
                        series_code,
                        country_code,
                        market_name,
                        observation_start_date,
                        observation_end_date,
                        price_stage
                    ),
                    FOREIGN KEY (payload_id) REFERENCES raw_ingestion_payloads(id)
                );

                CREATE INDEX IF NOT EXISTS idx_intl_bench_source_date
                    ON international_commodity_benchmarks (source_id, observation_start_date DESC);
                CREATE INDEX IF NOT EXISTS idx_intl_bench_crop_date
                    ON international_commodity_benchmarks (canonical_crop_id, observation_start_date DESC);
                CREATE INDEX IF NOT EXISTS idx_intl_bench_country
                    ON international_commodity_benchmarks (country_code, benchmark_type);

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
                    UNIQUE(source_id, market_id, observation_date, parameter_name),
                    FOREIGN KEY (payload_id) REFERENCES raw_ingestion_payloads(id)
                );

                CREATE INDEX IF NOT EXISTS idx_weather_daily_market_date
                    ON weather_daily_observations (market_id, observation_date DESC);
                CREATE INDEX IF NOT EXISTS idx_weather_daily_param_date
                    ON weather_daily_observations (parameter_name, observation_date DESC);

                CREATE TABLE IF NOT EXISTS external_rejected_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    record_identifier TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    raw_record_json TEXT NOT NULL,
                    import_run_id INTEGER,
                    rejected_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_ext_rejected_source
                    ON external_rejected_records (source_id, rejected_at DESC);

                CREATE TABLE IF NOT EXISTS source_watermarks (
                    source_id TEXT NOT NULL,
                    partition_key TEXT NOT NULL,
                    last_completed_date TEXT,
                    last_run_id INTEGER,
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (source_id, partition_key)
                );
                """
            )

    def start_import_run(
        self,
        *,
        source_id: str,
        source_name: str,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        ordering_mode: str = "",
    ) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, status,
                    date_from, date_to, ordering_mode
                ) VALUES (?, ?, ?, 'running', ?, ?, ?)
                """,
                (source_id, source_name, now_iso, date_from, date_to, ordering_mode),
            )
            return int(cur.lastrowid)

    def finish_import_run(
        self,
        *,
        run_id: int,
        status: str,
        fetched_count: int = 0,
        accepted_count: int = 0,
        inserted_count: int = 0,
        rejected_count: int = 0,
        duplicate_count: int = 0,
        error_message: Optional[str] = None,
        summary_meta: Optional[dict] = None,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE ingestion_runs
                SET finished_at = ?, status = ?, fetched_count = ?, accepted_count = ?,
                    inserted_count = ?, rejected_count = ?, duplicate_count = ?,
                    error_message = ?, date_completeness_json = ?
                WHERE id = ?
                """,
                (
                    now_iso,
                    status,
                    int(fetched_count),
                    int(accepted_count),
                    int(inserted_count),
                    int(rejected_count),
                    int(duplicate_count),
                    error_message,
                    json.dumps(summary_meta) if summary_meta is not None else None,
                    int(run_id),
                ),
            )

    def record_raw_payload(
        self,
        *,
        source_id: str,
        request_signature: str,
        payload_sha256: str,
        http_status: int,
        content_type: str,
        raw_payload: str,
        import_run_id: Optional[int],
        validation_result: str,
    ) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id FROM raw_ingestion_payloads
                WHERE source_id = ? AND request_signature = ? AND payload_sha256 = ?
                """,
                (source_id, request_signature, payload_sha256),
            ).fetchone()
            if existing:
                return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO raw_ingestion_payloads (
                    source_id, request_signature, payload_sha256, http_status,
                    fetched_at, content_type, raw_payload, import_run_id, validation_result
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    request_signature,
                    payload_sha256,
                    int(http_status),
                    now_iso,
                    content_type,
                    raw_payload,
                    import_run_id,
                    validation_result,
                ),
            )
            return int(cur.lastrowid)

    def insert_rejected_batch(
        self,
        rows: Sequence[dict],
        *,
        import_run_id: Optional[int] = None,
    ) -> int:
        if not rows:
            return 0
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            for r in rows:
                conn.execute(
                    """
                    INSERT INTO external_rejected_records (
                        source_id, record_identifier, reason, raw_record_json, import_run_id, rejected_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["source_id"],
                        r["record_identifier"],
                        r["reason"],
                        json.dumps(r.get("raw_record", {}), ensure_ascii=False),
                        import_run_id,
                        now_iso,
                    ),
                )
        return len(rows)

    def insert_international_benchmarks_batch(
        self,
        records: Sequence[dict],
        *,
        batch_size: int = 500,
    ) -> dict:
        """
        Insert validated international benchmark observations idempotently.
        Never overwrites existing observations silently; tracks exact inserted vs duplicate counts.
        """
        inserted = 0
        duplicates = 0
        with self._write_lock, self._connect() as conn:
            for start in range(0, len(records), batch_size):
                chunk = records[start : start + batch_size]
                for r in chunk:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO international_commodity_benchmarks (
                            source_id, series_code, original_product_name, canonical_crop_id,
                            mapping_status, unmapped_reason, country_code, market_name,
                            observation_start_date, observation_end_date, reference_period,
                            price_value, currency, measurement_unit, price_stage, benchmark_type,
                            data_classification, payload_id, payload_sha256, fetch_timestamp,
                            source_url, validation_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            r["source_id"],
                            r["series_code"],
                            r["original_product_name"],
                            r.get("canonical_crop_id"),
                            r["mapping_status"],
                            r.get("unmapped_reason"),
                            r.get("country_code", "GLOBAL"),
                            r.get("market_name", ""),
                            r["observation_start_date"],
                            r["observation_end_date"],
                            r["reference_period"],
                            float(r["price_value"]),
                            r["currency"],
                            r["measurement_unit"],
                            r.get("price_stage", ""),
                            r["benchmark_type"],
                            r.get("data_classification", "ESTIMATED_VALUE"),
                            r.get("payload_id"),
                            r["payload_sha256"],
                            r["fetch_timestamp"],
                            r["source_url"],
                            r["validation_status"],
                        ),
                    )
                    if cur.rowcount == 1:
                        inserted += 1
                    else:
                        duplicates += 1
        return {"inserted": inserted, "duplicates": duplicates}

    def insert_weather_observations_batch(
        self,
        records: Sequence[dict],
        *,
        batch_size: int = 500,
    ) -> dict:
        inserted = 0
        duplicates = 0
        with self._write_lock, self._connect() as conn:
            for start in range(0, len(records), batch_size):
                chunk = records[start : start + batch_size]
                for r in chunk:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO weather_daily_observations (
                            source_id, market_id, latitude, longitude, observation_date,
                            parameter_name, value, unit, coordinate_provenance,
                            payload_id, payload_sha256, fetch_timestamp, source_url, validation_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            r["source_id"],
                            r["market_id"],
                            float(r["latitude"]),
                            float(r["longitude"]),
                            r["observation_date"],
                            r["parameter_name"],
                            float(r["value"]),
                            r["unit"],
                            r["coordinate_provenance"],
                            r.get("payload_id"),
                            r["payload_sha256"],
                            r["fetch_timestamp"],
                            r["source_url"],
                            r["validation_status"],
                        ),
                    )
                    if cur.rowcount == 1:
                        inserted += 1
                    else:
                        duplicates += 1
        return {"inserted": inserted, "duplicates": duplicates}

    def upsert_watermark(
        self,
        *,
        source_id: str,
        partition_key: str,
        last_completed_date: Optional[str],
        last_run_id: Optional[int],
        notes: str = "",
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO source_watermarks (
                    source_id, partition_key, last_completed_date, last_run_id, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, partition_key) DO UPDATE SET
                    last_completed_date = COALESCE(excluded.last_completed_date, source_watermarks.last_completed_date),
                    last_run_id = excluded.last_run_id,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (source_id, partition_key, last_completed_date, last_run_id, notes, now_iso),
            )

    def get_verified_coordinate_markets(
        self,
        *,
        country_iso2: Optional[str] = None,
        limit: int = 20,
    ) -> List[dict]:
        """
        Return ONLY markets with explicit non-null verified latitude & longitude.
        Never generates or infers coordinates.
        """
        clauses = ["lat IS NOT NULL", "lng IS NOT NULL", "coordinate_granularity != 'none'"]
        params: List[Any] = []
        if country_iso2:
            clauses.append("country_iso2 = ?")
            params.append(country_iso2.upper())
        sql = f"""
            SELECT market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                   lat, lng, coordinate_granularity, observation_count
            FROM agricultural_markets
            WHERE {' AND '.join(clauses)}
            ORDER BY observation_count DESC, is_seed DESC, market_id
            LIMIT ?
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, [*params, int(limit)]).fetchall()]

    def get_market_with_verified_coords(self, market_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                       lat, lng, coordinate_granularity
                FROM agricultural_markets
                WHERE market_id = ?
                  AND lat IS NOT NULL
                  AND lng IS NOT NULL
                  AND coordinate_granularity != 'none'
                """,
                (market_id,),
            ).fetchone()
            return dict(row) if row else None

    def query_international_benchmarks(
        self,
        *,
        source_id: Optional[str] = None,
        crop_id: Optional[str] = None,
        country_code: Optional[str] = None,
        benchmark_type: Optional[str] = None,
        mapping_status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id.strip())
        if crop_id:
            clauses.append("canonical_crop_id = ?")
            params.append(crop_id.strip().lower())
        if country_code:
            clauses.append("UPPER(country_code) = ?")
            params.append(country_code.strip().upper())
        if benchmark_type:
            clauses.append("benchmark_type = ?")
            params.append(benchmark_type.strip())
        if mapping_status:
            clauses.append("mapping_status = ?")
            params.append(mapping_status.strip().upper())
        if date_from:
            clauses.append("observation_start_date >= ?")
            params.append(date_from.strip())
        if date_to:
            clauses.append("observation_end_date <= ?")
            params.append(date_to.strip())
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM international_commodity_benchmarks WHERE {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT * FROM international_commodity_benchmarks
                WHERE {where_sql}
                ORDER BY observation_start_date DESC, source_id, series_code
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return {"total": int(total), "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}

    def query_weather_daily_observations(
        self,
        *,
        market_id: Optional[str] = None,
        parameter_name: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = ["1=1"]
        params: List[Any] = []
        if market_id:
            clauses.append("w.market_id = ?")
            params.append(market_id.strip())
        if parameter_name:
            clauses.append("w.parameter_name = ?")
            params.append(parameter_name.strip().upper())
        if date_from:
            clauses.append("w.observation_date >= ?")
            params.append(date_from.strip())
        if date_to:
            clauses.append("w.observation_date <= ?")
            params.append(date_to.strip())
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM weather_daily_observations w WHERE {where_sql}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT w.*, m.market_name, m.country_iso2, m.admin_level_1, m.admin_level_2
                FROM weather_daily_observations w
                LEFT JOIN agricultural_markets m ON m.market_id = w.market_id
                WHERE {where_sql}
                ORDER BY w.observation_date DESC, w.market_id, w.parameter_name
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return {"total": int(total), "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}

    def get_source_ingestion_status(self) -> dict:
        with self._connect() as conn:
            bench_summary = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT source_id, benchmark_type, currency, measurement_unit, COUNT(*) AS observations,
                           MIN(observation_start_date) AS earliest_date,
                           MAX(observation_end_date) AS latest_date,
                           SUM(CASE WHEN canonical_crop_id IS NOT NULL THEN 1 ELSE 0 END) AS mapped_rows,
                           SUM(CASE WHEN canonical_crop_id IS NULL THEN 1 ELSE 0 END) AS unmapped_rows
                    FROM international_commodity_benchmarks
                    GROUP BY source_id, benchmark_type, currency, measurement_unit
                    ORDER BY source_id
                    """
                ).fetchall()
            ]
            wx_summary = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT source_id, COUNT(*) AS observations,
                           COUNT(DISTINCT market_id) AS distinct_markets,
                           COUNT(DISTINCT parameter_name) AS distinct_parameters,
                           MIN(observation_date) AS earliest_date,
                           MAX(observation_date) AS latest_date
                    FROM weather_daily_observations
                    GROUP BY source_id
                    """
                ).fetchall()
            ]
            payload_counts = [
                dict(r)
                for r in conn.execute(
                    "SELECT source_id, COUNT(*) AS payloads FROM raw_ingestion_payloads GROUP BY source_id"
                ).fetchall()
            ]
            rejected_counts = [
                dict(r)
                for r in conn.execute(
                    "SELECT source_id, COUNT(*) AS rejected FROM external_rejected_records GROUP BY source_id"
                ).fetchall()
            ]
            watermarks = [dict(r) for r in conn.execute("SELECT * FROM source_watermarks ORDER BY source_id, partition_key").fetchall()]
            runs = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM ingestion_runs
                    WHERE source_dataset_id IN (
                        'global_ec_agrifood_cereal_prices',
                        'global_worldbank_pink_sheet',
                        'climate_nasa_power_agroclimatology'
                    )
                    ORDER BY id DESC LIMIT 50
                    """
                ).fetchall()
            ]
        return {
            "international_benchmarks": bench_summary,
            "weather_daily_observations": wx_summary,
            "raw_payload_counts": payload_counts,
            "rejected_counts": rejected_counts,
            "watermarks": watermarks,
            "recent_import_runs": runs,
        }

    def list_import_runs(self, *, source_id: Optional[str] = None, limit: int = 30, offset: int = 0) -> dict:
        clauses = [
            "source_dataset_id IN ('global_ec_agrifood_cereal_prices','global_worldbank_pink_sheet','climate_nasa_power_agroclimatology')"
        ]
        params: List[Any] = []
        if source_id:
            clauses = ["source_dataset_id = ?"]
            params.append(source_id.strip())
        where_sql = " AND ".join(clauses)
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM ingestion_runs WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM ingestion_runs WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return {"total": int(total), "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}

