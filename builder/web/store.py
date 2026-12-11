"""Saved build requests in a local SQLite file (data/requests.sqlite, or POE2_REQUESTS_DB=<path>)."""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

from builder.data import DATA_ROOT
from builder.request.schema import BuildRequest


class StaleVersion(Exception):
    """(UI8) A Save from a copy of a request opened before another tab (or the Library) saved it."""

    def __init__(self, request_id: int, opened: int | None, current: int) -> None:
        super().__init__(f"request {request_id} is at version {current}, the copy saved was version {opened}")
        self.request_id, self.opened, self.current = request_id, opened, current


class RequestStore:
    def __init__(self, path: Path | None = None) -> None:
        # (UI8; the manager 10 Dec) POE2_REQUESTS_DB=<path>: a test server keeps its own file, so it never writes into
        # THE USER's saved requests (data/ is shared with the real list through the data junction)
        override = os.environ.get("POE2_REQUESTS_DB", "").strip()
        self.path = Path(path) if path else Path(override) if override else DATA_ROOT / "requests.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS requests ("
                "id INTEGER PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL, updated_at REAL NOT NULL)"
            )
            # (UI8; the manager's ruling 10 Dec on two tabs with one request) each row's version: a Save from a copy
            # opened before another tab's Save is stale (an older file gains the column, every row at 1)
            columns = {row[1] for row in db.execute("PRAGMA table_info(requests)")}
            if "version" not in columns:
                db.execute("ALTER TABLE requests ADD COLUMN version INTEGER NOT NULL DEFAULT 1")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def list(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT id, name, updated_at FROM requests ORDER BY updated_at DESC").fetchall()
        return [{"id": r[0], "name": r[1], "updated_at": r[2]} for r in rows]

    def get(self, request_id: int) -> BuildRequest | None:
        with self._connect() as db:
            row = db.execute("SELECT body FROM requests WHERE id = ?", (request_id,)).fetchone()
        return BuildRequest.model_validate_json(row[0]) if row else None

    def version(self, request_id: int) -> int | None:
        with self._connect() as db:
            row = db.execute("SELECT version FROM requests WHERE id = ?", (request_id,)).fetchone()
        return row[0] if row else None

    def save(self, request: BuildRequest, request_id: int | None = None) -> int:
        return self.save_reporting(request, request_id)[0]

    def save_reporting(self, request: BuildRequest, request_id: int | None = None) -> tuple[int, bool]:
        """Save; (id, recreated): recreated when request_id's row was gone (deleted in another tab or the Library),
        so it was saved as a new entry (UI8; UIBREAK1 F13: it used to report a save that wrote nothing)."""
        return self.save_checked(request, request_id)[:2]

    def save_checked(self, request: BuildRequest, request_id: int | None = None,
                     version: int | None = None) -> tuple[int, bool, int]:
        """Save; (id, recreated, the row's new version). With `version` (the one the page opened), a row saved since
        by someone else raises StaleVersion instead of being overwritten; without it the row is overwritten."""
        body = request.model_dump_json()
        with self._connect() as db:
            if request_id is not None:
                match, args = ("id = ? AND version = ?", (request_id, version)) if version is not None else ("id = ?", (request_id,))
                cursor = db.execute(f"UPDATE requests SET name = ?, body = ?, updated_at = ?, version = version + 1 WHERE {match}",
                                    (request.name, body, time.time(), *args))
                if cursor.rowcount:
                    now = db.execute("SELECT version FROM requests WHERE id = ?", (request_id,)).fetchone()[0]
                    return request_id, False, now
                row = db.execute("SELECT version FROM requests WHERE id = ?", (request_id,)).fetchone()
                if row:
                    raise StaleVersion(request_id, version, row[0])
            # A new id is never a deleted one's (the table has no AUTOINCREMENT, so SQLite would reuse the highest):
            # a tab still holding a deleted id must not overwrite someone else's new request
            db.execute("CREATE TABLE IF NOT EXISTS id_high (v INTEGER NOT NULL)")
            high = db.execute("SELECT MAX(v) FROM id_high").fetchone()[0] or 0
            top = db.execute("SELECT MAX(id) FROM requests").fetchone()[0] or 0
            new_id = max(high, top, request_id or 0) + 1
            db.execute("INSERT INTO requests (id, name, body, updated_at, version) VALUES (?, ?, ?, ?, 1)",
                       (new_id, request.name, body, time.time()))
            db.execute("DELETE FROM id_high")
            db.execute("INSERT INTO id_high (v) VALUES (?)", (new_id,))
            return new_id, request_id is not None, 1

    def delete(self, request_id: int) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM requests WHERE id = ?", (request_id,))
