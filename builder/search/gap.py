"""(U306) A finished build a little short of what the request asks for: one line of one rare is traded for the missing stat.

POE2T39439, a 600 s search: the strongest of the three builds it finished (16,300 DPS) had 74% chaos resistance for the 75%
asked, and was dropped for one of 10,449 with 126 of its 150 divines unspent. Of 49 recorded searches whose finished builds are
kept, two had such a near miss (the other was delivered short of Fire resistance). A gear round rebuilds whole items, for which
a finish that is out of time has no room.

So, near the end of the finish, a build short by at most gear.CLOSE_GAP_MAX (and of nothing the game itself demands) tries, on
each rare the search made: the missing stat's line in place of each line of the same kind, in an open place, or one of its better
tiers in place of a worse one, each at every tier the money allows. All are read as what-ifs, the best few put on and settled;
one stays where the build scores higher and is short of less. Where no such trade does it, a whole rare is rebuilt around the
missing stat (Gear.close_gap). THE USER, 9 Dec 2026: "drop one mod in favor of another from another item ... there's almost
always a way to hit your requirements by shifting mods around". POE2_SEARCH_FINISH_GAP=0: no such step."""

from __future__ import annotations

import dataclasses
import os
import re
from typing import Any

from builder import clock

ON = os.environ.get("POE2_SEARCH_FINISH_GAP", "1") != "0"
ROUNDS = 3  # (LOW, a search-effort setting: trades one after another, for a build short of more than one thing)
TRIALS = 3  # (LOW, a search-effort setting: what-ifs put on for real, a round)
SECONDS = 40.0  # (LOW, a time budget: about 300 what-ifs a round and up to three settles)
LEAST = 15.0  # (LOW, a time budget: what the step gets of a finish that has none left; it runs only for a build that is short)


def wanted(gear: Any) -> list | None:
    """The rules of the lines that would help (gear.gap_rules); None: nothing short, far short, or not a gear line's to mend."""
    from builder.search import gear as gear_module

    build = gear.build
    if not getattr(build, "stats", None):
        return None
    if not 0.0 < gear_module.shortfall_of(build) <= gear_module.CLOSE_GAP_MAX:
        return None
    return gear_module.gap_rules(build.objective.deficits(build.stats))


def known(pools: Any, base: str, lines: tuple) -> list:
    """An item's modifier lines as the pool's modifiers, in order; a line no modifier of its base has stays as its text."""
    found: dict[tuple, Any] = {}
    for affix in pools.pool(base):
        for tier in pools.tiers_of(base, affix) or [affix]:
            found.setdefault(tuple(tier.lines), tier)
    longest = max((len(k) for k in found), default=1)
    out, at = [], 0
    while at < len(lines):
        for n in range(min(longest, len(lines) - at), 0, -1):
            if (affix := found.get(tuple(lines[at:at + n]))) is not None:
                out.append(affix)
                at += n
                break
        else:
            out.append(lines[at])
            at += 1
    return out


def with_lines(raw: str, old: tuple, new: tuple) -> str | None:
    """The item's text with the lines `old` replaced by `new` (added at the end where `old` is empty); None: one isn't there. The
    last line that reads so is taken: a modifier's stands below the item's own."""
    lines = raw.splitlines()
    at = len(lines)
    for line in old:
        own = [i for i, text in enumerate(lines) if re.sub(r"^(?:\{[^}]*\})+", "", text).strip() == line]
        if not own:
            return None
        at = own[-1]
        del lines[at]
    return "\n".join([*lines[:at], *new, *lines[at:]])


