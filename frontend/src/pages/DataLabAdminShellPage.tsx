import React, { useMemo, useState } from 'react';
import {
  Activity,
  BookOpen,
  Database,
  FileSpreadsheet,
  LayoutDashboard,
  MapPinned,
  RefreshCw,
  Shield,
  ShieldAlert,
  Users,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import DataUpload from '../components/DataUpload';
import { AdminAuditLogsSection } from '../components/admin/AdminAuditLogsSection';
import { AdminDataDictionarySection } from '../components/admin/AdminDataDictionarySection';
import { AdminDataQualitySection } from '../components/admin/AdminDataQualitySection';
import { AdminOperationalMetricsSection } from '../components/admin/AdminOperationalMetricsSection';
import { AdminOverviewSection } from '../components/admin/AdminOverviewSection';
import { AdminSourcesMonitoringSection } from '../components/admin/AdminSourcesMonitoringSection';
import { AdminUsersAccessSection } from '../components/admin/AdminUsersAccessSection';
import {
  ADMIN_CONSOLE_SECTIONS,
  resolveAdminSection,
} from '../components/admin/adminConsoleHelpers';
import { GeoEnrichmentAdminCard } from '../components/admin/GeoEnrichmentAdminCard';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, TabBar, type TabBarItem } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useRuntimeMetadata } from '../hooks/useRuntimeMetadata';
import type { AdminConsoleSectionId } from '../types/admin';

const SECTION_ICONS: Record<AdminConsoleSectionId, React.ReactNode> = {
  overview: <LayoutDashboard size={14} />,
  users: <Users size={14} />,
  'audit-logs': <Shield size={14} />,
  'data-dictionary': <BookOpen size={14} />,
  'data-quality': <ShieldAlert size={14} />,
  sources: <Database size={14} />,
  metrics: <Activity size={14} />,
  'csv-lab': <FileSpreadsheet size={14} />,
  geospatial: <MapPinned size={14} />,
};

export const DataLabAdminShellPage: React.FC = () => {
  const { health, modelInfo, coverage, lastFetchedAt, refresh } = useRuntimeMetadata(true);
  const { hasPermission } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [modelUpdatedTick, setModelUpdatedTick] = useState(0);

  const activeSection = useMemo(
    () => resolveAdminSection(searchParams.get('section')),
    [searchParams]
  );

  const handleSelectSection = (nextId: string) => {
    const resolved = resolveAdminSection(nextId);
    if (resolved === activeSection) return;
    const nextParams = new URLSearchParams(searchParams);
    if (resolved === 'overview') {
      nextParams.delete('section');
    } else {
      nextParams.set('section', resolved);
    }
    setSearchParams(nextParams);
  };

  const tabItems: TabBarItem[] = useMemo(
    () =>
      ADMIN_CONSOLE_SECTIONS.map((sec) => ({
        id: sec.id,
        label: sec.label,
        icon: SECTION_ICONS[sec.id],
      })),
    []
  );

  const activeMeta = useMemo(
    () => ADMIN_CONSOLE_SECTIONS.find((s) => s.id === activeSection) ?? ADMIN_CONSOLE_SECTIONS[0],
    [activeSection]
  );

  return (
    <AppShell
      title="Data Lab & Admin"
      subtitle={activeMeta.description}
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Data Lab & Admin' }]}
      headerActions={
        <Button
          variant="secondary"
          size="sm"
          iconLeft={<RefreshCw size={14} />}
          onClick={() => {
            void refresh();
          }}
        >
          Refresh Metadata
        </Button>
      }
    >
      <div className="space-y-4 min-w-0 w-full max-w-full">
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <TabBar
            items={tabItems}
            activeId={activeSection}
            onChange={handleSelectSection}
            ariaLabel="Data Lab and Admin console sections"
            className="w-full"
          />
        </div>

        {activeSection === 'overview' ? (
          <AdminOverviewSection
            runtimeHealth={health}
            runtimeModelInfo={modelInfo}
            runtimeCoverage={coverage}
            runtimeLastFetchedAt={lastFetchedAt}
            onRefreshRuntime={refresh}
          />
        ) : null}

        {activeSection === 'users' ? (
          <AdminUsersAccessSection
            canManageUsers={hasPermission('ADMIN_USER_MANAGE')}
            urlSearchParams={searchParams}
            onUpdateSearchParams={(updater, replace = false) =>
              setSearchParams((prev) => updater(new URLSearchParams(prev)), { replace })
            }
          />
        ) : null}

        {activeSection === 'audit-logs' ? (
          <AdminAuditLogsSection
            canReadAuditLogs={hasPermission('ADMIN_AUDIT_READ')}
            urlSearchParams={searchParams}
            onUpdateSearchParams={(updater, replace = false) =>
              setSearchParams((prev) => updater(new URLSearchParams(prev)), { replace })
            }
          />
        ) : null}

        {activeSection === 'data-dictionary' ? <AdminDataDictionarySection /> : null}

        {activeSection === 'data-quality' ? <AdminDataQualitySection /> : null}

        {activeSection === 'sources' ? <AdminSourcesMonitoringSection /> : null}

        {activeSection === 'metrics' ? <AdminOperationalMetricsSection /> : null}

        {activeSection === 'csv-lab' ? (
          <Card
            title="Administrator CSV Model Retraining Lab"
            subtitle="Dry-run preview (/upload/preview) and authenticated retraining (/upload with optional SHA-256 verification)"
            badge={<Badge tone="illustrative">Admin Protected</Badge>}
          >
            <DataUpload
              key={modelUpdatedTick}
              onModelUpdated={() => {
                setModelUpdatedTick((t) => t + 1);
                void refresh();
              }}
            />
          </Card>
        ) : null}

        {activeSection === 'geospatial' ? <GeoEnrichmentAdminCard /> : null}
      </div>
    </AppShell>
  );
};

export default DataLabAdminShellPage;
