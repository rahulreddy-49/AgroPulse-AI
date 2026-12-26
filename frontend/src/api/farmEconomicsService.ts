import api from './service';
import type {
  CostLineItemInput,
  CrossMandiEconomicsPreviewResponse,
  FarmEconomicsEvaluation,
  FarmEconomicsScenarioInput,
  SavedEconomicsScenario,
  ScenarioComparisonResponse,
} from '../types/farmEconomics';

export const CULTIVATION_CATEGORIES: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'land_preparation', label: 'Land Preparation' },
  { value: 'seeds', label: 'Seeds' },
  { value: 'nursery_transplantation', label: 'Nursery & Transplantation' },
  { value: 'fertilizers', label: 'Fertilizers' },
  { value: 'pesticides_protection', label: 'Pesticides & Crop Protection' },
  { value: 'irrigation_water', label: 'Irrigation & Water' },
  { value: 'electricity_fuel', label: 'Electricity / Fuel' },
  { value: 'labour', label: 'Labour' },
  { value: 'machinery_rental', label: 'Machinery Rental & Operation' },
  { value: 'harvesting', label: 'Harvesting' },
  { value: 'packaging', label: 'Packaging' },
  { value: 'other', label: 'Other Cultivation Expense' },
];

export const SELLING_CATEGORIES: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'transportation', label: 'Transportation' },
  { value: 'loading', label: 'Loading' },
  { value: 'unloading', label: 'Unloading' },
  { value: 'market_commission', label: 'Market Commission' },
  { value: 'handling', label: 'Handling' },
  { value: 'packaging', label: 'Selling Packaging' },
  { value: 'storage', label: 'Storage' },
  { value: 'weighing_other', label: 'Weighing & Mandi Charges' },
  { value: 'other', label: 'Other Selling Expense' },
];

export function createBlankScenario(cropId = 'wheat', cropName = 'Wheat'): FarmEconomicsScenarioInput {
  return {
    title: 'New Farm Scenario',
    notes: '',
    currency: 'INR',
    farm_details: {
      country: 'India',
      state: '',
      district: '',
      village: '',
      farm_area: 1,
      area_unit: 'acre',
      crop_id: cropId,
      crop_name: cropName,
      variety: null,
      cultivation_season: 'Kharif',
      cultivation_method: null,
    },
    cultivation_costs: [],
    yield_production: {
      expected_yield: null,
      yield_unit: 'quintal/acre',
      harvested_quantity: null,
      quantity_unit: 'quintal',
      loss_percentage: 0,
      is_actual_harvest: false,
    },
    selling_expenses: [],
    revenue_assumptions: {
      expected_selling_price: null,
      price_unit: 'INR/quintal',
      currency: 'INR',
      selected_market_id: null,
      selected_market_name: null,
      source_observation_date: null,
      price_source_classification: 'USER_INPUT',
      quantity_expected_to_sell: null,
      sell_quantity_unit: 'quintal',
    },
    include_non_cash_in_total_cost: true,
  };
}

/**
 * Pure transparent client preview mirroring backend calculation rules so unauthenticated visitors
 * or offline edits receive immediate honest arithmetic feedback without inventing unentered costs.
 */
const HECTARE_TO_ACRE = 10000 / 4046.8564224;
const MASS_TO_QTL: Record<string, number> = {
  quintal: 1,
  kg: 0.01,
  tonne: 10,
};

function areaToAcres(area: number, unit: 'acre' | 'hectare'): number {
  return unit === 'hectare' ? area * HECTARE_TO_ACRE : area;
}

function yieldUnitParts(yieldUnit: string): { mass: string; area: 'acre' | 'hectare' } {
  const [mRaw, aRaw] = yieldUnit.split('/');
  const mass = (mRaw || 'quintal').trim().toLowerCase();
  const area = (aRaw || 'acre').trim().toLowerCase().startsWith('ha') || aRaw?.trim().toLowerCase() === 'hectare'
    ? 'hectare'
    : 'acre';
  return { mass: MASS_TO_QTL[mass] ? mass : 'quintal', area };
}

