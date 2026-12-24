export type DataClassification =
  | 'LIVE_MARKET_PRICE'
  | 'HISTORICAL_OBSERVATION'
  | 'MODEL_PREDICTION'
  | 'ESTIMATED_VALUE'
  | 'SYNTHETIC_DEMO_DATA';

export interface ProvenanceFields {
  data_classification?: DataClassification | null;
  provenance_status?: string | null;
  is_verified_real_data?: boolean;
  source_name?: string | null;
  as_of_date?: string | null;
  model_updated_at?: string | null;
  is_synthetic?: boolean;
  disclaimer?: string | null;
}

export interface PredictionResult extends ProvenanceFields {
  predicted_price_inr: number;
  trend: 'Rising' | 'Falling' | 'Stable';
  confidence_score: number;
  model_version: string;
  crop_name: string;
  feature_importance: Record<string, number>;
  price_range_min?: number;
  price_range_max?: number;
  recommendation?: string;
  training_source?: string;
}

export interface DailyMarketPoint {
  arrival_date: string;
  min_price: number;
  modal_price: number;
  max_price: number;
  price_unit: string;
  market: string;
  variety: string;
  grade: string;
  source_dataset_id: string;
  source_name: string;
  data_classification: DataClassification | string;
  observation_count: number;
}

export interface MonthlyMarketPoint {
  month: string;
  price_inr: number;
  observation_count?: number;
  distinct_dates?: number;
  min_price?: number;
  max_price?: number;
  earliest_date?: string;
  latest_date?: string;
}

export interface SeriesVariantOption {
  variety: string;
  grade: string;
  observation_count: number;
  date_count: number;
  earliest_date: string;
  latest_date: string;
}

export interface MarketPriceResult extends ProvenanceFields {
  crop: string;
  market: string;
  price_per_quintal: number;
  highest_price_inr: number;
  lowest_price_inr: number;
  volatility: number;
  demand_index: number;
  trend: string;
  monthly_prices: MonthlyMarketPoint[];
  daily_series?: DailyMarketPoint[];
  monthly_aggregation_method?: string | null;
  selected_variety?: string | null;
  selected_grade?: string | null;
  series_disambiguation_required?: boolean | null;
  available_series?: SeriesVariantOption[];
  earliest_date?: string | null;
  latest_date?: string | null;
  exact_mandi_available?: boolean | null;
  is_state_aggregate?: boolean | null;
  state_aggregate_available?: boolean | null;
  observation_count?: number | null;
  total_observations?: number | null;
  returned_observations?: number | null;
  limit?: number | null;
  offset?: number | null;
  has_more?: boolean | null;
  distinct_dates_count?: number | null;
  distinct_months_count?: number | null;
  demand_available?: boolean | null;
  volatility_available?: boolean | null;
  canonical_crop_id?: string | null;
  canonical_market_id?: string | null;
}

export interface ArbitrageOpportunity {
  buy_market: string;
  buy_price: number;
  sell_market: string;
  sell_price: number;
  gross_margin: number;
  estimated_transport: number;
  net_profit: number;
  roi_percent: number;
  distance_km: number;
}

export interface ArbitrageData extends ProvenanceFields {
  crop: string;
  buy_market: string;
  buy_price: number;
  sell_market: string;
  sell_price: number;
  profit_margin: number;
  estimated_transport: number;
  net_profit: number;
  roi_percent: number;
  distance_km: number;
  opportunities: ArbitrageOpportunity[];
}

export interface ForecastDailyPoint {
  date: string;
  temp_max_c?: number | null;
  temp_min_c?: number | null;
  precipitation_mm?: number | null;
  weather_code?: number | null;
  condition: string;
  uv_index_max?: number | null;
}

export interface WeatherHistoryPoint {
  date: string;
  temp_avg_c?: number | null;
  temp_max_c?: number | null;
  temp_min_c?: number | null;
  rainfall_mm?: number | null;
  humidity_pct?: number | null;
  wind_ms?: number | null;
  root_wetness?: number | null;
}

export interface WeatherHistoryResponse {
  canonical_market_id: string;
  market_name?: string | null;
  admin_level_1?: string | null;
  admin_level_2?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  coordinate_source?: string | null;
  coordinate_disclosure?: string | null;
  source_id: string;
  source_name: string;
  source_type: string;
  is_direct_station_measurement: boolean;
  observation_count: number;
  returned_dates: number;
  date_range: { start?: string | null; end?: string | null };
  pagination: {
    limit: number;
    offset: number;
    total_dates: number;
    returned_dates: number;
    has_more: boolean;
  };
  units: Record<string, string>;
  daily_series: WeatherHistoryPoint[];
  empty_reason?: string | null;
  disclaimer: string;
}

