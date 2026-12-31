import asyncio
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from dotenv import load_dotenv
from groq import Groq
from loguru import logger

load_dotenv()

DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
FALLBACK_GROQ_MODELS = ["qwen/qwen3.8-27b", "allam-2-7b", "openai/gpt-oss-120b"]
_THINK_TAG_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


def _clean_llm_output(text: str | None) -> str:
    if not isinstance(text, str) or not text:
        return ""
    cleaned = _THINK_TAG_RE.sub("", text).strip()
    return cleaned


def _extract_groq_content(completion: Any) -> str:
    """Safely extract and clean text content from a Groq completion response."""
    choices = getattr(completion, "choices", None)
    if not isinstance(choices, list) or not choices:
        return ""
    msg = getattr(choices[0], "message", None)
    content = getattr(msg, "content", None)
    return _clean_llm_output(content)


def build_local_strategy(
    weather_data: dict,
    demand_score: float | None = None,
    trend: str = "Unavailable",
    crop: str | None = None,
    best_crop: str | None = None,
) -> str:
    loc = weather_data.get("location", "your region")
    temp = weather_data.get("temperature", 28)
    humidity = weather_data.get("humidity", 60)
    rain = weather_data.get("rainfall_forecast", 0)
    cond = weather_data.get("condition", "Clear")
    focus_crop = (crop or "").strip() or (best_crop or "").strip() or "the active crop"

    irrigation = (
        "Suspend supplemental irrigation for 48 hours and verify field bund drainage."
        if rain >= 15
        else "Use morning micro-irrigation (6–8 AM) to maximize water-use efficiency."
        if temp >= 33
        else "Maintain standard 5–7 day soil moisture irrigation intervals."
    )
    if demand_score is None:
        market_play = (
            f"Buyer demand score is unavailable in AGMARKNET (price trend: {trend}); "
            f"verify local APMC arrivals and grade lots cleanly before dispatch."
        )
    elif trend.lower() == "rising":
        market_play = (
            f"With demand at {demand_score}/10 and a {trend} price trajectory, split harvest sales into 2–3 tranches to capture upside."
        )
    else:
        market_play = (
            f"Demand stands at {demand_score}/10 ({trend} trend); prioritize grade-A sorting and direct mandi bids to protect margins."
        )
    crop_protection = (
        f"Inspect {focus_crop} foliage for early powdery mildew or leaf rust due to elevated humidity."
        if humidity >= 75
        else f"Low fungal pressure expected for {focus_crop}; ideal window for scheduled NPK or micronutrient foliar feeding."
    )
    crop_note = (
        f" Weather-heuristic benchmark suggests {best_crop} for these temperature/moisture bands (advisory estimate only; verify soil & season)."
        if best_crop
        else ""
    )
    return (
        f"• Regional Climate ({loc} — {cond}, {temp}°C): {irrigation}\n"
        f"• Crop Health Guard: {crop_protection}{crop_note}\n"
        f"• Commercial Strategy: {market_play}"
    )


