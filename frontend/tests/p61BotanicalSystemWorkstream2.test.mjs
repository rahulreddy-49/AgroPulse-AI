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

test('P6.1 Workstream 2: PageHeader renders side photographic scene thumbnail cleanly when heroScene is set', async () => {
  const reactMock = buildReactStub();
  const lucideProxy = new Proxy({}, { get: (_, n) => n });
  const cropVisualsMod = await compileTsModule('src/assets/agri/cropVisuals.ts', (id) =>
    id === 'react' ? reactMock : {}
  );
  const agriMod = await compileTsModule('src/components/ui/AgriVisualAsset.tsx', (id) =>
    id === 'react'
      ? reactMock
      : id === '../../assets/agri/cropVisuals'
        ? cropVisualsMod
        : {}
  );
  const headerMod = await compileTsModule('src/components/ui/PageHeader.tsx', (id) => {
    if (id === 'react') return reactMock;
    if (id === 'lucide-react') return lucideProxy;
    if (id === './AgriVisualAsset') return agriMod;
    return {};
  });

  const pageTree = headerMod.PageHeader({
    title: 'Market Intelligence',
    subtitle: 'Wholesale observations',
    heroScene: 'mandi-market',
  });
  const rendered = JSON.stringify(pageTree);
  assert.ok(rendered.includes('Market Intelligence'));
  assert.ok(rendered.includes('"scene":"mandi-market"'));
  assert.ok(rendered.includes('"photo":true'));

  const assetRendered = JSON.stringify(
    agriMod.AgriVisualAsset({
      variant: 'scene',
      scene: 'mandi-market',
      photo: true,
    })
  );
  assert.ok(assetRendered.includes('/assets/agri/'));
  assert.ok(assetRendered.includes('.webp'));
});

test('P6.1 Workstream 2: FarmerDashboardOverview and WorkspaceHubView integrate BotanicalFieldHero and real visual telemetry', () => {
  const dashSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/dashboard/FarmerDashboardOverview.tsx'),
    'utf8'
  );
  const wsSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/workspace/WorkspaceHubView.tsx'),
    'utf8'
  );

  // FarmerDashboardOverview Workstream 2 contracts + Stage 2.2 safety anchors
  assert.ok(dashSource.includes('BotanicalFieldHero'));
  assert.ok(dashSource.includes('variant="segmented"'));
  assert.ok(dashSource.includes('spotSparkline'));
  assert.ok(dashSource.includes('photo'));
  assert.ok(dashSource.includes('No User-Entered Harvest or Yield Records Found'));

  // WorkspaceHubView Workstream 2 contracts
  assert.ok(wsSource.includes('BotanicalFieldHero'));
  assert.ok(wsSource.includes('farm-field-morning.webp'));
  assert.ok(wsSource.includes('Saved Mandis'));
  assert.ok(wsSource.includes('Saved Crops'));
  assert.ok(wsSource.includes('<AgriVisualAsset variant="crop" commodity={item.display_name} size="sm" photo />'));
});

test('P6.1 Workstream 2: MarketIntelligenceView, CrossMandiIntelligenceView, and FarmEconomicsView preserve honesty invariants and upgrade visuals', () => {
  const marketsSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/markets/MarketIntelligenceView.tsx'),
    'utf8'
  );
  const crossMandiSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/markets/CrossMandiIntelligenceView.tsx'),
    'utf8'
  );
  const econSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/economics/FarmEconomicsView.tsx'),
    'utf8'
  );

  assert.ok(marketsSource.includes('spotHistorySeries'));
  assert.ok(marketsSource.includes('Selected Mandi Rate'));
  assert.ok(marketsSource.includes('cov?.distinct_mandis_observed != null'));
  assert.ok(marketsSource.includes('comparison?.markets?.length'));
  assert.ok(marketsSource.includes('<AgriVisualAsset'));
  assert.ok(marketsSource.includes('photo'));

  assert.ok(crossMandiSource.includes('AgriVisualAsset'));
  assert.ok(crossMandiSource.includes('photo'));
  assert.ok(crossMandiSource.includes('Strict Variety &amp; Unit Match'));

  assert.ok(econSource.includes('Withheld / Incomplete'));
  assert.ok(econSource.includes('Estimated net return (before financing & taxes)'));
  assert.ok(econSource.includes('photo'));
});

test('P6.1 Workstream 2: WeatherIntelligenceView places live weather hero above location selector without unsafe spraying claims', () => {
  const weatherSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/weather/WeatherIntelligenceView.tsx'),
    'utf8'
  );

  const heroIdx = weatherSource.indexOf('aria-label="Current Open-Meteo weather hero"');
  const selectorIdx = weatherSource.indexOf('title="Location & Verified Anchor Selector"');
  assert.ok(heroIdx > -1 && selectorIdx > -1);
  assert.ok(heroIdx < selectorIdx, 'Live weather hero should appear above Location & Verified Anchor Selector');
  assert.ok(weatherSource.includes('Hourly Forecast Breakdown Unavailable Under Current Provider Contract'));
  assert.equal(weatherSource.toLowerCase().includes('safe to spray'), false);
  assert.equal(weatherSource.toLowerCase().includes('spraying approved'), false);
});

test('P6.1 Workstream 2: CropSoilIntelligenceView pairs real SHC range bars (never for withheld) and explicit-unit GWET segmented gauge', () => {
  const cropSoilSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/cropSoil/CropSoilIntelligenceView.tsx'),
    'utf8'
  );

  assert.ok(cropSoilSource.includes("ind.status === 'WITHHELD'"));
  assert.ok(cropSoilSource.includes('visual range indicator'));
  assert.ok(cropSoilSource.includes('max={1}'));
  assert.ok(cropSoilSource.includes('unit="GWET"'));
  assert.ok(cropSoilSource.includes('showAsPercentage={false}'));
  assert.ok(cropSoilSource.includes('variant="segmented"'));
  assert.ok(cropSoilSource.includes('<AgriVisualAsset variant="crop" commodity={selectedCrop.display_name} size="md" photo />'));
  assert.ok(cropSoilSource.includes('Heuristic Simulation — Not Verified Pathology CV Model'));
  assert.ok(cropSoilSource.includes('Field Parcel Boundaries &amp; NDVI Telemetry Unavailable'));
});
