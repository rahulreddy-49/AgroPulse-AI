import React, { useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { UploadCloud, CheckCircle, FileText, X, AlertCircle, RefreshCw } from 'lucide-react';
import { uploadDataset } from '../api/service';

const DataUpload = () => {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState('idle'); // idle, uploading, success, error
  const [message, setMessage] = useState('');

  const onDrop = (e) => {
    e.preventDefault();
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile && droppedFile.name.endsWith('.csv')) {
      setFile(droppedFile);
      setStatus('idle');
    } else {
      alert("Please upload a valid CSV file.");
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setStatus('uploading');
    try {
      const response = await uploadDataset(file);
      setStatus('success');
      setMessage(response.message);
    } catch (err) {
      setStatus('error');
      setMessage(err.response?.data?.detail || "Upload failed");
    }
  };

  return (
    <div className="space-y-10 py-6">
      <div className="flex flex-col items-center justify-center text-center gap-4">
        <div className="p-4 bg-emerald-500/10 rounded-full border border-emerald-500/20 shadow-xl">
          <UploadCloud size={48} className="text-leaf-green" />
        </div>
        <h2 className="text-4xl font-black text-white italic tracking-tighter">Model Intelligence Center</h2>
        <p className="text-emerald-300 max-w-lg text-lg font-medium">Upload new market datasets to retrain the Random Forest model and maintain prediction accuracy.</p>
      </div>

      <div 
        onDragOver={e => e.preventDefault()}
        onDrop={onDrop}
        className={`relative glass border-4 border-dashed rounded-[40px] p-20 flex flex-col items-center justify-center transition-all ${
          file ? 'border-leaf-green bg-emerald-500/5' : 'border-emerald-500/20 hover:border-emerald-500/50'
        }`}
      >
        <AnimatePresence mode="wait">
          {!file && (
            <motion.div 
              key="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="flex flex-col items-center gap-6"
            >
              <div className="w-24 h-24 bg-white/5 rounded-3xl flex items-center justify-center group-hover:scale-110 transition-transform">
                <FileText size={40} className="text-emerald-400 opacity-40" />
              </div>
              <p className="text-xl font-bold text-emerald-200">
                Drag & Drop CSV Dataset <span className="block text-sm font-medium text-emerald-500 mt-2 text-center uppercase tracking-widest">or browse local files</span>
              </p>
              <input 
                type="file" accept=".csv" 
                onChange={e => setFile(e.target.files[0])}
                className="absolute inset-0 opacity-0 cursor-pointer"
              />
            </motion.div>
          )}

          {file && status !== 'success' && (
            <motion.div 
              key="file" initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
              className="flex flex-col items-center gap-8 w-full max-w-lg"
            >
              <div className="w-full glass p-6 rounded-3xl flex items-center gap-6 border border-leaf-green/30 bg-emerald-500/10 shadow-emerald-500/20 shadow-lg">
                <div className="p-4 bg-leaf-green rounded-2xl text-emerald-950">
                  <FileText size={32} />
                </div>
                <div className="flex-1 overflow-hidden">
                  <h4 className="font-black text-white text-xl truncate">{file.name}</h4>
                  <p className="text-sm font-bold text-emerald-400 italic">{(file.size / 1024).toFixed(4)} KB - Ready to analyze</p>
                </div>
                <button 
                  onClick={() => setFile(null)}
                  className="p-3 bg-rose-500/20 text-rose-400 hover:bg-rose-500/40 rounded-xl transition-all border border-rose-500/20"
                >
                  <X size={20} />
                </button>
              </div>

              <div className="w-full grid grid-cols-2 gap-4">
                <div className="glass p-4 rounded-2xl text-center flex flex-col items-center justify-center opacity-70">
                  <CheckCircle size={16} className="text-leaf-green mb-1" />
                  <span className="text-[10px] uppercase font-black text-emerald-200">Auto Mapping</span>
                  <p className="text-xs font-bold text-white italic">Active</p>
                </div>
                <div className="glass p-4 rounded-2xl text-center flex flex-col items-center justify-center opacity-70">
                  <RefreshCw size={16} className="text-leaf-green mb-1" />
                  <span className="text-[10px] uppercase font-black text-emerald-200">Data Cleaner</span>
                  <p className="text-xs font-bold text-white italic">Enabled</p>
                </div>
              </div>

              <motion.button
                whileHover={{ scale: 1.02 }}
                whileTap={{ scale: 0.98 }}
                onClick={handleUpload}
                disabled={status === 'uploading'}
                className="w-full py-5 bg-leaf-green text-emerald-950 font-black text-2xl rounded-3xl flex items-center justify-center gap-4 shadow-2xl transition-all uppercase tracking-tight"
              >
                {status === 'uploading' ? (
                  <div className="flex items-center gap-4">
                    <RefreshCw className="animate-spin" />
                    <span>RETRAINING AI...</span>
                  </div>
                ) : "Start Model Retraining"}
              </motion.button>
            </motion.div>
          )}

          {status === 'success' && (
            <motion.div 
              key="success" initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
              className="flex flex-col items-center gap-6"
            >
              <div className="w-32 h-32 bg-leaf-green rounded-full flex items-center justify-center shadow-2xl border-4 border-emerald-950/20 relative">
                 <CheckCircle size={80} className="text-emerald-950" />
                 <motion.div 
                   animate={{ scale: [1, 1.5], opacity: [0.5, 0] }} 
                   transition={{ repeat: Infinity, duration: 2 }}
                   className="absolute inset-0 bg-leaf-green rounded-full"
                 />
              </div>
              <h3 className="text-3xl font-black text-white italic tracking-tighter uppercase">{message || "Retrain Success!"}</h3>
              <p className="text-emerald-300 font-medium">Random Forest model has been updated with new data patterns.</p>
              <button 
                onClick={() => { setFile(null); setStatus('idle'); }}
                className="mt-4 px-8 py-3 bg-white/10 hover:bg-white/20 text-emerald-50 font-black rounded-2xl border border-white/10 transition-all uppercase tracking-widest text-xs"
              >
                 Upload Another Dataset
              </button>
            </motion.div>
          )}

          {status === 'error' && (
            <motion.div 
              key="error" initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
              className="flex flex-col items-center gap-6"
            >
              <div className="w-24 h-24 bg-rose-500 rounded-3xl flex items-center justify-center shadow-xl">
                 <AlertCircle size={48} className="text-white" />
              </div>
              <h3 className="text-2xl font-bold text-white uppercase italic">Retraining Failed</h3>
              <p className="text-rose-400 font-medium">{message}</p>
              <button 
                onClick={() => setStatus('idle')}
                className="mt-4 px-8 py-3 bg-white/10 text-emerald-50 rounded-2xl hover:bg-white/20 transition-all font-black text-xs uppercase"
              >
                 Try Again
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-8 mt-12">
        <div className="p-8 glass-emerald rounded-3xl border border-emerald-500/20">
          <h4 className="text-xl font-black text-white italic mb-4">Required CSV Format</h4>
          <code className="text-[10px] md:text-sm bg-black/40 p-6 block rounded-2xl text-emerald-400 font-mono leading-relaxed border border-white/5 shadow-inner">
            # Columns Required:<br/>
            rainfall, temperature, demand, region_id, price<br/>
            <br/>
            # Example Row:<br/>
            1200, 28, 7.5, 0, 45.20
          </code>
        </div>
        <div className="p-8 glass rounded-3xl border border-white/10 space-y-4">
          <h4 className="text-xl font-black text-white italic">Auto-Analysis</h4>
          <p className="text-sm font-medium text-emerald-300 leading-relaxed">
            Our backend automatically cleans missing values, normalizes features, and performs recursive feature elimination before training.
          </p>
          <div className="flex items-center gap-4 pt-4">
            <div className="px-5 py-2 bg-emerald-500/20 rounded-full border border-emerald-500/20 text-leaf-green text-[10px] font-black tracking-widest uppercase italic">XGBoost Optimized</div>
            <div className="px-5 py-2 bg-emerald-500/20 rounded-full border border-emerald-500/20 text-leaf-green text-[10px] font-black tracking-widest uppercase italic">Scikit-Learn Ready</div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DataUpload;
