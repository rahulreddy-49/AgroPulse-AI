import React from 'react';
import { Search, X } from 'lucide-react';
import { IconButton } from './Button';

export interface TabBarItem {
  id: string;
  label: string;
  count?: number | string;
  icon?: React.ReactNode;
}

export interface TabBarProps {
  items: TabBarItem[];
  activeId: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
  className?: string;
}

/**
 * Shared pill-style TabBar supporting Light/Dark high contrast and >=44px touch targets.
 */
export const TabBar: React.FC<TabBarProps> = ({
  items,
  activeId,
  onChange,
  ariaLabel = 'Section tabs',
  className = '',
}) => {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`flex flex-wrap w-full sm:inline-flex sm:w-auto max-w-full items-center gap-1.5 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-1 ${className}`}
    >
      {items.map((item) => {
        const selected = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(item.id)}
            className={`min-h-[44px] min-w-0 max-w-full inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
              selected
                ? 'bg-[var(--ap-bg-surface)] text-[var(--ap-accent-teal)] shadow-[var(--ap-shadow-card)] border border-[var(--ap-status-success-border)]'
                : 'text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)] border border-transparent'
            }`}
          >
            {item.icon ? <span className="shrink-0">{item.icon}</span> : null}
            <span className="min-w-0 whitespace-normal sm:whitespace-nowrap text-left leading-snug">{item.label}</span>
            {item.count !== undefined ? (
              <span className="ap-font-mono rounded-full bg-[var(--ap-bg-subtle)] px-1.5 py-0.5 text-[10px] font-bold text-[var(--ap-text-muted)]">
                {item.count}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
};

export interface FilterBarProps {
  searchValue?: string;
  onSearchChange?: (next: string) => void;
  searchPlaceholder?: string;
  searchLabel?: string;
  children?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}

/**
 * Shared responsive search + filter control strip wrapping cleanly down to 320px viewports.
 */
export const FilterBar: React.FC<FilterBarProps> = ({
  searchValue,
  onSearchChange,
  searchPlaceholder = 'Filter items...',
  searchLabel = 'Filter search',
  children,
  actions,
  className = '',
}) => {
  return (
    <div
      className={`min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 flex flex-wrap items-center gap-2.5 shadow-[var(--ap-shadow-card)] ${className}`}
    >
      {onSearchChange !== undefined ? (
        <div className="relative flex-1 min-w-[min(100%,14rem)]">
          <Search
            size={15}
            aria-hidden="true"
            className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ap-text-muted)] pointer-events-none"
          />
          <input
            type="search"
            aria-label={searchLabel}
            value={searchValue ?? ''}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={searchPlaceholder}
            className="w-full min-h-[44px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] pl-9 pr-10 py-2 text-base sm:text-sm text-[var(--ap-text-primary)] placeholder:text-[var(--ap-text-muted)]"
          />
          {searchValue ? (
            <IconButton
              ariaLabel="Clear filter search"
              variant="subtle"
              onClick={() => onSearchChange('')}
              className="absolute right-1 top-1/2 -translate-y-1/2 !min-w-[34px] !min-h-[34px] !border-0 !bg-transparent"
            >
              <X size={14} />
            </IconButton>
          ) : null}
        </div>
      ) : null}

      {children ? <div className="flex flex-wrap items-center gap-2 min-w-0 w-full sm:w-auto max-w-full">{children}</div> : null}
      {actions ? <div className="flex flex-wrap items-center gap-2 ml-auto min-w-0">{actions}</div> : null}
    </div>
  );
};
