"""LLM response caching for identical (non-conversational) prompts."""
from typing import Optional, Any
import hashlib

from .redis_cache import redis_cache
from utils import settings


class ResponseCache:
    """Caches full LLM responses keyed by a hash of the constructed prompt."""

    PREFIX = "rag:response"

    def _build_key(self, organization_id: str, prompt_hash: str, model: str) -> str:
        return f"{self.PREFIX}:{organization_id}:{model}:{prompt_hash}"

    @staticmethod
    def hash_prompt(prompt: str) -> str:
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    async def get(self, organization_id: str, prompt: str, model: str) -> Optional[Any]:
        prompt_hash = self.hash_prompt(prompt)
        key = self._build_key(organization_id, prompt_hash, model)
        return await redis_cache.get(key)

    async def set(self, organization_id: str, prompt: str, model: str, value: Any) -> bool:
        prompt_hash = self.hash_prompt(prompt)
        key = self._build_key(organization_id, prompt_hash, model)
        return await redis_cache.set(key, value, ttl_seconds=settings.rag_response_cache_ttl_seconds)


# Global instance
response_cache = ResponseCache()
