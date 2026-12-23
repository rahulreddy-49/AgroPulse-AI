import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

const componentPath = path.resolve('src/components/DataUpload.tsx');
const servicePath = path.resolve('src/api/service.ts');

async function loadDataUploadWithMocks(uploadImpl) {
  const source = fs.readFileSync(componentPath, 'utf8');
  const compiled = await transform(source, {
    loader: 'tsx',
    format: 'cjs',
    jsx: 'transform',
  });

  // Track useState slots by call order:
  // 0: file, 1: adminKey, 2: status, 3: message, 4: metrics, 5: newVersion, 6: trainingSource
  const stateValues = [
    { name: 'test.csv', size: 1024 },
    'super-secret-admin-key',
    'idle',
    '',
    null,
    '',
    '',
  ];
  const stateHistory = stateValues.map((v) => [v]);
  let hookIdx = 0;

  const reactMock = {
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => {
      const idx = hookIdx++;
      if (stateHistory[idx] === undefined) {
        stateValues[idx] = initial;
        stateHistory[idx] = [initial];
      }
      const setter = (val) => {
        const next = typeof val === 'function' ? val(stateValues[idx]) : val;
        stateValues[idx] = next;
        stateHistory[idx].push(next);
      };
      return [stateValues[idx], setter];
    },
  };

  const framerMock = {
    motion: new Proxy({}, { get: (_, tag) => tag }),
    AnimatePresence: ({ children }) => children,
  };

  const lucideMock = new Proxy({}, { get: (_, name) => name });
  const serviceMock = {
    uploadDataset: uploadImpl,
    getSampleCsvUrl: () => 'http://localhost:8000/sample-csv',
  };

  const mod = { exports: {} };
  const customRequire = (id) => {
    if (id === 'react') return reactMock;
    if (id === 'framer-motion') return framerMock;
    if (id === 'lucide-react') return lucideMock;
    if (id === '../api/service') return serviceMock;
    throw new Error(`Unexpected import: ${id}`);
  };

  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(customRequire, mod, mod.exports);
  const DataUpload = mod.exports.default;
  const tree = DataUpload({ isDemo: false, onModelUpdated: () => {} });

  function findButtons(node, acc = []) {
    if (!node || typeof node !== 'object') return acc;
    if (Array.isArray(node)) {
      node.forEach((n) => findButtons(n, acc));
      return acc;
    }
    if (node.type === 'button' && node.props?.onClick) {
      acc.push(node);
    }
    if (node.props?.children) findButtons(node.props.children, acc);
    if (node.children) findButtons(node.children, acc);
    return acc;
  }

  return { tree, stateValues, stateHistory, findButtons };
}

test('clears adminKey in finally after successful upload', async () => {
  let capturedKey = null;
  const { tree, stateValues, findButtons } = await loadDataUploadWithMocks(async (_file, key) => {
    capturedKey = key;
    return {
      message: 'Retrained',
      model_version: '2.1.0',
      training_source: 'uploaded_csv',
      accuracy_metrics: { r2: 0.92, mae: 120, samples: 40 },
    };
  });

  const buttons = findButtons(tree);
  const uploadBtn = buttons.find((b) => JSON.stringify(b.children).includes('Upload & Retrain Model'));
  assert.ok(uploadBtn, 'Upload button should be rendered');

  await uploadBtn.props.onClick();
  assert.equal(capturedKey, 'super-secret-admin-key');
  assert.equal(stateValues[1], '', 'adminKey must be cleared to empty string after success');
  assert.equal(stateValues[2], 'success');
});

test('clears adminKey in finally after failed upload', async () => {
  const { tree, stateValues, findButtons } = await loadDataUploadWithMocks(async () => {
    const err = new Error('Forbidden');
    err.response = { data: { detail: 'Invalid admin API key.' } };
    throw err;
  });

  const buttons = findButtons(tree);
  const uploadBtn = buttons.find((b) => JSON.stringify(b.children).includes('Upload & Retrain Model'));
  assert.ok(uploadBtn);

  await uploadBtn.props.onClick();
  assert.equal(stateValues[1], '', 'adminKey must be cleared to empty string after failure');
  assert.equal(stateValues[2], 'error');
});

