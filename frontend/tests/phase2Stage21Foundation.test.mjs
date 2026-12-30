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

test('Stage 2.1 tokens & asset manifest cover unified elevations, crop categories, and shell metrics', () => {
  const tokensCss = fs.readFileSync(path.resolve('src/styles/tokens.css'), 'utf8');
  for (const token of [
    '--ap-shadow-nav:',
    '--ap-surface-glass:',
    '--ap-bg-hero-emerald:',
    '--ap-bg-hero-sky:',
    '--ap-crop-grain:',
    '--ap-crop-spice:',
    '--ap-crop-produce:',
    '--ap-crop-pulse:',
    '--ap-crop-fiber:',
    '--ap-crop-horticulture:',
    '--ap-shell-max-mobile-app:',
    '--ap-app-bottom-height:',
  ]) {
    assert.ok(tokensCss.includes(token), `Missing Stage 2.1 semantic token ${token}`);
  }

  const manifest = fs.readFileSync(path.resolve('src/assets/agri/ASSET_MANIFEST.md'), 'utf8');
  assert.ok(manifest.includes('100% original AgroPulse-AI vector assets'));
  assert.ok(manifest.includes('farm-panorama'));
});

test('Agri crop & scene visual helpers resolve commodity domains and provide safe fallbacks', async () => {
  const visualsMod = await compileTsModule('src/assets/agri/cropVisuals.ts');
  assert.equal(visualsMod.resolveCropCategory('Wheat'), 'grain');
  assert.equal(visualsMod.resolveCropCategory('Turmeric (Dry)'), 'spice');
  assert.equal(visualsMod.resolveCropCategory('Nashik Onion'), 'produce');
  assert.equal(visualsMod.resolveCropCategory('Soyabean'), 'pulse');
  assert.equal(visualsMod.resolveCropCategory('Kapas Cotton'), 'fiber');
  assert.equal(visualsMod.resolveCropCategory('Alphonso Mango'), 'horticulture');
  assert.equal(visualsMod.resolveCropCategory(null), 'grain');
  assert.equal(visualsMod.resolveCropCategory('Unknown_Commodity'), 'grain');
  assert.equal(visualsMod.getCropCategoryMeta('unknown').id, 'grain');
  assert.equal(visualsMod.getAgriSceneMeta('unknown').id, 'farm-panorama');
});

test('ShellContext & RBAC-safe navigation enforce 5 farmer app tabs and isolate admin routes', async () => {
  const shellCtx = await compileTsModule('src/context/ShellContext.tsx', (id) =>
    id === 'react' ? buildReactMock() : {}
  );
  assert.equal(shellCtx.resolveInitialShellMode({ search: '?shell=mobile_app', storedValue: 'web' }), 'mobile_app');
  assert.equal(shellCtx.resolveInitialShellMode({ search: '', storedValue: 'mobile_app' }), 'mobile_app');
  assert.equal(shellCtx.resolveInitialShellMode({ search: '', storedValue: 'invalid' }), 'web');

  const navMod = await compileTsModule('src/config/navigation.ts');
  const appTabs = navMod.getAppStyleBottomNavModules();
  assert.deepEqual(
    appTabs.map((t) => t.label),
    ['Home', 'Markets', 'Farm', 'Marketplace', 'Assistant']
  );
  assert.equal(
    appTabs.some((t) => t.route.includes('admin') || t.moduleId === 'admin'),
    false,
    'Mobile App-Style bottom bar must never expose administrative routes'
  );

  assert.equal(navMod.isAppNavTabActive('/markets/compare', appTabs[1]), true);
  assert.equal(navMod.isAppNavTabActive('/markets', appTabs[1]), true);
  assert.equal(navMod.isAppNavTabActive('/crop-soil', appTabs[2]), true);

  const farmerVisible = navMod.getVisibleModules(() => false);
  const adminVisible = navMod.getVisibleModules((p) => p === 'ADMIN_ML_UPLOAD');
  assert.equal(farmerVisible.some((m) => m.id === 'admin'), false, 'Farmer view must exclude admin nav');
  assert.equal(adminVisible.some((m) => m.id === 'admin'), true, 'Platform admin view must include admin nav');
});

