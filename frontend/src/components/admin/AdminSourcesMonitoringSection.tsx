import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Globe2, Radio, RefreshCw } from 'lucide-react';
import {
  fetchAdminOperationalConfig,
  fetchExternalImportRuns,
  fetchExternalSourcesStatus,
} from '../../api/adminService';
import { fetchGeoSourceCatalog } from '../../api/geoService';
import type {
  AdminOperationalConfig,
  ExternalImportRunsResponse,
  ExternalSourcesStatusResponse,
} from '../../types/admin';
import type { GeoSourceCatalogItem } from '../../types/geoExplorer';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  LoadingState,
  ResponsiveTable,
  SelectControl,
} from '../ui';
import {
  badgeToneForStatus,
  classifyAdminApiError,
  formatCountOrUnavailable,
  isRequestAborted,
} from './adminConsoleHelpers';

export const AdminSourcesMonitoringSection: React.FC = () => {
  const [sourceFilter, setSourceFilter] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const [extStatus, setExtStatus] = useState<ExternalSourcesStatusResponse | null>(null);
  const [importRuns, setImportRuns] = useState<ExternalImportRunsResponse | null>(null);
  const [geoCatalog, setGeoCatalog] = useState<GeoSourceCatalogItem[]>([]);
  const [opConfig, setOpConfig] = useState<AdminOperationalConfig | null>(null);

  const [loading, setLoading] = useState(true);
  const [runsError, setRunsError] = useState<{ kind: string; message: string } | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const seqRef = useRef(0);
  const ctrlRef = useRef<AbortController | null>(null);

  const loadSourcesAndRuns = useCallback(async () => {
    ctrlRef.current?.abort();
    const controller = new AbortController();
    ctrlRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setRunsError(null);
    setStatusError(null);

    const [stRes, runsRes, geoRes, cfgRes] = await Promise.allSettled([
      fetchExternalSourcesStatus(controller.signal),
      fetchExternalImportRuns({ source_id: sourceFilter, limit, offset }, controller.signal),
      fetchGeoSourceCatalog(controller.signal),
      fetchAdminOperationalConfig(controller.signal),
    ]);

    if (reqSeq !== seqRef.current || controller.signal.aborted) return;

    if (stRes.status === 'fulfilled') {
      setExtStatus(stRes.value);
    } else if (!isRequestAborted(stRes.reason, controller.signal)) {
      setStatusError(classifyAdminApiError(stRes.reason, 'Failed to load external source status').message);
    }

    if (runsRes.status === 'fulfilled') {
      setImportRuns(runsRes.value);
    } else if (!isRequestAborted(runsRes.reason, controller.signal)) {
      const classified = classifyAdminApiError(runsRes.reason, 'Failed to load external import runs');
      setRunsError({ kind: classified.kind, message: classified.message });
    }

    if (geoRes.status === 'fulfilled') {
      setGeoCatalog(geoRes.value.sources || []);
    }

    if (cfgRes.status === 'fulfilled') {
      setOpConfig(cfgRes.value);
    }

    setLoading(false);
  }, [offset, sourceFilter]);

  useEffect(() => {
    void loadSourcesAndRuns();
    return () => {
      seqRef.current += 1;
      ctrlRef.current?.abort();
    };
  }, [loadSourcesAndRuns]);

  const canPrev = offset > 0;
  const canNext = Boolean(importRuns && offset + importRuns.limit < importRuns.total);

  return (
    <div className="space-y-4">
      <DataStateBanner
        tone="info"
        title="Read-Only Source Readiness & Import Monitoring"
        detail="Monitors /external/sources/status, /external/import-runs (EC Cereals, World Bank Pink Sheet, NASA POWER), /geo/sources/catalog, and /admin/config/operational. No import triggers or secret credentials are exposed in Workstream 2. Note: AGMARKNET data.gov.in run totals are summarized in Overview; /external/import-runs covers Phase 3D.2 external sources."
        action={
          <Button
            variant="secondary"
            size="sm"
            iconLeft={<RefreshCw size={14} />}
            onClick={loadSourcesAndRuns}
            disabled={loading}
          >
            Refresh Sources
          </Button>
        }
      />

      {/* Provider & Integration Readiness Cards */}
      {opConfig ? (
        <Card
          title="Provider Configuration & Availability States"
          subtitle="Explicit CONFIGURED / NOT_CONFIGURED / UNAVAILABLE telemetry (zero secrets exposed)"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex items-center justify-between gap-2">
              <span className="font-semibold">data.gov.in API Key</span>
              <Badge tone={badgeToneForStatus(opConfig.data_gov_api_status)}>
                {opConfig.data_gov_api_status}
              </Badge>
            </div>
            <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex items-center justify-between gap-2">
              <span className="font-semibold">Background Scheduler</span>
              <Badge tone={badgeToneForStatus(opConfig.external_integrations.background_scheduler)}>
                {opConfig.external_integrations.background_scheduler}
              </Badge>
            </div>
            <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex items-center justify-between gap-2">
              <span className="font-semibold">FAOSTAT Feed</span>
              <Badge tone={badgeToneForStatus(opConfig.external_integrations.faostat)}>
                {opConfig.external_integrations.faostat}
              </Badge>
            </div>
            <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex items-center justify-between gap-2">
              <span className="font-semibold">e-NAM Live Settlement</span>
              <Badge tone={badgeToneForStatus(opConfig.external_integrations.enam_live_settlement)}>
                {opConfig.external_integrations.enam_live_settlement}
              </Badge>
            </div>
          </div>
        </Card>
      ) : null}

      {/* External Dataset Status Summary (/external/sources/status) */}
      <Card
        title="External Benchmark & Climate Datasets (/external/sources/status)"
        subtitle="Verified international benchmarks and gridded NASA POWER daily climatology"
        badge={<Badge tone="verified">Verified External</Badge>}
      >
        {loading && !extStatus ? (
          <LoadingState label="Querying /external/sources/status..." rows={3} />
        ) : statusError ? (
          <ErrorState message={statusError} onRetry={loadSourcesAndRuns} />
        ) : !extStatus ? (
          <EmptyState title="Unavailable" description="External source status returned no data." />
        ) : (
          <div className="space-y-4">
            <ResponsiveTable caption="International benchmark source coverage">
              <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                <tr>
                  <th scope="col" className="px-3 py-2 font-semibold">Source ID</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Unit</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Observations</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Mapped / Unmapped</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Date Span</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                {extStatus.international_benchmarks.map((b, idx) => (
                  <tr key={`${b.source_id}-${b.currency}-${idx}`}>
                    <td className="px-3 py-2 ap-font-mono font-bold text-[var(--ap-text-primary)]">
                      {b.source_id}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <Badge tone="info">
                        {b.currency}/{b.measurement_unit}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 ap-font-mono font-bold">
                      {formatCountOrUnavailable(b.observations)}
                    </td>
                    <td className="px-3 py-2 ap-font-mono">
                      {formatCountOrUnavailable(b.mapped_rows)} / {formatCountOrUnavailable(b.unmapped_rows)}
                    </td>
                    <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                      {b.earliest_date ?? 'N/A'} → {b.latest_date ?? 'N/A'}
                    </td>
                  </tr>
                ))}
                {extStatus.weather_daily_observations.map((w) => (
                  <tr key={w.source_id}>
                    <td className="px-3 py-2 ap-font-mono font-bold text-[var(--ap-text-primary)]">
                      {w.source_id}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <Badge tone="verified">Gridded Climate ({w.distinct_parameters} params)</Badge>
                    </td>
                    <td className="px-3 py-2 ap-font-mono font-bold">
                      {formatCountOrUnavailable(w.observations)} ({formatCountOrUnavailable(w.distinct_markets)} mandis)
                    </td>
                    <td className="px-3 py-2 text-[var(--ap-text-muted)]">
                      Direct Station: {String(extStatus.nasa_power_provenance?.is_direct_station_measurement ?? false)}
                    </td>
                    <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                      {w.earliest_date ?? 'N/A'} → {w.latest_date ?? 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>

            {extStatus.watermarks.length > 0 ? (
              <div className="flex flex-wrap gap-1.5 text-xs">
                {extStatus.watermarks.slice(0, 12).map((wm, idx) => (
                  <Badge key={`${wm.source_id}-${wm.partition_key}-${idx}`} tone="neutral">
                    <Radio size={10} />
                    {wm.source_id} ({wm.partition_key}): {String(wm.last_completed_date ?? 'N/A')}
                  </Badge>
                ))}
              </div>
            ) : null}
          </div>
        )}
      </Card>

      {/* External Import Runs (/external/import-runs) */}
      <Card
        title="External Ingestion Run History (/external/import-runs)"
        subtitle="Paginated read-only audit of EC, World Bank, and NASA POWER ingestion jobs"
        headerActions={
          <SelectControl
            id="admin-import-runs-source"
            label="Filter Source"
            value={sourceFilter}
            options={[
              { value: '', label: 'All External Sources' },
              { value: 'global_ec_agrifood_cereal_prices', label: 'EC Agri-Food Cereals' },
              { value: 'global_worldbank_pink_sheet', label: 'World Bank Pink Sheet' },
              { value: 'climate_nasa_power_agroclimatology', label: 'NASA POWER Agroclimatology' },
            ]}
            onChange={(e) => {
              setSourceFilter(e.target.value);
              setOffset(0);
            }}
          />
        }
      >
        {loading && !importRuns ? (
          <LoadingState label="Querying /external/import-runs..." rows={4} />
        ) : runsError ? (
          <ErrorState
            title={
              runsError.kind === 'forbidden'
                ? 'Permission Denied (ADMIN_INGEST_SOURCE Required)'
                : 'Unable to Load External Import Runs'
            }
            message={runsError.message}
            onRetry={runsError.kind === 'forbidden' ? undefined : loadSourcesAndRuns}
          />
        ) : !importRuns || importRuns.items.length === 0 ? (
          <EmptyState
            title="No External Import Runs Recorded"
            description="No external ingestion run records match the current source filter."
          />
        ) : (
          <div className="space-y-3">
            <ResponsiveTable caption="External source import runs">
              <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                <tr>
                  <th scope="col" className="px-3 py-2 font-semibold">Source</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Status</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Counts (Fetch / Accept / Insert / Rej / Quar)</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Window &amp; Timestamps</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Error Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                {importRuns.items.map((run) => (
                  <tr key={run.id}>
                    <td className="px-3 py-2">
                      <div className="font-semibold text-[var(--ap-text-primary)]">{run.source_name}</div>
                      <div className="ap-font-mono text-[11px] text-[var(--ap-text-muted)]">{run.source_dataset_id}</div>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <Badge tone={badgeToneForStatus(run.status)}>{run.status}</Badge>
                    </td>
                    <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                      {run.fetched_count} / {run.accepted_count} / {run.inserted_count} / {run.rejected_count} /{' '}
                      {run.quarantined_count}
                    </td>
                    <td className="px-3 py-2 text-[11px] text-[var(--ap-text-secondary)]">
                      <div>Started: {run.started_at}</div>
                      <div>Finished: {run.finished_at ?? 'In progress / N/A'}</div>
                    </td>
                    <td className="px-3 py-2 text-[var(--ap-text-secondary)] max-w-[16rem] break-words">
                      {run.error_message || 'None'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-secondary)]">
              <span>
                Showing{' '}
                <strong className="ap-font-mono">
                  {offset + 1}–{Math.min(offset + importRuns.limit, importRuns.total)}
                </strong>{' '}
                of <strong className="ap-font-mono">{formatCountOrUnavailable(importRuns.total)}</strong> runs
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  iconLeft={<ChevronLeft size={14} />}
                  disabled={!canPrev}
                  onClick={() => setOffset((o) => Math.max(0, o - limit))}
                >
                  Prev
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!canNext}
                  onClick={() => setOffset((o) => o + limit)}
                >
                  <span className="inline-flex items-center gap-1">
                    Next <ChevronRight size={14} />
                  </span>
                </Button>
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* Geospatial Source Catalog (/geo/sources/catalog) */}
      <Card
        title="Geospatial Source Catalog (/geo/sources/catalog)"
        subtitle="Authoritative boundary and mandi geodata provenance, licensing, and freshness"
        badge={
          <Badge tone="info">
            <Globe2 size={11} />
            {geoCatalog.length} Catalog Sources
          </Badge>
        }
      >
        {geoCatalog.length === 0 ? (
          <EmptyState
            title="No Geospatial Sources Returned"
            description="The geospatial source catalog returned zero records."
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {geoCatalog.map((src) => (
              <div
                key={src.source_id}
                className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-2 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="font-bold text-[var(--ap-text-primary)] break-words">{src.source_name}</div>
                    <div className="text-[11px] text-[var(--ap-text-muted)]">{src.data_owner}</div>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <Badge tone={badgeToneForStatus(src.freshness_status)}>
                      {src.freshness_status ?? 'UNKNOWN'}
                    </Badge>
                    <Badge tone="neutral">{src.acquisition_status}</Badge>
                  </div>
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[var(--ap-text-secondary)]">
                  <span>
                    Verified Markets:{' '}
                    <strong className="ap-font-mono">{formatCountOrUnavailable(src.verified_market_count)}</strong>
                  </span>
                  <span>
                    Tier: <strong>{src.reliability_tier}</strong>
                  </span>
                  <span>
                    License: <strong>{src.license_name}</strong>
                  </span>
                </div>
                <div className="text-[11px] text-[var(--ap-text-muted)] break-words">
                  Last Verified: {src.last_successful_verification_at ?? 'Never'} · Limitations: {src.known_limitations}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};

export default AdminSourcesMonitoringSection;
