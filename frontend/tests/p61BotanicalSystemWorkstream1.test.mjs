import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { transform } from 'esbuild';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_ROOT = path.resolve(__dirname, '../src');

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(SRC_ROOT, '..', relPath);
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

function buildReactStub() {
  const reactStub = {
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (init) => [typeof init === 'function' ? init() : init, () => {}],
    useEffect: () => {},
    useMemo: (fn) => fn(),
    useCallback: (fn) => fn,
    useRef: (init) => ({ current: init }),
  };
  reactStub.default = reactStub;
  return reactStub;
}

test('P6.1 Workstream 1: Botanical light & dark semantic tokens define sage mist, green primary, amber, sky & navigation pills', () => {
  const tokens = fs.readFileSync(path.resolve(SRC_ROOT, 'styles/tokens.css'), 'utf8');
  assert.ok(tokens.includes('--ap-bg-canvas: #f3f7f4;'));
  assert.ok(tokens.includes('--ap-action-primary: #15803d;'));
  assert.ok(tokens.includes('--ap-accent-emerald: #10b981;'));
  assert.ok(tokens.includes('--ap-nav-active-bg: #e7f6ec;'));
  assert.ok(tokens.includes('--ap-radius-lg: 20px;'));
  assert.ok(tokens.includes('html.dark'));
  assert.ok(tokens.includes('--ap-bg-canvas: #08100c;'));
  assert.ok(tokens.includes('--ap-bg-surface: #0f1b15;'));
});

test('P6.1 Workstream 1: RadialProgressRing handles null/zero/invalid values, explicit denominator, segmented mode, and never divides by zero', async () => {
  const reactMock = buildReactStub();
  const radialMod = await compileTsModule('src/components/ui/RadialProgressRing.tsx', (id) =>
    id === 'react' ? reactMock : {}
  );

  // Null / NaN / invalid max render Unavailable cleanly
  const nullText = JSON.stringify(radialMod.RadialProgressRing({ value: null, label: 'Data Quality' }));
  assert.ok(nullText.includes('Unavailable'));
  assert.equal(nullText.includes('NaN'), false);

  const zeroMaxText = JSON.stringify(radialMod.RadialProgressRing({ value: 50, max: 0, label: 'Coverage' }));
  assert.ok(zeroMaxText.includes('Unavailable'));

  // Non-percentage unit does not force '%'
  const unitText = JSON.stringify(
    radialMod.RadialProgressRing({
      value: 28,
      max: 36,
      unit: 'mandis',
      showAsPercentage: false,
      label: 'Located Mandis',
    })
  );
  assert.ok(unitText.includes('28 mandis'));
  assert.equal(unitText.includes('28%'), false);

  // Segmented gauge variant
  const segText = JSON.stringify(
    radialMod.RadialProgressRing({
      value: 87.5,
      variant: 'segmented',
      label: 'Model R2 Share',
    })
  );
  assert.ok(segText.includes('87.5%'));
  assert.ok(segText.includes('"line"'));
});

test('P6.1 Workstream 1: KpiCard handles loading, unavailable states, and optional real sparkline without inventing trend lines', async () => {
  const reactMock = buildReactStub();
  const lucideProxy = new Proxy({}, { get: (_, n) => n });
  const cardMod = await compileTsModule('src/components/ui/Card.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : {}
  );
  const kpiMod = await compileTsModule('src/components/ui/KpiCard.tsx', (id) =>
    id === 'react' ? reactMock : id === './Card' ? cardMod : {}
  );

  const loadingTree = JSON.stringify(kpiMod.KpiCard({ title: 'Spot Price', value: 16000, loading: true }));
  assert.ok(loadingTree.includes('Loading Spot Price'));

  const unavailTree = JSON.stringify(kpiMod.KpiCard({ title: 'Live Yield', value: null }));
  assert.ok(unavailTree.includes('Unavailable'));
  assert.equal(unavailTree.includes('"path"'), false);

  // Valid >=2 series renders sparkline path; <2 does not
  const singlePoint = JSON.stringify(kpiMod.KpiCard({ title: 'Spot Price', value: '₹4,200', sparkline: [4200] }));
  assert.equal(singlePoint.includes('"path"'), false);

  const multiPoint = JSON.stringify(
    kpiMod.KpiCard({ title: 'Spot Price', value: '₹4,200', sparkline: [3900, 4050, 4200] })
  );
  assert.ok(multiPoint.includes('"path"'));
  assert.ok(multiPoint.includes('M3.0'));
});

