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

export type CoordVerificationStatus =
  | 'VERIFIED'
  | 'CANDIDATE'
  | 'UNVERIFIED'
  | 'CONFLICTED'
  | 'UNLOCATED';

export interface LatestObservationSnapshot {
  arrival_date: string;
  commodity: string;
  canonical_crop_id: string;
  variety: string;
  grade: string;
  modal_price: number;
  price_unit: string;
  source_name: string;
}

export interface AgriculturalMarketItem {
  market_id: string;
  country_iso2: string;
  admin_area_id: string | null;
  admin_area_level_code?: string;
  admin_level_1: string;
  admin_level_2: string;
  canonical_state_normalized?: string;
  canonical_district_normalized?: string;
  state_spelling_non_canonical?: boolean;
  market_name: string;
  normalized_market_name?: string;
  market_type: string;
  aliases: string[];
  lat: number | null;
  lng: number | null;
  coordinate_granularity: string;
  coord_verification_status?: CoordVerificationStatus;
  coordinates_verified?: boolean;
  has_reference_centroid?: boolean;
  confidence_classification?: string;
  source_name?: string;
  source_reference?: string;
  verification_method?: string;
  verified_at?: string;
  from_verification_overlay?: boolean;
  has_potential_duplicate?: boolean;
  potential_duplicate_siblings?: string[];
  latest_observation?: LatestObservationSnapshot | null;
  is_seed: boolean;
  agmarknet_verified: boolean;
  observation_count: number;
  source_id: string;
  verification_status: string;
}

export interface MarketCoverageDashboardResponse {
  generated_at: string;
  metrics_source: string;
  total_markets: number;
  newly_verified_coordinates_count: number;
  verified_point_count: number;
  verified_point_pct: number;
  verified_india_coverage_pct?: number;
  candidate_count: number;
  unverified_centroid_count: number;
  conflicted_count: number;
  unlocated_count: number;
  any_coordinate_coverage_pct: number;
  granularity_breakdown: Record<string, number>;
  india_agmarknet_coverage: {
    total_markets: number;
    verified_point_count: number;
    verified_india_coverage_pct?: number;
    unverified_centroid_count: number;
    candidate_count: number;
    conflicted_count: number;
    unlocated_count: number;
    markets_with_observations: number;
    total_observations: number;
    latest_observation_date: string;
    unmapped_agmarknet_queue_count: number;
  };
  global_registry_coverage: {
    total_seed_markets: number;
    countries: string[];
    verified_point_count: number;
    unverified_centroid_count: number;
    note: string;
  };
  source_breakdown: Array<{ source_name: string; market_count: number }>;
  freshness: {
    latest_overlay_verification_at: string | null;
    latest_observed_market_date: string;
    baseline_market_db_protected: boolean;
  };
  quality_issues_summary: {
    same_district_duplicate_groups: number;
    state_only_admin_links: number;
    non_canonical_state_spellings: number;
    centroid_only_unverified: number;
    unlocated_coordinates: number;
    conflicted_evidence: number;
  };
  state_breakdown: Array<{
    state: string;
    total_markets: number;
    verified_point_count: number;
    unverified_centroid_count: number;
    candidate_count: number;
    conflicted_count: number;
    unlocated_count: number;
    state_only_admin_links: number;
    potential_duplicates: number;
  }>;
}

export interface MarketQualityIssueItem {
  market_id: string;
  market_name: string;
  country_iso2: string;
  admin_level_1: string;
  admin_level_2: string;
  issue_type: string;
  coord_verification_status: CoordVerificationStatus;
  detail: string;
}

export interface MarketProvenanceDetailResponse {
  market: AgriculturalMarketItem;
  admin_area: {
    area_id: string;
    official_name: string;
    level_code: string;
    level_order: number;
    local_code: string | null;
    verification_status: string;
  } | null;
  recent_observations: Array<{
    arrival_date: string;
    commodity: string;
    canonical_crop_id: string | null;
    variety: string;
    grade: string;
    min_price: number;
    max_price: number;
    modal_price: number;
    price_unit: string;
    source_name: string;
  }>;
  duplicate_candidates: Array<{
    market_id: string;
    market_name: string;
    admin_level_2: string;
    coord_verification_status: CoordVerificationStatus;
  }>;
  geographically_comparable_markets: Array<{
    market_id: string;
    market_name: string;
    admin_level_1: string;
    admin_level_2: string;
    distance_km: number;
    distance_method: string;
    latest_observation: LatestObservationSnapshot | null;
    logistics_cost_inferred: boolean;
  }>;
  distance_eligibility: {
    eligible: boolean;
    reason: string;
    logistics_cost_inferred: boolean;
    travel_time_inferred: boolean;
  };
}

