import type { CanonicalCropItem } from '../../types/geoExplorer';
import type { WeatherHistoryPoint, WeatherHistoryResponse } from '../../utils/provenance';
import {
  NASA_POWER_SOURCE_DESCRIPTION,
  NASA_POWER_VERIFIED_ANCHOR_IDS,
} from '../weather/weatherIntelligenceHelpers';

export const UREA_N_FRACTION = 0.46;
export const SSP_P2O5_FRACTION = 0.16;
export const DAP_N_FRACTION = 0.18;
export const DAP_P2O5_FRACTION = 0.46;
export const MOP_K2O_FRACTION = 0.60;
export const ELEMENTAL_P_TO_P2O5 = 2.2914;
export const ELEMENTAL_K_TO_K2O = 1.2046;
export const ACRE_TO_HECTARE = 0.404686;

export type ShcPhosphorusUnit = 'elemental_P_kg_ha' | 'P2O5_kg_ha';
export type ShcPotassiumUnit = 'elemental_K_kg_ha' | 'K2O_kg_ha';

export interface UserShcInput {
  nitrogenKgHa?: number | null;
  phosphorusValue?: number | null;
  phosphorusUnit: ShcPhosphorusUnit;
  potassiumValue?: number | null;
  potassiumUnit: ShcPotassiumUnit;
  soilPh?: number | null;
  organicCarbonPct?: number | null;
  areaValue?: number | null;
  areaUnit: 'acre' | 'hectare';
}

export type ShcRatingStatus = 'LOW' | 'MEDIUM' | 'HIGH' | 'ACIDIC' | 'NEUTRAL' | 'ALKALINE' | 'WITHHELD';

export interface ShcIndicatorResult {
  id: 'nitrogen' | 'phosphorus' | 'potassium' | 'ph' | 'organic_carbon';
  label: string;
  enteredValueLabel: string;
  normalizedLabel: string;
  status: ShcRatingStatus;
  statusLabel: string;
  note: string;
}

export interface ShcValidationResult {
  valid: boolean;
  errors: string[];
}

export interface NutrientDoseInput {
  targetNKgHa?: number | null;
  targetP2O5KgHa?: number | null;
  targetK2OKgHa?: number | null;
  areaValue?: number | null;
  areaUnit: 'acre' | 'hectare';
  phosphorusSource: 'SSP_16' | 'DAP_18_46';
}

export interface FertilizerEstimateResult {
  status: 'COMPUTED' | 'WITHHELD';
  reasonIfWithheld?: string;
  areaHectares: number | null;
  ureaKg: number | null;
  sspKg: number | null;
  dapKg: number | null;
  mopKg: number | null;
  dapNitrogenCreditKg: number | null;
  assumptions: string[];
  formulasUsed: string[];
  disclaimer: string;
}

export interface CropClassificationSummary {
  total: number;
  verifiedCount: number;
  needsReviewCount: number;
  unknownCount: number;
}

export interface RootZoneWetnessSummary {
  status: 'AVAILABLE' | 'UNAVAILABLE';
  marketId: string | null;
  marketName: string | null;
  latestDate: string | null;
  latestWetness: number | null;
  meanWetness: number | null;
  validDaysCount: number;
  sourceLabel: string;
  disclosure: string;
}

export interface EducationalIpmGuideItem {
  id: string;
  cropGroup: string;
  focusPestOrDisease: string;
  culturalPractices: string[];
  scoutingTrigger: string;
  disclaimer: string;
}

export interface UnavailableCapabilityDisclosure {
  id: string;
  capability: string;
  status: 'UNAVAILABLE' | 'HEURISTIC_ONLY';
  explanation: string;
}

export const CROP_CLASSIFICATION_BADGE_MAP: Record<
  'VERIFIED_CROP' | 'NEEDS_REVIEW' | 'UNKNOWN',
  { label: string; tone: 'verified' | 'warning' | 'neutral' }
> = {
  VERIFIED_CROP: { label: 'VERIFIED_CROP', tone: 'verified' },
  NEEDS_REVIEW: { label: 'NEEDS_REVIEW', tone: 'warning' },
  UNKNOWN: { label: 'UNKNOWN', tone: 'neutral' },
};

