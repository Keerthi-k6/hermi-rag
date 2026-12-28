"""HTTP API. Run with `uvicorn --factory hermi_rag.api.app:create_app`."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response  # type: ignore[import-not-found,unused-ignore]
from fastapi.middleware.cors import CORSMiddleware  # type: ignore[import-not-found,unused-ignore]
from fastapi.middleware.trustedhost import (  # type: ignore[import-not-found,unused-ignore]
    TrustedHostMiddleware,
)
from fastapi.responses import StreamingResponse  # type: ignore[import-not-found,unused-ignore]
from fastapi.staticfiles import StaticFiles  # type: ignore[import-not-found,unused-ignore]
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ..bootstrap import Components, build_components
from ..config import Settings
from ..llm.http import LLMError
from ..models import Answer, ChatRequest
from ..observability.metrics import REJECTED, REQUESTS, observe
from ..observability.otel import configure_tracing
from ..observability.recorder import Emit, discard, write_failure, write_json
from .admission import Admission, Overloaded, RateLimiter
from .auth import ApiKeys
from .limits import Limits
from .sse import stream

logger = logging.getLogger(__name__)

Build = Callable[[Settings], Awaitable[Components]]


def create_app(settings: Settings | None = None, build: Build = build_components) -> FastAPI:
    settings = settings or Settings()
    ready: dict[str, Components] = {}
    admission = Admission(settings.max_running, settings.max_waiting, settings.max_wait_s)
    limiter = RateLimiter(settings.rate_limit_per_minute, settings.rate_limit_burst)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_tracing(settings)
        ready["components"] = await build(settings)
        try:
            yield
        finally:
            await ready.pop("components").aclose()

    # The API docs page loads scripts from a CDN, which the content security policy blocks.
    app = FastAPI(title="Hermi", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(ApiKeys, keys=[key.get_secret_value() for key in settings.api_keys])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(Limits)

    async def answer(request: ChatRequest, emit: Emit = discard) -> Answer:
        try:
            async with admission.slot(), asyncio.timeout(settings.request_timeout_s):
                result = await ready["components"].agent.run(request, emit)
        except Overloaded:
            raise
        except Exception as exc:
            REQUESTS.labels("error").inc()
            await save_trace(write_failure(settings.trace_path, request.question, exc))
            raise
        observe(result)
        await save_trace(write_json(settings.trace_path, request.question, result))
        return result

    async def save_trace(write: Awaitable[None]) -> None:
        try:
            await write
        except OSError as exc:
            # Losing the local trace must not change the outcome of the request.
            logger.error("could not write the trace file: %s", type(exc).__name__)

    def admit(request: ChatRequest, http: Request) -> None:
        """Turn a request away before any work starts or a stream opens."""
        client = getattr(http.state, "client", None) or (http.client.host if http.client else "unknown")
        if wait := limiter.retry_after(client):
            REJECTED.labels("rate_limited").inc()
            raise HTTPException(429, "Too many requests", {"Retry-After": str(math.ceil(wait))})
        if request.mode not in ready["components"].modes:
            raise HTTPException(422, f"Retrieval mode {request.mode.value} is disabled")
        try:
            admission.check()
        except Overloaded:
            raise busy() from None

    def busy() -> HTTPException:
        return HTTPException(503, "The server is busy. Try again shortly.", {"Retry-After": "2"})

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
    async def chat(request: ChatRequest, http: Request) -> Answer:
        admit(request, http)
        try:
            return await answer(request)
        except Overloaded:
            raise busy() from None
        except TimeoutError:
            raise HTTPException(504, "The request took too long") from None
        except LLMError as exc:
            logger.warning("model provider failed: %s", exc)
            raise HTTPException(502, "The language model is not available") from None

    @app.post("/api/chat/stream")
    async def chat_stream(request: ChatRequest, http: Request) -> StreamingResponse:
        admit(request, http)
        return StreamingResponse(
            stream(lambda emit: answer(request, emit)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/ready")
    async def readiness() -> dict[str, str]:
        """Fails while a dependency is down, so that a load balancer stops sending traffic here."""
        try:
            async with asyncio.timeout(3):
                await ready["components"].check()
        except Exception as exc:
            logger.warning("not ready: %s", type(exc).__name__)
            raise HTTPException(503, "A dependency is not available") from None
        return {"status": "ready"}

    if settings.metrics_enabled:

        @app.get("/metrics")
        async def metrics() -> Response:
            return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/evals")
    async def evals() -> dict[str, Any]:
        if not settings.report_path.exists():
            raise HTTPException(404, "No eval report yet. Run `make evals`.")
        report: dict[str, Any] = json.loads(settings.report_path.read_text(encoding="utf-8"))
        return report

    if settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")
    return app
