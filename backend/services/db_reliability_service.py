"""
P5.1 Workstream 1 — Decoupled SQLite Reliability Snapshot & Background Integrity Service.

Guarantees:
- `/health`, `/health/ready`, `/admin/governance/overview`, and `GET /admin/db/reliability`
  NEVER block on synchronous `PRAGMA integrity_check` or `PRAGMA foreign_key_check`.
- Background integrity scans run with single-flight deduplication (`already_running`),
  read-only SQLite URI connections (`?mode=ro`, `PRAGMA query_only = ON`), bounded retry,
  and explicit shutdown interruption handling.
- Snapshot state explicitly distinguishes `NOT_CHECKED`, `RUNNING`, `HEALTHY`, `FAILED`,
  and `STALE`:
  - An expired `HEALTHY` scan becomes `STALE` (`stale=True, fresh=False`), never `HEALTHY`.
  - A `FAILED` scan retains failed outcome/status until a new scan genuinely passes.
- Never leaks local filesystem paths or secrets in snapshot payloads or errors.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, Literal, Optional, Tuple

from services.app_db import AppDatabase, probe_sqlite_state

ReliabilitySnapshotStatus = Literal["NOT_CHECKED", "RUNNING", "HEALTHY", "FAILED", "STALE"]
DEFAULT_SNAPSHOT_TTL_SECONDS = 900.0


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_error_detail(exc: Exception) -> str:
    """Return a concise error descriptor without leaking filesystem paths or secrets."""
    name = type(exc).__name__
    msg = str(exc or "").strip()
    if not msg:
        return name
    lowered = msg.lower()
    if "/" in msg or "\\" in msg or "secret" in lowered or "password" in lowered or "key" in lowered:
        return name
    return f"{name}: {msg[:120]}"


class DatabaseReliabilityService:
    """Coordinates cached SQLite integrity snapshots and deduplicated background scans."""

    def __init__(
        self,
        *,
        app_db_provider: Callable[[], AppDatabase],
        market_db_path_provider: Callable[[], Path],
        snapshot_ttl_seconds: Optional[float] = None,
        auto_scan_interval_seconds: Optional[float] = None,
        probe_app_fn: Optional[Callable[[AppDatabase], dict]] = None,
        probe_market_fn: Optional[Callable[[Path], dict]] = None,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._get_app_db = app_db_provider
        self._get_market_db_path = market_db_path_provider
        self._probe_app_fn = probe_app_fn or (lambda db: db.get_reliability_status())
        self._probe_market_fn = probe_market_fn or probe_sqlite_state
        self._monotonic = monotonic_fn

        raw_ttl = (
            snapshot_ttl_seconds
            if snapshot_ttl_seconds is not None
            else float(os.getenv("DB_RELIABILITY_SNAPSHOT_TTL_SECONDS", str(DEFAULT_SNAPSHOT_TTL_SECONDS)))
        )
        self.snapshot_ttl_seconds = max(0.01, float(raw_ttl))

        raw_interval = (
            auto_scan_interval_seconds
            if auto_scan_interval_seconds is not None
            else float(os.getenv("DB_RELIABILITY_INTERVAL_SECONDS", "0"))
        )
        self.auto_scan_interval_seconds = max(0.0, float(raw_interval))

        self._lock = threading.RLock()
        self._scheduler_stop_event = threading.Event()
        self._active_cancel_event: Optional[threading.Event] = None
        self._scan_done_event = threading.Event()
        self._scan_done_event.set()
        self._worker_thread: Optional[threading.Thread] = None
        self._scheduler_thread: Optional[threading.Thread] = None

        self._scan_in_progress: bool = False
        self._current_trigger_source: Optional[str] = None
        self._current_target_sig: Optional[Tuple[str, str]] = None

        self._target_sig: Optional[Tuple[str, str]] = None
        self._last_attempted_at: Optional[str] = None
        self._last_completed_at: Optional[str] = None
        self._last_succeeded_at: Optional[str] = None
        self._last_completed_mono: Optional[float] = None
        self._last_duration_ms: Optional[float] = None
        self._last_outcome: Optional[Literal["HEALTHY", "FAILED"]] = None
        self._last_trigger_source: Optional[str] = None
        self._last_error: Optional[str] = None
        self._last_app_integrity: Optional[dict] = None
        self._last_market_integrity: Optional[dict] = None

    def _resolve_target_signature(self) -> Tuple[AppDatabase, Path, Tuple[str, str]]:
        app_db = self._get_app_db()
        market_path = Path(self._get_market_db_path())
        app_sig = str(Path(app_db.db_path).resolve(strict=False))
        market_sig = str(market_path.resolve(strict=False))
        return app_db, market_path, (app_sig, market_sig)

    def probe_app_fast(self) -> Dict[str, Any]:
        """Lightweight read-only app SQLite check (zero PRAGMA integrity_check)."""
        app_db = self._get_app_db()
        try:
            return app_db.get_lightweight_status()
        except Exception as exc:
            return {
                "ready": False,
                "journal_mode": "unknown",
                "schema_version": 0,
                "wal_size_bytes": 0,
                "error": type(exc).__name__,
            }

    def probe_market_fast(self) -> Dict[str, Any]:
        """Lightweight read-only market SQLite check (zero PRAGMA integrity_check)."""
        target = Path(self._get_market_db_path())
        try:
            resolved = target.resolve()
            if not resolved.exists() or not resolved.is_file():
                return {"database_ready": False, "database_error": "Database file unavailable.", "journal_mode": None}
            if resolved.stat().st_size == 0:
                return {"database_ready": False, "database_error": "Database file is empty.", "journal_mode": None}
            conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=2.0)
            try:
                conn.execute("PRAGMA query_only = ON;")
                jm_row = conn.execute("PRAGMA journal_mode;").fetchone()
                conn.execute("SELECT 1 FROM market_observations LIMIT 1;").fetchone()
                jm = str(jm_row[0]).lower() if jm_row else "unknown"
            finally:
                conn.close()
            return {"database_ready": True, "database_error": None, "journal_mode": jm}
        except Exception as exc:
            return {"database_ready": False, "database_error": type(exc).__name__, "journal_mode": None}

    def get_snapshot(self) -> Dict[str, Any]:
        """
        Return the current cached reliability snapshot without triggering or waiting on a scan.
        Target-aware: if the active DB paths changed after a scan, reports `NOT_CHECKED`.
        """
        _, _, current_sig = self._resolve_target_signature()
        now_mono = self._monotonic()

        with self._lock:
            same_completed_target = self._target_sig == current_sig and self._last_completed_mono is not None
            same_running_target = self._scan_in_progress and self._current_target_sig == current_sig
            scan_state: Literal["IDLE", "RUNNING"] = "RUNNING" if same_running_target else "IDLE"

            if not same_completed_target:
                status: ReliabilitySnapshotStatus = "RUNNING" if same_running_target else "NOT_CHECKED"
                return {
                    "status": status,
                    "scan_state": scan_state,
                    "fresh": False,
                    "stale": False,
                    "ttl_seconds": self.snapshot_ttl_seconds,
                    "age_seconds": None,
                    "last_attempted_at": self._last_attempted_at if same_running_target else None,
                    "last_completed_at": None,
                    "last_succeeded_at": None,
                    "last_outcome": None,
                    "last_duration_ms": None,
                    "trigger_source": self._current_trigger_source if same_running_target else None,
                    "error": None,
                    "app_db_integrity": None,
                    "market_db_integrity": None,
                    "checks_executed_on_request": False,
                }

            age_seconds = round(max(0.0, now_mono - float(self._last_completed_mono or now_mono)), 3)
            is_expired = age_seconds > self.snapshot_ttl_seconds

            if self._last_outcome == "FAILED":
                # Failed outcome never becomes STALE or HEALTHY until a new scan succeeds cleanly.
                status = "RUNNING" if same_running_target else "FAILED"
                fresh = False
                stale = False
            elif same_running_target:
                status = "RUNNING"
                fresh = not is_expired
                stale = is_expired
            elif is_expired:
                status = "STALE"
                fresh = False
                stale = True
            else:
                status = "HEALTHY"
                fresh = True
                stale = False

            return {
                "status": status,
                "scan_state": scan_state,
                "fresh": fresh,
                "stale": stale,
                "ttl_seconds": self.snapshot_ttl_seconds,
                "age_seconds": age_seconds,
                "last_attempted_at": self._last_attempted_at,
                "last_completed_at": self._last_completed_at,
                "last_succeeded_at": self._last_succeeded_at,
                "last_outcome": self._last_outcome,
                "last_duration_ms": self._last_duration_ms,
                "trigger_source": (
                    self._current_trigger_source if same_running_target else self._last_trigger_source
                ),
                "error": self._last_error,
                "app_db_integrity": dict(self._last_app_integrity) if self._last_app_integrity else None,
                "market_db_integrity": dict(self._last_market_integrity) if self._last_market_integrity else None,
                "checks_executed_on_request": False,
            }

    def get_admin_reliability_payload(self) -> Dict[str, Any]:
        """
        Fast `/admin/db/reliability` payload combining lightweight live probes
        with cached snapshot integrity findings (never runs `PRAGMA integrity_check`).
        """
        app_fast = self.probe_app_fast()
        market_fast = self.probe_market_fast()
        snap = self.get_snapshot()

        app_snap = snap.get("app_db_integrity") or {}
        market_snap = snap.get("market_db_integrity") or {}

        return {
            "app_db": {
                "journal_mode": app_fast.get("journal_mode", "unknown"),
                "schema_version": app_fast.get("schema_version", 0),
                "integrity": app_snap.get("integrity"),
                "foreign_key_issues": app_snap.get("foreign_key_issues"),
                "wal_size_bytes": app_fast.get("wal_size_bytes", 0),
            },
            "market_db": {
                "journal_mode": market_fast.get("journal_mode"),
                "integrity": market_snap.get("integrity"),
                "foreign_key_issues": market_snap.get("foreign_key_issues"),
            },
            "snapshot": snap,
        }

    def trigger_background_scan(self, *, source: str = "manual") -> Dict[str, Any]:
        """
        Schedule a background SQLite integrity scan with single-flight deduplication.
        Returns immediately without blocking on the integrity check.
        """
        app_db, market_path, target_sig = self._resolve_target_signature()
        with self._lock:
            if self._scan_in_progress:
                return {
                    "started": False,
                    "already_running": True,
                    "snapshot": self.get_snapshot(),
                }

            cancel_event = threading.Event()
            self._active_cancel_event = cancel_event
            self._scan_in_progress = True
            self._current_trigger_source = source
            self._current_target_sig = target_sig
            self._last_attempted_at = _now_utc_iso()
            self._scan_done_event.clear()

            worker = threading.Thread(
                name="agropulse-db-reliability-scan",
                target=self._run_scan_worker,
                args=(app_db, market_path, target_sig, source, cancel_event),
                daemon=True,
            )
            self._worker_thread = worker
            worker.start()

            return {
                "started": True,
                "already_running": False,
                "snapshot": self.get_snapshot(),
            }

    def _run_scan_worker(
        self,
        app_db: AppDatabase,
        market_path: Path,
        target_sig: Tuple[str, str],
        source: str,
        cancel_event: threading.Event,
    ) -> None:
        t0 = time.perf_counter()
        app_res: Optional[dict] = None
        market_res: Optional[dict] = None
        outcome: Literal["HEALTHY", "FAILED"] = "FAILED"
        err_msg: Optional[str] = None

        try:
            if cancel_event.is_set():
                raise RuntimeError("ScanInterruptedOnShutdown")

            raw_app = self._probe_app_fn(app_db)
            app_res = {
                "integrity": str(raw_app.get("integrity", "unknown")).lower(),
                "foreign_key_issues": int(raw_app.get("foreign_key_issues") or 0),
                "journal_mode": str(raw_app.get("journal_mode", "unknown")).lower(),
                "schema_version": int(raw_app.get("schema_version") or 0),
            }

            if cancel_event.is_set():
                raise RuntimeError("ScanInterruptedOnShutdown")

            raw_market = self._probe_market_fn(market_path)
            market_exists = bool(raw_market.get("exists", raw_market.get("integrity") is not None))
            market_fk = raw_market.get("foreign_key_issues")
            market_res = {
                "exists": market_exists,
                "integrity": (
                    str(raw_market.get("integrity")).lower()
                    if raw_market.get("integrity") is not None
                    else None
                ),
                "foreign_key_issues": int(market_fk) if market_fk is not None else None,
                "journal_mode": raw_market.get("journal_mode"),
            }

            if cancel_event.is_set():
                raise RuntimeError("ScanInterruptedOnShutdown")

            app_ok = app_res["integrity"] == "ok" and app_res["foreign_key_issues"] == 0
            market_ok = (
                market_exists
                and market_res["integrity"] == "ok"
                and market_res["foreign_key_issues"] == 0
            )
            if app_ok and market_ok:
                outcome = "HEALTHY"
                err_msg = None
            else:
                outcome = "FAILED"
                problems = []
                if not app_ok:
                    problems.append(
                        f"app_db(integrity={app_res['integrity']},fk={app_res['foreign_key_issues']})"
                    )
                if not market_ok:
                    problems.append(
                        f"market_db(exists={market_exists},integrity={market_res['integrity']},fk={market_res['foreign_key_issues']})"
                    )
                err_msg = "; ".join(problems)
        except Exception as exc:
            outcome = "FAILED"
            err_msg = _sanitize_error_detail(exc)
        finally:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            completed_iso = _now_utc_iso()
            completed_mono = self._monotonic()
            with self._lock:
                self._target_sig = target_sig
                self._last_completed_at = completed_iso
                self._last_completed_mono = completed_mono
                self._last_duration_ms = duration_ms
                self._last_outcome = outcome
                self._last_trigger_source = source
                self._last_error = err_msg
                self._last_app_integrity = app_res if outcome == "HEALTHY" or app_res else {"integrity": "failed"}
                self._last_market_integrity = (
                    market_res if outcome == "HEALTHY" or market_res else {"integrity": "failed"}
                )
                if outcome == "HEALTHY":
                    self._last_succeeded_at = completed_iso
                self._scan_in_progress = False
                self._current_trigger_source = None
                self._current_target_sig = None
                self._worker_thread = None
                if self._active_cancel_event is cancel_event:
                    self._active_cancel_event = None
                self._scan_done_event.set()

    def wait_for_scan(self, timeout_seconds: float = 10.0) -> bool:
        """Bounded helper for tests / shutdown verification to await active scan completion."""
        return self._scan_done_event.wait(timeout=timeout_seconds)

    def _scheduler_loop(self) -> None:
        while not self._scheduler_stop_event.wait(timeout=self.auto_scan_interval_seconds):
            self.trigger_background_scan(source="scheduled_background")

    def start(self) -> None:
        """Initialize lifecycle hooks; optional startup scan controlled by env flag."""
        with self._lock:
            self._scheduler_stop_event.clear()
            startup_enabled = os.getenv("DB_RELIABILITY_STARTUP_SCAN", "false").strip().lower() in {
                "1",
                "true",
                "yes",
            }
            if startup_enabled:
                self.trigger_background_scan(source="startup")
            if self.auto_scan_interval_seconds > 0 and (
                self._scheduler_thread is None or not self._scheduler_thread.is_alive()
            ):
                sched = threading.Thread(
                    name="agropulse-db-reliability-scheduler",
                    target=self._scheduler_loop,
                    daemon=True,
                )
                self._scheduler_thread = sched
                sched.start()

    def shutdown(self, timeout_seconds: float = 2.0) -> None:
        """Gracefully stop background scheduler and await any in-flight scan boundedly."""
        self._scheduler_stop_event.set()
        with self._lock:
            if self._active_cancel_event is not None:
                self._active_cancel_event.set()
            worker = self._worker_thread
            sched = self._scheduler_thread
            self._scheduler_thread = None
        if sched is not None and sched.is_alive():
            sched.join(timeout=min(1.0, timeout_seconds))
        if worker is not None and worker.is_alive():
            worker.join(timeout=timeout_seconds)
