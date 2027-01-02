import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Bookmark,
  BookmarkCheck,
  Calendar,
  Compass,
  Info,
  MapPin,
  RefreshCw,
  Scale,
  TrendingUp,
} from 'lucide-react';
import { fetchComparableCommodities, fetchCrossMandiComparison } from '../../api/marketComparisonService';
import {
  fetchRecommendedSeries,
  getSpecificMarketPrice,
  type VerifiedSeriesMatch,
} from '../../api/service';
import { addSavedMarket, deleteSavedMarket, fetchWorkspaceOverview } from '../../api/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useShell } from '../../context/ShellContext';
import { useRuntimeMetadata } from '../../hooks/useRuntimeMetadata';
import type { ComparableCommodityItem, ComparableMarketEntry, CrossMandiComparisonResponse } from '../../types/marketComparison';
import type { SavedMarketItem } from '../../types/workspace';
import { formatInrCurrency, formatIndianNumber } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import type { MarketPriceResult } from '../../utils/provenance';
import BenchmarkReferenceCards from '../BenchmarkReferenceCards';
import MarketCharts from '../MarketCharts';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FilterBar,
  KpiCard,
  LoadingState,
  PageHeader,
  SelectControl,
} from '../ui';
import {
  classifyObservationFreshness,
  filterComparableCommodities,
  filterMarketsByLocation,
  isMarketSaved,
} from './marketIntelligenceHelpers';

