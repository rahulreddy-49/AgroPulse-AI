import React, { useEffect, useRef } from 'react';
import { AlertCircle, Inbox, RefreshCw, X } from 'lucide-react';
import { Button, IconButton } from './Button';

export const LoadingState: React.FC<{
  label?: string;
  rows?: number;
  className?: string;
}> = ({ label = 'Loading verified data...', rows = 3, className = '' }) => {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 space-y-3 ${className}`}
    >
      <p className="text-xs font-semibold text-[var(--ap-text-muted)]">{label}</p>
      <div className="space-y-2 animate-pulse">
        {Array.from({ length: rows }).map((_, i) => (
          <div
            key={i}
            className="h-4 rounded bg-[var(--ap-bg-subtle)]"
            style={{ width: `${Math.max(45, 95 - i * 16)}%` }}
          />
        ))}
      </div>
    </div>
  );
};

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => {
  return (
    <div className="rounded-[var(--ap-radius-md)] border border-dashed border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] p-6 text-center flex flex-col items-center gap-2">
      <Inbox size={24} className="text-[var(--ap-text-muted)]" />
      <h3 className="text-sm font-bold text-[var(--ap-text-primary)]">{title}</h3>
      <p className="max-w-md text-xs text-[var(--ap-text-secondary)] break-words">{description}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
};

export const ErrorState: React.FC<{
  title?: string;
  message: string;
  onRetry?: () => void;
}> = ({ title = 'Unable to load requested resource', message, onRetry }) => {
  return (
    <div
      role="alert"
      className="rounded-[var(--ap-radius-md)] border border-[var(--ap-status-error-border)] bg-[var(--ap-status-error-bg)] p-4 flex flex-wrap items-center justify-between gap-3"
    >
      <div className="flex items-start gap-2.5 min-w-0 flex-1">
        <AlertCircle size={18} className="text-[var(--ap-status-error)] mt-0.5 shrink-0" />
        <div className="min-w-0">
          <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-status-error)]">{title}</h3>
          <p className="text-xs text-[var(--ap-text-secondary)] break-words mt-0.5">{message}</p>
        </div>
      </div>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry} iconLeft={<RefreshCw size={14} />}>
          Retry
        </Button>
      ) : null}
    </div>
  );
};

export const ResponsiveTable: React.FC<{
  caption: string;
  children: React.ReactNode;
  className?: string;
}> = ({ caption, children, className = '' }) => {
  return (
    <div
      className={`w-full min-w-0 overflow-x-auto rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] ${className}`}
    >
      <table className="w-full text-left border-collapse text-xs sm:text-sm">
        <caption className="sr-only">{caption}</caption>
        {children}
      </table>
    </div>
  );
};

export const ConfirmDialog: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  danger = false,
  onConfirm,
  onCancel,
}) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (open) {
      previousFocusRef.current =
        typeof document !== 'undefined' && document.activeElement instanceof HTMLElement
          ? document.activeElement
          : null;
      const timer = setTimeout(() => {
        dialogRef.current?.focus();
      }, 0);
      const onKey = (e: KeyboardEvent) => {
        if (e.key === 'Escape') {
          e.preventDefault();
          onCancel();
          return;
        }
        if (e.key === 'Tab' && dialogRef.current) {
          const focusables = Array.from(
            dialogRef.current.querySelectorAll<HTMLElement>(
              'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
            )
          ).filter((el) => el.offsetParent !== null || el === document.activeElement);
          if (focusables.length === 0) {
            e.preventDefault();
            dialogRef.current.focus();
            return;
          }
          const first = focusables[0];
          const last = focusables[focusables.length - 1];
          if (
            e.shiftKey &&
            (document.activeElement === first || document.activeElement === dialogRef.current)
          ) {
            e.preventDefault();
            last.focus();
          } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        }
      };
      window.addEventListener('keydown', onKey, { capture: true });
      return () => {
        clearTimeout(timer);
        window.removeEventListener('keydown', onKey, { capture: true });
      };
    } else if (previousFocusRef.current) {
      previousFocusRef.current.focus();
      previousFocusRef.current = null;
    }
    return undefined;
  }, [open, onCancel]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 w-full max-w-[100vw] overflow-hidden flex items-center justify-center bg-black/50 p-3 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ap-confirm-title"
      onClick={onCancel}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[28rem] min-w-0 box-border max-h-[90vh] overflow-y-auto overflow-x-hidden rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-5 shadow-[var(--ap-shadow-elevated)] space-y-3.5 outline-none"
      >
        <h3 id="ap-confirm-title" className="text-base font-bold text-[var(--ap-text-primary)] break-words">
          {title}
        </h3>
        <p className="text-xs sm:text-sm text-[var(--ap-text-secondary)] leading-relaxed break-words [overflow-wrap:anywhere]">
          {description}
        </p>
        <div className="flex flex-col-reverse sm:flex-row sm:flex-wrap sm:justify-end gap-2">
          <Button variant="secondary" onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
};

export const DetailSheet: React.FC<{
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}> = ({ open, title, subtitle, onClose, children }) => {
  const panelRef = useRef<HTMLDivElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (open) {
      previousFocusRef.current =
        typeof document !== 'undefined' && document.activeElement instanceof HTMLElement
          ? document.activeElement
          : null;
      const timer = setTimeout(() => {
        panelRef.current?.focus();
      }, 0);
      const onKey = (e: KeyboardEvent) => {
        if (e.key === 'Escape') {
          e.preventDefault();
          onClose();
          return;
        }
        if (e.key === 'Tab' && panelRef.current) {
          const focusables = Array.from(
            panelRef.current.querySelectorAll<HTMLElement>(
              'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
            )
          ).filter((el) => el.offsetParent !== null || el === document.activeElement);
          if (focusables.length === 0) {
            e.preventDefault();
            panelRef.current.focus();
            return;
          }
          const first = focusables[0];
          const last = focusables[focusables.length - 1];
          if (e.shiftKey && (document.activeElement === first || document.activeElement === panelRef.current)) {
            e.preventDefault();
            last.focus();
          } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        }
      };
      window.addEventListener('keydown', onKey, { capture: true });
      return () => {
        clearTimeout(timer);
        window.removeEventListener('keydown', onKey, { capture: true });
      };
    } else if (previousFocusRef.current) {
      previousFocusRef.current.focus();
      previousFocusRef.current = null;
    }
    return undefined;
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-end md:items-center md:justify-end bg-black/50 w-full max-w-[100vw] overflow-hidden"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className="w-full max-w-[100vw] min-w-0 box-border max-h-[85vh] md:h-full md:max-h-full md:max-w-md overflow-y-auto overflow-x-hidden rounded-t-[var(--ap-radius-lg)] md:rounded-t-none md:rounded-l-[var(--ap-radius-lg)] border-t md:border-l border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] p-4 sm:p-5 shadow-[var(--ap-shadow-elevated)] space-y-4 outline-none"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-2.5 min-w-0">
          <div className="min-w-0 flex-1">
            <h2 className="text-base font-bold text-[var(--ap-text-primary)] break-words [overflow-wrap:anywhere]">{title}</h2>
            {subtitle ? (
              <p className="text-xs text-[var(--ap-text-muted)] mt-0.5 break-words [overflow-wrap:anywhere]">
                {subtitle}
              </p>
            ) : null}
          </div>
          <IconButton ariaLabel="Close sheet" onClick={onClose} className="shrink-0">
            <X size={18} />
          </IconButton>
        </div>
        <div className="min-w-0 w-full max-w-full">{children}</div>
      </div>
    </div>
  );
};
