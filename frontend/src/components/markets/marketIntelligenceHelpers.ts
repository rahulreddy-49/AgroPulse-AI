import type { ComparableCommodityItem, ComparableMarketEntry } from '../../types/marketComparison';
import type { SavedMarketItem } from '../../types/workspace';
import { formatInrCurrency } from '../../utils/formatters';

export interface MarketOverviewCardStat {
  id: string;
  label: string;
  value: string;
  caption: string;
  tone: 'verified' | 'info' | 'neutral' | 'warning';
}

export function classifyObservationFreshness(
  arrivalDate?: string | null,
  anchorDate?: string | null
): { label: 'FRESH' | 'RECENT' | 'STALE' | 'UNKNOWN'; tone: 'verified' | 'info' | 'warning' | 'neutral'; daysGap: number | null } {
  if (!arrivalDate) return { label: 'UNKNOWN', tone: 'neutral', daysGap: null };
  const d = new Date(arrivalDate);
  const ref = anchorDate ? new Date(anchorDate) : new Date();
  if (Number.isNaN(d.getTime()) || Number.isNaN(ref.getTime())) {
    return { label: 'UNKNOWN', tone: 'neutral', daysGap: null };
  }
  const daysGap = Math.max(0, Math.round((ref.getTime() - d.getTime()) / (1000 * 60 * 60 * 24)));
  if (daysGap <= 7) return { label: 'FRESH', tone: 'verified', daysGap };
  if (daysGap <= 30) return { label: 'RECENT', tone: 'info', daysGap };
  return { label: 'STALE', tone: 'warning', daysGap };
}

export function filterComparableCommodities(
  items: ComparableCommodityItem[],
  query: string
): ComparableCommodityItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter(
    (item) =>
      item.display_name.toLowerCase().includes(q) ||
      item.canonical_crop_id.toLowerCase().includes(q) ||
      item.category.toLowerCase().includes(q)
  );
}

export function filterMarketsByLocation(
  markets: ComparableMarketEntry[],
  opts: { state?: string; district?: string; search?: string }
): ComparableMarketEntry[] {
  const s = (opts.state ?? '').trim().toLowerCase();
  const d = (opts.district ?? '').trim().toLowerCase();
  const q = (opts.search ?? '').trim().toLowerCase();
  return markets.filter((m) => {
    if (s && m.state.toLowerCase() !== s) return false;
    if (d && m.district.toLowerCase() !== d) return false;
    if (
      q &&
      !m.market_name.toLowerCase().includes(q) &&
      !m.district.toLowerCase().includes(q) &&
      !m.state.toLowerCase().includes(q)
    ) {
      return false;
    }
    return true;
  });
}

export function isMarketSaved(
  savedMarkets: SavedMarketItem[],
  canonicalMarketId?: string | null
): SavedMarketItem | undefined {
  if (!canonicalMarketId) return undefined;
  return savedMarkets.find((s) => s.canonical_market_id === canonicalMarketId);
}

export function formatModalPriceWithUnit(
  price?: number | null,
  currency = 'INR',
  unit = 'INR/quintal'
): string {
  if (price == null || !Number.isFinite(price) || price <= 0) return 'Unavailable';
  if (currency === 'INR') return formatInrCurrency(price);
  return `${currency} ${price.toLocaleString('en-US', { maximumFractionDigits: 2 })} (${unit})`;
}
