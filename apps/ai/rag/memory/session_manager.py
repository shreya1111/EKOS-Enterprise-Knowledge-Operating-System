"""Chat session and conversation memory management (PostgreSQL-backed).

Follows the same service-layer conventions as `services/document_service.py`:
plain methods taking a `Session`, raising `ValueError` for not-found cases
(translated to 404 in the route layer).
"""
from typing import Optional, List
import uuid
import math
from datetime import datetime

from sqlalchemy.orm import Session

from models import ChatSession, ChatMessage, MessageRole
from rag.models import ChatMessageResponse, ChatSessionResponse, ChatMessageRole, Citation
from utils import logger, settings


class SessionManager:
    """CRUD + conversation memory operations for chat sessions."""

    def create_session(self, db: Session, organization_id: str, user_id: str, title: Optional[str] = None) -> ChatSession:
        """Create a new chat session."""
        session = ChatSession(
            id=str(uuid.uuid4()),
            organization_id=organization_id,
            user_id=user_id,
            title=title,
            message_count=0,
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        logger.info("Chat session created", session_id=session.id, organization_id=organization_id)
        return session

    def get_session(self, db: Session, session_id: str, organization_id: str, user_id: str) -> Optional[ChatSession]:
        """Get a session, scoped to organization AND owning user."""
        return db.query(ChatSession).filter(
            ChatSession.id == session_id,
            ChatSession.organization_id == organization_id,
            ChatSession.user_id == user_id,
            ChatSession.deleted_at.is_(None),
        ).first()

    def get_or_create_session(
        self, db: Session, organization_id: str, user_id: str, session_id: Optional[str] = None
    ) -> ChatSession:
        """Get an existing session or create a new one if session_id is None/not found."""
        if session_id:
            session = self.get_session(db, session_id, organization_id, user_id)
            if session:
                return session
            logger.warning("Session not found, creating a new one", requested_session_id=session_id)

        return self.create_session(db, organization_id, user_id)

    def list_sessions(
        self, db: Session, organization_id: str, user_id: str, page: int = 1, page_size: int = 20
    ):
        """List a user's chat sessions, most recently updated first."""
        query = db.query(ChatSession).filter(
            ChatSession.organization_id == organization_id,
            ChatSession.user_id == user_id,
            ChatSession.deleted_at.is_(None),
        )

        total = query.count()
        sessions = query.order_by(ChatSession.updated_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        return sessions, total

    def delete_session(self, db: Session, session_id: str, organization_id: str, user_id: str) -> bool:
        """Soft-delete a chat session and its history."""
        session = self.get_session(db, session_id, organization_id, user_id)
        if not session:
            return False

        session.deleted_at = datetime.utcnow()
        db.commit()

        logger.info("Chat session deleted", session_id=session_id)
        return True

    def add_message(
        self,
        db: Session,
        session: ChatSession,
        role: MessageRole,
        content: str,
        citations: Optional[List[Citation]] = None,
        retrieved_chunk_ids: Optional[List[str]] = None,
        model_used: Optional[str] = None,
        provider_used: Optional[str] = None,
        token_count: Optional[int] = None,
        latency_ms: Optional[int] = None,
        parent_message_id: Optional[str] = None,
        is_regenerated: bool = False,
    ) -> ChatMessage:
        """Persist a single message (user or assistant) to a session."""
        message = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session.id,
            organization_id=session.organization_id,
            role=role,
            content=content,
            citations=[c.dict() for c in citations] if citations else None,
            retrieved_chunk_ids=retrieved_chunk_ids,
            model_used=model_used,
            provider_used=provider_used,
            token_count=token_count,
            latency_ms=latency_ms,
            parent_message_id=parent_message_id,
            is_regenerated=is_regenerated,
        )

        db.add(message)

        session.message_count = (session.message_count or 0) + 1

        # Auto-title the session from the first user message
        if role == MessageRole.USER and not session.title:
            session.title = content[:80] + ("..." if len(content) > 80 else "")

        db.commit()
        db.refresh(message)

        return message

    def get_history(
        self, db: Session, session: ChatSession, max_turns: Optional[int] = None
    ) -> List[ChatMessage]:
        """Get recent conversation history for a session, bounded by max_turns."""
        max_turns = max_turns or settings.chat_history_max_turns

        messages = db.query(ChatMessage).filter(
            ChatMessage.session_id == session.id
        ).order_by(ChatMessage.created_at.desc()).limit(max_turns).all()

        return list(reversed(messages))

    def get_full_history(self, db: Session, session: ChatSession) -> List[ChatMessage]:
        """Get the full conversation history for a session (for the /chat/history endpoint)."""
        return db.query(ChatMessage).filter(
            ChatMessage.session_id == session.id
        ).order_by(ChatMessage.created_at.asc()).all()

    def get_message(self, db: Session, message_id: str, session_id: str) -> Optional[ChatMessage]:
        """Get a specific message within a session (used for regeneration)."""
        return db.query(ChatMessage).filter(
            ChatMessage.id == message_id,
            ChatMessage.session_id == session_id,
        ).first()

    @staticmethod
    def to_message_response(message: ChatMessage) -> ChatMessageResponse:
        """Convert an ORM ChatMessage into the API response schema."""
        citations = None
        if message.citations:
            citations = [Citation(**c) for c in message.citations]

        return ChatMessageResponse(
            id=message.id,
            session_id=message.session_id,
            role=ChatMessageRole(message.role.value),
            content=message.content,
            citations=citations,
            model_used=message.model_used,
            provider_used=message.provider_used,
            token_count=message.token_count,
            latency_ms=message.latency_ms,
            created_at=message.created_at,
        )

    @staticmethod
    def to_session_response(session: ChatSession) -> ChatSessionResponse:
        """Convert an ORM ChatSession into the API response schema."""
        return ChatSessionResponse(
            id=session.id,
            title=session.title,
            message_count=session.message_count or 0,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )


# Global instance
session_manager = SessionManager()
