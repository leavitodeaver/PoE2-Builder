"""(U330, proposal J) The setups of a skill in the order in which they suit it (POE2_SEARCH_FIT_ORDER=1, OFF).

As it was, a skill's setups came as enumerate_skeletons lists them: by the ascendancies' names, A to Z, and within each by the
weapon table. A search of 10 minutes on five engines goes on with five to 35 setups of 788 to 1,027, so a request that names no
class was built as an Abyssal Lich, an Acolyte of Chayula, an Amazon or an Assassin (four runs, 30 Dec 2026). The skill screen set
every skill up as the first of them, with the first two rows of the weapon table: often one weapon with two off hands.

Here, from the game's data alone and never as a filter:

- **How an ascendancy suits a skill** (fits): the skill's types and tags and the setup's weapons, looked for in the lines of the
  ascendancy's own passives; and, at REGION's weight, in the notables near its class's start. A term counts by how few of the
  ascendancies speak of it: "Damage" stands in all of them and says nothing.
- **The order** goes along the diagonals of (ascendancy, weapons): the best with the first weapons, then the second best with
  those and the best with the second weapons, and so on, so that a list cut anywhere holds several of both.
- **The weapons:** another main hand comes before another off hand of the same one.

LOW, search-effort settings: REGION, and the measure itself. What it puts last still comes last, not never.
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from builder.search import screen_order

SWITCH = "POE2_SEARCH_FIT_ORDER"
REGION = 0.5  # the notables near the class's start, beside the ascendancy's own passives (1)


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def weapon_words(*weapons: str | None) -> set[str]:
    """The words by which the passives speak of a setup's weapons ("One Hand Mace": mace, one handed)."""
    out: set[str] = set()
    for weapon in weapons:
        text = screen_order.canonical(weapon or "")
        for hands in ("one hand", "two hand"):
            if text.startswith(hands + " "):
                text = text[len(hands) + 1:]
                out |= {hands + "ed", text} if text in ("mace", "sword", "axe") else {text}
        if text:
            out.add(text)
    return out


def own_lines(ctx: Any, ascendancy: str) -> list[str]:
    """The lines of an ascendancy's own passives (an alternate one's, Abyssal Lich's, where it changes the ones it shares)."""
    out: list[str] = []
    for i in ctx.ascendancy_graph(ascendancy)[1]:
        node = ctx.nodes[i]
        own = (node.get("variants") or {}).get(ascendancy) or node
        out += [screen_order.plain(t) for t in own.get("stats") or []]
    return out


