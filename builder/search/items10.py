"""R10 ITEMS1: 1.0 item-rule changes applied to the rare affix pools (builder/search/rares.AffixPools.mods).

Caster weapons' +Spell gem level modifiers (1.0.0 lines 1381-1386): "A number of changes have been made to reduce the
amount to which gem level modifiers outcompete all other sources of damage for spellcaster builds":
- Staff: up to +4 to all Spell Gems (was +6), up to +5 to specific Spell Gem tags (was +7);
- Wand: up to +3 to all Spell Gems (was +4), up to +4 to specific tags (was +5);
- Focus: +1 to all Spell Gems (was up to +2);
- and all of these "are now prefixes instead of suffixes".
The notes give only the new tops. Model (LOW where it goes past the text): every tier whose lowest roll is above the new
top is dropped, a range reaching above it is clamped to it, the remaining tiers keep their mod levels and spawn weights
(the 11 Dec game-file export replaces this with the real rows: CASTER_LEVEL_CAPS is the one table to drop then). The
type moves to Prefix (HIGH: the notes' words), so these lines now compete with the damage prefixes for a caster
weapon's three prefix slots.

NOT here: line 1387 (the increased-damage prefixes on Staves / Wands / Foci "changed to grant more damage ... values
have not been finalised, though they will generally be lower"): no value exists in any source (checked: the 1.0 notes;
a web search 8 Dec for the new prefix values found none; poe2db carries 0.5's rows): WAITS-1.0-DATA, the 0.5 rows kept
(labelled in the ITEMS1 report). Line 1388 (new suffixes, "not been finalised"): WAITS-1.0-DATA.
0.5 (POE2_RULES=0.5): the pools are as PoB's data has them.
"""
from __future__ import annotations

import re

from builder import rules10

# (item class weight key, "all" or "specific") -> the new highest +level (1.0.0 lines 1382-1386)
CASTER_LEVEL_CAPS = {("staff", "all"): 4, ("staff", "specific"): 5, ("wand", "all"): 3, ("wand", "specific"): 4,
                     ("focus", "all"): 1}
_GROUP = re.compile(r"^GlobalIncrease(Chaos|Cold|Fire|Lightning|Physical)?SpellSkillGemLevel(Weapon)?$")
_LEVEL = re.compile(r"^\+(?:(\d+)|\((\d+)-(\d+)\)) to Level of all (?:(?:Chaos|Cold|Fire|Lightning|Physical) )?Spell Skills$")


def _caster_class(mod: dict) -> str | None:
    weights = dict(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
    found = [k for k in ("staff", "wand", "focus") if weights.get(k, 0) > 0]
    return found[0] if len(found) == 1 else None


def _only(mod: dict, keep: str | None, drop: str | None) -> dict:
    """The row with spawn weight kept only for `keep` (every other positive key 0), or with `drop`'s weight 0."""
    keys = list(mod.get("weightKey") or [])
    vals = [(v if (k == keep if keep else k != drop) else 0) for k, v in zip(keys, mod.get("weightVal") or [])]
    return {**mod, "weightVal": vals}


def caster_level_10(mod: dict) -> list[dict]:
    """A caster weapon's +Spell level mod as 1.0 has it: [the 1.0 copy for the caster class (capped, a Prefix), plus the
    row as it was for any other class that shares it (PoB's GlobalSpellGemsLevel1 is a focus AND an amulet row: the
    notes change the focus only)]; a 1.0 tier with no such roll: [] (or only the other classes' copy). Any other mod:
    [mod] (the same dict)."""
    found = _GROUP.match(mod.get("group") or "")
    kind = _caster_class(mod) if found else None
    cap = CASTER_LEVEL_CAPS.get((kind, "specific" if found and found.group(1) else "all")) if kind else None
    lines = [mod[k] for k in sorted((k for k in mod if k.isdigit()), key=int)]
    if cap is None or len(lines) != 1 or not (level := _LEVEL.match(lines[0])):
        return [mod]
    weights = dict(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
    others = [_only(mod, None, kind)] if any(v > 0 for k, v in weights.items() if k != kind) else []
    low = int(level.group(1) or level.group(2))
    high = int(level.group(1) or level.group(3))
    if low > cap:
        return others
    high = min(high, cap)
    number = f"{low}" if low == high else f"({low}-{high})"
    key = next(k for k in mod if k.isdigit())
    caster = {**_only(mod, kind, None), key: re.sub(r"^\+(?:\d+|\(\d+-\d+\))", "+" + number, lines[0]), "type": "Prefix"}
    if others:
        caster["id"] = mod["id"] + ":" + kind  # (two rows of one id would read as one)
    return [caster] + others


def mods_10(mods: list[dict]) -> list[dict]:
    """The affix rows under the 1.0 rules (rules10.on()); 0.5: as they are."""
    if not rules10.on():
        return mods
    return [row for mod in mods for row in caster_level_10(mod)]


# The Shield split (1.0.0 line 1431): "Shields have been split into three different item classes: Tower Shields, Crest
# Shields, and Targes. All three, as well as Bucklers, are still considered Shields. Existing items have been updated to
# their new respective item class." The tool's ~26 checks of an item's type against "Shield" (off-hand rules, rune
# categories, Alloy classes, Desecrated armour types, Emergent Vigour, skeleton off-hands, trade categories) stay right
# whatever PoB's 1.0 data calls the classes: GameData.bases gives every shield class the type "Shield" and keeps the
# class in "shieldClass" (shield_base_10). Singular and plural spellings both (the game's ItemClasses use the plural
# "Tower Shields"; PoB's bases a singular type). Targes "grant Parry instead of Raise Shield" (line 1432): the base's own
# implicit text carries it (data), nothing to change here.
SHIELD_CLASSES = frozenset({"Shield", "Shields", "Tower Shield", "Tower Shields", "Crest Shield", "Crest Shields", "Targe",
                            "Targes", "Buckler", "Bucklers"})


def is_shield(item_type: str | None) -> bool:
    """Whether an item type / class is a Shield (1.0's Tower / Crest Shields, Targes and Bucklers included)."""
    return (item_type or "") in SHIELD_CLASSES


def shield_base_10(base: dict) -> dict:
    """A base whose type is one of the shield classes, as the tool's checks read it (type "Shield", the class in
    "shieldClass"); any other base the same dict. Done under both rules: a 0.5 base is already "Shield"."""
    kind = base.get("type")
    if kind == "Shield" or not is_shield(kind):
        return base
    return {**base, "type": "Shield", "shieldClass": kind}
