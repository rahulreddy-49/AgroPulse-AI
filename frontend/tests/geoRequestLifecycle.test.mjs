import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

const localRequire = createRequire(import.meta.url);

async function compileTsModule(relPath, extraRequires = {}) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: relPath.endsWith('.tsx') ? 'tsx' : 'ts',
    format: 'cjs',
    jsx: 'transform',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn((id) => {
    if (Object.prototype.hasOwnProperty.call(extraRequires, id)) {
      return extraRequires[id];
    }
    if (id === 'axios') {
      return localRequire('axios');
    }
    return {};
  }, mod, mod.exports);
  return mod.exports;
}

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeFakeMarket(id, name) {
  return {
    market_id: id,
    market_name: name,
    country_iso2: 'IN',
    admin_level_1: 'Telangana',
    admin_level_2: 'Nizamabad',
    lat: 18.67,
    lng: 78.09,
    coordinate_provenance: 'verified_centroid',
    verification_status: 'verified_official',
  };
}

async function withUnhandledRejectionGuard(fn) {
  const rejections = [];
  const listener = (reason) => rejections.push(reason);
  process.on('unhandledRejection', listener);
  try {
    await fn();
    await new Promise((r) => setImmediate(r));
    assert.equal(rejections.length, 0, `Expected zero unhandled rejections, got: ${rejections.length}`);
  } finally {
    process.off('unhandledRejection', listener);
  }
}

test('isRequestCancellation detects AbortError, CanceledError, axios cancel, and aborted signal without hiding real failures', async () => {
  const mod = await compileTsModule('src/utils/geoRequestLifecycle.ts');
  const axios = localRequire('axios');
  const { isRequestCancellation } = mod;

  assert.equal(isRequestCancellation(new DOMException('Aborted', 'AbortError')), true);
  assert.equal(isRequestCancellation({ name: 'AbortError' }), true);
  assert.equal(isRequestCancellation(new axios.CanceledError('Request canceled')), true);
  assert.equal(isRequestCancellation({ name: 'CanceledError', code: 'ERR_CANCELED' }), true);
  assert.equal(isRequestCancellation({ code: 'ABORTED', isCanceled: true }), true);
  assert.equal(isRequestCancellation(new Error('outer'), null), false);
  assert.equal(isRequestCancellation({ cause: { name: 'AbortError' } }), true);

  const ac = new AbortController();
  assert.equal(isRequestCancellation(new Error('Network Error'), ac.signal), false);
  ac.abort();
  assert.equal(isRequestCancellation(new Error('Socket closed after abort'), ac.signal), true);

  // Genuine network, HTTP, and parse failures MUST remain errors
  assert.equal(isRequestCancellation(new Error('Network Error')), false);
  assert.equal(isRequestCancellation({ message: 'Request failed with status code 500', code: 'ERR_BAD_RESPONSE', response: { status: 500 } }), false);
  assert.equal(isRequestCancellation(new SyntaxError('Unexpected token < in JSON')), false);
});

