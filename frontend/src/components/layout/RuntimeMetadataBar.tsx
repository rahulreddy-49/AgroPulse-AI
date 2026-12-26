import React from 'react';
import { RefreshCw } from 'lucide-react';
import { formatIndianNumber } from '../../utils/formatters';
import { useRuntimeMetadata } from '../../hooks/useRuntimeMetadata';
import { Badge, IconButton } from '../ui';

export const RuntimeMetadataBar: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { health, modelInfo, coverage, refresh } = useRuntimeMetadata(true);

  const healthLabel =
    health.status === 'loading'
      ? 'Health: Checking...'
      : health.status === 'ready' && health.data
        ? `DB ${health.data.database_ready ? 'Ready' : 'Degraded'} (${health.data.status})`
        : health.status === 'unavailable'
          ? 'Backend Unavailable'
          : 'Backend Unreachable';

  const healthTone =
    health.status === 'ready' && health.data?.database_ready && health.data?.app_db_ready !== false
      ? 'verified'
      : health.status === 'loading'
        ? 'neutral'
        : health.status === 'error'
          ? 'error'
          : 'warning';

  const modelVersion =
    modelInfo.status === 'loading'
      ? 'Loading...'
      : modelInfo.status === 'ready' && modelInfo.data
        ? `v${modelInfo.data.version}${Number.isFinite(modelInfo.data.r2) ? ` · R² ${modelInfo.data.r2.toFixed(4)}` : ''}`
        : 'Unavailable';

  const modelTone =
    modelInfo.status === 'ready' && modelInfo.data
      ? modelInfo.data.is_synthetic
        ? 'illustrative'
        : 'live'
      : modelInfo.status === 'loading'
        ? 'neutral'
        : 'error';

  const coverageText =
    coverage.status === 'loading'
      ? 'Coverage: Loading...'
      : coverage.status === 'ready' && coverage.data
        ? `${formatIndianNumber(coverage.data.total_observations)} AGMARKNET obs (${coverage.data.latest_arrival_date ?? 'N/A'})`
        : 'Coverage: Unavailable';

  return (
    <div
      aria-label="Live runtime metadata"
      className={`min-w-0 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-3 py-2 flex flex-wrap items-center justify-between gap-2 ${
        compact ? 'text-[11px]' : 'text-xs'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2 min-w-0">
        <Badge tone={healthTone}>{healthLabel}</Badge>
        <Badge tone={modelTone}>Legacy Model: {modelVersion}</Badge>
        <Badge tone={coverage.status === 'ready' ? 'verified' : 'neutral'}>{coverageText}</Badge>
        {health.status === 'ready' && health.data?.rate_limiter_scope ? (
          <Badge tone={health.data.rate_limiter_scope === 'shared' ? 'verified' : 'neutral'}>
            {health.data.rate_limiter_scope === 'shared' ? 'Shared Limiter' : 'Process-Local Limiter'}
          </Badge>
        ) : null}
        {!compact ? (
          <span className="text-[11px] text-[var(--ap-text-muted)]">
            {health.status === 'ready' && health.data?.external_providers_status
              ? `External Providers: ${health.data.external_providers_status}`
              : 'AI Provider Telemetry: Not exposed by `/health`'}
          </span>
        ) : null}
      </div>
      <IconButton
        ariaLabel="Refresh live runtime metadata"
        variant="subtle"
        onClick={() => {
          void refresh();
        }}
        className="!min-w-[36px] !min-h-[36px]"
      >
        <RefreshCw size={14} />
      </IconButton>
    </div>
  );
};
