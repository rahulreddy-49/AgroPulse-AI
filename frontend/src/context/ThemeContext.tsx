import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';

export type ThemeMode = 'light' | 'dark';

export const THEME_STORAGE_KEY = 'agropulse.theme';

export function resolveInitialTheme(options?: {
  storedValue?: string | null;
  systemPrefersDark?: boolean | null;
}): ThemeMode {
  if (options?.storedValue === 'light' || options?.storedValue === 'dark') {
    return options.storedValue;
  }

  if (typeof window !== 'undefined') {
    try {
      const saved = window.localStorage?.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') {
        return saved;
      }
    } catch {
      // Ignore storage access restrictions
    }

    if (typeof window.matchMedia === 'function') {
      try {
        return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
      } catch {
        // Fallback below
      }
    }
  }

  if (typeof options?.systemPrefersDark === 'boolean') {
    return options.systemPrefersDark ? 'dark' : 'light';
  }

  return 'light';
}

export function applyThemeToDocument(mode: ThemeMode): void {
  if (typeof document === 'undefined' || !document.documentElement) return;
  if (mode === 'dark') {
    document.documentElement.classList.add('dark');
  } else {
    document.documentElement.classList.remove('dark');
  }
}

interface ThemeContextValue {
  theme: ThemeMode;
  isDarkMode: boolean;
  setTheme: (next: ThemeMode) => void;
  toggleDarkMode: () => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: 'light',
  isDarkMode: false,
  setTheme: () => {},
  toggleDarkMode: () => {},
});

export const ThemeProvider: React.FC<{
  children: React.ReactNode;
  initialTheme?: ThemeMode;
}> = ({ children, initialTheme }) => {
  const [theme, setThemeState] = useState<ThemeMode>(() => initialTheme ?? resolveInitialTheme());

  useEffect(() => {
    applyThemeToDocument(theme);
    try {
      window.localStorage?.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage write restriction
    }
  }, [theme]);

  const setTheme = useCallback((next: ThemeMode) => {
    setThemeState(next);
  }, []);

  const toggleDarkMode = useCallback(() => {
    setThemeState((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  return (
    <ThemeContext.Provider
      value={{
        theme,
        isDarkMode: theme === 'dark',
        setTheme,
        toggleDarkMode,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
};

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
