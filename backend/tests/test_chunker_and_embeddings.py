import os
import math
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.document_processing.extractor import ExtractedPage
from app.document_processing.chunker import (
    split_text_recursive, 
    chunk_extracted_pages, 
    estimate_tokens
)
from app.embeddings.manager import embedding_manager
from tests.test_documents import create_sample_pdf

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


def test_recursive_chunker_english():
    """Verify recursive splitter respects max_chars and overlap."""
    text = (
        "Paragraph one introduces the DocMind AI offline assistant. " * 5 + "\n\n" +
        "Paragraph two covers page-aware chunking and citations. " * 5
    )
    chunks = split_text_recursive(text, max_chars=300, overlap_chars=50)
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c) <= 350  # within margin with separator


def test_recursive_chunker_hindi():
    """Verify recursive splitter handles Hindi danda punctuation."""
    hindi_text = (
        "डॉकमाइंड एआई एक निजी सहायक है। यह दस्तावेजों को सुरक्षित रखता है। " * 6 + "\n\n" +
        "यह ऑफ़लाइन काम करता है। इसमें कोई डेटा लीक नहीं होता है। " * 6
    )
    chunks = split_text_recursive(hindi_text, max_chars=250, overlap_chars=40)
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c) > 0


def test_page_attributed_chunking():
    """Verify that every generated chunk retains its exact 1-indexed source page number."""
    pages = [
        ExtractedPage(page_number=1, text="Page 1 Content. " * 30, char_count=450),
        ExtractedPage(page_number=2, text="Page 2 Content. " * 30, char_count=450),
    ]

    chunks = chunk_extracted_pages(pages, chunk_size_tokens=50, chunk_overlap_tokens=10)
    assert len(chunks) >= 2

    page_1_chunks = [c for c in chunks if c.page_number == 1]
    page_2_chunks = [c for c in chunks if c.page_number == 2]

    assert len(page_1_chunks) > 0
    assert len(page_2_chunks) > 0
    assert page_1_chunks[0].chunk_index == 0
    assert page_2_chunks[0].chunk_index == len(page_1_chunks)


def test_embedding_manager_generation():
    """Verify multilingual-e5 generates normalized 384-dim vectors for English and Hindi."""
    passages = [
        "DocMind AI generates grounded answers strictly from document content.",
        "डॉकमाइंड एआई सटीक पृष्ठ संख्या और संदर्भ प्रदान करता है।"
    ]
    vectors = embedding_manager.embed_documents(passages)
    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert len(vectors[1]) == 384

    # Verify L2 normalization (sum of squares is ~1.0)
    norm = math.sqrt(sum(x * x for x in vectors[0]))
    assert abs(norm - 1.0) < 0.01

    # Test query embedding
    query_vec = embedding_manager.embed_query("What are the payment terms?")
    assert len(query_vec) == 384
    query_norm = math.sqrt(sum(x * x for x in query_vec))
    assert abs(query_norm - 1.0) < 0.01


def test_chunking_and_embedding_api(tmp_path):
    """Test full API pipeline: upload document, verify chunk endpoints, and trigger embedding."""
    # 1. Register & login
    client.post(
        "/api/v1/auth/register",
        json={"email": "chunk.tester@docmind.ai", "password": "Password123!", "full_name": "Chunk Tester"}
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "chunk.tester@docmind.ai", "password": "Password123!"}
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    workspace_id = me_resp.json()["workspaces"][0]["id"]

    # 2. Upload sample PDF
    pdf_path = str(tmp_path / "multi_page.pdf")
    create_sample_pdf(pdf_path)

    with open(pdf_path, "rb") as f:
        upload_resp = client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": workspace_id},
            files={"file": ("multi_page.pdf", f, "application/pdf")},
            headers=headers
        )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document"]["id"]

    # 3. Query chunks endpoint
    chunks_resp = client.get(f"/api/v1/documents/{doc_id}/chunks", headers=headers)
    assert chunks_resp.status_code == 200
    chunks = chunks_resp.json()
    assert len(chunks) >= 2
    assert chunks[0]["page_number"] == 1
    assert "DocMind AI System Architecture" in chunks[0]["content"]

    # 4. Trigger embedding endpoint
    embed_resp = client.post(f"/api/v1/documents/{doc_id}/embed", headers=headers)
    assert embed_resp.status_code == 200
    embed_data = embed_resp.json()
    assert embed_data["chunks_embedded"] == len(chunks)
    assert embed_data["embedding_dimension"] == 384
    assert "multilingual-e5-small" in embed_data["embedding_model"]
    assert embed_data["elapsed_seconds"] >= 0.0
