import time
import logging
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.models.user import User
from app.schemas.search import SearchRequest, SearchResponse, SearchResultItem
from app.services.document_service import check_workspace_access
from app.embeddings.manager import embedding_manager
from app.vectorstore.qdrant_store import qdrant_store
from app.rag.hybrid_retriever import hybrid_retriever

logger = logging.getLogger("docmind.search")

router = APIRouter()


@router.post("/semantic", response_model=SearchResponse)
def semantic_search(
    request: SearchRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> SearchResponse:
    """Executes hybrid retrieval (Dense Vector + Sparse BM25 via Reciprocal Rank Fusion)

    or standalone dense / sparse retrieval with workspace isolation and optional reranking.
    """
    # 1. Enforce workspace access control
    check_workspace_access(request.workspace_id, current_user.id, db)

    start_time = time.perf_counter()

    # 2. Retrieve chunks through hybrid orchestrator
    hits = hybrid_retriever.retrieve(
        workspace_id=request.workspace_id,
        query=request.query,
        document_ids=request.document_ids,
        top_k=request.top_k,
        search_mode=request.search_mode,
        min_score=request.min_score,
        enable_rerank=request.enable_rerank,
        db=db
    )

    # 3. Format search result items
    results: List[SearchResultItem] = []
    for hit in hits:
        results.append(
            SearchResultItem(
                chunk_id=hit["chunk_id"],
                document_id=hit["document_id"],
                document_name=hit.get("document_name", "Document"),
                page_number=hit["page_number"],
                content=hit["content"],
                score=round(float(hit.get("score", 0.0)), 4),
                token_count=hit.get("token_count", 0),
                dense_score=hit.get("dense_score"),
                bm25_score=hit.get("bm25_score"),
                hybrid_score=hit.get("hybrid_score"),
                rerank_score=hit.get("rerank_score"),
                point_id=hit.get("point_id"),
                char_start=hit.get("char_start"),
                char_end=hit.get("char_end")
            )
        )

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    logger.info(
        "Search [mode=%s, rerank=%s] query '%s' in workspace '%s' returned %d chunks in %.1fms.",
        request.search_mode,
        request.enable_rerank,
        request.query[:50],
        request.workspace_id,
        len(results),
        elapsed_ms
    )

    return SearchResponse(
        query=request.query,
        workspace_id=request.workspace_id,
        search_mode=request.search_mode,
        total_results=len(results),
        elapsed_ms=elapsed_ms,
        results=results
    )


@router.get("/count")
def get_vector_count(
    workspace_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Returns the total number of vector embeddings indexed in Qdrant for a workspace."""
    check_workspace_access(workspace_id, current_user.id, db)
    count = qdrant_store.count_vectors(workspace_id=workspace_id)
    return {
        "workspace_id": workspace_id,
        "indexed_vectors": count,
        "collection": qdrant_store.collection_name,
        "dimension": embedding_manager.dimension
    }
