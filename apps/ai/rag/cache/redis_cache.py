"""Generic async Redis cache client for the RAG pipeline.

This is intentionally independent from `ingestion/embeddings/embedding_cache.py`
(which is a filesystem NumPy cache for embedding vectors). This module provides
a lightweight async JSON cache used for query results, LLM responses, and
rate limiting within Phase 3.
"""
from typing import Optional, Any
import json
import asyncio

import redis.asyncio as aioredis

from utils import logger, settings


class RedisCache:
    """Async Redis client wrapper with JSON (de)serialization helpers."""

    def __init__(self, redis_url: Optional[str] = None):
        self.redis_url = redis_url or settings.redis_url
        self._client: Optional[aioredis.Redis] = None
        self._loop = None
        self.enabled = settings.rag_cache_enabled

    async def get_client(self) -> Optional[aioredis.Redis]:
        """Lazily create and return the async Redis client."""
        if not self.enabled:
            return None

        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._client = None
            self._loop = loop
        if self._client is None:
            try:
                self._client = aioredis.from_url(
                    self.redis_url, decode_responses=True
                )
            except Exception as e:
                logger.error("Failed to create Redis client", error=str(e))
                return None

        return self._client

    async def get(self, key: str) -> Optional[Any]:
        """Get a JSON-deserialized value from cache."""
        client = await self.get_client()
        if client is None:
            return None

        try:
            raw = await client.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as e:
            logger.warning("Redis GET failed", key=key, error=str(e))
            return None

    async def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Set a JSON-serializable value in cache with optional TTL."""
        client = await self.get_client()
        if client is None:
            return False

        try:
            payload = json.dumps(value, default=str)
            if ttl_seconds:
                await client.set(key, payload, ex=ttl_seconds)
            else:
                await client.set(key, payload)
            return True
        except Exception as e:
            logger.warning("Redis SET failed", key=key, error=str(e))
            return False

    async def delete(self, key: str) -> bool:
        """Delete a key from cache."""
        client = await self.get_client()
        if client is None:
            return False

        try:
            await client.delete(key)
            return True
        except Exception as e:
            logger.warning("Redis DELETE failed", key=key, error=str(e))
            return False

    async def incr(self, key: str, ttl_seconds: Optional[int] = None) -> int:
        """Increment a counter key, setting TTL on first increment. Used for rate limiting."""
        client = await self.get_client()
        if client is None:
            return 0

        try:
            value = await client.incr(key)
            if value == 1 and ttl_seconds:
                await client.expire(key, ttl_seconds)
            return value
        except Exception as e:
            logger.warning("Redis INCR failed", key=key, error=str(e))
            return 0

    async def close(self):
        """Close the Redis connection."""
        if self._client is not None:
            try:
                await self._client.close()
            except Exception:
                pass
            self._client = None


# Global instance
redis_cache = RedisCache()
