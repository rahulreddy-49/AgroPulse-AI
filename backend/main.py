import asyncio
from contextlib import asynccontextmanager
import hmac
import json
import os
import random
import tempfile
import time
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from loguru import logger
import numpy as np

from schemas.prediction import (
    DataClassification,
    FarmingAdvice,
    HistoricalPrice,
    MarketData,
    MarketPriceResponse,
    ModelInfoResponse,
    PredictionInput,
    PredictionOutput,
    SYNTHETIC_MARKET_DISCLAIMER,
    UploadResponse,
    WeatherData,
)
from services.ai_service import router as ai_router
from services.gemini_service import gemini_service
from services.groq_service import groq_service
from services.ml_service import TRAINING_SOURCE_SYNTHETIC, crop_model, get_crop_baseline
from services.weather_service import fetch_weather_data, get_farming_advice

DEFAULT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB
DEFAULT_DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
ALLOWED_CSV_CONTENT_TYPES = {
    "",
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "text/plain",
    "application/octet-stream",
}


def get_allowed_origins() -> list[str]:
    """
    Parse explicit CORS origins from ALLOWED_ORIGINS.
    Never returns wildcard '*'. In production, missing/empty ALLOWED_ORIGINS fails closed ([]).
    """
    env_mode = os.getenv("ENV", "development").strip().lower()
    raw = os.getenv("ALLOWED_ORIGINS", "").strip()

    parsed: list[str] = []
    if raw:
        if raw.startswith("["):
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    parsed = [str(item).strip().rstrip("/") for item in loaded if str(item).strip()]
            except json.JSONDecodeError:
                logger.warning("Invalid JSON in ALLOWED_ORIGINS; ignoring value.")
        else:
            parsed = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    filtered = [origin for origin in parsed if origin != "*" and origin.startswith(("http://", "https://"))]
    if any(origin == "*" for origin in parsed):
        logger.warning("Wildcard '*' origin is disallowed in ALLOWED_ORIGINS and has been stripped.")

    if filtered:
        return filtered

    if env_mode in {"production", "prod"}:
        logger.warning(
            "ENV=production with no valid ALLOWED_ORIGINS configured; cross-origin requests are blocked."
        )
        return []

    return list(DEFAULT_DEV_ORIGINS)


