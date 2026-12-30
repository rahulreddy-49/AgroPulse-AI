import { getCropCategoryMeta, resolveCropCategory, type CropVisualCategory } from '../../assets/agri/cropVisuals';
import type { BadgeTone, KpiTone } from '../ui';
import type { SavedEconomicsScenario } from '../../types/farmEconomics';
import type { MarketplacePrepOverview } from '../../types/marketplacePrep';
import type {
  RecentActivityItem,
  SavedCropItem,
  WorkspaceOverviewResponse,
} from '../../types/workspace';
import { formatInrCurrency } from '../../utils/formatters';

export interface DashboardKpiSummary {
  id: string;
  title: string;
  value: string;
  unitLabel?: string;
  caption: string;
  provenanceLabel: string;
  provenanceTone: BadgeTone;
  tone: KpiTone;
}

export interface CropCategoryDistributionItem {
  category: CropVisualCategory;
  label: string;
  count: number;
  pctOfSaved: number;
  cropNames: string[];
  colorHex: string;
}

export interface UserProductionEntry {
  id: string;
  sourceKind: 'economics_actual' | 'economics_expected' | 'marketplace_lot';
  sourceLabel: string;
  badgeTone: BadgeTone;
  title: string;
  cropName: string;
  quantityDisplay: string;
  areaOrSeason?: string;
  dateLabel?: string;
}

export interface FarmChecklistItem {
  id: string;
  label: string;
  detail: string;
  ctaLabel: string;
  to: string;
  tone: BadgeTone;
}

const CATEGORY_CHART_HEX: Record<CropVisualCategory, string> = {
  grain: '#b45309',
  spice: '#ea580c',
  produce: '#dc2626',
  pulse: '#047857',
  fiber: '#2563eb',
  horticulture: '#7c3aed',
};

export function getTimeGreeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