test('P6.1 Workstream 1: DomainStatusBadge, BotanicalFieldHero, and generated WebP assets integrate cleanly with graceful fallback', async () => {
  const reactMock = buildReactStub();
  const lucideProxy = new Proxy({}, { get: (_, n) => n });
  const cardMod = await compileTsModule('src/components/ui/Card.tsx', (id) =>
    id === 'react' ? reactMock : id === 'lucide-react' ? lucideProxy : {}
  );
  const cropMod = await compileTsModule('src/assets/agri/cropVisuals.ts');
  const assetMod = await compileTsModule('src/components/ui/AgriVisualAsset.tsx', (id) =>
    id === 'react' ? reactMock : id === '../../assets/agri/cropVisuals' ? cropMod : {}
  );
  const heroMod = await compileTsModule('src/components/ui/BotanicalFieldHero.tsx', (id) => {
    if (id === 'react') return reactMock;
    if (id === '../../assets/agri/cropVisuals') return cropMod;
    if (id === './AgriVisualAsset') return assetMod;
    if (id === './Card') return cardMod;
    return {};
  });

  // CONFIGURED never equals live availability
  const cfgBadge = JSON.stringify(cardMod.DomainStatusBadge({ status: 'configured' }));
  assert.ok(cfgBadge.includes('Configured'));
  assert.equal(cfgBadge.includes('Available'), false);

  const simBadge = JSON.stringify(cardMod.DomainStatusBadge({ status: 'simulated' }));
  assert.ok(simBadge.includes('Simulated (Heuristic)'));

  const heroTree = JSON.stringify(
    heroMod.BotanicalFieldHero({
      title: 'Kharif Field Readiness',
      telemetry: [{ label: 'Market Source', value: 'AGMARKNET Verified', tone: 'verified' }],
    })
  );
  assert.ok(heroTree.includes('/assets/agri/hero-farm-aerial.webp'));
  assert.ok(heroTree.includes('AGMARKNET Verified'));

  // Verify all 6 optimized WebP images exist cleanly in frontend/public/assets/agri/
  const publicAgriDir = path.resolve(SRC_ROOT, '../public/assets/agri');
  for (const filename of [
    'hero-farm-aerial.webp',
    'farm-field-morning.webp',
    'crop-wheat-grain.webp',
    'crop-turmeric-spice.webp',
    'crop-tomato-produce.webp',
    'crop-cotton-fiber.webp',
  ]) {
    assert.ok(fs.existsSync(path.join(publicAgriDir, filename)), `Missing generated WebP asset ${filename}`);
  }
});

test('P6.1 Workstream 1: AppShell declutters farmer header and LandingPage embeds editorial field imagery + crop showcase without fake telemetry', () => {
  const shellSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'components/layout/AppShell.tsx'), 'utf8');
  assert.ok(shellSrc.includes("activeModule?.id === 'admin'"), 'RuntimeMetadataBar should render only when needed (e.g., Admin)');
  assert.ok(shellSrc.includes('Smart Farm OS'));
  assert.ok(shellSrc.includes('var(--ap-nav-active-bg)'));
  assert.ok(shellSrc.includes("e.key === 'Escape'"), 'Search dialog must dismiss cleanly on Escape');
  assert.ok(shellSrc.includes('min-w-[min(100%,16rem)] flex-1'), 'Header text container must allow wrap at 1024px tablet width');

  const landingSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'pages/LandingPage.tsx'), 'utf8');
  assert.ok(landingSrc.includes('/assets/agri/hero-farm-aerial.webp'));
  assert.ok(landingSrc.includes('Commodity Coverage Domains'));
  assert.ok(landingSrc.includes('Illustrative Category Artwork'));
  assert.equal(landingSrc.toLowerCase().includes('ndvi'), false);
});
