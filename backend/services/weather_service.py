from datetime import datetime
import math
import random
from typing import Any, Dict, List, Optional
import httpx
from cachetools import TTLCache
from loguru import logger

from schemas.prediction import (
    DataClassification,
    LIVE_WEATHER_DISCLAIMER,
    SYNTHETIC_WEATHER_DISCLAIMER,
)

# 10-minute cache for up to 256 locations/coordinate pairs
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


def _fallback_weather(location: str, *, reason: Optional[str] = None) -> dict:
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
        "resolved_latitude": None,
        "resolved_longitude": None,
        "timezone": None,
        "coordinate_source": "none",
        "forecast_status": "FORECAST_UNAVAILABLE",
        "forecast_error": reason or "Live Open-Meteo 7-day forecast unavailable; synthetic fallback is not real forecast data.",
        "forecast_daily": [],
        "units": {"temperature": "C", "precipitation": "mm/day", "wind_speed": "km/h"},
    }


def _parse_forecast_daily(daily: Dict[str, Any]) -> List[Dict[str, Any]]:
    dates = daily.get("time") or []
    if not isinstance(dates, list) or not dates:
        return []
    t_max_list = daily.get("temperature_2m_max") or []
    t_min_list = daily.get("temperature_2m_min") or []
    precip_list = daily.get("precipitation_sum") or []
    code_list = daily.get("weather_code") or []
    uv_list = daily.get("uv_index_max") or []

    parsed: List[Dict[str, Any]] = []
    for idx, d in enumerate(dates[:7]):
        raw_code = code_list[idx] if idx < len(code_list) else None
        wcode = int(raw_code) if raw_code is not None else None
        cond = WMO_CONDITIONS.get(wcode, ("Partly Cloudy", "02d", "Low"))[0] if wcode is not None else "Unknown"
        parsed.append(
            {
                "date": str(d),
                "temp_max_c": round(float(t_max_list[idx]), 1) if idx < len(t_max_list) and t_max_list[idx] is not None else None,
                "temp_min_c": round(float(t_min_list[idx]), 1) if idx < len(t_min_list) and t_min_list[idx] is not None else None,
                "precipitation_mm": round(float(precip_list[idx]), 1) if idx < len(precip_list) and precip_list[idx] is not None else None,
                "weather_code": wcode,
                "condition": cond,
                "uv_index_max": round(float(uv_list[idx]), 1) if idx < len(uv_list) and uv_list[idx] is not None else None,
            }
        )
    return parsed


async def fetch_weather_data(
    location: str,
    *,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    coordinate_source: Optional[str] = None,
) -> dict:
    clean_loc = (location or "Hyderabad").strip()
    has_explicit_coords = lat is not None and lng is not None
    cache_key = (
        clean_loc.lower(),
        round(float(lat), 4) if has_explicit_coords else None,
        round(float(lng), 4) if has_explicit_coords else None,
    )

    if cache_key in weather_cache:
        logger.debug(f"Returning cached weather for {clean_loc}")
        return weather_cache[cache_key]

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resolved_name = clean_loc
            resolved_coord_source = (coordinate_source or "").strip() or "open_meteo_geocoding"

            if has_explicit_coords:
                resolved_lat = float(lat)
                resolved_lng = float(lng)
                if not coordinate_source:
                    resolved_coord_source = "verified_market_coordinates"
            else:
                geo_resp = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": clean_loc, "count": 1, "language": "en", "format": "json"},
                )
                geo_resp.raise_for_status()
                geo_data = geo_resp.json()
                results = geo_data.get("results") or []
                if not results:
                    raise ValueError(f"Open-Meteo geocoding found no coordinates for '{clean_loc}'")
                place = results[0]
                resolved_lat, resolved_lng = float(place["latitude"]), float(place["longitude"])
                resolved_name = ", ".join(
                    p for p in [place.get("name"), place.get("admin1") or place.get("country")] if p
                )
                resolved_coord_source = "open_meteo_geocoding"

            wx_resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": resolved_lat,
                    "longitude": resolved_lng,
                    "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,uv_index_max,sunrise,sunset,weather_code",
                    "timezone": "auto",
                    "forecast_days": 7,
                },
            )
            wx_resp.raise_for_status()
            wx = wx_resp.json()
            current = wx.get("current") or {}
            daily = wx.get("daily") or {}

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
            forecast_daily = _parse_forecast_daily(daily)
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
                "resolved_latitude": round(resolved_lat, 4),
                "resolved_longitude": round(resolved_lng, 4),
                "timezone": str(wx.get("timezone")) if wx.get("timezone") else None,
                "coordinate_source": resolved_coord_source,
                "forecast_status": "LIVE_FORECAST",
                "forecast_error": None,
                "forecast_daily": forecast_daily,
                "units": {"temperature": "C", "precipitation": "mm/day", "wind_speed": "km/h"},
            }
            weather_cache[cache_key] = data
            return data
    except Exception as e:
        logger.warning(f"Live weather lookup failed for '{clean_loc}', using fallback: {e}")

    data = _fallback_weather(
        clean_loc,
        reason=f"Live Open-Meteo 7-day forecast unavailable ({clean_loc}); synthetic fallback values are never plotted as verified forecasts.",
    )
    weather_cache[cache_key] = data
    return data


