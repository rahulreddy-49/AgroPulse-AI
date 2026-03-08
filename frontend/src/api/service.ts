/// <reference types="vite/client" />
import axios from 'axios';

const API_BASE_URL = (import.meta.env.VITE_API_URL as string) || 'http://localhost:8001';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000,
});

export const getPrediction = async (data: any) => {
  const response = await api.post('/predict', data);
  return response.data;
};

export const getWeather = async (location: string) => {
  const response = await api.get(`/weather?location=${encodeURIComponent(location)}`);
  return response.data;
};

export const getMarketData = async (market?: string) => {
  const url = market ? `/market-data?market=${encodeURIComponent(market)}` : '/market-data';
  const response = await api.get(url);
  return response.data;
};

export const getSpecificMarketPrice = async (country: string, state: string, district: string, market: string, crop: string) => {
  const response = await api.get(`/market-price?country=${encodeURIComponent(country)}&state=${encodeURIComponent(state)}&district=${encodeURIComponent(district)}&market=${encodeURIComponent(market)}&crop=${encodeURIComponent(crop)}`);
  return response.data;
};

export const getAdvice = async (location: string, demand: number, trend: string) => {
  const response = await api.get(`/advice?location=${encodeURIComponent(location)}&demand_score=${demand}&trend=${trend}`);
  return response.data;
};

export const uploadDataset = async (file: File) => {
  const formData = new FormData();
  formData.append('file', file);
  const response = await api.post('/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
  return response.data;
};

export default api;
