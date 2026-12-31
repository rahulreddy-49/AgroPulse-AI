import React from 'react';
import { AppShell } from '../components/layout/AppShell';
import { WeatherIntelligenceView, type WeatherViewTab } from '../components/weather/WeatherIntelligenceView';

export interface WeatherIntelligencePageProps {
  initialTab?: WeatherViewTab;
}

export const WeatherIntelligencePage: React.FC<WeatherIntelligencePageProps> = ({
  initialTab = 'overview',
}) => {
  const isHistoricalAlias = initialTab === 'historical';

  return (
    <AppShell
      title={isHistoricalAlias ? 'Historical Climate Intelligence' : 'Weather & Climate Intelligence'}
      subtitle="Open-Meteo live conditions & 7-day forecast separated strictly from NASA POWER gridded historical climate"
      breadcrumbs={[
        { label: 'AgroPulse AI', to: '/' },
        { label: isHistoricalAlias ? 'Climate History' : 'Weather & Climate' },
      ]}
    >
      <WeatherIntelligenceView initialTab={initialTab} />
    </AppShell>
  );
};

export default WeatherIntelligencePage;