function aggregateItems(items: CostLineItemInput[]): {
  cash: number;
  nonCash: number;
  byCategory: Record<string, number>;
  count: number;
} {
  let cash = 0;
  let nonCash = 0;
  let count = 0;
  const byCategory: Record<string, number> = {};
  for (const it of items) {
    if (!it.applicable) continue;
    const amt = Number.isFinite(it.total_cost) && it.total_cost >= 0 ? it.total_cost : 0;
    count += 1;
    byCategory[it.category] = Math.round(((byCategory[it.category] ?? 0) + amt) * 100) / 100;
    if (it.expense_type === 'non_cash') nonCash += amt;
    else cash += amt;
  }
  return {
    cash: Math.round(cash * 100) / 100,
    nonCash: Math.round(nonCash * 100) / 100,
    byCategory,
    count,
  };
}

export function validateScenarioInputs(scenario: FarmEconomicsScenarioInput): string | null {
  if (!scenario.title.trim()) return 'Scenario title is required.';
  if (!Number.isFinite(scenario.farm_details.farm_area) || scenario.farm_details.farm_area <= 0) {
    return 'Farm area must be greater than zero.';
  }
  if (!scenario.farm_details.crop_id.trim()) return 'Crop selection is required.';
  for (const c of [...scenario.cultivation_costs, ...scenario.selling_expenses]) {
    if (!Number.isFinite(c.total_cost) || c.total_cost < 0) {
      return `Cost amount for "${c.category}" cannot be negative.`;
    }
    if (c.currency !== scenario.currency) {
      return `Currency mismatch on "${c.category}" (${c.currency} vs ${scenario.currency}).`;
    }
  }
  if (scenario.revenue_assumptions.currency !== scenario.currency) {
    return `Revenue currency (${scenario.revenue_assumptions.currency}) must match scenario currency (${scenario.currency}).`;
  }
  return null;
}

