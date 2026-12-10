from datetime import datetime
import random
import httpx
from cachetools import TTLCache
from loguru import logger

from schemas.prediction import (
    DataClassification,
    LIVE_WEATHER_DISCLAIMER,
    SYNTHETIC_WEATHER_DISCLAIMER,
)

# 10-minute cache for up to 256 locations
weather_cache: TTLCache = TTLCache(maxsize=256, ttl=600)

WMO_CONDITIONS = {
    0: ("Clear Sky", "01d", "Low"),
    1: ("Mostly Clear", "01d", "Low"),
    2: ("Partly Cloudy", "02d", "Low"),
    3: ("Cloudy", "03d", "Low"),
    45: ("Mist", "50d", "Medium"),
    48: ("Fog", "50d", "Medium"),
    51: ("Light Drizzle", "09d", "Low"),
    53: ("Drizzle", "09d", "Medium"),
    55: ("Heavy Drizzle", "09d", "Medium"),
    61: ("Light Rain", "10d", "Medium"),
    63: ("Rainy", "10d", "Medium"),
    65: ("Heavy Rain", "10d", "High"),
    80: ("Rain Showers", "09d", "Medium"),
    81: ("Moderate Showers", "09d", "Medium"),
    82: ("Heavy Showers", "09d", "High"),
    95: ("Thunderstorm", "11d", "High"),
    96: ("Severe Storm", "11d", "High"),
    99: ("Thunderstorm & Hail", "11d", "High"),
}


def _fallback_weather(location: str) -> dict:
    now = datetime.now()
    seed = sum(ord(ch) for ch in f"{location.lower()}-{now.strftime('%Y-%m-%d-%H')}")
    rng = random.Random(seed)
    conditions = [
        ("Sunny", "01d", "Low"),
        ("Partly Cloudy", "02d", "Low"),
        ("Cloudy", "03d", "Low"),
        ("Rainy", "10d", "Medium"),
        ("Mist", "50d", "Medium"),
    ]
    cond, icon, risk = rng.choice(conditions)
    temp = round(rng.uniform(21.0, 36.5), 1)
    rain = round(rng.uniform(4.0, 28.0), 1) if cond == "Rainy" else round(rng.uniform(0.0, 4.5), 1)
    if temp > 38 or rain > 25:
        risk = "High"

    return {
        "location": location,
        "temperature": temp,
        "humidity": rng.randint(38, 86),
        "wind_speed": round(rng.uniform(4.0, 22.0), 1),
        "rainfall_forecast": rain,
        "condition": cond,
        "condition_icon": icon,
        "uv_index": rng.randint(2, 10),
        "risk_level": risk,
        "sunrise": "06:12 AM",
        "sunset": "06:45 PM",
        "last_updated": now.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "regional-model",
        "data_classification": DataClassification.SYNTHETIC_DEMO_DATA.value,
        "source_name": "AgroPulse Weather Fallback Simulator",
        "as_of_date": None,
        "is_synthetic": True,
        "disclaimer": SYNTHETIC_WEATHER_DISCLAIMER,
    }


