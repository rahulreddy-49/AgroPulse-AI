import React, { useState, useMemo } from 'react';
import { motion } from 'framer-motion';
import { Calculator, Wallet, BarChart3, TrendingUp, Truck, Package, IndianRupee, CheckCircle2, AlertTriangle } from 'lucide-react';
import { resolveMarketProvenance, type ProvenanceFields } from '../utils/provenance';
import { formatIndianNumber, formatInrCurrency } from '../utils/formatters';

const ProfitSimulator: React.FC<{
  initialCrop?: string;
  marketPrice?: number | null;
  priceProvenance?: ProvenanceFields | null;
  isDemo?: boolean;
}> = ({
  initialCrop = 'Wheat',
  marketPrice = 2500,
  priceProvenance,
  isDemo = false,
}) => {
  const [area, setArea] = useState(10);
  const [yieldPerAcre, setYieldPerAcre] = useState(20);
  const [transportCost, setTransportCost] = useState(18000);
  const hasMarketPrice = typeof marketPrice === 'number' && Number.isFinite(marketPrice) && marketPrice > 0;
  const effectivePrice = hasMarketPrice ? marketPrice : 2500;
  const provenance = resolveMarketProvenance(
    hasMarketPrice ? priceProvenance : null,
    isDemo || !hasMarketPrice
  );

  const simulation = useMemo(() => {
    const totalProduction = area * yieldPerAcre;
    const totalRevenue = totalProduction * effectivePrice;
    const totalProfit = totalRevenue - transportCost;
    return { totalProduction, totalRevenue, totalProfit };
  }, [area, yieldPerAcre, effectivePrice, transportCost]);

  return (
    <div className="glass border border-emerald-500/20 rounded-3xl p-8 shadow-premium max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 bg-emerald-500/15 rounded-2xl flex items-center justify-center text-emerald-500">
            <Calculator size={24} />
          </div>
          <div>
            <h3 className="text-2xl font-black uppercase tracking-tight">Farmer Profit Simulator</h3>
            <p className="text-emerald-500/80 font-medium text-sm">
              Illustrative arithmetic for {initialCrop} using {provenance.isSynthetic ? 'demo spot input' : 'price input'} of {formatInrCurrency(effectivePrice)}/quintal
            </p>
          </div>
        </div>
        <span className="px-3.5 py-1.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-500/15 text-amber-800 dark:text-amber-400 border border-amber-500/25">
          {provenance.label}
        </span>
      </div>

      <div className="mb-6 p-3.5 rounded-2xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/25 flex items-center gap-2.5 text-xs font-semibold text-amber-900 dark:text-amber-300">
        <AlertTriangle size={15} className="shrink-0 text-amber-600 dark:text-amber-400" />
        <span>
          Simulation input uses {provenance.label}. These figures are arithmetic illustrations only and not verified mandi prices, profit guarantees, or financial advice.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="p-6 rounded-3xl bg-slate-100/90 dark:bg-slate-900/40 border border-slate-200 dark:border-white/10 space-y-6">
          <h4 className="text-[10px] font-black text-emerald-700 dark:text-emerald-500 uppercase tracking-[0.2em] flex items-center gap-2">
            <BarChart3 size={12} /> Farm Parameters
          </h4>

          <div className="space-y-2">
            <div className="flex flex-wrap justify-between gap-2 text-xs font-black uppercase text-slate-600 dark:text-slate-400">
              <label htmlFor="profit-sim-area">Cultivated Area (Acres)</label>
              <span className="text-emerald-700 dark:text-emerald-400 shrink-0">{formatIndianNumber(area)} Acres</span>
            </div>
            <input
              id="profit-sim-area"
              name="cultivated_area_acres"
              type="range"
              min="1"
              max="100"
              value={area}
              onChange={(e) => setArea(Number(e.target.value))}
              className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg cursor-pointer accent-emerald-600"
            />
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap justify-between gap-2 text-xs font-black uppercase text-slate-600 dark:text-slate-400">
              <label htmlFor="profit-sim-yield">Expected Yield (Quintals / Acre)</label>
              <span className="text-emerald-700 dark:text-emerald-400 shrink-0">{formatIndianNumber(yieldPerAcre)} qtl/acre</span>
            </div>
            <input
              id="profit-sim-yield"
              name="expected_yield_qtl_per_acre"
              type="range"
              min="1"
              max="50"
              value={yieldPerAcre}
              onChange={(e) => setYieldPerAcre(Number(e.target.value))}
              className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg cursor-pointer accent-emerald-600"
            />
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap justify-between gap-2 text-xs font-black uppercase text-slate-600 dark:text-slate-400">
              <label htmlFor="profit-sim-overhead">Input &amp; Freight Overhead (₹)</label>
              <span className="text-amber-700 dark:text-amber-400 shrink-0">{formatInrCurrency(transportCost)}</span>
            </div>
            <input
              id="profit-sim-overhead"
              name="overhead_cost_inr"
              type="range"
              min="1000"
              max="200000"
              step="1000"
              value={transportCost}
              onChange={(e) => setTransportCost(Number(e.target.value))}
              className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg cursor-pointer accent-amber-500"
            />
          </div>

          <div className="p-3.5 bg-white dark:bg-slate-900/70 rounded-2xl border border-slate-200 dark:border-white/10 flex items-center justify-between text-xs gap-3">
            <span className="font-bold text-slate-600 dark:text-slate-400 uppercase flex items-center gap-1.5">
              <TrendingUp size={13} className="text-amber-600 dark:text-amber-400" />{' '}
              {provenance.isSynthetic ? 'Demo Spot Input' : 'Price Input'}
            </span>
            <span className="text-amber-700 dark:text-amber-400 font-black">{formatInrCurrency(effectivePrice)} / quintal</span>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="p-5 rounded-3xl border border-blue-200 dark:border-blue-500/20 bg-blue-50/90 dark:bg-blue-500/10 flex flex-col justify-between">
            <Package size={22} className="text-blue-600 dark:text-blue-400 mb-3" />
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-blue-700 dark:text-blue-300">Total Output</p>
              <p className="text-2xl font-black text-slate-900 dark:text-white mt-1">{formatIndianNumber(simulation.totalProduction)} qtl</p>
            </div>
          </div>

          <div className="p-5 rounded-3xl border border-emerald-200 dark:border-emerald-500/20 bg-emerald-50/90 dark:bg-emerald-500/10 flex flex-col justify-between">
            <IndianRupee size={22} className="text-emerald-600 dark:text-emerald-400 mb-3" />
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-emerald-700 dark:text-emerald-300">Gross Revenue</p>
              <p className="text-2xl font-black text-slate-900 dark:text-white mt-1">
                {formatInrCurrency(simulation.totalRevenue)}
              </p>
            </div>
          </div>

          <div className="p-5 rounded-3xl border border-amber-200 dark:border-amber-500/20 bg-amber-50/90 dark:bg-amber-500/10 sm:col-span-2 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Truck size={22} className="text-amber-600 dark:text-amber-400" />
              <div>
                <p className="text-[10px] font-black uppercase tracking-widest text-amber-800 dark:text-amber-300">Overhead Cost</p>
                <p className="text-lg font-black text-slate-900 dark:text-white">{formatInrCurrency(transportCost)}</p>
              </div>
            </div>
            <span className="text-xs font-bold text-slate-700 dark:text-slate-300">Logistics + Storage</span>
          </div>

          <motion.div
            layout
            className="sm:col-span-2 p-5 sm:p-6 rounded-3xl bg-linear-to-br from-emerald-500 to-emerald-800 shadow-premium relative overflow-hidden min-w-0"
          >
            <div className="hidden sm:block bottom-3 right-4 absolute opacity-15 pointer-events-none">
              <Wallet size={56} />
            </div>
            <p className="text-white/85 font-black uppercase text-xs tracking-wider mb-1 flex items-center gap-1.5 relative z-10 pr-2">
              <CheckCircle2 size={14} className="shrink-0" /> <span>Illustrative Net Result (Demo Calculation)</span>
            </p>
            <h4 className="text-3xl sm:text-4xl font-black text-white relative z-10 break-words [overflow-wrap:anywhere]">
              {formatInrCurrency(simulation.totalProfit)}
            </h4>
            <p className="text-[11px] text-white/75 font-medium mt-1.5">
              Calculated strictly from slider inputs and {provenance.sourceName} — no guaranteed profit.
            </p>
            <div className="mt-3 relative z-10">
              <a
                href="/farm-economics"
                className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 hover:bg-white/25 px-3 py-1.5 text-xs font-bold text-white transition-colors"
              >
                Open Full Farm Economics Planner →
              </a>
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  );
};

export default ProfitSimulator;
