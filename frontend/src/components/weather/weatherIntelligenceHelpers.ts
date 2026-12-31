import type {
  ForecastDailyPoint,
  WeatherHistoryPoint,
  WeatherHistoryResponse,
  WeatherResult,
} from '../../utils/provenance';

export type WeatherFreshnessStatus = 'FRESH' | 'RECENT' | 'STALE' | 'UNAVAILABLE';

export interface WeatherFreshnessAssessment {
  status: WeatherFreshnessStatus;
  ageMinutes: number | null;
  ageLabel: string;
  rationale: string;
}

export interface WeatherTimestampMeta {
  observationTimestamp: string | null;
  retrievalTimestampIso: string | null;
  forecastValidStart: string | null;
  forecastValidEnd: string | null;
  forecastDaysCount: number;
  timezone: string | null;
  freshness: WeatherFreshnessAssessment;
}

export interface LiveWeatherEvaluationResult {
  mode: 'live' | 'cached_fallback' | 'unavailable';
  weather: WeatherResult | null;
  timestampMeta: WeatherTimestampMeta;
  providerError: string | null;
  isCachedResponse: boolean;
}

export type AwarenessCautionLevel =
  | 'HIGH_CAUTION'
  | 'MODERATE_CAUTION'
  | 'LOW_WEATHER_CAUTION'
  | 'INSUFFICIENT_DATA';

export interface ConservativeOperationalAwarenessItem {
  id: 'spray_awareness' | 'rainfall_drainage' | 'thermal_stress' | 'humidity_watch';
  title: string;
  statusLabel: string;
  level: AwarenessCautionLevel;
  supportingValue: string;
  applicableWindow: string;
  locationLabel: string;
  sourceLabel: string;
  reasoning: string;
  limitation: string;
  suppressed: boolean;
}

export interface ActiveWeatherAwarenessBanner {
  id: string;
  tone: 'warning' | 'info';
  title: string;
  detail: string;
  supportingValue: string;
  sourceLabel: string;
}

export interface DerivedHistoricalClimateSummary {
  isDerived: true;
  label: string;
  sourceDescription: string;
  totalDays: number;
  validTempDays: number;
  meanTempC: number | null;
  minTempC: number | null;
  maxTempC: number | null;
  cumulativeRainfallMm: number | null;
  rainyDaysCount: number;
  meanHumidityPct: number | null;
  meanRootWetness: number | null;
  dateStart: string | null;
  dateEnd: string | null;
}

export const NASA_POWER_SOURCE_DESCRIPTION =
  'NASA POWER — Gridded Satellite/Model Agroclimatology Data (Not a direct local weather station measurement)';

export const NASA_POWER_VERIFIED_ANCHOR_IDS = new Set<string>([
  'IN_AGMARKNET_punjab_fazilka_abohar_apmc',
  'IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc',
  'india_telangana_nizamabad_nizamabad-turmeric-yard',
  'india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi',
  'india_maharashtra_nagpur_kalamna-market-yard',
  'india_maharashtra_pune_baramati-apmc',
  'india_maharashtra_solapur_solapur-apmc',
]);

export interface WeatherFieldAvailabilityItem {
  key: string;
  label: string;
  available: boolean;
  reasonIfUnavailable?: string;
}

export function buildWeatherCacheKey(
  location: string,
  lat?: number | null,
  lng?: number | null
): string {
  const cleanLoc = (location || 'Hyderabad').trim().toLowerCase();
  const hasCoords = typeof lat === 'number' && Number.isFinite(lat) && typeof lng === 'number' && Number.isFinite(lng);
  return hasCoords ? `${cleanLoc}@${lat.toFixed(4)},${lng.toFixed(4)}` : cleanLoc;
}

