import os
import shutil
import tempfile
import pytest
from qdrant_client import QdrantClient

from app.core.config import settings
from app.vectorstore.qdrant_store import qdrant_store


@pytest.fixture(scope="session", autouse=True)
def isolate_test_storage():
    """Isolates test document uploads and Qdrant vectors from live storage."""
    temp_root = tempfile.mkdtemp(prefix="docmind_test_storage_")
    orig_doc_dir = settings.DOCUMENT_STORAGE_DIR
    orig_qdrant_path = settings.QDRANT_PATH
    orig_client = qdrant_store._client
    orig_env = settings.APP_ENV
    orig_warmup_emb = settings.WARMUP_EMBEDDING_ON_STARTUP
    orig_warmup_oll = settings.WARMUP_OLLAMA_ON_STARTUP

    settings.APP_ENV = "test"
    settings.WARMUP_EMBEDDING_ON_STARTUP = False
    settings.WARMUP_OLLAMA_ON_STARTUP = False
    settings.DOCUMENT_STORAGE_DIR = os.path.join(temp_root, "documents")
    settings.QDRANT_PATH = os.path.join(temp_root, "qdrant")
    os.makedirs(settings.DOCUMENT_STORAGE_DIR, exist_ok=True)
    os.makedirs(settings.QDRANT_PATH, exist_ok=True)

    # Use in-memory Qdrant during automated tests to avoid lock conflicts with running servers
    qdrant_store._client = QdrantClient(":memory:")
    qdrant_store.ensure_collection()

    try:
        yield
    finally:
        try:
            if qdrant_store._client is not None:
                qdrant_store._client.close()
        except Exception:
            pass
        qdrant_store._client = orig_client
        settings.DOCUMENT_STORAGE_DIR = orig_doc_dir
        settings.QDRANT_PATH = orig_qdrant_path
        settings.APP_ENV = orig_env
        settings.WARMUP_EMBEDDING_ON_STARTUP = orig_warmup_emb
        settings.WARMUP_OLLAMA_ON_STARTUP = orig_warmup_oll
        shutil.rmtree(temp_root, ignore_errors=True)
