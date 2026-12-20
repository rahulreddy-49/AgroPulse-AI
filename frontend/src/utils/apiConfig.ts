export interface ApiConfigInput {
  viteApiUrl?: string;
  isProd: boolean;
  allowSameOriginProxy?: boolean;
  devFallbackUrl?: string;
}

export interface ApiConfigResult {
  ok: boolean;
  baseUrl: string;
  error: string | null;
  mode: 'explicit' | 'dev_default' | 'same_origin_proxy' | 'invalid';
}

const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '::1', '[::1]', '0.0.0.0']);

function redactUrlForError(raw: string): string {
  try {
    const parsed = new URL(raw);
    return `${parsed.protocol}//${parsed.host}`;
  } catch {
    return '[invalid-url]';
  }
}

export function resolveApiConfig(input: ApiConfigInput): ApiConfigResult {
  const raw = (input.viteApiUrl ?? '').trim();

  if (!raw) {
    if (input.isProd) {
      if (input.allowSameOriginProxy) {
        return { ok: true, baseUrl: '', error: null, mode: 'same_origin_proxy' };
      }
      return {
        ok: false,
        baseUrl: '',
        error:
          'Production configuration error: VITE_API_URL must be explicitly set for production builds (localhost fallback is disabled).',
        mode: 'invalid',
      };
    }

    const fallback = (input.devFallbackUrl ?? '').trim();
    if (!fallback) {
      return {
        ok: false,
        baseUrl: '',
        error: 'Development API URL configuration is missing.',
        mode: 'invalid',
      };
    }
    return {
      ok: true,
      baseUrl: fallback.replace(/\/+$/, ''),
      error: null,
      mode: 'dev_default',
    };
  }

  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    return {
      ok: false,
      baseUrl: '',
      error: 'Invalid VITE_API_URL: must be a valid http:// or https:// URL.',
      mode: 'invalid',
    };
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return {
      ok: false,
      baseUrl: '',
      error: 'Invalid VITE_API_URL protocol: only http:// and https:// are permitted.',
      mode: 'invalid',
    };
  }

  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    return {
      ok: false,
      baseUrl: '',
      error:
        'Invalid VITE_API_URL: embedded credentials, query parameters, and URL fragments are disallowed.',
      mode: 'invalid',
    };
  }

  const hostLower = parsed.hostname.toLowerCase();
  if (input.isProd && LOOPBACK_HOSTS.has(hostLower)) {
    return {
      ok: false,
      baseUrl: '',
      error: `Production configuration error: loopback host (${redactUrlForError(raw)}) is disallowed for VITE_API_URL in production builds.`,
      mode: 'invalid',
    };
  }

  const cleanedPath = parsed.pathname === '/' ? '' : parsed.pathname.replace(/\/+$/, '');
  return {
    ok: true,
    baseUrl: `${parsed.protocol}//${parsed.host}${cleanedPath}`,
    error: null,
    mode: 'explicit',
  };
}
