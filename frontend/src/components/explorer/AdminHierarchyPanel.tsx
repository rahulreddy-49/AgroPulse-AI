import React, { useEffect, useState } from 'react';
import {
  ChevronRight,
  Globe,
  Info,
  Landmark,
  Loader2,
  MapPin,
  RotateCcw,
  Search,
} from 'lucide-react';
import {
  fetchAreaRelationships,
  fetchGeoAdminLevels,
  fetchGeoAdminUnits,
  fetchGeoBoundaries,
  fetchGeoCountries,
  fetchGeoCoverageStages,
  fetchGeoElectoral,
} from '../../api/geoService';
import type {
  AdminAreaItem,
  AdminLevelSummaryResponse,
  AreaRelationshipsResponse,
  CountryCoverageStageItem,
  ElectoralConstituencyItem,
  WorldCountryItem,
} from '../../types/geoExplorer';
import { buildCountryLevelTabs, getStageMeta } from '../../utils/explorerHelpers';

const SEEDED_STARTER_COUNTRIES = new Set(['US', 'BR', 'FR', 'AU', 'KE']);

export interface BreadcrumbNode {
  area_id: string | null;
  label: string;
  level_code: string;
  level_order: number;
}

interface AdminHierarchyPanelProps {
  selectedCountryIso2: string;
  totalMarketsForCountry?: number;
  onSelectCountry: (country: WorldCountryItem) => void;
  onFocusMapArea: (area: AdminAreaItem | null, centroid?: [number, number] | null, zoom?: number) => void;
}

