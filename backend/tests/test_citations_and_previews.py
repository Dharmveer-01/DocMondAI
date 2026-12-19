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

# Isolated in-memory SQLite DB for tests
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


def test_citation_page_preview_and_file_streaming():
    """Tests exact page-level extraction preview, chunk association, and file download."""
    # 1. Register & login
    user_email = f"cite_user_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={
        "email": user_email,
        "full_name": "Citation Tester",
        "password": "Password123!"
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    ws_id = login_res.json()["user"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload 2-page document with known text on each page
    page_1_content = "DocMind AI Citation Architecture.\nPage 1 establishes offline mathematical groundings."
    page_2_content = "DocMind AI Verifiable Passages.\nPage 2 proves exact character-level source highlights."
    full_text = f"{page_1_content}\f{page_2_content}"

    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        headers=headers,
        files={"file": ("citations_manual.txt", io.BytesIO(full_text.encode("utf-8")), "text/plain")}
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]

    # 3. Test GET /{document_id}/page/1
    p1_res = client.get(f"/api/v1/documents/{doc_id}/page/1", headers=headers)
    assert p1_res.status_code == 200
    p1_data = p1_res.json()
    assert p1_data["page_number"] == 1
    assert p1_data["total_pages"] == 2
    assert "Citation Architecture" in p1_data["text"]
    assert "Verifiable Passages" not in p1_data["text"]
    assert len(p1_data["chunks"]) >= 1

    # 4. Test GET /{document_id}/page/2
    p2_res = client.get(f"/api/v1/documents/{doc_id}/page/2", headers=headers)
    assert p2_res.status_code == 200
    p2_data = p2_res.json()
    assert p2_data["page_number"] == 2
    assert p2_data["total_pages"] == 2
    assert "Verifiable Passages" in p2_data["text"]
    assert "Citation Architecture" not in p2_data["text"]

    # 5. Test invalid page returns 404
    p99_res = client.get(f"/api/v1/documents/{doc_id}/page/99", headers=headers)
    assert p99_res.status_code == 404
    assert "Page 99 not found" in p99_res.json()["detail"]

    # 6. Test GET /{document_id}/file streaming
    file_res = client.get(f"/api/v1/documents/{doc_id}/file", headers=headers)
    assert file_res.status_code == 200
    assert "text/plain" in file_res.headers["content-type"]
    assert "citations_manual.txt" in file_res.headers.get("content-disposition", "")
    assert page_1_content in file_res.text


def test_citation_unauthorized_isolation():
    """Verifies that citation previews and files are strictly forbidden to users outside the workspace."""
    # User 1 creates document
    u1_email = f"u1_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={"email": u1_email, "full_name": "U1", "password": "Password123!"})
    t1 = client.post("/api/v1/auth/login", json={"email": u1_email, "password": "Password123!"}).json()["access_token"]
    ws1 = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t1}"}).json()["workspaces"][0]["id"]

    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws1},
        headers={"Authorization": f"Bearer {t1}"},
        files={"file": ("secret.txt", io.BytesIO(b"Confidential workspace text."), "text/plain")}
    )
    doc_id = upload_res.json()["document"]["id"]

    # User 2 logs in
    u2_email = f"u2_{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/v1/auth/register", json={"email": u2_email, "full_name": "U2", "password": "Password123!"})
    t2 = client.post("/api/v1/auth/login", json={"email": u2_email, "password": "Password123!"}).json()["access_token"]
    headers_u2 = {"Authorization": f"Bearer {t2}"}

    # User 2 tries to access User 1's citation page preview
    forbidden_page = client.get(f"/api/v1/documents/{doc_id}/page/1", headers=headers_u2)
    assert forbidden_page.status_code == 403

    # User 2 tries to download User 1's physical file
    forbidden_file = client.get(f"/api/v1/documents/{doc_id}/file", headers=headers_u2)
    assert forbidden_file.status_code == 403
