import React from 'react';
import { MessageSquare, Cpu, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export const ChatPlaceholderPage: React.FC = () => {
  const { activeWorkspace } = useAuth();

  return (
    <div className="space-y-6 animate-in fade-in duration-200">
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">AI Knowledge Assistant</h1>
          <p className="text-xs text-slate-400 mt-1">
            Grounded RAG conversations for <span className="text-emerald-400 font-semibold">{activeWorkspace?.name || 'Workspace'}</span>
          </p>
        </div>
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 text-xs font-semibold">
          <Cpu className="w-3.5 h-3.5" />
          <span>Qwen 2.5 3B (Offline)</span>
        </div>
      </div>

      <div className="p-12 rounded-3xl bg-slate-900/40 border border-slate-800 text-center space-y-4 max-w-xl mx-auto mt-8">
        <div className="w-16 h-16 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center mx-auto text-indigo-400">
          <MessageSquare className="w-8 h-8" />
        </div>
        <h3 className="text-lg font-bold text-white">RAG Chat & Citation Engine</h3>
        <p className="text-xs text-slate-400 leading-relaxed">
          Full offline streaming chat with Ollama and accurate document citations will activate in <span className="text-indigo-400 font-semibold">Phase 7 & 8</span> after document chunking and vector indexing.
        </p>
      </div>
    </div>
  );
};
