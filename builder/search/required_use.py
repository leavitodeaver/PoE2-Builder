"""(SEARCHB48 row 1; AUDIT109 A67-558 and A67-559) Is a skill the request REQUIRES used in the boss fight, by whatever way
that skill is used?

SEARCHB47's rule (trial_pick) read one record, the player-time ledger, which lists PRESSES. So it passed over skills whose
damage isn't typed Attack / Damage (Siege Ballista, Contagion, Tornado: 22 of the 1.0 gem table's pressed skills), and it
called a skill something else uses "never used" (Essence Drain in THE USER's belt's Cast on Charm Use).

A skill is used when one of these says so, each read from the record the engine's models already keep:
- pressed or channelled: the ledger's shares (by the skill's name or its group), the presses its own model makes
  (press_charge.rates, which holds build.item_presses' too), the kept-up side skills (objective.upkeep_rates);
- triggered: a meta gem in its group, an item line or its own type triggers it, more than 0 times a second
  (build.trigger_rates: "0.0 is a MEASURED 0, not 'no rate'"); no rate read for it: not judged, never called unused;
- a totem's: assumptions.pressed_group leaves totems out of the ledger (they act on their own), so a totem group in Full
  DPS counts; a skill inside a totem or another pressed meta (Mortar Cannon, Hollow Form) goes by that carrier;
- a minion's or another lasting effect's: a Persistent skill is on while its group is.

`must`: the required skills that FAIL the result when unused: they deal damage themselves, through a totem or through
minions they create, and aren't there for something else:
- an Offering's minion is its bone spike (the skills' own text: "The bone spike is itself a Minion"): a buff;
- curses, marks, buffs, and the gems that capture a monster (Tame Beast, Bind Spectre: Minion without CreatesMinion) have
  no damage type: flagged, as the manager ruled on 21 Dec;
- a skill that raises a guard to Block (Raise Shield, Parry, Redirection, Kinetic Overload) may be there to defend: flagged;
- a travel skill may be there for moving (the same ruling: Leap Slam, Shield Charge, Disengage), unless its damage needs
  more than the move itself: timing, Rage, Glory, ground it leaves, or one target it stays on. The manager's 22 Dec ruling
  names Stampede, Gathering Storm, Rampage and Skewer; the types below give those four and also Perfect Draw, Molten Crash
  and Liberator's Chariot (LOW: my reading of the ruling, over all 20 travel skills of the 27491293 data).
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from builder.search import djinn_main

DAMAGES = frozenset({"Attack", "Damage", "DamageOverTime", "SummonsTotem", "CreatesMinion"})
TRAVEL = "Travel"
MORE_THAN_A_MOVE = frozenset({"PerfectTiming", "ConsumesRage", "CanGainGlory", "CreatesGroundEffect"})
FIRED = frozenset({"Triggered", "InbuiltTrigger"})
# (SEARCHB49; AUDIT110 on POE2T37307: 67 of 285 required skills read 0 boss damage alone in a bare setup) What a skill says it needs
# before it deals any, in its own game text or its skill types: with nothing feeding it the 0 is honest, and the result says what
# is missing.
NEEDS_TEXT = (
    (re.compile(r"Build (?:up )?(Glory|Combo) by ([^.]+)", re.I), "{0} (built by {1})"),
    (re.compile(r"Consume charges from your (\w+) Flask", re.I), "charges on your {0} Flask"),
    (re.compile(r"(?:Spend|spending) Runic Ward", re.I), "Runic Ward to spend"),
    (re.compile(r"Detonate a Curse on", re.I), "a Curse on the boss"),
    (re.compile(r"(?:Extract|rip the) Impales", re.I), "Impales on the boss"),
    (re.compile(r"Gain fuel by spending Mana", re.I), "fuel, from Mana your other skills spend"),
    (re.compile(r"bombards? (Ignited|Frozen|Chilled|Shocked|Electrocuted|Poisoned|Bleeding) enemies", re.I), "the boss {0}"),
    (re.compile(r"afflicted by (\w+) damage over time Debuffs", re.I), "a {0} damage over time Debuff on the boss"),
    (re.compile(r"your (\w+ Attacks?) Trigger ", re.I), "your {0} to set it off"),
    (re.compile(r"under the Culling Strike Threshold", re.I), "the boss under the Culling Strike threshold"),
)
CHARGES = ("Power", "Frenzy", "Endurance")
# (SEARCHB49, POE2T37375: 211 screened setups) Types and words of a skill whose damage its own types don't name: Black Powder Blitz,
# Ice-Tipped Arrows and Shadow Illusion ranked 1,146 / 788 / 664 there with none of DAMAGES. For an order or a trial, never a verdict.
MAY_DEAL = DAMAGES | {"Triggers", "CommandsMinions"}
MAY_DEAL_TEXT = re.compile(r"\b(?:damag|explo|trigger|deal|erupt|detonat|slam|combust|blades fall)", re.I)
# The skills that read 0 there though nothing they name is missing, or whose damage stood under another name (POE2T37307, 22 Dec
# 2026): their 0 is as likely the tool's as the build's, so it is said as "can't tell". Any other skill read above 0 alone in the
# same bare setup or names what it needs, so its 0 is the build's own and fails. (Cyclone's 0 there was its weapons': AUDIT110, POE2T37355.)
READS_NONE = frozenset({"Duplicity", "Fortifying Cry", "Galvanic Field", "Graven Stakes", "Load Graven Stakes", "Perfect Draw",
                        "Poison Trap", "Release Toxins", "Toxic Pustules", "Untether"})
# (AUDIT110 A67-572, POE2T37307) damage that stands under another name than the skill that deals it: {that name: the skill}
OWNERS = {"Verisium Comet-Spawn": "Skyfall", "Molten Effusion": "Burning Effigy", "Voltaic Beam": "Voltaic Barrier", "Moonbeam": "Moonbeams"}
UNNAMED = 0.02  # (dot_split.UNOWNED's 2%: below it a source nobody is named for changes no verdict)
SOME = 1e-6  # (a rate or a share of the fight above float noise: trial_pick.NO_TIME_MIN)


def _types(gem: dict | None) -> set[str]:
    return set((gem or {}).get("skillTypes") or ())


def _number(value: Any) -> float:
    try:
        got = float(value)
    except (TypeError, ValueError):
        return 0.0
    return got if got == got else 0.0


def may_deal_damage(gem: dict | None) -> bool:
    """(MAY_DEAL's note) Its game types or its own text speak of damage; a skill the data doesn't know counts as one that may."""
    return gem is None or bool(_types(gem) & MAY_DEAL or MAY_DEAL_TEXT.search(str(gem.get("description") or "")))


def only_moves(types: set[str]) -> bool:
    """A travel skill a player may take just to move."""
    return TRAVEL in types and not types & MORE_THAN_A_MOVE and not ("MeleeSingleTarget" in types and "Jumping" not in types)


def must(required: Iterable[str], gems: dict[str, dict], pressed: Any) -> set[str]:
    """The required skills that fail the result when nothing uses them: those that deal damage and are pressed, or that
    something triggers (a Comet in Cast on Critical: unused when its trigger never fires). A Persistent one is on while it
    is in the build, which the "Required skills" check reads."""
    found = set()
    for name in required:
        if djinn_main.command(name):  # (SEARCHB49: PoB has no gem for a djinn's Command; all the modelled ones deal damage)
            found.add(name)
            continue
        gem = gems.get(name)
        types = _types(gem)
        if not gem or gem.get("support") or not types & DAMAGES or "Offering" in types or only_moves(types):
            continue
        if "ActiveBlock" in types and "NonWeaponAttack" not in types:
            continue
        if pressed(gem) or types & FIRED:
            found.add(name)
    return found


def needs(gem: dict | None) -> list[str]:
    """What the skill's own game text and types say it needs before it deals damage, in plain words; [] when they name nothing."""
    text, types = str((gem or {}).get("description") or ""), _types(gem)
    found = [words.format(*(g.strip() for g in m.groups())) for pattern, words in NEEDS_TEXT if (m := pattern.search(text))]
    if "RequiresCharges" in types:
        kinds = [k for k in CHARGES if f"SkillConsumes{k}ChargesOnUse" in types]
        found.append(f"{' or '.join(kinds)} Charges to spend" if kinds else "Charges to spend")
    if "TargetsDestructibleCorpses" in types:
        found.append("a Corpse")
    if "Meta" in types:
        found.append("a skill socketed in it that it can use")
    if types & FIRED:
        found.append("something to trigger it")
    return list(dict.fromkeys(found))


def by_source(build: Any) -> dict | None:
    """(SEARCHB48; the manager, 22 Dec 20:18: the rule "must judge by sources, not by the headline") {required skill: the
    boss DPS it is involved in, from the build's damage sources (involvement: its own, what it triggers, what it primes)};
    None where they aren't read (a build scored on its main skill alone, or no required skill)."""
    return _sources(build)[0]


def _sources(build: Any) -> tuple[dict | None, dict[str, float]]:
    """(by_source's answer, {name: boss DPS} for the damage no skill of the build goes by the name of: PoB calls Skyfall's minion
    "Verisium Comet-Spawn", a Poison Trap's cloud is a model's own row)."""
    from builder.search import involvement

    objective = getattr(build, "objective", None)
    if not getattr(objective, "full", False) or not callable(getattr(objective, "involved_rows", None)):
        return None, {}
    try:
        rows = objective.involved_rows(build.stats)
    except Exception:  # noqa: BLE001  (a reading: without it the rule judges by use alone)
        return None, {}
    mains = involvement.mains_of(objective)
    if rows is None or not mains:
        return None, {}
    found = involvement.verdict(rows, mains)  # (None: no source deals any)
    if not found:
        return {m: 0.0 for m in mains}, {}
    groups = build.groups() if callable(getattr(build, "groups", None)) else []
    known = {involvement._skill_key(str(g.get("name"))) for group in groups for g in group.get("gems") or ()}
    loose = {k: _number(v) for k, v in (found.get("others") or {}).items() if involvement._skill_key(k) not in known}
    damage = {m["name"]: _number(m.get("involved")) for m in found["mains"]}
    key = involvement._skill_key
    owners = {key(other): key(skill) for other, skill in OWNERS.items() if key(skill) in known}
    for other in [k for k in loose if key(k) in owners]:  # (A67-572: a known name is its skill's, never "nobody can tell")
        dealt = loose.pop(other)
        damage.update({name: had + dealt for name, had in damage.items() if key(name) == owners[key(other)]})
    return (damage,
            loose if sum(loose.values()) > UNNAMED * _number(found.get("total")) else {})


def no_damage(skills: Iterable[str], found: dict) -> dict[str, str]:
    """{skill: how it stands} for each of `skills` that counts in the build's boss damage (its group is the main one or in
    Full DPS) and that none of it comes from (`by_source`). One the search keeps out of the sum isn't judged here: its use is."""
    damage = found.get("damage")
    if damage is None or not found.get("dots_judged", True):
        return {}  # (SEARCHB49, A67-563: PoB's one row for all damage over time has a part no skill was found for)
    counted = {g["name"] for group in found.get("groups") or () if group.get("fullDPS") or group.get("main") for g in _on(group)}
    nothing = not any(v > SOME for v in damage.values())
    return {s: "no required skill deals any" if nothing and len(damage) > 1 else "its sources add up to 0"
            for s in skills if s in counted and s in damage and damage[s] <= SOME}


def judge_none(none: dict[str, str], gems: dict[str, dict], found: dict) -> tuple[dict[str, str], dict[str, str]]:
    """(SEARCHB49, AUDIT110) no_damage's skills parted: ({skill: why it fails, with what it needs}, {skill: why nobody can tell})."""
    fails, unknown = {}, {}
    loose = found.get("unnamed") or {}
    for skill, how in none.items():
        lacks = needs(gems.get(skill))
        if loose and (lacks or skill in READS_NONE):
            unknown[skill] = (f"{sum(loose.values()):,.0f} DPS in this build goes by a name no skill here has: " + ", ".join(list(loose)[:3]))
        elif skill in READS_NONE:
            unknown[skill] = "the tool reads no boss damage from it, and its game text names nothing it lacks"
        else:
            fails[skill] = f"{how}; it needs {', and '.join(lacks)}" if lacks else how
    return fails, unknown


def evidence(build: Any) -> dict:
    """What the live build's models recorded of its skills' use, for `ways` (plain data), and their damage (`by_source`)."""
    from builder.search import dot_split, press_charge

    objective = getattr(build, "objective", None)
    kept, fired = getattr(objective, "upkeep_rates", None), getattr(build, "trigger_rates", None)
    items = getattr(build, "item_presses", None)  # (models.ITEM_PRESSES: {skill: (presses a second, how)})
    groups = build.groups() if callable(getattr(build, "groups", None)) else []
    dots = dot_split.read(build) if getattr(objective, "full", False) and callable(getattr(build, "call", None)) else None
    damage, unnamed = _sources(build)  # (after the split: the unnamed row's damage counts for the skills that deal it)
    return {"groups": [{k: g.get(k) for k in ("index", "enabled", "fullDPS", "fromItem", "main", "gems")} for g in groups],
            "own": {**{str(k): v[0] for k, v in (items.items() if isinstance(items, dict) else ()) if isinstance(v, (tuple, list)) and v},
                    **press_charge.rates(build)},
            "kept": dict(kept) if isinstance(kept, dict) else {},
            "triggers": dict(fired) if isinstance(fired, dict) else {}, "damage": damage, "unnamed": unnamed,
            "dots_judged": dot_split.judged(dots)}


def _on(group: dict) -> list[dict]:
    """The group's enabled skills (supports left out)."""
    if group.get("enabled") is False:
        return []
    return [g for g in group.get("gems") or () if g.get("enabled", True) and not g.get("support") and g.get("name")]


def _in_ledger(shares: dict, group: dict) -> bool:
    """The ledger grants this group a press (its row may carry another name than the gem's)."""
    index = group.get("index")
    return (any(_number(v) > SOME for k, v in (shares.get("presses") or {}).items() if str(k).endswith(f" (group {index})"))
            or any(_number(v) > SOME for k, v in (shares.get("uses") or {}).items() if str(k).split("|", 1)[0] == str(index)))


def ways(skill: str, gems: dict[str, dict], found: dict, shares: dict | None = None, central: str | None = None,
         seen: tuple = ()) -> tuple[bool | None, str]:
    """(used?, how) for one skill from `evidence` (`found`) and the player-time ledger's shares. (None, ""): nothing here
    can say, so the caller's own reading of its presses stands; (None, words): it is used in a way nothing measures.
    `central`: the skill the build is set up around, whose share and costs the caller reads."""
    for table, words in (("own", "its own model presses it {:.3g} times a second"), ("kept", "kept up, {:.3g} casts a second")):
        if _number((found.get(table) or {}).get(skill)) > SOME:
            return True, words.format(_number(found[table][skill]))
    silent = None
    for group in found.get("groups") or ():
        inside = _on(group)
        gem = next((g for g in inside if g["name"] == skill), None)
        if gem is None:
            continue
        types = _types(gems.get(skill))
        if skill == central and group.get("main"):
            continue
        carrier = next((g["name"] for g in inside if g["name"] != skill and "Meta" in _types(gems.get(g["name"]))), None)
        if gem.get("itemTriggered") or types & FIRED or (carrier and "Meta" not in types):
            who = carrier or ("the item that grants it" if gem.get("itemTriggered") or group.get("fromItem") else "its own trigger")
            rate = (found.get("triggers") or {}).get(skill)
            if rate is not None and _number(rate) > SOME:
                return True, f"{who} triggers it {_number(rate):.3g} times a second"
            if carrier and carrier not in seen and not _types(gems.get(carrier)) & {"GeneratesEnergy", "Triggers"}:
                used, how = ((None, "the build is set up around it") if group.get("main") else
                             ways(carrier, gems, found, shares, central, (*seen, skill)))  # (a totem or Hollow Form uses it)
                if used is not None or rate is None:
                    return used, f"{carrier} uses it ({how})" if how else ""
            silent = (False, f"{who} never triggers it in this fight") if rate is not None else (None, f"how often {who} triggers it isn't read")
            continue
        if "SummonsTotem" in types and group.get("fullDPS"):
            return True, "its totem stands on the field"
        if shares and ("Meta" in types or len(inside) == 1) and _in_ledger(shares, group):
            return True, "pressed in the rotation"
        if "Persistent" in types:
            return True, "on for the whole fight"
    return silent or (None, "")


def unread(skills: Iterable[str], gems: dict[str, dict], found: dict, shares: dict | None = None,
           central: str | None = None) -> dict[str, str]:
    """(SEARCHB49, AUDIT110 A67-564) {skill: how} for each of `skills` whose use nothing here can read (a trigger with no rate)
    and whose damage the build doesn't count either: neither passes nor fails, so the result says it."""
    counted = {g["name"] for group in found.get("groups") or () if group.get("fullDPS") or group.get("main") for g in _on(group)}
    out = {s: ways(s, gems, found, shares, central) for s in skills if s not in counted}
    return {s: how for s, (used, how) in out.items() if used is None and how}


def unused(required: Iterable[str], gems: dict[str, dict], found: dict, idle: dict[str, str], shares: dict | None = None,
           central: str | None = None) -> dict[str, str]:
    """{required skill: why} for each that nothing uses. `idle`: the pressed ones the ledger gives no time
    (trial_pick.no_time); a triggered one isn't in it, so a trigger measured at 0 is added here."""
    required = list(required)
    out = djinn_main.unused(required, found.get("own") or {})
    for skill in required:
        used, how = ways(skill, gems, found, shares, central)
        if used is False:
            out[skill] = how
        elif used is None and skill in idle and not how:
            out[skill] = idle[skill]
    return out
