import re
import math
import threading
import logging
from collections import OrderedDict
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk

logger = logging.getLogger("docmind.rag.bm25")


def tokenize_multilingual(text: str) -> List[str]:
    """Tokenizes text into words preserving Latin, numeric, and Devanagari/Hindi characters."""
    if not text:
        return []
    tokens = re.findall(r"[\w\u0900-\u097F]+", text.lower())
    return [t for t in tokens if len(t) >= 2]


class BM25Retriever:
    """Fast, local BM25Okapi sparse lexical retriever with bounded workspace corpus caching.

    Strictly filters to completed documents so partial/indexing docs never appear in search.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75, max_cached_corpora: int = 12):
        self.k1 = k1
        self.b = b
        self._lock = threading.Lock()
        self._corpus_cache: OrderedDict[tuple, Tuple[List[Dict[str, Any]], List[List[str]], float, Dict[str, int]]] = OrderedDict()
        self._max_cached = max_cached_corpora

    def invalidate_workspace(self, workspace_id: str) -> None:
        with self._lock:
            stale = [k for k in self._corpus_cache if k[0] == workspace_id]
            for k in stale:
                self._corpus_cache.pop(k, None)

    def _get_or_build_corpus(
        self,
        workspace_id: str,
        document_ids: Optional[List[str]],
        db: Session,
    ) -> Tuple[List[Dict[str, Any]], List[List[str]], float, Dict[str, int]]:
        cache_key = (
            workspace_id,
            tuple(sorted(document_ids)) if document_ids else None,
        )
        # Verify current chunk count / latest doc timestamp cheaply to detect out-of-band DB changes (e.g. unit tests)
        sig_q = (
            db.query(DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.workspace_id == workspace_id, Document.status == "completed")
        )
        if document_ids:
            sig_q = sig_q.filter(DocumentChunk.document_id.in_(document_ids))
        chunk_count = sig_q.count()
        full_key = (cache_key[0], cache_key[1], chunk_count)

        with self._lock:
            cached = self._corpus_cache.get(full_key)
            if cached is not None:
                self._corpus_cache.move_to_end(full_key)
                return cached

        chunk_query = (
            db.query(DocumentChunk, Document.file_name, Document.title)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.workspace_id == workspace_id, Document.status == "completed")
        )
        if document_ids:
            chunk_query = chunk_query.filter(DocumentChunk.document_id.in_(document_ids))

        rows = chunk_query.all()
        corpus_chunks: List[Dict[str, Any]] = []
        tokenized_corpus: List[List[str]] = []
        df: Dict[str, int] = {}

        for chunk, file_name, title in rows:
            tokens = tokenize_multilingual(chunk.content)
            if tokens:
                tokenized_corpus.append(tokens)
                for unique_tok in set(tokens):
                    df[unique_tok] = df.get(unique_tok, 0) + 1
                corpus_chunks.append({
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "document_name": file_name or title or "Document",
                    "page_number": chunk.page_number,
                    "content": chunk.content,
                    "token_count": chunk.token_count,
                    "char_start": chunk.char_start,
                    "char_end": chunk.char_end,
                })

        avgdl = (sum(len(d) for d in tokenized_corpus) / len(tokenized_corpus)) if tokenized_corpus else 1.0
        entry = (corpus_chunks, tokenized_corpus, avgdl, df)

        with self._lock:
            self._corpus_cache[full_key] = entry
            if len(self._corpus_cache) > self._max_cached:
                self._corpus_cache.popitem(last=False)

        return entry

    def search(
        self,
        workspace_id: str,
        query: str,
        document_ids: Optional[List[str]] = None,
        top_k: int = 10,
        db: Session = None,
    ) -> List[Dict[str, Any]]:
        """Executes BM25 keyword scoring over completed chunks in the specified workspace."""
        if not db or not query.strip():
            return []

        corpus_chunks, tokenized_corpus, avgdl, df = self._get_or_build_corpus(
            workspace_id=workspace_id,
            document_ids=document_ids,
            db=db,
        )
        if not tokenized_corpus:
            return []

        tokenized_query = tokenize_multilingual(query)
        if not tokenized_query:
            return []

        N = len(tokenized_corpus)
        idf = {
            q: math.log(1.0 + (N - df.get(q, 0) + 0.5) / (df.get(q, 0) + 0.5))
            for q in set(tokenized_query)
        }

        scored_results = []
        for idx, doc_tokens in enumerate(tokenized_corpus):
            doc_len = len(doc_tokens)
            score = 0.0
            doc_counts: Dict[str, int] = {}
            for t in doc_tokens:
                if t in idf:
                    doc_counts[t] = doc_counts.get(t, 0) + 1

            for q in tokenized_query:
                if q in doc_counts:
                    f = doc_counts[q]
                    denom = f + self.k1 * (1.0 - self.b + self.b * (doc_len / (avgdl or 1.0)))
                    score += idf[q] * ((f * (self.k1 + 1.0)) / (denom or 1.0))

            if score > 0.0:
                item = dict(corpus_chunks[idx])
                item["bm25_score"] = round(float(score), 4)
                scored_results.append(item)

        scored_results.sort(key=lambda x: x["bm25_score"], reverse=True)
        return scored_results[:top_k]

    def _compute_bm25_scores(
        self,
        tokenized_corpus: List[List[str]],
        tokenized_query: List[str],
    ) -> List[float]:
        return self._pure_bm25_fallback(tokenized_corpus, tokenized_query)

    def _pure_bm25_fallback(
        self,
        tokenized_corpus: List[List[str]],
        tokenized_query: List[str],
    ) -> List[float]:
        N = len(tokenized_corpus)
        avgdl = sum(len(doc) for doc in tokenized_corpus) / (N or 1)
        df = {q: sum(1 for doc in tokenized_corpus if q in doc) for q in tokenized_query}
        idf = {q: math.log(1.0 + (N - freq + 0.5) / (freq + 0.5)) for q, freq in df.items()}

        scores = []
        for doc in tokenized_corpus:
            doc_len = len(doc)
            score = 0.0
            doc_counts: Dict[str, int] = {}
            for t in doc:
                doc_counts[t] = doc_counts.get(t, 0) + 1
            for q in tokenized_query:
                if q in doc_counts:
                    f = doc_counts[q]
                    denom = f + self.k1 * (1.0 - self.b + self.b * (doc_len / (avgdl or 1.0)))
                    score += idf[q] * ((f * (self.k1 + 1.0)) / (denom or 1.0))
            scores.append(score)
        return scores


bm25_retriever = BM25Retriever()
