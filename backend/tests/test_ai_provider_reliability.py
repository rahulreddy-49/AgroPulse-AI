"""Milestone 4 regression tests for Gemini REST client, Groq timeouts/quota, and /chat & /advice error boundaries."""

from __future__ import annotations

import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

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

    def _service(self, timeout: float = 1.5) -> GeminiService:
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-test-gemini-key"}, clear=False):
            return GeminiService(request_timeout=timeout, quota_cooldown_seconds=60.0)

    def test_gemini_success_and_think_safe_text_extraction(self):
        svc = self._service()

        async def mock_post(_url, **_kwargs):
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Apply balanced potash."}]}}]},
            )

        with patch("httpx.AsyncClient.post", side_effect=mock_post):
            reply = self._run(svc.chat_reply("How to boost grain fill?", {"crop": "Wheat", "location": "Lucknow"}))
        self.assertEqual(reply, "Apply balanced potash.")

    def test_gemini_empty_and_invalid_structures(self):
        svc = self._service()
        payloads = [
            httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "   "}]}}]}),
            httpx.Response(200, json={"candidates": []}),
            httpx.Response(200, json={"unexpected": "schema"}),
            httpx.Response(200, content=b"{invalid-json", headers={"content-type": "application/json"}),
        ]
        idx = 0

        async def mock_post(_url, **_kwargs):
            nonlocal idx
            r = payloads[min(idx, len(payloads) - 1)]
            idx += 1
            return r

        with patch("httpx.AsyncClient.post", side_effect=mock_post):
            reply = self._run(svc.chat_reply("test"))
        self.assertIsNone(reply)
        self.assertIsNone(_extract_gemini_text(None))
        self.assertIsNone(_extract_gemini_text(["bad"]))

    def test_gemini_auth_error_disables_client_without_exposing_key(self):
        svc = self._service()
        calls = 0

        async def mock_post(_url, **_kwargs):
            nonlocal calls
            calls += 1
            return httpx.Response(401, json={"error": {"message": "API_KEY_INVALID"}})

        with patch("httpx.AsyncClient.post", side_effect=mock_post):
            res = self._run(svc.chat_reply("test"))
        self.assertIsNone(res)
        self.assertTrue(svc._disabled_due_to_auth)
        self.assertEqual(calls, 1)

        # Subsequent call skips HTTP entirely
        with patch("httpx.AsyncClient.post", side_effect=AssertionError("Should not call HTTP when auth disabled")):
            self.assertIsNone(self._run(svc.chat_reply("test 2")))

    def test_gemini_429_quota_exhaustion_sets_cooldown_and_stops_retries(self):
        svc = self._service()
        calls = 0

        async def mock_post(_url, **_kwargs):
            nonlocal calls
            calls += 1
            return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

        with patch("httpx.AsyncClient.post", side_effect=mock_post):
            res = self._run(svc.chat_reply("test"))
        self.assertIsNone(res)
        self.assertEqual(calls, 1)
        self.assertGreater(svc._quota_cooldown_until, time.monotonic())

        # Subsequent call during cooldown performs zero HTTP calls
        with patch("httpx.AsyncClient.post", side_effect=AssertionError("Should not retry during cooldown")):
            self.assertIsNone(self._run(svc.chat_reply("test 2")))

    def test_gemini_5xx_connect_timeout_and_unexpected_exception(self):
        svc = self._service(timeout=0.4)
        for effect in (
            httpx.Response(503, json={"error": "Service unavailable"}),
            httpx.ConnectError("DNS resolution failed"),
            httpx.ReadTimeout("Timed out waiting for Gemini"),
            RuntimeError("Unexpected SDK error"),
        ):
            svc._quota_cooldown_until = 0.0
            svc._disabled_due_to_auth = False
            with patch("httpx.AsyncClient.post", side_effect=effect if isinstance(effect, Exception) else None, return_value=None if isinstance(effect, Exception) else effect):
                self.assertIsNone(self._run(svc.chat_reply("test")))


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


if __name__ == "__main__":
    unittest.main()
