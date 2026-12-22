"""Only this page may use this server.

(UI10, FRESH_AUDIT A8, 21 Dec 2026) The server listens on this PC only, but any web page open in the browser can send requests
to 127.0.0.1 too: a POST with no body to /api/prices/calibration/cancel, or (with a name its owner points at 127.0.0.1) every
answer, saved requests included. A browser says where a request comes from, so requests from other pages are refused.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

# The names this PC has for itself; the port is free (the launcher takes the first free one)
LOCAL_NAMES = {"127.0.0.1", "localhost", "::1"}


def refusal(path: str, headers: dict[str, str]) -> str | None:
    """Why this request isn't the page's own, or None. `headers`: lower-case names. A program that sends no browser headers
    (the launcher, curl, a test) is let through: it runs on this PC already."""
    host = headers.get("host", "")
    try:
        name = urlsplit(f"//{host}").hostname
    except ValueError:
        name = None
    if name not in LOCAL_NAMES:
        return "this page answers only at 127.0.0.1 or localhost"
    if (origin := headers.get("origin")) is not None and origin.lower() != f"http://{host}".lower():
        return "a page from another address can't use this server"
    # (an <img>, a link or a no-cors fetch sends no Origin, but the browser names the kind; opening the page itself from
    # another site's link is fine, so only the API is closed to them)
    if path.startswith("/api/") and headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return "a page from another address can't use this server"
    return None


class LocalOnly:
    """The ASGI layer in front of the app."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket"):
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}
            why = refusal(scope.get("path", ""), headers)
            if why is not None:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                    return
                body = json.dumps({"detail": f"Refused: {why}."}).encode("utf-8")
                await send({"type": "http.response.start", "status": 403,
                            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
