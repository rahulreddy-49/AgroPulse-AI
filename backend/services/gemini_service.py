import asyncio
from collections.abc import Callable
import os
import time
from typing import Any

from dotenv import load_dotenv
import httpx
from loguru import logger

load_dotenv()

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
FALLBACK_GEMINI_MODELS = ["gemini-flash-latest", "gemma-4-31b-it"]
GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def _local_agronomic_synthesis(
    weather_data: dict,
    demand_score: float | None = None,
    trend: str = "Unavailable",
    crop: str | None = None,
    best_crop: str | None = None,
) -> str:
    temp = float(weather_data.get("temperature", 26))
    rain = float(weather_data.get("rainfall_forecast", 0))
    risk = weather_data.get("risk_level", "Low")
    crop_label = (crop or "").strip() or (best_crop or "").strip() or "active field crops"
    if demand_score is None:
        demand_part = (
            f"Buyer demand score is unavailable in AGMARKNET (price trend: {trend}); "
            f"prioritize moisture conservation and grade-1 post-harvest sorting for {crop_label}."
        )
    else:
        demand_part = (
            f"Demand momentum ({demand_score}/10, {trend}) favors prioritizing moisture conservation "
            f"and grade-1 post-harvest sorting for {crop_label}."
        )
    return f"Risk Posture: {risk} | Thermal window at {temp}°C with {rain} mm forecast rainfall. {demand_part}"


def _extract_gemini_text(payload: Any) -> str | None:
    """Safely extract generated text from Gemini REST JSON without assuming schema completeness."""
    if not isinstance(payload, dict):
        return None
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return None
    first = candidates[0]
    if not isinstance(first, dict):
        return None
    content = first.get("content")
    if not isinstance(content, dict):
        return None
    parts = content.get("parts")
    if not isinstance(parts, list):
        return None
    chunks: list[str] = []
    for part in parts:
        if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"].strip():
            chunks.append(part["text"].strip())
    joined = "\n".join(chunks).strip()
    return joined or None


