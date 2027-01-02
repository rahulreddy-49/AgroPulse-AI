import React, { useState } from 'react';
import { getAgriSceneMeta, type AgriSceneId } from '../../assets/agri/cropVisuals';
import { AgriVisualAsset } from './AgriVisualAsset';
import { Badge, type BadgeTone } from './Card';

export interface BotanicalTelemetryItem {
  label: string;
  value: string;
  tone?: BadgeTone;
}

export interface BotanicalFieldHeroProps {
  title: string;
  subtitle?: string;
  eyebrow?: string;
  scene?: AgriSceneId;
  imageSrc?: string;
  imageAlt?: string;
  badge?: {
    label: string;
    tone?: BadgeTone;
  };
  actions?: React.ReactNode;
  telemetry?: BotanicalTelemetryItem[];
  className?: string;
}

/**
 * Reusable image-led agricultural hero card aligned with References 01 & 06.
 * Telemetry strip displays strictly caller-verified values with graceful vector fallback on media error.
 */
export const BotanicalFieldHero: React.FC<BotanicalFieldHeroProps> = ({
  title,
  subtitle,
  eyebrow,
  scene = 'farm-panorama',
  imageSrc,
  imageAlt,
  badge,
  actions,
  telemetry,
  className = '',
}) => {
  const [imgFailed, setImgFailed] = useState(false);
  const sceneMeta = getAgriSceneMeta(scene);
  const resolvedSrc = imageSrc ?? sceneMeta.photoSrc ?? '/assets/agri/hero-farm-aerial.webp';
  const resolvedAlt = imageAlt ?? sceneMeta.photoAlt ?? `${sceneMeta.title} — ${sceneMeta.subtitle}`;

  return (
    <section
      className={`min-w-0 overflow-hidden rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] shadow-[var(--ap-shadow-card)] ${className}`}
    >
      <div className="relative h-44 sm:h-56 w-full overflow-hidden bg-[var(--ap-bg-subtle)]">
        {!imgFailed && resolvedSrc ? (
          <img
            src={resolvedSrc}
            alt={resolvedAlt}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-cover object-center"
          />
        ) : (
          <AgriVisualAsset variant="scene" scene={scene} className="!h-full !rounded-none !border-0" />
        )}

        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/30 to-transparent"
        />

        <div className="absolute inset-x-0 bottom-0 p-4 sm:p-5 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 text-white min-w-0">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              {eyebrow ? (
                <span className="inline-flex items-center rounded-full bg-white/20 backdrop-blur-sm px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-100">
                  {eyebrow}
                </span>
              ) : null}
              {badge ? <Badge tone={badge.tone ?? 'verified'}>{badge.label}</Badge> : null}
            </div>
            <h2 className="ap-font-display text-lg sm:text-xl font-bold text-white leading-tight break-words">
              {title}
            </h2>
            {subtitle ? (
              <p className="text-xs sm:text-sm text-emerald-50/90 break-words max-w-2xl">
                {subtitle}
              </p>
            ) : null}
          </div>

          {actions ? (
            <div className="flex flex-wrap items-center gap-2 shrink-0 min-w-0">{actions}</div>
          ) : null}
        </div>
      </div>

      {telemetry && telemetry.length > 0 ? (
        <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)]">
          {telemetry.map((item) => (
            <div key={item.label} className="px-4 py-3 flex items-center justify-between gap-2 min-w-0">
              <div className="min-w-0">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ap-text-muted)] truncate">
                  {item.label}
                </p>
                <p className="ap-font-mono text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                  {item.value}
                </p>
              </div>
              {item.tone ? <Badge tone={item.tone}>{item.tone}</Badge> : null}
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
};
