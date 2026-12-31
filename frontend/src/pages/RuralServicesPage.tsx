import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { RuralServicesView } from '../components/services/RuralServicesView';

export const RuralServicesPage: React.FC = () => {
  return (
    <AppShell
      title="Rural Services & Kisan Suvidha"
      subtitle="Verified 1800-180-1551 helpline prep, PMFBY ceiling estimator, central scheme portals & transparent live-directory disclosures"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'Rural Services & Kisan Suvidha' },
      ]}
    >
      <RuralServicesView />
    </AppShell>
  );
};

export default RuralServicesPage;