export const AdminHierarchyPanel: React.FC<AdminHierarchyPanelProps> = ({
  selectedCountryIso2,
  totalMarketsForCountry,
  onSelectCountry,
  onFocusMapArea,
}) => {
  const [countrySearch, setCountrySearch] = useState('');
  const [countries, setCountries] = useState<WorldCountryItem[]>([]);
  const [activeCountry, setActiveCountry] = useState<WorldCountryItem | null>(null);
  const [loadingCountries, setLoadingCountries] = useState(false);

  const [subMode, setSubMode] = useState<'admin' | 'electoral'>('admin');
  const [levelSummary, setLevelSummary] = useState<AdminLevelSummaryResponse | null>(null);
  const [countryCoverageStage, setCountryCoverageStage] = useState<CountryCoverageStageItem | null>(null);
  const [selectedLevelCode, setSelectedLevelCode] = useState<string>('');
  const [breadcrumbs, setBreadcrumbs] = useState<BreadcrumbNode[]>([]);
  const [areaSearch, setAreaSearch] = useState('');
  const [boundaryOnly, setBoundaryOnly] = useState(false);
  const [pageOffset, setPageOffset] = useState(0);
  const pageLimit = 30;

  const [units, setUnits] = useState<AdminAreaItem[]>([]);
  const [unitsTotal, setUnitsTotal] = useState(0);
  const [loadingUnits, setLoadingUnits] = useState(false);
  const [unitsError, setUnitsError] = useState<string | null>(null);

  const [selectedAreaDetail, setSelectedAreaDetail] = useState<AdminAreaItem | null>(null);
  const [areaRelations, setAreaRelations] = useState<AreaRelationshipsResponse | null>(null);

  // Isolated Electoral State
  const [electoralType, setElectoralType] = useState<string>('');
  const [electoralState, setElectoralState] = useState<string>('');
  const [electoralItems, setElectoralItems] = useState<ElectoralConstituencyItem[]>([]);
  const [electoralTotal, setElectoralTotal] = useState(0);
  const [electoralOffset, setElectoralOffset] = useState(0);
  const [loadingElectoral, setLoadingElectoral] = useState(false);

  // Load all registered countries cleanly (252 ISO entries fit inside backend max limit=300)
  useEffect(() => {
    const controller = new AbortController();
    setLoadingCountries(true);
    fetchGeoCountries({ search: countrySearch.trim() || undefined, limit: 300, offset: 0 }, controller.signal)
      .then((res) => {
        setCountries(res.items || []);
        const match = (res.items || []).find((c) => c.country_iso2 === selectedCountryIso2);
        if (match) setActiveCountry(match);
      })
      .catch(() => {})
      .finally(() => setLoadingCountries(false));
    return () => controller.abort();
  }, [countrySearch]);

  // Fetch exact country match if filtered out or selected externally
  useEffect(() => {
    if (!selectedCountryIso2) return;
    const localMatch = countries.find((c) => c.country_iso2 === selectedCountryIso2);
    if (localMatch) {
      setActiveCountry(localMatch);
      return;
    }
    const controller = new AbortController();
    fetchGeoCountries({ search: selectedCountryIso2, limit: 10 }, controller.signal)
      .then((res) => {
        const exact = (res.items || []).find((c) => c.country_iso2 === selectedCountryIso2);
        if (exact) setActiveCountry(exact);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [selectedCountryIso2, countries]);

  // Reset all stale hierarchy & electoral state on country change, then load /geo/admin-levels first
  useEffect(() => {
    if (!selectedCountryIso2) return;
    const controller = new AbortController();
    setLevelSummary(null);
    setCountryCoverageStage(null);
    setSelectedLevelCode('');
    setBreadcrumbs([]);
    setSelectedAreaDetail(null);
    setAreaRelations(null);
    setUnits([]);
    setUnitsTotal(0);
    setUnitsError(null);
    setPageOffset(0);
    setAreaSearch('');
    setElectoralState('');
    setElectoralType('');
    setElectoralOffset(0);
    setElectoralItems([]);
    setElectoralTotal(0);

    Promise.all([
      fetchGeoAdminLevels(selectedCountryIso2, controller.signal),
      fetchGeoCoverageStages({ country_iso2: selectedCountryIso2, limit: 1 }, controller.signal).catch(
        () => null
      ),
    ])
      .then(([levelsRes, stageRes]) => {
        setLevelSummary(levelsRes);
        const ordered = buildCountryLevelTabs(levelsRes.available_admin_levels || []);
        setSelectedLevelCode(ordered.length > 0 ? ordered[0].level_code : '');
        if (stageRes?.items?.[0]) {
          setCountryCoverageStage(stageRes.items[0]);
        }
      })
      .catch((err: any) => {
        if (err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
          setLevelSummary(null);
        }
      });
    return () => controller.abort();
  }, [selectedCountryIso2]);

  const currentParentId = breadcrumbs.length > 0 ? breadcrumbs[breadcrumbs.length - 1].area_id : null;

  // Query backend admin units ONLY after levelSummary for selectedCountryIso2 is loaded
  useEffect(() => {
    if (subMode !== 'admin' || !selectedCountryIso2) return;
    if (!levelSummary || levelSummary.country_iso2.toUpperCase() !== selectedCountryIso2.toUpperCase()) {
      return;
    }
    if (levelSummary.available_admin_levels.length === 0 || !selectedLevelCode) {
      setUnits([]);
      setUnitsTotal(0);
      return;
    }
    const controller = new AbortController();
    setLoadingUnits(true);
    setUnitsError(null);
    fetchGeoAdminUnits(
      {
        country_iso2: selectedCountryIso2,
        level_code: currentParentId ? undefined : selectedLevelCode || undefined,
        parent_area_id: currentParentId || undefined,
        boundary_available: boundaryOnly ? 'true' : undefined,
        search: areaSearch.trim() || undefined,
        limit: pageLimit,
        offset: pageOffset,
      },
      controller.signal
    )
      .then((res) => {
        setUnits(res.items || []);
        setUnitsTotal(res.total || 0);
      })
      .catch((err: any) => {
        if (err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
          setUnitsError('Unable to fetch administrative units from backend.');
        }
      })
      .finally(() => setLoadingUnits(false));
    return () => controller.abort();
  }, [
    subMode,
    selectedCountryIso2,
    selectedLevelCode,
    currentParentId,
    boundaryOnly,
    areaSearch,
    pageOffset,
    levelSummary,
  ]);

  // Load isolated electoral constituencies separately
  useEffect(() => {
    if (subMode !== 'electoral' || !selectedCountryIso2) return;
    const controller = new AbortController();
    setLoadingElectoral(true);
    fetchGeoElectoral(
      {
        country_iso2: selectedCountryIso2,
        state_name: electoralState.trim() || undefined,
        constituency_type: electoralType || undefined,
        limit: 30,
        offset: electoralOffset,
      },
      controller.signal
    )
      .then((res) => {
        setElectoralItems(res.items || []);
        setElectoralTotal(res.total || 0);
      })
      .catch(() => {})
      .finally(() => setLoadingElectoral(false));
    return () => controller.abort();
  }, [subMode, selectedCountryIso2, electoralState, electoralType, electoralOffset]);

  const handleDrillIntoArea = async (area: AdminAreaItem) => {
    setSelectedAreaDetail(area);
    setPageOffset(0);
    setAreaSearch('');
    setBreadcrumbs((prev) => [
      ...prev.filter((b) => b.level_order < area.level_order),
      {
        area_id: area.area_id,
        label: area.official_name,
        level_code: area.level_code,
        level_order: area.level_order,
      },
    ]);

    try {
      const relRes = await fetchAreaRelationships(area.area_id);
      setAreaRelations(relRes);
    } catch {
      setAreaRelations(null);
    }

    if (area.centroid_lat != null && area.centroid_lng != null) {
      onFocusMapArea(area, [area.centroid_lat, area.centroid_lng], area.level_order <= 1 ? 6 : 8);
    } else {
      try {
        const bRes = await fetchGeoBoundaries({ area_id: area.area_id, limit: 1 });
        const b = bRes.items?.[0];
        if (b?.centroid_lat != null && b?.centroid_lng != null) {
          onFocusMapArea(area, [b.centroid_lat, b.centroid_lng], area.level_order <= 1 ? 6 : 8);
        } else {
          onFocusMapArea(area, null);
        }
      } catch {
        onFocusMapArea(area, null);
      }
    }
  };

  const orderedLevels = buildCountryLevelTabs(levelSummary?.available_admin_levels || []);
  const schemaDefMap = new Map(
    (levelSummary?.defined_schema_levels || []).map((d) => [d.level_code, d])
  );

  return (
    <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-3.5 sm:p-4 space-y-4 min-w-0">
      {/* Header + Country Quick Switch */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-stone-200 min-w-0">
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 break-words">
            <Globe size={16} className="text-amber-600 shrink-0" />
            Country &amp; Administrative Hierarchy Navigator
          </h3>
          <p className="text-[11px] text-slate-600 break-words">
            Schema adapts dynamically to the selected country ({selectedCountryIso2}); electoral layer strictly separated
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          <button
            type="button"
            onClick={() => setSubMode('admin')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              subMode === 'admin'
                ? 'bg-amber-600 text-white'
                : 'bg-stone-100 text-slate-700 hover:bg-stone-200'
            }`}
          >
            Administrative
          </button>
          <button
            type="button"
            onClick={() => setSubMode('electoral')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 cursor-pointer ${
              subMode === 'electoral'
                ? 'bg-rose-700 text-white'
                : 'bg-stone-100 text-slate-700 hover:bg-stone-200'
            }`}
          >
            <Landmark size={13} />
            Electoral (Isolated)
          </button>
        </div>
      </div>

      {/* Country Search & Selector */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
        <div className="relative min-w-0">
          <Search size={14} className="absolute left-3 top-2.5 text-slate-400" />
          <input
            id="explorer-country-search"
            name="country_search"
            type="text"
            value={countrySearch}
            onChange={(e) => setCountrySearch(e.target.value)}
            placeholder="Search 252 countries or ISO2 (IN, US, BR...)"
            aria-label="Search country registry"
            className="w-full min-w-0 pl-8 pr-3 py-2 text-xs rounded-xl border border-stone-200 bg-stone-50 focus:bg-white focus:border-amber-500 outline-none text-slate-900"
          />
        </div>

        <select
          id="explorer-country-select"
          name="country_iso2"
          aria-label="Select country"
          value={selectedCountryIso2}
          onChange={(e) => {
            const found = countries.find((c) => c.country_iso2 === e.target.value);
            if (found) onSelectCountry(found);
          }}
          className="w-full min-w-0 max-w-full px-3 py-2 text-xs font-semibold rounded-xl border border-stone-200 bg-white text-slate-900 cursor-pointer"
        >
          {activeCountry && !countries.some((c) => c.country_iso2 === activeCountry.country_iso2) && (
            <option value={activeCountry.country_iso2}>
              {activeCountry.official_name} ({activeCountry.country_iso2})
            </option>
          )}
          {countries.map((c) => (
            <option key={c.country_iso2} value={c.country_iso2}>
              {c.official_name} ({c.country_iso2}) — {c.sovereignty_class}
            </option>
          ))}
        </select>

        <div className="sm:col-span-2 flex flex-wrap items-center gap-1.5 min-w-0 px-3 py-1.5 rounded-xl bg-stone-50 border border-stone-200 text-[11px] text-slate-700">
          {loadingCountries ? (
            <Loader2 size={12} className="animate-spin text-amber-600" />
          ) : activeCountry ? (
            <>
              <span className="font-bold text-slate-900">{activeCountry.common_name}</span>
              <span>• {activeCountry.continent || 'Territory'}</span>
              {activeCountry.parent_country_iso2 && (
                <span className="text-violet-700 font-semibold">
                  Parent: {activeCountry.parent_country_iso2}
                </span>
              )}
              {activeCountry.currency_code && <span>• {activeCountry.currency_code}</span>}
            </>
          ) : null}
        </div>
      </div>

      {/* ADMINISTRATIVE HIERARCHY VIEW */}
      {subMode === 'admin' ? (
        <>
          {/* Honest Country Coverage Tier Banner */}
          {selectedCountryIso2 === 'IN' ? (
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-950 flex flex-wrap items-start gap-2 min-w-0">
              <Info size={14} className="text-amber-700 shrink-0 mt-0.5" />
              <div className="min-w-0 flex-1 [overflow-wrap:anywhere]">
                <strong>India LGD Snapshot (08Dec2026):</strong> All 36 States/UTs, 790 Districts, 7,112 Subdistricts, 7,391 Blocks, 5,050 ULBs, and 97,740 Wards are imported. Deep Village &amp; Gram Panchayat hierarchies cover <strong>17 States/UTs</strong> (including Telangana, AP, Punjab, Haryana, Kerala &amp; NE states); larger northern/central states keep village CSVs unimported to protect browser/DB speed. Verified AGMARKNET wholesale market coverage: <strong>{(totalMarketsForCountry ?? 2327).toLocaleString()}</strong> registered markets.
              </div>
            </div>
          ) : SEEDED_STARTER_COUNTRIES.has(selectedCountryIso2) ? (
            <div className="p-3 rounded-xl bg-sky-50 border border-sky-200 text-[11px] text-sky-950 flex flex-wrap items-start gap-2 min-w-0">
              <Info size={14} className="text-sky-700 shrink-0 mt-0.5" />
              <div className="min-w-0 flex-1 [overflow-wrap:anywhere]">
                <strong>Starter Market Hub Coverage ({selectedCountryIso2}):</strong>{' '}
                {activeCountry?.official_name || selectedCountryIso2} includes starter ADM1 administrative regions and{' '}
                <strong>{(totalMarketsForCountry ?? 0).toLocaleString()}</strong> seeded agricultural market hubs with verified coordinates. Live local mandi price feeds are currently available only for India (AGMARKNET); boundary polygons alone do not indicate market-price coverage.
              </div>
            </div>
          ) : (
            <div className="p-3 rounded-xl bg-stone-50 border border-stone-200 text-[11px] text-slate-800 flex flex-wrap items-start gap-2">
              <Info size={14} className="text-slate-600 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <strong>Coverage Status ({selectedCountryIso2}):</strong>
                  <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${getStageMeta(countryCoverageStage?.highest_stage || 'REGISTRY_ONLY').toneClass}`}>
                    {countryCoverageStage?.highest_stage || 'REGISTRY_ONLY'}
                  </span>
                  {levelSummary?.boundary_polygon_counts &&
                    Object.keys(levelSummary.boundary_polygon_counts).length > 0 && (
                      <span className="text-[10px] text-slate-600">
                        • Boundaries:{' '}
                        {Object.entries(levelSummary.boundary_polygon_counts)
                          .map(([lvl, cnt]) => `${lvl}: ${cnt}`)
                          .join(', ')}
                      </span>
                    )}
                </div>
                <p className="text-slate-600">
                  Detailed subnational administrative hierarchies and agricultural market price feeds are not yet available for{' '}
                  <strong>{activeCountry?.official_name || selectedCountryIso2}</strong>. Cartographic ADM0/ADM1 boundaries represent geographic borders only, not market coverage.
                </p>
              </div>
            </div>
          )}

          {/* Available Country-Specific Levels */}
          {orderedLevels.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              {orderedLevels.map((lvl) => {
                const def = schemaDefMap.get(lvl.level_code);
                const isActive = !currentParentId && selectedLevelCode === lvl.level_code;
                return (
                  <button
                    key={`${lvl.level_order}_${lvl.level_code}`}
                    type="button"
                    onClick={() => {
                      setBreadcrumbs([]);
                      setSelectedAreaDetail(null);
                      setPageOffset(0);
                      setSelectedLevelCode(lvl.level_code);
                    }}
                    className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer ${
                      isActive
                        ? 'bg-violet-700 text-white border-violet-700'
                        : 'bg-white text-slate-700 border-stone-200 hover:bg-violet-50'
                    }`}
                  >
                    L{lvl.level_order}: {def?.level_label || lvl.level_code}{' '}
                    <span className="opacity-75">({lvl.unit_count.toLocaleString()})</span>
                  </button>
                );
              })}
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-stone-50 border border-stone-200 text-xs text-slate-700 space-y-1">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <span className={`px-2 py-0.5 rounded border text-[10px] ${getStageMeta('REGISTRY_ONLY').toneClass}`}>
                  NO SUBNATIONAL ADMIN UNITS IMPORTED
                </span>
              </div>
              <p>
                No local administrative unit rows are currently stored in SQLite for{' '}
                <strong>{activeCountry?.official_name || selectedCountryIso2}</strong>. AgroPulse-AI never forces India&apos;s hierarchy onto countries without verified administrative datasets. Check the map for Natural Earth ADM0/ADM1 boundaries if available.
              </p>
            </div>
          )}

          {/* Breadcrumb Bar */}
          {orderedLevels.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2 bg-stone-50 px-3 py-2 rounded-xl border border-stone-200">
              <div className="flex flex-wrap items-center gap-1 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setBreadcrumbs([]);
                    setSelectedAreaDetail(null);
                    setAreaRelations(null);
                    setPageOffset(0);
                    onFocusMapArea(null, null);
                  }}
                  className="font-bold text-amber-700 hover:underline cursor-pointer"
                >
                  {activeCountry?.common_name || selectedCountryIso2}
                </button>
                {breadcrumbs.map((b, idx) => (
                  <React.Fragment key={b.area_id || idx}>
                    <ChevronRight size={13} className="text-slate-400" />
                    <button
                      type="button"
                      onClick={() => {
                        setBreadcrumbs((prev) => prev.slice(0, idx + 1));
                        setPageOffset(0);
                      }}
                      className="font-semibold text-slate-800 hover:text-amber-700 cursor-pointer"
                    >
                      {b.label} <span className="text-[10px] text-slate-500">({b.level_code})</span>
                    </button>
                  </React.Fragment>
                ))}
              </div>

              {breadcrumbs.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setBreadcrumbs((prev) => prev.slice(0, -1));
                    setPageOffset(0);
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-stone-200 text-[11px] font-semibold text-slate-700 hover:bg-stone-100 cursor-pointer"
                >
                  <RotateCcw size={11} /> Up One Level
                </button>
              )}
            </div>
          )}

          {/* Filter Row */}
          {orderedLevels.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 min-w-0">
              <div className="relative flex-1 basis-full sm:basis-[200px] min-w-0">
                <Search size={13} className="absolute left-3 top-2.5 text-slate-400" />
                <input
                  id="explorer-area-search"
                  name="area_search"
                  type="text"
                  value={areaSearch}
                  onChange={(e) => {
                    setAreaSearch(e.target.value);
                    setPageOffset(0);
                  }}
                  placeholder="Filter units by name or local LGD code..."
                  aria-label="Filter administrative units"
                  className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white text-slate-900 outline-none focus:border-violet-500"
                />
              </div>

              <label
                htmlFor="explorer-boundary-only"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 px-3 py-1.5 rounded-xl border border-stone-200 bg-stone-50 cursor-pointer"
              >
                <input
                  id="explorer-boundary-only"
                  name="has_validated_polygon"
                  type="checkbox"
                  checked={boundaryOnly}
                  onChange={(e) => {
                    setBoundaryOnly(e.target.checked);
                    setPageOffset(0);
                  }}
                />
                Has Validated Polygon
              </label>
            </div>
          )}

          {/* Units Table */}
          {unitsError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
              {unitsError}
            </div>
          )}

          {loadingUnits ? (
            <div className="py-8 flex items-center justify-center text-xs text-slate-500 gap-2">
              <Loader2 size={15} className="animate-spin text-amber-600" />
              Loading administrative records...
            </div>
          ) : units.length > 0 ? (
            <div className="border border-stone-200 rounded-xl overflow-hidden">
              <div className="max-h-72 overflow-y-auto divide-y divide-stone-100">
                {units.map((u) => (
                  <button
                    key={u.area_id}
                    type="button"
                    onClick={() => handleDrillIntoArea(u)}
                    className="w-full text-left px-3.5 py-2.5 hover:bg-amber-50/60 transition-colors flex items-center justify-between gap-3 cursor-pointer"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2 min-w-0">
                        <span className="font-semibold text-xs text-slate-900 truncate max-w-full">
                          {u.official_name}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-stone-100 text-slate-600 text-[10px] font-medium">
                          {u.level_code}
                        </span>
                        {u.local_code && (
                          <span className="text-[10px] font-mono text-violet-700">
                            #{u.local_code}
                          </span>
                        )}
                      </div>
                      <p className="text-[10px] text-slate-500 mt-0.5 truncate">
                        Source: {u.source_id} • {u.verification_status}
                        {u.geometry_ref_id ? ' • Polygon Linked' : ''}
                      </p>
                    </div>
                    <ChevronRight size={14} className="text-slate-400 shrink-0" />
                  </button>
                ))}
              </div>

              <div className="px-3.5 py-2 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px] text-slate-600">
                <span>
                  Showing {pageOffset + 1}–{Math.min(pageOffset + units.length, unitsTotal)} of{' '}
                  {unitsTotal.toLocaleString()}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={pageOffset === 0}
                    onClick={() => setPageOffset((p) => Math.max(0, p - pageLimit))}
                    className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={pageOffset + pageLimit >= unitsTotal}
                    onClick={() => setPageOffset((p) => p + pageLimit)}
                    className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          ) : orderedLevels.length > 0 ? (
            <div className="p-4 rounded-xl bg-stone-50 border border-stone-200 text-xs text-slate-600 flex items-center gap-2">
              <MapPin size={14} className="text-amber-600" />
              <span>
                No child units match this filter under {currentParentId || selectedCountryIso2}. Try clearing filters or moving up one level.
              </span>
            </div>
          ) : null}

          {/* Selected Unit + Cross-Hierarchy Links */}
          {selectedAreaDetail && (
            <div className="p-3 rounded-xl bg-violet-50/60 border border-violet-200 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-slate-900">
                  Selected: {selectedAreaDetail.official_name} ({selectedAreaDetail.area_id})
                </span>
                <span className="px-2 py-0.5 rounded bg-violet-100 text-violet-900 font-semibold text-[10px]">
                  {selectedAreaDetail.local_body_type || selectedAreaDetail.level_code}
                </span>
              </div>
              {areaRelations &&
                (areaRelations.parent_relationships.length > 0 ||
                  areaRelations.child_relationships.length > 0) && (
                  <div className="text-[11px] text-slate-700 space-y-1 pt-1 border-t border-violet-200/70">
                    {areaRelations.parent_relationships.length > 0 && (
                      <p>
                        <strong>Secondary / GP Parents:</strong>{' '}
                        {areaRelations.parent_relationships
                          .map((r) => `${r.parent_name} (${r.relationship_type})`)
                          .join(', ')}
                      </p>
                    )}
                    {areaRelations.child_relationships.length > 0 && (
                      <p>
                        <strong>Linked Villages / Units:</strong>{' '}
                        {areaRelations.child_relationships
                          .slice(0, 8)
                          .map((r) => r.child_name)
                          .join(', ')}
                        {areaRelations.child_relationships.length > 8
                          ? ` (+${areaRelations.child_relationships.length - 8} more)`
                          : ''}
                      </p>
                    )}
                  </div>
                )}
            </div>
          )}
        </>
      ) : (
        /* ISOLATED ELECTORAL CONSTITUENCY VIEW */
        <div className="space-y-3">
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[11px] text-rose-900">
            <strong>Strict Layer Isolation:</strong> Electoral constituencies (Parliamentary &amp; Assembly) are stored separately from administrative hierarchy tables (`electoral_constituencies`) and never conflated with districts or mandis.
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 min-w-0">
            <input
              id="electoral-state-filter"
              name="electoral_state"
              aria-label="Filter constituencies by state or region name"
              type="text"
              value={electoralState}
              onChange={(e) => {
                setElectoralState(e.target.value);
                setElectoralOffset(0);
              }}
              placeholder="Filter by state / region name..."
              className="w-full min-w-0 px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white outline-none"
            />
            <select
              id="electoral-type-filter"
              name="electoral_type"
              aria-label="Filter by constituency type"
              value={electoralType}
              onChange={(e) => {
                setElectoralType(e.target.value);
                setElectoralOffset(0);
              }}
              className="w-full min-w-0 max-w-full px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
            >
              <option value="">All Constituency Types</option>
              <option value="parliamentary">Parliamentary</option>
              <option value="assembly">Assembly</option>
            </select>
          </div>

          {loadingElectoral ? (
            <div className="py-6 text-center text-xs text-slate-500">Loading constituencies...</div>
          ) : electoralItems.length > 0 ? (
            <div className="border border-stone-200 rounded-xl overflow-hidden">
              <div className="max-h-64 overflow-y-auto divide-y divide-stone-100">
                {electoralItems.map((el) => (
                  <div key={el.constituency_id} className="px-3.5 py-2 flex items-center justify-between text-xs">
                    <div>
                      <span className="font-semibold text-slate-900">{el.official_name}</span>
                      <p className="text-[10px] text-slate-500">
                        {el.state_name} • {el.official_authority} ({el.boundary_version})
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-bold uppercase">
                      {el.constituency_type}
                    </span>
                  </div>
                ))}
              </div>
              <div className="px-3 py-2 bg-stone-50 border-t border-stone-200 flex justify-between text-[11px] text-slate-600">
                <span>
                  {electoralTotal.toLocaleString()} constituencies in {selectedCountryIso2}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={electoralOffset === 0}
                    onClick={() => setElectoralOffset((p) => Math.max(0, p - 30))}
                    className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={electoralOffset + 30 >= electoralTotal}
                    onClick={() => setElectoralOffset((p) => p + 30)}
                    className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-stone-50 border border-stone-200 text-xs text-slate-600">
              No electoral constituency records are imported for {selectedCountryIso2}.
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default AdminHierarchyPanel;

