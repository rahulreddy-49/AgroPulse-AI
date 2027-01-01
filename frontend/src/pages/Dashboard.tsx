import React, { useState, useEffect, useCallback, lazy, Suspense, useMemo } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  LayoutDashboard,
  TrendingUp,
  CloudRain,
  ShoppingCart,
  MessageSquare,
  UploadCloud,
  Search,
  RefreshCcw,
  Zap,
  AlertTriangle,
  Sparkles,
  Globe,
  MapPin,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { DataStateBanner, TabBar } from '../components/ui';
import FarmerDashboardOverview from '../components/dashboard/FarmerDashboardOverview';
import LocationSelector from '../components/LocationSelector';
import CropSelector from '../components/CropSelector';
import cropsData from '../data/crops.json';
import { useAuth } from '../context/AuthContext';
import { fetchWorkspaceOverview, trackWorkspaceActivity } from '../api/workspaceService';
import type { WorkspaceOverviewResponse } from '../types/workspace';

const WeatherPanel = lazy(() => import('../components/WeatherPanel'));
const PricePrediction = lazy(() => import('../components/PredictionCard'));
const MarketCharts = lazy(() => import('../components/MarketCharts'));
const AITutor = lazy(() => import('../components/AITutor'));
const DataUpload = lazy(() => import('../components/DataUpload'));
const LocationMap = lazy(() => import('../components/LocationMap'));
const GeoIntelligenceMap = lazy(() => import('../components/GeoIntelligenceMap'));
const DiseaseScanner = lazy(() => import('../components/DiseaseScanner'));
const ArbitragePanel = lazy(() => import('../components/ArbitragePanel'));
const CrossMandiIntelligenceView = lazy(() => import('../components/markets/CrossMandiIntelligenceView'));
const ProfitSimulator = lazy(() => import('../components/ProfitSimulator'));
const GlobalExplorerPage = lazy(() => import('../pages/GlobalExplorerPage'));
const StatisticalForecastPage = lazy(() => import('../pages/StatisticalForecastPage'));
const BenchmarkReferenceCards = lazy(() => import('../components/BenchmarkReferenceCards'));

export interface VerifiedSeriesPreset {
  id: string;
  label: string;
  crop: string;
  country: string;
  state: string;
  district: string;
  market: string;
  canonicalMarketId: string;
  variety: string;
  grade: string;
  lat: number;
  lng: number;
  summary: string;
}

export const VERIFIED_MARKET_PRESETS: VerifiedSeriesPreset[] = [
  {
    id: 'turmeric_nizamabad_finger',
    label: 'Turmeric — Nizamabad',
    crop: 'Turmeric',
    country: 'India',
    state: 'Telangana',
    district: 'Nizamabad',
    market: 'Nizamabad Turmeric Yard',
    canonicalMarketId: 'india_telangana_nizamabad_nizamabad-turmeric-yard',
    variety: 'Finger',
    grade: 'Local',
    lat: 18.6725,
    lng: 78.0941,
    summary: '219 dates (Finger / Local)',
  },
  {
    id: 'wheat_banthara_dara',
    label: 'Wheat — Banthara',
    crop: 'Wheat',
    country: 'India',
    state: 'Uttar Pradesh',
    district: 'Lucknow',
    market: 'Banthara APMC',
    canonicalMarketId: 'IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc',
    variety: 'Dara',
    grade: 'FAQ',
    lat: 26.8305,
    lng: 80.88996,
    summary: '376 dates (Dara / FAQ)',
  },
  {
    id: 'wheat_bijawar_mill',
    label: 'Wheat — Bijawar',
    crop: 'Wheat',
    country: 'India',
    state: 'Madhya Pradesh',
    district: 'Chhatarpur',
    market: 'Bijawar APMC',
    canonicalMarketId: 'IN_AGMARKNET_madhya_pradesh_chhatarpur_bijawar_apmc',
    variety: 'Mill Quality',
    grade: 'Non-FAQ',
    lat: 24.759255,
    lng: 79.71069,
    summary: '287 dates (Mill Quality)',
  },
  {
    id: 'wheat_abohar_other',
    label: 'Wheat — Abohar',
    crop: 'Wheat',
    country: 'India',
    state: 'Punjab',
    district: 'Fazilka',
    market: 'Abohar APMC',
    canonicalMarketId: 'IN_AGMARKNET_punjab_fazilka_abohar_apmc',
    variety: 'Other',
    grade: 'FAQ',
    lat: 30.375615,
    lng: 74.19189,
    summary: '95 dates (Other / FAQ)',
  },
  {
    id: 'wheat_nawanshahar_medium',
    label: 'Wheat — Nawanshahar',
    crop: 'Wheat',
    country: 'India',
    state: 'Punjab',
    district: 'Nawanshahr',
    market: 'Nawanshahar APMC',
    canonicalMarketId: 'IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc',
    variety: 'Medium',
    grade: 'FAQ',
    lat: 31.126875,
    lng: 76.15331,
    summary: '73 dates (Medium / FAQ)',
  },
];

import {
  API_BASE_URL,
  fetchRecommendedSeries,
  getModelInfo,
  getSpecificMarketPrice,
  type VerifiedCropSummaryItem,
  type VerifiedSeriesMatch,
} from '../api/service';
import { getDemoMarketData } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';
import { resolveMarketProvenance, resolvePredictionProvenance } from '../utils/provenance';

interface DashboardProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const VALID_DASHBOARD_TABS = new Set([
  'overview',
  'global-explorer',
  'statistical-forecast',
  'ai-health',
  'arbitrage',
  'prediction',
  'weather',
  'market',
  'tutor',
  'upload',
]);

