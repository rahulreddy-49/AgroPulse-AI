import api from './service';
import type {
  CanonicalMarketCatalogItem,
  DashboardLayoutResponse,
  RecentActivityItem,
  SavedCropItem,
  SavedMarketItem,
  WorkspaceOverviewResponse,
  WorkspacePreferencesData,
} from '../types/workspace';

export async function fetchWorkspaceOverview(signal?: AbortSignal): Promise<WorkspaceOverviewResponse> {
  const { data } = await api.get<WorkspaceOverviewResponse>('/workspace/overview', { signal });
  return data;
}

export async function updateWorkspacePreferences(
  patch: Partial<Omit<WorkspacePreferencesData, 'user_id' | 'updated_at'>>,
  signal?: AbortSignal
): Promise<WorkspacePreferencesData> {
  const { data } = await api.put<WorkspacePreferencesData>('/workspace/preferences', patch, { signal });
  return data;
}

export async function searchCanonicalMarkets(
  params: { query?: string; state?: string; limit?: number } = {},
  signal?: AbortSignal
): Promise<CanonicalMarketCatalogItem[]> {
  const { data } = await api.get<{ markets: CanonicalMarketCatalogItem[] }>('/workspace/catalog/markets', {
    params,
    signal,
  });
  return data.markets ?? [];
}

export async function addSavedMarket(
  payload: {
    canonical_market_id: string;
    followed_crop_id?: string;
    preferred_variety?: string;
    preferred_grade?: string;
    notes?: string;
  },
  signal?: AbortSignal
): Promise<SavedMarketItem> {
  const { data } = await api.post<SavedMarketItem>('/workspace/markets', payload, { signal });
  return data;
}

export async function reorderSavedMarkets(orderedIds: string[], signal?: AbortSignal): Promise<SavedMarketItem[]> {
  const { data } = await api.post<{ markets: SavedMarketItem[] }>(
    '/workspace/markets/reorder',
    { ordered_ids: orderedIds },
    { signal }
  );
  return data.markets ?? [];
}

export async function deleteSavedMarket(recordId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/workspace/markets/${recordId}`, { signal });
}

export async function addSavedCrop(
  payload: {
    canonical_crop_id: string;
    preferred_variety?: string;
    preferred_grade?: string;
    is_default?: boolean;
  },
  signal?: AbortSignal
): Promise<SavedCropItem> {
  const { data } = await api.post<SavedCropItem>('/workspace/crops', payload, { signal });
  return data;
}

export async function setDefaultSavedCrop(recordId: string, signal?: AbortSignal): Promise<SavedCropItem> {
  const { data } = await api.post<SavedCropItem>(`/workspace/crops/${recordId}/default`, {}, { signal });
  return data;
}

export async function reorderSavedCrops(orderedIds: string[], signal?: AbortSignal): Promise<SavedCropItem[]> {
  const { data } = await api.post<{ crops: SavedCropItem[] }>(
    '/workspace/crops/reorder',
    { ordered_ids: orderedIds },
    { signal }
  );
  return data.crops ?? [];
}

export async function deleteSavedCrop(recordId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/workspace/crops/${recordId}`, { signal });
}

export async function saveDashboardLayout(
  payload: {
    widgets: Array<{ widget_id: string; visible: boolean }>;
    display_prefs?: { density?: string };
  },
  signal?: AbortSignal
): Promise<DashboardLayoutResponse> {
  const { data } = await api.put<DashboardLayoutResponse>('/workspace/dashboard-layout', payload, { signal });
  return data;
}

export async function resetDashboardLayout(signal?: AbortSignal): Promise<DashboardLayoutResponse> {
  const { data } = await api.post<DashboardLayoutResponse>('/workspace/dashboard-layout/reset', {}, { signal });
  return data;
}

export async function trackWorkspaceActivity(
  payload: {
    activity_type: 'VIEW_COMMODITY' | 'OPEN_MARKET_COMPARISON' | 'OPEN_MARKET_DETAIL' | 'OPEN_ECONOMICS_SCENARIO';
    resource_type: 'crop' | 'market_comparison' | 'market' | 'farm_economics_scenario';
    resource_id: string;
    metadata?: Record<string, string | number | boolean | null>;
  },
  signal?: AbortSignal
): Promise<RecentActivityItem | null> {
  try {
    const { data } = await api.post<RecentActivityItem>('/workspace/activity', payload, { signal });
    return data;
  } catch {
    return null;
  }
}

export async function clearWorkspaceActivity(signal?: AbortSignal): Promise<void> {
  await api.delete('/workspace/activity', { signal });
}

export function routeForActivity(item: RecentActivityItem): string {
  if (item.resource_type === 'market_comparison') return '/markets/compare';
  if (item.resource_type === 'farm_economics_scenario') return '/farm-economics';
  if (item.resource_type === 'market') return '/dashboard?tab=market';
  return '/dashboard';
}
