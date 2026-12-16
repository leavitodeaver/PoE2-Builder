"""(ITEMS19) Uniques that roll a few lines from a large pool: the search chooses the lines for the build.

Grip of Kulemak (Abyssal Signet). PoB writes it (Data/Uniques/Special/Generated.lua) as one variant per game mod named
PassageUnique* with four selections, fixed at variants 1-4 (double Power, Hindered, Abyssal Wasting magnitude,
Infinite Duration), so every build was offered that one copy. 1.0's game data (27404403 Mods) has the same 92
PassageUnique* rows (Amanamu / Kurgal / Ulaman; 11 hybrids of two lines), no spawn weights. Live (trade, Conquerors
of Wraeclast, 16 Dec ~08:00, scratch/items19/tradegrip*.py, 6 requests): 20 listings fetched (the 10 dearest + 10 from
the middle): 17 carry EXACTLY FOUR pool mods (a hybrid counts once; lords mixed on one ring), 3 carry none (checked:
scratch/items19/gripcount.py maps every live line onto the 92 mods, all matched); every listing carries the two
downsides "(20-30)% reduced Presence Area of Effect" / "(20-30)% reduced Light Radius", which PoB's text lacks (they are
items10.UNIQUE_TEXT_10's added lines). So:
- the plain offer is the bare ring (implicit + downsides, no pool line: a real item, 3 of 20), and
- trial() (gear.GearSearch.gear_round's hook, full rounds, after the Cultivation trial) scores every pool mod alone on
  the bare ring for the slot in ONE what-if batch, keeps the best LINES_PER_ITEM that gain (two mods sharing a line's
  wording never together: an UNVERIFIED rule, the cautious side; no live listing shows one), and offers that copy when it
  beats the slot's item after its price.
Pool: every PassageUnique mod but POOL_EXCLUDED: "Amanamu Reduced Movement Penalty" (0.4.0 notes line 619 "can no longer
roll reduced Movement Speed Penalty"; live trade: 0 Grips with the stat). "Abyssal Wasting you inflict has Infinite
Duration" IS in the pool: 1,795 live Grips carry it (trade count search, 16 Dec; 3 fetched show the line), although
poe.ninja's line list omits it (that list is incomplete: it also lacks the live Rage and Blinded lines).
Price: the plain unique's (the feed has one price for every Grip; a ring with these four lines may cost far more: LOW;
the Trade button prices the roll). Under POE2_RULES=0.5: nothing changes (PoB's fixed copy).
POE2_POOL_UNIQUES=0 switches the trial and the bare plain offer off (PoB's fixed copy, as before).
"""
from __future__ import annotations

import dataclasses
import os
import re
from functools import lru_cache

from builder import clock, rules10
from builder.search.radius import compact, variants_of

GRIP = "Grip of Kulemak"
LINES_PER_ITEM = {GRIP: 4}  # (checked: 17 of 20 live listings carry exactly four pool mods, 3 none; see above)
POOL_EXCLUDED = {GRIP: frozenset({"Amanamu Reduced Movement Penalty"})}
LABEL = "Pool lines"
PRICE_NOTE = ("priced as the plain unique: the feed has one price for every copy, a ring with these lines may cost far "
              "more (LOW); the Trade button prices this roll")


def enabled() -> bool:
    return rules10.on() and os.environ.get("POE2_POOL_UNIQUES", "1") != "0"


def is_pool_unique(name: str) -> bool:
    return name in LINES_PER_ITEM


def plain_raw(name: str, raw: str) -> str:
    """The unique as the plain offer: for a pool unique under 1.0, the bare item (no pool line); else `raw`."""
    if not enabled() or not is_pool_unique(name) or variants_of(raw) is None:
        return raw
    return compact(raw, ())


_NUMBER = re.compile(r"[+-]?\(?[\d.]+(?:-[\d.]+)?\)?")


def wording(line: str) -> str:
    return _NUMBER.sub("#", line).strip().lower()


@lru_cache(maxsize=8)
def pool(name: str, raw: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """(variant name, its lines) per pool mod a real item can roll (POOL_EXCLUDED out); a line PoB writes over two rows
    (the second starting with a space) is kept as its two rows, as PoB's text has them."""
    variants = variants_of(raw)
    if variants is None:
        return ()
    gone = POOL_EXCLUDED.get(name, frozenset())
    return tuple((variants.names[i - 1], variants.lines[i - 1]) for i in variants.usable
                 if variants.names[i - 1] not in gone and variants.lines[i - 1])


def _words(lines: tuple[str, ...]) -> set[str]:
    return {wording(line) for line in lines if not line.startswith(" ")}


def with_lines(bare: str, chosen: list[tuple[str, tuple[str, ...]]]) -> str:
    return bare.rstrip("\n") + "\n" + "\n".join(line for _, lines in chosen for line in lines)


def pick(gains: list[tuple[float, str, tuple[str, ...]]], count: int) -> list[tuple[str, tuple[str, ...]]]:
    """The best `count` mods that gain, best first, none sharing a line's wording with one already taken."""
    taken: list[tuple[str, tuple[str, ...]]] = []
    seen: set[str] = set()
    for gain, name, lines in sorted(gains, key=lambda g: -g[0]):
        if len(taken) >= count or gain <= 0:
            break
        words = _words(lines)
        if words & seen:
            continue
        taken.append((name, lines))
        seen |= words
    return taken


def trial(gear, slot: str, target, deadline: float):
    """A pool unique with the lines the build wants, in place of the slot's item when it beats it after its price."""
    from builder.search.gems import RETRY_MOVE
    from builder.search.state import EPSILON

    if not enabled() or target is None or clock.now() > deadline:
        return target
    plain = next((o for o in gear.options(slot) if o.unique and is_pool_unique(o.name) and not o.version), None)
    if plain is None:
        return target
    tried = gear.__dict__.setdefault("_pool_tried", {})
    key = (slot, plain.name)
    if key in tried and abs(gear.build.score - tried[key]) <= RETRY_MOVE:
        return target
    tried[key] = gear.build.score
    original = next((u["raw"] for u in gear.ctx.data.uniques if u["name"] == plain.name), None)
    mods = pool(plain.name, original) if original else ()
    if not mods:
        return target
    bare = plain.raw
    scored = [s for s, _ in gear.deltas(slot, [target.raw, bare] + [with_lines(bare, [m]) for m in mods])]
    base, empty = scored[0], scored[1]
    chosen = pick([(s - empty, name, lines) for s, (name, lines) in zip(scored[2:], mods)], LINES_PER_ITEM[plain.name])
    if not chosen or clock.now() > deadline:
        return target
    left = gear.left_for(slot)
    if (plain.price or 0.0) > left + 1e-9:
        return target
    option = dataclasses.replace(
        plain, raw=with_lines(bare, chosen), version=f"{LABEL}: " + " / ".join(name for name, _ in chosen),
        variants=tuple(name for name, _ in chosen), price_note=PRICE_NOTE)
    (score, _), = gear.deltas(slot, [option.raw])
    if gear.adjusted(score, option) > gear.adjusted(base, target) + EPSILON:
        return option
    return target
