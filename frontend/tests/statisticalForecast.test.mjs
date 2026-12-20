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

function normalizeText(str) {
  return str.replace(/\s+/g, ' ').replace(/\(\s+/g, '(').replace(/\s+\)/g, ')').trim();
}

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) {
    let out = '';
    for (const item of node) {
      const part = collectText(item);
      if (!part) continue;
      if (out && typeof item === 'object' && !Array.isArray(item)) out += ' ';
      else if (out && !out.endsWith(' ') && !part.startsWith(' ') && typeof node[node.indexOf(item) - 1] === 'object') out += ' ';
      out += part;
    }
    return normalizeText(out);
  }
  if (typeof node === 'object') {
    const propsText = Object.entries(node.props || {})
      .filter(([k]) => k !== 'children')
      .map(([, v]) => (typeof v === 'string' ? v : ''))
      .join(' ');
    return normalizeText(`${propsText} ${collectText(node.children)} ${collectText(node.props?.children)}`);
  }
  return '';
}

function findNodes(node, predicate, acc = []) {
  if (!node || typeof node !== 'object') return acc;
  if (Array.isArray(node)) {
    for (const item of node) findNodes(item, predicate, acc);
    return acc;
  }
  if (predicate(node)) acc.push(node);
  findNodes(node.children, predicate, acc);
  findNodes(node.props?.children, predicate, acc);
  return acc;
}

function renderElement(el) {
  if (!el || typeof el !== 'object') return el;
  if (Array.isArray(el)) return el.map(renderElement);
  if (typeof el.type === 'function') {
    const rendered = el.type({ ...(el.props || {}), children: el.children });
    return renderElement(rendered);
  }
  return {
    ...el,
    children: renderElement(el.children),
    props: el.props ? { ...el.props, children: renderElement(el.props.children) } : {},
  };
}

function buildMockRequire(overrides = {}, stateQueue = []) {
  let stateIdx = 0;
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      if (stateIdx < stateQueue.length) {
        const val = stateQueue[stateIdx++];
        return [val, () => {}];
      }
      return [typeof initial === 'function' ? initial() : initial, () => {}];
    },
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (val) => ({ current: val }),
  };
  reactMock.default = reactMock;

  return (id) => {
    if (overrides[id]) return overrides[id];
    if (id === 'react') return reactMock;
    if (id === 'react-router-dom') {
      return { useNavigate: () => () => {} };
    }
    if (id === 'lucide-react') {
      return new Proxy(
        {},
        {
          get: (_, prop) => (props) => ({ type: `Icon_${String(prop)}`, props: props || {}, children: [] }),
        }
      );
    }
    if (id === 'recharts') {
      return new Proxy(
        {},
        {
          get: (_, prop) => (props) => ({
            type: `Recharts_${String(prop)}`,
            props: props || {},
            children: props?.children || [],
          }),
        }
      );
    }
    return {};
  };
}

const SAMPLE_PROVENANCE = {
  data_classification: 'HISTORICAL_OBSERVATION',
  provenance_type: 'REAL_VERIFIED_AGMARKNET_STATISTICAL_BASELINE',
  is_synthetic: false,
  is_production_ml_model: false,
  quarantined_ml_model_used: false,
  source_dataset_ids: ['35985678-0d79-46b4-9ed6-6f13308a1d24'],
  source_names: ['data.gov.in AGMARKNET Historical'],
  verification_status: 'verified_official',
  note: 'Verified historical AGMARKNET statistical baseline.',
};

