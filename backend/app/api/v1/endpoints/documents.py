import os
from typing import List, Optional, Any
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.models.user import User
from app.models.document import Document, DocumentChunk
from app.schemas.document import (
    DocumentResponse,
    DocumentDetailResponse,
    DocumentPageResponse,
    DocumentChunkResponse,
    DocumentUploadResponse,
    DocumentEmbedResponse,
)
from app.core.config import settings
from app.services import document_service
from app.services.indexing_queue import indexing_queue
from app.document_processing.extractor import extract_document, extract_single_pdf_page

router = APIRouter()


@router.get("/config")
def get_document_upload_config(
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Returns centralized backend upload, page, batch, and storage restrictions."""
    return settings.get_upload_limits()


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    workspace_id: str = Form(...),
    file: UploadFile = File(...),
    allow_duplicate: bool = Form(False),
    background: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Uploads a PDF, DOCX, or TXT document using streaming disk writes, validates duplicates

    and configured limits, and either queues sequential background indexing (background=True)
    or runs extraction, chunking, embedding, and Qdrant indexing synchronously.
    """
    doc = await document_service.save_uploaded_file(
        file=file,
        workspace_id=workspace_id,
        uploader_id=current_user.id,
        db=db,
        allow_duplicate=allow_duplicate,
    )

    if background:
        doc.status = "pending"
        doc.processing_stage = "validating"
        db.commit()
        db.refresh(doc)
        indexing_queue.enqueue(doc.id)
        return DocumentUploadResponse(
            message=f"Document '{doc.file_name}' uploaded and queued for background indexing.",
            document=DocumentResponse.model_validate(doc),
        )

    await run_in_threadpool(document_service.process_document, doc, db)

    return DocumentUploadResponse(
        message=f"Document '{doc.file_name}' uploaded, extracted, and chunked ({doc.chunk_count} chunks).",
        document=DocumentResponse.model_validate(doc),
    )


@router.get("/", response_model=List[DocumentResponse])
def list_documents(
    workspace_id: str = Query(..., description="ID of the workspace to filter documents"),
    search: Optional[str] = Query(None, description="Optional search keyword to filter document title or filename"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Lists all documents in the specified workspace with optional search."""
    document_service.check_workspace_access(workspace_id, current_user.id, db)

    query = db.query(Document).filter(Document.workspace_id == workspace_id)
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            (Document.title.ilike(term)) | (Document.file_name.ilike(term))
        )

    documents = query.order_by(Document.created_at.desc()).all()
    return [DocumentResponse.model_validate(d) for d in documents]


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Fetches metadata for a specific document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)
    return DocumentResponse.model_validate(doc)


@router.get("/{document_id}/status")
def get_document_status(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Returns real processing status, stage, and page progress for a document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)
    return {
        "id": doc.id,
        "status": doc.status,
        "processing_stage": doc.processing_stage or doc.status,
        "page_count": doc.page_count,
        "processed_pages": getattr(doc, "processed_pages", 0) or 0,
        "chunk_count": doc.chunk_count,
        "is_queued": indexing_queue.is_active_or_queued(doc.id),
        "error_message": doc.error_message,
    }


@router.get("/{document_id}/pages", response_model=DocumentDetailResponse)
def get_document_with_pages(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Returns document metadata along with extracted page text and structured chunks."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)

    pages_resp: List[DocumentPageResponse] = []
    # For large PDFs (>100 pages), reconstruct page views from stored chunks to keep memory & latency bounded
    use_chunks_first = doc.file_type.lower() == "pdf" and (doc.page_count or 0) > 100
    if not use_chunks_first:
        try:
            extracted = extract_document(doc.file_path, doc.file_type)
            pages_resp = [
                DocumentPageResponse(
                    page_number=p.page_number,
                    text=p.text,
                    char_count=p.char_count,
                )
                for p in extracted.pages
            ]
        except Exception:
            use_chunks_first = True

    if use_chunks_first:
        # Reconstruct page text from stored chunks if file is large or has no full-file extractable pages
        chunks_raw = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
            .all()
        )
        page_map: dict[int, list[str]] = {}
        for ch in chunks_raw:
            page_map.setdefault(ch.page_number, []).append(ch.content)
        pages_resp = [
            DocumentPageResponse(page_number=pn, text="\n\n".join(parts), char_count=sum(len(p) for p in parts))
            for pn, parts in sorted(page_map.items())
        ]

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    chunks_resp = [DocumentChunkResponse.model_validate(c) for c in chunks]

    base_dict = DocumentResponse.model_validate(doc).model_dump()
    return DocumentDetailResponse(**base_dict, pages=pages_resp, chunks=chunks_resp)


@router.get("/{document_id}/chunks", response_model=List[DocumentChunkResponse])
def get_document_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Retrieves all partitioned chunks for a document with page tracking."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    return [DocumentChunkResponse.model_validate(c) for c in chunks]


@router.get("/{document_id}/file")
def get_document_file(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> FileResponse:
    """Streams the physical document file for preview or download."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)

    if not os.path.exists(doc.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found on storage disk.")

    media_types = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "txt": "text/plain",
    }
    media_type = media_types.get(doc.file_type.lower(), "application/octet-stream")

    return FileResponse(
        path=doc.file_path,
        filename=doc.file_name,
        media_type=media_type,
    )


@router.get("/{document_id}/page/{page_number}")
def get_document_page_preview(
    document_id: str,
    page_number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Returns exact extracted text for a specific page and its indexed chunks for citation verification."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)

    if doc.file_type.lower() == "pdf":
        try:
            total_pages, page_text = extract_single_pdf_page(doc.file_path, page_number)
        except IndexError as e:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    else:
        extracted = extract_document(doc.file_path, doc.file_type)
        matching_page = next((p for p in extracted.pages if p.page_number == page_number), None)
        if not matching_page:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {page_number} not found (document has {extracted.page_count} pages).",
            )
        total_pages = extracted.page_count
        page_text = matching_page.text

    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document_id,
            DocumentChunk.page_number == page_number,
        )
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )

    return {
        "document_id": doc.id,
        "title": doc.title,
        "file_name": doc.file_name,
        "file_type": doc.file_type,
        "page_number": page_number,
        "total_pages": total_pages,
        "text": page_text,
        "chunks": [DocumentChunkResponse.model_validate(c) for c in chunks],
    }


@router.post("/{document_id}/embed", response_model=DocumentEmbedResponse)
async def embed_document_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Generates local multilingual-e5 embeddings for all chunks in the document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)

    count, dimension, model_name, elapsed = await run_in_threadpool(
        document_service.generate_document_embeddings, doc, db
    )

    return DocumentEmbedResponse(
        message=f"Successfully generated {dimension}-dim embeddings for {count} chunks.",
        document_id=document_id,
        chunks_embedded=count,
        embedding_dimension=dimension,
        embedding_model=model_name,
        elapsed_seconds=elapsed,
    )


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Deletes a document from disk, Qdrant, and database."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.delete_document(doc, current_user.id, db)
    return {"message": f"Document '{doc.file_name}' deleted successfully.", "id": document_id}


@router.post("/{document_id}/cancel")
def cancel_document_indexing(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Requests cancellation of an active or queued background indexing job and cleans partial state."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)
    requested = indexing_queue.cancel(document_id)
    if doc.status in ("pending", "processing"):
        if not requested:
            doc.status = "cancelled"
            doc.processing_stage = "cancelled"
            doc.error_message = "Indexing cancelled by user."
            db.commit()
    return {
        "id": document_id,
        "cancelled": True,
        "status": doc.status,
        "processing_stage": doc.processing_stage or doc.status,
    }


@router.post("/{document_id}/reprocess", response_model=DocumentResponse)
async def reprocess_document(
    document_id: str,
    background: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    """Re-runs document extraction, chunking, embedding, and Qdrant indexing."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_service.check_workspace_access(doc.workspace_id, current_user.id, db)
    if background:
        doc.status = "pending"
        doc.processing_stage = "validating"
        doc.processed_pages = 0
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        indexing_queue.enqueue(doc.id)
        return DocumentResponse.model_validate(doc)

    await run_in_threadpool(document_service.process_document, doc, db)
    return DocumentResponse.model_validate(doc)