export function formatCacheAgeLabel(ageMinutes: number | null): string {
  if (ageMinutes == null || !Number.isFinite(ageMinutes)) return 'Unavailable';
  if (ageMinutes < 1) return 'Just retrieved (<1m ago)';
  if (ageMinutes < 60) return `${Math.round(ageMinutes)}m ago`;
  const hours = Math.floor(ageMinutes / 60);
  const mins = Math.round(ageMinutes % 60);
  return mins > 0 ? `${hours}h ${mins}m ago` : `${hours}h ago`;
}

/**
 * Open-Meteo freshness thresholds:
 * - <= 15m: FRESH (aligns with 10-minute backend TTLCache + upstream forecast cadence)
 * - 16m..120m: RECENT (short operational memory cache window)
 * - > 120m: STALE (exceeds 2h field operations cutoff; suppresses strong awareness guidance)
 */
export function classifyOpenMeteoFreshness(
  retrievalTimestampIso: string | null | undefined,
  now: Date = new Date(),
  isSyntheticOrError: boolean = false
): WeatherFreshnessAssessment {
  if (isSyntheticOrError || !retrievalTimestampIso) {
    return {
      status: 'UNAVAILABLE',
      ageMinutes: null,
      ageLabel: 'Unavailable',
      rationale: 'No verified live Open-Meteo retrieval timestamp is active.',
    };
  }
  const retrievedMs = new Date(retrievalTimestampIso).getTime();
  if (!Number.isFinite(retrievedMs)) {
    return {
      status: 'UNAVAILABLE',
      ageMinutes: null,
      ageLabel: 'Unavailable',
      rationale: 'Invalid retrieval timestamp.',
    };
  }
  const ageMinutes = Math.max(0, (now.getTime() - retrievedMs) / 60000);
  const ageLabel = formatCacheAgeLabel(ageMinutes);
  if (ageMinutes <= 15) {
    return {
      status: 'FRESH',
      ageMinutes,
      ageLabel,
      rationale: 'Retrieved within Open-Meteo 15-minute live window.',
    };
  }
  if (ageMinutes <= 120) {
    return {
      status: 'RECENT',
      ageMinutes,
      ageLabel,
      rationale: 'Retrieved within 2-hour recent window; refresh before time-critical field tasks.',
    };
  }
  return {
    status: 'STALE',
    ageMinutes,
    ageLabel,
    rationale: 'Retrieved over 2 hours ago; actionable operational awareness downgraded.',
  };
}

export function buildWeatherTimestampMeta(
  weather: WeatherResult | null,
  retrievalTimestampIso: string | null,
  now: Date = new Date(),
  isSyntheticOrError: boolean = false
): WeatherTimestampMeta {
  const forecastList: ForecastDailyPoint[] = Array.isArray(weather?.forecast_daily)
    ? weather!.forecast_daily
    : [];
  const forecastValidStart = forecastList.length > 0 ? forecastList[0].date : null;
  const forecastValidEnd = forecastList.length > 0 ? forecastList[forecastList.length - 1].date : null;
  return {
    observationTimestamp: weather?.as_of_date ?? null,
    retrievalTimestampIso,
    forecastValidStart,
    forecastValidEnd,
    forecastDaysCount: forecastList.length,
    timezone: weather?.timezone ?? null,
    freshness: classifyOpenMeteoFreshness(retrievalTimestampIso, now, isSyntheticOrError),
  };
}

export interface InMemoryWeatherCacheRecord {
  weather: WeatherResult;
  retrievedAtIso: string;
}

/**
 * Evaluates a `/weather` API response in Live mode:
 * - Rejects synthetic upstream fallback (`is_synthetic === true` or `source === 'regional-model'`)
 * - Preserves last real response from memory with its ORIGINAL `retrievedAtIso` unchanged
 * - Never fabricates weather readings if no prior real cache exists.
 */