test('loadGeoCropMarketsAndObservations suppresses AbortError and CanceledError silently while preserving genuine errors', async () => {
  const mod = await compileTsModule('src/utils/geoRequestLifecycle.ts');
  const axios = localRequire('axios');
  const { loadGeoCropMarketsAndObservations } = mod;

  await withUnhandledRejectionGuard(async () => {
    for (const cancelErr of [
      new DOMException('Aborted', 'AbortError'),
      new axios.CanceledError('canceled'),
      { name: 'CanceledError', code: 'ERR_CANCELED' },
    ]) {
      const controller = new AbortController();
      const errors = [];
      let loading = false;
      await loadGeoCropMarketsAndObservations({
        crop: 'Wheat',
        stateFilterOnly: false,
        signal: controller.signal,
        isCurrent: () => !controller.signal.aborted,
        deps: {
          fetchCanonicalCrops: async () => {
            throw cancelErr;
          },
          fetchGeoMarkets: async () => ({ total: 0, limit: 100, offset: 0, items: [] }),
          fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
          filterMarketsWithVerifiedCoords: (x) => x,
        },
        handlers: {
          onStart: () => { loading = true; },
          onSuccess: () => { throw new Error('Should not succeed'); },
          onError: (msg) => errors.push(msg),
          onFinally: () => { loading = false; },
        },
      });
      assert.deepEqual(errors, []);
      assert.equal(loading, false);
    }

    // Genuine network error remains visible
    {
      const controller = new AbortController();
      const errors = [];
      let loading = false;
      await loadGeoCropMarketsAndObservations({
        crop: 'Turmeric',
        stateFilterOnly: false,
        signal: controller.signal,
        isCurrent: () => !controller.signal.aborted,
        deps: {
          fetchCanonicalCrops: async () => ({ total: 1, limit: 15, offset: 0, items: [{ crop_id: 'turmeric', display_name: 'Turmeric', category: 'spice', aliases: [], mapping_status: 'verified', classification: 'raw_crop' }] }),
          fetchGeoMarkets: async () => {
            throw new Error('Network Error');
          },
          fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
          filterMarketsWithVerifiedCoords: (x) => x,
        },
        handlers: {
          onStart: () => { loading = true; },
          onSuccess: () => {},
          onError: (msg) => errors.push(msg),
          onFinally: () => { loading = false; },
        },
      });
      assert.deepEqual(errors, ['Unable to load verified markets for the selected crop.']);
      assert.equal(loading, false);
    }

    // Genuine HTTP 500 error remains visible
    {
      const controller = new AbortController();
      const errors = [];
      await loadGeoCropMarketsAndObservations({
        crop: 'Rice',
        stateFilterOnly: false,
        signal: controller.signal,
        isCurrent: () => !controller.signal.aborted,
        deps: {
          fetchCanonicalCrops: async () => ({ total: 1, limit: 15, offset: 0, items: [{ crop_id: 'rice', display_name: 'Rice', category: 'cereal', aliases: [], mapping_status: 'verified', classification: 'raw_crop' }] }),
          fetchGeoMarkets: async () => {
            throw { message: 'Request failed with status code 500', code: 'ERR_BAD_RESPONSE', response: { status: 500 } };
          },
          fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
          filterMarketsWithVerifiedCoords: (x) => x,
        },
        handlers: {
          onStart: () => {},
          onSuccess: () => {},
          onError: (msg) => errors.push(msg),
          onFinally: () => {},
        },
      });
      assert.deepEqual(errors, ['Unable to load verified markets for the selected crop.']);
    }
  });
});

