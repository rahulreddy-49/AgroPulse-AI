import React, { useState, useEffect, useCallback } from 'react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { getSpecificMarketPrice } from '../api/service';
import { getDemoMarketData } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';
import { resolveMarketProvenance, type ProvenanceFields } from '../utils/provenance';

interface MarketChartsProps {
  size?: 'medium' | 'large';
  variant?: 'overview' | 'comparison';
  activeCrop?: string;
  onCropChange?: (crop: string) => void;
  dataOverride?: any[];
  provenanceOverride?: ProvenanceFields | null;
  isDemo?: boolean;
  location?: {
    country: string;
    state: string;
    district: string;
    market: string;
  };
}

const MarketCharts: React.FC<MarketChartsProps> = ({
  size = 'medium',
  variant: initialVariant = 'overview',
  activeCrop: externalCrop,
  dataOverride,
  provenanceOverride,
  isDemo = false,
  location,
}) => {
  const [internalData, setInternalData] = useState<any[]>([]);
  const [responseProvenance, setResponseProvenance] = useState<ProvenanceFields | null>(null);
  const [chartType, setChartType] = useState<'overview' | 'comparison'>(initialVariant);
  const [isLoading, setIsLoading] = useState(true);

  const activeCrop = externalCrop || 'Rice';

  const fetchData = useCallback(async () => {
    if (dataOverride && dataOverride.length > 0) {
      const trendData = dataOverride.map((item: any) => ({
        ...item,
        price_inr: Number(item.price_inr ?? item.price ?? 0),
      }));
      setInternalData(trendData);
      setResponseProvenance(provenanceOverride ?? null);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    try {
      if (isDemo) {
        const result = getDemoMarketData(activeCrop);
        setInternalData(result.monthly_trend || []);
        setResponseProvenance(result);
      } else {
        const result = await getSpecificMarketPrice(
          location?.country || 'India',
          location?.state || 'Telangana',
          location?.district || 'Hyderabad',
          location?.market || 'Bowenpally Market',
          activeCrop
        );
        setInternalData(result.monthly_prices || []);
        setResponseProvenance(result);
      }
    } catch (err) {
      console.error('Failed to fetch market chart data:', err);
      const fallback = getDemoMarketData(activeCrop);
      setInternalData(fallback.monthly_trend || []);
      setResponseProvenance(fallback);
    } finally {
      setIsLoading(false);
    }
  }, [activeCrop, dataOverride, provenanceOverride, isDemo, location]);

  const provenance = resolveMarketProvenance(provenanceOverride ?? responseProvenance, isDemo);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const value = payload[0].value;
      return (
        <div className="glass p-3.5 rounded-2xl border border-emerald-500/20 shadow-premium">
          <p className="text-[10px] font-black text-slate-400 uppercase tracking-widest mb-1">{label}</p>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500" />
            <p className="text-lg font-black">{formatCurrency(value)}</p>
          </div>
          <p className="text-[10px] text-emerald-500 font-bold mt-0.5 uppercase">INR / Quintal</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="w-full space-y-6">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h3 className="text-lg font-black tracking-tight leading-none mb-1">
            {provenance.isSynthetic
              ? chartType === 'overview'
                ? 'Simulated Seasonal Price Curve'
                : 'Simulated Monthly Distribution'
              : chartType === 'overview'
              ? 'Observed Price Curve'
              : 'Monthly Price Distribution'}
          </h3>
          <p className="text-[10px] font-black text-slate-400 uppercase tracking-[0.15em]">
            Node: {location?.country || 'India'} / {location?.state || 'Telangana'} /{' '}
            {location?.district || 'Hyderabad'} / {location?.market || 'Bowenpally Market'}
          </p>
          {provenance.isSynthetic && (
            <p className="text-[10px] font-bold text-amber-400 mt-1">
              Verified market data unavailable for this selection — showing synthetic fallback.
            </p>
          )}
        </div>

        <div className="flex items-center gap-2 bg-white/5 p-1 rounded-xl border border-white/10">
          <button
            onClick={() => setChartType('overview')}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all ${
              chartType === 'overview' ? 'bg-emerald-500 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            Area Trend
          </button>
          <button
            onClick={() => setChartType('comparison')}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all ${
              chartType === 'comparison' ? 'bg-emerald-500 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            Monthly Bars
          </button>
        </div>
      </div>

      <div className={`w-full relative ${size === 'large' ? 'h-[420px]' : 'h-72'}`}>
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center z-10">
            <div className="w-9 h-9 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
          </div>
        )}
        <ResponsiveContainer width="100%" height="100%">
          {chartType === 'overview' ? (
            <AreaChart data={internalData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPrice" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.4} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="strokePrice" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#10b981" />
                  <stop offset="100%" stopColor="#f59e0b" />
                </linearGradient>
              </defs>
              <XAxis
                dataKey="month"
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 700 }}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 700 }}
                tickFormatter={(value) => `₹${(value / 1000).toFixed(1)}k`}
              />
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.12)" />
              <Tooltip content={<CustomTooltip />} />
              <Area
                key={`${activeCrop}-area`}
                type="monotone"
                dataKey="price_inr"
                stroke="url(#strokePrice)"
                strokeWidth={4}
                fillOpacity={1}
                fill="url(#colorPrice)"
                animationDuration={800}
              />
            </AreaChart>
          ) : (
            <BarChart data={internalData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="barGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#10b981" />
                  <stop offset="100%" stopColor="#059669" />
                </linearGradient>
              </defs>
              <XAxis
                dataKey="month"
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 700 }}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11, fontWeight: 700 }}
                tickFormatter={(value) => `₹${(value / 1000).toFixed(1)}k`}
              />
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.12)" />
              <Tooltip cursor={{ fill: 'rgba(16, 185, 129, 0.08)' }} content={<CustomTooltip />} />
              <Bar
                key={`${activeCrop}-bar`}
                dataKey="price_inr"
                fill="url(#barGradient)"
                radius={[10, 10, 4, 4]}
                barSize={28}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap items-center gap-6 pt-3 border-t border-white/10">
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
          <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">
            {provenance.isSynthetic
              ? `${activeCrop} Demo Series (₹/qtl)`
              : `${activeCrop} Observed Series (₹/qtl)`}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-amber-500" />
          <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">
            {provenance.sourceName}
            {provenance.asOfDate ? ` • As of ${provenance.asOfDate}` : ''}
          </span>
        </div>
        <div className="ml-auto">
          <span
            className={`text-[10px] font-black uppercase px-3 py-1 rounded-full border ${
              provenance.isSynthetic
                ? 'text-amber-400 bg-amber-500/10 border-amber-500/25'
                : 'text-emerald-500 bg-emerald-500/10 border-emerald-500/20'
            }`}
          >
            {provenance.label}
          </span>
        </div>
      </div>
    </div>
  );
};

export default MarketCharts;
