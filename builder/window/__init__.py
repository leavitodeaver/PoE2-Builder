"""The tool in a window of its own, and in it the trade site as a second view (WIN1; THE USER, 25 and 30 Dec 2026).

    link.py      the server's end: starts the window as a program of its own, talks to it over its pipes
    windows.py   the window on Windows: pywebview (WebView2, the system's own) for our page, a bare WebView2 for the trade site
    linux.py     the window on Linux: the system's own Python with WebKitGTK, nothing from PyPI

The window is a separate program so that a fault in it can't end a search, and so that Linux can use the system's Python.
Where it can't start, the page opens in the user's browser as before.

The trade site's view is the user's: they pass the site's check in it and sign in if they like. The tool only runs its few
lookups from the page shown there and reads the answers. It never changes the browser's name, never touches the site's check,
and never reads, keeps or logs cookies, passwords or the account's name (rules of the job, 30 Dec 2026).

What goes over the pipes: one JSON object a line, UTF-8.
    to the window     {"do": "page", "url"}  {"do": "front"}  {"do": "trade", "words", "path"}  {"do": "home"}
                      {"do": "ask", "id", "method", "path", "body"}  {"do": "close"}
    from the window   {"is": "shown"}  {"is": "failed", "why"}  {"is": "trade", "state", "status"}
                      {"is": "answer", "id", "status", "headers", "body"} or {"is": "answer", "id", "error"}  {"is": "closed"}
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from builder.window.link import Window

current: Window | None = None  # this server's window, set by the launcher (builder/web/__main__.py); None: the page is in a browser
