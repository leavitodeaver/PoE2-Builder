"""Gate 4 (optimizer quality, PLAN.md §8): for each reference build (benchmarks/reference/*.txt),
run the same skeleton with the reference's defences as hard floors and compare damage.

The request is derived from the reference: class and ascendancy, main skill, weapon and offhand
type, level, its keystones (CI, MoM, ...) as required passives, and floors at the reference's Life,
Energy Shield, resistances (capped at 75%) and physical maximum hit. The target is at least the
reference's boss DPS with every floor met, within the time limit. Both sides are measured with
the same objective (on-death damage left out).

Each reference is scored two ways, and both ratios are printed and saved: with its author's own PoB config (the
"toggled" reference: hand-set toggles such as 2b75c's enemy Frozen / Shocked / Blinded / Maimed, 6 Frenzy + 3 Power
charges, Rage 30, which no build the search makes ever gets: SEARCH23's probe POE2T2341), and the way the search scores
its own builds (fair_reference, the "fair" reference). The PASS / FAIL verdict uses the fair one (the manager's
decision, 15 Nov 20:50, after the user's "I'm not hearing a question"); --author-toggles puts the verdict back on the
toggled one, for comparison with older runs. A row's reference_dps / ratio / passed follow the verdict's reference;
reference_dps_fair / ratio_fair and reference_dps_toggled / ratio_toggled keep both.

Usage: uv run python benchmarks/gate4.py [name-filter ...] [--seconds 600] [--workers N] [--events FILE] [--cpu] [--seed-base N] [--author-toggles]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime

from pathlib import Path

# (SEARCH59; AUDIT56 A56-1 / A56-6 (a)) this copy's own builder first: run as `python benchmarks/<script>.py` from a frozen copy,
# `import builder` otherwise comes from the folder the .venv's editable install names (its Python, bridge.lua, PoB,
# results folder and recorded commit). Spawned workers inherit sys.path (multiprocessing's spawn).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from builder import ROOT
from builder.data.prices import PriceFeed
from builder.pob import codes
from builder.pob.engine import PobEngine
from builder.request.constraints import FACT_FIELDS, main_skill
from builder.request.schema import BuildRequest, weapon_set_points
from builder.data import GameData
from builder.search import legality  # (SEARCHC4, on loan: "illegal rares: N")
from builder.search.assumptions import Assumptions
from builder.search.context import Context, make_payload
from builder.search.state import Build
from builder.search.objective import Objective
from builder.search.run import optimize, short_pool

REFERENCE_DIR = ROOT / "benchmarks" / "reference"
RESULT_DIR = ROOT / "benchmarks" / "results"
try:  # the boss preset (MECH50, master 95eceb1): the reference faces the boss the optimizer's builds face
    from builder.search import bosses
except ImportError:  # (not on main yet: then both sides keep PoB's own boss configuration)
    bosses = None
try:  # its hits per damage type (MECHC6; bridge resetConfig's bossHits, the default preset's)
    from builder.search import boss_hits
except ImportError:
    boss_hits = None


def boss_vars() -> dict:
    """What bridge resetConfig writes into every build the search makes (no boss named): resistances and hits."""
    return {**(bosses.config_vars() if bosses is not None else {}),
            **(boss_hits.config_vars() if boss_hits is not None else {})}
RESISTS = {"fire": "FireResist", "cold": "ColdResist", "lightning": "LightningResist", "chaos": "ChaosResist"}


BOSS = (f"{bosses.DEFAULT}: {boss_vars()}" if bosses is not None
        else "none: no builder/search/bosses.py, the reference keeps its code's boss configuration")


FLOOR_STATS = ("Life", "EnergyShield", *RESISTS.values(), "PhysicalMaximumHitTaken")


def floors_from(stats: dict) -> dict:
    """The request's floors from a reference's stats: its Life, Energy Shield, positive resistances (at most 75) and
    Physical maximum hit taken."""
    floors: dict = {"resists": {}, "max_hit": {}}
    if (stats.get("Life") or 0) > 1:
        floors["life"] = int(stats["Life"])
    if (stats.get("EnergyShield") or 0) > 0:
        floors["energy_shield"] = int(stats["EnergyShield"])
    for damage, stat in RESISTS.items():
        value = stats.get(stat) or 0
        if value > 0:
            floors["resists"][damage] = int(min(value, 75))
    if (stats.get("PhysicalMaximumHitTaken") or 0) > 0:
        floors["max_hit"]["physical"] = int(stats["PhysicalMaximumHitTaken"])
    return floors


def reference_request(name: str, facts: dict, keystones: list[str], stats: dict | None = None) -> BuildRequest:
    """The gate's request for a reference: its class, skill, weapon and keystones, its floors from `stats` (the fair
    scoring's, fair_floor_stats) or else PoB's own facts (the first pass, before our models)."""
    floors = floors_from(stats if stats is not None else facts["stats"])
    items = {i["slot"]: i for i in facts["items"]}
    # (SEARCH39, the manager's 24 Nov item 3; SEARCH-B's refused example builds 3 and 11) a main skill on weapon set 2
    # only (its group's set1 False) is used with the swap weapons, so the request's weapon is the swap set's
    main_group = next((g for g in facts.get("skillGroups") or [] if g.get("main")), None)
    hands = ("Weapon 1", "Weapon 2")
    if main_group is not None and main_group.get("set1", True) is False and "Weapon 1 Swap" in items:
        hands = ("Weapon 1 Swap", "Weapon 2 Swap")
    weapon = items.get(hands[0])
    offhand = items.get(hands[1])
    offhand_choice = "any"
    if offhand is None:
        offhand_choice = "none"
    elif offhand["type"] in ("Shield", "Focus", "Quiver"):
        offhand_choice = offhand["type"].lower()
    elif offhand["type"] in GameData().weapon_types:
        offhand_choice = "weapon"  # dual wielding (a Sceptre or a one-handed weapon)
    return BuildRequest(
        name=f"gate 4: {name}", class_name=facts["className"], ascendancies=[facts["ascendClassName"]],
        main_skill=main_skill(facts), level=facts["level"], weapon_type=weapon["type"] if weapon else None,
        offhand=offhand_choice, require={"passives": keystones}, floors=floors,
        budget={"gear_tier": "endgame"}, objective="boss",  # the reference is scored on boss DPS
    )


def own_config_dps(engine: PobEngine, request: BuildRequest) -> float:
    """A reference's DPS with its own PoB config, measured as the optimizer measures its builds (assumptions and the
    ledger's passive corrections included)."""
    from builder.search.inner import apply_passive_corrections

    ctx = Context(make_payload(request))
    reference = Build(engine, ctx, Objective(ctx, full=True))
    # (SEARCH63; MECHB106's find via the manager 5 Dec 12:24) the ledger's passive corrections, as setup / setup_seed /
    # load give every searched build: without them a reference read none of the corrected tree lines the models count
    apply_passive_corrections(reference, ctx)
    reference.refresh()
    Assumptions(reference).apply()
    return reference.objective.dps(reference.stats)


