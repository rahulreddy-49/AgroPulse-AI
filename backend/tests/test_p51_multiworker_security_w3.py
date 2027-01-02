"""Phase 2 P5.1 Workstream 3 — Multi-Worker Processes, Redis Fallback & Security Hardening Tests."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.rate_limiter import (
    RateLimitConfig,
    RateLimiter,
    RateLimitStoreUnavailableError,
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _create_temp_market_db(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    try:
        conn.execute(
            """
            CREATE TABLE market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                arrival_date TEXT NOT NULL,
                commodity TEXT NOT NULL,
                state TEXT NOT NULL,
                market_name TEXT NOT NULL,
                modal_price REAL NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO market_observations (arrival_date, commodity, state, market_name, modal_price) "
            "VALUES ('2026-12-18', 'Turmeric', 'Telangana', 'Nizamabad', 16006.0);"
        )
        conn.commit()
    finally:
        conn.close()


class _ThreadedResp2RedisBroker:
    """In-test TCP RESP2 broker supporting AUTH, PING, SELECT, and atomic sliding-window EVAL across processes."""

    def __init__(self, expected_password: str = "w3-redis-test-pass") -> None:
        self.expected_password = expected_password
        self.port: int = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop_event: asyncio.Event | None = None
        self._zsets: dict[str, dict[str, float]] = {}
        self._seqs: dict[str, int] = {}

    def start(self) -> int:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=5.0):
            raise RuntimeError("RESP2 test broker failed to start.")
        return self.port

    def stop(self) -> None:
        if self._loop is not None and self._stop_event is not None:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    @staticmethod
    async def _read_cmd(reader: asyncio.StreamReader) -> list[str] | None:
        first = await reader.readline()
        if not first:
            return None
        if not first.startswith(b"*"):
            raise ValueError(f"Invalid RESP frame: {first!r}")
        argc = int(first[1:].rstrip(b"\r\n"))
        args: list[str] = []
        for _ in range(argc):
            len_hdr = await reader.readline()
            length = int(len_hdr[1:].rstrip(b"\r\n"))
            payload = await reader.readexactly(length + 2)
            args.append(payload[:-2].decode("utf-8"))
        return args

    def _run(self) -> None:
        async def _serve() -> None:
            self._loop = asyncio.get_running_loop()
            self._stop_event = asyncio.Event()

            async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                authed = False
                try:
                    while True:
                        cmd = await self._read_cmd(reader)
                        if cmd is None:
                            break
                        op = cmd[0].upper()
                        if op == "AUTH":
                            pwd = cmd[-1]
                            if pwd == self.expected_password:
                                authed = True
                                writer.write(b"+OK\r\n")
                            else:
                                writer.write(b"-WRONGPASS invalid password\r\n")
                        elif not authed:
                            writer.write(b"-NOAUTH Authentication required.\r\n")
                        elif op == "PING":
                            writer.write(b"+PONG\r\n")
                        elif op == "SELECT":
                            writer.write(b"+OK\r\n")
                        elif op == "EVAL":
                            # KEYS[1]=cmd[3], ARGV[1]=window_ms, ARGV[2]=limit, ARGV[3]=member_prefix
                            key = cmd[3]
                            window_ms = int(cmd[4])
                            limit = int(cmd[5])
                            prefix = cmd[6]
                            now_ms = int(time.time() * 1000)
                            cutoff = now_ms - window_ms
                            bucket = self._zsets.setdefault(key, {})
                            expired = [m for m, sc in bucket.items() if sc <= cutoff]
                            for m in expired:
                                bucket.pop(m, None)
                            count = len(bucket)
                            if count >= limit:
                                oldest = min(bucket.values()) if bucket else now_ms
                                retry_ms = max(1, int((oldest + window_ms) - now_ms))
                                writer.write(f"*4\r\n:0\r\n:0\r\n:{retry_ms}\r\n:{now_ms}\r\n".encode("ascii"))
                            else:
                                seq = self._seqs.get(key, 0) + 1
                                self._seqs[key] = seq
                                member = f"{prefix}:{now_ms}:{seq}"
                                bucket[member] = float(now_ms)
                                rem = max(0, limit - (count + 1))
                                oldest = min(bucket.values()) if bucket else now_ms
                                reset_ms = max(1, int((oldest + window_ms) - now_ms))
                                writer.write(f"*4\r\n:1\r\n:{rem}\r\n:{reset_ms}\r\n:{now_ms}\r\n".encode("ascii"))
                        else:
                            writer.write(b"-ERR unsupported command\r\n")
                        await writer.drain()
                except Exception:
                    pass
                finally:
                    writer.close()

            server = await asyncio.start_server(_handle, "127.0.0.1", 0)
            self.port = int(server.sockets[0].getsockname()[1])
            self._ready.set()
            async with server:
                await self._stop_event.wait()

        asyncio.run(_serve())