test('Race condition: rapid crop switch cancels A, preserves loading while B runs, and blocks A rejection/completion from overwriting B', async () => {
  const mod = await compileTsModule('src/utils/geoRequestLifecycle.ts');
  const { loadGeoCropMarketsAndObservations } = mod;

  await withUnhandledRejectionGuard(async () => {
    // Scenario 1: Request A cancelled -> Request B starts -> Request A rejects late -> Request B succeeds
    let activeSeq = 0;
    let mounted = true;
    const state = {
      loading: false,
      error: null,
      resolvedCropId: '',
      markets: [],
    };

    const cropADef = createDeferred();
    const mktBDef = createDeferred();
    let marketCallsForA = 0;

    const seqA = ++activeSeq;
    const ctrlA = new AbortController();
    const pA = loadGeoCropMarketsAndObservations({
      crop: 'Wheat',
      stateFilterOnly: false,
      signal: ctrlA.signal,
      isCurrent: () => mounted && activeSeq === seqA && !ctrlA.signal.aborted,
      deps: {
        fetchCanonicalCrops: () => cropADef.promise,
        fetchGeoMarkets: async () => {
          marketCallsForA += 1;
          return { total: 1, limit: 100, offset: 0, items: [makeFakeMarket('MKT_WHEAT', 'Abohar')] };
        },
        fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
        filterMarketsWithVerifiedCoords: (x) => x,
      },
      handlers: {
        onStart: () => { state.loading = true; state.error = null; },
        onSuccess: ({ resolvedCropId, markets }) => {
          state.resolvedCropId = resolvedCropId;
          state.markets = markets;
        },
        onError: (msg) => { state.error = msg; },
        onFinally: () => { state.loading = false; },
      },
    });

    assert.equal(state.loading, true);

    // User switches crop before A completes
    activeSeq += 1;
    ctrlA.abort();
    const seqB = ++activeSeq;
    const ctrlB = new AbortController();
    const pB = loadGeoCropMarketsAndObservations({
      crop: 'Turmeric',
      stateFilterOnly: false,
      signal: ctrlB.signal,
      isCurrent: () => mounted && activeSeq === seqB && !ctrlB.signal.aborted,
      deps: {
        fetchCanonicalCrops: async () => ({
          total: 1,
          limit: 15,
          offset: 0,
          items: [{ crop_id: 'turmeric', display_name: 'Turmeric', category: 'spice', aliases: [], mapping_status: 'verified', classification: 'raw_crop' }],
        }),
        fetchGeoMarkets: () => mktBDef.promise,
        fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
        filterMarketsWithVerifiedCoords: (x) => x,
      },
      handlers: {
        onStart: () => { state.loading = true; state.error = null; },
        onSuccess: ({ resolvedCropId, markets }) => {
          state.resolvedCropId = resolvedCropId;
          state.markets = markets;
        },
        onError: (msg) => { state.error = msg; },
        onFinally: () => { state.loading = false; },
      },
    });

    // Older Request A rejects with AbortError while B is still pending
    cropADef.reject(new DOMException('The operation was aborted.', 'AbortError'));
    await pA;

    assert.equal(marketCallsForA, 0, 'Aborted Request A must not trigger secondary market fetches');
    assert.equal(state.error, null, 'Cancelled Request A must never surface an error');
    assert.equal(state.loading, true, 'Cancelled Request A must NOT clear loading indicator while Request B is pending');

    // Now Request B completes
    mktBDef.resolve({ total: 1, limit: 100, offset: 0, items: [makeFakeMarket('MKT_TURM', 'Nizamabad')] });
    await pB;

    assert.equal(state.loading, false);
    assert.equal(state.error, null);
    assert.equal(state.resolvedCropId, 'turmeric');
    assert.deepEqual(state.markets.map((m) => m.market_id), ['MKT_TURM']);

    // Scenario 2: Out-of-order late fulfillment where A finishes AFTER B already succeeded
    const mktALate = createDeferred();
    const mktBFast = createDeferred();
    const seq1 = ++activeSeq;
    const ctrl1 = new AbortController();
    const p1 = loadGeoCropMarketsAndObservations({
      crop: 'Wheat',
      stateFilterOnly: false,
      signal: ctrl1.signal,
      isCurrent: () => mounted && activeSeq === seq1 && !ctrl1.signal.aborted,
      deps: {
        fetchCanonicalCrops: async () => ({
          total: 1,
          limit: 15,
          offset: 0,
          items: [{ crop_id: 'wheat', display_name: 'Wheat', category: 'cereal', aliases: [], mapping_status: 'verified', classification: 'raw_crop' }],
        }),
        fetchGeoMarkets: () => mktALate.promise,
        fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
        filterMarketsWithVerifiedCoords: (x) => x,
      },
      handlers: {
        onStart: () => { state.loading = true; state.error = null; },
        onSuccess: ({ resolvedCropId, markets }) => {
          state.resolvedCropId = resolvedCropId;
          state.markets = markets;
        },
        onError: (msg) => { state.error = msg; },
        onFinally: () => { state.loading = false; },
      },
    });

    activeSeq += 1;
    ctrl1.abort();
    const seq2 = ++activeSeq;
    const ctrl2 = new AbortController();
    const p2 = loadGeoCropMarketsAndObservations({
      crop: 'Soybean',
      stateFilterOnly: false,
      signal: ctrl2.signal,
      isCurrent: () => mounted && activeSeq === seq2 && !ctrl2.signal.aborted,
      deps: {
        fetchCanonicalCrops: async () => ({
          total: 1,
          limit: 15,
          offset: 0,
          items: [{ crop_id: 'soybean', display_name: 'Soybean', category: 'oilseed', aliases: [], mapping_status: 'verified', classification: 'raw_crop' }],
        }),
        fetchGeoMarkets: () => mktBFast.promise,
        fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
        filterMarketsWithVerifiedCoords: (x) => x,
      },
      handlers: {
        onStart: () => { state.loading = true; state.error = null; },
        onSuccess: ({ resolvedCropId, markets }) => {
          state.resolvedCropId = resolvedCropId;
          state.markets = markets;
        },
        onError: (msg) => { state.error = msg; },
        onFinally: () => { state.loading = false; },
      },
    });

    mktBFast.resolve({ total: 1, limit: 100, offset: 0, items: [makeFakeMarket('MKT_SOY', 'Indore')] });
    await p2;
    assert.equal(state.resolvedCropId, 'soybean');
    assert.deepEqual(state.markets.map((m) => m.market_id), ['MKT_SOY']);

    // Even if Request 1 ignored AbortSignal and resolved later with Wheat data, it MUST be discarded
    mktALate.resolve({ total: 1, limit: 100, offset: 0, items: [makeFakeMarket('MKT_WHEAT', 'Abohar')] });
    await p1;

    assert.equal(state.resolvedCropId, 'soybean');
    assert.deepEqual(state.markets.map((m) => m.market_id), ['MKT_SOY']);
    assert.equal(state.loading, false);
    assert.equal(state.error, null);
  });
});

