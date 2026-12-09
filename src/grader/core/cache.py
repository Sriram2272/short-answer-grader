"""Caching: Redis when REDIS_URL is set, an in-process store otherwise.

Two uses: embedding vectors (sync, called from worker threads) and grade results (async, keyed by a
hash of the question version and the answer, so a resubmitted identical answer costs nothing).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Sequence
from typing import Any, Protocol

log = logging.getLogger(__name__)


class ResultCache(Protocol):
    name: str

    async def get_json(self, key: str) -> Any | None: ...

    async def set_json(self, key: str, value: Any, ttl: int) -> None: ...

    async def ping(self) -> bool: ...


class MemoryResultCache:
    name = "memory"

    def __init__(self, max_items: int = 10_000) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self.max_items = max_items

    async def get_json(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None or item[0] < time.monotonic():
            self._data.pop(key, None)
            return None
        return json.loads(item[1])

    async def set_json(self, key: str, value: Any, ttl: int) -> None:
        if len(self._data) >= self.max_items:
            self._data.clear()
        self._data[key] = (time.monotonic() + ttl, json.dumps(value))

    async def ping(self) -> bool:
        return True


class RedisResultCache:
    name = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as aioredis

        self._r = aioredis.from_url(url)  # type: ignore[no-untyped-call]

    async def get_json(self, key: str) -> Any | None:
        try:
            raw = await self._r.get(key)
        except Exception:  # a cache outage must never fail a grading request
            log.warning("redis get failed", exc_info=True)
            return None
        return None if raw is None else json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl: int) -> None:
        try:
            await self._r.set(key, json.dumps(value), ex=ttl)
        except Exception:
            log.warning("redis set failed", exc_info=True)

    async def ping(self) -> bool:
        try:
            return bool(await self._r.ping())
        except Exception:
            return False


class RedisEmbeddingCache:
    """Sync Redis client for embedding vectors (the embedder runs in worker threads)."""

    def __init__(self, url: str, ttl: int) -> None:
        import redis

        self._r = redis.Redis.from_url(url)
        self.ttl = ttl

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        try:
            return list(self._r.mget(list(keys)))  # type: ignore[arg-type]
        except Exception:
            log.warning("redis mget failed", exc_info=True)
            return [None] * len(keys)

    def set_many(self, items: dict[str, bytes]) -> None:
        try:
            pipe = self._r.pipeline()
            for k, v in items.items():
                pipe.set(k, v, ex=self.ttl)
            pipe.execute()
        except Exception:
            log.warning("redis pipeline failed", exc_info=True)
