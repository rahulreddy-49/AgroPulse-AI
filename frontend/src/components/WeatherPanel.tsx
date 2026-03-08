import React, { useState, useEffect, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { CloudRain, Sun, Wind, Droplets, Thermometer, Info, Sunrise, Sunset, AlertTriangle, RefreshCcw, Sparkles } from 'lucide-react';
import { getWeather, getAdvice } from '../api/service';
import { getDemoWeatherData, getDemoAdvice } from '../services/demoService';

const WeatherStat = ({ icon, label, value, color }: any) => (
  <div className="flex items-center gap-4 group">
    <div className={`p-3 rounded-2xl ${color.replace('text-', 'bg-')}/10 ${color} group-hover:scale-110 transition-transform duration-300`}>
      {icon}
    </div>
    <div>
      <p className="text-[10px] uppercase font-black text-slate-500 tracking-widest leading-none mb-1">{label}</p>
      <p className="text-sm font-black tracking-tight">{value}</p>
    </div>
  </div>
);

const WeatherPanel: React.FC<{ 
  fullPage?: boolean, 
  demandScore?: number, 
  trend?: string,
  selectedLocation?: string 
}> = ({ 
  fullPage, 
  demandScore = 7.5, 
  trend = "Rising",
  selectedLocation = "Mumbai"
}) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [data, setData] = useState({
    temperature: 24.5,
    humidity: 55,
    wind_speed: 12.5,
    rainfall_forecast: 2.1,
    condition: 'Sunny',
    condition_icon: '01d',
    location: 'Mumbai, Maharashtra',
    risk_level: 'Low',
    sunrise: '06:12 AM',
    sunset: '06:45 PM',
    uv_index: 4
  });
  
  const [adviceData, setAdviceData] = useState<any>({
    advice: "Strategic assessment pending...",
    risk_indicator: "Low",
    best_crop: "Precision Analyzed",
    profit_estimation: "Calculating ROI"
  });
  
  const [isLoading, setIsLoading] = useState(true);
  const [lastRefreshed, setLastRefreshed] = useState(new Date());

  const fetchWeather = useCallback(async () => {
    setIsLoading(true);
    try {
      const weather = isDemo ? getDemoWeatherData(selectedLocation) : await getWeather(selectedLocation); 
      setData(prev => ({ ...prev, ...weather }));
      
      const advice = isDemo ? getDemoAdvice(weather, demandScore, trend) : await getAdvice(selectedLocation, demandScore, trend);
      setAdviceData(advice);
      setLastRefreshed(new Date());
    } catch (err) {
      console.error("Weather Engine Error:", err);
    } finally {
      setIsLoading(false);
    }
  }, [demandScore, trend, isDemo, selectedLocation]);

  useEffect(() => {
    fetchWeather();
    const interval = setInterval(fetchWeather, isDemo ? 10000 : 300000); // 10s for demo, 5 mins for weather
    return () => clearInterval(interval);
  }, [fetchWeather, isDemo]);

  return (
    <motion.div 
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className={`glass p-8 rounded-4xl relative overflow-hidden flex flex-col gap-6 shadow-premium group border border-white/5 ${fullPage ? 'min-h-150' : ''}`}
    >
      {/* Decorative Gradient */}
      <div className="absolute top-0 right-0 w-64 h-64 bg-emerald-500 opacity-5 blur-3xl -mr-32 -mt-32 rounded-full" />
      
      <div className="flex justify-between items-center relative z-10">
        <div className="flex items-center gap-4">
          <div className="p-3.5 bg-emerald-500 rounded-2xl shadow-xl shadow-emerald-500/20 rotate-3">
            <CloudRain size={22} className="text-white" />
          </div>
          <div>
            <h3 className="font-black text-lg tracking-tight uppercase leading-none mb-1">Climate Intelligence</h3>
            <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest flex items-center gap-1">
              <RefreshCcw size={10} className={isLoading ? 'animate-spin' : ''} />
              {data.location} • {lastRefreshed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </p>
          </div>
        </div>
        <div className={`text-[10px] font-black px-4 py-1.5 rounded-full border-2 ${data.risk_level === 'High' ? 'bg-red-500/10 text-red-500 border-red-500/10' : 'bg-emerald-500/10 text-emerald-500 border-emerald-500/10'} uppercase tracking-widest shadow-inner`}>
          {data.risk_level} Climate Risk
        </div>
      </div>

      <div className="flex flex-col lg:flex-row items-center justify-between gap-10 py-6 relative z-10 overflow-hidden">
        <div className="flex items-center gap-10">
          <motion.div 
            animate={{ y: [0, -12, 0], scale: [1, 1.05, 1], rotate: [0, 5, 0] }}
            transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
            className="relative"
          >
            <div className="absolute inset-0 bg-emerald-500/20 blur-2xl rounded-full scale-150 opacity-20" />
            <img 
              src={`https://openweathermap.org/img/wn/${data.condition_icon}@4x.png`} 
              alt={data.condition}
              onError={(e) => {
                (e.target as HTMLImageElement).src = "https://cdn-icons-png.flaticon.com/512/869/869869.png";
              }}
              className="w-24 h-24 lg:w-32 lg:h-32 drop-shadow-2xl relative z-10"
            />
          </motion.div>
          <div>
            <div className="flex items-baseline gap-1">
              <span className="text-7xl font-black tracking-tight leading-none">{Math.round(data.temperature)}°</span>
              <span className="text-3xl font-black text-slate-400 uppercase tracking-tighter">Celsius</span>
            </div>
            <p className="text-2xl font-black text-emerald-500 tracking-tight uppercase mt-2">{data.condition}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-x-12 gap-y-8 w-full lg:w-auto p-6 bg-white/5 rounded-3xl border border-white/5 shadow-inner">
          <WeatherStat icon={<Droplets size={20} />} label="Hydration" value={`${data.humidity}%`} color="text-emerald-400" />
          <WeatherStat icon={<Wind size={20} />} label="Wind Vector" value={`${data.wind_speed} km/h`} color="text-amber-400" />
          <WeatherStat icon={<CloudRain size={20} />} label="Rainfall Engine" value={`${data.rainfall_forecast} mm`} color="text-sky-400" />
          <WeatherStat icon={<AlertTriangle size={20} />} label="UV Intensity" value={data.uv_index || 4} color="text-orange-400" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 relative z-10">
        <div className="flex items-center gap-4 p-5 glass rounded-3xl border border-white/5 hover:bg-white/10 transition-colors group">
          <Sunrise className="text-amber-400 group-hover:scale-125 transition-transform" size={28} />
          <div>
            <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">Morning Peak</p>
            <p className="font-black text-sm tracking-tight">{data.sunrise}</p>
          </div>
        </div>
        <div className="flex items-center gap-4 p-5 glass rounded-3xl border border-white/5 hover:bg-white/10 transition-colors group">
          <Sunset className="text-orange-400 group-hover:scale-125 transition-transform" size={28} />
          <div>
            <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">Sunset Phase</p>
            <p className="font-black text-sm tracking-tight">{data.sunset}</p>
          </div>
        </div>
      </div>

      {/* Enterprise AI Advisory Block */}
      <div className="mt-4 p-8 bg-linear-to-br from-emerald-500/10 via-emerald-500/5 to-transparent border border-emerald-500/20 rounded-4xl relative overflow-hidden group/advisory">
        <div className="absolute top-0 right-0 p-4 opacity-5 group-hover/advisory:rotate-12 transition-transform duration-1000">
           <Info size={120} />
        </div>
        
        <div className="flex justify-between items-center mb-6 relative z-10">
          <div className="flex items-center gap-3">
            <div className="w-2 h-8 bg-emerald-500 rounded-full" />
            <h4 className="font-black uppercase tracking-widest text-[11px] text-emerald-500 flex items-center gap-2">
              Strategic Agri-Vector Advisory
            </h4>
          </div>
          <span className="text-[9px] font-black bg-emerald-500 text-white px-3 py-1.5 rounded-full uppercase tracking-widest shadow-lg shadow-emerald-500/20">
            Enterprise Grade AI
          </span>
        </div>
        
        <p className="text-sm font-bold leading-relaxed relative z-10 italic mb-6">
          "{adviceData.advice}"
        </p>

        {/* Dynamic AI Insights from Groq/Gemini */}
        <div className="space-y-4 relative z-10">
          {adviceData.ai_insight && (
            <div className="p-4 bg-emerald-500/5 border border-emerald-500/10 rounded-2xl">
              <h5 className="text-[9px] font-black uppercase text-emerald-500 mb-2 flex items-center gap-2">
                <Sparkles size={10} /> Groq Neural Analysis
              </h5>
              <p className="text-xs text-slate-300 leading-relaxed font-medium line-clamp-4 hover:line-clamp-none transition-all cursor-pointer">
                {adviceData.ai_insight}
              </p>
            </div>
          )}

          {adviceData.gemini_insight && !adviceData.gemini_insight.includes("quota exceeded") && (
            <div className="p-4 bg-blue-500/5 border border-blue-500/10 rounded-2xl">
              <h5 className="text-[9px] font-black uppercase text-blue-400 mb-2 flex items-center gap-2">
                <Sparkles size={10} /> Gemini Core Synthesis
              </h5>
              <p className="text-xs text-slate-300 leading-relaxed font-medium line-clamp-4 hover:line-clamp-none transition-all cursor-pointer">
                {adviceData.gemini_insight}
              </p>
            </div>
          )}
        </div>

        {adviceData.ai_insight && (
          <div className="mb-6 p-4 bg-emerald-500/5 border border-emerald-500/10 rounded-2xl relative z-10">
            <h5 className="text-[9px] font-black uppercase text-emerald-500 mb-2 flex items-center gap-2">
              <Sparkles size={10} /> Groq Neural Analysis
            </h5>
            <p className="text-xs text-slate-300 leading-relaxed font-medium">
              {adviceData.ai_insight}
            </p>
          </div>
        )}

        {adviceData.gemini_insight && !adviceData.gemini_insight.includes("quota exceeded") && (
          <div className="mb-6 p-4 bg-blue-500/5 border border-blue-500/10 rounded-2xl relative z-10">
            <h5 className="text-[9px] font-black uppercase text-blue-400 mb-2 flex items-center gap-2">
              <Sparkles size={10} /> Gemini Core Synthesis
            </h5>
            <p className="text-xs text-slate-300 leading-relaxed font-medium">
              {adviceData.gemini_insight}
            </p>
          </div>
        )}
        
        <div className="grid grid-cols-3 gap-6 pt-6 border-t border-emerald-500/10 relative z-10">
          <div className="space-y-1">
            <p className="text-[9px] font-black text-slate-500 uppercase tracking-widest">Optimal Cultivar</p>
            <p className="text-sm font-black text-emerald-500 tracking-tight">{adviceData.best_crop}</p>
          </div>
          <div className="space-y-1">
            <p className="text-[9px] font-black text-slate-500 uppercase tracking-widest">Yield Risk</p>
            <p className="text-sm font-black text-amber-500 tracking-tight">{adviceData.risk_indicator}</p>
          </div>
          <div className="space-y-1">
            <p className="text-[9px] font-black text-slate-500 uppercase tracking-widest">ROI Projection</p>
            <p className="text-sm font-black text-emerald-400 tracking-tight">{adviceData.profit_estimation}</p>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default WeatherPanel;