export function evaluateLiveWeatherPayload(
  payload: WeatherResult | null,
  cacheKey: string,
  cacheStore: Map<string, InMemoryWeatherCacheRecord>,
  opts: {
    errorMessage?: string | null;
    now?: Date;
  } = {}
): LiveWeatherEvaluationResult {
  const now = opts.now ?? new Date();
  const isUpstreamFallback =
    !payload ||
    Boolean(opts.errorMessage) ||
    payload.is_synthetic === true ||
    payload.source === 'regional-model' ||
    payload.data_classification === 'SYNTHETIC_DEMO_DATA';

  if (isUpstreamFallback) {
    const providerError =
      opts.errorMessage ||
      payload?.forecast_error ||
      'Live Open-Meteo weather provider is temporarily unavailable. Synthetic fallback readings are suppressed.';
    const cached = cacheStore.get(cacheKey);
    if (cached) {
      return {
        mode: 'cached_fallback',
        weather: cached.weather,
        timestampMeta: buildWeatherTimestampMeta(cached.weather, cached.retrievedAtIso, now, false),
        providerError,
        isCachedResponse: true,
      };
    }
    return {
      mode: 'unavailable',
      weather: null,
      timestampMeta: buildWeatherTimestampMeta(null, null, now, true),
      providerError,
      isCachedResponse: false,
    };
  }

  const existing = cacheStore.get(cacheKey);
  const sameBackendSnapshot =
    existing &&
    existing.weather.last_updated === payload.last_updated &&
    existing.weather.as_of_date === payload.as_of_date;

  const retrievedAtIso = sameBackendSnapshot ? existing.retrievedAtIso : now.toISOString();
  cacheStore.set(cacheKey, { weather: payload, retrievedAtIso });

  return {
    mode: 'live',
    weather: payload,
    timestampMeta: buildWeatherTimestampMeta(payload, retrievedAtIso, now, false),
    providerError: null,
    isCachedResponse: false,
  };
}

/**
 * Generates strictly conservative deterministic agricultural operational awareness
 * from actual live Open-Meteo fields. Never issues spray approvals or guaranteed crop outcomes.
 */
