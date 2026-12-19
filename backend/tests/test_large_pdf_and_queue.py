import os
import time
import threading
import fitz  # PyMuPDF
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.models.document import Document, DocumentChunk
from app.document_processing.extractor import (
    inspect_pdf_page_count,
    iter_pdf_page_batches,
    DocumentLimitExceededError,
)
from app.rag.hybrid_retriever import hybrid_retriever
from app.rag.bm25_retriever import bm25_retriever
from app.embeddings.manager import embedding_manager
from app.services import document_service
from app.services.indexing_queue import IndexingCoordinator, BackgroundIndexingQueue
from app.vectorstore.qdrant_store import qdrant_store

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def isolated_client(monkeypatch):
    """Provides an isolated TestClient backed by in-memory SQLite + in-memory Qdrant."""
    orig_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr("app.services.indexing_queue.SessionLocal", TestingSessionLocal)
    client = TestClient(app)
    try:
        yield client
    finally:
        if orig_override is not None:
            app.dependency_overrides[get_db] = orig_override
        else:
            app.dependency_overrides.pop(get_db, None)


def _register_and_login(client: TestClient, email: str = "largepdf@docmind.ai"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Large PDF Tester"},
    )
    assert reg.status_code == 201
    ws_id = reg.json()["workspaces"][0]["id"]
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    return ws_id, {"Authorization": f"Bearer {token}"}