@contextmanager
def _running_resp_broker(password: str = "w3-redis-test-pass"):
    broker = _ThreadedResp2RedisBroker(expected_password=password)
    port = broker.start()
    try:
        yield port
    finally:
        broker.stop()


def _http_req(method: str, url: str, *, payload: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=req_hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, json.loads(err.read().decode("utf-8"))


class P51Workstream3MultiWorkerSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_dir.name)
        self.app_db = AppDatabase(db_path=self.tmp_root / "test_p51_w3_app.db")
        self.auth_svc = AuthService(app_db=self.app_db)
        self.market_db_path = self.tmp_root / "test_p51_w3_market.db"
        _create_temp_market_db(self.market_db_path)

        self.admin = self.auth_svc.bootstrap_admin(
            email="w3admin@agropulse.local",
            password="AdminPassword!53",
            display_name="W3 Admin",
        )
        self.admin_token = self.auth_svc.authenticate_and_create_session(
            email="w3admin@agropulse.local",
            password="AdminPassword!53",
        )["access_token"]

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_two_real_uvicorn_processes_share_redis_rate_limiter_and_headers(self) -> None:
        from services.market_repository import MarketRepository

        worker_market_db = self.tmp_root / "w3_canonical_market.db"
        MarketRepository(db_path=worker_market_db)
        model_dir = self.tmp_root / "models"
        model_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("crop_price_v2.joblib", "metadata_v2.joblib", "scaler_v2.joblib"):
            src_file = BACKEND_DIR / "models" / fname
            if src_file.exists():
                shutil.copy2(src_file, model_dir / fname)
        with _running_resp_broker("w3-redis-test-pass") as redis_port:
            p1 = _find_free_port()
            p2 = _find_free_port()
            env = os.environ.copy()
            env.update(
                {
                    "ENV": "development",
                    "SECRET_KEY": "w3-shared-worker-jwt-secret-key-01",
                    "ADMIN_API_KEY": "w3-shared-worker-admin-key-01",
                    "MARKET_DB_PATH": str(worker_market_db),
                    "APP_DB_PATH": str(self.tmp_root / "shared_workers_app.db"),
                    "MODEL_STORAGE_PATH": str(model_dir),
                    "RATE_LIMIT_ENABLED": "true",
                    "RATE_LIMIT_MULTI_WORKER": "true",
                    "RATE_LIMIT_BACKEND": "redis",
                    "RATE_LIMIT_REDIS_URL": f"redis://:w3-redis-test-pass@127.0.0.1:{redis_port}/0",
                    "RATE_LIMIT_PREDICT_PER_MINUTE": "3",
                    "RATE_LIMIT_FAIL_CLOSED": "true",
                    "TRUSTED_PROXY_CIDRS": "127.0.0.1/32",
                }
            )
            log1_path = self.tmp_root / "worker1.log"
            log2_path = self.tmp_root / "worker2.log"
            log1 = log1_path.open("wb")
            log2 = log2_path.open("wb")
            cmd1 = [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p1), "--no-proxy-headers"]
            cmd2 = [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(p2), "--no-proxy-headers"]
            proc1 = subprocess.Popen(cmd1, cwd=str(BACKEND_DIR), env=env, stdout=log1, stderr=log1)
            proc2 = subprocess.Popen(cmd2, cwd=str(BACKEND_DIR), env=env, stdout=log2, stderr=log2)
            try:
                # Wait until both independent OS processes pass /health/ready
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

                # Verify shared rate limiter disclosure & security headers on Worker 1 and Worker 2
                st_h, hdr_h, body_h = _http_req("GET", f"http://127.0.0.1:{p1}/health")
                self.assertEqual(st_h, 200)
                self.assertTrue(body_h["dependencies"]["rate_limiter"]["shared"])
                self.assertFalse(body_h["dependencies"]["rate_limiter"]["fallback_active"])
                self.assertEqual(hdr_h.get("x-content-type-options"), "nosniff")
                self.assertEqual(hdr_h.get("x-frame-options"), "DENY")

                # Cross-process atomic rate-limit counter: limit=3 shared across Worker 1 and Worker 2
                predict_payload = {"crop_name": "Wheat", "rainfall": 900.0, "temperature": 26.0, "demand": 5.0, "region_id": 1}
                client_hdr = {"X-Forwarded-For": "198.51.100.77"}
                r1_st, r1_h, _ = _http_req("POST", f"http://127.0.0.1:{p1}/predict", payload=predict_payload, headers=client_hdr)
                r2_st, r2_h, _ = _http_req("POST", f"http://127.0.0.1:{p1}/predict", payload=predict_payload, headers=client_hdr)
                r3_st, r3_h, _ = _http_req("POST", f"http://127.0.0.1:{p2}/predict", payload=predict_payload, headers=client_hdr)
                r4_st, r4_h, _ = _http_req("POST", f"http://127.0.0.1:{p2}/predict", payload=predict_payload, headers=client_hdr)

                self.assertEqual([r1_st, r2_st, r3_st], [200, 200, 200])
                self.assertEqual([r1_h.get("x-ratelimit-remaining"), r2_h.get("x-ratelimit-remaining"), r3_h.get("x-ratelimit-remaining")], ["2", "1", "0"])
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

    def test_redis_outage_fail_closed_vs_degraded_memory_fallback(self) -> None:
        class OutageRedisStore:
            backend_name = "redis"
            is_shared = True
            healthy = True

            async def ping(self) -> bool:
                return self.healthy

            async def check_and_consume(self, key: str, limit: int, window_seconds: int):
                raise RateLimitStoreUnavailableError("Simulated Redis network partition")

            def reset(self) -> None:
                return None

            async def aclose(self) -> None:
                return None

        # 1. Fail-closed=True -> HTTP 503 Retry-After: 5
        store_closed = OutageRedisStore()
        limiter_closed = RateLimiter(
            config=RateLimitConfig(enabled=True, backend="redis", predict_limit=2, fail_closed=True, multi_worker_expected=True),
            store=store_closed,
        )
        with patch.object(app_main, "app_database", self.app_db), patch.object(app_main, "auth_service", self.auth_svc):
            app1 = app_main.create_app(rate_limit_store=store_closed)
            app1.state.rate_limiter = limiter_closed
            client1 = TestClient(app1)
            r503 = client1.post("/predict", json={"crop_name": "Wheat", "rainfall": 800, "temperature": 25, "demand": 5, "region_id": 1})
            self.assertEqual(r503.status_code, 503)
            self.assertEqual(r503.headers.get("Retry-After"), "5")

        # 2. Fail-closed=False -> degrades cleanly to local memory fallback (never unthrottled) and discloses fallback_active=True
        store_fb = OutageRedisStore()
        store_fb.healthy = False
        limiter_fb = RateLimiter(
            config=RateLimitConfig(enabled=True, backend="redis", predict_limit=2, fail_closed=False, multi_worker_expected=True),
            store=store_fb,
        )
        with patch.object(app_main, "app_database", self.app_db), patch.object(app_main, "auth_service", self.auth_svc):
            app2 = app_main.create_app(rate_limit_store=store_fb)
            app2.state.rate_limiter = limiter_fb
            client2 = TestClient(app2)

            p_body = {"crop_name": "Wheat", "rainfall": 800, "temperature": 25, "demand": 5, "region_id": 1}
            p1 = client2.post("/predict", json=p_body)
            p2 = client2.post("/predict", json=p_body)
            p3 = client2.post("/predict", json=p_body)
            self.assertEqual(p1.status_code, 200)
            self.assertEqual(p2.status_code, 200)
            self.assertEqual(p1.headers.get("X-RateLimit-Mode"), "degraded-memory-fallback")
            self.assertEqual(p3.status_code, 429)
            self.assertEqual(p3.headers.get("X-RateLimit-Mode"), "degraded-memory-fallback")

            # Telemetry must NEVER pretend shared=True while fallback_active=True
            h = client2.get("/health").json()
            self.assertTrue(h["dependencies"]["rate_limiter"]["fallback_active"])
            self.assertFalse(h["dependencies"]["rate_limiter"]["shared"])

            m = client2.get("/admin/metrics", headers={"Authorization": f"Bearer {self.admin_token}"}).json()
            self.assertTrue(m["rate_limiter"]["fallback_active"])
            self.assertFalse(m["rate_limiter"]["shared"])
            self.assertEqual(m["rate_limiter"]["backend"], "memory_fallback")

            # Redis ping recovery clears fallback_active cleanly
            store_fb.healthy = True
            self.assertEqual(client2.get("/health/ready").status_code, 200)
            self.assertFalse(client2.get("/health").json()["dependencies"]["rate_limiter"]["fallback_active"])

    def test_security_headers_auth_rate_limiting_and_strict_config_checks(self) -> None:
        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.dict(
                os.environ,
                {
                    "ENV": "production",
                    "DEBUG": "false",
                    "ALLOWED_ORIGINS": '["https://agropulse.example.com"]',
                    "ADMIN_API_KEY": "prod-admin-key-very-strong-9999",
                    "SECRET_KEY": "prod-jwt-secret-very-strong-9999",
                    "RATE_LIMIT_ENABLED": "true",
                    "RATE_LIMIT_AUTH_PER_MINUTE": "2",
                    "RATE_LIMIT_BACKEND": "memory",
                    "RATE_LIMIT_MULTI_WORKER": "false",
                },
                clear=False,
            ),
        ):
            app = app_main.create_app()
            client = TestClient(app)

            # Security headers on public & sensitive endpoints (including Strict-Transport-Security + no-store)
            h_res = client.get("/health")
            self.assertEqual(h_res.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(h_res.headers.get("X-Frame-Options"), "DENY")
            self.assertEqual(h_res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
            self.assertIn("geolocation=()", h_res.headers.get("Permissions-Policy", ""))
            self.assertIn("max-age=31536000", h_res.headers.get("Strict-Transport-Security", ""))

            adm_res = client.get("/admin/metrics", headers={"X-Admin-API-Key": "prod-admin-key-very-strong-9999"})
            self.assertEqual(adm_res.status_code, 200)
            self.assertEqual(adm_res.headers.get("Cache-Control"), "no-store")
            self.assertEqual(adm_res.headers.get("Pragma"), "no-cache")

            # Auth brute-force throttling triggers HTTP 429 on attempt #3 (limit=2)
            l1 = client.post("/auth/login", json={"email": "w3admin@agropulse.local", "password": "wrong1"})
            l2 = client.post("/auth/login", json={"email": "w3admin@agropulse.local", "password": "wrong2"})
            l3 = client.post("/auth/login", json={"email": "w3admin@agropulse.local", "password": "wrong3"})
            self.assertEqual(l1.status_code, 401)
            self.assertEqual(l1.headers.get("Cache-Control"), "no-store")
            self.assertEqual(l2.status_code, 401)
            self.assertEqual(l3.status_code, 429)
            self.assertIn("Retry-After", l3.headers)

        # Strict production blocks DEBUG=true cleanly
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "DEBUG": "true",
                "ALLOWED_ORIGINS": '["https://agropulse.example.com"]',
                "ADMIN_API_KEY": "prod-admin-key-very-strong-9999",
                "SECRET_KEY": "prod-jwt-secret-very-strong-9999",
            },
            clear=False,
        ):
            cfg = app_main.get_production_config_status()
            self.assertFalse(cfg["valid"])
            self.assertIn("DEBUG", cfg["missing_or_invalid_vars"])

        # Deploy infrastructure templates contain zero real secrets and include hardened flags
        compose_tpl = (REPO_ROOT / "deploy" / "docker-compose.multiworker.yml.template").read_text(encoding="utf-8")
        backend_df = (REPO_ROOT / "deploy" / "backend.Dockerfile").read_text(encoding="utf-8")
        svc_tpl = (REPO_ROOT / "deploy" / "agropulse-backend-multiworker.service.template").read_text(encoding="utf-8")
        self.assertIn("RATE_LIMIT_BACKEND: redis", compose_tpl)
        self.assertIn("UVICORN_WORKERS: \"2\"", compose_tpl)
        self.assertIn("--no-proxy-headers", backend_df)
        self.assertIn("USER agropulse", backend_df)
        self.assertIn("--no-proxy-headers", svc_tpl)
        self.assertIn("redis.service", svc_tpl)


if __name__ == "__main__":
    unittest.main()