export function deriveConservativeWeatherAwareness(
  weather: WeatherResult | null,
  freshness: WeatherFreshnessAssessment,
  isCachedFallback: boolean = false
): ConservativeOperationalAwarenessItem[] {
  const locationLabel = weather?.location || 'Selected location';
  const obsLabel = weather?.as_of_date ? `Open-Meteo obs (${weather.as_of_date})` : 'Open-Meteo';
  const isStaleOrMissing =
    !weather ||
    weather.is_synthetic === true ||
    freshness.status === 'UNAVAILABLE' ||
    freshness.status === 'STALE' ||
    isCachedFallback;

  if (isStaleOrMissing) {
    const reason = !weather
      ? 'Live Open-Meteo weather data is unavailable for this location.'
      : isCachedFallback
        ? `Showing cached data (${freshness.ageLabel}); live upstream refresh failed.`
        : freshness.status === 'STALE'
          ? `Cached observation is stale (${freshness.ageLabel}); refresh required before acting on weather conditions.`
          : 'Synthetic or incomplete payload cannot support field operational awareness.';

    return [
      {
        id: 'spray_awareness',
        title: 'Spray & Drift Weather Awareness',
        statusLabel: 'Insufficient / Stale Information',
        level: 'INSUFFICIENT_DATA',
        supportingValue: 'Withheld until fresh live reading',
        applicableWindow: 'Current operational check',
        locationLabel,
        sourceLabel: obsLabel,
        reasoning: reason,
        limitation:
          'Informational weather check only; never an authorization to spray. Refresh live weather and verify crop & pesticide label rules.',
        suppressed: true,
      },
      {
        id: 'rainfall_drainage',
        title: 'Rainfall & Drainage Awareness',
        statusLabel: 'Insufficient Information',
        level: 'INSUFFICIENT_DATA',
        supportingValue: 'Unavailable',
        applicableWindow: 'Today precipitation outlook',
        locationLabel,
        sourceLabel: obsLabel,
        reasoning: reason,
        limitation: 'Cannot verify daily rainfall totals without a fresh Open-Meteo response.',
        suppressed: true,
      },
    ];
  }

  const wind = Number.isFinite(weather.wind_speed) ? weather.wind_speed : null;
  const rain = Number.isFinite(weather.rainfall_forecast) ? weather.rainfall_forecast : null;
  const temp = Number.isFinite(weather.temperature) ? weather.temperature : null;
  const humidity = Number.isFinite(weather.humidity) ? weather.humidity : null;

  const items: ConservativeOperationalAwarenessItem[] = [];

  // 1. Conservative Spray & Drift Weather Awareness (NEVER "Safe to Spray")
  if (wind == null || temp == null || humidity == null || rain == null) {
    items.push({
      id: 'spray_awareness',
      title: 'Spray & Drift Weather Awareness',
      statusLabel: 'Insufficient Information',
      level: 'INSUFFICIENT_DATA',
      supportingValue: 'Missing wind, temp, humidity, or rain value',
      applicableWindow: 'Current conditions',
      locationLabel,
      sourceLabel: obsLabel,
      reasoning: 'One or more Open-Meteo atmospheric inputs are unavailable.',
      limitation: 'Cannot assess spray drift/wash-off conditions when parameters are missing.',
      suppressed: true,
    });
  } else {
    const cautions: string[] = [];
    let level: AwarenessCautionLevel = 'LOW_WEATHER_CAUTION';
    if (wind >= 15) {
      cautions.push(`Wind ${wind.toFixed(1)} km/h increases spray drift risk`);
      level = 'HIGH_CAUTION';
    }
    if (rain >= 2) {
      cautions.push(`Rain total ${rain.toFixed(1)} mm/day risks wash-off`);
      level = rain >= 10 ? 'HIGH_CAUTION' : level === 'HIGH_CAUTION' ? 'HIGH_CAUTION' : 'MODERATE_CAUTION';
    }
    if (temp >= 35 || humidity < 30) {
      cautions.push(`Temp ${temp.toFixed(1)}°C / RH ${Math.round(humidity)}% increases droplet evaporation`);
      if (level === 'LOW_WEATHER_CAUTION') level = 'MODERATE_CAUTION';
    }

    items.push({
      id: 'spray_awareness',
      title: 'Spray & Drift Weather Awareness',
      statusLabel:
        level === 'HIGH_CAUTION'
          ? 'High Weather Caution'
          : level === 'MODERATE_CAUTION'
            ? 'Moderate Weather Caution'
            : 'Lower Weather Caution (Not Spray Approval)',
      level,
      supportingValue: `Wind ${wind.toFixed(1)} km/h · RH ${Math.round(humidity)}% · Temp ${temp.toFixed(1)}°C · Rain ${rain.toFixed(1)} mm`,
      applicableWindow: 'Current snapshot + today precip total',
      locationLabel,
      sourceLabel: obsLabel,
      reasoning:
        cautions.length > 0
          ? cautions.join('; ') + '.'
          : 'Observed wind speed (<15 km/h), today precipitation (<2 mm), and temperature are below elevated drift/wash-off thresholds.',
      limitation:
        'Informational guidance only — not an approval to spray. Suitability depends on crop stage, chemical label, nozzle calibration, and micro-climate not verified here.',
      suppressed: false,
    });
  }

  // 2. Rainfall & Field Drainage Awareness
  if (rain != null) {
    const rainLevel: AwarenessCautionLevel =
      rain >= 25 ? 'HIGH_CAUTION' : rain >= 5 ? 'MODERATE_CAUTION' : 'LOW_WEATHER_CAUTION';
    items.push({
      id: 'rainfall_drainage',
      title: 'Rainfall & Drainage Awareness',
      statusLabel:
        rain >= 25
          ? 'Heavy Rain Caution'
          : rain >= 5
            ? 'Moderate Precipitation Awareness'
            : 'Low Near-Term Rainfall Signal',
      level: rainLevel,
      supportingValue: `${rain.toFixed(1)} mm/day (Day 0 Open-Meteo sum)`,
      applicableWindow: weather.forecast_daily?.[0]?.date ?? 'Current forecast day',
      locationLabel,
      sourceLabel: obsLabel,
      reasoning:
        rain >= 25
          ? 'Forecast precipitation >=25 mm/day; consider checking bunds/drainage channels and postponing soluble fertilizer broadcasting.'
          : rain >= 5
            ? 'Noticeable rain forecast; factor moisture into irrigation scheduling and drying plans.'
            : 'Low forecast rainfall today; verify root-zone soil moisture locally before scheduling irrigation.',
      limitation: 'Open-Meteo precipitation is a gridded NWP estimate, not an automated field rain-gauge measurement.',
      suppressed: false,
    });
  }

  // 3. Thermal Stress Awareness
  if (temp != null) {
    const thermLevel: AwarenessCautionLevel =
      temp >= 38 || temp <= 8
        ? 'HIGH_CAUTION'
        : temp >= 34 || temp <= 12
          ? 'MODERATE_CAUTION'
          : 'LOW_WEATHER_CAUTION';
    items.push({
      id: 'thermal_stress',
      title: temp <= 12 ? 'Cold & Frost Awareness' : 'Heat & Irrigation Awareness',
      statusLabel:
        temp >= 38
          ? 'High Heat Caution'
          : temp <= 8
            ? 'Frost Risk Caution'
            : temp >= 34
              ? 'Elevated Daytime Warmth'
              : 'Moderate Ambient Temperature',
      level: thermLevel,
      supportingValue: `${temp.toFixed(1)}°C current (UV max ${weather.uv_index ?? 'N/A'})`,
      applicableWindow: 'Current day observation',
      locationLabel,
      sourceLabel: obsLabel,
      reasoning:
        temp >= 38
          ? 'Ambient temperature >=38°C elevates evapotranspiration; early-morning or late-evening irrigation timing reduces evaporative loss.'
          : temp <= 8
            ? 'Low ambient temperature <=8°C warrants monitoring sensitive seedlings and horticultural plots for frost risk.'
            : 'Ambient temperature is within moderate agronomic tolerances.',
      limitation: 'Canopy microclimate temperature may vary from gridded ambient model readings.',
      suppressed: false,
    });
  }

  // 4. Humidity Watch
  if (humidity != null) {
    items.push({
      id: 'humidity_watch',
      title: 'Canopy Humidity Awareness',
      statusLabel: humidity >= 80 ? 'High Humidity Watch' : 'Nominal Ambient Humidity',
      level: humidity >= 80 ? 'MODERATE_CAUTION' : 'LOW_WEATHER_CAUTION',
      supportingValue: `${Math.round(humidity)}% relative humidity`,
      applicableWindow: 'Current observation',
      locationLabel,
      sourceLabel: obsLabel,
      reasoning:
        humidity >= 80
          ? 'Relative humidity >=80% can slow crop drying; consider scouting lower foliage during routine field walks.'
          : 'Relative humidity is below prolonged leaf-wetness watch thresholds.',
      limitation: 'Atmospheric humidity alone cannot diagnose or guarantee any crop disease occurrence.',
      suppressed: false,
    });
  }

  return items;
}

