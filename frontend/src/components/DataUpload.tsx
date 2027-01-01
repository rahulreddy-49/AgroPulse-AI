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
  ShieldAlert,
  KeyRound,
  Eye,
} from 'lucide-react';
import { uploadDataset, previewUploadDataset, getSampleCsvUrl } from '../api/service';

interface DataUploadProps {
  isDemo?: boolean;
  onModelUpdated?: () => void;
}

export type UploadErrorKind =
  | 'admin_setup_required'
  | 'unauthorized'
  | 'invalid_csv'
  | 'validation_failed'
  | 'training_failed';

export interface ClassifiedUploadError {
  kind: UploadErrorKind;
  title: string;
  detail: string;
  guidance: string;
}

export function classifyUploadError(err: any): ClassifiedUploadError {
  const status = err?.response?.status as number | undefined;
  const rawDetail = err?.response?.data?.detail;
  const detail =
    typeof rawDetail === 'string' && rawDetail.trim()
      ? rawDetail.trim()
      : Array.isArray(rawDetail)
      ? rawDetail.map((item: any) => item?.msg || JSON.stringify(item)).join('; ')
      : '';

  if (status === 503 || detail.includes('ADMIN_API_KEY')) {
    return {
      kind: 'admin_setup_required',
      title: 'Admin Setup Required',
      detail:
        detail ||
        'Model retraining requires owner configuration of ADMIN_API_KEY on the backend server.',
      guidance:
        'Configure ADMIN_API_KEY inside backend/.env and restart FastAPI. Never place secrets in React, frontend env files, or Git.',
    };
  }

  if (status === 401 || status === 403) {
    return {
      kind: 'unauthorized',
      title: 'Administrator Authorization Failed',
      detail:
        detail ||
        (status === 401
          ? 'Administrator API key is required for model retraining.'
          : 'The provided administrator API key was rejected by the server.'),
      guidance:
        'Provide the exact ADMIN_API_KEY configured in backend/.env. The key is never retained by the browser.',
    };
  }

  if (status === 400 || status === 413) {
    return {
      kind: 'invalid_csv',
      title: 'Invalid CSV File',
      detail: detail || 'Unsupported file format, empty upload, or file exceeds server limit.',
      guidance:
        'Upload a non-empty UTF-8 .csv file below the maximum upload size, or start from the sample CSV template.',
    };
  }

  if (status === 422) {
    return {
      kind: 'validation_failed',
      title: 'CSV Schema Validation Failed',
      detail: detail || 'CSV columns, row count, or numeric ranges failed validation.',
      guidance:
        'Ensure at least 20 valid rows with columns: rainfall, temperature, demand, region_id, price.',
    };
  }

  return {
    kind: 'training_failed',
    title: 'Training Failed',
    detail:
      detail ||
      (err?.message
        ? `Unable to complete retraining request (${err.message}).`
        : 'Unexpected retraining error on the server.'),
    guidance:
      'Verify the backend server is reachable on its configured URL and inspect server logs if the error persists.',
  };
}

