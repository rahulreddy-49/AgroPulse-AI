import React, { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import { AppShell } from './components/layout/AppShell';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import LandingPage from './pages/LandingPage';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const GlobalExplorerPage = lazy(() => import('./pages/GlobalExplorerPage'));
const StatisticalForecastPage = lazy(() => import('./pages/StatisticalForecastPage'));
const DataLabAdminShellPage = lazy(() => import('./pages/DataLabAdminShellPage'));
const PlannedModulePage = lazy(() => import('./pages/PlannedModulePage'));
const LoginPage = lazy(() => import('./pages/LoginPage'));
const RegisterPage = lazy(() => import('./pages/RegisterPage'));
const AccessDeniedPage = lazy(() => import('./pages/AccessDeniedPage'));
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'));

const RouteFallback: React.FC<{ label?: string }> = ({ label = 'Loading AgroPulse module...' }) => (
  <div className="min-h-screen bg-[var(--ap-bg-canvas)] text-[var(--ap-text-primary)] flex items-center justify-center text-sm font-semibold">
    {label}
  </div>
);

const AppRoutes: React.FC = () => {
  const { isDarkMode, toggleDarkMode } = useTheme();

  return (
    <div
      className={`min-h-screen font-sans selection:bg-emerald-500 selection:text-white ${
        isDarkMode ? 'dark bg-slate-950' : 'bg-slate-50'
      }`}
    >
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route
            path="/"
            element={<LandingPage isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />}
          />
          <Route
            path="/dashboard"
            element={<Dashboard isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />}
          />
          <Route
            path="/workspace"
            element={<Dashboard isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />}
          />
          <Route
            path="/explorer"
            element={
              <AppShell
                title="Global Explorer"
                subtitle="Explore agricultural intelligence across regions, markets and data sources worldwide."
                breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Global Explorer' }]}
              >
                <GlobalExplorerPage
                  embedded
                  isDarkMode={isDarkMode}
                  toggleDarkMode={toggleDarkMode}
                />
              </AppShell>
            }
          />
          <Route
            path="/forecasts"
            element={
              <AppShell
                title="Statistical Forecasts"
                subtitle="Causal past-only walk-forward forecasting (h=1, 3, 7) strictly separated by market, crop, variety & grade."
                breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Statistical Forecasts' }]}
              >
                <StatisticalForecastPage
                  embedded
                  isDarkMode={isDarkMode}
                  toggleDarkMode={toggleDarkMode}
                />
              </AppShell>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute requiredPermission="ADMIN_ML_UPLOAD">
                <DataLabAdminShellPage />
              </ProtectedRoute>
            }
          />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/access-denied" element={<AccessDeniedPage />} />

          {/* Planned Phase 2C Module Routes in Unified AppShell */}
          <Route
            path="/markets"
            element={
              <PlannedModulePage
                moduleName="Market Intelligence"
                figmaPage="02 — Market Intelligence"
                milestone="P1.1"
                description="Spot, historical & stage-segregated international market intelligence"
                legacyDashboardLink={{
                  label: 'Open Market Trend Curves (Dashboard)',
                  to: '/dashboard?tab=market',
                }}
                prerequisites={[
                  'P0.1 establishes the shared AppShell and navigation architecture first.',
                  'P1.1 migrates MarketCharts and BenchmarkReferenceCards into this dedicated standalone route with persisted watched mandis.',
                ]}
              />
            }
          />
          <Route
            path="/markets/compare"
            element={
              <PlannedModulePage
                moduleName="Market Comparison"
                figmaPage="03 — Market Comparison"
                milestone="P1.2"
                description="Verified cross-mandi spread & freight-adjusted net-margin comparison"
                legacyDashboardLink={{
                  label: 'Inspect Verified Forecasts (/forecasts)',
                  to: '/forecasts',
                }}
                prerequisites={[
                  'Current ArbitragePanel uses simulated 8-hub quotes; P1.2 replaces it with verified SQLite cross-mandi price comparison.',
                  'Only verified-coordinate mandis (currently 133 of 2,361) may be plotted or priced for distance transport.',
                ]}
              />
            }
          />
          <Route
            path="/marketplace"
            element={
              <PlannedModulePage
                moduleName="Digital Marketplace (e-NAM Prep)"
                figmaPage="04 — Digital Marketplace"
                milestone="P3.2"
                description="Pre-mandi dispatch prep, floor calculator, and commission estimator (non-financial)"
                prerequisites={[
                  'Requires authenticated lot persistence tables in P0.2 before storing farmer/FPO lot drafts.',
                  'Financial bidding and escrow clearing (AUTH_FINANCIAL_OP) remain deferred pending official partner authorization.',
                ]}
              />
            }
          />
          <Route
            path="/weather"
            element={
              <PlannedModulePage
                moduleName="Weather & Climate Intelligence"
                figmaPage="05 — Weather & Climate Intelligence"
                milestone="P2.1"
                description="7-day live forecasts, spray/harvest suitability & gridded NASA POWER agroclimatology"
                legacyDashboardLink={{
                  label: 'Open Climate & Weather Panels (Dashboard)',
                  to: '/dashboard?tab=weather',
                }}
                prerequisites={[
                  'NASA POWER daily history currently anchors 7 verified markets and is strictly tagged gridded/non-station.',
                  'P2.1 migrates WeatherPanel + WeatherGraphs and adds deterministic Spray/Irrigation/Harvest suitability rules.',
                ]}
              />
            }
          />
          <Route
            path="/farm-economics"
            element={
              <PlannedModulePage
                moduleName="Farm Economics & Budgeting"
                figmaPage="06 — Farm Economics"
                milestone="P2.2"
                description="9-category Cost-of-Cultivation planner, Break-Even analysis & Sensitivity Matrix"
                prerequisites={[
                  'Legacy ProfitSimulator uses 3 simplified sliders without recorded vs estimated cost separation.',
                  'P2.2 introduces authenticated farm_budgets persistence (P0.2) and links directly to p10-p90 statistical forecasts.',
                ]}
              />
            }
          />
          <Route
            path="/crop-soil"
            element={
              <PlannedModulePage
                moduleName="Crop & Soil Intelligence"
                figmaPage="07 — Crop & Soil Intelligence"
                milestone="P2.3"
                description="Soil Health Card N/P/K/pH dosage calculator, IPM library & leaf screening triage"
                legacyDashboardLink={{
                  label: 'Open Heuristic Leaf Screening (Dashboard)',
                  to: '/dashboard?tab=ai-health',
                }}
                prerequisites={[
                  'Current leaf scanner is explicitly heuristic (byte-hash placeholder) and not validated computer vision.',
                  'P2.3 implements the Soil Health Card fertilizer bag math engine and curated IPM safety library.',
                ]}
              />
            }
          />
          <Route
            path="/services"
            element={
              <PlannedModulePage
                moduleName="Rural Services & Kisan Suvidha"
                figmaPage="08 — Rural Services & Kisan Suvidha"
                milestone="P3.3"
                description="Kisan Call Center helpline, PMFBY calculator, schemes & verified facility directories"
                prerequisites={[
                  'Static offline KCC helpline reference (1800-180-1551) and PMFBY calculator ship cleanly with P3.3.',
                  'Input dealers, WDRA cold storages, soil labs & veterinary directories require official dataset licensing audits.',
                ]}
              />
            }
          />
          <Route
            path="/assistant"
            element={
              <PlannedModulePage
                moduleName="AI Agricultural Assistant"
                figmaPage="09 — AI Agricultural Assistant"
                milestone="P3.1"
                description="4-part epistemic grounding, consent context toggles, citations & fallback transparency"
                legacyDashboardLink={{
                  label: 'Open Live AI Strategy Tutor (Dashboard)',
                  to: '/dashboard?tab=tutor',
                }}
                prerequisites={[
                  'P3.1 upgrades AITutor into structured 4-part cards (Data / Calculated / AI Explains / Unknown Gaps) with consent permissions.',
                  'Multilingual STT/TTS voice remains contingent on external Bhashini/speech API verification.',
                ]}
              />
            }
          />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </div>
  );
};

function App() {
  return (
    <ThemeProvider>
      <Router>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </Router>
    </ThemeProvider>
  );
}

export default App;
