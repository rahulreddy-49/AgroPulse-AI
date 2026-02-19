import React, { useState, useEffect } from 'react';
import { 
  LineChart, Line, AreaChart, Area, BarChart, Bar, 
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend 
} from 'recharts';
import { getMarketData } from '../api/service';

const MarketCharts = ({ size = "medium", variant = "overview" }: any) => {
  const [data, setData] = useState([]);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      const result = await getMarketData();
      setData(result.historical_prices);
    } catch (err) {
      console.error(err);
    }
  };

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="glass p-4 rounded-2xl border border-emerald-400/20 shadow-2xl">
          <p className="text-emerald-300 font-black uppercase text-xs tracking-widest mb-1">{label}</p>
          <p className="text-2xl font-black text-white">${payload[0].value.toFixed(2)}</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="w-full space-y-10">
      <div className="flex justify-between items-end">
        <div>
          <h3 className="text-2xl font-black text-white italic tracking-tighter">
            {variant === 'overview' ? 'Region Market Performance' : 'Detailed Price Analysis 2026'}
          </h3>
          <p className="text-emerald-400 font-medium">Real-time agricultural market data stream</p>
        </div>
        <div className="flex gap-2">
          {['1D', '1W', '1M', '1Y', 'ALL'].map(t => (
            <button key={t} className={`px-4 py-2 rounded-xl text-xs font-black transition-all ${t === '1M' ? 'bg-leaf-green text-emerald-950' : 'bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'}`}>
              {t}
            </button>
          ))}
        </div>
      </div>

      <div className={`w-full overflow-hidden ${size === 'large' ? 'h-112.5' : 'h-75'}`}>
        <ResponsiveContainer width="100%" height="100%">
          {variant === 'overview' ? (
            <AreaChart data={data} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPrice" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.4}/>
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <XAxis 
                dataKey="month" 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#d1fae5', fontSize: 12, fontWeight: 'bold' }} 
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#d1fae5', fontSize: 12, fontWeight: 'bold' }}
                tickFormatter={(value) => `$${value}`} 
              />
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(255,255,255,0.05)" />
              <Tooltip content={<CustomTooltip />} />
              <Area 
                type="monotone" 
                dataKey="price" 
                stroke="#4ade80" 
                strokeWidth={4}
                fillOpacity={1} 
                fill="url(#colorPrice)" 
                animationDuration={2000}
              />
            </AreaChart>
          ) : (
            <BarChart data={data}>
              <XAxis 
                dataKey="month" 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#d1fae5', fontSize: 12, fontWeight: 'bold' }} 
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#d1fae5', fontSize: 12, fontWeight: 'bold' }}
                tickFormatter={(value) => `$${value}`} 
              />
              <Tooltip cursor={{fill: 'rgba(255,255,255,0.05)'}} content={<CustomTooltip />} />
              <Bar 
                dataKey="price" 
                fill="#fbbf24" 
                radius={[10, 10, 0, 0]} 
                animationDuration={2500}
                barSize={40}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>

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
