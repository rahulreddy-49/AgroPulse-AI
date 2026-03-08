import React, { useState, useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { MessageSquare, X, Send, User, Bot, Sparkles } from 'lucide-react';

const AITutor = () => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    { role: 'bot', content: 'Neural core online. I am your Strategic Agri-Vector Advisor. How can I optimize your harvest today?' }
  ]);
  const [isTyping, setIsTyping] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isTyping]);

  const handleSend = async () => {
    if (!input.trim()) return;

    const userMsg = { role: 'user', content: input };
    setMessages(prev => [...prev, userMsg]);
    const currentInput = input;
    setInput('');
    setIsTyping(true);

    if (isDemo) {
      setTimeout(() => {
        let botContent = "DEMO MODE: High-resolution market simulation indicates a bullish trend. Proceed with strategic allocation.";
        if (currentInput.toLowerCase().includes('price')) botContent = "DEMO: Predictive vectors for Wheat show a +5.2% deviation over the next cycle.";
        
        const botMsg = { role: 'bot', content: botContent };
        setMessages(prev => [...prev, botMsg]);
        setIsTyping(false);
      }, 1000);
      return;
    }

    try {
      const response = await fetch('http://localhost:8000/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: currentInput })
      });
      
      const data = await response.json();
      const botMsg = { role: 'bot', content: data.response || "Neural link stable, but response data empty." };
      setMessages(prev => [...prev, botMsg]);
    } catch (error) {
      console.error("Link Error:", error);
      const errorMsg = { role: 'bot', content: "⚠️ Warning: Signal disruption in the Neural Link. Check backend status." };
      setMessages(prev => [...prev, errorMsg]);
    } finally {
      setIsTyping(false);
    }
  };

  return (
    <div className="fixed bottom-10 right-10 z-50">
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 50, scale: 0.9, filter: 'blur(20px)' }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, y: 50, scale: 0.9, filter: 'blur(20px)' }}
            className="mb-8 w-105 h-150 glass p-1 rounded-4xl shadow-premium overflow-hidden flex flex-col border border-white/10"
          >
            {/* Header */}
            <div className="bg-linear-to-r from-emerald-600/20 to-emerald-400/5 backdrop-blur-3xl p-8 flex justify-between items-center border-b border-white/5">
              <div className="flex items-center gap-5">
                <div className="relative">
                  <div className="absolute inset-0 bg-emerald-500 rounded-2xl blur-lg opacity-40 animate-pulse" />
                  <div className="p-4 bg-emerald-500 rounded-2xl relative z-10 shadow-xl shadow-emerald-500/30">
                    <Bot className="text-white" size={28} />
                  </div>
                  <div className="absolute -top-1 -right-1 w-4 h-4 bg-emerald-400 border-4 border-slate-900 rounded-full z-20" />
                </div>
                <div>
                  <h3 className="text-2xl font-black text-white italic tracking-tighter leading-none mb-1 uppercase">AgroPulse AI</h3>
                  <div className="flex items-center gap-2">
                     <span className="w-2 h-2 bg-emerald-500 rounded-full animate-ping" />
                     <p className="text-emerald-500 text-[10px] font-black uppercase tracking-[0.2em]">Neural Node Active</p>
                  </div>
                </div>
              </div>
              <button 
                onClick={() => setIsOpen(false)}
                className="p-3 bg-white/5 hover:bg-red-500/20 hover:text-red-400 rounded-2xl transition-all border border-white/5"
              >
                <X size={20} />
              </button>
            </div>

            {/* Chat Body */}
            <div 
              ref={scrollRef}
              className="flex-1 overflow-y-auto p-8 space-y-8 bg-linear-to-b from-transparent to-slate-900/40 custom-scrollbar"
            >
              {messages.map((msg, i) => (
                <motion.div 
                  key={i} 
                  initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div className={`max-w-[85%] p-5 rounded-3xl text-sm font-bold leading-relaxed shadow-lg ${
                    msg.role === 'user' 
                      ? 'bg-emerald-500 text-white rounded-tr-none' 
                      : 'glass border border-white/10 text-slate-300 rounded-tl-none'
                  }`}>
                    {msg.content}
                  </div>
                </motion.div>
              ))}
              {isTyping && (
                <div className="flex justify-start">
                  <div className="glass p-5 rounded-3xl rounded-tl-none flex gap-2">
                    <motion.div animate={{ scale: [1, 1.5, 1], opacity: [0.5, 1, 0.5] }} transition={{ repeat: Infinity, duration: 1 }} className="w-2 h-2 bg-emerald-500 rounded-full" />
                    <motion.div animate={{ scale: [1, 1.5, 1], opacity: [0.5, 1, 0.5] }} transition={{ repeat: Infinity, duration: 1, delay: 0.2 }} className="w-2 h-2 bg-emerald-500 rounded-full" />
                    <motion.div animate={{ scale: [1, 1.5, 1], opacity: [0.5, 1, 0.5] }} transition={{ repeat: Infinity, duration: 1, delay: 0.4 }} className="w-2 h-2 bg-emerald-500 rounded-full" />
                  </div>
                </div>
              )}
            </div>

            {/* Input Footer */}
            <div className="p-8 bg-slate-900/60 backdrop-blur-3xl border-t border-white/5">
              <div className="flex gap-3 p-2 bg-white/5 border border-white/10 rounded-2xl focus-within:border-emerald-500/50 focus-within:bg-white/10 transition-all duration-300">
                <input 
                  type="text" 
                  value={input}
                  onChange={e => setInput(e.target.value)}
                  onKeyPress={e => e.key === 'Enter' && handleSend()}
                  placeholder="Query semantic engine..."
                  className="flex-1 bg-transparent border-none outline-none p-4 text-sm font-black text-white placeholder:text-slate-600 italic tracking-tight"
                />
                <motion.button 
                  whileHover={{ scale: 1.1, rotate: 5 }}
                  whileTap={{ scale: 0.9 }}
                  onClick={handleSend}
                  className="p-4 bg-emerald-500 text-white rounded-xl shadow-2xl shadow-emerald-500/40 transition-all"
                >
                  <Send size={20} />
                </motion.button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.button
        whileHover={{ scale: 1.1, y: -5, boxShadow: "0 20px 40px rgba(16, 185, 129, 0.4)" }}
        whileTap={{ scale: 0.9 }}
        onClick={() => setIsOpen(!isOpen)}
        className="w-20 h-20 bg-emerald-500 text-white rounded-3xl shadow-premium flex items-center justify-center relative group"
      >
        <div className="absolute inset-0 bg-emerald-400 rounded-3xl blur-xl opacity-0 group-hover:opacity-40 transition-opacity" />
        {isOpen ? <X size={32} className="relative z-10" /> : <Bot size={32} className="relative z-10" />}
        {!isOpen && (
           <span className="absolute -top-1 -right-1 flex h-6 w-6">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-6 w-6 bg-emerald-600 border-2 border-slate-900 text-[10px] font-black items-center justify-center">1</span>
           </span>
        )}
      </motion.button>
    </div>
  );
};

export default AITutor;
