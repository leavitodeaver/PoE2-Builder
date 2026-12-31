"""(SEARCHD12, the manager's grant of 9 Dec 01:21) What the open main-skill screen ranks a setup by: what its MAIN SKILL
adds, not the setup's whole value.

The screen (inner.screen_task) scores each setup with its starting weapon and greedy supports, and Run.skeletons keeps
the best-scoring skills (SHORTLIST_SKILLS). The score includes our models' ADDED sources (models.added_input: damage
computed outside PoB, summed by the bridge into LedgerAddedDPS). Some follow the main skill; others are the same
whatever the main skill is. The second kind decide nothing about which main to choose, yet they swamped the ranking:
on 2b75e's open request (probes POE2T17113 / 17114) the screen's gear round put Guiding Palm of the Heart on every
Sceptre setup, its Guided Meteoric Shrine added a fixed 5,417 DPS (models.guided_meteor_model), and every Sceptre setup
scored 5,600-7,100 while the main skills themselves did 91-529: Frost Bomb (main 91) out-ranked Ice Nova (the
reference's main) by noise around a constant.

So the ranking value is the setup's own value with the MAIN_FREE added sources taken out (pure arithmetic on the same
stats: no extra PoB call). Everything else stays in, and so does every source not classified (CLAUDE.md: nothing is
dropped on an unverified claim): a source that follows the main is part of what the main adds. The setup's own "value"
is unchanged and still reported; the whole build is still judged with every source once the search runs.
Switch: POE2_SCREEN_RANK_MAIN=0 ranks by the whole value again (default on: a fix, not a heuristic).
"""
from __future__ import annotations

import os
import re
from typing import Any, Iterable

SWITCH = "POE2_SCREEN_RANK_MAIN"
ADDED_FIELD = "LedgerAddedDPS"  # (objective.ADDED_FIELD)
ADDED_FNS = frozenset({"added", "maelstrom", "impale"})  # (models.ADDED_FNS: the bridge's ADDED_DPS functions)

# Added sources whose value does not move with the main skill: {models.added_input name (a regular expression, matched
# whole against the input's name without its "Added" prefix): the evidence}. Filled from scratch/searchd12/
# added_sources.tsv (the classification of every added_input call site).
MAIN_FREE: dict[str, str] = {
    "GuidedMeteor": ("models.guided_meteor_model (models.py ~32858): meteor_hit(character level) x (1 - the boss's Fire "
                     "resistance) / its 2.5 s Cooldown x bosses.still_there; not scaled by the player's modifiers (weak "
                     "link: still_there's held share counts the build's Stun / Freeze stops, the main's among them)"),
    "GuidedTempest": ("models.guided_tempest_freezing_model (~32952): shrine_hit(effectiveness, level) x (1 - the boss's "
                      "Lightning resistance) x a rate on the boss by your distance from it"),
    "GuidedFreezing": ("models.guided_tempest_freezing_model (~32971): shrine_hit(effectiveness, level) x (1 - the "
                       "boss's Cold resistance) x a rate on the boss by your distance from it"),
    "MeleeReflect": ("models.melee_reflect_model (~40317): the items' reflect %, PoB's PhysicalTakenHit, the boss's "
                     "landed hits, its Melee share and Armour"),
    "GaleForce": ("assumptions.gale_force (~5052): its OWN group's useRates row (TotalDPS / speed, cooldown), Wind "
                  "Dancer's interval, the boss's landed hits"),
    r"BeastCorpses.+": ("assumptions.beast_corpse_dps (~13845; name BeastCorpses + the companion's group): beast mods, "
                        "the preset's kills and add Life, the boss's Fire resistance, the alive share"),
    r"BeastSiphon.+": ("models.beast_object_lines (~25356; name BeastSiphon + the beast's group): the ring DoT x the "
                       "beast's level scale x (1 - Lightning resistance) x the alive share"),
    r"Beast\d+": ("assumptions.beast_damage_line (~21105; name Beast + the beast's group index): the beast's own hits "
                  "(conditions.beast_ground_damage); weak link as GuidedMeteor's (still_there)"),
    "Bodach": "models.bodach_model (~39693): the boss's Power, the area level, its Armour, whether it is in your Presence",
    "ZealousExplode": ("models.zealous_explode_model (~50246): the preset's kills and add Life, the item's chance and %, "
                       "the boss's Armour"),
    "FenToad": ("models.fen_toad_model (~52046): the toad group's own AverageHit x its trigger chance x the preset's adds "
                "dying near the boss"),
    "RunicTempering": ("models.runic_tempering_model (~28364): the boss's landed hits x the item's Thorns hit (the main's "
                       "DPS only in its separate time charge, not in this value)"),
}
# NOT here, though their GROSS is main-free (classified FOLLOWS_MAIN on purpose, so they stay in the rank): EternalHunt,
# MirrorBreaker, MadFlight, DarkPact / AbyssalPact (the value passed in is NET of the main's DPS x the Command / pact
# cast time: a stronger main lowers it); TrailOfCaltrops, VoidIllusion (zeroed when the main's DPS outweighs the dodge
# time); AnimusSplinters (its Ward shares the main's Ward costs); AlignFate (n counts a Spell main); BearSlam (counts only
# with Wild Protector as the main or its group in Full DPS); Bloodbarrier (the fight's length from FullDPS, the main in
# it). The other 62 read the main directly. The whole table, one evidence line a site: scratch/searchd12/
# added_sources.tsv (SEARCHD12, 9 Dec; 84 call sites, 0 UNVERIFIED).


