"""Fixed-window rate limits: Redis when configured, otherwise this process's memory."""
import time
from functools import lru_cache

from fastapi import HTTPException, Request

from ..config import settings

_memory: dict[str, int] = {}


@lru_cache
def _redis(url: str):
    from redis import Redis

    return Redis.from_url(url)


def hit(key: str, limit: int, seconds: int) -> None:
    window = int(time.time()) // seconds
    key = f"rate:{key}:{seconds}:{window}"
    if settings().redis_url:
        client = _redis(settings().redis_url)
        count = client.incr(key)
        if count == 1:
            client.expire(key, seconds)
    else:
        if len(_memory) > 10_000:
            _memory.clear()  # ponytail: crude bound; use Redis when running more than one API process
        count = _memory[key] = _memory.get(key, 0) + 1
    if count > limit:
        wait = seconds - int(time.time()) % seconds
        raise HTTPException(429, "Too many requests. Wait a moment and try again.",
                            headers={"Retry-After": str(wait)})


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def general(request: Request) -> None:
    hit(f"ip:{client_ip(request)}", settings().address_rate_per_minute, 60)
