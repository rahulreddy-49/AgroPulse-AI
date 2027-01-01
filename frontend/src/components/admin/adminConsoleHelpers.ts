import type { BadgeTone } from '../ui';
import type { AdminConsoleSectionId, DataDictionaryDataset } from '../../types/admin';
import { formatIndianNumber } from '../../utils/formatters';

export interface AdminConsoleSectionMeta {
  id: AdminConsoleSectionId;
  label: string;
  shortLabel: string;
  description: string;
}

export const ADMIN_CONSOLE_SECTIONS: readonly AdminConsoleSectionMeta[] = [
  {
    id: 'overview',
    label: 'Overview',
    shortLabel: 'Overview',
    description: 'Governance summary, runtime health, model metadata, and market coverage',
  },
  {
    id: 'data-dictionary',
    label: 'Data Dictionary',
    shortLabel: 'Dictionary',
    description: 'Source schemas, unit isolation rules, and validation constraints',
  },
  {
    id: 'data-quality',
    label: 'Data Quality',
    shortLabel: 'Quality',
    description: 'Read-only quarantined/rejected market records and geospatial quality issues',
  },
  {
    id: 'sources',
    label: 'Sources & Imports',
    shortLabel: 'Sources',
    description: 'External benchmark/climate status, import runs, and geo source catalog',
  },
  {
    id: 'metrics',
    label: 'Operational Metrics',
    shortLabel: 'Metrics',
    description: 'Process-local HTTP metrics, cache stats, DB reliability, and readiness',
  },
  {
    id: 'csv-lab',
    label: 'ML CSV Lab',
    shortLabel: 'CSV Lab',
    description: 'Non-mutating CSV preview and administrator RandomForest retraining',
  },
  {
    id: 'geospatial',
    label: 'Geospatial & Identity',
    shortLabel: 'Geo Lab',
    description: 'P1.6–P1.9 coordinate enrichment staging and human identity resolution',
  },
] as const;

export function resolveAdminSection(raw: string | null | undefined): AdminConsoleSectionId {
  const val = (raw ?? '').trim().toLowerCase();
  const match = ADMIN_CONSOLE_SECTIONS.find((s) => s.id === val);
  return match ? match.id : 'overview';
}

export function isRequestAborted(err: unknown, signal?: AbortSignal): boolean {
  if (signal?.aborted) return true;
  if (!err || typeof err !== 'object') return false;
  const anyErr = err as { name?: string; code?: string; isCanceled?: boolean };
  return Boolean(
    anyErr.isCanceled ||
      anyErr.name === 'AbortError' ||
      anyErr.name === 'CanceledError' ||
      anyErr.code === 'ERR_CANCELED'
  );
}

export interface AdminClassifiedError {
  status: number | null;
  kind: 'unauthorized' | 'forbidden' | 'rate_limited' | 'unavailable' | 'error';
  message: string;
}

export function classifyAdminApiError(err: unknown, fallback: string): AdminClassifiedError {
  const anyErr = err as {
    response?: { status?: number; data?: { detail?: unknown; message?: string } };
    message?: string;
  };
  const status = typeof anyErr?.response?.status === 'number' ? anyErr.response.status : null;
  const rawDetail = anyErr?.response?.data?.detail ?? anyErr?.response?.data?.message;
  const detail =
    typeof rawDetail === 'string' && rawDetail.trim()
      ? rawDetail.trim()
      : Array.isArray(rawDetail) && rawDetail.length > 0
      ? rawDetail.map((d: any) => d?.msg || JSON.stringify(d)).join('; ')
      : '';

  if (status === 401) {
    return {
      status,
      kind: 'unauthorized',
      message: detail || 'Administrator authentication is required. Sign in again to continue.',
    };
  }
  if (status === 403) {
    return {
      status,
      kind: 'forbidden',
      message: detail || 'Permission denied (HTTP 403): your role lacks required admin permission.',
    };
  }
  if (status === 429) {
    return {
      status,
      kind: 'rate_limited',
      message: detail || 'Admin endpoint rate limit reached (HTTP 429). Wait briefly before retrying.',
    };
  }
  if (status === 503 || status === 404) {
    return {
      status,
      kind: 'unavailable',
      message: detail || `Requested admin endpoint is currently unavailable (HTTP ${status}).`,
    };
  }
  return {
    status,
    kind: 'error',
    message: detail || (anyErr?.message ? `${fallback} (${anyErr.message})` : fallback),
  };
}

export function formatCountOrUnavailable(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unavailable';
  return formatIndianNumber(value, 0);
}

export function formatFloatOrUnavailable(
  value: number | null | undefined,
  decimals = 2
): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unavailable';
  return value.toFixed(decimals);
}

export function badgeToneForStatus(rawState: string | null | undefined): BadgeTone {
  const norm = String(rawState ?? '').trim().toUpperCase();
  if (norm === 'SUCCESS' || norm === 'VERIFIED' || norm === 'CURRENT' || norm === 'OK' || norm === 'APPROVED') {
    return 'verified';
  }
  if (norm === 'CONFIGURED' || norm === 'DRY_RUN' || norm === 'PARTIAL' || norm === 'INFO') {
    return 'info';
  }
  if (norm === 'NOT_CONFIGURED' || norm === 'AGING' || norm === 'QUARANTINED' || norm === 'DEGRADED') {
    return 'warning';
  }
  if (norm === 'FAILED' || norm === 'REJECTED' || norm === 'STALE' || norm === 'ERROR') {
    return 'error';
  }
  if (norm === 'UNAVAILABLE' || norm === 'BLOCKED' || norm === 'DENIED') {
    return 'blocked';
  }
  return 'neutral';
}

export function filterDataDictionaryDatasets(
  datasets: DataDictionaryDataset[],
  query: string,
  selectedDatasetId: string
): DataDictionaryDataset[] {
  const q = query.trim().toLowerCase();
  const dsFilter = selectedDatasetId.trim();
  return datasets
    .filter((ds) => !dsFilter || ds.dataset_id === dsFilter)
    .map((ds) => {
      if (!q) return ds;
      const dsMatches =
        ds.source_name.toLowerCase().includes(q) ||
        ds.table.toLowerCase().includes(q) ||
        ds.database.toLowerCase().includes(q) ||
        ds.notes.toLowerCase().includes(q) ||
        ds.unit_standards.some((u) => u.toLowerCase().includes(q));
      if (dsMatches) return ds;
      const matchingFields = ds.fields.filter(
        (f) =>
          f.name.toLowerCase().includes(q) ||
          f.type.toLowerCase().includes(q) ||
          f.unit.toLowerCase().includes(q) ||
          f.description.toLowerCase().includes(q)
      );
      return { ...ds, fields: matchingFields };
    })
    .filter((ds) => !q || ds.fields.length > 0);
}
