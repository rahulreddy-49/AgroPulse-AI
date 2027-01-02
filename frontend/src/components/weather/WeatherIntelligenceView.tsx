import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BookmarkCheck,
  Calendar,
  CloudRain,
  Compass,
  Droplets,
  Info,
  MapPin,
  Navigation,
  RefreshCw,
  Satellite,
  ShieldAlert,
  Sparkles,
  Sun,
  Sunrise,
  Sunset,
  Thermometer,
  Wind,
} from 'lucide-react';
import { fetchWeatherHistory, getAdvice, getWeather } from '../../api/service';
import { fetchWorkspaceOverview } from '../../api/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useShell } from '../../context/ShellContext';
import { useTheme } from '../../context/ThemeContext';
import type { SavedMarketItem } from '../../types/workspace';
import { formatIndianNumber } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import type { WeatherHistoryResponse, WeatherResult } from '../../utils/provenance';
import { WeatherConditionIcon } from '../../utils/weatherIcons';
import LocationSelector from '../LocationSelector';
import WeatherGraphs from '../WeatherGraphs';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FormField,
  KpiCard,
  LoadingState,
  PageHeader,
  TabBar,
} from '../ui';
import {
  buildWeatherCacheKey,
  deriveActiveWeatherBanners,
  deriveConservativeWeatherAwareness,
  evaluateLiveWeatherPayload,
  inspectProviderFieldAvailability,
  NASA_POWER_SOURCE_DESCRIPTION,
  summarizeNasaPowerHistory,
  type InMemoryWeatherCacheRecord,
  type LiveWeatherEvaluationResult,
} from './weatherIntelligenceHelpers';

export type WeatherViewTab = 'overview' | 'forecast' | 'historical';

export interface WeatherIntelligenceViewProps {
  initialTab?: WeatherViewTab;
}

interface VerifiedHistoricalPreset {
  canonicalMarketId: string;
  label: string;
  locationName: string;
  state: string;
  district: string;
  lat: number;
  lng: number;
  daysAvailable: number;
}

const VERIFIED_NASA_POWER_PRESETS: readonly VerifiedHistoricalPreset[] = [
  {
    canonicalMarketId: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
    label: 'Nizamabad Turmeric Yard (410d)',
    locationName: 'Nizamabad',
    state: 'Telangana',
    district: 'Nizamabad',
    lat: 18.6725,
    lng: 78.0941,
    daysAvailable: 410,
  },
  {
    canonicalMarketId: 'IN_AGMARKNET_punjab_fazilka_abohar_apmc',
    label: 'Abohar APMC (410d)',
    locationName: 'Abohar',
    state: 'Punjab',
    district: 'Fazilka',
    lat: 30.1445,
    lng: 74.1995,
    daysAvailable: 410,
  },
  {
    canonicalMarketId: 'IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc',
    label: 'Nawanshahar APMC (410d)',
    locationName: 'Nawanshahar',
    state: 'Punjab',
    district: 'SBS Nagar',
    lat: 31.1249,
    lng: 76.1191,
    daysAvailable: 410,
  },
  {
    canonicalMarketId: 'india_maharashtra_pune_baramati-apmc',
    label: 'Baramati APMC (14d)',
    locationName: 'Baramati',
    state: 'Maharashtra',
    district: 'Pune',
    lat: 18.1517,
    lng: 74.5777,
    daysAvailable: 14,
  },
  {
    canonicalMarketId: 'india_maharashtra_solapur_solapur-apmc',
    label: 'Solapur APMC (14d)',
    locationName: 'Solapur',
    state: 'Maharashtra',
    district: 'Solapur',
    lat: 17.6599,
    lng: 75.9064,
    daysAvailable: 14,
  },
  {
    canonicalMarketId: 'india_maharashtra_nagpur_kalamna-market-yard',
    label: 'Kalamna Market Yard (14d)',
    locationName: 'Nagpur',
    state: 'Maharashtra',
    district: 'Nagpur',
    lat: 21.1458,
    lng: 79.0882,
    daysAvailable: 14,
  },
  {
    canonicalMarketId: 'india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi',
    label: 'Karond Mandi Bhopal (14d)',
    locationName: 'Bhopal',
    state: 'Madhya Pradesh',
    district: 'Bhopal',
    lat: 23.2599,
    lng: 77.4126,
    daysAvailable: 14,
  },
];

interface SelectedWeatherContext {
  locationQuery: string;
  displayLabel: string;
  country: string;
  state: string;
  district: string;
  market: string;
  lat: number | null;
  lng: number | null;
  coordinateSource: string | null;
  canonicalMarketId: string | null;
}

function renderAdviceParagraphs(text: string): React.ReactNode {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, i) => (
      <span key={i} className="block">
        {line.replace(/\*\*/g, '')}
      </span>
    ));
}

