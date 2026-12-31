import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { GroundedAssistantView } from '../components/assistant/GroundedAssistantView';

export const GroundedAssistantPage: React.FC = () => {
  return (
    <AppShell
      title="AI Agricultural Assistant"
      subtitle="Your agricultural decisions, backed by verified data."
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'AI Assistant' }]}
    >
      <GroundedAssistantView />
    </AppShell>
  );
};

export default GroundedAssistantPage;
