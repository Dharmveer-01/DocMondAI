import React, { useState, useEffect } from 'react';
import {
  ShieldCheck,
  ChevronDown,
  Plus,
  Cpu,
  Activity,
  Sun,
  Moon,
  LogOut,
  Check,
  Folder,
  Users,
  Menu,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { useTheme } from '../../contexts/ThemeContext';
import { systemAPI } from '../../services/api';
import { SystemStatus } from '../../types';
import { CreateWorkspaceModal } from '../workspaces/CreateWorkspaceModal';
import { WorkspaceMembersModal } from '../workspaces/WorkspaceMembersModal';
import { SystemStatusModal } from '../common/SystemStatusModal';
import { EvaluationDashboardModal } from '../evaluation/EvaluationDashboardModal';

interface NavbarProps {
  onToggleMobileNav?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({ onToggleMobileNav }) => {
  const { user, activeWorkspace, setActiveWorkspace, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [isWorkspaceDropdownOpen, setIsWorkspaceDropdownOpen] = useState(false);
  const [isProfileDropdownOpen, setIsProfileDropdownOpen] = useState(false);
  const [isCreateWsOpen, setIsCreateWsOpen] = useState(false);
  const [isMembersModalOpen, setIsMembersModalOpen] = useState(false);
  const [isDiagnosticsOpen, setIsDiagnosticsOpen] = useState(false);
  const [isEvaluationOpen, setIsEvaluationOpen] = useState(false);

  useEffect(() => {
    systemAPI.getStatus().then(setSystemStatus).catch(() => setSystemStatus(null));
  }, [activeWorkspace?.id]);

  const ollamaReachable = systemStatus?.offline_ai?.is_reachable ?? false;
  const modelInstalled = systemStatus?.offline_ai?.target_model_installed ?? false;
  const modelName = systemStatus?.offline_ai?.model || 'qwen2.5:3b';

  return (
    <>
      <header className="h-16 border-b border-slate-800 bg-slate-900/80 backdrop-blur-md sticky top-0 z-40 transition-colors">
        <div className="h-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center justify-between">
          {/* Left: Mobile Menu, Brand & Workspace Switcher */}
          <div className="flex items-center gap-3 sm:gap-6">
            {onToggleMobileNav && (
              <button
                onClick={onToggleMobileNav}
                className="p-2 rounded-xl bg-slate-800/80 border border-slate-700/60 text-slate-300 hover:text-white md:hidden"
                title="Open navigation"
              >
                <Menu className="w-4 h-4" />
              </button>
            )}

            <div className="flex items-center gap-2.5 cursor-pointer">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-emerald-500 to-teal-400 flex items-center justify-center shadow-lg shadow-emerald-500/20">
                <ShieldCheck className="w-5 h-5 text-slate-950" />
              </div>
              <div className="hidden sm:block">
                <span className="font-bold text-base tracking-tight bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
                  DocMind AI
                </span>
                <span className="block text-[10px] font-medium text-emerald-400 -mt-1 font-mono">
                  Offline-First RAG
                </span>
              </div>
            </div>

            {user && (
              <div className="relative">
                <button
                  onClick={() => setIsWorkspaceDropdownOpen(!isWorkspaceDropdownOpen)}
                  className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-xs font-semibold text-slate-200 transition"
                >
                  <Folder className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="max-w-[110px] sm:max-w-[180px] truncate">
                    {activeWorkspace ? activeWorkspace.name : 'Select Workspace'}
                  </span>
                  <ChevronDown className="w-3.5 h-3.5 text-slate-400 ml-0.5" />
                </button>

                {isWorkspaceDropdownOpen && (
                  <div className="absolute left-0 mt-2 w-64 bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-2 z-50 animate-in fade-in duration-150">
                    <div className="px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-400 border-b border-slate-800">
                      Your Workspaces
                    </div>
                    <div className="max-h-56 overflow-y-auto py-1">
                      {user.workspaces && user.workspaces.map((ws) => (
                        <button
                          key={ws.id}
                          onClick={() => {
                            setActiveWorkspace(ws);
                            setIsWorkspaceDropdownOpen(false);
                          }}
                          className={`w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs font-medium transition text-left ${
                            activeWorkspace?.id === ws.id
                              ? 'bg-emerald-500/10 text-emerald-400 font-semibold'
                              : 'text-slate-300 hover:bg-slate-800'
                          }`}
                        >
                          <span className="truncate">{ws.name}</span>
                          {activeWorkspace?.id === ws.id && <Check className="w-3.5 h-3.5 text-emerald-400 shrink-0" />}
                        </button>
                      ))}
                    </div>

                    <div className="pt-1 border-t border-slate-800 space-y-1">
                      {activeWorkspace && (
                        <button
                          onClick={() => {
                            setIsWorkspaceDropdownOpen(false);
                            setIsMembersModalOpen(true);
                          }}
                          className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white hover:bg-slate-800 transition"
                        >
                          <Users className="w-3.5 h-3.5 text-indigo-400" />
                          <span>Members & Settings</span>
                        </button>
                      )}
                      <button
                        onClick={() => {
                          setIsWorkspaceDropdownOpen(false);
                          setIsCreateWsOpen(true);
                        }}
                        className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold text-emerald-400 hover:bg-emerald-500/10 transition"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        <span>Create Workspace</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {activeWorkspace && (
              <button
                onClick={() => setIsMembersModalOpen(true)}
                className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-xs font-medium text-slate-300 hover:text-white transition"
                title="Workspace Members & Roles"
              >
                <Users className="w-3.5 h-3.5 text-indigo-400" />
                <span className="capitalize">{activeWorkspace.role || 'Member'}</span>
              </button>
            )}
          </div>

          {/* Right: Truthful AI Mode Pill, System Diagnostics, Theme Toggle, Profile */}
          <div className="flex items-center gap-2.5 sm:gap-3">
            <button
              onClick={() => setIsDiagnosticsOpen(true)}
              className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-800/60 hover:bg-slate-800 border border-slate-700/60 text-xs transition"
              title={systemStatus?.offline_ai?.error || 'Local Ollama runtime status'}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  ollamaReachable && modelInstalled
                    ? 'bg-emerald-400 animate-pulse'
                    : ollamaReachable
                    ? 'bg-amber-400'
                    : 'bg-rose-400'
                }`}
              />
              <Cpu className="w-3.5 h-3.5 text-indigo-400" />
              <span className="text-slate-300 font-mono text-[11px]">
                {ollamaReachable
                  ? modelInstalled
                    ? `${modelName} (Ready)`
                    : `${modelName} (Missing)`
                  : 'Ollama Offline'}
              </span>
            </button>

            <button
              onClick={() => setIsEvaluationOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-xs font-medium text-indigo-300 hover:text-white transition"
              title="RAG Evaluation & Memory Envelope"
            >
              <Activity className="w-3.5 h-3.5 text-indigo-400" />
              <span className="hidden sm:inline">RAG Health</span>
            </button>

            <button
              onClick={() => setIsDiagnosticsOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-xs font-medium text-slate-300 hover:text-white transition"
              title="System Diagnostics"
            >
              <Activity className="w-3.5 h-3.5 text-emerald-400" />
              <span className="hidden sm:inline">Status</span>
            </button>

            <button
              onClick={toggleTheme}
              className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-slate-400 hover:text-slate-200 transition"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-indigo-400" />}
            </button>

            {user ? (
              <div className="relative">
                <button
                  onClick={() => setIsProfileDropdownOpen(!isProfileDropdownOpen)}
                  className="w-9 h-9 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 flex items-center justify-center text-xs font-bold text-emerald-400 transition"
                >
                  {user.full_name ? user.full_name.charAt(0).toUpperCase() : 'U'}
                </button>

                {isProfileDropdownOpen && (
                  <div className="absolute right-0 mt-2 w-56 bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-2 z-50 animate-in fade-in duration-150">
                    <div className="px-3 py-2 border-b border-slate-800">
                      <p className="text-xs font-bold text-white truncate">{user.full_name}</p>
                      <p className="text-[11px] text-slate-400 truncate font-mono">{user.email}</p>
                    </div>

                    <div className="py-1">
                      <div className="px-3 py-1.5 text-[11px] text-slate-400 flex items-center justify-between">
                        <span>Role</span>
                        <span className="font-semibold text-emerald-400 capitalize">{activeWorkspace?.role || 'Member'}</span>
                      </div>
                    </div>

                    <div className="pt-1 border-t border-slate-800">
                      <button
                        onClick={() => {
                          setIsProfileDropdownOpen(false);
                          logout();
                        }}
                        className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold text-rose-400 hover:bg-rose-500/10 transition"
                      >
                        <LogOut className="w-3.5 h-3.5" />
                        <span>Sign Out</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <CreateWorkspaceModal isOpen={isCreateWsOpen} onClose={() => setIsCreateWsOpen(false)} />
      {activeWorkspace && (
        <WorkspaceMembersModal
          isOpen={isMembersModalOpen}
          onClose={() => setIsMembersModalOpen(false)}
          workspaceId={activeWorkspace.id}
        />
      )}
      <SystemStatusModal isOpen={isDiagnosticsOpen} onClose={() => setIsDiagnosticsOpen(false)} />
      <EvaluationDashboardModal isOpen={isEvaluationOpen} onClose={() => setIsEvaluationOpen(false)} />
    </>
  );
};