export function normalizeCropClassification(raw?: string | null): 'VERIFIED_CROP' | 'NEEDS_REVIEW' | 'UNKNOWN' {
  const up = (raw || '').trim().toUpperCase();
  if (up === 'VERIFIED_CROP') return 'VERIFIED_CROP';
  if (up === 'NEEDS_REVIEW') return 'NEEDS_REVIEW';
  return 'UNKNOWN';
}

export function summarizeCropRegistryBreakdown(items: CanonicalCropItem[]): CropClassificationSummary {
  let verifiedCount = 0;
  let needsReviewCount = 0;
  let unknownCount = 0;
  for (const item of items) {
    const cls = normalizeCropClassification(item.classification);
    if (cls === 'VERIFIED_CROP') verifiedCount += 1;
    else if (cls === 'NEEDS_REVIEW') needsReviewCount += 1;
    else unknownCount += 1;
  }
  return {
    total: items.length,
    verifiedCount,
    needsReviewCount,
    unknownCount,
  };
}

export function filterCanonicalCrops(
  items: CanonicalCropItem[],
  opts: {
    search?: string;
    category?: string;
    season?: string;
    classification?: string;
  }
): CanonicalCropItem[] {
  const q = (opts.search || '').trim().toLowerCase();
  const cat = (opts.category || '').trim().toLowerCase();
  const season = (opts.season || '').trim().toLowerCase();
  const cls = (opts.classification || '').trim().toUpperCase();

  return items.filter((item) => {
    if (cat && item.category.toLowerCase() !== cat) return false;
    if (season && !item.season.toLowerCase().includes(season)) return false;
    if (cls && normalizeCropClassification(item.classification) !== cls) return false;
    if (q) {
      const matchesName =
        item.display_name.toLowerCase().includes(q) ||
        item.crop_id.toLowerCase().includes(q) ||
        (item.aliases || []).some((a) => a.toLowerCase().includes(q)) ||
        (item.local_names || []).some((l) => l.toLowerCase().includes(q)) ||
        (item.official_agmarknet_names || []).some((o) => o.toLowerCase().includes(q));
      if (!matchesName) return false;
    }
    return true;
  });
}

export function convertPhosphorusToElemental(value: number, unit: ShcPhosphorusUnit): number {
  return unit === 'elemental_P_kg_ha' ? value : value / ELEMENTAL_P_TO_P2O5;
}

export function convertPhosphorusToP2O5(value: number, unit: ShcPhosphorusUnit): number {
  return unit === 'P2O5_kg_ha' ? value : value * ELEMENTAL_P_TO_P2O5;
}

export function convertPotassiumToElemental(value: number, unit: ShcPotassiumUnit): number {
  return unit === 'elemental_K_kg_ha' ? value : value / ELEMENTAL_K_TO_K2O;
}

export function convertPotassiumToK2O(value: number, unit: ShcPotassiumUnit): number {
  return unit === 'K2O_kg_ha' ? value : value * ELEMENTAL_K_TO_K2O;
}

export function validateShcInputs(input: UserShcInput): ShcValidationResult {
  const errors: string[] = [];
  if (input.nitrogenKgHa != null && (!Number.isFinite(input.nitrogenKgHa) || input.nitrogenKgHa < 0 || input.nitrogenKgHa > 2000)) {
    errors.push('Nitrogen (kg/ha) must be between 0 and 2000.');
  }
  if (input.phosphorusValue != null && (!Number.isFinite(input.phosphorusValue) || input.phosphorusValue < 0 || input.phosphorusValue > 2000)) {
    errors.push('Phosphorus (kg/ha) must be between 0 and 2000.');
  }
  if (input.potassiumValue != null && (!Number.isFinite(input.potassiumValue) || input.potassiumValue < 0 || input.potassiumValue > 3000)) {
    errors.push('Potassium (kg/ha) must be between 0 and 3000.');
  }
  if (input.soilPh != null && (!Number.isFinite(input.soilPh) || input.soilPh < 0 || input.soilPh > 14)) {
    errors.push('Soil pH must be within 0.0 to 14.0.');
  }
  if (input.organicCarbonPct != null && (!Number.isFinite(input.organicCarbonPct) || input.organicCarbonPct < 0 || input.organicCarbonPct > 15)) {
    errors.push('Organic Carbon (%) must be between 0% and 15%.');
  }
  if (input.areaValue != null && (!Number.isFinite(input.areaValue) || input.areaValue <= 0 || input.areaValue > 10000)) {
    errors.push('Field area must be greater than 0.');
  }
  return { valid: errors.length === 0, errors };
}

