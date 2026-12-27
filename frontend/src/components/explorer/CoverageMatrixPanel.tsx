import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Loader2,
  XCircle,
} from 'lucide-react';
import {
  fetchGeoCoverageStages,
  fetchGeoHierarchy,
  fetchGeoMarkets,
  fetchGeoQualityIssues,
  fetchMarketCoverageDashboard,
  fetchUniversalCropCoverage,
  fetchVerifiedObservations,
} from '../../api/geoService';
import type {
  CountryCoverageStageItem,
  MarketCoverageDashboardResponse,
  MarketQualityIssueItem,
} from '../../types/geoExplorer';
import { getStageMeta } from '../../utils/explorerHelpers';
import VerifiedGeoAnalyticsSection from './VerifiedGeoAnalyticsSection';

interface CoverageMatrixPanelProps {
  selectedCountryIso2?: string;
  onSelectCountryIso2: (iso2: string) => void;
}

export const CoverageMatrixPanel: React.FC<CoverageMatrixPanelProps> = ({
  selectedCountryIso2 = 'IN',
  onSelectCountryIso2,
}) => {
  const [hierarchy, setHierarchy] = useState<any>(null);
  const [cropSummary, setCropSummary] = useState<any>(null);
  const [mappedCoordsTotal, setMappedCoordsTotal] = useState<number | null>(null);
  const [unmappedCoordsTotal, setUnmappedCoordsTotal] = useState<number | null>(null);
  const [globalLoading, setGlobalLoading] = useState(true);

  const [countryWithCoords, setCountryWithCoords] = useState<number | null>(null);
  const [countryWithoutCoords, setCountryWithoutCoords] = useState<number | null>(null);
  const [countryObservedCount, setCountryObservedCount] = useState<number | null>(null);
  const [countryLoading, setCountryLoading] = useState(true);

  const [stageFilter, setStageFilter] = useState('');
  const [stagesData, setStagesData] = useState<CountryCoverageStageItem[]>([]);
  const [stagesTotal, setStagesTotal] = useState(0);
  const [stageDist, setStageDist] = useState<Record<string, number>>({});
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);

  const [marketCoverage, setMarketCoverage] = useState<MarketCoverageDashboardResponse | null>(null);
  const [qualityIssues, setQualityIssues] = useState<MarketQualityIssueItem[]>([]);
  const [qualityTotal, setQualityTotal] = useState(0);
  const [qualityCounts, setQualityCounts] = useState<Record<string, number>>({});
  const [qualityTypeFilter, setQualityTypeFilter] = useState('');
  const [qualitySearch, setQualitySearch] = useState('');
  const [qualityOffset, setQualityOffset] = useState(0);
  const [loadingQuality, setLoadingQuality] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setGlobalLoading(true);
    Promise.allSettled([
      fetchGeoHierarchy(controller.signal),
      fetchUniversalCropCoverage(controller.signal),
      fetchGeoMarkets({ has_coordinates: 'true', limit: 1 }, controller.signal),
      fetchGeoMarkets({ has_coordinates: 'false', limit: 1 }, controller.signal),
    ])
      .then(([hierRes, univRes, mWithRes, mWithoutRes]) => {
        if (controller.signal.aborted) return;
        if (hierRes.status === 'fulfilled') setHierarchy(hierRes.value);
        if (univRes.status === 'fulfilled') setCropSummary(univRes.value?.summary || null);
        if (mWithRes.status === 'fulfilled') setMappedCoordsTotal(mWithRes.value?.total ?? 0);
        if (mWithoutRes.status === 'fulfilled') setUnmappedCoordsTotal(mWithoutRes.value?.total ?? 0);
      })
      .finally(() => {
        if (!controller.signal.aborted) setGlobalLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const iso = (selectedCountryIso2 || 'IN').toUpperCase();
    const controller = new AbortController();
    setCountryLoading(true);
    Promise.allSettled([
      fetchGeoMarkets({ country_iso2: iso, has_coordinates: 'true', limit: 1 }, controller.signal),
      fetchGeoMarkets({ country_iso2: iso, has_coordinates: 'false', limit: 1 }, controller.signal),
      iso === 'IN'
        ? fetchVerifiedObservations({ limit: 1 }, controller.signal)
        : Promise.resolve({ total: 0 }),
    ])
      .then(([cWithRes, cWithoutRes, obsRes]) => {
        if (controller.signal.aborted) return;
        if (cWithRes.status === 'fulfilled') setCountryWithCoords(cWithRes.value?.total ?? 0);
        if (cWithoutRes.status === 'fulfilled') setCountryWithoutCoords(cWithoutRes.value?.total ?? 0);
        if (obsRes.status === 'fulfilled') setCountryObservedCount((obsRes.value as any)?.total ?? 0);
      })
      .finally(() => {
        if (!controller.signal.aborted) setCountryLoading(false);
      });
    return () => controller.abort();
  }, [selectedCountryIso2]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    fetchGeoCoverageStages(
      { highest_stage: stageFilter || undefined, limit: 35, offset },
      controller.signal
    )
      .then((res) => {
        setStagesData(res.items || []);
        setStagesTotal(res.total || 0);
        setStageDist(res.stage_distribution || {});
      })
      .catch(() => {})
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [stageFilter, offset]);

  useEffect(() => {
    if (!fetchMarketCoverageDashboard) return;
    const controller = new AbortController();
    fetchMarketCoverageDashboard(controller.signal)
      .then((res) => setMarketCoverage(res))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!fetchGeoQualityIssues) return;
    const controller = new AbortController();
    setLoadingQuality(true);
    fetchGeoQualityIssues(
      {
        issue_type: qualityTypeFilter || undefined,
        search: qualitySearch.trim() || undefined,
        limit: 20,
        offset: qualityOffset,
      },
      controller.signal
    )
      .then((res) => {
        setQualityIssues(res.items || []);
        setQualityTotal(res.total || 0);
        setQualityCounts(res.counts_by_type || {});
      })
      .catch(() => {})
      .finally(() => setLoadingQuality(false));
    return () => controller.abort();
  }, [qualityTypeFilter, qualitySearch, qualityOffset]);

  const validatedCountryCount =
    (stageDist.GEOMETRY_VALIDATED || 0) + (stageDist.SPATIALLY_LINKED || 0);

  const totalGlobalMarkets =
    mappedCoordsTotal !== null && unmappedCoordsTotal !== null
      ? mappedCoordsTotal + unmappedCoordsTotal
      : null;

  const totalCountryMarkets =
    countryWithCoords !== null && countryWithoutCoords !== null
      ? countryWithCoords + countryWithoutCoords
      : null;

  const activeIsoUpper = (selectedCountryIso2 || 'IN').toUpperCase();

  const kpis = [
    {
      label: 'Global Countries & Territories',
      value: hierarchy?.world_countries_count ?? 252,
      sub: `${validatedCountryCount} validated polygons • ${stageDist.SPATIALLY_LINKED || 0} spatially linked`,
      accent: 'border-amber-300 bg-amber-50/70 text-amber-900',
    },
    {
      label: 'Global Boundary Polygons',
      value: hierarchy?.validated_boundary_polygons?.total ?? 5714,
      sub: `ADM0 + ADM1 + IND-ADM2 (metadata only excluded)`,
      accent: 'border-violet-300 bg-violet-50/70 text-violet-900',
    },
    {
      label: 'Global Markets Registered',
      value: totalGlobalMarkets !== null ? totalGlobalMarkets : globalLoading ? '...' : 'N/A',
      sub:
        totalGlobalMarkets !== null
          ? `${mappedCoordsTotal} verified coords • ${unmappedCoordsTotal?.toLocaleString()} without coords`
          : globalLoading
          ? 'Loading global market totals...'
          : 'Market summary unavailable',
      accent: 'border-rose-300 bg-rose-50/70 text-rose-900',
    },
    {
      label: 'Global Canonical Crops & Observations',
      value: cropSummary?.total_registered_crops ?? 198,
      sub: cropSummary
        ? `${cropSummary.crops_with_observed_data ?? 0} observed • ${cropSummary.needs_review_count ?? 0} unresolved`
        : globalLoading
        ? 'Loading crop matrix...'
        : 'Crop summary unavailable',
      accent: 'border-yellow-400 bg-yellow-50/70 text-yellow-950',
    },
  ];

  return (
    <div className="space-y-5">
      {/* Honest Data Boundary Disclaimer */}
      <div className="p-4 rounded-2xl bg-amber-50 border border-amber-300 text-xs text-amber-950 flex items-start gap-3">
        <AlertTriangle size={18} className="text-amber-700 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-bold">Geographic Geometry Availability ≠ Agricultural Price Coverage</p>
          <p>
            Importing an <code>ADM0</code> or <code>ADM1</code> polygon confirms only that verified geometric outlines are loaded for that territory. Currently, verified live &amp; historical price observations (<code>market_observations</code>) cover Indian AGMARKNET mandis only; international hubs carry seeded demo coordinates with{' '}
            <code>NO_SOURCE_DATA_FOUND</code> for real price quotes.
          </p>
        </div>
      </div>

      {/* Selected Country Reconciliation Strip */}
      <div className="p-4 rounded-2xl bg-white border border-stone-200 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
        <div>
          <p className="font-extrabold text-slate-900 uppercase tracking-wider text-[11px]">
            Active Country Filter ({activeIsoUpper}) Market &amp; Price Coverage
          </p>
          <p className="text-slate-600 mt-0.5">
            {countryLoading
              ? `Loading authoritative registry counts for ${activeIsoUpper}...`
              : totalCountryMarkets !== null
              ? `${totalCountryMarkets.toLocaleString()} registered market${totalCountryMarkets === 1 ? '' : 's'} in ${activeIsoUpper} (${countryWithCoords} verified coords • ${countryWithoutCoords?.toLocaleString()} without coords)`
              : `Market totals unavailable for ${activeIsoUpper}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <span className="px-2.5 py-1 rounded-full bg-rose-50 text-rose-800 border border-rose-200 font-bold">
            Markets ({activeIsoUpper}): {countryLoading ? '...' : totalCountryMarkets?.toLocaleString() ?? 'N/A'}
          </span>
          <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 font-bold">
            Verified Price Obs ({activeIsoUpper}):{' '}
            {countryLoading ? '...' : activeIsoUpper === 'IN' ? (countryObservedCount ?? 0).toLocaleString() : '0 (NO_SOURCE_DATA_FOUND)'}
          </span>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpis.map((k, idx) => (
          <div key={idx} className={`rounded-2xl border p-4 shadow-sm ${k.accent}`}>
            <p className="text-[11px] font-bold uppercase tracking-wider opacity-80">{k.label}</p>
            <p className="text-2xl font-extrabold mt-1">
              {typeof k.value === 'number' ? k.value.toLocaleString() : k.value}
            </p>
            <p className="text-[11px] mt-1 font-medium opacity-85">{k.sub}</p>
          </div>
        ))}
      </div>

      {/* P1.6 Verified Market Coordinate Coverage & Data Quality Audit */}
      {marketCoverage ? (
        <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2 pb-2 border-b border-stone-200">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                P1.6 Market Geospatial Verification &amp; Quality Audit
              </h3>
              <p className="text-[11px] text-slate-600">
                Distinguishes verified market-point coordinates from unverified district-centroid seed references and unlocated AGMARKNET mandis.
              </p>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-stone-100 text-slate-700 text-[11px] font-bold">
              Newly Verified: {marketCoverage.newly_verified_coordinates_count.toLocaleString()}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
            <div className="p-3 rounded-xl border border-stone-200 bg-stone-50">
              <p className="text-[10px] font-bold uppercase text-slate-600 dark:text-slate-300">Total Markets</p>
              <p className="text-lg font-extrabold text-slate-900 dark:text-slate-100">{marketCoverage.total_markets.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl border border-emerald-200 bg-emerald-50 dark:bg-emerald-950/40 dark:border-emerald-800">
              <p className="text-[10px] font-bold uppercase text-emerald-800 dark:text-emerald-300">Verified Points</p>
              <p className="text-lg font-extrabold text-emerald-900 dark:text-emerald-200">
                {marketCoverage.verified_point_count.toLocaleString()} ({marketCoverage.verified_point_pct}%)
              </p>
            </div>
            <div className="p-3 rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/40 dark:border-amber-800">
              <p className="text-[10px] font-bold uppercase text-amber-800 dark:text-amber-300">Centroid Refs Only</p>
              <p className="text-lg font-extrabold text-amber-900 dark:text-amber-200">
                {marketCoverage.unverified_centroid_count.toLocaleString()}
              </p>
            </div>
            <div className="p-3 rounded-xl border border-sky-200 bg-sky-50 dark:bg-sky-950/40 dark:border-sky-800">
              <p className="text-[10px] font-bold uppercase text-sky-800 dark:text-sky-300">Candidate Review</p>
              <p className="text-lg font-extrabold text-sky-900 dark:text-sky-200">{marketCoverage.candidate_count.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl border border-rose-200 bg-rose-50 dark:bg-rose-950/40 dark:border-rose-800">
              <p className="text-[10px] font-bold uppercase text-rose-800 dark:text-rose-300">Conflicted</p>
              <p className="text-lg font-extrabold text-rose-900 dark:text-rose-200">{marketCoverage.conflicted_count.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl border border-stone-200 bg-stone-50">
              <p className="text-[10px] font-bold uppercase text-slate-600 dark:text-slate-300">Unlocated</p>
              <p className="text-lg font-extrabold text-slate-900 dark:text-slate-100">{marketCoverage.unlocated_count.toLocaleString()}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-xl border border-stone-200 bg-stone-50 space-y-1">
              <p className="font-bold text-slate-900">India AGMARKNET Coverage</p>
              <p className="text-slate-700">
                {marketCoverage.india_agmarknet_coverage.total_markets.toLocaleString()} markets •{' '}
                {marketCoverage.india_agmarknet_coverage.verified_point_count} verified pts •{' '}
                {marketCoverage.india_agmarknet_coverage.unverified_centroid_count} centroid-only •{' '}
                {marketCoverage.india_agmarknet_coverage.unlocated_count.toLocaleString()} unlocated
              </p>
              <p className="text-[11px] text-slate-500">
                {marketCoverage.india_agmarknet_coverage.total_observations.toLocaleString()} obs (latest:{' '}
                {marketCoverage.india_agmarknet_coverage.latest_observation_date || 'N/A'}) •{' '}
                {marketCoverage.india_agmarknet_coverage.unmapped_agmarknet_queue_count.toLocaleString()} unmapped queue rows
              </p>
            </div>
            <div className="p-3 rounded-xl border border-stone-200 bg-stone-50 space-y-1">
              <p className="font-bold text-slate-900">Global Registry Coverage &amp; Freshness</p>
              <p className="text-slate-700">
                {marketCoverage.global_registry_coverage.total_seed_markets} non-India hubs (
                {marketCoverage.global_registry_coverage.countries.join(', ')})
              </p>
              <p className="text-[11px] text-slate-500">{marketCoverage.global_registry_coverage.note}</p>
            </div>
          </div>

          {/* Quality Issues Filter & Table */}
          <div className="space-y-2.5 pt-2 border-t border-stone-200">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider">
                Data-Quality &amp; Unresolved-Location Issues ({qualityTotal.toLocaleString()})
              </h4>
              <div className="flex flex-wrap gap-2">
                <input
                  id="quality-issue-search"
                  name="quality_issue_search"
                  type="text"
                  value={qualitySearch}
                  onChange={(e) => {
                    setQualitySearch(e.target.value);
                    setQualityOffset(0);
                  }}
                  placeholder="Search issue market or state..."
                  aria-label="Search data quality issues"
                  className="px-2.5 py-1 text-xs rounded-lg border border-stone-200 bg-stone-50"
                />
                <select
                  id="quality-issue-type"
                  name="quality_issue_type"
                  aria-label="Filter data quality issue type"
                  value={qualityTypeFilter}
                  onChange={(e) => {
                    setQualityTypeFilter(e.target.value);
                    setQualityOffset(0);
                  }}
                  className="px-2.5 py-1 text-xs rounded-lg border border-stone-200 bg-white font-semibold"
                >
                  <option value="">All Issue Types</option>
                  <option value="DUPLICATE_NORMALIZED_NAME">
                    Normalized Duplicates ({qualityCounts.DUPLICATE_NORMALIZED_NAME || 0})
                  </option>
                  <option value="STATE_ONLY_ADMIN_LINK">
                    State-Only LGD Links ({qualityCounts.STATE_ONLY_ADMIN_LINK || 0})
                  </option>
                  <option value="NON_CANONICAL_STATE_NAME">
                    Non-Canonical State Spelling ({qualityCounts.NON_CANONICAL_STATE_NAME || 0})
                  </option>
                  <option value="CENTROID_ONLY_COORDS">
                    Centroid-Only Refs ({qualityCounts.CENTROID_ONLY_COORDS || 0})
                  </option>
                  <option value="UNLOCATED_COORDS">
                    Unlocated Coordinates ({qualityCounts.UNLOCATED_COORDS || 0})
                  </option>
                  <option value="CANDIDATE_PENDING_REVIEW">
                    Candidate Review ({qualityCounts.CANDIDATE_PENDING_REVIEW || 0})
                  </option>
                  <option value="CONFLICTED_COORDS">
                    Conflicted Coords ({qualityCounts.CONFLICTED_COORDS || 0})
                  </option>
                </select>
              </div>
            </div>

            {loadingQuality ? (
              <div className="py-4 text-xs text-slate-500">Scanning market quality issues...</div>
            ) : (
              <div className="border border-stone-200 rounded-xl overflow-hidden">
                <div className="max-h-64 overflow-x-auto overflow-y-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead className="bg-stone-50 border-b border-stone-200 text-slate-700">
                      <tr>
                        <th className="px-2.5 py-1.5">Market</th>
                        <th className="px-2.5 py-1.5">Admin (District, State)</th>
                        <th className="px-2.5 py-1.5">Issue</th>
                        <th className="px-2.5 py-1.5">Detail</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {qualityIssues.map((qi, i) => (
                        <tr key={`${qi.market_id}-${qi.issue_type}-${i}`} className="hover:bg-stone-50">
                          <td className="px-2.5 py-1.5 font-semibold text-slate-900">{qi.market_name}</td>
                          <td className="px-2.5 py-1.5 text-slate-600">
                            {qi.admin_level_2}, {qi.admin_level_1}
                          </td>
                          <td className="px-2.5 py-1.5 font-mono text-[10px] text-amber-800">{qi.issue_type}</td>
                          <td className="px-2.5 py-1.5 text-slate-600">{qi.detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {qualityTotal > 20 ? (
                  <div className="px-3 py-1.5 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px]">
                    <span>
                      {qualityOffset + 1}–{Math.min(qualityOffset + qualityIssues.length, qualityTotal)} of{' '}
                      {qualityTotal.toLocaleString()}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={qualityOffset === 0}
                        onClick={() => setQualityOffset((p) => Math.max(0, p - 20))}
                        className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                      >
                        Prev
                      </button>
                      <button
                        type="button"
                        disabled={qualityOffset + 20 >= qualityTotal}
                        onClick={() => setQualityOffset((p) => p + 20)}
                        className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            )}
          </div>
        </div>
      ) : null}

      {/* P1.7 Data-Driven Recharts Visualizations & Audited Source Catalog */}
      <VerifiedGeoAnalyticsSection />

      {/* Stage Filter & 252-Country Table */}
      <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-stone-200">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <BarChart3 size={16} className="text-violet-700" />
              Country 8-Stage Coverage Matrix ({stagesTotal} entries)
            </h3>
            <p className="text-[11px] text-slate-600">
              Click any country row to navigate its geographic boundaries and administrative units
            </p>
          </div>

          <select
            id="coverage-stage-filter"
            name="coverage_stage"
            aria-label="Filter by coverage stage"
            value={stageFilter}
            onChange={(e) => {
              setStageFilter(e.target.value);
              setOffset(0);
            }}
            className="px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
          >
            <option value="">All Coverage Stages (252)</option>
            <option value="SPATIALLY_LINKED">SPATIALLY_LINKED ({stageDist.SPATIALLY_LINKED || 0})</option>
            <option value="GEOMETRY_VALIDATED">GEOMETRY_VALIDATED ({stageDist.GEOMETRY_VALIDATED || 0})</option>
            <option value="REGISTRY_ONLY">REGISTRY_ONLY ({stageDist.REGISTRY_ONLY || 0})</option>
          </select>
        </div>

        {loading ? (
          <div className="py-10 flex items-center justify-center text-xs text-slate-500 gap-2">
            <Loader2 size={15} className="animate-spin text-violet-700" />
            Loading country coverage stages...
          </div>
        ) : (
          <div className="border border-stone-200 rounded-xl overflow-hidden">
            <div className="max-h-[420px] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-stone-50 border-b border-stone-200 text-slate-700">
                  <tr>
                    <th className="px-3 py-2">Country / ISO2</th>
                    <th className="px-3 py-2">Highest Stage</th>
                    <th className="px-3 py-2">Polygons (ADM0/1/2)</th>
                    <th className="px-3 py-2">Admin / Settlements</th>
                    <th className="px-3 py-2">Spatial Links</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {stagesData.map((c) => {
                    const meta = getStageMeta(c.highest_stage);
                    return (
                      <tr
                        key={c.country_iso2}
                        onClick={() => onSelectCountryIso2(c.country_iso2)}
                        className="hover:bg-amber-50/70 cursor-pointer"
                      >
                        <td className="px-3 py-2">
                          <span className="font-bold text-slate-900">
                            {c.official_name} ({c.country_iso2})
                          </span>
                          <span className="block text-[10px] text-slate-500">
                            {c.sovereignty_class}
                          </span>
                        </td>
                        <td className="px-3 py-2">
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[10px] font-bold ${meta.toneClass}`}
                          >
                            {c.highest_stage === 'REGISTRY_ONLY' ? (
                              <XCircle size={11} />
                            ) : (
                              <CheckCircle2 size={11} />
                            )}
                            {c.highest_stage}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px]">
                          {c.adm0_polygons} / {c.adm1_polygons} / {c.adm2_polygons}
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px]">
                          {c.admin_units_count.toLocaleString()} units ({c.settlement_units_count.toLocaleString()} villages/wards)
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px]">
                          {c.spatial_links_count.toLocaleString()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="px-3 py-2 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px] text-slate-600">
              <span>
                Showing {offset + 1}–{Math.min(offset + stagesData.length, stagesTotal)} of {stagesTotal}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((p) => Math.max(0, p - 35))}
                  className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={offset + 35 >= stagesTotal}
                  onClick={() => setOffset((p) => p + 35)}
                  className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default CoverageMatrixPanel;

