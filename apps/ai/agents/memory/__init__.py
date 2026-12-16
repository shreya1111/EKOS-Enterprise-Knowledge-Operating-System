"""Multi-agent memory system.

- Session Memory / Conversation Memory: `agent_session_manager` (Postgres-backed,
  mirrors `rag.memory.session_manager`).
- Agent Memory / Task Memory: recorded per-turn on `AgentMessage.agent_outputs`
  /`AgentMessage.plan` (see `models.agent`) -- persisted history of what each
  agent produced and what tasks were planned, queryable via session history.
- Shared State: `agents.state.AgentState` (in-process, threaded through the
  LangGraph run).
- Checkpoint Memory: the LangGraph `InMemorySaver` configured in
  `agents.orchestrator.graph.get_compiled_graph` (survives retries/resumption
  within a single run).
"""
from .agent_session_manager import AgentSessionManager, agent_session_manager

__all__ = ["AgentSessionManager", "agent_session_manager"]
