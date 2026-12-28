"""Server-sent events for one agent run."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from ..llm.http import LLMError
from ..observability.recorder import Emit
from .admission import Overloaded

logger = logging.getLogger(__name__)
HEARTBEAT_S = 15.0
ERROR_MESSAGE = "The request failed. Check the server log."
BUSY_MESSAGE = "The server is busy. Try again shortly."


def format_event(event: str, data: dict[str, Any]) -> str:
    # json.dumps escapes newlines, so one data line is always enough.
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream(
    run: Callable[[Emit], Awaitable[object]], heartbeat_s: float = HEARTBEAT_S
) -> AsyncIterator[str]:
    """Run the agent and yield its events. Closing the iterator cancels the run."""
    queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

    async def emit(event: str, data: dict[str, Any]) -> None:
        await queue.put((event, data))

    async def work() -> None:
        try:
            await run(emit)
        except Exception as exc:
            # Type only, because messages can hold sensitive text. LLMError messages are written to be safe.
            detail = str(exc) if isinstance(exc, LLMError) else type(exc).__name__
            logger.error("chat run failed: %s", detail)
            busy = isinstance(exc, Overloaded)
            await emit("error", {"message": BUSY_MESSAGE if busy else ERROR_MESSAGE})
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(work())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), heartbeat_s)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                break
            yield format_event(*item)
        yield format_event("done", {})
    finally:
        task.cancel()
