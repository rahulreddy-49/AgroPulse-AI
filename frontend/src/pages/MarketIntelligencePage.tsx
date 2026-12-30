import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import MarketIntelligenceView from '../components/markets/MarketIntelligenceView';

export const MarketIntelligencePage: React.FC = () => {
  return (
    <AppShell
      title="Market Intelligence"
      subtitle="Verified AGMARKNET wholesale arrivals, variety/grade segregated series & origin intelligence"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Market Intelligence' }]}
    >
      <MarketIntelligenceView />
    </AppShell>
  );
};

export default MarketIntelligencePage;