/**
 * Evaluates strictly user-entered Soil Health Card laboratory metrics.
 * Unentered inputs remain explicit "Withheld — Enter Lab Values" without synthetic defaults.
 */
export function evaluateShcIndicators(input: UserShcInput): ShcIndicatorResult[] {
  const results: ShcIndicatorResult[] = [];

  // 1. Nitrogen (kg/ha)
  if (input.nitrogenKgHa == null || !Number.isFinite(input.nitrogenKgHa)) {
    results.push({
      id: 'nitrogen',
      label: 'Available Nitrogen (N)',
      enteredValueLabel: 'Withheld — Enter Lab Values',
      normalizedLabel: 'kg/ha (User SHC)',
      status: 'WITHHELD',
      statusLabel: 'Withheld — Enter Lab Values',
      note: 'No Soil Health Card nitrogen value entered. Generic Indian reference bands (<280 / 280–560 / >560 kg/ha) apply only after user input.',
    });
  } else {
    const n = Math.round(input.nitrogenKgHa * 10) / 10;
    const status: ShcRatingStatus = n < 280 ? 'LOW' : n <= 560 ? 'MEDIUM' : 'HIGH';
    results.push({
      id: 'nitrogen',
      label: 'Available Nitrogen (N)',
      enteredValueLabel: `${n} kg/ha (User Input)`,
      normalizedLabel: 'Standard SHC <280 Low · 280–560 Med · >560 High',
      status,
      statusLabel: `${status} (Generic Educational Band)`,
      note: 'Suitability varies by crop demand, soil texture, and regional testing protocol.',
    });
  }

  // 2. Phosphorus (distinct elemental P vs P2O5)
  if (input.phosphorusValue == null || !Number.isFinite(input.phosphorusValue)) {
    results.push({
      id: 'phosphorus',
      label: 'Available Phosphorus (P vs P₂O₅)',
      enteredValueLabel: 'Withheld — Enter Lab Values',
      normalizedLabel: input.phosphorusUnit === 'elemental_P_kg_ha' ? 'Elemental P kg/ha' : 'Phosphate P₂O₅ kg/ha',
      status: 'WITHHELD',
      statusLabel: 'Withheld — Enter Lab Values',
      note: 'Elemental P is converted to P₂O₅ explicitly via ×2.2914 before status screening.',
    });
  } else {
    const rawP = Math.round(input.phosphorusValue * 10) / 10;
    const elemP = Math.round(convertPhosphorusToElemental(rawP, input.phosphorusUnit) * 10) / 10;
    const p2o5 = Math.round(convertPhosphorusToP2O5(rawP, input.phosphorusUnit) * 10) / 10;
    const status: ShcRatingStatus = elemP < 10 ? 'LOW' : elemP <= 25 ? 'MEDIUM' : 'HIGH';
    results.push({
      id: 'phosphorus',
      label: 'Available Phosphorus (P vs P₂O₅)',
      enteredValueLabel:
        input.phosphorusUnit === 'elemental_P_kg_ha'
          ? `${elemP} kg P/ha (User Input)`
          : `${p2o5} kg P₂O₅/ha (User Input)`,
      normalizedLabel: `Elemental P: ${elemP} kg/ha · P₂O₅ eq: ${p2o5} kg/ha (P₂O₅ = P × 2.2914)`,
      status,
      statusLabel: `${status} (Olsen P Basis)`,
      note: 'Indian SHC status (<10 / 10–25 / >25 kg elemental P/ha) shown for educational context.',
    });
  }

  // 3. Potassium (distinct elemental K vs K2O)
  if (input.potassiumValue == null || !Number.isFinite(input.potassiumValue)) {
    results.push({
      id: 'potassium',
      label: 'Available Potassium (K vs K₂O)',
      enteredValueLabel: 'Withheld — Enter Lab Values',
      normalizedLabel: input.potassiumUnit === 'elemental_K_kg_ha' ? 'Elemental K kg/ha' : 'Potash K₂O kg/ha',
      status: 'WITHHELD',
      statusLabel: 'Withheld — Enter Lab Values',
      note: 'Elemental K is converted to K₂O explicitly via ×1.2046.',
    });
  } else {
    const rawK = Math.round(input.potassiumValue * 10) / 10;
    const elemK = Math.round(convertPotassiumToElemental(rawK, input.potassiumUnit) * 10) / 10;
    const k2o = Math.round(convertPotassiumToK2O(rawK, input.potassiumUnit) * 10) / 10;
    const status: ShcRatingStatus = elemK < 110 ? 'LOW' : elemK <= 280 ? 'MEDIUM' : 'HIGH';
    results.push({
      id: 'potassium',
      label: 'Available Potassium (K vs K₂O)',
      enteredValueLabel:
        input.potassiumUnit === 'elemental_K_kg_ha'
          ? `${elemK} kg K/ha (User Input)`
          : `${k2o} kg K₂O/ha (User Input)`,
      normalizedLabel: `Elemental K: ${elemK} kg/ha · K₂O eq: ${k2o} kg/ha (K₂O = K × 1.2046)`,
      status,
      statusLabel: `${status} (Generic Educational Band)`,
      note: 'Educational Soil Health Card band (<110 / 110–280 / >280 kg elemental K/ha).',
    });
  }

  // 4. Soil pH (never prescribes lime/gypsum automatically from pH alone)
  if (input.soilPh == null || !Number.isFinite(input.soilPh)) {
    results.push({
      id: 'ph',
      label: 'Soil Reaction (pH)',
      enteredValueLabel: 'Withheld — Enter Lab Values',
      normalizedLabel: '0–14 pH scale (User SHC)',
      status: 'WITHHELD',
      statusLabel: 'Withheld — Enter Lab Values',
      note: 'No soil pH entered. Lime or gypsum amendment quantities are NEVER prescribed from pH alone.',
    });
  } else {
    const ph = Math.round(input.soilPh * 100) / 100;
    const status: ShcRatingStatus = ph < 6.5 ? 'ACIDIC' : ph <= 7.5 ? 'NEUTRAL' : 'ALKALINE';
    results.push({
      id: 'ph',
      label: 'Soil Reaction (pH)',
      enteredValueLabel: `${ph.toFixed(1)} pH (User Input)`,
      normalizedLabel: '<6.5 Acidic · 6.5–7.5 Neutral · >7.5 Alkaline',
      status,
      statusLabel: `${status}`,
      note:
        status === 'ACIDIC'
          ? 'Acidic pH noted; consult a KVK / soil lab for buffer-pH lime requirement before applying amendments (not auto-prescribed).'
          : status === 'ALKALINE'
            ? 'Alkaline pH noted; gypsum requirement requires lab EC & Exchangeable Sodium Percentage (ESP) testing — never auto-prescribed from pH alone.'
            : 'Near-neutral reaction; nutrient availability typically favorable across general field crops.',
    });
  }

  // 5. Organic Carbon (%)
  if (input.organicCarbonPct == null || !Number.isFinite(input.organicCarbonPct)) {
    results.push({
      id: 'organic_carbon',
      label: 'Organic Carbon (OC %)',
      enteredValueLabel: 'Withheld — Enter Lab Values',
      normalizedLabel: '% weight/weight (User SHC)',
      status: 'WITHHELD',
      statusLabel: 'Withheld — Enter Lab Values',
      note: 'No Organic Carbon % entered.',
    });
  } else {
    const oc = Math.round(input.organicCarbonPct * 100) / 100;
    const status: ShcRatingStatus = oc < 0.5 ? 'LOW' : oc <= 0.75 ? 'MEDIUM' : 'HIGH';
    results.push({
      id: 'organic_carbon',
      label: 'Organic Carbon (OC %)',
      enteredValueLabel: `${oc.toFixed(2)}% (User Input)`,
      normalizedLabel: '<0.50% Low · 0.50–0.75% Med · >0.75% High',
      status,
      statusLabel: `${status} (Generic SHC Band)`,
      note: 'Soil organic matter influences water retention and microbial cycling.',
    });
  }

  return results;
}

