from datetime import datetime
from typing import List, Optional, Any, Dict, Literal
from pydantic import BaseModel, Field, ConfigDict


class CitationItem(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    snippet: str
    score: float
    char_start: Optional[int] = None
    char_end: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class ChatMessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    citations: Optional[List[CitationItem]] = []
    latency_ms: int = 0
    tokens_used: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationCreate(BaseModel):
    workspace_id: str
    title: Optional[str] = "New Conversation"
    ai_mode: Optional[str] = "offline"
    selected_model: Optional[str] = "qwen2.5:3b"
    language: Optional[str] = "hinglish"
    performance_mode: Optional[str] = "balanced"


class ConversationResponse(BaseModel):
    id: str
    workspace_id: str
    user_id: str
    title: str
    ai_mode: str
    selected_model: str
    language: Optional[str] = "hinglish"
    performance_mode: Optional[str] = "balanced"
    message_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationDetailResponse(ConversationResponse):
    messages: List[ChatMessageResponse] = []


class ChatQueryRequest(BaseModel):
    conversation_id: str
    workspace_id: str
    query: str = Field(..., min_length=1, description="User question or prompt")
    document_ids: Optional[List[str]] = Field(None, description="Optional document IDs to scope search")
    ai_mode: Optional[str] = Field("offline", description="offline, online, or auto")
    model: Optional[str] = Field("qwen2.5:3b", description="Model identifier")
    temperature: float = Field(0.3, ge=0.0, le=1.0)
    cloud_privacy_consent: bool = Field(False, description="Explicit user consent to transmit retrieved passages to cloud Gemini API")
    search_mode: Optional[str] = Field("hybrid", description="hybrid, dense, or sparse retrieval")
    enable_rerank: Optional[bool] = Field(None, description="Enable cross-encoder / proximity reranking")
    language: Optional[Literal["hinglish", "english", "hindi", "auto"]] = Field(None, description="Preferred response language")
    response_style: Optional[str] = Field(None, description="Response style (auto, short_answer, detailed_explanation, exam_preparation, revision_notes, step_by_step, interview_preparation, summary, mcqs, qa, coding_explanation)")
    response_length: Optional[Literal["short", "medium", "detailed"]] = Field(None, description="Desired response length")
    performance_mode: Optional[Literal["fast", "balanced", "detailed"]] = Field(None, description="Performance profile (fast, balanced, detailed)")
    request_id: Optional[str] = Field(None, description="Optional client-generated ID for cancellation")


class ChatQueryResponse(BaseModel):
    message_id: str
    conversation_id: str
    role: str = "assistant"
    content: str
    citations: List[CitationItem] = []
    latency_ms: int
    tokens_used: int
    ai_mode: str
    model: str
    language: Optional[str] = None
    response_style: Optional[str] = None
    metrics: Optional[Dict[str, Any]] = None


class OllamaStatusResponse(BaseModel):
    is_available: bool
    base_url: str
    default_model: str
    models: List[str] = []
    target_model_installed: bool = False
    error: Optional[str] = None


class GeminiStatusResponse(BaseModel):
    provider: str = "google-gemini"
    is_configured: bool
    model: str
    privacy_notice: str
    error: Optional[str] = None
