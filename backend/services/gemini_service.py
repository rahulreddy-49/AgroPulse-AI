import asyncio
import os
from dotenv import load_dotenv
from loguru import logger
import google.generativeai as genai

load_dotenv()

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
FALLBACK_GEMINI_MODELS = ["gemini-flash-latest", "gemma-4-31b-it"]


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


class GeminiService:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self._disabled_due_to_auth = False
        if not self.api_key:
            logger.info("GEMINI_API_KEY not configured; using built-in synthesis.")
        else:
            try:
                genai.configure(api_key=self.api_key)
                logger.info("Gemini service configured.")
            except Exception as e:
                logger.warning(f"Failed to configure Gemini service: {e}")

    async def get_farming_advice(
        self,
        weather_data: dict,
        demand_score: float | None = None,
        trend: str = "Unavailable",
        crop: str | None = None,
        best_crop: str | None = None,
    ) -> str:
        if not self.api_key or self._disabled_due_to_auth:
            return _local_agronomic_synthesis(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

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

        for model_name in list(dict.fromkeys([DEFAULT_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS])):
            try:
                model = genai.GenerativeModel(model_name)
                response = await asyncio.wait_for(model.generate_content_async(prompt), timeout=4.5)
                if getattr(response, "text", None):
                    return response.text.strip()
            except Exception as e:
                err_str = str(e)
                if "API_KEY_INVALID" in err_str or "API key not valid" in err_str or "400" in err_str:
                    self._disabled_due_to_auth = True
                    logger.warning("Gemini API key invalid; switching to built-in agronomic synthesis.")
                    break
                logger.warning(f"Gemini model '{model_name}' unavailable: {err_str[:160]}")
        return _local_agronomic_synthesis(weather_data, demand_score, trend, crop=crop, best_crop=best_crop)

    async def chat_reply(self, message: str, context: dict | None = None) -> str | None:
        if not self.api_key or self._disabled_due_to_auth:
            return None
        crop = (context or {}).get("crop") or "General"
        location = (context or {}).get("location") or "India"
        prompt = (
            f"You are AgroPulse AI, an expert agricultural economist and agronomist (Context: crop={crop}, location={location}). "
            f"Answer the farmer's question directly and concisely:\n{message}"
        )
        for model_name in list(dict.fromkeys([DEFAULT_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS])):
            try:
                model = genai.GenerativeModel(model_name)
                response = await model.generate_content_async(prompt)
                txt = (getattr(response, "text", None) or "").strip()
                if txt:
                    return txt
            except Exception as e:
                err_str = str(e)
                if "API_KEY_INVALID" in err_str or "API key not valid" in err_str:
                    self._disabled_due_to_auth = True
                    break
                logger.debug(f"Gemini chat model '{model_name}' unavailable: {err_str[:120]}")
        return None


gemini_service = GeminiService()
