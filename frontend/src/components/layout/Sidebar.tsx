import React from 'react';
import {
  LayoutDashboard,
  FileText,
  MessageSquare,
  Folders,
  Sliders,
  Cpu,
  X,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { usePreferences } from '../../contexts/PreferencesContext';

interface SidebarProps {
  currentTab: string;
  onTabChange: (tab: string) => void;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentTab,
  onTabChange,
  mobileOpen = false,
  onCloseMobile,
}) => {
  const { activeWorkspace } = useAuth();
  const { preferences } = usePreferences();

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'documents', label: 'Documents', icon: FileText },
    { id: 'chat', label: 'AI Chat RAG', icon: MessageSquare },
    { id: 'workspaces', label: 'Workspaces', icon: Folders },
    { id: 'settings', label: 'AI Settings', icon: Sliders },
  ];

  const sidebarBody = (
    <div className="flex flex-col justify-between h-full p-4">
      <div className="space-y-6">
        {onCloseMobile && (
          <div className="flex items-center justify-between md:hidden pb-2 border-b border-slate-800">
            <span className="text-xs font-bold text-white uppercase tracking-wider">Navigation</span>
            <button
              onClick={onCloseMobile}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Workspace Card */}
        <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800/80">
          <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-1">
            Active Workspace
          </div>
          <div className="font-bold text-sm text-white truncate">
            {activeWorkspace?.name || 'No Workspace'}
          </div>
          <div className="flex items-center gap-1.5 mt-2 text-[11px] text-emerald-400">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
            <span>Local Vault Active</span>
          </div>
        </div>

        {/* Navigation Items */}
        <nav className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = currentTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onTabChange(item.id)}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-xs font-semibold transition ${
                  isActive
                    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Icon className={`w-4 h-4 ${isActive ? 'text-emerald-400' : 'text-slate-400'}`} />
                  <span>{item.label}</span>
                </div>
              </button>
            );
          })}
        </nav>
      </div>

      {/* System Hardware Profile Box */}
      <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800/80 space-y-2 text-[11px]">
        <div className="flex items-center gap-1.5 font-bold text-slate-300">
          <Cpu className="w-3.5 h-3.5 text-indigo-400" />
          <span>16 GB CPU Profile</span>
        </div>
        <p className="text-slate-400 text-[10px] leading-relaxed">
          Mode: <span className="text-emerald-400 font-semibold capitalize">{preferences.performanceMode}</span> • Lang:{' '}
          <span className="text-indigo-400 font-semibold capitalize">{preferences.language}</span>
        </p>
        <div className="pt-1 border-t border-slate-800/80 flex items-center justify-between text-[10px] text-slate-400 font-mono">
          <span>Model:</span>
          <span className="text-emerald-400 font-semibold truncate max-w-[120px]">{preferences.ollamaModel}</span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="w-64 border-r border-slate-800 bg-slate-900/50 backdrop-blur-sm shrink-0 hidden md:flex flex-col">
        {sidebarBody}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-slate-950/75 backdrop-blur-sm" onClick={onCloseMobile} />
          <aside className="relative w-64 max-w-[80vw] bg-slate-900 border-r border-slate-800 h-full z-10 shadow-2xl">
            {sidebarBody}
          </aside>
        </div>
      )}
    </>
  );
};
