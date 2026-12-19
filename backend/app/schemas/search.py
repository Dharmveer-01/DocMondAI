from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Search query string")
    workspace_id: str = Field(..., description="Target workspace ID for vector retrieval")
    document_ids: Optional[List[str]] = Field(None, description="Optional document IDs to filter by")
    top_k: int = Field(5, ge=1, le=50, description="Maximum number of chunks to retrieve")
    min_score: float = Field(0.0, ge=0.0, le=1.0, description="Minimum similarity score threshold")
    search_mode: Literal["hybrid", "dense", "sparse"] = Field("dense", description="Retrieval mode: dense vector (default for /semantic), hybrid RRF, or sparse BM25")
    enable_rerank: Optional[bool] = Field(None, description="Enable cross-encoder / proximity reranking")


class SearchResultItem(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    content: str
    score: float
    token_count: int
    dense_score: Optional[float] = None
    bm25_score: Optional[float] = None
    hybrid_score: Optional[float] = None
    rerank_score: Optional[float] = None
    point_id: Optional[str] = None
    char_start: Optional[int] = None
    char_end: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class SearchResponse(BaseModel):
    query: str
    workspace_id: str
    search_mode: str = "hybrid"
    total_results: int
    elapsed_ms: float
    results: List[SearchResultItem]
