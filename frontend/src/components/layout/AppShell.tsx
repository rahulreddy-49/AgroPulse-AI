import React, { useEffect, useMemo, useState } from 'react';
import {
  Bookmark,
  ChevronRight,
  LayoutGrid,
  LogIn,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Search,
  ShieldCheck,
  Smartphone,
  Sprout,
  Sun,
  UserCheck,
  X,
} from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  filterModulesByQuery,
  getActiveModule,
  getAppStyleBottomNavModules,
  getOverflowNavModules,
  getPrimaryMobileNavModules,
  getVisibleModules,
  isAppNavTabActive,
  isRouteMatch,
  type AppModuleNavItem,
} from '../../config/navigation';
import { useAuth } from '../../context/AuthContext';
import { useShell } from '../../context/ShellContext';
import { useTheme } from '../../context/ThemeContext';
import { Badge, Button, DetailSheet, FormField, IconButton } from '../ui';
import { ModuleIcon } from './ModuleIcon';
import { RuntimeMetadataBar } from './RuntimeMetadataBar';

export interface BreadcrumbItem {
  label: string;
  to?: string;
}

export interface AppShellProps {
  title?: string;
  subtitle?: string;
  breadcrumbs?: BreadcrumbItem[];
  headerActions?: React.ReactNode;
  hideRuntimeBar?: boolean;
  showRuntimeBar?: boolean;
  children: React.ReactNode;
}

function getTimeOfDayGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good Morning';
  if (hour < 17) return 'Good Afternoon';
  return 'Good Evening';
}

function statusBadgeForModule(item: AppModuleNavItem): {
  tone: 'verified' | 'info' | 'planned';
  label: string;
} {
  if (item.status === 'implemented') return { tone: 'verified', label: 'Live' };
  if (item.status === 'partial') return { tone: 'info', label: 'Partial' };
  return { tone: 'planned', label: item.plannedPhase ?? 'Planned' };
}

/**
 * Shared Stage 2.1 AgroPulse-AI Application Shell supporting three synchronized experiences:
 * 1) Desktop Website (1440px persistent sidebar + sticky utility bar) & Tablet Rail (1024px)
 * 2) Responsive Mobile Website (390px / 320px sticky bottom bar + More drawer)
 * 3) Mobile App-Style Shell (5-tab farmer bottom navigation: Home, Markets, Farm, Marketplace, Assistant)
 */