export function computeScenarioPreview(scenario: FarmEconomicsScenarioInput): FarmEconomicsEvaluation {
  const areaAcres = Math.round(areaToAcres(scenario.farm_details.farm_area, scenario.farm_details.area_unit) * 1e6) / 1e6;
  const cult = aggregateItems(scenario.cultivation_costs);
  const sell = aggregateItems(scenario.selling_expenses);

  let grossHarvestQtl: number | null = null;
  if (scenario.yield_production.harvested_quantity != null && scenario.yield_production.harvested_quantity >= 0) {
    grossHarvestQtl =
      scenario.yield_production.harvested_quantity * (MASS_TO_QTL[scenario.yield_production.quantity_unit] ?? 1);
  } else if (scenario.yield_production.expected_yield != null && scenario.yield_production.expected_yield >= 0) {
    const parts = yieldUnitParts(scenario.yield_production.yield_unit);
    const areaInYieldUnit = parts.area === 'hectare' ? areaAcres / HECTARE_TO_ACRE : areaAcres;
    grossHarvestQtl = areaInYieldUnit * scenario.yield_production.expected_yield * (MASS_TO_QTL[parts.mass] ?? 1);
  }

  const lossFactor = Math.max(0, (100 - (scenario.yield_production.loss_percentage || 0)) / 100);
  const netMarketableQtl = grossHarvestQtl != null ? Math.round(grossHarvestQtl * lossFactor * 1e4) / 1e4 : null;

  let sellQtl: number | null = null;
  if (scenario.revenue_assumptions.quantity_expected_to_sell != null && scenario.revenue_assumptions.quantity_expected_to_sell >= 0) {
    sellQtl =
      scenario.revenue_assumptions.quantity_expected_to_sell *
      (MASS_TO_QTL[scenario.revenue_assumptions.sell_quantity_unit] ?? 1);
  } else {
    sellQtl = netMarketableQtl;
  }

  let pricePerQtl: number | null = null;
  if (scenario.revenue_assumptions.expected_selling_price != null && scenario.revenue_assumptions.expected_selling_price >= 0) {
    const [, massPart] = scenario.revenue_assumptions.price_unit.split('/');
    const massKey = (massPart || 'quintal').trim().toLowerCase();
    const qtlPerUnit = MASS_TO_QTL[massKey] ?? 1;
    pricePerQtl = Math.round((scenario.revenue_assumptions.expected_selling_price / qtlPerUnit) * 100) / 100;
  }

  const totalCult = Math.round((cult.cash + (scenario.include_non_cash_in_total_cost ? cult.nonCash : 0)) * 100) / 100;
  const totalSell = Math.round((sell.cash + (scenario.include_non_cash_in_total_cost ? sell.nonCash : 0)) * 100) / 100;
  const totalCost = Math.round((totalCult + totalSell) * 100) / 100;
  const totalCash = Math.round((cult.cash + sell.cash) * 100) / 100;

  const missing: string[] = [];
  if (grossHarvestQtl == null || grossHarvestQtl <= 0) missing.push('harvest_or_yield_quantity');
  if (sellQtl == null || sellQtl <= 0) missing.push('quantity_expected_to_sell');
  if (pricePerQtl == null) missing.push('expected_selling_price');

  const grossRevenue = sellQtl != null && pricePerQtl != null ? Math.round(sellQtl * pricePerQtl * 100) / 100 : null;
  const grossMarginBeforeSelling = grossRevenue != null ? Math.round((grossRevenue - totalCult) * 100) / 100 : null;
  const netReturn = grossRevenue != null ? Math.round((grossRevenue - totalCost) * 100) / 100 : null;
  const netCashReturn = grossRevenue != null ? Math.round((grossRevenue - totalCash) * 100) / 100 : null;
  const costPerQtl = grossHarvestQtl != null && grossHarvestQtl > 0 ? Math.round((totalCost / grossHarvestQtl) * 100) / 100 : null;
  const breakEvenPrice = sellQtl != null && sellQtl > 0 ? Math.round((totalCost / sellQtl) * 100) / 100 : null;
  const netPerAcre = netReturn != null && areaAcres > 0 ? Math.round((netReturn / areaAcres) * 100) / 100 : null;
  const profitMarginPct = netReturn != null && grossRevenue != null && grossRevenue > 0
    ? Math.round((netReturn / grossRevenue) * 10000) / 100
    : null;

  return {
    title: scenario.title,
    currency: scenario.currency,
    accounting_basis: 'before_financing_and_taxes',
    include_non_cash_in_total_cost: scenario.include_non_cash_in_total_cost,
    normalized_units: {
      area_acres: areaAcres,
      original_area: scenario.farm_details.farm_area,
      original_area_unit: scenario.farm_details.area_unit,
      gross_harvest_quintals: grossHarvestQtl,
      net_marketable_quintals: netMarketableQtl,
      quantity_expected_to_sell_quintals: sellQtl,
      expected_price_per_quintal: pricePerQtl,
      canonical_mass_unit: 'quintal',
      canonical_price_unit: `${scenario.currency}/quintal`,
      production_basis: scenario.yield_production.harvested_quantity != null ? 'ESTIMATED_HARVEST_QUANTITY' : 'ESTIMATED_FROM_AREA_YIELD',
      sell_quantity_basis: scenario.revenue_assumptions.quantity_expected_to_sell != null ? 'USER_EXPLICIT_SELL_QUANTITY' : 'DERIVED_AFTER_LOSS',
    },
    cost_breakdown: {
      cultivation_by_category: cult.byCategory,
      selling_by_category: sell.byCategory,
      cultivation_items_count: cult.count,
      selling_items_count: sell.count,
    },
    metrics: {
      calculation_status: missing.length === 0 && grossRevenue != null ? 'COMPLETE' : 'INCOMPLETE',
      missing_inputs: missing,
      total_cultivation_cost: totalCult,
      cultivation_cash_cost: cult.cash,
      cultivation_non_cash_cost: cult.nonCash,
      total_selling_cost: totalSell,
      selling_cash_cost: sell.cash,
      selling_non_cash_cost: sell.nonCash,
      total_cost: totalCost,
      total_cash_cost: totalCash,
      total_non_cash_cost: Math.round((cult.nonCash + sell.nonCash) * 100) / 100,
      gross_revenue: grossRevenue,
      gross_margin_before_selling: grossMarginBeforeSelling,
      net_estimated_return: netReturn,
      net_return_cash_basis: netCashReturn,
      cost_per_quintal: costPerQtl,
      break_even_price_per_quintal: breakEvenPrice,
      net_return_per_acre: netPerAcre,
      profit_margin_pct: profitMarginPct,
    },
    provenance: {
      price_source_classification: scenario.revenue_assumptions.price_source_classification,
      selected_market_id: scenario.revenue_assumptions.selected_market_id,
      selected_market_name: scenario.revenue_assumptions.selected_market_name,
      source_observation_date: scenario.revenue_assumptions.source_observation_date,
      cost_source_classifications: [],
      platform_reference_cost_status: 'UNAVAILABLE_USER_INPUT_REQUIRED',
    },
    sensitivity: {
      disclaimer: 'Client preview only. Run server calculation for full multi-factor sensitivity.',
      selling_price_sensitivity: [-20, -10, 0, 10, 20].map((pct) => {
        const adjP = pricePerQtl != null ? Math.round(pricePerQtl * (1 + pct / 100) * 100) / 100 : null;
        const rev = adjP != null && sellQtl != null ? Math.round(adjP * sellQtl * 100) / 100 : null;
        const net = rev != null ? Math.round((rev - totalCost) * 100) / 100 : null;
        return {
          delta_pct: pct,
          adjusted_price_per_quintal: adjP,
          gross_revenue: rev,
          total_cost: totalCost,
          net_estimated_return: net,
          break_even_price_per_quintal: breakEvenPrice,
          profit_margin_pct: net != null && rev != null && rev > 0 ? Math.round((net / rev) * 10000) / 100 : null,
        };
      }),
      yield_sensitivity: [],
      transportation_cost_sensitivity: [],
      cultivation_cost_sensitivity: [],
    },
    disclaimers: [
      'Illustrative calculation only before financing and taxes.',
      'Only valid if all applicable costs and quantities have been included.',
    ],
    calculated_at: new Date().toISOString(),
  };
}

