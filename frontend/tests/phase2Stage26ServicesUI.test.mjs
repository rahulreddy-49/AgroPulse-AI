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

function buildReactStub(initialStates = []) {
  let stateCursor = 0;
  return {
    createElement: (type, props, ...children) => ({
      type: typeof type === 'function' ? type.name || 'Component' : type,
      props: { ...(props || {}), children },
    }),
    Fragment: ({ children }) => children,
    useState: (init) => {
      const idx = stateCursor++;
      if (idx < initialStates.length) {
        return [initialStates[idx], () => {}];
      }
      const val = typeof init === 'function' ? init() : init;
      return [val, () => {}];
    },
    useMemo: (fn) => fn(),
    useEffect: () => {},
    useCallback: (fn) => fn,
  };
}

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(' ');
  if (typeof node === 'object') {
    const props = node.props || {};
    const parts = [
      typeof props.title === 'string' ? props.title : '',
      typeof props.subtitle === 'string' ? props.subtitle : '',
      typeof props.detail === 'string' ? props.detail : '',
      typeof props.message === 'string' ? props.message : '',
      typeof props.label === 'string' ? props.label : '',
      typeof props.caption === 'string' ? props.caption : '',
      collectText(props.badge),
      collectText(props.headerActions),
      collectText(props.actions),
      collectText(props.statusBadge),
      collectText(props.provenance),
      collectText(props.delta),
      collectText(props.action),
      collectText(props.children),
    ];
    return parts.filter(Boolean).join(' ');
  }
  return '';
}

function renderTreeFully(node, reactStub) {
  if (node == null || typeof node === 'boolean') return node;
  if (Array.isArray(node)) return node.map((item) => renderTreeFully(item, reactStub));
  if (typeof node === 'object' && node._rawComponent) {
    return renderTreeFully(node._rawComponent(node.props || {}), reactStub);
  }
  if (typeof node === 'object' && node.props) {
    return {
      ...node,
      props: {
        ...node.props,
        children: renderTreeFully(node.props.children, reactStub),
      },
    };
  }
  return node;
}

async function loadUiWithMocks(reactStub) {
  const servicesHelpers = await compileTsModule('src/utils/ruralServicesHelpers.ts');
  const navMeta = await compileTsModule('src/components/services/servicesNavigationMeta.ts');
  const formatters = await compileTsModule('src/utils/formatters.ts');
  const uiProxy = new Proxy(
    {},
    {
      get: (_, prop) => {
        const Comp = (props) => ({ _rawComponent: null, type: String(prop), props });
        return Comp;
      },
    }
  );
  const iconProxy = new Proxy({}, { get: (_, prop) => () => ({ type: `Icon:${String(prop)}`, props: {} }) });
  const routerMock = {
    Link: (props) => ({ type: 'Link', props }),
    useLocation: () => ({ pathname: '/services' }),
    useNavigate: () => () => {},
  };

  const viewMod = await compileTsModule('src/components/services/RuralServicesView.tsx', (id) => {
    if (id === 'react') return reactStub;
    if (id === 'react-router-dom') return routerMock;
    if (id === 'lucide-react') return iconProxy;
    if (id === '../../utils/ruralServicesHelpers') return servicesHelpers;
    if (id === './servicesNavigationMeta') return navMeta;
    if (id === '../../utils/formatters') return formatters;
    if (id === '../ui') return uiProxy;
    return {};
  });

  const pageMod = await compileTsModule('src/pages/RuralServicesPage.tsx', (id) => {
    if (id === 'react') return reactStub;
    if (id === '../components/layout/AppShell') {
      return {
        AppShell: (props) => ({ type: 'AppShell', props }),
      };
    }
    if (id === '../components/services/RuralServicesView') return viewMod;
    return {};
  });

  return { viewMod, pageMod, servicesHelpers };
}

test('Stage 2.6 Workstream 2: promotes /services off PlannedModulePage and promotes navigation status', async () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes("import('./pages/RuralServicesPage')"), 'App.tsx must lazy-load RuralServicesPage');
  assert.ok(appSrc.includes('path="/services"'), 'App.tsx must retain exact /services route');
  assert.ok(appSrc.includes('<RuralServicesPage />'), '/services route must render RuralServicesPage');
  assert.equal(
    appSrc.includes('moduleName="Rural Services & Kisan Suvidha"'),
    false,
    '/services must no longer render PlannedModulePage placeholder'
  );

  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  assert.equal(navSrc.includes("plannedPhase: 'P3.3'"), false, 'Navigation item services must remove plannedPhase P3.3');

  const navMod = await compileTsModule('src/config/navigation.ts');
  const servicesNav = navMod.AGROPULSE_MODULES.find((m) => m.id === 'services');
  assert.ok(servicesNav, 'services entry must exist in AGROPULSE_MODULES');
  assert.equal(servicesNav.route, '/services');
  assert.equal(servicesNav.status, 'implemented');
  assert.equal(servicesNav.requiredPermission, undefined, '/services must remain accessible without sign-in');

  const reactStub = buildReactStub();
  const { pageMod } = await loadUiWithMocks(reactStub);
  const pageTree = pageMod.RuralServicesPage();
  assert.equal(pageTree.type, 'AppShell');
  assert.equal(pageTree.props.title, 'Rural Services & Kisan Suvidha');
});