# (SEARCH49) PoB skill types that mark a skill the player doesn't press: it triggers itself (InbuiltTrigger: e.g. Hollow
# Resonance, ActiveSkills types 36 / 49 in game 26650308, PoB other.lua) or a trigger uses it (Triggered)
NOT_PRESSED_TYPES = frozenset({"Triggered", "InbuiltTrigger"})


def pressed_group(facts: dict, index: int) -> bool:
    """Whether the group's first enabled active gem is one the player presses (no NOT_PRESSED_TYPES type)."""
    group = next((g for g in facts.get("skillGroups") or [] if g.get("index") == index), None)
    gem = next((g for g in (group or {}).get("gems") or [] if g.get("enabled", True) and not g.get("support")), None)
    return gem is None or not (NOT_PRESSED_TYPES & set(gem.get("skillTypes") or []))


def damage_main_group(engine: PobEngine, name: str, keystones: list[str]) -> tuple[int | None, list[dict]]:
    """(SEARCH46; the manager 28 Nov 07:48, NINJA1-5 Q3: 147 of 217 level-90+ pastes saved 0 DPS, their saved main group a
    buff / aura / meta / minion skill or an unset group, e.g. a Gemling's 'Virtuous Barrier' read 18K) For a reference
    whose saved main group deals nothing by our scoring: each other enabled group with an active skill tried as the main
    one (own_config_dps), the best kept as the main group in `engine`; (its index or None, every group's reading).
    (SEARCH73; GLANCE1's lead (a) via the manager 10 Dec 05:24) Every active skill of a group is tried, not only its first
    active gem: a totem's or meta gem's socketed spell (Spell Totem's Grim Pillars) is the group's second skill, and the
    saved group's OTHER skills are tried too (only its saved skill read 0). A row's "active" is the skill's position
    (setGroup's mainActiveSkill; None where the group lists no skills, as before), and the kept row is "chosen": the
    caller passes its position on to fair_reference."""
    saved = engine.call("groups")
    rows = []
    for group in saved["groups"]:
        skill = next((g["name"] for g in group.get("gems") or [] if g.get("enabled", True) and not g.get("support")), None)
        if group.get("enabled") is False or skill is None:
            continue
        skills = group.get("skills") or []
        positions = [n for n, x in enumerate(skills, 1) if not x.get("disabled")] or [None]
        is_saved = group["index"] == saved["mainSocketGroup"]
        for n in positions:
            if is_saved and (n is None or n == (group.get("mainActiveSkill") or 1)):
                continue  # (the saved main's own reading is the 0 that brought us here)
            engine.call("setGroup", index=group["index"], main=True, **({"mainActiveSkill": n} if n else {}))
            facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
            rows.append({"index": group["index"], "skill": skills[n - 1]["name"] if n else skill, "active": n,
                         "pressed": pressed_group(facts, group["index"]),
                         "dps": own_config_dps(engine, reference_request(name, facts, keystones))})
    # (SEARCH49; MECHB78's read of NINJA1 65c05d3477, the manager 29 Nov ~20:35) a skill the player doesn't press (one that
    # triggers itself, e.g. Hollow Resonance's bell rung by other skills' Critical Hits) is not the main skill while a
    # pressed group deals damage: PoB rates such a skill at its Cooldown as if pressed (65c05d3477: Speed 2.13)
    best = max((r for r in rows if r["dps"] > 0), key=lambda r: (r["pressed"], r["dps"]), default=None)
    if best:
        best["chosen"] = True
        engine.call("setGroup", index=best["index"], main=True,
                    **({"mainActiveSkill": best["active"]} if best.get("active") else {}))
    else:
        main = next((g for g in saved["groups"] if g["index"] == saved["mainSocketGroup"]), {})
        engine.call("setGroup", index=saved["mainSocketGroup"], main=True,
                    **({"mainActiveSkill": main["mainActiveSkill"]} if main.get("mainActiveSkill") else {}))
    return (best["index"] if best else None), rows