export async function calculateFarmEconomics(
  scenario: FarmEconomicsScenarioInput,
  signal?: AbortSignal
): Promise<FarmEconomicsEvaluation> {
  const { data } = await api.post<FarmEconomicsEvaluation>('/economics/calculate', scenario, { signal });
  return data;
}

export async function compareFarmScenariosApi(
  scenarios: FarmEconomicsScenarioInput[],
  signal?: AbortSignal
): Promise<ScenarioComparisonResponse> {
  const { data } = await api.post<ScenarioComparisonResponse>(
    '/economics/compare-scenarios',
    { scenarios },
    { signal }
  );
  return data;
}

export async function fetchEconomicsCrossMandiPreview(
  payload: {
    scenario: FarmEconomicsScenarioInput;
    crop?: string;
    variety?: string;
    grade?: string;
    state?: string;
    limit_markets?: number;
    market_transport_overrides_inr?: Record<string, number>;
  },
  signal?: AbortSignal
): Promise<CrossMandiEconomicsPreviewResponse> {
  const { data } = await api.post<CrossMandiEconomicsPreviewResponse>(
    '/economics/cross-mandi-preview',
    payload,
    { signal }
  );
  return data;
}

export async function listSavedEconomicsScenarios(signal?: AbortSignal): Promise<SavedEconomicsScenario[]> {
  const { data } = await api.get<{ scenarios: SavedEconomicsScenario[] }>('/economics/scenarios', { signal });
  return data.scenarios ?? [];
}

export async function createSavedEconomicsScenario(
  scenario: FarmEconomicsScenarioInput,
  signal?: AbortSignal
): Promise<SavedEconomicsScenario> {
  const { data } = await api.post<SavedEconomicsScenario>('/economics/scenarios', scenario, { signal });
  return data;
}

export async function updateSavedEconomicsScenario(
  id: string,
  scenario: FarmEconomicsScenarioInput,
  signal?: AbortSignal
): Promise<SavedEconomicsScenario> {
  const { data } = await api.put<SavedEconomicsScenario>(`/economics/scenarios/${id}`, scenario, { signal });
  return data;
}

export async function duplicateSavedEconomicsScenario(
  id: string,
  title?: string,
  signal?: AbortSignal
): Promise<SavedEconomicsScenario> {
  const { data } = await api.post<SavedEconomicsScenario>(
    `/economics/scenarios/${id}/duplicate`,
    title ? { title } : {},
    { signal }
  );
  return data;
}

export async function deleteSavedEconomicsScenario(id: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/economics/scenarios/${id}`, { signal });
}
