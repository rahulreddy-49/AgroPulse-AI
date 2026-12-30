import React from 'react';

export interface RadialProgressRingProps {
  value: number;
  label: string;
  sublabel?: string;
  variant?: 'semicircle' | 'circle';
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
 * Shared SVG radial / semi-circular gauge aligned with Visual References 01 & 05
 * (Data Quality, Verified Coverage, Crop Readiness). Value clamped safely [0, 100].
 */
export const RadialProgressRing: React.FC<RadialProgressRingProps> = ({
  value,
  label,
  sublabel,
  variant = 'semicircle',
  color = 'teal',
  size = 136,
  className = '',
}) => {
  const clamped = Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
  const stroke = STROKE_VARS[color];
  const strokeWidth = 10;

  if (variant === 'circle') {
    const r = 42;
    const circumference = 2 * Math.PI * r;
    const offset = circumference * (1 - clamped / 100);
    return (
      <div
        role="img"
        aria-label={`${label}: ${clamped.toFixed(1)}%`}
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
              strokeWidth={strokeWidth}
            />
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
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-2">
            <span className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)]">
              {`${clamped.toFixed(clamped % 1 === 0 ? 0 : 1)}%`}
            </span>
          </div>
        </div>
        <div className="text-center">
          <p className="text-xs font-bold text-[var(--ap-text-primary)]">{label}</p>
          {sublabel ? <p className="text-[11px] text-[var(--ap-text-muted)]">{sublabel}</p> : null}
        </div>
      </div>
    );
  }

  const semiRadius = 42;
  const semiArcLength = Math.PI * semiRadius;
  const semiOffset = semiArcLength * (1 - clamped / 100);

  return (
    <div
      role="img"
      aria-label={`${label}: ${clamped.toFixed(1)}%`}
      className={`inline-flex flex-col items-center gap-1 ${className}`}
    >
      <div className="relative" style={{ width: size, height: Math.round(size * 0.62) }}>
        <svg viewBox="0 0 100 62" className="w-full h-full overflow-visible" aria-hidden="true">
          <path
            d="M 8 52 A 42 42 0 0 1 92 52"
            fill="none"
            stroke="var(--ap-border-subtle)"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />
          <path
            d="M 8 52 A 42 42 0 0 1 92 52"
            fill="none"
            stroke={stroke}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={semiArcLength}
            strokeDashoffset={semiOffset}
          />
        </svg>
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center text-center">
          <span className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)] leading-none">
            {`${clamped.toFixed(clamped % 1 === 0 ? 0 : 1)}%`}
          </span>
        </div>
      </div>
      <div className="text-center">
        <p className="text-xs font-bold text-[var(--ap-text-primary)]">{label}</p>
        {sublabel ? <p className="text-[11px] text-[var(--ap-text-muted)]">{sublabel}</p> : null}
      </div>
    </div>
  );
};
