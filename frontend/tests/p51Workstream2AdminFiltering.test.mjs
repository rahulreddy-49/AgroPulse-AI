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

test('P5.1 Workstream 2: fetchAdminUsers and fetchAdminAuditLogs forward combined server filters cleanly', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, params: cfg?.params || {}, hasSignal: Boolean(cfg?.signal) });
      return { data: { total: 0, limit: 25, offset: 0, items: [] } };
    },
  };

  const adminSvc = await compileTsModule('src/api/adminService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ac = new AbortController();
  await adminSvc.fetchAdminUsers(
    { search: ' kamala ', role: 'FARMER', account_status: 'ACTIVE', limit: 25, offset: 50 },
    ac.signal
  );
  await adminSvc.fetchAdminAuditLogs(
    {
      action: 'ADMIN_ROLE_CHANGE',
      outcome: 'SUCCESS',
      actor_user_id: 'u_admin',
      resource_type: 'user',
      from: '2027-01-01',
      to: '2027-01-02T23:59:59Z',
      limit: 50,
      offset: 0,
    },
    ac.signal
  );

  assert.deepEqual(calls[0].params, {
    search: 'kamala',
    role: 'FARMER',
    account_status: 'ACTIVE',
    limit: 25,
    offset: 50,
  });
  assert.deepEqual(calls[1].params, {
    action: 'ADMIN_ROLE_CHANGE',
    outcome: 'SUCCESS',
    actor_user_id: 'u_admin',
    resource_type: 'user',
    from: '2027-01-01',
    to: '2027-01-02T23:59:59Z',
    limit: 50,
    offset: 0,
  });
  assert.ok(calls.every((c) => c.hasSignal));
});

test('P5.1 Workstream 2: validateAuditDateRangeFilter enforces ISO-8601 calendar dates and bounds', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpers = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );

  assert.equal(helpers.validateAuditDateRangeFilter('', ''), null);
  assert.equal(helpers.validateAuditDateRangeFilter('2027-01-01', '2027-01-02'), null);
  assert.equal(
    helpers.validateAuditDateRangeFilter('2027-01-01T00:00:00+05:30', '2027-01-02T12:00:00Z'),
    null
  );
  assert.match(helpers.validateAuditDateRangeFilter('2027-02-30', '') || '', /Invalid "From"/);
  assert.match(helpers.validateAuditDateRangeFilter('', 'bad-timestamp') || '', /Invalid "To"/);
  assert.match(
    helpers.validateAuditDateRangeFilter('2027-01-05', '2027-01-02') || '',
    /must not be later/
  );
});

test('P5.1 Workstream 2: Admin Users & Audit Logs sections wire server filters, debouncing, pagination reset, and URL sync', () => {
  const usersSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminUsersAccessSection.tsx'),
    'utf8'
  );
  const auditSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminAuditLogsSection.tsx'),
    'utf8'
  );
  const shellSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'pages/DataLabAdminShellPage.tsx'), 'utf8');

  assert.ok(usersSrc.includes('admin-users-role-filter'));
  assert.ok(usersSrc.includes('admin-users-status-filter'));
  assert.ok(usersSrc.includes('debouncedSearch'));
  assert.ok(usersSrc.includes('urlSearchParams'));
  assert.ok(auditSrc.includes('admin-audit-outcome-server'));
  assert.ok(auditSrc.includes('admin-audit-actor-id'));
  assert.ok(auditSrc.includes('admin-audit-resource-type'));
  assert.ok(auditSrc.includes('admin-audit-from'));
  assert.ok(auditSrc.includes('admin-audit-to'));
  assert.ok(auditSrc.includes('validateAuditDateRangeFilter'));
  assert.ok(shellSrc.includes('onUpdateSearchParams'));
});
