import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  BarChart3,
  Bot,
  CloudRain,
  Globe2,
  LogIn,
  MapPin,
  Moon,
  Play,
  ShieldCheck,
  Sprout,
  Sun,
  TrendingUp,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { CROP_CATEGORY_META } from '../assets/agri/cropVisuals';
import { AgriVisualAsset, Badge } from '../components/ui';

interface LandingPageProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const CROP_SHOWCASE_KEYS = ['grain', 'spice', 'produce', 'fiber'] as const;

const LandingPage: React.FC<LandingPageProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [userLocation, setUserLocation] = useState('Hyderabad, India');
  const [heroImgFailed, setHeroImgFailed] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    fetch('https://ipapi.co/json/')
      .then((res) => (res.ok ? res.json() : Promise.reject()))
      .then((data) => {
        if (data?.city && data?.country_name) {
          setUserLocation(`${data.city}, ${data.country_name}`);
        }
      })
      .catch(() => {
        // Retain default location when external geolocation is unavailable
      });
  }, []);

  const featureCards = [
    {
      icon: TrendingUp,
      title: 'Live Market Benchmarks (₹)',
      desc: 'Calibrated INR/quintal spot trends, multi-mandi spread analysis, and isolated international benchmarks.',
      to: '/dashboard',
      cta: 'Open Market Dashboard',
      tone: 'verified' as const,
      badge: 'Verified AGMARKNET',
    },
    {
      icon: BarChart3,
      title: 'Statistical Forecasts',
      desc: 'Causal walk-forward price baselines (h=1, 3, 7) with honest interval bands separated by variety and grade.',
      to: '/forecasts',
      cta: 'Open Forecasts',
      tone: 'forecast' as const,
      badge: 'Walk-Forward Series',
    },
    {
      icon: CloudRain,
      title: 'Climate, Soil & Crop Health',
      desc: 'Live Open-Meteo & NASA POWER weather telemetry, true-color satellite mapping & heuristic leaf screening.',
      to: '/weather',
      cta: 'Open Weather & Soil',
      tone: 'info' as const,
      badge: 'Open-Meteo + NASA',
    },
  ];

  return (
    <div
      className={`min-h-screen w-full overflow-x-hidden bg-[var(--ap-bg-canvas)] text-[var(--ap-text-primary)] ap-font-sans transition-colors duration-300 ${
        isDarkMode ? 'dark' : ''
      }`}
    >
      {/* Top Botanical Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--ap-border-subtle)] bg-[var(--ap-bg-elevated)] backdrop-blur-md">
        <div className="max-w-[1440px] mx-auto px-3 sm:px-6 h-16 flex items-center justify-between gap-3 min-w-0">
          <Link to="/" className="flex items-center gap-2.5 min-w-0 flex-1">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-[var(--ap-radius-md)] bg-[var(--ap-action-primary)] text-[var(--ap-text-inverse)] shadow-sm shrink-0">
              <Sprout size={20} />
            </span>
            <div className="min-w-0">
              <div className="ap-font-display text-sm sm:text-base font-bold tracking-tight text-[var(--ap-text-primary)] truncate">
                AgroPulse-AI
              </div>
              <div className="text-[10px] font-medium text-[var(--ap-text-muted)] truncate">
                Smart Agriculture Decision OS
              </div>
            </div>
          </Link>

          <nav
            aria-label="Landing quick navigation"
            className="hidden md:flex items-center gap-1.5 text-xs font-semibold text-[var(--ap-text-secondary)]"
          >
            <Link
              to="/dashboard"
              className="min-h-[40px] inline-flex items-center rounded-full px-3.5 hover:bg-[var(--ap-bg-subtle)] hover:text-[var(--ap-text-primary)]"
            >
              Dashboard
            </Link>
            <Link
              to="/forecasts"
              className="min-h-[40px] inline-flex items-center rounded-full px-3.5 hover:bg-[var(--ap-bg-subtle)] hover:text-[var(--ap-text-primary)]"
            >
              FORECASTS
            </Link>
            <Link
              to="/explorer"
              className="min-h-[40px] inline-flex items-center rounded-full px-3.5 hover:bg-[var(--ap-bg-subtle)] hover:text-[var(--ap-text-primary)]"
            >
              Explorer
            </Link>
            <Link
              to="/assistant"
              className="min-h-[40px] inline-flex items-center rounded-full px-3.5 hover:bg-[var(--ap-bg-subtle)] hover:text-[var(--ap-text-primary)]"
            >
              AI Assistant
            </Link>
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <Link
              to="/login"
              className="min-h-[44px] inline-flex items-center gap-1.5 rounded-full border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3.5 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)]"
            >
              <LogIn size={14} />
              <span className="hidden sm:inline">Sign In</span>
            </Link>
            <button
              type="button"
              onClick={toggleDarkMode}
              aria-label="Toggle theme"
              className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-full border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)] cursor-pointer"
            >
              {isDarkMode ? <Sun size={18} className="text-amber-400" /> : <Moon size={18} />}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-[1440px] mx-auto px-3 sm:px-6 py-8 sm:py-12 space-y-10 sm:space-y-14 min-w-0">
        {/* Two-Column Editorial Botanical Hero */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 items-center min-w-0">
          <div className="lg:col-span-6 space-y-5 min-w-0">
            <div className="inline-flex max-w-full flex-wrap items-center gap-2 rounded-full border border-[var(--ap-status-success-border)] bg-[var(--ap-accent-teal-soft)] px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-wider text-[var(--ap-accent-teal)]">
              <ShieldCheck size={14} className="shrink-0" />
              <span className="min-w-0 break-words">Evidence-Grounded Agricultural Intelligence</span>
            </div>

            <div className="space-y-3 min-w-0">
              <h1 className="ap-font-display text-[clamp(2rem,9.5vw,6rem)] lg:text-6xl font-extrabold tracking-tight leading-[1.04] break-words text-[var(--ap-text-primary)]">
                AgroPulse<span className="text-[var(--ap-action-primary)]">-AI</span>
              </h1>
              <p className="text-sm sm:text-base md:text-lg text-[var(--ap-text-secondary)] leading-relaxed max-w-xl break-words">
                Botanical market &amp; climate intelligence built on real AGMARKNET mandi records,
                causal multi-horizon price forecasts, Open-Meteo &amp; NASA POWER weather
                telemetry, and grounded decision workflows.
              </p>
            </div>

            {/* Primary & Secondary Action Strip */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 max-w-xl">
              <button
                type="button"
                onClick={() => navigate('/dashboard')}
                className="min-h-[48px] px-5 py-3 rounded-[var(--ap-radius-md)] bg-[var(--ap-action-primary)] hover:bg-[var(--ap-action-primary-hover)] text-[var(--ap-text-inverse)] font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
              >
                <span>ENTER DASHBOARD</span>
                <ArrowRight size={17} className="shrink-0" />
              </button>

              <Link
                to="/forecasts"
                className="min-h-[48px] px-5 py-3 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] hover:bg-[var(--ap-bg-subtle)] text-[var(--ap-text-primary)] font-bold text-sm flex items-center justify-center gap-2 shadow-[var(--ap-shadow-card)] transition-colors"
              >
                <BarChart3 size={17} className="text-[var(--ap-accent-gold)] shrink-0" />
                <span>FORECASTS</span>
              </Link>

              <button
                type="button"
                onClick={() => navigate('/explorer')}
                className="min-h-[44px] px-4 py-2.5 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] hover:bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] font-semibold text-xs sm:text-sm flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <Globe2 size={16} className="text-[var(--ap-accent-blue)] shrink-0" />
                <span>GLOBAL EXPLORER</span>
              </button>

              <button
                type="button"
                onClick={() => navigate('/dashboard?mode=demo')}
                className="min-h-[44px] px-4 py-2.5 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] hover:bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] font-semibold text-xs sm:text-sm flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <Play size={16} className="text-[var(--ap-action-primary)] shrink-0" />
                <span>LIVE DEMO</span>
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--ap-text-muted)] pt-1">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-3 py-1">
                <MapPin size={13} className="text-[var(--ap-action-primary)] shrink-0" />
                <span>Detected Node: {userLocation}</span>
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-3 py-1">
                <Bot size={13} className="text-[var(--ap-accent-violet)] shrink-0" />
                <span>Simulated modules separated strictly from live data</span>
              </span>
            </div>
          </div>

          {/* Right Column: Editorial Terraced Field Panorama Card (Refs 01 & 06) */}
          <div className="lg:col-span-6 min-w-0">
            <div className="overflow-hidden rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] shadow-[var(--ap-shadow-elevated)]">
              <div className="relative aspect-[16/10] w-full overflow-hidden bg-[var(--ap-bg-subtle)]">
                {!heroImgFailed ? (
                  <img
                    src="/assets/agri/hero-farm-aerial.webp"
                    alt="Aerial golden morning view over emerald green terraced agricultural fields"
                    onError={() => setHeroImgFailed(true)}
                    className="h-full w-full object-cover object-center block"
                  />
                ) : (
                  <AgriVisualAsset variant="scene" scene="farm-panorama" className="!h-full !rounded-none !border-0" />
                )}
                <div
                  aria-hidden="true"
                  className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/15 to-transparent"
                />
                <div className="absolute inset-x-4 bottom-4 flex flex-wrap items-end justify-between gap-2 text-white">
                  <div className="min-w-0">
                    <span className="inline-block rounded-full bg-white/20 backdrop-blur-sm px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-100">
                      Indian Agricultural Telemetry
                    </span>
                    <p className="ap-font-display text-base sm:text-lg font-bold leading-snug mt-1">
                      Unified Field, Mandi &amp; Forecast Workspace
                    </p>
                  </div>
                  <Link
                    to="/assistant"
                    className="min-h-[38px] inline-flex items-center gap-1.5 rounded-full bg-white/95 text-emerald-950 px-3.5 py-1.5 text-xs font-bold shadow-sm hover:bg-white"
                  >
                    <Bot size={14} />
                    <span>Ask Assistant</span>
                  </Link>
                </div>
              </div>

              {/* Grounded Platform Capability Strip (Zero Fabricated Numbers) */}
              <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)]">
                <div className="p-3.5 sm:p-4">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                    Mandi Pricing
                  </p>
                  <p className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] mt-0.5">
                    AGMARKNET (₹/quintal)
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                    Strict unit &amp; variety separation
                  </p>
                </div>
                <div className="p-3.5 sm:p-4">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                    Weather &amp; Soil
                  </p>
                  <p className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] mt-0.5">
                    Open-Meteo + NASA
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                    7-day windows &amp; historical anchors
                  </p>
                </div>
                <div className="p-3.5 sm:p-4">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                    Advisory Ethics
                  </p>
                  <p className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] mt-0.5">
                    Source-Grounded AI
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                    Unavailable telemetry never faked
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Commodity Domain Visual Strip (Original Editorial Photography Cards) */}
        <section aria-labelledby="crop-domains-heading" className="space-y-4 min-w-0">
          <div className="flex flex-wrap items-end justify-between gap-2 min-w-0">
            <div>
              <h2
                id="crop-domains-heading"
                className="ap-font-display text-lg sm:text-xl font-bold text-[var(--ap-text-primary)]"
              >
                Commodity Coverage Domains
              </h2>
              <p className="text-xs sm:text-sm text-[var(--ap-text-muted)]">
                Illustrative agricultural categories supported across AgroPulse market &amp; advisory tools.
              </p>
            </div>
            <Badge tone="neutral">Illustrative Category Artwork</Badge>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 min-w-0">
            {CROP_SHOWCASE_KEYS.map((key) => {
              const meta = CROP_CATEGORY_META[key];
              return (
                <Link
                  key={meta.id}
                  to="/markets"
                  className="group overflow-hidden rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] shadow-[var(--ap-shadow-card)] hover:border-[var(--ap-border-strong)] transition-all flex flex-col min-w-0"
                >
                  <div className="aspect-[4/3] w-full overflow-hidden bg-[var(--ap-bg-subtle)]">
                    <AgriVisualAsset
                      variant="crop"
                      category={meta.id}
                      photo
                      className="!h-full !w-full !rounded-none !border-0 group-hover:scale-[1.03] transition-transform duration-300"
                    />
                  </div>
                  <div className="p-4 space-y-1 flex-1">
                    <h3 className="text-sm font-bold text-[var(--ap-text-primary)] group-hover:text-[var(--ap-action-primary)] transition-colors">
                      {meta.label}
                    </h3>
                    <p className="text-xs text-[var(--ap-text-muted)] break-words">
                      {meta.examples}
                    </p>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>

        {/* Core Platform Capabilities Grid */}
        <section aria-labelledby="platform-pillars-heading" className="space-y-4 min-w-0">
          <h2
            id="platform-pillars-heading"
            className="ap-font-display text-lg sm:text-xl font-bold text-[var(--ap-text-primary)]"
          >
            Core Decision Workspaces
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 sm:gap-5 min-w-0">
            {featureCards.map((item) => (
              <Link
                key={item.title}
                to={item.to}
                className="rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-5 sm:p-6 shadow-[var(--ap-shadow-card)] hover:border-[var(--ap-action-primary)] transition-all flex flex-col justify-between gap-4 min-w-0 group"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex h-11 w-11 items-center justify-center rounded-[var(--ap-radius-md)] bg-[var(--ap-accent-teal-soft)] text-[var(--ap-action-primary)]">
                      <item.icon size={20} />
                    </span>
                    <Badge tone={item.tone}>{item.badge}</Badge>
                  </div>
                  <h3 className="ap-font-display text-base sm:text-lg font-bold text-[var(--ap-text-primary)] break-words">
                    {item.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-[var(--ap-text-secondary)] leading-relaxed break-words">
                    {item.desc}
                  </p>
                </div>
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[var(--ap-action-primary)]">
                  <span>{item.cta}</span>
                  <ArrowRight size={14} className="group-hover:translate-x-0.5 transition-transform shrink-0" />
                </span>
              </Link>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
};

export default LandingPage;
