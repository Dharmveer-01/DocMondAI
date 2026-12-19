import os
import time
import threading
import logging
from collections import OrderedDict
from typing import List, Optional
import torch
from sentence_transformers import SentenceTransformer
from app.core.config import settings

logger = logging.getLogger("docmind.embeddings")


class EmbeddingManager:
    """Manages local multilingual embedding generation using intfloat/multilingual-e5-small.

    Loads the model once per process with thread safety, uses torch.inference_mode(),
    caches query embeddings safely, and respects CPU thread budgets.
    """

    _instance: Optional["EmbeddingManager"] = None
    _model: Optional[SentenceTransformer] = None
    _load_lock = threading.Lock()
    _query_cache: OrderedDict = OrderedDict()
    _cache_lock = threading.Lock()
    _max_query_cache = 256

    def __new__(cls) -> "EmbeddingManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _get_model(self) -> SentenceTransformer:
        """Thread-safe lazy loader that initializes and caches SentenceTransformer on CPU."""
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    t0 = time.perf_counter()
                    cache_dir = os.path.abspath(settings.MODEL_CACHE_DIR)
                    os.makedirs(cache_dir, exist_ok=True)
                    try:
                        torch.set_num_threads(settings.EMBEDDING_CPU_THREADS)
                    except Exception:
                        pass

                    logger.info(
                        "Loading local embedding model '%s' from cache: %s (Device: %s)...",
                        settings.EMBEDDING_MODEL_NAME,
                        cache_dir,
                        settings.EMBEDDING_DEVICE,
                    )
                    model = SentenceTransformer(
                        model_name_or_path=settings.EMBEDDING_MODEL_NAME,
                        cache_folder=cache_dir,
                        device=settings.EMBEDDING_DEVICE,
                    )
                    model.eval()
                    self._model = model
                    logger.info(
                        "Local embedding model '%s' loaded in %.2fs.",
                        settings.EMBEDDING_MODEL_NAME,
                        time.perf_counter() - t0,
                    )
        return self._model

    def warmup(self) -> None:
        """Preloads the embedding model into memory at startup."""
        self._get_model()

    @property
    def dimension(self) -> int:
        """Embedding vector dimension (384 for multilingual-e5-small)."""
        return 384

    @property
    def is_loaded(self) -> bool:
        """Checks if the embedding model is already loaded in memory."""
        return self._model is not None

    def embed_documents(self, texts: List[str], batch_size: Optional[int] = None) -> List[List[float]]:
        """Generates normalized embeddings for document passage chunks using 'passage: ' prefix."""
        if not texts:
            return []

        model = self._get_model()
        bs = batch_size or settings.EMBEDDING_BATCH_SIZE

        # E5 model requires 'passage: ' prefix for document text
        prefixed_texts = [f"passage: {t.strip()}" for t in texts]

        with torch.inference_mode():
            embeddings = model.encode(
                prefixed_texts,
                batch_size=bs,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )

        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        """Generates (or retrieves cached) normalized embedding vector for a search query using 'query: ' prefix."""
        clean_q = query.strip()
        with self._cache_lock:
            cached = self._query_cache.get(clean_q)
            if cached is not None:
                self._query_cache.move_to_end(clean_q)
                return list(cached)

        model = self._get_model()
        prefixed_query = f"query: {clean_q}"

        with torch.inference_mode():
            embedding = model.encode(
                [prefixed_query],
                normalize_embeddings=True,
                convert_to_numpy=True,
            )

        vec = embedding[0].tolist()
        with self._cache_lock:
            self._query_cache[clean_q] = vec
            if len(self._query_cache) > self._max_query_cache:
                self._query_cache.popitem(last=False)

        return list(vec)


# Global singleton instance
embedding_manager = EmbeddingManager()
