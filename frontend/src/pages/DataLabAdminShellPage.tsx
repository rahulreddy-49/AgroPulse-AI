import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useRuntimeMetadata } from '../hooks/useRuntimeMetadata';
import { formatIndianNumber } from '../utils/formatters';
import DataUpload from '../components/DataUpload';
import { GeoEnrichmentAdminCard } from '../components/admin/GeoEnrichmentAdminCard';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, DataStateBanner, EmptyState, ErrorState, LoadingState } from '../components/ui';

export const DataLabAdminShellPage: React.FC = () => {
  const { health, modelInfo, coverage, refresh } = useRuntimeMetadata(true);
  const [modelUpdatedTick, setModelUpdatedTick] = useState(0);

  return (
    <AppShell
      title="Data Lab & Admin"
      subtitle="Live runtime metadata inspection and administrator-only CSV retraining sandbox"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Data Lab & Admin' }]}
      headerActions={
        <Button
          variant="secondary"
          size="sm"
          iconLeft={<RefreshCw size={14} />}
          onClick={() => {
            void refresh();
          }}
        >
          Refresh Metadata
        </Button>
      }
    >
      <div className="space-y-4">
        <DataStateBanner
          tone="warning"
          title="P0.1 Governance Scope: Live Runtime Inspection + Existing CSV Lab Only"
          detail="All metrics below are fetched dynamically from /health, /model-info, and /market/coverage (never hardcoded from Figma specimens). Multi-user RBAC, quality review queues, and persistent audit logs are scheduled for P0.2 / P4.1."
        />

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Card 1: /health */}
          <Card
            title="Backend Health (/health)"
            subtitle="Database connectivity and service state"
            badge={
              health.status === 'ready' && health.data ? (
                <Badge tone={health.data.database_ready ? 'verified' : 'warning'}>
                  {health.data.status}
                </Badge>
              ) : (
                <Badge tone="neutral">{health.status}</Badge>
              )
            }
          >
            {health.status === 'loading' ? (
              <LoadingState label="Querying /health..." rows={2} />
            ) : health.status === 'error' ? (
              <ErrorState message={health.error ?? 'Health endpoint unreachable'} onRetry={refresh} />
            ) : !health.data ? (
              <EmptyState title="Unavailable" description="Health contract did not return payload." />
            ) : (
              <dl className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Database Ready</dt>
                  <dd className="ap-font-mono font-bold">{String(health.data.database_ready)}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Forecast Service Ready</dt>
                  <dd className="ap-font-mono font-bold">{String(health.data.forecast_service_ready)}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Model Loaded</dt>
                  <dd className="ap-font-mono font-bold">{String(health.data.model_loaded)}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">AI Live Quotas</dt>
                  <dd className="text-[var(--ap-text-muted)] font-semibold">Unavailable (Not exposed)</dd>
                </div>
              </dl>
            )}
          </Card>

          {/* Card 2: /model-info */}
          <Card
            title="Active Artifact (/model-info)"
            subtitle="Live metadata from backend/models/metadata_v2.joblib"
            badge={
              modelInfo.status === 'ready' && modelInfo.data ? (
                <Badge tone={modelInfo.data.is_synthetic ? 'illustrative' : 'live'}>
                  v{modelInfo.data.version}
                </Badge>
              ) : (
                <Badge tone="neutral">{modelInfo.status}</Badge>
              )
            }
          >
            {modelInfo.status === 'loading' ? (
              <LoadingState label="Querying /model-info..." rows={2} />
            ) : modelInfo.status === 'error' ? (
              <ErrorState message={modelInfo.error ?? 'Model metadata unreachable'} onRetry={refresh} />
            ) : !modelInfo.data ? (
              <EmptyState title="Unavailable" description="Model metadata unavailable." />
            ) : (
              <dl className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Version</dt>
                  <dd className="ap-font-mono font-bold">v{modelInfo.data.version}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">R² / MAE</dt>
                  <dd className="ap-font-mono font-bold">
                    {Number.isFinite(modelInfo.data.r2) ? modelInfo.data.r2.toFixed(4) : 'Unavailable'} ·{' '}
                    {Number.isFinite(modelInfo.data.mae) ? modelInfo.data.mae.toFixed(2) : 'Unavailable'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Training Source</dt>
                  <dd className="ap-font-mono font-bold">{modelInfo.data.training_source}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Samples</dt>
                  <dd className="ap-font-mono font-bold">{formatIndianNumber(modelInfo.data.samples)}</dd>
                </div>
              </dl>
            )}
          </Card>

          {/* Card 3: /market/coverage */}
          <Card
            title="Market Data Coverage (/market/coverage)"
            subtitle="Read-only verified SQLite summary"
            badge={
              coverage.status === 'ready' ? (
                <Badge tone="verified">Audited Live</Badge>
              ) : (
                <Badge tone="neutral">{coverage.status}</Badge>
              )
            }
          >
            {coverage.status === 'loading' ? (
              <LoadingState label="Querying /market/coverage..." rows={2} />
            ) : coverage.status === 'error' ? (
              <ErrorState message={coverage.error ?? 'Coverage summary unreachable'} onRetry={refresh} />
            ) : !coverage.data ? (
              <EmptyState title="Unavailable" description="Coverage summary unavailable." />
            ) : (
              <dl className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Observations</dt>
                  <dd className="ap-font-mono font-bold">{formatIndianNumber(coverage.data.total_observations)}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Date Span</dt>
                  <dd className="ap-font-mono font-bold">
                    {coverage.data.earliest_arrival_date ?? 'N/A'} → {coverage.data.latest_arrival_date ?? 'N/A'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Canonical Crops Matched</dt>
                  <dd className="ap-font-mono font-bold">
                    {formatIndianNumber(coverage.data.matched_canonical_crop_ids)} /{' '}
                    {formatIndianNumber(coverage.data.distinct_raw_commodities)}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Quarantined / Rejected</dt>
                  <dd className="ap-font-mono font-bold">
                    {formatIndianNumber(coverage.data.quarantined_records)} /{' '}
                    {formatIndianNumber(coverage.data.rejected_records)}
                  </dd>
                </div>
              </dl>
            )}
          </Card>
        </div>

        {/* Preserved Administrator CSV Retraining Lab */}
        <Card
          title="Administrator CSV Model Retraining Lab"
          subtitle="Existing authenticated /upload endpoint integration (ADMIN_API_KEY cleared immediately after request)"
          badge={<Badge tone="illustrative">Admin Key Protected</Badge>}
        >
          <DataUpload
            key={modelUpdatedTick}
            onModelUpdated={() => {
              setModelUpdatedTick((t) => t + 1);
              void refresh();
            }}
          />
        </Card>

        {/* P1.6 Geospatial Verification & Enrichment Staging */}
        <GeoEnrichmentAdminCard />
      </div>
    </AppShell>
  );
};

export default DataLabAdminShellPage;
