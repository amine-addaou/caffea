"""Sliding-window rate limiter backed by Valkey with clean in-memory fallback for tests."""

from __future__ import annotations

import logging
import os
import time
from collections import defaultdict, deque

from redis.asyncio import Redis

from app.core.config import Settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """Rate limiter protecting sensitive authentication and public endpoints."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._memory_buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis: Redis | None = None
        is_local_redis = "127.0.0.1" in settings.valkey_url or "localhost" in settings.valkey_url
        self._redis_disabled = settings.app_env == "test" or (
            os.environ.get("VERCEL") == "1" and (not settings.valkey_url or is_local_redis)
        )

    def _get_redis(self) -> Redis | None:
        if self._redis_disabled:
            return None
        if self._redis is None:
            self._redis = Redis.from_url(
                self._settings.valkey_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
        return self._redis

    async def check_and_increment(
        self, *, key: str, limit: int, window_seconds: int
    ) -> tuple[bool, int]:
        """Return (allowed, remaining_attempts) for the given rate-limit bucket."""
        client = self._get_redis()
        if client is not None:
            try:
                redis_key = f"aci:rl:{key}"
                current = int(await client.incr(redis_key))
                if current == 1:
                    await client.expire(redis_key, window_seconds)
                remaining = max(0, limit - current)
                return current <= limit, remaining
            except Exception as exc:
                logger.warning(
                    "Valkey rate-limit backend unavailable; falling back to local memory",
                    extra={"context": {"error_type": type(exc).__name__}},
                )

        now = time.monotonic()
        bucket = self._memory_buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False, 0
        bucket.append(now)
        return True, max(0, limit - len(bucket))

    def reset_memory(self) -> None:
        """Clear in-memory buckets (used between automated test cases)."""
        self._memory_buckets.clear()

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
