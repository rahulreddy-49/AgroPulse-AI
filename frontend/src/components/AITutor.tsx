import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { MessageSquare, X, Send, User, Bot, Sparkles, Zap, Trash2, ChevronRight } from 'lucide-react';

const SUGGESTIONS = [
  "What is the wheat price outlook?",
  "Best soil for corn planting?",
  "How to minimize crop pests naturally?",
  "Risk forecast for low rainfall?"
];

const AITutor = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState(() => {
    const saved = localStorage.getItem('agro_chat_history');
    return saved ? JSON.parse(saved) : [
      { role: 'bot', content: 'Warm greetings! I am your AgroPulse Strategic Advisor. How can I optimize your yield today?' }
    ];
  });
  const [isTyping, setIsTyping] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    localStorage.setItem('agro_chat_history', JSON.stringify(messages));
    if (scrollRef.current) {
      scrollRef.current.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: 'smooth'
      });
    }
  }, [messages, isTyping]);

  const handleSend = async (customText?: string) => {
    const text = customText || input;
    if (!text.trim()) return;

    const userMsg = { role: 'user', content: text };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsTyping(true);

    // AI Logic Simulation
    setTimeout(() => {
      let botContent = "Based on current precision data, I recommend a balanced fertilizer approach and monitoring Nitrogen levels this week.";
      const lowerText = text.toLowerCase();
      
      if (lowerText.includes('price') || lowerText.includes('outlook')) {
        botContent = "Market Analysis: Wheat futures are trending 3.2% higher due to supply chain tightening. Sell position: Strong Hold.";
      } else if (lowerText.includes('soil') || lowerText.includes('corn')) {
        botContent = "Agronomy Tip: Corn thrives in loamy soil with pH 6.0-6.8. I suggest a 15-inch spacing for maximum nutrient efficiency.";
      } else if (lowerText.includes('pest') || lowerText.includes('risk')) {
        botContent = "Safety Alert: Early signs of aphid infestation detected in neighboring sectors. Use biological controls like neem oil extraction.";
      }
      
      const botMsg = { role: 'bot', content: botContent };
      setMessages(prev => [...prev, botMsg]);
      setIsTyping(false);
    }, 1200);
  };

  const clearHistory = () => {
    if (confirm('Delete all mission logs?')) {
      const initial = [{ role: 'bot', content: 'Advisor reset. All systems operational. Ready for new queries.' }];
      setMessages(initial);
      localStorage.setItem('agro_chat_history', JSON.stringify(initial));
    }
  };

  return (
    <div className="fixed bottom-6 right-6 md:bottom-10 md:right-10 z-[100]">
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 50, scale: 0.9, filter: 'blur(40px)' }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, y: 50, scale: 0.9, filter: 'blur(40px)' }}
            className="mb-6 w-[90vw] md:w-104 h-[600px] glass p-1 rounded-[32px] shadow-premium overflow-hidden flex flex-col border border-emerald-500/10"
          >
            {/* Ultra Premium Header */}
            <div className="bg-emerald-500/5 backdrop-blur-3xl p-6 flex justify-between items-center border-b border-emerald-500/10">
              <div className="flex items-center gap-4">
                <div className="relative p-2.5 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/20 ring-1 ring-white/20">
                  <Bot className="text-white" size={24} />
                  <motion.div 
                    animate={{ scale: [1, 1.2, 1] }} 
                    transition={{ repeat: Infinity, duration: 2 }}
                    className="absolute -top-1 -right-1 w-3 h-3 bg-white border-2 border-emerald-500 rounded-full" 
                  />
                </div>
                <div>
                  <h3 className="text-lg font-black tracking-tight text-slate-800 dark:text-white uppercase leading-none">Agro Advisor</h3>
                  <div className="flex items-center gap-1.5 mt-1">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                    <span className="text-[10px] font-black text-emerald-500 uppercase tracking-widest">Quantum Engine Active</span>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button onClick={clearHistory} className="p-2 text-slate-400 hover:text-red-500 transition-colors tooltip" title="Clear Logs">
                  <Trash2 size={16} />
                </button>
                <button onClick={() => setIsOpen(false)} className="p-2.5 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 rounded-xl transition-all border border-slate-200 dark:border-white/10">
                  <X size={18} className="text-slate-600 dark:text-white" />
                </button>
              </div>
            </div>

            {/* AI Suggestion Layer */}
            {messages.length < 3 && (
              <div className="px-6 py-4 flex gap-2 overflow-x-auto no-scrollbar border-b border-emerald-500/5">
                {SUGGESTIONS.map((s, idx) => (
                  <button 
                    key={idx} 
                    onClick={() => handleSend(s)}
                    className="flex-shrink-0 px-4 py-2 bg-emerald-500/5 hover:bg-emerald-500/10 border border-emerald-500/10 rounded-full text-[11px] font-bold text-emerald-600 transition-all"
                  >
                    {s}
                  </button>
                ))}
              </div>
            )}

            {/* Chat Flow */}
            <div ref={scrollRef} className="flex-1 overflow-y-auto p-6 space-y-8 bg-linear-to-b from-transparent to-emerald-500/5">
              {messages.map((msg, i) => (
                <motion.div 
                  key={i} 
                  initial={{ opacity: 0, scale: 0.95, y: 10 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div className={`flex flex-col gap-1.5 max-w-[85%] ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                    <div className={`p-4 rounded-3xl text-[13px] font-medium leading-relaxed shadow-sm ${
                      msg.role === 'user' 
                        ? 'bg-emerald-500 text-white rounded-tr-none shadow-emerald-500/20' 
                        : 'bg-white/80 dark:bg-white/10 text-slate-700 dark:text-emerald-50 rounded-tl-none border border-slate-200 dark:border-white/5 backdrop-blur-md'
                    }`}>
                      {msg.content}
                    </div>
                    <span className="text-[9px] font-black text-slate-400 uppercase tracking-tighter">
                      {msg.role === 'bot' ? 'Advisor 1.0' : 'Mission Control'} • {new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>
                </motion.div>
              ))}
              
              {isTyping && (
                <div className="flex justify-start">
                  <div className="bg-emerald-500/10 p-4 rounded-3xl rounded-tl-none border border-emerald-500/10 flex gap-1.5 items-center">
                    <span className="text-[10px] font-bold text-emerald-600 mr-2 uppercase tracking-widest">Processing</span>
                    <motion.div animate={{ height: [4, 8, 4] }} transition={{ repeat: Infinity, duration: 1 }} className="w-1 bg-emerald-500 rounded-full" />
                    <motion.div animate={{ height: [4, 8, 4] }} transition={{ repeat: Infinity, duration: 1, delay: 0.2 }} className="w-1 bg-emerald-500 rounded-full" />
                    <motion.div animate={{ height: [4, 8, 4] }} transition={{ repeat: Infinity, duration: 1, delay: 0.4 }} className="w-1 bg-emerald-500 rounded-full" />
                  </div>
                </div>
              )}
            </div>

            {/* Input Vector */}
            <div className="p-6 bg-white/50 dark:bg-black/20 backdrop-blur-xl border-t border-emerald-500/10">
              <div className="relative group">
                <input 
                  type="text" 
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyPress={(e) => e.key === 'Enter' && handleSend()}
                  placeholder="Ask about fertilizer, pests, or pricing..."
                  className="w-full bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-2xl py-4 pl-6 pr-14 text-sm font-bold text-slate-800 dark:text-white placeholder:text-slate-400 focus:outline-hidden focus:ring-2 focus:ring-emerald-500/40 transition-all"
                />
                <button 
                  onClick={() => handleSend()}
                  disabled={!input.trim()}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-2.5 bg-emerald-500 text-white rounded-xl shadow-lg shadow-emerald-500/30 hover:scale-105 active:scale-95 transition-all disabled:opacity-50 disabled:grayscale"
                >
                  <Send size={18} />
                </button>
              </div>
              <p className="mt-3 text-center text-[9px] font-black text-slate-400 uppercase tracking-widest">
                AgroPulse AI models may provide historical estimates. Verify with local field agents.
              </p>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.button
        whileHover={{ scale: 1.05, rotate: 5 }}
        whileTap={{ scale: 0.95 }}
        onClick={() => setIsOpen(!isOpen)}
        className="relative group p-5 bg-emerald-500 text-white rounded-[24px] shadow-premium hover:shadow-emerald-500/40 transition-all"
      >
        <div className="absolute inset-0 bg-white/20 rounded-[24px] blur-xl group-hover:blur-2xl transition-all" />
        <div className="relative flex items-center gap-3">
          {isOpen ? <X size={26} strokeWidth={3} /> : <Sparkles size={26} strokeWidth={3} />}
          {!isOpen && <span className="hidden md:block text-sm font-black tracking-tighter pr-2">AI ADVISOR</span>}
        </div>
      </motion.button>
    </div>
  );
};

export default AITutor;

            {/* Input Footer */}
            <div className="p-6 bg-black/20 backdrop-blur-xl">
              <div className="flex gap-2 p-2 bg-white/5 border border-white/10 rounded-2xl focus-within:border-emerald-500/50 transition-all">
                <input 
                  type="text" 
                  value={input}
                  onChange={e => setInput(e.target.value)}
                  onKeyPress={e => e.key === 'Enter' && handleSend()}
                  placeholder="Ask me anything about farming..."
                  className="flex-1 bg-transparent border-none outline-none p-3 text-sm font-medium"
                />
                <button 
                  onClick={handleSend}
                  className="p-3 bg-emerald-500 hover:bg-emerald-400 text-white rounded-xl transition-all shadow-lg shadow-emerald-500/20"
                >
                  <Send size={18} />
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.button
        whileHover={{ scale: 1.1, rotate: 10 }}
        whileTap={{ scale: 0.9 }}
        onClick={() => setIsOpen(!isOpen)}
        className="w-20 h-20 bg-emerald-500 text-white rounded-full flex items-center justify-center shadow-2xl relative group overflow-hidden"
      >
        <div className="absolute inset-0 bg-linear-to-tr from-transparent via-white/30 to-transparent translate-x-[-150%] group-hover:translate-x-[150%] transition-transform duration-700" />
        {isOpen ? <X size={32} /> : <MessageSquare size={32} />}
        {!isOpen && (
          <div className="absolute -top-1 -right-1 w-6 h-6 bg-golden-yellow text-emerald-950 text-[10px] font-black rounded-full flex items-center justify-center border-2 border-emerald-900">
            1
          </div>
        )}
      </motion.button>
    </div>
  );
};

export default AITutor;
