/**
 * Formats a number consistently into Indian Rupee (INR) format.
 * Includes Indian numbering system (e.g., 1,23,456).
 */
export const formatCurrency = (amount: number): string => {
  if (typeof amount !== 'number' || !Number.isFinite(amount)) {
    return 'Unavailable';
  }
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
};

/**
 * Formats INR values using en-IN grouping, preserving paise (2 decimals) for
 * non-integer values, handling negative values cleanly, and failing safely on missing inputs.
 */
export const formatInrCurrency = (
  value: number | null | undefined,
  options?: { maximumFractionDigits?: number; minimumFractionDigits?: number }
): string => {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return 'Unavailable';
  }
  const hasFraction = Math.abs(value - Math.trunc(value)) > 1e-6;
  const maxFrac = options?.maximumFractionDigits ?? 2;
  const minFrac = options?.minimumFractionDigits ?? (hasFraction ? Math.min(2, maxFrac) : 0);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: minFrac,
    maximumFractionDigits: maxFrac,
  }).format(value);
};

/**
 * Formats non-currency quantities using en-IN grouping.
 */
export const formatIndianNumber = (
  value: number | null | undefined,
  maximumFractionDigits = 2
): string => {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return 'Unavailable';
  }
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits,
  }).format(value);
};

/**
 * Formats a large number into a readable string (e.g., 2.5k).
 */
export const formatNumber = (num: number): string => {
  if (num >= 1000) {
    return (num / 1000).toFixed(1) + 'k';
  }
  return num.toString();
};
