from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Union
from datetime import datetime


class DataClassification(str, Enum):
    LIVE_MARKET_PRICE = "LIVE_MARKET_PRICE"
    HISTORICAL_OBSERVATION = "HISTORICAL_OBSERVATION"
    MODEL_PREDICTION = "MODEL_PREDICTION"
    ESTIMATED_VALUE = "ESTIMATED_VALUE"
    SYNTHETIC_DEMO_DATA = "SYNTHETIC_DEMO_DATA"


SYNTHETIC_MARKET_DISCLAIMER = (
    "Synthetic Demo Data — Not Real Market Prices. Generated mathematically around reference benchmarks."
)
SYNTHETIC_ARBITRAGE_DISCLAIMER = (
    "Synthetic Demo Data — Not Real Market Prices. Calculated from static hub multipliers and simulated freight rates."
)
SYNTHETIC_WEATHER_DISCLAIMER = (
    "Weather Fallback — Estimated Demo Data. Live external weather data could not be retrieved."
)
LIVE_WEATHER_DISCLAIMER = (
    "Live External Weather Data fetched from Open-Meteo external API."
)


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
    data_classification: DataClassification = DataClassification.MODEL_PREDICTION
    provenance_status: str = "synthetic"
    is_verified_real_data: bool = False
    source_name: str = "AgroPulse RandomForest (Synthetic Baseline)"
    as_of_date: Optional[str] = None
    model_updated_at: Optional[str] = None
    is_synthetic: bool = True
    disclaimer: Optional[str] = (
        "ML Prediction — Trained on Synthetic Data. Forecast is illustrative and not a live mandi price."
    )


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
    data_classification: Optional[DataClassification] = DataClassification.SYNTHETIC_DEMO_DATA
    source_name: str = "AgroPulse Weather Fallback Simulator"
    as_of_date: Optional[str] = None
    is_synthetic: bool = True
    disclaimer: Optional[str] = SYNTHETIC_WEATHER_DISCLAIMER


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
    monthly_prices: List[Dict[str, Union[str, float, int]]]
    daily_series: List[Dict[str, Union[str, float, int, None]]] = Field(default_factory=list)
    monthly_aggregation_method: Optional[str] = None
    data_classification: DataClassification = DataClassification.SYNTHETIC_DEMO_DATA
    provenance_status: str = "synthetic"
    is_verified_real_data: bool = False
    price_unit: str = "INR/quintal"
    canonical_crop_id: Optional[str] = None
    canonical_market_id: Optional[str] = None
    selected_variety: Optional[str] = None
    selected_grade: Optional[str] = None
    series_disambiguation_required: Optional[bool] = None
    available_series: List[Dict[str, Union[str, int, None]]] = Field(default_factory=list)
    source_name: str = "AgroPulse Formulaic Market Simulator"
    as_of_date: Optional[str] = None
    earliest_date: Optional[str] = None
    latest_date: Optional[str] = None
    is_synthetic: bool = True
    disclaimer: Optional[str] = SYNTHETIC_MARKET_DISCLAIMER
    exact_mandi_available: Optional[bool] = None
    is_state_aggregate: Optional[bool] = None
    state_aggregate_available: Optional[bool] = None
    observation_count: Optional[int] = None
    total_observations: Optional[int] = None
    returned_observations: Optional[int] = None
    limit: Optional[int] = None
    offset: Optional[int] = None
    has_more: Optional[bool] = None
    distinct_dates_count: Optional[int] = None
    distinct_months_count: Optional[int] = None
    demand_available: Optional[bool] = None
    volatility_available: Optional[bool] = None


class MarketData(BaseModel):
    avg_price_inr: float
    highest_price_inr: float
    lowest_price_inr: float
    volatility_index: float
    demand_score: float
    monthly_trend: List[HistoricalPrice]
    timestamp: datetime = Field(default_factory=datetime.now)
    data_classification: DataClassification = DataClassification.SYNTHETIC_DEMO_DATA
    provenance_status: str = "synthetic"
    is_verified_real_data: bool = False
    price_unit: str = "INR/quintal"
    canonical_crop_id: Optional[str] = None
    canonical_market_id: Optional[str] = None
    source_name: str = "AgroPulse Formulaic Market Simulator"
    as_of_date: Optional[str] = None
    is_synthetic: bool = True
    disclaimer: Optional[str] = SYNTHETIC_MARKET_DISCLAIMER
    exact_mandi_available: Optional[bool] = None
    is_state_aggregate: Optional[bool] = None
    state_aggregate_available: Optional[bool] = None
    observation_count: Optional[int] = None
    distinct_months_count: Optional[int] = None
    demand_available: Optional[bool] = None
    volatility_available: Optional[bool] = None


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
    provenance_status: str = "user_uploaded_unverified"
    is_verified_real_data: bool = False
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
    data_classification: DataClassification = DataClassification.MODEL_PREDICTION
    provenance_status: str = "synthetic"
    is_verified_real_data: bool = False
    source_name: str = "AgroPulse RandomForest (Synthetic Baseline)"
    as_of_date: Optional[str] = None
    model_updated_at: Optional[str] = None
    disclaimer: Optional[str] = (
        "ML Prediction — Trained on Synthetic Data. Model metrics reflect synthetic baseline fit, not real-world market accuracy."
    )