export function deriveFarmDashboardKpis(params: {
  isAuthenticated: boolean;
  isDemo: boolean;
  workspaceOverview: WorkspaceOverviewResponse | null;
  scenarios: SavedEconomicsScenario[];
  marketplacePrep: MarketplacePrepOverview | null;
  activeCrop: string;
  activeMarketPriceInr: number;
  hasVerifiedMarketData: boolean;
  marketAsOfDate?: string | null;
  activeMarketName: string;
}): DashboardKpiSummary[] {
  const {
    isAuthenticated,
    isDemo,
    workspaceOverview,
    scenarios,
    marketplacePrep,
    activeCrop,
    activeMarketPriceInr,
    hasVerifiedMarketData,
    marketAsOfDate,
    activeMarketName,
  } = params;

  const savedCrops = workspaceOverview?.saved_crops ?? [];
  const savedMarkets = workspaceOverview?.saved_markets ?? [];

  // Calculate homogeneous farm area caption from saved economics scenarios if present
  let areaCaption = 'No saved crop acreage entered yet';
  if (scenarios.length > 0) {
    const acresTotal = scenarios.reduce((acc, s) => {
      const fd = s.scenario?.farm_details;
      const area = fd?.farm_area ?? 0;
      if (!Number.isFinite(area) || area <= 0) return acc;
      return acc + (fd?.area_unit === 'hectare' ? area * 2.47105 : area);
    }, 0);
    if (acresTotal > 0) {
      areaCaption = `${acresTotal.toFixed(1)} acres across ${scenarios.length} scenario(s)`;
    }
  } else if (savedCrops.length > 0) {
    const defCrop = savedCrops.find((c) => c.is_default) ?? savedCrops[0];
    areaCaption = `Default crop: ${defCrop.display_name}`;
  }

  const verifiedMandiCount = savedMarkets.filter((m) => m.market?.coordinates_verified).length;
  const lotCount = marketplacePrep?.lots?.length ?? 0;

  const fullScenario = scenarios[0] ?? null;
  const shortcutScenario = workspaceOverview?.recent_scenarios?.[0] ?? null;
  let econValue = 'Not Configured';
  let econCaption = 'Add cost & revenue budget in Farm Economics';
  let econProv = 'Setup Required';
  let econTone: BadgeTone = 'planned';
  if (isAuthenticated && fullScenario) {
    const m = fullScenario.evaluation?.metrics;
    if (m && m.calculation_status === 'COMPLETE' && m.net_estimated_return != null) {
      econValue = formatInrCurrency(m.net_estimated_return);
      econCaption = `${fullScenario.title} · User inputs`;
      econProv = 'Derived (User Inputs)';
      econTone = 'illustrative';
    } else {
      econValue = 'Withheld';
      econCaption = `${fullScenario.title} · Missing cost/price fields`;
      econProv = 'Incomplete Inputs';
      econTone = 'warning';
    }
  } else if (isAuthenticated && shortcutScenario) {
    if (shortcutScenario.net_estimated_return != null && shortcutScenario.calculation_status === 'COMPLETE') {
      econValue = formatInrCurrency(shortcutScenario.net_estimated_return);
      econCaption = `${shortcutScenario.title}`;
      econProv = 'Derived (User Inputs)';
      econTone = 'illustrative';
    } else {
      econValue = 'Withheld';
      econCaption = `${shortcutScenario.title} · Complete inputs in Planner`;
      econProv = 'Incomplete Inputs';
      econTone = 'warning';
    }
  }

  return [
    {
      id: 'saved-crops',
      title: 'Tracked Crops',
      value: isAuthenticated ? String(savedCrops.length) : 'Sign In',
      unitLabel: isAuthenticated ? (savedCrops.length === 1 ? 'crop' : 'crops') : undefined,
      caption: isAuthenticated ? areaCaption : 'Sign in to save farm crops & acreage',
      provenanceLabel: isAuthenticated ? (savedCrops.length > 0 ? 'User Profile' : 'Setup Ready') : 'Guest View',
      provenanceTone: isAuthenticated ? (savedCrops.length > 0 ? 'verified' : 'info') : 'neutral',
      tone: 'teal',
    },
    {
      id: 'saved-markets',
      title: 'Saved Mandis',
      value: isAuthenticated ? String(savedMarkets.length) : 'Sign In',
      unitLabel: isAuthenticated ? (savedMarkets.length === 1 ? 'mandi' : 'mandis') : undefined,
      caption: isAuthenticated
        ? savedMarkets.length > 0
          ? `${verifiedMandiCount} coordinate-verified`
          : 'Follow mandis for spot price monitoring'
        : 'Sign in to bookmark AGMARKNET mandis',
      provenanceLabel: isAuthenticated ? (savedMarkets.length > 0 ? 'User Watchlist' : 'Setup Ready') : 'Guest View',
      provenanceTone: isAuthenticated ? (savedMarkets.length > 0 ? 'verified' : 'info') : 'neutral',
      tone: 'blue',
    },
    {
      id: 'farm-economics',
      title: 'Net Farm Return',
      value: isAuthenticated ? econValue : 'Sign In',
      caption: isAuthenticated ? econCaption : 'Track cultivation costs & break-even INR',
      provenanceLabel: isAuthenticated ? econProv : 'Guest View',
      provenanceTone: isAuthenticated ? econTone : 'neutral',
      tone: 'gold',
    },
    {
      id: 'market-spot',
      title: `${activeCrop} Spot Price`,
      value: isDemo
        ? formatInrCurrency(activeMarketPriceInr)
        : hasVerifiedMarketData && activeMarketPriceInr > 0
          ? formatInrCurrency(activeMarketPriceInr)
          : 'Unavailable',
      unitLabel: hasVerifiedMarketData || isDemo ? '/ quintal' : undefined,
      caption: isDemo
        ? `Simulated benchmark · ${activeMarketName}`
        : hasVerifiedMarketData
          ? `${activeMarketName}${marketAsOfDate ? ` · ${marketAsOfDate}` : ''}${lotCount > 0 ? ` · ${lotCount} prep lots` : ''}`
          : `No verified AGMARKNET price at ${activeMarketName}`,
      provenanceLabel: isDemo ? 'Demo Simulation' : hasVerifiedMarketData ? 'AGMARKNET Observed' : 'No Observations',
      provenanceTone: isDemo ? 'illustrative' : hasVerifiedMarketData ? 'verified' : 'warning',
      tone: 'orange',
    },
  ];
}

