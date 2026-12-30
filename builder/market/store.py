"""Every listing the tool has read, with its time and price (PRICE1; the brief: "WHAT WAS SEEN IS KEPT").

One SQLite file beside the trade client's own (data/trade/seen.sqlite3), shared by every process on the PC. An item keeps
its first and last look; each new price is a row of its own, so "asked 3 divines on Tuesday, 2 now" can be told. No seller.
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

from builder.data import DATA_ROOT
from builder.market.read import Listing

COLUMNS = ("id", "league", "kind", "base", "name", "rarity", "level", "amount", "currency", "divine", "seen", "listed",
           "query", "text", "stats", "lines", "figures", "marks", "gone")
PACKED = {"stats", "lines", "figures", "marks"}  # kept as JSON


class Store:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else DATA_ROOT / "trade" / "seen.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._open()) as db, db:
            db.execute(f"CREATE TABLE IF NOT EXISTS items ({', '.join(COLUMNS)}, first REAL, PRIMARY KEY (id))")
            db.execute("CREATE INDEX IF NOT EXISTS items_kind ON items (league, kind, seen)")
            db.execute("CREATE TABLE IF NOT EXISTS prices (id TEXT, at REAL, amount REAL, currency TEXT, divine REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS prices_id ON prices (id, at)")
            db.execute("CREATE TABLE IF NOT EXISTS facts (name TEXT PRIMARY KEY, value TEXT, at REAL)")

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30)  # (another process may be writing)

    # Items ----------------------------------------------------------------------------------------------------------

    def add(self, items: Iterable[Listing]) -> int:
        """Keep what was read; an older look at an item never replaces a newer one. Returns how many are new to the store."""
        new = 0
        with closing(self._open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for item in items:
                old = db.execute("SELECT seen, first FROM items WHERE id = ?", (item.id,)).fetchone()
                new += old is None
                last = db.execute("SELECT amount, currency FROM prices WHERE id = ? AND at <= ? ORDER BY at DESC LIMIT 1",
                                  (item.id, item.seen)).fetchone()
                if item.amount and (last is None or tuple(last) != (item.amount, item.currency)):
                    db.execute("INSERT INTO prices VALUES (?, ?, ?, ?, ?)", (item.id, item.seen, item.amount, item.currency, item.divine))
                if old is not None and old[0] > item.seen:
                    db.execute("UPDATE items SET first = MIN(first, ?) WHERE id = ?", (item.seen, item.id))
                    continue
                first = item.seen if old is None else min(old[1], item.seen)
                row = [json.dumps(v, ensure_ascii=False) if c in PACKED else v for c in COLUMNS for v in [getattr(item, c)]]
                db.execute(f"INSERT OR REPLACE INTO items VALUES ({', '.join('?' * (len(COLUMNS) + 1))})", (*row, first))
        return new

    def gone(self, ids: Iterable[str], now: float | None = None) -> None:
        now = time.time() if now is None else now
        with closing(self._open()) as db, db:
            db.executemany("UPDATE items SET gone = ? WHERE id = ? AND gone IS NULL", [(now, i) for i in ids])

    def get(self, ids: Iterable[str]) -> dict[str, Listing]:
        ids, found = list(ids), {}
        with closing(self._open()) as db:
            for at in range(0, len(ids), 500):
                part = ids[at:at + 500]
                for row in db.execute(f"SELECT {', '.join(COLUMNS)} FROM items WHERE id IN ({', '.join('?' * len(part))})", part):
                    found[row[0]] = _item(row)
        return found

    def find(self, league: str, kind: str | None = None, since: float | None = None, live: bool = True) -> list[Listing]:
        """Items of a league, newest look first; `kind` a site category or its beginning ("accessory"), `live` without those
        found sold."""
        where, given = ["league = ?"], [league]
        if kind:
            where.append("(kind = ? OR kind LIKE ?)")
            given += [kind, kind + ".%"]
        if since is not None:
            where.append("seen >= ?")
            given.append(since)
        if live:
            where.append("gone IS NULL")
        with closing(self._open()) as db:
            return [_item(row) for row in db.execute(f"SELECT {', '.join(COLUMNS)} FROM items WHERE {' AND '.join(where)} "
                                                     "ORDER BY seen DESC, id", given)]

    def prices(self, item_id: str) -> list[tuple[float, float, str, float | None]]:
        """(when, amount, currency, divines) of each different price seen, oldest first."""
        with closing(self._open()) as db:
            return db.execute("SELECT at, amount, currency, divine FROM prices WHERE id = ? ORDER BY at", (item_id,)).fetchall()

    def count(self) -> int:
        with closing(self._open()) as db:
            return db.execute("SELECT COUNT(*) FROM items").fetchone()[0]

    # What the site taught us ----------------------------------------------------------------------------------------

    def fact(self, name: str, max_age: float | None = None):
        with closing(self._open()) as db:
            row = db.execute("SELECT value, at FROM facts WHERE name = ?", (name,)).fetchone()
        return json.loads(row[0]) if row and (max_age is None or time.time() - row[1] <= max_age) else None

    def learn(self, name: str, value) -> None:
        with closing(self._open()) as db, db:
            db.execute("INSERT OR REPLACE INTO facts VALUES (?, ?, ?)", (name, json.dumps(value), time.time()))


def _item(row: tuple) -> Listing:
    fields = {c: json.loads(v) if c in PACKED else v for c, v in zip(COLUMNS, row)}
    return Listing(**{**fields, "lines": tuple(fields["lines"]), "marks": tuple(fields["marks"])})
