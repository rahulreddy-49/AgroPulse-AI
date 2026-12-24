from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Sequence

from services.crop_registry import CropRegistry, crop_registry, normalize_crop_token
from services.mandi_registry import MandiRegistry, mandi_registry
from services.market_validator import (
    LOW_MODAL_REFERENCE_RATIO,
    HIGH_MODAL_REFERENCE_RATIO,
    MIN_REFERENCE_SAMPLES,
    QuarantinedMarketRecord,
    RejectedMarketRecord,
    ValidatedMarketRecord,
)
import statistics


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "agropulse_market.db"


def get_market_db_path() -> Path:
    configured = (os.getenv("MARKET_DB_PATH") or os.getenv("AGROPULSE_DB_PATH") or "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_DB_PATH


def _entry_is_subpartition_filtered(entry: dict) -> bool:
    if entry.get("state_filter") or entry.get("commodity_filter"):
        return True
    pk = str(entry.get("partition_key") or "")
    for seg in pk.split("|"):
        if seg.startswith("state=") and len(seg) > len("state="):
            return True
        if seg.startswith("commodity=") and len(seg) > len("commodity="):
            return True
    return False


def _normalize_date_completeness_entries(raw_value: Any) -> List[dict]:
    """
    Normalize ingestion_runs.date_completeness_json into a safe list of non-empty dicts.

    Supports valid JSON objects (single metadata/window dict) and JSON lists of dicts,
    ignores non-dict items inside lists, and returns [] cleanly for null, empty,
    scalar, or malformed JSON without inventing missing completeness values.
    """
    if isinstance(raw_value, dict):
        return [raw_value] if raw_value else []
    if isinstance(raw_value, list):
        return [item for item in raw_value if isinstance(item, dict) and item]
    if not isinstance(raw_value, str) or not raw_value.strip():
        return []
    try:
        parsed = json.loads(raw_value)
    except (ValueError, TypeError):
        return []
    if isinstance(parsed, dict):
        return [parsed] if parsed else []
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict) and item]
    return []


