import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { TrendingUp, ArrowRightLeft, MapPin, BadgePercent, ChevronRight, Scale, Truck, AlertTriangle, RefreshCcw } from 'lucide-react';
import { getMarketArbitrage } from '../api/service';
import { resolveMarketProvenance, type ArbitrageData } from '../utils/provenance';
import { formatInrCurrency, formatIndianNumber } from '../utils/formatters';
import CropSelector from './CropSelector';

interface ArbitragePanelProps {
  crop: string;
  onCropChange?: (crop: string) => void;
  isDarkMode?: boolean;
  verifiedCropStats?: Record<string, { obs: number; dates: number }>;
  benchmarkCropNames?: Set<string>;
  onViewMap?: () => void;
}

const ArbitragePanel: React.FC<ArbitragePanelProps> = ({
  crop,
  onCropChange,
  isDarkMode = true,
  verifiedCropStats,
  benchmarkCropNames,
  onViewMap,
}) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [selectedCrop, setSelectedCrop] = useState(crop);
  const [data, setData] = useState<ArbitrageData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef(0);

  useEffect(() => {
    setSelectedCrop(crop);
  }, [crop]);

  const handleSelectCrop = (nextCrop: string) => {
    setSelectedCrop(nextCrop);
    setData(null);
    setError(null);
    onCropChange?.(nextCrop);
  };

  const fetchArbitrage = useCallback(async (targetCrop: string) => {
    if (!targetCrop) return;
    const reqId = ++requestIdRef.current;
    setLoading(true);
    setError(null);
    setData(null);

    try {
      if (isDemo) {
        const seed = targetCrop.split('').reduce((acc, ch) => acc + ch.charCodeAt(0), 0);
        const base = 2400 + (seed % 18) * 180;
        const spread = 420 + (seed % 7) * 55;
        const transport = 123;
        const net = spread - transport;
        const roi = Number(((net / base) * 100).toFixed(1));
        if (requestIdRef.current !== reqId) return;
        setData({
          crop: targetCrop,
          buy_market: 'APMC Nashik (Lasalgaon)',
          buy_price: base,
          sell_market: 'APMC Mumbai (Vashi)',
          sell_price: base + spread,
          profit_margin: spread,
          estimated_transport: transport,
          net_profit: net,
          roi_percent: roi,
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
              sell_price: base + spread,
              gross_margin: spread,
              estimated_transport: transport,
              net_profit: net,
              roi_percent: roi,
              distance_km: 145,
            },
            {
              buy_market: 'APMC Indore',
              buy_price: base + 90,
              sell_market: 'APMC Bengaluru (Yeshwanthpur)',
              sell_price: base + spread - 70,
              gross_margin: spread - 160,
              estimated_transport: 125,
              net_profit: spread - 285,
              roi_percent: Number((((spread - 285) / (base + 90)) * 100).toFixed(1)),
              distance_km: 147,
            },
          ],
        });
      } else {
        const res = await getMarketArbitrage(targetCrop);
        if (requestIdRef.current !== reqId) return;
        setData(res);
      }
    } catch (err) {
      if (requestIdRef.current !== reqId) return;
      console.error('Arbitrage fetch error:', err);
      setData(null);
      setError(`Unable to load market arbitrage spread for ${targetCrop}. Please retry.`);
    } finally {
      if (requestIdRef.current === reqId) {
        setLoading(false);
      }
    }
  }, [isDemo]);

  useEffect(() => {
    void fetchArbitrage(selectedCrop);
  }, [selectedCrop, fetchArbitrage]);

  const activeData =
    data && data.crop?.toLowerCase() === selectedCrop.toLowerCase()
      ? data
      : data && data.crop
      ? data
      : null;
  const hasRoutes = Boolean(activeData && Array.isArray(activeData.opportunities) && activeData.opportunities.length > 0);
  const provenance = resolveMarketProvenance(activeData, isDemo);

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
                Simulated cross-mandi spread analysis net of estimated freight for {selectedCrop}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 min-w-0 w-full sm:w-auto">
            <div className="flex flex-col gap-1 w-full sm:w-64 min-w-0">
              <label
                htmlFor="arbitrage-crop-select"
                className="text-[10px] font-black uppercase tracking-widest text-slate-600 dark:text-slate-400"
              >
                Arbitrage Commodity
              </label>
              <CropSelector
                inputId="arbitrage-crop-select"
                name="arbitrage_crop"
                ariaLabel="Select commodity for market arbitrage"
                selectedCrop={selectedCrop}
                onChange={handleSelectCrop}
                isDarkMode={isDarkMode}
                verifiedCropStats={verifiedCropStats}
                benchmarkCropNames={benchmarkCropNames}
              />
            </div>

            <div
              className={`px-3 sm:px-4 py-1.5 rounded-full text-[10px] font-black uppercase tracking-wider border max-w-full whitespace-normal text-center leading-tight self-end ${
                provenance.isSynthetic
                  ? 'bg-amber-500/15 text-amber-800 dark:text-amber-400 border-amber-500/25'
                  : 'bg-emerald-500 text-white border-emerald-500'
              }`}
            >
              {provenance.label}
            </div>
          </div>
        </div>

        <div className="mb-6 p-3.5 rounded-2xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/25 flex items-center gap-2.5 text-xs font-bold text-amber-900 dark:text-amber-300">
          <AlertTriangle size={15} className="shrink-0 text-amber-600 dark:text-amber-400" />
          <span>{provenance.disclaimer}</span>
        </div>

        {loading ? (
          <div className="py-16 flex flex-col items-center justify-center gap-4">
            <div className="w-10 h-10 border-4 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <p className="text-emerald-700 dark:text-emerald-400 font-black uppercase text-xs tracking-widest">
              Scanning APMC Price Spreads for {selectedCrop}...
            </p>
          </div>
        ) : error ? (
          <div className="p-6 rounded-2xl bg-red-500/10 border border-red-500/25 text-center space-y-3">
            <p className="text-sm font-bold text-red-700 dark:text-red-300">{error}</p>
            <button
              type="button"
              onClick={() => void fetchArbitrage(selectedCrop)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-black uppercase tracking-wider cursor-pointer"
            >
              <RefreshCcw size={14} /> Retry Spread Check
            </button>
          </div>
        ) : !hasRoutes || !activeData ? (
          <div className="p-6 rounded-2xl bg-slate-100/90 dark:bg-slate-900/50 border border-slate-200 dark:border-white/10 text-center space-y-2">
            <p className="text-sm font-black text-slate-900 dark:text-white">
              No arbitrage spread routes available for {selectedCrop}
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Select another commodity above to compare simulated cross-mandi transport spreads.
            </p>
          </div>
        ) : (
          <AnimatePresence mode="wait">
            <motion.div
              key={activeData.crop}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center"
            >
              <div className="p-4 sm:p-6 bg-slate-100/90 dark:bg-slate-900/60 rounded-3xl border border-slate-200 dark:border-white/10 space-y-2 relative overflow-hidden min-w-0">
                <div className="absolute top-0 left-0 w-1 h-full bg-emerald-500" />
                <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-[10px] font-black uppercase tracking-widest">
                  <MapPin size={12} className="shrink-0" /> Source Market
                </div>
                <h4 className="text-base sm:text-lg font-black text-slate-900 dark:text-white break-words leading-snug">{activeData.buy_market}</h4>
                <p className="text-2xl sm:text-3xl font-black text-slate-900 dark:text-white">{formatInrCurrency(activeData.buy_price)}</p>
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
                    {formatInrCurrency(activeData.net_profit)}
                  </p>
                  <p className="text-slate-600 dark:text-slate-400 text-[11px] font-semibold mt-0.5">
                    Gross {formatInrCurrency(activeData.profit_margin)} − Est. Freight {formatInrCurrency(activeData.estimated_transport)} ({formatIndianNumber(activeData.distance_km)} km)
                  </p>
                </div>
              </div>

              <div className="p-4 sm:p-6 bg-slate-100/90 dark:bg-slate-900/60 rounded-3xl border border-slate-200 dark:border-white/10 space-y-2 relative overflow-hidden min-w-0">
                <div className="absolute top-0 right-0 w-1 h-full bg-amber-500" />
                <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-[10px] font-black uppercase tracking-widest">
                  <TrendingUp size={12} className="shrink-0" /> Destination Market
                </div>
                <h4 className="text-base sm:text-lg font-black text-slate-900 dark:text-white break-words leading-snug">{activeData.sell_market}</h4>
                <p className="text-2xl sm:text-3xl font-black text-amber-700 dark:text-amber-400">{formatInrCurrency(activeData.sell_price)}</p>
                <p className="text-[11px] text-amber-700 dark:text-amber-400 font-bold">Simulated High Hub / qtl</p>
              </div>
            </motion.div>
          </AnimatePresence>
        )}

        {!loading && !error && hasRoutes && activeData && (
          <div className="mt-8 flex flex-wrap gap-4 items-center justify-between pt-6 border-t border-slate-200 dark:border-white/10">
            <div className="flex flex-wrap items-center gap-6">
              <div className="flex items-center gap-2">
                <BadgePercent size={15} className="text-emerald-600 dark:text-emerald-500" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  +{activeData.roi_percent}% Net ROI
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Truck size={15} className="text-sky-600 dark:text-sky-400" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  {formatIndianNumber(activeData.distance_km)} km Corridor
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
                type="button"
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
      {!loading && !error && activeData?.opportunities && activeData.opportunities.length > 1 && (
        <div className="glass rounded-3xl p-4 sm:p-6 border border-slate-200 dark:border-white/10 min-w-0">
          <h4 className="text-xs font-black uppercase tracking-widest text-slate-600 dark:text-slate-400 mb-4">
            Alternative Regional Mandi Routes ({activeData.crop || selectedCrop})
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
                {activeData.opportunities.map((opp, idx) => (
                  <tr key={idx} className="font-semibold text-slate-800 dark:text-slate-100">
                    <td className="py-3 pr-4">
                      {opp.buy_market} <span className="text-slate-500 dark:text-slate-400 text-xs">({formatInrCurrency(opp.buy_price)})</span>
                    </td>
                    <td className="py-3 pr-4">
                      {opp.sell_market} <span className="text-amber-700 dark:text-amber-400 text-xs">({formatInrCurrency(opp.sell_price)})</span>
                    </td>
                    <td className="py-3 pr-4 text-slate-600 dark:text-slate-300">{formatIndianNumber(opp.distance_km)} km</td>
                    <td className="py-3 pr-4 text-slate-600 dark:text-slate-300">{formatInrCurrency(opp.estimated_transport)}</td>
                    <td className="py-3 pr-4 text-emerald-700 dark:text-emerald-400 font-black">{formatInrCurrency(opp.net_profit)}</td>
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
