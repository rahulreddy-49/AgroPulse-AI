/**
 * Demo Service for AgroPulse-AI
 * Provides simulated data for LIVE DEMO mode
 */

const baseCropData: any = {
  Corn: { avg: 3685, demand: 5.9, vol: 18, high: 4120, low: 3240 },
  Wheat: { avg: 4120, demand: 7.2, vol: 14, high: 4580, low: 3850 },
  Rice: { avg: 3050, demand: 6.1, vol: 20, high: 3420, low: 2780 }
};

export const getDemoMarketData = (crop: string = 'Corn') => {
  const cropInfo = baseCropData[crop] || baseCropData.Corn;
  const basePrice = cropInfo.avg + Math.random() * 200 - 100;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  
  const historical = months.map(m => ({
    month: m,
    price_inr: Math.round(basePrice * (0.9 + Math.random() * 0.2))
  }));

  return {
    avg_price_inr: Math.round(basePrice),
    highest_price_inr: Math.round(cropInfo.high + Math.random() * 100),
    lowest_price_inr: Math.round(cropInfo.low - Math.random() * 10),
    volatility_index: cropInfo.vol,
    demand_score: cropInfo.demand,
    monthly_trend: historical,
    timestamp: new Date().toISOString()
  };
};

export const getDemoWeatherData = (location: string = "Mumbai") => {
  const conditions = ["Sunny", "Cloudy", "Rainy", "Partly Cloudy", "Mist"];
  const icons = ["01d", "03d", "10d", "02d", "50d"];
  const idx = Math.floor(Math.random() * conditions.length);

  return {
    location,
    temperature: 22 + Math.random() * 15,
    humidity: 40 + Math.random() * 40,
    wind_speed: 5 + Math.random() * 20,
    rainfall_forecast: idx === 2 ? 15 + Math.random() * 20 : Math.random() * 5,
    condition: conditions[idx],
    condition_icon: icons[idx],
    uv_index: 1 + Math.floor(Math.random() * 10),
    risk_level: idx > 2 ? "Medium" : "Low",
    sunrise: "06:15 AM",
    sunset: "06:42 PM",
    last_updated: new Date().toLocaleTimeString()
  };
};

export const getDemoPrediction = (crop_name: string) => {
  const basePrice = 4200 + Math.random() * 500;
  return {
    predicted_price_inr: Math.round(basePrice),
    trend: Math.random() > 0.5 ? "Rising" : "Stable",
    confidence_score: 0.85 + Math.random() * 0.1,
    model_version: "v2.0-demo",
    crop_name: crop_name,
    feature_importance: {
      "rainfall": 0.45,
      "temperature": 0.25,
      "demand": 0.20,
      "region_id": 0.10
    }
  };
};

export const getDemoAdvice = (weather: any, demand: number, trend: string) => {
  return {
    advice: "DEMO MODE: Strategic rotation suggested. " + 
            (trend === "Rising" ? "Hold stock for better gains." : "Consider early harvest."),
    risk_indicator: weather.risk_level,
    best_crop: "Wheat (Demo)",
    profit_estimation: "High (+15%)",
    predicted_trend: trend,
    ai_insight: "This is a simulated AI insight for demo purposes. In live mode, this would query Groq/Gemini.",
    gemini_insight: "Simulated Gemini insight."
  };
};
