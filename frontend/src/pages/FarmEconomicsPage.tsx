import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { FarmEconomicsView } from '../components/economics/FarmEconomicsView';

export const FarmEconomicsPage: React.FC = () => {
  return (
    <AppShell
      title="Farm Economics & Profit Intelligence"
      subtitle="Transparent cultivation budgeting, selling costs, break-even analysis, and scenario comparison"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'Farm Economics' },
      ]}
    >
      <FarmEconomicsView />
    </AppShell>
  );
};

export default FarmEconomicsPage;
