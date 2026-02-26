import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { MessageSquare, X, Send, User, Bot, Sparkles } from 'lucide-react';

const AITutor = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    { role: 'bot', content: 'Hello! I am your AI Farming Tutor. How can I help you today?' }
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
    setInput('');
    setIsTyping(true);

    // Simulated AI response
    setTimeout(() => {
      let botContent = "That's an excellent question about farming! Based on current market data, I suggest monitoring rainfall patterns before planting.";
      if (input.toLowerCase().includes('price')) botContent = "Prices are currently fluctuating. My prediction model shows a 5% increase for wheat in the next 15 days.";
      if (input.toLowerCase().includes('crop')) botContent = "The best crops for this season based on your soil and weather are Maize and Rice.";
      
      const botMsg = { role: 'bot', content: botContent };
      setMessages(prev => [...prev, botMsg]);
      setIsTyping(false);
    }, 1500);
  };

  return (
    <div className="fixed bottom-10 right-10 z-50">
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 50, scale: 0.8, filter: 'blur(20px)' }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, y: 50, scale: 0.8, filter: 'blur(20px)' }}
            className="mb-6 w-96 h-137.5 glass p-1 rounded-[40px] shadow-2xl overflow-hidden flex flex-col border border-white/20"
          >
            {/* Header */}
            <div className="bg-emerald-500/20 backdrop-blur-xl p-6 flex justify-between items-center rounded-t-[40px]">
              <div className="flex items-center gap-4">
                <div className="p-3 bg-emerald-500 rounded-2xl shadow-lg relative">
                  <Bot className="text-white" size={24} />
                  <div className="absolute -top-1 -right-1 w-3 h-3 bg-leaf-green border-2 border-emerald-950 rounded-full" />
                </div>
                <div>
                  <h3 className="text-xl font-black text-white italic tracking-tighter">AI AGRO TUTOR</h3>
                  <p className="text-emerald-400 text-xs font-bold uppercase tracking-widest">Active Intelligence</p>
                </div>
              </div>
              <button 
                onClick={() => setIsOpen(false)}
                className="p-3 bg-white/5 hover:bg-white/10 rounded-2xl transition-all"
              >
                <X size={20} />
              </button>
            </div>

            {/* Chat Body */}
            <div 
              ref={scrollRef}
              className="flex-1 overflow-y-auto p-6 space-y-6 bg-linear-to-b from-transparent to-black/20"
            >
              {messages.map((msg, i) => (
                <motion.div 
                  key={i} 
                  initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div className={`max-w-[80%] p-4 rounded-3xl text-sm font-medium leading-relaxed ${
                    msg.role === 'user' 
                      ? 'bg-emerald-500 text-white rounded-tr-none shadow-xl' 
                      : 'bg-white/10 text-emerald-50 rounded-tl-none border border-white/10'
                  }`}>
                    {msg.content}
                  </div>
                </motion.div>
              ))}
              {isTyping && (
                <div className="flex justify-start">
                  <div className="bg-white/5 p-4 rounded-3xl rounded-tl-none flex gap-1">
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1 }} className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: 0.2 }} className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />
                    <motion.div animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: 0.4 }} className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />
                  </div>
                </div>
              )}
            </div>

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
