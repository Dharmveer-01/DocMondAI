import asyncio
import json
import re
import time
import uuid
import logging
from typing import List, Dict, Any, Optional, Tuple, AsyncGenerator
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.metrics import metrics_collector, QueryMetric
from app.models.conversation import Conversation, ChatMessage
from app.models.document import Document
from app.schemas.chat import (
    ChatQueryRequest,
    ChatQueryResponse,
    CitationItem,
)
from app.services.document_service import check_workspace_access
from app.services.indexing_queue import indexing_coordinator
from app.rag.hybrid_retriever import hybrid_retriever
from app.rag.prompt_builder import prompt_builder, MISSING_INFO_MESSAGES
from app.rag.response_guard import (
    StreamingRepetitionGuard,
    deduplicate_prose,
    enforce_language_compliance,
    contains_devanagari,
)
from app.llm.ollama_client import ollama_client, OllamaUnavailableError
from app.llm.gemini_client import gemini_client, GeminiUnavailableError

logger = logging.getLogger("docmind.rag")


def _is_broad_document_query(query: str) -> bool:
    """Detects queries asking for full-document summaries, unit overviews, MCQs, or question banks."""
    q = (query or "").lower()
    broad_cues = [
        "summarize the complete",
        "summarize the entire",
        "complete document",
        "entire document",
        "whole document",
        "full summary",
        "overall summary",
        "10 important question",
        "important questions",
        "10 mcq",
        "generate mcq",
        "explain unit ",
        "unit 1", "unit 2", "unit 3", "unit 4", "unit 5",
    ]
    return any(cue in q for cue in broad_cues)


