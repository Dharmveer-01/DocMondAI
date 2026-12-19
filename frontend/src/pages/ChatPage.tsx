import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Send,
  Plus,
  Trash2,
  Bot,
  User,
  Sparkles,
  ShieldCheck,
  FileText,
  Copy,
  Check,
  RotateCcw,
  AlertCircle,
  Cpu,
  Cloud,
  Square,
  Eraser,
  ChevronDown,
  ChevronUp,
  PanelLeft,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { usePreferences } from '../contexts/PreferencesContext';
import { chatAPI, documentAPI } from '../services/api';
import {
  ConversationItem,
  ChatMessageItem,
  CitationItem,
  DocumentItem,
  OllamaStatus,
  LanguagePreference,
  PerformanceMode,
  ResponseLength,
} from '../types';
import { CitationViewerModal } from '../components/chat/CitationViewerModal';
import { CloudPrivacyModal } from '../components/chat/CloudPrivacyModal';
import { MarkdownRenderer } from '../components/chat/MarkdownRenderer';

interface ChatPageProps {
  initialDocIds?: string[];
  onClearInitialDocs?: () => void;
}

const RESPONSE_STYLE_OPTIONS = [
  { value: 'auto', label: 'Auto Style' },
  { value: 'short_answer', label: 'Short Answer' },
  { value: 'detailed_explanation', label: 'Detailed' },
  { value: 'revision_notes', label: 'Revision Notes' },
  { value: 'exam_preparation', label: 'Exam Prep' },
  { value: 'step_by_step', label: 'Step-by-Step' },
  { value: 'interview_preparation', label: 'Interview Prep' },
  { value: 'summary', label: 'Summary' },
  { value: 'mcqs', label: 'MCQs' },
  { value: 'qa', label: 'Q & A' },
  { value: 'coding_explanation', label: 'Coding' },
];

