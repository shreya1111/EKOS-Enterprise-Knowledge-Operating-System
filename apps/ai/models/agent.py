"""Agent session, message, and execution trace models (Phase 4).

Mirrors `models/chat.py` conventions exactly (String(36) UUID primary keys,
`server_default=func.now()` timestamps, soft-delete via nullable
`deleted_at`) but for the multi-agent system rather than RAG chat. Kept as a
separate table set (`ai_agent_*`) rather than reusing `ai_chat_sessions`
since agent runs carry materially different metadata (task plans, tool call
traces, per-agent outputs) that would otherwise force nullable columns onto
the Phase 3 chat tables.
"""
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base


class AgentSession(Base):
    """A multi-agent conversation session (analogous to ChatSession)."""
    __tablename__ = "ai_agent_sessions"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)

    title = Column(String(512))
    is_active = Column(Boolean, default=True)
    message_count = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))

    messages = relationship(
        "AgentMessage", back_populates="session", cascade="all, delete-orphan",
        order_by="AgentMessage.created_at",
    )

    __table_args__ = ({"comment": "Multi-agent conversation sessions (Phase 4)"},)


class AgentMessage(Base):
    """A single turn in a multi-agent conversation, including the full execution trace."""
    __tablename__ = "ai_agent_messages"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), ForeignKey("ai_agent_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), nullable=False, index=True)

    role = Column(String(16), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)

    # Multi-agent metadata
    plan = Column(JSON)  # the planner's task breakdown
    agent_outputs = Column(JSON)  # per-agent output summaries
    tool_calls = Column(JSON)  # full tool call execution trace
    citations = Column(JSON)
    compliance_flags = Column(JSON)
    reviewer_feedback = Column(JSON)

    model_used = Column(String(128))
    provider_used = Column(String(64))
    latency_ms = Column(Integer)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session = relationship("AgentSession", back_populates="messages")


class AgentExecutionTrace(Base):
    """
    Fine-grained execution trace for a single agent run, one row per node
    execution (coordinator/planner/research/search/knowledge/compliance/
    summarization/reviewer). Used by the Agent Activity Panel / Execution
    Timeline in the frontend and for debugging orchestration issues.
    """
    __tablename__ = "ai_agent_execution_traces"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), nullable=False, index=True)
    message_id = Column(String(36), nullable=False, index=True)
    organization_id = Column(String(36), nullable=False, index=True)

    node_name = Column(String(64), nullable=False)  # e.g. "planner", "research_agent"
    status = Column(String(16), nullable=False)  # started | completed | failed | retried
    input_summary = Column(Text)
    output_summary = Column(Text)
    error_message = Column(Text)
    duration_ms = Column(Integer)
    retry_attempt = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