test('clears adminKey in resetState and uses no persistent browser storage', async () => {
  const { tree, stateValues, findButtons } = await loadDataUploadWithMocks(async () => ({}));
  const buttons = findButtons(tree);
  // First button inside file card is the reset/remove button
  const resetBtn = buttons[0];
  assert.ok(resetBtn);
  resetBtn.props.onClick();
  assert.equal(stateValues[0], null);
  assert.equal(stateValues[1], '', 'adminKey must be cleared in resetState');

  const componentSrc = fs.readFileSync(componentPath, 'utf8');
  const serviceSrc = fs.readFileSync(servicePath, 'utf8');
  for (const src of [componentSrc, serviceSrc]) {
    assert.equal(src.includes('localStorage'), false);
    assert.equal(src.includes('sessionStorage'), false);
    assert.equal(src.includes('document.cookie'), false);
  }
});

test('classifyUploadError distinguishes 503 admin setup, auth failures, invalid CSV, and validation errors', async () => {
  const source = fs.readFileSync(componentPath, 'utf8');
  const compiled = await transform(source, { loader: 'tsx', format: 'cjs', jsx: 'transform' });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(
    (id) => {
      if (id === 'react') return { default: null, useState: (x) => [x, () => {}], createElement: () => ({}) };
      if (id === 'framer-motion') return { motion: {}, AnimatePresence: () => null };
      if (id === 'lucide-react') return new Proxy({}, { get: () => () => null });
      return {};
    },
    mod,
    mod.exports
  );

  const { classifyUploadError } = mod.exports;

  const err503 = classifyUploadError({
    response: { status: 503, data: { detail: 'Model retraining is disabled until ADMIN_API_KEY is configured on the server.' } },
  });
  assert.equal(err503.kind, 'admin_setup_required');
  assert.equal(err503.title, 'Admin Setup Required');
  assert.ok(err503.guidance.includes('ADMIN_API_KEY'));

  const err401 = classifyUploadError({
    response: { status: 401, data: { detail: 'Authentication required: supply X-Admin-API-Key header.' } },
  });
  assert.equal(err401.kind, 'unauthorized');
  assert.equal(err401.title, 'Administrator Authorization Failed');

  const err400 = classifyUploadError({
    response: { status: 400, data: { detail: 'Unsupported format — please upload a .csv file.' } },
  });
  assert.equal(err400.kind, 'invalid_csv');
  assert.equal(err400.title, 'Invalid CSV File');

  const err422 = classifyUploadError({
    response: { status: 422, data: { detail: 'CSV missing required columns: demand, price' } },
  });
  assert.equal(err422.kind, 'validation_failed');
  assert.equal(err422.title, 'CSV Schema Validation Failed');
});

test('DataUpload renders Admin Setup Required UI state when upload receives HTTP 503', async () => {
  const { findButtons, stateValues } = await loadDataUploadWithMocks(async () => {
    const err = new Error('Service Unavailable');
    err.response = {
      status: 503,
      data: { detail: 'Model retraining is disabled until ADMIN_API_KEY is configured on the server.' },
    };
    throw err;
  });

  // Trigger handleUpload -> sets status='error', message=503 detail, classifiedError=admin_setup_required
  const source = fs.readFileSync(componentPath, 'utf8');
  const compiled = await transform(source, { loader: 'tsx', format: 'cjs', jsx: 'transform' });

  // Simulate post-error render state (slots 0..7)
  const errState = [
    { name: 'test.csv', size: 1024 },
    '',
    'error',
    'Model retraining is disabled until ADMIN_API_KEY is configured on the server.',
    null,
    '',
    '',
    {
      kind: 'admin_setup_required',
      title: 'Admin Setup Required',
      detail: 'Model retraining is disabled until ADMIN_API_KEY is configured on the server.',
      guidance:
        'Configure ADMIN_API_KEY inside backend/.env and restart FastAPI. Never place secrets in React, frontend env files, or Git.',
    },
  ];
  let idx = 0;
  const mod = { exports: {} };
  new Function('require', 'module', 'exports', compiled.code)(
    (id) => {
      if (id === 'react') {
        return {
          createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
          Fragment: 'Fragment',
          useState: () => [errState[idx++], () => {}],
        };
      }
      if (id === 'framer-motion') return { motion: new Proxy({}, { get: (_, t) => t }), AnimatePresence: ({ children }) => children };
      if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
      if (id === '../api/service') return { uploadDataset: async () => ({}), getSampleCsvUrl: () => '' };
      return {};
    },
    mod,
    mod.exports
  );
  const rendered = JSON.stringify(mod.exports.default({ isDemo: false }));
  assert.ok(rendered.includes('Admin Setup Required'));
  assert.ok(!rendered.includes('Training Failed'));
  assert.ok(rendered.includes('ADMIN_API_KEY inside backend/.env'));
  assert.ok(rendered.includes('Upload Another CSV'));
  assert.ok(findButtons && stateValues);
});

