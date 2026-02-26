import time
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Request
from fastapi.middleware.cors import CORSMiddleware
import os
import shutil
import random
from loguru import logger
from dotenv import load_dotenv

# Load ENV variables
load_dotenv()

from services.ml_service import crop_model
from services.weather_service import fetch_weather_data, get_farming_advice_upgraded
from schemas.prediction import (
    PredictionInput, PredictionOutput, WeatherData, MarketData, 
    UploadResponse, FarmingAdvice, HistoricalPrice
)

# Set Logging
if not os.path.exists("logs"):
    os.makedirs("logs")
logger.add("logs/app.log", rotation="500 MB", level="INFO")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load model on startup
    logger.info("Starting up: Loading model...")
    crop_model.load_model()
    yield
    # Clean up on shutdown
    logger.info("Shutting down...")

app = FastAPI(title="AgroPulse-AI Enterprise API", version="2.0.0", lifespan=lifespan)

# CORS Configuration
origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Performance Middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    logger.info(f"Path: {request.url.path} | Time: {process_time:.4f}s")
    return response

@app.get("/")
def read_root():
    return {"message": "Welcome to AgroPulse-AI Enterprise API", "status": "online", "version": "2.0.0"}

@app.post("/predict", response_model=PredictionOutput)
async def predict_price(input_data: PredictionInput):
    try:
        prediction = crop_model.predict(
            input_data.rainfall,
            input_data.temperature,
            input_data.demand,
            input_data.region_id
        )
        # Combine input with output
        response = {**prediction, "crop_name": input_data.crop_name}
        return PredictionOutput(**response)
    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal ML engine error")

@app.get("/weather", response_model=WeatherData)
async def get_weather(location: str = Query(..., description="Location for weather")):
    try:
        data = await fetch_weather_data(location)
        return WeatherData(**data)
    except Exception as e:
        logger.error(f"Weather error: {str(e)}")
        raise HTTPException(status_code=503, detail="Weather service unavailable")

@app.get("/market-data", response_model=MarketData)
async def get_market_data(location: str = "global", crop: str = "Corn"):
    # Simulated sophisticated market logic
    base_price = 45.0 + random.uniform(-10, 10)
    history = []
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for m in months:
        var = random.uniform(-5, 5)
        history.append(HistoricalPrice(month=m, price=round(base_price + var, 2)))
    
    data = {
        "avg_price": round(base_price, 2),
        "highest_price": round(max([h.price for h in history]), 2),
        "lowest_price": round(min([h.price for h in history]), 2),
        "volatility_index": round(random.uniform(0.1, 0.45), 2),
        "demand_index": round(random.uniform(5, 9.8), 2),
        "monthly_trend": history
    }
    return MarketData(**data)

@app.post("/upload", response_model=UploadResponse)
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files allowed")
    
    # Ensure uploads dir exists
    if not os.path.exists("uploads"):
        os.makedirs("uploads")

    file_location = f"uploads/new_data_{int(time.time())}.csv"
    with open(file_location, "wb+") as file_buffer:
        shutil.copyfileobj(file.file, file_buffer)
    
    success, message, metrics = crop_model.train_on_csv(file_location)
    
    if not success:
        logger.warning(f"Upload failed: {message}")
        raise HTTPException(status_code=400, detail=message)
    
    return UploadResponse(
        message=message, 
        status="success", 
        accuracy_metrics=metrics,
        model_version=crop_model.version
    )

@app.get("/advice", response_model=FarmingAdvice)
async def get_advice(
    condition: str = "Sunny", 
    temperature: float = 25.0,
    volatility: float = 0.2,
    trend: str = "Stable"
):
    result = get_farming_advice_upgraded(condition, temperature, volatility, trend)
    return FarmingAdvice(**result)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
