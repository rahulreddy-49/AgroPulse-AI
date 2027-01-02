import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  Database,
  FileWarning,
  Layers,
  MapPinned,
  RefreshCw,
  ShieldCheck,
  Users,
} from 'lucide-react';
import {
  fetchAdminGovernanceOverview,
  fetchAdminOperationalConfig,
} from '../../api/adminService';
import type {
  HealthStatusResult,
  MarketCoverageSummaryResult,
} from '../../api/runtimeMetadata';
import type { ModelInfoResult } from '../../api/service';
import type {
  AdminGovernanceOverview,
  AdminOperationalConfig,
} from '../../types/admin';
import { formatIndianNumber } from '../../utils/formatters';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  DomainStatusBadge,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  RadialProgressRing,
} from '../ui';
import {
  badgeToneForSnapshotStatus,
  badgeToneForStatus,
  classifyAdminApiError,
  formatAuditTimestamp,
  formatCountOrUnavailable,
  formatFloatOrUnavailable,
  formatSnapshotFreshness,
  isRequestAborted,
} from './adminConsoleHelpers';

export interface AdminOverviewSectionProps {
  runtimeHealth: { status: string; data: HealthStatusResult | null; error: string | null };
  runtimeModelInfo: { status: string; data: ModelInfoResult | null; error: string | null };
  runtimeCoverage: { status: string; data: MarketCoverageSummaryResult | null; error: string | null };
  runtimeLastFetchedAt: string | null;
  onRefreshRuntime: () => Promise<void> | void;
}

