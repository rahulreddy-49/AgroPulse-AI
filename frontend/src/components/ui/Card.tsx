import React from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Info } from 'lucide-react';

export type BadgeTone =
  | 'verified'
  | 'live'
  | 'forecast'
  | 'illustrative'
  | 'warning'
  | 'error'
  | 'info'
  | 'blocked'
  | 'planned'
  | 'neutral';

const BADGE_CLASSES: Record<BadgeTone, string> = {
  verified:
    'bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)] border border-[var(--ap-status-success-border)]',
  live:
    'bg-[var(--ap-accent-blue-soft)] text-[var(--ap-accent-blue)] border border-[var(--ap-status-info-border)]',
  forecast:
    'bg-[var(--ap-accent-violet-soft)] text-[var(--ap-accent-violet)] border border-[var(--ap-border-subtle)]',
  illustrative:
    'bg-[var(--ap-accent-orange-soft)] text-[var(--ap-accent-orange)] border border-[var(--ap-status-warning-border)]',
  warning:
    'bg-[var(--ap-status-warning-bg)] text-[var(--ap-status-warning)] border border-[var(--ap-status-warning-border)]',
  error:
    'bg-[var(--ap-status-error-bg)] text-[var(--ap-status-error)] border border-[var(--ap-status-error-border)]',
  info:
    'bg-[var(--ap-status-info-bg)] text-[var(--ap-status-info)] border border-[var(--ap-status-info-border)]',
  blocked:
    'bg-[var(--ap-accent-coral-soft)] text-[var(--ap-accent-coral)] border border-[var(--ap-status-error-border)]',
  planned:
    'bg-[var(--ap-accent-gold-soft)] text-[var(--ap-accent-gold)] border border-[var(--ap-status-warning-border)]',
  neutral:
    'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border border-[var(--ap-border-subtle)]',
};

export const Badge: React.FC<{
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
}> = ({ tone = 'neutral', children, className = '' }) => {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider leading-tight max-w-full min-w-0 [overflow-wrap:anywhere] ${BADGE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
};

export type DomainStatus =
  | 'available'
  | 'configured'
  | 'not_configured'
  | 'unavailable'
  | 'simulated'
  | 'success'
  | 'warning'
  | 'failed';

const DOMAIN_STATUS_META: Record<DomainStatus, { tone: BadgeTone; label: string }> = {
  available: { tone: 'verified', label: 'Available' },
  configured: { tone: 'info', label: 'Configured' },
  not_configured: { tone: 'neutral', label: 'Not Configured' },
  unavailable: { tone: 'neutral', label: 'Unavailable' },
  simulated: { tone: 'illustrative', label: 'Simulated (Heuristic)' },
  success: { tone: 'verified', label: 'Success' },
  warning: { tone: 'warning', label: 'Warning' },
  failed: { tone: 'error', label: 'Failed' },
};

/**
 * Canonical domain status badge distinguishing CONFIGURED (key/env present) from live availability.
 */
export const DomainStatusBadge: React.FC<{
  status: DomainStatus;
  label?: string;
  className?: string;
}> = ({ status, label, className = '' }) => {
  const meta = DOMAIN_STATUS_META[status] ?? DOMAIN_STATUS_META.unavailable;
  return (
    <Badge tone={meta.tone} className={className}>
      {label ?? meta.label}
    </Badge>
  );
};

export interface CardProps {
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
  badge?: React.ReactNode;
  headerActions?: React.ReactNode;
  subtle?: boolean;
  className?: string;
}

export const Card: React.FC<CardProps> = ({
  children,
  title,
  subtitle,
  badge,
  headerActions,
  subtle = false,
  className = '',
}) => {
  return (
    <section
      className={`min-w-0 w-full max-w-full rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] p-4 sm:p-5 transition-colors ${
        subtle
          ? 'bg-[var(--ap-bg-subtle)]'
          : 'bg-[var(--ap-bg-surface)] shadow-[var(--ap-shadow-card)]'
      } ${className}`}
    >
      {title || badge || headerActions ? (
        <header className="flex flex-wrap items-start justify-between gap-2.5 mb-3 min-w-0">
          <div className="min-w-[min(100%,14rem)] flex-1">
            <div className="flex flex-wrap items-center gap-2 min-w-0">
              {title ? (
                <h2 className="text-sm sm:text-base font-bold text-[var(--ap-text-primary)] break-words">
                  {title}
                </h2>
              ) : null}
              {badge}
            </div>
            {subtitle ? (
              <p className="mt-0.5 text-xs text-[var(--ap-text-muted)] break-words">{subtitle}</p>
            ) : null}
          </div>
          {headerActions ? (
            <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full w-full sm:w-auto">
              {headerActions}
            </div>
          ) : null}
        </header>
      ) : null}
      {children}
    </section>
  );
};

export type BannerTone = 'info' | 'warning' | 'error' | 'success';

const BANNER_META: Record<BannerTone, { cls: string; Icon: React.FC<{ size?: number; className?: string }> }> = {
  info: {
    cls: 'bg-[var(--ap-status-info-bg)] border-[var(--ap-status-info-border)] text-[var(--ap-status-info)]',
    Icon: Info,
  },
  warning: {
    cls: 'bg-[var(--ap-status-warning-bg)] border-[var(--ap-status-warning-border)] text-[var(--ap-status-warning)]',
    Icon: AlertTriangle,
  },
  error: {
    cls: 'bg-[var(--ap-status-error-bg)] border-[var(--ap-status-error-border)] text-[var(--ap-status-error)]',
    Icon: AlertCircle,
  },
  success: {
    cls: 'bg-[var(--ap-status-success-bg)] border-[var(--ap-status-success-border)] text-[var(--ap-status-success)]',
    Icon: CheckCircle2,
  },
};

export const DataStateBanner: React.FC<{
  tone?: BannerTone;
  title: string;
  detail?: string;
  action?: React.ReactNode;
  className?: string;
}> = ({ tone = 'info', title, detail, action, className = '' }) => {
  const { cls, Icon } = BANNER_META[tone];
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`min-w-0 rounded-[var(--ap-radius-sm)] border px-3.5 py-3 flex flex-wrap items-start justify-between gap-3 ${cls} ${className}`}
    >
      <div className="flex items-start gap-2.5 min-w-[min(100%,14rem)] flex-1">
        <Icon size={16} className="mt-0.5 shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-xs sm:text-sm font-bold break-words">{title}</p>
          {detail ? (
            <p className="mt-0.5 text-xs text-[var(--ap-text-secondary)] break-words [overflow-wrap:anywhere] leading-relaxed">
              {detail}
            </p>
          ) : null}
        </div>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
};
