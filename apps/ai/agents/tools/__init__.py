"""Tool framework for the multi-agent system.

Tools are deterministic async Python callables (not LLM function-calling)
invoked directly by agent nodes. This keeps tool execution reliable and
testable independent of whether the configured LLM provider/model supports
function calling, while still satisfying "agents should use tools" and
enabling parallel tool execution via `asyncio.gather`.
"""
from .base import BaseTool, ToolResult
from .registry import tool_registry
from . import graph_tools, search_tools, document_tools  # noqa: F401  (registers tools on import)

__all__ = ["BaseTool", "ToolResult", "tool_registry"]
