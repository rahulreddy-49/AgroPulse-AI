import React, { useState, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { TrendingUp, ArrowRightLeft, MapPin, BadgePercent, ChevronRight, Scale, Truck, AlertTriangle } from 'lucide-react';
import { getMarketArbitrage } from '../api/service';
import { resolveMarketProvenance, type ArbitrageData } from '../utils/provenance';

const ArbitragePanel: React.FC<{ crop: string; onViewMap?: () => void }> = ({ crop, onViewMap }) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [data, setData] = useState<ArbitrageData | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const fetchArbitrage = async () => {
      setLoading(true);
      try {
        if (isDemo) {
          const base = 3100;
          setData({
            crop,
            buy_market: 'APMC Nashik (Lasalgaon)',
            buy_price: base,
            sell_market: 'APMC Mumbai (Vashi)',
            sell_price: base + 560,
            profit_margin: 560,
            estimated_transport: 123,
            net_profit: 437,
            roi_percent: 14.1,
            distance_km: 145,
            data_classification: 'SYNTHETIC_DEMO_DATA',
            source_name: 'AgroPulse Demo Mode Arbitrage Simulator',
            as_of_date: null,
            is_synthetic: true,
            disclaimer: 'Synthetic Demo Data — Not Real Market Prices. Offline demo arbitrage spread.',
            opportunities: [
              {
                buy_market: 'APMC Nashik (Lasalgaon)',
                buy_price: base,
                sell_market: 'APMC Mumbai (Vashi)',
                sell_price: base + 560,
                gross_margin: 560,
                estimated_transport: 123,
                net_profit: 437,
                roi_percent: 14.1,
                distance_km: 145,
              },
              {
                buy_market: 'APMC Indore',
                buy_price: base + 90,
                sell_market: 'APMC Bengaluru (Yeshwanthpur)',
                sell_price: base + 470,
                gross_margin: 380,
                estimated_transport: 125,
                net_profit: 255,
                roi_percent: 8.0,
                distance_km: 147,
              },
            ],
          });
        } else {
          const res = await getMarketArbitrage(crop);
          setData(res);
        }
      } catch (err) {
        console.error('Arbitrage fetch error:', err);
      } finally {
        setLoading(false);
      }
    };
    if (crop) fetchArbitrage();
  }, [crop, isDemo]);

  if (loading) {
    return (
      <div className="glass border border-emerald-500/20 rounded-3xl p-8 h-80 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="w-10 h-10 border-4 border-emerald-500 border-t-transparent rounded-full animate-spin" />
          <p className="text-emerald-400 font-black uppercase text-xs tracking-widest">
            Scanning APMC Price Spreads...
          </p>
        </div>
      </div>
    );
  }

  const provenance = resolveMarketProvenance(data, isDemo);

  return (
    <div className="space-y-6 sm:space-y-8 min-w-0">
      <div className="glass border border-emerald-500/20 rounded-3xl p-4 sm:p-6 lg:p-8 shadow-premium min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-3 sm:gap-4 mb-6 min-w-0">
          <div className="flex items-center gap-3 sm:gap-4 min-w-[210px] flex-1">
            <div className="w-11 h-11 sm:w-12 sm:h-12 bg-emerald-500/15 rounded-2xl flex items-center justify-center text-emerald-500 shrink-0">
              <TrendingUp size={22} />
            </div>
            <div className="min-w-0 flex-1">
              <h3 className="text-lg sm:text-2xl font-black uppercase tracking-tight break-words">Market Arbitrage Finder</h3>
              <p className="text-emerald-500/80 font-medium text-xs sm:text-sm break-words">
                Simulated cross-mandi spread analysis net of estimated freight for {crop}
              </p>
            </div>
          </div>
          <div
            className={`px-3 sm:px-4 py-1.5 rounded-full text-[10px] font-black uppercase tracking-wider border max-w-full whitespace-normal text-center leading-tight ${
              provenance.isSynthetic
                ? 'bg-amber-500/15 text-amber-800 dark:text-amber-400 border-amber-500/25'
                : 'bg-emerald-500 text-white border-emerald-500'
            }`}
          >
            {provenance.label}
          </div>
        </div>

        <div className="mb-6 p-3.5 rounded-2xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/25 flex items-center gap-2.5 text-xs font-bold text-amber-900 dark:text-amber-300">
          <AlertTriangle size={15} className="shrink-0 text-amber-600 dark:text-amber-400" />
          <span>{provenance.disclaimer}</span>
        </div>

        <AnimatePresence mode="wait">
          {data && (
            <motion.div
              key={data.crop}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center"
            >
              <div className="p-4 sm:p-6 bg-slate-100/90 dark:bg-slate-900/60 rounded-3xl border border-slate-200 dark:border-white/10 space-y-2 relative overflow-hidden min-w-0">
                <div className="absolute top-0 left-0 w-1 h-full bg-emerald-500" />
                <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-[10px] font-black uppercase tracking-widest">
                  <MapPin size={12} className="shrink-0" /> Source Market
                </div>
                <h4 className="text-base sm:text-lg font-black text-slate-900 dark:text-white break-words leading-snug">{data.buy_market}</h4>
                <p className="text-2xl sm:text-3xl font-black text-slate-900 dark:text-white">₹{data.buy_price.toLocaleString()}</p>
                <p className="text-[11px] text-amber-700 dark:text-amber-400 font-bold">Simulated Low Hub / qtl</p>
              </div>

              <div className="flex flex-col items-center justify-center gap-3 text-center">
                <div className="w-14 h-14 bg-emerald-500/15 rounded-full flex items-center justify-center text-emerald-600 dark:text-emerald-500 border border-emerald-500/30">
                  <ArrowRightLeft size={26} />
                </div>
                <div>
                  <p className="text-emerald-700 dark:text-emerald-400 font-bold uppercase text-[10px] tracking-widest">
                    Simulated Net Spread
                  </p>
                  <p className="text-3xl font-black text-emerald-700 dark:text-emerald-400">
                    ₹{data.net_profit.toLocaleString()}
                  </p>
                  <p className="text-slate-600 dark:text-slate-400 text-[11px] font-semibold mt-0.5">
                    Gross ₹{data.profit_margin.toLocaleString()} − Est. Freight ₹{data.estimated_transport.toLocaleString()} ({data.distance_km} km)
                  </p>
                </div>
              </div>

              <div className="p-4 sm:p-6 bg-slate-100/90 dark:bg-slate-900/60 rounded-3xl border border-slate-200 dark:border-white/10 space-y-2 relative overflow-hidden min-w-0">
                <div className="absolute top-0 right-0 w-1 h-full bg-amber-500" />
                <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-[10px] font-black uppercase tracking-widest">
                  <TrendingUp size={12} className="shrink-0" /> Destination Market
                </div>
                <h4 className="text-base sm:text-lg font-black text-slate-900 dark:text-white break-words leading-snug">{data.sell_market}</h4>
                <p className="text-2xl sm:text-3xl font-black text-amber-700 dark:text-amber-400">₹{data.sell_price.toLocaleString()}</p>
                <p className="text-[11px] text-amber-700 dark:text-amber-400 font-bold">Simulated High Hub / qtl</p>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {data && (
          <div className="mt-8 flex flex-wrap gap-4 items-center justify-between pt-6 border-t border-slate-200 dark:border-white/10">
            <div className="flex flex-wrap items-center gap-6">
              <div className="flex items-center gap-2">
                <BadgePercent size={15} className="text-emerald-600 dark:text-emerald-500" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  +{data.roi_percent}% Net ROI
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Truck size={15} className="text-sky-600 dark:text-sky-400" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  {data.distance_km} km Corridor
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Scale size={15} className="text-amber-600 dark:text-amber-400" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  Freight Adjusted
                </span>
              </div>
            </div>
            {onViewMap && (
              <button
                onClick={onViewMap}
                className="flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400 hover:text-emerald-600 dark:hover:text-emerald-300 font-black uppercase text-xs tracking-wider group cursor-pointer"
              >
                View Logistics Map{' '}
                <ChevronRight size={15} className="group-hover:translate-x-1 transition-transform" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Additional Routes Table */}
      {data?.opportunities && data.opportunities.length > 1 && (
        <div className="glass rounded-3xl p-4 sm:p-6 border border-slate-200 dark:border-white/10 min-w-0">
          <h4 className="text-xs font-black uppercase tracking-widest text-slate-600 dark:text-slate-400 mb-4">
            Alternative Regional Mandi Routes ({crop})
          </h4>
          <div className="overflow-x-auto w-full">
            <table className="w-full min-w-[540px] text-left text-sm">
              <thead>
                <tr className="text-[10px] uppercase tracking-wider text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-white/10">
                  <th className="py-3 pr-4">Buy Hub</th>
                  <th className="py-3 pr-4">Sell Hub</th>
                  <th className="py-3 pr-4">Distance</th>
                  <th className="py-3 pr-4">Freight</th>
                  <th className="py-3 pr-4">Net Margin / qtl</th>
                  <th className="py-3">ROI</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-white/5">
                {data.opportunities.map((opp, idx) => (
                  <tr key={idx} className="font-semibold text-slate-800 dark:text-slate-100">
                    <td className="py-3 pr-4">
                      {opp.buy_market} <span className="text-slate-500 dark:text-slate-400 text-xs">(₹{opp.buy_price.toLocaleString()})</span>
                    </td>
                    <td className="py-3 pr-4">
                      {opp.sell_market} <span className="text-amber-700 dark:text-amber-400 text-xs">(₹{opp.sell_price.toLocaleString()})</span>
                    </td>
                    <td className="py-3 pr-4 text-slate-600 dark:text-slate-300">{opp.distance_km} km</td>
                    <td className="py-3 pr-4 text-slate-600 dark:text-slate-300">₹{opp.estimated_transport.toLocaleString()}</td>
                    <td className="py-3 pr-4 text-emerald-700 dark:text-emerald-400 font-black">₹{opp.net_profit.toLocaleString()}</td>
                    <td className="py-3 text-emerald-700 dark:text-emerald-400 font-black">+{opp.roi_percent}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

export default ArbitragePanel;
