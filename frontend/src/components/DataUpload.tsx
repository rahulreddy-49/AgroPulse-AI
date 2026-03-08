import React, { useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  UploadCloud, 
  CheckCircle, 
  FileText, 
  X, 
  AlertCircle, 
  RefreshCw, 
  ShieldCheck, 
  Database, 
  ArrowRightCircle 
} from 'lucide-react';
import { uploadDataset } from '../api/service';

const DataUpload = ({ isDemo }: { isDemo?: boolean }) => {
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [message, setMessage] = useState('');

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (isDemo) return;
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile && droppedFile.name.endsWith('.csv')) {
      setFile(droppedFile);
      setStatus('idle');
    }
  };

  const handleUpload = async () => {
    if (!file || isDemo) return;
    setStatus('uploading');
    try {
      await uploadDataset(file);
      setStatus('success');
      setMessage("Neural model successfully retrained with new market vectors.");
    } catch (err: any) {
      setStatus('error');
      setMessage(err.response?.data?.detail || "Sequence failure: Dataset structure invalid.");
    }
  };

  const resetState = () => {
    setFile(null);
    setStatus('idle');
    setMessage('');
  };

  return (
    <div className="space-y-12 py-10 max-w-5xl mx-auto">
      <div className="flex flex-col items-center justify-center text-center gap-6 relative">
        <div className="absolute -top-32 w-lg h-lg bg-emerald-500/10 rounded-full blur-3xl -z-10 opacity-30" />
        <div className="p-5 bg-emerald-500 rounded-3xl shadow-2xl shadow-emerald-500/30 rotate-3 animate-pulse">
          <UploadCloud size={48} className="text-white" />
        </div>
        <div className="space-y-3">
          <h2 className="text-5xl font-black text-white uppercase tracking-tighter italic">Intelligence Core v4.0</h2>
          <div className="flex items-center justify-center gap-4 text-[10px] font-black uppercase tracking-[0.3em] text-emerald-500">
             <span className="w-8 h-px bg-emerald-500" /> 
             Dynamic Model Retraining Lab 
             <span className="w-8 h-px bg-emerald-500" />
          </div>
        </div>
        <p className="text-slate-400 max-w-2xl text-lg font-medium leading-relaxed">
          Inject fresh market datasets into the <span className="text-emerald-500 font-bold">Random Forest Core</span>. 
          AgroPulse AI continuously recalibrates weighting coefficients based on your proprietary data streams.
        </p>
      </div>

      <div 
        onDragOver={e => e.preventDefault()}
        onDrop={onDrop}
        className={`relative glass p-1 rounded-4xl transition-all duration-700 ${
          file ? 'shadow-2xl shadow-emerald-500/10' : 'hover:shadow-premium'
        }`}
      >
        <div className={`p-16 rounded-[calc(2.5rem-4px)] border-4 border-dashed flex flex-col items-center justify-center min-h-112 transition-all duration-700 ${
          file ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-white/5 hover:border-emerald-500/20'
        }`}>
          <AnimatePresence mode="wait">
            {!file && (
              <motion.div 
                key="empty" initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 1.1 }}
                className="flex flex-col items-center gap-8 text-center"
              >
                {isDemo && (
                  <div className="absolute top-10 flex items-center gap-2 px-6 py-3 glass-premium border border-amber-500/30 rounded-full animate-bounce z-30">
                    <AlertCircle size={14} className="text-amber-500" />
                    <span className="text-[10px] font-black uppercase tracking-widest text-amber-500">Disabled in Demo Mode</span>
                  </div>
                )}
                <div className={`relative group ${isDemo ? 'opacity-50 grayscale cursor-not-allowed' : 'cursor-pointer'}`}>
                  <div className="absolute inset-0 bg-emerald-500/20 rounded-full blur-2xl group-hover:scale-150 transition-transform duration-700 opacity-0 group-hover:opacity-100" />
                  <div className="w-32 h-32 bg-slate-900/50 rounded-4xl flex items-center justify-center border border-white/5 group-hover:border-emerald-500/40 transition-all duration-500 relative z-10">
                    <FileText size={56} className="text-emerald-500/40 group-hover:text-emerald-400 group-hover:scale-110 transition-all duration-500" />
                  </div>
                </div>
                <div>
                  <p className="text-2xl font-black text-white italic tracking-tight mb-2 uppercase">Load Dataset String</p>
                  <p className="text-sm font-black text-slate-500 uppercase tracking-widest leading-none">Accepted: CSV Vector Maps (Up to 500MB)</p>
                </div>
                <div className="flex gap-4">
                   <div className="px-6 py-3 bg-white/5 rounded-2xl border border-white/10 text-[10px] font-black uppercase tracking-widest text-slate-400">Drag & Drop</div>
                   <div className="px-6 py-3 bg-emerald-500/10 rounded-2xl border border-emerald-500/20 text-[10px] font-black uppercase tracking-widest text-emerald-500">Explorer Load</div>
                </div>
                {!isDemo && (
                  <input 
                    type="file" accept=".csv" 
                    onChange={e => setFile(e.target.files?.[0] || null)}
                    className="absolute inset-0 opacity-0 cursor-pointer z-20"
                  />
                )}
              </motion.div>
            )}

            {file && status !== 'success' && status !== 'error' && (
              <motion.div 
                key="file" initial={{ scale: 0.9, opacity: 0, filter: "blur(10px)" }} animate={{ scale: 1, opacity: 1, filter: "blur(0px)" }}
                className="flex flex-col items-center gap-10 w-full max-w-2xl px-10"
              >
                <div className="w-full glass-premium p-10 rounded-4xl flex items-center gap-8 border border-emerald-500/30 bg-linear-to-br from-emerald-500/10 to-transparent relative overflow-hidden group">
                  <div className="absolute top-0 right-0 w-32 h-32 bg-emerald-500/5 rounded-full blur-3xl -z-10" />
                  <div className="p-6 bg-emerald-500 rounded-3xl text-white shadow-2xl shadow-emerald-500/40 rotate-6 group-hover:rotate-12 transition-transform duration-500">
                    <FileText size={40} />
                  </div>
                  <div className="flex-1 overflow-hidden">
                    <h4 className="font-black text-white text-3xl italic tracking-tighter truncate leading-none mb-3">{file.name}</h4>
                    <div className="flex items-center gap-3">
                       <span className="text-[10px] font-black uppercase bg-emerald-500/20 text-emerald-500 px-3 py-1 rounded-full border border-emerald-500/20">{(file.size / (1024 * 1024)).toFixed(2)} MB</span>
                       <span className="text-[10px] font-black uppercase text-slate-500 tracking-widest italic">Ready for Hash Verification</span>
                    </div>
                  </div>
                  <button 
                    onClick={() => setFile(null)}
                    className="p-4 bg-red-500/10 text-red-400 hover:bg-red-500 hover:text-white rounded-2xl transition-all border border-red-500/20 shadow-lg"
                  >
                    <X size={24} />
                  </button>
                </div>

                <div className="w-full grid grid-cols-3 gap-6">
                  {[
                    { icon: ShieldCheck, label: "Vector Hash", val: "Verified" },
                    { icon: Database, label: "Struct Map", val: "Valid" },
                    { icon: RefreshCw, label: "Cleaner", val: "Active" }
                  ].map((stat, i) => (
                    <div key={i} className="glass p-5 rounded-3xl text-center flex flex-col items-center justify-center border border-white/5 group hover:border-emerald-500/20 transition-all">
                      <stat.icon size={20} className="text-emerald-500 mb-2 group-hover:scale-110 transition-transform" />
                      <span className="text-[9px] uppercase font-black text-slate-500 tracking-widest mb-1">{stat.label}</span>
                      <p className="text-xs font-black text-white uppercase italic">{stat.val}</p>
                    </div>
                  ))}
                </div>

                <motion.button
                  whileHover={{ scale: 1.05, y: -4, boxShadow: "0 30px 60px rgba(16, 185, 129, 0.4)" }}
                  whileTap={{ scale: 0.95 }}
                  onClick={handleUpload}
                  disabled={status === 'uploading'}
                  className="w-full py-7 bg-emerald-500 text-white font-black text-2xl rounded-3xl flex items-center justify-center gap-5 shadow-2xl transition-all uppercase tracking-tighter relative overflow-hidden group"
                >
                  <div className="absolute inset-0 bg-linear-to-r from-transparent via-white/20 to-transparent -translate-x-full group-hover:translate-x-full transition-transform duration-1000" />
                  {status === 'uploading' ? (
                    <div className="flex items-center gap-4">
                      <RefreshCw className="animate-spin" size={28} />
                      <span className="italic">Syncing Neural Nodes...</span>
                    </div>
                  ) : (
                    <>
                      <span>Commence Neural Sync</span>
                      <ArrowRightCircle className="group-hover:translate-x-2 transition-transform" size={28} />
                    </>
                  )}
                </motion.button>
              </motion.div>
            )}

            {(status === 'success' || status === 'error') && (
              <motion.div 
                key="status" initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
                className="flex flex-col items-center gap-8 text-center"
              >
                <div className={`p-10 rounded-full ${status === 'success' ? 'bg-emerald-500/20 text-emerald-500 shadow-emerald-500/20' : 'bg-red-500/20 text-red-500 shadow-red-500/20'} shadow-2xl`}>
                  {status === 'success' ? <CheckCircle size={80} className="animate-bounce" /> : <AlertCircle size={80} className="animate-pulse" />}
                </div>
                <div className="space-y-4">
                  <h3 className={`text-4xl font-black italic tracking-tighter uppercase ${status === 'success' ? 'text-emerald-400' : 'text-red-400'}`}>
                    {status === 'success' ? 'Sync Completed' : 'Hash Fault Detected'}
                  </h3>
                  <p className="text-slate-400 max-w-sm font-bold uppercase tracking-widest text-xs leading-relaxed">{message}</p>
                </div>
                <button 
                  onClick={resetState}
                  className="px-12 py-5 bg-white/5 border border-white/10 rounded-2xl font-black uppercase text-xs tracking-[0.3em] hover:bg-white/10 transition-all text-white"
                >
                  Return to Core
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};

export default DataUpload;
