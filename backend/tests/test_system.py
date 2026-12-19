import pytest
from app.core.config import settings


def test_settings_load():
    assert settings.APP_NAME == "DocMind AI"
    assert settings.DEFAULT_AI_MODE in ["offline", "online", "auto"]
    assert settings.CHUNK_SIZE_TOKENS == 400
    assert settings.CHUNK_OVERLAP_TOKENS == 60
    assert settings.RETRIEVAL_TOP_K == 4
    assert settings.OLLAMA_CONTEXT_WINDOW == 3072
    assert settings.OLLAMA_NUM_THREADS == 4
    assert settings.OLLAMA_KEEP_ALIVE == "15m"
    assert settings.DEFAULT_LANGUAGE == "hinglish"
    assert settings.EMBEDDING_MODEL_NAME == "intfloat/multilingual-e5-small"
    assert settings.OLLAMA_MODEL == "qwen2.5:3b"
