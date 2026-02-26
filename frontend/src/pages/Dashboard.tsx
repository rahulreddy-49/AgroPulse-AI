import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  LayoutDashboard, TrendingUp, CloudRain, ShoppingCart, 
  MessageSquare, UploadCloud, MapPin, Search, Sprout,
  Sun, Moon, Bell, User, LogOut, ChevronRight, ArrowUpRight, ArrowDownRight
} from 'lucide-react';
import WeatherPanel from '../components/WeatherPanel';
import PricePrediction from '../components/PredictionCard';
import MarketCharts from '../components/MarketCharts';
import AITutor from '../components/AITutor';
import DataUpload from '../components/DataUpload';
import { getMarketData } from '../api/service';

interface DashboardProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const Dashboard: React.FC<DashboardProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [activeTab, setActiveTab] = useState('overview');
  const [isLoading, setIsLoading] = useState(true);
  const [metrics, setMetrics] = useState({
    avg_price: 0,
    highest_price: 0,
    lowest_price: 0,
    volatility_index: 0,
    demand_index: 0
  });

  const [location, setLocation] = useState({
    country: 'Global',
    state: 'All States',
    district: 'All Districts',
    market: 'Main Market'
  });

  const fetchMetrics = async () => {
    try {
      const data = await getMarketData();
      setMetrics(data);
      setIsLoading(false);
    } catch (err) {
      console.error("Failed to fetch market data", err);
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 300000); // 5 mins
    return () => clearInterval(interval);
  }, [location]);

  const menuItems = [
    { id: 'overview', icon: LayoutDashboard, label: 'Overview' },
    { id: 'prediction', icon: TrendingUp, label: 'Price Prediction' },
    { id: 'weather', icon: CloudRain, label: 'Live Weather' },
    { id: 'market', icon: ShoppingCart, label: 'Market Trends' },
    { id: 'tutor', icon: MessageSquare, label: 'AI Farming Tutor' },
    { id: 'upload', icon: UploadCloud, label: 'Data Lab' },
  ];

  const MetricCard = ({ title, value, icon: Icon, trend, colorClass }: any) => (
    <motion.div 
      whileHover={{ y: -5 }}
      className={`glass p-6 rounded-[2rem] shadow-premium relative overflow-hidden group transition-all duration-300 ${isDarkMode ? 'hover:bg-slate-800' : 'hover:bg-white'}`}
    >
      <div className={`absolute -right-4 -top-4 w-24 h-24 blur-3xl opacity-10 ${colorClass}`} />
      <div className="flex justify-between items-start relative z-10">
        <div className="space-y-4">
          <p className="text-[10px] font-black tracking-widest text-slate-500 uppercase">{title}</p>
          <div className="flex items-baseline gap-2">
            <h2 className="text-3xl font-black">{isLoading ? '...' : value}</h2>
            <div className={`flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full ${trend > 0 ? 'bg-emerald-500/10 text-emerald-500' : 'bg-red-500/10 text-red-500'}`}>
              {trend > 0 ? <ArrowUpRight size={10} /> : <ArrowDownRight size={10} />}
              {Math.abs(trend)}%
            </div>
          </div>
        </div>
        <div className={`p-4 rounded-2xl ${colorClass.replace('bg-', 'text-')} bg-current bg-opacity-10`}>
          <Icon size={20} />
        </div>
      </div>
    </motion.div>
  );

  return (
    <div className={`flex min-h-screen transition-colors duration-300 ${isDarkMode ? 'bg-slate-950 text-slate-50' : 'bg-slate-50 text-slate-900'}`}>
      
      {/* Sidebar */}
      <motion.aside 
        initial={{ x: -20, opacity: 0 }}
        animate={{ x: 0, opacity: 1 }}
        className={`w-20 lg:w-72 border-r transition-colors ${isDarkMode ? 'bg-slate-900/50 border-slate-800' : 'bg-white border-slate-200'} flex flex-col p-6 z-20`}
      >
        <div className="flex items-center gap-4 mb-12 px-2">
          <div className="w-12 h-12 bg-emerald-500 rounded-2xl flex items-center justify-center shadow-lg shadow-emerald-500/20">
            <Sprout className="text-white" />
          </div>
          <span className="hidden lg:block font-black text-2xl tracking-tighter text-emerald-500">AgroPulse AI</span>
        </div>

        <nav className="flex-1 space-y-3">
          {menuItems.map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center gap-4 p-4 rounded-2xl transition-all group ${
                activeTab === item.id 
                ? 'bg-emerald-500 text-white shadow-lg shadow-emerald-500/30' 
                : 'text-slate-500 hover:bg-emerald-500/5 hover:text-emerald-500'
              }`}
            >
              <item.icon size={22} className={activeTab === item.id ? 'animate-pulse' : ''} />
              <span className="hidden lg:block font-bold">{item.label}</span>
              {activeTab === item.id && <ChevronRight size={16} className="ml-auto hidden lg:block" />}
            </button>
          ))}
        </nav>

        <div className={`mt-auto p-5 rounded-3xl ${isDarkMode ? 'bg-slate-800/50' : 'bg-slate-100'} hidden lg:block border border-transparent hover:border-emerald-500/30 transition-all`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="relative">
              <div className="w-10 h-10 bg-slate-400 rounded-full" />
              <div className="absolute bottom-0 right-0 w-3 h-3 bg-emerald-500 border-2 border-white rounded-full" />
            </div>
            <div>
              <p className="text-sm font-bold">Admin User</p>
              <p className="text-[10px] text-slate-400 font-medium">Enterprise Plan</p>
            </div>
          </div>
          <button className="w-full flex items-center justify-center gap-2 p-2 text-xs font-bold text-red-500 hover:bg-red-500/10 rounded-xl transition-all">
            <LogOut size={14} /> Logout
          </button>
        </div>
      </motion.aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto no-scrollbar relative flex flex-col">
        {/* Top Header */}
        <header className={`sticky top-0 z-10 px-8 py-6 flex items-center justify-between backdrop-blur-md transition-colors ${isDarkMode ? 'bg-slate-950/80' : 'bg-slate-50/80'}`}>
          <div className="flex items-center gap-6">
            <h1 className="text-2xl font-black capitalize">{activeTab.replace('-', ' ')}</h1>
            <div className={`hidden md:flex items-center gap-2 px-4 py-2 rounded-2xl ${isDarkMode ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'} border`}>
              <Search size={16} className="text-slate-400" />
              <input type="text" placeholder="Search analytics..." className="bg-transparent border-none outline-none text-sm w-48" />
            </div>
          </div>

          <div className="flex items-center gap-4">
            <button className={`p-3 rounded-2xl ${isDarkMode ? 'bg-slate-900' : 'bg-white'} border border-transparent hover:border-emerald-500/30 transition-all relative`}>
              <Bell size={20} />
              <span className="absolute top-3 right-3 w-2 h-2 bg-emerald-500 rounded-full" />
            </button>
            <button onClick={toggleDarkMode} className={`p-3 rounded-2xl ${isDarkMode ? 'bg-slate-900' : 'bg-white'} border border-transparent hover:border-emerald-500/30 transition-all`}>
              {isDarkMode ? <Sun size={20} className="text-amber-400" /> : <Moon size={20} className="text-slate-600" />}
            </button>
            <div className="lg:hidden w-10 h-10 bg-emerald-500 rounded-2xl flex items-center justify-center">
              <User size={20} className="text-white" />
            </div>
          </div>
        </header>

        <div className="p-8 space-y-8 flex-1">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.2 }}
            >
              {activeTab === 'overview' && (
                <div className="space-y-8">
                  {/* Location Selector */}
                  <div className={`flex flex-wrap items-center gap-4 p-6 rounded-[2rem] ${isDarkMode ? 'bg-slate-900' : 'bg-white'} border border-transparent shadow-premium`}>
                    <MapPin className="text-emerald-500" size={24} />
                    <div className="flex flex-wrap gap-8">
                      {Object.entries(location).map(([key, value]) => (
                        <div key={key} className="space-y-1">
                          <p className="text-[10px] uppercase font-black text-slate-500 tracking-widest">{key}</p>
                          <select 
                            value={value} 
                            onChange={e => setLocation({...location, [key]: e.target.value})}
                            className="bg-transparent border-none outline-none text-sm font-black cursor-pointer hover:text-emerald-500 transition-colors"
                          >
                            <option value={value}>{value}</option>
                            <option value="California">California</option>
                            <option value="Maharashtra">Maharashtra</option>
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Metrics Grid */}
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                    <MetricCard title="Avg Market Price" value={`$${metrics.avg_price}`} icon={TrendingUp} trend={4.2} colorClass="bg-emerald-500" />
                    <MetricCard title="Volatility Index" value={`${(metrics.volatility_index * 100).toFixed(1)}%`} icon={LayoutDashboard} trend={-1.5} colorClass="bg-amber-500" />
                    <MetricCard title="Demand Factor" value={metrics.demand_index} icon={ShoppingCart} trend={12} colorClass="bg-blue-500" />
                    <MetricCard title="Model Health" value="94.2%" icon={Sprout} trend={0.5} colorClass="bg-emerald-600" />
                  </div>

                  <div className="grid grid-cols-1 xl:grid-cols-3 gap-8">
                    <div className="xl:col-span-2 space-y-8">
                      <div className={`p-8 rounded-[2rem] ${isDarkMode ? 'bg-slate-900' : 'bg-white'} shadow-premium`}>
                        <div className="flex justify-between items-center mb-8">
                          <h3 className="text-xl font-black">Market Trend Analysis</h3>
                        </div>
                        <MarketCharts />
                      </div>
                    </div>
                    <div className="space-y-8">
                      <WeatherPanel />
                      <div className={`p-8 rounded-[2.5rem] ${isDarkMode ? 'bg-slate-900' : 'bg-emerald-50'} border border-emerald-500/10`}>
                        <h4 className="font-black flex items-center gap-2 mb-4 text-emerald-500 uppercase tracking-widest text-xs">
                          <Sprout size={16} />
                          Harvest Suggestion
                        </h4>
                        <p className="text-sm font-medium leading-relaxed opacity-80">
                          Current climate models and market demand suggest <b>Wheat</b> as the high-yield crop for this district. Projected profit margin: <span className="text-emerald-500 font-bold">+18.4%</span>.
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'prediction' && <PricePrediction />}
              {activeTab === 'weather' && <div className="max-w-3xl mx-auto"><WeatherPanel /></div>}
              {activeTab === 'market' && <div className={`p-8 rounded-[2.5rem] ${isDarkMode ? 'bg-slate-900' : 'bg-white'} shadow-premium`}><MarketCharts /></div>}
              {activeTab === 'tutor' && <AITutor />}
              {activeTab === 'upload' && <DataUpload />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
};

export default Dashboard;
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
