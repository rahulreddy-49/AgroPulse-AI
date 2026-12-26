export type SourceClassification =
  | 'USER_INPUT'
  | 'PLATFORM_OBSERVATION'
  | 'PLATFORM_FORECAST'
  | 'EXTERNAL_REFERENCE'
  | 'ASSUMPTION';

export type ExpenseType = 'cash' | 'non_cash';

export interface CostLineItemInput {
  category: string;
  description: string;
  quantity?: number | null;
  quantity_unit?: string | null;
  unit_cost?: number | null;
  total_cost: number;
  currency: string;
  expense_type: ExpenseType;
  source_classification: SourceClassification;
  applicable: boolean;
}

export interface FarmDetailsInput {
  country: string;
  state: string;
  district: string;
  village: string;
  farm_area: number;
  area_unit: 'acre' | 'hectare';
  crop_id: string;
  crop_name?: string | null;
  variety?: string | null;
  cultivation_season: string;
  cultivation_method?: string | null;
}

export interface YieldProductionInput {
  expected_yield?: number | null;
  yield_unit: string;
  harvested_quantity?: number | null;
  quantity_unit: 'quintal' | 'kg' | 'tonne';
  loss_percentage: number;
  is_actual_harvest: boolean;
}

export interface RevenueAssumptionInput {
  expected_selling_price?: number | null;
  price_unit: string;
  currency: string;
  selected_market_id?: string | null;
  selected_market_name?: string | null;
  source_observation_date?: string | null;
  price_source_classification: SourceClassification;
  quantity_expected_to_sell?: number | null;
  sell_quantity_unit: 'quintal' | 'kg' | 'tonne';
}

export interface FarmEconomicsScenarioInput {
  title: string;
  notes: string;
  currency: string;
  farm_details: FarmDetailsInput;
  cultivation_costs: CostLineItemInput[];
  yield_production: YieldProductionInput;
  selling_expenses: CostLineItemInput[];
  revenue_assumptions: RevenueAssumptionInput;
  include_non_cash_in_total_cost: boolean;
}

export interface FarmEconomicsMetrics {
  calculation_status: 'COMPLETE' | 'INCOMPLETE';
  missing_inputs: string[];
  total_cultivation_cost: number;
  cultivation_cash_cost: number;
  cultivation_non_cash_cost: number;
  total_selling_cost: number;
  selling_cash_cost: number;
  selling_non_cash_cost: number;
  total_cost: number;
  total_cash_cost: number;
  total_non_cash_cost: number;
  gross_revenue: number | null;
  gross_margin_before_selling: number | null;
  net_estimated_return: number | null;
  net_return_cash_basis: number | null;
  cost_per_quintal: number | null;
  break_even_price_per_quintal: number | null;
  net_return_per_acre: number | null;
  profit_margin_pct: number | null;
}

export interface SensitivityPoint {
  delta_pct: number;
  adjusted_price_per_quintal?: number | null;
  adjusted_sell_quintals?: number | null;
  adjusted_transport_cost?: number | null;
  adjusted_cultivation_cost?: number | null;
  gross_revenue: number | null;
  total_cost: number;
  net_estimated_return: number | null;
  break_even_price_per_quintal: number | null;
  profit_margin_pct: number | null;
}

export interface FarmEconomicsEvaluation {
  title: string;
  currency: string;
  accounting_basis: string;
  include_non_cash_in_total_cost: boolean;
  normalized_units: {
    area_acres: number;
    original_area: number;
    original_area_unit: string;
    gross_harvest_quintals: number | null;
    net_marketable_quintals: number | null;
    quantity_expected_to_sell_quintals: number | null;
    expected_price_per_quintal: number | null;
    canonical_mass_unit: string;
    canonical_price_unit: string;
    production_basis: string;
    sell_quantity_basis: string;
  };
  cost_breakdown: {
    cultivation_by_category: Record<string, number>;
    selling_by_category: Record<string, number>;
    cultivation_items_count: number;
    selling_items_count: number;
  };
  metrics: FarmEconomicsMetrics;
  provenance: {
    price_source_classification: SourceClassification;
    selected_market_id?: string | null;
    selected_market_name?: string | null;
    source_observation_date?: string | null;
    cost_source_classifications: string[];
    platform_reference_cost_status: string;
  };
  sensitivity: {
    disclaimer: string;
    selling_price_sensitivity: SensitivityPoint[];
    yield_sensitivity: SensitivityPoint[];
    transportation_cost_sensitivity: SensitivityPoint[];
    cultivation_cost_sensitivity: SensitivityPoint[];
  };
  disclaimers: string[];
  calculated_at: string;
}

export interface ScenarioComparisonSummary {
  index: number;
  title: string;
  crop_id: string;
  selected_market_name?: string | null;
  price_source_classification: SourceClassification;
  source_observation_date?: string | null;
  calculation_status: 'COMPLETE' | 'INCOMPLETE';
  expected_price_per_quintal: number | null;
  quantity_expected_to_sell_quintals: number | null;
  gross_revenue: number | null;
  total_cultivation_cost: number;
  total_selling_cost: number;
  total_cost: number;
  net_estimated_return: number | null;
  break_even_price_per_quintal: number | null;
  cost_per_quintal: number | null;
  net_return_per_acre: number | null;
  profit_margin_pct: number | null;
}

export interface ScenarioComparisonResponse {
  currency: string;
  scenario_count: number;
  scenarios: ScenarioComparisonSummary[];
  deltas_vs_first: Array<{
    index: number;
    title: string;
    gross_revenue_delta_vs_baseline: number | null;
    net_return_delta_vs_baseline: number | null;
  }>;
  disclaimer: string;
}

export interface CrossMandiEconomicsPreviewResponse {
  crop: string;
  base_cultivation_cost: number;
  base_scenario_selling_cost: number;
  quantity_expected_to_sell_quintals: number | null;
  markets: Array<{
    market_key: string;
    market_name: string;
    state: string;
    district: string;
    observed_modal_price_inr_quintal: number | null;
    observation_date: string;
    freshness_status: 'FRESH' | 'RECENT' | 'STALE';
    commodity: string;
    variety?: string | null;
    grade?: string | null;
    location_verified: boolean;
    distance_km: number | null;
    illustrative_gross_revenue_inr: number | null;
    applied_additional_transport_inr: number | null;
    illustrative_net_return_inr: number | null;
    cost_completeness: string;
    missing_cost_note: string | null;
  }>;
  ranking_withheld_for_incomplete_costs: boolean;
  notice: string;
}

export interface SavedEconomicsScenario {
  id: string;
  user_id: string;
  title: string;
  crop_id: string;
  market_id: string;
  scenario: FarmEconomicsScenarioInput;
  evaluation: FarmEconomicsEvaluation;
  created_at: string;
  updated_at: string;
}
