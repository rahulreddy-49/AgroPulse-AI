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

function buildReactStub(initialStates = []) {
  let stateCursor = 0;
  const setCalls = [];
  const reactStub = {
    createElement: (type, props, ...children) => {
      if (typeof type === 'function') {
        return { _rawComponent: type, type: type.name || 'Component', props: { ...(props || {}), children } };
      }
      return { _rawComponent: null, type, props: { ...(props || {}), children } };
    },
    Fragment: ({ children }) => children,
    useState: (init) => {
      const idx = stateCursor++;
      const val =
        idx < initialStates.length
          ? initialStates[idx]
          : typeof init === 'function'
          ? init()
          : init;
      const setter = (next) => {
        setCalls.push({ idx, next });
      };
      return [val, setter];
    },
    useMemo: (fn) => fn(),
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useCallback: (fn) => fn,
    __setCalls: setCalls,
  };
  reactStub.default = reactStub;
  return reactStub;
}

function renderTreeFully(node) {
  if (node == null || typeof node === 'boolean') return node;
  if (Array.isArray(node)) return node.map((item) => renderTreeFully(item));
  if (typeof node === 'object' && node._rawComponent) {
    return renderTreeFully(node._rawComponent(node.props || {}));
  }
  if (typeof node === 'object' && node.props) {
    return {
      ...node,
      props: {
        ...node.props,
        children: renderTreeFully(node.props.children),
      },
    };
  }
  return node;
}

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(' ').replace(/\s+/g, ' ');
  if (typeof node === 'object') {
    const props = node.props || {};
    const parts = [
      typeof props.title === 'string' ? props.title : '',
      typeof props.subtitle === 'string' ? props.subtitle : '',
      typeof props.detail === 'string' ? props.detail : '',
      typeof props.description === 'string' ? props.description : '',
      typeof props.message === 'string' ? props.message : '',
      typeof props.label === 'string' ? props.label : '',
      typeof props.caption === 'string' ? props.caption : '',
      typeof props.confirmLabel === 'string' ? props.confirmLabel : '',
      collectText(props.badge),
      collectText(props.headerActions),
      collectText(props.actions),
      collectText(props.action),
      collectText(props.children),
    ];
    return parts.filter(Boolean).join(' ').replace(/\s+/g, ' ');
  }
  return '';
}

function findElements(node, predicate, acc = []) {
  if (!node || typeof node !== 'object') return acc;
  if (Array.isArray(node)) {
    node.forEach((n) => findElements(n, predicate, acc));
    return acc;
  }
  if (predicate(node)) acc.push(node);
  if (node.props?.children) findElements(node.props.children, predicate, acc);
  if (node.props?.action) findElements(node.props.action, predicate, acc);
  if (node.children) findElements(node.children, predicate, acc);
  return acc;
}

function createSharedUiMocks() {
  const mk = (name) => (props) => ({ type: name, props: props || {}, children: props?.children });
  return {
    Badge: mk('Badge'),
    Button: mk('Button'),
    Card: mk('Card'),
    ConfirmDialog: mk('ConfirmDialog'),
    DataStateBanner: mk('DataStateBanner'),
    DetailSheet: mk('DetailSheet'),
    EmptyState: mk('EmptyState'),
    ErrorState: mk('ErrorState'),
    FilterBar: mk('FilterBar'),
    FormField: mk('FormField'),
    IconButton: mk('IconButton'),
    KpiCard: mk('KpiCard'),
    LoadingState: mk('LoadingState'),
    ResponsiveTable: mk('ResponsiveTable'),
    SelectControl: mk('SelectControl'),
    TabBar: mk('TabBar'),
  };
}

