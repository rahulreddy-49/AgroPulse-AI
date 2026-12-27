import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { MarketplacePrepView } from '../components/marketplace/MarketplacePrepView';

export const MarketplacePrepPage: React.FC = () => {
  return (
    <AppShell
      title="Marketplace Preparation Workspace"
      subtitle="Pre-mandi produce lots, internal dispatch notes, manual buyer offers, logistics & warehouse plans (non-financial)"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'My Workspace', to: '/workspace' },
        { label: 'Marketplace Prep' },
      ]}
    >
      <MarketplacePrepView />
    </AppShell>
  );
};

export default MarketplacePrepPage;
