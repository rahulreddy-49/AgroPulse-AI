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

function buildMockRequire(provMod, overrides = {}) {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    lazy: (fn) => fn,
    Suspense: ({ children }) => children,
    useState: (initial) => [initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
  };
  reactMock.default = reactMock;

  return (id) => {
    if (overrides[id]) return overrides[id];
    if (id === 'react') return reactMock;
    if (id === 'react-router-dom') {
      return { useNavigate: () => () => {}, useLocation: () => ({ search: '' }) };
    }
    if (id === 'framer-motion') {
      return { motion: new Proxy({}, { get: (_, t) => t }), AnimatePresence: ({ children }) => children };
    }
    if (id === 'lucide-react') {
      return new Proxy({}, { get: (_, n) => n });
    }
    if (id === 'recharts') {
      return new Proxy({}, { get: (_, t) => t });
    }
    if (id === '../utils/provenance') return provMod;
    if (id === '../utils/formatters') {
      return { formatCurrency: (val) => `₹${Number(val || 0).toLocaleString()}` };
    }
    if (id === '../data/crops.json') {
      return { spices: ['Turmeric'], cereals: ['Wheat', 'Rice'] };
    }
    if (id === '../api/service') {
      return {
        API_BASE_URL: 'http://localhost:8000',
        getModelInfo: async () => ({}),
        getSpecificMarketPrice: async () => ({}),
        fetchInternationalBenchmarks: async () => ({ total: 0, items: [] }),
        fetchRecommendedSeries: async () => ({ verified_crops: [], benchmark_crop_ids: [], matches: [] }),
      };
    }
    if (id === '../services/demoService') {
      return { getDemoMarketData: () => ({ monthly_trend: [], is_synthetic: true }) };
    }
    if (id === '../components/LocationSelector' || id === '../components/CropSelector') {
      return () => null;
    }
    return {};
  };
}

test('Dashboard exposes verified presets defaulting to Nizamabad Turmeric Finger/Local without Bowenpally Rice', async () => {
  const prov = await compileTsModule('src/utils/provenance.ts');
  const dashMod = await compileTsModule('src/pages/Dashboard.tsx', buildMockRequire(prov));
  const presets = dashMod.VERIFIED_MARKET_PRESETS;
  assert.equal(presets.length, 5);
  assert.equal(presets[0].crop, 'Turmeric');
  assert.equal(presets[0].district, 'Nizamabad');
  assert.equal(presets[0].variety, 'Finger');
  assert.equal(presets[0].grade, 'Local');
  assert.deepEqual(
    presets.map((p) => p.label),
    [
      'Turmeric — Nizamabad',
      'Wheat — Banthara',
      'Wheat — Bijawar',
      'Wheat — Abohar',
      'Wheat — Nawanshahar',
    ]
  );
  assert.equal(
    presets.some((p) => p.market.toLowerCase().includes('bowenpally')),
    false
  );
});

test('MarketCharts supports Daily History, Monthly Avg, Price Spread, single-point bar, and empty state', async () => {
  const prov = await compileTsModule('src/utils/provenance.ts');
  const MarketCharts = (await compileTsModule('src/components/MarketCharts.tsx', buildMockRequire(prov))).default;

  const dailyTree = JSON.stringify(
    MarketCharts({
      activeCrop: 'Turmeric',
      dataOverride: [{ month: '2026-12', price_inr: 15800, observation_count: 2 }],
      dailyOverride: [
        {
          arrival_date: '2026-12-10',
          min_price: 15000,
          modal_price: 15500,
          max_price: 16200,
          price_unit: 'INR/quintal',
          market: 'Nizamabad APMC',
          variety: 'Finger',
          grade: 'Local',
          source_dataset_id: '35985678-0d79-46b4-9ed6-6f13308a1d24',
          source_name: 'data.gov.in AGMARKNET',
          data_classification: 'HISTORICAL_OBSERVATION',
          observation_count: 1,
        },
        {
          arrival_date: '2026-12-18',
          min_price: 15400,
          modal_price: 16106,
          max_price: 16900,
          price_unit: 'INR/quintal',
          market: 'Nizamabad APMC',
          variety: 'Finger',
          grade: 'Local',
          source_dataset_id: '35985678-0d79-46b4-9ed6-6f13308a1d24',
          source_name: 'data.gov.in AGMARKNET',
          data_classification: 'HISTORICAL_OBSERVATION',
          observation_count: 1,
        },
      ],
      provenanceOverride: {
        data_classification: 'HISTORICAL_OBSERVATION',
        is_synthetic: false,
        source_name: 'data.gov.in AGMARKNET',
        selected_variety: 'Finger',
        selected_grade: 'Local',
        earliest_date: '2026-12-10',
        latest_date: '2026-12-18',
        total_observations: 2,
        distinct_dates_count: 2,
      },
    })
  );
  assert.ok(dailyTree.includes('Daily History'));
  assert.ok(dailyTree.includes('Monthly Avg'));
  assert.ok(dailyTree.includes('Price Spread'));
  assert.ok(dailyTree.includes('Finger / Local'));
  assert.ok(dailyTree.includes('2026-12-10 to 2026-12-18'));

  const singleTree = JSON.stringify(
    MarketCharts({
      activeCrop: 'Rice',
      dataOverride: [{ month: '2026-12', price_inr: 2461 }],
      dailyOverride: [
        {
          arrival_date: '2026-12-11',
          min_price: 2400,
          modal_price: 2461,
          max_price: 2500,
          price_unit: 'INR/quintal',
          market: 'Huzurnagar APMC',
          variety: 'Other',
          grade: 'FAQ',
          source_dataset_id: '9ef84268',
          source_name: 'data.gov.in AGMARKNET',
          data_classification: 'ESTIMATED_VALUE',
          observation_count: 1,
        },
      ],
      provenanceOverride: {
        data_classification: 'ESTIMATED_VALUE',
        is_synthetic: false,
        source_name: 'AgroPulse Verified State Aggregate (Telangana)',
      },
    })
  );
  assert.ok(singleTree.includes('Single-Period Verified Price Observation'));
  assert.ok(singleTree.includes('displayed as a bar instead of an interpolated trend line'));

  const emptyTree = JSON.stringify(
    MarketCharts({
      activeCrop: 'Rice',
      dataOverride: [],
      dailyOverride: [],
      provenanceOverride: {
        provenance_status: 'no_verified_market_data',
        is_synthetic: false,
        disclaimer: 'No verified AGMARKNET observations exist for Rice at Bowenpally Market.',
      },
      location: { country: 'India', state: 'Telangana', district: 'Hyderabad', market: 'Bowenpally Market' },
    })
  );
  assert.ok(emptyTree.includes('No verified price observations to plot for Rice at Bowenpally Market.'));
});

