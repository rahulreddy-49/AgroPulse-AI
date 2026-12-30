import React from 'react';
import { Card, type BadgeTone, Badge } from './Card';
import { EmptyState, ErrorState, LoadingState } from './StateViews';

export interface ChartContainerProps {
  title: string;
  subtitle?: string;
  badge?: {
    label: string;
    tone?: BadgeTone;
  };
  controls?: React.ReactNode;
  footnote?: string;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  empty?: {
    title: string;
    description: string;
    action?: React.ReactNode;
  } | null;
  minHeight?: number;
  className?: string;
  children: React.ReactNode;
}

/**
 * Shared container for Recharts / SVG charts across Market, Economics, Weather & Explorer views.
 * Enforces explicit loading, empty, error, and provenance disclosure states cleanly.
 */
export const ChartContainer: React.FC<ChartContainerProps> = ({
  title,
  subtitle,
  badge,
  controls,
  footnote,
  loading = false,
  error = null,
  onRetry,
  empty = null,
  minHeight = 220,
  className = '',
  children,
}) => {
  return (
    <Card
      title={title}
      subtitle={subtitle}
      badge={badge ? <Badge tone={badge.tone ?? 'neutral'}>{badge.label}</Badge> : undefined}
      headerActions={controls}
      className={className}
    >
      {loading ? (
        <LoadingState label={`Loading ${title}...`} rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : empty ? (
        <EmptyState title={empty.title} description={empty.description} action={empty.action} />
      ) : (
        <div style={{ minHeight }} className="w-full min-w-0">
          {children}
        </div>
      )}

      {footnote ? (
        <p className="mt-3 pt-2.5 border-t border-[var(--ap-border-subtle)] text-[11px] text-[var(--ap-text-muted)] break-words">
          {footnote}
        </p>
      ) : null}
    </Card>
  );
};
