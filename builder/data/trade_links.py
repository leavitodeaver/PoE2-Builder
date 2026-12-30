"""(SEEDS1, part D) Links that open a search on the trade site, made here without asking it: the address holds the search itself.

The site names each search by the search's own text, gzipped and in URL-safe base64 without the closing "=" (checked: all 510 answers
saved in data/trade/searches unpack to what was asked). So a link costs none of our requests; the site is asked when somebody opens it.
Path of Building opens searches the site has never seen in this very way: its "Buy similar" (CompareBuySimilar.lua 184-195) and its
trader search (TradeQuery.lua 1398). UNVERIFIED by our own click: the site's data service refused such a name (PRICE1, 27 Dec), the
page itself wasn't tried.

A Timeless jewel's seed is the value of its own line, one filter for each conqueror (checked: the site's saved filter list,
data/trade/stats.json: "Remembrancing # songworthy deeds by the line of Medved" and the like)."""

from __future__ import annotations

import base64
import gzip
import json
import urllib.parse
from collections.abc import Iterable

from builder.data.trade import site_url

SEED_LINE = "explicit.stat_3418580811"
OPTIONS = {"Vorana": 21, "Medved": 22, "Olroth": 23, "Amanamu": 24, "Kulemak": 25, "Kurgal": 26, "Tecrod": 27, "Ulaman": 28}


def packed(query: dict) -> str:
    text = json.dumps(query, separators=(",", ":"), ensure_ascii=False).encode()
    return base64.urlsafe_b64encode(gzip.compress(text, mtime=0)).decode().rstrip("=")


def unpacked(name: str) -> dict:
    return json.loads(gzip.decompress(base64.urlsafe_b64decode(name + "=" * (-len(name) % 4))))


def search_link(league: str, query: dict) -> str:
    """The address of this search (the site's "query" part, without its sorting)."""
    return site_url(league, packed(query))


def seed_filter(conqueror: str, seed: int) -> dict:
    return {"id": f"{SEED_LINE}|{OPTIONS[conqueror]}", "value": {"min": seed, "max": seed}}


def seed_query(jewel: str, seeds: Iterable[int], conquerors: Iterable[str]) -> dict:
    """Heroic Tragedy or Undying Hate with any of these seeds by any of these conquerors, sellers offline too: such a jewel
    is rare enough to wait for."""
    filters = [seed_filter(name, seed) for seed in seeds for name in conquerors]
    return {"status": {"option": "any"}, "name": jewel, "type": "Timeless Jewel",
            "stats": [{"type": "count", "value": {"min": 1}, "filters": filters}]}


def seed_link(league: str, jewel: str, seeds: Iterable[int], conquerors: Iterable[str]) -> str:
    return search_link(league, seed_query(jewel, seeds, conquerors))


def with_links(lists: list[dict], league: str | None) -> list[dict]:
    """SeedSearch.lists' rows, each with the address of a search for its seed (`link`), and each list with one search a conqueror
    for all its seeds (`links`: how many filters the site takes from a guest isn't known; 20 are fewer than what has worked)."""
    if not league:
        return lists
    out = []
    for found in lists:
        jewel, names = found["jewel"], found["conquerors"]
        out.append({**found, "rows": [{**row, "link": seed_link(league, jewel, [row["seed"]], names)} for row in found["rows"]],
                    "links": [{"conqueror": name, "link": seed_link(league, jewel, [row["seed"] for row in found["rows"]], [name])}
                              for name in names]})
    return out
