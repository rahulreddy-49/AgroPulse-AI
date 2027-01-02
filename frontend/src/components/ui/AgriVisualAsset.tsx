import React, { useState } from 'react';
import {
  getAgriSceneMeta,
  getCropCategoryMeta,
  resolveCropCategory,
  type AgriSceneId,
  type CropVisualCategory,
} from '../../assets/agri/cropVisuals';

export type AgriVisualAssetProps =
  | {
      variant?: 'crop';
      category?: CropVisualCategory;
      commodity?: string | null;
      size?: 'sm' | 'md' | 'lg';
      photo?: boolean;
      className?: string;
    }
  | {
      variant: 'scene';
      scene?: AgriSceneId | string | null;
      className?: string;
      compact?: boolean;
      photo?: boolean;
      hideCaption?: boolean;
    };

const CROP_GLYPH_PATHS: Record<CropVisualCategory, React.ReactNode> = {
  grain: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M12 21V6" />
      <path d="M12 8c-2.5 0-4.5-1.7-4.5-4 2.5 0 4.5 1.7 4.5 4Z" />
      <path d="M12 8c2.5 0 4.5-1.7 4.5-4-2.5 0-4.5 1.7-4.5 4Z" />
      <path d="M12 13c-2.5 0-4.5-1.7-4.5-4 2.5 0 4.5 1.7 4.5 4Z" />
      <path d="M12 13c2.5 0 4.5-1.7 4.5-4-2.5 0-4.5 1.7-4.5 4Z" />
      <path d="M12 18c-2 0-3.5-1.3-3.5-3.2 2 0 3.5 1.3 3.5 3.2Z" />
      <path d="M12 18c2 0 3.5-1.3 3.5-3.2-2 0-3.5 1.3-3.5 3.2Z" />
    </g>
  ),
  spice: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M14 4c0 2-1.5 3.2-3 4" />
      <path d="M7.5 10.5c1.8-2.2 5.4-2.6 7.5-.7 2.2 2 2.4 5.7.2 8.2-1.9 2.2-6 2.8-8.3 1-1.9-1.5-1.2-6.3.6-8.5Z" />
      <path d="M9.5 13.5c1.2 1.2 2.7 1.7 4.5 1.5" />
    </g>
  ),
  produce: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M12 4v3" />
      <path d="M9.5 6.5c1.3-1 3.7-1 5 0" />
      <circle cx="12" cy="14" r="6" />
      <path d="M12 8.5c-1.8 1.5-2.5 3.7-2.5 5.5 0 1.8.7 3.8 2.5 5.5" />
    </g>
  ),
  pulse: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M6 17C5.5 11.5 9.5 6.5 16.5 5.5c1 7-4 12.5-10.5 11.5Z" />
      <circle cx="10.2" cy="13.5" r="1.3" fill="currentColor" stroke="none" />
      <circle cx="13.2" cy="10.8" r="1.3" fill="currentColor" stroke="none" />
    </g>
  ),
  fiber: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M12 20v-4" />
      <circle cx="12" cy="10" r="2.8" />
      <circle cx="8.5" cy="13" r="2.5" />
      <circle cx="15.5" cy="13" r="2.5" />
      <path d="M7.5 15.5c1.4 1.2 3 1.5 4.5 1 1.5.5 3.1.2 4.5-1" />
    </g>
  ),
  horticulture: (
    <g stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d="M12 7V4c1.5 0 3 .8 3.6 2" />
      <path d="M12 8.2c-3.4-.8-6 1.8-6 5.3 0 3.7 2.8 6.5 6 6.5s6-2.8 6-6.5c0-3.5-2.6-6.1-6-5.3Z" />
    </g>
  ),
};

const CROP_SIZE_CLASSES = {
  sm: 'h-9 w-9',
  md: 'h-12 w-12',
  lg: 'h-16 w-16',
};

/**
 * Original AgroPulse-AI vector asset renderer for commodity categories and domain banner scenes.
 * Light/Dark theme safe, zero external network dependencies, zero hardcoded numbers.
 */
