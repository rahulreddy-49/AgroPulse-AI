import api, { type ModelInfoResult } from './service';

export interface HttpGetLike {
  get: <T = any>(url: string, config?: { signal?: AbortSignal }) => Promise<{ data: T }>;
}

export interface HealthStatusResult {
  status: string;
  app_ready: boolean;
  database_ready: boolean;
  database_error: string | null;
  app_db_ready: boolean | null;
  forecast_service_ready: boolean;
  model_loaded: boolean;
  model_version: string;
  training_source: string;
  r2_score: number | null;
  rate_limiter_scope: string | null;
  external_providers_status: string | null;
}

export interface MarketCoverageSummaryResult {
  earliest_arrival_date: string | null;
  latest_arrival_date: string | null;
  total_observations: number | null;
  distinct_raw_commodities: number | null;
  matched_canonical_crop_ids: number | null;
  distinct_mandis_observed: number | null;
  matched_canonical_mandis: number | null;
  unresolved_mandis_count: number | null;
  quarantined_records: number | null;
  rejected_records: number | null;
  total_ingestion_runs: number | null;
}

export type EndpointLoadStatus = 'loading' | 'ready' | 'unavailable' | 'error';

export interface RuntimeMetadataSnapshot {
  health: {
    status: EndpointLoadStatus;
    data: HealthStatusResult | null;
    error: string | null;
  };
  modelInfo: {
    status: EndpointLoadStatus;
    data: ModelInfoResult | null;
    error: string | null;
  };
  coverage: {
    status: EndpointLoadStatus;
    data: MarketCoverageSummaryResult | null;
    error: string | null;
  };
  lastFetchedAt: string | null;
}

function asNullableNumber(val: unknown): number | null {
  return typeof val === 'number' && Number.isFinite(val) ? val : null;
}

function asNullableString(val: unknown): string | null {
  if (typeof val !== 'string') return null;
  const trimmed = val.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function normalizeHealthResponse(raw: any): HealthStatusResult {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Invalid /health payload');
  }
  const deps = raw.dependencies && typeof raw.dependencies === 'object' ? raw.dependencies : null;
  const rlScope = asNullableString(deps?.rate_limiter?.scope);
  const extStatus = asNullableString(deps?.external_providers?.status);
  return {
    status: asNullableString(raw.status) ?? 'unavailable',
    app_ready: Boolean(raw.app_ready),
    database_ready: Boolean(raw.database_ready),
    database_error: asNullableString(raw.database_error),
    app_db_ready: typeof raw.app_db_ready === 'boolean' ? raw.app_db_ready : null,
    forecast_service_ready: Boolean(raw.forecast_service_ready),
    model_loaded: Boolean(raw.model_loaded),
    model_version: asNullableString(raw.model_version) ?? 'Unavailable',
    training_source: asNullableString(raw.training_source) ?? 'Unavailable',
    r2_score: asNullableNumber(raw.r2_score),
    rate_limiter_scope: rlScope,
    external_providers_status: extStatus,
  };
}

export function normalizeModelInfoResponse(raw: any): ModelInfoResult {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Invalid /model-info payload');
  }
  return {
    version: asNullableString(raw.version) ?? 'Unavailable',
    mae: asNullableNumber(raw.mae) ?? Number.NaN,
    rmse: asNullableNumber(raw.rmse) ?? Number.NaN,
    r2: asNullableNumber(raw.r2) ?? Number.NaN,
    samples: asNullableNumber(raw.samples) ?? 0,
    last_updated: asNullableString(raw.last_updated) ?? '',
    features: Array.isArray(raw.features) ? raw.features.map(String) : [],
    training_source: asNullableString(raw.training_source) ?? 'Unavailable',
    is_synthetic: Boolean(raw.is_synthetic),
    data_classification: raw.data_classification ?? null,
    provenance_status: asNullableString(raw.provenance_status),
    is_verified_real_data: typeof raw.is_verified_real_data === 'boolean' ? raw.is_verified_real_data : undefined,
    source_name: asNullableString(raw.source_name),
    as_of_date: asNullableString(raw.as_of_date),
    model_updated_at: asNullableString(raw.model_updated_at),
    disclaimer: asNullableString(raw.disclaimer),
  };
}

