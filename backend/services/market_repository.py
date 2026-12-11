from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from typing import Dict, Iterator, List, Optional, Sequence

from services.market_validator import (
    QuarantinedMarketRecord,
    RejectedMarketRecord,
    ValidatedMarketRecord,
)


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "agropulse_market.db"


def get_market_db_path() -> Path:
    configured = os.getenv("MARKET_DB_PATH", "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_DB_PATH


class MarketRepository:
    """SQLite-backed curated agricultural market-price repository with provenance audit trails."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else get_market_db_path()
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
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
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE ingestion_runs ADD COLUMN {col_name} {col_def};")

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

        with self._connect() as conn:
            for rec in records:
                if not (0.0 < rec.min_price <= rec.modal_price <= rec.max_price):
                    # Defensive guard: invalid records must never enter or overwrite verified rows
                    continue

                existing = conn.execute(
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
                    inserted += 1
                else:
                    # Never overwrite verified observations with unverified records
                    if existing["verification_status"] == "verified_official" and rec.verification_status != "verified_official":
                        duplicates += 1
                        continue

                    same_values = (
                        float(existing["min_price"]) == rec.min_price
                        and float(existing["max_price"]) == rec.max_price
                        and float(existing["modal_price"]) == rec.modal_price
                        and existing["verification_status"] == rec.verification_status
                    )
                    if same_values:
                        duplicates += 1
                        continue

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
                    updated += 1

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

        return {
            "inserted": inserted,
            "updated": updated,
            "duplicates": duplicates,
            "quarantined": len(quarantined),
            "rejected": len(rejected),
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
                    date_from, date_to, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    error_message,
                ),
            )
            return int(cur.lastrowid)

    def get_exact_market_observations(
        self,
        *,
        state: str,
        district: str,
        market: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        canonical_market_id: Optional[str] = None,
        limit: int = 365,
    ) -> List[dict]:
        crop_clauses: List[str] = []
        params: List[object] = []

        if canonical_crop_id:
            crop_clauses.append("canonical_crop_id = ?")
            params.append(canonical_crop_id)
        for cname in commodity_names:
            crop_clauses.append("LOWER(commodity) = LOWER(?)")
            params.append(cname)

        if not crop_clauses:
            return []
        crop_sql = "(" + " OR ".join(crop_clauses) + ")"

        if canonical_market_id:
            geo_sql = "(canonical_market_id = ? OR (LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?)))"
            geo_params: List[object] = [canonical_market_id, state, district, market]
        else:
            geo_sql = "(LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?))"
            geo_params = [state, district, market]

        sql = f"""
            SELECT * FROM market_observations
            WHERE verification_status = 'verified_official'
              AND {geo_sql}
              AND {crop_sql}
            ORDER BY arrival_date DESC,
                     CASE WHEN source_dataset_id = '9ef84268-d588-465a-a308-a864a43d0070' THEN 0 ELSE 1 END,
                     id DESC
            LIMIT ?
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [*geo_params, *params, limit]).fetchall()
            return [dict(r) for r in rows]

    def get_state_observations(
        self,
        *,
        state: str,
        canonical_crop_id: Optional[str] = None,
        commodity_names: Sequence[str] = (),
        limit: int = 365,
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

        sql = f"""
            SELECT * FROM market_observations
            WHERE verification_status = 'verified_official'
              AND LOWER(state) = LOWER(?)
              AND {crop_sql}
            ORDER BY arrival_date DESC,
                     CASE WHEN source_dataset_id = '9ef84268-d588-465a-a308-a864a43d0070' THEN 0 ELSE 1 END,
                     id DESC
            LIMIT ?
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [*params, limit]).fetchall()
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

