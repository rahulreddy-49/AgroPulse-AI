from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Sequence

from services.market_repository import get_market_db_path


NASA_MEASUREMENT_TYPE = "GRIDDED_SATELLITE_AND_REANALYSIS_MODEL"
NASA_DATA_REPRESENTATION = (
    "Gridded satellite and reanalysis model agroclimatology interpolated at market coordinates "
    "(not a physical mandi ground weather station)"
)
NASA_OBSERVATION_METHOD = "NASA POWER Daily Point API (AG Community gridded agroclimatology)"
NASA_IS_DIRECT_STATION_MEASUREMENT = False
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

NASA_HISTORY_PARAMETER_MAP = {
    "T2M": "temp_avg_c",
    "T2M_MAX": "temp_max_c",
    "T2M_MIN": "temp_min_c",
    "PRECTOTCORR": "rainfall_mm",
    "RH2M": "humidity_pct",
    "WS10M": "wind_ms",
    "GWETROOT": "root_wetness",
}
NASA_HISTORY_UNITS = {
    "temp_avg_c": "°C",
    "temp_max_c": "°C",
    "temp_min_c": "°C",
    "rainfall_mm": "mm/day",
    "humidity_pct": "%",
    "wind_ms": "m/s",
    "root_wetness": "index (0-1)",
}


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
                    measurement_type TEXT NOT NULL DEFAULT 'GRIDDED_SATELLITE_AND_REANALYSIS_MODEL',
                    data_representation TEXT NOT NULL DEFAULT 'Gridded satellite and reanalysis model agroclimatology interpolated at market coordinates (not a physical mandi ground weather station)',
                    observation_method TEXT NOT NULL DEFAULT 'NASA POWER Daily Point API (AG Community gridded agroclimatology)',
                    is_direct_station_measurement INTEGER NOT NULL DEFAULT 0,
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

                CREATE UNIQUE INDEX IF NOT EXISTS idx_ext_rejected_unique
                    ON external_rejected_records (source_id, record_identifier, reason, raw_record_json);

                CREATE TABLE IF NOT EXISTS source_watermarks (
                    source_id TEXT NOT NULL,
                    partition_key TEXT NOT NULL,
                    last_completed_date TEXT,
                    last_run_id INTEGER,
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (source_id, partition_key)
                );

                CREATE TABLE IF NOT EXISTS ingestion_partition_outcomes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    source_id TEXT NOT NULL,
                    partition_key TEXT NOT NULL,
                    status TEXT NOT NULL,
                    available_count INTEGER,
                    fetched_count INTEGER NOT NULL DEFAULT 0,
                    accepted_count INTEGER NOT NULL DEFAULT 0,
                    inserted_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_count INTEGER NOT NULL DEFAULT 0,
                    rejected_count INTEGER NOT NULL DEFAULT 0,
                    watermark_advanced INTEGER NOT NULL DEFAULT 0,
                    completed_date TEXT,
                    error_message TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(run_id, partition_key),
                    FOREIGN KEY (run_id) REFERENCES ingestion_runs(id)
                );

                CREATE INDEX IF NOT EXISTS idx_partition_outcomes_source_partition
                    ON ingestion_partition_outcomes (source_id, partition_key, recorded_at DESC);
                """
            )
            self._ensure_weather_provenance_columns(conn)

    def _ensure_weather_provenance_columns(self, conn: sqlite3.Connection) -> None:
        """Non-destructively migrate existing weather_daily_observations rows with explicit provenance metadata."""
        existing_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(weather_daily_observations)").fetchall()
        }
        migrations = [
            (
                "measurement_type",
                f"ALTER TABLE weather_daily_observations ADD COLUMN measurement_type TEXT NOT NULL DEFAULT '{NASA_MEASUREMENT_TYPE}'",
            ),
            (
                "data_representation",
                f"ALTER TABLE weather_daily_observations ADD COLUMN data_representation TEXT NOT NULL DEFAULT '{NASA_DATA_REPRESENTATION}'",
            ),
            (
                "observation_method",
                f"ALTER TABLE weather_daily_observations ADD COLUMN observation_method TEXT NOT NULL DEFAULT '{NASA_OBSERVATION_METHOD}'",
            ),
            (
                "is_direct_station_measurement",
                "ALTER TABLE weather_daily_observations ADD COLUMN is_direct_station_measurement INTEGER NOT NULL DEFAULT 0",
            ),
        ]
        for col_name, ddl in migrations:
            if col_name not in existing_cols:
                conn.execute(ddl)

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

    @staticmethod
    def _record_raw_payload_on_conn(
        conn: sqlite3.Connection,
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
        with self._write_lock, self._connect() as conn:
            return self._record_raw_payload_on_conn(
                conn,
                source_id=source_id,
                request_signature=request_signature,
                payload_sha256=payload_sha256,
                http_status=http_status,
                content_type=content_type,
                raw_payload=raw_payload,
                import_run_id=import_run_id,
                validation_result=validation_result,
            )

    @staticmethod
    def _insert_rejected_on_conn(
        conn: sqlite3.Connection,
        rows: Sequence[dict],
        *,
        import_run_id: Optional[int] = None,
    ) -> dict:
        if not rows:
            return {"inserted": 0, "duplicates": 0}
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        duplicates = 0
        for r in rows:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO external_rejected_records (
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
            if cur.rowcount == 1:
                inserted += 1
            else:
                duplicates += 1
        return {"inserted": inserted, "duplicates": duplicates}

    def insert_rejected_batch(
        self,
        rows: Sequence[dict],
        *,
        import_run_id: Optional[int] = None,
    ) -> int:
        if not rows:
            return 0
        with self._write_lock, self._connect() as conn:
            res = self._insert_rejected_on_conn(conn, rows, import_run_id=import_run_id)
            return res["inserted"]

    @staticmethod
    def _insert_benchmarks_on_conn(
        conn: sqlite3.Connection,
        records: Sequence[dict],
        *,
        payload_id: Optional[int] = None,
        batch_size: int = 500,
    ) -> dict:
        inserted = 0
        duplicates = 0
        for start in range(0, len(records), batch_size):
            chunk = records[start : start + batch_size]
            for r in chunk:
                eff_payload_id = payload_id if payload_id is not None else r.get("payload_id")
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
                        eff_payload_id,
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
        with self._write_lock, self._connect() as conn:
            return self._insert_benchmarks_on_conn(conn, records, batch_size=batch_size)

    @staticmethod
    def _insert_weather_on_conn(
        conn: sqlite3.Connection,
        records: Sequence[dict],
        *,
        payload_id: Optional[int] = None,
        batch_size: int = 500,
    ) -> dict:
        inserted = 0
        duplicates = 0
        for start in range(0, len(records), batch_size):
            chunk = records[start : start + batch_size]
            for r in chunk:
                eff_payload_id = payload_id if payload_id is not None else r.get("payload_id")
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO weather_daily_observations (
                        source_id, market_id, latitude, longitude, observation_date,
                        parameter_name, value, unit, coordinate_provenance,
                        measurement_type, data_representation, observation_method,
                        is_direct_station_measurement,
                        payload_id, payload_sha256, fetch_timestamp, source_url, validation_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                        r.get("measurement_type", NASA_MEASUREMENT_TYPE),
                        r.get("data_representation", NASA_DATA_REPRESENTATION),
                        r.get("observation_method", NASA_OBSERVATION_METHOD),
                        1 if r.get("is_direct_station_measurement", False) else 0,
                        eff_payload_id,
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
        with self._write_lock, self._connect() as conn:
            return self._insert_weather_on_conn(conn, records, batch_size=batch_size)

    @staticmethod
    def _upsert_watermark_on_conn(
        conn: sqlite3.Connection,
        *,
        source_id: str,
        partition_key: str,
        last_completed_date: Optional[str],
        last_run_id: Optional[int],
        notes: str = "",
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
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

    def upsert_watermark(
        self,
        *,
        source_id: str,
        partition_key: str,
        last_completed_date: Optional[str],
        last_run_id: Optional[int],
        notes: str = "",
    ) -> None:
        with self._write_lock, self._connect() as conn:
            self._upsert_watermark_on_conn(
                conn,
                source_id=source_id,
                partition_key=partition_key,
                last_completed_date=last_completed_date,
                last_run_id=last_run_id,
                notes=notes,
            )

    @staticmethod
    def _record_partition_outcome_on_conn(
        conn: sqlite3.Connection,
        *,
        run_id: int,
        source_id: str,
        partition_key: str,
        status: str,
        available_count: Optional[int],
        fetched_count: int,
        accepted_count: int,
        inserted_count: int,
        duplicate_count: int,
        rejected_count: int,
        watermark_advanced: bool,
        completed_date: Optional[str],
        error_message: Optional[str] = None,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO ingestion_partition_outcomes (
                run_id, source_id, partition_key, status, available_count,
                fetched_count, accepted_count, inserted_count, duplicate_count,
                rejected_count, watermark_advanced, completed_date, error_message, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, partition_key) DO UPDATE SET
                status = excluded.status,
                available_count = excluded.available_count,
                fetched_count = excluded.fetched_count,
                accepted_count = excluded.accepted_count,
                inserted_count = excluded.inserted_count,
                duplicate_count = excluded.duplicate_count,
                rejected_count = excluded.rejected_count,
                watermark_advanced = excluded.watermark_advanced,
                completed_date = excluded.completed_date,
                error_message = excluded.error_message,
                recorded_at = excluded.recorded_at
            """,
            (
                run_id,
                source_id,
                partition_key,
                status,
                available_count,
                int(fetched_count),
                int(accepted_count),
                int(inserted_count),
                int(duplicate_count),
                int(rejected_count),
                1 if watermark_advanced else 0,
                completed_date,
                error_message,
                now_iso,
            ),
        )

    def commit_benchmark_partition_atomic(
        self,
        *,
        run_id: int,
        source_id: str,
        partition_key: str,
        request_signature: str,
        payload_sha256: str,
        http_status: int,
        content_type: str,
        raw_payload: str,
        validation_result: str,
        valid_records: Sequence[dict],
        rejected_rows: Sequence[dict],
        available_count: Optional[int],
        fetched_count: int,
        advance_watermark: bool,
        completed_date: Optional[str],
        watermark_notes: str = "",
        partition_status: str = "completed",
    ) -> dict:
        """
        Persist raw payload, rejected rows, validated benchmark observations, optional
        watermark advancement, and partition outcome inside ONE atomic SQLite transaction.
        If any write fails, the entire partition rolls back with zero orphan rows.
        """
        with self._write_lock, self._connect() as conn:
            payload_id = self._record_raw_payload_on_conn(
                conn,
                source_id=source_id,
                request_signature=request_signature,
                payload_sha256=payload_sha256,
                http_status=http_status,
                content_type=content_type,
                raw_payload=raw_payload,
                import_run_id=run_id,
                validation_result=validation_result,
            )
            rej_res = self._insert_rejected_on_conn(conn, rejected_rows, import_run_id=run_id)
            ins_res = self._insert_benchmarks_on_conn(conn, valid_records, payload_id=payload_id)
            did_advance = bool(advance_watermark and completed_date)
            if did_advance:
                self._upsert_watermark_on_conn(
                    conn,
                    source_id=source_id,
                    partition_key=partition_key,
                    last_completed_date=completed_date,
                    last_run_id=run_id,
                    notes=watermark_notes,
                )
            self._record_partition_outcome_on_conn(
                conn,
                run_id=run_id,
                source_id=source_id,
                partition_key=partition_key,
                status=partition_status,
                available_count=available_count,
                fetched_count=fetched_count,
                accepted_count=len(valid_records),
                inserted_count=ins_res["inserted"],
                duplicate_count=ins_res["duplicates"],
                rejected_count=rej_res["inserted"],
                watermark_advanced=did_advance,
                completed_date=completed_date if did_advance else None,
            )
            return {
                "payload_id": payload_id,
                "inserted": ins_res["inserted"],
                "duplicates": ins_res["duplicates"],
                "rejected_inserted": rej_res["inserted"],
                "rejected_duplicates": rej_res["duplicates"],
                "watermark_advanced": did_advance,
            }

    def commit_weather_partition_atomic(
        self,
        *,
        run_id: int,
        source_id: str,
        partition_key: str,
        request_signature: str,
        payload_sha256: str,
        http_status: int,
        content_type: str,
        raw_payload: str,
        validation_result: str,
        valid_records: Sequence[dict],
        rejected_rows: Sequence[dict],
        fetched_count: int,
        advance_watermark: bool,
        completed_date: Optional[str],
        watermark_notes: str = "",
        partition_status: str = "completed",
    ) -> dict:
        """
        Persist raw NASA POWER payload, rejected sentinel/bound records, validated daily weather
        observations, optional watermark advancement, and partition outcome atomically.
        """
        with self._write_lock, self._connect() as conn:
            payload_id = self._record_raw_payload_on_conn(
                conn,
                source_id=source_id,
                request_signature=request_signature,
                payload_sha256=payload_sha256,
                http_status=http_status,
                content_type=content_type,
                raw_payload=raw_payload,
                import_run_id=run_id,
                validation_result=validation_result,
            )
            rej_res = self._insert_rejected_on_conn(conn, rejected_rows, import_run_id=run_id)
            ins_res = self._insert_weather_on_conn(conn, valid_records, payload_id=payload_id)
            did_advance = bool(advance_watermark and completed_date)
            if did_advance:
                self._upsert_watermark_on_conn(
                    conn,
                    source_id=source_id,
                    partition_key=partition_key,
                    last_completed_date=completed_date,
                    last_run_id=run_id,
                    notes=watermark_notes,
                )
            self._record_partition_outcome_on_conn(
                conn,
                run_id=run_id,
                source_id=source_id,
                partition_key=partition_key,
                status=partition_status,
                available_count=fetched_count,
                fetched_count=fetched_count,
                accepted_count=len(valid_records),
                inserted_count=ins_res["inserted"],
                duplicate_count=ins_res["duplicates"],
                rejected_count=rej_res["inserted"],
                watermark_advanced=did_advance,
                completed_date=completed_date if did_advance else None,
            )
            return {
                "payload_id": payload_id,
                "inserted": ins_res["inserted"],
                "duplicates": ins_res["duplicates"],
                "rejected_inserted": rej_res["inserted"],
                "rejected_duplicates": rej_res["duplicates"],
                "watermark_advanced": did_advance,
            }

    def record_failed_partition_atomic(
        self,
        *,
        run_id: int,
        source_id: str,
        partition_key: str,
        partition_status: str,
        error_message: str,
        rejected_rows: Sequence[dict] = (),
        raw_payload_meta: Optional[dict] = None,
    ) -> dict:
        """
        Atomically record a failed or coordinate-blocked partition outcome (and optional HTTP/schema
        error payload or blocked-market rejection) WITHOUT advancing source_watermarks.
        """
        with self._write_lock, self._connect() as conn:
            payload_id: Optional[int] = None
            if raw_payload_meta is not None:
                payload_id = self._record_raw_payload_on_conn(
                    conn,
                    source_id=source_id,
                    request_signature=raw_payload_meta["request_signature"],
                    payload_sha256=raw_payload_meta["payload_sha256"],
                    http_status=raw_payload_meta["http_status"],
                    content_type=raw_payload_meta.get("content_type", ""),
                    raw_payload=raw_payload_meta.get("raw_payload", ""),
                    import_run_id=run_id,
                    validation_result=raw_payload_meta["validation_result"],
                )
            rej_res = self._insert_rejected_on_conn(conn, rejected_rows, import_run_id=run_id)
            self._record_partition_outcome_on_conn(
                conn,
                run_id=run_id,
                source_id=source_id,
                partition_key=partition_key,
                status=partition_status,
                available_count=None,
                fetched_count=0,
                accepted_count=0,
                inserted_count=0,
                duplicate_count=0,
                rejected_count=rej_res["inserted"],
                watermark_advanced=False,
                completed_date=None,
                error_message=error_message,
            )
            return {
                "payload_id": payload_id,
                "rejected_inserted": rej_res["inserted"],
                "rejected_duplicates": rej_res["duplicates"],
            }

    def get_partition_outcomes_for_run(self, run_id: int) -> List[dict]:
        with self._connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM ingestion_partition_outcomes WHERE run_id = ? ORDER BY id",
                    (int(run_id),),
                ).fetchall()
            ]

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
        items = []
        for r in rows:
            item = dict(r)
            is_nasa = item.get("source_id") == "climate_nasa_power_agroclimatology"
            if is_nasa:
                item["measurement_type"] = item.get("measurement_type") or NASA_MEASUREMENT_TYPE
                item["data_representation"] = item.get("data_representation") or NASA_DATA_REPRESENTATION
                item["observation_method"] = item.get("observation_method") or NASA_OBSERVATION_METHOD
            else:
                item["measurement_type"] = item.get("measurement_type") or "UNAVAILABLE"
                item["data_representation"] = item.get("data_representation") or "UNAVAILABLE"
                item["observation_method"] = item.get("observation_method") or "UNAVAILABLE"
            raw_direct = item.get("is_direct_station_measurement")
            item["is_direct_station_measurement"] = bool(raw_direct) if raw_direct is not None else False
            items.append(item)
        return {
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "provenance": {
                "source_id": "climate_nasa_power_agroclimatology",
                "measurement_type": NASA_MEASUREMENT_TYPE,
                "data_representation": NASA_DATA_REPRESENTATION,
                "observation_method": NASA_OBSERVATION_METHOD,
                "is_direct_station_measurement": NASA_IS_DIRECT_STATION_MEASUREMENT,
                "coordinate_note": "Point queries anchor strictly to verified market coordinates (e.g. district_centroid) and do not indicate an on-site mandi weather station sensor.",
            },
            "items": items,
        }

    def query_weather_history_series(
        self,
        *,
        market_id: str,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 365,
        offset: int = 0,
    ) -> dict:
        clean_market_id = (market_id or "").strip()
        if not clean_market_id:
            raise ValueError("market_id must be a non-empty verified canonical market identifier.")

        clean_from = date_from.strip() if isinstance(date_from, str) and date_from.strip() else None
        clean_to = date_to.strip() if isinstance(date_to, str) and date_to.strip() else None
        if clean_from and not _ISO_DATE_RE.match(clean_from):
            raise ValueError("date_from must follow YYYY-MM-DD format.")
        if clean_to and not _ISO_DATE_RE.match(clean_to):
            raise ValueError("date_to must follow YYYY-MM-DD format.")
        if clean_from and clean_to and clean_from > clean_to:
            raise ValueError("date_from must not be later than date_to.")

        bounded_limit = max(1, min(int(limit), 500))
        bounded_offset = max(0, int(offset))

        with self._connect() as conn:
            mkt_row = conn.execute(
                """
                SELECT market_id, market_name, admin_level_1, admin_level_2,
                       lat, lng, coordinate_granularity
                FROM agricultural_markets
                WHERE market_id = ?
                LIMIT 1
                """,
                (clean_market_id,),
            ).fetchone()

            clauses = ["market_id = ?"]
            params: List[Any] = [clean_market_id]
            if clean_from:
                clauses.append("observation_date >= ?")
                params.append(clean_from)
            if clean_to:
                clauses.append("observation_date <= ?")
                params.append(clean_to)
            where_sql = " AND ".join(clauses)

            stats_row = conn.execute(
                f"""
                SELECT COUNT(DISTINCT observation_date) AS total_dates,
                       MIN(observation_date) AS min_date,
                       MAX(observation_date) AS max_date
                FROM weather_daily_observations
                WHERE {where_sql}
                """,
                params,
            ).fetchone()

            total_dates = int(stats_row["total_dates"] or 0) if stats_row else 0
            min_date = stats_row["min_date"] if stats_row else None
            max_date = stats_row["max_date"] if stats_row else None

            date_rows = conn.execute(
                f"""
                SELECT DISTINCT observation_date
                FROM weather_daily_observations
                WHERE {where_sql}
                ORDER BY observation_date DESC
                LIMIT ? OFFSET ?
                """,
                [*params, bounded_limit, bounded_offset],
            ).fetchall()
            selected_dates = [r["observation_date"] for r in date_rows]

            detail_rows = []
            if selected_dates:
                placeholders = ",".join("?" for _ in selected_dates)
                detail_rows = conn.execute(
                    f"""
                    SELECT observation_date, parameter_name, value, latitude, longitude, coordinate_provenance
                    FROM weather_daily_observations
                    WHERE market_id = ?
                      AND observation_date IN ({placeholders})
                    ORDER BY observation_date ASC, parameter_name ASC
                    """,
                    [clean_market_id, *selected_dates],
                ).fetchall()

        pivoted: Dict[str, Dict[str, Any]] = {}
        obs_lat: Optional[float] = None
        obs_lng: Optional[float] = None
        obs_coord_prov: Optional[str] = None

        for r in detail_rows:
            d = r["observation_date"]
            if d not in pivoted:
                pivoted[d] = {
                    "date": d,
                    "temp_avg_c": None,
                    "temp_max_c": None,
                    "temp_min_c": None,
                    "rainfall_mm": None,
                    "humidity_pct": None,
                    "wind_ms": None,
                    "root_wetness": None,
                }
            if obs_lat is None and r["latitude"] is not None:
                obs_lat = float(r["latitude"])
            if obs_lng is None and r["longitude"] is not None:
                obs_lng = float(r["longitude"])
            if not obs_coord_prov and r["coordinate_provenance"]:
                obs_coord_prov = str(r["coordinate_provenance"])

            field = NASA_HISTORY_PARAMETER_MAP.get(str(r["parameter_name"] or "").upper())
            if field and r["value"] is not None:
                pivoted[d][field] = round(float(r["value"]), 3)

        daily_series = [pivoted[d] for d in sorted(pivoted.keys())]

        lat = obs_lat if obs_lat is not None else (float(mkt_row["lat"]) if mkt_row and mkt_row["lat"] is not None else None)
        lng = obs_lng if obs_lng is not None else (float(mkt_row["lng"]) if mkt_row and mkt_row["lng"] is not None else None)

        raw_coord = (
            obs_coord_prov.split("|")[0].strip()
            if obs_coord_prov
            else (str(mkt_row["coordinate_granularity"] or "").strip() if mkt_row else "")
        )
        coord_source = raw_coord or ("verified_market_coordinates" if lat is not None and lng is not None else "none")
        if coord_source == "district_centroid":
            coord_disclosure = (
                "Anchored to verified district centroid coordinates; NASA POWER gridded agroclimatology "
                "(not an on-site mandi weather station sensor)."
            )
        elif lat is not None and lng is not None:
            coord_disclosure = (
                f"Anchored to {coord_source}; NASA POWER gridded satellite/reanalysis agroclimatology "
                "(not a direct weather station measurement)."
            )
        else:
            coord_disclosure = "No verified geographic coordinates are attached to this market record."

        market_name = mkt_row["market_name"] if mkt_row else None
        admin_l1 = mkt_row["admin_level_1"] if mkt_row else None
        admin_l2 = mkt_row["admin_level_2"] if mkt_row else None

        empty_reason: Optional[str] = None
        if len(daily_series) == 0:
            if not mkt_row:
                empty_reason = (
                    f"No verified market or NASA POWER weather anchor exists for market_id '{clean_market_id}'. "
                    "Nearby markets are never substituted."
                )
            elif total_dates > 0:
                empty_reason = (
                    f"No NASA POWER historical weather observations exist inside the requested pagination slice/filter "
                    f"for {market_name or clean_market_id}."
                )
            elif clean_from or clean_to:
                empty_reason = (
                    f"No verified NASA POWER historical weather observations exist for {market_name or clean_market_id} "
                    f"between {clean_from or 'start'} and {clean_to or 'end'}. Nearby markets are never substituted."
                )
            else:
                empty_reason = (
                    f"No verified NASA POWER historical weather observations are stored for "
                    f"{market_name or clean_market_id} ({clean_market_id}). Nearby markets are never substituted."
                )

        return {
            "canonical_market_id": clean_market_id,
            "market_name": market_name,
            "admin_level_1": admin_l1,
            "admin_level_2": admin_l2,
            "latitude": lat,
            "longitude": lng,
            "coordinate_source": coord_source,
            "coordinate_disclosure": coord_disclosure,
            "source_id": "climate_nasa_power_agroclimatology",
            "source_name": "NASA POWER Agroclimatology Daily",
            "source_type": "gridded_satellite_model_agroclimatology",
            "is_direct_station_measurement": NASA_IS_DIRECT_STATION_MEASUREMENT,
            "observation_count": total_dates,
            "returned_dates": len(daily_series),
            "date_range": {"start": min_date, "end": max_date},
            "pagination": {
                "limit": bounded_limit,
                "offset": bounded_offset,
                "total_dates": total_dates,
                "returned_dates": len(daily_series),
                "has_more": (bounded_offset + len(daily_series)) < total_dates,
            },
            "units": dict(NASA_HISTORY_UNITS),
            "daily_series": daily_series,
            "empty_reason": empty_reason,
            "disclaimer": (
                "Historical Weather — NASA POWER Gridded Satellite/Reanalysis Agroclimatology. "
                "Is not a direct physical mandi station measurement; missing values remain null and are never filled with zero."
            ),
        }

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
            partition_outcomes = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM ingestion_partition_outcomes ORDER BY id DESC LIMIT 100"
                ).fetchall()
            ]
        return {
            "international_benchmarks": bench_summary,
            "weather_daily_observations": wx_summary,
            "nasa_power_provenance": {
                "measurement_type": NASA_MEASUREMENT_TYPE,
                "data_representation": NASA_DATA_REPRESENTATION,
                "observation_method": NASA_OBSERVATION_METHOD,
                "is_direct_station_measurement": NASA_IS_DIRECT_STATION_MEASUREMENT,
            },
            "raw_payload_counts": payload_counts,
            "rejected_counts": rejected_counts,
            "watermarks": watermarks,
            "recent_import_runs": runs,
            "recent_partition_outcomes": partition_outcomes,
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
            items = []
            for r in rows:
                d = dict(r)
                d["partition_outcomes"] = [
                    dict(p)
                    for p in conn.execute(
                        "SELECT * FROM ingestion_partition_outcomes WHERE run_id = ? ORDER BY id",
                        (d["id"],),
                    ).fetchall()
                ]
                items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

