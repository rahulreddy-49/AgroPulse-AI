import React from 'react';
import { ArrowRight, Layers, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { AgriSceneId } from '../assets/agri/cropVisuals';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, DataStateBanner, PageHeader } from '../components/ui';

export interface PlannedModulePageProps {
  moduleName: string;
  figmaPage: string;
  milestone: string;
  description: string;
  legacyDashboardLink?: {
    label: string;
    to: string;
  };
  prerequisites: string[];
}

function resolvePlannedScene(milestone: string): AgriSceneId {
  if (milestone === 'P1.1') return 'mandi-market';
  if (milestone === 'P2.1') return 'weather-sky';
  if (milestone === 'P2.3') return 'soil-parcels';
  if (milestone === 'P3.1') return 'assistant-pulse';
  return 'farm-panorama';
}

export const PlannedModulePage: React.FC<PlannedModulePageProps> = ({
  moduleName,
  figmaPage,
  milestone,
  description,
  legacyDashboardLink,
  prerequisites,
}) => {
  const navigate = useNavigate();

  return (
    <AppShell
      title={moduleName}
      subtitle={description}
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: moduleName }]}
    >
      <div className="space-y-4">
        <PageHeader
          title={moduleName}
          subtitle={description}
          breadcrumbs={[{ label: 'Modules', to: '/dashboard' }, { label: moduleName }]}
          statusBadge={{ label: `Planned ${milestone}`, tone: 'planned' }}
          heroScene={resolvePlannedScene(milestone)}
        />

        <DataStateBanner
          tone="info"
          title={`Route Prepared in Shared Shell — Full Workflow Scheduled for ${milestone}`}
          detail={`Approved design reference: Figma page "${figmaPage}". Shared semantic tokens, visual asset framing, and route boundaries are active without fabricating unimplemented backend metrics.`}
        />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card
            title="Implementation Boundary"
            subtitle="Why this screen displays an honest planned state instead of mock metrics"
            badge={<Badge tone="planned">{milestone}</Badge>}
          >
            <ul className="space-y-2 text-xs sm:text-sm text-[var(--ap-text-secondary)]">
              {prerequisites.map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <ShieldAlert size={15} className="text-[var(--ap-accent-gold)] mt-0.5 shrink-0" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card
            title="Available Live Experiences Today"
            subtitle="Jump directly to currently backed modules while this workflow is queued"
            badge={<Badge tone="verified">Live Backed Routes</Badge>}
          >
            <div className="space-y-2.5">
              {legacyDashboardLink ? (
                <Button
                  variant="primary"
                  fullWidth
                  iconLeft={<ArrowRight size={15} />}
                  onClick={() => navigate(legacyDashboardLink.to)}
                >
                  {legacyDashboardLink.label}
                </Button>
              ) : null}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <Button
                  variant="secondary"
                  iconLeft={<Layers size={14} />}
                  onClick={() => navigate('/forecasts')}
                >
                  Statistical Forecasts
                </Button>
                <Button
                  variant="secondary"
                  iconLeft={<Layers size={14} />}
                  onClick={() => navigate('/explorer')}
                >
                  Global Explorer
                </Button>
              </div>
              <Button variant="subtle" fullWidth onClick={() => navigate('/dashboard')}>
                Open Legacy Enterprise Dashboard
              </Button>
            </div>
          </Card>
        </div>
      </div>
    </AppShell>
  );
};

export default PlannedModulePage;