export const AgriVisualAsset: React.FC<AgriVisualAssetProps> = (props) => {
  const [photoFailed, setPhotoFailed] = useState(false);

  if (props.variant === 'scene') {
    const meta = getAgriSceneMeta(props.scene);
    const heightCls = props.compact ? 'h-16' : 'h-24 sm:h-28';
    const showScenePhoto = Boolean(props.photo && meta.photoSrc && !photoFailed);
    return (
      <div
        role="img"
        aria-label={`${meta.title} — ${meta.subtitle}`}
        className={`relative w-full overflow-hidden rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] ${heightCls} ${props.className ?? ''}`}
      >
        {showScenePhoto ? (
          <img
            src={meta.photoSrc}
            alt={meta.photoAlt ?? meta.title}
            loading="lazy"
            onError={() => setPhotoFailed(true)}
            className="h-full w-full object-cover object-center block"
          />
        ) : (
          <svg
            viewBox="0 0 420 120"
            preserveAspectRatio="xMidYMid slice"
            className="h-full w-full block"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id={`ap-scene-${meta.id}`} x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor={meta.accentHex} stopOpacity="0.24" />
                <stop offset="100%" stopColor={meta.secondaryHex} stopOpacity="0.08" />
              </linearGradient>
            </defs>
            <rect width="420" height="120" fill={`url(#ap-scene-${meta.id})`} />
            <path
              d="M0 92 Q 95 62, 195 84 T 420 72 L 420 120 L 0 120 Z"
              fill={meta.accentHex}
              fillOpacity="0.18"
            />
            <path
              d="M0 104 Q 130 78, 260 98 T 420 88 L 420 120 L 0 120 Z"
              fill={meta.secondaryHex}
              fillOpacity="0.26"
            />
            <circle cx="356" cy="34" r="18" fill={meta.accentHex} fillOpacity="0.22" />
            <circle cx="356" cy="34" r="8" fill={meta.secondaryHex} fillOpacity="0.45" />
            <path
              d="M36 96 C62 84, 92 84, 118 96 M146 92 C176 76, 212 76, 242 92 M272 95 C304 80, 336 82, 368 96"
              stroke={meta.accentHex}
              strokeWidth="2"
              strokeOpacity="0.35"
              fill="none"
              strokeLinecap="round"
            />
          </svg>
        )}
        {!props.hideCaption ? (
          <div className="absolute inset-x-3 bottom-2 flex items-center justify-between gap-2 pointer-events-none">
            <span className="inline-flex items-center rounded-full bg-[var(--ap-bg-elevated)] border border-[var(--ap-border-subtle)] px-2.5 py-0.5 text-[10px] font-bold text-[var(--ap-text-primary)] truncate">
              {meta.title}
            </span>
            <span className="hidden sm:inline text-[10px] font-medium text-[var(--ap-text-muted)] truncate">
              {meta.subtitle}
            </span>
          </div>
        ) : null}
      </div>
    );
  }

  const resolvedCategory = props.category ?? resolveCropCategory(props.commodity);
  const meta = getCropCategoryMeta(resolvedCategory);
  const size = props.size ?? 'md';
  const showCropPhoto = Boolean(props.photo && meta.photoSrc && !photoFailed);

  return (
    <div
      role="img"
      aria-label={`${meta.label}${props.commodity ? ` (${props.commodity})` : ''}`}
      style={
        showCropPhoto
          ? undefined
          : {
              backgroundColor: meta.softBgVar,
              color: meta.cssColorVar,
            }
      }
      className={`inline-flex shrink-0 items-center justify-center overflow-hidden rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] ${CROP_SIZE_CLASSES[size]} ${props.className ?? ''}`}
    >
      {showCropPhoto ? (
        <img
          src={meta.photoSrc}
          alt={meta.photoAlt}
          loading="lazy"
          onError={() => setPhotoFailed(true)}
          className="h-full w-full object-cover"
        />
      ) : (
        <svg viewBox="0 0 24 24" className="w-[62%] h-[62%]" aria-hidden="true">
          {CROP_GLYPH_PATHS[meta.id]}
        </svg>
      )}
    </div>
  );
};
