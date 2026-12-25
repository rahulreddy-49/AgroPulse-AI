"""Milestone 4 regression tests for Gemini REST client, Groq timeouts/quota, and /chat & /advice error boundaries."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from loguru import logger as loguru_logger

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main
from services.gemini_service import GeminiService, _extract_gemini_text
from services.groq_service import GroqService


def _fake_groq_completion(text: str | None):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class GeminiRestClientTests(unittest.TestCase):
    def _run(self, coro):
        return asyncio.run(coro)

    def _service(self, timeout: float = 1.5, *, handler=None) -> GeminiService:
        factory = None
        if handler is not None:
            transport = httpx.MockTransport(handler)
            factory = lambda t: httpx.AsyncClient(transport=transport, timeout=t)
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
            return GeminiService(
                request_timeout=timeout,
                quota_cooldown_seconds=60.0,
                client_factory=factory,
            )

    def test_gemini_success_and_think_safe_text_extraction(self):
        captured: dict[str, object] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["api_key_header"] = request.headers.get("x-goog-api-key")
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Apply balanced potash."}]}}]},
            )

        async def scenario():
            svc = self._service(handler=handler)
            try:
                return await svc.chat_reply("How to boost grain fill?", {"crop": "Wheat", "location": "Lucknow"})
            finally:
                await svc.aclose()

        reply = self._run(scenario())
        self.assertEqual(reply, "Apply balanced potash.")
        self.assertEqual(captured["api_key_header"], "fake-test-gemini-key")
        self.assertIn("Wheat", captured["body"]["contents"][0]["parts"][0]["text"])

    def test_gemini_empty_and_invalid_structures(self):
        payloads = [
            httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "   "}]}}]}),
            httpx.Response(200, json={"candidates": []}),
            httpx.Response(200, json={"unexpected": "schema"}),
            httpx.Response(200, content=b"{invalid-json", headers={"content-type": "application/json"}),
        ]
        idx = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal idx
            resp = payloads[min(idx, len(payloads) - 1)]
            idx += 1
            return resp

        async def scenario():
            svc = self._service(handler=handler)
            try:
                return await svc.chat_reply("test")
            finally:
                await svc.aclose()

        reply = self._run(scenario())
        self.assertIsNone(reply)
        self.assertIsNone(_extract_gemini_text(None))
        self.assertIsNone(_extract_gemini_text(["bad"]))

    def test_gemini_auth_error_disables_client_without_exposing_key(self):
        calls = 0
        captured_logs: list[str] = []

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(401, json={"error": {"message": "API_KEY_INVALID"}})

        async def scenario():
            svc = self._service(handler=handler)
            sink_id = loguru_logger.add(captured_logs.append, level="WARNING")
            try:
                res1 = await svc.chat_reply("test")
                res2 = await svc.chat_reply("test 2")
                return svc._disabled_due_to_auth, res1, res2
            finally:
                loguru_logger.remove(sink_id)
                await svc.aclose()

        disabled, res1, res2 = self._run(scenario())
        logs = "\n".join(captured_logs)
        self.assertIsNone(res1)
        self.assertIsNone(res2)
        self.assertTrue(disabled)
        self.assertEqual(calls, 1)
        self.assertIn("Gemini authentication failed", logs)
        self.assertNotIn("fake-test-gemini-key", logs)

    def test_gemini_429_quota_exhaustion_sets_cooldown_and_stops_retries(self):
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

        async def scenario():
            svc = self._service(handler=handler)
            try:
                res1 = await svc.chat_reply("test")
                cooldown_until = svc._quota_cooldown_until
                res2 = await svc.chat_reply("test 2")
                return res1, res2, cooldown_until
            finally:
                await svc.aclose()

        res1, res2, cooldown_until = self._run(scenario())
        self.assertIsNone(res1)
        self.assertIsNone(res2)
        self.assertEqual(calls, 1)
        self.assertGreater(cooldown_until, time.monotonic())

    def test_gemini_5xx_connect_timeout_and_unexpected_exception(self):
        outcomes = [
            httpx.Response(503, json={"error": "Service unavailable"}),
            httpx.Response(400, json={"error": {"message": "Malformed prompt syntax"}}),
            httpx.ConnectError("DNS resolution failed"),
            httpx.ReadTimeout("Timed out waiting for Gemini"),
            RuntimeError("Unexpected SDK error"),
        ]

        async def scenario():
            for effect in outcomes:
                def handler(_request: httpx.Request, eff=effect) -> httpx.Response:
                    if isinstance(eff, Exception):
                        raise eff
                    return eff

                svc = self._service(timeout=0.4, handler=handler)
                try:
                    self.assertIsNone(await svc.chat_reply("test"))
                finally:
                    await svc.aclose()

        self._run(scenario())

    def test_gemini_reuses_single_client_across_multiple_requests(self):
        creations = 0
        calls = 0
        created_clients: list[httpx.AsyncClient] = []

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": f"Answer #{calls}"}]}}]},
            )

        def factory(timeout: httpx.Timeout) -> httpx.AsyncClient:
            nonlocal creations
            creations += 1
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=timeout)
            created_clients.append(client)
            return client

        async def scenario():
            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc = GeminiService(request_timeout=1.5, client_factory=factory)
            try:
                started = await svc.startup()
                r1 = await svc.chat_reply("Question 1")
                r2 = await svc.chat_reply("Question 2")
                r3 = await svc.chat_reply("Question 3")
                return started, r1, r2, r3
            finally:
                await svc.aclose()

        started, r1, r2, r3 = self._run(scenario())
        self.assertTrue(started)
        self.assertEqual((r1, r2, r3), ("Answer #1", "Answer #2", "Answer #3"))
        self.assertEqual(creations, 1)
        self.assertEqual(calls, 3)
        self.assertEqual(len(created_clients), 1)
        self.assertTrue(created_clients[0].is_closed)

    def test_gemini_client_init_does_not_consume_request_deadline(self):
        # Deterministic simulated clock: initializing the client advances time by 2.5s
        # before the 0.5s request timeout window begins. Request must still execute and succeed.
        clock = {"now": 100.0}
        calls = 0

        def fake_monotonic() -> float:
            return clock["now"]

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Still within budget"}]}}]})

        def slow_init_factory(timeout: httpx.Timeout) -> httpx.AsyncClient:
            clock["now"] += 2.5
            return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=timeout)

        async def scenario():
            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False), \
                 patch("services.gemini_service.time.monotonic", side_effect=fake_monotonic):
                svc = GeminiService(request_timeout=0.5, client_factory=slow_init_factory)
                try:
                    return await svc.chat_reply("Test budget isolation")
                finally:
                    await svc.aclose()

        reply = self._run(scenario())
        self.assertEqual(reply, "Still within budget")
        self.assertEqual(calls, 1)

    def test_gemini_lifecycle_startup_shutdown_and_post_close_safety(self):
        calls = 0
        created: list[httpx.AsyncClient] = []

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

        def factory(timeout: httpx.Timeout) -> httpx.AsyncClient:
            c = httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=timeout)
            created.append(c)
            return c

        async def scenario():
            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc = GeminiService(request_timeout=1.5, client_factory=factory)

            await svc.startup()
            before_close = await svc.chat_reply("First")
            await svc.aclose()
            after_close = await svc.chat_reply("After shutdown")
            advice_after_close = await svc.get_farming_advice(
                {"condition": "Clear", "temperature": 27, "humidity": 55, "rainfall_forecast": 0, "risk_level": "Low"},
                crop="Wheat",
            )
            # Injected externally closed client must never be called either
            ext_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            await ext_client.aclose()
            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc_ext = GeminiService(request_timeout=1.5, client=ext_client)
            ext_reply = await svc_ext.chat_reply("External closed")
            await svc_ext.aclose()
            return before_close, after_close, advice_after_close, ext_reply, svc.is_closed

        before_close, after_close, advice_after_close, ext_reply, is_closed = self._run(scenario())
        self.assertEqual(before_close, "OK")
        self.assertIsNone(after_close)
        self.assertIn("Wheat", advice_after_close)
        self.assertIsNone(ext_reply)
        self.assertTrue(is_closed)
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].is_closed)
        self.assertEqual(calls, 1)

    def test_gemini_handles_init_and_shutdown_failures_gracefully(self):
        async def scenario():
            def broken_factory(_timeout: httpx.Timeout) -> httpx.AsyncClient:
                raise RuntimeError("SSL store failure")

            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc_init_fail = GeminiService(request_timeout=1.0, client_factory=broken_factory)

            started = await svc_init_fail.startup()
            reply = await svc_init_fail.chat_reply("Question")
            advice = await svc_init_fail.get_farming_advice(
                {"condition": "Rain", "temperature": 25, "humidity": 80, "rainfall_forecast": 10, "risk_level": "Medium"},
                crop="Rice",
            )
            await svc_init_fail.aclose()

            class FailingCloseClient:
                is_closed = False

                async def post(self, *_args, **_kwargs):
                    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Alive"}]}}]})

                async def aclose(self):
                    raise RuntimeError("Socket close failure")

            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc_close_fail = GeminiService(request_timeout=1.0, client_factory=lambda _t: FailingCloseClient())
            self.assertTrue(await svc_close_fail.startup())
            self.assertEqual(await svc_close_fail.chat_reply("Ping"), "Alive")
            await svc_close_fail.aclose()
            return started, reply, advice, svc_close_fail.is_closed

        started, reply, advice, closed_flag = self._run(scenario())
        self.assertFalse(started)
        self.assertIsNone(reply)
        self.assertIn("Rice", advice)
        self.assertTrue(closed_flag)

    def test_gemini_async_wait_for_timeout_cancels_cleanly_without_task_leaks(self):
        cancelled = False

        class HangingClient:
            is_closed = False

            async def post(self, *_args, **_kwargs):
                nonlocal cancelled
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    cancelled = True
                    raise

            async def aclose(self):
                self.is_closed = True

        async def scenario():
            with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
                svc = GeminiService(request_timeout=0.2, client_factory=lambda _t: HangingClient())
            try:
                before_tasks = {t for t in asyncio.all_tasks() if not t.done()}
                res = await svc.chat_reply("Hang forever")
                await asyncio.sleep(0)
                after_tasks = {t for t in asyncio.all_tasks() if not t.done()}
                return res, before_tasks == after_tasks
            finally:
                await svc.aclose()

        res, no_task_leak = self._run(scenario())
        self.assertIsNone(res)
        self.assertTrue(cancelled)
        self.assertTrue(no_task_leak)


class GroqReliabilityAndFallbackTests(unittest.TestCase):
    def _run(self, coro):
        return asyncio.run(coro)

    def _service(self, timeout: float = 0.5) -> GroqService:
        with patch.dict("os.environ", {"GROQ_API_KEY": "fake-test-groq-key"}, clear=False):
            return GroqService(request_timeout=timeout, total_budget_seconds=2.5, quota_cooldown_seconds=60.0)

    def test_groq_success_strips_think_tags_and_attributes_provider(self):
        svc = self._service()
        with patch.object(
            svc.client.chat.completions,
            "create",
            return_value=_fake_groq_completion("<think>hidden reasoning</think>Irrigate before 8 AM."),
        ):
            text, provider = self._run(svc.chat_with_provider("When to water?", {"crop": "Wheat", "location": "Abohar"}))
        self.assertEqual(provider, "groq")
        self.assertEqual(text, "Irrigate before 8 AM.")

    def test_groq_quota_exhaustion_sets_cooldown_and_falls_back(self):
        svc = self._service()
        calls = 0

        def raise_quota(**_kwargs):
            nonlocal calls
            calls += 1
            raise RuntimeError("Error code: 429 - rate_limit_exceeded")

        with patch.object(svc.client.chat.completions, "create", side_effect=raise_quota), \
             patch("services.gemini_service.gemini_service.chat_reply", return_value=None):
            text, provider = self._run(svc.chat_with_provider("Best price strategy?", {"crop": "Turmeric"}))

        self.assertEqual(calls, 1)  # Did NOT hammer all 3 fallback models after 429
        self.assertEqual(provider, "rule_based_fallback")
        self.assertGreater(svc._quota_cooldown_until, time.monotonic())
        self.assertIn("Turmeric", text)

    def test_groq_connection_timeout_invalid_response_and_all_models_unavailable(self):
        svc = self._service(timeout=0.25)

        def slow_create(**_kwargs):
            time.sleep(0.6)
            return _fake_groq_completion("Too late")

        # 1. Timeout falls back to Gemini when Gemini succeeds
        with patch.object(svc.client.chat.completions, "create", side_effect=slow_create), \
             patch("services.gemini_service.gemini_service.chat_reply", return_value="Gemini recovered answer"):
            text, provider = self._run(svc.chat_with_provider("Irrigate?"))
        self.assertEqual(provider, "gemini")
        self.assertEqual(text, "Gemini recovered answer")

        # 2. Invalid / empty / connection failures across all models degrade to rule_based_fallback
        for effect in (
            SimpleNamespace(choices=[]),
            SimpleNamespace(choices=None),
            _fake_groq_completion("   "),
            ConnectionError("Network reset"),
        ):
            svc._quota_cooldown_until = 0.0
            with patch.object(
                svc.client.chat.completions,
                "create",
                side_effect=effect if isinstance(effect, Exception) else None,
                return_value=None if isinstance(effect, Exception) else effect,
            ), patch("services.gemini_service.gemini_service.chat_reply", return_value=""):
                text, provider = self._run(svc.chat_with_provider("disease help", {"crop": "Rice"}))
            self.assertEqual(provider, "rule_based_fallback")
            self.assertIn("Rice", text)


class ChatAndAdviceEndpointBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        app_main.app.state.rate_limiter.reset()
        self.client = TestClient(app_main.app)

    def test_chat_endpoint_provider_attribution_and_both_unavailable_fallback(self):
        # 1. Gemini down, Groq succeeds
        with patch.object(app_main.groq_service, "chat_with_provider", return_value=("Groq live guidance", "groq")):
            r1 = self.client.post("/chat", json={"message": "hello", "crop": "Wheat", "location": "Abohar"})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json(), {"response": "Groq live guidance", "provider": "groq", "fallback_used": False})

        # 2. Unexpected exception escaping groq_service produces controlled HTTP 200 rule fallback (NOT HTTP 500 or raw traceback)
        with patch.object(
            app_main.groq_service,
            "chat_with_provider",
            side_effect=RuntimeError("INTERNAL SECRET_TOKEN_123 exploded"),
        ):
            r2 = self.client.post("/chat", json={"message": "irrigation timing", "crop": "Turmeric", "location": "Nizamabad"})
        self.assertEqual(r2.status_code, 200)
        body2 = r2.json()
        self.assertEqual(body2["provider"], "rule_based_fallback")
        self.assertTrue(body2["fallback_used"])
        self.assertNotIn("SECRET_TOKEN_123", body2["response"])
        self.assertIn("Turmeric", body2["response"])

        # 3. Empty string from provider degrades cleanly without empty answer
        with patch.object(app_main.groq_service, "chat_with_provider", return_value=("   ", "groq")):
            r3 = self.client.post("/chat", json={"message": "price trend", "crop": "Wheat", "location": "Abohar"})
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.json()["provider"], "rule_based_fallback")
        self.assertTrue(r3.json()["response"].strip())

        # 4. Even if local fallback itself fails, /chat returns controlled 503 with zero secret leakage
        with patch.object(app_main.groq_service, "chat_with_provider", side_effect=RuntimeError("groq fail secret_abc")), \
             patch.object(app_main.groq_service, "_local_chat_reply", side_effect=RuntimeError("local fail secret_xyz")):
            r4 = self.client.post("/chat", json={"message": "hello"})
        self.assertEqual(r4.status_code, 503)
        self.assertNotIn("secret_abc", r4.text)
        self.assertNotIn("secret_xyz", r4.text)

    def test_chat_endpoint_rejects_invalid_inputs_and_never_fabricates_prices(self):
        self.assertEqual(self.client.post("/chat", content=b"{not-json", headers={"content-type": "application/json"}).status_code, 400)
        self.assertEqual(self.client.post("/chat", json=["array-not-object"]).status_code, 400)
        self.assertEqual(self.client.post("/chat", json={"message": "   "}).status_code, 400)

        with patch.object(app_main.groq_service, "chat_with_provider", side_effect=RuntimeError("down")):
            r_price = self.client.post("/chat", json={"message": "What is exact price today?", "crop": "Turmeric", "location": "Nizamabad"})
        self.assertEqual(r_price.status_code, 200)
        # Rule-based market reply must NOT fabricate live rupee quotes
        self.assertNotRegex(r_price.json()["response"], r"₹\s*\d")

    def test_advice_endpoint_recovers_safely_and_keeps_missing_demand_unavailable(self):
        sample_weather = {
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
            "last_updated": "2026-12-24 22:00:00",
        }
        with patch.object(app_main, "fetch_weather_data", return_value=sample_weather), \
             patch.object(app_main.groq_service, "get_farming_advice", side_effect=RuntimeError("groq fail")), \
             patch.object(app_main.gemini_service, "get_farming_advice", side_effect=RuntimeError("gemini fail")):
            r = self.client.get("/advice", params={"location": "Nizamabad", "trend": "Unavailable", "crop": "Turmeric"})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertFalse(data["demand_score_provided"])
        self.assertEqual(data["demand_status"], "UNAVAILABLE_IN_AGMARKNET")
        self.assertNotIn("/10", f"{data['advice']} {data['ai_insight']} {data['gemini_insight']}")

    def test_fastapi_lifespan_initializes_and_closes_gemini_client(self):
        created: list[httpx.AsyncClient] = []

        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Lifespan reply"}]}}]},
            )

        def factory(timeout: httpx.Timeout) -> httpx.AsyncClient:
            c = httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=timeout)
            created.append(c)
            return c

        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
            scoped_gemini = GeminiService(request_timeout=1.5, client_factory=factory)

        with patch.object(app_main, "gemini_service", scoped_gemini):
            with TestClient(app_main.create_app()) as client:
                self.assertFalse(scoped_gemini.is_closed)
                self.assertEqual(len(created), 1)
                self.assertFalse(created[0].is_closed)
                r = client.get("/health")
                self.assertEqual(r.status_code, 200)

        self.assertTrue(scoped_gemini.is_closed)
        self.assertIsNone(scoped_gemini._client)
        self.assertTrue(created[0].is_closed)


if __name__ == "__main__":
    unittest.main()
