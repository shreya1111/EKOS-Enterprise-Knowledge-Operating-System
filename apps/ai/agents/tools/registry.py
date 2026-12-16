"""Tool registry: lookup tools by name for agent nodes and the /agents/execute API."""
from typing import Dict
from agents.tools.base import BaseTool


class ToolRegistry:
    """Simple name -> BaseTool instance registry."""

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool:
        if name not in self._tools:
            raise KeyError(f"Unknown tool: '{name}'. Registered tools: {list(self._tools.keys())}")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_tools(self) -> list:
        return [{"name": t.name, "description": t.description} for t in self._tools.values()]


# Global instance
tool_registry = ToolRegistry()
