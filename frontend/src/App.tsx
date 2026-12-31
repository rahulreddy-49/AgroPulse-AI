import React, { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import { AppShell } from './components/layout/AppShell';
import { AuthProvider } from './context/AuthContext';
import { ShellProvider } from './context/ShellContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import LandingPage from './pages/LandingPage';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const GlobalExplorerPage = lazy(() => import('./pages/GlobalExplorerPage'));
const StatisticalForecastPage = lazy(() => import('./pages/StatisticalForecastPage'));
const DataLabAdminShellPage = lazy(() => import('./pages/DataLabAdminShellPage'));
const MarketComparisonPage = lazy(() => import('./pages/MarketComparisonPage'));
const MarketIntelligencePage = lazy(() => import('./pages/MarketIntelligencePage'));
const WeatherIntelligencePage = lazy(() => import('./pages/WeatherIntelligencePage'));
const CropSoilIntelligencePage = lazy(() => import('./pages/CropSoilIntelligencePage'));
const RuralServicesPage = lazy(() => import('./pages/RuralServicesPage'));
const FarmEconomicsPage = lazy(() => import('./pages/FarmEconomicsPage'));
const WorkspacePage = lazy(() => import('./pages/WorkspacePage'));
const MarketplacePrepPage = lazy(() => import('./pages/MarketplacePrepPage'));
const GroundedAssistantPage = lazy(() => import('./pages/GroundedAssistantPage'));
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
            element={
              <ProtectedRoute>
                <WorkspacePage />
              </ProtectedRoute>
            }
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

          {/* Dedicated Standalone Stage 2.3 Market Intelligence Route */}
          <Route path="/markets" element={<MarketIntelligencePage />} />
          <Route
            path="/markets/compare"
            element={<MarketComparisonPage />}
          />
          <Route
            path="/marketplace"
            element={
              <ProtectedRoute requiredPermission="MARKET_PREP_WORKFLOW">
                <MarketplacePrepPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/weather"
            element={<WeatherIntelligencePage initialTab="overview" />}
          />
          <Route
            path="/climate-history"
            element={<WeatherIntelligencePage initialTab="historical" />}
          />
          <Route
            path="/farm-economics"
            element={<FarmEconomicsPage />}
          />
          <Route
            path="/crop-soil"
            element={<CropSoilIntelligencePage />}
          />
          <Route
            path="/services"
            element={<RuralServicesPage />}
          />
          <Route
            path="/assistant"
            element={<GroundedAssistantPage />}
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
      <ShellProvider>
        <Router>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </Router>
      </ShellProvider>
    </ThemeProvider>
  );
}

export default App;
