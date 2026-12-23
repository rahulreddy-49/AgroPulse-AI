/// <reference types="vite/client" />
import axios from 'axios';
import type {
  ArbitrageData,
  MarketPriceResult,
  PredictionResult,
  ProvenanceFields,
  WeatherResult,
} from '../utils/provenance';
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

export const getWeather = async (location: string): Promise<WeatherResult> => {
  const response = await api.get(`/weather?location=${encodeURIComponent(location)}`);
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

export const getAdvice = async (location: string, demand: number, trend: string) => {
  const response = await api.get('/advice', {
    params: { location, demand_score: demand, trend },
  });
  return response.data;
};

export const uploadDataset = async (file: File, adminApiKey?: string) => {
  const formData = new FormData();
  formData.append('file', file);
  const headers: Record<string, string> = {
    'Content-Type': 'multipart/form-data',
  };
  if (adminApiKey && adminApiKey.trim()) {
    headers['X-Admin-API-Key'] = adminApiKey.trim();
  }
  const response = await api.post('/upload', formData, {
    headers,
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
