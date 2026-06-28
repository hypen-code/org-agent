"""Token bucket: capacity tokens (burst), refilled at refill_rate/sec.

The algorithm is identical regardless of storage; only the backend changes
(in-memory for single instance, Redis for multi-instance). Selection is by env:
REDIS_URL set -> Redis, else in-memory.
"""
from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache

from app.config import get_settings


@dataclass
class RateLimitResult:
    allowed: bool
    remaining: float
    retry_after: float  # seconds until one token is available (0 if allowed)
    capacity: int


class TokenBucket(ABC):
    def __init__(self, capacity: int, refill_per_sec: float):
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec

    @abstractmethod
    async def consume(self, key: str, tokens: int = 1) -> RateLimitResult: ...

    def _retry_after(self, tokens_short: float) -> float:
        if self.refill_per_sec <= 0:
            return float("inf")
        return tokens_short / self.refill_per_sec


class InMemoryTokenBucket(TokenBucket):
    def __init__(self, capacity: int, refill_per_sec: float):
        super().__init__(capacity, refill_per_sec)
        self._state: dict[str, tuple[float, float]] = {}  # key -> (tokens, last_ts)
        self._lock = asyncio.Lock()

    async def consume(self, key: str, tokens: int = 1) -> RateLimitResult:
        async with self._lock:
            now = time.monotonic()
            current, last = self._state.get(key, (float(self.capacity), now))
            current = min(self.capacity, current + (now - last) * self.refill_per_sec)
            if current >= tokens:
                current -= tokens
                self._state[key] = (current, now)
                return RateLimitResult(True, current, 0.0, self.capacity)
            self._state[key] = (current, now)
            return RateLimitResult(
                False, current, self._retry_after(tokens - current), self.capacity
            )


class RedisTokenBucket(TokenBucket):
    """Atomic token bucket in Redis via a Lua script (multi-instance safe)."""

    _LUA = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local refill = tonumber(ARGV[2])
    local now = tonumber(ARGV[3])
    local want = tonumber(ARGV[4])
    local data = redis.call('HMGET', key, 'tokens', 'ts')
    local tokens = tonumber(data[1])
    local ts = tonumber(data[2])
    if tokens == nil then tokens = capacity; ts = now end
    tokens = math.min(capacity, tokens + (now - ts) * refill)
    local allowed = 0
    if tokens >= want then allowed = 1; tokens = tokens - want end
    redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
    redis.call('EXPIRE', key, 3600)
    return {allowed, tostring(tokens)}
    """

    def __init__(self, capacity: int, refill_per_sec: float, url: str):
        super().__init__(capacity, refill_per_sec)
        import redis.asyncio as redis  # local import: optional dependency at runtime

        self._redis = redis.from_url(url, decode_responses=True)
        self._script = self._redis.register_script(self._LUA)

    async def consume(self, key: str, tokens: int = 1) -> RateLimitResult:
        now = time.time()
        allowed, remaining = await self._script(
            keys=[f"rl:{key}"],
            args=[self.capacity, self.refill_per_sec, now, tokens],
        )
        remaining = float(remaining)
        return RateLimitResult(
            bool(int(allowed)),
            remaining,
            0.0 if int(allowed) else self._retry_after(tokens - remaining),
            self.capacity,
        )


@lru_cache
def get_rate_limiter() -> TokenBucket:
    s = get_settings()
    if s.redis_url:
        return RedisTokenBucket(s.rate_limit_capacity, s.rate_limit_refill_per_sec, s.redis_url)
    return InMemoryTokenBucket(s.rate_limit_capacity, s.rate_limit_refill_per_sec)
