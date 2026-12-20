"""Phase 3E.13 reproducible isolated staging WAL migration, backup/restore, security, and performance validator.

Strict boundaries:
- NEVER modifies production backend/data/agropulse_market.db, .joblib files, or backend/.env.
- Uses sqlite3.Connection.backup() (never raw cp) to create isolated WAL staging copy in TemporaryDirectory.
- Simulates off-host encrypted backup storage strictly in isolated local staging backup folder (rehearsal_local).
- Serves built frontend/dist over loopback static SPA server to validate real frontend->backend CORS & asset hygiene.
"""

from __future__ import annotations

import concurrent.futures
from contextlib import closing
import ctypes
from ctypes import wintypes
import functools
import gzip
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import socketserver
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

PHASE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PHASE_DIR.parents[1]
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
PROD_DB = BACKEND_DIR / "data" / "agropulse_market.db"
MODEL_DIR = BACKEND_DIR / "models"
PYTHON_EXE = Path(sys.executable)

SAMPLE_MARKET = "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc"
SAMPLE_CROP = "wheat"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return round(ordered[f], 3)
    return round(ordered[f] + (ordered[c] - ordered[f]) * (k - f), 3)


def summarize(lats_ms: List[float], statuses: List[int], wall_ms: float) -> Dict[str, Any]:
    ok_cnt = sum(1 for s in statuses if 200 <= s < 300)
    fail_cnt = len(statuses) - ok_cnt
    dist: Dict[str, int] = {}
    for s in statuses:
        dist[str(s)] = dist.get(str(s), 0) + 1
    return {
        "request_count": len(statuses),
        "successful_requests": ok_cnt,
        "failed_requests": fail_cnt,
        "error_rate_pct": round((fail_cnt / len(statuses) * 100.0) if statuses else 0.0, 3),
        "p50_ms": percentile(lats_ms, 50),
        "p95_ms": percentile(lats_ms, 95),
        "p99_ms": percentile(lats_ms, 99),
        "max_ms": round(max(lats_ms), 3) if lats_ms else 0.0,
        "mean_ms": round(statistics.mean(lats_ms), 3) if lats_ms else 0.0,
        "wall_time_ms": round(wall_ms, 3),
        "throughput_rps": round((len(statuses) / (wall_ms / 1000.0)) if wall_ms > 0 else 0.0, 2),
        "http_statuses": dist,
    }


def get_win_process_rss_and_cpu(pid: int) -> Dict[str, Optional[float]]:
    if os.name != "nt":
        return {"rss_mb": None, "peak_rss_mb": None, "cpu_seconds": None}

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    # Include child process(es) spawned by Python venv launcher shim
    pids = {pid}
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if snap and snap != -1:
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            children: List[Tuple[int, int]] = []
            while ok:
                children.append((int(pe.th32ProcessID), int(pe.th32ParentProcessID)))
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
            changed = True
            while changed:
                changed = False
                for cpid, ppid in children:
                    if ppid in pids and cpid not in pids:
                        pids.add(cpid)
                        changed = True
        finally:
            k32.CloseHandle(snap)

    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010
    total_rss = 0
    total_peak = 0
    total_cpu = 0.0
    measured = 0
    for target_pid in sorted(pids):
        handle = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, target_pid)
        if not handle:
            continue
        try:
            measured += 1
            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                total_rss += int(pmc.WorkingSetSize)
                total_peak += int(pmc.PeakWorkingSetSize)
            creation = wintypes.FILETIME()
            exit_t = wintypes.FILETIME()
            kernel_t = wintypes.FILETIME()
            user_t = wintypes.FILETIME()
            if k32.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_t), ctypes.byref(kernel_t), ctypes.byref(user_t)):
                k_100ns = (kernel_t.dwHighDateTime << 32) | kernel_t.dwLowDateTime
                u_100ns = (user_t.dwHighDateTime << 32) | user_t.dwLowDateTime
                total_cpu += (k_100ns + u_100ns) / 1e7
        finally:
            k32.CloseHandle(handle)

    if measured == 0:
        return {"rss_mb": None, "peak_rss_mb": None, "cpu_seconds": None}
    return {
        "process_tree_count": len(pids),
        "rss_mb": round(total_rss / (1024 * 1024), 2),
        "peak_rss_mb": round(total_peak / (1024 * 1024), 2),
        "cpu_seconds": round(total_cpu, 3),
    }


