import React, { useState, useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import { motion, AnimatePresence } from 'framer-motion';
import { Upload, Camera, CheckCircle2, AlertCircle, RefreshCcw, ShieldCheck, Activity } from 'lucide-react';
import axios from 'axios';

interface ScanResult {
  disease: string;
  confidence: number;
  recommended_treatment: string;
}

const DiseaseScanner: React.FC = () => {
  const [image, setImage] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onDrop = useCallback((acceptedFiles: File[]) => {
    const selectedFile = acceptedFiles[0];
    if (selectedFile) {
      setFile(selectedFile);
      setImage(URL.createObjectURL(selectedFile));
      setResult(null);
      setError(null);
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'image/*': ['.jpeg', '.jpg', '.png'] },
    multiple: false
  });

  const analyzeImage = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await axios.post('http://localhost:8000/api/ai/detect-disease', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setResult(response.data);
    } catch (err) {
      console.error(err);
      setError('Failed to analyze the image. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const resetScanner = () => {
    setImage(null);
    setFile(null);
    setResult(null);
    setError(null);
  };

  return (
    <div className="bg-white/5 backdrop-blur-3xl border border-emerald-500/20 rounded-[2.5rem] p-8 shadow-premium overflow-hidden transition-all hover:border-emerald-500/40">
      <div className="flex items-center gap-4 mb-8">
        <div className="w-12 h-12 bg-emerald-500/10 rounded-2xl flex items-center justify-center text-emerald-500 shadow-inner">
          <Camera size={24} />
        </div>
        <div>
          <h3 className="text-2xl font-black text-white uppercase tracking-tight">AI Crop Health Scanner</h3>
          <p className="text-emerald-400/60 font-medium text-sm italic">Analyze leaf images for disease detection</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-10">
        {/* Upload Area */}
        <div className="space-y-6">
          {!image ? (
            <div 
              {...getRootProps()} 
              className={`border-2 border-dashed rounded-4xl p-12 transition-all cursor-pointer flex flex-col items-center justify-center gap-6 h-80
                ${isDragActive ? 'border-emerald-500 bg-emerald-500/10 scale-95' : 'border-white/10 hover:border-emerald-500/50 hover:bg-white/5 bg-slate-900/30'}`}
            >
              <input {...getInputProps()} />
              <div className="w-20 h-20 bg-emerald-500/20 rounded-full flex items-center justify-center text-emerald-500 animate-pulse">
                <Upload size={32} />
              </div>
              <div className="text-center">
                <p className="text-white font-black uppercase text-sm tracking-widest mb-1">Drag and Drop Image</p>
                <p className="text-slate-500 text-xs font-bold">JPG, PNG (max 5MB)</p>
              </div>
            </div>
          ) : (
            <div className="relative group rounded-4xl overflow-hidden border border-white/10 shadow-2xl h-80 bg-slate-900">
              <img src={image} alt="Upload" className="w-full h-full object-cover opacity-80 group-hover:opacity-100 transition-all" />
              <button 
                onClick={resetScanner}
                className="absolute top-4 right-4 p-3 bg-red-500/80 backdrop-blur-md rounded-2xl text-white hover:bg-red-500 transition-all shadow-lg"
              >
                <RefreshCcw size={18} />
              </button>
              <div className="absolute inset-x-0 bottom-0 p-6 bg-linear-to-t from-black to-transparent">
                  {!result && (
                    <button 
                        onClick={analyzeImage}
                        disabled={loading}
                        className="w-full py-4 bg-emerald-500 text-white rounded-2xl font-black uppercase tracking-widest text-sm shadow-premium hover:bg-emerald-400 transition-all flex items-center justify-center gap-3"
                    >
                        {loading ? <RefreshCcw className="animate-spin" size={20} /> : <ShieldCheck size={20} />}
                        {loading ? 'Analyzing...' : 'Start Diagnosis'}
                    </button>
                  )}
              </div>
            </div>
          )}
        </div>

        {/* Results Area */}
        <div className="relative">
          <AnimatePresence mode="wait">
            {!result && !error ? (
              <motion.div 
                key="placeholder"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex flex-col items-center justify-center h-full text-center space-y-4 p-6 bg-slate-900/20 rounded-4xl border border-white/5"
              >
                <div className="w-16 h-16 border border-white/10 rounded-3xl flex items-center justify-center text-slate-700">
                    <Activity size={32} className="opacity-20" />
                </div>
                <p className="text-slate-500 font-bold text-sm">Upload an image to start the AI analysis engine</p>
              </motion.div>
            ) : result ? (
              <motion.div 
                key="result"
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <div className="p-6 bg-emerald-500/10 border border-emerald-500/20 rounded-4xl relative overflow-hidden">
                    <div className="absolute top-0 right-0 p-4">
                        <CheckCircle2 className="text-emerald-500" size={32} />
                    </div>
                    <p className="text-[10px] font-black text-emerald-500 uppercase tracking-[0.2em] mb-2">Detection Result</p>
                    <h4 className="text-4xl font-black text-white mb-2">{result.disease}</h4>
                    <div className="flex items-center gap-2 mb-4">
                        <div className="h-1.5 w-32 bg-slate-800 rounded-full overflow-hidden">
                            <motion.div 
                                initial={{ width: 0 }}
                                animate={{ width: `${result.confidence * 100}%` }}
                                className="h-full bg-emerald-500"
                            />
                        </div>
                        <span className="text-xs font-black text-emerald-400">{Math.round(result.confidence * 100)}% Confidence</span>
                    </div>
                </div>

                <div className="p-6 bg-slate-900/50 border border-white/5 rounded-4xl shadow-inner">
                    <p className="text-[10px] font-black text-slate-400 uppercase tracking-[0.2em] mb-4">Recommended Treatment</p>
                    <p className="text-white font-medium leading-relaxed">{result.recommended_treatment}</p>
                </div>

                <button 
                  onClick={resetScanner}
                  className="w-full py-3 bg-white/5 text-slate-400 hover:text-white rounded-2xl text-xs font-black uppercase tracking-widest border border-white/10 hover:border-emerald-500/40 transition-all"
                >
                  Scan Another Image
                </button>
              </motion.div>
            ) : error ? (
              <motion.div 
                key="error"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col items-center justify-center h-full text-center space-y-4 p-6 bg-red-500/10 rounded-4xl border border-red-500/20"
              >
                <AlertCircle size={48} className="text-red-500" />
                <p className="text-red-400 font-bold">{error}</p>
                <button onClick={resetScanner} className="px-6 py-2 bg-red-500/20 text-red-500 rounded-xl font-bold text-xs uppercase">Retry</button>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};

export default DiseaseScanner;
