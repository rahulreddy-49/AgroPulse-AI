import React, { useState, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { useDropzone } from 'react-dropzone';
import { motion, AnimatePresence } from 'framer-motion';
import { Upload, Camera, CheckCircle2, AlertCircle, RefreshCcw, ShieldCheck, Activity } from 'lucide-react';
import { detectCropDisease } from '../api/service';

interface ScanResult {
  disease: string;
  confidence: number;
  severity: string;
  symptoms: string;
  recommended_treatment: string;
  preventive_measures: string;
  data_classification?: string;
  provenance_status?: string;
  detection_method?: string;
  is_synthetic?: boolean;
  is_verified_vision_model?: boolean;
  source_name?: string;
  disclaimer?: string;
}

const DiseaseScanner: React.FC = () => {
  const locationPath = useLocation();
  const isDemo = new URLSearchParams(locationPath.search).get('mode') === 'demo';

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
    accept: { 'image/*': ['.jpeg', '.jpg', '.png', '.webp'] },
    multiple: false,
  });

  const analyzeImage = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);

    try {
      if (isDemo) {
        await new Promise((r) => setTimeout(r, 600));
        setResult({
          disease: 'Leaf Rust (Puccinia spp.)',
          confidence: 0.93,
          severity: 'Moderate',
          symptoms: 'Scattered orange-brown pustules clustered across leaf blades.',
          recommended_treatment: 'Apply Propiconazole 25% EC @ 1 ml/L within 48 hours.',
          preventive_measures: 'Use rust-resistant cultivars and maintain row airflow.',
          data_classification: 'SYNTHETIC_DEMO_DATA',
          provenance_status: 'heuristic_simulation',
          detection_method: 'demo_placeholder',
          is_synthetic: true,
          is_verified_vision_model: false,
          source_name: 'AgroPulse Demo Mode Foliage Simulator',
          disclaimer:
            'Heuristic / Simulated Screening Only — Demo Mode placeholder output, not a verified plant-pathology diagnosis.',
        });
      } else {
        const res = await detectCropDisease(file);
        setResult(res);
      }
    } catch (err: any) {
      console.error(err);
      setError(err?.response?.data?.detail || 'Failed to analyze the image. Verify backend status.');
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
    <div className="glass border border-emerald-500/20 rounded-3xl p-5 sm:p-8 shadow-premium space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4 min-w-0">
          <div className="w-12 h-12 bg-emerald-500/15 rounded-2xl flex items-center justify-center text-emerald-500 shrink-0">
            <Camera size={24} />
          </div>
          <div className="min-w-0">
            <h3 className="text-xl sm:text-2xl font-black uppercase tracking-tight">AI Crop Health Scanner</h3>
            <p className="text-emerald-600 dark:text-emerald-400/80 font-medium text-xs sm:text-sm">
              Simulated/heuristic leaf screening &amp; educational treatment reference (not a trained CV model)
            </p>
          </div>
        </div>
        <span className="px-3 py-1 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 text-[10px] font-black uppercase tracking-wider">
          Heuristic Simulation • No Vision Model
        </span>
      </div>

      <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2.5">
        <AlertCircle size={16} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          <strong>Important Disclosure:</strong> This scanner is a deterministic filename/hash heuristic simulator for UI demonstration. It does <strong>not</strong> run a genuine computer-vision pathology model — never treat outputs as verified clinical diagnosis.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div>
          {!image ? (
            <div
              {...getRootProps()}
              className={`border-2 border-dashed rounded-3xl p-10 transition-all cursor-pointer flex flex-col items-center justify-center gap-5 h-80 ${
                isDragActive
                  ? 'border-emerald-500 bg-emerald-500/10'
                  : 'border-slate-300 dark:border-white/15 hover:border-emerald-500/50 bg-slate-100/80 dark:bg-slate-900/30'
              }`}
            >
              <input
                {...getInputProps({
                  id: 'disease-leaf-image-input',
                  name: 'leaf_image',
                  'aria-label': 'Upload leaf image for pathology screening',
                })}
              />
              <div className="w-16 h-16 bg-emerald-500/20 rounded-full flex items-center justify-center text-emerald-600 dark:text-emerald-500">
                <Upload size={28} />
              </div>
              <div className="text-center">
                <p className="font-black uppercase text-sm tracking-widest mb-1 text-slate-900 dark:text-white">Drag & Drop Leaf Image</p>
                <p className="text-slate-600 dark:text-slate-400 text-xs font-bold">JPG, PNG, or WEBP (max 10MB)</p>
              </div>
            </div>
          ) : (
            <div className="relative group rounded-3xl overflow-hidden border border-white/10 shadow-2xl h-80 bg-slate-900">
              <img src={image} alt="Uploaded leaf" className="w-full h-full object-cover" />
              <button
                onClick={resetScanner}
                title="Remove image"
                className="absolute top-4 right-4 p-2.5 bg-red-500/85 rounded-xl text-white hover:bg-red-500 transition-all shadow-lg"
              >
                <RefreshCcw size={16} />
              </button>
              <div className="absolute inset-x-0 bottom-0 p-5 bg-linear-to-t from-black/90 to-transparent">
                {!result && (
                  <button
                    onClick={analyzeImage}
                    disabled={loading}
                    className="w-full py-3.5 bg-emerald-500 hover:bg-emerald-600 text-white rounded-2xl font-black uppercase tracking-widest text-xs shadow-xl transition-all flex items-center justify-center gap-2.5 cursor-pointer"
                  >
                    {loading ? <RefreshCcw className="animate-spin" size={18} /> : <ShieldCheck size={18} />}
                    {loading ? 'Analyzing Foliage...' : 'Start Diagnosis'}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="relative">
          <AnimatePresence mode="wait">
            {!result && !error ? (
              <motion.div
                key="placeholder"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex flex-col items-center justify-center h-80 text-center space-y-3 p-6 bg-slate-100/80 dark:bg-slate-900/30 rounded-3xl border border-slate-200 dark:border-white/10"
              >
                <Activity size={36} className="text-slate-500" />
                <p className="text-slate-600 dark:text-slate-400 font-bold text-sm max-w-xs">
                  Upload a leaf photo and run diagnosis to view detected condition, confidence & treatment plan.
                </p>
              </motion.div>
            ) : result ? (
              <motion.div
                key="result"
                initial={{ opacity: 0, x: 16 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-4"
              >
                <div className="p-5 bg-amber-50/80 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-500/35 rounded-3xl relative space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[10px] font-black text-amber-800 dark:text-amber-300 uppercase tracking-widest">
                      Simulated Heuristic Output • Severity: {result.severity}
                    </span>
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-800 dark:text-amber-300 border border-amber-500/30 text-[10px] font-black uppercase">
                      <CheckCircle2 size={12} /> Not Verified CV Diagnosis
                    </span>
                  </div>
                  <h4 className="text-2xl font-black text-slate-900 dark:text-white">{result.disease}</h4>
                  <div className="flex items-center gap-3">
                    <div className="h-2 w-36 bg-slate-200 dark:bg-slate-800 rounded-full overflow-hidden">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${result.confidence * 100}%` }}
                        className="h-full bg-amber-500"
                      />
                    </div>
                    <span className="text-xs font-black text-amber-800 dark:text-amber-300">
                      {Math.round(result.confidence * 100)}% Heuristic Score
                    </span>
                  </div>
                  <p className="text-[11px] font-medium text-amber-900 dark:text-amber-200 leading-relaxed">
                    {result.disclaimer ||
                      'Heuristic / Simulated Screening Only — Not a trained plant-pathology computer-vision model.'}
                  </p>
                </div>

                <div className="p-4 bg-slate-100/90 dark:bg-slate-900/50 border border-slate-200 dark:border-white/10 rounded-2xl space-y-2 text-xs">
                  <p className="text-slate-600 dark:text-slate-400 font-black uppercase tracking-widest text-[10px]">Symptoms</p>
                  <p className="text-slate-800 dark:text-slate-200 leading-relaxed">{result.symptoms}</p>
                </div>

                <div className="p-4 bg-slate-100/90 dark:bg-slate-900/50 border border-slate-200 dark:border-white/10 rounded-2xl space-y-2 text-xs">
                  <p className="text-emerald-700 dark:text-emerald-400 font-black uppercase tracking-widest text-[10px]">
                    Recommended Treatment
                  </p>
                  <p className="text-slate-900 dark:text-white font-semibold leading-relaxed">{result.recommended_treatment}</p>
                  <p className="text-slate-600 dark:text-slate-400 pt-1">Prevention: {result.preventive_measures}</p>
                </div>

                <button
                  onClick={resetScanner}
                  className="w-full py-3 bg-slate-200 dark:bg-white/5 hover:bg-slate-300 dark:hover:bg-white/10 rounded-2xl text-xs font-black uppercase tracking-widest border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white transition-all cursor-pointer"
                >
                  Scan Another Leaf
                </button>
              </motion.div>
            ) : error ? (
              <motion.div
                key="error"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col items-center justify-center h-80 text-center space-y-4 p-6 bg-red-500/10 rounded-3xl border border-red-500/20"
              >
                <AlertCircle size={40} className="text-red-500" />
                <p className="text-red-400 font-bold text-sm">{error}</p>
                <button
                  onClick={resetScanner}
                  className="px-6 py-2 bg-red-500/20 text-red-400 rounded-xl font-bold text-xs uppercase"
                >
                  Try Again
                </button>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};

export default DiseaseScanner;
