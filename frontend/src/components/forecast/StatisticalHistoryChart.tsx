import React, { useMemo } from 'react';
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, AlertCircle, AlertTriangle } from 'lucide-react';
import type {
  StatisticalHorizonForecast,
  VerifiedObservationsResult,
  VerifiedSeriesObservation,
} from '../../types/statisticalForecast';
import {
  buildChartPayload,
  EMPIRICAL_INTERVAL_DISCLAIMER,
  formatNumericPrice,
  formatUtcMsToIso,
} from '../../utils/statisticalForecastHelpers';

interface StatisticalHistoryChartProps {
  observations: VerifiedSeriesObservation[];
  observationMeta?: VerifiedObservationsResult | null;
  forecast: StatisticalHorizonForecast | null;
  loading: boolean;
  error: string | null;
  onRetry?: () => void;
}

const MS_PER_DAY = 86_400_000;

export const StatisticalHistoryChart: React.FC<StatisticalHistoryChartProps> = ({
  observations,
  observationMeta = null,
  forecast,
  loading,
  error,
  onRetry,
}) => {
  const payload = useMemo(() => buildChartPayload(observations, forecast), [observations, forecast]);

  const yDomain = useMemo<[number | 'auto', number | 'auto']>(() => {
    const vals: number[] = payload.historicalPoints.map((p) => p.historicalPrice);
    if (payload.forecastPoint) {
      vals.push(payload.forecastPoint.forecastPrice);
      if (payload.forecastPoint.intervalLower != null) vals.push(payload.forecastPoint.intervalLower);
      if (payload.forecastPoint.intervalUpper != null) vals.push(payload.forecastPoint.intervalUpper);
    }
    if (vals.length === 0) return ['auto', 'auto'];
    const minVal = Math.min(...vals);
    const maxVal = Math.max(...vals);
    const pad = Math.max((maxVal - minVal) * 0.12, 25);
    return [Math.floor(minVal - pad), Math.ceil(maxVal + pad)];
  }, [payload]);

  const currency = forecast?.currency || 'INR';

  const CustomTooltip = ({ active, payload: tipPayload }: any) => {
    if (!active || !tipPayload || tipPayload.length === 0) return null;
    const item = tipPayload[0]?.payload;
    if (!item) return null;

    if (item.forecastPrice != null) {
      return (
        <div className="bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-500/40 rounded-xl shadow-md p-3 text-xs space-y-1 max-w-xs text-slate-900 dark:text-slate-100">
          <p className="font-extrabold text-amber-800 dark:text-amber-300 uppercase tracking-wider">
            Forecast Point (Step +{item.horizonSteps})
          </p>
          <p className="text-slate-600 dark:text-slate-300">
            Estimated chart position: <strong>{item.estimatedDate}</strong>
            {item.estimatedCalendarDaysMedian != null ? ` (~${item.estimatedCalendarDaysMedian}d median)` : ''}
          </p>
          <p className="text-base font-black text-slate-900 dark:text-white">
            {formatNumericPrice(item.forecastPrice, currency)} <span className="text-[11px] font-semibold">{item.unit}</span>
          </p>
          {item.intervalLower != null && item.intervalUpper != null && (
            <p className="text-slate-700 dark:text-slate-300">
              Empirical p10–p90:{' '}
              <strong>
                {formatNumericPrice(item.intervalLower, currency)} – {formatNumericPrice(item.intervalUpper, currency)}
              </strong>
            </p>
          )}
        </div>
      );
    }

    return (
      <div className="bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-500/40 rounded-xl shadow-md p-3 text-xs space-y-1 text-slate-900 dark:text-slate-100">
        <p className="font-extrabold text-indigo-900 dark:text-indigo-300">Verified Historical Observation</p>
        <p className="text-slate-600 dark:text-slate-300">Arrival date: <strong>{item.date}</strong></p>
        <p className="text-base font-black text-slate-900 dark:text-white">
          {formatNumericPrice(item.historicalPrice, currency)}{' '}
          <span className="text-[11px] font-semibold">{item.unit}</span>
        </p>
        {item.minPrice != null && item.maxPrice != null && (
          <p className="text-slate-500">
            Day range: {formatNumericPrice(item.minPrice, currency)} – {formatNumericPrice(item.maxPrice, currency)}
          </p>
        )}
      </div>
    );
  };

  const fp = payload.forecastPoint;
  const hasInterval = fp && fp.intervalLower != null && fp.intervalUpper != null;

  return (
    <section
      aria-label="Verified historical modal prices and statistical baseline forecast chart"
      className="bg-white border border-stone-200 rounded-2xl p-4 sm:p-5 shadow-sm space-y-4 min-w-0"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 min-w-0">
        <div className="flex items-start sm:items-center gap-2 min-w-0 flex-1">
          <div className="p-2 rounded-xl bg-indigo-50 text-indigo-700 border border-indigo-200 shrink-0">
            <Activity size={16} />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-extrabold text-slate-900 break-words">
              Historical Verified Modal Prices ({payload.priceUnit})
            </h3>
            <p className="text-xs text-slate-600 break-words">
              Original arrival-date spacing preserved ({payload.historicalPoints.length} verified records
              {observationMeta
                ? observationMeta.isComplete
                  ? ` — complete history (${observationMeta.totalMatching} total matching)`
                  : ` of ${observationMeta.totalMatching} matching — partial history`
                : ''}
              ; missing dates are never fabricated or interpolated).
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px] font-bold">
          <span className="inline-flex items-center gap-1.5 text-indigo-800">
            <span className="w-2.5 h-2.5 rounded-full bg-indigo-600 inline-block" /> Historical Observation
          </span>
          {fp && (
            <span className="inline-flex items-center gap-1.5 text-amber-800">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-600 inline-block" /> Forecast Point (+{fp.horizonSteps} step)
            </span>
          )}
          {hasInterval && (
            <span className="inline-flex items-center gap-1.5 text-amber-700">
              <span className="w-3 h-2.5 rounded-sm bg-amber-200 border border-amber-400 inline-block" /> Empirical p10–p90
            </span>
          )}
        </div>
      </div>

      {observationMeta && !observationMeta.isComplete && (
        <div
          role="alert"
          className="rounded-xl border border-amber-300 bg-amber-50/80 px-3.5 py-2.5 flex items-start gap-2 text-xs text-amber-950"
        >
          <AlertTriangle size={15} className="text-amber-700 shrink-0 mt-0.5" />
          <span>
            <strong>Incomplete History Notice:</strong> Showing {payload.historicalPoints.length} of{' '}
            {observationMeta.totalMatching} verified records across {observationMeta.pagesFetched} page(s).{' '}
            {observationMeta.truncationReason || 'Series history is truncated and should not be read as complete.'}
          </span>
        </div>
      )}

      {loading && payload.historicalPoints.length === 0 ? (
        <div className="h-72 rounded-xl bg-stone-100 animate-pulse flex items-center justify-center text-xs font-semibold text-slate-500">
          Loading verified market observations...
        </div>
      ) : error && payload.historicalPoints.length === 0 ? (
        <div className="h-56 rounded-xl border border-rose-200 bg-rose-50/60 p-4 flex flex-col items-center justify-center text-center gap-2">
          <AlertCircle size={20} className="text-rose-700" />
          <p className="text-xs font-bold text-rose-800">{error}</p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-bold cursor-pointer"
            >
              Retry Observations
            </button>
          )}
        </div>
      ) : payload.historicalPoints.length === 0 ? (
        <div className="h-56 rounded-xl border border-stone-200 bg-stone-50 p-4 flex items-center justify-center text-xs text-slate-600">
          No verified historical price observations available for this exact series.
        </div>
      ) : (
        <div className="w-full h-72 sm:h-80">
          <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={288} initialDimension={{ width: 640, height: 288 }}>
            <ComposedChart margin={{ top: 12, right: 16, left: 8, bottom: 18 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.25)" />
              <XAxis
                type="number"
                dataKey="timestamp"
                domain={payload.xDomain}
                scale="time"
                tickFormatter={(val) => formatUtcMsToIso(Number(val))}
                tick={{ fontSize: 11, fill: '#94a3b8' }}
                minTickGap={28}
                label={{
                  value: 'Arrival Date (True Calendar Spacing)',
                  position: 'insideBottom',
                  offset: -10,
                  fontSize: 11,
                  fill: '#94a3b8',
                }}
              />
              <YAxis
                domain={yDomain}
                tick={{ fontSize: 11, fill: '#94a3b8' }}
                width={68}
                tickFormatter={(v) => Number(v).toLocaleString('en-IN')}
                label={{
                  value: payload.priceUnit,
                  angle: -90,
                  position: 'insideLeft',
                  fontSize: 11,
                  fill: '#94a3b8',
                }}
              />
              <Tooltip content={<CustomTooltip />} />

              {payload.latestTimestamp != null && (
                <ReferenceLine
                  x={payload.latestTimestamp}
                  stroke="#94a3b8"
                  strokeDasharray="4 4"
                  label={{ value: 'Origin', position: 'top', fill: '#94a3b8', fontSize: 10 }}
                />
              )}

              {hasInterval && fp && (
                <ReferenceArea
                  x1={fp.timestamp - MS_PER_DAY * 0.75}
                  x2={fp.timestamp + MS_PER_DAY * 0.75}
                  y1={fp.intervalLower!}
                  y2={fp.intervalUpper!}
                  fill="#fbbf24"
                  fillOpacity={0.28}
                  stroke="#d97706"
                  strokeOpacity={0.7}
                  strokeDasharray="3 3"
                />
              )}

              <Line
                name="Verified Historical Price"
                data={payload.historicalPoints}
                type="linear"
                dataKey="historicalPrice"
                stroke="#4338ca"
                strokeWidth={2}
                dot={{ r: 2.2, fill: '#4338ca', strokeWidth: 0 }}
                activeDot={{ r: 5, fill: '#4338ca' }}
                connectNulls={false}
                isAnimationActive={false}
              />

              {fp && (
                <Scatter
                  name="Statistical Forecast Point"
                  data={[fp]}
                  dataKey="forecastPrice"
                  fill="#d97706"
                  isAnimationActive={false}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="text-[11px] text-slate-600 bg-stone-50 border border-stone-200 rounded-xl px-3.5 py-2.5 space-y-1">
        <p>
          <strong>Chart Separation:</strong> Solid indigo line shows strictly verified AGMARKNET historical records.
          {fp
            ? ` The amber forecast point (h=${fp.horizonSteps}) is plotted separately at the empirical median step spacing (~${fp.estimatedCalendarDaysMedian ?? fp.horizonSteps} calendar days) and is not a fixed-calendar promise.`
            : ' No forecast marker is drawn when eligibility gates exclude forecasting.'}
        </p>
        {hasInterval && <p>{EMPIRICAL_INTERVAL_DISCLAIMER}</p>}
      </div>
    </section>
  );
};

export default StatisticalHistoryChart;
