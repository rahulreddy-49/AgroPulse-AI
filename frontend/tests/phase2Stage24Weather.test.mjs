import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: relPath.endsWith('.tsx') ? 'tsx' : 'ts',
    format: 'cjs',
    jsx: 'transform',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(customRequireImpl || (() => ({})), mod, mod.exports);
  return mod.exports;
}

const sampleLiveWeather = {
  location: 'Nizamabad, Telangana',
  temperature: 29.4,
  humidity: 54,
  wind_speed: 9.2,
  rainfall_forecast: 0.4,
  condition: 'Mostly Clear',
  condition_icon: '01d',
  uv_index: 6,
  risk_level: 'Low',
  sunrise: '06:42 AM',
  sunset: '05:51 PM',
  last_updated: '2026-12-31 09:50:00',
  source: 'open-meteo-live',
  data_classification: null,
  source_name: 'Open-Meteo Geocoding & Forecast API',
  as_of_date: '2026-12-31T09:45',
  is_synthetic: false,
  disclaimer: 'Live Open-Meteo weather telemetry',
  resolved_latitude: 18.6725,
  resolved_longitude: 78.0941,
  timezone: 'Asia/Kolkata',
  coordinate_source: 'verified_market_coordinates',
  forecast_status: 'LIVE_FORECAST',
  forecast_error: null,
  forecast_daily: [
    { date: '2026-12-31', temp_max_c: 31.2, temp_min_c: 17.5, precipitation_mm: 0.4, weather_code: 1, condition: 'Mostly Clear', uv_index_max: 6 },
    { date: '2027-01-01', temp_max_c: 30.8, temp_min_c: 16.9, precipitation_mm: 0.0, weather_code: 0, condition: 'Clear Sky', uv_index_max: 6 },
  ],
};

test('Workstream 1: timestamp semantics, freshness thresholds, and retrieval preservation', async () => {
  const h = await compileTsModule('src/components/weather/weatherIntelligenceHelpers.ts');

  const now = new Date('2026-12-31T10:10:00Z');
  assert.equal(h.classifyOpenMeteoFreshness('2026-12-31T10:00:00Z', now).status, 'FRESH');
  assert.equal(h.classifyOpenMeteoFreshness('2026-12-31T09:15:00Z', now).status, 'RECENT');
  assert.equal(h.classifyOpenMeteoFreshness('2026-12-31T07:00:00Z', now).status, 'STALE');
  assert.equal(h.classifyOpenMeteoFreshness(null, now).status, 'UNAVAILABLE');
  assert.equal(h.classifyOpenMeteoFreshness('2026-12-31T10:00:00Z', now, true).status, 'UNAVAILABLE');

  const cache = new Map();
  const key = h.buildWeatherCacheKey('Nizamabad', 18.6725, 78.0941);
  const t0 = new Date('2026-12-31T09:00:00Z');
  const first = h.evaluateLiveWeatherPayload(sampleLiveWeather, key, cache, { now: t0 });
  assert.equal(first.mode, 'live');
  assert.equal(first.isCachedResponse, false);
  assert.equal(first.timestampMeta.observationTimestamp, '2026-12-31T09:45');
  assert.equal(first.timestampMeta.retrievalTimestampIso, t0.toISOString());
  assert.equal(first.timestampMeta.forecastValidStart, '2026-12-31');
  assert.equal(first.timestampMeta.forecastValidEnd, '2027-01-01');

  // Re-evaluating the exact same cached backend snapshot later preserves the original retrieval time!
  const t1 = new Date('2026-12-31T09:20:00Z');
  const repeat = h.evaluateLiveWeatherPayload(sampleLiveWeather, key, cache, { now: t1 });
  assert.equal(repeat.timestampMeta.retrievalTimestampIso, t0.toISOString());
  assert.equal(repeat.timestampMeta.freshness.status, 'RECENT');
});

test('Workstream 1: synthetic fallback rejection preserves cached real data with age or fails closed to unavailable', async () => {
  const h = await compileTsModule('src/components/weather/weatherIntelligenceHelpers.ts');

  const syntheticFallback = {
    ...sampleLiveWeather,
    source: 'regional-model',
    data_classification: 'SYNTHETIC_DEMO_DATA',
    is_synthetic: true,
    forecast_status: 'FORECAST_UNAVAILABLE',
    forecast_daily: [],
  };

  // Case A: zero cached data -> unavailable, never synthetic readings
  const emptyCache = new Map();
  const noCacheRes = h.evaluateLiveWeatherPayload(syntheticFallback, 'hyderabad', emptyCache, {
    now: new Date('2026-12-31T10:00:00Z'),
  });
  assert.equal(noCacheRes.mode, 'unavailable');
  assert.equal(noCacheRes.weather, null);
  assert.ok(noCacheRes.providerError);

  // Case B: prior real reading exists -> cached_fallback preserves ORIGINAL retrieval timestamp & surfaces age
  const seededCache = new Map();
  const originalRetrieval = new Date('2026-12-31T08:00:00Z');
  h.evaluateLiveWeatherPayload(sampleLiveWeather, 'nizamabad', seededCache, { now: originalRetrieval });

  const laterFailure = new Date('2026-12-31T10:30:00Z');
  const cachedRes = h.evaluateLiveWeatherPayload(syntheticFallback, 'nizamabad', seededCache, {
    now: laterFailure,
  });
  assert.equal(cachedRes.mode, 'cached_fallback');
  assert.equal(cachedRes.isCachedResponse, true);
  assert.equal(cachedRes.weather.temperature, 29.4);
  assert.equal(cachedRes.timestampMeta.retrievalTimestampIso, originalRetrieval.toISOString());
  assert.equal(cachedRes.timestampMeta.freshness.status, 'STALE');
  assert.ok(cachedRes.timestampMeta.freshness.ageLabel.includes('2h 30m'));

  const panelSrc = fs.readFileSync(path.resolve('src/components/WeatherPanel.tsx'), 'utf8');
  assert.ok(panelSrc.includes('evaluateLiveWeatherPayload'));
  assert.ok(panelSrc.includes('Retry Live Fetch'));
  assert.ok(panelSrc.includes('Current Weather Temporarily Unavailable'));
});