export interface WeatherResult extends ProvenanceFields {
  location: string;
  temperature: number;
  humidity: number;
  wind_speed: number;
  rainfall_forecast: number;
  condition: string;
  condition_icon: string;
  uv_index: number;
  risk_level: string;
  sunrise: string;
  sunset: string;
  last_updated: string;
  source?: string;
  resolved_latitude?: number | null;
  resolved_longitude?: number | null;
  timezone?: string | null;
  coordinate_source?: string | null;
  forecast_status?: string;
  forecast_error?: string | null;
  forecast_daily?: ForecastDailyPoint[];
  units?: Record<string, string>;
}

export interface ResolvedProvenance {
  classification: DataClassification | null;
  provenanceStatus: string;
  isVerifiedRealData: boolean;
  label: string;
  sourceName: string;
  asOfDate: string | null;
  modelUpdatedAt: string | null;
  isSynthetic: boolean;
  disclaimer: string;
}

export const LABELS = {
  SYNTHETIC_MARKET: 'Synthetic Demo Data — Not Real Market Prices',
  ML_SYNTHETIC: 'ML Prediction — Trained on Synthetic Data',
  ML_UPLOADED_CSV: 'ML Prediction — User-Uploaded CSV (Unverified)',
  ML_VERIFIED_REAL: 'ML Prediction — Verified Agricultural Dataset',
  WEATHER_LIVE: 'Live External Weather Data',
  WEATHER_FALLBACK: 'Weather Fallback — Estimated Demo Data',
} as const;

export function resolveMarketProvenance(
  payload?: ProvenanceFields | null,
  isDemo: boolean = false
): ResolvedProvenance {
  const classification = payload?.data_classification ?? null;
  // Explicit empty / no-observation response must stay distinct from both live data and synthetic demo data.
  if (!isDemo && payload?.provenance_status === 'no_verified_market_data' && payload?.is_synthetic === false) {
    return {
      classification: null,
      provenanceStatus: 'no_verified_market_data',
      isVerifiedRealData: false,
      label: 'No Verified Mandi Observations',
      sourceName: payload?.source_name || 'AGMARKNET Registry Check',
      asOfDate: null,
      modelUpdatedAt: null,
      isSynthetic: false,
      disclaimer:
        payload?.disclaimer || 'No verified official observations exist for the selected market and crop.',
    };
  }

  // Fail closed: missing provenance or is_synthetic !== false never resolves as live data.
  const isExplicitLive =
    !isDemo &&
    classification === 'LIVE_MARKET_PRICE' &&
    payload?.is_synthetic === false &&
    Boolean(payload?.source_name);

  if (isExplicitLive) {
    return {
      classification: 'LIVE_MARKET_PRICE',
      provenanceStatus: 'verified_real_data',
      isVerifiedRealData: true,
      label: 'Live Market Price',
      sourceName: payload?.source_name || 'Verified Market Feed',
      asOfDate: payload?.as_of_date ?? null,
      modelUpdatedAt: payload?.model_updated_at ?? null,
      isSynthetic: false,
      disclaimer: payload?.disclaimer || 'Verified live market price feed.',
    };
  }

  if (!isDemo && classification === 'HISTORICAL_OBSERVATION' && payload?.is_synthetic === false) {
    return {
      classification: 'HISTORICAL_OBSERVATION',
      provenanceStatus: payload?.provenance_status || 'verified_real_data',
      isVerifiedRealData: Boolean(payload?.is_verified_real_data),
      label: 'Historical Observation',
      sourceName: payload?.source_name || 'Historical Market Dataset',
      asOfDate: payload?.as_of_date ?? null,
      modelUpdatedAt: payload?.model_updated_at ?? null,
      isSynthetic: false,
      disclaimer: payload?.disclaimer || 'Historical observed mandi record.',
    };
  }

  if (!isDemo && classification === 'ESTIMATED_VALUE' && payload?.is_synthetic === false) {
    return {
      classification: 'ESTIMATED_VALUE',
      provenanceStatus: payload?.provenance_status || 'estimated',
      isVerifiedRealData: false,
      label: 'Estimated Value',
      sourceName: payload?.source_name || 'AgroPulse Estimation Engine',
      asOfDate: payload?.as_of_date ?? null,
      modelUpdatedAt: payload?.model_updated_at ?? null,
      isSynthetic: false,
      disclaimer: payload?.disclaimer || 'Estimated value derived from proxy inputs; not a live mandi quote.',
    };
  }

  return {
    classification: classification === 'MODEL_PREDICTION' ? 'MODEL_PREDICTION' : 'SYNTHETIC_DEMO_DATA',
    provenanceStatus: payload?.provenance_status || 'synthetic',
    isVerifiedRealData: false,
    label: LABELS.SYNTHETIC_MARKET,
    sourceName: payload?.source_name || 'AgroPulse Formulaic Market Simulator',
    asOfDate: payload?.as_of_date ?? null,
    modelUpdatedAt: payload?.model_updated_at ?? null,
    isSynthetic: true,
    disclaimer:
      payload?.disclaimer ||
      `${LABELS.SYNTHETIC_MARKET}. Values are formula-generated demo figures for simulation only.`,
  };
}

