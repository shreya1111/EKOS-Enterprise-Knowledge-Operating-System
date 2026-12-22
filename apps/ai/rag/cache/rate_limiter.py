"""Simple fixed-window rate limiter backed by Redis, used to protect the
/search and /chat endpoints from abuse. Falls back to allowing requests if
Redis is unavailable (fail-open, since this is a UX protection, not a hard
security boundary).
"""
from .redis_cache import redis_cache


class RateLimiter:
    """Fixed 60-second window rate limiter keyed by organization+user+bucket."""

    async def is_allowed(self, bucket: str, identifier: str, limit_per_minute: int) -> bool:
        """
        Returns True if the request should be allowed, False if the caller has
        exceeded `limit_per_minute` requests within the current 60s window.
        """
        key = f"rag:ratelimit:{bucket}:{identifier}"
        count = await redis_cache.incr(key, ttl_seconds=60)

        # incr() returns 0 on Redis failure (fail-open)
        if count == 0:
            return True

        return count <= limit_per_minute


# Global instance
rate_limiter = RateLimiter()
