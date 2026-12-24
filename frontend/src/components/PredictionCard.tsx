import React, { useState, useMemo } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  TrendingUp,
  Coins,
  Droplets,
  Thermometer,
  Box,
  ArrowRightCircle,
  ShieldCheck,
  Sparkles,
  AlertCircle,
  BarChart2,
} from 'lucide-react';
import { getPrediction } from '../api/service';
import { getDemoPrediction } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';
import { resolvePredictionProvenance, type PredictionResult } from '../utils/provenance';
import cropsData from '../data/crops.json';

const PricePrediction: React.FC<{
  initialCrop?: string;
  onCropSync?: (crop: string) => void;
  modelSource?: string;
  provenanceStatus?: string;
  isVerifiedRealData?: boolean;
  modelUpdatedAt?: string | null;
  isSyntheticModel?: boolean;
}> = ({
  initialCrop = 'Wheat',
  onCropSync,
  modelSource = 'synthetic_baseline',
  provenanceStatus = 'synthetic',
  isVerifiedRealData = false,
  modelUpdatedAt = null,
  isSyntheticModel = true,
}) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const allCrops = useMemo(() => {
    const set = new Set<string>();
    Object.values(cropsData).forEach((list) => {
      list.forEach((c) => set.add(c));
    });
    return Array.from(set);
  }, []);

  const [formData, setFormData] = useState({
    crop: initialCrop || 'Wheat',
    demand: 7.4,
    rainfall: 1050,
    temperature: 25,
    region_id: 2,
  });

  const [prediction, setPrediction] = useState<PredictionResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handlePredict = async () => {
    setLoading(true);
    setError(null);
    try {
      const result: PredictionResult = isDemo
        ? getDemoPrediction(formData.crop)
        : await getPrediction({
            crop_name: formData.crop,
            rainfall: Number(formData.rainfall) || 0,
            temperature: Number(formData.temperature) || 25,
            demand: Number(formData.demand) || 5,
            region_id: Number(formData.region_id) || 1,
          });
      setPrediction(result);
    } catch (err: any) {
      console.error('Prediction Engine Failure:', err);
      setError(err?.response?.data?.detail || 'Unable to reach ML Prediction Engine. Verify backend is running.');
    } finally {
      setLoading(false);
    }
  };

  const trendColors = {
    Rising: 'bg-emerald-500 text-white',
    Stable: 'bg-amber-500 text-white',
    Falling: 'bg-red-500 text-white',
  };

  const headerProvenance = resolvePredictionProvenance(
    {
      training_source: modelSource,
      provenance_status: provenanceStatus,
      is_verified_real_data: isVerifiedRealData,
      model_updated_at: modelUpdatedAt,
      is_synthetic: isSyntheticModel,
    },
    isSyntheticModel,
    isDemo
  );
  const resultProvenance = prediction
    ? resolvePredictionProvenance(prediction, isSyntheticModel, isDemo)
    : headerProvenance;

  return (
    <div className="space-y-8 max-w-6xl mx-auto">
      <motion.div
        initial={{ opacity: 0, y: -12 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col md:flex-row items-center justify-between gap-6 bg-linear-to-r from-emerald-600/20 to-emerald-400/10 p-7 rounded-3xl border border-emerald-500/20 backdrop-blur-xl"
      >
        <div className="flex items-center gap-5">
          <div className="p-4 bg-emerald-500 rounded-2xl shadow-xl shadow-emerald-500/30">
            <TrendingUp className="text-white" size={28} />
          </div>
          <div>
            <h2 className="text-2xl md:text-3xl font-black tracking-tight uppercase mb-1">
              ML Price Architect v2.0
            </h2>
            <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-widest text-emerald-500 bg-emerald-500/10 px-3 py-1 rounded-full border border-emerald-500/20 w-fit">
              <ShieldCheck size={12} />
              RandomForest-StandardScaler Pipeline
            </div>
          </div>
        </div>
        <div className="text-right hidden md:block">
          <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest mb-1">Provenance</p>
          <p className="text-sm font-black text-amber-700 dark:text-amber-400 uppercase italic">
            {headerProvenance.label}
          </p>
        </div>
      </motion.div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Parameter Controls */}
        <motion.div
          initial={{ opacity: 0, x: -16 }}
          animate={{ opacity: 1, x: 0 }}
          className="space-y-6 glass p-8 rounded-3xl shadow-premium"
        >
          <div className="space-y-2">
            <label
              htmlFor="pred-crop-select"
              className="flex items-center gap-2 font-black text-slate-600 dark:text-slate-400 uppercase text-[10px] tracking-[0.2em]"
            >
              <Box size={14} className="text-emerald-600 dark:text-emerald-500" /> Target Agricultural Crop
            </label>
            <select
              id="pred-crop-select"
              name="target_crop"
              value={formData.crop}
              onChange={(e) => {
                const next = e.target.value;
                setFormData({ ...formData, crop: next });
                onCropSync?.(next);
              }}
              className="w-full bg-white dark:bg-slate-900/70 text-slate-900 dark:text-white border border-slate-300 dark:border-white/10 p-4 rounded-2xl outline-none focus:border-emerald-500 font-bold text-base cursor-pointer"
            >
              {allCrops.map((crop) => (
                <option key={crop} value={crop}>
                  {crop}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-3">
            <label
              htmlFor="pred-demand-slider"
              className="flex items-center justify-between font-black text-slate-600 dark:text-slate-400 uppercase text-[10px] tracking-[0.2em]"
            >
              <span className="flex items-center gap-2">
                <Coins size={14} className="text-emerald-600 dark:text-emerald-500" /> Market Demand Index
              </span>
              <span className="text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 px-3 py-1 rounded-full text-xs font-black">
                {formData.demand.toFixed(1)} / 10
              </span>
            </label>
            <input
              id="pred-demand-slider"
              name="demand_index"
              type="range"
              min="1"
              max="10"
              step="0.1"
              value={formData.demand}
              onChange={(e) => setFormData({ ...formData, demand: parseFloat(e.target.value) })}
              className="w-full accent-emerald-600 bg-slate-200 dark:bg-slate-800 h-2 rounded-full cursor-pointer"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label
                htmlFor="pred-rainfall-input"
                className="flex items-center gap-1.5 font-black text-slate-600 dark:text-slate-400 uppercase text-[10px] tracking-wider"
              >
                <Droplets size={13} className="text-emerald-600 dark:text-emerald-500" /> Rainfall (mm)
              </label>
              <input
                id="pred-rainfall-input"
                name="rainfall_mm"
                type="number"
                min="0"
                max="5000"
                value={formData.rainfall}
                onChange={(e) => setFormData({ ...formData, rainfall: Number(e.target.value) })}
                className="w-full bg-white dark:bg-slate-900/70 text-slate-900 dark:text-white border border-slate-300 dark:border-white/10 p-3.5 rounded-2xl outline-none focus:border-emerald-500 font-bold"
              />
            </div>
            <div className="space-y-2">
              <label
                htmlFor="pred-temp-input"
                className="flex items-center gap-1.5 font-black text-slate-600 dark:text-slate-400 uppercase text-[10px] tracking-wider"
              >
                <Thermometer size={13} className="text-emerald-600 dark:text-emerald-500" /> Temp (°C)
              </label>
              <input
                id="pred-temp-input"
                name="temperature_c"
                type="number"
                min="-10"
                max="60"
                value={formData.temperature}
                onChange={(e) => setFormData({ ...formData, temperature: Number(e.target.value) })}
                className="w-full bg-white dark:bg-slate-900/70 text-slate-900 dark:text-white border border-slate-300 dark:border-white/10 p-3.5 rounded-2xl outline-none focus:border-emerald-500 font-bold"
              />
            </div>
            <div className="space-y-2 sm:col-span-2">
              <label
                htmlFor="pred-region-select"
                className="flex items-center gap-1.5 font-black text-slate-600 dark:text-slate-400 uppercase text-[10px] tracking-wider"
              >
                Region Zone
              </label>
              <select
                id="pred-region-select"
                name="region_id"
                value={formData.region_id}
                onChange={(e) => setFormData({ ...formData, region_id: Number(e.target.value) })}
                className="w-full bg-white dark:bg-slate-900/70 text-slate-900 dark:text-white border border-slate-300 dark:border-white/10 px-3 py-3.5 rounded-2xl outline-none focus:border-emerald-500 font-bold text-sm"
              >
                <option value={0}>Zone 0 (Dryland)</option>
                <option value={1}>Zone 1 (Deccan)</option>
                <option value={2}>Zone 2 (Irrigated Plains)</option>
                <option value={3}>Zone 3 (Coastal Belt)</option>
                <option value={4}>Zone 4 (Northern Hub)</option>
                <option value={5}>Zone 5 (Export Corridor)</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="p-3.5 rounded-2xl bg-red-500/10 border border-red-500/30 text-red-400 text-xs font-bold flex items-center gap-2">
              <AlertCircle size={16} />
              {error}
            </div>
          )}

          <motion.button
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            onClick={handlePredict}
            disabled={loading}
            className="w-full py-5 bg-emerald-500 hover:bg-emerald-600 text-white font-black text-lg rounded-2xl transition-all flex items-center justify-center gap-3 shadow-xl shadow-emerald-500/25 cursor-pointer"
          >
            {loading ? (
              <div className="animate-spin w-6 h-6 border-3 border-white border-t-transparent rounded-full" />
            ) : (
              <>
                <span className="uppercase tracking-tight">Run ML Price Forecast</span>
                <ArrowRightCircle size={20} />
              </>
            )}
          </motion.button>
        </motion.div>

        {/* Results Panel */}
        <div className="flex flex-col">
          <AnimatePresence mode="wait">
            {!prediction ? (
              <motion.div
                key="empty"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex-1 glass border-2 border-dashed border-emerald-500/20 rounded-3xl flex flex-col items-center justify-center p-12 text-center min-h-[380px]"
              >
                <div className="p-6 bg-emerald-500/10 rounded-full mb-5">
                  <Sparkles size={48} className="text-emerald-500/60" />
                </div>
                <h3 className="text-2xl font-black text-emerald-500 uppercase tracking-tight">Awaiting Input</h3>
                <p className="text-slate-400 max-w-xs mt-3 text-xs font-bold uppercase tracking-wider leading-relaxed">
                  Adjust crop, demand, rainfall & temperature parameters and click Run ML Price Forecast.
                </p>
              </motion.div>
            ) : (
              <motion.div
                key="result"
                initial={{ opacity: 0, scale: 0.96, y: 12 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                className="flex-1 glass p-8 rounded-3xl border border-emerald-500/20 relative shadow-premium overflow-hidden space-y-6"
              >
                <div className="flex items-center justify-between gap-4">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <div className="w-1.5 h-5 bg-emerald-500 rounded-full" />
                    <p className="text-slate-600 dark:text-slate-400 font-black uppercase tracking-widest text-[11px]">
                      AI Forecast — {prediction.crop_name} (v{prediction.model_version})
                    </p>
                    <span className="px-2.5 py-0.5 rounded-full text-[9px] font-black uppercase tracking-wider bg-amber-500/15 text-amber-800 dark:text-amber-400 border border-amber-500/25">
                      {resultProvenance.label}
                    </span>
                  </div>
                  <span
                    className={`px-4 py-1.5 rounded-full font-black uppercase tracking-widest text-[10px] ${
                      trendColors[prediction.trend] || 'bg-emerald-500 text-white'
                    }`}
                  >
                    Trend: {prediction.trend}
                  </span>
                </div>

                <div>
                  <div className="flex flex-wrap items-baseline gap-2 sm:gap-3">
                    <span className="text-4xl sm:text-5xl md:text-6xl font-black text-emerald-600 dark:text-emerald-400 tracking-tight break-words [overflow-wrap:anywhere]">
                      {formatCurrency(prediction.predicted_price_inr)}
                    </span>
                    <span className="text-base sm:text-lg text-slate-600 dark:text-slate-400 font-black uppercase">/ Quintal</span>
                  </div>
                  {prediction.price_range_min && prediction.price_range_max ? (
                    <p className="text-xs font-bold text-slate-600 dark:text-slate-400 mt-2">
                      Estimator Tree Spread: {formatCurrency(prediction.price_range_min)} –{' '}
                      {formatCurrency(prediction.price_range_max)}
                    </p>
                  ) : null}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 min-w-0">
                  <div className="p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
                    <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest mb-1">
                      RF Tree Agreement
                    </p>
                    <p className="text-2xl font-black text-amber-600 dark:text-amber-400">
                      {(prediction.confidence_score * 100).toFixed(0)}%
                    </p>
                    <p className="text-[10px] text-slate-600 dark:text-slate-400 mt-1">
                      Tree consistency score (not calibrated probability)
                    </p>
                    <div className="mt-2 h-1.5 bg-slate-200 dark:bg-slate-800 rounded-full overflow-hidden">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${prediction.confidence_score * 100}%` }}
                        className="h-full bg-amber-500 dark:bg-amber-400"
                      />
                    </div>
                  </div>
                  <div className="p-4 bg-slate-100/90 dark:bg-white/5 rounded-2xl border border-slate-200 dark:border-white/10">
                    <p className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest mb-1.5">
                      Feature Drivers
                    </p>
                    <div className="space-y-1.5">
                      {Object.entries(prediction.feature_importance || {})
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 3)
                        .map(([feat, val]) => (
                          <div key={feat} className="flex items-center justify-between text-xs font-bold">
                            <span className="capitalize text-slate-700 dark:text-slate-300 flex items-center gap-1">
                              <BarChart2 size={11} className="text-emerald-600 dark:text-emerald-500" />
                              {feat.replace('_', ' ')}
                            </span>
                            <span className="text-emerald-700 dark:text-emerald-400">{Math.round(val * 100)}%</span>
                          </div>
                        ))}
                    </div>
                  </div>
                </div>

                <div className="p-4 rounded-2xl bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 flex items-start gap-3">
                  <AlertCircle className="text-emerald-600 dark:text-emerald-500 shrink-0 mt-0.5" size={18} />
                  <div className="space-y-1">
                    <p className="text-xs font-semibold leading-relaxed text-slate-700 dark:text-slate-300">
                      <span className="text-emerald-700 dark:text-emerald-400 font-black uppercase mr-1.5">Model Output Note:</span>
                      {prediction.recommendation || resultProvenance.disclaimer}
                    </p>
                    <p className="text-[10px] font-bold text-amber-700 dark:text-amber-400/90">
                      {resultProvenance.sourceName}
                      {resultProvenance.modelUpdatedAt
                        ? ` • Model Updated: ${resultProvenance.modelUpdatedAt}`
                        : ''}
                      {resultProvenance.asOfDate
                        ? ` • Observation Date: ${resultProvenance.asOfDate}`
                        : ' • Observation Date: Unknown'}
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
