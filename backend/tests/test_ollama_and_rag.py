import os
import io
import json
import uuid
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.rag.prompt_builder import prompt_builder
from app.llm.ollama_client import ollama_client, OllamaUnavailableError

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


def test_grounded_prompt_builder_rules():
    """Validates prompt construction, source citation preservation, and anti-hallucination rules."""
    query = "What database is used for storing vectors?"
    chunks = [
        {
            "chunk_id": "c1",
            "document_name": "system_design.pdf",
            "page_number": 4,
            "content": "Qdrant is selected as the vector store due to its persistent local disk mode.",
            "score": 0.89
        }
    ]
    history = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hello! I am DocMind AI. How can I assist you with your documents?"}
    ]

    system_prompt, user_prompt = prompt_builder.build_prompt(
        query=query,
        retrieved_chunks=chunks,
        chat_history=history
    )

    # Assertions
    assert "DocMind AI" in system_prompt
    assert "Answer ONLY based on the facts" in system_prompt
    assert "system_design.pdf, Page 4" in user_prompt
    assert "Qdrant is selected" in user_prompt
    assert "CONVERSATION HISTORY:" in user_prompt
    assert "USER QUESTION: What database is used" in user_prompt


def test_ollama_client_offline_graceful_handling():
    """Verifies that ollama_client handles unavailable local daemon gracefully without crashing."""
    health = ollama_client.check_health()
    assert "is_available" in health
    assert "default_model" in health
    assert health["default_model"] == "qwen2.5:3b"

    # API health endpoint
    res = client.get("/api/v1/chat/ollama/status")
    assert res.status_code == 200
    data = res.json()
    assert "is_available" in data
    assert data["default_model"] == "qwen2.5:3b"


def test_conversation_management_crud():
    """Tests creating, listing, retrieving with history, and deleting conversations."""
    # 1. Register & login
    user_email = f"chat_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Chat User",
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
    create_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "Architecture Q&A",
        "ai_mode": "offline"
    }, headers=headers)
    assert create_res.status_code == 201
    conv = create_res.json()
    conv_id = conv["id"]
    assert conv["title"] == "Architecture Q&A"
    assert conv["ai_mode"] == "offline"

    # 3. List conversations
    list_res = client.get(f"/api/v1/chat/conversations?workspace_id={ws_id}", headers=headers)
    assert list_res.status_code == 200
    conv_list = list_res.json()
    assert len(conv_list) >= 1
    assert any(c["id"] == conv_id for c in conv_list)

    # 4. Get conversation details
    detail_res = client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == conv_id
    assert isinstance(detail_res.json()["messages"], list)

    # 5. Delete conversation
    del_res = client.delete(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["id"] == conv_id

    # 6. Verify deleted
    get_after_del = client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert get_after_del.status_code == 404


def test_rag_query_end_to_end_with_mocked_ollama():
    """End-to-end test of RAG: document upload -> vector ingestion -> question answering -> citations."""
    # 1. Register & login
    user_email = f"rag_tester_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "RAG Tester",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload document into workspace
    doc_text = (
        "DocMind AI Offline Core.\n"
        "The offline LLM runs locally through Ollama with qwen2.5:3b.\n"
        "CPU inference is configured with 4 threads and 4096 context window.\n"
        "\f"
        "Page 2 Details.\n"
        "Local embeddings use multilingual-e5-small with 384 dimensions."
    )
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        headers=headers,
        files={"file": ("offline_guide.txt", io.BytesIO(doc_text.encode("utf-8")), "text/plain")}
    )
    assert upload_res.status_code == 201

    # 3. Create conversation
    conv_res = client.post("/api/v1/chat/conversations", json={
        "workspace_id": ws_id,
        "title": "New Conversation",
        "ai_mode": "offline"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    # 4. Mock Ollama generation
    mock_ollama_response = {
        "text": "DocMind AI runs locally through Ollama with qwen2.5:3b using 4 CPU threads and 4096 context window [offline_guide.txt, Page 1].",
        "eval_count": 32,
        "prompt_eval_count": 120,
        "total_duration_ms": 450.0
    }

    with patch("app.services.rag_service.ollama_client.generate", return_value=mock_ollama_response):
        query_payload = {
            "conversation_id": conv_id,
            "workspace_id": ws_id,
            "query": "How does DocMind AI run locally on CPU?",
            "temperature": 0.2
        }
        res = client.post("/api/v1/chat/query", json=query_payload, headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["role"] == "assistant"
        assert "Ollama with qwen2.5:3b" in data["content"]
        assert len(data["citations"]) >= 1
        top_citation = data["citations"][0]
        assert top_citation["document_name"] == "offline_guide.txt"
        assert top_citation["page_number"] == 1
        assert top_citation["score"] > 0.6

    # 5. Verify conversation title updated from query
    conv_check = client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert conv_check.status_code == 200
    assert "How does DocMind" in conv_check.json()["title"]
    assert len(conv_check.json()["messages"]) == 2  # 1 user + 1 assistant


def test_rag_streaming_endpoint_with_mock():
    """Tests Server-Sent Events (SSE) streaming endpoint."""
    user_email = f"stream_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Stream User",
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
        "title": "Stream Chat"
    }, headers=headers)
    conv_id = conv_res.json()["id"]

    async def mock_token_stream(*args, **kwargs):
        tokens = ["DocMind ", "AI ", "streams ", "tokens ", "in ", "real-time."]
        for t in tokens:
            yield t

    with patch("app.services.rag_service.ollama_client.generate_stream", side_effect=mock_token_stream):
        stream_payload = {
            "conversation_id": conv_id,
            "workspace_id": ws_id,
            "query": "Is streaming supported?"
        }
        res = client.post("/api/v1/chat/stream", json=stream_payload, headers=headers)
        assert res.status_code == 200
        assert "text/event-stream" in res.headers["content-type"]
        body_text = res.text
        assert "event: citations" in body_text
        assert "event: token" in body_text
        assert "event: done" in body_text
        assert "streams" in body_text
