import React from 'react';
import { FileText, Upload, Sparkles, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export const DocumentsPlaceholderPage: React.FC = () => {
  const { activeWorkspace } = useAuth();

  return (
    <div className="space-y-6 animate-in fade-in duration-200">
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Document Vault</h1>
          <p className="text-xs text-slate-400 mt-1">
            Manage files indexed in <span className="text-emerald-400 font-semibold">{activeWorkspace?.name || 'Workspace'}</span>
          </p>
        </div>
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-semibold">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>Local Storage Only</span>
        </div>
      </div>

      <div className="p-12 rounded-3xl bg-slate-900/40 border border-slate-800 text-center space-y-4 max-w-xl mx-auto mt-8">
        <div className="w-16 h-16 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mx-auto text-emerald-400">
          <FileText className="w-8 h-8" />
        </div>
        <h3 className="text-lg font-bold text-white">Document Ingestion Pipeline</h3>
        <p className="text-xs text-slate-400 leading-relaxed">
          Document upload and parsing with PyMuPDF, python-docx, and page-aware chunking is scheduled for <span className="text-emerald-400 font-semibold">Phase 4</span>.
        </p>
        <div className="pt-2 text-xs text-slate-500 font-mono">
          Supported file formats: .pdf, .docx, .txt
        </div>
      </div>
    </div>
  );
};
