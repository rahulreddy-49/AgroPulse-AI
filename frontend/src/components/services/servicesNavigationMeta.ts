/**
 * AgroPulse-AI — Phase 2 Stage 2.6 Workstream 3: Cross-Module Navigation Contracts
 * Pure UI metadata adapter (zero duplicate weather/soil/market/economics calculations).
 *
 * Route-Contract Audit Summary:
 * - /weather (WeatherIntelligencePage initialTab='overview') & /climate-history (initialTab='historical')
 * - /crop-soil (CropSoilIntelligencePage)
 * - /marketplace (ProtectedRoute requiredPermission='MARKET_PREP_WORKFLOW' -> MarketplacePrepPage)
 * - /markets/compare (MarketComparisonPage)
 * - /farm-economics (FarmEconomicsPage)
 * None of these destinations parse personal IDs, coordinates, policy refs, or crop filters via query params;
 * therefore all internal handoffs are strictly context-free canonical links with clear provenance boundaries.
 */

export type InternalDestinationId =
  | 'weather'
  | 'crop-soil'
  | 'marketplace'
  | 'markets-compare'
  | 'farm-economics';

export interface CrossModuleHandoffContract {
  id: InternalDestinationId;
  route: '/weather' | '/crop-soil' | '/marketplace' | '/markets/compare' | '/farm-economics';
  secondaryRoute?: '/climate-history';
  secondaryLabel?: string;
  label: string;
  actionLabel: string;
  authorityNote: string;
  description: string;
  provenanceBadge: string;
  requiresSignInRole?: string;
  external: false;
  carriesQueryParams: false;
}

export interface FarmerJourneyStep {
  label: string;
  kind: 'CURRENT_PAGE_SECTION' | 'INTERNAL_MODULE' | 'EXTERNAL_OFFICIAL_PORTAL';
  to?: string;
  officialUrl?: string;
  sectionHint?: string;
}

export interface FarmerJourneyPathway {
  id:
    | 'before-selling-produce'
    | 'soil-and-crop-support'
    | 'post-harvest-preparation'
    | 'agricultural-support';
  title: string;
  summary: string;
  disclaimer: string;
  steps: readonly FarmerJourneyStep[];
}

export const CROSS_MODULE_HANDOFF_CONTRACTS: readonly CrossModuleHandoffContract[] = [
  {
    id: 'weather',
    route: '/weather',
    secondaryRoute: '/climate-history',
    secondaryLabel: 'NASA POWER Historical Climate',
    label: 'Weather & Climate',
    actionLabel: 'Open Weather & Climate',
    authorityNote:
      'Authoritative live Open-Meteo 7-day forecast separated from NASA POWER gridded satellite climatology (not local station sensors).',
    description:
      'Check live spray/irrigation/harvest rain windows and 365-day gridded climate context directly in AgroPulse Weather.',
    provenanceBadge: 'Open-Meteo + Gridded Climatology',
    external: false,
    carriesQueryParams: false,
  },
  {
    id: 'crop-soil',
    route: '/crop-soil',
    label: 'Crop & Soil Intel',
    actionLabel: 'Open Crop & Soil Intel',
    authorityNote:
      'Authoritative 198-crop explorer, user-entered Soil Health Card & fertilizer calculator, and non-prescriptive ICAR IPM guides.',
    description:
      'Enter lab SHC results, calculate N/P2O5/K2O bag equivalents, and browse Crop & Soil IPM references.',
    provenanceBadge: 'User-Entered SHC + ICAR IPM',
    external: false,
    carriesQueryParams: false,
  },
  {
    id: 'marketplace',
    route: '/marketplace',
    label: 'Marketplace Prep',
    actionLabel: 'Open Marketplace Prep',
    authorityNote:
      'INTERNAL_PRE_MANDI_PREPARATION_NOT_OFFICIAL_ENAM • Warehouse notes tagged USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY (requires Farmer/Trader/FPO sign-in).',
    description:
      'Organize produce lots, internal dispatch notes, buyer offers, logistics & personal storage plans without e-NAM auction claims.',
    provenanceBadge: 'Internal Prep (Not Official e-NAM)',
    requiresSignInRole: 'Sign-in required (Farmer / Trader / FPO / Admin)',
    external: false,
    carriesQueryParams: false,
  },
  {
    id: 'markets-compare',
    route: '/markets/compare',
    label: 'Market Comparison',
    actionLabel: 'Open Market Comparison',
    authorityNote:
      'Verified AGMARKNET observations matched by identical crop, compatible variety/grade, INR/quintal unit, and explicit date-gap checks (zero interpolation).',
    description:
      'Select your commodity directly on Market Comparison to inspect verified cross-mandi spreads and missing-coordinate notices.',
    provenanceBadge: 'Verified AGMARKNET Observations',
    external: false,
    carriesQueryParams: false,
  },
  {
    id: 'farm-economics',
    route: '/farm-economics',
    label: 'Farm Economics',
    actionLabel: 'Open Farm Economics',
    authorityNote:
      'Separates user-entered cost/yield assumptions from verified market prices; never auto-creates saved financial scenarios.',
    description:
      'Build 9-category cultivation cost budgets, calculate break-even yield, and compare hold-vs-sell scenarios.',
    provenanceBadge: 'User Assumptions vs Verified Prices',
    external: false,
    carriesQueryParams: false,
  },
] as const;

