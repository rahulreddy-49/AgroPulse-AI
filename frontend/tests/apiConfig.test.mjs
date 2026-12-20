import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

async function compileTsModule(relPath) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: 'ts',
    format: 'cjs',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(() => ({}), mod, mod.exports);
  return mod.exports;
}

test('resolveApiConfig handles dev default, production URL validation, loopback blocking, and secret redaction', async () => {
  const { resolveApiConfig } = await compileTsModule('src/utils/apiConfig.ts');

  // 1. Development default behavior
  const devDefault = resolveApiConfig({
    viteApiUrl: undefined,
    isProd: false,
    devFallbackUrl: 'http://localhost:8000/',
  });
  assert.equal(devDefault.ok, true);
  assert.equal(devDefault.mode, 'dev_default');
  assert.equal(devDefault.baseUrl, 'http://localhost:8000');

  // 2. Production with valid API URL
  const prodValid = resolveApiConfig({
    viteApiUrl: 'https://api.agropulse.example.com/',
    isProd: true,
  });
  assert.equal(prodValid.ok, true);
  assert.equal(prodValid.mode, 'explicit');
  assert.equal(prodValid.baseUrl, 'https://api.agropulse.example.com');

  // 3. Production with missing API URL fails safely without localhost fallback
  const prodMissing = resolveApiConfig({
    viteApiUrl: '',
    isProd: true,
    devFallbackUrl: 'http://localhost:8000',
  });
  assert.equal(prodMissing.ok, false);
  assert.equal(prodMissing.baseUrl, '');
  assert.ok(prodMissing.error.includes('VITE_API_URL must be explicitly set'));

  // 3b. Documented same-origin proxy opt-in works in production
  const prodProxy = resolveApiConfig({
    viteApiUrl: '',
    isProd: true,
    allowSameOriginProxy: true,
  });
  assert.equal(prodProxy.ok, true);
  assert.equal(prodProxy.mode, 'same_origin_proxy');
  assert.equal(prodProxy.baseUrl, '');

  // 4. Invalid URL format & disallowed protocol
  const badUrl = resolveApiConfig({ viteApiUrl: 'not-a-valid-url', isProd: true });
  assert.equal(badUrl.ok, false);
  assert.ok(badUrl.error.includes('valid http:// or https://'));

  const badProto = resolveApiConfig({ viteApiUrl: 'ftp://api.example.com', isProd: true });
  assert.equal(badProto.ok, false);
  assert.ok(badProto.error.includes('only http:// and https://'));

  // 5. Localhost / loopback URL accidentally supplied to production
  for (const loopUrl of ['http://localhost:8000', 'https://127.0.0.1:8000', 'http://[::1]:8000']) {
    const loopRes = resolveApiConfig({ viteApiUrl: loopUrl, isProd: true });
    assert.equal(loopRes.ok, false);
    assert.equal(loopRes.baseUrl, '');
    assert.ok(loopRes.error.includes('disallowed'));
  }

  // 6. Credentials or query secrets rejected cleanly WITHOUT leaking secret values in error text
  const credUrl = resolveApiConfig({
    viteApiUrl: 'https://user:super_secret_token_123@api.example.com/?api_key=secret_key_xyz',
    isProd: true,
  });
  assert.equal(credUrl.ok, false);
  assert.ok(!credUrl.error.includes('super_secret_token_123'));
  assert.ok(!credUrl.error.includes('secret_key_xyz'));
  assert.ok(credUrl.error.includes('disallowed'));
});
