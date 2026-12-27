"""Per-request trace: OpenTelemetry spans, the trace shown in the UI, and a local JSON line."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from opentelemetry import trace

from ..models import Answer, TraceStep, Usage
from .redact import redact

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]


async def discard(event: str, data: dict[str, Any]) -> None:
    """An `Emit` for callers that do not stream."""


class Recorder:
    def __init__(self, emit: Emit = discard) -> None:
        self.emit = emit
        self.steps: list[TraceStep] = []
        self.usage = Usage()
        self.trace_id = uuid.uuid4().hex
        self._started = time.perf_counter()
        self._tracer = trace.get_tracer("data_rag_agent")

    @property
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self._started) * 1000

    def add_usage(self, usage: Usage) -> None:
        self.usage = Usage(
            input_tokens=self.usage.input_tokens + usage.input_tokens,
            output_tokens=self.usage.output_tokens + usage.output_tokens,
            estimated=self.usage.estimated or usage.estimated,
        )

    @asynccontextmanager
    async def request(self) -> AsyncIterator[None]:
        """The root span. Its id becomes the trace id when an OpenTelemetry SDK is configured."""
        with self._tracer.start_as_current_span(
            "chat", record_exception=False, set_status_on_exception=False
        ) as span:
            context = span.get_span_context()
            if context.is_valid:
                self.trace_id = f"{context.trace_id:032x}"
            yield

    @asynccontextmanager
    async def step(self, name: str) -> AsyncIterator[TraceStep]:
        """Time a step. The caller adds attributes to the yielded object."""
        step = TraceStep(name=name)
        started = time.perf_counter()
        # Exceptions are recorded by type only: messages can contain secrets.
        with self._tracer.start_as_current_span(
            name, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                yield step
            except Exception as exc:
                step.status = "error"
                step.attributes["error"] = type(exc).__name__
                raise
            finally:
                step.duration_ms = round((time.perf_counter() - started) * 1000, 3)
                step.attributes = redact(step.attributes)
                span.set_attribute("status", step.status)
                for key, value in step.attributes.items():
                    span.set_attribute(
                        key, value if isinstance(value, str | int | float) else json.dumps(value)
                    )
                self.steps.append(step)
        await self.emit("trace", step.model_dump(mode="json"))


async def write_json(path: Path, question: str, answer: Answer) -> None:
    """Append one redacted line per request."""
    record = {
        "time": datetime.now(UTC).isoformat(),
        "trace_id": answer.trace_id,
        "question": redact(question),
        "route": answer.route,
        "refused": answer.refused,
        "retries": answer.retries,
        "latency_ms": answer.latency_ms,
        "llm": {"provider": answer.llm_provider, "model": answer.llm_model, "is_mock": answer.is_mock},
        "usage": answer.usage.model_dump(),
        "steps": [step.model_dump(mode="json") for step in answer.trace],
    }
    await asyncio.to_thread(_append, path, json.dumps(record))


async def write_failure(path: Path, question: str, error: Exception) -> None:
    """Record a request that produced no answer. Only the error type is kept."""
    record = {
        "time": datetime.now(UTC).isoformat(),
        "question": redact(question),
        "error": type(error).__name__,
    }
    await asyncio.to_thread(_append, path, json.dumps(record))


def _append(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(line + "\n")