function makeForecast(overrides = {}) {
  return {
    status: 'FORECAST_AVAILABLE',
    ineligibility_reason: null,
    canonical_crop_id: 'wheat',
    crop_name: 'Wheat',
    market_id: 'IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc',
    market_name: 'Banthara APMC',
    state: 'Uttar Pradesh',
    district: 'Lucknow',
    variety: 'Dara',
    grade: 'FAQ',
    horizon_steps: 1,
    horizon_definition: '1 next valid verified observation step(s), NOT 1 calendar day.',
    forecast_origin_date: '2026-12-17',
    latest_observation_date: '2026-12-17',
    latest_observed_modal_price: 2990,
    forecast_value: 2988.39,
    currency: 'INR',
    price_unit: 'INR/quintal',
    selected_method: 'rolling_mean_3',
    selection_status: 'VALIDATED_WINNER',
    validation_origin_count: 346,
    naive_last_validation_mae: 50.04,
    rolling_mean_3_validation_mae: 48.89,
    validation_date_range: { start_date: '2025-12-01', end_date: '2026-12-16' },
    prediction_interval_status: 'AVAILABLE_EMPIRICAL_QUANTILE',
    prediction_interval_lower: 2948.32,
    prediction_interval_upper: 3043.75,
    interval_method: 'empirical_oos_residual_quantiles_p10_p90',
    interval_error_sample_count: 250,
    interval_calibration_date_range: { start_date: '2026-03-01', end_date: '2026-12-16' },
    historical_observation_count: 376,
    maximum_historical_step_gap_days: 27,
    tail_step_gaps_days: [1, 1],
    estimated_target_calendar_days_median: 1.0,
    calendar_estimate_disclaimer: 'Empirical median from past valid transitions and NOT a guaranteed market schedule.',
    source_provenance: SAMPLE_PROVENANCE,
    generated_at: '2026-12-19T12:00:00+00:00',
    ...overrides,
  };
}

