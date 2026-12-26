import React from 'react';
import { Calendar, CheckCircle2, Database, Layers, ShieldCheck } from 'lucide-react';
import type { StatisticalCoverageResponse } from '../../types/statisticalForecast';

interface StatisticalCoverageSummaryProps {
  coverage: StatisticalCoverageResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export const StatisticalCoverageSummary: React.FC<StatisticalCoverageSummaryProps> = ({
  coverage,
  loading,
  error,
  onRetry,
}) => {
  if (loading && !coverage) {
    return (
      <section
        aria-label="Coverage summary loading"
        className="bg-white border border-stone-200 rounded-2xl p-5 shadow-sm animate-pulse space-y-3"
      >
        <div className="h-4 w-56 bg-stone-200 rounded" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-20 bg-stone-100 rounded-xl" />
          ))}
        </div>
      </section>
    );
  }

  if (error && !coverage) {
    return (
      <section
        aria-label="Coverage summary error"
        className="bg-white border border-rose-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3"
      >
        <div>
          <h3 className="text-sm font-bold text-rose-800">Unable to load verified forecast coverage</h3>
          <p className="text-xs text-rose-700 mt-1">{error}</p>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer self-start sm:self-auto"
        >
          Retry Coverage Load
        </button>
      </section>
    );
  }

  if (!coverage) return null;

  const h1 = coverage.horizon_status_breakdown['h=1'] || {};
  const h3 = coverage.horizon_status_breakdown['h=3'] || {};
  const h7 = coverage.horizon_status_breakdown['h=7'] || {};
  const eligibleH1 = h1.FORECAST_AVAILABLE ?? 0;
  const gapExcluded = h1.GAP_EXCLUSION ?? 0;
  const insufficient = coverage.series_below_min_50_observations;

  return (
    <section
      aria-label="Verified agricultural forecast coverage summary"
      className="bg-white border border-stone-200 rounded-2xl p-4 sm:p-5 shadow-sm space-y-4 min-w-0"
    >
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 min-w-0">
        <div className="space-y-1 min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-[11px] font-bold max-w-full min-w-0 [overflow-wrap:anywhere]">
              <ShieldCheck size={12} className="shrink-0" />
              <span className="min-w-0 [overflow-wrap:anywhere]">{coverage.source_provenance.data_classification}</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-stone-100 text-slate-700 border border-stone-200 text-[11px] font-semibold max-w-full min-w-0 break-all">
              <Database size={12} className="shrink-0" />
              <span className="min-w-0 break-all">{coverage.source_dataset_ids.join(', ') || 'AGMARKNET'}</span>
            </span>
          </div>
          <h3 className="text-base font-extrabold text-slate-900 break-words">
            Verified Historical Data Coverage vs. Forecast Eligibility
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600 bg-stone-50 border border-stone-200 rounded-xl px-3 py-2 self-start lg:self-auto min-w-0 max-w-full">
          <Calendar size={14} className="text-amber-600 shrink-0" />
          <span className="break-words">
            Observed range:{' '}
            <strong className="text-slate-900">
              {coverage.earliest_observation_date || 'N/A'} to {coverage.latest_observation_date || 'N/A'}
            </strong>
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 min-w-0">
        <div className="rounded-xl border border-stone-200 dark:border-slate-700 bg-stone-50/70 dark:bg-slate-800/80 p-3.5 min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 break-words">
            Verified Linked Series
          </p>
          <p className="text-2xl font-black text-slate-900 dark:text-white mt-1">
            {coverage.total_verified_linked_series.toLocaleString()}
          </p>
          <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 break-words">
            From {coverage.total_verified_linked_observations.toLocaleString()} verified observations
          </p>
        </div>

        <div className="rounded-xl border border-teal-200 dark:border-teal-500/35 bg-teal-50/60 dark:bg-teal-950/60 p-3.5 min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-wider text-teal-800 dark:text-teal-300 break-words">
            Eligible Series (h=1)
          </p>
          <p className="text-2xl font-black text-teal-900 dark:text-teal-200 mt-1">{eligibleH1}</p>
          <p className="text-xs text-teal-800 dark:text-teal-300 mt-1 break-words">
            {coverage.series_meeting_min_50_observations} series meet &gt;=50 observations
          </p>
        </div>

        <div className="rounded-xl border border-amber-200 dark:border-amber-500/35 bg-amber-50/70 dark:bg-amber-950/50 p-3.5 min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-wider text-amber-800 dark:text-amber-300 break-words">
            Insufficient Data (&lt;50 obs)
          </p>
          <p className="text-2xl font-black text-amber-900 dark:text-amber-200 mt-1">{insufficient}</p>
          <p className="text-xs text-amber-800 dark:text-amber-300 mt-1 break-words">
            Honest exclusion; no synthetic fill applied
          </p>
        </div>

        <div className="rounded-xl border border-rose-200 dark:border-rose-500/35 bg-rose-50/70 dark:bg-rose-950/50 p-3.5 min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-wider text-rose-800 dark:text-rose-300 break-words">
            Gap-Excluded (&gt;14d tail)
          </p>
          <p className="text-2xl font-black text-rose-900 dark:text-rose-200 mt-1">{gapExcluded}</p>
          <p className="text-xs text-rose-800 dark:text-rose-300 mt-1 break-words">
            Excluded at forecast origin to avoid stale bridging
          </p>
        </div>
      </div>

      {/* Per-horizon availability strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1 min-w-0">
        {[
          { key: 'h=1', label: 'h=1 step', data: h1, accent: 'border-indigo-200 dark:border-indigo-500/35 bg-indigo-50/40 dark:bg-indigo-950/45' },
          { key: 'h=3', label: 'h=3 steps', data: h3, accent: 'border-violet-200 dark:border-violet-500/35 bg-violet-50/40 dark:bg-violet-950/45' },
          { key: 'h=7', label: 'h=7 steps', data: h7, accent: 'border-amber-200 dark:border-amber-500/35 bg-amber-50/40 dark:bg-amber-950/45' },
        ].map((item) => (
          <div key={item.key} className={`rounded-xl border p-3 min-w-0 ${item.accent}`}>
            <div className="flex flex-wrap items-center justify-between gap-1.5 min-w-0">
              <span className="text-xs font-extrabold text-slate-900 dark:text-white flex items-center gap-1.5">
                <Layers size={13} className="text-slate-600 dark:text-slate-300 shrink-0" /> {item.label}
              </span>
              <span className="inline-flex items-center gap-1 text-xs font-bold text-teal-800 dark:text-teal-300">
                <CheckCircle2 size={12} className="shrink-0" /> {item.data.FORECAST_AVAILABLE ?? 0} forecastable
              </span>
            </div>
            <p className="text-[11px] text-slate-600 mt-1.5 break-words">
              Gap-excluded: <strong>{item.data.GAP_EXCLUSION ?? 0}</strong> &bull; Validation-gated:{' '}
              <strong>{item.data.INSUFFICIENT_VALIDATION_EVIDENCE ?? 0}</strong> &bull; Insufficient:{' '}
              <strong>{item.data.INSUFFICIENT_DATA ?? 0}</strong>
            </p>
          </div>
        ))}
      </div>

      <p className="text-xs text-slate-600 bg-stone-50 border border-stone-200 rounded-xl px-3.5 py-2.5 leading-relaxed">
        {coverage.forecast_availability_note}
      </p>
    </section>
  );
};

export default StatisticalCoverageSummary;
