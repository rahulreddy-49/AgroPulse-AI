import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Lock, RefreshCw, Shield } from 'lucide-react';
import { fetchAdminAuditLogs } from '../../api/adminService';
import { useAuth } from '../../context/AuthContext';
import type { AdminAuditLogsResponse } from '../../types/admin';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FilterBar,
  FormField,
  LoadingState,
  ResponsiveTable,
  SelectControl,
} from '../ui';
import {
  AUDIT_ACTION_PRESETS,
  badgeToneForStatus,
  classifyAdminApiError,
  formatAuditMetadataEntries,
  formatAuditTimestamp,
  formatCountOrUnavailable,
  isRequestAborted,
} from './adminConsoleHelpers';

export interface AdminAuditLogsSectionProps {
  canReadAuditLogs?: boolean;
}

export const AdminAuditLogsSection: React.FC<AdminAuditLogsSectionProps> = ({
  canReadAuditLogs,
}) => {
  const { hasPermission } = useAuth();
  const allowed = canReadAuditLogs ?? hasPermission('ADMIN_AUDIT_READ');

  // Server-side supported filters & pagination
  const [actionPreset, setActionPreset] = useState('');
  const [customAction, setCustomAction] = useState('');
  const [limit, setLimit] = useState(50);
  const [offset, setOffset] = useState(0);

  // Client-side filters strictly scoped to current loaded page
  const [outcomeFilter, setOutcomeFilter] = useState('');
  const [pageSearch, setPageSearch] = useState('');

  const [data, setData] = useState<AdminAuditLogsResponse | null>(null);
  const [loading, setLoading] = useState(allowed);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);

  const seqRef = useRef(0);
  const ctrlRef = useRef<AbortController | null>(null);

  const effectiveAction = customAction.trim() || actionPreset.trim();

  const loadLogs = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    ctrlRef.current?.abort();
    const controller = new AbortController();
    ctrlRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setError(null);
    try {
      const res = await fetchAdminAuditLogs(
        { action: effectiveAction, limit, offset },
        controller.signal
      );
      if (reqSeq !== seqRef.current || controller.signal.aborted) return;
      setData(res);
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== seqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load security audit logs');
      setError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === seqRef.current && !controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [allowed, effectiveAction, limit, offset]);

  useEffect(() => {
    void loadLogs();
    return () => {
      seqRef.current += 1;
      ctrlRef.current?.abort();
    };
  }, [loadLogs]);

  const filteredItems = useMemo(() => {
    if (!data?.items) return [];
    const outF = outcomeFilter.trim().toUpperCase();
    const q = pageSearch.trim().toLowerCase();
    return data.items.filter((item) => {
      if (outF && item.outcome.toUpperCase() !== outF) return false;
      if (!q) return true;
      const metaText = JSON.stringify(item.metadata || {}).toLowerCase();
      return (
        item.action.toLowerCase().includes(q) ||
        (item.actor_user_id ?? '').toLowerCase().includes(q) ||
        item.actor_role.toLowerCase().includes(q) ||
        item.resource_type.toLowerCase().includes(q) ||
        item.resource_id.toLowerCase().includes(q) ||
        item.correlation_id.toLowerCase().includes(q) ||
        metaText.includes(q)
      );
    });
  }, [data, outcomeFilter, pageSearch]);

  if (!allowed) {
    return (
      <DataStateBanner
        tone="error"
        title="Permission Denied (ADMIN_AUDIT_READ Required)"
        detail="Your active account lacks ADMIN_AUDIT_READ permission. Audit log access is enforced by backend RBAC."
      />
    );
  }

  const canPrev = offset > 0;
  const canNext = Boolean(data && offset + data.limit < data.total);

  return (
    <div className="space-y-4">
      <DataStateBanner
        tone="info"
        title="Immutable Read-Only Security Audit Logs (/admin/audit-logs)"
        detail="Append-only security event trail (HTTP 405 enforced against edits/deletes on backend). Server API filters by exact Action with bounded pagination (max 200); Outcome and text filters narrow the currently loaded page only."
        action={
          <Button
            variant="secondary"
            size="sm"
            iconLeft={<RefreshCw size={14} />}
            onClick={loadLogs}
            disabled={loading}
          >
            Refresh Logs
          </Button>
        }
      />

      <Card
        title="Audit Log Query & Filters"
        subtitle="Server-side Action filter + page-local Outcome/Actor/Resource inspection"
        badge={
          <Badge tone="info">
            <Lock size={11} />
            Append-Only Read-Only
          </Badge>
        }
      >
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <SelectControl
              id="admin-audit-action-preset"
              label="Server Action Filter"
              value={actionPreset}
              options={[...AUDIT_ACTION_PRESETS]}
              onChange={(e) => {
                setActionPreset(e.target.value);
                setCustomAction('');
                setOffset(0);
              }}
            />
            <FormField
              id="admin-audit-custom-action"
              label="Exact Action Override (Server)"
              inputProps={{
                value: customAction,
                placeholder: 'e.g. PERMISSION_DENIED',
                onChange: (e) => {
                  setCustomAction(e.target.value);
                  setOffset(0);
                },
              }}
            />
            <SelectControl
              id="admin-audit-outcome-page"
              label="Outcome (Loaded Page)"
              value={outcomeFilter}
              options={[
                { value: '', label: 'All Outcomes on Page' },
                { value: 'SUCCESS', label: 'SUCCESS' },
                { value: 'DENIED', label: 'DENIED' },
                { value: 'FAILED', label: 'FAILED' },
              ]}
              onChange={(e) => setOutcomeFilter(e.target.value)}
            />
            <SelectControl
              id="admin-audit-limit"
              label="Page Size (Max 200)"
              value={String(limit)}
              options={[
                { value: '25', label: '25 events / page' },
                { value: '50', label: '50 events / page' },
                { value: '100', label: '100 events / page' },
                { value: '200', label: '200 events / page' },
              ]}
              onChange={(e) => {
                setLimit(Number(e.target.value));
                setOffset(0);
              }}
            />
          </div>

          <FilterBar
            searchValue={pageSearch}
            onSearchChange={setPageSearch}
            searchPlaceholder="Filter loaded page by actor ID, role, resource, correlation ID, or metadata..."
            searchLabel="Filter loaded audit events"
          />
        </div>
      </Card>

      {loading ? (
        <LoadingState label="Querying /admin/audit-logs..." rows={5} />
      ) : error ? (
        <ErrorState
          title={
            error.kind === 'forbidden'
              ? 'Permission Denied (ADMIN_AUDIT_READ Required)'
              : 'Unable to Load Security Audit Logs'
          }
          message={error.message}
          onRetry={error.kind === 'forbidden' ? undefined : loadLogs}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No Audit Events Found"
          description={
            effectiveAction
              ? `No audit events matched action "${effectiveAction}".`
              : 'The audit log stream returned zero events.'
          }
          action={
            effectiveAction ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setActionPreset('');
                  setCustomAction('');
                  setOffset(0);
                }}
              >
                Clear Server Action Filter
              </Button>
            ) : undefined
          }
        />
      ) : filteredItems.length === 0 ? (
        <EmptyState
          title="No Events Match Loaded-Page Filter"
          description="Clear the Outcome or text filter to view all events returned on this page."
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setOutcomeFilter('');
                setPageSearch('');
              }}
            >
              Reset Page Filters
            </Button>
          }
        />
      ) : (
        <Card
          title="Security Event Stream"
          subtitle={`Showing ${filteredItems.length} events on page (server total: ${formatCountOrUnavailable(data.total)})`}
          badge={
            <Badge tone="verified">
              <Shield size={11} />
              {formatCountOrUnavailable(data.total)} Total
            </Badge>
          }
        >
          <div className="space-y-3">
            <ResponsiveTable caption="Immutable security audit log events">
              <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                <tr>
                  <th scope="col" className="px-3 py-2 font-semibold">Timestamp</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Action &amp; Outcome</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Actor</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Target Resource</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Safe Metadata &amp; Correlation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                {filteredItems.map((evt) => {
                  const metaEntries = formatAuditMetadataEntries(evt.metadata);
                  return (
                    <tr key={evt.id} className="align-top hover:bg-[var(--ap-bg-subtle)]/40">
                      <td className="px-3 py-2 whitespace-nowrap text-[11px] text-[var(--ap-text-secondary)]">
                        <div className="font-semibold text-[var(--ap-text-primary)]">
                          {formatAuditTimestamp(evt.timestamp)}
                        </div>
                        <div className="ap-font-mono text-[10px] text-[var(--ap-text-muted)]">{evt.timestamp}</div>
                      </td>

                      <td className="px-3 py-2 whitespace-nowrap space-y-1">
                        <div className="ap-font-mono font-bold text-[var(--ap-text-primary)]">
                          {evt.action}
                        </div>
                        <div>
                          <Badge tone={badgeToneForStatus(evt.outcome)}>{evt.outcome}</Badge>
                        </div>
                      </td>

                      <td className="px-3 py-2 text-[11px]">
                        <div>
                          <Badge tone="neutral">{evt.actor_role}</Badge>
                        </div>
                        <div className="ap-font-mono text-[var(--ap-text-muted)] break-all mt-1">
                          {evt.actor_user_id ?? 'anonymous / system'}
                        </div>
                      </td>

                      <td className="px-3 py-2 text-[11px]">
                        <div className="font-semibold text-[var(--ap-text-primary)]">{evt.resource_type}</div>
                        <div className="ap-font-mono text-[var(--ap-text-muted)] break-all">
                          {evt.resource_id || '(none)'}
                        </div>
                      </td>

                      <td className="px-3 py-2 min-w-[14rem] space-y-1">
                        {metaEntries.length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {metaEntries.map((m) => (
                              <span
                                key={m.key}
                                className="ap-font-mono text-[10px] rounded bg-[var(--ap-bg-subtle)] border border-[var(--ap-border-subtle)] px-1.5 py-0.5 text-[var(--ap-text-secondary)] break-all"
                              >
                                {`${m.key}: ${m.value}`}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-[11px] text-[var(--ap-text-muted)]">No metadata</span>
                        )}
                        {evt.correlation_id ? (
                          <div className="ap-font-mono text-[10px] text-[var(--ap-text-muted)] break-all">
                            corr: {evt.correlation_id}
                          </div>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </ResponsiveTable>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-secondary)]">
              <span>
                Showing{' '}
                <strong className="ap-font-mono">
                  {data.total === 0 ? 0 : offset + 1}–{Math.min(offset + data.limit, data.total)}
                </strong>{' '}
                of <strong className="ap-font-mono">{formatCountOrUnavailable(data.total)}</strong> events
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
        </Card>
      )}
    </div>
  );
};

export default AdminAuditLogsSection;