test('API client supports coverage, paginated series, forecast, HTTP/network/invalid errors, and cancellation', async () => {
  const apiSvc = await compileTsModule('src/api/statisticalForecastService.ts', (id) => {
    if (id === './service') return { default: { get: async () => { throw new Error('unused default'); } } };
    return {};
  });

  // 1. Coverage endpoint success
  const mockCov = {
    total_verified_linked_observations: 3120,
    total_verified_linked_series: 153,
    series_meeting_min_50_observations: 15,
    series_below_min_50_observations: 138,
    horizon_status_breakdown: { 'h=1': { FORECAST_AVAILABLE: 12, GAP_EXCLUSION: 3, INSUFFICIENT_DATA: 138 } },
    source_dataset_ids: ['35985678-0d79-46b4-9ed6-6f13308a1d24'],
    earliest_observation_date: '2024-06-06',
    latest_observation_date: '2026-12-18',
    forecast_availability_note: 'Honest gate note.',
    source_provenance: SAMPLE_PROVENANCE,
    generated_at: '2026-12-19T12:00:00+00:00',
  };
  const covRes = await apiSvc.fetchStatisticalCoverage({
    client: { get: async (url) => (url === '/forecast/statistical/coverage' ? { data: mockCov } : {}) },
  });
  assert.equal(covRes.total_verified_linked_series, 153);

  // 2. Paginated series fetch
  let calls = 0;
  const pageClient = {
    get: async (_url, cfg) => {
      calls += 1;
      const offset = cfg.params.offset;
      if (offset === 0) {
        return {
          data: {
            total: 2,
            limit: 200,
            offset: 0,
            items: [{ series_id: 's1', canonical_crop_id: 'wheat', crop_name: 'Wheat', market_id: 'm1', market_name: 'M1', variety: 'Dara', grade: 'FAQ', valid_observation_count: 100, overall_eligible: true, horizon_statuses: { 'h=1': 'FORECAST_AVAILABLE' }, horizon_selected_methods: {} }],
            source_provenance: SAMPLE_PROVENANCE,
          },
        };
      }
      return {
        data: {
          total: 2,
          limit: 200,
          offset: 1,
          items: [{ series_id: 's2', canonical_crop_id: 'turmeric', crop_name: 'Turmeric', market_id: 'm2', market_name: 'M2', variety: 'Finger', grade: 'Local', valid_observation_count: 219, overall_eligible: true, horizon_statuses: { 'h=1': 'FORECAST_AVAILABLE' }, horizon_selected_methods: {} }],
          source_provenance: SAMPLE_PROVENANCE,
        },
      };
    },
  };
  const allSer = await apiSvc.fetchAllStatisticalSeries({}, { client: pageClient });
  assert.equal(calls, 2);
  assert.equal(allSer.items.length, 2);

  // 3. Forecast endpoint success & invalid horizon guard
  const multiRes = await apiSvc.fetchStatisticalForecast(
    { marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ', horizons: [1, 3, 7] },
    {
      client: {
        get: async (url, cfg) => {
          assert.equal(url, '/forecast/statistical/m1/wheat');
          assert.equal(cfg.params.h, '1,3,7');
          assert.equal(cfg.params.variety, 'Dara');
          return {
            data: {
              canonical_crop_id: 'wheat',
              crop_name: 'Wheat',
              market_id: 'm1',
              market_name: 'M1',
              variety: 'Dara',
              grade: 'FAQ',
              requested_horizons: [1, 3, 7],
              forecasts: { 'h=1': makeForecast() },
              source_provenance: SAMPLE_PROVENANCE,
              generated_at: '2026-12-19T12:00:00Z',
            },
          };
        },
      },
    }
  );
  assert.equal(multiRes.forecasts['h=1'].forecast_value, 2988.39);

  await assert.rejects(
    () => apiSvc.fetchStatisticalForecast({ marketId: 'm1', cropId: 'wheat', horizons: [2] }),
    (err) => err.status === 400 && err.code === 'INVALID_ARGUMENT'
  );

  // 4. HTTP 400, 404, 422, 500 error preservation
  for (const statusCode of [400, 404, 422, 500]) {
    await assert.rejects(
      () =>
        apiSvc.fetchStatisticalForecast(
          { marketId: 'm1', cropId: 'wheat' },
          {
            client: {
              get: async () => {
                throw { response: { status: statusCode, data: { detail: `Err ${statusCode}` } } };
              },
            },
          }
        ),
      (err) => err.status === statusCode && err.code === 'HTTP_ERROR' && err.detail.includes(`Err ${statusCode}`)
    );
  }

  // 5. Network error
  await assert.rejects(
    () =>
      apiSvc.fetchStatisticalCoverage({
        client: {
          get: async () => {
            throw { request: {}, message: 'Network Error' };
          },
        },
      }),
    (err) => err.status === null && err.code === 'NETWORK_ERROR'
  );

  // 6. Malformed response shape
  await assert.rejects(
    () => apiSvc.fetchStatisticalCoverage({ client: { get: async () => ({ data: { bad: true } }) } }),
    (err) => err.code === 'INVALID_RESPONSE'
  );

  // 7. Request cancellation
  await assert.rejects(
    () =>
      apiSvc.fetchStatisticalSeries(
        {},
        {
          client: {
            get: async () => {
              throw { name: 'CanceledError', code: 'ERR_CANCELED' };
            },
          },
        }
      ),
    (err) => err.code === 'ABORTED' && err.isCanceled === true
  );

  // 8. Observation filtering strictly preserves variety, grade, verified_official, and chronological order
  const filteredObs = apiSvc.filterExactSeriesObservations(
    [
      { id: 2, arrival_date: '2026-12-05', modal_price: 2900, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
      { id: 1, arrival_date: '2026-12-01', modal_price: 2880, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
      { id: 3, arrival_date: '2026-12-03', modal_price: 2700, variety: 'Lokwan', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
      { id: 4, arrival_date: '2026-12-04', modal_price: 2800, variety: 'Dara', grade: 'FAQ', verification_status: 'unverified', is_synthetic: false },
      { id: 5, arrival_date: '2026-12-06', modal_price: -5, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
    ],
    { variety: 'Dara', grade: 'FAQ' }
  );
  assert.deepEqual(
    filteredObs.map((o) => o.arrival_date),
    ['2026-12-01', '2026-12-05']
  );
});

test('Helpers preserve true calendar spacing, omit unavailable forecast markers, and require exact selection', async () => {
  const helpers = await compileTsModule('src/utils/statisticalForecastHelpers.ts');

  // Verify no intermediate fabricated dates on a 10-day gap
  const obs = [
    { id: 1, arrival_date: '2026-11-01', modal_price: 2800, min_price: 2750, max_price: 2850, price_unit: 'INR/quintal', variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
    { id: 2, arrival_date: '2026-11-11', modal_price: 2950, min_price: 2900, max_price: 3000, price_unit: 'INR/quintal', variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
  ];
  const payloadAvailable = helpers.buildChartPayload(obs, makeForecast({ forecast_origin_date: '2026-11-11', estimated_target_calendar_days_median: 3 }));
  assert.equal(payloadAvailable.historicalPoints.length, 2);
  assert.equal(payloadAvailable.historicalPoints[1].timestamp - payloadAvailable.historicalPoints[0].timestamp, 10 * 86_400_000);
  assert.equal(payloadAvailable.forecastPoint.estimatedDate, '2026-11-14');

  // Unavailable forecast must not produce a forecast point
  const payloadUnavailable = helpers.buildChartPayload(obs, makeForecast({ status: 'GAP_EXCLUSION', forecast_value: null }));
  assert.equal(payloadUnavailable.historicalPoints.length, 2);
  assert.equal(payloadUnavailable.forecastPoint, null);
});

test('Result card renders all 7 eligibility statuses without zero substitution, and preserves negative empirical intervals', async () => {
  const helpers = await compileTsModule('src/utils/statisticalForecastHelpers.ts');
  const req = buildMockRequire({ '../../utils/statisticalForecastHelpers': helpers });
  const Card = (await compileTsModule('src/components/forecast/StatisticalForecastResultCard.tsx', req)).default;

  // All 6 unavailable statuses + FORECAST_AVAILABLE
  const unavailableStatuses = [
    'INSUFFICIENT_DATA',
    'INSUFFICIENT_VALIDATION_EVIDENCE',
    'INSUFFICIENT_HISTORY_FOR_HORIZON',
    'GAP_EXCLUSION',
    'NO_VALID_OBSERVATIONS',
    'SERIES_NOT_FOUND',
  ];

  for (const st of unavailableStatuses) {
    const tree = renderElement({
      type: Card,
      props: {
        forecast: makeForecast({
          status: st,
          forecast_value: null,
          selected_method: null,
          ineligibility_reason: `Reason for ${st}`,
          prediction_interval_status: 'UNAVAILABLE_INSUFFICIENT_ERRORS',
          prediction_interval_lower: null,
          prediction_interval_upper: null,
        }),
        loading: false,
        hasEligibleAlternatives: true,
        onSelectEligibleExample: () => {},
      },
      children: [],
    });
    const text = collectText(tree);
    assert.ok(text.includes(st), `Expected ${st} status badge in output`);
    assert.ok(text.includes('Point Estimate: Unavailable'));
    assert.ok(!text.includes('₹0'), 'Must never display ₹0 for unavailable forecast');
    assert.ok(text.includes(helpers.ELIGIBILITY_STATUS_META[st].explanation));
  }

  // FORECAST_AVAILABLE with negative lower bound preserved un-clamped and required disclaimer
  const negTree = renderElement({
    type: Card,
    props: {
      forecast: makeForecast({
        forecast_value: 50,
        selected_method: 'naive_last',
        selection_status: 'CONSERVATIVE_FALLBACK_INCONCLUSIVE_MARGIN',
        prediction_interval_lower: -33.33,
        prediction_interval_upper: 120.5,
      }),
      loading: false,
      hasEligibleAlternatives: true,
    },
    children: [],
  });
  const negText = collectText(negTree);
  assert.ok(negText.includes('FORECAST_AVAILABLE'));
  assert.ok(negText.includes('-33.33'));
  assert.ok(negText.includes(helpers.EMPIRICAL_INTERVAL_DISCLAIMER));
  assert.ok(negText.includes('Conservative fallback to naive_last'));

  // Unavailable interval cleanly displayed
  const noIntTree = renderElement({
    type: Card,
    props: {
      forecast: makeForecast({
        prediction_interval_status: 'UNAVAILABLE_INSUFFICIENT_ERRORS',
        prediction_interval_lower: null,
        prediction_interval_upper: null,
        interval_error_sample_count: 18,
      }),
      loading: false,
      hasEligibleAlternatives: false,
    },
    children: [],
  });
  const noIntText = collectText(noIntTree);
  assert.ok(noIntText.includes('UNAVAILABLE_INSUFFICIENT_ERRORS'));
  assert.ok(noIntText.includes('18 out-of-sample errors'));
});

test('StatisticalForecastPage enforces explicit variety/grade disambiguation and exposes horizon & method transparency', async () => {
  const helpers = await compileTsModule('src/utils/statisticalForecastHelpers.ts');
  const apiSvc = await compileTsModule('src/api/statisticalForecastService.ts', (id) => {
    if (id === './service') return { default: { get: async () => ({}) } };
    return {};
  });

  const multiSubSeries = [
    {
      series_id: 'wheat_badnawar_wheat_faq',
      canonical_crop_id: 'wheat',
      crop_name: 'Wheat',
      market_id: 'IN_AGMARKNET_mp_badnawar',
      market_name: 'Badnawar APMC',
      state: 'Madhya Pradesh',
      district: 'Dhar',
      variety: 'Wheat',
      grade: 'FAQ',
      valid_observation_count: 330,
      first_observation_date: '2025-11-01',
      last_observation_date: '2026-12-17',
      price_unit: 'INR/quintal',
      maximum_historical_step_gap_days: 5,
      overall_eligible: true,
      horizon_statuses: { 'h=1': 'FORECAST_AVAILABLE', 'h=3': 'FORECAST_AVAILABLE', 'h=7': 'FORECAST_AVAILABLE' },
      horizon_selected_methods: { 'h=1': 'rolling_mean_3' },
    },
    {
      series_id: 'wheat_badnawar_lokwan_faq',
      canonical_crop_id: 'wheat',
      crop_name: 'Wheat',
      market_id: 'IN_AGMARKNET_mp_badnawar',
      market_name: 'Badnawar APMC',
      state: 'Madhya Pradesh',
      district: 'Dhar',
      variety: 'Lokwan',
      grade: 'FAQ',
      valid_observation_count: 84,
      first_observation_date: '2025-11-01',
      last_observation_date: '2026-12-16',
      price_unit: 'INR/quintal',
      maximum_historical_step_gap_days: 44,
      overall_eligible: false,
      horizon_statuses: { 'h=1': 'GAP_EXCLUSION', 'h=3': 'GAP_EXCLUSION', 'h=7': 'GAP_EXCLUSION' },
      horizon_selected_methods: {},
    },
  ];

  // State slots in StatisticalForecastPage useState order:
  // 0 coverage, 1 coverageLoading, 2 coverageError,
  // 3 allSeries, 4 seriesLoading, 5 seriesError,
  // 6 eligibleOnly, 7 selectedCropId, 8 selectedMarketId,
  // 9 selectedVariety, 10 selectedGrade, 11 selectedHorizon,
  // 12 multiForecast, 13 forecastLoading, 14 forecastError,
  // 15 observations, 16 obsLoading, 17 obsError
  const stateValues = [
    null, false, null,
    multiSubSeries, false, null,
    false, 'wheat', 'IN_AGMARKNET_mp_badnawar',
    null, null, 1,
    null, false, null,
    [], false, null,
  ];

  const noopComp = () => ({ type: 'MockPanel', props: {}, children: [] });
  const methodReq = buildMockRequire({ '../../utils/statisticalForecastHelpers': helpers });
  const MethodPanel = (await compileTsModule('src/components/forecast/StatisticalMethodTransparencyPanel.tsx', methodReq)).default;

  const pageReq = buildMockRequire(
    {
      '../api/statisticalForecastService': apiSvc,
      '../utils/statisticalForecastHelpers': helpers,
      '../components/forecast/StatisticalCoverageSummary': { __esModule: true, default: noopComp },
      '../components/forecast/StatisticalForecastResultCard': { __esModule: true, default: noopComp },
      '../components/forecast/StatisticalHistoryChart': { __esModule: true, default: noopComp },
      '../components/forecast/StatisticalMethodTransparencyPanel': { __esModule: true, default: MethodPanel },
    },
    stateValues
  );

  const Page = (await compileTsModule('src/pages/StatisticalForecastPage.tsx', pageReq)).default;
  const tree = renderElement({ type: Page, props: { embedded: false }, children: [] });
  const text = collectText(tree);

  // Must explicitly show disambiguation when variety & grade are null on multi-subseries market
  assert.ok(text.includes('Multiple variety and grade series exist for this crop and market.'));
  assert.ok(text.includes('Wheat / FAQ (330 obs)'));
  assert.ok(text.includes('Lokwan / FAQ (84 obs)'));

  // Horizon steps and calendar disclaimer
  assert.ok(text.includes('h=1 observation step'));
  assert.ok(text.includes('h=3 observation steps'));
  assert.ok(text.includes('h=7 observation steps'));
  assert.ok(text.includes('not fixed calendar days'));

  // Method transparency copy
  assert.ok(text.includes('Uses the latest observed market price as the forecast.'));
  assert.ok(text.includes('Uses the average of the latest three eligible observations.'));
});

test('StatisticalHistoryChart preserves original dates and unit axis labels', async () => {
  const helpers = await compileTsModule('src/utils/statisticalForecastHelpers.ts');
  const req = buildMockRequire({ '../../utils/statisticalForecastHelpers': helpers });
  const Chart = (await compileTsModule('src/components/forecast/StatisticalHistoryChart.tsx', req)).default;

  const obs = [
    { id: 1, arrival_date: '2026-12-01', modal_price: 2900, min_price: 2850, max_price: 2950, price_unit: 'INR/quintal', variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
    { id: 2, arrival_date: '2026-12-10', modal_price: 2980, min_price: 2940, max_price: 3010, price_unit: 'INR/quintal', variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
  ];
  const tree = renderElement({
    type: Chart,
    props: { observations: obs, forecast: makeForecast(), loading: false, error: null },
    children: [],
  });
  const text = collectText(tree);
  assert.ok(text.includes('INR/quintal'));
  assert.ok(text.includes('2 verified records'));
  assert.ok(text.includes('never fabricated or interpolated'));
  assert.ok(text.includes(helpers.EMPIRICAL_INTERVAL_DISCLAIMER));
  const rcNodes = findNodes(tree, (n) => n.type === 'Recharts_ResponsiveContainer');
  assert.equal(rcNodes.length, 1);
  assert.equal(rcNodes[0].props.minHeight, 288);
  assert.deepEqual(rcNodes[0].props.initialDimension, { width: 640, height: 288 });
});

test('StatisticalCoverageSummary displays verified coverage counts, horizon availability, and honest exclusion notes', async () => {
  const req = buildMockRequire();
  const Coverage = (await compileTsModule('src/components/forecast/StatisticalCoverageSummary.tsx', req)).default;
  const tree = renderElement({
    type: Coverage,
    props: {
      coverage: {
        total_verified_linked_observations: 3120,
        total_verified_linked_series: 153,
        series_meeting_min_50_observations: 15,
        series_below_min_50_observations: 138,
        horizon_status_breakdown: {
          'h=1': { FORECAST_AVAILABLE: 12, GAP_EXCLUSION: 3, INSUFFICIENT_DATA: 138 },
          'h=3': { FORECAST_AVAILABLE: 12, GAP_EXCLUSION: 3, INSUFFICIENT_DATA: 138 },
          'h=7': { FORECAST_AVAILABLE: 11, GAP_EXCLUSION: 3, INSUFFICIENT_VALIDATION_EVIDENCE: 1, INSUFFICIENT_DATA: 138 },
        },
        source_dataset_ids: ['35985678-0d79-46b4-9ed6-6f13308a1d24'],
        earliest_observation_date: '2024-06-06',
        latest_observation_date: '2026-12-18',
        forecast_availability_note: 'Observed coverage does not guarantee forecastability.',
        source_provenance: SAMPLE_PROVENANCE,
        generated_at: '2026-12-19T12:00:00+00:00',
      },
      loading: false,
      error: null,
      onRetry: () => {},
    },
    children: [],
  });
  const text = collectText(tree);
  assert.ok(text.includes('153'));
  assert.ok(text.includes('3,120'));
  assert.ok(text.includes('138'));
  assert.ok(text.includes('2024-06-06 to 2026-12-18'));
  assert.ok(text.includes('11 forecastable'));
  assert.ok(text.includes('Observed coverage does not guarantee forecastability.'));
});

test('fetchVerifiedSeriesObservations retrieves >1,200 exact-series rows, deduplicates overlaps, retries, and reports safety truncation honestly', async () => {
  const apiSvc = await compileTsModule('src/api/statisticalForecastService.ts', (id) => {
    if (id === './service') return { default: { get: async () => ({}) } };
    return {};
  });

  // 1. Complete multi-page retrieval across 1,450 exact observations (8 pages: 7*200 + 50 partial final page)
  const makeObsRow = (idx) => {
    const dt = new Date(Date.UTC(2022, 0, 1 + idx)).toISOString().slice(0, 10);
    return {
      id: 1450 - idx,
      arrival_date: dt,
      modal_price: 2600 + (idx % 100),
      variety: 'Dara',
      grade: 'FAQ',
      verification_status: 'verified_official',
      is_synthetic: false,
      price_unit: 'INR/quintal',
    };
  };
  const all1450 = Array.from({ length: 1450 }, (_, i) => makeObsRow(i)).reverse(); // descending like backend
  const capturedParams = [];
  const completeRes = await apiSvc.fetchVerifiedSeriesObservations(
    { marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ' },
    {
      client: {
        get: async (url, cfg) => {
          assert.equal(url, '/market/observations');
          capturedParams.push({ ...cfg.params });
          const offset = cfg.params.offset;
          const limit = cfg.params.limit;
          const slice = all1450.slice(offset, offset + limit);
          const hasMore = offset + slice.length < all1450.length;
          return {
            data: {
              total: 1450,
              limit,
              offset,
              returned_count: slice.length,
              has_more: hasMore,
              next_offset: hasMore ? offset + slice.length : null,
              items: slice,
            },
          };
        },
      },
    }
  );
  assert.equal(completeRes.observations.length, 1450);
  assert.equal(completeRes.totalMatching, 1450);
  assert.equal(completeRes.pagesFetched, 8);
  assert.equal(completeRes.duplicateCount, 0);
  assert.equal(completeRes.isComplete, true);
  assert.equal(completeRes.truncationReason, null);
  assert.equal(capturedParams[0].canonical_market_id, 'm1');
  assert.equal(capturedParams[0].canonical_crop_id, 'wheat');
  assert.equal(capturedParams[0].variety, 'Dara');
  assert.equal(capturedParams[0].grade, 'FAQ');

  // 2. Empty result handled cleanly as complete empty series
  const emptyRes = await apiSvc.fetchVerifiedSeriesObservations(
    { marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ' },
    {
      client: {
        get: async () => ({ data: { total: 0, limit: 200, offset: 0, has_more: false, next_offset: null, items: [] } }),
      },
    }
  );
  assert.equal(emptyRes.observations.length, 0);
  assert.equal(emptyRes.totalMatching, 0);
  assert.equal(emptyRes.isComplete, true);

  // 3. Duplicate rows across pages are deduplicated and incomplete count is flagged
  const dupRes = await apiSvc.fetchVerifiedSeriesObservations(
    { marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ', pageSize: 2 },
    {
      client: {
        get: async (_url, cfg) => {
          if (cfg.params.offset === 0) {
            return {
              data: {
                total: 3,
                limit: 2,
                offset: 0,
                has_more: true,
                next_offset: 2,
                items: [
                  { id: 1, arrival_date: '2026-12-01', modal_price: 2800, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
                  { id: 2, arrival_date: '2026-12-02', modal_price: 2810, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
                ],
              },
            };
          }
          return {
            data: {
              total: 3,
              limit: 2,
              offset: 2,
              has_more: false,
              next_offset: null,
              items: [
                { id: 2, arrival_date: '2026-12-02', modal_price: 2810, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
              ],
            },
          };
        },
      },
    }
  );
  assert.equal(dupRes.observations.length, 2);
  assert.equal(dupRes.duplicateCount, 1);
  assert.equal(dupRes.isComplete, false);

  // 4. Safety-limit truncation explicitly flags isComplete=false
  const truncRes = await apiSvc.fetchVerifiedSeriesObservations(
    { marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ', pageSize: 2, maxPages: 2 },
    {
      client: {
        get: async (_url, cfg) => {
          const offset = cfg.params.offset;
          return {
            data: {
              total: 10,
              limit: 2,
              offset,
              has_more: true,
              next_offset: offset + 2,
              items: [
                { id: offset + 1, arrival_date: `2026-12-0${offset + 1}`, modal_price: 2800, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
                { id: offset + 2, arrival_date: `2026-12-0${offset + 2}`, modal_price: 2810, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
              ],
            },
          };
        },
      },
    }
  );
  assert.equal(truncRes.observations.length, 4);
  assert.equal(truncRes.totalMatching, 10);
  assert.equal(truncRes.pagesFetched, 2);
  assert.equal(truncRes.isComplete, false);
  assert.ok(truncRes.truncationReason.includes('safety limit'));

  // 5. Retry succeeds cleanly after transient failed page
  let attempt = 0;
  const retryClient = {
    get: async () => {
      attempt += 1;
      if (attempt === 1) throw { response: { status: 500, data: { detail: 'Transient DB busy' } } };
      return {
        data: {
          total: 1,
          limit: 200,
          offset: 0,
          has_more: false,
          next_offset: null,
          items: [
            { id: 10, arrival_date: '2026-12-05', modal_price: 2900, variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
          ],
        },
      };
    },
  };
  await assert.rejects(
    () => apiSvc.fetchVerifiedSeriesObservations({ marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ' }, { client: retryClient }),
    (err) => err.status === 500
  );
  const retried = await apiSvc.fetchVerifiedSeriesObservations({ marketId: 'm1', cropId: 'wheat', variety: 'Dara', grade: 'FAQ' }, { client: retryClient });
  assert.equal(retried.observations.length, 1);
  assert.equal(retried.isComplete, true);
});

test('StatisticalHistoryChart displays explicit incomplete-history notice when observationMeta.isComplete is false', async () => {
  const helpers = await compileTsModule('src/utils/statisticalForecastHelpers.ts');
  const req = buildMockRequire({ '../../utils/statisticalForecastHelpers': helpers });
  const Chart = (await compileTsModule('src/components/forecast/StatisticalHistoryChart.tsx', req)).default;

  const obs = [
    { id: 1, arrival_date: '2026-12-01', modal_price: 2900, min_price: null, max_price: null, price_unit: 'INR/quintal', variety: 'Dara', grade: 'FAQ', verification_status: 'verified_official', is_synthetic: false },
  ];
  const truncTree = renderElement({
    type: Chart,
    props: {
      observations: obs,
      observationMeta: {
        observations: obs,
        totalMatching: 1500,
        pagesFetched: 5,
        duplicateCount: 0,
        isComplete: false,
        truncationReason: 'Configured safety limit reached.',
      },
      forecast: makeForecast(),
      loading: false,
      error: null,
    },
    children: [],
  });
  const text = collectText(truncTree);
  assert.ok(text.includes('Incomplete History Notice'));
  assert.ok(text.includes('1 of 1500 verified records'));
  assert.ok(text.includes('Configured safety limit reached.'));
  assert.ok(text.includes('partial history'));
});
