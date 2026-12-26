import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { CrossMandiIntelligenceView } from '../components/markets/CrossMandiIntelligenceView';

export const MarketComparisonPage: React.FC = () => {
  return (
    <AppShell
      title="Market Comparison"
      subtitle="Verified AGMARKNET cross-mandi price spreads & observed market opportunities"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'Market Intelligence', to: '/markets' },
        { label: 'Market Comparison' },
      ]}
    >
      <CrossMandiIntelligenceView />
    </AppShell>
  );
};

export default MarketComparisonPage;