test('Stage 2.1 shared UI primitives compile & guard RadialProgressRing, ChartContainer, PageHeader, and Card 320px wrapping', async () => {
  const reactMock = buildReactMock();
  const lucideProxy = new Proxy({}, { get: (_, name) => name });
  const btnMod = await compileTsModule('src/components/ui/Button.tsx', (id) => (id === 'react' ? reactMock : {}));
  const cardMod = await compileTsModule('src/components/ui/Card.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : {}
  );
  const stateMod = await compileTsModule('src/components/ui/StateViews.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : id === './Button' ? btnMod : {}
  );
  const cropMod = await compileTsModule('src/assets/agri/cropVisuals.ts');
  const assetMod = await compileTsModule('src/components/ui/AgriVisualAsset.tsx', (id) =>
    id === 'react' ? reactMock : id === '../../assets/agri/cropVisuals' ? cropMod : {}
  );
  const pageHeaderMod = await compileTsModule('src/components/ui/PageHeader.tsx', (id) => {
    if (id === 'react') return reactMock;
    if (id === 'lucide-react') return lucideProxy;
    if (id === 'react-router-dom') return { Link: 'Link' };
    if (id === './AgriVisualAsset') return assetMod;
    if (id === './Card') return cardMod;
    return {};
  });
  const kpiMod = await compileTsModule('src/components/ui/KpiCard.tsx', (id) =>
    id === 'react' ? reactMock : id === './Card' ? cardMod : {}
  );
  const chartMod = await compileTsModule('src/components/ui/ChartContainer.tsx', (id) =>
    id === 'react' ? reactMock : id === './Card' ? cardMod : id === './StateViews' ? stateMod : {}
  );
  const filterMod = await compileTsModule('src/components/ui/FilterBar.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : id === './Button' ? btnMod : {}
  );
  const radialMod = await compileTsModule('src/components/ui/RadialProgressRing.tsx', (id) =>
    id === 'react' ? reactMock : {}
  );

  const clampedHigh = JSON.stringify(radialMod.RadialProgressRing({ value: 145, label: 'Verified Coverage' }));
  assert.ok(clampedHigh.includes('100%'), 'RadialProgressRing should clamp >100 values to 100%');

  const kpiTree = JSON.stringify(kpiMod.KpiCard({ title: 'Verified Coverage', value: '12.76%', unitLabel: 'India' }));
  assert.ok(kpiTree.includes('12.76%'));

  const chartErrTree = JSON.stringify(
    chartMod.ChartContainer({
      title: 'Price Curve',
      error: 'Network timeout',
      children: reactMock.createElement('div', null, 'Hidden Chart'),
    })
  );
  assert.ok(chartErrTree.includes('Network timeout'));
  assert.equal(chartErrTree.includes('Hidden Chart'), false);

  const pageHeaderTree = JSON.stringify(
    pageHeaderMod.PageHeader({
      title: 'Market Intelligence',
      heroScene: 'mandi-market',
      statusBadge: { label: 'Live', tone: 'verified' },
    })
  );
  assert.ok(pageHeaderTree.includes('Market Intelligence'));
  assert.ok(pageHeaderTree.includes('mandi-market'));

  const assetSceneTree = JSON.stringify(
    assetMod.AgriVisualAsset({ variant: 'scene', scene: 'mandi-market' })
  );
  assert.ok(assetSceneTree.includes('Mandi Trade'));

  const filterTree = JSON.stringify(
    filterMod.TabBar({
      items: [
        { id: 'all', label: 'All', count: 12 },
        { id: 'verified', label: 'Verified' },
      ],
      activeId: 'all',
      onChange: () => {},
    })
  );
  assert.ok(filterTree.includes('aria-selected'));

  // Card.tsx & GeoEnrichmentAdminCard.tsx 320px headerActions overflow regression guard
  const cardSrc = fs.readFileSync(path.resolve('src/components/ui/Card.tsx'), 'utf8');
  assert.ok(cardSrc.includes('flex-wrap items-center gap-2 min-w-0 max-w-full'), 'Card headerActions must wrap cleanly at 320px');
  const geoCardSrc = fs.readFileSync(path.resolve('src/components/admin/GeoEnrichmentAdminCard.tsx'), 'utf8');
  assert.ok(geoCardSrc.includes('sm:whitespace-nowrap break-words'), 'GeoEnrichmentAdminCard Explorer link must allow wrap under 360px');
});

