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

function buildMockReact(stateOverrides = []) {
  let stateIndex = 0;
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      const idx = stateIndex++;
      return [idx in stateOverrides ? stateOverrides[idx] : initial, () => {}];
    },
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
  };
  reactMock.default = reactMock;
  return reactMock;
}

function buildMockRequire(reactMock) {
  return (id) => {
    if (id === 'react') return reactMock;
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id === 'recharts') return new Proxy({}, { get: (_, t) => t });
    return {};
  };
}

const sampleHistory = {
  canonical_market_id: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
  market_name: 'Nizamabad Turmeric Yard',
  latitude: 18.6725,
  longitude: 78.0941,
  coordinate_source: 'district_centroid',
  coordinate_disclosure: 'Anchored to verified district centroid coordinates; gridded agroclimatology.',
  source_id: 'climate_nasa_power_agroclimatology',
  source_name: 'NASA POWER Agroclimatology Daily',
  source_type: 'gridded_satellite_model_agroclimatology',
  is_direct_station_measurement: false,
  observation_count: 410,
  returned_dates: 2,
  date_range: { start: '2025-11-01', end: '2026-12-15' },
  pagination: { limit: 120, offset: 0, total_dates: 410, returned_dates: 2, has_more: true },
  units: { temp_avg_c: '°C', rainfall_mm: 'mm/day' },
  daily_series: [
    {
      date: '2026-12-14',
      temp_avg_c: 22.8,
      temp_max_c: 29.8,
      temp_min_c: 17.2,
      rainfall_mm: 1.4,
      humidity_pct: 55.0,
      wind_ms: 2.8,
      root_wetness: 0.51,
    },
    {
      date: '2026-12-15',
      temp_avg_c: 22.37,
      temp_max_c: null,
      temp_min_c: 17.13,
      rainfall_mm: null,
      humidity_pct: 57.09,
      wind_ms: 2.91,
      root_wetness: null,
    },
  ],
  empty_reason: null,
  disclaimer: 'Historical Weather — NASA POWER Gridded Satellite/Reanalysis Agroclimatology.',
};

const sampleForecastWeather = {
  location: 'Nizamabad, Telangana',
  temperature: 26.5,
  humidity: 58,
  wind_speed: 8.2,
  rainfall_forecast: 0.0,
  condition: 'Mostly Clear',
  condition_icon: '01d',
  uv_index: 6,
  risk_level: 'Low',
  sunrise: '06:44 AM',
  sunset: '05:48 PM',
  last_updated: '2026-12-24 09:50:00',
  source: 'open-meteo-live',
  source_name: 'Open-Meteo Geocoding & Forecast API',
  as_of_date: '2026-12-24T09:45',
  is_synthetic: false,
  resolved_latitude: 18.6725,
  resolved_longitude: 78.0941,
  timezone: 'Asia/Kolkata',
  coordinate_source: 'district_centroid',
  forecast_status: 'LIVE_FORECAST',
  forecast_error: null,
  forecast_daily: [
    { date: '2026-12-24', temp_max_c: 29.5, temp_min_c: 16.4, precipitation_mm: 0.0, weather_code: 1, condition: 'Mostly Clear', uv_index_max: 6 },
    { date: '2026-12-25', temp_max_c: 30.2, temp_min_c: 16.8, precipitation_mm: 2.4, weather_code: 61, condition: 'Light Rain', uv_index_max: 5 },
  ],
};

test('WeatherGraphs renders NASA POWER history, district centroid disclosure, units, and preserves connectNulls=false', async () => {
  const mod = await compileTsModule('src/components/WeatherGraphs.tsx', buildMockRequire(buildMockReact()));
  const tree = JSON.stringify(
    mod.WeatherGraphs({
      history: sampleHistory,
      historyLoading: false,
      historyError: null,
      canonicalMarketId: sampleHistory.canonical_market_id,
      marketName: 'Nizamabad Turmeric Yard',
      weather: sampleForecastWeather,
      isDemo: false,
      fullPage: false,
    })
  );

  assert.ok(tree.includes('Historical (NASA POWER)'));
  assert.ok(tree.includes('7-Day Forecast (Open-Meteo)'));
  assert.ok(tree.includes('NASA POWER Agroclimatology Daily'));
  assert.ok(tree.includes('Gridded Model — Not Station Sensor'));
  assert.ok(tree.includes('district_centroid'));
  assert.ok(tree.includes('2025-11-01 to 2026-12-15 (410 days)'));
  assert.ok(tree.includes('Historical Daily Temperature (°C)'));
  assert.ok(tree.includes('Historical Daily Rainfall (mm/day)'));
  assert.ok(tree.includes('"connectNulls":false'));
});

