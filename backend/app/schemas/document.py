from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class DocumentPageResponse(BaseModel):
    page_number: int
    text: str
    char_count: int

    model_config = ConfigDict(from_attributes=True)


class DocumentChunkResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    page_number: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    qdrant_point_id: str

    model_config = ConfigDict(from_attributes=True)


class DocumentResponse(BaseModel):
    id: str
    workspace_id: str
    uploader_id: str
    title: str
    file_name: str
    file_type: str
    file_size: int
    file_hash: Optional[str] = None
    page_count: int
    processed_pages: int = 0
    chunk_count: int
    status: str
    processing_stage: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentDetailResponse(DocumentResponse):
    pages: List[DocumentPageResponse] = []
    chunks: List[DocumentChunkResponse] = []


class DocumentUploadResponse(BaseModel):
    message: str
    document: DocumentResponse


class DocumentEmbedResponse(BaseModel):
    message: str
    document_id: str
    chunks_embedded: int
    embedding_dimension: int
    embedding_model: str
    elapsed_seconds: float