export function aggregateCropDistribution(savedCrops: SavedCropItem[]): CropCategoryDistributionItem[] {
  if (!savedCrops || savedCrops.length === 0) return [];
  const buckets = new Map<CropVisualCategory, { count: number; cropNames: string[] }>();

  for (const crop of savedCrops) {
    const category = resolveCropCategory(crop.display_name || crop.category);
    const existing = buckets.get(category) ?? { count: 0, cropNames: [] };
    existing.count += 1;
    existing.cropNames.push(crop.display_name);
    buckets.set(category, existing);
  }

  const total = savedCrops.length;
  return Array.from(buckets.entries())
    .map(([category, info]) => {
      const meta = getCropCategoryMeta(category);
      return {
        category,
        label: meta.label,
        count: info.count,
        pctOfSaved: Math.round((info.count / total) * 1000) / 10,
        cropNames: info.cropNames,
        colorHex: CATEGORY_CHART_HEX[category],
      };
    })
    .sort((a, b) => b.count - a.count);
}

export function extractUserProductionEntries(
  scenarios: SavedEconomicsScenario[],
  marketplacePrep: MarketplacePrepOverview | null
): UserProductionEntry[] {
  const entries: UserProductionEntry[] = [];

  for (const sc of scenarios) {
    const fd = sc.scenario?.farm_details;
    const yp = sc.scenario?.yield_production;
    if (!yp) continue;
    const cropLabel = fd?.crop_name || fd?.crop_id || sc.crop_id || 'Crop';
    if (yp.harvested_quantity != null && yp.harvested_quantity > 0) {
      entries.push({
        id: `econ-harvest-${sc.id}`,
        sourceKind: yp.is_actual_harvest ? 'economics_actual' : 'economics_expected',
        sourceLabel: yp.is_actual_harvest ? 'Actual Harvest (User Input)' : 'Harvest Estimate (User Input)',
        badgeTone: yp.is_actual_harvest ? 'verified' : 'illustrative',
        title: sc.title,
        cropName: cropLabel,
        quantityDisplay: `${yp.harvested_quantity} ${yp.quantity_unit}`,
        areaOrSeason: `${fd?.farm_area ?? ''} ${fd?.area_unit ?? ''} · ${fd?.cultivation_season ?? ''}`.trim(),
        dateLabel: sc.updated_at ? new Date(sc.updated_at).toLocaleDateString('en-IN') : undefined,
      });
    } else if (yp.expected_yield != null && yp.expected_yield > 0) {
      entries.push({
        id: `econ-yield-${sc.id}`,
        sourceKind: 'economics_expected',
        sourceLabel: 'Expected Yield Assumption',
        badgeTone: 'illustrative',
        title: sc.title,
        cropName: cropLabel,
        quantityDisplay: `${yp.expected_yield} ${yp.yield_unit}`,
        areaOrSeason: `${fd?.farm_area ?? ''} ${fd?.area_unit ?? ''} · ${fd?.cultivation_season ?? ''}`.trim(),
        dateLabel: sc.updated_at ? new Date(sc.updated_at).toLocaleDateString('en-IN') : undefined,
      });
    }
  }

  for (const lot of marketplacePrep?.lots ?? []) {
    if (lot.status === 'ARCHIVED') continue;
    entries.push({
      id: `lot-${lot.id}`,
      sourceKind: 'marketplace_lot',
      sourceLabel: `Trade Lot (${lot.status})`,
      badgeTone: lot.status === 'DISPATCHED' ? 'verified' : 'info',
      title: `${lot.crop_display_name}${lot.variety ? ` (${lot.variety})` : ''}`,
      cropName: lot.crop_display_name,
      quantityDisplay: `${lot.quantity} ${lot.quantity_unit} (${lot.normalized_quintals.toFixed(1)} qtl)`,
      areaOrSeason: lot.farm_location || undefined,
      dateLabel: lot.harvest_date || undefined,
    });
  }

  return entries;
}

