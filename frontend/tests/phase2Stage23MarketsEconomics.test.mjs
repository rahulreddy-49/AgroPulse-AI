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

async function loadHelpers() {
  const fmt = await compileTsModule('src/utils/formatters.ts');
  return compileTsModule('src/components/markets/marketIntelligenceHelpers.ts', (id) => {
    if (id === '../../utils/formatters') return fmt;
    return {};
  });
}

test('Stage 2.3 marketIntelligenceHelpers freshness, filtering, saved lookup & currency preservation', async () => {
  const h = await loadHelpers();

  assert.equal(h.classifyObservationFreshness(null, '2026-12-30').label, 'UNKNOWN');
  assert.equal(h.classifyObservationFreshness('2026-12-28', '2026-12-30').label, 'FRESH');
  assert.equal(h.classifyObservationFreshness('2026-12-10', '2026-12-30').label, 'RECENT');
  assert.equal(h.classifyObservationFreshness('2026-11-01', '2026-12-30').label, 'STALE');

  const crops = [
    { canonical_crop_id: 'turmeric', display_name: 'Turmeric', category: 'spice' },
    { canonical_crop_id: 'wheat', display_name: 'Wheat', category: 'grain' },
    { canonical_crop_id: 'onion', display_name: 'Onion', category: 'vegetable' },
  ];
  assert.equal(h.filterComparableCommodities(crops, 'spice').length, 1);
  assert.equal(h.filterComparableCommodities(crops, 'tur').length, 1);
  assert.equal(h.filterComparableCommodities(crops, '').length, 3);

  const markets = [
    { market_key: 'm1', market_name: 'Nizamabad Yard', state: 'Telangana', district: 'Nizamabad' },
    { market_key: 'm2', market_name: 'Erode Mandi', state: 'Tamil Nadu', district: 'Erode' },
  ];
  assert.equal(h.filterMarketsByLocation(markets, { state: 'Telangana' }).length, 1);
  assert.equal(h.filterMarketsByLocation(markets, { search: 'erode' }).length, 1);
  assert.equal(h.filterMarketsByLocation(markets, {}).length, 2);

  const saved = [{ id: 'sm1', canonical_market_id: 'm1' }];
  assert.equal(h.isMarketSaved(saved, 'm1')?.id, 'sm1');
  assert.equal(h.isMarketSaved(saved, 'm2'), undefined);

  assert.equal(h.formatModalPriceWithUnit(null), 'Unavailable');
  assert.equal(h.formatModalPriceWithUnit(0), 'Unavailable');
  assert.ok(h.formatModalPriceWithUnit(2450, 'INR').includes('2,450'));
  assert.equal(h.formatModalPriceWithUnit(185.5, 'USD', 'USD/bu'), 'USD 185.5 (USD/bu)');
});

test('Stage 2.3 promotes /markets off PlannedModulePage and wires MarketIntelligencePage cleanly', () => {
  const appSource = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  const navSource = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  const pageSource = fs.readFileSync(path.resolve('src/pages/MarketIntelligencePage.tsx'), 'utf8');
  const viewSource = fs.readFileSync(path.resolve('src/components/markets/MarketIntelligenceView.tsx'), 'utf8');

  assert.ok(appSource.includes("const MarketIntelligencePage = lazy(() => import('./pages/MarketIntelligencePage'));"));
  assert.ok(appSource.includes('<Route path="/markets" element={<MarketIntelligencePage />} />'));
  assert.ok(!appSource.includes('path="/markets"\n'));
  assert.ok(navSource.includes("id: 'markets',"));
  assert.ok(navSource.includes("route: '/markets',"));
  assert.ok(navSource.includes("status: 'implemented',"));
  assert.ok(pageSource.includes('<MarketIntelligenceView />'));
  assert.ok(viewSource.includes('PageHeader'));
  assert.ok(viewSource.includes('AgriVisualAsset'));
  assert.ok(viewSource.includes('KpiCard'));
  assert.ok(viewSource.includes('FilterBar'));
  assert.ok(viewSource.includes('MarketCharts'));
  assert.ok(viewSource.includes('BenchmarkReferenceCards'));
  assert.ok(viewSource.includes('About Observed Prices & Provenance'));
  assert.ok(viewSource.includes('addSavedMarket'));
  assert.ok(viewSource.includes('deleteSavedMarket'));
  assert.ok(viewSource.includes('Saved Markets'));
});

test('Stage 2.3 CrossMandiComparison and FarmEconomicsView align with Reference 02 & multi-device UX', () => {
  const comparePageSource = fs.readFileSync(path.resolve('src/pages/MarketComparisonPage.tsx'), 'utf8');
  const compareViewSource = fs.readFileSync(path.resolve('src/components/markets/CrossMandiIntelligenceView.tsx'), 'utf8');
  const econViewSource = fs.readFileSync(path.resolve('src/components/economics/FarmEconomicsView.tsx'), 'utf8');

  assert.ok(comparePageSource.includes('PageHeader'));
  assert.ok(compareViewSource.includes('md:hidden'));
  assert.ok(compareViewSource.includes('hidden md:block'));

  assert.ok(econViewSource.includes('PageHeader'));
  assert.ok(econViewSource.includes('heroScene="farm-panorama"'));
  assert.ok(econViewSource.includes('TabBar'));
  assert.ok(econViewSource.includes('Financial KPI Summary'));
  assert.ok(econViewSource.includes('Withheld / Incomplete'));
  assert.ok(econViewSource.includes('Expense Category Breakdown'));
  assert.ok(econViewSource.includes('Revenue vs Expense Comparison'));
  assert.ok(econViewSource.includes('PieChart'));
  assert.ok(econViewSource.includes('ChartContainer'));
  assert.ok(econViewSource.includes('Estimated net return (before financing & taxes)'));
  assert.ok(econViewSource.includes('Only valid if all applicable costs and quantities have been included.'));
  assert.ok(econViewSource.includes('A higher observed market price does not necessarily produce a higher net farm return.'));
});
