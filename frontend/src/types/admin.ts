import type { AgroPulseRole, AuthUser } from '../api/authService';

export type AdminConsoleSectionId =
  | 'overview'
  | 'users'
  | 'audit-logs'
  | 'data-dictionary'
  | 'data-quality'
  | 'sources'
  | 'metrics'
  | 'csv-lab'
  | 'geospatial';

export type ReadinessState = 'CONFIGURED' | 'NOT_CONFIGURED' | 'UNAVAILABLE' | string;

export interface AdminAiProviderReadiness {
  status: ReadinessState;
  configured_model: string;
  fallback_chain: string[];
  quota_telemetry: ReadinessState;
}

export interface AdminOperationalConfig {
  env: string;
  strict_env: boolean;
  config_valid: boolean;
  api_docs_enabled: boolean;
  admin_api_key_status: ReadinessState;
  jwt_signing_key_status: ReadinessState;
  data_gov_api_status: ReadinessState;
  rate_limiter: {
    backend: string;
    shared: boolean;
    fallback_active?: boolean;
    scope: 'shared' | 'process-local' | string;
    multi_worker_note: string;
  };
  ai_providers: {
    groq: AdminAiProviderReadiness;
    gemini: AdminAiProviderReadiness;
    fallback: {
      status: ReadinessState;
      mode: string;
    };
  };
  external_integrations: {
    background_scheduler: ReadinessState;
    smtp_password_reset: ReadinessState;
    faostat: ReadinessState;
    enam_live_settlement: ReadinessState;
    apm_log_shipping: ReadinessState;
  };
}

export interface AdminGovernanceOverview {
  users_summary: {
    total: number;
    active: number;
    by_role: Record<string, number>;
  };
  audit_summary: {
    total_events: number;
    denied_events: number;
    failed_events: number;
  };
  market_data_summary: {
    available: boolean;
    journal_mode: string;
    total_observations: number;
    earliest_arrival_date: string | null;
    latest_arrival_date: string | null;
    quarantined_records: number;
    rejected_records: number;
    ingestion_runs: number;
  };
  geospatial_governance: {
    review_queue_by_status: Record<string, number>;
    enrichment_batches_by_status: Record<string, number>;
  };
  model_summary: {
    version: string;
    r2: number;
    mae: number;
    samples: number;
    training_source: string;
    is_synthetic: boolean;
    statistical_forecast_coverage: Record<string, any>;
  };
  service_readiness: AdminOperationalConfig;
  db_reliability_snapshot?: DbReliabilitySnapshot | null;
}

export type DbReliabilitySnapshotStatus =
  | 'NOT_CHECKED'
  | 'RUNNING'
  | 'HEALTHY'
  | 'FAILED'
  | 'STALE';

export interface DbReliabilitySnapshot {
  status: DbReliabilitySnapshotStatus | string;
  scan_state: 'IDLE' | 'RUNNING' | string;
  fresh: boolean;
  stale: boolean;
  ttl_seconds: number;
  age_seconds: number | null;
  last_attempted_at: string | null;
  last_completed_at: string | null;
  last_succeeded_at: string | null;
  last_outcome: 'HEALTHY' | 'FAILED' | string | null;
  last_duration_ms: number | null;
  trigger_source: string | null;
  error: string | null;
  app_db_integrity?: {
    integrity?: string;
    foreign_key_issues?: number;
    journal_mode?: string;
    schema_version?: number;
  } | null;
  market_db_integrity?: {
    exists?: boolean;
    integrity?: string | null;
    foreign_key_issues?: number | null;
    journal_mode?: string | null;
  } | null;
  checks_executed_on_request: boolean;
}

export interface TriggerDbReliabilityScanResponse {
  started: boolean;
  already_running: boolean;
  rejected_reason?: string;
  snapshot: DbReliabilitySnapshot;
}

export interface DataDictionaryField {
  name: string;
  type: string;
  unit: string;
  description: string;
  required?: boolean;
}

export interface DataDictionaryDataset {
  dataset_id: string;
  database: string;
  table: string;
  source_name: string;
  data_classification: string;
  unit_standards: string[];
  comparable_across_units: boolean;
  notes: string;
  fields: DataDictionaryField[];
}

export interface AdminDataDictionaryResponse {
  unit_comparability_policy: {
    direct_cross_unit_comparison_allowed: boolean;
    conversion_required: boolean;
    rule: string;
  };
  datasets: DataDictionaryDataset[];
}

export interface MarketQualityRecordItem {
  id: number;
  record_status: 'QUARANTINED' | 'REJECTED' | string;
  arrival_date: string | null;
  state: string | null;
  district: string | null;
  market: string | null;
  commodity: string | null;
  reason: string;
  source_dataset_id: string | null;
  ingested_at: string | null;
  has_raw_payload: boolean;
}

export interface MarketQualityReasonCount {
  reason: string;
  count: number;
}

export interface AdminQualityMarketRecordsResponse {
  record_type: 'quarantined' | 'rejected';
  total: number;
  limit: number;
  offset: number;
  read_only: boolean;
  auto_repair_enabled: boolean;
  reason_summary: MarketQualityReasonCount[];
  items: MarketQualityRecordItem[];
}

export interface AdminRouteMetric {
  count: number;
  '2xx': number;
  '4xx': number;
  '5xx': number;
  rate_limited: number;
  avg_ms: number;
  max_ms: number;
}

