import React from 'react';
import { AlertCircle, AlertTriangle, ArrowRight, CheckCircle2, Clock, ShieldAlert } from 'lucide-react';
import type { StatisticalHorizonForecast } from '../../types/statisticalForecast';
import {
  describeSelectionStatus,
  ELIGIBILITY_STATUS_META,
  EMPIRICAL_INTERVAL_DISCLAIMER,
  formatForecastPrice,
  formatNumericPrice,
  METHOD_META,
} from '../../utils/statisticalForecastHelpers';

interface StatisticalForecastResultCardProps {
  forecast: StatisticalHorizonForecast | null;
  loading: boolean;
  hasEligibleAlternatives: boolean;
  onSelectEligibleExample?: () => void;
}

export const StatisticalForecastResultCard: React.FC<StatisticalForecastResultCardProps> = ({
  forecast,
  loading,
  hasEligibleAlternatives,
  onSelectEligibleExample,
}) => {
  if (loading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="bg-white border border-stone-200 rounded-2xl p-6 shadow-sm animate-pulse space-y-4"
      >
        <div className="h-5 w-48 bg-stone-200 rounded" />
        <div className="h-14 w-64 bg-stone-100 rounded-xl" />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-16 bg-stone-100 rounded-xl" />
          ))}
        </div>
      </div>
    );
  }

  if (!forecast) {
    return null;
  }

  const statusMeta = ELIGIBILITY_STATUS_META[forecast.status] ?? {
    label: forecast.status,
    explanation: forecast.ineligibility_reason || 'Forecast is unavailable for this selection.',
    badgeClass: 'bg-stone-100 text-stone-800 border-stone-300',
    panelClass: 'bg-stone-50 border-stone-200 text-slate-900',
    suggestAlternative: true,
  };

  const unit = forecast.price_unit || 'INR/quintal';

  if (forecast.status !== 'FORECAST_AVAILABLE') {
    return (
      <section
        aria-label="Forecast eligibility status"
        className={`rounded-2xl border p-5 sm:p-6 shadow-sm space-y-4 ${statusMeta.panelClass}`}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-extrabold ${statusMeta.badgeClass}`}
              >
                <ShieldAlert size={13} /> {forecast.status}
              </span>
              <span className="text-xs font-semibold text-slate-700">{statusMeta.label}</span>
            </div>
            <h3 className="text-lg font-extrabold text-slate-900">
              Forecast Unavailable for h={forecast.horizon_steps} observation{' '}
              {forecast.horizon_steps === 1 ? 'step' : 'steps'}
            </h3>
          </div>
          <span className="text-xs font-bold px-2.5 py-1 rounded-lg bg-white/80 border border-stone-200 text-slate-800">
            Point Estimate: Unavailable
          </span>
        </div>

        <p className="text-sm font-medium text-slate-800 leading-relaxed">{statusMeta.explanation}</p>

        {forecast.ineligibility_reason && (
          <div className="rounded-xl bg-white/80 border border-stone-200 p-3 text-xs text-slate-700">
            <span className="font-bold text-slate-900">Backend diagnostic: </span>
            {forecast.ineligibility_reason}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl bg-white/80 border border-stone-200 p-3">
            <p className="text-slate-500 font-semibold">Valid Observations</p>
            <p className="text-base font-extrabold text-slate-900 mt-0.5">
              {forecast.historical_observation_count}
            </p>
          </div>
          <div className="rounded-xl bg-white/80 border border-stone-200 p-3">
            <p className="text-slate-500 font-semibold">Latest Observed Date</p>
            <p className="text-base font-extrabold text-slate-900 mt-0.5">
              {forecast.latest_observation_date || 'N/A'}
            </p>
          </div>
          <div className="rounded-xl bg-white/80 border border-stone-200 p-3">
            <p className="text-slate-500 font-semibold">Validation Origins (h={forecast.horizon_steps})</p>
            <p className="text-base font-extrabold text-slate-900 mt-0.5">
              {forecast.validation_origin_count}
            </p>
          </div>
        </div>

        {statusMeta.suggestAlternative && hasEligibleAlternatives && onSelectEligibleExample && (
          <div className="pt-1">
            <button
              type="button"
              onClick={onSelectEligibleExample}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold cursor-pointer"
            >
              View an Eligible Verified Series <ArrowRight size={13} />
            </button>
          </div>
        )}
      </section>
    );
  }

  const isFallback =
    forecast.selection_status === 'CONSERVATIVE_FALLBACK_INCONCLUSIVE_MARGIN' ||
    forecast.selection_status === 'CONSERVATIVE_FALLBACK_EXACT_TIE';
  const methodInfo = forecast.selected_method ? METHOD_META[forecast.selected_method] : null;
  const hasInterval =
    forecast.prediction_interval_status === 'AVAILABLE_EMPIRICAL_QUANTILE' &&
    forecast.prediction_interval_lower != null &&
    forecast.prediction_interval_upper != null;

  return (
    <section
      aria-label="Statistical baseline forecast result"
      className="bg-white border border-stone-200 rounded-2xl p-4 sm:p-6 shadow-sm space-y-5 min-w-0"
    >
      {/* Header & Provenance Badges */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 pb-4 min-w-0">
        <div className="space-y-1 min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-extrabold max-w-full break-all ${statusMeta.badgeClass}`}
            >
              <CheckCircle2 size={12} className="shrink-0" /> {forecast.status}
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-[11px] font-bold max-w-full break-words">
              {forecast.source_provenance.data_classification} &bull; Real AGMARKNET
            </span>
          </div>
          <h3 className="text-lg font-extrabold text-slate-900 break-words">
            {forecast.crop_name} — {forecast.market_name} ({forecast.variety || 'Standard'} / {forecast.grade || 'Standard'})
          </h3>
        </div>

        <div className="text-left sm:text-right text-xs text-slate-600 shrink-0">
          <p>
            Origin date: <strong className="text-slate-900">{forecast.forecast_origin_date}</strong>
          </p>
          <p>
            Latest observed: <strong className="text-slate-900">{forecast.latest_observation_date}</strong>
          </p>
        </div>
      </div>

      {/* Prominent Forecast Metric + Horizon Clarifier */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch min-w-0">
        <div className="lg:col-span-5 rounded-2xl border border-indigo-200 dark:border-indigo-500/35 bg-indigo-50/40 dark:bg-indigo-950/45 p-4 sm:p-5 flex flex-col justify-between min-w-0">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-indigo-800 dark:text-indigo-300">
              Statistical Baseline Point Estimate (h={forecast.horizon_steps} obs{' '}
              {forecast.horizon_steps === 1 ? 'step' : 'steps'})
            </p>
            <p className="text-3xl sm:text-4xl font-black text-slate-900 dark:text-white mt-2 tracking-tight">
              {formatNumericPrice(forecast.forecast_value, forecast.currency)}
            </p>
            <p className="text-xs font-bold text-indigo-900 dark:text-indigo-200 mt-1">{unit}</p>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 mt-3 pt-3 border-t border-indigo-200/60 dark:border-indigo-500/30">
            Latest observed modal price:{' '}
            <strong className="text-slate-900 dark:text-white">
              {formatForecastPrice(forecast.latest_observed_modal_price, forecast.currency, unit)}
            </strong>
          </p>
        </div>

        {/* Method & Walk-Forward Validation Evidence */}
        <div className="lg:col-span-7 rounded-2xl border border-stone-200 dark:border-slate-700 bg-stone-50/60 dark:bg-slate-800/80 p-4 sm:p-5 space-y-3 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Selected Statistical Method
              </p>
              <p className="text-sm font-extrabold text-slate-900 dark:text-white mt-0.5 break-words">
                {methodInfo ? methodInfo.title : forecast.selected_method}
              </p>
            </div>
            <span
              className={`px-2.5 py-1 rounded-lg border text-[11px] font-bold max-w-full break-all ${
                isFallback
                  ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-900 dark:text-amber-300 border-amber-300 dark:border-amber-500/40'
                  : 'bg-violet-50 dark:bg-violet-950/60 text-violet-900 dark:text-violet-300 border-violet-200 dark:border-violet-500/40'
              }`}
            >
              {forecast.selection_status}
            </span>
          </div>

          <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
            {describeSelectionStatus(forecast.selection_status)}
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs pt-1">
            <div className="rounded-xl bg-white dark:bg-slate-900 border border-stone-200 dark:border-slate-700 p-2.5">
              <p className="text-slate-500 font-semibold">naive_last Val MAE</p>
              <p className="font-extrabold text-slate-900 mt-0.5">
                {forecast.naive_last_validation_mae != null
                  ? `${forecast.naive_last_validation_mae.toFixed(2)} ${unit}`
                  : 'N/A'}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-stone-200 p-2.5">
              <p className="text-slate-500 font-semibold">rolling_mean_3 Val MAE</p>
              <p className="font-extrabold text-slate-900 mt-0.5">
                {forecast.rolling_mean_3_validation_mae != null
                  ? `${forecast.rolling_mean_3_validation_mae.toFixed(2)} ${unit}`
                  : 'N/A'}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-stone-200 p-2.5">
              <p className="text-slate-500 font-semibold">Validation Origins</p>
              <p className="font-extrabold text-slate-900 mt-0.5">
                {forecast.validation_origin_count} origins
              </p>
              {forecast.validation_date_range && (
                <p className="text-[10px] text-slate-500 mt-0.5">
                  {forecast.validation_date_range.start_date} to {forecast.validation_date_range.end_date}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Observation-Step Horizon vs Calendar Disclaimer */}
      <div className="rounded-xl border border-amber-200 dark:border-amber-500/35 bg-amber-50/50 dark:bg-amber-950/45 p-3.5 flex items-start gap-2.5 text-xs text-amber-950 dark:text-amber-200">
        <Clock size={15} className="text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <p className="font-bold">
            Observation-step horizon: h={forecast.horizon_steps} next valid market record(s), NOT {forecast.horizon_steps}{' '}
            fixed calendar day(s).
          </p>
          <p className="text-amber-900 dark:text-amber-300">
            Empirical median span for h={forecast.horizon_steps} on this series:{' '}
            <strong>
              {forecast.estimated_target_calendar_days_median != null
                ? `~${forecast.estimated_target_calendar_days_median} calendar days`
                : 'N/A'}
            </strong>
            . {forecast.calendar_estimate_disclaimer}
          </p>
        </div>
      </div>

      {/* Empirical Out-of-Sample Error Band */}
      <div className="rounded-2xl border border-stone-200 bg-stone-50/70 p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
            Empirical Historical Forecast-Error Range (p10 – p90)
          </h4>
          <span className="px-2.5 py-0.5 rounded-full bg-white border border-stone-200 text-[11px] font-bold text-slate-700 max-w-full break-all">
            {forecast.prediction_interval_status}
          </span>
        </div>

        {hasInterval ? (
          <>
            <div className="flex flex-wrap items-baseline gap-4">
              <p className="text-lg font-black text-slate-900">
                {formatNumericPrice(forecast.prediction_interval_lower, forecast.currency)} to{' '}
                {formatNumericPrice(forecast.prediction_interval_upper, forecast.currency)}{' '}
                <span className="text-xs font-bold text-slate-600">({unit})</span>
              </p>
              <span className="text-xs text-slate-600">
                Calibration errors: <strong>{forecast.interval_error_sample_count}</strong>
                {forecast.interval_calibration_date_range
                  ? ` (${forecast.interval_calibration_date_range.start_date} to ${forecast.interval_calibration_date_range.end_date})`
                  : ''}
              </span>
            </div>
            <p className="text-xs text-slate-700 flex items-start gap-1.5">
              <AlertTriangle size={14} className="text-amber-600 shrink-0 mt-0.5" />
              <span>{EMPIRICAL_INTERVAL_DISCLAIMER}</span>
            </p>
          </>
        ) : (
          <div className="text-xs text-slate-700 flex items-start gap-2">
            <AlertCircle size={14} className="text-amber-700 shrink-0 mt-0.5" />
            <span>
              Empirical error interval unavailable ({forecast.prediction_interval_status};{' '}
              {forecast.interval_error_sample_count} out-of-sample errors collected vs 30 minimum). No synthetic band is
              drawn.
            </span>
          </div>
        )}
      </div>
    </section>
  );
};

export default StatisticalForecastResultCard;