def fair_reference(engine: PobEngine, xml: str, request: BuildRequest, legal: bool = False,
                   main_group: int | None = None, main_active: int | None = None) -> dict:
    """The reference scored as the search scores its own builds (the verdict's reference): the same build (tree, items, gems, groups and
    their Full DPS flags kept), its PoB config reset as for every build the search makes (bridge resetConfig: the
    boss's preset; the author's quest choices are kept, resetConfig keeps every quest input), then the search's own
    scoring steps, as finalize_task runs them on a finished build: conditions and assumptions settled (Search.settle),
    the conditions round, the play choices, press rates, exact uptimes and the Infused factor read again. Returns its DPS, the floors it reads short
    and the conditions it was granted; with `legal`, also the reading made legal (legal_reference, SEARCH35)."""
    from builder.search.inner import Search, adopt_code_items, boss_config, boss_stats, uptime_drift

    payload = make_payload(request)
    central = reference_central(request)  # (MAINRULE3: the reference's own main, its central skill)
    skeleton = reference_skeleton(engine, payload, xml, central) if central else reference_skeleton(engine, payload, xml)
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    build = search.build
    build.objective.groups_enforced = False  # (a reference is scored as it stands: SEARCH38)
    build.objective.slots_hard = False  # (SEARCH51: and never hard-failed on the skill-slot count; its count is in `out`)
    build.call("loadXml", xml=xml)
    # (SEEDFIX1, an UNDERCOUNT of the gate's targets) the reference's items with the ledger's item corrections, as the
    # search's own items and a pasted seed's (inner.setup_seed) get them
    from builder.search import pasted_items

    pasted_items.correct_loaded(build.call, search.ctx.unique_gaps)
    # (SEARCH63; MECHB106's find via the manager 5 Dec 12:24) the ledger's passive corrections, as setup / setup_seed /
    # load give every searched build: without them a reference read none of the corrected tree lines the models count
    search.correct_passives()
    if main_group is not None:  # (SEARCH46, Q3: the damage group found for a paste whose saved main deals nothing)
        build.call("setGroup", index=main_group, main=True, **({"mainActiveSkill": main_active} if main_active else {}))
    main_ticked = tick_reference_main(build)
    build.call("resetConfig", **boss_config(request))
    build.boss_stats = boss_stats(request)
    build.refresh()
    credited = credit_extra_points(search, request)  # (SEARCH46, NINJA1-5 Q5: before the "short" check and the trim)
    adopt_code_items(search)  # (SEARCH41, COV59's flask gap: the flasks and charms as the search scores its own builds)
    # (SEARCH52; the manager 30 Nov 21:32, SEARCHD6's hand-back: an OVERCOUNT) a pasted gem count above what the skill
    # can keep alive is held to that limit, as the paste path does (Search.fit_gem_counts, SEARCH-D's 2d84764f): a
    # reference skipped it, so a saved count multiplied its skill's Full DPS (43e23bcc35 380,808 vs 65,755)
    gem_counts = search.fit_gem_counts()
    from builder.search import play_state

    # (SEARCHB44) a code this tool delivered carries its play (refloor.py scores such codes); an author's has none
    play_state.put(search, play_state.of_xml(xml))
    _score_finished(search)
    out = {"dps": build.objective.dps(build.stats), "short": [d[0] for d in build.objective.deficits(build.stats)],
           "conditions": sorted(search.conditions.active), "floor_stats": fair_floor_stats(build),
           "credited_points": credited, "finish_passes": getattr(search, "finish_passes", 1), "finish_at_rest": getattr(search, "finish_at_rest", True),
           "finish_readings": getattr(search, "finish_readings", []), "finish_note": getattr(search, "finish_note", None),
           "skill_slots": skill_slot_reading(build), "gem_counts": gem_counts, "main_ticked": main_ticked}
    # (SEARCH55; the manager 1 Dec 22:01) does the reading hold when its part-time uptimes are weighed again at rest?
    # (inner.uptime_drift: the reference's UNSETTLED check, as reapply_drift is the searched build's; restores the build)
    out["uptime_drift"] = uptime_drift(search)
    if legal:
        out["legal"] = legal_reference(search)
    return out


# (SEARCH58; TIME5's finding via the manager 3 Dec ~03:30, an UNDERCOUNT of the gate's targets) a reference keeps its
# author's Full DPS ticks, and Search.include_in_full_dps skips the main group: where the author ticked side groups but
# not the main, Objective.dps reads FullDPS without the main's damage (and still takes the main's busy share off it).
# The search's own builds always tick their main (inner.py's code_skeleton / adopt_granted_skill: main=True,
# fullDPS=True), so the reference's main group is ticked the same way. ON; POE2_GATE_REF_MAIN_FULL=0 = the author's tick.
REF_MAIN_FULL = os.environ.get("POE2_GATE_REF_MAIN_FULL", "1") != "0"


def tick_reference_main(build) -> bool:
    """The reference's main group counted in Full DPS as the search's builds' (REF_MAIN_FULL). True if it was ticked
    here (the author had left it out), else False."""
    if not REF_MAIN_FULL:
        return False
    main = build.main_group()
    if main is None or main.get("fullDPS") or main.get("enabled") is False:
        return False
    build.call("setGroup", index=main["index"], fullDPS=True, fields=[])
    return True


def skill_slot_reading(build) -> dict:
    """(SEARCH51) A reference's skill-slot count, shown, never a hard limit (Objective.slots_hard): the groups using one of
    the build's slots (PoB's way, a granted skill's group on its own added slot), the slots, and the slots grants add."""
    from builder.search.objective import GEM_GROUPS_POB, GRANTED_SLOTS, SKILL_SLOTS, number

    stats = build.call("stats", fields=[GEM_GROUPS_POB, SKILL_SLOTS, GRANTED_SLOTS]) or {}
    return {"groups": number(stats.get(GEM_GROUPS_POB)), "slots": number(stats.get(SKILL_SLOTS)),
            "granted": number(stats.get(GRANTED_SLOTS))}


