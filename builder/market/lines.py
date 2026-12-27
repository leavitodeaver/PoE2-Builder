"""What can be asked about a kind of item (PRICE1): every line a normal item of it can roll, under the trade site's own id.

The site lists every affix our data gives a spawn weight under an "explicit" id, desecrated and jewel ones too (checked 27 Dec
2026 against its stat list, scratch/prices/work/hashes.py: 2,507 of 2,525; the other 18, three "Damage over Time Multiplier"
and the fishing lines among them, it doesn't list at all, so they can't be asked for).
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from builder.data.rules import rules
from builder.market.read import number
from builder.report.shopping import trade_category
from builder.search.rares import pool_tags, roll


COMMON = 0.1  # share of a kind's bases that must be able to roll a line (a Grasping Mail's implicit gives it a ring's)


@dataclass(frozen=True)
class Roll:
    """A line one kind of item can have."""
    stat: str  # the site's id
    text: str  # the line at its best roll, as the game writes it
    top: float  # that roll as the site counts it (always above zero)
    lower: bool  # the site counts it below zero ("reduced ...")


def kinds(data) -> Callable[[str], str | None]:
    """Base name -> the site's category."""
    return {base["name"]: trade_category(base) for base in data.bases}.get


def needs_level(mod: dict) -> int:
    """The level an item needs for this affix: 80 % of the affix's own, rounded down (checked: 1,163 of 1,183 recorded rares
    need exactly the higher of their base's level and this; the rest mostly less, by a line that lowers it)."""
    return int(0.8 * (mod.get("level") or 0) + 1e-9)


def mods_of(data, category: str | None, level: int | None = None, pools: Iterable[str] = ("Item", "Desecrated")) -> list[dict]:
    """The affixes at least COMMON of a category's normal bases can roll (None: of all equipment), up to what `level` may
    wear."""
    tags = Counter(frozenset(pool_tags(base)) for base in data.bases if rules().normal_base_ok(base)
                   and (trade_category(base) == category if category else (trade_category(base) or "jewel") != "jewel"))
    enough = COMMON * sum(tags.values()) if category else 1
    found = []
    for pool in pools:
        for mod in data.mods.get(pool, []):
            if mod.get("type") not in ("Prefix", "Suffix") or (level is not None and needs_level(mod) > level):
                continue
            spawns = list(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
            if sum(n for own, n in tags.items() if next((value for key, value in spawns if key in own), 0) > 0) >= max(1, enough):
                found.append(mod)
    return found


def rolls(mods: Iterable[dict], wordings: dict[str, dict]) -> dict[str, Roll]:
    """{stat id: its best roll} over the affixes; `wordings`: TradeClient.stats()."""
    best: dict[str, Roll] = {}
    for mod in mods:
        for code, lines in (mod.get("tradeHashes") or {}).items():
            stat = f"explicit.stat_{code}"
            if stat not in wordings:
                continue
            text = roll(" ".join(lines), 1.0)
            value = number(text, wordings[stat]["text"])
            value = 1.0 if value is None else value  # (a line without a number: it is there or not)
            if value and (stat not in best or abs(value) > best[stat].top):
                best[stat] = Roll(stat, text, abs(value), value < 0)
    return best