def http_req(
    host: str,
    port: int,
    method: str,
    path: str,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
) -> Tuple[int, float, Dict[str, str], bytes]:
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        body = resp.read()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, elapsed_ms, resp_headers, body
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000.0, {}, b""
    finally:
        conn.close()


class _SpaStaticHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        clean_path = self.path.split("?", 1)[0]
        candidate = Path(self.directory) / clean_path.lstrip("/")
        if clean_path != "/" and not clean_path.startswith("/assets/") and not candidate.exists():
            self.path = "/index.html"
        super().do_GET()


def start_spa_preview_server(dist_dir: Path, port: int) -> Tuple[socketserver.ThreadingTCPServer, threading.Thread]:
    handler = functools.partial(_SpaStaticHandler, directory=str(dist_dir))
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, t


def start_staging_uvicorn(
    *,
    port: int,
    db_path: Path,
    models_dir: Path,
    allowed_origins: List[str],
    admin_key: str,
    secret_key: str,
) -> Tuple[subprocess.Popen[str], float]:
    env = os.environ.copy()
    env["ENV"] = "staging"
    env["MARKET_DB_PATH"] = str(db_path)
    env["MODEL_STORAGE_PATH"] = str(models_dir)
    env["ALLOWED_ORIGINS"] = json.dumps(allowed_origins)
    env["ADMIN_API_KEY"] = admin_key
    env["SECRET_KEY"] = secret_key
    env["ENABLE_API_DOCS"] = "false"
    env["LOG_LEVEL"] = "INFO"

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        [
            str(PYTHON_EXE),
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--workers",
            "1",
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.perf_counter() + 45.0
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=5)
            raise RuntimeError(f"Staging Uvicorn exited early (rc={proc.returncode}): {err[:600]}")
        st, _, _, body = http_req("127.0.0.1", port, "GET", "/health/ready", timeout=2.0)
        if st == 200:
            return proc, round((time.perf_counter() - t0) * 1000.0, 3)
        time.sleep(0.15)
    proc.terminate()
    raise TimeoutError("Timed out waiting for staging Uvicorn /health/ready.")


def stop_uvicorn(proc: subprocess.Popen[str]) -> float:
    t0 = time.perf_counter()
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    return round((time.perf_counter() - t0) * 1000.0, 3)


