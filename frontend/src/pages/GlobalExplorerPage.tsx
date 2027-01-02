import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  Globe,
  Loader2,
  Map as MapIcon,
  Moon,
  RefreshCw,
  Store,
  Sun,
  Wheat,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import {
  fetchGeoBoundaries,
  fetchGeoMarkets,
  fetchMarketCoverageDashboard,
  fetchVerifiedGeoMarkets,
} from '../api/geoService';
import AdminHierarchyPanel from '../components/explorer/AdminHierarchyPanel';
import CoverageMatrixPanel from '../components/explorer/CoverageMatrixPanel';
import CropUniversePanel from '../components/explorer/CropUniversePanel';
import GlobalExplorerMap from '../components/explorer/GlobalExplorerMap';
import IndianAgriVisualBanner from '../components/explorer/IndianAgriVisualBanner';
import MarketIntelligencePanel from '../components/explorer/MarketIntelligencePanel';
import type {
  AdminAreaItem,
  AgriculturalMarketItem,
  BoundaryItem,
  MarketCoverageDashboardResponse,
  WorldCountryItem,
} from '../types/geoExplorer';

const COUNTRY_DEFAULT_VIEW: Record<string, { center: [number, number]; zoom: number }> = {
  IN: { center: [21.1458, 79.0882], zoom: 5 },
  US: { center: [39.8283, -98.5795], zoom: 4 },
  BR: { center: [-14.235, -51.9253], zoom: 4 },
  FR: { center: [46.2276, 2.2137], zoom: 5 },
  AU: { center: [-25.2744, 133.7751], zoom: 4 },
  KE: { center: [-0.0236, 37.9062], zoom: 6 },
};

interface GlobalExplorerPageProps {
  embedded?: boolean;
  isDarkMode?: boolean;
  toggleDarkMode?: () => void;
}

