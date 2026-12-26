import React from 'react';

export interface FormFieldProps {
  id: string;
  name?: string;
  label: string;
  hint?: string;
  error?: string | null;
  children?: React.ReactNode;
  inputProps?: React.InputHTMLAttributes<HTMLInputElement>;
}

export const FormField: React.FC<FormFieldProps> = ({
  id,
  name,
  label,
  hint,
  error,
  children,
  inputProps,
}) => {
  return (
    <div className="space-y-1.5 min-w-0">
      <label
        htmlFor={id}
        className="block text-xs font-semibold text-[var(--ap-text-secondary)]"
      >
        {label}
      </label>
      {children ?? (
        <input
          id={id}
          name={name ?? id}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
          className="w-full min-w-0 min-h-[44px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-2 text-base sm:text-sm text-[var(--ap-text-primary)] placeholder:text-[var(--ap-text-muted)]"
          {...inputProps}
        />
      )}
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-xs font-medium text-[var(--ap-status-error)]">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-[11px] text-[var(--ap-text-muted)]">
          {hint}
        </p>
      ) : null}
    </div>
  );
};

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectControlProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  id: string;
  label: string;
  options: SelectOption[];
  hint?: string;
}

export const SelectControl: React.FC<SelectControlProps> = ({
  id,
  name,
  label,
  options,
  hint,
  className = '',
  ...props
}) => {
  return (
    <div className="space-y-1.5 min-w-0">
      <label
        htmlFor={id}
        className="block text-xs font-semibold text-[var(--ap-text-secondary)]"
      >
        {label}
      </label>
      <select
        id={id}
        name={name ?? id}
        className={`w-full min-w-0 max-w-full min-h-[44px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-2 text-base sm:text-sm text-[var(--ap-text-primary)] cursor-pointer ${className}`}
        {...props}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
      {hint ? <p className="text-[11px] text-[var(--ap-text-muted)]">{hint}</p> : null}
    </div>
  );
};
