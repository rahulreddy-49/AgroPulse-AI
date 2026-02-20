import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Leaf, Sprout, Globe, Languages, Play } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const slogans = [
  "Farmer is the backbone of our world",
  "Smart farming starts with smart decisions",
  "Empowering farmers through technology",
  "Grow more. Earn more. Waste less.",
  "Agriculture is the foundation of civilization",
  "AI helping farmers feed the future",
  "Precision farming for a better tomorrow"
];

const LandingPage = () => {
  const [sloganIndex, setSloganIndex] = useState(0);
  const navigate = useNavigate();

  useEffect(() => {
    const timer = setInterval(() => {
      setSloganIndex((prev) => (prev + 1) % slogans.length);
    }, 4000);
    
    // Voice welcome
    const welcomeSpeech = new SpeechSynthesisUtterance("Welcome to AgroPulse AI, Smart Intelligence for Modern Farming");
    window.speechSynthesis.speak(welcomeSpeech);

    return () => clearInterval(timer);
  }, []);

  return (
    <div className="relative min-h-screen w-full flex items-center justify-center overflow-hidden gradient-bg">
      {/* Background/Particle Layer */}
      <div className="absolute inset-0 z-0">
        {[...Array(25)].map((_, i) => (
          <motion.div
            key={i}
            className="particle border border-white/20"
            animate={{
              y: [Math.random() * 1000, -20],
              x: [Math.random() * 2000, Math.random() * 2000],
              opacity: [0, 0.5, 0],
            }}
            transition={{
              duration: Math.random() * 10 + 10,
              repeat: Infinity,
              ease: "linear"
            }}
            style={{
              width: Math.random() * 4 + 2 + 'px',
              height: Math.random() * 4 + 2 + 'px',
              left: Math.random() * 100 + '%',
              top: Math.random() * 100 + '%'
            }}
          />
        ))}
      </div>

      {/* Floating Crop Icons */}
      <motion.div 
        className="absolute top-20 left-20 text-leaf-green/30"
        animate={{ y: [0, 20, 0], rotate: [0, 360] }}
        transition={{ duration: 15, repeat: Infinity, ease: "easeInOut" }}
      >
        <Sprout size={100} />
      </motion.div>
      <motion.div 
        className="absolute bottom-40 right-40 text-golden-yellow/30"
        animate={{ y: [0, -30, 0], rotate: [0, -360] }}
        transition={{ duration: 20, repeat: Infinity, ease: "easeInOut" }}
      >
        <Leaf size={120} />
      </motion.div>

      {/* Glass Welcome Card */}
      <motion.div 
        initial={{ opacity: 0, y: 50, scale: 0.9 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 1.2, ease: "backOut" }}
        className="z-10 w-[95%] max-w-4xl glass p-10 md:p-16 text-center space-y-8"
      >
        <div className="flex justify-between items-center mb-10 w-full absolute top-6 left-0 px-10">
          <div className="flex items-center gap-2">
            <Languages className="text-leaf-green" />
            <select className="bg-transparent border-none outline-none font-medium text-sm">
              <option value="en">English</option>
              <option value="es">Spanish</option>
              <option value="fr">French</option>
              <option value="hi">Hindi</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            <Globe className="text-leaf-green" />
            <select className="bg-transparent border-none outline-none font-medium text-sm">
              <option value="auto">Auto Detect</option>
              <option value="us">United States</option>
              <option value="in">India</option>
              <option value="br">Brazil</option>
            </select>
          </div>
        </div>
        <div className="flex flex-col items-center gap-6">
          <Globe className="animate-spin-slow text-leaf-green w-16 h-16 drop-shadow-[0_0_15px_rgba(74,222,128,0.5)]" />
          <motion.h1 
            className="text-6xl md:text-8xl font-black bg-linear-to-r from-emerald-100 to-golden-yellow bg-clip-text text-transparent drop-shadow-lg"
            animate={{ scale: [1, 1.05, 1] }}
            transition={{ duration: 4, repeat: Infinity }}
          >
            AgroPulse_AI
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
