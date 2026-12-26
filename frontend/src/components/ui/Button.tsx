import React from 'react';

export type ButtonVariant = 'primary' | 'secondary' | 'subtle' | 'danger';
export type ButtonSize = 'md' | 'sm';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  fullWidth?: boolean;
  wrap?: boolean;
  iconLeft?: React.ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-[var(--ap-action-primary)] text-[var(--ap-text-inverse)] border border-transparent hover:opacity-95 shadow-sm',
  secondary:
    'bg-[var(--ap-bg-surface)] text-[var(--ap-text-primary)] border border-[var(--ap-border-strong)] hover:bg-[var(--ap-bg-subtle)]',
  subtle:
    'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border border-[var(--ap-border-subtle)] hover:text-[var(--ap-text-primary)]',
  danger:
    'bg-[var(--ap-status-error-bg)] text-[var(--ap-status-error)] border border-[var(--ap-status-error-border)] hover:opacity-90',
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  md: 'min-h-[44px] px-4 py-2 text-xs sm:text-sm',
  sm: 'min-h-[38px] px-3 py-1.5 text-xs',
};

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  fullWidth = false,
  wrap = false,
  iconLeft,
  className = '',
  children,
  type = 'button',
  ...props
}) => {
  return (
    <button
      type={type}
      className={`inline-flex max-w-full min-w-0 items-center justify-center gap-2 rounded-[var(--ap-radius-sm)] font-semibold transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${fullWidth ? 'w-full' : ''} ${className}`}
      {...props}
    >
      {iconLeft ? <span className="shrink-0">{iconLeft}</span> : null}
      <span className={wrap ? 'min-w-0 whitespace-normal [overflow-wrap:anywhere] text-left leading-snug' : 'min-w-0 truncate'}>
        {children}
      </span>
    </button>
  );
};

export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  ariaLabel: string;
  variant?: ButtonVariant;
  children: React.ReactNode;
}

export const IconButton: React.FC<IconButtonProps> = ({
  ariaLabel,
  variant = 'secondary',
  className = '',
  children,
  type = 'button',
  ...props
}) => {
  return (
    <button
      type={type}
      aria-label={ariaLabel}
      title={props.title ?? ariaLabel}
      className={`inline-flex items-center justify-center min-w-[44px] min-h-[44px] rounded-[var(--ap-radius-sm)] transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
};