test('Workstream 1: conservative spray awareness & NASA POWER derived summaries enforce non-fabrication guardrails', async () => {
  const h = await compileTsModule('src/components/weather/weatherIntelligenceHelpers.ts');

  const freshMeta = h.classifyOpenMeteoFreshness('2026-12-31T10:05:00Z', new Date('2026-12-31T10:10:00Z'));
  const nominalAwareness = h.deriveConservativeWeatherAwareness(sampleLiveWeather, freshMeta, false);
  const spray = nominalAwareness.find((a) => a.id === 'spray_awareness');
  assert.ok(spray);
  assert.equal(spray.suppressed, false);
  assert.ok(!spray.statusLabel.toLowerCase().includes('safe to spray'));
  assert.ok(!spray.statusLabel.toLowerCase().includes('approved'));
  assert.ok(spray.limitation.includes('not an approval to spray'));

  // High wind triggers high caution
  const windy = { ...sampleLiveWeather, wind_speed: 24.5 };
  const windyAwareness = h.deriveConservativeWeatherAwareness(windy, freshMeta, false);
  assert.equal(windyAwareness.find((a) => a.id === 'spray_awareness').level, 'HIGH_CAUTION');

  // Stale or cached data suppresses actionable spray guidance
  const staleMeta = h.classifyOpenMeteoFreshness('2026-12-31T06:00:00Z', new Date('2026-12-31T10:10:00Z'));
  const staleAwareness = h.deriveConservativeWeatherAwareness(sampleLiveWeather, staleMeta, true);
  assert.equal(staleAwareness.find((a) => a.id === 'spray_awareness').suppressed, true);

  // Derived NASA POWER summary preserves nulls cleanly without interpolating
  const summary = h.summarizeNasaPowerHistory({
    canonical_market_id: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
    date_range: { start: '2026-12-14', end: '2026-12-15' },
    daily_series: [
      { date: '2026-12-14', temp_avg_c: 22.8, temp_max_c: 29.8, temp_min_c: 17.2, rainfall_mm: 2.5, humidity_pct: 55, wind_ms: 2.8, root_wetness: 0.5 },
      { date: '2026-12-15', temp_avg_c: 23.2, temp_max_c: null, temp_min_c: 17.0, rainfall_mm: null, humidity_pct: 61, wind_ms: 3.1, root_wetness: null },
    ],
  });
  assert.equal(summary.isDerived, true);
  assert.equal(summary.label, 'Derived from NASA POWER Gridded Series');
  assert.equal(summary.meanTempC, 23);
  assert.equal(summary.rainyDaysCount, 1);
  assert.equal(summary.cumulativeRainfallMm, 2.5);

  // Provider field availability clearly marks unavailable fields
  const avail = h.inspectProviderFieldAvailability(sampleLiveWeather);
  assert.equal(avail.find((f) => f.key === 'hourly_forecast').available, false);
  assert.equal(avail.find((f) => f.key === 'feels_like').available, false);
  assert.equal(avail.find((f) => f.key === 'pressure').available, false);
});

test('Workstream 2 & 3: promotes /weather & /climate-history, preserves 7-anchor NASA POWER disclosure, and keeps AI advice separated', () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  const pageSrc = fs.readFileSync(path.resolve('src/pages/WeatherIntelligencePage.tsx'), 'utf8');
  const viewSrc = fs.readFileSync(path.resolve('src/components/weather/WeatherIntelligenceView.tsx'), 'utf8');

  assert.ok(appSrc.includes("const WeatherIntelligencePage = lazy(() => import('./pages/WeatherIntelligencePage'));"));
  assert.ok(appSrc.includes('path="/weather"'));
  assert.ok(appSrc.includes('element={<WeatherIntelligencePage initialTab="overview" />}'));
  assert.ok(appSrc.includes('path="/climate-history"'));
  assert.ok(appSrc.includes('element={<WeatherIntelligencePage initialTab="historical" />}'));

  assert.ok(navSrc.includes("route: '/weather',"));
  assert.ok(navSrc.includes("'/climate-history'"));

  assert.ok(pageSrc.includes('<AppShell'));
  assert.ok(pageSrc.includes('<WeatherIntelligenceView initialTab={initialTab} />'));

  assert.ok(viewSrc.includes('heroScene="weather-sky"'));
  assert.ok(viewSrc.includes('Hourly Forecast Breakdown Unavailable Under Current Provider Contract'));
  assert.ok(viewSrc.includes('Weather-Driven Operational Awareness (Deterministic Rules)'));
  assert.ok(viewSrc.includes('AI Agricultural Insights (/advice)'));
  assert.ok(viewSrc.includes('AI-Generated Estimate'));
  assert.ok(viewSrc.includes('WeatherGraphs'));
  assert.ok(viewSrc.includes('LocationSelector'));
  assert.ok(viewSrc.includes('VERIFIED_NASA_POWER_PRESETS'));
  assert.equal(viewSrc.toLowerCase().includes('safe to spray'), false);
  assert.equal(viewSrc.toLowerCase().includes('spraying approved'), false);
});

