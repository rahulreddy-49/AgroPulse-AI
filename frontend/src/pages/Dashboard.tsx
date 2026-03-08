import React, { useState, useEffect, useCallback, lazy, Suspense } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  LayoutDashboard, TrendingUp, CloudRain, ShoppingCart, 
  MessageSquare, UploadCloud, MapPin, Search, Sprout,
  Sun, Moon, Bell, User, LogOut, ChevronRight, ArrowUpRight, ArrowDownRight, RefreshCcw,
  Zap, AlertTriangle, Sparkles
} from 'lucide-react';
import WeatherPanel from '../components/WeatherPanel';
import PricePrediction from '../components/PredictionCard';
import MarketCharts from '../components/MarketCharts';
import AITutor from '../components/AITutor';
import DataUpload from '../components/DataUpload';
import LocationSelector from '../components/LocationSelector';
import LocationMap from '../components/LocationMap';
import GeoIntelligenceMap from '../components/GeoIntelligenceMap';
import CropSelector from '../components/CropSelector';

// Lazy Load Advanced Modules
const DiseaseScanner = lazy(() => import('../components/DiseaseScanner'));
const ArbitragePanel = lazy(() => import('../components/ArbitragePanel'));
const ProfitSimulator = lazy(() => import('../components/ProfitSimulator'));

import { getMarketData, getSpecificMarketPrice } from '../api/service';
import { getDemoMarketData } from '../services/demoService';
import { formatCurrency } from '../utils/formatters';

interface DashboardProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const Dashboard: React.FC<DashboardProps> = ({ toggleDarkMode, isDarkMode }) => {
  const locationPath = useLocation();
  const searchParams = new URLSearchParams(locationPath.search);
  const isDemo = searchParams.get('mode') === 'demo';

  const [activeTab, setActiveTab] = useState('overview');
  const [isLoading, setIsLoading] = useState(true);
  const [selectedCrop, setSelectedCrop] = useState('Rice');
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const [marketData, setMarketData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [isAutoDetected, setIsAutoDetected] = useState(false);

  const [metrics, setMetrics] = useState({
    avg_price_inr: 0,
    highest_price_inr: 0,
    lowest_price_inr: 0,
    volatility_index: 0,
    demand_score: 0
  });

  const [location, setLocation] = useState({
    country: 'India',
    state: 'Telangana',
    district: 'Hyderabad',
    market: 'Vikarabad',
    lat: 17.3850,
    lng: 78.4867
  });

  // Auto-detection logic
  useEffect(() => {
    const detectLocation = async () => {
      // Try multiple APIs because some have strict rate limits or 403 blocks
      const apis = [
        ["http://ip-api.com/json/", "ip-api.com (HTTP)"],
        ["https://ipinfo.io/json", "ipinfo.io"],
        ["https://api.ipify.org?format=json", "ipify"]
      ];

      for (const [apiUrl, apiName] of apis) {
        try {
          console.log(`Auto-detecting via ${apiName}...`);
          const response = await fetch(apiUrl);
          if (!response.ok) {
            console.warn(`${apiName} returned status ${response.status}`);
            continue;
          }
          const data = await response.json();
          
          // Unified detection logic for various API responses
          let city = data.city || "Hyderabad";
          let state = data.region || data.region_name || data.regionName || "Telangana";
          let country = data.country || data.country_name || "India";
          let latLng = [0, 0];

          if (data.loc) { // ipinfo.io format "lat,lng"
            latLng = data.loc.split(',').map(Number);
          } else {
            latLng = [data.lat || data.latitude || 17.3850, data.lon || data.longitude || 78.4867];
          }

          // Special case for Hyderabad-specific defaults
          if (city.toLowerCase() === "hyderabad" || state.toLowerCase() === "telangana") {
            city = "Hyderabad";
            state = "Telangana";
          }

          setLocation(prev => ({
            ...prev,
            country: country.length === 2 ? "India" : country, // Handle ISO codes
            state,
            district: city,
            market: 'Vikarabad', // Relevant market for Hyderabad/Telangana area
            lat: latLng[0],
            lng: latLng[1]
          }));
          setIsAutoDetected(true);
          console.log(`Location auto-detected via ${apiName}: ${city}, ${state}`);
          break; // Stop if successful
        } catch (err) {
          console.error(`Failed to auto-detect location via ${apiName}`, err);
        }
      }
    };
    detectLocation();
  }, []);

  const fetchSpecificMarketData = useCallback(async () => {
    if (!location.market || !selectedCrop) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await getSpecificMarketPrice(
        location.country,
        location.state,
        location.district,
        location.market,
        selectedCrop
      );
      setMarketData(data);
      setMetrics({
        avg_price_inr: data.price_per_quintal,
        highest_price_inr: data.price_per_quintal * 1.1, // Mocking these for backward compat if needed
        lowest_price_inr: data.price_per_quintal * 0.9,
        volatility_index: data.volatility / 100,
        demand_score: data.demand_index,
      });
      setLastUpdated(new Date());
      setIsLoading(false);
    } catch (err) {
      console.error("Failed to fetch specific market data", err);
      setError("No market data available for this crop in the selected market.");
      setIsLoading(false);
    }
  }, [location, selectedCrop]);

