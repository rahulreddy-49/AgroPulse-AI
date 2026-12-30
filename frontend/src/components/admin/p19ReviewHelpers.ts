import type { P19ReviewOutcome } from '../../types/geoExplorer';

export const P19_PRIMARY_OUTCOMES: ReadonlyArray<{
  value: P19ReviewOutcome;
  label: string;
  shortLabel: string;
  description: string;
  requiresTarget: boolean;
  requiresDuplicates: boolean;
  supportsCoordinatePromotion: boolean;
  tone: 'verified' | 'info' | 'warning' | 'error' | 'neutral';
}> = [
  {
    value: 'CONFIRMED_DISTINCT',
    label: 'Confirmed Distinct Facility',
    shortLabel: 'Distinct',
    description: 'External point maps to a distinct physical APMC yard matching the selected canonical market.',
    requiresTarget: true,
    requiresDuplicates: false,
    supportsCoordinatePromotion: true,
    tone: 'verified',
  },
  {
    value: 'CONFIRMED_DUPLICATE',
    label: 'Confirmed Duplicate / Alias',
    shortLabel: 'Duplicate',
    description: 'Multiple candidate records refer to one physical APMC compound; preserves all canonical rows without deletion.',
    requiresTarget: true,
    requiresDuplicates: true,
    supportsCoordinatePromotion: false,
    tone: 'info',
  },
  {
    value: 'NEEDS_MORE_EVIDENCE',
    label: 'Needs More Evidence',
    shortLabel: 'More Evidence',
    description: 'Ambiguity cannot be safely resolved from current Bhuvan and AGMARKNET data; retain in open backlog.',
    requiresTarget: false,
    requiresDuplicates: false,
    supportsCoordinatePromotion: false,
    tone: 'warning',
  },
  {
    value: 'GEOMETRY_RECHECK',
    label: 'Geometry / Boundary Recheck',
    shortLabel: 'Geom Recheck',
    description: 'Coordinate falls outside stored LGD district polygon or collides on shared geometry; withhold pin.',
    requiresTarget: false,
    requiresDuplicates: false,
    supportsCoordinatePromotion: false,
    tone: 'warning',
  },
  {
    value: 'SOURCE_CONFLICT',
    label: 'Source Conflict',
    shortLabel: 'Conflict',
    description: 'External coordinate or state identity materially contradicts an existing verified record.',
    requiresTarget: false,
    requiresDuplicates: false,
    supportsCoordinatePromotion: false,
    tone: 'error',
  },
  {
    value: 'UNRESOLVED',
    label: 'Unresolved / Retained',
    shortLabel: 'Unresolved',
    description: 'Discontinued or unmapped legacy market after review; retain record without guessing.',
    requiresTarget: false,
    requiresDuplicates: false,
    supportsCoordinatePromotion: false,
    tone: 'neutral',
  },
];

const PLACEHOLDER_TOKENS = new Set([
  'test',
  'testing',
  'ok',
  'okay',
  'na',
  'n/a',
  'none',
  'null',
  'pending',
  'done',
  'approved',
  'rejected',
  'confirmed',
  'resolved',
  'tbd',
  'placeholder',
]);

export function validateReviewRationale(raw: string): { valid: boolean; cleaned: string; error: string | null } {
  const cleaned = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!cleaned) {
    return { valid: false, cleaned, error: 'Reviewer rationale is required.' };
  }
  if (/^[=+\-@\t\r]/.test(cleaned)) {
    return { valid: false, cleaned, error: 'Rationale cannot begin with =, +, -, or @ formula characters.' };
  }
  if (cleaned.length < 8) {
    return { valid: false, cleaned, error: 'Provide at least 8 descriptive characters explaining the evidence.' };
  }
  const low = cleaned.toLowerCase().replace(/^[.!?:;\-_]+|[.!?:;\-_]+$/g, '');
  if (PLACEHOLDER_TOKENS.has(low) || low.startsWith('admin confirmed review action')) {
    return { valid: false, cleaned, error: 'Generic placeholder text is rejected. Document concrete source evidence.' };
  }
  if (!/[a-zA-Z]/.test(cleaned)) {
    return { valid: false, cleaned, error: 'Rationale must include descriptive words, not only numbers or symbols.' };
  }
  return { valid: true, cleaned, error: null };
}

export function badgeToneForReviewOutcome(
  status: string
): 'verified' | 'info' | 'warning' | 'error' | 'neutral' {
  switch (status) {
    case 'CONFIRMED_DISTINCT':
    case 'APPROVED_MATCH':
      return 'verified';
    case 'CONFIRMED_DUPLICATE':
      return 'info';
    case 'NEEDS_MORE_EVIDENCE':
    case 'GEOMETRY_RECHECK':
    case 'PENDING':
    case 'DEFERRED':
      return 'warning';
    case 'SOURCE_CONFLICT':
    case 'REJECTED':
      return 'error';
    default:
      return 'neutral';
  }
}

export function formatApiError(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const msgs = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const loc = Array.isArray(item.loc) ? item.loc.slice(-1)[0] : '';
          const msg = typeof item.msg === 'string' ? item.msg : JSON.stringify(item);
          return loc ? `${String(loc)}: ${msg}` : msg;
        }
        return '';
      })
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join(' · ');
  }
  if (detail && typeof detail === 'object' && typeof detail.msg === 'string') {
    return detail.msg;
  }
  if (typeof err?.message === 'string' && err.message.trim()) {
    return err.message;
  }
  return fallback;
}

export function badgeToneForGeoStatus(
  status: string
): 'verified' | 'info' | 'warning' | 'error' | 'neutral' {
  switch (status) {
    case 'VERIFIED':
      return 'verified';
    case 'CANDIDATE':
      return 'info';
    case 'UNVERIFIED':
      return 'warning';
    case 'CONFLICTED':
      return 'error';
    default:
      return 'neutral';
  }
}