def enabled() -> bool:
    return os.environ.get(SWITCH, "1") != "0"


def _free(name: str) -> bool:
    plain = name[len("Added"):] if name.startswith("Added") else name
    return any(re.fullmatch(pattern, plain) for pattern in MAIN_FREE)


def main_free_dps(mods: Iterable[dict] | None) -> float:
    """The DPS of the installed added sources that don't follow the main skill (a Derived input's value is in
    hundredths of DPS: models.added_input)."""
    total = 0.0
    for mod in mods or []:
        if mod.get("kind") == "Derived" and mod.get("fn") in ADDED_FNS and _free(str(mod.get("name") or "")):
            try:
                total += float(mod.get("value") or 0) / 100
            except (TypeError, ValueError):
                continue
    return total


def rank_value(objective: Any, stats: dict, mods: Iterable[dict] | None) -> float:
    """The setup's value with the MAIN_FREE added sources taken out of its added DPS (never below 0)."""
    free = main_free_dps(mods)
    if free <= 0 or not enabled():
        return objective.value(stats)
    added = stats.get(ADDED_FIELD)
    added = float(added) if added is not None else float(getattr(objective, "added_dps", 0.0) or 0.0)
    return objective.value({**stats, ADDED_FIELD: max(added - free, 0.0)})


# (SEARCHD12; THE USER's ruling 9 Dec ~12:00, via the manager 12:02) 'minions required' with NO named main skill means a
# MINION-DAMAGE build (constraints.minion_damage_main: the main carries the minion mechanic and its minions deal its
# damage). The free-main screen then screens only skills carrying the mechanic (tag or skill type, as the requirement
# check reads it) and ranks each setup by its minions' damage: a setup whose damage is the player's own (Unearth's bone
# spikes, a utility minion: Pain Offering) ranks 0, so the shortlist holds minion-damage mains only.
MINION = "minion"


def minion_main_wanted(request: Any) -> bool:
    """No main skill named and the minion mechanic required."""
    if getattr(request, "main_skill", None):
        return False
    wanted = getattr(getattr(request, "require", None), "mechanics", None) or []
    return MINION in {str(m).lower() for m in wanted}


def minion_carrier(ctx: Any, name: str) -> bool:
    gem = (getattr(ctx, "gems", None) or {}).get(name) or (getattr(ctx, "any_gems", None) or {}).get(name) or {}
    found = {str(t).lower() for t in list(gem.get("tags") or []) + list(gem.get("skillTypes") or [])}
    return MINION in found


def minion_rank(entry: dict) -> float:
    """A screened setup's rank on a minion-damage request: its rank while its minions out-damage the player, else 0."""
    minion, player = float(entry.get("minion") or 0.0), float(entry.get("player") or 0.0)
    if minion <= 0 or minion < player:
        return 0.0
    return float(entry.get("rank", entry.get("value", entry.get("dps", 0.0))) or 0.0)


# (SEARCHD13; the manager 9 Dec 14:20, COV80's bt5: a request requiring the Spell mechanic with no named main came back
# under 0.5 as Siege Cascade on a Crossbow: the search dropped its one spell skill and the requirement went back in at
# the end, so the run read failed) A required mechanic that names the MAIN SKILL's kind (Spell, Attack; Minion has its
# own ruling above) on a request with no named main restricts the free-main screen to skills carrying it (tag or skill
# type, as constraints' Required mechanics check reads them): the main carries the requirement from the first setup, so
# no search step can drop it. Other mechanics (Cold, Curse, Bleed ...) can sit on a side skill: unchanged. Reading
# (MEDIUM, by analogy with THE USER's minion ruling; the manager to confirm): "spells required" with no main = a spell
# build. Switch POE2_SCREEN_MAIN_KIND=0: the old screen (any main).
MAIN_KINDS = ("spell", "attack")
MAIN_KIND_SWITCH = "POE2_SCREEN_MAIN_KIND"


