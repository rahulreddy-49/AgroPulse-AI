import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import {
  createAdminUser,
  fetchAdminUsers,
  updateAdminUserRole,
  updateAdminUserStatus,
} from '../../api/adminService';
import type { AgroPulseRole, AuthUser } from '../../api/authService';
import { useAuth } from '../../context/AuthContext';
import type { AdminAccountStatus } from '../../types/admin';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FilterBar,
  FormField,
  LoadingState,
  ResponsiveTable,
  SelectControl,
} from '../ui';
import {
  ACCOUNT_STATUS_OPTIONS,
  AGROPULSE_ROLE_OPTIONS,
  badgeToneForStatus,
  classifyAdminApiError,
  describeRoleTransitionWarning,
  formatAuditTimestamp,
  formatCountOrUnavailable,
  isPrivilegeEscalationRoleChange,
  isRequestAborted,
} from './adminConsoleHelpers';

export interface AdminUsersAccessSectionProps {
  canManageUsers?: boolean;
  urlSearchParams?: URLSearchParams;
  onUpdateSearchParams?: (
    updater: (next: URLSearchParams) => URLSearchParams,
    replace?: boolean
  ) => void;
}

type PendingMutation =
  | { kind: 'role'; target: AuthUser; nextRole: AgroPulseRole }
  | { kind: 'status'; target: AuthUser; nextStatus: AdminAccountStatus }
  | { kind: 'create' };

