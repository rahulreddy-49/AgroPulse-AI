import axios from 'axios';
import api, { API_BASE_URL, API_CONFIG_ERROR } from './service';

export type AgroPulseRole =
  | 'FARMER'
  | 'TRADER'
  | 'FPO'
  | 'AGRICULTURAL_BUSINESS'
  | 'RESEARCHER'
  | 'AGRICULTURAL_ADVISOR'
  | 'PLATFORM_ADMIN';

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  role: AgroPulseRole;
  account_status: 'ACTIVE' | 'DEACTIVATED' | 'SUSPENDED';
  permissions: string[];
  consent_accepted_at?: string | null;
  last_login_at?: string | null;
  created_at: string;
}

export interface AuthSessionPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  csrf_token: string;
  user: AuthUser;
}

export interface WorkspacePreferences {
  user_id: string;
  theme: 'system' | 'light' | 'dark';
  preferred_language: string;
  default_country_iso2: string;
  default_state: string;
  default_district: string;
  default_market_id: string;
  dashboard_layout: 'standard' | 'compact';
  updated_at?: string | null;
}

// Strict security policy: access & CSRF tokens stay strictly in memory (never localStorage)
let inMemoryAccessToken: string | null = null;
let inMemoryCsrfToken: string | null = null;

export function setInMemoryAuthTokens(accessToken: string | null, csrfToken?: string | null): void {
  inMemoryAccessToken = accessToken ? accessToken.trim() : null;
  if (csrfToken !== undefined) {
    inMemoryCsrfToken = csrfToken ? csrfToken.trim() : null;
  }
}

export function getInMemoryAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function readCsrfCookie(): string {
  if (inMemoryCsrfToken) return inMemoryCsrfToken;
  if (typeof document === 'undefined') return '';
  const match = document.cookie.match(/(?:^|;\s*)agropulse_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

/**
 * Resolve same-origin URL prefix for cookie-backed auth calls (`login`, `refresh`, `logout`)
 * so Vite dev proxy (`/auth`) and Nginx prod (`/api/auth`) keep cookies same-origin
 * without loosening backend `CORSMiddleware(allow_credentials=False)`.
 */
export function resolveAuthBaseUrl(): string {
  if (
    !import.meta.env.PROD &&
    typeof window !== 'undefined' &&
    API_BASE_URL.startsWith('http://localhost:8000')
  ) {
    return '';
  }
  return API_BASE_URL;
}

const authHttp = axios.create({
  headers: { 'Content-Type': 'application/json' },
  timeout: 15000,
  withCredentials: true,
});

authHttp.interceptors.request.use((config) => {
  if (API_CONFIG_ERROR) {
    return Promise.reject(new Error(API_CONFIG_ERROR));
  }
  config.baseURL = resolveAuthBaseUrl();
  if (inMemoryAccessToken) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  return config;
});

// Ensure general API requests also carry in-memory Bearer token without using localStorage
api.interceptors.request.use((config) => {
  if (inMemoryAccessToken) {
    config.headers = config.headers || {};
    if (!config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
    }
  }
  return config;
});

export async function registerFarmerAccount(input: {
  email: string;
  password: string;
  display_name: string;
  accept_consent: boolean;
}): Promise<AuthUser> {
  const { data } = await authHttp.post<AuthUser>('/auth/register', input);
  return data;
}

export async function loginAccount(input: {
  email: string;
  password: string;
}): Promise<AuthSessionPayload> {
  const { data } = await authHttp.post<AuthSessionPayload>('/auth/login', input);
  setInMemoryAuthTokens(data.access_token, data.csrf_token);
  return data;
}

export async function refreshAuthSession(): Promise<AuthSessionPayload> {
  const csrf = readCsrfCookie();
  const { data } = await authHttp.post<AuthSessionPayload>(
    '/auth/refresh',
    {},
    { headers: csrf ? { 'X-CSRF-Token': csrf } : {} }
  );
  setInMemoryAuthTokens(data.access_token, data.csrf_token);
  return data;
}

export async function logoutAccount(): Promise<void> {
  try {
    const csrf = readCsrfCookie();
    await authHttp.post('/auth/logout', {}, { headers: csrf ? { 'X-CSRF-Token': csrf } : {} });
  } finally {
    setInMemoryAuthTokens(null, null);
  }
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  const { data } = await authHttp.get<AuthUser>('/auth/me');
  return data;
}

export async function changeOwnPassword(input: {
  current_password: string;
  new_password: string;
}): Promise<void> {
  await authHttp.post('/auth/change-password', input);
  setInMemoryAuthTokens(null, null);
}

export async function requestPasswordResetNotice(email: string): Promise<{ status: string; detail: string }> {
  const { data } = await authHttp.post('/auth/password-reset-request', { email });
  return data;
}

export async function fetchWorkspacePreferences(): Promise<WorkspacePreferences> {
  const { data } = await authHttp.get<WorkspacePreferences>('/workspace/preferences');
  return data;
}

export async function updateWorkspacePreferences(
  updates: Partial<Omit<WorkspacePreferences, 'user_id' | 'updated_at'>>
): Promise<WorkspacePreferences> {
  const { data } = await authHttp.put<WorkspacePreferences>('/workspace/preferences', updates);
  return data;
}
