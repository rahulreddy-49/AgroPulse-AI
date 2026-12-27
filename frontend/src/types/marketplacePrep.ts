export type ProduceLotStatus = 'DRAFT' | 'READY' | 'DISPATCHED' | 'ARCHIVED';
export type DispatchNoteStatus = 'DRAFT' | 'READY' | 'DISPATCHED' | 'CANCELLED';
export type BuyerOfferStatus = 'OPEN' | 'ACCEPTED_DRAFT' | 'REJECTED' | 'EXPIRED';
export type WarehousePlanStatus = 'PLANNED' | 'STORED' | 'RELEASED' | 'CANCELLED';

export interface ProduceLotItem {
  id: string;
  canonical_crop_id: string;
  crop_display_name: string;
  variety: string;
  grade: string;
  quantity: number;
  quantity_unit: string;
  normalized_quintals: number;
  harvest_date: string;
  quality_notes: string;
  canonical_market_id: string;
  farm_location: string;
  status: ProduceLotStatus;
  created_at: string;
  updated_at: string;
}

export interface DispatchNoteItem {
  id: string;
  lot_id: string;
  source_location: string;
  destination_location: string;
  destination_market_id: string;
  dispatch_quantity: number;
  quantity_unit: string;
  normalized_quintals: number;
  planned_dispatch_date: string;
  vehicle_details: string;
  packaging_notes: string;
  handling_notes: string;
  status: DispatchNoteStatus;
  document_classification: string;
  disclaimer: string;
  created_at: string;
  updated_at: string;
}

export interface OfferDeductionEntry {
  label: string;
  amount: number;
  currency: string;
}

export interface ObservedBenchmarkRef {
  arrival_date: string;
  modal_price: number;
  price_unit: string;
  variety: string;
  grade: string;
  source_name: string;
}

export interface BuyerOfferItem {
  id: string;
  lot_id: string;
  buyer_reference: string;
  source_classification: string;
  offered_price: number;
  price_unit: string;
  currency: string;
  normalized_price_per_quintal: number;
  offered_quantity: number;
  quantity_unit: string;
  normalized_quintals: number;
  offer_date: string;
  valid_until: string;
  deductions: OfferDeductionEntry[];
  total_deductions: number;
  deductions_confirmed: boolean;
  conditions_notes: string;
  reference_market_id: string;
  observed_market_benchmark: ObservedBenchmarkRef | null;
  price_diff_vs_observed_inr_quintal: number | null;
  gross_offer_value: number;
  applied_logistics_cost: number | null;
  estimated_net_realization: number | null;
  net_realization_status: 'ESTIMATED_USER_INPUTS' | 'WITHHELD_INCOMPLETE_COSTS';
  missing_cost_requirements: string[];
  status: BuyerOfferStatus;
  created_at: string;
  updated_at: string;
}

export interface LogisticsCostEntry {
  category: string;
  description: string;
  amount: number;
  currency: string;
}

export interface LogisticsPlanItem {
  id: string;
  lot_id: string;
  title: string;
  currency: string;
  costs: LogisticsCostEntry[];
  total_logistics_cost: number;
  costs_complete: boolean;
  source_classification: string;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface WarehousePlanItem {
  id: string;
  lot_id: string;
  warehouse_name: string;
  warehouse_location: string;
  planned_quantity: number;
  quantity_unit: string;
  normalized_quintals: number;
  duration_days: number;
  storage_conditions: string;
  estimated_charge: number | null;
  currency: string;
  charge_basis: string;
  status: WarehousePlanStatus;
  directory_provenance: string;
  disclaimer: string;
  created_at: string;
  updated_at: string;
}

export interface MarketplacePrepOverview {
  system_classification: string;
  directory_status: string;
  lots: ProduceLotItem[];
  dispatches: DispatchNoteItem[];
  offers: BuyerOfferItem[];
  logistics_plans: LogisticsPlanItem[];
  warehouse_plans: WarehousePlanItem[];
}
