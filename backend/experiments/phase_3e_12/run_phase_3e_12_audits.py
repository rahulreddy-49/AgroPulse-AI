"""Reproducible Phase 3E.12 performance, SQLite WAL, cache consistency, and 2-worker audit runner.

Strict rules:
- NEVER modifies production backend/data/agropulse_market.db, .joblib artifacts, or backend/.env.
- All write, lock, backup, and 2-worker tests run against isolated TemporaryDirectory copies.
- Produces sanitized machine-readable measurements JSON (no secrets or PII).
"""

from __future__ import annotations

import concurrent.futures
from contextlib import closing
from dataclasses import asdict, dataclass
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.request

PHASE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PHASE_DIR.parents[1]
PROD_DB = BACKEND_DIR / "data" / "agropulse_market.db"
PYTHON_EXE = Path(sys.executable)

SAMPLE_MARKET = "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc"
SAMPLE_CROP = "wheat"
SAMPLE_FORECAST_PATH = f"/forecast/statistical/{SAMPLE_MARKET}/{SAMPLE_CROP}?variety=Dara&grade=FAQ"
SERIES_PATH = "/forecast/statistical/series?limit=50"
SERIES_200_PATH = "/forecast/statistical/series?limit=200"
COVERAGE_PATH = "/forecast/statistical/coverage"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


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


def summarize_latencies(latencies_ms: List[float], statuses: List[int], wall_ms: float) -> Dict[str, Any]:
    ok_cnt = sum(1 for s in statuses if 200 <= s < 300)
    fail_cnt = len(statuses) - ok_cnt
    status_dist: Dict[str, int] = {}
    for s in statuses:
        key = str(s)
        status_dist[key] = status_dist.get(key, 0) + 1
    return {
        "request_count": len(statuses),
        "successful_requests": ok_cnt,
        "failed_requests": fail_cnt,
        "error_rate_pct": round((fail_cnt / len(statuses) * 100.0) if statuses else 0.0, 3),
        "p50_ms": percentile(latencies_ms, 50),
        "p95_ms": percentile(latencies_ms, 95),
        "p99_ms": percentile(latencies_ms, 99),
        "max_ms": round(max(latencies_ms), 3) if latencies_ms else 0.0,
        "min_ms": round(min(latencies_ms), 3) if latencies_ms else 0.0,
        "mean_ms": round(statistics.mean(latencies_ms), 3) if latencies_ms else 0.0,
        "wall_time_ms": round(wall_ms, 3),
        "throughput_rps": round((len(statuses) / (wall_ms / 1000.0)) if wall_ms > 0 else 0.0, 2),
        "http_status_distribution": status_dist,
    }


def http_get_raw(host: str, port: int, path: str, timeout: float = 30.0) -> Tuple[int, float, Optional[Dict[str, Any]]]:
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body_bytes = resp.read()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        parsed = None
        if resp.status == 200:
            try:
                parsed = json.loads(body_bytes.decode("utf-8"))
            except Exception:
                parsed = None
        return resp.status, elapsed_ms, parsed
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000.0, None
    finally:
        conn.close()


def start_uvicorn(
    *,
    port: int,
    workers: int,
    db_path: Path,
    env_overrides: Optional[Dict[str, str]] = None,
) -> Tuple[subprocess.Popen[str], float]:
    env = os.environ.copy()
    env["MARKET_DB_PATH"] = str(db_path)
    env["ENV"] = "development"
    if env_overrides:
        env.update(env_overrides)

    t0 = time.perf_counter()
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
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
            str(workers),
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=creationflags,
    )

    deadline = time.perf_counter() + 45.0
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=5)
            raise RuntimeError(f"Uvicorn exited prematurely (rc={proc.returncode}): {err[:600]}")
        status, _, payload = http_get_raw("127.0.0.1", port, "/health", timeout=2.0)
        if status == 200 and payload and payload.get("database_ready") is True:
            startup_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return proc, startup_ms
        time.sleep(0.15)
    proc.terminate()
    raise TimeoutError("Timed out waiting for Uvicorn /health readiness.")


def stop_uvicorn(proc: subprocess.Popen[str]) -> Tuple[int, float]:
    t0 = time.perf_counter()
    try:
        proc.terminate()
        rc = proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        rc = proc.wait(timeout=5)
    return int(rc), round((time.perf_counter() - t0) * 1000.0, 3)