export interface GeoDistanceComparisonResponse {
  origin_market_id: string;
  origin_market_name: string;
  origin_status: CoordVerificationStatus;
  origin_granularity: string;
  destination_market_id: string;
  destination_market_name: string;
  destination_status: CoordVerificationStatus;
  destination_granularity: string;
  eligible: boolean;
  distance_km: number | null;
  distance_method: string;
  reason: string;
  logistics_cost_inferred: boolean;
  travel_time_inferred: boolean;
}

export interface GeoEnrichmentStagedItem {
  id: string;
  batch_id: string;
  row_number: number;
  market_id: string;
  submitted_name: string;
  submitted_state: string;
  submitted_district: string;
  proposed_lat: number | null;
  proposed_lng: number | null;
  proposed_status: CoordVerificationStatus;
  proposed_granularity: string;
  confidence_classification: string;
  stage_disposition: string;
  validation_reason: string;
  created_at: string;
}

export interface GeoEnrichmentBatch {
  id: string;
  actor_user_id: string;
  source_name: string;
  source_reference: string;
  verification_method: string;
  status: 'DRY_RUN' | 'APPROVED' | 'REJECTED' | 'ROLLED_BACK';
  counts: Record<string, number>;
  notes: string;
  created_at: string;
  approved_at: string | null;
  approved_by_user_id: string | null;
  rolled_back_at: string | null;
  rolled_back_by_user_id: string | null;
  items?: GeoEnrichmentStagedItem[];
}

export interface GeoSourceCatalogItem {
  source_id: string;
  source_name: string;
  official_url: string;
  data_owner: string;
  geographic_coverage: string;
  available_fields: string[];
  coordinate_precision: string;
  last_updated_date: string;
  license_name: string;
  commercial_use_allowed: boolean | null;
  attribution_required: boolean;
  update_frequency: string;
  matching_quality_note: string;
  known_limitations: string;
  reliability_tier: string;
  requires_api_key: boolean;
  acquisition_status: string;
  source_publication_date?: string;
  last_acquisition_at?: string | null;
  last_successful_verification_at?: string | null;
  verified_market_count?: number;
  freshness_status?: 'CURRENT' | 'AGING' | 'STALE' | 'UNAVAILABLE' | 'UNKNOWN' | string;
  updated_at: string;
}

export type P19ReviewOutcome =
  | 'PENDING'
  | 'CONFIRMED_DISTINCT'
  | 'CONFIRMED_DUPLICATE'
  | 'NEEDS_MORE_EVIDENCE'
  | 'GEOMETRY_RECHECK'
  | 'SOURCE_CONFLICT'
  | 'UNRESOLVED'
  | 'APPROVED_MATCH'
  | 'APPROVED_CANDIDATE'
  | 'REJECTED'
  | 'DEFERRED';

export interface MarketIdentityReviewItem {
  id: string;
  source_id: string;
  external_record_id: string;
  external_market_name: string;
  external_state: string;
  external_district: string;
  external_lat: number | null;
  external_lng: number | null;
  match_classification:
    | 'EXACT_1TO1'
    | 'CANDIDATE_HIGH'
    | 'AMBIGUOUS_TWIN'
    | 'CONFLICTING_ADMIN'
    | 'GEOMETRY_REJECTED'
    | 'UNMATCHED';
  matched_market_id: string;
  candidate_market_ids: string[];
  duplicate_group_ids?: string[];
  affected_canonical_count?: number;
  rejection_category?: string | null;
  resolution_status: P19ReviewOutcome;
  resolution_note: string;
  resolved_by_user_id: string | null;
  resolved_at: string | null;
  pilot_state: string;
  assigned_to_user_id?: string | null;
  assigned_to_email?: string;
  assigned_to_name?: string;
  assigned_at?: string | null;
  priority_tier?: 'HIGH' | 'NORMAL' | 'LOW';
  version?: number;
  updated_at?: string | null;
  created_at: string;
  applied_batch_id?: string;
  resolution_id?: string;
  operation_id?: string;
  idempotent_replay?: boolean;
}

export interface ReviewResolutionHistoryItem {
  id: string;
  review_id: string;
  op_id: string;
  action_type: 'RESOLVE' | 'ROLLBACK';
  previous_resolution_status: string;
  new_resolution_status: string;
  previous_matched_market_id: string;
  new_matched_market_id: string;
  duplicate_market_ids: string[];
  previous_resolution_note: string;
  new_resolution_note: string;
  evidence_refs: string[];
  applied_batch_id: string;
  actor_user_id: string;
  actor_email?: string;
  actor_name?: string;
  version_before: number;
  version_after: number;
  created_at: string;
  rolled_back_at: string | null;
  rolled_back_by_user_id: string | null;
  rollback_reason: string;
  external_market_name?: string;
  external_state?: string;
  external_district?: string;
}

