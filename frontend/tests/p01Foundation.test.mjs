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

function buildReactMock() {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    createContext: (defaultVal) => ({
      Provider: ({ children }) => children,
      Consumer: () => null,
      _currentValue: defaultVal,
    }),
    useContext: (ctx) => ctx?._currentValue ?? {},
    Fragment: 'Fragment',
    useState: (initial) => [typeof initial === 'function' ? initial() : initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (initial) => ({ current: initial }),
  };
  reactMock.default = reactMock;
  return reactMock;
}

test('Semantic design tokens define Light and Dark --ap-* variables, Indic fonts, and reduced-motion rules', () => {
  const tokensCss = fs.readFileSync(path.resolve('src/styles/tokens.css'), 'utf8');
  for (const requiredVar of [
    '--ap-bg-canvas:',
    '--ap-bg-surface:',
    '--ap-bg-subtle:',
    '--ap-text-primary:',
    '--ap-text-secondary:',
    '--ap-border-subtle:',
    '--ap-accent-teal:',
    '--ap-accent-orange:',
    '--ap-accent-coral:',
    '--ap-accent-violet:',
    '--ap-accent-gold:',
    '--ap-accent-blue:',
    '--ap-status-success:',
    '--ap-status-warning:',
    '--ap-status-error:',
    '--ap-status-info:',
    '--ap-font-display:',
    '--ap-font-sans:',
    '--ap-font-mono:',
    '--ap-shadow-card:',
    '--ap-focus-ring:',
    '--ap-sidebar-width:',
    '--ap-rail-width:',
  ]) {
    assert.ok(tokensCss.includes(requiredVar), `Missing semantic token ${requiredVar}`);
  }
  assert.ok(tokensCss.includes('html.dark'), 'Dark mode override block missing');
  assert.ok(tokensCss.includes('Noto Sans Telugu'), 'Telugu fallback missing from font stack');
  assert.ok(tokensCss.includes('Noto Sans Devanagari'), 'Devanagari fallback missing from font stack');
  assert.ok(tokensCss.includes('prefers-reduced-motion: reduce'), 'Reduced motion preference missing');

  const indexCss = fs.readFileSync(path.resolve('src/index.css'), 'utf8');
  assert.ok(indexCss.includes('@import "./styles/tokens.css";'));

  const indexHtml = fs.readFileSync(path.resolve('index.html'), 'utf8');
  assert.equal(indexHtml.includes('<html lang="en" class="dark">'), false, 'HTML root should not force static dark class');
  assert.ok(indexHtml.includes("window.localStorage.getItem('agropulse.theme')"), 'Anti-flash theme script missing');
});

test('ThemeContext resolveInitialTheme prioritizes explicit stored theme then system preference cleanly', async () => {
  const themeMod = await compileTsModule('src/context/ThemeContext.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    return {};
  });

  assert.equal(themeMod.resolveInitialTheme({ storedValue: 'light', systemPrefersDark: true }), 'light');
  assert.equal(themeMod.resolveInitialTheme({ storedValue: 'dark', systemPrefersDark: false }), 'dark');
  assert.equal(themeMod.resolveInitialTheme({ storedValue: null, systemPrefersDark: true }), 'dark');
  assert.equal(themeMod.resolveInitialTheme({ storedValue: null, systemPrefersDark: false }), 'light');
  assert.equal(themeMod.resolveInitialTheme({ storedValue: 'invalid', systemPrefersDark: null }), 'light');
});

test('Centralized navigation covers all 12 module pillars without duplicates and partitions mobile tabs + More cleanly', async () => {
  const navMod = await compileTsModule('src/config/navigation.ts');
  const all = navMod.AGROPULSE_MODULES;
  assert.equal(all.length, 12, 'Expected exact 12 unified AgroPulse module entries');

  const primary = navMod.getPrimaryMobileNavModules();
  const overflow = navMod.getOverflowNavModules();
  assert.equal(primary.length, 4, 'Expected 4 primary mobile tabs alongside More button');
  assert.equal(primary.length + overflow.length, all.length, 'Primary + More overflow must equal full module registry');

  const ids = new Set(all.map((m) => m.id));
  const routes = new Set(all.map((m) => m.route));
  assert.equal(ids.size, all.length, 'Duplicate module IDs detected');
  assert.equal(routes.size, all.length, 'Duplicate module routes detected');

  assert.equal(navMod.isRouteMatch('/workspace', '/dashboard'), true);
  assert.equal(navMod.isRouteMatch('/markets/compare', '/markets/compare'), true);
  assert.equal(navMod.getActiveModule('/admin')?.id, 'admin');
  assert.ok(navMod.filterModulesByQuery('enam').some((m) => m.id === 'marketplace'));
  assert.equal(navMod.filterModulesByQuery('nonexistent_xyz_module').length, 0);
});

