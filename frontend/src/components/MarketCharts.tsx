import React, { useState, useEffect } from 'react';
import { 
  LineChart, Line, AreaChart, Area, BarChart, Bar, 
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar
} from 'recharts';
import { motion } from 'framer-motion';
import { getMarketData } from '../api/service';

const MarketCharts = ({ size = "medium", variant = "overview" }: any) => {
  const [data, setData] = useState([]);
  const [activeCrop, setActiveCrop] = useState('Corn');

  const fetchData = async () => {
    try {
      const result = await getMarketData();
      setData(result.monthly_trend);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchData();
  }, [activeCrop]);

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="glass p-4 rounded-2xl border border-emerald-500/10 shadow-premium">
          <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">{label}</p>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500" />
            <p className="text-xl font-black">${payload[0].value.toFixed(2)}</p>
          </div>
          <p className="text-[10px] text-emerald-500 font-bold mt-1">✓ Market Verified</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="w-full space-y-8">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h3 className="text-xl font-black tracking-tight">
            {variant === 'overview' ? 'Market Sentiment Flow' : 'Yearly Precision Analysis'}
          </h3>
          <p className="text-xs font-bold text-slate-500 uppercase tracking-wider">Historical Price Vectors (2025-2026)</p>
        </div>
        <div className="flex gap-2 p-1 glass rounded-2xl">
          {['Corn', 'Wheat', 'Rice'].map(crop => (
            <button 
              key={crop} 
              onClick={() => setActiveCrop(crop)}
              className={`px-4 py-1.5 rounded-xl text-[10px] font-black transition-all ${activeCrop === crop ? 'bg-emerald-500 text-white shadow-lg shadow-emerald-500/20' : 'text-slate-500 hover:text-emerald-500'}`}
            >
              {crop.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      <div className={`w-full ${size === 'large' ? 'h-[450px]' : 'h-[300px]'} animate-in`}>
        <ResponsiveContainer width="100%" height="100%">
          {variant === 'overview' ? (
            <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPrice" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                </linearGradient>
                <linearGradient id="strokePrice" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#10b981" />
                  <stop offset="100%" stopColor="#f59e0b" />
                </linearGradient>
              </defs>
              <XAxis 
                dataKey="month" 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }} 
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }}
                tickFormatter={(value) => `$${value}`} 
              />
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(0,0,0,0.03)" />
              <Tooltip content={<CustomTooltip />} />
              <Area 
                type="monotone" 
                dataKey="price" 
                stroke="url(#strokePrice)" 
                strokeWidth={4}
                fillOpacity={1} 
                fill="url(#colorPrice)" 
                animationDuration={1500}
              />
            </AreaChart>
          ) : (
            <BarChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="barGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#10b981" />
                  <stop offset="100%" stopColor="#059669" />
                </linearGradient>
              </defs>
              <XAxis 
                dataKey="month" 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }} 
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }}
                tickFormatter={(value) => `$${value}`} 
              />
              <Tooltip cursor={{fill: 'rgba(16, 185, 129, 0.05)'}} content={<CustomTooltip />} />
              <Bar 
                dataKey="price" 
                fill="url(#barGradient)" 
                radius={[8, 8, 4, 4]} 
                animationDuration={2000}
                barSize={32}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>

      <div className="flex gap-4">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-emerald-500" />
          <span className="text-[10px] font-black text-slate-500 uppercase">Avg Price Flow</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-amber-500" />
          <span className="text-[10px] font-black text-slate-500 uppercase">Peak Demand</span>
        </div>
      </div>
    </div>
  );
};

export default MarketCharts;

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="p-4 bg-white/5 rounded-2xl border border-white/5 flex flex-col items-center justify-center">
          <p className="text-[10px] font-black uppercase tracking-widest text-emerald-400">Monthly Avg</p>
          <span className="text-xl font-black text-white italic">$42.15</span>
        </div>
        <div className="p-4 bg-white/5 rounded-2xl border border-white/5 flex flex-col items-center justify-center">
          <p className="text-[10px] font-black uppercase tracking-widest text-emerald-400">Peak Demand</p>
          <span className="text-xl font-black text-white italic">June 15th</span>
        </div>
        <div className="p-4 bg-white/5 rounded-2xl border border-white/5 flex flex-col items-center justify-center">
          <p className="text-[10px] font-black uppercase tracking-widest text-emerald-400">Growth Rate</p>
          <span className="text-xl font-black text-leaf-green">+12.4%</span>
        </div>
      </div>
    </div>
  );
};

export default MarketCharts;
