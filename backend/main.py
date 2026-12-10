from contextlib import asynccontextmanager
from pathlib import Path
import os
import random
import tempfile
import time
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from loguru import logger
import numpy as np

from schemas.prediction import (
    FarmingAdvice,
    HistoricalPrice,
    MarketData,
    MarketPriceResponse,
    ModelInfoResponse,
    PredictionInput,
    PredictionOutput,
    UploadResponse,
    WeatherData,
)
from services.ai_service import router as ai_router
from services.gemini_service import gemini_service
from services.groq_service import groq_service
from services.ml_service import crop_model, get_crop_baseline
from services.weather_service import fetch_weather_data, get_farming_advice


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing AgroPulse-AI Enterprise Services...")
    crop_model.load_all()
    logger.success(f"System Ready: ML Model v{crop_model.version} loaded (R2={crop_model.metadata.get('R2')}).")
    yield
    logger.info("Shutting down AgroPulse-AI Services...")


app = FastAPI(
    title="AgroPulse-AI Enterprise API",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.4f}"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router, prefix="/api/ai", tags=["AI Intelligence"])


@app.get("/")
def read_root():
    return {
        "status": "online",
        "version": crop_model.version,
        "app": "AgroPulse AI Enterprise AgriTech Platform",
        "timestamp": time.time(),
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "model_loaded": crop_model.model is not None,
        "model_version": crop_model.version,
        "r2_score": crop_model.metadata.get("R2", 0.0),
    }


@app.get("/model-info", response_model=ModelInfoResponse)
def get_model_info():
    meta = crop_model.metadata or {}
    return ModelInfoResponse(
        version=str(meta.get("version", crop_model.version)),
        mae=float(meta.get("MAE", 0.0)),
        rmse=float(meta.get("RMSE", 0.0)),
        r2=float(meta.get("R2", 0.0)),
        samples=int(meta.get("samples", 1200)),
        last_updated=str(meta.get("last_updated", "")),
        features=crop_model.features,
    )


@app.post("/predict", response_model=PredictionOutput)
async def predict_price(input_data: PredictionInput):
    """Predict crop price in INR/quintal using scaled RandomForest v2."""
    try:
        prediction = crop_model.predict(
            rainfall=input_data.rainfall,
            temperature=input_data.temperature,
            demand=input_data.demand,
            region_id=input_data.region_id,
            crop_name=input_data.crop_name,
        )
        return PredictionOutput(**prediction, crop_name=input_data.crop_name)
    except Exception as e:
        logger.error(f"Prediction error: {e}")
        raise HTTPException(status_code=500, detail="Intelligence Engine Error")


@app.get("/weather", response_model=WeatherData)
async def get_weather(location: str = Query("Hyderabad", description="City or district name")):
    """Fetch 10-minute cached live weather intelligence."""
    try:
        data = await fetch_weather_data(location)
        return WeatherData(**data)
    except Exception as e:
        logger.error(f"Weather fetch failure for {location}: {e}")
        raise HTTPException(status_code=500, detail=f"Weather data unavailable for '{location}'")


@app.get("/market-price", response_model=MarketPriceResponse)
async def get_market_price(
    crop: str = Query("Rice", description="Crop name"),
    country: str = Query("India"),
    state: str = Query("Telangana"),
    district: str = Query("Hyderabad"),
    market: str = Query("Bowenpally Market"),
):
    """Fetch calibrated market benchmark and 12-month seasonal curve for a crop and market."""
    try:
        crop_norm = crop.strip().title() or "Rice"
        base_price = get_crop_baseline(crop_norm)

        st_lower = state.strip().lower()
        region_premium = 1.0
        if st_lower in {"maharashtra", "punjab", "haryana", "karnataka"}:
            region_premium = 1.05
        elif st_lower in {"telangana", "andhra pradesh", "gujarat"}:
            region_premium = 1.03
        elif country.strip().lower() not in {"india", ""}:
            region_premium = 1.08

        seed_str = f"{crop_norm}|{country}|{state}|{district}|{market}"
        rng = random.Random(seed_str)
        fluctuation = 1.0 + rng.uniform(-0.04, 0.05)

        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        phase = (sum(ord(c) for c in crop_norm) % 6) * 0.5
        monthly_prices = []
        for idx, m in enumerate(months):
            seasonality = 1.0 + 0.09 * np.sin(2 * np.pi * (idx + 1) / 12 + phase)
            noise = 1.0 + rng.uniform(-0.025, 0.025)
            hist_price = round(float(base_price * region_premium * seasonality * noise), 2)
            monthly_prices.append({"month": m, "price_inr": hist_price})

        prices = [p["price_inr"] for p in monthly_prices]
        current_price = round(float(base_price * region_premium * fluctuation), 2)
        last_3_avg = sum(prices[-3:]) / 3.0
        first_3_avg = sum(prices[:3]) / 3.0

        if last_3_avg > first_3_avg * 1.025:
            trend_status = "Rising"
        elif last_3_avg < first_3_avg * 0.975:
            trend_status = "Falling"
        else:
            trend_status = "Stable"

        volatility = round((float(np.std(prices)) / max(float(np.mean(prices)), 1.0)) * 100, 1)
        demand_index = round(rng.uniform(5.8, 9.3), 1)

        market_label = f"{market}, {district}" if market and district else market or district or "Central APMC"

        return MarketPriceResponse(
            crop=crop_norm,
            market=market_label,
            price_per_quintal=current_price,
            highest_price_inr=round(max(prices + [current_price]), 2),
            lowest_price_inr=round(min(prices + [current_price]), 2),
            volatility=volatility,
            demand_index=demand_index,
            trend=trend_status,
            monthly_prices=monthly_prices,
        )
    except Exception as e:
        logger.error(f"Market price calculation failure: {e}")
        raise HTTPException(status_code=500, detail="Market price calculation failed")


