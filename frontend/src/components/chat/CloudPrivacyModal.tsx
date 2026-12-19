import React, { useState } from 'react';
import { 
  ShieldAlert, 
  Lock, 
  Cloud, 
  Check, 
  X, 
  FileText, 
  Cpu, 
  AlertTriangle 
} from 'lucide-react';

interface CloudPrivacyModalProps {
  isOpen: boolean;
  targetMode: 'online' | 'auto';
  onConsent: () => void;
  onCancel: () => void;
}

export const CloudPrivacyModal: React.FC<CloudPrivacyModalProps> = ({
  isOpen,
  targetMode,
  onConsent,
  onCancel,
}) => {
  const [agreed, setAgreed] = useState(false);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-in fade-in duration-200">
      <div className="relative w-full max-w-lg bg-slate-900 border border-amber-500/30 rounded-2xl shadow-2xl text-slate-100 p-6 space-y-5 overflow-hidden">
        {/* Glow Header */}
        <div className="flex items-start gap-4">
          <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400 shrink-0">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <span>Cloud Privacy Notice</span>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-medium bg-amber-500/10 text-amber-400 border border-amber-500/20 uppercase">
                {targetMode} AI Mode
              </span>
            </h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              DocMind AI is an <strong className="text-emerald-400 font-semibold">Offline-First</strong> assistant. 
              Before connecting to an external cloud model, please review what data will be transmitted.
            </p>
          </div>
        </div>

        {/* Informative Security Cards */}
        <div className="space-y-2.5 text-xs">
          <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="flex items-center gap-2 text-slate-200 font-semibold">
              <Cloud className="w-4 h-4 text-cyan-400" />
              <span>What is transmitted to Google Gemini:</span>
            </div>
            <p className="text-slate-400 text-[11px] leading-relaxed">
              Only the <strong>top retrieved text passages</strong> relevant to your specific prompt are sent 
              over an encrypted TLS connection. Your original document files are never uploaded.
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="flex items-center gap-2 text-slate-200 font-semibold">
              <Cpu className="w-4 h-4 text-emerald-400" />
              <span>What remains 100% private and local:</span>
            </div>
            <p className="text-slate-400 text-[11px] leading-relaxed">
              Your physical PDFs, DOCX, and TXT files, local Qdrant vector database, user database, and embeddings 
              remain strictly on your machine.
            </p>
          </div>
        </div>

        {/* Consent Checkbox */}
        <label className="flex items-start gap-3 p-3 rounded-xl bg-amber-500/5 border border-amber-500/20 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={agreed}
            onChange={(e) => setAgreed(e.target.checked)}
            className="mt-0.5 rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-500 h-4 w-4"
          />
          <span className="text-xs text-slate-300 leading-relaxed">
            I explicitly consent to transmitting the retrieved document excerpts required for answering to the Google Gemini API for this session.
          </span>
        </label>

        {/* Action Buttons */}
        <div className="flex items-center justify-end gap-3 pt-2">
          <button
            onClick={onCancel}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-300 transition"
          >
            Keep 100% Offline
          </button>

          <button
            onClick={() => {
              if (agreed) onConsent();
            }}
            disabled={!agreed}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-30 text-slate-950 font-bold text-xs transition flex items-center gap-1.5 shadow-lg shadow-amber-500/10"
          >
            <Check className="w-4 h-4" />
            <span>Confirm & Enable {targetMode === 'online' ? 'Online' : 'Auto'} Mode</span>
          </button>
        </div>
      </div>
    </div>
  );
};