export function buildFarmSetupChecklist(params: {
  isAuthenticated: boolean;
  workspaceOverview: WorkspaceOverviewResponse | null;
  scenarios: SavedEconomicsScenario[];
  marketplacePrep: MarketplacePrepOverview | null;
}): FarmChecklistItem[] {
  const { isAuthenticated, workspaceOverview, scenarios, marketplacePrep } = params;
  if (!isAuthenticated) {
    return [
      {
        id: 'auth-signin',
        label: 'Sign in for Personalized Farm Tracking',
        detail: 'Save crops, monitor favorite AGMARKNET mandis, record farm cost budgets, and resume workspace activity.',
        ctaLabel: 'Sign In',
        to: '/login',
        tone: 'info',
      },
      {
        id: 'guest-explorer',
        label: 'Inspect Verified Markets Across India',
        detail: '297 verified mandis across 17 States/UTs with strict 1:1 ISRO Bhuvan coordinates.',
        ctaLabel: 'Open Global Explorer',
        to: '/explorer',
        tone: 'verified',
      },
      {
        id: 'guest-economics',
        label: 'Model Cultivation & Break-Even Budgets',
        detail: 'Calculate explicit cash/non-cash costs in INR without hidden synthetic margins.',
        ctaLabel: 'Open Farm Economics',
        to: '/farm-economics',
        tone: 'illustrative',
      },
    ];
  }

  const items: FarmChecklistItem[] = [];
  if ((workspaceOverview?.saved_crops?.length ?? 0) === 0) {
    items.push({
      id: 'add-crop',
      label: 'Configure Your First Crop',
      detail: 'Pin your primary crop, variety, and grade in My Workspace for one-click market tracking.',
      ctaLabel: 'Add Crop',
      to: '/workspace',
      tone: 'planned',
    });
  }
  if ((workspaceOverview?.saved_markets?.length ?? 0) === 0) {
    items.push({
      id: 'add-market',
      label: 'Follow Preferred AGMARKNET Mandis',
      detail: 'Save canonical mandis to compare live modal arrival prices side-by-side.',
      ctaLabel: 'Save Mandi',
      to: '/workspace',
      tone: 'planned',
    });
  }
  const incompleteScenario = scenarios.find((s) => s.evaluation?.metrics?.calculation_status === 'INCOMPLETE');
  if (incompleteScenario) {
    items.push({
      id: `complete-econ-${incompleteScenario.id}`,
      label: `Complete "${incompleteScenario.title}" Cost Budget`,
      detail: 'Expected yield or selling price assumption is missing; profit return is cleanly withheld.',
      ctaLabel: 'Finish Budget',
      to: '/farm-economics',
      tone: 'warning',
    });
  } else if (scenarios.length === 0 && (workspaceOverview?.recent_scenarios?.length ?? 0) === 0) {
    items.push({
      id: 'new-econ',
      label: 'Create a Farm Economics Scenario',
      detail: 'Record real cultivation expenses, yield units, and break-even mandi target prices.',
      ctaLabel: 'New Budget',
      to: '/farm-economics',
      tone: 'info',
    });
  }

  const readyLot = marketplacePrep?.lots?.find((l) => l.status === 'READY');
  if (readyLot) {
    items.push({
      id: `dispatch-lot-${readyLot.id}`,
      label: `Trade Prep Ready: ${readyLot.crop_display_name} (${readyLot.quantity} ${readyLot.quantity_unit})`,
      detail: 'Review linked buyer offers, mandi benchmarks, and dispatch draft in Marketplace Prep.',
      ctaLabel: 'Review Lot',
      to: '/marketplace',
      tone: 'verified',
    });
  }

  if (items.length === 0) {
    items.push(
      {
        id: 'compare-mandis',
        label: 'Check Verified Cross-Mandi Price Spreads',
        detail: 'Compare arrival modal prices and coordinate-verified distance across mandis.',
        ctaLabel: 'Compare Mandis',
        to: '/markets/compare',
        tone: 'verified',
      },
      {
        id: 'check-forecasts',
        label: 'Inspect Walk-Forward Statistical Baselines',
        detail: 'Review causal past-only forecast horizons (h=1, 3, 7) paired with empirical intervals.',
        ctaLabel: 'Open Forecasts',
        to: '/forecasts',
        tone: 'forecast',
      }
    );
  }
  return items.slice(0, 4);
}

export function formatRecentActivityLabel(item: RecentActivityItem): string {
  return item.activity_type.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (m) => m.toUpperCase());
}