test('RuntimeMetadata normalizes /health, /model-info, /market/coverage dynamically and handles errors, 503 unavailable & abort cleanly', async () => {
  const apiConfigMod = await compileTsModule('src/utils/apiConfig.ts');
  const metaMod = await compileTsModule('src/api/runtimeMetadata.ts', (id) => {
    if (id === './service') return { default: { get: async () => ({}) } };
    if (id === '../utils/apiConfig') return apiConfigMod;
    return {};
  });

  const controller = new AbortController();
  const mockClient = {
    get: async (url) => {
      if (url === '/health') {
        return {
          data: {
            status: 'healthy',
            app_ready: true,
            database_ready: true,
            database_error: null,
            forecast_service_ready: true,
            model_loaded: true,
            model_version: '2.1.0',
            training_source: 'uploaded_csv',
            r2_score: 0.8753,
          },
        };
      }
      if (url === '/model-info') {
        const err = new Error('HTTP 503 Service Unavailable');
        err.response = { status: 503 };
        throw err;
      }
      if (url === '/market/coverage') {
        return {
          data: {
            earliest_arrival_date: '2024-06-06',
            latest_arrival_date: '2026-12-18',
            total_observations: 12427,
            crop_coverage: { distinct_raw_commodities: 73, matched_canonical_crop_ids: 61 },
            mandi_coverage: { distinct_mandis_observed: 2276, matched_canonical_mandis: 28, unresolved_mandis_count: 2237 },
            audit_counts: { quarantined_records: 110, rejected_records: 88, total_ingestion_runs: 48 },
          },
        };
      }
      throw new Error(`Unexpected url: ${url}`);
    },
  };

  const snap = await metaMod.fetchRuntimeMetadataSnapshot(mockClient, controller.signal);
  assert.equal(snap.health.status, 'ready');
  assert.equal(snap.health.data.model_version, '2.1.0');
  assert.equal(snap.modelInfo.status, 'unavailable');
  assert.equal(snap.modelInfo.data, null, 'Unavailable endpoint must not invent fallback model metrics');
  assert.equal(snap.coverage.status, 'ready');
  assert.equal(snap.coverage.data.total_observations, 12427);

  // Cancellation keeps clean loading state rather than showing false error alert
  const abortController = new AbortController();
  abortController.abort();
  const canceledSnap = await metaMod.fetchRuntimeMetadataSnapshot(
    {
      get: async () => {
        const err = new Error('canceled');
        err.name = 'CanceledError';
        err.code = 'ERR_CANCELED';
        throw err;
      },
    },
    abortController.signal
  );
  assert.equal(canceledSnap.health.status, 'loading');
  assert.equal(canceledSnap.health.error, null);
});

