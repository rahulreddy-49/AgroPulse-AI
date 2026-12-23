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
  MarketObservationItem,
  PaginatedResponse,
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

