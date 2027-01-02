import React from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { AgriSceneId } from '../../assets/agri/cropVisuals';
import { AgriVisualAsset } from './AgriVisualAsset';
import { Badge, type BadgeTone } from './Card';

export interface PageBreadcrumb {
  label: string;
  to?: string;
}

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  breadcrumbs?: PageBreadcrumb[];
  statusBadge?: {
    label: string;
    tone?: BadgeTone;
  };
  actions?: React.ReactNode;
  heroScene?: AgriSceneId;
  className?: string;
}

/**
 * Shared Stage 2.1 PageHeader primitive for consistent hierarchy, breadcrumbs,
 * semantic provenance badges, and 320px-safe responsive actions across modules.
 */
export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  breadcrumbs,
  statusBadge,
  actions,
  heroScene,
  className = '',
}) => {
  return (
    <div
      className={`min-w-0 w-full max-w-full overflow-hidden rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 sm:p-5 shadow-[var(--ap-shadow-card)] flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 ${className}`}
    >
      <div className="min-w-0 flex-1 space-y-2.5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 min-w-0">
          <div className="min-w-0 flex-1 space-y-1">
            {breadcrumbs && breadcrumbs.length > 0 ? (
              <nav aria-label="Section breadcrumb" className="flex flex-wrap items-center gap-1 text-[11px] text-[var(--ap-text-muted)]">
                {breadcrumbs.map((crumb, idx) => (
                  <React.Fragment key={`${crumb.label}-${idx}`}>
                    {idx > 0 ? <ChevronRight size={12} aria-hidden="true" /> : null}
                    {crumb.to ? (
                      <Link
                        to={crumb.to}
                        className="hover:text-[var(--ap-text-primary)] underline-offset-2 hover:underline"
                      >
                        {crumb.label}
                      </Link>
                    ) : (
                      <span className="font-semibold text-[var(--ap-text-secondary)]">{crumb.label}</span>
                    )}
                  </React.Fragment>
                ))}
              </nav>
            ) : null}

            <div className="flex flex-wrap items-center gap-2 min-w-0">
              <h2 className="ap-font-display text-base sm:text-lg font-bold text-[var(--ap-text-primary)] break-words">
                {title}
              </h2>
              {statusBadge ? (
                <Badge tone={statusBadge.tone ?? 'neutral'}>{statusBadge.label}</Badge>
              ) : null}
            </div>

            {subtitle ? (
              <p className="text-xs sm:text-sm text-[var(--ap-text-secondary)] break-words leading-relaxed">
                {subtitle}
              </p>
            ) : null}
          </div>

          {actions ? (
            <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full w-full sm:w-auto sm:justify-end">
              {actions}
            </div>
          ) : null}
        </div>
      </div>

      {heroScene ? (
        <AgriVisualAsset
          variant="scene"
          scene={heroScene}
          photo
          hideCaption
          className="!h-24 sm:!h-28 w-full lg:!w-64 shrink-0"
        />
      ) : null}
    </div>
  );
};
