import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  GitCompare,
  History,
  MapPin,
  RotateCcw,
  ShieldAlert,
  UserCheck,
} from 'lucide-react';
import {
  assignIdentityReviewItem,
  fetchIdentityReviewContext,
  fetchIdentityReviewHistory,
  fetchIdentityReviewQueue,
  resolveIdentityReviewItem,
  rollbackIdentityReviewItem,
} from '../../api/geoService';
import type {
  GeoAcquisitionAnalyticsResponse,
  MarketIdentityReviewItem,
  P19ReviewOutcome,
  ReviewItemContextResponse,
  ReviewResolutionHistoryItem,
} from '../../types/geoExplorer';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  DataStateBanner,
  DetailSheet,
  EmptyState,
  ErrorState,
  FormField,
  LoadingState,
  SelectControl,
} from '../ui';
import { formatIndianNumber, formatInrCurrency } from '../../utils/formatters';
import {
  P19_PRIMARY_OUTCOMES,
  badgeToneForGeoStatus,
  badgeToneForReviewOutcome,
  formatApiError,
  validateReviewRationale,
} from './p19ReviewHelpers';
import { ReviewPolygonPreviewMap } from './ReviewPolygonPreviewMap';

type InvestigationSubTab = 'compare' | 'geometry' | 'history';

interface IdentityResolutionWorkspaceProps {
  analytics: GeoAcquisitionAnalyticsResponse | null;
  currentUserId?: string;
  onQueueMutated?: () => void;
}

