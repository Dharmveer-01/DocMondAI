import axios from 'axios';
import {
  User,
  Workspace,
  WorkspaceDetail,
  WorkspaceMemberItem,
  SystemStatus,
  AuthResponse,
  DocumentItem,
  DocumentDetail,
  DocumentStatusResponse,
  UploadLimits,
  SearchResponse,
  SearchCountResponse,
  ConversationItem,
  ConversationDetail,
  OllamaStatus,
  GeminiStatus,
  PagePreviewResponse,
  EvaluationResult,
  SystemProfileResponse,
} from '../types';

const api = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('docmind_token');
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem('docmind_token');
    }
    return Promise.reject(error);
  }
);

export const authAPI = {
  login: async (email: string, password: string): Promise<AuthResponse> => {
    const response = await api.post<AuthResponse>('/auth/login', { email, password });
    return response.data;
  },

  register: async (email: string, password: string, full_name: string): Promise<User> => {
    const response = await api.post<User>('/auth/register', { email, password, full_name });
    return response.data;
  },

  getMe: async (): Promise<User> => {
    const response = await api.get<User>('/auth/me');
    return response.data;
  },
};

export const workspaceAPI = {
  list: async (): Promise<Workspace[]> => {
    const response = await api.get<Workspace[]>('/workspaces/');
    return response.data;
  },

  get: async (workspaceId: string): Promise<WorkspaceDetail> => {
    const response = await api.get<WorkspaceDetail>(`/workspaces/${workspaceId}`);
    return response.data;
  },

  create: async (name: string, description: string = ''): Promise<Workspace> => {
    const response = await api.post<Workspace>('/workspaces/', { name, description });
    return response.data;
  },

  update: async (workspaceId: string, data: { name?: string; description?: string }): Promise<Workspace> => {
    const response = await api.put<Workspace>(`/workspaces/${workspaceId}`, data);
    return response.data;
  },

  delete: async (workspaceId: string): Promise<{ message: string; id: string }> => {
    const response = await api.delete<{ message: string; id: string }>(`/workspaces/${workspaceId}`);
    return response.data;
  },

  listMembers: async (workspaceId: string): Promise<WorkspaceMemberItem[]> => {
    const response = await api.get<WorkspaceMemberItem[]>(`/workspaces/${workspaceId}/members`);
    return response.data;
  },

  addMember: async (workspaceId: string, email: string, role: 'admin' | 'member' = 'member'): Promise<WorkspaceMemberItem> => {
    const response = await api.post<WorkspaceMemberItem>(`/workspaces/${workspaceId}/members`, { email, role });
    return response.data;
  },

  updateMemberRole: async (workspaceId: string, userId: string, role: 'admin' | 'member'): Promise<WorkspaceMemberItem> => {
    const response = await api.put<WorkspaceMemberItem>(`/workspaces/${workspaceId}/members/${userId}`, { role });
    return response.data;
  },

  removeMember: async (workspaceId: string, userId: string): Promise<{ message: string; user_id: string }> => {
    const response = await api.delete<{ message: string; user_id: string }>(`/workspaces/${workspaceId}/members/${userId}`);
    return response.data;
  },
};

export const documentAPI = {
  getLimits: async (): Promise<UploadLimits> => {
    const response = await api.get<UploadLimits>('/documents/config');
    return response.data;
  },

  upload: async (
    file: File,
    workspaceId: string,
    allowDuplicate: boolean = false,
    background: boolean = false
  ): Promise<DocumentItem> => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('workspace_id', workspaceId);
    formData.append('allow_duplicate', String(allowDuplicate));
    formData.append('background', String(background));

    const response = await api.post<{ message: string; document: DocumentItem }>(
      '/documents/upload',
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    );
    return response.data.document;
  },

  list: async (workspaceId: string, search?: string): Promise<DocumentItem[]> => {
    const params: Record<string, string> = { workspace_id: workspaceId };
    if (search && search.trim()) {
      params.search = search.trim();
    }
    const response = await api.get<DocumentItem[]>('/documents/', { params });
    return response.data;
  },

  get: async (documentId: string): Promise<DocumentItem> => {
    const response = await api.get<DocumentItem>(`/documents/${documentId}`);
    return response.data;
  },

  getStatus: async (documentId: string): Promise<DocumentStatusResponse> => {
    const response = await api.get<DocumentStatusResponse>(`/documents/${documentId}/status`);
    return response.data;
  },

  getPages: async (documentId: string): Promise<DocumentDetail> => {
    const response = await api.get<DocumentDetail>(`/documents/${documentId}/pages`);
    return response.data;
  },

  getPage: async (documentId: string, pageNumber: number): Promise<PagePreviewResponse> => {
    const response = await api.get<PagePreviewResponse>(`/documents/${documentId}/page/${pageNumber}`);
    return response.data;
  },

  getFileUrl: (documentId: string): string => {
    return `/api/v1/documents/${documentId}/file`;
  },

  delete: async (documentId: string): Promise<{ message: string; id: string }> => {
    const response = await api.delete<{ message: string; id: string }>(`/documents/${documentId}`);
    return response.data;
  },

  cancel: async (documentId: string): Promise<{ id: string; cancelled: boolean; status: string; processing_stage: string }> => {
    const response = await api.post<{ id: string; cancelled: boolean; status: string; processing_stage: string }>(
      `/documents/${documentId}/cancel`
    );
    return response.data;
  },

  reprocess: async (documentId: string, background: boolean = false): Promise<DocumentItem> => {
    const formData = new FormData();
    formData.append('background', String(background));
    const response = await api.post<DocumentItem>(`/documents/${documentId}/reprocess`, formData);
    return response.data;
  },
};

