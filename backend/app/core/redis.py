"""Shared async Redis client + fixed-window rate limiter."""

from __future__ import annotations

import logging

import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.errors import RateLimited

logger = logging.getLogger("nuvra.redis")
_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def enforce_rate_limit(bucket: str, identity: str, limit: int, window_seconds: int) -> None:
    """Fixed-window limiter keyed by bucket + identity (IP, user id, ...).

    If Redis is unreachable the request is allowed (fail-open) and the incident is logged,
    so a cache outage never takes down login. Production should alert on that log line.
    """
    key = f"rl:{bucket}:{identity}"
    try:
        client = get_redis()
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = await pipe.execute()
    except Exception:  # noqa: BLE001 - any redis failure → fail open
        logger.warning("rate_limit_unavailable", extra={"bucket": bucket})
        return
    if int(count) > limit:
        raise RateLimited(
            "Too many requests. Please slow down and try again shortly.",
            headers={"Retry-After": str(window_seconds)},
        )
