import random
import httpx
from datetime import datetime
from loguru import logger
import os

# Caching Mechanism (Simple memory cache for Enterprise MVP)
weather_cache = {}

async def fetch_weather_data(location: str):
    now = datetime.now()
    # Check cache (10 min expiry)
    if location in weather_cache:
        cached_time, data = weather_cache[location]
        if (now - cached_time).total_seconds() < 600:
            logger.info(f"Returning cached weather for {location}")
            return data

    logger.info(f"Fetching fresh weather for {location}")
    # In a real enterprise setup, we would use:
    # api_key = os.getenv("WEATHER_API_KEY")
    # response = await httpx.get(f"https://api.openweathermap.org/data/2.5/weather?q={location}&appid={api_key}&units=metric")
    # data = response.json()
    
    # Realistic Simulation for Demo
    weather_conditions = [
        ("Sunny", "01d", "Low"),
        ("Cloudy", "03d", "Low"),
        ("Rainy", "10d", "Medium"),
        ("Partly Cloudy", "02d", "Low"),
        ("Thunderstorm", "11d", "High"),
        ("Mist", "50d", "Medium")
    ]
    cond, icon, risk = random.choice(weather_conditions)
    
    data = {
        "location": location,
        "temperature": round(random.uniform(18, 42), 1),
        "humidity": random.randint(20, 95),
        "wind_speed": round(random.uniform(2, 35), 1),
        "rainfall_forecast": round(random.uniform(0, 50), 1),
        "condition": cond,
        "condition_icon": icon,
        "uv_index": random.randint(1, 12),
        "risk_level": risk,
        "sunrise": "06:12 AM",
        "sunset": "06:45 PM",
        "last_updated": now.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # Update cache
    weather_cache[location] = (now, data)
    return data

def get_farming_advice(weather_data: dict, demand_score: float, trend: str):
    temp = weather_data['temperature']
    cond = weather_data['condition']
    risk = weather_data['risk_level']
    
    advice = []
    
    # Weather-based advice
    if temp > 38:
        advice.append("⚠️ Extreme heat: Prioritize early morning irrigation.")
    elif temp < 12:
        advice.append("❄️ Frost risk: Use mulch protectors for seedlings.")
    
    if cond == "Rainy" or cond == "Thunderstorm":
        advice.append("🚫 Rain alert: Hold back on urea application to avoid runoff.")
    
    # Market-based advice
    if trend == "Rising" and demand_score > 7:
        advice.append("📈 Market peak: Hold inventory for maximum INR gains.")
    elif trend == "Falling":
        advice.append("📉 Market cooling: Consider early harvests to secure current INR rates.")
    
    # Generic fallback
    if not advice:
        advice.append("✅ Optimal conditions: Standard fertilization cycle recommended.")
        
    return {
        "advice": " | ".join(advice),
        "risk_indicator": risk,
        "best_crop": "Basmati Rice" if weather_data['rainfall_forecast'] > 20 else "Wheat (Kalyan Sona)",
        "profit_estimation": "High Growth (+12%)" if trend == "Rising" else "Stable (+4%)",
        "predicted_trend": trend
    }