export function resolvePredictionProvenance(
  payload?: (ProvenanceFields & { training_source?: string }) | null,
  fallbackIsSynthetic: boolean = true,
  isDemo: boolean = false
): ResolvedProvenance {
  // Missing provenance info conservatively defaults to synthetic disclosure.
  const isSynthetic =
    isDemo ||
    (payload?.is_synthetic !== undefined
      ? payload.is_synthetic
      : payload?.training_source
      ? payload.training_source !== 'uploaded_csv'
      : fallbackIsSynthetic);

  // Uploaded CSV data is treated as unverified unless explicitly verified by provenance metadata.
  const isVerifiedRealData =
    !isDemo &&
    !isSynthetic &&
    payload?.is_verified_real_data === true &&
    payload?.provenance_status === 'verified_real_data';

  const provenanceStatus = isSynthetic
    ? 'synthetic'
    : isVerifiedRealData
    ? 'verified_real_data'
    : payload?.provenance_status || 'user_uploaded_unverified';

  const label = isSynthetic
    ? LABELS.ML_SYNTHETIC
    : isVerifiedRealData
    ? LABELS.ML_VERIFIED_REAL
    : LABELS.ML_UPLOADED_CSV;

  const sourceName =
    payload?.source_name ||
    (isSynthetic
      ? 'AgroPulse RandomForest (Synthetic Baseline)'
      : isVerifiedRealData
      ? 'AgroPulse RandomForest (Verified Real Dataset)'
      : 'AgroPulse RandomForest (User-Uploaded CSV — Unverified Provenance)');

  const disclaimer =
    payload?.disclaimer ||
    (isSynthetic
      ? `${LABELS.ML_SYNTHETIC}. Forecast is illustrative and not a live mandi quote.`
      : isVerifiedRealData
      ? 'ML prediction trained on verified historical data; forecast is still an estimate, not a live mandi quote.'
      : `${LABELS.ML_UPLOADED_CSV}. Dataset origin and observation dates are unverified; not verified real agricultural data.`);

  return {
    classification: 'MODEL_PREDICTION',
    provenanceStatus,
    isVerifiedRealData,
    label,
    sourceName,
    asOfDate: payload?.as_of_date ?? null,
    modelUpdatedAt: payload?.model_updated_at ?? null,
    isSynthetic,
    disclaimer,
  };
}

export function resolveWeatherProvenance(
  payload?: (ProvenanceFields & { source?: string }) | null,
  isDemo: boolean = false
): ResolvedProvenance & { isLiveExternal: boolean } {
  const isLiveExternal =
    !isDemo &&
    payload?.source === 'open-meteo-live' &&
    payload?.is_synthetic === false &&
    payload?.data_classification !== 'SYNTHETIC_DEMO_DATA';

  if (isLiveExternal) {
    return {
      classification: null,
      provenanceStatus: 'verified_external_weather',
      isVerifiedRealData: true,
      label: LABELS.WEATHER_LIVE,
      sourceName: payload?.source_name || 'Open-Meteo Geocoding & Forecast API',
      asOfDate: payload?.as_of_date ?? null,
      modelUpdatedAt: null,
      isSynthetic: false,
      isLiveExternal: true,
      disclaimer: payload?.disclaimer || 'Live External Weather Data retrieved from Open-Meteo.',
    };
  }

  return {
    classification: 'SYNTHETIC_DEMO_DATA',
    provenanceStatus: 'synthetic',
    isVerifiedRealData: false,
    label: LABELS.WEATHER_FALLBACK,
    sourceName: payload?.source_name || 'AgroPulse Weather Fallback Simulator',
    asOfDate: payload?.as_of_date ?? null,
    modelUpdatedAt: null,
    isSynthetic: true,
    isLiveExternal: false,
    disclaimer:
      payload?.disclaimer ||
      `${LABELS.WEATHER_FALLBACK}. Live external weather telemetry is unavailable or Demo Mode is active.`,
  };
}

