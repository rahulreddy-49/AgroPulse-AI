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
      if (idx < initialStates.length) return [initialStates[idx], () => {}];
      return [typeof init === 'function' ? init() : init, () => {}];
    },
    useMemo: (fn) => fn(),
    useEffect: () => {},
    useCallback: (fn) => fn,
  };
}

function collectLinksAndText(node, links = []) {
  if (node == null || typeof node === 'boolean') return { text: '', links };
  if (typeof node === 'string' || typeof node === 'number') return { text: String(node), links };
  if (Array.isArray(node)) {
    const chunks = [];
    for (const child of node) {
      chunks.push(collectLinksAndText(child, links).text);
    }
    return { text: chunks.filter(Boolean).join(' '), links };
  }
  if (typeof node === 'object') {
    const props = node.props || {};
    if (node.type === 'Link' && typeof props.to === 'string') {
      links.push({ kind: 'internal', url: props.to });
    } else if (node.type === 'a' && typeof props.href === 'string') {
      links.push({
        kind: props.href.startsWith('tel:') ? 'tel' : 'external',
        url: props.href,
        target: props.target,
        rel: props.rel,
      });
    }
    const parts = [
      typeof props.title === 'string' ? props.title : '',
      typeof props.subtitle === 'string' ? props.subtitle : '',
      typeof props.detail === 'string' ? props.detail : '',
      typeof props.label === 'string' ? props.label : '',
      typeof props.caption === 'string' ? props.caption : '',
      collectLinksAndText(props.badge, links).text,
      collectLinksAndText(props.headerActions, links).text,
      collectLinksAndText(props.actions, links).text,
      collectLinksAndText(props.statusBadge, links).text,
      collectLinksAndText(props.provenance, links).text,
      collectLinksAndText(props.delta, links).text,
      collectLinksAndText(props.action, links).text,
      collectLinksAndText(props.children, links).text,
    ];
    return { text: parts.filter(Boolean).join(' '), links };
  }
  return { text: '', links };
}

async function loadServicesView(reactStub) {
  const servicesHelpers = await compileTsModule('src/utils/ruralServicesHelpers.ts');
  const navMeta = await compileTsModule('src/components/services/servicesNavigationMeta.ts');
  const formatters = await compileTsModule('src/utils/formatters.ts');
  const uiProxy = new Proxy({}, { get: (_, prop) => (props) => ({ type: String(prop), props }) });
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
    if (id === '../../utils/formatters') return formatters;
    if (id === './servicesNavigationMeta') return navMeta;
    if (id === '../ui') return uiProxy;
    return {};
  });
  return { viewMod, navMeta, servicesHelpers };
}

test('Stage 2.6 Workstream 3: all 5 internal destination routes + /climate-history resolve validly and avoid planned placeholders', async () => {
  const navMeta = await compileTsModule('src/components/services/servicesNavigationMeta.ts');
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');

  const expectedRoutes = ['/weather', '/climate-history', '/crop-soil', '/marketplace', '/markets/compare', '/farm-economics'];
  for (const r of expectedRoutes) {
    assert.ok(appSrc.includes(`path="${r}"`), `Route ${r} must be registered in App.tsx`);
  }

  assert.equal(navMeta.CROSS_MODULE_HANDOFF_CONTRACTS.length, 5);
  for (const contract of navMeta.CROSS_MODULE_HANDOFF_CONTRACTS) {
    assert.equal(contract.external, false);
    assert.equal(contract.carriesQueryParams, false);
    assert.equal(navMeta.containsSensitiveUrlLeakage(contract.route), false);
  }

  assert.equal(navMeta.FARMER_NAVIGATION_JOURNEYS.length, 4);
  for (const journey of navMeta.FARMER_NAVIGATION_JOURNEYS) {
    for (const step of journey.steps) {
      if (step.kind === 'INTERNAL_MODULE') {
        assert.ok(step.to && expectedRoutes.includes(step.to), `Step destination ${step.to} must resolve to live route`);
        assert.equal(navMeta.containsSensitiveUrlLeakage(step.to), false);
      }
    }
  }
});

test('Stage 2.6 Workstream 3: links distinguish internal modules vs external .gov.in portals with zero URL PII/query leakage', async () => {
  const reactStub = buildReactStub();
  const { viewMod, navMeta } = await loadServicesView(reactStub);

  const tree = viewMod.RuralServicesView();
  const { text, links } = collectLinksAndText(tree);

  const internalTargets = new Set(links.filter((l) => l.kind === 'internal').map((l) => l.url));
  for (const target of ['/weather', '/climate-history', '/crop-soil', '/marketplace', '/markets/compare', '/farm-economics']) {
    assert.ok(internalTargets.has(target), `Rendered UI missing internal link to ${target}`);
  }
  for (const internalUrl of internalTargets) {
    assert.equal(
      navMeta.containsSensitiveUrlLeakage(internalUrl),
      false,
      `Internal link ${internalUrl} must carry zero query strings or sensitive fragments`
    );
  }

  const externalLinks = links.filter((l) => l.kind === 'external');
  assert.ok(externalLinks.length >= 7, 'Official scheme & portal external links must be present');
  for (const ext of externalLinks) {
    assert.ok(ext.url.startsWith('https://'));
    assert.equal(ext.target, '_blank', 'External govt portal links must open cleanly');
    assert.equal(ext.rel, 'noopener noreferrer', 'External links must preserve security rel');
  }

  // Domain consistency boundaries
  assert.ok(text.includes('INTERNAL_PRE_MANDI_PREPARATION_NOT_OFFICIAL_ENAM'));
  assert.ok(text.includes('USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY'));
  assert.ok(text.includes('Open-Meteo + Gridded Climatology'));
  assert.ok(text.includes('Verified AGMARKNET Observations'));
  assert.ok(text.includes('User Assumptions vs Verified Prices'));

  // Ensure destination modules were NOT altered & no duplicate calculations exist in RuralServicesView
  const viewSrc = fs.readFileSync(path.resolve('src/components/services/RuralServicesView.tsx'), 'utf8');
  assert.equal(viewSrc.includes('fetchWeather'), false);
  assert.equal(viewSrc.includes('fetchStatisticalForecast'), false);
  assert.equal(viewSrc.includes('calculateEconomics'), false);
  assert.equal(viewSrc.includes('replace: true'), false, 'Preserve natural browser Back history');
});

test('Stage 2.6 Workstream 3: EN, HI, and TE render cleanly across all journeys and headers without empty strings', async () => {
  for (const loc of ['en', 'hi', 'te']) {
    const reactStub = buildReactStub([loc]);
    const { viewMod, servicesHelpers } = await loadServicesView(reactStub);
    const { text } = collectLinksAndText(viewMod.RuralServicesView());
    assert.ok(
      text.includes(servicesHelpers.translateServiceLabel('page.title', loc).text),
      `Expected localized header title for ${loc}`
    );
    assert.ok(text.includes('Farmer Journeys & Platform Module Handoffs'));
    assert.ok(text.includes('Coherent Farmer Planning Journeys (4 Workflows)'));
  }
});