class RAGService:
    """Orchestrates end-to-end RAG workflows: hybrid retrieval, deduplication,

    relevance gating, prompt construction, repetition/language guards, and LLM streaming.
    """

    def retrieve_context(
        self,
        workspace_id: str,
        query: str,
        document_ids: Optional[List[str]],
        top_k: int,
        db: Session,
        search_mode: Optional[str] = None,
        enable_rerank: Optional[bool] = None,
        stats_out: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[Dict[str, Any]], List[CitationItem], bool]:
        """Retrieves deduplicated, relevant document chunks and builds verifiable citations.

        Returns: (prompt_chunks, citations, is_document_summary)
        """
        mode = search_mode or ("hybrid" if settings.HYBRID_SEARCH_ENABLED else "dense")
        is_broad = _is_broad_document_query(query)

        if is_broad:
            overview_limit = max(top_k + 3, 7)
            hits = hybrid_retriever.retrieve_document_overview(
                workspace_id=workspace_id,
                query=query,
                document_ids=document_ids,
                max_chunks=overview_limit,
                db=db,
            )
            # If unit-specific overview didn't find anything or no completed docs, fallback to standard retrieval
            if not hits:
                is_broad = False

        if not is_broad:
            raw_hits = hybrid_retriever.retrieve(
                workspace_id=workspace_id,
                query=query,
                document_ids=document_ids,
                top_k=max(top_k, 4),
                search_mode=mode,
                min_score=0.0,
                enable_rerank=enable_rerank,
                db=db,
                stats_out=stats_out,
            )
            hits = hybrid_retriever.filter_relevant_hits(query, raw_hits)[:top_k]

        prompt_chunks: List[Dict[str, Any]] = []
        citations: List[CitationItem] = []

        for hit in hits:
            name = hit.get("document_name") or "Document"
            content = hit["content"]
            snippet = content[:250].strip() + ("..." if len(content) > 250 else "")

            prompt_chunks.append({
                "chunk_id": hit["chunk_id"],
                "document_id": hit["document_id"],
                "document_name": name,
                "page_number": hit["page_number"],
                "content": content,
                "score": hit["score"],
            })

            citations.append(
                CitationItem(
                    chunk_id=hit["chunk_id"],
                    document_id=hit["document_id"],
                    document_name=name,
                    page_number=hit["page_number"],
                    snippet=snippet,
                    score=round(
                        float(hit.get("dense_score") if hit.get("dense_score") is not None else hit["score"]),
                        4,
                    ),
                    char_start=hit.get("char_start"),
                    char_end=hit.get("char_end"),
                )
            )

        return prompt_chunks, citations, is_broad

    def get_conversation_history(
        self,
        conversation_id: str,
        db: Session,
        exclude_message_id: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """Retrieves previous turns of conversation history (excluding current turn)."""
        q = db.query(ChatMessage).filter(ChatMessage.conversation_id == conversation_id)
        if exclude_message_id:
            q = q.filter(ChatMessage.id != exclude_message_id)
        messages = q.order_by(ChatMessage.created_at.asc()).all()
        return [{"role": m.role, "content": m.content} for m in messages]

    def resolve_engine(
        self,
        request: ChatQueryRequest,
        conversation: Conversation,
    ) -> Tuple[str, str, str]:
        """Resolves target inference engine and enforces cloud privacy consent barriers."""
        req_mode = (request.ai_mode or conversation.ai_mode or "offline").lower()

        if req_mode == "online":
            if not request.cloud_privacy_consent:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cloud Privacy Consent Required: Sending document passages to Google Gemini requires explicit user consent. Please confirm your consent to proceed.",
                )
            if not gemini_client.is_configured:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Gemini API is not configured. Please set GEMINI_API_KEY in your server environment.",
                )
            target_model = request.model if (request.model and "gemini" in request.model) else gemini_client.default_model
            return "gemini", target_model, "online"

        elif req_mode == "auto":
            health = ollama_client.check_health(target_model=request.model)
            if health.get("is_available"):
                return "ollama", request.model or settings.OLLAMA_MODEL, "auto (local)"
            else:
                if not request.cloud_privacy_consent:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Local Ollama is offline. Automatic fallback to Google Gemini requires explicit cloud privacy consent. Please confirm your consent to proceed.",
                    )
                if not gemini_client.is_configured:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Local Ollama is offline and GEMINI_API_KEY is not configured. Start Ollama ('ollama serve') or configure GEMINI_API_KEY.",
                    )
                return "gemini", gemini_client.default_model, "auto (cloud-fallback)"

        else:
            # Offline mode (DEFAULT): 100% local, zero cloud transmission
            target_model = request.model if (request.model and "gemini" not in request.model) else settings.OLLAMA_MODEL
            return "ollama", target_model, "offline"

    def _post_process_answer(self, text: str, target_language: str) -> Tuple[str, bool]:
        """Applies repetition deduplication and language script compliance checks."""
        guarded = False
        cleaned = deduplicate_prose(text)
        if cleaned != text.strip():
            guarded = True
        compliant, lang_modified = enforce_language_compliance(cleaned, target_language)
        if lang_modified:
            guarded = True
        return compliant, guarded

    def execute_query(
        self,
        request: ChatQueryRequest,
        user_id: str,
        db: Session,
    ) -> ChatQueryResponse:
        """Executes a synchronous RAG query and records messages + telemetry in database."""
        check_workspace_access(request.workspace_id, user_id, db)

        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == request.conversation_id,
                Conversation.workspace_id == request.workspace_id,
            )
            .first()
        )
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found in this workspace.",
            )

        start_time = time.perf_counter()

        # 1. Fetch previous history BEFORE persisting current turn (prevents prompt duplication!)
        history = self.get_conversation_history(conversation.id, db)

        # 2. Save user query message
        user_msg = ChatMessage(
            conversation_id=conversation.id,
            role="user",
            content=request.query,
        )
        db.add(user_msg)
        db.commit()

        perf_mode = request.performance_mode or getattr(conversation, "performance_mode", None) or settings.DEFAULT_PERFORMANCE_MODE
        profile = settings.get_performance_profile(perf_mode)
        lang_pref = request.language or getattr(conversation, "language", None) or settings.DEFAULT_LANGUAGE
        resolved_lang = prompt_builder.resolve_language(request.query, lang_pref)
        resolved_style = prompt_builder.resolve_response_style(
            request.query, request.response_style, request.response_length
        )
        num_predict = prompt_builder.get_output_token_budget(
            resolved_style, perf_mode, request.response_length
        )
        num_ctx = int(profile.get("num_ctx", settings.OLLAMA_CONTEXT_WINDOW))
        top_k = int(profile.get("top_k", settings.RETRIEVAL_TOP_K))
        enable_rerank = request.enable_rerank if request.enable_rerank is not None else profile.get("enable_rerank", True)

        # 3. Retrieve document context & generate answer while giving interactive chat CPU priority
        retrieval_stats: Dict[str, Any] = {}
        gen_res: Dict[str, Any] = {}
        try:
            with indexing_coordinator.prioritize_chat():
                prompt_chunks, citations, is_summary = self.retrieve_context(
                    workspace_id=request.workspace_id,
                    query=request.query,
                    document_ids=request.document_ids,
                    top_k=top_k,
                    db=db,
                    search_mode=request.search_mode,
                    enable_rerank=enable_rerank,
                    stats_out=retrieval_stats,
                )

                # 4. If workspace has completed documents and none matched relevantly, return honest missing-info response
                has_indexed_docs = (
                    db.query(Document.id)
                    .filter(Document.workspace_id == request.workspace_id, Document.status == "completed")
                    .first()
                    is not None
                )

                t_ctx = time.perf_counter()
                system_prompt, user_prompt = prompt_builder.build_prompt(
                    query=request.query,
                    retrieved_chunks=prompt_chunks,
                    chat_history=history,
                    language=resolved_lang,
                    response_style=resolved_style,
                    response_length=request.response_length,
                    performance_mode=perf_mode,
                    is_document_summary=is_summary,
                )
                context_prep_ms = round((time.perf_counter() - t_ctx) * 1000, 2)

                # 5. Resolve engine and generate answer
                engine, target_model, effective_mode = self.resolve_engine(request, conversation)
                if not prompt_chunks and has_indexed_docs and not history:
                    answer_text = MISSING_INFO_MESSAGES.get(resolved_lang, MISSING_INFO_MESSAGES["hinglish"])
                    tokens_used = len(answer_text.split())
                elif engine == "gemini":
                    gen_res = gemini_client.generate(
                        prompt=user_prompt,
                        system_prompt=system_prompt,
                        model=target_model,
                        temperature=request.temperature,
                        max_output_tokens=num_predict,
                    )
                    answer_text = gen_res["text"]
                    tokens_used = gen_res.get("eval_count", 0) + gen_res.get("prompt_eval_count", 0)
                else:
                    gen_res = ollama_client.generate(
                        prompt=user_prompt,
                        system_prompt=system_prompt,
                        model=target_model,
                        temperature=request.temperature,
                        num_predict=num_predict,
                        num_ctx=num_ctx,
                    )
                    answer_text = gen_res["text"]
                    tokens_used = gen_res.get("eval_count", 0) + gen_res.get("prompt_eval_count", 0)
        except (OllamaUnavailableError, GeminiUnavailableError) as e:
            logger.error("LLM execution failed: %s", str(e))
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(e),
            )

        answer_text, was_guarded = self._post_process_answer(answer_text, resolved_lang)
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)

        # 6. Save assistant response with citations
        citations_data = [c.model_dump() for c in citations]
        assistant_msg = ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=answer_text,
            citations=citations_data,
            latency_ms=elapsed_ms,
            tokens_used=tokens_used,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)

        if conversation.title == "New Conversation":
            clean_title = request.query[:45].strip()
            if len(request.query) > 45:
                clean_title += "..."
            conversation.title = clean_title
            conversation.ai_mode = effective_mode
            db.commit()

        q_metric = QueryMetric(
            timestamp=time.time(),
            ai_mode=effective_mode,
            model=target_model,
            language=resolved_lang,
            response_style=resolved_style,
            performance_mode=perf_mode,
            query_embedding_ms=retrieval_stats.get("query_embedding_ms", 0.0),
            vector_search_ms=retrieval_stats.get("vector_search_ms", 0.0),
            bm25_search_ms=retrieval_stats.get("bm25_search_ms", 0.0),
            reranking_ms=retrieval_stats.get("reranking_ms", 0.0),
            context_prep_ms=context_prep_ms,
            model_load_ms=gen_res.get("load_duration_ms", 0.0),
            ttft_ms=float(elapsed_ms),
            total_response_ms=float(elapsed_ms),
            tokens_per_second=gen_res.get("tokens_per_second", 0.0),
            input_tokens=gen_res.get("prompt_eval_count", 0),
            output_tokens=gen_res.get("eval_count", 0),
            duplicate_chunks_removed=retrieval_stats.get("duplicate_chunks_removed", 0),
            retrieved_chunks_count=len(prompt_chunks),
            cache_hit=bool(retrieval_stats.get("cache_hit", False)),
            repetition_guarded=was_guarded,
        )
        metrics_collector.record_query(q_metric)

        return ChatQueryResponse(
            message_id=assistant_msg.id,
            conversation_id=conversation.id,
            role="assistant",
            content=answer_text,
            citations=citations,
            latency_ms=elapsed_ms,
            tokens_used=tokens_used,
            ai_mode=effective_mode,
            model=target_model,
            language=resolved_lang,
            response_style=resolved_style,
            metrics={
                "tokens_per_second": gen_res.get("tokens_per_second", 0.0),
                "duplicate_chunks_removed": retrieval_stats.get("duplicate_chunks_removed", 0),
                "retrieved_chunks": len(prompt_chunks),
            },
        )

    async def execute_streaming_query(
        self,
        request: ChatQueryRequest,
        user_id: str,
        db: Session,
        http_request: Optional[Any] = None,
    ) -> AsyncGenerator[str, None]:
        """Streams LLM tokens using SSE without blocking the FastAPI event loop."""
        check_workspace_access(request.workspace_id, user_id, db)

        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == request.conversation_id,
                Conversation.workspace_id == request.workspace_id,
            )
            .first()
        )
        if not conversation:
            yield f"event: error\ndata: {json.dumps({'error': 'Conversation not found.'})}\n\n"
            return

        start_time = time.perf_counter()
        req_id = request.request_id or str(uuid.uuid4())

        # 1. Fetch prior history BEFORE saving current turn
        history = self.get_conversation_history(conversation.id, db)

        user_msg = ChatMessage(
            conversation_id=conversation.id,
            role="user",
            content=request.query,
        )
        db.add(user_msg)
        db.commit()

        perf_mode = request.performance_mode or getattr(conversation, "performance_mode", None) or settings.DEFAULT_PERFORMANCE_MODE
        profile = settings.get_performance_profile(perf_mode)
        lang_pref = request.language or getattr(conversation, "language", None) or settings.DEFAULT_LANGUAGE
        resolved_lang = prompt_builder.resolve_language(request.query, lang_pref)
        resolved_style = prompt_builder.resolve_response_style(
            request.query, request.response_style, request.response_length
        )
        num_predict = prompt_builder.get_output_token_budget(
            resolved_style, perf_mode, request.response_length
        )
        num_ctx = int(profile.get("num_ctx", settings.OLLAMA_CONTEXT_WINDOW))
        top_k = int(profile.get("top_k", settings.RETRIEVAL_TOP_K))
        enable_rerank = request.enable_rerank if request.enable_rerank is not None else profile.get("enable_rerank", True)

        # Emit real processing stage
        yield f"event: status\ndata: {json.dumps({'stage': 'Searching relevant content...', 'request_id': req_id})}\n\n"

        # 2. Give interactive streaming chat CPU priority over background indexing throughout retrieval & generation
        retrieval_stats: Dict[str, Any] = {}
        accumulated_text: List[str] = []
        rep_guard = StreamingRepetitionGuard()
        cancel_event = ollama_client.register_cancellation(req_id)
        stream_metrics: Dict[str, Any] = {}
        was_cancelled = False

        with indexing_coordinator.prioritize_chat():
            prompt_chunks, citations, is_summary = await asyncio.to_thread(
                self.retrieve_context,
                request.workspace_id,
                request.query,
                request.document_ids,
                top_k,
                db,
                request.search_mode,
                enable_rerank,
                retrieval_stats,
            )

            citations_data = [c.model_dump() for c in citations]
            init_payload = {
                "conversation_id": conversation.id,
                "request_id": req_id,
                "citations": citations_data,
            }
            yield f"event: citations\ndata: {json.dumps(init_payload)}\n\n"

            t_ctx = time.perf_counter()
            system_prompt, user_prompt = prompt_builder.build_prompt(
                query=request.query,
                retrieved_chunks=prompt_chunks,
                chat_history=history,
                language=resolved_lang,
                response_style=resolved_style,
                response_length=request.response_length,
                performance_mode=perf_mode,
                is_document_summary=is_summary,
            )
            context_prep_ms = round((time.perf_counter() - t_ctx) * 1000, 2)

            # 3. Resolve engine
            try:
                engine, target_model, effective_mode = self.resolve_engine(request, conversation)
            except HTTPException as e:
                ollama_client.unregister_cancellation(req_id)
                yield f"event: error\ndata: {json.dumps({'error': e.detail})}\n\n"
                return

            yield f"event: status\ndata: {json.dumps({'stage': 'Generating answer...', 'request_id': req_id})}\n\n"

            has_indexed_docs = (
                db.query(Document.id)
                .filter(Document.workspace_id == request.workspace_id, Document.status == "completed")
                .first()
                is not None
            )

            try:
                if not prompt_chunks and has_indexed_docs and not history:
                    honest_msg = MISSING_INFO_MESSAGES.get(resolved_lang, MISSING_INFO_MESSAGES["hinglish"])
                    accumulated_text.append(honest_msg)
                    yield f"event: token\ndata: {json.dumps({'token': honest_msg})}\n\n"
                else:
                    token_gen = (
                        gemini_client.generate_stream(
                            prompt=user_prompt,
                            system_prompt=system_prompt,
                            model=target_model,
                            temperature=request.temperature,
                            max_output_tokens=num_predict,
                            cancel_event=cancel_event,
                        )
                        if engine == "gemini"
                        else ollama_client.generate_stream(
                            prompt=user_prompt,
                            system_prompt=system_prompt,
                            model=target_model,
                            temperature=request.temperature,
                            num_predict=num_predict,
                            num_ctx=num_ctx,
                            cancel_event=cancel_event,
                            metrics_out=stream_metrics,
                        )
                    )

                    async for token in token_gen:
                        if http_request is not None and await http_request.is_disconnected():
                            cancel_event.set()
                            was_cancelled = True
                            break
                        if cancel_event.is_set():
                            was_cancelled = True
                            break

                        if not rep_guard.feed(token):
                            cancel_event.set()
                            break

                        # If Hinglish is active and token contains Devanagari, transliterate prose token safely
                        out_tok = token
                        if resolved_lang == "hinglish" and contains_devanagari(out_tok):
                            out_tok, _ = enforce_language_compliance(out_tok, "hinglish")

                        accumulated_text.append(out_tok)
                        yield f"event: token\ndata: {json.dumps({'token': out_tok})}\n\n"

            except (OllamaUnavailableError, GeminiUnavailableError) as e:
                err_msg = str(e)
                logger.error("Streaming failed from LLM: %s", err_msg)
                ollama_client.unregister_cancellation(req_id)
                yield f"event: error\ndata: {json.dumps({'error': err_msg})}\n\n"
                return
            except asyncio.CancelledError:
                cancel_event.set()
                was_cancelled = True
            finally:
                ollama_client.unregister_cancellation(req_id)

        raw_content = "".join(accumulated_text)
        full_content, was_guarded = self._post_process_answer(raw_content, resolved_lang)
        if not full_content and was_cancelled:
            full_content = "(Generation stopped by user.)"

        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        tokens_used = stream_metrics.get("eval_count") or len(full_content.split())

        # Persist assistant message
        assistant_msg = ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=full_content,
            citations=citations_data,
            latency_ms=elapsed_ms,
            tokens_used=tokens_used,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)

        if conversation.title == "New Conversation":
            clean_title = request.query[:45].strip()
            if len(request.query) > 45:
                clean_title += "..."
            conversation.title = clean_title
            conversation.ai_mode = effective_mode
            db.commit()

        metrics_collector.record_query(
            QueryMetric(
                timestamp=time.time(),
                ai_mode=effective_mode,
                model=target_model,
                language=resolved_lang,
                response_style=resolved_style,
                performance_mode=perf_mode,
                query_embedding_ms=retrieval_stats.get("query_embedding_ms", 0.0),
                vector_search_ms=retrieval_stats.get("vector_search_ms", 0.0),
                bm25_search_ms=retrieval_stats.get("bm25_search_ms", 0.0),
                reranking_ms=retrieval_stats.get("reranking_ms", 0.0),
                context_prep_ms=context_prep_ms,
                model_load_ms=stream_metrics.get("load_duration_ms", 0.0),
                ttft_ms=stream_metrics.get("ttft_ms", float(elapsed_ms)),
                total_response_ms=float(elapsed_ms),
                tokens_per_second=stream_metrics.get("tokens_per_second", 0.0),
                input_tokens=stream_metrics.get("prompt_eval_count", 0),
                output_tokens=stream_metrics.get("eval_count", tokens_used),
                duplicate_chunks_removed=retrieval_stats.get("duplicate_chunks_removed", 0),
                retrieved_chunks_count=len(prompt_chunks),
                cache_hit=bool(retrieval_stats.get("cache_hit", False)),
                repetition_guarded=was_guarded or rep_guard.triggered,
            )
        )

        done_payload = {
            "message_id": assistant_msg.id,
            "request_id": req_id,
            "final_content": full_content if (was_guarded or rep_guard.triggered) else None,
            "latency_ms": elapsed_ms,
            "tokens_used": tokens_used,
            "tokens_per_second": stream_metrics.get("tokens_per_second", 0.0),
            "language": resolved_lang,
            "response_style": resolved_style,
            "cancelled": was_cancelled,
        }
        yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"


# Global RAG service singleton
rag_service = RAGService()
