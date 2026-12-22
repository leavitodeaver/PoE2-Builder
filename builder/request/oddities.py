"""(UI10; FRESH_AUDIT A14) Remarks on a pasted item whose text can't be what the game wrote: a typing slip ("+99999 to
maximum Life"), a line pasted many times, an Item Class that isn't the base's. The item is still used exactly as pasted
(THE USER's own item is never changed or refused for this); the remark goes on its card and into Check request, so a wild
build doesn't come from a slip nobody saw.

Rare and magic items only for the numbers and the affix count: a unique's lines aren't in the affix pools read here.
The pools are the search's own (slot_picks.pool_rows: PoB's rows with the 1.0 ranges), plus the Desecrated ones and the rows
no base rolls by itself (essences, influence, ...). A line no pool row has says nothing: PoB reports the ones it can't read.
"""

from __future__ import annotations

import math
import re

# How many times one affix's best roll a number must pass to get a remark: a line can add up two affixes, and catalysts,
# quality, or a sanctified or corrupted item can lift a roll past its range. LOW: a round margin, a remark only
FAR = 2.0
AFFIXES = {"RARE": 6, "MAGIC": 2}
# Item classes whose affixes are a pool of their own, with other ranges (AUDIT107 A67-523: a Ruby's 12% increased Global
# Physical Damage was read against the gear affixes)
OWN_POOLS = ("Flask", "Charm", "Jewel")
# The game's "Item Class:" words whose singular isn't PoB's class name (the others drop their plural s)
CLASS_WORDS = {"staves": "Staff", "quarterstaves": "Staff", "warstaves": "Staff", "foci": "Focus", "bucklers": "Shield",
               "life flasks": "Flask", "mana flasks": "Flask", "utility flasks": "Charm"}
ALLOWED = re.compile(r"^([+-]\d+) (?:Prefix|Suffix) Modifiers? allowed$")
HEADER = re.compile(r"^\{[^}]*\b(?:Prefix|Suffix) Modifier\b[^}]*\}$")


def class_of(text: str, classes) -> str | None:
    """The item class the game's words mean ("Two Hand Maces" -> "Two Hand Mace"), None when it names none we know."""
    low = (text or "").strip().lower()
    if low in CLASS_WORDS:
        return CLASS_WORDS[low]
    known = {c.lower(): c for c in classes}
    return known.get(low) or known.get(low.removesuffix("s"))


def affix_table(data, pool: str) -> dict[str, dict]:
    """{line template: {"top": the most its first number reaches in one affix, "lines": the most lines one affix with it has,
    "same": how many of them are this template}} over every affix of a pool (OWN_POOLS, or "Item"), whatever base rolls it:
    a real helmet (tests/test_itemtext.py's Aegis Crown) carries a line that only body armours roll by themselves."""
    from builder.request import slot_picks
    from builder.search.rares import mod_lines

    cache = data.__dict__.setdefault("_ui10_affix_tables", {})
    key = (slot_picks._rows_key(), pool)
    if key in cache:
        return cache[key]
    table: dict[str, dict] = {}
    for mod in list(slot_picks.pool_rows(data, pool)) + (list(data.mods.get("Desecrated", [])) if pool in ("Item", "Jewel") else []):
        if mod.get("type") not in ("Prefix", "Suffix"):
            continue
        lines = mod_lines(mod)
        shapes = [slot_picks.template(line) for line in lines]
        for line, shape in zip(lines, shapes):
            entry = table.setdefault(shape, {"top": 0.0, "lines": 1, "same": 1})
            entry["lines"] = max(entry["lines"], len(lines))
            entry["same"] = max(entry["same"], shapes.count(shape))
            entry["top"] = max(entry["top"], slot_picks.first_number(line, high=True) or 0.0)
    cache[key] = table
    return table


def fewest_affixes(shapes: list[str], table: dict[str, dict]) -> int:
    """The fewest affixes that could give these lines: every copy of one line needs its own affix, and an affix gives at
    most as many lines as the biggest one that has the line. Lines no affix has count nothing."""
    known = [s for s in shapes if s in table]
    if not known:
        return 0
    repeated = max(math.ceil(known.count(s) / table[s]["same"]) for s in set(known))
    return max(repeated, math.ceil(sum(1.0 / table[s]["lines"] for s in known) - 1e-9))


def remarks(parsed, base: dict, data) -> list[str]:
    """What looks wrong in a read item (itemtext.ItemText), each a plain sentence; [] when nothing does."""
    from builder.request import slot_picks

    out = []
    kind = base["type"]
    said = class_of(parsed.item_class, {b["type"] for b in data.bases}) if parsed.item_class else None
    if said and said != kind:
        out.append(f"The text says 'Item Class: {parsed.item_class}', but {base['name']} is a {kind}, so it's used as a "
                   f"{kind}. Check that the text is one item's.")
    limit = AFFIXES.get(parsed.rarity)
    if limit is None:
        return out
    table = affix_table(data, kind if kind in OWN_POOLS else "Item")
    lines = [m.text for m in parsed.mods if m.kind == "explicit"]
    far = []
    for line in dict.fromkeys(lines):
        top = (table.get(slot_picks.template(line)) or {}).get("top")
        value = slot_picks.first_number(line)
        if top and value is not None and value > top * FAR:
            far.append(f"'{line}' (the best single affix this tool knows gives about {top:,.0f})")
    if far:
        out.append(f"Check the number{'s' if len(far) > 1 else ''} in {'; '.join(far)}. The build uses the item as pasted.")
    texts = [line.strip() for line in parsed.raw.splitlines()]
    allowed = [int(m.group(1)) for line in [*texts, *([] if any(map(ALLOWED.match, texts)) else
                                                     (base.get("implicit") or "").splitlines())]
               if (m := ALLOWED.match(line.strip()))]
    limit = max(limit, limit + sum(allowed))
    count = max(sum(1 for line in texts if HEADER.match(line)), fewest_affixes([slot_picks.template(t) for t in lines], table))
    if count > limit:
        out.append(f"The text needs at least {count} affixes, and a {parsed.rarity.lower()} item normally holds {limit}. Check "
                   "for lines pasted twice. The build uses the item as pasted.")
    return out
