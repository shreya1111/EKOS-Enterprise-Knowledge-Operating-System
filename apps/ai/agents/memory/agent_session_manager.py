"""Agent session and conversation memory management (PostgreSQL-backed).

Mirrors `rag.memory.session_manager.SessionManager` exactly, but for
`AgentSession`/`AgentMessage` (Phase 4) instead of `ChatSession`/`ChatMessage`
(Phase 3).
"""
from typing import Optional, List
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from models import AgentSession, AgentMessage
from utils import logger, settings


class AgentSessionManager:
    """CRUD + conversation memory operations for multi-agent chat sessions."""

    def create_session(self, db: Session, organization_id: str, user_id: str, title: Optional[str] = None) -> AgentSession:
        session = AgentSession(
            id=str(uuid.uuid4()), organization_id=organization_id, user_id=user_id, title=title, message_count=0,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        logger.info("Agent session created", session_id=session.id, organization_id=organization_id)
        return session

    def get_session(self, db: Session, session_id: str, organization_id: str, user_id: str) -> Optional[AgentSession]:
        return db.query(AgentSession).filter(
            AgentSession.id == session_id,
            AgentSession.organization_id == organization_id,
            AgentSession.user_id == user_id,
            AgentSession.deleted_at.is_(None),
        ).first()

    def get_or_create_session(
        self, db: Session, organization_id: str, user_id: str, session_id: Optional[str] = None
    ) -> AgentSession:
        if session_id:
            session = self.get_session(db, session_id, organization_id, user_id)
            if session:
                return session
            logger.warning("Agent session not found, creating a new one", requested_session_id=session_id)
        return self.create_session(db, organization_id, user_id)

    def list_sessions(self, db: Session, organization_id: str, user_id: str, page: int = 1, page_size: int = 20):
        query = db.query(AgentSession).filter(
            AgentSession.organization_id == organization_id,
            AgentSession.user_id == user_id,
            AgentSession.deleted_at.is_(None),
        )
        total = query.count()
        sessions = query.order_by(AgentSession.updated_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return sessions, total

    def delete_session(self, db: Session, session_id: str, organization_id: str, user_id: str) -> bool:
        session = self.get_session(db, session_id, organization_id, user_id)
        if not session:
            return False
        session.deleted_at = datetime.utcnow()
        db.commit()
        logger.info("Agent session deleted", session_id=session_id)
        return True

    def add_message(
        self,
        db: Session,
        session: AgentSession,
        role: str,
        content: str,
        plan: Optional[list] = None,
        agent_outputs: Optional[dict] = None,
        tool_calls: Optional[list] = None,
        citations: Optional[list] = None,
        compliance_flags: Optional[list] = None,
        reviewer_feedback: Optional[str] = None,
        model_used: Optional[str] = None,
        provider_used: Optional[str] = None,
        latency_ms: Optional[int] = None,
    ) -> AgentMessage:
        message = AgentMessage(
            id=str(uuid.uuid4()), session_id=session.id, organization_id=session.organization_id,
            role=role, content=content, plan=plan, agent_outputs=agent_outputs, tool_calls=tool_calls,
            citations=citations, compliance_flags=compliance_flags, reviewer_feedback=reviewer_feedback,
            model_used=model_used, provider_used=provider_used, latency_ms=latency_ms,
        )
        db.add(message)
        session.message_count = (session.message_count or 0) + 1
        if role == "user" and not session.title:
            session.title = content[:80] + ("..." if len(content) > 80 else "")
        db.commit()
        db.refresh(message)
        return message

    def get_history(self, db: Session, session: AgentSession, max_turns: Optional[int] = None) -> List[AgentMessage]:
        max_turns = max_turns or settings.chat_history_max_turns
        messages = db.query(AgentMessage).filter(
            AgentMessage.session_id == session.id
        ).order_by(AgentMessage.created_at.desc()).limit(max_turns).all()
        return list(reversed(messages))

    def get_full_history(self, db: Session, session: AgentSession) -> List[AgentMessage]:
        return db.query(AgentMessage).filter(
            AgentMessage.session_id == session.id
        ).order_by(AgentMessage.created_at.asc()).all()

    def get_message(self, db: Session, message_id: str, session_id: str) -> Optional[AgentMessage]:
        return db.query(AgentMessage).filter(
            AgentMessage.id == message_id, AgentMessage.session_id == session_id,
        ).first()


# Global instance
agent_session_manager = AgentSessionManager()