export const MarketIntelligenceView: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { isMobileAppShell } = useShell();
  const { coverage } = useRuntimeMetadata(true);

  const [commodities, setCommodities] = useState<ComparableCommodityItem[]>([]);
  const [commoditiesLoading, setCommoditiesLoading] = useState(true);
  const [commoditiesError, setCommoditiesError] = useState<string | null>(null);
  const [commoditySearch, setCommoditySearch] = useState('');

  const [selectedCropId, setSelectedCropId] = useState('turmeric');
  const [selectedCropName, setSelectedCropName] = useState('Turmeric');
  const [selectedVariety, setSelectedVariety] = useState<string>('');
  const [selectedGrade, setSelectedGrade] = useState<string>('');

  const [stateFilter, setStateFilter] = useState('');
  const [districtFilter, setDistrictFilter] = useState('');
  const [marketSearch, setMarketSearch] = useState('');

  const [comparison, setComparison] = useState<CrossMandiComparisonResponse | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(true);
  const [comparisonError, setComparisonError] = useState<string | null>(null);

  const [selectedMarket, setSelectedMarket] = useState<ComparableMarketEntry | null>(null);
  const [recommendedSeries, setRecommendedSeries] = useState<VerifiedSeriesMatch[]>([]);
  const [marketHistory, setMarketHistory] = useState<MarketPriceResult | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [savedMarkets, setSavedMarkets] = useState<SavedMarketItem[]>([]);
  const [saveBusyId, setSaveBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Load canonical commodity catalog
  useEffect(() => {
    const controller = new AbortController();
    setCommoditiesLoading(true);
    setCommoditiesError(null);

    fetchComparableCommodities({ min_markets: 1, limit: 120 }, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        const items = res.items ?? [];
        setCommodities(items);
        if (items.length > 0 && !items.some((c) => c.canonical_crop_id === selectedCropId)) {
          const turmeric = items.find((c) => c.canonical_crop_id === 'turmeric') ?? items[0];
          setSelectedCropId(turmeric.canonical_crop_id);
          setSelectedCropName(turmeric.display_name);
        }
      })
      .catch((err) => {
        if (!isRequestCancellation(err, controller.signal)) {
          setCommoditiesError('Unable to load AGMARKNET commodity catalog.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCommoditiesLoading(false);
      });

    return () => controller.abort();
  }, []);

  // Load saved markets if authenticated
  const refreshSavedMarkets = useCallback(
    async (signal?: AbortSignal) => {
      if (!isAuthenticated) {
        setSavedMarkets([]);
        return;
      }
      try {
        const ov = await fetchWorkspaceOverview(signal);
        if (!signal?.aborted) setSavedMarkets(ov.saved_markets ?? []);
      } catch {
        if (!signal?.aborted) setSavedMarkets([]);
      }
    },
    [isAuthenticated]
  );

  useEffect(() => {
    const controller = new AbortController();
    void refreshSavedMarkets(controller.signal);
    return () => controller.abort();
  }, [refreshSavedMarkets]);

  // Load crop-specific comparison & mandi list + recommended series
  const loadMarketIntelligence = useCallback(() => {
    if (!selectedCropId.trim()) return;
    const controller = new AbortController();
    setComparisonLoading(true);
    setComparisonError(null);

    Promise.all([
      fetchCrossMandiComparison(
        {
          crop: selectedCropId,
          variety: selectedVariety || undefined,
          grade: selectedGrade || undefined,
          freshness_days: 1095,
          limit_markets: 50,
        },
        controller.signal
      ),
      fetchRecommendedSeries(selectedCropName || selectedCropId, 8, controller.signal).catch(() => null),
    ])
      .then(([cmpRes, recRes]) => {
        if (controller.signal.aborted) return;
        setComparison(cmpRes);
        setRecommendedSeries(recRes?.matches ?? []);
        const list = cmpRes.markets ?? [];
        setSelectedMarket((prev) => {
          if (prev && list.some((m) => m.market_key === prev.market_key)) {
            return list.find((m) => m.market_key === prev.market_key) ?? list[0] ?? null;
          }
          return list[0] ?? null;
        });
      })
      .catch((err) => {
        if (!isRequestCancellation(err, controller.signal)) {
          setComparison(null);
          setComparisonError('Unable to load AGMARKNET observations for the selected commodity.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setComparisonLoading(false);
      });

    return () => controller.abort();
  }, [selectedCropId, selectedCropName, selectedGrade, selectedVariety]);

  useEffect(() => {
    const cancel = loadMarketIntelligence();
    return () => cancel?.();
  }, [loadMarketIntelligence]);

  // Load historical price curve strictly for the selected mandi + variety + grade
  useEffect(() => {
    if (!selectedMarket) {
      setMarketHistory(null);
      return;
    }
    let active = true;
    setHistoryLoading(true);

    getSpecificMarketPrice(
      'India',
      selectedMarket.state,
      selectedMarket.district,
      selectedMarket.market_name,
      selectedCropName || selectedCropId,
      {
        canonical_market_id: selectedMarket.canonical_market_id,
        variety: selectedMarket.variety,
        grade: selectedMarket.grade,
        limit: 500,
        allow_state_aggregate: false,
        allow_synthetic_fallback: false,
      }
    )
      .then((res) => {
        if (active) setMarketHistory(res);
      })
      .catch(() => {
        if (active) setMarketHistory(null);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });

    return () => {
      active = false;
    };
  }, [selectedCropId, selectedCropName, selectedMarket]);

  const filteredCommodities = useMemo(
    () => filterComparableCommodities(commodities, commoditySearch),
    [commodities, commoditySearch]
  );

  const availableStates = useMemo(() => {
    const set = new Set((comparison?.markets ?? []).map((m) => m.state).filter(Boolean));
    return Array.from(set).sort();
  }, [comparison]);

  const availableDistricts = useMemo(() => {
    const set = new Set(
      (comparison?.markets ?? [])
        .filter((m) => !stateFilter || m.state.toLowerCase() === stateFilter.toLowerCase())
        .map((m) => m.district)
        .filter(Boolean)
    );
    return Array.from(set).sort();
  }, [comparison, stateFilter]);

  const filteredMarkets = useMemo(
    () =>
      filterMarketsByLocation(comparison?.markets ?? [], {
        state: stateFilter,
        district: districtFilter,
        search: marketSearch,
      }),
    [comparison, districtFilter, marketSearch, stateFilter]
  );

  const handleSelectCrop = (crop: ComparableCommodityItem) => {
    setSelectedCropId(crop.canonical_crop_id);
    setSelectedCropName(crop.display_name);
    setSelectedVariety('');
    setSelectedGrade('');
    setStateFilter('');
    setDistrictFilter('');
    setMarketSearch('');
    setNotice(null);
  };

  const handleToggleSaveMarket = async (entry: ComparableMarketEntry) => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    if (!entry.canonical_market_id) {
      setNotice(`"${entry.market_name}" has no canonical mandi ID mapped for bookmarking yet.`);
      return;
    }
    setSaveBusyId(entry.market_key);
    setNotice(null);
    try {
      const existing = isMarketSaved(savedMarkets, entry.canonical_market_id);
      if (existing) {
        await deleteSavedMarket(existing.id);
        setNotice(`Removed "${entry.market_name}" from your saved mandis.`);
      } else {
        await addSavedMarket({
          canonical_market_id: entry.canonical_market_id,
          followed_crop_id: selectedCropId,
          preferred_variety: entry.variety,
          preferred_grade: entry.grade,
        });
        setNotice(`Saved "${entry.market_name}" (${entry.variety}/${entry.grade}) to your watchlist.`);
      }
      await refreshSavedMarkets();
    } catch {
      setNotice('Unable to update saved market watchlist. Please retry.');
    } finally {
      setSaveBusyId(null);
    }
  };

  const cov = coverage.data;
  const activeFreshness = classifyObservationFreshness(
    selectedMarket?.latest_arrival_date,
    comparison?.dataset_latest_date ?? cov?.latest_arrival_date
  );
  const existingSaveForSelected = isMarketSaved(savedMarkets, selectedMarket?.canonical_market_id);

  const spotHistorySeries = useMemo(() => {
    const pts = marketHistory?.daily_series ?? [];
    if (pts.length < 2) return null;
    const nums = pts
      .slice(-14)
      .map((p) => Number(p.modal_price))
      .filter((n) => Number.isFinite(n) && n > 0);
    return nums.length >= 2 ? nums : null;
  }, [marketHistory?.daily_series]);

  return (
    <div className="space-y-4 sm:space-y-5 min-w-0">
      <PageHeader
        title="Market Intelligence"
        subtitle="Observed AGMARKNET wholesale arrivals, variety/grade segregated series, origin filters, and international benchmarks"
        breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Markets' }]}
        statusBadge={{ label: 'Observed History · Verified Coords Disclosed', tone: 'verified' }}
        heroScene="mandi-market"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              iconLeft={<RefreshCw size={14} />}
              onClick={() => loadMarketIntelligence()}
            >
              Refresh
            </Button>
            <Button
              size="sm"
              variant="primary"
              iconLeft={<Scale size={14} />}
              onClick={() => navigate('/markets/compare')}
            >
              Compare Multi-Mandi
            </Button>
          </div>
        }
      />

      {notice ? <DataStateBanner tone="info" title={notice} /> : null}

      {/* A. Dataset Coverage & Market Overview KPIs */}
      <section aria-label="Market coverage summary" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4 min-w-0">
        <KpiCard
          title="Matched Commodities"
          value={commodities.length > 0 ? String(commodities.length) : cov?.matched_canonical_crop_ids != null ? String(cov.matched_canonical_crop_ids) : null}
          unitLabel="canonical crops"
          caption="Distinct AGMARKNET observed series"
          provenance={{ label: 'AGMARKNET Catalog', tone: 'verified' }}
          tone="teal"
        />
        <KpiCard
          title="Observed Mandis"
          value={
            cov?.distinct_mandis_observed != null
              ? formatIndianNumber(cov.distinct_mandis_observed)
              : comparison?.markets?.length
                ? `${comparison.markets.length} active`
                : null
          }
          caption={
            cov?.matched_canonical_mandis != null
              ? `${cov.matched_canonical_mandis} canonical · coord != live price`
              : `${selectedCropName} comparison cohorts`
          }
          provenance={{ label: 'Dataset Coverage', tone: 'info' }}
          tone="blue"
        />
        <KpiCard
          title="Selected Mandi Rate"
          value={selectedMarket ? formatInrCurrency(selectedMarket.latest_modal_price) : null}
          unitLabel={selectedMarket ? `/${selectedMarket.price_unit.replace(/^INR\//i, '')}` : undefined}
          sparkline={spotHistorySeries}
          caption={selectedMarket ? `${selectedMarket.market_name} (${selectedMarket.latest_arrival_date})` : 'Select mandi below'}
          provenance={{ label: selectedMarket ? 'Observed Spot' : 'Pending', tone: selectedMarket ? 'verified' : 'neutral' }}
          tone="gold"
        />
        <KpiCard
          title="Saved Mandis Watchlist"
          value={isAuthenticated ? String(savedMarkets.length) : 'Sign In'}
          unitLabel={isAuthenticated ? (savedMarkets.length === 1 ? 'mandi' : 'mandis') : undefined}
          caption={isAuthenticated ? 'Synced with My Workspace' : 'Sign in to bookmark mandis'}
          provenance={{ label: isAuthenticated ? 'User Watchlist' : 'Guest View', tone: isAuthenticated ? 'verified' : 'neutral' }}
          tone="orange"
        />
      </section>

      {/* B. Searchable Commodity Selector & Strict Variety/Grade Segregated Cohorts */}
      <Card
        title="Commodity & Variety Cohort Selection"
        subtitle="Select a crop first, then choose a strict variety/grade series (varieties and units are never blended)."
        badge={
          <Badge tone="verified">{selectedCropName}</Badge>
        }
        headerActions={
          <div className="flex items-center gap-2">
            <AgriVisualAsset variant="crop" commodity={selectedCropName} size="sm" photo />
            <span className="text-xs font-semibold text-[var(--ap-text-secondary)]">INR / quintal</span>
          </div>
        }
      >
        {commoditiesLoading ? (
          <LoadingState rows={2} label="Loading observed commodities..." />
        ) : commoditiesError ? (
          <ErrorState message={commoditiesError} />
        ) : (
          <div className="space-y-3">
            <FilterBar
              searchValue={commoditySearch}
              onSearchChange={setCommoditySearch}
              searchPlaceholder="Search crops (Wheat, Turmeric, Onion, Soyabean...)"
              searchLabel="Search commodities"
            >
              <div className="min-w-[200px]">
                <SelectControl
                  id="mkt-intel-crop-select"
                  label="Selected Commodity"
                  value={selectedCropId}
                  options={filteredCommodities.map((c) => ({
                    value: c.canonical_crop_id,
                    label: `${c.display_name} (${c.distinct_markets} mandis · ${formatIndianNumber(c.observation_count)} obs)`,
                  }))}
                  onChange={(e) => {
                    const picked = commodities.find((c) => c.canonical_crop_id === e.target.value);
                    if (picked) handleSelectCrop(picked);
                  }}
                />
              </div>
            </FilterBar>

            {/* Quick commodity pills (swipeable on Mobile App-Style Shell) */}
            <div className={isMobileAppShell ? 'flex gap-2 overflow-x-auto pb-1 no-scrollbar' : 'flex flex-wrap gap-1.5'}>
              {filteredCommodities.slice(0, 10).map((c) => {
                const active = c.canonical_crop_id === selectedCropId;
                return (
                  <button
                    key={c.canonical_crop_id}
                    type="button"
                    onClick={() => handleSelectCrop(c)}
                    className={`min-h-[38px] shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold cursor-pointer transition-colors ${
                      active
                        ? 'bg-[var(--ap-accent-teal)] text-[var(--ap-text-inverse)] border-transparent'
                        : 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border-[var(--ap-border-subtle)] hover:text-[var(--ap-text-primary)]'
                    }`}
                  >
                    <span>{c.display_name}</span>
                    <span className="text-[10px] opacity-80">({c.distinct_markets})</span>
                  </button>
                );
              })}
            </div>

            {comparison && comparison.available_variety_groups.length > 0 ? (
              <div className="pt-2 border-t border-[var(--ap-border-subtle)] space-y-1.5">
                <p className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                  Variety & Grade Series (Strictly Separated · Never Averaged):
                </p>
                <div className="flex flex-wrap gap-2">
                  {comparison.available_variety_groups.map((grp) => (
                    <button
                      key={`${grp.variety}-${grp.grade}-${grp.price_unit}`}
                      type="button"
                      aria-pressed={grp.is_selected}
                      onClick={() => {
                        setSelectedVariety(grp.variety);
                        setSelectedGrade(grp.grade);
                      }}
                      className={`min-h-[38px] rounded-[var(--ap-radius-sm)] border px-3 py-1 text-xs font-semibold cursor-pointer ${
                        grp.is_selected
                          ? 'bg-[var(--ap-accent-teal-soft)] border-[var(--ap-accent-teal)] text-[var(--ap-accent-teal)]'
                          : 'bg-[var(--ap-bg-subtle)] border-[var(--ap-border-subtle)] text-[var(--ap-text-secondary)]'
                      }`}
                    >
                      {grp.variety || 'Std'} / {grp.grade || 'Std'} · {grp.market_count} mandis · {grp.latest_date}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        )}
      </Card>

      {/* D. Reference 02 Headline Observed Spot Card + "About These Prices" Provenance */}
      {comparisonLoading ? (
        <LoadingState rows={4} label={`Loading ${selectedCropName} market intelligence...`} />
      ) : comparisonError ? (
        <ErrorState message={comparisonError} onRetry={() => loadMarketIntelligence()} />
      ) : !selectedMarket ? (
        <EmptyState
          title={`No observed mandi records for ${selectedCropName}`}
          description="Try selecting another commodity or clearing active state/district filters."
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch min-w-0">
          <Card
            title={`${selectedMarket.market_name} — ${selectedCropName}`}
            subtitle={`${selectedMarket.district}, ${selectedMarket.state} · ${selectedMarket.variety || 'Std'} / ${selectedMarket.grade || 'Std'}`}
            badge={<Badge tone={activeFreshness.tone}>{activeFreshness.label}</Badge>}
            headerActions={
              <Button
                size="sm"
                variant={existingSaveForSelected ? 'primary' : 'secondary'}
                iconLeft={existingSaveForSelected ? <BookmarkCheck size={14} /> : <Bookmark size={14} />}
                disabled={saveBusyId === selectedMarket.market_key}
                onClick={() => handleToggleSaveMarket(selectedMarket)}
              >
                {isAuthenticated ? (existingSaveForSelected ? 'Saved Mandi' : 'Save Mandi') : 'Sign In to Save'}
              </Button>
            }
            className="xl:col-span-7"
          >
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <AgriVisualAsset variant="crop" commodity={selectedCropName} size="lg" photo />
                  <div className="min-w-0">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                      Latest Observed Modal Price
                    </div>
                    <div className="ap-font-mono text-2xl sm:text-3xl font-bold text-[var(--ap-text-primary)] mt-0.5">
                      {formatInrCurrency(selectedMarket.latest_modal_price)}{' '}
                      <span className="text-sm font-medium text-[var(--ap-text-muted)]">
                        / {selectedMarket.price_unit.replace(/^INR\//i, '')}
                      </span>
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={selectedMarket.coordinates_verified ? 'verified' : 'neutral'}>
                    <MapPin size={11} />
                    {selectedMarket.coordinates_verified ? 'Coords Verified' : 'Admin Center Only'}
                  </Badge>
                  <Badge tone="neutral">
                    <Calendar size={11} /> {selectedMarket.latest_arrival_date}
                  </Badge>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                  <span className="text-[10px] uppercase text-[var(--ap-text-muted)] block">Observed Range</span>
                  <strong className="ap-font-mono text-[var(--ap-text-primary)]">
                    {formatInrCurrency(selectedMarket.latest_min_price)} – {formatInrCurrency(selectedMarket.latest_max_price)}
                  </strong>
                </div>
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                  <span className="text-[10px] uppercase text-[var(--ap-text-muted)] block">Period Mean</span>
                  <strong className="ap-font-mono text-[var(--ap-text-primary)]">
                    {formatInrCurrency(selectedMarket.period_mean_modal_price)}
                  </strong>
                </div>
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                  <span className="text-[10px] uppercase text-[var(--ap-text-muted)] block">Arrival Obs</span>
                  <strong className="ap-font-mono text-[var(--ap-text-primary)]">
                    {selectedMarket.observation_count} dates
                  </strong>
                </div>
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                  <span className="text-[10px] uppercase text-[var(--ap-text-muted)] block">Source Dataset</span>
                  <strong className="text-[var(--ap-text-primary)] truncate block">
                    {selectedMarket.source_name || 'AGMARKNET'}
                  </strong>
                </div>
              </div>
            </div>
          </Card>

          {/* Reference 02: About Our Prices Disclosure Box */}
          <Card
            title="About Observed Prices & Provenance"
            badge={<Badge tone="info">Transparency Rules</Badge>}
            className="xl:col-span-5"
          >
            <ul className="space-y-2 text-xs text-[var(--ap-text-secondary)] leading-relaxed">
              <li className="flex items-start gap-2">
                <Info size={14} className="text-[var(--ap-accent-teal)] mt-0.5 shrink-0" />
                <span>
                  Prices reflect verified historical AGMARKNET mandi arrivals (observed through{' '}
                  <strong>{selectedMarket.latest_arrival_date}</strong>) — never labeled as real-time live spot tickers.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <MapPin size={14} className="text-[var(--ap-accent-blue)] mt-0.5 shrink-0" />
                <span>
                  <strong>Coords Verified</strong> confirms physical mandi geolocation from ISRO Bhuvan 1:1 matching; it does not imply live arrival streams.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <TrendingUp size={14} className="text-[var(--ap-accent-gold)] mt-0.5 shrink-0" />
                <span>
                  Series are strictly separated by canonical commodity, variety, grade, and INR/quintal unit. International benchmarks below retain native USD/EUR units.
                </span>
              </li>
            </ul>
            <div className="pt-3 flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" iconLeft={<Scale size={13} />} onClick={() => navigate('/markets/compare')}>
                Compare Across Mandis
              </Button>
              <Button size="sm" variant="subtle" iconLeft={<Compass size={13} />} onClick={() => navigate('/explorer')}>
                View on Explorer Map
              </Button>
            </div>
          </Card>
        </div>
      )}

      {/* C & F. State/District Origin Filter + Selectable Mandi Cards + Saved Mandis */}
      {comparison && comparison.markets.length > 0 ? (
        <Card
          title={`Mandis Reporting ${selectedCropName}`}
          subtitle="Tap any mandi to inspect its observed price curve, freshness date, and save to your watchlist."
          badge={<Badge tone="neutral">{filteredMarkets.length} Shown</Badge>}
        >
          <div className="space-y-3">
            <FilterBar
              searchValue={marketSearch}
              onSearchChange={setMarketSearch}
              searchPlaceholder="Search mandi or district..."
              searchLabel="Filter mandis"
            >
              <SelectControl
                id="mkt-intel-state"
                label="State"
                value={stateFilter}
                options={[{ value: '', label: 'All States' }, ...availableStates.map((s) => ({ value: s, label: s }))]}
                onChange={(e) => {
                  setStateFilter(e.target.value);
                  setDistrictFilter('');
                }}
              />
              <SelectControl
                id="mkt-intel-district"
                label="District"
                value={districtFilter}
                options={[{ value: '', label: 'All Districts' }, ...availableDistricts.map((d) => ({ value: d, label: d }))]}
                onChange={(e) => setDistrictFilter(e.target.value)}
              />
            </FilterBar>

            {filteredMarkets.length === 0 ? (
              <EmptyState
                title="No mandis match your origin filters"
                description="Reset State or District filters to inspect all reporting mandis."
              />
            ) : (
              <div className={isMobileAppShell ? 'flex gap-3 overflow-x-auto pb-2 no-scrollbar' : 'grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3'}>
                {filteredMarkets.slice(0, 12).map((m) => {
                  const isActive = selectedMarket?.market_key === m.market_key;
                  const saved = isMarketSaved(savedMarkets, m.canonical_market_id);
                  const fr = classifyObservationFreshness(m.latest_arrival_date, comparison.dataset_latest_date);
                  return (
                    <div
                      key={m.market_key}
                      className={`${isMobileAppShell ? 'min-w-[260px] shrink-0' : 'min-w-0'} rounded-[var(--ap-radius-md)] border p-3.5 transition-colors space-y-2 ${
                        isActive
                          ? 'border-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)]'
                          : 'border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h4 className="font-bold text-sm text-[var(--ap-text-primary)] truncate">
                            {m.market_name}
                          </h4>
                          <p className="text-[11px] text-[var(--ap-text-muted)] truncate">
                            {m.district}, {m.state}
                          </p>
                        </div>
                        <Badge tone={fr.tone}>{fr.label}</Badge>
                      </div>

                      <div className="flex items-baseline justify-between gap-2">
                        <span className="ap-font-mono text-base font-bold text-[var(--ap-text-primary)]">
                          {formatInrCurrency(m.latest_modal_price)}
                          <span className="text-[10px] font-normal text-[var(--ap-text-muted)]"> / qtl</span>
                        </span>
                        <span className="text-[10px] text-[var(--ap-text-muted)]">
                          {m.latest_arrival_date} · {m.observation_count} obs
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <Button size="sm" variant={isActive ? 'primary' : 'secondary'} onClick={() => setSelectedMarket(m)}>
                          {isActive ? 'Inspecting' : 'Inspect Curve'}
                        </Button>
                        <Button
                          size="sm"
                          variant="subtle"
                          iconLeft={saved ? <BookmarkCheck size={13} /> : <Bookmark size={13} />}
                          disabled={saveBusyId === m.market_key}
                          onClick={() => handleToggleSaveMarket(m)}
                        >
                          {saved ? 'Saved' : 'Save'}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </Card>
      ) : null}

      {/* E. Historical Price Curve for Selected Mandi + Saved Markets Shortcuts */}
      {selectedMarket ? (
        <Card
          title={`Historical Observed Price Trend — ${selectedMarket.market_name}`}
          subtitle={`${selectedCropName} (${selectedMarket.variety}/${selectedMarket.grade}) · Non-interpolated daily & monthly observations`}
          badge={<Badge tone="verified">INR / Quintal</Badge>}
        >
          {historyLoading ? (
            <LoadingState rows={4} label="Loading observed mandi price series..." />
          ) : (
            <MarketCharts
              size="large"
              activeCrop={selectedCropName}
              dataOverride={marketHistory?.monthly_prices ?? []}
              dailyOverride={marketHistory?.daily_series ?? []}
              provenanceOverride={marketHistory}
              location={{
                country: 'India',
                state: selectedMarket.state,
                district: selectedMarket.district,
                market: selectedMarket.market_name,
              }}
              recommendedMarkets={recommendedSeries}
              onSelectRecommendedMarket={(rec) => {
                const match = (comparison?.markets ?? []).find(
                  (m) =>
                    m.market_name === rec.market &&
                    m.state === rec.state &&
                    m.variety === rec.variety
                );
                if (match) setSelectedMarket(match);
              }}
            />
          )}
        </Card>
      ) : null}

      {/* International Benchmarks (Kept strictly in native currency/unit) */}
      <BenchmarkReferenceCards cropName={selectedCropName} canonicalCropId={selectedCropId} />

      {/* Saved Mandis Summary Footer */}
      {isAuthenticated ? (
        <Card
          title="My Saved Mandis Watchlist"
          subtitle="Direct synced bookmarks from /workspace/markets"
          badge={<Badge tone="verified">{savedMarkets.length} Saved</Badge>}
          headerActions={
            <Link to="/workspace" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
              Manage Watchlist
            </Link>
          }
        >
          {savedMarkets.length === 0 ? (
            <EmptyState
              title="No Saved Mandis Yet"
              description="Click 'Save' on any mandi card above to track arrival updates cleanly across Dashboard & Markets."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {savedMarkets.map((s) => (
                <div
                  key={s.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-xs text-[var(--ap-text-primary)] truncate">
                      {s.market.market_name}
                    </div>
                    <div className="text-[11px] text-[var(--ap-text-muted)] truncate">
                      {s.market.district}, {s.market.state}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="ap-font-mono text-xs font-bold text-[var(--ap-accent-teal)]">
                      {s.latest_observed_snapshot
                        ? formatInrCurrency(s.latest_observed_snapshot.modal_price)
                        : 'No Crop Match'}
                    </div>
                    <div className="text-[10px] text-[var(--ap-text-muted)]">
                      {s.latest_observed_snapshot?.arrival_date ?? 'Saved'}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}
    </div>
  );
};

export default MarketIntelligenceView;