test('AppShell switches cleanly between Web Shell and RBAC-isolated Mobile App-Style Shell', async () => {
  const reactMock = buildReactMock();
  const lucideProxy = new Proxy({}, { get: (_, name) => name });
  const navMod = await compileTsModule('src/config/navigation.ts');
  const themeMod = await compileTsModule('src/context/ThemeContext.tsx', (id) =>
    id === 'react' ? reactMock : {}
  );
  const btnMod = await compileTsModule('src/components/ui/Button.tsx', (id) => (id === 'react' ? reactMock : {}));
  const cardMod = await compileTsModule('src/components/ui/Card.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : {}
  );
  const formMod = await compileTsModule('src/components/ui/FormControls.tsx', (id) => (id === 'react' ? reactMock : {}));
  const stateMod = await compileTsModule('src/components/ui/StateViews.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : id === './Button' ? btnMod : {}
  );
  const uiMod = { ...btnMod, ...cardMod, ...formMod, ...stateMod };
  const iconMod = await compileTsModule('src/components/layout/ModuleIcon.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : {}
  );
  const barMod = { RuntimeMetadataBar: () => 'RuntimeMetadataBar' };

  const loadShell = (isMobileAppShell, isAdmin) =>
    compileTsModule('src/components/layout/AppShell.tsx', (id) => {
      if (id === 'react') return reactMock;
      if (id === 'lucide-react') return lucideProxy;
      if (id === 'react-router-dom')
        return { Link: 'Link', useLocation: () => ({ pathname: '/markets' }), useNavigate: () => () => {} };
      if (id === '../../config/navigation') return navMod;
      if (id === '../../context/ThemeContext') return themeMod;
      if (id === '../../context/ShellContext') {
        return {
          useShell: () => ({
            shellMode: isMobileAppShell ? 'mobile_app' : 'web',
            isMobileAppShell,
            setShellMode: () => {},
            toggleShellMode: () => {},
          }),
        };
      }
      if (id === '../../context/AuthContext') {
        return {
          useAuth: () => ({
            status: 'authenticated',
            user: { display_name: isAdmin ? 'QA Admin' : 'QA Farmer', role: isAdmin ? 'PLATFORM_ADMIN' : 'FARMER' },
            isAuthenticated: true,
            isAdmin,
            hasPermission: (p) => (isAdmin ? true : p !== 'ADMIN_ML_UPLOAD'),
            logout: async () => {},
          }),
        };
      }
      if (id === '../ui') return uiMod;
      if (id === './ModuleIcon') return iconMod;
      if (id === './RuntimeMetadataBar') return barMod;
      return {};
    });

  const farmerAppShellMod = await loadShell(true, false);
  const farmerTree = JSON.stringify(
    farmerAppShellMod.AppShell({
      title: 'Kisan Home',
      children: reactMock.createElement('div', null, 'Farmer View'),
    })
  );
  assert.ok(farmerTree.includes('mobile_app'));
  assert.ok(farmerTree.includes('Mobile app-style primary navigation'));
  assert.ok(farmerTree.includes('Marketplace'));
  assert.ok(farmerTree.includes('Assistant'));
  assert.equal(farmerTree.includes('Data Lab & Admin'), false, 'Farmer Mobile App Shell must strictly hide Admin route');

  const adminAppShellMod = await loadShell(true, true);
  const adminTree = JSON.stringify(
    adminAppShellMod.AppShell({
      title: 'Kisan Home',
      children: reactMock.createElement('div', null, 'Admin View'),
    })
  );
  assert.ok(adminTree.includes('Data Lab & Admin'), 'Platform admin should retain directory access');

  const appShellSrc = fs.readFileSync(path.resolve('src/components/layout/AppShell.tsx'), 'utf8');
  assert.ok(appShellSrc.includes('fixed md:sticky bottom-0'), 'Mobile app bottom bar must stay fixed on mobile and sticky inside desktop preview frame');
  assert.ok(appShellSrc.includes('md:overflow-y-auto'), 'Desktop mobile-app frame needs internal vertical scroll for sticky nav pinning');
  const indexCssSrc = fs.readFileSync(path.resolve('src/index.css'), 'utf8');
  assert.ok(indexCssSrc.includes('[data-shell-mode="mobile_app"] main .lg\\:flex-row'), 'Mobile app desktop preview must override multi-column lg flex-row');
  const explorerSrc = fs.readFileSync(path.resolve('src/pages/GlobalExplorerPage.tsx'), 'utf8');
  assert.ok(explorerSrc.includes('min-w-[min(100%,18rem)]'), 'Explorer top banner must prevent flex-1 text squeeze in narrow app preview');
});
