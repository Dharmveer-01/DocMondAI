import React, { useState, useEffect } from 'react';
import { Folders, Plus, Check, ShieldCheck, Calendar, FileText } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { workspaceAPI } from '../services/api';
import { Workspace } from '../types';
import { CreateWorkspaceModal } from '../components/workspaces/CreateWorkspaceModal';

export const WorkspacesPage: React.FC = () => {
  const { activeWorkspace, setActiveWorkspace } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [loading, setLoading] = useState(true);
  const [isCreateOpen, setIsCreateOpen] = useState(false);

  const fetchWorkspaces = async () => {
    setLoading(true);
    try {
      const data = await workspaceAPI.list();
      setWorkspaces(data);
    } catch (err) {
      console.error('Failed to load workspaces:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWorkspaces();
  }, []);

  return (
    <div className="space-y-6 animate-in fade-in duration-200">
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">Workspaces</h1>
          <p className="text-xs text-slate-400 mt-1">
            Isolate and organize your document collections and conversation history
          </p>
        </div>
        <button
          onClick={() => setIsCreateOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow-lg shadow-emerald-500/20"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Workspace</span>
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {workspaces.map((ws) => {
          const isActive = activeWorkspace?.id === ws.id;
          return (
            <div
              key={ws.id}
              className={`p-6 rounded-2xl border transition space-y-4 flex flex-col justify-between ${
                isActive
                  ? 'bg-slate-900 border-emerald-500/40 shadow-xl shadow-emerald-500/5'
                  : 'bg-slate-900/50 border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-emerald-400 border border-slate-700">
                    Role: {ws.role.toUpperCase()}
                  </span>
                  {isActive && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-400">
                      <Check className="w-3.5 h-3.5" />
                      Active
                    </span>
                  )}
                </div>
                <h3 className="text-base font-bold text-white truncate">{ws.name}</h3>
                <p className="text-xs text-slate-400 line-clamp-2 leading-relaxed">
                  {ws.description || 'No description provided.'}
                </p>
              </div>

              <div className="pt-4 border-t border-slate-800/80 flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-xs text-slate-500">
                  <FileText className="w-3.5 h-3.5" />
                  <span>{ws.document_count} docs</span>
                </div>
                {!isActive ? (
                  <button
                    onClick={() => setActiveWorkspace({ id: ws.id, name: ws.name, role: ws.role })}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-300 transition"
                  >
                    Select Workspace
                  </button>
                ) : (
                  <span className="text-xs text-emerald-400 font-semibold">Currently Selected</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <CreateWorkspaceModal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onCreated={fetchWorkspaces}
      />
    </div>
  );
};
