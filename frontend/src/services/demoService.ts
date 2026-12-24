/**
 * Demo Service for AgroPulse-AI
 * Provides simulated data for LIVE DEMO mode
 */
import type { PredictionResult, WeatherResult } from '../utils/provenance';

const baseCropData: Record<string, { avg: number; demand: number; vol: number; high: number; low: number }> = {
  Corn: { avg: 2280, demand: 6.4, vol: 12, high: 2540, low: 2050 },
  Maize: { avg: 2280, demand: 6.4, vol: 12, high: 2540, low: 2050 },
  Wheat: { avg: 2520, demand: 7.4, vol: 9, high: 2790, low: 2310 },
  Rice: { avg: 3290, demand: 7.8, vol: 11, high: 3650, low: 2980 },
  Cotton: { avg: 6950, demand: 8.1, vol: 14, high: 7450, low: 6420 },
  Soybean: { avg: 4650, demand: 6.9, vol: 10, high: 5020, low: 4320 },
};

export const getDemoMarketData = (crop: string = 'Rice') => {
  const cropInfo = baseCropData[crop] || baseCropData.Rice;
  const basePrice = Math.round(cropInfo.avg + (Math.random() * 140 - 70));
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const historical = months.map((m, idx) => ({
    month: m,
    price_inr: Math.round(basePrice * (0.94 + 0.08 * Math.sin(idx / 2) + Math.random() * 0.04)),
  }));

  return {
    avg_price_inr: basePrice,
    highest_price_inr: Math.max(...historical.map((h) => h.price_inr), cropInfo.high),
    lowest_price_inr: Math.min(...historical.map((h) => h.price_inr), cropInfo.low),
    volatility_index: cropInfo.vol / 100,
    demand_score: cropInfo.demand,
    monthly_trend: historical,
    timestamp: new Date().toISOString(),
    data_classification: 'SYNTHETIC_DEMO_DATA' as const,
    source_name: 'AgroPulse Demo Mode Market Simulator',
    as_of_date: null,
    is_synthetic: true,
    disclaimer: 'Synthetic Demo Data — Not Real Market Prices. Offline simulation values.',
  };
};

export const getDemoWeatherData = (location: string = 'Hyderabad'): WeatherResult => {
  const conditions = ['Sunny', 'Cloudy', 'Rainy', 'Partly Cloudy', 'Mist'];
  const icons = ['01d', '03d', '10d', '02d', '50d'];
  const idx = Math.floor(Math.random() * conditions.length);

  return {
    location,
    temperature: Number((24 + Math.random() * 11).toFixed(1)),
    humidity: Math.round(45 + Math.random() * 35),
    wind_speed: Number((6 + Math.random() * 16).toFixed(1)),
    rainfall_forecast: Number((idx === 2 ? 14 + Math.random() * 16 : Math.random() * 4).toFixed(1)),
    condition: conditions[idx],
    condition_icon: icons[idx],
    uv_index: 3 + Math.floor(Math.random() * 7),
    risk_level: idx === 2 ? 'Medium' : 'Low',
    sunrise: '06:15 AM',
    sunset: '06:42 PM',
    last_updated: new Date().toLocaleTimeString(),
    source: 'demo-simulation',
    data_classification: 'SYNTHETIC_DEMO_DATA',
    source_name: 'AgroPulse Demo Mode Weather Simulator',
    as_of_date: null,
    is_synthetic: true,
    disclaimer: 'Weather Fallback — Estimated Demo Data. Demo mode weather is simulated.',
  };
};

export const getDemoPrediction = (crop_name: string): PredictionResult => {
  const cropInfo = baseCropData[crop_name] || baseCropData.Rice;
  const predicted = Math.round(cropInfo.avg * (1.03 + Math.random() * 0.05));
  return {
    predicted_price_inr: predicted,
    trend: 'Rising' as const,
    confidence_score: 0.91,
    model_version: '2.0.0-demo',
    crop_name,
    feature_importance: {
      demand: 0.49,
      temperature: 0.25,
      rainfall: 0.22,
      region_id: 0.04,
    },
    price_range_min: Math.round(predicted * 0.95),
    price_range_max: Math.round(predicted * 1.05),
    training_source: 'synthetic_baseline',
    data_classification: 'MODEL_PREDICTION',
    source_name: 'AgroPulse Demo Prediction Simulator',
    as_of_date: null,
    is_synthetic: true,
    disclaimer: 'ML Prediction — Trained on Synthetic Data (Demo Mode). Not a real market price.',
    recommendation: `Demo simulation indicates firm demand for ${crop_name}; illustrative only.`,
  };
};

export const getDemoAdvice = (weather: any, demand: number | null | undefined, trend: string) => {
  const hasDemand = typeof demand === 'number' && Number.isFinite(demand);
  return {
    advice:
      'DEMO MODE: ' +
      (trend === 'Rising'
        ? 'Simulated seasonal uplift indicated — consider staggered lot evaluation in Demo Mode.'
        : 'Simulated baseline velocity — switch to live dashboard for real AGMARKNET history.'),
    risk_indicator: weather.risk_level || 'Low',
    best_crop: 'Basmati Rice / Wheat',
    profit_estimation: hasDemand ? 'High Growth (Simulated)' : 'Demo Simulation Only',
    predicted_trend: trend,
    demand_score_provided: hasDemand,
    demand_status: hasDemand ? 'SYNTHETIC_DEMO_SCORE' : 'UNAVAILABLE_IN_AGMARKNET',
    best_crop_method: 'DEMO_WEATHER_HEURISTIC',
    provenance_note:
      'Demo Mode active — agronomic strategy, demand signal, and crop fit are simulated placeholders.',
    ai_insight:
      '• Schedule irrigation before 8 AM to minimize moisture loss.\n• Inspect Market Arbitrage spreads (simulated demo estimates).',
    gemini_insight: 'Simulated synthesis active in Demo Mode. Switch to live dashboard for verified AGMARKNET & Open-Meteo telemetry.',
  };
};
