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

function loadHelpers() {
  return (async () => {
    const cropVisuals = await compileTsModule('src/assets/agri/cropVisuals.ts');
    const fmt = await compileTsModule('src/utils/formatters.ts');
    return compileTsModule('src/components/dashboard/farmerDashboardHelpers.ts', (id) => {
      if (id === '../../assets/agri/cropVisuals') return cropVisuals;
      if (id === '../../utils/formatters') return fmt;
      return {};
    });
  })();
}

test('Stage 2.2 time greeting and honest unconfigured/incomplete KPIs avoid synthetic zeroes', async () => {
  const h = await loadHelpers();

  assert.equal(h.getTimeGreeting(new Date('2026-12-30T08:00:00')), 'Good morning');
  assert.equal(h.getTimeGreeting(new Date('2026-12-30T14:00:00')), 'Good afternoon');
  assert.equal(h.getTimeGreeting(new Date('2026-12-30T20:00:00')), 'Good evening');

  const guestKpis = h.deriveFarmDashboardKpis({
    isAuthenticated: false,
    isDemo: false,
    workspaceOverview: null,
    scenarios: [],
    marketplacePrep: null,
    activeCrop: 'Turmeric',
    activeMarketPriceInr: 13420,
    hasVerifiedMarketData: true,
    marketAsOfDate: '2026-12-18',
    activeMarketName: 'Nizamabad Turmeric Yard',
  });
  assert.equal(guestKpis.length, 4);
  assert.equal(guestKpis[0].value, 'Sign In');
  assert.equal(guestKpis[2].value, 'Sign In');
  assert.equal(guestKpis[3].provenanceLabel, 'AGMARKNET Observed');

  const incompleteEconKpis = h.deriveFarmDashboardKpis({
    isAuthenticated: true,
    isDemo: false,
    workspaceOverview: {
      preferences: { default_state: 'Telangana', default_district: 'Nizamabad' },
      saved_markets: [{ id: 'm1', market: { coordinates_verified: true } }],
      saved_crops: [{ id: 'c1', display_name: 'Turmeric', is_default: true }],
      recent_scenarios: [],
      recent_activity: [],
    },
    scenarios: [
      {
        id: 'sc1',
        title: 'Nizamabad Kharif Budget',
        scenario: { farm_details: { farm_area: 4.5, area_unit: 'acre' } },
        evaluation: { metrics: { calculation_status: 'INCOMPLETE', net_estimated_return: null } },
      },
    ],
    marketplacePrep: null,
    activeCrop: 'Turmeric',
    activeMarketPriceInr: 0,
    hasVerifiedMarketData: false,
    activeMarketName: 'Test Mandi',
  });
  assert.equal(incompleteEconKpis[0].value, '1');
  assert.ok(incompleteEconKpis[0].caption.includes('4.5 acres'));
  assert.equal(incompleteEconKpis[1].caption, '1 coordinate-verified');
  assert.equal(incompleteEconKpis[2].value, 'Withheld');
  assert.equal(incompleteEconKpis[2].provenanceLabel, 'Incomplete Inputs');
  assert.equal(incompleteEconKpis[3].value, 'Unavailable');
});

test('Stage 2.2 crop distribution, user production entries & setup checklist remain strictly data-backed', async () => {
  const h = await loadHelpers();

  assert.deepEqual(h.aggregateCropDistribution([]), []);
  const dist = h.aggregateCropDistribution([
    { id: 'c1', display_name: 'Wheat', category: '' },
    { id: 'c2', display_name: 'Turmeric', category: '' },
    { id: 'c3', display_name: 'Paddy Rice', category: '' },
  ]);
  assert.equal(dist.length, 2);
  assert.equal(dist[0].category, 'grain');
  assert.equal(dist[0].count, 2);
  assert.equal(dist[0].pctOfSaved, 66.7);

  assert.deepEqual(h.extractUserProductionEntries([], null), []);
  const prod = h.extractUserProductionEntries(
    [
      {
        id: 's1',
        title: 'Rabi Wheat Plot',
        updated_at: '2026-12-20T00:00:00Z',
        scenario: {
          farm_details: { crop_id: 'wheat', crop_name: 'Wheat', farm_area: 2, area_unit: 'acre', cultivation_season: 'Rabi' },
          yield_production: { harvested_quantity: 38, quantity_unit: 'quintal', is_actual_harvest: true },
        },
      },
    ],
    {
      lots: [
        {
          id: 'l1',
          crop_display_name: 'Turmeric',
          variety: 'Finger',
          quantity: 12,
          quantity_unit: 'quintal',
          normalized_quintals: 12,
          harvest_date: '2026-12-15',
          farm_location: 'Nizamabad',
          status: 'READY',
        },
        {
          id: 'l2',
          crop_display_name: 'Onion',
          variety: 'Red',
          quantity: 5,
          quantity_unit: 'quintal',
          normalized_quintals: 5,
          status: 'ARCHIVED',
        },
      ],
    }
  );
  assert.equal(prod.length, 2, 'Archived lots should be excluded');
  assert.equal(prod[0].sourceLabel, 'Actual Harvest (User Input)');
  assert.equal(prod[1].sourceLabel, 'Trade Lot (READY)');

  const checklist = h.buildFarmSetupChecklist({
    isAuthenticated: true,
    workspaceOverview: { saved_crops: [], saved_markets: [], recent_scenarios: [], recent_activity: [] },
    scenarios: [],
    marketplacePrep: null,
  });
  assert.ok(checklist.some((t) => t.id === 'add-crop' && t.to === '/workspace'));
  assert.ok(checklist.some((t) => t.id === 'add-market' && t.to === '/workspace'));
  assert.ok(checklist.some((t) => t.id === 'new-econ' && t.to === '/farm-economics'));
});

test('Stage 2.2 FarmerDashboardOverview & Dashboard integrate AppShell, AgriVisualAsset, Recharts, and ?tab= routes cleanly', () => {
  const overviewSrc = fs.readFileSync(path.resolve('src/components/dashboard/FarmerDashboardOverview.tsx'), 'utf8');
  assert.ok(overviewSrc.includes('AgriVisualAsset'));
  assert.ok(overviewSrc.includes('RadialProgressRing'));
  assert.ok(overviewSrc.includes('ChartContainer'));
  assert.ok(overviewSrc.includes('PieChart'));
  assert.ok(overviewSrc.includes("hasPermission('MARKET_PREP_WORKFLOW')"));
  assert.ok(overviewSrc.includes('No User-Entered Harvest or Yield Records Found'));

  const dashSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes('<AppShell'));
  assert.ok(dashSrc.includes('<FarmerDashboardOverview'));
  assert.ok(dashSrc.includes("searchParams.get('tab')"));
});
