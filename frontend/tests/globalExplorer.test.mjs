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

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(' ');
  if (typeof node === 'object') {
    const propsText = Object.entries(node.props || {})
      .filter(([k]) => k !== 'children')
      .map(([, v]) => (typeof v === 'string' ? v : ''))
      .join(' ');
    return `${propsText} ${collectText(node.children)} ${collectText(node.props?.children)}`;
  }
  return '';
}

function buildMockRequire(overrides = {}) {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => [initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (val) => ({ current: val }),
    lazy: (loader) => loader,
    Suspense: ({ children }) => children,
  };
  reactMock.default = reactMock;

  return (id) => {
    if (overrides[id]) return overrides[id];
    if (id === 'react') return reactMock;
    if (id === 'react-router-dom') {
      return {
        useNavigate: () => () => {},
        useLocation: () => ({ search: '' }),
      };
    }
    if (id === 'lucide-react') {
      return new Proxy(
        {},
        {
          get: (_, prop) => (props) => ({ type: String(prop), props: props || {}, children: [] }),
        }
      );
    }
    if (id === 'react-leaflet') {
      return new Proxy(
        {},
        {
          get: (_, prop) => (props) => ({
            type: `Leaflet_${String(prop)}`,
            props: props || {},
            children: props?.children || [],
          }),
        }
      );
    }
    if (id.endsWith('.css')) return {};
    return {};
  };
}

test('explorerHelpers enforces strict coordinate verification, zoom boundaries, and country level ordering', async () => {
  const helpers = await compileTsModule('src/utils/explorerHelpers.ts');

  const mixedMarkets = [
    { market_id: 'm1', market_name: 'Seeded APMC', lat: 18.67, lng: 78.09, agmarknet_verified: true },
    { market_id: 'm2', market_name: 'Unseeded Yard', lat: null, lng: null, agmarknet_verified: true },
    { market_id: 'm3', market_name: 'NaN Yard', lat: Number.NaN, lng: 77.1, agmarknet_verified: false },
    { market_id: 'm4', market_name: 'Invalid Lat', lat: 140, lng: 77.1, agmarknet_verified: false },
  ];
  const mappable = helpers.filterMarketsWithVerifiedCoords(mixedMarkets);
  assert.equal(mappable.length, 1);
  assert.equal(mappable[0].market_id, 'm1');

  assert.equal(helpers.resolveBoundaryRequestPlan(3, 'IN').admLevel, 'ADM0');
  assert.equal(helpers.resolveBoundaryRequestPlan(5, 'US').admLevel, 'ADM1');
  assert.equal(helpers.resolveBoundaryRequestPlan(6, 'IN').admLevel, 'ADM2');

  const bbox = helpers.formatBboxQuery(68.1, 6.5, 97.4, 37.1);
  assert.equal(bbox, '68.1000,6.5000,97.4000,37.1000');

  const ordered = helpers.buildCountryLevelTabs([
    { level_order: 2, level_code: 'county', unit_count: 7, with_boundary_count: 0 },
    { level_order: 1, level_code: 'state', unit_count: 3, with_boundary_count: 3 },
  ]);
  assert.deepEqual(
    ordered.map((x) => x.level_code),
    ['state', 'county']
  );

  assert.equal(helpers.getStageMeta('REGISTRY_ONLY').isCompleteCoverage, false);
  assert.equal(helpers.getStageMeta('NO_SOURCE_DATA_FOUND').isCompleteCoverage, false);
});

test('GlobalExplorerMap renders only verified coordinate pins and honest missing-coordinate notice', async () => {
  const helpers = await compileTsModule('src/utils/explorerHelpers.ts');
  const mapMod = await compileTsModule(
    'src/components/explorer/GlobalExplorerMap.tsx',
    buildMockRequire({
      '../../utils/explorerHelpers': helpers,
      '../../api/geoService': {
        fetchGeoBoundaries: async () => ({ total: 0, limit: 50, offset: 0, include_geometry: true, items: [] }),
      },
    })
  );

  const el = mapMod.GlobalExplorerMap({
    selectedCountryIso2: 'IN',
    selectedAreaId: null,
    selectedAreaName: null,
    focusCoords: [21.1, 79.0],
    focusZoom: 5,
    markets: [
      {
        market_id: 'm_verified',
        country_iso2: 'IN',
        admin_area_id: 'IN_LGD_DT_533',
        admin_level_1: 'Telangana',
        admin_level_2: 'Nizamabad',
        market_name: 'Nizamabad Yard',
        market_type: 'apmc_mandi',
        aliases: [],
        lat: 18.67,
        lng: 78.09,
        coordinate_granularity: 'district_centroid',
        is_seed: true,
        agmarknet_verified: true,
        observation_count: 15,
        source_id: 'agropulse_world_locations_seed',
        verification_status: 'VERIFIED',
      },
      {
        market_id: 'm_missing',
        country_iso2: 'IN',
        admin_area_id: 'IN_LGD_DT_533',
        admin_level_1: 'Telangana',
        admin_level_2: 'Nizamabad',
        market_name: 'NoCoord APMC',
        market_type: 'apmc_mandi',
        aliases: [],
        lat: null,
        lng: null,
        coordinate_granularity: 'none',
        is_seed: false,
        agmarknet_verified: true,
        observation_count: 5,
        source_id: 'data_gov_in_agmarknet',
        verification_status: 'VERIFIED',
      },
    ],
    totalMarketsUnfiltered: 2327,
    selectedMarketId: null,
    onSelectCountryIso2: () => {},
    onSelectBoundary: () => {},
    onSelectMarket: () => {},
  });

  const text = collectText(el);
  assert.match(text, /Verified Pins \( 1 \)/);
  assert.match(text, /Natural Earth boundaries are generalized cartographic datasets/);
  assert.match(text, /2,326\s+additional markets lack verified coordinates/);
  assert.doesNotMatch(text, /NoCoord APMC/);
});