def credit_extra_points(search, request: BuildRequest) -> int:
    """(SEARCH46; the manager 28 Nov 07:48, NINJA1-5 Q5: ~70 of 238 real builds read "over the passive budget" and the
    legal trim cut nodes the game allows) A reference spending points beyond the request's budget is credited them, up
    to inner.MAX_EXTRA_POINTS in all with the request's own extra points (the Martyr of the First Edict / Olroth's Boon),
    as inner.seed_task's import_points credits an import. Returns the points credited (0: none, or more over than the
    extras allow: then it reads over, as before)."""
    from dataclasses import replace

    from builder.search.inner import MAX_EXTRA_POINTS

    build = search.build
    budget = build.call("pointBudget")
    over = int(budget["used"] - budget["passives"])
    extra = request.extra_passive_points
    if over <= 0 or extra + over > MAX_EXTRA_POINTS:
        return 0
    search.skeleton = replace(search.skeleton, import_points=over)
    build.call("setExtraPoints", points=extra + over, weaponSetPoints=weapon_set_points(request))  # (GGG5: the rules' default)
    build.refresh()
    return over


def reference_central(request: BuildRequest) -> str | None:
    """(MAINRULE3) The skill a reference is scored around: reference_request's main_skill, the reference's saved main or
    (SEARCH46) its damaging group's skill. Since MAINRULE2 (THE USER 19 Dec: no main-skill category) main_skill folds into
    the REQUIRED skills and reads None, so it is the first required skill (reference_request requires no other skill)."""
    return getattr(request, "main_skill", None) or next(iter(getattr(request.require, "skills", None) or []), None)


def reference_skeleton(engine: PobEngine, payload: dict, xml: str, central: str | None = None):
    """(SEARCH45; COV63 / SPEED8) a reference's skeleton by the import path first, as a pasted build gets it
    (inner.code_skeleton: seed_skeleton, with the passive points it spends beyond the standard budget granted; b03's
    weapon default attack, which enumerate_skeletons refuses; 2b75e's one extra point), the search's own enumeration as
    the fallback (the import path rules the build out). (MAINRULE3) `central` (reference_central): the reference's own
    main as the central skill, as request.main_skill gave it before MAINRULE2's fold (without it the import path took
    the code's SAVED main: a SEARCH46 reference whose saved main deals nothing lost its damaging group as the main, and
    the fallback enumerated [None])."""
    from builder.search.context import context_for
    from builder.search.inner import code_skeleton
    from builder.search.skeletons import enumerate_skeletons

    ctx = context_for(payload)
    skeleton, why = code_skeleton(engine, ctx, xml, central) if central else code_skeleton(engine, ctx, xml)
    if skeleton is None:
        main = central or ctx.request.main_skill
        found, problems = enumerate_skeletons(Context(payload), [main])
        if not found:
            # (SEARCH60: NINJA1's cea20271f4, main Volcano, ended in a bare IndexError in both arms) say why
            raise ValueError(f"no skeleton for the reference's main {main!r}: the import path: {'; '.join(why) or 'no reason given'}; the search's "
                             f"enumeration: {'; '.join(problems) or 'no reason given'}")
        skeleton = found[0]
    return skeleton


def _score_finished(search) -> None:
    """The search's scoring steps on a finished build, as finalize_task runs them (fair_reference), run again until a
    pass moves the score and the DPS by under 0.1% (SEARCH45, the manager's 28 Nov ruling: 2b75e's reference read x1.215
    on a second pass; inner.finish_to_rest, at most inner.FINISH_PASSES passes; search.finish_passes says how many)."""
    from builder.search.inner import DISTANCE_SETTLES, finish_to_rest

    search.distance_settles = DISTANCE_SETTLES  # (as finalize_task: the distance settled to rest)
    search.gems.choice_settles = DISTANCE_SETTLES  # (SEARCH49: each stat-set option too, as finalize_task)
    # (SEARCH52; the manager's ruling 1 Dec 04:03, MECHB84's POE2T0689: "a reference is scored by the SAME steps as a
    # searched build") the damaging non-main groups join Full DPS where they raise the goal, then the press rates and
    # the groups again, as finalize_task opens (a reference with no group flagged scored its main skill alone:
    # 78190554cb 214,827.61; with its ravens' group 281,354.35). Settled to rest first, as finalize_task's loaded state
    # is: on the freshly loaded reference the step judged each group on unsettled numbers (2b75b: 3,391 before a settle,
    # 106,494 after) and kept Ice Nova, whose presses then took 122% of the fight (243,975 against 252,515 without)
    for _ in range(DISTANCE_SETTLES):
        if not search.settle():
            break
    search.include_in_full_dps()
    if search.press_round(float("inf")):
        search.include_in_full_dps()
    finish_to_rest(search, lambda: _finish_pass(search))


def _finish_pass(search) -> None:
    """One pass of the finished-state scoring steps (_score_finished)."""
    for _ in range(4):
        if not search.settle():
            break
    search.conditions_round()
    search.choose_play()
    search.resolve()
    search.press_round(float("inf"))
    search.weigh_life()  # (SEARCH41: the Low Life factor on the pressed build, as finalize_task: inner.LIFE_AFTER_PRESS)
    search.weigh_uptimes()
    search.final_choices()  # (SEARCH39: the stat set and the distance chosen again in the finished state, as finalize_task)
    if search.gems.refresh_infused():  # (the Infused factor in the finished state, as finalize_task: SEARCH28)
        search.weigh_uptimes()


# (SEARCH35; SEARCHB1's G0, the manager 13:00 21 Nov: "Score references within the search's own budget, or show that
# reading beside the raw one") The game limits a reference can break under the search's scoring that this reading
# fixes: the level's passive points and Spirit. The others (attribute requirements, skill costs) stay in its "short".
LEGAL_LIMITS = ("Passive points over the level's budget", "Spirit")


