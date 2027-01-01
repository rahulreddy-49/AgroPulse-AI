import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { transform } from 'esbuild';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_ROOT = path.resolve(__dirname, '../src');

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(SRC_ROOT, '..', relPath);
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

function buildReactStub(initialStates = []) {
  let stateCursor = 0;
  const reactStub = {
    createElement: (type, props, ...children) => {
      if (typeof type === 'function') {
        return { _rawComponent: type, type: type.name || 'Component', props: { ...(props || {}), children } };
      }
      return { _rawComponent: null, type, props: { ...(props || {}), children } };
    },
    Fragment: ({ children }) => children,
    useState: (init) => {
      const idx = stateCursor++;
      if (idx < initialStates.length) {
        return [initialStates[idx], () => {}];
      }
      const val = typeof init === 'function' ? init() : init;
      return [val, () => {}];
    },
    useMemo: (fn) => fn(),
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useCallback: (fn) => fn,
  };
  reactStub.default = reactStub;
  return reactStub;
}

function renderTreeFully(node) {
  if (node == null || typeof node === 'boolean') return node;
  if (Array.isArray(node)) return node.map((item) => renderTreeFully(item));
  if (typeof node === 'object' && node._rawComponent) {
    return renderTreeFully(node._rawComponent(node.props || {}));
  }
  if (typeof node === 'object' && node.props) {
    return {
      ...node,
      props: {
        ...node.props,
        children: renderTreeFully(node.props.children),
      },
    };
  }
  return node;
}

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(' ').replace(/\s+/g, ' ');
  if (typeof node === 'object') {
    const props = node.props || {};
    const parts = [
      typeof props.title === 'string' ? props.title : '',
      typeof props.subtitle === 'string' ? props.subtitle : '',
      typeof props.detail === 'string' ? props.detail : '',
      typeof props.message === 'string' ? props.message : '',
      typeof props.label === 'string' ? props.label : '',
      typeof props.caption === 'string' ? props.caption : '',
      typeof props.value === 'string' || typeof props.value === 'number' ? String(props.value) : '',
      collectText(props.badge),
      collectText(props.provenance),
      collectText(props.headerActions),
      collectText(props.actions),
      collectText(props.action),
      collectText(props.children),
    ];
    return parts.filter(Boolean).join(' ').replace(/\s+/g, ' ');
  }
  return '';
}

function createSharedUiMocks() {
  const mk = (name) => (props) => ({ type: name, props: props || {}, children: props?.children });
  return {
    Badge: mk('Badge'),
    Button: mk('Button'),
    Card: mk('Card'),
    ConfirmDialog: mk('ConfirmDialog'),
    DataStateBanner: mk('DataStateBanner'),
    DetailSheet: mk('DetailSheet'),
    EmptyState: mk('EmptyState'),
    ErrorState: mk('ErrorState'),
    FilterBar: mk('FilterBar'),
    FormField: mk('FormField'),
    IconButton: mk('IconButton'),
    KpiCard: mk('KpiCard'),
    LoadingState: mk('LoadingState'),
    ResponsiveTable: mk('ResponsiveTable'),
    SelectControl: mk('SelectControl'),
    TabBar: mk('TabBar'),
  };
}

