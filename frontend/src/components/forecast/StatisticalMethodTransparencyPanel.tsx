import React from 'react';
import { BookOpen, Info, Scale } from 'lucide-react';
import { METHOD_META } from '../../utils/statisticalForecastHelpers';

export const StatisticalMethodTransparencyPanel: React.FC = () => {
  return (
    <section
      aria-label="Statistical forecasting method transparency"
      className="bg-white border border-stone-200 rounded-2xl p-5 shadow-sm space-y-4"
    >
      <div className="flex items-center gap-2">
        <div className="p-2 rounded-xl bg-violet-50 text-violet-700 border border-violet-200">
          <BookOpen size={16} />
        </div>
        <div>
          <h3 className="text-sm font-extrabold text-slate-900">
            Method Transparency &amp; Walk-Forward Selection Rules
          </h3>
          <p className="text-xs text-slate-600">
            Candidate baseline models compared strictly on past-only observations per market series and horizon.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-1.5">
          <h4 className="text-xs font-extrabold text-indigo-950">{METHOD_META.naive_last.title}</h4>
          <p className="text-xs text-slate-700 leading-relaxed">{METHOD_META.naive_last.description}</p>
        </div>

        <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-4 space-y-1.5">
          <h4 className="text-xs font-extrabold text-amber-950">{METHOD_META.rolling_mean_3.title}</h4>
          <p className="text-xs text-slate-700 leading-relaxed">{METHOD_META.rolling_mean_3.description}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-xs text-slate-700">
        <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5 flex items-start gap-2.5">
          <Scale size={15} className="text-slate-700 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-bold text-slate-900">Series- and Horizon-Specific Selection</p>
            <p className="leading-relaxed">
              Method selection is specific to the selected market series and observation-step horizon, using strictly
              past-only walk-forward validation. Neither baseline is universally best. If the relative MAE difference is
              below 1%, the service falls back conservatively to <code className="font-mono">naive_last</code>.
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5 flex items-start gap-2.5">
          <Info size={15} className="text-amber-700 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-bold text-slate-900">Separation from Synthetic ML Demo</p>
            <p className="leading-relaxed">
              This panel reads exclusively verified official AGMARKNET SQLite records and does not invoke legacy
              synthetic Random Forest predictions or FAOSTAT datasets.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
};

export default StatisticalMethodTransparencyPanel;