def run_concurrent_workload(
    host: str,
    port: int,
    path: str,
    concurrency: int,
    total_requests: int,
) -> Dict[str, Any]:
    latencies: List[float] = []
    statuses: List[int] = []
    lock = threading.Lock()

    def _one(_: int) -> None:
        st, ms, _ = http_get_raw(host, port, path, timeout=30.0)
        with lock:
            statuses.append(st)
            latencies.append(ms)

    t0 = time.perf_counter()
    if concurrency <= 1:
        for i in range(total_requests):
            _one(i)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            list(pool.map(_one, range(total_requests)))
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return summarize_latencies(latencies, statuses, wall_ms)


def benchmark_single_worker_api() -> Dict[str, Any]:
    port = find_free_port()
    proc, cold_start_ms = start_uvicorn(port=port, workers=1, db_path=PROD_DB)
    try:
        results: Dict[str, Any] = {
            "cold_start_ms": cold_start_ms,
            "cold_first_requests": {},
            "cache_miss_vs_hit": {},
            "concurrent_workloads": {},
        }

        # 1. Cold first requests immediately after boot
        for name, path in [
            ("coverage", COVERAGE_PATH),
            ("series_limit_50", SERIES_PATH),
            ("forecast_banthara_wheat", SAMPLE_FORECAST_PATH),
        ]:
            st, ms, _ = http_get_raw("127.0.0.1", port, path)
            results["cold_first_requests"][name] = {"status": st, "latency_ms": round(ms, 3)}

        # 2. Cache-miss (distinct uncached filter keys) vs warm cache hits
        miss_paths = [
            "/forecast/statistical/series?crop_id=wheat&limit=50",
            "/forecast/statistical/series?eligible_only=true&limit=50",
            "/forecast/statistical/series?crop_id=rice&limit=50",
            "/forecast/statistical/series?crop_id=maize&limit=50",
            "/forecast/statistical/series?crop_id=onion&limit=50",
            "/forecast/statistical/series?crop_id=potato&limit=50",
            "/forecast/statistical/series?crop_id=tomato&limit=50",
            "/forecast/statistical/series?crop_id=soybean&limit=50",
            "/forecast/statistical/series?crop_id=cotton&limit=50",
            "/forecast/statistical/series?crop_id=mustard&limit=50",
        ]
        miss_lats, miss_sts = [], []
        t0 = time.perf_counter()
        for p in miss_paths:
            st, ms, _ = http_get_raw("127.0.0.1", port, p)
            miss_lats.append(ms)
            miss_sts.append(st)
        results["cache_miss_vs_hit"]["series_distinct_filter_misses_n10"] = summarize_latencies(
            miss_lats, miss_sts, (time.perf_counter() - t0) * 1000.0
        )

        # Warm hits for all three core endpoints (N=40)
        for name, path in [
            ("coverage_warm_n40", COVERAGE_PATH),
            ("series_50_warm_n40", SERIES_PATH),
            ("series_200_warm_n40", SERIES_200_PATH),
            ("forecast_banthara_repeated_n40", SAMPLE_FORECAST_PATH),
        ]:
            # Ensure warmed once
            http_get_raw("127.0.0.1", port, path)
            lats, sts = [], []
            tw = time.perf_counter()
            for _ in range(40):
                st, ms, _ = http_get_raw("127.0.0.1", port, path)
                lats.append(ms)
                sts.append(st)
            results["cache_miss_vs_hit"][name] = summarize_latencies(
                lats, sts, (time.perf_counter() - tw) * 1000.0
            )

        # 3. Representative concurrent workloads per endpoint
        workloads = [
            ("1_client", 1, 30),
            ("5_clients", 5, 50),
            ("10_clients", 10, 80),
            ("20_clients", 20, 100),
        ]
        for endpoint_name, path in [
            ("coverage", COVERAGE_PATH),
            ("series", SERIES_PATH),
            ("forecast", SAMPLE_FORECAST_PATH),
        ]:
            results["concurrent_workloads"][endpoint_name] = {}
            for wlabel, conc, req_n in workloads:
                results["concurrent_workloads"][endpoint_name][wlabel] = run_concurrent_workload(
                    "127.0.0.1", port, path, conc, req_n
                )

        return results
    finally:
        stop_uvicorn(proc)