test('P4.1 Workstream 2: admin console navigation, RBAC preservation, and Workstream 3 boundary', async () => {
  const helpers = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) => {
    if (id.endsWith('formatters')) return compileTsModule('src/utils/formatters.ts');
    return {};
  });
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const hMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) => {
    if (id.endsWith('formatters')) return fmtMod;
    return {};
  });

  const ids = hMod.ADMIN_CONSOLE_SECTIONS.map((s) => s.id);
  assert.deepEqual(ids, [
    'overview',
    'data-dictionary',
    'data-quality',
    'sources',
    'metrics',
    'csv-lab',
    'geospatial',
  ]);
  assert.equal(hMod.resolveAdminSection(null), 'overview');
  assert.equal(hMod.resolveAdminSection('unknown-tab'), 'overview');
  assert.equal(hMod.resolveAdminSection('data-dictionary'), 'data-dictionary');
  assert.equal(hMod.resolveAdminSection('DATA-QUALITY'), 'data-quality');

  // Navigation keeps admin partial & permission-gated while updating subLabel
  const navMod = await compileTsModule('src/config/navigation.ts');
  const adminNav = navMod.AGROPULSE_MODULES.find((m) => m.id === 'admin');
  assert.equal(adminNav.status, 'partial');
  assert.equal(adminNav.requiredPermission, 'ADMIN_ML_UPLOAD');
  assert.equal(adminNav.plannedPhase, 'P4.1');

  // Unavailable vs zero distinction
  assert.equal(hMod.formatCountOrUnavailable(0), '0');
  assert.equal(hMod.formatCountOrUnavailable(null), 'Unavailable');
  assert.equal(hMod.formatCountOrUnavailable(undefined), 'Unavailable');
  assert.equal(hMod.formatFloatOrUnavailable(0, 2), '0.00');
  assert.equal(hMod.formatFloatOrUnavailable(Number.NaN, 2), 'Unavailable');

  // Permission-denied / rate-limit / unavailable error classification
  const err403 = hMod.classifyAdminApiError({ response: { status: 403, data: { detail: 'Forbidden role' } } }, 'fb');
  assert.equal(err403.kind, 'forbidden');
  assert.equal(err403.message, 'Forbidden role');

  const err429 = hMod.classifyAdminApiError({ response: { status: 429 } }, 'fb');
  assert.equal(err429.kind, 'rate_limited');

  // Confirm DataLabAdminShellPage preserves DataUpload & GeoEnrichmentAdminCard without Workstream 3 UI
  const shellSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'pages/DataLabAdminShellPage.tsx'), 'utf8');
  assert.ok(shellSrc.includes('DataUpload'));
  assert.ok(shellSrc.includes('GeoEnrichmentAdminCard'));
  assert.ok(!shellSrc.includes('/admin/users'));
  assert.ok(!shellSrc.includes('/admin/audit-logs'));
  assert.ok(helpers);
});

test('P4.1 Workstream 2: adminService and service.ts call verified backend contracts with bounded params', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, params: cfg?.params, hasSignal: Boolean(cfg?.signal) });
      return { data: {} };
    },
    post: async (url, body, cfg) => {
      calls.push({ method: 'POST', url, params: cfg?.params, headers: cfg?.headers, hasSignal: Boolean(cfg?.signal) });
      return { data: { valid: true, sha256: 'abc123' } };
    },
  };

  const adminSvc = await compileTsModule('src/api/adminService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ac = new AbortController();
  await adminSvc.fetchAdminGovernanceOverview(ac.signal);
  await adminSvc.fetchAdminOperationalConfig(ac.signal);
  await adminSvc.fetchAdminDataDictionary(ac.signal);
  await adminSvc.fetchAdminQualityMarketRecords(
    { record_type: 'rejected', commodity: 'Wheat', state: 'Gujarat', limit: 999, offset: -5 },
    ac.signal
  );
  await adminSvc.fetchAdminMetrics(ac.signal);
  await adminSvc.fetchAdminDbReliability(ac.signal);
  await adminSvc.fetchExternalSourcesStatus(ac.signal);
  await adminSvc.fetchExternalImportRuns({ source_id: 'global_ec_agrifood_cereal_prices', limit: 250, offset: 10 }, ac.signal);

  assert.equal(calls[0].url, '/admin/governance/overview');
  assert.equal(calls[1].url, '/admin/config/operational');
  assert.equal(calls[2].url, '/admin/data-dictionary');
  assert.equal(calls[3].url, '/admin/quality/market-records');
  assert.equal(calls[3].params.record_type, 'rejected');
  assert.equal(calls[3].params.limit, 100);
  assert.equal(calls[3].params.offset, 0);
  assert.equal(calls[4].url, '/admin/metrics');
  assert.equal(calls[5].url, '/admin/db/reliability');
  assert.equal(calls[6].url, '/external/sources/status');
  assert.equal(calls[7].url, '/external/import-runs');
  assert.equal(calls[7].params.limit, 100);
  assert.equal(calls[7].params.offset, 10);
  assert.ok(calls.every((c) => c.hasSignal));

  // Verify service.ts /upload/preview and expected_csv_sha256 on /upload
  globalThis.FormData = class MockFormData {
    constructor() {
      this.entries = [];
    }
    append(k, v) {
      this.entries.push([k, v]);
    }
  };
  const serviceSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'api/service.ts'), 'utf8');
  assert.ok(serviceSrc.includes("'/upload/preview'"));
  assert.ok(serviceSrc.includes('expected_csv_sha256'));
});

