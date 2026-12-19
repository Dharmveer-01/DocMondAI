import os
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
from app.vectorstore.qdrant_store import qdrant_store
from app.embeddings.manager import embedding_manager

# Isolated in-memory database for tests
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


class MockChunk:
    def __init__(self, chunk_id: str, doc_id: str, page: int, text: str, index: int = 0):
        self.id = chunk_id
        self.qdrant_point_id = str(uuid.uuid4())
        self.document_id = doc_id
        self.page_number = page
        self.content = text
        self.text = text
        self.chunk_index = index
        self.token_count = len(text.split())
        self.char_start = 0
        self.char_end = len(text)


def test_qdrant_store_unit_operations():
    """Validates low-level Qdrant vector store operations, workspace isolation,

    filtering, and deletion.
    """
    ws_1 = f"ws_unit_1_{uuid.uuid4().hex[:6]}"
    ws_2 = f"ws_unit_2_{uuid.uuid4().hex[:6]}"
    doc_1 = f"doc_1_{uuid.uuid4().hex[:6]}"
    doc_2 = f"doc_2_{uuid.uuid4().hex[:6]}"

    chunks_ws1 = [
        MockChunk(str(uuid.uuid4()), doc_1, 1, "PyTorch CPU inference enables local offline deep learning."),
        MockChunk(str(uuid.uuid4()), doc_1, 2, "Qdrant embedded mode persists vector points directly to disk.")
    ]
    chunks_ws2 = [
        MockChunk(str(uuid.uuid4()), doc_2, 1, "Cooking pasta requires boiling water and adding salt.")
    ]

    # Generate embeddings
    vecs_ws1 = embedding_manager.embed_documents([c.content for c in chunks_ws1])
    vecs_ws2 = embedding_manager.embed_documents([c.content for c in chunks_ws2])

    # 1. Upsert chunks
    upserted_1 = qdrant_store.upsert_document_chunks(doc_1, ws_1, chunks_ws1, vecs_ws1)
    upserted_2 = qdrant_store.upsert_document_chunks(doc_2, ws_2, chunks_ws2, vecs_ws2)
    assert upserted_1 == 2
    assert upserted_2 == 1

    # 2. Count verification
    count_1 = qdrant_store.count_vectors(workspace_id=ws_1)
    count_2 = qdrant_store.count_vectors(workspace_id=ws_2)
    assert count_1 >= 2
    assert count_2 >= 1

    # 3. Semantic search within ws_1
    query_vec = embedding_manager.embed_query("How does local offline deep learning run?")
    results_ws1 = qdrant_store.search(query_vector=query_vec, workspace_id=ws_1, top_k=5)
    assert len(results_ws1) > 0
    assert "PyTorch CPU" in results_ws1[0]["content"]
    assert results_ws1[0]["workspace_id"] == ws_1
    assert results_ws1[0]["score"] > 0.6

    # 4. Strict workspace isolation: querying ws_2 for AI topic must return cooking pasta or low relevance,
    # and MUST NOT return any results from ws_1!
    results_isolated = qdrant_store.search(query_vector=query_vec, workspace_id=ws_2, top_k=5)
    for r in results_isolated:
        assert r["workspace_id"] == ws_2
        assert "PyTorch" not in r["content"]

    # 5. Document-level filtering
    filtered_results = qdrant_store.search(
        query_vector=query_vec,
        workspace_id=ws_1,
        document_ids=[doc_1],
        top_k=5
    )
    assert len(filtered_results) > 0
    assert all(r["document_id"] == doc_1 for r in filtered_results)

    # 6. Vector deletion
    qdrant_store.delete_document_vectors(doc_1, ws_1)
    results_after_delete = qdrant_store.search(query_vector=query_vec, workspace_id=ws_1, top_k=5)
    assert len(results_after_delete) == 0


