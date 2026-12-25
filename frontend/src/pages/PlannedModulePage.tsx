import React from 'react';
import { ArrowRight, Layers, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, DataStateBanner } from '../components/ui';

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
        <DataStateBanner
          tone="info"
          title={`Route Prepared in Shared Shell — Full Workflow Scheduled for ${milestone}`}
          detail={`Approved design reference: Figma page "${figmaPage}". P0.1 establishes the shared semantic tokens, navigation, and route boundary without fabricating unimplemented backend calculations or directories.`}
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
