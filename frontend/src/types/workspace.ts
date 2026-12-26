export interface CanonicalMarketCatalogItem {
  canonical_market_id: string;
  market_name: string;
  state: string;
  district: string;
  country_iso2: string;
  lat: number | null;
  lng: number | null;
  coordinates_verified: boolean;
  coordinate_granularity: string;
  agmarknet_verified: boolean;
  observation_count: number;
}

export interface LatestObservedSnapshot {
  arrival_date: string;
  modal_price: number;
  price_unit: string;
  variety: string;
  grade: string;
  source_name: string;
}

export interface SavedMarketItem {
  id: string;
  canonical_market_id: string;
  market: CanonicalMarketCatalogItem;
  followed_crop_id: string;
  followed_crop_name: string | null;
  preferred_variety: string;
  preferred_grade: string;
  notes: string;
  display_order: number;
  latest_observed_snapshot: LatestObservedSnapshot | null;
  created_at: string;
  updated_at: string;
}

export interface SavedCropItem {
  id: string;
  canonical_crop_id: string;
  display_name: string;
  category: string;
  season: string;
  preferred_variety: string;
  preferred_grade: string;
  is_default: boolean;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface DashboardWidgetDefinition {
  widget_id: string;
  title: string;
  description: string;
  data_source: string;
  default_visible: boolean;
  default_order: number;
}

export interface DashboardWidgetConfigEntry {
  widget_id: string;
  visible: boolean;
  title: string;
  description: string;
  data_source: string;
}

export interface DashboardLayoutResponse {
  layout_version: number;
  is_customized: boolean;
  widgets: DashboardWidgetConfigEntry[];
  display_prefs: {
    density?: 'standard' | 'compact' | string;
  };
  widget_registry: DashboardWidgetDefinition[];
  updated_at: string | null;
}

export interface RecentActivityItem {
  id: string;
  activity_type: 'VIEW_COMMODITY' | 'OPEN_MARKET_COMPARISON' | 'OPEN_MARKET_DETAIL' | 'OPEN_ECONOMICS_SCENARIO' | string;
  resource_type: 'crop' | 'market_comparison' | 'market' | 'farm_economics_scenario' | string;
  resource_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ScenarioShortcutItem {
  id: string;
  title: string;
  crop_id: string;
  market_id: string;
  calculation_status: string | null;
  net_estimated_return: number | null;
  currency: string;
  updated_at: string;
}

export interface WorkspacePreferencesData {
  user_id: string;
  theme: string;
  preferred_language: string;
  default_country_iso2: string;
  default_state: string;
  default_district: string;
  default_market_id: string;
  dashboard_layout: string;
  updated_at?: string | null;
}

export interface WorkspaceOverviewResponse {
  preferences: WorkspacePreferencesData;
  saved_markets: SavedMarketItem[];
  saved_crops: SavedCropItem[];
  dashboard_layout: DashboardLayoutResponse;
  recent_activity: RecentActivityItem[];
  recent_scenarios: ScenarioShortcutItem[];
  policy: {
    max_saved_markets: number;
    max_saved_crops: number;
    max_recent_activity: number;
    max_dashboard_widgets: number;
  };
}
