import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { transform } from 'esbuild';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_ROOT = path.resolve(__dirname, '../src');

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(SRC_ROOT, '..', relPath);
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

test('P5.1 Workstream 1: adminConsoleHelpers maps snapshot statuses and freshness honestly', async () => {
  const helpers = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) => {
    if (id === '../../utils/formatters') {
      return { formatIndianNumber: (n) => String(n) };
    }
    return {};
  });

  assert.equal(helpers.badgeToneForSnapshotStatus('HEALTHY'), 'verified');
  assert.equal(helpers.badgeToneForSnapshotStatus('RUNNING'), 'info');
  assert.equal(helpers.badgeToneForSnapshotStatus('STALE'), 'warning');
  assert.equal(helpers.badgeToneForSnapshotStatus('FAILED'), 'error');
  assert.equal(helpers.badgeToneForSnapshotStatus('NOT_CHECKED'), 'neutral');

  assert.equal(helpers.formatSnapshotFreshness(null), 'Not checked yet');
  assert.equal(helpers.formatSnapshotFreshness({ status: 'NOT_CHECKED' }), 'Not checked yet');
  assert.equal(helpers.formatSnapshotFreshness({ status: 'FAILED' }), 'Failed (re-scan required)');
  assert.equal(helpers.formatSnapshotFreshness({ status: 'RUNNING' }), 'Background scan in progress');
  assert.match(
    helpers.formatSnapshotFreshness({ status: 'STALE', stale: true, age_seconds: 1200, ttl_seconds: 900 }),
    /Stale/
  );
  assert.match(
    helpers.formatSnapshotFreshness({ status: 'HEALTHY', fresh: true, age_seconds: 42, ttl_seconds: 900 }),
    /Fresh/
  );
});

test('P5.1 Workstream 1: Admin UI integrates reliability snapshot and non-blocking scan trigger safely', () => {
  const adminServiceSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'api/adminService.ts'), 'utf8');
  const metricsSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminOperationalMetricsSection.tsx'),
    'utf8'
  );
  const overviewSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminOverviewSection.tsx'),
    'utf8'
  );

  assert.ok(adminServiceSrc.includes("'/admin/db/reliability/scan'"));
  assert.ok(metricsSrc.includes('triggerAdminDbReliabilityScan'));
  assert.ok(metricsSrc.includes('Verify Integrity'));
  assert.ok(metricsSrc.includes('Scan Running...'));
  assert.ok(metricsSrc.includes('Snapshot State'));
  assert.ok(metricsSrc.includes('Last Verified:'));
  assert.ok(metricsSrc.includes('clearInterval(timer)'));
  assert.ok(overviewSrc.includes('SQLite Integrity Snapshot'));
  assert.ok(overviewSrc.includes('overview.db_reliability_snapshot'));
});
