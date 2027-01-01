import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Lock, RefreshCw, ShieldAlert } from 'lucide-react';
import { fetchAdminQualityMarketRecords } from '../../api/adminService';
import { fetchGeoQualityIssues, fetchMarketCoverageDashboard } from '../../api/geoService';
import type { AdminQualityMarketRecordsResponse } from '../../types/admin';
import type { MarketCoverageDashboardResponse, MarketQualityIssueItem } from '../../types/geoExplorer';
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
  TabBar,
} from '../ui';
import {
  badgeToneForStatus,
  classifyAdminApiError,
  formatCountOrUnavailable,
  isRequestAborted,
} from './adminConsoleHelpers';

export const AdminDataQualitySection: React.FC = () => {
  // Market record quality state (/admin/quality/market-records)
  const [recordType, setRecordType] = useState<'quarantined' | 'rejected'>('quarantined');
  const [sourceFilter, setSourceFilter] = useState('');
  const [commodityFilter, setCommodityFilter] = useState('');
  const [stateFilter, setStateFilter] = useState('');
  const [limit, setLimit] = useState(25);
  const [offset, setOffset] = useState(0);
  const [marketData, setMarketData] = useState<AdminQualityMarketRecordsResponse | null>(null);
  const [marketLoading, setMarketLoading] = useState(true);
  const [marketError, setMarketError] = useState<{ kind: string; message: string } | null>(null);
  const marketSeqRef = useRef(0);
  const marketCtrlRef = useRef<AbortController | null>(null);

  // Geospatial quality issues state (/geo/markets/quality-issues)
  const [geoCoverage, setGeoCoverage] = useState<MarketCoverageDashboardResponse | null>(null);
  const [geoIssues, setGeoIssues] = useState<MarketQualityIssueItem[]>([]);
  const [geoTotal, setGeoTotal] = useState(0);
  const [geoCountsByType, setGeoCountsByType] = useState<Record<string, number>>({});
  const [geoIssueTypeFilter, setGeoIssueTypeFilter] = useState('');
  const [geoStateFilter, setGeoStateFilter] = useState('');
  const [geoSearchFilter, setGeoSearchFilter] = useState('');
  const [geoOffset, setGeoOffset] = useState(0);
  const [geoLoading, setGeoLoading] = useState(true);
  const [geoError, setGeoError] = useState<string | null>(null);
  const geoSeqRef = useRef(0);
  const geoCtrlRef = useRef<AbortController | null>(null);

  const loadMarketQuality = useCallback(async () => {
    marketCtrlRef.current?.abort();
    const controller = new AbortController();
    marketCtrlRef.current = controller;
    const reqSeq = ++marketSeqRef.current;

    setMarketLoading(true);
    setMarketError(null);
    try {
      const res = await fetchAdminQualityMarketRecords(
        {
          record_type: recordType,
          source_id: sourceFilter,
          commodity: commodityFilter,
          state: stateFilter,
          limit,
          offset,
        },
        controller.signal
      );
      if (reqSeq !== marketSeqRef.current || controller.signal.aborted) return;
      setMarketData(res);
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== marketSeqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load market quality records');
      setMarketError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === marketSeqRef.current && !controller.signal.aborted) {
        setMarketLoading(false);
      }
    }
  }, [commodityFilter, limit, offset, recordType, sourceFilter, stateFilter]);

  const loadGeoQuality = useCallback(async () => {
    geoCtrlRef.current?.abort();
    const controller = new AbortController();
    geoCtrlRef.current = controller;
    const reqSeq = ++geoSeqRef.current;

    setGeoLoading(true);
    setGeoError(null);
    try {
      const [issuesRes, covRes] = await Promise.all([
        fetchGeoQualityIssues(
          {
            issue_type: geoIssueTypeFilter,
            state: geoStateFilter,
            search: geoSearchFilter,
            limit: 15,
            offset: geoOffset,
          },
          controller.signal
        ),
        fetchMarketCoverageDashboard(controller.signal),
      ]);
      if (reqSeq !== geoSeqRef.current || controller.signal.aborted) return;
      setGeoIssues(issuesRes.items);
      setGeoTotal(issuesRes.total);
      setGeoCountsByType(issuesRes.counts_by_type || {});
      setGeoCoverage(covRes);
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== geoSeqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load geospatial quality issues');
      setGeoError(classified.message);
    } finally {
      if (reqSeq === geoSeqRef.current && !controller.signal.aborted) {
        setGeoLoading(false);
      }
    }
  }, [geoIssueTypeFilter, geoOffset, geoSearchFilter, geoStateFilter]);

  useEffect(() => {
    void loadMarketQuality();
    return () => {
      marketSeqRef.current += 1;
      marketCtrlRef.current?.abort();
    };
  }, [loadMarketQuality]);

  useEffect(() => {
    void loadGeoQuality();
    return () => {
      geoSeqRef.current += 1;
      geoCtrlRef.current?.abort();
    };
  }, [loadGeoQuality]);

  const canPrevMarket = offset > 0;
  const canNextMarket = Boolean(marketData && offset + marketData.limit < marketData.total);
  const canPrevGeo = geoOffset > 0;
  const canNextGeo = geoOffset + 15 < geoTotal;

  return (
    <div className="space-y-5">
      <DataStateBanner
        tone="info"
        title="Strictly Read-Only Data Quality Inspection"
        detail={`Market DB connected read-only (?mode=ro, PRAGMA query_only=ON). Auto-repair: ${
          marketData ? String(marketData.auto_repair_enabled) : 'false'
        }. No deletion, mutation, raw payload blob exposure, or unsupported exports are permitted.`}
        action={
          <Button
            variant="secondary"
            size="sm"
            iconLeft={<RefreshCw size={14} />}
            onClick={() => {
              void loadMarketQuality();
              void loadGeoQuality();
            }}
          >
            Refresh Quality Views
          </Button>
        }
      />

      {/* Section 1: AGMARKNET Quarantined & Rejected Records */}
      <Card
        title="Market Observation Quality Records (/admin/quality/market-records)"
        subtitle="Visually separated inspection of Quarantined (held for verification) vs Rejected (failed validation) records"
        badge={
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="info">
              <Lock size={11} />
              {marketData?.read_only === false ? 'Writable' : 'Read-Only'}
            </Badge>
            <Badge tone="neutral">
              Auto-Repair: {marketData?.auto_repair_enabled ? 'Enabled' : 'Disabled'}
            </Badge>
          </div>
        }
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <TabBar
              ariaLabel="Market quality record status filter"
              activeId={recordType}
              onChange={(next) => {
                setRecordType(next === 'rejected' ? 'rejected' : 'quarantined');
                setOffset(0);
              }}
              items={[
                {
                  id: 'quarantined',
                  label: 'Quarantined Records',
                  count: recordType === 'quarantined' && marketData ? marketData.total : undefined,
                },
                {
                  id: 'rejected',
                  label: 'Rejected Records',
                  count: recordType === 'rejected' && marketData ? marketData.total : undefined,
                },
              ]}
            />

            <div className="text-xs text-[var(--ap-text-secondary)]">
              {recordType === 'quarantined' ? (
                <Badge tone="warning">QUARANTINED — Held Pending Review</Badge>
              ) : (
                <Badge tone="error">REJECTED — Failed Ingestion Validation</Badge>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <FormField
              id="admin-quality-commodity"
              label="Commodity Filter"
              inputProps={{
                value: commodityFilter,
                placeholder: 'e.g. Tomato, Wheat...',
                onChange: (e) => {
                  setCommodityFilter(e.target.value);
                  setOffset(0);
                },
              }}
            />
            <FormField
              id="admin-quality-state"
              label="State Filter"
              inputProps={{
                value: stateFilter,
                placeholder: 'e.g. Telangana...',
                onChange: (e) => {
                  setStateFilter(e.target.value);
                  setOffset(0);
                },
              }}
            />
            <FormField
              id="admin-quality-source"
              label="Source Dataset ID"
              inputProps={{
                value: sourceFilter,
                placeholder: 'Optional source_dataset_id',
                onChange: (e) => {
                  setSourceFilter(e.target.value);
                  setOffset(0);
                },
              }}
            />
            <SelectControl
              id="admin-quality-limit"
              label="Page Size (Max 100)"
              value={String(limit)}
              options={[
                { value: '10', label: '10 records / page' },
                { value: '25', label: '25 records / page' },
                { value: '50', label: '50 records / page' },
                { value: '100', label: '100 records / page' },
              ]}
              onChange={(e) => {
                setLimit(Number(e.target.value));
                setOffset(0);
              }}
            />
          </div>

          {marketLoading ? (
            <LoadingState label={`Querying ${recordType} market records...`} rows={4} />
          ) : marketError ? (
            <ErrorState
              title={
                marketError.kind === 'forbidden'
                  ? 'Permission Denied (ADMIN_INGEST_SOURCE Required)'
                  : 'Unable to Load Market Quality Records'
              }
              message={marketError.message}
              onRetry={marketError.kind === 'forbidden' ? undefined : loadMarketQuality}
            />
          ) : !marketData ? (
            <EmptyState title="No Quality Data" description="Backend did not return a quality record payload." />
          ) : (
            <>
              {/* Reason Breakdown Summary */}
              {marketData.reason_summary.length > 0 ? (
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-2">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-[var(--ap-text-muted)]">
                    Top {recordType === 'quarantined' ? 'Quarantine' : 'Rejection'} Reasons
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {marketData.reason_summary.map((rs) => (
                      <Badge
                        key={rs.reason}
                        tone={recordType === 'quarantined' ? 'warning' : 'error'}
                      >
                        {rs.reason}: {formatCountOrUnavailable(rs.count)}
                      </Badge>
                    ))}
                  </div>
                </div>
              ) : null}

              {marketData.items.length === 0 ? (
                <EmptyState
                  title={`No ${recordType} records match current filters`}
                  description="Adjust or clear commodity, state, or source filters to inspect other records."
                />
              ) : (
                <ResponsiveTable caption={`${recordType} market observation records`}>
                  <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-semibold">Status</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Arrival Date</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Commodity</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Market / Location</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Reason</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Source &amp; Ingested</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                    {marketData.items.map((item) => (
                      <tr key={item.id} className="hover:bg-[var(--ap-bg-subtle)]/50">
                        <td className="px-3 py-2 whitespace-nowrap">
                          <Badge tone={badgeToneForStatus(item.record_status)}>{item.record_status}</Badge>
                        </td>
                        <td className="px-3 py-2 ap-font-mono whitespace-nowrap">
                          {item.arrival_date ?? 'Unavailable'}
                        </td>
                        <td className="px-3 py-2 font-semibold text-[var(--ap-text-primary)]">
                          {item.commodity ?? 'Unavailable'}
                        </td>
                        <td className="px-3 py-2 text-[var(--ap-text-secondary)]">
                          <div className="font-semibold">{item.market ?? 'Unavailable'}</div>
                          <div className="text-[11px] text-[var(--ap-text-muted)]">
                            {[item.district, item.state].filter(Boolean).join(', ') || 'Location unavailable'}
                          </div>
                        </td>
                        <td className="px-3 py-2 min-w-[12rem] text-[var(--ap-text-primary)] break-words">
                          {item.reason}
                        </td>
                        <td className="px-3 py-2 text-[11px] text-[var(--ap-text-muted)]">
                          <div className="ap-font-mono break-all">{item.source_dataset_id ?? 'Unavailable'}</div>
                          <div>{item.ingested_at ?? 'Timestamp unavailable'}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-secondary)]">
                <span>
                  Showing{' '}
                  <strong className="ap-font-mono">
                    {marketData.total === 0 ? 0 : offset + 1}–
                    {Math.min(offset + marketData.limit, marketData.total)}
                  </strong>{' '}
                  of <strong className="ap-font-mono">{formatCountOrUnavailable(marketData.total)}</strong>{' '}
                  {recordType} records
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    iconLeft={<ChevronLeft size={14} />}
                    disabled={!canPrevMarket}
                    onClick={() => setOffset((o) => Math.max(0, o - limit))}
                  >
                    Prev
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!canNextMarket}
                    onClick={() => setOffset((o) => o + limit)}
                  >
                    <span className="inline-flex items-center gap-1">
                      Next <ChevronRight size={14} />
                    </span>
                  </Button>
                </div>
              </div>
            </>
          )}
        </div>
      </Card>

      {/* Section 2: Geospatial Data Quality Issues */}
      <Card
        title="Geospatial Market Quality Issues (/geo/markets/quality-issues)"
        subtitle="Read-only coordinate, duplicate, and admin-link diagnostics (use Geospatial & Identity tab for P1.9 review actions)"
        badge={
          <Badge tone="info">
            <ShieldAlert size={11} />
            {formatCountOrUnavailable(geoTotal)} Issues
          </Badge>
        }
      >
        <div className="space-y-4">
          {geoCoverage?.quality_issues_summary ? (
            <div className="flex flex-wrap gap-1.5">
              <Badge tone="error">
                Conflicted: {formatCountOrUnavailable(geoCoverage.quality_issues_summary.conflicted_evidence)}
              </Badge>
              <Badge tone="warning">
                Duplicate Groups: {formatCountOrUnavailable(geoCoverage.quality_issues_summary.same_district_duplicate_groups)}
              </Badge>
              <Badge tone="warning">
                State-Only Links: {formatCountOrUnavailable(geoCoverage.quality_issues_summary.state_only_admin_links)}
              </Badge>
              <Badge tone="neutral">
                Centroid Only: {formatCountOrUnavailable(geoCoverage.quality_issues_summary.centroid_only_unverified)}
              </Badge>
              <Badge tone="neutral">
                Unlocated: {formatCountOrUnavailable(geoCoverage.quality_issues_summary.unlocated_coordinates)}
              </Badge>
            </div>
          ) : null}

          <FilterBar
            searchValue={geoSearchFilter}
            onSearchChange={(val) => {
              setGeoSearchFilter(val);
              setGeoOffset(0);
            }}
            searchPlaceholder="Search market, district, or quality detail..."
            searchLabel="Search geospatial quality issues"
          >
            <SelectControl
              id="admin-geo-issue-type"
              label="Issue Type"
              value={geoIssueTypeFilter}
              options={[
                { value: '', label: `All Issue Types (${formatCountOrUnavailable(geoTotal)})` },
                ...Object.entries(geoCountsByType).map(([k, v]) => ({
                  value: k,
                  label: `${k} (${v})`,
                })),
              ]}
              onChange={(e) => {
                setGeoIssueTypeFilter(e.target.value);
                setGeoOffset(0);
              }}
            />
            <FormField
              id="admin-geo-issue-state"
              label="State"
              inputProps={{
                value: geoStateFilter,
                placeholder: 'e.g. Karnataka',
                onChange: (e) => {
                  setGeoStateFilter(e.target.value);
                  setGeoOffset(0);
                },
              }}
            />
          </FilterBar>

          {geoLoading ? (
            <LoadingState label="Querying /geo/markets/quality-issues..." rows={3} />
          ) : geoError ? (
            <ErrorState message={geoError} onRetry={loadGeoQuality} />
          ) : geoIssues.length === 0 ? (
            <EmptyState
              title="No Geospatial Quality Issues Match Filters"
              description="Try clearing the issue type, state, or search query."
            />
          ) : (
            <>
              <ResponsiveTable caption="Geospatial market quality issues">
                <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">Market</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Location</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Issue Type</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Coord Status</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Detail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                  {geoIssues.map((issue, idx) => (
                    <tr key={`${issue.market_id}-${issue.issue_type}-${idx}`} className="hover:bg-[var(--ap-bg-subtle)]/50">
                      <td className="px-3 py-2">
                        <div className="font-semibold text-[var(--ap-text-primary)]">{issue.market_name}</div>
                        <div className="ap-font-mono text-[11px] text-[var(--ap-text-muted)] break-all">
                          {issue.market_id}
                        </div>
                      </td>
                      <td className="px-3 py-2 text-[var(--ap-text-secondary)]">
                        {issue.admin_level_2}, {issue.admin_level_1} ({issue.country_iso2})
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <Badge tone="warning">{issue.issue_type}</Badge>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <Badge tone={badgeToneForStatus(issue.coord_verification_status)}>
                          {issue.coord_verification_status}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 min-w-[12rem] text-[var(--ap-text-secondary)] break-words">
                        {issue.detail}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-secondary)]">
                <span>
                  Showing{' '}
                  <strong className="ap-font-mono">
                    {geoTotal === 0 ? 0 : geoOffset + 1}–{Math.min(geoOffset + 15, geoTotal)}
                  </strong>{' '}
                  of <strong className="ap-font-mono">{formatCountOrUnavailable(geoTotal)}</strong> geospatial issues
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    iconLeft={<ChevronLeft size={14} />}
                    disabled={!canPrevGeo}
                    onClick={() => setGeoOffset((o) => Math.max(0, o - 15))}
                  >
                    Prev
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!canNextGeo}
                    onClick={() => setGeoOffset((o) => o + 15)}
                  >
                    <span className="inline-flex items-center gap-1">
                      Next <ChevronRight size={14} />
                    </span>
                  </Button>
                </div>
              </div>
            </>
          )}
        </div>
      </Card>
    </div>
  );
};

export default AdminDataQualitySection;
