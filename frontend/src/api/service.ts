/// <reference types="vite/client" />
import axios from 'axios';
import type {
  ArbitrageData,
  MarketPriceResult,
  PredictionResult,
  ProvenanceFields,
  WeatherHistoryResponse,
  WeatherResult,
} from '../utils/provenance';
import type { UploadPreviewResult } from '../types/admin';
import { resolveApiConfig } from '../utils/apiConfig';

const resolvedApiConfig = resolveApiConfig({
  viteApiUrl: import.meta.env.VITE_API_URL as string | undefined,
  isProd: Boolean(import.meta.env.PROD),
  allowSameOriginProxy: import.meta.env.VITE_ALLOW_SAME_ORIGIN_PROXY === 'true',
  devFallbackUrl: import.meta.env.PROD ? undefined : 'http://localhost:8000',
});

export const API_BASE_URL = resolvedApiConfig.baseUrl;
export const API_CONFIG_ERROR = resolvedApiConfig.error;

if (API_CONFIG_ERROR) {
  console.error(API_CONFIG_ERROR);
}

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

api.interceptors.request.use((config) => {
  if (API_CONFIG_ERROR) {
    return Promise.reject(new Error(API_CONFIG_ERROR));
  }
  return config;
});

export interface ModelInfoResult extends ProvenanceFields {
  version: string;
  mae: number;
  rmse: number;
  r2: number;
  samples: number;
  last_updated: string;
  features: string[];
  training_source: string;
  is_synthetic: boolean;
}

export const getModelInfo = async (): Promise<ModelInfoResult> => {
  const response = await api.get('/model-info');
  return response.data;
};

export const getPrediction = async (data: {
  crop_name: string;
  rainfall: number;
  temperature: number;
  demand: number;
  region_id: number;
}): Promise<PredictionResult> => {
  const response = await api.post('/predict', data);
  return response.data;
};

export const getWeather = async (
  location: string,
  options?: {
    lat?: number | null;
    lng?: number | null;
    coordinateSource?: string | null;
    signal?: AbortSignal;
  }
): Promise<WeatherResult> => {
  const params: Record<string, any> = { location };
  if (
    typeof options?.lat === 'number' &&
    Number.isFinite(options.lat) &&
    typeof options?.lng === 'number' &&
    Number.isFinite(options.lng)
  ) {
    params.lat = options.lat;
    params.lng = options.lng;
    if (options.coordinateSource) params.coordinate_source = options.coordinateSource;
  }
  const response = await api.get('/weather', { params, signal: options?.signal });
  return response.data;
};

export const fetchWeatherHistory = async (
  marketId: string,
  options?: {
    dateFrom?: string;
    dateTo?: string;
    limit?: number;
    offset?: number;
    signal?: AbortSignal;
  }
): Promise<WeatherHistoryResponse> => {
  const params: Record<string, any> = { market_id: marketId };
  if (options?.dateFrom) params.date_from = options.dateFrom;
  if (options?.dateTo) params.date_to = options.dateTo;
  if (typeof options?.limit === 'number') params.limit = options.limit;
  if (typeof options?.offset === 'number') params.offset = options.offset;
  const response = await api.get('/weather/history', { params, signal: options?.signal });
  return response.data;
};

export const getMarketData = async (crop?: string) => {
  const url = crop ? `/market-data?crop=${encodeURIComponent(crop)}` : '/market-data';
  const response = await api.get(url);
  return response.data;
};

export const getSpecificMarketPrice = async (
  country: string,
  state: string,
  district: string,
  market: string,
  crop: string,
  options?: {
    canonical_market_id?: string | null;
    variety?: string | null;
    grade?: string | null;
    date_from?: string | null;
    date_to?: string | null;
    limit?: number;
    offset?: number;
    allow_state_aggregate?: boolean;
    allow_synthetic_fallback?: boolean;
  }
): Promise<MarketPriceResult> => {
  const response = await api.get('/market-price', {
    params: {
      country,
      state,
      district,
      market,
      crop,
      ...(options?.canonical_market_id ? { canonical_market_id: options.canonical_market_id } : {}),
      ...(options?.variety !== undefined && options?.variety !== null ? { variety: options.variety } : {}),
      ...(options?.grade !== undefined && options?.grade !== null ? { grade: options.grade } : {}),
      ...(options?.date_from ? { date_from: options.date_from } : {}),
      ...(options?.date_to ? { date_to: options.date_to } : {}),
      ...(options?.limit !== undefined ? { limit: options.limit } : {}),
      ...(options?.offset !== undefined ? { offset: options.offset } : {}),
      ...(options?.allow_state_aggregate !== undefined
        ? { allow_state_aggregate: options.allow_state_aggregate }
        : {}),
      ...(options?.allow_synthetic_fallback !== undefined
        ? { allow_synthetic_fallback: options.allow_synthetic_fallback }
        : {}),
    },
  });
  return response.data;
};

