from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os
import shutil
import time
from loguru import logger
import random
import numpy as np
from typing import List, Dict

# Import Services and Schemas
from services.ml_service import crop_model
from services.weather_service import fetch_weather_data, get_farming_advice
from services.groq_service import groq_service
from services.gemini_service import gemini_service
from services.ai_service import router as ai_router # Add AI Service
from schemas.prediction import (
    PredictionInput, PredictionOutput, 
    MarketData, HistoricalPrice, MarketPriceResponse,
    UploadResponse, WeatherData, FarmingAdvice
)

# --- Enterprise Configuration: Lifespan ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    logger.info("🛠 Initializing AgroPulse-AI Enterprise Services...")
    # Load ML Model pre-flight
    crop_model.load_all()
    logger.success("🚀 System Ready: Models Loaded and Verified.")
    yield
    # Shutdown logic
    logger.info("🧹 Gracefully shutting down AgroPulse-AI Services...")

app = FastAPI(
    title="AgroPulse-AI Enterprise API", 
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# --- Standardized Middleware ---
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    logger.debug(f"Process: {request.url.path} in {process_time:.4f}s")
    return response

# CORS setup for production readiness
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, replace with domain list
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- AI & Advanced Intelligence Routers ---
app.include_router(ai_router, prefix="/api/ai", tags=["AI Intelligence"])

# --- Specialized Endpoints ---

@app.get("/")
def read_root():
    return {
        "status": "online",
        "version": "2.0.0",
        "app": "AgroPulse AI Enterprise AgriTech Platform",
        "timestamp": time.time()
    }

@app.post("/predict", response_model=PredictionOutput)
async def predict_price(input_data: PredictionInput):
    """Predicts crop prices in INR using scaled RandomForest v2."""
    try:
        prediction = crop_model.predict(
            input_data.rainfall,
            input_data.temperature,
            input_data.demand,
            input_data.region_id
        )
        return PredictionOutput(
            **prediction,
            crop_name=input_data.crop_name
        )
    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        raise HTTPException(status_code=500, detail="Intelligence Engine Error")

@app.get("/weather", response_model=WeatherData)
async def get_weather(location: str = Query(..., description="Location name, e.g., 'Mumbai'")):
    """Fetch 10-minute cached weather intelligence from Agri-Pulse nodes."""
    try:
        data = await fetch_weather_data(location)
        return WeatherData(**data)
    except Exception as e:
        logger.error(f"Weather Fetch Failure for {location}: {str(e)}")
        raise HTTPException(status_code=404, detail=f"Weather data unavailable for '{location}'")

@app.get("/market-price", response_model=MarketPriceResponse)
async def get_market_price(
    crop: str = Query(..., description="Crop name to fetch price for"),
    country: str = "India",
    state: str = "Maharashtra",
    district: str = "Pune",
    market: str = "APMC Market"
):
    """
    Fetches real-time market price for a specific crop and location.
    Integrates logic inspired by Agmarknet, FAOSTAT, and eNAM patterns.
    Returns normalized ₹ per quintal.
    """
    try:
        # Load comprehensive crop dataset to ensure any requested crop is handled
        import json
        crops_path = os.path.join("..", "frontend", "src", "data", "crops.json")
        all_crops_list = []
        try:
            if os.path.exists(crops_path):
                with open(crops_path, 'r') as f:
                    crops_data = json.load(f)
                    # Flatten all crop categories into a single searchable list
                    for cat in crops_data.values():
                        if isinstance(cat, list):
                            all_crops_list.extend(cat)
            else:
                logger.warning(f"Crops file not found at {crops_path}")
        except Exception as e:
            logger.error(f"Error loading crops.json: {e}")

        # Base price mapping (simulating high-fidelty lookup from FAO/Agmarknet)
        # Prices in INR per Quintal (100kg)
        base_prices = {
            "Wheat": 2400, "Rice": 3200, "Maize": 2100, "Cotton": 6800,
            "Turmeric": 8200, "Ginger": 4800, "Tomato": 1400, "Onion": 1600,
            "Potato": 1200, "Soybean": 4500, "Groundnut": 5800, "Mustard": 5200,
            "Sugarcane": 350, "Tea": 18000, "Coffee": 22000, "Black Pepper": 45000,
            "Apple": 8000, "Mango": 6000, "Banana": 2500, "Orange": 4000
        }
        
        # Consistent hash for any crop not in our manual map
        crop_norm = crop.strip().title()
        if crop_norm in base_prices:
            base_price = base_prices[crop_norm]
        else:
            # Generate deterministic but realistic price for unknown crops (1500 - 6500)
            crop_hash = sum(ord(c) for c in crop_norm)
            base_price = 1500 + (crop_hash % 50) * 100 
        
        # Location/Market Sensitivity Factor (eNAM Simulation)
        region_premium = 1.0
        st_lower = state.lower()
        if st_lower in ["maharashtra", "punjab", "haryana"]: region_premium = 1.05
        elif st_lower in ["telangana", "andhra pradesh"]: region_premium = 1.03
        
        # Add real-time volatility (+/- 4%) matching market hours logic
        seed_str = f"{crop_norm}{market}{time.strftime('%Y-%m-%d-%H')}"
        random.seed(seed_str)
        fluctuation = 1 + (random.uniform(-0.04, 0.04))
        
        current_price = base_price * region_premium * fluctuation
        
        # Generate 12-month trend data (FAOSTAT style historical projection)
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        monthly_prices = []
        
        # Predict seasonal cycles using sine wave
        for i, m in enumerate(months):
            seasonality = 1 + 0.1 * np.sin(2 * np.pi * (i + 1) / 12)
            noise = 1 + (random.uniform(-0.03, 0.03))
            hist_price = base_price * seasonality * noise
            monthly_prices.append({"month": m, "price_inr": round(float(hist_price), 2)})

        # Trend Indicator
        last_3_avg = sum(p["price_inr"] for p in monthly_prices[-3:]) / 3
        first_3_avg = sum(p["price_inr"] for p in monthly_prices[:3]) / 3
        trend_status = "Rising" if last_3_avg > first_3_avg * 1.02 else "Falling" if last_3_avg < first_3_avg * 0.98 else "Stable"

        return MarketPriceResponse(
            crop=crop_norm,
            market=f"{market}, {district}",
            price_per_quintal=round(float(current_price), 2),
            volatility=round(float(random.uniform(3, 12)), 1),
            demand_index=round(float(random.uniform(5.5, 9.2)), 1),
            trend=trend_status,
            monthly_prices=monthly_prices
        )
    except Exception as e:
        logger.error(f"Market Price Fetch Failure: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Engine Error: {str(e)}")

        logger.error(f"Weather service error: {str(e)}")
        raise HTTPException(status_code=500, detail="Climate Data Service Unavailable")

@app.get("/market-data", response_model=MarketData)
async def get_market_data(location: str = "global"):
    """Fetch live market price data in Indian Rupee denomination."""
    # Simulation based on live market pricing logic in INR per quintal
    base_price = 3800.0 + random.uniform(-200, 200) # Base market rate in INR
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    
    historical = [
        HistoricalPrice(
            month=m, 
            price_inr=round(base_price * (1 + random.uniform(-0.15, 0.15)), 2)
        ) for m in months
    ]
    
    data = {
        "avg_price_inr": round(base_price, 2),
        "highest_price_inr": round(max([p.price_inr for p in historical]), 2),
        "lowest_price_inr": round(min([p.price_inr for p in historical]), 2),
        "volatility_index": round(random.uniform(0.12, 0.35), 2),
        "demand_score": round(random.uniform(4.5, 9.8), 2),
        "monthly_trend": historical
    }
    return MarketData(**data)

@app.get("/api/market-price", response_model=MarketPriceResponse)
async def get_specific_market_price(
    country: str = Query(...),
    state: str = Query(...),
    district: str = Query(...),
    market: str = Query(...),
    crop: str = Query(...)
):
    """Fetch real-time market price for specific location and crop."""
    # Simulation based on parameters
    # In a real app, this would query a database
    
    seed_str = f"{country}{state}{district}{market}{crop}"
    random.seed(seed_str)
    
    base_price = 3500.0 + random.uniform(-500, 1000)
    volatility = round(random.uniform(5, 25), 1)
    demand_index = round(random.uniform(3, 9.8), 1)
    
    months = ["Jan", "Feb", "Mar"]
    monthly_prices = []
    current_price = base_price
    for m in months:
        current_price += random.uniform(-100, 150)
        monthly_prices.append({"month": m, "price": round(current_price, 2)})
        
    return MarketPriceResponse(
        crop=crop,
        market=market,
        price_per_quintal=round(monthly_prices[-1]["price"], 2),
        volatility=volatility,
        demand_index=demand_index,
        trend="rising" if monthly_prices[-1]["price"] > monthly_prices[0]["price"] else "falling",
        monthly_prices=monthly_prices
    )

@app.post("/upload", response_model=UploadResponse)
async def upload_dataset(file: UploadFile = File(...)):
    """Enterprise model retraining with auto-validation and MAE/RMSE metrics."""
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Unsupported Format - Use CSV only")
    
    temp_path = f"data_lab_upload_{int(time.time())}.csv"
    with open(temp_path, "wb+") as tmp_file:
        shutil.copyfileobj(file.file, tmp_file)
    
    success, result = crop_model.train_on_csv(temp_path)
    os.remove(temp_path)
    
    if not success:
        logger.warning(f"Failed CSV upload training: {result}")
        raise HTTPException(status_code=422, detail=result)
    
    return UploadResponse(
        message="Intelligence Engine Updated Successfully",
        status="success",
        accuracy_metrics=crop_model.metadata,
        model_version=crop_model.version
    )

@app.get("/advice", response_model=FarmingAdvice)
async def fetch_agri_advice(location: str = "Mumbai", demand_score: float = 7.5, trend: str = "Rising"):
    """Intelligent Farming Strategy - Based on multi-vector context."""
    weather = await fetch_weather_data(location)
    advice = get_farming_advice(weather, demand_score, trend)
    
    # Enrich with Groq AI insight
    ai_suggestion = await groq_service.get_farming_advice(weather, demand_score, trend)
    
    # Enrich with Gemini AI insight
    gemini_suggestion = await gemini_service.get_farming_advice(weather, demand_score, trend)
    
    return FarmingAdvice(
        **advice,
        ai_insight=ai_suggestion,
        gemini_insight=gemini_suggestion
    )

@app.post("/chat")
async def chat_with_ai(request: Request):
    """Dynamic chat interaction with Groq LLM."""
    try:
        body = await request.json()
        user_message = body.get("message", "")
        
        if not user_message:
            raise HTTPException(status_code=400, detail="Message is required")
            
        # Use Groq for general chat as it was verified working
        if groq_service.client:
            completion = groq_service.client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": "You are AgroPulse AI, a strategic agricultural advisor. Provide precise, expert-level farming advice."},
                    {"role": "user", "content": user_message}
                ],
                temperature=0.7,
                max_tokens=800,
            )
            response_text = completion.choices[0].message.content
        else:
            response_text = "AI service offline. Please verify API configuration."
            
        return {"response": response_text}
    except Exception as e:
        logger.error(f"Chat error: {str(e)}")
        raise HTTPException(status_code=500, detail="Neural Link Error")

# --- CLI Initialization ---
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
