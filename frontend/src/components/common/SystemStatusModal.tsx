import React, { useEffect, useState } from 'react';
import { X, Activity, Cpu, HardDrive, Database, ShieldCheck, RefreshCw, AlertCircle, CheckCircle2 } from 'lucide-react';
import { systemAPI } from '../../services/api';
import { SystemStatus } from '../../types';

interface SystemStatusModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const SystemStatusModal: React.FC<SystemStatusModalProps> = ({ isOpen, onClose }) => {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStatus = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await systemAPI.getStatus();
      setStatus(data);
    } catch (err: any) {
      setError('Unable to communicate with the backend diagnostics service.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      fetchStatus();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl text-slate-100 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Activity className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-white">System Diagnostics & AI Status</h3>
              <p className="text-xs text-slate-400">Live runtime checks for Ollama, models, Qdrant, embeddings, and DB</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={fetchStatus}
              disabled={loading}
              className="p-1.5 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-lg transition"
              title="Refresh diagnostics"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={onClose}
              className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-800 transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {error ? (
          <div className="mt-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-3">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
        ) : loading && !status ? (
          <div className="py-12 flex flex-col items-center justify-center gap-3 text-slate-400 text-xs">
            <RefreshCw className="w-6 h-6 animate-spin text-emerald-400" />
            <span>Probing local AI services...</span>
          </div>
        ) : status ? (
          <div className="mt-5 space-y-4 text-xs">
            {/* Offline AI Status Card */}
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-slate-200">
                  <Cpu className="w-4 h-4 text-indigo-400" />
                  <span>Local LLM Engine (Ollama)</span>
                </div>
                <div className="flex items-center gap-1.5">
                  {status.offline_ai.is_reachable && status.offline_ai.target_model_installed ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[11px] font-medium">
                      <CheckCircle2 className="w-3 h-3" />
                      Active & Model Ready
                    </span>
                  ) : status.offline_ai.is_reachable ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/20 text-[11px] font-medium">
                      <AlertCircle className="w-3 h-3" />
                      Target Model Missing
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20 text-[11px] font-medium">
                      <AlertCircle className="w-3 h-3" />
                      Ollama Offline
                    </span>
                  )}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2 text-slate-400 pt-1 font-mono text-[11px]">
                <div>Target Model: <span className="text-slate-200">{status.offline_ai.model}</span></div>
                <div>CPU Threads: <span className="text-slate-200">{status.offline_ai.cpu_threads}</span></div>
                <div>Context Window: <span className="text-slate-200">{status.offline_ai.context_window} tokens</span></div>
                <div>Keep Alive: <span className="text-slate-200">{status.offline_ai.keep_alive || '15m'}</span></div>
                <div className="col-span-2">
                  Installed Models:{' '}
                  <span className="text-emerald-400">
                    {status.offline_ai.installed_models && status.offline_ai.installed_models.length > 0
                      ? status.offline_ai.installed_models.join(', ')
                      : 'None detected'}
                  </span>
                </div>
              </div>
              {status.offline_ai.error && (
                <div className="p-2.5 rounded-lg bg-amber-950/30 border border-amber-800/40 text-amber-300 text-[11px] leading-relaxed">
                  {status.offline_ai.error}
                </div>
              )}
            </div>

            {/* Vector Database & Embeddings Card */}
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-slate-200">
                  <HardDrive className="w-4 h-4 text-emerald-400" />
                  <span>Vector Database & Embeddings</span>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                    status.vector_database.is_healthy
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                      : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                  }`}
                >
                  {status.vector_database.is_healthy ? `Healthy (${status.vector_database.total_vectors ?? 0} vectors)` : 'Qdrant Error'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-slate-400 pt-1 font-mono text-[11px]">
                <div>Engine: <span className="text-slate-200">{status.vector_database.engine} ({status.vector_database.mode})</span></div>
                <div>Collection: <span className="text-slate-200">{status.vector_database.collection}</span></div>
                <div>Embeddings: <span className="text-slate-200">{status.embeddings.model}</span></div>
                <div>Model State: <span className={status.embeddings.is_loaded ? 'text-emerald-400' : 'text-amber-400'}>{status.embeddings.is_loaded ? 'Loaded in RAM' : 'Standby (Lazy)'}</span></div>
              </div>
            </div>

            {/* Database & Cloud AI Card */}
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-slate-200">
                  <Database className="w-4 h-4 text-teal-400" />
                  <span>Relational Database & Cloud AI Bridge</span>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                    status.database.is_healthy
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                      : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                  }`}
                >
                  {status.database.is_healthy ? 'DB Connected' : 'DB Error'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-slate-400 pt-1 font-mono text-[11px]">
                <div>Database Type: <span className="text-slate-200">{status.database.url_type.toUpperCase()}</span></div>
                <div>Online AI ({status.online_ai.model}): <span className="text-slate-200">{status.online_ai.is_configured ? 'Configured' : 'Not Set (Optional)'}</span></div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-[11px] flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>DocMind AI never transmits document text or query embeddings to any cloud service without your explicit consent.</span>
              </div>
            </div>
          </div>
        ) : null}

        <div className="mt-6 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-xl transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
