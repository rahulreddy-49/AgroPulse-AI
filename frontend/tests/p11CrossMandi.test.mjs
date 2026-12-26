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

function buildReactMock(stateOverrides = []) {
  let stateIdx = 0;
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) =>
      typeof type === 'function' ? type({ ...(props || {}), children }) : { type, props: props || {}, children },
    Fragment: 'Fragment',
    useState: (initial) => {
      const idx = stateIdx++;
      const val = idx < stateOverrides.length ? stateOverrides[idx] : typeof initial === 'function' ? initial() : initial;
      return [val, () => {}];
    },
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (initial) => ({ current: initial }),
  };
  reactMock.default = reactMock;
  return reactMock;
}

test('marketComparisonService builds clean API params and preserves abort signals', async () => {
  const calls = [];
  const svcMod = await compileTsModule('src/api/marketComparisonService.ts', (id) => {
    if (id === './service') {
      return {
        __esModule: true,
        default: {
          get: async (url, config) => {
            calls.push({ url, config });
            return { data: { ok: true } };
          },
        },
      };
    }
    return {};
  });

  const controller = new AbortController();
  await svcMod.fetchComparableCommodities({ min_markets: 2, limit: 50 }, controller.signal);
  await svcMod.fetchCrossMandiComparison(
    { crop: 'wheat', state: 'Maharashtra', variety: 'Dara', freshness_days: 30 },
    controller.signal
  );

  assert.equal(calls[0].url, '/markets/compare/commodities');
  assert.equal(calls[1].url, '/markets/compare');
  assert.equal(calls[1].config.params.crop, 'wheat');
  assert.equal(calls[1].config.params.state, 'Maharashtra');
  assert.equal(calls[1].config.signal, controller.signal);
});

