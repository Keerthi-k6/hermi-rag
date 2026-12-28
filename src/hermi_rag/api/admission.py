"""Limit how much work runs at once, and turn the rest away early instead of letting it pile up."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from ..observability.metrics import QUEUE_WAIT, REJECTED, RUNNING, WAITING


class Overloaded(RuntimeError):
    """No slot is available. The client should retry later."""


class Admission:
    def __init__(self, max_running: int, max_waiting: int, max_wait_s: float) -> None:
        self._slots = asyncio.Semaphore(max_running)
        self._max_waiting = max_waiting
        self._max_wait_s = max_wait_s
        self._waiting = 0

    def check(self) -> None:
        """Raise `Overloaded` when the queue is full, before a response has started."""
        if self._slots.locked() and self._waiting >= self._max_waiting:
            REJECTED.labels("queue_full").inc()
            raise Overloaded("the queue is full")

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        self.check()
        started = time.perf_counter()
        self._waiting += 1
        WAITING.inc()
        try:
            async with asyncio.timeout(self._max_wait_s):
                await self._slots.acquire()
        except TimeoutError:
            REJECTED.labels("wait_too_long").inc()
            raise Overloaded("waited too long for a slot") from None
        finally:
            self._waiting -= 1
            WAITING.dec()
        QUEUE_WAIT.observe(time.perf_counter() - started)
        RUNNING.inc()
        try:
            yield
        finally:
            RUNNING.dec()
            self._slots.release()


class RateLimiter:
    """A token bucket per client, per process: with N replicas a client gets up to N times the rate."""

    MAX_CLIENTS = 10_000

    def __init__(self, per_minute: int, burst: int) -> None:
        self._rate = per_minute / 60
        self._burst = burst
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def retry_after(self, client: str, now: float | None = None) -> float:
        """Take a token and return 0, or return the seconds until one is available."""
        if self._rate <= 0:
            return 0.0
        now = time.monotonic() if now is None else now
        tokens, updated = self._buckets.pop(client, (float(self._burst), now))
        tokens = min(self._burst, tokens + (now - updated) * self._rate)
        allowed = tokens >= 1
        self._buckets[client] = (tokens - 1 if allowed else tokens, now)
        if len(self._buckets) > self.MAX_CLIENTS:
            self._buckets.popitem(last=False)
        return 0.0 if allowed else (1 - tokens) / self._rate
