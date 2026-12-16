"""Multi-agent chat service: orchestrates the LangGraph agent workflow,
persists conversation history, and adapts graph output into API responses.

Mirrors `services/rag_service.py` conventions: a plain class with async
methods taking `db: Session`, raising `ValueError` for not-found conditions
(translated to 404 in the route layer).
"""
from typing import Optional, List
import time
import uuid

from sqlalchemy.orm import Session

from models import AgentSession
from agents.memory import agent_session_manager
from agents.orchestrator import get_compiled_graph
from agents.state import new_initial_state
from agents.planner import planner_agent
from agents.models import (
    AgentChatResponse, AgentPlanResponse, TaskSpecResponse, ToolCallResponse, ExecutionTraceEntry,
    AgentMessageResponse, AgentHistoryResponse, AgentSessionListResponse, AgentStateResponse, AgentSessionResponse,
)
from utils import logger, settings


class AgentService:
    """Coordinates the full multi-agent pipeline for the /agents/* endpoints."""

    def _history_as_messages(self, db: Session, session: AgentSession) -> List[dict]:
        history = agent_session_manager.get_history(db, session)
        return [{"role": m.role, "content": m.content} for m in history]

    async def chat(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        provider_name: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AgentChatResponse:
        """Run the full multi-agent workflow for a user turn and persist the result."""
        start = time.perf_counter()

        session = agent_session_manager.get_or_create_session(db, organization_id, user_id, session_id)
        history = self._history_as_messages(db, session)

        agent_session_manager.add_message(db, session, "user", message)

        initial_state = new_initial_state(
            organization_id=organization_id, user_id=user_id, session_id=session.id,
            query=message, conversation_history=history, provider_name=provider_name, model=model,
        )

        app = get_compiled_graph()
        run_config = {
            "configurable": {"thread_id": str(uuid.uuid4()), "db": db},
            "recursion_limit": 50,
        }

        try:
            result = await app.ainvoke(initial_state, config=run_config)
        except Exception as e:
            logger.error("Multi-agent workflow failed", organization_id=organization_id, error=str(e))
            result = {
                "final_answer": (
                    "I'm sorry, something went wrong while processing your request across the "
                    "agent workflow. Please try again in a moment."
                ),
                "tasks": [], "agent_outputs": {}, "tool_calls": [], "citations": [],
                "compliance_flags": [], "execution_trace": [], "errors": [str(e)],
            }

        final_answer = result.get("final_answer") or result.get("draft_answer") or "I couldn't produce a response."
        latency_ms = int((time.perf_counter() - start) * 1000)

        assistant_message = agent_session_manager.add_message(
            db, session, "assistant", final_answer,
            plan=result.get("tasks", []),
            agent_outputs=result.get("agent_outputs", {}),
            tool_calls=result.get("tool_calls", []),
            citations=result.get("citations", []),
            compliance_flags=result.get("compliance_flags", []),
            reviewer_feedback=result.get("reviewer_notes"),
            model_used=model,
            provider_used=provider_name or settings.agent_llm_provider,
            latency_ms=latency_ms,
        )

        return AgentChatResponse(
            session_id=session.id,
            message_id=assistant_message.id,
            answer=final_answer,
            tasks=[TaskSpecResponse(**t) for t in result.get("tasks", [])],
            agent_outputs=result.get("agent_outputs", {}),
            tool_calls=[ToolCallResponse(**tc) for tc in result.get("tool_calls", [])],
            citations=result.get("citations", []),
            compliance_flags=result.get("compliance_flags", []),
            execution_trace=[ExecutionTraceEntry(**e) for e in result.get("execution_trace", [])],
            errors=result.get("errors", []),
            latency_ms=latency_ms,
        )

    async def plan(self, message: str, conversation_history: Optional[List[dict]] = None) -> AgentPlanResponse:
        """Planning-only entry point (POST /agents/plan) -- no agent execution."""
        tasks = await planner_agent.plan(query=message, conversation_history=conversation_history or [])
        return AgentPlanResponse(tasks=[TaskSpecResponse(**t) for t in tasks])

    def get_history(self, db: Session, session_id: str, organization_id: str, user_id: str) -> AgentHistoryResponse:
        session = agent_session_manager.get_session(db, session_id, organization_id, user_id)
        if not session:
            raise ValueError("Session not found")

        messages = agent_session_manager.get_full_history(db, session)

        return AgentHistoryResponse(
            session=AgentSessionResponse.from_orm(session),
            messages=[AgentMessageResponse.from_orm(m) for m in messages],
        )

    def list_sessions(self, db: Session, organization_id: str, user_id: str, page: int = 1, page_size: int = 20) -> AgentSessionListResponse:
        sessions, total = agent_session_manager.list_sessions(db, organization_id, user_id, page=page, page_size=page_size)
        return AgentSessionListResponse(
            sessions=[AgentSessionResponse.from_orm(s) for s in sessions], total=total, page=page, page_size=page_size,
        )

    def delete_history(self, db: Session, session_id: str, organization_id: str, user_id: str) -> bool:
        return agent_session_manager.delete_session(db, session_id, organization_id, user_id)

    def get_state(self, db: Session, session_id: str, organization_id: str, user_id: str) -> AgentStateResponse:
        session = agent_session_manager.get_session(db, session_id, organization_id, user_id)
        if not session:
            raise ValueError("Session not found")

        messages = agent_session_manager.get_full_history(db, session)
        last_assistant = next((m for m in reversed(messages) if m.role == "assistant"), None)

        if last_assistant is None:
            return AgentStateResponse(session_id=session_id)

        return AgentStateResponse(
            session_id=session_id,
            last_message_id=last_assistant.id,
            tasks=[TaskSpecResponse(**t) for t in (last_assistant.plan or [])],
            agent_outputs=last_assistant.agent_outputs or {},
            execution_trace=[],  # execution_trace is not persisted per-message (see AgentExecutionTrace model for fine-grained traces)
        )


# Global instance
agent_service = AgentService()
