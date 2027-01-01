import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, RefreshCw, Scale } from 'lucide-react';
import { fetchAdminDataDictionary } from '../../api/adminService';
import type { AdminDataDictionaryResponse } from '../../types/admin';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  ResponsiveTable,
  SelectControl,
} from '../ui';
import {
  badgeToneForStatus,
  classifyAdminApiError,
  filterDataDictionaryDatasets,
  isRequestAborted,
} from './adminConsoleHelpers';

export const AdminDataDictionarySection: React.FC = () => {
  const [data, setData] = useState<AdminDataDictionaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const seqRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const loadDictionary = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setError(null);
    try {
      const res = await fetchAdminDataDictionary(controller.signal);
      if (reqSeq !== seqRef.current || controller.signal.aborted) return;
      setData(res);
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== seqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load data dictionary');
      setError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === seqRef.current && !controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadDictionary();
    return () => {
      seqRef.current += 1;
      controllerRef.current?.abort();
    };
  }, [loadDictionary]);

  const datasetOptions = useMemo(() => {
    const base = [{ value: '', label: 'All Datasets / Providers' }];
    if (!data?.datasets) return base;
    return [
      ...base,
      ...data.datasets.map((ds) => ({
        value: ds.dataset_id,
        label: `${ds.source_name} (${ds.table})`,
      })),
    ];
  }, [data]);

  const filteredDatasets = useMemo(() => {
    if (!data?.datasets) return [];
    return filterDataDictionaryDatasets(data.datasets, searchQuery, selectedDatasetId);
  }, [data, searchQuery, selectedDatasetId]);

  return (
    <div className="space-y-4">
      {data?.unit_comparability_policy ? (
        <DataStateBanner
          tone="warning"
          title={`Strict Unit Isolation Policy — Direct Cross-Unit Comparison: ${
            data.unit_comparability_policy.direct_cross_unit_comparison_allowed ? 'Allowed' : 'Disallowed'
          } (Conversion Required: ${data.unit_comparability_policy.conversion_required ? 'Yes' : 'No'})`}
          detail={data.unit_comparability_policy.rule}
          action={
            <Button
              variant="secondary"
              size="sm"
              iconLeft={<RefreshCw size={14} />}
              onClick={loadDictionary}
              disabled={loading}
            >
              Refresh
            </Button>
          }
        />
      ) : null}

      <div className="rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 flex flex-wrap items-center gap-2 text-xs">
        <Scale size={15} className="text-[var(--ap-accent-gold)] shrink-0" />
        <span className="font-semibold text-[var(--ap-text-primary)]">Incompatible Price Unit Benchmarks:</span>
        <Badge tone="verified">AGMARKNET: INR/quintal</Badge>
        <Badge tone="info">EC Cereals: EUR/tonne</Badge>
        <Badge tone="warning">World Bank: USD/mt &amp; USD/kg</Badge>
        <span className="text-[var(--ap-text-muted)]">
          Never blend or compare directly without explicit FX, unit, variety, grade, and marketing-stage conversion.
        </span>
      </div>

      <FilterBar
        searchValue={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search field, unit (INR/quintal, EUR/tonne, USD/mt), provider, or description..."
        searchLabel="Search data dictionary"
      >
        <SelectControl
          id="admin-dict-dataset-filter"
          label="Dataset Scope"
          value={selectedDatasetId}
          options={datasetOptions}
          onChange={(e) => setSelectedDatasetId(e.target.value)}
        />
      </FilterBar>

      {loading ? (
        <LoadingState label="Querying /admin/data-dictionary..." rows={4} />
      ) : error ? (
        <ErrorState
          title={
            error.kind === 'forbidden'
              ? 'Permission Denied (ADMIN_INGEST_SOURCE Required)'
              : 'Unable to Load Data Dictionary'
          }
          message={error.message}
          onRetry={error.kind === 'forbidden' ? undefined : loadDictionary}
        />
      ) : !data || data.datasets.length === 0 ? (
        <EmptyState
          title="No Data Dictionary Schemas Returned"
          description="The backend data dictionary endpoint returned an empty dataset catalog."
        />
      ) : filteredDatasets.length === 0 ? (
        <EmptyState
          title="No Matching Dictionary Entries"
          description="Clear or broaden your search filter to inspect all documented AgroPulse-AI schemas."
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setSearchQuery('');
                setSelectedDatasetId('');
              }}
            >
              Reset Dictionary Filters
            </Button>
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredDatasets.map((ds) => (
            <Card
              key={ds.dataset_id}
              title={ds.source_name}
              subtitle={`Storage: ${ds.database} · Table/Schema: ${ds.table}`}
              badge={<Badge tone={badgeToneForStatus(ds.data_classification)}>{ds.data_classification}</Badge>}
              headerActions={
                <div className="flex flex-wrap gap-1.5">
                  {ds.unit_standards.map((unit) => (
                    <Badge key={unit} tone="info">
                      {unit}
                    </Badge>
                  ))}
                  <Badge tone={ds.comparable_across_units ? 'verified' : 'warning'}>
                    {ds.comparable_across_units ? 'Cross-Unit Comparable' : 'Isolated Units'}
                  </Badge>
                </div>
              }
            >
              <div className="space-y-3">
                {ds.notes ? (
                  <p className="text-xs text-[var(--ap-text-secondary)] flex items-start gap-2 rounded-[var(--ap-radius-sm)] bg-[var(--ap-bg-subtle)] border border-[var(--ap-border-subtle)] px-3 py-2">
                    <BookOpen size={14} className="shrink-0 mt-0.5 text-[var(--ap-accent-teal)]" />
                    <span className="break-words">{ds.notes}</span>
                  </p>
                ) : null}

                <ResponsiveTable caption={`${ds.source_name} field schema`}>
                  <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-semibold">Field</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Data Type</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Unit / Standard</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Description</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Required</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                    {ds.fields.map((field) => (
                      <tr key={field.name} className="hover:bg-[var(--ap-bg-subtle)]/50">
                        <td className="px-3 py-2 ap-font-mono font-bold text-[var(--ap-text-primary)] whitespace-nowrap">
                          {field.name}
                        </td>
                        <td className="px-3 py-2 ap-font-mono text-[var(--ap-text-secondary)] whitespace-nowrap">
                          {field.type}
                        </td>
                        <td className="px-3 py-2">
                          <Badge tone="neutral">{field.unit}</Badge>
                        </td>
                        <td className="px-3 py-2 text-[var(--ap-text-secondary)] min-w-[14rem] break-words">
                          {field.description}
                        </td>
                        <td className="px-3 py-2 text-[var(--ap-text-muted)] whitespace-nowrap">
                          {typeof field.required === 'boolean'
                            ? field.required
                              ? 'Required'
                              : 'Optional'
                            : 'Not specified'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};

export default AdminDataDictionarySection;
