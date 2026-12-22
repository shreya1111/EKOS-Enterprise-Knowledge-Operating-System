"""Base tool abstraction. Mirrors `rag.llm.base_provider.BaseLLMProvider`'s
convention of an ABC with a single async entry point, so tools compose
naturally with the rest of the provider-independent architecture."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional
import time


@dataclass
class ToolResult:
    """Uniform result envelope returned by every tool invocation."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    summary: str = ""
    duration_ms: int = 0


class BaseTool(ABC):
    """Abstract base for all agent tools."""

    name: str = "base_tool"
    description: str = ""

    @abstractmethod
    async def _execute(self, organization_id: str, **kwargs) -> Any:
        """Tool-specific implementation. Raise on failure; `run()` catches
        and wraps into a ToolResult."""
        raise NotImplementedError

    async def run(self, organization_id: str, **kwargs) -> ToolResult:
        """Execute the tool with timing and uniform error handling."""
        start = time.perf_counter()
        try:
            data = await self._execute(organization_id=organization_id, **kwargs)
            duration_ms = int((time.perf_counter() - start) * 1000)
            return ToolResult(
                success=True, data=data, summary=self.summarize(data), duration_ms=duration_ms
            )
        except Exception as e:
            duration_ms = int((time.perf_counter() - start) * 1000)
            return ToolResult(success=False, error=str(e), summary=f"Tool failed: {e}", duration_ms=duration_ms)

    def summarize(self, data: Any) -> str:
        """Human-readable one-line summary of the tool's result, used in the
        Tool Call Viewer and execution trace. Override for richer summaries."""
        if isinstance(data, list):
            return f"Returned {len(data)} result(s)"
        if data is None:
            return "No result"
        return str(data)[:200]
