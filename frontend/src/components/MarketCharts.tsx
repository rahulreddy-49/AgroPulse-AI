import React, { useState, useEffect, useCallback } from 'react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  LabelList,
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
  provenanceOverride?: (ProvenanceFields & {
    market?: string;
    is_state_aggregate?: boolean | null;
    observation_count?: number | null;
  }) | null;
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
  const [responseProvenance, setResponseProvenance] = useState<
    (ProvenanceFields & { market?: string; is_state_aggregate?: boolean | null }) | null
  >(null);
  const [chartType, setChartType] = useState<'overview' | 'comparison'>(initialVariant);
  const [isLoading, setIsLoading] = useState(true);

  const activeCrop = externalCrop || 'Rice';
  const chartHeight = size === 'large' ? 400 : 288;

  const fetchData = useCallback(async () => {
    if (Array.isArray(dataOverride)) {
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
          activeCrop,
          { allow_state_aggregate: false, allow_synthetic_fallback: false }
        );
        setInternalData(result.monthly_prices || []);
        setResponseProvenance(result);
      }
    } catch (err) {
      console.error('Failed to fetch market chart data:', err);
      setInternalData([]);
      setResponseProvenance({
        provenance_status: 'no_verified_market_data',
        is_synthetic: false,
        source_name: 'AGMARKNET Backend Unavailable',
        disclaimer: 'Unable to retrieve verified market price series from backend.',
      });
    } finally {
      setIsLoading(false);
    }
  }, [activeCrop, dataOverride, provenanceOverride, isDemo, location]);

  const effectiveProvenancePayload = provenanceOverride ?? responseProvenance;
  const provenance = resolveMarketProvenance(effectiveProvenancePayload, isDemo);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const isSinglePeriod = internalData.length === 1;
  const isEmpty = internalData.length === 0;
  const effectiveChartType = isSinglePeriod ? 'comparison' : chartType;
  const displayedMarket =
    effectiveProvenancePayload?.market ||
    `${location?.market || 'Bowenpally Market'}, ${location?.district || 'Hyderabad'}`;

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const value = payload[0].value;
      return (
        <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-emerald-500/30 shadow-xl text-slate-900 dark:text-slate-50">
          <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1">
            {label}
          </p>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500" />
            <p className="text-lg font-black">{formatCurrency(value)}</p>
          </div>
          <p className="text-[10px] text-emerald-600 dark:text-emerald-400 font-bold mt-0.5 uppercase">
            INR / Quintal
          </p>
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
              ? effectiveChartType === 'overview'
                ? 'Simulated Seasonal Price Curve'
                : 'Simulated Monthly Distribution'
              : isSinglePeriod
              ? 'Single-Period Verified Price Observation'
              : effectiveChartType === 'overview'
              ? 'Observed Price Curve'
              : 'Monthly Price Distribution'}
          </h3>
          <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-[0.15em]">
            Series Scope: {location?.country || 'India'} / {location?.state || 'Telangana'} / {displayedMarket}
            {provenance.asOfDate ? ` • As of ${provenance.asOfDate}` : ''}
          </p>
          {provenance.isSynthetic ? (
            <p className="text-[10px] font-bold text-amber-600 dark:text-amber-400 mt-1">
              {isDemo
                ? 'Demo simulation mode — synthetic monthly curve for exploration only.'
                : 'Verified market data unavailable for this selection — showing synthetic fallback.'}
            </p>
          ) : isSinglePeriod ? (
            <p className="text-[10px] font-bold text-amber-600 dark:text-amber-400 mt-1">
              Only 1 observation period ({internalData[0].month}) exists — displayed as a bar instead of a trend line.
            </p>
          ) : null}
        </div>

        <div className="flex items-center gap-2 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10">
          <button
            type="button"
            disabled={isSinglePeriod || isEmpty}
            onClick={() => setChartType('overview')}
            title={isSinglePeriod ? 'Trend curve requires 2 or more observation periods' : 'Show area trend'}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
              effectiveChartType === 'overview' && !isEmpty
                ? 'bg-emerald-600 text-white'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            Area Trend
          </button>
          <button
            type="button"
            disabled={isEmpty}
            onClick={() => setChartType('comparison')}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
              effectiveChartType === 'comparison' && !isEmpty
                ? 'bg-emerald-600 text-white'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            Monthly Bars
          </button>
        </div>
      </div>

      <div
        className={`w-full relative ${size === 'large' ? 'h-[400px]' : 'h-[288px]'}`}
        style={{ minHeight: chartHeight }}
      >
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center z-10">
            <div className="w-9 h-9 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
          </div>
        ) : isEmpty ? (
          <div className="h-full w-full rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/40 flex flex-col items-center justify-center p-6 text-center space-y-2">
            <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
              No verified price observations to plot for {activeCrop} at {location?.market || 'this market'}.
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-400 max-w-md">
              {provenance.disclaimer}
            </p>
          </div>
        ) : (
          <ResponsiveContainer
            width="100%"
            height={chartHeight}
            minWidth={0}
            initialDimension={{ width: 640, height: chartHeight }}
          >
            {effectiveChartType === 'overview' ? (
              <AreaChart data={internalData} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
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
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip content={<CustomTooltip />} />
                <Area
                  key={`${activeCrop}-area`}
                  type="monotone"
                  dataKey="price_inr"
                  stroke="url(#strokePrice)"
                  strokeWidth={4}
                  dot={{ r: 4, fill: '#10b981', strokeWidth: 2, stroke: '#ffffff' }}
                  activeDot={{ r: 6 }}
                  fillOpacity={1}
                  fill="url(#colorPrice)"
                  animationDuration={600}
                />
              </AreaChart>
            ) : (
              <BarChart data={internalData} margin={{ top: 20, right: 16, left: 0, bottom: 0 }}>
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
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip cursor={{ fill: 'rgba(16, 185, 129, 0.08)' }} content={<CustomTooltip />} />
                <Bar
                  key={`${activeCrop}-bar`}
                  dataKey="price_inr"
                  fill="url(#barGradient)"
                  radius={[10, 10, 4, 4]}
                  barSize={isSinglePeriod ? 56 : 28}
                >
                  {isSinglePeriod && (
                    <LabelList
                      dataKey="price_inr"
                      position="top"
                      formatter={(v: any) => formatCurrency(Number(v || 0))}
                      style={{ fill: '#059669', fontSize: 12, fontWeight: 800 }}
                    />
                  )}
                </Bar>
              </BarChart>
            )}
          </ResponsiveContainer>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-6 pt-3 border-t border-slate-200 dark:border-white/10">
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
          <span className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">
            {provenance.isSynthetic
              ? `${activeCrop} Demo Series (₹/qtl)`
              : `${activeCrop} Observed Series (₹/qtl)`}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-amber-500" />
          <span className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">
            {provenance.sourceName}
            {provenance.asOfDate ? ` • As of ${provenance.asOfDate}` : ''}
          </span>
        </div>
        <div className="ml-auto">
          <span
            className={`text-[10px] font-black uppercase px-3 py-1 rounded-full border ${
              provenance.isSynthetic || provenance.provenanceStatus === 'no_verified_market_data'
                ? 'text-amber-700 dark:text-amber-400 bg-amber-500/10 border-amber-500/25'
                : 'text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 border-emerald-500/20'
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
