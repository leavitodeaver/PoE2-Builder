"""(R10 UNIQ10) Pragmatism's 1.0 "Grants Wildwood Empowerment Bonuses based on your Charms": each charm in the build's
charm slots gives a bonus all the time; Pragmatism's "Charms cannot be Used" stops the charms' own use.

Evidence (1.0 game files, build 27312575):
- Mods 18088-18090 (UniqueWildwoodEmpowerment1 and its two partners): "Charms cannot be Used", "+(1-3) Charm Slots",
  "Grants Wildwood Empowerment Bonuses based on your Charms" (items10.UNIQUE_TEXT_10["Pragmatism"]).
- KeywordPopups 'WildwoodEmpowerment': "grants you Bonuses based on each of your Charms. Bonuses are different if the
  Charm is Unique ... You cannot benefit from multiple of the same Wildwood Empowerment Bonus."
- The bonuses: BuffDefinitions 'wildwood_empowerment_<charm>' (25 rows) with their BuffTemplates values, rendered with
  the 1.0 stat descriptions (scratch/uniq10/research/wildwood.py; the manager's table
  scratch/manager/research/wildwood-empowerment-1-0.md, one correction: The Black Cat's value is -1, which renders
  "... is Unlucky", not "Lucky"). The table that maps a charm to its bonus (CharmEmpowerments) has no schema yet: the
  keys below follow the buff names (a charm base, or a unique charm's name; every one is a 1.0 charm, checked against
  GameData: 13 bases, 12 uniques, "The Fall of the Axe" with its "The").

How the tool counts them (engine/bridge.lua BRIDGE_R10.wildwoodFound / applyWildwood / sourceLines):
- the slots: Charm 1..N, N = the build's BASE charm slots (belt + Pragmatism's own) up to the cap; a unique charm
  gives its name's bonus, any other its base's; a bonus twice counts once (the first slot's);
- a line PoB reads whole goes into every calculation (so the gear search's charm trials see it);
- every line is listed among the build's own lines ("wildwood:<charm>"), so the text models read it too (the timed
  Power / Frenzy Charges: conditions' charge rates);
- the rest PoB does not apply (notes() names each one; whether some other text model reads one is UNVERIFIED):
  ES recharge on kill, Ignited Ground, the two Unlucky lines, Rage, Chaos recoup, the Slow line, and Onslaught on Kill (PoB reads it as "killed recently", a condition
  the tool never sets).

UNVERIFIED (no game text says): whether "increased Charm Effect" (or charm magnitude) scales a Wildwood bonus: not
applied. A build with Pragmatism and charm-effect modifiers may be under-counted there.
"""
from __future__ import annotations

import json

# The line on Pragmatism (items10.UNIQUE_TEXT_10); matched whole, case-insensitive, on any equipped non-charm item
WILDWOOD_LINE = "Grants Wildwood Empowerment Bonuses based on your Charms"

# charm (base, or a unique charm's name) -> its bonus lines (the game's text, 1.0.0)
BONUSES: dict[str, tuple[str, ...]] = {
    # unique charms
    "Nascent Hope": ("10% chance for Energy Shield Recharge to start when you Kill an Enemy",),
    "Sanguis Heroum": ("You have Consecrated Ground around you while stationary",),
    "Arakaali's Gift": ("35% less Damage over Time taken while Poisoned",),
    "Beira's Anguish": ("Drop Ignited Ground while moving, which lasts 8 seconds and Ignites as though dealing Fire "
                        "Damage equal to 20% of your maximum Life",),
    "The Black Cat": ("Lightning Damage of Enemies Hitting you is Unlucky",),
    "For Utopia": ("30% chance to Defend with 200% of Armour",),
    "The Fall of the Axe": ("20% chance to gain Onslaught for 4 seconds on Kill",),
    "Ngamahu's Chosen": ("20% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage",),
    "Breath of the Mountains": ("Gain a Power Charge every 10 seconds",),
    "Valako's Roar": ("Gain a Frenzy Charge every 10 seconds",),
    "Forsaken Bangle": ("10% of Chaos damage you prevent when Hit Recouped as Life and Mana",),
    "Rite of Passage": ("You are Possessed by random Azmeri Spirits, changing every 20 seconds",),
    # charm bases
    "Silver Charm": ("75% reduced Slowing Potency of Debuffs on You",),
    "Thawing Charm": ("75% reduced Freeze Duration on you",),
    "Ruby Charm": ("+20% to Fire Resistance", "5% less Fire Damage taken"),
    "Antidote Charm": ("75% reduced Poison Duration on you",),
    "Stone Charm": ("+1000 to Stun Threshold",),
    "Topaz Charm": ("+20% to Lightning Resistance", "5% less Lightning Damage taken"),
    "Cleansing Charm": ("75% reduced effect of Curses on you",),
    "Staunching Charm": ("75% reduced Duration of Bleeding on You",),
    "Grounding Charm": ("75% reduced Shock duration on you",),
    "Golden Charm": ("Damage of Rare and Unique enemies Hitting you is Unlucky",),
    "Dousing Charm": ("75% reduced Ignite Duration on you",),
    "Amethyst Charm": ("+20% to Chaos Resistance", "5% less Chaos Damage taken"),
    "Sapphire Charm": ("+20% to Cold Resistance", "5% less Cold Damage taken"),
}

