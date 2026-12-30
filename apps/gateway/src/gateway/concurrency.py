"""Bounded concurrency.

When every slot is busy, new requests are rejected immediately (429) instead of
queueing without bound. This keeps latency predictable and protects the GPU.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from gateway.errors import ConcurrencyLimitError


class ConcurrencyLimiter:
    def __init__(self, max_concurrent: int) -> None:
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be >= 1")
        self._max = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._lock = asyncio.Lock()
        self._active_by_key: dict[str, int] = {}

    @property
    def max_concurrent(self) -> int:
        return self._max

    @asynccontextmanager
    async def acquire(self, key_id: str) -> AsyncIterator[None]:
        if self._semaphore.locked():
            raise ConcurrencyLimitError(
                f"Gateway is at capacity ({self._max} concurrent requests)",
            )
        async with self._semaphore:
            async with self._lock:
                self._active_by_key[key_id] = self._active_by_key.get(key_id, 0) + 1
            try:
                yield
            finally:
                async with self._lock:
                    remaining = self._active_by_key.get(key_id, 1) - 1
                    if remaining <= 0:
                        self._active_by_key.pop(key_id, None)
                    else:
                        self._active_by_key[key_id] = remaining

    def active(self) -> int:
        return sum(self._active_by_key.values())
