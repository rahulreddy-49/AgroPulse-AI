"""Phase 2 P5.1 Workstream 4 — Isolated Backup/Restore Drill & Multi-Worker Load Verification Tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.backup_restore_service import (
    create_verified_compressed_backup,
    restore_verified_backup_isolated,
    verify_sha256_manifest,
)
from services.rate_limiter import RateLimiter
from tests.test_p51_multiworker_security_w3 import (
    _find_free_port,
    _http_req,
    _running_resp_broker,
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    frac = idx - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 2)


def _summarize_latencies(latencies_ms: list[float], elapsed_s: float) -> dict:
    ordered = sorted(latencies_ms)
    return {
        "count": len(ordered),
        "min_ms": round(ordered[0], 2) if ordered else 0.0,
        "p50_ms": _percentile(ordered, 50.0),
        "p95_ms": _percentile(ordered, 95.0),
        "p99_ms": _percentile(ordered, 99.0),
        "max_ms": round(ordered[-1], 2) if ordered else 0.0,
        "throughput_rps": round(len(ordered) / max(elapsed_s, 1e-6), 2),
    }


class P51Workstream4BackupAndLoadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_dir.name)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_isolated_backup_and_restore_app_and_market_dbs_with_tamper_and_prune(self) -> None:
        app_db_path = self.tmp_root / "live_sim_app.db"
        app_db = AppDatabase(db_path=app_db_path)
        auth_svc = AuthService(app_db=app_db)

        auth_svc.bootstrap_admin(
            email="w4admin@agropulse.local",
            password="AdminPassword!54",
            display_name="W4 Admin",
        )
        for idx in range(3):
            auth_svc.register_farmer(
                email=f"w4farmer{idx}@agropulse.local",
                password="FarmerPassword!54",
                display_name=f"W4 Farmer {idx}",
            )

        with app_db.connect() as conn:
            expected_users = int(conn.execute("SELECT COUNT(*) FROM users;").fetchone()[0])
            expected_audits = int(conn.execute("SELECT COUNT(*) FROM audit_logs;").fetchone()[0])
        self.assertGreaterEqual(expected_users, 4)
        self.assertGreaterEqual(expected_audits, 4)

        backup_dir = self.tmp_root / "backups_app"
        restore_dir = self.tmp_root / "restored_isolated"
        backup_dir.mkdir(parents=True, exist_ok=True)

        # Create an expired dummy archive (>30 days old) to verify retention pruning
        old_gz = backup_dir / "agropulse_app_20200101T000000Z_00000.db.gz"
        old_sha = backup_dir / "agropulse_app_20200101T000000Z_00000.db.gz.sha256"
        old_gz.write_bytes(b"expired-dummy")
        old_sha.write_text("0" * 64 + f"  {old_gz.name}\n", encoding="utf-8")
        expired_ts = time.time() - (45 * 86400)
        os.utime(old_gz, (expired_ts, expired_ts))
        os.utime(old_sha, (expired_ts, expired_ts))

        backup_meta = create_verified_compressed_backup(
            app_db_path,
            backup_dir,
            db_label="agropulse_app",
            retain_days=30,
        )
        self.assertEqual(backup_meta["integrity"], "ok")
        self.assertEqual(backup_meta["foreign_key_issues"], 0)
        self.assertEqual(backup_meta["pruned_expired_archives"], 1)
        self.assertFalse(old_gz.exists())
        self.assertFalse(old_sha.exists())

        gz_path = Path(backup_meta["archive_path"])
        sha_path = Path(backup_meta["manifest_path"])
        self.assertEqual(verify_sha256_manifest(gz_path, sha_path), backup_meta["sha256"])

        restore_meta = restore_verified_backup_isolated(
            gz_path,
            restore_dir,
            target_filename="restored_app.db",
            manifest_path=sha_path,
            expected_table="users",
        )
        self.assertEqual(restore_meta["integrity"], "ok")
        self.assertEqual(restore_meta["foreign_key_issues"], 0)
        self.assertEqual(restore_meta["row_count"], expected_users)

        restored_conn = sqlite3.connect(f"file:{Path(restore_meta['restored_path']).as_posix()}?mode=ro", uri=True)
        try:
            restored_audits = int(restored_conn.execute("SELECT COUNT(*) FROM audit_logs;").fetchone()[0])
        finally:
            restored_conn.close()
        self.assertEqual(restored_audits, expected_audits)

        # Overwrite refusal & invalid table identifier guard
        with self.assertRaises(FileExistsError):
            restore_verified_backup_isolated(
                gz_path,
                restore_dir,
                target_filename="restored_app.db",
                expected_table="users",
            )
        with self.assertRaises(ValueError):
            restore_verified_backup_isolated(
                gz_path,
                restore_dir,
                target_filename="restored_app_sqli.db",
                expected_table="users; DROP TABLE users;--",
            )

        # Tamper detection: corrupt compressed archive copy and verify checksum rejection before decompression
        tamper_dir = self.tmp_root / "tamper"
        tamper_dir.mkdir(parents=True, exist_ok=True)
        tamper_gz = tamper_dir / gz_path.name
        tamper_sha = tamper_dir / sha_path.name
        shutil.copy2(gz_path, tamper_gz)
        shutil.copy2(sha_path, tamper_sha)
        raw_bytes = bytearray(tamper_gz.read_bytes())
        raw_bytes[-1] ^= 0xFF
        tamper_gz.write_bytes(bytes(raw_bytes))

        with self.assertRaises(ValueError):
            restore_verified_backup_isolated(
                tamper_gz,
                restore_dir,
                target_filename="tampered_app.db",
                manifest_path=tamper_sha,
                expected_table="users",
            )
        self.assertFalse((restore_dir / "tampered_app.db").exists())

        # Read-only backup & isolated restore of market DB (real curated DB locally, CI fixture in clean CI)
        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        live_market_db = get_market_db_path()
        is_curated = has_curated_market_db(live_market_db)
        live_sha_before = _sha256_file(live_market_db)

        market_backup_dir = self.tmp_root / "backups_market"
        market_backup = create_verified_compressed_backup(
            live_market_db,
            market_backup_dir,
            db_label="agropulse_market",
            retain_days=30,
        )
        self.assertEqual(market_backup["integrity"], "ok")
        self.assertEqual(market_backup["foreign_key_issues"], 0)

        market_restore = restore_verified_backup_isolated(
            Path(market_backup["archive_path"]),
            restore_dir,
            target_filename="restored_market.db",
            manifest_path=Path(market_backup["manifest_path"]),
            expected_table="market_observations",
        )
        self.assertEqual(market_restore["integrity"], "ok")
        if is_curated:
            self.assertEqual(market_restore["row_count"], 12427)
        else:
            self.assertGreaterEqual(market_restore["row_count"], 3)
        self.assertEqual(_sha256_file(live_market_db), live_sha_before)

        print(
            "[P5.1_W4_BACKUP_DRILL_JSON]",
            json.dumps(
                {
                    "app_backup_ms": backup_meta["duration_ms"],
                    "app_compressed_bytes": backup_meta["compressed_bytes"],
                    "app_restore_ms": restore_meta["duration_ms"],
                    "app_users_parity": restore_meta["row_count"],
                    "app_audits_parity": restored_audits,
                    "market_backup_ms": market_backup["duration_ms"] if market_backup else None,
                    "market_compressed_bytes": market_backup["compressed_bytes"] if market_backup else None,
                    "market_restore_ms": market_restore["duration_ms"] if market_restore else None,
                    "market_rows_parity": market_restore["row_count"] if market_restore else None,
                }
            ),
        )

    def test_two_worker_concurrent_load_throughput_and_outage_resilience(self) -> None:
        shared_app_db_path = self.tmp_root / "shared_w4_workers_app.db"
        app_db = AppDatabase(db_path=shared_app_db_path)
        auth_svc = AuthService(app_db=app_db)
        auth_svc.bootstrap_admin(
            email="w4loadadmin@agropulse.local",
            password="AdminPassword!54",
            display_name="W4 Load Admin",
        )
        for idx in range(25):
            auth_svc.register_farmer(
                email=f"loadfarmer{idx}@agropulse.local",
                password="FarmerPassword!54",
                display_name=f"Load Farmer {idx}",
            )

        from services.market_repository import MarketRepository

        worker_market_db = self.tmp_root / "w4_canonical_market.db"
        MarketRepository(db_path=worker_market_db)
        model_dir = self.tmp_root / "models"
        model_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("crop_price_v2.joblib", "metadata_v2.joblib", "scaler_v2.joblib"):
            src_file = BACKEND_DIR / "models" / fname
            if src_file.exists():
                shutil.copy2(src_file, model_dir / fname)

        with _running_resp_broker("w4-redis-load-pass") as redis_port:
            p1 = _find_free_port()
            p2 = _find_free_port()
            env = os.environ.copy()
            env.update(
                {
                    "ENV": "development",
                    "SECRET_KEY": "w4-shared-worker-jwt-secret-key-01",
                    "ADMIN_API_KEY": "w4-shared-worker-admin-key-01",
                    "MARKET_DB_PATH": str(worker_market_db),
                    "APP_DB_PATH": str(shared_app_db_path),
                    "MODEL_STORAGE_PATH": str(model_dir),
                    "RATE_LIMIT_ENABLED": "true",
                    "RATE_LIMIT_MULTI_WORKER": "true",
                    "RATE_LIMIT_BACKEND": "redis",
                    "RATE_LIMIT_REDIS_URL": f"redis://:w4-redis-load-pass@127.0.0.1:{redis_port}/0",
                    "RATE_LIMIT_PREDICT_PER_MINUTE": "400",
                    "RATE_LIMIT_AUTH_PER_MINUTE": "4",
                    "RATE_LIMIT_FAIL_CLOSED": "true",
                    "TRUSTED_PROXY_CIDRS": "127.0.0.1/32",
                }
            )
            log1_path = self.tmp_root / "w4_worker1.log"
            log2_path = self.tmp_root / "w4_worker2.log"
            log1 = log1_path.open("wb")
            log2 = log2_path.open("wb")
            cmd1 = [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p1), "--no-proxy-headers"]
            cmd2 = [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p2), "--no-proxy-headers"]
            proc1 = subprocess.Popen(cmd1, cwd=str(BACKEND_DIR), env=env, stdout=log1, stderr=log1)
            proc2 = subprocess.Popen(cmd2, cwd=str(BACKEND_DIR), env=env, stdout=log2, stderr=log2)
            try:
                for proc, lpath, base_url in (
                    (proc1, log1_path, f"http://127.0.0.1:{p1}"),
                    (proc2, log2_path, f"http://127.0.0.1:{p2}"),
                ):
                    ready = False
                    for _ in range(40):
                        if proc.poll() is not None:
                            err_out = lpath.read_text(encoding="utf-8", errors="replace")
                            self.fail(f"Worker {base_url} exited early ({proc.returncode}): {err_out[-800:]}")
                        try:
                            st, _, body = _http_req("GET", f"{base_url}/health/ready")
                            if st == 200 and body.get("status") == "ready":
                                ready = True
                                break
                        except Exception:
                            pass
                        time.sleep(0.5)
                    if not ready:
                        err_out = lpath.read_text(encoding="utf-8", errors="replace")
                        self.fail(f"Worker {base_url} did not become ready in time:\n{err_out[-800:]}")

                # Authenticate via Worker 1 so the JWT is minted with the shared worker SECRET_KEY
                login_st, _, login_body = _http_req(
                    "POST",
                    f"http://127.0.0.1:{p1}/auth/login",
                    payload={"email": "w4loadadmin@agropulse.local", "password": "AdminPassword!54"},
                    headers={"X-Forwarded-For": "198.51.100.10"},
                )
                self.assertEqual(login_st, 200, f"Worker login failed: {login_body}")
                admin_token = login_body["access_token"]

                # Trigger background DB reliability scan on Worker 1 while firing concurrent read/predict load across both workers
                scan_st, _, _ = _http_req(
                    "POST",
                    f"http://127.0.0.1:{p1}/admin/db/reliability/scan",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
                self.assertIn(scan_st, (200, 202))

                bases = [f"http://127.0.0.1:{p1}", f"http://127.0.0.1:{p2}"]
                admin_hdrs = {"Authorization": f"Bearer {admin_token}", "X-Forwarded-For": "198.51.100.11"}
                predict_hdrs = {"X-Forwarded-For": "198.51.100.12"}
                predict_payload = {
                    "crop_name": "Wheat",
                    "rainfall": 900.0,
                    "temperature": 26.0,
                    "demand": 5.0,
                    "region_id": 1,
                }

                # Warm up joblib / connection pools once per worker
                for b in bases:
                    st_w, _, _ = _http_req("GET", f"{b}/health")
                    self.assertEqual(st_w, 200)
                    st_p, _, _ = _http_req("POST", f"{b}/predict", payload=predict_payload, headers=predict_hdrs)
                    self.assertEqual(st_p, 200)

                def _run_concurrent_batch(task_defs: list[tuple[str, str, dict | None, dict | None]]):
                    t_start = time.perf_counter()

                    def _one(item):
                        method, url, payload, hdrs = item
                        t0 = time.perf_counter()
                        st, _, _ = _http_req(method, url, payload=payload, headers=hdrs)
                        return st, (time.perf_counter() - t0) * 1000.0

                    with ThreadPoolExecutor(max_workers=8) as pool:
                        results = list(pool.map(_one, task_defs))
                    elapsed = time.perf_counter() - t_start
                    statuses = [r[0] for r in results]
                    latencies = [r[1] for r in results]
                    return statuses, _summarize_latencies(latencies, elapsed)

                # Batch A: 80 concurrent /health + /health/ready probes across Worker 1 & 2
                health_tasks = [
                    ("GET", f"{bases[i % 2]}/health" if i % 2 == 0 else f"{bases[i % 2]}/health/ready", None, None)
                    for i in range(80)
                ]
                health_statuses, health_stats = _run_concurrent_batch(health_tasks)
                self.assertEqual(set(health_statuses), {200}, f"Unexpected health statuses: {set(health_statuses)}")
                self.assertLess(health_stats["p95_ms"], 500.0)

                # Batch B: 40 concurrent filtered Admin SQLite queries across Worker 1 & 2 while W1 scan ran
                admin_tasks = [
                    (
                        "GET",
                        f"{bases[i % 2]}/admin/users?role=FARMER&limit=25"
                        if i % 2 == 0
                        else f"{bases[i % 2]}/admin/audit-logs?outcome=SUCCESS&limit=25",
                        None,
                        admin_hdrs,
                    )
                    for i in range(40)
                ]
                admin_statuses, admin_stats = _run_concurrent_batch(admin_tasks)
                self.assertEqual(set(admin_statuses), {200}, f"Unexpected admin statuses: {set(admin_statuses)}")
                self.assertLess(admin_stats["p95_ms"], 500.0)

                # Batch C: 40 concurrent /predict ML inferences across Worker 1 & 2
                predict_tasks = [
                    ("POST", f"{bases[i % 2]}/predict", predict_payload, predict_hdrs)
                    for i in range(40)
                ]
                predict_statuses, predict_stats = _run_concurrent_batch(predict_tasks)
                self.assertEqual(set(predict_statuses), {200}, f"Unexpected predict statuses: {set(predict_statuses)}")
                self.assertLess(predict_stats["p95_ms"], 1000.0)

                # Cross-worker auth limiter threshold check (limit=4 shared across Worker 1 & Worker 2)
                auth_hdrs = {"X-Forwarded-For": "198.51.100.77"}
                auth_codes = []
                for idx in range(5):
                    st_a, hdr_a, _ = _http_req(
                        "POST",
                        f"{bases[idx % 2]}/auth/login",
                        payload={"email": "w4loadadmin@agropulse.local", "password": "wrong-password"},
                        headers=auth_hdrs,
                    )
                    auth_codes.append(st_a)
                    if idx == 4:
                        self.assertIn("retry-after", hdr_a)
                self.assertEqual(auth_codes, [401, 401, 401, 401, 429])

                print(
                    "[P5.1_W4_LOAD_BENCHMARK_JSON]",
                    json.dumps(
                        {
                            "health": health_stats,
                            "admin_filtered_queries": admin_stats,
                            "predict": predict_stats,
                            "cross_worker_auth_limit_codes": auth_codes,
                        }
                    ),
                )
            finally:
                for proc in (proc1, proc2):
                    if proc.poll() is None:
                        proc.terminate()
                for proc in (proc1, proc2):
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                log1.close()
                log2.close()

        # Verify fail-closed outage behavior explicitly after live broker exits
        p_out = _find_free_port()
        dead_redis_port = _find_free_port()
        out_env = os.environ.copy()
        out_env.update(
            {
                "ENV": "development",
                "SECRET_KEY": "w4-outage-worker-jwt-secret-key-01",
                "ADMIN_API_KEY": "w4-outage-worker-admin-key-01",
                "MARKET_DB_PATH": str(worker_market_db),
                "APP_DB_PATH": str(shared_app_db_path),
                "MODEL_STORAGE_PATH": str(model_dir),
                "RATE_LIMIT_ENABLED": "true",
                "RATE_LIMIT_MULTI_WORKER": "true",
                "RATE_LIMIT_BACKEND": "redis",
                "RATE_LIMIT_REDIS_URL": f"redis://127.0.0.1:{dead_redis_port}/0",
                "RATE_LIMIT_FAIL_CLOSED": "true",
            }
        )
        out_log_path = self.tmp_root / "w4_outage.log"
        out_log = out_log_path.open("wb")
        out_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p_out), "--no-proxy-headers"],
            cwd=str(BACKEND_DIR),
            env=out_env,
            stdout=out_log,
            stderr=out_log,
        )
        try:
            ready = False
            for _ in range(30):
                try:
                    st_r, _, _ = _http_req("GET", f"http://127.0.0.1:{p_out}/health")
                    if st_r == 200:
                        ready = True
                        break
                except Exception:
                    pass
                time.sleep(0.5)
            self.assertTrue(ready, "Outage test worker failed to listen")
            st_503, hdr_503, _ = _http_req(
                "POST",
                f"http://127.0.0.1:{p_out}/predict",
                payload={"crop_name": "Wheat", "rainfall": 900.0, "temperature": 26.0, "demand": 5.0, "region_id": 1},
            )
            self.assertEqual(st_503, 503)
            self.assertEqual(hdr_503.get("retry-after"), "5")
        finally:
            if out_proc.poll() is None:
                out_proc.terminate()
            try:
                out_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                out_proc.kill()
            out_log.close()

    @unittest.skipUnless(
        os.getenv("REDIS_INTEGRATION_URL", "").strip(),
        "Live Redis 7 container URL (REDIS_INTEGRATION_URL) not provided; dockerDesktopLinuxEngine unavailable locally.",
    )
    def test_optional_real_redis7_integration_if_configured(self) -> None:
        import asyncio
        import uuid
        from urllib.parse import urlunparse, urlparse
        from fastapi.testclient import TestClient
        import main as app_main
        from services.rate_limiter import (
            RateLimitConfig,
            RateLimitStoreUnavailableError,
            RedisSlidingWindowStore,
            _encode_resp_command,
            _read_resp_value,
            validate_redis_url,
        )

        url = os.environ["REDIS_INTEGRATION_URL"].strip()
        host, port, username, password, db, use_tls = validate_redis_url(url)
        run_nonce = uuid.uuid4().hex[:8]

        # 1. Verify actual Redis 7 server identity & authentication behavior directly over RESP2
        async def _verify_server_and_auth() -> str:
            import ssl as _ssl

            ssl_ctx = _ssl.create_default_context() if use_tls else None
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port, ssl=ssl_ctx),
                timeout=3.0,
            )
            try:
                if password is not None:
                    if username:
                        writer.write(_encode_resp_command("AUTH", username, password))
                    else:
                        writer.write(_encode_resp_command("AUTH", password))
                    await writer.drain()
                    auth_reply = await asyncio.wait_for(_read_resp_value(reader), timeout=3.0)
                    self.assertEqual(str(auth_reply).upper(), "OK")

                writer.write(_encode_resp_command("INFO", "server"))
                await writer.drain()
                info_raw = str(await asyncio.wait_for(_read_resp_value(reader), timeout=3.0))
                version_line = next(
                    (ln.strip() for ln in info_raw.splitlines() if ln.startswith("redis_version:")),
                    "",
                )
                return version_line.split(":", 1)[1] if ":" in version_line else ""
            finally:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
                except Exception:
                    pass

        redis_version = asyncio.run(_verify_server_and_auth())
        self.assertTrue(
            redis_version.startswith("7."),
            f"Expected real Redis 7.x server, observed redis_version={redis_version!r}",
        )

        # Reject invalid password cleanly when auth is enabled
        if password:
            bad_parsed = urlparse(url)
            bad_netloc = f"{username or ''}:wrong-ci-password-check@{host}:{port}"
            bad_url = urlunparse((bad_parsed.scheme, bad_netloc, bad_parsed.path, "", "", ""))
            bad_limiter = RateLimiter(
                config=RateLimitConfig(
                    enabled=True,
                    backend="redis",
                    redis_url=bad_url,
                    multi_worker_expected=True,
                    fail_closed=True,
                    predict_limit=2,
                )
            )
            try:
                self.assertFalse(asyncio.run(bad_limiter.ping_store()))
            finally:
                asyncio.run(bad_limiter.aclose())

        # Direct real store ping & atomic sliding-window check
        direct_store = RedisSlidingWindowStore(url, key_prefix=f"agropulse:ci7:{run_nonce}")
        direct_limiter = RateLimiter(
            config=RateLimitConfig(
                enabled=True,
                backend="redis",
                redis_url=url,
                multi_worker_expected=True,
                fail_closed=True,
                predict_limit=2,
            ),
            store=direct_store,
        )
        try:
            self.assertTrue(asyncio.run(direct_limiter.ping_store()))
            d1 = asyncio.run(direct_store.check_and_consume(f"direct:{run_nonce}", 2, 60))
            d2 = asyncio.run(direct_store.check_and_consume(f"direct:{run_nonce}", 2, 60))
            d3 = asyncio.run(direct_store.check_and_consume(f"direct:{run_nonce}", 2, 60))
            self.assertTrue(d1.allowed and d2.allowed)
            self.assertFalse(d3.allowed)
            self.assertEqual(d1.store_backend, "redis")
        finally:
            asyncio.run(direct_limiter.aclose())

        # 2. Two independent OS uvicorn workers sharing real Redis 7 rate-limit state
        # Use isolated temp AppDB + canonical MarketRepository schema so CI runners do not require gitignored local DBs.
        from services.market_repository import MarketRepository

        shared_app_db_path = self.tmp_root / f"redis7_workers_{run_nonce}.db"
        temp_app_db = AppDatabase(db_path=shared_app_db_path)
        temp_market_db_path = self.tmp_root / f"redis7_market_{run_nonce}.db"
        MarketRepository(db_path=temp_market_db_path)
        model_dir = self.tmp_root / f"models_redis7_{run_nonce}"
        model_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("crop_price_v2.joblib", "metadata_v2.joblib", "scaler_v2.joblib"):
            src_file = BACKEND_DIR / "models" / fname
            if src_file.exists():
                shutil.copy2(src_file, model_dir / fname)

        p1 = _find_free_port()
        p2 = _find_free_port()
        worker_env = os.environ.copy()
        worker_env.update(
            {
                "ENV": "development",
                "SECRET_KEY": f"redis7-ci-worker-secret-{run_nonce}",
                "ADMIN_API_KEY": f"redis7-ci-admin-key-{run_nonce}",
                "MARKET_DB_PATH": str(temp_market_db_path),
                "APP_DB_PATH": str(shared_app_db_path),
                "MODEL_STORAGE_PATH": str(model_dir),
                "RATE_LIMIT_ENABLED": "true",
                "RATE_LIMIT_MULTI_WORKER": "true",
                "RATE_LIMIT_BACKEND": "redis",
                "RATE_LIMIT_REDIS_URL": url,
                "RATE_LIMIT_PREDICT_PER_MINUTE": "3",
                "RATE_LIMIT_FAIL_CLOSED": "true",
                "TRUSTED_PROXY_CIDRS": "127.0.0.1/32",
            }
        )
        log1_path = self.tmp_root / "redis7_worker1.log"
        log2_path = self.tmp_root / "redis7_worker2.log"
        log1 = log1_path.open("wb")
        log2 = log2_path.open("wb")
        proc1 = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p1), "--no-proxy-headers"],
            cwd=str(BACKEND_DIR),
            env=worker_env,
            stdout=log1,
            stderr=log1,
        )
        proc2 = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p2), "--no-proxy-headers"],
            cwd=str(BACKEND_DIR),
            env=worker_env,
            stdout=log2,
            stderr=log2,
        )
        try:
            for proc, lpath, base_url in (
                (proc1, log1_path, f"http://127.0.0.1:{p1}"),
                (proc2, log2_path, f"http://127.0.0.1:{p2}"),
            ):
                ready = False
                for _ in range(40):
                    if proc.poll() is not None:
                        err_out = lpath.read_text(encoding="utf-8", errors="replace")
                        self.fail(f"Redis 7 worker {base_url} exited early ({proc.returncode}): {err_out[-800:]}")
                    try:
                        st, _, body = _http_req("GET", f"{base_url}/health/ready")
                        if st == 200 and body.get("status") == "ready":
                            ready = True
                            break
                    except Exception:
                        pass
                    time.sleep(0.5)
                self.assertTrue(ready, f"Redis 7 worker {base_url} did not become ready")

            st_h, _, body_h = _http_req("GET", f"http://127.0.0.1:{p1}/health")
            self.assertEqual(st_h, 200)
            self.assertEqual(body_h["dependencies"]["rate_limiter"]["backend"], "redis")
            self.assertTrue(body_h["dependencies"]["rate_limiter"]["shared"])
            self.assertFalse(body_h["dependencies"]["rate_limiter"]["fallback_active"])

            predict_payload = {
                "crop_name": "Wheat",
                "rainfall": 900.0,
                "temperature": 26.0,
                "demand": 5.0,
                "region_id": 1,
            }
            shared_ip = f"198.51.100.{100 + (int(run_nonce[:2], 16) % 100)}"
            client_hdr = {"X-Forwarded-For": shared_ip}
            r1_st, r1_h, _ = _http_req("POST", f"http://127.0.0.1:{p1}/predict", payload=predict_payload, headers=client_hdr)
            r2_st, r2_h, _ = _http_req("POST", f"http://127.0.0.1:{p2}/predict", payload=predict_payload, headers=client_hdr)
            r3_st, r3_h, _ = _http_req("POST", f"http://127.0.0.1:{p1}/predict", payload=predict_payload, headers=client_hdr)
            r4_st, r4_h, _ = _http_req("POST", f"http://127.0.0.1:{p2}/predict", payload=predict_payload, headers=client_hdr)
            self.assertEqual([r1_st, r2_st, r3_st], [200, 200, 200])
            self.assertEqual(
                [r1_h.get("x-ratelimit-remaining"), r2_h.get("x-ratelimit-remaining"), r3_h.get("x-ratelimit-remaining")],
                ["2", "1", "0"],
            )
            self.assertEqual(r4_st, 429)
            self.assertIn("retry-after", r4_h)
        finally:
            for proc in (proc1, proc2):
                if proc.poll() is None:
                    proc.terminate()
            for proc in (proc1, proc2):
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            log1.close()
            log2.close()

        # 3. Fail-closed outage (HTTP 503 + Retry-After: 5) against unreachable Redis port
        dead_port = _find_free_port()
        dead_url = f"redis://127.0.0.1:{dead_port}/0"
        dead_store = RedisSlidingWindowStore(dead_url, key_prefix=f"agropulse:ci7dead:{run_nonce}", max_retries=0, connect_timeout=0.3, socket_timeout=0.3)
        fail_closed_app = app_main.create_app(rate_limit_store=dead_store)
        fail_closed_app.state.rate_limiter = RateLimiter(
            config=RateLimitConfig(
                enabled=True,
                backend="redis",
                redis_url=dead_url,
                multi_worker_expected=True,
                fail_closed=True,
                predict_limit=2,
            ),
            store=dead_store,
        )
        from unittest.mock import patch

        with (
            patch.object(app_main, "app_database", temp_app_db),
            patch.object(app_main.statistical_forecast_service, "db_path", temp_market_db_path),
        ):
            with TestClient(fail_closed_app) as fc_client:
                r503 = fc_client.post(
                    "/predict",
                    json={"crop_name": "Wheat", "rainfall": 900.0, "temperature": 26.0, "demand": 5.0, "region_id": 1},
                )
                self.assertEqual(r503.status_code, 503)
                self.assertEqual(r503.headers.get("Retry-After"), "5")

            # 4. Degraded memory fallback & real Redis 7 recovery clears fallback_active
            class _FaultInjectableRedisProxy:
                backend_name = "redis"
                is_shared = True

                def __init__(self, inner: RedisSlidingWindowStore) -> None:
                    self._inner = inner
                    self.inject_outage = False

                async def ping(self) -> bool:
                    if self.inject_outage:
                        return False
                    return await self._inner.ping()

                async def check_and_consume(self, key: str, limit: int, window_seconds: int):
                    if self.inject_outage:
                        raise RateLimitStoreUnavailableError("Simulated transient Redis 7 partition")
                    return await self._inner.check_and_consume(key, limit, window_seconds)

                def reset(self) -> None:
                    self._inner.reset()

                async def aclose(self) -> None:
                    await self._inner.aclose()

            fb_proxy = _FaultInjectableRedisProxy(RedisSlidingWindowStore(url, key_prefix=f"agropulse:ci7fb:{run_nonce}"))
            fb_app = app_main.create_app(rate_limit_store=fb_proxy)
            fb_app.state.rate_limiter = RateLimiter(
                config=RateLimitConfig(
                    enabled=True,
                    backend="redis",
                    redis_url=url,
                    multi_worker_expected=True,
                    fail_closed=False,
                    predict_limit=2,
                ),
                store=fb_proxy,
            )
            with TestClient(fb_app) as fb_client:
                # Healthy baseline against real Redis 7
                self.assertEqual(fb_client.get("/health/ready").status_code, 200)
                rl_ok = fb_client.get("/health").json()["dependencies"]["rate_limiter"]
                self.assertTrue(rl_ok["shared"])
                self.assertFalse(rl_ok["fallback_active"])

                # Inject outage -> degrades cleanly to memory fallback (still enforcing limits)
                fb_proxy.inject_outage = True
                p_body = {"crop_name": "Wheat", "rainfall": 900.0, "temperature": 26.0, "demand": 5.0, "region_id": 1}
                f1 = fb_client.post("/predict", json=p_body)
                f2 = fb_client.post("/predict", json=p_body)
                f3 = fb_client.post("/predict", json=p_body)
                self.assertEqual([f1.status_code, f2.status_code, f3.status_code], [200, 200, 429])
                self.assertEqual(f1.headers.get("X-RateLimit-Mode"), "degraded-memory-fallback")
                self.assertEqual(f3.headers.get("X-RateLimit-Mode"), "degraded-memory-fallback")
                rl_deg = fb_client.get("/health").json()["dependencies"]["rate_limiter"]
                self.assertTrue(rl_deg["fallback_active"])
                self.assertFalse(rl_deg["shared"])
                self.assertEqual(rl_deg["backend"], "memory_fallback")

                # Recovery -> /health/ready pings real Redis 7 and clears fallback_active
                fb_proxy.inject_outage = False
                self.assertEqual(fb_client.get("/health/ready").status_code, 200)
                rl_rec = fb_client.get("/health").json()["dependencies"]["rate_limiter"]
                self.assertFalse(rl_rec["fallback_active"])
                self.assertTrue(rl_rec["shared"])
                self.assertEqual(rl_rec["backend"], "redis")

        print(
            "[P5.1_REAL_REDIS7_CI_JSON]",
            json.dumps(
                {
                    "redis_version": redis_version,
                    "auth_verified": bool(password),
                    "wrongpass_rejected": bool(password),
                    "two_worker_cross_limit": [200, 200, 200, 429],
                    "fail_closed_outage": 503,
                    "degraded_fallback_and_recovery": "PASS",
                }
            ),
        )


if __name__ == "__main__":
    unittest.main()
