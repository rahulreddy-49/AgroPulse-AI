import assert from 'node:assert/strict';
import path from 'node:path';
import fs from 'node:fs';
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
    createElement: (type, props, ...children) =>
      typeof type === 'function' ? type({ ...(props || {}), children }) : { type, props: props || {}, children },
    Fragment: 'Fragment',
    useState: (initial) => [typeof initial === 'function' ? initial() : initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
  };
  reactMock.default = reactMock;
  return reactMock;
}

function flattenText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(flattenText).join(' ');
  const out = [];
  if (node.props?.children !== undefined) out.push(flattenText(node.props.children));
  if (Array.isArray(node.children)) out.push(flattenText(node.children));
  return out.join(' ');
}

test('normalizeHealthResponse extracts dependency scope and fallback metadata cleanly', async () => {
  const metaMod = await compileTsModule('src/api/runtimeMetadata.ts');

  const readyPayload = metaMod.normalizeHealthResponse({
    status: 'healthy',
    app_ready: true,
    database_ready: true,
    database_error: null,
    app_db_ready: true,
    forecast_service_ready: true,
    model_loaded: true,
    model_version: '2.1.0',
    training_source: 'uploaded_csv',
    r2_score: 0.8753,
    dependencies: {
      rate_limiter: { backend: 'redis', shared: true, scope: 'shared' },
      external_providers: { optional: true, status: 'degraded_fallback_supported' },
    },
  });

  assert.equal(readyPayload.app_db_ready, true);
  assert.equal(readyPayload.rate_limiter_scope, 'shared');
  assert.equal(readyPayload.external_providers_status, 'degraded_fallback_supported');

  const degradedPayload = metaMod.normalizeHealthResponse({
    status: 'degraded',
    app_ready: true,
    database_ready: true,
    app_db_ready: false,
    forecast_service_ready: true,
    model_loaded: true,
    model_version: '2.1.0',
    training_source: 'uploaded_csv',
  });

  assert.equal(degradedPayload.app_db_ready, false);
  assert.equal(degradedPayload.rate_limiter_scope, null);
  assert.equal(degradedPayload.external_providers_status, null);
});

test('RuntimeMetadataBar renders shared limiter, degraded, unavailable, and error states cleanly', async () => {
  const reactMock = buildReactMock();
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const badgeMod = {
    Badge: ({ tone, children }) => ({ type: 'Badge', props: { tone }, children }),
    IconButton: ({ label, onClick, children }) => ({ type: 'IconButton', props: { label, onClick }, children }),
  };

  let mockSnapshot = {
    health: { status: 'ready', data: { status: 'healthy', database_ready: true, app_db_ready: true, rate_limiter_scope: 'shared', external_providers_status: 'degraded_fallback_supported' }, error: null },
    modelInfo: { status: 'ready', data: { version: '2.1.0', r2: 0.8753, is_synthetic: false }, error: null },
    coverage: { status: 'ready', data: { total_observations: 12427, latest_arrival_date: '2026-12-18' }, error: null },
    refresh: () => {},
  };

  const barMod = await compileTsModule('src/components/layout/RuntimeMetadataBar.tsx', (id) => {
    if (id === 'react') return reactMock;
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id.endsWith('formatters')) return fmtMod;
    if (id.endsWith('useRuntimeMetadata')) return { useRuntimeMetadata: () => mockSnapshot };
    if (id.endsWith('/ui') || id.endsWith('ui')) return badgeMod;
    return {};
  });

  const readyText = flattenText(barMod.RuntimeMetadataBar({ compact: false }));
  assert.ok(readyText.includes('DB Ready (healthy)'));
  assert.ok(readyText.includes('Shared Limiter'));
  assert.ok(readyText.includes('External Providers: degraded_fallback_supported'));

  mockSnapshot = {
    health: { status: 'ready', data: { status: 'degraded', database_ready: true, app_db_ready: false, rate_limiter_scope: 'process-local', external_providers_status: null }, error: null },
    modelInfo: { status: 'unavailable', data: null, error: 'HTTP 503' },
    coverage: { status: 'unavailable', data: null, error: 'HTTP 503' },
    refresh: () => {},
  };
  const degradedTree = barMod.RuntimeMetadataBar({ compact: false });
  const degradedText = flattenText(degradedTree);
  assert.ok(degradedText.includes('Process-Local Limiter'));
  assert.ok(degradedText.includes('AI Provider Telemetry: Not exposed by `/health`'));

  mockSnapshot = {
    health: { status: 'unavailable', data: null, error: 'HTTP 503' },
    modelInfo: { status: 'error', data: null, error: 'Network error' },
    coverage: { status: 'error', data: null, error: 'Network error' },
    refresh: () => {},
  };
  const unavailableText = flattenText(barMod.RuntimeMetadataBar({ compact: true }));
  assert.ok(unavailableText.includes('Backend Unavailable'));

  mockSnapshot = {
    health: { status: 'error', data: null, error: 'Network error' },
    modelInfo: { status: 'error', data: null, error: 'Network error' },
    coverage: { status: 'error', data: null, error: 'Network error' },
    refresh: () => {},
  };
  const errorText = flattenText(barMod.RuntimeMetadataBar({ compact: true }));
  assert.ok(errorText.includes('Backend Unreachable'));
});