def legal_reference(search) -> dict | None:
    """The fair reference made legal the way the search keeps its own builds legal, then scored again: passives over
    the level's points trimmed (tree.trim_to_budget: the weakest branches per point, the search's own trim), then while
    Spirit is short the non-main skill group whose switching off loses least (among those that free Spirit) is switched
    off. None when the reference breaks neither limit. Shown beside the raw fair reading; the verdict is unchanged."""
    from builder.search.objective import number

    build = search.build
    broken = [label for label, _, hard in build.objective.deficits(build.stats) if hard and label in LEGAL_LIMITS]
    if not broken:
        return None
    changes = []
    if trimmed := search.tree.trim_to_budget():
        changes.append(f"{trimmed} passive(s) over the level's points removed (the weakest branches)")
    main = build.main_group()
    for _ in range(len(build.groups())):
        if not any(label == "Spirit" for label, _, hard in build.objective.deficits(build.stats) if hard):
            break
        spirit = number(build.stats.get("SpiritUnreserved"))
        options = []
        for group in build.groups():
            if not group["enabled"] or (main and group["index"] == main["index"]) or group.get("fromItem"):
                continue
            build.set_group(index=group["index"], enabled=False)
            freed, score = number(build.stats.get("SpiritUnreserved")), build.score
            build.set_group(index=group["index"], enabled=True)
            if freed > spirit:
                options.append(((freed >= 0, score), group))
        if not options:
            break
        _, group = max(options, key=lambda o: o[0])
        build.set_group(index=group["index"], enabled=False)
        changes.append(f"{group.get('label') or ' + '.join(g['name'] for g in group['gems'][:1])} switched off (Spirit)")
    _score_finished(search)
    return {"broken": broken, "changes": changes, "dps": build.objective.dps(build.stats),
            "short": [d[0] for d in build.objective.deficits(build.stats)]}


def fair_floor_stats(build) -> dict:
    """FLOOR_STATS as the search's floors read them (objective.deficits): the worse of the build as scored and the build
    with its part-time effects off (objective.floor_deltas), so a reference meets floors taken from them (the manager's
    ruling, 18 Nov 06:25, from MECH87: floors read from PoB before our models left 8 of 9 references short of their own
    Physical max hit after train 76)."""
    from builder.search.objective import number

    stats = build.stats
    out = {}
    for stat in FLOOR_STATS:
        value = number(stats.get(stat))
        for deltas in getattr(build.objective, "floor_deltas", None) or []:
            if stat in deltas:
                value = min(value, value + number(deltas[stat]))
        out[stat] = value
    return out


def verdict(dps: float, feasible: bool, toggled: float, fair: float, author_toggles: bool = False) -> dict:
    """A row's verdict fields: PASS needs every floor met and DPS at least the verdict's reference, the fair one
    (fair_reference) unless author_toggles; reference_dps / ratio name the verdict's reference, and both are kept."""
    reference = toggled if author_toggles else fair
    return {"reference_dps": reference, "ratio": dps / reference if reference else 0.0,
            "verdict": "toggled" if author_toggles else "fair", "passed": feasible and dps >= reference,
            "reference_dps_toggled": toggled, "ratio_toggled": dps / toggled if toggled else 0.0}


DEFAULT_FLOOR_LABELS = ("Movement speed (% increased)", "Survives the boss's ")


def default_floors_note(short: list[str]) -> dict:
    """(SEARCH38, the manager's 05:15 23 Nov) THE USER's default floors (25% movement speed, survive the boss's hits)
    against a reference. Every gate request carries them (Floors' defaults), and the search's builds are held to them,
    but a reference is a finished build: its DPS is read as it stands. Which it misses, and what that does to the ratio."""
    missed = [label for label in short if label.startswith(DEFAULT_FLOOR_LABELS)]
    note = ("the reference meets the default floors: the ratio compares like with like" if not missed else
            "the reference misses " + ", ".join(missed) + " while the search's build is held to them: the ratio "
            "understates the search's build by whatever those floors cost it")
    return {"met": not missed, "missed": missed, "note": note}


def code_root() -> str:
    """(SEARCH59; AUDIT56 A56-6 (a)) The folder this run's builder package was imported from, for the log header. A gate
    whose header names another folder than its own ran that folder's code (void for any verdict, LANE_RULES 3 Dec)."""
    import builder
    return str(Path(builder.__file__).resolve().parent)


def commit() -> str | None:
    """The checkout's commit, so gate_median.py can group a set of runs."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


# (SEARCH63; PERF27's (2a), the manager's OK 5 Dec 13:38) POE2T10130 waited 8 h for its place, then died of MemoryError
# scoring its reference while another project's run grew to 29 GB beside it. Out of memory there, the gate waits until
# the PC has MEMORY_FREE_GB free (at most MEMORY_WAIT_S) and scores that reference again ONCE, on new engines; a second
# failure ends the run with OUT_OF_MEMORY_EXIT and an 'out of PC memory' line a chain can rebook under a new id.
MEMORY_FREE_GB = float(os.environ.get("POE2_GATE_MEMORY_FREE_GB", "6"))
MEMORY_WAIT_S = 600.0
OUT_OF_MEMORY_EXIT = 75


def out_of_memory(error: BaseException) -> bool:
    """Did this call fail because the PC ran out of memory (Python's MemoryError, or a PoB / Lua error saying so: replay.py's
    MEMORY_WORDS), not because of the build?"""
    from builder.pob.replay import MEMORY_WORDS

    return isinstance(error, MemoryError) or any(word in str(error) for word in MEMORY_WORDS)


def free_memory_gb() -> float | None:
    """The PC's free physical memory in GB (GlobalMemoryStatusEx's ullAvailPhys); None where it can't be read."""
    if os.name != "nt":
        return None
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64)]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.ullAvailPhys / 2**30


