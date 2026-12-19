import logging
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import get_db, get_current_active_user
from app.core.config import settings
from app.models.user import User
from app.models.conversation import Conversation, ChatMessage
from app.schemas.chat import (
    ConversationCreate,
    ConversationResponse,
    ConversationDetailResponse,
    ChatMessageResponse,
    ChatQueryRequest,
    ChatQueryResponse,
    OllamaStatusResponse,
    GeminiStatusResponse,
)
from app.services.document_service import check_workspace_access
from app.services.rag_service import rag_service
from app.llm.ollama_client import ollama_client
from app.llm.gemini_client import gemini_client

logger = logging.getLogger("docmind.api.chat")

router = APIRouter()


@router.get("/ollama/status", response_model=OllamaStatusResponse)
def get_ollama_status() -> OllamaStatusResponse:
    """Checks whether the local Ollama daemon is reachable and lists installed models."""
    health = ollama_client.check_health()
    return OllamaStatusResponse(**health)


@router.get("/gemini/status", response_model=GeminiStatusResponse)
def get_gemini_status() -> GeminiStatusResponse:
    """Checks whether online Gemini API is configured and provides privacy notices."""
    health = gemini_client.check_health()
    return GeminiStatusResponse(**health)


@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(
    workspace_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> List[ConversationResponse]:
    """Lists all conversations within a workspace for the active user."""
    check_workspace_access(workspace_id, current_user.id, db)

    conversations = (
        db.query(Conversation)
        .filter(Conversation.workspace_id == workspace_id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )

    conv_ids = [c.id for c in conversations]
    counts_map: Dict[str, int] = {}
    if conv_ids:
        rows = (
            db.query(ChatMessage.conversation_id, func.count(ChatMessage.id))
            .filter(ChatMessage.conversation_id.in_(conv_ids))
            .group_by(ChatMessage.conversation_id)
            .all()
        )
        counts_map = {cid: int(cnt) for cid, cnt in rows}

    results: List[ConversationResponse] = []
    for conv in conversations:
        results.append(
            ConversationResponse(
                id=conv.id,
                workspace_id=conv.workspace_id,
                user_id=conv.user_id,
                title=conv.title,
                ai_mode=conv.ai_mode,
                selected_model=conv.selected_model,
                language=conv.language or settings.DEFAULT_LANGUAGE,
                performance_mode=conv.performance_mode or settings.DEFAULT_PERFORMANCE_MODE,
                message_count=counts_map.get(conv.id, 0),
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
        )

    return results


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Creates a new conversation in the specified workspace."""
    check_workspace_access(payload.workspace_id, current_user.id, db)

    conv = Conversation(
        workspace_id=payload.workspace_id,
        user_id=current_user.id,
        title=payload.title or "New Conversation",
        ai_mode=payload.ai_mode or settings.DEFAULT_AI_MODE,
        selected_model=payload.selected_model or settings.OLLAMA_MODEL,
        language=payload.language or settings.DEFAULT_LANGUAGE,
        performance_mode=payload.performance_mode or settings.DEFAULT_PERFORMANCE_MODE,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return ConversationResponse(
        id=conv.id,
        workspace_id=conv.workspace_id,
        user_id=conv.user_id,
        title=conv.title,
        ai_mode=conv.ai_mode,
        selected_model=conv.selected_model,
        language=conv.language,
        performance_mode=conv.performance_mode,
        message_count=0,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Fetches a conversation with its complete chronological chat history."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    check_workspace_access(conv.workspace_id, current_user.id, db)

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )

    msg_responses = [ChatMessageResponse.model_validate(m) for m in messages]

    return ConversationDetailResponse(
        id=conv.id,
        workspace_id=conv.workspace_id,
        user_id=conv.user_id,
        title=conv.title,
        ai_mode=conv.ai_mode,
        selected_model=conv.selected_model,
        language=conv.language or settings.DEFAULT_LANGUAGE,
        performance_mode=conv.performance_mode or settings.DEFAULT_PERFORMANCE_MODE,
        message_count=len(msg_responses),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=msg_responses,
    )


@router.post("/conversations/{conversation_id}/clear")
def clear_conversation_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Clears all messages inside a conversation without deleting the conversation itself."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    check_workspace_access(conv.workspace_id, current_user.id, db)

    deleted = db.query(ChatMessage).filter(ChatMessage.conversation_id == conv.id).delete()
    conv.title = "New Conversation"
    db.commit()

    return {"message": "Conversation cleared.", "id": conversation_id, "deleted_messages": deleted}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Deletes a conversation and cascades all associated messages."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    check_workspace_access(conv.workspace_id, current_user.id, db)

    db.delete(conv)
    db.commit()

    return {"message": "Conversation deleted successfully", "id": conversation_id}


@router.post("/query", response_model=ChatQueryResponse)
def execute_rag_query(
    request: ChatQueryRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ChatQueryResponse:
    """Executes a synchronous RAG query against documents in the workspace."""
    return rag_service.execute_query(request=request, user_id=current_user.id, db=db)


@router.post("/stream")
def execute_rag_stream(
    request: ChatQueryRequest,
    http_request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Executes a streaming RAG query yielding Server-Sent Events (SSE) tokens."""
    generator = rag_service.execute_streaming_query(
        request=request,
        user_id=current_user.id,
        db=db,
        http_request=http_request,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/cancel/{request_id}")
def cancel_active_generation(
    request_id: str,
    current_user: User = Depends(get_current_active_user),
) -> Dict[str, Any]:
    """Cancels an active streaming LLM generation request by request_id."""
    cancelled = ollama_client.cancel_request(request_id)
    return {"request_id": request_id, "cancelled": cancelled}
