import React, { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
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

type StateViewMode = 'verified_states' | 'top15' | 'p17_pilot';
const PILOT_STATES_SET = new Set(['telangana', 'karnataka', 'gujarat', 'punjab']);

const FRESHNESS_STYLE: Record<string, string> = {
  CURRENT: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  AGING: 'bg-amber-50 text-amber-900 border-amber-300',
  STALE: 'bg-rose-50 text-rose-800 border-rose-200',
  UNAVAILABLE: 'bg-stone-100 text-slate-700 border-stone-300',
  UNKNOWN: 'bg-slate-100 text-slate-700 border-slate-300',
};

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
  const [stateViewMode, setStateViewMode] = useState<StateViewMode>('verified_states');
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
    if (stateViewMode === 'p17_pilot') {
      const pilot = analytics.state_coverage_series.filter((s) => PILOT_STATES_SET.has(s.state.toLowerCase()));
      return pilot.length > 0 ? pilot : analytics.state_coverage_series.slice(0, 12);
    }
    if (stateViewMode === 'verified_states') {
      const withVerified = analytics.state_coverage_series.filter((s) => s.verified_points > 0);
      return withVerified.length > 0 ? withVerified : analytics.state_coverage_series.slice(0, 15);
    }
    return analytics.state_coverage_series.slice(0, 15);
  }, [analytics, stateViewMode]);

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
          <div className="flex flex-wrap gap-2">
            <select
              id="state-chart-scope"
              name="state_chart_scope"
              aria-label="Filter state coverage chart scope"
              value={stateViewMode}
              onChange={(e) => setStateViewMode(e.target.value as StateViewMode)}
              className="px-3 py-1.5 rounded-lg border border-stone-200 bg-stone-50 text-xs font-semibold text-slate-800 cursor-pointer"
            >
              <option value="verified_states">States With Verified Points</option>
              <option value="top15">Top 15 Canonical States</option>
              <option value="p17_pilot">P1.7 4-State Pilot Baseline</option>
            </select>
          </div>
        </div>

        {/* Distinct India-Only vs Platform-Total Coverage Summary Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-xl border border-emerald-200 bg-emerald-50/70">
            <div className="text-[10px] font-bold uppercase text-emerald-800">India-Only Verified Coverage</div>
            <div className="text-lg font-extrabold text-emerald-950">
              {analytics.coverage_summary.india_agmarknet_coverage.verified_point_count.toLocaleString()} / {analytics.coverage_summary.india_agmarknet_coverage.total_markets.toLocaleString()} (
              {analytics.coverage_summary.verified_india_coverage_pct ??
                analytics.coverage_summary.india_agmarknet_coverage.verified_india_coverage_pct ??
                Number((analytics.coverage_summary.india_agmarknet_coverage.verified_point_count / Math.max(1, analytics.coverage_summary.india_agmarknet_coverage.total_markets)) * 100).toFixed(2)}%)
            </div>
            <div className="text-[10px] text-emerald-800">Excludes 34 non-India seed hubs cleanly</div>
          </div>
          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50">
            <div className="text-[10px] font-bold uppercase text-slate-600">Total Platform Coverage</div>
            <div className="text-lg font-extrabold text-slate-900">
              {analytics.coverage_summary.verified_point_count.toLocaleString()} / {analytics.coverage_summary.total_markets.toLocaleString()} ({analytics.coverage_summary.verified_point_pct}%)
            </div>
            <div className="text-[10px] text-slate-600">Includes India mandis + 34 global hub references</div>
          </div>
          <div className="p-3 rounded-xl border border-amber-200 bg-amber-50/70">
            <div className="text-[10px] font-bold uppercase text-amber-900">Unverified &amp; Review Backlog</div>
            <div className="text-lg font-extrabold text-amber-950">
              {analytics.coverage_summary.unverified_centroid_count.toLocaleString()} centroids · {analytics.review_resolution_series.find((r) => r.status === 'PENDING')?.count?.toLocaleString() ?? '0'} pending reviews
            </div>
            <div className="text-[10px] text-amber-900">Strict 1:1 polygon gate keeps unverified centroids off pins</div>
          </div>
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

        {/* Chart 3 & 4: Milestone Coverage Progression + Geometry Rejection Breakdown */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50/60 space-y-2">
            <div>
              <h4 className="text-xs font-bold text-slate-900">
                Milestone Verified Market Coverage Progression
              </h4>
              <p className="text-[10px] text-slate-500">
                Unit: cumulative verified facility points from approved batches (Baseline {'->'} P1.7 {'->'} Cohort A {'->'} Cohort B)
              </p>
            </div>
            <div className="h-52 w-full" aria-label="Milestone Verification Progression Chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={analytics.milestone_coverage_progression || []} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.35} />
                  <XAxis dataKey="step" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(val: any) => [`${Number(val).toLocaleString()} verified pins`, 'Cumulative']} />
                  <Area type="monotone" dataKey="verified_points" name="Cumulative Verified Pins" stroke="#059669" fill="#10b981" fillOpacity={0.22} strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="p-3 rounded-xl border border-stone-200 bg-stone-50/60 space-y-2">
            <div>
              <h4 className="text-xs font-bold text-slate-900">
                Geometry Rejection &amp; Conflict Cause Breakdown
              </h4>
              <p className="text-[10px] text-slate-500">
                Unit: review queue items vs affected canonical markets
              </p>
            </div>
            {analytics.rejection_breakdown_series && analytics.rejection_breakdown_series.length > 0 ? (
              <div className="h-52 w-full" aria-label="Geometry Rejection Breakdown Chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.rejection_breakdown_series} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.35} />
                    <XAxis dataKey="category" tick={{ fontSize: 9 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="queue_items" name="Queue Items" fill="#d97706" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="affected_canonical_markets" name="Canonical Markets" fill="#dc2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-52 flex items-center justify-center text-xs text-slate-500">
                No geometry rejection items currently queued.
              </div>
            )}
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
                  <th className="px-3 py-2">Freshness &amp; Verified</th>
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
                    <td className="px-3 py-2 text-[10px] space-y-0.5">
                      <div>
                        <span className={`inline-block px-1.5 py-0.5 rounded border font-bold ${FRESHNESS_STYLE[s.freshness_status || 'UNKNOWN'] || FRESHNESS_STYLE.UNKNOWN}`}>
                          {s.freshness_status || 'UNKNOWN'}
                        </span>
                      </div>
                      <div>Pub: <span className="font-mono">{s.source_publication_date || s.last_updated_date || 'N/A'}</span></div>
                      <div>Acq: <span className="font-mono">{s.last_acquisition_at ? s.last_acquisition_at.slice(0, 10) : 'None'}</span></div>
                      <div>Verif: <span className="font-mono">{s.last_successful_verification_at ? s.last_successful_verification_at.slice(0, 10) : 'None'}</span> · <strong>{s.verified_market_count ?? 0}</strong> pins</div>
                    </td>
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
