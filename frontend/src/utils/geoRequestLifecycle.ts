import axios from 'axios';
import type {
  AgriculturalMarketItem,
  CanonicalCropItem,
  MarketObservationItem,
  PaginatedResponse,
} from '../types/geoExplorer';
import type { WeatherDailyItem } from '../api/geoService';

const CANCELLATION_NAMES = new Set(['AbortError', 'CanceledError']);
const CANCELLATION_CODES = new Set(['ERR_CANCELED', 'ABORTED', 'ABORT_ERR']);

/**
 * Determine whether an error represents an intentional request cancellation
 * (AbortError, Axios CanceledError / ERR_CANCELED, or an aborted AbortSignal).
 * Genuine network, HTTP, or parsing failures return false.
 */
export function isRequestCancellation(err: unknown, signal?: AbortSignal | null): boolean {
  if (signal?.aborted) {
    return true;
  }

  let current: unknown = err;
  for (let depth = 0; depth < 3 && current && typeof current === 'object'; depth += 1) {
    if (axios.isCancel(current)) {
      return true;
    }
    const candidate = current as {
      name?: unknown;
      code?: unknown;
      isCanceled?: unknown;
      cause?: unknown;
    };
    if (candidate.isCanceled === true) {
      return true;
    }
    if (typeof candidate.name === 'string' && CANCELLATION_NAMES.has(candidate.name)) {
      return true;
    }
    if (typeof candidate.code === 'string' && CANCELLATION_CODES.has(candidate.code)) {
      return true;
    }
    current = candidate.cause;
  }

  return false;
}

export function resolveCanonicalCropId(crop: string, items: CanonicalCropItem[]): string {
  const searchTerm = crop.split('/')[0].trim();
  const cropLower = crop.trim().toLowerCase();
  const exact =
    items.find((c) => c.display_name.toLowerCase() === cropLower) ||
    items.find((c) => c.crop_id.toLowerCase() === cropLower) ||
    items.find((c) => c.aliases.some((a) => a.toLowerCase() === cropLower)) ||
    items[0];
  return exact?.crop_id || searchTerm.toLowerCase().replace(/[^a-z0-9]+/g, '_');
}

export interface GeoWeatherLoaderParams {
  signal: AbortSignal;
  isCurrent: () => boolean;
  fetchWeatherDaily: (
    params: { parameter_name: string; limit: number },
    signal?: AbortSignal
  ) => Promise<PaginatedResponse<WeatherDailyItem>>;
  onSuccess: (payload: { rainfall: WeatherDailyItem[]; moisture: WeatherDailyItem[] }) => void;
  onError: (message: string) => void;
}

export async function loadGeoWeatherLayers({
  signal,
  isCurrent,
  fetchWeatherDaily,
  onSuccess,
  onError,
}: GeoWeatherLoaderParams): Promise<void> {
  try {
    const [rainRes, moistRes] = await Promise.all([
      fetchWeatherDaily({ parameter_name: 'PRECTOTCORR', limit: 200 }, signal),
      fetchWeatherDaily({ parameter_name: 'GWETROOT', limit: 60 }, signal),
    ]);
    if (!isCurrent()) {
      return;
    }
    onSuccess({
      rainfall: rainRes.items || [],
      moisture: moistRes.items || [],
    });
  } catch (err) {
    if (!isCurrent() || isRequestCancellation(err, signal)) {
      return;
    }
    onError('Unable to load verified NASA POWER agroclimatology data.');
  }
}

export interface GeoCropLoaderParams {
  crop: string;
  stateFilterOnly: boolean;
  stateName?: string;
  signal: AbortSignal;
  isCurrent: () => boolean;
  deps: {
    fetchCanonicalCrops: (
      params: { search?: string; limit?: number },
      signal?: AbortSignal
    ) => Promise<PaginatedResponse<CanonicalCropItem>>;
    fetchGeoMarkets: (
      params: {
        crop_id?: string;
        admin_level_1?: string;
        has_coordinates?: string;
        limit?: number;
      },
      signal?: AbortSignal
    ) => Promise<PaginatedResponse<AgriculturalMarketItem>>;
    fetchVerifiedObservations: (
      params: {
        crop_id?: string;
        state?: string;
        limit?: number;
      },
      signal?: AbortSignal
    ) => Promise<PaginatedResponse<MarketObservationItem>>;
    filterMarketsWithVerifiedCoords: (items: AgriculturalMarketItem[]) => AgriculturalMarketItem[];
  };
  handlers: {
    onStart: () => void;
    onSuccess: (payload: {
      resolvedCropId: string;
      markets: AgriculturalMarketItem[];
      observations: MarketObservationItem[];
    }) => void;
    onError: (message: string) => void;
    onFinally: () => void;
  };
}

export async function loadGeoCropMarketsAndObservations({
  crop,
  stateFilterOnly,
  stateName,
  signal,
  isCurrent,
  deps,
  handlers,
}: GeoCropLoaderParams): Promise<void> {
  if (!isCurrent()) {
    return;
  }
  handlers.onStart();

  const searchTerm = crop.split('/')[0].trim();
  try {
    const cropRes = await deps.fetchCanonicalCrops({ search: searchTerm, limit: 15 }, signal);
    if (!isCurrent()) {
      return;
    }

    const cid = resolveCanonicalCropId(crop, cropRes.items || []);
    const activeState = stateFilterOnly && stateName ? stateName : undefined;

    const [mktRes, obsRes] = await Promise.all([
      deps.fetchGeoMarkets(
        {
          crop_id: cid,
          admin_level_1: activeState,
          has_coordinates: 'true',
          limit: 100,
        },
        signal
      ),
      deps.fetchVerifiedObservations(
        {
          crop_id: cid,
          state: activeState,
          limit: 200,
        },
        signal
      ),
    ]);

    if (!isCurrent()) {
      return;
    }

    handlers.onSuccess({
      resolvedCropId: cid,
      markets: deps.filterMarketsWithVerifiedCoords(mktRes.items || []),
      observations: obsRes.items || [],
    });
  } catch (err) {
    if (!isCurrent() || isRequestCancellation(err, signal)) {
      return;
    }
    handlers.onError('Unable to load verified markets for the selected crop.');
  } finally {
    if (isCurrent()) {
      handlers.onFinally();
    }
  }
}
