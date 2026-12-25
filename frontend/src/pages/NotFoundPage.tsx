import React from 'react';
import { Home } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { Button, EmptyState } from '../components/ui';

export const NotFoundPage: React.FC = () => {
  const { pathname } = useLocation();
  const navigate = useNavigate();

  return (
    <AppShell
      title="Page Not Found"
      subtitle="The requested route does not match an active AgroPulse module"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Not Found' }]}
    >
      <EmptyState
        title={`No module matched "${pathname}"`}
        description="Choose a module from the navigation rail, use Search Modules above, or return to your AgroPulse workspace."
        action={
          <div className="flex flex-wrap justify-center gap-2">
            <Button variant="primary" iconLeft={<Home size={14} />} onClick={() => navigate('/')}>
              Landing Home
            </Button>
            <Button variant="secondary" onClick={() => navigate('/dashboard')}>
              Open Dashboard
            </Button>
          </div>
        }
      />
    </AppShell>
  );
};

export default NotFoundPage;
