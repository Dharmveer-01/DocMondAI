import React, { useState, useEffect } from 'react';
import {
  FileText,
  Upload,
  Search,
  Trash2,
  Eye,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Clock,
  FileCode,
  FileSpreadsheet,
  Plus,
  Sparkles,
  MessageSquare,
  Ban,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { documentAPI } from '../services/api';
import { DocumentItem } from '../types';
import { DocumentUploadModal } from '../components/documents/DocumentUploadModal';
import { DocumentPreviewModal } from '../components/documents/DocumentPreviewModal';
import { SemanticSearchTester } from '../components/documents/SemanticSearchTester';

interface DocumentsPageProps {
  onAskDocument?: (docId: string) => void;
}

export const DocumentsPage: React.FC<DocumentsPageProps> = ({ onAskDocument }) => {
  const { activeWorkspace } = useAuth();
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeTab, setActiveTab] = useState<'vault' | 'search'>('vault');
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [previewDocId, setPreviewDocId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);

  const fetchDocuments = async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setActionError(null);
    try {
      const data = await documentAPI.list(activeWorkspace.id, searchQuery);
      setDocuments(data);
    } catch (err: any) {
      setActionError('Failed to load documents for this workspace.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocuments();
  }, [activeWorkspace?.id, searchQuery]);

  // Poll status ONLY while any document is actively queued or processing (never idle polling)
  const hasActiveIndexing = documents.some(
    (d) => d.status === 'pending' || d.status === 'processing'
  );
  useEffect(() => {
    if (!hasActiveIndexing || !activeWorkspace) return;
    const timer = setInterval(async () => {
      try {
        const updatedList = await documentAPI.list(activeWorkspace.id, searchQuery);
        setDocuments(updatedList);
      } catch {
        // ignore transient polling failure
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [hasActiveIndexing, activeWorkspace?.id, searchQuery]);

  const handleDelete = async (docId: string, fileName: string) => {
    if (!window.confirm(`Are you sure you want to delete '${fileName}'?`)) return;

    setDeletingId(docId);
    try {
      await documentAPI.delete(docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err: any) {
      setActionError(err.response?.data?.detail || 'Failed to delete document.');
    } finally {
      setDeletingId(null);
    }
  };

  const handleCancel = async (docId: string) => {
    setActionError(null);
    try {
      await documentAPI.cancel(docId);
      fetchDocuments();
    } catch (err: any) {
      setActionError(err.response?.data?.detail || 'Failed to cancel document indexing.');
    }
  };

  const handleReprocess = async (docId: string) => {
    setReprocessingId(docId);
    setActionError(null);
    try {
      const updated = await documentAPI.reprocess(docId, true);
      setDocuments((prev) => prev.map((d) => (d.id === docId ? updated : d)));
    } catch (err: any) {
      setActionError(err.response?.data?.detail || 'Failed to reprocess document.');
      fetchDocuments();
    } finally {
      setReprocessingId(null);
    }
  };

  const getStageLabel = (stage?: string, status?: string) => {
    const s = (stage || status || '').toLowerCase();
    const map: Record<string, string> = {
      uploading: 'Uploading',
      validating: 'Validating',
      pending: 'Queued',
      extracting: 'Extracting text',
      reading: 'Extracting text',
      chunking: 'Creating chunks',
      embedding: 'Generating embeddings',
      indexing: 'Generating embeddings',
      saving: 'Saving vectors',
      completed: 'Ready',
      ready: 'Ready',
      failed: 'Failed',
      cancelled: 'Cancelled',
    };
    return map[s] || 'Processing';
  };

  const getFormatIcon = (type: string) => {
    switch (type.toLowerCase()) {
      case 'pdf':
        return <FileText className="w-4 h-4 text-rose-400" />;
      case 'docx':
        return <FileSpreadsheet className="w-4 h-4 text-blue-400" />;
      default:
        return <FileCode className="w-4 h-4 text-emerald-400" />;
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const readyCount = documents.filter((d) => d.status === 'completed').length;
  const totalBytes = documents.reduce((acc, d) => acc + (d.file_size || 0), 0);

  return (
    <div className="space-y-6 animate-in fade-in duration-200">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight flex items-center gap-2 flex-wrap">
            <span>Document Management</span>
            <span className="text-xs font-mono font-medium px-2 py-0.5 rounded-full bg-slate-800 text-slate-400 border border-slate-700">
              {readyCount}/{documents.length} Ready • {formatFileSize(totalBytes)}
            </span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Indexed in workspace <span className="text-emerald-400 font-semibold">{activeWorkspace?.name}</span>
          </p>
        </div>

        <button
          onClick={() => setIsUploadOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20 self-start sm:self-auto"
        >
          <Upload className="w-3.5 h-3.5" />
          <span>Upload Documents</span>
        </button>
      </div>

      {actionError && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2.5">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      <div className="flex items-center gap-2 border-b border-slate-800">
        <button
          onClick={() => setActiveTab('vault')}
          className={`flex items-center gap-2 px-4 py-2.5 text-xs font-semibold border-b-2 transition -mb-px ${
            activeTab === 'vault'
              ? 'border-emerald-500 text-emerald-400'
              : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          <FileText className="w-4 h-4" />
          <span>Files & Vault</span>
          <span className="px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-slate-800 text-slate-300">
            {documents.length}
          </span>
        </button>

        <button
          onClick={() => setActiveTab('search')}
          className={`flex items-center gap-2 px-4 py-2.5 text-xs font-semibold border-b-2 transition -mb-px ${
            activeTab === 'search'
              ? 'border-indigo-500 text-indigo-400'
              : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          <Sparkles className="w-4 h-4" />
          <span>Hybrid Search Explorer</span>
        </button>
      </div>

      {activeTab === 'search' ? (
        <SemanticSearchTester />
      ) : (
        <>
          <div className="flex items-center gap-4">
            <div className="relative flex-1">
              <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-500">
                <Search className="w-4 h-4" />
              </div>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search documents by title or file name..."
                className="w-full pl-10 pr-3.5 py-2.5 bg-slate-900 border border-slate-800 rounded-xl text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition"
              />
            </div>

            <button
              onClick={fetchDocuments}
              className="p-2.5 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition"
              title="Refresh document list"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-emerald-400' : ''}`} />
            </button>
          </div>

          {documents.length === 0 && !loading ? (
            <div className="p-12 border-2 border-dashed border-slate-800 rounded-3xl text-center space-y-4 max-w-lg mx-auto mt-6">
              <div className="w-14 h-14 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mx-auto text-emerald-400">
                <FileText className="w-7 h-7" />
              </div>
              <div className="space-y-1">
                <h3 className="text-base font-bold text-white">No documents found</h3>
                <p className="text-xs text-slate-400">
                  {searchQuery
                    ? `No documents matching "${searchQuery}". Try a different keyword.`
                    : 'Upload PDF, DOCX, or TXT documents to extract pages, index chunks, and start chatting.'}
                </p>
              </div>
              <button
                onClick={() => setIsUploadOpen(true)}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20"
              >
                <Plus className="w-4 h-4" />
                <span>Upload Document</span>
              </button>
            </div>
          ) : (
            <div className="bg-slate-900/60 border border-slate-800 rounded-2xl overflow-hidden shadow-xl">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950/80 border-b border-slate-800 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="py-3.5 px-4">Document</th>
                      <th className="py-3.5 px-4">Type</th>
                      <th className="py-3.5 px-4">Pages / Chunks</th>
                      <th className="py-3.5 px-4">Size</th>
                      <th className="py-3.5 px-4">Status</th>
                      <th className="py-3.5 px-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300">
                    {documents.map((doc) => (
                      <tr key={doc.id} className="hover:bg-slate-800/40 transition">
                        <td className="py-3.5 px-4">
                          <div className="flex items-center gap-3">
                            <div className="p-2 rounded-lg bg-slate-800 shrink-0">
                              {getFormatIcon(doc.file_type)}
                            </div>
                            <div className="min-w-0">
                              <p className="font-semibold text-white truncate max-w-xs sm:max-w-md">
                                {doc.title}
                              </p>
                              <p className="text-[11px] text-slate-500 font-mono truncate max-w-xs">
                                {doc.file_name}
                              </p>
                              {(doc.status === 'failed' || doc.status === 'cancelled') && doc.error_message && (
                                <p className="text-[10px] text-rose-400 mt-0.5 max-w-md truncate" title={doc.error_message}>
                                  {doc.error_message}
                                </p>
                              )}
                            </div>
                          </div>
                        </td>

                        <td className="py-3.5 px-4">
                          <span className="uppercase text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                            {doc.file_type}
                          </span>
                        </td>

                        <td className="py-3.5 px-4 font-mono text-[11px]">
                          {doc.page_count > 0
                            ? doc.status === 'processing' && (doc.processed_pages || 0) > 0
                              ? `${doc.processed_pages}/${doc.page_count} pgs • ${doc.chunk_count} chunks`
                              : `${doc.page_count} pgs • ${doc.chunk_count} chunks`
                            : '-'}
                        </td>

                        <td className="py-3.5 px-4 font-mono text-slate-400">
                          {formatFileSize(doc.file_size)}
                        </td>

                        <td className="py-3.5 px-4">
                          {doc.status === 'completed' ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                              <CheckCircle2 className="w-3 h-3" />
                              Ready
                            </span>
                          ) : doc.status === 'processing' || doc.status === 'pending' ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-400 bg-amber-500/10 px-2 py-0.5 rounded-full border border-amber-500/20">
                              <Clock className="w-3 h-3 animate-spin" />
                              {getStageLabel(doc.processing_stage, doc.status)}
                            </span>
                          ) : doc.status === 'cancelled' ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-300 bg-slate-700/40 px-2 py-0.5 rounded-full border border-slate-600/40">
                              <Ban className="w-3 h-3" />
                              Cancelled
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-400 bg-rose-500/10 px-2 py-0.5 rounded-full border border-rose-500/20">
                              <AlertCircle className="w-3 h-3" />
                              Failed
                            </span>
                          )}
                        </td>

                        <td className="py-3.5 px-4 text-right">
                          <div className="flex items-center justify-end gap-1.5">
                            {onAskDocument && doc.status === 'completed' && (
                              <button
                                onClick={() => onAskDocument(doc.id)}
                                className="px-2 py-1 rounded-lg text-[11px] font-semibold bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 border border-emerald-500/20 transition flex items-center gap-1"
                                title="Chat with this document"
                              >
                                <MessageSquare className="w-3 h-3" />
                                <span>Ask</span>
                              </button>
                            )}

                            {(doc.status === 'pending' || doc.status === 'processing') && (
                              <button
                                onClick={() => handleCancel(doc.id)}
                                className="p-1.5 rounded-lg text-amber-400 hover:text-rose-400 hover:bg-slate-800 transition"
                                title="Cancel Indexing"
                              >
                                <Ban className="w-4 h-4" />
                              </button>
                            )}

                            <button
                              onClick={() => setPreviewDocId(doc.id)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-teal-300 hover:bg-slate-800 transition"
                              title="Preview Extracted Pages"
                            >
                              <Eye className="w-4 h-4" />
                            </button>

                            <button
                              onClick={() => handleReprocess(doc.id)}
                              disabled={reprocessingId === doc.id || doc.status === 'processing'}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800 disabled:opacity-40 transition"
                              title={doc.status === 'failed' || doc.status === 'cancelled' ? 'Retry Processing' : 'Re-index Document'}
                            >
                              <RefreshCw className={`w-4 h-4 ${reprocessingId === doc.id ? 'animate-spin text-emerald-400' : ''}`} />
                            </button>

                            <button
                              onClick={() => handleDelete(doc.id, doc.file_name)}
                              disabled={deletingId === doc.id}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 disabled:opacity-40 transition"
                              title="Delete Document"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      <DocumentUploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onUploaded={fetchDocuments}
      />

      <DocumentPreviewModal
        documentId={previewDocId}
        onClose={() => setPreviewDocId(null)}
      />
    </div>
  );
};
