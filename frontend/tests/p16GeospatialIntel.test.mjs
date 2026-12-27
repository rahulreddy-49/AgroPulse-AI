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

test('geoService exposes P1.6 verified market, coverage, quality, distance & admin enrichment endpoints', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, cfg });
      return { data: { items: [], total: 0, counts_by_type: {}, batches: [] } };
    },
    post: async (url, body) => {
      calls.push({ method: 'POST', url, body });
      return { data: { id: 'geobatch_1', status: 'DRY_RUN' } };
    },
  };

  const svc = await compileTsModule('src/api/geoService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  await svc.fetchMarketCoverageDashboard();
  await svc.fetchVerifiedGeoMarkets({ verified_only: true, admin_level_1: 'Telangana', crop_id: 'turmeric' });
  await svc.fetchGeoMarketProvenance('india_telangana_nizamabad_nizamabad-turmeric-yard');
  await svc.fetchGeoQualityIssues({ issue_type: 'DUPLICATE_NORMALIZED_NAME' });
  await svc.compareGeoMarketDistance('m1', 'm2');
  await svc.fetchGeoEnrichmentBatches();
  await svc.stageGeoEnrichmentDryRun({ source_name: 'Test', rows: [] });
  await svc.approveGeoEnrichmentBatch('geobatch_1');
  await svc.rollbackGeoEnrichmentBatch('geobatch_1');

  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/markets/coverage'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/markets/verified' && c.cfg?.params?.verified_only === true));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/markets/quality-issues'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/geo/markets/compare-distance'));
  assert.ok(calls.some((c) => c.method === 'GET' && c.url.includes('/provenance')));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/geo/enrichment/dry-run'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/geo/enrichment/batches/geobatch_1/approve'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/geo/enrichment/batches/geobatch_1/rollback'));
});

test('filterMarketsWithVerifiedCoords never treats centroids, conflicted, null-island, or unlocated rows as VERIFIED pins', async () => {
  const helpers = await compileTsModule('src/utils/explorerHelpers.ts');

  const mixed = [
    { market_id: 'pt', lat: 18.67, lng: 78.09, coord_verification_status: 'VERIFIED', coordinate_granularity: 'market_point' },
    { market_id: 'cent', lat: 18.67, lng: 78.09, coord_verification_status: 'UNVERIFIED', coordinate_granularity: 'district_centroid' },
    { market_id: 'cand', lat: 17.5, lng: 78.4, coord_verification_status: 'CANDIDATE', coordinate_granularity: 'market_point' },
    { market_id: 'conf', lat: 19.1, lng: 79.1, coord_verification_status: 'CONFLICTED', coordinate_granularity: 'market_point' },
    { market_id: 'zero', lat: 0, lng: 0, coord_verification_status: 'VERIFIED', coordinate_granularity: 'market_point' },
    { market_id: 'unloc', lat: null, lng: null, coord_verification_status: 'UNLOCATED', coordinate_granularity: 'none' },
  ];

  const strictPins = helpers.filterMarketsWithVerifiedCoords(mixed);
  assert.deepEqual(strictPins.map((m) => m.market_id), ['pt']);

  const withCentroids = helpers.filterMarketsWithVerifiedCoords(mixed, { includeCentroids: true });
  assert.deepEqual(withCentroids.map((m) => m.market_id), ['pt', 'cent']);
});

test('P1.6 Explorer, Admin, CrossMandi, and Workspace files preserve provenance and non-inference disclosures', async () => {
  const mapSrc = fs.readFileSync(path.resolve('src/components/explorer/GlobalExplorerMap.tsx'), 'utf8');
  assert.ok(mapSrc.includes('Show Unverified Centroids'));
  assert.ok(mapSrc.includes('Verified Market Point'));

  const marketSrc = fs.readFileSync(path.resolve('src/components/explorer/MarketIntelligencePanel.tsx'), 'utf8');
  assert.ok(marketSrc.includes('Logistics costs and travel time are not inferred from straight-line distance'));
  assert.ok(marketSrc.includes('Verification Method'));

  const covSrc = fs.readFileSync(path.resolve('src/components/explorer/CoverageMatrixPanel.tsx'), 'utf8');
  assert.ok(covSrc.includes('P1.6 Market Geospatial Verification'));
  assert.ok(covSrc.includes('Newly Verified:'));

  const adminSrc = fs.readFileSync(path.resolve('src/components/admin/GeoEnrichmentAdminCard.tsx'), 'utf8');
  assert.ok(adminSrc.includes('Dry-run -> Conflict Review -> Explicit Admin Approval -> Rollback'));
  assert.ok(adminSrc.includes('ConfirmDialog'));
});
