import React from 'react';
import { Link } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { CrossMandiIntelligenceView } from '../components/markets/CrossMandiIntelligenceView';
import { PageHeader } from '../components/ui';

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
      <div className="space-y-4 sm:space-y-5 min-w-0">
        <PageHeader
          title="Multi-Mandi Market Comparison"
          subtitle="Same canonical crop, compatible variety/grade, uniform INR/quintal unit, and explicit date-gap checks"
          heroScene="mandi-market"
          statusBadge={{ label: 'Verified Cohort Rules', tone: 'verified' }}
          actions={
            <Link
              to="/markets"
              className="min-h-[44px] inline-flex items-center rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-2 text-xs font-bold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)]"
            >
              Back to Market Intelligence
            </Link>
          }
        />
        <CrossMandiIntelligenceView />
      </div>
    </AppShell>
  );
};

export default MarketComparisonPage;