def get_farming_advice(
    weather_data: dict,
    demand_score: Optional[float] = None,
    trend: str = "Unavailable",
    crop: Optional[str] = None,
) -> dict:
    temp = float(weather_data["temperature"])
    cond = str(weather_data["condition"])
    risk = str(weather_data["risk_level"])
    rain = float(weather_data.get("rainfall_forecast", 0))
    humidity = int(weather_data.get("humidity", 55))

    has_demand = demand_score is not None and math.isfinite(float(demand_score))
    trend_clean = (trend or "Unavailable").strip() or "Unavailable"
    trend_lower = trend_clean.lower()

    advice = []

    if temp > 38:
        advice.append("Heat Alert: Schedule drip or early-morning irrigation before 8 AM to reduce evapotranspiration.")
    elif temp < 12:
        advice.append("Frost Watch: Apply organic mulch or light evening irrigation to insulate young root zones.")

    if "Rain" in cond or "Storm" in cond or rain > 15:
        advice.append("Rain Protocol: Pause urea top-dressing and foliar sprays to prevent nutrient leaching; clear field drainage channels.")
    elif humidity > 80:
        advice.append("High Humidity Advisory: Monitor lower leaves for fungal blight or rust; ensure adequate row ventilation.")

    if has_demand and trend_lower == "rising" and float(demand_score) >= 7:
        advice.append("Market Peak Signal: Strong buyer pull detected — stagger lot dispatches or utilize warehouse receipts for top INR realization.")
    elif trend_lower == "falling":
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
    if trend_lower in ("unavailable", "unknown"):
        profit_est = "Unavailable (No Verified Trend)"
    elif not has_demand:
        profit_est = (
            "Rising Trajectory (Buyer Demand Signal Unavailable)"
            if trend_lower == "rising"
            else "Stable Trajectory (Buyer Demand Signal Unavailable)"
            if trend_lower == "stable"
            else "Defensive Hedging (Buyer Demand Signal Unavailable)"
        )
    else:
        profit_est = (
            "High Growth (+12% to +18%)"
            if trend_lower == "rising"
            else "Protected Margin (+4% to +7%)"
            if trend_lower == "stable"
            else "Defensive Hedging (+2%)"
        )

    return {
        "advice": " | ".join(advice),
        "risk_indicator": risk,
        "best_crop": best_crop,
        "profit_estimation": profit_est,
        "predicted_trend": trend_clean,
        "demand_score_provided": has_demand,
        "demand_status": "VERIFIED_SCORE_PROVIDED" if has_demand else "UNAVAILABLE_IN_AGMARKNET",
        "best_crop_method": "WEATHER_HEURISTIC_ESTIMATE",
        "provenance_note": (
            f"Weather-heuristic crop fit ({best_crop}) is estimated from temperature/rainfall thresholds only"
            f"{f'; active focus: {crop}' if crop else ''}. Buyer demand volume is "
            f"{f'{float(demand_score):.1f}/10' if has_demand else 'unavailable in AGMARKNET'}."
        ),
    }
