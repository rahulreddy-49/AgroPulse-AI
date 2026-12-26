import api from './service';
import type {
  ComparableCommodityListResponse,
  CrossMandiComparisonResponse,
} from '../types/marketComparison';

export interface CrossMandiComparisonParams {
  crop: string;
  variety?: string;
  grade?: string;
  state?: string;
  district?: string;
  market?: string;
  date_from?: string;
  date_to?: string;
  freshness_days?: number;
  max_pair_date_gap_days?: number;
  limit_markets?: number;
}

export async function fetchComparableCommodities(
  params: { search?: string; min_markets?: number; limit?: number } = {},
  signal?: AbortSignal
): Promise<ComparableCommodityListResponse> {
  const { data } = await api.get<ComparableCommodityListResponse>('/markets/compare/commodities', {
    params,
    signal,
  });
  return data;
}

export async function fetchCrossMandiComparison(
  params: CrossMandiComparisonParams,
  signal?: AbortSignal
): Promise<CrossMandiComparisonResponse> {
  const cleaned: Record<string, string | number> = {
    crop: params.crop,
  };
  if (params.variety?.trim()) cleaned.variety = params.variety.trim();
  if (params.grade?.trim()) cleaned.grade = params.grade.trim();
  if (params.state?.trim()) cleaned.state = params.state.trim();
  if (params.district?.trim()) cleaned.district = params.district.trim();
  if (params.market?.trim()) cleaned.market = params.market.trim();
  if (params.date_from?.trim()) cleaned.date_from = params.date_from.trim();
  if (params.date_to?.trim()) cleaned.date_to = params.date_to.trim();
  if (typeof params.freshness_days === 'number') cleaned.freshness_days = params.freshness_days;
  if (typeof params.max_pair_date_gap_days === 'number') {
    cleaned.max_pair_date_gap_days = params.max_pair_date_gap_days;
  }
  if (typeof params.limit_markets === 'number') cleaned.limit_markets = params.limit_markets;

  const { data } = await api.get<CrossMandiComparisonResponse>('/markets/compare', {
    params: cleaned,
    signal,
  });
  return data;
}
