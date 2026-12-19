import api from './service';
import type {
  ForecastHorizon,
  StatisticalCoverageResponse,
  StatisticalMultiHorizonResponse,
  StatisticalSeriesListResponse,
  StatisticalSeriesSummary,
  VerifiedObservationsResult,
  VerifiedSeriesObservation,
} from '../types/statisticalForecast';

export const SUPPORTED_STATISTICAL_HORIZONS: readonly ForecastHorizon[] = [1, 3, 7] as const;

export type StatisticalApiErrorCode =
  | 'HTTP_ERROR'
  | 'NETWORK_ERROR'
  | 'INVALID_RESPONSE'
  | 'ABORTED'
  | 'INVALID_ARGUMENT';

export interface HttpClientLike {
  get: (url: string, config?: any) => Promise<{ data: any }>;
}

export class StatisticalForecastApiError extends Error {
  readonly status: number | null;
  readonly code: StatisticalApiErrorCode;
  readonly detail: string;
  readonly isCanceled: boolean;

  constructor(options: {
    message: string;
    status: number | null;
    code: StatisticalApiErrorCode;
    detail?: string;
    isCanceled?: boolean;
  }) {
    super(options.message);
    this.name = 'StatisticalForecastApiError';
    this.status = options.status;
    this.code = options.code;
    this.detail = options.detail ?? options.message;
    this.isCanceled = Boolean(options.isCanceled);
  }
}

export function isAbortError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const e = err as { name?: string; code?: string; isCanceled?: boolean };
  return Boolean(e.isCanceled || e.name === 'CanceledError' || e.name === 'AbortError' || e.code === 'ERR_CANCELED');
}

export function normalizeStatisticalApiError(err: unknown): StatisticalForecastApiError {
  if (err instanceof StatisticalForecastApiError) return err;

  if (isAbortError(err)) {
    return new StatisticalForecastApiError({
      message: 'Request canceled because a newer selection was requested.',
      status: null,
      code: 'ABORTED',
      detail: 'Request aborted',
      isCanceled: true,
    });
  }

  const anyErr = err as {
    response?: { status?: number; data?: { detail?: unknown; message?: string } };
    request?: unknown;
    message?: string;
  };

  if (anyErr?.response) {
    const status = typeof anyErr.response.status === 'number' ? anyErr.response.status : 500;
    const rawDetail = anyErr.response.data?.detail ?? anyErr.response.data?.message;
    const detailText =
      typeof rawDetail === 'string'
        ? rawDetail
        : Array.isArray(rawDetail)
          ? rawDetail.map((d: any) => d?.msg || JSON.stringify(d)).join('; ')
          : rawDetail
            ? JSON.stringify(rawDetail)
            : `Backend returned HTTP ${status}.`;
    return new StatisticalForecastApiError({
      message: detailText,
      status,
      code: 'HTTP_ERROR',
      detail: detailText,
    });
  }

  if (anyErr?.request || anyErr?.message) {
    return new StatisticalForecastApiError({
      message: anyErr.message || 'Unable to reach forecasting backend service.',
      status: null,
      code: 'NETWORK_ERROR',
      detail: anyErr.message || 'Network connection failed.',
    });
  }

  return new StatisticalForecastApiError({
    message: 'Unexpected error while loading statistical forecast data.',
    status: null,
    code: 'NETWORK_ERROR',
  });
}

export function validateHorizons(horizons?: readonly number[]): ForecastHorizon[] {
  if (!horizons || horizons.length === 0) return [...SUPPORTED_STATISTICAL_HORIZONS];
  const unique: ForecastHorizon[] = [];
  for (const h of horizons) {
    if (h !== 1 && h !== 3 && h !== 7) {
      throw new StatisticalForecastApiError({
        message: `Unsupported horizon h=${h}; supported horizons are 1, 3, 7.`,
        status: 400,
        code: 'INVALID_ARGUMENT',
      });
    }
    if (!unique.includes(h)) unique.push(h);
  }
  return unique;
}

