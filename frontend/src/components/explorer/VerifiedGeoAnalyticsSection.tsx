import React, { useEffect, useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ExternalLink, Globe, ShieldCheck } from 'lucide-react';
import { fetchGeoAcquisitionAnalytics, fetchGeoSourceCatalog } from '../../api/geoService';
import type { GeoAcquisitionAnalyticsResponse, GeoSourceCatalogItem } from '../../types/geoExplorer';

const PILOT_STATES_SET = new Set(['telangana', 'karnataka', 'gujarat', 'punjab']);

export const GeospatialSchemaBadgeSvg: React.FC = () => (
  <svg
    width="44"
    height="44"
    viewBox="0 0 44 44"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
    className="shrink-0"
  >
    <rect x="2" y="2" width="40" height="40" rx="10" fill="#ECFDF5" stroke="#059669" strokeWidth="1.5" />
    <path d="M22 10C17.03 10 13 14.03 13 19C13 25.75 22 34 22 34C22 34 31 25.75 31 19C31 14.03 26.97 10 22 10Z" fill="#059669" fillOpacity="0.18" stroke="#059669" strokeWidth="1.75" />
    <circle cx="22" cy="19" r="3.5" fill="#059669" />
    <path d="M10 35H34" stroke="#0D9488" strokeWidth="1.5" strokeLinecap="round" strokeDasharray="2 2" />
  </svg>
);