export interface VerifiedSeriesMatch {
  canonical_crop_id: string;
  display_crop: string;
  commodity?: string;
  country: string;
  state: string;
  district: string;
  market: string;
  canonical_market_id?: string | null;
  variety: string;
  grade: string;
  observation_count: number;
  distinct_dates: number;
  earliest_date: string;
  latest_date: string;
  lat?: number | null;
  lng?: number | null;
}

export interface VerifiedCropSummaryItem {
  canonical_crop_id: string;
  display_crop: string;
  total_observations: number;
  best_series: Omit<VerifiedSeriesMatch, 'canonical_crop_id' | 'display_crop' | 'commodity'>;
}

export const fetchRecommendedSeries = async (
  crop?: string,
  limit: number = 8,
  signal?: AbortSignal
): Promise<{
  verified_crop_count?: number;
  verified_crops?: VerifiedCropSummaryItem[];
  benchmark_crop_ids?: string[];
  query_crop?: string;
  canonical_crop_id?: string | null;
  display_crop?: string;
  has_verified_data?: boolean;
  has_international_benchmarks?: boolean;
  matches?: VerifiedSeriesMatch[];
}> => {
  const params: Record<string, any> = { limit };
  if (crop && crop.trim()) params.crop = crop.trim();
  const response = await api.get('/market/recommended-series', { params, signal });
  return response.data;
};

export interface InternationalBenchmarkItem {
  id: number;
  source_id: string;
  series_code: string;
  original_product_name: string;
  canonical_crop_id: string | null;
  mapping_status: string;
  country_code: string;
  market_name: string;
  observation_start_date: string;
  observation_end_date: string;
  reference_period: string;
  price_value: number;
  currency: string;
  measurement_unit: string;
  price_stage: string;
  benchmark_type: string;
  source_url: string;
}

export const fetchInternationalBenchmarks = async (
  cropId: string,
  limit: number = 40,
  signal?: AbortSignal,
  sourceId?: string
): Promise<{ total: number; items: InternationalBenchmarkItem[] }> => {
  const response = await api.get('/external/benchmarks', {
    params: { crop_id: cropId, limit, ...(sourceId ? { source_id: sourceId } : {}) },
    signal,
  });
  return response.data;
};

export const getAdvice = async (
  location: string,
  demand: number | null | undefined,
  trend: string,
  signal?: AbortSignal,
  crop?: string
) => {
  const params: Record<string, any> = { location, trend };
  if (typeof demand === 'number' && Number.isFinite(demand)) {
    params.demand_score = demand;
  }
  if (crop && crop.trim()) {
    params.crop = crop.trim();
  }
  const response = await api.get('/advice', {
    params,
    signal,
  });
  return response.data;
};

export const previewUploadDataset = async (
  file: File,
  adminApiKey?: string,
  signal?: AbortSignal
): Promise<UploadPreviewResult> => {
  const formData = new FormData();
  formData.append('file', file);
  const headers: Record<string, string> = {
    'Content-Type': 'multipart/form-data',
  };
  if (adminApiKey && adminApiKey.trim()) {
    headers['X-Admin-API-Key'] = adminApiKey.trim();
  }
  const response = await api.post<UploadPreviewResult>('/upload/preview', formData, {
    headers,
    timeout: 30000,
    signal,
  });
  return response.data;
};

export const uploadDataset = async (
  file: File,
  adminApiKey?: string,
  expectedCsvSha256?: string
) => {
  const formData = new FormData();
  formData.append('file', file);
  const headers: Record<string, string> = {
    'Content-Type': 'multipart/form-data',
  };
  if (adminApiKey && adminApiKey.trim()) {
    headers['X-Admin-API-Key'] = adminApiKey.trim();
  }
  const params: Record<string, string> = {};
  if (expectedCsvSha256 && expectedCsvSha256.trim()) {
    params.expected_csv_sha256 = expectedCsvSha256.trim();
  }
  const response = await api.post('/upload', formData, {
    headers,
    params: Object.keys(params).length > 0 ? params : undefined,
    timeout: 60000,
  });
  return response.data;
};

export const sendChatMessage = async (
  message: string,
  context?: { crop?: string; location?: string }
) => {
  const response = await api.post('/chat', {
    message,
    crop: context?.crop,
    location: context?.location,
  });
  return response.data;
};

export const detectCropDisease = async (file: File) => {
  const formData = new FormData();
  formData.append('file', file);
  const response = await api.post('/api/ai/detect-disease', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
    timeout: 30000,
  });
  return response.data;
};

export const getMarketArbitrage = async (crop: string): Promise<ArbitrageData> => {
  const response = await api.get('/api/ai/market-arbitrage', {
    params: { crop },
  });
  return response.data;
};

export const getSampleCsvUrl = () => `${API_BASE_URL}/sample-csv`;

export default api;
