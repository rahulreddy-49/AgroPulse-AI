import asyncio
import os
from dotenv import load_dotenv
from groq import Groq
from loguru import logger

load_dotenv()

DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")


def build_local_strategy(weather_data: dict, demand_score: float, trend: str) -> str:
    loc = weather_data.get("location", "your region")
    temp = weather_data.get("temperature", 28)
    humidity = weather_data.get("humidity", 60)
    rain = weather_data.get("rainfall_forecast", 0)
    cond = weather_data.get("condition", "Clear")

    irrigation = (
        "Suspend supplemental irrigation for 48 hours and verify field bund drainage."
        if rain >= 15
        else "Use morning micro-irrigation (6–8 AM) to maximize water-use efficiency."
        if temp >= 33
        else "Maintain standard 5–7 day soil moisture irrigation intervals."
    )
    market_play = (
        f"With demand at {demand_score}/10 and a {trend} price trajectory, split harvest sales into 2–3 tranches to capture upside."
        if trend.lower() == "rising"
        else f"Demand stands at {demand_score}/10 ({trend} trend); prioritize grade-A sorting and direct mandi bids to protect margins."
    )
    crop_protection = (
        "Inspect foliage for early powdery mildew or leaf rust due to elevated humidity."
        if humidity >= 75
        else "Low fungal pressure expected; ideal window for scheduled NPK or micronutrient foliar feeding."
    )
    return (
        f"• Regional Climate ({loc} — {cond}, {temp}°C): {irrigation}\n"
        f"• Crop Health Guard: {crop_protection}\n"
        f"• Commercial Strategy: {market_play}"
    )