/**
 * Deterministic straight/compound fertilizer carrier estimate from user-entered N, P2O5, K2O targets.
 * Explicitly documents nutrient fractions and refuses estimates if target doses or area are missing.
 */
export function calculateFertilizerEstimate(input: NutrientDoseInput): FertilizerEstimateResult {
  const disclaimer =
    'Arithmetic estimate strictly from your entered N / P₂O₅ / K₂O targets and field area. Does NOT guarantee yield response or replace district Soil Health Card / KVK guidance.';

  if (
    input.areaValue == null ||
    !Number.isFinite(input.areaValue) ||
    input.areaValue <= 0 ||
    input.targetNKgHa == null ||
    !Number.isFinite(input.targetNKgHa) ||
    input.targetNKgHa < 0 ||
    input.targetP2O5KgHa == null ||
    !Number.isFinite(input.targetP2O5KgHa) ||
    input.targetP2O5KgHa < 0 ||
    input.targetK2OKgHa == null ||
    !Number.isFinite(input.targetK2OKgHa) ||
    input.targetK2OKgHa < 0
  ) {
    return {
      status: 'WITHHELD',
      reasonIfWithheld: 'Withheld — Enter valid target N, P₂O₅, K₂O (kg/ha) doses and field area.',
      areaHectares: null,
      ureaKg: null,
      sspKg: null,
      dapKg: null,
      mopKg: null,
      dapNitrogenCreditKg: null,
      assumptions: [],
      formulasUsed: [],
      disclaimer,
    };
  }

  const areaHa =
    input.areaUnit === 'hectare' ? input.areaValue : input.areaValue * ACRE_TO_HECTARE;
  const totalN = input.targetNKgHa * areaHa;
  const totalP2O5 = input.targetP2O5KgHa * areaHa;
  const totalK2O = input.targetK2OKgHa * areaHa;

  const mopKg = Math.round((totalK2O / MOP_K2O_FRACTION) * 10) / 10;

  let sspKg: number | null = null;
  let dapKg: number | null = null;
  let dapNitrogenCreditKg: number | null = null;
  let ureaKg: number;
  const formulasUsed: string[] = [
    `Area (ha) = ${input.areaUnit === 'hectare' ? `${areaHa.toFixed(4)} ha` : `${input.areaValue} acre × ${ACRE_TO_HECTARE} = ${areaHa.toFixed(4)} ha`}`,
    `MOP (60% K₂O) = (${totalK2O.toFixed(2)} kg K₂O) ÷ 0.60 = ${mopKg} kg`,
  ];

  if (input.phosphorusSource === 'DAP_18_46') {
    dapKg = Math.round((totalP2O5 / DAP_P2O5_FRACTION) * 10) / 10;
    dapNitrogenCreditKg = Math.round(dapKg * DAP_N_FRACTION * 10) / 10;
    const netNNeeded = Math.max(0, totalN - dapNitrogenCreditKg);
    ureaKg = Math.round((netNNeeded / UREA_N_FRACTION) * 10) / 10;
    formulasUsed.push(
      `DAP (18% N, 46% P₂O₅) = (${totalP2O5.toFixed(2)} kg P₂O₅) ÷ 0.46 = ${dapKg} kg`,
      `DAP N credit = ${dapKg} kg × 0.18 = ${dapNitrogenCreditKg} kg N`,
      `Urea (46% N) = max(0, ${totalN.toFixed(2)} − ${dapNitrogenCreditKg}) ÷ 0.46 = ${ureaKg} kg`
    );
  } else {
    sspKg = Math.round((totalP2O5 / SSP_P2O5_FRACTION) * 10) / 10;
    ureaKg = Math.round((totalN / UREA_N_FRACTION) * 10) / 10;
    formulasUsed.push(
      `SSP (16% P₂O₅) = (${totalP2O5.toFixed(2)} kg P₂O₅) ÷ 0.16 = ${sspKg} kg`,
      `Urea (46% N) = (${totalN.toFixed(2)} kg N) ÷ 0.46 = ${ureaKg} kg`
    );
  }

  return {
    status: 'COMPUTED',
    areaHectares: Math.round(areaHa * 1000) / 1000,
    ureaKg,
    sspKg,
    dapKg,
    mopKg,
    dapNitrogenCreditKg,
    assumptions: [
      'Urea = 46% N by weight',
      'MOP = 60% K₂O by weight',
      input.phosphorusSource === 'DAP_18_46'
        ? 'DAP = 18% N + 46% P₂O₅ by weight (DAP nitrogen deducted from Urea requirement)'
        : 'SSP = 16% P₂O₅ by weight (single phosphorus carrier)',
    ],
    formulasUsed,
    disclaimer,
  };
}

