export type CoverageStageKey =
  | 'REGISTRY_ONLY'
  | 'SOURCE_DISCOVERED'
  | 'DATASET_DOWNLOADED'
  | 'DATASET_IMPORTED'
  | 'GEOMETRY_VALIDATED'
  | 'ADMIN_HIERARCHY_VALIDATED'
  | 'SETTLEMENTS_IMPORTED'
  | 'SPATIALLY_LINKED';

export interface WorldCountryItem {
  country_iso2: string;
  country_iso3: string | null;
  numeric_code: string | null;
  official_name: string;
  common_name: string;
  alt_names: string[];
  sovereignty_class: string;
  parent_country_iso2: string | null;
  continent: string | null;
  capital: string | null;
  currency_code: string | null;
  geoname_id: string | null;
  source_id: string;
  verification_status: string;
}

export interface CountryCoverageStageItem {
  country_iso2: string;
  official_name: string;
  sovereignty_class: string;
  highest_stage: CoverageStageKey | string;
  adm0_polygons: number;
  adm1_polygons: number;
  adm2_polygons: number;
  admin_units_count: number;
  settlement_units_count: number;
  spatial_links_count: number;
  updated_at: string;
  stages: Record<CoverageStageKey, boolean>;
}

export interface AdminLevelDef {
  country_iso2: string;
  level_order: number;
  level_code: string;
  level_label: string;
  local_authority_entity: string;
  mandatory: number;
}

export interface AvailableAdminLevel {
  level_order: number;
  level_code: string;
  unit_count: number;
  with_boundary_count: number;
}

export interface AdminLevelSummaryResponse {
  country_iso2: string;
  defined_schema_levels: AdminLevelDef[];
  available_admin_levels: AvailableAdminLevel[];
  boundary_polygon_counts: Record<string, number>;
}

export interface AdminAreaItem {
  area_id: string;
  country_iso2: string;
  level_order: number;
  level_code: string;
  parent_area_id: string | null;
  official_name: string;
  local_code: string | null;
  census_2001_code: string | null;
  census_2011_code: string | null;
  alt_names: string[];
  local_body_type: string;
  is_active: boolean;
  boundary_version: string;
  source_date: string | null;
  geometry_ref_id: string | null;
  centroid_lat: number | null;
  centroid_lng: number | null;
  source_id: string;
  verification_status: string;
}

export interface AreaRelationshipsResponse {
  area_id: string;
  parent_relationships: Array<{
    relationship_type: string;
    parent_area_id: string;
    parent_name: string;
    parent_level_code: string;
    parent_local_code: string | null;
    verification_status: string;
  }>;
  child_relationships: Array<{
    relationship_type: string;
    child_area_id: string;
    child_name: string;
    child_level_code: string;
    child_local_code: string | null;
    verification_status: string;
  }>;
}

export interface GeoJSONGeometry {
  type: 'Polygon' | 'MultiPolygon';
  coordinates: any;
}

export interface BoundaryItem {
  geom_id: string;
  country_iso2: string;
  adm_level: string;
  area_id: string | null;
  feature_name: string;
  shape_id: string;
  geom_type: string;
  crs: string;
  bbox: [number, number, number, number];
  centroid_lat: number | null;
  centroid_lng: number | null;
  vertex_count: number;
  ring_count: number;
  is_valid: boolean;
  validation_error: string | null;
  geometry_format: string;
  geometry_version: string;
  checksum_sha256: string;
  source_id: string;
  geometry?: GeoJSONGeometry;
}

export interface AgriculturalMarketItem {
  market_id: string;
  country_iso2: string;
  admin_area_id: string | null;
  admin_level_1: string;
  admin_level_2: string;
  market_name: string;
  market_type: string;
  aliases: string[];
  lat: number | null;
  lng: number | null;
  coordinate_granularity: string;
  is_seed: boolean;
  agmarknet_verified: boolean;
  observation_count: number;
  source_id: string;
  verification_status: string;
}

export interface ElectoralConstituencyItem {
  constituency_id: string;
  country_iso2: string;
  state_name: string;
  state_code: string;
  constituency_type: 'parliamentary' | 'assembly' | string;
  official_name: string;
  official_code: string;
  reserved_category: string;
  official_authority: string;
  boundary_version: string;
  effective_dates: string | null;
  source_id: string;
  verification_status: string;
}

export interface SpatialLinkItem {
  rel_id: string;
  source_entity_type: string;
  source_entity_id: string;
  target_entity_type: string;
  target_entity_id: string;
  relationship_type: string;
  method: string;
  confidence: string;
  geometry_verified: boolean;
  source_id: string;
  verification_status: string;
  notes: string;
}

export interface MarketObservationItem {
  id: number;
  arrival_date: string;
  state: string;
  district: string;
  market: string;
  commodity: string;
  variety: string;
  grade: string;
  canonical_crop_id: string | null;
  canonical_market_id: string | null;
  min_price: number;
  max_price: number;
  modal_price: number;
  price_unit: string;
  source_dataset_id: string;
  source_name: string;
  ingested_at: string;
  verification_status: string;
  data_classification: 'LIVE_MARKET_PRICE' | 'HISTORICAL_OBSERVATION';
  is_synthetic: boolean;
}

export interface CanonicalCropItem {
  crop_id: string;
  display_name: string;
  category: string;
  aliases: string[];
  local_names: string[];
  official_agmarknet_names: string[];
  accepted_units: string[];
  price_unit: string;
  season: string;
  mapping_confidence: string;
  mapping_status: string;
  classification: string;
  provenance: string;
  evidence_note: string;
}

export interface PaginatedResponse<T> {
  total: number;
  limit: number;
  offset: number;
  items: T[];
}