export const GlobalExplorerPage: React.FC<GlobalExplorerPageProps> = ({
  embedded = false,
  isDarkMode = true,
  toggleDarkMode,
}) => {
  const navigate = useNavigate();
  const [activeSection, setActiveSection] = useState<'map' | 'markets' | 'crops' | 'coverage'>('map');
  const [selectedCountryIso2, setSelectedCountryIso2] = useState<string>('IN');
  const [selectedArea, setSelectedArea] = useState<AdminAreaItem | null>(null);
  const [focusCoords, setFocusCoords] = useState<[number, number] | null>([21.1458, 79.0882]);
  const [focusZoom, setFocusZoom] = useState<number>(5);

  const [viewportBbox, setViewportBbox] = useState<string | null>(null);
  const [mapMarkets, setMapMarkets] = useState<AgriculturalMarketItem[]>([]);
  const [totalMarketsUnfiltered, setTotalMarketsUnfiltered] = useState<number>(0);
  const [selectedMarket, setSelectedMarket] = useState<AgriculturalMarketItem | null>(null);
  const [cropFilterForMarkets, setCropFilterForMarkets] = useState<string>('');
  const [mapStateFilter, setMapStateFilter] = useState<string>('');
  const [mapDistrictFilter, setMapDistrictFilter] = useState<string>('');
  const [mapSearchFilter, setMapSearchFilter] = useState<string>('');
  const [showCentroidRefs, setShowCentroidRefs] = useState<boolean>(false);
  const [mapLoading, setMapLoading] = useState<boolean>(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [retrySeq, setRetrySeq] = useState<number>(0);
  const [coverageOverview, setCoverageOverview] = useState<MarketCoverageDashboardResponse | null>(null);

  useEffect(() => {
    if (!fetchMarketCoverageDashboard) return;
    const controller = new AbortController();
    fetchMarketCoverageDashboard(controller.signal)
      .then((res) => setCoverageOverview(res))
      .catch(() => {});
    return () => controller.abort();
  }, [retrySeq]);

  // Load verified-coordinate markets (and optional explicit unverified centroid refs) bounded by country/viewport
  useEffect(() => {
    const controller = new AbortController();
    setMapLoading(true);
    setMapError(null);
    Promise.all([
      fetchVerifiedGeoMarkets
        ? fetchVerifiedGeoMarkets(
            {
              country_iso2: selectedCountryIso2 || undefined,
              admin_level_1: mapStateFilter.trim() || undefined,
              admin_level_2: mapDistrictFilter.trim() || undefined,
              search: mapSearchFilter.trim() || undefined,
              crop_id: cropFilterForMarkets || undefined,
              coord_status: 'PIN_ELIGIBLE',
              verified_only: !showCentroidRefs,
              include_centroid_references: showCentroidRefs,
              bbox: viewportBbox || undefined,
              limit: 500,
            },
            controller.signal
          )
        : fetchGeoMarkets(
            {
              country_iso2: selectedCountryIso2 || undefined,
              has_coordinates: 'true',
              bbox: viewportBbox || undefined,
              limit: 150,
            },
            controller.signal
          ),
      fetchGeoMarkets(
        { country_iso2: selectedCountryIso2 || undefined, limit: 1 },
        controller.signal
      ),
    ])
      .then(([mappableRes, allRes]) => {
        setMapMarkets(mappableRes.items || []);
        setTotalMarketsUnfiltered(allRes.total || 0);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setMapError(err?.response?.data?.detail || 'Unable to load verified market pins. Check API connectivity or retry.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setMapLoading(false);
      });
    return () => controller.abort();
  }, [selectedCountryIso2, viewportBbox, showCentroidRefs, mapStateFilter, mapDistrictFilter, mapSearchFilter, cropFilterForMarkets, retrySeq]);

  const handleSelectCountryIso2 = useCallback(async (iso2: string) => {
    const code = iso2.toUpperCase();
    setSelectedCountryIso2(code);
    setSelectedArea(null);
    setSelectedMarket(null);
    setViewportBbox(null);
    if (COUNTRY_DEFAULT_VIEW[code]) {
      setFocusCoords(COUNTRY_DEFAULT_VIEW[code].center);
      setFocusZoom(COUNTRY_DEFAULT_VIEW[code].zoom);
    } else {
      try {
        let res = await fetchGeoBoundaries({ country_iso2: code, adm_level: 'ADM0', limit: 1 });
        if (!res.items?.[0]) {
          res = await fetchGeoBoundaries({ country_iso2: code, adm_level: 'ADM1', limit: 1 });
        }
        const b = res.items?.[0];
        if (b && b.centroid_lat != null && b.centroid_lng != null) {
          setFocusCoords([b.centroid_lat, b.centroid_lng]);
          setFocusZoom(4);
        }
      } catch {
        // Leave current map view if boundary centroid lookup fails
      }
    }
  }, []);

  const handleSelectCountry = useCallback(
    (country: WorldCountryItem) => {
      handleSelectCountryIso2(country.country_iso2);
    },
    [handleSelectCountryIso2]
  );

  const handleSelectBoundary = useCallback((boundary: BoundaryItem) => {
    if (boundary.centroid_lat != null && boundary.centroid_lng != null) {
      setFocusCoords([boundary.centroid_lat, boundary.centroid_lng]);
      setFocusZoom(boundary.adm_level === 'ADM2' ? 7 : boundary.adm_level === 'ADM1' ? 5 : 4);
    }
  }, []);

  const handleFocusMapArea = useCallback(
    (area: AdminAreaItem | null, centroid?: [number, number] | null, zoom?: number) => {
      setSelectedArea(area);
      if (centroid) {
        setFocusCoords(centroid);
        if (zoom) setFocusZoom(zoom);
      }
    },
    []
  );

  const sectionTabs = [
    { id: 'map' as const, label: 'Map & Hierarchy', icon: MapIcon, activeClass: 'bg-[#15803D] text-white border-[#15803D]' },
    { id: 'markets' as const, label: 'Agricultural Markets', icon: Store, activeClass: 'bg-[#0284C7] text-white border-[#0284C7]' },
    { id: 'crops' as const, label: '198-Crop Registry', icon: Wheat, activeClass: 'bg-[#B45309] text-white border-[#B45309]' },
    { id: 'coverage' as const, label: 'Global Coverage Audit', icon: BarChart3, activeClass: 'bg-slate-900 dark:bg-emerald-600 text-white border-slate-900 dark:border-emerald-500' },
  ];

  return (
    <div
      className={`${
        embedded ? '' : 'min-h-screen p-3 sm:p-6'
      } themed-subpage bg-[#F3F7F4] dark:bg-[#08100C] text-[var(--ap-text-primary)] space-y-5 overflow-x-hidden min-w-0 w-full max-w-full`}
    >
      {/* Top Explorer Banner */}
      <div className="bg-[var(--ap-bg-surface)] border border-[var(--ap-border-subtle)] rounded-[var(--ap-radius-lg)] shadow-[var(--ap-shadow-card)] p-4 sm:p-5 flex flex-col lg:flex-row lg:flex-wrap lg:items-center justify-between gap-4 min-w-0">
        <div className="space-y-1 min-w-[min(100%,18rem)] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {!embedded && (
              <>
                <button
                  type="button"
                  onClick={() => navigate('/dashboard')}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-stone-100 hover:bg-stone-200 text-xs font-semibold text-slate-800 cursor-pointer"
                >
                  <ArrowLeft size={13} /> Dashboard
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/forecasts')}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-xs font-bold text-indigo-800 border border-indigo-200 cursor-pointer"
                >
                  <BarChart3 size={13} /> Statistical Forecasts
                </button>
                {toggleDarkMode && (
                  <button
                    type="button"
                    onClick={toggleDarkMode}
                    aria-label="Toggle theme"
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-stone-100 hover:bg-stone-200 text-xs font-bold text-slate-800 border border-stone-200 cursor-pointer"
                  >
                    {isDarkMode ? <Sun size={13} className="text-amber-400" /> : <Moon size={13} className="text-slate-700" />}
                    {isDarkMode ? 'Light' : 'Dark'}
                  </button>
                )}
              </>
            )}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--ap-nav-active-bg)] text-[var(--ap-nav-active-text)] border border-[var(--ap-nav-active-border)] text-[11px] font-bold max-w-full min-w-0">
              <Globe size={12} className="shrink-0" />
              <span className="min-w-0 break-words">Unified Live Geographic &amp; Market Backend</span>
            </span>
          </div>
          <h2 className="text-lg sm:text-2xl font-extrabold tracking-tight text-slate-900 break-words">
            Global Agricultural Intelligence Explorer
          </h2>
          <p className="text-xs text-slate-600 break-words">
            Navigate 252 countries/territories, imported WGS84 boundaries, India LGD hierarchies, verified markets, all 198 canonical crops, and honest data coverage.
          </p>
        </div>

        {/* Multi-colour Section Tabs */}
        <nav aria-label="Explorer sections" className="flex flex-wrap gap-2 min-w-0">
          {sectionTabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeSection === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveSection(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-xl text-[11px] sm:text-xs font-bold border transition-all cursor-pointer max-w-full ${
                  isActive
                    ? `${tab.activeClass} shadow-sm`
                    : 'bg-white text-slate-700 border-stone-200 hover:bg-stone-50'
                }`}
              >
                <Icon size={14} className="shrink-0" />
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Farmer-Focused Indian Mandi Verification Banner */}
      <IndianAgriVisualBanner
        indiaVerifiedCount={coverageOverview?.india_agmarknet_coverage?.verified_point_count ?? null}
        indiaTotalCount={coverageOverview?.india_agmarknet_coverage?.total_markets ?? null}
        indiaCoveragePct={coverageOverview?.verified_india_coverage_pct ?? coverageOverview?.india_agmarknet_coverage?.verified_india_coverage_pct ?? null}
        totalVerifiedCount={coverageOverview?.verified_point_count ?? null}
        totalMarketsCount={coverageOverview?.total_markets ?? null}
        totalCoveragePct={coverageOverview?.verified_point_pct ?? null}
        latestObservedDate={coverageOverview?.freshness?.latest_observed_market_date ?? null}
      />

      {/* Section Content */}
      {activeSection === 'map' && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start min-w-0">
          <div className="xl:col-span-7 space-y-4 min-w-0">
            <div className="bg-white border border-stone-200 rounded-2xl p-3 space-y-2 text-xs min-w-0">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                <input
                  id="explorer-map-state"
                  name="explorer_map_state"
                  type="text"
                  value={mapStateFilter}
                  onChange={(e) => setMapStateFilter(e.target.value)}
                  placeholder="State (e.g. Maharashtra)..."
                  aria-label="Filter map pins by state"
                  className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-stone-50"
                />
                <input
                  id="explorer-map-district"
                  name="explorer_map_district"
                  type="text"
                  value={mapDistrictFilter}
                  onChange={(e) => setMapDistrictFilter(e.target.value)}
                  placeholder="District (e.g. Pune)..."
                  aria-label="Filter map pins by district"
                  className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-stone-50"
                />
                <input
                  id="explorer-map-search"
                  name="explorer_map_search"
                  type="text"
                  value={mapSearchFilter}
                  onChange={(e) => setMapSearchFilter(e.target.value)}
                  placeholder="Search mandi name..."
                  aria-label="Search map pins by market name"
                  className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-stone-50"
                />
                <input
                  id="explorer-map-crop"
                  name="explorer_map_crop"
                  type="text"
                  value={cropFilterForMarkets}
                  onChange={(e) => setCropFilterForMarkets(e.target.value)}
                  placeholder="Crop ID (e.g. wheat)..."
                  aria-label="Filter map pins by crop"
                  className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-stone-50"
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                <span>
                  {mapLoading ? (
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <Loader2 size={12} className="animate-spin" /> Refreshing verified market pins...
                    </span>
                  ) : (
                    <span>Showing {mapMarkets.length} map pins ({showCentroidRefs ? 'Verified + Centroid Refs' : 'Verified Facility Points Only'}).</span>
                  )}
                </span>
                {(mapStateFilter || mapDistrictFilter || mapSearchFilter || cropFilterForMarkets) ? (
                  <button
                    type="button"
                    onClick={() => {
                      setMapStateFilter('');
                      setMapDistrictFilter('');
                      setMapSearchFilter('');
                      setCropFilterForMarkets('');
                    }}
                    className="px-2 py-0.5 rounded bg-stone-100 hover:bg-stone-200 font-semibold text-slate-700 cursor-pointer"
                  >
                    Clear Map Filters
                  </button>
                ) : null}
              </div>
            </div>

            {mapError ? (
              <div role="alert" className="p-3 rounded-xl border border-rose-300 bg-rose-50 text-xs text-rose-900 flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <AlertTriangle size={14} /> {mapError}
                </span>
                <button
                  type="button"
                  onClick={() => setRetrySeq((s) => s + 1)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-600 text-white font-bold cursor-pointer"
                >
                  <RefreshCw size={12} /> Retry
                </button>
              </div>
            ) : !mapLoading && mapMarkets.length === 0 ? (
              <div className="p-3 rounded-xl border border-amber-300 bg-amber-50 text-xs text-amber-950">
                No verified market facility pins matched your active filters in this map bounds. Unlocated and twin-held mandis appear in the <strong>Agricultural Markets</strong> directory instead of map pins.
              </div>
            ) : null}
            <GlobalExplorerMap
              selectedCountryIso2={selectedCountryIso2}
              selectedAreaId={selectedArea?.area_id || null}
              selectedAreaName={selectedArea?.official_name || null}
              focusCoords={focusCoords}
              focusZoom={focusZoom}
              markets={mapMarkets}
              totalMarketsUnfiltered={totalMarketsUnfiltered}
              selectedMarketId={selectedMarket?.market_id || null}
              showCentroidRefs={showCentroidRefs}
              onToggleCentroidRefs={() => setShowCentroidRefs((v) => !v)}
              onSelectCountryIso2={handleSelectCountryIso2}
              onSelectBoundary={handleSelectBoundary}
              onSelectMarket={(mkt) => {
                setSelectedMarket(mkt);
                setActiveSection('markets');
              }}
              onViewportBboxChange={setViewportBbox}
            />
          </div>

          <div className="xl:col-span-5 min-w-0">
            <AdminHierarchyPanel
              selectedCountryIso2={selectedCountryIso2}
              totalMarketsForCountry={totalMarketsUnfiltered}
              onSelectCountry={handleSelectCountry}
              onFocusMapArea={handleFocusMapArea}
            />
          </div>
        </div>
      )}

      {activeSection === 'markets' && (
        <MarketIntelligencePanel
          selectedCountryIso2={selectedCountryIso2}
          selectedMarket={selectedMarket}
          onSelectMarket={setSelectedMarket}
          externalCropFilter={cropFilterForMarkets}
        />
      )}

      {activeSection === 'crops' && (
        <CropUniversePanel
          selectedCountryIso2={selectedCountryIso2}
          onJumpToCropMarkets={(cropId) => {
            setCropFilterForMarkets(cropId);
            setSelectedMarket(null);
            setActiveSection('markets');
          }}
        />
      )}

      {activeSection === 'coverage' && (
        <CoverageMatrixPanel
          selectedCountryIso2={selectedCountryIso2}
          onSelectCountryIso2={(iso2) => {
            handleSelectCountryIso2(iso2);
            setActiveSection('map');
          }}
        />
      )}
    </div>
  );
};

export default GlobalExplorerPage;

