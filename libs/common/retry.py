"""Retry/backoff and a leaky-bucket style async rate limiter."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

T = TypeVar("T")


class TransientError(Exception):
    """Raised by callers to signal a retryable condition."""


async def retry_async(
    fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    base_seconds: float = 0.2,
    max_seconds: float = 5.0,
) -> T:
    try:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type((TransientError, TimeoutError, ConnectionError)),
            stop=stop_after_attempt(attempts),
            wait=wait_exponential(multiplier=base_seconds, max=max_seconds),
            reraise=True,
        ):
            with attempt:
                return await fn()
    except RetryError as exc:  # pragma: no cover - reraise=True makes this rare
        last_error = exc.last_attempt.exception()
        if last_error is not None:
            raise last_error from exc
        raise RuntimeError("retry_async failed without an exception") from exc
    raise RuntimeError("retry_async exhausted without returning")  # pragma: no cover


class AsyncRateLimiter:
    """Simple async rate limiter enforcing a max requests-per-second budget.

    SEC EDGAR requires staying under 10 rps and sending a descriptive UA. This
    limiter spaces requests at ``1 / max_rps`` so we never burst past the cap.
    """

    def __init__(self, max_rps: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        if max_rps <= 0:
            raise ValueError("max_rps must be positive")
        self.max_rps = max_rps
        self._min_interval = 1.0 / max_rps
        self._clock = clock
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = self._clock()
            wait_for = self._min_interval - (now - self._last)
            if wait_for > 0:
                await asyncio.sleep(wait_for)
                now = self._clock()
            self._last = now
