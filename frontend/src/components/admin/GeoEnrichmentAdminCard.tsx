import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, FileSpreadsheet, RotateCcw, ShieldCheck } from 'lucide-react';
import {
  approveGeoEnrichmentBatch,
  fetchGeoEnrichmentBatch,
  fetchGeoEnrichmentBatches,
  fetchMarketCoverageDashboard,
  rollbackGeoEnrichmentBatch,
  stageGeoEnrichmentDryRun,
} from '../../api/geoService';
import type { GeoEnrichmentBatch, MarketCoverageDashboardResponse } from '../../types/geoExplorer';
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
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Single controlled dry-run staging form
  const [sourceName, setSourceName] = useState('');
  const [sourceRef, setSourceRef] = useState('');
  const [marketId, setMarketId] = useState('');
  const [latInput, setLatInput] = useState('');
  const [lngInput, setLngInput] = useState('');
  const [proposedStatus, setProposedStatus] = useState<'CANDIDATE' | 'VERIFIED'>('CANDIDATE');
  const [confirmAction, setConfirmAction] = useState<{
    kind: 'approve' | 'rollback';
    batchId: string;
  } | null>(null);

  const loadState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [covRes, batchRes] = await Promise.all([
        fetchMarketCoverageDashboard(),
        fetchGeoEnrichmentBatches(15),
      ]);
      setCoverage(covRes);
      setBatches(batchRes.batches || []);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load geospatial enrichment staging state.');
    } finally {
      setLoading(false);
    }
  }, []);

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
      title="P1.6 Market Geospatial Verification & Enrichment Staging"
      subtitle="Dry-run -> Conflict Review -> Explicit Admin Approval -> Rollback (agropulse_market.db baseline stays immutable)"
      badge={<Badge tone="verified">Admin Audit Logged</Badge>}
      headerActions={
        <Link to="/explorer" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
          Open Global Explorer
        </Link>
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
              <div className="font-bold text-sm text-[var(--ap-status-success)]">{coverage.verified_point_count.toLocaleString()}</div>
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

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 items-end">
          <FormField id="geo-src-name" label="Authoritative Source Name" inputProps={{ value: sourceName, placeholder: 'e.g. State Mandi Board Gazetted GIS', onChange: (e) => setSourceName(e.target.value) }} />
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

        <Button variant="primary" size="sm" iconLeft={<FileSpreadsheet size={14} />} onClick={handleStageDryRun} disabled={busy}>
          Stage Dry-Run Proposal
        </Button>

        {loading ? null : batches.length === 0 ? (
          <EmptyState title="No staged enrichment batches yet" description="Stage a dry-run batch above or via /geo/enrichment/dry-run to preview validation and conflict checks." />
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
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-1.5 text-xs">
            <div className="font-bold">Batch {selectedBatch.id} Items ({selectedBatch.items.length})</div>
            {selectedBatch.items.map((it) => (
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
