import random
import httpx

# Mock API functions for MVP
# In production, replace with real API keys or calls

async def fetch_weather_data(location):
    # Simulated weather API for demonstration
    weather_conditions = ["Sunny", "Cloudy", "Rainy", "Partly Cloudy", "Thunderstorm", "Haze"]
    
    # Realistically, you'd use httpx.get(f"https://open-meteo.com/v1/forecast?latitude=...&longitude=...")
    # For demo, returning realistic mock data
    
    return {
        "location": location,
        "temperature": round(random.uniform(22, 38), 1),
        "humidity": random.randint(30, 85),
        "wind_speed": round(random.uniform(5, 25), 1),
        "rainfall_forecast": round(random.uniform(0, 15), 1),
        "condition": random.choice(weather_conditions),
        "uv_index": random.randint(1, 11),
        "last_updated": "Recently"
    }

def get_farming_advice(condition, temperature):
    # Mapping conditions and temperatures to advice
    if temperature > 35:
        return "High temperatures detected. Increase irrigation frequency and consider shade nets if possible."
    elif temperature < 15:
        return "Cooler temperatures may slow crop growth. Protect delicate seedlings or adjust fertilizer accordingly."
    
    if "Rainy" in condition or "Thunderstorm" in condition:
        return "Rainfall forecast. Avoid applying fertilizers today and check drainage paths to prevent waterlogging."
    elif "Sunny" in condition:
        return "Optimal sunlight. Good day for weed control and applying top-dressing fertilizers."
    
    return "Weather is stable. Maintain standard maintenance routines like pest scouting and crop health checks."