def run_staging_wal_migration_and_backup_rehearsal(
    staging_db: Path,
    backup_dir: Path,
) -> Dict[str, Any]:
    # 1. Source inspection before migration
    src_sha = sha256_file(PROD_DB)
    with closing(sqlite3.connect(f"file:{PROD_DB.resolve().as_posix()}?mode=ro", uri=True)) as pconn:
        src_counts = {
            t: pconn.execute(f"SELECT COUNT(*) FROM {t};").fetchone()[0]
            for t in ("market_observations", "crop_registry_catalog", "agricultural_markets", "admin_areas", "world_countries")
        }
        src_integ = [list(r) for r in pconn.execute("PRAGMA integrity_check;").fetchall()]
        src_fk = [list(r) for r in pconn.execute("PRAGMA foreign_key_check;").fetchall()]

    # 2. Consistent SQLite online backup clone (NEVER raw cp)
    t_clone = time.perf_counter()
    with closing(sqlite3.connect(f"file:{PROD_DB.resolve().as_posix()}?mode=ro", uri=True, timeout=15.0)) as src:
        with closing(sqlite3.connect(staging_db)) as dst:
            src.backup(dst)
    clone_ms = round((time.perf_counter() - t_clone) * 1000.0, 3)
    pre_mig_sha = sha256_file(staging_db)

    # 3. Migrate staging copy ONLY to WAL + synchronous=NORMAL
    with closing(sqlite3.connect(staging_db, timeout=15.0)) as mconn:
        mconn.execute("PRAGMA busy_timeout = 15000;")
        new_mode = mconn.execute("PRAGMA journal_mode = WAL;").fetchone()[0]
        mconn.execute("PRAGMA synchronous = NORMAL;")
        sync_val = mconn.execute("PRAGMA synchronous;").fetchone()[0]

    # 4. Concurrent reads + controlled staging write + WAL/SHM observation + online backup during reads
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from services.statistical_forecast_service import StatisticalForecastService

    svc = StatisticalForecastService(db_path=staging_db, cache_ttl_seconds=0.0)
    read_durs: List[float] = []
    read_errors: List[str] = []
    stop_flag = threading.Event()
    lock = threading.Lock()
    wal_shm_seen_during_load = {"wal_exists": False, "shm_exists": False}

    def reader() -> None:
        while not stop_flag.is_set():
            t0 = time.perf_counter()
            try:
                svc.get_series_forecasts(
                    market_id=SAMPLE_MARKET,
                    crop_id=SAMPLE_CROP,
                    variety="Dara",
                    grade="FAQ",
                    horizons=[1, 3, 7],
                )
                with lock:
                    read_durs.append((time.perf_counter() - t0) * 1000.0)
                    wal_shm_seen_during_load["wal_exists"] = wal_shm_seen_during_load["wal_exists"] or Path(f"{staging_db}-wal").exists()
                    wal_shm_seen_during_load["shm_exists"] = wal_shm_seen_during_load["shm_exists"] or Path(f"{staging_db}-shm").exists()
            except Exception as exc:
                with lock:
                    read_errors.append(str(exc))

    readers = [threading.Thread(target=reader, daemon=True) for _ in range(8)]
    for r in readers:
        r.start()

    # Controlled write transaction in WAL mode
    t_wr = time.perf_counter()
    with closing(sqlite3.connect(staging_db, timeout=15.0)) as wconn:
        wconn.execute("PRAGMA busy_timeout = 15000;")
        with wconn:
            wconn.execute(
                """
                INSERT INTO market_observations (
                    source_dataset_id, source_name, arrival_date, state, district, market,
                    commodity, variety, grade, canonical_crop_id, canonical_market_id,
                    min_price, max_price, modal_price, price_unit, verification_status, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "35985678-0d79-46b4-9ed6-6f13308a1d24",
                    "phase_3e13_staging_wal_rehearsal",
                    "2026-12-19",
                    "Uttar Pradesh",
                    "Lucknow",
                    "Banthara APMC",
                    "Wheat",
                    "Dara",
                    "FAQ",
                    "wheat",
                    SAMPLE_MARKET,
                    2510.0,
                    2590.0,
                    2555.0,
                    "INR/quintal",
                    "verified_official",
                    "2026-12-20T00:00:00+00:00",
                ),
            )
    write_ms = round((time.perf_counter() - t_wr) * 1000.0, 3)

    # Active-reader online backup + gzip + sha256 into local rehearsal folder
    backup_dir.mkdir(parents=True, exist_ok=True)
    raw_backup = backup_dir / "agropulse_market_staging_rehearsal.db"
    gz_backup = backup_dir / "agropulse_market_staging_rehearsal.db.gz"

    tb0 = time.perf_counter()
    with closing(sqlite3.connect(f"file:{staging_db.as_posix()}?mode=ro", uri=True, timeout=15.0)) as src:
        src.execute("PRAGMA busy_timeout = 15000;")
        with closing(sqlite3.connect(raw_backup)) as dst:
            src.backup(dst)
    online_backup_ms = round((time.perf_counter() - tb0) * 1000.0, 3)

    stop_flag.set()
    for r in readers:
        r.join(timeout=5)

    with raw_backup.open("rb") as f_in, gzip.open(gz_backup, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_backup.unlink()
    gz_sha = sha256_file(gz_backup)

    # Restore backup to second isolated DB & verify
    restored_db = backup_dir / "restored_staging_verify.db"
    tr0 = time.perf_counter()
    assert sha256_file(gz_backup) == gz_sha
    with gzip.open(gz_backup, "rb") as f_in, restored_db.open("wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    with closing(sqlite3.connect(restored_db)) as rconn:
        restored_integ = [list(r) for r in rconn.execute("PRAGMA integrity_check;").fetchall()]
        restored_fk = [list(r) for r in rconn.execute("PRAGMA foreign_key_check;").fetchall()]
        restored_obs = rconn.execute("SELECT COUNT(*) FROM market_observations;").fetchone()[0]
    restore_ms = round((time.perf_counter() - tr0) * 1000.0, 3)

    # Verify source production DB hash remained 100% unchanged
    assert sha256_file(PROD_DB) == src_sha

    return {
        "source_prod_sha256": src_sha,
        "source_counts": src_counts,
        "source_integrity": src_integ,
        "source_foreign_keys": src_fk,
        "online_clone_ms": clone_ms,
        "pre_migration_clone_sha256": pre_mig_sha,
        "staging_journal_mode": new_mode,
        "staging_synchronous": sync_val,
        "wal_shm_observed_during_load": wal_shm_seen_during_load,
        "concurrent_reads_during_migration_test": len(read_durs),
        "concurrent_read_errors": read_errors,
        "controlled_write_ms": write_ms,
        "online_backup_during_readers_ms": online_backup_ms,
        "backup_archive_mode": "rehearsal_local",
        "backup_gz_size_bytes": gz_backup.stat().st_size,
        "backup_gz_sha256": gz_sha,
        "restore_and_verify_ms": restore_ms,
        "restored_integrity": restored_integ,
        "restored_foreign_keys": restored_fk,
        "restored_observation_count": restored_obs,
        "expected_observation_count_post_write": src_counts["market_observations"] + 1,
    }


def run_staging_app_and_performance_validation(
    staging_db: Path,
    models_copy_dir: Path,
    dist_copy_dir: Path,
) -> Dict[str, Any]:
    fe_port = find_free_port()
    be_port = find_free_port()
    fe_origin = f"http://127.0.0.1:{fe_port}"
    admin_key = secrets.token_urlsafe(24)
    secret_key = secrets.token_urlsafe(24)

    spa_server, _ = start_spa_preview_server(dist_copy_dir, fe_port)
    proc, cold_start_ms = start_staging_uvicorn(
        port=be_port,
        db_path=staging_db,
        models_dir=models_copy_dir,
        allowed_origins=["https://staging.agropulse.example", fe_origin],
        admin_key=admin_key,
        secret_key=secret_key,
    )
    try:
        # 1. Functional, SPA & Security Verification
        checks: Dict[str, Any] = {}

        st_h, _, _, b_h = http_req("127.0.0.1", be_port, "GET", "/health")
        checks["health"] = {"status": st_h, "payload": json.loads(b_h.decode("utf-8"))}

        st_hr, _, _, b_hr = http_req("127.0.0.1", be_port, "GET", "/health/ready")
        checks["health_ready"] = {"status": st_hr, "payload": json.loads(b_hr.decode("utf-8"))}

        st_docs, _, _, _ = http_req("127.0.0.1", be_port, "GET", "/docs")
        st_redoc, _, _, _ = http_req("127.0.0.1", be_port, "GET", "/redoc")
        st_openapi, _, _, _ = http_req("127.0.0.1", be_port, "GET", "/openapi.json")
        checks["docs_hidden_in_staging"] = {"docs": st_docs, "redoc": st_redoc, "openapi": st_openapi}

        # CORS Allowed vs Disallowed preflight
        st_c_ok, _, h_c_ok, _ = http_req(
            "127.0.0.1",
            be_port,
            "OPTIONS",
            "/forecast/statistical/coverage",
            headers={"Origin": fe_origin, "Access-Control-Request-Method": "GET"},
        )
        st_c_bad, _, h_c_bad, _ = http_req(
            "127.0.0.1",
            be_port,
            "OPTIONS",
            "/forecast/statistical/coverage",
            headers={"Origin": "https://evil.untrusted.example", "Access-Control-Request-Method": "GET"},
        )
        checks["cors_preflight"] = {
            "allowed_origin_status": st_c_ok,
            "allowed_origin_header": h_c_ok.get("access-control-allow-origin"),
            "disallowed_origin_status": st_c_bad,
            "disallowed_origin_header": h_c_bad.get("access-control-allow-origin"),
        }

        # Frontend static SPA routes
        spa_routes: Dict[str, int] = {}
        for route in ("/", "/dashboard", "/forecasts", "/explorer"):
            st_spa, _, _, body_spa = http_req("127.0.0.1", fe_port, "GET", route)
            spa_routes[route] = st_spa if b"<div id=\"root\">" in body_spa else -1
        checks["spa_routes"] = spa_routes

        # Core Staging API checks including h=1, 3, 7, Geo, Crops & error handling
        checks["forecast_coverage_status"] = http_req("127.0.0.1", be_port, "GET", "/forecast/statistical/coverage")[0]
        checks["forecast_series_status"] = http_req("127.0.0.1", be_port, "GET", "/forecast/statistical/series?limit=25")[0]
        checks["forecast_horizons"] = {
            f"h={hz}": http_req(
                "127.0.0.1",
                be_port,
                "GET",
                f"/forecast/statistical/{SAMPLE_MARKET}/{SAMPLE_CROP}?variety=Dara&grade=FAQ&h={hz}",
            )[0]
            for hz in (1, 3, 7)
        }
        st_geo_c, _, _, b_geo_c = http_req("127.0.0.1", be_port, "GET", "/geo/countries")
        st_geo_m, _, _, b_geo_m = http_req("127.0.0.1", be_port, "GET", "/geo/markets?limit=10")
        st_crops, _, _, b_crops = http_req("127.0.0.1", be_port, "GET", "/crops/registry?limit=10")
        checks["geo_and_crop_apis"] = {
            "geo_countries_status": st_geo_c,
            "geo_countries_count": len(json.loads(b_geo_c.decode("utf-8")).get("items", [])) if st_geo_c == 200 else None,
            "geo_markets_status": st_geo_m,
            "crop_registry_status": st_crops,
            "crop_registry_total": json.loads(b_crops.decode("utf-8")).get("total") if st_crops == 200 else None,
        }

        checks["error_handling"] = {
            "unknown_series_404": http_req("127.0.0.1", be_port, "GET", "/forecast/statistical/UNKNOWN_MKT/wheat")[0],
            "invalid_horizon_400": http_req(
                "127.0.0.1",
                be_port,
                "GET",
                f"/forecast/statistical/{SAMPLE_MARKET}/{SAMPLE_CROP}?variety=Dara&grade=FAQ&h=99",
            )[0],
            "upload_no_key_401": http_req("127.0.0.1", be_port, "POST", "/upload")[0],
            "upload_bad_key_403": http_req(
                "127.0.0.1",
                be_port,
                "POST",
                "/upload",
                headers={"X-Admin-API-Key": "wrong-key-value"},
            )[0],
        }

        # 2. Staging Performance Validation (Single-Worker + WAL DB)
        # Warm coverage & series (N=30)
        http_req("127.0.0.1", be_port, "GET", "/forecast/statistical/coverage")
        http_req("127.0.0.1", be_port, "GET", "/forecast/statistical/series?limit=50")

        perf: Dict[str, Any] = {"cold_start_ms": cold_start_ms}
        for label, path in [
            ("warm_coverage_n30", "/forecast/statistical/coverage"),
            ("warm_series_n30", "/forecast/statistical/series?limit=50"),
        ]:
            lats, sts = [], []
            t0 = time.perf_counter()
            for _ in range(30):
                st, ms, _, _ = http_req("127.0.0.1", be_port, "GET", path)
                lats.append(ms)
                sts.append(st)
            perf[label] = summarize(lats, sts, (time.perf_counter() - t0) * 1000.0)

        fc_path = f"/forecast/statistical/{SAMPLE_MARKET}/{SAMPLE_CROP}?variety=Dara&grade=FAQ"
        perf["forecast_concurrency"] = {}
        for cname, conc, req_n in [("1_client", 1, 25), ("5_clients", 5, 40), ("10_clients", 10, 60)]:
            lats, sts = [], []
            lock = threading.Lock()

            def _hit(_: int) -> None:
                st, ms, _, _ = http_req("127.0.0.1", be_port, "GET", fc_path)
                with lock:
                    lats.append(ms)
                    sts.append(st)

            t0 = time.perf_counter()
            if conc == 1:
                for i in range(req_n):
                    _hit(i)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=conc) as pool:
                    list(pool.map(_hit, range(req_n)))
            perf["forecast_concurrency"][cname] = summarize(lats, sts, (time.perf_counter() - t0) * 1000.0)

        perf["worker_resource_usage"] = get_win_process_rss_and_cpu(proc.pid)
        shutdown_ms = stop_uvicorn(proc)

        # Verify staging DB integrity after shutdown & restart recovery
        with closing(sqlite3.connect(staging_db)) as vconn:
            post_shutdown_integrity = [list(r) for r in vconn.execute("PRAGMA integrity_check;").fetchall()]

        port2 = find_free_port()
        proc2, restart_ms = start_staging_uvicorn(
            port=port2,
            db_path=staging_db,
            models_dir=models_copy_dir,
            allowed_origins=["https://staging.agropulse.example", fe_origin],
            admin_key=admin_key,
            secret_key=secret_key,
        )
        try:
            st_r_cov, _, _, b_r_cov = http_req("127.0.0.1", port2, "GET", "/forecast/statistical/coverage")
            restart_obs = json.loads(b_r_cov.decode("utf-8")).get("total_verified_linked_observations") if st_r_cov == 200 else None
        finally:
            stop_uvicorn(proc2)

        return {
            "functional_and_security": checks,
            "performance": perf,
            "shutdown_ms": shutdown_ms,
            "post_shutdown_integrity": post_shutdown_integrity,
            "restart_recovery_ms": restart_ms,
            "restart_verified_linked_observations": restart_obs,
        }
    finally:
        if proc.poll() is None:
            stop_uvicorn(proc)
        spa_server.shutdown()
        spa_server.server_close()


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp = Path(tmpdir)
        staging_db = tmp / "data" / "staging_agropulse.db"
        staging_db.parent.mkdir(parents=True, exist_ok=True)
        backup_dir = tmp / "backups"
        models_copy = tmp / "models"
        shutil.copytree(MODEL_DIR, models_copy)

        print("Running Phase 3E.13 WAL migration & backup/restore rehearsal...", flush=True)
        wal_res = run_staging_wal_migration_and_backup_rehearsal(staging_db, backup_dir)

        print("Running Phase 3E.13 staging app, CORS, SPA, & perf validation...", flush=True)
        staging_res = run_staging_app_and_performance_validation(staging_db, models_copy, FRONTEND_DIST)

    out = {
        "phase": "3E.13",
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "cpu_count": os.cpu_count(),
        "wal_migration_and_backup": wal_res,
        "staging_validation": staging_res,
    }
    out_file = PHASE_DIR / "phase_3e_13_measurements.json"
    out_file.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"SAVED_3E13={out_file}")


if __name__ == "__main__":
    main()
