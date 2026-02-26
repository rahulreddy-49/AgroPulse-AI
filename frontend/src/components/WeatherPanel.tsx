import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { CloudRain, Sun, Wind, Droplets, Cloud, Thermometer, Info, Sunrise, Sunset, AlertTriangle } from 'lucide-react';
import { getWeather, getAdvice } from '../api/service';

const WeatherPanel = ({ fullPage }: any) => {
  const [data, setData] = useState({
    temperature: 24.5,
    humidity: 55,
    wind_speed: 12.5,
    rainfall_forecast: 2.1,
    condition: 'Sunny',
    condition_icon: '01d',
    location: 'Current Region',
    risk_level: 'Low',
    sunrise: '06:00 AM',
    sunset: '06:30 PM'
  });
  const [adviceData, setAdviceData] = useState({
    advice: "Checking farming conditions...",
    risk_indicator: "Low",
    best_crop: "Corn",
    profit_estimation: "Stable"
  });
  const [loading, setLoading] = useState(true);

  const fetchWeather = async () => {
    try {
      setLoading(true);
      const weather = await getWeather("Mumbai, India"); 
      setData(weather);
      
      const advice = await getAdvice(weather.condition, weather.temperature);
      setAdviceData(advice);
      setLoading(false);
    } catch (err) {
      console.error(err);
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWeather();
    const interval = setInterval(fetchWeather, 600000); // 10 mins
    return () => clearInterval(interval);
  }, []);

  const WeatherIcon = () => {
    const iconSize = fullPage ? 80 : 50;
    // Using OpenWeatherMap icon set via URL for variety, or lucide
    return (
      <img 
        src={`https://openweathermap.org/img/wn/${data.condition_icon}@4x.png`} 
        alt={data.condition}
        style={{ width: iconSize, height: iconSize }}
        className="drop-shadow-lg"
      />
    );
  };

  return (
    <motion.div 
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      className={`glass p-8 rounded-[2.5rem] relative overflow-hidden flex flex-col gap-8 shadow-premium ${fullPage ? 'min-h-[500px]' : ''}`}
    >
      <div className="flex justify-between items-center">
        <div className="flex items-center gap-3">
          <div className="p-3 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/20">
            <CloudRain size={20} className="text-white" />
          </div>
          <div>
            <h3 className="font-black text-lg tracking-tight uppercase">Live Climate</h3>
            <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">{data.location}</p>
          </div>
        </div>
        <div className={`text-[10px] font-black px-3 py-1 rounded-full border ${data.risk_level === 'High' ? 'bg-red-500/10 text-red-500 border-red-500/20' : 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20'} animate-pulse uppercase tracking-wider`}>
          {data.risk_level} Risk
        </div>
      </div>

      <div className="flex flex-col md:flex-row items-center justify-between gap-8 py-4">
        <div className="flex items-center gap-8">
          <motion.div 
            animate={{ y: [0, -10, 0] }}
            transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
          >
            <WeatherIcon />
          </motion.div>
          <div>
            <div className="flex items-baseline gap-1">
              <span className="text-6xl font-black">{Math.round(data.temperature)}°</span>
              <span className="text-2xl font-bold text-slate-400">C</span>
            </div>
            <p className="text-xl font-bold text-emerald-500">{data.condition}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-x-12 gap-y-6 w-full md:w-auto">
          <WeatherStat icon={<Droplets size={18} />} label="Humidity" value={`${data.humidity}%`} color="text-blue-500" />
          <WeatherStat icon={<Wind size={18} />} label="Wind Speed" value={`${data.wind_speed} km/h`} color="text-amber-500" />
          <WeatherStat icon={<CloudRain size={18} />} label="Rainfall" value={`${data.rainfall_forecast} mm`} color="text-sky-500" />
          <WeatherStat icon={<AlertTriangle size={18} />} label="UV Index" value={data.uv_index || 4} color="text-orange-500" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 mt-2">
        <div className="flex items-center gap-4 p-4 glass rounded-3xl border border-white/5">
          <Sunrise className="text-amber-400" size={24} />
          <div>
            <p className="text-[10px] font-black text-slate-500 uppercase">Sunrise</p>
            <p className="font-bold text-sm">{data.sunrise}</p>
          </div>
        </div>
        <div className="flex items-center gap-4 p-4 glass rounded-3xl border border-white/5">
          <Sunset className="text-orange-400" size={24} />
          <div>
            <p className="text-[10px] font-black text-slate-500 uppercase">Sunset</p>
            <p className="font-bold text-sm">{data.sunset}</p>
          </div>
        </div>
      </div>

      <div className="p-6 bg-emerald-500/5 dark:bg-emerald-500/10 border-l-4 border-emerald-500 rounded-2xl md:rounded-3xl space-y-3">
        <div className="flex justify-between items-center mb-1">
          <div className="flex items-center gap-2 text-emerald-500">
            <Info size={18} />
            <h4 className="font-black uppercase tracking-widest text-xs">AI Farming Strategy</h4>
          </div>
          <span className="text-[10px] font-black bg-emerald-500 text-white px-2 py-0.5 rounded italic">Insight v2</span>
        </div>
        <p className="text-sm font-medium leading-relaxed italic opacity-90">
          "{adviceData.advice}"
        </p>
        <div className="mt-4 flex gap-4 pt-2 border-t border-emerald-500/10">
          <div>
            <p className="text-[9px] font-black text-slate-500 uppercase mb-1">Best Crop</p>
            <p className="text-xs font-bold text-emerald-500">{adviceData.best_crop}</p>
          </div>
          <div>
            <p className="text-[9px] font-black text-slate-500 uppercase mb-1">Profit Forecast</p>
            <p className="text-xs font-bold text-amber-500">{adviceData.profit_estimation}</p>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

const WeatherStat = ({ icon, label, value, color }: any) => (
  <div className="flex items-center gap-4 group">
    <div className={`${color} group-hover:scale-110 transition-transform`}>{icon}</div>
    <div className="flex flex-col">
      <span className="text-[10px] text-slate-500 font-black uppercase tracking-wider">{label}</span>
      <span className="text-lg font-black">{value}</span>
    </div>
  </div>
);

export default WeatherPanel;

const WeatherStat = ({ icon, label, value }) => (
  <div className="flex items-center gap-2">
    <div className="text-leaf-green">{icon}</div>
    <div className="flex flex-col">
      <span className="text-[10px] text-emerald-400/70 font-bold uppercase tracking-wider">{label}</span>
      <span className="text-sm font-black text-white">{value}</span>
    </div>
  </div>
);

export default WeatherPanel;