export function normalizeMarketCoverageResponse(raw: any): MarketCoverageSummaryResult {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Invalid /market/coverage payload');
  }
  const cropCov = raw.crop_coverage && typeof raw.crop_coverage === 'object' ? raw.crop_coverage : {};
  const mandiCov = raw.mandi_coverage && typeof raw.mandi_coverage === 'object' ? raw.mandi_coverage : {};
  const auditCounts = raw.audit_counts && typeof raw.audit_counts === 'object' ? raw.audit_counts : {};

  return {
    earliest_arrival_date: asNullableString(raw.earliest_arrival_date),
    latest_arrival_date: asNullableString(raw.latest_arrival_date),
    total_observations: asNullableNumber(raw.total_observations),
    distinct_raw_commodities: asNullableNumber(cropCov.distinct_raw_commodities),
    matched_canonical_crop_ids: asNullableNumber(cropCov.matched_canonical_crop_ids),
    distinct_mandis_observed: asNullableNumber(mandiCov.distinct_mandis_observed),
    matched_canonical_mandis: asNullableNumber(mandiCov.matched_canonical_mandis),
    unresolved_mandis_count: asNullableNumber(mandiCov.unresolved_mandis_count),
    quarantined_records: asNullableNumber(auditCounts.quarantined_records),
    rejected_records: asNullableNumber(auditCounts.rejected_records),
    total_ingestion_runs: asNullableNumber(auditCounts.total_ingestion_runs),
  };
}

export function createInitialRuntimeMetadata(): RuntimeMetadataSnapshot {
  return {
    health: { status: 'loading', data: null, error: null },
    modelInfo: { status: 'loading', data: null, error: null },
    coverage: { status: 'loading', data: null, error: null },
    lastFetchedAt: null,
  };
}

function isCancelled(err: unknown, signal?: AbortSignal): boolean {
  if (signal?.aborted) return true;
  if (!err || typeof err !== 'object') return false;
  const e = err as { name?: string; code?: string; isCanceled?: boolean };
  return Boolean(e.isCanceled || e.name === 'CanceledError' || e.name === 'AbortError' || e.code === 'ERR_CANCELED');
}

export async function fetchRuntimeMetadataSnapshot(
  client: HttpGetLike = api,
  signal?: AbortSignal
): Promise<RuntimeMetadataSnapshot> {
  const [healthRes, modelRes, covRes] = await Promise.allSettled([
    client.get('/health', { signal }),
    client.get('/model-info', { signal }),
    client.get('/market/coverage', { signal }),
  ]);

  const resolveItem = <T,>(
    res: PromiseSettledResult<{ data: any }>,
    parser: (raw: any) => T
  ): { status: EndpointLoadStatus; data: T | null; error: string | null } => {
    if (res.status === 'fulfilled') {
      try {
        return { status: 'ready', data: parser(res.value.data), error: null };
      } catch (err) {
        return {
          status: 'unavailable',
          data: null,
          error: err instanceof Error ? err.message : 'Malformed endpoint response',
        };
      }
    }
    if (isCancelled(res.reason, signal)) {
      return { status: 'loading', data: null, error: null };
    }
    const reason = res.reason as { response?: { status?: number }; message?: string };
    if (reason?.response?.status === 503 || reason?.response?.status === 404) {
      return {
        status: 'unavailable',
        data: null,
        error: `Endpoint unavailable (HTTP ${reason.response.status})`,
      };
    }
    return {
      status: 'error',
      data: null,
      error: reason?.message || 'Unable to reach runtime endpoint',
    };
  };

  return {
    health: resolveItem(healthRes, normalizeHealthResponse),
    modelInfo: resolveItem(modelRes, normalizeModelInfoResponse),
    coverage: resolveItem(covRes, normalizeMarketCoverageResponse),
    lastFetchedAt: new Date().toISOString(),
  };
}
