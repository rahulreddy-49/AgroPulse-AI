import React from 'react';
import {
  BarChart3,
  Bot,
  CloudRain,
  Coins,
  Database,
  Globe,
  LayoutDashboard,
  PhoneCall,
  Scale,
  Sprout,
  Store,
  TrendingUp,
} from 'lucide-react';
import type { NavIconKey } from '../../config/navigation';

export const ModuleIcon: React.FC<{ icon: NavIconKey; size?: number; className?: string }> = ({
  icon,
  size = 18,
  className = '',
}) => {
  switch (icon) {
    case 'dashboard':
      return <LayoutDashboard size={size} className={className} />;
    case 'markets':
      return <BarChart3 size={size} className={className} />;
    case 'compare':
      return <Scale size={size} className={className} />;
    case 'marketplace':
      return <Store size={size} className={className} />;
    case 'forecasts':
      return <TrendingUp size={size} className={className} />;
    case 'weather':
      return <CloudRain size={size} className={className} />;
    case 'economics':
      return <Coins size={size} className={className} />;
    case 'cropSoil':
      return <Sprout size={size} className={className} />;
    case 'services':
      return <PhoneCall size={size} className={className} />;
    case 'assistant':
      return <Bot size={size} className={className} />;
    case 'explorer':
      return <Globe size={size} className={className} />;
    case 'admin':
      return <Database size={size} className={className} />;
  }
};