class GroqService:
    def __init__(
        self,
        *,
        request_timeout: float = 4.5,
        total_budget_seconds: float = 9.0,
        quota_cooldown_seconds: float = 60.0,
    ):
        self.api_key = (os.getenv("GROQ_API_KEY") or "").strip()
        self.request_timeout = float(request_timeout)
        self.total_budget_seconds = float(total_budget_seconds)
        self.quota_cooldown_seconds = float(quota_cooldown_seconds)
        self._disabled_due_to_auth = False
        self._quota_cooldown_until = 0.0
        if not self.api_key:
            logger.info("GROQ_API_KEY not configured; using built-in AgroPulse Strategy Synthesizer.")
            self.client = None
        else:
            self.client = Groq(api_key=self.api_key, timeout=self.request_timeout, max_retries=0)
            logger.info("Groq client initialized.")

    def _candidate_models(self) -> list[str]:
        candidate_models: list[str] = []
        for m in (DEFAULT_GROQ_MODEL, *FALLBACK_GROQ_MODELS):
            clean = (m or "").strip()
            if clean and clean not in candidate_models:
                candidate_models.append(clean)
        return candidate_models

    def _classify_exception(self, exc: Exception) -> str:
        err_str = str(exc)
        err_lower = err_str.lower()
        status_code = getattr(exc, "status_code", None)
        if status_code in (401, 403) or "401" in err_str or "403" in err_str or "invalid_api_key" in err_lower or "authentication" in err_lower:
            return "auth"
        if status_code == 429 or "429" in err_str or "rate_limit" in err_lower or "quota" in err_lower:
            return "quota"
        return "other"

    async def chat_with_provider(self, message: str, context: dict | None = None) -> tuple[str, str]:
        """Run bounded Groq chat -> bounded Gemini fallback -> deterministic local fallback."""
        deadline = time.monotonic() + self.total_budget_seconds

        if self.client and not self._disabled_due_to_auth and time.monotonic() >= self._quota_cooldown_until:
            ctx_line = ""
            if context:
                ctx_line = f" Context: crop={context.get('crop', 'General')}, location={context.get('location', 'India')}."

            for model_name in self._candidate_models():
                remaining = deadline - time.monotonic()
                if remaining <= 0.5:
                    break
                call_timeout = min(self.request_timeout, remaining)
                try:
                    completion = await asyncio.wait_for(
                        asyncio.to_thread(
                            self.client.chat.completions.create,
                            model=model_name,
                            messages=[
                                {
                                    "role": "system",
                                    "content": (
                                        "You are AgroPulse AI, an expert agricultural economist and agronomist for Indian and global farmers. "
                                        "Give practical, concise, complete guidance (around 120-200 words) tailored directly to the user's question. "
                                        "Finish every sentence and never leave formatting incomplete." + ctx_line
                                    ),
                                },
                                {"role": "user", "content": message},
                            ],
                            temperature=0.6,
                            max_tokens=1600,
                        ),
                        timeout=call_timeout,
                    )
                    cleaned = _extract_groq_content(completion)
                    if cleaned:
                        return cleaned, "groq"
                    logger.debug(f"Groq model '{model_name}' returned empty/unusable content.")
                except asyncio.TimeoutError:
                    logger.warning(f"Groq request timed out for model '{model_name}' ({call_timeout:.1f}s).")
                    break
                except Exception as exc:
                    kind = self._classify_exception(exc)
                    if kind == "auth":
                        self._disabled_due_to_auth = True
                        logger.warning("Groq API key rejected; switching to built-in AgroPulse Agronomic Engine.")
                        break
                    if kind == "quota":
                        self._quota_cooldown_until = time.monotonic() + self.quota_cooldown_seconds
                        logger.warning("Groq quota/rate-limit reached; skipping retries and falling back.")
                        break
                    logger.warning(f"Groq model '{model_name}' unavailable ({type(exc).__name__}): {str(exc)[:140]}")

        remaining_for_gemini = deadline - time.monotonic()
        if remaining_for_gemini > 0.5:
            try:
                from services.gemini_service import gemini_service
                gem_reply = await gemini_service.chat_reply(
                    message,
                    context=context,
                    timeout=min(4.5, remaining_for_gemini),
                )
                if isinstance(gem_reply, str) and gem_reply.strip():
                    return gem_reply.strip(), "gemini"
            except Exception as exc:
                logger.debug(f"Gemini chat fallback skipped ({type(exc).__name__}).")

        return self._local_chat_reply(message, context), "rule_based_fallback"

    async def structured_chat_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout: float | None = None,
        max_tokens: int = 900,
    ) -> str | None:
        """
        Execute a bounded Groq completion for pre-assembled grounded prompts while
        honoring shared auth disable and quota cooldown states.
        """
        if not self.client or self._disabled_due_to_auth or time.monotonic() < self._quota_cooldown_until:
            return None

        eff_budget = min(float(timeout or self.total_budget_seconds), self.total_budget_seconds)
        deadline = time.monotonic() + max(0.3, eff_budget)

        for model_name in self._candidate_models():
            remaining = deadline - time.monotonic()
            if remaining <= 0.4:
                break
            call_timeout = min(self.request_timeout, remaining)
            try:
                completion = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.client.chat.completions.create,
                        model=model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        temperature=0.2,
                        max_tokens=max_tokens,
                    ),
                    timeout=call_timeout,
                )
                cleaned = _extract_groq_content(completion)
                if cleaned:
                    return cleaned
                logger.debug(f"Groq grounded model '{model_name}' returned empty content.")
            except asyncio.TimeoutError:
                logger.warning(f"Groq grounded request timed out for '{model_name}' ({call_timeout:.1f}s).")
                break
            except Exception as exc:
                kind = self._classify_exception(exc)
                if kind == "auth":
                    self._disabled_due_to_auth = True
                    logger.warning("Groq API key rejected during grounded request; disabling Groq client.")
                    break
                if kind == "quota":
                    self._quota_cooldown_until = time.monotonic() + self.quota_cooldown_seconds
                    logger.warning("Groq quota/rate-limit reached during grounded request; entering cooldown.")
                    break
                logger.warning(f"Groq grounded model '{model_name}' failed ({type(exc).__name__}).")
        return None

    async def chat(self, message: str, context: dict | None = None) -> str:
        text, _provider = await self.chat_with_provider(message, context=context)
        return text

    def _query_verified_crop_highlights(self) -> list[str]:
        try:
            from services.market_repository import get_market_db_path
            db_path = Path(get_market_db_path())
            if not db_path.exists():
                return []
            conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=1.5)
            try:
                rows = conn.execute(
                    """
                    SELECT COALESCE(canonical_crop_id, commodity) AS cid,
                           commodity,
                           COUNT(*) AS obs,
                           ROUND(AVG(modal_price), 0) AS avg_modal
                    FROM market_observations
                    WHERE verification_status = 'verified_official'
                      AND modal_price > 0
                    GROUP BY cid
                    ORDER BY obs DESC
                    LIMIT 5
                    """
                ).fetchall()
                return [
                    f"{r[1]} (₹{int(r[3]):,}/qtl avg across {r[2]} obs)"
                    for r in rows
                    if r[1] and r[3]
                ]
            finally:
                conn.close()
        except Exception:
            return []

    def _local_chat_reply(self, message: str, context: dict | None = None) -> str:
        q = message.lower().strip()
        crop = (context or {}).get("crop") or "your crop"
        loc = (context or {}).get("location") or "your region"

        if re.fullmatch(r"(hi+|hello+|hey+|namaste|hlo+|good\s+(morning|afternoon|evening))[\s!?.]*", q):
            return (
                f"👋 Hello! I'm your AgroPulse Agronomic Advisor (focused on {crop} around {loc}).\n"
                f"How can I help today? You can ask me:\n"
                f"• Which crops fit your region & soil season best\n"
                f"• When to sell {crop} or how nearby APMC mandis compare\n"
                f"• Irrigation timing, NPK dosing, or leaf disease treatment"
            )

        if any(w in q for w in ["best crop", "which crop", "what crop", "produce", "grow", "sow", "recommend", "profitable", "kharif", "rabi", "zaid"]):
            highlights = self._query_verified_crop_highlights()
            top_line = (
                f"• **Verified Active Crops in Database:** {', '.join(highlights[:4])}.\n"
                if highlights
                else ""
            )
            return (
                f"🌱 **Choosing the Best Crop for {loc}:**\n"
                f"The most profitable crop depends on your season, soil moisture, and irrigation access:\n"
                f"{top_line}"
                f"• **Rabi (Cool/Dry):** Wheat, Chickpea (Chana), Mustard, or Potato offer lower pest risk under moderate water.\n"
                f"• **Kharif / Assured Water:** Paddy (Rice), Maize, Soybean, Groundnut, or Pigeon Pea (Tur) match monsoon humidity; Turmeric thrives in fertile loamy soils with 8–9 month horizons.\n"
                f"• **Tip:** Share your **soil type (black cotton / red loamy / sandy)**, **season**, and **water availability** so I can narrow the exact top 2 crops, or test returns in **Profit Simulator**."
            )

        if any(w in q for w in ["price", "sell", "market", "mandi", "arbitrage", "profit", "rate", "quintal"]):
            return (
                f"📊 **Market Strategy for {crop} ({loc}):**\n"
                f"1. **Compare Nearby APMC Mandis:** Check the Market Arbitrage tab to spot spread opportunities across regional yards before dispatching.\n"
                f"2. **Moisture & Grading:** Drying produce to standard mandi moisture (<12% for grains) typically eliminates 4–8% buyer deductions.\n"
                f"3. **Staggered Selling:** When observed trends are rising and demand is strong, splitting harvest sales across 2–3 tranches reduces timing risk."
            )
        if any(w in q for w in ["rain", "weather", "heat", "drought", "irrigat", "water", "climate", "monsoon"]):
            return (
                f"🌦️ **Climate & Irrigation Guidance ({loc}):**\n"
                f"• **Irrigation Timing:** Water early morning (5:30–8:00 AM) to cut evaporation loss by up to 30%.\n"
                f"• **Pre-Rain Protocol:** Avoid urea or pesticide spraying when >10 mm rain is forecast within 24 hours to prevent runoff.\n"
                f"• **Drainage Check:** Keep peripheral field channels clear during heavy showers to prevent root stress in {crop}."
            )
        if any(w in q for w in ["disease", "leaf", "rust", "blight", "pest", "fungus", "yellow", "spot", "mildew"]):
            return (
                f"🔬 **Crop Health & Integrated Pest Management ({crop}):**\n"
                f"• **Quick Diagnosis:** Upload a clear leaf photo in the **AI Crop Health** module for lesion screening and treatment protocol.\n"
                f"• **Early Action:** Remove severely infected lower leaves first and avoid overhead sprinkler irrigation during humid evenings.\n"
                f"• **Targeted Control:** Rotate fungicide modes of action and observe label pre-harvest intervals."
            )
        if any(w in q for w in ["fertilizer", "soil", "npk", "urea", "nitrogen", "yield", "plant", "seed"]):
            return (
                f"🌱 **Soil & Yield Optimization for {crop}:**\n"
                f"• **Split Nitrogen:** Apply nitrogen in 3 split doses (basal, active vegetative, and pre-flowering) rather than a single broadcast.\n"
                f"• **Micronutrients & Organic Matter:** Incorporate compost plus soil-tested zinc/boron to improve grain or rhizome fill.\n"
                f"• **ROI Modeling:** Use the **ML Price Engine** and **Profit Simulator** tabs to test yield-per-acre against transport overhead."
            )
        return (
            f"🌾 **Agronomic Guidance ({crop} — {loc}):**\n"
            f"For \"{message}\", check these exact modules in AgroPulse-AI:\n"
            f"• **Market Prices:** Check Verified Market Price Vectors for {crop} daily modal prices & spread.\n"
            f"• **Weather Risk:** Review NASA POWER history and Open-Meteo 7-day forecast in Climate Intelligence.\n"
            f"• Ask me specifically about sowing seasons, irrigation timing, pest symptoms, or mandi selling strategy!"
        )

    async def get_farming_advice(
        self,
        weather_data: dict,
        demand_score: float | None = None,
        trend: str = "Unavailable",
        crop: str | None = None,
        best_crop: str | None = None,
    ) -> str:
        if not self.client or self._disabled_due_to_auth or time.monotonic() < self._quota_cooldown_until:
            return build_local_strategy(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

        demand_line = (
            f"Market Demand Score: {demand_score}/10"
            if demand_score is not None
            else "Market Demand Score: UNAVAILABLE in AGMARKNET (do NOT invent or cite any numeric demand score)"
        )
        focus_line = f"- Active Selected Crop: {crop}\n" if crop else ""
        heuristic_line = (
            f"- Weather-Heuristic Crop Benchmark: {best_crop} (do not recommend unrelated random crops contradicting this)\n"
            if best_crop
            else ""
        )
        prompt = (
            f"As an expert Agricultural Advisor, provide strategic advice based ONLY on these inputs:\n"
            f"- Location: {weather_data.get('location')}, Weather: {weather_data['condition']}, "
            f"Temp: {weather_data['temperature']}°C, Humidity: {weather_data['humidity']}%\n"
            f"{focus_line}{heuristic_line}"
            f"- {demand_line}, Price Trend: {trend}\n"
            f"Give 3 concise actionable plain-text bullet points focusing on irrigation, disease scouting, and harvest grading/selling. Avoid recommending unrelated alternative crop species."
        )

        for model_name in self._candidate_models():
            try:
                completion = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.client.chat.completions.create,
                        model=model_name,
                        messages=[
                            {"role": "system", "content": "You are a concise, data-driven agricultural consultant."},
                            {"role": "user", "content": prompt},
                        ],
                        temperature=0.5,
                        max_tokens=600,
                    ),
                    timeout=self.request_timeout,
                )
                cleaned = _extract_groq_content(completion)
                if cleaned:
                    return cleaned
            except asyncio.TimeoutError:
                logger.warning(f"Groq advice request timed out ({model_name}).")
                break
            except Exception as exc:
                kind = self._classify_exception(exc)
                if kind == "auth":
                    self._disabled_due_to_auth = True
                    logger.warning("Groq API key rejected; using local agronomic advice synthesizer.")
                    break
                if kind == "quota":
                    self._quota_cooldown_until = time.monotonic() + self.quota_cooldown_seconds
                    logger.warning("Groq quota/rate-limit reached on advice; skipping retries.")
                    break
                logger.warning(f"Error calling Groq API ({model_name}): {str(exc)[:140]}")
        return build_local_strategy(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)


groq_service = GroqService()