async def fetch_weather_data(location: str) -> dict:
    clean_loc = (location or "Hyderabad").strip()
    cache_key = clean_loc.lower()

    if cache_key in weather_cache:
        logger.debug(f"Returning cached weather for {clean_loc}")
        return weather_cache[cache_key]

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            geo_resp = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": clean_loc, "count": 1, "language": "en", "format": "json"},
            )
            geo_data = geo_resp.json()
            results = geo_data.get("results") or []

            if results:
                place = results[0]
                lat, lon = place["latitude"], place["longitude"]
                resolved_name = ", ".join(
                    p for p in [place.get("name"), place.get("admin1") or place.get("country")] if p
                )

                wx_resp = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
                        "daily": "uv_index_max,precipitation_sum,sunrise,sunset",
                        "timezone": "auto",
                        "forecast_days": 1,
                    },
                )
                wx = wx_resp.json()
                current = wx.get("current", {})
                daily = wx.get("daily", {})

                code = int(current.get("weather_code", 1))
                cond, icon, risk = WMO_CONDITIONS.get(code, ("Partly Cloudy", "02d", "Low"))
                temp = round(float(current.get("temperature_2m", 28.0)), 1)
                rain_sum = round(float((daily.get("precipitation_sum") or [0.0])[0] or 0.0), 1)
                if temp >= 39 or rain_sum >= 30:
                    risk = "High"
                elif rain_sum >= 10 and risk == "Low":
                    risk = "Medium"

                def _fmt_sun(iso_list, default_val):
                    if iso_list and isinstance(iso_list[0], str) and "T" in iso_list[0]:
                        dt = datetime.fromisoformat(iso_list[0])
                        return dt.strftime("%I:%M %p")
                    return default_val

                obs_time = current.get("time")
                data = {
                    "location": resolved_name or clean_loc,
                    "temperature": temp,
                    "humidity": int(current.get("relative_humidity_2m", 60)),
                    "wind_speed": round(float(current.get("wind_speed_10m", 10.0)), 1),
                    "rainfall_forecast": rain_sum,
                    "condition": cond,
                    "condition_icon": icon,
                    "uv_index": int(round(float((daily.get("uv_index_max") or [5])[0] or 5))),
                    "risk_level": risk,
                    "sunrise": _fmt_sun(daily.get("sunrise"), "06:12 AM"),
                    "sunset": _fmt_sun(daily.get("sunset"), "06:45 PM"),
                    "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "source": "open-meteo-live",
                    "data_classification": None,
                    "source_name": "Open-Meteo Geocoding & Forecast API",
                    "as_of_date": str(obs_time) if obs_time else None,
                    "is_synthetic": False,
                    "disclaimer": LIVE_WEATHER_DISCLAIMER,
                }
                weather_cache[cache_key] = data
                return data
    except Exception as e:
        logger.warning(f"Live weather lookup failed for '{clean_loc}', using fallback: {e}")

    data = _fallback_weather(clean_loc)
    weather_cache[cache_key] = data
    return data


def get_farming_advice(weather_data: dict, demand_score: float, trend: str) -> dict:
    temp = float(weather_data["temperature"])
    cond = str(weather_data["condition"])
    risk = str(weather_data["risk_level"])
    rain = float(weather_data.get("rainfall_forecast", 0))
    humidity = int(weather_data.get("humidity", 55))

    advice = []

    if temp > 38:
        advice.append("Heat Alert: Schedule drip or early-morning irrigation before 8 AM to reduce evapotranspiration.")
    elif temp < 12:
        advice.append("Frost Watch: Apply organic mulch or light evening irrigation to insulate young root zones.")

    if "Rain" in cond or "Storm" in cond or rain > 15:
        advice.append("Rain Protocol: Pause urea top-dressing and foliar sprays to prevent nutrient leaching; clear field drainage channels.")
    elif humidity > 80:
        advice.append("High Humidity Advisory: Monitor lower leaves for fungal blight or rust; ensure adequate row ventilation.")

    if trend.lower() == "rising" and demand_score >= 7:
        advice.append("Market Peak Signal: Strong buyer pull detected — stagger lot dispatches or utilize warehouse receipts for top INR realization.")
    elif trend.lower() == "falling":
        advice.append("Softening Market: Consider locking forward APMC/eNAM lots early or shifting to value-added grading.")

    if not advice:
        advice.append("Optimal Agronomic Window: Conditions favor scheduled nutrient application and standard harvest logistics.")

    best_crop = (
        "Basmati Rice / Paddy"
        if rain > 20
        else "Cotton / Maize"
        if temp >= 30
        else "Wheat (HD-2967) / Mustard"
    )
    profit_est = (
        "High Growth (+12% to +18%)"
        if trend.lower() == "rising"
        else "Protected Margin (+4% to +7%)"
        if trend.lower() == "stable"
        else "Defensive Hedging (+2%)"
    )

    return {
        "advice": " | ".join(advice),
        "risk_indicator": risk,
        "best_crop": best_crop,
        "profit_estimation": profit_est,
        "predicted_trend": trend,
    }
