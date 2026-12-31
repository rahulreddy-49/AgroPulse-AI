import React, { useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import { Calendar, CloudRain, Info, Satellite, SunMedium } from 'lucide-react';
import type { WeatherHistoryResponse, WeatherResult } from '../utils/provenance';

interface WeatherGraphsProps {
  history: WeatherHistoryResponse | null;
  historyLoading: boolean;
  historyError: string | null;
  canonicalMarketId?: string | null;
  marketName?: string | null;
  weather: WeatherResult;
  isDemo: boolean;
  fullPage?: boolean;
}

type WeatherGraphView = 'historical' | 'forecast';
type HistoricalWindow = '30d' | '90d' | 'all';
type HistoricalMetricGroup = 'temp_rain' | 'moisture_wind';

export const WeatherGraphs: React.FC<WeatherGraphsProps> = ({
  history,
  historyLoading,
  historyError,
  canonicalMarketId,
  marketName,
  weather,
  isDemo,
  fullPage = false,
}) => {
  const [activeView, setActiveView] = useState<WeatherGraphView>('historical');
  const [windowRange, setWindowRange] = useState<HistoricalWindow>(fullPage ? 'all' : '90d');
  const [metricGroup, setMetricGroup] = useState<HistoricalMetricGroup>('temp_rain');

  const chartHeight = fullPage ? 230 : 175;

  const slicedHistory = useMemo(() => {
    const raw = history?.daily_series || [];
    if (!raw.length) return [];
    if (windowRange === '30d') return raw.slice(-30);
    if (windowRange === '90d') return raw.slice(-90);
    return raw;
  }, [history, windowRange]);

  const hasHumidity = useMemo(
    () => slicedHistory.some((d) => d.humidity_pct !== null && d.humidity_pct !== undefined),
    [slicedHistory]
  );
  const hasWind = useMemo(
    () => slicedHistory.some((d) => d.wind_ms !== null && d.wind_ms !== undefined),
    [slicedHistory]
  );
  const hasRootWetness = useMemo(
    () => slicedHistory.some((d) => d.root_wetness !== null && d.root_wetness !== undefined),
    [slicedHistory]
  );

  const forecastSeries = useMemo(() => weather.forecast_daily || [], [weather.forecast_daily]);
  const isLiveForecastReady =
    !isDemo && weather.forecast_status === 'LIVE_FORECAST' && forecastSeries.length > 0;

  return (
    <div className="space-y-4 pt-4 border-t border-slate-200 dark:border-white/10 min-w-0">
      <div className="flex flex-col @[640px]:flex-row @[640px]:items-center @[640px]:justify-between gap-2.5 min-w-0">
        <div className="min-w-0">
          <h4 className="text-xs font-black uppercase tracking-wider text-slate-900 dark:text-white break-words">
            Agro-Weather Time Series (Historical vs Forecast Separated)
          </h4>
          <p className="text-[10px] font-semibold text-slate-600 dark:text-slate-400 break-words">
            NASA POWER historical records and Open-Meteo 7-day forecasts are kept strictly independent.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10 w-full @[640px]:w-auto max-w-full shrink-0">
          <button
            type="button"
            onClick={() => setActiveView('historical')}
            className={`flex-1 sm:flex-initial justify-center px-2.5 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer flex items-center gap-1.5 min-w-0 whitespace-normal leading-tight text-center ${
              activeView === 'historical'
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <Satellite size={12} className="shrink-0" /> <span>Historical (NASA POWER)</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveView('forecast')}
            className={`flex-1 sm:flex-initial justify-center px-2.5 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer flex items-center gap-1.5 min-w-0 whitespace-normal leading-tight text-center ${
              activeView === 'forecast'
                ? 'bg-sky-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <SunMedium size={12} className="shrink-0" /> <span>7-Day Forecast (Open-Meteo)</span>
          </button>
        </div>
      </div>

      {activeView === 'historical' ? (
        <div className="space-y-4">
          {isDemo ? (
            <div className="p-4 rounded-2xl border border-dashed border-amber-500/40 bg-amber-500/10 space-y-1.5">
              <p className="text-xs font-black text-amber-800 dark:text-amber-300">
                Historical Verified Weather Unavailable in Demo Mode
              </p>
              <p className="text-xs text-slate-700 dark:text-slate-300">
                Demo mode simulates current telemetry only and does not substitute synthetic daily weather history for verified NASA POWER observations. Exit Demo Mode to view real historical weather series.
              </p>
            </div>
          ) : historyLoading ? (
            <div className="h-40 rounded-2xl border border-dashed border-slate-300 dark:border-white/10 flex items-center justify-center text-xs font-bold text-slate-500 dark:text-slate-400">
              Loading NASA POWER historical agroclimatology...
            </div>
          ) : historyError ? (
            <div className="p-4 rounded-2xl border border-amber-500/30 bg-amber-500/10 text-xs text-amber-800 dark:text-amber-300 flex items-start gap-2">
              <Info size={15} className="shrink-0 mt-0.5" />
              <span>{historyError}</span>
            </div>
          ) : !canonicalMarketId || !history || slicedHistory.length === 0 ? (
            <div className="p-4 rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-900/50 space-y-1.5">
              <p className="text-xs font-black text-slate-800 dark:text-slate-100">
                {`No Verified Historical Weather Anchor for ${history?.market_name || marketName || 'Selected Market'}`}
              </p>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                {history?.empty_reason ||
                  'No verified NASA POWER agroclimatology observations exist for this exact market. Nearby markets are never substituted.'}
              </p>
              <p className="text-[10px] font-semibold text-emerald-700 dark:text-emerald-400">
                Verified 410-day NASA POWER anchors are available on presets: Nizamabad Turmeric Yard, Abohar APMC, and Nawanshahar APMC.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Historical Provenance & Controls */}
              <div className="p-3.5 rounded-2xl bg-slate-100/80 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-[10px] font-black uppercase tracking-wider">
                    <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25">
                      {history.source_name}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-800 dark:text-amber-300 border border-amber-500/25">
                      {history.is_direct_station_measurement ? 'Station Sensor' : 'Gridded Model — Not Station Sensor'}
                    </span>
                    <span className="text-slate-600 dark:text-slate-300">
                      {`${history.date_range?.start} to ${history.date_range?.end} (${history.observation_count} days)`}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {(['30d', '90d', 'all'] as HistoricalWindow[]).map((win) => (
                      <button
                        key={win}
                        type="button"
                        onClick={() => setWindowRange(win)}
                        className={`px-2 py-1 rounded text-[10px] font-black uppercase cursor-pointer ${
                          windowRange === win
                            ? 'bg-slate-900 text-white dark:bg-emerald-600'
                            : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-white/10'
                        }`}
                      >
                        {win === 'all' ? 'All' : `Last ${win.toUpperCase()}`}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600 dark:text-slate-400">
                  <span>
                    {history.market_name || history.canonical_market_id}
                    {typeof history.latitude === 'number' && typeof history.longitude === 'number'
                      ? ` (${history.latitude.toFixed(4)}, ${history.longitude.toFixed(4)})`
                      : ''}{' '}
                    • <strong>{history.coordinate_source || 'none'}</strong>:{' '}
                    {history.coordinate_disclosure}
                  </span>
                  {fullPage && (hasHumidity || hasWind || hasRootWetness) && (
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => setMetricGroup('temp_rain')}
                        className={`px-2.5 py-1 rounded-md text-[10px] font-black uppercase cursor-pointer ${
                          metricGroup === 'temp_rain'
                            ? 'bg-emerald-600 text-white'
                            : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-white/10'
                        }`}
                      >
                        Temp &amp; Rainfall
                      </button>
                      <button
                        type="button"
                        onClick={() => setMetricGroup('moisture_wind')}
                        className={`px-2.5 py-1 rounded-md text-[10px] font-black uppercase cursor-pointer ${
                          metricGroup === 'moisture_wind'
                            ? 'bg-emerald-600 text-white'
                            : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-white/10'
                        }`}
                      >
                        Humidity, Wind &amp; Soil
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {(!fullPage || metricGroup === 'temp_rain') ? (
                <div className={`grid gap-4 ${fullPage ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'}`}>
                  {/* Historical Temperature */}
                  <div className="p-3 sm:p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2 min-w-0">
                    <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                      <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100 break-words">
                        Historical Daily Temperature (°C)
                      </p>
                      <div className="flex flex-wrap items-center gap-2 text-[10px] font-bold text-slate-600 dark:text-slate-300 shrink-0">
                        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-500 inline-block" /> Max</span>
                        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500 inline-block" /> Mean</span>
                        <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-400 inline-block" /> Min</span>
                      </div>
                    </div>
                    <div style={{ width: '100%', height: chartHeight }}>
                      <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                        <LineChart data={slicedHistory} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                          <XAxis dataKey="date" minTickGap={26} tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}°C`} />
                          <Tooltip
                            contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }}
                            formatter={(val: any, name: any) => [val != null ? `${val} °C` : 'Missing', name]}
                          />
                          <Line isAnimationActive={false} type="monotone" dataKey="temp_max_c" name="Max Temp (°C)" stroke="#f59e0b" strokeWidth={1.8} dot={false} connectNulls={false} />
                          <Line isAnimationActive={false} type="monotone" dataKey="temp_avg_c" name="Mean Temp (°C)" stroke="#10b981" strokeWidth={2.2} dot={false} connectNulls={false} />
                          <Line isAnimationActive={false} type="monotone" dataKey="temp_min_c" name="Min Temp (°C)" stroke="#38bdf8" strokeWidth={1.8} dot={false} connectNulls={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Historical Rainfall */}
                  <div className="p-3 sm:p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2 min-w-0">
                    <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                      <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100 break-words">
                        Historical Daily Rainfall (mm/day)
                      </p>
                      <span className="text-[10px] font-bold text-sky-600 dark:text-sky-400 shrink-0">PRECTOTCORR</span>
                    </div>
                    <div style={{ width: '100%', height: chartHeight }}>
                      <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                        <BarChart data={slicedHistory} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                          <XAxis dataKey="date" minTickGap={26} tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}mm`} />
                          <Tooltip
                            contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }}
                            formatter={(val: any) => [val != null ? `${val} mm/day` : 'Missing', 'Rainfall']}
                          />
                          <Bar isAnimationActive={false} dataKey="rainfall_mm" name="Rainfall (mm/day)" fill="#0ea5e9" radius={[3, 3, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {/* Humidity & Wind */}
                  <div className="p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2">
                    <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                      Relative Humidity (%) &amp; Wind Speed (m/s)
                    </p>
                    <div style={{ width: '100%', height: chartHeight }}>
                      <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                        <ComposedChart data={slicedHistory} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                          <XAxis dataKey="date" minTickGap={26} tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                          <YAxis yAxisId="hum" tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}%`} />
                          <YAxis yAxisId="wind" orientation="right" tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}m/s`} />
                          <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }} />
                          <Line isAnimationActive={false} yAxisId="hum" type="monotone" dataKey="humidity_pct" name="Humidity (%)" stroke="#10b981" strokeWidth={2} dot={false} connectNulls={false} />
                          <Line isAnimationActive={false} yAxisId="wind" type="monotone" dataKey="wind_ms" name="Wind (m/s)" stroke="#f59e0b" strokeWidth={1.8} dot={false} connectNulls={false} />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Root-Zone Wetness */}
                  <div className="p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2">
                    <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                      Root-Zone Soil Wetness (GWETROOT, 0–1 Index)
                    </p>
                    <div style={{ width: '100%', height: chartHeight }}>
                      <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                        <LineChart data={slicedHistory} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                          <XAxis dataKey="date" minTickGap={26} tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                          <YAxis domain={[0, 1]} tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                          <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }} />
                          <Line isAnimationActive={false} type="monotone" dataKey="root_wetness" name="Root Wetness (0–1)" stroke="#8b5cf6" strokeWidth={2.2} dot={false} connectNulls={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          {isDemo ? (
            <div className="p-4 rounded-2xl border border-amber-500/30 bg-amber-500/10 text-xs text-amber-800 dark:text-amber-300 space-y-1">
              <p className="font-black uppercase tracking-wider">Demo Simulation Mode</p>
              <p>Synthetic demo mode does not plot Open-Meteo 7-day forecast charts. Switch to Live mode to query Open-Meteo.</p>
            </div>
          ) : !isLiveForecastReady ? (
            <div className="p-4 rounded-2xl border border-amber-500/30 bg-amber-500/10 text-xs text-amber-800 dark:text-amber-300 space-y-1">
              <p className="font-black uppercase tracking-wider">Live 7-Day Forecast Unavailable</p>
              <p>
                {weather.forecast_error ||
                  'Live Open-Meteo 7-day forecast data could not be retrieved. Synthetic fallback values are never plotted as verified forecast curves.'}
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="p-3.5 rounded-2xl bg-sky-50/80 dark:bg-sky-950/30 border border-sky-200 dark:border-sky-500/25 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-sky-600 text-white text-[10px] font-black uppercase">
                    7-Day Forecast • Open-Meteo
                  </span>
                  <span className="text-slate-700 dark:text-slate-300 font-semibold">
                    {weather.location}
                    {typeof weather.resolved_latitude === 'number' && typeof weather.resolved_longitude === 'number'
                      ? ` (${weather.resolved_latitude}, ${weather.resolved_longitude})`
                      : ''}
                    {weather.coordinate_source ? ` • Coord: ${weather.coordinate_source}` : ''}
                    {weather.timezone ? ` • TZ: ${weather.timezone}` : ''}
                  </span>
                </div>
                <span className="text-[10px] font-bold text-slate-600 dark:text-slate-400 flex items-center gap-1">
                  <Calendar size={11} /> Retrieved: {weather.last_updated || weather.as_of_date}
                </span>
              </div>

              <div className={`grid gap-4 ${fullPage ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'}`}>
                <div className="p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2">
                  <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                    7-Day Forecast High / Low Temperature (°C)
                  </p>
                  <div style={{ width: '100%', height: chartHeight }}>
                    <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                      <LineChart data={forecastSeries} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                        <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}°C`} />
                        <Tooltip
                          contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }}
                          formatter={(val: any, name: any) => [val != null ? `${val} °C` : 'N/A', name]}
                        />
                        <Line isAnimationActive={false} type="monotone" dataKey="temp_max_c" name="Forecast High (°C)" stroke="#f59e0b" strokeWidth={2.2} dot={{ r: 3 }} connectNulls={false} />
                        <Line isAnimationActive={false} type="monotone" dataKey="temp_min_c" name="Forecast Low (°C)" stroke="#38bdf8" strokeWidth={2.2} dot={{ r: 3 }} connectNulls={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                      7-Day Forecast Precipitation (mm/day)
                    </p>
                    <CloudRain size={13} className="text-sky-500" />
                  </div>
                  <div style={{ width: '100%', height: chartHeight }}>
                    <ResponsiveContainer width="100%" height={chartHeight} minWidth={0} initialDimension={{ width: 520, height: chartHeight }}>
                      <BarChart data={forecastSeries} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                        <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}mm`} />
                        <Tooltip
                          contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 11, color: '#f8fafc' }}
                          formatter={(val: any) => [val != null ? `${val} mm/day` : 'N/A', 'Forecast Rain']}
                        />
                        <Bar isAnimationActive={false} dataKey="precipitation_mm" name="Forecast Precipitation (mm/day)" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
                {forecastSeries.map((day) => (
                  <div
                    key={day.date}
                    className="p-2.5 rounded-xl bg-white/75 dark:bg-slate-900/50 border border-slate-200 dark:border-white/10 text-center space-y-0.5"
                  >
                    <p className="text-[10px] font-black text-slate-700 dark:text-slate-300">{day.date.slice(5)}</p>
                    <p className="text-[10px] font-bold text-emerald-700 dark:text-emerald-400 truncate">{day.condition}</p>
                    <p className="text-[11px] font-black text-slate-900 dark:text-white">
                      {day.temp_max_c != null ? `${day.temp_max_c}°` : '–'} / {day.temp_min_c != null ? `${day.temp_min_c}°` : '–'}
                    </p>
                    <p className="text-[10px] text-sky-700 dark:text-sky-400 font-semibold">
                      {day.precipitation_mm != null ? `${day.precipitation_mm} mm` : '–'}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default WeatherGraphs;
