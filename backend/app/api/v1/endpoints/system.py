import asyncio
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.core.config import settings
from app.core.metrics import metrics_collector
from app.embeddings.manager import embedding_manager
from app.llm.ollama_client import ollama_client
from app.llm.gemini_client import gemini_client
from app.models.user import User
from app.vectorstore.qdrant_store import qdrant_store

router = APIRouter()


@router.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint to verify backend service responsiveness."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "version": "1.1.0",
    }


@router.get("/status", tags=["System"])
async def system_status(db: Session = Depends(get_db)):
    """Returns truthful runtime status of Ollama, model availability, embeddings, Qdrant, and SQLite/PostgreSQL."""
    ollama_health = await asyncio.to_thread(ollama_client.check_health)
    gemini_health = gemini_client.check_health()

    # Verify relational database connectivity
    db_healthy = False
    db_error = None
    try:
        db.execute(text("SELECT 1"))
        db_healthy = True
    except Exception as e:
        db_error = str(e)

    # Verify Qdrant vector DB status
    qdrant_healthy = False
    qdrant_total_vectors = 0
    qdrant_error = None
    try:
        qdrant_total_vectors = await asyncio.to_thread(qdrant_store.count_vectors)
        qdrant_healthy = True
    except Exception as e:
        qdrant_error = str(e)

    return {
        "application": {
            "name": settings.APP_NAME,
            "version": "1.1.0",
            "environment": settings.APP_ENV,
            "debug": settings.DEBUG,
            "default_ai_mode": settings.DEFAULT_AI_MODE,
            "default_language": settings.DEFAULT_LANGUAGE,
            "default_performance_mode": settings.DEFAULT_PERFORMANCE_MODE,
        },
        "offline_ai": {
            "provider": "Ollama",
            "model": settings.OLLAMA_MODEL,
            "base_url": settings.OLLAMA_BASE_URL,
            "is_reachable": ollama_health["is_available"],
            "target_model_installed": ollama_health["target_model_installed"],
            "installed_models": ollama_health["models"],
            "error": ollama_health["error"],
            "cpu_threads": settings.OLLAMA_NUM_THREADS,
            "context_window": settings.OLLAMA_CONTEXT_WINDOW,
            "keep_alive": settings.OLLAMA_KEEP_ALIVE,
        },
        "online_ai": {
            "provider": "Google Gemini",
            "model": settings.GEMINI_MODEL,
            "is_configured": gemini_health["is_configured"],
            "note": gemini_health["privacy_notice"],
        },
        "embeddings": {
            "model": settings.EMBEDDING_MODEL_NAME,
            "device": settings.EMBEDDING_DEVICE,
            "batch_size": settings.EMBEDDING_BATCH_SIZE,
            "is_loaded": embedding_manager.is_loaded,
            "dimension": embedding_manager.dimension,
        },
        "vector_database": {
            "engine": "Qdrant",
            "mode": settings.QDRANT_MODE,
            "storage_path": settings.QDRANT_PATH,
            "collection": settings.QDRANT_COLLECTION_NAME,
            "is_healthy": qdrant_healthy,
            "total_vectors": qdrant_total_vectors,
            "error": qdrant_error,
        },
        "database": {
            "url_type": "sqlite" if "sqlite" in settings.DATABASE_URL else "postgresql",
            "is_healthy": db_healthy,
            "error": db_error,
        },
    }


@router.get("/metrics", tags=["System"])
async def get_performance_metrics(current_user: User = Depends(get_current_active_user)):
    """Returns aggregated RAG latency, throughput, and memory metrics without private document data."""
    return metrics_collector.get_summary()
