import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ExperienceShellMode } from '../config/navigation';

export const SHELL_STORAGE_KEY = 'agropulse.shell_mode';

export function resolveInitialShellMode(options?: {
  search?: string | null;
  storedValue?: string | null;
}): ExperienceShellMode {
  const rawSearch =
    options?.search ?? (typeof window !== 'undefined' ? window.location.search : '');
  if (rawSearch) {
    try {
      const params = new URLSearchParams(rawSearch);
      const q = params.get('shell');
      if (q === 'mobile_app' || q === 'web') {
        return q;
      }
    } catch {
      // Ignore invalid query strings
    }
  }

  if (options?.storedValue === 'mobile_app' || options?.storedValue === 'web') {
    return options.storedValue;
  }

  if (typeof window !== 'undefined') {
    try {
      const saved = window.localStorage?.getItem(SHELL_STORAGE_KEY);
      if (saved === 'mobile_app' || saved === 'web') {
        return saved;
      }
    } catch {
      // Ignore storage access restrictions
    }
  }

  return 'web';
}

interface ShellContextValue {
  shellMode: ExperienceShellMode;
  isMobileAppShell: boolean;
  setShellMode: (mode: ExperienceShellMode) => void;
  toggleShellMode: () => void;
}

const ShellContext = createContext<ShellContextValue>({
  shellMode: 'web',
  isMobileAppShell: false,
  setShellMode: () => {},
  toggleShellMode: () => {},
});

/**
 * Persists and exposes the active AgroPulse-AI presentation shell ('web' vs 'mobile_app').
 * Both shells share identical routes, RBAC checks, and live API state.
 */
export const ShellProvider: React.FC<{
  children: React.ReactNode;
  initialMode?: ExperienceShellMode;
}> = ({ children, initialMode }) => {
  const [shellMode, setShellModeState] = useState<ExperienceShellMode>(
    () => initialMode ?? resolveInitialShellMode()
  );

  useEffect(() => {
    try {
      window.localStorage?.setItem(SHELL_STORAGE_KEY, shellMode);
    } catch {
      // Ignore storage write restrictions
    }
  }, [shellMode]);

  const setShellMode = useCallback((mode: ExperienceShellMode) => {
    setShellModeState(mode);
  }, []);

  const toggleShellMode = useCallback(() => {
    setShellModeState((prev) => (prev === 'mobile_app' ? 'web' : 'mobile_app'));
  }, []);

  return (
    <ShellContext.Provider
      value={{
        shellMode,
        isMobileAppShell: shellMode === 'mobile_app',
        setShellMode,
        toggleShellMode,
      }}
    >
      {children}
    </ShellContext.Provider>
  );
};

export function useShell(): ShellContextValue {
  return useContext(ShellContext);
}
