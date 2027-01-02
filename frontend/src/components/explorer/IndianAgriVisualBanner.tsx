import React from 'react';
import { MapPin, ShieldCheck, Sprout, Wheat } from 'lucide-react';
import { RadialProgressRing } from '../ui';

interface IndianAgriVisualBannerProps {
  indiaVerifiedCount?: number | null;
  indiaTotalCount?: number | null;
  indiaCoveragePct?: number | null;
  totalVerifiedCount?: number | null;
  totalMarketsCount?: number | null;
  totalCoveragePct?: number | null;
  latestObservedDate?: string | null;
}

/**
 * Original Indian agricultural landscape & verified mandi context strip.
 * Keeps market-pin provenance separate from live AGMARKNET price availability.
 */
export const IndianAgriVisualBanner: React.FC<IndianAgriVisualBannerProps> = ({
  indiaVerifiedCount,
  indiaTotalCount,
  indiaCoveragePct,
  totalVerifiedCount,
  totalMarketsCount,
  totalCoveragePct,
  latestObservedDate,
}) => {
  const hasCounts = indiaVerifiedCount != null && indiaTotalCount != null;

  return (
    <section
      aria-label="Farmer-Focused Indian Mandi Verification Context"
      className="rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 sm:p-5 shadow-[var(--ap-shadow-card)]"
    >
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
        <div className="flex items-start gap-3.5 min-w-0 flex-1">
          {/* Original vector Indian farm-plot + verified mandi pin emblem */}
          <svg
            width="68"
            height="68"
            viewBox="0 0 68 68"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            role="img"
            aria-label="Indian crop field plots with verified agricultural market facility pin"
            className="shrink-0 rounded-xl border border-emerald-200 dark:border-emerald-800/70 bg-emerald-50 dark:bg-slate-800"
          >
            <rect width="68" height="68" rx="11" fill="url(#fieldBg)" />
            <path d="M0 44 C18 37, 40 39, 68 33 L68 68 L0 68 Z" fill="#10B981" fillOpacity="0.22" />
            <path d="M0 53 C22 47, 44 50, 68 45 L68 68 L0 68 Z" fill="#059669" fillOpacity="0.28" />
            <circle cx="52" cy="17" r="7" fill="#F59E0B" fillOpacity="0.85" />
            <path d="M28 16C21.37 16 16 21.37 16 28C16 37.2 28 49 28 49C28 49 40 37.2 40 28C40 21.37 34.63 16 28 16Z" fill="#059669" stroke="#FFFFFF" strokeWidth="2" />
            <circle cx="28" cy="28" r="4.5" fill="#FEF3C7" />
            <defs>
              <linearGradient id="fieldBg" x1="0" y1="0" x2="68" y2="68" gradientUnits="userSpaceOnUse">
                <stop stopColor="#ECFDF5" />
                <stop offset="1" stopColor="#FEF3C7" />
              </linearGradient>
            </defs>
          </svg>

          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold text-emerald-800 dark:text-emerald-300">
              <Sprout size={13} className="shrink-0" />
              <span>Verified Mandi Coverage &amp; Farmer Market Access</span>
              <span className="px-2 py-0.5 rounded-full bg-[var(--ap-nav-active-bg)] text-[var(--ap-nav-active-text)] border border-[var(--ap-nav-active-border)] text-[10px]">
                ISRO Bhuvan 2026-12 · Strict 1:1 Facility Points
              </span>
            </div>
            <p className="text-xs text-[var(--ap-text-secondary)] leading-relaxed">
              Only verified APMC/mandi facility pins inside validated LGD districts render on the map. Verified market location improves geographic lookup accuracy and straight-line distance checks, while live or historical mandi prices depend independently on official AGMARKNET crop arrivals{latestObservedDate ? ` (latest verified arrival: ${latestObservedDate})` : ''}.
            </p>
          </div>
        </div>

        {/* Reference 05 Live Semicircular Coordinate Coverage Gauges + Exact Ratios */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 shrink-0">
          <div className="px-3.5 py-2.5 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] flex items-center gap-3">
            <RadialProgressRing
              value={indiaCoveragePct ?? null}
              max={100}
              variant="semicircle"
              color="teal"
              size={84}
              label="India Pin %"
            />
            <div className="min-w-0">
              <div className="text-[10px] font-bold uppercase tracking-wide text-[var(--ap-accent-teal)] flex items-center gap-1">
                <MapPin size={11} /> India Mandi Coverage
              </div>
              <div className="ap-font-mono text-sm sm:text-base font-extrabold text-[var(--ap-text-primary)]">
                {hasCounts ? `${indiaVerifiedCount.toLocaleString()} / ${indiaTotalCount.toLocaleString()}` : 'Unavailable'}
              </div>
              <div className="text-[10px] font-semibold text-[var(--ap-text-muted)]">
                {indiaCoveragePct != null ? `${indiaCoveragePct}% India verified points` : 'Pending ratio'}
              </div>
            </div>
          </div>

          <div className="px-3.5 py-2.5 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] flex items-center gap-3">
            <RadialProgressRing
              value={totalCoveragePct ?? null}
              max={100}
              variant="semicircle"
              color="blue"
              size={84}
              label="Global Pin %"
            />
            <div className="min-w-0">
              <div className="text-[10px] font-bold uppercase tracking-wide text-[var(--ap-accent-blue)] flex items-center gap-1">
                <ShieldCheck size={11} /> Platform Total
              </div>
              <div className="ap-font-mono text-sm sm:text-base font-extrabold text-[var(--ap-text-primary)]">
                {totalVerifiedCount != null && totalMarketsCount != null
                  ? `${totalVerifiedCount.toLocaleString()} / ${totalMarketsCount.toLocaleString()}`
                  : 'Unavailable'}
              </div>
              <div className="text-[10px] font-semibold text-[var(--ap-text-muted)] flex items-center gap-1">
                <Wheat size={10} /> {totalCoveragePct != null ? `${totalCoveragePct}% incl. 34 global seeds` : 'Pending total'}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};

export default IndianAgriVisualBanner;
