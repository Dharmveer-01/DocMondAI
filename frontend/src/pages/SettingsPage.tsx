import React, { useState, useEffect } from 'react';
import {
  Cpu,
  Cloud,
  Sparkles,
  ShieldAlert,
  RotateCcw,
  Languages,
  Zap,
  Activity,
} from 'lucide-react';
import { systemAPI, chatAPI } from '../services/api';
import { usePreferences } from '../contexts/PreferencesContext';
import { SystemStatus, OllamaStatus, LanguagePreference, PerformanceMode } from '../types';

export const SettingsPage: React.FC = () => {
  const { preferences, updatePreferences, resetPreferences } = usePreferences();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [ollamaStatus, setOllamaStatus] = useState<OllamaStatus | null>(null);
  const [metricsSummary, setMetricsSummary] = useState<any>(null);

  useEffect(() => {
    systemAPI.getStatus().then(setStatus).catch(() => null);
    chatAPI.getOllamaStatus().then(setOllamaStatus).catch(() => null);
    systemAPI.getMetrics().then(setMetricsSummary).catch(() => null);
  }, []);

  const installedModels = ollamaStatus?.models && ollamaStatus.models.length > 0
    ? ollamaStatus.models
    : ['qwen2.5:3b'];

  return (
    <div className="space-y-6 max-w-4xl animate-in fade-in duration-200">
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">AI & Retrieval Settings</h1>
          <p className="text-xs text-slate-400 mt-1">
            All preferences are saved automatically and applied to every chat query.
          </p>
        </div>
        <button
          onClick={resetPreferences}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-300 border border-slate-700 transition"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Reset Defaults</span>
        </button>
      </div>

      {/* AI Operating Mode */}
      <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider">AI Operating Mode</h3>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div
            onClick={() => updatePreferences({ aiMode: 'offline' })}
            className={`p-4 rounded-xl border cursor-pointer transition space-y-2 ${
              preferences.aiMode === 'offline'
                ? 'bg-emerald-500/10 border-emerald-500/50 text-white shadow-lg shadow-emerald-500/5'
                : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold text-xs text-emerald-400">OFFLINE (DEFAULT)</span>
              <Cpu className="w-4 h-4 text-emerald-400" />
            </div>
            <p className="text-[11px] leading-relaxed">
              Ollama local inference with local embeddings & Qdrant. Zero external network calls.
            </p>
          </div>

          <div
            onClick={() => updatePreferences({ aiMode: 'auto' })}
            className={`p-4 rounded-xl border cursor-pointer transition space-y-2 ${
              preferences.aiMode === 'auto'
                ? 'bg-indigo-500/10 border-indigo-500/50 text-white shadow-lg shadow-indigo-500/5'
                : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold text-xs text-indigo-400">AUTO FAILOVER</span>
              <Sparkles className="w-4 h-4 text-indigo-400" />
            </div>
            <p className="text-[11px] leading-relaxed">
              Prefers local Ollama. Uses cloud fallback only if Ollama is offline and you give consent.
            </p>
          </div>

          <div
            onClick={() => updatePreferences({ aiMode: 'online' })}
            className={`p-4 rounded-xl border cursor-pointer transition space-y-2 ${
              preferences.aiMode === 'online'
                ? 'bg-teal-500/10 border-teal-500/50 text-white shadow-lg shadow-teal-500/5'
                : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold text-xs text-teal-400">ONLINE (GEMINI)</span>
              <Cloud className="w-4 h-4 text-teal-400" />
            </div>
            <p className="text-[11px] leading-relaxed">
              Cloud generation via {status?.online_ai?.model || preferences.geminiModel}. Explicit consent required.
            </p>
          </div>
        </div>

        {preferences.aiMode === 'online' && (
          <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs flex items-center gap-2.5">
            <ShieldAlert className="w-4 h-4 shrink-0" />
            <span>Cloud Privacy Notice: Only retrieved document excerpts for your query are sent to Google Gemini after explicit consent.</span>
          </div>
        )}
      </div>

      {/* Language & Performance Profile */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Languages className="w-4 h-4 text-emerald-400" />
            <span>Default Response Language</span>
          </h3>
          <div className="grid grid-cols-2 gap-2.5">
            {(
              [
                { id: 'hinglish', label: 'Hinglish (Roman)', desc: 'Default natural mix' },
                { id: 'english', label: 'English', desc: 'Simple clear English' },
                { id: 'hindi', label: 'Hindi', desc: 'Devanagari script' },
                { id: 'auto', label: 'Auto Detect', desc: 'Follows query script' },
              ] as { id: LanguagePreference; label: string; desc: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                onClick={() => updatePreferences({ language: opt.id })}
                className={`p-3 rounded-xl border text-left transition ${
                  preferences.language === opt.id
                    ? 'bg-emerald-500/10 border-emerald-500/50 text-white'
                    : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
                }`}
              >
                <div className="text-xs font-bold">{opt.label}</div>
                <div className="text-[10px] text-slate-400 mt-0.5">{opt.desc}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Zap className="w-4 h-4 text-indigo-400" />
            <span>Performance Mode (16 GB CPU)</span>
          </h3>
          <div className="space-y-2">
            {(
              [
                { id: 'fast', label: 'Fast Mode', desc: '3 chunks • 2048 ctx • concise replies' },
                { id: 'balanced', label: 'Balanced Mode (Recommended)', desc: '4 chunks • 3072 ctx • quality + speed' },
                { id: 'detailed', label: 'Detailed Mode', desc: '6 chunks • 4096 ctx • deep explanations' },
              ] as { id: PerformanceMode; label: string; desc: string }[]
            ).map((mode) => (
              <button
                key={mode.id}
                onClick={() => updatePreferences({ performanceMode: mode.id })}
                className={`w-full p-2.5 px-3 rounded-xl border text-left transition flex items-center justify-between ${
                  preferences.performanceMode === mode.id
                    ? 'bg-indigo-500/10 border-indigo-500/50 text-white'
                    : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
                }`}
              >
                <div>
                  <div className="text-xs font-bold">{mode.label}</div>
                  <div className="text-[10px] text-slate-400">{mode.desc}</div>
                </div>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Model Selection & Hyperparameters */}
      <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-6">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider">Models & Generation Parameters</h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              Offline Ollama Model
            </label>
            <select
              value={preferences.ollamaModel}
              onChange={(e) => updatePreferences({ ollamaModel: e.target.value })}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500"
            >
              {installedModels.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              Online Gemini Model (Optional)
            </label>
            <select
              value={preferences.geminiModel}
              onChange={(e) => updatePreferences({ geminiModel: e.target.value })}
              className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500"
            >
              <option value="gemini-2.5-flash">gemini-2.5-flash</option>
              <option value="gemini-2.5-pro">gemini-2.5-pro</option>
              <option value="gemini-2.0-flash">gemini-2.0-flash</option>
            </select>
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <div className="flex justify-between text-xs font-semibold text-slate-300 mb-2">
              <span>Generation Temperature</span>
              <span className="font-mono text-emerald-400">{preferences.temperature}</span>
            </div>
            <input
              type="range"
              min="0.0"
              max="1.0"
              step="0.05"
              value={preferences.temperature}
              onChange={(e) => updatePreferences({ temperature: parseFloat(e.target.value) })}
              className="w-full accent-emerald-500"
            />
            <span className="text-[10px] text-slate-500 block mt-1">
              Recommended: 0.3 for factual, grounded, non-repetitive answers.
            </span>
          </div>
        </div>
      </div>

      {/* Live Performance Metrics Summary */}
      {metricsSummary && (
        <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Activity className="w-4 h-4 text-emerald-400" />
            <span>Runtime Performance Telemetry</span>
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-[10px] text-slate-500 uppercase">Avg Speed</div>
              <div className="text-base font-mono font-bold text-emerald-400 mt-0.5">
                {metricsSummary.avg_tokens_per_second || 0} tok/s
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-[10px] text-slate-500 uppercase">Avg TTFT</div>
              <div className="text-base font-mono font-bold text-indigo-400 mt-0.5">
                {metricsSummary.avg_ttft_ms || 0} ms
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-[10px] text-slate-500 uppercase">Process RAM</div>
              <div className="text-base font-mono font-bold text-white mt-0.5">
                {metricsSummary.system_resources?.ram_rss_mb || 0} MB
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-[10px] text-slate-500 uppercase">Dups Removed</div>
              <div className="text-base font-mono font-bold text-amber-400 mt-0.5">
                {metricsSummary.total_duplicate_chunks_removed || 0}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
