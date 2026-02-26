import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Leaf, Sprout, Globe, Languages, Play, ArrowRight, Sun, Moon, MapPin } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const slogans = [
  "Smart farming starts with smart decisions",
  "Empowering farmers through technology",
  "Grow more. Earn more. Waste less.",
  "AI helping farmers feed the future",
  "Precision farming for a better tomorrow"
];

interface LandingPageProps {
  toggleDarkMode: () => void;
  isDarkMode: boolean;
}

const LandingPage: React.FC<LandingPageProps> = ({ toggleDarkMode, isDarkMode }) => {
  const [sloganIndex, setSloganIndex] = useState(0);
  const [typedText, setTypedText] = useState('');
  const [userLocation, setUserLocation] = useState('Detecting...');
  const navigate = useNavigate();

  useEffect(() => {
    // Slogan rotation
    const timer = setInterval(() => {
      setSloganIndex((prev) => (prev + 1) % slogans.length);
    }, 5000);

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
    }, 50);

    return () => {
      clearInterval(timer);
      clearInterval(typingInterval);
    };
  }, [sloganIndex]);

  useEffect(() => {
    // Voice welcome
    const welcomeSpeech = new SpeechSynthesisUtterance("Welcome to AgroPulse AI, your intelligent farming partner.");
    welcomeSpeech.rate = 0.9;
    window.speechSynthesis.speak(welcomeSpeech);

    // Mock IP Location detection
    fetch('https://ipapi.co/json/')
      .then(res => res.json())
      .then(data => setUserLocation(`${data.city}, ${data.country_name}`))
      .catch(() => setUserLocation('Global Market'));
  }, []);

  return (
    <div className={`relative min-h-screen w-full flex items-center justify-center overflow-hidden transition-colors duration-500 ${isDarkMode ? 'bg-slate-950 text-white' : 'bg-slate-50 text-slate-900'}`}>
      
      {/* Parallax Background Layers */}
      <div className="absolute inset-0 z-0 overflow-hidden pointer-events-none">
        <motion.div 
          initial={{ opacity: 0 }}
          animate={{ opacity: 0.15 }}
          className="absolute inset-0 gradient-emerald-gold opacity-10"
        />
        {[...Array(20)].map((_, i) => (
          <motion.div
            key={i}
            className="absolute rounded-full bg-emerald-500/10 blur-3xl"
            animate={{
              x: [Math.random() * 1000, Math.random() * -1000],
              y: [Math.random() * 1000, Math.random() * -1000],
              scale: [1, 1.5, 1],
            }}
            transition={{
              duration: Math.random() * 20 + 20,
              repeat: Infinity,
              ease: "linear"
            }}
            style={{
              width: Math.random() * 400 + 200 + 'px',
              height: Math.random() * 400 + 200 + 'px',
              left: Math.random() * 100 + '%',
              top: Math.random() * 100 + '%'
            }}
          />
        ))}
      </div>

      {/* Floating Animated Crop Icons */}
      <motion.div 
        className="absolute top-[10%] left-[10%] text-emerald-500/20"
        animate={{ y: [0, 40, 0], rotate: [0, 360], scale: [1, 1.1, 1] }}
        transition={{ duration: 15, repeat: Infinity, ease: "easeInOut" }}
      >
        <Sprout size={120} />
      </motion.div>
      <motion.div 
        className="absolute bottom-[10%] right-[10%] text-amber-500/20"
        animate={{ y: [0, -50, 0], rotate: [0, -360], scale: [1, 1.2, 1] }}
        transition={{ duration: 18, repeat: Infinity, ease: "easeInOut" }}
      >
        <Leaf size={150} />
      </motion.div>

      {/* Top Navigation / Controls */}
      <div className="absolute top-8 left-0 right-0 px-8 flex justify-between items-center z-20">
        <div className="flex items-center gap-2 glass px-4 py-2 rounded-full text-sm font-medium">
          <MapPin size={16} className="text-emerald-500" />
          <span>{userLocation}</span>
        </div>
        
        <div className="flex items-center gap-4">
          <button 
            onClick={toggleDarkMode}
            className="p-3 rounded-full glass hover:bg-white/10 transition-colors"
          >
            {isDarkMode ? <Sun size={20} className="text-amber-400" /> : <Moon size={20} className="text-slate-600" />}
          </button>
          
          <div className="hidden md:flex items-center gap-2 glass px-4 py-2 rounded-full">
            <Languages size={18} className="text-emerald-500" />
            <select className="bg-transparent border-none outline-none font-medium text-sm">
              <option value="en">English</option>
              <option value="es">Spanish</option>
              <option value="hi">Hindi</option>
            </select>
          </div>
        </div>
      </div>

      {/* Hero Section */}
      <motion.div 
        initial={{ opacity: 0, y: 30 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 1 }}
        className="z-10 w-[90%] max-w-5xl text-center space-y-12"
      >
        <div className="space-y-6">
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            className="mx-auto w-24 h-24 bg-emerald-500 rounded-3xl flex items-center justify-center shadow-premium transform rotate-12"
          >
            <Sprout size={48} className="text-white" />
          </motion.div>
          
          <h1 className="text-7xl md:text-9xl font-black tracking-tighter">
            Agro<span className="text-emerald-500">Pulse</span> AI
          </h1>
          
          <div className="min-h-[40px] flex items-center justify-center">
            <p className="text-xl md:text-3xl font-medium text-slate-500 dark:text-slate-400 typing-cursor">
              {typedText}
            </p>
          </div>
        </div>

        <div className="flex flex-col md:flex-row items-center justify-center gap-6">
          <motion.button
            whileHover={{ scale: 1.05, boxShadow: "0 0 40px rgba(16, 185, 129, 0.4)" }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate('/dashboard')}
            className="group px-10 py-5 bg-emerald-500 text-white rounded-2xl font-bold text-xl flex items-center gap-3 shadow-premium transition-all"
          >
            GET STARTED
            <ArrowRight className="group-hover:translate-x-1 transition-transform" />
          </motion.button>
          
          <button className="px-10 py-5 glass rounded-2xl font-bold text-xl flex items-center gap-3 hover:bg-white/10 transition-all">
            <Play size={20} className="text-emerald-500" />
            Watch Demo
          </button>
        </div>

        {/* Info Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-16 text-left">
          {[
            { icon: Globe, title: "Global Intel", desc: "Real-time market tracking from world hubs." },
            { icon: TrendingUp, title: "Price Accuracy", desc: "RandomForest ML model with 92%+ precision." },
            { icon: CloudRain, title: "Climate Smart", desc: "Rule-based advice for precision irrigation." }
          ].map((item, idx) => (
            <motion.div 
              key={idx}
              whileHover={{ y: -5 }}
              className="glass p-6 rounded-3xl space-y-3"
            >
              <item.icon className="text-emerald-500" />
              <h3 className="font-bold text-lg">{item.title}</h3>
              <p className="text-sm text-slate-500 dark:text-slate-400">{item.desc}</p>
            </motion.div>
          ))}
        </div>
      </motion.div>

      {/* Bottom Footer Credit */}
      <div className="absolute bottom-8 text-xs font-medium tracking-widest text-slate-400 dark:text-slate-600 uppercase">
        Enterprise Grade Agriculture Intelligence Suite v2.0
      </div>

    </div>
  );
};

