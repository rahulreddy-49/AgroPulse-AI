import type { AgriculturalMarketItem, BoundaryItem, AvailableAdminLevel } from '../types/geoExplorer';

export const STAGE_META: Record<
  string,
  { label: string; toneClass: string; description: string; isCompleteCoverage: boolean }
> = {
  SPATIALLY_LINKED: {
    label: 'SPATIALLY_LINKED',
    toneClass: 'bg-amber-100 text-amber-900 border-amber-300',
    description: 'Validated polygons linked to markets, admin areas, or agro-climatic zones.',
    isCompleteCoverage: false,
  },
  SETTLEMENTS_IMPORTED: {
    label: 'SETTLEMENTS_IMPORTED',
    toneClass: 'bg-violet-100 text-violet-900 border-violet-300',
    description: 'Village, gram panchayat, or municipal ward datasets imported.',
    isCompleteCoverage: false,
  },
  ADMIN_HIERARCHY_VALIDATED: {
    label: 'ADMIN_HIERARCHY_VALIDATED',
    toneClass: 'bg-orange-100 text-orange-900 border-orange-300',
    description: 'Multi-level administrative units verified alongside boundary polygons.',
    isCompleteCoverage: false,
  },
  GEOMETRY_VALIDATED: {
    label: 'GEOMETRY_VALIDATED',
    toneClass: 'bg-yellow-100 text-yellow-900 border-yellow-300',
    description: 'ADM0/ADM1 polygons validated; detailed subnational market coverage may be absent.',
    isCompleteCoverage: false,
  },
  REGISTRY_ONLY: {
    label: 'REGISTRY_ONLY',
    toneClass: 'bg-stone-100 text-stone-700 border-stone-300',
    description: 'ISO country/territory metadata only; no boundary polygons or agricultural price feeds imported.',
    isCompleteCoverage: false,
  },
  NO_SOURCE_DATA_FOUND: {
    label: 'NO_SOURCE_DATA_FOUND',
    toneClass: 'bg-rose-100 text-rose-800 border-rose-300',
    description: 'No verified market observation records exist for this filter.',
    isCompleteCoverage: false,
  },
  NEEDS_MAPPING_REVIEW: {
    label: 'NEEDS_MAPPING_REVIEW',
    toneClass: 'bg-amber-50 text-amber-800 border-amber-300',
    description: 'Ambiguous or unverified commodity string held safely out of canonical promotion.',
    isCompleteCoverage: false,
  },
};

export function getStageMeta(stage: string) {
  return (
    STAGE_META[stage] || {
      label: stage || 'REGISTRY_ONLY',
      toneClass: 'bg-stone-100 text-stone-700 border-stone-300',
      description: 'Status derived from backend repository metadata.',
      isCompleteCoverage: false,
    }
  );
}

/**
 * Filter markets strictly to verified finite coordinates before rendering map pins.
 * Never invents fallback coordinates for markets lacking verified lat/lng.
 * When P1.6 `coord_verification_status` is provided, excludes unverified/conflicted/candidate points unless explicitly requested.
 */
export function filterMarketsWithVerifiedCoords(
  markets: AgriculturalMarketItem[],
  options: { includeCentroids?: boolean } = {}
): AgriculturalMarketItem[] {
  const includeCentroids = Boolean(options.includeCentroids);
  return markets.filter((m) => {
    const validNum =
      typeof m.lat === 'number' &&
      typeof m.lng === 'number' &&
      Number.isFinite(m.lat) &&
      Number.isFinite(m.lng) &&
      m.lat >= -90 &&
      m.lat <= 90 &&
      m.lng >= -180 &&
      m.lng <= 180 &&
      !(Math.abs(m.lat) < 1e-6 && Math.abs(m.lng) < 1e-6);
    if (!validNum) return false;
    if (m.coord_verification_status) {
      if (m.coord_verification_status === 'VERIFIED' && m.coordinate_granularity === 'market_point') {
        return true;
      }
      if (includeCentroids && m.coord_verification_status === 'UNVERIFIED') {
        return true;
      }
      return false;
    }
    return true;
  });
}

/**
 * Format [minLng, minLat, maxLng, maxLat] safely clipped to WGS84 for bbox queries.
 */
export function formatBboxQuery(west: number, south: number, east: number, north: number): string | null {
  if (![west, south, east, north].every((v) => typeof v === 'number' && Number.isFinite(v))) {
    return null;
  }
  const minLng = Math.max(-180, Math.min(179.9, west));
  const maxLng = Math.min(180, Math.max(minLng + 0.01, east));
  const minLat = Math.max(-90, Math.min(89.9, south));
  const maxLat = Math.min(90, Math.max(minLat + 0.01, north));
  return `${minLng.toFixed(4)},${minLat.toFixed(4)},${maxLng.toFixed(4)},${maxLat.toFixed(4)}`;
}

/**
 * Decide which administrative boundary level to query based on map zoom and selected country
 * so large subnational polygon sets are never dumped globally into the browser.
 */
export function resolveBoundaryRequestPlan(zoom: number, selectedCountryIso2: string | null): {
  admLevel: 'ADM0' | 'ADM1' | 'ADM2';
  limit: number;
  requiresCountryFilter: boolean;
} {
  if (zoom >= 6 && selectedCountryIso2 === 'IN') {
    return { admLevel: 'ADM2', limit: 120, requiresCountryFilter: true };
  }
  if (zoom >= 4 && selectedCountryIso2) {
    return { admLevel: 'ADM1', limit: 120, requiresCountryFilter: true };
  }
  return { admLevel: 'ADM0', limit: selectedCountryIso2 ? 5 : 90, requiresCountryFilter: false };
}

/**
 * Order country-specific administrative levels cleanly without imposing India's schema on other countries.
 */
export function buildCountryLevelTabs(availableLevels: AvailableAdminLevel[]): AvailableAdminLevel[] {
  return [...availableLevels].sort((a, b) => {
    if (a.level_order !== b.level_order) return a.level_order - b.level_order;
    return b.unit_count - a.unit_count;
  });
}

export function getBoundarySourceNotice(boundary: BoundaryItem): string {
  if (boundary.source_id.startsWith('natural_earth')) {
    return `${boundary.geometry_version || 'Natural Earth'} — Generalized cartographic polygons (${boundary.crs}); not legally authoritative national borders.`;
  }
  return `${boundary.geometry_version || boundary.source_id} (${boundary.crs})`;
}
