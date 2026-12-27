import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, FileSpreadsheet, PlayCircle, RotateCcw, ShieldCheck, Upload } from 'lucide-react';
import {
  approveGeoEnrichmentBatch,
  fetchGeoEnrichmentBatch,
  fetchGeoEnrichmentBatches,
  fetchIdentityReviewQueue,
  fetchMarketCoverageDashboard,
  resolveIdentityReviewItem,
  rollbackGeoEnrichmentBatch,
  runGeoPilotReconciliation,
  stageGeoEnrichmentCsvDryRun,
  stageGeoEnrichmentDryRun,
} from '../../api/geoService';
import type {
  GeoEnrichmentBatch,
  MarketCoverageDashboardResponse,
  MarketIdentityReviewItem,
} from '../../types/geoExplorer';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FormField,
  SelectControl,
} from '../ui';

export const GeoEnrichmentAdminCard: React.FC = () => {
  const [coverage, setCoverage] = useState<MarketCoverageDashboardResponse | null>(null);
  const [batches, setBatches] = useState<GeoEnrichmentBatch[]>([]);
  const [selectedBatch, setSelectedBatch] = useState<GeoEnrichmentBatch | null>(null);
  const [reviewItems, setReviewItems] = useState<MarketIdentityReviewItem[]>([]);
  const [reviewTotal, setReviewTotal] = useState(0);
  const [reviewStatusFilter, setReviewStatusFilter] = useState<'PENDING' | 'APPROVED_MATCH' | 'REJECTED' | ''>('PENDING');
  const [selectedCandidateMap, setSelectedCandidateMap] = useState<Record<string, string>>({});

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [sourceName, setSourceName] = useState('');
  const [sourceRef, setSourceRef] = useState('');
  const [marketId, setMarketId] = useState('');
  const [latInput, setLatInput] = useState('');
  const [lngInput, setLngInput] = useState('');
  const [proposedStatus, setProposedStatus] = useState<'CANDIDATE' | 'VERIFIED'>('CANDIDATE');
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    kind: 'approve' | 'rollback';
    batchId: string;
  } | null>(null);

  const loadState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [covRes, batchRes, revRes] = await Promise.all([
        fetchMarketCoverageDashboard(),
        fetchGeoEnrichmentBatches(15),
        fetchIdentityReviewQueue({ resolution_status: reviewStatusFilter || undefined, limit: 15 }),
      ]);
      setCoverage(covRes);
      setBatches(batchRes.batches || []);
      setReviewItems(revRes.items || []);
      setReviewTotal(revRes.total || 0);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load geospatial enrichment staging state.');
    } finally {
      setLoading(false);
    }
  }, [reviewStatusFilter]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleStageDryRun = async () => {
    setError(null);
    setNotice(null);
    if (!sourceName.trim() || !marketId.trim()) {
      setError('Source Name and Canonical Market ID are required to stage a dry-run batch.');
      return;
    }
    const lat = Number(latInput);
    const lng = Number(lngInput);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      setError('Valid finite latitude and longitude numbers are required.');
      return;
    }
    setBusy(true);
    try {
      const batch = await stageGeoEnrichmentDryRun({
        source_name: sourceName.trim(),
        source_reference: sourceRef.trim(),
        verification_method: 'ADMIN_CONTROLLED_IMPORT',
        rows: [
          {
            market_id: marketId.trim(),
            lat,
            lng,
            coordinate_granularity: 'market_point',
            proposed_status: proposedStatus,
            source_reference: sourceRef.trim(),
          },
        ],
      });
      setSelectedBatch(batch);
      setNotice(`Staged dry-run batch ${batch.id}. Review disposition before approval.`);
      await loadState();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Dry-run staging failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleStageCsvDryRun = async () => {
    setError(null);
    setNotice(null);
    if (!csvFile || !sourceName.trim()) {
      setError('Select a .csv file and provide Authoritative Source Name before CSV staging.');
      return;
    }
    setBusy(true);
    try {
      const batch = await stageGeoEnrichmentCsvDryRun(csvFile, {
        source_name: sourceName.trim(),
        source_reference: sourceRef.trim(),
        verification_method: 'ADMIN_CSV_IMPORT',
      });
      setSelectedBatch(batch);
      setCsvFile(null);
      setNotice(`Staged CSV dry-run batch ${batch.id}. Review results before approval.`);
      await loadState();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'CSV dry-run validation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunPilotDryRun = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const summary = await runGeoPilotReconciliation({
        source_id: 'isro_bhuvan_mandis_iom',
        pilot_states: ['Telangana', 'Karnataka', 'Gujarat', 'Punjab'],
        stage_exact_matches: true,
      });
      setNotice(
        `Pilot ${summary.pilot_id} finished: ${summary.totals.exact_1to1_staged} 1:1 points staged in batch ${summary.staged_batch_id}; ${summary.totals.ambiguous_held_for_review} ambiguous markets held in review queue.`
      );
      await loadState();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Pilot execution failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleResolveReview = async (
    item: MarketIdentityReviewItem,
    resolution: 'APPROVED_MATCH' | 'REJECTED' | 'DEFERRED'
  ) => {
    setError(null);
    setNotice(null);
    const chosenId = selectedCandidateMap[item.id] || item.candidate_market_ids[0] || item.matched_market_id;
    if (resolution === 'APPROVED_MATCH' && !chosenId) {
      setError('Select or enter a target canonical market ID to approve a review item.');
      return;
    }
    setBusy(true);
    try {
      const updated = await resolveIdentityReviewItem(item.id, {
        resolution_status: resolution,
        matched_market_id: chosenId,
        notes: `Admin review action: ${resolution}`,
      });
      setNotice(`Review item ${updated.external_market_name} marked ${updated.resolution_status}.`);
      await loadState();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to resolve review item.');
    } finally {
      setBusy(false);
    }
  };

  const executeBatchAction = async () => {
    if (!confirmAction) return;
    setBusy(true);
    setError(null);
    try {
      const updated =
        confirmAction.kind === 'approve'
          ? await approveGeoEnrichmentBatch(confirmAction.batchId, 'Approved via Admin Data Lab')
          : await rollbackGeoEnrichmentBatch(confirmAction.batchId, 'Rolled back via Admin Data Lab');
      setSelectedBatch(updated);
      setNotice(
        confirmAction.kind === 'approve'
          ? `Approved enrichment batch ${updated.id}.`
          : `Rolled back enrichment batch ${updated.id}.`
      );
      setConfirmAction(null);
      await loadState();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Batch action failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="P1.6 / P1.7 Geospatial Acquisition, Review Queue & Batch Approval"
      subtitle="Source Acquisition -> Identity Reconciliation -> Dry-Run -> Explicit Admin Approval -> Rollback"
      badge={<Badge tone="verified">Admin Audit Logged</Badge>}
      headerActions={
        <div className="flex flex-wrap gap-2 items-center">
          <Button size="sm" variant="secondary" iconLeft={<PlayCircle size={13} />} onClick={handleRunPilotDryRun} disabled={busy}>
            Run 4-State Pilot Dry-Run
          </Button>
          <Link to="/explorer" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
            Open Global Explorer
          </Link>
        </div>
      }
    >
      <div className="space-y-4">
        {error ? <ErrorState message={error} onRetry={loadState} /> : null}
        {notice ? (
          <div role="status" className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-status-success-bg)] px-3 py-2 text-xs font-semibold text-[var(--ap-status-success)]">
            {notice}
          </div>
        ) : null}

        {coverage ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
            <div className="p-2.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]">
              <div className="text-[10px] text-[var(--ap-text-muted)]">Total Markets</div>
              <div className="font-bold text-sm">{coverage.total_markets.toLocaleString()}</div>
            </div>
            <div className="p-2.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]">
              <div className="text-[10px] text-[var(--ap-text-muted)]">Verified Points</div>
              <div className="font-bold text-sm text-[var(--ap-status-success)]">{coverage.verified_point_count.toLocaleString()} ({coverage.verified_point_pct}%)</div>
            </div>
            <div className="p-2.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]">
              <div className="text-[10px] text-[var(--ap-text-muted)]">Centroids (Unverified)</div>
              <div className="font-bold text-sm text-[var(--ap-status-warning)]">{coverage.unverified_centroid_count.toLocaleString()}</div>
            </div>
            <div className="p-2.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]">
              <div className="text-[10px] text-[var(--ap-text-muted)]">Unlocated</div>
              <div className="font-bold text-sm">{coverage.unlocated_count.toLocaleString()}</div>
            </div>
          </div>
        ) : null}

        {/* Manual Dry-Run Staging + CSV Dry-Run Upload */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 items-end">
          <FormField id="geo-src-name" label="Authoritative Source Name" inputProps={{ value: sourceName, placeholder: 'e.g. ISRO Bhuvan Mandis', onChange: (e) => setSourceName(e.target.value) }} />
          <FormField id="geo-src-ref" label="Source Reference / URL" inputProps={{ value: sourceRef, placeholder: 'https://... or official bulletin ref', onChange: (e) => setSourceRef(e.target.value) }} />
          <FormField id="geo-mkt-id" label="Canonical Market ID" inputProps={{ value: marketId, placeholder: 'e.g. india_telangana_nizamabad_nizamabad-turmeric-yard', onChange: (e) => setMarketId(e.target.value) }} />
          <FormField id="geo-lat" label="Latitude (WGS84)" inputProps={{ type: 'number', step: 'any', value: latInput, placeholder: 'e.g. 18.6725', onChange: (e) => setLatInput(e.target.value) }} />
          <FormField id="geo-lng" label="Longitude (WGS84)" inputProps={{ type: 'number', step: 'any', value: lngInput, placeholder: 'e.g. 78.0941', onChange: (e) => setLngInput(e.target.value) }} />
          <SelectControl
            id="geo-prop-status"
            label="Proposed Status"
            value={proposedStatus}
            options={[
              { value: 'CANDIDATE', label: 'CANDIDATE (Requires Review)' },
              { value: 'VERIFIED', label: 'VERIFIED (Requires Source Reference)' },
            ]}
            onChange={(e) => setProposedStatus(e.target.value as 'CANDIDATE' | 'VERIFIED')}
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" size="sm" iconLeft={<FileSpreadsheet size={14} />} onClick={handleStageDryRun} disabled={busy}>
            Stage Row Dry-Run
          </Button>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label htmlFor="geo-csv-file" className="font-semibold text-[var(--ap-text-secondary)]">
              CSV Dry-Run:
            </label>
            <input
              id="geo-csv-file"
              name="geo_csv_file"
              type="file"
              accept=".csv"
              onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
              className="text-xs max-w-[220px]"
            />
            <Button size="sm" variant="secondary" iconLeft={<Upload size={13} />} onClick={handleStageCsvDryRun} disabled={busy || !csvFile}>
              Stage CSV
            </Button>
          </div>
        </div>

        {/* Market Identity & Ambiguous Match Review Queue */}
        <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-bold text-xs">Market Identity &amp; Conflict Review Queue ({reviewTotal})</div>
            <SelectControl
              id="rev-status-filter"
              label="Queue Status"
              value={reviewStatusFilter}
              options={[
                { value: 'PENDING', label: 'Pending Review' },
                { value: 'APPROVED_MATCH', label: 'Approved Matches' },
                { value: 'REJECTED', label: 'Rejected' },
                { value: '', label: 'All' },
              ]}
              onChange={(e) => setReviewStatusFilter(e.target.value as any)}
            />
          </div>
          {reviewItems.length === 0 ? (
            <EmptyState title="No items in selected review queue filter" description="Run a reconciliation pilot or switch filter to inspect resolved items." />
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {reviewItems.map((rv) => (
                <div key={rv.id} className="rounded border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-bold">{rv.external_market_name}</span>{' '}
                      <span className="text-[var(--ap-text-muted)]">({rv.external_district}, {rv.external_state})</span>
                    </div>
                    <Badge tone={rv.match_classification === 'GEOMETRY_REJECTED' ? 'warning' : 'info'}>{rv.match_classification}</Badge>
                  </div>
                  <p className="text-[11px] text-[var(--ap-text-secondary)]">{rv.resolution_note}</p>
                  {rv.resolution_status === 'PENDING' ? (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {rv.candidate_market_ids.length > 0 ? (
                        <select
                          id={`cand-${rv.id}`}
                          name={`cand_${rv.id}`}
                          aria-label={`Candidate market for ${rv.external_market_name}`}
                          value={selectedCandidateMap[rv.id] || rv.candidate_market_ids[0]}
                          onChange={(e) => setSelectedCandidateMap((prev) => ({ ...prev, [rv.id]: e.target.value }))}
                          className="px-2 py-1 text-[11px] rounded border border-[var(--ap-border-default)] bg-[var(--ap-bg-surface)] max-w-full"
                        >
                          {rv.candidate_market_ids.map((cid) => (
                            <option key={cid} value={cid}>{cid}</option>
                          ))}
                        </select>
                      ) : null}
                      {rv.external_lat != null && rv.external_lng != null && rv.match_classification !== 'GEOMETRY_REJECTED' ? (
                        <Button size="sm" variant="primary" onClick={() => handleResolveReview(rv, 'APPROVED_MATCH')} disabled={busy}>
                          Approve Match
                        </Button>
                      ) : null}
                      <Button size="sm" variant="danger" onClick={() => handleResolveReview(rv, 'REJECTED')} disabled={busy}>
                        Reject
                      </Button>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Batches */}
        {loading ? null : batches.length === 0 ? (
          <EmptyState title="No staged enrichment batches yet" description="Run the India pilot or stage a dry-run batch above." />
        ) : (
          <div className="space-y-2">
            {batches.map((b) => (
              <div key={b.id} className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5 font-bold">
                    <ShieldCheck size={13} className="text-[var(--ap-accent-teal)]" />
                    <span>{b.source_name}</span>
                    <Badge tone={b.status === 'APPROVED' ? 'verified' : b.status === 'ROLLED_BACK' ? 'warning' : 'info'}>{b.status}</Badge>
                  </div>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                    {b.id} · Counts: {JSON.stringify(b.counts)}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={async () => {
                      const detail = await fetchGeoEnrichmentBatch(b.id);
                      setSelectedBatch(detail);
                    }}
                  >
                    Inspect
                  </Button>
                  {b.status === 'DRY_RUN' ? (
                    <Button size="sm" variant="primary" iconLeft={<CheckCircle2 size={13} />} onClick={() => setConfirmAction({ kind: 'approve', batchId: b.id })} disabled={busy}>
                      Approve
                    </Button>
                  ) : null}
                  {b.status === 'APPROVED' ? (
                    <Button size="sm" variant="danger" iconLeft={<RotateCcw size={13} />} onClick={() => setConfirmAction({ kind: 'rollback', batchId: b.id })} disabled={busy}>
                      Rollback
                    </Button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}

        {selectedBatch?.items && selectedBatch.items.length > 0 ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-1.5 text-xs max-h-48 overflow-y-auto">
            <div className="font-bold">Batch {selectedBatch.id} Items ({selectedBatch.items.length})</div>
            {selectedBatch.items.slice(0, 30).map((it) => (
              <div key={it.id} className="border-t border-[var(--ap-border-subtle)] pt-1.5 flex flex-wrap justify-between gap-2">
                <span className="font-mono">{it.market_id || '(unresolved)'}</span>
                <span>{it.stage_disposition} — {it.validation_reason}</span>
              </div>
            ))}
          </div>
        ) : null}
      </div>

      <ConfirmDialog
        open={Boolean(confirmAction)}
        title={confirmAction?.kind === 'approve' ? 'Approve Coordinate Enrichment Batch' : 'Rollback Coordinate Enrichment Batch'}
        description={
          confirmAction?.kind === 'approve'
            ? `Apply validated coordinate verification items in batch ${confirmAction?.batchId ?? ''} to the verification overlay?`
            : `Restore all markets touched by batch ${confirmAction?.batchId ?? ''} to their exact previous verification state?`
        }
        confirmLabel={confirmAction?.kind === 'approve' ? 'Approve & Apply' : 'Rollback Batch'}
        danger={confirmAction?.kind === 'rollback'}
        onCancel={() => setConfirmAction(null)}
        onConfirm={executeBatchAction}
      />
    </Card>
  );
};

export default GeoEnrichmentAdminCard;
