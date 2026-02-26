import random
import httpx
from cachetools import TTLCache
import time

# Simulation of 10 min cache
cache = TTLCache(maxsize=100, ttl=600)

WEATHER_ICON_MAPPING = {
    "Sunny": "01d",
    "Cloudy": "03d",
    "Rainy": "10d",
    "Partly Cloudy": "02d",
    "Thunderstorm": "11d",
    "Haze": "50d"
}

async def fetch_weather_data(location: str):
    if location in cache:
        return cache[location]
        
    try:
        # In a real app, you would fetch from OpenWeatherMap or similar
        # For this upgraded version, we produce more complex structure
        weather_conditions = list(WEATHER_ICON_MAPPING.keys())
        condition = random.choice(weather_conditions)
        
        sunrise = "06:15 AM"
        sunset = "06:45 PM"
        
        temp = round(random.uniform(22, 38), 1)
        risk_level = "Low"
        if temp > 35 or condition == "Thunderstorm":
            risk_level = "High"
        elif temp < 20 or condition == "Rainy":
            risk_level = "Moderate"

        response = {
            "location": location,
            "temperature": temp,
            "humidity": random.randint(30, 85),
            "wind_speed": round(random.uniform(5, 25), 1),
            "rainfall_forecast": round(random.uniform(0, 15), 1),
            "condition": condition,
            "condition_icon": WEATHER_ICON_MAPPING.get(condition, "01d"),
            "uv_index": random.randint(1, 11),
            "risk_level": risk_level,
            "sunrise": sunrise,
            "sunset": sunset,
            "last_updated": time.strftime("%H:%M:%S")
        }
        
        cache[location] = response
        return response
    except Exception as e:
        # Logging here
        raise Exception(f"Failed to fetch weather: {str(e)}")

def get_farming_advice_upgraded(condition, temperature, volatility, predicted_trend):
    advice_points = []
    risk = "Low"
    best_crop = "Corn"
    
    if temperature > 34:
        advice_points.append("Heat stress alert. Increase hydration cycles.")
        risk = "High"
    
    if "Rainy" in condition or "Thunderstorm" in condition:
        advice_points.append("Check drainage. Delay fertilizer application.")
        risk = "Moderate"
        best_crop = "Rice"
    
    if volatility > 0.3:
        advice_points.append("Market volatility is high. Consider partial harvesting or hedging.")
    
    if predicted_trend == "Rising":
        advice_points.append("Prices are trending UP. Hold stock if storage allows.")
    elif predicted_trend == "Falling":
        advice_points.append("Market downturn likely. Sell early or process for longer shelf life.")

    if not advice_points:
        advice_points.append("Favorable conditions. Maintain standard pest scouting.")

    return {
        "advice": " ".join(advice_points),
        "risk_indicator": risk,
        "best_crop": best_crop,
        "profit_estimation": "+12% to +18%" if predicted_trend == "Rising" else "Stable"
    }
