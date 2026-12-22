"""Query result caching (search results) keyed by organization + query + filters."""
from typing import Optional, Any, Dict
import hashlib
import json

from .redis_cache import redis_cache
from utils import logger, settings


class QueryCache:
    """Caches hybrid search results to avoid recomputation for repeated queries."""

    PREFIX = "rag:query"

    def _build_key(
        self,
        organization_id: str,
        query: str,
        mode: str,
        top_k: int,
        filters: Optional[Dict] = None,
    ) -> str:
        payload = json.dumps(
            {
                "q": query.strip().lower(),
                "mode": mode,
                "top_k": top_k,
                "filters": filters or {},
            },
            sort_keys=True,
            default=str,
        )
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return f"{self.PREFIX}:{organization_id}:{digest}"

    async def get(
        self,
        organization_id: str,
        query: str,
        mode: str,
        top_k: int,
        filters: Optional[Dict] = None,
    ) -> Optional[Any]:
        key = self._build_key(organization_id, query, mode, top_k, filters)
        result = await redis_cache.get(key)
        if result is not None:
            logger.info("Query cache hit", organization_id=organization_id, key=key)
        return result

    async def set(
        self,
        organization_id: str,
        query: str,
        mode: str,
        top_k: int,
        value: Any,
        filters: Optional[Dict] = None,
    ) -> bool:
        key = self._build_key(organization_id, query, mode, top_k, filters)
        return await redis_cache.set(key, value, ttl_seconds=settings.rag_query_cache_ttl_seconds)


# Global instance
query_cache = QueryCache()
