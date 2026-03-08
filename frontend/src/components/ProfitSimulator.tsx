import React, { useState, useEffect, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Calculator, Wallet, BarChart3, TrendingUp, Truck, Package, IndianRupee } from 'lucide-react';

const ProfitSimulator: React.FC<{ initialCrop?: string, marketPrice?: number }> = ({ initialCrop = 'Wheat', marketPrice = 3800 }) => {
  const [area, setArea] = useState(10);
  const [yieldPerAcre, setYieldPerAcre] = useState(22);
  const [transportCost, setTransportCost] = useState(20000);
  
  const simulation = useMemo(() => {
    const totalProduction = area * yieldPerAcre;
    const totalRevenue = totalProduction * marketPrice;
    const totalProfit = totalRevenue - transportCost;
    
    return {
      totalProduction,
      totalRevenue,
      totalProfit
    };
  }, [area, yieldPerAcre, marketPrice, transportCost]);

  return (
    <div className="bg-white/5 backdrop-blur-3xl border border-emerald-500/20 rounded-[2.5rem] p-8 shadow-premium overflow-hidden transition-all hover:border-emerald-500/40">
      <div className="flex items-center gap-4 mb-8">
        <div className="w-12 h-12 bg-emerald-500/10 rounded-2xl flex items-center justify-center text-emerald-500 shadow-inner">
          <Calculator size={24} />
        </div>
        <div>
          <h3 className="text-2xl font-black text-white uppercase tracking-tight">Farmer Profit Simulator</h3>
          <p className="text-emerald-400/60 font-medium text-sm">Predict your seasonal returns for {initialCrop}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-12">
        {/* Controls */}
        <div className="space-y-8">
          <div className="p-6 rounded-4xl bg-slate-900/30 border border-white/5 space-y-6">
            <h4 className="text-[10px] font-black text-emerald-500 uppercase tracking-[0.2em] mb-4 flex items-center gap-2">
                <BarChart3 size={12} /> Optimization Parameters
            </h4>
            
            <div className="space-y-2">
                <div className="flex justify-between items-center text-xs font-black uppercase text-slate-400">
                    <label>Farm Area (Acres)</label>
                    <span className="text-emerald-500">{area} Acres</span>
                </div>
                <input 
                    type="range" min="1" max="100" value={area} 
                    onChange={(e) => setArea(Number(e.target.value))}
                    className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-emerald-500"
                />
            </div>

            <div className="space-y-2">
                <div className="flex justify-between items-center text-xs font-black uppercase text-slate-400">
                    <label>Yield Per Acre (Quintals)</label>
                    <span className="text-emerald-500">{yieldPerAcre} Qt/Acre</span>
                </div>
                <input 
                    type="range" min="1" max="50" value={yieldPerAcre} 
                    onChange={(e) => setYieldPerAcre(Number(e.target.value))}
                    className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-emerald-500"
                />
            </div>

            <div className="space-y-2">
                <div className="flex justify-between items-center text-xs font-black uppercase text-slate-400">
                    <label>Logistics & Transport Cost (₹)</label>
                    <span className="text-amber-500">₹{transportCost.toLocaleString()}</span>
                </div>
                <input 
                    type="range" min="1000" max="100000" step="1000" value={transportCost} 
                    onChange={(e) => setTransportCost(Number(e.target.value))}
                    className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-amber-500"
                />
            </div>
            
            <div className="pt-4 border-t border-white/5 flex items-center gap-4">
                <div className="p-3 bg-slate-900/80 rounded-2xl border border-white/5 flex gap-4 w-full">
                    <p className="text-[9px] font-black text-slate-500 uppercase tracking-widest flex items-center gap-1"><TrendingUp size={10} /> Market Spot Price</p>
                    <p className="text-emerald-500 font-extrabold text-xs ml-auto">₹{marketPrice}/Quintal</p>
                </div>
            </div>
          </div>
        </div>

        {/* Dynamic Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <SimulationCard 
                icon={<Package size={24} />} 
                label="Total Production" 
                value={`${simulation.totalProduction} Quintals`} 
                color="blue"
            />
            <SimulationCard 
                icon={<IndianRupee size={24} />} 
                label="Total Revenue" 
                value={`₹${simulation.totalRevenue.toLocaleString()}`} 
                color="emerald"
            />
            <SimulationCard 
                icon={<Truck size={24} />} 
                label="Overhead Costs" 
                value={`₹${transportCost.toLocaleString()}`} 
                color="amber"
            />
            <motion.div 
                layout
                className="col-span-1 md:col-span-2 p-8 rounded-4xl bg-linear-to-br from-emerald-500 to-emerald-900 shadow-premium group relative overflow-hidden"
            >
                <div className="absolute top-0 right-0 p-6 opacity-20 transform group-hover:scale-125 transition-transform">
                    <Wallet size={80} />
                </div>
                <p className="text-white/60 font-black uppercase text-xs tracking-[0.2em] mb-2 flex items-center gap-2">
                    <CheckCircleIcon size={14} /> Estimated Net Profit
                </p>
                <motion.h4 
                    key={simulation.totalProfit}
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    className="text-5xl font-black text-white"
                >
                    ₹{simulation.totalProfit.toLocaleString()}
                </motion.h4>
                <div className="mt-4 flex items-center gap-2">
                    <span className="text-[10px] bg-white/20 text-white px-2 py-1 rounded-md font-black uppercase tracking-widest">{initialCrop} Campaign</span>
                    <span className="text-[10px] text-emerald-200 font-extrabold ml-auto italic">Optimized Strategy Applied</span>
                </div>
            </motion.div>
        </div>
      </div>
    </div>
  );
};

const SimulationCard = ({ icon, label, value, color }: { icon: React.ReactNode, label: string, value: string, color: 'blue' | 'emerald' | 'amber' }) => {
    const colorClasses = {
        blue: 'text-blue-500 bg-blue-500/10 border-blue-500/20 shadow-blue-500/10',
        emerald: 'text-emerald-500 bg-emerald-500/10 border-emerald-500/20 shadow-emerald-500/10',
        amber: 'text-amber-500 bg-amber-500/10 border-amber-500/20 shadow-amber-500/10'
    };
    
    return (
        <motion.div 
            layout
            className={`p-6 rounded-4xl border ${colorClasses[color]} shadow-lg space-y-3 flex flex-col items-center text-center`}
        >
            <div className={`w-12 h-12 rounded-2xl flex items-center justify-center`}>
                {icon}
            </div>
            <div>
                <p className="text-[10px] font-black uppercase tracking-widest opacity-80 mb-1">{label}</p>
                <p className="text-xl font-black text-white">{value}</p>
            </div>
        </motion.div>
    );
};

const CheckCircleIcon = ({ size }: { size: number }) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
        <polyline points="22 4 12 14.01 9 11.01"></polyline>
    </svg>
);

export default ProfitSimulator;
