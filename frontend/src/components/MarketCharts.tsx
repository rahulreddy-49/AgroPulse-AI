import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  ComposedChart,
  Line,
  LabelList,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { getSpecificMarketPrice, type VerifiedSeriesMatch } from '../api/service';
import { getDemoMarketData } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';
import {
  resolveMarketProvenance,
  type DailyMarketPoint,
  type MarketPriceResult,
  type MonthlyMarketPoint,
  type ProvenanceFields,
} from '../utils/provenance';

interface MarketChartsProps {
  size?: 'medium' | 'large';
  variant?: 'overview' | 'comparison';
  activeCrop?: string;
  onCropChange?: (crop: string) => void;
  dataOverride?: MonthlyMarketPoint[];
  dailyOverride?: DailyMarketPoint[];
  provenanceOverride?: (ProvenanceFields & Partial<MarketPriceResult>) | null;
  isDemo?: boolean;
  location?: {
    country: string;
    state: string;
    district: string;
    market: string;
  };
  recommendedMarkets?: VerifiedSeriesMatch[];
  onSelectRecommendedMarket?: (match: VerifiedSeriesMatch) => void;
}

type ChartMode = 'daily' | 'monthly' | 'spread';

const MarketCharts: React.FC<MarketChartsProps> = ({
  size = 'medium',
  variant: initialVariant = 'overview',
  activeCrop: externalCrop,
  dataOverride,
  dailyOverride,
  provenanceOverride,
  isDemo = false,
  location,
  recommendedMarkets = [],
  onSelectRecommendedMarket,
}) => {
  const hasOverride = Array.isArray(dataOverride);
  const [monthlyData, setMonthlyData] = useState<MonthlyMarketPoint[]>([]);
  const [dailyData, setDailyData] = useState<DailyMarketPoint[]>([]);
  const [responseProvenance, setResponseProvenance] = useState<
    (ProvenanceFields & Partial<MarketPriceResult>) | null
  >(null);
  const [chartMode, setChartMode] = useState<ChartMode>(
    initialVariant === 'comparison' ? 'monthly' : 'daily'
  );
  const [isLoading, setIsLoading] = useState(!hasOverride);

  const activeCrop = externalCrop || 'Turmeric';
  const chartHeight = size === 'large' ? 400 : 288;

  const effectiveMonthlyData = useMemo<MonthlyMarketPoint[]>(() => {
    if (!hasOverride) return monthlyData;
    return (dataOverride || []).map((item: any) => ({
      ...item,
      price_inr: Number(item.price_inr ?? item.price ?? 0),
    }));
  }, [hasOverride, dataOverride, monthlyData]);

  const effectiveDailyData = useMemo<DailyMarketPoint[]>(() => {
    if (Array.isArray(dailyOverride)) return dailyOverride;
    if (hasOverride && Array.isArray(provenanceOverride?.daily_series)) {
      return provenanceOverride.daily_series;
    }
    return hasOverride ? [] : dailyData;
  }, [dailyOverride, hasOverride, provenanceOverride, dailyData]);

  const fetchData = useCallback(async () => {
    if (hasOverride) {
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    try {
      if (isDemo) {
        const result = getDemoMarketData(activeCrop);
        setMonthlyData(result.monthly_trend || []);
        setDailyData([]);
        setResponseProvenance(result);
      } else {
        const result = await getSpecificMarketPrice(
          location?.country || 'India',
          location?.state || 'Telangana',
          location?.district || 'Nizamabad',
          location?.market || 'Nizamabad Turmeric Yard',
          activeCrop,
          { allow_state_aggregate: false, allow_synthetic_fallback: false }
        );
        setMonthlyData(result.monthly_prices || []);
        setDailyData(result.daily_series || []);
        setResponseProvenance(result);
      }
    } catch (err) {
      console.error('Failed to fetch market chart data:', err);
      setMonthlyData([]);
      setDailyData([]);
      setResponseProvenance({
        provenance_status: 'no_verified_market_data',
        is_synthetic: false,
        source_name: 'AGMARKNET Backend Unavailable',
        disclaimer: 'Unable to retrieve verified market price series from backend.',
      });
    } finally {
      setIsLoading(false);
    }
  }, [activeCrop, hasOverride, isDemo, location]);

  const effectivePayload = provenanceOverride ?? responseProvenance;
  const provenance = resolveMarketProvenance(effectivePayload, isDemo);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Automatically pick Daily History when genuine daily rows exist, else Monthly Avg
  const hasDaily = effectiveDailyData.length > 0 && !provenance.isSynthetic;
  const activeMode: ChartMode =
    !hasDaily && chartMode !== 'monthly' ? 'monthly' : chartMode;

  const activeData = useMemo(() => {
    if (activeMode === 'monthly') return effectiveMonthlyData;
    return effectiveDailyData;
  }, [activeMode, effectiveDailyData, effectiveMonthlyData]);

  const isSinglePoint = activeData.length === 1;
  const isEmpty = activeData.length === 0;

  const displayedMarket =
    effectivePayload?.market ||
    `${location?.market || 'Nizamabad Turmeric Yard'}, ${location?.district || 'Nizamabad'}`;
  const varietyLabel =
    effectivePayload?.selected_variety !== undefined && effectivePayload?.selected_variety !== null
      ? `${effectivePayload.selected_variety || 'Standard'} / ${effectivePayload.selected_grade || 'Standard'}`
      : null;

  const yDomain = useMemo<[number | 'auto', number | 'auto']>(() => {
    if (activeData.length === 0) return ['auto', 'auto'];
    const nums: number[] = [];
    for (const pt of activeData as any[]) {
      if (typeof pt.modal_price === 'number') nums.push(pt.modal_price);
      if (typeof pt.price_inr === 'number') nums.push(pt.price_inr);
      if (activeMode === 'spread') {
        if (typeof pt.min_price === 'number') nums.push(pt.min_price);
        if (typeof pt.max_price === 'number') nums.push(pt.max_price);
      }
    }
    if (!nums.length) return ['auto', 'auto'];
    const mn = Math.min(...nums);
    const mx = Math.max(...nums);
    const pad = Math.max((mx - mn) * 0.12, 40);
    return [Math.max(0, Math.floor(mn - pad)), Math.ceil(mx + pad)];
  }, [activeData, activeMode]);

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (!active || !payload || !payload.length) return null;
    const item = payload[0]?.payload || {};

    if (activeMode === 'monthly') {
      const value = Number(item.price_inr ?? payload[0].value ?? 0);
      return (
        <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-emerald-500/30 shadow-xl text-slate-900 dark:text-slate-50 space-y-1">
          <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-widest">
            {label} • Monthly Arithmetic Mean
          </p>
          <p className="text-lg font-black">{formatCurrency(value)} <span className="text-[11px] font-bold text-emerald-600 dark:text-emerald-400">/ qtl</span></p>
          {item.observation_count != null && (
            <p className="text-[11px] text-slate-600 dark:text-slate-300">
              {item.observation_count} obs across {item.distinct_dates} date(s)
              {item.min_price != null && item.max_price != null
                ? ` • Range: ${formatCurrency(item.min_price)}–${formatCurrency(item.max_price)}`
                : ''}
            </p>
          )}
        </div>
      );
    }

    return (
      <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-emerald-500/30 shadow-xl text-slate-900 dark:text-slate-50 space-y-1 max-w-xs">
        <p className="text-[10px] font-black text-emerald-700 dark:text-emerald-400 uppercase tracking-widest">
          Arrival Date: {item.arrival_date || label}
        </p>
        <p className="text-lg font-black">
          Modal: {formatCurrency(item.modal_price)}{' '}
          <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">
            ({item.price_unit || 'INR/quintal'})
          </span>
        </p>
        <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
          Min: {formatCurrency(item.min_price)} • Max: {formatCurrency(item.max_price)}
        </p>
        <p className="text-[10px] text-slate-500 dark:text-slate-400">
          {item.market} • {item.variety || 'Standard'} / {item.grade || 'Standard'}
        </p>
      </div>
    );
  };

  return (
    <div className="w-full space-y-5 min-w-0">
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-3 sm:gap-4 min-w-0">
        <div className="min-w-0 space-y-1 flex-1 w-full">
          <h3 className="text-base sm:text-lg font-black tracking-tight leading-tight text-slate-900 dark:text-white break-words">
            {provenance.isSynthetic
              ? 'Simulated Seasonal Price Curve'
              : isSinglePoint
              ? 'Single-Period Verified Price Observation'
              : activeMode === 'daily'
              ? 'Daily Verified Mandi Observations'
              : activeMode === 'spread'
              ? 'Daily Min / Modal / Max Price Spread'
              : 'Monthly Arithmetic Average (Derived from Daily Records)'}
          </h3>
          <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-[0.12em] break-words">
            Series: {displayedMarket}
            {varietyLabel ? ` • ${varietyLabel}` : ''}
            {effectivePayload?.earliest_date && effectivePayload?.latest_date
              ? ` • ${effectivePayload.earliest_date} to ${effectivePayload.latest_date}`
              : ''}
            {effectivePayload?.total_observations != null && effectivePayload.total_observations > 0
              ? ` • ${effectivePayload.total_observations} obs (${effectivePayload.distinct_dates_count ?? activeData.length} dates)`
              : ''}
          </p>
          {provenance.isSynthetic ? (
            <p className="text-[10px] font-bold text-amber-700 dark:text-amber-400">
              {isDemo
                ? 'Demo simulation mode — synthetic monthly curve for exploration only.'
                : 'Verified market data unavailable for this selection — showing synthetic fallback.'}
            </p>
          ) : isSinglePoint ? (
            <p className="text-[10px] font-bold text-amber-700 dark:text-amber-400">
              Only 1 observation point exists — displayed as a bar instead of an interpolated trend line.
            </p>
          ) : activeMode === 'monthly' && effectivePayload?.monthly_aggregation_method ? (
            <p className="text-[10px] font-semibold text-slate-600 dark:text-slate-400">
              Aggregation: Arithmetic mean of verified modal prices per calendar month (missing dates omitted).
            </p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10 max-w-full">
          <button
            type="button"
            disabled={!hasDaily || isEmpty}
            onClick={() => setChartMode('daily')}
            title={!hasDaily ? 'Requires verified daily observations' : 'Plot verified arrival dates'}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
              activeMode === 'daily' && !isEmpty
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            Daily History
          </button>
          <button
            type="button"
            disabled={isEmpty}
            onClick={() => setChartMode('monthly')}
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
              activeMode === 'monthly' && !isEmpty
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            Monthly Avg
          </button>
          <button
            type="button"
            disabled={!hasDaily || isSinglePoint || isEmpty}
            onClick={() => setChartMode('spread')}
            title={
              !hasDaily || isSinglePoint
                ? 'Price spread requires 2+ verified daily observations'
                : 'Plot verified min, modal, and max prices'
            }
            className={`px-3 py-1.5 rounded-lg text-[10px] font-black uppercase tracking-wider transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
              activeMode === 'spread' && !isEmpty
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            Price Spread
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
          <div className="min-h-full w-full rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/40 flex flex-col items-center justify-center p-5 text-center space-y-3">
            <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
              {`No verified price observations to plot for ${activeCrop} at ${location?.market || 'this market'}.`}
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-400 max-w-md">
              {provenance.disclaimer}
            </p>
            {recommendedMarkets.length > 0 && onSelectRecommendedMarket ? (
              <div className="pt-1 space-y-1.5 max-w-lg">
                <p className="text-[10px] font-black uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                  Switch to a Verified {activeCrop} Market:
                </p>
                <div className="flex flex-wrap items-center justify-center gap-1.5">
                  {recommendedMarkets.slice(0, 3).map((m) => (
                    <button
                      key={`${m.market}-${m.variety}-${m.grade}`}
                      type="button"
                      onClick={() => onSelectRecommendedMarket(m)}
                      className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-emerald-600 hover:bg-emerald-700 text-white transition-colors cursor-pointer"
                    >
                      {`${m.market} (${m.state}) • ${m.distinct_dates}d`}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-[11px] font-semibold text-amber-700 dark:text-amber-400">
                Tip: Crops tagged with green day counts (e.g., 219d, 376d, 11d) in the Crop Selector have verified AGMARKNET history.
              </p>
            )}
          </div>
        ) : (
          <ResponsiveContainer
            width="100%"
            height={chartHeight}
            minWidth={0}
            initialDimension={{ width: 640, height: chartHeight }}
          >
            {isSinglePoint ? (
              <BarChart data={activeData} margin={{ top: 24, right: 16, left: 0, bottom: 0 }}>
                <XAxis
                  dataKey={activeMode === 'monthly' ? 'month' : 'arrival_date'}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                />
                <YAxis
                  domain={yDomain}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                  tickFormatter={(value) => `₹${(Number(value) / 1000).toFixed(1)}k`}
                />
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip cursor={{ fill: 'rgba(16, 185, 129, 0.08)' }} content={<CustomTooltip />} />
                <Bar
                  dataKey={activeMode === 'monthly' ? 'price_inr' : 'modal_price'}
                  fill="#10b981"
                  radius={[10, 10, 4, 4]}
                  barSize={56}
                >
                  <LabelList
                    dataKey={activeMode === 'monthly' ? 'price_inr' : 'modal_price'}
                    position="top"
                    formatter={(v: any) => formatCurrency(Number(v || 0))}
                    style={{ fill: '#10b981', fontSize: 12, fontWeight: 800 }}
                  />
                </Bar>
              </BarChart>
            ) : activeMode === 'daily' ? (
              <AreaChart data={effectiveDailyData} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="dailyPriceFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis
                  dataKey="arrival_date"
                  axisLine={false}
                  tickLine={false}
                  minTickGap={28}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                />
                <YAxis
                  domain={yDomain}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                  tickFormatter={(value) => `₹${(Number(value) / 1000).toFixed(1)}k`}
                />
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip content={<CustomTooltip />} />
                <Area
                  key={`${activeCrop}-${varietyLabel || 'default'}-daily`}
                  type="monotone"
                  dataKey="modal_price"
                  stroke="#10b981"
                  strokeWidth={2.5}
                  dot={effectiveDailyData.length <= 45 ? { r: 3, fill: '#10b981', strokeWidth: 1.5, stroke: '#ffffff' } : false}
                  activeDot={{ r: 5 }}
                  fillOpacity={1}
                  fill="url(#dailyPriceFill)"
                  animationDuration={500}
                />
              </AreaChart>
            ) : activeMode === 'spread' ? (
              <ComposedChart data={effectiveDailyData} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
                <XAxis
                  dataKey="arrival_date"
                  axisLine={false}
                  tickLine={false}
                  minTickGap={28}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                />
                <YAxis
                  domain={yDomain}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                  tickFormatter={(value) => `₹${(Number(value) / 1000).toFixed(1)}k`}
                />
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip content={<CustomTooltip />} />
                <Line
                  type="monotone"
                  dataKey="max_price"
                  name="Max Price"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="modal_price"
                  name="Modal Price"
                  stroke="#10b981"
                  strokeWidth={2.8}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="min_price"
                  name="Min Price"
                  stroke="#38bdf8"
                  strokeWidth={2}
                  dot={false}
                />
              </ComposedChart>
            ) : (
              <BarChart data={effectiveMonthlyData} margin={{ top: 16, right: 16, left: 0, bottom: 0 }}>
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
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                />
                <YAxis
                  domain={yDomain}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 700 }}
                  tickFormatter={(value) => `₹${(Number(value) / 1000).toFixed(1)}k`}
                />
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148,163,184,0.18)" />
                <Tooltip cursor={{ fill: 'rgba(16, 185, 129, 0.08)' }} content={<CustomTooltip />} />
                <Bar
                  key={`${activeCrop}-monthly-bar`}
                  dataKey="price_inr"
                  fill="url(#barGradient)"
                  radius={[8, 8, 4, 4]}
                  barSize={26}
                />
              </BarChart>
            )}
          </ResponsiveContainer>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-4 pt-3 border-t border-slate-200 dark:border-white/10">
        {activeMode === 'spread' && hasDaily ? (
          <div className="flex flex-wrap items-center gap-4 text-[10px] font-black uppercase tracking-wider text-slate-600 dark:text-slate-300">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block" /> Max
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" /> Modal
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-sky-400 inline-block" /> Min
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <div className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
            <span className="text-[10px] font-black text-slate-600 dark:text-slate-400 uppercase tracking-widest">
              {provenance.isSynthetic
                ? `${activeCrop} Demo Series (₹/qtl)`
                : `${activeCrop} Observed Series (₹/qtl)`}
            </span>
          </div>
        )}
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
