"""Pydantic schemas for P1.1 real cross-mandi market intelligence and price spread comparisons."""

from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


ComparisonStatus = Literal["AVAILABLE", "INSUFFICIENT_DATA", "NO_MATCH"]
ConfidenceLevel = Literal["HIGH", "MODERATE", "LOW", "INSUFFICIENT_DATA"]
FreshnessStatus = Literal["FRESH", "RECENT", "STALE"]
GeographicConfidence = Literal["VERIFIED_BOTH", "VERIFIED_ONE", "UNVERIFIED_COORDINATES"]


class ComparableCommodityItem(BaseModel):
    canonical_crop_id: str
    display_name: str
    category: str
    observation_count: int
    distinct_markets: int
    distinct_states: int
    variety_grade_count: int
    earliest_date: str
    latest_date: str


class ComparableCommodityListResponse(BaseModel):
    total: int
    dataset_earliest_date: Optional[str] = None
    dataset_latest_date: Optional[str] = None
    coverage_scope: str
    items: List[ComparableCommodityItem] = Field(default_factory=list)


class ComparableVarietyGroup(BaseModel):
    variety: str
    grade: str
    price_unit: str
    observation_count: int
    market_count: int
    earliest_date: str
    latest_date: str
    is_selected: bool = False


class ComparableMarketEntry(BaseModel):
    market_key: str
    canonical_market_id: Optional[str] = None
    market_name: str
    state: str
    district: str
    variety: str
    grade: str
    price_unit: str
    source_price_unit: str
    currency: str = "INR"
    latest_arrival_date: str
    earliest_arrival_date: str
    observation_count: int
    latest_modal_price: float
    latest_min_price: float
    latest_max_price: float
    period_mean_modal_price: float
    period_median_modal_price: float
    period_min_modal_price: float
    period_max_modal_price: float
    volatility_pct: Optional[float] = None
    freshness_days: int
    freshness_status: FreshnessStatus
    date_gap_vs_anchor_days: int
    coordinates_verified: bool
    lat: Optional[float] = None
    lng: Optional[float] = None
    coordinate_granularity: str = "none"
    source_dataset_id: str
    source_name: str
    verification_status: str


class MarketSpreadSummary(BaseModel):
    comparable_market_count: int
    total_observations: int
    highest_price: float
    highest_market_name: str
    highest_market_state: str
    highest_arrival_date: str
    lowest_price: float
    lowest_market_name: str
    lowest_market_state: str
    lowest_arrival_date: str
    mean_price: float
    median_price: float
    absolute_spread: float
    percentage_spread: float
    price_unit: str = "INR/quintal"
    currency: str = "INR"
    anchor_latest_date: str
    date_spread_days: int
    date_alignment_disclosed: bool = True


class MarketOpportunityCandidate(BaseModel):
    commodity: str
    canonical_crop_id: Optional[str] = None
    variety: str
    grade: str
    origin_market_name: str
    origin_state: str
    origin_district: str
    origin_market_id: Optional[str] = None
    origin_date: str
    origin_modal_price: float
    origin_obs_count: int
    origin_coords_verified: bool
    destination_market_name: str
    destination_state: str
    destination_district: str
    destination_market_id: Optional[str] = None
    destination_date: str
    destination_modal_price: float
    destination_obs_count: int
    destination_coords_verified: bool
    price_unit: str = "INR/quintal"
    currency: str = "INR"
    observed_price_difference: float
    percentage_difference: float
    observation_date_gap_days: int
    freshness_days: int
    freshness_status: FreshnessStatus
    geographic_confidence: GeographicConfidence
    distance_km: Optional[float] = None
    opportunity_label: str = "Potential price opportunity"
    profit_disclaimer: str = (
        "Observed price difference only — not net profit. Further cost verification required "
        "(transport, mandi commission, loading, grading, and spoilage are not modeled in P1.1)."
    )
    exclusions: List[str] = Field(default_factory=list)


class MarketTrendPoint(BaseModel):
    arrival_date: str
    modal_price: float
    min_price: float
    max_price: float
    price_unit: str = "INR/quintal"


class MarketTrendSeries(BaseModel):
    market_key: str
    market_name: str
    state: str
    district: str
    variety: str
    grade: str
    observation_count: int
    points: List[MarketTrendPoint] = Field(default_factory=list)


class MarketComparisonProvenance(BaseModel):
    source_datasets: List[str] = Field(default_factory=list)
    source_names: List[str] = Field(default_factory=list)
    data_classification: str = "HISTORICAL_OBSERVATION"
    is_synthetic: bool = False
    coverage_scope: str = "India-focused AGMARKNET wholesale market observations (not globally complete)"
    commodity_matching_rule: str
    unit_normalization_rule: str
    disclaimer: str


class CrossMandiComparisonQuery(BaseModel):
    crop: str
    resolved_crop_id: Optional[str] = None
    display_crop: str
    variety: Optional[str] = None
    grade: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    market: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    freshness_days: int
    max_pair_date_gap_days: int
    matched_unit: str = "INR/quintal"


class CrossMandiComparisonResponse(BaseModel):
    status: ComparisonStatus
    status_reason: str
    query_context: CrossMandiComparisonQuery
    dataset_earliest_date: Optional[str] = None
    dataset_latest_date: Optional[str] = None
    available_variety_groups: List[ComparableVarietyGroup] = Field(default_factory=list)
    comparison_confidence: ConfidenceLevel
    confidence_reasons: List[str] = Field(default_factory=list)
    spread_summary: Optional[MarketSpreadSummary] = None
    markets: List[ComparableMarketEntry] = Field(default_factory=list)
    opportunities: List[MarketOpportunityCandidate] = Field(default_factory=list)
    historical_trends: List[MarketTrendSeries] = Field(default_factory=list)
    exclusions: List[str] = Field(default_factory=list)
    provenance: MarketComparisonProvenance


class MarketTrendsResponse(BaseModel):
    status: ComparisonStatus
    status_reason: str
    crop: str
    resolved_crop_id: Optional[str] = None
    variety: str
    grade: str
    price_unit: str = "INR/quintal"
    series: List[MarketTrendSeries] = Field(default_factory=list)
    provenance: MarketComparisonProvenance
