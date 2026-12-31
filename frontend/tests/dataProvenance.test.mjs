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

function createComponentRequire(overrides = {}) {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => [initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (initial) => ({ current: initial }),
  };
  reactMock.default = reactMock;

  return async (provMod) => {
    const weatherHelpers = await compileTsModule('src/components/weather/weatherIntelligenceHelpers.ts');
    return (id) => {
      if (overrides[id]) return overrides[id];
      if (id === 'react') return reactMock;
      if (id === './weather/weatherIntelligenceHelpers') return weatherHelpers;
    if (id === 'react-router-dom') {
      return {
        useLocation: () => ({ search: overrides.search || '' }),
        useNavigate: () => () => {},
      };
    }
    if (id === 'framer-motion') {
      return {
        motion: new Proxy({}, { get: (_, tag) => tag }),
        AnimatePresence: ({ children }) => children,
      };
    }
    if (id === 'lucide-react') {
      return new Proxy({}, { get: (_, name) => name });
    }
    if (id === 'recharts') {
      return new Proxy({}, { get: (_, tag) => tag });
    }
    if (id === '../utils/provenance') return provMod;
    if (id === '../utils/formatters') {
      return {
        formatCurrency: (val) => `₹${Number(val || 0).toLocaleString('en-IN')}`,
        formatInrCurrency: (val) =>
          typeof val === 'number' && Number.isFinite(val)
            ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(val)
            : 'Unavailable',
        formatIndianNumber: (val) =>
          typeof val === 'number' && Number.isFinite(val)
            ? new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(val)
            : 'Unavailable',
      };
    }
    if (id === '../data/crops.json') {
      return { major_world_crops: ['Rice', 'Wheat'] };
    }
    if (id === './WeatherGraphs' || id === './CropSelector') {
      return () => null;
    }
    if (id === '../utils/weatherIcons') {
      return { WeatherConditionIcon: () => null, resolveWeatherIconKind: () => 'cloud' };
    }
    if (id === '../api/service') {
      return {
        getPrediction: async () => ({}),
        getSpecificMarketPrice: async () => ({}),
        getMarketArbitrage: async () => ({}),
        getWeather: async () => ({}),
        getAdvice: async () => ({}),
        fetchWeatherHistory: async () => ({ daily_series: [] }),
      };
    }
    if (id === '../services/demoService') {
      return {
        getDemoMarketData: () => ({ monthly_trend: [], is_synthetic: true, data_classification: 'SYNTHETIC_DEMO_DATA' }),
        getDemoPrediction: () => ({ is_synthetic: true, data_classification: 'MODEL_PREDICTION' }),
        getDemoWeatherData: () => ({ is_synthetic: true, data_classification: 'SYNTHETIC_DEMO_DATA' }),
        getDemoAdvice: () => ({ advice: 'Demo' }),
      };
    }
      throw new Error(`Unexpected import: ${id}`);
    };
  };
}

test('provenance helpers resolve all classifications and fail closed on missing metadata', async () => {
  const prov = await compileTsModule('src/utils/provenance.ts');

  // Missing provenance must NOT silently become live data
  const missingMarket = prov.resolveMarketProvenance(undefined, false);
  assert.equal(missingMarket.isSynthetic, true);
  assert.equal(missingMarket.classification, 'SYNTHETIC_DEMO_DATA');
  assert.equal(missingMarket.label, 'Synthetic Demo Data — Not Real Market Prices');

  const unflaggedObject = prov.resolveMarketProvenance({}, false);
  assert.equal(unflaggedObject.isSynthetic, true);
  assert.equal(unflaggedObject.label, 'Synthetic Demo Data — Not Real Market Prices');

  const missingPred = prov.resolvePredictionProvenance(undefined);
  assert.equal(missingPred.isSynthetic, true);
  assert.equal(missingPred.isVerifiedRealData, false);
  assert.equal(missingPred.label, 'ML Prediction — Trained on Synthetic Data');

  // Uploaded CSV must NOT automatically classify as verified real data
  const uploadedCsvPred = prov.resolvePredictionProvenance(
    {
      training_source: 'uploaded_csv',
      is_synthetic: false,
      as_of_date: null,
      model_updated_at: '2026-12-10T11:50:00',
    },
    false,
    false
  );
  assert.equal(uploadedCsvPred.isSynthetic, false);
  assert.equal(uploadedCsvPred.isVerifiedRealData, false);
  assert.equal(uploadedCsvPred.provenanceStatus, 'user_uploaded_unverified');
  assert.equal(uploadedCsvPred.asOfDate, null);
  assert.equal(uploadedCsvPred.modelUpdatedAt, '2026-12-10T11:50:00');
  assert.equal(uploadedCsvPred.label, 'ML Prediction — User-Uploaded CSV (Unverified)');

  const missingWeather = prov.resolveWeatherProvenance({});
  assert.equal(missingWeather.isLiveExternal, false);
  assert.equal(missingWeather.isSynthetic, true);
  assert.equal(missingWeather.label, 'Weather Fallback — Estimated Demo Data');

  const liveWeather = prov.resolveWeatherProvenance({
    source: 'open-meteo-live',
    is_synthetic: false,
    data_classification: null,
    source_name: 'Open-Meteo Geocoding & Forecast API',
    as_of_date: '2026-12-10T11:30',
  });
  assert.equal(liveWeather.isLiveExternal, true);
  assert.equal(liveWeather.isSynthetic, false);
  assert.equal(liveWeather.label, 'Live External Weather Data');
});