def _texts(ctx: Any) -> tuple[dict[str, list[tuple[str, float]]], dict[str, list[tuple[str, float]]]]:
    """({ascendancy: its passives' lines}, {class: the lines of the notables near its start, nearer ones more}), kept. None gains by
    having more lines than the middle one: Master at Arms has 77 of 17 to 35 elsewhere, one for every weapon and kind of skill, and
    stood first or second for 13 of 14 skills, Spark among them."""
    held = ctx.__dict__.setdefault("_fit_texts", None)
    if held is None:
        lines = {name: own_lines(ctx, name) for name in ctx.ascendancies}
        counts = sorted(len(found) for found in lines.values() if found)
        middle = counts[len(counts) // 2] if counts else 1
        own = {name: [(t, min(1.0, middle / max(1, len(found)))) for t in found] for name, found in lines.items()}
        near = {name: [(screen_order.plain(t), 1.0 - steps / (screen_order.REGION + 1))
                       for node, steps in screen_order.class_region(ctx.data.tree, name) for t in node.get("stats") or []]
                for name in {ctx.class_of[a] for a in own}}
        held = ctx.__dict__["_fit_texts"] = (own, near)
    return held


def _held(ctx: Any, term: str) -> tuple[dict[str, float], dict[str, float]]:
    """How much of a term each ascendancy's lines hold, and each class's ({name: weight of the lines that speak of it}), kept."""
    kept = ctx.__dict__.setdefault("_fit_terms", {})
    if term not in kept:
        pattern = re.compile(r"\b(" + "|".join(re.escape(w) for w in screen_order.words(term)) + r")\b", re.I)
        found = []
        for texts in _texts(ctx):
            sums = {name: sum(w for line, w in lines if pattern.search(screen_order.other_thing(term, line)))
                    for name, lines in texts.items()}
            found.append({name: n for name, n in sums.items() if n > 0})
        kept[term] = (found[0], found[1])
    return kept[term]


def _suits(found: list[dict[str, float]], names: list[str]) -> dict[str, float]:
    """{name: 0..1}: how much of the terms each one's lines hold, a term by how few of `names` hold it."""
    raw = dict.fromkeys(names, 0.0)
    for counts in found:
        there = [name for name in names if name in counts]
        for name in there:
            raw[name] += math.log1p(counts[name]) * math.log(len(names) / len(there))
    top = max(raw.values(), default=0.0)
    return {name: value / top if top > 0 else 0.0 for name, value in raw.items()}


def fits(ctx: Any, skill: str, weapons: tuple[str | None, ...], ascendancies: list[str]) -> dict[str, float]:
    """{ascendancy: how well it suits the skill with these weapons, 0 to 1 + REGION}."""
    held = ctx.__dict__.setdefault("_fits", {})
    key = (skill, weapons, tuple(ascendancies))
    if key not in held:
        found = [_held(ctx, t) for t in sorted(screen_order.skill_terms(ctx, skill) | weapon_words(*weapons)) if t]
        classes = sorted({ctx.class_of[a] for a in ascendancies})
        by_own, by_class = _suits([f[0] for f in found], ascendancies), _suits([f[1] for f in found], classes)
        held[key] = {a: by_own[a] + REGION * by_class[ctx.class_of[a]] for a in ascendancies}
    return held[key]


def weapons_first(rows: list, main: Callable[[Any], Any]) -> list:
    """`rows` in their order, but every main hand's first row before any one's second."""
    seen: Counter = Counter()
    keyed = []
    for at, row in enumerate(rows):
        keyed.append((seen[main(row)], at, row))
        seen[main(row)] += 1
    return [row for *_, row in sorted(keyed, key=lambda k: k[:2])]


def apart(rows: list[tuple]) -> list[tuple]:
    """A skill's (main hand, sub-type, off hand) rows for the skill screen, which takes the first two. Off: as given."""
    return weapons_first(rows, lambda row: row[:2]) if on() else rows


def _weapons(setup: Any) -> tuple:
    return (setup.weapon, setup.weapon_sub, setup.offhand)


def order(ctx: Any, setups: list) -> list:
    """`setups` with each skill's own in the order above, in the places which that skill's setups have. Off: as given."""
    if not on():
        return setups
    by_skill: dict[str, list] = {}
    for setup in setups:
        by_skill.setdefault(setup.main_skill, []).append(setup)
    ordered = {skill: iter(_ordered(ctx, skill, mine)) for skill, mine in by_skill.items()}
    return [next(ordered[setup.main_skill]) for setup in setups]


def _ordered(ctx: Any, skill: str, setups: list) -> list:
    ascendancies = sorted({s.ascendancy for s in setups})
    kinds = weapons_first(list(dict.fromkeys(_weapons(s) for s in setups)), lambda kind: kind[:2])
    place = {}
    for at, kind in enumerate(kinds):
        worth = fits(ctx, skill, (kind[0], kind[2]), ascendancies)
        for rank, name in enumerate(sorted(ascendancies, key=lambda a: -worth[a])):
            place[name, kind] = (at + rank, rank)
    first: dict[tuple, int] = {}  # (one source of the skill, or one passive route, before the next of the same place)
    keyed = []
    for at, setup in enumerate(setups):
        spot = (setup.ascendancy, _weapons(setup))
        first[spot] = first.get(spot, -1) + 1
        keyed.append((getattr(setup, "seeded", False) is False, first[spot], place[spot], at, setup))
    return [setup for *_, setup in sorted(keyed, key=lambda k: k[:4])]


def screen_ascendancy(ctx: Any, skill: str, weapons: tuple[str | None, ...], first: str | None) -> str | None:
    """The ascendancy the skill screen sets a skill up with: the one that suits it best. Off: `first`."""
    names = list(getattr(ctx, "ascendancies", None) or [])
    if not on() or len(names) < 2:
        return first
    worth = fits(ctx, skill, weapons, sorted(names))
    return max(sorted(names), key=lambda a: worth[a])