def _build_pdf(
    path: str,
    num_pages: int,
    header_text: str = "DocMind University Header",
    body_prefix: str = "Machine Learning neural networks topic content",
    encrypt_password: str | None = None,
    blank_pages: bool = False,
):
    doc = fitz.open()
    for p in range(1, num_pages + 1):
        page = doc.new_page()
        if not blank_pages:
            page.insert_text(
                (50, 40),
                (
                    f"{header_text}\n"
                    f"Section {p}: {body_prefix} on page {p}.\n"
                    f"Gradient descent optimizes model parameters across epoch {p} with validation loss tracking."
                ),
                fontsize=11,
            )
    if encrypt_password:
        doc.save(
            path,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        doc.save(path)
    doc.close()


def test_upload_limits_config_endpoint(isolated_client: TestClient):
    _, headers = _register_and_login(isolated_client, "cfg@docmind.ai")
    resp = isolated_client.get("/api/v1/documents/config", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["max_file_size_mb"] == settings.effective_max_file_size_mb
    assert data["max_pdf_pages"] == settings.effective_max_pdf_pages
    assert data["max_files_per_selection"] == settings.MAX_FILES_PER_SELECTION
    assert data["max_concurrent_indexing_jobs"] == 1
    assert set(data["allowed_extensions"]) == {"pdf", "docx", "txt"}


def test_file_size_and_pdf_page_validation(isolated_client: TestClient, tmp_path, monkeypatch):
    ws_id, headers = _register_and_login(isolated_client, "limits@docmind.ai")

    # 1. File size limit rejection (configure temporarily to 1 MB)
    monkeypatch.setattr(settings, "EXTENDED_LIMITS_ENABLED", False)
    monkeypatch.setattr(settings, "MAX_FILE_SIZE_MB", 1)
    oversized_txt = tmp_path / "too_big.txt"
    oversized_txt.write_bytes(b"A" * (1024 * 1024 + 512))
    with open(oversized_txt, "rb") as f:
        r_big = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("too_big.txt", f, "text/plain")},
            headers=headers,
        )
    assert r_big.status_code == 400
    assert "exceeds maximum allowed size of 1 MB" in r_big.json()["detail"]

    # Ensure no lingering temp files remain
    tmp_dir = os.path.join(settings.DOCUMENT_STORAGE_DIR, "_tmp")
    if os.path.exists(tmp_dir):
        assert os.listdir(tmp_dir) == []

    # 2. PDF page limit rejection (configure temporarily to 5 pages)
    monkeypatch.setattr(settings, "MAX_FILE_SIZE_MB", 50)
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 5)
    too_many_pages_pdf = tmp_path / "eight_pages.pdf"
    _build_pdf(str(too_many_pages_pdf), num_pages=8)
    assert inspect_pdf_page_count(str(too_many_pages_pdf)) == 8

    with open(too_many_pages_pdf, "rb") as f:
        r_pages = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("eight_pages.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_pages.status_code == 400
    assert "exceeding the configured limit of 5 pages" in r_pages.json()["detail"]


def test_corrupted_encrypted_and_scanned_pdfs(isolated_client: TestClient, tmp_path):
    ws_id, headers = _register_and_login(isolated_client, "badpdf@docmind.ai")

    # Encrypted PDF -> rejected cleanly at save/validation or processing without crash
    enc_pdf = tmp_path / "encrypted.pdf"
    _build_pdf(str(enc_pdf), num_pages=2, encrypt_password="secret")
    with open(enc_pdf, "rb") as f:
        r_enc = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("encrypted.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_enc.status_code in (400, 422)
    assert "password-protected" in r_enc.json()["detail"].lower()

    # Corrupted PDF bytes
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4\ncorrupted-garbage-bytes")
    with open(bad_pdf, "rb") as f:
        r_bad = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("corrupt.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_bad.status_code in (400, 422)

    # Scanned / blank image-only PDF -> upload saves, processing fails gracefully with actionable message
    blank_pdf = tmp_path / "scanned.pdf"
    _build_pdf(str(blank_pdf), num_pages=2, blank_pages=True)
    with open(blank_pdf, "rb") as f:
        r_scan = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("scanned.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_scan.status_code in (400, 422)
    assert "scanned" in r_scan.json()["detail"].lower() or "extractable text" in r_scan.json()["detail"].lower()


def test_incremental_batch_extraction_and_text_chunk_limits(tmp_path):
    pdf_path = tmp_path / "batched_45p.pdf"
    _build_pdf(str(pdf_path), num_pages=45, header_text="REPEATED HEADER LINE")

    batches = list(iter_pdf_page_batches(str(pdf_path), batch_size=15, max_pages=500, max_chars=5_000_000))
    assert len(batches) == 3
    all_pages = [p for _, b in batches for p in b]
    assert len(all_pages) == 45
    assert [p.page_number for p in all_pages] == list(range(1, 46))
    # Repeated header line stripped automatically
    assert "REPEATED HEADER LINE" not in all_pages[0].text

    with pytest.raises(DocumentLimitExceededError):
        list(iter_pdf_page_batches(str(pdf_path), batch_size=15, max_pages=500, max_chars=200))


def test_duplicate_detection_and_multiple_uploads(isolated_client: TestClient, tmp_path):
    ws_id, headers = _register_and_login(isolated_client, "dup@docmind.ai")
    p1 = tmp_path / "notes1.pdf"
    p2 = tmp_path / "notes2.pdf"
    _build_pdf(str(p1), num_pages=3, body_prefix="Supervised learning linear regression")
    _build_pdf(str(p2), num_pages=4, body_prefix="Unsupervised clustering k-means")

    for path, fname in [(p1, "notes1.pdf"), (p2, "notes2.pdf")]:
        with open(path, "rb") as f:
            r = isolated_client.post(
                "/api/v1/documents/upload",
                data={"workspace_id": ws_id},
                files={"file": (fname, f, "application/pdf")},
                headers=headers,
            )
        assert r.status_code == 201
        assert r.json()["document"]["status"] == "completed"

    # Re-uploading identical bytes of p1 triggers SHA-256 duplicate rejection
    with open(p1, "rb") as f:
        r_dup = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("notes1_copy.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_dup.status_code == 409


def test_background_queue_retry_and_incomplete_doc_isolation(isolated_client: TestClient, tmp_path, monkeypatch):
    ws_id, headers = _register_and_login(isolated_client, "bgqueue@docmind.ai")

    # Upload 1 completed reference doc synchronously
    ref_pdf = tmp_path / "reference.pdf"
    _build_pdf(str(ref_pdf), num_pages=3, body_prefix="Completed reference photosynthesis chlorophyll")
    with open(ref_pdf, "rb") as f:
        r_ref = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("reference.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_ref.status_code == 201
    ref_id = r_ref.json()["document"]["id"]

    # Insert an incomplete/processing doc WITH stale vectors in Qdrant & DB to verify RAG isolation
    db = TestingSessionLocal()
    try:
        partial_doc = Document(
            workspace_id=ws_id,
            uploader_id=r_ref.json()["document"]["uploader_id"],
            title="Incomplete Draft",
            file_name="partial_draft.pdf",
            file_type="pdf",
            file_size=1024,
            file_path=str(ref_pdf),
            page_count=10,
            processed_pages=2,
            chunk_count=1,
            status="processing",
            processing_stage="embedding",
        )
        db.add(partial_doc)
        db.commit()
        db.refresh(partial_doc)

        partial_chunk = DocumentChunk(
            document_id=partial_doc.id,
            chunk_index=0,
            page_number=1,
            content="Secret incomplete quantum entanglement partial token alpha",
            token_count=8,
            char_start=0,
            char_end=56,
            qdrant_point_id="00000000-0000-0000-0000-000000009999",
        )
        db.add(partial_chunk)
        db.commit()
        qdrant_store.upsert_document_chunks(
            document_id=partial_doc.id,
            workspace_id=ws_id,
            chunks=[partial_chunk],
            embeddings=[[0.1] * embedding_manager.dimension],
        )

        # Hybrid + BM25 search MUST exclude incomplete documents
        hits = hybrid_retriever.retrieve(
            workspace_id=ws_id,
            query="quantum entanglement partial token alpha",
            top_k=4,
            search_mode="hybrid",
            db=db,
        )
        assert all(h["document_id"] != partial_doc.id for h in hits)
        sparse_hits = bm25_retriever.search(ws_id, "quantum entanglement", top_k=4, db=db)
        assert all(h["document_id"] != partial_doc.id for h in sparse_hits)

        # Completed reference doc MUST still be searchable
        ref_hits = hybrid_retriever.retrieve(
            workspace_id=ws_id,
            query="photosynthesis chlorophyll",
            top_k=4,
            search_mode="hybrid",
            db=db,
        )
        assert any(h["document_id"] == ref_id for h in ref_hits)
    finally:
        db.close()

    # Upload a PDF with background=True and wait for sequential queue to reach Ready (completed)
    bg_pdf = tmp_path / "bg_large_sample.pdf"
    _build_pdf(str(bg_pdf), num_pages=25, body_prefix="Database normalization third normal form BCNF")
    with open(bg_pdf, "rb") as f:
        r_bg = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id, "background": "true"},
            files={"file": ("bg_large_sample.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r_bg.status_code == 201
    bg_id = r_bg.json()["document"]["id"]

    final_status = None
    deadline = time.time() + 30.0
    while time.time() < deadline:
        st_resp = isolated_client.get(f"/api/v1/documents/{bg_id}/status", headers=headers)
        assert st_resp.status_code == 200
        st_data = st_resp.json()
        if st_data["status"] in ("completed", "failed", "cancelled"):
            final_status = st_data
            break
        time.sleep(0.25)

    assert final_status is not None
    assert final_status["status"] == "completed"
    assert final_status["page_count"] == 25
    assert final_status["processed_pages"] == 25
    assert final_status["chunk_count"] >= 25

    # Delete removes both vectors and DB record without affecting ref_id
    del_resp = isolated_client.delete(f"/api/v1/documents/{bg_id}", headers=headers)
    assert del_resp.status_code == 200
    assert isolated_client.get(f"/api/v1/documents/{ref_id}", headers=headers).status_code == 200


def test_crash_recovery_and_cancel_cleanup(isolated_client: TestClient, tmp_path):
    ws_id, headers = _register_and_login(isolated_client, "recover@docmind.ai")
    sample_pdf = tmp_path / "interrupted.pdf"
    _build_pdf(str(sample_pdf), num_pages=10, body_prefix="Operating system virtual memory paging")

    # Upload synchronously first to obtain a valid workspace doc on disk, then simulate crash state
    with open(sample_pdf, "rb") as f:
        r = isolated_client.post(
            "/api/v1/documents/upload",
            data={"workspace_id": ws_id},
            files={"file": ("interrupted.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert r.status_code == 201
    doc_id = r.json()["document"]["id"]

    db = TestingSessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        doc.status = "processing"
        doc.processing_stage = "embedding"
        doc.processed_pages = 4
        db.commit()
    finally:
        db.close()

    local_q = BackgroundIndexingQueue()
    local_q.configure(document_service.process_document)
    recovered = local_q.recover_interrupted_jobs()
    assert recovered == 1

    deadline = time.time() + 30.0
    while time.time() < deadline:
        st = isolated_client.get(f"/api/v1/documents/{doc_id}/status", headers=headers).json()
        if st["status"] == "completed":
            break
        time.sleep(0.2)
    local_q.shutdown()
    assert st["status"] == "completed"
    assert st["page_count"] == 10

    # Test cancelling a simulated queued/processing document cleans status cleanly
    db = TestingSessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        doc.status = "processing"
        doc.processing_stage = "extracting"
        db.commit()
    finally:
        db.close()

    c_resp = isolated_client.post(f"/api/v1/documents/{doc_id}/cancel", headers=headers)
    assert c_resp.status_code == 200
    assert c_resp.json()["cancelled"] is True
    assert c_resp.json()["status"] == "cancelled"

    # Retry via reprocess(background=True) restores ready state
    rep_resp = isolated_client.post(
        f"/api/v1/documents/{doc_id}/reprocess",
        data={"background": "true"},
        headers=headers,
    )
    assert rep_resp.status_code == 200
    deadline = time.time() + 30.0
    while time.time() < deadline:
        st = isolated_client.get(f"/api/v1/documents/{doc_id}/status", headers=headers).json()
        if st["status"] == "completed":
            break
        time.sleep(0.2)
    assert st["status"] == "completed"


def test_coordinator_prioritizes_interactive_chat():
    coord = IndexingCoordinator()
    resumed_at = []

    def bg_worker():
        coord.wait_for_resources(max_pause_seconds=2.0)
        resumed_at.append(time.monotonic())

    t0 = time.monotonic()
    with coord.prioritize_chat():
        t = threading.Thread(target=bg_worker)
        t.start()
        time.sleep(0.35)
        assert resumed_at == []  # background indexing MUST wait while chat is active
    t.join(timeout=2.0)
    assert len(resumed_at) == 1
    assert (resumed_at[0] - t0) >= 0.30
