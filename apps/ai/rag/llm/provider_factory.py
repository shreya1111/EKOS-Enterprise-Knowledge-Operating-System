"""LLM provider factory. Selects and instantiates a provider purely from configuration.

SambaNova is currently the only active provider. The provider ABSTRACTION
(`BaseLLMProvider`) and the generic `OpenAICompatibleProvider` implementation
are preserved so additional OpenAI-compatible providers (Gemini, OpenAI,
Ollama, OpenRouter, etc.) can be re-added later purely by adding a branch
here -- no changes to RAG business logic (retriever, prompt builder, chat
service) would be required, since they only depend on `BaseLLMProvider`.

Usage:
    provider = get_llm_provider()                       # uses settings.llm_provider
    provider = get_llm_provider(name="sambanova")        # explicit
    provider = get_llm_provider(name="sambanova", model="Meta-Llama-3.1-70B-Instruct")
"""
from typing import Optional
import threading

from rag.llm.base_provider import BaseLLMProvider
from utils import logger, settings


class LLMProviderFactory:
    """Builds and caches LLM provider instances keyed by (provider, model)."""

    def __init__(self):
        self._cache = {}
        self._lock = threading.Lock()

    def _build(self, provider_name: str, model: Optional[str] = None) -> BaseLLMProvider:
        provider_name = provider_name.lower()

        if provider_name == "sambanova":
            from rag.llm.openai_compatible_provider import OpenAICompatibleProvider
            return OpenAICompatibleProvider(
                provider_name="sambanova",
                model=model or settings.sambanova_model,
                api_key=settings.sambanova_api_key,
                base_url=settings.sambanova_base_url,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                connect_timeout=settings.llm_connect_timeout,
                read_timeout=settings.llm_read_timeout,
                write_timeout=settings.llm_write_timeout,
                pool_timeout=settings.llm_pool_timeout,
                max_retries=settings.llm_max_retries,
            )

        raise ValueError(
            f"Unknown LLM provider: '{provider_name}'. Supported: sambanova"
        )

    def get(self, provider_name: Optional[str] = None, model: Optional[str] = None) -> BaseLLMProvider:
        """Get (or build+cache) a provider instance."""
        provider_name = (provider_name or settings.llm_provider).lower()
        cache_key = (provider_name, model or "__default__")

        if cache_key in self._cache:
            return self._cache[cache_key]

        with self._lock:
            if cache_key in self._cache:
                return self._cache[cache_key]

            logger.info("Initializing LLM provider", provider=provider_name, model=model)
            instance = self._build(provider_name, model)
            self._cache[cache_key] = instance
            return instance

    def clear_cache(self):
        """Clear cached provider instances (useful for tests / config reload)."""
        with self._lock:
            self._cache.clear()


_factory = LLMProviderFactory()


def get_llm_provider(name: Optional[str] = None, model: Optional[str] = None) -> BaseLLMProvider:
    """Module-level convenience accessor for the provider factory."""
    return _factory.get(provider_name=name, model=model)
