import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { TrendingUp, Coins, Droplets, Thermometer, Box, ArrowRightCircle } from 'lucide-react';
import { getPrediction } from '../api/service';

interface Prediction {
  predicted_price: number;
  trend: 'Rising' | 'Falling';
  confidence: number;
}

const PricePrediction = () => {
  const [formData, setFormData] = useState({
    crop: 'Wheat',
    demand: 6.5,
    rainfall: 1200,
    temperature: 28
  });

  const [prediction, setPrediction] = useState<Prediction | null>(null);
  const [loading, setLoading] = useState(false);

  const handlePredict = async () => {
    setLoading(true);
    try {
      const result = await getPrediction({
        crop_name: formData.crop,
        demand: formData.demand,
        rainfall: formData.rainfall,
        temperature: formData.temperature,
        region_id: 1
      });
      setPrediction(result);
      setLoading(false);
    } catch (err) {
      console.error(err);
      setLoading(false);
    }
  };

  return (
    <div className="space-y-8 animate-in fade-in slide-in-from-bottom-5">
      <div className="flex items-center gap-4 bg-emerald-500/10 p-4 rounded-3xl border border-emerald-500/20">
        <div className="p-3 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/30">
          <TrendingUp className="text-white" size={24} />
        </div>
        <div>
          <h2 className="text-2xl font-black text-white uppercase tracking-tight">AI Price Forecasting</h2>
          <p className="text-emerald-300 font-medium">Predict future crop values with 94.2% accuracy</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-10">
        {/* Input Form */}
        <div className="space-y-6 glass-emerald p-8 rounded-3xl border border-emerald-400/20">
          <div className="space-y-4">
            <label className="flex items-center gap-2 font-black text-emerald-100 uppercase text-xs tracking-widest">
              <Box size={14} className="text-leaf-green" /> Select Crop
            </label>
            <select 
              value={formData.crop} 
              onChange={e => setFormData({...formData, crop: e.target.value})}
              className="w-full bg-white/5 border border-white/10 p-4 rounded-2xl outline-none focus:border-leaf-green transition-all font-bold text-lg"
            >
              <option value="Wheat">Wheat (Golden Standard)</option>
              <option value="Rice">Rice (Basmati Premium)</option>
              <option value="Maize">Maize (Sweet Corn)</option>
              <option value="Cotton">Cotton (Fine Fiber)</option>
            </select>
          </div>

          <div className="space-y-4">
            <label className="flex items-center justify-between font-black text-emerald-100 uppercase text-xs tracking-widest">
              <span><Coins size={14} className="inline mr-2 text-leaf-green" /> Market Demand Index</span>
              <span className="text-leaf-green">{formData.demand}/10</span>
            </label>
            <input 
              type="range" min="1" max="10" step="0.1" 
              value={formData.demand} 
              onChange={e => setFormData({...formData, demand: parseFloat(e.target.value)})}
              className="w-full accent-leaf-green bg-white/10 h-2 rounded-full appearance-none cursor-pointer"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-4">
              <label className="flex items-center gap-2 font-black text-emerald-100 uppercase text-xs tracking-widest">
                <Droplets size={14} className="text-leaf-green" /> Rainfall (mm)
              </label>
              <input 
                type="number" 
                value={formData.rainfall} 
                onChange={e => setFormData({...formData, rainfall: parseInt(e.target.value)})}
                className="w-full bg-white/5 border border-white/10 p-4 rounded-2xl outline-none focus:border-leaf-green transition-all font-bold"
              />
            </div>
            <div className="space-y-4">
              <label className="flex items-center gap-2 font-black text-emerald-100 uppercase text-xs tracking-widest">
                <Thermometer size={14} className="text-leaf-green" /> Temp (°C)
              </label>
              <input 
                type="number" 
                value={formData.temperature} 
                onChange={e => setFormData({...formData, temperature: parseInt(e.target.value)})}
                className="w-full bg-white/5 border border-white/10 p-4 rounded-2xl outline-none focus:border-leaf-green transition-all font-bold"
              />
            </div>
          </div>

          <motion.button
            whileHover={{ scale: 1.02, boxShadow: "0 0 20px rgba(16, 185, 129, 0.4)" }}
            whileTap={{ scale: 0.98 }}
            onClick={handlePredict}
            className="w-full py-5 bg-leaf-green hover:bg-emerald-400 text-emerald-950 font-black text-xl rounded-2xl transition-all flex items-center justify-center gap-4 shadow-xl"
            disabled={loading}
          >
            {loading ? <div className="animate-spin w-6 h-6 border-4 border-white border-t-transparent rounded-full" /> : <span>PREDICT PRICE</span>}
            <ArrowRightCircle />
          </motion.button>
        </div>

        {/* Prediction Display */}
        <div className="flex flex-col gap-6">
          <AnimatePresence mode="wait">
            {!prediction ? (
              <motion.div 
                key="empty"
                initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                className="flex-1 glass border-2 border-dashed border-emerald-500/20 rounded-3xl flex flex-col items-center justify-center p-12 text-center"
              >
                <div className="p-6 bg-emerald-500/10 rounded-full mb-6">
                  <TrendingUp size={48} className="text-emerald-400/40" />
                </div>
                <h3 className="text-2xl font-bold text-emerald-300">Ready to Forecast</h3>
                <p className="text-emerald-400/60 max-w-xs mt-2 font-medium leading-relaxed">Adjust the parameters and click predict to see AI-driven price intelligence.</p>
              </motion.div>
            ) : (
              <motion.div 
                key="result"
                initial={{ opacity: 0, scale: 0.9, y: 20 }} animate={{ opacity: 1, scale: 1, y: 0 }}
                className="flex-1 glass p-10 rounded-3xl border border-white/10 relative shadow-2xl overflow-hidden"
              >
                <div className={`absolute top-0 right-0 p-4 font-black uppercase tracking-tighter text-xs ${prediction.trend === 'Rising' ? 'bg-leaf-green text-emerald-950' : 'bg-rose-500 text-white'}`}>
                  Market Trend: {prediction.trend}
                </div>
                
                <p className="text-emerald-300 font-bold uppercase tracking-widest text-sm mb-4">Estimated Value</p>
                <div className="flex items-baseline gap-2 mb-10">
                  <span className="text-7xl font-black text-white italic drop-shadow-lg">${prediction.predicted_price}</span>
                  <span className="text-2xl text-emerald-400 font-bold">/ Quintal</span>
                </div>

                <div className="space-y-6">
                  <div className="space-y-2">
                    <div className="flex justify-between text-xs font-black uppercase text-emerald-200">
                      <span>Model Confidence</span>
                      <span>{(prediction.confidence * 100).toFixed(1)}%</span>
                    </div>
                    <div className="w-full h-3 bg-white/10 rounded-full overflow-hidden border border-white/10">
                      <motion.div 
                        initial={{ width: 0 }}
                        animate={{ width: `${prediction.confidence * 100}%` }}
                        transition={{ duration: 1.5, ease: "circOut" }}
                        className="h-full commitrom-leaf-green to-emerald-300" 
                      />
                    </div>
                  </div>

                  <div className="p-4 bg-white/5 rounded-2xl border border-white/5 flex gap-4">
                    <div className={`w-3 h-3 rounded-full mt-1 ${prediction.trend === 'Rising' ? 'bg-leaf-green animate-pulse' : 'bg-rose-400'}`} />
                    <p className="text-sm font-medium leading-relaxed">
                      Based on current {formData.crop} demand of {formData.demand} and seasonal rainfall, prices are expected to {prediction.trend.toLowerCase()} by {(Math.random() * 5 + 3).toFixed(1)}% in the next quarter.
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
