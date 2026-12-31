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

async function loadCropSoilHelpers() {
  const wxHelpers = await compileTsModule('src/components/weather/weatherIntelligenceHelpers.ts');
  return compileTsModule('src/components/cropSoil/cropSoilHelpers.ts', (id) => {
    if (id === '../weather/weatherIntelligenceHelpers') return wxHelpers;
    return {};
  });
}

test('Stage 2.5 Workstream 1: preserves VERIFIED_CROP vs NEEDS_REVIEW vs UNKNOWN classification without inflating counts', async () => {
  const h = await loadCropSoilHelpers();

  const sampleCrops = [
    {
      crop_id: 'rice',
      display_name: 'Rice',
      category: 'cereals_and_millets',
      aliases: ['Paddy'],
      local_names: ['Dhan'],
      official_agmarknet_names: ['Paddy(Dhan)(Common)'],
      mapping_status: 'verified',
      season: 'Kharif',
      price_unit: 'INR/quintal',
      classification: 'VERIFIED_CROP',
    },
    {
      crop_id: 'basil',
      display_name: 'Basil',
      category: 'medicinal_and_aromatic_crops',
      aliases: [],
      local_names: ['Tulsi'],
      official_agmarknet_names: [],
      mapping_status: 'needs_review',
      season: 'Perennial',
      price_unit: 'INR/quintal',
      classification: 'NEEDS_REVIEW',
    },
    {
      crop_id: 'quinoa',
      display_name: 'Quinoa',
      category: 'cereals_and_millets',
      aliases: [],
      local_names: [],
      official_agmarknet_names: [],
      mapping_status: 'unmapped',
      season: 'Rabi',
      price_unit: 'INR/quintal',
      classification: 'UNKNOWN',
    },
  ];

  const summary = h.summarizeCropRegistryBreakdown(sampleCrops);
  assert.equal(summary.total, 3);
  assert.equal(summary.verifiedCount, 1);
  assert.equal(summary.needsReviewCount, 1);
  assert.equal(summary.unknownCount, 1);

  assert.equal(h.filterCanonicalCrops(sampleCrops, { search: 'Dhan' }).length, 1);
  assert.equal(h.filterCanonicalCrops(sampleCrops, { classification: 'NEEDS_REVIEW' }).length, 1);
  assert.equal(h.filterCanonicalCrops(sampleCrops, { season: 'rabi' }).length, 1);
});

test('Stage 2.5 Workstream 1: Soil Health Card validation and withheld missing lab values (never fabricates pH/NPK)', async () => {
  const h = await loadCropSoilHelpers();

  const blankShc = h.evaluateShcIndicators({
    phosphorusUnit: 'elemental_P_kg_ha',
    potassiumUnit: 'elemental_K_kg_ha',
    areaUnit: 'acre',
  });
  assert.equal(blankShc.length, 5);
  assert.ok(blankShc.every((ind) => ind.status === 'WITHHELD'));
  assert.ok(blankShc.every((ind) => ind.statusLabel === 'Withheld — Enter Lab Values'));

  const validCheck = h.validateShcInputs({
    nitrogenKgHa: 240,
    phosphorusValue: 18,
    phosphorusUnit: 'elemental_P_kg_ha',
    potassiumValue: 220,
    potassiumUnit: 'elemental_K_kg_ha',
    soilPh: 6.8,
    organicCarbonPct: 0.62,
    areaValue: 2.5,
    areaUnit: 'acre',
  });
  assert.equal(validCheck.valid, true);

  const badPh = h.validateShcInputs({
    soilPh: 16,
    phosphorusUnit: 'P2O5_kg_ha',
    potassiumUnit: 'K2O_kg_ha',
    areaUnit: 'acre',
  });
  assert.equal(badPh.valid, false);

  const evaluated = h.evaluateShcIndicators({
    nitrogenKgHa: 240,
    phosphorusValue: 10,
    phosphorusUnit: 'elemental_P_kg_ha',
    potassiumValue: 150,
    potassiumUnit: 'K2O_kg_ha',
    soilPh: 5.2,
    organicCarbonPct: 0.6,
    areaUnit: 'acre',
  });
  const pCard = evaluated.find((e) => e.id === 'phosphorus');
  assert.equal(pCard.status, 'MEDIUM');
  assert.ok(pCard.normalizedLabel.includes('22.9 kg/ha'));
  const phCard = evaluated.find((e) => e.id === 'ph');
  assert.equal(phCard.status, 'ACIDIC');
  assert.ok(phCard.note.includes('not auto-prescribed'));
});

