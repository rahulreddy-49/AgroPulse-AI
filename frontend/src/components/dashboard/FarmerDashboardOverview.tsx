import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  Calculator,
  Calendar,
  CloudRain,
  Compass,
  Droplets,
  MapPin,
  Plus,
  RefreshCw,
  Scale,
  Sprout,
  Store,
  TrendingUp,
  Wind,
} from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { listSavedEconomicsScenarios } from '../../api/farmEconomicsService';
import { fetchMarketplacePrepOverview } from '../../api/marketplacePrepService';
import { getWeather } from '../../api/service';
import { routeForActivity } from '../../api/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useShell } from '../../context/ShellContext';
import type { SavedEconomicsScenario } from '../../types/farmEconomics';
import type { MarketplacePrepOverview } from '../../types/marketplacePrep';
import type { WorkspaceOverviewResponse } from '../../types/workspace';
import { formatInrCurrency } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import { resolveMarketProvenance, type MarketPriceResult, type WeatherResult } from '../../utils/provenance';
import { WeatherConditionIcon } from '../../utils/weatherIcons';
import {
  AgriVisualAsset,
  Badge,
  BotanicalFieldHero,
  Button,
  Card,
  ChartContainer,
  DataStateBanner,
  EmptyState,
  KpiCard,
  LoadingState,
  RadialProgressRing,
} from '../ui';
import {
  aggregateCropDistribution,
  buildFarmSetupChecklist,
  deriveFarmDashboardKpis,
  extractUserProductionEntries,
  formatRecentActivityLabel,
  getTimeGreeting,
} from './farmerDashboardHelpers';

export interface FarmerDashboardOverviewProps {
  isDemo: boolean;
  selectedCrop: string;
  location: {
    country: string;
    state: string;
    district: string;
    market: string;
    lat: number;
    lng: number;
  };
  metrics: {
    avg_price_inr: number;
    highest_price_inr: number;
    lowest_price_inr: number;
    volatility_index: number;
    demand_score: number;
  };
  marketData: MarketPriceResult | null;
  workspaceOverview: WorkspaceOverviewResponse | null;
  onRefreshDashboard: () => void;
  onSelectCrop: (cropName: string) => void;
  onOpenMarketTab: () => void;
  onOpenWeatherTab: () => void;
}

/**
 * Phase 2 Stage 2.2 Farmer Dashboard & Farm Management Overview.
 * Combines Visual References 01 & 06 cleanly on real Workspace, AGMARKNET,
 * Open-Meteo Weather, Farm Economics, and Marketplace Prep APIs without inventing metrics.
 */