export function evaluateRootZoneSoilWetness(
  marketId: string | null | undefined,
  history: WeatherHistoryResponse | null
): RootZoneWetnessSummary {
  const cleanId = (marketId || '').trim() || null;
  if (!cleanId || !NASA_POWER_VERIFIED_ANCHOR_IDS.has(cleanId) || !history || history.daily_series.length === 0) {
    return {
      status: 'UNAVAILABLE',
      marketId: cleanId,
      marketName: history?.market_name ?? null,
      latestDate: null,
      latestWetness: null,
      meanWetness: null,
      validDaysCount: 0,
      sourceLabel: NASA_POWER_SOURCE_DESCRIPTION,
      disclosure:
        'Root-zone soil wetness (GWETROOT) exists ONLY for the 7 verified NASA POWER market anchors and represents gridded satellite/model data, not a field soil probe.',
    };
  }

  const validPoints: Array<{ date: string; val: number }> = history.daily_series
    .filter((pt: WeatherHistoryPoint) => typeof pt.root_wetness === 'number' && Number.isFinite(pt.root_wetness))
    .map((pt) => ({ date: pt.date, val: pt.root_wetness as number }));

  if (validPoints.length === 0) {
    return {
      status: 'UNAVAILABLE',
      marketId: cleanId,
      marketName: history.market_name ?? null,
      latestDate: null,
      latestWetness: null,
      meanWetness: null,
      validDaysCount: 0,
      sourceLabel: NASA_POWER_SOURCE_DESCRIPTION,
      disclosure: 'No valid GWETROOT entries in returned series.',
    };
  }

  const latest = validPoints[validPoints.length - 1];
  const meanVal = validPoints.reduce((acc, p) => acc + p.val, 0) / validPoints.length;

  return {
    status: 'AVAILABLE',
    marketId: cleanId,
    marketName: history.market_name ?? cleanId,
    latestDate: latest.date,
    latestWetness: Math.round(latest.val * 100) / 100,
    meanWetness: Math.round(meanVal * 100) / 100,
    validDaysCount: validPoints.length,
    sourceLabel: NASA_POWER_SOURCE_DESCRIPTION,
    disclosure:
      'Derived from NASA POWER GWETROOT gridded satellite/model index (0–1 scale); NOT a direct soil moisture probe measurement.',
  };
}

