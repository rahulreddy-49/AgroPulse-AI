import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  BarChart2,
  Filter,
  Globe,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sun,
  TrendingUp,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import {
  fetchAllStatisticalSeries,
  fetchStatisticalCoverage,
  fetchStatisticalForecast,
  fetchVerifiedSeriesObservations,
  isAbortError,
  StatisticalForecastApiError,
  SUPPORTED_STATISTICAL_HORIZONS,
} from '../api/statisticalForecastService';
import StatisticalCoverageSummary from '../components/forecast/StatisticalCoverageSummary';
import StatisticalForecastResultCard from '../components/forecast/StatisticalForecastResultCard';
import StatisticalHistoryChart from '../components/forecast/StatisticalHistoryChart';
import StatisticalMethodTransparencyPanel from '../components/forecast/StatisticalMethodTransparencyPanel';
import type {
  ForecastHorizon,
  StatisticalCoverageResponse,
  StatisticalMultiHorizonResponse,
  StatisticalSeriesSummary,
  VerifiedObservationsResult,
  VerifiedSeriesObservation,
} from '../types/statisticalForecast';
import {
  ELIGIBILITY_STATUS_META,
  resolveMarketsForCrop,
  resolveSubSeriesForMarketCrop,
  resolveUniqueCrops,
} from '../utils/statisticalForecastHelpers';

interface StatisticalForecastPageProps {
  embedded?: boolean;
  isDarkMode?: boolean;
  toggleDarkMode?: () => void;
}

