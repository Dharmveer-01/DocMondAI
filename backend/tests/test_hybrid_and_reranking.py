import io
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
from app.models.user import User
from app.models.document import Document, DocumentChunk
from app.rag.bm25_retriever import bm25_retriever, tokenize_multilingual
from app.rag.reranker import reranker
from app.rag.hybrid_retriever import hybrid_retriever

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


def test_multilingual_tokenizer_devanagari_and_english():
    """Validates that multilingual tokenizer handles English, numbers, and Hindi Devanagari."""
    text = "DocMind AI वास्तुकला और दस्तावेज़ विश्लेषण 2026 Qdrant"
    tokens = tokenize_multilingual(text)

    assert "docmind" in tokens
    assert "ai" in tokens
    assert "2026" in tokens
    assert "qdrant" in tokens
    assert "वास्तुकला" in tokens
    assert "दस्तावेज़" in tokens
    assert "विश्लेषण" in tokens


def test_bm25_retriever_ranking_and_scoping():
    """Validates that BM25Okapi accurately ranks keyword occurrences and respects workspace boundaries."""
    db = TestingSessionLocal()
    try:
        user = User(
            id=str(uuid.uuid4()),
            email=f"bm25_{uuid.uuid4().hex[:6]}@example.com",
            hashed_password="hash",
            full_name="BM25 Tester"
        )
        db.add(user)
        db.commit()

        ws_id = f"ws_bm25_{uuid.uuid4().hex[:6]}"
        other_ws_id = f"ws_other_{uuid.uuid4().hex[:6]}"

        # Create documents in two different workspaces
        doc1 = Document(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            uploader_id=user.id,
            title="Kubernetes Guide",
            file_name="k8s.txt",
            file_path="/storage/documents/k8s.txt",
            file_type="txt",
            status="completed"
        )
        doc2 = Document(
            id=str(uuid.uuid4()),
            workspace_id=other_ws_id,
            uploader_id=user.id,
            title="Secret Doc",
            file_name="secret.txt",
            file_path="/storage/documents/secret.txt",
            file_type="txt",
            status="completed"
        )
        db.add_all([doc1, doc2])
        db.commit()

        # Add chunks
        c1 = DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc1.id,
            chunk_index=0,
            page_number=1,
            content="Kubernetes orchestrates containerized workloads across server clusters automatically.",
            token_count=10,
            char_start=0,
            char_end=80
        )
        c2 = DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc1.id,
            chunk_index=1,
            page_number=2,
            content="General Python backend services running FastAPI microservices with SQLite.",
            token_count=10,
            char_start=0,
            char_end=75
        )
        c3 = DocumentChunk(
            id=str(uuid.uuid4()),
            document_id=doc2.id,
            chunk_index=0,
            page_number=1,
            content="Kubernetes deployment in isolated foreign workspace should never leak.",
            token_count=10,
            char_start=0,
            char_end=75
        )
        db.add_all([c1, c2, c3])
        db.commit()

        # Search for Kubernetes in ws_id
        results = bm25_retriever.search(
            workspace_id=ws_id,
            query="Kubernetes containerized",
            top_k=5,
            db=db
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == c1.id
        assert results[0]["bm25_score"] > 0
        assert results[0]["document_name"] == "k8s.txt"

        # Foreign workspace chunk must NOT be retrieved
        for r in results:
            assert r["chunk_id"] != c3.id

    finally:
        db.close()


def test_reranker_lexical_proximity_boost():
    """Validates that reranker boosts exact phrase matches and term proximity."""
    query = "asynchronous fastapi backend"
    items = [
        {
            "chunk_id": "c1",
            "content": "A system using asynchronous fastapi backend architectures for high throughput.",
            "score": 0.50
        },
        {
            "chunk_id": "c2",
            "content": "We use a backend that is fast and sometimes asynchronous when processing.",
            "score": 0.50
        }
    ]

    reranked = reranker.rerank(query=query, items=items, top_k=2)

    assert len(reranked) == 2
    # c1 has the exact contiguous phrase match, so it must rank #1
    assert reranked[0]["chunk_id"] == "c1"
    assert reranked[0]["rerank_score"] > reranked[1]["rerank_score"]


def test_hybrid_retriever_reciprocal_rank_fusion():
    """Validates Reciprocal Rank Fusion of dense and sparse result lists."""
    dense_hits = [
        {"chunk_id": "c1", "document_id": "d1", "document_name": "Doc1", "page_number": 1, "content": "Text 1", "dense_score": 0.90},
        {"chunk_id": "c2", "document_id": "d1", "document_name": "Doc1", "page_number": 2, "content": "Text 2", "dense_score": 0.80},
    ]
    sparse_hits = [
        {"chunk_id": "c2", "document_id": "d1", "document_name": "Doc1", "page_number": 2, "content": "Text 2", "bm25_score": 5.2},
        {"chunk_id": "c3", "document_id": "d2", "document_name": "Doc2", "page_number": 1, "content": "Text 3", "bm25_score": 3.1},
    ]

    fused = hybrid_retriever._reciprocal_rank_fusion(dense_hits, sparse_hits, top_k=3)

    assert len(fused) == 3
    # c2 appeared in both dense (rank 2) and sparse (rank 1), so its reciprocal rank sum should be high
    c2_item = next(item for item in fused if item["chunk_id"] == "c2")
    assert c2_item["hybrid_score"] > 0
    assert c2_item["dense_score"] == 0.80
    assert c2_item["bm25_score"] == 5.2


def test_search_endpoint_hybrid_dense_sparse_api():
    """End-to-end API test verifying hybrid, dense, and sparse search modes via /api/v1/search/semantic."""
    # 1. Register test user
    email = f"hybrid_{uuid.uuid4().hex[:6]}@docmind.ai"
    reg_res = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Hybrid Searcher"
    })
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    ws_id = user_data["workspaces"][0]["id"]

    login_res = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Password123!"
    })
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload document
    doc_text = (
        "DocMind AI Hybrid Engine.\n"
        "BM25 lexical search combines with dense vector retrieval using Reciprocal Rank Fusion.\n"
        "This ensures precise keyword recall alongside semantic conceptual matching."
    )
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        headers=headers,
        files={"file": ("hybrid_overview.txt", io.BytesIO(doc_text.encode("utf-8")), "text/plain")}
    )
    assert upload_res.status_code == 201
    assert upload_res.json()["document"]["status"] == "completed"

    # 3. Search Mode: Hybrid (default)
    search_hybrid = client.post("/api/v1/search/semantic", json={
        "query": "Reciprocal Rank Fusion lexical search",
        "workspace_id": ws_id,
        "search_mode": "hybrid",
        "top_k": 3
    }, headers=headers)
    assert search_hybrid.status_code == 200
    data_hybrid = search_hybrid.json()
    assert data_hybrid["search_mode"] == "hybrid"
    assert data_hybrid["total_results"] >= 1
    hit = data_hybrid["results"][0]
    assert hit["hybrid_score"] is not None

    # 4. Search Mode: Sparse (BM25 only)
    search_sparse = client.post("/api/v1/search/semantic", json={
        "query": "Reciprocal",
        "workspace_id": ws_id,
        "search_mode": "sparse",
        "top_k": 3
    }, headers=headers)
    assert search_sparse.status_code == 200
    data_sparse = search_sparse.json()
    assert data_sparse["search_mode"] == "sparse"
    assert data_sparse["total_results"] >= 1
    assert data_sparse["results"][0]["bm25_score"] is not None

    # 5. Search Mode: Dense
    search_dense = client.post("/api/v1/search/semantic", json={
        "query": "conceptual matching",
        "workspace_id": ws_id,
        "search_mode": "dense",
        "top_k": 3
    }, headers=headers)
    assert search_dense.status_code == 200
    data_dense = search_dense.json()
    assert data_dense["search_mode"] == "dense"
    assert data_dense["total_results"] >= 1
    assert data_dense["results"][0]["dense_score"] is not None

    # 6. With Reranker enabled
    search_rerank = client.post("/api/v1/search/semantic", json={
        "query": "DocMind AI Hybrid Engine",
        "workspace_id": ws_id,
        "search_mode": "hybrid",
        "enable_rerank": True,
        "top_k": 3
    }, headers=headers)
    assert search_rerank.status_code == 200
    data_rerank = search_rerank.json()
    assert data_rerank["total_results"] >= 1
    assert data_rerank["results"][0]["rerank_score"] is not None
