import React from 'react';
import { Home, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { useAuth } from '../context/AuthContext';
import { Badge, Button, Card, DataStateBanner } from '../components/ui';

export const AccessDeniedPage: React.FC<{ requiredPermission?: string }> = ({ requiredPermission }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <AppShell
      title="Access Restricted"
      subtitle="Your account role does not include permission for this resource"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Access Denied' }]}
    >
      <div className="max-w-xl mx-auto space-y-4">
        <DataStateBanner
          tone="error"
          title="Permission Denied (HTTP 403)"
          detail={`Active role "${user?.role ?? 'UNKNOWN'}" cannot access administrative operations${
            requiredPermission ? ` (${requiredPermission} required)` : ''
          }. Backend authorization enforces this boundary independently.`}
        />

        <Card
          title="Role Boundary Summary"
          subtitle="Least-privilege access control across all 7 AgroPulse user roles"
          badge={<Badge tone="blocked">{user?.role ?? 'UNAUTHORIZED'}</Badge>}
        >
          <div className="flex items-start gap-2.5 text-xs text-[var(--ap-text-secondary)] mb-4">
            <ShieldAlert size={16} className="text-[var(--ap-accent-coral)] mt-0.5 shrink-0" />
            <p>
              Public market prices, statistical forecasts (`/forecasts`), and Global Explorer (`/explorer`) remain available to all roles without administrative access.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" iconLeft={<Home size={14} />} onClick={() => navigate('/dashboard')}>
              Return to Dashboard
            </Button>
            <Button variant="secondary" onClick={() => navigate('/forecasts')}>
              Open Statistical Forecasts
            </Button>
            {user ? (
              <Button variant="subtle" onClick={() => void logout()}>
                Sign Out
              </Button>
            ) : null}
          </div>
        </Card>
      </div>
    </AppShell>
  );
};

export default AccessDeniedPage;
