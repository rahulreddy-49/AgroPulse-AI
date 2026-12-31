import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { CropSoilIntelligenceView } from '../components/cropSoil/CropSoilIntelligenceView';

export const CropSoilIntelligencePage: React.FC = () => {
  return (
    <AppShell
      title="Crop & Soil Intelligence"
      subtitle="Canonical crop registry, user-entered Soil Health Card screening, NASA POWER root-zone moisture & educational IPM"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: 'Crop & Soil Intelligence' },
      ]}
    >
      <CropSoilIntelligenceView />
    </AppShell>
  );
};

export default CropSoilIntelligencePage;
