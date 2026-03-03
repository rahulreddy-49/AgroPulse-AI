/**
 * Formats a number consistently into Indian Rupee (INR) format.
 * Includes Indian numbering system (e.g., 1,23,456).
 */
export const formatCurrency = (amount: number): string => {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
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
