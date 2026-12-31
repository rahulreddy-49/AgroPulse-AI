import React, { useState, useEffect, useRef } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Send, Bot, Sparkles, Trash2, ArrowUpRight, ShieldCheck } from 'lucide-react';
import { sendChatMessage } from '../api/service';

interface AITutorProps {
  mode?: 'floating' | 'embedded';
  crop?: string;
  locationName?: string;
}

function renderInlineMarkdown(text: string): React.ReactNode {
  const lines = text.split('\n');
  return lines.map((line, lineIdx) => {
    const trimmed = line.trim();
    if (/^[-*_]{3,}$/.test(trimmed)) {
      return <span key={lineIdx} className="block border-t border-slate-300/60 dark:border-white/10 my-1.5" />;
    }
    let cleanLine = line.replace(/^#{1,4}\s+/, '').trimEnd();
    cleanLine = cleanLine.replace(/^\*\s+/, '• ');
    const parts = cleanLine.split(/(\*\*[^*]+\*\*)/g);
    const renderedParts = parts.map((part, partIdx) => {
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
        return (
          <strong key={partIdx} className="font-black text-slate-900 dark:text-white">
            {part.slice(2, -2)}
          </strong>
        );
      }
      // Strip any unmatched stray '**' markers if a streamed/truncated reply ended mid-bold
      const safeSegment = part.replace(/\*\*/g, '');
      return <React.Fragment key={partIdx}>{safeSegment}</React.Fragment>;
    });
    return (
      <span key={lineIdx} className="block">
        {renderedParts.length > 0 ? renderedParts : '\u00A0'}
      </span>
    );
  });
}

const STARTER_PROMPTS = [
  'Best time to sell my harvest?',
  'Irrigation advice for current weather',
  'How to prevent leaf rust & blight?',
  'Optimal NPK fertilizer split schedule',
];

