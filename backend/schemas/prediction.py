from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict

class PredictionInput(BaseModel):
    crop_name: str = Field(..., min_length=2, max_length=50)
    rainfall: float = Field(..., ge=0, le=10000, description="Annual rainfall in mm")
    temperature: float = Field(..., ge=-20, le=60, description="Temperature in Celsius")
    demand: float = Field(..., ge=1, le=10, description="Market demand index 1-10")
    region_id: int = Field(0, ge=0, le=100)

class PredictionOutput(BaseModel):
    predicted_price: float
    trend: str = Field(..., regex="^(Rising|Falling|Stable)$")
    confidence_score: float = Field(..., ge=0, le=1)
    model_version: str
    crop_name: str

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

class HistoricalPrice(BaseModel):
    month: str
    price: float

class MarketData(BaseModel):
    avg_price: float
    highest_price: float
    lowest_price: float
    volatility_index: float
    demand_index: float
    monthly_trend: List[HistoricalPrice]

class FarmingAdvice(BaseModel):
    advice: str
    risk_indicator: str
    best_crop: str
    profit_estimation: str

class UploadResponse(BaseModel):
    message: str
    status: str
    accuracy_metrics: Dict[str, float]
    model_version: str
