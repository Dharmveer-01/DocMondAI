import io
import uuid
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.llm.gemini_client import gemini_client, GeminiUnavailableError

# In-memory SQLite DB for tests
TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
Base.metadata.create_all(bind=engine)
client = TestClient(app)


def test_gemini_client_privacy_health_check():
    """Verifies that Gemini status endpoint displays proper configuration and privacy notices."""
    res = client.get("/api/v1/chat/gemini/status")
    assert res.status_code == 200
    data = res.json()
    assert data["provider"] == "google-gemini"
    assert "privacy_notice" in data
    assert "explicit user consent" in data["privacy_notice"]


def test_cloud_privacy_consent_barrier_rejection():
    """Verifies that Online mode is strictly rejected with 403 Forbidden if explicit consent is omitted."""
    # 1. Register & login
    user_email = f"privacy_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Privacy Conscious User",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create conversation
    conv_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "Cloud Privacy Test",
        "ai_mode": "online"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    # 3. Query with online mode WITHOUT cloud_privacy_consent (defaults to False)
    payload_no_consent = {
        "conversation_id": conv_id,
        "workspace_id": ws_id,
        "query": "Can you summarize my private documents?",
        "ai_mode": "online",
        "cloud_privacy_consent": False
    }
    res = client.post("/api/v1/chat/query", json=payload_no_consent, headers=headers)
    assert res.status_code == 403
    assert "Cloud Privacy Consent Required" in res.json()["detail"]


def test_online_mode_with_explicit_consent_and_mocked_gemini():
    """Verifies that Online mode succeeds when user explicitly provides cloud privacy consent."""
    # 1. Register & login
    user_email = f"gemini_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Gemini User",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload document
    doc_text = "DocMind AI Cloud Architecture.\nGemini operates via the official Google Gen AI SDK."
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        headers=headers,
        files={"file": ("cloud_doc.txt", io.BytesIO(doc_text.encode("utf-8")), "text/plain")}
    )
    assert upload_res.status_code == 201

    # 3. Create conversation
    conv_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "Online Gemini Chat",
        "ai_mode": "online"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    mock_gemini_response = {
        "text": "Based on cloud_doc.txt, Gemini operates via the official Google Gen AI SDK.",
        "model": "gemini-2.5-flash",
        "eval_count": 18,
        "prompt_eval_count": 80,
        "total_duration_ms": 320.0
    }

    with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-gemini-key"}):
        with patch.object(gemini_client, "_api_key", "fake-gemini-key"):
            with patch("app.services.rag_service.gemini_client.generate", return_value=mock_gemini_response):
                payload_with_consent = {
                    "conversation_id": conv_id,
                    "workspace_id": ws_id,
                    "query": "How does Gemini operate in DocMind AI?",
                    "ai_mode": "online",
                    "cloud_privacy_consent": True
                }
                res = client.post("/api/v1/chat/query", json=payload_with_consent, headers=headers)
                assert res.status_code == 200
                data = res.json()
                assert data["ai_mode"] == "online"
                assert "Google Gen AI SDK" in data["content"]
                assert len(data["citations"]) >= 1


def test_auto_mode_intelligent_fallback():
    """Verifies that Auto Mode uses Ollama locally when available, or falls back to Gemini if consent is granted."""
    user_email = f"auto_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Auto User",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    conv_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "Auto Chat",
        "ai_mode": "auto"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    # Scenario 1: Ollama is available -> uses Ollama
    mock_ollama_resp = {
        "text": "Answer generated locally via Ollama.",
        "eval_count": 10,
        "prompt_eval_count": 50,
        "total_duration_ms": 200.0
    }
    with patch("app.services.rag_service.ollama_client.check_health", return_value={"is_available": True}):
        with patch("app.services.rag_service.ollama_client.generate", return_value=mock_ollama_resp):
            res = client.post("/api/v1/chat/query", json={
                "conversation_id": conv_id,
                "workspace_id": ws_id,
                "query": "Local test",
                "ai_mode": "auto",
                "cloud_privacy_consent": False
            }, headers=headers)
            assert res.status_code == 200
            assert res.json()["ai_mode"] == "auto (local)"

    # Scenario 2: Ollama is DOWN and consent is NOT granted -> stops with 503 error
    with patch("app.services.rag_service.ollama_client.check_health", return_value={"is_available": False}):
        res_blocked = client.post("/api/v1/chat/query", json={
            "conversation_id": conv_id,
            "workspace_id": ws_id,
            "query": "Fallback without consent",
            "ai_mode": "auto",
            "cloud_privacy_consent": False
        }, headers=headers)
        assert res_blocked.status_code == 503
        assert "cloud privacy consent" in res_blocked.json()["detail"]


def test_streaming_cloud_privacy_consent_rejection():
    """Verifies that streaming queries also reject online mode when consent is missing."""
    user_email = f"stream_priv_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Stream Priv",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    conv_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "Stream Priv Chat"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    res = client.post("/api/v1/chat/stream", json={
        "conversation_id": conv_id,
        "workspace_id": ws_id,
        "query": "Stream test",
        "ai_mode": "online",
        "cloud_privacy_consent": False
    }, headers=headers)

    assert res.status_code == 200
    assert "event: error" in res.text
    assert "Cloud Privacy Consent Required" in res.text