test('CrossMandiIntelligenceView renders loading, error, insufficient-data, and available cross-mandi spread states', async () => {
  const src = fs.readFileSync(path.resolve('src/components/markets/CrossMandiIntelligenceView.tsx'), 'utf8');
  assert.ok(src.includes('connectNulls={false}'), 'Historical trends must never interpolate missing dates');
  assert.ok(src.includes('ResponsiveTable'), 'Markets table must use ResponsiveTable for 320px/390px support');
  assert.ok(src.includes('Observed Price Difference != Net Profit'));
  assert.ok(src.includes('Verified AGMARKNET Cross-Mandi Comparison'));

  const iconsProxy = new Proxy({}, { get: (_, n) => () => ({ type: String(n) }) });
  const rechartsProxy = new Proxy({}, { get: (_, n) => ({ children }) => ({ type: String(n), children }) });

  const renderWithState = async (stateOverrides) => {
    const reactMock = buildReactMock(stateOverrides);
    const fmtMod = await compileTsModule('src/utils/formatters.ts');
    const uiBtn = await compileTsModule('src/components/ui/Button.tsx', (id) =>
      id === 'react' ? reactMock : {}
    );
    const uiCard = await compileTsModule('src/components/ui/Card.tsx', (id) =>
      id === 'react' ? reactMock : id === 'lucide-react' ? iconsProxy : {}
    );
    const uiForm = await compileTsModule('src/components/ui/FormControls.tsx', (id) =>
      id === 'react' ? reactMock : {}
    );
    const uiState = await compileTsModule('src/components/ui/StateViews.tsx', (id) =>
      id === 'react' ? reactMock : id === 'lucide-react' ? iconsProxy : id === './Button' ? uiBtn : {}
    );
    const viewMod = await compileTsModule('src/components/markets/CrossMandiIntelligenceView.tsx', (id) => {
      if (id === 'react') return reactMock;
      if (id === 'lucide-react') return iconsProxy;
      if (id === 'recharts') return rechartsProxy;
      if (id === '../../api/marketComparisonService') {
        return {
          fetchComparableCommodities: async () => ({ items: [] }),
          fetchCrossMandiComparison: async () => ({}),
        };
      }
      if (id === '../../utils/formatters') return fmtMod;
      if (id === '../../utils/geoRequestLifecycle') return { isRequestCancellation: () => false };
      if (id === '../ui') return { ...uiBtn, ...uiCard, ...uiForm, ...uiState };
      return {};
    });
    return JSON.stringify(viewMod.CrossMandiIntelligenceView({ initialCrop: 'wheat' }));
  };

  // Loading state (comparison = null, loading = true)
  const loadingTree = await renderWithState([[], true, null, 'wheat', '', '', '', '', '', '', '', '30', null, true, null]);
  assert.ok(loadingTree.includes('Querying verified SQLite market observations across mandis'));

  // Error state
  const errTree = await renderWithState([[], false, null, 'wheat', '', '', '', '', '', '', '', '30', null, false, 'Backend offline']);
  assert.ok(errTree.includes('Cross-mandi comparison failed'));
  assert.ok(errTree.includes('Backend offline'));

  // Insufficient data state
  const insuffTree = await renderWithState([
    [],
    false,
    null,
    'eggplant',
    '',
    '',
    '',
    '',
    '',
    '',
    '',
    '30',
    {
      status: 'INSUFFICIENT_DATA',
      status_reason: 'Only 1 comparable market found for Eggplant.',
      available_variety_groups: [],
      markets: [],
      opportunities: [],
      historical_trends: [],
      exclusions: ['Excluded 2 unsupported rows.'],
    },
    false,
    null,
  ]);
  assert.ok(insuffTree.includes('Insufficient comparable observations'));
  assert.ok(insuffTree.includes('Only 1 comparable market found for Eggplant.'));

  // Available comparison state with verified vs unverified coords
  const availTree = await renderWithState([
    [{ canonical_crop_id: 'wheat', display_name: 'Wheat', distinct_markets: 40, observation_count: 100 }],
    false,
    null,
    'wheat',
    'Dara',
    'FAQ',
    '',
    '',
    '',
    '',
    '',
    '30',
    {
      status: 'AVAILABLE',
      status_reason: 'Compared 2 verified mandis.',
      query_context: {
        crop: 'wheat',
        resolved_crop_id: 'wheat',
        display_crop: 'Wheat',
        variety: 'Dara',
        grade: 'FAQ',
        state: null,
        district: null,
        market: null,
        date_from: '2026-11-18',
        date_to: '2026-12-18',
        freshness_days: 30,
        max_pair_date_gap_days: 14,
        matched_unit: 'INR/quintal',
      },
      available_variety_groups: [
        { variety: 'Dara', grade: 'FAQ', price_unit: 'INR/quintal', observation_count: 10, market_count: 2, earliest_date: '2026-12-01', latest_date: '2026-12-10', is_selected: true },
      ],
      comparison_confidence: 'MODERATE',
      confidence_reasons: ['2 comparable markets within <=14d cross-market date spread.'],
      spread_summary: {
        comparable_market_count: 2,
        total_observations: 4,
        highest_price: 3200,
        highest_market_name: 'APMC Sangli',
        highest_market_state: 'Maharashtra',
        highest_arrival_date: '2026-12-10',
        lowest_price: 2600,
        lowest_market_name: 'APMC Sehore',
        lowest_market_state: 'Madhya Pradesh',
        lowest_arrival_date: '2026-12-10',
        mean_price: 2900,
        median_price: 2900,
        absolute_spread: 600,
        percentage_spread: 23.08,
        price_unit: 'INR/quintal',
        currency: 'INR',
        anchor_latest_date: '2026-12-10',
        date_spread_days: 0,
        date_alignment_disclosed: true,
      },
      markets: [
        {
          market_key: 'MKT_SANGLI',
          canonical_market_id: 'MKT_SANGLI',
          market_name: 'APMC Sangli',
          state: 'Maharashtra',
          district: 'Sangli',
          variety: 'Dara',
          grade: 'FAQ',
          price_unit: 'INR/quintal',
          source_price_unit: 'INR/quintal',
          currency: 'INR',
          latest_arrival_date: '2026-12-10',
          earliest_arrival_date: '2026-12-01',
          observation_count: 2,
          latest_modal_price: 3200,
          latest_min_price: 3000,
          latest_max_price: 3400,
          period_mean_modal_price: 3150,
          period_median_modal_price: 3150,
          period_min_modal_price: 3100,
          period_max_modal_price: 3200,
          volatility_pct: 2.24,
          freshness_days: 8,
          freshness_status: 'RECENT',
          date_gap_vs_anchor_days: 0,
          coordinates_verified: true,
          lat: 16.85,
          lng: 74.58,
          coordinate_granularity: 'city',
          source_dataset_id: 'src1',
          source_name: 'AGMARKNET',
          verification_status: 'verified_official',
        },
        {
          market_key: 'MKT_SEHORE',
          canonical_market_id: null,
          market_name: 'APMC Sehore',
          state: 'Madhya Pradesh',
          district: 'Sehore',
          variety: 'Dara',
          grade: 'FAQ',
          price_unit: 'INR/quintal',
          source_price_unit: 'INR/quintal',
          currency: 'INR',
          latest_arrival_date: '2026-12-10',
          earliest_arrival_date: '2026-12-01',
          observation_count: 2,
          latest_modal_price: 2600,
          latest_min_price: 2500,
          latest_max_price: 2700,
          period_mean_modal_price: 2600,
          period_median_modal_price: 2600,
          period_min_modal_price: 2600,
          period_max_modal_price: 2600,
          volatility_pct: 0,
          freshness_days: 8,
          freshness_status: 'RECENT',
          date_gap_vs_anchor_days: 0,
          coordinates_verified: false,
          lat: null,
          lng: null,
          coordinate_granularity: 'none',
          source_dataset_id: 'src1',
          source_name: 'AGMARKNET',
          verification_status: 'verified_official',
        },
      ],
      opportunities: [
        {
          commodity: 'Wheat',
          canonical_crop_id: 'wheat',
          variety: 'Dara',
          grade: 'FAQ',
          origin_market_name: 'APMC Sehore',
          origin_state: 'Madhya Pradesh',
          origin_district: 'Sehore',
          origin_market_id: null,
          origin_date: '2026-12-10',
          origin_modal_price: 2600,
          origin_obs_count: 2,
          origin_coords_verified: false,
          destination_market_name: 'APMC Sangli',
          destination_state: 'Maharashtra',
          destination_district: 'Sangli',
          destination_market_id: 'MKT_SANGLI',
          destination_date: '2026-12-10',
          destination_modal_price: 3200,
          destination_obs_count: 2,
          destination_coords_verified: true,
          price_unit: 'INR/quintal',
          currency: 'INR',
          observed_price_difference: 600,
          percentage_difference: 23.08,
          observation_date_gap_days: 0,
          freshness_days: 8,
          freshness_status: 'RECENT',
          geographic_confidence: 'VERIFIED_ONE',
          distance_km: null,
          opportunity_label: 'Potential price opportunity',
          profit_disclaimer: 'Observed price difference only — not net profit.',
          exclusions: ['Distance omitted: at least one market lacks verified coordinates.'],
        },
      ],
      historical_trends: [
        {
          market_key: 'MKT_SANGLI',
          market_name: 'APMC Sangli',
          state: 'Maharashtra',
          district: 'Sangli',
          variety: 'Dara',
          grade: 'FAQ',
          observation_count: 2,
          points: [{ arrival_date: '2026-12-10', modal_price: 3200, min_price: 3000, max_price: 3400, price_unit: 'INR/quintal' }],
        },
      ],
      exclusions: ['1 of 2 compared market(s) lack verified finite coordinates.'],
      provenance: {
        source_datasets: ['src1'],
        source_names: ['AGMARKNET'],
        data_classification: 'HISTORICAL_OBSERVATION',
        is_synthetic: false,
        coverage_scope: 'India-focused AGMARKNET wholesale market observations (not globally complete)',
        commodity_matching_rule: 'Canonical match',
        unit_normalization_rule: 'INR/quintal',
        disclaimer: 'Historical official AGMARKNET observations',
      },
    },
    false,
    null,
  ]);

  assert.ok(availTree.includes('APMC Sangli'));
  assert.ok(availTree.includes('APMC Sehore'));
  assert.ok(availTree.includes('Potential price opportunity'));
  assert.ok(availTree.includes('Distance Omitted (Coords Unverified)'));
  assert.ok(availTree.includes('HISTORICAL_OBSERVATION'));
});

test('MarketComparisonPage routes cleanly and Dashboard disables synthetic arbitrage in live mode', () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('MarketComparisonPage'));
  assert.ok(appSrc.includes('path="/markets/compare"'));

  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  assert.ok(navSrc.includes("id: 'compare'"));
  assert.ok(navSrc.includes("status: 'implemented'"));

  const dashSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes('CrossMandiIntelligenceView'));
  assert.ok(dashSrc.includes('isDemo ?'));
});
