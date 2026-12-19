import re
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("docmind.evaluation")

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "and", "or", "in", "on", "at", 
    "to", "for", "with", "by", "of", "from", "it", "this", "that", "these", "those",
    "as", "be", "has", "have", "had", "do", "does", "did", "can", "could", "should",
    "will", "would", "about", "into", "through", "after", "before", "between",
    "का", "के", "की", "है", "हैं", "था", "थी", "थे", "और", "या", "में", "से", "को", "पर"
}


class SentenceEvaluation(BaseModel):
    sentence: str
    is_grounded: bool
    overlap_ratio: float
    reason: str


class EvaluationResult(BaseModel):
    groundedness_score: float = Field(..., ge=0.0, le=1.0, description="Ratio of claims grounded in retrieved context")
    retrieval_relevance_score: float = Field(..., ge=0.0, le=1.0, description="Relevance of retrieved chunks to query")
    citation_accuracy_score: float = Field(..., ge=0.0, le=1.0, description="Accuracy of cited passages and page references")
    overall_score: float = Field(..., ge=0.0, le=100.0, description="Composite RAG quality score (0-100)")
    verdict: str = Field(..., description="Evaluation summary verdict")
    sentence_breakdown: List[SentenceEvaluation] = []
    hallucination_warnings: List[str] = []
    retrieved_chunks_count: int = 0
    citations_count: int = 0


class RAGEvaluator:
    """Evaluates RAG pipeline outputs for answer groundedness, context relevance,

    and citation attribution accuracy.
    """

    def evaluate(
        self,
        query: str,
        response_text: str,
        retrieved_chunks: List[Dict[str, Any]],
        citations: Optional[List[Dict[str, Any]]] = None
    ) -> EvaluationResult:
        """Runs comprehensive RAG groundedness, relevance, and citation evaluation."""
        if not response_text.strip():
            return EvaluationResult(
                groundedness_score=0.0,
                retrieval_relevance_score=0.0,
                citation_accuracy_score=0.0,
                overall_score=0.0,
                verdict="Empty Response",
                sentence_breakdown=[],
                hallucination_warnings=["Response text was empty."],
                retrieved_chunks_count=len(retrieved_chunks),
                citations_count=len(citations or [])
            )

        # 1. Aggregate context text from retrieved chunks
        context_corpus = " ".join([c.get("content", "") for c in retrieved_chunks]).lower()
        context_words = set(self._extract_words(context_corpus))

        # 2. Evaluate Groundedness sentence by sentence
        sentences = self._split_sentences(response_text)
        sentence_evals: List[SentenceEvaluation] = []
        hallucinations: List[str] = []
        grounded_count = 0

        for sent in sentences:
            sent_words = [w for w in self._extract_words(sent) if w not in STOPWORDS]
            if not sent_words:
                # Trivial or transitional phrase
                sentence_evals.append(SentenceEvaluation(
                    sentence=sent,
                    is_grounded=True,
                    overlap_ratio=1.0,
                    reason="Structural/conversational phrase."
                ))
                grounded_count += 1
                continue

            # Calculate content word overlap
            matches = sum(1 for w in sent_words if w in context_words)
            overlap = matches / len(sent_words)

            # Check if sentence is substantially supported (>= 50% content words in context or phrase match)
            is_supported = (overlap >= 0.50) or (sent.lower()[:30] in context_corpus)

            if is_supported:
                grounded_count += 1
                sentence_evals.append(SentenceEvaluation(
                    sentence=sent,
                    is_grounded=True,
                    overlap_ratio=round(overlap, 2),
                    reason=f"Grounded ({int(overlap * 100)}% content words match retrieved context)."
                ))
            else:
                hallucinations.append(sent)
                sentence_evals.append(SentenceEvaluation(
                    sentence=sent,
                    is_grounded=False,
                    overlap_ratio=round(overlap, 2),
                    reason=f"Potential ungrounded claim ({int(overlap * 100)}% context match)."
                ))

        groundedness = round(grounded_count / (len(sentences) or 1), 3)

        # 3. Evaluate Retrieval Relevance
        query_words = [w for w in self._extract_words(query) if w not in STOPWORDS]
        relevance_scores: List[float] = []

        for chunk in retrieved_chunks:
            chunk_content = (chunk.get("content") or "").lower()
            # If dense score or hybrid score is provided, use it
            score = chunk.get("dense_score") or chunk.get("score")
            if score is not None and isinstance(score, (int, float)) and score > 0.0:
                relevance_scores.append(min(1.0, float(score)))
            elif query_words:
                # Word match ratio
                matches = sum(1 for w in query_words if w in chunk_content)
                ratio = matches / len(query_words)
                relevance_scores.append(min(1.0, ratio))
            else:
                relevance_scores.append(0.5)

        avg_relevance = round(sum(relevance_scores) / (len(relevance_scores) or 1), 3) if relevance_scores else 0.0

        # 4. Evaluate Citation Accuracy
        citation_list = citations or []
        citation_score = 1.0
        if citation_list:
            valid_citations = 0
            for cit in citation_list:
                snippet = (cit.get("snippet") or "").lower().replace("...", "").strip()
                page = cit.get("page_number", 0)
                # Check if snippet exists in retrieved context and page number is valid
                if page >= 1 and (not snippet or snippet[:40] in context_corpus):
                    valid_citations += 1
            citation_score = round(valid_citations / len(citation_list), 3)

        # 5. Composite Score & Verdict
        composite = round((0.45 * groundedness + 0.35 * avg_relevance + 0.20 * citation_score) * 100, 1)

        if composite >= 80.0:
            verdict = "Excellent - High Groundedness & Verifiable Citations"
        elif composite >= 60.0:
            verdict = "Good - Grounded with Minor Context Gaps"
        elif composite >= 40.0:
            verdict = "Borderline - Partial Context Support"
        else:
            verdict = "Hallucination Risk - Unsupported Claims Detected"

        return EvaluationResult(
            groundedness_score=groundedness,
            retrieval_relevance_score=avg_relevance,
            citation_accuracy_score=citation_score,
            overall_score=composite,
            verdict=verdict,
            sentence_breakdown=sentence_evals,
            hallucination_warnings=hallucinations,
            retrieved_chunks_count=len(retrieved_chunks),
            citations_count=len(citation_list)
        )

    def _split_sentences(self, text: str) -> List[str]:
        """Splits paragraph text into sentences preserving Hindi purna viram (|) and English stops."""
        raw = re.split(r"(?<=[.!?।])\s+", text.strip())
        return [s.strip() for s in raw if len(s.strip()) > 5]

    def _extract_words(self, text: str) -> List[str]:
        """Extracts words from text including English and Devanagari Hindi."""
        return re.findall(r"[\w\u0900-\u097F]+", text.lower())


# Global singleton evaluator
rag_evaluator = RAGEvaluator()
