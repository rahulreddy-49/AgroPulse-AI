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

test('geoService supports P1.8 review queue search/district/rejection filters', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, cfg });
      return { data: { items: [], total: 0, available_states: [] } };
    },
    post: async (url, body, cfg) => ({ data: { ok: true } }),
  };

  const svc = await compileTsModule('src/api/geoService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  await svc.fetchIdentityReviewQueue({
    resolution_status: 'PENDING',
    match_classification: 'GEOMETRY_REJECTED',
    pilot_state: 'Maharashtra',
    pilot_district: 'Pune',
    search: 'pune',
    rejection_category: 'OUTSIDE_STORED_DISTRICT_POLYGON',
    limit: 15,
    offset: 0,
  });

  const rqCall = calls.find((c) => c.url === '/geo/reconciliation/review-queue');
  assert.ok(rqCall);
  assert.equal(rqCall.cfg.params.pilot_district, 'Pune');
  assert.equal(rqCall.cfg.params.rejection_category, 'OUTSIDE_STORED_DISTRICT_POLYGON');
  assert.equal(rqCall.cfg.params.search, 'pune');
});

test('P1.8 farmer explorer, freshness monitoring, milestone charts, and review confirmation UI are wired cleanly', async () => {
  const explorerSrc = fs.readFileSync(path.resolve('src/pages/GlobalExplorerPage.tsx'), 'utf8');
  assert.ok(explorerSrc.includes('IndianAgriVisualBanner'));
  assert.ok(explorerSrc.includes('limit: 500'));
  assert.ok(explorerSrc.includes('explorer-map-district'));
  assert.ok(explorerSrc.includes('explorer-map-search'));

  const bannerSrc = fs.readFileSync(path.resolve('src/components/explorer/IndianAgriVisualBanner.tsx'), 'utf8');
  assert.ok(bannerSrc.includes('India Mandi Coverage'));
  assert.ok(bannerSrc.includes('Platform Total'));
  assert.ok(bannerSrc.includes('role="img"'));

  const analyticsSrc = fs.readFileSync(path.resolve('src/components/explorer/VerifiedGeoAnalyticsSection.tsx'), 'utf8');
  assert.ok(analyticsSrc.includes('India-Only Verified Coverage'));
  assert.ok(analyticsSrc.includes('Milestone Verified Market Coverage Progression'));
  assert.ok(analyticsSrc.includes('Geometry Rejection &amp; Conflict Cause Breakdown'));
  assert.ok(analyticsSrc.includes('Freshness &amp; Verified'));
  assert.ok(analyticsSrc.includes('UNAVAILABLE'));

  const adminSrc =
    fs.readFileSync(path.resolve('src/components/admin/GeoEnrichmentAdminCard.tsx'), 'utf8') +
    '\n' +
    fs.readFileSync(path.resolve('src/components/admin/IdentityResolutionWorkspace.tsx'), 'utf8');
  assert.ok(adminSrc.includes('Cohort A (10 States/UTs)'));
  assert.ok(adminSrc.includes('Cohort B (MH, MP, UP)'));
  assert.ok(adminSrc.includes('Commit Atomic Decision'));
  assert.ok(adminSrc.includes('p19-district-filter'));
});