/**
 * Only emits banners when genuine weather caution thresholds are exceeded — never zero-filler alerts.
 */
export function deriveActiveWeatherBanners(
  awareness: ConservativeOperationalAwarenessItem[]
): ActiveWeatherAwarenessBanner[] {
  return awareness
    .filter((item) => !item.suppressed && (item.level === 'HIGH_CAUTION' || item.level === 'MODERATE_CAUTION'))
    .map((item) => ({
      id: item.id,
      tone: item.level === 'HIGH_CAUTION' ? 'warning' : 'info',
      title: `${item.statusLabel}: ${item.title}`,
      detail: `${item.reasoning} (${item.limitation})`,
      supportingValue: item.supportingValue,
      sourceLabel: item.sourceLabel,
    }));
}

/**
 * Computes transparent summary statistics strictly over fetched NASA POWER rows without interpolation.
 */
export function summarizeNasaPowerHistory(
  history: WeatherHistoryResponse | null
): DerivedHistoricalClimateSummary | null {
  const rows: WeatherHistoryPoint[] = history?.daily_series ?? [];
  if (!history || rows.length === 0) return null;

  const avgTemps = rows.map((r) => r.temp_avg_c).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const minTemps = rows.map((r) => r.temp_min_c).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const maxTemps = rows.map((r) => r.temp_max_c).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const rains = rows.map((r) => r.rainfall_mm).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const hums = rows.map((r) => r.humidity_pct).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const roots = rows.map((r) => r.root_wetness).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));

  const mean = (arr: number[]) =>
    arr.length > 0 ? Math.round((arr.reduce((a, b) => a + b, 0) / arr.length) * 10) / 10 : null;

  return {
    isDerived: true,
    label: 'Derived from NASA POWER Gridded Series',
    sourceDescription: NASA_POWER_SOURCE_DESCRIPTION,
    totalDays: rows.length,
    validTempDays: avgTemps.length,
    meanTempC: mean(avgTemps),
    minTempC: minTemps.length > 0 ? Math.round(Math.min(...minTemps) * 10) / 10 : null,
    maxTempC: maxTemps.length > 0 ? Math.round(Math.max(...maxTemps) * 10) / 10 : null,
    cumulativeRainfallMm:
      rains.length > 0 ? Math.round(rains.reduce((a, b) => a + b, 0) * 10) / 10 : null,
    rainyDaysCount: rains.filter((r) => r >= 1.0).length,
    meanHumidityPct: mean(hums),
    meanRootWetness:
      roots.length > 0 ? Math.round((roots.reduce((a, b) => a + b, 0) / roots.length) * 100) / 100 : null,
    dateStart: rows[0]?.date ?? history.date_range?.start ?? null,
    dateEnd: rows[rows.length - 1]?.date ?? history.date_range?.end ?? null,
  };
}