def run_sqlite_concurrency_audit() -> Dict[str, Any]:
    with closing(sqlite3.connect(f"file:{PROD_DB.resolve().as_posix()}?mode=ro", uri=True)) as pconn:
        prod_pragmas = {
            "journal_mode": pconn.execute("PRAGMA journal_mode").fetchone()[0],
            "synchronous": pconn.execute("PRAGMA synchronous").fetchone()[0],
            "busy_timeout": pconn.execute("PRAGMA busy_timeout").fetchone()[0],
            "page_size": pconn.execute("PRAGMA page_size").fetchone()[0],
            "db_size_bytes": PROD_DB.stat().st_size,
            "market_observations": pconn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0],
        }

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from services.statistical_forecast_service import StatisticalForecastService

    mode_results: Dict[str, Any] = {}
    for jmode in ("DELETE", "WAL"):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            iso_db = Path(tmpdir) / f"audit_{jmode.lower()}.db"
            shutil.copy2(PROD_DB, iso_db)
            with closing(sqlite3.connect(iso_db, timeout=15.0)) as wconn:
                wconn.execute(f"PRAGMA journal_mode={jmode};")
                actual_mode = wconn.execute("PRAGMA journal_mode").fetchone()[0]
                if jmode == "WAL":
                    wconn.execute("PRAGMA synchronous=NORMAL;")

            svc = StatisticalForecastService(db_path=iso_db, cache_ttl_seconds=0.0)
            read_durs: List[float] = []
            read_errors: List[str] = []
            write_durs: List[float] = []
            write_errors: List[str] = []
            stop_flag = threading.Event()
            rw_lock = threading.Lock()

            def reader_worker() -> None:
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
                        with rw_lock:
                            read_durs.append((time.perf_counter() - t0) * 1000.0)
                    except Exception as exc:
                        with rw_lock:
                            read_errors.append(f"{type(exc).__name__}: {exc}")

            def writer_worker() -> None:
                conn = sqlite3.connect(iso_db, timeout=15.0)
                conn.execute("PRAGMA busy_timeout = 15000;")
                try:
                    for idx in range(10):
                        t0 = time.perf_counter()
                        try:
                            with conn:
                                conn.execute(
                                    """
                                    INSERT INTO market_observations (
                                        source_dataset_id, source_name, arrival_date, state, district, market,
                                        commodity, variety, grade, canonical_crop_id, canonical_market_id,
                                        min_price, max_price, modal_price, price_unit, verification_status, ingested_at
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        "35985678-0d79-46b4-9ed6-6f13308a1d24",
                                        "phase_3e12_isolated_test",
                                        f"2027-01-{idx + 1:02d}",
                                        "Uttar Pradesh",
                                        "Lucknow",
                                        "Banthara APMC",
                                        "Wheat",
                                        "Dara",
                                        "FAQ",
                                        "wheat",
                                        SAMPLE_MARKET,
                                        2500.0,
                                        2600.0,
                                        2550.0 + idx,
                                        "INR/quintal",
                                        "verified_official",
                                        "2026-12-20T00:00:00+00:00",
                                    ),
                                )
                            write_durs.append((time.perf_counter() - t0) * 1000.0)
                        except Exception as exc:
                            write_errors.append(f"{type(exc).__name__}: {exc}")
                        time.sleep(0.05)
                finally:
                    conn.close()

            # Launch 12 concurrent readers + 1 writer + 1 online backup during active reads/writes
            readers = [threading.Thread(target=reader_worker, daemon=True) for _ in range(12)]
            for t in readers:
                t.start()
            wt = threading.Thread(target=writer_worker)
            wt.start()

            backup_path = Path(tmpdir) / f"backup_{jmode.lower()}.db"
            tb0 = time.perf_counter()
            with closing(sqlite3.connect(f"file:{iso_db.as_posix()}?mode=ro", uri=True, timeout=15.0)) as src:
                src.execute("PRAGMA busy_timeout = 15000;")
                with closing(sqlite3.connect(backup_path)) as dst:
                    src.backup(dst)
            backup_ms = round((time.perf_counter() - tb0) * 1000.0, 3)

            wt.join()
            stop_flag.set()
            for t in readers:
                t.join(timeout=5)

            # Restore backup -> verify integrity + foreign keys + row count
            restored_path = Path(tmpdir) / f"restored_{jmode.lower()}.db"
            tr0 = time.perf_counter()
            shutil.copy2(backup_path, restored_path)
            with closing(sqlite3.connect(restored_path)) as rconn:
                b_integ = rconn.execute("PRAGMA integrity_check").fetchall()
                b_fk = rconn.execute("PRAGMA foreign_key_check").fetchall()
                b_obs = rconn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            restore_ms = round((time.perf_counter() - tr0) * 1000.0, 3)

            with closing(sqlite3.connect(iso_db)) as vconn:
                l_integ = vconn.execute("PRAGMA integrity_check").fetchall()
                l_fk = vconn.execute("PRAGMA foreign_key_check").fetchall()
                l_obs = vconn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]

            # Test simulated SQLITE_BUSY: zero-timeout vs 15000ms timeout
            lock_acquired = threading.Event()
            release_lock_evt = threading.Event()
            blocker_err: List[str] = []

            def lock_holder_thread() -> None:
                bconn = sqlite3.connect(iso_db, isolation_level=None)
                try:
                    bconn.execute("BEGIN EXCLUSIVE;")
                    lock_acquired.set()
                    release_lock_evt.wait(timeout=5.0)
                    bconn.execute("ROLLBACK;")
                except Exception as exc:
                    blocker_err.append(f"{type(exc).__name__}: {exc}")
                finally:
                    bconn.close()

            bt = threading.Thread(target=lock_holder_thread)
            bt.start()
            lock_acquired.wait(timeout=5.0)
            try:
                zero_busy_err = None
                try:
                    c0 = sqlite3.connect(f"file:{iso_db.as_posix()}?mode=ro", uri=True, timeout=0.0)
                    c0.execute("PRAGMA busy_timeout = 0;")
                    c0.execute("SELECT COUNT(*) FROM market_observations").fetchone()
                    c0.close()
                except sqlite3.OperationalError as exc:
                    zero_busy_err = str(exc)

                def trigger_release() -> None:
                    time.sleep(0.18)
                    release_lock_evt.set()

                rel = threading.Thread(target=trigger_release)
                rel.start()
                tw0 = time.perf_counter()
                c15 = sqlite3.connect(f"file:{iso_db.as_posix()}?mode=ro", uri=True, timeout=15.0)
                c15.execute("PRAGMA busy_timeout = 15000;")
                cnt_after_wait = c15.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
                wait_ok_ms = round((time.perf_counter() - tw0) * 1000.0, 3)
                c15.close()
                rel.join()
            finally:
                release_lock_evt.set()
                bt.join(timeout=5.0)

            mode_results[jmode] = {
                "actual_journal_mode": actual_mode,
                "concurrent_reads_count": len(read_durs),
                "concurrent_read_errors": read_errors,
                "read_p50_ms": percentile(read_durs, 50),
                "read_p95_ms": percentile(read_durs, 95),
                "read_max_ms": round(max(read_durs), 3) if read_durs else 0.0,
                "controlled_writes_count": len(write_durs),
                "controlled_write_errors": write_errors,
                "write_p50_ms": percentile(write_durs, 50),
                "write_max_ms": round(max(write_durs), 3) if write_durs else 0.0,
                "online_backup_during_reads_ms": backup_ms,
                "restore_verify_ms": restore_ms,
                "backup_integrity": [list(r) for r in b_integ],
                "backup_foreign_keys": [list(r) for r in b_fk],
                "backup_observed_rows": b_obs,
                "live_final_integrity": [list(r) for r in l_integ],
                "live_final_foreign_keys": [list(r) for r in l_fk],
                "live_final_rows": l_obs,
                "expected_final_rows": prod_pragmas["market_observations"] + 10,
                "simulated_lock_zero_timeout_error": zero_busy_err,
                "simulated_lock_15s_wait_recovered": cnt_after_wait == prod_pragmas["market_observations"] + 10,
                "simulated_lock_15s_wait_ms": wait_ok_ms,
            }

    return {"production_db_baseline_pragmas": prod_pragmas, "isolated_mode_tests": mode_results}


def run_two_worker_and_multiworker_cache_rehearsal() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        iso_db = Path(tmpdir) / "two_worker_wal.db"
        shutil.copy2(PROD_DB, iso_db)
        with closing(sqlite3.connect(iso_db, timeout=15.0)) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")

        port = find_free_port()
        proc, startup_ms = start_uvicorn(port=port, workers=2, db_path=iso_db)
        try:
            # 1. Warm both workers' in-process caches across coverage + series
            warm_obs_counts = set()
            for _ in range(25):
                st, _, payload = http_get_raw("127.0.0.1", port, COVERAGE_PATH)
                if st == 200 and payload:
                    warm_obs_counts.add(payload["total_verified_linked_observations"])
                http_get_raw("127.0.0.1", port, SERIES_PATH)

            # 2. Concurrent read load across 2 workers (20 clients, 100 requests)
            conc_cov = run_concurrent_workload("127.0.0.1", port, COVERAGE_PATH, 20, 100)
            conc_fcst = run_concurrent_workload("127.0.0.1", port, SAMPLE_FORECAST_PATH, 20, 100)

            # 3. Backup while 2 workers are running
            backup_path = Path(tmpdir) / "two_worker_online_backup.db"
            tb0 = time.perf_counter()
            with closing(sqlite3.connect(f"file:{iso_db.as_posix()}?mode=ro", uri=True, timeout=15.0)) as src:
                src.execute("PRAGMA busy_timeout = 15000;")
                with closing(sqlite3.connect(backup_path)) as dst:
                    src.backup(dst)
            online_backup_ms = round((time.perf_counter() - tb0) * 1000.0, 3)

            # 4. Authorized write to isolated WAL DB while both workers have warm TTL caches (60s TTL)
            with closing(sqlite3.connect(iso_db, timeout=15.0)) as wconn:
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
                            "phase_3e12_multiworker_test",
                            "2026-12-19",
                            "Uttar Pradesh",
                            "Lucknow",
                            "Banthara APMC",
                            "Wheat",
                            "Dara",
                            "FAQ",
                            "wheat",
                            SAMPLE_MARKET,
                            2520.0,
                            2590.0,
                            2560.0,
                            "INR/quintal",
                            "verified_official",
                            "2026-12-20T00:00:00+00:00",
                        ),
                    )

            # Query 40 times across both workers immediately AFTER write (NO restart, NO manual invalidate)
            post_write_counts: List[int] = []
            post_write_statuses: List[int] = []
            tw0 = time.perf_counter()
            for _ in range(40):
                st, _, payload = http_get_raw("127.0.0.1", port, COVERAGE_PATH)
                post_write_statuses.append(st)
                if payload:
                    post_write_counts.append(payload["total_verified_linked_observations"])
            post_write_ms = round((time.perf_counter() - tw0) * 1000.0, 3)

            # 5. Graceful shutdown -> integrity check -> restart -> verify persistence
            shutdown_rc, shutdown_ms = stop_uvicorn(proc)
        except Exception:
            stop_uvicorn(proc)
            raise

        with closing(sqlite3.connect(iso_db)) as vconn:
            after_shutdown_integ = vconn.execute("PRAGMA integrity_check").fetchall()

        port2 = find_free_port()
        proc2, restart_ms = start_uvicorn(port=port2, workers=2, db_path=iso_db)
        try:
            st_h, _, h_payload = http_get_raw("127.0.0.1", port2, "/health")
            st_c, _, c_payload = http_get_raw("127.0.0.1", port2, COVERAGE_PATH)
        finally:
            stop_uvicorn(proc2)

        return {
            "two_worker_startup_ms": startup_ms,
            "initial_warm_obs_counts": sorted(warm_obs_counts),
            "concurrent_20_clients_coverage_across_2_workers": conc_cov,
            "concurrent_20_clients_forecast_across_2_workers": conc_fcst,
            "online_backup_while_2_workers_running_ms": online_backup_ms,
            "post_write_immediate_counts_seen": sorted(set(post_write_counts)),
            "post_write_all_seen_updated": bool(post_write_counts) and all(c == 3121 for c in post_write_counts),
            "post_write_40_requests_wall_ms": post_write_ms,
            "graceful_shutdown_exit_code": shutdown_rc,
            "graceful_shutdown_ms": shutdown_ms,
            "db_integrity_after_shutdown": [list(r) for r in after_shutdown_integ],
            "restart_recovery_ms": restart_ms,
            "restart_health_status": st_h,
            "restart_health_payload": h_payload,
            "restart_coverage_status": st_c,
            "restart_verified_linked_observations": c_payload.get("total_verified_linked_observations") if c_payload else None,
        }


def main() -> None:
    print("Running Phase 3E.12 benchmark (1-worker live Uvicorn)...", flush=True)
    perf = benchmark_single_worker_api()
    print("Running Phase 3E.12 SQLite DELETE vs WAL concurrency audit...", flush=True)
    sqlite_audit = run_sqlite_concurrency_audit()
    print("Running Phase 3E.12 2-worker & cache consistency rehearsal...", flush=True)
    two_worker = run_two_worker_and_multiworker_cache_rehearsal()

    output = {
        "phase": "3E.12",
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "cpu_count": os.cpu_count(),
        "single_worker_performance": perf,
        "sqlite_concurrency_audit": sqlite_audit,
        "two_worker_rehearsal": two_worker,
    }
    out_file = PHASE_DIR / "phase_3e_12_measurements.json"
    out_file.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"SAVED_MEASUREMENTS={out_file}")


if __name__ == "__main__":
    main()
