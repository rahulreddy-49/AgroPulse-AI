"""Milestone 6.3 security regression tests: rate limiting, proxy trust, abuse checks, and Redis/multi-worker safety."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.ml_service import CropPriceModel
from services.rate_limiter import (
    EndpointPolicy,
    InMemorySlidingWindowStore,
    RateLimitConfig,
    RateLimiter,
    RateLimitStoreUnavailableError,
    RedisSlidingWindowStore,
    compute_non_secret_principal_id,
    derive_rate_limit_subject,
    parse_trusted_proxy_networks,
)


class FakeClock:
    def __init__(self, initial_mono: float = 1000.0, initial_wall: float = 1_760_000_000.0) -> None:
        self.mono = initial_mono
        self.wall = initial_wall

    def monotonic(self) -> float:
        return self.mono

    def time(self) -> float:
        return self.wall

    def advance(self, seconds: float) -> None:
        self.mono += seconds
        self.wall += seconds


def _make_valid_csv(rows: int = 30) -> bytes:
    rng = random.Random(42)
    lines = ["rainfall,temperature,demand,region_id,price"]
    for _ in range(rows):
        rain = round(rng.uniform(450, 1600), 1)
        temp = round(rng.uniform(16, 36), 1)
        dem = round(rng.uniform(2.5, 9.2), 2)
        reg = rng.randint(0, 5)
        price = round(2350 + dem * 235 + reg * 110, 2)
        lines.append(f"{rain},{temp},{dem},{reg},{price}")
    return "\n".join(lines).encode("utf-8")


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
async def _mini_resp_redis_server(*, expected_password: str | None = None, clock: FakeClock | None = None):
    """Lightweight in-process RESP2 server exercising RedisSlidingWindowStore wire protocol."""
    local_clock = clock or FakeClock()
    zsets: dict[str, dict[str, float]] = {}
    seqs: dict[str, int] = {}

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
                elif op == "SELECT":
                    writer.write(b"+OK\r\n")
                elif op == "EVAL":
                    # cmd: EVAL script 1 key window_ms limit nonce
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
        yield port
    finally:
        server.close()
        await server.wait_closed()


class RateLimitingCoreTests(unittest.TestCase):
    def _sample_weather(self):
        return {
            "location": "Nizamabad",
            "temperature": 28.0,
            "humidity": 60,
            "wind_speed": 9.0,
            "rainfall_forecast": 0.0,
            "condition": "Clear Sky",
            "condition_icon": "01d",
            "uv_index": 5,
            "risk_level": "Low",
            "sunrise": "06:15 AM",
            "sunset": "06:30 PM",
            "last_updated": "2026-12-25 12:00:00",
        }

    def test_endpoint_limits_429_headers_window_reset_and_resource_short_circuit(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        with patch.dict(
            os.environ,
            {
                "RATE_LIMIT_CHAT_PER_MINUTE": "2",
                "RATE_LIMIT_PREDICT_PER_MINUTE": "3",
                "RATE_LIMIT_ADVICE_PER_MINUTE": "2",
                "RATE_LIMIT_WINDOW_SECONDS": "60",
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=store)
        client = TestClient(app)

        with patch.object(app_main.groq_service, "chat_with_provider", return_value=("Use drip irrigation.", "groq")) as mock_chat:
            r1 = client.post("/chat", json={"message": "hello", "crop": "Wheat"})
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.headers.get("X-RateLimit-Limit"), "2")
            self.assertEqual(r1.headers.get("X-RateLimit-Remaining"), "1")
            self.assertEqual(r1.headers.get("RateLimit-Policy"), "2;w=60")

            r2 = client.post("/chat", json={"message": "hello again", "crop": "Wheat"})
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.headers.get("X-RateLimit-Remaining"), "0")

            # 3rd request exceeds limit -> 429 BEFORE invoking groq_service
            r3 = client.post("/chat", json={"message": "third", "crop": "Wheat"})
            self.assertEqual(r3.status_code, 429)
            self.assertEqual(mock_chat.call_count, 2)
            self.assertIn("Retry-After", r3.headers)
            retry_sec = int(r3.headers["Retry-After"])
            self.assertGreaterEqual(retry_sec, 1)
            self.assertLessEqual(retry_sec, 60)
            self.assertEqual(r3.headers.get("X-RateLimit-Remaining"), "0")
            self.assertEqual(r3.headers.get("RateLimit-Remaining"), "0")
            self.assertIn("Rate limit exceeded for /chat", r3.json()["detail"])

        # Independent endpoints (/predict, /advice, /health) are NOT exhausted by /chat exhaustion
        pred_payload = {"crop_name": "Wheat", "rainfall": 900, "temperature": 25, "demand": 7.0, "region_id": 1}
        for expected_rem in ("2", "1", "0"):
            rp = client.post("/predict", json=pred_payload)
            self.assertEqual(rp.status_code, 200)
            self.assertEqual(rp.headers.get("X-RateLimit-Remaining"), expected_rem)
        self.assertEqual(client.post("/predict", json=pred_payload).status_code, 429)

        with patch.object(app_main, "fetch_weather_data", return_value=self._sample_weather()), \
             patch.object(app_main.groq_service, "get_farming_advice", return_value="Groq ok"), \
             patch.object(app_main.gemini_service, "get_farming_advice", return_value="Gemini ok"):
            self.assertEqual(client.get("/advice", params={"location": "Nizamabad"}).status_code, 200)
            self.assertEqual(client.get("/advice", params={"location": "Nizamabad"}).status_code, 200)
            self.assertEqual(client.get("/advice", params={"location": "Nizamabad"}).status_code, 429)

        # Monitoring and read endpoints stay accessible
        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/health/ready").status_code, 200)
        self.assertEqual(client.get("/model-info").status_code, 200)

        # Advance deterministic clock past sliding window -> client is permitted again
        clock.advance(60.5)
        with patch.object(app_main.groq_service, "chat_with_provider", return_value=("Back after window", "groq")):
            r_after = client.post("/chat", json={"message": "window reset"})
        self.assertEqual(r_after.status_code, 200)
        self.assertEqual(r_after.headers.get("X-RateLimit-Remaining"), "1")

    def test_concurrent_requests_cannot_exceed_limit_and_separate_clients_are_isolated(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        with patch.dict(os.environ, {"RATE_LIMIT_CHAT_PER_MINUTE": "4"}, clear=False):
            limiter = RateLimiter.from_env(store=store)

        class FakeRequest:
            def __init__(self, host: str):
                self.client = type("C", (), {"host": host})()
                self.headers = {}

        async def run_burst():
            req_a = FakeRequest("198.51.100.10")
            req_b = FakeRequest("198.51.100.11")

            async def try_one(req):
                try:
                    await limiter.check_request(req, "chat")
                    return 200
                except Exception as exc:
                    return getattr(exc, "status_code", 500)

            results_a = await asyncio.gather(*(try_one(req_a) for _ in range(20)))
            results_b = await asyncio.gather(*(try_one(req_b) for _ in range(5)))
            return results_a, results_b

        res_a, res_b = asyncio.run(run_burst())
        self.assertEqual(res_a.count(200), 4)
        self.assertEqual(res_a.count(429), 16)
        self.assertEqual(res_b.count(200), 4)
        self.assertEqual(res_b.count(429), 1)

    def test_multiple_app_instances_share_limits_and_redis_protocol_integration(self):
        clock = FakeClock()

        async def run_shared_redis_test():
            async with _mini_resp_redis_server(expected_password="super-secret-redis-pass", clock=clock) as port:
                redis_url = f"redis://:super-secret-redis-pass@127.0.0.1:{port}/0"
                store1 = RedisSlidingWindowStore(redis_url)
                store2 = RedisSlidingWindowStore(redis_url)
                try:
                    with patch.dict(os.environ, {"RATE_LIMIT_PREDICT_PER_MINUTE": "3"}, clear=False):
                        app1 = app_main.create_app(rate_limit_store=store1)
                        app2 = app_main.create_app(rate_limit_store=store2)

                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://worker1") as c1, \
                               httpx.AsyncClient(transport=httpx.ASGITransport(app=app2), base_url="http://worker2") as c2:
                        payload = {"crop_name": "Wheat", "rainfall": 800, "temperature": 24, "demand": 6.5, "region_id": 1}

                        self.assertEqual((await c1.post("/predict", json=payload)).status_code, 200)
                        self.assertEqual((await c2.post("/predict", json=payload)).status_code, 200)
                        self.assertEqual((await c1.post("/predict", json=payload)).status_code, 200)
                        # 4th request hits worker #2 -> shared Redis store denies with 429!
                        r4 = await c2.post("/predict", json=payload)
                        self.assertEqual(r4.status_code, 429)
                        self.assertGreaterEqual(int(r4.headers["Retry-After"]), 1)

                        # Window expiration across shared Redis server restores quota
                        clock.advance(61.0)
                        self.assertEqual((await c2.post("/predict", json=payload)).status_code, 200)
                finally:
                    await store1.aclose()
                    await store2.aclose()

        asyncio.run(run_shared_redis_test())


class ProxyTrustAndAbuseTests(unittest.TestCase):
    def test_untrusted_xff_cannot_spoof_client_identity(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        with patch.dict(
            os.environ,
            {
                "RATE_LIMIT_PREDICT_PER_MINUTE": "2",
                "TRUSTED_PROXY_CIDRS": "",  # Trust NO proxies
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=store)
        client = TestClient(app, client=("198.51.100.77", 54321))
        payload = {"crop_name": "Rice", "rainfall": 1100, "temperature": 27, "demand": 8.0, "region_id": 2}

        self.assertEqual(client.post("/predict", json=payload, headers={"X-Forwarded-For": "203.0.113.1"}).status_code, 200)
        self.assertEqual(client.post("/predict", json=payload, headers={"X-Forwarded-For": "203.0.113.2"}).status_code, 200)
        # Spoofing a 3rd IP must NOT bypass rate limit
        r3 = client.post("/predict", json=payload, headers={"X-Forwarded-For": "203.0.113.3", "X-Real-IP": "203.0.113.4"})
        self.assertEqual(r3.status_code, 429)

    def test_trusted_proxy_right_to_left_parsing_and_malformed_chain_fallback(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        with patch.dict(
            os.environ,
            {
                "RATE_LIMIT_PREDICT_PER_MINUTE": "1",
                "TRUSTED_PROXY_CIDRS": "127.0.0.1/32,10.0.0.0/8",
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=store)

        # Peer is trusted proxy 127.0.0.1
        proxy_client = TestClient(app, client=("127.0.0.1", 50001))
        payload = {"crop_name": "Wheat", "rainfall": 700, "temperature": 22, "demand": 6.0, "region_id": 1}

        # Client A spoofed left hop 1.1.1.1, real client IP appended by Nginx is 198.51.100.20 before internal LB 10.1.2.3
        self.assertEqual(
            proxy_client.post("/predict", json=payload, headers={"X-Forwarded-For": "1.1.1.1, 198.51.100.20, 10.1.2.3"}).status_code,
            200,
        )
        # Changing only spoofed left hop (9.9.9.9) still maps to real client 198.51.100.20 -> 429!
        self.assertEqual(
            proxy_client.post("/predict", json=payload, headers={"X-Forwarded-For": "9.9.9.9, 198.51.100.20, 10.1.2.3"}).status_code,
            429,
        )
        # Different real client 198.51.100.21 gets its own quota
        self.assertEqual(
            proxy_client.post("/predict", json=payload, headers={"X-Forwarded-For": "198.51.100.21"}).status_code,
            200,
        )
        # Malformed forwarding chains fall back safely to direct peer 127.0.0.1 instead of trusting junk strings
        self.assertEqual(
            proxy_client.post("/predict", json=payload, headers={"X-Forwarded-For": "198.51.100.22, not-an-ip, 10.1.2.3"}).status_code,
            200,
        )
        self.assertEqual(
            proxy_client.post("/predict", json=payload, headers={"X-Forwarded-For": "198.51.100.23, bad_junk_2"}).status_code,
            429,
        )

    def test_invalid_proxy_config_rejected_safely(self):
        for bad_cfg in ("not-a-cidr", "127.0.0.1, *", "0.0.0.0/0", "::/0"):
            with self.assertRaises(ValueError):
                parse_trusted_proxy_networks(bad_cfg, strict=True)

            with patch.dict(
                os.environ,
                {
                    "ENV": "production",
                    "ALLOWED_ORIGINS": '["https://agropulse.example"]',
                    "ADMIN_API_KEY": "prod-admin-key-strong-123456",
                    "SECRET_KEY": "prod-secret-key-strong-123456",
                    "TRUSTED_PROXY_CIDRS": bad_cfg,
                },
                clear=False,
            ):
                status = app_main.get_production_config_status()
                self.assertFalse(status["valid"])
                self.assertIn("TRUSTED_PROXY_CIDRS", status["missing_or_invalid_vars"])

                cfg = RateLimitConfig.from_env(strict=False)
                self.assertEqual(cfg.trusted_proxy_networks, ())
                self.assertFalse(cfg.trusted_proxy_config_valid)

    def test_chat_predict_and_advice_reject_oversized_or_abusive_inputs(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        with patch.dict(
            os.environ,
            {
                "MAX_CHAT_BODY_BYTES": "1024",
                "MAX_CHAT_MESSAGE_CHARS": "200",
                "MAX_PREDICT_BODY_BYTES": "1024",
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=store)
        client = TestClient(app)

        # Oversized /chat body (>1024 bytes) -> HTTP 413
        huge_chat = client.post("/chat", json={"message": "x" * 2000})
        self.assertEqual(huge_chat.status_code, 413)

        # >MAX_CHAT_MESSAGE_CHARS inside JSON limit -> HTTP 400
        long_msg = client.post("/chat", json={"message": "a" * 300})
        self.assertEqual(long_msg.status_code, 400)

        # Oversized /predict body (>1024 bytes) -> HTTP 413
        huge_predict = client.post(
            "/predict",
            json={"crop_name": "Wheat", "rainfall": 500, "temperature": 25, "demand": 5, "region_id": 1, "padding": "z" * 1500},
        )
        self.assertEqual(huge_predict.status_code, 413)

        # /advice rejects overlong location (>100 chars) via HTTP 422 before calling weather service
        with patch.object(app_main, "fetch_weather_data", side_effect=AssertionError("Should not run")):
            bad_advice = client.get("/advice", params={"location": "L" * 150})
        self.assertEqual(bad_advice.status_code, 422)


class UploadRateLimitAndFailurePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.isolated_model = CropPriceModel(model_dir=Path(self.tmp_dir.name), auto_init=True)
        self.orig_model = app_main.crop_model
        app_main.crop_model = self.isolated_model

    def tearDown(self):
        app_main.crop_model = self.orig_model
        self.tmp_dir.cleanup()

    def test_upload_auth_preservation_rate_limit_and_no_key_in_keys_or_errors(self):
        clock = FakeClock()
        store = InMemorySlidingWindowStore(clock=clock.monotonic, wall_clock=clock.time)
        secret_key_val = "test-super-secret-admin-key-987654"
        with patch.dict(
            os.environ,
            {
                "ADMIN_API_KEY": secret_key_val,
                "SECRET_KEY": "test-hmac-salt-value-000111",
                "RATE_LIMIT_UPLOAD_PER_MINUTE": "2",
                "MAX_UPLOAD_BYTES": "65536",
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=store)
            client = TestClient(app)

            # Unauthenticated & invalid keys stay rejected cleanly
            self.assertEqual(
                client.post("/upload", files={"file": ("data.csv", _make_valid_csv(), "text/csv")}).status_code,
                401,
            )
            self.assertEqual(
                client.post(
                    "/upload",
                    headers={"X-Admin-API-Key": "wrong-key"},
                    files={"file": ("data.csv", _make_valid_csv(), "text/csv")},
                ).status_code,
                403,
            )

            # 2 valid authenticated uploads succeed
            for _ in range(2):
                ok_resp = client.post(
                    "/upload",
                    headers={"X-Admin-API-Key": secret_key_val},
                    files={"file": ("data.csv", _make_valid_csv(25), "text/csv")},
                )
                self.assertEqual(ok_resp.status_code, 200)

            # 3rd valid upload hits 429 BEFORE train_on_csv runs
            with patch.object(self.isolated_model, "train_on_csv", side_effect=AssertionError("Should rate-limit before training")):
                r3 = client.post(
                    "/upload",
                    headers={"X-Admin-API-Key": secret_key_val},
                    files={"file": ("data.csv", _make_valid_csv(25), "text/csv")},
                )
            self.assertEqual(r3.status_code, 429)
            self.assertNotIn(secret_key_val, r3.text)
            self.assertNotIn(secret_key_val, str(dict(r3.headers)))

        # Verify stored key and principal helper never expose raw API key
        principal = compute_non_secret_principal_id(secret_key_val, secret_salt="test-hmac-salt-value-000111")
        subj = derive_rate_limit_subject(
            endpoint_name="upload",
            client_ip="127.0.0.1",
            principal_id=principal,
            secret_salt="test-hmac-salt-value-000111",
        )
        self.assertNotIn(secret_key_val, principal or "")
        self.assertNotIn(secret_key_val, subj)
        for stored_key in store._buckets.keys():
            self.assertNotIn(secret_key_val, stored_key)

    def test_shared_store_failure_fails_closed_without_silent_memory_fallback(self):
        class BrokenSharedStore:
            backend_name = "redis"
            is_shared = True

            async def check_and_consume(self, key: str, limit: int, window_seconds: int):
                raise RateLimitStoreUnavailableError("Redis socket timeout (redis://:top_secret_pw@10.0.0.5:6379/0)")

            def reset(self) -> None:
                return None

            async def aclose(self) -> None:
                return None

        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "RATE_LIMIT_BACKEND": "redis",
                "RATE_LIMIT_REDIS_URL": "redis://:top_secret_pw@127.0.0.1:6379/0",
                "RATE_LIMIT_FAIL_CLOSED": "true",
            },
            clear=False,
        ):
            app = app_main.create_app(rate_limit_store=BrokenSharedStore())

        client = TestClient(app)
        with patch.object(app_main.groq_service, "chat_with_provider", side_effect=AssertionError("Must fail closed")):
            resp = client.post("/chat", json={"message": "hello"})
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.headers.get("Retry-After"), "5")
        self.assertNotIn("top_secret_pw", resp.text)
        self.assertNotIn("10.0.0.5", resp.text)

    def test_multi_worker_production_requires_redis_url(self):
        with patch.dict(
            os.environ,
            {
                "ENV": "production",
                "ALLOWED_ORIGINS": '["https://agropulse.example"]',
                "ADMIN_API_KEY": "prod-admin-key-strong-123456",
                "SECRET_KEY": "prod-secret-key-strong-123456",
                "UVICORN_WORKERS": "4",
                "RATE_LIMIT_BACKEND": "memory",
                "RATE_LIMIT_REDIS_URL": "",
                "REDIS_URL": "",
            },
            clear=False,
        ):
            status = app_main.get_production_config_status()
            self.assertFalse(status["valid"])
            self.assertIn("RATE_LIMIT_REDIS_URL", status["missing_or_invalid_vars"])
            with self.assertRaises(RuntimeError):
                app_main.validate_production_config(strict=True)


if __name__ == "__main__":
    unittest.main()