@app.get("/market-data", response_model=MarketData)
async def get_market_data(crop: str = "Wheat"):
    """Fetch aggregate 12-month market price metrics in INR/quintal."""
    base_price = get_crop_baseline(crop)
    rng = random.Random(crop.lower())
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    historical = [
        HistoricalPrice(
            month=m,
            price_inr=round(base_price * (1.0 + 0.08 * float(np.sin(idx / 2)) + rng.uniform(-0.04, 0.04)), 2),
        )
        for idx, m in enumerate(months)
    ]
    prices = [p.price_inr for p in historical]
    return MarketData(
        avg_price_inr=round(float(np.mean(prices)), 2),
        highest_price_inr=round(max(prices), 2),
        lowest_price_inr=round(min(prices), 2),
        volatility_index=round(float(np.std(prices)) / max(float(np.mean(prices)), 1.0), 2),
        demand_score=round(rng.uniform(5.8, 9.2), 2),
        monthly_trend=historical,
    )


@app.get("/sample-csv", response_class=PlainTextResponse)
def download_sample_csv():
    """Return a ready-to-use CSV template for ML model retraining."""
    lines = ["rainfall,temperature,demand,region_id,price"]
    rng = random.Random(42)
    for _ in range(160):
        rain = round(rng.uniform(300, 2100), 1)
        temp = round(rng.uniform(13, 42), 1)
        dem = round(rng.uniform(1.5, 9.8), 2)
        reg = rng.randint(0, 5)
        price = round(
            max(950.0, 2350 + dem * 235 - 0.0012 * ((rain - 1050) ** 2) - 4.5 * ((temp - 25) ** 2) + reg * 110 + rng.uniform(-50, 50)),
            2,
        )
        lines.append(f"{rain},{temp},{dem},{reg},{price}")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=agropulse_sample_dataset.csv"},
    )


@app.post("/upload", response_model=UploadResponse)
async def upload_dataset(file: UploadFile = File(...)):
    """Retrain the RandomForest model on an uploaded CSV dataset."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Unsupported format — please upload a .csv file.")

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
            tmp_path = tmp_file.name
            content = await file.read()
            if not content:
                raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
            tmp_file.write(content)

        success, result = crop_model.train_on_csv(tmp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    if not success:
        raise HTTPException(status_code=422, detail=result)

    return UploadResponse(
        message=result,
        status="success",
        accuracy_metrics=crop_model.get_numeric_metrics(),
        model_version=crop_model.version,
    )


@app.get("/advice", response_model=FarmingAdvice)
async def fetch_agri_advice(location: str = "Hyderabad", demand_score: float = 7.5, trend: str = "Rising"):
    """Fetch contextual weather, market, and AI farming strategy."""
    weather = await fetch_weather_data(location)
    advice = get_farming_advice(weather, demand_score, trend)
    ai_suggestion = await groq_service.get_farming_advice(weather, demand_score, trend)
    gemini_suggestion = await gemini_service.get_farming_advice(weather, demand_score, trend)

    return FarmingAdvice(
        **advice,
        ai_insight=ai_suggestion,
        gemini_insight=gemini_suggestion,
    )


@app.post("/chat")
async def chat_with_ai(request: Request):
    """Interactive agricultural advisor chat endpoint."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    user_message = str(body.get("message", "")).strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message is required")

    context = {
        "crop": body.get("crop"),
        "location": body.get("location"),
    }
    response_text = await groq_service.chat(user_message, context=context)
    return {"response": response_text}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
