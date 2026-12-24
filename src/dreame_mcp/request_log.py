"""Record of the last REST requests, at GET /api/v1/request-log.

The installer test reads it to prove that the pages of the installed app reach
the backend. Paths only: query strings, headers and bodies are not kept.
"""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime

PATH = "/api/v1/request-log"


class RequestLog:
    """ASGI middleware. Not BaseHTTPMiddleware, which would buffer MCP streams."""

    def __init__(self, app, entries: deque, counter: dict[str, int]) -> None:
        self.app = app
        self.entries = entries
        self.counter = counter

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/") and scope["path"] != PATH:
            self.counter["count"] += 1
            self.entries.append(
                {"time": datetime.now(UTC).isoformat(), "method": scope["method"], "path": scope["path"]}
            )
        await self.app(scope, receive, send)


def install_request_log(app, size: int = 200) -> None:
    entries: deque = deque(maxlen=size)
    counter = {"count": 0}
    app.add_middleware(RequestLog, entries=entries, counter=counter)

    @app.get(PATH)
    async def request_log() -> dict:
        return {"success": True, "count": counter["count"], "requests": list(entries)}
