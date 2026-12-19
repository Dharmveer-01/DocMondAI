import os
import io
import pytest
import fitz  # PyMuPDF
import docx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.document_processing.cleaner import clean_text
from app.document_processing.extractor import extract_pdf, extract_docx, extract_txt, extract_document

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


def create_sample_pdf(file_path: str):
    """Generates a 2-page test PDF using PyMuPDF."""
    doc = fitz.open()
    
    # Page 1
    p1 = doc.new_page()
    p1.insert_text((50, 72), "DocMind AI System Architecture.\nPage 1 provides an offline-first RAG foundation.", fontsize=12)
    
    # Page 2
    p2 = doc.new_page()
    p2.insert_text((50, 72), "DocMind AI Verifiable Citations.\nPage 2 details page-aware grounded citations.", fontsize=12)
    
    doc.save(file_path)
    doc.close()


def create_sample_docx(file_path: str):
    """Generates a test Word document using python-docx."""
    doc = docx.Document()
    doc.add_heading("DocMind Knowledge Base", level=1)
    doc.add_paragraph("This is the first page of the corporate guidelines.")
    doc.add_page_break()
    doc.add_paragraph("This is the second page covering data privacy and compliance.")
    doc.save(file_path)


def create_sample_txt(file_path: str):
    """Generates a test text file with page break character."""
    content = "DocMind Notes: Section Alpha\nThis is section one.\fDocMind Notes: Section Beta\nThis is section two."
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)


def test_text_cleaner():
    """Verify whitespace collapsing, null byte stripping, and hyphenation joining."""
    raw = "This is a docu-\nment with   multiple   spaces and \x00null bytes.\n\n\n\nNext paragraph."
    cleaned = clean_text(raw)
    assert "document" in cleaned
    assert "\x00" not in cleaned
    assert "   " not in cleaned
    assert "Next paragraph." in cleaned


def test_extract_pdf(tmp_path):
    """Verify PyMuPDF extracts text page by page preserving page numbering."""
    pdf_path = str(tmp_path / "test_doc.pdf")
    create_sample_pdf(pdf_path)

    extracted = extract_pdf(pdf_path)
    assert extracted.page_count == 2
    assert len(extracted.pages) == 2
    assert extracted.pages[0].page_number == 1
    assert "DocMind AI System Architecture" in extracted.pages[0].text
    assert extracted.pages[1].page_number == 2
    assert "DocMind AI Verifiable Citations" in extracted.pages[1].text


def test_extract_docx(tmp_path):
    """Verify python-docx extracts text and detects page breaks."""
    docx_path = str(tmp_path / "test_doc.docx")
    create_sample_docx(docx_path)

    extracted = extract_docx(docx_path)
    assert extracted.page_count == 2
    assert "first page of the corporate guidelines" in extracted.pages[0].text
    assert "second page covering data privacy" in extracted.pages[1].text


def test_extract_txt(tmp_path):
    """Verify txt extraction respects form-feed page markers."""
    txt_path = str(tmp_path / "test_doc.txt")
    create_sample_txt(txt_path)

    extracted = extract_txt(txt_path)
    assert extracted.page_count == 2
    assert "Section Alpha" in extracted.pages[0].text
    assert "Section Beta" in extracted.pages[1].text


def test_document_upload_and_management_api(tmp_path):
    """Test full document upload API flow, list filtering, page preview, and deletion."""
    # 1. Register a test user
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={"email": "docs.tester@docmind.ai", "password": "Password123!", "full_name": "Docs Tester"}
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()
    workspace_id = user_data["workspaces"][0]["id"]

    # 2. Login to get token
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "docs.tester@docmind.ai", "password": "Password123!"}
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Create sample PDF and upload
    pdf_path = str(tmp_path / "sample_report.pdf")
    create_sample_pdf(pdf_path)

    with open(pdf_path, "rb") as f:
        upload_resp = client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": workspace_id},
            files={"file": ("sample_report.pdf", f, "application/pdf")},
            headers=headers
        )
    assert upload_resp.status_code == 201
    doc_data = upload_resp.json()["document"]
    doc_id = doc_data["id"]
    assert doc_data["file_name"] == "sample_report.pdf"
    assert doc_data["file_type"] == "pdf"
    assert doc_data["page_count"] == 2
    assert doc_data["status"] == "completed"

    # 4. List documents in workspace
    list_resp = client.get(f"/api/v1/documents/?workspace_id={workspace_id}", headers=headers)
    assert list_resp.status_code == 200
    docs = list_resp.json()
    assert len(docs) == 1
    assert docs[0]["id"] == doc_id

    # 5. Search documents
    search_hit = client.get(f"/api/v1/documents/?workspace_id={workspace_id}&search=sample", headers=headers)
    assert len(search_hit.json()) == 1

    search_miss = client.get(f"/api/v1/documents/?workspace_id={workspace_id}&search=NonExistent", headers=headers)
    assert len(search_miss.json()) == 0

    # 6. Get document pages preview
    pages_resp = client.get(f"/api/v1/documents/{doc_id}/pages", headers=headers)
    assert pages_resp.status_code == 200
    pages_data = pages_resp.json()
    assert len(pages_data["pages"]) == 2
    assert pages_data["pages"][0]["page_number"] == 1
    assert "DocMind AI System Architecture" in pages_data["pages"][0]["text"]
    assert pages_data["pages"][1]["page_number"] == 2

    # 7. Upload invalid file type should be rejected with 400
    bad_file = io.BytesIO(b"print('hack')")
    bad_upload = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": workspace_id},
        files={"file": ("script.py", bad_file, "text/x-python")},
        headers=headers
    )
    assert bad_upload.status_code == 400
    assert "Unsupported file type" in bad_upload.json()["detail"]

    # 8. Delete document
    del_resp = client.delete(f"/api/v1/documents/{doc_id}", headers=headers)
    assert del_resp.status_code == 200

    # 9. Verify deletion from list
    after_del_list = client.get(f"/api/v1/documents/?workspace_id={workspace_id}", headers=headers)
    assert len(after_del_list.json()) == 0
