import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Sprout, CloudRain, Play, ArrowRight, Sun, Moon, MapPin, Zap, ShieldCheck, BarChart3 } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';

const slogans = [
  'Precision agriculture for the next billion farmers.',
  'Real-time Indian market intelligence (₹) & ML insights.',
  'Enterprise-grade climate strategy & crop optimization.',
  'Maximize yield. Minimize risk. Scale globally.',
  'The OS for sustainable, profitable farming.',
];

interface LandingPageProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const LandingPage: React.FC<LandingPageProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [sloganIndex, setSloganIndex] = useState(0);
  const [typedText, setTypedText] = useState('');
  const [userLocation, setUserLocation] = useState('Hyderabad, India');
  const navigate = useNavigate();

  useEffect(() => {
    const timer = setInterval(() => {
      setSloganIndex((prev) => (prev + 1) % slogans.length);
    }, 5500);

    let charIndex = 0;
    const currentSlogan = slogans[sloganIndex];
    const typingInterval = setInterval(() => {
      if (charIndex <= currentSlogan.length) {
        setTypedText(currentSlogan.slice(0, charIndex));
        charIndex++;
      } else {
        clearInterval(typingInterval);
      }
    }, 35);

    return () => {
      clearInterval(timer);
      clearInterval(typingInterval);
    };
  }, [sloganIndex]);

  useEffect(() => {
    fetch('https://ipapi.co/json/')
      .then((res) => (res.ok ? res.json() : Promise.reject()))
      .then((data) => {
        if (data?.city && data?.country_name) {
          setUserLocation(`${data.city}, ${data.country_name}`);
        }
      })
      .catch(() => {
        // Retain clean default if geolocation service is blocked or rate-limited
      });
  }, []);

  const featureCards = [
    {
      icon: Zap,
      title: 'Live Market Benchmarks (₹)',
      desc: 'Calibrated INR/quintal market curves, volatility scoring & cross-mandi arbitrage.',
      to: '/dashboard',
      cta: 'Open Market Dashboard',
    },
    {
      icon: BarChart3,
      title: 'Statistical Forecasts',
      desc: 'Verified AGMARKNET series forecasting with multi-horizon baselines, intervals & ML Price Engine.',
      to: '/forecasts',
      cta: 'Open Forecasts',
    },
    {
      icon: CloudRain,
      title: 'Climate & Crop Health',
      desc: 'Live Open-Meteo & NASA POWER telemetry, true-color satellite mapping & heuristic leaf screening.',
      to: '/dashboard',
      cta: 'Open Climate & Health',
    },
  ];

  return (
    <div
      className={`relative min-h-screen w-full flex items-center justify-center overflow-x-hidden transition-colors duration-500 ${
        isDarkMode ? 'bg-slate-950 text-white' : 'bg-slate-50 text-slate-900'
      }`}
    >
      {/* Background Glow */}
      <div className="absolute inset-0 z-0 overflow-hidden pointer-events-none">
        <div className="absolute -top-48 -left-48 w-[520px] h-[520px] bg-emerald-500/15 blur-3xl rounded-full" />
        <div className="absolute -bottom-48 -right-48 w-[520px] h-[520px] bg-amber-500/10 blur-3xl rounded-full" />
      </div>

      {/* Theme Toggle */}
      <div className="absolute top-3 right-3 sm:top-6 sm:right-6 z-30">
        <button
          type="button"
          onClick={toggleDarkMode}
          aria-label="Toggle theme"
          className="p-2.5 sm:p-3.5 glass rounded-2xl hover:scale-105 transition-transform cursor-pointer"
        >
          {isDarkMode ? <Sun size={20} className="text-amber-400" /> : <Moon size={20} className="text-slate-700" />}
        </button>
      </div>

      {/* Main Hero */}
      <div className="z-10 w-full max-w-6xl min-w-0 px-3 sm:px-6 pt-16 pb-12 sm:py-16 flex flex-col items-center text-center">
        <motion.div
          initial={{ opacity: 0, y: -16 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8 flex flex-col items-center w-full max-w-full min-w-0"
        >
          <div className="w-16 h-16 bg-linear-to-tr from-emerald-600 to-emerald-400 rounded-2xl flex items-center justify-center shadow-2xl shadow-emerald-500/30 rotate-3">
            <Sprout size={34} className="text-white" />
          </div>
          <div className="mt-6 px-3 sm:px-4 py-1.5 glass-premium rounded-full flex flex-wrap items-center justify-center gap-2 max-w-full min-w-0">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-ping shrink-0" />
            <span className="min-w-0 max-w-full text-[10px] font-black uppercase tracking-wider sm:tracking-widest text-emerald-500 break-words text-center">
              AgroPulse AI v2.0 • Smart Agriculture OS
            </span>
          </div>
        </motion.div>

        <header className="space-y-4 max-w-4xl w-full min-w-0">
          <h1 className="text-[clamp(2rem,9.5vw,6rem)] font-black tracking-tight leading-none break-words max-w-full">
            AgroPulse<span className="text-emerald-500">-AI</span>
          </h1>
          <div className="h-20 sm:h-16 md:h-20 flex items-center justify-center px-1 sm:px-4 min-w-0 overflow-hidden">
            <AnimatePresence mode="wait">
              <motion.p
                key={sloganIndex}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="text-base sm:text-lg md:text-2xl font-bold text-slate-500 dark:text-slate-400 leading-tight break-words max-w-full"
              >
                {typedText}
                <span className="inline-block w-2 h-5 sm:h-6 ml-1.5 bg-emerald-500 animate-pulse align-middle" />
              </motion.p>
            </AnimatePresence>
          </div>
        </header>

        {/* Actions */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4 mt-10 w-full max-w-4xl">
          <motion.button
            type="button"
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => navigate('/dashboard')}
            className="w-full py-4 px-5 bg-emerald-500 hover:bg-emerald-600 text-white rounded-2xl font-black text-sm sm:text-base flex items-center justify-center gap-2 sm:whitespace-nowrap shadow-xl shadow-emerald-500/30 transition-all cursor-pointer group"
          >
            ENTER DASHBOARD
            <ArrowRight size={18} className="group-hover:translate-x-1 transition-transform shrink-0" />
          </motion.button>

          <motion.button
            type="button"
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => navigate('/explorer')}
            className="w-full py-4 px-5 bg-amber-600 hover:bg-amber-700 text-white rounded-2xl font-black text-sm sm:text-base flex items-center justify-center gap-2 sm:whitespace-nowrap shadow-xl shadow-amber-600/20 transition-all cursor-pointer"
          >
            GLOBAL EXPLORER
            <ArrowRight size={18} className="shrink-0" />
          </motion.button>

          <Link
            to="/forecasts"
            className="w-full py-4 px-5 glass-premium rounded-2xl font-black text-sm sm:text-base flex items-center justify-center gap-2 sm:whitespace-nowrap border border-amber-500/30 hover:bg-amber-500/15 transition-all cursor-pointer"
          >
            <BarChart3 size={18} className="text-amber-500 shrink-0" />
            <span>FORECASTS</span>
          </Link>

          <motion.button
            type="button"
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => navigate('/dashboard?mode=demo')}
            className="w-full py-4 px-5 glass-premium rounded-2xl font-black text-sm sm:text-base flex items-center justify-center gap-2 sm:whitespace-nowrap hover:bg-emerald-500/10 transition-all cursor-pointer"
          >
            <Play size={18} className="text-emerald-500 shrink-0" />
            LIVE DEMO
          </motion.button>
        </div>

        {/* Features */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 sm:gap-6 mt-12 sm:mt-16 w-full min-w-0">
          {featureCards.map((item, idx) => (
            <Link
              key={idx}
              to={item.to}
              className="glass p-5 sm:p-7 rounded-3xl text-left group min-w-0 block hover:-translate-y-1 transition-all border border-transparent hover:border-emerald-500/30"
            >
              <div className="p-3.5 bg-emerald-500/15 rounded-2xl w-fit group-hover:bg-emerald-500 transition-colors">
                <item.icon className="text-emerald-500 group-hover:text-white transition-colors" size={22} />
              </div>
              <h3 className="font-black text-base sm:text-lg mt-5 uppercase tracking-tight break-words">{item.title}</h3>
              <p className="text-sm text-slate-600 dark:text-slate-400 font-medium mt-2 leading-relaxed break-words">{item.desc}</p>
              <span className="mt-4 inline-flex items-center gap-1.5 text-xs font-black uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                {item.cta} <ArrowRight size={14} className="group-hover:translate-x-1 transition-transform shrink-0" />
              </span>
            </Link>
          ))}
        </div>

        <div className="mt-10 sm:mt-14 flex flex-wrap items-center justify-center gap-2 py-2 px-4 glass rounded-full text-[11px] font-bold text-slate-400 max-w-full min-w-0">
          <MapPin size={13} className="text-emerald-500 shrink-0" />
          <span className="min-w-0 max-w-full break-words text-center">Detected Node: {userLocation}</span>
        </div>
      </div>
    </div>
  );
};

export default LandingPage;
