"""Pydantic schemas for Phase 3E.6 Provenance-Aware Statistical Baseline Forecasting API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DateRangeSummary(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class SourceProvenanceInfo(BaseModel):
    data_classification: str = "HISTORICAL_OBSERVATION"
    provenance_type: str = "REAL_VERIFIED_AGMARKNET_STATISTICAL_BASELINE"
    is_synthetic: bool = False
    is_production_ml_model: bool = False
    quarantined_ml_model_used: bool = False
    source_dataset_ids: List[str] = Field(default_factory=list)
    source_names: List[str] = Field(default_factory=list)
    verification_status: str = "verified_official"
    note: str = (
        "Forecast derived exclusively from verified historical AGMARKNET market observations "
        "using strictly past-only walk-forward statistical baseline selection."
    )


class StatisticalHorizonForecast(BaseModel):
    status: str
    ineligibility_reason: Optional[str] = None
    canonical_crop_id: str
    crop_name: str
    market_id: str
    market_name: str
    state: Optional[str] = None
    district: Optional[str] = None
    variety: str
    grade: str
    horizon_steps: int
    horizon_definition: str
    forecast_origin_date: Optional[str] = None
    latest_observation_date: Optional[str] = None
    latest_observed_modal_price: Optional[float] = None
    forecast_value: Optional[float] = None
    currency: str = "INR"
    price_unit: Optional[str] = None
    selected_method: Optional[str] = None
    selection_status: str
    validation_origin_count: int = 0
    naive_last_validation_mae: Optional[float] = None
    rolling_mean_3_validation_mae: Optional[float] = None
    validation_date_range: Optional[DateRangeSummary] = None
    prediction_interval_status: str = "UNAVAILABLE_INSUFFICIENT_ERRORS"
    prediction_interval_lower: Optional[float] = None
    prediction_interval_upper: Optional[float] = None
    interval_method: Optional[str] = None
    interval_error_sample_count: int = 0
    interval_calibration_date_range: Optional[DateRangeSummary] = None
    historical_observation_count: int = 0
    maximum_historical_step_gap_days: Optional[int] = None
    tail_step_gaps_days: List[int] = Field(default_factory=list)
    estimated_target_calendar_days_median: Optional[float] = None
    calendar_estimate_disclaimer: Optional[str] = None
    source_provenance: SourceProvenanceInfo
    generated_at: str


class StatisticalMultiHorizonResponse(BaseModel):
    canonical_crop_id: str
    crop_name: str
    market_id: str
    market_name: str
    variety: str
    grade: str
    requested_horizons: List[int]
    forecasts: Dict[str, StatisticalHorizonForecast]
    source_provenance: SourceProvenanceInfo
    generated_at: str


class StatisticalSeriesSummary(BaseModel):
    series_id: str
    canonical_crop_id: str
    crop_name: str
    market_id: str
    market_name: str
    state: Optional[str] = None
    district: Optional[str] = None
    variety: str
    grade: str
    valid_observation_count: int
    first_observation_date: Optional[str] = None
    last_observation_date: Optional[str] = None
    price_unit: Optional[str] = None
    maximum_historical_step_gap_days: Optional[int] = None
    overall_eligible: bool
    horizon_statuses: Dict[str, str]
    horizon_selected_methods: Dict[str, Optional[str]]


class StatisticalSeriesListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[StatisticalSeriesSummary]
    source_provenance: SourceProvenanceInfo


class StatisticalCoverageResponse(BaseModel):
    total_verified_linked_observations: int
    total_verified_linked_series: int
    series_meeting_min_50_observations: int
    series_below_min_50_observations: int
    horizon_status_breakdown: Dict[str, Dict[str, int]]
    source_dataset_ids: List[str]
    earliest_observation_date: Optional[str] = None
    latest_observation_date: Optional[str] = None
    forecast_availability_note: str
    source_provenance: SourceProvenanceInfo
    generated_at: str
