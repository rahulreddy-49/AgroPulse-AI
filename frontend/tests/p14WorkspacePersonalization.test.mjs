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

test('workspaceService wraps personalized workspace APIs and maps activity resume routes accurately', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, cfg });
      if (url === '/workspace/overview') {
        return {
          data: {
            preferences: { user_id: 'u1', theme: 'light', preferred_language: 'en', default_country_iso2: 'IN', default_state: 'Telangana', default_district: 'Nizamabad', default_market_id: '', dashboard_layout: 'standard' },
            saved_markets: [],
            saved_crops: [],
            dashboard_layout: { layout_version: 1, is_customized: false, widgets: [], display_prefs: { density: 'standard' }, widget_registry: [], updated_at: null },
            recent_activity: [],
            recent_scenarios: [],
            policy: { max_saved_markets: 50, max_saved_crops: 50, max_recent_activity: 25, max_dashboard_widgets: 9 },
          },
        };
      }
      if (url === '/workspace/catalog/markets') return { data: { markets: [{ canonical_market_id: 'm1', market_name: 'Nizamabad' }] } };
      return { data: {} };
    },
    post: async (url, body) => {
      calls.push({ method: 'POST', url, body });
      return { data: { ok: true, id: 'rec1', widgets: [] } };
    },
    put: async (url, body) => {
      calls.push({ method: 'PUT', url, body });
      return { data: { layout_version: 2, is_customized: true, widgets: body.widgets || [] } };
    },
    delete: async (url) => {
      calls.push({ method: 'DELETE', url });
      return { data: { status: 'deleted' } };
    },
  };

  const svc = await compileTsModule('src/api/workspaceService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ov = await svc.fetchWorkspaceOverview();
  assert.equal(ov.policy.max_dashboard_widgets, 9);

  await svc.addSavedMarket({ canonical_market_id: 'india_telangana_nizamabad_nizamabad-turmeric-yard' });
  await svc.addSavedCrop({ canonical_crop_id: 'wheat', is_default: true });
  await svc.saveDashboardLayout({ widgets: [{ widget_id: 'favourite_markets', visible: true }] });
  await svc.resetDashboardLayout();
  await svc.clearWorkspaceActivity();

  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/workspace/markets'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/workspace/crops'));
  assert.ok(calls.some((c) => c.method === 'PUT' && c.url === '/workspace/dashboard-layout'));
  assert.ok(calls.some((c) => c.method === 'POST' && c.url === '/workspace/dashboard-layout/reset'));
  assert.ok(calls.some((c) => c.method === 'DELETE' && c.url === '/workspace/activity'));

  assert.equal(svc.routeForActivity({ resource_type: 'market_comparison' }), '/markets/compare');
  assert.equal(svc.routeForActivity({ resource_type: 'farm_economics_scenario' }), '/farm-economics');
  assert.equal(svc.routeForActivity({ resource_type: 'market' }), '/dashboard?tab=market');
  assert.equal(svc.routeForActivity({ resource_type: 'crop' }), '/dashboard');
});

test('App, AppShell, WorkspaceHubView, and Dashboard wire personalized workspace safely without breaking auth/navigation', async () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('WorkspacePage'));
  assert.ok(appSrc.includes('path="/workspace"'));

  const shellSrc = fs.readFileSync(path.resolve('src/components/layout/AppShell.tsx'), 'utf8');
  assert.ok(shellSrc.includes("navigate('/workspace')"));
  assert.ok(shellSrc.includes('My Workspace'));
  assert.ok(shellSrc.includes('to="/workspace"'));

  const hubSrc = fs.readFileSync(path.resolve('src/components/workspace/WorkspaceHubView.tsx'), 'utf8');
  assert.ok(hubSrc.includes('Saved Markets (Favourite Mandis)'));
  assert.ok(hubSrc.includes('My Crops'));
  assert.ok(hubSrc.includes('Personalized Dashboard Widget Layout'));
  assert.ok(hubSrc.includes('Saved Farm Economics Scenarios'));
  assert.ok(hubSrc.includes('Recent Workspace Activity'));
  assert.ok(hubSrc.includes('ConfirmDialog'));
  assert.equal(hubSrc.includes('localStorage'), false, 'WorkspaceHubView must never touch localStorage for auth');

  const dashSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes('My Personalized Workspace'));
  assert.ok(dashSrc.includes('Customize Workspace'));
  assert.ok(dashSrc.includes('trackWorkspaceActivity'));
});