export const FARMER_NAVIGATION_JOURNEYS: readonly FarmerJourneyPathway[] = [
  {
    id: 'before-selling-produce',
    title: 'Journey 1 — Before Selling Produce',
    summary: 'Weather Check -> Multi-Mandi Spreads -> Economics Break-Even -> Internal Pre-Mandi Prep',
    disclaimer:
      'Internal planning workflow only. Select crops/markets cleanly inside each destination; zero personal IDs or financials leave your session.',
    steps: [
      { label: 'Kisan Suvidha Hub', kind: 'CURRENT_PAGE_SECTION', to: '/services' },
      { label: 'Weather & Climate', kind: 'INTERNAL_MODULE', to: '/weather' },
      { label: 'Multi-Mandi Comparison', kind: 'INTERNAL_MODULE', to: '/markets/compare' },
      { label: 'Farm Economics', kind: 'INTERNAL_MODULE', to: '/farm-economics' },
      { label: 'Marketplace Prep (Pre-Mandi)', kind: 'INTERNAL_MODULE', to: '/marketplace' },
    ],
  },
  {
    id: 'soil-and-crop-support',
    title: 'Journey 2 — Soil & Crop Support',
    summary: 'ICAR Soil Sampling Prep -> Official SHC Portal -> Crop & Soil SHC Calculator & IPM Library',
    disclaimer:
      'AgroPulse never books soil lab appointments or verifies lab accreditation; use soilhealth.dac.gov.in for official portal tracking.',
    steps: [
      { label: 'Soil Sampling Prep SOP', kind: 'CURRENT_PAGE_SECTION', sectionHint: 'guides' },
      {
        label: 'Soil Health Card Portal (External .gov.in)',
        kind: 'EXTERNAL_OFFICIAL_PORTAL',
        officialUrl: 'https://soilhealth.dac.gov.in/',
      },
      { label: 'Crop & Soil Intelligence (SHC + IPM)', kind: 'INTERNAL_MODULE', to: '/crop-soil' },
    ],
  },
  {
    id: 'post-harvest-preparation',
    title: 'Journey 3 — Post-Harvest & Storage Preparation',
    summary: 'PMFBY Loss-Intimation Prep -> Open-Meteo Rain/Dry Windows -> Pre-Mandi Warehouse Notes',
    disclaimer:
      'Following these planning links never files a PMFBY claim or reserves a WDRA-registered warehouse.',
    steps: [
      { label: 'PMFBY Loss-Intimation Prep', kind: 'CURRENT_PAGE_SECTION', sectionHint: 'pmfby' },
      { label: 'Weather & Climate Windows', kind: 'INTERNAL_MODULE', to: '/weather' },
      { label: 'Marketplace Warehouse Notes', kind: 'INTERNAL_MODULE', to: '/marketplace' },
    ],
  },
  {
    id: 'agricultural-support',
    title: 'Journey 4 — Agricultural Support & Helpline Context',
    summary: 'Opt-In KCC Call Brief -> Check Live Crop/Soil or Weather Context Manually',
    disclaimer:
      'Context-free route handoffs only. Check your own crop and weather tabs before dialing 1800-180-1551 manually.',
    steps: [
      { label: 'KCC Consent Call-Prep Drawer', kind: 'CURRENT_PAGE_SECTION', sectionHint: 'kcc' },
      { label: 'Crop & Soil Intel', kind: 'INTERNAL_MODULE', to: '/crop-soil' },
      { label: 'Weather & Climate', kind: 'INTERNAL_MODULE', to: '/weather' },
    ],
  },
] as const;

export function containsSensitiveUrlLeakage(url: string): boolean {
  const lower = url.toLowerCase();
  if (url.includes('?') || url.includes('#')) {
    return true;
  }
  const forbiddenFragments = [
    'aadhaar',
    'policy',
    'claim',
    'phone',
    'lat=',
    'lng=',
    'bank',
    'token',
    'crop=',
    'budget',
  ];
  return forbiddenFragments.some((token) => lower.includes(token));
}
