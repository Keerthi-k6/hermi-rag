"""HTTP API. Run with `uvicorn --factory data_rag_agent.api.app:create_app`."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException  # type: ignore[import-not-found,unused-ignore]
from fastapi.middleware.cors import CORSMiddleware  # type: ignore[import-not-found,unused-ignore]
from fastapi.middleware.trustedhost import (  # type: ignore[import-not-found,unused-ignore]
    TrustedHostMiddleware,
)
from fastapi.responses import StreamingResponse  # type: ignore[import-not-found,unused-ignore]
from fastapi.staticfiles import StaticFiles  # type: ignore[import-not-found,unused-ignore]

from ..bootstrap import Components, build_components
from ..config import Settings
from ..models import Answer, ChatRequest
from ..observability.otel import configure_tracing
from ..observability.recorder import Emit, discard, write_failure, write_json
from .limits import Limits
from .sse import stream

logger = logging.getLogger(__name__)

Build = Callable[[Settings], Awaitable[Components]]


def create_app(settings: Settings | None = None, build: Build = build_components) -> FastAPI:
    settings = settings or Settings()
    ready: dict[str, Components] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_tracing(settings)
        ready["components"] = await build(settings)
        try:
            yield
        finally:
            await ready.pop("components").aclose()

    # The API docs page loads scripts from a CDN, which the content security policy blocks.
    app = FastAPI(title="Data RAG Agent", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(Limits)

    async def answer(request: ChatRequest, emit: Emit = discard) -> Answer:
        try:
            result = await ready["components"].agent.run(request, emit)
        except Exception as exc:
            await save_trace(write_failure(settings.trace_path, request.question, exc))
            raise
        await save_trace(write_json(settings.trace_path, request.question, result))
        return result

    async def save_trace(write: Awaitable[None]) -> None:
        try:
            await write
        except OSError as exc:
            # Losing the local trace must not change the outcome of the request.
            logger.error("could not write the trace file: %s", type(exc).__name__)

    def check_mode(request: ChatRequest) -> None:
        if request.mode not in ready["components"].modes:
            raise HTTPException(422, f"Retrieval mode {request.mode.value} is disabled")

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        components = ready["components"]
        return {
            "status": "ok",
            "llm_provider": components.llm.provider,
            "is_mock": components.llm.is_mock,
            "components": {"modes": [m.value for m in components.modes]},
        }

    @app.post("/api/chat")
    async def chat(request: ChatRequest) -> Answer:
        check_mode(request)
        return await answer(request)

    @app.post("/api/chat/stream")
    async def chat_stream(request: ChatRequest) -> StreamingResponse:
        check_mode(request)
        return StreamingResponse(
            stream(lambda emit: answer(request, emit)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/evals")
    async def evals() -> dict[str, Any]:
        if not settings.report_path.exists():
            raise HTTPException(404, "No eval report yet. Run `make evals`.")
        report: dict[str, Any] = json.loads(settings.report_path.read_text(encoding="utf-8"))
        return report

    if settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")
    return app
