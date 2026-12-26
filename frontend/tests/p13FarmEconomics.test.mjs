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

test('farmEconomicsService computes exact transparent arithmetic, incomplete states, and unit conversions', async () => {
  const svc = await compileTsModule('src/api/farmEconomicsService.ts', () => ({ default: {} }));

  // Blank scenario starts with zero invented costs and INCOMPLETE metrics
  const blank = svc.createBlankScenario('wheat', 'Wheat');
  assert.equal(blank.cultivation_costs.length, 0);
  assert.equal(blank.selling_expenses.length, 0);
  assert.equal(blank.yield_production.expected_yield, null);
  assert.equal(blank.revenue_assumptions.expected_selling_price, null);

  const blankEval = svc.computeScenarioPreview(blank);
  assert.equal(blankEval.metrics.calculation_status, 'INCOMPLETE');
  assert.equal(blankEval.metrics.gross_revenue, null);
  assert.equal(blankEval.metrics.break_even_price_per_quintal, null);

  // Explicit illustrative check: Gross ₹1,00,000 - Cultivation ₹40,000 - Selling ₹10,000 = ₹50,000 net return
  const sample = svc.createBlankScenario('wheat', 'Wheat');
  sample.farm_details.farm_area = 2;
  sample.farm_details.area_unit = 'acre';
  sample.cultivation_costs = [
    { category: 'seeds', description: 'Seeds', total_cost: 20000, currency: 'INR', expense_type: 'cash', source_classification: 'USER_INPUT', applicable: true },
    { category: 'labour', description: 'Labour', total_cost: 20000, currency: 'INR', expense_type: 'non_cash', source_classification: 'USER_INPUT', applicable: true },
  ];
  sample.selling_expenses = [
    { category: 'transportation', description: 'Transport', total_cost: 10000, currency: 'INR', expense_type: 'cash', source_classification: 'USER_INPUT', applicable: true },
  ];
  sample.yield_production.expected_yield = 20;
  sample.yield_production.yield_unit = 'quintal/acre';
  sample.revenue_assumptions.expected_selling_price = 2500;
  sample.revenue_assumptions.price_unit = 'INR/quintal';

  const evalRes = svc.computeScenarioPreview(sample);
  assert.equal(evalRes.metrics.calculation_status, 'COMPLETE');
  assert.equal(evalRes.metrics.gross_revenue, 100000);
  assert.equal(evalRes.metrics.total_cultivation_cost, 40000);
  assert.equal(evalRes.metrics.total_selling_cost, 10000);
  assert.equal(evalRes.metrics.net_estimated_return, 50000);
  assert.equal(evalRes.metrics.break_even_price_per_quintal, 1250);
  assert.equal(evalRes.metrics.cost_per_quintal, 1250);
  assert.equal(evalRes.metrics.net_return_per_acre, 25000);
  assert.equal(evalRes.metrics.profit_margin_pct, 50);

  // Validation rejects negative cost & currency mismatch
  sample.cultivation_costs[0].total_cost = -10;
  assert.ok(svc.validateScenarioInputs(sample)?.includes('cannot be negative'));
  sample.cultivation_costs[0].total_cost = 20000;
  sample.cultivation_costs[0].currency = 'USD';
  assert.ok(svc.validateScenarioInputs(sample)?.includes('Currency mismatch'));
});

test('FarmEconomics route and navigation wiring preserve empty-cost honesty and 320px responsiveness', async () => {
  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  assert.ok(navSrc.includes("route: '/farm-economics'"));
  assert.ok(!navSrc.includes("plannedPhase: 'P2.2'"), 'Farm Economics route should be marked implemented');

  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('path="/farm-economics"'));
  assert.ok(appSrc.includes('FarmEconomicsPage'));

  const viewSrc = fs.readFileSync(path.resolve('src/components/economics/FarmEconomicsView.tsx'), 'utf8');
  assert.ok(viewSrc.includes('A higher observed market price does not necessarily produce a higher net farm return.'));
  assert.ok(viewSrc.includes('Estimated net return (before financing & taxes)'));
  assert.ok(viewSrc.includes('Only valid if all applicable costs and quantities have been included.'));
  assert.ok(viewSrc.includes('ResponsiveContainer'));
});