test('frontend components render provenance labels and profit simulator disclaimers', async () => {
  const prov = await compileTsModule('src/utils/provenance.ts');
  const makeReq = createComponentRequire();
  const req = await makeReq(prov);

  const MarketCharts = (await compileTsModule('src/components/MarketCharts.tsx', req)).default;
  const chartText = JSON.stringify(
    MarketCharts({
      activeCrop: 'Wheat',
      dataOverride: [{ month: 'Jan', price_inr: 2450 }],
      provenanceOverride: { data_classification: 'SYNTHETIC_DEMO_DATA', is_synthetic: true },
    })
  );
  assert.ok(chartText.includes('Synthetic Demo Data — Not Real Market Prices'));

  const ProfitSimulator = (await compileTsModule('src/components/ProfitSimulator.tsx', req)).default;
  const profitText = JSON.stringify(
    ProfitSimulator({
      initialCrop: 'Wheat',
      marketPrice: 2450,
      priceProvenance: { data_classification: 'SYNTHETIC_DEMO_DATA', is_synthetic: true },
    })
  );
  assert.ok(profitText.includes('Synthetic Demo Data — Not Real Market Prices'));
  assert.ok(profitText.includes('Demo Spot Input'));
  assert.ok(profitText.includes('no guaranteed profit'));

  const PredictionCard = (await compileTsModule('src/components/PredictionCard.tsx', req)).default;
  const predText = JSON.stringify(
    PredictionCard({
      initialCrop: 'Rice',
      modelSource: 'synthetic_baseline',
      isSyntheticModel: true,
    })
  );
  assert.ok(predText.includes('ML Prediction — Trained on Synthetic Data'));

  const uploadedPredText = JSON.stringify(
    PredictionCard({
      initialCrop: 'Wheat',
      modelSource: 'uploaded_csv',
      provenanceStatus: 'user_uploaded_unverified',
      isVerifiedRealData: false,
      modelUpdatedAt: '2026-12-10T11:50:00',
      isSyntheticModel: false,
    })
  );
  assert.ok(uploadedPredText.includes('ML Prediction — User-Uploaded CSV (Unverified)'));

  const ArbitragePanel = (await compileTsModule('src/components/ArbitragePanel.tsx', req)).default;
  const arbText = JSON.stringify(ArbitragePanel({ crop: 'Onion' }));
  assert.ok(arbText.includes('Synthetic Demo Data — Not Real Market Prices'));

  const WeatherPanel = (await compileTsModule('src/components/WeatherPanel.tsx', req)).default;
  const fallbackWxText = JSON.stringify(WeatherPanel({ selectedLocation: 'Hyderabad' }));
  assert.ok(fallbackWxText.includes('Weather Fallback — Estimated Demo Data'));

  // Verify live Open-Meteo source overrides fallback when explicitly present in state
  const liveReact = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      if (initial && typeof initial === 'object' && 'temperature' in initial) {
        return [
          {
            ...initial,
            source: 'open-meteo-live',
            is_synthetic: false,
            data_classification: null,
            source_name: 'Open-Meteo Geocoding & Forecast API',
            as_of_date: '2026-12-10T11:30',
          },
          () => {},
        ];
      }
      return [initial, () => {}];
    },
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (initial) => ({ current: initial }),
  };
  liveReact.default = liveReact;
  const liveReq = await createComponentRequire({ react: liveReact })(prov);
  const LiveWeatherPanel = (await compileTsModule('src/components/WeatherPanel.tsx', liveReq)).default;
  const liveWxText = JSON.stringify(LiveWeatherPanel({ selectedLocation: 'Hyderabad' }));
  assert.ok(liveWxText.includes('Live External Weather Data'));

  // Missing provenance on MarketCharts must NOT silently claim live data
  const missingProvChartText = JSON.stringify(
    MarketCharts({
      activeCrop: 'Wheat',
      dataOverride: [{ month: 'Jan', price_inr: 2450 }],
      provenanceOverride: {},
    })
  );
  assert.ok(missingProvChartText.includes('Synthetic Demo Data — Not Real Market Prices'));
  assert.equal(missingProvChartText.includes('Live Calibrated Engine'), false);

  assert.ok(missingProvChartText.includes('Verified market data unavailable for this selection'));

  // Deduplicated crops.json contains zero duplicates across all 12 required categories & includes individual pulses
  const cropsJson = JSON.parse(fs.readFileSync(path.resolve('src/data/crops.json'), 'utf8'));
  const expectedCategories = [
    'cereals_and_millets',
    'pulses_and_dals',
    'oilseeds',
    'vegetables',
    'fruits',
    'spices_and_condiments',
    'fibre_crops',
    'sugar_and_commercial_crops',
    'plantation_and_beverage_crops',
    'fodder_crops',
    'medicinal_and_aromatic_crops',
    'regional_and_less_common_crops',
  ];
  assert.deepEqual(Object.keys(cropsJson), expectedCategories);
  const allCropEntries = Object.values(cropsJson).flat();
  const uniqueLower = new Set(allCropEntries.map((c) => c.toLowerCase()));
  assert.equal(allCropEntries.length, uniqueLower.size, 'crops.json must have zero duplicates');
  assert.ok(Array.isArray(cropsJson.pulses_and_dals) && cropsJson.pulses_and_dals.length >= 10);

  // Verify HISTORICAL_OBSERVATION resolves honestly without claiming synthetic or live quote
  const histProv = prov.resolveMarketProvenance({
    data_classification: 'HISTORICAL_OBSERVATION',
    is_synthetic: false,
    is_verified_real_data: true,
    as_of_date: '2026-11-20',
    source_name: 'data.gov.in AGMARKNET',
  });
  assert.equal(histProv.classification, 'HISTORICAL_OBSERVATION');
  assert.equal(histProv.isSynthetic, false);
  assert.equal(histProv.label, 'Historical Observation');

  // Verified MarketCharts renders Observed Series + as_of_date without mislabeling it Demo Series
  const histChartText = JSON.stringify(
    MarketCharts({
      activeCrop: 'Wheat',
      dataOverride: [{ month: '2026-11', price_inr: 2490 }],
      provenanceOverride: {
        data_classification: 'HISTORICAL_OBSERVATION',
        is_synthetic: false,
        is_verified_real_data: true,
        as_of_date: '2026-11-20',
        source_name: 'data.gov.in AGMARKNET Historical',
      },
    })
  );
  assert.ok(histChartText.includes('Observed Series'));
  assert.ok(histChartText.includes('As of 2026-11-20'));
  assert.equal(histChartText.includes('Demo Series'), false);
  assert.equal(histChartText.includes('Simulated Seasonal Price Curve'), false);
});