def trades(gear: Any, slot: str, rules: list) -> list:
    """The item in `slot` with one line traded for one that a rule asks for, each at every tier the money allows. None of an item
    the player owns or picked lines for, of one with a random craft's outcome in it (its number counts the outcomes), or of one
    worn for its Bloodforged suffix."""
    from builder.search.gear import affix_limits
    from builder.search.rares import held_keys, rare_price

    build = gear.build
    option = build.equipped.get(slot)
    if (option is None or not option.rare or option.unique or not option.affixes or option.alloy or option.confidence == "owned"
            or slot in build.locked_slots or not gear.gear_slot(slot) or slot in gear.pick_groups or gear.held_row(slot) is not None
            or gear.restriction(slot) is not None):
        return []
    base = gear.ctx.bases_by_name.get(option.base)
    if base is None:
        return []
    pools, limits = gear.pools, affix_limits(base)
    held = known(pools, option.base, option.affixes)
    mods = [a for a in held if not isinstance(a, str)]
    if any(rule(_Line(a)) for a in held if isinstance(a, str) for rule in rules):
        return []  # (the stat is there from a craft: whether a second line of it may stand beside it isn't known here)
    left, own = gear.left_for(slot), rare_price(slot, mods) if mods else 0.0
    out = []
    for top in pools.pool(option.base):
        for tier in pools.tiers_of(option.base, top) or [top]:
            if not any(rule(tier) for rule in rules):
                continue
            for gone in [*mods, None]:
                rest = [a for a in mods if a is not gone]
                if gone is None and len(mods) < len(held) or sum(a.type == tier.type for a in rest) >= limits.get(tier.type, 0):
                    continue  # (an unread line may be of either kind: no place is known to be open)
                if len(mods) < len(held) and gone.type != tier.type or tier == gone or tier.group in held_keys(rest):
                    continue
                offered = pools.choices(top, rest)
                if not offered or tier.top and tier not in offered:
                    continue  # (a tag forbids it, or the item holds as many best tiers as people sell)
                price = option.price
                if price is not None:
                    price = max(0.0, price - own + rare_price(slot, [*rest, tier]))
                    if price > left + 1e-9:
                        continue
                raw = with_lines(option.raw, gone.lines if gone is not None else (), tier.lines)
                if raw is None:
                    continue
                lines = [line for a in held if a is not gone for line in ((a,) if isinstance(a, str) else a.lines)] + [*tier.lines]
                lost = set(gone.lines) if gone is not None else set()
                out.append(dataclasses.replace(option, raw=raw, price=price, affixes=tuple(lines),
                                               utility=tuple(line for line in option.utility if line not in lost)))
    return out


@dataclasses.dataclass(frozen=True)
class _Line:
    """One line as gap_rules' rules read a modifier."""

    text: str

    @property
    def lines(self) -> tuple[str, ...]:
        return (self.text,)


def trade(gear: Any, deadline: float) -> list[dict]:
    """The trades kept, one row each ({"slot", "in", "out"}); the module's note."""
    from builder.search import gear as gear_module
    from builder.search.state import EPSILON

    build, rows = gear.build, []
    for _ in range(ROUNDS):
        rules = wanted(gear)
        if rules is None or clock.now() > deadline:
            break
        start, short, found = build.score, gear_module.shortfall_of(build), []
        for slot in gear.slots:
            if clock.now() > deadline:
                break
            options = [o for o in trades(gear, slot, rules) if gear.allowed(slot, o)]
            if not options:
                continue
            for (score, stats), option in zip(gear.deltas(slot, [o.raw for o in options]), options):
                left = gear_module.deficit_shortfall(build.objective.deficits(stats))
                if left < short - 1e-9 and score > start + EPSILON:
                    found.append((score, slot, option))
        kept = None
        for score, slot, option in sorted(found, key=lambda x: (-x[0], x[2].price or 0.0))[:TRIALS]:
            if clock.now() > deadline:
                break
            before, snap = build.equipped.get(slot), build.snapshot()
            gear.put(slot, option)
            gear.settle()
            if build.score > start + EPSILON and gear_module.shortfall_of(build) < short - 1e-9:
                kept = {"slot": slot, "in": [x for x in option.affixes if x not in before.affixes],
                        "out": [x for x in before.affixes if x not in option.affixes]}
                break
            build.restore(snap)
        if kept is None:
            break
        rows.append(kept)
    return rows


def close(gear: Any, deadline: float) -> list[dict]:
    """trade, then a whole rare rebuilt around the missing stat where the build is still short and there is time."""
    rows = trade(gear, deadline)
    if wanted(gear) is not None and clock.now() < deadline:
        start, worn = gear.build.score, dict(gear.build.equipped)
        snap = gear.build.snapshot()
        if gear.close_gap(deadline, asked=True):
            if gear.build.score > start:
                rows += [{"slot": s, "in": ["a rare rebuilt around the missing stat"], "out": []}
                         for s, o in gear.build.equipped.items() if o != worn.get(s)]
            else:
                gear.build.restore(snap)
    return rows


def told(rows: list[dict], short: list[str], still: list[str]) -> str:
    """The step's row in the finish's own record."""
    head = "short of " + ", ".join(short)
    what = "; ".join(f"{r['slot']}: {' / '.join(r['in'])}" + (f" for {' / '.join(r['out'])}" if r["out"] else "") for r in rows)
    return f"{head}: {what or 'no trade of one line met it'}" + (f" (still short of {', '.join(still)})" if still and rows else "")