test('P4.1 Workstream 2: AdminOverviewSection handles loading, permission error, unavailable vs zero, and configured != operational', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  const baseProps = {
    runtimeHealth: { status: 'ready', data: { status: 'healthy', database_ready: true, forecast_service_ready: true, model_loaded: true }, error: null },
    runtimeModelInfo: { status: 'ready', data: { version: '2.1.0', r2: 0.8753, mae: 120.5, training_source: 'uploaded_csv', samples: 40, is_synthetic: false }, error: null },
    runtimeCoverage: { status: 'ready', data: { total_observations: 12427, earliest_arrival_date: '2024-06-06', latest_arrival_date: '2026-12-18', matched_canonical_crop_ids: 61, distinct_raw_commodities: 73, quarantined_records: 0, rejected_records: 0 }, error: null },
    runtimeLastFetchedAt: '2027-01-01T10:00:00Z',
    onRefreshRuntime: () => {},
  };

  // 1. Loading state
  const loadMod = await compileTsModule('src/components/admin/AdminOverviewSection.tsx', (id) => {
    if (id === 'react') return buildReactStub([null, null, true, null, null]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('formatters')) return fmtMod;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const loadText = collectText(renderTreeFully(loadMod.AdminOverviewSection(baseProps)));
  assert.ok(loadText.includes('Querying /admin/governance/overview'));

  // 2. Permission denied state (403)
  const errMod = await compileTsModule('src/components/admin/AdminOverviewSection.tsx', (id) => {
    if (id === 'react') return buildReactStub([null, null, false, { kind: 'forbidden', message: 'Insufficient permissions' }, null]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('formatters')) return fmtMod;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const errText = collectText(renderTreeFully(errMod.AdminOverviewSection(baseProps)));
  assert.ok(errText.includes('Permission Denied (ADMIN_SECURITY_MANAGE Required)'));

  // 3. Success with unavailable market DB and 0 failed audit events + configured != operational note
  const overviewPayload = {
    users_summary: { total: 4, active: 3, by_role: { PLATFORM_ADMIN: 1, FARMER: 3 } },
    audit_summary: { total_events: 10, denied_events: 1, failed_events: 0 },
    market_data_summary: { available: false, journal_mode: 'unknown', total_observations: 0, earliest_arrival_date: null, latest_arrival_date: null, quarantined_records: 0, rejected_records: 0, ingestion_runs: 0 },
    geospatial_governance: { review_queue_by_status: { PENDING: 491 }, enrichment_batches_by_status: { APPROVED: 3 } },
    model_summary: { version: '2.1.0', r2: 0.8753, mae: 120.5, samples: 40, training_source: 'uploaded_csv', is_synthetic: false, statistical_forecast_coverage: { total_series: 153 } },
    service_readiness: {
      env: 'development',
      strict_env: false,
      config_valid: true,
      api_docs_enabled: true,
      admin_api_key_status: 'CONFIGURED',
      jwt_signing_key_status: 'CONFIGURED',
      data_gov_api_status: 'NOT_CONFIGURED',
      rate_limiter: { backend: 'memory', shared: false, scope: 'process-local', multi_worker_note: 'Process-local' },
      ai_providers: {
        groq: { status: 'CONFIGURED', configured_model: 'llama', fallback_chain: [], quota_telemetry: 'UNAVAILABLE' },
        gemini: { status: 'UNAVAILABLE', configured_model: 'gemini', fallback_chain: [], quota_telemetry: 'UNAVAILABLE' },
        fallback: { status: 'CONFIGURED', mode: 'rule_based_fallback' },
      },
      external_integrations: { background_scheduler: 'NOT_CONFIGURED', smtp_password_reset: 'NOT_CONFIGURED', faostat: 'UNAVAILABLE', enam_live_settlement: 'UNAVAILABLE', apm_log_shipping: 'NOT_CONFIGURED' },
    },
  };
  const okMod = await compileTsModule('src/components/admin/AdminOverviewSection.tsx', (id) => {
    if (id === 'react') return buildReactStub([overviewPayload, overviewPayload.service_readiness, false, null, '2027-01-01T10:05:00Z']);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('formatters')) return fmtMod;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const okText = collectText(renderTreeFully(okMod.AdminOverviewSection(baseProps)));
  assert.ok(okText.includes('Configured provider states do not guarantee live upstream availability'));
  assert.ok(okText.includes('Market SQLite DB unavailable'));
  assert.ok(okText.includes('Failed: 0'));
  assert.ok(okText.includes('Live Quota: UNAVAILABLE'));
  assert.ok(okText.includes('153 series'));
});

test('P4.1 Workstream 2: AdminDataDictionarySection enforces unit warnings and filters across INR/quintal, EUR/tonne, USD/mt', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  const dictPayload = {
    unit_comparability_policy: {
      direct_cross_unit_comparison_allowed: false,
      conversion_required: true,
      rule: 'Indian mandi INR/quintal, EC EUR/tonne, and World Bank USD/mt must never be blended without FX and unit conversion.',
    },
    datasets: [
      {
        dataset_id: 'agmarknet',
        database: 'agropulse_market.db',
        table: 'market_observations',
        source_name: 'data.gov.in AGMARKNET',
        data_classification: 'VERIFIED_OFFICIAL',
        unit_standards: ['INR/quintal'],
        comparable_across_units: false,
        notes: 'Arrival tonnage unavailable.',
        fields: [{ name: 'modal_price', type: 'REAL', unit: 'INR/quintal', description: 'Daily modal wholesale price' }],
      },
      {
        dataset_id: 'ec_wb',
        database: 'agropulse_market.db',
        table: 'international_commodity_benchmarks',
        source_name: 'EC & World Bank',
        data_classification: 'VERIFIED_EXTERNAL_BENCHMARK',
        unit_standards: ['EUR/tonne', 'USD/mt', 'USD/kg'],
        comparable_across_units: false,
        notes: 'Isolated international benchmarks.',
        fields: [{ name: 'price_value', type: 'REAL', unit: 'currency / measurement_unit', description: 'Observed benchmark value' }],
      },
    ],
  };

  assert.equal(helpersMod.filterDataDictionaryDatasets(dictPayload.datasets, 'EUR/tonne', '').length, 1);
  assert.equal(helpersMod.filterDataDictionaryDatasets(dictPayload.datasets, 'nonexistent_token', '').length, 0);

  const dictMod = await compileTsModule('src/components/admin/AdminDataDictionarySection.tsx', (id) => {
    if (id === 'react') return buildReactStub([dictPayload, false, null, '', '']);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const text = collectText(renderTreeFully(dictMod.AdminDataDictionarySection({})));
  assert.ok(text.includes('Direct Cross-Unit Comparison: Disallowed'));
  assert.ok(text.includes('INR/quintal'));
  assert.ok(text.includes('EUR/tonne'));
  assert.ok(text.includes('USD/mt'));
  assert.ok(text.includes('USD/kg'));
});

test('P4.1 Workstream 2: AdminDataQualitySection stays strictly read-only and separates Quarantined vs Rejected', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  const marketPayload = {
    record_type: 'quarantined',
    total: 110,
    limit: 25,
    offset: 0,
    read_only: true,
    auto_repair_enabled: false,
    reason_summary: [{ reason: 'missing_modal_price', count: 60 }],
    items: [
      {
        id: 1,
        record_status: 'QUARANTINED',
        arrival_date: '2026-12-18',
        state: 'Telangana',
        district: 'Nizamabad',
        market: 'Nizamabad APMC',
        commodity: 'Turmeric',
        reason: 'missing_modal_price',
        source_dataset_id: 'agmarknet_daily',
        ingested_at: '2026-12-18T12:00:00Z',
        has_raw_payload: true,
      },
    ],
  };

  const dqMod = await compileTsModule('src/components/admin/AdminDataQualitySection.tsx', (id) => {
    if (id === 'react') {
      return buildReactStub([
        'quarantined', '', '', '', 25, 0, marketPayload, false, null,
        null, [], 0, {}, '', '', '', 0, false, null,
      ]);
    }
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('geoService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });

  const renderedText = collectText(renderTreeFully(dqMod.AdminDataQualitySection({})));
  assert.ok(renderedText.includes('Strictly Read-Only Data Quality Inspection'));
  assert.ok(renderedText.includes('Auto-repair: false'));
  assert.ok(renderedText.includes('QUARANTINED'));
  assert.ok(renderedText.includes('missing_modal_price'));
  assert.ok(!renderedText.includes('Auto-Repair Now'));
  assert.ok(!renderedText.includes('Delete Record'));
});

test('P4.1 Workstream 2: AdminSourcesMonitoringSection and AdminOperationalMetricsSection preserve honest status & process-local scope', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  const extStatus = {
    international_benchmarks: [{ source_id: 'global_ec_agrifood_cereal_prices', benchmark_type: 'cereal', currency: 'EUR', measurement_unit: 'tonne', observations: 500, earliest_date: '2024-01-01', latest_date: '2026-11-01', mapped_rows: 480, unmapped_rows: 20 }],
    weather_daily_observations: [{ source_id: 'climate_nasa_power_agroclimatology', observations: 700, distinct_markets: 7, distinct_parameters: 5, earliest_date: '2024-01-01', latest_date: '2026-12-01' }],
    nasa_power_provenance: { measurement_type: 'gridded', data_representation: 'point', observation_method: 'reanalysis', is_direct_station_measurement: false },
    raw_payload_counts: [],
    rejected_counts: [],
    watermarks: [],
    recent_import_runs: [],
    recent_partition_outcomes: [],
  };
  const runsRes = {
    total: 1,
    limit: 15,
    offset: 0,
    items: [{ id: 9, source_dataset_id: 'global_ec_agrifood_cereal_prices', source_name: 'EC Cereals', started_at: '2026-12-01', finished_at: '2026-12-01', status: 'SUCCESS', fetched_count: 100, accepted_count: 98, inserted_count: 98, updated_count: 0, rejected_count: 2, duplicate_count: 0, quarantined_count: 0, error_message: null }],
  };
  const opConfig = {
    env: 'development',
    strict_env: false,
    config_valid: true,
    api_docs_enabled: true,
    admin_api_key_status: 'CONFIGURED',
    jwt_signing_key_status: 'CONFIGURED',
    data_gov_api_status: 'NOT_CONFIGURED',
    rate_limiter: { backend: 'memory', shared: false, scope: 'process-local', multi_worker_note: 'Process-local in-memory limiter; multi-worker coordination requires configured Redis (P5.1).' },
    ai_providers: {
      groq: { status: 'CONFIGURED', configured_model: 'llama-3.3', fallback_chain: [], quota_telemetry: 'UNAVAILABLE' },
      gemini: { status: 'NOT_CONFIGURED', configured_model: 'gemini-flash', fallback_chain: [], quota_telemetry: 'UNAVAILABLE' },
      fallback: { status: 'CONFIGURED', mode: 'rule_based_fallback' },
    },
    external_integrations: { background_scheduler: 'NOT_CONFIGURED', smtp_password_reset: 'NOT_CONFIGURED', faostat: 'UNAVAILABLE', enam_live_settlement: 'UNAVAILABLE', apm_log_shipping: 'NOT_CONFIGURED' },
  };

  const srcMod = await compileTsModule('src/components/admin/AdminSourcesMonitoringSection.tsx', (id) => {
    if (id === 'react') return buildReactStub(['', 0, extStatus, runsRes, [], opConfig, false, null, null]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('geoService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const srcText = collectText(renderTreeFully(srcMod.AdminSourcesMonitoringSection({})));
  assert.ok(srcText.includes('Read-Only Source Readiness & Import Monitoring'));
  assert.ok(srcText.includes('NOT_CONFIGURED'));
  assert.ok(srcText.includes('UNAVAILABLE'));
  assert.ok(srcText.includes('SUCCESS'));
  assert.ok(srcText.includes('global_ec_agrifood_cereal_prices'));

  const metricsPayload = {
    metrics: {
      http: { requests_total: 42, errors_4xx: 2, errors_5xx: 0, rate_limit_rejections: 1, error_rate: 0.0476, routes: { '/health': { count: 10, '2xx': 10, '4xx': 0, '5xx': 0, rate_limited: 0, avg_ms: 4.5, max_ms: 8.1 } } },
      database: {},
      forecasts: {},
      external_provider_failures: { groq: 0, gemini: 1 },
    },
    caches: { statistical_forecast: { hits: 5, misses: 2, current_entries: 7 }, ml_predict: { hits: 1, misses: 3, current_entries: 4 } },
    rate_limiter: { backend: 'memory', shared: false },
  };
  const dbPayload = {
    app_db: { journal_mode: 'wal', schema_version: 5, integrity: 'ok', foreign_key_issues: 0, wal_size_bytes: 4096 },
    market_db: { journal_mode: 'wal', integrity: 'ok', foreign_key_issues: 0 },
  };

  const mMod = await compileTsModule('src/components/admin/AdminOperationalMetricsSection.tsx', (id) => {
    if (id === 'react') return buildReactStub([metricsPayload, dbPayload, opConfig, false, null, '2027-01-01T10:10:00Z']);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('formatters')) return fmtMod;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const mText = collectText(renderTreeFully(mMod.AdminOperationalMetricsSection({})));
  assert.ok(mText.includes('Process-Local Telemetry & Rate Limiting (Not Globally Aggregated)'));
  assert.ok(mText.includes('Quota Telemetry: UNAVAILABLE'));
  assert.ok(mText.includes('/health'));
  assert.ok(mText.includes('42'));
  assert.ok(mText.includes('entries=7'));
  assert.ok(mText.includes('entries=4'));
});

test('P4.1 Workstream 2: DataUpload supports dry-run CSV preview and passes expectedCsvSha256 on upload without retaining adminKey', async () => {
  const source = fs.readFileSync(path.resolve(SRC_ROOT, 'components/DataUpload.tsx'), 'utf8');
  const compiled = await transform(source, { loader: 'tsx', format: 'cjs', jsx: 'transform' });

  const stateValues = [
    { name: 'train.csv', size: 2048 }, // 0: file
    'ephemeral-admin-key',             // 1: adminKey
    'idle',                            // 2: status
    '',                                // 3: message
    null,                              // 4: metrics
    '',                                // 5: newVersion
    '',                                // 6: trainingSource
    null,                              // 7: classifiedError
    null,                              // 8: previewResult
    false,                             // 9: previewLoading
    null,                              // 10: previewError
  ];
  let hookIdx = 0;
  const reactMock = {
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      const idx = hookIdx++;
      const setter = (val) => {
        stateValues[idx] = typeof val === 'function' ? val(stateValues[idx]) : val;
      };
      return [stateValues[idx] ?? initial, setter];
    },
  };

  let previewCalledWith = null;
  let uploadCalledWith = null;
  const serviceMock = {
    previewUploadDataset: async (file, key) => {
      previewCalledWith = { file, key };
      return {
        valid: true,
        training_executed: false,
        artifacts_modified: false,
        filename: 'train.csv',
        size_bytes: 2048,
        sha256: 'deadbeef1234',
        total_valid_rows: 25,
        required_columns: ['rainfall', 'temperature', 'demand', 'region_id', 'price'],
        sample_rows: [{ rainfall: 800, temperature: 25, demand: 5.5, region_id: 1, price: 3200 }],
        value_ranges: {},
        current_model_version: '2.1.0',
        predicted_next_version: '2.2.0',
        confirmation_notice: 'Dry-run preview only.',
      };
    },
    uploadDataset: async (file, key, sha) => {
      uploadCalledWith = { file, key, sha };
      return { message: 'ok', model_version: '2.2.0', training_source: 'uploaded_csv' };
    },
    getSampleCsvUrl: () => 'http://localhost:8000/sample-csv',
  };

  const mod = { exports: {} };
  new Function('require', 'module', 'exports', compiled.code)(
    (id) => {
      if (id === 'react') return reactMock;
      if (id === 'framer-motion') return { motion: new Proxy({}, { get: (_, t) => t }), AnimatePresence: ({ children }) => children };
      if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
      if (id === '../api/service') return serviceMock;
      throw new Error(`Unexpected import: ${id}`);
    },
    mod,
    mod.exports
  );

  function findButtons(node, acc = []) {
    if (!node || typeof node !== 'object') return acc;
    if (Array.isArray(node)) {
      node.forEach((n) => findButtons(n, acc));
      return acc;
    }
    if (node.type === 'button' && node.props?.onClick) acc.push(node);
    if (node.props?.children) findButtons(node.props.children, acc);
    if (node.children) findButtons(node.children, acc);
    return acc;
  }

  const tree1 = mod.exports.default({ isDemo: false });
  const previewBtn = findButtons(tree1).find((b) => JSON.stringify(b.children).includes('Preview CSV'));
  assert.ok(previewBtn, 'Preview CSV button must render');
  await previewBtn.props.onClick();

  assert.equal(previewCalledWith.key, 'ephemeral-admin-key');
  assert.equal(stateValues[1], '', 'adminKey must be cleared after preview');
  assert.equal(stateValues[8]?.sha256, 'deadbeef1234');
  assert.equal(stateValues[8]?.training_executed, false);

  // Re-render with previewResult populated and click Upload
  hookIdx = 0;
  stateValues[1] = 'ephemeral-admin-key-2';
  const tree2 = mod.exports.default({ isDemo: false });
  const uploadBtn = findButtons(tree2).find((b) => JSON.stringify(b.children).includes('Upload & Retrain Model'));
  assert.ok(uploadBtn);
  await uploadBtn.props.onClick();

  assert.equal(uploadCalledWith.sha, 'deadbeef1234');
  assert.equal(uploadCalledWith.key, 'ephemeral-admin-key-2');
  assert.equal(stateValues[1], '', 'adminKey must be cleared after upload');
});
