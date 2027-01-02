"""
P5.1 Workstream 4 — Safe Online SQLite Backup Compression, Checksumming & Isolated Restore Service.

Guarantees:
- Reuses `services.app_db.backup_sqlite_database` (`sqlite3.Connection.backup()`) so active
  WAL readers and market reads remain completely safe and unblocked.
- Verifies SHA-256 manifests before decompression on restore.
- Strictly prohibits restoring directly over existing files unless explicit isolated paths are used.
- Runs post-restore `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and optional table row-count checks.
"""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
import time
from typing import Any, Dict, Optional

from services.app_db import backup_sqlite_database

_SAFE_TABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def create_verified_compressed_backup(
    src_db_path: Path,
    backup_dir: Path,
    *,
    db_label: str = "agropulse",
    retain_days: int = 30,
) -> Dict[str, Any]:
    """
    Create an online consistent SQLite backup, verify PRAGMA integrity + FK checks,
    compress as `.db.gz`, write `.sha256` manifest, and prune expired archives strictly inside `backup_dir`.
    """
    src = Path(src_db_path).resolve()
    dst_dir = Path(backup_dir).resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)

    safe_label = re.sub(r"[^a-zA-Z0-9_-]+", "_", db_label).strip("_") or "db"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    nonce = f"{time.monotonic_ns() % 100000:05d}"
    raw_db = dst_dir / f"{safe_label}_{stamp}_{nonce}.db"
    gz_path = dst_dir / f"{safe_label}_{stamp}_{nonce}.db.gz"
    sha_path = dst_dir / f"{safe_label}_{stamp}_{nonce}.db.gz.sha256"

    t0 = time.perf_counter()
    try:
        backup_meta = backup_sqlite_database(src, raw_db)
        with raw_db.open("rb") as src_f, gzip.open(gz_path, "wb", compresslevel=6) as gz_f:
            shutil.copyfileobj(src_f, gz_f, length=65536)
    finally:
        if raw_db.exists():
            raw_db.unlink()

    digest = _sha256_file(gz_path)
    sha_path.write_text(f"{digest}  {gz_path.name}\n", encoding="utf-8")

    pruned = 0
    if retain_days >= 0:
        cutoff = time.time() - (retain_days * 86400)
        for item in dst_dir.glob(f"{safe_label}_*.db.gz"):
            if item == gz_path:
                continue
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
                    pruned += 1
                    side_sha = dst_dir / f"{item.name}.sha256"
                    if side_sha.exists():
                        side_sha.unlink()
            except OSError:
                pass

    return {
        "archive_path": str(gz_path),
        "manifest_path": str(sha_path),
        "sha256": digest,
        "source_size_bytes": int(backup_meta["source_size"]),
        "uncompressed_backup_bytes": int(backup_meta["backup_size"]),
        "compressed_bytes": gz_path.stat().st_size,
        "integrity": str(backup_meta["integrity"]),
        "foreign_key_issues": int(backup_meta["foreign_key_issues"]),
        "pruned_expired_archives": pruned,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def verify_sha256_manifest(archive_gz_path: Path, manifest_path: Optional[Path] = None) -> str:
    """Verify `.sha256` manifest matches the compressed backup file byte-for-byte."""
    gz = Path(archive_gz_path).resolve()
    sha_file = Path(manifest_path).resolve() if manifest_path else Path(f"{gz}.sha256")
    if not gz.exists() or not gz.is_file():
        raise FileNotFoundError(f"Backup archive not found: {gz}")
    if not sha_file.exists() or not sha_file.is_file():
        raise FileNotFoundError(f"Backup checksum manifest not found: {sha_file}")

    raw_line = sha_file.read_text(encoding="utf-8").strip()
    expected_hex = raw_line.split()[0].lower() if raw_line else ""
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hex):
        raise ValueError("Invalid SHA-256 manifest format.")
    actual_hex = _sha256_file(gz)
    if actual_hex != expected_hex:
        raise ValueError(f"SHA-256 checksum mismatch: expected {expected_hex}, got {actual_hex}.")
    return actual_hex


def restore_verified_backup_isolated(
    archive_gz_path: Path,
    isolated_target_dir: Path,
    *,
    target_filename: str,
    manifest_path: Optional[Path] = None,
    expected_table: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Restore a compressed SQLite backup strictly into an isolated directory,
    validating SHA-256 before decompression and PRAGMA integrity_check/FK post-restore.
    Never overwrites existing live files at the target path.
    """
    gz = Path(archive_gz_path).resolve()
    dst_dir = Path(isolated_target_dir).resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(target_filename).name
    if not safe_name:
        raise ValueError("target_filename must not be empty.")
    target_db = dst_dir / safe_name
    if target_db.exists():
        raise FileExistsError(f"Refusing to overwrite existing database at isolated target: {target_db}")

    if expected_table is not None and not _SAFE_TABLE_RE.match(expected_table):
        raise ValueError(f"Invalid expected_table identifier: {expected_table!r}")

    t0 = time.perf_counter()
    verified_sha = verify_sha256_manifest(gz, manifest_path=manifest_path)

    tmp_db = dst_dir / f".{safe_name}.restoring"
    try:
        with gzip.open(gz, "rb") as gz_f, tmp_db.open("wb") as out_f:
            shutil.copyfileobj(gz_f, out_f, length=65536)

        conn = sqlite3.connect(f"file:{tmp_db.as_posix()}?mode=ro", uri=True, timeout=15.0)
        try:
            conn.execute("PRAGMA query_only = ON;")
            ok = conn.execute("PRAGMA integrity_check;").fetchall()
            fk = conn.execute("PRAGMA foreign_key_check;").fetchall()
            if ok != [("ok",)]:
                raise RuntimeError(f"Restored DB integrity_check failed: {ok}")
            if fk:
                raise RuntimeError(f"Restored DB foreign_key_check failed: {len(fk)} issue(s)")
            row_count: Optional[int] = None
            if expected_table is not None:
                row_count = int(conn.execute(f"SELECT COUNT(*) FROM {expected_table};").fetchone()[0])
        finally:
            conn.close()

        shutil.move(str(tmp_db), str(target_db))
    finally:
        if tmp_db.exists():
            tmp_db.unlink()

    return {
        "restored_path": str(target_db),
        "sha256_verified": verified_sha,
        "size_bytes": target_db.stat().st_size,
        "integrity": "ok",
        "foreign_key_issues": 0,
        "expected_table": expected_table,
        "row_count": row_count,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