export interface AdminDbMetric {
  count: number;
  errors: number;
  avg_ms: number;
  max_ms: number;
}

export interface AdminForecastMetric {
  count: number;
  cache_hits: number;
  cache_misses: number;
  avg_ms: number;
  max_ms: number;
}

export interface AdminCacheStats {
  current_entries?: number;
  size?: number;
  max_entries?: number;
  maxsize?: number;
  ttl_seconds?: number;
  hits?: number;
  misses?: number;
  hit_rate?: number;
  [key: string]: unknown;
}

export interface AdminMetricsResponse {
  metrics: {
    http: {
      requests_total: number;
      errors_4xx: number;
      errors_5xx: number;
      rate_limit_rejections: number;
      error_rate: number;
      routes: Record<string, AdminRouteMetric>;
    };
    database: Record<string, AdminDbMetric>;
    forecasts: Record<string, AdminForecastMetric>;
    external_provider_failures: Record<string, number>;
  };
  caches: {
    statistical_forecast: AdminCacheStats;
    ml_predict: AdminCacheStats;
  };
  rate_limiter: {
    backend: string;
    configured_backend?: string;
    shared: boolean;
    fallback_active?: boolean;
    fallback_count?: number;
  };
}

export interface AdminDbReliabilityResponse {
  app_db: {
    journal_mode: string;
    schema_version: number;
    integrity: string | null;
    foreign_key_issues: number | null;
    wal_size_bytes: number;
  };
  market_db: {
    journal_mode: string | null;
    integrity: string | null;
    foreign_key_issues: number | null;
  };
  snapshot?: DbReliabilitySnapshot;
}

export interface ExternalBenchmarkSourceSummary {
  source_id: string;
  benchmark_type: string;
  currency: string;
  measurement_unit: string;
  observations: number;
  earliest_date: string | null;
  latest_date: string | null;
  mapped_rows: number;
  unmapped_rows: number;
}

export interface ExternalWeatherSourceSummary {
  source_id: string;
  observations: number;
  distinct_markets: number;
  distinct_parameters: number;
  earliest_date: string | null;
  latest_date: string | null;
}

export interface ExternalPartitionOutcomeItem {
  id: number;
  run_id: number;
  source_id: string;
  partition_key: string;
  status: string;
  available_count: number | null;
  fetched_count: number;
  accepted_count: number;
  inserted_count: number;
  duplicate_count: number;
  rejected_count: number;
  watermark_advanced: number;
  completed_date: string | null;
  error_message: string | null;
  recorded_at: string;
}

export interface ExternalImportRunItem {
  id: number;
  source_dataset_id: string;
  source_name: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  fetched_count: number;
  accepted_count: number;
  inserted_count: number;
  updated_count: number;
  rejected_count: number;
  duplicate_count: number;
  quarantined_count: number;
  date_from?: string | null;
  date_to?: string | null;
  window_complete?: number;
  error_message?: string | null;
  partition_outcomes?: ExternalPartitionOutcomeItem[];
}

export interface ExternalSourcesStatusResponse {
  international_benchmarks: ExternalBenchmarkSourceSummary[];
  weather_daily_observations: ExternalWeatherSourceSummary[];
  nasa_power_provenance: {
    measurement_type: string;
    data_representation: string;
    observation_method: string;
    is_direct_station_measurement: boolean;
  };
  raw_payload_counts: Array<{ source_id: string; payloads: number }>;
  rejected_counts: Array<{ source_id: string; rejected: number }>;
  watermarks: Array<{
    source_id: string;
    partition_key: string;
    last_completed_date?: string | null;
    updated_at?: string | null;
    [key: string]: unknown;
  }>;
  recent_import_runs: ExternalImportRunItem[];
  recent_partition_outcomes: ExternalPartitionOutcomeItem[];
}

export interface ExternalImportRunsResponse {
  total: number;
  limit: number;
  offset: number;
  items: ExternalImportRunItem[];
}

export interface UploadPreviewResult {
  valid: boolean;
  training_executed: boolean;
  artifacts_modified: boolean;
  filename: string;
  size_bytes: number;
  sha256: string;
  total_valid_rows: number;
  required_columns: string[];
  sample_rows: Array<{
    rainfall: number;
    temperature: number;
    demand: number;
    region_id: number;
    price: number;
  }>;
  value_ranges: Record<string, { min: number; max: number }>;
  current_model_version: string;
  predicted_next_version: string;
  confirmation_notice: string;
}

export type AdminAccountStatus = 'ACTIVE' | 'DEACTIVATED' | 'SUSPENDED';

export interface AdminUsersListResponse {
  total: number;
  limit?: number;
  offset?: number;
  items: AuthUser[];
}

export interface AdminCreateUserPayload {
  email: string;
  password: string;
  display_name: string;
  role: AgroPulseRole;
}

export type AuditLogOutcome = 'SUCCESS' | 'DENIED' | 'FAILED';

export interface AdminAuditLogItem {
  id: string;
  timestamp: string;
  actor_user_id: string | null;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  outcome: AuditLogOutcome | string;
  metadata: Record<string, unknown>;
  correlation_id: string;
}

export interface AdminAuditLogsResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminAuditLogItem[];
}