export const IPM_REFERENCE_LIBRARY: readonly EducationalIpmGuideItem[] = [
  {
    id: 'ipm-rice',
    cropGroup: 'Cereals · Paddy Rice',
    focusPestOrDisease: 'Blast, Bacterial Leaf Blight & Stem Borer',
    culturalPractices: [
      'Avoid excess nitrogen top-dressing during active tillering when leaf wetness is prolonged.',
      'Maintain alternate wetting and drying where irrigation drainage permits.',
      'Inspect bund weeds that shelter stem borer moths and hoppers.',
    ],
    scoutingTrigger: 'Scout 20 hills diagonally across plot weekly before any intervention.',
    disclaimer: 'Educational IPM reference only — verify CIBRC label and local KVK advisories.',
  },
  {
    id: 'ipm-wheat',
    cropGroup: 'Cereals · Wheat',
    focusPestOrDisease: 'Yellow / Brown Rust & Aphids',
    culturalPractices: [
      'Prefer locally notified rust-tolerant varieties from state agricultural universities.',
      'Eliminate volunteer wheat or alternate grass hosts prior to sowing.',
      'Monitor crop borders first for aphid colonies at ear-emergence stage.',
    ],
    scoutingTrigger: 'Check lower/flag leaves weekly during cool, humid winter spells.',
    disclaimer: 'Educational IPM reference only — verify CIBRC label and local KVK advisories.',
  },
  {
    id: 'ipm-turmeric',
    cropGroup: 'Spices · Turmeric',
    focusPestOrDisease: 'Rhizome Rot & Leaf Blotch',
    culturalPractices: [
      'Use raised beds with clear surface drainage channels to prevent monsoon waterlogging.',
      'Select disease-free seed rhizomes before sowing.',
      'Remove heavily infected older leaf trash cleanly outside the bed perimeter.',
    ],
    scoutingTrigger: 'Inspect bed drainage after heavy rainfall events and check basal pseudo-stems.',
    disclaimer: 'Educational IPM reference only — verify CIBRC label and local KVK advisories.',
  },
  {
    id: 'ipm-produce',
    cropGroup: 'Vegetables · Onion & Tomato',
    focusPestOrDisease: 'Thrips, Purple Blotch & Early Blight',
    culturalPractices: [
      'Practice 2–3 year crop rotation away from solanaceous or allium hosts.',
      'Install yellow/blue sticky monitoring traps purely to track vector pressure.',
      'Prefer morning furrow/drip irrigation over evening overhead sprinkling.',
    ],
    scoutingTrigger: 'Examine leaf axils and older lower foliage twice weekly.',
    disclaimer: 'Educational IPM reference only — verify CIBRC label and local KVK advisories.',
  },
  {
    id: 'ipm-pulses-fiber',
    cropGroup: 'Pulses & Cotton · Soybean, Chana & Cotton',
    focusPestOrDisease: 'Pod Borer / Bollworm & Whitefly',
    culturalPractices: [
      'Deploy pheromone traps for pest flight monitoring before making management decisions.',
      'Install bird perches across the field to encourage natural insect predators.',
      'Clear crop residues promptly after harvest.',
    ],
    scoutingTrigger: 'Record trap counts and egg/larval incidence across 20 random plants.',
    disclaimer: 'Educational IPM reference only — verify CIBRC label and local KVK advisories.',
  },
];

