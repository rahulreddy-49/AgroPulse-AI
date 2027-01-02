import type { BadgeTone } from '../ui';
import type { AgroPulseRole } from '../../api/authService';
import type { AdminAccountStatus, AdminConsoleSectionId, DataDictionaryDataset } from '../../types/admin';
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
    id: 'users',
    label: 'Users & Access',
    shortLabel: 'Users',
    description: 'RBAC role governance, account status management, and last-admin protection',
  },
  {
    id: 'audit-logs',
    label: 'Audit Logs',
    shortLabel: 'Audit Logs',
    description: 'Immutable read-only security event stream across auth, RBAC, upload, and geo actions',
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

export const AGROPULSE_ROLE_OPTIONS: ReadonlyArray<{
  value: AgroPulseRole;
  label: string;
  summary: string;
}> = [
  { value: 'FARMER', label: 'Farmer', summary: 'Public market intelligence + marketplace prep + personal workspace' },
  { value: 'TRADER', label: 'Trader', summary: 'Public market intelligence + marketplace prep + personal workspace' },
  { value: 'FPO', label: 'FPO', summary: 'Farmer Producer Organization workflows + marketplace prep' },
  { value: 'AGRICULTURAL_BUSINESS', label: 'Agricultural Business', summary: 'Public intelligence + research data export' },
  { value: 'RESEARCHER', label: 'Researcher', summary: 'Public intelligence + research data export' },
  { value: 'AGRICULTURAL_ADVISOR', label: 'Agricultural Advisor', summary: 'Public intelligence + advisory workflows' },
  { value: 'PLATFORM_ADMIN', label: 'Platform Admin', summary: 'Full administrative governance, ingest, ML upload, user & audit access' },
] as const;

export const ACCOUNT_STATUS_OPTIONS: ReadonlyArray<{
  value: AdminAccountStatus;
  label: string;
}> = [
  { value: 'ACTIVE', label: 'ACTIVE' },
  { value: 'DEACTIVATED', label: 'DEACTIVATED' },
  { value: 'SUSPENDED', label: 'SUSPENDED' },
] as const;

export const AUDIT_ACTION_PRESETS: ReadonlyArray<{ value: string; label: string }> = [
  { value: '', label: 'All Audit Actions (Server Filter)' },
  { value: 'AUTH_LOGIN', label: 'AUTH_LOGIN' },
  { value: 'AUTH_REGISTER', label: 'AUTH_REGISTER' },
  { value: 'AUTH_LOGOUT', label: 'AUTH_LOGOUT' },
  { value: 'PERMISSION_DENIED', label: 'PERMISSION_DENIED' },
  { value: 'ADMIN_USER_CREATE', label: 'ADMIN_USER_CREATE' },
  { value: 'ADMIN_ROLE_CHANGE', label: 'ADMIN_ROLE_CHANGE' },
  { value: 'ADMIN_ACCOUNT_STATUS_CHANGE', label: 'ADMIN_ACCOUNT_STATUS_CHANGE' },
  { value: 'ADMIN_ML_UPLOAD_PREVIEW', label: 'ADMIN_ML_UPLOAD_PREVIEW' },
  { value: 'ADMIN_ML_UPLOAD', label: 'ADMIN_ML_UPLOAD' },
  { value: 'ADMIN_DATA_GOV_INGEST', label: 'ADMIN_DATA_GOV_INGEST' },
  { value: 'ADMIN_DATA_GOV_HISTORICAL_INGEST', label: 'ADMIN_DATA_GOV_HISTORICAL_INGEST' },
  { value: 'ADMIN_DB_RELIABILITY_SCAN', label: 'ADMIN_DB_RELIABILITY_SCAN' },
  { value: 'GEO_ENRICHMENT_BATCH_APPROVE', label: 'GEO_ENRICHMENT_BATCH_APPROVE' },
  { value: 'GEO_ENRICHMENT_BATCH_ROLLBACK', label: 'GEO_ENRICHMENT_BATCH_ROLLBACK' },
  { value: 'GEO_IDENTITY_REVIEW_RESOLVE', label: 'GEO_IDENTITY_REVIEW_RESOLVE' },
  { value: 'GEO_IDENTITY_REVIEW_ROLLBACK', label: 'GEO_IDENTITY_REVIEW_ROLLBACK' },
] as const;

export function isPrivilegeEscalationRoleChange(
  currentRole: string | null | undefined,
  nextRole: string | null | undefined
): boolean {
  const curr = String(currentRole ?? '').trim().toUpperCase();
  const next = String(nextRole ?? '').trim().toUpperCase();
  if (!next || curr === next) return false;
  return next === 'PLATFORM_ADMIN';
}

export function describeRoleTransitionWarning(
  currentRole: string,
  nextRole: string
): string {
  if (nextRole === 'PLATFORM_ADMIN' && currentRole !== 'PLATFORM_ADMIN') {
    return 'Privilege Escalation: Promoting this account to PLATFORM_ADMIN grants full user management, audit-log inspection, geospatial approvals, and ML retraining authority.';
  }
  if (currentRole === 'PLATFORM_ADMIN' && nextRole !== 'PLATFORM_ADMIN') {
    return 'Admin Demotion: Removing PLATFORM_ADMIN revokes all administrative privileges and invalidates existing tokens. Backend blocks demotion if this is the last active PLATFORM_ADMIN.';
  }
  return 'Changing roles updates server-side RBAC permissions immediately and invalidates active refresh/access tokens on next check.';
}

const SENSITIVE_META_KEY_RE = /(password|token|secret|api_key|authorization|cookie|private_key)/i;

export function formatAuditMetadataEntries(
  metadata: Record<string, unknown> | null | undefined
): Array<{ key: string; value: string }> {
  if (!metadata || typeof metadata !== 'object') return [];
  return Object.entries(metadata).map(([key, val]) => {
    if (SENSITIVE_META_KEY_RE.test(key)) {
      return { key, value: '[REDACTED]' };
    }
    const raw =
      val === null || val === undefined
        ? 'null'
        : typeof val === 'string'
        ? val
        : JSON.stringify(val);
    return {
      key,
      value: raw.length > 140 ? `${raw.slice(0, 137)}...` : raw,
    };
  });
}

const ISO_DATE_ONLY_RE = /^\d{4}-\d{2}-\d{2}$/;

function parseFilterIsoTimestamp(raw: string, isEnd: boolean): Date | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (ISO_DATE_ONLY_RE.test(trimmed)) {
    const [y, m, d] = trimmed.split('-').map((n) => Number(n));
    const dt = isEnd
      ? new Date(Date.UTC(y, m - 1, d, 23, 59, 59, 999))
      : new Date(Date.UTC(y, m - 1, d, 0, 0, 0, 0));
    if (
      dt.getUTCFullYear() !== y ||
      dt.getUTCMonth() !== m - 1 ||
      dt.getUTCDate() !== d
    ) {
      return null;
    }
    return dt;
  }
  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed;
}

