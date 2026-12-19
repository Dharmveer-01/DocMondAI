export interface WorkspaceSummary {
  id: string;
  name: string;
  role: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  workspaces: WorkspaceSummary[];
}

export interface Workspace {
  id: string;
  name: string;
  description: string;
  owner_id: string;
  role: string;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceMemberItem {
  id: string;
  workspace_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: 'owner' | 'admin' | 'member';
  joined_at: string;
}

export interface WorkspaceDetail extends Workspace {
  members: WorkspaceMemberItem[];
}

export interface DocumentItem {
  id: string;
  workspace_id: string;
  uploader_id: string;
  title: string;
  file_name: string;
  file_type: 'pdf' | 'docx' | 'txt' | string;
  file_size: number;
  file_hash?: string;
  page_count: number;
  processed_pages?: number;
  chunk_count: number;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled' | string;
  processing_stage?: string;
  error_message?: string;
  created_at: string;
  updated_at: string;
}

export interface UploadLimits {
  max_file_size_mb: number;
  max_pdf_pages: number;
  max_files_per_selection: number;
  max_concurrent_indexing_jobs: number;
  max_extracted_text_chars: number;
  max_chunks_per_document: number;
  max_total_storage_mb: number;
  allowed_extensions: string[];
  extended_limits_enabled: boolean;
}

export interface DocumentStatusResponse {
  id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled' | string;
  processing_stage: string;
  page_count: number;
  processed_pages: number;
  chunk_count: number;
  is_queued?: boolean;
  error_message?: string | null;
}

export interface DocumentPage {
  page_number: number;
  text: string;
  char_count: number;
}

export interface DocumentChunk {
  id: string;
  document_id: string;
  chunk_index: number;
  page_number: number;
  content: string;
  token_count: number;
  char_start: number;
  char_end: number;
  qdrant_point_id: string;
}

export interface DocumentDetail extends DocumentItem {
  pages: DocumentPage[];
  chunks?: DocumentChunk[];
}

export interface CitationItem {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  snippet: string;
  score: number;
  char_start?: number;
  char_end?: number;
}

export interface ChatMessageItem {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  citations?: CitationItem[];
  latency_ms?: number;
  tokens_used?: number;
  created_at?: string;
}

export interface ConversationItem {
  id: string;
  workspace_id: string;
  user_id?: string;
  title: string;
  ai_mode: 'offline' | 'online' | 'auto';
  selected_model: string;
  language?: string;
  performance_mode?: string;
  message_count?: number;
  created_at?: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationItem {
  messages: ChatMessageItem[];
}

export interface PagePreviewResponse {
  document_id: string;
  title: string;
  file_name: string;
  file_type: string;
  page_number: number;
  total_pages: number;
  text: string;
  chunks: DocumentChunk[];
}

export interface OllamaStatus {
  is_available: boolean;
  base_url: string;
  default_model: string;
  models: string[];
  target_model_installed: boolean;
  error?: string | null;
}

export interface GeminiStatus {
  provider: string;
  is_configured: boolean;
  model: string;
  privacy_notice: string;
  error?: string | null;
}

export interface SystemStatus {
  application: {
    name: string;
    version: string;
    environment: string;
    debug: boolean;
    default_ai_mode: string;
    default_language?: string;
    default_performance_mode?: string;
  };
  offline_ai: {
    provider: string;
    model: string;
    base_url: string;
    is_reachable: boolean;
    target_model_installed?: boolean;
    installed_models?: string[];
    error?: string | null;
    cpu_threads: number;
    context_window: number;
    keep_alive?: string;
  };
  online_ai: {
    provider: string;
    model: string;
    is_configured: boolean;
    note: string;
  };
  embeddings: {
    model: string;
    device: string;
    batch_size: number;
    is_loaded?: boolean;
    dimension?: number;
  };
  vector_database: {
    engine: string;
    mode: string;
    storage_path: string;
    collection: string;
    is_healthy?: boolean;
    total_vectors?: number;
    error?: string | null;
  };
  database: {
    url_type: string;
    is_healthy?: boolean;
    error?: string | null;
  };
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface SearchResultItem {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  content: string;
  score: number;
  token_count: number;
  dense_score?: number | null;
  bm25_score?: number | null;
  hybrid_score?: number | null;
  rerank_score?: number | null;
  point_id?: string;
  char_start?: number;
  char_end?: number;
}

export interface SearchResponse {
  query: string;
  workspace_id: string;
  search_mode?: 'hybrid' | 'dense' | 'sparse';
  total_results: number;
  elapsed_ms: number;
  results: SearchResultItem[];
}

export interface SearchCountResponse {
  workspace_id: string;
  indexed_vectors: number;
  collection: string;
  dimension: number;
}

export interface SentenceEvaluation {
  sentence: string;
  is_grounded: boolean;
  overlap_ratio: number;
  reason: string;
}

export interface EvaluationResult {
  groundedness_score: number;
  retrieval_relevance_score: number;
  citation_accuracy_score: number;
  overall_score: number;
  verdict: string;
  sentence_breakdown: SentenceEvaluation[];
  hallucination_warnings: string[];
  retrieved_chunks_count: number;
  citations_count: number;
}

export interface SystemProfileResponse {
  total_ram_gb: number;
  used_ram_gb: number;
  free_ram_gb: number;
  ram_usage_percent: number;
  process_memory_rss_mb: number;
  hardware_envelope: string;
  envelope_status: string;
  active_models: Record<string, string>;
}

export type LanguagePreference = 'hinglish' | 'english' | 'hindi' | 'auto';
export type PerformanceMode = 'fast' | 'balanced' | 'detailed';
export type ResponseLength = 'short' | 'medium' | 'detailed';

export interface UserPreferences {
  aiMode: 'offline' | 'online' | 'auto';
  language: LanguagePreference;
  performanceMode: PerformanceMode;
  responseStyle: string;
  responseLength: ResponseLength;
  temperature: number;
  topK: number;
  ollamaModel: string;
  geminiModel: string;
}