test('Explorer panels preserve coverage honesty, empty observations, and global layout structure', async () => {
  const helpers = await compileTsModule('src/utils/explorerHelpers.ts');
  const sharedReq = buildMockRequire({
    '../../utils/explorerHelpers': helpers,
    '../utils/explorerHelpers': helpers,
    '../../api/geoService': {
      fetchGeoCountries: async () => ({ total: 0, limit: 50, offset: 0, items: [] }),
      fetchGeoAdminLevels: async () => ({ country_iso2: 'IN', defined_schema_levels: [], available_admin_levels: [], boundary_polygon_counts: {} }),
      fetchGeoAdminUnits: async () => ({ total: 0, limit: 30, offset: 0, items: [] }),
      fetchAreaRelationships: async () => ({ area_id: '', parent_relationships: [], child_relationships: [] }),
      fetchGeoElectoral: async () => ({ total: 0, limit: 30, offset: 0, items: [] }),
      fetchGeoMarkets: async () => ({ total: 0, limit: 25, offset: 0, items: [] }),
      fetchVerifiedObservations: async () => ({ total: 0, limit: 20, offset: 0, items: [] }),
      fetchGeoSpatialLinks: async () => ({ total: 0, limit: 20, offset: 0, items: [] }),
      fetchCanonicalCrops: async () => ({ total: 198, limit: 24, offset: 0, summary: { total_registered_crops: 198 }, items: [] }),
      fetchCropDiscovery: async () => ({ review_queue_count: 3, review_queue: [] }),
      fetchUniversalCropCoverage: async () => ({ summary: { total_registered_crops: 198, crops_with_observed_data: 79, needs_review_count: 3 }, crops: [] }),
      fetchGeoCropCoverage: async () => ({ total: 0, items: [] }),
      fetchGeoHierarchy: async () => ({ world_countries_count: 252, validated_boundary_polygons: { total: 5714 } }),
      fetchGeoCoverageStages: async () => ({ total: 252, limit: 35, offset: 0, stage_distribution: {}, items: [] }),
      fetchGeoBoundaries: async () => ({ total: 0, limit: 50, offset: 0, include_geometry: true, items: [] }),
    },
  });

  const adminMod = await compileTsModule('src/components/explorer/AdminHierarchyPanel.tsx', sharedReq);
  const marketMod = await compileTsModule('src/components/explorer/MarketIntelligencePanel.tsx', sharedReq);
  const cropMod = await compileTsModule('src/components/explorer/CropUniversePanel.tsx', sharedReq);
  const covMod = await compileTsModule('src/components/explorer/CoverageMatrixPanel.tsx', sharedReq);

  const adminText = collectText(
    adminMod.AdminHierarchyPanel({
      selectedCountryIso2: 'IN',
      onSelectCountry: () => {},
      onFocusMapArea: () => {},
    })
  );
  assert.match(adminText, /India LGD Snapshot \(08Dec2026\)/);
  assert.match(adminText, /Electoral \(Isolated\)/);

  const marketText = collectText(
    marketMod.MarketIntelligencePanel({
      selectedCountryIso2: 'IN',
      selectedMarket: {
        market_id: 'm1',
        country_iso2: 'IN',
        admin_area_id: 'IN_LGD_DT_533',
        admin_level_1: 'Telangana',
        admin_level_2: 'Nizamabad',
        market_name: 'Nizamabad Yard',
        market_type: 'apmc_mandi',
        aliases: [],
        lat: null,
        lng: null,
        coordinate_granularity: 'none',
        is_seed: false,
        agmarknet_verified: true,
        observation_count: 0,
        source_id: 'data_gov_in_agmarknet',
        verification_status: 'VERIFIED',
      },
      onSelectMarket: () => {},
    })
  );
  assert.match(marketText, /Unavailable \(NULL\)/);
  assert.match(marketText, /NO_OBSERVATION_EXISTS/);

  const cropText = collectText(
    cropMod.CropUniversePanel({
      selectedCountryIso2: 'IN',
      onJumpToCropMarkets: () => {},
    })
  );
  assert.match(cropText, /Universal Canonical Crop Registry/);
  assert.match(cropText, /Canonical Registry \( 198 \)/);

  const covText = collectText(covMod.CoverageMatrixPanel({ onSelectCountryIso2: () => {} }));
  assert.match(covText, /Geographic Geometry Availability .* Agricultural Price Coverage/);
  assert.match(covText, /NO_SOURCE_DATA_FOUND/);
});