export const IdentityResolutionWorkspace: React.FC<IdentityResolutionWorkspaceProps> = ({
  analytics,
  currentUserId,
  onQueueMutated,
}) => {
  // Queue filters & pagination
  const [statusFilter, setStatusFilter] = useState<string>('PENDING');
  const [classFilter, setClassFilter] = useState<string>('');
  const [stateFilter, setStateFilter] = useState<string>('');
  const [districtFilter, setDistrictFilter] = useState<string>('');
  const [rejFilter, setRejFilter] = useState<string>('');
  const [assigneeFilter, setAssigneeFilter] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('priority_desc');
  const [searchFilter, setSearchFilter] = useState<string>('');
  const [offset, setOffset] = useState(0);

  // Queue data
  const [items, setItems] = useState<MarketIdentityReviewItem[]>([]);
  const [total, setTotal] = useState(0);
  const [availableStates, setAvailableStates] = useState<string[]>([]);
  const [countsByClass, setCountsByClass] = useState<Record<string, number>>({});
  const [countsByRes, setCountsByRes] = useState<Record<string, number>>({});
  const [queueLoading, setQueueLoading] = useState(false);
  const [queueError, setQueueError] = useState<string | null>(null);

  // Active review context & unified responsive tabs
  const [selectedId, setSelectedId] = useState<string>('');
  const [contextData, setContextData] = useState<ReviewItemContextResponse | null>(null);
  const [ctxLoading, setCtxLoading] = useState(false);
  const [ctxError, setCtxError] = useState<string | null>(null);
  const [investigationTab, setInvestigationTab] = useState<InvestigationSubTab>('compare');
  const [mobileShowingDetail, setMobileShowingDetail] = useState<boolean>(false);

  // Global history tab toggle
  const [globalHistory, setGlobalHistory] = useState<ReviewResolutionHistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Decision form state
  const [selectedOutcome, setSelectedOutcome] = useState<P19ReviewOutcome>('CONFIRMED_DISTINCT');
  const [chosenTargetId, setChosenTargetId] = useState<string>('');
  const [duplicateIds, setDuplicateIds] = useState<string[]>([]);
  const [applyCoordinates, setApplyCoordinates] = useState<boolean>(true);
  const [evidenceRef, setEvidenceRef] = useState<string>('bhuvan_mandis_2026_12');
  const [rationale, setRationale] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  // Confirmation dialogs
  const [confirmResolveOpen, setConfirmResolveOpen] = useState(false);
  const [rollbackTargetItem, setRollbackTargetItem] = useState<MarketIdentityReviewItem | null>(null);
  const [rollbackReason, setRollbackReason] = useState('');
  const [mobileActionSheetOpen, setMobileActionSheetOpen] = useState(false);

  const loadQueue = useCallback(async (signal?: AbortSignal) => {
    setQueueLoading(true);
    setQueueError(null);
    try {
      const res = await fetchIdentityReviewQueue(
        {
          resolution_status: statusFilter || undefined,
          match_classification: classFilter || undefined,
          pilot_state: stateFilter || undefined,
          pilot_district: districtFilter || undefined,
          rejection_category: rejFilter || undefined,
          assigned_to_user_id: assigneeFilter || undefined,
          sort_by: sortBy || 'created_desc',
          search: searchFilter || undefined,
          limit: 12,
          offset,
        },
        signal
      );
      if (signal?.aborted) return;
      setItems(res.items);
      setTotal(res.total);
      if (res.available_states) setAvailableStates(res.available_states);
      setCountsByClass(res.counts_by_classification || {});
      setCountsByRes(res.counts_by_resolution || {});
      if (res.items.length > 0 && !res.items.some((x) => x.id === selectedId)) {
        setSelectedId(res.items[0].id);
      } else if (res.items.length === 0) {
        setSelectedId('');
        setContextData(null);
      }
    } catch (err: any) {
      if (err?.name === 'AbortError' || err?.name === 'CanceledError') return;
      setQueueError(formatApiError(err, 'Failed to load identity review queue.'));
    } finally {
      setQueueLoading(false);
    }
  }, [
    assigneeFilter,
    classFilter,
    districtFilter,
    offset,
    rejFilter,
    searchFilter,
    selectedId,
    sortBy,
    stateFilter,
    statusFilter,
  ]);

  const loadContext = useCallback(async (revId: string, signal?: AbortSignal) => {
    if (!revId) {
      setContextData(null);
      return;
    }
    setCtxLoading(true);
    setCtxError(null);
    try {
      const res = await fetchIdentityReviewContext(revId, signal);
      if (signal?.aborted) return;
      setContextData(res);
      const firstCand = res.review_item.matched_market_id || res.review_item.candidate_market_ids[0] || '';
      setChosenTargetId(firstCand);
      setDuplicateIds(
        res.review_item.candidate_market_ids.filter((id) => id !== firstCand)
      );
      setApplyCoordinates(
        res.review_item.match_classification !== 'GEOMETRY_REJECTED'
      );
      if (res.review_item.match_classification === 'GEOMETRY_REJECTED') {
        setSelectedOutcome('GEOMETRY_RECHECK');
      } else {
        setSelectedOutcome('CONFIRMED_DISTINCT');
      }
    } catch (err: any) {
      if (err?.name === 'AbortError' || err?.name === 'CanceledError') return;
      setCtxError(formatApiError(err, 'Failed to load investigation context.'));
    } finally {
      setCtxLoading(false);
    }
  }, []);

  const loadGlobalHistory = useCallback(async (signal?: AbortSignal) => {
    setHistoryLoading(true);
    try {
      const res = await fetchIdentityReviewHistory({ limit: 25, offset: 0 }, signal);
      if (!signal?.aborted) {
        setGlobalHistory(res.items);
      }
    } catch {
      // keep existing silently if aborted
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadQueue(controller.signal);
    return () => controller.abort();
  }, [loadQueue]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    void loadContext(selectedId, controller.signal);
    return () => controller.abort();
  }, [loadContext, selectedId]);

  useEffect(() => {
    if (investigationTab === 'history') {
      const controller = new AbortController();
      void loadGlobalHistory(controller.signal);
      return () => controller.abort();
    }
  }, [investigationTab, loadGlobalHistory]);

  const outcomeSpec = useMemo(
    () => P19_PRIMARY_OUTCOMES.find((o) => o.value === selectedOutcome) || P19_PRIMARY_OUTCOMES[0],
    [selectedOutcome]
  );

  const rationaleCheck = useMemo(() => validateReviewRationale(rationale), [rationale]);
  const rollbackCheck = useMemo(() => validateReviewRationale(rollbackReason), [rollbackReason]);

  const activeItem = contextData?.review_item || items.find((i) => i.id === selectedId) || null;
  const isSettled = Boolean(
    activeItem &&
      ['CONFIRMED_DISTINCT', 'CONFIRMED_DUPLICATE', 'APPROVED_MATCH'].includes(activeItem.resolution_status)
  );

  const handleAssignToMe = async (priorityTier?: 'HIGH' | 'NORMAL' | 'LOW') => {
    if (!activeItem || !currentUserId) return;
    setBusy(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const isMine = activeItem.assigned_to_user_id === currentUserId && !priorityTier;
      const updated = await assignIdentityReviewItem(activeItem.id, {
        assigned_to_user_id: isMine ? null : currentUserId,
        priority_tier: priorityTier || activeItem.priority_tier || 'NORMAL',
        expected_version: activeItem.version,
      });
      setActionNotice(
        updated.assigned_to_user_id
          ? `Assigned ${updated.external_market_name} (${updated.priority_tier}) to you.`
          : `Released assignment on ${updated.external_market_name}.`
      );
      await loadQueue();
      await loadContext(activeItem.id);
    } catch (err: any) {
      setActionError(formatApiError(err, 'Reviewer assignment failed.'));
    } finally {
      setBusy(false);
    }
  };

  const executeResolve = async () => {
    if (!activeItem) return;
    if (!rationaleCheck.valid) {
      setActionError(rationaleCheck.error || 'Reviewer rationale required.');
      return;
    }
    if (outcomeSpec.requiresTarget && !chosenTargetId) {
      setActionError('Select a canonical target market ID from the candidates below.');
      return;
    }
    if (outcomeSpec.requiresDuplicates && duplicateIds.length === 0) {
      setActionError('Select at least one duplicate/alias canonical ID.');
      return;
    }

    setBusy(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const idemKey = `ui_${activeItem.id}_v${activeItem.version ?? 1}_${selectedOutcome}`.slice(0, 72);
      const res = await resolveIdentityReviewItem(activeItem.id, {
        resolution_status: selectedOutcome,
        matched_market_id:
          outcomeSpec.requiresTarget || selectedOutcome === 'SOURCE_CONFLICT' ? chosenTargetId : '',
        duplicate_market_ids: outcomeSpec.requiresDuplicates ? duplicateIds : [],
        notes: rationaleCheck.cleaned,
        evidence_refs: evidenceRef.trim() ? [evidenceRef.trim()] : [],
        apply_coordinates: outcomeSpec.supportsCoordinatePromotion ? applyCoordinates : false,
        expected_version: activeItem.version,
        idempotency_key: idemKey,
      });
      setConfirmResolveOpen(false);
      setMobileActionSheetOpen(false);
      setRationale('');
      setActionNotice(
        `Saved ${res.resolution_status} for ${res.external_market_name} (v${res.version ?? ''})${
          res.applied_batch_id ? ` · Verification batch ${res.applied_batch_id} applied.` : '.'
        }`
      );
      await loadQueue();
      await loadContext(activeItem.id);
      await loadGlobalHistory();
      onQueueMutated?.();
    } catch (err: any) {
      setConfirmResolveOpen(false);
      setMobileActionSheetOpen(false);
      setActionError(formatApiError(err, 'Resolution failed.'));
    } finally {
      setBusy(false);
    }
  };

  const executeRollback = async () => {
    if (!rollbackTargetItem || !rollbackCheck.valid) return;
    setBusy(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const res = await rollbackIdentityReviewItem(rollbackTargetItem.id, {
        notes: rollbackCheck.cleaned,
        expected_version: rollbackTargetItem.version,
      });
      setActionNotice(
        `Rolled back ${res.external_market_name} to ${res.resolution_status} cleanly.`
      );
      setRollbackTargetItem(null);
      setRollbackReason('');
      await loadQueue();
      await loadContext(res.id);
      await loadGlobalHistory();
      onQueueMutated?.();
    } catch (err: any) {
      setActionError(formatApiError(err, 'Rollback failed.'));
    } finally {
      setBusy(false);
    }
  };

  const qaStats = analytics?.review_queue_analytics;
  const openBacklogCount =
    qaStats?.open_backlog_count ??
    ((countsByRes.PENDING || 0) +
      (countsByRes.NEEDS_MORE_EVIDENCE || 0) +
      (countsByRes.GEOMETRY_RECHECK || 0) +
      (countsByRes.SOURCE_CONFLICT || 0));

  return (
    <Card
      title="P1.9 Human Market Identity Resolution Workspace"
      subtitle="Atomic multi-candidate disambiguation, polygon containment audit, explicit rationale & pre-image rollback"
      badge={<Badge tone="verified">{openBacklogCount} Open Backlog</Badge>}
    >
      <div className="space-y-4">
        <DataStateBanner
          tone="info"
          title="Zero Auto-Merge Policy · Full Pre-Image Reversal"
          detail="Every human decision runs inside a single serialized transaction with optimistic concurrency checks, preserves all canonical markets in agropulse_market.db, and logs reversible history."
        />

        {/* SLA & Workload Telemetry Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5 text-xs">
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Pending Initial Review</div>
            <div className="ap-font-mono text-base font-extrabold text-[var(--ap-text-primary)]">
              {formatIndianNumber(countsByRes.PENDING || 0)}
            </div>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Ambiguous Twins</div>
            <div className="ap-font-mono text-base font-extrabold text-[var(--ap-accent-teal)]">
              {formatIndianNumber(countsByClass.AMBIGUOUS_TWIN || 0)}
            </div>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Geometry Rejected</div>
            <div className="ap-font-mono text-base font-extrabold text-amber-600 dark:text-amber-300">
              {formatIndianNumber(countsByClass.GEOMETRY_REJECTED || 0)}
            </div>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Resolutions / Rollbacks</div>
            <div className="ap-font-mono text-base font-extrabold text-[var(--ap-text-primary)]">
              {qaStats?.total_resolutions ?? 0} / {qaStats?.total_rollbacks ?? 0}
            </div>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Duplicate Links</div>
            <div className="ap-font-mono text-base font-extrabold text-[var(--ap-text-primary)]">
              {qaStats?.active_duplicate_links ?? 0}
            </div>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
            <div className="text-[11px] text-[var(--ap-text-muted)]">Backlog Age (&lt;24h / 1-7d / &gt;7d)</div>
            <div className="ap-font-mono text-xs font-bold text-[var(--ap-text-secondary)] pt-0.5">
              {qaStats ? `${qaStats.ageing_buckets.under_24h} / ${qaStats.ageing_buckets.days_1_to_7} / ${qaStats.ageing_buckets.over_7d}` : '—'}
            </div>
          </div>
        </div>

        {/* Filter Bar (Responsive Grid) */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
          <SelectControl
            id="p19-status-filter"
            label="Outcome Filter"
            value={statusFilter}
            options={[
              { value: 'PENDING', label: 'Pending Triage' },
              { value: 'OPEN_BACKLOG', label: 'All Open Backlog' },
              { value: 'CONFIRMED_DISTINCT', label: 'Confirmed Distinct' },
              { value: 'CONFIRMED_DUPLICATE', label: 'Confirmed Duplicate' },
              { value: 'NEEDS_MORE_EVIDENCE', label: 'Needs More Evidence' },
              { value: 'GEOMETRY_RECHECK', label: 'Geometry Recheck' },
              { value: 'SOURCE_CONFLICT', label: 'Source Conflict' },
              { value: 'UNRESOLVED', label: 'Unresolved' },
              { value: '', label: 'All Outcomes' },
            ]}
            onChange={(e) => {
              setOffset(0);
              setStatusFilter(e.target.value);
            }}
          />
          <SelectControl
            id="p19-type-filter"
            label="Classification"
            value={classFilter}
            options={[
              { value: '', label: 'All Classifications' },
              { value: 'AMBIGUOUS_TWIN', label: 'AMBIGUOUS_TWIN' },
              { value: 'GEOMETRY_REJECTED', label: 'GEOMETRY_REJECTED' },
            ]}
            onChange={(e) => {
              setOffset(0);
              setClassFilter(e.target.value);
            }}
          />
          <SelectControl
            id="p19-state-filter"
            label="State / UT"
            value={stateFilter}
            options={[
              { value: '', label: 'All States' },
              ...availableStates.map((s) => ({ value: s, label: s })),
            ]}
            onChange={(e) => {
              setOffset(0);
              setStateFilter(e.target.value);
            }}
          />
          <SelectControl
            id="p19-sort-filter"
            label="Sort Order"
            value={sortBy}
            options={[
              { value: 'priority_desc', label: 'Priority & Oldest First' },
              { value: 'age_asc', label: 'Oldest Ageing First' },
              { value: 'candidates_desc', label: 'Most Canonical Candidates' },
              { value: 'state_asc', label: 'State / District A–Z' },
              { value: 'created_desc', label: 'Newest First' },
            ]}
            onChange={(e) => {
              setOffset(0);
              setSortBy(e.target.value);
            }}
          />
          <SelectControl
            id="p19-rej-filter"
            label="Rejection Cause"
            value={rejFilter}
            options={[
              { value: '', label: 'All Causes' },
              { value: 'DUPLICATE_COORDS_OR_SAME_GEOMETRY', label: 'Duplicate Coords / Same Geom' },
              { value: 'OUTSIDE_STORED_DISTRICT_POLYGON', label: 'Outside Stored Polygon' },
            ]}
            onChange={(e) => {
              setOffset(0);
              setRejFilter(e.target.value);
            }}
          />
          <SelectControl
            id="p19-assignee-filter"
            label="Reviewer Assignment"
            value={assigneeFilter}
            options={[
              { value: '', label: 'All Reviewers' },
              { value: 'UNASSIGNED', label: 'Unassigned Only' },
              ...(currentUserId ? [{ value: currentUserId, label: 'Assigned To Me' }] : []),
            ]}
            onChange={(e) => {
              setOffset(0);
              setAssigneeFilter(e.target.value);
            }}
          />
          <FormField
            id="p19-district-filter"
            label="District"
            inputProps={{
              value: districtFilter,
              placeholder: 'Filter district...',
              onChange: (e) => {
                setOffset(0);
                setDistrictFilter(e.target.value);
              },
            }}
          />
          <FormField
            id="p19-search-filter"
            label="Search Name / ID"
            inputProps={{
              value: searchFilter,
              placeholder: 'Market name, ID, note...',
              onChange: (e) => {
                setOffset(0);
                setSearchFilter(e.target.value);
              },
            }}
          />
        </div>

        {/* Mobile App-Style Reviewer Shell Bar (< lg) */}
        <div
          role="tablist"
          aria-label="Mobile Reviewer Workspace Views"
          className="lg:hidden grid grid-cols-4 gap-1 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-1 text-[10px]"
        >
          {(
            [
              { id: 'queue', label: 'Queue', icon: ClipboardCheck },
              { id: 'compare', label: 'Compare', icon: GitCompare },
              { id: 'geometry', label: 'Polygon', icon: MapPin },
              { id: 'history', label: 'History', icon: History },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            const active =
              t.id === 'queue'
                ? !mobileShowingDetail
                : mobileShowingDetail && investigationTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  if (t.id === 'queue') {
                    setMobileShowingDetail(false);
                  } else {
                    setInvestigationTab(t.id);
                    setMobileShowingDetail(true);
                  }
                }}
                className={`min-h-[44px] flex flex-col items-center justify-center gap-0.5 rounded px-0.5 py-1 font-semibold cursor-pointer ${
                  active
                    ? 'bg-[var(--ap-accent-teal)] text-white'
                    : 'text-[var(--ap-text-secondary)]'
                }`}
              >
                <Icon size={14} />
                <span className="truncate max-w-full">{t.label}</span>
              </button>
            );
          })}
        </div>

        {actionError ? <ErrorState message={actionError} onRetry={() => setActionError(null)} /> : null}
        {actionNotice ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-emerald-500/40 bg-emerald-50/70 dark:bg-emerald-950/40 px-3 py-2 text-xs font-semibold text-emerald-900 dark:text-emerald-200">
            {actionNotice}
          </div>
        ) : null}

        {/* Split Desktop / Tabbed Mobile Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* LEFT PANE: Filterable Queue List */}
          <div className={`lg:col-span-4 space-y-2.5 min-w-0 ${mobileShowingDetail ? 'hidden lg:block' : 'block'}`}>
            <div className="flex items-center justify-between text-xs font-bold text-[var(--ap-text-secondary)]">
              <span>Queue Items ({formatIndianNumber(total)})</span>
              <span>Page {Math.floor(offset / 12) + 1}</span>
            </div>

            {queueLoading ? (
              <LoadingState label="Loading review queue..." rows={4} />
            ) : queueError ? (
              <ErrorState message={queueError} onRetry={() => void loadQueue()} />
            ) : items.length === 0 ? (
              <EmptyState title="No review items match" description="Broaden state, status, or search filters." />
            ) : (
              <div className="space-y-2 max-h-[580px] overflow-y-auto pr-0.5">
                {items.map((it) => {
                  const selected = it.id === selectedId;
                  return (
                    <button
                      key={it.id}
                      type="button"
                      onClick={() => {
                        setSelectedId(it.id);
                        setActionError(null);
                        setInvestigationTab('compare');
                        setMobileShowingDetail(true);
                      }}
                      className={`w-full text-left rounded-[var(--ap-radius-sm)] border p-2.5 text-xs transition-colors cursor-pointer space-y-1.5 ${
                        selected
                          ? 'border-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)]'
                          : 'border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] hover:border-[var(--ap-border-strong)]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-bold text-[var(--ap-text-primary)] truncate">
                            {it.external_market_name}
                          </div>
                          <div className="text-[11px] text-[var(--ap-text-muted)] truncate">
                            {it.external_district}, {it.external_state}
                          </div>
                        </div>
                        <Badge tone={badgeToneForReviewOutcome(it.resolution_status)}>
                          {it.resolution_status}
                        </Badge>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone={it.match_classification === 'GEOMETRY_REJECTED' ? 'warning' : 'info'}>
                          {it.match_classification}
                        </Badge>
                        <span className="text-[11px] text-[var(--ap-text-secondary)]">
                          {it.affected_canonical_count ?? it.candidate_market_ids.length} cands · v{it.version ?? 1}
                        </span>
                        {it.priority_tier && it.priority_tier !== 'NORMAL' ? (
                          <Badge tone={it.priority_tier === 'HIGH' ? 'error' : 'neutral'}>{it.priority_tier}</Badge>
                        ) : null}
                      </div>
                      {it.assigned_to_email ? (
                        <div className="text-[10px] text-[var(--ap-text-muted)] flex items-center gap-1 truncate">
                          <UserCheck size={11} /> Assignee: {it.assigned_to_email}
                        </div>
                      ) : null}
                    </button>
                  );
                })}
              </div>
            )}

            {total > 12 ? (
              <div className="flex items-center justify-between text-xs pt-1">
                <span className="text-[var(--ap-text-muted)]">
                  {offset + 1}–{Math.min(offset + items.length, total)} of {total}
                </span>
                <div className="flex gap-1.5">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={offset === 0 || queueLoading}
                    onClick={() => setOffset((o) => Math.max(0, o - 12))}
                  >
                    Prev
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={offset + 12 >= total || queueLoading}
                    onClick={() => setOffset((o) => o + 12)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            ) : null}
          </div>

          {/* RIGHT PANE: Investigation & Resolution Workspace */}
          <div className={`lg:col-span-8 space-y-3 min-w-0 ${!mobileShowingDetail ? 'hidden lg:block' : 'block'}`}>
            {!activeItem ? (
              <EmptyState
                title="Select a queue item to investigate"
                description="Choose an entry from the queue list to compare candidate identities, inspect district polygons, and submit audited decisions."
              />
            ) : ctxLoading ? (
              <LoadingState label="Loading candidate identity, prices, and boundary geometry..." rows={5} />
            ) : ctxError ? (
              <ErrorState message={ctxError} onRetry={() => void loadContext(activeItem.id)} />
            ) : contextData ? (
              <div className="space-y-3">
                {/* Item Header + Reviewer Claim / Rollback Controls */}
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2.5">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-bold text-sm text-[var(--ap-text-primary)]">
                        {activeItem.external_market_name}
                      </h3>
                      <Badge tone={badgeToneForReviewOutcome(activeItem.resolution_status)}>
                        {activeItem.resolution_status}
                      </Badge>
                      <Badge tone="neutral">v{activeItem.version ?? 1}</Badge>
                    </div>
                    <div className="text-[11px] text-[var(--ap-text-secondary)]">
                      {activeItem.external_district}, {activeItem.external_state} · Source ID:{' '}
                      <span className="ap-font-mono">{activeItem.external_record_id}</span> · Coords:{' '}
                      <span className="ap-font-mono">
                        {activeItem.external_lat != null && activeItem.external_lng != null
                          ? `${activeItem.external_lat.toFixed(5)}, ${activeItem.external_lng.toFixed(5)}`
                          : 'None'}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {currentUserId ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleAssignToMe()}
                      >
                        {activeItem.assigned_to_user_id === currentUserId ? 'Unassign' : 'Claim Item'}
                      </Button>
                    ) : null}
                    <Button
                      size="sm"
                      variant={activeItem.priority_tier === 'HIGH' ? 'primary' : 'subtle'}
                      disabled={busy}
                      onClick={() =>
                        void handleAssignToMe(activeItem.priority_tier === 'HIGH' ? 'NORMAL' : 'HIGH')
                      }
                    >
                      {activeItem.priority_tier === 'HIGH' ? 'Priority: HIGH' : 'Mark HIGH'}
                    </Button>
                    {contextData.resolution_history.some(
                      (h) => h.action_type === 'RESOLVE' && !h.rolled_back_at
                    ) ? (
                      <Button
                        size="sm"
                        variant="danger"
                        iconLeft={<RotateCcw size={13} />}
                        disabled={busy}
                        onClick={() => {
                          setRollbackTargetItem(activeItem);
                          setRollbackReason('');
                        }}
                      >
                        Rollback
                      </Button>
                    ) : null}
                  </div>
                </div>

                {/* Desktop Investigation Tab Bar */}
                <div className="hidden lg:flex items-center gap-1.5 border-b border-[var(--ap-border-subtle)] pb-2 text-xs">
                  {(
                    [
                      { id: 'compare', label: `Identity Comparison (${contextData.candidates.length})`, icon: GitCompare },
                      {
                        id: 'geometry',
                        label: `Geometry & Polygons (${contextData.geometry_investigation.containment_checks.length})`,
                        icon: MapPin,
                      },
                      {
                        id: 'history',
                        label: `Audit History (${contextData.resolution_history.length})`,
                        icon: History,
                      },
                    ] as const
                  ).map((tb) => {
                    const Icon = tb.icon;
                    const active = investigationTab === tb.id;
                    return (
                      <button
                        key={tb.id}
                        type="button"
                        onClick={() => setInvestigationTab(tb.id)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[var(--ap-radius-sm)] font-semibold cursor-pointer ${
                          active
                            ? 'bg-[var(--ap-accent-teal)] text-white'
                            : 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)]'
                        }`}
                      >
                        <Icon size={13} />
                        <span>{tb.label}</span>
                      </button>
                    );
                  })}
                </div>

                {/* TAB 1: Side-by-Side Candidate Identity Comparison */}
                {investigationTab === 'compare' ? (
                  <div className="space-y-3">
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5 text-xs space-y-1 bg-[var(--ap-bg-surface)]">
                      <div className="font-bold text-[var(--ap-text-primary)]">External Source & Rejection Context</div>
                      <div className="text-[11px] text-[var(--ap-text-secondary)]">
                        {contextData.external_source?.source_name || activeItem.source_id} · Publication:{' '}
                        {contextData.external_source?.last_updated_date || 'N/A'}
                      </div>
                      <div className="text-[11px] text-amber-800 dark:text-amber-300 font-medium">
                        {activeItem.resolution_note}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {contextData.candidates.map((cand) => {
                        const isTarget = chosenTargetId === cand.market_id;
                        const isDup = duplicateIds.includes(cand.market_id);
                        return (
                          <div
                            key={cand.market_id}
                            className={`rounded-[var(--ap-radius-sm)] border p-2.5 text-xs space-y-1.5 ${
                              isTarget
                                ? 'border-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)]'
                                : 'border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]'
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <div className="font-bold text-[var(--ap-text-primary)] truncate">
                                  {cand.market_name}
                                </div>
                                <div className="text-[10px] ap-font-mono text-[var(--ap-text-muted)] break-all">
                                  {cand.market_id}
                                </div>
                              </div>
                              <Badge tone={badgeToneForGeoStatus(cand.verification_status)}>
                                {cand.verification_status}
                              </Badge>
                            </div>
                            <div className="text-[11px] text-[var(--ap-text-secondary)] space-y-0.5">
                              <div>
                                District/State: <span className="font-semibold">{cand.canonical_district}, {cand.canonical_state}</span>
                              </div>
                              <div>
                                Observations: <span className="ap-font-mono font-bold">{cand.observation_count}</span>
                                {cand.latest_modal_price != null
                                  ? ` · Latest: ${cand.latest_commodity} ${formatInrCurrency(cand.latest_modal_price)} (${cand.latest_observed_at})`
                                  : ' · No recorded price rows'}
                              </div>
                              <div>
                                Current Coords: <span className="ap-font-mono">{cand.lat != null && cand.lng != null ? `${cand.lat.toFixed(4)}, ${cand.lng.toFixed(4)}` : 'Unlocated'}</span>
                                {cand.distance_to_external_km != null ? ` · Delta: ${cand.distance_to_external_km} km` : ''}
                              </div>
                            </div>
                            <div className="flex flex-wrap items-center gap-2 pt-1">
                              <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold cursor-pointer">
                                <input
                                  type="radio"
                                  name="p19_primary_target"
                                  checked={isTarget}
                                  onChange={() => {
                                    setChosenTargetId(cand.market_id);
                                    setDuplicateIds((prev) => prev.filter((x) => x !== cand.market_id));
                                  }}
                                />
                                Primary Target
                              </label>
                              {selectedOutcome === 'CONFIRMED_DUPLICATE' && !isTarget ? (
                                <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold cursor-pointer">
                                  <input
                                    type="checkbox"
                                    checked={isDup}
                                    onChange={(e) => {
                                      setDuplicateIds((prev) =>
                                        e.target.checked
                                          ? Array.from(new Set([...prev, cand.market_id]))
                                          : prev.filter((x) => x !== cand.market_id)
                                      );
                                    }}
                                  />
                                  Duplicate / Alias
                                </label>
                              ) : null}
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Sibling Queue & Nearby 5km Diagnostics */}
                    {(contextData.duplicate_investigation.sibling_queue_items.length > 0 ||
                      contextData.duplicate_investigation.nearby_canonical_within_5km.length > 0) ? (
                      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5 text-xs space-y-1.5">
                        <div className="font-bold text-[var(--ap-text-primary)]">
                          Duplicate Coordinate & Proximity Signals (≤ 5 km)
                        </div>
                        {contextData.duplicate_investigation.sibling_queue_items.length > 0 ? (
                          <div className="text-[11px] text-amber-800 dark:text-amber-300">
                            Sibling queue collisions within 2 km:{' '}
                            {contextData.duplicate_investigation.sibling_queue_items
                              .map((s) => `${s.external_market_name} (${s.distance_m}m, ${s.resolution_status})`)
                              .join('; ')}
                          </div>
                        ) : null}
                        {contextData.duplicate_investigation.nearby_canonical_within_5km.length > 0 ? (
                          <div className="text-[11px] text-[var(--ap-text-secondary)]">
                            Nearby canonical markets:{' '}
                            {contextData.duplicate_investigation.nearby_canonical_within_5km
                              .slice(0, 5)
                              .map((n) => `${n.market_name} (${n.distance_km} km, ${n.verification_status})`)
                              .join(' · ')}
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                {/* TAB 2: Geometry & Polygon Investigation */}
                {investigationTab === 'geometry' ? (
                  <div className="space-y-2.5">
                    <ReviewPolygonPreviewMap
                      externalLat={activeItem.external_lat}
                      externalLng={activeItem.external_lng}
                      externalName={activeItem.external_market_name}
                      candidates={contextData.candidates}
                      boundaryGeoJson={contextData.geometry_investigation.boundary_geojson}
                    />
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5 text-xs space-y-1.5">
                      <div className="font-bold">Stored LGD Boundary Containment Checks</div>
                      {contextData.geometry_investigation.containment_checks.length === 0 ? (
                        <div className="text-[11px] text-[var(--ap-text-muted)]">
                          No stored WGS84 district/state polygon geometry matched this candidate area.
                        </div>
                      ) : (
                        <div className="space-y-1">
                          {contextData.geometry_investigation.containment_checks.map((chk, idx) => (
                            <div
                              key={`${chk.geometry_id}_${idx}`}
                              className="flex flex-wrap items-center justify-between gap-2 text-[11px] border-b last:border-b-0 border-[var(--ap-border-subtle)] pb-1"
                            >
                              <span className="min-w-0 break-all">
                                <strong>{chk.feature_name || chk.area_id}</strong> ({chk.adm_level}) · Candidate{' '}
                                <span className="ap-font-mono break-all">{chk.market_id}</span>
                              </span>
                              <div className="flex items-center gap-2">
                                {chk.distance_to_boundary_centroid_km != null ? (
                                  <span className="ap-font-mono text-[var(--ap-text-muted)]">
                                    Centroid Δ {chk.distance_to_boundary_centroid_km} km
                                  </span>
                                ) : null}
                                <Badge tone={chk.external_point_inside ? 'verified' : 'warning'}>
                                  {chk.external_point_inside ? 'Inside Polygon' : 'Outside Polygon'}
                                </Badge>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ) : null}

                {/* TAB 3: Item & Global Audit History */}
                {investigationTab === 'history' ? (
                  <div className="space-y-3 text-xs">
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5 space-y-2">
                      <div className="font-bold">Item Decision Timeline ({contextData.resolution_history.length})</div>
                      {contextData.resolution_history.length === 0 ? (
                        <EmptyState title="No prior decisions on this item" description="This queue item is still awaiting initial review." />
                      ) : (
                        <div className="space-y-2">
                          {contextData.resolution_history.map((h) => (
                            <div
                              key={h.id}
                              className="rounded border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2 space-y-1"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-1.5">
                                  <Badge tone={h.action_type === 'ROLLBACK' ? 'error' : 'verified'}>
                                    {h.action_type}
                                  </Badge>
                                  <span className="font-bold">
                                    {h.previous_resolution_status} → {h.new_resolution_status}
                                  </span>
                                  <span className="ap-font-mono text-[10px] text-[var(--ap-text-muted)]">
                                    (v{h.version_before} → v{h.version_after})
                                  </span>
                                </div>
                                <span className="text-[11px] text-[var(--ap-text-muted)]">
                                  {h.actor_email || h.actor_user_id} · {h.created_at.slice(0, 19).replace('T', ' ')}
                                </span>
                              </div>
                              <p className="text-[11px] text-[var(--ap-text-secondary)]">{h.new_resolution_note}</p>
                              {h.rolled_back_at ? (
                                <div className="text-[10px] text-rose-700 dark:text-rose-300">
                                  Rolled back at {h.rolled_back_at.slice(0, 19).replace('T', ' ')}: {h.rollback_reason}
                                </div>
                              ) : null}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5 space-y-2">
                      <div className="font-bold flex items-center gap-1.5">
                        <Clock size={13} /> Recent Team Audit Log ({globalHistory.length})
                      </div>
                      {historyLoading ? (
                        <LoadingState label="Loading recent review history..." rows={2} />
                      ) : globalHistory.length === 0 ? (
                        <EmptyState title="No team resolutions yet" description="Confirmed resolutions and reversals appear here with actor & timestamp." />
                      ) : (
                        <div className="space-y-1.5 max-h-48 overflow-y-auto">
                          {globalHistory.map((gh) => (
                            <div
                              key={gh.id}
                              className="flex flex-wrap items-center justify-between gap-2 text-[11px] border-b last:border-b-0 border-[var(--ap-border-subtle)] pb-1"
                            >
                              <span>
                                <strong>{gh.external_market_name || gh.review_id}</strong>: {gh.previous_resolution_status} →{' '}
                                <strong>{gh.new_resolution_status}</strong>
                              </span>
                              <span className="text-[var(--ap-text-muted)]">
                                {gh.actor_email || gh.actor_user_id} · {gh.created_at.slice(0, 10)}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ) : null}

                {/* Human Resolution & Rationale Panel */}
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-default)] bg-[var(--ap-bg-surface)] p-3 space-y-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-bold flex items-center gap-1.5">
                      <ShieldAlert size={14} className="text-[var(--ap-accent-teal)]" />
                      <span>Submit Human Review Decision</span>
                    </div>
                    {isSettled ? (
                      <Badge tone="warning">Already Settled — Rollback Required Before Change</Badge>
                    ) : null}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <SelectControl
                      id="p19-outcome-select"
                      label="Policy Outcome"
                      value={selectedOutcome}
                      disabled={isSettled || busy}
                      options={P19_PRIMARY_OUTCOMES.map((o) => ({ value: o.value, label: o.label }))}
                      onChange={(e) => setSelectedOutcome(e.target.value as P19ReviewOutcome)}
                    />
                    <FormField
                      id="p19-evidence-ref"
                      label="Evidence / Source Reference"
                      inputProps={{
                        value: evidenceRef,
                        disabled: isSettled || busy,
                        placeholder: 'e.g. bhuvan_mandis_2026_12 or state_apmc_dir',
                        onChange: (e) => setEvidenceRef(e.target.value),
                      }}
                    />
                  </div>

                  <p className="text-[11px] text-[var(--ap-text-secondary)]">{outcomeSpec.description}</p>

                  {outcomeSpec.supportsCoordinatePromotion ? (
                    <label className="flex items-center gap-2 text-xs font-medium cursor-pointer">
                      <input
                        id="p19-apply-coords"
                        name="apply_coordinates"
                        type="checkbox"
                        checked={applyCoordinates}
                        disabled={
                          isSettled ||
                          busy ||
                          activeItem.rejection_category === 'DUPLICATE_COORDS_OR_SAME_GEOMETRY'
                        }
                        onChange={(e) => setApplyCoordinates(e.target.checked)}
                      />
                      <span>
                        Promote Bhuvan coordinates to VERIFIED point cleanly (blocked automatically on duplicate/outside geometry)
                      </span>
                    </label>
                  ) : null}

                  <div className="space-y-1">
                    <label htmlFor="p19-rationale-input" className="font-semibold text-[var(--ap-text-secondary)]">
                      Mandatory Reviewer Rationale (min 8 chars, no placeholders)
                    </label>
                    <textarea
                      id="p19-rationale-input"
                      name="p19_rationale"
                      rows={2}
                      disabled={isSettled || busy}
                      value={rationale}
                      onChange={(e) => setRationale(e.target.value)}
                      placeholder="Explain concrete evidence matching canonical vs external facility..."
                      className="w-full rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-default)] bg-[var(--ap-bg-subtle)] px-2.5 py-2 text-xs text-[var(--ap-text-primary)]"
                    />
                    {rationale.trim().length > 0 && !rationaleCheck.valid ? (
                      <div className="text-[11px] text-rose-600 dark:text-rose-300">{rationaleCheck.error}</div>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      iconLeft={<CheckCircle2 size={14} />}
                      disabled={isSettled || busy || !rationaleCheck.valid}
                      onClick={() => {
                        if (window.innerWidth < 768) {
                          setMobileActionSheetOpen(true);
                        } else {
                          setConfirmResolveOpen(true);
                        }
                      }}
                    >
                      Review & Confirm Decision
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {/* Desktop Explicit Resolution Confirmation */}
      <ConfirmDialog
        open={confirmResolveOpen && Boolean(activeItem)}
        title={`Confirm ${selectedOutcome}: ${activeItem?.external_market_name ?? ''}`}
        description={`Target Market: ${chosenTargetId || 'None'} · Duplicate Links: ${
          outcomeSpec.requiresDuplicates ? duplicateIds.join(', ') || 'None' : 'None'
        } · Rationale: "${rationaleCheck.cleaned}"`}
        confirmLabel={busy ? 'Saving...' : 'Commit Atomic Decision'}
        danger={selectedOutcome === 'SOURCE_CONFLICT'}
        onConfirm={() => void executeResolve()}
        onCancel={() => setConfirmResolveOpen(false)}
      />

      {/* Mobile Bottom Sheet Confirmation */}
      <DetailSheet
        open={mobileActionSheetOpen && Boolean(activeItem)}
        title={`Confirm ${outcomeSpec.shortLabel}`}
        subtitle={activeItem ? `${activeItem.external_market_name} (${activeItem.external_district})` : ''}
        onClose={() => setMobileActionSheetOpen(false)}
      >
        <div className="space-y-3 text-xs">
          <div>
            <strong>Outcome:</strong> {outcomeSpec.label}
          </div>
          <div>
            <strong>Target Canonical ID:</strong> <span className="ap-font-mono">{chosenTargetId || 'None'}</span>
          </div>
          {outcomeSpec.requiresDuplicates ? (
            <div>
              <strong>Duplicate Aliases:</strong> <span className="ap-font-mono">{duplicateIds.join(', ') || 'None'}</span>
            </div>
          ) : null}
          <div>
            <strong>Rationale:</strong> {rationaleCheck.cleaned}
          </div>
          <div className="flex gap-2 pt-2">
            <Button size="sm" variant="primary" disabled={busy} onClick={() => void executeResolve()}>
              Confirm & Save
            </Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => setMobileActionSheetOpen(false)}>
              Cancel
            </Button>
          </div>
        </div>
      </DetailSheet>

      {/* Pre-Image Rollback Dialog */}
      <DetailSheet
        open={Boolean(rollbackTargetItem)}
        title={`Reverse Resolution: ${rollbackTargetItem?.external_market_name ?? ''}`}
        subtitle="Atomically restores prior queue status, removes active duplicate links & rolls back linked batch"
        onClose={() => setRollbackTargetItem(null)}
      >
        <div className="space-y-3 text-xs">
          <div className="space-y-1">
            <label htmlFor="p19-rollback-reason" className="font-semibold">
              Mandatory Rollback Rationale
            </label>
            <textarea
              id="p19-rollback-reason"
              name="p19_rollback_reason"
              rows={2}
              value={rollbackReason}
              onChange={(e) => setRollbackReason(e.target.value)}
              placeholder="Explain why this resolution must be reversed..."
              className="w-full rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-default)] bg-[var(--ap-bg-subtle)] px-2.5 py-2 text-xs"
            />
            {rollbackReason.trim().length > 0 && !rollbackCheck.valid ? (
              <div className="text-[11px] text-rose-600 dark:text-rose-300">{rollbackCheck.error}</div>
            ) : null}
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="danger"
              disabled={busy || !rollbackCheck.valid}
              onClick={() => void executeRollback()}
            >
              Confirm Atomic Rollback
            </Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => setRollbackTargetItem(null)}>
              Cancel
            </Button>
          </div>
        </div>
      </DetailSheet>
    </Card>
  );
};

export default IdentityResolutionWorkspace;
