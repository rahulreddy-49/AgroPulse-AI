"""P1.2 Production Data Reliability, Caching & Observability test suite."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date, timedelta
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.app_db import (
    AppDatabase,
    _run_with_locked_retry,
    backup_sqlite_database,
    probe_sqlite_state,
)
from services.auth_service import AuthService
from services.forecast_cache import ForecastResultCache, build_deterministic_cache_key
from services.ml_service import CropPriceModel
from services.observability import RuntimeMetricsRegistry
from services.rate_limiter import (
    EndpointPolicy,
    RateLimitConfig,
    RateLimiter,
    RateLimitStoreUnavailableError,
    RedisSlidingWindowStore,
)
from services.statistical_forecast_service import StatisticalForecastService


class FakeClock:
    def __init__(self, initial_wall: float = 1_760_000_000.0) -> None:
        self.wall = initial_wall

    def time(self) -> float:
        return self.wall

    def advance(self, seconds: float) -> None:
        self.wall += seconds


async def _read_resp_array(reader: asyncio.StreamReader) -> list[str] | None:
    first = await reader.readline()
    if not first:
        return None
    if not first.startswith(b"*"):
        raise ValueError(f"Expected RESP array, got {first!r}")
    count = int(first[1:].rstrip(b"\r\n"))
    items: list[str] = []
    for _ in range(count):
        len_line = await reader.readline()
        length = int(len_line[1:].rstrip(b"\r\n"))
        data = await reader.readexactly(length + 2)
        items.append(data[:-2].decode("utf-8"))
    return items


@asynccontextmanager
async def _p12_resp_redis_server(*, expected_password: str | None = None, clock: FakeClock | None = None):
    """In-process RESP2 server supporting PING, AUTH, SELECT, and EVAL for rate-limit tests."""
    local_clock = clock or FakeClock()
    zsets: dict[str, dict[str, float]] = {}
    seqs: dict[str, int] = {}
    state = {"fail_eval": False, "hang_ping": False}

    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        authed = expected_password is None
        try:
            while True:
                cmd = await _read_resp_array(reader)
                if not cmd:
                    break
                op = cmd[0].upper()
                if op == "AUTH":
                    pwd = cmd[-1]
                    if expected_password and pwd == expected_password:
                        authed = True
                        writer.write(b"+OK\r\n")
                    else:
                        writer.write(b"-WRONGPASS invalid password\r\n")
                elif not authed:
                    writer.write(b"-NOAUTH Authentication required.\r\n")
                elif op == "PING":
                    if state["hang_ping"]:
                        await asyncio.sleep(2.0)
                    writer.write(b"+PONG\r\n")
                elif op == "SELECT":
                    writer.write(b"+OK\r\n")
                elif op == "EVAL":
                    if state["fail_eval"]:
                        writer.write(b"-ERR simulated redis failure\r\n")
                        await writer.drain()
                        continue
                    key = cmd[3]
                    window_ms = int(cmd[4])
                    limit = int(cmd[5])
                    nonce = cmd[6]
                    now_ms = int(local_clock.time() * 1000)
                    cutoff = now_ms - window_ms
                    bucket = zsets.setdefault(key, {})
                    expired = [m for m, ts in bucket.items() if ts <= cutoff]
                    for m in expired:
                        del bucket[m]
                    if len(bucket) >= limit:
                        oldest_ts = min(bucket.values()) if bucket else now_ms
                        retry_ms = max(1, int((oldest_ts + window_ms) - now_ms))
                        reply = [0, 0, retry_ms, now_ms]
                    else:
                        seqs[key] = seqs.get(key, 0) + 1
                        member = f"{nonce}:{now_ms}:{seqs[key]}"
                        bucket[member] = float(now_ms)
                        oldest_ts = min(bucket.values())
                        reset_ms = max(1, int((oldest_ts + window_ms) - now_ms))
                        remaining = max(0, limit - len(bucket))
                        reply = [1, remaining, reset_ms, now_ms]
                    writer.write(f"*{len(reply)}\r\n".encode("ascii"))
                    for val in reply:
                        writer.write(f":{val}\r\n".encode("ascii"))
                else:
                    writer.write(b"-ERR unsupported command\r\n")
                await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield port, state
    finally:
        server.close()
        await server.wait_closed()


def _build_temp_market_db(db_path: Path) -> None:
    """Create a tiny isolated market SQLite DB for statistical forecast cache tests."""
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE market_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            arrival_date TEXT NOT NULL,
            state TEXT,
            district TEXT,
            market TEXT,
            commodity TEXT,
            variety TEXT,
            grade TEXT,
            canonical_crop_id TEXT NOT NULL,
            canonical_market_id TEXT NOT NULL,
            min_price REAL,
            max_price REAL,
            modal_price REAL NOT NULL,
            price_unit TEXT,
            source_dataset_id TEXT,
            source_name TEXT,
            ingested_at TEXT,
            verification_status TEXT NOT NULL
        );
        """
    )
    rows = []
    start_d = date(2026, 9, 1)
    for idx in range(65):
        day_str = (start_d + timedelta(days=idx)).isoformat()
        price = 2400.0 + idx * 6.5
        rows.append(
            (
                day_str,
                "Telangana",
                "Nizamabad",
                "Nizamabad",
                "Wheat",
                "Lokwan",
                "FAQ",
                "wheat",
                "telangana_nizamabad",
                price - 50.0,
                price + 50.0,
                price,
                "INR/Quintal",
                "test_src",
                "AGMARKNET",
                "2026-12-01T00:00:00Z",
                "verified_official",
            )
        )
    conn.executemany(
        """
        INSERT INTO market_observations (
            arrival_date, state, district, market, commodity, variety, grade,
            canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
            price_unit, source_dataset_id, source_name, ingested_at, verification_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    conn.close()


class P12RedisRateLimiterTests(unittest.TestCase):
    def test_shared_redis_limits_across_two_workers_concurrency_expiry_and_breaker(self):
        async def run_scenario():
            clock = FakeClock()
            async with _p12_resp_redis_server(expected_password="secret_redis_pw", clock=clock) as (port, srv_state):
                redis_url = f"redis://:secret_redis_pw@127.0.0.1:{port}/0"
                store_w1 = RedisSlidingWindowStore(
                    redis_url,
                    key_prefix="agropulse:rl",
                    connect_timeout=0.5,
                    socket_timeout=0.5,
                    max_retries=0,
                    breaker_cooldown_seconds=5.0,
                    wall_clock=clock.time,
                )
                store_w2 = RedisSlidingWindowStore(
                    redis_url,
                    key_prefix="agropulse:rl",
                    connect_timeout=0.5,
                    socket_timeout=0.5,
                    max_retries=0,
                    breaker_cooldown_seconds=5.0,
                    wall_clock=clock.time,
                )
                try:
                    self.assertTrue(await store_w1.ping())
                    self.assertTrue(await store_w2.ping())

                    # Shared limit=5 across worker 1 & worker 2 under concurrent gather
                    decisions = await asyncio.gather(
                        store_w1.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                        store_w2.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                        store_w1.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                        store_w2.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                        store_w1.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                        store_w2.check_and_consume("predict:clientA", limit=5, window_seconds=60),
                    )
                    allowed_count = sum(1 for d in decisions if d.allowed)
                    blocked_count = sum(1 for d in decisions if not d.allowed)
                    self.assertEqual(allowed_count, 5)
                    self.assertEqual(blocked_count, 1)

                    # Window expiry restores quota cleanly
                    clock.advance(61.0)
                    after_expiry = await store_w2.check_and_consume("predict:clientA", limit=5, window_seconds=60)
                    self.assertTrue(after_expiry.allowed)
                    self.assertEqual(after_expiry.remaining, 4)

                    # Simulated transport/EVAL failure trips circuit breaker immediately
                    srv_state["fail_eval"] = True
                    with self.assertRaises(RateLimitStoreUnavailableError):
                        await store_w1.check_and_consume("predict:clientB", limit=5, window_seconds=60)
                    self.assertGreater(store_w1._breaker_open_until, clock.time())

                    # Subsequent calls fail fast via open breaker even before hitting server
                    srv_state["fail_eval"] = False
                    with self.assertRaises(RateLimitStoreUnavailableError) as breaker_ctx:
                        await store_w1.check_and_consume("predict:clientB", limit=5, window_seconds=60)
                    self.assertIn("circuit breaker", str(breaker_ctx.exception).lower())

                    # Cooldown expires and ping/recovery restores normal operation
                    clock.advance(6.0)
                    self.assertTrue(await store_w1.ping())
                    recovered = await store_w1.check_and_consume("predict:clientB", limit=5, window_seconds=60)
                    self.assertTrue(recovered.allowed)
                finally:
                    await store_w1.aclose()
                    await store_w2.aclose()

        asyncio.run(run_scenario())

    def test_http_endpoint_returns_429_and_retry_after_on_redis_limit(self):
        async def setup_and_call():
            clock = FakeClock()
            async with _p12_resp_redis_server(clock=clock) as (port, _srv_state):
                redis_url = f"redis://127.0.0.1:{port}/0"
                store = RedisSlidingWindowStore(redis_url, wall_clock=clock.time)
                with patch.dict(os.environ, {"RATE_LIMIT_CHAT_PER_MINUTE": "2", "RATE_LIMIT_WINDOW_SECONDS": "60"}, clear=False):
                    app = app_main.create_app(rate_limit_store=store)
                    transport = httpx.ASGITransport(app=app)
                    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                        with patch.object(
                            app_main.groq_service,
                            "chat_with_provider",
                            return_value=("Use drip irrigation.", "groq"),
                        ):
                            r1 = await client.post("/chat", json={"message": "hello 1", "crop": "Wheat"})
                            r2 = await client.post("/chat", json={"message": "hello 2", "crop": "Wheat"})
                            r3 = await client.post("/chat", json={"message": "hello 3", "crop": "Wheat"})
                    self.assertEqual(r1.status_code, 200)
                    self.assertEqual(r2.status_code, 200)
                    self.assertEqual(r3.status_code, 429)
                    self.assertTrue(int(r3.headers.get("Retry-After", "0")) >= 1)
                await store.aclose()

        asyncio.run(setup_and_call())


class P12SqliteReliabilityTests(unittest.TestCase):
    def test_app_db_concurrency_rollback_retry_fk_backup_and_wal_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "app.db"
            db = AppDatabase(db_path=db_path)

            # Retry helper succeeds after transient SQLite lock
            attempts = {"n": 0}

            def flaky_op():
                attempts["n"] += 1
                if attempts["n"] < 2:
                    raise sqlite3.OperationalError("database is locked")
                return "ok"

            self.assertEqual(_run_with_locked_retry(flaky_op, max_retries=2, base_delay=0.001), "ok")
            self.assertEqual(attempts["n"], 2)

            # Transaction rollback preserves clean prior state
            with self.assertRaises(RuntimeError):
                with db.connect(write=True) as conn:
                    conn.execute(
                        """
                        INSERT INTO users (id, email, display_name, password_hash, role, account_status, token_version, created_at, updated_at)
                        VALUES (?, ?, ?, ?, 'FARMER', 'ACTIVE', 1, '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                        """,
                        ("u-rollback", "rollback@example.com", "Rollback User", "hash"),
                    )
                    raise RuntimeError("abort tx")
            with db.connect(write=False) as conn:
                self.assertIsNone(
                    conn.execute("SELECT id FROM users WHERE email = ?", ("rollback@example.com",)).fetchone()
                )

            # Foreign key enforcement rejects orphan session row
            with self.assertRaises(sqlite3.IntegrityError):
                with db.connect(write=True) as conn:
                    conn.execute(
                        """
                        INSERT INTO user_sessions (id, family_id, user_id, refresh_token_hash, csrf_token_hash, expires_at, created_at)
                        VALUES (?, ?, ?, ?, ?, '2026-12-30T00:00:00Z', '2026-12-01T00:00:00Z')
                        """,
                        ("s-orphan", "fam-1", "nonexistent-user", "hashval", "csrfval"),
                    )

            # Concurrent readers + writers complete cleanly
            def worker(idx: int) -> str:
                uid = f"u-conc-{idx}"
                with db.connect(write=True) as conn:
                    conn.execute(
                        """
                        INSERT INTO users (id, email, display_name, password_hash, role, account_status, token_version, created_at, updated_at)
                        VALUES (?, ?, ?, ?, 'FARMER', 'ACTIVE', 1, '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                        """,
                        (uid, f"conc{idx}@example.com", f"Conc User {idx}", "argon2-placeholder"),
                    )
                with db.connect(write=False) as conn:
                    row = conn.execute("SELECT id FROM users WHERE id = ?", (uid,)).fetchone()
                    return str(row["id"])

            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(worker, range(12)))
            self.assertEqual(len(results), 12)

            cp = db.checkpoint_wal(mode="PASSIVE")
            self.assertEqual(len(cp), 3)
            status = db.get_reliability_status()
            self.assertEqual(status["integrity"], "ok")
            self.assertEqual(status["foreign_key_issues"], 0)
            self.assertEqual(status["journal_mode"], "wal")
            self.assertEqual(status["schema_version"], 7)

            backup_path = tmp_dir / "app_backup.db"
            backup_meta = backup_sqlite_database(db_path, backup_path)
            self.assertEqual(backup_meta["integrity"], "ok")
            backup_probe = probe_sqlite_state(backup_path)
            self.assertEqual(backup_probe["integrity"], "ok")

    def test_market_db_remains_read_only_delete_mode_with_expected_observations(self):
        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        market_db = get_market_db_path()
        probe = probe_sqlite_state(market_db)
        self.assertEqual(probe["integrity"], "ok")
        self.assertEqual(probe["journal_mode"], "delete")
        conn = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
        try:
            count = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
        finally:
            conn.close()
        if has_curated_market_db(market_db):
            self.assertEqual(count, 12427)
        else:
            self.assertGreaterEqual(count, 3)