/**
 * Documents exact field availability per backend contract so missing provider metrics
 * (feels-like, pressure, hourly forecast, precip probability) are transparently disclosed.
 */
export function inspectProviderFieldAvailability(weather: WeatherResult | null): WeatherFieldAvailabilityItem[] {
  return [
    { key: 'temperature', label: 'Current Air Temperature (°C)', available: typeof weather?.temperature === 'number' },
    { key: 'humidity', label: 'Relative Humidity (%)', available: typeof weather?.humidity === 'number' },
    { key: 'wind_speed', label: 'Wind Speed (km/h)', available: typeof weather?.wind_speed === 'number' },
    { key: 'daily_forecast', label: '7-Day Daily Forecast (Temp Max/Min, Precip mm, WMO Code, UV)', available: Boolean(weather?.forecast_daily?.length) },
    { key: 'hourly_forecast', label: 'Hourly Forecast', available: false, reasonIfUnavailable: 'Unavailable — current Open-Meteo integration queries current & 7-day daily series only.' },
    { key: 'feels_like', label: 'Feels-Like Temperature', available: false, reasonIfUnavailable: 'Not returned in current WeatherData schema.' },
    { key: 'pressure', label: 'Atmospheric Pressure (hPa) & Cloud Cover (%)', available: false, reasonIfUnavailable: 'Not returned in current WeatherData schema.' },
    { key: 'precip_probability', label: 'Precipitation Probability (%)', available: false, reasonIfUnavailable: 'Daily precipitation depth (mm/day) is provided; probability % is not queried.' },
  ];
}
