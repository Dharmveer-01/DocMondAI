import React, { useState, useEffect } from 'react';
import { 
  X, 
  Activity, 
  Cpu, 
  HardDrive, 
  ShieldCheck, 
  AlertTriangle, 
  CheckCircle2, 
  Sparkles, 
  Loader2, 
  RefreshCw,
  Search,
  FileCheck
} from 'lucide-react';
import { evaluationAPI } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { EvaluationResult, SystemProfileResponse } from '../../types';

interface EvaluationDashboardModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const EvaluationDashboardModal: React.FC<EvaluationDashboardModalProps> = ({
  isOpen,
  onClose,
}) => {
  const { activeWorkspace } = useAuth();

  const [profile, setProfile] = useState<SystemProfileResponse | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(false);

  // Interactive evaluation tester state
  const [evalQuery, setEvalQuery] = useState(
    'How does DocMind AI operate offline without a dedicated GPU?'
  );
  const [evalAnswer, setEvalAnswer] = useState(
    'DocMind AI runs completely offline on CPU by using Ollama with the quantized qwen2.5:3b model and multilingual-e5-small 384-dimensional embeddings. It uses embedded Qdrant for vector search.'
  );
  const [evalResult, setEvalResult] = useState<EvaluationResult | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchProfile = async () => {
    setLoadingProfile(true);
    try {
      const data = await evaluationAPI.getSystemProfile();
      setProfile(data);
    } catch (err: any) {
      // Non-blocking
    } finally {
      setLoadingProfile(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      fetchProfile();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleRunEvaluation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!evalQuery.trim() || !evalAnswer.trim()) return;

    setEvaluating(true);
    setError(null);
    try {
      const res = await evaluationAPI.evaluate({
        query: evalQuery.trim(),
        response_text: evalAnswer.trim(),
        workspace_id: activeWorkspace?.id,
      });
      setEvalResult(res);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Evaluation failed.');
    } finally {
      setEvaluating(false);
    }
  };

  const getScoreColor = (score: number) => {
    if (score >= 80) return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20';
    if (score >= 60) return 'text-amber-400 bg-amber-500/10 border-amber-500/20';
    return 'text-rose-400 bg-rose-500/10 border-rose-500/20';
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/75 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl text-slate-100 overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-slate-800 bg-slate-950/40">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Activity className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white">RAG Evaluation & Memory Envelope</h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-medium bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                  16 GB Laptop Certified
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Live RAM profiling, groundedness scoring, and hallucination verification.
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-5 overflow-y-auto space-y-6 flex-1">
          {/* Section 1: System Memory & Hardware Envelope */}
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                <HardDrive className="w-4 h-4 text-emerald-400" />
                <span>Memory Profiler & 16 GB Envelope Verification</span>
              </div>
              <button
                onClick={fetchProfile}
                disabled={loadingProfile}
                className="text-slate-400 hover:text-white p-1 rounded transition text-xs flex items-center gap-1"
                title="Refresh Memory Stats"
              >
                <RefreshCw className={`w-3 h-3 ${loadingProfile ? 'animate-spin' : ''}`} />
                <span className="text-[11px]">Refresh</span>
              </button>
            </div>

            {profile ? (
              <div className="space-y-3">
                {/* Visual RAM Meter */}
                <div>
                  <div className="flex items-center justify-between text-xs mb-1 font-mono">
                    <span className="text-slate-400">
                      System RAM: <span className="text-white font-semibold">{profile.used_ram_gb} GB</span> / {profile.total_ram_gb} GB
                    </span>
                    <span className="text-emerald-400 font-bold">{profile.ram_usage_percent}%</span>
                  </div>
                  <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                    <div 
                      className={`h-full transition-all duration-500 ${
                        profile.ram_usage_percent < 80 ? 'bg-emerald-500' : 'bg-amber-500'
                      }`}
                      style={{ width: `${Math.min(100, profile.ram_usage_percent)}%` }}
                    />
                  </div>
                </div>

                {/* Badges Grid */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1">
                  <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                    <span className="text-[10px] text-slate-500 uppercase block font-medium">Backend RSS RAM</span>
                    <span className="text-xs font-mono font-bold text-indigo-400">
                      {profile.process_memory_rss_mb} MB
                    </span>
                  </div>

                  <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                    <span className="text-[10px] text-slate-500 uppercase block font-medium">Hardware Target</span>
                    <span className="text-xs font-mono font-medium text-slate-300">
                      {profile.hardware_envelope}
                    </span>
                  </div>

                  <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                    <span className="text-[10px] text-slate-500 uppercase block font-medium">Envelope Status</span>
                    <span className="text-xs font-semibold text-emerald-400 flex items-center gap-1">
                      <CheckCircle2 className="w-3 h-3 shrink-0" />
                      {profile.envelope_status}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500 py-2">Loading system memory metrics...</div>
            )}
          </div>

          {/* Section 2: Interactive RAG Groundedness & Hallucination Sandbox */}
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                <Sparkles className="w-4 h-4 text-indigo-400" />
                <span>RAG Groundedness & Citation Evaluation Engine</span>
              </div>
              <span className="text-[11px] text-slate-400 font-mono">
                Context: {activeWorkspace?.name || 'Workspace'}
              </span>
            </div>

            <form onSubmit={handleRunEvaluation} className="space-y-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                  User Question / Prompt
                </label>
                <input
                  type="text"
                  value={evalQuery}
                  onChange={(e) => setEvalQuery(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700/80 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1">
                  Generated Answer to Evaluate
                </label>
                <textarea
                  rows={3}
                  value={evalAnswer}
                  onChange={(e) => setEvalAnswer(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700/80 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={evaluating || !evalQuery.trim() || !evalAnswer.trim()}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition flex items-center gap-1.5 shadow-sm"
                >
                  {evaluating ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Evaluating Groundedness...</span>
                    </>
                  ) : (
                    <>
                      <FileCheck className="w-3.5 h-3.5" />
                      <span>Evaluate RAG Faithfulness</span>
                    </>
                  )}
                </button>
              </div>
            </form>

            {error && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{error}</span>
              </div>
            )}

            {/* Results Display */}
            {evalResult && (
              <div className="mt-4 pt-4 border-t border-slate-800 space-y-4 animate-in fade-in">
                {/* Score Cards */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <div className={`p-3 rounded-xl border text-center ${getScoreColor(evalResult.overall_score)}`}>
                    <span className="text-[10px] uppercase font-bold block opacity-80">RAG Health</span>
                    <span className="text-xl font-mono font-bold">{evalResult.overall_score}%</span>
                  </div>

                  <div className={`p-3 rounded-xl border text-center ${getScoreColor(evalResult.groundedness_score * 100)}`}>
                    <span className="text-[10px] uppercase font-bold block opacity-80">Groundedness</span>
                    <span className="text-xl font-mono font-bold">{Math.round(evalResult.groundedness_score * 100)}%</span>
                  </div>

                  <div className={`p-3 rounded-xl border text-center ${getScoreColor(evalResult.retrieval_relevance_score * 100)}`}>
                    <span className="text-[10px] uppercase font-bold block opacity-80">Relevance</span>
                    <span className="text-xl font-mono font-bold">{Math.round(evalResult.retrieval_relevance_score * 100)}%</span>
                  </div>

                  <div className={`p-3 rounded-xl border text-center ${getScoreColor(evalResult.citation_accuracy_score * 100)}`}>
                    <span className="text-[10px] uppercase font-bold block opacity-80">Citation Precision</span>
                    <span className="text-xl font-mono font-bold">{Math.round(evalResult.citation_accuracy_score * 100)}%</span>
                  </div>
                </div>

                {/* Verdict Pill */}
                <div className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-between text-xs">
                  <span className="text-slate-400">Verdict:</span>
                  <span className="font-semibold text-emerald-400">{evalResult.verdict}</span>
                </div>

                {/* Sentence-by-Sentence Breakdown */}
                {evalResult.sentence_breakdown.length > 0 && (
                  <div className="space-y-2">
                    <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">
                      Claim-by-Claim Faithfulness Breakdown
                    </span>
                    <div className="space-y-1.5">
                      {evalResult.sentence_breakdown.map((s, idx) => (
                        <div 
                          key={idx}
                          className={`p-2.5 rounded-lg border text-xs flex items-start gap-2 ${
                            s.is_grounded 
                              ? 'bg-emerald-500/5 border-emerald-500/20 text-slate-200' 
                              : 'bg-rose-500/5 border-rose-500/20 text-rose-200'
                          }`}
                        >
                          {s.is_grounded ? (
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                          ) : (
                            <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                          )}
                          <div className="flex-1 min-w-0">
                            <p className="leading-relaxed">{s.sentence}</p>
                            <span className="text-[10px] opacity-70 font-mono mt-0.5 block">
                              {s.reason}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
