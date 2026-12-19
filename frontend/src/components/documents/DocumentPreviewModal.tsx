import React, { useState, useEffect } from 'react';
import { 
  X, 
  FileText, 
  ChevronLeft, 
  ChevronRight, 
  Layers, 
  Loader2, 
  AlertCircle,
  Cpu,
  Sparkles,
  CheckCircle2,
  HardDrive
} from 'lucide-react';
import { documentAPI } from '../../services/api';
import { DocumentDetail } from '../../types';

interface DocumentPreviewModalProps {
  documentId: string | null;
  onClose: () => void;
}

export const DocumentPreviewModal: React.FC<DocumentPreviewModalProps> = ({ documentId, onClose }) => {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'pages' | 'chunks'>('pages');
  const [activePageIndex, setActivePageIndex] = useState<number>(0);
  const [activeChunkIndex, setActiveChunkIndex] = useState<number>(0);
  const [embeddingLoading, setEmbeddingLoading] = useState<boolean>(false);
  const [embedSuccess, setEmbedSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!documentId) return;

    setLoading(true);
    setError(null);
    setEmbedSuccess(null);
    documentAPI
      .getPages(documentId)
      .then((data) => {
        setDetail(data);
        setActivePageIndex(0);
        setActiveChunkIndex(0);
      })
      .catch((err) => {
        setError(err.response?.data?.detail || 'Failed to fetch document page preview.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, [documentId]);

  const handleGenerateEmbeddings = async () => {
    if (!documentId) return;
    setEmbeddingLoading(true);
    setEmbedSuccess(null);
    try {
      const res = await fetch(`/api/v1/documents/${documentId}/embed`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('docmind_token')}`,
        },
      });
      const data = await res.json();
      if (res.ok) {
        setEmbedSuccess(`Generated ${data.embedding_dimension}-dim vectors for ${data.chunks_embedded} chunks in ${data.elapsed_seconds}s (CPU).`);
      } else {
        throw new Error(data.detail || 'Embedding generation failed');
      }
    } catch (err: any) {
      alert(err.message || 'Failed to generate embeddings');
    } finally {
      setEmbeddingLoading(false);
    }
  };

  if (!documentId) return null;

  const totalPages = detail?.pages?.length || 0;
  const currentPage = totalPages > 0 ? detail!.pages[activePageIndex] : null;

  const totalChunks = detail?.chunks?.length || 0;
  const currentChunk = totalChunks > 0 && detail?.chunks ? detail.chunks[activeChunkIndex] : null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl text-slate-100 flex flex-col max-h-[88vh]">
        {/* Header */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-teal-500/10 text-teal-400 border border-teal-500/20">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white truncate max-w-md">
                {detail?.file_name || 'Document Inspector'}
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                {detail?.page_count || 0} Pages &bull; {totalChunks} Chunks &bull; {detail?.file_type?.toUpperCase()}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* View Mode Segmented Switcher */}
            <div className="flex p-0.5 bg-slate-950 rounded-xl border border-slate-800">
              <button
                onClick={() => setActiveTab('pages')}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeTab === 'pages'
                    ? 'bg-slate-800 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Pages ({totalPages})
              </button>
              <button
                onClick={() => setActiveTab('chunks')}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeTab === 'chunks'
                    ? 'bg-slate-800 text-emerald-400 shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                RAG Chunks ({totalChunks})
              </button>
            </div>

            <button
              onClick={onClose}
              className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-800 transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {embedSuccess && (
          <div className="mx-6 mt-4 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{embedSuccess}</span>
          </div>
        )}

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {loading ? (
            <div className="py-20 flex flex-col items-center justify-center gap-3 text-slate-400 text-xs">
              <Loader2 className="w-6 h-6 animate-spin text-teal-400" />
              <span>Inspecting document pages and chunk structure...</span>
            </div>
          ) : error ? (
            <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0" />
              <span>{error}</span>
            </div>
          ) : activeTab === 'pages' && currentPage ? (
            /* Page-by-Page View */
            <div className="space-y-4">
              <div className="flex items-center justify-between bg-slate-950 p-2.5 rounded-xl border border-slate-800">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-300">
                  <span className="px-2 py-0.5 rounded bg-teal-500/10 text-teal-400 border border-teal-500/20 font-mono text-[11px]">
                    Page {currentPage.page_number} of {totalPages}
                  </span>
                  <span className="text-slate-500 font-mono text-[11px]">
                    {currentPage.char_count} characters
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setActivePageIndex((prev) => Math.max(0, prev - 1))}
                    disabled={activePageIndex === 0}
                    className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 transition"
                    title="Previous page"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => setActivePageIndex((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={activePageIndex === totalPages - 1}
                    className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 transition"
                    title="Next page"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="p-6 rounded-2xl bg-slate-950/70 border border-slate-800 font-mono text-xs leading-relaxed text-slate-300 whitespace-pre-wrap select-text max-h-[50vh] overflow-y-auto">
                {currentPage.text || (
                  <span className="text-slate-600 italic">No text content detected on this page.</span>
                )}
              </div>
            </div>
          ) : activeTab === 'chunks' && currentChunk ? (
            /* RAG Chunk Inspector View */
            <div className="space-y-4">
              <div className="flex items-center justify-between bg-slate-950 p-2.5 rounded-xl border border-slate-800">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-300">
                  <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono text-[11px]">
                    Chunk {currentChunk.chunk_index + 1} of {totalChunks}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 font-mono text-[11px]">
                    Source Page: {currentChunk.page_number}
                  </span>
                  <span className="text-slate-500 font-mono text-[11px]">
                    ~{currentChunk.token_count} tokens
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setActiveChunkIndex((prev) => Math.max(0, prev - 1))}
                    disabled={activeChunkIndex === 0}
                    className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 transition"
                    title="Previous chunk"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => setActiveChunkIndex((prev) => Math.min(totalChunks - 1, prev + 1))}
                    disabled={activeChunkIndex === totalChunks - 1}
                    className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-300 transition"
                    title="Next chunk"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {/* Chunk Content Preview */}
              <div className="p-6 rounded-2xl bg-slate-950/70 border border-slate-800 font-mono text-xs leading-relaxed text-slate-300 whitespace-pre-wrap select-text max-h-[50vh] overflow-y-auto">
                <div className="text-[10px] text-emerald-400/80 mb-2 font-mono uppercase tracking-wider">
                  // e5-small passage payload (Exact Page Attribution: Page {currentChunk.page_number})
                </div>
                {currentChunk.content}
              </div>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-slate-500">
              No chunks generated. Please reprocess the document.
            </div>
          )}
        </div>

        {/* Footer with Test Local Embedding Trigger */}
        <div className="p-4 border-t border-slate-800 flex items-center justify-between bg-slate-950/60 rounded-b-2xl text-xs text-slate-500">
          <button
            onClick={handleGenerateEmbeddings}
            disabled={embeddingLoading || totalChunks === 0}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition"
          >
            {embeddingLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-400" /> : <Cpu className="w-3.5 h-3.5 text-emerald-400" />}
            <span>{embeddingLoading ? 'Computing 384-Dim Vectors...' : 'Test Local Embeddings (multilingual-e5)'}</span>
          </button>

          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
