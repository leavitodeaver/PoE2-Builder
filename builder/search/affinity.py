"""(ITEMS30, 1.0.1) Pale Sovereign's Demand: the 1.0 Diamond jewel (Limited to 1) whose Affinities turn the worn items'
modifier types into bonuses.

"Grants a random Lesser Affinity", "Grants a random Moderate Affinity", "Grants (0-1) random Greater Affinity". An Affinity has
a tag (Fire, Life, Attack, ...) and a list of 3, 5 or 7 bonuses; bonus i needs i Equipped Items with a modifier of that tag,
each item counted once a tag (KeywordPopups AffinityModifier, game 27491293).

Evidence:
- the game: Mods UniqueConquerorJewelLesserAffinity1 / ModerateAffinity1 / GreaterAffinity1 hold only an index (1-19 / 1-59 /
  1-19); the table behind it isn't among the exported ones. What each grants (builder/data/affinities_10.json) is poe2db's page of
  24 Dec, and PoB 0.27's own table agrees on 465 of its 485 lines (the file's note names the rest). The order is the game's
  index: 25 different indices on 19 live listings (24 Dec), all of them right;
- 1.0.1 Hotfix (23 Dec): it works in every weapon set. Hotfix 3: modifiers on weapons count.

How the tool counts it (engine/bridge.lua BRIDGE_R10.affinityJewel): before every PoB set-up the worn items are counted, a
what-if's item among them, so the gear search sees an item's modifier types too; the reached bonuses PoB reads (itself or
through a ledger entry) join the jewel; every reached bonus is among the build's own lines ("affinity:<name>") for the text
models. notes() names each bonus and how it is counted.

Which Affinities: the jewel search takes the Lesser, the Moderate and the Greater one that are worth most to the build (best).
UNVERIFIED: whether a socketed rune's or an enchant's line is a "modifier" of its item here: not counted, the lower reading.
"""
from __future__ import annotations

import dataclasses
import itertools
import json
import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

NAME = "Pale Sovereign's Demand"
BASE = "Diamond"
GRADES = ("Lesser", "Moderate", "Greater")
NO_GREATER = "No Greater Affinity"
KEPT = 3  # of each grade, the best alone that are then tried together
# A chosen pair costs far more than the cheapest copy: the 41st to 50th cheapest of over 10,000 listings all asked 10 divine, the
# cheapest 10 exalted (trade, Conquerors of Wraeclast, 24 Dec 01:35; one search, two fetches). So a chosen version is priced at
# least here until its own price is looked up (the Trade button searches the exact Affinities)
CHOSEN_VERSION = 10.0


@lru_cache(maxsize=1)
def table() -> dict[str, dict]:
    """{"Lesser Molten": {"tag": "fire", "lines": [...]}, ...}, in the game's own order."""
    path = Path(__file__).parents[1] / "data" / "affinities_10.json"
    return json.loads(path.read_text(encoding="utf-8"))["affinities"]


def line(name: str) -> str:
    """The jewel's line for this Affinity, as the game and the trade site write it."""
    return f"Grants {name} Affinity"


def unique_text() -> str:
    """The jewel in PoB's own unique format: every Affinity a variant, one selection a grade (tool_uniques.json's `raw`)."""
    names = [f"{name} Affinity" for name in table()] + [NO_GREATER]
    first = [next(i for i, n in enumerate(names, 1) if n.startswith(grade)) for grade in GRADES[:2]]
    return "\n".join([NAME, BASE, *(f"Variant: {n}" for n in names), "Has Alt Variant: true", "Has Alt Variant Two: true",
                      f"Selected Variant: {first[0]}", f"Selected Alt Variant: {first[1]}",
                      f"Selected Alt Variant Two: {len(names)}", "Limited to: 1", "Implicits: 0",
                      *(f"{{variant:{i}}}{line(name)}" for i, name in enumerate(table(), 1))]) + "\n"


@lru_cache(maxsize=1)
def _lua_lists() -> str:
    from builder.ledger import item_lines, translate, wrong

    rows = []
    for name, entry in table().items():
        lines = []
        for text in entry["lines"]:
            parts = [f"text = {json.dumps(text)}"]
            translated = translate(text)
            if translated and translated[0].on_items:
                parts.append("gap = {" + ", ".join(json.dumps(x) for x in item_lines(translated[1])) + "}")
            fixed = wrong(text)
            if fixed and fixed[1] is not None:
                parts.append("fix = {" + ", ".join(json.dumps(x) for x in fixed[1].split("\n")) + "}")
            lines.append("{" + ", ".join(parts) + "}")
        rows.append(f"[{json.dumps(name.lower())}] = {{name = {json.dumps(name)}, tag = {json.dumps(entry['tag'])}, "
                    f"lines = {{{', '.join(lines)}}}}}")
    return "{" + ",\n".join(rows) + "}"


