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

export interface KpiCardProps {
  title: string;
  value: string | number;
  unitLabel?: string;
  caption?: string;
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

/**
 * Unified KPI Summary Card aligned with Reference 01/02/06 metric blocks.
 * Preserves tabular numeric alignment via ap-font-mono without fabricating missing numbers.
 */
export const KpiCard: React.FC<KpiCardProps> = ({
  title,
  value,
  unitLabel,
  caption,
  delta,
  provenance,
  icon,
  tone = 'teal',
  className = '',
}) => {
  return (
    <article
      className={`min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-2.5 ${className}`}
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
            className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] ${ICON_TONE_CLASSES[tone]}`}
          >
            {icon}
          </span>
        ) : null}
      </div>

      <div className="min-w-0 flex flex-wrap items-baseline gap-1.5">
        <span className="ap-font-mono text-xl sm:text-2xl font-bold text-[var(--ap-text-primary)] tracking-tight break-words">
          {value}
        </span>
        {unitLabel ? (
          <span className="text-xs font-medium text-[var(--ap-text-muted)]">{unitLabel}</span>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-1.5 min-w-0">
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          {delta ? <Badge tone={delta.tone ?? 'neutral'}>{delta.label}</Badge> : null}
          {provenance ? <Badge tone={provenance.tone ?? 'neutral'}>{provenance.label}</Badge> : null}
        </div>
        {caption ? (
          <span className="text-[11px] text-[var(--ap-text-muted)] break-words [overflow-wrap:anywhere]">
            {caption}
          </span>
        ) : null}
      </div>
    </article>
  );
};
