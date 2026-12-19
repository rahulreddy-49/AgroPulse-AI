import type {
  ForecastEligibilityStatus,
  ForecastHorizon,
  StatisticalHorizonForecast,
  StatisticalMethodName,
  StatisticalSeriesSummary,
  VerifiedSeriesObservation,
} from '../types/statisticalForecast';

export interface EligibilityStatusMeta {
  label: string;
  explanation: string;
  badgeClass: string;
  panelClass: string;
  suggestAlternative: boolean;
}

export const ELIGIBILITY_STATUS_META: Record<ForecastEligibilityStatus, EligibilityStatusMeta> = {
  FORECAST_AVAILABLE: {
    label: 'Forecast Available',
    explanation:
      'Verified observations passed minimum history, gap continuity, and past-only walk-forward validation thresholds.',
    badgeClass: 'bg-teal-50 text-teal-800 border-teal-300',
    panelClass: 'bg-teal-50/60 border-teal-200 text-teal-950',
    suggestAlternative: false,
  },
  INSUFFICIENT_DATA: {
    label: 'Insufficient Data',
    explanation:
      'This market series does not yet contain enough verified historical observations for forecasting.',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-300',
    panelClass: 'bg-amber-50/70 border-amber-200 text-amber-950',
    suggestAlternative: true,
  },
  INSUFFICIENT_VALIDATION_EVIDENCE: {
    label: 'Insufficient Validation Evidence',
    explanation:
      'There is not enough past validation evidence to select a forecasting method reliably for this horizon.',
    badgeClass: 'bg-orange-50 text-orange-800 border-orange-300',
    panelClass: 'bg-orange-50/70 border-orange-200 text-orange-950',
    suggestAlternative: true,
  },
  INSUFFICIENT_HISTORY_FOR_HORIZON: {
    label: 'Insufficient History for Horizon',
    explanation:
      'Available history is too short to evaluate past-only walk-forward origins at the selected observation-step horizon.',
    badgeClass: 'bg-amber-50 text-amber-900 border-amber-300',
    panelClass: 'bg-amber-50/70 border-amber-200 text-amber-950',
    suggestAlternative: true,
  },
  GAP_EXCLUSION: {
    label: 'Excluded Due to Observation Gap',
    explanation:
      'The historical observations contain a gap that exceeds the forecasting eligibility rule.',
    badgeClass: 'bg-rose-50 text-rose-800 border-rose-300',
    panelClass: 'bg-rose-50/70 border-rose-200 text-rose-950',
    suggestAlternative: true,
  },
  NO_VALID_OBSERVATIONS: {
    label: 'No Valid Observations',
    explanation:
      'No valid positive price observations with consistent units were found for this market series.',
    badgeClass: 'bg-stone-100 text-stone-800 border-stone-300',
    panelClass: 'bg-stone-100 border-stone-200 text-stone-900',
    suggestAlternative: true,
  },
  SERIES_NOT_FOUND: {
    label: 'Series Not Found',
    explanation:
      'No verified official market series exists for this crop, market, variety, and grade combination.',
    badgeClass: 'bg-slate-100 text-slate-800 border-slate-300',
    panelClass: 'bg-slate-100 border-slate-200 text-slate-900',
    suggestAlternative: true,
  },
};

export interface MethodTransparencyInfo {
  title: string;
  description: string;
}

export const METHOD_META: Record<StatisticalMethodName, MethodTransparencyInfo> = {
  naive_last: {
    title: 'Naive Last (naive_last)',
    description: 'Uses the latest observed market price as the forecast.',
  },
  rolling_mean_3: {
    title: 'Rolling Mean 3 (rolling_mean_3)',
    description: 'Uses the average of the latest three eligible observations.',
  },
};

export function describeSelectionStatus(selectionStatus: string): string {
  switch (selectionStatus) {
    case 'VALIDATED_WINNER':
      return 'Selected via lowest past-only walk-forward MAE (> 1% margin over alternative).';
    case 'CONSERVATIVE_FALLBACK_INCONCLUSIVE_MARGIN':
      return 'Conservative fallback to naive_last: MAE difference between candidates was < 1% (inconclusive margin).';
    case 'CONSERVATIVE_FALLBACK_EXACT_TIE':
      return 'Conservative fallback to naive_last: candidate validation MAEs were tied.';
    case 'INSUFFICIENT_VALIDATION_ORIGINS':
      return 'Insufficient past-only validation origins (< 20) to justify selecting a method.';
    case 'NOT_SELECTED':
    default:
      return 'No forecasting method selected for this horizon because eligibility rules were not met.';
  }
}

export function formatForecastPrice(
  value: number | null | undefined,
  currency = 'INR',
  priceUnit?: string | null
): string {
  if (value == null || !Number.isFinite(value)) return 'Unavailable';
  const symbol = currency === 'INR' ? '₹' : currency === 'USD' ? '$' : currency === 'EUR' ? '€' : `${currency} `;
  const formatted = value.toLocaleString('en-IN', {
    minimumFractionDigits: value % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  });
  return priceUnit ? `${symbol}${formatted} (${priceUnit})` : `${symbol}${formatted}`;
}

export function formatNumericPrice(value: number | null | undefined, currency = 'INR'): string {
  if (value == null || !Number.isFinite(value)) return 'Unavailable';
  const symbol = currency === 'INR' ? '₹' : currency === 'USD' ? '$' : currency === 'EUR' ? '€' : `${currency} `;
  return `${symbol}${value.toLocaleString('en-IN', {
    minimumFractionDigits: value % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  })}`;
}

export function isoDateToUtcMs(isoDate: string): number {
  const parts = isoDate.split('-').map((p) => Number(p));
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return NaN;
  return Date.UTC(parts[0], parts[1] - 1, parts[2]);
}