def lua_call(on: bool) -> str:
    """The bridge call that sets the lists: the 97 Affinities under the 1.0 rules, none under 0.5."""
    return f"BRIDGE_R10.setAffinities({_lua_lists() if on else '{ }'})"


def best(variants, score: Callable[[list[tuple[int, ...]]], list[float]], greater: bool) -> tuple[int, ...] | None:
    """The selections (Lesser, Moderate, Greater or none) that score best: every Affinity alone in one batch, then the KEPT best
    of each grade together. `score`: selections -> scores. `greater`: whether a copy with a Greater Affinity is on offer. None
    when the text isn't as expected."""
    names = variants.names
    if NO_GREATER not in names or len(variants.slots) != len(GRADES):
        return None
    none = names.index(NO_GREATER) + 1
    sides = [[i for i in variants.usable if names[i - 1].startswith(f"{grade} ")] for grade in GRADES[:3 if greater else 2]]
    if not all(sides):
        return None
    singles = [i for side in sides for i in side]
    alone = dict(zip(singles, score([(i,) for i in singles])))
    kept = [sorted(side, key=lambda i: (-alone[i], i))[:KEPT] for side in sides]
    kept = kept if greater else [*kept, [none]]
    mixes = list(itertools.product(*kept))
    scored = score([tuple(i for i in mix if i != none) for mix in mixes])
    return max(zip(scored, [tuple(-i for i in mix) for mix in mixes], mixes))[2]


def chosen_price(option, priced):
    """`priced` (jewels.rolled_price's reading) unless it is any copy's floor: a chosen version costs at least CHOSEN_VERSION."""
    if priced.confidence.startswith("trade, this version"):
        return priced
    feed = option.price or 0.0
    return dataclasses.replace(priced, price=max(feed, CHOSEN_VERSION), confidence="estimate (LOW)", price_note=(
        f"estimate: at least {CHOSEN_VERSION:g} div for a copy with {', '.join(option.variants) or 'these Affinities'} (the cheapest "
        "copies, whatever they grant, start at 10 exalted; of over 10,000 listed only about 40 asked less than 10 div, 24 "
        "Dec); the Trade button searches these Affinities"))


def greater_on_offer(budget: float) -> bool:
    """Whether the search may pick a copy with a Greater Affinity: only where price doesn't decide. The game rolls "(0-1)"
    of them; none of 19 listings read on 24 Dec had one, so what such a copy costs isn't known."""
    return math.isinf(budget)


def state(build) -> dict:
    """The bridge's read of the committed build: {active, affinities: [{name, tag, items, lines: [{text, on, set, how}]}], worn}."""
    from builder import rules10

    if not rules10.on():
        return {"active": False}
    return build.call("affinities") or {"active": False}


def notes(build, texts=None) -> list[dict]:
    """The report's rows: each Affinity, the worn items it counts, and each bonus: reached or not, and how it is counted. With the
    build's lines (`texts`), the bridge is asked only when one of them is an Affinity line (most builds: no call)."""
    if texts is not None and not any(str(t).strip().endswith(" Affinity") and str(t).strip().startswith("Grants ") for t in texts):
        return []
    found = state(build)
    if not found.get("active"):
        return []
    worn = list(found.get("worn") or [])
    rows = []
    for affinity in found.get("affinities") or []:
        slots = [w["slot"] for w in worn if affinity["tag"] in (w.get("tags") or [])]
        word = affinity["tag"].replace("_", " ").title()
        parts = []
        for i, bonus in enumerate(affinity["lines"], 1):
            if not bonus.get("on"):
                parts.append(f"{i} items, NOT reached: {bonus['text']}")
                continue
            how = {"pob": "counted", "ledger": "counted (the tool's own reading)"}.get(
                bonus.get("how") or "", "PoB doesn't apply it; a model that reads the build's lines may (likely an UNDERCOUNT)")
            only = f", weapon set {bonus['set']} only" if bonus.get("set") else ""
            parts.append(f"{i} item{'s' if i > 1 else ''}{only}: {bonus['text']}: {how}")
        rows.append({"label": f"{NAME}: {affinity['name']} Affinity ({len(slots)} worn items with {'an' if word[0] in 'AEIOU' else 'a'} {word} modifier)",
                     "value": f"{', '.join(slots) or 'none'}. " + "; ".join(parts)})
    rows.append({"label": f"{NAME}: what is counted", "value": (
        "each worn item once for each modifier type it has (its own and its base's modifiers; not runes or enchants: UNVERIFIED, "
        "the lower reading); weapons for their own weapon set. The lists are poe2db's, checked against Path of Building 0.27's")})
    return rows
