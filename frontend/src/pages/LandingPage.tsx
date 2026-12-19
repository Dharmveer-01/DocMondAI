import React from 'react';
import { 
  ShieldCheck, 
  Cpu, 
  HardDrive, 
  FileText, 
  WifiOff, 
  Sparkles, 
  CheckCircle2, 
  ChevronRight, 
  Search, 
  Layers, 
  Lock,
  ArrowRight,
  ExternalLink,
  BookOpen
} from 'lucide-react';

interface LandingPageProps {
  onGetStarted: () => void;
}

export const LandingPage: React.FC<LandingPageProps> = ({ onGetStarted }) => {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-emerald-500 selection:text-slate-950">
      {/* Top Header */}
      <header className="border-b border-slate-800/80 bg-slate-900/60 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-emerald-500 to-teal-400 flex items-center justify-center shadow-lg shadow-emerald-500/20">
              <ShieldCheck className="w-6 h-6 text-slate-950" />
            </div>
            <div>
              <span className="font-bold text-lg tracking-tight bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
                DocMind AI
              </span>
              <span className="ml-2 text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                Offline-First RAG
              </span>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <button
              onClick={onGetStarted}
              className="text-xs font-semibold text-slate-300 hover:text-white transition hidden sm:block"
            >
              Sign In
            </button>
            <button
              onClick={onGetStarted}
              className="px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20"
            >
              Get Started
            </button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-20 pb-16 text-center">
        <div className="max-w-3xl mx-auto space-y-6">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-slate-800/90 border border-slate-700 text-xs font-medium text-slate-300 shadow-sm">
            <WifiOff className="w-3.5 h-3.5 text-emerald-400" />
            <span>Zero Cloud Leakage &bull; 100% Local Privacy</span>
          </div>

          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-[1.15]">
            Your Private AI <br />
            <span className="bg-gradient-to-r from-emerald-400 via-teal-300 to-cyan-400 bg-clip-text text-transparent">
              Knowledge Assistant
            </span>
          </h1>

          <p className="text-base sm:text-lg text-slate-400 leading-relaxed max-w-2xl mx-auto">
            DocMind AI is a production-grade, offline-first Retrieval-Augmented Generation (RAG) platform. 
            Chat with PDFs, DOCX, and TXT files on CPU with accurate page citations and optional cloud AI acceleration.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-4 pt-4">
            <button
              onClick={onGetStarted}
              className="inline-flex items-center gap-2.5 px-6 py-3 rounded-xl bg-emerald-500 text-slate-950 font-bold text-sm hover:bg-emerald-400 transition shadow-lg shadow-emerald-500/25"
            >
              <span>Launch Local Assistant</span>
              <ArrowRight className="w-4 h-4" />
            </button>

            <a
              href="http://127.0.0.1:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-slate-800/80 hover:bg-slate-800 text-slate-200 font-semibold text-sm border border-slate-700 transition"
            >
              <span>Explore REST APIs</span>
              <ExternalLink className="w-4 h-4 text-slate-400" />
            </a>
          </div>
        </div>
      </section>

      {/* Feature Grid */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 border-t border-slate-800/80">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
            Engineered for Privacy, Speed, and Accuracy
          </h2>
          <p className="text-sm text-slate-400 mt-3">
            Every layer from document chunking to vector search and CPU inference is optimized for zero data leakage.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {/* Feature 1 */}
          <div className="p-7 rounded-2xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 transition space-y-4">
            <div className="w-12 h-12 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
              <Cpu className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-white">Quantized Local LLM</h3>
            <p className="text-sm text-slate-400 leading-relaxed">
              Runs Qwen 2.5 3B (Q4_K_M) via Ollama locally on CPU. Fast ~20 tokens/sec generation on 16GB RAM without needing a dedicated GPU.
            </p>
            <div className="text-xs text-indigo-300 font-mono bg-indigo-950/40 px-3 py-1 rounded-lg border border-indigo-900/40 inline-block">
              CPU Quantized Inference
            </div>
          </div>

          {/* Feature 2 */}
          <div className="p-7 rounded-2xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 transition space-y-4">
            <div className="w-12 h-12 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
              <HardDrive className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-white">Local Multilingual Embeddings</h3>
            <p className="text-sm text-slate-400 leading-relaxed">
              Native English and Hindi semantic vector search using local <code className="text-emerald-400 font-mono">multilingual-e5-small</code> stored in embedded Qdrant.
            </p>
            <div className="text-xs text-emerald-300 font-mono bg-emerald-950/40 px-3 py-1 rounded-lg border border-emerald-900/40 inline-block">
              Embedded Qdrant &bull; 384-Dim
            </div>
          </div>

          {/* Feature 3 */}
          <div className="p-7 rounded-2xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 transition space-y-4">
            <div className="w-12 h-12 rounded-xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center text-teal-400">
              <FileText className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-white">Exact Page Citations</h3>
            <p className="text-sm text-slate-400 leading-relaxed">
              Preserves exact page numbers and chunk boundaries across PyMuPDF and python-docx pipelines. Click any citation to inspect the source passage.
            </p>
            <div className="text-xs text-teal-300 font-mono bg-teal-950/40 px-3 py-1 rounded-lg border border-teal-900/40 inline-block">
              Verifiable Grounding
            </div>
          </div>
        </div>
      </section>

      {/* How it Works Pipeline */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 border-t border-slate-800/80">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
            How DocMind AI Operates
          </h2>
          <p className="text-sm text-slate-400 mt-3">
            A clear 4-step offline-first pipeline that protects your intellectual property.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 space-y-3">
            <div className="text-xs font-mono font-bold text-emerald-400">STEP 01</div>
            <h4 className="font-bold text-white text-base">Document Ingestion</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Upload PDFs, DOCX, or TXT documents. Text and page metadata are extracted without leaving your laptop.
            </p>
          </div>

          <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 space-y-3">
            <div className="text-xs font-mono font-bold text-emerald-400">STEP 02</div>
            <h4 className="font-bold text-white text-base">Page-Aware Chunking</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Text is split into structure-aware 400-token chunks with 60-token overlap, tagging each chunk with document ID and page number.
            </p>
          </div>

          <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 space-y-3">
            <div className="text-xs font-mono font-bold text-emerald-400">STEP 03</div>
            <h4 className="font-bold text-white text-base">Hybrid Search</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Combines dense semantic vectors with BM25 keyword matching in local Qdrant to find exact passages.
            </p>
          </div>

          <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 space-y-3">
            <div className="text-xs font-mono font-bold text-emerald-400">STEP 04</div>
            <h4 className="font-bold text-white text-base">Grounded Answers</h4>
            <p className="text-xs text-slate-400 leading-relaxed">
              Qwen 2.5 3B generates answers synthesized strictly from retrieved passages, attaching verifiable page citations.
            </p>
          </div>
        </div>
      </section>

      {/* Call to Action Footer */}
      <footer className="mt-auto border-t border-slate-800 py-12 bg-slate-900/30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-6">
          <div>
            <span className="font-bold text-white text-sm">DocMind AI</span>
            <p className="text-xs text-slate-500 mt-1">Your Private AI Knowledge Assistant &bull; Offline-First RAG</p>
          </div>
          <button
            onClick={onGetStarted}
            className="px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20"
          >
            Get Started Now
          </button>
        </div>
      </footer>
    </div>
  );
};