export const ChatPage: React.FC<ChatPageProps> = ({ initialDocIds, onClearInitialDocs }) => {
  const { activeWorkspace } = useAuth();
  const { preferences, updatePreferences } = usePreferences();

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [inputQuery, setInputQuery] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [processingStage, setProcessingStage] = useState<string>('Preparing...');
  const [streamingContent, setStreamingContent] = useState('');
  const [streamingCitations, setStreamingCitations] = useState<CitationItem[]>([]);
  const [showPrivacyModal, setShowPrivacyModal] = useState(false);
  const [pendingMode, setPendingMode] = useState<'online' | 'auto'>('online');
  const [cloudConsentGiven, setCloudConsentGiven] = useState(false);
  const [ollamaStatus, setOllamaStatus] = useState<OllamaStatus | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [incompleteDocs, setIncompleteDocs] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(initialDocIds || []);
  const [isDocDropdownOpen, setIsDocDropdownOpen] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [expandedCitationsMsgId, setExpandedCitationsMsgId] = useState<string | null>(null);
  const [activeCitationSnippet, setActiveCitationSnippet] = useState<CitationItem | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [mobileConvsOpen, setMobileConvsOpen] = useState(false);

  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const activeRequestIdRef = useRef<string | null>(null);
  const activeConvIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (initialDocIds && initialDocIds.length > 0) {
      setSelectedDocIds(initialDocIds);
      onClearInitialDocs?.();
    }
  }, [initialDocIds]);

  const scrollToBottom = (force: boolean = false) => {
    const el = messagesContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    if (force || distanceFromBottom < 180) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  };

  useEffect(() => {
    scrollToBottom(false);
  }, [messages.length, streamingContent]);

  const loadWorkspaceData = async () => {
    if (!activeWorkspace) return;
    setActiveConvId(null);
    activeConvIdRef.current = null;
    setMessages([]);
    try {
      const [convList, statusData, docList] = await Promise.all([
        chatAPI.listConversations(activeWorkspace.id),
        chatAPI.getOllamaStatus(),
        documentAPI.list(activeWorkspace.id),
      ]);
      setConversations(convList);
      setOllamaStatus(statusData);
      setDocuments(docList.filter((d) => d.status === 'completed'));
      setIncompleteDocs(docList.filter((d) => d.status !== 'completed'));

      if (convList.length > 0) {
        selectConversation(convList[0].id);
      } else {
        handleCreateNewChat();
      }
    } catch (e) {
      console.error('Failed to load initial chat data', e);
    }
  };

  useEffect(() => {
    loadWorkspaceData();
  }, [activeWorkspace?.id]);

  const handleModeChange = (newMode: 'offline' | 'online' | 'auto') => {
    if (newMode === 'offline') {
      updatePreferences({ aiMode: 'offline' });
      return;
    }
    if (!cloudConsentGiven) {
      setPendingMode(newMode);
      setShowPrivacyModal(true);
    } else {
      updatePreferences({ aiMode: newMode });
    }
  };

  const handleConsentConfirmed = () => {
    setCloudConsentGiven(true);
    updatePreferences({ aiMode: pendingMode });
    setShowPrivacyModal(false);
  };

  const selectConversation = async (convId: string) => {
    setActiveConvId(convId);
    activeConvIdRef.current = convId;
    setErrorMsg(null);
    setMobileConvsOpen(false);
    try {
      const detail = await chatAPI.getConversation(convId);
      setMessages(detail.messages || []);
      setTimeout(() => scrollToBottom(true), 80);
    } catch (e) {
      console.error('Failed to load conversation details', e);
    }
  };

  const handleCreateNewChat = async () => {
    if (!activeWorkspace || isGenerating) return;
    try {
      const newConv = await chatAPI.createConversation({
        workspace_id: activeWorkspace.id,
        title: 'New Conversation',
        ai_mode: preferences.aiMode,
        selected_model: preferences.ollamaModel,
        language: preferences.language,
        performance_mode: preferences.performanceMode,
      });
      setConversations((prev) => [newConv, ...prev]);
      setActiveConvId(newConv.id);
      activeConvIdRef.current = newConv.id;
      setMessages([]);
      setErrorMsg(null);
      setMobileConvsOpen(false);
    } catch (e) {
      console.error('Failed to create new conversation', e);
    }
  };

  const handleDeleteConversation = async (convId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await chatAPI.deleteConversation(convId);
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (activeConvId === convId) {
        if (remaining.length > 0) {
          selectConversation(remaining[0].id);
        } else {
          handleCreateNewChat();
        }
      }
    } catch (e) {
      console.error('Failed to delete conversation', e);
    }
  };

  const handleClearChat = async () => {
    if (!activeConvId || isGenerating || messages.length === 0) return;
    if (!window.confirm('Clear all messages in this conversation?')) return;
    try {
      await chatAPI.clearConversation(activeConvId);
      setMessages([]);
      setErrorMsg(null);
      setConversations((prev) =>
        prev.map((c) => (c.id === activeConvId ? { ...c, title: 'New Conversation', message_count: 0 } : c))
      );
    } catch (e) {
      setErrorMsg('Failed to clear conversation.');
    }
  };

  const handleStopGeneration = async () => {
    const reqId = activeRequestIdRef.current;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    if (reqId) {
      chatAPI.cancelRequest(reqId).catch(() => null);
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMsgId(id);
    setTimeout(() => setCopiedMsgId(null), 2000);
  };

  const toggleDocSelection = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const handleSendMessage = async (e?: React.FormEvent, overrideText?: string) => {
    if (e) e.preventDefault();
    const queryToSend = (overrideText || inputQuery).trim();
    const convId = activeConvIdRef.current || activeConvId;
    if (!queryToSend || !convId || !activeWorkspace || isGenerating) return;

    if (!overrideText) {
      setInputQuery('');
    }
    setErrorMsg(null);

    const reqId = `req-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    activeRequestIdRef.current = reqId;
    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    const tempUserMsg: ChatMessageItem = {
      id: `user-${Date.now()}`,
      conversation_id: convId,
      role: 'user',
      content: queryToSend,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);
    setIsGenerating(true);
    setProcessingStage('Searching relevant content...');
    setStreamingContent('');
    setStreamingCitations([]);
    setTimeout(() => scrollToBottom(true), 50);

    let fullAssistantText = '';
    let collectedCitations: CitationItem[] = [];
    let finalized = false;

    try {
      const token = localStorage.getItem('docmind_token');
      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        signal: abortController.signal,
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          conversation_id: convId,
          workspace_id: activeWorkspace.id,
          query: queryToSend,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
          ai_mode: preferences.aiMode,
          cloud_privacy_consent: cloudConsentGiven,
          model: preferences.aiMode === 'online' ? preferences.geminiModel : preferences.ollamaModel,
          temperature: preferences.temperature,
          language: preferences.language,
          response_style: preferences.responseStyle,
          response_length: preferences.responseLength,
          performance_mode: preferences.performanceMode,
          request_id: reqId,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Streaming request failed');
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder('utf-8');

      if (reader) {
        let buffer = '';
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split('\n\n');
          buffer = blocks.pop() || '';

          for (const block of blocks) {
            const trimmed = block.trim();
            if (!trimmed) continue;

            const eventMatch = trimmed.match(/^event:\s*(\w+)/m);
            const dataMatch = trimmed.match(/^data:\s*(.+)$/m);

            if (eventMatch && dataMatch) {
              const eventType = eventMatch[1];
              try {
                const data = JSON.parse(dataMatch[1]);
                if (eventType === 'status') {
                  setProcessingStage(data.stage || 'Processing...');
                } else if (eventType === 'citations') {
                  collectedCitations = data.citations || [];
                  setStreamingCitations(collectedCitations);
                } else if (eventType === 'token') {
                  // Append ONLY token delta once
                  const delta = data.token || '';
                  if (delta) {
                    fullAssistantText += delta;
                    setStreamingContent(fullAssistantText);
                  }
                } else if (eventType === 'error') {
                  setErrorMsg(data.error);
                } else if (eventType === 'done') {
                  finalized = true;
                  const finalText = data.final_content || fullAssistantText;
                  const finalAssistantMsg: ChatMessageItem = {
                    id: data.message_id || `asst-${Date.now()}`,
                    conversation_id: convId,
                    role: 'assistant',
                    content: finalText,
                    citations: collectedCitations,
                    latency_ms: data.latency_ms,
                    tokens_used: data.tokens_used,
                    created_at: new Date().toISOString(),
                  };
                  setMessages((prev) => [...prev, finalAssistantMsg]);
                  setStreamingContent('');
                  setStreamingCitations([]);
                }
              } catch {
                // Ignore malformed partial SSE frames
              }
            }
          }
        }
      }

      // If stream ended without a done event (e.g. client stopped early), save partial in UI
      if (!finalized && fullAssistantText) {
        setMessages((prev) => [
          ...prev,
          {
            id: `asst-${Date.now()}`,
            conversation_id: convId,
            role: 'assistant',
            content: fullAssistantText,
            citations: collectedCitations,
            created_at: new Date().toISOString(),
          },
        ]);
        setStreamingContent('');
        setStreamingCitations([]);
      }

      const updatedList = await chatAPI.listConversations(activeWorkspace.id);
      setConversations(updatedList);
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        if (fullAssistantText) {
          setMessages((prev) => [
            ...prev,
            {
              id: `asst-${Date.now()}`,
              conversation_id: convId,
              role: 'assistant',
              content: fullAssistantText + '\n\n*(Generation stopped)*',
              citations: collectedCitations,
              created_at: new Date().toISOString(),
            },
          ]);
        }
        setStreamingContent('');
        setStreamingCitations([]);
      } else {
        console.error('Chat generation error', err);
        setErrorMsg(
          err.message || 'Ollama is offline or unreachable. Please verify Ollama is running.'
        );
      }
    } finally {
      setIsGenerating(false);
      abortControllerRef.current = null;
      activeRequestIdRef.current = null;
    }
  };

  const handleRegenerate = () => {
    if (isGenerating) return;
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (lastUser) {
      handleSendMessage(undefined, lastUser.content);
    }
  };

  const convListBody = (
    <div className="flex flex-col h-full">
      <div className="p-3 border-b border-slate-800 flex items-center gap-2">
        <button
          onClick={handleCreateNewChat}
          disabled={isGenerating}
          className="flex-1 py-2.5 px-3 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold text-xs flex items-center justify-center gap-2 transition shadow-md shadow-emerald-500/10"
        >
          <Plus className="w-4 h-4" />
          <span>New Chat</span>
        </button>
        {mobileConvsOpen && (
          <button
            onClick={() => setMobileConvsOpen(false)}
            className="p-2 rounded-xl bg-slate-800 text-slate-300 md:hidden"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {conversations.length === 0 ? (
          <div className="p-4 text-center text-xs text-slate-500">No conversations yet.</div>
        ) : (
          conversations.map((conv) => (
            <div
              key={conv.id}
              onClick={() => selectConversation(conv.id)}
              className={`group p-2.5 rounded-xl cursor-pointer text-xs transition flex items-center justify-between gap-2 ${
                activeConvId === conv.id
                  ? 'bg-slate-800 text-white font-medium border border-slate-700/80 shadow-sm'
                  : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
              }`}
            >
              <div className="flex items-center gap-2 truncate">
                <MessageSquare className="w-3.5 h-3.5 shrink-0 text-emerald-400" />
                <span className="truncate">{conv.title}</span>
              </div>
              <button
                onClick={(e) => handleDeleteConversation(conv.id, e)}
                className="opacity-0 group-hover:opacity-100 p-1 hover:text-rose-400 transition"
                title="Delete chat"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          ))
        )}
      </div>

      <div className="p-3 bg-slate-950/60 border-t border-slate-800 text-[11px] space-y-1.5">
        <div className="flex items-center justify-between text-slate-400">
          <span className="flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-emerald-400" />
            <span>Offline AI</span>
          </span>
          <span
            className={`w-2 h-2 rounded-full ${
              ollamaStatus?.is_available && ollamaStatus?.target_model_installed
                ? 'bg-emerald-400 animate-pulse'
                : ollamaStatus?.is_available
                ? 'bg-amber-400'
                : 'bg-rose-400'
            }`}
          />
        </div>
        <p className="text-[10px] text-slate-500 truncate font-mono">
          {ollamaStatus?.is_available
            ? ollamaStatus.target_model_installed
              ? `${preferences.ollamaModel} (Ready)`
              : `${preferences.ollamaModel} (Missing)`
            : 'Ollama not detected'}
        </p>
      </div>
    </div>
  );

  return (
    <div className="h-[calc(100vh-8.5rem)] flex gap-4 animate-in fade-in duration-200 relative">
      {/* Desktop Conversation Sidebar */}
      <div className="w-64 bg-slate-900 border border-slate-800 rounded-2xl flex-col overflow-hidden shrink-0 hidden md:flex shadow-xl">
        {convListBody}
      </div>

      {/* Mobile Conversation Drawer */}
      {mobileConvsOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-slate-950/75" onClick={() => setMobileConvsOpen(false)} />
          <div className="relative w-72 max-w-[85vw] bg-slate-900 border-r border-slate-800 h-full z-10">
            {convListBody}
          </div>
        </div>
      )}

      {/* Main Chat Interface */}
      <div className="flex-1 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col overflow-hidden shadow-xl min-w-0">
        {/* Top Header & Controls */}
        <div className="p-3 sm:px-5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2.5 bg-slate-950/40">
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setMobileConvsOpen(true)}
              className="p-2 rounded-xl bg-slate-800 text-slate-300 md:hidden"
              title="Conversations"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <div className="p-2 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 hidden sm:flex">
              <Bot className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <span>DocMind Assistant</span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 capitalize">
                  {preferences.aiMode}
                </span>
              </h2>
              <p className="text-[11px] text-slate-400 hidden sm:block">
                Grounded answers with citations • Default Hinglish
              </p>
            </div>
          </div>

          {/* Controls Bar */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {/* AI Mode Selector */}
            <div className="flex items-center p-0.5 rounded-xl bg-slate-800/80 border border-slate-700/80">
              <button
                onClick={() => handleModeChange('offline')}
                className={`px-2 py-1 rounded-lg text-[11px] font-medium transition flex items-center gap-1 ${
                  preferences.aiMode === 'offline'
                    ? 'bg-emerald-500 text-slate-950 font-bold shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Cpu className="w-3 h-3" />
                <span>Offline</span>
              </button>
              <button
                onClick={() => handleModeChange('auto')}
                className={`px-2 py-1 rounded-lg text-[11px] font-medium transition flex items-center gap-1 ${
                  preferences.aiMode === 'auto'
                    ? 'bg-indigo-500 text-white font-bold shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Sparkles className="w-3 h-3" />
                <span>Auto</span>
              </button>
              <button
                onClick={() => handleModeChange('online')}
                className={`px-2 py-1 rounded-lg text-[11px] font-medium transition flex items-center gap-1 ${
                  preferences.aiMode === 'online'
                    ? 'bg-amber-500 text-slate-950 font-bold shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Cloud className="w-3 h-3" />
                <span>Online</span>
              </button>
            </div>

            {/* Language Selector */}
            <select
              value={preferences.language}
              onChange={(e) => updatePreferences({ language: e.target.value as LanguagePreference })}
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-[11px] text-slate-200 focus:outline-none focus:border-emerald-500"
              title="Response language"
            >
              <option value="hinglish">Hinglish (Default)</option>
              <option value="english">English</option>
              <option value="hindi">Hindi</option>
              <option value="auto">Auto Detect</option>
            </select>

            {/* Response Style Selector */}
            <select
              value={preferences.responseStyle}
              onChange={(e) => updatePreferences({ responseStyle: e.target.value })}
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-[11px] text-slate-200 focus:outline-none focus:border-emerald-500"
              title="Response style"
            >
              {RESPONSE_STYLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            {/* Length / Performance Selector */}
            <select
              value={preferences.performanceMode}
              onChange={(e) => updatePreferences({ performanceMode: e.target.value as PerformanceMode })}
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 border border-slate-700 text-[11px] text-slate-200 focus:outline-none focus:border-emerald-500"
              title="Performance & depth mode"
            >
              <option value="fast">Fast</option>
              <option value="balanced">Balanced</option>
              <option value="detailed">Detailed</option>
            </select>

            {/* Clickable Document Scope Multi-Select Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setIsDocDropdownOpen((o) => !o)}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] font-medium transition"
              >
                <FileText className="w-3.5 h-3.5 text-indigo-400" />
                <span>
                  {selectedDocIds.length === 0
                    ? `All ${documents.length} Docs`
                    : `${selectedDocIds.length} Doc${selectedDocIds.length > 1 ? 's' : ''}`}
                </span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {isDocDropdownOpen && (
                <div className="absolute right-0 mt-2 w-64 bg-slate-900 border border-slate-800 rounded-xl shadow-2xl p-2 z-50">
                  <div className="flex items-center justify-between px-2 py-1.5 border-b border-slate-800 text-[10px] font-bold uppercase text-slate-400">
                    <span>Scope Documents</span>
                    <button
                      onClick={() => setSelectedDocIds([])}
                      className="text-emerald-400 hover:underline"
                    >
                      All Docs
                    </button>
                  </div>
                  <div className="max-h-48 overflow-y-auto py-1 space-y-1">
                    {documents.length === 0 ? (
                      <div className="p-2 text-[11px] text-slate-500">No indexed docs yet.</div>
                    ) : (
                      documents.map((doc) => (
                        <label
                          key={doc.id}
                          className="flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-slate-800 cursor-pointer text-xs text-slate-200"
                        >
                          <input
                            type="checkbox"
                            checked={selectedDocIds.includes(doc.id)}
                            onChange={() => toggleDocSelection(doc.id)}
                            className="rounded border-slate-700 bg-slate-950 text-emerald-500"
                          />
                          <span className="truncate">{doc.title || doc.file_name}</span>
                        </label>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {messages.length > 0 && !isGenerating && (
              <button
                onClick={handleClearChat}
                className="p-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-400 hover:text-rose-400 transition"
                title="Clear chat messages"
              >
                <Eraser className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Incomplete Document Warning Banner */}
        {incompleteDocs.length > 0 && (
          <div className="px-4 py-2 bg-amber-500/10 border-b border-amber-500/20 text-amber-300 text-[11px] flex items-center justify-between gap-2">
            <span>
              {incompleteDocs.length} document{incompleteDocs.length > 1 ? 's are' : ' is'} still processing or incomplete (
              {incompleteDocs.map((d) => `${d.file_name}: ${d.status}`).slice(0, 2).join(', ')}
              {incompleteDocs.length > 2 ? ', ...' : ''}) and excluded from chat until status is Ready.
            </span>
          </div>
        )}

        {/* Message Feed */}
        <div ref={messagesContainerRef} className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6">
          {messages.length === 0 && !isGenerating ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto space-y-5">
              <div className="w-16 h-16 rounded-3xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 shadow-xl shadow-emerald-500/10">
                <Sparkles className="w-8 h-8" />
              </div>
              <div className="space-y-1.5">
                <h3 className="text-base font-bold text-white">Ask your documents anything</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Answers default to natural Hinglish (Roman script) with verifiable page citations. Switch language or style anytime above.
                </p>
              </div>

              <div className="w-full space-y-2 pt-2">
                {[
                  'Summarize the complete document in clear revision notes.',
                  'Explain Machine Learning aur supervised vs unsupervised learning in Hinglish.',
                  'Generate 10 important questions with answers from the uploaded PDF.',
                  'Generate 10 MCQs with correct answers from this document.',
                ].map((sample, i) => (
                  <button
                    key={i}
                    onClick={() => handleSendMessage(undefined, sample)}
                    className="w-full p-2.5 rounded-xl bg-slate-800/60 hover:bg-slate-800 border border-slate-700/60 text-slate-300 text-xs text-left transition flex items-center justify-between group"
                  >
                    <span>{sample}</span>
                    <Send className="w-3 h-3 text-slate-500 group-hover:text-emerald-400 transition shrink-0 ml-2" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((msg, idx) => {
                const isLastAssistant =
                  msg.role === 'assistant' && idx === messages.length - 1 && !isGenerating;
                const isExpanded = expandedCitationsMsgId === msg.id;

                return (
                  <div
                    key={msg.id}
                    className={`flex gap-3 sm:gap-4 ${
                      msg.role === 'user' ? 'justify-end' : 'justify-start'
                    }`}
                  >
                    {msg.role !== 'user' && (
                      <div className="w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 shrink-0 mt-0.5">
                        <Bot className="w-4 h-4" />
                      </div>
                    )}

                    <div
                      className={`max-w-3xl rounded-2xl p-4 text-xs leading-relaxed space-y-3 ${
                        msg.role === 'user'
                          ? 'bg-emerald-500 text-slate-950 font-medium rounded-tr-sm shadow-md'
                          : 'bg-slate-950/80 border border-slate-800 text-slate-200 rounded-tl-sm shadow-md w-full'
                      }`}
                    >
                      {msg.role === 'user' ? (
                        <div className="whitespace-pre-wrap font-sans text-xs sm:text-[13px] leading-relaxed">
                          {msg.content}
                        </div>
                      ) : (
                        <MarkdownRenderer content={msg.content} />
                      )}

                      {/* Citations Footer */}
                      {msg.role === 'assistant' && msg.citations && msg.citations.length > 0 && (
                        <div className="pt-2 border-t border-slate-800/80 space-y-2">
                          <div className="flex items-center justify-between">
                            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                              <ShieldCheck className="w-3 h-3 text-emerald-400" />
                              <span>Source Citations ({msg.citations.length})</span>
                            </div>
                            <button
                              onClick={() => setExpandedCitationsMsgId(isExpanded ? null : msg.id)}
                              className="text-[10px] text-indigo-400 hover:text-indigo-300 flex items-center gap-1"
                            >
                              <span>{isExpanded ? 'Hide previews' : 'Expand previews'}</span>
                              {isExpanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                            </button>
                          </div>

                          <div className="flex flex-wrap gap-1.5">
                            {msg.citations.map((c, cIdx) => (
                              <button
                                key={c.chunk_id || cIdx}
                                onClick={() => setActiveCitationSnippet(c)}
                                className="px-2 py-1 rounded-md bg-slate-800/80 hover:bg-slate-800 border border-slate-700/80 text-[11px] text-slate-300 font-mono flex items-center gap-1.5 transition"
                                title="Click to view full source page"
                              >
                                <FileText className="w-3 h-3 text-emerald-400" />
                                <span className="truncate max-w-[140px]">{c.document_name}</span>
                                <span className="text-emerald-400 font-semibold">P.{c.page_number}</span>
                                <span className="text-slate-500 text-[10px]">
                                  {(c.score * 100).toFixed(0)}%
                                </span>
                              </button>
                            ))}
                          </div>

                          {isExpanded && (
                            <div className="space-y-1.5 pt-1">
                              {msg.citations.map((c, cIdx) => (
                                <div
                                  key={`prev-${c.chunk_id || cIdx}`}
                                  onClick={() => setActiveCitationSnippet(c)}
                                  className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 hover:border-emerald-500/40 cursor-pointer text-[11px] text-slate-300"
                                >
                                  <div className="font-mono text-[10px] text-emerald-400 mb-1">
                                    [{c.document_name}, Page {c.page_number}]
                                  </div>
                                  <p className="text-slate-400 line-clamp-3">{c.snippet}</p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Assistant Action Bar */}
                      {msg.role === 'assistant' && (
                        <div className="flex items-center justify-between text-[10px] text-slate-500 pt-1">
                          <div className="flex items-center gap-2 font-mono">
                            {msg.latency_ms ? <span>{(msg.latency_ms / 1000).toFixed(1)}s</span> : null}
                            {msg.tokens_used ? <span>• {msg.tokens_used} tokens</span> : null}
                          </div>
                          <div className="flex items-center gap-2">
                            {isLastAssistant && (
                              <button
                                onClick={handleRegenerate}
                                className="hover:text-emerald-400 p-1 rounded transition flex items-center gap-1"
                                title="Regenerate response"
                              >
                                <RotateCcw className="w-3 h-3" />
                                <span>Regenerate</span>
                              </button>
                            )}
                            <button
                              onClick={() => handleCopy(msg.id, msg.content)}
                              className="hover:text-slate-300 p-1 rounded transition flex items-center gap-1"
                            >
                              {copiedMsgId === msg.id ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-400" />
                                  <span className="text-emerald-400">Copied</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3 h-3" />
                                  <span>Copy</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      )}
                    </div>

                    {msg.role === 'user' && (
                      <div className="w-8 h-8 rounded-xl bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-300 shrink-0 mt-0.5">
                        <User className="w-4 h-4" />
                      </div>
                    )}
                  </div>
                );
              })}

              {/* Streaming Assistant In-Flight Bubble */}
              {isGenerating && (
                <div className="flex gap-3 sm:gap-4 justify-start">
                  <div className="w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 shrink-0 mt-0.5">
                    <Bot className="w-4 h-4" />
                  </div>
                  <div className="max-w-3xl w-full rounded-2xl rounded-tl-sm p-4 text-xs leading-relaxed space-y-3 bg-slate-950/80 border border-slate-800 text-slate-200 shadow-md">
                    {streamingContent ? (
                      <MarkdownRenderer content={streamingContent} />
                    ) : (
                      <span className="flex items-center gap-2 text-slate-400 italic">
                        <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
                        {processingStage}
                      </span>
                    )}

                    {streamingCitations.length > 0 && (
                      <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                          <ShieldCheck className="w-3 h-3 text-emerald-400" />
                          <span>Sources retrieved ({streamingCitations.length})</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {streamingCitations.map((c, idx) => (
                            <span
                              key={idx}
                              className="px-2 py-0.5 rounded bg-slate-800/60 border border-slate-700 text-[10px] font-mono text-slate-300 flex items-center gap-1"
                            >
                              <FileText className="w-3 h-3 text-emerald-400" />
                              {c.document_name} P.{c.page_number}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}

          <div ref={messagesEndRef} />
        </div>

        {errorMsg && (
          <div className="mx-4 mb-2 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        <CitationViewerModal
          citation={activeCitationSnippet}
          onClose={() => setActiveCitationSnippet(null)}
        />

        <CloudPrivacyModal
          isOpen={showPrivacyModal}
          targetMode={pendingMode}
          onConsent={handleConsentConfirmed}
          onCancel={() => setShowPrivacyModal(false)}
        />

        {/* Chat Input Bar */}
        <div className="p-3 sm:p-4 border-t border-slate-800 bg-slate-950/60">
          <form onSubmit={(e) => handleSendMessage(e)} className="relative flex items-center">
            <input
              type="text"
              value={inputQuery}
              onChange={(e) => setInputQuery(e.target.value)}
              placeholder={`Ask a question about your documents (${preferences.language})...`}
              disabled={isGenerating}
              className="w-full pl-4 pr-28 py-3 bg-slate-900 border border-slate-700/80 rounded-xl text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition shadow-inner"
            />
            {isGenerating ? (
              <button
                type="button"
                onClick={handleStopGeneration}
                className="absolute right-2 px-3.5 py-2 rounded-lg bg-rose-500 hover:bg-rose-400 text-white font-bold text-xs transition flex items-center gap-1.5 shadow-md"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!inputQuery.trim()}
                className="absolute right-2 px-3.5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 disabled:opacity-30 text-slate-950 font-bold text-xs transition flex items-center gap-1.5 shadow-md shadow-emerald-500/20"
              >
                <Send className="w-3.5 h-3.5" />
                <span>Send</span>
              </button>
            )}
          </form>
          <div className="flex items-center justify-between mt-2 px-1 text-[10px] text-slate-500 font-mono">
            {preferences.aiMode === 'offline' ? (
              <>
                <span className="flex items-center gap-1 text-emerald-400">
                  <Cpu className="w-3 h-3" />
                  Offline CPU • {preferences.ollamaModel} • {preferences.performanceMode}
                </span>
                <span>Zero external network transmission</span>
              </>
            ) : preferences.aiMode === 'online' ? (
              <>
                <span className="flex items-center gap-1 text-amber-400">
                  <Cloud className="w-3 h-3" />
                  Online Mode • {preferences.geminiModel}
                </span>
                <span className="text-amber-400/90">User Cloud Consent Active</span>
              </>
            ) : (
              <>
                <span className="flex items-center gap-1 text-indigo-400">
                  <Sparkles className="w-3 h-3" />
                  Auto Mode • Local First with Cloud Fallback
                </span>
                <span>Consent Controlled</span>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