function assertObject(val: unknown, label: string): Record<string, any> {
  if (!val || typeof val !== 'object' || Array.isArray(val)) {
    throw new StatisticalForecastApiError({
      message: `Invalid ${label} response received from backend.`,
      status: null,
      code: 'INVALID_RESPONSE',
    });
  }
  return val as Record<string, any>;
}

export function validateCoverageResponse(data: unknown): StatisticalCoverageResponse {
  const obj = assertObject(data, 'statistical coverage');
  if (
    typeof obj.total_verified_linked_series !== 'number' ||
    typeof obj.total_verified_linked_observations !== 'number' ||
    !obj.horizon_status_breakdown ||
    typeof obj.horizon_status_breakdown !== 'object' ||
    !obj.source_provenance
  ) {
    throw new StatisticalForecastApiError({
      message: 'Malformed coverage metadata returned by /forecast/statistical/coverage.',
      status: null,
      code: 'INVALID_RESPONSE',
    });
  }
  return obj as StatisticalCoverageResponse;
}

export function validateSeriesListResponse(data: unknown): StatisticalSeriesListResponse {
  const obj = assertObject(data, 'statistical series list');
  if (typeof obj.total !== 'number' || !Array.isArray(obj.items) || !obj.source_provenance) {
    throw new StatisticalForecastApiError({
      message: 'Malformed series list returned by /forecast/statistical/series.',
      status: null,
      code: 'INVALID_RESPONSE',
    });
  }
  return obj as StatisticalSeriesListResponse;
}

export function validateMultiHorizonResponse(data: unknown): StatisticalMultiHorizonResponse {
  const obj = assertObject(data, 'statistical multi-horizon forecast');
  if (
    typeof obj.canonical_crop_id !== 'string' ||
    typeof obj.market_id !== 'string' ||
    !obj.forecasts ||
    typeof obj.forecasts !== 'object' ||
    Array.isArray(obj.forecasts) ||
    !obj.source_provenance
  ) {
    throw new StatisticalForecastApiError({
      message: 'Malformed forecast payload returned by /forecast/statistical/{market_id}/{crop_id}.',
      status: null,
      code: 'INVALID_RESPONSE',
    });
  }
  return obj as StatisticalMultiHorizonResponse;
}

export async function fetchStatisticalCoverage(
  options: { signal?: AbortSignal; client?: HttpClientLike } = {}
): Promise<StatisticalCoverageResponse> {
  const client: HttpClientLike = options.client ?? api;
  try {
    const { data } = await client.get('/forecast/statistical/coverage', {
      signal: options.signal,
    });
    return validateCoverageResponse(data);
  } catch (err) {
    throw normalizeStatisticalApiError(err);
  }
}

export async function fetchStatisticalSeries(
  params: {
    cropId?: string;
    marketId?: string;
    variety?: string;
    grade?: string;
    eligibleOnly?: boolean;
    limit?: number;
    offset?: number;
  } = {},
  options: { signal?: AbortSignal; client?: HttpClientLike } = {}
): Promise<StatisticalSeriesListResponse> {
  const client: HttpClientLike = options.client ?? api;
  const queryParams: Record<string, any> = {
    limit: params.limit ?? 200,
    offset: params.offset ?? 0,
  };
  if (params.cropId?.trim()) queryParams.crop_id = params.cropId.trim();
  if (params.marketId?.trim()) queryParams.market_id = params.marketId.trim();
  if (params.variety !== undefined) queryParams.variety = params.variety;
  if (params.grade !== undefined) queryParams.grade = params.grade;
  if (params.eligibleOnly !== undefined) queryParams.eligible_only = params.eligibleOnly;

  try {
    const { data } = await client.get('/forecast/statistical/series', {
      params: queryParams,
      signal: options.signal,
    });
    return validateSeriesListResponse(data);
  } catch (err) {
    throw normalizeStatisticalApiError(err);
  }
}