export interface ReviewContextCandidate extends AgriculturalMarketItem {
  canonical_state: string;
  canonical_district: string;
  normalized_name: string;
  observation_count: number;
  latest_commodity: string | null;
  latest_modal_price: number | null;
  latest_observed_at: string | null;
  distance_to_external_km: number | null;
}

export interface ReviewItemContextResponse {
  review_item: MarketIdentityReviewItem;
  external_source: GeoSourceCatalogItem | Record<string, any>;
  candidates: ReviewContextCandidate[];
  duplicate_investigation: {
    sibling_queue_items: Array<{
      id: string;
      external_record_id: string;
      external_market_name: string;
      external_state: string;
      external_district: string;
      external_lat: number | null;
      external_lng: number | null;
      match_classification: string;
      resolution_status: string;
      matched_market_id: string;
      distance_m: number;
    }>;
    active_duplicate_links: Array<{
      id: string;
      primary_market_id: string;
      duplicate_market_id: string;
      review_id: string;
      resolution_id: string;
      evidence_note: string;
      created_at: string;
      active: number;
    }>;
    nearby_canonical_within_5km: Array<{
      market_id: string;
      market_name: string;
      state: string;
      district: string;
      verification_status: string;
      distance_km: number;
      lat: number;
      lng: number;
    }>;
  };
  geometry_investigation: {
    rejection_category: string | null;
    containment_checks: Array<{
      market_id: string;
      geometry_id: string;
      area_id: string;
      adm_level: string;
      feature_name: string;
      external_point_inside: boolean;
      distance_to_boundary_centroid_km?: number | null;
    }>;
    boundary_geojson: {
      type: 'FeatureCollection';
      features: Array<{
        type: 'Feature';
        properties: Record<string, any>;
        geometry: any;
      }>;
    };
  };
  resolution_history: ReviewResolutionHistoryItem[];
}

export interface GeoPilotSummary {
  pilot_id: string;
  source_id: string;
  states: Array<{
    state: string;
    total_canonical_markets: number;
    external_source_records: number;
    exact_1to1_matches: number;
    ambiguous_twin_holds: number;
    candidate_matches: number;
    geometry_rejected: number;
    unmatched_canonical: number;
  }>;
  totals: {
    canonical_markets: number;
    external_source_records: number;
    exact_1to1_staged: number;
    ambiguous_held_for_review: number;
    geometry_rejected: number;
    unmatched_canonical: number;
  };
  staged_batch_id: string;
  staged_batch_status: string;
  review_items_created: number;
  created_at: string;
}

export interface GeoAcquisitionAnalyticsResponse {
  generated_at: string;
  coverage_summary: MarketCoverageDashboardResponse;
  verification_distribution: Array<{ status: string; count: number }>;
  state_coverage_series: Array<{
    state: string;
    total_markets: number;
    verified_points: number;
    centroid_only: number;
    unlocated: number;
    verified_pct: number;
  }>;
  source_contribution_series: Array<{ source_name: string; market_count: number }>;
  source_freshness_series?: Array<{
    source_id: string;
    source_name: string;
    publication_date: string;
    last_acquisition_at: string | null;
    last_successful_verification_at: string | null;
    verified_market_count: number;
    acquisition_status: string;
    freshness_status: 'CURRENT' | 'AGING' | 'STALE' | 'UNAVAILABLE' | 'UNKNOWN' | string;
  }>;
  review_classification_series: Array<{ classification: string; count: number }>;
  review_resolution_series: Array<{ status: string; count: number }>;
  rejection_breakdown_series?: Array<{
    category: string;
    queue_items: number;
    affected_canonical_markets: number;
  }>;
  enrichment_history_series: Array<{
    batch_id: string;
    created_at: string;
    status: string;
    source_name: string;
    counts: Record<string, number>;
  }>;
  milestone_coverage_progression?: Array<{
    step: string;
    verified_points: number;
    added_points?: number;
    batch_id: string;
  }>;
  recent_batches: GeoEnrichmentBatch[];
  recent_pilot_runs: Array<{ id: string; source_id: string; pilot_states: string[]; summary: GeoPilotSummary; created_at: string }>;
  review_queue_analytics?: {
    total_queue_items: number;
    pending_count: number;
    open_backlog_count: number;
    total_resolutions: number;
    total_rollbacks: number;
    active_duplicate_links: number;
    ageing_buckets: { under_24h: number; days_1_to_7: number; over_7d: number };
    backlog_by_state: Array<{ state: string; count: number }>;
    reviewer_workload: Array<{
      assigned_to_user_id: string;
      email: string;
      full_name: string;
      assigned_count: number;
      pending_count: number;
    }>;
  };
  quality_issues_summary: MarketCoverageDashboardResponse['quality_issues_summary'];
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

