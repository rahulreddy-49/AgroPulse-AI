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

function buildReactMock() {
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
  return reactMock;
}

test('formatInrCurrency & formatIndianNumber handle en-IN grouping, negatives, decimals, large values, and missing inputs', async () => {
  const mod = await compileTsModule('src/utils/formatters.ts');
  const { formatInrCurrency, formatIndianNumber, formatCurrency } = mod;

  assert.equal(formatInrCurrency(1234567), '₹12,34,567');
  assert.equal(formatInrCurrency(2500.5), '₹2,500.50');
  assert.equal(formatInrCurrency(-47500), '-₹47,500');
  assert.equal(formatInrCurrency(-47500.75), '-₹47,500.75');
  assert.equal(formatInrCurrency(0), '₹0');
  assert.equal(formatInrCurrency(null), 'Unavailable');
  assert.equal(formatInrCurrency(undefined), 'Unavailable');
  assert.equal(formatInrCurrency(Number.NaN), 'Unavailable');
  assert.equal(formatInrCurrency(Number.POSITIVE_INFINITY), 'Unavailable');

  assert.equal(formatIndianNumber(123456), '1,23,456');
  assert.equal(formatIndianNumber(null), 'Unavailable');
  assert.equal(formatCurrency(Number.NaN), 'Unavailable');
});

test('ProfitSimulator uses Indian INR formatting and binds htmlFor/id/name on all range sliders', async () => {
  const src = fs.readFileSync(path.resolve('src/components/ProfitSimulator.tsx'), 'utf8');
  assert.equal(src.includes('.toLocaleString()'), false, 'ProfitSimulator must use en-IN helpers instead of locale-default toLocaleString');
  assert.ok(src.includes('htmlFor="profit-sim-area"'));
  assert.ok(src.includes('id="profit-sim-area"'));
  assert.ok(src.includes('name="cultivated_area_acres"'));
  assert.ok(src.includes('htmlFor="profit-sim-yield"'));
  assert.ok(src.includes('id="profit-sim-yield"'));
  assert.ok(src.includes('name="expected_yield_qtl_per_acre"'));
  assert.ok(src.includes('htmlFor="profit-sim-overhead"'));
  assert.ok(src.includes('id="profit-sim-overhead"'));
  assert.ok(src.includes('name="overhead_cost_inr"'));

  const provMod = await compileTsModule('src/utils/provenance.ts');
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const simMod = await compileTsModule('src/components/ProfitSimulator.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'framer-motion') return { motion: new Proxy({}, { get: (_, t) => t }) };
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id === '../utils/provenance') return provMod;
    if (id === '../utils/formatters') return fmtMod;
    return {};
  });

  const tree = JSON.stringify(simMod.default({ initialCrop: 'Turmeric', marketPrice: 12500.5 }));
  assert.ok(tree.includes('₹12,500.50'));
  assert.ok(tree.includes('₹25,00,100'));
  assert.ok(tree.includes('₹24,82,100'));

  // Missing/invalid market price safely falls back cleanly without NaN
  const nanTree = JSON.stringify(simMod.default({ initialCrop: 'Wheat', marketPrice: null }));
  assert.equal(nanTree.includes('NaN'), false);
  assert.ok(nanTree.includes('₹2,500'));
});

test('AITutor enforces Enter-to-send, Shift+Enter newline via textarea, duplicate-send lock, and wrapping mobile chips', () => {
  const src = fs.readFileSync(path.resolve('src/components/AITutor.tsx'), 'utf8');
  assert.ok(src.includes('<textarea'), 'AITutor input must be a textarea so Shift+Enter inserts a newline');
  assert.ok(src.includes('e.key === \'Enter\'') && src.includes('window.addEventListener(\'keydown\''));
  assert.ok(src.includes('inFlightRef.current'));
  assert.ok(src.includes('disabled={isTyping}'));
  assert.ok(src.includes('whitespace-pre-wrap'));
  assert.ok(src.includes('flex-wrap gap-1.5'));
  assert.ok(src.includes('aria-label="Clear conversation"'));
  assert.ok(src.includes('aria-label="Send message"'));
  assert.ok(src.includes('name="ai_tutor_message"'));
});

test('LandingPage links directly to /forecasts route on desktop and mobile layouts', () => {
  const src = fs.readFileSync(path.resolve('src/pages/LandingPage.tsx'), 'utf8');
  assert.ok(src.includes('to="/forecasts"'));
  assert.ok(src.includes("to: '/forecasts'"));
  assert.ok(src.includes('Statistical Forecasts'));
  assert.ok(src.includes('FORECASTS'));
});

test('ArbitragePanel includes in-tab CropSelector, clears stale crop results, and exposes error/empty states', () => {
  const src = fs.readFileSync(path.resolve('src/components/ArbitragePanel.tsx'), 'utf8');
  assert.ok(src.includes('<CropSelector'));
  assert.ok(src.includes('inputId="arbitrage-crop-select"'));
  assert.ok(src.includes('name="arbitrage_crop"'));
  assert.ok(src.includes('requestIdRef.current'));
  assert.ok(src.includes('setData(null)'));
  assert.ok(src.includes('Unable to load market arbitrage spread'));
  assert.ok(src.includes('No arbitrage spread routes available'));

  const dashSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes('<ArbitragePanel'));
  assert.ok(dashSrc.includes('onCropChange={handleManualCropChange}'));
});

test('Accessibility sweep: audited form controls declare id, name, and explicit label or aria-label', () => {
  const checks = [
    ['src/pages/Dashboard.tsx', ['id="dashboard-quick-search"', 'name="quick_search"', 'id="dashboard-variety-series-select"', 'name="variety_series"']],
    ['src/components/PredictionCard.tsx', ['htmlFor="pred-crop-select"', 'name="target_crop"', 'htmlFor="pred-demand-slider"', 'name="demand_index"', 'htmlFor="pred-rainfall-input"', 'htmlFor="pred-temp-input"', 'htmlFor="pred-region-select"']],
    ['src/components/DataUpload.tsx', ['id="ml-csv-file-input"', 'name="csv_file"', 'htmlFor="ml-admin-api-key"', 'id="ml-admin-api-key"', 'name="admin_api_key"']],
    ['src/components/LocationSelector.tsx', ['`${idPrefix}-country-select`', '`${idPrefix}-state-select`', '`${idPrefix}-district-select`', '`${idPrefix}-market-select`']],
    ['src/components/explorer/AdminHierarchyPanel.tsx', ['id="electoral-state-filter"', 'name="electoral_state"', 'id="electoral-type-filter"', 'name="electoral_type"', 'id="explorer-country-select"']],
    ['src/components/DiseaseScanner.tsx', ['id: \'disease-leaf-image-input\'', 'name: \'leaf_image\'']],
  ];

  for (const [relPath, tokens] of checks) {
    const content = fs.readFileSync(path.resolve(relPath), 'utf8');
    for (const token of tokens) {
      assert.ok(content.includes(token), `Missing ${token} in ${relPath}`);
    }
  }
});
