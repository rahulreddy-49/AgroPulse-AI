export type ModuleImplementationStatus = 'implemented' | 'partial' | 'planned';

export type NavIconKey =
  | 'dashboard'
  | 'markets'
  | 'compare'
  | 'marketplace'
  | 'forecasts'
  | 'weather'
  | 'economics'
  | 'cropSoil'
  | 'services'
  | 'assistant'
  | 'explorer'
  | 'admin';

export interface AppModuleNavItem {
  id: string;
  figmaPage: string;
  label: string;
  shortLabel: string;
  route: string;
  subLabel: string;
  icon: NavIconKey;
  status: ModuleImplementationStatus;
  mobilePrimary?: boolean;
  requiredPermission?: string;
  keywords: string[];
  plannedPhase?: string;
}

/**
 * Single centralized navigation registry covering all 12 approved Figma module pillars
 * plus live Statistical Forecasts. Eliminates divergent mobile/desktop module lists.
 */
export const AGROPULSE_MODULES: readonly AppModuleNavItem[] = [
  {
    id: 'workspace',
    figmaPage: '01 — Desktop Dashboard',
    label: 'Workspace Dashboard',
    shortLabel: 'Home',
    route: '/dashboard',
    subLabel: 'Market & Weather Decision Hub',
    icon: 'dashboard',
    status: 'partial',
    mobilePrimary: true,
    keywords: ['home', 'overview', 'workspace', 'dashboard', 'prices', 'mandi'],
  },
  {
    id: 'markets',
    figmaPage: '02 — Market Intelligence',
    label: 'Market Intelligence',
    shortLabel: 'Markets',
    route: '/markets',
    subLabel: 'Observed Curves & Benchmarks',
    icon: 'markets',
    status: 'partial',
    mobilePrimary: true,
    keywords: ['market', 'agmarknet', 'benchmarks', 'ec', 'world bank', 'spread'],
  },
  {
    id: 'forecasts',
    figmaPage: '02 — Market Intelligence (h=1,3,7)',
    label: 'Statistical Forecasts',
    shortLabel: 'Forecasts',
    route: '/forecasts',
    subLabel: 'Causal Walk-Forward Baselines',
    icon: 'forecasts',
    status: 'implemented',
    mobilePrimary: true,
    keywords: ['forecast', 'statistical', 'baseline', 'horizon', 'mae', 'mase'],
  },
  {
    id: 'explorer',
    figmaPage: '10 — Global Explorer',
    label: 'Global Explorer',
    shortLabel: 'Explorer',
    route: '/explorer',
    subLabel: '252 Countries, LGD & 198 Crops',
    icon: 'explorer',
    status: 'implemented',
    mobilePrimary: true,
    keywords: ['global', 'explorer', 'map', 'lgd', 'boundaries', 'geointelligence'],
  },
  {
    id: 'compare',
    figmaPage: '03 — Market Comparison',
    label: 'Market Comparison',
    shortLabel: 'Compare',
    route: '/markets/compare',
    subLabel: 'Net-Margin Mandi Spread Comparator',
    icon: 'compare',
    status: 'planned',
    plannedPhase: 'P1.2',
    keywords: ['compare', 'arbitrage', 'margin', 'freight', 'net spread'],
  },
  {
    id: 'marketplace',
    figmaPage: '04 — Digital Marketplace',
    label: 'Digital Marketplace',
    shortLabel: 'Trade',
    route: '/marketplace',
    subLabel: 'e-NAM Lot Prep & Bid Evaluator',
    icon: 'marketplace',
    status: 'planned',
    plannedPhase: 'P3.2',
    keywords: ['enam', 'marketplace', 'lot', 'bid', 'offer', 'commission'],
  },
  {
    id: 'weather',
    figmaPage: '05 — Weather & Climate Intelligence',
    label: 'Weather & Climate',
    shortLabel: 'Weather',
    route: '/weather',
    subLabel: 'Open-Meteo Forecast & NASA POWER',
    icon: 'weather',
    status: 'partial',
    plannedPhase: 'P2.1',
    keywords: ['weather', 'climate', 'nasa', 'open-meteo', 'rain', 'spray'],
  },
  {
    id: 'economics',
    figmaPage: '06 — Farm Economics',
    label: 'Farm Economics',
    shortLabel: 'Economics',
    route: '/farm-economics',
    subLabel: 'Cost Budgets & Break-Even Planner',
    icon: 'economics',
    status: 'planned',
    plannedPhase: 'P2.2',
    keywords: ['profit', 'economics', 'budget', 'cost', 'break-even', 'storage'],
  },
  {
    id: 'cropSoil',
    figmaPage: '07 — Crop & Soil Intelligence',
    label: 'Crop & Soil Intel',
    shortLabel: 'Crop/Soil',
    route: '/crop-soil',
    subLabel: 'Soil Health Card, IPM & Pathology',
    icon: 'cropSoil',
    status: 'planned',
    plannedPhase: 'P2.3',
    keywords: ['soil', 'shc', 'fertilizer', 'npk', 'disease', 'ipm'],
  },
  {
    id: 'services',
    figmaPage: '08 — Rural Services & Kisan Suvidha',
    label: 'Rural Services & Kisan',
    shortLabel: 'Services',
    route: '/services',
    subLabel: 'Helpline, Dealers, Labs & PMFBY',
    icon: 'services',
    status: 'planned',
    plannedPhase: 'P3.3',
    keywords: ['kisan suvidha', 'helpline', 'pmfby', 'schemes', 'cold storage', 'vet'],
  },
  {
    id: 'assistant',
    figmaPage: '09 — AI Agricultural Assistant',
    label: 'AI Strategy Assistant',
    shortLabel: 'AI Tutor',
    route: '/assistant',
    subLabel: 'Grounded Agronomy Copilot',
    icon: 'assistant',
    status: 'partial',
    plannedPhase: 'P3.1',
    keywords: ['ai', 'tutor', 'assistant', 'copilot', 'groq', 'gemini'],
  },
  {
    id: 'admin',
    figmaPage: '11 — Data Lab & Admin',
    label: 'Data Lab & Admin',
    shortLabel: 'Admin',
    route: '/admin',
    subLabel: 'Runtime Meta, Coverage & CSV Lab',
    icon: 'admin',
    status: 'partial',
    requiredPermission: 'ADMIN_ML_UPLOAD',
    plannedPhase: 'P4.1',
    keywords: ['admin', 'data lab', 'upload', 'model', 'governance', 'security'],
  },
] as const;

export function getPrimaryMobileNavModules(): AppModuleNavItem[] {
  return AGROPULSE_MODULES.filter((item) => item.mobilePrimary);
}

export function getOverflowNavModules(): AppModuleNavItem[] {
  return AGROPULSE_MODULES.filter((item) => !item.mobilePrimary);
}

export function isRouteMatch(pathname: string, targetRoute: string): boolean {
  if (targetRoute === '/dashboard') {
    return pathname === '/dashboard' || pathname === '/workspace';
  }
  return pathname === targetRoute || pathname.startsWith(`${targetRoute}/`);
}

export function getActiveModule(pathname: string): AppModuleNavItem | undefined {
  return AGROPULSE_MODULES.find((item) => isRouteMatch(pathname, item.route));
}

export function filterModulesByQuery(query: string): AppModuleNavItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return [...AGROPULSE_MODULES];
  return AGROPULSE_MODULES.filter(
    (item) =>
      item.label.toLowerCase().includes(q) ||
      item.subLabel.toLowerCase().includes(q) ||
      item.figmaPage.toLowerCase().includes(q) ||
      item.keywords.some((kw) => kw.toLowerCase().includes(q))
  );
}
