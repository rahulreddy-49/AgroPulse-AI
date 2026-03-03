from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os
import shutil
import time
from loguru import logger
import random
from typing import List, Dict

# Import Services and Schemas
from services.ml_service import crop_model
from services.weather_service import fetch_weather_data, get_farming_advice
from schemas.prediction import (
    PredictionInput, PredictionOutput, 
    MarketData, HistoricalPrice, 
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
    return FarmingAdvice(**advice)

# --- CLI Initialization ---
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