test('Unmount cleanup aborts pending crop and NASA weather requests and ignores late settlements', async () => {
  const mod = await compileTsModule('src/utils/geoRequestLifecycle.ts');
  const { loadGeoCropMarketsAndObservations, loadGeoWeatherLayers } = mod;

  await withUnhandledRejectionGuard(async () => {
    let mounted = true;
    const ctrlWeather = new AbortController();
    const ctrlCrop = new AbortController();
    const weatherDef = createDeferred();
    const cropDef = createDeferred();

    let callbacksAfterUnmount = 0;
    const pW = loadGeoWeatherLayers({
      signal: ctrlWeather.signal,
      isCurrent: () => mounted && !ctrlWeather.signal.aborted,
      fetchWeatherDaily: () => weatherDef.promise,
      onSuccess: () => { callbacksAfterUnmount += 1; },
      onError: () => { callbacksAfterUnmount += 1; },
    });

    let seq = 1;
    const pC = loadGeoCropMarketsAndObservations({
      crop: 'Turmeric',
      stateFilterOnly: false,
      signal: ctrlCrop.signal,
      isCurrent: () => mounted && seq === 1 && !ctrlCrop.signal.aborted,
      deps: {
        fetchCanonicalCrops: () => cropDef.promise,
        fetchGeoMarkets: async () => ({ total: 0, limit: 100, offset: 0, items: [] }),
        fetchVerifiedObservations: async () => ({ total: 0, limit: 200, offset: 0, items: [] }),
        filterMarketsWithVerifiedCoords: (x) => x,
      },
      handlers: {
        onStart: () => {},
        onSuccess: () => { callbacksAfterUnmount += 1; },
        onError: () => { callbacksAfterUnmount += 1; },
        onFinally: () => { callbacksAfterUnmount += 1; },
      },
    });

    // Simulate component unmount
    mounted = false;
    seq += 1;
    ctrlWeather.abort();
    ctrlCrop.abort();

    assert.equal(ctrlWeather.signal.aborted, true);
    assert.equal(ctrlCrop.signal.aborted, true);

    weatherDef.reject(new DOMException('Aborted', 'AbortError'));
    cropDef.resolve({ total: 1, limit: 15, offset: 0, items: [] });
    await Promise.all([pW, pC]);

    assert.equal(callbacksAfterUnmount, 0, 'No state updates should run after unmount cleanup');
  });
});

test('GeoIntelligenceMap and GlobalExplorerMap integrate cancellation and stale-request protection cleanly', () => {
  const geoSrc = fs.readFileSync(path.resolve('src/components/GeoIntelligenceMap.tsx'), 'utf8');
  assert.ok(geoSrc.includes('loadGeoCropMarketsAndObservations'));
  assert.ok(geoSrc.includes('loadGeoWeatherLayers'));
  assert.ok(geoSrc.includes('cropRequestSeqRef.current'));
  assert.ok(geoSrc.includes('mountedRef.current'));
  assert.ok(geoSrc.includes('weatherError'));
  assert.ok(geoSrc.includes('cropGeoError'));

  const explorerSrc = fs.readFileSync(path.resolve('src/components/explorer/GlobalExplorerMap.tsx'), 'utf8');
  assert.ok(explorerSrc.includes('isRequestCancellation(err, controller.signal)'));
  assert.ok(explorerSrc.includes('boundRequestSeqRef.current'));
});
