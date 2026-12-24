import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Database,
  Loader2,
  MapPin,
  Search,
  Store,
} from 'lucide-react';
import {
  fetchCanonicalCrops,
  fetchGeoMarkets,
  fetchGeoSpatialLinks,
  fetchVerifiedObservations,
} from '../../api/geoService';
import type {
  AgriculturalMarketItem,
  CanonicalCropItem,
  MarketObservationItem,
  SpatialLinkItem,
} from '../../types/geoExplorer';

interface MarketIntelligencePanelProps {
  selectedCountryIso2: string;
  selectedMarket: AgriculturalMarketItem | null;
  onSelectMarket: (market: AgriculturalMarketItem) => void;
  externalCropFilter?: string;
}

export const MarketIntelligencePanel: React.FC<MarketIntelligencePanelProps> = ({
  selectedCountryIso2,
  selectedMarket,
  onSelectMarket,
  externalCropFilter = '',
}) => {
  const [search, setSearch] = useState('');
  const [admin1Filter, setAdmin1Filter] = useState('');
  const [cropFilter, setCropFilter] = useState(externalCropFilter);
  const [coordMode, setCoordMode] = useState<'all' | 'true' | 'false'>('all');
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const [crops, setCrops] = useState<CanonicalCropItem[]>([]);
  const [markets, setMarkets] = useState<AgriculturalMarketItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loadingMarkets, setLoadingMarkets] = useState(false);

  const [observations, setObservations] = useState<MarketObservationItem[]>([]);
  const [obsTotal, setObsTotal] = useState(0);
  const [obsOffset, setObsOffset] = useState(0);
  const [loadingObs, setLoadingObs] = useState(false);
  const [spatialLinks, setSpatialLinks] = useState<SpatialLinkItem[]>([]);

  useEffect(() => {
    if (externalCropFilter) setCropFilter(externalCropFilter);
  }, [externalCropFilter]);

  useEffect(() => {
    setAdmin1Filter('');
    setSearch('');
    setOffset(0);
    setObsOffset(0);
  }, [selectedCountryIso2]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCanonicalCrops({ limit: 250 }, controller.signal)
      .then((res) => setCrops(res.items || []))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingMarkets(true);
    fetchGeoMarkets(
      {
        country_iso2: selectedCountryIso2 || undefined,
        admin_level_1: admin1Filter.trim() || undefined,
        crop_id: cropFilter || undefined,
        has_coordinates: coordMode === 'all' ? undefined : coordMode,
        search: search.trim() || undefined,
        limit,
        offset,
      },
      controller.signal
    )
      .then((res) => {
        setMarkets(res.items || []);
        setTotal(res.total || 0);
      })
      .catch(() => {})
      .finally(() => setLoadingMarkets(false));
    return () => controller.abort();
  }, [selectedCountryIso2, admin1Filter, cropFilter, coordMode, search, offset]);

  // Fetch genuine verified historical/daily observations & spatial links for selected market
  useEffect(() => {
    if (!selectedMarket) {
      setObservations([]);
      setObsTotal(0);
      setSpatialLinks([]);
      return;
    }
    const controller = new AbortController();
    setLoadingObs(true);
    const obsPromise =
      selectedMarket.country_iso2 === 'IN'
        ? fetchVerifiedObservations(
            {
              state: selectedMarket.admin_level_1,
              district: selectedMarket.admin_level_2 || undefined,
              market: selectedMarket.is_seed ? undefined : selectedMarket.market_name,
              canonical_market_id: selectedMarket.is_seed ? selectedMarket.market_id : undefined,
              crop_id: cropFilter || undefined,
              limit: 20,
              offset: obsOffset,
            },
            controller.signal
          )
        : Promise.resolve({ total: 0, limit: 20, offset: 0, items: [] });

    Promise.all([
      obsPromise,
      fetchGeoSpatialLinks(
        {
          source_entity_type: 'agricultural_market',
          source_entity_id: selectedMarket.market_id,
          limit: 20,
        },
        controller.signal
      ),
    ])
      .then(([obsRes, linkRes]) => {
        setObservations(obsRes.items || []);
        setObsTotal(obsRes.total || 0);
        setSpatialLinks(linkRes.items || []);
      })
      .catch(() => {})
      .finally(() => setLoadingObs(false));
    return () => controller.abort();
  }, [selectedMarket, cropFilter, obsOffset]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 min-w-0">
      {/* Left: Market Browser Table */}
      <div className="xl:col-span-6 bg-white border border-stone-200 rounded-2xl shadow-sm p-3.5 sm:p-4 space-y-3 min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-stone-200 min-w-0">
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 break-words">
              <Store size={16} className="text-rose-600 shrink-0" />
              Agricultural Markets Registry ({total.toLocaleString()})
            </h3>
            <p className="text-[11px] text-slate-600 break-words">
              Distinguishes verified observed AGMARKNET mandis from seeded trading hubs
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 min-w-0">
          <div className="relative min-w-0">
            <Search size={13} className="absolute left-3 top-2.5 text-slate-400" />
            <input
              id="explorer-market-search"
              name="explorer_market_search"
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Search market, district, state..."
              aria-label="Search markets"
              className="w-full min-w-0 pl-8 pr-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-stone-50 focus:bg-white outline-none"
            />
          </div>

          <input
            id="explorer-market-state"
            name="explorer_market_state"
            type="text"
            value={admin1Filter}
            onChange={(e) => {
              setAdmin1Filter(e.target.value);
              setOffset(0);
            }}
            placeholder="Filter State / Province..."
            aria-label="Filter market state"
            className="w-full min-w-0 px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-stone-50 focus:bg-white outline-none"
          />

          <select
            id="explorer-market-crop"
            name="explorer_market_crop"
            aria-label="Filter markets by observed crop"
            value={cropFilter}
            onChange={(e) => {
              setCropFilter(e.target.value);
              setOffset(0);
              setObsOffset(0);
            }}
            className="w-full min-w-0 max-w-full px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
          >
            <option value="">All Observed &amp; Registered Crops</option>
            {crops.map((c) => (
              <option key={c.crop_id} value={c.crop_id}>
                {c.display_name} ({c.category})
              </option>
            ))}
          </select>

          <select
            id="explorer-market-coords"
            name="explorer_market_coords"
            aria-label="Filter by coordinate availability"
            value={coordMode}
            onChange={(e) => {
              setCoordMode(e.target.value as any);
              setOffset(0);
            }}
            className="w-full min-w-0 max-w-full px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
          >
            <option value="all">All Markets (Mapped + Unmapped Coords)</option>
            <option value="true">Verified Coordinates Only (On Map)</option>
            <option value="false">Missing Coordinates Only</option>
          </select>
        </div>

        {loadingMarkets ? (
          <div className="py-10 flex items-center justify-center text-xs text-slate-500 gap-2">
            <Loader2 size={15} className="animate-spin text-rose-600" />
            Loading agricultural markets...
          </div>
        ) : markets.length > 0 ? (
          <div className="border border-stone-200 rounded-xl overflow-hidden">
            <div className="max-h-[400px] overflow-y-auto divide-y divide-stone-100">
              {markets.map((m) => {
                const isSelected = selectedMarket?.market_id === m.market_id;
                const hasCoords = m.lat != null && m.lng != null;
                return (
                  <button
                    key={m.market_id}
                    type="button"
                    onClick={() => {
                      setObsOffset(0);
                      onSelectMarket(m);
                    }}
                    className={`w-full text-left px-3.5 py-2.5 transition-colors flex items-start justify-between gap-2 cursor-pointer ${
                      isSelected ? 'bg-amber-50 border-l-4 border-amber-600' : 'hover:bg-stone-50'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-xs text-slate-900">{m.market_name}</span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                            m.agmarknet_verified
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {m.agmarknet_verified ? 'Observed Official' : 'Seeded Hub'}
                        </span>
                        {!hasCoords && (
                          <span className="px-1.5 py-0.5 rounded bg-stone-100 text-stone-600 text-[10px]">
                            No Coords
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-600 mt-0.5">
                        {m.admin_level_2 ? `${m.admin_level_2}, ` : ''}
                        {m.admin_level_1} ({m.country_iso2}) • Obs: {m.observation_count}
                      </p>
                    </div>
                    <span className="text-[10px] font-mono text-slate-500 shrink-0">
                      {m.source_id.replace('agropulse_', '')}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="px-3 py-2 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px] text-slate-600">
              <span>
                {offset + 1}–{Math.min(offset + markets.length, total)} of {total.toLocaleString()}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((p) => Math.max(0, p - limit))}
                  className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={offset + limit >= total}
                  onClick={() => setOffset((p) => p + limit)}
                  className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div className="p-5 rounded-xl bg-stone-50 border border-stone-200 text-xs text-slate-600">
            No markets match the selected country, region, or crop filters.
          </div>
        )}
      </div>

      {/* Right: Selected Market Detail & Verified Observations */}
      <div className="xl:col-span-6 bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-4">
        {!selectedMarket ? (
          <div className="h-full min-h-[280px] flex flex-col items-center justify-center text-center p-6 text-slate-600 space-y-2">
            <MapPin size={28} className="text-amber-600" />
            <p className="text-sm font-bold text-slate-900">Select any market pin or table row</p>
            <p className="text-xs max-w-sm">
              Inspect verified spatial links, linked LGD administrative units, coordinate provenance, and genuine historical price observations.
            </p>
          </div>
        ) : (
          <>
            <div className="border-b border-stone-200 pb-3 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-base font-bold text-slate-900">{selectedMarket.market_name}</h4>
                <span className="px-2 py-0.5 rounded-full bg-violet-100 text-violet-900 text-[10px] font-bold">
                  {selectedMarket.verification_status}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                {selectedMarket.admin_level_2 ? `${selectedMarket.admin_level_2}, ` : ''}
                {selectedMarket.admin_level_1}, {selectedMarket.country_iso2}
              </p>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-2 text-[11px]">
                <div className="p-2 rounded-lg bg-stone-50 border border-stone-200">
                  <p className="text-slate-500">Linked Admin Unit</p>
                  <p className="font-mono font-semibold text-slate-900 truncate">
                    {selectedMarket.admin_area_id || 'Unlinked'}
                  </p>
                </div>
                <div className="p-2 rounded-lg bg-stone-50 border border-stone-200">
                  <p className="text-slate-500">Coordinates</p>
                  <p className="font-semibold text-slate-900">
                    {selectedMarket.lat != null && selectedMarket.lng != null
                      ? `${selectedMarket.lat.toFixed(3)}, ${selectedMarket.lng.toFixed(3)} (${selectedMarket.coordinate_granularity})`
                      : 'Unavailable (NULL)'}
                  </p>
                </div>
                <div className="p-2 rounded-lg bg-stone-50 border border-stone-200">
                  <p className="text-slate-500">Source Registry</p>
                  <p className="font-semibold text-slate-900 truncate">{selectedMarket.source_id}</p>
                </div>
              </div>

              {spatialLinks.length > 0 && (
                <div className="pt-2 flex flex-wrap gap-1.5">
                  {spatialLinks.map((lk) => (
                    <span
                      key={lk.rel_id}
                      className={`px-2 py-0.5 rounded border text-[10px] font-semibold ${
                        lk.geometry_verified
                          ? 'bg-amber-50 text-amber-900 border-amber-300'
                          : 'bg-stone-50 text-slate-700 border-stone-200'
                      }`}
                    >
                      {lk.relationship_type} ({lk.method})
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Verified Market Observations Table */}
            <div className="space-y-2">
              <h5 className="text-xs font-bold text-slate-900 uppercase tracking-wide flex items-center gap-1.5">
                <Database size={13} className="text-amber-600" />
                Verified Price Observations ({obsTotal.toLocaleString()})
              </h5>

              {loadingObs ? (
                <div className="py-8 flex items-center justify-center text-xs text-slate-500 gap-2">
                  <Loader2 size={14} className="animate-spin text-amber-600" />
                  Querying genuine historical records...
                </div>
              ) : observations.length > 0 ? (
                <div className="border border-stone-200 rounded-xl overflow-hidden">
                  <div className="max-h-72 overflow-x-auto overflow-y-auto">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-stone-50 border-b border-stone-200 text-slate-700">
                        <tr>
                          <th className="px-2.5 py-2">Date</th>
                          <th className="px-2.5 py-2">Commodity / Variety</th>
                          <th className="px-2.5 py-2">Modal (Min–Max)</th>
                          <th className="px-2.5 py-2">Provenance</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100">
                        {observations.map((o) => (
                          <tr key={o.id} className="hover:bg-stone-50">
                            <td className="px-2.5 py-2 font-mono text-slate-800 whitespace-nowrap">
                              {o.arrival_date}
                            </td>
                            <td className="px-2.5 py-2">
                              <span className="font-semibold text-slate-900">{o.commodity}</span>
                              {o.variety && (
                                <span className="block text-[10px] text-slate-500">
                                  {o.variety} {o.grade ? `(${o.grade})` : ''}
                                </span>
                              )}
                            </td>
                            <td className="px-2.5 py-2 whitespace-nowrap">
                              <span className="font-bold text-rose-700">
                                ₹{o.modal_price.toLocaleString()}
                              </span>
                              <span className="block text-[10px] text-slate-500">
                                ₹{o.min_price.toLocaleString()}–₹{o.max_price.toLocaleString()} ({o.price_unit})
                              </span>
                            </td>
                            <td className="px-2.5 py-2">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                  o.data_classification === 'LIVE_MARKET_PRICE'
                                    ? 'bg-rose-100 text-rose-800'
                                    : 'bg-amber-100 text-amber-900'
                                }`}
                              >
                                {o.data_classification}
                              </span>
                              <span className="block text-[10px] text-slate-500 truncate max-w-[140px]">
                                {o.source_name}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {obsTotal > 20 && (
                    <div className="px-3 py-1.5 bg-stone-50 border-t border-stone-200 flex justify-between text-[11px] text-slate-600">
                      <span>
                        Page {Math.floor(obsOffset / 20) + 1} of {Math.ceil(obsTotal / 20)}
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={obsOffset === 0}
                          onClick={() => setObsOffset((p) => Math.max(0, p - 20))}
                          className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                        >
                          Prev
                        </button>
                        <button
                          type="button"
                          disabled={obsOffset + 20 >= obsTotal}
                          onClick={() => setObsOffset((p) => p + 20)}
                          className="px-2 py-0.5 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-950 flex items-start gap-2">
                  <AlertTriangle size={15} className="text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <strong>NO_OBSERVATION_EXISTS:</strong> No verified official price quotes exist in SQLite for this market &amp; crop filter. AgroPulse-AI does not manufacture synthetic historical prices in Explorer views.
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default MarketIntelligencePanel;

