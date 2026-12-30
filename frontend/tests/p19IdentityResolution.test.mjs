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

test('P1.9 review helpers enforce non-empty non-placeholder rationale and all 6 outcomes', async () => {
  const {
    P19_PRIMARY_OUTCOMES,
    badgeToneForGeoStatus,
    badgeToneForReviewOutcome,
    formatApiError,
    validateReviewRationale,
  } = await compileTsModule('src/components/admin/p19ReviewHelpers.ts');

  const values = P19_PRIMARY_OUTCOMES.map((o) => o.value);
  assert.deepEqual(values, [
    'CONFIRMED_DISTINCT',
    'CONFIRMED_DUPLICATE',
    'NEEDS_MORE_EVIDENCE',
    'GEOMETRY_RECHECK',
    'SOURCE_CONFLICT',
    'UNRESOLVED',
  ]);

  for (const bad of ['', '   ', 'ok', 'test', 'N/A', '12345678', '=cmd|calc', 'Admin confirmed review action: APPROVED_MATCH']) {
    const res = validateReviewRationale(bad);
    assert.equal(res.valid, false, `Expected '${bad}' to be rejected`);
    assert.ok(res.error);
  }

  const good = validateReviewRationale('  Verified physical APMC gate matches Bhuvan yard coords.  ');
  assert.equal(good.valid, true);
  assert.equal(good.error, null);
  assert.equal(good.cleaned, 'Verified physical APMC gate matches Bhuvan yard coords.');

  assert.equal(badgeToneForReviewOutcome('CONFIRMED_DISTINCT'), 'verified');
  assert.equal(badgeToneForReviewOutcome('CONFIRMED_DUPLICATE'), 'info');
  assert.equal(badgeToneForReviewOutcome('SOURCE_CONFLICT'), 'error');
  assert.equal(badgeToneForGeoStatus('VERIFIED'), 'verified');
  assert.equal(badgeToneForGeoStatus('CONFLICTED'), 'error');

  assert.equal(
    formatApiError({ response: { data: { detail: [{ type: 'value_error', loc: ['body', 'notes'], msg: 'Too short' }] } } }, 'fallback'),
    'notes: Too short'
  );
  assert.equal(formatApiError({ response: { data: { detail: 'Conflict detected' } } }, 'fallback'), 'Conflict detected');
  assert.equal(formatApiError({}, 'fallback'), 'fallback');
});

test('P1.9 geoService exposes context, assign, resolve, rollback & history endpoints cleanly', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, params: cfg?.params, hasSignal: Boolean(cfg?.signal) });
      return { data: { items: [], total: 0, limit: 50, offset: 0 } };
    },
    post: async (url, body, cfg) => {
      calls.push({ method: 'POST', url, body, hasSignal: Boolean(cfg?.signal) });
      return { data: { id: 'rev_1', version: 2 } };
    },
  };

  const geo = await compileTsModule('src/api/geoService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ac = new AbortController();
  await geo.fetchIdentityReviewQueue(
    { resolution_status: 'PENDING', sort_by: 'priority_desc', priority_tier: 'HIGH' },
    ac.signal
  );
  await geo.fetchIdentityReviewContext('rev/1', ac.signal);
  await geo.assignIdentityReviewItem('rev_1', { assigned_to_user_id: 'u_1', priority_tier: 'HIGH', expected_version: 1 }, ac.signal);
  await geo.resolveIdentityReviewItem(
    'rev_1',
    {
      resolution_status: 'CONFIRMED_DUPLICATE',
      matched_market_id: 'mkt_1',
      duplicate_market_ids: ['mkt_2'],
      notes: 'Confirmed alias compound in Amreli district directory',
      expected_version: 2,
      idempotency_key: 'idem_1',
    },
    ac.signal
  );
  await geo.rollbackIdentityReviewItem('rev_1', { notes: 'Reversing duplicate decision cleanly', expected_version: 3 }, ac.signal);
  await geo.fetchIdentityReviewHistory({ review_id: 'rev_1' }, ac.signal);

  assert.equal(calls.length, 6);
  assert.equal(calls[0].url, '/geo/reconciliation/review-queue');
  assert.equal(calls[0].params.sort_by, 'priority_desc');
  assert.equal(calls[1].url, '/geo/reconciliation/review-queue/rev%2F1/context');
  assert.equal(calls[2].url, '/geo/reconciliation/review-queue/rev_1/assign');
  assert.equal(calls[3].body.resolution_status, 'CONFIRMED_DUPLICATE');
  assert.deepEqual(calls[3].body.duplicate_market_ids, ['mkt_2']);
  assert.equal(calls[4].url, '/geo/reconciliation/review-queue/rev_1/rollback');
  assert.equal(calls[5].url, '/geo/reconciliation/review-history');
  assert.ok(calls.every((c) => c.hasSignal));
});

test('P1.9 reviewer workspace integrates desktop split, mobile tabs, polygon preview & rollback confirmation', () => {
  const ws = fs.readFileSync(path.join(SRC_ROOT, 'components/admin/IdentityResolutionWorkspace.tsx'), 'utf8');
  const map = fs.readFileSync(path.join(SRC_ROOT, 'components/admin/ReviewPolygonPreviewMap.tsx'), 'utf8');
  const card = fs.readFileSync(path.join(SRC_ROOT, 'components/admin/GeoEnrichmentAdminCard.tsx'), 'utf8');

  assert.match(ws, /P19_PRIMARY_OUTCOMES/);
  assert.match(ws, /Mobile Reviewer Workspace Views/);
  assert.match(ws, /ReviewPolygonPreviewMap/);
  assert.match(ws, /rollbackIdentityReviewItem/);
  assert.match(ws, /ConfirmDialog/);
  assert.match(ws, /DetailSheet/);
  assert.match(map, /GeoJSON/);
  assert.match(card, /IdentityResolutionWorkspace/);
});