export default LandingPage;
          </motion.h1>
        </div>

        <h2 className="text-2xl md:text-3xl font-light text-emerald-100 tracking-[0.2em] uppercase">
          Smart Intelligence for Modern Farming
        </h2>

        <div className="h-20 flex items-center justify-center">
          <AnimatePresence mode="wait">
            <motion.p
              key={sloganIndex}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -20 }}
              transition={{ duration: 0.5 }}
              className="text-xl md:text-2xl text-emerald-200 italic font-medium"
            >
              "{slogans[sloganIndex]}"
            </motion.p>
          </AnimatePresence>
        </div>

        <motion.button
          whileHover={{ scale: 1.05, boxShadow: "0px 0px 40px rgba(16, 185, 129, 0.4)" }}
          whileTap={{ scale: 0.95 }}
          onClick={() => navigate('/dashboard')}
          className="group relative px-12 py-5 bg-emerald-500 hover:bg-emerald-400 text-white font-bold text-xl rounded-full transition-all flex items-center gap-4 mx-auto overflow-hidden"
        >
          <span className="relative z-10">🚀 GET STARTED</span>
          <Play className="relative z-10 w-5 h-5 fill-current" />
          <motion.div 
            className="absolute inset-0 bg-linear-to-r from-transparent via-white/20 to-transparent"
            animate={{ x: ['-150%', '150%'] }}
            transition={{ duration: 2, repeat: Infinity, ease: "linear" }}
          />
        </motion.button>
      </motion.div>

      <div className="absolute bottom-10 text-emerald-300/50 text-sm font-light tracking-widest">
        POWERED BY ADVANCED MACHINE LEARNING
      </div>
    </div>
  );
};

export default LandingPage;