export const FarmerDashboardOverview: React.FC<FarmerDashboardOverviewProps> = ({
  isDemo,
  selectedCrop,
  location,
  metrics,
  marketData,
  workspaceOverview,
  onRefreshDashboard,
  onSelectCrop,
  onOpenMarketTab,
  onOpenWeatherTab,
}) => {
  const navigate = useNavigate();
  const { isAuthenticated, user, hasPermission } = useAuth();
  const { isMobileAppShell } = useShell();

  const [weather, setWeather] = useState<WeatherResult | null>(null);
  const [weatherLoading, setWeatherLoading] = useState(true);
  const [weatherError, setWeatherError] = useState<string | null>(null);

  const [scenarios, setScenarios] = useState<SavedEconomicsScenario[]>([]);
  const [scenariosLoading, setScenariosLoading] = useState(false);

  const [marketplacePrep, setMarketplacePrep] = useState<MarketplacePrepOverview | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setWeatherLoading(true);
    setWeatherError(null);

    getWeather(location.district || location.market, {
      lat: location.lat,
      lng: location.lng,
      signal: controller.signal,
    })
      .then((res) => {
        setWeather(res);
      })
      .catch((err) => {
        if (isRequestCancellation(err)) return;
        setWeather(null);
        setWeatherError('Live weather conditions temporarily unavailable.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setWeatherLoading(false);
      });

    return () => controller.abort();
  }, [location.district, location.market, location.lat, location.lng]);

  useEffect(() => {
    if (!isAuthenticated || isDemo) {
      setScenarios([]);
      setMarketplacePrep(null);
      return;
    }

    const controller = new AbortController();
    setScenariosLoading(true);

    listSavedEconomicsScenarios(controller.signal)
      .then((items) => setScenarios(items))
      .catch((err) => {
        if (!isRequestCancellation(err)) setScenarios([]);
      })
      .finally(() => {
        if (!controller.signal.aborted) setScenariosLoading(false);
      });

    if (hasPermission('MARKET_PREP_WORKFLOW')) {
      fetchMarketplacePrepOverview(false, controller.signal)
        .then((prep) => setMarketplacePrep(prep))
        .catch(() => setMarketplacePrep(null));
    } else {
      setMarketplacePrep(null);
    }

    return () => controller.abort();
  }, [hasPermission, isAuthenticated, isDemo]);

  const marketProvenance = useMemo(
    () => resolveMarketProvenance(marketData, isDemo),
    [isDemo, marketData]
  );

  const hasVerifiedMarketData = useMemo(
    () => !isDemo && marketData?.exact_mandi_available !== false && (marketData?.observation_count ?? 1) > 0 && metrics.avg_price_inr > 0,
    [isDemo, marketData?.exact_mandi_available, marketData?.observation_count, metrics.avg_price_inr]
  );

  const kpis = useMemo(
    () =>
      deriveFarmDashboardKpis({
        isAuthenticated,
        isDemo,
        workspaceOverview,
        scenarios,
        marketplacePrep,
        activeCrop: selectedCrop,
        activeMarketPriceInr: metrics.avg_price_inr,
        hasVerifiedMarketData,
        marketAsOfDate: marketProvenance.asOfDate,
        activeMarketName: location.market,
      }),
    [
      hasVerifiedMarketData,
      isAuthenticated,
      isDemo,
      location.market,
      marketProvenance.asOfDate,
      marketplacePrep,
      metrics.avg_price_inr,
      scenarios,
      selectedCrop,
      workspaceOverview,
    ]
  );

  const savedCrops = useMemo(() => workspaceOverview?.saved_crops ?? [], [workspaceOverview]);
  const savedMarkets = useMemo(() => workspaceOverview?.saved_markets ?? [], [workspaceOverview]);
  const recentActivity = useMemo(() => workspaceOverview?.recent_activity ?? [], [workspaceOverview]);

  const cropDistribution = useMemo(() => aggregateCropDistribution(savedCrops), [savedCrops]);
  const productionEntries = useMemo(
    () => extractUserProductionEntries(scenarios, marketplacePrep),
    [marketplacePrep, scenarios]
  );
  const setupChecklist = useMemo(
    () =>
      buildFarmSetupChecklist({
        isAuthenticated,
        workspaceOverview,
        scenarios,
        marketplacePrep,
      }),
    [isAuthenticated, marketplacePrep, scenarios, workspaceOverview]
  );

  const configuredLocationText = useMemo(() => {
    const prefState = workspaceOverview?.preferences?.default_state?.trim();
    const prefDistrict = workspaceOverview?.preferences?.default_district?.trim();
    if (prefDistrict && prefState) return `Configured Farm Base: ${prefDistrict}, ${prefState}`;
    if (prefState) return `Configured State: ${prefState}`;
    return `Active Mandi Focus: ${location.market}, ${location.district} (${location.state})`;
  }, [location.district, location.market, location.state, workspaceOverview?.preferences]);

  const greeting = useMemo(() => getTimeGreeting(), []);
  const setupReadinessPct = useMemo(() => {
    if (!isAuthenticated) return 0;
    let score = 0;
    if (savedCrops.length > 0) score += 25;
    if (savedMarkets.length > 0) score += 25;
    if (scenarios.length > 0 || (workspaceOverview?.recent_scenarios?.length ?? 0) > 0) score += 25;
    if (workspaceOverview?.preferences?.default_state) score += 25;
    return score;
  }, [isAuthenticated, savedCrops.length, savedMarkets.length, scenarios.length, workspaceOverview]);

  const spotSparkline = useMemo(() => {
    if (!hasVerifiedMarketData || !marketData?.daily_series?.length) return null;
    const vals = marketData.daily_series
      .slice(-14)
      .map((pt) => Number(pt.modal_price))
      .filter((n) => Number.isFinite(n) && n > 0);
    return vals.length >= 2 ? vals : null;
  }, [hasVerifiedMarketData, marketData?.daily_series]);

  return (
    <div className="space-y-4 sm:space-y-5 min-w-0">
      {/* Section A: Botanical Editorial Farm Hero (References 01 & 06) */}
      <BotanicalFieldHero
        eyebrow={
          isDemo
            ? 'Demo Simulation'
            : isAuthenticated
              ? `${user?.role ?? 'FARMER'} Workspace`
              : 'Public Explorer'
        }
        title={`${greeting}${user?.display_name ? `, ${user.display_name}` : ''}`}
        subtitle={configuredLocationText}
        scene="farm-panorama"
        badge={
          isDemo
            ? { label: 'Demo Simulation', tone: 'illustrative' }
            : isAuthenticated
              ? { label: 'Verified Account', tone: 'verified' }
              : { label: 'Guest Mode', tone: 'info' }
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              iconLeft={<RefreshCw size={14} />}
              onClick={onRefreshDashboard}
              className="!bg-white/90 !text-emerald-950 !border-transparent hover:!bg-white"
            >
              Refresh Data
            </Button>
            <Button
              size="sm"
              variant="primary"
              iconLeft={<Plus size={14} />}
              onClick={() => navigate(isAuthenticated ? '/workspace' : '/login')}
            >
              {isAuthenticated ? 'Manage Crops & Mandis' : 'Sign In to Personalize'}
            </Button>
          </div>
        }
        telemetry={[
          {
            label: 'Active Crop Focus',
            value: selectedCrop,
            tone: 'verified',
          },
          {
            label: 'Active Mandi Rate',
            value: hasVerifiedMarketData ? `${formatInrCurrency(metrics.avg_price_inr)}/qtl` : 'Unavailable',
            tone: hasVerifiedMarketData ? 'verified' : 'neutral',
          },
          {
            label: 'Observation Date',
            value: marketProvenance.asOfDate ?? (location.market || 'Pending'),
            tone: marketProvenance.asOfDate ? 'info' : 'neutral',
          },
        ]}
      />

      {/* Quick Action Bar (Visual Ref 01/04/06 farmer fast paths) */}
      <div
        aria-label="Farmer quick actions"
        className="flex flex-wrap items-center gap-2 min-w-0"
      >
        <Button size="sm" variant="secondary" iconLeft={<TrendingUp size={14} />} onClick={onOpenMarketTab}>
          Market Curves
        </Button>
        <Button size="sm" variant="secondary" iconLeft={<Scale size={14} />} onClick={() => navigate('/markets/compare')}>
          Compare Mandis
        </Button>
        <Button size="sm" variant="secondary" iconLeft={<Calculator size={14} />} onClick={() => navigate('/farm-economics')}>
          Farm Budgets
        </Button>
        <Button size="sm" variant="secondary" iconLeft={<Store size={14} />} onClick={() => navigate('/marketplace')}>
          Trade Prep
        </Button>
        <Button size="sm" variant="subtle" iconLeft={<Bot size={14} />} onClick={() => navigate('/assistant')}>
          AI Assistant
        </Button>
      </div>

      {/* Weather + Workspace Readiness Split Hero */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch min-w-0">
        <div
          style={{ background: 'var(--ap-bg-hero-sky)' }}
          className="lg:col-span-7 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-strong)] text-white p-4 sm:p-5 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-4 min-w-0"
        >
          <div className="flex flex-wrap items-start justify-between gap-3 min-w-0">
            <div className="space-y-1 min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-white/15 border border-white/25 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">
                  <MapPin size={11} />
                  {location.district || location.market}, {location.state}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-white/15 border border-white/25 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">
                  {weather?.is_verified_real_data || weather?.provenance_status === 'live_api'
                    ? 'LIVE WEATHER'
                    : weatherLoading
                      ? 'CHECKING'
                      : 'OBSERVED / FALLBACK'}
                </span>
              </div>
              <h3 className="ap-font-display text-base sm:text-lg font-bold break-words">
                Field Micro-Weather Snapshot
              </h3>
              <p className="text-xs text-sky-100 break-words">
                {weather?.source_name || weather?.source
                  ? `Source: ${weather.source_name || weather.source}`
                  : 'Open-Meteo weather lookup anchored to selected mandi district coordinates.'}
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              iconLeft={<CloudRain size={14} />}
              onClick={onOpenWeatherTab}
              className="!bg-white/90 !text-slate-900 !border-transparent hover:!bg-white"
            >
              7-Day Forecast
            </Button>
          </div>

          {weatherLoading ? (
            <div className="grid grid-cols-3 gap-2 animate-pulse">
              <div className="h-14 rounded-lg bg-white/15" />
              <div className="h-14 rounded-lg bg-white/15" />
              <div className="h-14 rounded-lg bg-white/15" />
            </div>
          ) : weatherError || !weather ? (
            <div className="rounded-lg bg-black/20 border border-white/20 p-3 text-xs text-sky-50">
              {weatherError ?? 'Weather observation unavailable for current target.'}
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex items-center gap-3 min-w-0">
                <WeatherConditionIcon
                  weatherCode={weather.forecast_daily?.[0]?.weather_code}
                  conditionIcon={weather.condition_icon}
                  condition={weather.condition}
                  size={24}
                />
                <div className="min-w-0">
                  <div className="ap-font-mono text-2xl sm:text-3xl font-bold leading-none">
                    {Number.isFinite(weather.temperature) ? `${Math.round(weather.temperature)}°C` : 'N/A'}
                  </div>
                  <div className="text-xs text-sky-100 mt-1 truncate">
                    {weather.condition || 'Observed sky state'}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 text-xs text-sky-50">
                <div className="rounded-lg bg-white/10 border border-white/15 px-3 py-2 flex items-center gap-1.5">
                  <Droplets size={14} />
                  <span className="ap-font-mono font-bold">
                    {Number.isFinite(weather.humidity) ? `${weather.humidity}%` : 'N/A'}
                  </span>
                  <span className="text-[11px] opacity-80">Humidity</span>
                </div>
                <div className="rounded-lg bg-white/10 border border-white/15 px-3 py-2 flex items-center gap-1.5">
                  <Wind size={14} />
                  <span className="ap-font-mono font-bold">
                    {Number.isFinite(weather.wind_speed) ? `${Math.round(weather.wind_speed)} km/h` : 'N/A'}
                  </span>
                  <span className="text-[11px] opacity-80">Wind</span>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Workspace Profile Readiness Card (RadialProgressRing) */}
        <Card
          title="Farm Workspace Readiness"
          subtitle={
            isAuthenticated
              ? 'Reflects configured profile defaults, saved crops, watched mandis & farm budgets'
              : 'Sign in to unlock persistent crops, saved mandis & farm economics tracking'
          }
          badge={
            <Badge tone={setupReadinessPct === 100 ? 'verified' : isAuthenticated ? 'info' : 'neutral'}>
              {isAuthenticated ? `${setupReadinessPct}% Configured` : 'Guest Preview'}
            </Badge>
          }
          className="lg:col-span-5 flex flex-col justify-between"
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <RadialProgressRing
              value={isAuthenticated ? Math.round(setupReadinessPct / 25) : 0}
              max={4}
              label="Workspace Setup"
              sublabel={isAuthenticated ? `${Math.round(setupReadinessPct / 25)}/4 pillars linked` : 'Authentication required'}
              color="teal"
              variant="segmented"
              size={140}
            />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="flex items-center gap-2.5 text-xs text-[var(--ap-text-secondary)]">
                <AgriVisualAsset variant="crop" commodity={selectedCrop} size="sm" photo />
                <div className="min-w-0">
                  <p className="font-bold text-[var(--ap-text-primary)] truncate">
                    Active Crop: {selectedCrop}
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-muted)] truncate">
                    {location.market} ({location.state})
                  </p>
                </div>
              </div>
              <Button
                size="sm"
                variant="secondary"
                fullWidth
                iconLeft={<ArrowRight size={14} />}
                onClick={() => navigate(isAuthenticated ? '/workspace' : '/register')}
              >
                {isAuthenticated ? 'Configure Workspace' : 'Create Free Farmer Account'}
              </Button>
            </div>
          </div>
        </Card>
      </div>

      {/* Section B: 4-KPI Real Farm & Market Summary */}
      <section aria-label="Farm and market KPIs" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4 min-w-0">
        {kpis.map((kpi) => (
          <KpiCard
            key={kpi.id}
            title={kpi.title}
            value={kpi.value}
            unitLabel={kpi.unitLabel}
            caption={kpi.caption}
            sparkline={kpi.id === 'spot-price' ? spotSparkline : undefined}
            provenance={{ label: kpi.provenanceLabel, tone: kpi.provenanceTone }}
            tone={kpi.tone}
          />
        ))}
      </section>

      {/* Section C & D: Saved Crops Overview + Active Crop Distribution */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 min-w-0 items-start">
        <Card
          title="My Crops & Field Context"
          subtitle="User-configured crops anchored with verified category artwork (no invented acreage or NDVI health)"
          badge={<Badge tone={savedCrops.length > 0 ? 'verified' : 'neutral'}>{savedCrops.length} Saved</Badge>}
          headerActions={
            <Link to="/workspace" className="text-xs font-bold text-[var(--ap-accent-teal)] underline sm:whitespace-nowrap">
              {isAuthenticated ? 'Edit Crops' : 'Sign In to Add'}
            </Link>
          }
          className="xl:col-span-7"
        >
          {!isAuthenticated ? (
            <EmptyState
              title="Personalized Crop Portfolio Requires Sign-In"
              description="Guest view shows public AGMARKNET market series. Sign in to save your crops, preferred varieties, and farm scenarios."
              action={
                <Button size="sm" variant="primary" onClick={() => navigate('/login')}>
                  Sign In to Manage Crops
                </Button>
              }
            />
          ) : savedCrops.length === 0 ? (
            <EmptyState
              title="No Saved Crops Configured Yet"
              description="Add your first crop (e.g., Wheat, Turmeric, Onion, Soyabean) in My Workspace to unlock quick crop cards and market comparisons."
              action={
                <Button size="sm" variant="primary" iconLeft={<Plus size={14} />} onClick={() => navigate('/workspace')}>
                  Configure First Crop
                </Button>
              }
            />
          ) : (
            <div className={isMobileAppShell ? 'flex gap-3 overflow-x-auto pb-2 no-scrollbar' : 'grid grid-cols-1 sm:grid-cols-2 gap-3'}>
              {savedCrops.map((crop) => {
                const matchingScenario = scenarios.find(
                  (s) => (s.scenario?.farm_details?.crop_id || s.crop_id) === crop.canonical_crop_id
                );
                const matchingLot = marketplacePrep?.lots?.find(
                  (l) => l.canonical_crop_id === crop.canonical_crop_id && l.status !== 'ARCHIVED'
                );
                return (
                  <article
                    key={crop.id}
                    className={`${isMobileAppShell ? 'min-w-[240px] shrink-0' : 'min-w-0'} rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 space-y-2.5`}
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <AgriVisualAsset variant="crop" commodity={crop.display_name} size="md" photo />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <h4 className="font-bold text-sm text-[var(--ap-text-primary)] truncate">
                            {crop.display_name}
                          </h4>
                          {crop.is_default ? <Badge tone="verified">Default</Badge> : null}
                        </div>
                        <p className="text-[11px] text-[var(--ap-text-muted)] truncate">
                          {crop.preferred_variety || 'Any variety'} · {crop.preferred_grade || 'Any grade'}
                        </p>
                        {crop.season ? (
                          <p className="text-[10px] font-semibold text-[var(--ap-accent-teal)] mt-0.5">
                            Season: {crop.season}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <div className="text-[11px] text-[var(--ap-text-secondary)] space-y-1 border-t border-[var(--ap-border-subtle)] pt-2">
                      {matchingScenario?.scenario?.farm_details ? (
                        <p className="truncate">
                          Scenario Area:{' '}
                          <span className="font-semibold text-[var(--ap-text-primary)]">
                            {matchingScenario.scenario.farm_details.farm_area} {matchingScenario.scenario.farm_details.area_unit}
                          </span>{' '}
                          ({matchingScenario.scenario.farm_details.cultivation_season})
                        </p>
                      ) : (
                        <p className="text-[var(--ap-text-muted)]">Area: Not entered yet</p>
                      )}
                      {matchingLot ? (
                        <p className="truncate">
                          Prepared Lot: <span className="font-semibold">{matchingLot.quantity} {matchingLot.quantity_unit}</span>
                          {matchingLot.harvest_date ? ` · Harvest ${matchingLot.harvest_date}` : ''}
                        </p>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap gap-2 pt-0.5">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => onSelectCrop(crop.display_name)}
                      >
                        Focus Curves
                      </Button>
                      <Button
                        size="sm"
                        variant="subtle"
                        onClick={() => navigate('/farm-economics')}
                      >
                        Economics
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </Card>

        {/* Active Crop Category Distribution (Recharts PieChart with honest empty state) */}
        <ChartContainer
          title="Active Crop Distribution"
          subtitle="Category breakdown strictly by count of saved user crops"
          badge={{
            label: cropDistribution.length > 0 ? 'User Saved List' : 'Empty Portfolio',
            tone: cropDistribution.length > 0 ? 'verified' : 'neutral',
          }}
          empty={
            cropDistribution.length === 0
              ? {
                  title: isAuthenticated ? 'No Saved Crops to Chart' : 'Sign In for Crop Distribution',
                  description:
                    'Distribution percentage shares reflect your saved crops list without inventing farm acreage percentages.',
                  action: (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => navigate(isAuthenticated ? '/workspace' : '/login')}
                    >
                      {isAuthenticated ? 'Add Crops' : 'Sign In'}
                    </Button>
                  ),
                }
              : null
          }
          footnote="Each slice shows count & percentage of your saved crop records (not assumed sown hectares)."
          className="xl:col-span-5"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
            <div className="h-[190px] w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={cropDistribution}
                    dataKey="count"
                    nameKey="label"
                    innerRadius={44}
                    outerRadius={74}
                    paddingAngle={3}
                  >
                    {cropDistribution.map((entry) => (
                      <Cell key={entry.category} fill={entry.colorHex} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: unknown, name: unknown) => [
                      `${val} crop(s)`,
                      String(name),
                    ]}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="space-y-2 text-xs min-w-0">
              {cropDistribution.map((item) => (
                <li key={item.category} className="flex items-center justify-between gap-2 min-w-0">
                  <span className="flex items-center gap-2 min-w-0">
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: item.colorHex }}
                    />
                    <span className="font-semibold text-[var(--ap-text-primary)] truncate">
                      {item.label}
                    </span>
                  </span>
                  <span className="ap-font-mono text-[11px] font-bold text-[var(--ap-text-secondary)] shrink-0">
                    {item.count} ({item.pctOfSaved}%)
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </ChartContainer>
      </div>

      {/* Section E & F: Production/Yield Intelligence + Farm Economics Snapshot */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 min-w-0 items-start">
        <Card
          title="Production & Harvest Intelligence"
          subtitle="User-entered harvest quantities & yield assumptions from Farm Economics and Trade Prep lots"
          badge={
            <Badge tone={productionEntries.length > 0 ? 'illustrative' : 'planned'}>
              {productionEntries.length > 0 ? `${productionEntries.length} Recorded` : 'Setup / Planned'}
            </Badge>
          }
          className="xl:col-span-6"
        >
          {scenariosLoading ? (
            <LoadingState label="Checking saved harvest & yield records..." rows={3} />
          ) : productionEntries.length === 0 ? (
            <div className="space-y-3">
              <DataStateBanner
                tone="info"
                title="No User-Entered Harvest or Yield Records Found"
                detail="Platform-wide field yield curves require user-entered harvest inputs or future P2.3 parcel sensors. Enter expected yield or harvested quintals in Farm Economics or Marketplace Prep to populate this panel honestly."
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  iconLeft={<Sprout size={14} />}
                  onClick={() => navigate(isAuthenticated ? '/farm-economics' : '/login')}
                >
                  {isAuthenticated ? 'Enter Yield in Farm Economics' : 'Sign In to Record Yield'}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  iconLeft={<Store size={14} />}
                  onClick={() => navigate('/marketplace')}
                >
                  Create Harvest Lot
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-2.5">
              {productionEntries.slice(0, 4).map((entry) => (
                <div
                  key={entry.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-2.5 min-w-0 flex-1">
                    <AgriVisualAsset variant="crop" commodity={entry.cropName} size="sm" />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-xs sm:text-sm text-[var(--ap-text-primary)] truncate">
                          {entry.title}
                        </span>
                        <Badge tone={entry.badgeTone}>{entry.sourceLabel}</Badge>
                      </div>
                      <p className="text-[11px] text-[var(--ap-text-muted)] truncate">
                        {entry.areaOrSeason || entry.cropName}
                        {entry.dateLabel ? ` · ${entry.dateLabel}` : ''}
                      </p>
                    </div>
                  </div>
                  <span className="ap-font-mono text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] shrink-0">
                    {entry.quantityDisplay}
                  </span>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card
          title="Farm Economics Snapshot"
          subtitle="Live INR cost budgets, break-even thresholds & net return estimates (single backend arithmetic)"
          badge={<Badge tone={scenarios.length > 0 ? 'illustrative' : 'neutral'}>{scenarios.length} Scenarios</Badge>}
          headerActions={
            <Link to="/farm-economics" className="text-xs font-bold text-[var(--ap-accent-teal)] underline sm:whitespace-nowrap">
              Open Planner
            </Link>
          }
          className="xl:col-span-6"
        >
          {!isAuthenticated ? (
            <EmptyState
              title="Farm Economics Budgets"
              description="Compare cultivation costs, selling charges, yield loss, and mandi break-even prices in INR."
              action={
                <Button size="sm" variant="secondary" iconLeft={<Calculator size={14} />} onClick={() => navigate('/farm-economics')}>
                  Try Transparent Calculator
                </Button>
              }
            />
          ) : scenarios.length === 0 ? (
            <EmptyState
              title="No Saved Farm Cost Scenarios"
              description="Create a season budget in Farm Economics to surface net return, cost per quintal, and break-even price targets here."
              action={
                <Button size="sm" variant="primary" iconLeft={<Plus size={14} />} onClick={() => navigate('/farm-economics')}>
                  Create Cost Scenario
                </Button>
              }
            />
          ) : (
            <div className="space-y-2.5">
              {scenarios.slice(0, 3).map((sc) => {
                const m = sc.evaluation?.metrics;
                const complete = m?.calculation_status === 'COMPLETE';
                return (
                  <div
                    key={sc.id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2.5"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-xs sm:text-sm text-[var(--ap-text-primary)] truncate">
                          {sc.title}
                        </span>
                        <Badge tone={complete ? 'illustrative' : 'warning'}>
                          {complete ? 'Calculated (INR)' : 'Incomplete Inputs'}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5 truncate">
                        Total Cost: {formatInrCurrency(m?.total_cost ?? 0)}
                        {m?.break_even_price_per_quintal != null
                          ? ` · Break-Even: ${formatInrCurrency(m.break_even_price_per_quintal)}/qtl`
                          : ''}
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="ap-font-mono text-sm font-bold text-[var(--ap-text-primary)]">
                        {complete && m?.net_estimated_return != null
                          ? formatInrCurrency(m.net_estimated_return)
                          : 'Withheld'}
                      </div>
                      <div className="text-[10px] text-[var(--ap-text-muted)]">Net Est. Return</div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>

      {/* Section G & H: Saved Market Insights + Tasks & Recent Activity */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 min-w-0 items-start">
        <Card
          title="Saved Market Watchlist & Freshness"
          subtitle="Observed AGMARKNET snapshots strictly preserving arrival dates, variety & grade (coordinates != live price)"
          badge={<Badge tone={savedMarkets.length > 0 ? 'verified' : 'neutral'}>{savedMarkets.length} Mandis</Badge>}
          headerActions={
            <Link to="/markets/compare" className="text-xs font-bold text-[var(--ap-accent-blue)] underline sm:whitespace-nowrap">
              Cross-Mandi Spreads
            </Link>
          }
          className="xl:col-span-6"
        >
          {!isAuthenticated || savedMarkets.length === 0 ? (
            <EmptyState
              title={isAuthenticated ? 'No Saved Mandis in Watchlist' : 'Watchlist Unconfigured'}
              description="Currently viewing live/verified explorer market selector below. Save canonical mandis in My Workspace for pinned arrival tracking."
              action={
                <Button size="sm" variant="secondary" iconLeft={<Compass size={14} />} onClick={() => navigate(isAuthenticated ? '/workspace' : '/explorer')}>
                  {isAuthenticated ? 'Pin Favourite Mandis' : 'Browse Verified Mandis'}
                </Button>
              }
            />
          ) : (
            <div className="space-y-2.5">
              {savedMarkets.slice(0, 4).map((m) => (
                <div
                  key={m.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-bold text-xs sm:text-sm text-[var(--ap-text-primary)] truncate">
                        {m.market.market_name}
                      </span>
                      <Badge tone={m.market.coordinates_verified ? 'verified' : 'neutral'}>
                        {m.market.coordinates_verified ? 'Coord Verified' : 'Admin Area'}
                      </Badge>
                    </div>
                    <p className="text-[11px] text-[var(--ap-text-muted)] truncate">
                      {m.market.district}, {m.market.state}
                      {m.latest_observed_snapshot
                        ? ` · ${m.latest_observed_snapshot.variety || 'Std'}/${m.latest_observed_snapshot.grade || 'Std'} · ${m.latest_observed_snapshot.arrival_date}`
                        : ' · No matching observed crop snapshot'}
                    </p>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="ap-font-mono text-sm font-bold text-[var(--ap-accent-teal)]">
                      {m.latest_observed_snapshot
                        ? `${formatInrCurrency(m.latest_observed_snapshot.modal_price)}`
                        : 'No Snapshot'}
                    </span>
                    {m.latest_observed_snapshot ? (
                      <div className="text-[10px] text-[var(--ap-text-muted)]">
                        /{m.latest_observed_snapshot.price_unit}
                      </div>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card
          title="Next Actions & Recent Workspace Activity"
          subtitle="Real workspace setup actions and bounded recent history (zero fabricated chores)"
          badge={<Badge tone="info">{recentActivity.length} Logged</Badge>}
          className="xl:col-span-6"
        >
          <div className="space-y-3">
            <div className="space-y-2">
              {setupChecklist.map((task) => (
                <div
                  key={task.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={task.tone}>{task.ctaLabel}</Badge>
                      <span className="font-bold text-xs text-[var(--ap-text-primary)] break-words">
                        {task.label}
                      </span>
                    </div>
                    <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5 break-words">
                      {task.detail}
                    </p>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => navigate(task.to)}>
                    Open
                  </Button>
                </div>
              ))}
            </div>

            {recentActivity.length > 0 ? (
              <div className="pt-2 border-t border-[var(--ap-border-subtle)] space-y-1.5">
                <p className="text-[10px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                  Recent Saved Activity
                </p>
                {recentActivity.slice(0, 3).map((act) => (
                  <Link
                    key={act.id}
                    to={routeForActivity(act)}
                    className="min-h-[38px] flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] px-2.5 py-1.5 hover:bg-[var(--ap-bg-subtle)] text-xs"
                  >
                    <span className="flex items-center gap-1.5 min-w-0 truncate text-[var(--ap-text-primary)] font-medium">
                      <Calendar size={13} className="text-[var(--ap-accent-blue)] shrink-0" />
                      <span className="truncate">
                        {formatRecentActivityLabel(act)} · {act.resource_id}
                      </span>
                    </span>
                    <span className="text-[10px] text-[var(--ap-accent-teal)] font-bold shrink-0">
                      Resume →
                    </span>
                  </Link>
                ))}
              </div>
            ) : null}
          </div>
        </Card>
      </div>
    </div>
  );
};

export default FarmerDashboardOverview;