test('AppShell, Core UI primitives, Routing & Dashboard ?tab= initialization render cleanly without regressions', async () => {
  const navSrc = fs.readFileSync(path.resolve('src/components/layout/AppShell.tsx'), 'utf8');
  assert.ok(navSrc.includes('href="#main-content"'), 'Skip link must be present for keyboard users');
  assert.ok(navSrc.includes('id="main-content"'), 'Main landmark must expose skip target');
  assert.ok(navSrc.includes('min-h-[44px] min-w-[44px]'), 'Mobile nav touch targets must enforce >=44px');
  assert.ok(navSrc.includes('aria-controls="ap-mobile-more-sheet"'), 'Mobile More overflow trigger missing accessible binding');

  const metaBarSrc = fs.readFileSync(path.resolve('src/components/layout/RuntimeMetadataBar.tsx'), 'utf8');
  assert.ok(metaBarSrc.includes('AI Provider Telemetry: Not exposed by `/health`'));

  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  for (const route of [
    'path="/"',
    'path="/dashboard"',
    'path="/workspace"',
    'path="/explorer"',
    'path="/forecasts"',
    'path="/admin"',
    'path="/markets"',
    'path="/markets/compare"',
    'path="/marketplace"',
    'path="/weather"',
    'path="/farm-economics"',
    'path="/crop-soil"',
    'path="/services"',
    'path="/assistant"',
    'path="*"',
  ]) {
    assert.ok(appSrc.includes(route), `Missing route ${route} in App.tsx`);
  }

  const dashSrc = fs.readFileSync(path.resolve('src/pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes("searchParams.get('tab')"), 'Dashboard must support ?tab= deep links from unified AppShell');

  // Verify AppShell compiles cleanly via esbuild and renders structured output
  const navMod = await compileTsModule('src/config/navigation.ts');
  const themeMod = await compileTsModule('src/context/ThemeContext.tsx', (id) =>
    id === 'react' ? buildReactMock() : {}
  );
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const btnMod = await compileTsModule('src/components/ui/Button.tsx', (id) =>
    id === 'react' ? buildReactMock() : {}
  );
  const cardMod = await compileTsModule('src/components/ui/Card.tsx', (id) =>
    id === 'react' ? buildReactMock() : id === 'lucide-react' ? new Proxy({}, { get: (_, n) => n }) : {}
  );
  const formMod = await compileTsModule('src/components/ui/FormControls.tsx', (id) =>
    id === 'react' ? buildReactMock() : {}
  );
  const stateMod = await compileTsModule('src/components/ui/StateViews.tsx', (id) =>
    id === 'react'
      ? buildReactMock()
      : id === 'lucide-react'
        ? new Proxy({}, { get: (_, n) => n })
        : id === './Button'
          ? btnMod
          : {}
  );
  const uiMod = await compileTsModule('src/components/ui/index.ts', (id) => {
    if (id === './Button') return btnMod;
    if (id === './Card') return cardMod;
    if (id === './FormControls') return formMod;
    if (id === './StateViews') return stateMod;
    return {};
  });
  const iconMod = await compileTsModule('src/components/layout/ModuleIcon.tsx', (id) =>
    id === 'react' ? buildReactMock() : id === 'lucide-react' ? new Proxy({}, { get: (_, n) => n }) : {}
  );
  const runtimeHookMod = { useRuntimeMetadata: () => ({ health: { status: 'ready', data: { status: 'healthy', database_ready: true } }, modelInfo: { status: 'ready', data: { version: '2.1.0', r2: 0.8753, is_synthetic: false } }, coverage: { status: 'ready', data: { total_observations: 12427, latest_arrival_date: '2026-12-18' } }, refresh: async () => {} }) };
  const barMod = await compileTsModule('src/components/layout/RuntimeMetadataBar.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id === '../../utils/formatters') return fmtMod;
    if (id === '../../hooks/useRuntimeMetadata') return runtimeHookMod;
    if (id === '../ui') return uiMod;
    return {};
  });
  const shellMod = await compileTsModule('src/components/layout/AppShell.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id === 'react-router-dom')
      return { Link: 'Link', useLocation: () => ({ pathname: '/admin' }), useNavigate: () => () => {} };
    if (id === '../../config/navigation') return navMod;
    if (id === '../../context/ThemeContext') return themeMod;
    if (id === '../../context/AuthContext') {
      return {
        useAuth: () => ({
          status: 'unauthenticated',
          user: null,
          isAuthenticated: false,
          isAdmin: false,
          hasPermission: () => false,
          logout: async () => {},
        }),
      };
    }
    if (id === '../ui') return uiMod;
    if (id === './ModuleIcon') return iconMod;
    if (id === './RuntimeMetadataBar') return barMod;
    return {};
  });

  const tree = JSON.stringify(
    shellMod.AppShell({
      title: 'Test Shell',
      children: buildReactMock().createElement('div', null, 'Body Content'),
    })
  );
  assert.ok(tree.includes('Test Shell'));
  assert.ok(tree.includes('Body Content'));
  assert.ok(tree.includes('More'));
});
