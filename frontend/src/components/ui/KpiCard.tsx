import React from 'react';
import { Badge, type BadgeTone } from './Card';

export type KpiTone = 'neutral' | 'teal' | 'blue' | 'orange' | 'gold' | 'violet' | 'coral';

const ICON_TONE_CLASSES: Record<KpiTone, string> = {
  neutral: 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)]',
  teal: 'bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]',
  blue: 'bg-[var(--ap-accent-blue-soft)] text-[var(--ap-accent-blue)]',
  orange: 'bg-[var(--ap-accent-orange-soft)] text-[var(--ap-accent-orange)]',
  gold: 'bg-[var(--ap-accent-gold-soft)] text-[var(--ap-accent-gold)]',
  violet: 'bg-[var(--ap-accent-violet-soft)] text-[var(--ap-accent-violet)]',
  coral: 'bg-[var(--ap-accent-coral-soft)] text-[var(--ap-accent-coral)]',
};

const SPARK_COLORS: Record<KpiTone, string> = {
  neutral: 'var(--ap-text-muted)',
  teal: 'var(--ap-accent-teal)',
  blue: 'var(--ap-accent-blue)',
  orange: 'var(--ap-accent-orange)',
  gold: 'var(--ap-accent-gold)',
  violet: 'var(--ap-accent-violet)',
  coral: 'var(--ap-accent-coral)',
};

export interface KpiCardProps {
  title: string;
  value: string | number | null | undefined;
  unitLabel?: string;
  caption?: string;
  sparkline?: number[] | null;
  loading?: boolean;
  unavailable?: boolean;
  delta?: {
    label: string;
    tone?: BadgeTone;
  };
  provenance?: {
    label: string;
    tone?: BadgeTone;
  };
  icon?: React.ReactNode;
  tone?: KpiTone;
  className?: string;
}

function buildSparklinePoints(series: number[]): { path: string; lastX: number; lastY: number } | null {
  const clean = series.filter((n) => typeof n === 'number' && Number.isFinite(n));
  if (clean.length < 2) return null;
  const min = Math.min(...clean);
  const max = Math.max(...clean);
  const span = max - min;
  const width = 96;
  const height = 28;
  const pad = 3;
  const coords = clean.map((val, i) => {
    const x = pad + (i / (clean.length - 1)) * (width - pad * 2);
    const norm = span === 0 ? 0.5 : (val - min) / span;
    const y = height - pad - norm * (height - pad * 2);
    return { x, y };
  });
  const path = coords.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`).join(' ');
  const last = coords[coords.length - 1];
  return { path, lastX: last.x, lastY: last.y };
}

/**
 * Unified KPI Summary Card aligned with References 01, 02 & 06.
 * Renders optional verified historical sparkline ONLY when real series >=2 points is provided.
 */
export const KpiCard: React.FC<KpiCardProps> = ({
  title,
  value,
  unitLabel,
  caption,
  sparkline,
  loading = false,
  unavailable = false,
  delta,
  provenance,
  icon,
  tone = 'teal',
  className = '',
}) => {
  const isUnavailable =
    unavailable || value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value));
  const spark = !loading && !isUnavailable && Array.isArray(sparkline) ? buildSparklinePoints(sparkline) : null;

  return (
    <article
      className={`min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 sm:p-5 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3 ${className}`}
    >
      <div className="flex items-start justify-between gap-2 min-w-0">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ap-text-muted)] break-words">
            {title}
          </p>
        </div>
        {icon ? (
          <span
            aria-hidden="true"
            className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] ${ICON_TONE_CLASSES[tone]}`}
          >
            {icon}
          </span>
        ) : null}
      </div>

      {loading ? (
        <div role="status" aria-label={`Loading ${title}`} className="space-y-2 animate-pulse">
          <div className="h-7 w-28 rounded bg-[var(--ap-bg-subtle)]" />
          <div className="h-3.5 w-36 rounded bg-[var(--ap-bg-subtle)]" />
        </div>
      ) : (
        <>
          <div className="min-w-0 flex items-end justify-between gap-2">
            <div className="min-w-0 flex flex-wrap items-baseline gap-1.5">
              <span
                className={`ap-font-mono font-bold tracking-tight break-words ${
                  isUnavailable
                    ? 'text-base sm:text-lg text-[var(--ap-text-muted)]'
                    : 'text-xl sm:text-2xl text-[var(--ap-text-primary)]'
                }`}
              >
                {isUnavailable ? 'Unavailable' : value}
              </span>
              {!isUnavailable && unitLabel ? (
                <span className="text-xs font-medium text-[var(--ap-text-muted)]">{unitLabel}</span>
              ) : null}
            </div>

            {spark ? (
              <svg
                viewBox="0 0 96 28"
                width="96"
                height="28"
                aria-hidden="true"
                className="shrink-0 overflow-visible"
              >
                <path
                  d={spark.path}
                  fill="none"
                  stroke={SPARK_COLORS[tone]}
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <circle cx={spark.lastX} cy={spark.lastY} r="2.5" fill={SPARK_COLORS[tone]} />
              </svg>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
              {delta ? <Badge tone={delta.tone ?? 'neutral'}>{delta.label}</Badge> : null}
              {provenance ? (
                <Badge tone={provenance.tone ?? 'neutral'}>{provenance.label}</Badge>
              ) : isUnavailable ? (
                <Badge tone="neutral">Unavailable</Badge>
              ) : null}
            </div>
            {caption ? (
              <span className="text-[11px] text-[var(--ap-text-muted)] break-words [overflow-wrap:anywhere]">
                {caption}
              </span>
            ) : null}
          </div>
        </>
      )}
    </article>
  );
};
