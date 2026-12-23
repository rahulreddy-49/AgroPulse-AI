import React, { useState, useEffect, lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import LandingPage from './pages/LandingPage';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const GlobalExplorerPage = lazy(() => import('./pages/GlobalExplorerPage'));
const StatisticalForecastPage = lazy(() => import('./pages/StatisticalForecastPage'));

function App() {
  const [isDarkMode, setIsDarkMode] = useState(true);

  useEffect(() => {
    if (isDarkMode) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [isDarkMode]);

  const toggleDarkMode = () => {
    setIsDarkMode((prev) => !prev);
  };

  return (
    <Router>
      <div className={`min-h-screen font-sans selection:bg-emerald-500 selection:text-white ${isDarkMode ? 'dark bg-slate-950' : 'bg-slate-50'}`}>
        <Routes>
          <Route path="/" element={<LandingPage isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />} />
          <Route
            path="/dashboard"
            element={
              <Suspense fallback={<div className="min-h-screen bg-slate-950 flex items-center justify-center text-sm font-semibold text-emerald-400">Loading AgroPulse Dashboard...</div>}>
                <Dashboard isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />
              </Suspense>
            }
          />
          <Route
            path="/explorer"
            element={
              <Suspense
                fallback={
                  <div className="min-h-screen bg-[#FAF9F6] dark:bg-slate-950 flex items-center justify-center text-sm font-semibold text-slate-700 dark:text-slate-200">
                    Loading Global Agricultural Explorer...
                  </div>
                }
              >
                <GlobalExplorerPage isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />
              </Suspense>
            }
          />
          <Route
            path="/forecasts"
            element={
              <Suspense
                fallback={
                  <div className="min-h-screen bg-[#FAF9F6] dark:bg-slate-950 flex items-center justify-center text-sm font-semibold text-slate-700 dark:text-slate-200">
                    Loading Statistical Forecasting Dashboard...
                  </div>
                }
              >
                <StatisticalForecastPage isDarkMode={isDarkMode} toggleDarkMode={toggleDarkMode} />
              </Suspense>
            }
          />
        </Routes>
      </div>
    </Router>
  );
}

export default App;
