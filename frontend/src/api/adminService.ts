import api from './service';
import type { AgroPulseRole, AuthUser } from './authService';
import type {
  AdminAccountStatus,
  AdminAuditLogsResponse,
  AdminCreateUserPayload,
  AdminDataDictionaryResponse,
  AdminDbReliabilityResponse,
  AdminGovernanceOverview,
  AdminMetricsResponse,
  AdminOperationalConfig,
  AdminQualityMarketRecordsResponse,
  AdminUsersListResponse,
  ExternalImportRunsResponse,
  ExternalSourcesStatusResponse,
  TriggerDbReliabilityScanResponse,
} from '../types/admin';

export const fetchAdminGovernanceOverview = async (
  signal?: AbortSignal
): Promise<AdminGovernanceOverview> => {
  const { data } = await api.get<AdminGovernanceOverview>('/admin/governance/overview', {
    signal,
    timeout: 30000,
  });
  return data;
};

export const fetchAdminOperationalConfig = async (
  signal?: AbortSignal
): Promise<AdminOperationalConfig> => {
  const { data } = await api.get<AdminOperationalConfig>('/admin/config/operational', { signal });
  return data;
};

export const fetchAdminDataDictionary = async (
  signal?: AbortSignal
): Promise<AdminDataDictionaryResponse> => {
  const { data } = await api.get<AdminDataDictionaryResponse>('/admin/data-dictionary', { signal });
  return data;
};

export const fetchAdminQualityMarketRecords = async (
  params: {
    record_type?: 'quarantined' | 'rejected';
    source_id?: string;
    commodity?: string;
    state?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<AdminQualityMarketRecordsResponse> => {
  const boundedLimit = Math.max(1, Math.min(Number(params.limit ?? 25) || 25, 100));
  const boundedOffset = Math.max(0, Number(params.offset ?? 0) || 0);
  const queryParams: Record<string, string | number> = {
    record_type: params.record_type === 'rejected' ? 'rejected' : 'quarantined',
    limit: boundedLimit,
    offset: boundedOffset,
  };
  if (params.source_id?.trim()) queryParams.source_id = params.source_id.trim();
  if (params.commodity?.trim()) queryParams.commodity = params.commodity.trim();
  if (params.state?.trim()) queryParams.state = params.state.trim();

  const { data } = await api.get<AdminQualityMarketRecordsResponse>('/admin/quality/market-records', {
    params: queryParams,
    signal,
  });
  return data;
};

export const fetchAdminMetrics = async (signal?: AbortSignal): Promise<AdminMetricsResponse> => {
  const { data } = await api.get<AdminMetricsResponse>('/admin/metrics', {
    signal,
    timeout: 30000,
  });
  return data;
};

export const fetchAdminDbReliability = async (
  signal?: AbortSignal
): Promise<AdminDbReliabilityResponse> => {
  const { data } = await api.get<AdminDbReliabilityResponse>('/admin/db/reliability', {
    signal,
    timeout: 15000,
  });
  return data;
};

export const triggerAdminDbReliabilityScan = async (
  signal?: AbortSignal
): Promise<TriggerDbReliabilityScanResponse> => {
  const { data } = await api.post<TriggerDbReliabilityScanResponse>(
    '/admin/db/reliability/scan',
    {},
    {
      signal,
      timeout: 15000,
    }
  );
  return data;
};

export const fetchExternalSourcesStatus = async (
  signal?: AbortSignal
): Promise<ExternalSourcesStatusResponse> => {
  const { data } = await api.get<ExternalSourcesStatusResponse>('/external/sources/status', { signal });
  return data;
};

export const fetchExternalImportRuns = async (
  params: {
    source_id?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<ExternalImportRunsResponse> => {
  const boundedLimit = Math.max(1, Math.min(Number(params.limit ?? 20) || 20, 100));
  const boundedOffset = Math.max(0, Number(params.offset ?? 0) || 0);
  const queryParams: Record<string, string | number> = {
    limit: boundedLimit,
    offset: boundedOffset,
  };
  if (params.source_id?.trim()) queryParams.source_id = params.source_id.trim();

  const { data } = await api.get<ExternalImportRunsResponse>('/external/import-runs', {
    params: queryParams,
    signal,
  });
  return data;
};

export const fetchAdminUsers = async (
  params: {
    search?: string;
    role?: AgroPulseRole | '';
    account_status?: AdminAccountStatus | '';
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<AdminUsersListResponse> => {
  const boundedLimit = Math.max(1, Math.min(Number(params.limit ?? 25) || 25, 200));
  const boundedOffset = Math.max(0, Number(params.offset ?? 0) || 0);
  const queryParams: Record<string, string | number> = {
    limit: boundedLimit,
    offset: boundedOffset,
  };
  if (params.search?.trim()) queryParams.search = params.search.trim();
  if (params.role?.trim()) queryParams.role = params.role.trim();
  if (params.account_status?.trim()) queryParams.account_status = params.account_status.trim();

  const { data } = await api.get<AdminUsersListResponse>('/admin/users', {
    params: queryParams,
    signal,
  });
  return data;
};

export const createAdminUser = async (
  payload: AdminCreateUserPayload,
  signal?: AbortSignal
): Promise<AuthUser> => {
  const { data } = await api.post<AuthUser>('/admin/users', payload, { signal });
  return data;
};

export const updateAdminUserRole = async (
  userId: string,
  role: AgroPulseRole,
  signal?: AbortSignal
): Promise<AuthUser> => {
  const { data } = await api.patch<AuthUser>(
    `/admin/users/${encodeURIComponent(userId)}/role`,
    { role },
    { signal }
  );
  return data;
};

export const updateAdminUserStatus = async (
  userId: string,
  accountStatus: AdminAccountStatus,
  signal?: AbortSignal
): Promise<AuthUser> => {
  const { data } = await api.patch<AuthUser>(
    `/admin/users/${encodeURIComponent(userId)}/status`,
    { account_status: accountStatus },
    { signal }
  );
  return data;
};

export const fetchAdminAuditLogs = async (
  params: {
    action?: string;
    outcome?: string;
    actor_user_id?: string;
    resource_type?: string;
    from?: string;
    to?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal
): Promise<AdminAuditLogsResponse> => {
  const boundedLimit = Math.max(1, Math.min(Number(params.limit ?? 50) || 50, 200));
  const boundedOffset = Math.max(0, Number(params.offset ?? 0) || 0);
  const queryParams: Record<string, string | number> = {
    limit: boundedLimit,
    offset: boundedOffset,
  };
  if (params.action?.trim()) queryParams.action = params.action.trim();
  if (params.outcome?.trim()) queryParams.outcome = params.outcome.trim();
  if (params.actor_user_id?.trim()) queryParams.actor_user_id = params.actor_user_id.trim();
  if (params.resource_type?.trim()) queryParams.resource_type = params.resource_type.trim();
  if (params.from?.trim()) queryParams.from = params.from.trim();
  if (params.to?.trim()) queryParams.to = params.to.trim();

  const { data } = await api.get<AdminAuditLogsResponse>('/admin/audit-logs', {
    params: queryParams,
    signal,
  });
  return data;
};
