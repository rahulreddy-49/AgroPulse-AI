export type ForecastHorizon = 1 | 3 | 7;

export type ForecastEligibilityStatus =
  | 'FORECAST_AVAILABLE'
  | 'INSUFFICIENT_DATA'
  | 'INSUFFICIENT_VALIDATION_EVIDENCE'
  | 'INSUFFICIENT_HISTORY_FOR_HORIZON'
  | 'GAP_EXCLUSION'
  | 'NO_VALID_OBSERVATIONS'
  | 'SERIES_NOT_FOUND';

export type StatisticalMethodName = 'naive_last' | 'rolling_mean_3';

export type PredictionIntervalStatus =
  | 'AVAILABLE_EMPIRICAL_QUANTILE'
  | 'UNAVAILABLE_INSUFFICIENT_ERRORS';

export interface DateRangeSummary {
  start_date: string | null;
  end_date: string | null;
}

export interface SourceProvenanceInfo {
  data_classification: string;
  provenance_type: string;
  is_synthetic: boolean;
  is_production_ml_model: boolean;
  quarantined_ml_model_used: boolean;
  source_dataset_ids: string[];
  source_names: string[];
  verification_status: string;
  note: string;
}

export interface StatisticalHorizonForecast {
  status: ForecastEligibilityStatus;
  ineligibility_reason: string | null;
  canonical_crop_id: string;
  crop_name: string;
  market_id: string;
  market_name: string;
  state: string | null;
  district: string | null;
  variety: string;
  grade: string;
  horizon_steps: ForecastHorizon;
  horizon_definition: string;
  forecast_origin_date: string | null;
  latest_observation_date: string | null;
  latest_observed_modal_price: number | null;
  forecast_value: number | null;
  currency: string;
  price_unit: string | null;
  selected_method: StatisticalMethodName | null;
  selection_status: string;
  validation_origin_count: number;
  naive_last_validation_mae: number | null;
  rolling_mean_3_validation_mae: number | null;
  validation_date_range: DateRangeSummary | null;
  prediction_interval_status: PredictionIntervalStatus;
  prediction_interval_lower: number | null;
  prediction_interval_upper: number | null;
  interval_method: string | null;
  interval_error_sample_count: number;
  interval_calibration_date_range: DateRangeSummary | null;
  historical_observation_count: number;
  maximum_historical_step_gap_days: number | null;
  tail_step_gaps_days: number[];
  estimated_target_calendar_days_median: number | null;
  calendar_estimate_disclaimer: string | null;
  source_provenance: SourceProvenanceInfo;
  generated_at: string;
}

export interface StatisticalMultiHorizonResponse {
  canonical_crop_id: string;
  crop_name: string;
  market_id: string;
  market_name: string;
  variety: string;
  grade: string;
  requested_horizons: ForecastHorizon[];
  forecasts: Record<string, StatisticalHorizonForecast>;
  source_provenance: SourceProvenanceInfo;
  generated_at: string;
}

export interface StatisticalSeriesSummary {
  series_id: string;
  canonical_crop_id: string;
  crop_name: string;
  market_id: string;
  market_name: string;
  state: string | null;
  district: string | null;
  variety: string;
  grade: string;
  valid_observation_count: number;
  first_observation_date: string | null;
  last_observation_date: string | null;
  price_unit: string | null;
  maximum_historical_step_gap_days: number | null;
  overall_eligible: boolean;
  horizon_statuses: Record<string, ForecastEligibilityStatus>;
  horizon_selected_methods: Record<string, StatisticalMethodName | null>;
}

export interface StatisticalSeriesListResponse {
  total: number;
  limit: number;
  offset: number;
  items: StatisticalSeriesSummary[];
  source_provenance: SourceProvenanceInfo;
}

export interface StatisticalCoverageResponse {
  total_verified_linked_observations: number;
  total_verified_linked_series: number;
  series_meeting_min_50_observations: number;
  series_below_min_50_observations: number;
  horizon_status_breakdown: Record<string, Record<string, number>>;
  source_dataset_ids: string[];
  earliest_observation_date: string | null;
  latest_observation_date: string | null;
  forecast_availability_note: string;
  source_provenance: SourceProvenanceInfo;
  generated_at: string;
}

export interface VerifiedSeriesObservation {
  id: number;
  arrival_date: string;
  state: string | null;
  district: string | null;
  market: string;
  commodity: string;
  variety: string;
  grade: string;
  canonical_crop_id: string | null;
  canonical_market_id: string | null;
  min_price: number | null;
  max_price: number | null;
  modal_price: number;
  price_unit: string | null;
  source_dataset_id: string | null;
  source_name: string | null;
  verification_status: string;
  data_classification: string | null;
  is_synthetic: boolean;
}

export interface VerifiedObservationsResult {
  observations: VerifiedSeriesObservation[];
  totalMatching: number;
  pagesFetched: number;
  duplicateCount: number;
  isComplete: boolean;
  truncationReason: string | null;
}
