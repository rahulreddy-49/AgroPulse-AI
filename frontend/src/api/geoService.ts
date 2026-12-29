import api from './service';
import type {
  AdminAreaItem,
  AdminLevelSummaryResponse,
  AgriculturalMarketItem,
  AreaRelationshipsResponse,
  BoundaryItem,
  CanonicalCropItem,
  CountryCoverageStageItem,
  ElectoralConstituencyItem,
  GeoDistanceComparisonResponse,
  GeoEnrichmentBatch,
  GeoAcquisitionAnalyticsResponse,
  GeoPilotSummary,
  GeoSourceCatalogItem,
  MarketCoverageDashboardResponse,
  MarketIdentityReviewItem,
  MarketObservationItem,
  MarketProvenanceDetailResponse,
  MarketQualityIssueItem,
  P19ReviewOutcome,
  PaginatedResponse,
  ReviewItemContextResponse,
  ReviewResolutionHistoryItem,
  SpatialLinkItem,
  WorldCountryItem,
} from '../types/geoExplorer';

export const fetchGeoHierarchy = async (signal?: AbortSignal) => {
  const { data } = await api.get('/geo/hierarchy', { signal });
  return data;
};

export const fetchGeoCountries = async (
  params: {
    sovereignty_class?: string;
    verification_status?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<PaginatedResponse<WorldCountryItem>> => {
  const { data } = await api.get('/geo/countries', { params, signal });
  return data;
};

export const fetchGeoAdminLevels = async (
  countryIso2: string,
  signal?: AbortSignal
): Promise<AdminLevelSummaryResponse> => {
  const { data } = await api.get('/geo/admin-levels', {
    params: { country_iso2: countryIso2 },
    signal,
  });
  return data;
};

export const fetchGeoAdminUnits = async (
  params: {
    country_iso2?: string;
    level_order?: number;
    level_code?: string;
    parent_area_id?: string;
    boundary_available?: string;
    search?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<AdminAreaItem>> => {
  const { data } = await api.get('/geo/administrative-units', { params, signal });
  return data;
};

export const fetchAreaRelationships = async (
  areaId: string,
  signal?: AbortSignal
): Promise<AreaRelationshipsResponse> => {
  const { data } = await api.get('/geo/area-relationships', {
    params: { area_id: areaId },
    signal,
  });
  return data;
};

export const fetchGeoBoundaries = async (
  params: {
    country_iso2?: string;
    adm_level?: string;
    area_id?: string;
    geom_id?: string;
    search?: string;
    bbox?: string;
    valid_only?: boolean;
    include_geometry?: boolean;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<BoundaryItem> & { include_geometry: boolean }> => {
  const { data } = await api.get('/geo/boundaries', { params, signal });
  return data;
};

export const fetchGeoCoverageStages = async (
  params: {
    highest_stage?: string;
    country_iso2?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<
  PaginatedResponse<CountryCoverageStageItem> & {
    stage_distribution: Record<string, number>;
  }
> => {
  const { data } = await api.get('/geo/coverage-stages', { params, signal });
  return data;
};

export const fetchGeoElectoral = async (
  params: {
    country_iso2?: string;
    state_name?: string;
    constituency_type?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<ElectoralConstituencyItem>> => {
  const { data } = await api.get('/geo/electoral', { params, signal });
  return data;
};

export const fetchGeoMarkets = async (
  params: {
    country_iso2?: string;
    admin_level_1?: string;
    admin_level_2?: string;
    admin_area_id?: string;
    crop_id?: string;
    has_coordinates?: string;
    verification_status?: string;
    search?: string;
    bbox?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<AgriculturalMarketItem>> => {
  const { data } = await api.get('/geo/markets', { params, signal });
  return data;
};

export const fetchGeoSpatialLinks = async (
  params: {
    source_entity_type?: string;
    source_entity_id?: string;
    target_entity_type?: string;
    relationship_type?: string;
    geometry_verified?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<SpatialLinkItem>> => {
  const { data } = await api.get('/geo/spatial-links', { params, signal });
  return data;
};

export const fetchGeoCropCoverage = async (
  params: {
    country_iso2?: string;
    admin_level_1?: string;
    crop_id?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
) => {
  const { data } = await api.get('/geo/coverage', { params, signal });
  return data;
};

export const fetchCanonicalCrops = async (
  params: {
    category?: string;
    mapping_status?: string;
    classification?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<PaginatedResponse<CanonicalCropItem> & { summary: Record<string, any> }> => {
  const { data } = await api.get('/crops/registry', { params, signal });
  return data;
};

export const fetchCropDiscovery = async (signal?: AbortSignal) => {
  const { data } = await api.get('/crops/discovery', { signal });
  return data;
};

export const fetchUniversalCropCoverage = async (signal?: AbortSignal) => {
  const { data } = await api.get('/market/universal-coverage', { signal });
  return data;
};

export const fetchVerifiedObservations = async (
  params: {
    crop_id?: string;
    state?: string;
    district?: string;
    market?: string;
    canonical_market_id?: string;
    date_from?: string;
    date_to?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal
): Promise<PaginatedResponse<MarketObservationItem>> => {
  const { data } = await api.get('/market/observations', { params, signal });
  return data;
};

export interface WeatherDailyItem {
  id: number;
  source_id: string;
  market_id: string;
  market_name?: string | null;
  country_iso2?: string | null;
  admin_level_1?: string | null;
  admin_level_2?: string | null;
  latitude: number;
  longitude: number;
  observation_date: string;
  parameter_name: string;
  value: number;
  unit: string;
  coordinate_provenance: string;
  measurement_type: string;
  data_representation: string;
  observation_method: string;
  is_direct_station_measurement: boolean;
}

export interface WeatherDailyResponse extends PaginatedResponse<WeatherDailyItem> {
  provenance?: {
    source_id: string;
    measurement_type: string;
    data_representation: string;
    observation_method: string;
    is_direct_station_measurement: boolean;
    coordinate_note: string;
  };
}

export const fetchExternalWeatherDaily = async (
  params: {
    market_id?: string;
    parameter_name?: string;
    date_from?: string;
    date_to?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<WeatherDailyResponse> => {
  const { data } = await api.get('/external/weather/daily', { params, signal });
  return data;
};

// ---------------------------------------------------------------------------
// P1.6 Verified Market Geospatial Intelligence & Controlled Enrichment
// ---------------------------------------------------------------------------

export const fetchMarketCoverageDashboard = async (
  signal?: AbortSignal
): Promise<MarketCoverageDashboardResponse> => {
  const { data } = await api.get('/geo/markets/coverage', { signal });
  return data;
};

export const fetchVerifiedGeoMarkets = async (
  params: {
    country_iso2?: string;
    admin_level_1?: string;
    admin_level_2?: string;
    crop_id?: string;
    coord_status?: string;
    verified_only?: boolean;
    include_centroid_references?: boolean;
    search?: string;
    bbox?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<PaginatedResponse<AgriculturalMarketItem> & { verified_point_total: number; verified_only: boolean }> => {
  const { data } = await api.get('/geo/markets/verified', { params, signal });
  return data;
};

export const fetchGeoMarketProvenance = async (
  marketId: string,
  signal?: AbortSignal
): Promise<MarketProvenanceDetailResponse> => {
  const { data } = await api.get(`/geo/markets/${encodeURIComponent(marketId)}/provenance`, { signal });
  return data;
};

export const fetchGeoQualityIssues = async (
  params: {
    issue_type?: string;
    state?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<PaginatedResponse<MarketQualityIssueItem> & { counts_by_type: Record<string, number> }> => {
  const { data } = await api.get('/geo/markets/quality-issues', { params, signal });
  return data;
};

export const compareGeoMarketDistance = async (
  originMarketId: string,
  destinationMarketId: string,
  signal?: AbortSignal
): Promise<GeoDistanceComparisonResponse> => {
  const { data } = await api.get('/geo/markets/compare-distance', {
    params: { origin_market_id: originMarketId, destination_market_id: destinationMarketId },
    signal,
  });
  return data;
};

export const fetchGeoEnrichmentBatches = async (
  limit = 25,
  signal?: AbortSignal
): Promise<{ batches: GeoEnrichmentBatch[] }> => {
  const { data } = await api.get('/geo/enrichment/batches', { params: { limit }, signal });
  return data;
};

export const fetchGeoEnrichmentBatch = async (
  batchId: string,
  signal?: AbortSignal
): Promise<GeoEnrichmentBatch> => {
  const { data } = await api.get(`/geo/enrichment/batches/${encodeURIComponent(batchId)}`, { signal });
  return data;
};

export const stageGeoEnrichmentDryRun = async (
  payload: {
    source_name: string;
    source_reference?: string;
    verification_method?: string;
    notes?: string;
    rows: Array<{
      market_id?: string;
      market_name?: string;
      state?: string;
      district?: string;
      country_iso2?: string;
      lat?: number | null;
      lng?: number | null;
      coordinate_granularity?: string;
      proposed_status?: string;
      source_reference?: string;
      confidence_classification?: string;
      notes?: string;
    }>;
  },
  signal?: AbortSignal
): Promise<GeoEnrichmentBatch> => {
  const { data } = await api.post('/geo/enrichment/dry-run', payload, { signal });
  return data;
};

export const approveGeoEnrichmentBatch = async (
  batchId: string,
  notes = '',
  signal?: AbortSignal
): Promise<GeoEnrichmentBatch> => {
  const { data } = await api.post(`/geo/enrichment/batches/${encodeURIComponent(batchId)}/approve`, { notes }, { signal });
  return data;
};

export const rollbackGeoEnrichmentBatch = async (
  batchId: string,
  notes = '',
  signal?: AbortSignal
): Promise<GeoEnrichmentBatch> => {
  const { data } = await api.post(`/geo/enrichment/batches/${encodeURIComponent(batchId)}/rollback`, { notes }, { signal });
  return data;
};

// ---------------------------------------------------------------------------
// P1.7 Source Catalog, Identity Review Queue, Pilot Runner & Analytics
// ---------------------------------------------------------------------------

export const fetchGeoSourceCatalog = async (
  signal?: AbortSignal
): Promise<{ sources: GeoSourceCatalogItem[] }> => {
  const { data } = await api.get('/geo/sources/catalog', { signal });
  return data;
};

export const fetchGeoAcquisitionAnalytics = async (
  signal?: AbortSignal
): Promise<GeoAcquisitionAnalyticsResponse> => {
  const { data } = await api.get('/geo/markets/analytics', { signal });
  return data;
};

export const fetchIdentityReviewQueue = async (
  params: {
    resolution_status?: string;
    match_classification?: string;
    pilot_state?: string;
    pilot_district?: string;
    search?: string;
    rejection_category?: string;
    assigned_to_user_id?: string;
    priority_tier?: string;
    sort_by?: 'created_desc' | 'age_asc' | 'state_asc' | 'priority_desc' | 'candidates_desc' | string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<
  PaginatedResponse<MarketIdentityReviewItem> & {
    available_states?: string[];
    counts_by_classification: Record<string, number>;
    counts_by_resolution: Record<string, number>;
  }
> => {
  const { data } = await api.get('/geo/reconciliation/review-queue', { params, signal });
  return data;
};

export const fetchIdentityReviewContext = async (
  reviewId: string,
  signal?: AbortSignal
): Promise<ReviewItemContextResponse> => {
  const { data } = await api.get(
    `/geo/reconciliation/review-queue/${encodeURIComponent(reviewId)}/context`,
    { signal }
  );
  return data;
};

export const assignIdentityReviewItem = async (
  reviewId: string,
  payload: {
    assigned_to_user_id?: string | null;
    priority_tier?: 'HIGH' | 'NORMAL' | 'LOW';
    expected_version?: number;
  },
  signal?: AbortSignal
): Promise<MarketIdentityReviewItem> => {
  const { data } = await api.post(
    `/geo/reconciliation/review-queue/${encodeURIComponent(reviewId)}/assign`,
    payload,
    { signal }
  );
  return data;
};

export const resolveIdentityReviewItem = async (
  reviewId: string,
  payload: {
    resolution_status: P19ReviewOutcome;
    matched_market_id?: string;
    duplicate_market_ids?: string[];
    notes: string;
    evidence_refs?: string[];
    apply_coordinates?: boolean;
    expected_version?: number;
    idempotency_key?: string;
  },
  signal?: AbortSignal
): Promise<MarketIdentityReviewItem> => {
  const { data } = await api.post(
    `/geo/reconciliation/review-queue/${encodeURIComponent(reviewId)}/resolve`,
    payload,
    { signal }
  );
  return data;
};

export const rollbackIdentityReviewItem = async (
  reviewId: string,
  payload: {
    notes: string;
    expected_version?: number;
  },
  signal?: AbortSignal
): Promise<MarketIdentityReviewItem> => {
  const { data } = await api.post(
    `/geo/reconciliation/review-queue/${encodeURIComponent(reviewId)}/rollback`,
    payload,
    { signal }
  );
  return data;
};

export const fetchIdentityReviewHistory = async (
  params: {
    review_id?: string;
    actor_user_id?: string;
    action_type?: 'RESOLVE' | 'ROLLBACK' | string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<PaginatedResponse<ReviewResolutionHistoryItem>> => {
  const { data } = await api.get('/geo/reconciliation/review-history', { params, signal });
  return data;
};

export const fetchGeoPilotRuns = async (
  limit = 10,
  signal?: AbortSignal
): Promise<{ pilots: Array<{ id: string; source_id: string; pilot_states: string[]; summary: GeoPilotSummary; created_at: string }> }> => {
  const { data } = await api.get('/geo/acquisition/pilots', { params: { limit }, signal });
  return data;
};

export const runGeoPilotReconciliation = async (
  payload: {
    source_id?: string;
    pilot_states?: string[];
    stage_exact_matches?: boolean;
  } = {},
  signal?: AbortSignal
): Promise<GeoPilotSummary> => {
  const { data } = await api.post('/geo/acquisition/pilot-run', payload, { signal });
  return data;
};

export const stageGeoEnrichmentCsvDryRun = async (
  file: File,
  params: { source_name: string; source_reference?: string; verification_method?: string; notes?: string },
  signal?: AbortSignal
): Promise<GeoEnrichmentBatch> => {
  const form = new FormData();
  form.append('file', file);
  const { data } = await api.post('/geo/enrichment/dry-run-csv', form, {
    params,
    headers: { 'Content-Type': 'multipart/form-data' },
    signal,
  });
  return data;
};

