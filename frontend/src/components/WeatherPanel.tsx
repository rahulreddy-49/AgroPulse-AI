import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { CloudRain, Sun, Wind, Droplets, Cloud, Thermometer, Info } from 'lucide-react';
import { getWeather, getAdvice } from '../api/service';

const WeatherPanel = ({ fullPage }: any) => {
  const [data, setData] = useState({
    temperature: 24.5,
    humidity: 55,
    wind_speed: 12.5,
    rainfall_forecast: 2.1,
    condition: 'Sunny',
    location: 'Current Region'
  });
  const [advice, setAdvice] = useState("Checking farming conditions...");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchWeather();
    const interval = setInterval(fetchWeather, 600000); // 10 mins
    return () => clearInterval(interval);
  }, []);

  const fetchWeather = async () => {
    try {
      setLoading(true);
      const weather = await getWeather("Mumbai, India"); // Default demo location
      setData(weather);
      
      const adviceData = await getAdvice(weather.condition, weather.temperature);
      setAdvice(adviceData.advice);
      setLoading(false);
    } catch (err) {
      console.error(err);
      setLoading(false);
    }
  };

  const WeatherIcon = () => {
    const iconSize = fullPage ? 80 : 40;
    switch (data.condition) {
      case 'Rainy': case 'Thunderstorm': return <CloudRain size={iconSize} className="text-sky-400" />;
      case 'Sunny': return <Sun size={iconSize} className="text-amber-400" />;
      case 'Cloudy': case 'Partly Cloudy': return <Cloud size={iconSize} className="text-emerald-200" />;
      default: return <Wind size={iconSize} className="text-emerald-100" />;
    }
  };

  return (
    <motion.div 
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      className={`glass-emerald p-6 rounded-3xl relative overflow-hidden flex flex-col gap-6 ${fullPage ? 'min-h-125' : ''}`}
    >
      <div className="flex justify-between items-center bg-white/5 p-4 rounded-2xl border border-white/5">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-emerald-500/10 rounded-xl">
            <CloudRain size={20} className="text-leaf-green" />
          </div>
          <span className="font-black text-white text-lg tracking-tight uppercase">Live Weather</span>
        </div>
        <div className="text-xs text-emerald-300 bg-emerald-500/20 px-3 py-1 rounded-full border border-emerald-500/20">
          Auto Refresh: 10m
        </div>
      </div>

      <div className={`p-6 rounded-3xl bg-linear-to-br from-emerald-500/10 to-transparent flex flex-wrap gap-10 items-center justify-between border-2 border-emerald-400/20`}>
        <div className="flex items-center gap-6">
          <motion.div 
            animate={{ rotate: data.condition === 'Sunny' ? 360 : [0, 5, -5, 0] }}
            transition={{ duration: data.condition === 'Sunny' ? 20 : 5, repeat: Infinity, ease: "linear" }}
          >
            <WeatherIcon />
          </motion.div>
          <div>
            <span className="text-5xl font-black text-white">{data.temperature}°C</span>
            <p className="text-emerald-300 md:text-xl font-medium">{data.condition}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-x-8 gap-y-4">
          <WeatherStat icon={<Droplets size={16} />} label="Humidity" value={`${data.humidity}%`} />
          <WeatherStat icon={<Wind size={16} />} label="Wind" value={`${data.wind_speed} km/h`} />
          <WeatherStat icon={<CloudRain size={16} />} label="Rainfall" value={`${data.rainfall_forecast} mm`} />
          <WeatherStat icon={<Thermometer size={16} />} label="Feels like" value={`${Math.round(data.temperature + 2)}°C`} />
        </div>
      </div>

      <div className="p-6 bg-emerald-400/10 border-l-4 border-leaf-green rounded-2xl space-y-3">
        <div className="flex items-center gap-2 text-leaf-green">
          <Info size={18} />
          <h4 className="font-black uppercase tracking-widest text-sm">🌾 Farmer Insight</h4>
        </div>
        <p className="text-emerald-50 text-base leading-relaxed font-medium italic">
          "{advice}"
        </p>
      </div>
    </motion.div>
  );
};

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
