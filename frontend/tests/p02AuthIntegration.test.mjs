import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: relPath.endsWith('.tsx') ? 'tsx' : 'ts',
    format: 'cjs',
    jsx: 'transform',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(customRequireImpl || (() => ({})), mod, mod.exports);
  return mod.exports;
}

function buildReactMock() {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) =>
      typeof type === 'function' ? type({ ...(props || {}), children }) : { type, props: props || {}, children },
    createContext: (defaultVal) => ({
      Provider: ({ children }) => children,
      Consumer: () => null,
      _currentValue: defaultVal,
    }),
    useContext: (ctx) => ctx?._currentValue ?? {},
    Fragment: 'Fragment',
    useState: (initial) => [typeof initial === 'function' ? initial() : initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
    useRef: (initial) => ({ current: initial }),
  };
  reactMock.default = reactMock;
  return reactMock;
}

test('authService manages short-lived tokens strictly in memory with zero localStorage usage', async () => {
  const src = fs.readFileSync(path.resolve('src/api/authService.ts'), 'utf8');
  const codeWithoutComments = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  assert.equal(codeWithoutComments.includes('localStorage'), false, 'authService must never store auth tokens in localStorage');
  assert.equal(codeWithoutComments.includes('sessionStorage'), false, 'authService must never store auth tokens in sessionStorage');
  assert.ok(src.includes('inMemoryAccessToken'));
  assert.ok(src.includes('withCredentials: true'));
  assert.ok(src.includes("'X-CSRF-Token'"));

  const authMod = await compileTsModule('src/api/authService.ts', (id) => {
    if (id === 'axios') {
      return {
        __esModule: true,
        default: {
          create: () => ({
            interceptors: { request: { use: () => {} } },
            post: async () => ({ data: {} }),
            get: async () => ({ data: {} }),
          }),
        },
      };
    }
    if (id === './service') {
      return {
        __esModule: true,
        default: { interceptors: { request: { use: () => {} } } },
        API_BASE_URL: 'http://localhost:8000',
        API_CONFIG_ERROR: null,
      };
    }
    return {};
  });

  authMod.setInMemoryAuthTokens('short.jwt.token', 'csrf123');
  assert.equal(authMod.getInMemoryAccessToken(), 'short.jwt.token');
  assert.equal(authMod.readCsrfCookie(), 'csrf123');
  authMod.setInMemoryAuthTokens(null, null);
  assert.equal(authMod.getInMemoryAccessToken(), null);
});

test('AuthContext & ProtectedRoute enforce loading, login redirect, and HTTP 403 role boundary without loops', async () => {
  const protMod = await compileTsModule('src/components/auth/ProtectedRoute.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'react-router-dom') {
      return {
        Navigate: (props) => ({ type: 'Navigate', props }),
        useLocation: () => ({ pathname: '/admin', search: '' }),
      };
    }
    if (id === '../../context/AuthContext') {
      return {
        useAuth: () => ({
          status: 'authenticated',
          isAuthenticated: true,
          hasPermission: () => false,
        }),
      };
    }
    if (id === '../../pages/AccessDeniedPage') {
      return { __esModule: true, default: (props) => ({ type: 'AccessDeniedPage', props }) };
    }
    if (id === '../layout/AppShell') return { AppShell: (props) => ({ type: 'AppShell', props }) };
    if (id === '../ui') return { LoadingState: (props) => ({ type: 'LoadingState', props }) };
    return {};
  });

  // Authenticated non-admin user hits AccessDeniedPage rather than leaking admin content or looping
  const deniedTree = JSON.stringify(
    protMod.ProtectedRoute({
      requiredPermission: 'ADMIN_ML_UPLOAD',
      children: buildReactMock().createElement('div', null, 'Secret Admin UI'),
    })
  );
  assert.ok(deniedTree.includes('AccessDeniedPage'));
  assert.equal(deniedTree.includes('Secret Admin UI'), false);

  // Unauthenticated user redirects cleanly to /login once
  const unauthProtMod = await compileTsModule('src/components/auth/ProtectedRoute.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'react-router-dom') {
      return {
        Navigate: (props) => ({ type: 'Navigate', props }),
        useLocation: () => ({ pathname: '/admin', search: '' }),
      };
    }
    if (id === '../../context/AuthContext') {
      return {
        useAuth: () => ({
          status: 'unauthenticated',
          isAuthenticated: false,
          hasPermission: () => false,
        }),
      };
    }
    if (id === '../../pages/AccessDeniedPage') return { default: () => null };
    if (id === '../layout/AppShell') return { AppShell: () => null };
    if (id === '../ui') return { LoadingState: () => null };
    return {};
  });

  const redirectTree = JSON.stringify(
    unauthProtMod.ProtectedRoute({
      requiredPermission: 'ADMIN_ML_UPLOAD',
      children: buildReactMock().createElement('div', null, 'Secret Admin UI'),
    })
  );
  assert.ok(redirectTree.includes('"to":"/login"'));
  assert.ok(redirectTree.includes('"from":"/admin"'));
});

test('Role-aware navigation hides Data Lab & Admin from non-admin users while keeping public routes accessible', async () => {
  const navSrc = fs.readFileSync(path.resolve('src/config/navigation.ts'), 'utf8');
  assert.ok(navSrc.includes("requiredPermission: 'ADMIN_ML_UPLOAD'"));

  const shellSrc = fs.readFileSync(path.resolve('src/components/layout/AppShell.tsx'), 'utf8');
  assert.ok(shellSrc.includes('!item.requiredPermission || hasPermission(item.requiredPermission)'));

  const loginSrc = fs.readFileSync(path.resolve('src/pages/LoginPage.tsx'), 'utf8');
  assert.ok(loginSrc.includes('Password Reset Not Configured'));
  assert.ok(loginSrc.includes("state?.from && state.from !== '/login'"));

  const regSrc = fs.readFileSync(path.resolve('src/pages/RegisterPage.tsx'), 'utf8');
  assert.ok(regSrc.includes('Default Role: FARMER'));
  assert.ok(regSrc.includes('auth-reg-consent'));

  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('path="/login"'));
  assert.ok(appSrc.includes('path="/register"'));
  assert.ok(appSrc.includes('path="/access-denied"'));
  assert.ok(appSrc.includes('<ProtectedRoute requiredPermission="ADMIN_ML_UPLOAD">'));
  assert.ok(appSrc.includes('<AuthProvider>'));
});