def main_kinds_wanted(request: Any) -> list[str]:
    """The required main-skill kinds (MAIN_KINDS) of a request with no named main skill ([] when one is named or off)."""
    if getattr(request, "main_skill", None) or os.environ.get(MAIN_KIND_SWITCH, "1") == "0":
        return []
    wanted = {str(m).lower() for m in getattr(getattr(request, "require", None), "mechanics", None) or []}
    return [k for k in MAIN_KINDS if k in wanted]


def carries(ctx: Any, name: str, mechanic: str) -> bool:
    """The skill carries the mechanic by its gem's tags or skill types (lower case, as the requirement check)."""
    gem = (getattr(ctx, "gems", None) or {}).get(name) or (getattr(ctx, "any_gems", None) or {}).get(name) or {}
    return mechanic.lower() in {str(t).lower() for t in list(gem.get("tags") or []) + list(gem.get("skillTypes") or [])}


def kind_filter(ctx: Any, skills: list[str], kinds: list[str]) -> list[str]:
    """The skills carrying every wanted kind; all of them unchanged when none does (two kinds no one skill has)."""
    kept = [s for s in skills if all(carries(ctx, s, k) for k in kinds)]
    return kept or list(skills)


# (SEARCHB31; BUILDTEST10 F28, a request like THE USER's, bt47: Benevolence required, no main named, delivered a SPELL main beside it:
# "the main can't cast" its weapon, all its DPS from the off hand's shrine) A REQUIRED martial main-hand weapon steers a
# free main to the attacks that use it: its lines ("with this weapon", Adds damage to Attacks, its ailments) pay off only
# the attacks it is used with. Caster weapons (Wand, Sceptre, a Staff) and off-hand items don't narrow the list; nor a
# request that asks for Spells, or a minion main (its own rule). All skills unchanged when none qualifies.
# POE2_SEARCH_REQUIRED_WEAPON_MAIN=0: off.
REQUIRED_WEAPON_MAIN = os.environ.get("POE2_SEARCH_REQUIRED_WEAPON_MAIN", "1") != "0"
CASTER_KINDS = frozenset({"Wand", "Sceptre", "Staff"})


def required_weapon_kinds(ctx: Any) -> list[str]:
    """The martial main-hand weapon types among the request's required hand items (required_items.required_hand_items)
    that weapon set 1 holds. (SEARCHB32; AUDIT92 A67-280) an item that may sit in weapon set 2 (required_items.swap_ok: a
    ticked "may go in weapon swap", a swap-slot pick, the unique a required skill comes from) doesn't steer set 1's main:
    a Dagger required for a set-2 Contingency Plan left only Dagger attacks. (A67-282) A Quarterstaff counts: PoB types it
    'Staff' with sub-type 'Warstaff' (vendor Data/Bases/staff.lua), and a gem's weaponTypes 'Staff' is that quarterstaff
    (skeletons.main_hands' own 'Warstaff' pairing), so only a caster staff (sub-type '') stays out with Wand / Sceptre."""
    from builder.data.rules import OFF_HAND_ITEMS
    from builder.search import required_items

    out = []
    for name, kind, sub in required_items.required_hand_items(ctx):
        if not kind or kind in OFF_HAND_ITEMS or kind in out:
            continue
        if kind in CASTER_KINDS and not (kind == "Staff" and sub == "Warstaff"):
            continue
        if required_items.swap_ok(ctx, name, kind):
            continue
        out.append(kind)
    return out


def weapon_filter(ctx: Any, skills: list[str], kinds: list[str]) -> list[str]:
    """The skills that are Attacks usable with a required weapon kind (their weaponTypes list it; skeletons.usable_with);
    all unchanged when none is. (SEARCHB32; AUDIT92 A67-281) ANY of the kinds, not every one: a Sword + Mace dual wield
    has one of them in the main hand, and a skill that needed both kept none, so the list fell back to every skill,
    spells too (bt47's fault again). An Attack that lists no weapon type (a trap throw, Shield Throw) stays out: it
    isn't used with the weapon, so the weapon's own lines don't pay it off (A67-283's NIT, kept by choice)."""
    from builder.search.skeletons import usable_with

    gems = getattr(ctx, "all_gems", None) or ctx.gems
    kept = [s for s in skills if "Attack" in ((gems.get(s) or {}).get("skillTypes") or ())
            and (gems.get(s) or {}).get("weaponTypes") and any(usable_with(gems[s], k) for k in kinds)]
    return kept or list(skills)