export const AdminOverviewSection: React.FC<AdminOverviewSectionProps> = ({
  runtimeHealth,
  runtimeModelInfo,
  runtimeCoverage,
  runtimeLastFetchedAt,
  onRefreshRuntime,
}) => {
  const [overview, setOverview] = useState<AdminGovernanceOverview | null>(null);
  const [opConfig, setOpConfig] = useState<AdminOperationalConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<string | null>(null);
  const seqRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const loadOverview = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setError(null);
    try {
      const [ovRes, cfgRes] = await Promise.all([
        fetchAdminGovernanceOverview(controller.signal),
        fetchAdminOperationalConfig(controller.signal),
      ]);
      if (reqSeq !== seqRef.current || controller.signal.aborted) return;
      setOverview(ovRes);
      setOpConfig(cfgRes);
      setLastRefreshedAt(new Date().toISOString());
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== seqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load governance overview');
      setError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === seqRef.current && !controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadOverview();
    return () => {
      seqRef.current += 1;
      controllerRef.current?.abort();
    };
  }, [loadOverview]);

  const handleRefreshAll = () => {
    void Promise.all([loadOverview(), onRefreshRuntime()]);
  };

  const readiness = opConfig ?? overview?.service_readiness ?? null;

  const modelR2Pct =
    typeof overview?.model_summary?.r2 === 'number' && Number.isFinite(overview.model_summary.r2)
      ? Math.max(0, Math.min(100, overview.model_summary.r2 * 100))
      : null;

  const marketSummary = overview?.market_data_summary;
  const totalObsCount =
    marketSummary?.available && typeof marketSummary.total_observations === 'number'
      ? marketSummary.total_observations
      : null;
  const quarantinedCount =
    marketSummary?.available && typeof marketSummary.quarantined_records === 'number'
      ? marketSummary.quarantined_records
      : 0;
  const rejectedCount =
    marketSummary?.available && typeof marketSummary.rejected_records === 'number'
      ? marketSummary.rejected_records
      : 0;
  const totalProcessedRecords =
    totalObsCount !== null ? totalObsCount + quarantinedCount + rejectedCount : null;
  const cleanAcceptancePct =
    totalObsCount !== null && totalProcessedRecords !== null && totalProcessedRecords > 0
      ? Math.max(0, Math.min(100, (totalObsCount / totalProcessedRecords) * 100))
      : null;

  const pendingReviewCount =
    overview?.geospatial_governance?.review_queue_by_status?.PENDING ?? null;

  return (
    <div className="space-y-4 min-w-0 w-full max-w-full">
      <DataStateBanner
        tone="info"
        title="Governance Overview & Runtime Inspection"
        detail="Aggregates verified backend summaries from /admin/governance/overview, /admin/config/operational, /health, /model-info, and /market/coverage. Configured provider states do not guarantee live upstream availability; use the Users & Access and Audit Logs tabs for RBAC and security event inspection."
        action={
          <Button
            variant="secondary"
            size="sm"
            iconLeft={<RefreshCw size={14} />}
            onClick={handleRefreshAll}
            disabled={loading}
          >
            Refresh Overview
          </Button>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-muted)] px-1">
        <span>
          Overview Last Refreshed:{' '}
          <strong className="ap-font-mono text-[var(--ap-text-primary)]">
            {lastRefreshedAt ? new Date(lastRefreshedAt).toLocaleString('en-IN') : 'Not yet loaded'}
          </strong>
        </span>
        <span>
          Runtime Metadata Last Refreshed:{' '}
          <strong className="ap-font-mono text-[var(--ap-text-primary)]">
            {runtimeLastFetchedAt ? new Date(runtimeLastFetchedAt).toLocaleString('en-IN') : 'Pending'}
          </strong>
        </span>
      </div>

      {loading ? (
        <LoadingState label="Querying /admin/governance/overview and /admin/config/operational..." rows={4} />
      ) : error ? (
        <ErrorState
          title={
            error.kind === 'forbidden'
              ? 'Permission Denied (ADMIN_SECURITY_MANAGE Required)'
              : 'Unable to Load Governance Overview'
          }
          message={error.message}
          onRetry={error.kind === 'forbidden' ? undefined : loadOverview}
        />
      ) : !overview ? (
        <EmptyState
          title="Governance Overview Unavailable"
          description="The governance overview endpoint returned an empty response."
          action={
            <Button variant="secondary" size="sm" onClick={loadOverview}>
              Retry
            </Button>
          }
        />
      ) : (
        <>
          {/* KPI Summary Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 min-w-0">
            <KpiCard
              title="Registered Users"
              value={formatCountOrUnavailable(overview.users_summary?.total)}
              caption={`Active: ${formatCountOrUnavailable(overview.users_summary?.active)}`}
              provenance={{ label: 'App DB', tone: 'verified' }}
              icon={<Users size={16} />}
              tone="teal"
            />
            <KpiCard
              title="Audit Log Events"
              value={formatCountOrUnavailable(overview.audit_summary?.total_events)}
              caption={`Denied: ${formatCountOrUnavailable(overview.audit_summary?.denied_events)} · Failed: ${formatCountOrUnavailable(overview.audit_summary?.failed_events)}`}
              provenance={{ label: 'Summary Only', tone: 'info' }}
              icon={<ShieldCheck size={16} />}
              tone="blue"
            />
            <KpiCard
              title="Market Observations"
              value={
                overview.market_data_summary?.available
                  ? formatCountOrUnavailable(overview.market_data_summary.total_observations)
                  : 'Unavailable'
              }
              caption={
                overview.market_data_summary?.available
                  ? `${overview.market_data_summary.earliest_arrival_date ?? 'N/A'} → ${overview.market_data_summary.latest_arrival_date ?? 'N/A'}`
                  : 'Market SQLite DB unavailable'
              }
              provenance={{
                label: overview.market_data_summary?.available ? 'SQLite Read-Only' : 'Unavailable',
                tone: overview.market_data_summary?.available ? 'verified' : 'blocked',
              }}
              icon={<Database size={16} />}
              tone="teal"
            />
            <KpiCard
              title="Quality Quarantine / Reject"
              value={
                overview.market_data_summary?.available
                  ? `${formatCountOrUnavailable(overview.market_data_summary.quarantined_records)} / ${formatCountOrUnavailable(overview.market_data_summary.rejected_records)}`
                  : 'Unavailable'
              }
              caption={`Ingestion Runs: ${formatCountOrUnavailable(overview.market_data_summary?.ingestion_runs)}`}
              provenance={{ label: 'AGMARKNET Audit', tone: 'warning' }}
              icon={<FileWarning size={16} />}
              tone="orange"
            />
          </div>

          {/* Reference 05 Executive Quality Gauges & Runtime Source Status */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-12 gap-4 min-w-0">
            <Card
              className="xl:col-span-4"
              title="Historical Ingestion Acceptance"
              subtitle="Accepted SQLite rows vs (accepted + quarantined + rejected)"
              badge={
                <Badge tone={cleanAcceptancePct !== null ? 'verified' : 'warning'}>
                  {cleanAcceptancePct !== null ? 'Audited SQLite Ratio' : 'Unavailable'}
                </Badge>
              }
            >
              <div className="flex flex-wrap items-center gap-4">
                <RadialProgressRing
                  value={cleanAcceptancePct}
                  max={100}
                  variant="semicircle"
                  color="teal"
                  size={136}
                  label="Acceptance Share"
                  sublabel={
                    totalProcessedRecords !== null
                      ? `${formatIndianNumber(totalProcessedRecords, 0)} processed`
                      : 'Market DB unavailable'
                  }
                />
                <div className="min-w-0 flex-1 space-y-1.5 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Accepted Obs</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(totalObsCount)}</strong>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Quarantined</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(marketSummary?.quarantined_records)}</strong>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Rejected</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(marketSummary?.rejected_records)}</strong>
                  </div>
                  <div className="flex justify-between gap-2 pt-1 border-t border-[var(--ap-border-subtle)]">
                    <span className="text-[var(--ap-text-muted)]">Denominator</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(totalProcessedRecords)}</strong>
                  </div>
                </div>
              </div>
            </Card>

            <Card
              className="xl:col-span-4"
              title="Legacy Model Static Holdout R²"
              subtitle="Historical artifact fit (metadata_v2.joblib) — not live accuracy"
              badge={
                <Badge tone={overview.model_summary?.is_synthetic ? 'illustrative' : 'live'}>
                  v{overview.model_summary?.version ?? 'Unavailable'}
                </Badge>
              }
            >
              <div className="flex flex-wrap items-center gap-4">
                <RadialProgressRing
                  value={modelR2Pct}
                  max={100}
                  variant="semicircle"
                  color="gold"
                  size={136}
                  label="Holdout R²"
                  sublabel={`MAE ${formatFloatOrUnavailable(overview.model_summary?.mae, 2)} · Static`}
                />
                <div className="min-w-0 flex-1 space-y-1.5 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Artifact Holdout R²</span>
                    <strong className="ap-font-mono">{formatFloatOrUnavailable(overview.model_summary?.r2, 4)}</strong>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Training Samples</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(overview.model_summary?.samples)}</strong>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">P1.9 Pending</span>
                    <strong className="ap-font-mono">{formatCountOrUnavailable(pendingReviewCount)}</strong>
                  </div>
                </div>
              </div>
            </Card>

            <Card
              className="md:col-span-2 xl:col-span-4"
              title="System & Source Posture"
              subtitle="Live runtime connectivity & configuration state"
              badge={<Badge tone="info">Live Checks</Badge>}
            >
              <div className="space-y-2.5 text-xs">
                <div className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2">
                  <span className="font-semibold text-[var(--ap-text-secondary)]">Market &amp; App DB (/health)</span>
                  {runtimeHealth.status === 'loading' || runtimeHealth.status === 'idle' ? (
                    <Badge tone="neutral">Checking...</Badge>
                  ) : (
                    <DomainStatusBadge
                      status={runtimeHealth.data?.database_ready ? 'available' : 'unavailable'}
                      label={runtimeHealth.data?.database_ready ? 'Available' : 'Unavailable'}
                    />
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2">
                  <span className="font-semibold text-[var(--ap-text-secondary)]">AI Providers (Groq/Gemini)</span>
                  <DomainStatusBadge
                    status={
                      readiness?.ai_providers?.groq?.status === 'CONFIGURED' ||
                      readiness?.ai_providers?.gemini?.status === 'CONFIGURED'
                        ? 'configured'
                        : 'not_configured'
                    }
                  />
                </div>
                <div className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-[var(--ap-text-secondary)]">SQLite Integrity Snapshot</div>
                    <div className="text-[11px] text-[var(--ap-text-muted)]">
                      {formatSnapshotFreshness(overview.db_reliability_snapshot)}
                      {overview.db_reliability_snapshot?.last_succeeded_at
                        ? ` · ${formatAuditTimestamp(overview.db_reliability_snapshot.last_succeeded_at)}`
                        : ''}
                    </div>
                  </div>
                  <div className="shrink-0 whitespace-nowrap">
                    <Badge tone={badgeToneForSnapshotStatus(overview.db_reliability_snapshot?.status)}>
                      {overview.db_reliability_snapshot?.status ?? 'NOT_CHECKED'}
                    </Badge>
                  </div>
                </div>
                <div className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2">
                  <span className="font-semibold text-[var(--ap-text-secondary)]">Audit Security Events</span>
                  <span className="ap-font-mono font-bold text-[var(--ap-text-primary)]">
                    {formatCountOrUnavailable(overview.audit_summary?.total_events)} logged
                  </span>
                </div>
              </div>
            </Card>
          </div>

          {/* Role Distribution, Geo Backlog & Model Summary */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 min-w-0">
            <Card
              title="Account Role Distribution"
              subtitle="Read-only summary counts from users table (manage roles in Users & Access)"
              badge={<Badge tone="info">7-Role RBAC</Badge>}
            >
              {Object.keys(overview.users_summary?.by_role ?? {}).length === 0 ? (
                <EmptyState title="No Role Records" description="No user role counts were returned." />
              ) : (
                <dl className="space-y-2 text-xs">
                  {Object.entries(overview.users_summary.by_role).map(([role, count]) => (
                    <div
                      key={role}
                      className="flex items-center justify-between gap-2 border-b border-[var(--ap-border-subtle)] pb-1.5 last:border-b-0 last:pb-0"
                    >
                      <dt className="font-semibold text-[var(--ap-text-secondary)] break-all">{role}</dt>
                      <dd className="ap-font-mono font-bold text-[var(--ap-text-primary)]">
                        {formatCountOrUnavailable(count)}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
            </Card>

            <Card
              title="Geospatial Governance Backlog"
              subtitle="P1.9 review queue & enrichment batch counts"
              badge={<Badge tone="verified">Audit Logged</Badge>}
            >
              <div className="space-y-3 text-xs">
                <div>
                  <div className="flex items-center gap-1.5 font-bold text-[var(--ap-text-primary)] mb-1.5">
                    <MapPinned size={13} className="text-[var(--ap-accent-teal)]" />
                    <span>Identity Review Queue</span>
                  </div>
                  {Object.keys(overview.geospatial_governance?.review_queue_by_status ?? {}).length === 0 ? (
                    <p className="text-[var(--ap-text-muted)]">No review queue items returned.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(overview.geospatial_governance.review_queue_by_status).map(
                        ([st, cnt]) => (
                          <Badge key={st} tone={badgeToneForStatus(st)}>
                            {st}: {formatCountOrUnavailable(cnt)}
                          </Badge>
                        )
                      )}
                    </div>
                  )}
                </div>

                <div className="pt-2 border-t border-[var(--ap-border-subtle)]">
                  <div className="flex items-center gap-1.5 font-bold text-[var(--ap-text-primary)] mb-1.5">
                    <Layers size={13} className="text-[var(--ap-accent-blue)]" />
                    <span>Enrichment Batches</span>
                  </div>
                  {Object.keys(overview.geospatial_governance?.enrichment_batches_by_status ?? {}).length === 0 ? (
                    <p className="text-[var(--ap-text-muted)]">No enrichment batches recorded.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(overview.geospatial_governance.enrichment_batches_by_status).map(
                        ([st, cnt]) => (
                          <Badge key={st} tone={badgeToneForStatus(st)}>
                            {st}: {formatCountOrUnavailable(cnt)}
                          </Badge>
                        )
                      )}
                    </div>
                  )}
                </div>
              </div>
            </Card>

            <Card
              title="Model & Statistical Summary"
              subtitle="Live artifact & walk-forward coverage reported by backend"
              badge={
                <Badge tone={overview.model_summary?.is_synthetic ? 'illustrative' : 'live'}>
                  v{overview.model_summary?.version ?? 'Unavailable'}
                </Badge>
              }
            >
              <dl className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Holdout R² / MAE</dt>
                  <dd className="ap-font-mono font-bold">
                    {formatFloatOrUnavailable(overview.model_summary?.r2, 4)} ·{' '}
                    {formatFloatOrUnavailable(overview.model_summary?.mae, 2)}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Training Source</dt>
                  <dd className="ap-font-mono font-bold break-all">
                    {overview.model_summary?.training_source || 'Unavailable'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Training Samples</dt>
                  <dd className="ap-font-mono font-bold">
                    {formatCountOrUnavailable(overview.model_summary?.samples)}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ap-text-muted)]">Statistical Series Coverage</dt>
                  <dd className="ap-font-mono font-bold">
                    {typeof overview.model_summary?.statistical_forecast_coverage?.total_series === 'number'
                      ? `${formatIndianNumber(overview.model_summary.statistical_forecast_coverage.total_series, 0)} series`
                      : overview.model_summary?.statistical_forecast_coverage?.available === false
                      ? 'Unavailable'
                      : 'Exposed in /forecasts'}
                  </dd>
                </div>
              </dl>
            </Card>
          </div>

          {/* Operational Readiness Indicators */}
          {readiness ? (
            <Card
              title="Verified Operational Readiness (/admin/config/operational)"
              subtitle="Configuration indicators only — CONFIGURED does not imply live provider availability or quota"
              badge={
                <Badge tone={readiness.config_valid ? 'verified' : 'warning'}>
                  ENV: {readiness.env}
                </Badge>
              }
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 text-xs min-w-0">
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5">
                  <div className="font-bold text-[var(--ap-text-primary)]">Core Security Keys</div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Admin Key</span>
                    <Badge tone={badgeToneForStatus(readiness.admin_api_key_status)}>
                      {readiness.admin_api_key_status}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">JWT Key</span>
                    <Badge tone={badgeToneForStatus(readiness.jwt_signing_key_status)}>
                      {readiness.jwt_signing_key_status}
                    </Badge>
                  </div>
                </div>

                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5">
                  <div className="font-bold text-[var(--ap-text-primary)]">Rate Limiter Scope</div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Backend</span>
                    <span className="ap-font-mono font-bold">{readiness.rate_limiter.backend}</span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Scope</span>
                    <Badge tone={readiness.rate_limiter.shared ? 'verified' : 'warning'}>
                      {readiness.rate_limiter.scope}
                    </Badge>
                  </div>
                </div>

                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5">
                  <div className="font-bold text-[var(--ap-text-primary)]">AI Providers</div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Groq</span>
                    <Badge tone={badgeToneForStatus(readiness.ai_providers.groq.status)}>
                      {readiness.ai_providers.groq.status}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Gemini</span>
                    <Badge tone={badgeToneForStatus(readiness.ai_providers.gemini.status)}>
                      {readiness.ai_providers.gemini.status}
                    </Badge>
                  </div>
                  <div className="text-[11px] text-[var(--ap-text-muted)]">
                    Live Quota: <strong className="ap-font-mono">{readiness.ai_providers.groq.quota_telemetry}</strong>
                  </div>
                </div>

                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5">
                  <div className="font-bold text-[var(--ap-text-primary)]">External Services</div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">data.gov.in</span>
                    <Badge tone={badgeToneForStatus(readiness.data_gov_api_status)}>
                      {readiness.data_gov_api_status}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">Scheduler</span>
                    <Badge tone={badgeToneForStatus(readiness.external_integrations.background_scheduler)}>
                      {readiness.external_integrations.background_scheduler}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[var(--ap-text-muted)]">SMTP Reset</span>
                    <Badge tone={badgeToneForStatus(readiness.external_integrations.smtp_password_reset)}>
                      {readiness.external_integrations.smtp_password_reset}
                    </Badge>
                  </div>
                </div>
              </div>
            </Card>
          ) : null}
        </>
      )}

      {/* Preserved 3 Runtime Metadata Cards (/health, /model-info, /market/coverage) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card
          title="Backend Health (/health)"
          subtitle="Database connectivity and service state"
          badge={
            runtimeHealth.status === 'ready' && runtimeHealth.data ? (
              <Badge tone={runtimeHealth.data.database_ready ? 'verified' : 'warning'}>
                {runtimeHealth.data.status}
              </Badge>
            ) : (
              <Badge tone="neutral">{runtimeHealth.status}</Badge>
            )
          }
        >
          {runtimeHealth.status === 'loading' ? (
            <LoadingState label="Querying /health..." rows={2} />
          ) : runtimeHealth.status === 'error' ? (
            <ErrorState message={runtimeHealth.error ?? 'Health endpoint unreachable'} onRetry={onRefreshRuntime} />
          ) : !runtimeHealth.data ? (
            <EmptyState title="Unavailable" description="Health contract did not return payload." />
          ) : (
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Database Ready</dt>
                <dd className="ap-font-mono font-bold">{String(runtimeHealth.data.database_ready)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Forecast Service Ready</dt>
                <dd className="ap-font-mono font-bold">{String(runtimeHealth.data.forecast_service_ready)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Model Loaded</dt>
                <dd className="ap-font-mono font-bold">{String(runtimeHealth.data.model_loaded)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">AI Live Quotas</dt>
                <dd className="text-[var(--ap-text-muted)] font-semibold">Unavailable (Not exposed)</dd>
              </div>
            </dl>
          )}
        </Card>

        <Card
          title="Active Artifact (/model-info)"
          subtitle="Live metadata from backend/models/metadata_v2.joblib"
          badge={
            runtimeModelInfo.status === 'ready' && runtimeModelInfo.data ? (
              <Badge tone={runtimeModelInfo.data.is_synthetic ? 'illustrative' : 'live'}>
                v{runtimeModelInfo.data.version}
              </Badge>
            ) : (
              <Badge tone="neutral">{runtimeModelInfo.status}</Badge>
            )
          }
        >
          {runtimeModelInfo.status === 'loading' ? (
            <LoadingState label="Querying /model-info..." rows={2} />
          ) : runtimeModelInfo.status === 'error' ? (
            <ErrorState message={runtimeModelInfo.error ?? 'Model metadata unreachable'} onRetry={onRefreshRuntime} />
          ) : !runtimeModelInfo.data ? (
            <EmptyState title="Unavailable" description="Model metadata unavailable." />
          ) : (
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Version</dt>
                <dd className="ap-font-mono font-bold">v{runtimeModelInfo.data.version}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">R² / MAE</dt>
                <dd className="ap-font-mono font-bold">
                  {formatFloatOrUnavailable(runtimeModelInfo.data.r2, 4)} ·{' '}
                  {formatFloatOrUnavailable(runtimeModelInfo.data.mae, 2)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Training Source</dt>
                <dd className="ap-font-mono font-bold break-all">{runtimeModelInfo.data.training_source}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Samples</dt>
                <dd className="ap-font-mono font-bold">{formatCountOrUnavailable(runtimeModelInfo.data.samples)}</dd>
              </div>
            </dl>
          )}
        </Card>

        <Card
          title="Market Data Coverage (/market/coverage)"
          subtitle="Read-only verified SQLite summary"
          badge={
            runtimeCoverage.status === 'ready' ? (
              <Badge tone="verified">Audited Live</Badge>
            ) : (
              <Badge tone="neutral">{runtimeCoverage.status}</Badge>
            )
          }
        >
          {runtimeCoverage.status === 'loading' ? (
            <LoadingState label="Querying /market/coverage..." rows={2} />
          ) : runtimeCoverage.status === 'error' ? (
            <ErrorState message={runtimeCoverage.error ?? 'Coverage summary unreachable'} onRetry={onRefreshRuntime} />
          ) : !runtimeCoverage.data ? (
            <EmptyState title="Unavailable" description="Coverage summary unavailable." />
          ) : (
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Observations</dt>
                <dd className="ap-font-mono font-bold">
                  {formatCountOrUnavailable(runtimeCoverage.data.total_observations)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Date Span</dt>
                <dd className="ap-font-mono font-bold">
                  {runtimeCoverage.data.earliest_arrival_date ?? 'N/A'} →{' '}
                  {runtimeCoverage.data.latest_arrival_date ?? 'N/A'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Canonical Crops Matched</dt>
                <dd className="ap-font-mono font-bold">
                  {formatCountOrUnavailable(runtimeCoverage.data.matched_canonical_crop_ids)} /{' '}
                  {formatCountOrUnavailable(runtimeCoverage.data.distinct_raw_commodities)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ap-text-muted)]">Quarantined / Rejected</dt>
                <dd className="ap-font-mono font-bold">
                  {formatCountOrUnavailable(runtimeCoverage.data.quarantined_records)} /{' '}
                  {formatCountOrUnavailable(runtimeCoverage.data.rejected_records)}
                </dd>
              </div>
            </dl>
          )}
        </Card>
      </div>

      <div className="flex items-center gap-2 text-[11px] text-[var(--ap-text-muted)] px-1">
        <Activity size={13} className="shrink-0 text-[var(--ap-accent-teal)]" />
        <span>
          User/RBAC governance and immutable security event inspection are available in the Users &amp; Access and Audit Logs tabs.
        </span>
      </div>
    </div>
  );
};

export default AdminOverviewSection;
