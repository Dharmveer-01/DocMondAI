import React, { useState, useEffect } from 'react';
import {
  FileText,
  Folders,
  MessageSquare,
  Cpu,
  Upload,
  Plus,
  HardDrive,
  Clock,
  Activity,
  ChevronRight,
  ShieldCheck,
  CheckCircle2,
  FileCheck,
  FolderOpen,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { usePreferences } from '../contexts/PreferencesContext';
import { systemAPI, workspaceAPI, documentAPI, chatAPI } from '../services/api';
import { SystemStatus, Workspace, DocumentItem, ConversationItem } from '../types';
import { CreateWorkspaceModal } from '../components/workspaces/CreateWorkspaceModal';
import { SystemStatusModal } from '../components/common/SystemStatusModal';

interface DashboardPageProps {
  onNavigateTab: (tab: string) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigateTab }) => {
  const { user, activeWorkspace } = useAuth();
  const { preferences } = usePreferences();
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [recentDocs, setRecentDocs] = useState<DocumentItem[]>([]);
  const [recentConvs, setRecentConvs] = useState<ConversationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [isCreateWsOpen, setIsCreateWsOpen] = useState(false);
  const [isDiagnosticsOpen, setIsDiagnosticsOpen] = useState(false);

  const loadDashboardData = async () => {
    setLoading(true);
    try {
      const [statusData, wsData, docData, convData] = await Promise.all([
        systemAPI.getStatus().catch(() => null),
        workspaceAPI.list().catch(() => []),
        activeWorkspace ? documentAPI.list(activeWorkspace.id).catch(() => []) : Promise.resolve([]),
        activeWorkspace ? chatAPI.listConversations(activeWorkspace.id).catch(() => []) : Promise.resolve([]),
      ]);
      setSystemStatus(statusData);
      setWorkspaces(wsData);
      setRecentDocs(docData);
      setRecentConvs(convData);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboardData();
  }, [activeWorkspace?.id]);

  // Truthful aggregate stats
  const totalWorkspaces = workspaces.length;
  const activeWsRecord = activeWorkspace
    ? workspaces.find((w) => w.id === activeWorkspace.id)
    : undefined;
  const currentWorkspaceDocs = activeWsRecord ? activeWsRecord.document_count : recentDocs.length;

  const ollamaOnline = systemStatus?.offline_ai?.is_reachable ?? false;
  const modelInstalled = systemStatus?.offline_ai?.target_model_installed ?? false;
  const activeModelName = systemStatus?.offline_ai?.model || preferences.ollamaModel;
  const qdrantHealthy = systemStatus?.vector_database?.is_healthy ?? false;
  const totalVectors = systemStatus?.vector_database?.total_vectors ?? 0;
  const embLoaded = systemStatus?.embeddings?.is_loaded ?? false;
  const dbHealthy = systemStatus?.database?.is_healthy ?? false;

  return (
    <div className="space-y-8 animate-in fade-in duration-200">
      {/* Welcome Banner */}
      <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-r from-slate-900 via-slate-900 to-slate-950 border border-slate-800 shadow-xl relative overflow-hidden">
        <div className="absolute right-0 top-0 w-96 h-96 bg-emerald-500/5 rounded-full blur-3xl -mr-20 -mt-20 pointer-events-none"></div>
        <div className="relative z-10 max-w-2xl space-y-3">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-semibold">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Private Knowledge Vault Active</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Welcome back, {user?.full_name?.split(' ')[0] || 'User'}
          </h1>
          <p className="text-sm text-slate-400 leading-relaxed">
            Your offline-first document assistant is active in{' '}
            <span className="text-emerald-400 font-semibold">{activeWorkspace?.name || 'Personal Workspace'}</span>.
            Responses default to natural <span className="text-indigo-400 font-semibold capitalize">{preferences.language}</span> with verifiable page citations.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              onClick={() => onNavigateTab('documents')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>Upload Documents</span>
            </button>
            <button
              onClick={() => onNavigateTab('chat')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition"
            >
              <MessageSquare className="w-3.5 h-3.5 text-emerald-400" />
              <span>Open AI Chat</span>
            </button>
          </div>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div className="space-y-1">
            <span className="text-xs font-semibold text-slate-400">Vault Documents</span>
            <div className="text-2xl font-bold text-white">{loading ? '—' : currentWorkspaceDocs}</div>
            <span className="text-[11px] text-slate-500 font-medium">In active workspace</span>
          </div>
          <div className="w-12 h-12 rounded-xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center text-teal-400">
            <FileText className="w-6 h-6" />
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div className="space-y-1">
            <span className="text-xs font-semibold text-slate-400">Total Workspaces</span>
            <div className="text-2xl font-bold text-white">{loading ? '—' : totalWorkspaces}</div>
            <span className="text-[11px] text-slate-500 font-medium capitalize">
              Role: {activeWorkspace?.role || 'Member'}
            </span>
          </div>
          <div className="w-12 h-12 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
            <Folders className="w-6 h-6" />
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div className="space-y-1">
            <span className="text-xs font-semibold text-slate-400">Ollama LLM</span>
            <div className={`text-lg font-bold ${ollamaOnline && modelInstalled ? 'text-emerald-400' : ollamaOnline ? 'text-amber-400' : 'text-rose-400'}`}>
              {ollamaOnline ? (modelInstalled ? 'Online & Ready' : 'Model Missing') : 'Offline'}
            </div>
            <span className="text-[11px] text-slate-500 font-mono truncate block max-w-[140px]">
              {activeModelName}
            </span>
          </div>
          <div className="w-12 h-12 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
            <Cpu className="w-6 h-6" />
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
          <div className="space-y-1">
            <span className="text-xs font-semibold text-slate-400">Vector Storage</span>
            <div className="text-lg font-bold text-white">
              {qdrantHealthy ? `${totalVectors} Vectors` : 'Unavailable'}
            </div>
            <span className="text-[11px] text-slate-500 font-mono">
              Qdrant ({systemStatus?.vector_database?.mode || 'embedded'})
            </span>
          </div>
          <div className="w-12 h-12 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400">
            <HardDrive className="w-6 h-6" />
          </div>
        </div>
      </div>

      {/* Main Grid: Recent Documents, Recent Conversations & System Diagnostics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          {/* Real Recent Documents */}
          <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-white text-base flex items-center gap-2">
                <FileCheck className="w-4 h-4 text-emerald-400" />
                <span>Recent Documents</span>
              </h3>
              <button
                onClick={() => onNavigateTab('documents')}
                className="text-xs font-semibold text-emerald-400 hover:text-emerald-300 transition flex items-center gap-1"
              >
                <span>View all</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {recentDocs.length === 0 ? (
              <div className="py-10 border-2 border-dashed border-slate-800 rounded-2xl text-center space-y-3">
                <div className="w-12 h-12 rounded-2xl bg-slate-800/60 flex items-center justify-center mx-auto text-slate-400">
                  <Upload className="w-6 h-6" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-white">No documents uploaded yet</p>
                  <p className="text-xs text-slate-400 max-w-sm mx-auto">
                    Upload PDF, DOCX, or TXT files to extract text, index vectors, and chat offline.
                  </p>
                </div>
                <button
                  onClick={() => onNavigateTab('documents')}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700 transition"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add First Document</span>
                </button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {recentDocs.slice(0, 5).map((doc) => (
                  <div
                    key={doc.id}
                    onClick={() => onNavigateTab('documents')}
                    className="p-3.5 rounded-xl bg-slate-950/60 hover:bg-slate-800/60 border border-slate-800 cursor-pointer transition flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="p-2 rounded-lg bg-slate-800 text-emerald-400 shrink-0">
                        <FileText className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-xs font-semibold text-white truncate">{doc.title || doc.file_name}</p>
                        <p className="text-[11px] text-slate-400 font-mono truncate">
                          {doc.page_count} pages • {doc.chunk_count} chunks • {doc.file_type.toUpperCase()}
                        </p>
                      </div>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-medium shrink-0 border ${
                        doc.status === 'completed'
                          ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                          : doc.status === 'failed'
                          ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                          : 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                      }`}
                    >
                      {doc.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Real Recent Conversations */}
          <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-white text-base flex items-center gap-2">
                <Clock className="w-4 h-4 text-indigo-400" />
                <span>Recent Conversations</span>
              </h3>
              <button
                onClick={() => onNavigateTab('chat')}
                className="text-xs font-semibold text-emerald-400 hover:text-emerald-300 transition flex items-center gap-1"
              >
                <span>New Query</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {recentConvs.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                Your conversations and grounded citations will appear here after starting your first chat.
              </div>
            ) : (
              <div className="space-y-2.5">
                {recentConvs.slice(0, 5).map((conv) => (
                  <div
                    key={conv.id}
                    onClick={() => onNavigateTab('chat')}
                    className="p-3 rounded-xl bg-slate-950/60 hover:bg-slate-800/60 border border-slate-800 cursor-pointer transition flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <MessageSquare className="w-4 h-4 text-indigo-400 shrink-0" />
                      <span className="text-xs font-medium text-slate-200 truncate">{conv.title}</span>
                    </div>
                    <span className="text-[11px] font-mono text-slate-400 shrink-0">
                      {conv.message_count ?? 0} msgs
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Truthful System & Hardware Health */}
        <div className="space-y-6">
          <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-white text-base flex items-center gap-2">
                <Activity className="w-4 h-4 text-emerald-400" />
                <span>System Status</span>
              </h3>
              <button
                onClick={() => setIsDiagnosticsOpen(true)}
                className="text-xs font-semibold text-slate-400 hover:text-white transition"
              >
                Inspect
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950/60 border border-slate-800">
                <span className="text-slate-400">Backend & Database</span>
                <span className={`font-medium flex items-center gap-1.5 ${dbHealthy ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {dbHealthy ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
                  {dbHealthy ? `${systemStatus?.database?.url_type?.toUpperCase()} Connected` : 'DB Error'}
                </span>
              </div>

              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950/60 border border-slate-800">
                <span className="text-slate-400">Ollama LLM</span>
                <span
                  className={`font-medium flex items-center gap-1.5 ${
                    ollamaOnline && modelInstalled
                      ? 'text-emerald-400'
                      : ollamaOnline
                      ? 'text-amber-400'
                      : 'text-rose-400'
                  }`}
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      ollamaOnline && modelInstalled ? 'bg-emerald-400' : ollamaOnline ? 'bg-amber-400' : 'bg-rose-400'
                    }`}
                  />
                  {ollamaOnline ? (modelInstalled ? 'Active & Ready' : 'Model Missing') : 'Offline'}
                </span>
              </div>

              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950/60 border border-slate-800">
                <span className="text-slate-400">Embeddings</span>
                <span className="font-mono text-slate-200 text-[11px]">
                  {embLoaded ? 'e5-small (Loaded)' : 'e5-small (Standby)'}
                </span>
              </div>

              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-950/60 border border-slate-800">
                <span className="text-slate-400">Vector DB</span>
                <span className={`font-mono text-[11px] ${qdrantHealthy ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {qdrantHealthy ? `Qdrant (${totalVectors} pts)` : 'Qdrant Error'}
                </span>
              </div>
            </div>

            <button
              onClick={() => setIsDiagnosticsOpen(true)}
              className="w-full py-2.5 px-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition text-center"
            >
              Open Full Diagnostics
            </button>
          </div>

          <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-white text-base flex items-center gap-2">
                <FolderOpen className="w-4 h-4 text-emerald-400" />
                <span>Workspaces</span>
              </h3>
              <button
                onClick={() => setIsCreateWsOpen(true)}
                className="text-xs font-semibold text-emerald-400 hover:text-emerald-300 transition"
              >
                + New
              </button>
            </div>

            <div className="space-y-2">
              {workspaces.map((ws) => (
                <div
                  key={ws.id}
                  className={`p-3 rounded-xl border text-xs flex items-center justify-between transition ${
                    activeWorkspace?.id === ws.id
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                      : 'bg-slate-950/50 border-slate-800 text-slate-300'
                  }`}
                >
                  <span className="font-semibold truncate">{ws.name}</span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">
                    {ws.document_count} docs
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      <CreateWorkspaceModal
        isOpen={isCreateWsOpen}
        onClose={() => setIsCreateWsOpen(false)}
        onCreated={loadDashboardData}
      />
      <SystemStatusModal
        isOpen={isDiagnosticsOpen}
        onClose={() => setIsDiagnosticsOpen(false)}
      />
    </div>
  );
};
