import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { WorkspaceHubView } from '../components/workspace/WorkspaceHubView';

export const WorkspacePage: React.FC = () => {
  return (
    <AppShell
      title="My Agricultural Workspace"
      subtitle="Saved mandis, preferred crops, customizable dashboard widgets & recent activity"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'Dashboard', to: '/dashboard' },
        { label: 'My Workspace' },
      ]}
    >
      <WorkspaceHubView />
    </AppShell>
  );
};

export default WorkspacePage;
