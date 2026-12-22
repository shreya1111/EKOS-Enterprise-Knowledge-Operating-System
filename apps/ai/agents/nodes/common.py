"""Shared helpers for agent node implementations."""
import time
from typing import Any, Dict

from agents.state import AgentState, ToolCallRecord
from agents.tools import tool_registry
from utils import logger


async def call_tool(state: AgentState, agent_name: str, tool_name: str, **kwargs) -> Any:
    """Invoke a registered tool and return its data, while producing a
    ToolCallRecord dict suitable for appending to state['tool_calls'].

    Returns (data, tool_call_record). Callers append the record themselves
    to their node's returned partial-state dict, since node functions must
    return plain dicts for LangGraph's state reducers to merge correctly.
    """
    tool = tool_registry.get(tool_name)
    result = await tool.run(**kwargs)

    record = ToolCallRecord(
        tool_name=tool_name,
        agent=agent_name,
        arguments={k: v for k, v in kwargs.items() if k not in ("db",)},  # never serialize db session
        result_summary=result.summary,
        success=result.success,
        duration_ms=result.duration_ms,
    )

    if not result.success:
        logger.warning("Agent tool call failed", agent=agent_name, tool=tool_name, error=result.error)

    return result.data, record


def trace_event(node_name: str, status: str, input_summary: str = "", output_summary: str = "",
                 error_message: str = "", duration_ms: int = 0) -> Dict[str, Any]:
    """Build a single execution_trace entry."""
    return {
        "node_name": node_name,
        "status": status,
        "input_summary": input_summary[:300],
        "output_summary": output_summary[:300],
        "error_message": error_message[:500] if error_message else None,
        "duration_ms": duration_ms,
    }


class timed_node:
    """Context manager to time a node execution for the execution trace."""

    def __init__(self):
        self.start = 0.0
        self.duration_ms = 0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration_ms = int((time.perf_counter() - self.start) * 1000)
        return False