def test_semantic_search_api_end_to_end():
    """End-to-end test of ingestion, embedding, Qdrant indexing, and semantic search API."""
    # 1. Register user & login
    user_email = f"searcher_{uuid.uuid4().hex[:6]}@example.com"
    reg_res = client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Semantic Tester",
        "password": "Password123!"
    })
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    ws_alpha = user_data["workspaces"][0]["id"]

    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create second workspace (ws_beta) for isolation testing
    ws_beta_res = client.post("/api/v1/workspaces/", json={
        "name": "Isolated Workspace Beta",
        "description": "Workspace with zero documents"
    }, headers=headers)
    assert ws_beta_res.status_code == 201
    ws_beta = ws_beta_res.json()["id"]

    # 3. Upload and process a text document into ws_alpha
    doc_content = (
        "DocMind AI Architecture.\n"
        "FastAPI and Uvicorn provide high performance asynchronous backend execution.\n"
        "All vector embeddings are 384 dimensional and generated locally on CPU using multilingual-e5-small.\n"
        "\f"
        "DocMind Security Protocols.\n"
        "Workspace data is completely segregated and isolated at the database and vector index levels."
    )
    file_bytes = io.BytesIO(doc_content.encode("utf-8"))
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_alpha},
        headers=headers,
        files={"file": ("docmind_arch.txt", file_bytes, "text/plain")}
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]
    assert upload_res.json()["document"]["status"] == "completed"
    assert upload_res.json()["document"]["chunk_count"] >= 2

    # 4. Check vector count endpoint
    count_res = client.get(f"/api/v1/search/count?workspace_id={ws_alpha}", headers=headers)
    assert count_res.status_code == 200
    assert count_res.json()["indexed_vectors"] >= 2

    # 5. Perform semantic search for backend architecture
    search_payload = {
        "query": "How is asynchronous backend execution handled?",
        "workspace_id": ws_alpha,
        "top_k": 3
    }
    search_res = client.post("/api/v1/search/semantic", json=search_payload, headers=headers)
    assert search_res.status_code == 200
    data = search_res.json()
    assert data["total_results"] >= 1
    assert data["elapsed_ms"] > 0
    top_hit = data["results"][0]
    assert "FastAPI" in top_hit["content"] or "asynchronous" in top_hit["content"]
    assert top_hit["document_name"] == "docmind_arch.txt"
    assert top_hit["page_number"] == 1
    assert top_hit["score"] > 0.65

    # 6. Verify strict workspace isolation via API
    isolated_search_payload = {
        "query": "How is asynchronous backend execution handled?",
        "workspace_id": ws_beta,
        "top_k": 3
    }
    isolated_res = client.post("/api/v1/search/semantic", json=isolated_search_payload, headers=headers)
    assert isolated_res.status_code == 200
    assert isolated_res.json()["total_results"] == 0

    # 7. Test multilingual Hindi document semantic search
    hindi_content = (
        "कृत्रिम बुद्धिमत्ता और प्राकृतिक भाषा प्रसंस्करण।\n"
        "डॉकमाइंड एआई दस्तावेज़ों से सटीक उत्तर खोजने के लिए बहुभाषी मॉडल का उपयोग करता है।"
    )
    hindi_bytes = io.BytesIO(hindi_content.encode("utf-8"))
    hindi_upload = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_alpha},
        headers=headers,
        files={"file": ("hindi_doc.txt", hindi_bytes, "text/plain")}
    )
    assert hindi_upload.status_code == 201
    hindi_doc_id = hindi_upload.json()["document"]["id"]

    hindi_search_payload = {
        "query": "दस्तावेज़ों से उत्तर खोजने के लिए क्या उपयोग होता है?",
        "workspace_id": ws_alpha,
        "top_k": 2
    }
    hindi_search_res = client.post("/api/v1/search/semantic", json=hindi_search_payload, headers=headers)
    assert hindi_search_res.status_code == 200
    hindi_results = hindi_search_res.json()["results"]
    assert len(hindi_results) >= 1
    assert "बहुभाषी मॉडल" in hindi_results[0]["content"] or "डॉकमाइंड" in hindi_results[0]["content"]
    assert hindi_results[0]["score"] > 0.65

    # 8. Test deletion cascade: delete docmind_arch.txt and verify its vectors vanish
    del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200

    search_after_del = client.post("/api/v1/search/semantic", json=search_payload, headers=headers)
    assert search_after_del.status_code == 200
    # No hits from deleted docmind_arch.txt
    arch_hits = [r for r in search_after_del.json()["results"] if r["document_name"] == "docmind_arch.txt"]
    assert len(arch_hits) == 0