export function formatUtcMsToIso(ms: number): string {
  if (!Number.isFinite(ms)) return '';
  return new Date(ms).toISOString().slice(0, 10);
}

export interface ChartHistoricalPoint {
  kind: 'historical';
  timestamp: number;
  date: string;
  historicalPrice: number;
  minPrice: number | null;
  maxPrice: number | null;
  unit: string;
}

export interface ChartForecastPoint {
  timestamp: number;
  dateLabel: string;
  estimatedDate: string;
  forecastPrice: number;
  intervalLower: number | null;
  intervalUpper: number | null;
  horizonSteps: ForecastHorizon;
  estimatedCalendarDaysMedian: number | null;
  unit: string;
}

export interface StatisticalChartPayload {
  historicalPoints: ChartHistoricalPoint[];
  forecastPoint: ChartForecastPoint | null;
  latestTimestamp: number | null;
  priceUnit: string;
  xDomain: [number, number] | ['auto', 'auto'];
}

const MS_PER_DAY = 86_400_000;

export function buildChartPayload(
  observations: VerifiedSeriesObservation[],
  forecast: StatisticalHorizonForecast | null
): StatisticalChartPayload {
  const historicalPoints: ChartHistoricalPoint[] = [];
  for (const obs of observations) {
    const ts = isoDateToUtcMs(obs.arrival_date);
    if (!Number.isFinite(ts) || !Number.isFinite(obs.modal_price) || obs.modal_price <= 0) continue;
    historicalPoints.push({
      kind: 'historical',
      timestamp: ts,
      date: obs.arrival_date,
      historicalPrice: obs.modal_price,
      minPrice: obs.min_price,
      maxPrice: obs.max_price,
      unit: obs.price_unit || forecast?.price_unit || 'INR/quintal',
    });
  }

  historicalPoints.sort((a, b) => a.timestamp - b.timestamp);

  const latestHist = historicalPoints.length > 0 ? historicalPoints[historicalPoints.length - 1] : null;
  const originMs = forecast?.forecast_origin_date
    ? isoDateToUtcMs(forecast.forecast_origin_date)
    : latestHist?.timestamp ?? NaN;

  let forecastPoint: ChartForecastPoint | null = null;
  if (
    forecast &&
    forecast.status === 'FORECAST_AVAILABLE' &&
    forecast.forecast_value != null &&
    Number.isFinite(forecast.forecast_value) &&
    Number.isFinite(originMs)
  ) {
    const offsetDays = Math.max(
      1,
      Math.round(forecast.estimated_target_calendar_days_median ?? forecast.horizon_steps)
    );
    const targetMs = originMs + offsetDays * MS_PER_DAY;
    forecastPoint = {
      timestamp: targetMs,
      dateLabel: `Step +${forecast.horizon_steps} (est. ~${offsetDays}d)`,
      estimatedDate: formatUtcMsToIso(targetMs),
      forecastPrice: forecast.forecast_value,
      intervalLower:
        forecast.prediction_interval_status === 'AVAILABLE_EMPIRICAL_QUANTILE'
          ? forecast.prediction_interval_lower
          : null,
      intervalUpper:
        forecast.prediction_interval_status === 'AVAILABLE_EMPIRICAL_QUANTILE'
          ? forecast.prediction_interval_upper
          : null,
      horizonSteps: forecast.horizon_steps,
      estimatedCalendarDaysMedian: forecast.estimated_target_calendar_days_median,
      unit: forecast.price_unit || 'INR/quintal',
    };
  }

  const unit = forecast?.price_unit || latestHist?.unit || 'INR/quintal';
  const minTs = historicalPoints[0]?.timestamp;
  const maxTs = forecastPoint?.timestamp ?? latestHist?.timestamp;

  return {
    historicalPoints,
    forecastPoint,
    latestTimestamp: Number.isFinite(originMs) ? originMs : null,
    priceUnit: unit,
    xDomain: minTs != null && maxTs != null ? [minTs, maxTs + MS_PER_DAY] : ['auto', 'auto'],
  };
}

export function resolveUniqueCrops(series: StatisticalSeriesSummary[]): Array<{ cropId: string; cropName: string }> {
  const map = new Map<string, string>();
  for (const s of series) {
    if (!map.has(s.canonical_crop_id)) {
      map.set(s.canonical_crop_id, s.crop_name);
    }
  }
  return Array.from(map.entries())
    .map(([cropId, cropName]) => ({ cropId, cropName }))
    .sort((a, b) => a.cropName.localeCompare(b.cropName));
}

export function resolveMarketsForCrop(
  series: StatisticalSeriesSummary[],
  cropId: string
): Array<{ marketId: string; marketName: string; state: string | null; district: string | null }> {
  const map = new Map<string, { marketId: string; marketName: string; state: string | null; district: string | null }>();
  for (const s of series) {
    if (s.canonical_crop_id !== cropId) continue;
    if (!map.has(s.market_id)) {
      map.set(s.market_id, {
        marketId: s.market_id,
        marketName: s.market_name,
        state: s.state,
        district: s.district,
      });
    }
  }
  return Array.from(map.values()).sort((a, b) => a.marketName.localeCompare(b.marketName));
}

export function resolveSubSeriesForMarketCrop(
  series: StatisticalSeriesSummary[],
  cropId: string,
  marketId: string
): StatisticalSeriesSummary[] {
  return series
    .filter((s) => s.canonical_crop_id === cropId && s.market_id === marketId)
    .sort((a, b) => b.valid_observation_count - a.valid_observation_count);
}

export const EMPIRICAL_INTERVAL_DISCLAIMER =
  'Historical out-of-sample forecast-error range. This is an empirical range, not a guarantee or formal confidence interval.';
