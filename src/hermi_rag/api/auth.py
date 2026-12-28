"""Optional API keys, as `Authorization: Bearer <key>` or as the password of HTTP Basic.

Basic makes the browser ask for the key by itself, so the UI needs no login page.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
from collections.abc import Sequence

from .limits import App, Message, Receive, Send

OPEN_PATHS = frozenset({"/api/health", "/api/ready"})


class ApiKeys:
    """Rejects requests without a valid key and stores who is calling in `scope["state"]["client"]`."""

    def __init__(self, app: App, keys: Sequence[str]) -> None:
        self._app = app
        self._digests = [hashlib.sha256(key.encode()).digest() for key in keys]

    async def __call__(self, scope: Message, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._digests or scope["path"] in OPEN_PATHS:
            await self._app(scope, receive, send)
            return
        digest = hashlib.sha256(_key(dict(scope["headers"]).get(b"authorization", b""))).digest()
        # Compare with every key so that timing does not reveal which one matched.
        if not any([hmac.compare_digest(digest, known) for known in self._digests]):
            headers = [(b"content-type", b"application/json"), (b"www-authenticate", b'Basic realm="Hermi"')]
            await send({"type": "http.response.start", "status": 401, "headers": headers})
            await send({"type": "http.response.body", "body": b'{"detail":"A valid API key is required"}'})
            return
        scope.setdefault("state", {})["client"] = digest.hex()[:16]
        await self._app(scope, receive, send)


def _key(header: bytes) -> bytes:
    scheme, _, value = header.partition(b" ")
    if scheme.lower() == b"bearer":
        return value.strip()
    if scheme.lower() == b"basic":
        try:
            return base64.b64decode(value, validate=True).partition(b":")[2]
        except binascii.Error:
            return b""
    return b""