export const StatisticalForecastPage: React.FC<StatisticalForecastPageProps> = ({
  embedded = false,
  isDarkMode = true,
  toggleDarkMode,
}) => {
  const navigate = useNavigate();

  const [coverage, setCoverage] = useState<StatisticalCoverageResponse | null>(null);
  const [coverageLoading, setCoverageLoading] = useState(true);
  const [coverageError, setCoverageError] = useState<string | null>(null);

  const [allSeries, setAllSeries] = useState<StatisticalSeriesSummary[]>([]);
  const [seriesLoading, setSeriesLoading] = useState(true);
  const [seriesError, setSeriesError] = useState<string | null>(null);

  const [eligibleOnly, setEligibleOnly] = useState(false);
  const [selectedCropId, setSelectedCropId] = useState<string>('');
  const [selectedMarketId, setSelectedMarketId] = useState<string>('');
  const [selectedVariety, setSelectedVariety] = useState<string | null>(null);
  const [selectedGrade, setSelectedGrade] = useState<string | null>(null);
  const [selectedHorizon, setSelectedHorizon] = useState<ForecastHorizon>(1);

  const [multiForecast, setMultiForecast] = useState<StatisticalMultiHorizonResponse | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [forecastError, setForecastError] = useState<StatisticalForecastApiError | null>(null);

  const [observations, setObservations] = useState<VerifiedSeriesObservation[]>([]);
  const [obsLoading, setObsLoading] = useState(false);
  const [obsError, setObsError] = useState<string | null>(null);
  const [obsMeta, setObsMeta] = useState<VerifiedObservationsResult | null>(null);

  const catalogReqRef = useRef(0);
  const forecastReqRef = useRef(0);
  const didInitializeRef = useRef(false);

  const loadCoverageAndSeries = useCallback(async (signal?: AbortSignal) => {
    const reqId = ++catalogReqRef.current;
    setCoverageLoading(true);
    setSeriesLoading(true);
    setCoverageError(null);
    setSeriesError(null);

    const [covRes, serRes] = await Promise.allSettled([
      fetchStatisticalCoverage({ signal }),
      fetchAllStatisticalSeries({ eligibleOnly: false }, { signal }),
    ]);

    if (reqId !== catalogReqRef.current) return;

    if (covRes.status === 'fulfilled') {
      setCoverage(covRes.value);
    } else if (!isAbortError(covRes.reason)) {
      setCoverageError(
        covRes.reason instanceof Error ? covRes.reason.message : 'Unable to load statistical coverage.'
      );
    }
    setCoverageLoading(false);

    if (serRes.status === 'fulfilled') {
      const items = serRes.value.items || [];
      setAllSeries(items);

      // Initialize once with an unambiguous eligible series if one exists; never auto-pick when ambiguous.
      if (!didInitializeRef.current && items.length > 0) {
        didInitializeRef.current = true;
        const singleEligible = items.find((s) => {
          if (!s.overall_eligible) return false;
          const siblings = items.filter(
            (x) => x.canonical_crop_id === s.canonical_crop_id && x.market_id === s.market_id
          );
          return siblings.length === 1;
        });
        const seed = singleEligible ?? items[0];
        const seedSiblings = items.filter(
          (x) => x.canonical_crop_id === seed.canonical_crop_id && x.market_id === seed.market_id
        );
        setSelectedCropId(seed.canonical_crop_id);
        setSelectedMarketId(seed.market_id);
        if (seedSiblings.length === 1) {
          setSelectedVariety(seed.variety);
          setSelectedGrade(seed.grade);
        } else {
          setSelectedVariety(null);
          setSelectedGrade(null);
        }
      }
    } else if (!isAbortError(serRes.reason)) {
      setSeriesError(
        serRes.reason instanceof Error ? serRes.reason.message : 'Unable to load verified market series.'
      );
    }
    setSeriesLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadCoverageAndSeries(controller.signal);
    return () => controller.abort();
  }, [loadCoverageAndSeries]);

  const visibleSeries = useMemo(
    () => (eligibleOnly ? allSeries.filter((s) => s.overall_eligible) : allSeries),
    [allSeries, eligibleOnly]
  );

  const cropOptions = useMemo(() => resolveUniqueCrops(visibleSeries), [visibleSeries]);
  const marketOptions = useMemo(
    () => (selectedCropId ? resolveMarketsForCrop(visibleSeries, selectedCropId) : []),
    [visibleSeries, selectedCropId]
  );
  const subSeriesOptions = useMemo(
    () =>
      selectedCropId && selectedMarketId
        ? resolveSubSeriesForMarketCrop(visibleSeries, selectedCropId, selectedMarketId)
        : [],
    [visibleSeries, selectedCropId, selectedMarketId]
  );

  const exactSelectedSeries = useMemo(() => {
    if (selectedVariety === null || selectedGrade === null) return null;
    return (
      subSeriesOptions.find((s) => s.variety === selectedVariety && s.grade === selectedGrade) || null
    );
  }, [subSeriesOptions, selectedVariety, selectedGrade]);

  const needsDisambiguation =
    Boolean(selectedCropId && selectedMarketId) &&
    subSeriesOptions.length > 1 &&
    exactSelectedSeries === null;

  const handleCropChange = (newCropId: string) => {
    setSelectedCropId(newCropId);
    const nextMarkets = resolveMarketsForCrop(visibleSeries, newCropId);
    if (nextMarkets.length === 1) {
      const onlyMkt = nextMarkets[0].marketId;
      setSelectedMarketId(onlyMkt);
      const subs = resolveSubSeriesForMarketCrop(visibleSeries, newCropId, onlyMkt);
      if (subs.length === 1) {
        setSelectedVariety(subs[0].variety);
        setSelectedGrade(subs[0].grade);
      } else {
        setSelectedVariety(null);
        setSelectedGrade(null);
      }
    } else {
      setSelectedMarketId('');
      setSelectedVariety(null);
      setSelectedGrade(null);
    }
    setMultiForecast(null);
    setObservations([]);
    setObsMeta(null);
    setForecastError(null);
  };

  const handleMarketChange = (newMarketId: string) => {
    setSelectedMarketId(newMarketId);
    if (!newMarketId) {
      setSelectedVariety(null);
      setSelectedGrade(null);
      setMultiForecast(null);
      setObservations([]);
      setObsMeta(null);
      return;
    }
    const subs = resolveSubSeriesForMarketCrop(visibleSeries, selectedCropId, newMarketId);
    if (subs.length === 1) {
      setSelectedVariety(subs[0].variety);
      setSelectedGrade(subs[0].grade);
    } else {
      // Never auto-select variety/grade when multiple sub-series exist
      setSelectedVariety(null);
      setSelectedGrade(null);
    }
    setMultiForecast(null);
    setObservations([]);
    setObsMeta(null);
    setForecastError(null);
  };

  const handleSelectSubSeries = (item: StatisticalSeriesSummary) => {
    setSelectedCropId(item.canonical_crop_id);
    setSelectedMarketId(item.market_id);
    setSelectedVariety(item.variety);
    setSelectedGrade(item.grade);
  };

  const handleJumpToEligibleExample = () => {
    const candidate =
      allSeries.find((s) => s.overall_eligible && s.series_id !== exactSelectedSeries?.series_id) ??
      allSeries.find((s) => s.overall_eligible);
    if (candidate) {
      setEligibleOnly(false);
      handleSelectSubSeries(candidate);
    }
  };

  const loadForecastAndHistory = useCallback(
    async (seriesItem: StatisticalSeriesSummary, signal?: AbortSignal) => {
      const reqId = ++forecastReqRef.current;
      setForecastLoading(true);
      setObsLoading(true);
      setForecastError(null);
      setObsError(null);

      const [fRes, oRes] = await Promise.allSettled([
        fetchStatisticalForecast(
          {
            marketId: seriesItem.market_id,
            cropId: seriesItem.canonical_crop_id,
            variety: seriesItem.variety,
            grade: seriesItem.grade,
            horizons: [...SUPPORTED_STATISTICAL_HORIZONS],
          },
          { signal }
        ),
        fetchVerifiedSeriesObservations(
          {
            marketId: seriesItem.market_id,
            cropId: seriesItem.canonical_crop_id,
            variety: seriesItem.variety,
            grade: seriesItem.grade,
          },
          { signal }
        ),
      ]);

      if (reqId !== forecastReqRef.current) return;

      if (fRes.status === 'fulfilled') {
        setMultiForecast(fRes.value);
      } else if (!isAbortError(fRes.reason)) {
        const apiErr =
          fRes.reason instanceof StatisticalForecastApiError
            ? fRes.reason
            : new StatisticalForecastApiError({
                message: 'Failed to load statistical forecast.',
                status: null,
                code: 'NETWORK_ERROR',
              });
        setForecastError(apiErr);
        setMultiForecast(null);
      }
      setForecastLoading(false);

      if (oRes.status === 'fulfilled') {
        setObservations(oRes.value.observations);
        setObsMeta(oRes.value);
      } else if (!isAbortError(oRes.reason)) {
        setObsError(
          oRes.reason instanceof Error
            ? oRes.reason.message
            : 'Unable to load historical observations for chart.'
        );
        setObservations([]);
        setObsMeta(null);
      }
      setObsLoading(false);
    },
    []
  );

  useEffect(() => {
    if (!exactSelectedSeries) return;
    const controller = new AbortController();
    loadForecastAndHistory(exactSelectedSeries, controller.signal);
    return () => controller.abort();
  }, [exactSelectedSeries, loadForecastAndHistory]);

  const activeHorizonForecast = multiForecast?.forecasts?.[`h=${selectedHorizon}`] ?? null;
  const hasEligibleAlternatives = allSeries.some((s) => s.overall_eligible);

  return (
    <div
      className={`${
        embedded ? '' : 'min-h-screen p-3 sm:p-6'
      } themed-subpage bg-[#FAF9F6] dark:bg-slate-950 text-slate-900 dark:text-slate-100 space-y-5 overflow-x-hidden min-w-0 w-full max-w-full`}
    >
      {/* Header / Page Introduction */}
      <header className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 min-w-0">
        <div className="space-y-1.5 min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {!embedded && (
              <button
                type="button"
                onClick={() => navigate('/dashboard')}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-stone-100 hover:bg-stone-200 text-xs font-bold text-slate-800 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <ArrowLeft size={13} /> Dashboard
              </button>
            )}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-[11px] font-bold max-w-full min-w-0">
              <ShieldCheck size={12} className="shrink-0" />
              <span className="min-w-0 break-words">Verified Official AGMARKNET Baselines</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200 text-[11px] font-bold max-w-full min-w-0">
              <span className="min-w-0 break-words">Separate from Synthetic ML Demo</span>
            </span>
          </div>

          <h1 className="text-lg sm:text-2xl font-extrabold tracking-tight text-slate-900 flex items-center gap-2 break-words">
            <TrendingUp className="text-indigo-700 shrink-0" size={22} />
            <span>Statistical Crop Price Forecasting</span>
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 max-w-3xl leading-relaxed break-words">
            Forecasts are calculated exclusively from verified historical AGMARKNET agricultural market observations
            using causal past-only statistical baselines (<code className="font-mono">naive_last</code> vs{' '}
            <code className="font-mono">rolling_mean_3</code>). Series without sufficient continuous verified history
            are transparently excluded rather than fabricated.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start lg:self-auto min-w-0 max-w-full">
          {!embedded && (
            <>
              {toggleDarkMode && (
                <button
                  type="button"
                  onClick={toggleDarkMode}
                  aria-label="Toggle theme"
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-stone-200 bg-white hover:bg-stone-50 text-xs font-bold text-slate-800 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  {isDarkMode ? <Sun size={14} className="text-amber-400" /> : <Moon size={14} className="text-slate-700" />}
                  {isDarkMode ? 'Light' : 'Dark'}
                </button>
              )}
              <button
                type="button"
                onClick={() => navigate('/explorer')}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-stone-200 bg-white hover:bg-stone-50 text-xs font-bold text-slate-800 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <Globe size={14} className="text-amber-600" /> Global Explorer
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => loadCoverageAndSeries()}
            disabled={coverageLoading || seriesLoading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-xs font-bold cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <RefreshCw size={13} className={coverageLoading || seriesLoading ? 'animate-spin' : ''} />
            Refresh Verified Data
          </button>
        </div>
      </header>

      {/* Coverage Summary */}
      <StatisticalCoverageSummary
        coverage={coverage}
        loading={coverageLoading}
        error={coverageError}
        onRetry={() => loadCoverageAndSeries()}
      />

      {/* Series & Horizon Controls */}
      <section
        aria-label="Exact market series and horizon selection"
        className="bg-white border border-stone-200 rounded-2xl p-4 sm:p-5 shadow-sm space-y-4 min-w-0"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-stone-100 pb-3.5 min-w-0">
          <div className="min-w-0 flex-1">
            <h2 className="text-sm font-extrabold text-slate-900 flex items-center gap-1.5">
              <BarChart2 size={16} className="text-rose-600 shrink-0" />
              Exact Series &amp; Horizon Selection
            </h2>
            <p className="text-xs text-slate-600 mt-0.5 break-words">
              Choose an exact crop, verified market, variety, and grade. No fuzzy market substitution is performed.
            </p>
          </div>

          <label
            htmlFor="stat-eligible-only"
            className="inline-flex flex-wrap items-center gap-2 text-xs font-bold text-slate-700 cursor-pointer select-none min-w-0 max-w-full"
          >
            <input
              id="stat-eligible-only"
              name="eligible_only"
              type="checkbox"
              checked={eligibleOnly}
              onChange={(e) => setEligibleOnly(e.target.checked)}
              className="rounded border-stone-300 text-indigo-700 focus:ring-indigo-500 shrink-0"
            />
            <Filter size={13} className="text-slate-500 shrink-0" />
            <span>
              Show forecast-eligible series only ({allSeries.filter((s) => s.overall_eligible).length} of{' '}
              {allSeries.length})
            </span>
          </label>
        </div>

        {seriesError && allSeries.length === 0 ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <p className="text-xs font-bold text-rose-800">{seriesError}</p>
            <button
              type="button"
              onClick={() => loadCoverageAndSeries()}
              className="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-bold cursor-pointer self-start"
            >
              Retry Series Load
            </button>
          </div>
        ) : visibleSeries.length === 0 && !seriesLoading ? (
          <div className="rounded-xl border border-stone-200 bg-stone-50 p-4 text-xs text-slate-700">
            No verified series match the current filter. Uncheck &ldquo;Show forecast-eligible series only&rdquo; to
            inspect all observed series.
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 min-w-0">
              {/* Crop Selector */}
              <div className="space-y-1.5 min-w-0">
                <label htmlFor="stat-crop-select" className="block text-xs font-bold text-slate-700">
                  Canonical Crop
                </label>
                <select
                  id="stat-crop-select"
                  name="canonical_crop"
                  value={selectedCropId}
                  onChange={(e) => handleCropChange(e.target.value)}
                  disabled={seriesLoading}
                  className="w-full min-w-0 max-w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">Select a crop...</option>
                  {cropOptions.map((c) => (
                    <option key={c.cropId} value={c.cropId}>
                      {c.cropName} ({c.cropId})
                    </option>
                  ))}
                </select>
              </div>

              {/* Market Selector */}
              <div className="space-y-1.5 min-w-0">
                <label htmlFor="stat-market-select" className="block text-xs font-bold text-slate-700">
                  Verified Market (APMC)
                </label>
                <select
                  id="stat-market-select"
                  name="verified_market"
                  value={selectedMarketId}
                  onChange={(e) => handleMarketChange(e.target.value)}
                  disabled={!selectedCropId || seriesLoading}
                  className="w-full min-w-0 max-w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-stone-100"
                >
                  <option value="">Select a market...</option>
                  {marketOptions.map((m) => (
                    <option key={m.marketId} value={m.marketId}>
                      {m.marketName}
                      {m.state ? ` — ${m.state}` : ''}
                    </option>
                  ))}
                </select>
              </div>

              {/* Variety / Grade Exact Selector */}
              <div className="space-y-1.5 min-w-0">
                <label htmlFor="stat-subseries-select" className="block text-xs font-bold text-slate-700">
                  Exact Variety &amp; Grade Series
                </label>
                <select
                  id="stat-subseries-select"
                  name="variety_grade"
                  value={
                    selectedVariety !== null && selectedGrade !== null
                      ? `${selectedVariety}|||${selectedGrade}`
                      : ''
                  }
                  onChange={(e) => {
                    if (!e.target.value) {
                      setSelectedVariety(null);
                      setSelectedGrade(null);
                      return;
                    }
                    const [v, g] = e.target.value.split('|||');
                    setSelectedVariety(v);
                    setSelectedGrade(g);
                  }}
                  disabled={!selectedMarketId || subSeriesOptions.length === 0}
                  className="w-full min-w-0 max-w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-stone-100"
                >
                  <option value="">
                    {subSeriesOptions.length > 1
                      ? `Select explicitly (${subSeriesOptions.length} series exist)...`
                      : 'Select variety & grade...'}
                  </option>
                  {subSeriesOptions.map((s) => (
                    <option key={s.series_id} value={`${s.variety}|||${s.grade}`}>
                      {s.variety || 'Standard'} / {s.grade || 'Standard'} ({s.valid_observation_count} obs &bull;{' '}
                      {s.horizon_statuses['h=1'] || 'UNKNOWN'})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Explicit Ambiguity Disambiguation Panel */}
            {needsDisambiguation && (
              <div
                role="alert"
                className="rounded-xl border border-amber-300 bg-amber-50/80 p-4 space-y-2.5"
              >
                <div className="flex items-start gap-2">
                  <AlertTriangle size={16} className="text-amber-700 shrink-0 mt-0.5" />
                  <div className="text-xs text-amber-950 space-y-1">
                    <p className="font-extrabold">
                      Multiple variety and grade series exist for this crop and market.
                    </p>
                    <p>
                      To avoid mixing incompatible varieties or grades, select one exact sub-series below:
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 min-w-0">
                  {subSeriesOptions.map((s) => {
                    const h1Status = s.horizon_statuses['h=1'] || 'INSUFFICIENT_DATA';
                    const meta = ELIGIBILITY_STATUS_META[h1Status];
                    return (
                      <button
                        key={s.series_id}
                        type="button"
                        onClick={() => handleSelectSubSeries(s)}
                        className="inline-flex flex-wrap items-center gap-2 max-w-full text-left px-3 py-2 rounded-xl bg-white hover:bg-stone-50 border border-amber-300 text-xs font-bold text-slate-900 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                      >
                        <span className="break-words">
                          {s.variety || 'Standard'} / {s.grade || 'Standard'} ({s.valid_observation_count} obs)
                        </span>
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] shrink-0 ${meta.badgeClass}`}>
                          {h1Status}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Selected Series Banner + Horizon Switcher */}
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pt-2 border-t border-stone-100 min-w-0">
              <div className="text-xs text-slate-700 min-w-0 flex-1">
                {exactSelectedSeries ? (
                  <div className="space-y-0.5 min-w-0">
                    <p className="break-words">
                      Selected exact series:{' '}
                      <strong className="text-slate-900">
                        {exactSelectedSeries.crop_name} &bull; {exactSelectedSeries.market_name} (
                        {exactSelectedSeries.variety || 'Standard'} / {exactSelectedSeries.grade || 'Standard'})
                      </strong>
                    </p>
                    <p className="text-[11px] text-slate-500 break-words">
                      ID: <code className="font-mono break-all">{exactSelectedSeries.series_id}</code> &bull;{' '}
                      {exactSelectedSeries.valid_observation_count} verified observations (
                      {exactSelectedSeries.first_observation_date} to {exactSelectedSeries.last_observation_date})
                    </p>
                  </div>
                ) : (
                  <span className="text-slate-500">
                    {selectedCropId && selectedMarketId
                      ? 'Choose an exact variety and grade above to compute forecasts.'
                      : 'Select a crop and verified market above.'}
                  </span>
                )}
              </div>

              {/* Horizon Switcher */}
              <div className="space-y-1 min-w-0 max-w-full">
                <div className="flex flex-wrap items-center gap-2 min-w-0" role="group" aria-label="Forecast horizon steps">
                  <span className="text-xs font-bold text-slate-700 mr-1">Horizon:</span>
                  {SUPPORTED_STATISTICAL_HORIZONS.map((h) => {
                    const active = selectedHorizon === h;
                    return (
                      <button
                        key={h}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedHorizon(h)}
                        className={`px-3.5 py-2 rounded-xl text-xs font-extrabold border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                          active
                            ? 'bg-indigo-700 text-white border-indigo-700 shadow-sm'
                            : 'bg-white text-slate-700 border-stone-300 hover:bg-stone-50'
                        }`}
                      >
                        h={h} observation {h === 1 ? 'step' : 'steps'}
                      </button>
                    );
                  })}
                </div>
                <p className="text-[11px] text-slate-500">
                  Observation steps represent the next 1, 3, or 7 verified market records — not fixed calendar days.
                </p>
              </div>
            </div>
          </>
        )}
      </section>

      {/* Backend API Error Banner */}
      {forecastError && (
        <section
          role="alert"
          className="bg-white border border-rose-300 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="space-y-1">
            <p className="text-xs font-extrabold text-rose-800 uppercase tracking-wider">
              Forecast Request Error {forecastError.status ? `(HTTP ${forecastError.status})` : `(${forecastError.code})`}
            </p>
            <p className="text-sm font-semibold text-slate-900">{forecastError.detail}</p>
          </div>
          {exactSelectedSeries && (
            <button
              type="button"
              onClick={() => loadForecastAndHistory(exactSelectedSeries)}
              className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer self-start sm:self-auto"
            >
              Retry Forecast
            </button>
          )}
        </section>
      )}

      {/* Result Card & Historical Chart */}
      {exactSelectedSeries && !forecastError && (
        <>
          <StatisticalForecastResultCard
            forecast={activeHorizonForecast}
            loading={forecastLoading}
            hasEligibleAlternatives={hasEligibleAlternatives}
            onSelectEligibleExample={handleJumpToEligibleExample}
          />

          <StatisticalHistoryChart
            observations={observations}
            observationMeta={obsMeta}
            forecast={activeHorizonForecast}
            loading={obsLoading}
            error={obsError}
            onRetry={() => loadForecastAndHistory(exactSelectedSeries)}
          />
        </>
      )}

      {/* Method Transparency */}
      <StatisticalMethodTransparencyPanel />
    </div>
  );
};

export default StatisticalForecastPage;