test('Stage 2.6 Workstream 2: RuralServicesView renders all 13 categories, 5 unavailable directories, 7 schemes, and non-silent privacy guards', async () => {
  const reactStub = buildReactStub();
  const { viewMod, servicesHelpers } = await loadUiWithMocks(reactStub);

  const rendered = viewMod.RuralServicesView();
  const fullText = collectText(renderTreeFully(rendered, reactStub));

  // Verify 13 categories without duplicate parallel lists
  assert.ok(fullText.includes('13 / 13 Classified'));
  for (const cat of servicesHelpers.KISAN_SUVIDHA_CATEGORIES) {
    assert.ok(fullText.includes(cat.title), `Expected category title ${cat.title} in UI`);
  }

  // Verify 5 unavailable live directories + zero fake provider cards
  assert.ok(fullText.includes('5 Directories Unavailable'));
  assert.ok(fullText.includes('Live Directory Unavailable'));
  assert.ok(fullText.includes('External Official Portal (Leaves AgroPulse)'));
  assert.ok(fullText.includes('1962'));

  // Verify all 7 schemes and NEEDS_REVIEW disclosures appear
  assert.ok(fullText.includes('7 Central Schemes'));
  for (const scheme of servicesHelpers.GOVERNMENT_SCHEMES_CATALOG) {
    assert.ok(fullText.includes(scheme.schemeName), `Expected scheme ${scheme.schemeName}`);
  }
  assert.ok(fullText.includes('Needs Review'));
  assert.ok(fullText.includes('does NOT check live PM-KISAN beneficiary status'));

  // Verify PMFBY calculator distinction & separate 72h / 14-day explanations
  assert.ok(fullText.includes('Maximum indicative farmer premium ceiling — not the exact payable premium'));
  assert.ok(fullText.includes('Actuarial Rate Unavailable'));
  assert.ok(fullText.toLowerCase().includes('actual payable farmer premium may be lower'));
  assert.ok(fullText.toLowerCase().includes('does not submit an official claim') || fullText.includes('does NOT constitute official intimation'));
  assert.ok(fullText.includes('72-hour intimation requirement applies to specified loss situations'));
  assert.ok(fullText.includes('14-day cut-and-spread drying period'));

  // Verify KCC 1800-180-1551 user-initiated tel link & consent defaults
  assert.ok(fullText.includes('1800-180-1551'));
  assert.ok(fullText.includes('User-initiated dialing only'));
  assert.ok(fullText.includes('Explicit Consent Controls (Default Unchecked)'));
  assert.ok(fullText.includes('USER_ENTERED_NOT_VERIFIED_DIRECTORY'));

  // Verify no workspace fetch hooks or localStorage silent retrieval exist in RuralServicesView source
  const viewSrc = fs.readFileSync(path.resolve('src/components/services/RuralServicesView.tsx'), 'utf8');
  assert.equal(viewSrc.includes('fetchWorkspaceOverview'), false);
  assert.equal(viewSrc.includes('localStorage'), false);
  assert.equal(viewSrc.includes('sessionStorage'), false);
  assert.equal(viewSrc.includes('navigator.geolocation'), false);
  assert.ok(viewSrc.includes('tel href') || viewSrc.includes('KCC_HELPLINE_REFERENCE.telHref'));
});

test('Stage 2.6 Workstream 2: PMFBY invalid/insufficient UI banner state and KCC explicit-consent state transitions work cleanly', async () => {
  // State order in RuralServicesView:
  // 0: locale ('te'), 1: activeTab ('all'), 2: kccDrawerOpen (true), 3: consentState (explicit opt-in),
  // 4: candidateContext, 5: kccQuestion, 6: copiedCallBrief, 7: pmfbyCategory (''), 8: sumInsuredText ('-500')
  const customStates = [
    'te',
    'all',
    true,
    {
      hasExplicitUserConsent: true,
      includeCrop: true,
      includeLocation: true,
      includeGrowthStage: false,
      includeWeatherSummary: false,
      excludePersonalIdentifiers: true,
    },
    {
      crop: 'Chilli',
      location: 'Khammam',
      growthStage: 'Flowering',
      weatherSummary: 'Dry wind',
      personalIdentifiersOrPolicyIds: 'SECRET-AADHAAR-9999',
    },
    'Leaf curl check?',
    false,
    'KHARIF_FOOD_OILSEED',
    '-500',
  ];
  const reactStub = buildReactStub(customStates);
  const { viewMod } = await loadUiWithMocks(reactStub);
  const rendered = viewMod.RuralServicesView();
  const fullText = collectText(renderTreeFully(rendered, reactStub));

  assert.ok(fullText.includes('గ్రామీణ సేవలు మరియు కిసాన్ సువిధ'), 'Expected Telugu localized page title');
  assert.ok(
    fullText.includes('Invalid PMFBY Estimator Input'),
    'Negative Sum Insured must show explicit invalid_input banner'
  );
  assert.ok(fullText.includes('Chilli'), 'Opted-in crop must appear in consented call brief');
  assert.ok(fullText.includes('Khammam'), 'Opted-in location must appear in consented call brief');
  assert.equal(fullText.includes('Flowering'), false, 'Unchecked growthStage must stay excluded');
  assert.equal(fullText.includes('SECRET-AADHAAR-9999'), false, 'Personal identifiers must be stripped');
});
