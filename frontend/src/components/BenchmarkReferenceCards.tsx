import React, { useEffect, useMemo, useState } from 'react';
import { Globe, Info, Loader2 } from 'lucide-react';
import {
  fetchInternationalBenchmarks,
  type InternationalBenchmarkItem,
} from '../api/service';

interface BenchmarkReferenceCardsProps {
  cropName: string;
  canonicalCropId?: string | null;
}

const SOURCE_LABELS: Record<string, string> = {
  global_worldbank_pink_sheet: 'World Bank Pink Sheet',
  global_ec_agrifood_cereal_prices: 'EC Agri-Food Cereal Prices',
};

function resolveCanonicalCropKey(cropName: string, canonicalCropId?: string | null): string {
  if (canonicalCropId && canonicalCropId.trim()) return canonicalCropId.trim().toLowerCase();
  const base = cropName.split('/')[0].trim().toLowerCase();
  if (base === 'corn') return 'maize';
  if (base === 'paddy') return 'rice';
  return base.replace(/[^a-z0-9]+/g, '_');
}

export const BenchmarkReferenceCards: React.FC<BenchmarkReferenceCardsProps> = ({
  cropName,
  canonicalCropId,
}) => {
  const cropKey = resolveCanonicalCropKey(cropName, canonicalCropId);
  const [items, setItems] = useState<InternationalBenchmarkItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!cropKey) {
      setItems([]);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    Promise.all([
      fetchInternationalBenchmarks(cropKey, 20, controller.signal, 'global_worldbank_pink_sheet'),
      fetchInternationalBenchmarks(cropKey, 20, controller.signal, 'global_ec_agrifood_cereal_prices'),
    ])
      .then(([wbRes, ecRes]) => {
        if (!controller.signal.aborted) {
          setItems([...(wbRes?.items || []), ...(ecRes?.items || [])]);
        }
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && err?.name !== 'CanceledError') {
          setItems([]);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [cropKey]);

  const latestBySeries = useMemo(() => {
    const picked: InternationalBenchmarkItem[] = [];
    const perSourceCount = new Map<string, number>();
    const seen = new Set<string>();
    const sorted = [...items].sort((a, b) =>
      b.observation_end_date.localeCompare(a.observation_end_date)
    );
    // Pass 1: up to 2 distinct series per source so one source never crowds out the other
    for (const row of sorted) {
      const key = `${row.source_id}|${row.original_product_name}|${row.measurement_unit}`;
      const srcCount = perSourceCount.get(row.source_id) || 0;
      if (!seen.has(key) && srcCount < 2) {
        seen.add(key);
        perSourceCount.set(row.source_id, srcCount + 1);
        picked.push(row);
      }
    }
    // Pass 2: fill up to 4 cards if a crop only exists in a single source (e.g., Rice in World Bank)
    for (const row of sorted) {
      if (picked.length >= 4) break;
      const key = `${row.source_id}|${row.original_product_name}|${row.measurement_unit}`;
      if (!seen.has(key)) {
        seen.add(key);
        picked.push(row);
      }
    }
    return picked.slice(0, 4);
  }, [items]);

  return (
    <div className="glass p-4 sm:p-6 rounded-3xl border border-sky-500/20 shadow-premium space-y-4 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2.5 min-w-0">
        <div className="flex items-start sm:items-center gap-2.5 min-w-[200px] flex-1">
          <div className="w-8 h-8 rounded-xl bg-sky-500/15 text-sky-600 dark:text-sky-400 flex items-center justify-center shrink-0">
            <Globe size={16} />
          </div>
          <div className="min-w-0 flex-1">
            <h4 className="text-xs font-black uppercase tracking-wider text-slate-900 dark:text-white break-words">
              International Reference Benchmarks ({cropName})
            </h4>
            <p className="text-[11px] text-slate-600 dark:text-slate-400 break-words">
              Original currency and units preserved (never converted or mixed into INR/quintal mandi prices)
            </p>
          </div>
        </div>
        <span className="px-2.5 py-1 rounded-full bg-sky-500/10 border border-sky-500/25 text-[10px] font-bold text-sky-700 dark:text-sky-300 uppercase max-w-full whitespace-normal leading-tight">
          World Bank &amp; EC Agri-Food
        </span>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 py-3">
          <Loader2 size={14} className="animate-spin text-sky-500" />
          Checking matched international benchmarks...
        </div>
      ) : latestBySeries.length === 0 ? (
        <div className="p-3.5 rounded-2xl bg-slate-100/80 dark:bg-slate-900/50 border border-slate-200 dark:border-white/10 text-xs text-slate-600 dark:text-slate-300 flex items-start gap-2">
          <Info size={14} className="text-slate-500 shrink-0 mt-0.5" />
          <span>
            No matched World Bank Pink Sheet or EC Agri-Food benchmark series exists for{' '}
            <strong>{cropName}</strong> ({cropKey}). Try Wheat, Rice, Maize, Soybean, or Groundnut to inspect global benchmarks.
          </span>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {latestBySeries.map((bm) => (
            <div
              key={`${bm.source_id}_${bm.series_code}_${bm.id}`}
              className="p-4 rounded-2xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-black uppercase tracking-wider text-sky-700 dark:text-sky-400">
                  {SOURCE_LABELS[bm.source_id] || bm.source_id}
                </span>
                <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20 text-[9px] font-bold">
                  {bm.mapping_status}
                </span>
              </div>
              <p className="text-sm font-black text-slate-900 dark:text-white truncate">
                {bm.original_product_name}
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-xl font-black text-slate-900 dark:text-white">
                  {bm.price_value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </span>
                <span className="text-xs font-bold text-amber-700 dark:text-amber-400">
                  {bm.measurement_unit} ({bm.currency})
                </span>
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">
                Period: <strong>{bm.reference_period}</strong> • Ended {bm.observation_end_date}
                {bm.country_code && bm.country_code !== 'GLOBAL' ? ` • ${bm.country_code}` : ''}
                {bm.market_name ? ` (${bm.market_name})` : ''}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default BenchmarkReferenceCards;
