"""Chat session and message models for RAG conversational search (Phase 3)."""
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Enum as SQLEnum, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from .database import Base


class MessageRole(str, enum.Enum):
    """Chat message role."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatSession(Base):
    """A conversation session between a user and the RAG assistant."""
    __tablename__ = "ai_chat_sessions"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)

    title = Column(String(512))
    is_active = Column(Boolean, default=True)

    # Denormalized counters for quick listing
    message_count = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )

    __table_args__ = (
        {"comment": "Chat sessions for RAG conversational search"},
    )


class ChatMessage(Base):
    """A single message within a chat session."""
    __tablename__ = "ai_chat_messages"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), ForeignKey("ai_chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), nullable=False, index=True)

    role = Column(SQLEnum(MessageRole, values_callable=lambda roles: [role.value for role in roles]), nullable=False)
    content = Column(Text, nullable=False)

    # RAG metadata
    citations = Column(JSON)  # list of citation dicts
    retrieved_chunk_ids = Column(JSON)  # list of chunk ids used as context
    model_used = Column(String(128))
    provider_used = Column(String(64))
    token_count = Column(Integer)
    latency_ms = Column(Integer)

    # Regeneration / feedback
    is_regenerated = Column(Boolean, default=False)
    parent_message_id = Column(String(36))

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session = relationship("ChatSession", back_populates="messages")


class SearchQueryLog(Base):
    """Audit log of search/chat queries for analytics and rate limiting."""
    __tablename__ = "ai_search_query_logs"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)

    query_text = Column(Text, nullable=False)
    query_type = Column(String(32))  # search | chat
    intent = Column(String(64))
    filters = Column(JSON)

    result_count = Column(Integer, default=0)
    latency_ms = Column(Integer)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
