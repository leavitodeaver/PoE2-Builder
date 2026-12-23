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

from typing import Any, Iterable

from builder.search import djinn_main

DAMAGES = frozenset({"Attack", "Damage", "DamageOverTime", "SummonsTotem", "CreatesMinion"})
TRAVEL = "Travel"
MORE_THAN_A_MOVE = frozenset({"PerfectTiming", "ConsumesRage", "CanGainGlory", "CreatesGroundEffect"})
FIRED = frozenset({"Triggered", "InbuiltTrigger"})
SOME = 1e-6  # (a rate or a share of the fight above float noise: trial_pick.NO_TIME_MIN)


def _types(gem: dict | None) -> set[str]:
    return set((gem or {}).get("skillTypes") or ())


def _number(value: Any) -> float:
    try:
        got = float(value)
    except (TypeError, ValueError):
        return 0.0
    return got if got == got else 0.0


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


def by_source(build: Any) -> dict | None:
    """(SEARCHB48; the manager, 22 Dec 20:18: the rule "must judge by sources, not by the headline") {required skill: the
    boss DPS it is involved in, from the build's damage sources (involvement: its own, what it triggers, what it primes)};
    None where they aren't read (a build scored on its main skill alone, or no required skill)."""
    from builder.search import involvement

    objective = getattr(build, "objective", None)
    if not getattr(objective, "full", False) or not callable(getattr(objective, "involved_rows", None)):
        return None
    try:
        rows = objective.involved_rows(build.stats)
    except Exception:  # noqa: BLE001  (a reading: without it the rule judges by use alone)
        return None
    mains = involvement.mains_of(objective)
    if rows is None or not mains:
        return None
    found = involvement.verdict(rows, mains)  # (None: no source deals any)
    return {m["name"]: _number(m.get("involved")) for m in found["mains"]} if found else {m: 0.0 for m in mains}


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


def evidence(build: Any) -> dict:
    """What the live build's models recorded of its skills' use, for `ways` (plain data), and their damage (`by_source`)."""
    from builder.search import dot_split, press_charge

    objective = getattr(build, "objective", None)
    kept, fired = getattr(objective, "upkeep_rates", None), getattr(build, "trigger_rates", None)
    items = getattr(build, "item_presses", None)  # (models.ITEM_PRESSES: {skill: (presses a second, how)})
    groups = build.groups() if callable(getattr(build, "groups", None)) else []
    dots = dot_split.read(build) if getattr(objective, "full", False) and callable(getattr(build, "call", None)) else None
    return {"groups": [{k: g.get(k) for k in ("index", "enabled", "fullDPS", "fromItem", "main", "gems")} for g in groups],
            "own": {**{str(k): v[0] for k, v in (items.items() if isinstance(items, dict) else ()) if isinstance(v, (tuple, list)) and v},
                    **press_charge.rates(build)},
            "kept": dict(kept) if isinstance(kept, dict) else {},
            "triggers": dict(fired) if isinstance(fired, dict) else {}, "damage": by_source(build),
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