test('P4.1 Workstream 3: navigation, URL history push, and Dashboard legacy upload alignment', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const hMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );

  assert.deepEqual(
    hMod.ADMIN_CONSOLE_SECTIONS.map((s) => s.id),
    [
      'overview',
      'users',
      'audit-logs',
      'data-dictionary',
      'data-quality',
      'sources',
      'metrics',
      'csv-lab',
      'geospatial',
    ]
  );
  assert.equal(hMod.resolveAdminSection('users'), 'users');
  assert.equal(hMod.resolveAdminSection('audit-logs'), 'audit-logs');

  // Verify DataLabAdminShellPage pushes history entries (not replace: true) for back/forward navigation
  const shellSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'pages/DataLabAdminShellPage.tsx'), 'utf8');
  assert.ok(shellSrc.includes('setSearchParams(nextParams);'));
  assert.equal(shellSrc.includes('setSearchParams(nextParams, { replace: true })'), false);
  assert.ok(shellSrc.includes("hasPermission('ADMIN_USER_MANAGE')"));
  assert.ok(shellSrc.includes("hasPermission('ADMIN_AUDIT_READ')"));

  // Verify Dashboard.tsx legacy ?tab=upload alignment
  const dashSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'pages/Dashboard.tsx'), 'utf8');
  assert.ok(dashSrc.includes('/admin?section=csv-lab'), 'Dashboard upload tab must link to canonical /admin?section=csv-lab');
  assert.ok(dashSrc.includes("hasPermission('ADMIN_ML_UPLOAD')"), 'Dashboard upload tab must enforce ADMIN_ML_UPLOAD in non-demo mode');
  assert.ok(dashSrc.includes('<DataUpload isDemo={false}'), 'Dashboard upload tab must reuse shared DataUpload');
  assert.ok(dashSrc.includes('<DataUpload isDemo={true}'), 'Dashboard demo upload view must stay intact');

  // Verify navigation.ts metadata
  const navMod = await compileTsModule('src/config/navigation.ts');
  const adminNav = navMod.AGROPULSE_MODULES.find((m) => m.id === 'admin');
  assert.equal(adminNav.requiredPermission, 'ADMIN_ML_UPLOAD');
  assert.ok(adminNav.keywords.includes('audit'));
  assert.ok(adminNav.keywords.includes('rbac'));
});

test('P4.1 Workstream 3: adminService wraps /admin/users, role/status PATCH, and /admin/audit-logs cleanly', async () => {
  const calls = [];
  const mockApi = {
    get: async (url, cfg) => {
      calls.push({ method: 'GET', url, params: cfg?.params, hasSignal: Boolean(cfg?.signal) });
      return { data: { total: 0, items: [] } };
    },
    post: async (url, body, cfg) => {
      calls.push({ method: 'POST', url, body, hasSignal: Boolean(cfg?.signal) });
      return { data: { id: 'u_new', role: body.role } };
    },
    patch: async (url, body, cfg) => {
      calls.push({ method: 'PATCH', url, body, hasSignal: Boolean(cfg?.signal) });
      return { data: { id: 'u_1', ...body } };
    },
  };

  const adminSvc = await compileTsModule('src/api/adminService.ts', (id) =>
    id === './service' ? { __esModule: true, default: mockApi } : {}
  );

  const ac = new AbortController();
  await adminSvc.fetchAdminUsers({ limit: 999, offset: -10 }, ac.signal);
  await adminSvc.createAdminUser(
    { email: 'op@agropulse.local', display_name: 'Op User', role: 'RESEARCHER', password: 'StrongPassword99' },
    ac.signal
  );
  await adminSvc.updateAdminUserRole('u/1', 'PLATFORM_ADMIN', ac.signal);
  await adminSvc.updateAdminUserStatus('u/1', 'DEACTIVATED', ac.signal);
  await adminSvc.fetchAdminAuditLogs({ action: 'PERMISSION_DENIED', limit: 400, offset: 5 }, ac.signal);

  assert.equal(calls[0].method, 'GET');
  assert.equal(calls[0].url, '/admin/users');
  assert.equal(calls[0].params.limit, 200);
  assert.equal(calls[0].params.offset, 0);

  assert.equal(calls[1].method, 'POST');
  assert.equal(calls[1].url, '/admin/users');

  assert.equal(calls[2].method, 'PATCH');
  assert.equal(calls[2].url, '/admin/users/u%2F1/role');
  assert.deepEqual(calls[2].body, { role: 'PLATFORM_ADMIN' });

  assert.equal(calls[3].method, 'PATCH');
  assert.equal(calls[3].url, '/admin/users/u%2F1/status');
  assert.deepEqual(calls[3].body, { account_status: 'DEACTIVATED' });

  assert.equal(calls[4].method, 'GET');
  assert.equal(calls[4].url, '/admin/audit-logs');
  assert.equal(calls[4].params.action, 'PERMISSION_DENIED');
  assert.equal(calls[4].params.limit, 200);
  assert.equal(calls[4].params.offset, 5);
  assert.ok(calls.every((c) => c.hasSignal));
});

