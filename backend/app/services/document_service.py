import gc
import hashlib
import os
import re
import shutil
import threading
import time
import uuid
import logging
from typing import List, Optional, Tuple
from fastapi import UploadFile, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.metrics import metrics_collector, IngestionMetric
from app.models.document import Document, DocumentChunk
from app.models.workspace import WorkspaceMember
from app.document_processing.extractor import (
    extract_document,
    inspect_pdf_page_count,
    iter_pdf_page_batches,
    EmptyOrScannedDocumentError,
    DocumentLimitExceededError,
)
from app.document_processing.chunker import chunk_extracted_pages
from app.embeddings.manager import embedding_manager
from app.vectorstore.qdrant_store import qdrant_store
from app.rag.hybrid_retriever import hybrid_retriever
from app.services.indexing_queue import (
    indexing_coordinator,
    indexing_queue,
    JobCancelledError,
)

logger = logging.getLogger("docmind.documents")

ALLOWED_EXTENSIONS = set(settings.ALLOWED_UPLOAD_EXTENSIONS)
UPLOAD_STREAM_CHUNK_BYTES = 1024 * 1024  # 1 MB streaming read chunks

ROLE_HIERARCHY = {
    "owner": 3,
    "admin": 2,
    "member": 1,
}

# Serialize synchronous process_document calls when not coming from background queue
_sync_process_lock = threading.Lock()


def check_workspace_role(
    workspace_id: str,
    user_id: str,
    db: Session,
    min_role: str = "member",
) -> WorkspaceMember:
    """Verifies that the user has an active membership with at least min_role (member, admin, owner)."""
    membership = check_workspace_access(workspace_id, user_id, db)
    user_level = ROLE_HIERARCHY.get(membership.role.lower(), 0)
    required_level = ROLE_HIERARCHY.get(min_role.lower(), 1)

    if user_level < required_level:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Action requires '{min_role}' role or higher in this workspace.",
        )
    return membership


def sanitize_filename(filename: str) -> str:
    """Sanitizes filename to prevent directory traversal and remove dangerous characters."""
    clean_name = os.path.basename(filename)
    clean_name = re.sub(r"[^\w\.-]", "_", clean_name)
    clean_name = clean_name.lstrip(".")
    if not clean_name:
        clean_name = f"document_{uuid.uuid4().hex[:8]}"
    return clean_name


def check_workspace_access(workspace_id: str, user_id: str, db: Session) -> WorkspaceMember:
    """Verifies that the user has an active membership in the given workspace."""
    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace.",
        )
    return membership


def _cleanup_partial_index(document_id: str, workspace_id: str, db: Session) -> None:
    """Removes any incomplete chunks from SQLite and partial vectors from Qdrant."""
    try:
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete()
        db.commit()
    except Exception as e:
        logger.warning("Failed to clear partial DB chunks for doc '%s': %s", document_id, str(e))
        db.rollback()
    try:
        qdrant_store.delete_document_vectors(document_id, workspace_id)
    except Exception as e:
        logger.warning("Failed to clear partial Qdrant vectors for doc '%s': %s", document_id, str(e))


def _get_total_stored_bytes(db: Session) -> int:
    total = db.query(func.coalesce(func.sum(Document.file_size), 0)).scalar()
    return int(total or 0)