test('Stage 2.5 Workstream 1: fertilizer nutrient carrier math (Urea 46%, SSP 16%, DAP 18/46 N credit, MOP 60%) & NASA POWER wetness boundary', async () => {
  const h = await loadCropSoilHelpers();

  const withheld = h.calculateFertilizerEstimate({
    targetNKgHa: null,
    targetP2O5KgHa: 60,
    targetK2OKgHa: 40,
    areaValue: 1,
    areaUnit: 'hectare',
    phosphorusSource: 'SSP_16',
  });
  assert.equal(withheld.status, 'WITHHELD');

  const sspPlan = h.calculateFertilizerEstimate({
    targetNKgHa: 120,
    targetP2O5KgHa: 60,
    targetK2OKgHa: 40,
    areaValue: 1,
    areaUnit: 'hectare',
    phosphorusSource: 'SSP_16',
  });
  assert.equal(sspPlan.status, 'COMPUTED');
  assert.equal(sspPlan.areaHectares, 1);
  assert.equal(sspPlan.ureaKg, 260.9);
  assert.equal(sspPlan.sspKg, 375);
  assert.equal(sspPlan.mopKg, 66.7);

  // DAP supplies 18% N credit that reduces Urea requirement accurately
  const dapPlan = h.calculateFertilizerEstimate({
    targetNKgHa: 120,
    targetP2O5KgHa: 46,
    targetK2OKgHa: 60,
    areaValue: 1,
    areaUnit: 'hectare',
    phosphorusSource: 'DAP_18_46',
  });
  assert.equal(dapPlan.dapKg, 100);
  assert.equal(dapPlan.dapNitrogenCreditKg, 18);
  assert.equal(dapPlan.ureaKg, 221.7);
  assert.equal(dapPlan.mopKg, 100);

  // NASA POWER root-zone soil wetness only allowed for the 7 verified anchors
  const nonAnchor = h.evaluateRootZoneSoilWetness('unknown_mandi', {
    canonical_market_id: 'unknown_mandi',
    daily_series: [{ date: '2026-12-15', root_wetness: 0.6 }],
  });
  assert.equal(nonAnchor.status, 'UNAVAILABLE');

  const anchor = h.evaluateRootZoneSoilWetness('india_telangana_nizamabad_nizamabad-turmeric-yard', {
    canonical_market_id: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
    market_name: 'Nizamabad Turmeric Yard',
    daily_series: [{ date: '2026-12-14', root_wetness: 0.58 }, { date: '2026-12-15', root_wetness: 0.62 }],
  });
  assert.equal(anchor.status, 'AVAILABLE');
  assert.equal(anchor.latestWetness, 0.62);
  assert.equal(anchor.meanWetness, 0.6);

  const disclosures = h.getCropSoilUnavailableDisclosures();
  assert.ok(disclosures.some((d) => d.id === 'no-ndvi' && d.status === 'UNAVAILABLE'));
  assert.ok(disclosures.some((d) => d.id === 'heuristic-cv' && d.status === 'HEURISTIC_ONLY'));
});

test('Stage 2.5 Workstream 2 & 3: promotes /crop-soil off PlannedModulePage and preserves SHC, NDVI & DiseaseScanner guardrails', () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  const pageSrc = fs.readFileSync(path.resolve('src/pages/CropSoilIntelligencePage.tsx'), 'utf8');
  const viewSrc = fs.readFileSync(path.resolve('src/components/cropSoil/CropSoilIntelligenceView.tsx'), 'utf8');

  assert.ok(appSrc.includes("const CropSoilIntelligencePage = lazy(() => import('./pages/CropSoilIntelligencePage'));"));
  assert.ok(appSrc.includes('path="/crop-soil"'));
  assert.ok(appSrc.includes('element={<CropSoilIntelligencePage />}'));
  assert.ok(navSrc.includes("id: 'cropSoil',"));
  assert.ok(navSrc.includes("route: '/crop-soil',"));
  assert.ok(pageSrc.includes('<AppShell'));
  assert.ok(pageSrc.includes('<CropSoilIntelligenceView />'));

  assert.ok(viewSrc.includes('heroScene="soil-parcels"'));
  assert.ok(viewSrc.includes('Withheld — Enter Lab Values'));
  assert.ok(viewSrc.includes('Heuristic Simulation — Not Verified Pathology CV Model'));
  assert.ok(viewSrc.includes('Field Parcel Boundaries &amp; NDVI Telemetry Unavailable'));
  assert.ok(viewSrc.includes('NASA POWER Root-Zone Soil Wetness (GWETROOT · 7 Anchors Only)'));
  assert.ok(viewSrc.includes('Educational Integrated Pest Management (IPM) Reference Library'));
  assert.ok(viewSrc.includes('<DiseaseScanner />'));
});

