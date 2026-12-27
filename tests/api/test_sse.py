import asyncio
import json
from typing import Any

from data_rag_agent.api.sse import ERROR_MESSAGE, format_event, stream


def parse(frame: str) -> tuple[str, Any]:
    event, data = frame.strip().split("\n")
    return event.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def test_newlines_stay_inside_one_data_line() -> None:
    frame = format_event("token", {"text": "a\nb\r\n\n"})
    assert frame.endswith("\n\n")
    assert parse(frame) == ("token", {"text": "a\nb\r\n\n"})


async def test_events_keep_order_and_end_with_done() -> None:
    async def run(emit: Any) -> None:
        await emit("route", {"route": "docs"})
        await emit("final", {"text": "x"})

    frames = [parse(f) async for f in stream(run)]
    assert [name for name, _ in frames] == ["route", "final", "done"]


async def test_failure_sends_a_generic_error_then_done() -> None:
    async def run(emit: Any) -> None:
        raise RuntimeError("password=hunter2")

    frames = [parse(f) async for f in stream(run)]
    assert frames == [("error", {"message": ERROR_MESSAGE}), ("done", {})]


async def test_slow_run_sends_keep_alive_comments() -> None:
    async def run(emit: Any) -> None:
        await asyncio.sleep(0.05)

    frames = [f async for f in stream(run, heartbeat_s=0.01)]
    assert frames[0] == ": keep-alive\n\n"
    assert parse(frames[-1]) == ("done", {})


async def test_closing_the_stream_cancels_the_run() -> None:
    cancelled = asyncio.Event()

    async def run(emit: Any) -> None:
        await emit("route", {})
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    events = stream(run)
    await anext(events)
    await events.aclose()
    await asyncio.wait_for(cancelled.wait(), 1)