async def save_uploaded_file(
    file: UploadFile,
    workspace_id: str,
    uploader_id: str,
    db: Session,
    allow_duplicate: bool = False,
) -> Document:
    """Streams uploaded file to temporary disk storage, computes SHA-256 incrementally,

    validates format, size, total storage cap, PDF page count, and duplicate hash.
    """
    check_workspace_access(workspace_id, uploader_id, db)

    original_name = file.filename or "uploaded_file"
    ext = os.path.splitext(original_name)[1].lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '.{ext}'. Supported formats: PDF (.pdf), Word (.docx), Text (.txt).",
        )

    max_mb = settings.effective_max_file_size_mb
    max_bytes = max_mb * 1024 * 1024
    max_total_bytes = settings.MAX_TOTAL_STORAGE_MB * 1024 * 1024
    current_storage_bytes = _get_total_stored_bytes(db)

    tmp_dir = os.path.join(settings.DOCUMENT_STORAGE_DIR, "_tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, f"{uuid.uuid4().hex}.tmp")

    hasher = hashlib.sha256()
    file_size = 0

    try:
        with open(tmp_path, "wb") as out_f:
            while True:
                chunk = await file.read(UPLOAD_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                file_size += len(chunk)
                if file_size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"File exceeds maximum allowed size of {max_mb} MB.",
                    )
                if current_storage_bytes + file_size > max_total_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_507_INSUFFICIENT_STORAGE,
                        detail=f"Total storage limit ({settings.MAX_TOTAL_STORAGE_MB} MB) would be exceeded. Delete unused documents first.",
                    )
                hasher.update(chunk)
                out_f.write(chunk)

        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )

        file_hash = hasher.hexdigest()
        if not allow_duplicate:
            existing_doc = (
                db.query(Document)
                .filter(
                    Document.workspace_id == workspace_id,
                    Document.file_hash == file_hash,
                    Document.status.in_(["completed", "pending", "processing"]),
                )
                .first()
            )
            if existing_doc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Duplicate document detected: '{existing_doc.file_name}' with identical content is already in this workspace (status: {existing_doc.status}).",
                )

        inspected_pages = 0
        if ext == "pdf":
            try:
                inspected_pages = inspect_pdf_page_count(tmp_path)
            except EmptyOrScannedDocumentError as e:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
            except ValueError as e:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

            max_pages = settings.effective_max_pdf_pages
            if inspected_pages > max_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"PDF has {inspected_pages} pages, exceeding the configured limit of {max_pages} pages.",
                )

        safe_name = sanitize_filename(original_name)
        doc_id = str(uuid.uuid4())
        workspace_dir = os.path.join(settings.DOCUMENT_STORAGE_DIR, workspace_id)
        os.makedirs(workspace_dir, exist_ok=True)

        stored_filename = f"{doc_id[:8]}_{safe_name}"
        file_path = os.path.join(workspace_dir, stored_filename)
        shutil.move(tmp_path, file_path)

        title = os.path.splitext(original_name)[0].replace("_", " ").title()
        document = Document(
            id=doc_id,
            workspace_id=workspace_id,
            uploader_id=uploader_id,
            title=title,
            file_name=original_name,
            file_path=file_path,
            file_type=ext,
            file_size=file_size,
            file_hash=file_hash,
            page_count=inspected_pages,
            processed_pages=0,
            chunk_count=0,
            status="pending",
            processing_stage="validating",
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        return document
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _set_stage(
    document: Document,
    db: Session,
    stage: str,
    status_val: str = "processing",
    processed_pages: Optional[int] = None,
) -> None:
    document.status = status_val
    document.processing_stage = stage
    if processed_pages is not None:
        document.processed_pages = processed_pages
    db.commit()


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise JobCancelledError("Document indexing was cancelled by user.")


def process_document(
    document: Document,
    db: Session,
    cancel_event: Optional[threading.Event] = None,
    raise_http: bool = True,
) -> Tuple[int, int]:
    """Memory-efficient incremental document ingestion pipeline.

    Processes PDFs in bounded page batches (default 20 pages), chunks, embeds in
    small batches (default 8), upserts vectors incrementally, and yields CPU
    whenever an interactive chat request is active.
    """
    with _sync_process_lock:
        logger.info("Processing document [id=%s, type=%s]...", document.id, document.file_type)
        t_total = time.perf_counter()
        extraction_ms = 0.0
        chunking_ms = 0.0
        embedding_ms = 0.0
        indexing_ms = 0.0

        document.processed_pages = 0
        document.chunk_count = 0
        document.error_message = None
        _set_stage(document, db, "extracting_text", "processing", processed_pages=0)

        try:
            _check_cancel(cancel_event)

            # Clean any prior chunks & Qdrant vectors before indexing
            _cleanup_partial_index(document.id, document.workspace_id, db)

            global_chunk_idx = 0
            total_chunks = 0
            total_pages = document.page_count or 0
            seen_chunk_keys: set[str] = set()

            if document.file_type.lower() == "pdf":
                max_pages = settings.effective_max_pdf_pages
                batch_iter = iter_pdf_page_batches(
                    document.file_path,
                    batch_size=settings.PDF_PAGE_BATCH_SIZE,
                    max_pages=max_pages,
                    max_chars=settings.MAX_EXTRACTED_TEXT_CHARS,
                )

                pages_done = 0
                for p_total, page_batch in batch_iter:
                    _check_cancel(cancel_event)

                    total_pages = p_total
                    if document.page_count != total_pages:
                        document.page_count = total_pages

                    # Chunk this batch of pages
                    t_c = time.perf_counter()
                    batch_chunk_data = chunk_extracted_pages(
                        pages=page_batch,
                        chunk_size_tokens=settings.CHUNK_SIZE_TOKENS,
                        chunk_overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
                    )
                    chunking_ms += (time.perf_counter() - t_c) * 1000

                    # Deduplicate & enforce global chunk limit
                    filtered_chunks = []
                    for c in batch_chunk_data:
                        key = f"{c.page_number}:{c.text}"
                        if key in seen_chunk_keys:
                            continue
                        seen_chunk_keys.add(key)
                        c.chunk_index = global_chunk_idx
                        global_chunk_idx += 1
                        filtered_chunks.append(c)

                    if total_chunks + len(filtered_chunks) > settings.MAX_CHUNKS_PER_DOCUMENT:
                        raise DocumentLimitExceededError(
                            f"Document exceeds maximum allowed chunks ({settings.MAX_CHUNKS_PER_DOCUMENT})."
                        )

                    if filtered_chunks:
                        _check_cancel(cancel_event)
                        indexing_coordinator.wait_for_resources(cancel_event=cancel_event)

                        # Generate embeddings incrementally for this batch
                        _set_stage(document, db, "generating_embeddings", "processing", processed_pages=pages_done)
                        t_e = time.perf_counter()
                        batch_texts = [c.text for c in filtered_chunks]
                        batch_vectors = embedding_manager.embed_documents(
                            batch_texts,
                            batch_size=settings.EMBEDDING_BATCH_SIZE,
                        )
                        embedding_ms += (time.perf_counter() - t_e) * 1000

                        _check_cancel(cancel_event)

                        # Save DB chunks & upsert Qdrant vectors incrementally
                        _set_stage(document, db, "saving_vectors", "processing", processed_pages=pages_done)
                        t_i = time.perf_counter()
                        db_batch: List[DocumentChunk] = []
                        for c in filtered_chunks:
                            rec = DocumentChunk(
                                document_id=document.id,
                                chunk_index=c.chunk_index,
                                page_number=c.page_number,
                                content=c.text,
                                token_count=c.token_count,
                                char_start=c.char_start,
                                char_end=c.char_end,
                                qdrant_point_id=str(uuid.uuid4()),
                            )
                            db.add(rec)
                            db_batch.append(rec)

                        db.flush()
                        qdrant_store.upsert_document_chunks(
                            document_id=document.id,
                            workspace_id=document.workspace_id,
                            chunks=db_batch,
                            embeddings=batch_vectors,
                        )
                        indexing_ms += (time.perf_counter() - t_i) * 1000
                        total_chunks += len(db_batch)

                        # Explicitly drop batch allocations to keep RAM flat on 500+ page PDFs
                        del batch_texts, batch_vectors, db_batch

                    pages_done += len(page_batch)
                    document.processed_pages = pages_done
                    document.chunk_count = total_chunks
                    db.commit()
                    del page_batch, batch_chunk_data, filtered_chunks

                extraction_ms = max(0.0, (time.perf_counter() - t_total) * 1000 - chunking_ms - embedding_ms - indexing_ms)

            else:
                # DOCX / TXT path
                t0 = time.perf_counter()
                extracted = extract_document(document.file_path, document.file_type)
                extraction_ms = round((time.perf_counter() - t0) * 1000, 2)
                total_pages = extracted.page_count
                document.page_count = total_pages

                if extracted.total_characters > settings.MAX_EXTRACTED_TEXT_CHARS:
                    raise DocumentLimitExceededError(
                        f"Extracted text exceeds configured limit of {settings.MAX_EXTRACTED_TEXT_CHARS:,} characters."
                    )

                _check_cancel(cancel_event)
                _set_stage(document, db, "creating_chunks", "processing", processed_pages=0)
                t0 = time.perf_counter()
                chunk_data_list = chunk_extracted_pages(
                    pages=extracted.pages,
                    chunk_size_tokens=settings.CHUNK_SIZE_TOKENS,
                    chunk_overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
                )
                chunking_ms = round((time.perf_counter() - t0) * 1000, 2)

                if len(chunk_data_list) > settings.MAX_CHUNKS_PER_DOCUMENT:
                    raise DocumentLimitExceededError(
                        f"Document exceeds maximum allowed chunks ({settings.MAX_CHUNKS_PER_DOCUMENT})."
                    )

                if not chunk_data_list:
                    raise EmptyOrScannedDocumentError("No usable text chunks could be created from this document.")

                _check_cancel(cancel_event)
                _set_stage(document, db, "generating_embeddings", "processing", processed_pages=0)
                t0 = time.perf_counter()
                chunk_texts = [c.text for c in chunk_data_list]
                chunk_vectors = embedding_manager.embed_documents(
                    chunk_texts,
                    batch_size=settings.EMBEDDING_BATCH_SIZE,
                )
                embedding_ms = round((time.perf_counter() - t0) * 1000, 2)

                _check_cancel(cancel_event)
                _set_stage(document, db, "saving_vectors", "processing", processed_pages=0)
                t0 = time.perf_counter()
                db_chunks: List[DocumentChunk] = []
                for c in chunk_data_list:
                    chunk_record = DocumentChunk(
                        document_id=document.id,
                        chunk_index=c.chunk_index,
                        page_number=c.page_number,
                        content=c.text,
                        token_count=c.token_count,
                        char_start=c.char_start,
                        char_end=c.char_end,
                        qdrant_point_id=str(uuid.uuid4()),
                    )
                    db.add(chunk_record)
                    db_chunks.append(chunk_record)

                db.flush()
                qdrant_store.upsert_document_chunks(
                    document_id=document.id,
                    workspace_id=document.workspace_id,
                    chunks=db_chunks,
                    embeddings=chunk_vectors,
                )
                indexing_ms = round((time.perf_counter() - t0) * 1000, 2)
                total_chunks = len(db_chunks)
                document.processed_pages = total_pages

            if total_chunks == 0:
                raise EmptyOrScannedDocumentError("No usable text chunks could be created from this document.")

            document.chunk_count = total_chunks
            document.page_count = total_pages
            document.processed_pages = total_pages
            document.status = "completed"
            document.processing_stage = "ready"
            document.error_message = None
            db.commit()
            db.refresh(document)

            hybrid_retriever.invalidate_workspace(document.workspace_id)
            gc.collect()

            total_ms = round((time.perf_counter() - t_total) * 1000, 2)
            metrics_collector.record_ingestion(
                IngestionMetric(
                    timestamp=time.time(),
                    document_id=document.id,
                    file_type=document.file_type,
                    page_count=document.page_count,
                    chunk_count=document.chunk_count,
                    pdf_extraction_ms=round(extraction_ms, 2),
                    chunking_ms=round(chunking_ms, 2),
                    embedding_ms=round(embedding_ms, 2),
                    vector_indexing_ms=round(indexing_ms, 2),
                    total_ms=total_ms,
                )
            )

            logger.info(
                "Ingested doc [id=%s]: %d pages, %d chunks in %.1fms.",
                document.id,
                document.page_count,
                document.chunk_count,
                total_ms,
            )
            return document.page_count, document.chunk_count

        except JobCancelledError as e:
            logger.info("Document indexing cancelled [id=%s]: %s", document.id, str(e))
            _cleanup_partial_index(document.id, document.workspace_id, db)
            document.status = "cancelled"
            document.processing_stage = "cancelled"
            document.chunk_count = 0
            document.processed_pages = 0
            document.error_message = str(e)
            db.commit()
            hybrid_retriever.invalidate_workspace(document.workspace_id)
            if raise_http:
                raise HTTPException(status_code=499, detail=str(e))
            return 0, 0

        except (EmptyOrScannedDocumentError, DocumentLimitExceededError, ValueError) as e:
            logger.warning("Document processing rejected [id=%s]: %s", document.id, str(e))
            _cleanup_partial_index(document.id, document.workspace_id, db)
            document.status = "failed"
            document.processing_stage = "failed"
            document.chunk_count = 0
            document.processed_pages = 0
            document.error_message = str(e)
            db.commit()
            hybrid_retriever.invalidate_workspace(document.workspace_id)
            if raise_http:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(e),
                )
            return 0, 0

        except HTTPException:
            _cleanup_partial_index(document.id, document.workspace_id, db)
            raise

        except Exception as e:
            logger.error("Failed to process document [id=%s]: %s", document.id, str(e))
            _cleanup_partial_index(document.id, document.workspace_id, db)
            document.status = "failed"
            document.processing_stage = "failed"
            document.chunk_count = 0
            document.processed_pages = 0
            document.error_message = str(e)
            db.commit()
            hybrid_retriever.invalidate_workspace(document.workspace_id)
            if raise_http:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to process document: {str(e)}",
                )
            return 0, 0