class MarketRepository:
    """SQLite-backed curated agricultural market-price repository with provenance audit trails."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else get_market_db_path()
        self._write_lock = threading.Lock()
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS market_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arrival_date TEXT NOT NULL,
                    state TEXT NOT NULL,
                    district TEXT NOT NULL,
                    market TEXT NOT NULL,
                    commodity TEXT NOT NULL,
                    variety TEXT NOT NULL DEFAULT '',
                    grade TEXT NOT NULL DEFAULT '',
                    canonical_crop_id TEXT,
                    canonical_market_id TEXT,
                    min_price REAL NOT NULL CHECK (min_price > 0),
                    max_price REAL NOT NULL CHECK (max_price >= modal_price),
                    modal_price REAL NOT NULL CHECK (modal_price >= min_price),
                    price_unit TEXT NOT NULL DEFAULT 'INR/quintal',
                    source_dataset_id TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    raw_payload_json TEXT,
                    UNIQUE(arrival_date, state, district, market, commodity, variety, grade)
                );

                CREATE INDEX IF NOT EXISTS idx_obs_crop_date
                    ON market_observations (canonical_crop_id, arrival_date DESC);

                CREATE INDEX IF NOT EXISTS idx_obs_geo_crop_date
                    ON market_observations (state, district, market, canonical_crop_id, arrival_date DESC);

                CREATE INDEX IF NOT EXISTS idx_obs_market_id_crop
                    ON market_observations (canonical_market_id, canonical_crop_id, arrival_date DESC);

                CREATE INDEX IF NOT EXISTS idx_obs_arrival_date
                    ON market_observations (arrival_date DESC);

                CREATE TABLE IF NOT EXISTS quarantined_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arrival_date TEXT,
                    state TEXT,
                    district TEXT,
                    market TEXT,
                    commodity TEXT,
                    reason TEXT NOT NULL,
                    source_dataset_id TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    raw_payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rejected_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arrival_date TEXT,
                    state TEXT,
                    district TEXT,
                    market TEXT,
                    commodity TEXT,
                    reason TEXT NOT NULL,
                    source_dataset_id TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    raw_payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS unmapped_markets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    country TEXT NOT NULL DEFAULT 'India',
                    state TEXT NOT NULL,
                    district TEXT NOT NULL,
                    market TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    seen_count INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(country, state, district, market)
                );

                CREATE TABLE IF NOT EXISTS collection_partitions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    partition_key TEXT NOT NULL UNIQUE,
                    source_dataset_id TEXT NOT NULL,
                    date_from TEXT,
                    date_to TEXT,
                    state_filter TEXT NOT NULL DEFAULT '',
                    commodity_filter TEXT NOT NULL DEFAULT '',
                    sort_order TEXT NOT NULL DEFAULT 'asc',
                    page_size INTEGER NOT NULL DEFAULT 100,
                    api_total INTEGER,
                    fetched_count INTEGER NOT NULL DEFAULT 0,
                    inserted_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_count INTEGER NOT NULL DEFAULT 0,
                    quarantined_count INTEGER NOT NULL DEFAULT 0,
                    rejected_count INTEGER NOT NULL DEFAULT 0,
                    next_offset INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    subdivision_suggested INTEGER NOT NULL DEFAULT 0,
                    last_run_id INTEGER,
                    started_at TEXT,
                    finished_at TEXT,
                    completeness_evidence_json TEXT,
                    error_message TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_partitions_status
                    ON collection_partitions (source_dataset_id, status);

                CREATE TABLE IF NOT EXISTS ingestion_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_dataset_id TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    fetched_count INTEGER NOT NULL DEFAULT 0,
                    accepted_count INTEGER NOT NULL DEFAULT 0,
                    inserted_count INTEGER NOT NULL DEFAULT 0,
                    updated_count INTEGER NOT NULL DEFAULT 0,
                    rejected_count INTEGER NOT NULL DEFAULT 0,
                    duplicate_count INTEGER NOT NULL DEFAULT 0,
                    quarantined_count INTEGER NOT NULL DEFAULT 0,
                    date_from TEXT,
                    date_to TEXT,
                    window_complete INTEGER NOT NULL DEFAULT 0,
                    date_completeness_json TEXT,
                    ordering_mode TEXT,
                    error_message TEXT
                );
                """
            )
            # Safe forward migration for pre-existing ingestion_runs tables without losing existing audit rows
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(ingestion_runs)").fetchall()
            }
            migrations = {
                "inserted_count": "INTEGER NOT NULL DEFAULT 0",
                "updated_count": "INTEGER NOT NULL DEFAULT 0",
                "date_from": "TEXT",
                "date_to": "TEXT",
                "window_complete": "INTEGER NOT NULL DEFAULT 0",
                "date_completeness_json": "TEXT",
                "ordering_mode": "TEXT",
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE ingestion_runs ADD COLUMN {col_name} {col_def};")

            existing_part_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(collection_partitions)").fetchall()
            }
            part_migrations = {
                "page_size": "INTEGER NOT NULL DEFAULT 100",
                "inserted_count": "INTEGER NOT NULL DEFAULT 0",
                "duplicate_count": "INTEGER NOT NULL DEFAULT 0",
                "quarantined_count": "INTEGER NOT NULL DEFAULT 0",
                "rejected_count": "INTEGER NOT NULL DEFAULT 0",
                "started_at": "TEXT",
                "finished_at": "TEXT",
                "completeness_evidence_json": "TEXT",
            }
            for col_name, col_def in part_migrations.items():
                if col_name not in existing_part_cols:
                    conn.execute(f"ALTER TABLE collection_partitions ADD COLUMN {col_name} {col_def};")

    def _find_existing_observation(
        self,
        conn: sqlite3.Connection,
        rec: ValidatedMarketRecord,
    ) -> Optional[sqlite3.Row]:
        return conn.execute(
            """
            SELECT id, min_price, max_price, modal_price, verification_status, source_dataset_id
            FROM market_observations
            WHERE arrival_date = ? AND state = ? AND district = ? AND market = ?
              AND commodity = ? AND variety = ? AND grade = ?
            """,
            (
                rec.arrival_date,
                rec.state,
                rec.district,
                rec.market,
                rec.commodity,
                rec.variety,
                rec.grade,
            ),
        ).fetchone()

    def _apply_accepted_observation(
        self,
        conn: sqlite3.Connection,
        rec: ValidatedMarketRecord,
        existing: Optional[sqlite3.Row],
        now_iso: str,
    ) -> str:
        """Persist one validated accepted observation; returns 'inserted', 'updated', or 'duplicate'."""
        if existing is None:
            conn.execute(
                """
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id,
                    min_price, max_price, modal_price, price_unit,
                    source_dataset_id, source_name, ingested_at, verification_status, raw_payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.arrival_date,
                    rec.state,
                    rec.district,
                    rec.market,
                    rec.commodity,
                    rec.variety,
                    rec.grade,
                    rec.canonical_crop_id,
                    rec.canonical_market_id,
                    rec.min_price,
                    rec.max_price,
                    rec.modal_price,
                    rec.price_unit,
                    rec.source_dataset_id,
                    rec.source_name,
                    now_iso,
                    rec.verification_status,
                    rec.raw_payload_json,
                ),
            )
            return "inserted"

        if existing["verification_status"] == "verified_official" and rec.verification_status != "verified_official":
            return "duplicate"

        same_values = (
            float(existing["min_price"]) == rec.min_price
            and float(existing["max_price"]) == rec.max_price
            and float(existing["modal_price"]) == rec.modal_price
            and existing["verification_status"] == rec.verification_status
        )
        if same_values:
            return "duplicate"

        conn.execute(
            """
            UPDATE market_observations
            SET canonical_crop_id = ?, canonical_market_id = ?,
                min_price = ?, max_price = ?, modal_price = ?, price_unit = ?,
                source_dataset_id = ?, source_name = ?, ingested_at = ?,
                verification_status = ?, raw_payload_json = ?
            WHERE id = ?
            """,
            (
                rec.canonical_crop_id,
                rec.canonical_market_id,
                rec.min_price,
                rec.max_price,
                rec.modal_price,
                rec.price_unit,
                rec.source_dataset_id,
                rec.source_name,
                now_iso,
                rec.verification_status,
                rec.raw_payload_json,
                existing["id"],
            ),
        )
        return "updated"

    def _insert_audit_records(
        self,
        conn: sqlite3.Connection,
        *,
        quarantined: Sequence[QuarantinedMarketRecord],
        rejected: Sequence[RejectedMarketRecord],
        unmapped_mandis: Sequence[dict],
        now_iso: str,
    ) -> None:
        for q in quarantined:
            conn.execute(
                """
                INSERT INTO quarantined_records (
                    arrival_date, state, district, market, commodity,
                    reason, source_dataset_id, ingested_at, raw_payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    q.arrival_date,
                    q.state,
                    q.district,
                    q.market,
                    q.commodity,
                    q.reason,
                    q.source_dataset_id,
                    now_iso,
                    q.raw_payload_json,
                ),
            )

        for rj in rejected:
            conn.execute(
                """
                INSERT INTO rejected_records (
                    arrival_date, state, district, market, commodity,
                    reason, source_dataset_id, ingested_at, raw_payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rj.arrival_date,
                    rj.state,
                    rj.district,
                    rj.market,
                    rj.commodity,
                    rj.reason,
                    rj.source_dataset_id,
                    now_iso,
                    rj.raw_payload_json,
                ),
            )

        for um in unmapped_mandis:
            conn.execute(
                """
                INSERT INTO unmapped_markets (country, state, district, market, reason, first_seen_at, last_seen_at, seen_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(country, state, district, market) DO UPDATE SET
                    reason = excluded.reason,
                    last_seen_at = excluded.last_seen_at,
                    seen_count = unmapped_markets.seen_count + 1
                """,
                (
                    um.get("country", "India"),
                    um["state"],
                    um["district"],
                    um["market"],
                    um.get("reason", "unmapped"),
                    now_iso,
                    now_iso,
                ),
            )

    def upsert_observations(
        self,
        records: Sequence[ValidatedMarketRecord],
        quarantined: Sequence[QuarantinedMarketRecord] = (),
        unmapped_mandis: Sequence[dict] = (),
        rejected: Sequence[RejectedMarketRecord] = (),
    ) -> dict:
        """
        Safely upsert validated records inside one atomic transaction.
        Never overwrites an existing verified observation with an unverified or identical record.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        duplicates = 0

        with self._write_lock, self._connect() as conn:
            for rec in records:
                if not (0.0 < rec.min_price <= rec.modal_price <= rec.max_price):
                    continue
                existing = self._find_existing_observation(conn, rec)
                outcome = self._apply_accepted_observation(conn, rec, existing, now_iso)
                if outcome == "inserted":
                    inserted += 1
                elif outcome == "updated":
                    updated += 1
                else:
                    duplicates += 1

            self._insert_audit_records(
                conn,
                quarantined=quarantined,
                rejected=rejected,
                unmapped_mandis=unmapped_mandis,
                now_iso=now_iso,
            )

        return {
            "inserted": inserted,
            "updated": updated,
            "duplicates": duplicates,
            "quarantined": len(quarantined),
            "rejected": len(rejected),
        }

    def upsert_observations_bounded(
        self,
        ordered_events: Sequence[dict],
        *,
        raw_index_map: Optional[Sequence[int]] = None,
        page_len: Optional[int] = None,
        max_new_inserts: Optional[int] = None,
        per_crop_remaining: Optional[Dict[str, int]] = None,
    ) -> dict:
        """
        Insertion-boundary quota enforcement inside one serialized transaction.
        Walks validated events in original response order and stops BEFORE any new insert
        that would exceed `max_new_inserts` or `per_crop_remaining[crop_key]`.
        Returns exact `processed_raw_count` so callers never advance pagination offsets past
        unprocessed records and never lose fetched records across quota boundaries.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        updated = 0
        duplicates = 0
        dup_in_batch = 0
        out_of_range = 0
        warnings_count = 0
        q_list: List[QuarantinedMarketRecord] = []
        rj_list: List[RejectedMarketRecord] = []
        um_list: List[dict] = []
        inserted_by_crop: Dict[str, int] = {}
        budget_stopped = False
        budget_stop_reason: Optional[str] = None
        stopped_raw_index: Optional[int] = None
        last_processed_raw_idx = -1

        crop_caps = dict(per_crop_remaining) if per_crop_remaining is not None else None

        with self._write_lock, self._connect() as conn:
            for ev in ordered_events:
                ev_raw_idx = int(ev.get("raw_index", 0))
                orig_raw_idx = raw_index_map[ev_raw_idx] if raw_index_map is not None else ev_raw_idx
                kind = ev.get("kind")
                rec = ev.get("record")
                um = ev.get("unmapped")

                if kind == "accepted" and isinstance(rec, ValidatedMarketRecord):
                    if not (0.0 < rec.min_price <= rec.modal_price <= rec.max_price):
                        last_processed_raw_idx = max(last_processed_raw_idx, orig_raw_idx)
                        continue
                    existing = self._find_existing_observation(conn, rec)
                    if existing is None:
                        if max_new_inserts is not None and inserted >= max_new_inserts:
                            budget_stopped = True
                            budget_stop_reason = "global_or_partition_insert_limit"
                            stopped_raw_index = orig_raw_idx
                            break
                        crop_key = rec.canonical_crop_id or f"raw:{normalize_crop_token(rec.commodity)}"
                        if crop_caps is not None and crop_key in crop_caps and crop_caps[crop_key] <= 0:
                            budget_stopped = True
                            budget_stop_reason = f"crop_insert_limit:{crop_key}"
                            stopped_raw_index = orig_raw_idx
                            break
                        outcome = self._apply_accepted_observation(conn, rec, None, now_iso)
                        if outcome == "inserted":
                            inserted += 1
                            inserted_by_crop[crop_key] = inserted_by_crop.get(crop_key, 0) + 1
                            if crop_caps is not None and crop_key in crop_caps:
                                crop_caps[crop_key] -= 1
                    else:
                        outcome = self._apply_accepted_observation(conn, rec, existing, now_iso)
                        if outcome == "updated":
                            updated += 1
                        else:
                            duplicates += 1
                    if rec.warnings:
                        warnings_count += 1
                    if um:
                        um_list.append(um)
                elif kind == "quarantined" and isinstance(rec, QuarantinedMarketRecord):
                    q_list.append(rec)
                    if um:
                        um_list.append(um)
                elif kind == "rejected" and isinstance(rec, RejectedMarketRecord):
                    rj_list.append(rec)
                elif kind == "duplicate_in_batch":
                    dup_in_batch += 1
                    if um:
                        um_list.append(um)
                elif kind == "out_of_range":
                    out_of_range += 1

                last_processed_raw_idx = max(last_processed_raw_idx, orig_raw_idx)

            self._insert_audit_records(
                conn,
                quarantined=q_list,
                rejected=rj_list,
                unmapped_mandis=um_list,
                now_iso=now_iso,
            )

        total_page_len = page_len if page_len is not None else len(ordered_events)
        if budget_stopped and stopped_raw_index is not None:
            processed_raw_count = max(0, min(stopped_raw_index, total_page_len))
        else:
            processed_raw_count = total_page_len

        return {
            "inserted": inserted,
            "updated": updated,
            "duplicates": duplicates,
            "duplicate_in_batch": dup_in_batch,
            "quarantined": len(q_list),
            "rejected": len(rj_list),
            "out_of_range": out_of_range,
            "warnings": warnings_count,
            "inserted_by_crop": inserted_by_crop,
            "processed_raw_count": processed_raw_count,
            "budget_stopped": budget_stopped,
            "budget_stop_reason": budget_stop_reason,
        }

    def record_ingestion_run(
        self,
        *,
        source_dataset_id: str,
        source_name: str,
        started_at: str,
        status: str,
        fetched_count: int = 0,
        accepted_count: int = 0,
        inserted_count: int = 0,
        updated_count: int = 0,
        rejected_count: int = 0,
        duplicate_count: int = 0,
        quarantined_count: int = 0,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        window_complete: bool = False,
        date_completeness_json: Optional[str] = None,
        ordering_mode: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> int:
        finished_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO ingestion_runs (
                    source_dataset_id, source_name, started_at, finished_at, status,
                    fetched_count, accepted_count, inserted_count, updated_count,
                    rejected_count, duplicate_count, quarantined_count,
                    date_from, date_to, window_complete, date_completeness_json, ordering_mode,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_dataset_id,
                    source_name,
                    started_at,
                    finished_at,
                    status,
                    fetched_count,
                    accepted_count,
                    inserted_count,
                    updated_count,
                    rejected_count,
                    duplicate_count,
                    quarantined_count,
                    date_from,
                    date_to,
                    1 if window_complete else 0,
                    date_completeness_json,
                    ordering_mode,
                    error_message,
                ),
            )
            return int(cur.lastrowid)

    def get_partition(self, partition_key: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM collection_partitions WHERE partition_key = ?",
                (partition_key,),
            ).fetchone()
            return dict(row) if row else None

    def list_partitions(
        self,
        *,
        source_dataset_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[dict]:
        clauses: List[str] = []
        params: List[Any] = []
        if source_dataset_id:
            clauses.append("source_dataset_id = ?")
            params.append(source_dataset_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM collection_partitions {where_sql} ORDER BY id ASC",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_existing_partition_keys_observed(self) -> Dict[tuple[str, str, str], int]:
        """Return observed row counts grouped by (arrival_date, lower(state), lower(commodity))."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT arrival_date, LOWER(state) AS st, LOWER(commodity) AS comm, COUNT(*) AS cnt
                FROM market_observations
                GROUP BY arrival_date, LOWER(state), LOWER(commodity)
                """
            ).fetchall()
            return {(str(r["arrival_date"]), str(r["st"]), str(r["comm"])): int(r["cnt"]) for r in rows}

    def upsert_partition(
        self,
        *,
        partition_key: str,
        source_dataset_id: str,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        state_filter: str = "",
        commodity_filter: str = "",
        sort_order: str = "asc",
        page_size: int = 100,
        api_total: Optional[int] = None,
        fetched_count: int = 0,
        inserted_count: int = 0,
        duplicate_count: int = 0,
        quarantined_count: int = 0,
        rejected_count: int = 0,
        next_offset: int = 0,
        status: str = "partial",
        subdivision_suggested: bool = False,
        last_run_id: Optional[int] = None,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
        completeness_evidence_json: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO collection_partitions (
                    partition_key, source_dataset_id, date_from, date_to,
                    state_filter, commodity_filter, sort_order, page_size,
                    api_total, fetched_count, inserted_count, duplicate_count,
                    quarantined_count, rejected_count, next_offset, status,
                    subdivision_suggested, last_run_id, started_at, finished_at,
                    completeness_evidence_json, error_message, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(partition_key) DO UPDATE SET
                    date_from = COALESCE(excluded.date_from, collection_partitions.date_from),
                    date_to = COALESCE(excluded.date_to, collection_partitions.date_to),
                    page_size = excluded.page_size,
                    api_total = COALESCE(excluded.api_total, collection_partitions.api_total),
                    fetched_count = CASE
                        WHEN excluded.status = 'complete' THEN excluded.fetched_count
                        WHEN excluded.fetched_count > collection_partitions.fetched_count THEN excluded.fetched_count
                        ELSE collection_partitions.fetched_count
                    END,
                    inserted_count = excluded.inserted_count,
                    duplicate_count = excluded.duplicate_count,
                    quarantined_count = excluded.quarantined_count,
                    rejected_count = excluded.rejected_count,
                    next_offset = CASE
                        WHEN excluded.next_offset > collection_partitions.next_offset THEN excluded.next_offset
                        ELSE collection_partitions.next_offset
                    END,
                    status = CASE
                        WHEN collection_partitions.status = 'complete' AND excluded.status != 'complete' THEN collection_partitions.status
                        ELSE excluded.status
                    END,
                    subdivision_suggested = excluded.subdivision_suggested,
                    last_run_id = COALESCE(excluded.last_run_id, collection_partitions.last_run_id),
                    started_at = COALESCE(collection_partitions.started_at, excluded.started_at),
                    finished_at = COALESCE(excluded.finished_at, collection_partitions.finished_at),
                    completeness_evidence_json = COALESCE(excluded.completeness_evidence_json, collection_partitions.completeness_evidence_json),
                    error_message = excluded.error_message,
                    updated_at = excluded.updated_at
                """,
                (
                    partition_key,
                    source_dataset_id,
                    date_from,
                    date_to,
                    state_filter,
                    commodity_filter,
                    sort_order,
                    page_size,
                    api_total,
                    fetched_count,
                    inserted_count,
                    duplicate_count,
                    quarantined_count,
                    rejected_count,
                    next_offset,
                    status,
                    1 if subdivision_suggested else 0,
                    last_run_id,
                    started_at or now_iso,
                    finished_at,
                    completeness_evidence_json,
                    error_message,
                    now_iso,
                ),
            )
            row = conn.execute(
                "SELECT * FROM collection_partitions WHERE partition_key = ?",
                (partition_key,),
            ).fetchone()
            return dict(row) if row else {}

    def get_commodity_price_baselines(
        self,
        *,
        crops: CropRegistry = crop_registry,
        min_samples: int = MIN_REFERENCE_SAMPLES,
    ) -> Dict[str, tuple[float, int]]:
        """
        Compute trusted per-commodity median modal_price baselines from verified DB rows
        only when at least `min_samples` observations exist for that commodity.
        Excludes non-crop rows.
        """
        grouped: Dict[str, List[float]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT commodity, modal_price
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND modal_price > 0
                """
            ).fetchall()

        for r in rows:
            comm = str(r["commodity"] or "").strip()
            if not comm:
                continue
            match = crops.resolve_agmarknet_commodity(comm)
            if match.get("status") == "non_crop":
                continue
            crop_obj = match.get("crop")
            key = crop_obj.crop_id if crop_obj is not None else f"raw:{normalize_crop_token(comm)}"
            grouped.setdefault(key, []).append(float(r["modal_price"]))

        baselines: Dict[str, tuple[float, int]] = {}
        for key, prices in grouped.items():
            if len(prices) >= min_samples:
                baselines[key] = (round(statistics.median(prices), 2), len(prices))
        return baselines

    def remediate_observations_and_mappings(
        self,
        *,
        crops: CropRegistry = crop_registry,
        mandis: MandiRegistry = mandi_registry,
        min_reference_samples: int = MIN_REFERENCE_SAMPLES,
    ) -> dict:
        """
        Transactionally backfill canonical crop/market IDs on existing verified observations,
        quarantine reference-price outliers (preserving raw source payloads), and synchronize
        unmapped_markets without altering or fabricating legitimate prices.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        baselines = self.get_commodity_price_baselines(crops=crops, min_samples=min_reference_samples)

        crop_backfilled = 0
        market_backfilled = 0
        quarantined_moved = 0
        quarantined_details: List[dict] = []
        unmapped_resolved_removed = 0

        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, arrival_date, state, district, market, commodity, variety, grade,
                       canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                       source_dataset_id, verification_status, raw_payload_json
                FROM market_observations
                ORDER BY id ASC
                """
            ).fetchall()

            for r in rows:
                comm = str(r["commodity"])
                crop_res = crops.resolve_agmarknet_commodity(comm)
                crop_status = crop_res.get("status")
                crop_obj = crop_res.get("crop")
                new_crop_id = crop_obj.crop_id if (crop_obj is not None and crop_status != "non_crop") else None

                modal_val = float(r["modal_price"])
                ref_key = crop_obj.crop_id if crop_obj is not None else f"raw:{normalize_crop_token(comm)}"
                ref_entry = baselines.get(ref_key)
                if (
                    crop_status != "non_crop"
                    and ref_entry is not None
                    and ref_entry[1] >= min_reference_samples
                    and ref_entry[0] > 0
                ):
                    ref_med, ref_cnt = ref_entry
                    q_reason: Optional[str] = None
                    if modal_val < ref_med * LOW_MODAL_REFERENCE_RATIO:
                        q_reason = (
                            f"Reclassified during Phase 3C.6 remediation: Suspiciously low modal price ({modal_val}) "
                            f"vs commodity median ({ref_med}; n={ref_cnt}, threshold >= {LOW_MODAL_REFERENCE_RATIO}x / possible non-quintal unit)"
                        )
                    elif modal_val > ref_med * HIGH_MODAL_REFERENCE_RATIO:
                        q_reason = (
                            f"Reclassified during Phase 3C.6 remediation: Suspiciously high modal price ({modal_val}) "
                            f"vs commodity median ({ref_med}; n={ref_cnt}, threshold <= {HIGH_MODAL_REFERENCE_RATIO}x)"
                        )
                    if q_reason:
                        raw_payload = r["raw_payload_json"] or json.dumps(
                            {
                                "arrival_date": r["arrival_date"],
                                "state": r["state"],
                                "district": r["district"],
                                "market": r["market"],
                                "commodity": comm,
                                "variety": r["variety"],
                                "grade": r["grade"],
                                "min_price": r["min_price"],
                                "modal_price": modal_val,
                                "max_price": r["max_price"],
                            },
                            ensure_ascii=False,
                        )
                        conn.execute(
                            """
                            INSERT INTO quarantined_records (
                                arrival_date, state, district, market, commodity,
                                reason, source_dataset_id, ingested_at, raw_payload_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                r["arrival_date"],
                                r["state"],
                                r["district"],
                                r["market"],
                                comm,
                                q_reason,
                                r["source_dataset_id"],
                                now_iso,
                                raw_payload,
                            ),
                        )
                        conn.execute("DELETE FROM market_observations WHERE id = ?", (r["id"],))
                        quarantined_moved += 1
                        quarantined_details.append(
                            {
                                "id": r["id"],
                                "arrival_date": r["arrival_date"],
                                "state": r["state"],
                                "district": r["district"],
                                "market": r["market"],
                                "commodity": comm,
                                "modal_price": modal_val,
                                "reference_median": ref_med,
                                "reason": q_reason,
                            }
                        )
                        continue

                mandi_res = mandis.resolve_mandi(
                    state=str(r["state"]),
                    district=str(r["district"]),
                    market=str(r["market"]),
                    country="India",
                )
                new_market_id = mandi_res.mandi.market_id if (mandi_res.status == "matched" and mandi_res.mandi) else None

                if new_crop_id != r["canonical_crop_id"] or new_market_id != r["canonical_market_id"]:
                    if new_crop_id != r["canonical_crop_id"]:
                        crop_backfilled += 1
                    if new_market_id != r["canonical_market_id"]:
                        market_backfilled += 1
                    conn.execute(
                        """
                        UPDATE market_observations
                        SET canonical_crop_id = ?, canonical_market_id = ?
                        WHERE id = ?
                        """,
                        (new_crop_id, new_market_id, r["id"]),
                    )

            # Synchronize unmapped_markets table against improved registry
            um_rows = conn.execute(
                "SELECT id, country, state, district, market, reason FROM unmapped_markets"
            ).fetchall()
            for um in um_rows:
                m_res = mandis.resolve_mandi(
                    country=str(um["country"]),
                    state=str(um["state"]),
                    district=str(um["district"]),
                    market=str(um["market"]),
                )
                if m_res.status == "matched":
                    conn.execute("DELETE FROM unmapped_markets WHERE id = ?", (um["id"],))
                    unmapped_resolved_removed += 1
                elif m_res.reason and m_res.reason != um["reason"]:
                    conn.execute(
                        "UPDATE unmapped_markets SET reason = ? WHERE id = ?",
                        (m_res.reason, um["id"]),
                    )

        return {
            "baselines_computed": len(baselines),
            "quarantined_reclassified": quarantined_moved,
            "quarantined_details": quarantined_details,
            "crop_ids_updated": crop_backfilled,
            "market_ids_updated": market_backfilled,
            "unmapped_markets_resolved": unmapped_resolved_removed,
        }

    def _build_exact_market_filters(
        self,
        *,
        state: str,
        district: str,
        market: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        canonical_market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Optional[tuple[str, List[object]]]:
        crop_clauses: List[str] = []
        params: List[object] = []

        if canonical_crop_id:
            crop_clauses.append("canonical_crop_id = ?")
            params.append(canonical_crop_id)
        for cname in commodity_names:
            crop_clauses.append("LOWER(commodity) = LOWER(?)")
            params.append(cname)

        if not crop_clauses:
            return None
        crop_sql = "(" + " OR ".join(crop_clauses) + ")"

        if canonical_market_id:
            geo_sql = "(canonical_market_id = ? OR (LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?)))"
            geo_params: List[object] = [canonical_market_id, state, district, market]
        else:
            geo_sql = "(LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?))"
            geo_params = [state, district, market]

        clauses = ["verification_status = 'verified_official'", geo_sql, crop_sql]
        all_params: List[object] = [*geo_params, *params]

        if variety is not None:
            clauses.append("COALESCE(variety, '') = ?")
            all_params.append(variety)
        if grade is not None:
            clauses.append("COALESCE(grade, '') = ?")
            all_params.append(grade)
        if date_from:
            clauses.append("arrival_date >= ?")
            all_params.append(date_from)
        if date_to:
            clauses.append("arrival_date <= ?")
            all_params.append(date_to)

        return " AND ".join(clauses), all_params

    def get_exact_series_variants(
        self,
        *,
        state: str,
        district: str,
        market: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        canonical_market_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[dict]:
        built = self._build_exact_market_filters(
            state=state,
            district=district,
            market=market,
            canonical_crop_id=canonical_crop_id,
            commodity_names=commodity_names,
            canonical_market_id=canonical_market_id,
            date_from=date_from,
            date_to=date_to,
        )
        if not built:
            return []
        where_sql, params = built
        sql = f"""
            SELECT COALESCE(variety, '') AS variety,
                   COALESCE(grade, '') AS grade,
                   COUNT(*) AS observation_count,
                   COUNT(DISTINCT arrival_date) AS date_count,
                   MIN(arrival_date) AS earliest_date,
                   MAX(arrival_date) AS latest_date
            FROM market_observations
            WHERE {where_sql}
            GROUP BY COALESCE(variety, ''), COALESCE(grade, '')
            ORDER BY date_count DESC, observation_count DESC, variety ASC, grade ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def count_exact_market_observations(
        self,
        *,
        state: str,
        district: str,
        market: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        canonical_market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> int:
        built = self._build_exact_market_filters(
            state=state,
            district=district,
            market=market,
            canonical_crop_id=canonical_crop_id,
            commodity_names=commodity_names,
            canonical_market_id=canonical_market_id,
            variety=variety,
            grade=grade,
            date_from=date_from,
            date_to=date_to,
        )
        if not built:
            return 0
        where_sql, params = built
        with self._connect() as conn:
            return int(conn.execute(f"SELECT COUNT(*) FROM market_observations WHERE {where_sql}", params).fetchone()[0])

    def get_exact_market_observations(
        self,
        *,
        state: str,
        district: str,
        market: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        canonical_market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> List[dict]:
        built = self._build_exact_market_filters(
            state=state,
            district=district,
            market=market,
            canonical_crop_id=canonical_crop_id,
            commodity_names=commodity_names,
            canonical_market_id=canonical_market_id,
            variety=variety,
            grade=grade,
            date_from=date_from,
            date_to=date_to,
        )
        if not built:
            return []
        where_sql, params = built

        sql = f"""
            SELECT * FROM market_observations
            WHERE {where_sql}
            ORDER BY arrival_date DESC,
                     CASE WHEN source_dataset_id = '9ef84268-d588-465a-a308-a864a43d0070' THEN 0 ELSE 1 END,
                     id DESC
            LIMIT ? OFFSET ?
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [*params, limit, offset]).fetchall()
            return [dict(r) for r in rows]

    def get_state_observations(
        self,
        *,
        state: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> List[dict]:
        crop_clauses: List[str] = []
        params: List[object] = [state]

        if canonical_crop_id:
            crop_clauses.append("canonical_crop_id = ?")
            params.append(canonical_crop_id)
        for cname in commodity_names:
            crop_clauses.append("LOWER(commodity) = LOWER(?)")
            params.append(cname)

        if not crop_clauses:
            return []
        crop_sql = "(" + " OR ".join(crop_clauses) + ")"
        clauses = ["verification_status = 'verified_official'", "LOWER(state) = LOWER(?)", crop_sql]
        if date_from:
            clauses.append("arrival_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("arrival_date <= ?")
            params.append(date_to)
        where_sql = " AND ".join(clauses)

        sql = f"""
            SELECT * FROM market_observations
            WHERE {where_sql}
            ORDER BY arrival_date DESC,
                     CASE WHEN source_dataset_id = '9ef84268-d588-465a-a308-a864a43d0070' THEN 0 ELSE 1 END,
                     id DESC
            LIMIT ? OFFSET ?
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [*params, limit, offset]).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict:
        with self._connect() as conn:
            obs_count = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            verified_count = conn.execute(
                "SELECT COUNT(*) FROM market_observations WHERE verification_status = 'verified_official'"
            ).fetchone()[0]
            quarantined_count = conn.execute("SELECT COUNT(*) FROM quarantined_records").fetchone()[0]
            rejected_count = conn.execute("SELECT COUNT(*) FROM rejected_records").fetchone()[0]
            unmapped_count = conn.execute("SELECT COUNT(*) FROM unmapped_markets").fetchone()[0]
            span = conn.execute(
                "SELECT MIN(arrival_date) AS earliest, MAX(arrival_date) AS latest FROM market_observations"
            ).fetchone()
            source_rows = conn.execute(
                "SELECT source_dataset_id, COUNT(*) AS cnt FROM market_observations GROUP BY source_dataset_id"
            ).fetchall()
            last_run = conn.execute(
                "SELECT * FROM ingestion_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return {
                "total_observations": obs_count,
                "verified_observations": verified_count,
                "quarantined_records": quarantined_count,
                "rejected_records": rejected_count,
                "unmapped_markets": unmapped_count,
                "earliest_arrival_date": span["earliest"] if span else None,
                "latest_arrival_date": span["latest"] if span else None,
                "source_dataset_counts": {r["source_dataset_id"]: r["cnt"] for r in source_rows},
                "last_ingestion_run": dict(last_run) if last_run else None,
            }

    def check_market_availability(
        self,
        *,
        crop: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        check_date: Optional[str] = None,
        crops: CropRegistry = crop_registry,
        mandis: MandiRegistry = mandi_registry,
    ) -> dict:
        """
        Explicitly distinguish absent observations, uncollected dates, collected-but-missing crop/mandi slices,
        and partially collected date windows without fabricating zero prices.
        """
        with self._connect() as conn:
            total_rows = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            if total_rows == 0:
                return {
                    "availability_status": "NO_OBSERVATION_EXISTS",
                    "partition_status": "not_collected",
                    "reason": "Curated market database contains zero observations.",
                    "observation_count": 0,
                    "is_partial_window": False,
                }

            # Inspect per-date completeness metadata; only unfiltered full-day partitions mark an entire calendar date complete
            date_status_map: Dict[str, dict] = {}
            sub_partition_map: Dict[tuple[str, str, str], dict] = {}
            for part in conn.execute(
                "SELECT * FROM collection_partitions ORDER BY id ASC"
            ).fetchall():
                if part["date_from"] and part["date_from"] == part["date_to"]:
                    st_f = (part["state_filter"] or "").strip().lower()
                    cm_f = (part["commodity_filter"] or "").strip().lower()
                    entry = {
                        "date": part["date_from"],
                        "status": part["status"],
                        "api_total": part["api_total"],
                        "fetched": part["fetched_count"],
                    }
                    if not st_f and not cm_f:
                        date_status_map[part["date_from"]] = entry
                    else:
                        sub_partition_map[(part["date_from"], st_f, cm_f)] = entry
                        date_status_map.setdefault(
                            part["date_from"],
                            {"date": part["date_from"], "status": "failed" if part["status"] == "failed" else "partial"},
                        )
            for run in conn.execute(
                "SELECT id, source_dataset_id, date_completeness_json, window_complete, date_from, date_to FROM ingestion_runs ORDER BY id ASC"
            ).fetchall():
                for entry in _normalize_date_completeness_entries(run["date_completeness_json"]):
                    dt = entry.get("date")
                    raw_status = entry.get("status")
                    if not dt or raw_status not in ("complete", "partial", "failed"):
                        continue
                    is_filtered = _entry_is_subpartition_filtered(entry)
                    eff_status = "partial" if is_filtered and raw_status == "complete" else raw_status
                    if date_status_map.get(dt, {}).get("status") != "complete":
                        date_status_map[dt] = {**entry, "status": eff_status}

            if check_date:
                date_obs_count = conn.execute(
                    "SELECT COUNT(*) FROM market_observations WHERE arrival_date = ?", (check_date,)
                ).fetchone()[0]
                if date_obs_count == 0:
                    dt_state = date_status_map.get(check_date, {}).get("status")
                    if dt_state == "failed":
                        return {
                            "availability_status": "DATE_NOT_COLLECTED",
                            "partition_status": "failed",
                            "reason": f"Collection attempt for date {check_date} failed prior to retrieving observations.",
                            "check_date": check_date,
                            "observation_count": 0,
                            "is_partial_window": False,
                        }
                    if dt_state == "complete":
                        return {
                            "availability_status": "DATE_COLLECTED_COMMODITY_UNAVAILABLE",
                            "partition_status": "source_empty",
                            "reason": f"Source returned zero observations for date {check_date}; absent dates are never treated as zero price.",
                            "check_date": check_date,
                            "observation_count": 0,
                            "is_partial_window": False,
                        }
                    return {
                        "availability_status": "DATE_NOT_COLLECTED",
                        "partition_status": "not_collected",
                        "reason": f"No observations have been collected for date {check_date}. Absent dates are never treated as zero price.",
                        "check_date": check_date,
                        "observation_count": 0,
                        "is_partial_window": False,
                    }

            clauses: List[str] = ["verification_status = 'verified_official'"]
            params: List[Any] = []
            if check_date:
                clauses.append("arrival_date = ?")
                params.append(check_date)

            canonical_market = (
                mandis.resolve_mandi(
                    state=(state or "").strip(),
                    district=(district or "").strip(),
                    market=(market or "").strip(),
                    country="India",
                )
                if state and market
                else None
            )
            if canonical_market and canonical_market.status == "matched" and canonical_market.mandi:
                clauses.append(
                    "(canonical_market_id = ? OR (LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?)))"
                )
                params.extend(
                    [
                        canonical_market.mandi.market_id,
                        state.strip(),
                        (district or "").strip(),
                        market.strip(),
                    ]
                )
            else:
                if state and state.strip():
                    clauses.append("LOWER(state) = LOWER(?)")
                    params.append(state.strip())
                if district and district.strip():
                    clauses.append("LOWER(district) = LOWER(?)")
                    params.append(district.strip())
                if market and market.strip():
                    clauses.append("LOWER(market) = LOWER(?)")
                    params.append(market.strip())
            if crop and crop.strip():
                canonical = crops.resolve_crop(crop)
                if canonical:
                    names = list(canonical.aliases) + list(canonical.official_agmarknet_names)
                    sub = ["canonical_crop_id = ?"]
                    params.append(canonical.crop_id)
                    for nm in names:
                        sub.append("LOWER(commodity) = LOWER(?)")
                        params.append(nm)
                    clauses.append("(" + " OR ".join(sub) + ")")
                else:
                    clauses.append("LOWER(commodity) = LOWER(?)")
                    params.append(crop.strip())

            sql = f"SELECT arrival_date FROM market_observations WHERE {' AND '.join(clauses)} ORDER BY arrival_date DESC"
            matches = [r["arrival_date"] for r in conn.execute(sql, params).fetchall()]

            if not matches:
                if check_date:
                    dt_state = date_status_map.get(check_date, {}).get("status", "partial")
                    return {
                        "availability_status": "DATE_COLLECTED_COMMODITY_UNAVAILABLE",
                        "partition_status": dt_state if dt_state in {"complete", "partial"} else "partial",
                        "reason": f"Date {check_date} has verified observations in database, but none for requested crop/location.",
                        "check_date": check_date,
                        "observation_count": 0,
                        "is_partial_window": dt_state == "partial",
                    }
                return {
                    "availability_status": "NO_OBSERVATION_EXISTS",
                    "partition_status": "not_collected",
                    "reason": "No verified observation matches the requested crop and market criteria.",
                    "observation_count": 0,
                    "is_partial_window": False,
                }

            latest_dt = matches[0]
            st_q = (state or "").strip().lower()
            cm_q = (crop or "").strip().lower()
            sub_info = sub_partition_map.get((latest_dt, st_q, cm_q))
            dt_info = sub_info or date_status_map.get(latest_dt, {})
            is_partial = dt_info.get("status") == "partial"
            if is_partial:
                return {
                    "availability_status": "PARTIAL_DATE_WINDOW",
                    "partition_status": "partial",
                    "reason": f"{len(matches)} verified observation(s) found; latest date {latest_dt} was only partially collected from API.",
                    "latest_arrival_date": latest_dt,
                    "observation_count": len(matches),
                    "is_partial_window": True,
                }
            return {
                "availability_status": "OBSERVATION_AVAILABLE",
                "partition_status": "complete" if dt_info.get("status") == "complete" else "observed",
                "reason": f"{len(matches)} verified observation(s) present.",
                "latest_arrival_date": latest_dt,
                "observation_count": len(matches),
                "is_partial_window": False,
            }

    def get_coverage_summary(
        self,
        *,
        crops: CropRegistry = crop_registry,
        mandis: MandiRegistry = mandi_registry,
        reference_date: Optional[date] = None,
        crop: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        check_date: Optional[str] = None,
    ) -> dict:
        """
        Compute an exact, evidence-backed agricultural coverage audit from SQLite observations.
        Never fills absent dates with synthetic prices.
        """
        today_str = (reference_date or datetime.now(timezone.utc).date()).isoformat()
        historical_id = "35985678-0d79-46b4-9ed6-6f13308a1d24"
        daily_id = "9ef84268-d588-465a-a308-a864a43d0070"

        with self._connect() as conn:
            obs_rows = conn.execute(
                """
                SELECT arrival_date, state, district, market, commodity, canonical_crop_id,
                       canonical_market_id, source_dataset_id, verification_status
                FROM market_observations
                ORDER BY arrival_date ASC
                """
            ).fetchall()
            quarantined_count = conn.execute("SELECT COUNT(*) FROM quarantined_records").fetchone()[0]
            rejected_count = conn.execute("SELECT COUNT(*) FROM rejected_records").fetchone()[0]
            runs = conn.execute("SELECT * FROM ingestion_runs ORDER BY id ASC").fetchall()
            partition_rows = [
                dict(p)
                for p in conn.execute("SELECT * FROM collection_partitions ORDER BY id ASC").fetchall()
            ]

        total_obs = len(obs_rows)
        dates_set = {r["arrival_date"] for r in obs_rows}
        earliest_dt = min(dates_set) if dates_set else None
        latest_dt = max(dates_set) if dates_set else None

        # Source & classification breakdown
        by_source: Dict[str, int] = {}
        hist_obs_count = 0
        daily_obs_count = 0
        live_eligible_rows = 0
        historical_class_rows = 0

        # Geo, crop, mandi, temporal aggregations
        by_state: Dict[str, Dict[str, Any]] = {}
        district_keys: set[tuple[str, str]] = set()
        raw_commodity_counts: Dict[str, int] = {}
        matched_crop_rows = 0
        matched_crop_ids: set[str] = set()
        crop_category_stats: Dict[str, Dict[str, Any]] = {}
        needs_review_commodities: Dict[str, int] = {}
        non_crop_commodities: Dict[str, Dict[str, Any]] = {}
        unmapped_crop_commodities: Dict[str, int] = {}

        mandi_counts: Dict[tuple[str, str, str], int] = {}
        mandi_exact_count = 0
        mandi_alias_count = 0
        mandi_token_count = 0
        mandi_ambiguous: Dict[tuple[str, str, str], str] = {}
        mandi_unresolved: Dict[tuple[str, str, str], dict] = {}
        matched_mandi_ids: set[str] = set()

        yearly_counts: Dict[str, Dict[str, Any]] = {}
        monthly_counts: Dict[str, Dict[str, Any]] = {}
        daily_counts: Dict[str, Dict[str, Any]] = {}

        # Cache per-tuple resolutions for fast summary scan
        crop_cache: Dict[str, dict] = {}
        mandi_cache: Dict[tuple[str, str, str], Any] = {}

        for r in obs_rows:
            arr_dt = r["arrival_date"]
            st = r["state"]
            dist = r["district"]
            mkt = r["market"]
            comm = r["commodity"]
            src_id = r["source_dataset_id"]

            by_source[src_id] = by_source.get(src_id, 0) + 1
            if src_id == historical_id:
                hist_obs_count += 1
                historical_class_rows += 1
            elif src_id == daily_id:
                daily_obs_count += 1
                if arr_dt == today_str:
                    live_eligible_rows += 1
                else:
                    historical_class_rows += 1
            else:
                if arr_dt == today_str:
                    live_eligible_rows += 1
                else:
                    historical_class_rows += 1

            # State / District
            st_norm = st
            st_entry = by_state.setdefault(st_norm, {"observations": 0, "markets": set(), "crops": set()})
            st_entry["observations"] += 1
            st_entry["markets"].add((dist.lower(), mkt.lower()))
            st_entry["crops"].add(comm.lower())
            district_keys.add((st.lower(), dist.lower()))

            # Temporal
            yr = arr_dt[:4]
            mo = arr_dt[:7]
            y_entry = yearly_counts.setdefault(yr, {"observations": 0, "dates": set(), "crops": set(), "markets": set()})
            y_entry["observations"] += 1
            y_entry["dates"].add(arr_dt)
            y_entry["crops"].add(comm.lower())
            y_entry["markets"].add((st.lower(), dist.lower(), mkt.lower()))

            m_entry = monthly_counts.setdefault(mo, {"observations": 0, "dates": set(), "crops": set(), "markets": set()})
            m_entry["observations"] += 1
            m_entry["dates"].add(arr_dt)
            m_entry["crops"].add(comm.lower())
            m_entry["markets"].add((st.lower(), dist.lower(), mkt.lower()))

            d_entry = daily_counts.setdefault(arr_dt, {"observations": 0, "crops": set(), "markets": set()})
            d_entry["observations"] += 1
            d_entry["crops"].add(comm.lower())
            d_entry["markets"].add((st.lower(), dist.lower(), mkt.lower()))

            # Dynamic registry-backed crop coverage
            raw_commodity_counts[comm] = raw_commodity_counts.get(comm, 0) + 1
            if comm not in crop_cache:
                crop_cache[comm] = crops.resolve_agmarknet_commodity(comm)
            c_res = crop_cache[comm]
            c_obj = c_res.get("crop")
            if c_obj is not None:
                matched_crop_ids.add(c_obj.crop_id)
                matched_crop_rows += 1
                cat_entry = crop_category_stats.setdefault(
                    c_obj.category, {"observations": 0, "crops": set()}
                )
                cat_entry["observations"] += 1
                cat_entry["crops"].add(c_obj.crop_id)
                if c_res["status"] == "needs_review":
                    needs_review_commodities[comm] = needs_review_commodities.get(comm, 0) + 1
            elif c_res["status"] == "non_crop":
                nc = non_crop_commodities.setdefault(
                    comm,
                    {"count": 0, "commodity_class": c_res.get("commodity_class"), "category": c_res.get("category")},
                )
                nc["count"] += 1
            elif c_res["status"] == "needs_review":
                needs_review_commodities[comm] = needs_review_commodities.get(comm, 0) + 1
            else:
                unmapped_crop_commodities[comm] = unmapped_crop_commodities.get(comm, 0) + 1

            # Dynamic registry-backed mandi coverage
            mkt_key = (st, dist, mkt)
            mandi_counts[mkt_key] = mandi_counts.get(mkt_key, 0) + 1
            if mkt_key not in mandi_cache:
                mandi_cache[mkt_key] = mandis.resolve_mandi(state=st, district=dist, market=mkt, country="India")
            m_res = mandi_cache[mkt_key]
            if m_res.status == "matched" and m_res.mandi:
                matched_mandi_ids.add(m_res.mandi.market_id)
                if m_res.match_type == "exact":
                    mandi_exact_count += 1
                elif m_res.match_type == "token_order":
                    mandi_token_count += 1
                else:
                    mandi_alias_count += 1
            elif m_res.status == "ambiguous":
                mandi_ambiguous[mkt_key] = m_res.reason
            else:
                mandi_unresolved[mkt_key] = {"state": st, "district": dist, "market": mkt, "reason": m_res.reason}

        # Identify missing calendar days inside observed range (explicitly labeled missing, never filled with prices)
        missing_dates_in_span: List[str] = []
        if earliest_dt and latest_dt:
            cur_d = date.fromisoformat(earliest_dt)
            end_d = date.fromisoformat(latest_dt)
            while cur_d <= end_d:
                iso = cur_d.isoformat()
                if iso not in dates_set:
                    missing_dates_in_span.append(iso)
                cur_d += timedelta(days=1)

        # Completeness analysis across ingestion_runs and collection_partitions
        complete_windows: List[dict] = []
        incomplete_windows: List[dict] = []
        failed_windows: List[dict] = []
        date_window_records: List[dict] = []
        per_date_statuses: Dict[str, str] = {}
        status_rank = {"complete": 3, "partial": 2, "failed": 1}

        for run in runs:
            rdict = dict(run)
            dc_list = _normalize_date_completeness_entries(rdict.get("date_completeness_json"))
            for entry in dc_list:
                date_window_records.append(entry)
                st_val = entry.get("status")
                if st_val == "complete":
                    complete_windows.append(entry)
                elif st_val == "failed":
                    failed_windows.append(entry)
                elif isinstance(st_val, str) and st_val.strip():
                    incomplete_windows.append(entry)
                dt_k = entry.get("date")
                if dt_k and st_val in status_rank:
                    is_filtered = _entry_is_subpartition_filtered(entry)
                    eff_day_status = "partial" if is_filtered and st_val == "complete" else st_val
                    prev_rank = status_rank.get(per_date_statuses.get(dt_k, ""), 0)
                    if status_rank.get(eff_day_status, 0) >= prev_rank:
                        per_date_statuses[dt_k] = eff_day_status
            if not dc_list and (rdict.get("date_from") or rdict.get("date_to")):
                st_val = "failed" if rdict.get("status") not in ("success", "ok") and rdict.get("fetched_count", 0) == 0 else (
                    "complete" if rdict.get("window_complete") else "partial"
                )
                inferred_entry = {
                    "run_id": rdict["id"],
                    "date_from": rdict.get("date_from"),
                    "date_to": rdict.get("date_to"),
                    "status": st_val,
                    "fetched_count": rdict.get("fetched_count", 0),
                }
                date_window_records.append(inferred_entry)
                if st_val == "complete":
                    complete_windows.append(inferred_entry)
                elif st_val == "failed":
                    failed_windows.append(inferred_entry)
                else:
                    incomplete_windows.append(inferred_entry)

        # Ensure every observed DB date appears in per_date_statuses if not already resolved
        for obs_dt in dates_set:
            if obs_dt not in per_date_statuses:
                per_date_statuses[obs_dt] = "partial"

        complete_partitions_count = sum(1 for p in partition_rows if p["status"] == "complete")
        partial_partitions_count = sum(1 for p in partition_rows if p["status"] == "partial")
        failed_partitions_count = sum(1 for p in partition_rows if p["status"] == "failed")

        unresolved_reasons: Dict[str, int] = {}
        for info in mandi_unresolved.values():
            reason_tag = "state_not_in_registry" if "State '" in info["reason"] else (
                "district_not_in_registry" if "District '" in info["reason"] else "market_not_in_district_registry"
            )
            unresolved_reasons[reason_tag] = unresolved_reasons.get(reason_tag, 0) + 1

        summary = {
            "earliest_arrival_date": earliest_dt,
            "latest_arrival_date": latest_dt,
            "total_observations": total_obs,
            "source_breakdown": {
                "historical_resource_observations": hist_obs_count,
                "daily_resource_observations": daily_obs_count,
                "by_source_dataset_id": by_source,
            },
            "classification_summary": {
                "live_market_price_eligible_rows": live_eligible_rows,
                "historical_observation_rows": historical_class_rows,
                "estimated_value_note": "Requests for unsynced mandis inside a covered state resolve dynamically to ESTIMATED_VALUE.",
                "synthetic_demo_fallback_note": "Requests with no verified local or state observation resolve to SYNTHETIC_DEMO_DATA; absent dates never become zero prices.",
            },
            "crop_coverage": {
                "distinct_raw_commodities": len(raw_commodity_counts),
                "matched_canonical_crop_ids": len(matched_crop_ids),
                "matched_observation_rows": matched_crop_rows,
                "needs_review_commodities": needs_review_commodities,
                "non_crop_commodities": non_crop_commodities,
                "unmapped_crop_commodities": unmapped_crop_commodities,
                "category_coverage": [
                    {
                        "category": cat,
                        "observations": info["observations"],
                        "distinct_crops": len(info["crops"]),
                    }
                    for cat, info in sorted(crop_category_stats.items(), key=lambda x: (-x[1]["observations"], x[0]))
                ],
                "top_commodities": [
                    {"commodity": k, "observations": v}
                    for k, v in sorted(raw_commodity_counts.items(), key=lambda x: (-x[1], x[0]))[:25]
                ],
            },
            "mandi_coverage": {
                "distinct_mandis_observed": len(mandi_counts),
                "matched_canonical_mandis": len(matched_mandi_ids),
                "exact_match_rows": mandi_exact_count,
                "alias_match_rows": mandi_alias_count,
                "token_order_match_rows": mandi_token_count,
                "ambiguous_mandis_count": len(mandi_ambiguous),
                "unresolved_mandis_count": len(mandi_unresolved),
                "unresolved_reason_breakdown": unresolved_reasons,
                "top_mandis": [
                    {"state": k[0], "district": k[1], "market": k[2], "observations": v}
                    for k, v in sorted(mandi_counts.items(), key=lambda x: (-x[1], x[0]))[:25]
                ],
            },
            "geography_coverage": {
                "states_count": len(by_state),
                "districts_count": len(district_keys),
                "by_state": [
                    {
                        "state": s_name,
                        "observations": info["observations"],
                        "distinct_markets": len(info["markets"]),
                        "distinct_commodities": len(info["crops"]),
                    }
                    for s_name, info in sorted(by_state.items(), key=lambda x: (-x[1]["observations"], x[0]))
                ],
            },
            "temporal_coverage": {
                "observed_dates_count": len(dates_set),
                "missing_calendar_dates_in_span": missing_dates_in_span,
                "yearly_counts": [
                    {
                        "year": yr,
                        "observations": info["observations"],
                        "distinct_dates": len(info["dates"]),
                        "distinct_commodities": len(info["crops"]),
                        "distinct_markets": len(info["markets"]),
                    }
                    for yr, info in sorted(yearly_counts.items())
                ],
                "monthly_counts": [
                    {
                        "month": mo,
                        "observations": info["observations"],
                        "distinct_dates": len(info["dates"]),
                        "distinct_commodities": len(info["crops"]),
                        "distinct_markets": len(info["markets"]),
                    }
                    for mo, info in sorted(monthly_counts.items())
                ],
                "daily_counts": [
                    {
                        "date": dt,
                        "observations": info["observations"],
                        "distinct_commodities": len(info["crops"]),
                        "distinct_markets": len(info["markets"]),
                    }
                    for dt, info in sorted(daily_counts.items())
                ],
            },
            "date_window_completeness": {
                "complete_windows_count": len(complete_windows),
                "incomplete_windows_count": len(incomplete_windows),
                "failed_windows_count": len(failed_windows),
                "complete_dates_count": sum(1 for v in per_date_statuses.values() if v == "complete"),
                "partial_dates_count": sum(1 for v in per_date_statuses.values() if v == "partial"),
                "failed_dates_count": sum(1 for v in per_date_statuses.values() if v == "failed"),
                "complete_partitions_count": complete_partitions_count,
                "partial_partitions_count": partial_partitions_count,
                "failed_partitions_count": failed_partitions_count,
                "partitions": partition_rows,
                "windows": date_window_records,
            },
            "audit_counts": {
                "quarantined_records": quarantined_count,
                "rejected_records": rejected_count,
                "total_ingestion_runs": len(runs),
            },
        }
        if any([crop, state, district, market, check_date]):
            summary["availability_check"] = self.check_market_availability(
                crop=crop,
                state=state,
                district=district,
                market=market,
                check_date=check_date,
                crops=crops,
                mandis=mandis,
            )
        return summary

    def query_observations(
        self,
        *,
        crop_id: Optional[str] = None,
        canonical_crop_id: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        canonical_market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """Read-only paginated verified agricultural market observations with explicit provenance."""
        clauses = ["verification_status = 'verified_official'"]
        params: List[Any] = []
        if canonical_crop_id is not None and canonical_crop_id.strip():
            clauses.append("canonical_crop_id = ?")
            params.append(canonical_crop_id.strip())
        elif crop_id:
            clauses.append("(canonical_crop_id = ? OR LOWER(commodity) = LOWER(?))")
            params.extend([crop_id.strip().lower(), crop_id.strip()])
        if state:
            clauses.append("LOWER(state) LIKE ?")
            params.append(f"%{state.strip().lower()}%")
        if district:
            clauses.append("LOWER(district) LIKE ?")
            params.append(f"%{district.strip().lower()}%")
        if market and canonical_market_id:
            clauses.append("(canonical_market_id = ? OR LOWER(market) LIKE ?)")
            params.extend([canonical_market_id.strip(), f"%{market.strip().lower()}%"])
        elif market:
            clauses.append("LOWER(market) LIKE ?")
            params.append(f"%{market.strip().lower()}%")
        elif canonical_market_id:
            clauses.append("canonical_market_id = ?")
            params.append(canonical_market_id.strip())
        if variety is not None:
            clauses.append("COALESCE(variety, '') = ?")
            params.append(variety.strip())
        if grade is not None:
            clauses.append("COALESCE(grade, '') = ?")
            params.append(grade.strip())
        if date_from:
            clauses.append("arrival_date >= ?")
            params.append(date_from.strip())
        if date_to:
            clauses.append("arrival_date <= ?")
            params.append(date_to.strip())

        where_sql = " AND ".join(clauses)
        daily_id = "9ef84268-d588-465a-a308-a864a43d0070"
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM market_observations WHERE {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT id, arrival_date, state, district, market, commodity, variety, grade,
                       canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                       price_unit, source_dataset_id, source_name, ingested_at, verification_status
                FROM market_observations
                WHERE {where_sql}
                ORDER BY arrival_date DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

        items = []
        for r in rows:
            d = dict(r)
            d["data_classification"] = (
                "LIVE_MARKET_PRICE" if d["source_dataset_id"] == daily_id else "HISTORICAL_OBSERVATION"
            )
            d["is_synthetic"] = False
            items.append(d)

        total_int = int(total)
        returned_end = offset + len(items)
        has_more = returned_end < total_int
        return {
            "total": total_int,
            "limit": limit,
            "offset": offset,
            "returned_count": len(items),
            "has_more": has_more,
            "next_offset": returned_end if has_more else None,
            "items": items,
        }

    def get_recommended_series(
        self,
        *,
        crops,
        crop: Optional[str] = None,
        limit: int = 8,
    ) -> dict:
        """
        Return verified crop->market coverage and exact best verified market series from
        genuine verified_official observations (plus benchmark crop IDs). Never synthesizes
        data for missing crops or markets.
        """
        bounded_limit = max(1, min(int(limit), 25))
        with self._connect() as conn:
            has_ag_markets = bool(
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agricultural_markets'"
                ).fetchone()
            )
            join_sql = "LEFT JOIN agricultural_markets m ON m.market_id = o.canonical_market_id" if has_ag_markets else ""
            lat_col = "m.lat" if has_ag_markets else "NULL"
            lng_col = "m.lng" if has_ag_markets else "NULL"

            bench_rows = []
            try:
                bench_rows = [
                    str(r[0])
                    for r in conn.execute(
                        "SELECT DISTINCT canonical_crop_id FROM international_commodity_benchmarks WHERE canonical_crop_id IS NOT NULL ORDER BY 1"
                    ).fetchall()
                    if r[0]
                ]
            except sqlite3.OperationalError:
                bench_rows = []

            if crop and crop.strip():
                match_crop = crops.resolve_crop(crop.strip())
                cid = match_crop.crop_id if match_crop else None
                cnames = (
                    list(
                        dict.fromkeys(
                            [match_crop.display_name, *match_crop.aliases, *match_crop.official_agmarknet_names]
                        )
                    )
                    if match_crop
                    else [crop.strip()]
                )
                crop_clauses: List[str] = []
                params: List[object] = []
                if cid:
                    crop_clauses.append("o.canonical_crop_id = ?")
                    params.append(cid)
                for cname in cnames:
                    crop_clauses.append("LOWER(o.commodity) = LOWER(?)")
                    params.append(cname)
                where_crop = "(" + " OR ".join(crop_clauses) + ")"
                rows = conn.execute(
                    f"""
                    SELECT COALESCE(o.canonical_crop_id, LOWER(o.commodity)) AS crop_key,
                           o.commodity,
                           o.state,
                           o.district,
                           o.market,
                           o.canonical_market_id,
                           COALESCE(o.variety, '') AS variety,
                           COALESCE(o.grade, '') AS grade,
                           COUNT(*) AS observation_count,
                           COUNT(DISTINCT o.arrival_date) AS distinct_dates,
                           MIN(o.arrival_date) AS earliest_date,
                           MAX(o.arrival_date) AS latest_date,
                           {lat_col} AS lat,
                           {lng_col} AS lng
                    FROM market_observations o
                    {join_sql}
                    WHERE o.verification_status = 'verified_official'
                      AND {where_crop}
                    GROUP BY crop_key, o.commodity, o.state, o.district, o.market, o.canonical_market_id, COALESCE(o.variety, ''), COALESCE(o.grade, '')
                    ORDER BY distinct_dates DESC, observation_count DESC, latest_date DESC
                    LIMIT ?
                    """,
                    [*params, bounded_limit],
                ).fetchall()
                matches = [
                    {
                        "canonical_crop_id": r["crop_key"],
                        "display_crop": match_crop.display_name if match_crop else r["commodity"],
                        "commodity": r["commodity"],
                        "country": "India",
                        "state": r["state"],
                        "district": r["district"],
                        "market": r["market"],
                        "canonical_market_id": r["canonical_market_id"],
                        "variety": r["variety"],
                        "grade": r["grade"],
                        "observation_count": int(r["observation_count"]),
                        "distinct_dates": int(r["distinct_dates"]),
                        "earliest_date": r["earliest_date"],
                        "latest_date": r["latest_date"],
                        "lat": float(r["lat"]) if r["lat"] is not None else None,
                        "lng": float(r["lng"]) if r["lng"] is not None else None,
                    }
                    for r in rows
                ]
                return {
                    "query_crop": crop.strip(),
                    "canonical_crop_id": cid,
                    "display_crop": match_crop.display_name if match_crop else crop.strip(),
                    "has_verified_data": len(matches) > 0,
                    "has_international_benchmarks": bool(cid and cid in bench_rows),
                    "matches": matches,
                }

            all_rows = conn.execute(
                f"""
                WITH ranked AS (
                    SELECT COALESCE(o.canonical_crop_id, LOWER(o.commodity)) AS crop_key,
                           o.commodity,
                           o.state,
                           o.district,
                           o.market,
                           o.canonical_market_id,
                           COALESCE(o.variety, '') AS variety,
                           COALESCE(o.grade, '') AS grade,
                           COUNT(*) AS observation_count,
                           COUNT(DISTINCT o.arrival_date) AS distinct_dates,
                           MIN(o.arrival_date) AS earliest_date,
                           MAX(o.arrival_date) AS latest_date,
                           {lat_col} AS lat,
                           {lng_col} AS lng,
                           SUM(COUNT(*)) OVER (PARTITION BY COALESCE(o.canonical_crop_id, LOWER(o.commodity))) AS total_observations,
                           COUNT(*) OVER (PARTITION BY COALESCE(o.canonical_crop_id, LOWER(o.commodity))) AS variant_count,
                           ROW_NUMBER() OVER (
                               PARTITION BY COALESCE(o.canonical_crop_id, LOWER(o.commodity))
                               ORDER BY COUNT(DISTINCT o.arrival_date) DESC, COUNT(*) DESC, MAX(o.arrival_date) DESC
                           ) AS rn
                    FROM market_observations o
                    {join_sql}
                    WHERE o.verification_status = 'verified_official'
                    GROUP BY crop_key, o.commodity, o.state, o.district, o.market, o.canonical_market_id, COALESCE(o.variety, ''), COALESCE(o.grade, '')
                )
                SELECT * FROM ranked WHERE rn = 1
                ORDER BY total_observations DESC, distinct_dates DESC, crop_key ASC
                """
            ).fetchall()

            verified_crops = []
            for r in all_rows:
                crop_obj = crops.get_crop(r["crop_key"])
                verified_crops.append(
                    {
                        "canonical_crop_id": r["crop_key"],
                        "display_crop": crop_obj.display_name if crop_obj else r["commodity"],
                        "total_observations": int(r["total_observations"]),
                        "best_series": {
                            "country": "India",
                            "state": r["state"],
                            "district": r["district"],
                            "market": r["market"],
                            "canonical_market_id": r["canonical_market_id"],
                            "variety": r["variety"],
                            "grade": r["grade"],
                            "observation_count": int(r["observation_count"]),
                            "distinct_dates": int(r["distinct_dates"]),
                            "earliest_date": r["earliest_date"],
                            "latest_date": r["latest_date"],
                            "lat": float(r["lat"]) if r["lat"] is not None else None,
                            "lng": float(r["lng"]) if r["lng"] is not None else None,
                        },
                    }
                )
            return {
                "verified_crop_count": len(verified_crops),
                "verified_crops": verified_crops,
                "benchmark_crop_ids": bench_rows,
            }

    def link_verified_agricultural_markets(self, specs: Sequence[dict]) -> dict:
        """
        Deterministically link exact (state, district, market) AGMARKNET records to existing
        agmarknet_verified=1 rows in agricultural_markets and verified LGD/boundary centroids.
        Never uses fuzzy matching and never overwrites unrelated existing links or coordinates.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        linked_markets = []
        total_obs_updated = 0
        total_unmapped_cleared = 0

        with self._write_lock, self._connect() as conn:
            for spec in specs:
                target_market_id = str(spec["target_market_id"]).strip()
                state = str(spec["state"]).strip()
                district = str(spec["district"]).strip()
                market_name = str(spec["market_name"]).strip()
                admin_area_id = spec.get("admin_area_id")

                mkt_row = conn.execute(
                    """
                    SELECT market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                           lat, lng, coordinate_granularity, admin_area_id, agmarknet_verified
                    FROM agricultural_markets
                    WHERE market_id = ?
                      AND country_iso2 = 'IN'
                      AND agmarknet_verified = 1
                      AND LOWER(admin_level_1) = LOWER(?)
                      AND LOWER(admin_level_2) = LOWER(?)
                      AND LOWER(market_name) = LOWER(?)
                    """,
                    (target_market_id, state, district, market_name),
                ).fetchone()
                if not mkt_row:
                    raise ValueError(
                        f"Verified agricultural_markets row not found for {target_market_id} "
                        f"({state}, {district}, {market_name})"
                    )

                coords_updated = False
                resolved_lat = mkt_row["lat"]
                resolved_lng = mkt_row["lng"]
                resolved_gran = mkt_row["coordinate_granularity"]
                resolved_area_id = mkt_row["admin_area_id"]

                if admin_area_id and (resolved_lat is None or resolved_lng is None or resolved_gran == "none"):
                    geom = conn.execute(
                        """
                        SELECT a.area_id, a.official_name, b.centroid_lat, b.centroid_lng, b.source_id, b.is_valid
                        FROM admin_areas a
                        JOIN boundary_geometries b ON b.area_id = a.area_id
                        WHERE a.area_id = ? AND a.country_iso2 = 'IN' AND b.is_valid = 1
                          AND b.centroid_lat IS NOT NULL AND b.centroid_lng IS NOT NULL
                        """,
                        (admin_area_id,),
                    ).fetchone()
                    if not geom:
                        raise ValueError(f"Verified valid boundary centroid missing for admin_area_id={admin_area_id}")
                    resolved_lat = float(geom["centroid_lat"])
                    resolved_lng = float(geom["centroid_lng"])
                    resolved_gran = "district_centroid"
                    resolved_area_id = geom["area_id"]
                    conn.execute(
                        """
                        UPDATE agricultural_markets
                        SET admin_area_id = ?, lat = ?, lng = ?, coordinate_granularity = ?, updated_at = ?
                        WHERE market_id = ? AND (lat IS NULL OR lng IS NULL OR coordinate_granularity = 'none')
                        """,
                        (resolved_area_id, resolved_lat, resolved_lng, resolved_gran, now_iso, target_market_id),
                    )
                    coords_updated = True

                cur_obs = conn.execute(
                    """
                    UPDATE market_observations
                    SET canonical_market_id = ?
                    WHERE canonical_market_id IS NULL
                      AND LOWER(state) = LOWER(?)
                      AND LOWER(district) = LOWER(?)
                      AND LOWER(market) = LOWER(?)
                    """,
                    (target_market_id, state, district, market_name),
                )
                obs_updated = int(cur_obs.rowcount or 0)
                total_obs_updated += obs_updated

                cur_um = conn.execute(
                    """
                    DELETE FROM unmapped_markets
                    WHERE LOWER(country) = 'india'
                      AND LOWER(state) = LOWER(?)
                      AND LOWER(district) = LOWER(?)
                      AND LOWER(market) = LOWER(?)
                    """,
                    (state, district, market_name),
                )
                um_cleared = int(cur_um.rowcount or 0)
                total_unmapped_cleared += um_cleared

                # Keep observation_count accurate for linked markets
                obs_total = conn.execute(
                    "SELECT COUNT(*) FROM market_observations WHERE canonical_market_id = ?",
                    (target_market_id,),
                ).fetchone()[0]
                conn.execute(
                    "UPDATE agricultural_markets SET observation_count = ?, updated_at = ? WHERE market_id = ?",
                    (int(obs_total), now_iso, target_market_id),
                )

                linked_markets.append(
                    {
                        "target_market_id": target_market_id,
                        "state": state,
                        "district": district,
                        "market_name": market_name,
                        "admin_area_id": resolved_area_id,
                        "lat": resolved_lat,
                        "lng": resolved_lng,
                        "coordinate_granularity": resolved_gran,
                        "coords_updated": coords_updated,
                        "observations_backfilled": obs_updated,
                        "total_linked_observations": int(obs_total),
                        "unmapped_entries_cleared": um_cleared,
                    }
                )

        return {
            "markets_processed": len(linked_markets),
            "observations_backfilled": total_obs_updated,
            "unmapped_entries_cleared": total_unmapped_cleared,
            "details": linked_markets,
        }

