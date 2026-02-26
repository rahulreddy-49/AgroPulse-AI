import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const getPrediction = async (data: unknown) => {
  const response = await api.post('/predict', data);
  return response.data;
};

export const getWeather = async (location: string) => {
  const response = await api.get(`/weather?location=${location}`);
  return response.data;
};

export const getMarketData = async () => {
  const response = await api.get('/market-data');
  return response.data;
};

export const getAdvice = async (condition: string, temp: number) => {
  const response = await api.get(`/advice?condition=${condition}&temperature=${temp}`);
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
