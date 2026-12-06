"""Event queue interface with in-memory and Redis Streams backends.

All consumers are idempotent and use at-least-once delivery. Failed messages
after retry exhaustion are written to a dead-letter queue.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from libs.common.logging import get_logger

log = get_logger(__name__)

Handler = Callable[[dict[str, Any]], Awaitable[None]]


class InMemoryQueue:
    """In-process queue for unit tests and single-process local runs."""

    def __init__(self, *, max_retries: int = 3) -> None:
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.dlq: list[dict[str, Any]] = []
        self.max_retries = max_retries

    async def publish(self, event: dict[str, Any]) -> None:
        await self._queue.put(event)

    async def consume_once(self, handler: Handler) -> bool:
        try:
            event = await asyncio.wait_for(self._queue.get(), timeout=0.05)
        except TimeoutError:
            return False
        attempts = int(event.get("_attempts", 0))
        try:
            await handler(event)
        except Exception as exc:  # noqa: BLE001
            attempts += 1
            if attempts >= self.max_retries:
                event["_attempts"] = attempts
                event["_error"] = str(exc)
                self.dlq.append(event)
                log.warning(
                    "event_dead_lettered", event_type=event.get("event_type"), error=str(exc)
                )
            else:
                event["_attempts"] = attempts
                await self._queue.put(event)
            return True
        return True

    async def drain(self, handler: Handler, *, max_messages: int = 1000) -> int:
        processed = 0
        while processed < max_messages and await self.consume_once(handler):
            processed += 1
        return processed

    async def __len__(self) -> int:
        return self._queue.qsize()


class RedisStreamsQueue:
    """Redis Streams publisher/consumer with consumer groups + DLQ."""

    def __init__(
        self,
        url: str,
        stream: str = "meridian-events",
        *,
        dlq_stream: str = "meridian-events-dlq",
        group: str = "meridian",
        max_retries: int = 3,
    ) -> None:
        self.url = url
        self.stream = stream
        self.dlq_stream = dlq_stream
        self.group = group
        self.max_retries = max_retries
        self._client: Any = None

    def _client_or_create(self) -> Any:
        if self._client is None:
            import redis.asyncio as aioredis

            self._client = aioredis.from_url(self.url, decode_responses=True)
        return self._client

    async def ensure_group(self) -> None:
        client = self._client_or_create()
        try:
            await client.xgroup_create(self.stream, self.group, id="0", mkstream=True)
        except Exception as exc:  # BUSYGROUP is expected
            if "BUSYGROUP" not in str(exc):
                raise

    async def publish(self, event: dict[str, Any]) -> None:
        client = self._client_or_create()
        await client.xadd(self.stream, {"event": json.dumps(event, default=str)})

    async def publish_dlq(self, event: dict[str, Any]) -> None:
        client = self._client_or_create()
        await client.xadd(self.dlq_stream, {"event": json.dumps(event, default=str)})

    async def consume_once(self, handler: Handler, *, consumer: str = "worker-1") -> bool:
        client = self._client_or_create()
        await self.ensure_group()
        entries = await client.xreadgroup(
            self.group, consumer, {self.stream: ">"}, count=1, block=100
        )
        if not entries:
            return False
        _stream, messages = entries[0]
        for message_id, fields in messages:
            event = json.loads(fields["event"])
            attempts = int(event.get("_attempts", 0))
            try:
                await handler(event)
                await client.xack(self.stream, self.group, message_id)
            except Exception as exc:  # noqa: BLE001
                attempts += 1
                if attempts >= self.max_retries:
                    event["_attempts"] = attempts
                    event["_error"] = str(exc)
                    await self.publish_dlq(event)
                    await client.xack(self.stream, self.group, message_id)
                else:
                    event["_attempts"] = attempts
                    await client.xadd(self.stream, {"event": json.dumps(event, default=str)})
                    await client.xack(self.stream, self.group, message_id)
            return True
        return False

    async def drain(self, handler: Handler, *, max_messages: int = 1000) -> int:
        processed = 0
        while processed < max_messages and await self.consume_once(handler):
            processed += 1
        return processed


def build_queue(backend: str, *, url: str, stream: str, dlq: str, max_retries: int = 3):
    if backend == "redis":
        return RedisStreamsQueue(url, stream, dlq_stream=dlq, max_retries=max_retries)
    return InMemoryQueue(max_retries=max_retries)
