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

test('geoService exposes P1.7 source catalog, analytics, review queue, CSV upload & pilot APIs', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, cfg });
      return { data: { sources: [], items: [], total: 0, pilots: [] } };
    },
    post: async (url, body, cfg) => {
      calls.push({ method: 'POST', url, body, cfg });
      return { data: { ok: true } };
    },
  };

  const svc = await compileTsModule('src/api/geoService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  await svc.fetchGeoSourceCatalog();
  await svc.fetchGeoAcquisitionAnalytics();
  await svc.fetchIdentityReviewQueue({ resolution_status: 'PENDING' });
  await svc.resolveIdentityReviewItem('rev_1', { resolution_status: 'APPROVED_MATCH', matched_market_id: 'm1' });
  await svc.fetchGeoPilotRuns();
  await svc.runGeoPilotReconciliation({ pilot_states: ['Telangana', 'Karnataka'] });

  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/sources/catalog'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/markets/analytics'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/reconciliation/review-queue'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/geo/reconciliation/review-queue/rev_1/resolve'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/acquisition/pilots'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/geo/acquisition/pilot-run'));
});

test('P1.7 analytics charts, source registry, and admin review queue enforce data honesty and accessibility', async () => {
  const analyticsSrc = fs.readFileSync(path.resolve('src/components/explorer/VerifiedGeoAnalyticsSection.tsx'), 'utf8');
  assert.ok(analyticsSrc.includes('Recharts') || analyticsSrc.includes('BarChart'));
  assert.ok(analyticsSrc.includes('Verified Points'));
  assert.ok(analyticsSrc.includes('State-Wise Point Verification vs Unlocated Markets'));
  assert.ok(analyticsSrc.includes('Audited Geospatial &amp; Market Data Source Registry'));
  assert.ok(analyticsSrc.includes('aria-hidden="true"'));

  const adminSrc =
    fs.readFileSync(path.resolve('src/components/admin/GeoEnrichmentAdminCard.tsx'), 'utf8') +
    '\n' +
    fs.readFileSync(path.resolve('src/components/admin/IdentityResolutionWorkspace.tsx'), 'utf8');
  assert.ok(adminSrc.includes('Run 4-State Pilot Dry-Run'));
  assert.ok(adminSrc.includes('Human Market Identity Resolution Workspace'));
  assert.ok(adminSrc.includes('Stage CSV'));
  assert.ok(adminSrc.includes('Review &amp; Confirm Decision') || adminSrc.includes('Review & Confirm Decision'));
});