export function filterIpmGuides(query: string): EducationalIpmGuideItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return [...IPM_REFERENCE_LIBRARY];
  return IPM_REFERENCE_LIBRARY.filter(
    (item) =>
      item.cropGroup.toLowerCase().includes(q) ||
      item.focusPestOrDisease.toLowerCase().includes(q) ||
      item.culturalPractices.some((p) => p.toLowerCase().includes(q))
  );
}

export function getCropSoilUnavailableDisclosures(): UnavailableCapabilityDisclosure[] {
  return [
    {
      id: 'no-soil-sensors',
      capability: 'Direct In-Soil Moisture & NPK Probes',
      status: 'UNAVAILABLE',
      explanation: 'No field telemetry hardware or soil-sensor IoT stream is connected to this platform.',
    },
    {
      id: 'no-shc-db',
      capability: 'Village / Survey-Number Soil Lab Lookup Database',
      status: 'UNAVAILABLE',
      explanation: 'Neither agropulse_market.db nor agropulse_app.db stores soil laboratory records; Soil Health Card checks rely on user-entered lab results.',
    },
    {
      id: 'no-ndvi',
      capability: 'Satellite NDVI & Individual Field Parcel Boundaries',
      status: 'UNAVAILABLE',
      explanation: 'Platform stores state/district LGD admin polygons in Global Explorer, not farm parcel GeoJSON polygons or Sentinel/Landsat NDVI time series.',
    },
    {
      id: 'heuristic-cv',
      capability: 'Computer-Vision Plant Pathology Model',
      status: 'HEURISTIC_ONLY',
      explanation: 'Leaf scanner uses POST /api/ai/detect-disease (filename keyword & SHA-256 byte-hash heuristic simulation; not a trained pathology CV model).',
    },
    {
      id: 'no-soil-ml',
      capability: 'Farm-Specific Soil-Suitability ML Model',
      status: 'UNAVAILABLE',
      explanation: 'No trained agronomical yield/soil suitability ML model exists; nutrient math uses transparent deterministic carrier formulas only.',
    },
  ];
}