export const VerifiedGeoAnalyticsSection: React.FC = () => {
  const [analytics, setAnalytics] = useState<GeoAcquisitionAnalyticsResponse | null>(null);
  const [sources, setSources] = useState<GeoSourceCatalogItem[]>([]);
  const [pilotOnly, setPilotOnly] = useState(true);
  const [sourceFilter, setSourceFilter] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!fetchGeoAcquisitionAnalytics || !fetchGeoSourceCatalog) return;
    const controller = new AbortController();
    Promise.all([
      fetchGeoAcquisitionAnalytics(controller.signal),
      fetchGeoSourceCatalog(controller.signal),
    ])
      .then(([an, sc]) => {
        setAnalytics(an);
        setSources(sc.sources || []);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err?.response?.data?.detail || 'Analytics endpoint unavailable.');
        }
      });
    return () => controller.abort();
  }, []);

  const stateSeries = useMemo(() => {
    if (!analytics) return [];
    const base = pilotOnly
      ? analytics.state_coverage_series.filter((s) => PILOT_STATES_SET.has(s.state.toLowerCase()))
      : analytics.state_coverage_series.slice(0, 12);
    return base.length > 0 ? base : analytics.state_coverage_series.slice(0, 12);
  }, [analytics, pilotOnly]);

  const filteredSources = useMemo(() => {
    if (!sourceFilter) return sources;
    return sources.filter((s) => s.reliability_tier === sourceFilter);
  }, [sources, sourceFilter]);

  if (error) {
    return (
      <div className="p-4 rounded-2xl border border-amber-300 bg-amber-50 text-xs text-amber-900">
        Geospatial analytics feed unavailable: {error}
      </div>
    );
  }

  if (!analytics) return null;

  return (
    <div className="space-y-5">
      {/* Original Agricultural Geospatial Visual Banner + Charts */}
      <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-stone-200">
          <div className="flex items-center gap-3 min-w-0">
            <GeospatialSchemaBadgeSvg />
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-slate-900">
                Trusted Acquisition Analytics &amp; Verification Progress
              </h3>
              <p className="text-[11px] text-slate-600">
                Dynamic SQLite telemetry across verified facility points, district centroids, review outcomes, and enrichment batches (no fabricated metrics).
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setPilotOnly((v) => !v)}
            className="px-3 py-1.5 rounded-lg border border-stone-200 bg-stone-50 hover:bg-stone-100 text-xs font-semibold text-slate-800 cursor-pointer"
          >
            {pilotOnly ? 'Showing 4 Pilot States (Switch to Top 12 States)' : 'Showing Top 12 States (Switch to Pilot States)'}
          </button>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Chart 1: Verification Status Distribution */}
          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50/60 space-y-2">
            <div>
              <h4 className="text-xs font-bold text-slate-900">
                Coordinate Verification Status Breakdown (Markets)
              </h4>
              <p className="text-[10px] text-slate-500">
                Unit: canonical markets · Total {analytics.coverage_summary.total_markets.toLocaleString()}
              </p>
            </div>
            <div className="h-56 w-full" aria-label="Coordinate Verification Status Bar Chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.verification_distribution} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.35} />
                  <XAxis dataKey="status" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(val: any) => [`${Number(val).toLocaleString()} markets`, 'Count']} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="count" name="Markets (count)" fill="#0d9488" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Chart 2: State-Wise Verification Coverage */}
          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50/60 space-y-2">
            <div>
              <h4 className="text-xs font-bold text-slate-900">
                State-Wise Point Verification vs Unlocated Markets
              </h4>
              <p className="text-[10px] text-slate-500">
                Unit: markets per state · Verified points strictly require 1:1 facility evidence
              </p>
            </div>
            <div className="h-56 w-full" aria-label="State-Wise Market Coverage Chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stateSeries} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.35} />
                  <XAxis dataKey="state" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="verified_points" name="Verified Points" stackId="a" fill="#059669" />
                  <Bar dataKey="centroid_only" name="Centroid Refs (Unverified)" stackId="a" fill="#d97706" />
                  <Bar dataKey="unlocated" name="Unlocated" stackId="a" fill="#64748b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Review Outcomes & Enrichment Batch History */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50 space-y-2">
            <h4 className="font-bold text-slate-900">Identity Reconciliation &amp; Review Outcomes</h4>
            {analytics.review_classification_series.length === 0 ? (
              <p className="text-slate-500">No pilot reconciliation review records logged yet.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {analytics.review_classification_series.map((rc) => (
                  <span key={rc.classification} className="px-2.5 py-1 rounded-lg bg-white border border-stone-200 font-semibold">
                    {rc.classification}: {rc.count.toLocaleString()}
                  </span>
                ))}
                {analytics.review_resolution_series.map((rr) => (
                  <span key={rr.status} className="px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 font-semibold">
                    {rr.status}: {rr.count.toLocaleString()}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50 space-y-2">
            <h4 className="font-bold text-slate-900">Enrichment Batch History &amp; Freshness</h4>
            {analytics.recent_batches.length === 0 ? (
              <p className="text-slate-500">No enrichment batches staged yet.</p>
            ) : (
              <div className="space-y-1.5 max-h-28 overflow-y-auto">
                {analytics.recent_batches.map((b) => (
                  <div key={b.id} className="flex flex-wrap items-center justify-between gap-2 text-[11px] border-b border-stone-200/70 pb-1">
                    <span className="font-semibold text-slate-800">{b.source_name}</span>
                    <span className="font-mono text-emerald-800">{b.status} ({b.created_at.slice(0, 10)})</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Trusted Source Assessment Registry */}
      <div className="bg-white border border-stone-200 rounded-2xl shadow-sm p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-stone-200">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck size={16} className="text-emerald-700" />
              Audited Geospatial &amp; Market Data Source Registry ({filteredSources.length})
            </h3>
            <p className="text-[11px] text-slate-600">
              Verified ownership, coordinate availability, licensing, and documented limitations across external Indian &amp; global sources.
            </p>
          </div>
          <select
            id="source-tier-filter"
            name="source_tier_filter"
            aria-label="Filter sources by reliability tier"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="px-2.5 py-1 text-xs rounded-lg border border-stone-200 bg-white font-semibold"
          >
            <option value="">All Source Reliability Tiers</option>
            <option value="AUTHORITATIVE_GOVERNMENT_ORIGIN">Authoritative Gov Origin</option>
            <option value="OFFICIAL_PRIMARY_PRICE_SOURCE">Official Price Source (No Coords)</option>
            <option value="OFFICIAL_DIRECTORY_NO_BULK_GEO">Official Directory (No Bulk Geo)</option>
            <option value="SECONDARY_GOVERNMENT_ARCHIVE">Secondary Gov Archive</option>
            <option value="COMMUNITY_ALIAS_REFERENCE">Community Alias Reference</option>
            <option value="CENTROID_REFERENCE_ONLY">Centroid Seed Reference Only</option>
          </select>
        </div>

        <div className="border border-stone-200 rounded-xl overflow-hidden">
          <div className="max-h-72 overflow-x-auto overflow-y-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-stone-50 border-b border-stone-200 text-slate-700">
                <tr>
                  <th className="px-3 py-2">Source &amp; Owner</th>
                  <th className="px-3 py-2">Precision</th>
                  <th className="px-3 py-2">License &amp; Status</th>
                  <th className="px-3 py-2">Known Limitations</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {filteredSources.map((s) => (
                  <tr key={s.source_id} className="hover:bg-stone-50">
                    <td className="px-3 py-2">
                      <div className="font-bold text-slate-900 flex items-center gap-1.5">
                        <Globe size={12} className="text-amber-600 shrink-0" />
                        <span>{s.source_name}</span>
                      </div>
                      <div className="text-[10px] text-slate-600">{s.data_owner}</div>
                      {s.official_url.startsWith('http') ? (
                        <a
                          href={s.official_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[10px] text-teal-700 underline mt-0.5"
                        >
                          Source Link <ExternalLink size={10} />
                        </a>
                      ) : null}
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px]">{s.coordinate_precision}</td>
                    <td className="px-3 py-2">
                      <span className="font-semibold text-slate-800 block">{s.license_name}</span>
                      <span className="inline-block mt-0.5 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 text-[10px] font-bold">
                        {s.acquisition_status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-slate-600 max-w-xs">{s.known_limitations}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};

export default VerifiedGeoAnalyticsSection;
