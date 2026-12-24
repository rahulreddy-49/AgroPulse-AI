import React from 'react';
import {
  Cloud,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  Sun,
  SunMedium,
} from 'lucide-react';

export type WeatherIconKind =
  | 'sun'
  | 'sun-medium'
  | 'cloud-sun'
  | 'cloud'
  | 'cloud-fog'
  | 'cloud-rain'
  | 'cloud-lightning'
  | 'cloud-snow';

/**
 * Deterministic WMO code -> condition icon mapping.
 * Uses explicit fallback ('cloud') for unknown inputs and NEVER infers condition from temperature.
 */
export function resolveWeatherIconKind(input: {
  weatherCode?: number | null;
  conditionIcon?: string | null;
  condition?: string | null;
}): WeatherIconKind {
  const { weatherCode, conditionIcon, condition } = input || {};

  if (typeof weatherCode === 'number' && Number.isFinite(weatherCode)) {
    const code = Math.trunc(weatherCode);
    if (code === 0) return 'sun';
    if (code === 1) return 'sun-medium';
    if (code === 2) return 'cloud-sun';
    if (code === 3) return 'cloud';
    if (code === 45 || code === 48) return 'cloud-fog';
    if (
      (code >= 51 && code <= 67) ||
      (code >= 80 && code <= 82)
    ) {
      return 'cloud-rain';
    }
    if ((code >= 71 && code <= 77) || code === 85 || code === 86) {
      return 'cloud-snow';
    }
    if (code === 95 || code === 96 || code === 99) {
      return 'cloud-lightning';
    }
    return 'cloud';
  }

  const normalizedCondition = (condition || '').trim().toLowerCase();
  if (normalizedCondition) {
    if (normalizedCondition === 'clear sky' || normalizedCondition === 'sunny' || normalizedCondition === 'clear') {
      return 'sun';
    }
    if (normalizedCondition === 'mostly clear' || normalizedCondition === 'mainly clear') {
      return 'sun-medium';
    }
    if (normalizedCondition === 'partly cloudy') {
      return 'cloud-sun';
    }
    if (normalizedCondition === 'cloudy' || normalizedCondition === 'overcast') {
      return 'cloud';
    }
    if (normalizedCondition.includes('fog') || normalizedCondition.includes('mist')) {
      return 'cloud-fog';
    }
    if (
      normalizedCondition.includes('thunder') ||
      normalizedCondition.includes('storm')
    ) {
      return 'cloud-lightning';
    }
    if (normalizedCondition.includes('snow') || normalizedCondition.includes('sleet')) {
      return 'cloud-snow';
    }
    if (
      normalizedCondition.includes('rain') ||
      normalizedCondition.includes('drizzle') ||
      normalizedCondition.includes('shower')
    ) {
      return 'cloud-rain';
    }
  }

  const codePrefix = (conditionIcon || '').trim().toLowerCase().slice(0, 2);
  if (codePrefix === '01') return 'sun';
  if (codePrefix === '02') return 'cloud-sun';
  if (codePrefix === '03' || codePrefix === '04') return 'cloud';
  if (codePrefix === '09' || codePrefix === '10') return 'cloud-rain';
  if (codePrefix === '11') return 'cloud-lightning';
  if (codePrefix === '13') return 'cloud-snow';
  if (codePrefix === '50') return 'cloud-fog';

  return 'cloud';
}

const ICON_PALETTE: Record<
  WeatherIconKind,
  {
    Icon: React.ComponentType<{ size?: number; className?: string; 'aria-hidden'?: boolean }>;
    bgClass: string;
    iconClass: string;
  }
> = {
  sun: {
    Icon: Sun,
    bgClass: 'bg-amber-500/15 border-amber-500/30',
    iconClass: 'text-amber-500 dark:text-amber-400',
  },
  'sun-medium': {
    Icon: SunMedium,
    bgClass: 'bg-amber-500/15 border-amber-500/25',
    iconClass: 'text-amber-500 dark:text-amber-300',
  },
  'cloud-sun': {
    Icon: CloudSun,
    bgClass: 'bg-sky-500/15 border-amber-400/30',
    iconClass: 'text-amber-500 dark:text-amber-300',
  },
  cloud: {
    Icon: Cloud,
    bgClass: 'bg-slate-500/15 border-slate-400/30',
    iconClass: 'text-slate-600 dark:text-slate-300',
  },
  'cloud-fog': {
    Icon: CloudFog,
    bgClass: 'bg-slate-500/15 border-slate-400/30',
    iconClass: 'text-slate-600 dark:text-slate-300',
  },
  'cloud-rain': {
    Icon: CloudRain,
    bgClass: 'bg-sky-500/15 border-sky-500/30',
    iconClass: 'text-sky-600 dark:text-sky-400',
  },
  'cloud-lightning': {
    Icon: CloudLightning,
    bgClass: 'bg-amber-500/15 border-amber-500/35',
    iconClass: 'text-amber-600 dark:text-amber-400',
  },
  'cloud-snow': {
    Icon: CloudSnow,
    bgClass: 'bg-cyan-500/15 border-cyan-500/30',
    iconClass: 'text-cyan-600 dark:text-cyan-300',
  },
};

export const WeatherConditionIcon: React.FC<{
  weatherCode?: number | null;
  conditionIcon?: string | null;
  condition?: string | null;
  size?: number;
}> = ({ weatherCode, conditionIcon, condition, size = 38 }) => {
  const kind = resolveWeatherIconKind({ weatherCode, conditionIcon, condition });
  const { Icon, bgClass, iconClass } = ICON_PALETTE[kind];

  return (
    <div
      data-weather-icon={kind}
      role="img"
      aria-label={condition || kind}
      className={`w-16 h-16 sm:w-20 sm:h-20 rounded-2xl border flex items-center justify-center shrink-0 shadow-sm ${bgClass}`}
    >
      <Icon size={size} className={iconClass} aria-hidden={true} />
    </div>
  );
};
