import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  fetchCurrentUser,
  fetchWorkspacePreferences,
  loginAccount,
  logoutAccount,
  refreshAuthSession,
  registerFarmerAccount,
  setInMemoryAuthTokens,
  type AuthUser,
} from '../api/authService';
import { useTheme } from './ThemeContext';

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated' | 'expired' | 'error';

interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  error: string | null;
  isAuthenticated: boolean;
  isAdmin: boolean;
  hasPermission: (permission: string) => boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  register: (email: string, password: string, displayName: string, acceptConsent: boolean) => Promise<AuthUser>;
  logout: () => Promise<void>;
  restoreSession: () => Promise<boolean>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue>({
  status: 'unauthenticated',
  user: null,
  error: null,
  isAuthenticated: false,
  isAdmin: false,
  hasPermission: () => false,
  login: async () => {
    throw new Error('AuthProvider not mounted');
  },
  register: async () => {
    throw new Error('AuthProvider not mounted');
  },
  logout: async () => {},
  restoreSession: async () => false,
  clearError: () => {},
});

export function extractApiErrorMessage(err: unknown, fallback: string): string {
  const anyErr = err as { response?: { data?: { detail?: unknown; message?: string } }; message?: string };
  const detail = anyErr?.response?.data?.detail ?? anyErr?.response?.data?.message;
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d: any) => d?.msg || JSON.stringify(d)).join('; ');
  }
  return anyErr?.message || fallback;
}

export const AuthProvider: React.FC<{
  children: React.ReactNode;
  skipInitialRestore?: boolean;
}> = ({ children, skipInitialRestore = false }) => {
  const [status, setStatus] = useState<AuthStatus>(skipInitialRestore ? 'unauthenticated' : 'loading');
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);
  const didAttemptInitialRestoreRef = useRef(false);
  const { setTheme } = useTheme();

  const applyAuthenticatedUser = useCallback(
    async (nextUser: AuthUser) => {
      setUser(nextUser);
      setStatus('authenticated');
      setError(null);
      try {
        const prefs = await fetchWorkspacePreferences();
        if (prefs.theme === 'light' || prefs.theme === 'dark') {
          setTheme(prefs.theme);
        }
      } catch {
        // Workspace preference sync failure must never break login/session
      }
    },
    [setTheme]
  );

  const restoreSession = useCallback(async (): Promise<boolean> => {
    setStatus('loading');
    try {
      const refreshed = await refreshAuthSession();
      await applyAuthenticatedUser(refreshed.user);
      return true;
    } catch {
      try {
        const me = await fetchCurrentUser();
        await applyAuthenticatedUser(me);
        return true;
      } catch {
        setInMemoryAuthTokens(null, null);
        setUser(null);
        setStatus('unauthenticated');
        return false;
      }
    }
  }, [applyAuthenticatedUser]);

  useEffect(() => {
    if (skipInitialRestore || didAttemptInitialRestoreRef.current) return;
    didAttemptInitialRestoreRef.current = true;
    void restoreSession();
  }, [skipInitialRestore, restoreSession]);

  const login = useCallback(
    async (email: string, password: string): Promise<AuthUser> => {
      setError(null);
      try {
        const session = await loginAccount({ email, password });
        await applyAuthenticatedUser(session.user);
        return session.user;
      } catch (err) {
        const msg = extractApiErrorMessage(err, 'Login failed. Verify your email and password.');
        setError(msg);
        setStatus('error');
        throw err;
      }
    },
    [applyAuthenticatedUser]
  );

  const register = useCallback(
    async (email: string, password: string, displayName: string, acceptConsent: boolean): Promise<AuthUser> => {
      setError(null);
      try {
        return await registerFarmerAccount({
          email,
          password,
          display_name: displayName,
          accept_consent: acceptConsent,
        });
      } catch (err) {
        const msg = extractApiErrorMessage(err, 'Registration failed.');
        setError(msg);
        throw err;
      }
    },
    []
  );

  const logout = useCallback(async () => {
    try {
      await logoutAccount();
    } finally {
      setUser(null);
      setError(null);
      setStatus('unauthenticated');
    }
  }, []);

  const hasPermission = useCallback(
    (permission: string): boolean => {
      if (!user || !Array.isArray(user.permissions)) return false;
      return user.permissions.includes(permission);
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        error,
        isAuthenticated: status === 'authenticated' && user !== null,
        isAdmin: Boolean(user && user.role === 'PLATFORM_ADMIN'),
        hasPermission,
        login,
        register,
        logout,
        restoreSession,
        clearError: () => setError(null),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}
