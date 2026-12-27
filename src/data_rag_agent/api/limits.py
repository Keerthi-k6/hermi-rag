"""Request size limit and browser security headers, as plain ASGI so that streaming is untouched."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

MAX_BODY_BYTES = 64 * 1024
HEADERS = [
    (b"content-security-policy", b"default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
]

Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Message, Receive, Send], Awaitable[None]]


class Limits:
    def __init__(self, app: App) -> None:
        self._app = app

    async def __call__(self, scope: Message, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *HEADERS]
            await send(message)

        if scope["method"] == "POST" and not _acceptable(dict(scope["headers"])):
            headers = [(b"content-type", b"application/json")]
            await send_with_headers({"type": "http.response.start", "status": 413, "headers": headers})
            body = b'{"detail":"The request needs a Content-Length of at most 64 KB"}'
            await send({"type": "http.response.body", "body": body})
            return
        await self._app(scope, receive, send_with_headers)


def _acceptable(headers: dict[bytes, bytes]) -> bool:
    """The server never reads past Content-Length, so checking the header bounds the body."""
    length = headers.get(b"content-length", b"")
    return length.isdigit() and len(length) < 10 and int(length) <= MAX_BODY_BYTES