export async function fetchAllStatisticalSeries(
  params: { eligibleOnly?: boolean } = {},
  options: { signal?: AbortSignal; client?: HttpClientLike; maxPages?: number } = {}
): Promise<{ items: StatisticalSeriesSummary[]; total: number; provenance: StatisticalSeriesListResponse['source_provenance'] }> {
  const maxPages = options.maxPages ?? 10;
  const collected: StatisticalSeriesSummary[] = [];
  const seen = new Set<string>();
  let offset = 0;
  let total = 0;
  let provenance: StatisticalSeriesListResponse['source_provenance'] | null = null;

  for (let page = 0; page < maxPages; page += 1) {
    const res = await fetchStatisticalSeries(
      { eligibleOnly: params.eligibleOnly, limit: 200, offset },
      options
    );
    total = res.total;
    provenance = res.source_provenance;
    for (const item of res.items) {
      if (!seen.has(item.series_id)) {
        seen.add(item.series_id);
        collected.push(item);
      }
    }
    offset += res.items.length;
    if (res.items.length === 0 || collected.length >= total) {
      break;
    }
  }

  return {
    items: collected,
    total,
    provenance: provenance!,
  };
}

export async function fetchStatisticalForecast(
  params: {
    marketId: string;
    cropId: string;
    variety?: string;
    grade?: string;
    horizons?: readonly number[];
  },
  options: { signal?: AbortSignal; client?: HttpClientLike } = {}
): Promise<StatisticalMultiHorizonResponse> {
  const marketId = params.marketId.trim();
  const cropId = params.cropId.trim();
  if (!marketId || !cropId) {
    throw new StatisticalForecastApiError({
      message: 'Both marketId and cropId are required to request a statistical forecast.',
      status: 400,
      code: 'INVALID_ARGUMENT',
    });
  }

  const validHorizons = validateHorizons(params.horizons);
  const client: HttpClientLike = options.client ?? api;
  const queryParams: Record<string, any> = {
    h: validHorizons.join(','),
  };
  if (params.variety !== undefined) queryParams.variety = params.variety;
  if (params.grade !== undefined) queryParams.grade = params.grade;

  try {
    const { data } = await client.get(
      `/forecast/statistical/${encodeURIComponent(marketId)}/${encodeURIComponent(cropId)}`,
      {
        params: queryParams,
        signal: options.signal,
      }
    );
    return validateMultiHorizonResponse(data);
  } catch (err) {
    throw normalizeStatisticalApiError(err);
  }
}

export function filterExactSeriesObservations(
  rawItems: unknown[],
  params: { variety: string; grade: string }
): VerifiedSeriesObservation[] {
  const byId = new Map<number, VerifiedSeriesObservation>();
  const targetVar = params.variety;
  const targetGrade = params.grade;

  for (const row of rawItems) {
    if (!row || typeof row !== 'object') continue;
    const item = row as Record<string, any>;
    if (item.verification_status !== 'verified_official') continue;
    if (item.is_synthetic === true) continue;
    const rowVar = String(item.variety ?? '');
    const rowGrade = String(item.grade ?? '');
    if (rowVar !== targetVar || rowGrade !== targetGrade) continue;

    const dateStr = String(item.arrival_date ?? '').trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) continue;
    const modal = Number(item.modal_price);
    if (!Number.isFinite(modal) || modal <= 0) continue;

    const id = Number(item.id ?? byId.size + 1);
    if (!byId.has(id)) {
      byId.set(id, {
        id,
        arrival_date: dateStr,
        state: item.state ?? null,
        district: item.district ?? null,
        market: String(item.market ?? ''),
        commodity: String(item.commodity ?? ''),
        variety: rowVar,
        grade: rowGrade,
        canonical_crop_id: item.canonical_crop_id ?? null,
        canonical_market_id: item.canonical_market_id ?? null,
        min_price: item.min_price != null && Number.isFinite(Number(item.min_price)) ? Number(item.min_price) : null,
        max_price: item.max_price != null && Number.isFinite(Number(item.max_price)) ? Number(item.max_price) : null,
        modal_price: modal,
        price_unit: item.price_unit ?? null,
        source_dataset_id: item.source_dataset_id ?? null,
        source_name: item.source_name ?? null,
        verification_status: String(item.verification_status),
        data_classification: item.data_classification ?? null,
        is_synthetic: Boolean(item.is_synthetic),
      });
    }
  }

  return Array.from(byId.values()).sort((a, b) => a.arrival_date.localeCompare(b.arrival_date) || a.id - b.id);
}

