import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  UploadCloud,
  CheckCircle,
  FileText,
  X,
  AlertCircle,
  RefreshCw,
  Download,
  ArrowRightCircle,
} from 'lucide-react';
import { uploadDataset, getSampleCsvUrl } from '../api/service';

interface DataUploadProps {
  isDemo?: boolean;
  onModelUpdated?: () => void;
}

const DataUpload: React.FC<DataUploadProps> = ({ isDemo, onModelUpdated }) => {
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [message, setMessage] = useState('');
  const [metrics, setMetrics] = useState<Record<string, number> | null>(null);
  const [newVersion, setNewVersion] = useState<string>('');

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (isDemo) return;
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile && droppedFile.name.toLowerCase().endsWith('.csv')) {
      setFile(droppedFile);
      setStatus('idle');
    }
  };

  const handleUpload = async () => {
    if (!file || isDemo) return;
    setStatus('uploading');
    try {
      const res = await uploadDataset(file);
      setStatus('success');
      setMessage(res.message || 'RandomForest model successfully retrained.');
      setMetrics(res.accuracy_metrics || null);
      setNewVersion(res.model_version || '');
      onModelUpdated?.();
    } catch (err: any) {
      setStatus('error');
      setMessage(err.response?.data?.detail || 'Dataset validation failed.');
    }
  };

  const resetState = () => {
    setFile(null);
    setStatus('idle');
    setMessage('');
    setMetrics(null);
  };

  return (
    <div className="space-y-8 py-4 max-w-4xl mx-auto">
      <div className="flex flex-col items-center text-center gap-4">
        <div className="p-4 bg-emerald-500 rounded-2xl shadow-xl shadow-emerald-500/25">
          <UploadCloud size={36} className="text-white" />
        </div>
        <h2 className="text-3xl md:text-4xl font-black uppercase tracking-tight">
          ML Model Retraining Lab
        </h2>
        <p className="text-slate-400 max-w-xl text-sm font-medium leading-relaxed">
          Upload historical market CSV data (<code className="text-emerald-400">rainfall, temperature, demand, region_id, price</code>)
          to retrain and version the Random Forest pricing model.
        </p>
        <a
          href={getSampleCsvUrl()}
          download="agropulse_sample_dataset.csv"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500 hover:text-white text-xs font-black uppercase tracking-wider transition-all"
        >
          <Download size={14} /> Download Sample CSV Template
        </a>
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
        className="glass p-2 rounded-3xl transition-all"
      >
        <div className="p-10 rounded-2xl border-2 border-dashed border-white/15 flex flex-col items-center justify-center min-h-[320px] relative">
          <AnimatePresence mode="wait">
            {!file && (
              <motion.div
                key="empty"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex flex-col items-center gap-5 text-center"
              >
                {isDemo && (
                  <div className="flex items-center gap-2 px-4 py-2 bg-amber-500/15 border border-amber-500/30 rounded-full text-amber-400 text-xs font-black uppercase">
                    <AlertCircle size={14} /> Disabled in Demo Mode
                  </div>
                )}
                <div className="w-20 h-20 bg-slate-900/60 rounded-2xl flex items-center justify-center border border-white/10">
                  <FileText size={36} className="text-emerald-500" />
                </div>
                <div>
                  <p className="text-xl font-black uppercase mb-1">Drop CSV Dataset Here</p>
                  <p className="text-xs font-bold text-slate-400 uppercase tracking-wider">
                    Or click anywhere inside this area to browse files
                  </p>
                </div>
                {!isDemo && (
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                    className="absolute inset-0 opacity-0 cursor-pointer"
                  />
                )}
              </motion.div>
            )}

            {file && status !== 'success' && status !== 'error' && (
              <motion.div
                key="file"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col items-center gap-6 w-full max-w-lg"
              >
                <div className="w-full p-5 rounded-2xl flex items-center gap-4 border border-emerald-500/30 bg-emerald-500/10">
                  <div className="p-3 bg-emerald-500 rounded-xl text-white">
                    <FileText size={24} />
                  </div>
                  <div className="flex-1 overflow-hidden">
                    <h4 className="font-black text-base truncate">{file.name}</h4>
                    <p className="text-xs font-bold text-emerald-400">
                      {(file.size / 1024).toFixed(1)} KB • Ready to train
                    </p>
                  </div>
                  <button
                    onClick={() => setFile(null)}
                    className="p-2 bg-red-500/15 text-red-400 hover:bg-red-500 hover:text-white rounded-xl transition-all"
                  >
                    <X size={18} />
                  </button>
                </div>

                <button
                  onClick={handleUpload}
                  disabled={status === 'uploading'}
                  className="w-full py-4 bg-emerald-500 hover:bg-emerald-600 text-white font-black text-base rounded-2xl flex items-center justify-center gap-3 shadow-xl transition-all uppercase cursor-pointer"
                >
                  {status === 'uploading' ? (
                    <>
                      <RefreshCw className="animate-spin" size={20} />
                      <span>Retraining Model...</span>
                    </>
                  ) : (
                    <>
                      <span>Upload & Retrain Model</span>
                      <ArrowRightCircle size={20} />
                    </>
                  )}
                </button>
              </motion.div>
            )}

            {(status === 'success' || status === 'error') && (
              <motion.div
                key="status"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col items-center gap-5 text-center max-w-md"
              >
                <div
                  className={`p-5 rounded-full ${
                    status === 'success' ? 'bg-emerald-500/20 text-emerald-500' : 'bg-red-500/20 text-red-500'
                  }`}
                >
                  {status === 'success' ? <CheckCircle size={48} /> : <AlertCircle size={48} />}
                </div>
                <div>
                  <h3 className={`text-2xl font-black uppercase ${status === 'success' ? 'text-emerald-400' : 'text-red-400'}`}>
                    {status === 'success' ? `Model Updated (v${newVersion})` : 'Training Failed'}
                  </h3>
                  <p className="text-slate-300 text-sm font-medium mt-2">{message}</p>
                </div>
                {metrics && (
                  <div className="grid grid-cols-3 gap-3 w-full">
                    <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                      <p className="text-[10px] uppercase text-slate-400 font-bold">R² Score</p>
                      <p className="text-base font-black text-emerald-400">{metrics.r2?.toFixed(3)}</p>
                    </div>
                    <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                      <p className="text-[10px] uppercase text-slate-400 font-bold">MAE (₹)</p>
                      <p className="text-base font-black">{metrics.mae?.toFixed(1)}</p>
                    </div>
                    <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                      <p className="text-[10px] uppercase text-slate-400 font-bold">Samples</p>
                      <p className="text-base font-black">{metrics.samples}</p>
                    </div>
                  </div>
                )}
                <button
                  onClick={resetState}
                  className="px-8 py-3 bg-white/10 hover:bg-white/15 rounded-xl font-black uppercase text-xs tracking-widest transition-all"
                >
                  Upload Another CSV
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