  const fetchMetrics = useCallback(async () => {
    if (isDemo) {
      setIsLoading(true);
      const data = getDemoMarketData(selectedCrop);
      setMetrics(data);
      setLastUpdated(new Date());
      setIsLoading(false);
    } else {
      fetchSpecificMarketData();
    }
  }, [isDemo, selectedCrop, fetchSpecificMarketData]);

  useEffect(() => {
    fetchMetrics();
    // In demo mode, update every 5 seconds as requested
    const interval = setInterval(fetchMetrics, isDemo ? 5000 : 30000); 
    return () => clearInterval(interval);
  }, [fetchMetrics, isDemo, location]);

  const menuItems = [
    { id: 'overview', icon: LayoutDashboard, label: 'Enterprise Overview' },
    { id: 'ai-health', icon: Sparkles, label: 'AI Crop Health' }, // New
    { id: 'arbitrage', icon: TrendingUp, label: 'Market Arbitrage' }, // New
    { id: 'prediction', icon: Zap, label: 'ML Price Engine' },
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

        <nav className="flex-1 space-y-2 overflow-y-auto no-scrollbar scroll-smooth pr-1">
          {menuItems.map((item) => (
            <button key={item.id} onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center justify-start gap-4 p-4 rounded-2xl transition-all group ${
                activeTab === item.id 
                ? 'bg-emerald-500 text-white shadow-xl shadow-emerald-500/30' 
                : 'text-slate-500 hover:bg-emerald-500/5 hover:text-emerald-500'
              }`}
            >
              <item.icon size={22} className={activeTab === item.id ? 'animate-bounce' : 'group-hover:scale-110 transition-transform'} />
              <div className="hidden lg:flex flex-col items-start overflow-hidden">
                <span className="font-black text-xs tracking-tight uppercase whitespace-nowrap">{item.label}</span>
                <span className={`text-[8px] font-bold uppercase tracking-widest ${activeTab === item.id ? 'text-white/60' : 'text-slate-500/60'}`}>Intelligence Module</span>
              </div>
              {activeTab === item.id && <motion.div layoutId="activePill" className="ml-auto hidden lg:block"><ChevronRight size={14} /></motion.div>}
            </button>
          ))}

          {/* Location Selector in Sidebar */}
          <div className="mt-8 pt-8 border-t border-emerald-500/10 hidden lg:block">
            <div className="flex items-center justify-between mb-4 px-2">
              <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-500">Location Selector</h4>
              {isAutoDetected && (
                <span className="text-[9px] bg-emerald-500/10 text-emerald-500 px-2 py-0.5 rounded-full font-bold">
                  Auto Detected
                </span>
              )}
            </div>
            <div className="px-2">
              <LocationSelector 
                onLocationChange={(newLoc: any) => {
                  setLocation(prev => ({ ...prev, ...newLoc }));
                  setIsAutoDetected(false); // Manually overridden
                }} 
                currentLocation={location}
              />
            </div>
          </div>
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
        {/* Demo Mode Banner */}
        <AnimatePresence>
          {isDemo && (
            <motion.div 
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="bg-linear-to-r from-amber-500/10 via-amber-500/20 to-amber-500/10 border-b border-amber-500/20 backdrop-blur-md overflow-hidden"
            >
              <div className="px-8 py-3 flex items-center justify-center gap-3">
                <Zap size={14} className="text-amber-500 animate-pulse fill-amber-500" />
                <span className="text-[10px] font-black uppercase tracking-[0.3em] text-amber-500">
                  ⚡ DEMO MODE ACTIVE – Showing Simulated Real-Time Data (Updates every 5s)
                </span>
                <Zap size={14} className="text-amber-500 animate-pulse fill-amber-500" />
              </div>
            </motion.div>
          )}
        </AnimatePresence>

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
                  {/* Error Notification */}
                  <AnimatePresence>
                    {error && (
                      <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        exit={{ opacity: 0, height: 0 }}
                        className="bg-red-500/10 border border-red-500/20 text-red-500 p-4 rounded-3xl flex items-center gap-3 font-bold text-sm"
                      >
                        <AlertTriangle size={18} />
                        {error}
                      </motion.div>
                    )}
                  </AnimatePresence>

                  {/* Metrics Grid */}
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                    <MetricCard title="Market Benchmark (Quintal)" value={metrics.avg_price_inr} icon={TrendingUp} trend={4.2} colorClass="bg-emerald-500" isCurrency={true} />
                    <MetricCard title="Market Volatility" value={marketData ? `${marketData.volatility}%` : `${(metrics.volatility_index * 100).toFixed(1)}%`} icon={LayoutDashboard} trend={-1.5} colorClass="bg-amber-500" />
                    <MetricCard title="Demand Factor" value={marketData ? `${marketData.demand_index} / 10` : `${metrics.demand_score.toFixed(1)} / 10`} icon={ShoppingCart} trend={12} colorClass="bg-emerald-600" />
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
                          <div className="flex gap-4 items-center">
                             <CropSelector 
                               selectedCrop={selectedCrop} 
                               onChange={setSelectedCrop} 
                               isDarkMode={isDarkMode} 
                             />
                             <div className="flex gap-2">
                                <div className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                                <div className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                             </div>
                          </div>
                        </div>
                        <MarketCharts 
                          activeCrop={selectedCrop} 
                          onCropChange={setSelectedCrop} 
                          dataOverride={marketData?.monthly_prices} 
                          location={location}
                        />
                      </div>

                      {/* Location Intelligence Map (NEW SECTION) */}
                      <LocationMap 
                        onLocationChange={(newLoc) => {
                          setLocation(prev => ({ ...prev, ...newLoc }));
                        }}
                        currentCoords={[location.lat, location.lng]}
                      />

                      {/* Strategic Agri-Vector Advisory - Now directly below the Map */}
                      <div className={`p-8 rounded-4xl border border-white/5 bg-slate-900 shadow-premium relative overflow-hidden group mt-8`}>
                        <div className="flex justify-between items-center mb-10">
                          <div className="flex items-center gap-3">
                            <div className="w-1.5 h-8 bg-emerald-500 rounded-full" />
                            <h4 className="text-xs font-black uppercase tracking-widest text-emerald-500">Strategic Agri-Vector Advisory</h4>
                          </div>
                          <div className="bg-emerald-500 text-white text-[10px] font-black px-4 py-1.5 rounded-full uppercase tracking-tighter">
                            Enterprise Grade AI
                          </div>
                        </div>

                        <div className="space-y-12">
                          {/* Advisory Content */}
                          <div className="flex items-start gap-4">
                            <span className="text-3xl font-black text-emerald-500">"</span>
                            <p className="text-lg font-black tracking-tight leading-relaxed italic text-white">
                              🚀 {marketData?.trend === 'rising' ? "Market peak: Hold inventory for maximum INR gains." : "Market stable: Gradual distribution recommended."}
                            </p>
                          </div>

                          {/* Metrics Bar */}
                          <div className="grid grid-cols-3 gap-8 pt-8 border-t border-white/5">
                            <div>
                              <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-2">Optimal Cultivar</p>
                              <p className="text-sm font-black text-emerald-500">{selectedCrop === 'Wheat' ? 'Basmati Rice' : selectedCrop === 'Rice' ? 'Basmati Rice' : selectedCrop + ' (Premium)'}</p>
                            </div>
                            <div>
                              <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-2">Yield Risk</p>
                              <p className="text-sm font-black text-amber-500">Low</p>
                            </div>
                            <div>
                              <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-2">ROI Projection</p>
                              <p className="text-sm font-black text-emerald-500">High Growth (+{(metrics.demand_score * 1.5).toFixed(0)}%)</p>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                    <div className="space-y-8">
                      <WeatherPanel 
                        selectedLocation={location.district} 
                        demandScore={metrics.demand_score} 
                        trend={metrics.avg_price_inr > (selectedCrop === 'Corn' ? 3500 : selectedCrop === 'Wheat' ? 4000 : 3000) ? "Rising" : "Stable"} 
                      />
                    </div>
                  </div>

                  {/* GeoSpatial Intelligence Center (NEW SECTION) */}
                  <div className="mt-8">
                    <GeoIntelligenceMap 
                      location={location} 
                      crop={selectedCrop}
                    />
                  </div>

                  {/* AI Strategic Suggestion Section */}
                  <div className="space-y-8 mt-8">
                    <div className={`p-8 rounded-[2.5rem] ${isDarkMode ? 'bg-linear-to-br from-emerald-900/40 to-slate-900/40' : 'bg-emerald-50'} border border-emerald-500/10 relative overflow-hidden group w-full`}>
                      <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:scale-150 transition-transform duration-700">
                        <Sprout size={80} />
                      </div>
                      <h4 className="font-black flex items-center gap-2 mb-4 text-emerald-500 uppercase tracking-widest text-[10px]">
                        <div className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
                        AI Strategic Suggestion
                      </h4>
                      <p className="text-sm font-bold leading-relaxed">
                        Climate data indicates optimal humidity for <span className="text-emerald-500">{selectedCrop}</span>. Market demand is peaking—potential ROI increase: <span className="text-emerald-500 font-black">+{(metrics.demand_score * 2.5).toFixed(1)}%</span>.
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'ai-health' && <Suspense fallback={<div className="h-96 flex items-center justify-center text-emerald-500 font-black animate-pulse uppercase tracking-[0.3em]">Loading Neural Core...</div>}><div className="space-y-8"><DiseaseScanner /></div></Suspense>}
              {activeTab === 'arbitrage' && <Suspense fallback={<div className="h-96 flex items-center justify-center text-emerald-500 font-black animate-pulse uppercase tracking-[0.3em]">Scoping Markets...</div>}><div className="space-y-8"><ArbitragePanel crop={selectedCrop} /></div></Suspense>}
              {activeTab === 'prediction' && (
                <div className="space-y-8">
                  <PricePrediction />
                  <Suspense fallback={null}>
                    <ProfitSimulator initialCrop={selectedCrop} marketPrice={metrics.avg_price_inr} />
                  </Suspense>
                </div>
              )}
              {activeTab === 'weather' && <div className="max-w-4xl mx-auto"><WeatherPanel fullPage={true} /></div>}
              {activeTab === 'market' && <div className={`p-8 rounded-4xl ${isDarkMode ? 'bg-white/5' : 'bg-white'} shadow-premium border border-white/5`}><MarketCharts size="large" activeCrop={selectedCrop} onCropChange={setSelectedCrop} /></div>}
              {activeTab === 'tutor' && <AITutor />}
              {activeTab === 'upload' && <DataUpload isDemo={isDemo} />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
};

export default Dashboard;