test('P4.1 Workstream 3: AdminUsersAccessSection handles RBAC, role escalation warnings, last-admin errors, and duplicate-submit protection', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  assert.equal(helpersMod.isPrivilegeEscalationRoleChange('FARMER', 'PLATFORM_ADMIN'), true);
  assert.equal(helpersMod.isPrivilegeEscalationRoleChange('PLATFORM_ADMIN', 'PLATFORM_ADMIN'), false);
  assert.equal(helpersMod.isPrivilegeEscalationRoleChange('FARMER', 'RESEARCHER'), false);
  assert.ok(helpersMod.describeRoleTransitionWarning('FARMER', 'PLATFORM_ADMIN').includes('Privilege Escalation'));
  assert.ok(helpersMod.describeRoleTransitionWarning('PLATFORM_ADMIN', 'FARMER').includes('last active PLATFORM_ADMIN'));

  const sampleUsers = [
    {
      id: 'u_admin',
      email: 'admin@agropulse.local',
      display_name: 'Primary Admin',
      role: 'PLATFORM_ADMIN',
      account_status: 'ACTIVE',
      permissions: ['ADMIN_USER_MANAGE', 'ADMIN_AUDIT_READ'],
      created_at: '2026-12-26T10:00:00Z',
      last_login_at: '2027-01-01T10:00:00Z',
    },
    {
      id: 'u_farmer',
      email: 'farmer@agropulse.local',
      display_name: 'Demo Farmer',
      role: 'FARMER',
      account_status: 'ACTIVE',
      permissions: ['PUBLIC_MARKET_READ'],
      created_at: '2026-12-27T10:00:00Z',
      last_login_at: null,
    },
  ];

  // 1. Missing ADMIN_USER_MANAGE permission blocks cleanly without firing fetch
  const deniedMod = await compileTsModule('src/components/admin/AdminUsersAccessSection.tsx', (id) => {
    if (id === 'react') return buildReactStub();
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ user: sampleUsers[1], hasPermission: () => false }) };
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const deniedText = collectText(renderTreeFully(deniedMod.AdminUsersAccessSection({ canManageUsers: false })));
  assert.ok(deniedText.includes('Permission Denied (ADMIN_USER_MANAGE Required)'));

  // 2. Role escalation ConfirmDialog + successful mutation + refresh + duplicate-submit block
  let patchCalls = 0;
  const adminServiceMock = {
    fetchAdminUsers: async () => ({ total: 2, items: sampleUsers }),
    updateAdminUserRole: async (_id, role) => {
      patchCalls += 1;
      return { ...sampleUsers[1], role };
    },
    updateAdminUserStatus: async () => {
      const err = new Error('Bad Request');
      err.response = { status: 400, data: { detail: 'Cannot deactivate the last active PLATFORM_ADMIN account.' } };
      throw err;
    },
    createAdminUser: async () => ({}),
  };

  // State slots:
  // 0: users, 1: total, 2: limit, 3: offset, 4: pageFilter, 5: expandedId,
  // 6: draftRoles, 7: draftStatuses, 8: loading, 9: mutating, 10: error, 11: mutationNotice,
  // 12: pendingMutation
  const escalationMod = await compileTsModule('src/components/admin/AdminUsersAccessSection.tsx', (id) => {
    if (id === 'react') {
      return buildReactStub([
        sampleUsers,
        2,
        25,
        0,
        '',
        null,
        { u_admin: 'PLATFORM_ADMIN', u_farmer: 'PLATFORM_ADMIN' },
        { u_admin: 'DEACTIVATED', u_farmer: 'ACTIVE' },
        false,
        false,
        null,
        null,
        { kind: 'role', target: sampleUsers[1], nextRole: 'PLATFORM_ADMIN' },
      ]);
    }
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ user: sampleUsers[0], hasPermission: () => true }) };
    if (id.endsWith('adminService')) return adminServiceMock;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });

  const escTree = escalationMod.AdminUsersAccessSection({ canManageUsers: true });
  const renderedEsc = renderTreeFully(escTree);
  const escText = collectText(renderedEsc);
  assert.ok(escText.includes('Confirm Privileged Role Escalation'));
  assert.ok(escText.includes('(farmer@agropulse.local): FARMER → PLATFORM_ADMIN'));
  assert.ok(escText.includes('Privilege Escalation:'));
  assert.ok(!escText.includes('password_hash'));

  const dialogs = findElements(renderedEsc, (n) => n.type === 'ConfirmDialog');
  assert.equal(dialogs.length, 1);
  assert.equal(dialogs[0].props.open, true);
  await dialogs[0].props.onConfirm();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(patchCalls, 1);

  // 3. Duplicate-submit protection when mutating === true
  let dupCalls = 0;
  const mutatingMod = await compileTsModule('src/components/admin/AdminUsersAccessSection.tsx', (id) => {
    if (id === 'react') {
      return buildReactStub([
        sampleUsers,
        2,
        25,
        0,
        '',
        null,
        { u_admin: 'PLATFORM_ADMIN', u_farmer: 'PLATFORM_ADMIN' },
        { u_admin: 'DEACTIVATED', u_farmer: 'ACTIVE' },
        false,
        true,
        null,
        null,
        { kind: 'status', target: sampleUsers[0], nextStatus: 'DEACTIVATED' },
      ]);
    }
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ user: sampleUsers[0], hasPermission: () => true }) };
    if (id.endsWith('adminService')) {
      return {
        ...adminServiceMock,
        updateAdminUserStatus: async () => {
          dupCalls += 1;
          return sampleUsers[0];
        },
      };
    }
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const mutTree = renderTreeFully(mutatingMod.AdminUsersAccessSection({ canManageUsers: true }));
  const mutDialogs = findElements(mutTree, (n) => n.type === 'ConfirmDialog');
  await mutDialogs[0].props.onConfirm();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(dupCalls, 0, 'Duplicate submit must be blocked while mutating=true');
  assert.ok(collectText(mutTree).includes('Confirm Account Suspension / Deactivation'));

  // 4. Last-admin backend rejection notice renders accurately
  const errNoticeMod = await compileTsModule('src/components/admin/AdminUsersAccessSection.tsx', (id) => {
    if (id === 'react') {
      return buildReactStub([
        sampleUsers,
        2,
        25,
        0,
        '',
        null,
        { u_admin: 'PLATFORM_ADMIN', u_farmer: 'FARMER' },
        { u_admin: 'ACTIVE', u_farmer: 'ACTIVE' },
        false,
        false,
        null,
        { tone: 'error', text: 'Cannot deactivate the last active PLATFORM_ADMIN account.' },
        null,
      ]);
    }
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ user: sampleUsers[0], hasPermission: () => true }) };
    if (id.endsWith('adminService')) return adminServiceMock;
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const noticeText = collectText(renderTreeFully(errNoticeMod.AdminUsersAccessSection({ canManageUsers: true })));
  assert.ok(noticeText.includes('Cannot deactivate the last active PLATFORM_ADMIN account.'));
});

