import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Loader2,
  Search,
  Sparkles,
  Wheat,
} from 'lucide-react';
import {
  fetchCanonicalCrops,
  fetchCropDiscovery,
  fetchGeoCropCoverage,
  fetchUniversalCropCoverage,
  fetchVerifiedObservations,
} from '../../api/geoService';
import type { CanonicalCropItem, MarketObservationItem } from '../../types/geoExplorer';
import { getStageMeta } from '../../utils/explorerHelpers';

interface CropUniversePanelProps {
  selectedCountryIso2: string;
  onJumpToCropMarkets: (cropId: string) => void;
}

export const CropUniversePanel: React.FC<CropUniversePanelProps> = ({
  selectedCountryIso2,
  onJumpToCropMarkets,
}) => {
  const [subTab, setSubTab] = useState<'catalog' | 'discovery'>('catalog');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [classification, setClassification] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 24;

  const [crops, setCrops] = useState<CanonicalCropItem[]>([]);
  const [totalCrops, setTotalCrops] = useState(0);
  const [summary, setSummary] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(false);

  const [discovery, setDiscovery] = useState<any>(null);
  const [universalMatrix, setUniversalMatrix] = useState<Map<string, any>>(new Map());

  const [selectedCrop, setSelectedCrop] = useState<CanonicalCropItem | null>(null);
  const [cropObs, setCropObs] = useState<MarketObservationItem[]>([]);
  const [cropGeoCov, setCropGeoCov] = useState<any[]>([]);
  const [loadingDetail, setLoadingDetail] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchUniversalCropCoverage(controller.signal)
      .then((res) => {
        const m = new Map<string, any>();
        (res?.crops || []).forEach((row: any) => m.set(row.canonical_crop_id, row));
        setUniversalMatrix(m);
      })
      .catch(() => {});

    fetchCropDiscovery(controller.signal)
      .then((res) => setDiscovery(res))
      .catch(() => {});

    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (subTab !== 'catalog') return;
    const controller = new AbortController();
    setLoading(true);
    fetchCanonicalCrops(
      {
        category: category || undefined,
        classification: classification || undefined,
        search: search.trim() || undefined,
        limit,
        offset,
      },
      controller.signal
    )
      .then((res) => {
        setCrops(res.items || []);
        setTotalCrops(res.total || 0);
        setSummary(res.summary || null);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [subTab, category, classification, search, offset]);

  useEffect(() => {
    if (!selectedCrop) return;
    const controller = new AbortController();
    setLoadingDetail(true);
    Promise.all([
      fetchVerifiedObservations({ crop_id: selectedCrop.crop_id, limit: 15 }, controller.signal),
      fetchGeoCropCoverage(
        { country_iso2: selectedCountryIso2, crop_id: selectedCrop.crop_id, limit: 20 },
        controller.signal
      ),
    ])
      .then(([obsRes, geoRes]) => {
        setCropObs(obsRes.items || []);
        setCropGeoCov(geoRes.items || []);
      })
      .catch(() => {})
      .finally(() => setLoadingDetail(false));
    return () => controller.abort();
  }, [selectedCrop, selectedCountryIso2]);

  const categories = useMemo(() => {
    const catMap = summary?.categories || {};
    return Object.keys(catMap).sort();
  }, [summary]);

  return (
    <div className="space-y-5">
      {/* Sub-navigation + KPI Summary */}
      <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Wheat size={16} className="text-amber-600" />
            Universal Canonical Crop Registry &amp; Discovery Queue
          </h3>
          <p className="text-[11px] text-slate-600">
            Preserves all {summary?.total_registered_crops || 198} registered crops and unresolved discovery candidates without auto-forcing ambiguous labels
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setSubTab('catalog')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              subTab === 'catalog'
                ? 'bg-amber-600 text-white'
                : 'bg-stone-100 text-slate-700 hover:bg-stone-200'
            }`}
          >
            Canonical Registry ({summary?.total_registered_crops || 198})
          </button>
          <button
            type="button"
            onClick={() => setSubTab('discovery')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 cursor-pointer ${
              subTab === 'discovery'
                ? 'bg-violet-700 text-white'
                : 'bg-stone-100 text-slate-700 hover:bg-stone-200'
            }`}
          >
            <Sparkles size={13} />
            Discovery Review ({discovery?.review_queue_count ?? 0})
          </button>
        </div>
      </div>

      {subTab === 'catalog' ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 min-w-0">
          {/* Left: Searchable Crop List */}
          <div className="xl:col-span-7 bg-white border border-stone-200 rounded-2xl shadow-sm p-3.5 sm:p-4 space-y-3 min-w-0">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 min-w-0">
              <div className="relative min-w-0">
                <Search size={13} className="absolute left-3 top-2.5 text-slate-400" />
                <input
                  id="crop-universe-search"
                  name="crop_universe_search"
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setOffset(0);
                  }}
                  placeholder="Search crop, alias, AGMARKNET name..."
                  aria-label="Search crop registry"
                  className="w-full min-w-0 pl-8 pr-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-stone-50 focus:bg-white outline-none"
                />
              </div>

              <select
                id="crop-universe-category"
                name="crop_universe_category"
                aria-label="Filter crops by category"
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value);
                  setOffset(0);
                }}
                className="w-full min-w-0 max-w-full px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
              >
                <option value="">All Categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat} ({summary?.categories?.[cat] || 0})
                  </option>
                ))}
              </select>

              <select
                id="crop-universe-classification"
                name="crop_universe_classification"
                aria-label="Filter crops by mapping classification"
                value={classification}
                onChange={(e) => {
                  setClassification(e.target.value);
                  setOffset(0);
                }}
                className="w-full min-w-0 max-w-full px-3 py-1.5 text-xs rounded-xl border border-stone-200 bg-white font-semibold"
              >
                <option value="">All Classifications</option>
                <option value="VERIFIED_CROP">VERIFIED_CROP</option>
                <option value="VERIFIED_ALIAS">VERIFIED_ALIAS</option>
                <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
                <option value="UNKNOWN">UNKNOWN</option>
              </select>
            </div>

            {loading ? (
              <div className="py-10 flex items-center justify-center text-xs text-slate-500 gap-2">
                <Loader2 size={15} className="animate-spin text-amber-600" />
                Loading canonical crop catalogue...
              </div>
            ) : (
              <div className="border border-stone-200 rounded-xl overflow-hidden">
                <div className="max-h-[430px] overflow-y-auto divide-y divide-stone-100">
                  {crops.map((c) => {
                    const covRow = universalMatrix.get(c.crop_id);
                    const obsCnt = covRow?.total_observations ?? 0;
                    const isSelected = selectedCrop?.crop_id === c.crop_id;
                    return (
                      <button
                        key={c.crop_id}
                        type="button"
                        onClick={() => setSelectedCrop(c)}
                        className={`w-full text-left px-3.5 py-2.5 flex items-start justify-between gap-2 transition-colors cursor-pointer ${
                          isSelected ? 'bg-amber-50 border-l-4 border-amber-600' : 'hover:bg-stone-50'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-xs text-slate-900">{c.display_name}</span>
                            <span className="px-1.5 py-0.5 rounded bg-stone-100 text-slate-700 text-[10px] font-medium">
                              {c.category}
                            </span>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                c.classification.startsWith('VERIFIED')
                                  ? 'bg-amber-100 text-amber-900'
                                  : 'bg-rose-100 text-rose-800'
                              }`}
                            >
                              {c.classification}
                            </span>
                          </div>
                          {c.aliases.length > 0 && (
                            <p className="text-[10px] text-slate-500 mt-0.5 truncate">
                              Aliases: {c.aliases.slice(0, 4).join(', ')}
                            </p>
                          )}
                        </div>
                        <div className="text-right shrink-0">
                          <span className="text-[11px] font-bold text-slate-900">
                            {obsCnt.toLocaleString()} obs
                          </span>
                          <span className="block text-[10px] text-slate-500">
                            {covRow?.readiness_status || 'UNMEASURED'}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
                <div className="px-3 py-2 bg-stone-50 border-t border-stone-200 flex items-center justify-between text-[11px] text-slate-600">
                  <span>
                    Showing {offset + 1}–{Math.min(offset + crops.length, totalCrops)} of {totalCrops} crops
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
                      disabled={offset + limit >= totalCrops}
                      onClick={() => setOffset((p) => p + limit)}
                      className="px-2.5 py-1 rounded border border-stone-200 bg-white disabled:opacity-40 cursor-pointer"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Right: Selected Crop Evidence & Geographic Observations */}
          <div className="xl:col-span-5 bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-3">
            {!selectedCrop ? (
              <div className="h-full min-h-[280px] flex flex-col items-center justify-center text-center p-6 text-slate-600 space-y-2">
                <Wheat size={28} className="text-amber-600" />
                <p className="text-sm font-bold text-slate-900">Select a canonical crop</p>
                <p className="text-xs">
                  Inspect official aliases, AGMARKNET commodity labels, season, units, geographic states covered, and genuine price observations.
                </p>
              </div>
            ) : (
              <>
                <div className="border-b border-stone-200 pb-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-base font-bold text-slate-900">{selectedCrop.display_name}</h4>
                    <button
                      type="button"
                      onClick={() => onJumpToCropMarkets(selectedCrop.crop_id)}
                      className="px-2.5 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-semibold hover:bg-rose-700 cursor-pointer"
                    >
                      View Markets
                    </button>
                  </div>
                  <p className="text-[11px] text-slate-600">
                    ID: <span className="font-mono">{selectedCrop.crop_id}</span> • Season: {selectedCrop.season} • Unit: {selectedCrop.price_unit}
                  </p>
                  {selectedCrop.official_agmarknet_names.length > 0 && (
                    <p className="text-[11px] text-slate-700">
                      <strong>AGMARKNET Labels:</strong> {selectedCrop.official_agmarknet_names.join(', ')}
                    </p>
                  )}
                  {selectedCrop.evidence_note && (
                    <p className="text-[11px] text-slate-600 bg-stone-50 p-2 rounded-lg border border-stone-200">
                      {selectedCrop.evidence_note}
                    </p>
                  )}
                </div>

                {loadingDetail ? (
                  <div className="py-8 flex items-center justify-center text-xs text-slate-500 gap-2">
                    <Loader2 size={14} className="animate-spin text-amber-600" />
                    Loading observed crop markets...
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div className="text-xs">
                      <p className="font-bold text-slate-800 mb-1">
                        Geographic Coverage ({selectedCountryIso2})
                      </p>
                      {cropGeoCov.length > 0 ? (
                        <div className="space-y-1 max-h-36 overflow-y-auto">
                          {cropGeoCov.map((g, idx) => (
                            <div
                              key={idx}
                              className="p-2 rounded-lg bg-amber-50/70 border border-amber-200 flex justify-between text-[11px]"
                            >
                              <span className="font-semibold text-slate-900">
                                {g.admin_level_1 || g.country_iso2} ({g.distinct_markets} markets)
                              </span>
                              <span className="font-mono text-amber-900">
                                {g.observation_count} obs • {g.latest_date || 'N/A'}
                              </span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="p-2.5 rounded-lg bg-stone-50 border border-stone-200 text-[11px] text-slate-600">
                          NO_SOURCE_DATA_FOUND for {selectedCrop.display_name} in {selectedCountryIso2}.
                        </p>
                      )}
                    </div>

                    <div className="text-xs">
                      <p className="font-bold text-slate-800 mb-1">
                        Recent Verified Observations ({cropObs.length})
                      </p>
                      {cropObs.length > 0 ? (
                        <div className="border border-stone-200 rounded-xl overflow-hidden max-h-48 overflow-y-auto divide-y divide-stone-100">
                          {cropObs.map((o) => (
                            <div key={o.id} className="px-2.5 py-2 text-[11px] flex justify-between gap-2">
                              <div>
                                <span className="font-semibold text-slate-900">
                                  {o.market} ({o.district}, {o.state})
                                </span>
                                <span className="block text-[10px] text-slate-500">
                                  {o.arrival_date} • {o.commodity}
                                </span>
                              </div>
                              <span className="font-bold text-rose-700 whitespace-nowrap">
                                ₹{o.modal_price.toLocaleString()}/qtl
                              </span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="p-2.5 rounded-lg bg-stone-50 border border-stone-200 text-[11px] text-slate-600">
                          Zero price quotes recorded for this canonical crop in SQLite.
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      ) : (
        /* DISCOVERY QUEUE TAB */
        <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-3">
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-950 flex items-start gap-2">
            <AlertCircle size={15} className="text-amber-700 shrink-0 mt-0.5" />
            <div>
              <strong>Safe Discovery Policy:</strong> Unmapped, non-crop, and ambiguous AGMARKNET labels below remain explicitly flagged as{' '}
              <code>{getStageMeta('NEEDS_MAPPING_REVIEW').label}</code>, <code>NON_CROP</code>, or <code>UNKNOWN</code> and are never silently forced into existing canonical crops.
            </div>
          </div>

          <div className="border border-stone-200 rounded-xl overflow-hidden">
            <div className="max-h-[420px] overflow-x-auto overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-stone-50 border-b border-stone-200 text-slate-700">
                  <tr>
                    <th className="px-3 py-2">Raw Commodity</th>
                    <th className="px-3 py-2">Samples</th>
                    <th className="px-3 py-2">Classification</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Evidence / Review Note</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {(discovery?.review_queue || []).map((item: any) => (
                    <tr key={item.raw_commodity_norm} className="hover:bg-stone-50">
                      <td className="px-3 py-2 font-semibold text-slate-900">{item.raw_commodity}</td>
                      <td className="px-3 py-2 font-mono">{item.sample_count}</td>
                      <td className="px-3 py-2">
                        <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-bold">
                          {item.classification}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-[11px] font-semibold text-amber-800">
                        {item.resolution_status}
                      </td>
                      <td className="px-3 py-2 text-[11px] text-slate-600">{item.evidence_note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default CropUniversePanel;

