from typing import Optional

import redis.asyncio as redis
from fastapi import HTTPException, Request, status

from .config import settings

_client: Optional[redis.Redis] = None


def get_redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def enforce_chat_rate_limit(request: Request, user_sub: str) -> None:
    """Sliding 60s window counter per user, fail-open if Redis is down."""
    r = get_redis()
    key = f"rl:chat:{user_sub}"
    try:
        n = await r.incr(key)
        if n == 1:
            await r.expire(key, 60)
        if n > settings.rate_limit_chat_per_min:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"rate limit exceeded: {settings.rate_limit_chat_per_min}/min",
            )
    except redis.RedisError:
        # fail open — observability stream will see the missing rate-limit event
        return