test('P4.1 Workstream 3: AdminAuditLogsSection enforces read-only presentation, outcome badges, filters, and safe metadata', async () => {
  const fmtMod = await compileTsModule('src/utils/formatters.ts');
  const helpersMod = await compileTsModule('src/components/admin/adminConsoleHelpers.ts', (id) =>
    id.endsWith('formatters') ? fmtMod : {}
  );
  const uiMocks = createSharedUiMocks();
  const lucideMock = new Proxy({}, { get: () => () => null });

  // Safe metadata redaction & truncation
  const metaPairs = helpersMod.formatAuditMetadataEntries({
    previous_role: 'FARMER',
    new_role: 'PLATFORM_ADMIN',
    api_key: 'should-mask',
  });
  assert.deepEqual(metaPairs, [
    { key: 'previous_role', value: 'FARMER' },
    { key: 'new_role', value: 'PLATFORM_ADMIN' },
    { key: 'api_key', value: '[REDACTED]' },
  ]);

  // 1. Permission denied state
  const deniedMod = await compileTsModule('src/components/admin/AdminAuditLogsSection.tsx', (id) => {
    if (id === 'react') return buildReactStub();
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ hasPermission: () => false }) };
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  assert.ok(
    collectText(renderTreeFully(deniedMod.AdminAuditLogsSection({ canReadAuditLogs: false }))).includes(
      'Permission Denied (ADMIN_AUDIT_READ Required)'
    )
  );

  // 2. Empty state
  // State slots: actionPreset, customAction, limit, offset, outcomeFilter, pageSearch, data, loading, error
  const emptyMod = await compileTsModule('src/components/admin/AdminAuditLogsSection.tsx', (id) => {
    if (id === 'react') return buildReactStub(['PERMISSION_DENIED', '', 50, 0, '', '', { total: 0, limit: 50, offset: 0, items: [] }, false, null]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ hasPermission: () => true }) };
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  assert.ok(
    collectText(renderTreeFully(emptyMod.AdminAuditLogsSection({ canReadAuditLogs: true }))).includes(
      'No Audit Events Found'
    )
  );

  // 3. Error state
  const errMod = await compileTsModule('src/components/admin/AdminAuditLogsSection.tsx', (id) => {
    if (id === 'react') return buildReactStub(['', '', 50, 0, '', '', null, false, { kind: 'error', message: 'Database timeout' }]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ hasPermission: () => true }) };
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  assert.ok(
    collectText(renderTreeFully(errMod.AdminAuditLogsSection({ canReadAuditLogs: true }))).includes(
      'Database timeout'
    )
  );

  // 4. Success state with SUCCESS / DENIED / FAILED outcomes, safe metadata, and zero delete/edit controls
  const auditPayload = {
    total: 3,
    limit: 50,
    offset: 0,
    items: [
      {
        id: 'evt_1',
        timestamp: '2027-01-01T10:15:00Z',
        actor_user_id: 'u_admin',
        actor_role: 'PLATFORM_ADMIN',
        action: 'ADMIN_ROLE_CHANGE',
        resource_type: 'user',
        resource_id: 'u_farmer',
        outcome: 'SUCCESS',
        metadata: { previous_role: 'FARMER', new_role: 'RESEARCHER' },
        correlation_id: 'corr-111',
      },
      {
        id: 'evt_2',
        timestamp: '2027-01-01T10:14:00Z',
        actor_user_id: 'u_farmer',
        actor_role: 'FARMER',
        action: 'PERMISSION_DENIED',
        resource_type: 'endpoint',
        resource_id: '/admin/users',
        outcome: 'DENIED',
        metadata: { required: 'ADMIN_USER_MANAGE' },
        correlation_id: 'corr-222',
      },
      {
        id: 'evt_3',
        timestamp: '2027-01-01T10:13:00Z',
        actor_user_id: 'u_admin',
        actor_role: 'PLATFORM_ADMIN',
        action: 'ADMIN_ML_UPLOAD',
        resource_type: 'ml_model',
        resource_id: '2.1.0',
        outcome: 'FAILED',
        metadata: { status_code: 422 },
        correlation_id: 'corr-333',
      },
    ],
  };

  const okMod = await compileTsModule('src/components/admin/AdminAuditLogsSection.tsx', (id) => {
    if (id === 'react') return buildReactStub(['', '', 50, 0, '', '', auditPayload, false, null]);
    if (id === 'lucide-react') return lucideMock;
    if (id.endsWith('AuthContext')) return { useAuth: () => ({ hasPermission: () => true }) };
    if (id.endsWith('adminService')) return {};
    if (id.endsWith('adminConsoleHelpers')) return helpersMod;
    if (id.endsWith('ui')) return uiMocks;
    return {};
  });
  const okText = collectText(renderTreeFully(okMod.AdminAuditLogsSection({ canReadAuditLogs: true })));
  assert.ok(okText.includes('Immutable Read-Only Security Audit Logs'));
  assert.ok(okText.includes('ADMIN_ROLE_CHANGE'));
  assert.ok(okText.includes('PERMISSION_DENIED'));
  assert.ok(okText.includes('ADMIN_ML_UPLOAD'));
  assert.ok(okText.includes('SUCCESS'));
  assert.ok(okText.includes('DENIED'));
  assert.ok(okText.includes('FAILED'));
  assert.ok(okText.includes('previous_role: FARMER'));
  assert.ok(!okText.includes('Delete Audit'));
  assert.ok(!okText.includes('Edit Entry'));
});

test('P4.1 Workstream 4: responsive mobile users card list and ConfirmDialog focus trap / viewport containment', () => {
  const usersSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminUsersAccessSection.tsx'),
    'utf8'
  );
  assert.ok(usersSrc.includes('data-testid="admin-users-mobile-cards"'));
  assert.ok(usersSrc.includes("renderRoleControl(u, 'mobile-')"));
  assert.ok(usersSrc.includes("renderRoleControl(u, '')"));
  assert.ok(usersSrc.includes('text-base sm:text-xs'));

  const stateViewsSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'components/ui/StateViews.tsx'), 'utf8');
  assert.ok(stateViewsSrc.includes('w-full max-w-[28rem] min-w-0 box-border'));
  assert.ok(stateViewsSrc.includes("if (e.key === 'Tab' && dialogRef.current)"));
  assert.ok(stateViewsSrc.includes('max-w-[100vw] overflow-hidden'));
});