export const AppShell: React.FC<AppShellProps> = ({
  title,
  subtitle,
  breadcrumbs,
  headerActions,
  hideRuntimeBar = false,
  showRuntimeBar,
  children,
}) => {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { isDarkMode, toggleDarkMode } = useTheme();
  const shellState = typeof useShell === 'function' ? useShell() : undefined;
  const isMobileAppShell = shellState?.isMobileAppShell ?? false;
  const toggleShellMode = shellState?.toggleShellMode ?? (() => {});
  const { isAuthenticated, user, hasPermission, logout } = useAuth();
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    if (!searchOpen) return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [searchOpen]);

  const visibleModules = useMemo(() => getVisibleModules(hasPermission), [hasPermission]);
  const primaryMobile = useMemo(() => getPrimaryMobileNavModules(), []);
  const appStyleTabs = useMemo(() => getAppStyleBottomNavModules(), []);
  const overflowModules = useMemo(
    () =>
      getOverflowNavModules().filter(
        (item) => !item.requiredPermission || hasPermission(item.requiredPermission)
      ),
    [hasPermission]
  );
  const activeModule = useMemo(() => getActiveModule(pathname), [pathname]);
  const isOverflowActive = useMemo(
    () => overflowModules.some((m) => isRouteMatch(pathname, m.route)),
    [overflowModules, pathname]
  );

  const searchMatches = useMemo(
    () =>
      filterModulesByQuery(searchQuery).filter(
        (item) => !item.requiredPermission || hasPermission(item.requiredPermission)
      ),
    [hasPermission, searchQuery]
  );

  const resolvedTitle = title ?? activeModule?.label ?? 'AgroPulse AI';
  const resolvedSubtitle =
    subtitle ?? activeModule?.subLabel ?? 'Global Agricultural Decision Intelligence';
  const sheetModules = isMobileAppShell ? visibleModules : overflowModules;
  const shouldRenderRuntimeBar =
    !hideRuntimeBar && (showRuntimeBar ?? activeModule?.id === 'admin');
  const greetingText =
    user && (activeModule?.id === 'dashboard' || pathname === '/workspace')
      ? `${getTimeOfDayGreeting()}, ${user.display_name.split(' ')[0]}`
      : null;

  const renderSkipLink = (
    <a
      href="#main-content"
      className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-[var(--ap-radius-sm)] focus:bg-[var(--ap-action-primary)] focus:px-3 focus:py-2 focus:text-xs focus:font-bold focus:text-[var(--ap-text-inverse)]"
    >
      Skip to main content
    </a>
  );

  const renderMobileOverflowSheet = (
    <DetailSheet
      open={mobileMoreOpen}
      title={isMobileAppShell ? 'AgroPulse App Directory' : 'All AgroPulse Modules'}
      subtitle={
        isMobileAppShell
          ? 'All farmer & intelligence modules (admin strictly RBAC-gated)'
          : 'Single unified AgroPulse module registry'
      }
      onClose={() => setMobileMoreOpen(false)}
    >
      <div id="ap-mobile-more-sheet" className="space-y-2">
        {isAuthenticated ? (
          <Link
            to="/workspace"
            onClick={() => setMobileMoreOpen(false)}
            className="min-h-[44px] flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)] px-3 py-2.5 text-xs"
          >
            <div className="flex items-center gap-2.5 min-w-0 flex-1">
              <Bookmark size={17} className="shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="font-bold truncate">My Agricultural Workspace</div>
                <div className="text-[11px] opacity-80 truncate">
                  Saved Markets, Crops, Layouts & Activity
                </div>
              </div>
            </div>
            <Badge tone="verified">Personal</Badge>
          </Link>
        ) : null}

        {sheetModules.map((item) => {
          const active = isRouteMatch(pathname, item.route);
          const badge = statusBadgeForModule(item);
          return (
            <Link
              key={item.id}
              to={item.route}
              onClick={() => setMobileMoreOpen(false)}
              aria-current={active ? 'page' : undefined}
              className={`min-h-[44px] flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border px-3 py-2.5 text-xs ${
                active
                  ? 'border-[var(--ap-accent-teal)] bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]'
                  : 'border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] text-[var(--ap-text-primary)]'
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0 flex-1">
                <ModuleIcon icon={item.icon} size={17} className="shrink-0" />
                <div className="min-w-0 flex-1">
                  <div className="font-bold truncate">{item.label}</div>
                  <div className="text-[11px] text-[var(--ap-text-muted)] truncate">
                    {item.subLabel}
                  </div>
                </div>
              </div>
              <Badge tone={badge.tone} className="shrink-0">
                {badge.label}
              </Badge>
            </Link>
          );
        })}

        <div className="pt-2 border-t border-[var(--ap-border-subtle)] flex flex-wrap items-center justify-between gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              setMobileMoreOpen(false);
              toggleShellMode();
            }}
            iconLeft={isMobileAppShell ? <Monitor size={14} /> : <Smartphone size={14} />}
          >
            {isMobileAppShell ? 'Switch to Web Shell' : 'Switch to Mobile App Shell'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={toggleDarkMode}
            iconLeft={isDarkMode ? <Sun size={14} /> : <Moon size={14} />}
          >
            {isDarkMode ? 'Light Mode' : 'Dark Mode'}
          </Button>
        </div>

        <div className="flex items-center justify-between gap-2 pt-1">
          <Link
            to="/"
            onClick={() => setMobileMoreOpen(false)}
            className="min-h-[44px] inline-flex items-center text-xs font-semibold text-[var(--ap-accent-teal)]"
          >
            Back to Landing Overview
          </Link>
          {isAuthenticated && user ? (
            <Badge tone="verified">
              <UserCheck size={12} />
              <span>{user.role}</span>
            </Badge>
          ) : null}
        </div>
      </div>
    </DetailSheet>
  );

  const renderSearchDialog = searchOpen ? (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 p-4 pt-16"
      role="dialog"
      aria-modal="true"
      aria-label="Global module search"
      onClick={() => setSearchOpen(false)}
    >
      <div
        className="w-full max-w-lg rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] p-4 shadow-[var(--ap-shadow-elevated)] space-y-3"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[var(--ap-text-primary)]">Jump to Module</h2>
          <IconButton ariaLabel="Close search dialog" onClick={() => setSearchOpen(false)}>
            <X size={16} />
          </IconButton>
        </div>
        <FormField
          id="ap-global-module-search"
          name="global_module_search"
          label="Search modules or keywords"
          inputProps={{
            value: searchQuery,
            onChange: (e) => setSearchQuery(e.target.value),
            placeholder: 'Try forecast, explorer, soil, enam, weather, admin...',
            autoFocus: true,
          }}
        />
        <div className="max-h-72 overflow-y-auto space-y-1.5">
          {searchMatches.map((m) => {
            const badge = statusBadgeForModule(m);
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => {
                  setSearchOpen(false);
                  setSearchQuery('');
                  navigate(m.route);
                }}
                className="w-full min-h-[44px] flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-left hover:border-[var(--ap-accent-teal)] cursor-pointer"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <ModuleIcon
                    icon={m.icon}
                    size={16}
                    className="shrink-0 text-[var(--ap-accent-teal)]"
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[var(--ap-text-primary)] truncate">
                      {m.label}
                    </div>
                    <div className="text-[11px] text-[var(--ap-text-muted)] truncate">
                      {m.subLabel}
                    </div>
                  </div>
                </div>
                <Badge tone={badge.tone}>{badge.label}</Badge>
              </button>
            );
          })}
          {searchMatches.length === 0 ? (
            <p className="py-4 text-center text-xs text-[var(--ap-text-muted)]">
              No AgroPulse modules matched "{searchQuery}".
            </p>
          ) : null}
        </div>
      </div>
    </div>
  ) : null;

  if (isMobileAppShell) {
    return (
      <div className="min-h-screen w-full overflow-x-hidden bg-[var(--ap-bg-subtle)] text-[var(--ap-text-primary)] ap-font-sans md:py-5 md:px-4">
        {renderSkipLink}

        {/* Centered Mobile App-Style Shell Frame on desktop viewports, full bleed on mobile */}
        <div
          data-shell-mode="mobile_app"
          className="min-h-screen md:min-h-0 md:h-[min(844px,calc(100vh-2.5rem))] w-full md:max-w-[var(--ap-shell-max-mobile-app)] mx-auto bg-[var(--ap-bg-canvas)] md:rounded-[28px] md:border md:border-[var(--ap-border-strong)] md:shadow-[var(--ap-shadow-elevated)] flex flex-col md:overflow-y-auto md:overflow-x-hidden custom-scrollbar"
        >
          <header
            style={{ background: 'var(--ap-bg-hero-emerald)' }}
            className="sticky top-0 z-30 text-white px-3.5 py-3 shadow-sm"
          >
            <div className="flex items-center justify-between gap-2 min-w-0">
              <Link to="/dashboard" className="flex items-center gap-2 min-w-0">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--ap-radius-sm)] bg-white/15 border border-white/25 text-xs font-extrabold shrink-0">
                  AP
                </span>
                <div className="min-w-0">
                  <div className="ap-font-display text-sm font-bold leading-tight truncate">
                    AgroPulse Kisan App
                  </div>
                  <div className="text-[11px] text-emerald-100 truncate">
                    {user ? `${user.display_name} · ${user.role}` : resolvedTitle}
                  </div>
                </div>
              </Link>

              <div className="flex items-center gap-1 shrink-0">
                <IconButton
                  ariaLabel="Search modules and tools"
                  variant="subtle"
                  onClick={() => setSearchOpen(true)}
                  className="!bg-white/15 !text-white !border-white/25"
                >
                  <Search size={16} />
                </IconButton>
                <IconButton
                  ariaLabel="Switch to Web Shell"
                  variant="subtle"
                  onClick={toggleShellMode}
                  title="Switch to Web Shell"
                  className="!bg-white/15 !text-white !border-white/25"
                >
                  <Monitor size={16} />
                </IconButton>
                <IconButton
                  ariaLabel={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
                  variant="subtle"
                  onClick={toggleDarkMode}
                  className="!bg-white/15 !text-white !border-white/25"
                >
                  {isDarkMode ? <Sun size={16} /> : <Moon size={16} />}
                </IconButton>
                <IconButton
                  ariaLabel="Open app modules directory"
                  aria-expanded={mobileMoreOpen}
                  aria-controls="ap-mobile-more-sheet"
                  variant="subtle"
                  onClick={() => setMobileMoreOpen(true)}
                  className="!bg-white/15 !text-white !border-white/25"
                >
                  <LayoutGrid size={16} />
                </IconButton>
              </div>
            </div>

            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 min-w-0">
              <div className="min-w-0 flex-1">
                <h1 className="ap-font-display text-base font-bold text-white truncate">
                  {resolvedTitle}
                </h1>
                <p className="text-[11px] text-emerald-50/90 truncate">{resolvedSubtitle}</p>
              </div>
              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={() => {
                    void logout();
                  }}
                  aria-label="Sign out"
                  className="min-h-[36px] inline-flex items-center gap-1 rounded-full bg-white/15 border border-white/25 px-2.5 py-1 text-[11px] font-semibold text-white cursor-pointer"
                >
                  <LogOut size={12} />
                  <span>Sign Out</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => navigate('/login')}
                  className="min-h-[36px] inline-flex items-center gap-1 rounded-full bg-white text-emerald-900 px-3 py-1 text-[11px] font-bold cursor-pointer"
                >
                  <LogIn size={12} />
                  <span>Sign In</span>
                </button>
              )}
            </div>
          </header>

          {!hideRuntimeBar ? (
            <div className="px-3 pt-2.5">
              <RuntimeMetadataBar compact />
            </div>
          ) : null}

          <main
            id="main-content"
            tabIndex={-1}
            className="flex-1 min-w-0 w-full px-3 py-4 pb-24 md:pb-6 overflow-x-hidden space-y-3"
          >
            {headerActions ? (
              <div className="flex flex-wrap items-center gap-2 min-w-0">{headerActions}</div>
            ) : null}
            {children}
          </main>

          <nav
            aria-label="Mobile app-style primary navigation"
            className="fixed md:sticky bottom-0 inset-x-0 z-40 border-t border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-1.5 py-1.5 flex items-center justify-around gap-1 shadow-[var(--ap-shadow-nav)] shrink-0"
          >
            {appStyleTabs.map((tab) => {
              const active = isAppNavTabActive(pathname, tab);
              return (
                <Link
                  key={tab.key}
                  to={tab.route}
                  aria-current={active ? 'page' : undefined}
                  className={`min-h-[44px] min-w-[44px] flex-1 overflow-hidden flex flex-col items-center justify-center gap-0.5 rounded-[var(--ap-radius-sm)] px-1 py-1 text-[10px] font-semibold transition-colors ${
                    active
                      ? 'bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]'
                      : 'text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)]'
                  }`}
                >
                  <ModuleIcon icon={tab.icon} size={17} />
                  <span className="truncate max-w-full">{tab.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {renderMobileOverflowSheet}
        {renderSearchDialog}
      </div>
    );
  }

  return (
    <div
      data-shell-mode="web"
      className="min-h-screen w-full overflow-x-hidden bg-[var(--ap-bg-canvas)] text-[var(--ap-text-primary)] ap-font-sans flex"
    >
      {renderSkipLink}

      {/* Desktop Sidebar (xl+) + Tablet Compact Rail (md..lg) */}
      <aside
        aria-label="Primary module navigation"
        className="hidden md:flex md:w-[72px] xl:w-[var(--ap-sidebar-width)] shrink-0 flex-col border-r border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] sticky top-0 h-screen"
      >
        <div className="p-3 xl:px-5 xl:py-5 border-b border-[var(--ap-border-subtle)] flex items-center justify-center xl:justify-between gap-2">
          <Link
            to="/"
            className="flex items-center gap-3 min-w-0 text-[var(--ap-text-primary)] font-bold ap-font-display"
          >
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-[var(--ap-radius-md)] bg-[var(--ap-action-primary)] text-[var(--ap-text-inverse)] shadow-sm shrink-0">
              <Sprout size={20} />
            </span>
            <div className="hidden xl:block min-w-0">
              <div className="text-sm font-bold tracking-tight truncate">AgroPulse-AI</div>
              <div className="text-[11px] font-medium text-[var(--ap-text-muted)] truncate">
                Smart Farm OS
              </div>
            </div>
          </Link>
        </div>

        <nav
          aria-label="Desktop & Tablet Modules"
          className="flex-1 overflow-y-auto custom-scrollbar p-2.5 xl:p-3.5 space-y-1.5"
        >
          {visibleModules.map((item) => {
            const active = isRouteMatch(pathname, item.route);
            const badge = statusBadgeForModule(item);
            return (
              <Link
                key={item.id}
                to={item.route}
                aria-current={active ? 'page' : undefined}
                title={`${item.label} — ${item.subLabel}`}
                className={`group flex items-center justify-center xl:justify-between gap-2.5 rounded-[var(--ap-radius-sm)] min-h-[44px] px-2.5 xl:px-3.5 py-2 text-xs font-semibold transition-colors ${
                  active
                    ? 'bg-[var(--ap-nav-active-bg)] text-[var(--ap-nav-active-text)] border border-[var(--ap-nav-active-border)] shadow-xs'
                    : 'text-[var(--ap-text-secondary)] hover:bg-[var(--ap-bg-subtle)] hover:text-[var(--ap-text-primary)] border border-transparent'
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <ModuleIcon
                    icon={item.icon}
                    size={17}
                    className={`shrink-0 ${
                      active ? 'text-[var(--ap-nav-active-text)]' : 'text-[var(--ap-text-muted)] group-hover:text-[var(--ap-text-primary)]'
                    }`}
                  />
                  <span className="hidden xl:inline truncate">{item.label}</span>
                </div>
                <span className="hidden xl:inline shrink-0">
                  {badge.tone === 'planned' ? (
                    <span className="text-[9px] uppercase font-bold text-[var(--ap-accent-gold)]">
                      {badge.label}
                    </span>
                  ) : null}
                </span>
              </Link>
            );
          })}
        </nav>

        <div className="hidden xl:block p-3.5 m-3 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] space-y-1.5">
          <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[var(--ap-accent-teal)]">
            <ShieldCheck size={13} />
            <span>Provenance Policy</span>
          </div>
          <p className="text-[11px] leading-snug text-[var(--ap-text-secondary)]">
            Verified data stays strictly separated from simulated or planned modules.
          </p>
        </div>
      </aside>

      {/* Main Content Wrapper */}
      <div className="flex-1 min-w-0 w-full max-w-full overflow-x-hidden flex flex-col">
        <header className="sticky top-0 z-30 w-full max-w-full overflow-x-hidden border-b border-[var(--ap-border-subtle)] bg-[var(--ap-bg-elevated)] backdrop-blur-md">
          <div className="w-full max-w-[1440px] mx-auto px-3 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-2.5 sm:gap-3 min-w-0">
            <div className="w-full sm:w-auto min-w-[min(100%,16rem)] flex-1">
              {breadcrumbs && breadcrumbs.length > 0 ? (
                <nav
                  aria-label="Breadcrumb"
                  className="mb-1 flex flex-wrap items-center gap-1 text-[11px] text-[var(--ap-text-muted)]"
                >
                  {breadcrumbs.map((bc, idx) => (
                    <React.Fragment key={`${bc.label}-${idx}`}>
                      {idx > 0 ? <ChevronRight size={12} aria-hidden="true" /> : null}
                      {bc.to ? (
                        <Link
                          to={bc.to}
                          className="hover:text-[var(--ap-text-primary)] underline-offset-2 hover:underline"
                        >
                          {bc.label}
                        </Link>
                      ) : (
                        <span className="font-semibold text-[var(--ap-text-secondary)]">
                          {bc.label}
                        </span>
                      )}
                    </React.Fragment>
                  ))}
                </nav>
              ) : null}

              <div className="flex flex-wrap items-center gap-2 min-w-0">
                <h1 className="ap-font-display text-lg sm:text-xl font-bold text-[var(--ap-text-primary)] truncate">
                  {greetingText ?? resolvedTitle}
                </h1>
                {greetingText ? (
                  <span className="hidden sm:inline-flex items-center rounded-full bg-[var(--ap-accent-teal-soft)] px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-[var(--ap-accent-teal)]">
                    {resolvedTitle}
                  </span>
                ) : null}
              </div>
              <p className="text-xs text-[var(--ap-text-muted)] break-words sm:truncate">
                {resolvedSubtitle}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 w-full sm:w-auto sm:justify-end min-w-0 max-w-full">
              {headerActions}
              <Button
                variant="secondary"
                size="sm"
                iconLeft={<Search size={14} />}
                onClick={() => setSearchOpen(true)}
                aria-label="Search modules and tools"
                className="min-h-[44px] !rounded-full px-3.5"
              >
                <span className="hidden sm:inline">Search</span>
                <span className="sm:hidden">Find</span>
              </Button>
              <Button
                variant="secondary"
                size="sm"
                iconLeft={<Smartphone size={14} />}
                aria-pressed={isMobileAppShell}
                onClick={toggleShellMode}
                aria-label="Switch to Mobile App Shell"
                className="min-h-[44px] !rounded-full px-3.5"
              >
                <span className="hidden lg:inline">App View</span>
                <span className="lg:hidden">App</span>
              </Button>
              {isAuthenticated && user ? (
                <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                  <Button
                    variant="secondary"
                    size="sm"
                    iconLeft={<Bookmark size={14} />}
                    aria-label="My Workspace"
                    onClick={() => navigate('/workspace')}
                    className="min-h-[44px] !rounded-full px-3.5"
                  >
                    <span>Workspace</span>
                  </Button>
                  <Badge tone="verified">
                    <UserCheck size={12} />
                    <span className="hidden sm:inline">{user.role}</span>
                  </Badge>
                  <Button
                    variant="subtle"
                    size="sm"
                    iconLeft={<LogOut size={14} />}
                    aria-label="Sign out"
                    onClick={() => {
                      void logout();
                    }}
                    className="min-h-[44px] !rounded-full px-3"
                  >
                    <span className="hidden sm:inline">Sign Out</span>
                  </Button>
                </div>
              ) : (
                <Button
                  variant="primary"
                  size="sm"
                  iconLeft={<LogIn size={14} />}
                  onClick={() => navigate('/login')}
                  className="min-h-[44px] !rounded-full px-4"
                >
                  <span>Sign In</span>
                </Button>
              )}
              <IconButton
                ariaLabel={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
                onClick={toggleDarkMode}
                className="!rounded-full"
              >
                {isDarkMode ? <Sun size={17} /> : <Moon size={17} />}
              </IconButton>
            </div>
          </div>

          {shouldRenderRuntimeBar ? (
            <div className="max-w-[1440px] mx-auto px-3 sm:px-6 pb-2.5">
              <RuntimeMetadataBar compact />
            </div>
          ) : null}
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 min-w-0 w-full max-w-[1440px] mx-auto px-3 sm:px-6 py-4 sm:py-6 pb-24 md:pb-8 overflow-x-hidden"
        >
          {children}
        </main>
      </div>

      {/* Configurable Mobile Sticky Bottom Navigation (320px - 767px) */}
      <nav
        aria-label="Mobile primary navigation"
        className="md:hidden fixed bottom-0 inset-x-0 z-40 border-t border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-1.5 py-1.5 flex items-center justify-around gap-1 shadow-[var(--ap-shadow-nav)]"
      >
        {primaryMobile.map((item) => {
          const active = isRouteMatch(pathname, item.route);
          return (
            <Link
              key={item.id}
              to={item.route}
              aria-current={active ? 'page' : undefined}
              className={`min-h-[44px] min-w-[44px] flex-1 overflow-hidden flex flex-col items-center justify-center gap-0.5 rounded-[var(--ap-radius-sm)] px-1 py-1 text-[10px] font-semibold transition-colors ${
                active
                  ? 'bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]'
                  : 'text-[var(--ap-text-secondary)]'
              }`}
            >
              <ModuleIcon icon={item.icon} size={16} />
              <span className="truncate max-w-full">{item.shortLabel}</span>
            </Link>
          );
        })}

        <button
          type="button"
          onClick={() => setMobileMoreOpen(true)}
          aria-expanded={mobileMoreOpen}
          aria-controls="ap-mobile-more-sheet"
          aria-label="More AgroPulse modules"
          className={`min-h-[44px] min-w-[44px] flex-1 overflow-hidden flex flex-col items-center justify-center gap-0.5 rounded-[var(--ap-radius-sm)] px-1 py-1 text-[10px] font-semibold cursor-pointer ${
            isOverflowActive
              ? 'bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]'
              : 'text-[var(--ap-text-secondary)]'
          }`}
        >
          <Menu size={16} />
          <span>More</span>
        </button>
      </nav>

      {renderMobileOverflowSheet}
      {renderSearchDialog}
    </div>
  );
};
