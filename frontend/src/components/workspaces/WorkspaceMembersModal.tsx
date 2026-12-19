import React, { useState, useEffect } from 'react';
import { 
  X, 
  Users, 
  Settings, 
  UserPlus, 
  Crown, 
  Shield, 
  User, 
  Trash2, 
  LogOut, 
  Check, 
  AlertCircle, 
  Loader2,
  FolderEdit,
  AlertTriangle
} from 'lucide-react';
import { workspaceAPI } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { WorkspaceMemberItem, WorkspaceDetail } from '../../types';

interface WorkspaceMembersModalProps {
  isOpen: boolean;
  onClose: () => void;
  workspaceId: string;
}

export const WorkspaceMembersModal: React.FC<WorkspaceMembersModalProps> = ({
  isOpen,
  onClose,
  workspaceId,
}) => {
  const { user, activeWorkspace, setActiveWorkspace, refreshUser } = useAuth();

  const [activeTab, setActiveTab] = useState<'members' | 'settings'>('members');
  const [workspace, setWorkspace] = useState<WorkspaceDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Invite form state
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'admin' | 'member'>('member');

  // Edit settings form state
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');

  const fetchWorkspace = async () => {
    if (!workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceAPI.get(workspaceId);
      setWorkspace(data);
      setEditName(data.name);
      setEditDesc(data.description || '');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load workspace details.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen && workspaceId) {
      fetchWorkspace();
      setSuccessMsg(null);
      setError(null);
    }
  }, [isOpen, workspaceId]);

  if (!isOpen) return null;

  const currentRole = workspace?.role || activeWorkspace?.role || 'member';
  const isOwner = currentRole === 'owner';
  const isAdminOrOwner = currentRole === 'owner' || currentRole === 'admin';

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;

    setActionLoading(true);
    setError(null);
    setSuccessMsg(null);

    try {
      await workspaceAPI.addMember(workspaceId, inviteEmail.trim(), inviteRole);
      setInviteEmail('');
      setSuccessMsg(`Successfully added ${inviteEmail.trim()} as ${inviteRole}.`);
      await fetchWorkspace();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to add member.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRoleChange = async (targetUserId: string, newRole: 'admin' | 'member') => {
    setActionLoading(true);
    setError(null);
    setSuccessMsg(null);

    try {
      await workspaceAPI.updateMemberRole(workspaceId, targetUserId, newRole);
      setSuccessMsg(`Role updated to ${newRole}.`);
      await fetchWorkspace();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update member role.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRemoveMember = async (targetUserId: string, isSelf: boolean = false) => {
    const confirmText = isSelf 
      ? 'Are you sure you want to leave this workspace?' 
      : 'Are you sure you want to remove this member?';
    if (!window.confirm(confirmText)) return;

    setActionLoading(true);
    setError(null);
    setSuccessMsg(null);

    try {
      await workspaceAPI.removeMember(workspaceId, targetUserId);
      if (isSelf) {
        await refreshUser();
        onClose();
      } else {
        setSuccessMsg('Member removed from workspace.');
        await fetchWorkspace();
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to remove member.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleUpdateSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editName.trim()) return;

    setActionLoading(true);
    setError(null);
    setSuccessMsg(null);

    try {
      const updated = await workspaceAPI.update(workspaceId, {
        name: editName.trim(),
        description: editDesc.trim(),
      });
      setSuccessMsg('Workspace settings saved.');
      await refreshUser();
      if (activeWorkspace?.id === workspaceId) {
        setActiveWorkspace({ ...activeWorkspace, name: updated.name });
      }
      await fetchWorkspace();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update workspace.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDeleteWorkspace = async () => {
    if (!window.confirm(`DANGER: Are you sure you want to permanently delete '${workspace?.name}' and all its uploaded documents and vector index? This cannot be undone.`)) {
      return;
    }

    setActionLoading(true);
    setError(null);

    try {
      await workspaceAPI.delete(workspaceId);
      await refreshUser();
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to delete workspace.');
    } finally {
      setActionLoading(false);
    }
  };

  const getRoleBadge = (role: string) => {
    switch (role.toLowerCase()) {
      case 'owner':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-purple-500/10 text-purple-400 border border-purple-500/20">
            <Crown className="w-3 h-3" /> Owner
          </span>
        );
      case 'admin':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
            <Shield className="w-3 h-3" /> Admin
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-800 text-slate-300 border border-slate-700">
            <User className="w-3 h-3" /> Member
          </span>
        );
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/75 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl text-slate-100 overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-slate-800 bg-slate-950/40">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <Users className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white">
                  {workspace?.name || 'Workspace Management'}
                </h3>
                {workspace && getRoleBadge(workspace.role)}
              </div>
              <p className="text-xs text-slate-400">
                Manage team collaborators, role permissions, and workspace configuration.
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="flex border-b border-slate-800 bg-slate-900/60 px-5 gap-2">
          <button
            onClick={() => setActiveTab('members')}
            className={`py-3 px-3.5 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
              activeTab === 'members'
                ? 'border-indigo-500 text-indigo-400'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Users className="w-3.5 h-3.5" />
            <span>Members ({workspace?.members?.length || 0})</span>
          </button>

          {isAdminOrOwner && (
            <button
              onClick={() => setActiveTab('settings')}
              className={`py-3 px-3.5 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all ${
                activeTab === 'settings'
                  ? 'border-indigo-500 text-indigo-400'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Settings className="w-3.5 h-3.5" />
              <span>Workspace Settings</span>
            </button>
          )}
        </div>

        {/* Status Alerts */}
        <div className="px-5 pt-3">
          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
          )}
          {successMsg && (
            <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
              <Check className="w-4 h-4 shrink-0 text-emerald-400" />
              <span>{successMsg}</span>
            </div>
          )}
        </div>

        {/* Content Body */}
        <div className="p-5 overflow-y-auto space-y-5 flex-1">
          {loading ? (
            <div className="flex items-center justify-center py-12 text-slate-400 text-xs gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-indigo-400" />
              <span>Loading workspace details...</span>
            </div>
          ) : activeTab === 'members' ? (
            <>
              {/* Invite Member Form (Admins / Owners only) */}
              {isAdminOrOwner && (
                <form onSubmit={handleInvite} className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                  <div className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
                    <UserPlus className="w-3.5 h-3.5 text-indigo-400" />
                    <span>Invite Team Collaborator</span>
                  </div>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="email"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="Enter registered user email (e.g. colleague@docmind.ai)..."
                      required
                      className="flex-1 px-3 py-2 bg-slate-900 border border-slate-700/80 rounded-lg text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                    />

                    {isOwner ? (
                      <select
                        value={inviteRole}
                        onChange={(e) => setInviteRole(e.target.value as any)}
                        className="bg-slate-900 border border-slate-700/80 text-slate-200 rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-indigo-500"
                      >
                        <option value="member">Member</option>
                        <option value="admin">Admin</option>
                      </select>
                    ) : (
                      <span className="px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-xs text-slate-400 font-medium">
                        Role: Member
                      </span>
                    )}

                    <button
                      type="submit"
                      disabled={actionLoading || !inviteEmail.trim()}
                      className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition flex items-center justify-center gap-1.5 shadow-sm"
                    >
                      {actionLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                      <span>Add Member</span>
                    </button>
                  </div>
                </form>
              )}

              {/* Members List */}
              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider px-1">
                  Workspace Members ({workspace?.members?.length || 0})
                </div>

                <div className="divide-y divide-slate-800 border border-slate-800 rounded-xl overflow-hidden bg-slate-950/40">
                  {workspace?.members?.map((m: WorkspaceMemberItem) => {
                    const isSelf = m.user_id === user?.id;
                    const canChangeRole = isOwner && m.role !== 'owner';
                    const canRemove = !isSelf && (
                      isOwner || (currentRole === 'admin' && m.role === 'member')
                    );

                    return (
                      <div key={m.id} className="p-3 flex items-center justify-between gap-3 hover:bg-slate-900/40 transition">
                        {/* Member Identity */}
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-xs font-bold text-slate-300">
                            {m.full_name?.charAt(0) || m.email.charAt(0).toUpperCase()}
                          </div>
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span className="text-xs font-semibold text-white truncate">
                                {m.full_name || m.email.split('@')[0]}
                              </span>
                              {isSelf && (
                                <span className="text-[10px] text-slate-400 font-mono">(You)</span>
                              )}
                            </div>
                            <span className="text-[11px] text-slate-400 block truncate">
                              {m.email}
                            </span>
                          </div>
                        </div>

                        {/* Actions & Role Badge */}
                        <div className="flex items-center gap-2 shrink-0">
                          {canChangeRole ? (
                            <select
                              value={m.role}
                              onChange={(e) => handleRoleChange(m.user_id, e.target.value as any)}
                              disabled={actionLoading}
                              className="bg-slate-900 border border-slate-700 text-slate-200 rounded-md px-2 py-1 text-xs focus:outline-none focus:border-indigo-500"
                            >
                              <option value="member">Member</option>
                              <option value="admin">Admin</option>
                            </select>
                          ) : (
                            getRoleBadge(m.role)
                          )}

                          {canRemove && (
                            <button
                              onClick={() => handleRemoveMember(m.user_id, false)}
                              disabled={actionLoading}
                              title="Remove from workspace"
                              className="p-1.5 rounded text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}

                          {isSelf && !isOwner && (
                            <button
                              onClick={() => handleRemoveMember(m.user_id, true)}
                              disabled={actionLoading}
                              title="Leave workspace"
                              className="px-2 py-1 rounded text-slate-400 hover:text-rose-300 hover:bg-rose-500/10 transition text-xs flex items-center gap-1"
                            >
                              <LogOut className="w-3 h-3" /> Leave
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          ) : (
            /* Workspace Settings Tab */
            <div className="space-y-6">
              <form onSubmit={handleUpdateSettings} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Workspace Name
                  </label>
                  <input
                    type="text"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700/80 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Description
                  </label>
                  <textarea
                    rows={3}
                    value={editDesc}
                    onChange={(e) => setEditDesc(e.target.value)}
                    placeholder="Brief overview of the workspace contents..."
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700/80 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                </div>

                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={actionLoading || !editName.trim()}
                    className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition flex items-center gap-1.5 shadow-sm"
                  >
                    {actionLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FolderEdit className="w-3.5 h-3.5" />}
                    <span>Save Changes</span>
                  </button>
                </div>
              </form>

              {/* Danger Zone (Owner Only) */}
              {isOwner && (
                <div className="pt-5 border-t border-rose-500/20">
                  <div className="p-4 rounded-xl bg-rose-500/5 border border-rose-500/20 space-y-3">
                    <div className="flex items-center gap-2 text-rose-400 font-semibold text-xs">
                      <AlertTriangle className="w-4 h-4" />
                      <span>Danger Zone</span>
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Permanently delete this workspace, all its documents, chat conversations, and embedded vectors from Qdrant. This action cannot be undone.
                    </p>
                    <button
                      type="button"
                      onClick={handleDeleteWorkspace}
                      disabled={actionLoading}
                      className="px-3.5 py-1.5 bg-rose-600 hover:bg-rose-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition flex items-center gap-1.5"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete Workspace</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
