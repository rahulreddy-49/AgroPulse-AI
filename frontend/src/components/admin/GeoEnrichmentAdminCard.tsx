import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, FileSpreadsheet, PlayCircle, RotateCcw, ShieldCheck, Upload } from 'lucide-react';
import {
  approveGeoEnrichmentBatch,
  fetchGeoAcquisitionAnalytics,
  fetchGeoEnrichmentBatch,
  fetchGeoEnrichmentBatches,
  fetchMarketCoverageDashboard,
  rollbackGeoEnrichmentBatch,
  runGeoPilotReconciliation,
  stageGeoEnrichmentCsvDryRun,
  stageGeoEnrichmentDryRun,
} from '../../api/geoService';
import { useAuth } from '../../context/AuthContext';
import type {
  GeoAcquisitionAnalyticsResponse,
  GeoEnrichmentBatch,
  MarketCoverageDashboardResponse,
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
import { IdentityResolutionWorkspace } from './IdentityResolutionWorkspace';

export const GeoEnrichmentAdminCard: React.FC = () => {
  const { user } = useAuth();
  const [coverage, setCoverage] = useState<MarketCoverageDashboardResponse | null>(null);
  const [analytics, setAnalytics] = useState<GeoAcquisitionAnalyticsResponse | null>(null);
  const [batches, setBatches] = useState<GeoEnrichmentBatch[]>([]);
  const [selectedBatch, setSelectedBatch] = useState<GeoEnrichmentBatch | null>(null);
  const [pilotCohort, setPilotCohort] = useState<'p17' | 'cohort_a' | 'cohort_b'>('cohort_a');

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
      const [covRes, batchRes, anaRes] = await Promise.all([
        fetchMarketCoverageDashboard(),
        fetchGeoEnrichmentBatches(15),
        fetchGeoAcquisitionAnalytics(),
      ]);
      setCoverage(covRes);
      setBatches(batchRes.batches || []);
      setAnalytics(anaRes);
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
    const statesByCohort: Record<'p17' | 'cohort_a' | 'cohort_b', string[]> = {
      p17: ['Telangana', 'Karnataka', 'Gujarat', 'Punjab'],
      cohort_a: ['Rajasthan', 'West Bengal', 'Odisha', 'Kerala', 'Tamil Nadu', 'Haryana', 'Andhra Pradesh', 'Assam', 'Tripura', 'Delhi'],
      cohort_b: ['Maharashtra', 'Madhya Pradesh', 'Uttar Pradesh'],
    };
    try {
      const summary = await runGeoPilotReconciliation({
        source_id: 'isro_bhuvan_mandis_iom',
        pilot_states: statesByCohort[pilotCohort],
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

  const executeConfirmAction = async () => {
    if (!confirmAction?.batchId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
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
      setError(err?.response?.data?.detail || 'Action failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="P1.6 / P1.7 / P1.8 Geospatial Acquisition, Review Queue & Batch Approval"
      subtitle="Source Acquisition -> Identity Reconciliation -> Dry-Run -> Explicit Admin Approval -> Rollback"
      badge={<Badge tone="verified">Admin Audit Logged</Badge>}
      headerActions={
        <div className="flex flex-wrap gap-2 items-center min-w-0 w-full sm:w-auto">
          <select
            id="pilot-cohort-select"
            name="pilot_cohort_select"
            aria-label="Select India acquisition cohort"
            value={pilotCohort}
            onChange={(e) => setPilotCohort(e.target.value as 'p17' | 'cohort_a' | 'cohort_b')}
            className="w-full sm:w-auto max-w-full px-2 py-1 text-xs rounded border border-[var(--ap-border-default)] bg-[var(--ap-bg-surface)] font-semibold"
          >
            <option value="cohort_a">Cohort A (10 States/UTs)</option>
            <option value="cohort_b">Cohort B (MH, MP, UP)</option>
            <option value="p17">Run 4-State Pilot Dry-Run (P1.7: TG, KA, GJ, PB)</option>
          </select>
          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            <Button size="sm" variant="secondary" iconLeft={<PlayCircle size={13} />} onClick={handleRunPilotDryRun} disabled={busy}>
              Run Selected Dry-Run
            </Button>
            <Link to="/explorer" className="text-xs font-bold text-[var(--ap-accent-teal)] underline sm:whitespace-nowrap break-words">
              Open Global Explorer
            </Link>
          </div>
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

        {/* P1.9 Human Market Identity Resolution Workspace */}
        <IdentityResolutionWorkspace
          analytics={analytics}
          currentUserId={user?.id}
          onQueueMutated={() => {
            void loadState();
          }}
        />

        {/* Batches */}
        {loading ? null : batches.length === 0 ? (
          <EmptyState title="No staged enrichment batches yet" description="Run the India pilot or stage a dry-run batch above." />
        ) : (
          <div className="space-y-2">
            {batches.map((b) => (
              <div key={b.id} className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="min-w-0 w-full sm:w-auto sm:flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 font-bold">
                    <ShieldCheck size={13} className="text-[var(--ap-accent-teal)]" />
                    <span className="break-words">{b.source_name}</span>
                    <Badge tone={b.status === 'APPROVED' ? 'verified' : b.status === 'ROLLED_BACK' ? 'warning' : 'info'}>{b.status}</Badge>
                  </div>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5 break-all">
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
        title={
          confirmAction?.kind === 'approve'
            ? 'Approve Coordinate Enrichment Batch'
            : 'Rollback Coordinate Enrichment Batch'
        }
        description={
          confirmAction?.kind === 'approve'
            ? `Apply validated coordinate verification items in batch ${confirmAction?.batchId ?? ''} to the verification overlay?`
            : `Restore all markets touched by batch ${confirmAction?.batchId ?? ''} to their exact previous verification state?`
        }
        confirmLabel={confirmAction?.kind === 'approve' ? 'Approve & Apply' : 'Rollback Batch'}
        danger={confirmAction?.kind === 'rollback'}
        onCancel={() => setConfirmAction(null)}
        onConfirm={executeConfirmAction}
      />
    </Card>
  );
};

export default GeoEnrichmentAdminCard;
