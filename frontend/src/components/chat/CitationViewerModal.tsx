import React, { useState, useEffect } from 'react';
import { 
  FileText, 
  X, 
  ChevronLeft, 
  ChevronRight, 
  Copy, 
  Check, 
  Download, 
  ShieldCheck, 
  Sparkles,
  ExternalLink,
  Layers
} from 'lucide-react';
import { documentAPI } from '../../services/api';
import { CitationItem, PagePreviewResponse } from '../../types';

interface CitationViewerModalProps {
  citation: CitationItem | null;
  onClose: () => void;
}

export const CitationViewerModal: React.FC<CitationViewerModalProps> = ({
  citation,
  onClose,
}) => {
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageData, setPageData] = useState<PagePreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (citation) {
      setCurrentPage(citation.page_number);
    }
  }, [citation]);

  useEffect(() => {
    if (!citation) return;
    const fetchPage = async () => {
      setLoading(true);
      try {
        const data = await documentAPI.getPage(citation.document_id, currentPage);
        setPageData(data);
      } catch (e) {
        console.error('Failed to load citation page preview', e);
      } finally {
        setLoading(false);
      }
    };
    fetchPage();
  }, [citation, currentPage]);

  if (!citation) return null;

  const handleCopyCitation = () => {
    const formatted = `[${citation.document_name}, Page ${citation.page_number}]: "${citation.snippet.replace(/\.\.\.$/, '')}"`;
    navigator.clipboard.writeText(formatted);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const cleanSnippetText = citation.snippet.replace(/\.\.\.$/, '').trim();

  // Highlight snippet within page text
  const renderHighlightedPageText = (text: string) => {
    if (!cleanSnippetText || !text.includes(cleanSnippetText)) {
      // If exact string doesn't match perfectly due to normalization, highlight by sentences
      const snippetWords = cleanSnippetText.split(/\s+/).slice(0, 10).join(' ');
      if (snippetWords && text.includes(snippetWords)) {
        const parts = text.split(snippetWords);
        return (
          <>
            {parts[0]}
            <mark className="bg-emerald-500/25 text-emerald-200 border-l-4 border-emerald-400 px-1 py-0.5 rounded font-medium shadow-sm">
              {snippetWords}...
            </mark>
            {parts.slice(1).join(snippetWords)}
          </>
        );
      }
      return <span>{text}</span>;
    }

    const parts = text.split(cleanSnippetText);
    return (
      <>
        {parts[0]}
        <mark className="bg-emerald-500/25 text-emerald-200 border-l-4 border-emerald-400 px-1.5 py-1 rounded font-medium shadow-md">
          {cleanSnippetText}
        </mark>
        {parts.slice(1).join(cleanSnippetText)}
      </>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/75 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-4xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl text-slate-100 flex flex-col max-h-[90vh] overflow-hidden">
        {/* Header */}
        <div className="p-4 sm:px-6 border-b border-slate-800 flex items-center justify-between gap-4 bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-white truncate max-w-xs sm:max-w-md">
                  {citation.document_name}
                </h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  {(citation.score * 100).toFixed(1)}% Match
                </span>
              </div>
              <p className="text-[11px] text-slate-400 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                <span>Page-Aware Grounded Citation Verification</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleCopyCitation}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5 transition border border-slate-700"
              title="Copy citation with document and page attribution"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-emerald-400 font-medium">Copied!</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copy Citation</span>
                </>
              )}
            </button>

            <a
              href={documentAPI.getFileUrl(citation.document_id)}
              download
              target="_blank"
              rel="noreferrer"
              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition border border-slate-700"
              title="Download source file"
            >
              <Download className="w-4 h-4" />
            </a>

            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
              title="Close modal"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
          {/* Grounding Banner */}
          <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs space-y-1.5">
            <div className="flex items-center gap-1.5 font-bold text-emerald-400">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Extracted Source Passage (Used by AI LLM)</span>
            </div>
            <p className="text-slate-300 font-sans leading-relaxed bg-slate-950/60 p-2.5 rounded-lg border border-emerald-500/10 italic">
              "{citation.snippet}"
            </p>
          </div>

          {/* Full Page View with Highlight */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-400 px-1">
              <span className="font-semibold text-slate-200 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-indigo-400" />
                <span>Full Page Text Content (Page {currentPage} of {pageData?.total_pages || '?'})</span>
              </span>
              <span className="text-[11px] font-mono text-slate-500">
                Highlighted in emerald
              </span>
            </div>

            <div className="p-4 sm:p-5 rounded-xl bg-slate-950 border border-slate-800 font-mono text-xs sm:text-[13px] text-slate-300 leading-relaxed whitespace-pre-wrap min-h-[240px] shadow-inner selection:bg-emerald-500 selection:text-slate-950">
              {loading ? (
                <div className="h-40 flex items-center justify-center text-slate-500 gap-2">
                  <div className="w-4 h-4 border-2 border-emerald-400/20 border-t-emerald-400 rounded-full animate-spin" />
                  <span>Loading page text from document...</span>
                </div>
              ) : pageData ? (
                renderHighlightedPageText(pageData.text)
              ) : (
                <span className="text-slate-500">Unable to load page content.</span>
              )}
            </div>
          </div>
        </div>

        {/* Footer Page Navigation */}
        <div className="p-3.5 sm:px-6 border-t border-slate-800 flex items-center justify-between bg-slate-950/80 text-xs">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              disabled={currentPage <= 1 || loading}
              className="p-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 flex items-center gap-1 transition"
            >
              <ChevronLeft className="w-4 h-4" />
              <span>Previous Page</span>
            </button>

            <span className="font-mono text-slate-300 px-2 font-semibold">
              Page {currentPage} / {pageData?.total_pages || 1}
            </span>

            <button
              onClick={() => setCurrentPage((p) => Math.min(pageData?.total_pages || p, p + 1))}
              disabled={!pageData || currentPage >= pageData.total_pages || loading}
              className="p-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 flex items-center gap-1 transition"
            >
              <span>Next Page</span>
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <span className="text-[11px] text-slate-500 hidden sm:inline font-mono">
            100% Offline Verifiable Document Grounding
          </span>
        </div>
      </div>
    </div>
  );
};