const Dashboard: React.FC<DashboardProps> = ({ toggleDarkMode, isDarkMode }) => {
  const locationPath = useLocation();
  const { isAuthenticated, hasPermission } = useAuth();
  const searchParams = new URLSearchParams(locationPath.search);
  const isDemo = searchParams.get('mode') === 'demo';
  const requestedTab = searchParams.get('tab');
  const initialTab = requestedTab && VALID_DASHBOARD_TABS.has(requestedTab) ? requestedTab : 'overview';

  const [activeTab, setActiveTab] = useState(initialTab);
  const [workspaceOverview, setWorkspaceOverview] = useState<WorkspaceOverviewResponse | null>(null);

  useEffect(() => {
    if (!isAuthenticated || isDemo) {
      setWorkspaceOverview(null);
      return;
    }
    const controller = new AbortController();
    fetchWorkspaceOverview(controller.signal)
      .then((res) => setWorkspaceOverview(res))
      .catch(() => {});
    return () => controller.abort();
  }, [isAuthenticated, isDemo]);

  useEffect(() => {
    if (requestedTab && VALID_DASHBOARD_TABS.has(requestedTab)) {
      setActiveTab(requestedTab);
    }
  }, [requestedTab]);
  const [isMobileLocationOpen, setIsMobileLocationOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedCrop, setSelectedCrop] = useState(VERIFIED_MARKET_PRESETS[0].crop);
  const [selectedVariety, setSelectedVariety] = useState<string | null>(VERIFIED_MARKET_PRESETS[0].variety);
  const [selectedGrade, setSelectedGrade] = useState<string | null>(VERIFIED_MARKET_PRESETS[0].grade);
  const [selectedCanonicalMarketId, setSelectedCanonicalMarketId] = useState<string | null>(
    VERIFIED_MARKET_PRESETS[0].canonicalMarketId
  );
  const [viewScope, setViewScope] = useState<'exact' | 'state_aggregate'>('exact');
  const [locationLockedByUser, setLocationLockedByUser] = useState(false);
  const [verifiedCropsSummary, setVerifiedCropsSummary] = useState<VerifiedCropSummaryItem[]>([]);
  const [benchmarkCropIds, setBenchmarkCropIds] = useState<string[]>([]);
  const [recommendedMarketsForCrop, setRecommendedMarketsForCrop] = useState<VerifiedSeriesMatch[]>([]);
  const [autoMatchedNote, setAutoMatchedNote] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState(new Date());
  const [searchQuery, setSearchQuery] = useState('');

  const [marketData, setMarketData] = useState<any>(null);
  const [modelHealth, setModelHealth] = useState<{
    version: string;
    r2: number;
    trainingSource: string;
    provenanceStatus: string;
    isVerifiedRealData: boolean;
    modelUpdatedAt: string | null;
    isSynthetic: boolean;
  }>({
    version: '2.0.0',
    r2: 0.9582,
    trainingSource: 'synthetic_baseline',
    provenanceStatus: 'synthetic',
    isVerifiedRealData: false,
    modelUpdatedAt: null,
    isSynthetic: true,
  });
  const [error, setError] = useState<string | null>(null);

  const [metrics, setMetrics] = useState({
    avg_price_inr: 0,
    highest_price_inr: 0,
    lowest_price_inr: 0,
    volatility_index: 0,
    demand_score: 0,
  });

  const [location, setLocation] = useState({
    country: VERIFIED_MARKET_PRESETS[0].country,
    state: VERIFIED_MARKET_PRESETS[0].state,
    district: VERIFIED_MARKET_PRESETS[0].district,
    market: VERIFIED_MARKET_PRESETS[0].market,
    lat: VERIFIED_MARKET_PRESETS[0].lat,
    lng: VERIFIED_MARKET_PRESETS[0].lng,
  });

  const applyVerifiedPreset = useCallback((preset: VerifiedSeriesPreset) => {
    setLocationLockedByUser(false);
    setAutoMatchedNote(null);
    setSelectedCrop(preset.crop);
    setSelectedVariety(preset.variety);
    setSelectedGrade(preset.grade);
    setSelectedCanonicalMarketId(preset.canonicalMarketId);
    setViewScope('exact');
    setLocation({
      country: preset.country,
      state: preset.state,
      district: preset.district,
      market: preset.market,
      lat: preset.lat,
      lng: preset.lng,
    });
  }, []);

  const applyRecommendedSeriesMatch = useCallback((match: VerifiedSeriesMatch, reason?: string) => {
    setSelectedCrop(match.display_crop || selectedCrop);
    setSelectedVariety(match.variety ?? null);
    setSelectedGrade(match.grade ?? null);
    setSelectedCanonicalMarketId(match.canonical_market_id ?? null);
    setViewScope('exact');
    setAutoMatchedNote(
      reason ||
        `Matched to verified AGMARKNET market ${match.market} (${match.district}, ${match.state}) — ${match.observation_count} obs.`
    );
    setLocation((prev) => ({
      country: match.country || 'India',
      state: match.state,
      district: match.district,
      market: match.market,
      lat: typeof match.lat === 'number' ? match.lat : prev.lat,
      lng: typeof match.lng === 'number' ? match.lng : prev.lng,
    }));
  }, [selectedCrop]);

  const verifiedCropStats = useMemo(() => {
    const map: Record<string, { obs: number; dates: number; summary: VerifiedCropSummaryItem }> = {};
    for (const item of verifiedCropsSummary) {
      const payload = {
        obs: item.total_observations,
        dates: item.best_series.distinct_dates,
        summary: item,
      };
      if (item.display_crop) map[item.display_crop.toLowerCase()] = payload;
      if (item.canonical_crop_id) map[item.canonical_crop_id.toLowerCase()] = payload;
    }
    return map;
  }, [verifiedCropsSummary]);

  const benchmarkCropNames = useMemo(() => {
    const set = new Set<string>();
    for (const cid of benchmarkCropIds) {
      set.add(cid.toLowerCase());
      const entry = verifiedCropStats[cid.toLowerCase()];
      if (entry?.summary?.display_crop) set.add(entry.summary.display_crop.toLowerCase());
    }
    return set;
  }, [benchmarkCropIds, verifiedCropStats]);

  const handleManualCropChange = useCallback((nextCrop: string) => {
    setSelectedCrop(nextCrop);
    setViewScope('exact');
    setAutoMatchedNote(null);
    if (isAuthenticated && !isDemo) {
      const normCropId = nextCrop.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_');
      void trackWorkspaceActivity({
        activity_type: 'VIEW_COMMODITY',
        resource_type: 'crop',
        resource_id: normCropId,
        metadata: { display_name: nextCrop.trim() },
      });
    }

    if (!isDemo && !locationLockedByUser) {
      const presetMatch = VERIFIED_MARKET_PRESETS.find(
        (p) => p.crop.toLowerCase() === nextCrop.trim().toLowerCase()
      );
      if (presetMatch) {
        setSelectedVariety(presetMatch.variety);
        setSelectedGrade(presetMatch.grade);
        setSelectedCanonicalMarketId(presetMatch.canonicalMarketId);
        setAutoMatchedNote(
          `Showing verified market ${presetMatch.market} (${presetMatch.district}, ${presetMatch.state}) for ${nextCrop}.`
        );
        setLocation({
          country: presetMatch.country,
          state: presetMatch.state,
          district: presetMatch.district,
          market: presetMatch.market,
          lat: presetMatch.lat,
          lng: presetMatch.lng,
        });
        return;
      }

      const norm = nextCrop.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_');
      const matched =
        verifiedCropStats[nextCrop.trim().toLowerCase()] || verifiedCropStats[norm];
      if (matched?.summary?.best_series) {
        const bs = matched.summary.best_series;
        setSelectedVariety(bs.variety ?? null);
        setSelectedGrade(bs.grade ?? null);
        setSelectedCanonicalMarketId(bs.canonical_market_id ?? null);
        setAutoMatchedNote(
          `Showing verified AGMARKNET market ${bs.market} (${bs.district}, ${bs.state}) — ${bs.observation_count} obs for ${nextCrop}.`
        );
        setLocation((prev) => ({
          country: bs.country || 'India',
          state: bs.state,
          district: bs.district,
          market: bs.market,
          lat: typeof bs.lat === 'number' ? bs.lat : prev.lat,
          lng: typeof bs.lng === 'number' ? bs.lng : prev.lng,
        }));
        return;
      }
    }

    setSelectedVariety(null);
    setSelectedGrade(null);
  }, [isDemo, locationLockedByUser, verifiedCropStats]);

  const handleManualLocationChange = useCallback((newLoc: any) => {
    setLocationLockedByUser(true);
    setAutoMatchedNote(null);
    setSelectedVariety(null);
    setSelectedGrade(null);
    setSelectedCanonicalMarketId(null);
    setViewScope('exact');
    setLocation((prev) => ({
      ...prev,
      ...newLoc,
      lat: newLoc.lat ?? prev.lat,
      lng: newLoc.lng ?? prev.lng,
    }));
  }, []);

  const allCropNames = useMemo(() => {
    const names = new Set<string>();
    Object.values(cropsData).forEach((arr) => arr.forEach((c) => names.add(c)));
    return Array.from(names);
  }, []);

  const refreshModelInfo = useCallback(async () => {
    if (isDemo) return;
    try {
      const info = await getModelInfo();
      const source = info.training_source || 'synthetic_baseline';
      setModelHealth({
        version: info.version || '2.0.0',
        r2: typeof info.r2 === 'number' ? info.r2 : 0.95,
        trainingSource: source,
        provenanceStatus: info.provenance_status || (source === 'synthetic_baseline' ? 'synthetic' : 'user_uploaded_unverified'),
        isVerifiedRealData: Boolean(info.is_verified_real_data),
        modelUpdatedAt: info.model_updated_at ?? null,
        isSynthetic: typeof info.is_synthetic === 'boolean' ? info.is_synthetic : source === 'synthetic_baseline',
      });
    } catch {
      // Keep default if offline
    }
  }, [isDemo]);

  useEffect(() => {
    refreshModelInfo();
  }, [refreshModelInfo]);

  useEffect(() => {
    if (isDemo) return;
    const controller = new AbortController();
    fetchRecommendedSeries(undefined, 25, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setVerifiedCropsSummary(res.verified_crops || []);
          setBenchmarkCropIds(res.benchmark_crop_ids || []);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, [isDemo]);

  useEffect(() => {
    if (isDemo || !selectedCrop) {
      setRecommendedMarketsForCrop([]);
      return;
    }
    const controller = new AbortController();
    fetchRecommendedSeries(selectedCrop, 6, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setRecommendedMarketsForCrop(res.matches || []);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setRecommendedMarketsForCrop([]);
      });
    return () => controller.abort();
  }, [isDemo, selectedCrop]);

  const fetchMetrics = useCallback(async () => {
    setIsLoading(true);
    setError(null);

    if (isDemo) {
      const data = getDemoMarketData(selectedCrop);
      setMarketData({
        crop: selectedCrop,
        market: `${location.market}, ${location.district}`,
        price_per_quintal: data.avg_price_inr,
        volatility: Number((data.volatility_index * 100).toFixed(1)),
        demand_index: data.demand_score,
        trend: 'Rising',
        monthly_prices: data.monthly_trend,
        data_classification: data.data_classification,
        source_name: data.source_name,
        as_of_date: data.as_of_date,
        is_synthetic: data.is_synthetic,
        disclaimer: data.disclaimer,
      });
      setMetrics(data);
      setLastUpdated(new Date());
      setIsLoading(false);
      return;
    }

    try {
      const data = await getSpecificMarketPrice(
        location.country || 'India',
        location.state || 'Telangana',
        location.district || 'Nizamabad',
        location.market || 'Nizamabad Turmeric Yard',
        selectedCrop,
        {
          canonical_market_id: selectedCanonicalMarketId,
          variety: selectedVariety,
          grade: selectedGrade,
          limit: 500,
          allow_state_aggregate: viewScope === 'state_aggregate',
          allow_synthetic_fallback: false,
        }
      );
      setMarketData(data);
      setMetrics({
        avg_price_inr: data.price_per_quintal,
        highest_price_inr: data.highest_price_inr || 0,
        lowest_price_inr: data.lowest_price_inr || 0,
        volatility_index: data.volatility / 100,
        demand_score: data.demand_index,
      });
      setLastUpdated(new Date());
    } catch (err) {
      console.error('Failed to fetch market price:', err);
      setError(`Unable to fetch market metrics from backend API (${API_BASE_URL || 'unconfigured endpoint'}).`);
    } finally {
      setIsLoading(false);
    }
  }, [
    isDemo,
    location.country,
    location.state,
    location.district,
    location.market,
    selectedCrop,
    selectedCanonicalMarketId,
    selectedVariety,
    selectedGrade,
    viewScope,
  ]);

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, isDemo ? 8000 : 45000);
    return () => clearInterval(interval);
  }, [fetchMetrics, isDemo]);

  const menuItems = useMemo(
    () => [
      { id: 'overview', icon: LayoutDashboard, label: 'Farmer Overview', sub: 'Farm & Market Hub' },
      { id: 'market', icon: ShoppingCart, label: 'Market Analytics', sub: 'Price Trend Curves' },
      { id: 'weather', icon: CloudRain, label: 'Climate Intel', sub: 'Weather & Advice' },
      isDemo
        ? { id: 'arbitrage', icon: TrendingUp, label: 'Market Arbitrage', sub: 'Simulated Spreads' }
        : { id: 'arbitrage', icon: TrendingUp, label: 'Cross-Mandi Intel', sub: 'Verified Spreads' },
      { id: 'statistical-forecast', icon: TrendingUp, label: 'Forecasts', sub: 'Verified Baselines' },
      { id: 'global-explorer', icon: Globe, label: 'Global Explorer', sub: 'Geo, LGD & 198 Crops' },
      { id: 'prediction', icon: Zap, label: 'ML Price Engine', sub: 'Forecast & Simulator' },
      { id: 'ai-health', icon: Sparkles, label: 'Leaf Screening', sub: 'Heuristic Scanner' },
      { id: 'tutor', icon: MessageSquare, label: 'AI Strategy Tutor', sub: 'Agronomy Chat' },
      ...(isDemo || hasPermission('ADMIN_ML_UPLOAD')
        ? [{ id: 'upload', icon: UploadCloud, label: 'Data Lab', sub: 'CSV Retraining' }]
        : []),
    ],
    [hasPermission, isDemo]
  );

  const marketProvenance = resolveMarketProvenance(marketData, isDemo);
  const isNoVerifiedMarket =
    !isDemo &&
    marketData?.provenance_status === 'no_verified_market_data' &&
    marketData?.is_synthetic === false;
  const hasVolatilityHistory = marketProvenance.isSynthetic
    ? true
    : Boolean(
        marketData?.volatility_available ??
          ((marketData?.distinct_dates_count ?? marketData?.monthly_prices?.length ?? 0) >= 2)
      );
  const hasDemandData = marketProvenance.isSynthetic
    ? true
    : Boolean(marketData?.demand_available && Number(marketData?.demand_index) > 0);
  const modelProvenance = resolvePredictionProvenance(
    {
      training_source: modelHealth.trainingSource,
      provenance_status: modelHealth.provenanceStatus,
      is_verified_real_data: modelHealth.isVerifiedRealData,
      model_updated_at: modelHealth.modelUpdatedAt,
      is_synthetic: modelHealth.isSynthetic,
    },
    modelHealth.isSynthetic,
    isDemo
  );

  const searchMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return { tabs: [], crops: [] };
    return {
      tabs: menuItems.filter((m) => m.label.toLowerCase().includes(q) || m.sub.toLowerCase().includes(q)).slice(0, 4),
      crops: allCropNames.filter((c) => c.toLowerCase().includes(q)).slice(0, 5),
    };
  }, [searchQuery, allCropNames]);

  const MetricCard = ({ title, value, icon: Icon, colorClass, isCurrency = false, subLabel, detailText }: any) => (
    <motion.div
      whileHover={{ y: -3 }}
      className="glass p-4 sm:p-5 rounded-3xl shadow-premium relative overflow-hidden transition-all min-w-0"
    >
      <div className={`absolute -right-4 -top-4 w-24 h-24 blur-3xl opacity-15 pointer-events-none ${colorClass}`} />
      <div className="space-y-2.5 relative z-10 min-w-0">
        <div className="flex items-start justify-between gap-2.5 min-w-0">
          <p className="text-[10px] font-black tracking-widest text-slate-500 dark:text-slate-400 uppercase break-words min-w-0 flex-1 pt-0.5">
            {title}
          </p>
          <div className={`p-2.5 rounded-xl ${colorClass.replace('bg-', 'text-')} bg-emerald-500/10 shrink-0`}>
            <Icon size={18} />
          </div>
        </div>
        <div className="flex flex-col gap-1.5 min-w-0">
          <h2 className="text-lg sm:text-xl font-black tracking-tight leading-tight break-words">
            {isLoading && metrics.avg_price_inr === 0 && !marketData ? (
              <span className="animate-pulse">Loading...</span>
            ) : isCurrency ? (
              formatCurrency(value)
            ) : (
              value
            )}
          </h2>
          {subLabel && (
            <span className="inline-flex w-fit max-w-full items-center px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider leading-snug whitespace-normal bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/25">
              {subLabel}
            </span>
          )}
          {detailText && (
            <p className="text-[11px] font-medium text-slate-600 dark:text-slate-400 break-words">
              {detailText}
            </p>
          )}
        </div>
      </div>
    </motion.div>
  );

  return (
    <AppShell
      title="Farmer Dashboard & Workspace"
      subtitle="Unified farm operations, crop portfolio, weather, market curves & economics snapshot"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Farmer Dashboard' }]}
      headerActions={
        <button
          type="button"
          onClick={fetchMetrics}
          className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)] px-3 py-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] hover:opacity-90 cursor-pointer min-h-[44px]"
        >
          <RefreshCcw size={12} className={isLoading ? 'animate-spin' : ''} />
          <span>{lastUpdated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
        </button>
      }
    >
      <div className="space-y-4 sm:space-y-6 min-w-0">
        {isDemo && (
          <div className="rounded-[var(--ap-radius-sm)] bg-amber-500/15 border border-amber-500/25 px-3 sm:px-5 py-2.5 flex items-center justify-center gap-2 text-center">
            <Zap size={14} className="text-amber-500 shrink-0" />
            <span className="text-[10px] font-black uppercase tracking-[0.14em] sm:tracking-[0.2em] text-amber-700 dark:text-amber-400 break-words">
              DEMO MODE ACTIVE — Simulated Telemetry (Switch to Live Dashboard for Backend API)
            </span>
          </div>
        )}

        {/* Sub-view Tabs + Quick Search + Collapsible Market Target Selector */}
        <div className="rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 sm:p-4 shadow-[var(--ap-shadow-card)] space-y-3 min-w-0">
          <div className="flex flex-col xl:flex-row xl:flex-wrap xl:items-center xl:justify-between gap-3 min-w-0">
            <TabBar
              ariaLabel="Dashboard views"
              activeId={activeTab}
              onChange={(nextId) => setActiveTab(nextId)}
              items={menuItems.map((m) => ({
                id: m.id,
                label: m.label,
                icon: <m.icon size={14} />,
              }))}
            />

            <div className="relative flex flex-wrap items-center gap-2 min-w-0">
              <div className="flex items-center gap-2 px-3 py-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] min-w-0 flex-1 sm:flex-initial min-h-[44px]">
                <Search size={14} className="text-[var(--ap-text-muted)] shrink-0" />
                <input
                  id="dashboard-quick-search"
                  name="quick_search"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Jump to crop or tab..."
                  aria-label="Jump to crop or module"
                  className="bg-transparent border-none outline-none text-xs w-full sm:w-44 font-semibold text-[var(--ap-text-primary)] placeholder:text-[var(--ap-text-muted)]"
                />
              </div>

              <button
                type="button"
                onClick={() => setIsMobileLocationOpen((prev) => !prev)}
                aria-expanded={isMobileLocationOpen}
                aria-controls="mobile-location-target-panel"
                className="min-h-[44px] inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-xs font-bold text-[var(--ap-text-primary)] hover:border-[var(--ap-accent-teal)] cursor-pointer max-w-full"
              >
                <MapPin size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                <span className="truncate max-w-[165px]">
                  {location.market}, {location.district}
                </span>
                <span className="text-[10px] text-[var(--ap-accent-teal)] shrink-0">
                  {isMobileLocationOpen ? 'Hide' : 'Change'}
                </span>
              </button>

              {searchQuery.trim() && (searchMatches.tabs.length > 0 || searchMatches.crops.length > 0) && (
                <div className="absolute right-0 top-full mt-2 w-64 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] p-2 shadow-[var(--ap-shadow-elevated)] z-40 space-y-1">
                  {searchMatches.tabs.map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => {
                        setActiveTab(tab.id);
                        setSearchQuery('');
                      }}
                      className="w-full text-left px-3 py-2 rounded-lg text-xs font-bold hover:bg-[var(--ap-accent-teal-soft)] flex items-center justify-between cursor-pointer"
                    >
                      <span>{tab.label}</span>
                      <span className="text-[9px] uppercase text-[var(--ap-accent-teal)]">Tab</span>
                    </button>
                  ))}
                  {searchMatches.crops.map((crop) => (
                    <button
                      key={crop}
                      type="button"
                      onClick={() => {
                        handleManualCropChange(crop);
                        setSearchQuery('');
                      }}
                      className="w-full text-left px-3 py-2 rounded-lg text-xs font-bold hover:bg-[var(--ap-accent-teal-soft)] flex items-center justify-between cursor-pointer"
                    >
                      <span>{crop}</span>
                      <span className="text-[9px] uppercase text-[var(--ap-accent-gold)]">Crop</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {isMobileLocationOpen && (
            <div
              id="mobile-location-target-panel"
              className="pt-3 border-t border-[var(--ap-border-subtle)] max-h-[65vh] overflow-y-auto overflow-x-hidden min-w-0 max-w-full"
            >
              <LocationSelector
                idPrefix="mobile-panel-location"
                isDarkMode={isDarkMode}
                currentLocation={location}
                onLocationChange={handleManualLocationChange}
              />
            </div>
          )}
        </div>

        <div
          className={`${
            activeTab !== 'tutor' ? 'pb-24 sm:pb-12' : ''
          } space-y-6 flex-1 min-w-0`}
        >
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.2 }}
              className="min-w-0"
            >
              {activeTab === 'overview' && (
                <div className="space-y-6 sm:space-y-8 min-w-0">
                  <FarmerDashboardOverview
                    isDemo={isDemo}
                    selectedCrop={selectedCrop}
                    location={location}
                    metrics={metrics}
                    marketData={marketData}
                    workspaceOverview={workspaceOverview}
                    onRefreshDashboard={fetchMetrics}
                    onSelectCrop={handleManualCropChange}
                    onOpenMarketTab={() => setActiveTab('market')}
                    onOpenWeatherTab={() => setActiveTab('weather')}
                  />

                  {isAuthenticated && !isDemo && workspaceOverview?.dashboard_layout?.is_customized ? (
                    <section
                      aria-label="Personalized Workspace Widgets"
                      className="rounded-[var(--ap-radius-md)] border border-[var(--ap-status-success-border)] bg-[var(--ap-bg-surface)] p-4 space-y-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h2 className="text-xs sm:text-sm font-black uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
                            My Personalized Workspace (Layout v{workspaceOverview.dashboard_layout.layout_version})
                          </h2>
                          <p className="text-[11px] text-slate-600 dark:text-slate-400">
                            Showing your enabled widgets in saved account order.
                          </p>
                        </div>
                        <Link
                          to="/workspace"
                          className="text-xs font-bold text-emerald-600 dark:text-emerald-400 underline"
                        >
                          Customize Workspace
                        </Link>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                        {workspaceOverview.dashboard_layout.widgets
                          .filter((w) => w.visible)
                          .map((w) => {
                            if (w.widget_id === 'favourite_markets') {
                              return (
                                <div key={w.widget_id} className="rounded-xl border border-slate-200 dark:border-white/10 p-3 space-y-1.5">
                                  <div className="text-xs font-bold">{w.title} ({workspaceOverview.saved_markets.length})</div>
                                  {workspaceOverview.saved_markets.length === 0 ? (
                                    <p className="text-[11px] text-slate-500">No saved markets yet.</p>
                                  ) : (
                                    workspaceOverview.saved_markets.slice(0, 3).map((m) => (
                                      <div key={m.id} className="text-xs flex justify-between gap-2">
                                        <span className="truncate">{m.market.market_name}</span>
                                        <span className="text-emerald-600 dark:text-emerald-400 shrink-0">
                                          {m.latest_observed_snapshot ? `₹${m.latest_observed_snapshot.modal_price}` : m.market.state}
                                        </span>
                                      </div>
                                    ))
                                  )}
                                </div>
                              );
                            }
                            if (w.widget_id === 'my_crops') {
                              return (
                                <div key={w.widget_id} className="rounded-xl border border-slate-200 dark:border-white/10 p-3 space-y-1.5">
                                  <div className="text-xs font-bold">{w.title} ({workspaceOverview.saved_crops.length})</div>
                                  {workspaceOverview.saved_crops.length === 0 ? (
                                    <p className="text-[11px] text-slate-500">No saved crops yet.</p>
                                  ) : (
                                    <div className="flex flex-wrap gap-1.5">
                                      {workspaceOverview.saved_crops.slice(0, 5).map((c) => (
                                        <button
                                          key={c.id}
                                          type="button"
                                          onClick={() => handleManualCropChange(c.display_name)}
                                          className="px-2 py-1 rounded-lg bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-[11px] font-semibold cursor-pointer"
                                        >
                                          {c.display_name}{c.is_default ? ' ★' : ''}
                                        </button>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              );
                            }
                            if (w.widget_id === 'farm_economics_scenarios') {
                              return (
                                <div key={w.widget_id} className="rounded-xl border border-slate-200 dark:border-white/10 p-3 space-y-1.5">
                                  <div className="text-xs font-bold">{w.title} ({workspaceOverview.recent_scenarios.length})</div>
                                  {workspaceOverview.recent_scenarios.length === 0 ? (
                                    <p className="text-[11px] text-slate-500">No saved scenarios yet.</p>
                                  ) : (
                                    workspaceOverview.recent_scenarios.slice(0, 3).map((s) => (
                                      <Link key={s.id} to="/farm-economics" className="block text-xs text-emerald-600 dark:text-emerald-400 underline truncate">
                                        {s.title}
                                      </Link>
                                    ))
                                  )}
                                </div>
                              );
                            }
                            if (w.widget_id === 'recent_activity') {
                              return (
                                <div key={w.widget_id} className="rounded-xl border border-slate-200 dark:border-white/10 p-3 space-y-1.5">
                                  <div className="text-xs font-bold">{w.title} ({workspaceOverview.recent_activity.length})</div>
                                  {workspaceOverview.recent_activity.length === 0 ? (
                                    <p className="text-[11px] text-slate-500">No activity recorded yet.</p>
                                  ) : (
                                    workspaceOverview.recent_activity.slice(0, 3).map((a) => (
                                      <div key={a.id} className="text-[11px] truncate">
                                        {a.activity_type.replace(/_/g, ' ')}: <span className="font-semibold">{a.resource_id}</span>
                                      </div>
                                    ))
                                  )}
                                </div>
                              );
                            }
                            return (
                              <div key={w.widget_id} className="rounded-xl border border-slate-200 dark:border-white/10 p-3 space-y-1">
                                <div className="text-xs font-bold">{w.title}</div>
                                <p className="text-[11px] text-slate-500">{w.description}</p>
                                <span className="text-[10px] font-mono text-emerald-600 dark:text-emerald-400">{w.data_source}</span>
                              </div>
                            );
                          })}
                      </div>
                    </section>
                  ) : null}
                  {error && (
                    <div className="bg-red-500/10 border border-red-500/25 text-red-700 dark:text-red-400 p-4 rounded-2xl flex items-center gap-3 font-bold text-sm">
                      <AlertTriangle size={18} className="shrink-0" />
                      <span className="break-words">{error}</span>
                    </div>
                  )}

                  {!isDemo && (isNoVerifiedMarket || viewScope === 'state_aggregate') && (
                    <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs space-y-0.5">
                        <p className="font-black text-amber-700 dark:text-amber-300 uppercase tracking-wider">
                          {viewScope === 'state_aggregate'
                            ? `Viewing ${location.state} State Aggregate (Estimated)`
                            : `No Verified Observations for ${selectedCrop} at ${location.market}`}
                        </p>
                        <p className="text-slate-700 dark:text-slate-300">
                          {marketProvenance.disclaimer}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {viewScope === 'exact' && recommendedMarketsForCrop.length > 0 && (
                          <button
                            type="button"
                            onClick={() => applyRecommendedSeriesMatch(recommendedMarketsForCrop[0])}
                            className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold cursor-pointer transition-colors"
                          >
                            Switch to Verified {selectedCrop} Mandi ({recommendedMarketsForCrop[0].market})
                          </button>
                        )}
                        {viewScope === 'exact' && marketData?.state_aggregate_available && (
                          <button
                            type="button"
                            onClick={() => setViewScope('state_aggregate')}
                            className="px-3.5 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold cursor-pointer transition-colors"
                          >
                            View {location.state} State Aggregate (Estimated)
                          </button>
                        )}
                        {viewScope === 'state_aggregate' && (
                          <button
                            type="button"
                            onClick={() => setViewScope('exact')}
                            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-bold cursor-pointer transition-colors"
                          >
                            Back to Exact Mandi ({location.market})
                          </button>
                        )}
                      </div>
                    </div>
                  )}

                  <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 sm:gap-8 min-w-0">
                    <div className="xl:col-span-2 space-y-6 sm:space-y-8 min-w-0">
                      <div className="glass p-4 sm:p-6 lg:p-7 rounded-3xl shadow-premium space-y-5 min-w-0 overflow-hidden">
                        <div className="flex flex-wrap justify-between items-center gap-3 sm:gap-4 min-w-0">
                          <div className="min-w-0 flex-1">
                            <h3 className="text-lg sm:text-xl font-black tracking-tight text-emerald-600 dark:text-emerald-400 break-words">
                              {marketProvenance.isSynthetic
                                ? 'Simulated Market Price Vectors'
                                : 'Verified Market Price Vectors'}
                            </h3>
                            <p className="text-[10px] font-bold text-amber-600 dark:text-amber-400 uppercase tracking-wider break-words">
                              {marketProvenance.label}
                              {marketProvenance.asOfDate ? ` • As of ${marketProvenance.asOfDate}` : ''} • Daily / Monthly / Spread (₹/Quintal)
                            </p>
                          </div>
                          <div className="w-full sm:w-auto max-w-full min-w-0 flex flex-wrap items-center gap-2">
                            <CropSelector
                              inputId="overview-crop-select"
                              name="overview_crop"
                              ariaLabel="Select crop for market price curve"
                              selectedCrop={selectedCrop}
                              onChange={handleManualCropChange}
                              isDarkMode={isDarkMode}
                              verifiedCropStats={verifiedCropStats}
                              benchmarkCropNames={benchmarkCropNames}
                            />
                            {locationLockedByUser && (
                              <button
                                type="button"
                                onClick={() => setLocationLockedByUser(false)}
                                title="Enable automatic jump to verified AGMARKNET mandis when changing crop"
                                className="px-2.5 py-1.5 rounded-lg text-[10px] font-black uppercase bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-600 dark:text-slate-300 hover:border-emerald-500/40 cursor-pointer"
                              >
                                Unlock Mandi Auto-Match
                              </button>
                            )}
                          </div>
                        </div>

                        {!isDemo && autoMatchedNote && (
                          <div className="px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 flex flex-wrap items-center justify-between gap-2">
                            <span>{autoMatchedNote}</span>
                            <button
                              type="button"
                              onClick={() => setAutoMatchedNote(null)}
                              className="text-[10px] font-black uppercase opacity-75 hover:opacity-100 cursor-pointer"
                            >
                              Dismiss
                            </button>
                          </div>
                        )}

                        {!isDemo && (
                          <div className="space-y-2.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[10px] font-black uppercase tracking-wider text-slate-500 dark:text-slate-400 mr-1">
                                Verified Presets:
                              </span>
                              {VERIFIED_MARKET_PRESETS.map((preset) => {
                                const isActivePreset =
                                  selectedCrop.toLowerCase() === preset.crop.toLowerCase() &&
                                  location.market === preset.market;
                                return (
                                  <button
                                    key={preset.id}
                                    type="button"
                                    onClick={() => applyVerifiedPreset(preset)}
                                    title={preset.summary}
                                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border transition-colors cursor-pointer ${
                                      isActivePreset
                                        ? 'bg-emerald-600 text-white border-emerald-600 shadow-sm'
                                        : 'bg-white/80 dark:bg-slate-900/60 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-emerald-500/40'
                                    }`}
                                  >
                                    {preset.label}
                                  </button>
                                );
                              })}
                            </div>

                            {verifiedCropsSummary.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="text-[10px] font-black uppercase tracking-wider text-emerald-700 dark:text-emerald-400 mr-1">
                                  Other Verified Crops:
                                </span>
                                {verifiedCropsSummary
                                  .filter(
                                    (vc) =>
                                      vc.canonical_crop_id !== 'wheat' &&
                                      vc.canonical_crop_id !== 'turmeric'
                                  )
                                  .slice(0, 8)
                                  .map((vc) => {
                                    const isActiveCrop =
                                      selectedCrop.toLowerCase() === vc.display_crop.toLowerCase() &&
                                      location.market === vc.best_series.market;
                                    return (
                                      <button
                                        key={vc.canonical_crop_id}
                                        type="button"
                                        onClick={() =>
                                          applyRecommendedSeriesMatch(
                                            {
                                              canonical_crop_id: vc.canonical_crop_id,
                                              display_crop: vc.display_crop,
                                              ...vc.best_series,
                                            },
                                            `Selected verified crop ${vc.display_crop} at ${vc.best_series.market} (${vc.best_series.district}, ${vc.best_series.state}).`
                                          )
                                        }
                                        title={`${vc.best_series.market}, ${vc.best_series.state} (${vc.best_series.distinct_dates}d)`}
                                        className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                                          isActiveCrop
                                            ? 'bg-emerald-600 text-white border-emerald-600'
                                            : 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/25 hover:bg-emerald-500/20'
                                        }`}
                                      >
                                        {vc.display_crop} ({vc.best_series.distinct_dates}d)
                                      </button>
                                    );
                                  })}
                              </div>
                            )}

                            {Array.isArray(marketData?.available_series) && marketData.available_series.length > 1 && (
                              <div className="flex flex-col sm:flex-row sm:items-center gap-2 pt-1 min-w-0">
                                <span className="text-[10px] font-black uppercase tracking-wider text-amber-700 dark:text-amber-400 shrink-0">
                                  Exact Variety / Grade Series ({marketData.available_series.length}):
                                </span>
                                <select
                                  id="dashboard-variety-series-select"
                                  name="variety_series"
                                  aria-label="Select exact variety and grade series"
                                  value={`${marketData.selected_variety ?? ''}|||${marketData.selected_grade ?? ''}`}
                                  onChange={(e) => {
                                    const [v, g] = e.target.value.split('|||');
                                    setSelectedVariety(v);
                                    setSelectedGrade(g);
                                  }}
                                  className="w-full sm:w-auto max-w-full min-w-0 truncate px-2.5 py-1.5 rounded-lg text-xs font-bold bg-white dark:bg-slate-900 border border-slate-300 dark:border-white/15 text-slate-900 dark:text-white cursor-pointer"
                                >
                                  {marketData.available_series.map((s: any) => (
                                    <option key={`${s.variety}|||${s.grade}`} value={`${s.variety}|||${s.grade}`}>
                                      {s.variety || 'Standard'} / {s.grade || 'Standard'} ({s.observation_count} obs • {s.earliest_date} to {s.latest_date})
                                    </option>
                                  ))}
                                </select>
                              </div>
                            )}
                          </div>
                        )}

                        <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading Price Curve...</div>}>
                          <MarketCharts
                            activeCrop={selectedCrop}
                            onCropChange={handleManualCropChange}
                            dataOverride={marketData?.monthly_prices ?? []}
                            dailyOverride={marketData?.daily_series ?? []}
                            provenanceOverride={marketData}
                            isDemo={isDemo}
                            location={location}
                            recommendedMarkets={recommendedMarketsForCrop}
                            onSelectRecommendedMarket={(m) => applyRecommendedSeriesMatch(m)}
                          />
                        </Suspense>
                      </div>

                      {!isDemo && (
                        <Suspense fallback={null}>
                          <BenchmarkReferenceCards
                            cropName={selectedCrop}
                            canonicalCropId={marketData?.canonical_crop_id}
                          />
                        </Suspense>
                      )}

                      <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading Location Map...</div>}>
                        <LocationMap
                          currentCoords={[location.lat, location.lng]}
                          districtName={`${location.district}, ${location.state}`}
                          onLocationChange={handleManualLocationChange}
                        />
                      </Suspense>

                      <div className="p-4 sm:p-6 lg:p-7 rounded-3xl glass border border-emerald-500/20 shadow-premium space-y-5 sm:space-y-6 min-w-0">
                        <div className="flex flex-wrap justify-between items-center gap-2 min-w-0">
                          <div className="flex items-center gap-3 min-w-0">
                            <div className="w-1.5 h-7 bg-emerald-500 rounded-full shrink-0" />
                            <h4 className="text-xs font-black uppercase tracking-wider text-emerald-500 break-words">
                              {marketProvenance.isSynthetic
                                ? 'Market Posture Summary (Demo Simulation)'
                                : 'Market Posture Summary'}
                            </h4>
                          </div>
                          <span className="bg-amber-500/15 text-amber-800 dark:text-amber-400 border border-amber-500/25 text-[10px] font-black px-3 py-1 rounded-full uppercase max-w-full whitespace-normal leading-tight">
                            {marketProvenance.label}
                          </span>
                        </div>
                        <p className="text-sm sm:text-base font-bold leading-relaxed italic break-words">
                          {marketProvenance.disclaimer}
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 sm:gap-6 pt-5 border-t border-slate-200 dark:border-white/10 min-w-0">
                          <div className="min-w-0">
                            <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-widest">Active Crop</p>
                            <p className="text-sm font-black text-emerald-600 dark:text-emerald-400 mt-1 break-words">{selectedCrop}</p>
                          </div>
                          <div className="min-w-0">
                            <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-widest">
                              {marketProvenance.isSynthetic ? 'Simulated 12M Range' : 'Observed Price Range'}
                            </p>
                            <p className="text-sm font-black text-amber-600 dark:text-amber-400 mt-1 break-words [overflow-wrap:anywhere]">
                              {isNoVerifiedMarket
                                ? 'Unavailable'
                                : `${formatCurrency(metrics.lowest_price_inr)} – ${formatCurrency(metrics.highest_price_inr)}`}
                            </p>
                          </div>
                          <div className="min-w-0">
                            <p className="text-[10px] font-black text-slate-500 dark:text-slate-400 uppercase tracking-widest">
                              {marketProvenance.isSynthetic ? 'Simulated Trend' : 'Observed Trend'}
                            </p>
                            <p className="text-sm font-black text-amber-600 dark:text-amber-400 mt-1 break-words">
                              {isNoVerifiedMarket ? 'Unavailable' : marketData?.trend || 'Unavailable'}
                              {marketProvenance.isSynthetic
                                ? ' (Demo)'
                                : !isNoVerifiedMarket && marketProvenance.asOfDate
                                ? ` (${marketProvenance.asOfDate})`
                                : ''}
                            </p>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="space-y-8">
                      <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading Weather Panel...</div>}>
                        <WeatherPanel
                          selectedLocation={location.district}
                          activeCrop={selectedCrop}
                          canonicalMarketId={selectedCanonicalMarketId || marketData?.canonical_market_id || null}
                          marketName={location.market}
                          marketLat={location.lat}
                          marketLng={location.lng}
                          coordinateSource={selectedCanonicalMarketId ? 'district_centroid' : undefined}
                          demandScore={
                            isDemo
                              ? marketData?.demand_index ?? (metrics.demand_score > 0 ? metrics.demand_score : null)
                              : marketData?.demand_available && typeof marketData?.demand_index === 'number' && marketData.demand_index > 0
                              ? marketData.demand_index
                              : null
                          }
                          trend={isNoVerifiedMarket ? 'Unavailable' : marketData?.trend || 'Unavailable'}
                        />
                      </Suspense>
                    </div>
                  </div>

                  <Suspense fallback={<div className="h-72 flex items-center justify-center text-xs font-bold text-slate-400">Loading Spatial Market Intelligence Map...</div>}>
                    <GeoIntelligenceMap
                      location={location}
                      crop={selectedCrop}
                      basePrice={metrics.avg_price_inr || 3200}
                      isDemo={isDemo}
                    />
                  </Suspense>
                </div>
              )}

              {activeTab === 'ai-health' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-emerald-500 font-black">Loading Scanner...</div>}>
                  <DiseaseScanner />
                </Suspense>
              )}

              {activeTab === 'arbitrage' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-emerald-500 font-black">Loading Cross-Mandi Intelligence...</div>}>
                  {isDemo ? (
                    <ArbitragePanel
                      crop={selectedCrop}
                      onCropChange={handleManualCropChange}
                      isDarkMode={isDarkMode}
                      verifiedCropStats={verifiedCropStats}
                      benchmarkCropNames={benchmarkCropNames}
                      onViewMap={() => setActiveTab('overview')}
                    />
                  ) : (
                    <CrossMandiIntelligenceView
                      initialCrop={selectedCrop}
                      onCropChange={handleManualCropChange}
                    />
                  )}
                </Suspense>
              )}

              {activeTab === 'prediction' && (
                <div className="space-y-8">
                  <Suspense fallback={<div className="h-48 flex items-center justify-center text-xs font-bold text-slate-400">Loading Price Predictor...</div>}>
                    <PricePrediction
                      initialCrop={selectedCrop}
                      onCropSync={setSelectedCrop}
                      modelSource={modelHealth.trainingSource}
                      provenanceStatus={modelHealth.provenanceStatus}
                      isVerifiedRealData={modelHealth.isVerifiedRealData}
                      modelUpdatedAt={modelHealth.modelUpdatedAt}
                      isSyntheticModel={modelHealth.isSynthetic}
                    />
                  </Suspense>
                  <Suspense fallback={null}>
                    <ProfitSimulator
                      initialCrop={selectedCrop}
                      marketPrice={metrics.avg_price_inr}
                      priceProvenance={marketData}
                      isDemo={isDemo}
                    />
                  </Suspense>
                </div>
              )}

              {activeTab === 'weather' && (
                <div className="max-w-6xl mx-auto">
                  <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading Weather Panel...</div>}>
                    <WeatherPanel
                      fullPage={true}
                      selectedLocation={location.district}
                      activeCrop={selectedCrop}
                      canonicalMarketId={selectedCanonicalMarketId || marketData?.canonical_market_id || null}
                      marketName={location.market}
                      marketLat={location.lat}
                      marketLng={location.lng}
                      coordinateSource={selectedCanonicalMarketId ? 'district_centroid' : undefined}
                      demandScore={
                        isDemo
                          ? marketData?.demand_index ?? (metrics.demand_score > 0 ? metrics.demand_score : null)
                          : marketData?.demand_available && typeof marketData?.demand_index === 'number' && marketData.demand_index > 0
                          ? marketData.demand_index
                          : null
                      }
                      trend={isNoVerifiedMarket ? 'Unavailable' : marketData?.trend || 'Unavailable'}
                    />
                  </Suspense>
                </div>
              )}

              {activeTab === 'market' && (
                <div className="glass p-8 rounded-3xl shadow-premium space-y-6">
                  <div className="flex flex-wrap justify-between items-center gap-4">
                    <div>
                      <h2 className="text-2xl font-black uppercase tracking-tight">Market Analytics</h2>
                      <p className="text-xs text-slate-400 font-bold">
                        Compare 12-month price curves and monthly distribution for any crop
                      </p>
                    </div>
                    <CropSelector
                      inputId="market-crop-select"
                      name="market_crop"
                      ariaLabel="Select crop for market analytics"
                      selectedCrop={selectedCrop}
                      onChange={handleManualCropChange}
                      isDarkMode={isDarkMode}
                      verifiedCropStats={verifiedCropStats}
                      benchmarkCropNames={benchmarkCropNames}
                    />
                  </div>
                  <Suspense fallback={<div className="h-72 flex items-center justify-center text-xs font-bold text-slate-400">Loading Market Analytics...</div>}>
                    {!isDemo && (isNoVerifiedMarket || viewScope === 'state_aggregate') && (
                      <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex flex-wrap items-center justify-between gap-3">
                        <p className="text-xs text-slate-700 dark:text-slate-300 font-medium">
                          {marketProvenance.disclaimer}
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {viewScope === 'exact' && recommendedMarketsForCrop.length > 0 && (
                            <button
                              type="button"
                              onClick={() => applyRecommendedSeriesMatch(recommendedMarketsForCrop[0])}
                              className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold cursor-pointer"
                            >
                              Switch to Verified {selectedCrop} Mandi ({recommendedMarketsForCrop[0].market})
                            </button>
                          )}
                          {viewScope === 'exact' && marketData?.state_aggregate_available && (
                            <button
                              type="button"
                              onClick={() => setViewScope('state_aggregate')}
                              className="px-3 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold cursor-pointer"
                            >
                              View {location.state} State Aggregate (Estimated)
                            </button>
                          )}
                          {viewScope === 'state_aggregate' && (
                            <button
                              type="button"
                              onClick={() => setViewScope('exact')}
                              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-bold cursor-pointer"
                            >
                              Back to Exact Mandi
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                    <MarketCharts
                      size="large"
                      activeCrop={selectedCrop}
                      onCropChange={handleManualCropChange}
                      dataOverride={marketData?.monthly_prices ?? []}
                      dailyOverride={marketData?.daily_series ?? []}
                      provenanceOverride={marketData}
                      isDemo={isDemo}
                      location={location}
                      recommendedMarkets={recommendedMarketsForCrop}
                      onSelectRecommendedMarket={(m) => applyRecommendedSeriesMatch(m)}
                    />
                    {!isDemo && (
                      <BenchmarkReferenceCards
                        cropName={selectedCrop}
                        canonicalCropId={marketData?.canonical_crop_id}
                      />
                    )}
                  </Suspense>
                </div>
              )}

              {activeTab === 'tutor' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading AI Agronomist...</div>}>
                  <AITutor mode="embedded" crop={selectedCrop} locationName={location.district} />
                </Suspense>
              )}

              {activeTab === 'upload' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-xs font-bold text-slate-400">Loading Upload Module...</div>}>
                  {isDemo ? (
                    <DataUpload isDemo={true} onModelUpdated={refreshModelInfo} />
                  ) : hasPermission('ADMIN_ML_UPLOAD') ? (
                    <div className="space-y-4">
                      <DataStateBanner
                        tone="info"
                        title="Legacy Dashboard Upload Tab — Canonical ML CSV Lab Available"
                        detail="This legacy ?tab=upload view reuses the shared ML CSV Lab component (dry-run preview + SHA-256 confirmation). For full Data Lab governance, open the canonical /admin?section=csv-lab console."
                        action={
                          <Link
                            to="/admin?section=csv-lab"
                            className="inline-flex min-h-[38px] items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-action-primary)] px-3 py-1.5 text-xs font-semibold text-[var(--ap-text-inverse)] hover:opacity-95"
                          >
                            Open Canonical Admin CSV Lab
                          </Link>
                        }
                      />
                      <DataUpload isDemo={false} onModelUpdated={refreshModelInfo} />
                    </div>
                  ) : (
                    <DataStateBanner
                      tone="warning"
                      title="Administrator Permission Required (ADMIN_ML_UPLOAD)"
                      detail="ML dataset retraining is restricted to authorized administrators. Use /admin?section=csv-lab after signing in with an administrator account."
                      action={
                        <Link
                          to={isAuthenticated ? '/dashboard' : '/login'}
                          className="inline-flex min-h-[38px] items-center justify-center rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-1.5 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)]"
                        >
                          {isAuthenticated ? 'Return to Overview' : 'Sign In'}
                        </Link>
                      }
                    />
                  )}
                </Suspense>
              )}

              {activeTab === 'global-explorer' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-amber-600 font-bold">Loading Global Explorer...</div>}>
                  <GlobalExplorerPage embedded={true} />
                </Suspense>
              )}

              {activeTab === 'statistical-forecast' && (
                <Suspense fallback={<div className="h-64 flex items-center justify-center text-indigo-700 font-bold">Loading Statistical Forecasts...</div>}>
                  <StatisticalForecastPage embedded={true} />
                </Suspense>
              )}
            </motion.div>
          </AnimatePresence>
        </div>

        {activeTab !== 'tutor' && (
          <Suspense fallback={null}>
            <AITutor mode="floating" crop={selectedCrop} locationName={location.district} />
          </Suspense>
        )}
      </div>
    </AppShell>
  );
};

export default Dashboard;
