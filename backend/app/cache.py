"""Redis when REDIS_URL is set (Memorystore on GCP), in-process TTL dict otherwise.

Used for: OTP codes, OTP rate limits, KPI snapshots. The in-process fallback is fine for local
development and for a single Cloud Run instance; set REDIS_URL before scaling out."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.config import get_settings

log = logging.getLogger("bos.cache")

try:
    import redis.asyncio as aioredis
except Exception:  # pragma: no cover
    aioredis = None


class _MemoryCache:
    def __init__(self) -> None:
        self._d: dict[str, tuple[float, str]] = {}

    def _alive(self, key: str) -> str | None:
        v = self._d.get(key)
        if not v:
            return None
        exp, val = v
        if exp and exp < time.time():
            self._d.pop(key, None)
            return None
        return val

    async def get(self, key: str) -> str | None:
        return self._alive(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self._d[key] = ((time.time() + ex) if ex else 0, value)

    async def delete(self, *keys: str) -> None:
        for k in keys:
            self._d.pop(k, None)

    async def incr(self, key: str, ex: int) -> int:
        cur = self._alive(key)
        n = int(cur or 0) + 1
        exp = self._d[key][0] if cur is not None else time.time() + ex
        self._d[key] = (exp, str(n))
        return n

    async def ping(self) -> bool:
        return True


class _RedisCache:
    """Redis when it answers; if it stops answering, the process carries on with the in-memory cache.
    (A laptop without Redis, or a Redis restart in the cloud, must never break sign-in.)"""

    RETRY_SECONDS = 30

    def __init__(self, url: str) -> None:
        self._r = aioredis.from_url(url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)
        self._fallback: _MemoryCache | None = None
        self._down_since = 0.0

    async def _try(self, op, *args, **kw):
        # after a failure, try Redis again every 30 s: one restart must not pin this instance to memory for good
        if self._fallback is not None and time.time() - self._down_since > self.RETRY_SECONDS:
            try:
                await self._r.ping()
                log.info("redis is back; leaving the in-memory cache")
                self._fallback = None
            except Exception:  # noqa: BLE001
                self._down_since = time.time()
        if self._fallback is None:
            try:
                return await op(*args, **kw)
            except Exception as exc:  # noqa: BLE001 - any Redis failure means "use memory"
                log.warning("redis unavailable (%s); using the in-memory cache", type(exc).__name__)
                self._fallback = _MemoryCache()
                self._down_since = time.time()
        return None

    async def get(self, key: str) -> str | None:
        v = await self._try(self._r.get, key)
        return (await self._fallback.get(key)) if self._fallback else v

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        await self._try(self._r.set, key, value, ex=ex)
        if self._fallback:
            await self._fallback.set(key, value, ex=ex)

    async def delete(self, *keys: str) -> None:
        if keys:
            await self._try(self._r.delete, *keys)
            if self._fallback:
                await self._fallback.delete(*keys)

    async def incr(self, key: str, ex: int) -> int:
        async def _incr() -> int:
            pipe = self._r.pipeline()
            pipe.incr(key)
            pipe.expire(key, ex, nx=True)
            n, _ = await pipe.execute()
            return int(n)
        n = await self._try(_incr)
        return (await self._fallback.incr(key, ex)) if self._fallback else int(n)

    async def ping(self) -> bool:
        ok = await self._try(self._r.ping)
        return True if self._fallback else bool(ok)   # the memory fallback still works


_cache: Any = None


def get_cache():
    global _cache
    if _cache is None:
        url = get_settings().redis_url
        _cache = _RedisCache(url) if (url and aioredis) else _MemoryCache()
    return _cache


def reset_cache_for_tests() -> None:
    global _cache
    _cache = None


async def get_json(key: str) -> Any | None:
    raw = await get_cache().get(key)
    return json.loads(raw) if raw else None


async def set_json(key: str, value: Any, ex: int) -> None:
    await get_cache().set(key, json.dumps(value, default=str), ex=ex)