export const WeatherIntelligenceView: React.FC<WeatherIntelligenceViewProps> = ({
  initialTab = 'overview',
}) => {
  const { isAuthenticated } = useAuth();
  const { isMobileAppShell } = useShell();
  const { isDarkMode } = useTheme();

  const [activeTab, setActiveTab] = useState<WeatherViewTab>(initialTab);
  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  const [contextLoc, setContextLoc] = useState<SelectedWeatherContext>({
    locationQuery: 'Nizamabad',
    displayLabel: 'Nizamabad, Telangana (Nizamabad Turmeric Yard)',
    country: 'India',
    state: 'Telangana',
    district: 'Nizamabad',
    market: 'Nizamabad Turmeric Yard',
    lat: 18.6725,
    lng: 78.0941,
    coordinateSource: 'verified_market_coordinates',
    canonicalMarketId: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
  });

  // Live weather + timestamp / cache state
  const liveCacheRef = useRef<Map<string, InMemoryWeatherCacheRecord>>(new Map());
  const weatherAbortRef = useRef<AbortController | null>(null);
  const [weatherLoading, setWeatherLoading] = useState(true);
  const [weatherEval, setWeatherEval] = useState<LiveWeatherEvaluationResult | null>(null);

  // Separate /advice state (never merged silently with deterministic awareness)
  const [adviceLoading, setAdviceLoading] = useState(false);
  const [adviceError, setAdviceError] = useState<string | null>(null);
  const [adviceData, setAdviceData] = useState<{
    advice: string;
    risk_indicator: string;
    best_crop: string;
    profit_estimation: string;
    ai_insight?: string | null;
    gemini_insight?: string | null;
    provenance_note?: string;
    best_crop_method?: string;
  } | null>(null);

  // Geolocation state
  const [geoBusy, setGeoBusy] = useState(false);
  const [geoNotice, setGeoNotice] = useState<{ tone: 'info' | 'warning'; text: string } | null>(null);

  // Saved farm mandis from /workspace/overview (when signed in)
  const [savedMarkets, setSavedMarkets] = useState<SavedMarketItem[]>([]);

  // Historical climate state (NASA POWER via /weather/history)
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyData, setHistoryData] = useState<WeatherHistoryResponse | null>(null);
  const [dateFromInput, setDateFromInput] = useState('');
  const [dateToInput, setDateToInput] = useState('');
  const [appliedDateRange, setAppliedDateRange] = useState<{ from?: string; to?: string }>({});

  useEffect(() => {
    if (!isAuthenticated) {
      setSavedMarkets([]);
      return;
    }
    const controller = new AbortController();
    fetchWorkspaceOverview(controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setSavedMarkets(res.saved_markets ?? []);
        }
      })
      .catch(() => {
        // Optional saved context — do not block weather loading
      });
    return () => controller.abort();
  }, [isAuthenticated]);

  const loadWeatherAndAdvice = useCallback(async () => {
    weatherAbortRef.current?.abort();
    const controller = new AbortController();
    weatherAbortRef.current = controller;

    const cacheKey = buildWeatherCacheKey(contextLoc.locationQuery, contextLoc.lat, contextLoc.lng);
    setWeatherLoading(true);
    setAdviceLoading(true);
    setAdviceError(null);

    try {
      const wx: WeatherResult = await getWeather(contextLoc.locationQuery, {
        lat: contextLoc.lat,
        lng: contextLoc.lng,
        coordinateSource: contextLoc.coordinateSource,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;

      const evaluated = evaluateLiveWeatherPayload(wx, cacheKey, liveCacheRef.current);
      setWeatherEval(evaluated);

      if (evaluated.mode === 'live') {
        try {
          const adv = await getAdvice(contextLoc.locationQuery, null, 'Unavailable', controller.signal);
          if (!controller.signal.aborted) {
            setAdviceData(adv);
          }
        } catch (err: any) {
          if (!isRequestCancellation(err)) {
            setAdviceError('AI agricultural advice endpoint temporarily unavailable.');
          }
        } finally {
          if (!controller.signal.aborted) setAdviceLoading(false);
        }
      } else {
        setAdviceData(null);
        setAdviceLoading(false);
      }
    } catch (err: any) {
      if (isRequestCancellation(err)) return;
      const evaluated = evaluateLiveWeatherPayload(null, cacheKey, liveCacheRef.current, {
        errorMessage: err?.message || 'Unable to reach live Open-Meteo provider.',
      });
      setWeatherEval(evaluated);
      setAdviceLoading(false);
    } finally {
      if (!controller.signal.aborted) setWeatherLoading(false);
    }
  }, [contextLoc.locationQuery, contextLoc.lat, contextLoc.lng, contextLoc.coordinateSource]);

  useEffect(() => {
    void loadWeatherAndAdvice();
    return () => weatherAbortRef.current?.abort();
  }, [loadWeatherAndAdvice]);

  const loadHistoricalClimate = useCallback(async () => {
    if (!contextLoc.canonicalMarketId) {
      setHistoryData(null);
      setHistoryError(null);
      setHistoryLoading(false);
      return;
    }
    const controller = new AbortController();
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const res = await fetchWeatherHistory(contextLoc.canonicalMarketId, {
        dateFrom: appliedDateRange.from,
        dateTo: appliedDateRange.to,
        limit: 450,
        signal: controller.signal,
      });
      if (!controller.signal.aborted) {
        setHistoryData(res);
      }
    } catch (err: any) {
      if (!isRequestCancellation(err)) {
        setHistoryError(
          err?.response?.data?.detail || 'Unable to retrieve NASA POWER historical agroclimatology from backend.'
        );
        setHistoryData(null);
      }
    } finally {
      if (!controller.signal.aborted) setHistoryLoading(false);
    }
  }, [contextLoc.canonicalMarketId, appliedDateRange]);

  useEffect(() => {
    void loadHistoricalClimate();
  }, [loadHistoricalClimate]);

  const handleBrowserGeolocation = () => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setGeoNotice({
        tone: 'warning',
        text: 'Browser geolocation is unavailable in this environment. Manual location selection remains active.',
      });
      return;
    }
    setGeoBusy(true);
    setGeoNotice({
      tone: 'info',
      text: 'Requesting temporary browser location permission strictly for Open-Meteo coordinates (never persisted)...',
    });
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const roundedLat = Math.round(pos.coords.latitude * 100) / 100;
        const roundedLng = Math.round(pos.coords.longitude * 100) / 100;
        setGeoBusy(false);
        setGeoNotice({
          tone: 'info',
          text: `Temporary device region applied (${roundedLat.toFixed(2)}, ${roundedLng.toFixed(2)}). Historical NASA POWER series require a verified mandi anchor.`,
        });
        setContextLoc((prev) => ({
          ...prev,
          locationQuery: `Device Region (${roundedLat.toFixed(2)}, ${roundedLng.toFixed(2)})`,
          displayLabel: `Device Region (~${roundedLat.toFixed(2)}°, ${roundedLng.toFixed(2)}°)`,
          lat: roundedLat,
          lng: roundedLng,
          coordinateSource: 'browser_geolocation_approx',
          canonicalMarketId: null,
        }));
      },
      (err) => {
        setGeoBusy(false);
        const deniedMsg =
          err.code === err.PERMISSION_DENIED
            ? 'Location permission denied by browser/user. Manual selection preserved cleanly.'
            : 'Unable to determine browser location; manual selection preserved cleanly.';
        setGeoNotice({ tone: 'warning', text: deniedMsg });
      },
      { timeout: 8000, maximumAge: 60000 }
    );
  };

  const activeWeather = weatherEval?.weather ?? null;
  const freshness = weatherEval?.timestampMeta.freshness;
  const awarenessItems = useMemo(
    () =>
      freshness
        ? deriveConservativeWeatherAwareness(
            activeWeather,
            freshness,
            Boolean(weatherEval?.isCachedResponse)
          )
        : [],
    [activeWeather, freshness, weatherEval?.isCachedResponse]
  );
  const activeBanners = useMemo(() => deriveActiveWeatherBanners(awarenessItems), [awarenessItems]);
  const derivedHistorySummary = useMemo(() => summarizeNasaPowerHistory(historyData), [historyData]);
  const fieldContractList = useMemo(() => inspectProviderFieldAvailability(activeWeather), [activeWeather]);

  const todayForecast = activeWeather?.forecast_daily?.[0] ?? null;

  return (
    <div className="space-y-5 min-w-0">
      <PageHeader
        title="Weather & Climate Intelligence"
        subtitle="Open-Meteo current & 7-day forecast telemetry strictly separated from NASA POWER gridded historical climate and AI/deterministic advisories."
        breadcrumbs={[
          { label: 'AgroPulse AI', to: '/' },
          { label: activeTab === 'historical' ? 'Climate History' : 'Weather & Climate' },
        ]}
        heroScene="weather-sky"
        statusBadge={
          freshness
            ? {
                label:
                  weatherEval?.isCachedResponse
                    ? `CACHED (${freshness.ageLabel})`
                    : `${freshness.status} · Open-Meteo`,
                tone:
                  freshness.status === 'FRESH'
                    ? 'verified'
                    : freshness.status === 'RECENT'
                      ? 'info'
                      : freshness.status === 'STALE'
                        ? 'warning'
                        : 'error',
              }
            : { label: 'Loading Telemetry', tone: 'neutral' }
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              iconLeft={<Navigation size={14} />}
              onClick={handleBrowserGeolocation}
              disabled={geoBusy}
            >
              {geoBusy ? 'Locating...' : 'Use Device Region'}
            </Button>
            <Button
              size="sm"
              variant="primary"
              iconLeft={<RefreshCw size={14} className={weatherLoading ? 'animate-spin' : ''} />}
              onClick={() => void loadWeatherAndAdvice()}
              disabled={weatherLoading}
            >
              Refresh Weather
            </Button>
          </div>
        }
      />

      {geoNotice ? (
        <DataStateBanner tone={geoNotice.tone} title="Location Context" detail={geoNotice.text} />
      ) : null}

      {/* Section Navigation */}
      <TabBar
        ariaLabel="Weather and Climate views"
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as WeatherViewTab)}
        items={[
          { id: 'overview', label: 'Overview & Field Awareness', icon: <Sun size={14} /> },
          { id: 'forecast', label: '7-Day Forecast & Charts', count: activeWeather?.forecast_daily?.length ?? 0, icon: <CloudRain size={14} /> },
          { id: 'historical', label: 'NASA POWER Climate History', count: historyData?.observation_count ?? 0, icon: <Satellite size={14} /> },
        ]}
      />

      {/* Provider Error / Cached-Fallback Disclosure Banner */}
      {weatherEval?.providerError ? (
        <DataStateBanner
          tone={weatherEval.isCachedResponse ? 'warning' : 'error'}
          title={
            weatherEval.isCachedResponse
              ? `Live Refresh Failed — Cached Real Observation (${weatherEval.timestampMeta.freshness.ageLabel})`
              : 'Live Open-Meteo Weather Provider Unavailable'
          }
          detail={`${weatherEval.providerError}${
            weatherEval.isCachedResponse && weatherEval.timestampMeta.observationTimestamp
              ? ` Original Open-Meteo observation time: ${weatherEval.timestampMeta.observationTimestamp}.`
              : ''
          }`}
          action={
            <Button size="sm" variant="secondary" onClick={() => void loadWeatherAndAdvice()}>
              Retry Live Weather
            </Button>
          }
        />
      ) : null}

      {activeTab !== 'historical' ? (
        <>
          {/* B. Reference 03 Atmospheric Hero Card + Current KPIs */}
          {weatherLoading && !activeWeather ? (
            <LoadingState rows={5} label={`Fetching live Open-Meteo weather for ${contextLoc.locationQuery}...`} />
          ) : !activeWeather ? (
            <ErrorState
              title="Live Open-Meteo Weather Unavailable"
              message={
                weatherEval?.providerError ||
                'Current Open-Meteo weather could not be retrieved and synthetic fallback readings are strictly suppressed.'
              }
              onRetry={() => void loadWeatherAndAdvice()}
            />
          ) : (
            <div className="space-y-4">
              {/* Atmospheric Hero Panel inspired by Reference 03 */}
              <section
                aria-label="Current Open-Meteo weather hero"
                className="rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-strong)] p-5 sm:p-6 shadow-[var(--ap-shadow-card)] text-white"
                style={{
                  background: isDarkMode
                    ? 'linear-gradient(135deg, #0F172A 0%, #0C4A6E 55%, #115E59 100%)'
                    : 'linear-gradient(135deg, #0284C7 0%, #0369A1 55%, #0F766E 100%)',
                }}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-100">
                      <MapPin size={14} className="shrink-0" />
                      <span className="break-words">{activeWeather.location}</span>
                      {typeof activeWeather.resolved_latitude === 'number' &&
                      typeof activeWeather.resolved_longitude === 'number' ? (
                        <span className="ap-font-mono text-[11px] opacity-90">
                          ({activeWeather.resolved_latitude.toFixed(2)}, {activeWeather.resolved_longitude.toFixed(2)})
                        </span>
                      ) : null}
                    </div>
                    <p className="text-[11px] text-sky-100/90">
                      Obs timestamp: <strong>{weatherEval?.timestampMeta.observationTimestamp || 'Unavailable'}</strong>
                      {' · '}Retrieved: <strong>{weatherEval?.timestampMeta.freshness.ageLabel}</strong>
                      {activeWeather.timezone ? ` · TZ: ${activeWeather.timezone}` : ''}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <span className="rounded-full bg-white/15 border border-white/25 px-3 py-1 text-[11px] font-bold uppercase tracking-wider">
                      {weatherEval?.isCachedResponse ? 'CACHED REAL OBS' : 'OPEN-METEO'}
                    </span>
                    <span className="rounded-full bg-emerald-500/25 border border-emerald-200/40 px-3 py-1 text-[11px] font-bold uppercase tracking-wider">
                      {freshness?.status}
                    </span>
                  </div>
                </div>

                <div className="mt-5 grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
                  <div className="lg:col-span-5 flex items-center gap-4 min-w-0">
                    <div className="p-3 rounded-2xl bg-white/15 border border-white/25 shrink-0">
                      <WeatherConditionIcon
                        weatherCode={todayForecast?.weather_code ?? null}
                        conditionIcon={activeWeather.condition_icon}
                        condition={activeWeather.condition}
                      />
                    </div>
                    <div className="min-w-0">
                      <div className="ap-font-mono text-4xl sm:text-5xl font-bold tracking-tight leading-none">
                        {Math.round(activeWeather.temperature)}°C
                      </div>
                      <p className="mt-1.5 text-sm sm:text-base font-semibold text-sky-50 break-words">
                        {activeWeather.condition}
                      </p>
                    </div>
                  </div>

                  <div className="lg:col-span-7 grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    {[
                      { label: 'Wind Speed', val: `${activeWeather.wind_speed.toFixed(1)} km/h`, icon: <Wind size={14} /> },
                      { label: 'Humidity', val: `${Math.round(activeWeather.humidity)}%`, icon: <Droplets size={14} /> },
                      { label: 'Today Rain', val: `${activeWeather.rainfall_forecast.toFixed(1)} mm`, icon: <CloudRain size={14} /> },
                      { label: 'Max UV', val: `${activeWeather.uv_index ?? 'N/A'}`, icon: <Sun size={14} /> },
                    ].map((pill) => (
                      <div
                        key={pill.label}
                        className="rounded-xl bg-white/10 border border-white/20 px-3 py-2.5 backdrop-blur-sm min-w-0"
                      >
                        <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-sky-100/85">
                          {pill.icon}
                          <span>{pill.label}</span>
                        </div>
                        <div className="ap-font-mono mt-1 text-sm sm:text-base font-bold break-words">{pill.val}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-white/20 flex flex-wrap items-center justify-between gap-3 text-xs text-sky-100/95">
                  <div className="flex flex-wrap items-center gap-4">
                    <span className="inline-flex items-center gap-1.5">
                      <Sunrise size={14} /> Sunrise: <strong>{activeWeather.sunrise}</strong>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <Sunset size={14} /> Sunset: <strong>{activeWeather.sunset}</strong>
                    </span>
                    {todayForecast ? (
                      <span className="inline-flex items-center gap-1.5">
                        <Thermometer size={14} /> Today Max/Min:{' '}
                        <strong>
                          {todayForecast.temp_max_c ?? '–'}° / {todayForecast.temp_min_c ?? '–'}°C
                        </strong>
                      </span>
                    ) : null}
                  </div>
                  <span className="text-[11px] opacity-90">
                    Coord source: {activeWeather.coordinate_source || 'open_meteo_geocoding'} · Feels-like &amp; pressure not in current schema
                  </span>
                </div>
              </section>

              {/* C. Conditional Threshold-Backed Awareness Banners (Never empty filler alerts) */}
              {activeBanners.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {activeBanners.map((b) => (
                    <DataStateBanner key={b.id} tone={b.tone} title={b.title} detail={b.detail} />
                  ))}
                </div>
              ) : null}

              {/* D. Reference 03 4-Card KPI Summary */}
              <section aria-label="Weather metrics summary" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
                <KpiCard
                  title="Ambient Air Temp"
                  value={`${activeWeather.temperature.toFixed(1)}°C`}
                  caption={`Observed ${weatherEval?.timestampMeta.observationTimestamp || 'latest'}`}
                  provenance={{ label: 'Open-Meteo Current', tone: 'verified' }}
                  icon={<Thermometer size={16} />}
                  tone="orange"
                />
                <KpiCard
                  title="Relative Humidity"
                  value={`${Math.round(activeWeather.humidity)}%`}
                  caption="2m atmospheric moisture"
                  provenance={{ label: 'Open-Meteo Current', tone: 'info' }}
                  icon={<Droplets size={16} />}
                  tone="teal"
                />
                <KpiCard
                  title="Surface Wind Speed"
                  value={`${activeWeather.wind_speed.toFixed(1)} km/h`}
                  caption="Direction degrees unavailable"
                  provenance={{ label: 'Open-Meteo 10m', tone: 'neutral' }}
                  icon={<Wind size={16} />}
                  tone="blue"
                />
                <KpiCard
                  title="Day-0 Rainfall Sum"
                  value={`${activeWeather.rainfall_forecast.toFixed(1)} mm`}
                  caption={`Valid: ${todayForecast?.date || 'Today'} (prob % unavailable)`}
                  provenance={{ label: 'Gridded NWP Est.', tone: 'illustrative' }}
                  icon={<CloudRain size={16} />}
                  tone="violet"
                />
              </section>
            </div>
          )}
        </>
      ) : null}

      {/* A. Location Selector, Saved Mandis & 7 Verified Historical Anchors */}
      <Card
        title="Location & Verified Anchor Selector"
        subtitle={`Active focus: ${contextLoc.displayLabel}`}
        badge={
          <Badge tone={contextLoc.canonicalMarketId ? 'verified' : 'info'}>
            {contextLoc.canonicalMarketId ? 'NASA POWER Anchor' : 'Open-Meteo Coordinate Focus'}
          </Badge>
        }
      >
        <div className="space-y-4">
          <LocationSelector
            isDarkMode={isDarkMode}
            idPrefix="weather-intel-loc"
            currentLocation={{
              country: contextLoc.country,
              state: contextLoc.state,
              district: contextLoc.district,
              market: contextLoc.market,
              lat: contextLoc.lat ?? undefined,
              lng: contextLoc.lng ?? undefined,
            }}
            onLocationChange={(loc) => {
              const matchedPreset = VERIFIED_NASA_POWER_PRESETS.find(
                (p) =>
                  p.locationName.toLowerCase() === loc.district.toLowerCase() ||
                  loc.market.toLowerCase().includes(p.locationName.toLowerCase())
              );
              setGeoNotice(null);
              setContextLoc({
                locationQuery: loc.district || loc.market || loc.state,
                displayLabel: `${loc.market || loc.district}, ${loc.state}`,
                country: loc.country,
                state: loc.state,
                district: loc.district,
                market: loc.market,
                lat: loc.lat ?? null,
                lng: loc.lng ?? null,
                coordinateSource: loc.lat != null ? 'district_centroid' : 'open_meteo_geocoding',
                canonicalMarketId: matchedPreset?.canonicalMarketId ?? null,
              });
            }}
          />

          <div className="space-y-1.5">
            <p className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
              Verified NASA POWER Historical Market Anchors (7 Covered Mandis):
            </p>
            <div className={isMobileAppShell ? 'flex gap-2 overflow-x-auto pb-1 no-scrollbar' : 'flex flex-wrap gap-1.5'}>
              {VERIFIED_NASA_POWER_PRESETS.map((preset) => {
                const selected = contextLoc.canonicalMarketId === preset.canonicalMarketId;
                return (
                  <button
                    key={preset.canonicalMarketId}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => {
                      setGeoNotice(null);
                      setContextLoc({
                        locationQuery: preset.locationName,
                        displayLabel: `${preset.locationName}, ${preset.state} (${preset.label.split(' (')[0]})`,
                        country: 'India',
                        state: preset.state,
                        district: preset.district,
                        market: preset.label.split(' (')[0],
                        lat: preset.lat,
                        lng: preset.lng,
                        coordinateSource: 'verified_market_coordinates',
                        canonicalMarketId: preset.canonicalMarketId,
                      });
                    }}
                    className={`min-h-[38px] shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold cursor-pointer transition-colors ${
                      selected
                        ? 'bg-[var(--ap-accent-teal)] text-[var(--ap-text-inverse)] border-transparent'
                        : 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border-[var(--ap-border-subtle)] hover:text-[var(--ap-text-primary)]'
                    }`}
                  >
                    <MapPin size={12} />
                    <span>{preset.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {savedMarkets.length > 0 ? (
            <div className="pt-2 border-t border-[var(--ap-border-subtle)] space-y-1.5">
              <p className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)] flex items-center gap-1.5">
                <BookmarkCheck size={12} /> Saved Workspace Mandis:
              </p>
              <div className="flex flex-wrap gap-1.5">
                {savedMarkets.map((sm) => {
                  const selected = contextLoc.canonicalMarketId === sm.canonical_market_id;
                  return (
                    <button
                      key={sm.id}
                      type="button"
                      onClick={() => {
                        setGeoNotice(null);
                        setContextLoc({
                          locationQuery: sm.market.district || sm.market.market_name,
                          displayLabel: `${sm.market.market_name}, ${sm.market.state}`,
                          country: sm.market.country_iso2 === 'IN' ? 'India' : sm.market.country_iso2,
                          state: sm.market.state,
                          district: sm.market.district,
                          market: sm.market.market_name,
                          lat: sm.market.lat,
                          lng: sm.market.lng,
                          coordinateSource: sm.market.coordinates_verified ? 'verified_market_coordinates' : 'open_meteo_geocoding',
                          canonicalMarketId: sm.canonical_market_id,
                        });
                      }}
                      className={`min-h-[38px] inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] border px-3 py-1 text-xs font-semibold cursor-pointer ${
                        selected
                          ? 'bg-[var(--ap-accent-teal-soft)] border-[var(--ap-accent-teal)] text-[var(--ap-accent-teal)]'
                          : 'bg-[var(--ap-bg-subtle)] border-[var(--ap-border-subtle)] text-[var(--ap-text-secondary)]'
                      }`}
                    >
                      {sm.market.market_name} ({sm.market.state})
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}
        </div>
      </Card>

      {/* E. Hourly Forecast Unavailable Disclosure & 7-Day Daily Forecast */}
      {(activeTab === 'overview' || activeTab === 'forecast') ? (
        <div className="space-y-4">
          <DataStateBanner
            tone="info"
            title="Hourly Forecast Breakdown Unavailable Under Current Provider Contract"
            detail="GET /weather queries Open-Meteo current observations and 7-day daily summaries only. Hourly weather cards are intentionally omitted rather than interpolated or simulated."
          />

          <Card
            title="7-Day Open-Meteo Daily Forecast"
            subtitle={
              weatherEval?.timestampMeta.forecastValidStart
                ? `Valid dates: ${weatherEval.timestampMeta.forecastValidStart} to ${weatherEval.timestampMeta.forecastValidEnd} (${weatherEval.timestampMeta.timezone || 'local TZ'}) · Retrieval age: ${weatherEval.timestampMeta.freshness.ageLabel}`
                : 'Live Open-Meteo 7-day daily forecast breakdown'
            }
            badge={
              <Badge tone={activeWeather?.forecast_daily?.length ? 'info' : 'warning'}>
                {activeWeather?.forecast_daily?.length ? `${activeWeather.forecast_daily.length}-Day Open-Meteo` : 'Forecast Unavailable'}
              </Badge>
            }
          >
            {!activeWeather || !activeWeather.forecast_daily || activeWeather.forecast_daily.length === 0 ? (
              <EmptyState
                title="7-Day Daily Forecast Unavailable"
                description={
                  activeWeather?.forecast_error ||
                  weatherEval?.providerError ||
                  'Open-Meteo did not return 7-day forecast slices. Synthetic daily rows are never substituted.'
                }
                action={
                  <Button size="sm" variant="secondary" onClick={() => void loadWeatherAndAdvice()}>
                    Retry Forecast Fetch
                  </Button>
                }
              />
            ) : (
              <div
                className={
                  isMobileAppShell
                    ? 'flex gap-2.5 overflow-x-auto pb-2 no-scrollbar'
                    : 'flex sm:grid sm:grid-cols-4 lg:grid-cols-7 gap-2.5 overflow-x-auto pb-1 sm:pb-0'
                }
              >
                {activeWeather.forecast_daily.map((day) => (
                  <article
                    key={day.date}
                    className="min-w-[132px] sm:min-w-0 shrink-0 sm:shrink rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-col justify-between gap-2 text-center"
                  >
                    <div className="text-[11px] font-bold text-[var(--ap-text-primary)]">{day.date}</div>
                    <div className="flex justify-center">
                      <WeatherConditionIcon weatherCode={day.weather_code ?? null} condition={day.condition} />
                    </div>
                    <div className="text-[11px] font-semibold text-[var(--ap-text-secondary)] truncate">{day.condition}</div>
                    <div className="ap-font-mono text-xs font-bold text-[var(--ap-text-primary)]">
                      {day.temp_max_c != null ? `${day.temp_max_c}°` : '–'} / {day.temp_min_c != null ? `${day.temp_min_c}°` : '–'}
                    </div>
                    <div className="text-[11px] font-semibold text-[var(--ap-accent-blue)]">
                      {day.precipitation_mm != null ? `${day.precipitation_mm} mm` : '–'}
                    </div>
                    <div className="text-[10px] text-[var(--ap-text-muted)]">
                      UV Max: {day.uv_index_max ?? '–'}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </Card>

          {/* Reuse existing verified WeatherGraphs for Temperature/Precipitation Forecast & History */}
          {activeWeather ? (
            <Card
              title="Interactive Weather & Agroclimatology Charts"
              subtitle="Separated Open-Meteo 7-day forecast charts and NASA POWER historical curves (connectNulls=false)"
              badge={<Badge tone="neutral">Reused Validated Charts</Badge>}
            >
              <WeatherGraphs
                history={historyData}
                historyLoading={historyLoading}
                historyError={historyError}
                canonicalMarketId={contextLoc.canonicalMarketId}
                marketName={contextLoc.market}
                weather={activeWeather}
                isDemo={false}
                fullPage
              />
            </Card>
          ) : null}
        </div>
      ) : null}

      {/* F. NASA POWER Historical Climate Section */}
      {activeTab === 'historical' ? (
        <div className="space-y-4">
          <DataStateBanner
            tone="info"
            title={NASA_POWER_SOURCE_DESCRIPTION}
            detail={`Historical climate datasets cover ${VERIFIED_NASA_POWER_PRESETS.length} verified market anchors only (not all global locations). Values come from NASA POWER gridded agroclimatology and are never local rain gauges.`}
          />

          <Card
            title="Historical Date Window Controls (/weather/history)"
            subtitle={`Canonical anchor: ${contextLoc.canonicalMarketId || 'None selected (pick one of the 7 anchors above)'}`}
            badge={<Badge tone={historyData && historyData.observation_count > 0 ? 'verified' : 'warning'}>NASA POWER Daily</Badge>}
          >
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
              <FormField
                id="climate-date-from"
                label="Date From (Optional)"
                inputProps={{
                  type: 'date',
                  value: dateFromInput,
                  onChange: (e) => setDateFromInput(e.target.value),
                }}
              />
              <FormField
                id="climate-date-to"
                label="Date To (Optional)"
                inputProps={{
                  type: 'date',
                  value: dateToInput,
                  onChange: (e) => setDateToInput(e.target.value),
                }}
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  iconLeft={<Calendar size={14} />}
                  onClick={() =>
                    setAppliedDateRange({
                      from: dateFromInput.trim() || undefined,
                      to: dateToInput.trim() || undefined,
                    })
                  }
                  disabled={!contextLoc.canonicalMarketId || historyLoading}
                >
                  Apply Range
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setDateFromInput('');
                    setDateToInput('');
                    setAppliedDateRange({});
                  }}
                >
                  Reset Full Anchor
                </Button>
              </div>
            </div>
          </Card>

          {!contextLoc.canonicalMarketId ? (
            <EmptyState
              title="No Historical Climate Anchor Linked to Current Selection"
              description="NASA POWER daily observations exist only for the 7 verified Indian agricultural market anchors. Select Nizamabad, Abohar, or Nawanshahar above to inspect 410-day gridded series."
              action={
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    const p = VERIFIED_NASA_POWER_PRESETS[0];
                    setContextLoc({
                      locationQuery: p.locationName,
                      displayLabel: `${p.locationName}, ${p.state}`,
                      country: 'India',
                      state: p.state,
                      district: p.district,
                      market: 'Nizamabad Turmeric Yard',
                      lat: p.lat,
                      lng: p.lng,
                      coordinateSource: 'verified_market_coordinates',
                      canonicalMarketId: p.canonicalMarketId,
                    });
                  }}
                >
                  Load Nizamabad Anchor (410 days)
                </Button>
              }
            />
          ) : historyLoading ? (
            <LoadingState rows={4} label="Fetching NASA POWER gridded agroclimatology..." />
          ) : historyError ? (
            <ErrorState message={historyError} onRetry={() => void loadHistoricalClimate()} />
          ) : !historyData || historyData.daily_series.length === 0 ? (
            <EmptyState
              title="No Historical Observations in Selected Date Window"
              description={historyData?.empty_reason || 'Adjust your date filter or reset to load full available anchor coverage.'}
            />
          ) : (
            <div className="space-y-4">
              {derivedHistorySummary ? (
                <section aria-label="Derived historical climate summary" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
                  <KpiCard
                    title="Mean Air Temperature"
                    value={derivedHistorySummary.meanTempC != null ? `${derivedHistorySummary.meanTempC}°C` : 'Unavailable'}
                    caption={`Range: ${derivedHistorySummary.minTempC ?? '–'}° to ${derivedHistorySummary.maxTempC ?? '–'}°C`}
                    provenance={{ label: derivedHistorySummary.label, tone: 'illustrative' }}
                    icon={<Thermometer size={16} />}
                    tone="orange"
                  />
                  <KpiCard
                    title="Cumulative Gridded Rain"
                    value={derivedHistorySummary.cumulativeRainfallMm != null ? `${formatIndianNumber(derivedHistorySummary.cumulativeRainfallMm)} mm` : 'Unavailable'}
                    caption={`${derivedHistorySummary.rainyDaysCount} rainy days (>=1 mm) across ${derivedHistorySummary.totalDays}d`}
                    provenance={{ label: 'Derived Gridded Sum', tone: 'illustrative' }}
                    icon={<CloudRain size={16} />}
                    tone="blue"
                  />
                  <KpiCard
                    title="Mean Relative Humidity"
                    value={derivedHistorySummary.meanHumidityPct != null ? `${derivedHistorySummary.meanHumidityPct}%` : 'Unavailable'}
                    caption={`${derivedHistorySummary.dateStart} -> ${derivedHistorySummary.dateEnd}`}
                    provenance={{ label: 'NASA POWER Archive', tone: 'verified' }}
                    icon={<Droplets size={16} />}
                    tone="teal"
                  />
                  <KpiCard
                    title="Mean Root-Zone Wetness"
                    value={derivedHistorySummary.meanRootWetness != null ? `${derivedHistorySummary.meanRootWetness} GWET` : 'Unavailable'}
                    caption="0–1 model index (not in-soil probe)"
                    provenance={{ label: 'Gridded Satellite/Model', tone: 'neutral' }}
                    icon={<Compass size={16} />}
                    tone="violet"
                  />
                </section>
              ) : null}

              {activeWeather ? (
                <Card
                  title="NASA POWER Historical Series Plots"
                  subtitle={`${historyData.source_name} · ${historyData.observation_count} days (${historyData.date_range?.start} to ${historyData.date_range?.end})`}
                  badge={<Badge tone="neutral">Non-Station Gridded</Badge>}
                >
                  <WeatherGraphs
                    history={historyData}
                    historyLoading={historyLoading}
                    historyError={historyError}
                    canonicalMarketId={contextLoc.canonicalMarketId}
                    marketName={contextLoc.market}
                    weather={activeWeather}
                    isDemo={false}
                    fullPage
                  />
                </Card>
              ) : null}
            </div>
          )}
        </div>
      ) : null}

      {/* G. Reference 03 Deterministic Field Operations Awareness vs Separated AI Insights */}
      {activeTab === 'overview' ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {/* Deterministic Operational Awareness */}
          <Card
            title="Weather-Driven Operational Awareness (Deterministic Rules)"
            subtitle="Conservative guidance computed from Open-Meteo metrics only; strictly NOT pesticide authorization or official IMD warnings."
            badge={<Badge tone={freshness?.status === 'FRESH' || freshness?.status === 'RECENT' ? 'info' : 'warning'}>Informational Only</Badge>}
            className="xl:col-span-7"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {awarenessItems.map((item) => {
                const tone =
                  item.level === 'HIGH_CAUTION'
                    ? 'warning'
                    : item.level === 'MODERATE_CAUTION'
                      ? 'info'
                      : item.level === 'INSUFFICIENT_DATA'
                        ? 'error'
                        : 'neutral';
                return (
                  <article
                    key={item.id}
                    className="rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 space-y-2 min-w-0"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="text-xs font-bold text-[var(--ap-text-primary)] break-words">{item.title}</h4>
                      <Badge tone={tone}>{item.statusLabel}</Badge>
                    </div>
                    <p className="ap-font-mono text-xs font-semibold text-[var(--ap-text-primary)] break-words">
                      {item.supportingValue}
                    </p>
                    <p className="text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                      {item.reasoning}
                    </p>
                    <p className="text-[11px] text-[var(--ap-text-muted)] border-t border-[var(--ap-border-subtle)] pt-1.5 break-words">
                      <strong>Source:</strong> {item.sourceLabel} · <strong>Window:</strong> {item.applicableWindow}
                    </p>
                    <p className="text-[11px] text-[var(--ap-status-warning)] break-words">
                      {item.limitation}
                    </p>
                  </article>
                );
              })}
            </div>
          </Card>

          {/* Separated AI Advice Panel + Field Contract */}
          <div className="xl:col-span-5 space-y-4">
            <Card
              title="AI Agricultural Insights (/advice)"
              subtitle="Heuristic crop fit & tactical synthesis — AI-generated, separate from meteorological telemetry and not an official warning."
              badge={<Badge tone="illustrative">AI-Generated Estimate</Badge>}
            >
              {adviceLoading ? (
                <LoadingState rows={3} label="Fetching AI tactical advisory..." />
              ) : adviceError ? (
                <ErrorState message={adviceError} onRetry={() => void loadWeatherAndAdvice()} />
              ) : !adviceData ? (
                <EmptyState
                  title="AI Advisory Suppressed Without Fresh Live Telemetry"
                  description="AI tactical advice runs only alongside verified live Open-Meteo responses."
                />
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
                    <div className="font-bold text-[var(--ap-text-primary)] flex items-center gap-1.5">
                      <ShieldAlert size={14} className="text-[var(--ap-accent-teal)]" />
                      Backend Rule Summary
                    </div>
                    <p className="text-[var(--ap-text-secondary)] leading-relaxed">{adviceData.advice}</p>
                  </div>

                  {adviceData.ai_insight ? (
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-1">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-accent-teal)] flex items-center gap-1.5">
                        <Sparkles size={12} /> AI Tactical Strategy (Groq / Local Fallback)
                      </div>
                      <div className="text-[var(--ap-text-secondary)] space-y-1">{renderAdviceParagraphs(adviceData.ai_insight)}</div>
                    </div>
                  ) : null}

                  {adviceData.gemini_insight ? (
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-1">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-accent-blue)] flex items-center gap-1.5">
                        <Info size={12} /> Agronomic Synthesis (Gemini / Local Fallback)
                      </div>
                      <div className="text-[var(--ap-text-secondary)] space-y-1">{renderAdviceParagraphs(adviceData.gemini_insight)}</div>
                    </div>
                  ) : null}

                  <p className="text-[11px] text-[var(--ap-text-muted)] leading-relaxed">
                    {adviceData.provenance_note || 'AI and heuristic crop outputs are informational estimates, not soil-tested prescriptions or official IMD alerts.'}
                  </p>
                </div>
              )}
            </Card>

            <Card
              title="Provider Capability & Schema Disclosure"
              subtitle="Exact fields verified in current API contracts vs unavailable fields"
              badge={<Badge tone="neutral">Provenance Audit</Badge>}
            >
              <ul className="space-y-1.5 text-xs">
                {fieldContractList.map((f) => (
                  <li
                    key={f.key}
                    className="flex flex-wrap items-start justify-between gap-2 py-1 border-b border-[var(--ap-border-subtle)] last:border-b-0"
                  >
                    <div className="min-w-0 flex-1">
                      <span className="font-semibold text-[var(--ap-text-primary)]">{f.label}</span>
                      {f.reasonIfUnavailable ? (
                        <p className="text-[11px] text-[var(--ap-text-muted)]">{f.reasonIfUnavailable}</p>
                      ) : null}
                    </div>
                    <Badge tone={f.available ? 'verified' : 'warning'}>
                      {f.available ? 'Available' : 'Unavailable'}
                    </Badge>
                  </li>
                ))}
              </ul>
              <div className="mt-3 pt-2 border-t border-[var(--ap-border-subtle)] flex flex-wrap gap-2">
                <Link to="/markets" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
                  Open Market Intelligence
                </Link>
                <Link to="/dashboard?tab=weather" className="text-xs font-bold text-[var(--ap-accent-blue)] underline">
                  View Dashboard Weather Panel
                </Link>
              </div>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default WeatherIntelligenceView;