export const searchAPI = {
  semantic: async (data: {
    query: string;
    workspace_id: string;
    document_ids?: string[];
    top_k?: number;
    min_score?: number;
    search_mode?: 'hybrid' | 'dense' | 'sparse';
    enable_rerank?: boolean;
  }): Promise<SearchResponse> => {
    const response = await api.post<SearchResponse>('/search/semantic', data);
    return response.data;
  },

  count: async (workspaceId: string): Promise<SearchCountResponse> => {
    const response = await api.get<SearchCountResponse>('/search/count', {
      params: { workspace_id: workspaceId },
    });
    return response.data;
  },
};

export const chatAPI = {
  listConversations: async (workspaceId: string): Promise<ConversationItem[]> => {
    const response = await api.get<ConversationItem[]>('/chat/conversations', {
      params: { workspace_id: workspaceId },
    });
    return response.data;
  },

  createConversation: async (data: {
    workspace_id: string;
    title?: string;
    ai_mode?: string;
    selected_model?: string;
    language?: string;
    performance_mode?: string;
  }): Promise<ConversationItem> => {
    const response = await api.post<ConversationItem>('/chat/conversations', data);
    return response.data;
  },

  getConversation: async (conversationId: string): Promise<ConversationDetail> => {
    const response = await api.get<ConversationDetail>(`/chat/conversations/${conversationId}`);
    return response.data;
  },

  clearConversation: async (conversationId: string): Promise<{ message: string; id: string; deleted_messages: number }> => {
    const response = await api.post(`/chat/conversations/${conversationId}/clear`);
    return response.data;
  },

  deleteConversation: async (conversationId: string): Promise<{ message: string; id: string }> => {
    const response = await api.delete<{ message: string; id: string }>(
      `/chat/conversations/${conversationId}`
    );
    return response.data;
  },

  cancelRequest: async (requestId: string): Promise<{ request_id: string; cancelled: boolean }> => {
    const response = await api.post(`/chat/cancel/${requestId}`);
    return response.data;
  },

  query: async (data: {
    conversation_id: string;
    workspace_id: string;
    query: string;
    document_ids?: string[];
    ai_mode?: string;
    model?: string;
    temperature?: number;
    language?: string;
    response_style?: string;
    response_length?: string;
    performance_mode?: string;
  }): Promise<{
    message_id: string;
    conversation_id: string;
    role: string;
    content: string;
    citations: any[];
    latency_ms: number;
    tokens_used: number;
    ai_mode: string;
    model: string;
  }> => {
    const response = await api.post('/chat/query', data);
    return response.data;
  },

  getOllamaStatus: async (): Promise<OllamaStatus> => {
    const response = await api.get<OllamaStatus>('/chat/ollama/status');
    return response.data;
  },

  getGeminiStatus: async (): Promise<GeminiStatus> => {
    const response = await api.get<GeminiStatus>('/chat/gemini/status');
    return response.data;
  },
};

export const systemAPI = {
  getHealth: async () => {
    const response = await api.get('/system/health');
    return response.data;
  },

  getStatus: async (): Promise<SystemStatus> => {
    const response = await api.get<SystemStatus>('/system/status');
    return response.data;
  },

  getMetrics: async () => {
    const response = await api.get('/system/metrics');
    return response.data;
  },
};

export const evaluationAPI = {
  evaluate: async (data: {
    query: string;
    response_text: string;
    workspace_id?: string;
    retrieved_chunks?: any[];
    citations?: any[];
  }): Promise<EvaluationResult> => {
    const response = await api.post<EvaluationResult>('/evaluation/evaluate', data);
    return response.data;
  },

  getSystemProfile: async (): Promise<SystemProfileResponse> => {
    const response = await api.get<SystemProfileResponse>('/evaluation/system-profile');
    return response.data;
  },
};

export default api;