def generate_document_embeddings(
    document: Document,
    db: Session,
) -> Tuple[int, int, str, float]:
    """Re-generates local embeddings and updates Qdrant vector store."""
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )

    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document has no chunks to embed. Please reprocess the document first.",
        )

    texts = [c.content for c in chunks]
    start_time = time.time()

    vectors = embedding_manager.embed_documents(texts, batch_size=settings.EMBEDDING_BATCH_SIZE)
    elapsed = time.time() - start_time

    qdrant_store.upsert_document_chunks(
        document_id=document.id,
        workspace_id=document.workspace_id,
        chunks=chunks,
        embeddings=vectors,
    )
    hybrid_retriever.invalidate_workspace(document.workspace_id)

    logger.info("Re-embedded %d chunks [doc_id=%s] in %.2fs.", len(vectors), document.id, elapsed)
    return len(vectors), embedding_manager.dimension, settings.EMBEDDING_MODEL_NAME, round(elapsed, 3)


def delete_document(document: Document, user_id: str, db: Session) -> bool:
    """Securely deletes document file from disk, drops Qdrant vectors, and cascades database records."""
    membership = check_workspace_access(document.workspace_id, user_id, db)
    if membership.role.lower() not in {"owner", "admin"} and document.uploader_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this document (admin/owner role required).",
        )

    # Cancel active job if deleting while queued/indexing
    indexing_queue.cancel(document.id)
    workspace_id = document.workspace_id

    try:
        qdrant_store.delete_document_vectors(document.id, workspace_id)
    except Exception as e:
        logger.warning("Could not delete vectors for doc '%s': %s", document.id, str(e))

    if os.path.exists(document.file_path):
        try:
            os.remove(document.file_path)
        except OSError as e:
            logger.warning("Could not delete physical file: %s", str(e))

    db.delete(document)
    db.commit()
    hybrid_retriever.invalidate_workspace(workspace_id)
    return True


# Bind processor function to sequential background indexing queue
indexing_queue.configure(process_document)