test('WeatherGraphs shows honest empty state when market has no NASA POWER anchor and honest error when API fails', async () => {
  const modEmpty = await compileTsModule('src/components/WeatherGraphs.tsx', buildMockRequire(buildMockReact()));
  const emptyTree = JSON.stringify(
    modEmpty.WeatherGraphs({
      history: {
        ...sampleHistory,
        canonical_market_id: 'IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc',
        market_name: 'Banthara APMC',
        observation_count: 0,
        daily_series: [],
        empty_reason: 'No verified NASA POWER observations exist for Banthara APMC. Nearby markets are never substituted.',
      },
      historyLoading: false,
      historyError: null,
      canonicalMarketId: 'IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc',
      marketName: 'Banthara APMC',
      weather: sampleForecastWeather,
      isDemo: false,
    })
  );
  assert.ok(emptyTree.includes('No Verified Historical Weather Anchor for Banthara APMC'));
  assert.ok(emptyTree.includes('Nearby markets are never substituted.'));

  const errorTree = JSON.stringify(
    modEmpty.WeatherGraphs({
      history: null,
      historyLoading: false,
      historyError: 'Unable to load verified NASA POWER historical weather from backend.',
      canonicalMarketId: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
      marketName: 'Nizamabad Turmeric Yard',
      weather: sampleForecastWeather,
      isDemo: false,
    })
  );
  assert.ok(errorTree.includes('Unable to load verified NASA POWER historical weather from backend.'));
});

test('WeatherGraphs 7-day forecast tab keeps Open-Meteo separate and refuses synthetic fallback forecast curves', async () => {
  // First useState is activeView -> override index 0 to 'forecast'
  const modForecast = await compileTsModule(
    'src/components/WeatherGraphs.tsx',
    buildMockRequire(buildMockReact(['forecast']))
  );
  const liveTree = JSON.stringify(
    modForecast.WeatherGraphs({
      history: sampleHistory,
      historyLoading: false,
      historyError: null,
      canonicalMarketId: sampleHistory.canonical_market_id,
      marketName: 'Nizamabad Turmeric Yard',
      weather: sampleForecastWeather,
      isDemo: false,
      fullPage: true,
    })
  );
  assert.ok(liveTree.includes('7-Day Forecast • Open-Meteo'));
  assert.ok(liveTree.includes('Asia/Kolkata'));
  assert.ok(liveTree.includes('7-Day Forecast High / Low Temperature (°C)'));
  assert.ok(liveTree.includes('7-Day Forecast Precipitation (mm/day)'));
  assert.ok(liveTree.includes('Light Rain'));

  const modUnavailable = await compileTsModule(
    'src/components/WeatherGraphs.tsx',
    buildMockRequire(buildMockReact(['forecast']))
  );
  const unavailableTree = JSON.stringify(
    modUnavailable.WeatherGraphs({
      history: sampleHistory,
      historyLoading: false,
      historyError: null,
      canonicalMarketId: sampleHistory.canonical_market_id,
      marketName: 'Nizamabad Turmeric Yard',
      weather: {
        ...sampleForecastWeather,
        is_synthetic: true,
        forecast_status: 'FORECAST_UNAVAILABLE',
        forecast_error: 'Live Open-Meteo 7-day forecast unavailable.',
        forecast_daily: [],
      },
      isDemo: false,
    })
  );
  assert.ok(unavailableTree.includes('Live 7-Day Forecast Unavailable'));
  assert.ok(unavailableTree.includes('Live Open-Meteo 7-day forecast unavailable.'));
  assert.equal(unavailableTree.includes('7-Day Forecast High / Low Temperature'), false);
});
