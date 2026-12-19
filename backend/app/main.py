import asyncio
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1.router import api_router
from app.database.session import init_db
from app.embeddings.manager import embedding_manager
from app.llm.ollama_client import ollama_client
from app.services import document_service  # noqa: F401 (binds indexing_queue processor)
from app.services.indexing_queue import indexing_queue

logging.basicConfig(
    level=logging.INFO if settings.DEBUG else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("docmind")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup tasks
    logger.info("Initializing %s backend services...", settings.APP_NAME)
    logger.info("Default AI Mode: %s | Default Language: %s", settings.DEFAULT_AI_MODE, settings.DEFAULT_LANGUAGE)
    logger.info("Vector DB Mode: %s (%s)", settings.QDRANT_MODE, settings.QDRANT_PATH)

    init_db()

    if settings.APP_ENV != "test":
        try:
            indexing_queue.recover_interrupted_jobs()
        except Exception as exc:
            logger.warning("Interrupted indexing job recovery warning: %s", exc)

    # Warm up local embedding model once per process (in background thread so boot is instant)
    warmup_tasks = []
    if settings.WARMUP_EMBEDDING_ON_STARTUP and settings.APP_ENV != "test":
        warmup_tasks.append(asyncio.create_task(asyncio.to_thread(embedding_manager.warmup)))

    if settings.WARMUP_OLLAMA_ON_STARTUP and settings.APP_ENV != "test":
        warmup_tasks.append(asyncio.create_task(ollama_client.warmup()))

    yield

    # Shutdown tasks
    indexing_queue.shutdown()
    for t in warmup_tasks:
        if not t.done():
            t.cancel()
    await ollama_client.close()
    logger.info("Shutting down %s backend gracefully...", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    description="Your Private AI Knowledge Assistant — Offline-First RAG Platform",
    version="1.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Router
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "docs": "/docs",
        "health": f"{settings.API_V1_PREFIX}/health",
        "status": f"{settings.API_V1_PREFIX}/system/status",
        "mode": settings.DEFAULT_AI_MODE,
        "language": settings.DEFAULT_LANGUAGE,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=settings.DEBUG,
    )
