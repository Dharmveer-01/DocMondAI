import React, { useState, useRef, useEffect } from 'react';
import { X, UploadCloud, CheckCircle2, AlertCircle, Loader2, FileText, RotateCcw, Ban } from 'lucide-react';
import { documentAPI } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { UploadLimits } from '../../types';

interface DocumentUploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onUploaded: () => void;
}

type UiStage =
  | 'queued'
  | 'uploading'
  | 'validating'
  | 'extracting'
  | 'chunking'
  | 'embedding'
  | 'saving'
  | 'ready'
  | 'failed'
  | 'cancelled';

interface UploadQueueItem {
  id: string;
  file: File;
  docId?: string;
  stage: UiStage;
  pageCount?: number;
  processedPages?: number;
  chunkCount?: number;
  message?: string;
}

const DEFAULT_LIMITS: UploadLimits = {
  max_file_size_mb: 50,
  max_pdf_pages: 500,
  max_files_per_selection: 5,
  max_concurrent_indexing_jobs: 1,
  max_extracted_text_chars: 5000000,
  max_chunks_per_document: 5000,
  max_total_storage_mb: 2048,
  allowed_extensions: ['pdf', 'docx', 'txt'],
  extended_limits_enabled: false,
};

const STAGE_LABELS: Record<UiStage, string> = {
  queued: 'Queued',
  uploading: 'Uploading',
  validating: 'Validating',
  extracting: 'Extracting text',
  chunking: 'Creating chunks',
  embedding: 'Generating embeddings',
  saving: 'Saving vectors',
  ready: 'Ready',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

function mapBackendStage(status: string, processingStage?: string): UiStage {
  if (status === 'completed') return 'ready';
  if (status === 'failed') return 'failed';
  if (status === 'cancelled') return 'cancelled';
  const s = (processingStage || status || '').toLowerCase();
  if (s === 'uploading') return 'uploading';
  if (s === 'validating' || s === 'pending') return 'validating';
  if (s === 'extracting' || s === 'reading') return 'extracting';
  if (s === 'chunking') return 'chunking';
  if (s === 'embedding' || s === 'indexing') return 'embedding';
  if (s === 'saving') return 'saving';
  return 'extracting';
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const DocumentUploadModal: React.FC<DocumentUploadModalProps> = ({
  isOpen,
  onClose,
  onUploaded,
}) => {
  const { activeWorkspace } = useAuth();
  const [dragActive, setDragActive] = useState(false);
  const [queue, setQueue] = useState<UploadQueueItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [limits, setLimits] = useState<UploadLimits>(DEFAULT_LIMITS);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortBatchRef = useRef<boolean>(false);

  useEffect(() => {
    if (!isOpen) return;
    let mounted = true;
    documentAPI
      .getLimits()
      .then((data) => {
        if (mounted && data) setLimits(data);
      })
      .catch(() => {
        // Fallback to default balanced settings if offline/loading
      });
    return () => {
      mounted = false;
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const validateAndAddFiles = (fileList: FileList) => {
    setError(null);
    const maxBytes = limits.max_file_size_mb * 1024 * 1024;
    const allowedExts = limits.allowed_extensions.map((e) => e.toLowerCase());
    const incoming = Array.from(fileList);
    const errors: string[] = [];

    if (incoming.length > limits.max_files_per_selection) {
      errors.push(
        `Maximum ${limits.max_files_per_selection} files can be selected at once (you selected ${incoming.length}).`
      );
    }

    const accepted: UploadQueueItem[] = [];
    const remainingSlots = Math.max(0, limits.max_files_per_selection - queue.length);
    if (incoming.length > remainingSlots && queue.length > 0) {
      errors.push(`Queue accepts up to ${limits.max_files_per_selection} files per batch.`);
    }

    incoming.slice(0, limits.max_files_per_selection).forEach((file) => {
      if (accepted.length >= remainingSlots && queue.length > 0) return;
      const ext = file.name.split('.').pop()?.toLowerCase() || '';
      if (!ext || !allowedExts.includes(ext)) {
        errors.push(`${file.name}: unsupported format '.${ext || 'unknown'}'.`);
        return;
      }
      if (file.size === 0) {
        errors.push(`${file.name}: file is empty.`);
        return;
      }
      if (file.size > maxBytes) {
        errors.push(
          `${file.name}: ${formatSize(file.size)} exceeds the ${limits.max_file_size_mb} MB limit.`
        );
        return;
      }
      accepted.push({
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        stage: 'queued',
      });
    });

    if (errors.length > 0) {
      setError(errors.join(' '));
    }
    if (accepted.length > 0) {
      setQueue((prev) => [...prev, ...accepted]);
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      validateAndAddFiles(e.dataTransfer.files);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndAddFiles(e.target.files);
      e.target.value = '';
    }
  };

  const pollDocumentUntilSettled = async (itemId: string, docId: string): Promise<'ready' | 'failed' | 'cancelled'> => {
    while (true) {
      if (abortBatchRef.current) {
        try {
          await documentAPI.cancel(docId);
        } catch {
          // best effort
        }
        return 'cancelled';
      }

      await new Promise((resolve) => setTimeout(resolve, 900));
      try {
        const st = await documentAPI.getStatus(docId);
        const mapped = mapBackendStage(st.status, st.processing_stage);
        setQueue((prev) =>
          prev.map((q) => {
            if (q.id !== itemId) return q;
            const pageProgress =
              st.page_count > 0 && st.processed_pages > 0 && st.status === 'processing'
                ? `${st.processed_pages}/${st.page_count} pgs`
                : st.page_count > 0
                ? `${st.page_count} pgs`
                : '';
            const chunkInfo = st.chunk_count > 0 ? `${st.chunk_count} chunks` : '';
            const details = [STAGE_LABELS[mapped], pageProgress, chunkInfo].filter(Boolean).join(' • ');
            return {
              ...q,
              stage: mapped,
              pageCount: st.page_count,
              processedPages: st.processed_pages,
              chunkCount: st.chunk_count,
              message: st.error_message || details,
            };
          })
        );

        if (st.status === 'completed') return 'ready';
        if (st.status === 'failed') return 'failed';
        if (st.status === 'cancelled') return 'cancelled';
      } catch {
        // transient polling hiccup; continue until backend responds or cancelled
      }
    }
  };

  const processSingleItem = async (item: UploadQueueItem): Promise<boolean> => {
    if (!activeWorkspace) return false;
    setQueue((prev) =>
      prev.map((q) =>
        q.id === item.id
          ? { ...q, stage: 'uploading', message: `${STAGE_LABELS.uploading} (${formatSize(item.file.size)})...` }
          : q
      )
    );

    try {
      const doc = await documentAPI.upload(item.file, activeWorkspace.id, false, true);
      setQueue((prev) =>
        prev.map((q) =>
          q.id === item.id
            ? {
                ...q,
                docId: doc.id,
                stage: mapBackendStage(doc.status, doc.processing_stage),
                pageCount: doc.page_count,
                message: doc.page_count > 0 ? `${STAGE_LABELS.validating} • ${doc.page_count} pgs` : STAGE_LABELS.validating,
              }
            : q
        )
      );

      if (doc.status === 'completed') {
        setQueue((prev) =>
          prev.map((q) =>
            q.id === item.id
              ? { ...q, stage: 'ready', message: `${doc.page_count} pgs • ${doc.chunk_count} chunks` }
              : q
          )
        );
        return true;
      }

      const terminal = await pollDocumentUntilSettled(item.id, doc.id);
      return terminal === 'ready';
    } catch (err: any) {
      const detail = err.response?.data?.detail || 'Failed to upload or validate document.';
      setQueue((prev) =>
        prev.map((q) => (q.id === item.id ? { ...q, stage: 'failed', message: detail } : q))
      );
      return false;
    }
  };

  const handleUploadAll = async () => {
    if (queue.length === 0 || !activeWorkspace) return;

    abortBatchRef.current = false;
    setUploading(true);
    setError(null);
    let anySuccess = false;

    // Sequential upload & background indexing queue (respects MAX_CONCURRENT_INDEXING_JOBS=1)
    const pendingItems = queue.filter((q) => q.stage === 'queued' || q.stage === 'failed' || q.stage === 'cancelled');
    for (const item of pendingItems) {
      if (abortBatchRef.current) break;
      const ok = await processSingleItem(item);
      if (ok) anySuccess = true;
    }

    setUploading(false);
    if (anySuccess) {
      onUploaded();
    } else {
      onUploaded();
    }
  };

  const handleCancelItem = async (item: UploadQueueItem) => {
    if (item.docId) {
      try {
        await documentAPI.cancel(item.docId);
        setQueue((prev) =>
          prev.map((q) =>
            q.id === item.id ? { ...q, stage: 'cancelled', message: 'Indexing cancelled by user.' } : q
          )
        );
      } catch {
        // ignore
      }
    } else {
      setQueue((prev) => prev.filter((q) => q.id !== item.id));
    }
  };

  const handleRetryItem = async (item: UploadQueueItem) => {
    if (uploading || !activeWorkspace) return;
    abortBatchRef.current = false;
    setUploading(true);
    if (item.docId) {
      try {
        const doc = await documentAPI.reprocess(item.docId, true);
        setQueue((prev) =>
          prev.map((q) =>
            q.id === item.id
              ? { ...q, stage: 'validating', message: `${STAGE_LABELS.validating}...` }
              : q
          )
        );
        await pollDocumentUntilSettled(item.id, doc.id);
        onUploaded();
      } catch (err: any) {
        const detail = err.response?.data?.detail || 'Retry failed.';
        setQueue((prev) =>
          prev.map((q) => (q.id === item.id ? { ...q, stage: 'failed', message: detail } : q))
        );
      }
    } else {
      await processSingleItem(item);
      onUploaded();
    }
    setUploading(false);
  };

  const handleClose = () => {
    if (uploading) return;
    setQueue([]);
    setError(null);
    onClose();
  };

  const actionableCount = queue.filter(
    (q) => q.stage === 'queued' || q.stage === 'failed' || q.stage === 'cancelled'
  ).length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl text-slate-100">
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <UploadCloud className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-white">Upload Documents</h3>
              <p className="text-xs text-slate-400">
                To: <span className="text-emerald-400 font-semibold">{activeWorkspace?.name}</span>
              </p>
            </div>
          </div>
          <button
            onClick={handleClose}
            disabled={uploading}
            className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {error && (
          <div className="mt-4 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2.5">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div
          onDragEnter={handleDrag}
          onDragLeave={handleDrag}
          onDragOver={handleDrag}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`mt-5 p-6 border-2 border-dashed rounded-2xl text-center cursor-pointer transition ${
            dragActive
              ? 'border-emerald-500 bg-emerald-500/5'
              : 'border-slate-800 hover:border-slate-700 bg-slate-950/40'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={limits.allowed_extensions.map((e) => `.${e}`).join(',')}
            onChange={handleFileChange}
            className="hidden"
          />

          <div className="w-11 h-11 rounded-2xl bg-slate-800/80 flex items-center justify-center mx-auto text-emerald-400 mb-2.5">
            <UploadCloud className="w-5 h-5" />
          </div>

          <p className="text-sm font-bold text-white">
            Click to select or drag & drop files
          </p>
          <p className="text-xs text-slate-400 mt-1">
            PDF, DOCX, or TXT • Max {limits.max_file_size_mb} MB • Up to {limits.max_pdf_pages} PDF pages • Max {limits.max_files_per_selection} files/batch
          </p>
        </div>

        {/* Sequential Upload Queue with Real Stages */}
        {queue.length > 0 && (
          <div className="mt-4 max-h-52 overflow-y-auto space-y-2">
            {queue.map((item) => {
              const isActive =
                item.stage === 'uploading' ||
                item.stage === 'validating' ||
                item.stage === 'extracting' ||
                item.stage === 'chunking' ||
                item.stage === 'embedding' ||
                item.stage === 'saving';

              return (
                <div
                  key={item.id}
                  className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="w-4 h-4 text-emerald-400 shrink-0" />
                    <div className="min-w-0">
                      <p className="font-medium text-white truncate">{item.file.name}</p>
                      <p className="text-[10px] text-slate-400 truncate">
                        {formatSize(item.file.size)} • {item.message || STAGE_LABELS[item.stage]}
                      </p>
                    </div>
                  </div>
                  <div className="shrink-0 flex items-center gap-1.5">
                    {isActive && (
                      <>
                        <span className="text-[10px] font-medium text-amber-400 hidden sm:inline">
                          {STAGE_LABELS[item.stage]}
                        </span>
                        <Loader2 className="w-4 h-4 animate-spin text-amber-400" />
                        {item.docId && (
                          <button
                            type="button"
                            onClick={() => handleCancelItem(item)}
                            className="text-slate-400 hover:text-rose-400 p-1"
                            title="Cancel indexing"
                          >
                            <Ban className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </>
                    )}
                    {item.stage === 'ready' && (
                      <span title="Ready">
                        <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                      </span>
                    )}
                    {(item.stage === 'failed' || item.stage === 'cancelled') && (
                      <>
                        <span title={STAGE_LABELS[item.stage]}>
                          <AlertCircle className="w-4 h-4 text-rose-400" />
                        </span>
                        <button
                          type="button"
                          onClick={() => handleRetryItem(item)}
                          disabled={uploading}
                          className="text-slate-400 hover:text-emerald-400 p-1 disabled:opacity-40"
                          title="Retry indexing"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                        </button>
                      </>
                    )}
                    {item.stage === 'queued' && (
                      <button
                        type="button"
                        onClick={() => handleCancelItem(item)}
                        disabled={uploading}
                        className="text-slate-500 hover:text-rose-400 p-1 disabled:opacity-40"
                        title="Remove from queue"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <div className="mt-6 flex items-center justify-end gap-3">
          {uploading && (
            <button
              type="button"
              onClick={() => {
                abortBatchRef.current = true;
              }}
              className="px-4 py-2 text-xs font-semibold text-rose-400 hover:bg-rose-500/10 border border-rose-500/20 rounded-xl transition"
            >
              Cancel Queue
            </button>
          )}
          <button
            type="button"
            onClick={handleClose}
            disabled={uploading}
            className="px-4 py-2 text-xs font-semibold text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-xl transition disabled:opacity-40"
          >
            Close
          </button>
          <button
            type="button"
            onClick={handleUploadAll}
            disabled={queue.length === 0 || uploading || actionableCount === 0}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 text-xs font-bold rounded-xl shadow-lg shadow-emerald-500/20 transition"
          >
            {uploading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>{uploading ? 'Indexing Sequentially...' : `Upload & Index (${actionableCount})`}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
