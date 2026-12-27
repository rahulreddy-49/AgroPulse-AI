import api from './service';
import type {
  BuyerOfferItem,
  DispatchNoteItem,
  LogisticsCostEntry,
  LogisticsPlanItem,
  MarketplacePrepOverview,
  OfferDeductionEntry,
  ProduceLotItem,
  WarehousePlanItem,
} from '../types/marketplacePrep';

export async function fetchMarketplacePrepOverview(
  includeArchived = false,
  signal?: AbortSignal
): Promise<MarketplacePrepOverview> {
  const { data } = await api.get<MarketplacePrepOverview>('/marketplace/prep/overview', {
    params: { include_archived: includeArchived },
    signal,
  });
  return data;
}

export async function createProduceLot(
  payload: {
    canonical_crop_id: string;
    variety?: string;
    grade?: string;
    quantity: number;
    quantity_unit: string;
    harvest_date?: string;
    quality_notes?: string;
    canonical_market_id?: string;
    farm_location?: string;
    status?: string;
  },
  signal?: AbortSignal
): Promise<ProduceLotItem> {
  const { data } = await api.post<ProduceLotItem>('/marketplace/prep/lots', payload, { signal });
  return data;
}

export async function updateProduceLot(
  lotId: string,
  payload: Partial<{
    variety: string;
    grade: string;
    quantity: number;
    quantity_unit: string;
    harvest_date: string;
    quality_notes: string;
    canonical_market_id: string;
    farm_location: string;
    status: string;
  }>,
  signal?: AbortSignal
): Promise<ProduceLotItem> {
  const { data } = await api.patch<ProduceLotItem>(`/marketplace/prep/lots/${lotId}`, payload, { signal });
  return data;
}

export async function deleteProduceLot(lotId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/marketplace/prep/lots/${lotId}`, { signal });
}

export async function createDispatchNote(
  payload: {
    lot_id: string;
    source_location: string;
    destination_location: string;
    destination_market_id?: string;
    dispatch_quantity: number;
    quantity_unit: string;
    planned_dispatch_date: string;
    vehicle_details?: string;
    packaging_notes?: string;
    handling_notes?: string;
    status?: string;
  },
  signal?: AbortSignal
): Promise<DispatchNoteItem> {
  const { data } = await api.post<DispatchNoteItem>('/marketplace/prep/dispatches', payload, { signal });
  return data;
}

export async function deleteDispatchNote(dispatchId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/marketplace/prep/dispatches/${dispatchId}`, { signal });
}

export async function createBuyerOffer(
  payload: {
    lot_id: string;
    buyer_reference: string;
    offered_price: number;
    price_unit: string;
    currency: string;
    offered_quantity: number;
    quantity_unit: string;
    offer_date: string;
    valid_until?: string;
    deductions: OfferDeductionEntry[];
    conditions_notes?: string;
    deductions_confirmed: boolean;
    reference_market_id?: string;
  },
  signal?: AbortSignal
): Promise<BuyerOfferItem> {
  const { data } = await api.post<BuyerOfferItem>('/marketplace/prep/offers', payload, { signal });
  return data;
}

export async function deleteBuyerOffer(offerId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/marketplace/prep/offers/${offerId}`, { signal });
}

export async function createLogisticsPlan(
  payload: {
    lot_id: string;
    title: string;
    currency: string;
    costs: LogisticsCostEntry[];
    costs_complete: boolean;
    notes?: string;
  },
  signal?: AbortSignal
): Promise<LogisticsPlanItem> {
  const { data } = await api.post<LogisticsPlanItem>('/marketplace/prep/logistics', payload, { signal });
  return data;
}

export async function deleteLogisticsPlan(planId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/marketplace/prep/logistics/${planId}`, { signal });
}

export async function createWarehousePlan(
  payload: {
    lot_id: string;
    warehouse_name: string;
    warehouse_location?: string;
    planned_quantity: number;
    quantity_unit: string;
    duration_days: number;
    storage_conditions?: string;
    estimated_charge?: number | null;
    currency: string;
    charge_basis?: string;
  },
  signal?: AbortSignal
): Promise<WarehousePlanItem> {
  const { data } = await api.post<WarehousePlanItem>('/marketplace/prep/warehouses', payload, { signal });
  return data;
}

export async function deleteWarehousePlan(planId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/marketplace/prep/warehouses/${planId}`, { signal });
}
