import os
from typing import Dict, List, Literal, Optional, Any
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project paths: resolve relative ./storage paths consistently to backend/storage
# so starting from either repo root or backend/ accesses the exact same database and vectors.
_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_APP_DIR = os.path.dirname(_CORE_DIR)
BACKEND_DIR = os.path.dirname(_APP_DIR)
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)


def _resolve_backend_path(path_value: str) -> str:
    """Resolves relative storage paths against BACKEND_DIR for CWD-independent consistency."""
    if not path_value:
        return path_value
    if os.path.isabs(path_value):
        return path_value
    cleaned = path_value.lstrip("./\\")
    return os.path.abspath(os.path.join(BACKEND_DIR, cleaned))


def _resolve_database_url(db_url: str) -> str:
    """Anchors relative SQLite paths to BACKEND_DIR so root and backend/ runs share the same DB."""
    if db_url.startswith("sqlite:///./") or db_url.startswith("sqlite:///.\\"):
        rel_path = db_url[len("sqlite:///./"):]
        abs_path = os.path.abspath(os.path.join(BACKEND_DIR, rel_path)).replace("\\", "/")
        return f"sqlite:///{abs_path}"
    return db_url


PERFORMANCE_PROFILES: Dict[str, Dict[str, Any]] = {
    "fast": {
        "top_k": 3,
        "num_ctx": 3072,  # Keep num_ctx constant across profiles to avoid Ollama KV-cache model reloads
        "num_predict": 256,
        "context_token_budget": 900,
        "enable_rerank": False,
        "max_history_turns": 2,
    },
    "balanced": {
        "top_k": 4,
        "num_ctx": 3072,
        "num_predict": 384,
        "context_token_budget": 1500,
        "enable_rerank": True,
        "max_history_turns": 4,
    },
    "detailed": {
        "top_k": 6,
        "num_ctx": 3072,
        "num_predict": 768,
        "context_token_budget": 2100,
        "enable_rerank": True,
        "max_history_turns": 6,
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(PROJECT_ROOT, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application Core
    APP_NAME: str = "DocMind AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "docmind-super-secret-development-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    ALGORITHM: str = "HS256"

    # Server & CORS
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Database
    DATABASE_URL: str = "sqlite:///./storage/docmind.db"

    # Storage Paths
    STORAGE_DIR: str = "./storage"
    DOCUMENT_STORAGE_DIR: str = "./storage/documents"
    MODEL_CACHE_DIR: str = "./storage/models"

    # Vector Database (Qdrant)
    QDRANT_MODE: Literal["embedded", "server"] = "embedded"
    QDRANT_PATH: str = "./storage/qdrant"
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION_NAME: str = "docmind_knowledge"

    # Embeddings
    EMBEDDING_MODEL_NAME: str = "intfloat/multilingual-e5-small"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_BATCH_SIZE: int = 8
    EMBEDDING_CPU_THREADS: int = 4
    WARMUP_EMBEDDING_ON_STARTUP: bool = True

    # Offline LLM (Ollama) — Hardware-tuned for 16 GB RAM CPU-only Windows laptops
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    OLLAMA_TIMEOUT_SECONDS: int = 120
    OLLAMA_TEMPERATURE: float = 0.3
    OLLAMA_TOP_P: float = 0.9
    OLLAMA_TOP_K: int = 40
    OLLAMA_REPEAT_PENALTY: float = 1.2
    OLLAMA_REPEAT_LAST_N: int = 128
    OLLAMA_NUM_PREDICT: int = 384
    OLLAMA_CONTEXT_WINDOW: int = 3072
    OLLAMA_NUM_THREADS: int = 4
    OLLAMA_KEEP_ALIVE: str = "15m"
    WARMUP_OLLAMA_ON_STARTUP: bool = True

    # Online LLM (Gemini - Optional, explicit consent required)
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Operating Mode & Language Defaults
    DEFAULT_AI_MODE: Literal["offline", "online", "auto"] = "offline"
    DEFAULT_LANGUAGE: Literal["hinglish", "english", "hindi", "auto"] = "hinglish"
    DEFAULT_PERFORMANCE_MODE: Literal["fast", "balanced", "detailed"] = "balanced"

    # RAG Settings (400-token chunks, 60-token overlap, 3-4 final chunks)
    CHUNK_SIZE_TOKENS: int = 400
    CHUNK_OVERLAP_TOKENS: int = 60
    RETRIEVAL_TOP_K: int = 4
    RETRIEVAL_MIN_DENSE_SCORE: float = 0.72
    RETRIEVAL_HIGH_CONFIDENCE_DENSE_SCORE: float = 0.82
    RETRIEVAL_DEDUP_SIMILARITY: float = 0.82
    CONTEXT_TOKEN_BUDGET: int = 1600
    MAX_HISTORY_TURNS: int = 4
    MAX_HISTORY_CHARS: int = 1200
    HYBRID_SEARCH_ENABLED: bool = True
    HYBRID_DENSE_WEIGHT: float = 0.7
    HYBRID_SPARSE_WEIGHT: float = 0.3
    RERANKING_ENABLED: bool = False  # Neural cross-encoder off by default for 16 GB CPU envelope
    LEXICAL_RERANKING_ENABLED: bool = True
    RERANKER_MODEL_NAME: str = "BAAI/bge-reranker-base"

    # Upload, Processing & Storage Limits (Balanced 16 GB RAM CPU defaults)
    MAX_FILE_SIZE_MB: int = 50
    MAX_PDF_PAGES: int = 500
    MAX_FILES_PER_SELECTION: int = 5
    MAX_CONCURRENT_INDEXING_JOBS: int = 1
    PDF_PAGE_BATCH_SIZE: int = 40
    VECTOR_UPSERT_BATCH_SIZE: int = 64
    MAX_EXTRACTED_TEXT_CHARS: int = 5_000_000
    MAX_CHUNKS_PER_DOCUMENT: int = 5000
    MAX_TOTAL_STORAGE_MB: int = 2048
    ALLOWED_UPLOAD_EXTENSIONS: List[str] = ["pdf", "docx", "txt"]

    # Optional Extended Limits (disabled by default until benchmarked)
    EXTENDED_LIMITS_ENABLED: bool = False
    EXTENDED_MAX_FILE_SIZE_MB: int = 100
    EXTENDED_MAX_PDF_PAGES: int = 1000

    @property
    def effective_max_file_size_mb(self) -> int:
        return self.EXTENDED_MAX_FILE_SIZE_MB if self.EXTENDED_LIMITS_ENABLED else self.MAX_FILE_SIZE_MB

    @property
    def effective_max_pdf_pages(self) -> int:
        return self.EXTENDED_MAX_PDF_PAGES if self.EXTENDED_LIMITS_ENABLED else self.MAX_PDF_PAGES

    def get_upload_limits(self) -> Dict[str, Any]:
        return {
            "max_file_size_mb": self.effective_max_file_size_mb,
            "max_file_size_bytes": self.effective_max_file_size_mb * 1024 * 1024,
            "max_pdf_pages": self.effective_max_pdf_pages,
            "max_files_per_selection": self.MAX_FILES_PER_SELECTION,
            "max_concurrent_indexing_jobs": self.MAX_CONCURRENT_INDEXING_JOBS,
            "max_extracted_text_chars": self.MAX_EXTRACTED_TEXT_CHARS,
            "max_chunks_per_document": self.MAX_CHUNKS_PER_DOCUMENT,
            "max_total_storage_mb": self.MAX_TOTAL_STORAGE_MB,
            "allowed_extensions": list(self.ALLOWED_UPLOAD_EXTENSIONS),
            "extended_limits_enabled": self.EXTENDED_LIMITS_ENABLED,
        }

    def model_post_init(self, __context: Any) -> None:
        self.DATABASE_URL = _resolve_database_url(self.DATABASE_URL)
        self.STORAGE_DIR = _resolve_backend_path(self.STORAGE_DIR)
        self.DOCUMENT_STORAGE_DIR = _resolve_backend_path(self.DOCUMENT_STORAGE_DIR)
        self.MODEL_CACHE_DIR = _resolve_backend_path(self.MODEL_CACHE_DIR)
        self.QDRANT_PATH = _resolve_backend_path(self.QDRANT_PATH)

    def get_performance_profile(self, mode: Optional[str] = None) -> Dict[str, Any]:
        key = (mode or self.DEFAULT_PERFORMANCE_MODE or "balanced").lower()
        return dict(PERFORMANCE_PROFILES.get(key, PERFORMANCE_PROFILES["balanced"]))


settings = Settings()