export const DEFAULT_OBSERVATION_PAGE_SIZE = 200;
export const DEFAULT_OBSERVATION_MAX_PAGES = 50;

export async function fetchVerifiedSeriesObservations(
  params: {
    marketId: string;
    cropId: string;
    variety: string;
    grade: string;
    pageSize?: number;
    maxPages?: number;
  },
  options: { signal?: AbortSignal; client?: HttpClientLike } = {}
): Promise<VerifiedObservationsResult> {
  const client: HttpClientLike = options.client ?? api;
  const pageSize = Math.min(200, Math.max(1, params.pageSize ?? DEFAULT_OBSERVATION_PAGE_SIZE));
  const maxPages = Math.max(1, params.maxPages ?? DEFAULT_OBSERVATION_MAX_PAGES);
  const rawCollected: unknown[] = [];
  const seenRowIds = new Set<number>();
  let duplicateCount = 0;
  let pagesFetched = 0;
  let totalMatching = 0;
  let offset = 0;
  let isComplete = true;
  let truncationReason: string | null = null;

  try {
    for (let page = 0; page < maxPages; page += 1) {
      const { data } = await client.get('/market/observations', {
        params: {
          canonical_market_id: params.marketId,
          canonical_crop_id: params.cropId,
          variety: params.variety,
          grade: params.grade,
          limit: pageSize,
          offset,
        },
        signal: options.signal,
      });
      const obj = assertObject(data, 'market observations');
      if (!Array.isArray(obj.items) || typeof obj.total !== 'number') {
        throw new StatisticalForecastApiError({
          message: 'Malformed market observations response from /market/observations.',
          status: null,
          code: 'INVALID_RESPONSE',
        });
      }

      pagesFetched += 1;
      totalMatching = obj.total;

      for (const row of obj.items) {
        if (row && typeof row === 'object' && typeof (row as any).id === 'number') {
          const idVal = (row as any).id;
          if (seenRowIds.has(idVal)) {
            duplicateCount += 1;
            continue;
          }
          seenRowIds.add(idVal);
        }
        rawCollected.push(row);
      }

      const returnedCount = obj.items.length;
      const reportedHasMore = typeof obj.has_more === 'boolean' ? obj.has_more : null;
      const nextOffset =
        typeof obj.next_offset === 'number' ? obj.next_offset : offset + returnedCount;

      if (returnedCount === 0) {
        if (offset < totalMatching) {
          isComplete = false;
          truncationReason = `Backend returned an empty page at offset ${offset} before reaching total=${totalMatching}.`;
        }
        break;
      }

      const moreAvailable =
        reportedHasMore !== null ? reportedHasMore : nextOffset < totalMatching;

      if (!moreAvailable) {
        break;
      }

      if (nextOffset <= offset) {
        isComplete = false;
        truncationReason = `Pagination offset failed to advance past ${offset}.`;
        break;
      }

      offset = nextOffset;

      if (page === maxPages - 1) {
        isComplete = false;
        truncationReason = `Configured pagination safety limit (${maxPages} pages / ${maxPages * pageSize} records) reached before loading all ${totalMatching} records.`;
      }
    }
  } catch (err) {
    throw normalizeStatisticalApiError(err);
  }

  const observations = filterExactSeriesObservations(rawCollected, {
    variety: params.variety,
    grade: params.grade,
  });

  if (isComplete && totalMatching > 0 && observations.length < totalMatching && duplicateCount > 0) {
    isComplete = false;
    truncationReason = `Detected ${duplicateCount} duplicate records across pages (${observations.length} unique of ${totalMatching} reported).`;
  }

  return {
    observations,
    totalMatching,
    pagesFetched,
    duplicateCount,
    isComplete,
    truncationReason,
  };
}
