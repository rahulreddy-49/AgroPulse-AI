import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { LayoutDashboard, TrendingUp, CloudRain, ShoppingCart, MessageSquare, UploadCloud, MapPin, Search } from 'lucide-react';
import WeatherPanel from '../components/WeatherPanel';
import PricePrediction from '../components/PredictionCard';
import MarketCharts from '../components/MarketCharts';
import AITutor from '../components/AITutor';
import DataUpload from '../components/DataUpload';
import { getMarketData } from '../api/service';

const Dashboard = () => {
  const [activeTab, setActiveTab] = useState('overview');
  const [metrics, setMetrics] = useState({
    avg_price: 0,
    high_price: 0,
    low_price: 0,
    volatility: 0,
    demand_index: 0
  });

  const [location, setLocation] = useState({
    country: 'Global',
    state: 'All States',
    district: 'All Districts',
    market: 'Main Market'
  });

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 300000); // 5 mins
    return () => clearInterval(interval);
  }, [location]);

  const fetchMetrics = async () => {
    try {
      const data = await getMarketData();
      setMetrics(data);
    } catch (err) {
      console.error("Failed to fetch market data", err);
    }
  };

  const menuItems = [
    { id: 'overview', icon: LayoutDashboard, label: 'Overview' },
    { id: 'prediction', icon: TrendingUp, label: 'Price Prediction' },
    { id: 'weather', icon: CloudRain, label: 'Live Weather' },
    { id: 'market', icon: ShoppingCart, label: 'Market Trends' },
    { id: 'upload', icon: UploadCloud, label: 'Retrain Model' },
  ];

  return (
    <div className="flex min-h-screen bg-[#073024] text-emerald-50">
      {/* Sidebar */}
      <motion.aside 
        initial={{ x: -100, opacity: 0 }}
        animate={{ x: 0, opacity: 1 }}
        className="w-20 lg:w-64 bg-[#051f18] border-r border-emerald-900/50 flex flex-col p-4 z-20"
      >
        <div className="flex items-center gap-3 px-2 mb-10">
          <div className="p-2 bg-emerald-500 rounded-lg">
            <Sprout className="text-white" />
          </div>
          <span className="hidden lg:block font-black text-xl tracking-tighter text-leaf-green">AgroPulse_AI</span>
        </div>

        <nav className="flex-1 space-y-2">
          {menuItems.map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center gap-4 p-3 rounded-xl transition-all ${
                activeTab === item.id 
                ? 'bg-emerald-500/20 text-leaf-green border-l-4 border-leaf-green' 
                : 'text-emerald-300/60 hover:bg-white/5'
              }`}
            >
              <item.icon size={24} />
              <span className="hidden lg:block font-medium">{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="mt-auto p-4 glass rounded-2xl hidden lg:block">
          <p className="text-xs text-emerald-400 mb-2">System Status</p>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 bg-leaf-green rounded-full animate-pulse" />
            <span className="text-[10px] font-bold uppercase tracking-widest">Model Online</span>
          </div>
        </div>
      </motion.aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-4 md:p-8 space-y-8 relative">
        <header className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-1">
            <h1 className="text-3xl font-black text-white">Agriculture Intel Dashboard</h1>
            <p className="text-emerald-400/80">Monitor Real-time Analytics & AI Insights</p>
          </div>

          <div className="flex flex-wrap items-center gap-4 glass p-2 rounded-2xl">
            <div className="flex items-center gap-2 border-r border-emerald-800 pr-4">
              <MapPin className="text-golden-yellow" size={18} />
              <select 
                value={location.country} 
                onChange={e => setLocation({...location, country: e.target.value})}
                className="bg-transparent border-none outline-none text-sm font-semibold"
              >
                <option value="Global">Global</option>
                <option value="USA">USA</option>
                <option value="India">India</option>
              </select>
            </div>
            <div className="flex items-center gap-2 border-r border-emerald-800 pr-4">
              <select 
                className="bg-transparent border-none outline-none text-sm font-semibold"
                defaultValue="All States"
              >
                <option>All States</option>
                <option>California</option>
                <option>Maharashtra</option>
              </select>
            </div>
            <div className="flex items-center gap-2">
              <Search className="text-emerald-400" size={18} />
              <input 
                type="text" 
                placeholder="Search market..."
                className="bg-transparent border-none outline-none text-sm w-32"
              />
            </div>
          </div>
        </header>

        {/* Overview Metrics */}
        {activeTab === 'overview' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <MetricCard title="Predicted Price" value={`$${metrics.avg_price}`} subValue="+2.5% vs Last Week" trend="up" color="emerald" />
            <MetricCard title="Market Trend" value={metrics.volatility < 0.25 ? "Stable" : "Rising"} subValue="Bullish Momentum" trend="up" color="golden-yellow" />
            <MetricCard title="Volatility Index" value={metrics.volatility} subValue="Lower than average" trend="down" color="sky" />
            <MetricCard title="Demand Index" value={`${metrics.demand_index}/10`} subValue="High interest levels" trend="up" color="purple" />
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* Main Panel */}
          <div className="lg:col-span-8 space-y-8">
            <div className="glass p-6 rounded-3xl min-h-100">
              {activeTab === 'overview' && <MarketCharts size="large" />}
              {activeTab === 'prediction' && <PricePrediction />}
              {activeTab === 'market' && <MarketCharts variant="detailed" />}
              {activeTab === 'upload' && <DataUpload />}
              {activeTab === 'weather' && <WeatherPanel fullPage={true} />}
            </div>
          </div>

          {/* Side Panel */}
          <div className="lg:col-span-4 space-y-8">
            <WeatherPanel />
            <div className="glass-emerald p-6 rounded-3xl border-emerald-400/20">
              <h3 className="text-lg font-bold mb-4 flex items-center gap-2">
                <TrendingUp size={20} className="text-leaf-green" />
                Quick Insights
              </h3>
              <ul className="space-y-4">
                <li className="p-3 bg-white/5 rounded-xl text-sm leading-relaxed border border-white/5">
                  <span className="text-golden-yellow font-bold">PRO TIP:</span> Harvesting Wheat in the next 10 days could maximize profit based on current shortage predictions.
                </li>
                <li className="p-3 bg-white/5 rounded-xl text-sm leading-relaxed border border-white/5">
                  <span className="text-emerald-400 font-bold">MARKET:</span> Soybean demand is up 15% in North America.
                </li>
              </ul>
            </div>
          </div>
        </div>

        {/* Global Floating AI Tutor */}
        <AITutor />
      </main>
    </div>
  );
};

const MetricCard = ({ title, value, subValue, trend, color }: any) => {
  const colors: any = {
    emerald: 'bg-emerald-500',
    'golden-yellow': 'bg-amber-500',
    sky: 'bg-sky-500',
    purple: 'bg-purple-500'
  };

  return (
    <motion.div 
      whileHover={{ scale: 1.02, y: -5 }}
      className="glass p-6 rounded-3xl relative overflow-hidden group"
    >
      <div className={`absolute top-0 right-0 w-32 h-32 ${colors[color]} opacity-10 rounded-full -mr-16 -mt-16 transition-transform group-hover:scale-150 duration-700`} />
      <p className="text-emerald-300 font-medium text-sm mb-1">{title}</p>
      <h3 className="text-3xl font-black text-white mb-2">{value}</h3>
      <div className="flex items-center gap-1 text-xs">
        <span className={trend === 'up' ? 'text-leaf-green' : 'text-rose-400'}>
          {subValue}
        </span>
      </div>
    </motion.div>
  );
};

const Sprout = ({ className, size }: any) => <LayoutDashboard className={className} size={size} />;

export default Dashboard;
