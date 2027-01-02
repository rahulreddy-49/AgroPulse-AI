import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Cpu, Database, Gauge, Play, RefreshCw } from 'lucide-react';
import {
  fetchAdminDbReliability,
  fetchAdminMetrics,
  fetchAdminOperationalConfig,
  triggerAdminDbReliabilityScan,
} from '../../api/adminService';
import type {
  AdminDbReliabilityResponse,
  AdminMetricsResponse,
  AdminOperationalConfig,
} from '../../types/admin';
import { formatIndianNumber } from '../../utils/formatters';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  ResponsiveTable,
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

export const AdminOperationalMetricsSection: React.FC = () => {
  const [metrics, setMetrics] = useState<AdminMetricsResponse | null>(null);
  const [dbReliability, setDbReliability] = useState<AdminDbReliabilityResponse | null>(null);
  const [opConfig, setOpConfig] = useState<AdminOperationalConfig | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);
  const [scanTriggering, setScanTriggering] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<string | null>(null);
  const seqRef = useRef(0);
  const ctrlRef = useRef<AbortController | null>(null);
  const scanCtrlRef = useRef<AbortController | null>(null);

  const loadMetrics = useCallback(async () => {
    ctrlRef.current?.abort();
    const controller = new AbortController();
    ctrlRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setError(null);
    try {
      const [mRes, dbRes, cfgRes] = await Promise.all([
        fetchAdminMetrics(controller.signal),
        fetchAdminDbReliability(controller.signal),
        fetchAdminOperationalConfig(controller.signal),
      ]);
      if (reqSeq !== seqRef.current || controller.signal.aborted) return;
      setMetrics(mRes);
      setDbReliability(dbRes);
      setOpConfig(cfgRes);
      setLastRefreshedAt(new Date().toISOString());
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== seqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load operational metrics');
      setError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === seqRef.current && !controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadMetrics();
    return () => {
      seqRef.current += 1;
      ctrlRef.current?.abort();
      scanCtrlRef.current?.abort();
    };
  }, [loadMetrics]);

  const reliabilitySnapshot = dbReliability?.snapshot ?? null;
  const isScanRunning = reliabilitySnapshot?.scan_state === 'RUNNING' || reliabilitySnapshot?.status === 'RUNNING';

  useEffect(() => {
    if (!isScanRunning) return;
    let active = true;
    const pollCtrl = new AbortController();
    const timer = window.setInterval(async () => {
      try {
        const nextDb = await fetchAdminDbReliability(pollCtrl.signal);
        if (!active || pollCtrl.signal.aborted) return;
        setDbReliability(nextDb);
        setLastRefreshedAt(new Date().toISOString());
      } catch (err) {
        if (isRequestAborted(err, pollCtrl.signal)) return;
      }
    }, 2000);
    return () => {
      active = false;
      window.clearInterval(timer);
      pollCtrl.abort();
    };
  }, [isScanRunning]);

  const handleTriggerIntegrityScan = useCallback(async () => {
    scanCtrlRef.current?.abort();
    const controller = new AbortController();
    scanCtrlRef.current = controller;
    setScanTriggering(true);
    setScanError(null);
    try {
      const res = await triggerAdminDbReliabilityScan(controller.signal);
      if (controller.signal.aborted) return;
      setDbReliability((prev) =>
        prev
          ? { ...prev, snapshot: res.snapshot }
          : {
              app_db: {
                journal_mode: res.snapshot.app_db_integrity?.journal_mode ?? 'unknown',
                schema_version: res.snapshot.app_db_integrity?.schema_version ?? 0,
                integrity: res.snapshot.app_db_integrity?.integrity ?? null,
                foreign_key_issues: res.snapshot.app_db_integrity?.foreign_key_issues ?? null,
                wal_size_bytes: 0,
              },
              market_db: {
                journal_mode: res.snapshot.market_db_integrity?.journal_mode ?? null,
                integrity: res.snapshot.market_db_integrity?.integrity ?? null,
                foreign_key_issues: res.snapshot.market_db_integrity?.foreign_key_issues ?? null,
              },
              snapshot: res.snapshot,
            }
      );
    } catch (err) {
      if (isRequestAborted(err, controller.signal)) return;
      const classified = classifyAdminApiError(err, 'Unable to schedule background integrity scan');
      setScanError(classified.message);
    } finally {
      if (!controller.signal.aborted) {
        setScanTriggering(false);
      }
    }
  }, []);

  const isSharedLimiter = Boolean(metrics?.rate_limiter?.shared ?? opConfig?.rate_limiter?.shared);
  const isFallbackActive = Boolean(
    metrics?.rate_limiter?.fallback_active ?? opConfig?.rate_limiter?.fallback_active
  );

  return (
    <div className="space-y-4">
      <DataStateBanner
        tone={isSharedLimiter ? 'info' : 'warning'}
        title={
          isSharedLimiter
            ? 'Shared Distributed Rate Limiter Active'
            : 'Process-Local Telemetry & Rate Limiting (Not Globally Aggregated)'
        }
        detail={
          opConfig?.rate_limiter?.multi_worker_note ||
          'Counters from /admin/metrics reflect this backend worker process only. Multi-worker production telemetry and Redis coordination are tracked under P5.1.'
        }
        action={
          <Button
            variant="secondary"
            size="sm"
            iconLeft={<RefreshCw size={14} />}
            onClick={loadMetrics}
            disabled={loading}
          >
            Refresh Metrics
          </Button>
        }
      />

      <div className="text-xs text-[var(--ap-text-muted)] px-1">
        Last Refreshed:{' '}
        <strong className="ap-font-mono text-[var(--ap-text-primary)]">
          {lastRefreshedAt ? new Date(lastRefreshedAt).toLocaleString('en-IN') : 'Pending'}
        </strong>
      </div>

      {loading ? (
        <LoadingState label="Querying /admin/metrics, /admin/db/reliability, and /admin/config/operational..." rows={4} />
      ) : error ? (
        <ErrorState
          title={
            error.kind === 'forbidden'
              ? 'Permission Denied (ADMIN_SECURITY_MANAGE Required)'
              : 'Unable to Load Operational Metrics'
          }
          message={error.message}
          onRetry={error.kind === 'forbidden' ? undefined : loadMetrics}
        />
      ) : !metrics ? (
        <EmptyState title="No Metrics Returned" description="/admin/metrics did not return a telemetry snapshot." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <KpiCard
              title="Worker HTTP Requests"
              value={formatCountOrUnavailable(metrics.metrics?.http?.requests_total)}
              caption={`Scope: ${isSharedLimiter ? 'Shared' : 'Process-Local'}`}
              provenance={{ label: '/admin/metrics', tone: 'info' }}
              icon={<Gauge size={16} />}
              tone="teal"
            />
            <KpiCard
              title="4xx / 5xx Errors"
              value={`${formatCountOrUnavailable(metrics.metrics?.http?.errors_4xx)} / ${formatCountOrUnavailable(metrics.metrics?.http?.errors_5xx)}`}
              caption={`Error Rate: ${
                typeof metrics.metrics?.http?.error_rate === 'number'
                  ? `${(metrics.metrics.http.error_rate * 100).toFixed(2)}%`
                  : 'Unavailable'
              }`}
              provenance={{ label: 'Process-Local', tone: 'warning' }}
              icon={<Cpu size={16} />}
              tone="orange"
            />
            <KpiCard
              title="Rate-Limit Rejections"
              value={formatCountOrUnavailable(metrics.metrics?.http?.rate_limit_rejections)}
              caption={`Backend: ${metrics.rate_limiter?.backend ?? 'unknown'}`}
              provenance={{
                label: isFallbackActive
                  ? 'Degraded Fallback'
                  : metrics.rate_limiter?.shared
                  ? 'Shared'
                  : 'In-Memory',
                tone: isFallbackActive
                  ? 'warning'
                  : metrics.rate_limiter?.shared
                  ? 'verified'
                  : 'warning',
              }}
              icon={<Gauge size={16} />}
              tone="blue"
            />
            <KpiCard
              title="SQLite Integrity Snapshot"
              value={reliabilitySnapshot?.status ?? (dbReliability?.app_db?.integrity?.toUpperCase() || 'NOT_CHECKED')}
              caption={`WAL: ${
                typeof dbReliability?.app_db?.wal_size_bytes === 'number'
                  ? `${formatIndianNumber(dbReliability.app_db.wal_size_bytes, 0)} B`
                  : 'Unavailable'
              } · ${formatSnapshotFreshness(reliabilitySnapshot)}`}
              provenance={{
                label: reliabilitySnapshot?.status ?? dbReliability?.app_db?.journal_mode ?? 'unknown',
                tone: badgeToneForSnapshotStatus(reliabilitySnapshot?.status),
              }}
              icon={<Database size={16} />}
              tone="teal"
            />
          </div>

          {/* Route Telemetry Table */}
          <Card
            title="HTTP Route Latency & Status Breakdown"
            subtitle="Per-route counts and timings recorded in RuntimeMetricsRegistry (process-local)"
            badge={<Badge tone={isSharedLimiter ? 'verified' : 'warning'}>{isSharedLimiter ? 'Shared' : 'Process-Local'}</Badge>}
          >
            {Object.keys(metrics.metrics?.http?.routes ?? {}).length === 0 ? (
              <EmptyState title="No Route Traffic Recorded Yet" description="Metrics populate as API requests arrive in this worker." />
            ) : (
              <ResponsiveTable caption="HTTP route latency and status counters">
                <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">Route</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Count</th>
                    <th scope="col" className="px-3 py-2 font-semibold">2xx / 4xx / 5xx</th>
                    <th scope="col" className="px-3 py-2 font-semibold">429s</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Avg / Max (ms)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                  {Object.entries(metrics.metrics.http.routes).map(([route, st]) => (
                    <tr key={route}>
                      <td className="px-3 py-2 ap-font-mono font-bold text-[var(--ap-text-primary)]">{route}</td>
                      <td className="px-3 py-2 ap-font-mono">{formatCountOrUnavailable(st.count)}</td>
                      <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                        {st['2xx']} / {st['4xx']} / {st['5xx']}
                      </td>
                      <td className="px-3 py-2 ap-font-mono">{formatCountOrUnavailable(st.rate_limited)}</td>
                      <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                        {formatFloatOrUnavailable(st.avg_ms, 2)} / {formatFloatOrUnavailable(st.max_ms, 2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
            )}
          </Card>

          {/* DB Reliability, Caches & External Provider Readiness */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card
              title="SQLite Reliability & Cache Telemetry"
              subtitle="Non-blocking /admin/db/reliability snapshot & in-process cache stats"
              badge={
                reliabilitySnapshot ? (
                  <Badge tone={badgeToneForSnapshotStatus(reliabilitySnapshot.status)}>
                    {reliabilitySnapshot.status}
                  </Badge>
                ) : null
              }
            >
              <div className="space-y-3 text-xs">
                {scanError ? (
                  <DataStateBanner tone="error" title="Integrity scan request failed" detail={scanError} />
                ) : null}

                {reliabilitySnapshot ? (
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-[var(--ap-text-primary)]">Snapshot State</span>
                        <Badge tone={badgeToneForSnapshotStatus(reliabilitySnapshot.status)}>
                          {reliabilitySnapshot.status}
                        </Badge>
                      </div>
                      <Button
                        variant="secondary"
                        size="sm"
                        iconLeft={<Play size={13} />}
                        onClick={handleTriggerIntegrityScan}
                        disabled={scanTriggering || isScanRunning}
                      >
                        {isScanRunning ? 'Scan Running...' : 'Verify Integrity'}
                      </Button>
                    </div>
                    <div>
                      Freshness: <span className="ap-font-mono font-bold">{formatSnapshotFreshness(reliabilitySnapshot)}</span>
                    </div>
                    <div>
                      Last Verified:{' '}
                      <span className="ap-font-mono font-bold">
                        {reliabilitySnapshot.last_succeeded_at
                          ? formatAuditTimestamp(reliabilitySnapshot.last_succeeded_at)
                          : 'Never'}
                      </span>
                      {typeof reliabilitySnapshot.last_duration_ms === 'number' ? (
                        <span className="text-[var(--ap-text-muted)]">
                          {' '}
                          ({reliabilitySnapshot.last_duration_ms} ms)
                        </span>
                      ) : null}
                    </div>
                    {reliabilitySnapshot.error ? (
                      <div className="text-[var(--ap-status-error-text)] font-semibold break-words">
                        Last Error: {reliabilitySnapshot.error}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                {dbReliability ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
                      <div className="font-bold">App Database</div>
                      <div>Mode: <span className="ap-font-mono font-bold">{dbReliability.app_db.journal_mode}</span></div>
                      <div>Integrity: <span className="ap-font-mono font-bold">{dbReliability.app_db.integrity ?? 'Not checked'}</span></div>
                      <div>Schema v<span className="ap-font-mono font-bold">{dbReliability.app_db.schema_version}</span> · FK issues: <span className="ap-font-mono font-bold">{dbReliability.app_db.foreign_key_issues ?? 'Not checked'}</span></div>
                    </div>
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
                      <div className="font-bold">Market Database</div>
                      <div>Mode: <span className="ap-font-mono font-bold">{dbReliability.market_db.journal_mode ?? 'Unavailable'}</span></div>
                      <div>Integrity: <span className="ap-font-mono font-bold">{dbReliability.market_db.integrity ?? 'Not checked'}</span> · FK issues: <span className="ap-font-mono font-bold">{dbReliability.market_db.foreign_key_issues ?? 'Not checked'}</span></div>
                    </div>
                  </div>
                ) : null}

                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
                  <div className="font-bold">Process-Local Caches</div>
                  <div className="ap-font-mono text-[11px] break-words">
                    {`Statistical Forecast Cache: hits=${formatCountOrUnavailable(metrics.caches?.statistical_forecast?.hits as number)} · misses=${formatCountOrUnavailable(metrics.caches?.statistical_forecast?.misses as number)} · entries=${formatCountOrUnavailable((metrics.caches?.statistical_forecast?.current_entries ?? metrics.caches?.statistical_forecast?.size) as number)}`}
                  </div>
                  <div className="ap-font-mono text-[11px] break-words">
                    {`ML Predict Cache: hits=${formatCountOrUnavailable(metrics.caches?.ml_predict?.hits as number)} · misses=${formatCountOrUnavailable(metrics.caches?.ml_predict?.misses as number)} · entries=${formatCountOrUnavailable((metrics.caches?.ml_predict?.current_entries ?? metrics.caches?.ml_predict?.size) as number)}`}
                  </div>
                </div>
              </div>
            </Card>

            <Card
              title="Provider Configuration vs Operational Telemetry"
              subtitle="Configured models/flags alongside live failure counters (live AI quotas unavailable)"
            >
              <div className="space-y-3 text-xs">
                {opConfig ? (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--ap-border-subtle)] pb-1.5">
                      <div>
                        <span className="font-bold">Groq ({opConfig.ai_providers.groq.configured_model})</span>
                        <div className="text-[11px] text-[var(--ap-text-muted)]">
                          Quota Telemetry: {opConfig.ai_providers.groq.quota_telemetry}
                        </div>
                      </div>
                      <Badge tone={badgeToneForStatus(opConfig.ai_providers.groq.status)}>
                        {opConfig.ai_providers.groq.status}
                      </Badge>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--ap-border-subtle)] pb-1.5">
                      <div>
                        <span className="font-bold">Gemini ({opConfig.ai_providers.gemini.configured_model})</span>
                        <div className="text-[11px] text-[var(--ap-text-muted)]">
                          Quota Telemetry: {opConfig.ai_providers.gemini.quota_telemetry}
                        </div>
                      </div>
                      <Badge tone={badgeToneForStatus(opConfig.ai_providers.gemini.status)}>
                        {opConfig.ai_providers.gemini.status}
                      </Badge>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold">Scheduler / SMTP / APM Shipping</span>
                      <div className="flex flex-wrap gap-1">
                        <Badge tone={badgeToneForStatus(opConfig.external_integrations.background_scheduler)}>
                          Scheduler: {opConfig.external_integrations.background_scheduler}
                        </Badge>
                        <Badge tone={badgeToneForStatus(opConfig.external_integrations.smtp_password_reset)}>
                          SMTP: {opConfig.external_integrations.smtp_password_reset}
                        </Badge>
                        <Badge tone={badgeToneForStatus(opConfig.external_integrations.apm_log_shipping)}>
                          APM: {opConfig.external_integrations.apm_log_shipping}
                        </Badge>
                      </div>
                    </div>
                  </div>
                ) : null}

                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3">
                  <div className="font-bold mb-1">Observed External Provider Failures (This Worker)</div>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(metrics.metrics?.external_provider_failures ?? {}).map(([prov, cnt]) => (
                      <Badge key={prov} tone={cnt > 0 ? 'warning' : 'neutral'}>
                        {prov}: {formatCountOrUnavailable(cnt)}
                      </Badge>
                    ))}
                  </div>
                </div>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
};

export default AdminOperationalMetricsSection;