class P12ForecastCacheTests(unittest.TestCase):
    def test_forecast_result_cache_ttl_maxsize_invalidation_error_fallback_and_namespaces(self):
        # Namespace isolation check
        rl_prefix = "agropulse:rl:endpoint:subj"
        fc_key = build_deterministic_cache_key("stat_forecast", {"crop_id": "wheat"})
        self.assertTrue(fc_key.startswith("agropulse:fcache:stat_forecast:"))
        self.assertFalse(fc_key.startswith("agropulse:rl:"))
        self.assertTrue(rl_prefix.startswith("agropulse:rl:"))

        # Maxsize eviction & error fallback with broken Redis client
        class FailingRedis:
            def get(self, _k):
                raise ConnectionError("redis get down")

            def set(self, _k, _v, ttl=60):
                raise ConnectionError("redis set down")

        cache = ForecastResultCache(namespace="unit_test", ttl_seconds=1.0, maxsize=2, redis_client=FailingRedis())
        calls = {"n": 0}

        def compute(val: int):
            calls["n"] += 1
            return {"val": val}

        res1, hit1 = cache.get_or_compute({"id": 1}, lambda: compute(1))
        res1_again, hit1_again = cache.get_or_compute({"id": 1}, lambda: compute(1))
        self.assertFalse(hit1)
        self.assertTrue(hit1_again)
        self.assertEqual(res1, res1_again)
        self.assertEqual(calls["n"], 1)
        self.assertGreaterEqual(cache.get_stats()["backend_errors"], 1)

        # Failed computations are never cached
        with self.assertRaises(ValueError):
            cache.get_or_compute({"id": "bad"}, lambda: (_ for _ in ()).throw(ValueError("boom")))
        self.assertIsNone(cache.get({"id": "bad"}))

        # Maxsize=2 evicts oldest when 2 more keys added
        cache.get_or_compute({"id": 2}, lambda: compute(2))
        cache.get_or_compute({"id": 3}, lambda: compute(3))
        self.assertIsNone(cache.get({"id": 1}))

        # Invalidation bumps epoch & clears memory
        cache.invalidate()
        self.assertIsNone(cache.get({"id": 3}))
        self.assertEqual(cache.get_stats()["epoch"], 1)

        # TTL expiration
        short_cache = ForecastResultCache(namespace="ttl_test", ttl_seconds=0.05, maxsize=8)
        short_cache.set({"id": "x"}, {"ok": True})
        self.assertEqual(short_cache.get({"id": "x"}), {"ok": True})
        time.sleep(0.08)
        self.assertIsNone(short_cache.get({"id": "x"}))

    def test_statistical_service_and_ml_model_forecast_caching(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "market_test.db"
            _build_temp_market_db(db_path)

            stat_svc = StatisticalForecastService(db_path=db_path)
            r1 = stat_svc.get_series_forecasts(
                market_id="telangana_nizamabad",
                crop_id="wheat",
                variety="Lokwan",
                grade="FAQ",
                horizons=[7],
            )
            stats_after_miss = stat_svc.get_cache_stats()["forecast_results"]
            self.assertEqual(stats_after_miss["misses"], 1)
            self.assertEqual(stats_after_miss["hits"], 0)

            # Identical request hits forecast cache
            r2 = stat_svc.get_series_forecasts(
                market_id="telangana_nizamabad",
                crop_id="wheat",
                variety="Lokwan",
                grade="FAQ",
                horizons=[7],
            )
            self.assertEqual(r1["forecasts"]["h=7"]["forecast_value"], r2["forecasts"]["h=7"]["forecast_value"])
            self.assertIsNotNone(r1["forecasts"]["h=7"]["forecast_value"])
            self.assertEqual(stat_svc.get_cache_stats()["forecast_results"]["hits"], 1)

            # Changed horizon misses cache
            stat_svc.get_series_forecasts(
                market_id="telangana_nizamabad",
                crop_id="wheat",
                variety="Lokwan",
                grade="FAQ",
                horizons=[3],
            )
            self.assertEqual(stat_svc.get_cache_stats()["forecast_results"]["misses"], 2)

            # DB watermark bump invalidates stale key naturally
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                """
                INSERT INTO market_observations (
                    arrival_date, state, district, market, commodity, variety, grade,
                    canonical_crop_id, canonical_market_id, min_price, max_price, modal_price,
                    price_unit, source_dataset_id, source_name, ingested_at, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "2026-12-01", "Telangana", "Nizamabad", "Nizamabad", "Wheat", "Lokwan", "FAQ",
                    "wheat", "telangana_nizamabad", 2600.0, 2700.0, 2650.0, "INR/Quintal",
                    "test_src", "AGMARKNET", "2026-12-02T00:00:00Z", "verified_official",
                ),
            )
            conn.commit()
            conn.close()
            stat_svc.get_series_forecasts(
                market_id="telangana_nizamabad",
                crop_id="wheat",
                variety="Lokwan",
                grade="FAQ",
                horizons=[7],
            )
            self.assertEqual(stat_svc.get_cache_stats()["forecast_results"]["misses"], 3)

            # CropPriceModel prediction cache hit/miss & artifact invalidation
            model_dir = tmp_dir / "models"
            model_dir.mkdir(parents=True, exist_ok=True)
            model = CropPriceModel(model_dir=model_dir, auto_init=False)
            csv_lines = ["rainfall,temperature,demand,region_id,price"]
            for i in range(30):
                csv_lines.append(f"{500 + i * 20},{22 + (i % 8)},{4.0 + (i % 5)},{i % 4},{2300 + i * 25}")
            model.train_on_csv(io.BytesIO("\n".join(csv_lines).encode("utf-8")))

            p1 = model.predict(rainfall=800.0, temperature=26.0, demand=6.0, region_id=1, crop_name="Wheat")
            p2 = model.predict(rainfall=800.0, temperature=26.0, demand=6.0, region_id=1, crop_name="Wheat")
            self.assertEqual(p1, p2)
            self.assertEqual(model.predict_cache.get_stats()["hits"], 1)
            self.assertEqual(model.predict_cache.get_stats()["misses"], 1)

            # Changed feature misses
            model.predict(rainfall=950.0, temperature=26.0, demand=6.0, region_id=1, crop_name="Wheat")
            self.assertEqual(model.predict_cache.get_stats()["misses"], 2)

            # load_all() invalidates prediction cache
            model.load_all()
            self.assertGreaterEqual(model.predict_cache.get_stats()["invalidations"], 1)


class P12ObservabilityHealthAndConfigTests(unittest.TestCase):
    def test_health_ready_metrics_rbac_and_production_config_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            iso_db = AppDatabase(db_path=tmp_dir / "iso_app.db")
            iso_auth = AuthService(app_db=iso_db)

            with (
                patch.object(app_main, "app_database", iso_db),
                patch.object(app_main, "auth_service", iso_auth),
            ):
                app = app_main.create_app()
                client = TestClient(app)

                # /health exposes safe dependency metadata without secrets or paths
                h_resp = client.get("/health")
                self.assertEqual(h_resp.status_code, 200)
                h_data = h_resp.json()
                self.assertIn("dependencies", h_data)
                self.assertEqual(h_data["dependencies"]["rate_limiter"]["scope"], "process-local")
                self.assertNotIn("iso_app.db", json.dumps(h_data))

                # /health/ready returns 200 when ready
                ready_resp = client.get("/health/ready")
                self.assertEqual(ready_resp.status_code, 200)
                self.assertEqual(ready_resp.json()["status"], "ready")

                # /health/ready returns 503 when mandatory Redis ping fails
                class UnhealthyRedisLimiter(RateLimiter):
                    async def ping_store(self) -> bool:
                        return False

                bad_cfg = RateLimitConfig(
                    backend="redis",
                    redis_url="redis://:secretpass@127.0.0.1:6379/0",
                    multi_worker_expected=True,
                )
                orig_limiter = app.state.rate_limiter
                app.state.rate_limiter = UnhealthyRedisLimiter(config=bad_cfg)
                unready_resp = client.get("/health/ready")
                self.assertEqual(unready_resp.status_code, 503)
                self.assertEqual(unready_resp.json()["status"], "unavailable")
                self.assertEqual(unready_resp.json()["checks"]["rate_limiter_redis"], "unavailable")
                self.assertNotIn("secretpass", unready_resp.text)
                app.state.rate_limiter = orig_limiter

                # /admin/metrics RBAC: 401 anon, 403 farmer, 200 X-Admin-API-Key
                self.assertEqual(client.get("/admin/metrics").status_code, 401)
                reg = client.post(
                    "/auth/register",
                    json={
                        "email": "farmer_p12@example.com",
                        "password": "StrongPassword!123",
                        "display_name": "Farmer P12",
                        "accept_consent": True,
                    },
                )
                self.assertEqual(reg.status_code, 201)
                login_res = client.post(
                    "/auth/login",
                    json={"email": "farmer_p12@example.com", "password": "StrongPassword!123"},
                )
                self.assertEqual(login_res.status_code, 200)
                farmer_token = login_res.json()["access_token"]
                self.assertEqual(
                    client.get("/admin/metrics", headers={"Authorization": f"Bearer {farmer_token}"}).status_code,
                    403,
                )

                with patch.dict(os.environ, {"ADMIN_API_KEY": "p12_strong_admin_secret_987654"}, clear=False):
                    metrics_resp = client.get(
                        "/admin/metrics",
                        headers={"X-Admin-API-Key": "p12_strong_admin_secret_987654"},
                    )
                self.assertEqual(metrics_resp.status_code, 200)
                m_json = metrics_resp.json()
                self.assertIn("metrics", m_json)
                self.assertIn("caches", m_json)
                self.assertNotIn("p12_strong_admin_secret_987654", metrics_resp.text)

        # Bounded route cardinality in RuntimeMetricsRegistry
        reg = RuntimeMetricsRegistry(max_route_keys=16)
        for i in range(40):
            reg.record_http_request(route_template=f"/dynamic/{i}", status_code=200, duration_ms=1.5)
        snap = reg.snapshot()
        self.assertLessEqual(len(snap["http"]["routes"]), 17)
        self.assertIn("/other", snap["http"]["routes"])

        # Strict production config checks
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["https://agropulse.example"]',
                "ADMIN_API_KEY": "prod_admin_strong_key_123456",
                "SECRET_KEY": "prod_jwt_strong_key_123456",
                "FORECAST_CACHE_TTL_SECONDS": "not_a_number",
                "APP_DB_PATH": str(Path(tempfile.gettempdir()) / "nonexistent_parent_p12" / "app.db"),
                "MODEL_STORAGE_PATH": str(Path(tempfile.gettempdir()) / "missing_model_dir_p12"),
                "UVICORN_WORKERS": "2",
                "RATE_LIMIT_REDIS_URL": "",
                "REDIS_URL": "",
            },
            clear=False,
        ):
            cfg_status = app_main.get_production_config_status()
            self.assertFalse(cfg_status["valid"])
            self.assertIn("FORECAST_CACHE", cfg_status["missing_or_invalid_vars"])
            self.assertIn("APP_DB_PATH", cfg_status["missing_or_invalid_vars"])
            self.assertIn("MODEL_STORAGE_PATH", cfg_status["missing_or_invalid_vars"])
            self.assertIn("RATE_LIMIT_REDIS_URL", cfg_status["missing_or_invalid_vars"])


if __name__ == "__main__":
    unittest.main()
