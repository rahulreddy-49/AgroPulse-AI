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

