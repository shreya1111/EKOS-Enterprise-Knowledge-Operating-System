"""Conversational RAG chat API routes (Phase 3), including SSE streaming."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Optional

from api.dependencies import get_db, get_current_user, require_organization
from services.rag_service import rag_service
from rag.memory import session_manager
from rag.models import (
    ChatMessageRequest, ChatStreamRequest, ChatResponse, ChatHistoryResponse,
    ChatSessionListResponse,
)
from rag.cache import rate_limiter
from utils import logger, settings

from rag.llm.base_provider import ProviderConfigurationError

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatMessageRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Non-streaming conversational RAG turn. Creates a session if none provided."""
    allowed = await rate_limiter.is_allowed(
        bucket="chat", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.chat_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Chat rate limit exceeded")

    try:
        if request.regenerate_message_id:
            if not request.session_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="session_id is required to regenerate")

            return await rag_service.regenerate(
                db=db,
                organization_id=organization_id,
                user_id=current_user["user_id"],
                session_id=request.session_id,
                message_id=request.regenerate_message_id,
                provider_name=request.provider.value if request.provider else None,
                model=request.model,
            )

        return await rag_service.chat(
            db=db,
            organization_id=organization_id,
            user_id=current_user["user_id"],
            message=request.message,
            session_id=request.session_id,
            filters=request.filters,
            top_k=request.top_k,
            provider_name=request.provider.value if request.provider else None,
            model=request.model,
        )

    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=424, detail=str(exc)) from exc
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.error("Chat failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Chat request failed")


@router.post("/chat/stream")
async def chat_stream(
    request: ChatStreamRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Streaming conversational RAG turn via Server-Sent Events."""
    allowed = await rate_limiter.is_allowed(
        bucket="chat_stream", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.chat_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Chat rate limit exceeded")

    generator = rag_service.chat_stream(
        db=db,
        organization_id=organization_id,
        user_id=current_user["user_id"],
        message=request.message,
        session_id=request.session_id,
        filters=request.filters,
        top_k=request.top_k,
        provider_name=request.provider.value if request.provider else None,
        model=request.model,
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


@router.get("/chat/history", response_model=ChatHistoryResponse)
async def get_chat_history(
    session_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Get the full message history for a chat session."""
    session = session_manager.get_session(db, session_id, organization_id, current_user["user_id"])
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    messages = session_manager.get_full_history(db, session)

    return ChatHistoryResponse(
        session=session_manager.to_session_response(session),
        messages=[session_manager.to_message_response(m) for m in messages],
    )


@router.get("/chat/sessions", response_model=ChatSessionListResponse)
async def list_chat_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """List the current user's chat sessions."""
    sessions, total = session_manager.list_sessions(
        db, organization_id, current_user["user_id"], page=page, page_size=page_size
    )

    return ChatSessionListResponse(
        sessions=[session_manager.to_session_response(s) for s in sessions],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.delete("/chat/history")
async def delete_chat_history(
    session_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Delete a chat session and its history."""
    deleted = session_manager.delete_session(db, session_id, organization_id, current_user["user_id"])

    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    return {"success": True, "message": "Chat history deleted"}