const DataUpload: React.FC<DataUploadProps> = ({ isDemo, onModelUpdated }) => {
  // Keep slots 0..6 in order for admin security state tests.
  const [file, setFile] = useState<File | null>(null);
  const [adminKey, setAdminKey] = useState('');
  const [status, setStatus] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [message, setMessage] = useState('');
  const [metrics, setMetrics] = useState<Record<string, number> | null>(null);
  const [newVersion, setNewVersion] = useState<string>('');
  const [trainingSource, setTrainingSource] = useState<string>('');
  const [classifiedError, setClassifiedError] = useState<ClassifiedUploadError | null>(null);
  const [previewResult, setPreviewResult] = useState<Awaited<ReturnType<typeof previewUploadDataset>> | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const selectFile = (nextFile: File | null) => {
    setFile(nextFile);
    setAdminKey('');
    setStatus('idle');
    setClassifiedError(null);
    setPreviewResult(null);
    setPreviewError(null);
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (isDemo) return;
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile && droppedFile.name.toLowerCase().endsWith('.csv')) {
      selectFile(droppedFile);
    }
  };

  const handlePreview = async () => {
    if (!file || isDemo) return;
    setPreviewLoading(true);
    setPreviewError(null);
    const keyToSend = adminKey;
    try {
      const res = await previewUploadDataset(file, keyToSend);
      setPreviewResult(res);
    } catch (err: any) {
      const parsed = classifyUploadError(err);
      setPreviewResult(null);
      setPreviewError(`${parsed.title}: ${parsed.detail}`);
    } finally {
      setAdminKey('');
      setPreviewLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!file || isDemo) return;
    setStatus('uploading');
    setClassifiedError(null);
    const keyToSend = adminKey;
    const expectedSha = previewResult?.sha256;
    try {
      const res = await uploadDataset(file, keyToSend, expectedSha);
      setStatus('success');
      setMessage(res.message || 'RandomForest model successfully retrained.');
      setMetrics(res.accuracy_metrics || null);
      setNewVersion(res.model_version || '');
      setTrainingSource(res.training_source || 'uploaded_csv');
      onModelUpdated?.();
    } catch (err: any) {
      const parsed = classifyUploadError(err);
      setStatus('error');
      setMessage(parsed.detail);
      setClassifiedError(parsed);
    } finally {
      setAdminKey('');
    }
  };

  const resetState = () => {
    setFile(null);
    setAdminKey('');
    setStatus('idle');
    setMessage('');
    setMetrics(null);
    setTrainingSource('');
    setClassifiedError(null);
    setPreviewResult(null);
    setPreviewLoading(false);
    setPreviewError(null);
  };

  const isSetupRequired = classifiedError?.kind === 'admin_setup_required';

  return (
    <div className="space-y-8 py-4 max-w-4xl mx-auto">
      <div className="flex flex-col items-center text-center gap-4">
        <div className="p-4 bg-emerald-500 rounded-2xl shadow-xl shadow-emerald-500/25">
          <UploadCloud size={36} className="text-white" />
        </div>
        <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-700 dark:text-amber-400 text-[10px] font-black uppercase tracking-widest">
          <ShieldAlert size={13} /> Administrator Only • Protected Endpoint
        </div>
        <h2 className="text-3xl md:text-4xl font-black uppercase tracking-tight">
          ML Model Retraining Lab
        </h2>
        <p className="text-slate-600 dark:text-slate-400 max-w-xl text-sm font-medium leading-relaxed">
          Administrator workspace for uploading historical CSV datasets (
          <code className="text-emerald-700 dark:text-emerald-400 font-bold">
            rainfall, temperature, demand, region_id, price
          </code>
          ) to retrain and version the Random Forest pricing model.
        </p>
        <p className="text-[11px] text-slate-700 dark:text-slate-300 max-w-xl bg-amber-50/90 dark:bg-white/5 border border-amber-200 dark:border-white/10 rounded-xl px-4 py-2">
          Security notice: Retraining requires owner-configured{' '}
          <code className="text-amber-800 dark:text-amber-300 font-bold">ADMIN_API_KEY</code> in{' '}
          <code className="font-mono">backend/.env</code>. Keys entered here are transmitted once per request, cleared immediately afterward, and never persisted in the browser.
        </p>
        <a
          href={getSampleCsvUrl()}
          download="agropulse_sample_dataset.csv"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-600 hover:text-white text-xs font-black uppercase tracking-wider transition-all"
        >
          <Download size={14} /> Download Sample CSV Template
        </a>
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
        className="glass p-2 rounded-3xl transition-all"
      >
        <div className="p-4 sm:p-10 rounded-2xl border-2 border-dashed border-slate-300 dark:border-white/15 flex flex-col items-center justify-center min-h-[320px] relative">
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
                  <div className="flex items-center gap-2 px-4 py-2 bg-amber-500/15 border border-amber-500/30 rounded-full text-amber-700 dark:text-amber-400 text-xs font-black uppercase">
                    <AlertCircle size={14} /> Disabled in Demo Mode
                  </div>
                )}
                <div className="w-20 h-20 bg-slate-100 dark:bg-slate-900/60 rounded-2xl flex items-center justify-center border border-slate-200 dark:border-white/10">
                  <FileText size={36} className="text-emerald-600 dark:text-emerald-500" />
                </div>
                <div>
                  <p className="text-xl font-black uppercase mb-1">Drop CSV Dataset Here</p>
                  <p className="text-xs font-bold text-slate-600 dark:text-slate-400 uppercase tracking-wider">
                    Or click anywhere inside this area to browse files
                  </p>
                </div>
                {!isDemo && (
                  <input
                    id="ml-csv-file-input"
                    name="csv_file"
                    aria-label="Upload CSV training dataset"
                    type="file"
                    accept=".csv"
                    onChange={(e) => selectFile(e.target.files?.[0] || null)}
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
                  <div className="p-3 bg-emerald-600 rounded-xl text-white">
                    <FileText size={24} />
                  </div>
                  <div className="flex-1 overflow-hidden">
                    <h4 className="font-black text-base truncate">{file.name}</h4>
                    <p className="text-xs font-bold text-emerald-700 dark:text-emerald-400">
                      {(file.size / 1024).toFixed(1)} KB • Ready to train
                    </p>
                  </div>
                  <button
                    onClick={resetState}
                    className="p-2 bg-red-500/15 text-red-600 dark:text-red-400 hover:bg-red-500 hover:text-white rounded-xl transition-all cursor-pointer"
                  >
                    <X size={18} />
                  </button>
                </div>

                <div className="w-full space-y-2">
                  <label
                    htmlFor="ml-admin-api-key"
                    className="block text-[10px] font-black uppercase tracking-widest text-slate-600 dark:text-slate-400"
                  >
                    Administrator API Key (Optional if signed in as PLATFORM_ADMIN • Never Saved)
                  </label>
                  <input
                    id="ml-admin-api-key"
                    name="admin_api_key"
                    type="password"
                    autoComplete="off"
                    value={adminKey}
                    onChange={(e) => setAdminKey(e.target.value)}
                    placeholder="Optional server ADMIN_API_KEY..."
                    className="w-full px-4 py-3 rounded-2xl bg-white dark:bg-slate-900/70 border border-slate-300 dark:border-white/10 focus:border-emerald-500 outline-none text-sm font-semibold text-slate-900 dark:text-white"
                  />
                </div>

                {previewError ? (
                  <div
                    role="alert"
                    className="w-full rounded-xl border border-red-300 dark:border-red-500/40 bg-red-50 dark:bg-red-950/30 p-3 text-xs font-semibold text-red-700 dark:text-red-300 break-words"
                  >
                    {previewError}
                  </div>
                ) : null}

                {previewResult ? (
                  <div className="w-full rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-3.5 space-y-2 text-xs text-left">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-black text-emerald-700 dark:text-emerald-400 uppercase tracking-wide">
                        Dry-Run Preview Validated ({previewResult.total_valid_rows} rows)
                      </span>
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded-full bg-slate-200/70 dark:bg-white/10">
                        training_executed: {String(previewResult.training_executed)} · artifacts_modified: {String(previewResult.artifacts_modified)}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] break-all text-slate-700 dark:text-slate-300">
                      SHA-256: {previewResult.sha256}
                    </div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-400">
                      Model transition: v{previewResult.current_model_version} → v{previewResult.predicted_next_version}
                    </div>
                    {previewResult.sample_rows?.length > 0 ? (
                      <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
                        <table className="w-full text-[11px] font-mono text-left">
                          <thead className="bg-slate-100 dark:bg-white/5">
                            <tr>
                              <th className="px-2 py-1">rain</th>
                              <th className="px-2 py-1">temp</th>
                              <th className="px-2 py-1">demand</th>
                              <th className="px-2 py-1">reg</th>
                              <th className="px-2 py-1">price</th>
                            </tr>
                          </thead>
                          <tbody>
                            {previewResult.sample_rows.map((r, i) => (
                              <tr key={i} className="border-t border-slate-200 dark:border-white/10">
                                <td className="px-2 py-1">{r.rainfall}</td>
                                <td className="px-2 py-1">{r.temperature}</td>
                                <td className="px-2 py-1">{r.demand}</td>
                                <td className="px-2 py-1">{r.region_id}</td>
                                <td className="px-2 py-1">{r.price}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <div className="w-full flex flex-col sm:flex-row gap-2.5">
                  <button
                    type="button"
                    onClick={handlePreview}
                    disabled={previewLoading || status === 'uploading'}
                    className="sm:flex-1 py-3.5 px-4 bg-slate-200 dark:bg-white/10 hover:bg-slate-300 dark:hover:bg-white/15 text-slate-900 dark:text-white font-black text-xs sm:text-sm rounded-2xl flex items-center justify-center gap-2 transition-all uppercase cursor-pointer disabled:opacity-50"
                  >
                    <Eye size={16} />
                    <span>{previewLoading ? 'Previewing...' : 'Preview CSV (Dry-Run)'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleUpload}
                    disabled={status === 'uploading' || previewLoading}
                    className="sm:flex-1 py-3.5 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-black text-xs sm:text-sm rounded-2xl flex items-center justify-center gap-2 shadow-xl transition-all uppercase cursor-pointer disabled:opacity-50"
                  >
                    {status === 'uploading' ? (
                      <>
                        <RefreshCw className="animate-spin" size={18} />
                        <span>Retraining Model...</span>
                      </>
                    ) : (
                      <>
                        <span>Upload & Retrain Model</span>
                        <ArrowRightCircle size={18} />
                      </>
                    )}
                  </button>
                </div>
              </motion.div>
            )}

            {(status === 'success' || status === 'error') && (
              <motion.div
                key="status"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col items-center gap-5 text-center max-w-lg"
              >
                <div
                  className={`p-5 rounded-full ${
                    status === 'success'
                      ? 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400'
                      : isSetupRequired
                      ? 'bg-amber-500/20 text-amber-600 dark:text-amber-400'
                      : 'bg-red-500/20 text-red-600 dark:text-red-400'
                  }`}
                >
                  {status === 'success' ? (
                    <CheckCircle size={48} />
                  ) : isSetupRequired ? (
                    <KeyRound size={48} />
                  ) : (
                    <AlertCircle size={48} />
                  )}
                </div>
                <div className="space-y-2">
                  <h3
                    className={`text-2xl font-black uppercase ${
                      status === 'success'
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : isSetupRequired
                        ? 'text-amber-600 dark:text-amber-400'
                        : 'text-red-600 dark:text-red-400'
                    }`}
                  >
                    {status === 'success'
                      ? `Model Updated (v${newVersion})`
                      : classifiedError?.title || 'Training Failed'}
                  </h3>
                  {status === 'success' && trainingSource && (
                    <span className="inline-block mt-1.5 px-2.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-700 dark:text-amber-400 text-[10px] font-black uppercase tracking-wider">
                      Source: {trainingSource} (Unverified Provenance)
                    </span>
                  )}
                  <p className="text-slate-700 dark:text-slate-300 text-sm font-semibold">{message}</p>
                  {status === 'error' && classifiedError?.guidance && (
                    <div
                      className={`p-3.5 rounded-xl border text-xs text-left leading-relaxed ${
                        isSetupRequired
                          ? 'bg-amber-50 dark:bg-amber-950/30 border-amber-200 dark:border-amber-500/30 text-amber-950 dark:text-amber-200'
                          : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300'
                      }`}
                    >
                      <strong className="block uppercase text-[10px] tracking-wider mb-1">
                        {isSetupRequired ? 'Local Owner Setup (No Secret Committed)' : 'Next Step'}
                      </strong>
                      {classifiedError.guidance}
                    </div>
                  )}
                </div>
                {metrics && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 w-full min-w-0">
                    <div className="p-3 bg-slate-100 dark:bg-white/5 rounded-xl border border-slate-200 dark:border-white/10">
                      <p className="text-[10px] uppercase text-slate-500 dark:text-slate-400 font-bold">Holdout R²</p>
                      <p className="text-base font-black text-emerald-600 dark:text-emerald-400">{metrics.r2?.toFixed(3)}</p>
                    </div>
                    <div className="p-3 bg-slate-100 dark:bg-white/5 rounded-xl border border-slate-200 dark:border-white/10">
                      <p className="text-[10px] uppercase text-slate-500 dark:text-slate-400 font-bold">MAE (₹)</p>
                      <p className="text-base font-black">{metrics.mae?.toFixed(1)}</p>
                    </div>
                    <div className="p-3 bg-slate-100 dark:bg-white/5 rounded-xl border border-slate-200 dark:border-white/10">
                      <p className="text-[10px] uppercase text-slate-500 dark:text-slate-400 font-bold">Samples</p>
                      <p className="text-base font-black">{metrics.samples}</p>
                    </div>
                  </div>
                )}
                <div className="flex flex-wrap items-center justify-center gap-3">
                  {file && status === 'error' && classifiedError?.kind !== 'admin_setup_required' && (
                    <button
                      type="button"
                      onClick={() => {
                        setStatus('idle');
                        setMessage('');
                        setClassifiedError(null);
                      }}
                      className="px-6 py-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl font-black uppercase text-xs tracking-widest transition-all cursor-pointer"
                    >
                      Retry With Key
                    </button>
                  )}
                  <button
                    onClick={resetState}
                    className="px-8 py-3 bg-slate-200 dark:bg-white/10 hover:bg-slate-300 dark:hover:bg-white/15 text-slate-900 dark:text-white rounded-xl font-black uppercase text-xs tracking-widest transition-all cursor-pointer"
                  >
                    Upload Another CSV
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};

export default DataUpload;
