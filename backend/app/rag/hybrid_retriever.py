import re
import time
import threading
import logging
from typing import List, Dict, Any, Optional, Literal, Set, Tuple
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document, DocumentChunk
from app.embeddings.manager import embedding_manager
from app.vectorstore.qdrant_store import qdrant_store
from app.rag.bm25_retriever import bm25_retriever, tokenize_multilingual
from app.rag.reranker import reranker

logger = logging.getLogger("docmind.rag.hybrid")

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "and", "or", "in", "on", "at",
    "to", "for", "with", "by", "of", "from", "it", "this", "that", "what", "how",
    "why", "when", "where", "which", "who", "explain", "describe", "tell", "me",
    "about", "give", "please", "mein", "me", "kya", "hai", "hain", "ko", "ki", "ka", "ke",
}


def _shingle_tokens(text: str) -> Set[str]:
    words = re.findall(r"[\w\u0900-\u097F]+", text.lower())
    if len(words) < 3:
        return set(words)
    return {" ".join(words[i:i + 3]) for i in range(len(words) - 2)}


class HybridRetriever:
    """Orchestrates hybrid retrieval (Dense Vector + Sparse BM25), Reciprocal Rank Fusion (RRF),

    near-duplicate passage removal, relevance gating, workspace-versioned caching,
    and broad document-overview sampling for whole-PDF summarization/MCQs.
    """

    def __init__(
        self,
        dense_weight: Optional[float] = None,
        sparse_weight: Optional[float] = None,
        rrf_k: int = 60,
    ):
        self.dense_weight = dense_weight if dense_weight is not None else settings.HYBRID_DENSE_WEIGHT
        self.sparse_weight = sparse_weight if sparse_weight is not None else settings.HYBRID_SPARSE_WEIGHT
        self.rrf_k = rrf_k
        self._cache_lock = threading.Lock()
        self._workspace_versions: Dict[str, int] = {}
        self._retrieval_cache: Dict[tuple, Tuple[float, List[Dict[str, Any]]]] = {}
        self._cache_ttl_seconds = 300.0

    def invalidate_workspace(self, workspace_id: str) -> None:
        """Invalidates cached retrieval and BM25 corpus whenever documents change in a workspace."""
        bm25_retriever.invalidate_workspace(workspace_id)
        with self._cache_lock:
            self._workspace_versions[workspace_id] = self._workspace_versions.get(workspace_id, 0) + 1
            stale_keys = [k for k in self._retrieval_cache if k[0] == workspace_id]
            for k in stale_keys:
                self._retrieval_cache.pop(k, None)

    def deduplicate_hits(
        self,
        hits: List[Dict[str, Any]],
        similarity_threshold: Optional[float] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Removes exact and near-duplicate chunks while preserving ranking order and diversity."""
        if not hits:
            return [], 0

        thresh = similarity_threshold if similarity_threshold is not None else settings.RETRIEVAL_DEDUP_SIMILARITY
        kept: List[Dict[str, Any]] = []
        kept_shingles: List[Set[str]] = []
        seen_exact: Set[str] = set()
        removed = 0

        for hit in hits:
            content = (hit.get("content") or "").strip()
            norm = re.sub(r"\s+", " ", content.lower())
            if not norm or norm in seen_exact:
                removed += 1
                continue

            shingles = _shingle_tokens(norm)
            is_dup = False
            if shingles:
                for prev_sh in kept_shingles:
                    union_len = len(shingles | prev_sh)
                    if union_len > 0:
                        jaccard = len(shingles & prev_sh) / union_len
                        if jaccard >= thresh:
                            is_dup = True
                            break

            if is_dup:
                removed += 1
                continue

            seen_exact.add(norm)
            kept_shingles.append(shingles)
            kept.append(hit)

        return kept, removed

    def filter_relevant_hits(
        self,
        query: str,
        hits: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Filters out irrelevant noise using calibrated dense cosine + lexical overlap signals."""
        if not hits:
            return []

        q_tokens = [t for t in tokenize_multilingual(query) if t not in _STOPWORDS]
        relevant: List[Dict[str, Any]] = []

        for hit in hits:
            dense_score = hit.get("dense_score")
            bm25_score = hit.get("bm25_score") or 0.0
            content_lower = (hit.get("content") or "").lower()

            overlap_ratio = 0.0
            if q_tokens:
                matched = sum(1 for t in q_tokens if t in content_lower)
                overlap_ratio = matched / len(q_tokens)

            # High semantic confidence (handles cross-lingual queries where BM25=0)
            if dense_score is not None and dense_score >= settings.RETRIEVAL_HIGH_CONFIDENCE_DENSE_SCORE:
                relevant.append(hit)
                continue

            # Strong lexical/keyword match
            if bm25_score >= 2.0 or overlap_ratio >= 0.45:
                relevant.append(hit)
                continue

            # Moderate semantic match supported by at least some lexical/BM25 evidence
            if dense_score is not None and dense_score >= settings.RETRIEVAL_MIN_DENSE_SCORE:
                if bm25_score > 0.0 or overlap_ratio >= 0.15 or not q_tokens:
                    relevant.append(hit)
                    continue

            # Pure sparse mode fallback (when dense_score is None)
            if dense_score is None and bm25_score > 0.0:
                relevant.append(hit)

        return relevant

    def retrieve_document_overview(
        self,
        workspace_id: str,
        query: str,
        document_ids: Optional[List[str]],
        max_chunks: int,
        db: Session,
    ) -> List[Dict[str, Any]]:
        """Retrieves representative chunks spanning across the entire document (or targeted Unit/Section)

        for full-document summarization, important questions, and MCQ generation.
        """
        chunk_query = (
            db.query(DocumentChunk, Document.file_name, Document.title)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.workspace_id == workspace_id, Document.status == "completed")
        )
        if document_ids:
            chunk_query = chunk_query.filter(DocumentChunk.document_id.in_(document_ids))

        rows = chunk_query.order_by(Document.created_at.asc(), DocumentChunk.chunk_index.asc()).all()
        if not rows:
            return []

        # Check if user asked for a specific unit/chapter/section (e.g. "Unit 3")
        unit_match = re.search(r"\b(unit|chapter|module|section)\s*[-:]?\s*(\d+|[ivx]+)\b", query, re.IGNORECASE)
        if unit_match:
            kw = unit_match.group(1)
            target_num = unit_match.group(2)
            pattern = re.compile(rf"\b{re.escape(kw)}\s*[-:]?\s*{re.escape(target_num)}\b", re.IGNORECASE)
            any_unit_pattern = re.compile(rf"\b{re.escape(kw)}\s*[-:]?\s*(\d+|[ivx]+)\b", re.IGNORECASE)
            matching_indices = [i for i, (c, _, _) in enumerate(rows) if pattern.search(c.content)]
            if matching_indices:
                start_i = max(0, matching_indices[0])
                selected_rows = []
                for idx in range(start_i, min(len(rows), start_i + max_chunks)):
                    c_item = rows[idx][0]
                    # Stop if this subsequent chunk begins a DIFFERENT unit/chapter
                    if idx > start_i:
                        other_units = any_unit_pattern.findall(c_item.content)
                        if other_units and all(u.lower() != target_num.lower() for u in other_units):
                            break
                    selected_rows.append(rows[idx])
                return [
                    {
                        "chunk_id": c.id,
                        "document_id": c.document_id,
                        "document_name": fname or title or "Document",
                        "page_number": c.page_number,
                        "content": c.content,
                        "token_count": c.token_count,
                        "score": 0.90,
                        "dense_score": 0.90,
                        "bm25_score": None,
                        "char_start": c.char_start,
                        "char_end": c.char_end,
                    }
                    for c, fname, title in selected_rows
                ]

        # Evenly sample across all chunks of the document(s) so beginning, middle, and end are covered
        total = len(rows)
        if total <= max_chunks:
            picked = rows
        else:
            step = (total - 1) / max(1, max_chunks - 1)
            indices = sorted({round(i * step) for i in range(max_chunks)})
            picked = [rows[idx] for idx in indices]

        return [
            {
                "chunk_id": c.id,
                "document_id": c.document_id,
                "document_name": fname or title or "Document",
                "page_number": c.page_number,
                "content": c.content,
                "token_count": c.token_count,
                "score": 0.85,
                "dense_score": 0.85,
                "bm25_score": None,
                "char_start": c.char_start,
                "char_end": c.char_end,
            }
            for c, fname, title in picked
        ]

    def retrieve(
        self,
        workspace_id: str,
        query: str,
        document_ids: Optional[List[str]] = None,
        top_k: int = 4,
        search_mode: Literal["hybrid", "dense", "sparse"] = "hybrid",
        min_score: float = 0.0,
        enable_rerank: Optional[bool] = None,
        db: Optional[Session] = None,
        stats_out: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieves, deduplicates, and ranks relevant document chunks according to search_mode."""
        if not query.strip():
            return []

        should_rerank = enable_rerank if enable_rerank is not None else settings.RERANKING_ENABLED

        # Check retrieval cache (only when stats_out isn't skipping or include stats)
        ws_ver = self._workspace_versions.get(workspace_id, 0)
        cache_key = (
            workspace_id,
            ws_ver,
            query.strip().lower(),
            tuple(sorted(document_ids)) if document_ids else None,
            top_k,
            search_mode,
            round(min_score, 3),
            should_rerank,
        )
        with self._cache_lock:
            cached_entry = self._retrieval_cache.get(cache_key)
            if cached_entry and (time.time() - cached_entry[0] < self._cache_ttl_seconds):
                if stats_out is not None:
                    stats_out["cache_hit"] = True
                return [dict(item) for item in cached_entry[1]]

        candidate_k = max(top_k * 3, 10)
        dups_removed = 0

        # 1. Sparse-only mode
        if search_mode == "sparse":
            t_bm25 = time.perf_counter()
            sparse_hits = bm25_retriever.search(
                workspace_id=workspace_id,
                query=query,
                document_ids=document_ids,
                top_k=candidate_k,
                db=db,
            )
            bm25_ms = round((time.perf_counter() - t_bm25) * 1000, 2)
            for h in sparse_hits:
                h["score"] = h["bm25_score"]
                h["dense_score"] = None
                h["hybrid_score"] = None

            deduped, dups_removed = self.deduplicate_hits(sparse_hits)
            rerank_ms = 0.0
            if should_rerank:
                t_rr = time.perf_counter()
                final_hits = reranker.rerank(query, deduped, top_k=top_k)
                rerank_ms = round((time.perf_counter() - t_rr) * 1000, 2)
            else:
                final_hits = deduped[:top_k]

            if stats_out is not None:
                stats_out.update({
                    "bm25_search_ms": bm25_ms,
                    "reranking_ms": rerank_ms,
                    "duplicate_chunks_removed": dups_removed,
                })
            return final_hits

        # 2. Dense retrieval (required for 'dense' and 'hybrid')
        dense_timings: Dict[str, float] = {}
        dense_hits = self._retrieve_dense(
            workspace_id=workspace_id,
            query=query,
            document_ids=document_ids,
            top_k=candidate_k,
            min_score=min_score,
            db=db,
            timings_out=dense_timings,
        )

        if search_mode == "dense":
            for h in dense_hits:
                h["bm25_score"] = None
                h["hybrid_score"] = None

            deduped, dups_removed = self.deduplicate_hits(dense_hits)
            rerank_ms = 0.0
            if should_rerank:
                t_rr = time.perf_counter()
                final_hits = reranker.rerank(query, deduped, top_k=top_k)
                rerank_ms = round((time.perf_counter() - t_rr) * 1000, 2)
            else:
                final_hits = deduped[:top_k]

            if stats_out is not None:
                stats_out.update({
                    "query_embedding_ms": dense_timings.get("query_embedding_ms", 0.0),
                    "vector_search_ms": dense_timings.get("vector_search_ms", 0.0),
                    "reranking_ms": rerank_ms,
                    "duplicate_chunks_removed": dups_removed,
                })
            return final_hits

        # 3. Hybrid mode: Dense + Sparse combined with Reciprocal Rank Fusion
        sparse_hits = []
        bm25_ms = 0.0
        if db is not None:
            t_bm25 = time.perf_counter()
            sparse_hits = bm25_retriever.search(
                workspace_id=workspace_id,
                query=query,
                document_ids=document_ids,
                top_k=candidate_k,
                db=db,
            )
            bm25_ms = round((time.perf_counter() - t_bm25) * 1000, 2)

        fused = self._reciprocal_rank_fusion(
            dense_hits=dense_hits,
            sparse_hits=sparse_hits,
            top_k=candidate_k,
        )

        # Deduplicate overlapping / near-duplicate chunks before reranking/trimming
        deduped, dups_removed = self.deduplicate_hits(fused)

        rerank_ms = 0.0
        if should_rerank:
            t_rr = time.perf_counter()
            final_hits = reranker.rerank(query, deduped, top_k=top_k)
            rerank_ms = round((time.perf_counter() - t_rr) * 1000, 2)
        else:
            final_hits = deduped[:top_k]

        if stats_out is not None:
            stats_out.update({
                "query_embedding_ms": dense_timings.get("query_embedding_ms", 0.0),
                "vector_search_ms": dense_timings.get("vector_search_ms", 0.0),
                "bm25_search_ms": bm25_ms,
                "reranking_ms": rerank_ms,
                "duplicate_chunks_removed": dups_removed,
            })

        with self._cache_lock:
            if len(self._retrieval_cache) > 128:
                self._retrieval_cache.clear()
            self._retrieval_cache[cache_key] = (time.time(), [dict(item) for item in final_hits])

        return final_hits

    def _retrieve_dense(
        self,
        workspace_id: str,
        query: str,
        document_ids: Optional[List[str]],
        top_k: int,
        min_score: float,
        db: Optional[Session],
        timings_out: Optional[Dict[str, float]] = None,
    ) -> List[Dict[str, Any]]:
        """Queries Qdrant for semantic similarity."""
        t_emb = time.perf_counter()
        query_vector = embedding_manager.embed_query(query)
        emb_ms = round((time.perf_counter() - t_emb) * 1000, 2)

        effective_doc_ids = document_ids
        completed_doc_names: Dict[str, str] = {}
        if db is not None:
            completed_q = db.query(Document.id, Document.file_name, Document.title).filter(
                Document.workspace_id == workspace_id,
                Document.status == "completed",
            )
            if document_ids:
                completed_q = completed_q.filter(Document.id.in_(document_ids))
            completed_rows = completed_q.all()
            if not completed_rows:
                if timings_out is not None:
                    timings_out["query_embedding_ms"] = emb_ms
                    timings_out["vector_search_ms"] = 0.0
                return []
            completed_doc_names = {r[0]: (r[1] or r[2] or "Document") for r in completed_rows}
            effective_doc_ids = list(completed_doc_names.keys())

        score_thresh = min_score if min_score > 0.0 else None

        t_vec = time.perf_counter()
        raw_hits = qdrant_store.search(
            query_vector=query_vector,
            workspace_id=workspace_id,
            document_ids=effective_doc_ids,
            top_k=top_k,
            score_threshold=score_thresh,
        )
        vec_ms = round((time.perf_counter() - t_vec) * 1000, 2)

        if timings_out is not None:
            timings_out["query_embedding_ms"] = emb_ms
            timings_out["vector_search_ms"] = vec_ms

        dense_items: List[Dict[str, Any]] = []
        for hit in raw_hits:
            if db is not None and hit.get("document_id") not in completed_doc_names:
                continue
            name = completed_doc_names.get(hit["document_id"]) or hit.get("document_name") or "Document"
            dense_items.append({
                "chunk_id": hit["chunk_id"],
                "document_id": hit["document_id"],
                "document_name": name,
                "page_number": hit["page_number"],
                "content": hit["content"],
                "token_count": hit.get("token_count", 0),
                "dense_score": round(float(hit["score"]), 4),
                "score": round(float(hit["score"]), 4),
                "point_id": hit.get("point_id"),
                "char_start": hit.get("char_start"),
                "char_end": hit.get("char_end"),
            })

        return dense_items

    def _reciprocal_rank_fusion(
        self,
        dense_hits: List[Dict[str, Any]],
        sparse_hits: List[Dict[str, Any]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """Merges ranked lists using Reciprocal Rank Fusion (RRF)."""
        combined: Dict[str, Dict[str, Any]] = {}
        rrf_scores: Dict[str, float] = {}

        for rank, hit in enumerate(dense_hits, start=1):
            cid = hit["chunk_id"]
            dense_rrf = self.dense_weight * (1.0 / (self.rrf_k + rank))
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + dense_rrf

            if cid not in combined:
                combined[cid] = dict(hit)
                combined[cid]["dense_score"] = hit.get("dense_score")
                combined[cid]["bm25_score"] = None
            else:
                combined[cid]["dense_score"] = hit.get("dense_score")

        for rank, hit in enumerate(sparse_hits, start=1):
            cid = hit["chunk_id"]
            sparse_rrf = self.sparse_weight * (1.0 / (self.rrf_k + rank))
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + sparse_rrf

            if cid not in combined:
                combined[cid] = dict(hit)
                combined[cid]["dense_score"] = None
                combined[cid]["bm25_score"] = hit.get("bm25_score")
            else:
                combined[cid]["bm25_score"] = hit.get("bm25_score")

        results: List[Dict[str, Any]] = []
        for cid, item in combined.items():
            fused_score = round(rrf_scores[cid], 5)
            item["hybrid_score"] = fused_score
            item["score"] = fused_score
            results.append(item)

        results.sort(key=lambda x: x["hybrid_score"], reverse=True)
        return results[:top_k]


# Global Hybrid Retriever singleton
hybrid_retriever = HybridRetriever()
