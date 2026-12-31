import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CloudRain, Wind, Droplets, Info, Sunrise, Sunset, AlertTriangle, RefreshCcw, Sparkles } from 'lucide-react';
import { getWeather, getAdvice, fetchWeatherHistory } from '../api/service';
import { getDemoWeatherData, getDemoAdvice } from '../services/demoService';
import { resolveWeatherProvenance, type WeatherHistoryResponse, type WeatherResult } from '../utils/provenance';
import { WeatherConditionIcon } from '../utils/weatherIcons';
import {
  buildWeatherCacheKey,
  evaluateLiveWeatherPayload,
  type InMemoryWeatherCacheRecord,
} from './weather/weatherIntelligenceHelpers';
import WeatherGraphs from './WeatherGraphs';

export const WeatherStat = ({ icon, label, value, color }: any) => (
  <div className="flex items-start gap-2.5 min-w-0 p-2 rounded-xl bg-white/70 dark:bg-slate-900/50 border border-slate-200/70 dark:border-white/5">
    <div className={`p-2 rounded-xl bg-slate-100 dark:bg-white/5 shrink-0 ${color}`}>
      {icon}
    </div>
    <div className="min-w-0 flex-1">
      <p className="text-[10px] uppercase font-black text-slate-600 dark:text-slate-400 tracking-wider leading-tight break-words mb-0.5">
        {label}
      </p>
      <p className="text-sm font-black tracking-tight text-slate-900 dark:text-white leading-snug break-words">
        {value ?? 'N/A'}
      </p>
    </div>
  </div>
);

function renderAdvisoryText(text: string): React.ReactNode {
  return text
    .split(/\r?\n/)
    .map((raw) => raw.trim())
    .filter(Boolean)
    .map((line, lineIdx) => {
      const normalizedLine = line.replace(/^\*\s+/, '• ').replace(/^-\s+/, '• ');
      const parts = normalizedLine.split(/(\*\*[^*]+\*\*)/g);
      return (
        <span key={lineIdx} className="block">
          {parts.map((part, idx) =>
            part.startsWith('**') && part.endsWith('**') && part.length > 4 ? (
              <strong key={idx} className="font-bold text-slate-900 dark:text-white">
                {part.slice(2, -2)}
              </strong>
            ) : (
              <React.Fragment key={idx}>{part.replace(/\*\*/g, '')}</React.Fragment>
            )
          )}
        </span>
      );
    });
}