def wait_for_memory(need_gb: float = MEMORY_FREE_GB, limit_s: float = MEMORY_WAIT_S, free=free_memory_gb,
                    sleep=time.sleep, clock=time.monotonic, step_s: float = 15.0) -> tuple[bool, float | None, float]:
    """Wait until `need_gb` is free or `limit_s` has passed: (reached, the last free reading, seconds waited). A PC whose
    free memory can't be read is waited on for nothing (reached False after no wait)."""
    started = clock()
    while True:
        now_free = free()
        waited = clock() - started
        if now_free is None:
            return False, None, waited
        if now_free >= need_gb:
            return True, now_free, waited
        if waited >= limit_s:
            return False, now_free, waited
        sleep(min(step_s, max(limit_s - waited, 0.0)))


def retry_on_memory(score, name: str, renew, wait=wait_for_memory):
    """score() (one reference's scoring); out of memory, wait for room (wait_for_memory), renew() the engines and score()
    once more; out of memory again: the 'out of PC memory' line and exit OUT_OF_MEMORY_EXIT. Any other error is raised."""
    try:
        return score()
    except Exception as error:  # (MemoryError is an Exception)
        if not out_of_memory(error):
            raise
        first = error
    reached, now_free, waited = wait()
    print(f"{name}: ran out of memory scoring the reference ({str(first)[:200]!r}); waited {waited:,.0f} s for "
          f"{MEMORY_FREE_GB:g} GB free (" + (f"{now_free:,.1f} GB free now" if now_free is not None else "free memory unreadable")
          + ("" if reached else ", not reached") + "): scoring it once more on new engines", flush=True)
    renew()
    try:
        return score()
    except Exception as error:
        if not out_of_memory(error):
            raise
        print(f"{name}: out of PC memory: the reference failed twice for memory ({str(error)[:200]!r}); the gate stops "
              f"(exit {OUT_OF_MEMORY_EXIT}); rebook it under a new id", flush=True)
        raise SystemExit(OUT_OF_MEMORY_EXIT) from error


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--seconds", type=float, default=600)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--events", help="append the run's events (all but progress) to this JSONL file")
    parser.add_argument("--cpu", action="store_true",
                        help="compare code, not PC load: --seconds is each worker's processor time (Run's cpu_clock, "
                             "SEARCH19); the wall time grows on a busy PC. Every row reports its evaluations either way")
    parser.add_argument("--work", action="store_true",
                        help="a reproducible gate (SPEED2): --seconds counts fixed costs per engine call (inner.WorkClock), "
                             "so the same seed and code do the same work on any PC load; implies --cpu")
    parser.add_argument("--seed-base", type=int, default=None,
                        help="take draw set N (SEARCH20): every task seed moves by run.SEED_STRIDE x N, and the run "
                             "and its workers hash strings with PYTHONHASHSEED=N, so the same N on two commits takes "
                             "the same draws on the Python side; gate_median.py reads a set of such runs")
    parser.add_argument("--author-toggles", action="store_true",
                        help="give the PASS / FAIL verdict against each reference as scored with its author's own PoB "
                             "config (the gate's verdict before 15 Nov), not against the fair reference (fair_reference: "
                             "scored as the search scores its own builds); both ratios are printed and saved either way")
    parser.add_argument("--fair", action="store_true", help="(the default since 15 Nov: accepted, does nothing)")
    parser.add_argument("--league", default=None,
                        help="price on this league (default: the configured one, builder.data.prices.configured_league; "
                             "before 18 Nov the default was poe.ninja's first listed league and the only price cache 'Forbidden Rites')")
    args = parser.parse_args()
    if args.work:
        args.cpu = True
        os.environ["POE2_SEARCH_WORK_CLOCK"] = "1"  # (read by the workers when they start)
    if args.seed_base is not None and os.environ.get("PYTHONHASHSEED") != str(args.seed_base):
        # (Python fixes its string hashing at start-up: run again with the hash seed set; the workers inherit it)
        env = {**os.environ, "PYTHONHASHSEED": str(args.seed_base)}
        sys.exit(subprocess.run([sys.executable, *sys.argv], env=env).returncode)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    prices = PriceFeed().table(args.league, refresh=False)
    print(f"priced on: {prices.league}" + "".join(f"; {w}" for w in prices.warnings))
    print(f"builder from {code_root()}; commit {commit()}", flush=True)  # (SEARCH59; AUDIT56 A56-6 (a))
    files = sorted(p for p in REFERENCE_DIR.glob("*.txt") if not args.names or any(f in p.stem for f in args.names))
    from builder.search.inner import apply_passive_corrections

    references = []
    engines: dict = {"own": None, "fair": None}

    def fresh_engines() -> None:
        """New engines (at the start, and for the one retry after running out of memory: the failed call may have left
        PoB part-way, as replay.py's _tainted says)."""
        for key in ("own", "fair"):
            if engines[key] is not None:
                try:
                    engines[key].close()
                except Exception:  # (an engine that ran out of memory may not close cleanly: it goes either way)
                    pass
        engines["own"], engines["fair"] = PobEngine(), None

    def score_reference(path: Path, xml: str) -> tuple | None:
        """One reference read and scored (its own config, then the fair way twice): its row, or None when it's skipped."""
        engine, fair_engine = engines["own"], engines["fair"]
        engine.call("loadXml", xml=xml)
        if bosses is not None:  # (bridge resetConfig writes the same preset into every build the search makes)
            engine.call("setConfig", vars=boss_vars())
        facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
        tree_keystones = set(GameData().keystones)  # an item-granted keystone can't be required
        keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree_keystones)
        request = reference_request(path.stem, facts, keystones)
        # (SEARCH63) the ledger's passive corrections on this engine's tree before anything is read from it: they stay
        # on the tree once put there (the bridge's applyPassiveCorrections), so without this the first reference of a
        # tree version read its facts / floors without them and every later one with them
        if (corrected := apply_passive_corrections(engine, Context(make_payload(request)))) and corrected.get("applied"):
            facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
            request = reference_request(path.stem, facts, keystones)
        # The reference is measured exactly as the optimizer measures its own builds, assumptions included
        reference_dps = own_config_dps(engine, request)
        main_group, main_active, saved_main = None, None, main_skill(facts)
        if reference_dps <= 0:  # (SEARCH46, Q3: a paste's saved main group may be a buff / aura / meta skill)
            main_group, tried = damage_main_group(engine, path.stem, keystones)
            main_active = next((r.get("active") for r in tried if r.get("chosen")), None)  # (SEARCH73)
            if main_group is None:
                print(f"{path.stem}: skipped, PoB gives its main skill ({saved_main}) no damage, nor any other group")
                return None
            facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
            request = reference_request(path.stem, facts, keystones)
            reference_dps = own_config_dps(engine, request)
            print(f"{path.stem}: its saved main skill ({saved_main}) deals no damage by our scoring: scored on "
                  f"{main_skill(facts)} (group {main_group}, the most DPS of its groups: "
                  + ", ".join(f"{r['skill']} {r['dps']:,.0f}" for r in tried) + ")", flush=True)
        # (its own engine: the search's settle installs assumptions and play choices in the engine it scores in, which
        # must not reach the next reference's own-config score)
        engines["fair"] = fair_engine = engines["fair"] or PobEngine()
        fair = fair_reference(fair_engine, xml, request, main_group=main_group, main_active=main_active)
        # (the manager's 06:25 ruling, 18 Nov: the floors from the same scoring the search uses; scored again under them,
        # so the reference meets its own floors and its DPS is read with those floors' weights)
        pob_floors = request.floors.model_dump(mode="json", exclude_none=True)
        request = reference_request(path.stem, facts, keystones, fair["floor_stats"])
        fair = fair_reference(fair_engine, xml, request, legal=True, main_group=main_group, main_active=main_active)
        fair["pob_floors"] = pob_floors
        if fair["dps"] <= 0 and not args.author_toggles:
            print(f"{path.stem}: skipped, its main skill scores no damage the search's way")
            return None
        print(f"{path.stem}: reference {reference_dps:,.0f} with its own PoB config, {fair['dps']:,.0f} scored as the "
              f"search scores its builds (x{fair['dps'] / reference_dps:.2f}); "
              + ("all floors met" if not fair["short"] else "reads short: " + ", ".join(fair["short"]))
              + (f"; {fair['credited_points']} passive point(s) beyond its budget credited (the Martyr of the First "
                 "Edict / Olroth's Boon)" if fair.get("credited_points") else "")
              + (f"; UNSETTLED: its part-time uptimes weighed again at rest read {drift['rest']:,.0f} (factor "
                 f"{drift['factor']:.4f} -> {drift['rest_factor']:.4f}, {drift['settles']} settles)"
                 if (drift := fair.get("uptime_drift") or {}).get("flagged") else ""), flush=True)
        if legal := fair.get("legal"):
            print(f"{path.stem}: the fair reference breaks the game's limits ({', '.join(legal['broken'])}): made legal "
                  f"({'; '.join(legal['changes']) or 'nothing the search could change'}) it reads {legal['dps']:,.0f} "
                  f"(x{legal['dps'] / fair['dps'] if fair['dps'] else 0:.2f} of the raw fair reading)"
                  + ("; short: " + ", ".join(legal["short"]) if legal["short"] else ""), flush=True)
        print(f"{path.stem}: default floors: {default_floors_note(fair['short'])['note']}", flush=True)
        print(f"{path.stem}: floors from the fair scoring {request.floors.model_dump(mode='json', exclude_none=True)}; "
              f"PoB's own (before our models) were {fair['pob_floors']}", flush=True)
        # (SEARCH68) the main-skill reading goes with the reference: the rows below run outside this function (since
        # the memory retry wrapped it), where saved_main / main_group don't exist (POE2T12214 / 12217 / 12227: NameError)
        fair["reference_main"] = {"skill": reference_central(request), "saved": saved_main, "group": main_group,
                                  "active": main_active}
        return (path.stem, request, reference_dps, fair)

    fresh_engines()
    for path in files:
        try:
            xml = codes.decode(path.read_text(encoding="utf-8").strip())
        except Exception:
            continue
        # (SEARCH63; PERF27 (2a), the manager's OK 5 Dec 13:38) out of PC memory while scoring a reference: wait for room
        # and score it again once, on new engines, instead of losing the place the run waited for
        found = retry_on_memory(lambda: score_reference(path, xml), path.stem, fresh_engines)
        if found is not None:
            references.append(found)
    engines.clear()

    rows = []
    for name, request, reference_dps, fair in references:
        on_event = None
        if args.events:
            def on_event(event: dict, name: str = name) -> None:
                if event["kind"] != "progress":
                    with open(args.events, "a", encoding="utf-8") as log:
                        log.write(json.dumps({"build": name, **event}) + "\n")
        result = optimize(request, prices=prices, workers=args.workers, seconds=args.seconds, on_event=on_event,
                          cpu_clock=args.cpu, seed_base=args.seed_base or 0)
        dps = (result.get("dps") or {}).get("full", 0.0)
        if args.work:  # (a reproducibility run: a task that failed changes what the run did, so say it)
            for note in result.get("notes") or []:
                if "failed" in note:
                    print("run note:", note, flush=True)
        failing = [c["label"] for c in result.get("checks", []) if c["ok"] is False]
        judged = verdict(dps, bool(result.get("feasible")), reference_dps, fair["dps"], args.author_toggles)
        # (SEARCHB26; the manager 10 Dec 20:07) a pool short of the engines asked did less work than the arm it's compared
        # with (17053 / 17055: 1 of 3 beside another gate run): no verdict, the row says VOID and why
        void = short_pool(result)
        if void:
            judged["passed"] = None
        passed = judged["passed"]
        rare_check = legality.check_gear(result.get("gear"))
        rows.append({"name": name, "skeleton": result.get("label"), "dps": dps, **judged,
                     "feasible": result.get("feasible"), "failing": failing,
                     # (SEARCH66: JEWEL15's 0372 read feasible False with no failing check; the run's reasons say why)
                     "reasons": result.get("reasons"), "request": request.model_dump(mode="json"), "code": result.get("code"),
                     "play_guide": result.get("play_guide"), "evaluations": result.get("evaluations"),
                     "wall_seconds": result.get("wall_seconds"), "workers": result.get("workers"),
                     "workers_asked": result.get("workers_asked"), "void": void,
                     "checks": result.get("checks"), "reapply_drift": result.get("reapply_drift"),
                     "open_sockets": result.get("open_sockets"), "final_regrow": result.get("final_regrow"),  # (each floor's row: the sustain and recovery rows' delivered values)
                     "illegal_rares": rare_check["illegal_rares"], "rare_findings": rare_check["findings"]})
        rows[-1].update({"reference_dps_fair": fair["dps"], "ratio_fair": dps / fair["dps"] if fair["dps"] else None,
                         "reference_fair_short": fair["short"], "reference_fair_conditions": fair["conditions"],
                         "floors_from": "fair", "reference_pob_floors": fair["pob_floors"],
                         "reference_default_floors": default_floors_note(fair["short"]),
                         "reference_credited_points": fair.get("credited_points", 0),
                         "reference_uptime_drift": fair.get("uptime_drift"),  # (SEARCH55: inner.uptime_drift)
                         "reference_main": fair.get("reference_main")})
        if legal := fair.get("legal"):  # (SEARCH35: the reference within the search's own limits, beside the raw one)
            rows[-1].update({"reference_dps_legal": legal["dps"], "ratio_legal": dps / legal["dps"] if legal["dps"] else None,
                             "reference_legal_broken": legal["broken"], "reference_legal_changes": legal["changes"],
                             "reference_legal_short": legal["short"]})
        print(f"[{'VOID: ' + void if void else 'PASS' if passed else 'FAIL'}] {name} {result.get('label')}: {dps:,.0f} vs the reference scored the "
              f"search's way {fair['dps']:,.0f} (x{dps / fair['dps'] if fair['dps'] else 0:.2f}) and with its author's "
              f"toggles {reference_dps:,.0f} (x{dps / reference_dps:.2f}); verdict on the "
              + ("toggled" if args.author_toggles else "fair") + " one; "
              + (f"the reference made legal {fair['legal']['dps']:,.0f} (x{dps / fair['legal']['dps']:.2f}; it breaks "
                 f"{', '.join(fair['legal']['broken'])} raw); " if (fair.get("legal") or {}).get("dps") else "")
              + ("all floors met" if result.get("feasible") else "short: " + ", ".join(failing))
              + ("; UNSETTLED: re-settled " + ", ".join(f"{d:,.0f}" for d in result["reapply_drift"]["after"])
                 + (f", scored fresh {result['reapply_drift'].get('fresh') or 0:,.0f}"
                    if result["reapply_drift"].get("fresh") is not None else ", not scored fresh (SEARCH65's FINALIZE_CLOCK)")
                 if (result.get("reapply_drift") or {}).get("flagged") else "")
              + "".join(f"; OPEN SOCKETS: {o['skill']} {o['open']} ({' / '.join(o['reasons'])[:160]})"
                        for o in result.get("open_sockets") or [] if o["kind"] != "side")
              + (f"; {n} side-group open sockets" if (n := sum(o["open"] for o in result.get("open_sockets") or []
                                                            if o["kind"] == "side")) else "")
              + (f"; final regrow kept {', '.join(r['clear'] for r in kept)}" if (kept := [
                  r for r in result.get("final_regrow") or [] if r["kept"]]) else
                 ("; final regrow kept nothing" if result.get("final_regrow") else ""))
              + f"; illegal rares: {rare_check['illegal_rares']}"
              + f"; {result.get('evaluations', 0):,} evaluations, {result.get('wall_seconds', 0):,.0f} s wall"
              + (" (work clock)" if args.work else " (processor-time clock)" if args.cpu else ""), flush=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULT_DIR / f"gate4-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"seconds": args.seconds, "cpu_clock": args.cpu, "work_clock": args.work, "seed_base": args.seed_base,
                               "hash_seed": os.environ.get("PYTHONHASHSEED"), "commit": commit(), "boss": BOSS, "verdict": "toggled" if args.author_toggles else "fair",
                               "priced_on": prices.league, "price_warnings": prices.warnings, "rows": rows}, indent=1), encoding="utf-8")
    voids = sum(bool(r["void"]) for r in rows)
    print(f"gate 4: {sum(bool(r['passed']) for r in rows)}/{len(rows)} pass"
          + (f"; VOID {voids} (short pool: no verdict; run again on a full pool)" if voids else "") + "; illegal rares: "
          f"{sum(r['illegal_rares'] for r in rows)}; wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