test('Milestone 3 removes fabricated demand 7.5, exposes heuristic DiseaseScanner disclosure, fixes NDVI copy, and reconciles country/demo provenance', async () => {
  const weatherPanelSrc = fs.readFileSync(path.resolve('src/components/WeatherPanel.tsx'), 'utf8');
  const dashboardSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  const serviceSrc = fs.readFileSync(path.resolve('src/api/service.ts'), 'utf8');
  assert.equal(dashboardSrc.includes('7.5'), false, 'Dashboard must never fallback to hardcoded 7.5 demand');
  assert.equal(weatherPanelSrc.includes('demandScore = 7.5'), false, 'WeatherPanel must default demandScore to null');
  assert.ok(weatherPanelSrc.includes('Climate-Heuristic Crop Fit'));
  assert.ok(weatherPanelSrc.includes('renderAdvisoryText'));
  assert.ok(serviceSrc.includes("typeof demand === 'number'"));

  const diseaseSrc = fs.readFileSync(path.resolve('src/components/DiseaseScanner.tsx'), 'utf8');
  assert.ok(diseaseSrc.includes('Heuristic Simulation'));
  assert.ok(diseaseSrc.includes('Not Verified CV Diagnosis'));

  const landingSrc = fs.readFileSync(path.resolve('src/pages/LandingPage.tsx'), 'utf8');
  assert.equal(landingSrc.toLowerCase().includes('ndvi'), false, 'LandingPage must not claim NDVI mapping');
  assert.ok(landingSrc.includes('true-color satellite mapping'));

  const covPanelSrc = fs.readFileSync(path.resolve('src/components/explorer/CoverageMatrixPanel.tsx'), 'utf8');
  const explorerSrc = fs.readFileSync(path.resolve('src/pages/GlobalExplorerPage.tsx'), 'utf8');
  assert.ok(explorerSrc.includes('selectedCountryIso2={selectedCountryIso2}'));
  assert.ok(covPanelSrc.includes('Promise.allSettled'));
  assert.ok(covPanelSrc.includes('Active Country Filter'));
  assert.equal(covPanelSrc.includes('`market_observations`'), false, 'Must not render literal markdown backticks');

  const geoMapSrc = fs.readFileSync(path.resolve('src/components/GeoIntelligenceMap.tsx'), 'utf8');
  const weatherGraphsSrc = fs.readFileSync(path.resolve('src/components/WeatherGraphs.tsx'), 'utf8');
  assert.ok(geoMapSrc.includes('Live Reference Overlay'));
  assert.ok(geoMapSrc.includes('Demo Mode Separation'));
  assert.ok(weatherGraphsSrc.includes('Historical Verified Weather Unavailable in Demo Mode'));
});

