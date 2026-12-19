import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.evaluation.evaluator import rag_evaluator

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


def test_rag_evaluator_grounded_answer():
    """Validates that answers faithful to retrieved context receive high groundedness scores."""
    query = "What models and hardware does DocMind AI use?"
    context = [
        {
            "content": "DocMind AI runs locally on CPU using qwen2.5:3b with 4 threads and multilingual-e5-small embeddings.",
            "dense_score": 0.88
        }
    ]
    grounded_response = (
        "DocMind AI runs locally on CPU using qwen2.5:3b with 4 threads. "
        "It also uses multilingual-e5-small embeddings for semantic search."
    )
    citations = [
        {"snippet": "DocMind AI runs locally on CPU", "page_number": 1}
    ]

    result = rag_evaluator.evaluate(
        query=query,
        response_text=grounded_response,
        retrieved_chunks=context,
        citations=citations
    )

    assert result.groundedness_score >= 0.8
    assert result.citation_accuracy_score == 1.0
    assert result.overall_score >= 80.0
    assert len(result.hallucination_warnings) == 0
    assert "Grounded" in result.verdict or "Excellent" in result.verdict


def test_rag_evaluator_hallucinated_answer():
    """Validates that fabricated claims not supported by context are flagged as hallucinations."""
    query = "What models does DocMind AI use?"
    context = [
        {
            "content": "DocMind AI uses qwen2.5:3b locally on CPU.",
            "dense_score": 0.80
        }
    ]
    hallucinated_response = (
        "DocMind AI runs on an NVIDIA H100 GPU cluster with Llama-3-70B. "
        "It sends all private documents to third party foreign data centers continuously."
    )

    result = rag_evaluator.evaluate(
        query=query,
        response_text=hallucinated_response,
        retrieved_chunks=context,
        citations=[]
    )

    assert result.groundedness_score < 0.5
    assert len(result.hallucination_warnings) >= 1
    assert "Hallucination" in result.verdict or "Risk" in result.verdict or result.overall_score < 60.0


def test_rag_evaluator_citation_verification():
    """Validates citation accuracy scoring for genuine versus invalid cited snippets."""
    query = "Test query"
    context = [
        {"content": "Quantum algorithms achieve quadratic speedup for unstructured database search.", "dense_score": 0.90}
    ]
    response = "Quantum algorithms achieve quadratic speedup for search."

    valid_cits = [{"snippet": "quadratic speedup for unstructured database", "page_number": 3}]
    invalid_cits = [{"snippet": "superconducting circuits fabricated at 10 millikelvin", "page_number": 0}]

    res_valid = rag_evaluator.evaluate(query, response, context, valid_cits)
    assert res_valid.citation_accuracy_score == 1.0

    res_invalid = rag_evaluator.evaluate(query, response, context, invalid_cits)
    assert res_invalid.citation_accuracy_score == 0.0


def test_evaluation_api_endpoint():
    """Verifies the /api/v1/evaluation/evaluate endpoint end-to-end with authentication."""
    # Register & login
    email = f"eval_{uuid.uuid4().hex[:6]}@docmind.ai"
    client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Eval Tester"
    })
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "query": "How is memory managed?",
        "response_text": "Memory is bounded within a 16 GB envelope using CPU quantization.",
        "retrieved_chunks": [
            {"content": "Memory is bounded within a 16 GB envelope using CPU quantization.", "dense_score": 0.85}
        ],
        "citations": [
            {"snippet": "Memory is bounded within a 16 GB envelope", "page_number": 1}
        ]
    }

    res = client.post("/api/v1/evaluation/evaluate", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["groundedness_score"] >= 0.8
    assert data["overall_score"] >= 80.0
    assert "verdict" in data
    assert len(data["sentence_breakdown"]) >= 1


def test_system_profile_and_memory_envelope():
    """Verifies that the system-profile endpoint returns RAM metrics and verifies the 16 GB envelope."""
    email = f"prof_{uuid.uuid4().hex[:6]}@docmind.ai"
    client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Profile Tester"
    })
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get("/api/v1/evaluation/system-profile", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total_ram_gb"] > 0
    assert data["used_ram_gb"] > 0
    assert data["process_memory_rss_mb"] > 0
    assert "16 GB" in data["hardware_envelope"]
    assert "Optimal" in data["envelope_status"] or "Warning" in data["envelope_status"]
    assert "embedding" in data["active_models"]
