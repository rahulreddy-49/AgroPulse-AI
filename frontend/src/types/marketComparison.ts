export type ComparisonStatus = 'AVAILABLE' | 'INSUFFICIENT_DATA' | 'NO_MATCH';
export type ConfidenceLevel = 'HIGH' | 'MODERATE' | 'LOW' | 'INSUFFICIENT_DATA';
export type FreshnessStatus = 'FRESH' | 'RECENT' | 'STALE';
export type GeographicConfidence = 'VERIFIED_BOTH' | 'VERIFIED_ONE' | 'UNVERIFIED_COORDINATES';

export interface ComparableCommodityItem {
  canonical_crop_id: string;
  display_name: string;
  category: string;
  observation_count: number;
  distinct_markets: number;
  distinct_states: number;
  variety_grade_count: number;
  earliest_date: string;
  latest_date: string;
}

export interface ComparableCommodityListResponse {
  total: number;
  dataset_earliest_date: string | null;
  dataset_latest_date: string | null;
  coverage_scope: string;
  items: ComparableCommodityItem[];
}

export interface ComparableVarietyGroup {
  variety: string;
  grade: string;
  price_unit: string;
  observation_count: number;
  market_count: number;
  earliest_date: string;
  latest_date: string;
  is_selected: boolean;
}

export interface ComparableMarketEntry {
  market_key: string;
  canonical_market_id: string | null;
  market_name: string;
  state: string;
  district: string;
  variety: string;
  grade: string;
  price_unit: string;
  source_price_unit: string;
  currency: string;
  latest_arrival_date: string;
  earliest_arrival_date: string;
  observation_count: number;
  latest_modal_price: number;
  latest_min_price: number;
  latest_max_price: number;
  period_mean_modal_price: number;
  period_median_modal_price: number;
  period_min_modal_price: number;
  period_max_modal_price: number;
  volatility_pct: number | null;
  freshness_days: number;
  freshness_status: FreshnessStatus;
  date_gap_vs_anchor_days: number;
  coordinates_verified: boolean;
  lat: number | null;
  lng: number | null;
  coordinate_granularity: string;
  source_dataset_id: string;
  source_name: string;
  verification_status: string;
}

export interface MarketSpreadSummary {
  comparable_market_count: number;
  total_observations: number;
  highest_price: number;
  highest_market_name: string;
  highest_market_state: string;
  highest_arrival_date: string;
  lowest_price: number;
  lowest_market_name: string;
  lowest_market_state: string;
  lowest_arrival_date: string;
  mean_price: number;
  median_price: number;
  absolute_spread: number;
  percentage_spread: number;
  price_unit: string;
  currency: string;
  anchor_latest_date: string;
  date_spread_days: number;
  date_alignment_disclosed: boolean;
}

export interface MarketOpportunityCandidate {
  commodity: string;
  canonical_crop_id: string | null;
  variety: string;
  grade: string;
  origin_market_name: string;
  origin_state: string;
  origin_district: string;
  origin_market_id: string | null;
  origin_date: string;
  origin_modal_price: number;
  origin_obs_count: number;
  origin_coords_verified: boolean;
  destination_market_name: string;
  destination_state: string;
  destination_district: string;
  destination_market_id: string | null;
  destination_date: string;
  destination_modal_price: number;
  destination_obs_count: number;
  destination_coords_verified: boolean;
  price_unit: string;
  currency: string;
  observed_price_difference: number;
  percentage_difference: number;
  observation_date_gap_days: number;
  freshness_days: number;
  freshness_status: FreshnessStatus;
  geographic_confidence: GeographicConfidence;
  distance_km: number | null;
  opportunity_label: string;
  profit_disclaimer: string;
  exclusions: string[];
}

export interface MarketTrendPoint {
  arrival_date: string;
  modal_price: number;
  min_price: number;
  max_price: number;
  price_unit: string;
}

export interface MarketTrendSeries {
  market_key: string;
  market_name: string;
  state: string;
  district: string;
  variety: string;
  grade: string;
  observation_count: number;
  points: MarketTrendPoint[];
}

export interface MarketComparisonProvenance {
  source_datasets: string[];
  source_names: string[];
  data_classification: string;
  is_synthetic: boolean;
  coverage_scope: string;
  commodity_matching_rule: string;
  unit_normalization_rule: string;
  disclaimer: string;
}

export interface CrossMandiComparisonQuery {
  crop: string;
  resolved_crop_id: string | null;
  display_crop: string;
  variety: string | null;
  grade: string | null;
  state: string | null;
  district: string | null;
  market: string | null;
  date_from: string | null;
  date_to: string | null;
  freshness_days: number;
  max_pair_date_gap_days: number;
  matched_unit: string;
}

export interface CrossMandiComparisonResponse {
  status: ComparisonStatus;
  status_reason: string;
  query_context: CrossMandiComparisonQuery;
  dataset_earliest_date: string | null;
  dataset_latest_date: string | null;
  available_variety_groups: ComparableVarietyGroup[];
  comparison_confidence: ConfidenceLevel;
  confidence_reasons: string[];
  spread_summary: MarketSpreadSummary | null;
  markets: ComparableMarketEntry[];
  opportunities: MarketOpportunityCandidate[];
  historical_trends: MarketTrendSeries[];
  exclusions: string[];
  provenance: MarketComparisonProvenance;
}
