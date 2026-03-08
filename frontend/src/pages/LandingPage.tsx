import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Leaf, Sprout, Globe, TrendingUp, CloudRain, Languages, Play, ArrowRight, Sun, Moon, MapPin, Zap, ShieldCheck } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const slogans = [
  "Precision agriculture for the next billion farmers.",
  "Real-time Indian market intelligence (₹) & ML insights.",
  "Enterprise-grade climate strategy & crop optimization.",
  "Maximize yield. Minimize risk. Scale globally.",
  "The OS for sustainable, profitable farming."
];

interface LandingPageProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const LandingPage: React.FC<LandingPageProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [sloganIndex, setSloganIndex] = useState(0);
  const [typedText, setTypedText] = useState('');
  const [userLocation, setUserLocation] = useState('Detecting Location...');
  const navigate = useNavigate();

  useEffect(() => {
    // Slogan rotation
    const timer = setInterval(() => {
      setSloganIndex((prev) => (prev + 1) % slogans.length);
    }, 6000);

    // Typing effect
    let charIndex = 0;
    const currentSlogan = slogans[sloganIndex];
    const typingInterval = setInterval(() => {
      if (charIndex <= currentSlogan.length) {
        setTypedText(currentSlogan.slice(0, charIndex));
        charIndex++;
      } else {
        clearInterval(typingInterval);
      }
    }, 40);

    return () => {
      clearInterval(timer);
      clearInterval(typingInterval);
    };
  }, [sloganIndex]);

  useEffect(() => {
    // Mock IP Location detection
    fetch('https://ipapi.co/json/')
      .then(res => res.json())
      .then(data => setUserLocation(`${data.city}, ${data.country_name}`))
      .catch(() => setUserLocation('Global Market Alpha'));
  }, []);

  const featureCards = [
    { icon: Zap, title: "Real-time INR (₹) Tracking", desc: "Live benchmark pricing from 500+ APMC markets across India." },
    { icon: ShieldCheck, title: "ML Price Architect", desc: "Enterprise-grade RandomForest v2.0 with 94.2% predictive accuracy." },
    { icon: CloudRain, title: "Climate Lab", desc: "Multi-vector weather analysis and rule-based irrigation strategy." }
  ];

  return (
    <div className={`relative min-h-screen w-full flex items-center justify-center overflow-hidden transition-all duration-700 ${isDarkMode ? 'bg-slate-950 text-white' : 'bg-slate-50 text-slate-900'}`}>
      
      {/* Premium Parallax Background */}
      <div className="absolute inset-0 z-0 overflow-hidden pointer-events-none">
        <div className="absolute inset-x-0 top-0 h-px bg-linear-to-r from-transparent via-emerald-500/50 to-transparent" />
        <motion.div 
          animate={{ rotate: 360 }}
          transition={{ duration: 100, repeat: Infinity, ease: "linear" }}
          className="absolute -top-1/2 -left-1/2 w-full h-full bg-linear-to-br from-emerald-500/5 to-transparent blur-3xl rounded-full"
        />
        <motion.div 
          animate={{ rotate: -360 }}
          transition={{ duration: 80, repeat: Infinity, ease: "linear" }}
          className="absolute -bottom-1/2 -right-1/2 w-full h-full bg-linear-to-tl from-amber-500/5 to-transparent blur-3xl rounded-full"
        />
        
        {/* Animated Particles */}
        {[...Array(15)].map((_, i) => (
          <motion.div
            key={i}
            className="absolute rounded-full bg-emerald-500/10"
            animate={{
              y: [Math.random() * 1000, -100],
              opacity: [0, 0.5, 0],
              scale: [0.5, 1.2, 0.5],
            }}
            transition={{
              duration: Math.random() * 10 + 10,
              repeat: Infinity,
              ease: "circOut"
            }}
            style={{
              width: Math.random() * 100 + 50 + 'px',
              height: Math.random() * 100 + 50 + 'px',
              left: Math.random() * 100 + '%',
              top: '100%'
            }}
          />
        ))}
      </div>

      {/* Hero Content */}
      <div className="z-10 w-full max-w-7xl px-8 flex flex-col items-center text-center">
        
        {/* Superior Branding */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-12 flex flex-col items-center"
        >
          <div className="w-20 h-20 bg-linear-to-tr from-emerald-600 to-emerald-400 rounded-3xl flex items-center justify-center shadow-2xl shadow-emerald-500/30 rotate-6 hover:rotate-12 transition-transform duration-500 cursor-pointer">
            <Sprout size={40} className="text-white animate-pulse" />
          </div>
          <div className="mt-8 px-4 py-1.5 glass-premium rounded-full border border-white/10 flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
            <span className="text-[10px] font-black uppercase tracking-widest text-emerald-500">AgroPulse v2.0 Enterprise Alpha</span>
          </div>
        </motion.div>

        <header className="space-y-6 max-w-4xl">
          <h1 className="text-7xl md:text-9xl font-black tracking-tight leading-none">
            AgroPulse<span className="text-emerald-500">-AI</span>.
          </h1>
          <div className="min-h-24 flex items-center justify-center px-4">
             <AnimatePresence mode="wait">
               <motion.p 
                 key={sloganIndex}
                 initial={{ opacity: 0, scale: 0.95 }}
                 animate={{ opacity: 1, scale: 1 }}
                 exit={{ opacity: 0, scale: 1.05 }}
                 transition={{ duration: 0.8, ease: "anticipate" }}
                 className="text-xl md:text-3xl font-bold text-slate-500 dark:text-slate-400 leading-tight"
               >
                 {typedText}
                 <span className="inline-block w-3 h-8 md:w-4 md:h-10 ml-2 bg-emerald-500 animate-pulse align-middle" />
               </motion.p>
             </AnimatePresence>
          </div>
        </header>

        {/* Action Matrix */}
        <div className="flex flex-col md:flex-row items-center justify-center gap-6 mt-12 w-full max-w-2xl">
          <motion.button
            whileHover={{ scale: 1.05, y: -2 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate('/dashboard')}
            className="w-full md:flex-1 py-6 bg-emerald-500 text-white rounded-4xl font-black text-xl flex items-center justify-center gap-3 shadow-2xl shadow-emerald-500/40 transition-all hover:bg-emerald-600 group"
          >
            ENTER DASHBOARD
            <ArrowRight className="group-hover:translate-x-2 transition-transform" />
          </motion.button>
          
          <motion.button 
            whileHover={{ scale: 1.05, y: -2 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate('/dashboard?mode=demo')}
            className="w-full md:flex-1 px-10 py-6 glass-premium rounded-4xl font-bold text-xl flex items-center justify-center gap-3 hover:bg-white/10 transition-all border border-white/5 shadow-2xl group"
          >
            <Play size={20} className="text-emerald-500 group-hover:fill-emerald-500 transition-all" />
            LIVE DEMO
          </motion.button>
        </div>

        {/* Feature Matrix */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 mt-24 w-full">
          {featureCards.map((item, idx) => (
            <motion.div 
              key={idx}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 * idx }}
              whileHover={{ y: -10 }}
              className="glass p-8 rounded-4xl border border-white/5 shadow-premium text-left group"
            >
              <div className="p-4 bg-emerald-500/10 rounded-2xl w-fit group-hover:bg-emerald-500 transition-colors duration-500">
                <item.icon className="text-emerald-500 group-hover:text-white transition-colors" size={24} />
              </div>
              <h3 className="font-black text-xl mt-6 uppercase tracking-tight">{item.title}</h3>
              <p className="text-sm text-slate-500 font-bold mt-3 leading-relaxed">{item.desc}</p>
            </motion.div>
          ))}
        </div>

        {/* Footer Credit */}
        <div className="mt-32 pb-12 flex flex-col items-center gap-4">
           <div className="flex items-center gap-8 opacity-30 grayscale hover:grayscale-0 transition-all cursor-pointer">
              <span className="font-black text-xs uppercase tracking-[0.4em]">Precision</span>
              <span className="font-black text-xs uppercase tracking-[0.4em]">Reliability</span>
              <span className="font-black text-xs uppercase tracking-[0.4em]">Innovation</span>
           </div>
           <p className="text-[10px] font-black uppercase tracking-[0.5em] text-slate-500/50 mt-8">
             Proprietary Engine v2.0.4 • Optimized for INR (₹) Markets
           </p>
        </div>
      </div>

      {/* Floating Meta Data */}
      <div className="absolute bottom-8 left-8 hidden lg:flex items-center gap-4 py-2 px-4 glass rounded-full border border-white/5">
        <MapPin size={14} className="text-emerald-500" />
        <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest">{userLocation}</span>
      </div>

      <div className="absolute top-8 right-8 flex items-center gap-4 z-20">
         <button onClick={toggleDarkMode} className="p-4 glass rounded-2xl hover:scale-110 transition-transform border border-white/5 shadow-premium">
            {isDarkMode ? <Sun size={20} className="text-amber-400" /> : <Moon size={20} className="text-slate-600" />}
         </button>
      </div>

    </div>
  );
};

export default LandingPage;