const WeatherPanel: React.FC<{
  fullPage?: boolean;
  demandScore?: number | null;
  trend?: string;
  selectedLocation?: string;
  activeCrop?: string;
  canonicalMarketId?: string | null;
  marketName?: string | null;
  marketLat?: number | null;
  marketLng?: number | null;
  coordinateSource?: string | null;
}> = ({
  fullPage,
  demandScore = null,
  trend = 'Unavailable',
  selectedLocation = 'Hyderabad',
  activeCrop,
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
  const [providerError, setProviderError] = useState<string | null>(null);
  const [isCachedFallback, setIsCachedFallback] = useState(false);
  const [retrievedAtIso, setRetrievedAtIso] = useState<string | null>(null);
  const [freshnessLabel, setFreshnessLabel] = useState<string | null>(null);
  const liveCacheRef = useRef<Map<string, InMemoryWeatherCacheRecord>>(new Map());

  const fetchWeather = useCallback(async (signal?: AbortSignal) => {
    const loc = selectedLocation || 'Hyderabad';
    const cacheKey = buildWeatherCacheKey(loc, marketLat, marketLng);
    setIsLoading(true);
    try {
      if (isDemo) {
        const demoWx = getDemoWeatherData(loc);
        if (signal?.aborted) return;
        setData((prev) => ({ ...prev, ...demoWx }));
        setProviderError(null);
        setIsCachedFallback(false);
        setRetrievedAtIso(new Date().toISOString());
        setFreshnessLabel('DEMO');
        setLastRefreshed(new Date());
        try {
          const advice = getDemoAdvice(demoWx, demandScore, trend);
          if (!signal?.aborted) setAdviceData(advice);
        } catch (advErr: any) {
          if (advErr?.name !== 'AbortError' && advErr?.name !== 'CanceledError' && advErr?.code !== 'ERR_CANCELED') {
            console.warn('Advisory fetch skipped:', advErr?.message || advErr);
          }
        }
        return;
      }

      const weather = await getWeather(loc, {
        lat: marketLat,
        lng: marketLng,
        coordinateSource,
        signal,
      });
      if (signal?.aborted) return;

      const evaluated = evaluateLiveWeatherPayload(weather, cacheKey, liveCacheRef.current);
      if (evaluated.mode === 'live' && evaluated.weather) {
        setData((prev) => ({ ...prev, ...evaluated.weather }));
        setProviderError(null);
        setIsCachedFallback(false);
        setRetrievedAtIso(evaluated.timestampMeta.retrievalTimestampIso);
        setFreshnessLabel(evaluated.timestampMeta.freshness.status);
        setLastRefreshed(new Date());

        try {
          const advice = await getAdvice(loc, demandScore, trend, signal, activeCrop);
          if (!signal?.aborted) {
            setAdviceData(advice);
          }
        } catch (advErr: any) {
          if (advErr?.name !== 'AbortError' && advErr?.name !== 'CanceledError' && advErr?.code !== 'ERR_CANCELED') {
            console.warn('Advisory fetch skipped:', advErr?.message || advErr);
          }
        }
      } else if (evaluated.mode === 'cached_fallback' && evaluated.weather) {
        // Upstream returned synthetic fallback or partial failure: preserve previous real cached response + age
        setData((prev) => ({ ...prev, ...evaluated.weather }));
        setProviderError(evaluated.providerError);
        setIsCachedFallback(true);
        setRetrievedAtIso(evaluated.timestampMeta.retrievalTimestampIso);
        setFreshnessLabel(`CACHED (${evaluated.timestampMeta.freshness.ageLabel})`);
      } else {
        // Upstream failed & zero real cache exists: never show _fallback_weather as live telemetry
        setProviderError(evaluated.providerError);
        setIsCachedFallback(false);
        setRetrievedAtIso(null);
        setFreshnessLabel('UNAVAILABLE');
      }
    } catch (err: any) {
      if (err?.name !== 'AbortError' && err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
        const evaluated = evaluateLiveWeatherPayload(null, cacheKey, liveCacheRef.current, {
          errorMessage: err?.message || 'Unable to reach live Open-Meteo weather provider.',
        });
        if (evaluated.mode === 'cached_fallback' && evaluated.weather) {
          setData((prev) => ({ ...prev, ...evaluated.weather }));
          setIsCachedFallback(true);
          setRetrievedAtIso(evaluated.timestampMeta.retrievalTimestampIso);
          setFreshnessLabel(`CACHED (${evaluated.timestampMeta.freshness.ageLabel})`);
        } else {
          setIsCachedFallback(false);
          setRetrievedAtIso(null);
          setFreshnessLabel('UNAVAILABLE');
        }
        setProviderError(evaluated.providerError);
      }
    } finally {
      if (!signal?.aborted) {
        setIsLoading(false);
      }
    }
  }, [demandScore, trend, isDemo, selectedLocation, activeCrop, marketLat, marketLng, coordinateSource]);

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
    const controller = new AbortController();
    fetchWeather(controller.signal);
    const interval = setInterval(() => fetchWeather(), isDemo ? 15000 : 300000);
    return () => {
      controller.abort();
      clearInterval(interval);
    };
  }, [fetchWeather, isDemo]);

  const weatherProvenance = resolveWeatherProvenance(data, isDemo);
  const hideSyntheticLiveMetrics = !isDemo && Boolean(providerError) && !isCachedFallback;

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      className={`@container glass p-4 sm:p-6 lg:p-7 rounded-3xl relative overflow-hidden flex flex-col gap-5 sm:gap-6 shadow-premium border border-slate-200 dark:border-white/10 min-w-0 ${
        fullPage ? 'min-h-[540px]' : ''
      }`}
    >
      <div className="flex flex-wrap justify-between items-start gap-2.5 relative z-10 min-w-0">
        <div className="flex items-center gap-3 min-w-[190px] flex-1">
          <div className="p-2.5 sm:p-3 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/20 shrink-0">
            <CloudRain size={20} className="text-white" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="font-black text-base sm:text-lg tracking-tight uppercase leading-tight mb-1 text-slate-900 dark:text-white">
              Climate Intelligence
            </h3>
            <p className="text-[10px] font-bold text-slate-600 dark:text-slate-400 uppercase tracking-wider flex items-center gap-1.5 min-w-0 break-words">
              <RefreshCcw size={10} className={`shrink-0 ${isLoading ? 'animate-spin' : ''}`} />
              <span className="min-w-0 break-words">
                {data.location} • Retrieved {retrievedAtIso ? new Date(retrievedAtIso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : lastRefreshed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                {freshnessLabel ? ` • ${freshnessLabel}` : ''}
              </span>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {!isDemo ? (
            <button
              type="button"
              onClick={() => fetchWeather()}
              className="px-2.5 py-1 rounded-full text-[10px] font-black uppercase tracking-wider border border-slate-300 dark:border-white/15 bg-white/80 dark:bg-slate-900/60 text-slate-700 dark:text-slate-200 hover:bg-slate-100 cursor-pointer"
            >
              Retry
            </button>
          ) : null}
          <div
            className={`text-[10px] font-black px-3 py-1.5 rounded-full border uppercase tracking-wider shrink-0 max-w-full text-center whitespace-normal leading-tight ${
              data.risk_level === 'High'
                ? 'bg-red-500/15 text-red-700 dark:text-red-400 border-red-500/30'
                : data.risk_level === 'Medium'
                ? 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30'
                : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
            }`}
          >
            {hideSyntheticLiveMetrics ? 'Provider Unavailable' : `${data.risk_level} Climate Risk`}
          </div>
        </div>
      </div>

      {!isDemo && providerError ? (
        <div
          role="alert"
          className="p-3.5 rounded-2xl border border-amber-500/40 bg-amber-500/10 text-xs text-amber-900 dark:text-amber-200 flex flex-wrap items-center justify-between gap-3"
        >
          <div className="space-y-0.5 min-w-0 flex-1">
            <p className="font-black uppercase tracking-wider">
              {isCachedFallback
                ? `Open-Meteo Refresh Failed — Showing Cached Real Observation (${freshnessLabel})`
                : 'Live Open-Meteo Weather Unavailable'}
            </p>
            <p className="text-[11px] opacity-90 break-words">
              {providerError}
              {isCachedFallback && data.as_of_date ? ` Original observation: ${data.as_of_date}.` : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={() => fetchWeather()}
            className="px-3 py-1.5 rounded-xl bg-amber-600 text-white text-[11px] font-bold hover:bg-amber-700 cursor-pointer shrink-0"
          >
            Retry Live Fetch
          </button>
        </div>
      ) : null}

      {hideSyntheticLiveMetrics ? (
        <div className="p-5 rounded-2xl border border-dashed border-slate-300 dark:border-white/15 bg-slate-100/70 dark:bg-white/5 text-center space-y-2">
          <p className="text-sm font-black text-slate-900 dark:text-white">
            Current Weather Temporarily Unavailable for {selectedLocation}
          </p>
          <p className="text-xs text-slate-600 dark:text-slate-300">
            Upstream live weather did not resolve and synthetic fallback telemetry is never displayed as real weather in Live mode.
          </p>
        </div>
      ) : (
        <>
          <div className="flex flex-col @[500px]:flex-row items-stretch @[500px]:items-center justify-between gap-4 sm:gap-5 py-1 relative z-10 min-w-0">
            <div className="flex items-center gap-4 min-w-0 shrink-0">
              <WeatherConditionIcon
                weatherCode={data.forecast_daily?.[0]?.weather_code ?? null}
                conditionIcon={data.condition_icon}
                condition={data.condition}
              />
              <div className="min-w-0">
                <div className="flex items-baseline gap-1">
                  <span className="text-4xl sm:text-5xl font-black tracking-tight leading-none text-slate-900 dark:text-white">
                    {typeof data.temperature === 'number' && Number.isFinite(data.temperature)
                      ? `${Math.round(data.temperature)}°`
                      : 'N/A'}
                  </span>
                  <span className="text-lg sm:text-xl font-black text-slate-500 dark:text-slate-400">C</span>
                </div>
                <p className="text-base sm:text-lg font-black text-emerald-600 dark:text-emerald-400 tracking-tight uppercase mt-1 break-words">
                  {data.condition || 'Unknown'}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 @[260px]:grid-cols-2 gap-2.5 sm:gap-3 w-full @[500px]:flex-1 min-w-0 p-3 sm:p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
              <WeatherStat
                icon={<Droplets size={18} />}
                label="Humidity"
                value={typeof data.humidity === 'number' ? `${Math.round(data.humidity)}%` : 'N/A'}
                color="text-emerald-600 dark:text-emerald-400"
              />
              <WeatherStat
                icon={<Wind size={18} />}
                label="Wind"
                value={typeof data.wind_speed === 'number' ? `${data.wind_speed.toFixed(1)} km/h` : 'N/A'}
                color="text-amber-600 dark:text-amber-400"
              />
              <WeatherStat
                icon={<CloudRain size={18} />}
                label="Rainfall"
                value={typeof data.rainfall_forecast === 'number' ? `${data.rainfall_forecast.toFixed(1)} mm` : 'N/A'}
                color="text-sky-600 dark:text-sky-400"
              />
              <WeatherStat
                icon={<AlertTriangle size={18} />}
                label="UV Index"
                value={data.uv_index ?? 'N/A'}
                color="text-orange-600 dark:text-orange-400"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 @[260px]:grid-cols-2 gap-3 sm:gap-4 relative z-10 min-w-0">
            <div className="flex items-center gap-3 p-3.5 sm:p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10 min-w-0">
              <Sunrise className="text-amber-600 dark:text-amber-400 shrink-0" size={20} />
              <div className="min-w-0">
                <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Sunrise</p>
                <p className="font-black text-sm text-slate-900 dark:text-white break-words">{data.sunrise}</p>
              </div>
            </div>
            <div className="flex items-center gap-3 p-3.5 sm:p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10 min-w-0">
              <Sunset className="text-orange-600 dark:text-orange-400 shrink-0" size={20} />
              <div className="min-w-0">
                <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Sunset</p>
                <p className="font-black text-sm text-slate-900 dark:text-white break-words">{data.sunset}</p>
              </div>
            </div>
          </div>
        </>
      )}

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
          <div className="p-4 bg-white/90 dark:bg-slate-900/80 border border-emerald-200 dark:border-emerald-500/25 rounded-2xl space-y-1.5">
            <h5 className="text-[9px] font-black uppercase text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5">
              <Sparkles size={11} /> AI Tactical Strategy (Advisory Estimate)
            </h5>
            <div className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed space-y-1">
              {renderAdvisoryText(adviceData.ai_insight)}
            </div>
          </div>
        )}

        {adviceData.gemini_insight && (
          <div className="p-4 bg-sky-50 dark:bg-sky-950/50 border border-sky-200 dark:border-blue-500/25 rounded-2xl space-y-1.5">
            <h5 className="text-[9px] font-black uppercase text-sky-700 dark:text-blue-400 flex items-center gap-1.5">
              <Info size={11} /> Agronomic Synthesis (Advisory Estimate)
            </h5>
            <div className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed space-y-1">
              {renderAdvisoryText(adviceData.gemini_insight)}
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 @[340px]:grid-cols-3 gap-3 sm:gap-4 pt-4 border-t border-emerald-200 dark:border-emerald-500/15 min-w-0">
          <div className="min-w-0">
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Climate-Heuristic Crop Fit</p>
            <p className="text-xs font-black text-emerald-700 dark:text-emerald-400 mt-0.5 break-words">{adviceData.best_crop}</p>
            <p className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">Temp/rainfall estimate only</p>
          </div>
          <div className="min-w-0">
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Yield Risk</p>
            <p className="text-xs font-black text-amber-700 dark:text-amber-400 mt-0.5 break-words">{adviceData.risk_indicator}</p>
          </div>
          <div className="min-w-0">
            <p className="text-[9px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">Commercial Outlook</p>
            <p className="text-xs font-black text-emerald-700 dark:text-emerald-400 mt-0.5 break-words">{adviceData.profit_estimation}</p>
          </div>
        </div>
        {adviceData.provenance_note && (
          <p className="text-[10px] text-slate-600 dark:text-slate-400 leading-relaxed pt-1 border-t border-emerald-200/70 dark:border-emerald-500/10">
            {adviceData.provenance_note}
          </p>
        )}
      </div>
    </motion.div>
  );
};

export default WeatherPanel;
