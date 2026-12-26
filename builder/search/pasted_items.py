"""(SEEDFIX1, 16 Dec 2026; THE USER's side session, an UNDERCOUNT) The ledger's item corrections on a PASTED PoB code.

The search's own items get the ledger's corrections where it builds them (Context.corrected_raw for uniques,
ledger.items.corrected_item for rares / magic / normal items), but a pasted code's items were loaded as PoB reads them:
none of the `pob_gap` stand-ins or `pob_wrong` fixes reached them. A private Acolyte of Chayula code read Tear Through
Reality at a sixth, as pasted, of what it reads with Benevolence's stand-ins (Chaos Incarnate's conversions, Chaos-can-Ignite
/ Ignite-as-Chaos, "Attacks with this Weapon have 240% increased Magnitude of Ignite").

`correct_loaded(call)` re-equips every equipped item (gear, flasks, charms, tree-socketed jewels: bridge.equipped's
slots) through the same corrections, right after a loadXml, before anything reads the build. A pasted item's lines are
rolled ("240%") where the data's unique text has ranges ("(200-300)%"), so a unique's line meets its gap row by template
(context.unique_ledger_lines, rolled=True). A tool result pasted back already holds its stand-ins: a unique's are
skipped by template (the text carries them), a rare's carry PoB's `{custom}` tag, which corrected_item strips and
rebuilds (idempotent), so no line counts twice (test_seedfix1).

Not changed: a unique's quality (Context._with_quality gives the search's OWN uniques Quality 20; a pasted item keeps
the quality its owner gave it) and Loreweave's offered text (the search's priced copy, not the user's item).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Callable

from builder.ledger.items import ADDED  # (the ledger's stand-ins' tag; PoB's own for a user's line too)

# ON by default; POE2_PASTED_ITEM_CORRECTIONS=0 loads a pasted code's items as PoB reads them (the old behaviour)
import os

ON = os.environ.get("POE2_PASTED_ITEM_CORRECTIONS", "1") != "0"

_RARITY = re.compile(r"^Rarity: (\w+)\s*$")
NOT_UNIQUE = {"RARE": "Rarity: Rare", "MAGIC": "Rarity: Magic", "NORMAL": "Rarity: Normal"}


@lru_cache(maxsize=1)
def _default_unique_gaps() -> dict[str, set[str]]:
    from builder.data import GameData
    from builder.search.context import unique_gaps_of

    data = GameData()
    return unique_gaps_of(data.gaps)


def corrected_pasted(raw: str, unique_gaps: dict[str, set[str]] | None = None) -> str:
    """One pasted item's text with the ledger's corrections (the module note); the text unchanged when none apply."""
    from builder.ledger.items import corrected_item
    from builder.search.context import unique_ledger_lines

    lines = raw.split("\n")
    head = next((i for i, l in enumerate(lines) if l.strip()), None)
    m = _RARITY.match(lines[head].strip()) if head is not None else None
    if not m:
        return raw
    rarity = m.group(1).upper()
    if rarity in ("UNIQUE", "RELIC"):
        name = lines[head + 1].strip() if head + 1 < len(lines) else ""
        gaps = _default_unique_gaps() if unique_gaps is None else unique_gaps
        kept, added = unique_ledger_lines(name, raw, gaps.get(name, set()), rolled=True)
        return "\n".join(kept + added) if added or kept != lines else raw
    if rarity in NOT_UNIQUE:
        # (corrected_item reads a rare by its "Rarity: Rare" line; PoB writes "Rarity: RARE" and reads either case)
        plain = lines[:head] + [NOT_UNIQUE[rarity]] + lines[head + 1:]
        # (AUDIT97 HOLD A67-315) corrected_item drops EVERY "{custom}" line (its own stand-ins' tag), but PoB also writes
        # "{custom}" for the USER's lines: "Add modifier" -> Custom (ItemsTab.lua 3592-3593) and a pasted game item's mod
        # PoB can't match to an affix (Item.lua 750-752), outermost (Item.lua 1953-1954). So the ledger's own stand-ins
        # are found first (corrected_item on the item with its {custom} lines blanked, positions kept), and every other
        # {custom} line is shielded from the strip and kept where it was
        custom = [i for i, l in enumerate(plain) if l.startswith(ADDED)]
        if custom:
            blanked = ["" if i in custom else l for i, l in enumerate(plain)]
            ledger = {_bare(l) for l in corrected_item("\n".join(blanked)).split("\n") if l.startswith(ADDED)}
            plain = [KEEP + l[len(ADDED):] if i in custom and _bare(l) not in ledger else l for i, l in enumerate(plain)]
        text = "\n".join(plain)
        fixed = corrected_item(text)
        if fixed == text:
            return raw
        return "\n".join(ADDED + l[len(KEEP):] if l.startswith(KEEP) else l for l in fixed.split("\n"))
    return raw


KEEP = "{seedfix1keep}"  # a user {custom} line while corrected_item runs (a tag, so its `have` check reads the bare line)


def _bare(line: str) -> str:
    return re.sub(r"^(?:\{[^}]*\})*", "", line).strip()


def correct_loaded(call: Callable[..., Any], unique_gaps: dict[str, set[str]] | None = None) -> list[str]:
    """Every equipped item of the build just loaded through `call` (an engine's / Build's call(method, **args)) re-equipped
    with its corrected text. Returns notes (one per item changed)."""
    if not ON:
        return []
    raws = call("equipped")["slots"]
    changed = []
    for slot in sorted(raws):
        raw = raws[slot]
        if not isinstance(raw, str):
            continue
        fixed = corrected_pasted(raw, unique_gaps)
        if fixed != raw:
            changed.append((slot, fixed, raw))
    names = []
    for i, (slot, fixed, raw) in enumerate(changed):
        call("equip", slot=slot, raw=fixed, fields=[], **({} if i == len(changed) - 1 else {"recalc": False}))
        names.append(next((l for l in raw.split("\n")[1:] if l.strip()), slot).strip())
    if not names:
        return []
    return [f"read {', '.join(names)} with the tool's corrections for lines PoB can't calculate, as the search's own "
            "items are"]
