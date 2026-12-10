import os
from dotenv import load_dotenv
from loguru import logger
import google.generativeai as genai

load_dotenv()

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def _local_agronomic_synthesis(weather_data: dict, demand_score: float, trend: str) -> str:
    temp = float(weather_data.get("temperature", 26))
    rain = float(weather_data.get("rainfall_forecast", 0))
    risk = weather_data.get("risk_level", "Low")
    return (
        f"Risk Posture: {risk} | Thermal window at {temp}°C with {rain} mm forecast rainfall. "
        f"Demand momentum ({demand_score}/10, {trend}) favors prioritizing moisture conservation and grade-1 post-harvest sorting."
    )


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

    async def get_farming_advice(self, weather_data: dict, demand_score: float, trend: str) -> str:
        if not self.api_key or self._disabled_due_to_auth:
            return _local_agronomic_synthesis(weather_data, demand_score, trend)

        prompt = (
            f"As an expert Agricultural Advisor, summarize 2 concise bullet points for a farmer:\n"
            f"- Weather: {weather_data['condition']}, Temp: {weather_data['temperature']}°C, Humidity: {weather_data['humidity']}%\n"
            f"- Market Demand: {demand_score}/10, Price Trend: {trend}"
        )

        try:
            model = genai.GenerativeModel(DEFAULT_GEMINI_MODEL)
            response = await model.generate_content_async(prompt)
            return response.text or _local_agronomic_synthesis(weather_data, demand_score, trend)
        except Exception as e:
            err_str = str(e)
            if "API_KEY_INVALID" in err_str or "API key not valid" in err_str or "400" in err_str:
                self._disabled_due_to_auth = True
                logger.warning("Gemini API key invalid; switching to built-in agronomic synthesis.")
            elif "429" in err_str:
                logger.warning("Gemini API quota exceeded; using built-in synthesis.")
            else:
                logger.warning(f"Gemini API error: {err_str}")
            return _local_agronomic_synthesis(weather_data, demand_score, trend)


gemini_service = GeminiService()
