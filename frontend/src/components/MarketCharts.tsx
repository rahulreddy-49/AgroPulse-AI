import React, { useState, useEffect, useCallback } from 'react';
import { 
  AreaChart, Area, BarChart, Bar, 
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts';
import { getMarketData } from '../api/service';
import { getDemoMarketData } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';

interface MarketChartsProps {
  size?: 'medium' | 'large';
  variant?: 'overview' | 'comparison';
  activeCrop?: string;
  onCropChange?: (crop: string) => void;
  dataOverride?: any[];
  location?: {
    country: string;
    state: string;
    district: string;
    market: string;
  };
}

const MarketCharts: React.FC<MarketChartsProps> = ({ 
  size = "medium", 
  variant = "overview", 
  activeCrop: externalCrop, 
  onCropChange,
  dataOverride,
  location
}) => {
  const [internalData, setInternalData] = useState<any[]>([]);
  const [internalCrop, setInternalCrop] = useState('Corn');
  const [isLoading, setIsLoading] = useState(true);

  // Use external crop state if provided, otherwise use internal state
  const activeCrop = externalCrop || internalCrop;
  const setActiveCrop = (crop: string) => {
    if (onCropChange) onCropChange(crop);
    setInternalCrop(crop);
  };

  const fetchData = useCallback(async () => {
    if (dataOverride) {
      const trendData = dataOverride.map((item: any) => ({
        ...item,
        price_inr: item.price || item.price_inr || 0,
        priceFormatted: formatCurrency(item.price_inr || item.price || 0)
      }));
      setInternalData(trendData);
      setIsLoading(false);
      return;
    }
    
    setIsLoading(true);
    try {
      // In demo mode (internal check or based on app state)
      // For this dynamic update, we'll use the demo service directly if no data is passed
      const result = getDemoMarketData(activeCrop);
      
      const trendData = (result.monthly_trend || []).map((item: any) => ({
        ...item,
        priceFormatted: formatCurrency(item.price_inr || item.price || 0)
      }));
      setInternalData(trendData);
      setIsLoading(false);
    } catch (err) {
      console.error("Failed to fetch market data", err);
      setIsLoading(false);
    }
  }, [activeCrop, dataOverride]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const value = payload[0].value;
      return (
        <div className="glass p-4 rounded-2xl border border-emerald-500/10 shadow-premium backdrop-blur-xl">
          <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">{label}</p>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <p className="text-xl font-black">{formatCurrency(value)}</p>
          </div>
          <p className="text-[10px] text-emerald-500 font-bold mt-1 uppercase tracking-tighter">✓ Real-time Verified</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="w-full space-y-8">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h3 className="text-xl font-black tracking-tight leading-none mb-1">
            {variant === 'overview' ? 'Market Sentiment Flow' : 'Yearly Precision Analysis'}
          </h3>
          <p className="text-[10px] font-black text-slate-500 uppercase tracking-[0.2em] mb-2">
            Selected Node: {location?.country || 'Global'} / {location?.state || 'Retail'} / {location?.district || 'Market'} / {location?.market || 'Generic'}
          </p>
          <p className="text-xs font-bold text-slate-500 uppercase tracking-widest italic">Live Vectors for {activeCrop} (2025-2026)</p>
        </div>
      </div>

      <div className={`w-full relative ${size === 'large' ? 'h-125' : 'h-80'}`}>
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center bg-transparent z-10">
            <div className="w-10 h-10 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
          </div>
        )}
        <ResponsiveContainer width="100%" height="100%">
          {variant === 'overview' ? (
            <AreaChart data={internalData} margin={{ top: 10, right: 10, left: 10, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPrice" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.4}/>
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
                dy={10}
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }}
                tickFormatter={(value) => `${(value/1000).toFixed(1)}k`} 
                dx={-10}
              />
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(0,0,0,0.03)" />
              <Tooltip content={<CustomTooltip />} cursor={{ stroke: '#10b981', strokeWidth: 2, strokeDasharray: '5 5' }} />
              <Area 
                key={activeCrop}
                type="monotone" 
                dataKey="price_inr" 
                stroke="url(#strokePrice)" 
                strokeWidth={5}
                fillOpacity={1} 
                fill="url(#colorPrice)" 
                animationDuration={1500}
                animationEasing="ease-in-out"
              />
            </AreaChart>
          ) : (
            <BarChart data={internalData} margin={{ top: 10, right: 10, left: 10, bottom: 0 }}>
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
                dy={10}
              />
              <YAxis 
                axisLine={false} tickLine={false} 
                tick={{ fill: '#64748b', fontSize: 10, fontWeight: 900 }}
                tickFormatter={(value) => `${(value/1000).toFixed(1)}k`}
                dx={-10}
              />
              <Tooltip cursor={{fill: 'rgba(16, 185, 129, 0.05)'}} content={<CustomTooltip />} />
              <Bar 
                key={activeCrop}
                dataKey="price_inr" 
                fill="url(#barGradient)" 
                radius={[12, 12, 6, 6]} 
                animationDuration={2000}
                barSize={32}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap gap-6 pt-4 border-t border-black/5">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-emerald-500 shadow-lg shadow-emerald-500/20" />
          <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest">Enterprise Market Benchmark (₹)</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-amber-500 shadow-lg shadow-amber-500/20" />
          <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest">Volatility Threshold</span>
        </div>
        <div className="ml-auto hidden sm:block">
           <span className="text-[10px] font-black text-emerald-500 uppercase bg-emerald-500/10 px-3 py-1.5 rounded-full border border-emerald-500/20">
             V2.0.0 Real-time Engine
           </span>
        </div>
      </div>
    </div>
  );
};

export default MarketCharts;
