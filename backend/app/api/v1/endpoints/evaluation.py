import os
import time
import logging
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.core.config import settings
from app.models.user import User
from app.evaluation.evaluator import rag_evaluator, EvaluationResult
from app.rag.hybrid_retriever import hybrid_retriever
from app.services.document_service import check_workspace_access

logger = logging.getLogger("docmind.evaluation.api")

router = APIRouter()


class EvaluationRequest(BaseModel):
    query: str = Field(..., min_length=1, description="User prompt or question")
    response_text: str = Field(..., min_length=1, description="LLM generated answer to evaluate")
    workspace_id: Optional[str] = Field(None, description="Optional workspace ID to retrieve chunks if not supplied")
    retrieved_chunks: Optional[List[Dict[str, Any]]] = Field(None, description="Retrieved context chunks")
    citations: Optional[List[Dict[str, Any]]] = Field(None, description="Citations attached to response")


class SystemProfileResponse(BaseModel):
    total_ram_gb: float
    used_ram_gb: float
    free_ram_gb: float
    ram_usage_percent: float
    process_memory_rss_mb: float
    hardware_envelope: str
    envelope_status: str
    active_models: Dict[str, Any]


@router.post("/evaluate", response_model=EvaluationResult)
def evaluate_rag_output(
    request: EvaluationRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> EvaluationResult:
    """Evaluates an answer for groundedness, context relevance, and citation accuracy.

    If chunks are not supplied but workspace_id is provided, automatically retrieves context.
    """
    chunks = request.retrieved_chunks or []

    # If chunks not supplied, retrieve from workspace
    if not chunks and request.workspace_id:
        check_workspace_access(request.workspace_id, current_user.id, db)
        chunks = hybrid_retriever.retrieve(
            workspace_id=request.workspace_id,
            query=request.query,
            top_k=5,
            db=db
        )

    result = rag_evaluator.evaluate(
        query=request.query,
        response_text=request.response_text,
        retrieved_chunks=chunks,
        citations=request.citations
    )

    logger.info(
        "Evaluated RAG query '%s': score=%.1f (%s, groundedness=%.2f, relevance=%.2f).",
        request.query[:45],
        result.overall_score,
        result.verdict,
        result.groundedness_score,
        result.retrieval_relevance_score
    )
    return result


@router.get("/system-profile", response_model=SystemProfileResponse)
def get_system_profile(
    current_user: User = Depends(get_current_active_user)
) -> SystemProfileResponse:
    """Profiles system memory and verifies compliance with the 16 GB RAM CPU laptop envelope."""
    import psutil

    vm = psutil.virtual_memory()
    total_gb = round(vm.total / (1024 ** 3), 2)
    used_gb = round(vm.used / (1024 ** 3), 2)
    free_gb = round(vm.available / (1024 ** 3), 2)
    percent = round(vm.percent, 1)

    proc = psutil.Process(os.getpid())
    proc_rss_mb = round(proc.memory_info().rss / (1024 ** 2), 1)

    # 16 GB envelope check
    if total_gb <= 17.0 and percent < 85.0:
        envelope_status = "Optimal — 16 GB RAM Envelope Satisfied"
    elif percent >= 85.0:
        envelope_status = "High Memory Pressure Warning"
    else:
        envelope_status = "Optimal"

    return SystemProfileResponse(
        total_ram_gb=total_gb,
        used_ram_gb=used_gb,
        free_ram_gb=free_gb,
        ram_usage_percent=percent,
        process_memory_rss_mb=proc_rss_mb,
        hardware_envelope="16 GB RAM / CPU-only inference",
        envelope_status=envelope_status,
        active_models={
            "embedding": f"{settings.EMBEDDING_MODEL_NAME} (384-dim, ~130 MB RAM)",
            "vector_store": f"Qdrant {settings.QDRANT_MODE} mode (zero Docker RAM overhead)",
            "offline_llm": f"Ollama {settings.OLLAMA_MODEL} (quantized, {settings.OLLAMA_NUM_THREADS} CPU threads)"
        }
    )