const AITutor: React.FC<AITutorProps> = ({
  mode = 'floating',
  crop = 'Rice',
  locationName = 'Hyderabad',
}) => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    {
      role: 'bot',
      content: `Transitional legacy tutor view (${crop} · ${locationName}). For 4-part source-grounded evidence, 7-scope privacy consent, and EN/HI/TE localization, use the main Grounded Assistant (/assistant).`,
    },
  ]);
  const [isTyping, setIsTyping] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const inFlightRef = useRef(false);
  const latestStateRef = useRef({ input: '', handleSend: (_override?: string) => {} });

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isTyping]);

  const handleSend = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || isTyping || inFlightRef.current) return;

    inFlightRef.current = true;
    setMessages((prev) => [...prev, { role: 'user', content: text }]);
    if (!overrideText) setInput('');
    setIsTyping(true);

    if (isDemo) {
      setTimeout(() => {
        let botContent = `DEMO STRATEGY (${crop} — ${locationName}): Demand momentum supports staged selling across 2 tranches over the next 3 weeks.`;
        if (text.toLowerCase().includes('weather') || text.toLowerCase().includes('irrigat')) {
          botContent = `DEMO CLIMATE (${locationName}): Water early morning (6–8 AM) to reduce evaporation loss by ~25% and pause foliar sprays before heavy rain.`;
        } else if (text.toLowerCase().includes('disease') || text.toLowerCase().includes('rust')) {
          botContent =
            'DEMO GUIDANCE: Open Crop & Soil Intelligence (/crop-soil) for non-prescriptive ICAR IPM checklists or use the Grounded Assistant (/assistant).';
        }
        setMessages((prev) => [...prev, { role: 'bot', content: botContent }]);
        setIsTyping(false);
        inFlightRef.current = false;
      }, 500);
      return;
    }

    try {
      const data = await sendChatMessage(text, { crop, location: locationName });
      setMessages((prev) => [
        ...prev,
        { role: 'bot', content: data.response || 'Advisor connected, but no response returned.' },
      ]);
    } catch (error) {
      console.error('Chat link error:', error);
      setMessages((prev) => [
        ...prev,
        {
          role: 'bot',
          content: 'Signal disruption reaching the AgroPulse advisor API. Please confirm the backend is running.',
        },
      ]);
    } finally {
      setIsTyping(false);
      inFlightRef.current = false;
    }
  };

  latestStateRef.current = {
    input,
    handleSend: (override?: string) => {
      void handleSend(override);
    },
  };

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;

    const onNativeKeyDown = (e: KeyboardEvent) => {
      if (document.activeElement !== el) return;
      const isShift = e.shiftKey || e.getModifierState?.('Shift') || false;
      const isEnter =
        e.key === 'Enter' ||
        e.key === '\r' ||
        e.key === '\n' ||
        e.code === 'Enter' ||
        e.code === 'NumpadEnter' ||
        e.keyCode === 13;
      if (isEnter && !isShift && !e.isComposing) {
        e.preventDefault();
        e.stopPropagation();
        latestStateRef.current.handleSend();
      }
    };

    window.addEventListener('keydown', onNativeKeyDown, { capture: true });
    return () => {
      window.removeEventListener('keydown', onNativeKeyDown, { capture: true });
    };
  }, [mode, isOpen]);

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    const isShift = e.shiftKey || e.nativeEvent?.getModifierState?.('Shift') || false;
    const isEnterKey =
      e.key === 'Enter' ||
      e.key === '\r' ||
      e.key === '\n' ||
      e.code === 'Enter' ||
      e.code === 'NumpadEnter' ||
      e.keyCode === 13 ||
      e.which === 13;
    if (isEnterKey && !isShift && !e.nativeEvent?.isComposing) {
      e.preventDefault();
      e.stopPropagation();
      void handleSend();
    }
  };

  const resetChat = () => {
    setMessages([
      {
        role: 'bot',
        content: `Session cleared. Ready to advise on ${crop} in ${locationName}.`,
      },
    ]);
  };

  const ChatContent = (
    <div
      className={`glass rounded-3xl shadow-premium overflow-hidden flex flex-col border border-emerald-500/20 ${
        mode === 'embedded'
          ? 'w-full max-w-4xl mx-auto h-[min(640px,calc(100vh-8rem))]'
          : 'mb-3 w-[calc(100vw-1.5rem)] sm:w-[400px] max-w-[400px] h-[min(500px,calc(100dvh-6rem))]'
      }`}
    >
      {/* Header */}
      <div className="bg-linear-to-r from-emerald-600/20 to-emerald-400/5 p-3.5 sm:p-5 flex justify-between items-center gap-2 border-b border-slate-200 dark:border-white/10">
        <div className="flex items-center gap-2.5 sm:gap-3.5 min-w-0">
          <div className="p-2.5 sm:p-3 bg-emerald-500 rounded-2xl shadow-lg shadow-emerald-500/30 shrink-0">
            <Bot className="text-white" size={20} />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm sm:text-lg font-black tracking-tight leading-none mb-1 uppercase text-slate-900 dark:text-white truncate">
              AgroPulse AI Advisor
            </h3>
            <div className="flex items-center gap-1.5 min-w-0">
              <span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse shrink-0" />
              <p className="text-emerald-700 dark:text-emerald-400 text-[10px] font-black uppercase tracking-widest truncate">
                {crop} • {locationName}
              </p>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          <Link
            to="/assistant"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-[11px] font-bold text-emerald-700 dark:text-emerald-300 transition-colors"
            title="Open Full Source-Grounded Assistant"
          >
            <span>Grounded Assistant</span>
            <ArrowUpRight size={13} aria-hidden="true" />
          </Link>
          <button
            type="button"
            onClick={resetChat}
            title="Clear conversation"
            aria-label="Clear conversation"
            className="p-2.5 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 rounded-xl transition-all border border-slate-200 dark:border-white/10 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white cursor-pointer focus-visible:ring-2 focus-visible:ring-emerald-500"
          >
            <Trash2 size={16} />
          </button>
          {mode === 'floating' ? null : null}
        </div>
      </div>

      {/* Grounded Assistant Primary Migration Banner */}
      <div className="px-3.5 sm:px-5 py-2.5 bg-emerald-500/10 border-b border-emerald-500/25 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0 text-xs text-slate-800 dark:text-slate-200">
          <ShieldCheck size={15} className="text-emerald-600 dark:text-emerald-400 shrink-0" aria-hidden="true" />
          <span className="font-semibold">
            Legacy fallback chat only — primary assistant lives at{' '}
            <strong className="font-bold">/assistant</strong> with opt-in consent &amp; 4-part provenance.
          </span>
        </div>
        <Link
          to="/assistant"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition-colors"
        >
          <span>Open Grounded Assistant</span>
          <ArrowUpRight size={14} aria-hidden="true" />
        </Link>
      </div>

      {/* Quick Prompts */}
      <div className="px-3.5 sm:px-5 py-2.5 sm:py-3 border-b border-slate-200 dark:border-white/5 flex flex-wrap gap-1.5 sm:gap-2 bg-slate-50/70 dark:bg-white/[0.02]">
        {STARTER_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={isTyping}
            onClick={() => void handleSend(q)}
            className="text-[11px] font-bold px-2.5 sm:px-3 py-1.5 rounded-xl sm:rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25 hover:bg-emerald-600 hover:text-white disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center gap-1 cursor-pointer text-left leading-snug whitespace-normal max-w-full focus-visible:ring-2 focus-visible:ring-emerald-500"
          >
            <Sparkles size={10} className="shrink-0" />
            <span>{q}</span>
          </button>
        ))}
      </div>

      {/* Messages */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-5 space-y-4 custom-scrollbar">
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-[85%] px-4 py-3 rounded-2xl text-sm font-medium leading-relaxed shadow space-y-1 ${
                msg.role === 'user'
                  ? 'bg-emerald-600 text-white rounded-tr-none whitespace-pre-wrap break-words'
                  : 'bg-slate-100 dark:bg-slate-900/70 border border-slate-200 dark:border-white/10 text-slate-800 dark:text-slate-200 rounded-tl-none'
              }`}
            >
              {msg.role === 'user' ? msg.content : renderInlineMarkdown(msg.content)}
            </div>
          </div>
        ))}
        {isTyping && (
          <div className="flex justify-start">
            <div className="bg-slate-100 dark:bg-slate-900/70 border border-slate-200 dark:border-white/10 px-4 py-3 rounded-2xl rounded-tl-none flex gap-1.5">
              <span className="w-2 h-2 bg-emerald-500 rounded-full animate-bounce" />
              <span className="w-2 h-2 bg-emerald-500 rounded-full animate-bounce [animation-delay:0.15s]" />
              <span className="w-2 h-2 bg-emerald-500 rounded-full animate-bounce [animation-delay:0.3s]" />
            </div>
          </div>
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void handleSend();
        }}
        className="p-4 bg-slate-50/90 dark:bg-slate-900/50 border-t border-slate-200 dark:border-white/10"
      >
        <div className="flex items-end gap-2 p-1.5 bg-white dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-2xl focus-within:border-emerald-500/60 focus-within:ring-2 focus-within:ring-emerald-500/30">
          <label htmlFor={`ai-tutor-input-${mode}`} className="sr-only">
            Ask AgroPulse AI Advisor
          </label>
          <textarea
            ref={textareaRef}
            id={`ai-tutor-input-${mode}`}
            name="ai_tutor_message"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleInputKeyDown}
            disabled={isTyping}
            aria-label="Ask AgroPulse AI Advisor"
            title="Press Enter to send, Shift+Enter for newline"
            placeholder={`Ask about ${crop}, prices, or soil...`}
            className="flex-1 bg-transparent border-none outline-none px-3 py-2 text-sm font-semibold text-slate-900 dark:text-white placeholder:text-slate-500 resize-none min-h-[40px] max-h-28 disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isTyping || !input.trim()}
            aria-label="Send message"
            title="Send message (Enter)"
            className="p-3 bg-emerald-500 hover:bg-emerald-600 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-xl shadow-lg shadow-emerald-500/25 transition-all cursor-pointer shrink-0 focus-visible:ring-2 focus-visible:ring-emerald-400"
          >
            <Send size={18} />
          </button>
        </div>
      </form>
    </div>
  );

  if (mode === 'embedded') {
    return ChatContent;
  }

  // Non-competing single navigation trigger to /assistant positioned clear of mobile bottom bars
  return (
    <div className="fixed bottom-20 md:bottom-6 right-4 z-30 flex items-center">
      <Link
        to="/assistant"
        aria-label="Open Grounded AI Assistant"
        title="Open Grounded AI Assistant (/assistant)"
        className="inline-flex items-center gap-2 min-h-[44px] px-3.5 py-2 rounded-full bg-[var(--ap-action-primary)] text-[var(--ap-text-inverse)] shadow-[var(--ap-shadow-elevated)] border border-white/15 text-xs font-bold hover:opacity-95 transition-all"
      >
        <Bot size={16} aria-hidden="true" />
        <span className="hidden sm:inline">Grounded Assistant</span>
        <ArrowUpRight size={14} aria-hidden="true" />
      </Link>
    </div>
  );
};

export default AITutor;
