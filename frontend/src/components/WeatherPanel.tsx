import React, { useState, useEffect, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CloudRain, Wind, Droplets, Info, Sunrise, Sunset, AlertTriangle, RefreshCcw, Sparkles } from 'lucide-react';
import { getWeather, getAdvice, fetchWeatherHistory } from '../api/service';
import { getDemoWeatherData, getDemoAdvice } from '../services/demoService';
import { resolveWeatherProvenance, type WeatherHistoryResponse, type WeatherResult } from '../utils/provenance';
import WeatherGraphs from './WeatherGraphs';

const WeatherStat = ({ icon, label, value, color }: any) => (
  <div className="flex items-center gap-3 group">
    <div className={`p-3 rounded-2xl bg-slate-100 dark:bg-white/5 ${color} group-hover:scale-110 transition-transform`}>
      {icon}
    </div>
    <div>
      <p className="text-[10px] uppercase font-black text-slate-600 dark:text-slate-400 tracking-widest mb-0.5">{label}</p>
      <p className="text-sm font-black tracking-tight text-slate-900 dark:text-white">{value}</p>
    </div>
  </div>
);

const WeatherPanel: React.FC<{
  fullPage?: boolean;
  demandScore?: number;
  trend?: string;
  selectedLocation?: string;
  canonicalMarketId?: string | null;
  marketName?: string | null;
  marketLat?: number | null;
  marketLng?: number | null;
  coordinateSource?: string | null;
}> = ({
  fullPage,
  demandScore = 7.5,
  trend = 'Rising',
  selectedLocation = 'Hyderabad',
  canonicalMarketId = null,
  marketName = null,
  marketLat = null,
  marketLng = null,
  coordinateSource = null,
}) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [data, setData] = useState<WeatherResult>({
    temperature: 28,
    humidity: 55,
    wind_speed: 12.5,
    rainfall_forecast: 2.1,
    condition: 'Partly Cloudy',
    condition_icon: '02d',
    location: selectedLocation,
    risk_level: 'Low',
    sunrise: '06:12 AM',
    sunset: '06:45 PM',
    uv_index: 5,
    last_updated: '',
    source: 'regional-model',
    data_classification: 'SYNTHETIC_DEMO_DATA',
    source_name: 'AgroPulse Weather Fallback Simulator',
    as_of_date: null,
    is_synthetic: true,
    disclaimer: 'Weather Fallback — Estimated Demo Data.',
    forecast_status: 'SYNTHETIC_DEMO_DATA',
    forecast_daily: [],
  });

  const [adviceData, setAdviceData] = useState<any>({
    advice: 'Fetching real-time agronomic recommendations...',
    risk_indicator: 'Low',
    best_crop: 'Analyzing...',
    profit_estimation: 'Calculating...',
    ai_insight: '',
    gemini_insight: '',
  });

  const [historyData, setHistoryData] = useState<WeatherHistoryResponse | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [lastRefreshed, setLastRefreshed] = useState(new Date());

  const fetchWeather = useCallback(async () => {
    const loc = selectedLocation || 'Hyderabad';
    setIsLoading(true);
    try {
      const weather = isDemo
        ? getDemoWeatherData(loc)
        : await getWeather(loc, {
            lat: marketLat,
            lng: marketLng,
            coordinateSource,
          });
      setData((prev) => ({ ...prev, ...weather }));

      const advice = isDemo
        ? getDemoAdvice(weather, demandScore, trend)
        : await getAdvice(loc, demandScore, trend);
      setAdviceData(advice);
      setLastRefreshed(new Date());
    } catch (err) {
      console.error('Weather Engine Error:', err);
    } finally {
      setIsLoading(false);
    }
  }, [demandScore, trend, isDemo, selectedLocation, marketLat, marketLng, coordinateSource]);

  useEffect(() => {
    if (isDemo || !canonicalMarketId) {
      setHistoryData(null);
      setHistoryError(null);
      setHistoryLoading(false);
      return;
    }
    const controller = new AbortController();
    setHistoryLoading(true);
    setHistoryError(null);
    fetchWeatherHistory(canonicalMarketId, {
      limit: fullPage ? 450 : 120,
      signal: controller.signal,
    })
      .then((res) => {
        if (!controller.signal.aborted) {
          setHistoryData(res);
        }
      })
      .catch((err: any) => {
        if (err?.name !== 'AbortError' && err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
          setHistoryError('Unable to load verified NASA POWER historical weather from backend.');
          setHistoryData(null);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setHistoryLoading(false);
        }
      });
    return () => controller.abort();
  }, [canonicalMarketId, fullPage, isDemo]);

  useEffect(() => {
    fetchWeather();
    const interval = setInterval(fetchWeather, isDemo ? 15000 : 300000);
    return () => clearInterval(interval);
  }, [fetchWeather, isDemo]);

  const weatherProvenance = resolveWeatherProvenance(data, isDemo);

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      className={`glass p-7 rounded-3xl relative overflow-hidden flex flex-col gap-6 shadow-premium border border-slate-200 dark:border-white/10 ${
        fullPage ? 'min-h-[540px]' : ''
      }`}
    >
      <div className="flex flex-wrap justify-between items-center gap-3 relative z-10">
        <div className="flex items-center gap-3.5">
          <div className="p-3 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/20">
            <CloudRain size={20} className="text-white" />
          </div>
          <div>
            <h3 className="font-black text-lg tracking-tight uppercase leading-none mb-1 text-slate-900 dark:text-white">Climate Intelligence</h3>
            <p className="text-[10px] font-bold text-slate-600 dark:text-slate-400 uppercase tracking-widest flex items-center gap-1.5">
              <RefreshCcw size={10} className={isLoading ? 'animate-spin' : ''} />
              {data.location} • {lastRefreshed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </p>
          </div>
        </div>
        <div
          className={`text-[10px] font-black px-3.5 py-1.5 rounded-full border uppercase tracking-widest ${
            data.risk_level === 'High'
              ? 'bg-red-500/15 text-red-700 dark:text-red-400 border-red-500/30'
              : data.risk_level === 'Medium'
              ? 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30'
              : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
          }`}
        >
          {data.risk_level} Climate Risk
        </div>
      </div>

      <div className="flex flex-col sm:flex-row items-center justify-between gap-6 py-2 relative z-10">
        <div className="flex items-center gap-5">
          <img
            src={`https://openweathermap.org/img/wn/${data.condition_icon}@4x.png`}
            alt={data.condition}
            onError={(e) => {
              (e.target as HTMLImageElement).src = 'https://cdn-icons-png.flaticon.com/512/869/869869.png';
            }}
            className="w-20 h-20 drop-shadow-xl"
          />
          <div>
            <div className="flex items-baseline gap-1">
              <span className="text-5xl font-black tracking-tight leading-none text-slate-900 dark:text-white">{Math.round(data.temperature)}°</span>
              <span className="text-xl font-black text-slate-500 dark:text-slate-400">C</span>
            </div>
            <p className="text-lg font-black text-emerald-600 dark:text-emerald-400 tracking-tight uppercase mt-1">{data.condition}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-x-6 gap-y-4 w-full sm:w-auto p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
          <WeatherStat icon={<Droplets size={18} />} label="Humidity" value={`${Math.round(data.humidity)}%`} color="text-emerald-600 dark:text-emerald-400" />
          <WeatherStat icon={<Wind size={18} />} label="Wind" value={`${data.wind_speed.toFixed(1)} km/h`} color="text-amber-600 dark:text-amber-400" />
          <WeatherStat icon={<CloudRain size={18} />} label="Rainfall" value={`${data.rainfall_forecast.toFixed(1)} mm`} color="text-sky-600 dark:text-sky-400" />
          <WeatherStat icon={<AlertTriangle size={18} />} label="UV Index" value={data.uv_index || 4} color="text-orange-600 dark:text-orange-400" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 relative z-10">
        <div className="flex items-center gap-3 p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
          <Sunrise className="text-amber-600 dark:text-amber-400" size={22} />
          <div>
            <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Sunrise</p>
            <p className="font-black text-sm text-slate-900 dark:text-white">{data.sunrise}</p>
          </div>
        </div>
        <div className="flex items-center gap-3 p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
          <Sunset className="text-orange-600 dark:text-orange-400" size={22} />
          <div>
            <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Sunset</p>
            <p className="font-black text-sm text-slate-900 dark:text-white">{data.sunset}</p>
          </div>
        </div>
      </div>

      <WeatherGraphs
        history={historyData}
        historyLoading={historyLoading}
        historyError={historyError}
        canonicalMarketId={canonicalMarketId}
        marketName={marketName}
        weather={data}
        isDemo={isDemo}
        fullPage={fullPage}
      />

      {/* Strategic Advisory */}
      <div className="p-6 bg-emerald-50/80 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-500/25 rounded-3xl relative overflow-hidden space-y-4">
        <div className="flex justify-between items-center gap-2 flex-wrap">
          <div className="flex items-center gap-2.5">
            <div className="w-1.5 h-6 bg-emerald-500 rounded-full" />
            <h4 className="font-black uppercase tracking-widest text-[11px] text-emerald-700 dark:text-emerald-400">
              Agri-Climate Advisory
            </h4>
          </div>
          <span
            className={`text-[9px] font-black px-2.5 py-1 rounded-full uppercase tracking-widest border ${
              weatherProvenance.isLiveExternal
                ? 'bg-emerald-600 text-white border-emerald-600'
                : 'bg-amber-500/15 text-amber-800 dark:text-amber-400 border-amber-500/30'
            }`}
          >
            {weatherProvenance.label}
          </span>
        </div>

        <p className="text-[10px] font-semibold text-slate-600 dark:text-slate-400">
          Source: {weatherProvenance.sourceName}
          {weatherProvenance.asOfDate ? ` • Observation: ${weatherProvenance.asOfDate}` : ''}
        </p>

        <p className="text-xs font-bold leading-relaxed italic text-slate-800 dark:text-slate-100">{adviceData.advice}</p>

        {adviceData.ai_insight && (
          <div className="p-4 bg-white/90 dark:bg-slate-900/80 border border-emerald-200 dark:border-emerald-500/25 rounded-2xl">
            <h5 className="text-[9px] font-black uppercase text-emerald-700 dark:text-emerald-400 mb-1.5 flex items-center gap-1.5">
              <Sparkles size={11} /> AI Tactical Strategy
            </h5>
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed whitespace-pre-line">{adviceData.ai_insight}</p>
          </div>
        )}

        {adviceData.gemini_insight && (
          <div className="p-4 bg-sky-50 dark:bg-sky-950/50 border border-sky-200 dark:border-blue-500/25 rounded-2xl">
            <h5 className="text-[9px] font-black uppercase text-sky-700 dark:text-blue-400 mb-1.5 flex items-center gap-1.5">
              <Info size={11} /> Agronomic Synthesis
            </h5>
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">{adviceData.gemini_insight}</p>
          </div>
        )}

        <div className="grid grid-cols-3 gap-4 pt-4 border-t border-emerald-200 dark:border-emerald-500/15">
          <div>
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Best Crop Fit</p>
            <p className="text-xs font-black text-emerald-700 dark:text-emerald-400 mt-0.5">{adviceData.best_crop}</p>
          </div>
          <div>
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Yield Risk</p>
            <p className="text-xs font-black text-amber-700 dark:text-amber-400 mt-0.5">{adviceData.risk_indicator}</p>
          </div>
          <div>
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">ROI Outlook</p>
            <p className="text-xs font-black text-emerald-700 dark:text-emerald-400 mt-0.5">{adviceData.profit_estimation}</p>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default WeatherPanel;