def get_max_upload_bytes() -> int:
    raw = os.getenv("MAX_UPLOAD_BYTES", "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return DEFAULT_MAX_UPLOAD_BYTES


async def require_admin_api_key(request: Request) -> None:
    """Enforce ADMIN_API_KEY authentication before accessing privileged endpoints."""
    configured_key = os.getenv("ADMIN_API_KEY", "").strip()
    if not configured_key:
        logger.warning("Blocked /upload request because ADMIN_API_KEY is not configured.")
        raise HTTPException(
            status_code=503,
            detail="Model retraining is disabled until ADMIN_API_KEY is configured on the server.",
        )

    provided_key = (request.headers.get("X-Admin-API-Key") or "").strip()
    if not provided_key:
        auth_header = (request.headers.get("Authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            provided_key = auth_header[7:].strip()

    if not provided_key:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: supply X-Admin-API-Key header.",
        )

    if not hmac.compare_digest(provided_key, configured_key):
        logger.warning("Rejected /upload request with invalid admin API key.")
        raise HTTPException(
            status_code=403,
            detail="Invalid admin API key.",
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing AgroPulse-AI Enterprise Services...")
    crop_model.load_all()
    logger.success(
        f"System Ready: ML Model v{crop_model.version} loaded "
        f"(source={crop_model.get_training_source()}, R2={crop_model.metadata.get('R2')})."
    )
    yield
    logger.info("Shutting down AgroPulse-AI Services...")


def create_app() -> FastAPI:
    application = FastAPI(
        title="AgroPulse-AI Enterprise API",
        version="2.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        start_time = time.perf_counter()
        response = await call_next(request)
        process_time = time.perf_counter() - start_time
        response.headers["X-Process-Time"] = f"{process_time:.4f}"
        return response

    allowed_origins = get_allowed_origins()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-API-Key"],
    )

    application.include_router(ai_router, prefix="/api/ai", tags=["AI Intelligence"])

    @application.get("/")
    def read_root():
        return {
            "status": "online",
            "version": crop_model.version,
            "training_source": crop_model.get_training_source(),
            "app": "AgroPulse AI Enterprise AgriTech Platform",
            "timestamp": time.time(),
        }

    @application.get("/health")
    def health_check():
        return {
            "status": "healthy",
            "model_loaded": crop_model.model is not None,
            "model_version": crop_model.version,
            "training_source": crop_model.get_training_source(),
            "r2_score": crop_model.metadata.get("R2", 0.0),
        }

    @application.get("/model-info", response_model=ModelInfoResponse)
    def get_model_info():
        meta = crop_model.metadata or {}
        source = crop_model.get_training_source()
        provenance = crop_model.get_provenance(for_model_info=True)
        return ModelInfoResponse(
            version=str(meta.get("version", crop_model.version)),
            mae=float(meta.get("MAE", 0.0)),
            rmse=float(meta.get("RMSE", 0.0)),
            r2=float(meta.get("R2", 0.0)),
            samples=int(meta.get("samples", 1200)),
            last_updated=str(meta.get("last_updated", "")),
            features=crop_model.features,
            training_source=source,
            is_synthetic=bool(provenance["is_synthetic"]),
            data_classification=DataClassification(provenance["data_classification"]),
            provenance_status=str(provenance["provenance_status"]),
            is_verified_real_data=bool(provenance["is_verified_real_data"]),
            source_name=str(provenance["source_name"]),
            as_of_date=provenance["as_of_date"] if isinstance(provenance["as_of_date"], str) else None,
            model_updated_at=(
                str(provenance["model_updated_at"]) if provenance["model_updated_at"] else None
            ),
            disclaimer=str(provenance["disclaimer"]),
        )

    @application.post("/predict", response_model=PredictionOutput)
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

    @application.get("/weather", response_model=WeatherData)
    async def get_weather(location: str = Query("Hyderabad", description="City or district name")):
        """Fetch 10-minute cached live weather intelligence."""
        try:
            data = await fetch_weather_data(location)
            return WeatherData(**data)
        except Exception as e:
            logger.error(f"Weather fetch failure for {location}: {e}")
            raise HTTPException(status_code=500, detail=f"Weather data unavailable for '{location}'")

    @application.get("/market-price", response_model=MarketPriceResponse)
    async def get_market_price(
        crop: str = Query("Rice", description="Crop name"),
        country: str = Query("India"),
        state: str = Query("Telangana"),
        district: str = Query("Hyderabad"),
        market: str = Query("Bowenpally Market"),
    ):
        """Fetch formulaic demo market benchmark and synthetic 12-month seasonal curve."""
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
                data_classification=DataClassification.SYNTHETIC_DEMO_DATA,
                source_name="AgroPulse Formulaic Market Simulator",
                as_of_date=None,
                is_synthetic=True,
                disclaimer=SYNTHETIC_MARKET_DISCLAIMER,
            )
        except Exception as e:
            logger.error(f"Market price calculation failure: {e}")
            raise HTTPException(status_code=500, detail="Market price calculation failed")

    @application.get("/market-data", response_model=MarketData)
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
            data_classification=DataClassification.SYNTHETIC_DEMO_DATA,
            source_name="AgroPulse Formulaic Market Simulator",
            as_of_date=None,
            is_synthetic=True,
            disclaimer=SYNTHETIC_MARKET_DISCLAIMER,
        )

    @application.get("/sample-csv", response_class=PlainTextResponse)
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

    @application.post(
        "/upload",
        response_model=UploadResponse,
        dependencies=[Depends(require_admin_api_key)],
    )
    async def upload_dataset(request: Request, file: UploadFile = File(...)):
        """Authenticated, size-bounded, serialized CSV retraining endpoint."""
        filename = os.path.basename(file.filename or "").strip()
        if not filename or not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=400, detail="Unsupported format — please upload a .csv file.")

        content_type = (file.content_type or "").split(";")[0].strip().lower()
        if content_type not in ALLOWED_CSV_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail="Unsupported content type — expected text/csv.")

        max_bytes = get_max_upload_bytes()
        content_length_hdr = request.headers.get("content-length")
        if content_length_hdr and content_length_hdr.isdigit() and int(content_length_hdr) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
            )

        tmp_path = None
        total_bytes = 0
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
                tmp_path = tmp_file.name
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                        )
                    if b"\x00" in chunk:
                        raise HTTPException(
                            status_code=422,
                            detail="Invalid binary content detected; expected a valid UTF-8 CSV file.",
                        )
                    tmp_file.write(chunk)

            if total_bytes == 0:
                raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")

            success, result = await asyncio.to_thread(crop_model.train_on_csv, tmp_path)
        finally:
            await file.close()
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

        if not success:
            raise HTTPException(status_code=422, detail=result)

        return UploadResponse(
            message=result,
            status="success",
            accuracy_metrics=crop_model.get_numeric_metrics(),
            model_version=crop_model.version,
            training_source=crop_model.get_training_source(),
        )

    @application.get("/advice", response_model=FarmingAdvice)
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

    @application.post("/chat")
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

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
