"""Base abstraction for LLM providers.

All concrete providers (OpenAI, Gemini, SambaNova, Ollama, OpenRouter) must
implement this interface. This allows the rest of the RAG pipeline (prompt
builder, chat service, streaming) to remain completely provider-agnostic.
"""
from abc import ABC, abstractmethod
from typing import List, Optional, AsyncIterator
from dataclasses import dataclass, field


@dataclass
class LLMMessage:
    """A single message in a chat-style LLM request."""
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResponse:
    """Complete (non-streaming) LLM response."""
    content: str
    model: str
    provider: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[int] = None
    finish_reason: Optional[str] = None


@dataclass
class LLMStreamChunk:
    """A single streamed token/delta chunk from an LLM."""
    delta: str
    is_final: bool = False
    finish_reason: Optional[str] = None
    accumulated_content: str = ""


class LLMProviderError(Exception):
    """Raised when an LLM provider call fails after retries."""

    def __init__(self, provider: str, message: str, original_error: Optional[Exception] = None):
        self.provider = provider
        self.original_error = original_error
        super().__init__(f"[{provider}] {message}")


class ProviderConfigurationError(LLMProviderError):
    def __init__(self, provider: str):
        super().__init__(provider, "AI generation unavailable. Configure SAMBANOVA_API_KEY on the server and restart the AI service.")


class BaseLLMProvider(ABC):
    """Abstract base class for all LLM providers."""

    provider_name: str = "base"

    def __init__(self, model: str, temperature: float = 0.3, max_tokens: int = 1024, timeout: int = 60):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    @abstractmethod
    async def generate(self, messages: List[LLMMessage]) -> LLMResponse:
        """Generate a complete (non-streaming) response."""
        raise NotImplementedError

    @abstractmethod
    async def stream(self, messages: List[LLMMessage]) -> AsyncIterator[LLMStreamChunk]:
        """Generate a streaming response, yielding incremental chunks."""
        raise NotImplementedError

    async def health_check(self) -> bool:
        """Best-effort check that the provider is reachable/configured. Override per-provider."""
        return True
