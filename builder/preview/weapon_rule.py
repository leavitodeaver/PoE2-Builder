"""A preview skill's weapon rule beyond PoB's weaponTypes (R10 NEWD1; the manager, 8 Dec 19:43: Cyclone's requirement is
this lane's). PoB's weaponTypes accept a skill when the main hand's type is listed and the off hand's is listed or not a
weapon (CalcActiveSkill.lua 519-569, getWeaponFlags 319-335), so "Dual Swords or a Two Hand Sword" (poe2db's Cyclone,
8 Dec 2026) can't be said there: a single One Hand Sword with a shield or an empty off hand passes. A row's
model.weapon_rule lists the weapon sets the game accepts (each a list of weapon types, every one held); a build holding
none of them can't use the skill, so its main-skill DPS is 0 (a DPS MORE of -100) and the search won't offer it.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from typing import Any, Iterable


def allowed(rule: Iterable[Iterable[str]], held: Iterable[str]) -> bool:
    """Whether the held weapon types (Weapon 1, Weapon 2) meet one of the rule's sets."""
    have = Counter(held)
    return any(not (Counter(need) - have) for need in rule)


@lru_cache(maxsize=None)
def rule_of(name: str) -> tuple[tuple[str, ...], ...]:
    """The weapon sets a skill's row lists; () without a rule. (SEARCHB49, AUDIT110 A67-570: for the search's list of setups)"""
    from builder.preview import gem_rows

    row = next((r for r in gem_rows() if r["name"] == name), None)
    return tuple(tuple(s) for s in ((row or {}).get("model") or {}).get("weapon_rule") or ())


def said(rule: Iterable[Iterable[str]]) -> str:
    return " or ".join(" + ".join(s) for s in rule)


def held_types(build: Any) -> list[str]:
    equipped = getattr(build, "equipped", None) or {}
    return [o.type for slot in ("Weapon 1", "Weapon 2") if (o := equipped.get(slot)) is not None and getattr(o, "type", "")]


def weapon_rule_model(build: Any, main: Any) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the main skill refused when the build's weapons meet none of its row's weapon_rule sets."""
    from builder.search import models

    rule = rule_of(getattr(main, "name", None) or "")
    if not rule:
        return [], []
    held = held_types(build)
    if allowed(rule, held):
        return [], []
    needs = said(rule)
    return ([models.raw_mod("DPS", "MORE", -100, main.name)],
            [{"label": f"{main.name} can't be used with these weapons", "value": "x0", "confidence": "MEDIUM",
              "basis": f"poe2db requires {needs}; this build holds {', '.join(held) or 'no weapon'}",
              "play": f"Hold {needs} for {main.name}"}])
