import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  LayoutDashboard, TrendingUp, CloudRain, ShoppingCart, 
  MessageSquare, UploadCloud, MapPin, Search, Sprout,
  Sun, Moon, Bell, User, LogOut, ChevronRight, ArrowUpRight, ArrowDownRight, RefreshCcw
} from 'lucide-react';
import WeatherPanel from '../components/WeatherPanel';
import PricePrediction from '../components/PredictionCard';
import MarketCharts from '../components/MarketCharts';
import AITutor from '../components/AITutor';
import DataUpload from '../components/DataUpload';
import { getMarketData } from '../api/service';
import { formatCurrency } from '../utils/formatters';

interface DashboardProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const Dashboard: React.FC<DashboardProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [activeTab, setActiveTab] = useState('overview');
  const [isLoading, setIsLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState(new Date());
  const [metrics, setMetrics] = useState({
    avg_price_inr: 0,
    highest_price_inr: 0,
    lowest_price_inr: 0,
    volatility_index: 0,
    demand_score: 0
  });

  const [location, setLocation] = useState({
    country: 'India',
    state: 'Maharashtra',
    district: 'Pune',
    market: 'APMC Market'
  });

  const fetchMetrics = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await getMarketData();
      setMetrics(data);
      setLastUpdated(new Date());
      setIsLoading(false);
    } catch (err) {
      console.error("Failed to fetch market data", err);
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMetrics();
    // Real-time refresh every 30 seconds as requested
    const interval = setInterval(fetchMetrics, 30000); 
    return () => clearInterval(interval);
  }, [fetchMetrics]);

  const menuItems = [
    { id: 'overview', icon: LayoutDashboard, label: 'Enterprise Overview' },
    { id: 'prediction', icon: TrendingUp, label: 'ML Price Engine' },
    { id: 'weather', icon: CloudRain, label: 'Climate Intelligence' },
    { id: 'market', icon: ShoppingCart, label: 'Market Analytics' },
    { id: 'tutor', icon: MessageSquare, label: 'AI Strategy Tutor' },
    { id: 'upload', icon: UploadCloud, label: 'Data Lab' },
  ];

  const MetricCard = ({ title, value, icon: Icon, trend, colorClass, isCurrency = false }: any) => (
    <motion.div 
      whileHover={{ y: -5, scale: 1.02 }}
      className={`glass p-6 rounded-4xl shadow-premium relative overflow-hidden group transition-all duration-300 ${isDarkMode ? 'hover:bg-slate-800' : 'hover:bg-white'}`}
    >
      <div className={`absolute -right-4 -top-4 w-24 h-24 blur-3xl opacity-10 ${colorClass}`} />
      <div className="flex justify-between items-start relative z-10">
        <div className="space-y-4">
          <p className="text-[10px] font-black tracking-widest text-slate-400 uppercase">{title}</p>
          <div className="flex flex-col gap-1">
            <h2 className="text-2xl font-black tracking-tight">
              {isLoading && metrics.avg_price_inr === 0 ? (
                <span className="animate-pulse">Loading...</span>
              ) : (
                isCurrency ? formatCurrency(value) : value
              )}
            </h2>
            <div className={`flex items-center gap-1 text-[10px] font-bold ${trend > 0 ? 'text-emerald-500' : 'text-red-500'}`}>
              <div className={`flex items-center px-1.5 py-0.5 rounded-full ${trend > 0 ? 'bg-emerald-500/10' : 'bg-red-500/10'}`}>
                {trend > 0 ? <ArrowUpRight size={10} /> : <ArrowDownRight size={10} />}
                {Math.abs(trend)}%
              </div>
              <span className="text-slate-400 font-medium">vs last month</span>
            </div>
          </div>
        </div>
        <div className={`p-4 rounded-2xl ${colorClass.replace('bg-', 'text-')} bg-white bg-opacity-5 shadow-inner`}>
          <Icon size={20} />
        </div>
      </div>
    </motion.div>
  );

  return (
    <div className={`flex min-h-screen transition-colors duration-500 ${isDarkMode ? 'bg-slate-950 text-slate-50' : 'bg-slate-50 text-slate-900'}`}>
      
      {/* Sidebar */}
      <motion.aside 
        initial={{ x: -20, opacity: 0 }}
        animate={{ x: 0, opacity: 1 }}
        className={`w-20 lg:w-72 border-r transition-colors ${isDarkMode ? 'bg-slate-900/50 border-slate-800' : 'bg-white border-slate-200'} flex flex-col p-6 z-20`}
      >
        <div className="flex items-center gap-4 mb-12 px-2">
          <div className="w-12 h-12 bg-linear-to-tr from-emerald-600 to-emerald-400 rounded-2xl flex items-center justify-center shadow-lg shadow-emerald-500/20 rotate-3">
            <Sprout className="text-white" />
          </div>
          <span className="hidden lg:block font-black text-2xl tracking-tighter text-emerald-500">AgroPulse AI</span>
        </div>

        <nav className="flex-1 space-y-2">
          {menuItems.map((item) => (
            <button key={item.id} onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center gap-4 p-4 rounded-2xl transition-all group ${
                activeTab === item.id 
                ? 'bg-emerald-500 text-white shadow-xl shadow-emerald-500/30' 
                : 'text-slate-500 hover:bg-emerald-500/5 hover:text-emerald-500'
              }`}
            >
              <item.icon size={22} className={activeTab === item.id ? 'animate-bounce' : 'group-hover:scale-110 transition-transform'} />
              <span className="hidden lg:block font-bold text-sm tracking-tight">{item.label}</span>
              {activeTab === item.id && <motion.div layoutId="activePill" className="ml-auto hidden lg:block"><ChevronRight size={16} /></motion.div>}
            </button>
          ))}
        </nav>

        <div className={`mt-auto p-5 rounded-3xl ${isDarkMode ? 'bg-slate-800/50' : 'bg-slate-100'} hidden lg:block border border-white/5`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="relative">
              <div className="w-10 h-10 bg-emerald-500/20 rounded-full flex items-center justify-center font-black text-emerald-500">AU</div>
              <div className="absolute bottom-0 right-0 w-3 h-3 bg-emerald-500 border-2 border-slate-900 rounded-full" />
            </div>
            <div>
              <p className="text-xs font-black">Admin User</p>
              <p className="text-[10px] text-emerald-500 font-bold uppercase tracking-widest">SaaS Enterprise</p>
            </div>
          </div>
          <button className="w-full flex items-center justify-center gap-2 p-2 text-[10px] font-black uppercase tracking-widest text-red-500 hover:bg-red-500/10 rounded-xl transition-all">
            <LogOut size={12} /> Sign Out
          </button>
        </div>
      </motion.aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto no-scrollbar relative flex flex-col">
        {/* Top Header */}
        <header className={`sticky top-0 z-10 px-8 py-6 flex items-center justify-between backdrop-blur-xl transition-colors ${isDarkMode ? 'bg-slate-950/80 border-b border-white/5' : 'bg-slate-50/80 border-b border-black/5'}`}>
          <div className="flex items-center gap-6">
            <h1 className="text-xl font-black uppercase tracking-tighter">{activeTab.replace('-', ' ')}</h1>
            <div className="hidden lg:flex items-center gap-2 text-[10px] font-bold text-slate-500 uppercase tracking-widest bg-emerald-500/5 px-3 py-1.5 rounded-full border border-emerald-500/10">
              <RefreshCcw size={10} className={isLoading ? 'animate-spin' : ''} />
              Last Refresh: {lastUpdated.toLocaleTimeString()}
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className={`hidden md:flex items-center gap-2 px-4 py-2 rounded-2xl ${isDarkMode ? 'bg-slate-900 border-white/5' : 'bg-white border-black/5'} border`}>
              <Search size={16} className="text-slate-500" />
              <input type="text" placeholder="Search analytics..." className="bg-transparent border-none outline-none text-xs w-48 font-bold" />
            </div>
            <button onClick={toggleDarkMode} className={`p-3 rounded-2xl ${isDarkMode ? 'bg-white/5' : 'bg-black/5'} hover:scale-110 transition-transform`}>
              {isDarkMode ? <Sun size={20} className="text-amber-400" /> : <Moon size={20} className="text-slate-600" />}
            </button>
            <div className="lg:hidden w-10 h-10 bg-emerald-500 rounded-2xl flex items-center justify-center shadow-lg shadow-emerald-500/20">
              <User size={20} className="text-white" />
            </div>
          </div>
        </header>

        <div className="p-8 space-y-8 flex-1">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -15 }}
              transition={{ duration: 0.3, ease: "circOut" }}
            >
              {activeTab === 'overview' && (
                <div className="space-y-8">
                  {/* Location Selector */}
                  <div className={`flex flex-wrap items-center gap-4 p-6 rounded-4xl ${isDarkMode ? 'bg-emerald-950/20' : 'bg-white'} border border-white/5 shadow-premium overflow-x-auto no-scrollbar`}>
                    <div className="p-3 bg-emerald-500 rounded-2xl"><MapPin className="text-white" size={20} /></div>
                    <div className="flex flex-nowrap gap-8 whitespace-nowrap">
                      {Object.entries(location).map(([key, value]) => (
                        <div key={key} className="space-y-1">
                          <p className="text-[10px] uppercase font-black text-slate-500 tracking-widest">{key}</p>
                          <select 
                            value={value} 
                            onChange={e => setLocation({...location, [key]: e.target.value})}
                            className="bg-transparent border-none outline-none text-xs font-black cursor-pointer hover:text-emerald-500 transition-colors"
                          >
                            <option value={value}>{value}</option>
                            <option value="Karnataka">Karnataka</option>
                            <option value="Punjab">Punjab</option>
                            <option value="Gujarat">Gujarat</option>
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Metrics Grid */}
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                    <MetricCard title="Market Benchmark (Quintal)" value={metrics.avg_price_inr} icon={TrendingUp} trend={4.2} colorClass="bg-emerald-500" isCurrency={true} />
                    <MetricCard title="Market Volatility" value={`${(metrics.volatility_index * 100).toFixed(1)}%`} icon={LayoutDashboard} trend={-1.5} colorClass="bg-amber-500" />
                    <MetricCard title="Demand Factor" value={`${metrics.demand_score.toFixed(1)} / 10`} icon={ShoppingCart} trend={12} colorClass="bg-emerald-600" />
                    <MetricCard title="SaaS Model Health" value="98.1%" icon={Sprout} trend={0.5} colorClass="bg-emerald-400" />
                  </div>

                  <div className="grid grid-cols-1 xl:grid-cols-3 gap-8">
                    <div className="xl:col-span-2 space-y-8">
                      <div className={`p-8 rounded-4xl ${isDarkMode ? 'bg-white/5' : 'bg-white'} shadow-premium border border-white/5`}>
                        <div className="flex justify-between items-center mb-10">
                          <div>
                            <h3 className="text-xl font-black tracking-tight leading-none mb-2 text-emerald-500">Real-time Price Vectors</h3>
                            <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Yearly Indian Market Trend (₹)</p>
                          </div>
                          <div className="flex gap-2">
                             <div className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                             <div className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                          </div>
                        </div>
                        <MarketCharts />
                      </div>
                    </div>
                    <div className="space-y-8">
                      <WeatherPanel />
                      <div className={`p-8 rounded-[2.5rem] ${isDarkMode ? 'bg-linear-to-br from-emerald-900/40 to-slate-900/40' : 'bg-emerald-50'} border border-emerald-500/10 relative overflow-hidden group`}>
                        <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:scale-150 transition-transform duration-700">
                          <Sprout size={80} />
                        </div>
                        <h4 className="font-black flex items-center gap-2 mb-4 text-emerald-500 uppercase tracking-widest text-[10px]">
                          <div className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
                          AI Strategic Suggestion
                        </h4>
                        <p className="text-sm font-bold leading-relaxed">
                          Climate data indicates optimal humidity for <span className="text-emerald-500">Basmati Rice</span>. Market demand is peaking—potential ROI increase: <span className="text-emerald-500 font-black">+18.4%</span>.
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'prediction' && <PricePrediction />}
              {activeTab === 'weather' && <div className="max-w-4xl mx-auto"><WeatherPanel fullPage={true} /></div>}
              {activeTab === 'market' && <div className={`p-8 rounded-4xl ${isDarkMode ? 'bg-white/5' : 'bg-white'} shadow-premium border border-white/5`}><MarketCharts size="large" /></div>}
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