export const AdminUsersAccessSection: React.FC<AdminUsersAccessSectionProps> = ({
  canManageUsers,
  urlSearchParams,
  onUpdateSearchParams,
}) => {
  const { user: currentUser, hasPermission } = useAuth();
  const allowed = canManageUsers ?? hasPermission('ADMIN_USER_MANAGE');

  const initialLimit = (() => {
    const raw = Number(urlSearchParams?.get('u_limit'));
    return Number.isFinite(raw) && raw >= 1 && raw <= 200 ? raw : 25;
  })();
  const initialOffset = (() => {
    const raw = Number(urlSearchParams?.get('u_offset'));
    return Number.isFinite(raw) && raw >= 0 ? raw : 0;
  })();
  const initialSearch = urlSearchParams?.get('u_search') ?? '';
  const initialRole = (urlSearchParams?.get('u_role') ?? '') as AgroPulseRole | '';
  const initialStatus = (urlSearchParams?.get('u_status') ?? '') as AdminAccountStatus | '';

  const [users, setUsers] = useState<AuthUser[]>([]);
  const [total, setTotal] = useState(0);
  const [limit, setLimit] = useState(initialLimit);
  const [offset, setOffset] = useState(initialOffset);
  const [pageFilter, setPageFilter] = useState(initialSearch);
  const [expandedPermissionsId, setExpandedPermissionsId] = useState<string | null>(null);

  const [draftRoles, setDraftRoles] = useState<Record<string, AgroPulseRole>>({});
  const [draftStatuses, setDraftStatuses] = useState<Record<string, AdminAccountStatus>>({});

  const [loading, setLoading] = useState(allowed);
  const [mutating, setMutating] = useState(false);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);
  const [mutationNotice, setMutationNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [pendingMutation, setPendingMutation] = useState<PendingMutation | null>(null);

  // Provision user drawer state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [newDisplayName, setNewDisplayName] = useState('');
  const [newRole, setNewRole] = useState<AgroPulseRole>('FARMER');
  const [newPassword, setNewPassword] = useState('');

  // Server-side filters appended after existing state slots for unit-test compatibility
  const [debouncedSearch, setDebouncedSearch] = useState(initialSearch.trim());
  const [roleFilter, setRoleFilter] = useState<AgroPulseRole | ''>(initialRole);
  const [statusFilter, setStatusFilter] = useState<AdminAccountStatus | ''>(initialStatus);

  const seqRef = useRef(0);
  const ctrlRef = useRef<AbortController | null>(null);
  const prevUrlRef = useRef({
    search: initialSearch,
    role: initialRole,
    status: initialStatus,
    limit: initialLimit,
    offset: initialOffset,
  });

  const syncUserUrlParams = useCallback(
    (
      next: {
        search?: string;
        role?: string;
        status?: string;
        limit?: number;
        offset?: number;
      },
      replace = false
    ) => {
      if (!onUpdateSearchParams) return;
      onUpdateSearchParams((params) => {
        const setOrDel = (k: string, v: string | undefined) => {
          if (v && v.trim()) params.set(k, v.trim());
          else params.delete(k);
        };
        setOrDel('u_search', next.search);
        setOrDel('u_role', next.role);
        setOrDel('u_status', next.status);
        if (next.limit && next.limit !== 25) params.set('u_limit', String(next.limit));
        else params.delete('u_limit');
        if (next.offset && next.offset > 0) params.set('u_offset', String(next.offset));
        else params.delete('u_offset');
        return params;
      }, replace);
    },
    [onUpdateSearchParams]
  );

  useEffect(() => {
    if (!urlSearchParams) return;
    const urlSearch = urlSearchParams.get('u_search') ?? '';
    const urlRole = (urlSearchParams.get('u_role') ?? '') as AgroPulseRole | '';
    const urlStatus = (urlSearchParams.get('u_status') ?? '') as AdminAccountStatus | '';
    const urlLimitRaw = Number(urlSearchParams.get('u_limit'));
    const urlLimit = Number.isFinite(urlLimitRaw) && urlLimitRaw >= 1 && urlLimitRaw <= 200 ? urlLimitRaw : 25;
    const urlOffsetRaw = Number(urlSearchParams.get('u_offset'));
    const urlOffset = Number.isFinite(urlOffsetRaw) && urlOffsetRaw >= 0 ? urlOffsetRaw : 0;

    const prev = prevUrlRef.current;
    if (urlSearch !== prev.search) {
      setPageFilter(urlSearch);
      setDebouncedSearch(urlSearch.trim());
    }
    if (urlRole !== prev.role) setRoleFilter(urlRole);
    if (urlStatus !== prev.status) setStatusFilter(urlStatus);
    if (urlLimit !== prev.limit) setLimit(urlLimit);
    if (urlOffset !== prev.offset) setOffset(urlOffset);

    prevUrlRef.current = {
      search: urlSearch,
      role: urlRole,
      status: urlStatus,
      limit: urlLimit,
      offset: urlOffset,
    };
  }, [urlSearchParams]);

  useEffect(() => {
    const trimmed = pageFilter.trim();
    if (trimmed === debouncedSearch) return;
    const timer = window.setTimeout(() => {
      setDebouncedSearch(trimmed);
      setOffset(0);
      syncUserUrlParams(
        {
          search: trimmed,
          role: roleFilter,
          status: statusFilter,
          limit,
          offset: 0,
        },
        true
      );
    }, 250);
    return () => window.clearTimeout(timer);
  }, [pageFilter, debouncedSearch, roleFilter, statusFilter, limit, syncUserUrlParams]);

  const loadUsers = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    ctrlRef.current?.abort();
    const controller = new AbortController();
    ctrlRef.current = controller;
    const reqSeq = ++seqRef.current;

    setLoading(true);
    setError(null);
    try {
      const res = await fetchAdminUsers(
        {
          search: debouncedSearch || undefined,
          role: roleFilter || undefined,
          account_status: statusFilter || undefined,
          limit,
          offset,
        },
        controller.signal
      );
      if (reqSeq !== seqRef.current || controller.signal.aborted) return;
      setUsers(res.items || []);
      setTotal(res.total ?? 0);
      const nextDraftRoles: Record<string, AgroPulseRole> = {};
      const nextDraftStatuses: Record<string, AdminAccountStatus> = {};
      for (const item of res.items || []) {
        nextDraftRoles[item.id] = item.role;
        nextDraftStatuses[item.id] = item.account_status;
      }
      setDraftRoles(nextDraftRoles);
      setDraftStatuses(nextDraftStatuses);
    } catch (err) {
      if (isRequestAborted(err, controller.signal) || reqSeq !== seqRef.current) return;
      const classified = classifyAdminApiError(err, 'Failed to load user accounts');
      setError({ kind: classified.kind, message: classified.message });
    } finally {
      if (reqSeq === seqRef.current && !controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [allowed, debouncedSearch, roleFilter, statusFilter, limit, offset]);

  useEffect(() => {
    void loadUsers();
    return () => {
      seqRef.current += 1;
      ctrlRef.current?.abort();
    };
  }, [loadUsers]);

  const hasActiveFilters = Boolean(pageFilter.trim() || debouncedSearch || roleFilter || statusFilter);

  const resetUserFilters = useCallback(() => {
    setPageFilter('');
    setDebouncedSearch('');
    setRoleFilter('');
    setStatusFilter('');
    setOffset(0);
    syncUserUrlParams({ search: '', role: '', status: '', limit, offset: 0 });
  }, [limit, syncUserUrlParams]);

  const filteredUsers = users;

  const executeConfirmedMutation = async () => {
    if (!pendingMutation || mutating) return;
    setMutating(true);
    setMutationNotice(null);
    try {
      if (pendingMutation.kind === 'role') {
        const updated = await updateAdminUserRole(pendingMutation.target.id, pendingMutation.nextRole);
        setMutationNotice({
          tone: 'success',
          text: `Updated role for ${updated.email} to ${updated.role}. Existing tokens invalidated on next session check.`,
        });
      } else if (pendingMutation.kind === 'status') {
        const updated = await updateAdminUserStatus(
          pendingMutation.target.id,
          pendingMutation.nextStatus
        );
        setMutationNotice({
          tone: 'success',
          text: `Updated account status for ${updated.email} to ${updated.account_status}.`,
        });
      } else if (pendingMutation.kind === 'create') {
        const pwdToSend = newPassword;
        const created = await createAdminUser({
          email: newEmail.trim(),
          display_name: newDisplayName.trim(),
          role: newRole,
          password: pwdToSend,
        });
        setNewEmail('');
        setNewDisplayName('');
        setNewRole('FARMER');
        setShowCreateForm(false);
        setMutationNotice({
          tone: 'success',
          text: `Provisioned account ${created.email} (${created.role}).`,
        });
      }
      setPendingMutation(null);
      await loadUsers();
    } catch (err) {
      const classified = classifyAdminApiError(err, 'Administrative user mutation failed');
      setMutationNotice({ tone: 'error', text: classified.message });
      setPendingMutation(null);
    } finally {
      if (pendingMutation.kind === 'create') {
        setNewPassword('');
      }
      setMutating(false);
    }
  };

  const renderUserIdentityBlock = (u: AuthUser) => {
    const isSelf = currentUser?.id === u.id;
    const expanded = expandedPermissionsId === u.id;
    return (
      <>
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          <span className="font-bold text-[var(--ap-text-primary)] break-words">{u.display_name}</span>
          {isSelf ? <Badge tone="info">You</Badge> : null}
        </div>
        <div className="text-[var(--ap-text-secondary)] break-all">{u.email}</div>
        <div className="ap-font-mono text-[10px] text-[var(--ap-text-muted)] break-all mt-0.5">
          ID: {u.id}
        </div>
        <button
          type="button"
          onClick={() => setExpandedPermissionsId(expanded ? null : u.id)}
          className="mt-1 text-[11px] font-semibold text-[var(--ap-accent-teal)] underline cursor-pointer"
        >
          {expanded
            ? `Hide Permissions (${u.permissions.length})`
            : `View Permissions (${u.permissions.length})`}
        </button>
        {expanded ? (
          <div className="mt-1.5 flex flex-wrap gap-1 max-w-xs">
            {u.permissions.map((perm) => (
              <Badge key={perm} tone="neutral">
                {perm}
              </Badge>
            ))}
          </div>
        ) : null}
      </>
    );
  };

  const renderRoleControl = (u: AuthUser, idPrefix: string) => {
    const selectedRole = draftRoles[u.id] ?? u.role;
    const roleChanged = selectedRole !== u.role;
    const selectId = `${idPrefix}role-select-${u.id}`;
    return (
      <div className="flex flex-col gap-1.5 min-w-0">
        <label htmlFor={selectId} className="sr-only">
          Proposed role for {u.email}
        </label>
        <select
          id={selectId}
          name={`${idPrefix}role_select_${u.id}`}
          aria-label={`Proposed role for ${u.email}`}
          value={selectedRole}
          disabled={mutating}
          onChange={(e) =>
            setDraftRoles((prev) => ({
              ...prev,
              [u.id]: e.target.value as AgroPulseRole,
            }))
          }
          className="w-full min-h-[42px] sm:min-h-[38px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-2 py-1 text-base sm:text-xs text-[var(--ap-text-primary)]"
        >
          {AGROPULSE_ROLE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.value}
            </option>
          ))}
        </select>
        <Button
          size="sm"
          variant={isPrivilegeEscalationRoleChange(u.role, selectedRole) ? 'danger' : 'secondary'}
          disabled={!roleChanged || mutating}
          iconLeft={<UserCheck size={13} />}
          onClick={() =>
            setPendingMutation({
              kind: 'role',
              target: u,
              nextRole: selectedRole,
            })
          }
        >
          {isPrivilegeEscalationRoleChange(u.role, selectedRole)
            ? 'Review Escalation'
            : 'Apply Role'}
        </Button>
      </div>
    );
  };

  const renderStatusControl = (u: AuthUser, idPrefix: string) => {
    const selectedStatus = draftStatuses[u.id] ?? u.account_status;
    const statusChanged = selectedStatus !== u.account_status;
    const selectId = `${idPrefix}status-select-${u.id}`;
    return (
      <div className="flex flex-col gap-1.5 min-w-0">
        <label htmlFor={selectId} className="sr-only">
          Proposed status for {u.email}
        </label>
        <select
          id={selectId}
          name={`${idPrefix}status_select_${u.id}`}
          aria-label={`Proposed status for ${u.email}`}
          value={selectedStatus}
          disabled={mutating}
          onChange={(e) =>
            setDraftStatuses((prev) => ({
              ...prev,
              [u.id]: e.target.value as AdminAccountStatus,
            }))
          }
          className="w-full min-h-[42px] sm:min-h-[38px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-2 py-1 text-base sm:text-xs text-[var(--ap-text-primary)]"
        >
          {ACCOUNT_STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <Button
          size="sm"
          variant={selectedStatus !== 'ACTIVE' ? 'danger' : 'secondary'}
          disabled={!statusChanged || mutating}
          iconLeft={<ShieldAlert size={13} />}
          onClick={() =>
            setPendingMutation({
              kind: 'status',
              target: u,
              nextStatus: selectedStatus,
            })
          }
        >
          Apply Status
        </Button>
      </div>
    );
  };

  const canPrev = offset > 0;
  const canNext = offset + limit < total;

  if (!allowed) {
    return (
      <DataStateBanner
        tone="error"
        title="Permission Denied (ADMIN_USER_MANAGE Required)"
        detail="Your active role does not include ADMIN_USER_MANAGE. User listing and RBAC mutations are blocked by both role capabilities and backend authorization."
      />
    );
  }

  const confirmDialogMeta = (() => {
    if (!pendingMutation) return null;
    if (pendingMutation.kind === 'role') {
      const { target, nextRole } = pendingMutation;
      const escalating = isPrivilegeEscalationRoleChange(target.role, nextRole);
      return {
        title: escalating ? 'Confirm Privileged Role Escalation' : 'Confirm User Role Change',
        description: `${target.display_name} (${target.email}): ${target.role} → ${nextRole}. ${describeRoleTransitionWarning(
          target.role,
          nextRole
        )}`,
        confirmLabel: mutating ? 'Applying...' : 'Confirm Role Change',
        danger: escalating || target.role === 'PLATFORM_ADMIN',
      };
    }
    if (pendingMutation.kind === 'status') {
      const { target, nextStatus } = pendingMutation;
      const disabling = nextStatus !== 'ACTIVE';
      return {
        title: disabling ? 'Confirm Account Suspension / Deactivation' : 'Confirm Account Activation',
        description: `${target.display_name} (${target.email}): ${target.account_status} → ${nextStatus}. ${
          disabling
            ? 'All active refresh sessions will be revoked immediately. Backend blocks deactivation of the last active PLATFORM_ADMIN.'
            : 'Restores account sign-in eligibility under its assigned RBAC role.'
        }`,
        confirmLabel: mutating ? 'Applying...' : `Set ${nextStatus}`,
        danger: disabling,
      };
    }
    return {
      title:
        newRole === 'PLATFORM_ADMIN'
          ? 'Confirm Provisioning Privileged Admin Account'
          : 'Confirm Provisioning User Account',
      description: `Create account ${newEmail.trim()} (${newDisplayName.trim()}) with role ${newRole}. Password is transmitted once and never retained in browser memory.`,
      confirmLabel: mutating ? 'Provisioning...' : 'Create Account',
      danger: newRole === 'PLATFORM_ADMIN',
    };
  })();

  return (
    <div className="space-y-4">
      <DataStateBanner
        tone="info"
        title="RBAC User & Access Governance (/admin/users)"
        detail="Server-side searchable & role/status-filterable user directory with explicit confirmation for role escalation, account suspension/deactivation, and backend-enforced last active PLATFORM_ADMIN protection."
        action={
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              iconLeft={<UserPlus size={14} />}
              onClick={() => setShowCreateForm((v) => !v)}
              disabled={mutating}
            >
              {showCreateForm ? 'Close Provisioning' : 'Provision User'}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              iconLeft={<RefreshCw size={14} />}
              onClick={loadUsers}
              disabled={loading || mutating}
            >
              Refresh Users
            </Button>
          </div>
        }
      />

      {mutationNotice ? (
        <DataStateBanner
          tone={mutationNotice.tone === 'success' ? 'success' : 'error'}
          title={mutationNotice.tone === 'success' ? 'User Governance Updated' : 'Mutation Rejected by Backend'}
          detail={mutationNotice.text}
        />
      ) : null}

      {showCreateForm ? (
        <Card
          title="Provision User Account (POST /admin/users)"
          subtitle="Requires valid email, 2–80 char display name, and >=10-char password with letter + digit"
          badge={<Badge tone="illustrative">Admin Action Audited</Badge>}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!newEmail.trim() || !newDisplayName.trim() || !newPassword) {
                setMutationNotice({
                  tone: 'error',
                  text: 'Email, display name, and initial password are required.',
                });
                return;
              }
              setPendingMutation({ kind: 'create' });
            }}
            className="space-y-3"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <FormField
                id="admin-create-email"
                label="Email Address"
                inputProps={{
                  type: 'email',
                  required: true,
                  value: newEmail,
                  placeholder: 'operator@agropulse.local',
                  onChange: (e) => setNewEmail(e.target.value),
                }}
              />
              <FormField
                id="admin-create-name"
                label="Display Name"
                inputProps={{
                  type: 'text',
                  required: true,
                  minLength: 2,
                  maxLength: 80,
                  value: newDisplayName,
                  placeholder: 'Regional Advisor',
                  onChange: (e) => setNewDisplayName(e.target.value),
                }}
              />
              <SelectControl
                id="admin-create-role"
                label="Assigned Role"
                value={newRole}
                options={AGROPULSE_ROLE_OPTIONS.map((r) => ({ value: r.value, label: `${r.label} (${r.value})` }))}
                onChange={(e) => setNewRole(e.target.value as AgroPulseRole)}
              />
              <FormField
                id="admin-create-password"
                label="Initial Password (Cleared on Submit)"
                inputProps={{
                  type: 'password',
                  required: true,
                  minLength: 10,
                  autoComplete: 'new-password',
                  value: newPassword,
                  placeholder: 'Min 10 chars (letter + digit)',
                  onChange: (e) => setNewPassword(e.target.value),
                }}
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-[var(--ap-text-muted)]">
                {newRole === 'PLATFORM_ADMIN'
                  ? 'Warning: Provisioning PLATFORM_ADMIN grants full administrative governance.'
                  : 'Standard role provisioning is recorded in immutable audit_logs.'}
              </span>
              <Button type="submit" variant="primary" size="sm" disabled={mutating} iconLeft={<UserPlus size={14} />}>
                Review &amp; Create Account
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      <FilterBar
        searchValue={pageFilter}
        onSearchChange={setPageFilter}
        searchPlaceholder="Server search across all accounts by email, display name, or ID..."
        searchLabel="Search all users on server"
      >
        <SelectControl
          id="admin-users-role-filter"
          label="Role Filter"
          value={roleFilter}
          options={[
            { value: '', label: 'All Roles' },
            ...AGROPULSE_ROLE_OPTIONS.map((r) => ({ value: r.value, label: r.value })),
          ]}
          onChange={(e) => {
            const nextRole = e.target.value as AgroPulseRole | '';
            setRoleFilter(nextRole);
            setOffset(0);
            syncUserUrlParams({
              search: debouncedSearch,
              role: nextRole,
              status: statusFilter,
              limit,
              offset: 0,
            });
          }}
        />
        <SelectControl
          id="admin-users-status-filter"
          label="Account Status"
          value={statusFilter}
          options={[
            { value: '', label: 'All Statuses' },
            ...ACCOUNT_STATUS_OPTIONS,
          ]}
          onChange={(e) => {
            const nextStatus = e.target.value as AdminAccountStatus | '';
            setStatusFilter(nextStatus);
            setOffset(0);
            syncUserUrlParams({
              search: debouncedSearch,
              role: roleFilter,
              status: nextStatus,
              limit,
              offset: 0,
            });
          }}
        />
        <SelectControl
          id="admin-users-limit"
          label="Page Size"
          value={String(limit)}
          options={[
            { value: '10', label: '10 / page' },
            { value: '25', label: '25 / page' },
            { value: '50', label: '50 / page' },
            { value: '100', label: '100 / page' },
            { value: '200', label: '200 / page' },
          ]}
          onChange={(e) => {
            const nextLimit = Number(e.target.value);
            setLimit(nextLimit);
            setOffset(0);
            syncUserUrlParams({
              search: debouncedSearch,
              role: roleFilter,
              status: statusFilter,
              limit: nextLimit,
              offset: 0,
            });
          }}
        />
        {hasActiveFilters ? (
          <Button variant="secondary" size="sm" onClick={resetUserFilters}>
            Reset Filters
          </Button>
        ) : null}
      </FilterBar>

      <Card
        title="Registered Platform Accounts"
        subtitle={`Server-side filtered & paginated directory (${formatCountOrUnavailable(total)} matching accounts)`}
        badge={
          <Badge tone="verified">
            <Users size={11} />
            {formatCountOrUnavailable(total)} Users
          </Badge>
        }
      >
        {loading ? (
          <LoadingState label="Querying /admin/users..." rows={4} />
        ) : error ? (
          <ErrorState
            title={
              error.kind === 'forbidden'
                ? 'Permission Denied (ADMIN_USER_MANAGE Required)'
                : 'Unable to Load User Directory'
            }
            message={error.message}
            onRetry={error.kind === 'forbidden' ? undefined : loadUsers}
          />
        ) : filteredUsers.length === 0 ? (
          <EmptyState
            title="No Matching Users"
            description={
              hasActiveFilters
                ? 'No user accounts matched the active server search, role, or account status filters.'
                : 'The backend user directory returned zero accounts.'
            }
            action={
              hasActiveFilters ? (
                <Button variant="secondary" size="sm" onClick={resetUserFilters}>
                  Clear Server Filters
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="space-y-3">
            {/* Mobile (<768px) Card List prevents horizontal viewport panning on 320px screens */}
            <div className="space-y-3 md:hidden" data-testid="admin-users-mobile-cards">
              {filteredUsers.map((u) => (
                <div
                  key={`mobile-${u.id}`}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 space-y-2.5 text-xs min-w-0"
                >
                  <div className="min-w-0">{renderUserIdentityBlock(u)}</div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone={u.role === 'PLATFORM_ADMIN' ? 'forecast' : 'info'}>{u.role}</Badge>
                    <Badge tone={badgeToneForStatus(u.account_status)}>{u.account_status}</Badge>
                  </div>

                  <div className="text-[11px] text-[var(--ap-text-secondary)] space-y-0.5 break-words">
                    <div>Created: {formatAuditTimestamp(u.created_at)}</div>
                    <div>Last Login: {u.last_login_at ? formatAuditTimestamp(u.last_login_at) : 'Never / Not recorded'}</div>
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 pt-2 border-t border-[var(--ap-border-subtle)]">
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ap-text-muted)] mb-1">
                        Role Governance
                      </div>
                      {renderRoleControl(u, 'mobile-')}
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ap-text-muted)] mb-1">
                        Account Status Governance
                      </div>
                      {renderStatusControl(u, 'mobile-')}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Desktop/Tablet (>=768px) Table */}
            <div className="hidden md:block">
              <ResponsiveTable caption="Registered AgroPulse platform user accounts">
                <thead className="bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wide text-[var(--ap-text-muted)]">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">User</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Current Role &amp; Status</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Activity</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Role Governance</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Account Status Governance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--ap-border-subtle)] text-xs">
                  {filteredUsers.map((u) => (
                    <tr key={u.id} className="align-top hover:bg-[var(--ap-bg-subtle)]/40">
                      <td className="px-3 py-2.5 min-w-[12rem]">{renderUserIdentityBlock(u)}</td>

                      <td className="px-3 py-2.5 whitespace-nowrap space-y-1">
                        <div>
                          <Badge tone={u.role === 'PLATFORM_ADMIN' ? 'forecast' : 'info'}>{u.role}</Badge>
                        </div>
                        <div>
                          <Badge tone={badgeToneForStatus(u.account_status)}>{u.account_status}</Badge>
                        </div>
                      </td>

                      <td className="px-3 py-2.5 text-[11px] text-[var(--ap-text-secondary)] whitespace-nowrap">
                        <div>Created: {formatAuditTimestamp(u.created_at)}</div>
                        <div>Last Login: {u.last_login_at ? formatAuditTimestamp(u.last_login_at) : 'Never / Not recorded'}</div>
                      </td>

                      <td className="px-3 py-2.5 min-w-[13rem]">{renderRoleControl(u, '')}</td>

                      <td className="px-3 py-2.5 min-w-[12rem]">{renderStatusControl(u, '')}</td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ap-text-secondary)]">
              <span>
                Showing{' '}
                <strong className="ap-font-mono">
                  {total === 0 ? 0 : offset + 1}–{Math.min(offset + limit, total)}
                </strong>{' '}
                of <strong className="ap-font-mono">{formatCountOrUnavailable(total)}</strong> users
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  iconLeft={<ChevronLeft size={14} />}
                  disabled={!canPrev || mutating}
                  onClick={() => {
                    const nextOffset = Math.max(0, offset - limit);
                    setOffset(nextOffset);
                    syncUserUrlParams({
                      search: debouncedSearch,
                      role: roleFilter,
                      status: statusFilter,
                      limit,
                      offset: nextOffset,
                    });
                  }}
                >
                  Prev
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!canNext || mutating}
                  onClick={() => {
                    const nextOffset = offset + limit;
                    setOffset(nextOffset);
                    syncUserUrlParams({
                      search: debouncedSearch,
                      role: roleFilter,
                      status: statusFilter,
                      limit,
                      offset: nextOffset,
                    });
                  }}
                >
                  <span className="inline-flex items-center gap-1">
                    Next <ChevronRight size={14} />
                  </span>
                </Button>
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* Role & Permission Visibility Card */}
      <Card
        title="7-Role Capability & Last-Admin Guardrail Summary"
        subtitle="Backend capability model enforced independently by FastAPI RBAC dependencies"
        badge={
          <Badge tone="info">
            <KeyRound size={11} />
            Backend Authoritative
          </Badge>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
          {AGROPULSE_ROLE_OPTIONS.map((item) => (
            <div
              key={item.value}
              className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                <span className="font-bold text-[var(--ap-text-primary)]">{item.label}</span>
                <Badge tone={item.value === 'PLATFORM_ADMIN' ? 'forecast' : 'neutral'}>{item.value}</Badge>
              </div>
              <p className="text-[11px] text-[var(--ap-text-secondary)]">{item.summary}</p>
            </div>
          ))}
        </div>
        <div className="mt-3 flex items-start gap-2 text-[11px] text-[var(--ap-text-muted)]">
          <ShieldCheck size={14} className="shrink-0 mt-0.5 text-[var(--ap-accent-teal)]" />
          <span>
            Last-Administrator Protection: Backend refuses HTTP 400 if an administrator attempts to demote or deactivate/suspend the sole remaining active PLATFORM_ADMIN account.
          </span>
        </div>
      </Card>

      <ConfirmDialog
        open={Boolean(pendingMutation && confirmDialogMeta)}
        title={confirmDialogMeta?.title ?? 'Confirm Action'}
        description={confirmDialogMeta?.description ?? ''}
        confirmLabel={confirmDialogMeta?.confirmLabel ?? 'Confirm'}
        danger={Boolean(confirmDialogMeta?.danger)}
        onCancel={() => {
          if (!mutating) setPendingMutation(null);
        }}
        onConfirm={() => {
          void executeConfirmedMutation();
        }}
      />
    </div>
  );
};

export default AdminUsersAccessSection;