class GeminiService:
    """
    Async Gemini REST client over httpx with explicit bounded timeouts,
    quota cooldowns, and credential-safe failure handling.
    """

    def __init__(
        self,
        *,
        request_timeout: float = 4.5,
        quota_cooldown_seconds: float = 60.0,
        client: httpx.AsyncClient | None = None,
        client_factory: Callable[[httpx.Timeout], httpx.AsyncClient] | None = None,
    ):
        self.api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        self.request_timeout = float(request_timeout)
        self.quota_cooldown_seconds = float(quota_cooldown_seconds)
        self._disabled_due_to_auth = False
        self._quota_cooldown_until = 0.0
        self._client: httpx.AsyncClient | None = client
        self._owns_client: bool = client is None
        self._client_factory = client_factory
        self._client_loop: asyncio.AbstractEventLoop | None = None
        self._client_lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None
        self._closed: bool = False
        if not self.api_key:
            logger.info("GEMINI_API_KEY not configured; using built-in synthesis.")
        else:
            logger.info("Gemini REST service configured (httpx).")

    @property
    def is_closed(self) -> bool:
        return self._closed

    def _get_lock(self) -> asyncio.Lock:
        running_loop = asyncio.get_running_loop()
        if (
            self._client_lock is None
            or self._lock_loop is not running_loop
            or self._lock_loop.is_closed()
        ):
            self._client_lock = asyncio.Lock()
            self._lock_loop = running_loop
        return self._client_lock

    def _build_default_timeout(self, timeout_seconds: float | None = None) -> httpx.Timeout:
        eff = max(0.2, min(float(timeout_seconds or self.request_timeout), self.request_timeout))
        return httpx.Timeout(eff, connect=min(2.0, eff))

    async def _ensure_client(self) -> httpx.AsyncClient | None:
        """
        Return an open reusable httpx.AsyncClient bound cleanly to the active lifecycle,
        initializing it outside the caller's network request deadline.
        """
        if self._closed:
            return None

        running_loop = asyncio.get_running_loop()
        async with self._get_lock():
            if self._closed:
                return None

            if self._client is not None:
                if getattr(self._client, "is_closed", False):
                    logger.warning("Gemini HTTP client is already closed; refusing request.")
                    return None

                # If an owned client outlived a previous closed event loop (e.g. separate asyncio.run calls),
                # retire it cleanly and create a fresh client attached to the active loop.
                if (
                    self._owns_client
                    and self._client_loop is not None
                    and self._client_loop is not running_loop
                    and self._client_loop.is_closed()
                ):
                    old_client = self._client
                    self._client = None
                    self._client_loop = None
                    try:
                        await old_client.aclose()
                    except Exception as exc:
                        logger.debug(f"Retired previous-loop Gemini client ({type(exc).__name__}).")
                else:
                    return self._client

            default_timeout = self._build_default_timeout(self.request_timeout)
            try:
                if self._client_factory is not None:
                    created = self._client_factory(default_timeout)
                else:
                    created = httpx.AsyncClient(timeout=default_timeout)
            except Exception as exc:
                logger.warning(f"Gemini HTTP client initialization failed ({type(exc).__name__}).")
                return None

            if getattr(created, "is_closed", False):
                logger.warning("Gemini HTTP client factory returned an already-closed client.")
                return None

            self._client = created
            self._owns_client = True
            self._client_loop = running_loop
            return self._client

    async def startup(self) -> bool:
        """Initialize (or reopen) the reusable Gemini HTTP client for application startup."""
        self._closed = False
        if not self.api_key or self._disabled_due_to_auth:
            return False
        client = await self._ensure_client()
        return client is not None

    async def aclose(self) -> None:
        """Close the managed Gemini HTTP client cleanly on shutdown and prevent post-shutdown use."""
        self._closed = True
        client = self._client
        owns_client = self._owns_client
        self._client = None
        self._client_loop = None

        if client is not None and owns_client and not getattr(client, "is_closed", False):
            try:
                await client.aclose()
            except Exception as exc:
                logger.warning(f"Error closing Gemini HTTP client on shutdown ({type(exc).__name__}).")

    def _candidate_models(self) -> list[str]:
        seen: list[str] = []
        for model_name in (DEFAULT_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS):
            clean = (model_name or "").strip()
            if clean and clean not in seen:
                seen.append(clean)
        return seen

    async def _generate_content(self, prompt: str, *, timeout: float | None = None) -> str | None:
        if self._closed or not self.api_key or self._disabled_due_to_auth:
            return None
        if time.monotonic() < self._quota_cooldown_until:
            logger.debug("Gemini quota cooldown active; skipping external call.")
            return None

        client = await self._ensure_client()
        if client is None or self._closed or getattr(client, "is_closed", False):
            return None

        eff_timeout = max(0.2, min(float(timeout or self.request_timeout), self.request_timeout))
        deadline = time.monotonic() + eff_timeout
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        body = {"contents": [{"parts": [{"text": prompt}]}]}

        for model_name in self._candidate_models():
            if self._closed or getattr(client, "is_closed", False):
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0.1:
                break
            attempt_timeout = httpx.Timeout(remaining, connect=min(2.0, remaining))
            url = f"{GEMINI_API_BASE_URL}/{model_name}:generateContent"
            try:
                response = await asyncio.wait_for(
                    client.post(url, headers=headers, json=body, timeout=attempt_timeout),
                    timeout=remaining,
                )
            except (asyncio.TimeoutError, httpx.TimeoutException):
                logger.warning(f"Gemini request timed out for model '{model_name}' ({eff_timeout:.1f}s budget).")
                break
            except httpx.RequestError as exc:
                logger.warning(f"Gemini connection/request error ({model_name}): {type(exc).__name__}")
                continue
            except Exception as exc:
                logger.warning(f"Unexpected Gemini transport error ({model_name}): {type(exc).__name__}")
                break

            status = response.status_code
            if status in (401, 403):
                self._disabled_due_to_auth = True
                logger.warning(f"Gemini authentication failed (HTTP {status}); switching to built-in fallback.")
                break
            if status == 400:
                err_text = (response.text or "")[:160]
                if "API_KEY_INVALID" in err_text or "API key not valid" in err_text:
                    self._disabled_due_to_auth = True
                    logger.warning("Gemini API key invalid; switching to built-in fallback.")
                    break
                logger.warning(f"Gemini rejected request (HTTP 400) for '{model_name}'.")
                continue
            if status == 429:
                self._quota_cooldown_until = time.monotonic() + self.quota_cooldown_seconds
                logger.warning("Gemini quota exhausted (HTTP 429); entering cooldown and falling back.")
                break
            if status >= 500:
                logger.warning(f"Gemini upstream server error HTTP {status} for '{model_name}'.")
                continue
            if status != 200:
                logger.warning(f"Gemini unexpected HTTP {status} for '{model_name}'.")
                continue

            try:
                data = response.json()
            except ValueError:
                logger.warning(f"Gemini returned invalid JSON for '{model_name}'.")
                continue

            text = _extract_gemini_text(data)
            if text:
                return text
            logger.debug(f"Gemini returned empty/unusable payload structure for '{model_name}'.")
        return None

    async def get_farming_advice(
        self,
        weather_data: dict,
        demand_score: float | None = None,
        trend: str = "Unavailable",
        crop: str | None = None,
        best_crop: str | None = None,
    ) -> str:
        demand_line = (
            f"Market Demand: {demand_score}/10"
            if demand_score is not None
            else "Market Demand: Unavailable in AGMARKNET (do NOT invent or cite any numeric demand score)"
        )
        focus_line = f"- Selected Crop: {crop}\n" if crop else ""
        heuristic_line = (
            f"- Weather-Heuristic Fit: {best_crop} (keep advice aligned; do not suggest contradictory crops)\n"
            if best_crop
            else ""
        )
        prompt = (
            f"As an expert Agricultural Advisor, summarize 2 concise plain-text bullet points for a farmer:\n"
            f"- Weather: {weather_data['condition']}, Temp: {weather_data['temperature']}°C, Humidity: {weather_data['humidity']}%\n"
            f"{focus_line}{heuristic_line}"
            f"- {demand_line}, Price Trend: {trend}"
        )

        text = await self._generate_content(prompt)
        if text:
            return text
        return _local_agronomic_synthesis(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

    async def chat_reply(
        self,
        message: str,
        context: dict | None = None,
        *,
        timeout: float | None = None,
    ) -> str | None:
        crop = (context or {}).get("crop") or "General"
        location = (context or {}).get("location") or "India"
        prompt = (
            f"You are AgroPulse AI, an expert agricultural economist and agronomist (Context: crop={crop}, location={location}). "
            f"Answer the farmer's question directly and concisely:\n{message}"
        )
        return await self._generate_content(prompt, timeout=timeout)

    async def structured_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout: float | None = None,
    ) -> str | None:
        """
        Execute a bounded Gemini REST completion for pre-assembled grounded prompts while
        honoring shared auth disable, quota cooldown, and shutdown lifecycle guards.
        """
        combined_prompt = f"{system_prompt}\n\n{user_prompt}"
        return await self._generate_content(combined_prompt, timeout=timeout)


gemini_service = GeminiService()