test('BenchmarkReferenceCards preserves original currency and unit without INR conversion', async () => {
  const prov = await compileTsModule('src/utils/provenance.ts');
  const modPath = path.resolve('src/components/BenchmarkReferenceCards.tsx');
  const source = fs.readFileSync(modPath, 'utf8');
  const compiled = await transform(source, { loader: 'tsx', format: 'cjs', jsx: 'transform' });

  const mockItems = [
    {
      id: 1,
      source_id: 'global_worldbank_pink_sheet',
      series_code: 'WHEAT_US_HRW',
      original_product_name: 'Wheat, US HRW',
      canonical_crop_id: 'wheat',
      mapping_status: 'EXACT_VERIFIED_MAPPING',
      country_code: 'GLOBAL',
      market_name: '',
      observation_start_date: '2026-11-01',
      observation_end_date: '2026-11-30',
      reference_period: '2026M11',
      price_value: 235.4,
      currency: 'USD',
      measurement_unit: 'USD/mt',
      price_stage: '',
      benchmark_type: 'international_reference',
      source_url: 'https://www.worldbank.org',
    },
  ];

  const reactWithBenchmarks = {
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => (Array.isArray(initial) ? [mockItems, () => {}] : [initial, () => {}]),
    useEffect: () => {},
    useMemo: (fn) => fn(),
  };

  const outMod = { exports: {} };
  new Function('require', 'module', 'exports', compiled.code)(
    (id) => {
      if (id === 'react') return reactWithBenchmarks;
      if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
      if (id === '../api/service') return { fetchInternationalBenchmarks: async () => ({ total: 1, items: mockItems }) };
      if (id === '../utils/provenance') return prov;
      return {};
    },
    outMod,
    outMod.exports
  );

  const rendered = JSON.stringify(outMod.exports.BenchmarkReferenceCards({ cropName: 'Wheat', canonicalCropId: 'wheat' }));
  assert.ok(rendered.includes('World Bank Pink Sheet'));
  assert.ok(rendered.includes('Wheat, US HRW'));
  assert.ok(rendered.includes('USD/mt'));
  assert.ok(rendered.includes('never converted or mixed into INR/quintal'));
});

test('AITutor renders inline bold cleanly without raw asterisks and CropSelector tags verified crops', async () => {
  const aiSource = fs.readFileSync(path.resolve('src/components/AITutor.tsx'), 'utf8');
  const aiCompiled = await transform(aiSource, { loader: 'tsx', format: 'cjs', jsx: 'transform' });

  const reactWithMsg = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      if (Array.isArray(initial)) {
        return [[{ role: 'bot', content: '---\n* **Paddy (Rice)** fits well.\n**Unclosed emphasis' }], () => {}];
      }
      return [initial, () => {}];
    },
    useEffect: () => {},
    useRef: () => ({ current: null }),
  };
  reactWithMsg.default = reactWithMsg;

  const aiMod = { exports: {} };
  new Function('require', 'module', 'exports', aiCompiled.code)(
    (id) => {
      if (id === 'react') return reactWithMsg;
      if (id === 'react-router-dom') return { useLocation: () => ({ search: '' }) };
      if (id === 'framer-motion') return { motion: new Proxy({}, { get: (_, t) => t }), AnimatePresence: ({ children }) => children };
      if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
      if (id === '../api/service') return { chatWithAI: async () => 'ok' };
      return {};
    },
    aiMod,
    aiMod.exports
  );

  const aiTree = JSON.stringify(aiMod.exports.default({ mode: 'embedded', crop: 'Turmeric', locationName: 'Nizamabad' }));
  assert.ok(aiTree.includes('Paddy (Rice)'));
  assert.ok(aiTree.includes('Unclosed emphasis'));
  assert.equal(aiTree.includes('**'), false, 'All raw markdown ** markers must be stripped even on truncated text');
});