class GroqService:
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")
        self._disabled_due_to_auth = False
        if not self.api_key:
            logger.info("GROQ_API_KEY not configured; using built-in AgroPulse Strategy Synthesizer.")
            self.client = None
        else:
            self.client = Groq(api_key=self.api_key)
            logger.info("Groq client initialized.")

    async def chat(self, message: str, context: dict | None = None) -> str:
        if self.client and not self._disabled_due_to_auth:
            ctx_line = ""
            if context:
                ctx_line = f" Context: crop={context.get('crop', 'General')}, location={context.get('location', 'India')}."
            try:
                completion = await asyncio.to_thread(
                    self.client.chat.completions.create,
                    model=DEFAULT_GROQ_MODEL,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are AgroPulse AI, an expert agricultural economist and agronomist for Indian and global farmers. "
                                "Give practical, concise, actionable guidance with bullet points." + ctx_line
                            ),
                        },
                        {"role": "user", "content": message},
                    ],
                    temperature=0.6,
                    max_tokens=600,
                )
                return completion.choices[0].message.content or self._local_chat_reply(message, context)
            except Exception as e:
                err_str = str(e)
                if "401" in err_str or "invalid_api_key" in err_str:
                    self._disabled_due_to_auth = True
                    logger.warning("Groq API key rejected (401); switching to built-in AgroPulse Agronomic Engine.")
                else:
                    logger.warning(f"Groq chat error: {err_str}")

        return self._local_chat_reply(message, context)

    def _local_chat_reply(self, message: str, context: dict | None = None) -> str:
        q = message.lower()
        crop = (context or {}).get("crop") or "your crop"
        loc = (context or {}).get("location") or "your region"

        if any(w in q for w in ["price", "sell", "market", "mandi", "arbitrage", "profit", "rate", "quintal"]):
            return (
                f"📊 **Market Strategy for {crop} ({loc}):**\n"
                f"1. **Compare Nearby APMC Mandis:** Check the Market Arbitrage tab to spot ₹200–₹800/quintal spread across regional yards before dispatching.\n"
                f"2. **Moisture & Grading:** Drying produce to standard mandi moisture (<12% for grains) typically eliminates 4–8% buyer deductions.\n"
                f"3. **Staggered Selling:** If demand index is above 7.0 and the 12-month curve is rising, sell 40% at harvest to cover input costs and hold 60% for peak window."
            )
        if any(w in q for w in ["rain", "weather", "heat", "drought", "irrigat", "water", "climate", "monsoon"]):
            return (
                f"🌦️ **Climate & Irrigation Guidance ({loc}):**\n"
                f"• **Irrigation Timing:** Water early morning (5:30–8:00 AM) to cut evaporation loss by up to 30%.\n"
                f"• **Pre-Rain Protocol:** Avoid urea or pesticide spraying when >10 mm rain is forecast within 24 hours to prevent runoff.\n"
                f"• **Drainage Check:** Keep peripheral field channels clear during monsoon spells to prevent root hypoxia in {crop}."
            )
        if any(w in q for w in ["disease", "leaf", "rust", "blight", "pest", "fungus", "yellow", "spot", "mildew"]):
            return (
                f"🔬 **Crop Health & Integrated Pest Management ({crop}):**\n"
                f"• **Quick Diagnosis:** Upload a clear leaf photo in the **AI Crop Health** module for instant lesion classification and treatment protocol.\n"
                f"• **Early Action:** Remove severely infected lower leaves first and avoid overhead sprinkler irrigation in high humidity.\n"
                f"• **Targeted Control:** Rotate fungicide modes of action (e.g., preventive copper/sulfur vs. curative triazoles) and follow label pre-harvest intervals."
            )
        if any(w in q for w in ["fertilizer", "soil", "npk", "urea", "nitrogen", "yield", "sow", "plant", "seed"]):
            return (
                f"🌱 **Soil & Yield Optimization for {crop}:**\n"
                f"• **Split Nitrogen:** Apply nitrogen in 3 split doses (basal, active vegetative, and pre-flowering) rather than a single heavy broadcast.\n"
                f"• **Soil Carbon & Micronutrients:** Incorporate compost/vermicompost plus zinc/boron based on soil test values to boost grain/fruit fill.\n"
                f"• **ROI Modeling:** Use the **ML Price Engine** and **Profit Simulator** tabs to test yield-per-acre vs. logistics cost before scaling acreage."
            )
        return (
            f"🌾 **AgroPulse Agronomic Advisor ({crop} — {loc}):**\n"
            f"I can help you optimize harvest timing, mandi arbitrage, irrigation scheduling, fertilizer splits, and leaf disease management.\n"
            f"• Ask about **current {crop} price trends & when to sell**\n"
            f"• Ask about **irrigation & weather risk in {loc}**\n"
            f"• Ask about **leaf disease symptoms or NPK dosing**"
        )

    async def get_farming_advice(self, weather_data: dict, demand_score: float, trend: str) -> str:
        if not self.client or self._disabled_due_to_auth:
            return build_local_strategy(weather_data, demand_score, trend)

        prompt = (
            f"As an expert Agricultural Advisor, provide strategic advice based on:\n"
            f"- Location: {weather_data.get('location')}, Weather: {weather_data['condition']}, "
            f"Temp: {weather_data['temperature']}°C, Humidity: {weather_data['humidity']}%\n"
            f"- Market Demand Score: {demand_score}/10, Price Trend: {trend}\n"
            f"Give 3 concise actionable bullet points for a farmer."
        )

        try:
            completion = await asyncio.to_thread(
                self.client.chat.completions.create,
                model=DEFAULT_GROQ_MODEL,
                messages=[
                    {"role": "system", "content": "You are a concise, data-driven agricultural consultant."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.6,
                max_tokens=350,
            )
            return completion.choices[0].message.content or build_local_strategy(weather_data, demand_score, trend)
        except Exception as e:
            err_str = str(e)
            if "401" in err_str or "invalid_api_key" in err_str:
                self._disabled_due_to_auth = True
                logger.warning("Groq API key rejected (401); using local agronomic advice synthesizer.")
            else:
                logger.warning(f"Error calling Groq API: {err_str}")
            return build_local_strategy(weather_data, demand_score, trend)


groq_service = GroqService()
