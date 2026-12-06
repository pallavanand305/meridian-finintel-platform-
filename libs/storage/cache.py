"""Semantic/response cache: in-memory for tests, Redis for local and cloud."""

from __future__ import annotations

import time
from typing import Any

from libs.common.logging import get_logger

log = get_logger(__name__)


class InMemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}

    def _expired(self, key: str) -> bool:
        item = self._data.get(key)
        if not item:
            return True
        _, expires = item
        if expires is not None and expires < time.time():
            self._data.pop(key, None)
            return True
        return False

    async def get(self, key: str) -> str | None:
        if self._expired(key):
            return None
        return self._data[key][0]

    async def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        self._data[key] = (value, time.time() + ttl_seconds if ttl_seconds else None)

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def incr(self, key: str, ttl_seconds: int = 60) -> int:
        current = await self.get(key)
        value = int(current) + 1 if current is not None else 1
        await self.set(key, str(value), ttl_seconds)
        return value


class RedisCache:
    def __init__(self, url: str) -> None:
        self.url = url
        self._client: Any = None

    def _client_or_create(self) -> Any:
        if self._client is None:
            import redis.asyncio as aioredis

            self._client = aioredis.from_url(self.url, decode_responses=True)
        return self._client

    async def get(self, key: str) -> str | None:
        return await self._client_or_create().get(key)

    async def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        await self._client_or_create().set(key, value, ex=ttl_seconds or None)

    async def delete(self, key: str) -> None:
        await self._client_or_create().delete(key)

    async def incr(self, key: str, ttl_seconds: int = 60) -> int:
        client = self._client_or_create()
        value = await client.incr(key)
        if value == 1:
            await client.expire(key, ttl_seconds)
        return int(value)


Cache = InMemoryCache
