import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { TrendingUp, ArrowRightLeft, MapPin, BadgePercent, ChevronRight, Scale } from 'lucide-react';
import axios from 'axios';

interface ArbitrageData {
  crop: string;
  buy_market: string;
  buy_price: number;
  sell_market: string;
  sell_price: number;
  profit_margin: number;
}

const ArbitragePanel: React.FC<{ crop: string }> = ({ crop }) => {
  const [data, setData] = useState<ArbitrageData | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const fetchArbitrage = async () => {
      setLoading(true);
      try {
        const response = await axios.get(`http://localhost:8000/api/ai/market-arbitrage?crop=${crop}`);
        setData(response.data);
      } catch (err) {
        console.error("Arbitrage fetch error:", err);
      } finally {
        setLoading(false);
      }
    };
    if (crop) fetchArbitrage();
  }, [crop]);

  if (loading) return (
    <div className="bg-white/5 backdrop-blur-3xl border border-emerald-500/20 rounded-[2.5rem] p-8 h-80 flex items-center justify-center">
      <div className="flex flex-col items-center gap-4">
        <div className="w-12 h-12 border-4 border-emerald-500 border-t-transparent rounded-full animate-spin"></div>
        <p className="text-emerald-400 font-black uppercase text-xs tracking-widest">Scanning Markets...</p>
      </div>
    </div>
  );

  return (
    <div className="bg-white/5 backdrop-blur-3xl border border-emerald-500/20 rounded-[2.5rem] p-8 shadow-premium overflow-hidden transition-all hover:border-emerald-500/40">
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 bg-emerald-500/10 rounded-2xl flex items-center justify-center text-emerald-500 shadow-inner">
            <TrendingUp size={24} />
          </div>
          <div>
            <h3 className="text-2xl font-black text-white uppercase tracking-tight">Market Arbitrage Finder</h3>
            <p className="text-emerald-400/60 font-medium text-sm">Real-time price gap exploitation for {crop}</p>
          </div>
        </div>
        <div className="bg-emerald-500 text-white px-4 py-1.5 rounded-full text-[10px] font-black uppercase tracking-widest animate-pulse">
            Live Opportunity
        </div>
      </div>

      <AnimatePresence mode="wait">
        {data && (
          <motion.div 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center"
          >
            {/* Buy Market */}
            <div className="p-6 bg-slate-900/50 rounded-4xl border border-white/5 space-y-3 relative group overflow-hidden">
                <div className="absolute top-0 left-0 w-1 h-full bg-emerald-500" />
                <div className="flex items-center gap-2 text-slate-400 text-[10px] font-black uppercase tracking-widest">
                    <MapPin size={12} /> Source Market
                </div>
                <h4 className="text-xl font-black text-white truncate">{data.buy_market}</h4>
                <p className="text-4xl font-black text-white">₹{data.buy_price.toLocaleString()}</p>
                <div className="text-[10px] text-emerald-500 font-black uppercase tracking-widest italic opacity-0 group-hover:opacity-100 transition-opacity">
                    Lowest Regional Price
                </div>
            </div>

            {/* Transition Arrow */}
            <div className="flex flex-col items-center justify-center gap-4">
                <div className="w-16 h-16 bg-emerald-500/10 rounded-full flex items-center justify-center text-emerald-500 shadow-premium border border-emerald-500/20">
                    <ArrowRightLeft size={32} />
                </div>
                <div className="text-center group cursor-pointer">
                    <p className="text-emerald-400 font-bold uppercase text-[9px] tracking-widest mb-1">Profit Potential</p>
                    <p className="text-3xl font-black text-white group-hover:text-emerald-500 transition-colors">₹{data.profit_margin.toLocaleString()}</p>
                    <p className="text-slate-500 text-[10px] font-bold uppercase mt-1">Net Gap Per Quintal</p>
                </div>
            </div>

            {/* Sell Market */}
            <div className="p-6 bg-slate-900/50 rounded-4xl border border-white/5 space-y-3 relative group overflow-hidden">
                <div className="absolute top-0 right-0 w-1 h-full bg-amber-500" />
                <div className="flex items-center gap-2 text-slate-400 text-[10px] font-black uppercase tracking-widest">
                    <TrendingUp size={12} /> Target Market
                </div>
                <h4 className="text-xl font-black text-white truncate">{data.sell_market}</h4>
                <p className="text-4xl font-black text-amber-500">₹{data.sell_price.toLocaleString()}</p>
                <div className="text-[10px] text-amber-500 font-black uppercase tracking-widest italic opacity-0 group-hover:opacity-100 transition-opacity text-right">
                    Highest Regional Demand
                </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="mt-8 flex flex-wrap gap-4 items-center justify-between pt-6 border-t border-white/5">
        <div className="flex items-center gap-6">
            <div className="flex items-center gap-2">
                <BadgePercent size={14} className="text-emerald-500" />
                <span className="text-[10px] font-black text-white uppercase tracking-widest">+14.2% ROI Expected</span>
            </div>
            <div className="flex items-center gap-2">
                <Scale size={14} className="text-blue-500" />
                <span className="text-[10px] font-black text-white uppercase tracking-widest">Volume Adjusted</span>
            </div>
        </div>
        <button className="flex items-center gap-2 text-emerald-400 hover:text-emerald-300 font-black uppercase text-[10px] tracking-widest group transition-all">
            View Logistics Map <ChevronRight size={14} className="group-hover:translate-x-1 transition-transform" />
        </button>
      </div>
    </div>
  );
};

export default ArbitragePanel;
