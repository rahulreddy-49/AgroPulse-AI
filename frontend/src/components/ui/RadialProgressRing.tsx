import React from 'react';

export interface RadialProgressRingProps {
  value: number | null | undefined;
  max?: number | null;
  unit?: string;
  showAsPercentage?: boolean;
  status?: string;
  label: string;
  sublabel?: string;
  variant?: 'semicircle' | 'circle' | 'segmented';
  color?: 'teal' | 'gold' | 'blue' | 'violet';
  size?: number;
  className?: string;
}

const STROKE_VARS: Record<NonNullable<RadialProgressRingProps['color']>, string> = {
  teal: 'var(--ap-accent-teal)',
  gold: 'var(--ap-accent-gold)',
  blue: 'var(--ap-accent-blue)',
  violet: 'var(--ap-accent-violet)',
};

/**
 * Shared SVG radial / semi-circular / segmented gauge aligned with Visual References 01, 05 & 06.
 * Never fabricates denominators or percentages when data or denominator is missing/invalid.
 */
export const RadialProgressRing: React.FC<RadialProgressRingProps> = ({
  value,
  max,
  unit,
  showAsPercentage,
  status,
  label,
  sublabel,
  variant = 'semicircle',
  color = 'teal',
  size = 136,
  className = '',
}) => {
  const hasExplicitMax = max !== undefined;
  const maxValid = hasExplicitMax ? typeof max === 'number' && Number.isFinite(max) && max > 0 : true;
  const valueValid = typeof value === 'number' && Number.isFinite(value) && value >= 0;
  const isAvailable = valueValid && maxValid;

  const isPercentageMode = showAsPercentage ?? (!hasExplicitMax || !unit);
  const ratio = isAvailable
    ? hasExplicitMax
      ? Math.max(0, Math.min(1, value / (max as number)))
      : Math.max(0, Math.min(1, value / 100))
    : 0;
  const clampedPct = ratio * 100;

  const displayValueText = !isAvailable
    ? 'Unavailable'
    : isPercentageMode
    ? `${clampedPct.toFixed(clampedPct % 1 === 0 ? 0 : 1)}%`
    : unit
    ? `${value % 1 === 0 ? value : value.toFixed(1)} ${unit}`
    : hasExplicitMax
    ? `${value}/${max}`
    : `${value}`;

  const accessibleSummary = isAvailable
    ? `${label}: ${displayValueText}${sublabel ? ` (${sublabel})` : ''}`
    : `${label}: Unavailable`;

  const stroke = STROKE_VARS[color];
  const strokeWidth = 10;

  if (variant === 'circle') {
    const r = 42;
    const circumference = 2 * Math.PI * r;
    const offset = circumference * (1 - ratio);
    return (
      <div
        role="img"
        aria-label={accessibleSummary}
        className={`inline-flex flex-col items-center gap-1.5 ${className}`}
      >
        <div className="relative" style={{ width: size, height: size }}>
          <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90" aria-hidden="true">
            <circle
              cx="50"
              cy="50"
              r={r}
              fill="none"
              stroke="var(--ap-border-subtle)"
              strokeDasharray={isAvailable ? undefined : '4 4'}
              strokeWidth={strokeWidth}
            />
            {isAvailable ? (
              <circle
                cx="50"
                cy="50"
                r={r}
                fill="none"
                stroke={stroke}
                strokeWidth={strokeWidth}
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={offset}
              />
            ) : null}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-2">
            <span
              className={`ap-font-mono font-bold ${
                isAvailable
                  ? 'text-lg text-[var(--ap-text-primary)]'
                  : 'text-xs text-[var(--ap-text-muted)]'
              }`}
            >
              {displayValueText}
            </span>
          </div>
        </div>
        <div className="text-center">
          <p className="text-xs font-bold text-[var(--ap-text-primary)]">{label}</p>
          {sublabel ? <p className="text-[11px] text-[var(--ap-text-muted)]">{sublabel}</p> : null}
          {status ? (
            <span className="mt-0.5 inline-block text-[10px] font-semibold text-[var(--ap-accent-teal)]">
              {status}
            </span>
          ) : null}
        </div>
      </div>
    );
  }

  if (variant === 'segmented') {
    const segments = 18;
    const filledSegments = isAvailable ? Math.round(ratio * segments) : 0;
    const cx = 50;
    const cy = 54;
    const rOuter = 44;
    const rInner = 31;

    return (
      <div
        role="img"
        aria-label={accessibleSummary}
        className={`inline-flex flex-col items-center gap-1 ${className}`}
      >
        <div className="relative" style={{ width: size, height: Math.round(size * 0.64) }}>
          <svg viewBox="0 0 100 64" className="w-full h-full overflow-visible" aria-hidden="true">
            {Array.from({ length: segments }).map((_, idx) => {
              const angle = Math.PI - ((idx + 0.5) / segments) * Math.PI;
              const x1 = cx + rInner * Math.cos(angle);
              const y1 = cy - rInner * Math.sin(angle);
              const x2 = cx + rOuter * Math.cos(angle);
              const y2 = cy - rOuter * Math.sin(angle);
              const isFilled = isAvailable && idx < filledSegments;
              return (
                <line
                  key={idx}
                  x1={x1.toFixed(2)}
                  y1={y1.toFixed(2)}
                  x2={x2.toFixed(2)}
                  y2={y2.toFixed(2)}
                  stroke={isFilled ? stroke : 'var(--ap-border-subtle)'}
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  opacity={isAvailable ? 1 : 0.6}
                />
              );
            })}
          </svg>
          <div className="absolute inset-x-0 bottom-0 flex flex-col items-center text-center px-1">
            <span
              className={`ap-font-mono font-bold leading-none ${
                isAvailable
                  ? 'text-lg text-[var(--ap-text-primary)]'
                  : 'text-xs text-[var(--ap-text-muted)]'
              }`}
            >
              {displayValueText}
            </span>
          </div>
        </div>
        <div className="text-center">
          <p className="text-xs font-bold text-[var(--ap-text-primary)]">{label}</p>
          {sublabel ? <p className="text-[11px] text-[var(--ap-text-muted)]">{sublabel}</p> : null}
          {status ? (
            <span className="mt-0.5 inline-block text-[10px] font-semibold text-[var(--ap-accent-teal)]">
              {status}
            </span>
          ) : null}
        </div>
      </div>
    );
  }

  const semiRadius = 42;
  const semiArcLength = Math.PI * semiRadius;
  const semiOffset = semiArcLength * (1 - ratio);

  return (
    <div
      role="img"
      aria-label={accessibleSummary}
      className={`inline-flex flex-col items-center gap-1 ${className}`}
    >
      <div className="relative" style={{ width: size, height: Math.round(size * 0.62) }}>
        <svg viewBox="0 0 100 62" className="w-full h-full overflow-visible" aria-hidden="true">
          <path
            d="M 8 52 A 42 42 0 0 1 92 52"
            fill="none"
            stroke="var(--ap-border-subtle)"
            strokeDasharray={isAvailable ? undefined : '4 4'}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />
          {isAvailable ? (
            <path
              d="M 8 52 A 42 42 0 0 1 92 52"
              fill="none"
              stroke={stroke}
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={semiArcLength}
              strokeDashoffset={semiOffset}
            />
          ) : null}
        </svg>
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center text-center">
          <span
            className={`ap-font-mono font-bold leading-none ${
              isAvailable
                ? 'text-lg text-[var(--ap-text-primary)]'
                : 'text-xs text-[var(--ap-text-muted)]'
            }`}
          >
            {displayValueText}
          </span>
        </div>
      </div>
      <div className="text-center">
        <p className="text-xs font-bold text-[var(--ap-text-primary)]">{label}</p>
        {sublabel ? <p className="text-[11px] text-[var(--ap-text-muted)]">{sublabel}</p> : null}
        {status ? (
          <span className="mt-0.5 inline-block text-[10px] font-semibold text-[var(--ap-accent-teal)]">
            {status}
          </span>
        ) : null}
      </div>
    </div>
  );
};
