from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Union
from datetime import datetime


class PredictionInput(BaseModel):
    crop_name: str = Field(..., min_length=2, max_length=60, examples=["Wheat"])
    rainfall: float = Field(..., ge=0, le=5000, description="Annual rainfall in mm")
    temperature: float = Field(..., ge=-10, le=60, description="Temperature in Celsius")
    demand: float = Field(..., ge=0, le=10, description="Market demand index 0-10")
    region_id: int = Field(0, ge=0, le=100)


class PredictionOutput(BaseModel):
    predicted_price_inr: float = Field(..., description="Predicted price in Indian Rupees per quintal")
    trend: str = Field(..., pattern="^(Rising|Falling|Stable)$")
    confidence_score: float = Field(..., ge=0, le=1)
    model_version: str
    crop_name: str
    feature_importance: Dict[str, float]
    price_range_min: float = 0.0
    price_range_max: float = 0.0
    recommendation: str = ""
    training_source: str = "synthetic_baseline"
    is_synthetic: bool = True


class WeatherData(BaseModel):
    location: str
    temperature: float
    humidity: int
    wind_speed: float
    rainfall_forecast: float
    condition: str
    condition_icon: str
    uv_index: int
    risk_level: str
    sunrise: str
    sunset: str
    last_updated: str
    source: str = "live"


class HistoricalPrice(BaseModel):
    month: str
    price_inr: float


class MarketPriceResponse(BaseModel):
    crop: str
    market: str
    price_per_quintal: float
    highest_price_inr: float
    lowest_price_inr: float
    volatility: float
    demand_index: float
    trend: str
    monthly_prices: List[Dict[str, Union[str, float]]]


class MarketData(BaseModel):
    avg_price_inr: float
    highest_price_inr: float
    lowest_price_inr: float
    volatility_index: float
    demand_score: float
    monthly_trend: List[HistoricalPrice]
    timestamp: datetime = Field(default_factory=datetime.now)


class FarmingAdvice(BaseModel):
    advice: str
    risk_indicator: str
    best_crop: str
    profit_estimation: str
    predicted_trend: str
    ai_insight: Optional[str] = None
    gemini_insight: Optional[str] = None


class UploadResponse(BaseModel):
    message: str
    status: str
    accuracy_metrics: Dict[str, float]
    model_version: str
    training_source: str = "uploaded_csv"
    training_timestamp: datetime = Field(default_factory=datetime.now)


class ModelInfoResponse(BaseModel):
    version: str
    mae: float
    rmse: float
    r2: float
    samples: int
    last_updated: str
    features: List[str]
    training_source: str = "synthetic_baseline"
    is_synthetic: bool = True
