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
  validateAuditDateRangeFilter,
} from './adminConsoleHelpers';

export interface AdminAuditLogsSectionProps {
  canReadAuditLogs?: boolean;
  urlSearchParams?: URLSearchParams;
  onUpdateSearchParams?: (
    updater: (next: URLSearchParams) => URLSearchParams,
    replace?: boolean
  ) => void;
}

export const AdminAuditLogsSection: React.FC<AdminAuditLogsSectionProps> = ({
  canReadAuditLogs,
  urlSearchParams,
  onUpdateSearchParams,
}) => {
  const { hasPermission } = useAuth();
  const allowed = canReadAuditLogs ?? hasPermission('ADMIN_AUDIT_READ');

  const initialActionParam = urlSearchParams?.get('a_action') ?? '';
  const initialIsPreset = AUDIT_ACTION_PRESETS.some((p) => p.value === initialActionParam);
  const initialOutcomeParam = urlSearchParams?.get('a_outcome') ?? '';
  const initialActorParam = urlSearchParams?.get('a_actor') ?? '';
  const initialResourceParam = urlSearchParams?.get('a_resource') ?? '';
  const initialFromParam = urlSearchParams?.get('a_from') ?? '';
  const initialToParam = urlSearchParams?.get('a_to') ?? '';
  const initialLimit = (() => {
    const raw = Number(urlSearchParams?.get('a_limit'));
    return Number.isFinite(raw) && raw >= 1 && raw <= 200 ? raw : 50;
  })();
  const initialOffset = (() => {
    const raw = Number(urlSearchParams?.get('a_offset'));
    return Number.isFinite(raw) && raw >= 0 ? raw : 0;
  })();

  // Existing state slots 0..8 preserved in exact order for unit-test hook parity
  const [actionPreset, setActionPreset] = useState(initialIsPreset ? initialActionParam : '');
  const [customAction, setCustomAction] = useState(initialIsPreset ? '' : initialActionParam);
  const [limit, setLimit] = useState(initialLimit);
  const [offset, setOffset] = useState(initialOffset);
  const [outcomeFilter, setOutcomeFilter] = useState(initialOutcomeParam);
  const [pageSearch, setPageSearch] = useState('');

  const [data, setData] = useState<AdminAuditLogsResponse | null>(null);
  const [loading, setLoading] = useState(allowed);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);

  // Extended P5.1 W2 server-side filters (appended after slots 0..8)
  const [debouncedCustomAction, setDebouncedCustomAction] = useState(
    (initialIsPreset ? '' : initialActionParam).trim()
  );
  const [actorInput, setActorInput] = useState(initialActorParam);
  const [debouncedActor, setDebouncedActor] = useState(initialActorParam.trim());
  const [resourceInput, setResourceInput] = useState(initialResourceParam);
  const [debouncedResource, setDebouncedResource] = useState(initialResourceParam.trim());
  const [fromInput, setFromInput] = useState(initialFromParam);
  const [toInput, setToInput] = useState(initialToParam);
  const [debouncedFrom, setDebouncedFrom] = useState(initialFromParam.trim());
  const [debouncedTo, setDebouncedTo] = useState(initialToParam.trim());

  const seqRef = useRef(0);
  const ctrlRef = useRef<AbortController | null>(null);
  const prevUrlRef = useRef({
    action: initialActionParam,
    outcome: initialOutcomeParam,
    actor: initialActorParam,
    resource: initialResourceParam,
    from: initialFromParam,
    to: initialToParam,
    limit: initialLimit,
    offset: initialOffset,
  });

  const effectiveAction = debouncedCustomAction || actionPreset.trim();
  const dateValidationError = useMemo(
    () => validateAuditDateRangeFilter(debouncedFrom, debouncedTo),
    [debouncedFrom, debouncedTo]
  );

  const syncAuditUrlParams = useCallback(
    (
      next: {
        action?: string;
        outcome?: string;
        actor?: string;
        resource?: string;
        from?: string;
        to?: string;
        limit?: number;
        offset?: number;
      },
      replace = false
    ) => {
      if (!onUpdateSearchParams) return;
      onUpdateSearchParams((params) => {
        const setOrDel = (k: string, v: string | undefined) => {
          if (v && v.trim()) params.set(k, v.trim());
          else params.delete(k);
        };
        setOrDel('a_action', next.action);
        setOrDel('a_outcome', next.outcome);
        setOrDel('a_actor', next.actor);
        setOrDel('a_resource', next.resource);
        setOrDel('a_from', next.from);
        setOrDel('a_to', next.to);
        if (next.limit && next.limit !== 50) params.set('a_limit', String(next.limit));
        else params.delete('a_limit');
        if (next.offset && next.offset > 0) params.set('a_offset', String(next.offset));
        else params.delete('a_offset');
        return params;
      }, replace);
    },
    [onUpdateSearchParams]
  );

  // Sync browser Back/Forward URL updates cleanly per field without clobbering sibling typed inputs
  useEffect(() => {
    if (!urlSearchParams) return;
    const urlAction = urlSearchParams.get('a_action') ?? '';
    const isPreset = AUDIT_ACTION_PRESETS.some((p) => p.value === urlAction);
    const urlOutcome = urlSearchParams.get('a_outcome') ?? '';
    const urlActor = urlSearchParams.get('a_actor') ?? '';
    const urlResource = urlSearchParams.get('a_resource') ?? '';
    const urlFrom = urlSearchParams.get('a_from') ?? '';
    const urlTo = urlSearchParams.get('a_to') ?? '';
    const urlLimitRaw = Number(urlSearchParams.get('a_limit'));
    const urlLimit = Number.isFinite(urlLimitRaw) && urlLimitRaw >= 1 && urlLimitRaw <= 200 ? urlLimitRaw : 50;
    const urlOffsetRaw = Number(urlSearchParams.get('a_offset'));
    const urlOffset = Number.isFinite(urlOffsetRaw) && urlOffsetRaw >= 0 ? urlOffsetRaw : 0;

    const prev = prevUrlRef.current;
    if (urlAction !== prev.action) {
      setActionPreset(isPreset ? urlAction : '');
      setCustomAction(isPreset ? '' : urlAction);
      setDebouncedCustomAction(isPreset ? '' : urlAction.trim());
    }
    if (urlOutcome !== prev.outcome) setOutcomeFilter(urlOutcome);
    if (urlActor !== prev.actor) {
      setActorInput(urlActor);
      setDebouncedActor(urlActor.trim());
    }
    if (urlResource !== prev.resource) {
      setResourceInput(urlResource);
      setDebouncedResource(urlResource.trim());
    }
    if (urlFrom !== prev.from) {
      setFromInput(urlFrom);
      setDebouncedFrom(urlFrom.trim());
    }
    if (urlTo !== prev.to) {
      setToInput(urlTo);
      setDebouncedTo(urlTo.trim());
    }
    if (urlLimit !== prev.limit) setLimit(urlLimit);
    if (urlOffset !== prev.offset) setOffset(urlOffset);

    prevUrlRef.current = {
      action: urlAction,
      outcome: urlOutcome,
      actor: urlActor,
      resource: urlResource,
      from: urlFrom,
      to: urlTo,
      limit: urlLimit,
      offset: urlOffset,
    };
  }, [urlSearchParams]);

  // Debounce free-text & date inputs and reset pagination on change
  useEffect(() => {
    const nextAction = customAction.trim();
    const nextActor = actorInput.trim();
    const nextResource = resourceInput.trim();
    const nextFrom = fromInput.trim();
    const nextTo = toInput.trim();
    if (
      nextAction === debouncedCustomAction &&
      nextActor === debouncedActor &&
      nextResource === debouncedResource &&
      nextFrom === debouncedFrom &&
      nextTo === debouncedTo
    ) {
      return;
    }
    const timer = window.setTimeout(() => {
      setDebouncedCustomAction(nextAction);
      setDebouncedActor(nextActor);
      setDebouncedResource(nextResource);
      setDebouncedFrom(nextFrom);
      setDebouncedTo(nextTo);
      setOffset(0);
      syncAuditUrlParams(
        {
          action: nextAction || actionPreset.trim(),
          outcome: outcomeFilter,
          actor: nextActor,
          resource: nextResource,
          from: nextFrom,
          to: nextTo,
          limit,
          offset: 0,
        },
        true
      );
    }, 250);
    return () => window.clearTimeout(timer);
  }, [
    customAction,
    actorInput,
    resourceInput,
    fromInput,
    toInput,
    debouncedCustomAction,
    debouncedActor,
    debouncedResource,
    debouncedFrom,
    debouncedTo,
    actionPreset,
    outcomeFilter,
    limit,
    syncAuditUrlParams,
  ]);

  const loadLogs = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    if (dateValidationError) {
      ctrlRef.current?.abort();
      setLoading(false);
      setError({ kind: 'invalid_filter', message: dateValidationError });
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
        {
          action: effectiveAction || undefined,
          outcome: outcomeFilter || undefined,
          actor_user_id: debouncedActor || undefined,
          resource_type: debouncedResource || undefined,
          from: debouncedFrom || undefined,
          to: debouncedTo || undefined,
          limit,
          offset,
        },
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
  }, [
    allowed,
    dateValidationError,
    effectiveAction,
    outcomeFilter,
    debouncedActor,
    debouncedResource,
    debouncedFrom,
    debouncedTo,
    limit,
    offset,
  ]);

  useEffect(() => {
    void loadLogs();
    return () => {
      seqRef.current += 1;
      ctrlRef.current?.abort();
    };
  }, [loadLogs]);

  const hasActiveServerFilters = Boolean(
    effectiveAction ||
      customAction.trim() ||
      outcomeFilter ||
      actorInput.trim() ||
      debouncedActor ||
      resourceInput.trim() ||
      debouncedResource ||
      fromInput.trim() ||
      debouncedFrom ||
      toInput.trim() ||
      debouncedTo
  );

  const resetAllAuditFilters = useCallback(() => {
    setActionPreset('');
    setCustomAction('');
    setDebouncedCustomAction('');
    setOutcomeFilter('');
    setActorInput('');
    setDebouncedActor('');
    setResourceInput('');
    setDebouncedResource('');
    setFromInput('');
    setToInput('');
    setDebouncedFrom('');
    setDebouncedTo('');
    setPageSearch('');
    setOffset(0);
    setError(null);
    syncAuditUrlParams({ limit, offset: 0 });
  }, [limit, syncAuditUrlParams]);

  const filteredItems = useMemo(() => {
    if (!data?.items) return [];
    const q = pageSearch.trim().toLowerCase();
    if (!q) return data.items;
    return data.items.filter((item) => {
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
  }, [data, pageSearch]);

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
        detail="Append-only security event trail (HTTP 405 enforced against edits/deletes on backend). Action, Outcome, Actor User ID, Resource Type, and ISO Date/Timestamp windows filter across the entire server log history."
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
        title="Audit Log Query & Server Filters"
        subtitle="Combine Action, Outcome, Actor User ID, Resource Type, and UTC/ISO date-range filters across all audit records"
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
                const nextAction = e.target.value;
                setActionPreset(nextAction);
                setCustomAction('');
                setDebouncedCustomAction('');
                setOffset(0);
                syncAuditUrlParams({
                  action: nextAction,
                  outcome: outcomeFilter,
                  actor: debouncedActor,
                  resource: debouncedResource,
                  from: debouncedFrom,
                  to: debouncedTo,
                  limit,
                  offset: 0,
                });
              }}
            />
            <FormField
              id="admin-audit-custom-action"
              label="Exact Action Override (Server)"
              inputProps={{
                value: customAction,
                placeholder: 'e.g. PERMISSION_DENIED',
                onChange: (e) => setCustomAction(e.target.value),
              }}
            />
            <SelectControl
              id="admin-audit-outcome-server"
              label="Outcome (Server)"
              value={outcomeFilter}
              options={[
                { value: '', label: 'All Outcomes' },
                { value: 'SUCCESS', label: 'SUCCESS' },
                { value: 'DENIED', label: 'DENIED' },
                { value: 'FAILED', label: 'FAILED' },
              ]}
              onChange={(e) => {
                const nextOutcome = e.target.value;
                setOutcomeFilter(nextOutcome);
                setOffset(0);
                syncAuditUrlParams({
                  action: effectiveAction,
                  outcome: nextOutcome,
                  actor: debouncedActor,
                  resource: debouncedResource,
                  from: debouncedFrom,
                  to: debouncedTo,
                  limit,
                  offset: 0,
                });
              }}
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
                const nextLimit = Number(e.target.value);
                setLimit(nextLimit);
                setOffset(0);
                syncAuditUrlParams({
                  action: effectiveAction,
                  outcome: outcomeFilter,
                  actor: debouncedActor,
                  resource: debouncedResource,
                  from: debouncedFrom,
                  to: debouncedTo,
                  limit: nextLimit,
                  offset: 0,
                });
              }}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <FormField
              id="admin-audit-actor-id"
              label="Actor User ID (Server)"
              inputProps={{
                value: actorInput,
                placeholder: 'Exact actor_user_id...',
                onChange: (e) => setActorInput(e.target.value),
              }}
            />
            <FormField
              id="admin-audit-resource-type"
              label="Resource Type (Server)"
              inputProps={{
                value: resourceInput,
                placeholder: 'e.g. user, endpoint, ml_model',
                onChange: (e) => setResourceInput(e.target.value),
              }}
            />
            <FormField
              id="admin-audit-from"
              label="From Date / ISO (Server)"
              inputProps={{
                value: fromInput,
                placeholder: 'YYYY-MM-DD or ISO-8601',
                onChange: (e) => setFromInput(e.target.value),
              }}
            />
            <FormField
              id="admin-audit-to"
              label="To Date / ISO (Server)"
              inputProps={{
                value: toInput,
                placeholder: 'YYYY-MM-DD or ISO-8601',
                onChange: (e) => setToInput(e.target.value),
              }}
            />
          </div>

          <FilterBar
            searchValue={pageSearch}
            onSearchChange={setPageSearch}
            searchPlaceholder="Quick narrow loaded metadata / correlation IDs on current page..."
            searchLabel="Filter loaded audit metadata"
          >
            {hasActiveServerFilters ? (
              <Button variant="secondary" size="sm" onClick={resetAllAuditFilters}>
                Reset All Filters
              </Button>
            ) : null}
          </FilterBar>
        </div>
      </Card>

      {loading ? (
        <LoadingState label="Querying /admin/audit-logs..." rows={5} />
      ) : error ? (
        <ErrorState
          title={
            error.kind === 'forbidden'
              ? 'Permission Denied (ADMIN_AUDIT_READ Required)'
              : error.kind === 'invalid_filter'
              ? 'Invalid Audit Filter Parameters'
              : 'Unable to Load Security Audit Logs'
          }
          message={error.message}
          onRetry={
            error.kind === 'forbidden'
              ? undefined
              : error.kind === 'invalid_filter'
              ? resetAllAuditFilters
              : loadLogs
          }
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No Audit Events Found"
          description={
            hasActiveServerFilters
              ? 'No audit events matched the active server filter combination.'
              : 'The audit log stream returned zero events.'
          }
          action={
            hasActiveServerFilters ? (
              <Button variant="secondary" size="sm" onClick={resetAllAuditFilters}>
                Clear Server Filters
              </Button>
            ) : undefined
          }
        />
      ) : filteredItems.length === 0 ? (
        <EmptyState
          title="No Events Match Loaded-Page Filter"
          description="Clear the loaded-page metadata search to view all events returned for this server query."
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setPageSearch('');
              }}
            >
              Reset Metadata Filter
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
                  onClick={() => {
                    const nextOffset = Math.max(0, offset - limit);
                    setOffset(nextOffset);
                    syncAuditUrlParams({
                      action: effectiveAction,
                      outcome: outcomeFilter,
                      actor: debouncedActor,
                      resource: debouncedResource,
                      from: debouncedFrom,
                      to: debouncedTo,
                      limit,
                      offset: nextOffset,
                    });
                  }}
                >
                  Prev
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!canNext}
                  onClick={() => {
                    const nextOffset = offset + limit;
                    setOffset(nextOffset);
                    syncAuditUrlParams({
                      action: effectiveAction,
                      outcome: outcomeFilter,
                      actor: debouncedActor,
                      resource: debouncedResource,
                      from: debouncedFrom,
                      to: debouncedTo,
                      limit,
                      offset: nextOffset,
                    });
                  }}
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