# Lines a text model reads (sourceLines): counted though PoB doesn't apply them
TEXT_READ = {"Gain a Power Charge every 10 seconds": "the timed Power Charges (conditions' charge rates)",
             "Gain a Frenzy Charge every 10 seconds": "the timed Frenzy Charges (conditions' charge rates)",
             "You are Possessed by random Azmeri Spirits, changing every 20 seconds": "missing6.possessed"}


def lua_call(on: bool) -> str:
    """The bridge call that sets the table: the 1.0 bonuses under the 1.0 rules, none under 0.5."""
    if not on:
        return 'BRIDGE_R10.setWildwood("", { })'
    rows = ", ".join(f"[{json.dumps(key)}] = {{{', '.join(json.dumps(line) for line in lines)}}}"
                     for key, lines in BONUSES.items())
    return f"BRIDGE_R10.setWildwood({json.dumps(WILDWOOD_LINE)}, {{{rows}}})"


def state(build) -> dict:
    """The bridge's read of the committed build: {active, slots, bonuses: [{slot, key, lines, applied}]}."""
    from builder import rules10

    if not rules10.on():
        return {"active": False, "slots": 0, "bonuses": []}
    data = build.call("wildwoodSlots") or {}
    data["bonuses"] = list(data.get("bonuses") or [])  # (an empty Lua table comes back as {})
    return data


def charm_slots(build, charm_limit: int) -> int:
    """The charm slots the gear search fills: the usable ones (charm_limit), or with Wildwood Empowerment the build's
    charm slots (Pragmatism's "Charms cannot be Used" makes charm_limit 0; its charms still give their bonuses)."""
    held = max(charm_limit, 0)
    try:
        ww = state(build)
    except Exception:  # (a replay stand-in or an old bridge without the read: the usable slots)
        return held
    return max(held, int(ww.get("slots") or 0)) if ww.get("active") else held


def notes(build, texts=None) -> list[dict]:
    """The report's rows: each bonus the build's charms give and how the tool counts it. With the build's lines
    (`texts`), the bridge is asked only when one of them is the Wildwood line (most builds: no call)."""
    if texts is not None and not any(str(t).strip().lower() == WILDWOOD_LINE.lower() for t in texts):
        return []
    ww = state(build)
    if not ww.get("active"):
        return []
    rows = []
    for bonus in ww["bonuses"]:
        applied = list(bonus.get("applied") or [])
        parts = []
        for i, line in enumerate(bonus.get("lines") or []):
            if i < len(applied) and applied[i]:
                how = "counted (PoB)"
            elif line in TEXT_READ:
                how = f"counted ({TEXT_READ[line]})"
            else:
                how = "PoB does not apply it; a text model may read it (UNVERIFIED: likely UNDERCOUNT)"
            parts.append(f"{line}: {how}")
        rows.append({"label": f"Wildwood Empowerment (Charm {bonus.get('slot')}: {bonus.get('key')})",
                     "value": "; ".join(parts)})
    if not rows:
        rows.append({"label": "Wildwood Empowerment",
                     "value": f"active, {ww.get('slots', 0)} charm slots, no charm in them gives a bonus"})
    rows.append({"label": "Wildwood Empowerment: what is not modelled",
                 "value": "a bonus twice counts once (the game's rule); whether Charm Effect scales a bonus is "
                          "UNVERIFIED (not applied); the gear search's charm trials see only the PoB-counted lines "
                          "(the timed charges count once the build is settled)"})
    return rows
