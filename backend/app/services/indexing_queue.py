import gc
import os
import queue
import threading
import time
import logging
from contextlib import contextmanager
from typing import Dict, Optional, Set, Callable

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.document import Document, DocumentChunk
from app.vectorstore.qdrant_store import qdrant_store

logger = logging.getLogger("docmind.indexing_queue")


class JobCancelledError(Exception):
    """Raised when an active document indexing job is cancelled by the user."""
    pass


class IndexingCoordinator:
    """Coordinates CPU and RAM backpressure between background indexing and interactive chat.

    Ensures interactive RAG chat requests always receive CPU priority over heavy PDF indexing.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._active_chats = 0
        self._chat_cond = threading.Condition(self._lock)

    @contextmanager
    def prioritize_chat(self):
        """Context manager used by RAG chat so background indexing yields CPU between batches."""
        with self._lock:
            self._active_chats += 1
        try:
            yield
        finally:
            with self._lock:
                self._active_chats = max(0, self._active_chats - 1)
                if self._active_chats == 0:
                    self._chat_cond.notify_all()

    @property
    def is_chat_active(self) -> bool:
        with self._lock:
            return self._active_chats > 0

    def wait_for_resources(
        self,
        cancel_event: Optional[threading.Event] = None,
        max_pause_seconds: float = 20.0,
    ) -> None:
        """Pauses indexing briefly between batches when chat is active or system RAM is pressured."""
        # 1. Yield CPU while an interactive chat request is running
        deadline = time.monotonic() + max_pause_seconds
        with self._lock:
            while self._active_chats > 0:
                if cancel_event and cancel_event.is_set():
                    raise JobCancelledError("Indexing cancelled while yielding to active chat.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._chat_cond.wait(timeout=min(0.25, remaining))

        # 2. Check memory backpressure (16 GB laptop protection)
        try:
            import psutil
            vm = psutil.virtual_memory()
            if vm.percent >= 94.0:
                gc.collect()
                if cancel_event and cancel_event.is_set():
                    raise JobCancelledError("Indexing cancelled during memory relief.")
                time.sleep(0.1)
        except JobCancelledError:
            raise
        except Exception:
            pass


class BackgroundIndexingQueue:
    """Single-worker sequential background indexing queue with restart recovery and cancellation.

    Strictly enforces MAX_CONCURRENT_INDEXING_JOBS = 1 without external brokers (Redis/Celery).
    """

    def __init__(self):
        self._queue: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        self._queued_or_running: Set[str] = set()
        self._cancel_events: Dict[str, threading.Event] = {}
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_worker = threading.Event()
        self._processor_fn: Optional[Callable] = None

    def configure(self, processor_fn: Callable) -> None:
        """Binds the document processing function and starts the single daemon worker."""
        self._processor_fn = processor_fn
        self._ensure_worker_started()

    def _ensure_worker_started(self) -> None:
        with self._lock:
            if self._worker_thread is None or not self._worker_thread.is_alive():
                self._stop_worker.clear()
                self._worker_thread = threading.Thread(
                    target=self._worker_loop,
                    name="docmind-indexing-worker",
                    daemon=True,
                )
                self._worker_thread.start()
                logger.info("Sequential background indexing worker started (concurrency=%d).", settings.MAX_CONCURRENT_INDEXING_JOBS)

    def enqueue(self, document_id: str) -> bool:
        """Queues a document for sequential background indexing if not already queued/running."""
        self._ensure_worker_started()
        with self._lock:
            if document_id in self._queued_or_running:
                return False
            self._queued_or_running.add(document_id)
            self._cancel_events[document_id] = threading.Event()
            self._queue.put(document_id)
        logger.info("Enqueued document [id=%s] for sequential background indexing.", document_id)
        return True

    def cancel(self, document_id: str) -> bool:
        """Signals cancellation for a queued or actively running indexing job."""
        with self._lock:
            ev = self._cancel_events.get(document_id)
            if ev is not None:
                ev.set()
                logger.info("Cancellation requested for indexing job [doc_id=%s].", document_id)
                return True
        return False

    def is_active_or_queued(self, document_id: str) -> bool:
        with self._lock:
            return document_id in self._queued_or_running

    def queue_size(self) -> int:
        with self._lock:
            return len(self._queued_or_running)

    def recover_interrupted_jobs(self) -> int:
        """Recovers jobs interrupted by an unexpected backend restart.

        Cleans any partial chunks/vectors so incomplete documents are never exposed as ready,
        and re-queues documents whose source files exist on disk.
        """
        db = SessionLocal()
        recovered = 0
        try:
            interrupted = (
                db.query(Document)
                .filter(Document.status.in_(["pending", "processing"]))
                .order_by(Document.created_at.asc())
                .all()
            )
            for doc in interrupted:
                try:
                    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
                    qdrant_store.delete_document_vectors(doc.id, doc.workspace_id)
                except Exception as e:
                    logger.warning("Cleanup notice during recovery for doc '%s': %s", doc.id, str(e))

                if os.path.exists(doc.file_path):
                    doc.status = "pending"
                    doc.processing_stage = "validating"
                    doc.chunk_count = 0
                    doc.processed_pages = 0
                    doc.error_message = None
                    db.commit()
                    self.enqueue(doc.id)
                    recovered += 1
                else:
                    doc.status = "failed"
                    doc.processing_stage = "failed"
                    doc.chunk_count = 0
                    doc.processed_pages = 0
                    doc.error_message = "Source file missing after server restart."
                    db.commit()
        finally:
            db.close()

        if recovered > 0:
            logger.info("Recovered %d interrupted indexing job(s) after startup.", recovered)
        return recovered

    def shutdown(self) -> None:
        self._stop_worker.set()
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()

    def _worker_loop(self) -> None:
        while not self._stop_worker.is_set():
            try:
                doc_id = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            cancel_ev = None
            with self._lock:
                cancel_ev = self._cancel_events.get(doc_id)

            db = SessionLocal()
            try:
                doc = db.query(Document).filter(Document.id == doc_id).first()
                if not doc:
                    continue

                if cancel_ev and cancel_ev.is_set():
                    doc.status = "cancelled"
                    doc.processing_stage = "cancelled"
                    doc.chunk_count = 0
                    doc.processed_pages = 0
                    db.commit()
                    continue

                if self._processor_fn is not None:
                    try:
                        self._processor_fn(doc, db, cancel_event=cancel_ev, raise_http=False)
                    except Exception as e:
                        logger.error("Background indexing error for doc '%s': %s", doc_id, str(e))
            finally:
                db.close()
                with self._lock:
                    self._queued_or_running.discard(doc_id)
                    self._cancel_events.pop(doc_id, None)
                self._queue.task_done()


indexing_coordinator = IndexingCoordinator()
indexing_queue = BackgroundIndexingQueue()
