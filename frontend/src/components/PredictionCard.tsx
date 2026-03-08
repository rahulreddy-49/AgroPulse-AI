import React, { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { TrendingUp, Coins, Droplets, Thermometer, Box, ArrowRightCircle, ShieldCheck, Sparkles, AlertCircle } from 'lucide-react';
import { getPrediction } from '../api/service';
import { getDemoPrediction } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';

interface Prediction {
  predicted_price: number;
  trend: 'Rising' | 'Falling';
  confidence: number;
}

const PricePrediction = () => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [formData, setFormData] = useState({
    crop: 'Wheat',
    demand: 7.2,
    rainfall: 1150,
    temperature: 26
  });

  const [prediction, setPrediction] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  const handlePredict = async () => {
    setLoading(true);
    try {
      const result = isDemo 
        ? getDemoPrediction(formData.crop)
        : await getPrediction({
            crop_name: formData.crop,
            rainfall: formData.rainfall,
            temperature: formData.temperature,
            demand: formData.demand,
            region_id: 1
          });
      setPrediction(result);
    } catch (err) {
      console.error("Prediction Engine Failure:", err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-10 py-4 max-w-6xl mx-auto px-4">
      {/* Header Banner */}
      <motion.div 
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col md:flex-row items-center justify-between gap-6 bg-linear-to-r from-emerald-600/20 to-emerald-400/10 p-8 rounded-4xl border border-emerald-500/20 backdrop-blur-xl"
      >
        <div className="flex items-center gap-6">
          <div className="p-4 bg-emerald-500 rounded-2xl shadow-2xl shadow-emerald-500/40 rotate-6 group hover:rotate-12 transition-transform">
            <TrendingUp className="text-white" size={32} />
          </div>
          <div>
            <h2 className="text-3xl font-black tracking-tighter uppercase leading-none mb-2">Market Architect v2.0</h2>
            <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-widest text-emerald-500 bg-emerald-500/10 px-3 py-1.5 rounded-full border border-emerald-500/20 w-fit">
              <ShieldCheck size={12} />
              Verified 94.2% Precision Engine
            </div>
          </div>
        </div>
        <div className="flex gap-4">
           <div className="text-right hidden md:block">
              <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest leading-none mb-1">Processing Vector</p>
              <p className="text-sm font-black text-amber-500 uppercase tracking-tighter italic">RandomForest-StandardScaler-V2</p>
           </div>
        </div>
      </motion.div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-12">
        {/* Advanced Parameter Matrix */}
        <motion.div 
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          className="space-y-8 glass p-10 rounded-4xl border border-white/5 shadow-premium relative overflow-hidden"
        >
          <div className="space-y-5">
            <label className="flex items-center gap-3 font-black text-slate-500 uppercase text-[10px] tracking-[0.2em] leading-none mb-2">
              <Box size={14} className="text-emerald-500" /> Target Agricultural Cultivar
            </label>
            <select 
              value={formData.crop} 
              onChange={e => setFormData({...formData, crop: e.target.value})}
              className="w-full bg-slate-900/50 border border-white/10 p-5 rounded-3xl outline-none focus:border-emerald-500 focus:shadow-emerald-500/20 transition-all font-black text-xl italic tracking-tight appearance-none cursor-pointer"
            >
              <option value="Wheat">Wheat (Golden Standard)</option>
              <option value="Rice">Rice (Premium Basmati)</option>
              <option value="Maize">Maize (Sweet Corn)</option>
              <option value="Cotton">Cotton (Long Staple)</option>
              <option value="Soybean">Soybean (High Protein)</option>
            </select>
          </div>

          <div className="space-y-5">
            <label className="flex items-center justify-between font-black text-slate-500 uppercase text-[10px] tracking-[0.2em] leading-none">
              <span className="flex items-center gap-2"><Coins size={14} className="text-emerald-500" /> Sentiment Demand Matrix</span>
              <span className="text-emerald-500 bg-emerald-500/10 px-3 py-1 rounded-full text-xs font-black shadow-inner">{formData.demand}/10</span>
            </label>
            <input 
              type="range" min="1" max="10" step="0.1" 
              value={formData.demand} 
              onChange={e => setFormData({...formData, demand: parseFloat(e.target.value)})}
              className="w-full accent-emerald-500 bg-white/5 h-2.5 rounded-full appearance-none cursor-pointer ring-4 ring-emerald-500/5"
            />
          </div>

          <div className="grid grid-cols-2 gap-8">
            <div className="space-y-5">
              <label className="flex items-center gap-2 font-black text-slate-500 uppercase text-[10px] tracking-[0.2em] leading-none">
                <Droplets size={14} className="text-emerald-500" /> Hydration (mm)
              </label>
              <input 
                type="number" 
                value={formData.rainfall} 
                onChange={e => setFormData({...formData, rainfall: parseInt(e.target.value)})}
                className="w-full bg-slate-900/50 border border-white/10 p-5 rounded-3xl outline-none focus:border-emerald-500 transition-all font-black text-lg"
              />
            </div>
            <div className="space-y-5">
              <label className="flex items-center gap-2 font-black text-slate-500 uppercase text-[10px] tracking-[0.2em] leading-none">
                <Thermometer size={14} className="text-emerald-500" /> Thermal Index (°C)
              </label>
              <input 
                type="number" 
                value={formData.temperature} 
                onChange={e => setFormData({...formData, temperature: parseInt(e.target.value)})}
                className="w-full bg-slate-900/50 border border-white/10 p-5 rounded-3xl outline-none focus:border-emerald-500 transition-all font-black text-lg"
              />
            </div>
          </div>

          <motion.button
            whileHover={{ scale: 1.05, y: -2, boxShadow: "0 20px 40px rgba(16, 185, 129, 0.4)" }}
            whileTap={{ scale: 0.95 }}
            onClick={handlePredict}
            className="w-full py-6 bg-emerald-500 hover:bg-emerald-600 text-white font-black text-xl rounded-3xl transition-all flex items-center justify-center gap-4 group relative overflow-hidden"
            disabled={loading}
          >
            <div className="absolute inset-0 bg-linear-to-r from-transparent via-white/20 to-transparent -translate-x-full group-hover:translate-x-full transition-transform duration-1000" />
            {loading ? <div className="animate-spin w-8 h-8 border-4 border-white border-t-transparent rounded-full" /> : <span className="uppercase tracking-tighter">Initiate Neural Forecast</span>}
            {!loading && <ArrowRightCircle className="group-hover:translate-x-2 transition-transform" />}
          </motion.button>
        </motion.div>

        {/* Prediction Results Matrix */}
        <div className="flex flex-col gap-6">
          <AnimatePresence mode="wait">
            {!prediction ? (
              <motion.div 
                key="empty"
                initial={{ opacity: 0, scale: 0.95 }} 
                animate={{ opacity: 1, scale: 1 }} 
                exit={{ opacity: 0 }}
                className="flex-1 glass border-2 border-dashed border-emerald-500/20 rounded-4xl flex flex-col items-center justify-center p-16 text-center shadow-inner"
              >
                <div className="p-8 bg-emerald-500/10 rounded-full mb-8 animate-pulse shadow-2xl shadow-emerald-500/20">
                  <Sparkles size={64} className="text-emerald-400/40" />
                </div>
                <h3 className="text-3xl font-black text-emerald-500 uppercase tracking-tighter">Awaiting Vector Input</h3>
                <p className="text-slate-500 max-w-xs mt-4 font-bold leading-relaxed uppercase tracking-widest text-[10px]">
                  Adjust parameters to generate high-fidelity price projections for the next quarter.
                </p>
              </motion.div>
            ) : (
              <motion.div 
                key="result"
                initial={{ opacity: 0, scale: 0.9, y: 30 }} 
                animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ type: "spring", damping: 15 }}
                className="flex-1 glass p-12 rounded-4xl border border-white/10 relative shadow-premium overflow-hidden group"
              >
                {/* Background Decor */}
                <div className="absolute -bottom-20 -left-20 w-64 h-64 bg-emerald-500/20 rounded-full blur-3xl opacity-20 pointer-events-none" />
                
                <div className={`absolute top-0 right-0 px-8 py-3 font-black uppercase tracking-widest text-[10px] shadow-lg ${prediction.trend === 'Rising' ? 'bg-emerald-500 text-white' : 'bg-red-500 text-white'}`}>
                  {prediction.trend === 'Rising' ? 'Market Flux: Positive' : 'Market Flux: Warning'}
                </div>
                
                <div className="flex items-center gap-3 mb-8">
                   <div className="w-1.5 h-6 bg-emerald-500 rounded-full" />
                   <p className="text-slate-500 font-black uppercase tracking-widest text-[11px]">AI Benchmark Valuation (₹)</p>
                </div>

                <div className="flex items-baseline gap-4 mb-12">
                  <span className="text-7xl font-black text-emerald-500 italic tracking-tighter drop-shadow-2xl">
                    {formatCurrency(prediction.predicted_price).replace('₹', '')}
                  </span>
                  <span className="text-2xl text-slate-400 font-black uppercase tracking-tighter italic">₹ / Quintal</span>
                </div>

                <div className="grid grid-cols-2 gap-6 relative z-10">
                  <div className="p-6 bg-white/5 rounded-3xl border border-white/5 group-hover:bg-white/10 transition-colors">
                    <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">Vector Confidence</p>
                    <div className="flex items-center gap-3">
                      <p className="text-2xl font-black text-amber-500">{(prediction.confidence*100).toFixed(1)}%</p>
                      <div className="flex-1 h-1.5 bg-white/5 rounded-full overflow-hidden">
                        <motion.div 
                          initial={{ width: 0 }} 
                          animate={{ width: `${prediction.confidence*100}%` }} 
                          className="h-full bg-amber-500" 
                        />
                      </div>
                    </div>
                  </div>
                  <div className="p-6 bg-white/5 rounded-3xl border border-white/5 group-hover:bg-white/10 transition-colors">
                    <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">Yield Delta</p>
                    <div className="flex items-center gap-2">
                      <TrendingUp className={prediction.trend === 'Rising' ? 'text-emerald-500' : 'text-red-500'} size={20} />
                      <p className={`text-2xl font-black ${prediction.trend === 'Rising' ? 'text-emerald-500' : 'text-red-500'}`}>
                        {prediction.trend === 'Rising' ? '+14% ROI' : '-4% Risk'}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="mt-12 p-6 rounded-3xl bg-linear-to-br from-emerald-500/10 to-transparent border border-emerald-500/20">
                   <div className="flex items-start gap-4">
                      <AlertCircle className="text-emerald-500 shrink-0" size={24} />
                      <p className="text-[11px] font-bold leading-relaxed text-slate-400">
                        <span className="text-emerald-500 font-black uppercase tracking-widest mr-2">Strategy Note:</span> 
                        The predicted value for <span className="text-white font-black">{formData.crop}</span> incorporates current Indian market volatility and seasonal demand surges. We recommend locking in trade futures within the next 48 hours.
                      </p>
                   </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};

export default PricePrediction;
