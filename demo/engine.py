"""Request handler for the static online demo.

The demo runs the unmodified BeyondVIX FastAPI application, in synthetic mode, inside the browser
(Pyodide). This module passes one HTTP request to the ASGI application and returns the response, so
the browser computes every number with the same code as the local server. ``build.py`` uses the same
handler to precompute the default views, so the precomputed and the live paths go through identical code.
"""
from __future__ import annotations

import asyncio
import sys
from typing import Any
from urllib.parse import urlsplit

_APP: Any = None


def _run_sync_inline() -> None:
    """WebAssembly in the browser has no threads. FastAPI hands plain `def` endpoints, and Starlette
    hands synchronous response iterators, to anyio's worker-thread pool. Here they run on the calling
    task instead. Only the scheduling changes; the computation is the same."""
    import anyio.to_thread

    async def run_sync(func: Any, *args: Any, **_: Any) -> Any:
        return func(*args)

    anyio.to_thread.run_sync = run_sync  # type: ignore[assignment]


def get_app() -> Any:
    """Create the application once, in synthetic mode (the demo never sees research data)."""
    global _APP
    if _APP is None:
        from beyondvix.api import create_app, load_provider

        if sys.platform == "emscripten":
            _run_sync_inline()
        _APP = create_app(load_provider("synthetic"))
    return _APP


async def handle(method: str, url: str, body: bytes = b"") -> tuple[int, str, str, bytes]:
    """Run one request through the ASGI app; return (status, content type, content disposition, body)."""
    parts = urlsplit(url)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": parts.path,
        "raw_path": parts.path.encode(),
        "query_string": parts.query.encode(),
        "root_path": "",
        # The app accepts loopback Host headers only; the request never leaves this process.
        "headers": [(b"host", b"localhost"), (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode())],
        "client": ("127.0.0.1", 0),
        "server": ("localhost", 80),
    }
    done = asyncio.Event()
    request_sent = False
    status = 500
    headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive() -> dict[str, Any]:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await done.wait()  # report a disconnect only after the response is complete
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = int(message["status"])
            headers.update({k.decode().lower(): v.decode() for k, v in message.get("headers", [])})
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                done.set()

    await get_app()(scope, receive, send)
    return status, headers.get("content-type", ""), headers.get("content-disposition", ""), b"".join(chunks)
