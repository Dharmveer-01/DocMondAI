import os
import re
import logging
from typing import List, Dict, Any, Optional

from app.core.config import settings

logger = logging.getLogger("docmind.rag.reranker")


class CrossEncoderReranker:
    """Second-stage neural cross-encoder reranker for high-precision passage relevance.

    Evaluates (query, passage) pairs using cross-attention or lightweight CPU proximity
    scoring to reorder top candidates retrieved from dense and sparse stages.
    """

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.RERANKER_MODEL_NAME
        self._model = None
        self._load_attempted = False

    def _get_model(self):
        """Lazy loader for SentenceTransformers CrossEncoder on CPU."""
        if self._model is not None:
            return self._model
        if self._load_attempted:
            return None

        self._load_attempted = True
        try:
            from sentence_transformers import CrossEncoder
            logger.info("Initializing CrossEncoder reranker with model '%s' on CPU...", self.model_name)
            self._model = CrossEncoder(
                self.model_name,
                device="cpu",
                max_length=512
            )
            logger.info("CrossEncoder reranker loaded successfully.")
            return self._model
        except Exception as e:
            logger.warning(
                "Could not initialize CrossEncoder model '%s' (%s). "
                "Will use high-efficiency lexical proximity reranker fallback.",
                self.model_name,
                str(e)
            )
            return None

    def rerank(
        self,
        query: str,
        items: List[Dict[str, Any]],
        top_k: int = 5,
        force_neural: bool = False
    ) -> List[Dict[str, Any]]:
        """Reranks candidate retrieved chunks.

        If settings.RERANKING_ENABLED or force_neural is True, applies neural cross-encoder.
        Otherwise applies term-proximity and exact coverage boost.
        """
        if not items or not query.strip():
            return items[:top_k]

        should_use_neural = force_neural or settings.RERANKING_ENABLED

        if should_use_neural:
            model = self._get_model()
            if model is not None:
                try:
                    pairs = [[query, item.get("content", "")] for item in items]
                    scores = model.predict(pairs)
                    reranked = []
                    for item, score in zip(items, scores):
                        res = dict(item)
                        res["rerank_score"] = round(float(score), 4)
                        reranked.append(res)
                    reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
                    return reranked[:top_k]
                except Exception as e:
                    logger.error("Neural cross-encoder scoring failed: %s. Using fallback.", str(e))

        # Fast lexical term proximity & exact match coverage fallback
        return self._lexical_proximity_rerank(query, items, top_k)

    def _lexical_proximity_rerank(
        self,
        query: str,
        items: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Computes a composite score incorporating:

        1. Base score (dense / sparse / RRF)
        2. Exact query phrase presence (+0.25 bonus)
        3. Token coverage ratio (+0.15 * coverage)
        4. Positional compactness bonus
        """
        query_clean = query.strip().lower()
        query_words = [w for w in re.findall(r"[\w\u0900-\u097F]+", query_clean) if len(w) >= 2]

        scored_items = []
        for item in items:
            content = (item.get("content") or "").lower()
            base_score = float(item.get("score") or item.get("hybrid_score") or item.get("dense_score") or 0.0)

            # Exact phrase match boost
            phrase_boost = 0.25 if query_clean in content else 0.0

            # Token coverage boost
            if query_words:
                matches = sum(1 for w in query_words if w in content)
                coverage_boost = 0.20 * (matches / len(query_words))
            else:
                coverage_boost = 0.0

            # Proximity boost: if multiple query words appear close to each other
            proximity_boost = 0.0
            if len(query_words) >= 2 and matches >= 2:
                positions = []
                for w in query_words:
                    pos = content.find(w)
                    if pos != -1:
                        positions.append(pos)
                if len(positions) >= 2:
                    positions.sort()
                    span = positions[-1] - positions[0]
                    if span < 120:  # Words appear in tight vicinity
                        proximity_boost = 0.10

            composite_score = base_score + phrase_boost + coverage_boost + proximity_boost
            res = dict(item)
            res["rerank_score"] = round(composite_score, 4)
            scored_items.append(res)

        scored_items.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored_items[:top_k]


# Global cross-encoder reranker instance
reranker = CrossEncoderReranker()
