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

test('marketplacePrepService wraps all P1.5 lot, dispatch, offer, logistics, and warehouse endpoints', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, cfg });
      return {
        data: {
          system_classification: 'INTERNAL_TRADE_PREPARATION_NOT_OFFICIAL_ENAM',
          directory_status: 'USER_ENTERED_UNVERIFIED',
          lots: [],
          dispatches: [],
          offers: [],
          logistics_plans: [],
          warehouse_plans: [],
        },
      };
    },
    post: async (url, body) => {
      calls.push({ method: 'POST', url, body });
      return { data: { id: 'created-1', ...body } };
    },
    patch: async (url, body) => {
      calls.push({ method: 'PATCH', url, body });
      return { data: { id: 'lot-1', ...body } };
    },
    delete: async (url) => {
      calls.push({ method: 'DELETE', url });
      return { data: { status: 'deleted' } };
    },
  };

  const svc = await compileTsModule('src/api/marketplacePrepService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ov = await svc.fetchMarketplacePrepOverview(true);
  assert.equal(ov.system_classification, 'INTERNAL_TRADE_PREPARATION_NOT_OFFICIAL_ENAM');

  await svc.createProduceLot({
    canonical_crop_id: 'wheat',
    quantity: 12,
    quantity_unit: 'quintal',
  });
  await svc.updateProduceLot('lot-1', { status: 'ARCHIVED' });
  await svc.createDispatchNote({
    lot_id: 'lot-1',
    source_location: 'Farm Shed',
    destination_location: 'Nizamabad Yard',
    dispatch_quantity: 10,
    quantity_unit: 'quintal',
    planned_dispatch_date: '2026-12-29',
  });
  await svc.createBuyerOffer({
    lot_id: 'lot-1',
    buyer_reference: 'Local Trader A',
    offered_price: 2550,
    price_unit: 'INR/quintal',
    currency: 'INR',
    offered_quantity: 10,
    quantity_unit: 'quintal',
    offer_date: '2026-12-28',
    deductions: [],
    deductions_confirmed: false,
  });
  await svc.createLogisticsPlan({
    lot_id: 'lot-1',
    title: 'Mandi Haulage',
    currency: 'INR',
    costs: [{ category: 'transport', description: 'Truck', amount: 1800, currency: 'INR' }],
    costs_complete: true,
  });
  await svc.createWarehousePlan({
    lot_id: 'lot-1',
    warehouse_name: 'Kisan Godown',
    planned_quantity: 10,
    quantity_unit: 'quintal',
    duration_days: 30,
    currency: 'INR',
  });
  await svc.deleteProduceLot('lot-1');
  await svc.deleteDispatchNote('disp-1');
  await svc.deleteBuyerOffer('ofr-1');
  await svc.deleteLogisticsPlan('log-1');
  await svc.deleteWarehousePlan('wh-1');

  assert.ok(calls.some((c) => c.method === 'GET' && c.url === '/marketplace/prep/overview' && c.cfg?.params?.include_archived === true));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/marketplace/prep/lots'));
  assert.ok(calls.some((c) => c.method === 'PATCH' && c.url === '/marketplace/prep/lots/lot-1'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/marketplace/prep/dispatches'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/marketplace/prep/offers'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/marketplace/prep/logistics'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/marketplace/prep/warehouses'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/marketplace/prep/lots/lot-1'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/marketplace/prep/dispatches/disp-1'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/marketplace/prep/offers/ofr-1'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/marketplace/prep/logistics/log-1'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/marketplace/prep/warehouses/wh-1'));
});

test('App, navigation, WorkspaceHubView, and MarketplacePrepView wire P1.5 safely with explicit non-official disclaimers', async () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('MarketplacePrepPage'));
  assert.ok(appSrc.includes('path="/marketplace"'));
  assert.ok(appSrc.includes('requiredPermission="MARKET_PREP_WORKFLOW"'));

  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  assert.ok(navSrc.includes("id: 'marketplace'"));
  assert.ok(navSrc.includes("label: 'Marketplace Prep'"));
  assert.ok(!navSrc.includes("plannedPhase: 'P3.2'"));

  const wsSrc = fs.readFileSync(path.resolve('src/components/workspace/WorkspaceHubView.tsx'), 'utf8');
  assert.ok(wsSrc.includes('to="/marketplace"'));

  const viewSrc = fs.readFileSync(path.resolve('src/components/marketplace/MarketplacePrepView.tsx'), 'utf8');
  assert.ok(viewSrc.includes('Not an Authorized e-NAM / Payment Platform'));
  assert.ok(viewSrc.includes('Withheld ('));
  assert.ok(viewSrc.includes('missing_cost_requirements'));
  assert.ok(viewSrc.includes('Print Summary'));
  assert.ok(viewSrc.includes('window.print'));
  assert.ok(viewSrc.includes('ConfirmDialog'));
  assert.ok(viewSrc.includes('to="/workspace"'));
  assert.ok(viewSrc.includes('to="/farm-economics"'));
  assert.ok(viewSrc.includes('to="/markets/compare"'));
});