export function validateAuditDateRangeFilter(
  fromRaw: string | null | undefined,
  toRaw: string | null | undefined
): string | null {
  const fromStr = (fromRaw ?? '').trim();
  const toStr = (toRaw ?? '').trim();
  let fromDt: Date | null = null;
  let toDt: Date | null = null;

  if (fromStr) {
    fromDt = parseFilterIsoTimestamp(fromStr, false);
    if (!fromDt) {
      return `Invalid "From" date/timestamp ("${fromStr}"). Use YYYY-MM-DD or ISO-8601 (e.g. 2027-01-02T00:00:00Z).`;
    }
  }
  if (toStr) {
    toDt = parseFilterIsoTimestamp(toStr, true);
    if (!toDt) {
      return `Invalid "To" date/timestamp ("${toStr}"). Use YYYY-MM-DD or ISO-8601 (e.g. 2027-01-02T23:59:59Z).`;
    }
  }
  if (fromDt && toDt && fromDt.getTime() > toDt.getTime()) {
    return 'Invalid date range: "From" timestamp must not be later than "To" timestamp.';
  }
  return null;
}

export function formatAuditTimestamp(iso: string | null | undefined): string {
  if (!iso) return 'Unavailable';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString('en-IN');
}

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

export function badgeToneForSnapshotStatus(status: string | null | undefined): BadgeTone {
  const norm = String(status ?? '').trim().toUpperCase();
  if (norm === 'HEALTHY') return 'verified';
  if (norm === 'RUNNING') return 'info';
  if (norm === 'STALE') return 'warning';
  if (norm === 'FAILED') return 'error';
  return 'neutral';
}

export function formatSnapshotFreshness(
  snapshot: {
    status?: string;
    fresh?: boolean;
    stale?: boolean;
    age_seconds?: number | null;
    ttl_seconds?: number;
  } | null | undefined
): string {
  if (!snapshot || snapshot.status === 'NOT_CHECKED') return 'Not checked yet';
  if (snapshot.status === 'FAILED') return 'Failed (re-scan required)';
  if (snapshot.status === 'RUNNING') return 'Background scan in progress';
  if (snapshot.stale) {
    return typeof snapshot.age_seconds === 'number'
      ? `Stale (${Math.round(snapshot.age_seconds)}s > ${Math.round(snapshot.ttl_seconds ?? 900)}s TTL)`
      : 'Stale';
  }
  if (snapshot.fresh) {
    return typeof snapshot.age_seconds === 'number'
      ? `Fresh (${Math.round(snapshot.age_seconds)}s / ${Math.round(snapshot.ttl_seconds ?? 900)}s TTL)`
      : 'Fresh';
  }
  return 'Unavailable';
}

export function badgeToneForStatus(rawState: string | null | undefined): BadgeTone {
  const norm = String(rawState ?? '').trim().toUpperCase();
  if (
    norm === 'SUCCESS' ||
    norm === 'VERIFIED' ||
    norm === 'CURRENT' ||
    norm === 'OK' ||
    norm === 'APPROVED' ||
    norm === 'ACTIVE'
  ) {
    return 'verified';
  }
  if (norm === 'CONFIGURED' || norm === 'DRY_RUN' || norm === 'PARTIAL' || norm === 'INFO') {
    return 'info';
  }
  if (
    norm === 'NOT_CONFIGURED' ||
    norm === 'AGING' ||
    norm === 'QUARANTINED' ||
    norm === 'DEGRADED' ||
    norm === 'SUSPENDED'
  ) {
    return 'warning';
  }
  if (norm === 'FAILED' || norm === 'REJECTED' || norm === 'STALE' || norm === 'ERROR') {
    return 'error';
  }
  if (norm === 'UNAVAILABLE' || norm === 'BLOCKED' || norm === 'DENIED' || norm === 'DEACTIVATED') {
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
