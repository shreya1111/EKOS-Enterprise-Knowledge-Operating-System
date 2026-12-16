"""Typed shared state for the multi-agent LangGraph workflow.

Every agent node reads from and writes to this single `AgentState`
TypedDict -- this is what the task means by "every agent must communicate
through typed state" rather than passing ad-hoc positional arguments between
nodes. Fields using `Annotated[..., operator.add]` are LangGraph reducer
channels: when multiple parallel branches (fan-out via `Send`) return a
value for that key, LangGraph concatenates them automatically instead of
one branch overwriting another's result.
"""
from typing import TypedDict, List, Dict, Any, Optional, Annotated
import operator


def _merge_dicts(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    """Reducer for dict-valued channels written by multiple parallel agent
    branches (e.g. `agent_outputs` keyed by agent name)."""
    merged = dict(a or {})
    merged.update(b or {})
    return merged


class TaskSpec(TypedDict):
    """A single subtask produced by the Planner Agent."""
    id: str
    agent: str  # which agent node should execute this task: research | search | knowledge | compliance
    description: str
    status: str  # pending | running | completed | failed


class ToolCallRecord(TypedDict):
    """A single tool invocation record, used for the Tool Call Viewer."""
    tool_name: str
    agent: str
    arguments: Dict[str, Any]
    result_summary: str
    success: bool
    duration_ms: int


class AgentState(TypedDict):
    """Shared state threaded through every node in the multi-agent graph."""

    # Immutable request context
    organization_id: str
    user_id: str
    session_id: str
    query: str
    conversation_history: List[Dict[str, str]]  # [{"role": ..., "content": ...}]
    provider_name: Optional[str]
    model: Optional[str]

    # Planner output
    tasks: List[TaskSpec]

    # Parallel agent outputs, merged across fan-out branches
    agent_outputs: Annotated[Dict[str, str], _merge_dicts]
    graph_context: Annotated[List[Dict[str, Any]], operator.add]
    search_context: Annotated[List[Dict[str, Any]], operator.add]
    tool_calls: Annotated[List[ToolCallRecord], operator.add]
    compliance_flags: Annotated[List[str], operator.add]

    # Reviewer / final output
    draft_answer: str
    final_answer: str
    citations: List[Dict[str, Any]]
    reviewer_notes: str
    revision_count: int

    # Execution tracing (for the Execution Timeline UI)
    execution_trace: Annotated[List[Dict[str, Any]], operator.add]

    # Error handling
    errors: Annotated[List[str], operator.add]


def new_initial_state(
    organization_id: str,
    user_id: str,
    session_id: str,
    query: str,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    provider_name: Optional[str] = None,
    model: Optional[str] = None,
) -> AgentState:
    """Construct a fresh AgentState for a new agent run."""
    return AgentState(
        organization_id=organization_id,
        user_id=user_id,
        session_id=session_id,
        query=query,
        conversation_history=conversation_history or [],
        provider_name=provider_name,
        model=model,
        tasks=[],
        agent_outputs={},
        graph_context=[],
        search_context=[],
        tool_calls=[],
        compliance_flags=[],
        draft_answer="",
        final_answer="",
        citations=[],
        reviewer_notes="",
        revision_count=0,
        execution_trace=[],
        errors=[],
    )
