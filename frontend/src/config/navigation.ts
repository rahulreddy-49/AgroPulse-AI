export type ModuleImplementationStatus = 'implemented' | 'partial' | 'planned';

export type ExperienceShellMode = 'web' | 'mobile_app';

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
    subLabel: 'Personalized Workspace & Decision Hub',
    icon: 'dashboard',
    status: 'implemented',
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
    status: 'implemented',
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
    subLabel: 'Verified Cross-Mandi Spreads',
    icon: 'compare',
    status: 'implemented',
    keywords: ['compare', 'arbitrage', 'margin', 'spread', 'cross-mandi'],
  },
  {
    id: 'marketplace',
    figmaPage: '04 — Digital Marketplace',
    label: 'Marketplace Prep',
    shortLabel: 'Trade',
    route: '/marketplace',
    subLabel: 'Lots, Dispatch, Offers & Storage',
    icon: 'marketplace',
    status: 'implemented',
    keywords: ['enam', 'marketplace', 'lot', 'bid', 'offer', 'commission', 'dispatch', 'warehouse'],
  },
  {
    id: 'weather',
    figmaPage: '05 — Weather & Climate Intelligence',
    label: 'Weather & Climate',
    shortLabel: 'Weather',
    route: '/weather',
    subLabel: 'Open-Meteo Forecast & NASA POWER',
    icon: 'weather',
    status: 'implemented',
    keywords: ['weather', 'climate', 'climate-history', 'nasa', 'open-meteo', 'rain', 'spray'],
  },
  {
    id: 'economics',
    figmaPage: '06 — Farm Economics',
    label: 'Farm Economics',
    shortLabel: 'Economics',
    route: '/farm-economics',
    subLabel: 'Cost Budgets, Break-Even & Scenarios',
    icon: 'economics',
    status: 'implemented',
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
    status: 'implemented',
    keywords: ['soil', 'shc', 'fertilizer', 'npk', 'disease', 'ipm', 'crops'],
  },
  {
    id: 'services',
    figmaPage: '08 — Rural Services & Kisan Suvidha',
    label: 'Rural Services & Kisan',
    shortLabel: 'Services',
    route: '/services',
    subLabel: 'Helpline, Schemes, PMFBY & Directories',
    icon: 'services',
    status: 'implemented',
    keywords: ['kisan suvidha', 'helpline', 'pmfby', 'schemes', 'cold storage', 'vet', '1800-180-1551'],
  },
  {
    id: 'assistant',
    figmaPage: '09 — AI Agricultural Assistant',
    label: 'AI Strategy Assistant',
    shortLabel: 'AI Tutor',
    route: '/assistant',
    subLabel: 'Grounded 4-Part Decision Copilot',
    icon: 'assistant',
    status: 'implemented',
    keywords: ['ai', 'tutor', 'assistant', 'copilot', 'groq', 'gemini'],
  },
  {
    id: 'admin',
    figmaPage: '11 — Data Lab & Admin',
    label: 'Data Lab & Admin',
    shortLabel: 'Admin',
    route: '/admin',
    subLabel: 'Governance, Users, Audit, Quality & Labs',
    icon: 'admin',
    status: 'partial',
    requiredPermission: 'ADMIN_ML_UPLOAD',
    plannedPhase: 'P4.1',
    keywords: ['admin', 'data lab', 'upload', 'model', 'governance', 'security', 'dictionary', 'quality', 'metrics', 'sources', 'users', 'rbac', 'audit', 'logs'],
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

/**
 * RBAC-safe navigation filter: excludes permission-gated entries (e.g. Data Lab & Admin)
 * from Farmer/Buyer/Guest navigation bars, drawers, and search jump lists.
 */
export function getVisibleModules(
  hasPermission: (permission: string) => boolean
): AppModuleNavItem[] {
  return AGROPULSE_MODULES.filter(
    (item) => !item.requiredPermission || hasPermission(item.requiredPermission)
  );
}

export interface AppStyleNavItem {
  key: 'home' | 'markets' | 'farm' | 'marketplace' | 'assistant';
  moduleId: string;
  label: string;
  route: string;
  icon: NavIconKey;
  matchRoutes: string[];
}

export const MOBILE_APP_NAV_ITEMS: readonly AppStyleNavItem[] = [
  {
    key: 'home',
    moduleId: 'workspace',
    label: 'Home',
    route: '/dashboard',
    icon: 'dashboard',
    matchRoutes: ['/dashboard', '/workspace'],
  },
  {
    key: 'markets',
    moduleId: 'markets',
    label: 'Markets',
    route: '/markets',
    icon: 'markets',
    matchRoutes: ['/markets', '/markets/compare', '/forecasts'],
  },
  {
    key: 'farm',
    moduleId: 'economics',
    label: 'Farm',
    route: '/farm-economics',
    icon: 'cropSoil',
    matchRoutes: ['/farm-economics', '/crop-soil', '/weather', '/climate-history'],
  },
  {
    key: 'marketplace',
    moduleId: 'marketplace',
    label: 'Marketplace',
    route: '/marketplace',
    icon: 'marketplace',
    matchRoutes: ['/marketplace'],
  },
  {
    key: 'assistant',
    moduleId: 'assistant',
    label: 'Assistant',
    route: '/assistant',
    icon: 'assistant',
    matchRoutes: ['/assistant', '/services'],
  },
] as const;

/**
 * Returns the 5 farmer-centric Mobile App-Style bottom navigation tabs.
 * Never exposes administrative tooling in the farmer bottom bar.
 */
export function getAppStyleBottomNavModules(): readonly AppStyleNavItem[] {
  return MOBILE_APP_NAV_ITEMS;
}

export function isAppNavTabActive(pathname: string, item: AppStyleNavItem): boolean {
  return item.matchRoutes.some((route) =>
    route === '/markets'
      ? pathname === '/markets'
      : pathname === route || pathname.startsWith(`${route}/`)
  );
}
