"""The inner loop (PLAN.md §5.2), run inside a worker process next to its engine: one skeleton,
block coordinate ascent over gems, gear, ascendancy, tree, attributes, conditions, condition
sources and persistent skills, then kicks (iterated local search) until the time is up.

Worker tasks (called through EnginePool.run_tasks):
- `optimize_task`: start a skeleton from scratch, or continue from a saved state
- `screen_task`: quick main-skill DPS for many skills, to shortlist when no main skill is given
- `finalize_task`: Full DPS polish, final facts, PoB code, and a reload check of that code
"""

from __future__ import annotations

import contextlib
import copy
import functools
import itertools
import math
import os
import random
import re
import time
from dataclasses import replace
from typing import Any, Callable

from builder import clock
from builder.ledger.coverage import build_blind_spots
from builder.ledger.parse_audit import GATED_FIELDS
from builder.pob import codes
from builder.request.constraints import FACT_FIELDS, meta_socketed
from builder.request.schema import WeaponSwap, weapon_set_points
from builder.search.assumptions import MANA_CAP_TAG, Assumptions, fold_granted_twins, press_places, pressed_group, publish_cost_cut
from builder.search.conditions import (
    LOW_LIFE_LINE, LOW_LIFE_SHARE, MELEE_DISTANCE, STATIONARY_LINE, UPTIME, Conditions, distance_candidates,
    moving_candidates, natural_distance, nova_reach, nova_stand, scored_boss, slash_reach, around_places,
    sprint_stance,
)
from builder.search.context import GEM_LEVEL, GEM_QUALITY, Context, ItemOption, context_for, gem_group_limit
from builder.search.gear import CHARM_SLOTS, Gear, SlotSpec, extra_ring_passive, is_flask_slot, owned_option
from builder.search import gear as gear_module  # (SEARCHB18 hook: with_extra_gear_pass, when SEARCH-B's gear.py has it)
from builder.search import complements, granted_sources, import10, lived_hits, minion_counts
from builder.search import squire_gear  # (SQUIRE2: what your Squire wears)
from builder.search import turn_plan  # (U330 A: the time asked, shared out before the search)
from builder.search import coarse_fill  # (SEARCHB34: the coarse pass first, then the fine pass)
from builder.search import both_halves  # (MISSING6, U104: a balanced search's boss side and map side)
from builder.search import pasted_items  # (SEEDFIX1: the ledger's item corrections on a pasted code)
from builder.search import persist_press  # (MECHR59: a Banner group's placing effect)
from builder.search.missing2 import eclipse_round, granted_minions  # (MISSING2 U14, U5)
from builder.search import press_charge  # (MECHR59: who charges a pressed skill's time)
from builder.search.gems import META_LABEL, PERSISTENT_LABEL, Gems
from builder.search.jewels import Jewels
from builder.search import jewels as jewels_module  # (JEWEL10: the last task's jewel round)
from builder.search.rares import socket_count, unique_text, with_runes  # (SEARCHD3: required augments)
from builder.search.context import SUPPORT_SLOTS  # (SEARCHD3: required mechanics)

# (SEARCHD3) how far (passive points) the tree may go for a socket to hold a required unique Jewel when none is allocated: a
# search reach, not a game number (jewels.SOCKET_REACH, 4, is the score-driven socket trial's)
REQUIRED_SOCKET_REACH = 40
MECHANIC_TRIALS = 6  # (SEARCHD3) supports / active skills tried for a required mechanic (a search budget)
from builder.search import flasks, play_guide, side_engines
from builder.search import advice  # (ADVICE1: the named-main rule-breaker watch)
from builder.search import gems as gems_module
from builder.search import lowlife_bundle
from builder.search.models import (BYPASS_CUT, CONSUME_FIRST, GLORY_FROM_LIFE, GLORY_MAIN_ONLY, GLORY_SKILLS, MARK_CARRIERS, MODEL_FIELDS, PRESS_CHOICES, press_choices as _press_choices,
                                   press_use_rate)
from builder.search.models import DEMISE_TIE, TOTEM_CHARGE_COST, buff_wait, entry_count, press_action
# (SEARCHB38, REFBUILD1's POE2T35207 on a private build, an OVERCOUNT of a quarter or so: walking while using skills is one PoB box
# (conditionMoving) for the whole build, so Tear Through Reality, which has no UsableWhileMoving type and no
# can_perform_skill_while_moving, got THE USER's tree's "Attack Damage / Accuracy while moving". With the walking choice
# made, each Full DPS entry of a skill that can't be used while moving and isn't triggered is read standing
# (Search.walk_held). POE2_WALK_PER_SKILL=0: before (the box for every skill).
WALK_PER_SKILL = os.environ.get("POE2_WALK_PER_SKILL", "1") != "0"
from builder.search.models import PARRY_PLAY as PARRY_PLAY_KEY  # (MECHR26)
from builder.search.models import press_group_key, press_group_split, press_label  # (MECHR47)
from builder.search.models import form_rows  # (MECHR59: FORM_STINT's note)


def press_choices(build) -> dict:
    """(ROLES3: models.PRESS_RATE_FIT) the search's chosen press rates as chosen: the press round, its saves and the
    delivered play read and write these, so the Mana fit models.press_choices applies for the readers never compounds."""
    return _press_choices(build, raw=True)


from builder.search.objective import (
    CLEAR_FIELDS, COST_WARNINGS, DARKNESS_FIELDS, GEM_GROUPS_POB, NEGATED_BOX_LINES, RECOVERY_INPUTS, SKILL_SLOTS,
    SKILL_SLOTS_POB, SUSTAIN_FIELDS,
    Objective,
    main_dps, negated_boxes,
    number, per_second, shortfall,
    with_boss_recovery,
    with_life_es,
)
from builder.search.skeletons import NoMainSkill, Skeleton, offhand_non_unique, offhand_types, seed_skeletons, slot_bases, free_main_skills, swap_skills, usable_with, weapon_archetypes  # (SYNERGY3: SWAP_COMPLEMENTS)
from builder.search.sources import Sources
from builder.search.state import EPSILON, Build, OutOfTime, _carry_copy, held_passive_ids, model_valued_supports, note_settle, note_trial, quiet_build, settle_price, trial_price, tries_end, unstopped
from builder.search.tree import Tree
from builder.search import tree as tree_module  # (SEARCHB35: MANA_FIRST_REJUDGE)
from builder.search.usage import ANCESTRAL_BOND, Usage
from builder.search import unfinished  # (SEARCHD1 hook: the "Not finished" record)
from builder.search import usable_gems  # (SEARCHB46 row 6: a skill the build can't use never counts)
from builder.search import play_state  # (SEARCHB44: the delivered play, carried in the code)
from builder.search import stage_log  # (U330: where a search's time goes; OFF)
from builder.search import share_finds  # (U330 G: the engines of one setup share what they find; OFF)
from builder.search import fine_turns  # (U330 C: the improving rounds' steps take turns; OFF)
from builder.search import quick_turn  # (U330 B: every part of a build filled once, quickly; OFF)
from builder.search import turn_notes  # (U330 F: the result names what got only the quick turn; OFF)
from builder.search import probe_drop  # (U330 E: a setup that isn't ready at half its probe gives its place away; OFF)
from builder.search import quest_choices  # (SEARCHB48: a pasted code's campaign rewards stay as they are)
from builder.search import required_items  # (SEARCHD3: required items before the skeleton's weapons)

KICK_TREE_POINTS = (6, 16)
SWEEP_EVERY = 3
# A full gear round on a build that has gear gets this share of the time left, and the next full round goes on from the
# slot it stopped at: on gate 4's 2b75b one full round took a whole 240 s focus task (all of round 2), so no support,
# tree or jewel step ran there (POE2T202). A fresh build's first round (nothing equipped) has no cap: without it the
# build has no DPS to search from
GEAR_SHARE = 0.4
# M1 (SEARCH_PLAN.md): a line carries its block pass across tasks (state "line"): the line's pass count, the step its
# last task stopped at, and whether that pass sweeps. Without it every task started a new pass with the full gear sweep
# (half of a 235 s focus task on 2b75b) and no task got past one pass (M0: passes_done 0 in all 15 tasks of POE2T730).
# POE2_SEARCH_M1=0 turns it off for an A/B run
PERSIST_LINES = os.environ.get("POE2_SEARCH_M1", "1") != "0"
# M2 (SEARCH_PLAN.md, method C): once per line, from the line's second pass on (its gear swept once), the passive tree is
# cleared (required passives stay) and regrown against the gear and supports it has now; kept only if the build scores
# higher. Why: the tree grows into its free points in the line's first pass, when the gear is half-chosen (2b75b: 1-86K
# DPS), and stayed frozen after that (tree time 0 s in 103 of 105 round-3 tasks, SEARCH_PLAN.md §2.2).
# POE2_SEARCH_M2=0 turns it off for an A/B run
TREE_REBUILD = os.environ.get("POE2_SEARCH_M2", "1") != "0"
TREE_REBUILD_MIN = 60.0  # seconds a task must have left to try it (a rebuild cut short only loses; finalize never has it)
TREE_REBUILD_SHARE = 0.4  # of the task's time left that the regrow may take
# The press rates the search offers a side skill with no cooldown, no duration and nothing else setting its use (MECH55;
# THE USER, 12 Nov, card: "Search picks the rate"): uses per second, 0 first (ties keep the lower rate). A choice adds no
# button (the skill is already one, within the cap) and its time is charged against the main skill (press_model's busy
# share in Full DPS, Objective.press_busy otherwise). Search.press_round; POE2_SEARCH_PRESS=0 turns the round off.
PRESS_RATES = (0.0, 0.25, 0.5, 1.0, 2.0)
# (SEARCH45, MECHB74's spec for SEARCH; MECH117's POE2T6776: b16 read x0.9979 with +8% Skill Effect Duration, because its
# kept-up duration side skills were pressed LESS when their duration rose, though each press pays beyond keeping it up:
# THE USER's 12 Nov rule, the search picks a side skill's press rate where nothing limits it) a side skill whose use a
# duration sets and no cooldown is offered to the press round too. Its trials start at once per its duration (the floor:
# kept up as before, its "without it" reading), then the PRESS_RATES above it, and the rate it holds now; a rate above the
# floor is kept only when it beats the floor and the skill switched off, and then it is stored as an ABSOLUTE rate (a
# later what-if that lengthens the duration keeps the presses: models.duration_press_rate counts a chosen rate above the
# floor). At the floor the skill goes back to upkeep_round (charged once per its duration, its off check). A totem is left
# to upkeep_round (placed once per its totem duration). POE2_SEARCH_DURATION_PRESS=0 turns it off.
DURATION_PRESS = os.environ.get("POE2_SEARCH_DURATION_PRESS", "1") != "0"


@functools.cache
def code_version() -> dict:
    """(SEARCHB30) The builder's git commit and whether builder/ has uncommitted changes, read once a process (git with
    no window). {"commit": None, ...} when git can't tell."""
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    flags = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    out = {"commit": None, "dirty": None}
    try:
        out["commit"] = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], cwd=root, capture_output=True,
                                       text=True, timeout=10, **flags).stdout.strip() or None
        status = subprocess.run(["git", "status", "--porcelain", "--", "builder"], cwd=root, capture_output=True,
                                text=True, timeout=10, **flags)
        out["dirty"] = bool(status.stdout.strip()) if status.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def made_with() -> dict:
    """(SEARCHB30; the manager 12 Dec 10:26, THE USER reloads saved results) What made a result: the code version (git
    commit, uncommitted changes), the rules (builder.rules10: "1.0" / "0.5"), the passive tree (1_0 when
    tree10.wanted(), else PoB's own default; the tree POE2_TREE stands for, unset = the live one), the game data build (the newest game tables
    folder the ledger reads, coverage.game_tables_dir) and PoB's data (PoB's pinned commit; the 1.0 data overlay when
    active: its folder, stamp and game build). A reload whose code or data differ can say the result was made by an
    older version (POE2T21043-21045: 11 Dec results reloaded at 0 DPS under a newer Mana model). Each part is None
    when it can't be read: never fails a result."""
    from builder import rules10
    from builder.pob import data10, tree10

    out: dict = {**code_version()}
    try:
        out["rules"] = "1.0" if rules10.on() else "0.5"
    except Exception:  # noqa: BLE001 (a stamp must never fail a result)
        out["rules"] = None
    try:
        from builder.data import tree_switch

        out["tree"], out["tree_switch"] = ("1_0" if tree10.wanted() else "PoB default"), tree_switch()
    except Exception:  # noqa: BLE001
        out["tree"] = out["tree_switch"] = None
    try:
        from builder.ledger.coverage import game_tables_dir

        folder = game_tables_dir()
        out["game_data"] = folder.parent.name if folder is not None else None  # (data/game-<build>/tables)
    except Exception:  # noqa: BLE001
        out["game_data"] = None
    try:
        from builder.data import pin

        overlay = data10.overlay_dir() if data10.active() else None
        out["pob_data"] = {"pob_commit": (pin().get("commit") or "")[:10] or None, "overlay": overlay is not None,
                           "overlay_folder": overlay.name if overlay is not None else None,
                           "overlay_stamp": data10.stamp() if overlay is not None else None,
                           "overlay_game_build": (data10.manifest(overlay).get("game_build") if overlay is not None
                                                  else None)}
    except Exception:  # noqa: BLE001
        out["pob_data"] = None
    return out


def empty_slot_reasons(gear) -> dict[str, str]:
    """(SEARCH71; SEARCHB30) {slot: why it is left empty} for the result's "empty_slots" (run.py says each as a WARNING):
    the gear slots Gear.fill_empty / bare_fill couldn't fill (empty_left) and the flask / charm slots Gear.flask_fill
    couldn't (flask_left). Before, only empty_left was read: POE2T21031's Flask 2 was empty with no reason given."""
    return {**(getattr(gear, "empty_left", None) or {}), **(getattr(gear, "flask_left", None) or {})}


# (SEARCHB33 row 2; the manager 18 Dec: MECHR36 / 37 made a totem's re-placing rate "a rate the search chooses", which
# feeds "if you've summoned a Totem Recently" / "when you summon a Totem" lines) A side totem with no skill duration was
# already a press-round candidate, but priced wrong: (a) each chosen placement was charged 1 / its row's speed, the
# TOTEM's own use time (Ancestral Warrior Totem, POE2T32712's row: 1.04 s), not the player's TotemPlacementTime (0.66 s:
# an UNDERCOUNT of what re-placing pays); (b) its trials started at 0, a state that pays no placement time while the
# models still place it once per its Totem Duration (conditions' no-choice fallback, upkeep_round after the round), so
# every re-placing rate paid that floor's time on top. Now (TOTEM_PRESS) a totem row's floor is once per its Totem
# Duration (its trials start there, as a duration skill's: a rate above it is kept only if it beats the floor and the
# totem switched off; at the floor it goes back to upkeep_round), and press_sync charges each chosen placement its
# TotemPlacementTime. Placements a second stay at most the row's speed (models.press_use_rate's ceiling, every reader
# alike). A totem row WITH a skill duration stays out of the round (press_candidates; models.press_use_rate would read
# its duration's instance limit). POE2_SEARCH_TOTEM_PRESS=0: as before.
TOTEM_PRESS = os.environ.get("POE2_SEARCH_TOTEM_PRESS", "1") != "0"
# (MECHR45 row 1, an UNDERCOUNT; MECHR44's POE2T34728: "25% increased Attack and Cast Speed if you've summoned a Totem
# Recently" on a Shockwave Totem main, PoB +25%, the models +5.6%) The totem MAIN was never a press candidate
# (press_candidates skips the main group), so its placements were once per its Totem Duration (16 s: a placement within
# 4 s 25% of the fight, conditions.totem_main_recently_counter takes the rest back off), whatever lines the build holds.
# A player who takes a "summoned a Totem" line re-places the totem to feed it (THE USER's 11 Nov rule: a play strategy
# the search picks). Now, where the build holds such a line (TOTEM_PLACED_LINE) and the main group's
# totem row has no cooldown and no skill duration, totem_main_round tries re-placing it TOTEM_MAIN_RATES a second (above
# the once-per-Totem-Duration floor, at most its row's speed, as every press) for real, each settled to rest; the best
# score is kept, ties (DEMISE_TIE) to the floor. The choice is a press choice under the row's name (models.press_choice
# matches the row), so every reader of the main's placements reads it: conditions.event_rates (SummonsTotem: the
# Recently box / counter, "when you summon a Totem" lines), models.totem_deaths (Soul Mantle, Tawhoa's, the player's
# placing time through the ledger: Assumptions.main_totem_placing) and the Mana cap's placements (Assumptions.mana_cap:
# the placer's cost each placement). Not counted: a re-placed totem's lost attack timing (its slam restarts; MEDIUM-LOW,
# no source gives it). POE2_TOTEM_MAIN_ROUND=0: no round (once per Totem Duration, as before).
TOTEM_MAIN_ROUND = os.environ.get("POE2_TOTEM_MAIN_ROUND", "1") != "0"
TOTEM_MAIN_RATES = (0.25, 0.5)  # placements a second tried: once per Recently's 4 s, and twice as often
# The lines that read a placement (conditions.EVENT_WORDS' SummonsTotem also matches "+1 to maximum number of Summoned
# Totems", which reads none): "if you've summoned a Totem Recently" and "when / on (you) summon(ing) / place a Totem"
TOTEM_PLACED_LINE = re.compile(r"\b(?:if you'?ve|when you|on) (?:summon|plac)\w* (?:a |an )?(?:\w+ )?totem", re.I)


def totem_main_rates(row: dict) -> list[float]:
    """(TOTEM_MAIN_ROUND's note) the re-placing rates a second tried for a totem main's useRates row: 0 (the floor, once
    per its Totem Duration) and each of TOTEM_MAIN_RATES above the floor and at most the row's speed; [] where the row
    isn't a totem placed by the player with no cooldown or skill duration."""
    lasts = number(row.get("totemDuration"))
    if (not totem_row(row) or lasts <= 0 or number(row.get("cooldown")) > 0 or number(row.get("duration")) > 0
            or not row.get("name")):
        return []
    floor, ceiling = 1.0 / lasts, number(row.get("speed"))
    higher = [r for r in TOTEM_MAIN_RATES if r > floor + 1e-9 and (ceiling <= 0 or r <= ceiling + 1e-9)]
    return [0.0, *higher] if higher else []


def duration_press_floor(row: dict) -> float:
    """(SEARCH45) once per its duration, for a press-round candidate kept up by its duration (no cooldown); (SEARCHB33,
    TOTEM_PRESS) a totem row's once per its Totem Duration; 0 for any other row (its trials are PRESS_RATES)."""
    if TOTEM_PRESS and totem_row(row) and number(row.get("cooldown")) <= 0:
        lasts = number(row.get("totemDuration"))
        return round(1.0 / lasts, 6) if lasts > 0 else 0.0
    duration = number(row.get("duration"))
    if duration <= 0 or number(row.get("cooldown")) > 0:
        return 0.0
    return round(1.0 / duration, 6)


def bypass_shortfalls(build) -> dict[str, float]:
    """(TIME4; MECHC86's review (2)) {floor label: its normalised shortfall} the score charges at this state
    (Objective.deficits: hard limits, request floors and soft floors alike), for the bypass row to name what the score
    weighed besides DPS. {} where the objective can't say."""
    try:
        return {str(label): round(float(amount), 4) for label, amount, _ in build.objective.deficits(build.stats)}
    except (AttributeError, TypeError, ValueError):
        return {}


# (ROLES4, the manager 16 Dec 18:12 from GEMR11, an UNDERCOUNT) A skill that consumes ALL the charges of a kind a press
# (conditions.CONSUMES_ALL: Slicing Winds, Charged Staff, Wind Serpent's Fury, Pinnacle of Power) spends at most its
# presses x the maximum held, and what it does follows the charges spent, not the presses (Slicing Winds: 6 s of buff a
# charge, its stacks the charges). Its best play is the FEWEST presses that still spend every charge reaching it: one
# press each time the charges reach the maximum, (the charges a second left for it, the charge model's, after the other
# consumers) / (the maximum held). The press round tried only PRESS_RATES (0.25/s at least), each press costing the main
# its cast time, so a build gaining a Frenzy Charge every few seconds read its 0.25/s (a quarter of the fight on a 1.1 s
# cast) as a loss and kept 0: the buff never ran (GEMR11's POE2T31096). Now that rate is tried too (the build's own
# charge gains; none: none added). Slicing Winds reads it once gem-10 a72ab0c10 (GEMR11) puts it in
# CONSUMES_ALL["Frenzy"]; on roles-1 alone: Charged Staff, Wind Serpent's Fury, Pinnacle of Power. POE2_CONSUME_ALL_PRESS=0: before.
CONSUME_ALL_PRESS = os.environ.get("POE2_CONSUME_ALL_PRESS", "1") != "0"


def charge_fed_rate(build, name: str) -> tuple[float, str]:
    """(ROLES4: CONSUME_ALL_PRESS) (presses a second, how) for a consume-all skill `name`: the charges left for it /
    the maximum held; (0, "") for any other skill, no charge reaching it, or the switch off."""
    from builder.search.conditions import CONSUMES_ALL

    if not CONSUME_ALL_PRESS:
        return 0.0, ""
    kind = next((k for k, names in CONSUMES_ALL.items() if name in names), None)
    if kind is None:
        return one_charge_fed_rate(build, name)  # (MECHR49: a one-a-use consumer, ONE_CHARGE_FED_PRESS)
    left = number(((getattr(build, "consume_all_left", None) or {}).get(kind) or {}).get(name)) if kind else 0.0
    if left <= 0:
        return 0.0, ""
    stats = getattr(build, "stats", None) or {}
    most = number(stats.get(f"{kind}ChargesMax"))
    if most <= 0:  # (ROLES7, POE2T33386: build.stats carries only the objective's fields, so the maximum read 1 and the
        # rate tried was the maximum times too high: 0.18/s for 3 held, a loss the round dropped; PoB's own maximum)
        try:
            most = number(build.call("stats", fields=[f"{kind}ChargesMax"]).get(f"{kind}ChargesMax"))
        except Exception:  # (a test double with no engine)
            most = 0.0
    most = max(most, 1.0)
    rate = round(left / most, 4)
    return rate, (f"pressed each time the {kind} Charges reach the maximum: {left:.3f} {kind} Charges a second reach "
                  f"it / {most:g} held = {rate:.4f} presses a second (the build's own charge gains)")


# (MECHR49 row 2, the manager 20 Dec 00:20; a private build, an UNDERCOUNT of the press round's choice) A skill
# that spends ONE charge a use (build.charge_wanted's one-a-use consumers: Gladiator's Prowess spends a Frenzy Charge to
# enter Blood AND Sand Stance, Sand Scour, a Potential / Quench supported skill ...) does more on a use that finds a
# charge than on one that doesn't, yet the press round tried only PRESS_RATES (0.25/s and up): on that build
# Prowess was asked 0.25/s while Valako's Roar's 2 starting uses are all the Frenzy Charges made in the fight
# (MECHR48 cc8563497), so 94% of its asked presses found none, and the player-time ledger priced all of them at the
# average (the charge-fed payoff spread over every asked press). Prowess still strikes with both swords and consumes
# Parried without a charge, so neither "only with a charge" nor "every 4 s" is right by rule: both are tried for real.
# Where the charges left for it (the charges made a second, build.charge_made, less what the other one-a-use consumers
# ask, build.charge_wanted) are fewer than the lowest PRESS_RATE (so no tried rate has every press find a charge), that
# rate is tried too: "press it each time a charge is held", every press with the charge; the score picks between it,
# 0 and the PRESS_RATES (their extra presses without a charge), as for the consume-all skills (ROLES4). The trial is a
# candidate rate only: its value is the models' own (charges_reaching at that rate). POE2_ONE_CHARGE_FED_PRESS=0: before.
ONE_CHARGE_FED_PRESS = os.environ.get("POE2_ONE_CHARGE_FED_PRESS", "1") != "0"


def one_charge_fed_rate(build, name: str) -> tuple[float, str]:
    """(MECHR49: ONE_CHARGE_FED_PRESS) (presses a second, how) at which every press of the one-a-use consumer `name`
    finds a charge: the charges of its kind made a second less the other consumers' asks, where that is above 0 and
    under the lowest positive PRESS_RATE; (0, "") otherwise (not a consumer, no charge left for it, or a tried rate
    already fed)."""
    if not ONE_CHARGE_FED_PRESS:
        return 0.0, ""
    wanted = getattr(build, "charge_wanted", None) or {}
    made = getattr(build, "charge_made", None) or {}
    lowest = min((r for r in PRESS_RATES if r > 0), default=0.0)
    for kind in ("Frenzy", "Power", "Endurance"):
        asks = wanted.get(kind) or {}
        if name not in asks:
            continue
        others = sum(max(number(u), 0.0) for n, u in asks.items() if n != name)
        left = number(made.get(kind)) - others
        rate = round(left, 4)
        if 0 < rate < lowest:
            return rate, (f"pressed each time a {kind} Charge is held: {number(made.get(kind)):.3f} {kind} Charges a "
                          f"second made" + (f", {others:.3f} of them asked by the other consumers" if others > 0 else "")
                          + f" = {rate:.4f} presses a second, every one with a charge (the build's own charge gains)")
    return 0.0, ""


# (SEARCHB50, FRESH1's D55, an UNDERCOUNT) The lowest rate tried is 0.25 a second. A skill whose damage pays but whose COST the build
# can't carry at that rate (a level 30 build asked for Lightning Arrow: Mana) read worse at every rate tried and stayed unpressed,
# where one shot every 12 s gave +11.7% DPS. So where 0.25 a second brings damage and yet scores lower than not pressing, the rate is
# halved, up to FINER_STEPS times, while that helps. A skill that brings no damage gets no further trial.
# POE2_SEARCH_FINER_PRESS=0: before
FINER_PRESS = os.environ.get("POE2_SEARCH_FINER_PRESS", "1") != "0"
FINER_STEPS = 3  # (LOW, a search grid, as PRESS_RATES: down to one use every 32 s)


def finer_rates(trials: dict[float, tuple[float, float]], none: float, lowest: float, trial: Any, fits: Any) -> list[float]:
    """(FINER_PRESS' note) The halved rates tried for real, their readings put in `trials` ({rate: (score, DPS)}): `none` is the rate that
    presses nothing, `lowest` the lowest one tried above it, `fits(rate)` whether the presses fit in the fight."""
    tried: list[float] = []
    if not FINER_PRESS or none not in trials or lowest not in trials or trials[lowest][0] >= trials[none][0] - EPSILON \
            or number(trials[lowest][1]) <= number(trials[none][1]) * (1.0 + 1e-3):
        return tried
    last, rate = trials[lowest][0], lowest
    for _ in range(FINER_STEPS):
        rate = round(rate / 2, 4)
        trials[rate] = trial(rate)
        if fits(rate):
            tried.append(rate)
        if trials[rate][0] <= last + EPSILON:
            break  # (halving no longer helps)
        last = trials[rate][0]
    return tried


def press_trial_rates(row: dict, start: float = 0.0, fed: float = 0.0) -> tuple[float, ...]:
    """(SEARCH45, MECHB74's draft) the press round's trial rates for a candidate's useRates row: PRESS_RATES; for a
    duration skill its floor (duration_press_floor) first, then the PRESS_RATES above it and `start` (the rate it holds
    now) when that is above the floor. (ROLES4) `fed`: a consume-all skill's charge-fed rate (charge_fed_rate), tried
    too, at most its use speed."""
    floor = duration_press_floor(row)
    speed = number(row.get("speed"))
    fed = min(fed, speed) if speed > 0 else fed
    if floor <= 0:
        if fed > 0 and fed not in PRESS_RATES:
            return (PRESS_RATES[0], *sorted({*PRESS_RATES[1:], fed}))
        return PRESS_RATES
    return (floor, *sorted({r for r in (*PRESS_RATES, start, fed) if r > floor}))
# (SEARCH41; MECHB66's trace on example build 12, the manager 25 Nov 20:50: a DPS OVERCOUNT) A side skill the build keeps
# up for what it gives other skills, with no chosen press rate, cost the main skill no time: Thunderstorm on b12 (GEM15's
# Drenched model and MECHB65's overgrown_share read it "at PoB's rate") took 0 of Entangle's time, while a curse's casts
# are charged in its own model. Search.upkeep_round charges each such skill at the use its own data gives (models.
# press_use_rate with no choice: on its cooldown, else once per its duration), each use press_action's seconds (its cast
# time with the build's speed), in objective.upkeep_busy (Objective.busy: the main skill's share of the fight), but only
# where the score USES it (its group switched off lowers the score, as fit_buttons' item-skill probe): a skill nothing
# reads is a button nobody needs to press. Its rate is in objective.upkeep_rates for the models that read its uptime.
# Left out, because another model charges the cast time already (checked: every "1% more Attack and Cast Speed" time
# line in models.py / assumptions.py on d374dcae: curse_model, mark_model, roar_model, warcry_press_model, parry_model,
# raised_model, varashta_blessing_model, annihilation_model, trail_of_caltrops / void_illusion (dodge rolls),
# remnant_presses, Kaom's embodiment, heavy_stunned_self, living_bomb / untether mains; glory_busy; press_model for
# pressed Full DPS groups; press_busy for chosen rates; AND (SEARCH41 turn 2, after probe POE2T7559 charged b01's Barrage
# twice) the models that put a skill's cast inside their own factor or rate, found by a search of models.py /
# assumptions.py / conditions.py for "main skill's time", "cast in the cycle", "costs the main skill" and the like:
# barrage_model (its 0.7 s cast in the cycle), Inevitable Agony's press, repulsion_wave, the minion Commands (COMMANDS)
# and djinn Commands (DJINN_COMMANDS), Dark / Abyssal Pact's casts, Incinerate's channel; and every press a model put on
# build.item_presses): curses (AppliesCurse), Marks, Warcries, the named skills (upkeep_charged_elsewhere), the
# models' own presses, and persistent / triggered skills (not buttons). POE2_SEARCH_UPKEEP=0: off.
# (SEARCH42, AUDIT40 A40-52: SEARCH41 left totems out on an UNVERIFIED reading, the same overcount as Thunderstorm's) A
# side totem is charged too: no model charges its placement (checked: models.py / assumptions.py / conditions.py on
# e2a9f00e and on origin/main b9c941b2 and mech2 for "placement", "place_time", "TotemPlacement", "placing", "busy":
# totem_count_model and the "Totems other than Spell Totem" note say "placing them isn't taken from your time", the
# Splinter model's place_time is the totem's own cycle, totem_model charges a Spell Totem's charges, not time; the
# TotemPlacementSpeed lines are speed mods only; MECHB69's totem question still open with MECH-B). Its use: one totem
# kept placed (as totem_deaths and totem_count_model take each side totem skill: KeywordPopups Totem, the shared
# limit), re-placed as it expires: once per its totem duration (useRates totemDuration, PoB's TotemDuration with the
# build's modifiers), each placement the player's PoB TotemPlacementTime (useRates totemPlacementTime: the base
# placement time with the build's placement and action speed; CalcOffence 1918-1925). A main-group totem is the damage
# itself, never charged here; a side totem with no duration or placement time read: not charged, as before.
UPKEEP_PRESS = os.environ.get("POE2_SEARCH_UPKEEP", "1") != "0"
UPKEEP_TYPES_CHARGED = frozenset({"AppliesCurse", "Mark", "Warcry"})
UPKEEP_MOST = 0.9  # the most of the fight upkeep may take (as models.WARCRY_PRESS_MOST)
# (MECHR55 row 2; MECHR53's (c), a small OVERCOUNT of the main) Convalescence's press (ConvalescenceActivePlayer, the
# gem's second effect: "While active, grants a skill that you can use to instantly begin Recharging Energy Shield"; 1.0
# overlay act_int.lua: Buff / Cooldown, cooldown 30 s, its cooldown waits for its buff) was never charged: (1) its gem is
# Persistent, so it was no button (constraints.PRESSED_PERSISTENT now holds it); (2) useRates read the group's selected
# active, the Persistent half, with no use (upkeep_candidates now reads the group's other active of the same name when
# the selected one has none); (3) it deals no damage and the score holds no Energy Shield recharge, so the "used?" test
# never kept it. It is a defensive button whose real rate comes from the boss's hits: pressed when a hit has taken
# Energy Shield, at most once a cycle (its cooldown + its buff: press_use_rate with buff_wait). So its uses a second =
# min(1 / cycle, the boss's damaging uses a second, Assumptions.boss_hit_rate: the boss preset's skill time, LOW), 0 with
# no Energy Shield (nothing to recharge) or no boss hits (no source: 0). Charged whatever the score says (its effect
# isn't in the score), never dropped or walked by a score test. POE2_UPKEEP_HIT_GATED=0: as before (not charged).
UPKEEP_HIT_GATED = os.environ.get("POE2_UPKEEP_HIT_GATED", "1") != "0"
HIT_GATED_PRESSES = frozenset({"ConvalescenceActivePlayer"})


def hit_gated_use(row: dict, hit_rate: float, hit_how: str, energy_shield: float) -> tuple[float, str, float]:
    """(uses a second, how, the player's seconds a use) of a defensive press used after the boss's hits
    (HIT_GATED_PRESSES' note): min(its cycle's rate, the boss's damaging uses a second); 0 with no Energy Shield or no
    boss hits."""
    cycle, cycle_how, _ = press_use_rate(row, None)
    if energy_shield <= 0:
        return 0.0, "0 (no Energy Shield for it to recharge)", 0.0
    if hit_rate <= 0 or cycle <= 0:
        return 0.0, "0 (no boss hits read, or no cooldown: no source)", 0.0
    if hit_rate < cycle:
        return hit_rate, (f"after the boss's hits, {hit_rate:.3g} a second ({hit_how}); its own cycle allows "
                          f"{cycle:.3g} ({cycle_how})"), press_action(row)
    return cycle, (f"each time it's ready ({cycle_how}): the boss's hits ({hit_rate:.3g} a second; {hit_how}) take "
                   "Energy Shield more often than that"), press_action(row)
# (SEARCH46; GEM53 / the manager 28 Nov: the drop check compared single settles that don't repeat) every on / off reading
# of the upkeep round and its drop check is settled to rest (Search._rest_rescore), the finish's rule: under UPKEEP_REST
# (0.1%), at most UPKEEP_REST_PASSES settles, else the lower of the last two
UPKEEP_REST = 0.001
# (TIME4; AUDIT53 A53-15) the press round keeps no rate that leaves the player's time paid first (the main skill's own
# lines + the objective's busy, uncapped) past the whole fight: Search.time_over. POE2_SEARCH_PRESS_FIT=0: as before.
PRESS_FIT = os.environ.get("POE2_SEARCH_PRESS_FIT", "1") != "0"
BYPASS_REST_PASSES = 8
# (TIME4; AUDIT53 A53-15, dfb6d407a3 on time1 3547b54d) the settles a bypass cut needs before its DPS moves: it changes
# the bypass uses (conditions), then the Warcries' rate and time line (assumptions), then the presses, a settle behind
# each other (TIME1's trace POE2T10417: a cut reaches its fixed point in 3-4). A rest can't be read before this many.
BYPASS_MIN_PASSES = int(os.environ.get("POE2_SEARCH_BYPASS_MIN_PASSES", "4"))  # (TIME1: Search.bypass_round's settles to rest a cut; POE2T10417: a cut propagates in 3-4)
UPKEEP_REST_PASSES = 4 if os.environ.get("POE2_SEARCH_UPKEEP_REST", "1") != "0" else 1  # (=0: one settle, as before)
# (SEARCH46; SEARCH44's idea 8, the brief's "rate walk") A kept-up skill whose WHOLE value to the score is read from its
# use rate (models that read objective.upkeep_rates: overgrown_share's Thunderstorm, gem_stat_model's side "_upkeep",
# the vine Fissures) can be cast less often than its effect needs, for less uptime and less of the fight: the search
# walks UPKEEP_WALK's fractions of the needed rate by our full score (CLAUDE.md's rate rule: the build decides), ties
# to the needed rate. The walk is refused for a skill whose score at a near-zero rate still beats its group switched
# off: some effect of it is counted at full uptime whatever the rate (PoB's own buff, a model that doesn't read the
# rate), so a lower rate would be an OVERCOUNT. POE2_SEARCH_UPKEEP_WALK=1 turns it on (OFF until gated).
# (SEARCH46; the manager 28 Nov 07:29, RESEARCH71 R71-2, research/weapon-swap-time-r71.md) How weapon set 2 plays in 0.5:
# a swap takes no time (base_weapon_swap_duration_ms 0; 0.3.0 "Swapping weapons is now instant"), using a set-2 skill
# swaps to set 2 by itself, and NOTHING swaps back: the character stays on set 2 until a skill that needs set 1 is used.
# So (b) a main skill allowed on both sets keeps running from set 2 after a set-2 side skill, with set 2's weapon and
# passives: the main skill is pinned to the set it is scored on (Search.weapon_set_rules: set 1, or set 2 where that
# scores better), and the play guide says to pin it (a pinned main skill swaps back by itself, free); (c) a persistent
# skill (aura, buff, persistent minion) on set 2 alone is OFF while the character holds set 1 (Spirit is per set): it goes
# on both sets, or off where both sets don't pay (its Spirit on set 1 too). A weapon-granted skill needs its weapon's set
# and stays. (Triggered skills from the other set: Living Lightning works, 0.4.0c; the others UNVERIFIED: not changed.)
# POE2_SEARCH_SET_RULES=0 turns it off.
SET_RULES = os.environ.get("POE2_SEARCH_SET_RULES", "1") != "0"


def set_two_only(group: dict | None) -> bool:
    """A skill group used with weapon set 2 alone (the bridge's set1 False)."""
    return bool(group) and group.get("set1", True) is False and group.get("set2", True) is not False


UPKEEP_WALK = os.environ.get("POE2_SEARCH_UPKEEP_WALK", "0") == "1"
UPKEEP_WALK_FRACTIONS = (0.25, 0.5, 0.75)  # (of the needed rate: a search grid, as PRESS_RATES)
UPKEEP_WALK_PROBE = 1e-6  # (the near-zero fraction that shows whether the effect is read from the rate)
# (SETTLE1; FIXUP8's POE2T31705, the manager 17 Dec) settle_still remembers each round's state (Search.settle_print); on a
# repeat it keeps the cycle's LOWEST-scoring state with a "Not finished" row (Search.settle_cycle), never the state the
# round cap happens to stop on. POE2_SEARCH_SETTLE_CYCLES=0: as before.
SETTLE_CYCLES = os.environ.get("POE2_SEARCH_SETTLE_CYCLES", "1") != "0"
SETTLE_CYCLE_PART = "settle cycle"
# (PERF190 row 1; PERF189's POE2T35447, THE USER's 19 Dec build) settle_still ran to its 10-round cap there without coming
# to rest, ~14.7 s a round: the state DRIFTS. The drift probe (POE2T35448, scratch/perf190/drift_probe.py) read what moves:
# round 1 a real change (the Cursed box off, DPS -0.86%), round 2 +2.2e-4, round 3 -3.9e-5, then -8.0e-7, -8.4e-7, ... a
# round: only model VALUES creep (a 0.18 DPS Living Lightning input, Mana Flare's / Valako's Charge's trigger rates ~1% a
# round, the Despair curse share), with every config box, the main choice, the presses and every mod's shape unchanged,
# and every one of the rounds' choose_active_skill calls (14 s each) moved nothing.
# SETTLE_NOISE_STOP: a round that changes no config input, choice, press or mod shape (only numbers) and moves the score
# by under EPSILON and the DPS by under EPSILON of itself is at rest within noise: EPSILON is the smallest score gain the
# search commits (state.EPSILON), so a move below it changes no decision the search makes on that state.
# SETTLE_CHOOSE_ONCE: the calculated skill is chosen once the settle rounds stop (at rest or within noise), not after
# every round; when that choice moves the state, the rounds go on (the same cap), and the choice is made again after.
# POE2_SEARCH_SETTLE_NOISE_STOP=0 / POE2_SEARCH_SETTLE_CHOOSE_ONCE=0: as before.
SETTLE_NOISE_STOP = os.environ.get("POE2_SEARCH_SETTLE_NOISE_STOP", "1") != "0"
SETTLE_CHOOSE_ONCE = os.environ.get("POE2_SEARCH_SETTLE_CHOOSE_ONCE", "1") != "0"
# (PERF190 row 2) The same drift makes EVERY caller of Search.settle pay, not only settle_still: each "changed" re-runs
# resolve's choose_active_skill (14 s a choice there), a DISTANCE_SETTLES loop runs all its rounds, and each stat-set
# option's trial settles choice_settles (4 in finalize) times. In PERF189's POE2T35446 the finish pass's conditions step
# took 162.3 s. SETTLE_NOISE_CHANGED: Search.settle reports a round that moved only numbers within noise (the test
# above) as no change; the moved numbers stay installed. POE2_SEARCH_SETTLE_NOISE_CHANGED=0: as before.
SETTLE_NOISE_CHANGED = os.environ.get("POE2_SEARCH_SETTLE_NOISE_CHANGED", "1") != "0"
# (PERF190 round 2 row 2) In finalize (finalize_task sets search.weigh_reuse_on), weigh_uptimes keeps its last weighing
# when the build is the same within noise since it (Search._weigh_reuse's test). Not in the search: its gear trials
# reweigh after every put, a new build each time, and the key's export would only add cost there. A weighing with no
# part-time effect to weigh is not remembered (nothing to save). POE2_SEARCH_WEIGH_REUSE=0: every weighing afresh.
WEIGH_REUSE = os.environ.get("POE2_SEARCH_WEIGH_REUSE", "1") != "0"
# (PERF192 row 3) exportXml also holds what PoB CALCULATED (PlayerStat, MinionStat and FullDPSSkill rows, the Buffs line), so a
# drift of 2e-7 in the DPS made "another build" of the same one: POE2T37063's saved states around the first two weighings hold
# the same inputs to the letter. With this on, the key is the inputs alone; how far the results may move stays _weigh_reuse's
# own test (the score, the DPS and each uptime within EPSILON; a looser one overcounted by 0.09%, WEIGH_REST's note).
# POE2_SEARCH_WEIGH_INPUTS=0: as before.


def weigh_inputs_on() -> bool:
    return os.environ.get("POE2_SEARCH_WEIGH_INPUTS", "1") != "0"


CALCULATED_ROWS = re.compile(r"<(?:PlayerStat|MinionStat|FullDPSSkill|Buffs)\b[^>]*?/>\s*")
# (SEARCHB49; POE2T37322 / 37372, THE USER's own request from their code) A line started from a pasted build reads each part-time effect
# (switched off, settled, on again, settled) in its first settle, then weighed the very same build and read them all again: eight
# effects, 381 processor s a time, in a probe meant to last 24. A weighing right after such readings, or after another weighing,
# with nothing committed, restored or chosen since and the same DPS, takes them as read; the floors and the shared corrections are
# still made. POE2_SEARCH_RATIOS_ONCE=0: read again, as before
RATIOS_ONCE = os.environ.get("POE2_SEARCH_RATIOS_ONCE", "1") != "0"
# (PERF190 round 3 row 1) THE USER's finish pass weighed one build twice (POE2T35466: conditions_round's weighing, then
# the pass's "uptimes" step, 57 s, every effect's ratio the same to 6 decimals) and the reuse missed: the settles in
# between (follow_uptimes) had put their own estimate in the factors, and the build's exportXml read in its other form.
# WEIGH_FACTORS: the reuse reads the build under the last weighing's factors (put back on a reuse) instead of requiring
# them untouched; its key may match the last weighing's start or end. POE2_SEARCH_WEIGH_FACTORS=0: as round 2.
WEIGH_FACTORS = os.environ.get("POE2_SEARCH_WEIGH_FACTORS", "1") != "0"
# (round 3 row 1, POE2T35469) and still it missed: the same build (its key, its uptimes to 1e-8) read 0.09% off the last
# weighing's DPS, the settles in between having left the models short of rest (UPKEEP_REST, 0.1%). WEIGH_REST: the reuse
# first brings the models to rest (_models_at_rest, a fresh weighing's own first act) and compares that DPS, at uptime
# factor 1, with the last weighing's own (its `on`; POE2T35466: the two agree to eight digits).
# OFF BY DEFAULT (POE2T35470 / 35471): it skipped that weighing (57.4 -> 2.3 s) but delivered 0.09% more than the
# build does (an OVERCOUNT): the build alternates between two states as the models are applied
# again (finish_to_rest read both and the lower-of-two guard delivered the lower); the reuse's fewer applies
# left it on the higher one, the finish read "at rest" and the guard never saw the lower. POE2_SEARCH_WEIGH_REST=1: on.
WEIGH_REST = os.environ.get("POE2_SEARCH_WEIGH_REST", "0") == "1"
# (PERF190 round 3 row 1) A conditions round chose the calculated skill twice when its play choices moved: once after
# them, and again after the settle that followed found nothing changed (the same state the first choice ended in):
# THE USER's finish pass, 48.2 s for the two, 20 settles (POE2T35466). CONDITIONS_CHOOSE_ONCE: in finalize
# (finalize_task sets search.choose_once_on) the second is not made when the first was made in this round, nothing was
# dropped as unusable and the settle reported no change (within noise: SETTLE_NOISE_CHANGED). The search's own rounds
# as before. POE2_SEARCH_CONDITIONS_CHOOSE_ONCE=0: as before.
CONDITIONS_CHOOSE_ONCE = os.environ.get("POE2_SEARCH_CONDITIONS_CHOOSE_ONCE", "1") != "0"
DISTANCE_SETTLES = 4  # (SEARCH41) settle rounds per boss-distance candidate at most, where the choice is final
# (finalize_task, fresh_score, gate4's fair scoring: Search.distance_settles); mid-search one settle, as before: the
# manager's 26 Nov bar (~2-3% of a pass) was missed (POE2T7561, b16: +35 s on a ~80 s conditions round)
# (SEARCH49) final_choices vetoes a new stat set / distance only for a worse HARD shortfall; soft floors are the choice
# key's (=1: also any worse soft floor, SEARCH39's old guard)
FINAL_SOFT_VETO = os.environ.get("POE2_SEARCH_FINAL_SOFT_VETO", "0") == "1"


def totem_row(row: dict) -> bool:
    """A useRates row whose skill the player places as a totem (the bridge read a TotemPlacementTime for it)."""
    return number(row.get("totemPlacementTime")) > 0


def row_named(row: dict, name: str) -> bool:
    """A useRates row is the skill `name`'s: its label is the name (or starts with it), or (MECHR37) it is a totem's own
    granted skill read under its summoner (Shockwave Totem's "Shockwave Slam", a Ballista's projectile: the bridge's
    totemDurationFrom names the summoner whose Totem Duration it took)."""
    label = str(row.get("name") or "")
    return (label == name or label.startswith(f"{name} ") or label.startswith(f"{name}:")
            or (totem_row(row) and row.get("totemDurationFrom") == name))


def upkeep_use(row: dict) -> tuple[float, str, float]:
    """(uses a second, how, the player's seconds a use) of a kept-up side skill (UPKEEP_PRESS's note): a totem placed
    once per its totem duration, each placement its TotemPlacementTime; else press_use_rate with no chosen rate (on its
    cooldown, else once per its duration) and press_action's seconds."""
    if totem_row(row):
        lasts, place = number(row.get("totemDuration")), number(row.get("totemPlacementTime"))
        if lasts <= 0:
            return 0.0, "no totem duration read: not charged", 0.0
        return 1.0 / lasts, f"once per its {lasts:.2f} s totem duration (one totem kept placed)", place
    uses, how, _ = press_use_rate(row, None)
    cooldown, lasts = number(row.get("cooldown")), number(row.get("duration"))
    # (MECHR53 row 6, an OVERCOUNT of the main) a cooldown that waits for its own buff (models.buff_wait) is already
    # used once per cooldown + duration (press_use_rate), never before its buff ends: the cut below took C / D off again
    if cooldown > 0 and lasts > cooldown and not row.get("projectile") and buff_wait(row) <= 0:
        # (SEARCH44) kept up for its effect: once per its duration keeps it up; casting it again on its shorter cooldown
        # only refreshes it (press_use_rate charges a press skill on its cooldown). A projectile's duration is its
        # projectiles' life, not a thing kept up (MECHB39): left on its cooldown
        uses = min(uses, uses * cooldown / lasts)
        how = f"once per its {lasts:.2f} s duration (its {cooldown:.2f} s cooldown is shorter), to keep it up"
    return uses, how, press_action(row)


def upkeep_charged_elsewhere() -> frozenset[str]:
    """The skills whose cast time a model of their own charges (UPKEEP_PRESS's note)."""
    from builder.search import assumptions as a, conditions as c, missing1, models as m

    commands = {command for rows in m.COMMANDS.values() for command, *_ in rows} | {d.name for d in m.DJINN_COMMANDS}
    return frozenset({m.FEROCIOUS_ROAR, m.TRAIL_OF_CALTROPS, m.VOID_ILLUSION, m.VARASHTA, m.RAISE_SHIELD, m.ANNIHILATION,
                      m.BARRAGE, m.INEVITABLE_AGONY, missing1.BLOOD_SACRIFICE, m.REPULSION, *m.PACTS, c.INCINERATE,
                      *m.PARRY_SKILLS, *m.MARK_CARRIERS, *GLORY_SKILLS, *a.PRESSED_SOURCES, *commands})
PRESS_ROUND = os.environ.get("POE2_SEARCH_PRESS", "1") != "0"
# (SEARCHB48 row 2; the manager, 22 Dec 17:17: a required damage skill used 0 times fails the result) The press round picks
# the rate that scores best, 0 among them, and the time ledger gives a contested second to whatever pays most: a required
# skill that pays less than the others ended at 0 uses, so the request could never be met (THE USER's Ice Shot beside
# Plague Bearer). Now such a skill is pressed at the best of the round's rates above 0, its presses' time paid first
# (build.ledger_first, names, read by models.TimeAsks.first where the ledger has it), and the play guide says what that
# costs. A skill the round already presses, or that something else uses, is left alone. =0: off.
REQUIRED_PRESS = os.environ.get("POE2_SEARCH_REQUIRED_PRESS", "1") != "0"
# (SEARCHB49; THE USER's own build, POE2T37322) A pressed skill with no cooldown and no duration of its own was used 0 times until
# a press round had the time to choose its rate. On a heavy build none had: it was delivered with about half the damage it does with
# its Archon pressed whenever its Glory is full. So such a skill now STARTS pressed, at the lowest
# rate the press round tries: one the request requires (it has to be used), and in a build read from a code one that builds its own
# meter (Glory: its uses are held to what the build's Glory pays for, models.PressCap). A start, not a rule: the press round still
# tries every rate, 0 among them. The required ones that hold no meter take at most START_PRESS_TIME of the fight between them, the
# quickest first, so a request for many never starts with no time left for its main skill. =0: off, they start at 0.
START_PRESS = os.environ.get("POE2_SEARCH_START_PRESS", "1") != "0"
START_PRESS_TIME = 0.5
# (MECHD31) Search.command_round: each read minion Command's press rate chosen for real; 0 = every one at its cooldown
COMMAND_ROUND = os.environ.get("POE2_SEARCH_COMMAND_RATE", "1") != "0"
# (PARSE16) POE2_SEARCH_BARRIER_PARRY=0: no parry-for-Magic-Barriers round (Search.barrier_round)
BARRIER_ROUND = os.environ.get("POE2_SEARCH_BARRIER_PARRY", "1") != "0"
# (MECHD31, the manager 23:25; MECHD32: every build, the conditions follow a try a settle behind) each press-rate try settled
# to rest first (Search._guarded_rest), at most this many settles; 0 = one settle (the reading before)
COMMAND_REST = os.environ.get("POE2_SEARCH_COMMAND_REST", "1") != "0"
COMMAND_REST_PASSES = 6

# (SEARCH70) the result's added sources completed from the build's added inputs, and its boss DPS by source
# (added_parts_complete / dps_sources); "0" = the old hand-kept list only
ADDED_SOURCES_ON = os.environ.get("POE2_SEARCH_ADDED_SOURCES", "1") != "0"
LATE_FILL_SECONDS = 30.0  # (SEARCH70) finalize's late fill of the groups changed after its fill (a time budget, LOW)
LATE_FILL_RATIO = 0.5  # (SEARCH70) and at most this share of finalize's seconds (a short run's finalize stays short)


def late_support_fill_seconds(polish: float) -> float:
    """(SEARCH70) The late support fill's time on a finalize of `polish` seconds (run.late_steps_seconds reserves it)."""
    return min(LATE_FILL_SECONDS, LATE_FILL_RATIO * max(0.0, polish))
# (SEARCH70; COV80's bt2 (g), 1.0: finalize's 'press rates' step left the build at the NO-DAMAGE score, timing gain
# -1,000,006.7, won back only by the supports sweep after it) press_round's bypass, upkeep and press_fit_trim settles can
# drop the score and nothing put it back. With this switch the round snapshots its start (after press_sync's correction)
# and restores it when it ends below that. "0" = the old round. ON: a correctness fix (a step that keeps only gains)
PRESS_RESTORE_SWITCH = "POE2_SEARCH_PRESS_RESTORE"


def press_restore_enabled() -> bool:
    """(SEARCH70) press_round never ends below its start; read at call time (a gate arm or a test sets it)."""
    return os.environ.get(PRESS_RESTORE_SWITCH, "1") != "0"
# (SEARCH56) weigh_uptimes refreshes the flask / charm charge state first (Gear.sync_flasks). OFF (SEARCH57): on, it
# moved no gate build (0238, 234220: equal) but left 2b75d's reference UNSETTLED (POE2T10266: delivered 252,344, at rest
# 231,131, 8.4%; Blood of the Warrior's share 0.167 -> 0.899) and moved 2b75e's 192,129 -> 184,823 (POE2T10265): to be
# explained (POE2T10272) before it goes on. POE2_SEARCH_CHARGE_SYNC=1 turns it on
CHARGE_SYNC = os.environ.get("POE2_SEARCH_CHARGE_SYNC", "0") == "1"
# (SEARCH56; RAMP8) Search.settle refreshes build.weighed_dps: ON; 0 = only weigh_uptimes sets it (the old reading)
WEIGHED_SETTLE = os.environ.get("POE2_SEARCH_WEIGHED_SETTLE", "1") != "0"
# (SEARCH56) each part-time effect's off / on-again reading taken at rest (_apply_to_rest): ON; 0 = one apply each
WITHOUT_REST = os.environ.get("POE2_SEARCH_WITHOUT_REST", "1") != "0"
# (PERF189 row 2; THE USER's 19 Dec build, scratch/perf188 POE2T35432 / 35435, scratch/perf189 POE2T35439) a task's
# Search starts with an empty uptime_cache, so its FIRST settle re-read every part-time effect the line already had
# ratios for: follow_uptimes' one-off "without" readings (two models-at-rest passes each) took 168.9 of 203.2 s over five
# settles, the first settle alone 182.7 s (272 s on a loaded PC) for a task asked 20 s; SEARCHB39's POE2T35043: a first
# task asked 30 s ran 842 s. The cache (and the SEARCH54 group corrections read with it) now goes with the line's state,
# as it already goes on between the steps of one task: the ratios are the last round's estimate between rounds
# (follow_uptimes' docstring); an effect the carried cache lacks still gets its reading, and the next weigh_uptimes round
# reads them all afresh. POE2_SEARCH_CARRY_UPTIMES=0: as before (each task reads them again).
CARRY_UPTIMES = os.environ.get("POE2_SEARCH_CARRY_UPTIMES", "1") != "0"


def carried_uptimes(search: Any) -> dict:
    """(PERF189) The part-time ratios for the line's state: {"uptime_cache": {var: [ratio, deltas]}, "uptime_groups":
    [[names, share]]} (plain lists: the state crosses to the workers)."""
    cache = getattr(search, "uptime_cache", None) or {}
    groups = getattr(search, "uptime_groups", None) or {}
    return {"uptime_cache": {var: [float(ratio), dict(deltas)] for var, (ratio, deltas) in cache.items()},
            "uptime_groups": [[sorted(names), float(share)] for names, share in groups.items()]}


def load_carried_uptimes(search: Any, state: dict) -> None:
    """(PERF189) carried_uptimes' fields back on a loaded Search (a state without them leaves it as it was)."""
    if isinstance(state.get("uptime_cache"), dict):
        search.uptime_cache = {var: (float(row[0]), dict(row[1])) for var, row in state["uptime_cache"].items()}
    if isinstance(state.get("uptime_groups"), list):
        search.uptime_groups = {frozenset(names): float(share) for names, share in state["uptime_groups"]}
# (SEARCH57; MECHB96's held note 3 Dec) the same for _off_stats (the grouped weigh rows, the floors' _all_off): ON; 0 = one
# apply each way, which left the build one apply behind after its "back on" pass
OFF_REST = os.environ.get("POE2_SEARCH_OFF_REST", "1") != "0"
# (SEARCH58; the manager's ruling 3 Dec ~08:40, from 68b6d904a1's two-state cycle, POE2T10289) the rest loops keep the
# LOWER of two alternating states, flagged (_rest_passes): ON; 0 = stop wherever the pass cap lands
CYCLE_GUARD = os.environ.get("POE2_SEARCH_CYCLE_GUARD", "1") != "0"
# (SEARCH60; SYNERGY2's Sunder, SYNERGY3's Snap, MECH131's Arbiter Firestorm via the manager 3 Dec) press_round makes up to
# this many passes over its skills, repeating while any chosen rate changed: one pass sets a skill's rate while the skills
# after it (name order) sit at their old rates, never revisited. 1 = one pass (the old round); OFF until gated
PRESS_PASSES = max(1, int(os.environ.get("POE2_SEARCH_PRESS_PASSES", "1") or "1"))
# (U309, an UNDERCOUNT) Where the presses ask more of the fight than is left, the ledger shares it by what each pays, and that is
# read from the state the last round left: a press that pays once it is used a lot (Graven Stakes: its Explosion grows with the
# Impales its own uses put on the boss) reads weak while it is used little, so it gets little, for good. The finish tries the other
# orders (ledger_compare, SEARCH73) on the build it delivers; the press round that chooses the rates never did, so the whole search,
# and a code without its play line scored afresh, read a grenade build at 1,257 where the same build with its presses first reads
# 12,035: such a build lost to others before any finish could see it. Now a press round that ends contested makes the same
# comparison, and where another order wins, the rates are chosen once more in it. A press left at 0 because its trial was
# contested is tried once with the presses first. POE2_SEARCH_PRESS_ORDER=0: only the finish compares, as before.
PRESS_ORDER = os.environ.get("POE2_SEARCH_PRESS_ORDER", "1") != "0"
# (SEARCH60; SYNERGY2's Sunder: 0.5/s read Fully Broken 88% / 433,937 from below, then kept as 0% / 280,108 because the
# pick was pressed again from its 2/s trial's state) each trial's state is saved and the pick's own saved state is the
# one kept (the score the choice was made on): 1 = on; OFF (0) until gated
PRESS_KEEP_TRIAL = os.environ.get("POE2_SEARCH_PRESS_KEEP_TRIAL", "0") == "1"
# (FINALIZE4; MODEL15's bt32 finding, POE2T21256, the manager 11 Dec 15:43; THE USER 9 Dec: a NAMED main deals the
# majority of the damage) bt32 (Pathfinder, Plague Bearer named, Poisonburst Arrow required) was delivered at 420 by a
# press rate that gave Poisonburst Arrow all the player's time and the named main NONE (the ledger's "Plague Bearer
# 0.0%"); the involvement floor is a soft deficit in the score, so the DPS outbid it, and a fresh score of the code
# (default time share, Plague Bearer 71%) read 149.6. Now, with a main NAMED, a press rate above the lowest tried is not
# kept when its trial leaves the named main no time of its own (the ledger's main share 0, the main not one that keeps its
# whole rate without casts), nor when it takes the involved share under involvement.INVOLVED_SHARE where the lowest rate
# held it. The lowest rate stays allowed (as PRESS_FIT's). POE2_SEARCH_NAMED_MAIN_TIME=0: as before.
NAMED_MAIN_TIME = os.environ.get("POE2_SEARCH_NAMED_MAIN_TIME", "1") != "0"
NAMED_MAIN_TIME_MIN = 1e-6  # (a share of the fight: "no time" within float noise)
# (SEARCHB32; the manager 13 Dec 15:26, bt8: Toxic Growth named, 378 DPS played 100%, Bow Shot alone ~2,000) THE USER's
# rule needs the named main only ABOVE HALF the damage, but the press rates are coarse (PRESS_RATES): Bow Shot's lowest
# rate 0.25/s took 23% of the time and the main fell to 36.8% (POE2T24600), so the rule left Bow Shot at 0 and the build
# at 100% main. Where a named main's press trial falls under the line (NAMED_MAIN_TIME's `under`) and a lower rate keeps
# it, _press_one bisects between them (NAMED_LINE_STEPS trials, each scored for real) for the highest rate that keeps the
# main's involved share at least involvement.INVOLVED_SHARE + NAMED_LINE_MARGIN (MAINRULE1: the rule's headroom, each
# named main over the bar by NAMED_LINE_MARGIN of the boss DPS, Search.named_main_headroom); that rate is kept only if it scores
# higher than the pick among the plain rates. (The rough line for bt8: t <= 378 / (378 + 2,000), ~16% of the time, ~630
# DPS.) POE2_SEARCH_NAMED_LINE=0: off (the plain rates only, as before).
NAMED_LINE = os.environ.get("POE2_SEARCH_NAMED_LINE", "1") != "0"
NAMED_LINE_STEPS = max(1, int(os.environ.get("POE2_SEARCH_NAMED_LINE_STEPS", "5") or "5"))
NAMED_LINE_MARGIN = 0.02  # (two points over half: the delivered build's re-settles move the share a little)
# (SEARCH61; the manager's approved fix (a), 4 Dec: SEARCH60's POE2T11248 / 11250) a build whose models cycle between two
# states (5f4e2f03ca, Leap Slam 2/s: 58,076.9 / 57,637.8 each settle) or slide for several settles (69b25958d1: Leap Slam
# 2/s's Rage cost reaches the cost check a settle later, 958 -> 124) reads whichever state a FIXED count of settles lands
# on, so a press trial (one settle) and its re-apply, or a keep / reject trial and the build it keeps, read different
# states (SYNERGY4's +47% trial vs +34% re-apply). With this on, every trial read in Search (_press, _rescore) settles to
# rest through the cycle guard (Search._guarded_rest: at most PRESS_REST_PASSES settles; a two-state cycle lands on and
# reads its LOWER state, the manager's 3 Dec ~08:40 ruling; a slide reads where its passes end), so the reading is the
# state the build is left in. OFF (0) until gated: it costs settles (2 for a build at rest, up to PRESS_REST_PASSES + 1)
PRESS_REST = os.environ.get("POE2_SEARCH_PRESS_REST", "0") == "1"
# (U288; R2's find, traced on real PoB in POE2T40491, an UNDERCOUNT: setups thrown out) A main skill that pays its costs with
# what its own hits bring can come to rest in two ways. Cross Slash with The Hollow Mask and The Covenant pays 90% of its Life
# costs while it hits: it crits and makes the boss Bleed, so Sanguine Revelry's Remnants give Rage and 5% of the damage it takes
# comes back. Put on afresh, the same items read the first state with none of that: the cost cap holds the skill at nothing,
# so it never hits, crits or Bleeds anything, and the next reading finds nothing to pay with again. The search's put-backs
# (restore) kept whichever state was saved: "damage or none by the order of its three granted skills" was the mark of an item
# put on afresh, not the cause. A fight starts on a full pool (the rule in REGEN_CRIT_BOXES' note, which
# mended the same loop for Critical Hits' Mana regeneration alone), so the build gets the state it reaches from its full
# pace: a settle that ends with the main held at nothing lifts the cap's line, reads the conditions and the models again, and
# keeps what the cap then says. Once for each build (pool_key), and at most FULL_POOL_SHARE of the search's time past the first
# FULL_POOL_FREE. A totem main, whose cut is its totem count, isn't read again (a gap). POE2_FULL_POOL_START=0: as before.
FULL_POOL_START = os.environ.get("POE2_FULL_POOL_START", "1") != "0"
FULL_POOL_ROUNDS, FULL_POOL_SHARE, FULL_POOL_FREE = 2, 0.1, 6
# (8: a slide can run past 4 settles, c050647a8a POE2T11259: a Shockwave Totem trial read 18,596 after 4 and fell to
# 1,495 four settles later ('not enough Rage'); a build at rest stops at 2, a cycle at 3-4, so only slides use them all)
PRESS_REST_PASSES = max(2, int(os.environ.get("POE2_SEARCH_PRESS_REST_PASSES", "8") or "8"))
# (SEARCHB48 row 2; POE2T37281) a press trial is one settle, so its reading holds part of the
# trial before it: a pressed skill read 30% more DPS in its trials and was kept, while the same build at rest
# reads 2% less with it than without it. PRESS_REST would settle every trial; this settles only a CHANGE: the pick and
# the rate it replaces are each read at rest (_rest_rescore), and the change is kept only if it still scores higher. The play
# guide's "with it / without it" are then those readings. A pick that fails gives way to the next best trial, PRESS_CONFIRM_PICKS
# of them at most (a time budget, LOW). POE2_SEARCH_PRESS_CONFIRM=0: off (as before).
PRESS_CONFIRM = os.environ.get("POE2_SEARCH_PRESS_CONFIRM", "1") != "0"
PRESS_CONFIRM_PICKS = 2
# (SEARCH57; TIME5's POE2T11046) a part-time effect never lifts the weighed DPS above its always-on reading
# (bounded_ratio / capped_uptime_factor): ON; 0 = the SEARCH48 cap at the largest ratio
UPTIME_BOUND = os.environ.get("POE2_SEARCH_UPTIME_BOUND", "1") != "0"
# (SEARCH56; TIME4's 2b75d seed-2 diagnosis, the manager 2 Dec 12:51) The side presses step: a damaging skill the build
# doesn't have, added as a Full DPS group of its own and pressed at the rate the press round picks (the main skill loses
# the presses' time). No other step adds one (meta / feeder spells, Marks, ranged attacks under a Mirage and Ferocious
# Roar have their own rounds), so the reference's pressed Leap Slam (127,751 DPS, 32.4% of the fight) was out of reach.
# OFF until a 3-seed gate (POE2_SEARCH_SIDE_PRESS=1)
SIDE_PRESS = os.environ.get("POE2_SEARCH_SIDE_PRESS", "0") == "1"
SIDE_PRESS_TRIALS = 3  # candidates tried for real (ranked by PoB's what-if Full DPS: it counts the skill always on)
SIDE_PRESS_LABEL = "auto: side press"
# Kinds with a round of their own or not pressed as a plain button (Channel: held, its own hold model; the ranking's
# always-on Full DPS would mislead for it)
SIDE_PRESS_SKIP = frozenset({"Meta", "Persistent", "Triggered", "Channel", "Totem", "Mark", "Minion", "Aura", "Buff"})
# (SYNERGY1; THE USER, 2 Dec ~19:50: "once a "main skill" is chosen ... look for other skills that can be used to complement
# that main skill") The side presses step's second ranking: candidates that BUILD a state the main skill reads (Primed for
# Stun, Frozen, Fully Broken Armour, ...; builder/search/complements.py, game data) ranked by the WHOLE build's score
# through our models with the candidate pressed (Search.complement_candidates), the best trialled beside SEARCH56's
# own-damage ones. Warcries join the pool with it (no other round adds Seismic Cry's Crushing Blows). OFF until a 3-seed
# gate (POE2_SEARCH_COMPLEMENTS=1)
COMPLEMENTS = os.environ.get("POE2_SEARCH_COMPLEMENTS", "0") == "1"
COMPLEMENT_RANK = 6  # relevant candidates read through our models, one settle each (a search-effort setting, LOW)
COMPLEMENT_TRIALS = 2  # of those, tried for real with the press round (a search-effort setting, LOW)
# The press rates a candidate is READ at in the ranking only, its best kept (search grid points from PRESS_RATES: the
# trial's press round chooses its real rate among PRESS_RATES, and a cooldown / duration skill keeps its own rate:
# models.press_use_rate). Two, not one (probe POE2T11112): a primer beside Boneshatter paid most at 0.25-0.5/s
# (POE2T11108) but read far lower at 1/s, so it never reached a trial
COMPLEMENT_RANK_RATES = (0.25, 1.0)
COMPLEMENT_LABEL = "auto: complement"
# (SYNERGY2; SYNERGY1's follow-up, approved by the manager 3 Dec) A complement TRIAL's group also gets its other supports
# (damage, speed: Heft, Rapid Attacks) chosen by the build's real score: Gems.supports_round on the trial group, a full
# sweep then weakest-slot rounds, each change kept only if the WHOLE build scores higher (its state-building supports may be
# swapped out the same way). Why: on THE USER's example (2b75d with Boneshatter as main, its state builders removed) Leap
# Slam with its 2b75d supports (Stun II, Armour Break III, Heft, Holy Descent, Rapid Attacks II) read +0.143 score at 0.5/s
# (POE2T11108), while the step kept Armour Breaker with builder supports only at +0.102 (POE2T11113): a bigger, faster hit
# fills the bar faster. In every complement trial (not only the kept one), so the choice between trials sees it.
# COMPLEMENT_SUPPORT_ROUNDS: changes a trial group gets (a search-effort setting, LOW). POE2_SEARCH_COMPLEMENT_SUPPORTS=0
# turns this part off (the before / after arm); it acts only with COMPLEMENTS on
COMPLEMENT_SUPPORTS = os.environ.get("POE2_SEARCH_COMPLEMENT_SUPPORTS", "1") != "0"
COMPLEMENT_SUPPORT_ROUNDS = 3
# (SYNERGY3, probe POE2T11153 on POE2T11151's kept Snap) A trial whose supports round changed its group is READ AGAIN from
# the step's snapshot with that final group (added whole, settled, its rate chosen from there), exactly as the kept skill
# is re-applied: the supports round's path left 2b75e's Snap + Spell Echo / Considered Casting / Ambush at +0.4327 score /
# 242,313 Full DPS, the same group added whole read +0.2404 / 199,925 (the step keeps the latter; a path-dependent settle,
# as POE2T11134's: SEARCH's). Before, the trials were compared at their path's reading, so a trial could win on a reading
# the kept build never has. 8 of 9 kept trials read the same both ways (SYNERGY2's / SYNERGY3's jsonl). One more settle
# and press per changed trial. POE2_SEARCH_COMPLEMENT_REREAD=0 is the before arm
COMPLEMENT_REREAD = os.environ.get("POE2_SEARCH_COMPLEMENT_REREAD", "1") != "0"
# (SYNERGY4, probe POE2T11167) a complement / payoff trial also reads the RANKING's best rate from the trial's start
# (Search._press_from) and keeps the higher: the press round can settle into a low answer (Armour Breaker: 0 presses where
# the ranking read +27% Full DPS at 1/s). =0: the press round's pick only
RANKED_REPLAY = os.environ.get("POE2_SEARCH_RANKED_REPLAY", "1") != "0"
# (SYNERGY4, probe POE2T11172) a trial skill left unused by the press round gets its supports round while pressed at its
# ranking's rate (Search._pressed_for_supports). =0: the supports round at whatever rate the press round left
SUPPORTS_PRESSED = os.environ.get("POE2_SEARCH_SUPPORTS_PRESSED", "1") != "0"
# (SYNERGY4, probes POE2T11171 / 11173 / 11175) a rate pressed again from a trial's `pre` re-registers the skill's press
# row first (Search._keep_rows: Build.restore puts back press_rows, and `pre` predates the row). =0: the old replay, which
# left a new skill's replayed rate dropped (read as unpressed)
PRESS_ROWS_KEPT = os.environ.get("POE2_SEARCH_PRESS_ROWS_KEPT", "1") != "0"
# (SYNERGY2, PHASE 2; THE USER, 2 Dec ~20:10: "the "main" skill [needn't] be the highest damage source. say 'armour breaker'
# is chosen as the primary skill ... a side skill can be used to consume fully broken armour and do a ton more damage")
# The side presses step's THIRD ranking: a PAYOFF beside a SETUP main: candidates whose own gem reads or consumes a state the
# main's group BUILDS (complements.payoff_relevance: game data), read through OUR models pressed beside the main exactly as
# the complement ranking reads a setup (the whole build settled: the main's buildup on the boss, the payoff's presses
# from the player-time ledger, the consumes the models end and re-time), the best PAYOFF_TRIALS trialled with their
# supports by score. A pair resting on a consume the models don't end (complements.unmodelled_consumes; since TRAIN 166 MECH131 ends
# Exploit Weakness's and Leap Slam's, SYNERGY4) is never kept (an OVERCOUNT: the state read as up its whole duration). OFF until tested
# thoroughly (THE USER: "it needs to be tested thoroughly"): POE2_SEARCH_SETUP_PAYOFF=1
SETUP_PAYOFF = os.environ.get("POE2_SEARCH_SETUP_PAYOFF", "0") == "1"
PAYOFF_TRIALS = 2  # (a search-effort setting, LOW)
PAYOFF_LABEL = "auto: payoff"
# (SYNERGY3; THE USER, 3 Dec ~17:15: "does the optimizer not look for options to put in the second weapon set? that's
# another great way to increase damage, and also another way to synergize. one weapon set is focused on lowering an
# enemy's elemental resistances, the other set uses a damaging elemental skill"; the card: "Yes, build it") A complement
# or payoff candidate the rankings skip because weapon set 1 can't use it (skeletons.usable_with: an attack whose weapon
# types set 1 doesn't hold) may be trialled FROM WEAPON SET 2: set 2 gets the first weapon setup the skill can use
# (skeletons.weapon_archetypes(swap=True): the request's set-1 weapon rules don't bind set 2), the skill's group goes on
# set 2 alone, and the gear search fills set 2's hands by the WHOLE build's score inside the budget (Gear.gear_round
# only those slots: its price weighed as every item's is). Then the trial goes on as any other (settle, press round from
# the main's time, supports by score), and the best is kept only if the build scores higher. Game rules (RESEARCH88
# R88-3, research\weapon-set-auto-swap-r88.md): using it swaps to set 2 by itself and back on the next set-1 skill,
# instantly (0.3.0), so no swap time is charged; set 2's weapon / passives apply while it's used, set-1-only lines don't;
# debuffs on the boss, Rage, charges and skill buffs carry over; a persistent skill on set 2 alone is off while set 1 is
# held (weapon_set_rules, SEARCH46, run after a keep). Only where the skeleton has no set 2 yet (one already chosen for
# a required skill: its own weapon). DEPENDS on MECHB98's weapon-swap fix (PoB's wrongWeapon read only set 1's hands:
# a set-2 skill reads 0 uses without it, so nothing is kept). OFF: POE2_SEARCH_SWAP_COMPLEMENTS=1
SWAP_COMPLEMENTS = os.environ.get("POE2_SEARCH_SWAP_COMPLEMENTS", "0") == "1"
SWAP_TRIALS = 2  # (a search-effort setting, LOW)
SWAP_SLOTS = ("Weapon 1 Swap", "Weapon 2 Swap")
PICK_REBUILD_SECONDS = 30.0  # (SLOTS1) the time a slot pick's rare may take when the end check builds it again
# (SYNERGY3; the manager 3 Dec 19:52: THE USER's own example, "one weapon set is focused on lowering an enemy's elemental
# resistances, the other set uses a damaging elemental skill", inside the card "Yes, build it") With SWAP_COMPLEMENTS, a
# DEBUFF / SETUP group the build already holds and set 1 can use (a cast curse: AppliesCurse; a Mark; an EXPLICIT
# Exposure / Armour Break builder: complements.builds) may move to weapon set 2 with a weapon chosen to BOOST it. Cost
# guard (search time): the set-2 setups the skill allows (skeletons.weapon_archetypes(swap=True)) are ranked first by
# RELEVANCE from the game's data (how many affix groups the type's bases can roll, plus implicit / unique lines, name the
# debuff: SWAP_BOOST_LINES), and only the best SWAP_BOOST_TYPES (> 0 relevance) are trialled for real: the group on set 2
# alone, the cheapest item in, then the gear round on set 2's slots by the whole build's score (its rare builder picks
# the boosting affixes if they pay). Persistent skills (a Blasphemy curse aura) never move: on set 2 alone they are off
# while set 1 is held (R88-3). Kept only if the build scores higher; its seconds and evaluations in swap_boost_rows
SWAP_BOOST_TYPES = 2  # (a search-effort setting, LOW)
SWAP_BOOST_LINES = {"Curse": r"\bcurse", "Mark": r"\bmarks?\b", "Exposure": r"\bexposure\b",
                    "Armour Break": r"\bbreaks? (?:\w+ )?armour|\barmour break"}
# (SYNERGY4; MECH132's POE2T10722 via the manager 4 Dec 04:07: THE USER's "leap slam to prime an enemy for stun, boneshatter
# uses the primed stun" needs a THIRD piece: Leap Slam's big stun (+500% more Heavy Stun buildup) applies only while the
# boss's armour is FULLY BROKEN and Leap Slam can't break armour, so alone it Heavy Stuns the boss ~4% of the fight, under
# the 5% cutoff: read 0) A TWO-STEP SETUP: a first-step candidate X (a complement or payoff the rankings read) that itself
# READS a state the build doesn't hold all fight (complements.payoff_reads on X's own gem, minus what X builds itself:
# Leap Slam reads Fully Broken Armour; Boneshatter reads Heavy Stun) is trialled TOGETHER with a builder Y of that state
# (Armour Breaker / Sunder for Leap Slam; Leap Slam for Boneshatter): both groups added, both press rates chosen by the
# press round from the main's time, supports by score for each, read as the kept pair is re-applied. Cost guard: X in the
# rankings' score order, CHAIN_FIRST of them; Y ranked by RELEVANCE from the game data only (its stats / types building
# X's open state: EXPLICIT builders first, then PoB's own what-if Full DPS), CHAIN_SECOND a first step, CHAIN_TRIALS
# pairs a step; each row carries its seconds and evaluations. Kept only if the pair scores above the start AND above the
# step's best single trial, both buttons within the request's cap and both used > 0 a second. OFF until gated:
# POE2_SEARCH_SETUP_CHAIN=1 (with COMPLEMENTS or SETUP_PAYOFF on: it chains their rankings)
SETUP_CHAIN = os.environ.get("POE2_SEARCH_SETUP_CHAIN", "0") == "1"
# (SYNERGY6; the manager's 5 Dec 15:43 order, from SYNERGY5's tip gates POE2T11180-11188) The complement / payoff / chain
# step run ONCE on the FINISHED build, in finalize (Search.complement_finish), with its own time share of the run
# (run.py COMPLEMENT_FINISH_SHARE), instead of inside every search round. Inside the rounds it ran on half-made builds
# (2b75d seed 0: best 216 DPS after round 1), finished in 0 of 12 line tasks, kept nothing and took the gear / regrow
# steps' time: ON x0.06 / x0.38 / x0.36 of OFF; on a finished build (5f4e2f03ca, POE2T11194) it found Stampede +53.5%.
# The per-round step stays behind its own switches (COMPLEMENTS / SETUP_PAYOFF / SETUP_CHAIN, OFF). OFF:
# POE2_SEARCH_COMPLEMENTS_AT_FINISH=1 turns it on
COMPLEMENTS_AT_FINISH = os.environ.get("POE2_SEARCH_COMPLEMENTS_AT_FINISH", "0") == "1"
# (SYNERGY7, RANKED_FALLBACK; from POE2T13230, the step uncut on 2b75d s0's finished build: +29.8% Full DPS, but 4,894
# evaluations, ~4x what the finish share buys) A deadline that cuts the step after its rankings and before a trial rose
# kept NOTHING, though each ranking read is already a real settle of the WHOLE build with the candidate pressed (13230:
# Armour Breaker's ranking read 343,879 Full DPS, +28.0%; its trial +29.1%). Now, when no trial rose, the best ranked
# candidate not trialled whose ranking read rose (used > 0 a second) is put back as its ranking read it (its state
# supports, its ranked rate) and kept if the score still rises, its button fits the request's cap and its group consumes
# no state our models never end. A few settles, as the step's own re-apply of a cut trial. OFF:
# POE2_SEARCH_COMPLEMENT_RANKED_FALLBACK=1
RANKED_FALLBACK = os.environ.get("POE2_SEARCH_COMPLEMENT_RANKED_FALLBACK", "0") == "1"
# (SYNERGY6; THE USER's synergy priority via the manager 5 Dec 18:19) GENERIC READS: the complement ranking also offers
# the builders of Shock, Exposure, Withered and Fully Broken Armour where the main's OWN damage types gain from them
# (complements.GENERIC_READS / damage_reads: the game's definitions, PoB's per-type output), though the main names none
# of them; ranked after the main's own states. OFF: POE2_SEARCH_COMPLEMENT_GENERIC=1 (a gate measures it beside the
# finish-only step)
COMPLEMENT_GENERIC = os.environ.get("POE2_SEARCH_COMPLEMENT_GENERIC", "0") == "1"
# (SYNERGY8, 12 Dec; the manager 11 Dec 08:30 on BUILDTEST7 F8a: "A named main that needs a resource must get a source
# searched (a corpse maker, a charge generator) before delivery: that's a complement search exactly") A STARVED NAMED
# MAIN: the request names the main, the build's damage misses the named main's involvement floor (or there is none),
# and the main's group READS a resource it consumes (complements.main_reads: Corpse, a charge kind, Remnant,
# Infusion). bt7 (Raise Zombie, a lone boss) delivered at 1.3 DPS: "no Power Charge reaches it and no corpse is there".
# Then finalize runs the complement step's trials (complement_finish's machinery) for THOSE states only, in its own
# small time box, even with every helper switch off: one helper that makes the resource, kept only if the score rises.
# The models price it as for any trial (assumptions.zombies_alive: conditions.charges_reaching from every source, the
# corpse supply). Narrow on purpose: it fires only on a starved named main, so the general step's cost question (the
# A/B in scratch/synergy8/ab) doesn't apply. POE2_SEARCH_STARVED_SOURCES=0 turns it off.
STARVED_SOURCES = os.environ.get("POE2_SEARCH_STARVED_SOURCES", "1") != "0"
STARVED_STATES = ("Corpse", "Power Charges", "Frenzy Charges", "Endurance Charges", "Remnant", "Infusion", "Decay",
                  "Detonation")  # (GEMR22: a Calculated Traps main waits for a Detonator; complements "Detonation")
# its time box (a search-effort setting, LOW, not measured): past finalize's plan, so a starved build's run ends up to
# this much late (a build at ~0 for want of a resource is worth it; the trace names it)
STARVED_SECONDS = 90.0
# (GEMR24's row 1, GEMR23's FOR SEARCH: the free-main feeder gap) a main that scores ~0 until ANOTHER skill feeds it
# (Eviscerate's Frenzy Charges after mech-r1 b08a0e513; any main whose own game data reads a STARVED_STATES state:
# complements.main_reads) was screened with its greedy supports alone, so the open screen ranked it ~0 and it never
# made the shortlist; and once in, starved_reads fired only for a NAMED main. With this on: a request that names no
# main treats the setup's own main (Search.skeleton.main_skill) as the main whose feed is checked (starved_reads,
# reads_a_resource, so the run's "starved makers" step and finalize's starved_finish both fire for it), and the screen
# (screen_task) tries a starved setup with its best feeder (starved_finish: the persistent makers, then the side-press
# trials for its starved states alone), kept only if the score rises, so the setup ranks with its feeder.
# POE2_SEARCH_FREE_MAIN_FEEDERS=0: as before (a named main only; the screen ranks greedy supports alone)
FREE_MAIN_FEEDERS = os.environ.get("POE2_SEARCH_FREE_MAIN_FEEDERS", "1") != "0"
# the screen's time box for that feeder trial, per starved setup (a search-effort setting, LOW, not measured; only
# setups whose main reads a starved state pay it)
FREE_MAIN_FEEDER_SECONDS = 20.0
# (GEMR24, STARVED_CHAINS) the screen's extra box for the two-skill chain on top of it (POE2T31373: a pair trial took ~35 s
# on the server, so the 20 s box was cut before any chain; a search-effort setting, LOW; only a starved setup pays it)
STARVED_CHAIN_SECONDS = 40.0
# (GEMR24 row 2, GEMR23's FOR SEARCH: Eviscerate's Frenzy) STARVED CHAINS: a starved main whose resource only a TWO-skill
# chain makes (Engage grants a Frenzy Charge only on hitting a Parried enemy: it needs a Parry maker beside it) found no
# single feeder, because the starved step ran the complement ranking with the chain step off (_starved_rankings). With
# this on, the starved step (starved_finish, and so the screen's screen_feeder and finalize's waiting supports) also runs
# SYNERGY4's chain round (_chain_round: a ranked first step whose own gem reads an open state, then that state's makers,
# CHAIN_TRIALS trials), but only when no single feeder trial rose (the search-effort budget: a chain costs two groups'
# trials). The chain is kept only if it beats the start, as every side trial. POE2_SEARCH_STARVED_CHAINS=0 turns it off
# (FREE_MAIN_FEEDERS / STARVED_SOURCES off turn the whole step off).
STARVED_CHAINS = os.environ.get("POE2_SEARCH_STARVED_CHAINS", "1") != "0"
_CHAIN_ONLY_IF_NO_SINGLE = False  # (set by _starved_rankings for its call only)
# (SYNERGY8, the manager 12 Dec 07:11 item 2; probe POE2T20406 on bt7: the supports were picked while the starved Raise
# Zombie counted 0 zombies, serving a 1.3 DPS Ignite; Sacrifice kept at finalize gave 21.0, then ONE supports pass 56.9,
# PoB's per-zombie 87.6 -> 314) the persistent makers of a starved named main's resource (starved_persistent) also tried
# INSIDE the search, a step before the supports step each pass ("starved makers"), so the supports, tree and gear are
# chosen around a fed main. Only when starved_reads fires (a named main reading a resource nothing makes): no PoB call
# otherwise. POE2_SEARCH_STARVED_EARLY="0" turns it off (STARVED_SOURCES off turns both off).
STARVED_EARLY = os.environ.get("POE2_SEARCH_STARVED_EARLY", "1") != "0"
# (GEMR23; GEMR22's FOR SYNERGY, the manager's 17 Dec 07:55 row 1, THE USER's complements rule) WAITING SUPPORTS: a
# support whose own stats read a STARVED_STATES state (Calculated Traps / Planned Fuse wait for a Detonator: complements
# "Detonation") scores x0 in the supports step while no gem of the build makes that state, so a main the SEARCH picked
# (no main named: the starved step above never fires) never got one. finalize tries each such support TOGETHER with its
# best feeder (Search.waiting_support_finish: the support in the main group, then the starved step's persistent makers
# and complement ranking on its states), scored on the whole build, kept only if the pair beats the build as it was.
# Fires only where a waiting support is on offer to the main (a trap / grenade main for these two): no PoB call
# otherwise. POE2_SEARCH_WAITING_SUPPORTS=0 turns it off.
WAITING_SUPPORTS = os.environ.get("POE2_SEARCH_WAITING_SUPPORTS", "1") != "0"
WAITING_TRIALS = 2  # (a search-effort setting, LOW: the waiting supports tried a finish)
WAITING_SECONDS = 90.0  # (its time box past finalize's plan, as STARVED_SECONDS; LOW, not measured)
# (GEMR26, GEMR25's Eviscerate design step 3; MECHR26's steps 1-2 on mech-r1 fbe883923: models.PARRY_PLAY) a starved
# main whose off hand holds a Shield that grants no Parry: the best Parry-granting Buckler / Targe base put in it (the
# skill in its implicit: Context.granting_bases), "parry anyway" set where the branch has it, the starved feeder trials
# run again on it; kept only if the build scores above where it started, else everything goes back (parry_gear_finish)
PARRY_GEAR_TRIAL = os.environ.get("POE2_SEARCH_PARRY_GEAR", "1") != "0"
PARRY_GEAR_OPTIONS = 2  # (a search-effort setting, LOW: the Parry bases tried, best by its own put score first)
PARRY_GEAR_RANKED = 8  # (a search-effort setting, LOW: the Parry bases put in to rank them, in the slot's own order)
PARRY_SLOT = "Weapon 2"
CHAIN_FIRST = 2  # (a search-effort setting, LOW)
CHAIN_SECOND = 2  # (a search-effort setting, LOW)
CHAIN_TRIALS = 2  # (a search-effort setting, LOW)
CHAIN_LABEL = "auto: setup chain"
# (SYNERGY4, probes POE2T11166 / 11171) a pair's rates are also read on a JOINT grid directly from the trial's start
# (CHAIN_GRID for each piece, plus its ranking's rate; Search._chain_press); the higher of that and the plain press round
# is kept. =0: plain only
CHAIN_JOINT = os.environ.get("POE2_SEARCH_CHAIN_JOINT", "1") != "0"
CHAIN_GRID = (0.25, 0.5, 1.0, 2.0)  # (SYNERGY4) the joint grid's rates a second for each piece (search effort, LOW; 0.25:
# POE2T11173, Leap Slam's best alone beside a breaking main)
# (SEARCH25, A36-14) a granted pressed skill tried in Full DPS on the finished build (Search.include_granted)
GRANTED_PRESS = os.environ.get("POE2_SEARCH_GRANTED_PRESS", "1") != "0"
# (ROLES1; Search.required_damage_group's note) a required damaging skill stays in Full DPS at its own use rate
REQUIRED_DAMAGE_IN = os.environ.get("POE2_SEARCH_REQUIRED_DAMAGE_IN", "1") != "0"
# (SEARCH40; MECHB60's 25971950, the manager's 24 Nov 17:01 item 6) Twister consumes the Whirlwinds of the build's own
# Whirling Slash / Whirlwind Lance presses (models.twister_consume_model; no press, no gain), and nothing gave a Twister build
# such a group: a player who takes Twister plays to feed it (CLAUDE.md's rate rule), so the finished build tries each legal
# feeder as a side group (a skill slot and a button within the request's cap), its press rate chosen by the press round
# (real-scored rates, PRESS_RATES), kept only if the build scores higher; the play guide's press row gives the DPS without /
# with it. FEEDER_SECONDS: LOW, a time budget. POE2_SEARCH_FEEDER=0 turns it off
FEEDER_ROUND = os.environ.get("POE2_SEARCH_FEEDER", "1") != "0"
FEEDER_SECONDS = 60.0
# (SEARCH45, the manager's ruling 28 Nov 02:03: "THE FINISH MUST SETTLE") one pass of the finished-state scoring steps
# didn't leave every build at rest: 2b75e's reference read x1.215 on a second pass (174,402 vs 143,558, POE2T9369), b14
# x1.000. The finish runs its pass again until one moves the score (ln) and the DPS by under FINISH_REST, at most
# FINISH_PASSES passes in all; the result says how many it took (finish_to_rest). An under-finished delivered build is
# an UNDERCOUNT the user sees.
FINISH_PASSES = 4
# (SEARCH73: models.LEDGER_PIN's note) the finish compares the time ledger's contested orders; "0": off (as before)
LEDGER_PIN = os.environ.get("POE2_SEARCH_LEDGER_PIN", "1") != "0"
FINISH_REST = 0.001  # (0.1%: the manager's)
# (FINALIZE9; the manager 12 Dec 11:06, THE USER: DPS first) THE FINISH THAT DIDN'T SETTLE was mostly a finish CUT AFTER ONE
# PASS OF ITS OWN: all 10 of FINALIZE8's unsettled A/B runs (bt11 / bt3, 300 s, 1 worker) read "passes 2, cap 4, cut by the
# run's time limit" (the first reading is the earlier step's pass, done=1), so the lower-of-two guard saw ONE move, A -> B,
# and put A back whenever B was higher: bt11 seed 4 delivered 2,413 where B read 6,738. The flip probe on that build
# (POE2T24150 / 24151, scratch/finalize9/flip_bt11s4_*.json) shows B is no alternation: the pass turned on Ignited / Shocked
# and Crossbow Shot's 0.5/s press (its reload model), then the build stayed at 6,732 for 5 more passes, on both bases. One
# move is no evidence of a cycle. So a cut that would put the earlier state back after a single pass of its own first runs
# ONE MORE pass (the confirm pass, its light form past the hard end: press_end holds the rates there): at rest -> the
# settled state is delivered; still moving -> the lower of the last two, as before (the overcount guard holds). The plan
# reserves one more finish pass for it (tail_costs.CONFIRM_PASS). POE2_SEARCH_FINISH_CONFIRM=0: as before.
FINISH_CONFIRM = os.environ.get("POE2_SEARCH_FINISH_CONFIRM", "1") != "0"
# (FIXUP13; AUDIT106 A67-505, an OVERCOUNT hazard) a private build ALTERNATES between two states each time the models
# are applied (0.09% apart, under UPKEEP_REST, so the rest loop's own cycle guard never sees it; PERF190's
# POE2T35470 / 35471). The finish compares PASS ends, so when a pass holds an even number of applies every pass ends on
# the same phase and reads "at rest" on whichever phase the apply count lands it: WEIGH_REST's fewer applies delivered
# the higher one. So the delivered state is probed: one more apply (the models re-applied once, exactly what flips it);
# if it moves (by over FINISH_CYCLE_TOL) a second apply follows. Back where it started: a 2-cycle, and the LOWER of the
# two states is delivered, whatever phase the passes ended on. Not back (a slide, or a longer cycle): the lowest of the
# three readings (the cautious reading, as A67-216's three). Not moved: at rest, nothing put back. A stand-in search with
# no models (no assumptions.apply) or no snapshot: as before. POE2_SEARCH_FINISH_CYCLE=0: off.
FINISH_CYCLE = os.environ.get("POE2_SEARCH_FINISH_CYCLE", "1") != "0"
FINISH_CYCLE_TOL = 1e-6  # (state.EPSILON: a move below it is numeric noise; the flip it must see is 9e-4)


def _finish_moved(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """(FIXUP13) Two (score, DPS) readings apart by over FINISH_CYCLE_TOL (the score absolutely, as it is a log; the DPS
    relatively)."""
    return abs(a[0] - b[0]) > FINISH_CYCLE_TOL or abs(a[1] - b[1]) > FINISH_CYCLE_TOL * max(abs(a[1]), abs(b[1]), 1e-12)


def finish_cycle_probe(search: "Search") -> dict | None:
    """(FIXUP13, A67-505: FINISH_CYCLE's note) Probe the state the finish delivers for a per-apply cycle and deliver the
    lowest state it passes through. Returns {"readings": [(score, DPS) ...], "kept": i, "found": "rest" | "2-cycle" |
    "moving"} (also search.finish_cycle), or None when not probed."""
    build = search.build
    models_ = getattr(search, "assumptions", None)
    if (not FINISH_CYCLE or models_ is None or not callable(getattr(models_, "apply", None))
            or not callable(getattr(build, "snapshot", None)) or not callable(getattr(build, "restore", None))):
        return None
    gems = getattr(search, "gems", None)
    owned = all(callable(getattr(gems, f, None)) for f in ("owner_state", "put_incumbent"))

    def save():  # (settle_cycle's keep: the build, then the conditions' and assumptions' own attributes)
        if owned:
            return {"snap": build.snapshot(), "conditions": gems.owner_state(getattr(search, "conditions", None)),
                    "assumptions": gems.owner_state(models_)}
        return {"snap": build.snapshot()}

    def put(state):
        if owned:
            gems.put_incumbent(state)
        else:
            build.restore(state["snap"])

    def reading() -> tuple[float, float]:
        return getattr(build, "score", 0.0), build.objective.dps(build.stats)

    readings, states = [reading()], [save()]
    models_.apply()
    readings.append(reading())
    found = "rest"
    if _finish_moved(readings[0], readings[1]):
        states.append(save())
        models_.apply()
        readings.append(reading())
        found = "moving" if _finish_moved(readings[0], readings[2]) else "2-cycle"
    states.append(None)  # (the current state: nothing to put back)
    if found == "rest":
        kept = len(readings) - 1
    else:
        kept = min(range(len(readings)), key=lambda i: (readings[i][1], readings[i][0]))
        if states[kept] is not None:
            put(states[kept])
    out = {"readings": readings, "kept": kept, "found": found}
    search.finish_cycle = out
    return out


def finish_cycle_note(probe: dict | None) -> str | None:
    """(FIXUP13) The "Not finished" / trace text for a probe that found the delivered state still moving per apply."""
    if not probe or probe["found"] == "rest":
        return None
    dps = [r[1] for r in probe["readings"]]
    what = ("the models alternate between two states each time they are applied" if probe["found"] == "2-cycle"
            else "the models still move each time they are applied")
    return (f"the finish's delivered state was probed with the models applied again: {what} (DPS "
            + " -> ".join(f"{d:,.1f}" for d in dps) + f"); the lowest, {dps[probe['kept']]:,.1f}, is delivered (the "
            "overcount guard: no phase the pass count lands on reads higher)")


def finish_to_rest(search: "Search", one_pass, done: int = 0, hard: "FinalizeClock | None" = None,
                   ahead: float = 0.0, confirm_ahead: float | None = None) -> list[float]:
    """Run `one_pass` (the finished-state scoring steps) until a pass moves build.score by under FINISH_REST and the DPS
    by under FINISH_REST of itself, at most FINISH_PASSES passes counting the `done` ones already run (whose reading is
    the start). search.finish_passes gets the count; returns the DPS after each pass run here.

    (SEARCH46, THE MANAGER'S INTERIM RULING 28 Nov 03:45) A finish that does not come to rest within the cap takes the
    LOWER of its last two readings (by DPS, then score), labelled "the finish did not settle: two states, the lower
    shown" with both: the build state before the capped last pass is kept (Build.snapshot) and put back when the last
    pass read higher, so no overcount comes from where the pass count happens to land (2b75e: 149,041 / 146,310).

    (FINALIZE3, F41) `hard`: finalize's hard end. Past it, the next pass is the capped last one (at least one pass runs
    here, and the lower-of-two rule above holds as at the cap: the guard is never skipped); search.finish_cut is True when
    the hard end, not the cap, ended passes that hadn't come to rest.

    (FINALIZE9; AUDIT90 A67-219, the manager 12 Dec 11:51) the confirm pass runs only when `confirm_ahead` (a SLOW pass,
    tail_costs.confirm_cost's ~90th percentile, + the export after it; default `ahead`) still ends by the hard end;
    otherwise the guard below decides on the readings it has. (A67-216) Not at rest after the confirm pass, the LOWEST
    of the three readings is delivered (the pre-move state put back when it is the lowest), so a 3-cycle or a slide
    reads no higher than before the confirm pass did."""
    build = search.build
    if confirm_ahead is None:
        confirm_ahead = ahead
    def reading() -> tuple[float, float]:
        return getattr(build, "score", 0.0), build.objective.dps(build.stats)

    last = reading() if done else None
    passes, readings, prev = done, [], None
    before_last = None  # (the state of the reading `last`, kept before the capped last pass only)
    cut = False
    confirm = False  # (FINALIZE9: the confirm pass is the next one)
    first = None  # (FINALIZE9, A67-216: the pre-move reading and its state, kept through the confirm pass)
    search.finish_confirmed = None
    timed_stop = HARD_TAIL and hard is not None and hard.end is not None and hasattr(build, "snapshot")
    while passes < FINISH_PASSES:
        # (PERF186 row 3, HARD_TAIL; the manager 18 Dec 09:19) once a pass has run here and another would end past the
        # hard end, the passes stop and the lower-of-two guard below decides on the two readings it has (the state before
        # the last pass is kept for it): the capped last pass is not run past the end (POE2T32788, run1: a 132 s pass
        # from 17 s before the hard end ran 115 s past it). At least one pass runs here, as before.
        if timed_stop and not confirm and passes > done and last is not None and hard.past(ahead):
            rested, cut = False, True
            break
        # (FINALIZE3; FINALIZE6: `ahead`, one pass's light cost: a pass that would end past the hard end is the last)
        final = confirm or passes + 1 == FINISH_PASSES or (hard is not None and hard.past(ahead) and passes > 0)
        if (final or timed_stop) and last is not None and hasattr(build, "snapshot"):
            before_last = build.snapshot()
        one_pass()
        passes += 1
        now = reading()
        readings.append(now[1])
        if last is not None and abs(now[0] - last[0]) < FINISH_REST and abs(now[1] - last[1]) <= FINISH_REST * abs(last[1]):
            rested = True
            if confirm:
                search.finish_confirmed = "at rest"
            break
        prev, last = last, now
        if final and passes < FINISH_PASSES:
            # (FINALIZE9) one pass of its own that moved the build UP: no cycle seen, so one more before the guard
            moves = len(readings) - (0 if done else 1)  # (the moves this call has seen between two readings)
            if (FINISH_CONFIRM and not confirm and moves < 2 and prev is not None
                    and (prev[1], prev[0]) < (last[1], last[0])):
                if hard is None or not hard.past(confirm_ahead):  # (A67-219: only when a slow pass fits)
                    first = (prev, before_last)
                    confirm = True
                    continue
                search.finish_confirmed = "did not fit"
            elif confirm:
                search.finish_confirmed = "still moving"
            rested, cut = False, True
            break
    else:
        rested = False
    # (2b75e, POE2T9381 / 9390: 143,558 -> 174,402 -> 149,041 -> 146,310, never at rest: the final choices move the
    # boss to 3.3 m and grant Freeze, the next conditions round takes Freeze away and the play choices move it to 2 m;
    # the result says so rather than call the last pass a settled reading)
    note = None
    if not rested and prev is not None:
        # (FINALIZE9, A67-216: with the confirm pass, the pre-move state is a candidate too) the lowest reading's state
        current = object()
        candidates = ([first] if first is not None else []) + [(prev, before_last), (last, current)]
        low_reading, low_state = min(candidates, key=lambda c: (c[0][1], c[0][0]))
        if low_state is current or low_state is None:
            shown = last
        else:
            build.restore(low_state)
            shown = low_reading
        others = [r for r, _ in candidates if r is not shown]
        many = len(candidates) > 2
        lower = (("the lowest" if many else "the lower") if all(shown[1] <= r[1] for r in others)
                 else "the LAST (the lower could not be put back)")
        note = (f"the finish did not settle: {'three' if many else 'two'} states, {lower} shown (DPS {shown[1]:,.0f} "
                f"shown; the other state{'s' if many else ''} read " + " and ".join(f"{r[1]:,.0f}" for r in others)
                + f"; passes {passes}, cap {FINISH_PASSES}" + (", cut by the run's time limit" if cut else "") + ")")
    # (SEARCH73: models.LEDGER_PIN's note) the time ledger's contested order chosen by the score, then one more pass in
    # the chosen order so the finished-state steps read it (it counts against no cap: a reading, not a settle)
    compare = getattr(search, "ledger_compare", None)
    if callable(compare) and (chosen := compare()) and chosen.get("changed"):
        one_pass()
        passes += 1
        readings.append(reading()[1])
    # (FIXUP13, A67-505: FINISH_CYCLE) last, on the state delivered: a per-apply cycle the pass ends can't show
    search.finish_cycle = None
    search.finish_cycle_note = finish_cycle_note(finish_cycle_probe(search))
    search.finish_passes, search.finish_at_rest, search.finish_readings = passes, rested, readings
    search.finish_cut = cut
    search.finish_note = note
    return readings


# (FINALIZE6; the manager 12 Dec 01:41: a delivered build never changes after the finishing check; POE2T20733) the play
# guide re-scores the build in place (FINALIZE4's fresh base, 056825baa: set_config({}) + an assumptions pass; and each
# trial again), with the finalize search's carried state: POE2T20733's finish came to rest at -20.448 (Full DPS ~663) and
# the guide's re-score left it at -58.595, its named main at 0 DPS (Full 83.2), exported and delivered so. The same code
# scored from scratch reads 662.9 through 6 settles and the guide's re-score (POE2T20735, scratch/finalize6/
# settle_probe.py): the drop is in the carried state, not the code. So the build is snapshotted before the guide; when the
# guide moved the score, the snapshot goes back and the guide runs again on the delivered state (fresh_base off: its
# headline is the delivered number), and the snapshot goes back again if that moved it too. A put-back that doesn't read
# the finishing check's score is named in "Not finished". POE2_SEARCH_GUIDE_KEEPS=0: as before (the guide's state kept)
GUIDE_KEEPS = os.environ.get("POE2_SEARCH_GUIDE_KEEPS", "1") != "0"
# (PERF190 row 2; PERF189's POE2T35446, THE USER's build: finalize ran 840 s past a 300 s hard end) past the hard end, two
# steps that are not overcount guards are skipped with a "Not finished" row instead of run whole: the final choices before
# the fills (Search.final_choices keeps a choice only when the score rises, so skipping it can only under-read; 143.9 s
# there; the finish pass's own choices already stop at once past the end) and the play guide's second reading
# (guide_on_delivered; ~62 s of its 124.8 s). The finish passes (their minimum of two: the manager 20 Dec), the budget
# guards and the reload check still run. POE2_SEARCH_LATE_SKIPS=0: as before.
LATE_SKIPS = os.environ.get("POE2_SEARCH_LATE_SKIPS", "1") != "0"
# (PERF190 row 2) late_readings: past the hard end, the pre-fill block's play / resolve and the finish pass's conditions /
# play / resolve take their readings without making their choices again. OFF BY DEFAULT, FOR THE MANAGER'S RULING: the
# choices sit inside the finish passes (the overcount guard), and unlike final_choices they don't keep only a rise. Same
# code, a private build, 300 s hard end: ON (POE2T35459) finalize 597.0 s; OFF (POE2T35460) 1,072.3 s. The pass that skips the choices read +0.04% higher than the one that made them, and the lower-of-two guard
# delivered it: a small OVERcount, inside the finish's own at-rest tolerance (FINISH_REST 0.1%). POE2_SEARCH_LATE_READINGS=1: on.
LATE_READINGS = os.environ.get("POE2_SEARCH_LATE_READINGS", "0") == "1"


def guide_dps_only_on() -> bool:
    """(PERF192) POE2_GUIDE_DPS_ONLY, read at call time ("0": as before): the play guide's trials keep the
    delivered build's defence floors (Search.floors_held). They read the DPS alone, but a trial that adds or drops a
    part-time effect made its settle read the floors again with every effect off, up to three states settled off and on:
    THE USER's build spent 132 of the guide's 222 s past the hard end on one row, "Skeletal Warrior: set to 3 minions"
    (POE2T37063)."""
    return os.environ.get("POE2_GUIDE_DPS_ONLY", "1") != "0"


def _guide_rows(search: "Search", fresh_base: bool | None = None) -> tuple[list[dict], list]:
    search.floors_held = guide_dps_only_on()
    try:
        play = play_guide.guide(search, fresh_base)  # "How to play it": the DPS without each condition the player or fight decides
    finally:
        search.floors_held = False
    play += search.press_guide_rows()  # (and each chosen press rate, without it / with it)
    play += search.upkeep_guide_rows()  # (SEARCH41: and each kept-up side skill's casts, without it / with it)
    play += search.lived_hits_rows()  # (MISSING13, U272: and the gains when hit, if you live through every hit)
    play += search.gear.filler_rows()  # (and each filler: no item raised the score in its slot)
    open_sockets = search.gems.open_sockets()  # (SEARCH34: each open support socket and why, a warning)
    play += search.gems.open_socket_rows(open_sockets)
    play += search.gems.dead_support_rows()  # (SEARCH70: a support worth nothing that stayed, a warning)
    play += _quest_rows(search)  # (QUEST1: each quest-locked passive the build holds, labelled)
    return play, open_sockets


def _quest_rows(search: "Search") -> list[dict]:
    """(QUEST1; THE USER 14 Dec, "Offer them, labelled") the play guide's row for each passive the game hides until a
    quest is done (builder/data/quest_nodes.py). A listing only: a failure never breaks the guide."""
    from builder.data import quest_nodes

    try:
        passives = search.build.call("facts", fields=[]).get("passives") or []
    except Exception:
        return []
    return quest_nodes.guide_rows(passives, _guide_dps(search.build))


GUIDE_RERUN_SHARE = 0.005  # (FINALIZE7: SETTLE_NOTE_SHARE's 0.5%, the manager 12 Dec 02:48 (2))
GUIDE_RERUN_ALWAYS = os.environ.get("POE2_SEARCH_GUIDE_RERUN_ALWAYS", "0") == "1"


def _guide_dps(build: Any) -> float:
    """(FINALIZE7) The build's boss DPS as scored now (0 with no objective: a stand-in build)."""
    objective = getattr(build, "objective", None)
    try:
        return float(objective.dps(build.stats)) if objective is not None else 0.0
    except Exception:
        return 0.0


def guide_on_delivered(search: "Search", trace: list, hard: "FinalizeClock | None" = None) -> tuple[list[dict], list]:
    """(FINALIZE6) The play guide's rows and the open sockets, the build left in the state the finishing check
    delivered (GUIDE_KEEPS). (PERF190 row 2, LATE_SKIPS) Past finalize's hard end (`hard`), a guide that moved the state
    is not run a second time: the delivered state goes back (the headline is the finishing check's, as always), the
    first guide's rows are kept as read, and a "Not finished" row says they were read on the moved state. (PERF192, from
    SEARCHB36's 0676f65e6) The same when a second reading, as long as the first, would end past it."""
    build = search.build
    if not GUIDE_KEEPS or not hasattr(build, "snapshot"):
        return _guide_rows(search)
    checked = build.score
    dps_checked = _guide_dps(build)
    snap = build.snapshot()
    began = clock.now()
    play, open_sockets = _guide_rows(search)
    took = clock.now() - began
    if abs(build.score - checked) <= EPSILON:
        return play, open_sockets
    moved, dps_moved = build.score, _guide_dps(build)
    build.restore(snap)
    # (FINALIZE7; the manager 12 Dec 02:48 (2): POE2T20740 spent 12.0 s on a second guide for 5.9536 -> 5.9536) a move
    # of at most GUIDE_RERUN_SHARE (0.5%, SETTLE_NOTE_SHARE) of the DPS and of the score: the state is put back, the
    # guide's rows kept as read, no second guide; the trace says so. POE2_SEARCH_GUIDE_RERUN_ALWAYS=1: as FINALIZE6
    if LATE_SKIPS and hard is not None and hard.past(took):
        hard.cut(build, "play guide", (
            f"the run's time limit came before the play guide could be read again on the delivered build: its first "
            f"reading moved the build (DPS {dps_checked:,.0f} -> {dps_moved:,.0f}), so the delivered state was put back "
            f"(now {_guide_dps(build):,.0f}) and the guide's rows are the ones read on the moved state"), trace)
        return play, open_sockets
    if (not GUIDE_RERUN_ALWAYS and abs(moved - checked) <= GUIDE_RERUN_SHARE * max(abs(checked), 1.0)
            and abs(dps_moved - dps_checked) <= GUIDE_RERUN_SHARE * max(abs(dps_checked), 1e-9)):
        trace.append([f"play guide: its re-score moved the score {checked:.4f} -> {moved:.4f} (DPS {dps_checked:,.2f} -> "
                      f"{dps_moved:,.2f}, within {GUIDE_RERUN_SHARE:.1%}); the delivered state put back, the guide's rows "
                      f"kept as read (no second guide; now {build.score:.4f})", round(build.score, 4)])
        if abs(build.score - checked) > EPSILON:
            unfinished.note(build, "finalize", "play guide", detail=(
                f"the play guide's re-score moved the build (score {checked:.4f} at the finishing check, {moved:.4f} "
                f"after the guide) and putting the checked state back reads {build.score:.4f}: the delivered number "
                "may differ from the finishing check's"))
        return play, open_sockets
    play, open_sockets = _guide_rows(search, fresh_base=False)
    again = build.score
    if abs(again - checked) > EPSILON:
        build.restore(snap)
    trace.append([f"play guide: its re-score moved the score {checked:.4f} -> {moved:.4f}; the delivered state put back "
                  f"and the guide read on it ({again:.4f}" + (", put back again" if abs(again - checked) > EPSILON else "")
                  + f"; now {build.score:.4f})", round(build.score, 4)])
    if abs(build.score - checked) > EPSILON:
        unfinished.note(build, "finalize", "play guide", detail=(
            f"the play guide's re-score moved the build (score {checked:.4f} at the finishing check, {moved:.4f} after "
            f"the guide) and putting the checked state back reads {build.score:.4f}: the delivered number may differ "
            "from the finishing check's"))
    return play, open_sockets


def finish_note_entry(note: str) -> dict:
    """(SEARCH59; JEWEL14's POE2T0345 via the manager 3 Dec 19:29: a gate whose finish did not settle crashed writing its
    result and lost the run) finish_to_rest's note as an assumption entry, as every other entry of the result's
    "assumptions" is (label / value / basis / confidence): run.Run.result, Run.unfinished_rows and report.checklist read
    them by key, and the plain string SEARCH46 appended raised a TypeError there."""
    return {"label": "The finish did not settle", "value": note,
            "basis": "the last finishing passes alternated between two states and never came to rest within the pass cap; "
                     "the lower one is delivered (SEARCH46, the manager's ruling 28 Nov 03:45)",
            "confidence": "LOW"}


# (SEARCHB45; THE MANAGER's ruling 21 Dec 22:45 on SEARCHB44's question) finalize settles the state it delivers to rest and
# delivers THAT reading, labelled, inside the hard end. Before, a finish whose last pass ended one settle short of rest
# delivered the unrested number: run1fixed three times 0.5% under its DPS at rest (POE2T36731,
# 36732, 36738; SEARCHB44's sweep: 9 of 88 saved results sat more than 0.5% below their own at-rest reading, none more
# than 0.5% above). POE2_SEARCH_DELIVER_AT_REST=0: as before
DELIVER_AT_REST = os.environ.get("POE2_SEARCH_DELIVER_AT_REST", "always") != "0"
DELIVER_ROUNDS = 4  # settles at most (the four builds above rested in 1-2)
# (PERF192 row 5) POE2_SEARCH_DELIVER_AT_REST=always, the default ("1": inside the hard end alone): past it too, with at most this
# many plain settles (~3 CPU s each) and no weighing: past it nothing was settled, and a private build went out
# 0.7% above what one more settle reads (POE2T37063), while the play guide after it ran 222 s. A time budget
DELIVER_LATE_ROUNDS = 2


def deliver_late_on() -> bool:
    return os.environ.get("POE2_SEARCH_DELIVER_AT_REST", "always") == "always"


def deliver_at_rest(search: "Search", hard: "FinalizeClock | None" = None, ahead: float = 0.0, each: float = 0.0,
                    weigh: float = 0.0) -> dict | None:
    """(DELIVER_AT_REST) The finished state settled until its DPS moves by under FINISH_REST, at most DELIVER_ROUNDS
    rounds, before the play guide, the export and every reading of the result. Where that moved the DPS by more than
    FINISH_REST, its Low Life factor and part-time uptimes are weighed again on the rested state. Never past the hard end
    (but DELIVER_LATE_ROUNDS with deliver_late_on): `ahead` the seconds the steps after it need, `each` a settle's, `weigh`
    a weighing's. Not at rest when the rounds or
    the time run out: the LOWEST state read is kept (the finish's own overcount guard). Returns {"from", "to", "readings",
    "rested", "weighed", "cut"}, or None when off."""
    build = search.build
    if not DELIVER_AT_REST or not hasattr(build, "snapshot"):
        return None

    def fits(seconds: float) -> bool:
        return hard is None or not hard.past(ahead + seconds)

    def reading() -> float:
        return build.objective.dps(build.stats)

    start = reading()
    least = DELIVER_LATE_ROUNDS if deliver_late_on() else 0
    if not least and not fits(each):
        return {"from": start, "to": start, "readings": [start], "rested": False, "weighed": False, "cut": True}
    readings, states = [start], [build.snapshot()]
    rested = weighed = cut = False
    for n in range(DELIVER_ROUNDS):
        if n >= least and not fits(each):
            cut = True
            break
        mark = clock.now()
        changed = search.settle()
        each = max(each, clock.now() - mark)
        readings.append(reading())
        if not changed or abs(readings[-1] - readings[-2]) <= FINISH_REST * abs(readings[-2]):
            rested = True
            break
        states.append(build.snapshot())
    if not rested:
        low = min(range(len(readings)), key=lambda i: readings[i])
        if low != len(readings) - 1:
            build.restore(states[low])
    elif abs(readings[-1] - start) > FINISH_REST * abs(start) and fits(weigh + each):
        search.weigh_life()
        search.weigh_uptimes()
        readings.append(reading())
        weighed = True
    build.score = build.objective.score(build.stats)
    return {"from": start, "to": reading(), "readings": readings, "rested": rested, "weighed": weighed, "cut": cut}


def rest_row(rest: dict) -> str:
    """deliver_at_rest's row in finalize's trace."""
    if rest["rested"]:
        return (f"settled to rest: DPS {rest['from']:,.0f} -> {rest['to']:,.0f} ({len(rest['readings']) - 1 - rest['weighed']} "
                "settle(s)" + (", its part-time effects weighed again" if rest["weighed"] else "") + ")")
    if len(rest["readings"]) == 1:  # (nothing was read again, so this says nothing about whether the finish was at rest)
        return f"settle to rest: not run, past the run's time limit (DPS {rest['to']:,.0f} delivered as the finish left it)"
    return (("not settled to rest: the run's time limit" if rest["cut"] else f"still moving after {DELIVER_ROUNDS} settles")
            + f" (DPS {' -> '.join(f'{r:,.0f}' for r in rest['readings'])}; {rest['to']:,.0f} delivered)")


def rest_entry(rest: dict | None, finish_note: str | None) -> dict | None:
    """(DELIVER_AT_REST) The label of a delivered number the settle moved by more than FINISH_REST, as an assumption
    entry; None where it didn't move (or the finish's own note says it: rest_note)."""
    if not rest or finish_note or abs(rest["to"] - rest["from"]) <= FINISH_REST * abs(rest["from"]):
        return None
    return {"label": "Settled to rest at the end" if rest["rested"] else "Not at rest at the end",
            "value": f"{rest['from']:,.0f} -> {rest['to']:,.0f} DPS",
            "basis": "the last finishing pass ended before the models stopped moving, so the same build was applied again "
                     + ("until its DPS moved by under 0.1%; that reading is the one shown" if rest["rested"] else
                        "and still moved; the lowest reading is the one shown"),
            "confidence": "MEDIUM" if rest["rested"] else "LOW"}


def rest_note(note: str | None, rest: dict | None) -> str | None:
    """(DELIVER_AT_REST) finish_to_rest's note with what the delivered state reads at rest, so the number it calls
    "shown" is the delivered one."""
    if not note or not rest or abs(rest["to"] - rest["from"]) <= FINISH_REST * abs(rest["from"]):
        return note
    return (f"{note}; that state then settled" + (" to rest" if rest["rested"] else ", still moving,")
            + f" and reads {rest['to']:,.0f} DPS, the number delivered")


FEEDER_LABEL = "Feeder (search)"
FILL_FINALIZE_RATIO = 1.5  # (SEARCH34) the open-socket fill's time, at most this x finalize's own (LOW, a time budget)
# (SEARCH35; SEARCH34's ranked list, item 5: the search stalls in the Uhtred's Augury set on 2b75b seeds 1 / 4, and the
# end-of-run fill fixes the supports but the gear and tree were chosen under the worse set) the same fill inside the
# search: a "socket fill" step after the supports step runs Gems.fill_open on the main group once per main-group set
# the line holds with an open socket, up to FILL_SEARCH_SECONDS (LOW, a time budget, no DPS assumption), so the rest of
# the line grows under the better set. OFF until a gate set measures it: POE2_SEARCH_FILL_IN_SEARCH=1 turns it on
FILL_IN_SEARCH = os.environ.get("POE2_SEARCH_FILL_IN_SEARCH", "0") == "1"
FILL_SEARCH_SECONDS = 60.0
# (SEARCH35; SEARCH34's ranked list, item 3) Steps that rarely pay: over SEARCH34's 210 2b75b gate tasks, persistent
# (3,344 s, a gain in 9 of 89 runs, summed +0.02), condition sources (3,078 s, 10 of 85, +1.9) and meta gems (2,848 s,
# 0 of 74) took ~25% of the search's time. With POE2_SEARCH_IDLE_SKIP=1 such a step that gained nothing in its last
# IDLE_AFTER runs on the line is skipped, except every IDLE_RETRY-th time it comes up and after a kick touched it (LOW,
# a time-sharing rule, no DPS assumption). OFF until a gate set measures it
IDLE_SKIP = os.environ.get("POE2_SEARCH_IDLE_SKIP", "0") == "1"
# (SEARCH35; the manager's 21:12, option (a): the final regrow in finalize ran on one worker while the others waited and
# measured lower, 2b75b 10,335 vs 38,066) Tree.final_regrow's partial clears in each line's LAST focus task, on every
# worker at once, in place of the line's M2 tree rebuild (gained in 0 of 97 runs over SEARCH34's gates): the task's
# search stops LINE_REGROW_SHARE of its time early and the line's tree is regrown on its near-final gear under the floors
# (weigh_uptimes first and after each variant, as finalize's). LOW, a time share. OFF until a gate pair measures it:
# POE2_SEARCH_LINE_REGROW=1 turns it on (and M2 off)
LINE_REGROW = os.environ.get("POE2_SEARCH_LINE_REGROW", "0") == "1"
# (SEARCH35) A cut gear round goes on first. On 2b75b (POE2T5561) each line's first task (60 s) cut its full gear round at
# Helmet (GEAR_SHARE), the line's next task resumed its pass at "supports", and the gear came round again only in the
# line's second pass: Gloves / Boots / Amulet / both Rings / Belt stayed empty from 78 s to 596 s of a 600 s run while
# ~90 s of jewels and ~90 s of supports a line were chosen without them (the last task's gear step then gained ln 27.9).
# With POE2_SEARCH_GEAR_FIRST=1, a task that resumes a pass while gear slots are empty and a full gear round was cut
# (gear.resume) runs that round on first, from the slot it stopped at, under GEAR_SHARE as a full round. OFF until a
# gate pair measures it
GEAR_FIRST_MODE = os.environ.get("POE2_SEARCH_GEAR_FIRST", "0")
GEAR_FIRST = GEAR_FIRST_MODE in ("1", "empty", "last", "last_empty")
# (SEARCH37, the manager's ruling on the 2b75e loss) POE2_SEARCH_GEAR_FIRST=empty: the narrow form. The round that goes on
# first works only the slots still empty (Gear.gear_round's `only`), and the cut full round keeps its place for the
# line's next gear step, so the resumed pass reaches supports (on 2b75e seed 1 the full form's round-2 tasks each ran a
# whole cut round, gear 97-101 s a task, and never reached supports: POE2T7423)
GEAR_FIRST_EMPTY = GEAR_FIRST_MODE == "empty"
# (SEARCH37) POE2_SEARCH_GEAR_FIRST=last: the gear goes LAST, and only when it must. The resumed pass runs as with gear-first
# off, but its steps stop GEAR_SHARE of the task early; if the pass ends before then, the line's next pass starts with
# its gear step anyway (nothing changes), and if not, the cut round goes on in the time kept back. Why: with gear-first
# off, 2b75b's round-2 tasks never got back to the gear step (passes 1, done 0, 6 slots empty at t 390: POE2T7410) while
# 2b75e's finished the pass and its next gear round filled every slot (passes 2, done 1: POE2T7422 / 7434), and both
# the full and the narrow forms lost 2b75e by ~x0.5 (POE2T7423 / 7435 / 7436) by running the gear before that pass
GEAR_FIRST_LAST = GEAR_FIRST_MODE in ("last", "last_empty")
# (SEARCH42; SPEED4's research/speed-starved-rounds.md, ranked items 2-3, the manager's 05:34) A TASK TAIL: each task keeps
# TASK_TAIL_SHARE of its time back from the pass's steps (they stop at that limit); if the pass hasn't reached the tail's
# steps by then, they run in the time kept back, once per task, and the line's pass then goes on where it stopped as
# before. Why: prune and regrow gains in 89-100% of its runs but runs 1.0-1.8 times per line per gate (passes finished
# per task 0.33-0.91); press rates gain in ~80% of runs on 2b75d / e and sit right after 'conditions', the commonest
# stop point (206 of 564 tasks on 2b75e). POE2_SEARCH_TASK_TAIL=prune / press / press,prune picks the steps (run in
# the pass's own order); empty: OFF, the passes as before. TASK_TAIL_SHARE: LOW, a search-effort setting
TASK_TAIL_PHASES = {"prune": "prune and regrow", "press": "press rates"}
TASK_TAIL = [TASK_TAIL_PHASES[w.strip()] for w in os.environ.get("POE2_SEARCH_TASK_TAIL", "").split(",")
             if w.strip() in TASK_TAIL_PHASES]
TASK_TAIL_SHARE = 0.15
# (SEARCH42; SPEED4's ranked item 4) The sweep-only steps (ascendancy, condition sources, meta gems / spells, totems,
# marks, mirages, roar) run once per line per gate, in pass 0 on a half-built build, and are never revisited: with
# POE2_SEARCH_LATE_SWEEP=1 finalize_task runs each once more on the finished build, after its polish, on its own time
# past finalize's (min(LATE_SWEEP_SECONDS, finalize's seconds): LOW, a search-effort setting). OFF until a gate set
LATE_SWEEP = os.environ.get("POE2_SEARCH_LATE_SWEEP", "0") == "1"
LATE_SWEEP_SECONDS = 30.0
# (SEARCHB35, F42) finalize's "mana first" window (tree.mana_first_rejudge on the finished gear): at most this, at most
# finalize's own `seconds`, never past the hard end. LOW (a size, not a rate: one try is a resolve, a floor repair, a
# grow and a resolve; bt23 holds one such passive)
MANA_FIRST_SECONDS = 60.0


def mana_first_end(hard: "FinalizeClock", light: dict, seconds: float) -> float:
    """(PERF187; the manager 19 Dec 13:19) The "mana first" step's deadline: its own window (MANA_FIRST_SECONDS, at most
    finalize's `seconds`) inside the hard end AND before the light forms of every required step still to come (gem
    levels onward: owed), as the other finalize steps end. It ended only at the hard end before, so a late run could
    push gem levels, the fills, the finish pass and the export all past it. With no room left the window is now (the
    step's loop then tries nothing, as it did past the hard end). No costs given (light empty): the hard end alone."""
    own = hard.clamp(clock.now() + min(MANA_FIRST_SECONDS, max(seconds, 0.0)))
    rest = float(light.get("gem levels", 0.0) or 0.0) + owed(light, "gem levels")
    return max(clock.now(), min(own, hard.before(rest)))
SWEEP_ONLY = ("ascendancy", "condition sources", "meta gems", "meta spells", "totems", "weaver", "marks",
              "mirages", "roar", "eclipse")  # (META1: "weaver", Gems.weaver_round; MISSING2 U14: eclipse_round)
# (SEARCH40; SEARCH38's next try, its 13:55 report: on 2b75b `last`'s kept-back time went to the cut round from Body
# Armour and all 6 empty slots stayed empty, POE2T7449) POE2_SEARCH_GEAR_FIRST=last_empty: `last`, its kept-back time on
# the EMPTY slots only (the narrow form's `only`); the cut round keeps its place for the line's next gear step. OFF
# until a gate set
GEAR_FIRST_LAST_EMPTY = GEAR_FIRST_MODE == "last_empty"
# (SEARCH71; SEARCHT1's diagnosis of bt9 via the manager 9 Dec 16:49 / 21:10, x3.9 DPS there and the build testers' most
# repeated finding: bare rings / belt in 3 of 3 attack builds, 5 empty slots in COV80's bt8) a line whose first full gear
# round was cut (at Body Armour on bt9) never came back to its gear step: every later task resumed its pass past 'gear'
# (M1), so Gloves, Boots, Amulet, both Rings and the Belt stayed EMPTY through the whole search and finalize put in
# affix-less fillers. Now a task that resumes its pass past 'gear' while gear slots are empty first builds those slots
# (Gear.gear_round's `only`, under GEAR_SHARE of the task, as GEAR_FIRST=empty's narrow form), AT MOST ONCE PER LINE
# (carried in the line's state), whether or not a full round was cut. Why once: the narrow form on EVERY resumed task lost
# 2b75e ~x0.5 (POE2T7435 / 7436: round-2 tasks never reached supports). POE2_SEARCH_EMPTY_GEAR_FIRST=0 is the old pass;
# any POE2_SEARCH_GEAR_FIRST mode takes precedence (its own rule)
EMPTY_GEAR_FIRST = os.environ.get("POE2_SEARCH_EMPTY_GEAR_FIRST", "1") != "0"
LINE_REGROW_SHARE = 0.3
LINE_REGROW_CLEARS = ("weak:30", "weak:15", "weak:8")  # (the variants 2b75b kept in POE2T5552; "all" was refused)
IDLE_STEPS = ("persistent", "condition sources", "meta gems")
IDLE_AFTER = 1
IDLE_RETRY = 3
FINALIZE_SWEEP_MIN = 20.0  # finalize's polish sweeps supports on Full DPS first when it has this long (finalize_task)
# (SEARCHB48 row 4) THE SWEEP ENDS TOO. It watches its deadline only between rounds, so one round could take the whole finish:
# on THE USER's Ice Shot request it ran 225 s, 149 s and 565 s of a ~95 s window (POE2T37275 / 37277: 203, 203 and 666
# what-ifs; the same 203 took 7 s in the trial before it), and the 600 s run took about 1,300 s. A run with a hard end
# now gives it its window, or FINALIZE_SWEEP_MAX when that is longer, never the time the required last steps need; what it
# reached by then is kept when it scores no worse (kept_stop). A run on the processor clock has no hard end: no stop, as before.
# POE2_SEARCH_FINALIZE_SWEEP_MAX=0: no stop anywhere
FINALIZE_SWEEP_MAX = float(os.environ.get("POE2_SEARCH_FINALIZE_SWEEP_MAX", "60"))  # (s, LOW, a time budget: 12-25 s on gate 4)
# (SEARCH65; the manager 5 Dec 20:26, SEARCH64's wall-time evidence: finalize took 552-1,285 s of wall against a ~60 s
# plan, 25-38% of each gate) POE2_SEARCH_FINALIZE_CLOCK=1 (OFF until a gate set) puts finalize's unbudgeted tail on its
# own clock: (1) the open-socket fill (Gems.fill_open) gets FINALIZE_FILL_SHARE of finalize's own seconds, carved out of
# the polish's, instead of min(gems.FILL_SECONDS, FILL_FINALIZE_RATIO x seconds) past them (90 s on a 600 s gate's 60 s);
# (2) reapply_drift's fresh score (fresh_score: a second whole load and scoring of the exported code) runs only when
# asked (POE2_SEARCH_REAPPLY_FRESH=1); the two re-settles stay and still flag. A step that ends inside its window gives
# the same build as OFF (finalize_windows / reapply_fresh_on; tests/test_search65_finalize_clock.py). The share is a time
# budget, not a game number (LOW); the gates' timed traces (inner.TimedTrace) set it
FINALIZE_CLOCK = os.environ.get("POE2_SEARCH_FINALIZE_CLOCK", "0") == "1"
FINALIZE_FILL_SHARE = min(0.9, max(0.0, float(os.environ.get("POE2_SEARCH_FINALIZE_FILL_SHARE", "0.25") or 0.25)))
REAPPLY_FRESH = os.environ.get("POE2_SEARCH_REAPPLY_FRESH", "") == "1"


def finalize_windows(seconds: float, fill_cap: float, on: bool | None = None) -> tuple[float, float]:
    """(SEARCH65) (the polish's seconds, the open-socket fill's seconds) for a finalize of `seconds`. OFF: the polish
    has all of them and the fill min(`fill_cap`, FILL_FINALIZE_RATIO x seconds) past them (as before); ON
    (FINALIZE_CLOCK): the fill's FINALIZE_FILL_SHARE comes out of the polish's, so the two together keep finalize's
    own time."""
    on = FINALIZE_CLOCK if on is None else on
    if not on:
        return seconds, min(fill_cap, FILL_FINALIZE_RATIO * seconds)
    fill = FINALIZE_FILL_SHARE * max(0.0, seconds)
    return max(0.0, seconds - fill), fill


def reapply_fresh_on(on: bool | None = None) -> bool:
    """(SEARCH65) reapply_drift's fresh score runs: always with FINALIZE_CLOCK off (as before); with it on only when
    asked (POE2_SEARCH_REAPPLY_FRESH=1)."""
    on = FINALIZE_CLOCK if on is None else on
    return not on or REAPPLY_FRESH
# How far past its deadline a search may run before its build stops it at the next evaluation (Build.stop_at): a share
# of the task's time, at least STOP_GRACE_MIN seconds, so a step that watches the deadline itself finishes normally
STOP_GRACE_SHARE = 0.01
STOP_GRACE_MIN = 2.0
# (PERF188) a stop a step swallowed is armed again at the step's end (Search.step)
STOP_REARM = os.environ.get("POE2_SEARCH_STOP_REARM", "1") != "0"
# (SEARCHB36, the manager 19 Dec 15:28, from ROLES15) The hard stop armed BEFORE a task's first step when the task starts
# from a whole build (a line's loaded state, a seed, finalize's polish): its boundary is the build as the task got it.
# Before, Search.step armed it only after a step had finished, so a task's first step could never be cut (run1 round 4:
# the resumed supports step ran 86-128 s past its deadline). A fresh build (Search.setup) still waits for its first step
# (POE2T194: there is no whole build to go back to). A step the early stop cut as the task's first step runs uncut the
# next time it comes first (Search.first_cut, carried in the line's state), so a step longer than a task still finishes
# once and a line never loops on it. POE2_SEARCH_ARM_FIRST_STEP=0: as before
ARM_FIRST_STEP = os.environ.get("POE2_SEARCH_ARM_FIRST_STEP", "1") != "0"


def arm_first(search: Any, start: dict | None) -> bool:
    """(ARM_FIRST_STEP) Whether Search._ascend arms the hard stop before the task's first step: the switch on, a whole
    build to go back to (`start`, from a load or a seed), and the line's last task didn't end with the early stop cutting
    its first step (that step now runs uncut once)."""
    return (ARM_FIRST_STEP and start is not None and bool(getattr(search, "whole_start", False))
            and getattr(search, "first_cut", None) is None)


RESULT_FIELDS = sorted(set(FACT_FIELDS) | set(SUSTAIN_FIELDS) | set(MODEL_FIELDS) | set(DARKNESS_FIELDS) | set(CLEAR_FIELDS)
                       | set(RECOVERY_INPUTS) | {
    "TotalDPS", "TotalDotDPS", "Spirit", "TotalEHP", "Speed", "CritChance", "HitChance",
})
# (SEARCH48, Search.flask_recovery_need) PoB's fields the sustain and boss-recovery readings use, read with a flask slot
# off; and the search's own recovery from each pool's flask, taken off with it (gear.recovery_stats' pseudo-stats, and
# Assumptions' "Life Recovery from Flasks also applies to Energy Shield", which comes from the Life flask)
FLASK_NEED_FIELDS = tuple(sorted(set(SUSTAIN_FIELDS) | set(RECOVERY_INPUTS)))
FLASK_OWN_RECOVERY = {"Life": (flasks.RECOVERY_FIELDS["Life"], "EnergyShieldFlaskRecovery"),
                      "Mana": (flasks.RECOVERY_FIELDS["Mana"],)}


@contextlib.contextmanager
def _starved_rankings():
    """(SYNERGY8, STARVED_SOURCES) The complement ranking alone ON for one finalize call (Search.starved_finish): no
    payoff, no own-damage ranking (a starved main needs a maker of what it consumes, nothing else). (GEMR24,
    STARVED_CHAINS) the chain round ON too, run only when no single feeder trial rose (_CHAIN_ONLY_IF_NO_SINGLE)."""
    global COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN, SIDE_PRESS, _CHAIN_ONLY_IF_NO_SINGLE
    saved = COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN, SIDE_PRESS, _CHAIN_ONLY_IF_NO_SINGLE
    COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN, SIDE_PRESS = True, False, STARVED_CHAINS, False
    _CHAIN_ONLY_IF_NO_SINGLE = True
    try:
        yield
    finally:
        COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN, SIDE_PRESS, _CHAIN_ONLY_IF_NO_SINGLE = saved


@contextlib.contextmanager
def _finish_rankings():
    """(SYNERGY6, COMPLEMENTS_AT_FINISH) The complement, setup-payoff and setup-chain rankings ON for one finalize call
    (Search.complement_finish), the module's switches put back after it, whatever happens: the per-round step keeps its
    own switches (a worker process runs one task at a time)."""
    global COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN
    saved = COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN
    COMPLEMENTS = SETUP_PAYOFF = SETUP_CHAIN = True
    try:
        yield
    finally:
        COMPLEMENTS, SETUP_PAYOFF, SETUP_CHAIN = saved


def granted_skill_is(group: dict, active: dict, skill: str) -> bool:
    """Whether `active` (a group's skills[] row) is the skill the request names. PoB's skill name and the gem's name can
    differ: The Dark Defiler grants "Skeletal Warrior Minion" (the skill), which the request and the gem call "Skeletal
    Warrior" (BUILDTEST1's bt03, POE2T16614: a false "didn't appear" made the build INFEASIBLE). So the group's gem of
    the same skill id counts too."""
    if active.get("name") == skill:
        return True
    return any(gem.get("name") == skill and gem.get("skillId") and gem.get("skillId") == active.get("id")
               for gem in group.get("gems") or [])


def main_group_of(groups: list[dict], skill: str) -> tuple[int, int] | None:
    """(SEARCHB50, D89) (group index, the skill's place in it) of the code's group that holds `skill`: the code's main group
    first, then the first that does; None when none does. PoB calls the Skeletal Arsonist gem's skill "Skeletal Arsonist
    Minion": by its own name alone it was never found, and a second, bare copy of the minion became the main skill. The
    skill's own name goes first in every group (a crossbow gem's own id is its ammunition's skill), then its gem's."""
    ordered = sorted(groups, key=lambda g: not g.get("main"))
    for same in (lambda g, s: s.get("name") == skill, lambda g, s: granted_skill_is(g, s, skill)):
        for group in ordered:
            for position, active in enumerate(group.get("skills") or (), start=1):
                if same(group, active):
                    return group["index"], position
    return None


ROLL_PACE_SETTLES = 3  # (R10 MAP4 pass 16: settles a roll pace gets to reach its own fixed point; choose_roll_pace)


PLAY_CHOICES = ("choose_distance", "choose_stationary", "choose_moving", "choose_curse_lapse", "choose_remnant_walk",
                "choose_remnant_press", "choose_communion_feed", "choose_free_drink", "choose_pool_keep", "choose_roll_pace")  # (Search.choose_play, in this order)


class Search:
    def __init__(self, engine: Any, report: Any, payload: dict, skeleton: dict, seed: int, full: bool = False,
                 goal: str | None = None) -> None:
        self.ctx: Context = context_for(payload)
        both_halves.clean(self.ctx)  # (MISSING6, U104: a task cut on its map side left the map's request here)
        self.halves: Any = None  # (both_halves.Halves on a balanced search, POE2_BALANCED_MAP; None: one state, as before)
        self.skeleton = Skeleton(**skeleton)
        self.build = Build(engine, self.ctx, Objective(self.ctx, full, goal=goal), report, self.skeleton.label)
        # (SEARCH38) the point budget's extras, on this engine, for a fresh or a resumed task alike
        engine.call("setExtraPoints", points=self.ctx.request.extra_passive_points + self.skeleton.import_points,
                    weaponSetPoints=weapon_set_points(self.ctx.request))  # (SEARCH39; GGG5: the rules' default)
        self.rng = random.Random(seed)
        self.gems = Gems(self.build)
        self.gems.rng = self.rng
        self.tree = Tree(self.build, self.rng)
        self.tree.class_name, self.tree.ascendancy = self.skeleton.class_name, self.skeleton.ascendancy
        self.tree.checkpoint = self.checkpoint
        self.gems.checkpoint = self.checkpoint
        sk = self.skeleton
        # Skills only some weapon bases grant (a main skill "bases:<type>", a required one): those hands keep to them
        main_bases, off_bases = slot_bases(self.ctx, sk) or ((), ())
        weapon = SlotSpec(sk.weapon, sk.weapon_sub, bases=main_bases) if sk.weapon else None
        held = offhand_types(self.ctx, sk.weapon, sk.offhand)
        offhand = SlotSpec(held[0], None, held[1:], offhand_non_unique(sk.requires_passive, sk.offhand),
                           bases=off_bases) if held else None
        swap: tuple = (None, None)
        if sk.swap:
            held = offhand_types(self.ctx, sk.swap_weapon, sk.swap_offhand)
            swap = (SlotSpec(sk.swap_weapon, sk.swap_sub) if sk.swap_weapon else None,
                    SlotSpec(held[0], None, held[1:]) if held else None)
        self.gear = Gear(self.build, weapon, offhand, self.rng, swap)
        self.gear.hold_suffixes(granted_sources.suffix_slots(self.ctx, sk) or {})  # (U270)
        # (SEARCH45, SEARCHB12's anoint confirm, the manager's ruling: accuracy first) the gear round's confirms re-weigh
        # the part-time effects as a fresh fair scoring does (put + settle + reweigh: Marked for Sickness read x1.004
        # over without it); gear.py reads it where it has no reach into the search (Gear.reweigh, SEARCHB12's aaee8d2e)
        self.gear.reweigh = self.weigh_uptimes
        if extra_ring_passive(self.ctx, sk.ascendancy):
            self.gear.add_ring_slot()
        self.swap_locked = set(swap_skills(self.ctx, sk)) if sk.swap else set()  # skills only set 2 can use
        self.jewels = Jewels(self.build, self.tree, self.gear)
        self.gear.checkpoint = self.checkpoint  # (SEARCHD1 hook, F1: a gear round's kept slots survive a hard stop)
        self.jewels.checkpoint = self.checkpoint  # (SEARCHD1 hook, F1: a jewel round's filled sockets survive a hard stop)
        self.conditions = Conditions(self.build, self.skeleton.main_skill)
        self.play_notes: dict[str, dict] = {}  # notes from choose_stationary and weigh_life, weigh_uptimes, for the result
        self.uptime_rows: list[dict] = []  # weigh_uptimes' effects, for the play guide
        self.uptime_cache: dict[str, tuple[float, dict]] = {}  # var -> (DPS without it / with it, stats deltas) (follow_uptimes)
        self.uptime_floor: dict[frozenset, list] = {}  # effects -> the floors' states' stats deltas (floor_without)
        self.gems.conditions = self.conditions
        self.assumptions = Assumptions(self.build)
        # (ROLES14: assumptions.REGEN_UPTIME_CAP) the boxes' found uptimes, for the cost cap's part-time regeneration
        self.build.box_shares = lambda: dict(getattr(self.conditions, "found_uptimes", None) or {})
        self.build.box_stats = lambda: getattr(self.conditions, "_share_stats", None)
        self.build.objective.assumed = self.assumptions  # (SEARCHB49, djinn_main: each Command's own damage is in its notes)
        self.build.reassume = self.assumptions.apply  # item what-ifs a model reads get a real trial (Build.item_deltas)
        # (SEARCHB5, on the manager's loan of the gem_deltas path) support what-ifs a model values get a real trial
        # (Build.gem_deltas, POE2_SEARCH_GEM_RESCORE, off by default)
        self.build.model_gem = model_valued_supports(self.ctx, self.conditions)
        self.build.gem_settle = self.settle
        # (MECH118, on loan from SEARCH) a support what-if's part-time shares from its own stats (state.uptime_whatif_enabled)
        self.build.uptime_whatif = lambda stats: self.conditions.whatif_factor(stats, self.uptime_cache)
        self.build.uptime_whatif_fields = self.conditions.whatif_fields
        self.build.judge_settle = self.resolve  # (JUDGE: the tree's keep / revert on the settled score)
        self.gems.resolve = self.resolve
        self.gems.money_weight = lambda: self.gear.lam  # (MISSING13, U282: gems.SUPPORT_MONEY)
        self.gems.settle = self.settle
        self.gems.settle_still = self.settle_still  # (SEARCH68: gems.META_SUPPORT_SETTLE)
        self.jewels.settle_still = self.settle_still  # (SEEDS1: timeless_seeds.SeedSearch.at_rest)
        self.gems.rest_score = lambda label: self._rest_rescore(label)[0]  # (gems.SUPPORT_REST, OFF by default)
        self.gems.assumptions = self.assumptions
        # (SEARCH47) every flask drunk for its damage is a button (MECHC71's list), not Melting Maelstrom alone
        self.gems.damage_flask_rows = self.damage_flask_rows
        self.tree.resolve = self.resolve
        self.tree.relevant_skill = self.assumptions.relevant
        self.tree.enforce = self.gear.enforce_restrictions
        self.tree.fill_granted = self.gems.fill_granted
        if math.isinf(self.ctx.budget):  # (ITEMS25: the ascendancy round's coin trial; coins only with no budget cap)
            from builder.search import coins

            self.tree.coin_round = functools.partial(coins.coin_round, self.gear)
        self.tree.buttons = self.gems.buttons  # (R10 NEWS2: the Shadow's choice round keeps to the button cap)
        self.gear.fill_granted = self.gems.granted_meta_round
        self.gear.buttons = self.gems.buttons  # (ROLES10: a granted-meta trial that ties keeps the one with fewer buttons)
        self.gear.refill_main = self.gems.refill_main_supports
        # (SEARCH36, for SEARCHB3's Shrine Sceptre trials, POE2_SEARCH_PURITY_TRIALS: an item group's supports filled
        # before the item is judged; Gear.fill_group is None, nothing filled, until gear.py reads it)
        self.gear.fill_group = self.gems.fill_granted_supports
        self.gear.fit_requirements = self.tree.fit_requirements
        self.gear.resolve = self.resolve
        self.gear.relevant_skill = self.assumptions.relevant
        self.usage = Usage(self.build, self.conditions, self.gear.flask_rate,  # (weapons: the Talisman rule, usage.py)
                           {1: sk.weapon, **({2: sk.swap_weapon} if sk.swap else {})})
        self.gems.usage = self.usage
        self.sources = Sources(self.build, self.conditions, self.gems, self.tree, self.gear, self.jewels, self.resolve)
        self.build.after_load.append(self.assumptions.reinstall)
        self.build.after_load.append(self.conditions.sync)
        self.build.snapshot_state = (self._scoring_state, self._put_scoring_state)
        self.problems: list[str] = []
        self.put_back: list[str] = []  # (SEARCHD3) required items / mechanics a round took out and ensure_required_items put back
        self.mechanic_notes: dict[str, str] = {}  # (SEARCHD3) required mechanic -> the gem chosen to carry it
        self.seed_notes: list[str] = []  # what setup_seed took out of the PoB code, and why
        self.radius_lost: list[dict] = []  # (R10 REL1) the code's passives the 1.0 load dropped (import10.radius_losses)
        self.kicks = 0
        self.kicks_kept = 0
        self.escalations = 0
        self.feasible: dict | None = None  # the best build seen that meets every requirement (keep_feasible)
        self.timing: dict[str, list[float]] = {}  # phase -> [seconds, evaluations, gain]
        self.deadline: float | None = None  # the running search's (Search.run)
        self.overrun: dict[str, float] = {}  # phase -> the most seconds a step of it ran past the deadline
        self.stops_swallowed: dict[str, int] = {}  # (PERF188) phase -> times a step of it returned past a stop it caught
        self.boundary: dict | None = None  # the build as the last step left it (a stop goes back to it)
        self.stop_at: float | None = None  # the hard stop the build gets once a step has finished (Build.stop_at)
        self.passes = 0
        self.passes_done = 0  # passes that ran every block before the deadline (passes counts those started)
        # The line's own pass (M1, PERSIST_LINES; carried in the state): passes over the line's life, the step the pass
        # goes on from (None: a new pass), and whether that pass sweeps
        self.line_passes = 0
        # The shortfall at the end of the line's last finished pass (Search._ascend's escalation compares the next one
        # with it). SEARCH16: it was local to one task, and a pass ended inside a task only about once (2b75b, POE2T2222:
        # 2 line passes in 600 s, every task stopped mid-pass), so no pass was ever compared with one before it:
        # escalations 0 in all 15 tasks, and the line kept trading its Physical max hit floor (27% short) for damage at
        # the first weight to the end
        self.line_short: float | None = None  # (None: no pass of the line has finished yet)
        self.resume_step: str | None = None
        self.resume_sweep = False
        self.empty_gear_done = False  # (SEARCH71 EMPTY_GEAR_FIRST: the line's empty slots built once; carried in "line")
        self.press_rows: dict[str, dict] = {}  # (Search.press_round: each candidate's useRates row, its trial DPS)
        self.upkeep_rows: dict[str, dict] = {}  # (Search.upkeep_round: each kept-up side skill's row, uses, DPS without)
        self.upkeep_dropped: dict[str, dict] = {}  # (SEARCH44: kept-up skills switched off, their casts cost more)
        self.tree_rebuilt = False  # M2: the line's tree rebuild was tried (carried in the line's state)
        self.fill_seen: list[list] = []  # (SEARCH35, socket_fill_round: the main-group sets the line's fill has seen)
        self.skipped: dict[str, int] = {}  # (IDLE_SKIP: phase -> times this task skipped it, in the task's event)
        self.idle: dict[str, list[int]] = {}  # (SEARCH35, IDLE_SKIP: phase -> [runs in a row with no gain, times skipped])
        self.current_step: str | None = None
        self.whole_start = False  # (ARM_FIRST_STEP: the build is whole before any step: load, setup_seed)
        self.first_cut: str | None = None  # (ARM_FIRST_STEP: the step the early stop cut as a task's first, if any)
        self.task_steps = 0  # (ARM_FIRST_STEP: steps this task finished)
        self.kick_kinds: dict[str, int] = {}
        self.kicked: set[str] = set()  # blocks a kick disturbed, swept fully on the next pass

    # Setup and state ---------------------------------------------------------------------------

    @stage_log.timed("setup")
    def setup(self, quests: bool = True) -> None:
        build, sk = self.build, self.skeleton
        build.phase = "setup"
        build.call("newBuild")
        # The boss preset's resistances (the request's boss, else the bridge's default, bosses.DEFAULT's): a new build
        # had PoB's own configuration (its Pinnacle placeholder 50/50/50/0), only a seed code's resetConfig set them (SEARCH6)
        build.call("resetConfig", **boss_config(self.ctx.request))
        build.boss_stats = boss_stats(self.ctx.request)
        self.correct_passives()
        build.call("setClass", className=sk.class_name, ascendancy=sk.ascendancy)
        build.call("setLevel", level=self.ctx.level)
        kind, source = sk.granted_by.split(":", 1) if sk.granted_by else (None, None)
        if kind is None:
            build.set_group(gems=[{"name": sk.main_skill, "level": self.gems.entry_level(sk.main_skill), "quality": GEM_QUALITY}], main=True,
                            fullDPS=True)
        elif kind == "passive":
            self.tree.require_source(source, next((a for k, s, a in self.ctx.granted_by.get(sk.main_skill, [])
                                                   if (k, s) == (kind, source)), None))
        if sk.requires_passive:  # the passive the skeleton's off hand needs (Instruments of Power: Staff + Focus)
            self.tree.required_names.add(sk.requires_passive)
        granted_uniques = []
        required = [n for n in self.ctx.request.require.skills if n != sk.main_skill]
        # A required meta skill that gains Energy (Cast on Critical, an Invocation) gets the other
        # required spells socketed: it triggers them, fed by the main skill (models.energy_model)
        metas = [n for n in required if {"Meta", "GeneratesEnergy"} <= self.gem_types(n)]
        in_meta = meta_socketed(required, self.ctx.gems)
        socketed = [n for n in required if n in in_meta]
        for name in required:
            if name in socketed:
                continue
            if name in self.ctx.gems:
                names = [name] + (socketed if metas and name == metas[0] else [])
                build.set_group(gems=[{"name": n, "level": self.gems.entry_level(n), "quality": GEM_QUALITY} for n in names],
                                label="required")
            elif grants := self.ctx.skill_source(name, sk.ascendancy):
                # A skill only a passive or unique grants comes with its source. (SEARCHB49, POE2T37373: under the name
                # `source` it replaced the main skill's own, so every setup whose main a unique grants was refused)
                if grants[0] == "passive":
                    self.tree.require_source(grants[1], grants[2])
                else:
                    granted_uniques.append(grants[1])
        for group in build.groups() if self.swap_locked else []:
            if group["gems"] and group["gems"][0]["name"] in self.swap_locked:
                build.set_group(index=group["index"], set1=False, set2=True)
        missing = self.gems.add_required_supports()
        from builder.search import pins  # (UI2: supports pinned to a skill, into that skill's group)

        self.problems += pins.required_support_problems(self.ctx, sk.main_skill, missing)  # (MAINRULE5: a ban says so)

        self.problems += pins.place(self.gems)
        with stage_log.stage(build, "starting items"):  # (U330; OFF)
            self.problems += self.gear.setup(([source] if kind == "unique" else []) + granted_uniques
                                             + ([sk.requires_unique] if sk.requires_unique else []),
                                             *([self.item_grants()] if self.item_grants() else []))
        self.problems += self.gear.put_suffixes()  # (U270: a required skill that a rare's suffix gives)
        self.require_ring_passive()
        self.ensure_required_items()  # (SEARCHD3: a required Jewel into a socket; Gear.setup has no jewel slots)
        self.tree.choose_default_attribute(sk.main_skill)
        self.problems += [f"required passive {n} isn't reachable" for n in self.tree.allocate_required(sk.class_name)]
        if kind is not None:
            self.adopt_granted_skill(source)
        self.tree.allocate_required_ascendancy()  # (MISSING11, U193: from the start, not when the ascendancy round is reached)
        self.start_presses()
        with stage_log.stage(build, "first settling"):
            self.resolve()
        self.gems.choose_active_skill()
        if quests:
            self.conditions.choose_quests()

    def item_grants(self) -> tuple[str, ...]:
        """(SEARCHB49) The setup's main skill when a unique grants it: that unique's version must be the one that does."""
        sk = getattr(self, "skeleton", None)
        return (sk.main_skill,) if str(getattr(sk, "granted_by", None) or "").startswith("unique:") else ()

    def ensure_required_items(self, after_search: bool = False) -> bool:
        """(SEARCHD3: a required item is LOCKED) Every required unique worn: a gear one back in its slot if a round took it
        out, a Jewel into a passive-tree socket (place_required_jewel). Gear rounds already skip locked slots; the jewel
        rounds (jewels.py) have no lock, so this runs after setup and after every search (Search.run, beside
        Tree.ensure_required). True if one had to go back."""
        ctx, build = self.ctx, self.build
        from builder.search.gear import OWNED, owned_counts, required_copies
        owned = owned_counts(ctx)
        worn: dict[str, int] = {}
        worn_owned: dict[str, int] = {}
        for o in build.equipped.values():
            if o is not None:
                worn[o.name] = worn.get(o.name, 0) + 1
                if o.confidence == OWNED:
                    worn_owned[o.name] = worn_owned.get(o.name, 0) + 1
        names = list(ctx.compiled.request.require.uniques) + ([ctx.request.weapon_unique] if ctx.request.weapon_unique else [])
        names += [self.skeleton.requires_unique] if self.skeleton.requires_unique else []  # (A42-7: the pair's unique)
        copies = required_copies(ctx, [self.skeleton.requires_unique] if self.skeleton.requires_unique else [])
        back = False
        put = []  # (what went back, for the problem line)
        route = self.skeleton.requires_unique
        todo = []  # (UI5) one entry per missing copy: a unique listed twice is worn twice
        for name in dict.fromkeys(names):
            wrong = next((s for s, o in build.equipped.items() if o is not None and o.name == name
                          and not required_items.wears_route(ctx, name, o)), None) if name == route else None
            missing = max(copies.get(name, 1) - worn.get(name, 0), 0)
            todo += [(name, wrong)] * (missing or (1 if wrong is not None else 0))
        for name, wrong in todo:
            option = ctx.unique_option(name, *self.item_grants())
            # (SEARCHD4) the route unique counts as worn only when the worn copy's own lines carry the effect
            if option is None or name in ctx.compiled.filters.forbidden_uniques:
                continue
            if owned.get(name, 0) > worn_owned.get(name, 0):  # (UI5: each owned entry frees one copy)
                worn_owned[name] = worn_owned.get(name, 0) + 1
                option = owned_option(option)
            if option.type == "Jewel":
                placed = self.place_required_jewel(name, option)
            elif wrong is not None:  # (its slot is locked: the plain unique goes in that slot itself)
                self.gear.put(wrong, option)
                build.locked_slots.add(wrong)
                placed = True
            else:
                slot = self.gear.slot_for(option)
                placed = slot is not None
                if placed:
                    self.gear.put(slot, option)
                    build.locked_slots.add(slot)
            if placed and after_search:
                back, put = True, put + [name]
        worn_runes = {r for o in build.equipped.values() if o is not None for r in o.runes}
        for name in ctx.compiled.request.require.augments:
            if name not in worn_runes and name not in ctx.compiled.filters.forbidden_augments:
                if self.place_required_augment(name, report=after_search) and after_search:
                    back, put = True, put + [name]
        for mechanic in required_items.mechanics_missing(ctx, build.groups()):
            if self.add_required_mechanic(mechanic) and after_search:
                back, put = True, put + [f"the {mechanic} mechanic"]
        for what in self.ensure_picks():  # (SLOTS1: each slot pick in its slot)
            if after_search:
                back, put = True, put + [what]
        if back:
            self.put_back += [p for p in put if p not in self.put_back]
            lost = f"required {', '.join(self.put_back)} had gone during the search and went back in"
            self.problems[:] = [p for p in self.problems if not (p.startswith("required ") and "went back in" in p)]
            self.problems.append(lost)
            self.gear.settle()
        return back

    def counted_charms(self) -> bool:
        """(SLOTS1 part 3; THE USER 11 Dec: a required item is part of THE BUILD, never parked where it does nothing) A
        required charm (request.require.uniques) locked in a charm slot past the belt's charm limit (Charges.charm_limit:
        PoB counts CHARM_SLOTS[:limit] only) does nothing: it moves to a counted charm slot whose charm isn't required
        or picked there (that charm takes the uncounted slot). None free: said in the problems. A charm the user PICKED
        for a slot stays there (their choice), with the same note when the belt doesn't count it. True if one moved."""
        ctx, gear, build = self.ctx, self.gear, self.build
        limit = max(int(getattr(gear.charges, "charm_limit", 0) or 0), 0)
        picks = getattr(ctx.compiled, "picks", None) or {}
        picked = {slot for slot in (picks.get("uniques") or {}) if slot in CHARM_SLOTS}
        required = set(ctx.compiled.request.require.uniques)
        moved = False
        for index, slot in enumerate(CHARM_SLOTS):
            option = build.equipped.get(slot)
            if index < limit or option is None or (option.name not in required and slot not in picked):
                continue
            target = None if slot in picked else next(
                (s for s in CHARM_SLOTS[:limit] if s in gear.slots and s not in picked
                 and ((o := build.equipped.get(s)) is None or o.name not in required)), None)
            if target is None:
                note = (f"{option.name} is worn in {slot}, past the {limit} charm slot{'s' if limit != 1 else ''} your "
                        "belt gives: it does nothing in this build" + ("" if slot in picked else
                        " (every counted charm slot holds another required charm); a belt with more charm slots would "
                        "count it"))
                if note not in self.problems:
                    self.problems.append(note)
                continue
            there = build.equipped.get(target)
            gear.put(target, option)
            gear.put(slot, there)
            build.locked_slots.discard(slot)
            build.locked_slots.add(target)
            moved = True
        return moved

    def ensure_picks(self) -> list[str]:
        """(SLOTS1; THE USER 11 Dec: "click on a slot, add whatever piece of gear you want in that slot, and then the
        optimizer builds around those choices") Each slot pick in its slot: a picked unique back in its slot (locked); a
        base / rare pick whose slot holds another item, or lacks a picked mod group, gets its rare built again
        (Gear.build_rare keeps the base and the groups). Returns what went back; a pick that can't be built (the budget,
        or no base rolls every group) is said in the problems."""
        from builder.request.slot_picks import meets_pick
        from builder.search.gear import owned_option

        ctx, gear, build = self.ctx, self.gear, self.build
        picks = getattr(ctx.compiled, "picks", None) or {}
        back: list[str] = []
        for slot, name in (picks.get("uniques") or {}).items():
            worn, option = build.equipped.get(slot), ctx.unique_option(name)
            if slot not in gear.slots or option is None or option.type not in gear.slots[slot].types                     or (worn is not None and worn.name == name):
                continue
            gear.put(slot, owned_option(option) if (picks.get("owned") or {}).get(slot) else option)
            build.locked_slots.add(slot)
            back.append(f"{name} ({slot})")
        for slot, rare in (picks.get("rares") or {}).items():
            if slot not in gear.slots:
                continue
            worn = build.equipped.get(slot)
            if worn is not None and not worn.unique and (not rare.get("base") or worn.base == rare["base"])                     and meets_pick(ctx, worn.raw, rare):  # (SLOTS2: each picked mod at its minimum too)
                continue
            built = gear.build_rare(slot, clock.now() + PICK_REBUILD_SECONDS)
            what = f"your {rare.get('base') or 'rare'} pick for {slot}"
            if built is None:
                mins = rare.get("mins") or {}
                note = (f"{what} couldn't be built: no base of it rolls every picked mod"
                        + (" at your minimum (" + ", ".join(f"{g} {v:g}" for g, v in mins.items()) + ")" if mins else "")
                        + " within the budget and the gear tier; the slot keeps the best item the search found")
                if note not in self.problems:
                    self.problems.append(note)
                continue
            gear.put(slot, built)
            back.append(what)
        for slot, row in getattr(gear, "held_rows", {}).items():  # (U270) the item a required skill's suffix sits on
            worn = build.equipped.get(slot)
            if worn is not None and granted_sources.carries(worn.raw, row):
                continue
            if (built := gear.build_rare(slot, clock.now() + PICK_REBUILD_SECONDS)) is not None:
                gear.put(slot, built)
            else:
                self.problems += [p for p in gear.put_suffixes([slot]) if p not in self.problems]
            back.append(f"the rare in {slot} that gives {row['pob_gems'][0]}")
        return back

    def place_required_augment(self, name: str, report: bool = True) -> bool:
        """(SEARCHD3) A required augment (rune, Soul Core, Idol, Ancient Augment) in the equipped item whose socket takes it
        and where it scores best: a free socket, else in place of a rune that isn't socket-bound or required. It stays
        through socket refills (Gear.kept_runes) and goes back after a round that replaced its item. False, with the
        reason, when no worn item's sockets can take it (RuneCatalog.candidates' rules: categories, jewellery, uniques,
        level)."""
        gear, build, ctx = self.gear, self.build, self.ctx
        cases = []
        for slot, option in build.equipped.items():
            if option is None or slot.startswith("Jewel") or is_flask_slot(slot) or slot in CHARM_SLOTS:
                continue
            base = ctx.bases_by_name.get(option.base)
            if base is None:
                continue
            count = option.sockets or socket_count(base, option.unique, unique_text(ctx, option))
            keep = list(option.bound) + [r for r in option.runes if r in gear.kept_runes and r not in option.bound]
            if count <= len(keep) or name not in gear.runes.candidates(base, option.unique, option.raw, priced=False):
                continue
            free = [r for r in option.runes if r not in keep]
            runes = keep + [name] + free[:count - len(keep) - 1]
            rune_price = gear.runes.price(name, slot)  # (UI5: an owned copy free only while one is left)
            price = None if option.price is None or rune_price is None else option.price + rune_price
            cases.append((slot, replace(option, raw=with_runes(option.raw, runes), runes=tuple(runes),
                                                    filler_runes=tuple(f for f in option.filler_runes if f[0] in runes),
                                                    price=price)))
        if not cases:  # (at setup the gear isn't chosen yet: said only after a search, `report`)
            why = (f"required augment {name}: no worn item has a socket that takes it (its kinds, the jewellery and "
                   "unique-item rules, its level)")
            if report and why not in self.problems:
                self.problems.append(why)
            return False
        scored = build.item_deltas([{"slot": s, "raw": o.raw} for s, o in cases])
        _, slot, option = max(((score, s, o) for (score, _), (s, o) in zip(scored, cases)), key=lambda x: x[0])
        gear.put(slot, option)
        return True

    def add_required_mechanic(self, mechanic: str) -> bool:
        """(SEARCHD3) A required mechanic (a gem tag or PoB skill type) the build doesn't use yet: the support that carries
        it in the main group (a free socket, else in place of its last support) or an active skill that carries it in a
        group of its own, whichever scores best of up to MECHANIC_TRIALS of each; a support is then a required support
        (Gems.required_supports keeps it). False, with the reason, when no allowed gem carries it."""
        build, gems = self.build, self.gems
        actives, supports = required_items.mechanic_gems(self.ctx, mechanic)
        main = build.main_group()
        trials: list[tuple[float, str, str]] = []
        if main is not None and not main["fromItem"]:
            names = [g["name"] for g in main["gems"]]
            fit = [s for s in supports if s in set(gems.candidates(main["index"], build.groups()))][:MECHANIC_TRIALS]
            for support in fit:
                trial = names + [support] if len(names) - 1 < SUPPORT_SLOTS else names[:-1] + [support]
                build.set_group(index=main["index"], gems=gems.gem_list(trial))
                trials.append((build.score, "support", support))
            if fit:
                build.set_group(index=main["index"], gems=gems.gem_list(names))
        for active in actives[:MECHANIC_TRIALS]:
            group = build.set_group(gems=[{"name": active, "level": gems.entry_level(active), "quality": GEM_QUALITY}], label="required")
            trials.append((build.score, "active", active))
            build.remove_group(group["index"])
        if not trials:
            self.problems.append(f"required mechanic {mechanic}: no gem a level {self.ctx.level} character may use "
                                 f"carries it (tags and skill types), allowed by the request" if not (actives or supports)
                                 else f"required mechanic {mechanic}: its supports ({', '.join(supports[:4])}) can't "
                                 f"support {self.skeleton.main_skill}, and no active skill carries it")
            return False
        _, kind, name = max(trials, key=lambda t: (t[0], t[2]))
        if kind == "support":
            names = [g["name"] for g in main["gems"]]
            names = names + [name] if len(names) - 1 < SUPPORT_SLOTS else names[:-1] + [name]
            build.set_group(index=main["index"], gems=gems.gem_list(names))
            gems.required_supports.add(name)
        else:
            build.set_group(gems=[{"name": name, "level": self.gems.entry_level(name), "quality": GEM_QUALITY}], label="required")
        self.mechanic_notes[mechanic] = f"{name} ({kind}, the best-scoring of {len(trials)} tried)"
        return True

    def place_required_jewel(self, name: str, option: ItemOption) -> bool:
        """A required unique Jewel in the allocated socket (one that takes uniques) where it scores best, else in the
        nearest free socket the tree allocates for it (REQUIRED_SOCKET_REACH); the slot locked and the socket kept like a
        required passive (Tree.required: its path is never pruned)."""
        build, jewels = self.build, self.jewels
        sockets = [s for s in jewels.sync() if not jewels.plain_only(s) and jewels.slot(s) not in build.locked_slots]
        if not sockets:
            nodes = build.call("frontier", maxDistance=REQUIRED_SOCKET_REACH, sockets="only")["nodes"]
            nodes = [n for n in nodes if not self.tree.forbidden.intersection(n["path"])]
            if not nodes:
                self.problems.append(f"required unique {name} is a Jewel, and no passive-tree socket is within "
                                     f"{REQUIRED_SOCKET_REACH} points that the request's banned passives leave open")
                return False
            target = min(nodes, key=lambda n: (n["distance"], n["id"]))
            build.allocate(add=[target["id"]], attribute=self.tree.attribute)
            sockets = [target["id"]]
        if len(sockets) > 1:
            scored = build.item_deltas([{"slot": jewels.slot(s), "raw": option.raw} for s in sockets])
            sockets = [max(zip((score for score, _ in scored), sockets), key=lambda x: x[0])[1]]
        slot = jewels.slot(sockets[0])
        self.gear.put(slot, option)
        build.locked_slots.add(slot)
        self.tree.required.add(sockets[0])
        jewels.seed_socket_open(name)
        return True

    def swap_notes(self) -> None:
        """(SEARCHD3; the manager, 27 Nov 15:38: a required item worn on weapon set 2 MEETS the requirement, and the result
        says what it adds) For each required unique in a set 2 slot: the skills the build uses from set 2, or plainly that
        it adds nothing to the damage because no skill the build uses is on set 2 (the search doesn't yet plan swap play
        around it)."""
        build = self.build
        names = set(self.ctx.compiled.request.require.uniques) | ({self.ctx.request.weapon_unique} - {None})
        for slot in ("Weapon 1 Swap", "Weapon 2 Swap"):
            option = build.equipped.get(slot)
            if option is None or option.name not in names:
                continue
            on_two = [g["gems"][0]["name"] for g in build.groups() if g.get("enabled", True) and g["gems"]
                      and g.get("set2", True) and not g.get("set1", True)]
            note = (f"{option.name} is worn on weapon set 2 ({slot}); the build uses {', '.join(on_two)} from that set"
                    if on_two else
                    f"{option.name} is worn on weapon set 2 ({slot}): it adds nothing to this build's damage, because no "
                    "skill the build uses is on weapon set 2 (the main skill needs set 1's weapons; the search doesn't "
                    "plan swap play around it yet)")
            # (SLOTS1) an item the user ticked "may go in weapon swap" is where they allowed it: not an unmet requirement,
            # but the result's FIRST line says it (the brief: "sits in swap and does nothing for the main skill")
            ticked = set(getattr(self.ctx.request, "weapon_swap_items", None) or [])
            if option.name in ticked or option.type in ticked:
                first = self.__dict__.setdefault("swap_first", [])
                if note not in first:
                    first.append(note)
            elif note not in self.problems:
                self.problems.append(note)

    def require_ring_passive(self) -> None:
        """(SEARCHD3) A required unique locked in Ring 3 needs the passive that adds the slot (PoB ignores the slot until it
        is allocated: Gear.add_ring_slot), so the tree allocates it as it does a required passive. (SLOTS1) So does any
        slot pick for Ring 3 (a base or rare pick isn't locked, but the slot is the user's)."""
        from builder.search.required_items import picked_ring_slots

        held = "Ring 3" in self.build.locked_slots or "Ring 3" in picked_ring_slots(self.ctx)
        if held and (passive := extra_ring_passive(self.ctx, self.skeleton.ascendancy)):
            self.tree.required_names.add(passive)

    def move_seed_weapons(self, notes: list[str]) -> None:
        """(SEARCHD4) A code's weapon its own hand can't hold in this skeleton but the other hand of its weapon set can
        (Sylvan's Effigy, a Sceptre, in Weapon 1 of a Wand + Sceptre skeleton) moves there, when the code's item in that
        hand doesn't fit there either: the item kept, not taken out. seed_skeletons offers such a skeleton beside the
        re-plan that keeps the code's off hand; the score chooses."""
        build = self.build
        holds = {slot: spec.types for slot, spec in self.gear.slots.items() if slot.startswith("Weapon")}
        raws = build.call("equipped")["slots"]
        items = {item["slot"]: item for item in build.call("facts", fields=[])["items"]}
        for first, second in (("Weapon 1", "Weapon 2"), ("Weapon 1 Swap", "Weapon 2 Swap")):
            for here, there in ((first, second), (second, first)):
                item, other = items.get(here), items.get(there)
                if item is None or raws.get(here) is None or item["type"] in holds.get(here, ()) \
                        or item["type"] not in holds.get(there, ()) \
                        or (other is not None and other["type"] in holds.get(there, ())):
                    continue
                build.call("equip", slot=here, raw=None, fields=[])
                build.call("equip", slot=there, raw=raws[here], fields=[])
                notes.append(f"moved {item['name']} from {here} to {there} (a {item['type']}, which this skeleton holds "
                             "there)")
                items[there], items[here] = item, None
                raws[there], raws[here] = raws[here], None
                break

    @stage_log.timed("setup from the code")
    def setup_seed(self, quests: bool = True) -> None:
        """Start from the request's PoB code (PLAN.md §5.1, gate 4) and take out what the request
        doesn't allow: banned gems, uniques, item classes and passives; skill groups over the button
        cap; weapons the skeleton doesn't hold; the most expensive priced items while over budget;
        passives over the request level's points. Then add what it requires. Uniques are priced from
        the price table; the code's other items count as the user's own (no price)."""
        build, sk, ctx = self.build, self.skeleton, self.ctx
        build.phase = "seed"
        self.whole_start = True  # (ARM_FIRST_STEP: the seed is a whole build)
        filters = ctx.compiled.filters
        seed_xml = codes.decode(ctx.request.seed_code)
        play = play_state.of_xml(seed_xml)  # (SEARCHB44: the play a tool-made code carries; put on before the resolve below)
        loaded = build.call("loadXml", xml=play_state.without(seed_xml))
        # (PARSE2) an item whose base this engine's PoB data lacks: PoB's load drops it silently (ItemsTab.lua 1276);
        # each is now said, with its slot and base (the bridge's skippedItems)
        self.seed_notes.extend(import10.old_code_notes(loaded))  # (OLD1: a code from before 1.0)
        self.seed_notes.extend(import10.skipped_item_notes(loaded))
        # (R10 REL1; 1.0.0 line 1514) what the 1.0 load dropped from a 0.5 code: the 30% smaller jewel radius's passives
        self.radius_lost = import10.radius_losses(build, seed_xml)
        self.seed_notes.extend(import10.radius_notes(self.radius_lost, loaded))
        # (SEEDFIX1, an UNDERCOUNT: a private Benevolence code read a sixth of its DPS) the code's items get the ledger's item
        # corrections, as the search's own items do, before anything is scored, priced or locked (pasted_items)
        self.seed_notes.extend(pasted_items.correct_loaded(build.call, ctx.unique_gaps))
        # The code's configuration isn't trusted: a new build's, then the resolver turns on what
        # the build sustains (the code's quest choices stay, choose_quests revisits them)
        build.call("resetConfig", **boss_config(ctx.request))
        build.boss_stats = boss_stats(ctx.request)
        self.correct_passives()
        build.call("setLevel", level=ctx.level)
        self.seed_usable = usable_gems.on() and not usable_gems.lacking(build)  # (MECHR63: usable_gems.fit_seed)
        notes = self.seed_notes

        # Skill groups: banned gems out, the main skill's group main, buttons within the cap
        groups = build.groups()
        for group in reversed(groups):
            if group["fromItem"]:
                continue
            gems = [g for g in group["gems"] if g["name"] not in filters.forbidden_gems]
            if len(gems) == len(group["gems"]):
                continue
            notes.append(f"took {', '.join(g['name'] for g in group['gems'] if g not in gems)} out (banned)")
            if any(not g["support"] for g in gems):
                build.set_group(index=group["index"], gems=[{"name": g["name"], "level": g["level"],
                                                            "quality": g["quality"]} for g in gems])
            else:
                build.remove_group(group["index"])
        main = None
        # (SEARCH39; COV56's calibration, example build 7: Comet in a Cast on Critical group 3 and hand-cast in group 9,
        # the code's own main) the code's main group comes first when it holds the main skill, else the first that does
        if (found := main_group_of(build.groups(), sk.main_skill)) is not None:
            main, position = found
            build.set_group(index=main, main=True, fullDPS=True, mainActiveSkill=position, enabled=True)
        if main is None and sk.main_skill in ctx.gems:
            # (SEARCHD4: a free main-skill start on a skill the code lacks) its gem goes in as the main group; the
            # search's support rounds fill it
            main = build.set_group(gems=[{"name": sk.main_skill, "level": self.gems.entry_level(sk.main_skill), "quality": GEM_QUALITY}], main=True,
                                   fullDPS=True)["index"]
            notes.append(f"added {sk.main_skill} as the main skill (your code doesn't have it)")
        notes += fold_granted_twins(build)  # (GEM59, A51-20)
        if (gone := self.drop_sourceless()):  # (U270: a skill no gem gives, held as a gem)
            notes += gone
            if main is not None and (found := main_group_of(build.groups(), sk.main_skill)) is not None:
                build.set_group(index=found[0], main=True, fullDPS=True, mainActiveSkill=found[1], enabled=True)
        usable_gems.fit_character(self)  # (SEARCHB46 row 6)
        cap = ctx.request.max_buttons
        for group in usable_gems.buttons_off(build.groups(), ctx, sk.main_skill, set(ctx.request.require.skills), cap):
            build.set_group(index=group["index"], enabled=False)
            notes.append(f"switched {group['gems'][0]['name']} off (button cap {cap})")
        if not sk.swap:
            for group in build.groups():
                if not group["set1"]:
                    build.set_group(index=group["index"], set1=True, set2=True)

        # Items: what the skeleton holds and the request allows, priced where a price exists
        self.move_seed_weapons(notes)  # (SEARCHD4: a code's Sceptre into the off hand beside a required Wand)
        raws = build.call("equipped")["slots"]
        facts = build.call("facts", fields=[])
        kept: dict[str, ItemOption] = {}
        holds = {slot: spec.types for slot, spec in self.gear.slots.items() if slot.startswith("Weapon")}
        for item in facts["items"]:
            slot, raw = item["slot"], raws.get(item["slot"])
            unique = item["rarity"] in ("UNIQUE", "RELIC")
            banned = (unique and item["name"] in filters.forbidden_uniques) or item["type"] in filters.forbidden_item_classes
            if raw is None or banned or (slot.startswith("Weapon") and item["type"] not in holds.get(slot, ())):
                build.equip(slot, None)
                if raw is not None:
                    notes.append(f"took {item['name']} out of {slot} ({'banned' if banned else 'not this skeleton'})")
                continue
            # (FINALIZE12: by its real origin: a white base, the tool's own from an earlier result, or the user's code)
            price, confidence = gear_module.seed_item_label(slot, item["base"], item["rarity"],
                                                            getattr(ctx.request, "origin", None))
            if unique:
                entry = ctx.unique_prices.get(item["name"])
                price, confidence = (entry[0], "from the price table") if entry else (None, "unpriced (from your PoB code)")
            base = ctx.bases_by_name.get(item["base"]) or {}
            kept[slot] = ItemOption(item["name"], item["base"], item["type"], base.get("subType"), raw, unique,
                                    None if ctx.ssf else price, "ssf" if ctx.ssf else confidence,
                                    (base.get("req") or {}).get("level") or 0, rare=item["rarity"] in ("RARE", "MAGIC"))
        # (SEARCH36; the manager's 08:05 22 Nov) the user's own items in a seed run too, as Gear.setup does for a new
        # build (SEARCHB3's owned-gear feature): a unique the code holds that the user owns (owned_uniques) at price 0,
        # then each pasted item (owned_items) in its slot, locked, before the budget trim below
        # (UI5) each owned entry frees ONE copy: a seed's second copy of an owned unique keeps its price
        owned = dict(ctx.owned_counts["uniques"]) if hasattr(ctx, "owned_counts") else {
            n: 1 for n in getattr(ctx.request, "owned_uniques", None) or []}
        for slot in sorted(kept):
            option = kept[slot]
            if option.unique and owned.get(option.name, 0) > 0:
                owned[option.name] -= 1
                kept[slot] = owned_option(option)
        build.equipped = kept
        self.problems += self.gear.setup_owned()
        # (dearest first; equal prices by slot name, not PoB's per-process slot order: PERF12)
        for slot, option in sorted(kept.items(), key=lambda x: (-(x[1].price or 0.0), x[0])):
            if build.spent() <= ctx.budget + 1e-9:
                break
            if option.price:
                self.gear.put(slot, None)
                notes.append(f"took {option.name} out of {slot} (over the budget)")
        for name in dict.fromkeys(list(ctx.compiled.request.require.uniques)
                                  + ([ctx.request.weapon_unique] if ctx.request.weapon_unique else [])
                                  + ([sk.requires_unique] if sk.requires_unique else [])):
            held = next((s for s, o in build.equipped.items() if o.name == name), None)
            option = ctx.unique_option(name, *self.item_grants())
            if option is not None and name in owned:
                option = owned_option(option)  # (SEARCH36: the user owns it: price 0, as Gear.setup)
            if held is not None and name == sk.requires_unique \
                    and not required_items.wears_route(ctx, name, build.equipped[held]) and option is not None:
                # (SEARCHD4) the code's copy lacks the route's line (a Runemastered Treefingers: Hollow Palm Technique):
                # the plain unique, which carries it, goes in that slot instead
                notes.append(f"replaced your code's {build.equipped[held].version or 'copy of'} {name} in {held}: its "
                             f"lines don't carry {', '.join(required_items.route_passives(ctx, name))}, which this "
                             "skeleton's weapons need")
                self.gear.put(held, option)
            if held is None and option is not None and option.type == "Jewel":
                continue  # (SEARCHD3: a passive-tree socket, ensure_required_items)
            slot = held or (self.gear.slot_for(option) if option else None)
            if slot is None:
                self.problems.append(required_items.no_slot(self.gear, name, option))  # (SEARCHD3)
                continue
            if held is None:
                self.gear.put(slot, option)
            build.locked_slots.add(slot)
        for slot in self.gear.slots:
            if (slot.startswith("Weapon") or slot == "Ring 3") and slot not in build.equipped:
                bases = [o for o in self.gear.options(slot) if not o.unique]
                if bases:
                    self.gear.put(slot, max(bases, key=lambda o: o.level))

        # Required skills the code lacks
        present = {g["name"] for group in build.groups() for g in group["gems"]}
        for name in ctx.request.require.skills:
            if name in ctx.gems and name not in present:
                build.set_group(gems=[{"name": name, "level": self.gems.entry_level(name), "quality": GEM_QUALITY}], label="required")
        for group in build.groups() if self.swap_locked else []:
            if group["gems"] and group["gems"][0]["name"] in self.swap_locked:
                build.set_group(index=group["index"], set1=False, set2=True)
        missing = self.gems.add_required_supports()
        from builder.search import pins  # (UI2: supports pinned to a skill, into that skill's group)

        self.problems += pins.required_support_problems(self.ctx, sk.main_skill, missing)  # (MAINRULE5: a ban says so)

        self.problems += pins.place(self.gems)

        # Passives: banned ones out, required ones in, then within the request level's points
        # (FIXUP10: ascendancy passives too; allocatedNodes leaves them out, so a pasted build kept a banned one)
        allocated = held_passive_ids(build)
        if banned := sorted(allocated & self.tree.forbidden):
            build.allocate(remove=banned)
            notes.append(f"removed {len(banned)} banned passive(s)")
        self.tree.choose_default_attribute(sk.main_skill)
        self.require_ring_passive()
        self.ensure_required_items()  # (SEARCHD3)
        self.problems += [f"required passive {n} isn't reachable" for n in self.tree.allocate_required(sk.class_name)]
        ascended = held_passive_ids(build)
        no_room = self.tree.allocate_required_ascendancy()  # (MISSING11, U193)
        if trimmed := self.tree.trim_to_budget():
            notes.append(f"removed {trimmed} passive(s) over a level {ctx.level} character's points")
        if play:
            # (SEARCHB44, an UNDERCOUNT) a Continue run's or pasted tool code's start is the build as it was DELIVERED: without
            # its play run1fixed read x0.83 of itself, the floor the run is held to (play_state's note)
            dropped = play_state.put(self, play)
            notes.append("started from the play this code was delivered with (" + play_state.words(play).rstrip(".") + ")"
                         + (f"; not kept, no use of it here: {', '.join(dropped)}" if dropped else ""))
            self.play_loaded = True  # (AUDIT111 A67-576: what it left unpressed starts so; press_unpressed tries it once that start is read)
        elif pressed := self.start_presses(meters=True):
            notes.append(f"{', '.join(press_label(n) for n in pressed)}: your code doesn't say how often you press "
                         f"{'it' if len(pressed) == 1 else 'them'}, so the search starts with "
                         f"{'it' if len(pressed) == 1 else 'each'} pressed whenever it is ready")
        self.resolve()
        if no_room:  # (MISSING11, U193: the pasted build's own points are spent: the round trades some for the required ones)
            self.tree.ascendancy_round()
        if said := ascendancy_trade(self.tree, ascended, held_passive_ids(build)):  # (AUDIT112, A67-645)
            notes.append(said)
        self.gems.choose_active_skill()
        if quests:  # (UI10: a one-part run keeps the rewards the build took)
            self.conditions.choose_quests(**({"keep": True} if one_part(self) else {}))
        self.gear.sync_flasks()
        self.fit_seed_limits()  # (SEARCHD5)

    def fit_gem_counts(self) -> list[str]:
        """(SEARCHD6; the manager 30 Nov ~05:25, MECHB80's 43e23bcc35: a saved count of 10 on Fragments of the Past scored
        its volcano ten times, POE2T0626 380,808 -> 63,691 at 1) A pasted gem count above what the skill can keep alive is
        held to that limit, as the build raises it (bridge.gemCounts): a minion skill's minion limit and a totem's totem
        limit as PoB reads them; a skill with the game's Limit type and its own "..._allowed" stat, that stat plus its
        supports' base_limit_+ plus the build's "to Limit" lines, doubled by skill_has_double_limit (Overabundance III;
        KeywordPopups "Limit": "Certain skills can only have a limited number of effects active at once ... Certain
        support gems and items can modify skill effect limits"); any other skill 1 (one instance: a saved count there
        stands for hits the player expects, which the search's own models rate). Returns the notes."""
        said, gems = [], {}
        bond = any(p["name"] == ANCESTRAL_BOND for p in self.build.call("facts", fields=[]).get("passives") or [])
        undeath = getattr(self.assumptions, "undeath_limit", None)
        reviving = self.reviving_minions()
        for row in self.build.call("gemCounts")["rows"]:  # (a gem's skills: Glacial Bolt and Load Glacial Bolt; the most
            types = set(self.ctx.skill_types(row["name"]))  # permissive reading holds the gem)
            row = {**row, "temporary": temporary_minions(row, types, reviving)}
            cap, why = gem_count_cap(row, bond, undeath, row["temporary"])
            key = (row["group"], row["gem"])
            if key not in gems or cap > gems[key][1]:
                gems[key] = (row, cap, why)
        for (group, gem), (row, cap, why) in gems.items():
            if row["count"] <= cap:
                if "UNVERIFIED" in why:
                    said.append(f"{row['name']}'s saved count {row['count']:g} kept ({why})")
                continue
            self.build.call("setGemCount", group=group, gem=gem, count=cap, fields=[])
            said.append(f"{row['name']}'s saved count {row['count']:g} held to {cap} ({why})")
        if any(" held to " in n for n in said):
            self.resolve()
        self.kept_counts = gems  # (fit_seed_limits trims the persistent ones to the Spirit after the attribute step)
        self.counts_at = (bond, undeath)  # (refit_temporary_counts: the Archon value these caps read)
        return said

    def reviving_minions(self) -> dict[tuple, bool]:
        """{(group, skill name): whether its minions Revive} for each minion skill PoB lists (PoB's RevivingMinion flag,
        the game's is_resummoning_minion: bridge activeSkills' summon.reviveSpeed is set only with it)."""
        return {(s.get("group"), s.get("name")): (s.get("summon") or {}).get("reviveSpeed") is not None
                for s in self.build.call("activeSkills")["skills"] if s.get("summon")}

    def refit_temporary_counts(self) -> list[str]:
        """(SEARCHD8; the manager's brief 1 Dec, SEARCHD7's (5)(b): POE2T6186) fit_gem_counts reads Archon of Undeath's
        (up, factor) from the settle before the attribute, cost and Spirit steps, which can switch off what feeds it (on
        c9b6284982, the Skeletons its Offerings target: up 86% then, 60% settled). So each Temporary minion count is held
        again to its cap at the value read now, from its saved count: lowered where the settled value is lower, raised
        back toward the saved count where it is higher only while the Spirit still fits. Returns the notes."""
        gems = getattr(self, "kept_counts", None) or {}
        bond, before = getattr(self, "counts_at", (False, None))
        undeath = getattr(self.assumptions, "undeath_limit", None)
        if undeath == before:
            return []
        on = {g["index"] for g in self.build.groups() if g.get("enabled", True)}
        live = {(r["group"], r["gem"]): int(entry_count(r.get("count"))) for r in self.build.call("gemCounts")["rows"]}
        said: list[str] = []
        for key, (row, cap, why) in gems.items():
            if not row.get("temporary") or key[0] not in on or key not in live:
                continue
            new_cap, new_why = gem_count_cap(row, bond, undeath, True)
            target = min(int(entry_count(row.get("count"))), new_cap)
            if target == live[key]:
                continue
            self.build.call("setGemCount", group=key[0], gem=key[1], count=target, fields=[])
            if target > live[key] and number(self.build.call("stats", fields=["SpiritUnreserved"]).get(
                    "SpiritUnreserved")) < 0:
                self.build.call("setGemCount", group=key[0], gem=key[1], count=live[key], fields=[])
                continue
            said.append(f"{row['name']}'s count {live[key]} -> {target} with Archon of Undeath as the build settles "
                        f"({new_why})")
        if said:
            self.resolve()
        return said

    def fit_spirit(self, gems: dict, open_groups: Callable[[], list[dict]]) -> tuple[list[str], list[str]]:
        """(SEARCHD7 / SEARCHD8; RESEARCH77 R76-8: a persistent summon has NO Limit, the player sets the count with
        Spirit, "Set Minion Count: Allocate your spirit reserves"; RESEARCH53 R53: Persistent skills that don't fit the
        Spirit aren't on) A pasted build over its Spirit, made to fit as the player would: which minion to drop or which
        Persistent skill to leave off is the player's choice, so the search's own score picks it. While PoB's
        SpiritUnreserved is below 0, every way to free Spirit is tried: one fewer of each kept persistent minion count
        (gem_count_cap's minion row with no limit stat; PoB reserves Spirit per minion, CalcDefence getActiveSkillCount x
        the gem's count), and each open group that reserves Spirit switched off (never the main skill's, a required
        skill's or a set-2-only skill's: open_groups). Each trial is scored after one settle (our models read the trial
        build, so a minion or buff valued only by our models isn't read as free to drop), and the best-scoring one is
        kept; on an equal score, the one keeping most Full DPS (a side group's minions count there, not in a score read
        on the main skill alone). SEARCHD9 (AUDIT52 A52-6): ranked by score lost per Spirit freed, and after the last cut
        whatever now fits is put back, best first. Before SEARCHD8: the largest count was trimmed first (LOW), and every
        count before any group. Returns (count notes, names switched off)."""
        build = self.build
        on = {g["index"] for g in build.groups() if g.get("enabled", True)} if gems else set()
        kept = {key: row["count"] for key, (row, cap, why) in gems.items()
                if row.get("minion") and not row.get("own") and row["count"] > 1 and row.get("enabled", True)
                and key[0] in on}
        names = {key: gems[key][0]["name"] for key in kept}
        start = dict(kept)

        def over() -> bool:
            return number(build.call("stats", fields=["SpiritUnreserved"]).get("SpiritUnreserved")) < 0

        def spirit() -> float:
            return number(build.call("stats", fields=["SpiritUnreserved"]).get("SpiritUnreserved"))

        def state() -> tuple[float, float]:
            self.resolve()
            score = build.refresh()
            return round(score, 9), number(build.call("stats", fields=["FullDPS"]).get("FullDPS"))

        def trial(do: Callable[[], None], undo: Callable[[], None]) -> tuple[float, float, float]:
            do()
            free = spirit()
            score, full = state()
            undo()
            return score, full, free

        def cut_count(key: tuple, count: int) -> Callable[[], None]:
            return lambda: build.call("setGemCount", group=key[0], gem=key[1], count=count, fields=[])

        def switch(index: int, enabled: bool) -> Callable[[], None]:
            return lambda: build.set_group(index=index, enabled=enabled)

        # (SEARCHD9; AUDIT52 A52-6 on 7ae4a2b0, the manager 2 Dec 01:33) each cut is ranked by the score it costs PER
        # SPIRIT IT FREES (a group off frees a lot at once: by score lost alone it read as dear, so minions went first),
        # then, where the score can't tell them apart, by the Full DPS it costs per Spirit freed; a smaller change first
        # on a full tie. After the last cut, whatever now fits is put back, best first (a later, bigger cut can free more
        # than was needed: POE2T6190 dropped 2 Spectres before two groups also went off)
        removed: dict[int, dict] = {}  # (a switched-off group's kept counts, for the put-back)
        off_groups: list[tuple[int, str]] = []
        while over():
            now, base = spirit(), state()
            tries: list[tuple[tuple, str, Any]] = []
            for key, count in kept.items():
                if count > 1:
                    score, full, free = trial(cut_count(key, count - 1), cut_count(key, count))
                    if free > now:
                        tries.append((((base[0] - score) / (free - now), (base[1] - full) / (free - now), 0), "count", key))
            for g in open_groups():
                if any(number(s.get("spiritReserved")) > 0 for s in g["skills"]):
                    score, full, free = trial(switch(g["index"], False), switch(g["index"], True))
                    if free > now:
                        tries.append((((base[0] - score) / (free - now), (base[1] - full) / (free - now), 1), "group", g))
            if not tries:
                break
            _, kind, what = min(tries, key=lambda t: t[0])
            if kind == "count":
                kept[what] -= 1
                cut_count(what, kept[what])()
            else:
                build.set_group(index=what["index"], enabled=False)
                off_groups.append((what["index"], what["gems"][0]["name"] if what["gems"] else what["label"]))
                removed[what["index"]] = {k: c for k, c in kept.items() if k[0] == what["index"]}
                kept = {k: c for k, c in kept.items() if k[0] != what["index"]}
            self.resolve()
            build.refresh()
        while off_groups or any(kept[k] < start[k] for k in kept):
            base, backs = state(), []
            for key, count in kept.items():
                if count < start[key]:
                    score, full, free = trial(cut_count(key, count + 1), cut_count(key, count))
                    if free >= 0:
                        backs.append(((score, full), "count", key))
            for index, name in off_groups:
                score, full, free = trial(switch(index, True), switch(index, False))
                if free >= 0:
                    backs.append(((score, full), "group", (index, name)))
            if not backs:
                break
            best, kind, what = max(backs, key=lambda t: t[0])
            if best < base:  # (it fits, but the build scores worse with it: left out)
                break
            if kind == "count":
                kept[what] += 1
                cut_count(what, kept[what])()
            else:
                build.set_group(index=what[0], enabled=True)
                off_groups.remove(what)
                kept.update(removed.pop(what[0], {}))
            self.resolve()
            build.refresh()
        off = [name for _, name in off_groups]
        said = [f"{names[key]}'s saved count {start[key]:g} lowered to {count} (a persistent summon has no Limit; its "
                "count is what the build's Spirit holds: RESEARCH77 R76-8; which minion or Persistent skill to drop "
                "chosen by this search's score)" for key, count in kept.items() if count < start[key]]
        return said, off

    def fit_seed_limits(self) -> None:
        """(SEARCHD5; the manager 29 Nov: real imports read as breaking game limits, so every seeded start lost to a
        weaker legal build: POE2T6122 / 6123) A pasted character as the game can run it. An export records every socketed
        gem, but not which Persistent skills are switched on, and the game uses only what fits:
        - a skill gem whose attribute requirement the character doesn't meet can't be used (KeywordPopups "Attributes":
          "meet requirements to use Equipment and Gems"; 0.3.0: an unmet SUPPORT disables just that support): its group
          is switched off. Kept only if it lowers the requirement PoB reads (else the shortfall is another source's).
        - Persistent skills that don't fit in the Spirit aren't on (RESEARCH53 R53, HIGH: PoB's Spirit sources and
          reservations match the game; the exports carry no toggle state; KeywordPopups "Persistent": "often need to
          Reserve Spirit in order to be activated"; 0.3.0c / 0.2.0g: a Spirit skill that doesn't fit is disabled): which to
          keep is the player's choice, so the search's score picks, one group off at a time while Spirit is short.
        Never the main skill's group, a required skill's or a set-2-only skill's. Each change is said in the seed notes."""
        build, notes = self.build, self.seed_notes
        if counts := self.fit_gem_counts():  # (SEARCHD6: before the Spirit step: a count multiplies reservations too)
            notes.append("gem counts: " + "; ".join(counts) + " (PoB multiplies a skill's Full DPS by its gem's count, "
                         "and the game keeps only as many of a skill alive as its limit allows)")
        main = build.main_group()
        # (SEARCHD8, POE2T6187 / 6188 / 6190: 5f8320acfa names Summon Spectre and has two Summon Spectre groups; PoB's main
        # socket group is one, so the Spirit step switched the other, its 24 Spectres, off) the skeleton's main skill is
        # kept by name with the required ones
        kept = set(self.ctx.request.require.skills) | set(self.swap_locked) | {self.skeleton.main_skill}

        def open_groups() -> list[dict]:
            return [g for g in build.groups() if g["enabled"] and not (main and g["index"] == main["index"])
                    and not any(gem["name"] in kept for gem in g["gems"])]

        # Gems the character can't use
        fields = ["Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt"]
        stats = build.call("stats", fields=fields)
        short = [a for a in ("Str", "Dex", "Int") if number(stats.get(a)) < number(stats.get("Req" + a))]
        if short:
            groups = [g for g in open_groups() if not g["fromItem"]]
            names = sorted({gem["name"] for g in groups for gem in g["gems"]
                            if not gem["support"] and gem["name"] in self.ctx.gems})
            needs = build.call("gemRequirements", names=names, maxLevel=40)["gems"] if names else {}
            # (ITEMS28) "Ignore Strength Requirements to equip Melee Weapons and Melee Skills", which PoB doesn't read
            # (models.ignored_requirements): a melee skill gem's Strength need doesn't make it unusable
            from builder.search import models as models_mod

            melee_str = "Str" in short and any(models_mod.IGNORE_MELEE_STR.match((e.get("text") or "").strip())
                                               for e in build.call("sourceLines")["lines"])
            melee = {d["name"] for d in self.ctx.data.gems if "melee" in (d.get("tags") or [])} if melee_str else set()
            unusable: list[tuple[dict, str, str]] = []
            for g in groups:
                for gem in g["gems"]:
                    rows = needs.get(gem["name"]) or []
                    row = next((r for r in rows if r["level"] == gem["level"]), rows[-1] if rows else None)
                    if gem["support"] or not gem["enabled"] or row is None:
                        continue
                    if lacking := [f"{row[a.lower()]} {a}" for a in short if row[a.lower()] > number(stats.get(a))
                                   and not (a == "Str" and gem["name"] in melee)]:
                        unusable.append((g, gem["name"], ", ".join(lacking)))
                        break
            if unusable:
                for g, _, _ in unusable:
                    build.set_group(index=g["index"], enabled=False)
                after = build.call("stats", fields=fields)
                if all(number(after.get("Req" + a)) < number(stats.get("Req" + a)) or
                       number(after.get(a)) >= number(after.get("Req" + a)) for a in short):
                    # (SEARCHD7; RESEARCH73 R73-4 via the manager 30 Nov ~09:35: requirement REDUCERS first) the rows
                    # above are the gem's own requirement; PoB's Req applies what lowers it (CalcPerform 1897-1960:
                    # "Skill Gems have N% more / no Attribute Requirements" GlobalGemAttributeRequirements, "Attribute
                    # Requirements of Gems can be satisfied by your highest Attribute", Jarngreipr's "Strength can satisfy
                    # other Attribute Requirements of Melee Weapons and Melee Skills", "Ignore Attribute Requirements").
                    # So each group goes back on, and stays on unless PoB's own requirement then rises past the
                    # attribute: a gem the reducers make usable is never switched off
                    after = self.usable_again(unusable, after, short, fields)
                if unusable and all(number(after.get("Req" + a)) < number(stats.get("Req" + a)) or
                                    number(after.get(a)) >= number(after.get("Req" + a)) for a in short):
                    self.resolve()
                    notes.append("switched off " + "; ".join(f"{name} (it needs {need}; the build has "
                                                             f"{', '.join(str(round(number(stats.get(a)))) + ' ' + a for a in short)})"
                                                             for _, name, need in unusable)
                                 + ": the game doesn't let a character use a gem whose attribute requirement it doesn't "
                                 "meet, so it does nothing in the character the code came from")
                else:
                    for g, _, _ in unusable:
                        build.set_group(index=g["index"], enabled=True)

        # Skills the character can't pay for: insufficient Mana prevents a skill's use (patch 0.3.0b: Defy II
        # "disallowing Insufficient Mana from preventing the use of supported Attacks"; no gem in this game data carries
        # skill_usable_with_insufficient_mana, checked: GrantedEffectStatSets / PerLevel, Mods, PassiveSkills; PoB
        # doesn't model it either). PoB lists them by name only (Calcs.lua 533-556), so each group is checked by
        # switching it off: kept off only if that name's count drops. A pool the build doesn't pay costs from is left
        # alone (Pyromantic Pact: "Gain Infernal Flame instead of spending Mana for Skill costs", cost_pools_replaced)
        replaced = set(getattr(build, "cost_pools_replaced", None) or {})

        def cant_pay() -> dict[str, int]:
            lists = build.call("costWarnings")["lists"]
            counts: dict[str, int] = {}
            for field, pool in COST_WARNINGS.items():
                if pool.split()[-1] not in replaced:
                    for name in lists.get(field) or []:
                        counts[name] = counts.get(name, 0) + 1
            return counts

        unpaid, stopped = cant_pay(), []
        main_names = {s["name"] for s in main["skills"]} if main else set()
        for g in open_groups() if unpaid else []:
            names = [s["name"] for s in g["skills"] if unpaid.get(s["name"]) and s["name"] not in main_names]
            if not names:
                continue
            build.set_group(index=g["index"], enabled=False)
            now = cant_pay()
            if any(now.get(n, 0) < unpaid[n] for n in names):
                unpaid = now
                stopped.append(names[0])
            else:
                build.set_group(index=g["index"], enabled=True)
        if stopped:
            self.resolve()
            notes.append(f"switched off {', '.join(stopped)}: the build can't pay its cost (the game doesn't let a "
                         "character use a skill it hasn't the Mana / Life for), so it does nothing in the character the "
                         "code came from")

        # (SEARCHD7 / SEARCHD8, R76-8) Spirit over: one fewer kept persistent minion or one Persistent group off at a time,
        # the search's score picking (after the attribute and cost steps, so a group already off isn't tried)
        trimmed, off = self.fit_spirit(getattr(self, "kept_counts", None) or {}, open_groups)
        if trimmed:
            notes.append("gem counts: " + "; ".join(trimmed))
        if refit := self.refit_temporary_counts():
            notes.append("gem counts: " + "; ".join(refit))
        if off:
            spirit = build.stats
            notes.append(f"switched off {', '.join(off)}: the code's Persistent skills reserve more Spirit than the build "
                         f"has, and the game runs only those that fit (chosen by this search's score; "
                         f"{number(spirit.get('SpiritUnreserved')):,.0f} of {number(spirit.get('Spirit')):,.0f} Spirit "
                         "left unreserved)")

        self.fit_skill_slots(open_groups)

    def usable_again(self, unusable: list[tuple[dict, str, str]], after: dict, short: list[str],
                     fields: list[str]) -> dict:
        """(fit_seed_limits, SEARCHD7, R73-4) Each switched-off group back on; it stays on unless PoB's own requirement
        (reducers and "satisfied by" lines applied) then rises past the attribute. `unusable` keeps only those that went
        back off; returns the stats with them off."""
        build = self.build
        for g, name, need in list(unusable):
            build.set_group(index=g["index"], enabled=True)
            back = build.call("stats", fields=fields)
            if any(number(back.get("Req" + a)) > max(number(after.get("Req" + a)), number(back.get(a))) for a in short):
                build.set_group(index=g["index"], enabled=False)
            else:
                unusable.remove((g, name, need))
                after = back
        return after

    def fit_skill_slots(self, open_groups: Callable[[], list[dict]]) -> list[str]:
        """(fit_seed_limits' last step, SEARCHD7) The pasted groups the skill slots hold; the rest switched off. The
        names switched off (said in the seed notes)."""
        build, notes = self.build, self.seed_notes
        # Skill groups over the skill slots: the game has 9 skill slots plus the build's own (RESEARCH56 R56-15:
        # MEDIUM-HIGH for the 9; PoB CalcSetup "SkillSlots" 9, its "too many gem groups" warning); an export lists
        # every group the character has had socketed, so which fit is the player's choice: the one whose removal scores
        # best is switched off, one at a time, as PoB counts them (POE2T6137 / 6139: b19 and b07 delivered with 10), by
        # the count the objective holds a seeded line to (SEARCHD6: one count, the bridge's LedgerGemGroupsPoB)
        def slot_count() -> dict[str, int]:
            stats = build.call("stats", fields=[GEM_GROUPS_POB, SKILL_SLOTS])
            return {"groups": int(number(stats.get(GEM_GROUPS_POB))), "slots": int(number(stats.get(SKILL_SLOTS)) or 9)}

        # (SEARCHD7; THE USER 30 Nov 18:35: "an item-granted skill adds a skill slot and then immediately fills that slot
        # with its skill", net 0) a group the count doesn't charge (an item's own group; a user group led by an item- or
        # tree-granted meta, once SEARCH51's count is in: LedgerGemGroupsPoB) is never switched off for slots: one whose
        # removal doesn't lower the count goes back on and is left out of the next tries, and the next-best goes instead
        spare: list[str] = []
        free: set[int] = set()
        while (count := slot_count())["groups"] > count["slots"]:
            cases, groups = [], []
            for g in open_groups():
                slot = next((i for i, gem in enumerate(g["gems"], start=1) if gem["enabled"] and not gem["support"]),
                            None)
                if not g["fromItem"] and slot is not None and g["index"] not in free:
                    cases.append({"group": g["index"], "slot": slot, "remove": True})
                    groups.append(g)
            if not cases:
                break
            scored = build.gem_deltas(cases, skip_ehp=False)
            best = max(zip(scored, groups), key=lambda pair: pair[0][0])[1]
            build.set_group(index=best["index"], enabled=False)
            if slot_count()["groups"] >= count["groups"]:  # (the count didn't move: a group that costs no slot)
                build.set_group(index=best["index"], enabled=True)
                free.add(best["index"])
                continue
            self.resolve()
            spare.append(best["gems"][0]["name"] if best["gems"] else best["label"])
        if spare:
            notes.append(f"switched off {', '.join(spare)}: the code has more skill groups on than the build has skill "
                         f"slots ({count['slots']}), so the ones that add least by this search's score are off")
        return spare

    def gem_types(self, name: str) -> set[str]:
        return set((self.ctx.gems.get(name) or {}).get("skillTypes") or [])

    def correct_passives(self) -> None:
        """Ledger corrections for passive lines PoB ignores (once per engine; the tree is shared)."""
        apply_passive_corrections(self.build, self.ctx)

    def adopt_granted_skill(self, source: str) -> None:
        """Make the group of a skill a passive or unique grants the main group; NoMainSkill when nothing grants it here."""
        build, skill = self.build, self.skeleton.main_skill
        if not any(granted_skill_is(g, s, skill) for g in build.groups() for s in g["skills"]):
            self.tree.ascendancy_round()  # an ascendancy passive arrives with the ascendancy allocation
        for group in build.groups():
            for position, active in enumerate(group["skills"], start=1):
                if granted_skill_is(group, active, skill):
                    build.set_group(index=group["index"], main=True, fullDPS=True, mainActiveSkill=position)
                    return
        raise NoMainSkill("; ".join([f"{skill} didn't appear after taking {source}", *self.problems]))

    def sourceless(self) -> list[dict]:
        """(MISSING13, U270) The build's own groups that hold a skill no gem gives (granted_sources.sourceless)."""
        return granted_sources.sourceless(self.build.groups(), [{"type": o.type} for o in self.build.equipped.values() if o is not None],
                                          self.ctx.all_gems)

    def drop_sourceless(self, at_the_end: bool = False) -> list[str]:
        """(U270) A pasted build that holds, as a gem, a skill only an item, a passive or a rare's suffix gives: the gem goes out,
        and the skill counts only from what the build really has. Returns what it did, for the notes. `at_the_end` (OLD1, U300): before
        the finish reads the build, for a pair of a loaded code (the item's own group and the code's copy with its supports) whose
        item the search has replaced: the copy alone made the whole build one that nobody can have, and it was refused. The main
        skill's group stays: without its source there is no build to save."""
        build, ctx = self.build, self.ctx
        groups = {g["index"]: g for g in build.groups()}
        items = [{"type": item.get("type")} for item in build.call("facts", fields=[]).get("items") or []]
        notes, rows = [], granted_sources.sourceless(list(groups.values()), items, ctx.all_gems)
        if at_the_end:
            rows = [row for row in rows if not groups[row["index"]].get("main")]
        for index in sorted({row["index"] for row in rows}, reverse=True):
            out = [row for row in rows if row["index"] == index]
            names = {row["skill"] for row in out}
            kept = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in groups[index]["gems"] if g["name"] not in names]
            if any(not g["support"] and g["name"] not in names for g in groups[index]["gems"]):
                build.set_group(index=index, gems=kept)
            else:
                build.remove_group(index)
            if at_the_end:
                notes += [f"took {row['skill']} out: no gem gives it, and the build no longer has what gave it "
                          f"({granted_sources.describe(ctx, row['skill'])})" for row in out]
                continue
            notes += [f"took {row['skill']} out of your code's gems: no gem gives it, it comes from "
                      f"{granted_sources.describe(ctx, row['skill'])}, " + (
                          "and that copy stays" if row["worn"] else granted_sources.OTHER_SET if row["idle"] else
                          "and your code has none of that in either weapon set") for row in out]
        return notes

    def main_missing(self) -> str | None:
        """(SEARCHB48) Why the skill the setup is built around isn't in the build (yet), None when it is or can't be told.
        Only one an item or a passive grants can go missing: a gem's group is the search's own."""
        sk = self.skeleton
        groups = self.build.groups() if sk.granted_by else []
        listed = [(g, s) for g in groups if g.get("enabled") is not False for s in g.get("skills") or ()]
        if not listed or any(granted_skill_is(g, s, sk.main_skill) for g, s in listed):
            return None
        return f"{sk.granted_by.split(':', 1)[-1]}, which grants it, isn't in the build"

    def state(self) -> dict:
        snap = self.build.snapshot()
        return {
            "xml": snap["xml"], "equipped": snap["equipped"], "locked": sorted(self.build.locked_slots),
            "required": sorted(self.tree.required), "active": self.conditions.active,
            "shortlist": self.gems.shortlist, "meta_shortlist": self.gems.meta_shortlist, "gear_shortlist": self.gear.shortlist, "attribute": self.tree.attribute,
            "gear_resume": self.gear.resume,
            # (SEARCHB28, EMPTY_GEAR_SIZED: each slot's last visit seconds on this line; recorded only with the switch on)
            "gear_visit_seconds": dict(getattr(self.gear, "visit_seconds", None) or {}),
            "multipliers": dict(self.build.objective.multipliers), "assumed_mods": self.assumptions.mods,
            # (the raises so far: a line's next task must not count from 0, or each task's second raise clears the
            # tree again, as every task of gate 4's 2b75b runs did: lines at 15K with no supports, POE2T194-197)
            "escalations": self.escalations,
            "extra_groups": [[k, v] for k, v in sorted(self.assumptions.extra_groups.items())],
            "required_names": sorted(self.tree.required_names), "sources": sorted(self.tree.sources),
            "required_ascendancy": sorted(self.tree.required_ascendancy),  # (MECHR61)
            "extra_stats": dict(self.build.extra_stats), "recovery_sources": dict(self.build.recovery_sources),
            "recovery_main_hits": dict(getattr(self.build, "recovery_main_hits", None) or {}),  # (SEARCH50, as state.py)
            "character_runes": [[k, list(v)] for k, v in sorted(self.build.character_runes.items())],
            "squire_gear": dict(getattr(self.build, "squire_gear", None) or {}),  # (ITEMS22: not in the XML)
            "squire_judged": sorted(squire_gear.judged(self.build)),  # (SQUIRE2)
            "coins": [dict(c) for c in getattr(self.build, "coins", None) or []],  # (ITEMS24: Prospero's Coins)
            "play": play_state.read(self),  # (MECHR62: every play choice, play_state.FIELDS; the ones below are older keys)
            "curse_lapse": sorted(getattr(self.build.objective, "curse_lapse", None) or ()),  # (choose_curse_lapse)
            # (SEARCHB38: choose_moving's per-skill standing readings, with the walking box in `active`)
            "moving_scales": [[k[0], k[1], v] for k, v in (getattr(self.build.objective, "moving_scales", None)
                                                           or {}).items()],
            "moving_main": float(getattr(self.build.objective, "moving_main", 1.0) or 0.0),
            "remnant_skip": bool(getattr(self.build.objective, "remnant_skip", False)),  # (choose_remnant_walk)
            "remnant_press": dict(getattr(self.build.objective, "remnant_press", None) or {}),  # (choose_remnant_press)
            "communion_feed": bool(getattr(self.build.objective, "communion_feed", False)),  # (choose_communion_feed)
            "infused": self.assumptions.infused, "infused_skipped": self.assumptions.infused_skipped,
            "problems": self.problems,
            "unfinished": unfinished.rows(self.build),  # (SEARCHD1 hook: what a deadline cut, carried with the line)
            "coarse_parts": coarse_fill.state(self),  # (SEARCHB34: the coarse pass's picks, for the end's notes)
            # (SEARCH64; GEM70 via the manager 5 Dec 19:10) the relevel step's notes go on with the line: finalize runs
            # in a fresh Search on another worker, and Gems.level_rows read none there ("Gem level:" rows lost)
            "relevel_notes": [dict(n) for n in getattr(self.gems, "relevel_notes", [])],
            # (SEARCH72) the corpse pair's trials (Gems.corpse_pair_option) go on with the line, to the result
            "corpse_pairs": [dict(n) for n in getattr(self.gems, "corpse_pair_log", [])][-20:],
            # (JEWEL4, SEARCHD1's gap) the jewels left short of their slots, still equipped: a later step or finalize
            # (a fresh Search) keeps their "Not finished" notes (Jewels.unfinished_notes -> finalize's assumptions, which
            # run.unfinished_rows joins to SEARCH-D's record by (step, slot): one row per jewel, never a second copy)
            "jewel_turns": dict(self.jewels.turns),  # (U330 D: jewel_turns, empty while it is off)
            "fine_turns": fine_turns.saved(self),  # (U330 C: empty while it is off)
            "part_turns": turn_notes.saved(self),  # (U330 F: empty while it is off)
            "jewels_unfinished": {raw: dict(info) for raw, info in self.jewels.unfinished.items()
                                  if any(o is not None and o.raw == raw for o in self.build.equipped.values())},
            "press_choices": press_choices(self.build), "press_rows": copy.deepcopy(self.press_rows),
            "upkeep_rows": copy.deepcopy(self.upkeep_rows),
            "totem_main": (getattr(self, "totem_main_name", None), copy.deepcopy(getattr(self, "totem_main_rows", None) or {})),  # (MECHR45)
            "upkeep_dropped": copy.deepcopy(getattr(self, "upkeep_dropped", None) or {}),
            "line": {"passes": self.line_passes, "step": self.resume_step, "sweep": self.resume_sweep,
                     "short": self.line_short, "first_cut": self.first_cut,
                     "kicked": sorted(self.kicked), "rebuilt": self.gems.rebuilt, "curses_tried": self.gems.curses_tried,
                     "tree_rebuilt": self.tree_rebuilt, "fill_seen": copy.deepcopy(self.fill_seen),
                     "idle": copy.deepcopy(self.idle), "empty_gear": self.empty_gear_done} if PERSIST_LINES else None,
            # (R10 NEWS3, the manager 10 Dec 13:09 grant) the 1.0 virtual class / ascendancy / nodes PoB's XML lacks
            "virtual": _virtual_state(self.build),
            **(carried_uptimes(self) if CARRY_UPTIMES else {}),  # (PERF189 row 2)
        }

    # The objective's per-build factors (not its requirement weights: an escalation raises those for the rest of the
    # search, and a restore must not undo it)
    SCORING_FIELDS = ("extra", "added_dps", "added_parts", "added_named", "added_owners", "clear_added", "entry_scales", "press_scales", "whole_scales", "cull_scale", "press_choices",
                      "press_busy", "glory_busy", "upkeep_busy", "upkeep_rates", "life_factor", "uptime_factor",
                      "floor_deltas", "involvement", "main_entry",
                      # (MECHR62, A67-539: a rejected minion count stayed in the main skill's score, 196.4 for 122.5; and the
                      # flask slots' part of uptime_factor, which a restore left at the trial's)
                      "main_gem_count", "flask_uptime_factor",
                      "main_dot_reach")  # (SEARCH71: involvement, the named main's weights; MECHR10: main_dot_reach)
    # (SEARCH55; AUDIT52 A52-3 / A52-7) the readings left on the Build that describe the state they were read in, carried
    # with it so a restore after a rejected trial doesn't leave the REJECTED state's: weighed_dps (the last weighed
    # headline, fight_ramp.real_fight's; 1aa2456756 ended on 47,504.16 vs its headline 47,828.31), minion_alive and
    # minion_boss_kills (MECH-B's, read by conditions one pass behind). A field absent here is simply not carried
    # (BEAST5, on loan; AUDIT53 A53-22 (2) / A53-3: the tamed beasts' grounds / breaks and the Companion limit's dropped
    # groups are written by the assumptions AFTER the conditions settle, so a restore that left them would have the next
    # settle read the trial's beasts)
    BUILD_FIELDS = ("weighed_dps", "minion_alive", "minion_dead", "repulsion_paid", "minion_boss_kills", "minion_life_slope", "beast_grounds", "beast_breaks", "companion_dropped",
                    "main_totem_place", "ledger_pin",  # (TIME5: main_totem_place; SEARCH73: ledger_pin)
                    "ledger_first",  # (SEARCHB48: REQUIRED_PRESS)
                    # (R10 MODEL16, the manager 17:58) the cost shares Assumptions.mana_cap leaves on the Build and
                    # added_stats publishes (objective.COST_CAP_PAID, MAIN_COST_SHARE, TOTEM_PLACING_MANA: cost_paid's
                    # inputs): carried with the state, so a restore after a rejected trial never scores with the trial's
                    "cost_cap_paid", "main_cost_share", "totem_placing_spend",
                    "cost_cap_gap",  # (SEARCHB29: objective.COST_CAP_GAP, the named main's gap at x0)
                    "mana_curve",  # (FIX3, U286: your Mana over the fight, read by the Low Mana state a round behind)
                    "life_curve",  # (U425: your Life over the fight, where skills cost Life)
                    "life_stand", "life_flow", "rift_share",  # (U820: the Life that stands while skills Sacrifice it; Temporal Rift's share)
                    "null_trap_mana_pay", "null_trap_throws",  # (MECHR65: duplicity.MANA_PAY, THROWS, a round behind)
                    "cost_cap_drain",  # (SEARCHB35, F43: objective.COST_CAP_DRAIN, the cap's drains on the paying pools)
                    "cost_cap_drain_flow",  # (MISSING11, U205: objective.DRAIN_FLOW, what each of them was made from)
                    # (R10 MODEL17: assumptions.COST_CUT_READERS, the cost cut PoB holds on the main's uses)
                    "main_cost_cut", "main_cost_cut_of", "main_cost_cut_charged",  # (ROLES3, A67-358: the charged cut)
                    "press_rate_fit",  # (ROLES3: models.PRESS_RATE_FIT, the Mana fit of the chosen press rates)
                    "press_rate_fit_pools",  # (ROLES4: assumptions.LIFE_PRESS_FIT, each pool's own fit)
                    # (GEMR19, AUDIT101 A67-399: published a round behind; restored so a rejected trial's can't leak)
                    "vaal_blood_ground", "bf_rates",
                    "ghorr_withered",  # (MISSING8: Covenant of Ghorr's swarms, conditions._withered_stacks, a round behind)
                    "bat_blood_ground", "bat_leech", "stands_still", "core_rates",  # (MISSING8: the Bat Idol's trail and Leech)
                    "bloodwell_seconds",  # (U452: how long a Bloodwell lasts where one is held, read by the flasks a round behind)
                    "glare_novas", "step_hits",  # (U451: Blazing Glare's Novas, a round behind; Infernal Step's hits on yourself)
                    "plunge_blood_ground",  # (MECHR14: Blade Plunge's Blood Ground, read a round behind)
                    "blood_pool_ground")  # (GEMR38: Blood Pool's (DoT, uptime), for mech-r1's Blood Fever)
    # (SEARCHB45; POE2T36735, THE USER's build: a finish step stopped inside its 5 m distance trial, the 2 m build restored,
    # and its conditions still read "the boss 5 m away, outside your Presence") the play choices and the conditions' own
    # record, carried with the state: a restore used to keep the rejected trial's. The conditions go back before the
    # after_load hooks, so Conditions.sync (which reads the values from PoB's config) finds the state's own evidence, off
    # values and distance. CONDITION_FIELDS' last three say which boss shares the config holds (Conditions.resolve writes
    # one only when it differs)
    PLAY_FIELDS = tuple(play_state.FIELDS)  # (MECHR62: the one list, play_state's; a new choice goes in there)
    CONDITION_FIELDS = ("active", "distance", "moving", "stationary_off", "freeze_share", "stop_written", "chill_written")
    ASSUMPTION_FIELDS = ("mods", "active", "extra_groups", "stat_sets", "full_set", "infused", "infused_skipped", "cooldown_fallback",
                         "count_held")  # (MECHD30: mana_cap's cut through a totem main's kept totems)
    # (MECHR62, AUDIT108 A67-535 / 539, the class behind them) A snapshot carries EVERY other attribute of the objective, the
    # assumptions and the conditions too, so one a later change adds can't be left at a rejected trial's, as Build.carried
    # does for the build's own (SEARCH56) and final_choices for these two. NOT_CARRIED: the ones a restore leaves alone.
    # POE2_SEARCH_CARRY_PLAY=0: none of them, as before
    NOT_CARRIED = {
        # (the request's, the weights an escalation raised, and what a caller sets and puts back around its trials)
        "objective": frozenset({"ctx", "base_full", "goal", "style", "penalties", "_fields", "on_death", "groups_enforced",
                                "slots_hard", "multipliers", "points_slack", "penalty", "_found_for", "alt_batch",
                                "half",  # (MISSING6, U104: Build.snapshot keeps it, beside the side it belongs to)
                                # (TRAIN195, POE2T38573) the live Assumptions itself (SEARCHB49, djinn_main), whose own fields are
                                # carried below: a copy of it was made for every state saved, and a restore put that copy in its
                                # place, so a named djinn Command's share was read from the notes of the state it was saved in
                                "assumed",
                                "alt_case", "alt_recorder"}),
        # (kept by their own key, so right for any state: the monsters' ratings and the caches; ledger_switch: _switch's)
        "assumptions": frozenset({"build", "monster_short", "monster_rated", "minion_cache", "ledger_switch", "_rest_cert",
                                  "_glory_feed_cache", "_breach_walk", "_target_walk"}),
        "conditions": frozenset({"build"}),
    }
    # (their rounds hold the dict itself while they try rates, so it is refilled in place; its memo of builds seen stays)
    CARRIED_IN_PLACE = ("commands", "demise")

    def _carried_owners(self) -> list[tuple[str, dict, frozenset]]:
        """[(kind, the owner's attributes, the names not carried by _carried_rest)]"""
        rows = (("objective", self.build.objective, (*Search.SCORING_FIELDS, *Search.PLAY_FIELDS)),
                ("assumptions", self.assumptions, Search.ASSUMPTION_FIELDS),
                ("conditions", self.conditions, (*Search.CONDITION_FIELDS, "uptimes", "found_uptimes")))
        return [(kind, getattr(owner, "__dict__", {}), Search.NOT_CARRIED[kind] | frozenset(listed))
                for kind, owner, listed in rows]

    def _carried_rest(self) -> dict:
        """(MECHR62) {kind: {attribute: a copy}} for what NOT_CARRIED's note says."""
        out = {}
        for kind, held, skip in Search._carried_owners(self):
            out[kind] = {k: _carry_copy({n: x for n, x in v.items() if n != "memo"}
                                        if k in Search.CARRIED_IN_PLACE and isinstance(v, dict) else v)
                         for k, v in held.items() if k not in skip}
        return out

    def _put_carried_rest(self, rest: dict) -> None:
        for kind, held, skip in Search._carried_owners(self):
            kept = rest.get(kind) or {}
            for k in [k for k in held if k not in skip and k not in kept]:
                del held[k]  # (the state never had it)
            for k, v in kept.items():
                now = held.get(k)
                if k in Search.CARRIED_IN_PLACE and isinstance(now, dict):
                    memo = {"memo": now["memo"]} if "memo" in now else {}
                    now.clear()
                    now.update({**_carry_copy(v), **memo})
                else:
                    held[k] = _carry_copy(v)

    def _build_fields(self) -> tuple[str, ...]:
        """BUILD_FIELDS, and with the quick turn on (U330 B) the share of its uses the main skill pays for: the what-ifs read each
        case at the pace it would pay by it (state.cap_factor), and after a rejected trial they went on with the trial's."""
        return (*self.BUILD_FIELDS, *(("mana_cap_scale", "mana_cap_pace") if quick_turn.on() else ()))

    def _scoring_state(self) -> dict:
        """What the score rests on outside PoB's XML, for Build.snapshot (Build.snapshot_state)."""
        objective, assumptions, conditions = self.build.objective, self.assumptions, self.conditions
        rest = Search._carried_rest(self) if CARRY_PLAY else None
        return {"rest": rest, **copy.deepcopy({
            "objective": {k: getattr(objective, k, None) for k in self.SCORING_FIELDS},
            "assumptions": {k: getattr(assumptions, k) for k in self.ASSUMPTION_FIELDS},
            "play": {k: getattr(objective, k) for k in Search.PLAY_FIELDS if hasattr(objective, k)} if CARRY_PLAY else None,
            "conditions": {k: getattr(conditions, k) for k in Search.CONDITION_FIELDS if hasattr(conditions, k)}
            if CARRY_PLAY else None,
            "uptimes": conditions.uptimes, "found_uptimes": getattr(conditions, "found_uptimes", None),
            "uptime_cache": self.uptime_cache, "uptime_floor": self.uptime_floor, "uptime_rows": self.uptime_rows,
            "uptime_groups": getattr(self, "uptime_groups", None) or {},  # (SEARCH54)
            "play_notes": self.play_notes, "press_rows": self.press_rows, "upkeep_rows": self.upkeep_rows,
            "totem_main": (getattr(self, "totem_main_name", None), copy.deepcopy(getattr(self, "totem_main_rows", None) or {})),  # (MECHR45)
            "upkeep_dropped": getattr(self, "upkeep_dropped", None) or {},
            # (SEARCH56; MECHC86's find, the manager 2 Dec 12:29) the flask / charm charge state Gear.sync_flasks read
            # for the state saved: a restore used to keep the last trial's (its uptimes and recovery read from it)
            "charges": getattr(getattr(self, "gear", None), "charges", None),
            # (ROLES10, FIX186D POE2T34221: the unfed granted metas gems.seed_unfed_spell noted; a restore used to keep the
            # last trial's, so the note named a meta the kept item doesn't hold)
            "unfed_metas": getattr(getattr(self, "gems", None), "unfed_metas", None),
            "build": {k: getattr(self.build, k) for k in Search._build_fields(self) if hasattr(self.build, k)}})}

    def _put_scoring_state(self, saved: dict) -> None:
        if saved.get("rest") is not None:
            Search._put_carried_rest(self, saved["rest"])
        saved = copy.deepcopy({k: v for k, v in saved.items() if k != "rest"})
        for k, v in saved["objective"].items():
            setattr(self.build.objective, k, v)
        for k, v in saved["assumptions"].items():
            setattr(self.assumptions, k, v)
        for owner, fields, kept in ((self.build.objective, Search.PLAY_FIELDS, saved.get("play")),
                                    (self.conditions, Search.CONDITION_FIELDS, saved.get("conditions"))):  # (SEARCHB45)
            for k in fields if kept is not None else ():
                if k in kept:
                    setattr(owner, k, kept[k])
                else:
                    vars(owner).pop(k, None)  # (the state never had it)
        self.conditions.uptimes = saved["uptimes"]
        if saved["found_uptimes"] is not None:
            self.conditions.found_uptimes = saved["found_uptimes"]
        self.uptime_cache, self.uptime_floor = saved["uptime_cache"], saved["uptime_floor"]
        self.uptime_groups = saved.get("uptime_groups") or {}
        self.uptime_rows, self.play_notes = saved["uptime_rows"], saved["play_notes"]
        self.press_rows = saved.get("press_rows", {})
        self.totem_main_name, self.totem_main_rows = saved.get("totem_main") or (None, {})  # (MECHR45)
        self.upkeep_rows = saved.get("upkeep_rows", {})
        self.upkeep_dropped = saved.get("upkeep_dropped", {})
        if saved.get("charges") is not None and getattr(self, "gear", None) is not None:  # (SEARCH56)
            self.gear.charges = saved["charges"]
        if saved.get("unfed_metas") is not None and getattr(self, "gems", None) is not None:  # (ROLES10)
            self.gems.unfed_metas = saved["unfed_metas"]
        kept = saved.get("build") or {}
        for k in Search._build_fields(self):  # (SEARCH55, A52-3 / A52-7: a field the state never had is dropped, not carried)
            if k in kept:
                setattr(self.build, k, kept[k])
            else:
                vars(self.build).pop(k, None)

    def load(self, state: dict) -> None:
        # (SEARCHB50, D48: as setup and setup_seed do) the enemy the request names, for the models that read it from the build.
        # Without it every later step (improving, finishing) scored against the default pinnacle boss
        self.build.boss_stats = boss_stats(self.ctx.request)
        if both_halves.on(self.ctx.request):  # (MISSING6, U104: a task cut on its map side left this engine that side's settings)
            self.build.call("resetConfig", **boss_config(self.ctx.request))
        self.build.squire_gear = dict(state.get("squire_gear") or {})  # (ITEMS22: Build.call re-applies them after the load)
        self.build.squire_judged = set(state.get("squire_judged") or ())  # (SQUIRE2: squire_gear.judged)
        self.build.coins = [dict(c) for c in state.get("coins") or []]  # (ITEMS24: so does it Prospero's Coins)
        self.build.call("loadXml", xml=state["xml"])
        self.whole_start = True  # (ARM_FIRST_STEP: a line's state is a whole build)
        _put_virtual_state(self.build, state.get("virtual"))  # (R10 NEWS3: loadXml cleared the virtual ascendancy)
        self.correct_passives()
        self.build.equipped = dict(state["equipped"])
        self.build.locked_slots = set(state["locked"])
        unfinished.load(self.build, state.get("unfinished"))  # (SEARCHD1 hook: the line's rows go on with it)
        coarse_fill.load(self, state.get("coarse_parts"))  # (SEARCHB34)
        self.gems.relevel_notes = [dict(n) for n in state.get("relevel_notes") or []]  # (SEARCH64; GEM70: level_rows)
        self.gems.corpse_pair_log = [dict(n) for n in state.get("corpse_pairs") or []]  # (SEARCH72)
        self.build.objective.multipliers = dict(state.get("multipliers") or {})
        self.escalations = state.get("escalations", 0)
        self.assumptions.mods = list(state.get("assumed_mods") or [])
        self.assumptions.extra_groups = {k: v for k, v in state.get("extra_groups") or []}
        self.build.objective.extra = bool(self.assumptions.extra_groups)
        self.build.extra_stats = dict(state.get("extra_stats") or {})
        self.build.recovery_sources = dict(state.get("recovery_sources") or {})
        self.build.recovery_main_hits = dict(state.get("recovery_main_hits") or {})  # (SEARCH50: with recovery_sources)
        self.build.character_runes = {k: (v[0], v[1]) for k, v in state.get("character_runes") or []}  # (XML: the slots)
        self.build.objective.moving_scales = {(k[0], k[1]): float(k[2]) for k in state.get("moving_scales") or []}
        self.build.objective.moving_main = float(state.get("moving_main", 1.0))  # (SEARCHB38)
        if state.get("curse_lapse"):  # (models.CURSE_LAPSE = "curse_lapse": choose_curse_lapse's choice)
            self.build.objective.curse_lapse = set(state["curse_lapse"])
        self.build.objective.remnant_skip = bool(state.get("remnant_skip"))  # (choose_remnant_walk's choice)
        self.build.objective.remnant_press = dict(state.get("remnant_press") or {})  # (choose_remnant_press's choice)
        self.build.objective.communion_feed = bool(state.get("communion_feed"))  # (choose_communion_feed's choice)
        play_state.put_fields(self.build.objective, state.get("play") or {}, skip=state)  # (MECHR62: those with no key above)
        self.assumptions.infused = state.get("infused")  # (the Infused set the XML calculates, at its share)
        self.assumptions.infused_skipped = dict(state.get("infused_skipped") or {})
        self.assumptions.reinstall()
        self.build.refresh()
        if CARRY_UPTIMES:  # (PERF189 row 2: the line's part-time ratios, as follow_uptimes left them)
            load_carried_uptimes(self, state)
        self.tree.required = set(state["required"])
        self.tree.required_names = set(state.get("required_names") or self.tree.required_names)
        self.tree.required_ascendancy = set(state.get("required_ascendancy") or self.tree.required_ascendancy)
        self.tree.sources = set(state.get("sources") or [])
        self.tree.attribute = state["attribute"]
        self.conditions.active = dict(state["active"])
        if state.get("play"):  # (MECHR62: walking, standing still and the ledger's order had no key: moving_scales came alone)
            play_state.put_stance(self, state["play"])
        self.gems.shortlist = state["shortlist"]
        self.gems.meta_shortlist = state.get("meta_shortlist")
        self.gear.shortlist = dict(state.get("gear_shortlist") or {})
        self.gear.resume = state.get("gear_resume")
        self.gear.visit_seconds = dict(state.get("gear_visit_seconds") or {})  # (SEARCHB28, EMPTY_GEAR_SIZED)
        self.problems = list(state["problems"])
        self.jewels.unfinished.update({raw: dict(info) for raw, info in (state.get("jewels_unfinished") or {}).items()})  # (JEWEL4)
        self.jewels.turns = dict(state.get("jewel_turns") or {})  # (U330 D)
        fine_turns.loaded(self, state.get("fine_turns"))  # (U330 C)
        turn_notes.loaded(self, state.get("part_turns"))  # (U330 F)
        setattr(self.build.objective, PRESS_CHOICES, dict(state.get("press_choices") or {}))
        self.press_rows = copy.deepcopy(state.get("press_rows") or {})
        self.totem_main_name, self.totem_main_rows = copy.deepcopy(state.get("totem_main") or (None, {}))  # (MECHR45)
        self.upkeep_rows = copy.deepcopy(state.get("upkeep_rows") or {})
        self.upkeep_dropped = copy.deepcopy(state.get("upkeep_dropped") or {})
        if self.press_sync():
            self.build.score = self.build.objective.score(self.build.stats)
        line = state.get("line") if PERSIST_LINES else None
        if line:
            self.line_passes, self.resume_step, self.resume_sweep = line["passes"], line["step"], line["sweep"]
            self.line_short = line.get("short")
            self.first_cut = line.get("first_cut")
            self.kicked.update(line.get("kicked") or [])
            self.gems.rebuilt = bool(line.get("rebuilt"))  # (the support rebuild: once per line, SEARCH_PLAN.md §6)
            self.gems.curses_tried = bool(line.get("curses_tried"))  # (the seeded curse trial: once per line, SEARCH29)
            self.empty_gear_done = bool(line.get("empty_gear"))  # (SEARCH71 EMPTY_GEAR_FIRST: once per line)
            self.tree_rebuilt = bool(line.get("tree_rebuilt"))
            self.fill_seen = [list(k) for k in line.get("fill_seen") or []]
            self.idle = {k: list(v) for k, v in (line.get("idle") or {}).items()}
        self.fold_twins()
        self.gear.sync_flasks()

    def fold_twins(self) -> bool:
        """(SEARCHB46 row 3, an OVERCOUNT: a private build delivered 2% above what its own code reads) A granted
        skill the build also holds as a written group (an import's, with its supports) is one skill in game: setup_seed
        folds the pair (GEM59, fold_granted_twins). But PoB makes a granted group anew, switched on, whenever its source
        is taken again (CalcSetup: the ascendancy step moving off the node and back), so the pair came back in the
        search; include_granted then put the copy in Full DPS and Herald of Chayula counted twice
        (POE2T36886). Folded again at every load of a line's state and before a granted group may join Full DPS. True if
        a copy was switched off."""
        notes = fold_granted_twins(self.build)
        self.seed_notes.extend(n for n in notes if n not in self.seed_notes)
        return bool(notes)

    SETTLE_ROUNDS = 10  # (settle_still: the boss's Freeze on you settles in 3-4, MECHC40's probe POE2T3739)

    def ledger_note(self) -> dict | None:
        """The time ledger's note (models.player_time_ledger) from the last models pass, or None."""
        return next((n for n in getattr(getattr(self, "assumptions", None), "active", None) or []
                     if n.get("label") == "The player's time, shared out*" and isinstance(n.get("shares"), dict)), None)

    def ledger_compare(self) -> dict | None:
        """(SEARCH73; models.LEDGER_PIN's note) Where the time ledger's order is contested (its note), the build settled
        (at most DISTANCE_SETTLES rounds) under the free ledger, the main first and the side skills first, each scored;
        the best kept (Build.snapshot / restore; build.ledger_pin) and the play guide's row says each reading. None when
        off or not contested; else {"pin", "changed", "readings"}."""
        from builder.search import models

        build = self.build
        note = self.ledger_note()
        if not LEDGER_PIN or note is None or not note.get("contested") or not hasattr(build, "snapshot"):
            (getattr(self, "play_notes", None) or {}).pop("ledgerOrder", None)  # (U309: a row of an earlier build's comparison)
            return None
        start_pin = getattr(build, "ledger_pin", None)
        start = build.snapshot()
        readings: dict = {}
        for pin in (start_pin, *(p for p in (None, models.LEDGER_PIN_MAIN, models.LEDGER_PIN_SIDE) if p != start_pin)):
            if pin != start_pin:
                build.restore(start)
                build.ledger_pin = pin
                for _ in range(DISTANCE_SETTLES):
                    if not self.settle():
                        break
                build.score = build.objective.score(build.stats)
            now = self.ledger_note() or {}
            readings[pin] = {"score": build.score, "dps": build.objective.dps(build.stats),
                             "main": models.number((now.get("shares") or {}).get("main")),
                             "snap": build.snapshot() if pin != start_pin else start}
        best = max(readings, key=lambda p: (readings[p]["score"], p == start_pin))
        build.restore(readings[best]["snap"])
        build.ledger_pin = best
        what = {None: "by what each pays (the ledger's own order)", models.LEDGER_PIN_MAIN: "the main skill first",
                models.LEDGER_PIN_SIDE: "every press first (side skills and Commands)"}
        self.play_notes["ledgerOrder"] = {
            "label": "The player's time: who gets the contested time*", "value": what[best],
            "basis": ("the presses ask more of the fight than is left, and the build reads differently with each order "
                      "(the ledger's two self-consistent states, SEARCH73): "
                      + "; ".join(f"{what[p]}: {r['dps']:,.0f} DPS (main skill {r['main']:.0%} of your time)"
                                  for p, r in readings.items())
                      + f"; the best kept: {what[best]}"),
            "play": "; ".join(f"{what[p]}: {r['dps']:,.0f} DPS" for p, r in readings.items()),
            "confidence": "MEDIUM (each order settled and scored on the finished build)"}
        return {"pin": best, "changed": best != start_pin,
                "readings": {str(p): {k: v for k, v in r.items() if k != "snap"} for p, r in readings.items()}}

    def lived_hits_rows(self) -> list[dict]:
        """(MISSING13, U272; the manager 26 Dec 14:00: "the uncapped number stays as a row") The build read once more with every
        attack of the boss counted for the gains when hit, settled as ledger_compare's readings are, then put back. No row where
        the build stands in all of them, or where that moves its DPS by under 0.5%."""
        build = self.build
        if getattr(build, "lived_uses", None) is None or not hasattr(build, "snapshot"):
            return []
        row = lived_hits.read(build, self.assumptions.cap_stats(build))
        if row is None:
            return []
        dps, score, start = build.objective.dps(build.stats), build.score, build.snapshot()
        try:
            setattr(build, lived_hits.OFF, True)
            for _ in range(DISTANCE_SETTLES):
                if not self.settle():
                    break
            every_hit = build.objective.dps(build.stats)
        finally:
            build.restore(start)
            setattr(build, lived_hits.OFF, False)
            build.score = score
        if every_hit <= dps * 1.005:
            return []
        said = lived_hits.note(row, dps, every_hit)
        self.play_notes["livedHits"] = said
        return [{"var": "fight:lived_hits", "label": "If you live through every hit of the boss*", "kind": play_guide.FIGHT, "counted": False,
                 "play": said["play"], "dps_with": every_hit, "dps_without": dps,
                 "change": (every_hit - dps) / dps if dps > 0 else 0.0, "confidence": "modelled"}]

    def settle_still(self) -> int:
        """Resolve until the conditions and assumptions stop moving (at most SETTLE_ROUNDS), as the search's own end
        (run's last resolve) would: a seed's start snapshot is taken here, not mid-settle. Before SEARCH29 setup_seed's
        last steps (the active skill, quests, flasks) moved the build after its last resolve, so the start's score was read
        with the assumptions still moving (MECHC40: 2b75c's start -9.3493 against -9.3557 for the same build settled, the
        boss's Freeze INC taking 3-4 rounds). Returns the rounds that changed something. (SETTLE1) A round ending on a
        state seen before (settle_print) means the rounds repeat instead of settling: settle_cycle keeps the cycle's
        lowest-scoring state, never the one the round cap happens to stop on."""
        rounds = 0
        printer = getattr(self, "settle_print", None) if SETTLE_CYCLES else None  # (a stand-in without it: as before)
        seen = {printer(): 0} if printer is not None else {}
        # (PERF190 row 1; a stand-in without settle_shape, which fakes resolve's rounds: as before)
        if (SETTLE_NOISE_STOP or SETTLE_CHOOSE_ONCE) and callable(getattr(self, "settle_shape", None)):
            return Search._settle_still_rounds(self, printer, seen)
        while rounds < self.SETTLE_ROUNDS and self.resolve():
            rounds += 1
            if printer is None:
                continue
            mark = printer()
            if mark in seen:  # (SETTLE1: a state seen before, so the rounds repeat instead of settling)
                self.settle_cycle(rounds - seen[mark])
                return rounds
            seen[mark] = rounds
        if printer is not None and rounds < self.SETTLE_ROUNDS:
            unfinished.done(self.build, "settle", SETTLE_CYCLE_PART)  # (at rest now: an earlier cycle's row goes)
        return rounds

    def _settle_still_rounds(self, printer, seen: dict) -> int:
        """(PERF190 row 1: SETTLE_NOISE_STOP / SETTLE_CHOOSE_ONCE) settle_still's rounds: Search.settle until it moves
        nothing, or (SETTLE_NOISE_STOP) moves only numbers within noise (settle_shape, EPSILON); then (SETTLE_CHOOSE_ONCE)
        the calculated skill chosen once, as resolve chooses it (settled_choice), and the rounds again if that choice
        moved the state. A state seen before (settle_print, after a round or a choice) is a cycle: settle_cycle as before.
        With SETTLE_CHOOSE_ONCE off, each changed round chooses at once (resolve's order). Returns the rounds that changed
        something; self.settle_still_log gets {"rounds", "choices", "end"} ("rest", "noise", "cap", "cycle")."""
        build, gems = self.build, self.gems
        rounds = choices = 0
        log = self.__dict__.setdefault("settle_still_log", [])

        def reading() -> tuple:
            return self.settle_shape(), build.score, build.objective.dps(build.stats)

        def mark(at: int) -> bool:  # (SETTLE1's cycle check; True: a cycle, settle_cycle has run)
            if printer is None:
                return False
            now = printer()
            if now in seen:
                self.settle_cycle(max(1, at - seen[now]))
                return True
            seen[now] = at
            return False

        def choose() -> None:
            gems.settled_choice = True
            try:
                gems.choose_active_skill()
            finally:
                gems.settled_choice = False

        end = "cap"
        while True:
            moved = False
            last = reading() if SETTLE_NOISE_STOP else None
            while rounds < self.SETTLE_ROUNDS:
                if not self.settle():
                    end = "rest"
                    break
                rounds += 1
                moved = True
                if not SETTLE_CHOOSE_ONCE and not gems.scouting:
                    choose()
                    choices += 1
                if mark(rounds):
                    log.append({"rounds": rounds, "choices": choices, "end": "cycle"})
                    return rounds
                if SETTLE_NOISE_STOP:
                    now = reading()
                    if (now[0] == last[0] and abs(now[1] - last[1]) < EPSILON
                            and abs(now[2] - last[2]) <= EPSILON * abs(last[2])):
                        end = "noise"
                        break
                    last = now
            else:
                end = "cap"
            if not SETTLE_CHOOSE_ONCE or not moved or gems.scouting:
                break
            before = printer() if printer is not None else reading()
            choose()
            choices += 1
            after = printer() if printer is not None else reading()
            if after == before or rounds >= self.SETTLE_ROUNDS:
                break  # (the choice moved nothing, or the cap: done)
            if mark(rounds):
                log.append({"rounds": rounds, "choices": choices, "end": "cycle"})
                return rounds
        log.append({"rounds": rounds, "choices": choices, "end": end})
        if printer is not None and end != "cap":
            unfinished.done(build, "settle", SETTLE_CYCLE_PART)  # (at rest now: an earlier cycle's row goes)
        return rounds

    def settle_shape(self) -> str:
        """(PERF190 row 1) settle_print's parts less their numbers' values: PoB's Configuration inputs, the main group's
        calculated skill and stat sets, the press choices, and each assumption mod with every number in it blanked
        (its shape: which mods, on which skills / lines / tags). Two rounds with the same shape differ only in values."""
        import json

        build = self.build
        group = build.main_group() or {}

        def blank(value):
            if isinstance(value, bool) or value is None or isinstance(value, str):
                return value
            if isinstance(value, (int, float)):
                return "#"
            if isinstance(value, dict):
                return {str(k): blank(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [blank(v) for v in value]
            return repr(type(value))

        parts = {"config": build.call("getConfig").get("input") or {},
                 "choice": [group.get("mainActiveSkill"),
                            [(k.get("part"), k.get("statSet")) for k in group.get("skills") or []]],
                 "press": press_choices(build),
                 "mods": sorted(json.dumps(blank(m), sort_keys=True, default=str) for m in (self.assumptions.mods or []))}
        return json.dumps(gems_module.canonical(parts), sort_keys=True, default=str)

    def settle_print(self) -> str:
        """(SETTLE1) A digest of the state settle_still's rounds move: PoB's Configuration inputs, the main group's
        calculated skill and each skill's part and stat set, the press choices, the assumption mods and the score."""
        import hashlib
        import json

        build = self.build
        group = build.main_group() or {}
        parts = {"config": build.call("getConfig").get("input") or {},
                 "choice": [group.get("mainActiveSkill"),
                            [(k.get("part"), k.get("statSet")) for k in group.get("skills") or []]],
                 "press": press_choices(build),
                 "mods": sorted(json.dumps(m, sort_keys=True, default=str) for m in (self.assumptions.mods or [])),
                 "score": round(float(build.score), 9) if math.isfinite(build.score) else repr(build.score)}
        text = json.dumps(gems_module.canonical(parts), sort_keys=True, default=str)
        return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).hexdigest()

    def settle_cycle(self, period: int) -> dict:
        """(SETTLE1) settle_still's rounds came back to a state seen `period` rounds before. The cycle is walked once
        more as resolve runs it, saving every state it passes through: each round's end and, inside the round, the state
        the settle reached before the calculated skill was chosen again (FIXUP8's POE2T31705: every round ENDED on the
        same state, the flip lay inside it: the settle set {Bleeding, 5 Frenzy, Hit Recently off}, the choice {0.1
        Frenzy, Hit Recently on}). The LOWEST-scoring state is kept (the cautious reading; never the one the round cap
        happens to land on); where the states' DPS differ by more than SETTLE_NOTE_SHARE a "Not finished" row names
        them. Returns {"period", "scores", "dps", "kept"} (also appended to self.settle_cycle_log; self.settle_cycles is SEARCH58's count of _note_cycle)."""
        build, gems = self.build, self.gems
        states: list[dict] = []

        def keep() -> None:
            states.append({"score": build.score, "dps": build.objective.dps(build.stats), "snap": build.snapshot(),
                           "conditions": gems.owner_state(self.conditions),
                           "assumptions": gems.owner_state(self.assumptions)})

        for _ in range(period):  # (resolve's steps, with the state between them saved)
            keep()
            if self.settle() and not gems.scouting:
                keep()
                gems.settled_choice = True
                try:
                    gems.choose_active_skill()
                finally:
                    gems.settled_choice = False
        low = min(range(len(states)), key=lambda i: (states[i]["score"], states[i]["dps"]))
        gems.put_incumbent(states[low])
        out = {"period": period, "scores": [st["score"] for st in states], "dps": [st["dps"] for st in states],
               "kept": low}
        self.__dict__.setdefault("settle_cycle_log", []).append(out)
        top, bottom = max(out["dps"]), min(out["dps"])
        if top > 0 and (top - bottom) / top > SETTLE_NOTE_SHARE:
            unfinished.note(build, "settle", SETTLE_CYCLE_PART, detail=(
                f"the build's settle repeats instead of coming to rest, through {len(states)} states (DPS "
                + " / ".join(f"{d:,.1f}" for d in out["dps"])
                + f"): the lowest-scoring one is kept ({out['dps'][low]:,.1f} DPS), the cautious reading; which the "
                "game gives is UNVERIFIED"))
        else:
            unfinished.done(build, "settle", SETTLE_CYCLE_PART)
        return out

    def held_dead(self) -> bool:
        """(U288: FULL_POOL_START's note) The cost cap holds the main skill at nothing in the state PoB holds."""
        name = (getattr(self.build, "main_cost_cut_of", None) or (None, None))[0]
        return name is not None and any(
            isinstance(m, dict) and m.get("tag") == MANA_CAP_TAG and m.get("skill") == name and number(m.get("value")) <= -100 + 1e-9
            for m in getattr(self.assumptions, "mods", None) or [])

    def pool_key(self) -> str:
        """(U288) What decides whether a dead reading holds: the lines, the skills and how they are played."""
        import hashlib
        import json

        build = self.build
        parts = [sorted(line["text"] for line in build.call("sourceLines")["lines"]),
                 [[g.get("main"), g.get("enabled"), g.get("mainActiveSkill"), [(n["name"], n.get("level"), n.get("quality"), n.get("enabled"))
                                                                            for n in g.get("gems") or []]]
                  for g in sorted(build.groups(), key=lambda g: str([n["name"] for n in g.get("gems") or []]))],
                 press_choices(build), getattr(self.conditions, "distance", None)]
        return hashlib.blake2b(json.dumps(parts, sort_keys=True, default=str).encode("utf-8", "replace"), digest_size=12).hexdigest()

    def from_full_pool(self) -> bool:
        """(U288: FULL_POOL_START's note) A main skill held at nothing is read once more from its full pace. True where it then pays."""
        build, assume, began = self.build, self.assumptions, clock.now()
        spent, tried = getattr(self, "full_pool_seconds", 0.0), self.__dict__.setdefault("full_pool_tried", {})
        if len(tried) >= FULL_POOL_FREE and spent > FULL_POOL_SHARE * max(began - getattr(build, "started", began), 0.0):
            return False
        key = Search.pool_key(self)
        if key in tried:
            return False
        tried[key] = moved = False
        try:
            for _ in range(FULL_POOL_ROUNDS):
                assume.mods = [m for m in assume.mods or [] if not (isinstance(m, dict) and m.get("tag") == MANA_CAP_TAG)]
                publish_cost_cut(build, assume.mods)
                build._committed(build.call("setAssumptions", mods=assume.mods, fields=build.objective.fields))
                more = self.conditions.resolve()
                moved = moved or more
                assume.apply()
                if not Search.held_dead(self):
                    tried[key] = True
                    return True
                if not more:
                    break  # (its hits bring nothing that the last reading missed)
            if moved:  # (it doesn't pay from there either: back to the reading at nothing)
                self.conditions.resolve()
                assume.apply()
            return False
        finally:
            self.full_pool_seconds = spent + clock.now() - began

    def settle(self) -> bool:
        """Conditions and assumptions follow the build, and the part-time effects' weights follow them (follow_uptimes)."""
        began = clock.now()
        noise = (SETTLE_NOISE_CHANGED and callable(getattr(self, "settle_shape", None))
                 and callable(getattr(self.build, "main_group", None)))  # (a stand-in build without it: as before)
        before = self._noise_reading() if noise else None
        pressed = self.press_sync()  # (before the models read the choices: a skill that left the build loses its own)
        changed = self.conditions.resolve()
        changed = self.assumptions.apply() or changed
        if FULL_POOL_START and callable(getattr(self, "from_full_pool", None)) and self.held_dead():
            changed = self.from_full_pool() or changed
        self.follow_uptimes()
        if WEIGHED_SETTLE:
            # (SEARCH56; RAMP8's measured line) the fight length the ramp models read (fight_ramp.real_fight: the last
            # WEIGHED headline) follows every settle, not only weigh_uptimes: after a settle round past the last weighing
            # it read a stale one (2b75b: fight 57.87 s against its headline's 78.0 s)
            self.build.weighed_dps = self.build.objective.dps(self.build.stats)
        if pressed:
            self.build.score = self.build.objective.score(self.build.stats)
        if noise and changed and not pressed and self._within_noise(before):
            # (PERF190 row 2: SETTLE_NOISE_CHANGED) only numbers moved, within noise: no caller re-settles or re-chooses
            changed = False
            self.settle_noise = getattr(self, "settle_noise", 0) + 1
        note_settle(self.build, clock.now() - began, changed)  # (SEARCHB49: what a real trial costs, state.TRIAL_PRICED)
        return changed

    def _noise_reading(self) -> tuple:
        """(PERF190 row 2) settle_shape, the score and the DPS: what _within_noise compares."""
        build = self.build
        return self.settle_shape(), build.score, build.objective.dps(build.stats)

    def _within_noise(self, before: tuple) -> bool:
        """(PERF190) The state moved only in numbers since `before` (_noise_reading): the same settle_shape, the score by
        under EPSILON and the DPS by under EPSILON of itself (state.EPSILON: the smallest gain the search commits)."""
        now = self._noise_reading()
        return (now[0] == before[0] and abs(now[1] - before[1]) < EPSILON
                and abs(now[2] - before[2]) <= EPSILON * abs(before[2]))

    # Press rates (MECH55 / MECH56; THE USER, 12 Nov: "Search picks the rate") -----------------------------------------
    # A side skill with no cooldown and no duration (and Marks, "you use" events, side consumers, Rage spenders that read
    # the same choice) is pressed 0 times until the search chooses how often the player presses it: the search plays the
    # build to feed it, as CLAUDE.md's flat-rate rule asks, and pays for the time each press takes from the main skill.

    def press_candidates(self) -> dict[str, dict]:
        """{skill name: its bridge useRates row} for each button beside the main skill (Gems.buttons: within the cap
        already) whose use no cooldown or duration sets (models.press_use_rate reads 0 for it without a choice)."""
        build = self.build
        result = build.call("groups")
        main = result["mainSocketGroup"]
        buttons = set(self.gems.buttons())
        where = {g["index"]: [n["name"] for n in g.get("gems") or []
                              if n.get("enabled", True) and not n.get("support") and n["name"] in buttons]
                 for g in result["groups"] if g["index"] != main and g.get("enabled") is not False}
        where = {i: names for i, names in where.items() if names}
        if not where:
            return {}
        main_names = {n["name"] for g in result["groups"] if g["index"] == main for n in g.get("gems") or []
                      if n.get("enabled", True) and not n.get("support")}
        out: dict[str, dict] = {}
        # (MECHR59) a Banner group with its Persistent reservation half selected: its placing's row (persist_press)
        place = {g["index"]: at for g in result["groups"] if g["index"] in where
                 and (at := persist_press.placing_active(g)) is not None}
        actives = ({"actives": [place.get(g["index"]) or g.get("mainActiveSkill") or 1
                                for g in sorted((g for g in result["groups"] if g["index"] in where),
                                                key=lambda g: g["index"])]} if place else {})
        for row in build.call("useRates", indices=sorted(where), **actives)["rates"]:
            if (number(row.get("cooldown")) > 0 or number(row.get("speed")) <= 0 or row.get("index") not in where
                    or (number(row.get("duration")) > 0 and (not DURATION_PRESS or totem_row(row)))):
                continue  # (SEARCH45: a duration skill with no cooldown is offered too, from its floor: press_round)
            name = next((n for n in where[row["index"]] if row_named(row, n)), None)
            if name is not None and name in main_names:
                # (MECHR47: models.PRESS_GROUP_MARK's note) a side copy of the main's name, under its group's own key
                name = press_group_key(name, row["index"])
            if name is not None and name not in out:
                out[name] = dict(row)
        return out

    def press_sync(self) -> bool:
        """Keep the chosen press rates to skills still pressed in the build, and set the main skill's time they take that
        press_scales doesn't charge (Objective.press_busy: a chosen skill that isn't a pressed Full DPS group, e.g. one
        pressed for a side effect; with the player-time ledger off, every choice outside Full DPS: MECHR11). Each press takes 1 / its speed, as press_model
        counts it (Cadence's pace and the build's feed caps aren't applied here: the time is overcounted a little for a
        skill they hold). True if either changed."""
        from builder.search import models as models_module  # noqa: PLC0415 (MECHR11: ledger_charges_presses)

        objective = self.build.objective
        choices = press_choices(self.build)
        if not choices and not getattr(objective, "press_busy", 0.0):
            return False
        groups = self.build.groups() if choices else []
        # (TIME4, POE2T10491 on f251392205: a skill in TWO groups, a written Coiling Bolts group in Full DPS and Liminal
        # Coil's own group out of it, kept only the LAST group here, so press_sync charged its presses as busy while
        # press_model charged the same presses in Full DPS: its time counted twice, an UNDERCOUNT) every group per name
        present: dict[str, list[dict]] = {}
        for g in groups:
            if not g["main"] and g.get("enabled") is not False:
                for n in g.get("gems") or []:
                    if n.get("enabled", True) and not n.get("support") and g not in present.setdefault(n["name"], []):
                        present[n["name"]].append(g)
        for key in [k for k in choices if press_group_split(k)]:  # (MECHR47: a side copy of the main, its own group)
            base, index = press_group_split(key)
            present[key] = [g for g in present.get(base, ()) if g["index"] == index]
        kept = {name: rate for name, rate in choices.items() if present.get(name) and name in self.press_rows}
        # (MECHR7, the manager 16 Dec 16:11; POE2T30143, a ZeroDivisionError: Gladiator's Prowess pressed as a side
        # skill has use speed 0 in PoB) a chosen skill PoB gives no use speed gets no presses, and a note
        # (Objective.press_no_speed, Assumptions.models), never a crash
        no_speed = sorted(n for n in kept if n != BYPASS_CUT and number(self.press_rows[n]["row"].get("speed")) <= 0)
        for name in no_speed:
            kept.pop(name)
        objective.press_no_speed = no_speed
        if choices.get(BYPASS_CUT):  # (TIME1 Stage 2: the bypass cut is a choice with no button of its own)
            kept[BYPASS_CUT] = choices[BYPASS_CUT]
        if choices.get(CONSUME_FIRST):  # (GEMR25: the charge spenders' press order, no button of its own either)
            kept[CONSUME_FIRST] = choices[CONSUME_FIRST]
        if choices.get(models_module.PARRY_PLAY):  # (MECHR26: the "parry anyway" play, no button of its own either)
            kept[models_module.PARRY_PLAY] = choices[models_module.PARRY_PLAY]
        totem_main = getattr(self, "totem_main_name", None)  # (MECHR45: the totem main's re-placing, TOTEM_MAIN_ROUND)
        if totem_main and choices.get(totem_main):
            kept[totem_main] = choices[totem_main]
        busy = 0.0
        for name, rate in kept.items():
            if name in (BYPASS_CUT, CONSUME_FIRST, models_module.PARRY_PLAY) or name == totem_main:
                continue  # (the totem main's placing time: the ledger's, Assumptions.main_totem_placing)
            row = self.press_rows[name]["row"]
            # (MECHR11; real PoB POE2T30194, an UNDERCOUNT outside Full DPS: Contagion main, Fireball pressed 0.1/s in a
            # Full DPS group, the main's share 0.6284 = 1 - 2 x 0.1858) the player-time ledger (TIME1) charges a pressed
            # Full DPS group's time in Assumptions.rate_presses whether or not the objective is on Full DPS, so outside
            # it this busy charged the same presses a second time. Only with the ledger off (POE2_PLAYER_TIME=0) does
            # the main skill's score outside Full DPS still need it here.
            if (models_module.ledger_charges_presses(objective.full)  # (MECHR11: models.PRESS_ONCE)
                    and any(pressed_group(g, self.build.ctx.gems, getattr(self.build.ctx, "all_gems", None))
                            for g in present[name])):  # (SEARCH25: A36-14)
                continue  # (press_model charges it: Assumptions.rate_presses)
            uses, _, _ = press_use_rate(row, rate)
            mine = press_charge.own(self.build, name)
            if mine is not None:  # (MECHR59: the presses its own model already charges; only the chosen ones beyond them)
                uses = max(uses - mine.uses, 0.0)
            place = number(row.get("totemPlacementTime")) if TOTEM_PRESS and totem_row(row) else 0.0
            busy += uses * place if place > 0 else uses / number(row.get("speed"))  # (SEARCHB33: TOTEM_PRESS's note)
        busy = round(busy, 9)
        changed = kept != choices or busy != getattr(objective, "press_busy", 0.0)
        setattr(objective, PRESS_CHOICES, kept)
        objective.press_busy = busy
        return self.upkeep_sync() or changed

    def upkeep_candidates(self) -> dict[str, dict]:
        """{skill: its useRates row} for each side button whose own data sets how often it is used (a cooldown, or a
        duration it is kept up for) and whose cast time no other model charges (UPKEEP_PRESS's note)."""
        build = self.build
        result = build.call("groups")
        main = result["mainSocketGroup"]
        buttons, choices = set(self.gems.buttons()), press_choices(build)
        # (a press a model counts and charges itself: models.ITEM_PRESSES, e.g. the Commands djinn_commands_model presses)
        own = set(getattr(build, gems_module.ITEM_PRESSES, None) or {})
        own |= press_charge.names(build)  # (MECHR59: a skill's own model charges its presses, 0 of them among its answers)
        known = getattr(build.ctx, "any_gems", None) or {}
        granted = getattr(build.ctx, "all_gems", None)
        where: dict[int, list[str]] = {}
        asked: list[dict] = []  # (MECHR59: pressed Full DPS groups holding a hit-gated press)
        main_names: set[str] = set()
        for group in result["groups"]:
            names = [n["name"] for n in group.get("gems") or [] if n.get("enabled", True) and not n.get("support")]
            if group["index"] == main:
                main_names |= set(names)
                continue
            if group.get("enabled") is False:
                continue
            if group.get("fullDPS") and pressed_group(group, build.ctx.gems, granted):
                if not (UPKEEP_HIT_GATED and any(k.get("id") in HIT_GATED_PRESSES for k in group.get("skills") or [])):
                    continue  # (a pressed Full DPS group: press_model charges it)
                asked.append(group)  # (MECHR59: only where press_model has a rate for it, below)
            keep = [n for n in names if n in buttons and n not in choices and n not in own and n not in upkeep_charged_elsewhere()
                    and not set((known.get(n) or {}).get("skillTypes") or ()) & UPKEEP_TYPES_CHARGED]
            if keep:
                where[group["index"]] = keep
        # (MECHR59; TRAIN189A 21 Dec, an OVERCOUNT: MAINRULE2 puts every REQUIRED skill's group in Full DPS, so a required
        # Convalescence was skipped here as press_model's, whose rated active is its Persistent half, speed 0: charged by
        # neither) a pressed Full DPS group is press_model's only when the active press_model rates has a use speed (its
        # own test: speed <= 0 is skipped there); with none, its hit-gated press is charged here, once
        asked = [g for g in asked if g["index"] in where]
        if asked:
            rated = getattr(build, "press_actives", None) or {}
            for row in build.call("useRates", indices=[g["index"] for g in asked],
                                  actives=[rated.get(g["index"]) or g.get("mainActiveSkill") or 1 for g in asked])["rates"]:
                if number(row.get("speed")) > 0:
                    where.pop(row.get("index"), None)
        if not where:
            return {}
        out: dict[str, dict] = {}

        def take(rows: list[dict]) -> None:
            for row in form_rows(build, rows):  # (MECHR59: Demon Form's stint, models.FORM_STINT)
                if row.get("index") not in where or number(row.get("speed")) <= 0:
                    continue
                if totem_row(row):
                    if number(row.get("totemDuration")) <= 0:
                        continue  # (a totem with no duration read: no data sets how often it is placed)
                elif number(row.get("cooldown")) <= 0 and number(row.get("duration")) <= 0:
                    continue  # (no data sets its use: the press round's choice, press_candidates)
                name = next((n for n in where[row["index"]] if row_named(row, n)), None)
                if name is not None and name not in main_names and name not in out:
                    out[name] = dict(row)
        # (MECHR64: a thrown Trap's selected skill is its trap; the press, its time and its cost are its throw's)
        thrown = press_places(build, [g for g in result["groups"] if g["index"] in where])
        own_place = {g["index"]: g.get("mainActiveSkill") or 1 for g in result["groups"]}
        take(build.call("useRates", indices=sorted(where), **(
            {"actives": [thrown.get(i) or own_place.get(i) or 1 for i in sorted(where)]} if thrown else {}))["rates"])
        # (MECHR55 row 2, HIT_GATED_PRESSES' note) a kept name with no row yet: the group's other active of that name
        # that is a hit-gated press (Convalescence's pressable half beside its selected Persistent one). Only those: the
        # other Persistent gems' second halves (Iron Ward's nova ...) are read by their own models
        again = [(g["index"], position) for g in result["groups"] if g["index"] in where
                 for position, skill in enumerate(g.get("skills") or [], 1)
                 if position != (g.get("mainActiveSkill") or 1) and skill.get("id") in HIT_GATED_PRESSES
                 and skill.get("name") in where[g["index"]] and skill.get("name") not in out]
        if UPKEEP_HIT_GATED and again:
            take(build.call("useRates", indices=[i for i, _ in again], actives=[p for _, p in again])["rates"])
        # (SEARCH45, AUDIT42 A42-31: an OVERCOUNT) a skill held in more than one group (b15's Sigil of Power: its gem in
        # one group, Apocalypse Post's granted copy in another) is one skill the player casts: every enabled side group
        # holding it is switched off and on together (upkeep_groups), its casts charged once
        for name, row in out.items():
            row["groups"] = sorted({row["index"], *(
                g["index"] for g in result["groups"] if g["index"] != main and g.get("enabled") is not False
                and name in [n["name"] for n in g.get("gems") or [] if n.get("enabled", True) and not n.get("support")])})
        return out

    def upkeep_groups(self, row: dict, enabled: bool) -> None:
        """(SEARCH45, A42-31) switch every group holding a kept-up skill (upkeep_candidates' "groups") off or on."""
        for index in row.get("groups") or [row["index"]]:
            self.build.set_group(index=index, enabled=enabled)

    def upkeep_sync(self) -> bool:
        """Charge the kept-up side skills upkeep_round found used (objective.upkeep_busy / upkeep_rates), dropping any no
        longer in a side group. True if the charge changed."""
        objective = self.build.objective
        self.upkeep_rows = getattr(self, "upkeep_rows", None) or {}  # (a bare Search, e.g. a test's stand-in)
        # (TIME5) the main group's totems placed (Assumptions.main_totem_placing, a round behind; ledger on only): the
        # player's time, beside the kept-up side skills', never a row to switch off (the main's damage is the totems')
        place = number((getattr(self.build, "main_totem_place", None) or (0.0, ""))[0])
        if not self.upkeep_rows and not getattr(objective, "upkeep_busy", 0.0) and place <= 0:
            return False
        present = {n["name"] for g in self.build.groups() if not g["main"] and g.get("enabled") is not False
                   for n in g.get("gems") or [] if n.get("enabled", True) and not n.get("support")}
        # (SEARCH45: a skill with a chosen press rate, e.g. a duration skill pressed above its floor, is charged by
        # press_sync / press_model, never twice)
        choices = press_choices(self.build)
        self.upkeep_rows = {k: v for k, v in self.upkeep_rows.items() if k in present and k not in choices}
        rates = {k: round(v["uses"], 9) for k, v in self.upkeep_rows.items()}
        busy = round(min(sum(v["uses"] * v["seconds"] for v in self.upkeep_rows.values()) + place, UPKEEP_MOST), 9)
        changed = busy != getattr(objective, "upkeep_busy", 0.0) or rates != (getattr(objective, "upkeep_rates", None) or {})
        objective.upkeep_busy, objective.upkeep_rates = busy, rates
        return changed

    def upkeep_round(self) -> bool:
        """(UPKEEP_PRESS) Which kept-up side skills the build's score uses (each group switched off once and the score
        compared, as fit_buttons probes item skills), and their casts' time charged. True if the charge changed."""
        objective = self.build.objective
        before = (getattr(objective, "upkeep_busy", 0.0), dict(getattr(objective, "upkeep_rates", None) or {}))
        self.upkeep_rows, objective.upkeep_busy, objective.upkeep_rates = {}, 0.0, {}
        if not UPKEEP_PRESS:
            return before[0] != 0.0
        found = self.upkeep_candidates()
        build = self.build
        if found:
            base, _ = self._rest_rescore("upkeep base")
            for name, row in sorted(found.items()):
                self.upkeep_groups(row, False)
                score, dps = self._rest_rescore(f"{name} off (used?)")
                self.upkeep_groups(row, True)
                if UPKEEP_HIT_GATED and row.get("skillId") in HIT_GATED_PRESSES:
                    # (MECHR55 row 2) a defensive press: its rate is the boss's hits', whatever the score says
                    hits, hits_how = self.assumptions.boss_hit_rate()
                    shield = number((build.stats or {}).get("EnergyShield"))
                    uses, how, seconds = hit_gated_use(row, hits, hits_how, shield)
                    if uses > 0 and seconds > 0:
                        self.upkeep_rows[name] = {"row": row, "uses": uses, "seconds": seconds, "how": how,
                                                  "without": dps, "hit_gated": True}
                    continue
                if score < base - EPSILON:
                    uses, how, seconds = upkeep_use(row)
                    if uses > 0 and seconds > 0:
                        self.upkeep_rows[name] = {"row": row, "uses": uses, "seconds": seconds, "how": how, "without": dps}
            self.upkeep_sync()
            self.upkeep_drop_losers()
            if UPKEEP_WALK:
                self.upkeep_walk()
            # (the guide's "without it": the skill off with the OTHER kept-up skills' casts still charged)
            if len(self.upkeep_rows) > 1:
                for name, info in list(self.upkeep_rows.items()):
                    self.upkeep_rows.pop(name)
                    self.upkeep_sync()
                    self.upkeep_groups(info["row"], False)
                    info["without"] = self._rest_rescore(f"{name} off (guide)")[1]
                    self.upkeep_groups(info["row"], True)
                    self.upkeep_rows[name] = info
            self.upkeep_sync()
        else:
            self.upkeep_sync()  # (TIME5: the main's totem placing, with no kept-up side skill to charge)
        self._rescore()
        for info in self.upkeep_rows.values():
            info["with"] = build.objective.dps(build.stats)
        return (objective.upkeep_busy, objective.upkeep_rates) != before

    def upkeep_drop_losers(self) -> list[str]:
        """(SEARCH44, the manager 27 Nov 13:43, COV62's POE2T6977-6980: an UNDERCOUNT) A kept-up skill is kept only when
        the build's score WITH its casts charged beats the score without the skill at all. upkeep_round's first test
        (its group off vs on, the casts not yet charged) only says the skill's effect is worth something; charged at its
        cooldown / duration rate it may cost more of the fight than it gives (2b75c: Disengage on its cooldown took 83%
        of the fight, 83,070 DPS vs 452,342 without it; b07: Spark kept up x0.803 of Spark off). Its use rate is the one
        its effect needs (upkeep_use: on its cooldown, once per its duration, a totem once per its totem duration): a
        lower rate would leave its effect counted at full uptime, an overcount, so the choice is that rate or 0. Each
        kept skill in turn: its group off (its casts uncharged) vs on (charged with the others); off wins unless charged
        beats it by over EPSILON, and then the group stays off (the player doesn't cast it: its effects and its button
        go), named in upkeep_dropped and the play guide. A skill the request requires is never switched off (it stays
        charged). Repeated until a pass drops nothing (one drop can make another skill worth its casts). Returns the
        skills dropped."""
        build = self.build
        request = getattr(getattr(build, "ctx", None), "request", None)
        required = set(getattr(getattr(request, "require", None), "skills", None) or ())
        self.upkeep_dropped = getattr(self, "upkeep_dropped", None) or {}
        dropped: list[str] = []
        changed = True
        while changed and self.upkeep_rows:
            changed = False
            for name in sorted(self.upkeep_rows):
                if name in required or self.upkeep_rows[name].get("hit_gated"):  # (MECHR55: not a score's choice)
                    continue
                info = self.upkeep_rows[name]
                charged, charged_dps = self._rest_rescore(f"{name} charged")
                self.upkeep_rows.pop(name)
                self.upkeep_sync()
                self.upkeep_groups(info["row"], False)
                off, off_dps = self._rest_rescore(f"{name} off")
                # (SEARCH46; GEM53's POE2T9841 / my POE2T0508 on b19, an UNDERCOUNT: a kept-up skill that DEALS damage,
                # Bone Cage / Entangle, read 0 out of Full DPS, was switched off at equal readings, and
                # include_in_full_dps skips disabled groups) its group tried in Full DPS too, where press_model counts
                # its hits at its real use and charges its time: kept there when that beats both other readings
                full = self._upkeep_full_dps(info) if getattr(build.objective, "full", False) else None
                if full is not None and full[0] > max(charged, off) + EPSILON:
                    self.upkeep_full = getattr(self, "upkeep_full", None) or {}
                    self.upkeep_full[name] = {"how": "in Full DPS at its real use (press_model)", "with": full[1],
                                              "without": off_dps, "charged_only": charged_dps}
                    changed = True
                    break  # (the others are tested again with it in Full DPS)
                if full is not None:  # (SEARCH48: it lost; e5263f9a left its group on and in Full DPS here)
                    self._upkeep_full_off(info["row"]["index"])
                if charged > off + EPSILON:
                    self.upkeep_groups(info["row"], True)
                    self.upkeep_rows[name] = info
                    self.upkeep_sync()
                    continue
                self.upkeep_dropped[name] = {"how": info["how"], "uses": info["uses"], "seconds": info["seconds"],
                                             "with": charged_dps, "without": off_dps}
                dropped.append(name)
                changed = True
                break  # (the others are tested again against the build without it)
        self._rescore()
        return dropped

    def upkeep_walk(self) -> list[str]:
        """(UPKEEP_WALK) Each kept-up skill whose value is all read from its rate: UPKEEP_WALK_FRACTIONS of its needed rate
        scored for real, the best kept (ties to the needed rate); its row's "walk" gives each fraction's score and DPS.
        Returns the skills cast below their needed rate."""
        build = self.build
        lowered: list[str] = []
        for name in sorted(self.upkeep_rows):
            info = self.upkeep_rows[name]
            if info.get("hit_gated"):  # (MECHR55 row 2: its rate is the boss's hits', not a score's choice)
                continue
            need = info.get("need", info["uses"])
            info["need"], info["need_how"] = need, info.get("need_how", info["how"])

            def at(fraction: float) -> tuple[float, float]:
                info["uses"] = need * fraction
                self.upkeep_sync()
                return self._rescore(), build.objective.dps(build.stats)

            full = at(1.0)
            near_zero = at(UPKEEP_WALK_PROBE)
            self.upkeep_groups(info["row"], False)
            off = self._rescore()
            self.upkeep_groups(info["row"], True)
            if near_zero[0] > off + EPSILON:
                info["uses"], info["walk"] = need, {"refused": "an effect is counted whatever the rate (an overcount)"}
                self.upkeep_sync()
                continue
            trials = {1.0: full, **{f: at(f) for f in UPKEEP_WALK_FRACTIONS}}
            best = 1.0
            for fraction in sorted(UPKEEP_WALK_FRACTIONS):
                if trials[fraction][0] > trials[best][0] + EPSILON:
                    best = fraction
            info["walk"] = {f"{f:g}": {"score": round(v[0], 6), "dps": round(v[1], 1)} for f, v in sorted(trials.items())}
            info["uses"] = need * best
            if best < 1.0:
                info["how"] = (f"at {best:.0%} of the rate that keeps it up ({info['need_how']}; the search's choice: "
                               f"less uptime for more of the fight on the main skill)")
                lowered.append(name)
            self.upkeep_sync()
        self._rescore()
        return lowered

    def _upkeep_full_dps(self, info: dict) -> tuple[float, float] | None:
        """(upkeep_drop_losers) A kept-up skill's group switched on and into Full DPS (press_model rates its use and charges
        its time; it leaves the upkeep charge): (score, DPS) at rest, the group left there; or None (put back off) when
        PoB's Full DPS doesn't rise with it (it deals nothing there)."""
        # (SEARCH48; the manager 29 Nov 14:40: e5263f9a broke TRAIN 160's test_searchd1_engine, POE2T9472: its extra tries
        # made a step run long enough for the pool's watchdog to replace the workers) Bounded: (1) each skill is tried
        # once per group contents (upkeep_full_tried; the drop check repeats its pass after every change, and each
        # upkeep round repeats the check); (2) PoB's Full DPS is read straight from the one recalculation that puts the
        # group in, and a group that adds nothing there goes back at once, without re-rating presses or settling to
        # rest (most kept-up skills are buffs that deal nothing).
        build, index = self.build, info["row"]["index"]
        group = next((g for g in build.groups() if g.get("index") == index), None) or {}
        key = (info["row"].get("name"), index, tuple(sorted(n.get("name", "") for n in group.get("gems") or []
                                                            if n.get("enabled", True))))
        tried = self.__dict__.setdefault("upkeep_full_tried", {})
        if key in tried:
            return None
        before = number(build.stats.get("FullDPS"))
        build.set_group(index=index, enabled=True, fullDPS=True)
        if number(build.stats.get("FullDPS")) <= before * (1 + 1e-9):
            tried[key] = "deals nothing in Full DPS"
            build.set_group(index=index, enabled=False, fullDPS=False)
            self._rescore()
            return None
        tried[key] = "tried in Full DPS"
        self.assumptions.rate_presses()
        self.press_sync()
        reading = self._rest_rescore(f"{info['row'].get('name')} in Full DPS")
        if number(build.stats.get("FullDPS")) > before * (1 + 1e-9):
            return reading
        self._upkeep_full_off(index)
        return None

    def _upkeep_full_off(self, index: int) -> None:
        """(SEARCH48) A group _upkeep_full_dps put on and into Full DPS, back off and out of it, presses re-rated."""
        self.build.set_group(index=index, enabled=False, fullDPS=False)
        self.assumptions.rate_presses()
        self.press_sync()
        self._rescore()

    def upkeep_guide_rows(self) -> list[dict]:
        """The play guide's "without it / with it" row for each kept-up side skill charged (CLAUDE.md's flat-rate rule)."""
        rows = []
        for name, info in sorted(self.upkeep_rows.items()):
            if "with" not in info:
                continue
            without, with_it = number(info.get("without")), number(info.get("with"))
            share = info["uses"] * info["seconds"]
            rows.append({
                "var": f"upkeep:{name}", "label": f"{name}: cast {info['how']}*", "kind": play_guide.PLAYER,
                "counted": True,
                "play": (f"cast {name} {info['how']} ({info['uses']:.3g} a second, {info['seconds']:.2f} s each: "
                         f"{share:.1%} of the fight not spent on the main skill): {with_it:,.0f} DPS with it, "
                         f"{without:,.0f} without it"),
                "dps_with": with_it, "dps_without": without,
                "change": (with_it - without) / without if without > 0 else 0.0, "confidence": "modelled"})
        for name, info in sorted((getattr(self, "upkeep_dropped", None) or {}).items()):  # (SEARCH44: switched off)
            if name in self.upkeep_rows:
                continue
            without, with_it = number(info.get("without")), number(info.get("with"))
            share = info["uses"] * info["seconds"]
            rows.append({
                "var": f"upkeep:{name}", "label": f"{name}: not cast*", "kind": play_guide.PLAYER, "counted": True,
                "play": (f"don't cast {name}: kept up {info['how']} its casts would take {share:.1%} of the fight from the "
                         f"main skill, for less than they give: {without:,.0f} DPS without it, {with_it:,.0f} with it "
                         f"(its group is switched off)"),
                "dps_with": without, "dps_without": with_it,
                "change": (without - with_it) / with_it if with_it > 0 else 0.0, "confidence": "modelled"})
        return rows

    def _press(self, name: str, rate: float) -> tuple[float, float]:
        """Set one skill's chosen press rate, settle, and return (score, DPS)."""
        build = self.build
        choices = press_choices(build)
        if rate > 0:
            choices[name] = rate
        else:
            choices.pop(name, None)
        setattr(build.objective, PRESS_CHOICES, choices)
        self._rescore()  # (one settle; with PRESS_REST, to rest through the cycle guard: SEARCH61)
        self.last_press_over = self.time_over()  # (TIME4, PRESS_FIT)
        return build.score, build.objective.dps(build.stats)

    def time_over(self) -> float:
        """(TIME4; AUDIT53 A53-15's AFTER table: 7315908bda 1.314, 68b6d904a1 1.196) How far the player's time paid FIRST
        passes the fight: the main skill's own time lines (models.time_cuts on the installed mods, added as the ledger
        adds them) + the objective's busy UNCAPPED (Objective.busy() holds it to 1: past it more chosen presses cost
        nothing, and on a main that needs no casts they never cost anything). 0 or below: it fits."""
        from builder.search.models import time_cuts
        objective = self.build.objective
        raw = sum(number(getattr(objective, k, 0.0)) for k in ("press_busy", "glory_busy", "upkeep_busy"))
        # the lines as the ledger read them (its note: the main ROW's name, e.g. "Spectre: Powered Zealot" for a Summon
        # Spectre build, 5f8320acfa), else the installed lines on the skeleton's main skill
        note = next((n for n in getattr(getattr(self, "assumptions", None), "active", None) or []
                     if n.get("label") == "The player's time, shared out*" and isinstance(n.get("shares"), dict)), None)
        if note is not None:
            lines = number(note["shares"].get("lines"))
        else:
            try:
                lines = sum(share for _, share in time_cuts(self.assumptions.mods, self.skeleton.main_skill))
            except AttributeError:
                lines = 0.0
        return lines + max(raw, 0.0) - 1.0

    def press_fit_trim(self) -> list[tuple[str, float, float]]:
        """(TIME4, PRESS_FIT; A53-15's 5f8320acfa: Mace Strike chosen at 2/s fit on its own, then upkeep_round charged
        Earthquake's casts AFTER the rates, 124% of the fight paid first) While the time paid first passes the fight,
        the chosen press whose step down to the next lower PRESS_RATES rate loses the least score takes that step (each
        step scored for real); the lowest a press goes is 0. Returns [(skill, from, to)]."""
        build = self.build
        steps: list[tuple[str, float, float]] = []
        while PRESS_FIT and self.time_over() > 1e-6:
            choices = press_choices(build)
            lowest = min((r for r in PRESS_RATES if r > 0), default=0.0)
            names = [n for n, r in choices.items() if n not in (BYPASS_CUT, CONSUME_FIRST, PARRY_PLAY_KEY) and number(r) > 0
                     and not (n in ledger_first(build) and number(r) <= lowest + 1e-9)]  # (REQUIRED_PRESS: never to 0)
            if not names:
                break
            over, best = self.time_over(), None
            for name in sorted(names):
                now = number(choices[name])
                lower = max((r for r in PRESS_RATES if r < now - 1e-9), default=0.0)
                score, _ = self._press(name, lower)
                # (only a step that frees time paid first: a press rated in Full DPS is the ledger's, not this sum's)
                if self.time_over() < over - 1e-9 and (best is None or score > best[0] + EPSILON):
                    best = (score, name, now, lower)
                self._press(name, now)
            if best is None:
                break  # (nothing chosen frees that time: the rest is lines / kept-up casts, named by the ledger's row)
            _, name, now, lower = best
            self._press(name, lower)
            steps.append((name, now, lower))
            self.press_rows.setdefault(name, {}).setdefault("held_to_fight", now)  # (the rate it was chosen at)
        return steps

    def press_round(self, deadline: float, only: set[str] | None = None, sure: bool = False) -> bool:
        """Choose how often the player presses each side skill with no cooldown or duration (PRESS_RATES), one skill at a
        time: each rate scored for real (settle: the models, conditions and Full DPS read the choice; the main skill
        loses the presses' time), the best kept, ties to the lower rate. The DPS with and without it go to the play guide
        (press_guide_rows). True if the score rose. `sure` (PERF192, finalize's first round): the deadline ends the round only
        once a skill has its rate, or each was tried."""
        self.fit_buttons()
        if not PRESS_ROUND:
            return False
        build = self.build
        before = build.score
        found = self.press_candidates()
        self.press_rows = {name: {**{k: v for k, v in self.press_rows.get(name, {}).items() if k != "contested"}, "row": row}
                           for name, row in found.items()}
        if self.press_sync():
            self.settle()
            build.score = build.objective.score(build.stats)
        # (TIME1 Stage 2) the bypass spam's share first, against the presses as they stand, so a press isn't priced
        # while the spam holds nearly the whole fight (1aa2456756, probe POE2T10402: Lunar Assault dropped at the
        # Warcries' 99%, then the spam was cut, leaving the main skill alone); and again after the rates (below)
        # (SEARCH70) the round's start, press_sync's correction included; not when its presses already pass the fight
        # (an overcount press_fit_trim corrects: its loss is the correction, never undone)
        round_snap = (build.snapshot() if press_restore_enabled() and getattr(build, "snapshot_state", None) is not None
                 and not (PRESS_FIT and self.time_over() > 1e-6) else None)
        started = build.score
        self.bypass_round(deadline)
        self.press_passes_run = 0
        for _ in range(PRESS_PASSES):
            # (SEARCH60) a pass in name order; another while any rate changed (PRESS_PASSES), so a skill chosen while a later
            # one still sat at its old rate is chosen again on the new state
            self.press_passes_run += 1
            changed = False
            for name in sorted(found):
                if clock.now() > deadline and not (sure and self.press_passes_run == 1
                                                   and not any(press_choices(build).get(n) for n in found)):
                    break
                if only is not None and name not in only:  # (SEARCH56: the side presses step rates its trial only)
                    continue
                start = press_choices(build).get(name, 0.0)
                self._press_one(name, found[name], start)
                changed = changed or press_choices(build).get(name, 0.0) != start
            if not changed or clock.now() > deadline:
                break
        if PRESS_ORDER and only is None:
            self.press_order_round(found, deadline)
        if only is None:
            self.command_round(deadline)  # (MECHD31: each minion Command's press rate, for real)
            self.barrier_round(deadline)  # (PARSE16: parry the telegraphed hits for Magic Barriers, for real)
            self.totem_main_round(deadline)  # (MECHR45: re-place a totem main for its "summoned a Totem" lines)
            if self.parry_play_round(deadline):  # (MECHR26: parry anyway, for a side Parried consumer's charges)
                from builder.search.mechr1 import PARRIED_SIDE_CONSUMERS  # noqa: PLC0415

                for name in sorted(n for n in found if n in PARRIED_SIDE_CONSUMERS
                                   or n in self.parry_play_rows.get("riposte", ())):
                    if clock.now() > deadline:
                        break
                    self._press_one(name, found[name], press_choices(build).get(name, 0.0))
        self.bypass_round(deadline)  # (TIME1 Stage 2: again, against the rates just chosen)
        self.consume_order_round(deadline)  # (GEMR25: which charge spender is pressed first, for real)
        self.upkeep_round()  # (SEARCH41: the kept-up side skills' casts, after the chosen rates)
        if self.press_fit_trim():  # (TIME4: the kept-up casts can push the chosen rates past the fight)
            self.upkeep_round()
        if round_snap is not None and build.score < started - EPSILON:
            # (SEARCH70) the round lost: its start comes back (the press / upkeep / bypass rows with it: snapshot_state)
            build.restore(round_snap)
            self.press_restored = getattr(self, "press_restored", 0) + 1
        if only is None:
            self.required_press(found, deadline)
        return build.score > before + EPSILON

    def press_order_round(self, found: dict[str, dict], deadline: float) -> bool:
        """(U309: PRESS_ORDER's note) The contested time of the rates just chosen given in the best order (ledger_compare), and the
        rates chosen once more where that is another order. True if the order changed."""
        from builder.search import models

        build = self.build
        if getattr(build, "snapshot_state", None) is None:
            return False
        # a press at 0 whose trial was contested: once more with the presses first, kept if the build scores higher
        for name in sorted(n for n in found if self.press_rows.get(n, {}).get("contested") and not press_choices(build).get(n)):
            if clock.now() > deadline or getattr(build, "ledger_pin", None) == models.LEDGER_PIN_SIDE:
                break
            start, rows = build.snapshot(), dict(self.press_rows)
            build.ledger_pin = models.LEDGER_PIN_SIDE
            self._press_one(name, found[name], 0.0)
            if press_choices(build).get(name) and build.score > start["score"] + EPSILON:
                break
            build.restore(start)
            self.press_rows = rows
        if clock.now() > deadline:
            return False
        order = self.ledger_compare()
        if not order or not order["changed"]:
            return False
        for name in sorted(found):
            if clock.now() > deadline:
                break
            self._press_one(name, found[name], press_choices(build).get(name, 0.0))
        return True

    def start_presses(self, meters: bool = False) -> list[str]:
        """(SEARCHB49: START_PRESS's note) The pressed skills no choice was made for yet, put at the lowest trial rate before the
        build is first settled: the required ones, and with `meters` those held by a meter of their own. Returns their names."""
        from builder.search.involvement import required_of

        required = set(required_of(getattr(self.ctx, "request", None)))
        if not START_PRESS or not PRESS_ROUND or not (required or meters):
            return []
        choices, rate = press_choices(self.build), min(r for r in PRESS_RATES if r > 0)
        own_meter = {*GLORY_SKILLS, *GLORY_FROM_LIFE} - set(GLORY_MAIN_ONLY)
        rows = self.granted_press_rows(required, own_meter if meters else ())
        banned = self.banned_gems()
        found = {name: row for name, row in rows.items() if name not in choices and duration_press_floor(row) <= 0
                 and (press_group_split(name) or (name,))[0] not in banned}
        put, busy = [], 0.0
        for name, row in sorted(found.items(), key=lambda kv: (press_action(kv[1]), kv[0])):
            base = (press_group_split(name) or (name,))[0]
            if base in own_meter:
                if not (meters or base in required):
                    continue
            elif base not in required or busy + rate * press_action(row) > START_PRESS_TIME:
                continue
            else:
                busy += rate * press_action(row)
            put.append(name)
        if put:
            self.press_rows = {**self.press_rows, **{n: {**self.press_rows.get(n, {}), "row": found[n]} for n in put}}
            setattr(self.build.objective, PRESS_CHOICES, {**choices, **{n: rate for n in put}})
        return sorted(put)

    def banned_gems(self) -> frozenset[str]:
        """The skills the request bans. (AUDIT111 A67-575) One an item or the ascendancy grants stays in the build unpressed."""
        filters = getattr(getattr(self.ctx, "compiled", None), "filters", None)
        return frozenset(getattr(filters, "forbidden_gems", None) or ())

    def press_unpressed(self) -> list[str]:
        """(AUDIT111 A67-576) A code this tool delivered starts as it was delivered, a skill its play leaves unpressed too. Once that
        start is read, its Glory and required skills with no press are tried pressed, all at once, and kept only if the whole
        build scores higher: on a build too heavy for a press round nothing later would try them. Returns those kept."""
        build = self.build
        if not getattr(self, "play_loaded", False):
            return []
        start, rows = build.snapshot(), dict(self.press_rows)
        put = self.start_presses(meters=True)
        if not put:
            return []
        self._rescore()
        if build.score > start["score"] + EPSILON:
            self.seed_notes.append(f"{', '.join(press_label(n) for n in put)}: not pressed in the build as delivered; the search goes on "
                                   f"with {'it' if len(put) == 1 else 'them'} pressed, which scores higher")
            return put
        build.restore(start)
        self.press_rows = rows
        return []

    def granted_press_rows(self, required: set[str], more: Any = ()) -> dict[str, dict]:
        """press_candidates with the skills of `required` and `more` an item or the ascendancy grants among them, as far as the button cap
        has room, the required ones first. Such a skill is no button until something presses it (constraints.item_skill_used), so a
        build read from a code never had its Archon of Chayula among the skills to press (POE2T37395 / 37381)."""
        build, used = self.build, set(getattr(self.build, gems_module.USED_ITEM_SKILLS, None) or ())
        buttons = self.gems.buttons()
        granted = {g["name"] for group in build.groups() if group.get("fromItem") and group.get("enabled") is not False and not group.get("main")
                   for g in group.get("gems") or [] if g.get("enabled", True) and not g.get("support")}
        wanted = sorted((granted & {*required, *more}) - set(buttons) - self.banned_gems(), key=lambda n: (n not in required, n))
        cap = getattr(getattr(self.ctx, "request", None), "max_buttons", None)
        if cap is not None:
            wanted = wanted[:max(cap - len(buttons), 0)]
        if not wanted:
            return self.press_candidates()
        setattr(build, gems_module.USED_ITEM_SKILLS, {*used, *wanted})
        try:
            return self.press_candidates()
        finally:
            setattr(build, gems_module.USED_ITEM_SKILLS, used)

    def required_press(self, found: dict[str, dict], deadline: float) -> list[str]:
        """(SEARCHB48: REQUIRED_PRESS's note) Each required damage skill the chosen rates leave unused, pressed at the best rate
        above 0 that uses it, its time paid first. `found`: press_candidates' rows; a skill whose cooldown or duration sets its
        rate needs no choice, only its time. One no rate gets used (nothing can press it here) is left as it was. Returns the
        skills now pressed."""
        from builder.search import trial_pick

        build, pressed = self.build, []
        if not REQUIRED_PRESS or not trial_pick.REQUIRED_USED or getattr(build, "snapshot_state", None) is None:
            return pressed
        for name in sorted((self.required_reading() or {}).get("unused") or ()):
            if clock.now() > deadline:
                break
            without = self._rest_rescore(f"without {name}")[1]
            row, start = found.get(name), build.snapshot()
            now = press_choices(build).get(name, 0.0)
            fed, _ = charge_fed_rate(build, name) if row else (0.0, "")
            best = None
            rates = [r for r in press_trial_rates(row, now, fed) if r > 0] if row else [now]
            finer = ([round(rates[0] / 2 ** k, 4) for k in range(1, FINER_STEPS + 1)]
                     if row and FINER_PRESS and duration_press_floor(row) <= 0 else [])
            for rate in [*rates, *finer]:
                if rate in finer and best is not None:
                    break  # (SEARCHB50: only where no ordinary rate works, the most often first: never down to a token press)
                build.restore(start)
                build.ledger_first = sorted({*ledger_first(build), name})
                score, dps = self._press(name, rate)
                if ((not PRESS_FIT or self.last_press_over <= 1e-6) and (best is None or score > best[0] + EPSILON)
                        and name not in ((self.required_reading() or {}).get("unused") or ())):
                    best = (score, dps, rate, build.snapshot())
                if best is not None and clock.now() > deadline:
                    break
            build.restore(best[3] if best else start)
            if best:
                pressed.append(name)
                self.press_rows.setdefault(name, {"row": row or {}}).update(
                    {"without": without, "with": self._rest_rescore(f"with {name}")[1], "required": True})
        return pressed

    def totem_main_round(self, deadline: float) -> bool:
        """(MECHR45; TOTEM_MAIN_ROUND's note) A totem main's re-placing rate, chosen for real where a "summoned a Totem"
        line reads it; the play guide's row from the trials (totem_main_rows). True if the score rose."""
        build = self.build
        objective = build.objective
        old = getattr(self, "totem_main_name", None)
        self.totem_main_rows = {}
        if not TOTEM_MAIN_ROUND or clock.now() > deadline:
            return False
        try:
            texts = [e["text"] for e in build.call("sourceLines")["lines"]]
            got = build.call("groups")
            main = got["mainSocketGroup"]
            rows = build.call("useRates", indices=[main])["rates"] if main else []
            # (a totem raised from charges, models.TOTEM_CHARGE_COST: its placements are the charges' (totems_kept), not
            # a rate the player picks)
            names = {n.get("name") for g in got["groups"] if g["index"] == main for n in g.get("gems") or []}
            if names & set(TOTEM_CHARGE_COST):
                rows = []
        except Exception:  # (a stand-in build: no round)
            return False
        row = next((r for r in rows if totem_row(r)), None) or {}
        rates = totem_main_rates(row) if any(TOTEM_PLACED_LINE.search(t) for t in texts) else []
        chosen = dict(getattr(objective, PRESS_CHOICES, None) or {})
        if not rates:
            self.totem_main_name = None
            if old and old in chosen:  # (the line or the totem main went: its choice goes with it)
                chosen.pop(old)
                setattr(objective, PRESS_CHOICES, chosen)
                self._rescore()
            return False
        name = str(row["name"])
        self.totem_main_name = name
        before = build.score
        scored: dict[float, tuple[float, float]] = {}

        def put(rate: float) -> None:
            now = dict(getattr(objective, PRESS_CHOICES, None) or {})
            now.pop(name, None)
            if old and old != name:
                now.pop(old, None)
            if rate > 0:
                now[name] = rate
            setattr(objective, PRESS_CHOICES, now)

        for rate in rates:
            if rate > 0 and clock.now() > deadline:
                break
            put(rate)
            score, dps = self._guarded_rest(f"totem main re-placed {rate:g}/s", passes=COMMAND_REST_PASSES)
            scored[rate] = (score, number(dps))
        top = max(scored, key=lambda r: (scored[r][0], -r))
        keep = top if top > 0 and scored[top][0] > scored[0.0][0] + math.log1p(DEMISE_TIE) else 0.0
        put(keep)
        if keep != list(scored)[-1]:
            self._guarded_rest(f"totem main re-placed {keep:g}/s kept", passes=COMMAND_REST_PASSES)
        self.totem_main_rows = {name: {"row": dict(row), "rate": keep, "without": scored[0.0][1],
                                       "with": scored[keep][1], "trials": {r: v[1] for r, v in scored.items()}}}
        return build.score > before + EPSILON

    def barrier_round(self, deadline: float) -> bool:
        """(PARSE16; models.BARRIER_PARRY's note) A build with a Magic Barrier gain line and the Parry skill: parrying the
        boss's telegraphed hits for Barriers, tried for real both ways (each settled to rest as the command round's), the
        better score kept, ties (models.DEMISE_TIE) to not parrying. The (score, DPS) of both go to the Magic Barrier
        note's rows (models.BARRIER_TRIALS). True if the score rose."""
        from builder.search.models import BARRIER_PARRY, BARRIER_TRIALS, MAGIC_BARRIER_GAIN

        build = self.build
        if not BARRIER_ROUND or clock.now() > deadline:
            return False
        try:
            texts = [e["text"] for e in build.call("sourceLines")["lines"]]
            parry = any(g.get("enabled") is not False and any(
                (s.get("name") if isinstance(s, dict) else s) == "Parry" for s in g.get("skills") or [])
                for g in build.call("groups")["groups"])
        except Exception:  # (a stand-in build: no round)
            return False
        if not parry or not any(MAGIC_BARRIER_GAIN.match(str(t).strip()) for t in texts):
            setattr(build.objective, BARRIER_PARRY, False)
            return False
        before = build.score
        scored: dict[bool, tuple[float, float]] = {}
        for on in (False, True):
            setattr(build.objective, BARRIER_PARRY, on)
            score, dps = self._guarded_rest(f"barrier parry {on}", passes=COMMAND_REST_PASSES)
            scored[on] = (score, number(dps))
        keep = scored[True][0] > scored[False][0] + math.log1p(DEMISE_TIE)
        setattr(build.objective, BARRIER_PARRY, keep)
        setattr(build.objective, BARRIER_TRIALS, scored)
        if not keep:
            self._guarded_rest("barrier parry kept off", passes=COMMAND_REST_PASSES)
        return build.score > before + EPSILON

    def command_round(self, deadline: float) -> bool:
        """(MECHD31; the manager's ruling 9 Dec 22:53, THE USER's rule: a build feeds a mechanic as a play strategy the
        search picks) Each read minion Command's press rate (Assumptions.commands: the kinds models.COMMAND_CHOOSABLE
        names that a model reads), chosen for real (each trial settled: the models, the conditions' Intimidate / Shocked
        Ground and Full DPS read it; the presses' time charged to the main skill, models.command_press_time): never, at
        its cooldown, half, then a quarter step beside the best; the best score kept, ties (models.DEMISE_TIE of it) to
        fewer presses. Once per build key (the choice remembered with it). True if the score rose."""
        state = getattr(getattr(self, "assumptions", None), "commands", None)
        if not COMMAND_ROUND or not isinstance(state, dict) or not state.get("most") or state.get("key") is None:
            return False
        key = state["key"]
        if state.get("chosen_key") == key:
            return False
        build = self.build
        before = build.score
        # (MECHD31; AUDIT68 A67-53) a kind the time limit cut last round goes first; one cut this round stays at its
        # cooldown (the old reading), said in its play-guide row, and the round runs again for this build key
        untried = set(state.get("untried") or ())
        state["untried"] = []
        for kind, most in sorted(state["most"].items(), key=lambda kv: (kv[0] not in untried, kv[0])):
            if most <= 0:
                continue
            if clock.now() > deadline:
                state["untried"].append(kind)
                continue
            scored: dict[float, tuple[float, float]] = {}

            def trial(share: float, kind: str = kind, most: float = most, scored: dict = scored) -> float:
                # (MECHD32, the manager 00:54) no reference rest before a try any more (MECHD31's 23:58 step on Archon
                # builds): with the rate on PoB's skill list from the first try (command_choice_rows) each rate rests at
                # ONE value whatever state it starts from (POE2T16896: 0.0%), so it only doubled the settles
                state["rates"][kind] = None if share >= 1.0 else most * share
                if COMMAND_REST:
                    # (MECHD31, the manager 23:25) settled to rest first (_guarded_rest: two settles within UPKEEP_REST,
                    # 0.1%, 5x under the 0.5% tie; a two-state cycle read on its lower state; at most
                    # COMMAND_REST_PASSES). (MECHD32) on EVERY build: since the rate's override reaches PoB's skill
                    # list in the first round too (Assumptions.command_choice_rows), the conditions' readers
                    # (Intimidate) follow a try a settle behind, so one settle read a transient (POE2T16896: 24.5 then
                    # 25.1 at rest); Archon of Undeath's own feedback (MECHD31's case) is rested by the same loop
                    score, dps = self._guarded_rest(f"command {kind} x{share:g}", passes=COMMAND_REST_PASSES)
                else:
                    score = self._rescore()
                    dps = build.objective.dps(build.stats)
                scored[share] = (score, number(dps))
                return score

            for share in (0.0, 1.0, 0.5):
                trial(share)
            top = max(scored, key=lambda x: (scored[x][0], -x))
            for share in (top - 0.25, top + 0.25):
                if 0.0 < share < 1.0 and share not in scored and clock.now() <= deadline:
                    trial(share)
            best_score = max(v[0] for v in scored.values())
            # (the score is log(1 + value) - penalties: DEMISE_TIE of the value is log1p(DEMISE_TIE) of the score)
            best = min(x for x, v in scored.items() if v[0] >= best_score - math.log1p(DEMISE_TIE))
            state["rates"][kind] = None if best >= 1.0 else most * best
            state.setdefault("trials", {})[kind] = {most * x: v[1] for x, v in scored.items()}
            state.setdefault("scores", {})[kind] = {most * x: v[0] for x, v in scored.items()}
            state.setdefault("trial_most", {})[kind] = most  # (the rows' "at cooldown": the most when tried)
            if COMMAND_REST:
                self._guarded_rest(f"command {kind} kept", passes=COMMAND_REST_PASSES)
            else:
                self._rescore()
        state["chosen_key"] = state.get("key") if state.get("key") == key and not state["untried"] else None
        state.setdefault("memo", {})[key] = (dict(state["rates"]), dict(state.get("trials") or {}))
        return build.score > before + EPSILON

    def parry_play_round(self, deadline: float | None = None) -> bool:
        """(MECHR26, GEMR25's Eviscerate design step 1; models.PARRY_PLAY) A build with a Parried source (Parry, Refutation,
        the dual-sword Parry, Greentusk's Engage) and a SIDE skill that consumes Parried for a charge (Engage, Disengage,
        a Frenzied Riposte-supported Attack: mechr1.PARRIED_CHARGE_SKILLS; a side Bloodied Blade / Gladiator's Prowess
        for its Blood Stance, MECHR26) chooses whether to parry anyway when the main
        skill's own gain wouldn't pay for it: both scored for real from the same start (settled to rest, as
        bypass_round's cuts); ties keep not parrying. Rows: self.parry_play_rows. True if the choice is now on."""
        from builder.search import mechr1, models  # noqa: PLC0415

        build = self.build
        self.parry_play_rows = getattr(self, "parry_play_rows", None) or {}
        start = models.parry_play_on(build)
        main = ((build.main_group() if hasattr(build, "main_group") else None) or {}).get("index")  # (MECHR28: test fakes lack it)
        side: list[str] = []
        riposte: set[str] = set()
        for g in build.groups():
            if g.get("enabled") is False or g.get("index") == main:
                continue
            gems = [x for x in g.get("gems") or [] if x.get("enabled", True)]
            on = any(x["name"] == "Frenzied Riposte" for x in gems)
            for x in gems:
                if not x.get("support") and (x["name"] in mechr1.PARRIED_SIDE_CONSUMERS or on):
                    side.append(x["name"])
                    if on and x["name"] not in mechr1.PARRIED_SIDE_CONSUMERS:
                        riposte.add(x["name"])
        parried = (getattr(build, "parried_seconds", None) or ({}, ""))[0] or {}
        names = {x["name"] for g in build.groups() if g.get("enabled") is not False for x in g.get("gems") or []
                 if x.get("enabled", True) and not x.get("support")}
        sourced = bool(names & set(models.PARRY_SKILLS)) or bool(parried)
        if (not side or not sourced) and not start:
            return False
        if deadline is not None and clock.now() > deadline:
            return start

        def trial(on: bool) -> tuple[float, float]:
            choices = press_choices(build)
            if on:
                choices[models.PARRY_PLAY] = 1.0
            else:
                choices.pop(models.PARRY_PLAY, None)
            setattr(build.objective, PRESS_CHOICES, choices)
            return self._rest_rescore(f"parry play {'on' if on else 'off'}", BYPASS_REST_PASSES, BYPASS_MIN_PASSES)
        snap = build.snapshot()
        trials: dict[bool, tuple[float, float]] = {}
        last = None
        for on in (start, not start):
            if trials and deadline is not None and clock.now() > deadline:
                break
            if trials:
                build.restore(snap)
            trials[on] = trial(on)
            last = on
        top = max(score for score, _ in trials.values())
        best = False if False in trials and trials[False][0] >= top - EPSILON else max(trials, key=lambda k: trials[k][0])
        if best != last:
            build.restore(snap)
            trial(best)
        self.parry_play_rows = {"on": best, "side": sorted(set(side)), "riposte": sorted(riposte),
                                "trials": {("on" if k else "off"): {"score": round(v[0], 6), "dps": round(v[1], 1)}
                                           for k, v in trials.items()},
                                **({"cut_short": True} if len(trials) < 2 else {})}
        return best

    def bypass_round(self, deadline: float | None = None) -> None:
        """(TIME1 Stage 2; models.BYPASS_CUT) With the player-time ledger on, a build that bypasses cooldowns with spare
        charges (MECH125's spam: build.bypass_inc) chooses how much of that extra use it gives up (BYPASS_CUTS), each
        scored for real: the spam's time now comes off the presses and the main skill, so whether a Warcry spam or a
        pressed skill pays more per second is the score's call, never an order. Ties keep the lower cut (as before).
        (TIME4, SEARCH55's review) Each cut is read from the SAME start state (a snapshot restored before every trial
        but the first: before, each cut settled on from the previous cut's rest, so the cuts were compared from
        different starts), and the round honours the run's `deadline` like the other rounds: no trial starts past it
        (the current cut is tried first, so a round cut short keeps the best of what it read; none read: unchanged).
        `deadline` None: no limit (the unit tests)."""
        from builder.search.models import BYPASS_CUT as cut_key, BYPASS_CUTS, PLAYER_TIME

        build = self.build
        start = number(press_choices(build).get(cut_key))
        if not PLAYER_TIME or (not any(number(v) > 0 for v in (getattr(build, "bypass_inc", None) or {}).values())
                               and start <= 0):
            return
        def trial(cut: float) -> tuple[float, float]:
            # (each cut settled to rest, as the upkeep round's on / off readings (_rest_rescore): the cut moves the
            # bypass uses (conditions), then the Warcries' rate and time line (assumptions), then the presses, a round
            # behind each other; one settle read transients, POE2T10405: 3.8 DPS at a half cut. POE2T10417's trace on
            # 1aa2456756: each cut reaches a FIXED point in 3-4 settles and holds it (cut 0: 353.5 DPS settles 4-7;
            # cut 3/4: 13,359.4 settles 4-7), so up to BYPASS_REST_PASSES settles, not the upkeep round's 4)
            choices = press_choices(build)
            if cut > 0:
                choices[cut_key] = cut
            else:
                choices.pop(cut_key, None)
            setattr(build.objective, PRESS_CHOICES, choices)
            # (TIME4, A53-15's dfb6d407a3: a new cut reaches the DPS only BYPASS_MIN_PASSES settles later, so two equal
            # first readings were the OLD state; cut 0 read 348,718 "at rest" after 2 settles where it rests at 0 DPS)
            return self._rest_rescore(f"bypass cut {cut:g}", BYPASS_REST_PASSES, BYPASS_MIN_PASSES)
        if deadline is not None and clock.now() > deadline:
            return
        order = ([start] if start in BYPASS_CUTS else []) + [c for c in BYPASS_CUTS if c != start]
        snap = build.snapshot()  # (carries the press choices: the start cut included)
        # (TRAIN 166 merge: the models' round-behind values on the build come back with Build.restore itself, SEARCH56's
        # 682e75c4 (POE2_SEARCH_CARRY, default on); TIME4's f8577faa carried_state / put_carried_state here was dropped
        # as redundant, as both lanes planned: it also rewound the build's counters and clocks, which 682e75c4 keeps)
        trials: dict[float, tuple[float, float]] = {}
        short: dict[float, dict[str, float]] = {}
        last = None
        for cut in order:
            if trials and deadline is not None and clock.now() > deadline:
                break
            if trials:
                build.restore(snap)
            trials[cut] = trial(cut)
            short[cut] = bypass_shortfalls(build)  # (MECHC86's (2): what the score weighs besides DPS, per share)
            last = cut
        top = max(score for score, _ in trials.values())
        best = min(c for c in trials if trials[c][0] >= top - EPSILON)
        if best != last:
            build.restore(snap)
            trial(best)
        self.bypass_rows = {"cut": best, "trials": {c: {"score": round(v[0], 6), "dps": round(v[1], 1),
                                                        "short": short.get(c, {})}
                                                    for c, v in sorted(trials.items())},
                            **({"cut_short": True} if len(trials) < len(BYPASS_CUTS) else {})}

    def consume_order_round(self, deadline: float | None = None) -> None:
        """(GEMR25 row 1; the manager 17 Dec 09:10, the no-flat-rates rule: the search picks the play) A build with a
        consume-all spender (conditions.CONSUME_FIRST_SKILLS: Echoing Strikes, Slicing Winds, Charged Staff, ...) beside a
        one-a-use consumer of the same charge chooses which it presses first (models.CONSUME_FIRST; the 1.0 texts set no
        order), each order scored for real from the same start (settled to rest, as bypass_round's cuts); ties keep
        MECHC51's order (the one-a-use consumers first). Rows: self.consume_order_rows. `deadline` as bypass_round's."""
        from builder.search import conditions

        build = self.build
        start = bool(number(press_choices(build).get(CONSUME_FIRST)))
        wanted = getattr(build, "charge_wanted", None) or {}
        live = [kind for kind, spend in (getattr(build, "consume_all", None) or {}).items()
                if any(n in conditions.CONSUME_FIRST_SKILLS and number(v[1]) > 0 for n, v in spend.items())
                and any(number(u) > 0 for n, u in (wanted.get(kind) or {}).items() if n not in spend)]
        if not live and not start:
            return
        if deadline is not None and clock.now() > deadline:
            return

        def trial(first: bool) -> tuple[float, float]:
            choices = press_choices(build)
            if first:
                choices[CONSUME_FIRST] = 1.0
            else:
                choices.pop(CONSUME_FIRST, None)
            setattr(build.objective, PRESS_CHOICES, choices)
            return self._rest_rescore(f"consume order {'first' if first else 'after'}", BYPASS_REST_PASSES,
                                      BYPASS_MIN_PASSES)
        snap = build.snapshot()
        trials: dict[bool, tuple[float, float]] = {}
        last = None
        for first in (start, not start):
            if trials and deadline is not None and clock.now() > deadline:
                break
            if trials:
                build.restore(snap)
            trials[first] = trial(first)
            last = first
        top = max(score for score, _ in trials.values())
        best = False if False in trials and trials[False][0] >= top - EPSILON else max(trials, key=lambda k: trials[k][0])
        if best != last:
            build.restore(snap)
            trial(best)
        self.consume_order_rows = {"first": best, "kinds": live,
                                   "trials": {("first" if k else "after"): {"score": round(v[0], 6), "dps": round(v[1], 1)}
                                              for k, v in trials.items()},
                                   **({"cut_short": True} if len(trials) < 2 else {})}

    def _press_one(self, name: str, row: dict, start: float) -> None:
        """(SEARCH60: press_round's per-skill step, unchanged) one skill's press rate chosen for real from `start`."""
        build = self.build
        # (scored on Full DPS, a pressed group out of it joins it for the trials that press it: it was left out while
        # it was pressed 0 times, and include_in_full_dps only adds a group that already pays)
        group = next((g for g in build.groups() if g["index"] == row.get("index")), None)
        join = (group is not None and build.objective.full and not group["fullDPS"]
                and pressed_group({**group, "fullDPS": True}, build.ctx.gems))
        fed, fed_how = charge_fed_rate(build, (press_group_split(name) or (name,))[0])  # (ROLES4; MECHR47: the name)
        rates = press_trial_rates(row, start, fed)
        if fed > 0:
            self.press_rows[name]["fed"] = fed_how
        floor = duration_press_floor(row)
        saved: dict[float, dict] = {}

        overs: dict[float, float] = {}
        starved: dict[float, bool] = {}  # (FINALIZE4, NAMED_MAIN_TIME: the named main left no time / under the floor)
        # (MAINRULE2) the named-main press rules (NAMED_MAIN_TIME, NAMED_LINE) only under the A/B share floor
        # (POE2_SEARCH_MAIN_RULE); the variant watch's mark / forget whenever the objective reads required skills
        from builder.search import involvement as involvement_mod

        required = involvement_mod.required_of(getattr(getattr(self, "ctx", None), "request", None))
        named = NAMED_MAIN_TIME and involvement_mod.floor_on() and bool(required)
        watched = bool(required) and bool(getattr(build.objective, "involvement", None))

        def trial(rate: float) -> tuple[float, float]:
            marked = advice.mark(build.objective) if watched and advice.ON else None
            out = self._press(name, rate)
            overs[rate] = number(getattr(self, "last_press_over", 0.0))
            if PRESS_ORDER and rate > 0 and (Search.ledger_note(self) or {}).get("contested"):
                self.press_rows[name]["contested"] = True  # (U309: press_order_round)
            if marked is not None and PRESS_FIT and overs[rate] > 1e-6:
                advice.forget_since(build.objective, marked)  # (ADVICE1: presses past the fight can't be played)
            if named:
                starved[rate] = self.named_main_starved()
            if PRESS_KEEP_TRIAL:
                saved[rate] = build.snapshot()  # (SEARCH60: the state this reading came from)
            return out

        if floor > 0:
            # (SEARCH45) a duration skill: every trial keeps it up (the floor too), so its hits join Full DPS in each
            # one alike, the floor included (a fair "without it": kept up as before)
            if join:
                build.set_group(index=group["index"], fullDPS=True)
            trials = {rate: trial(rate) for rate in rates}
        else:
            trials = {rates[0]: trial(rates[0])}
            if join:
                build.set_group(index=group["index"], fullDPS=True)
            for rate in rates[1:]:
                trials[rate] = trial(rate)
        # (TIME4, PRESS_FIT) a rate whose trial leaves the time paid first past the fight isn't kept: the player can't
        # make those presses, yet their effects would count at that rate (an OVERCOUNT; Objective.busy() holds the
        # charge to 1, so past it more presses cost the score nothing). The lowest rate is always allowed
        fits = {r for r in rates if not PRESS_FIT or overs.get(r, 0.0) <= 1e-6} | {rates[0]}
        if name in ledger_first(build) and rates[0] <= 0 and len(fits) > 1:
            fits.discard(rates[0])  # (REQUIRED_PRESS: pressed because the request asks for it)
        if named:  # (FINALIZE4, NAMED_MAIN_TIME) no rate that starves a named main the lowest rate didn't starve
            low = starved.get(rates[0], (False, False))
            out = {r for r in rates if r != rates[0] and ((starved[r][0] and not low[0]) or (starved[r][1] and not low[1]))}
            if out:
                fits -= out
                self.press_rows[name]["starves_main"] = sorted(out)
        current = rates[-1]  # (the state the last trial left)
        line: list[float] = []
        if named and NAMED_LINE and floor <= 0:
            # (SEARCHB32, NAMED_LINE) the rate on the named-main line, between the highest plain rate that keeps the
            # main over it and the lowest that puts it under
            low = starved.get(rates[0], (False, False))
            under = sorted(r for r in rates if r != rates[0] and starved[r][1] and not low[1])
            lo = max((r for r in rates if under and r < under[0] and r in fits), default=None)
            if under and lo is not None:
                hi, tried = under[0], []
                for _ in range(NAMED_LINE_STEPS):
                    mid = round((lo + hi) / 2, 4)
                    if not lo + 1e-4 < mid < hi - 1e-4:
                        break
                    trials[mid] = trial(mid)
                    tried.append(mid)
                    room = self.named_main_headroom()  # (MAINRULE1: the rule's margin, a share of the boss DPS)
                    keeps = (room is not None and room >= NAMED_LINE_MARGIN
                             and (not PRESS_FIT or overs.get(mid, 0.0) <= 1e-6)
                             and not (starved[mid][0] and not low[0]))
                    if keeps:
                        fits.add(mid)
                        line.append(mid)
                        lo = mid
                    else:
                        hi = mid
                if tried:
                    current = tried[-1]
                    self.press_rows[name]["named_line"] = {
                        "tried": {r: round(trials[r][1], 1) for r in tried}, "kept_rates": list(line)}
        if floor <= 0 and len(rates) > 1:  # (SEARCHB50: FINER_PRESS' note)
            known = set(trials)
            finer = finer_rates(trials, rates[0], rates[1], trial, lambda r: not PRESS_FIT or overs.get(r, 0.0) <= 1e-6)
            if extra := sorted(set(trials) - known):
                current = extra[0]  # (each one halves the last)
                line += finer
                fits |= set(finer)
        best = rates[0] if rates[0] in fits or not fits else min(fits)
        for rate in sorted(set(rates[1:]) | set(line)):
            if rate in fits and trials[rate][0] > trials[best][0] + EPSILON:
                best = rate
        if start in trials and start in fits and trials[start][0] >= trials[best][0] - EPSILON:
            best = start  # (no change for a gain under EPSILON)
        rested: dict[float, tuple[float, float]] = {}
        before = start if start in trials and start in fits else min(fits)
        if PRESS_CONFIRM and not PRESS_REST and best != before and hasattr(self, "_rest_rescore"):  # (a test's stand-in has none)
            better = [best, *sorted((r for r in fits if r != best and trials[r][0] > trials[before][0] + EPSILON),
                                    key=lambda r: (-trials[r][0], r))][:PRESS_CONFIRM_PICKS]
            for rate in (before, *better):
                self._press(name, rate)
                rested[rate] = self._rest_rescore(f"press {name} {rate:g}/s")
                current = rate
                if PRESS_KEEP_TRIAL:
                    saved[rate] = build.snapshot()
                if rate != before and rested[rate][0] > rested[before][0] + EPSILON:
                    best = rate
                    break
                if rate != before:
                    best = before
                    self.press_rows[name]["unconfirmed"] = {r: round(d, 1) for r, (_, d) in rested.items()}
        if any(r not in fits for r in rates):
            self.press_rows[name]["past_fight"] = {r: round(overs[r], 4) for r in rates if r not in fits}
        if floor > 0 and best > floor:
            # (SEARCH45) pressed above its floor: kept only if it also beats the skill switched off (the floor's own
            # off check is upkeep_round's, upkeep_drop_losers)
            build.set_group(index=row["index"], enabled=False)
            off = self._press(name, 0.0)
            build.set_group(index=row["index"], enabled=True)
            current = None
            if trials[best][0] <= off[0] + EPSILON:
                best = floor
        kept = best
        if floor > 0 and best <= floor:
            best = 0.0  # (at its floor: back to upkeep_round, charged once per its duration, as before)
        if join and best == 0.0:
            build.set_group(index=group["index"], fullDPS=False)
        if best != current or (join and best == 0.0):
            if best in saved and best == kept and not (join and best == 0.0):
                build.restore(saved[best])  # (SEARCH60, PRESS_KEEP_TRIAL: the pick's own state, not re-pressed)
            else:
                self._press(name, best)
        self.press_rows[name].update({"without": rested.get(rates[0], trials[rates[0]])[1], "with": rested.get(kept, trials[kept])[1]})

    def named_main_starved(self) -> tuple[bool, bool]:
        """(FINALIZE4, NAMED_MAIN_TIME) For the build as it stands: (the named main has no time of its own: the ledger's
        main share at most NAMED_MAIN_TIME_MIN and the main not one that keeps its whole rate; its involved share is
        under involvement.INVOLVED_SHARE). (False, False) where neither is read (no ledger note, no involvement rows)."""
        from builder.search import involvement as involvement_mod

        note = self.ledger_note()
        shares = (note or {}).get("shares") or {}
        no_time = (note is not None and "main" in shares and not shares.get("free")
                   and number(shares.get("main")) <= NAMED_MAIN_TIME_MIN)
        under = False
        objective = self.build.objective
        if getattr(objective, "involvement", None):
            try:
                rows = objective.involved_rows(self.build.stats)
            except Exception:  # noqa: BLE001 (a reading, never a reason to lose the round)
                rows = None
            v = involvement_mod.verdict(rows, involvement_mod.mains_of(objective)) if rows else None
            # (MECHR10, an UNDERCOUNT in Full DPS: rows read but no damage at all is the named main's share at its
            # lowest, 0 of 0, so starved too. Before, it read "not under", and _press_one then dropped every press rate
            # as one that starves the main where the lowest rate didn't: a main fed only by presses (Incinerate's fuel
            # from Fireball, POE2T30184) kept no press under Full DPS, scored 0 (-1e6) where 0.5/s scores 7.86; the
            # non-Full round kept 0.5/s. The share floor itself still prices the press in the score.)
            # (MAINRULE1: "under" = the named mains fail THE USER's 19 Dec rule; =half: the share at or under half)
            under = rows is not None and (v is None or not v["ok"])
        return no_time, under

    def named_main_headroom(self) -> float | None:
        """(MAINRULE1; NAMED_LINE) The margin the build as it stands passes the named-main rule by, as a share of the
        boss DPS (involvement.verdict's headroom: the lowest named main's involved DPS less the bar; under =half, the
        share less half), None where it isn't read."""
        from builder.search import involvement as involvement_mod

        objective = self.build.objective
        if not getattr(objective, "involvement", None):
            return None
        try:
            rows = objective.involved_rows(self.build.stats)
        except Exception:  # noqa: BLE001 (a reading, never a reason to lose the round)
            return None
        v = involvement_mod.verdict(rows, involvement_mod.mains_of(objective)) if rows else None
        return None if v is None else v["headroom"]

    def named_main_share(self) -> float | None:
        """(SEARCHB32, NAMED_LINE) The named main's involved share of the build as it stands (involvement.share over the
        objective's involved rows), None where it isn't read."""
        from builder.search import involvement as involvement_mod

        objective = self.build.objective
        if not getattr(objective, "involvement", None):
            return None
        try:
            rows = objective.involved_rows(self.build.stats)
        except Exception:  # noqa: BLE001 (a reading, never a reason to lose the round)
            return None
        return involvement_mod.share(rows) if rows else None

    def _side_pool(self) -> tuple[dict[str, dict], list[dict]] | None:
        """(SEARCH56; SYNERGY1 split it out) {name: gem} of the skills the side presses step may add (not in the build, not
        a support, an Attack / Spell (SYNERGY1: or a Warcry, with COMPLEMENTS), none of SIDE_PRESS_SKIP's kinds, offered:
        allowed, priced, affordable, usable), and the build's groups; None when no group or button is left."""
        build, gems = self.build, self.gems
        groups = build.groups()
        if len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(build):
            return None
        cap = self.ctx.request.max_buttons
        if cap is not None and len(gems.buttons()) >= cap:
            return None
        present = {g["name"] for grp in groups for g in grp["gems"]}
        left, usage = gems.budget_left(), gems.usage_stats()
        # (GEMR22) with the complement rankings on, a Detonator too: Detonate itself is typed Detonator alone (1.0
        # overlay gems), and it is what a Calculated Traps main waits for (complements "Detonation")
        kinds = {"Attack", "Spell", "Warcry", "Detonator"} if COMPLEMENTS or SETUP_PAYOFF else {"Attack", "Spell"}
        pool = {n: gem for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                and kinds & set(gem["skillTypes"]) and not SIDE_PRESS_SKIP & set(gem["skillTypes"])
                and gems._offered(n, left, usage)}
        return pool, groups

    def _own_full_dps(self, names: list[str]) -> dict[str, float]:
        """{name: PoB's what-if Full DPS with it added as a Full DPS group of its own} (always on: a ranking only)."""
        levels = gems_module.entry_levels(self.build, names)  # (SEARCHB50: as they would go in)
        cases = [{"newGroup": [n], "level": levels[n], "quality": GEM_QUALITY, "fullDPS": True} for n in names]
        full = []
        for start in range(0, len(cases), 50):
            full += self.build.call("gemDeltas", cases=cases[start:start + 50], fields=["FullDPS"], fullDPS=True,
                                    skipEHP=True)["results"]
        return {n: number(r.get("FullDPS")) for r, n in zip(full, names)}

    def side_press_candidates(self) -> list[str]:
        """(SEARCH56) Damaging skills the build doesn't have, ranked by what PoB says each adds to Full DPS as a group of
        its own (always on: a ranking only), those that add anything; [] when no group or button is left."""
        found = self._side_pool()
        if not found or not found[0]:
            return []
        names = [n for n, gem in found[0].items() if {"Attack", "Spell"} & set(gem["skillTypes"])]
        if not names:
            return []
        own = self._own_full_dps(names)
        base = number(self.build.stats.get("FullDPS"))
        return [n for _, n in sorted(((own[n], n) for n in names if own[n] > base), reverse=True)]

    def complement_candidates(self, deadline: float, skip: set[str] = frozenset()) -> list[str]:
        """(SYNERGY1, COMPLEMENTS; THE USER, 2 Dec ~19:50: a skill that preps the main one, "leap slam to prime an enemy
        for stun, boneshatter uses the primed stun") Side skills ranked by what they add to the WHOLE build through our
        models, not by their own damage: (1) the states the main skill's group reads or consumes and the build doesn't
        already hold all fight (complements.main_reads / filled: game data and the build's own lines); (2) the pool's
        skills that build one of them (complements.relevance: their stat ids / skill types), COMPLEMENT_RANK of them picked
        round-robin over the states (complements.model_order: the main group's own states first; within a state explicit
        builders, then PoB's own what-if Full DPS: a bigger hit builds more of a buildup); (3) each of them
        added as a pressed Full DPS group from ONE snapshot and the whole build settled with it pressed at each of COMPLEMENT_RANK_RATES
        times a second (a cooldown skill on its cooldown, a duration skill from its floor: models.press_use_rate), its
        score read; ranked by that score, highest first. `skip`: names the caller trials anyway. Rows in
        self.complement_rows (the report)."""
        build = self.build
        self.complement_rows = []
        main = build.main_group()
        found = self._side_pool()
        if main is None or not found or not found[0] or clock.now() > deadline:
            return []
        pool, groups = found
        known = self.ctx.any_gems
        main_gems = [known[g["name"]] for g in main["gems"] if g.get("enabled", True) and g["name"] in known]
        reads = complements.main_reads(main_gems, build._build_texts())
        generic = ({**complements.damage_reads(build.call("stats", fields=complements.DAMAGE_FIELDS)),
                    **complements.type_reads(main_gems)}
                   if COMPLEMENT_GENERIC else {})  # (SYNERGY6: the states the main's damage / kind gains from unnamed)
        added = sorted(s for s in generic if s not in reads)  # (a state the main names stays the main's own)
        for state in added:
            reads[state] = generic[state]
        if only := getattr(self, "complement_only", None):  # (SYNERGY8, STARVED_SOURCES: the starved states alone)
            reads = {s: why for s, why in reads.items() if s in only}
        full = complements.filled(build)
        self.complement_reads = {"reads": reads, "full": {s: v for s, v in full.items() if s in reads},
                                 "generic": added}
        relevant = [r for r in complements.relevance(pool, reads, full) if r.name not in skip]
        if not relevant:
            return []
        own = self._own_full_dps([r.name for r in relevant])
        core = set(complements.main_reads(main_gems))  # (the states the main group's own gems read, not its lines)
        relevant = complements.model_order(relevant, own, core, len(relevant))  # (_read_ranked reads COMPLEMENT_RANK usable)
        self.complement_states = {}
        return self._read_ranked(relevant, own, deadline, self.complement_rows, self.complement_states)

    def _read_ranked(self, relevant, own: dict[str, float], deadline: float, out_rows: list, states_out: dict,
                     state_supports: bool = True) -> list[str]:
        """(SYNERGY1's complement ranking loop, SYNERGY2 split it out for the payoff ranking) Each relevant candidate added
        from ONE snapshot as a pressed Full DPS group (with the supports that build its states when `state_supports`),
        its press row registered, pressed at each of COMPLEMENT_RANK_RATES and the whole build settled, its best score
        read; rows appended to `out_rows`, each candidate's states to `states_out`. Names by that score, highest first."""
        build = self.build
        before = build.score
        snap = build.snapshot()
        read: list[tuple[float, str]] = []
        for rel in relevant:
            if clock.now() > deadline or len(read) >= COMPLEMENT_RANK:
                break
            level = self.gems.usable_level(rel.name)
            if level is None:
                continue
            added = self._complement_group(rel.name, level, rel.states if state_supports else {})
            # (SYNERGY2, probes POE2T11132 / 11138: on 2b75e four of six slots went to Staff / Mace attacks the build's
            # weapon can't use (PoB: speed 0, so no press row and 0 uses), and Icestorm / Arctic Howl were never read: such
            # a candidate is skipped before any settle, its slot to the next; its row says why)
            if not self._usable_group((added or {}).get("index")):
                hands = self._swap_hands(rel.name) if SWAP_COMPLEMENTS else None  # (SYNERGY3: set 1's weapon can't use it)
                out_rows.append({"name": rel.name, "states": {s: why for s, (_, why) in rel.states.items()},
                                 "gems": [g["name"] for g in (added or {}).get("gems") or []], "relevance": rel.score,
                                 "skipped": "PoB gives it no use speed in this build (its weapon / its requirements)"
                                 + (f"; offered from weapon set 2 ({'/'.join(h for h in hands if h)})" if hands else
                                    f"; not from weapon set 2: {getattr(self, 'swap_why', {}).get(rel.name)}"
                                    if SWAP_COMPLEMENTS and getattr(self, "swap_why", {}).get(rel.name) else "")})
                if hands:
                    self.swap_pool = getattr(self, "swap_pool", [])
                    self.swap_pool.append((rel.name, COMPLEMENT_LABEL if state_supports else PAYOFF_LABEL,
                                           dict(rel.states), hands))
                build.restore(snap)
                continue
            states_out[rel.name] = dict(rel.states)
            # (probe POE2T11106: press_sync keeps a chosen rate only for a skill in self.press_rows, which the press round
            # fills; without this the rate was dropped at the settle and every no-cooldown candidate read at 0 presses)
            rows_before = self.press_rows
            if (found := self.press_candidates().get(rel.name)) is not None:
                self.press_rows = {**rows_before, rel.name: {"row": found}}
            score, dps, uses, rate_read, used = None, 0.0, (0.0, ""), None, 0.0
            for rate in COMPLEMENT_RANK_RATES:
                got, got_dps = self._press(rel.name, rate)
                at = self._side_use(rel.name, (added or {}).get("index"))
                used = max(used, at[0])
                if score is None or got > score + EPSILON:
                    score, dps, rate_read, uses = got, got_dps, rate, at
            # (SYNERGY2, probe POE2T11132: Glacial Cascade / Frozen Locus / Fangs of Frost, attacks the build's weapon can't
            # use, read 0 uses at every rate and Fangs of Frost still took a trial: a candidate the models never use isn't
            # trialled; its row stays)
            read.append((score if used > 0 else -math.inf, rel.name))
            self.press_rows = rows_before
            out_rows.append({"name": rel.name, "states": {s: why for s, (_, why) in rel.states.items()},
                             "gems": [g["name"] for g in (added or {}).get("gems") or []],
                             "relevance": rel.score, "own_full_dps": own.get(rel.name, 0.0),
                             "ranked_score": score, "ranked_dps": dps, "ranked_rate": rate_read,
                             "before": before, "uses": uses[0], "uses_how": uses[1]})
            build.restore(snap)
        return [n for _, n in sorted(read, key=lambda x: (-x[0], x[1]))]

    def _swap_hands(self, name: str) -> tuple[str | None, str | None, str | None] | None:
        """(SYNERGY3, SWAP_COMPLEMENTS) (weapon, sub-type, off hand) for weapon set 2 for a candidate PoB gives no use speed
        with set 1 (the caller's test), when the skeleton has no set 2 yet: the first of
        skeletons.weapon_archetypes(swap=True) the skill can use that isn't set 1's own setup (none: None, the reason in
        self.swap_why). The request's ban on swapping (weapon_swap never) holds. (Probe POE2T11158: a type test on set 1
        alone, skeletons.usable_with, kept 2b75e's Staff attacks Frozen Locus / Glacial Cascade / Wave of Frost out: PoB's
        own no-speed reading is the test.)"""
        why = getattr(self, "swap_why", None)
        if why is None:
            why = self.swap_why = {}
        if not SWAP_COMPLEMENTS or self.skeleton.swap or WeaponSwap(self.ctx.request.weapon_swap) == WeaponSwap.NEVER:
            return None
        gem = self.ctx.gems.get(name)
        sk = self.skeleton
        if gem is None:
            why[name] = "not a gem the request allows"
            return None
        try:
            archetypes, problems = weapon_archetypes(self.ctx, name, swap=True)
        except (KeyError, ValueError) as error:
            why[name] = f"no weapon setup: {type(error).__name__} {error}"
            return None
        own = (sk.weapon, sk.weapon_sub, sk.offhand)
        found = next((a for a in archetypes if a[0] and tuple(a) != own
                      and usable_with(gem, a[0], offhand_types(self.ctx, a[0], a[2]))), None)
        if found is None:
            why[name] = "no set-2 weapon setup it can use" + (f" ({'; '.join(problems)})" if problems else "")
        return found

    def _swap_open(self, hands) -> None:
        """(SYNERGY3) Weapon set 2's hand slots for the gear search, as Search.__init__ makes them for a swap skeleton."""
        weapon, sub, offhand = hands
        held = offhand_types(self.ctx, weapon, offhand)
        self.gear.slots["Weapon 1 Swap"] = SlotSpec(weapon, sub)
        if held:
            self.gear.slots["Weapon 2 Swap"] = SlotSpec(held[0], None, held[1:])
        self._swap_forget()

    def _swap_close(self) -> None:
        """(SYNERGY3) Weapon set 2's slots taken away again (a trial not kept), with what the gear search learnt there."""
        for slot in SWAP_SLOTS:
            self.gear.slots.pop(slot, None)
        self._swap_forget()

    def _swap_forget(self) -> None:
        for slot in SWAP_SLOTS:
            for memo in (self.gear._options, self.gear.shortlist, self.gear.rares):
                memo.pop(slot, None)
            self.gear.rare_tried.discard(slot)

    def _swap_seed(self, index: int | None) -> dict:
        """(SYNERGY3) The trial group `index` put on weapon set 2 alone, holding the CHEAPEST affordable item each opened
        set-2 slot takes (non-unique first), so the skill can be used and its press rate chosen. (Probe POE2T11158: the
        gear search filled set 2 BEFORE the press round, when the skill had no rate and 0 uses, so no weapon raised the
        score and set 2 stayed empty.) Returns {slot: the item it holds}."""
        if index is not None:
            self.build.set_group(index=index, set1=False, set2=True)
        for slot in SWAP_SLOTS:
            if slot not in self.gear.slots:
                continue
            options = sorted(self.gear.candidates(slot), key=lambda o: (o.unique, o.price or 0.0, o.name))
            if options:
                self.gear.put(slot, options[0])
        return self._swap_held()

    def _swap_upgrade(self, deadline: float) -> dict:
        """(SYNERGY3) Set 2's hands chosen by the gear search on the whole build's score once the skill's rate is chosen
        (Gear.gear_round, those slots only: a full slot round, its price weighed by the budget). Returns the held items."""
        self.gear.gear_round(deadline, full=True, only=[s for s in SWAP_SLOTS if s in self.gear.slots])
        return self._swap_held()

    def _swap_held(self) -> dict:
        return {slot: self.build.equipped.get(slot) for slot in SWAP_SLOTS if self.build.equipped.get(slot) is not None}

    def _swap_put(self, index: int | None, items: dict) -> None:
        """(SYNERGY3) The group back on set 2 alone with set 2's chosen hands (after a restore dropped them)."""
        if index is not None:
            self.build.set_group(index=index, set1=False, set2=True)
        for slot, option in items.items():
            self.gear.put(slot, option)

    def _usable_group(self, index: int | None) -> bool:
        """(SYNERGY2) Whether PoB gives the group's skill a use speed in this build (useRates speed > 0, as press_candidates
        asks): a skill the build's weapon can't use has none."""
        if index is None:
            return False
        rows = self.build.call("useRates", indices=[index])["rates"]
        return any(number(r.get("speed")) > 0 for r in rows)

    def payoff_candidates(self, deadline: float, skip: set[str] = frozenset()) -> list[str]:
        """(SYNERGY2, SETUP_PAYOFF; THE USER, 2 Dec ~20:10) Side skills that PAY OFF a state the main skill's group builds
        (complements.main_builds / payoff_relevance: game data), COMPLEMENT_RANK of them read through our models as the
        complement ranking reads a setup (_read_ranked: pressed at COMPLEMENT_RANK_RATES beside the main, the whole build
        settled), highest score first. Bare in the ranking (no state supports: the main builds the state); the trial gives
        it its supports by score. `skip`: names the caller trials anyway. Rows in self.payoff_rows, each with the consume
        stats the models don't end (complements.unmodelled_consumes) on the candidate's gem."""
        build = self.build
        self.payoff_rows = []
        main = build.main_group()
        found = self._side_pool()
        if main is None or not found or not found[0] or clock.now() > deadline:
            return []
        pool = found[0]
        known = self.ctx.any_gems
        main_gems = [known[g["name"]] for g in main["gems"] if g.get("enabled", True) and g["name"] in known]
        built = complements.main_builds(main_gems)
        self.payoff_built = {s: why for s, (_, why) in built.items()}
        relevant = [r for r in complements.payoff_relevance(pool, built) if r.name not in skip]
        if not relevant:
            return []
        own = self._own_full_dps([r.name for r in relevant])
        relevant = complements.model_order(relevant, own, set(built), len(relevant))  # (_read_ranked reads COMPLEMENT_RANK usable)
        self.payoff_states = {}
        ranked = self._read_ranked(relevant, own, deadline, self.payoff_rows, self.payoff_states, state_supports=False)
        for row in self.payoff_rows:
            row["unmodelled"] = complements.unmodelled_consumes(complements.effect_stat_ids(
                (known.get(row["name"]) or {}).get("grantedEffectId")))
        return ranked

    def _unmodelled_in(self, gem_names, held: dict[str, float] | None = None) -> dict[str, str]:
        """(SYNERGY2) {stat id: state} of the consumes our models don't end, on any of these gems (actives and supports);
        with `held` ({state: share of the fight}, complements.filled) only those of a state the build holds (> 0)."""
        known = self.ctx.any_gems
        out: dict[str, str] = {}
        for name in gem_names:
            out.update(complements.unmodelled_consumes(complements.effect_stat_ids((known.get(name) or {}).get(
                "grantedEffectId"))))
        if held is not None:
            out = {k: v for k, v in out.items() if (held.get(v) or 0.0) > 0.0}
        return out

    def _complement_group(self, name: str, level: int, states, label: str = COMPLEMENT_LABEL) -> dict:
        """(SYNERGY1, probe POE2T11108) Add a complement candidate as a pressed Full DPS group WITH the supports that build
        the states it is there for (complements.builds on each support PoB lets the group take, Gems.candidates: allowed,
        priced, copy limits; EXPLICIT builders first, by name; up to SUPPORT_SLOTS). Why: a bare Leap Slam beside a
        Boneshatter main lowered the build at every press rate (score 7.6117 -> 7.6044 .. 7.5237), while the same Leap
        Slam with its 2b75d supports (Stun II among them) raised it to 7.7550 at 0.5/s (Full DPS +13.7%, the boss Heavy
        Stunned 0.4% -> 5.3% of the fight). Other supports (damage, speed) are the supports round's to choose. Returns
        the group as set_group gives it."""
        build = self.build
        gem = {"name": name, "level": level, "quality": GEM_QUALITY}
        added = build.set_group(gems=[gem], label=label, fullDPS=True)
        index = (added or {}).get("index")
        if index is None or not states:
            return added
        picks = []
        for support in self.gems.candidates(index, build.groups()):
            gem_data = self.ctx.gems.get(support) or {}
            got = complements.builds(gem_data, set(states)) if gem_data else {}
            if got:
                picks.append((-max(w for w, _ in got.values()), -(gem_data.get("tier") or 0), support))
        # (POE2T11109 put Stun I + Stun II and Brink I + Brink II in one group: "Support Gems from the same Category cannot
        # be socketed into the same skill simultaneously" (KeywordPopups; Gems.families): one per category, its highest
        # tier first)
        names, taken = [], set()
        for _, _, support in sorted(picks):
            families = self.gems.families(support)
            if families & taken or len(names) >= SUPPORT_SLOTS:
                continue
            names.append(support)
            taken |= families
        if not names:
            return added
        level_of = {n: self.gems.usable_level(n) or GEM_LEVEL for n in names}
        return build.set_group(index=index, gems=[gem] + [{"name": n, "level": level_of[n], "quality": 0}
                                                         for n in names], label=label, fullDPS=True)

    def _complement_supports(self, index: int | None, deadline: float) -> tuple[int, list[dict] | None]:
        """(SYNERGY2, COMPLEMENT_SUPPORTS) The trial group `index`'s supports improved by the build's real score:
        Gems.supports_round on it (a full sweep, then weakest-slot rounds; PoB's support rules, the request's bans and
        budget, one support per category; each change committed, the build resolved and kept only if it scores higher),
        COMPLEMENT_SUPPORT_ROUNDS changes at most. The group is a trial's: the supports round's memory for its index
        (shortlist, failed moves, lost families) is cleared before and after, so nothing it learnt leaks to a later group
        at that index. Returns (changes kept, the group's gems after them; None when none was kept)."""
        if not COMPLEMENT_SUPPORTS or index is None:
            return 0, None
        gems = self.gems

        def forget():
            gems.granted_shortlists.pop(index, None)
            gems.failed.pop(index, None)
            getattr(gems, "lost", {}).pop(index, None)

        forget()
        changes, sweep = 0, True
        try:
            for _ in range(COMPLEMENT_SUPPORT_ROUNDS):
                if clock.now() > deadline or not gems.supports_round(full_sweep=sweep, granted=index):
                    break
                changes, sweep = changes + 1, False
        finally:
            forget()
        if not changes:
            return 0, None
        group = next((g for g in self.build.groups() if g["index"] == index), None)
        if group is None:
            return changes, None
        return changes, [{k: g[k] for k in ("name", "level", "quality") if g.get(k) is not None} for g in group["gems"]]

    def _press_from(self, name: str, pre: dict) -> None:
        """(SYNERGY2, probe POE2T11134) The press round's chosen rate for `name`, pressed again from `pre` (the state before
        the press round), as the rankings read every rate: from one start. Why: the models can settle into two answers at
        the same rate depending on where they start; press_round re-presses its pick from its LAST trial's state (2/s),
        and on 2b75d with Armour Breaker as main, Sunder at 0.5/s read Fully Broken 88% / 433,937 Full DPS from below but
        0% / 280,108 from 2/s (score -6.563 vs -7.007). A path-dependent settle is the models' / press_round's to fix
        (reported); here the trial reads from the same start as the ranking."""
        build = self.build
        rate = press_choices(build).get(name, 0.0)
        build.restore(pre)
        if PRESS_ROWS_KEPT:
            self._keep_rows([name])
        self._press(name, rate)
        self.upkeep_round()  # (as press_round ends: the kept-up side skills' casts after the chosen rate)
        # (SYNERGY4, RANKED_REPLAY; probe POE2T11167: beside a Boneshatter main the ranking read Armour Breaker at 1/s as
        # Full DPS 326,486 -> 414,057, score +0.25, while the press round, walking its rates up from 0, chose 0 presses:
        # the low answer of a path-dependent settle) The ranking's best rate is read from `pre` too; the higher kept.
        ranked = (getattr(self, "ranked_rates", None) or {}).get(name)
        if not RANKED_REPLAY or ranked is None or abs(ranked - rate) < 1e-9:
            return
        chosen, kept = build.score, build.snapshot()
        build.restore(pre)
        if PRESS_ROWS_KEPT:
            self._keep_rows([name])
        self._press(name, ranked)
        self.upkeep_round()
        self.ranked_replays = {**(getattr(self, "ranked_replays", None) or {}),
                               name: {"press_round": rate, "score": chosen, "ranked": ranked, "ranked_score": build.score}}
        if build.score > chosen + EPSILON:
            return
        build.restore(kept)

    def _pressed_for_supports(self, name: str, index: int | None) -> bool:
        """(SYNERGY4, SUPPORTS_PRESSED; probe POE2T11172) A trial skill the press round left UNUSED (0 uses a second) is
        pressed at its ranking's rate (else CHAIN_GRID's middle rate) before its supports round, so its supports are chosen
        for the skill as it would be played, not for a group nobody presses. Why: beside a Boneshatter main, Armour
        Breaker's supports round at 0 presses dropped Armour Break III and took Culling Strike I (a 0-press group's Cull
        moves Full DPS: the gap MECH132's f93595e6 closes), after which no rate could Fully Break the boss: its ranking had
        read +27% Full DPS at 1/s. The rate is chosen again after the supports round (the caller). True if pressed."""
        if not SUPPORTS_PRESSED or index is None or self._side_use(name, index)[0] > 0:
            return False
        rate = (getattr(self, "ranked_rates", None) or {}).get(name) or CHAIN_GRID[len(CHAIN_GRID) // 2]
        self._press(name, rate)
        self.supports_pressed = {**(getattr(self, "supports_pressed", None) or {}), name: rate}
        return True

    def _keep_rows(self, names) -> None:
        """(SYNERGY4; probes POE2T11171 / 11173 / 11175) Re-register the press rows of `names` after a restore: Build.restore
        puts back the search's scoring state, press_rows included, and a trial's `pre` is taken BEFORE the press round
        registers the new skill's row, so a rate pressed again from `pre` (_press_from, _press_pair_from, the chain's
        grid) was dropped by press_sync for a skill with no row: Armour Breaker read the same score at 0.5, 1 and 2 a
        second beside Leap Slam (and Boneshatter beside Resonating Shield), as if never pressed."""
        found = self.press_candidates()
        rows = {n: {**self.press_rows.get(n, {}), "row": found[n]} for n in names if n in found}
        if rows:
            self.press_rows = {**self.press_rows, **rows}

    def _side_use(self, name: str, index: int | None) -> tuple[float, str]:
        """(SYNERGY1) (uses a second, how) of a side group as the models count it (models.press_use_rate: its cooldown,
        its duration, else the press round's chosen rate), for the step's rows: press_choices alone reads 0 for a cooldown
        skill used on its cooldown."""
        if index is None:
            return 0.0, "no group"
        rows = self.build.call("useRates", indices=[index])["rates"]
        if not rows:
            return 0.0, "no useRates row"
        uses, how, _ = press_use_rate(rows[0], press_choices(self.build).get(name))
        return uses, how

    def chain_candidates(self, deadline: float, firsts: list[tuple[str, str, dict]]) -> list[dict]:
        """(SYNERGY4, SETUP_CHAIN) The two-step setups to trial, in order: for each first-step candidate in `firsts` ((name,
        label, states) in the rankings' score order; CHAIN_FIRST of those that qualify), the states its OWN gem reads
        explicitly (complements.payoff_reads: its stat ids / skill types name the state) that it doesn't build itself and
        the build doesn't hold all fight (complements.filled < FULL_FILL: unpublished counts as open); then the pool's
        builders of those states (complements.relevance), EXPLICIT builders only when any exist, ordered by
        complements.model_order (PoB's own what-if Full DPS breaking ties). Relevance from the game data only: no settle
        here. Each pair: {first, first_label, first_states, open, second, second_states, relevance}; the trial loop takes
        CHAIN_SECOND usable ones a first step and CHAIN_TRIALS in all, so a few spares are listed."""
        found = self._side_pool()
        if not found or not found[0] or clock.now() > deadline:
            return []
        pool = found[0]
        known = self.ctx.any_gems
        full = complements.filled(self.build)
        pairs: list[dict] = []
        qualified = 0
        for name, label, states in firsts:
            if qualified >= CHAIN_FIRST:
                break
            gem = known.get(name) or {}
            reads = {s: why for s, (w, why) in complements.payoff_reads(gem).items() if w == complements.EXPLICIT}
            own = complements.builds(gem, set(reads))
            open_ = {s: why for s, why in reads.items() if s not in own and full.get(s, 0.0) < complements.FULL_FILL}
            if _CHAIN_ONLY_IF_NO_SINGLE and states:
                # (GEMR24, STARVED_CHAINS: POE2T31373's 60 s arm tried Rending Dash + Perforate for Eviscerate's Frenzy:
                # Rending Dash reads Bleed, but its Frenzy doesn't wait on it) in the starved step a first step chains
                # only through a state its MAKING stat reads: Engage's consume_parry_debuff_on_hit_to_gain_X_frenzy_charges
                # makes the starved Frenzy Charges and reads Parried, so a Parried maker is its second step
                made_by = " ".join(str(why) for _, why in states.values())
                gates = {x.name: x for x in complements.STATES}
                open_ = {s: why for s, why in open_.items()
                         if s in gates and gates[s].read_stats and re.search(gates[s].read_stats, made_by, re.I)}
            if not open_:
                continue
            relevant = complements.relevance({n: g for n, g in pool.items() if n != name}, open_, full)
            explicit = [r for r in relevant if any(w == complements.EXPLICIT for w, _ in r.states.values())]
            relevant = explicit or relevant
            if not relevant:
                continue
            qualified += 1
            dps = self._own_full_dps([r.name for r in relevant])
            for rel in complements.model_order(relevant, dps, set(open_), CHAIN_SECOND * 3):
                pairs.append({"first": name, "first_label": label, "first_states": states,
                              "open": {s: f"{name} reads it ({why}); the build holds it "
                                          f"{full.get(s, 0.0):.1%} of the fight" for s, why in open_.items()},
                              "second": rel.name, "second_states": dict(rel.states), "relevance": rel.score})
        return pairs

    def _group_gems(self, index: int | None) -> list[dict]:
        """(SYNERGY4) The group's gems as set_group takes them ([] if it isn't there)."""
        group = next((g for g in self.build.groups() if g["index"] == index), None) if index is not None else None
        return [{k: g[k] for k in ("name", "level", "quality") if g.get(k) is not None} for g in (group or {}).get("gems") or []]

    def _press_pair_from(self, names: set[str], pre: dict) -> None:
        """(SYNERGY4) _press_from for several skills at once: the press round's chosen rates, pressed again together from
        `pre` (the state before the press round), then the kept-up casts."""
        build = self.build
        rates = {n: press_choices(build).get(n, 0.0) for n in names}
        build.restore(pre)
        if PRESS_ROWS_KEPT:
            self._keep_rows(names)
        choices = press_choices(build)
        for n, rate in rates.items():
            if rate > 0:
                choices[n] = rate
            else:
                choices.pop(n, None)
        setattr(build.objective, PRESS_CHOICES, choices)
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        self.upkeep_round()

    def _chain_add(self, pair: dict, gems_first: list[dict] | None = None,
                   gems_second: list[dict] | None = None) -> tuple[int | None, int | None]:
        """(SYNERGY4) Both groups of a two-step setup added: the first as its ranking adds it (a complement with the
        supports that build its states, a payoff bare), the second with the supports that build the first one's open
        state (CHAIN_LABEL); or, given, the groups as a trial's supports round left them. (index, index)."""
        build, gems = self.build, self.gems
        first, second = pair["first"], pair["second"]
        if gems_first:
            one = build.set_group(gems=gems_first, label=pair["first_label"], fullDPS=True)
        elif pair["first_label"] == COMPLEMENT_LABEL:
            one = self._complement_group(first, gems.usable_level(first), pair["first_states"])
        else:
            one = build.set_group(gems=[{"name": first, "level": gems.usable_level(first), "quality": GEM_QUALITY}],
                                  label=pair["first_label"], fullDPS=True)
        if gems_second:
            two = build.set_group(gems=gems_second, label=CHAIN_LABEL, fullDPS=True)
        else:
            two = self._complement_group(second, gems.usable_level(second), pair["second_states"], label=CHAIN_LABEL)
        return (one or {}).get("index"), (two or {}).get("index")

    def _chain_press(self, names: set[str], deadline: float) -> None:
        """(SYNERGY4) Settle, then both rates by the press round from one start (_press_pair_from); and (CHAIN_JOINT) a
        JOINT grid read DIRECTLY from that start: every pair of rates in CHAIN_GRID for the pressable ones of `names`
        (plus each one's ranking rate, where it read one), each set together from the start and settled (as the rankings
        read a rate: no walk); the highest of those and the plain press round is kept. Why (probes POE2T11166 / 11171,
        2b75d with Boneshatter as main): the press round picks one skill's rate at a time, walking its rates up from the
        state the last trial left, and for Armour Breaker it settled into the low answer (0 presses, the boss never Fully
        Broken) from every start it walked from, while the ranking's direct read at 1/s found +27% Full DPS.
        self.chain_press_how says which won and its rates."""
        build = self.build
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        pre = build.snapshot()
        self.press_round(deadline, only=names)
        self._press_pair_from(names, pre)
        plain = build.score
        self.chain_press_how = {"plain": plain, "plain_rates": {n: press_choices(build).get(n, 0.0) for n in names}}
        if not CHAIN_JOINT or clock.now() > deadline:
            return
        found = self.press_candidates()
        seeded = sorted(n for n in names if n in found)
        if not seeded:
            return
        kept = build.snapshot()
        ranked = getattr(self, "ranked_rates", None) or {}
        grids = [sorted({*CHAIN_GRID, *([ranked[n]] if n in ranked else [])}) for n in seeded]
        self.press_rows = {**self.press_rows, **{n: {**self.press_rows.get(n, {}), "row": found[n]} for n in seeded}}
        best: tuple[float, tuple] | None = None
        reads = {}
        for rates in itertools.product(*grids):
            if clock.now() > deadline:
                break
            build.restore(pre)
            self._keep_rows(seeded)
            choices = press_choices(build)
            for n, rate in zip(seeded, rates):
                choices[n] = rate
            setattr(build.objective, PRESS_CHOICES, choices)
            self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
            reads[rates] = build.score
            if best is None or build.score > best[0] + EPSILON:
                best = (build.score, rates)
        self.chain_press_how.update({"joint": {"/".join(f"{n} {r:g}" for n, r in zip(seeded, k)): v
                                               for k, v in reads.items()}})
        if best is None or best[0] <= plain + EPSILON:
            self.chain_press_how["kept"] = "plain"
            build.restore(kept)
            return
        build.restore(pre)
        self._keep_rows(seeded)
        choices = press_choices(build)
        for n, rate in zip(seeded, best[1]):
            choices[n] = rate
        setattr(build.objective, PRESS_CHOICES, choices)
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        self.upkeep_round()
        self.chain_press_how.update({"kept": "joint", "rates": dict(zip(seeded, best[1])), "score": build.score})
        if build.score <= plain + EPSILON:  # (the re-read must hold it)
            self.chain_press_how["kept"] = "plain (the joint re-read fell back)"
            build.restore(kept)

    def _chain_trial(self, pair: dict, deadline: float, snap: dict) -> tuple[dict, tuple | None]:
        """(SYNERGY4, SETUP_CHAIN) One two-step setup trialled for real from `snap`: both groups added (_chain_add), both
        usable with set 1 (PoB gives each a use speed) and within the button cap, both rates chosen by the press round from
        the main's time, each group's other supports by the build's real score (_complement_supports), and, if those
        changed, read again added whole from `snap` (as COMPLEMENT_REREAD reads a single trial). (row, (score, pair,
        first's gems, second's gems) or None when it can't be kept). Leaves the build in the trial's state."""
        build, gems = self.build, self.gems
        started, evals = clock.now(), build.evals
        first, second = pair["first"], pair["second"]
        names = {first, second}
        row = {"first": first, "first_ranking": pair["first_label"], "second": second, "open": pair["open"],
               "second_builds": {s: why for s, (_, why) in pair["second_states"].items()}, "relevance": pair["relevance"]}

        def done(why: str | None = None) -> tuple[dict, None]:
            row.update({"seconds": round(clock.now() - started, 1), "evaluations": build.evals - evals})
            if why:
                row["skipped"] = why
            return row, None
        if gems.usable_level(first) is None or gems.usable_level(second) is None:
            return done("no usable gem level")
        # (probe POE2T11166: two groups added to a build with one slot left read -21.8 against -6.9, the over-limit
        # penalty, not the pair: a pair needs two free skill groups)
        used, limit = len([g for g in build.groups() if not g.get("fromItem")]), gem_group_limit(build)
        if used + 2 > limit:
            return done(f"no room for two skill groups ({used} of {limit} used)")
        one, two = self._chain_add(pair)
        if one is None or two is None:
            return done("no skill slot for both groups")
        if not (self._usable_group(one) and self._usable_group(two)):
            return done("PoB gives one of them no use speed in this build (its weapon / its requirements)")
        cap = self.ctx.request.max_buttons
        if cap is not None and len(gems.buttons()) > cap:
            return done(f"over the request's button cap ({cap})")
        self._chain_press(names, deadline)
        changed = 0
        forced = False
        for name_, index in ((first, one), (second, two)):
            forced = self._pressed_for_supports(name_, index) or forced
            got, _ = self._complement_supports(index, deadline)
            changed += got
        if changed or forced:
            if COMPLEMENT_REREAD:
                final = (self._group_gems(one), self._group_gems(two))
                build.restore(snap)
                one, two = self._chain_add(pair, *final)
            self._chain_press(names, deadline)
        gems_first, gems_second = self._group_gems(one), self._group_gems(two)
        uses = {first: self._side_use(first, one), second: self._side_use(second, two)}
        unmodelled = self._unmodelled_in([g["name"] for g in gems_first + gems_second], held=complements.filled(build))
        row.update({"gems": {first: [g["name"] for g in gems_first], second: [g["name"] for g in gems_second]},
                    "score": build.score, "dps": build.objective.dps(build.stats),
                    "rates": {n: press_choices(build).get(n, 0.0) for n in names},
                    "uses": {n: u[0] for n, u in uses.items()}, "uses_how": {n: u[1] for n, u in uses.items()},
                    "support_changes": changed, "unmodelled": unmodelled, "filled": complements.filled(build),
                    "press_how": dict(getattr(self, "chain_press_how", None) or {})})
        row, _ = done()
        if unmodelled or not all(u[0] > 0 for u in uses.values()):
            return row, None
        return row, (build.score, pair, gems_first, gems_second)

    def _chain_round(self, deadline: float, before: float, snap: dict, bar: float) -> bool | None:
        """(SYNERGY4, SETUP_CHAIN) The two-step setups after the single trials, from the same snapshot: CHAIN_TRIALS of
        chain_candidates trialled (_chain_trial; at most CHAIN_SECOND usable ones a first step), the best kept only if it
        scores above `bar` (the start or the step's best single trial, whichever is higher) and still does re-applied.
        Rows in self.chain_rows. None: no pair kept (the build back at `snap`); True: a pair kept."""
        build = self.build
        self.chain_rows = []
        firsts: dict[str, tuple[float, str, dict]] = {}
        sources = ([(getattr(self, "complement_rows", []), COMPLEMENT_LABEL, getattr(self, "complement_states", {}))]
                   if COMPLEMENTS else []) + ([(getattr(self, "payoff_rows", []), PAYOFF_LABEL,
                                                getattr(self, "payoff_states", {}))] if SETUP_PAYOFF else [])
        for rows, label, states in sources:
            for r in rows:
                if r.get("ranked_score") is None or "skipped" in r:
                    continue
                if r["name"] not in firsts or r["ranked_score"] > firsts[r["name"]][0]:
                    firsts[r["name"]] = (r["ranked_score"], label, (states or {}).get(r["name"]) or {})
        order = [(n, label, st) for n, (_, label, st) in sorted(firsts.items(), key=lambda kv: (-kv[1][0], kv[0]))]
        pairs = self.chain_candidates(deadline, order)
        # (round-robin over the first steps: each first step's best builder before any first step's second, so one
        # well-ranked first step can't take every trial)
        place: dict[str, int] = {}
        for pair in pairs:
            pair["_place"] = place[pair["first"]] = place.get(pair["first"], -1) + 1
        firsts_order = {n: i for i, (n, _, _) in enumerate(order)}
        pairs.sort(key=lambda p: (p["_place"], firsts_order.get(p["first"], 99)))
        best = None
        tried: dict[str, int] = {}
        for pair in pairs:
            if clock.now() > deadline or sum(tried.values()) >= CHAIN_TRIALS:
                break
            if tried.get(pair["first"], 0) >= CHAIN_SECOND:
                continue
            row, got = self._chain_trial(pair, deadline, snap)
            self.chain_rows.append(row)
            build.restore(snap)
            if "skipped" in row:
                continue
            tried[pair["first"]] = tried.get(pair["first"], 0) + 1
            if got is not None and got[0] > bar + EPSILON and (best is None or got[0] > best[0]):
                best = got
        if best is None:
            return None
        _, pair, gems_first, gems_second = best
        self._chain_add(pair, gems_first, gems_second)
        self._chain_press({pair["first"], pair["second"]}, deadline)
        if build.score <= bar + EPSILON or build.score <= before + EPSILON:  # (the re-applied state must hold the gain)
            build.restore(snap)
            return None
        self.chain_kept = {"first": pair["first"], "second": pair["second"], "open": pair["open"],
                           "score": build.score, "dps": build.objective.dps(build.stats)}
        return True

    def complement_finish(self, deadline: float) -> bool:
        """(SYNERGY6, COMPLEMENTS_AT_FINISH) The complement, setup-payoff and setup-chain trials ONCE on the finished build
        (finalize_task, before its finishing passes), up to `deadline`: _side_press_trials with the three rankings on for
        this call only (the per-round switches are read where the trials run: _finish_rankings), SEARCH56's own-damage
        ranking (SIDE_PRESS) and set 2 (SWAP_COMPLEMENTS) as their own switches say. A trial cut by the deadline is put
        back from its snapshot, as in the rounds; the best kept only if the score rises (and holds re-applied). Its row
        (seconds, evaluations, what each trial read, what was kept) in self.complement_finish_row. True if kept."""
        self.complement_finish_row = {}
        if not COMPLEMENTS_AT_FINISH or clock.now() > deadline or self.build.main_group() is None:
            return False
        build = self.build
        started, evals, before = clock.now(), build.evals, build.score
        before_dps = build.objective.dps(build.stats)
        self.complement_rows, self.payoff_rows, self.side_press_rows, self.chain_rows = [], [], [], []
        self.chain_kept, self.ranked_fallback, self.side_phases = None, None, {}
        with _finish_rankings():
            kept = Search._side_press_trials(self, deadline)
        groups = {r["name"]: r for r in self.side_press_rows}
        self.complement_finish_row = {
            "kept": kept, "seconds": round(clock.now() - started, 1), "evaluations": build.evals - evals,
            "before_dps": before_dps, "dps": build.objective.dps(build.stats), "before": before, "score": build.score,
            "trials": [{k: r.get(k) for k in ("name", "ranking", "dps", "rate", "uses", "gems", "keep")}
                       for r in groups.values()],
            "chain_kept": self.chain_kept, "cut": clock.now() > deadline,
            # (SYNERGY7) where its time went, what each ranking read, and the ranked fallback's row
            "phases": dict(getattr(self, "side_phases", None) or {}),
            "ranked": [{k: r.get(k) for k in ("name", "ranked_dps", "ranked_rate", "uses", "skipped")}
                       for r in (self.complement_rows or []) + (self.payoff_rows or [])],
            "ranked_fallback": self.ranked_fallback}
        return kept

    def starved_reads(self) -> dict[str, str]:
        """(SYNERGY8, STARVED_SOURCES) {state: why} of the STARVED_STATES the NAMED main's group reads while the build
        misses the named main's involvement floor (Objective.involved_short) or deals nothing; {} otherwise (no main
        named, the main involved, or it reads no such resource)."""
        build = self.build
        main = build.main_group()
        if not STARVED_SOURCES or main is None or not Search.fed_main_name(self):
            return {}
        known = self.ctx.any_gems
        main_gems = [known[g["name"]] for g in main["gems"] if g.get("enabled", True) and g["name"] in known]
        # (the main's own gems first: game data only, no PoB call; most mains read no resource and stop here)
        reads = {s: why for s, why in complements.main_reads(main_gems).items() if s in STARVED_STATES}
        if not reads:
            return {}
        objective = build.objective
        stats = build.stats
        involved_short = getattr(objective, "involved_short", None)
        if objective.dps(stats) <= 0 or (involved_short is not None and involved_short(stats) > 0):
            return reads
        # (probe POE2T20402, bt7: 1.27 DPS with the involvement floor met, as the little that's dealt is the main's own
        # group's, so the check above passed a Raise Zombie with no corpse and no Power Charge) also starved: a state
        # no gem of the build makes (complements.builds, EXPLICIT: its stats or types name it) and, for a charge kind,
        # none reaching (build.charge_flow, the charge model's last round, which counts passives and items too)
        flow = getattr(build, "charge_flow", None) or {}
        gems = [known[g["name"]] for grp in build.groups() for g in grp.get("gems") or []
                if g.get("enabled", True) and g.get("name") in known]
        made = {s for gem in gems for s, (weight, _) in complements.builds(gem, set(reads)).items()
                if weight == complements.EXPLICIT}
        unmade = {}
        for state, why in reads.items():
            kind = state.removesuffix(" Charges") if state.endswith(" Charges") else None
            if state in made or (kind and number((flow.get(kind) or (0.0,))[0]) > 0):
                continue
            unmade[state] = why + " (no maker in the build)"
        return unmade

    def starved_finish(self, deadline: float) -> bool:
        """(SYNERGY8, STARVED_SOURCES) For a starved named main (starved_reads), the complement trials for its starved
        states alone (complement_only), up to `deadline`, the best kept only if the score rises (as every side trial).
        Its row in self.starved_row ({} when it didn't fire). True if a helper was kept."""
        self.starved_row = {}
        states = Search.starved_reads(self) if clock.now() <= deadline else {}
        if not states:
            return False
        build = self.build
        started, evals, before, before_dps = clock.now(), build.evals, build.score, build.objective.dps(build.stats)
        self.complement_rows, self.side_press_rows, self.chain_rows = [], [], []
        self.chain_kept, self.ranked_fallback, self.side_phases = None, None, {}
        persistent = Search.starved_persistent(self, states, deadline)
        kept = bool(persistent.get("kept"))
        rest = Search.starved_reads(self) if kept else states  # (what a kept maker still leaves starved)
        if rest and clock.now() <= deadline:
            self.complement_only = set(rest)
            try:
                with _starved_rankings():
                    kept = Search._side_press_trials(self, deadline) or kept
            finally:
                self.complement_only = None
        self.starved_row = {
            "states": states, "kept": kept, "persistent": persistent, "seconds": round(clock.now() - started, 1),
            "evaluations": build.evals - evals, "before_dps": before_dps, "dps": build.objective.dps(build.stats),
            "before": before, "score": build.score, "cut": clock.now() > deadline,
            "ranked": [{k: r.get(k) for k in ("name", "states", "ranked_dps", "ranked_rate", "uses", "skipped")}
                       for r in self.complement_rows or []],
            # (GEMR24, STARVED_CHAINS) the two-skill chains tried (none when a single feeder rose) and the one kept
            "chains": [{k: r.get(k) for k in ("first", "second", "open", "score", "dps", "uses", "skipped")}
                       for r in getattr(self, "chain_rows", None) or []],
            "chain_kept": getattr(self, "chain_kept", None)}
        return kept

    def waiting_supports(self) -> list[tuple[str, dict[str, str]]]:
        """(GEMR23, WAITING_SUPPORTS) [(support, {state: why})] for the supports on offer to the main group whose own
        game data reads a STARVED_STATES state that no gem of the build makes (complements.main_reads / builds,
        EXPLICIT; for a charge kind, none reaching by build.charge_flow): Calculated Traps and Planned Fuse wait for a
        Detonator. The supports step scores each x0 while no feeder is there, so it never keeps one on its own. A main
        the search picked counts the same as a named one."""
        build, gems = self.build, self.gems
        groups = build.groups()
        group = gems.supports_group(groups, False)
        if group is None:
            return []
        known = getattr(self.ctx, "any_gems", None) or self.ctx.gems
        held = {g["name"] for g in group["gems"]}
        stats = gems.usage_stats()
        out: list[tuple[str, dict[str, str]]] = []
        present = [known[g["name"]] for grp in groups for g in grp.get("gems") or []
                   if g.get("enabled", True) and g.get("name") in known]
        flow = getattr(build, "charge_flow", None) or {}
        for name in gems.candidates(group["index"], groups):
            gem = known.get(name)
            if name in held or not gem or not gem.get("support") or not gems.usable(name, stats):
                continue
            reads = {s: w for s, w in complements.main_reads([gem]).items() if s in STARVED_STATES}
            made = {s for g in present for s, (weight, _) in complements.builds(g, set(reads)).items()
                    if weight == complements.EXPLICIT}
            for state in list(reads):
                kind = state.removesuffix(" Charges") if state.endswith(" Charges") else None
                if state in made or (kind and number((flow.get(kind) or (0.0,))[0]) > 0):
                    del reads[state]
            if reads:
                out.append((name, reads))
        return out

    def waiting_support_finish(self, deadline: float) -> bool:
        """(GEMR23, WAITING_SUPPORTS; THE USER's complements rule, memory skill-synergy-complements) The joint "support
        + its feeder" trial: for up to WAITING_TRIALS waiting supports (waiting_supports), the support put into the
        main group (an empty socket, else the weakest replaceable slot) TOGETHER with its best feeder (the starved
        step's machinery: its persistent makers, then the complement ranking alone on its states), the pair scored on
        the whole build; the best pair kept only if the build scores above where it started, else everything goes back.
        Rows in self.waiting_rows. True if a pair was kept."""
        self.waiting_rows = []
        if not WAITING_SUPPORTS or clock.now() > deadline:
            return False
        build, gems = self.build, self.gems
        waiting = Search.waiting_supports(self)[:WAITING_TRIALS]
        if not waiting:
            return False
        start_score, start_dps, snap = build.score, build.objective.dps(build.stats), build.snapshot()
        start_names = {x["name"] for grp in build.groups() for x in grp.get("gems") or []}
        best: tuple[float, dict] | None = None
        for support, states in waiting:
            if clock.now() > deadline:
                break
            groups = build.groups()
            group = gems.supports_group(groups, False)
            if group is None:
                break
            index, names = group["index"], [g["name"] for g in group["gems"]]
            first = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(names))
            required = set(gems.required_supports or ())
            from builder.search import pins
            required |= pins.pinned_in(self.ctx, group)
            if len(names) - first < SUPPORT_SLOTS:
                slot = len(names) + 1
            else:
                replaceable = [i + 1 for i in range(first, len(names)) if names[i] not in required]
                if not replaceable:
                    break
                slot = gems.weakest_slot(index, replaceable)
            others = [n for i, n in enumerate(names[first:]) if i + first + 1 != slot]
            taken = set().union(*(gems.families(n) for n in others)) if others else set()
            freed = gems.gem_cost(names[slot - 1]) if slot <= len(names) else 0.0
            row = {"support": support, "states": sorted(states), "slot": slot}
            if gems.families(support) & taken or not gems.affordable(support, freed, gems.budget_left()):
                self.waiting_rows.append({**row, "skipped": "its family is taken or it isn't affordable"})
                continue
            from builder.pob.pool import Cancelled
            try:  # (AUDIT104 A67-419: a Cancelled mid-trial puts the build back before it goes up, so the
                # committed starved support never stays in place of the slot's old one)
                gems.commit(index, gems.with_move(names, (slot, support)), group)
                self.complement_rows, self.side_press_rows, self.chain_rows = [], [], []
                self.chain_kept, self.ranked_fallback, self.side_phases = None, None, {}
                persistent = Search.starved_persistent(self, states, deadline)
                self.complement_only = set(states)
                try:
                    with _starved_rankings():
                        Search._side_press_trials(self, deadline)
                finally:
                    self.complement_only = None
                feeders = [g["gems"][0]["name"] for g in build.groups()
                           if g.get("label") in (COMPLEMENT_LABEL, PERSISTENT_LABEL) and g["gems"]
                           and g["gems"][0]["name"] not in start_names]
                row.update(score=build.score, dps=build.objective.dps(build.stats), feeders=feeders,
                           persistent=persistent.get("kept"),
                           ranked=[{k: r.get(k) for k in ("name", "ranked_dps", "uses", "skipped")}
                                   for r in self.complement_rows or []])
                self.waiting_rows.append(row)
                if build.score > start_score + EPSILON and (best is None or build.score > best[0]):
                    best = (build.score, build.snapshot())
                build.restore(snap)
            except Cancelled:
                build.restore(best[1] if best else snap)
                raise
        for row in self.waiting_rows:
            row.update(start_score=start_score, start_dps=start_dps)
        if best is None:
            return False
        build.restore(best[1])
        return True

    def parry_gear_finish(self, deadline: float) -> bool:
        """(GEMR26, PARRY_GEAR_TRIAL) For a main still starved after the starved step (starved_reads) whose off hand
        (PARRY_SLOT) holds a Shield and whose build has no Parry: up to PARRY_GEAR_OPTIONS Parry-granting Shield bases
        (Context.granting_bases("Parry", "Shield"), ranked by the build's score with each put in), each put in, the
        press choice models.PARRY_PLAY set where this branch has it (mech-r1's 'parry anyway'), and the starved feeder
        trials (persistent, then the complement ranking on the starved states) run again; the best kept only if the
        build scores above where it started AND its DPS rises (the main fed, not a gear swap alone), else everything goes back. Rows in self.parry_gear_rows. True if kept."""
        self.parry_gear_rows = []
        gear = getattr(self, "gear", None)
        if not PARRY_GEAR_TRIAL or gear is None or clock.now() > deadline:
            return False
        states = Search.starved_reads(self)
        build = self.build
        held = (getattr(build, "equipped", None) or {}).get(PARRY_SLOT)
        if not states or held is None or str(getattr(held, "type", "")) != "Shield":
            return False
        names = {x.get("name") for g in build.groups() if g.get("enabled") is not False for x in g.get("gems") or []}
        if "Parry" in names:  # (the build already parries: the trial adds nothing)
            return False
        bases = set(self.ctx.granting_bases("Parry", "Shield"))
        if not bases or getattr(held, "base", None) in bases:
            return False
        options = [o for o in gear.options(PARRY_SLOT) if o.base in bases and not o.unique][:PARRY_GEAR_RANKED]
        if not options:
            return False
        from builder.pob.pool import Cancelled
        from builder.search import models
        play = getattr(models, "PARRY_PLAY", None)
        start_score, start_dps, snap = build.score, build.objective.dps(build.stats), build.snapshot()
        best: tuple[float, dict] | None = None
        try:
            ranked = []
            for option in options:
                if clock.now() > deadline:
                    break
                gear.put(PARRY_SLOT, option)
                ranked.append((build.score, option))
            build.restore(snap)
            for put_score, option in sorted(ranked, key=lambda r: -r[0])[:PARRY_GEAR_OPTIONS]:
                if clock.now() > deadline:
                    break
                gear.put(PARRY_SLOT, option)
                if play is not None:
                    setattr(build.objective, models.PRESS_CHOICES, {**press_choices(build), play: 1.0})  # (TRAIN186, A67-457: the raw read; the Mana fit runs once)
                self.complement_rows, self.side_press_rows, self.chain_rows = [], [], []
                self.chain_kept, self.ranked_fallback, self.side_phases = None, None, {}
                persistent = Search.starved_persistent(self, states, deadline)
                self.complement_only = set(states)
                try:
                    with _starved_rankings():
                        Search._side_press_trials(self, deadline)
                finally:
                    self.complement_only = None
                self.parry_gear_rows.append({
                    "base": option.base, "put_score": put_score, "score": build.score,
                    "dps": build.objective.dps(build.stats), "parry_play": play is not None,
                    "persistent": persistent.get("kept"),
                    "feeders": [g["gems"][0]["name"] for g in build.groups()
                                if g.get("label") in (COMPLEMENT_LABEL, PERSISTENT_LABEL) and g["gems"]],
                    "start_score": start_score, "start_dps": start_dps})
                # (POE2T32051: a buckler alone can raise the score by its defences with the main still at 0 DPS; the
                # trial is for the main's feed, so it keeps only a rise in DPS too, never a gear swap on its own)
                fed = build.objective.dps(build.stats) > start_dps + EPSILON
                if fed and build.score > start_score + EPSILON and (best is None or build.score > best[0]):
                    best = (build.score, build.snapshot())
                build.restore(snap)
        except Cancelled:
            build.restore(best[1] if best else snap)
            raise
        if best is None:
            return False
        build.restore(best[1])
        return True

    def fed_main_name(self) -> str | None:
        """(GEMR24, FREE_MAIN_FEEDERS) The main skill whose feed starved_reads checks: the request's named main, else
        (switch on) the setup's own main (Search.skeleton.main_skill); None when neither."""
        ctx = getattr(self, "ctx", None)  # (a stand-in search without one: no named main)
        named = getattr(getattr(ctx, "request", None), "main_skill", None)
        if named:  # (a stand-in request object only: the schema folds a real one into require.skills, MAINRULE2)
            return named
        if not FREE_MAIN_FEEDERS:
            return None
        return getattr(getattr(self, "skeleton", None), "main_skill", None) or None

    def reads_a_resource(self) -> bool:
        """(SYNERGY8, STARVED_EARLY) The request names a main skill (GEMR24: or, with FREE_MAIN_FEEDERS, the setup's own
        main) that reads one of STARVED_STATES (its gem's own game data, complements.main_reads; no PoB call)."""
        ctx = getattr(self, "ctx", None)
        named = Search.fed_main_name(self)
        gem = (getattr(ctx, "any_gems", None) or {}).get(named) if named else None
        return bool(gem) and any(s in STARVED_STATES for s in complements.main_reads([gem]))

    def starved_round(self, deadline: float) -> bool:
        """(SYNERGY8, STARVED_EARLY) The search's "starved makers" step: for a starved named main (starved_reads), its
        persistent makers (starved_persistent), the best kept only if the score rises. Rows in self.starved_rounds. True
        if one was kept."""
        states = Search.starved_reads(self) if clock.now() <= deadline else {}
        if not states:
            return False
        row = Search.starved_persistent(self, states, deadline)
        if row:
            rounds = getattr(self, "starved_rounds", None)
            if rounds is None:
                rounds = self.starved_rounds = []
            rounds.append({"states": sorted(states), **row})
        return bool(row.get("kept"))

    def starved_persistent(self, states: dict[str, str], deadline: float) -> dict:
        """(SYNERGY8; probe POE2T20404, bt7: Sacrifice, which makes the build's Undead Reviving minions stand in for
        corpses, took the Raise Zombie main from 1.27 to 21.0 Full DPS, on offer and in Spirit, yet the build had none) The
        persistent skills that make a starved state (complements.builds, EXPLICIT: by stats or by name), not in the build,
        offered (allowed, affordable, usable, a group slot and Spirit left), each scored added for real
        (Gems.trial_new_group); the best kept only if the score rises and the request's spare Spirit floor still holds.
        {tried: {name: score}, kept: name or None} ({} when none is on offer)."""
        build, gems = self.build, self.gems
        groups = build.groups()
        if (len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(build) or not build.stats.get("Spirit")
                or clock.now() > deadline):
            return {}
        present = {g["name"] for grp in groups for g in grp["gems"]}
        left, known, fit = gems.budget_left(), self.ctx.any_gems, {}
        names = [n for n in self.ctx.persistent_candidates
                 if n not in present and n in known and gems.allowed(n) and gems.affordable(n, 0.0, left)
                 and gems.usable(n) and gems.weapon_fits(n, fit)  # (MISSING11 U167)
                 and any(w == complements.EXPLICIT for w, _ in complements.builds(known[n], set(states)).values())]
        pairs = Search._starved_corpse_pairs(self, states, present, left)
        if not names and not pairs:
            return {}
        before, tried = build.score, {}
        floor = max(0, self.ctx.request.floors.spare_spirit or 0)
        for name in names:
            if clock.now() > deadline:
                break
            tried[name] = gems.trial_new_group(name)
        for pair in pairs:  # (SEARCH72's own real trial; a pair under the spare Spirit floor isn't offered)
            if clock.now() > deadline:
                break
            score, spirit = gems.trial_corpse_pair(*pair)
            if spirit is not None and number(spirit) >= floor:
                tried[" + ".join(pair)] = score
        best = max(tried, key=tried.get, default=None)
        if best is None or tried[best] <= before + EPSILON:
            return {"tried": tried, "kept": None}
        snap = build.snapshot()
        if " + " in best:
            kept = gems.commit_corpse_pair(tuple(best.split(" + ")), before, snap)
            return {"tried": tried, "kept": best if kept else None}
        build.set_group(gems=gems.persistent_gem(best), label=PERSISTENT_LABEL)
        if gems.resolve is not None:
            gems.resolve()
        if build.score <= before + EPSILON or number(build.stats.get("SpiritUnreserved")) < floor:
            build.restore(snap)
            return {"tried": tried, "kept": None, "why": "below the spare Spirit floor or no gain once kept"}
        return {"tried": tried, "kept": best}

    def _starved_corpse_pairs(self, states: dict[str, str], present: set[str], left: float) -> list[tuple[str, str]]:
        """(SYNERGY8; queue run POE2T20409, bt7 on 8977ab6e1: the search built no Undead Reviving minion, so Sacrifice
        alone made no corpse and the step kept nothing, Raise Zombie 0 zombies, the build carried by Guided Meteor) For a
        starved Corpse state, SEARCH72's pair (Gems.corpse_pair_option: Sacrifice + a persistent undead minion, useless
        apart) as candidates, which that option never offers a Raise Zombie main (models.CORPSE_OPTIONAL: it can use a
        Power Charge instead; here none reaches it either). The same filter: Sacrifice not in the build and no corpse
        supply (corpse_offered), two groups' room, each offered and usable; the minions in what-if Full DPS order,
        gems.CORPSE_PAIR_TRIALS of them. [] otherwise."""
        build, gems = self.build, self.gems
        from builder.search.models import SACRIFICE as sacrifice
        if ("Corpse" not in states or sacrifice in present or gems.corpse_offered(present)
                or len([g for g in build.groups() if not g["fromItem"]]) + 2 > gem_group_limit(build)):
            return []
        usage = gems.usage_stats()
        if not (gems._offered(sacrifice, left, usage) and gems.usable_level(sacrifice)):
            return []
        minions = [n for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                   and {"CreatesUndeadMinion", "Persistent"} <= set(gem.get("skillTypes") or ())
                   and gems._offered(n, left, usage) and gems.usable_level(n)]
        if len(minions) > gems_module.CORPSE_PAIR_TRIALS:
            scored = build.gem_deltas([{"newGroup": [n], "level": gems.usable_level(n), "quality": GEM_QUALITY}
                                       for n in minions], skip_ehp=True)
            minions = [n for _, n in sorted(zip([sc for sc, _ in scored], minions),
                                            reverse=True)[:gems_module.CORPSE_PAIR_TRIALS]]
        return [(sacrifice, n) for n in minions]

    def side_press_round(self, deadline: float) -> bool:
        """The side presses step: the set-2 boost trials (SYNERGY3, SWAP_COMPLEMENTS: swap_boost_round), then the side
        press / complement / payoff trials (_side_press_trials). True if either raised the score."""
        boosted = Search.swap_boost_round(self, deadline) if SWAP_COMPLEMENTS else False
        return Search._side_press_trials(self, deadline) or boosted

    def _debuff_kind(self, group: dict) -> str | None:
        """(SYNERGY3) The debuff a side group's skill applies that a set-2 weapon can boost (SWAP_BOOST_LINES' keys), or
        None: a cast curse (AppliesCurse), a Mark, an EXPLICIT Exposure / Armour Break builder (complements.builds)."""
        if (group.get("main") or group.get("fromItem") or not group.get("enabled", True) or not group.get("gems")
                or group["gems"][0].get("support")):
            return None
        gem = self.ctx.gems.get(group["gems"][0]["name"]) or {}
        types = set(gem.get("skillTypes") or ())
        if not gem or "Persistent" in types or "Meta" in types:
            return None
        if "AppliesCurse" in types:
            return "Curse"
        if "Mark" in types:
            return "Mark"
        built = complements.builds(gem, {"Exposure", "Armour Break"})
        return next((s for s in ("Exposure", "Armour Break") if (built.get(s) or (0,))[0] == complements.EXPLICIT), None)

    def _boost_relevance(self, kind: str, hands: tuple, skill_types=()) -> tuple[int, list[str]]:
        """(SYNERGY3) How much a set-2 setup can boost `kind`, from the game's data: the affix groups its hands' bases can
        roll whose lines name it, plus the item options (implicits, uniques) of those types whose text names it.
        `skill_types` (the debuff skill's own types): a "+N to Level of all <words> Skills" line counts too where every word
        is one of them (probe POE2T11162: no caster weapon rolls a curse line, "Curse Magnitudes" spawns on belts /
        jewellery (PoB ModItem weightKey), so Elemental Weakness screened 0 on every setup while wands / sceptres / staves
        roll "+(3-6) to Level of all Cold / Fire / Lightning Spell Skills", which raise the curse's level and its effect).
        (count, a few example lines)."""
        own = {str(x).lower() for x in skill_types}
        named = re.compile(SWAP_BOOST_LINES[kind], re.I)
        level = re.compile(r"level of all ([a-z ]+?) skills", re.I)

        class rule:  # (one test for both: the debuff's own lines, or a level line for the skill's types)
            @staticmethod
            def search(line: str) -> bool:
                if named.search(line):
                    return True
                found = level.search(line)
                return bool(found and own and all(w in own for w in found.group(1).lower().split()))
        weapon, sub, offhand = hands
        groups, examples = set(), []
        for kind_type in (weapon, offhand):
            if not kind_type:
                continue
            options = [o for o in self.ctx.item_options.get(kind_type, [])
                       if kind_type != weapon or sub is None or (o.sub_type or "") == sub]
            for base in sorted({o.base for o in options if not o.unique}):
                try:
                    pool = self.gear.pools.pool(base)
                except KeyError:
                    continue
                for affix in pool:
                    if any(rule.search(line) for line in affix.lines) and affix.group not in groups:
                        groups.add(affix.group)
                        examples.append(affix.lines[0])
            for option in options:
                hit = next((line for line in (option.raw or "").splitlines() if rule.search(line)), None)
                if hit and (option.name, hit) not in groups:
                    groups.add((option.name, hit))
                    examples.append(f"{option.name}: {hit.strip()}")
        return len(groups), examples[:4]

    def swap_boost_round(self, deadline: float) -> bool:
        """(SYNERGY3, SWAP_COMPLEMENTS; SWAP_BOOST_TYPES' note) Move a debuff group the build holds to weapon set 2 with a
        weapon chosen to boost it: setups ranked by relevance (_boost_relevance), at most SWAP_BOOST_TYPES trialled for
        real from one snapshot, the best kept if the build scores higher. Rows (with seconds and evaluations) in
        self.swap_boost_rows. True if kept."""
        build = self.build
        self.swap_boost_rows = []
        if (self.skeleton.swap or WeaponSwap(self.ctx.request.weapon_swap) == WeaponSwap.NEVER
                or clock.now() > deadline):
            return False
        plans = []  # (relevance, group index, skill, kind, hands, examples)
        self.swap_boost_screen = {}  # (every setup screened: its relevance, or why it wasn't)
        for group in build.groups():
            kind = self._debuff_kind(group)
            if kind is None:
                continue
            name = group["gems"][0]["name"]
            screen = self.swap_boost_screen.setdefault(name, {"debuff": kind})
            try:
                archetypes, problems = weapon_archetypes(self.ctx, name, swap=True)
            except (KeyError, ValueError) as error:
                screen["error"] = f"{type(error).__name__}: {error}"
                continue
            if problems:
                screen["problems"] = problems
            gem = self.ctx.gems.get(name) or {}
            for hands in sorted({tuple(a) for a in archetypes if a[0]}, key=lambda h: tuple(x or "" for x in h)):
                label = "/".join(h for h in hands if h)
                if not usable_with(gem, hands[0], offhand_types(self.ctx, hands[0], hands[2])):
                    screen[label] = "not usable"
                    continue
                score, examples = self._boost_relevance(kind, hands, gem.get("skillTypes") or ())
                screen[label] = score
                if score > 0:
                    plans.append((score, group["index"], name, kind, hands, examples))
        plans.sort(key=lambda p: (-p[0], p[2], tuple(h or "" for h in p[4])))
        before, snap = build.score, build.snapshot()
        before_dps = build.objective.dps(build.stats)  # (SYNERGY6: THE USER's +3% set-2 bar reads Full DPS)
        best = None
        for relevance, index, name, kind, hands, examples in plans[:SWAP_BOOST_TYPES]:
            if clock.now() > deadline:
                break
            started, evals = clock.now(), build.evals
            self._swap_open(hands)
            self._swap_seed(index)
            items = self._swap_upgrade(deadline)
            self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
            score = build.score
            dps = build.objective.dps(build.stats)
            keep, why = complements.set2_keep(score, before, dps, before_dps, EPSILON)  # (SYNERGY6: SET2_KEEP_BAR)
            self.swap_boost_rows.append({
                "group": name, "debuff": kind, "hands": "/".join(h for h in hands if h), "relevance": relevance,
                "lines": examples, "items": {s: getattr(o, "name", None) for s, o in items.items()},
                "score": score, "before": before, "dps": dps, "before_dps": before_dps, "keep": why,
                "seconds": round(clock.now() - started, 1), "evaluations": build.evals - evals})
            if keep and (best is None or score > best[0]):
                best = (score, index, name, hands, items)
            build.restore(snap)
            self._swap_close()
        if best is None:
            return False
        _, index, name, hands, items = best
        self._swap_open(hands)
        self._swap_put(index, items)
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        keep, why = complements.set2_keep(build.score, before, build.objective.dps(build.stats), before_dps, EPSILON)
        self.swap_boost_kept = why  # (SYNERGY6: the re-applied state must clear THE USER's +3% bar too)
        if not keep:
            build.restore(snap)
            self._swap_close()
            return False
        self._swap_kept(name, hands, items)
        return True

    def _side_press_trials(self, deadline: float) -> bool:
        """(SEARCH56, SIDE_PRESS; SYNERGY1, COMPLEMENTS) Add the best side skill as a Full DPS group of its own, pressed at
        the rate the press round picks for it. One step, two rankings: SIDE_PRESS_TRIALS candidates by their own damage
        (side_press_candidates, with SIDE_PRESS) and COMPLEMENT_TRIALS by what they add to the whole build through our
        models (complement_candidates, with COMPLEMENTS), each tried for real from one snapshot (added, settled, its
        rate chosen, read), the best kept only if the score rises and its button fits the request's cap. True if the
        score rose."""
        if not (SIDE_PRESS or COMPLEMENTS or SETUP_PAYOFF) or clock.now() > deadline or self.build.main_group() is None:
            return False
        build, gems = self.build, self.gems
        # (SYNERGY1, probe POE2T11102: a state saved between settles isn't at rest, so ONE more settle moved the score by
        # itself (three different added skills read the same gain): the rankings and trials are compared with the state
        # settled once more, its move kept in self.side_press_drift. SYNERGY2: for SEARCH56's own-damage trials too
        # (SIDE_PRESS alone), which compared against the unsettled start: gcascade's Falling Thunder +0.0356 read beside
        # that drift, POE2T11102)
        start = build.score
        mark = [clock.now(), getattr(build, "evals", 0)]  # (stand-ins may count none)
        self.side_phases = {}  # (SYNERGY7) {phase: [seconds, evaluations]}: where the step's time goes

        def phase(name: str) -> None:
            now, evals = clock.now(), getattr(build, "evals", 0)
            self.side_phases[name] = [round(now - mark[0], 1), evals - mark[1]]
            mark[:] = [now, evals]
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        self.side_press_drift = build.score - start
        ranked = self.side_press_candidates()[:SIDE_PRESS_TRIALS] if SIDE_PRESS else []
        labels = {name: SIDE_PRESS_LABEL for name in ranked}
        self.swap_pool = []  # (SYNERGY3, SWAP_COMPLEMENTS: the rankings' candidates set 1's weapon can't use)
        if COMPLEMENTS:
            for name in [n for n in self.complement_candidates(deadline, skip=set(ranked)) if n not in labels][
                    :COMPLEMENT_TRIALS]:
                ranked.append(name)
                labels[name] = COMPLEMENT_LABEL
        if SETUP_PAYOFF:  # (SYNERGY2, PHASE 2: a payoff beside a setup main)
            for name in [n for n in self.payoff_candidates(deadline, skip=set(ranked)) if n not in labels][
                    :PAYOFF_TRIALS]:
                ranked.append(name)
                labels[name] = PAYOFF_LABEL
        # (SYNERGY4, RANKED_REPLAY) each ranked candidate's best rate in its ranking, for _press_from and the chain's seeds
        self.ranked_rates = {r["name"]: r["ranked_rate"]
                             for rows_ in ((getattr(self, "complement_rows", None) or []) if COMPLEMENTS else [],
                                           (getattr(self, "payoff_rows", None) or []) if SETUP_PAYOFF else [])
                             for r in rows_ if r.get("ranked_rate") is not None and r.get("ranked_score") is not None}
        self.ranked_replays = {}
        swap_hands: dict[str, tuple] = {}  # (SYNERGY3: candidates trialled from weapon set 2, their set-2 hands)
        for name, label, states, hands in self.swap_pool:
            if len(swap_hands) >= SWAP_TRIALS:
                break
            if name in labels:
                continue
            ranked.append(name)
            labels[name], swap_hands[name] = label, hands
            if label == COMPLEMENT_LABEL:
                self.complement_states = {**getattr(self, "complement_states", {}), name: states}
        phase("ranking")
        if not ranked:
            return False
        cap = self.ctx.request.max_buttons
        before = build.score
        before_dps = build.objective.dps(build.stats)  # (SYNERGY6: THE USER's +3% set-2 bar reads Full DPS)
        snap = build.snapshot()
        best: tuple[float, str] | None = None
        rows = []
        trial_gems: dict[str, list[dict] | None] = {}  # (SYNERGY2: a complement trial's gems after its supports round)
        swap_items: dict[str, dict] = {}  # (SYNERGY3: each set-2 trial's set-2 hands, as the gear search filled them)
        for name in ranked:
            if clock.now() > deadline:
                break
            level = gems.usable_level(name)
            if level is None:
                continue
            if name in swap_hands:
                self._swap_open(swap_hands[name])
            if labels[name] == COMPLEMENT_LABEL:
                added = self._complement_group(name, level, getattr(self, "complement_states", {}).get(name))
            elif labels[name] == PAYOFF_LABEL:  # (bare: the main builds its state; its supports by score below)
                added = build.set_group(gems=[{"name": name, "level": level, "quality": GEM_QUALITY}],
                                        label=PAYOFF_LABEL, fullDPS=True)
            else:
                added = build.set_group(gems=[{"name": name, "level": level, "quality": GEM_QUALITY}],
                                        label=labels[name], fullDPS=True)
            if name in swap_hands:  # (SYNERGY3: on set 2 alone, holding the cheapest usable set-2 hands for now)
                swap_items[name] = self._swap_seed((added or {}).get("index"))
            self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
            fits = cap is None or len(gems.buttons()) <= cap
            changed = 0
            if fits:
                mine = labels[name] in (COMPLEMENT_LABEL, PAYOFF_LABEL)
                pre = build.snapshot() if mine else None
                self.press_round(deadline, only={name})
                if mine:
                    self._press_from(name, pre)
                    if name in swap_hands:  # (SYNERGY3: set 2's hands by the whole build's score, at the chosen rate)
                        swap_items[name] = self._swap_upgrade(deadline)
                    # (SYNERGY2) its other supports by the build's real score at the chosen rate, then the rate chosen
                    # again for the group as it now stands
                    forced = self._pressed_for_supports(name, (added or {}).get("index"))
                    changed, trial_gems[name] = self._complement_supports((added or {}).get("index"), deadline)
                    if changed or forced:  # (SYNERGY4: a press forced for the supports round is chosen again too)
                        if COMPLEMENT_REREAD and trial_gems[name]:  # (SYNERGY3: read as the kept skill is re-applied)
                            build.restore(snap)
                            added = build.set_group(gems=trial_gems[name], label=labels[name], fullDPS=True)
                            if name in swap_hands:
                                self._swap_put((added or {}).get("index"), swap_items.get(name) or {})
                            self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
                        pre = build.snapshot()
                        self.press_round(deadline, only={name})
                        self._press_from(name, pre)
            score = build.score if fits else None
            uses = (self._side_use(name, (added or {}).get("index")) if COMPLEMENTS or SETUP_PAYOFF else (None, ""))
            group_gems = [g["name"] for g in trial_gems.get(name) or (added or {}).get("gems") or []]
            # (SYNERGY2: a complement / payoff whose group consumes a state the models never end, while the build holds
            # that state: an OVERCOUNT (the state read as up its whole duration), so not kept; complements.UNMODELLED_CONSUMES)
            unmodelled = (self._unmodelled_in(group_gems, held=complements.filled(build))
                          if labels[name] in (COMPLEMENT_LABEL, PAYOFF_LABEL) else {})
            rows.append({"name": name, "gems": group_gems,
                         "score": score, "dps": build.objective.dps(build.stats),
                         "rate": press_choices(build).get(name, 0.0), "ranking": labels[name], "uses": uses[0],
                         "uses_how": uses[1], "support_changes": changed, "unmodelled": unmodelled,
                         **({"weapon_set_2": {"hands": "/".join(h for h in swap_hands[name] if h),
                                              "items": {s: getattr(o, "name", None) for s, o in
                                                        (swap_items.get(name) or {}).items()}}}
                            if name in swap_hands else {})})
            # (SYNERGY1, probes POE2T11106 / 11107: a skill the models use 0 times a second was "kept" on a score move
            # that isn't its own (Detonate Dead at the start's exact score; Cull The Weak +0.13 score while Full DPS fell
            # 2%): with COMPLEMENTS a side press is kept only if it is used)
            used = uses[0] is None or uses[0] > 0
            rises = score is not None and score > before + EPSILON
            if name in swap_hands and score is not None:  # (SYNERGY6: a set-2 candidate: THE USER's +3% bar)
                rises, rows[-1]["keep"] = complements.set2_keep(score, before, rows[-1]["dps"], before_dps, EPSILON)
            if (rises and used and not unmodelled
                    and (best is None or score > best[0])):
                best = (score, name)
            build.restore(snap)
            if name in swap_hands:
                self._swap_close()
        self.side_press_rows = rows
        phase("trials")
        if SETUP_CHAIN and (COMPLEMENTS or SETUP_PAYOFF) and not (_CHAIN_ONLY_IF_NO_SINGLE and best is not None):
            # (SYNERGY4: two-step setups, kept over the best single; GEMR24 STARVED_CHAINS: in the starved step only
            # when no single feeder rose)
            chained = self._chain_round(deadline, before, snap, max(before, best[0]) if best else before)
            phase("chain")
            if chained:
                return True
        if best is None:  # (SYNERGY7: no trial rose; one the deadline cut may still have risen in its ranking)
            kept = Search._ranked_fallback(self, {r["name"] for r in rows}, labels, swap_hands, before, snap)
            phase("ranked fallback")
            return kept
        name = best[1]
        if name in swap_hands:
            self._swap_open(swap_hands[name])
        if trial_gems.get(name):  # (SYNERGY2: the trial's group as its supports round left it)
            kept = build.set_group(gems=trial_gems[name], label=labels[name], fullDPS=True)
        elif labels[name] == COMPLEMENT_LABEL:
            kept = self._complement_group(name, gems.usable_level(name),
                                          getattr(self, "complement_states", {}).get(name))
        else:
            kept = build.set_group(gems=[{"name": name, "level": gems.usable_level(name), "quality": GEM_QUALITY}],
                                   label=labels[name], fullDPS=True)
        if name in swap_hands:  # (SYNERGY3: set 2's hands as its trial chose them)
            self._swap_put((kept or {}).get("index"), swap_items.get(name) or {})
        self._rescore()  # (SEARCH61: as the kept build reads; to rest with PRESS_REST)
        pre = build.snapshot() if labels[name] in (COMPLEMENT_LABEL, PAYOFF_LABEL) else None
        self.press_round(deadline, only={name})
        if pre is not None:  # (SYNERGY2: from the same start as its trial, _press_from)
            self._press_from(name, pre)
        held = build.score > before + EPSILON  # (the re-applied state must hold the trial's gain)
        if name in swap_hands:  # (SYNERGY6: and a set-2 one THE USER's +3% bar)
            held, self.swap_complement_kept = complements.set2_keep(build.score, before,
                                                                    build.objective.dps(build.stats), before_dps,
                                                                    EPSILON)
        if not held:
            build.restore(snap)
            if name in swap_hands:
                self._swap_close()
            return False
        if name in swap_hands:
            self._swap_kept(name, swap_hands[name], swap_items.get(name) or {})
        return True

    def _ranked_fallback(self, tried: set[str], labels: dict[str, str], swap_hands: dict, before: float,
                         snap: dict) -> bool:
        """(SYNERGY7, RANKED_FALLBACK) When no trial rose: the best complement / payoff candidate NOT trialled (`tried`;
        a set-2 one never) whose ranking read rose above `before` with uses > 0 is put back as that read had it (the
        complement with its state supports, a payoff bare; its ranked rate), and kept if the score still rises, the
        button cap holds and its group consumes no state our models never end; else the build goes back to `snap`. Its
        row in self.ranked_fallback (None when nothing was put back). True if kept."""
        self.ranked_fallback = None
        if not RANKED_FALLBACK:
            return False
        build, gems = self.build, self.gems
        pool = []
        for rows_, label in ((getattr(self, "complement_rows", None) or [], COMPLEMENT_LABEL),
                             (getattr(self, "payoff_rows", None) or [], PAYOFF_LABEL)):
            for r in rows_:
                got = r.get("ranked_score")
                if (got is None or r["name"] in tried or r["name"] in swap_hands or not (r.get("uses") or 0) > 0
                        or got <= before + EPSILON):
                    continue
                pool.append((got, r["name"], label, r))
        if not pool:
            return False
        got, name, label, r = max(pool, key=lambda x: (x[0], [-ord(c) for c in x[1]]))
        level = gems.usable_level(name)
        if level is None:
            return False
        if label == COMPLEMENT_LABEL:
            added = self._complement_group(name, level, getattr(self, "complement_states", {}).get(name))
        else:
            added = build.set_group(gems=[{"name": name, "level": level, "quality": GEM_QUALITY}], label=PAYOFF_LABEL,
                                    fullDPS=True)
        index = (added or {}).get("index")
        rows_before = self.press_rows
        if (found := self.press_candidates().get(name)) is not None:
            self.press_rows = {**rows_before, name: {"row": found}}
        rate = r.get("ranked_rate") or 0.0
        score, dps = self._press(name, rate)
        cap = self.ctx.request.max_buttons
        fits = cap is None or len(gems.buttons()) <= cap
        uses = self._side_use(name, index)
        group_gems = [g["name"] for g in (added or {}).get("gems") or []]
        unmodelled = self._unmodelled_in(group_gems, held=complements.filled(build))
        held = fits and (uses[0] or 0) > 0 and not unmodelled and score > before + EPSILON
        self.ranked_fallback = {"name": name, "ranking": label, "ranked_score": got, "score": score, "dps": dps,
                                "rate": rate, "uses": uses[0], "uses_how": uses[1], "gems": group_gems,
                                "fits": fits, "unmodelled": unmodelled, "kept": held}
        if not held:
            self.press_rows = rows_before
            build.restore(snap)
        return held

    def _swap_kept(self, name: str, hands: tuple, items: dict) -> None:
        """(SYNERGY3, SWAP_COMPLEMENTS) A set-2 complement kept: the skeleton gets weapon set 2 with its hands (so the
        weapon sets step and the gear rounds see it from now on), the skill stays on set 2 (swap_locked), SEARCH46's set
        rules run (a set-2-only persistent skill, the main skill's pin), and the play guide says how it is played."""
        weapon, sub, offhand = hands
        self.skeleton = replace(self.skeleton, swap=True, swap_weapon=weapon, swap_sub=sub, swap_offhand=offhand)
        self.swap_locked.add(name)
        self.weapon_set_rules()
        held = ", ".join(getattr(o, "name", "?") for o in items.values()) or "the gear search's pick"
        self.play_notes["swap_complement"] = {
            "label": f"{name} from weapon set 2", "value": held,
            "basis": (f"{name} needs a {'/'.join(h for h in hands if h)} that weapon set 1 doesn't hold: using it swaps to "
                      "set 2 by itself and the next set-1 skill swaps back, instantly (RESEARCH88 R88-3; 0.3.0 'Swapping "
                      "weapons is now instant'), so no swap time is counted; its presses are counted from the main "
                      "skill's time. Debuffs it leaves on the boss, Rage, charges and its buffs carry over to set 1; "
                      "set-1-only weapon lines are off while it is used, and a persistent skill on set 2 alone is off "
                      "while you hold set 1. Weapon-tied buffs lost on swap: not modelled (a few player reports say "
                      "some are; the later patch notes fix those as bugs: LOW-MEDIUM)"),
            "confidence": "theory (game rules RESEARCH88 R88-3; the set-2 item by the gear search's score)"}

    def feeder_round(self, deadline: float) -> bool:
        """(SEARCH40; FEEDER_ROUND's comment) A Twister build's Whirlwind feeders: each legal one added as a side group,
        the press round choosing its rate for real, the best kept only if the build scores higher. True if one was kept."""
        from builder.search.context import gem_group_limit
        from builder.search.models import WHIRL_SKILLS
        from builder.search.recovery import TWISTER

        build, gems = self.build, self.gems
        if not FEEDER_ROUND or not PRESS_ROUND or self.skeleton.main_skill != TWISTER or clock.now() > deadline:
            return False
        groups = build.groups()
        present = {n["name"] for g in groups for n in g.get("gems") or []}
        if present & set(WHIRL_SKILLS):
            return False  # (a feeder is already there: the press round chooses its rate)
        if len([g for g in groups if not g.get("fromItem")]) >= gem_group_limit(build):
            return False  # (no skill slot left)
        cap = self.ctx.request.max_buttons
        fit: dict = {}
        feeders = [n for n in sorted(WHIRL_SKILLS) if n in self.ctx.gems and self.ctx.allowed_gem(n)
                   and self.ctx.gem_price(n) is not None and gems.affordable(n, 0.0, gems.budget_left()) and gems.usable(n)
                   and gems.weapon_fits(n, fit)]  # (MISSING11 U167)
        before, snap = build.score, build.snapshot()  # (the snapshot carries the press choices and rows)
        best: tuple[float, str] | None = None
        self.feeder_log = []
        for name in feeders:
            if clock.now() > deadline:
                break
            build.set_group(gems=gems.persistent_gem(name), label=FEEDER_LABEL)
            self.resolve()
            if cap is not None and len(gems.buttons()) > cap:
                self.feeder_log.append({"skill": name, "kept": False, "why": "over the button cap"})
            else:
                self.press_round(deadline)
                rate = press_choices(build).get(name, 0.0)
                self.feeder_log.append({"skill": name, "rate": rate, "score": round(build.score - before, 4),
                                        "dps": round(build.objective.dps(build.stats), 1)})
                if rate > 0 and build.score > before + EPSILON and (best is None or build.score > best[0]):
                    best = (build.score, name)
            build.restore(snap)
        if best is None:
            return False
        build.set_group(gems=gems.persistent_gem(best[1]), label=FEEDER_LABEL)
        self.resolve()
        self.press_round(deadline + FEEDER_SECONDS)  # (its rate chosen again on the kept group: the guide's rows)
        if build.score <= before + EPSILON or press_choices(build).get(best[1], 0.0) <= 0:
            build.restore(snap)
            return False
        return True

    def spend_ascendancy(self) -> bool:
        """(SEARCH40) The user's rule, "every ascendancy node used or swapped": gate POE2T7528 (2b75d seed 2) delivered an
        Oracle with NO ascendancy notable (its best line never reached a sweep pass, where the ascendancy step runs:
        Search.blocks skips it otherwise). With fewer than tree.ASCENDANCY_POINTS allocated, finalize runs the ascendancy
        round once (every full allocation scored, the best kept; no unlock trial: it needs a deadline). Kept unless the
        score falls (then put back). True if more ascendancy points are spent."""
        from builder.search.tree import ASCENDANCY_POINTS

        build = self.build
        spent = build.call("summary").get("ascendancyAllocated", ASCENDANCY_POINTS)
        if spent >= self.tree.ascendancy_points():  # (R10 NEWD2: less the 1.0 virtual nodes held, new_nodes.py)
            return False
        # (GGG6, BUILDTEST6 bt23) the build resolved once more as it is first: the resolve doesn't settle in one pass
        # (bt23: 9.781 -> 9.515 with nothing changed), and the round's kept allocation (9.598, after its own resolve) was
        # put back here for scoring under the unsettled 9.781, so 0 of 8 points were delivered
        self.resolve()
        before, snap = build.score, build.snapshot()
        if quick_turn.on():  # (U330 B: by the clock, the what-ifs' best allocation: tree.ASCENDANCY_CASES' note)
            self.tree.quick_round = True
            try:
                kept_stop(self, clock.now() + quick_turn.LAST_POINTS, "ascendancy points", self.tree.ascendancy_round)
            finally:
                self.tree.quick_round = False
        else:
            self.step("ascendancy points", self.tree.ascendancy_round)
        if build.score < before - EPSILON:
            build.restore(snap)
            return False
        return build.call("summary").get("ascendancyAllocated", 0) > spent

    def _rescore(self) -> float:
        """Settle once and score (build.score); with PRESS_REST (SEARCH61) settled to rest through the cycle guard
        (_guarded_rest), so a trial and the build it keeps read the same state."""
        if PRESS_REST:
            return self._guarded_rest()[0]
        self.settle()  # (inline, not _settle_read: stand-ins call Search._rescore on a namespace)
        self.build.score = self.build.objective.score(self.build.stats)
        return self.build.score

    def _settle_read(self) -> float:
        """One settle, then build.score from it (the old _rescore)."""
        self.settle()
        self.build.score = self.build.objective.score(self.build.stats)
        return self.build.score

    def _guarded_rest(self, label: str = "", passes: int | None = None) -> tuple[float, float]:
        """(SEARCH61, PRESS_REST) (score, DPS) of the state the build is LEFT in, settled to rest: settles until one moves
        the score (ln) by under UPKEEP_REST and the DPS by under UPKEEP_REST of itself, at most `passes`
        (PRESS_REST_PASSES). Three readings that alternate (inner.alternating on the DPS, SEARCH58's guard, or
        alternating_scores on the score: two model states feeding each other) stop the loop on the LOWER state (one
        more settle when it ended on the higher: in a period-2 cycle that settle lands back on the lower), flagged; a reading still moving when the passes end
        (a slide) is read where it stands. Unlike the old rest read (the lower of the last two while the build stays
        in the last state), the reading is always the build's own state, so a trial and its re-apply agree.
        Counted in self.rest_reads / rest_settles / rest_cycles / rest_unsettled (the cost and what was found)."""
        build, readings, rested, cycle = self.build, [], False, False
        for _ in range(passes or PRESS_REST_PASSES):
            readings.append((self._settle_read(), build.objective.dps(build.stats)))
            if len(readings) > 1:
                (s0, d0), (s1, d1) = readings[-2], readings[-1]
                if abs(s1 - s0) < UPKEEP_REST and abs(d1 - d0) <= UPKEEP_REST * abs(d0):
                    rested = True
                    break
            if CYCLE_GUARD and len(readings) >= 3 and (alternating([d for _, d in readings[-3:]])
                                                       or alternating_scores([sc for sc, _ in readings[-3:]])):
                cycle = True
                break
        if cycle and (readings[-1][1], readings[-1][0]) > (readings[-2][1], readings[-2][0]):
            readings.append((self._settle_read(), build.objective.dps(build.stats)))  # (back to the lower state)
        self.rest_reads = getattr(self, "rest_reads", 0) + 1
        self.rest_settles = getattr(self, "rest_settles", 0) + len(readings)
        if cycle:
            self.rest_cycles = getattr(self, "rest_cycles", 0) + 1
        elif not rested:
            self.rest_unsettled = getattr(self, "rest_unsettled", 0) + 1
        if label or not rested:
            log = getattr(self, "upkeep_rest_log", None)
            if log is None:
                log = self.upkeep_rest_log = []
            if len(log) < 2000:  # (a long search's unlabelled trial reads: bounded)
                log.append({"label": label, "dps": [round(d, 1) for _, d in readings], "at_rest": rested,
                            **({"cycle": True} if cycle else {})})
        return readings[-1]

    def _rest_rescore(self, label: str = "", passes: int | None = None, least: int = 0) -> tuple[float, float]:
        """(SEARCH46; GEM53's finding on b15, the manager 28 Nov: one settle of an unchanged build isn't repeatable, x0.852
        on b15's Sigil of Power, so an on / off comparison of two single settles compares drift) (score, DPS) settled to
        rest: _rescore again until a settle moves the score (ln) by under UPKEEP_REST and the DPS by under UPKEEP_REST of
        itself, at most UPKEEP_REST_PASSES settles; not at rest, the LOWER of the last two readings (DPS, then score), as
        the finish (finish_to_rest). Each reading is logged in upkeep_rest_log with its label.
        (SEARCH61) With PRESS_REST, the guarded read instead (_guarded_rest: the reading is the state the build is left
        in, a two-state cycle on its lower state)."""
        if PRESS_REST:
            return self._guarded_rest(label, passes)
        build, readings, rested = self.build, [], False
        for _ in range(passes or UPKEEP_REST_PASSES):
            readings.append((self._rescore(), build.objective.dps(build.stats)))
            if len(readings) > max(1, least - 1):  # (TIME4: `least` settles before a rest can be read)
                (s0, d0), (s1, d1) = readings[-2], readings[-1]
                if abs(s1 - s0) < UPKEEP_REST and abs(d1 - d0) <= UPKEEP_REST * abs(d0):
                    rested = True
                    break
        reading = readings[-1] if rested else min(readings[-2:], key=lambda r: (r[1], r[0]))
        log = getattr(self, "upkeep_rest_log", None)
        if log is None:
            log = self.upkeep_rest_log = []
        log.append({"label": label, "dps": [round(d, 1) for _, d in readings], "at_rest": rested})
        return reading

    def damage_flask_rows(self) -> list[dict]:
        """(SEARCH47; THE USER 27 Nov ~10:45: "if there are any [other flasks], they should count toward the number of
        buttons as well") MECH-C's flasks.damage_flasks_of on this search: the equipped, pressed, switched-on flasks whose
        drink adds damage, for the button count (gems.damage_flask_buttons). Empty with no equipment yet."""
        if getattr(self.build, "equipped", None) is None:
            return []
        # (SEARCH48; THE USER 29 Nov ~05:05, "Free if needed anyway": gems.flask_recovery_need) a row drunk anyway for
        # its recovery is marked free ("counts" False, "free": why); only under a button cap, where it can matter (no
        # what-if and nothing changed without one: the gate requests set none, benchmarks/gate4.py reference_request)
        rows = flasks.damage_flasks_of(self)
        if getattr(getattr(getattr(self.build, "ctx", None), "request", None), "max_buttons", None) is None:
            return rows
        out = []
        for row in rows:
            if row.get("counts") is not False and row.get("slot") and gems_module.drunk_for_build_lines(row):
                need = self.flask_recovery_need(row["slot"])
                if need:
                    row = {**row, "counts": False, "free": need}
            out.append(row)
        return out

    def flask_recovery_need(self, slot: str) -> str | None:
        """(SEARCH48) Why the build needs this flask slot's recovery anyway (gems.flask_recovery_need), from one what-if
        with the slot off (its PoB recovery gone) and the search's own recovery of that flask taken off too
        (FLASK_OWN_RECOVERY); cached on the stats it reads. None: not needed, or nothing to read."""
        build = self.build
        option = (getattr(build, "equipped", None) or {}).get(slot)
        stats = getattr(build, "stats", None)
        pool = flasks.slot_pool(slot)
        if option is None or not stats or pool is None:
            return None
        request = getattr(getattr(build, "ctx", None), "request", None)
        floor = getattr(getattr(request, "floors", None), "recovery", None)
        own = FLASK_OWN_RECOVERY.get(pool, ())
        key = (slot, option.raw, floor, tuple(number(stats.get(f)) for f in (*FLASK_NEED_FIELDS, *own)))
        cache = self.__dict__.setdefault("_flask_need", {})
        if key in cache:
            return cache[key]
        if len(cache) > 256:
            cache.clear()
        result = build.call("itemDeltas", cases=[{"slot": slot, "raw": option.raw, "active": False}],
                            fields=list(FLASK_NEED_FIELDS))["results"][0] or {}
        off = {**stats, **{k: v for k, v in result.items() if v is not None}, **{f: 0.0 for f in own}}
        cache[key] = need = gems_module.flask_recovery_need(stats, off, floor)
        return need

    def fit_buttons(self) -> bool:
        """THE USER (14 Nov, "Count it if used"): an item-granted skill the build presses counts toward the button cap; one
        it never uses doesn't (AUDIT31 A31-4, AUDIT32 A32-1). The main skill, a damage skill in Full DPS and a chosen press
        rate are pressed by definition (constraints.item_skill_used); an item skill outside them (a staff's Unleash, a
        Sigil of Power, a wand's Mana Drain, an enabled Raise Shield) is pressed when the build's score uses it: each such
        group is switched off once and the score compared (a drop over EPSILON: used, build.used_item_skills). Then, while
        the build has more buttons than the cap, the cheapest way out is taken, each tried for real: Bastion of Light's
        Raise Shield taps off (build.objective.raised_taps = False, MECHC21: its Blind goes to 0), a used item skill's
        group off, or an item damage skill out of Full DPS. With the taps off and a button to spare, the taps are tried
        back on and kept if the score rises. True if anything changed."""
        from builder.request.constraints import presses

        build = self.build
        known = getattr(build.ctx, "any_gems", None) or {}
        cap = getattr(getattr(build.ctx, "request", None), "max_buttons", None)
        objective = build.objective
        # (SEARCH44, THE USER 27 Nov: a flask drunk for its damage is a button: gems.damage_flask_buttons)
        damage_flasks = gems_module.damage_flask_names(self.gems, getattr(self, "assumptions", None))  # (SEARCH47: MECHC71's list too, not Maelstrom alone)
        commands = gems_module.pressed_commands(build) if cap is not None else []  # (MECHD31, R102-49: buttons)
        if not any(g.get("fromItem") for g in build.groups()) and not (cap is not None and (damage_flasks or commands)):
            return False  # (no item-granted group and no damage flask over a cap: nothing to probe or drop)
        before = build.score
        changed = False

        def item_skills(group: dict) -> list[str]:
            return [g["name"] for g in group.get("gems") or [] if g.get("enabled", True) and g["name"] in known
                    and not known[g["name"]]["support"] and "Meta" not in known[g["name"]]["skillTypes"]
                    and presses(known[g["name"]])]

        # 1. which item skills the score uses (probe each candidate group once)
        setattr(build, gems_module.USED_ITEM_SKILLS, set())
        pressed = gems_module.pressed_item_skills(build)
        candidates = [(g["index"], names) for g in build.groups()
                      if g.get("fromItem") and g.get("enabled") is not False and not g.get("main") and not g.get("fullDPS")
                      for names in [[n for n in item_skills(g) if n not in pressed]] if names]
        used: set[str] = set()
        if candidates:
            base = build.score
            for index, names in candidates:
                build.set_group(index=index, enabled=False)
                if self._rescore() < base - EPSILON:
                    used |= set(names)
                build.set_group(index=index, enabled=True)
            setattr(build, gems_module.USED_ITEM_SKILLS, used)
            self._rescore()
        if cap is None:
            return used != set() or abs(build.score - before) > EPSILON

        # 2. over the cap: the cheapest way out, tried for real, until it fits or nothing is left to drop
        def ways() -> list[tuple[str, Any, Any]]:
            out = []
            # (SEARCH44, THE USER 27 Nov: a damage flask is a button) a capped build may drop the flask's damage use: its
            # slot switched off and kept off (gear.CAPPED_FLASKS, Gear.counts), tried for real like every other way
            # (SEARCH47) every slot MECHC71's list names (its "during any Flask Effect" lines, Blood of the Warrior), beside
            # the Maelstrom slots
            # (read through the hook the button count uses, so what may be dropped is what was counted)
            rows_of = getattr(self.gems, "damage_flask_rows", None)
            # (SEARCH48: a flask drunk anyway for its recovery is free: switching it off frees no button)
            listed = ([row["slot"] for row in rows_of() if row.get("slot") and row.get("counts") is not False]
                      if damage_flasks and callable(rows_of) else [])
            for slot in dict.fromkeys([*self.gear.damage_flask_slots(), *listed]) if damage_flasks else ():
                out.append((f"{slot} off (button cap)", lambda s=slot: self.gear.cap_flask(s, True),
                            lambda s=slot: self.gear.cap_flask(s, False)))
            if getattr(objective, "raised_taps", True) is not False and "Raise Shield" in {
                    n for n, e in (getattr(build, gems_module.ITEM_PRESSES, None) or {}).items()}:
                out.append(("Raise Shield taps off", lambda: setattr(objective, "raised_taps", False),
                            lambda: setattr(objective, "raised_taps", True)))
            # (MECHD31, R102-49: a minion Command is a button) a Command whose press rate the search chooses
            # (Search.command_round) may go unpressed: its rate set to 0, tried for real like every other way
            chooser = getattr(getattr(self, "assumptions", None), "commands", None)
            for kind in (getattr(chooser, "get", lambda *_: {})("most") or {}) if chooser else {}:
                if f"Command: {kind}" in gems_module.pressed_commands(build):
                    def off(k=kind, c=chooser):
                        c["saved_" + k] = c["rates"].get(k, "none")
                        c["rates"][k] = 0.0

                    def on(k=kind, c=chooser):
                        was = c.pop("saved_" + k, "none")
                        if was == "none":
                            c["rates"].pop(k, None)
                        else:
                            c["rates"][k] = was
                    out.append((f"Command: {kind} not pressed (button cap)", off, on))
            for g in build.groups():
                if not g.get("fromItem") or g.get("enabled") is False or g.get("main"):
                    continue
                names = set(item_skills(g))
                index = g["index"]
                if names & set(getattr(build, gems_module.USED_ITEM_SKILLS, None) or ()):
                    out.append((f"group {index} off", lambda i=index: build.set_group(index=i, enabled=False),
                                lambda i=index: build.set_group(index=i, enabled=True)))
                elif names and g.get("fullDPS"):
                    out.append((f"group {index} out of Full DPS", lambda i=index: build.set_group(index=i, fullDPS=False),
                                lambda i=index: build.set_group(index=i, fullDPS=True)))
            return out

        count = len(self.gems.buttons())
        while count > cap:
            best = None
            for label, do, undo in ways():
                do()
                score = self._rescore()
                fits = len(self.gems.buttons())
                undo()
                if best is None or (max(fits, cap), -score) < (max(best[1], cap), -best[2]):
                    best = (do, fits, score, label)
            if best is None or best[1] >= count:
                self._rescore()
                break
            best[0]()
            self._rescore()
            count, changed = len(self.gems.buttons()), True
        # 3. taps back on when a button is spare
        if getattr(objective, "raised_taps", True) is False and len(self.gems.buttons()) < cap:
            score = build.score
            objective.raised_taps = True
            if self._rescore() <= score + EPSILON or len(self.gems.buttons()) > cap:
                objective.raised_taps = False
                self._rescore()
            else:
                changed = True
        return changed or used != set() or abs(build.score - before) > EPSILON

    def press_guide_rows(self) -> list[dict]:
        """The play guide's "without it / with it" row for each chosen press rate (CLAUDE.md's flat-rate rule: say how
        the build feeds it), from the last press round's trials (finalize runs one on the finished build)."""
        rows = []
        for name, info in sorted((getattr(self, "totem_main_rows", None) or {}).items()):  # (MECHR45: TOTEM_MAIN_ROUND)
            rate, lasts = number(info.get("rate")), number((info.get("row") or {}).get("totemDuration"))
            if rate <= 0 or lasts <= 0:
                continue
            without, with_it = number(info.get("without")), number(info.get("with"))
            totem = (info.get("row") or {}).get("totemDurationFrom") or name  # (the placing skill: Shockwave Totem)
            rows.append({
                "var": f"press:{name}", "label": f"{totem}: re-placed {rate:.3g} times a second*",
                "kind": play_guide.PLAYER, "counted": True,
                "play": (f"re-place your {totem} about every {1 / rate:.1f} s (not only when its {lasts:.1f} s Totem "
                         f"Duration ends): each placement feeds your 'summoned a Totem' lines, so the search chose this "
                         f"as a way to play the build; it costs the placement's time and Mana each time: "
                         f"{with_it:,.0f} DPS with it, {without:,.0f} without it (once per its Totem Duration)"),
                "dps_with": with_it, "dps_without": without,
                "change": (with_it - without) / without if without > 0 else 0.0, "confidence": "modelled"})
        for name, info in sorted(self.press_rows.items()):
            rate = press_choices(self.build).get(name, 0.0)
            if rate <= 0 or "with" not in info:
                continue
            without, with_it = number(info.get("without")), number(info.get("with"))
            floor = duration_press_floor(info.get("row") or {})
            totem = TOTEM_PRESS and totem_row(info.get("row") or {}) and floor > 0  # (SEARCHB33: TOTEM_PRESS's note)
            why = ("your request asks for this skill and nothing else in the build uses it, so its time comes first; of the "
                   "rates tried this one keeps the most DPS" if info.get("required") else
                   "no cooldown or duration sets its use, so the search chose this rate as a way to play the build"
                   if floor <= 0 else
                   f"re-placing it more often than once per its {1.0 / floor:.2f} s Totem Duration, which would keep it "
                   f"up: each placement feeds your 'summoned a Totem' lines, so the search chose this rate as a way to play "
                   f"the build; \"without it\" is once per its Totem Duration" if totem else
                   f"more often than once per its {1.0 / floor:.2f} s duration, which would keep it up: each press pays "
                   f"beyond that, so the search chose this rate as a way to play the build; \"without it\" is once per "
                   f"its duration")  # (SEARCH45)
            # (SEARCH71; SEARCHD13's 17149 via the manager 9 Dec 20:29: the guide said "press Spear Stab twice a second"
            # while the player-time ledger gave Spear Stab 0% of the fight) the rate said is the one the ledger GRANTS
            # (models.TIME_USES, its uses a second after the main skill's time and the other presses), not the rate the
            # search asked; absent (not a pressed group the ledger shares out), the asked rate, as before
            granted = ledger_granted_uses(self.build.objective, name)
            key, name = name, press_label(name)  # (MECHR47: "Fireball (skill group 4)" for a side copy of the main)
            if granted is not None and granted <= 1e-6:
                rows.append({
                    "var": f"press:{key}", "label": f"{name}: not pressed (the player's time goes elsewhere)*",
                    "kind": play_guide.PLAYER, "counted": False,
                    "play": (f"don't spend time pressing {name}: the search asked for {rate:g} presses a second, but the "
                             f"player-time ledger gives it none of the fight (the main skill and the other presses deal "
                             f"more a second of your time; see 'The player's time, shared out'), so it adds nothing here"),
                    "dps_with": without, "dps_without": without, "change": 0.0, "confidence": "modelled"})
                continue
            if granted is not None and granted < rate - 1e-6:
                why += (f"; the player-time ledger grants {granted:.3g} of the {rate:g} asked (the rest of your time deals "
                        f"more elsewhere)")
                rate = granted
            rows.append({
                "var": f"press:{key}", "label": f"{name}: pressed {rate:.3g} times a second*", "kind": play_guide.PLAYER,
                "counted": True,
                "play": (f"press {name} about {rate:.3g} times a second beside the main skill ({why}; its presses' time is "
                         f"taken from the main skill): {with_it:,.0f} DPS with it, {without:,.0f} without it"),
                "dps_with": with_it, "dps_without": without,
                "change": (with_it - without) / without if without > 0 else 0.0, "confidence": "modelled"})
        return rows

    def follow_uptimes(self) -> None:
        """Between conditions rounds, a commit or trial can switch on an effect kept up for part of the fight, or move an
        uptime. Its weight follows at once: each effect's ratio (DPS without it / with it) and floor deltas come from the
        last round (weigh_uptimes), and an effect the round didn't see gets its own one-off recalculation (cached until the
        next round), so a trial that raises an effect from 0% counts it at its share, not fully up (MECH31). The uptimes
        are the current ones; the ratios are the round's (an estimate between rounds; exact at finalize)."""
        objective = self.build.objective
        cache = self.uptime_cache
        effects = _part_time(self)
        live = {var: up for var, (up, _) in effects.items()}
        missing = [var for var in sorted(live) if var not in cache]
        self._ratios_at = getattr(self, "_ratios_at", None) if not missing else None  # (RATIOS_ONCE)
        if missing:
            on = _models_at_rest(self)
            on_stats = dict(self.build.stats)
            if on < UPTIME_MIN_DPS:  # (SEARCH48: near-zero DPS, the ratios are noise)
                return
            made = {}
            if side_engines.CURRENT is not None:  # (PERF192 row 4: a settle's own readings on finalize's idle engines too)
                known = getattr(self, "floors_held", False) or frozenset(live) in self.uptime_floor
                floors = None if known else tuple(sorted(live))
                made = self.side_ahead = side_engines.missing(self, effects, missing, floors, on_stats, on)
            try:
                for var in missing:
                    cache[var] = _without(self, var, effects[var][1], on_stats, on)[:2]
                if made and floors:  # (the floors' all-off reading, made beside them: kept, uptime_floor)
                    self.floor_without(live, on_stats=on_stats)
            finally:
                if made:
                    self.side_ahead = {}
        factor = 1.0
        flask_part = 1.0  # (FINALIZE11: the flask / charm slots' share of the factor, as weigh_uptimes keeps it)
        ratios = []
        for var in sorted(live):
            if not effects[var][1].get("in_stats"):  # (a share already in PoB's stats: LEDGER_VAR)
                share = live[var] + (1.0 - live[var]) * bounded_ratio(cache[var][0])
                factor *= share
                if var.startswith(FLASK_VAR):
                    flask_part *= share
                ratios.append(cache[var][0])
        # (SEARCH54, an OVERCOUNT between rounds) the last weighing's corrections for effects read together (a shared
        # flask / charm flag, either / or boxes) go with the product while all of a group's effects are still on
        for names, share in (getattr(self, "uptime_groups", None) or {}).items():
            if names <= live.keys():
                factor *= share
                if all(name.startswith(FLASK_VAR) for name in names):
                    flask_part *= share
        objective.flask_uptime_factor = flask_part
        factor = capped_uptime_factor(factor, ratios)  # (SEARCH48: never past the best state measured)
        # (PERF192: guide_dps_only_on: a trial read for its DPS alone keeps the floors' part-time changes as they stand)
        held = getattr(self, "floors_held", False)
        floor_deltas = objective.floor_deltas if held else self.floor_without(live, on_stats=None)
        if factor != objective.uptime_factor or floor_deltas != objective.floor_deltas:
            objective.uptime_factor, objective.floor_deltas = factor, floor_deltas
            self.build.score = objective.score(self.build.stats)
        if missing and len(missing) == len(live):  # (RATIOS_ONCE: every one of them was read just now, on this build)
            self._ratios_at = _ratio_state(self)

    def resolve(self) -> bool:
        """Conditions and assumptions follow the build; if either changed (e.g. a Remnant or Frenzy
        Charge source arrived), the main group's calculated skill and stat set are chosen again."""
        began, changed = clock.now(), self.settle()
        if changed and not self.gems.scouting:  # (a scouting trial's flip: no new choice, Gems.scouting)
            # (SETTLE1: gems.SETTLED_INCUMBENT) the build was just settled for the skill / stat set calculated now
            self.gems.settled_choice = True
            try:
                self.gems.choose_active_skill()
            finally:
                self.gems.settled_choice = False
            note_trial(self.build, clock.now() - began)  # (SEARCHB49: what a gem trial costs, state.trial_price)
        return changed

    def choose_distance(self) -> bool:
        """The boss distance is the player's choice (the play guide's spec, item 4): a build with lines that depend on it
        (conditions.DISTANCE_LINE: Presence, close range, within / further than N m) stands where it scores best, the
        defence floors included (the score reads them at the same distance), else at its natural range. Returns True if
        the distance moved."""
        conditions = self.conditions
        if sprint_stance(self.build, getattr(conditions, "main_skill", "")):
            return False  # (A67-663: you sprint through your enemies; every candidate would stand at the same 2 m)
        lines = [line["text"] for line in self.build.call("sourceLines")["lines"]]
        if any(g["name"] == "Blasphemy" and g.get("enabled", True) for grp in self.build.groups()
               if grp.get("enabled", True) for g in grp["gems"]):
            lines.append("Blasphemy: Curse Auras on enemies in your Presence (models.curse_uses)")
        # (SEARCH34, MECHC48's routed item) Overwhelming Presence's debuff is on only for a boss in your Presence
        # (assumptions: AuraEffect MORE -100 outside it), so a ranged build tries standing at the Presence edge for it too
        from builder.search.assumptions import OVERWHELMING_PRESENCE

        if any(g["name"] == OVERWHELMING_PRESENCE and g.get("enabled", True) for grp in self.build.groups()
               if grp.get("enabled", True) for g in grp["gems"]):
            lines.append("Overwhelming Presence: enemies in your Presence are easier to Stun and inflict Elemental "
                         "Ailments upon (assumptions' OverwhelmingOutside)")
        # (SEARCH39; MECH105's routed item, low priority) Heart of Ice "Chills all enemies in your Presence" (ActiveSkills
        # heart_of_ice): a build holding it, not only an Icestorm build (conditions.distance_candidates), tries the
        # Presence edge; the score decides
        if any(g["name"] == HEART_OF_ICE and g.get("enabled", True) for grp in self.build.groups()
               if grp.get("enabled", True) for g in grp["gems"]):
            lines.append("Heart of Ice: Chills all enemies in your Presence")
        # (SEARCH41; MECH106's routed item, the manager 24 Nov 17:24) Malice's Critical Weakness counts only while the boss
        # is in your Presence (MECH106's 5a13aec0, models.MALICE): a caster standing back with Malice tries the Presence
        # edge too (before: a 5 m caster with a 4 m Presence read 0 Critical Weakness and never tried 4 m)
        from builder.search.models import MALICE

        if any(g["name"] == MALICE and g.get("enabled", True) for grp in self.build.groups()
               if grp.get("enabled", True) for g in grp["gems"]):
            lines.append("Malice: Critical Weakness on enemies in your Presence")
        lines += support_distance_lines(self.build.groups())
        # (the Presence radius in metres: the Presence-edge trial for "in your Presence" lines and the just-beyond one for
        # "no enemies are in your Presence" lines, Lioneye's Glare; distance_candidates took 0 m before, so neither was
        # tried: the manager's routing of MECH88's leftover, SEARCH28)
        radius = number((self.build.call("stats", fields=["PresenceRadius"]) or {}).get("PresenceRadius")) / 10
        candidates = distance_candidates(lines, conditions.main_types, presence_radius=radius,
                                         skill=getattr(conditions, "main_skill", ""))
        slash = slash_reach(self.build)[0]
        if slash is not None:  # (MISSING13 U273: within Deadly Resolve's slash first, and standing back as without it)
            far = nova_stand(natural_distance(conditions.main_types, getattr(conditions, "main_skill", "")),
                             nova_reach(self.build, scored_boss(self.build))[0])
            if (edge := nova_stand(far, slash)) < far:
                candidates = list(dict.fromkeys([edge, far, *candidates[1:]]))
        # (U416: conditions.around_places) what goes off around you beside the main skill: also tried within its reach
        stands = candidates[0] if candidates else nova_stand(
            natural_distance(conditions.main_types, getattr(conditions, "main_skill", "")),
            nova_reach(self.build, scored_boss(self.build))[0] if "Nova" in conditions.main_types else None)
        around = around_places(self.build, stands)
        if around:
            candidates = list(dict.fromkeys([stands, *candidates[1:], *around]))
        before = conditions.distance
        if not candidates:
            conditions.distance = None
            if before is not None:
                self.settle()
            return before is not None
        natural = candidates[0]
        # (the others in order of distance, not of the bridge's sourceLines, which walks PoB's per-process order: two
        # "further than N m" distances that score the same keep the nearer one, every run; PERF12)
        candidates = [natural] + sorted(candidates[1:])
        scores, keys = {}, {}
        # (PERF192 row 4: finalize's idle engines settle some of the distances beside this one, each from the state here)
        ahead = side_engines.distances(self, candidates, natural) if side_engines.CURRENT is not None else {}
        for metres in candidates:
            scores[metres], keys[metres] = ahead[metres] if metres in ahead else Search.distance_arm(self, metres, natural)
        best = max(candidates, key=lambda m: (keys[m], m == natural))
        tried = ", ".join(f"{m:g} m {scores[m]:,.0f}" for m in candidates)
        if best != natural and best in around:
            why = around[best]
        elif best <= MELEE_DISTANCE:
            why = "close range: the build leans into Presence, close-range or support lines"
        elif slash is not None and best > slash:
            why = "standing back: worth more here than Deadly Resolve's slashes, which don't reach this far"
        elif radius > 0 and best == math.floor(radius * 10) / 10:
            why = f"at the edge of its {radius:.1f} m Presence: \"in your Presence\" lines, the boss as far as it reaches"
        elif radius > 0 and best == math.ceil(radius * 10) / 10 + 0.5:
            why = f"just beyond its {radius:.1f} m Presence: \"no enemies in your Presence\" lines"
        else:
            why = "beyond its \"further than\" lines"
        why += f" (DPS at {tried}; game limits first, then DPS against the defence floors)"
        conditions.distance = None if best == natural else (best, why)
        # (PERF192 row 4: this engine never stood there, so the distance is settled to rest here as its arm was)
        for _ in range(getattr(self, "distance_settles", 1) if best in ahead else 1):
            if not self.settle():
                break
        return conditions.distance != before

    def distance_arm(self, metres: float, natural: float) -> tuple[float, tuple]:
        """One distance of choose_distance settled: (its value, its choice key)."""
        self.conditions.distance = None if metres == natural else (metres, "")
        # (SEARCH41; MECH108's POE2T8811 / 8816: a Presence build's Withered / Presence numbers keep moving over further
        # settles, so one settle could rank the distances on half-moved numbers) each candidate is settled to rest,
        # up to self.distance_settles rounds (DISTANCE_SETTLES where the choice is final, 1 mid-search)
        for _ in range(getattr(self, "distance_settles", 1)):
            if not self.settle():
                break
        # (SEARCH39: the choice compares damage, then the hard shortfall, then the rest: Objective.choice_key)
        return self.build.objective.value(self.build.stats), self.build.objective.choice_key(self.build.stats)

    def final_choices(self) -> bool:
        """(SEARCH39, the manager's 24 Nov item 1) The main skill's stat set / part and the boss distance chosen once more
        in the FINISHED state, after the last uptime weighing: each was chosen mid-flow, where the floors' part-time
        deltas and the conditions were not yet the finished build's. Example build 16 (POE2T7491): chosen mid-flow, Ice
        Shot's Arrow set at 4 m (61.4M); in the finished state its Shards set at 2 m reads 131.2M and is short less on
        Physical max hit (0.095 vs 0.198), but nothing chose again. Kept only if the choice key (Objective.choice_key)
        rises and the HARD shortfall (game limits) is no worse; else everything is put back. Returns True if kept.
        (SEARCH49; MECHC75's Titan with a ban, POE2T0565 / 0566) Soft floors are judged by the choice key alone, which
        already charges them at their base weights (Objective.choice_key: a floor newly missed costs e^3 = 20x DPS, a
        sliver of one its sliver): the old guard (game limits x10 + request floors, SEARCH39) vetoed any soft sliver, and
        put back the Aftershock set at 217,806 for the Impact set at 51,262 because Physical max hit was short 0.1240
        instead of 0.1226. POE2_SEARCH_FINAL_SOFT_VETO=1 restores the old guard."""
        import copy

        build, objective = self.build, self.build.objective

        def shortfall_of(stats: dict) -> float:
            return round(sum(a * (10.0 if h else 1.0) for _, a, h in objective.deficits(stats)
                             if h is True or (FINAL_SOFT_VETO and h is not None)), 6)

        before_key, before_short = objective.choice_key(build.stats), shortfall_of(build.stats)
        snap = build.snapshot()
        saved = [(owner, self.gems.plain_state(owner)) for owner in (self.conditions, self.assumptions) if owner]
        self.gems.choose_active_skill()
        self.choose_distance()
        self.weigh_life()  # (SEARCH41: the Low Life factor in the state just chosen, LIFE_AFTER_PRESS)
        self.weigh_uptimes()
        after_key = objective.choice_key(build.stats)
        higher = (after_key[:2] > before_key[:2]
                  or (after_key[:2] == before_key[:2] and after_key[2] > before_key[2] + EPSILON))
        if higher and shortfall_of(build.stats) <= before_short + 1e-6:
            return True
        for owner, state in saved:
            for k, v in (state or {}).items():
                setattr(owner, k, copy.deepcopy(v))
        build.restore(snap)
        return False

    def rolling_share(self) -> float:
        """The share of the fight the build spends dodge rolling, from the dodge-roll notes of the models (Cast on Dodge,
        Mirage Archer: models.DODGE_ROLL_SECONDS per roll)."""
        share = 0.0
        for note in self.assumptions.active:
            if note.get("label", "").startswith("Time spent dodge rolling") and (m := re.match(r"([\d.]+)%", str(note.get("value")))):
                share += float(m.group(1)) / 100
        return min(share, 1.0)

    def choose_stationary(self) -> bool:
        """Standing still is the player's choice (the play guide's spec, item 1a). A build with a line that depends on it
        (conditions.STATIONARY_LINE) stands still (the resolver's default, so a trial of a new stationary line sees it),
        unless moving scores better on the full score (mana sustain and the defence floors included: Ether Flow's
        regeneration is lower while stationary), or the build dodge rolls so much that standing still holds under UPTIME
        of the fight (noted). Returns True if the choice changed."""
        conditions, before = self.conditions, self.conditions.stationary_off
        self.play_notes.pop("stationary", None)
        conditions.rolling = self.rolling_share()
        lines = [line["text"] for line in self.build.call("sourceLines")["lines"]]
        if not any(STATIONARY_LINE.search(t) for t in lines):
            conditions.stationary_off = None
        elif 1.0 - conditions.rolling < UPTIME:
            conditions.stationary_off = "dodge rolls"
            self.play_notes["stationary"] = {
                "label": "Standing still: not counted", "value": f"{1 - conditions.rolling:.0%} of the fight",
                "basis": f"the build dodge rolls {conditions.rolling:.0%} of the time (the models' dodge-roll time), so its "
                         f"stationary lines would hold under {UPTIME:.0%} of the fight", "confidence": "theory"}
        else:
            # (walking from the last round's choose_moving would switch standing still off in both arms of the trial;
            # choose_moving, right after, chooses again)
            conditions.moving = False
            conditions.stationary_off = None
            Search.settle_arm(self)
            still = self.build.score
            conditions.stationary_off = "moving scored better"
            Search.settle_arm(self)
            if self.build.score < still:
                conditions.stationary_off = None
                self.settle()
            return conditions.stationary_off != before
        if conditions.stationary_off != before:
            self.settle()
        return conditions.stationary_off != before

    def settle_arm(self) -> None:
        """(SEARCHB45, an UNDERCOUNT) One arm of the standing / walking trial settled until its DPS moves by under
        FINISH_REST of itself: at least ARM_SETTLES rounds, at most distance_settles where that is more (the finish). One
        settle runs the models once, on numbers the OTHER arm left (choose_roll_pace's note), so the scales walk_held reads
        from the two arms rested on two half-moved readings. A private build (POE2T36741): Full DPS standing 6% short after
        one settle; walking 9% too high; the main's standing share x0.597-0.709 for x0.826."""
        build = self.build
        last = None
        for _ in range(max(ARM_SETTLES, getattr(self, "distance_settles", 1))):
            if not self.settle():
                break
            now = build.objective.dps(build.stats)
            if last is not None and abs(now - last) <= FINISH_REST * abs(last):
                break
            last = now

    def choose_moving(self) -> bool:
        """Walking while using skills is the player's choice (MECH86's conditionMoving; the manager's routing, SEARCH28): a
        build with a "while moving" line PoB reads under Condition:Moving (conditions.moving_candidates: Spray and Pray's
        damage against its Accuracy, Evasion or regeneration while moving) is scored standing and walking, all fight, and
        the higher full score kept (defence floors and sustain included); the play note gives both DPS. A build that
        choose_stationary already moves ("moving scored better") walks already: nothing to choose. Returns True if the
        choice changed."""
        conditions = self.conditions
        before = bool(getattr(conditions, "moving", False))
        self.play_notes.pop("moving", None)
        objective = self.build.objective
        objective.moving_scales, objective.moving_main = {}, 1.0
        lines = [line["text"] for line in self.build.call("sourceLines")["lines"]]
        if not moving_candidates(lines) or conditions.stationary_off == "moving scored better":
            if before:
                conditions.moving = False
                self.settle()
            return before
        conditions.moving = False
        Search.settle_arm(self)
        standing, standing_dps = self.build.score, self.build.objective.dps(self.build.stats)
        still = dict(self.build.stats)
        conditions.moving = True
        Search.settle_arm(self)
        held = Search.walk_held(self, still) if WALK_PER_SKILL else []  # (a stand-in search too)
        walking, walking_dps = self.build.score, self.build.objective.dps(self.build.stats)
        if walking <= standing + EPSILON:
            objective.moving_scales, objective.moving_main = {}, 1.0
            conditions.moving = False
            self.settle()
        elif held:
            self.play_notes["moving_held"] = {
                "label": "\"While moving\" lines not counted for skills you can't use while moving",
                "value": ", ".join(held[:6]) + (" ..." if len(held) > 6 else ""),
                "basis": "walking is chosen for the skills usable while moving (the game's UsableWhileMoving type or "
                         "can_perform_skill_while_moving) and the skills they or other events trigger; these are scored "
                         "standing (their own reading with the walking box off)", "confidence": "theory"}
        chosen = "walking" if conditions.moving else "standing"
        self.play_notes["moving"] = {
            "label": f"Walk while attacking or casting: {'yes' if conditions.moving else 'no'}",
            "value": f"{walking_dps if conditions.moving else standing_dps:,.0f} DPS",
            "basis": f"the build's \"while moving\" lines: {walking_dps:,.0f} DPS walking all fight, {standing_dps:,.0f} "
                     f"standing while using skills; {chosen} scores higher (full score, defence floors and sustain "
                     f"included); the movement-speed penalty while using skills isn't scored", "confidence": "theory"}
        return conditions.moving != before

    def walk_held(self, still: dict) -> list[str]:
        """(SEARCHB38, WALK_PER_SKILL) With the walking box on (the build settled walking) and `still` the stats read
        standing: each Full DPS entry of a skill that can't be used while moving and isn't triggered gets its standing
        reading back (objective.moving_scales, standing / walking per (name, source)), and the main-skill score the same
        for such a main (objective.moving_main); the score is read again. An entry whose skill can't be told (no types,
        not an active skill of the build) takes the LOWER of its two readings. Returns the skills held."""
        from builder.search import pob_audit2
        from builder.search.context import skill_types_of

        objective, build = self.build.objective, self.build
        walking = dict(build.stats)
        try:
            active = {s.get("name"): s for s in build.call("activeSkills")["skills"] if s.get("name")}
        except Exception:  # (a stand-in build)
            active = {}

        def movable(name: str | None) -> bool | None:
            if not name:
                return None
            row = active.get(name)
            if row is not None and row.get("triggered"):
                return True  # (a triggered skill fires on its own trigger: it hits while you walk)
            try:
                types = skill_types_of(self.ctx, name)
            except Exception:
                types = []
            if not types and row is None:
                return None
            return pob_audit2.usable_while_moving(name, types)

        def amounts(stats: dict) -> dict:
            out: dict = {}
            for e in stats.get("SkillDPS") or []:
                key = (e.get("name"), e.get("source"))
                out[key] = out.get(key, 0.0) + number(e.get("dps")) * entry_count(e.get("count"))
            return out

        off, on = amounts(still), amounts(walking)
        scales, held = {}, []
        for (name, source), value in on.items():
            if value <= 0:
                continue
            owner = source or name
            ok = movable(owner)
            standing = off.get((name, source), 0.0)
            if ok is None:
                scale = min(standing, value) / value  # (can't tell: the lower reading)
            elif ok:
                continue
            else:
                scale = standing / value
            if abs(scale - 1.0) > 1e-9:
                scales[(name, source)] = max(scale, 0.0)
                if owner not in held:
                    held.append(str(owner))
        main = getattr(objective, "main_entry", None)
        main_scale = 1.0
        if main and movable(main) is False:
            walk_main, still_main = main_dps(walking), main_dps(still)
            if walk_main > 0:
                main_scale = max(still_main / walk_main, 0.0)
        objective.moving_scales, objective.moving_main = scales, main_scale
        if scales or main_scale != 1.0:
            build.score = objective.score(build.stats)
        return held

    # (SEARCH41; SPEED3's POE2T7883, the manager 25 Nov 00:14) LIFE_AFTER_PRESS: weigh_life ran only inside choose_play,
    # BEFORE the press round chose the rates, and never again: example build 15's damage comes from its pressed
    # Incinerate, so finalize / fresh_score / gate4's fair scoring kept a factor measured on the unpressed build (x1.0873;
    # x1.0018 once measured on the pressed one: an OVERCOUNT of +8.5% on b15's first scoring, its whole -7.9% drift on a
    # second). So it is measured again after each finished-state press round and after final_choices' re-choice.
    def weigh_life(self) -> None:
        """The boss's Low Life is fight-decided (the spec, item 1c): its last 35% of life ("Low Life if it has 35% of its
        Maximum Life or less", KeywordPopups) takes 0.35 / (DPS on Low Life) of the time per unit of life, so the headline is
        the time-weighted 1 / (0.65 / D + 0.35 / D_low) (objective.life_factor). Full Life holds only for the opening hit:
        not weighted (labelled in the guide). One extra recalculation, only for a build with a Low Life line."""
        objective = self.build.objective
        self.play_notes.pop("low_life", None)
        lines = [line["text"] for line in self.build.call("sourceLines")["lines"]]
        objective.life_factor = 1.0
        from builder.search import mecha2  # (RECHECK3D: "You have Executioner", mecha2.EXECUTIONER_LINE's note)
        if (any(LOW_LIFE_LINE.search(t) or mecha2.EXECUTIONER_LINE.search(t) for t in lines)
                or getattr(self.build, "kill_executioner", 0.0) > 0):  # (MISSING6, U90: Guillotine's)
            above = objective.dps(self.build.stats)
            self.build.set_config({"conditionEnemyLowLife": True})
            self.assumptions.apply()
            low = objective.dps(self.build.stats)
            self.build.set_config({"conditionEnemyLowLife": False})
            self.assumptions.apply()
            if above > 0 and low > 0 and abs(low - above) > 0.001 * above:
                share, how = low_life_share(self.build)
                objective.life_factor = 1.0 / (1.0 - share + share * above / low)
                self.play_notes["low_life"] = {
                    "label": "Boss on Low Life (35% of its Life or less), weighted into the DPS",
                    "value": f"x{objective.life_factor:.3f}",
                    "basis": f"{above:,.0f} DPS above, {low:,.0f} on Low Life; the time to kill weighs them "
                             f"{1 - share:.1%} / {share:.1%} of the damage dealt ({how})", "confidence": "theory"}
        self.build.score = objective.score(self.build.stats)

    def part_time(self) -> dict[str, tuple[float, dict]]:
        """The effects on for only part of the fight: var -> (share, info) (_part_time)."""
        return _part_time(self)

    @stage_log.timed("weighing")
    def weigh_uptimes(self) -> None:
        """One weighing (_weigh_uptimes); (PERF192 row 4) the readings finalize's idle engines made for it, side_ahead,
        belong to the state it weighs and go with it however it ends."""
        try:
            Search._weigh_uptimes(self)
        finally:
            self.side_ahead = {}

    def _weigh_uptimes(self) -> None:
        """Effects the build keeps up for only part of the fight (conditions.uptimes: ailments, Onslaught, Arcane Surge,
        Armour Broken, Exposure, the debuffs) count at their real share (the user, 9 Nov 2026). With all of them on the
        DPS is D; one recalculation with effect c off gives r_c = D(c off) / D; the headline is D x the product of
        (u_c + (1 - u_c) x r_c) (objective.uptime_factor): n + 1 calculations, not 2^n, the effects taken as independent
        (labelled: effects that add into one pool, like Shock's and Intimidate's damage taken, interact a little). The
        floors are checked with all of them off at once (floor_without: one more recalculation), each one's time-weighted
        defence kept in its play note. Refreshed each conditions round and reused between them (as weigh_life); exact at finalize."""
        objective = self.build.objective
        if CHARGE_SYNC and getattr(self, "gear", None) is not None:
            # (SEARCH56; MECHC86's POE2T0882 / 0883) the flask / charm charge state read for THIS build before its
            # part-time effects are weighed: Gear.charges was refreshed only by Gear.sync_flasks in the gear round, so a
            # finishing pass weighed flask uptimes from an older build's charge gain (0238: fight 80.6 s vs 58.5 s, Blood
            # of the Warrior 59.9% vs 82.5%; 2b75d's reference 309 s vs 79 s). Done first, before anything is measured,
            # so the weighing reads one state (a slot crossing gear.FLASK_ON switches here, not mid-weighing)
            self.gear.sync_flasks()
        reuse = WEIGH_REUSE and getattr(self, "weigh_reuse_on", False)  # (finalize only: finalize_task sets it)
        start_key = None
        if reuse:
            self._weigh_now = None
            if self._weigh_reuse():  # (PERF190 round 2 row 2: nothing moved past noise since the last one)
                return
            start_key = self._weigh_now if self._weigh_now is not None else self._weigh_key()  # (round 3: WEIGH_KEYS)
        known = _ratios_known(self)  # (SEARCHB49, RATIOS_ONCE)
        objective.uptime_factor, objective.floor_deltas = 1.0, []
        objective.flask_uptime_factor = 1.0  # (FINALIZE11: flasks.FIGHT_FLASK_ONCE, the flask / charm slots' part)
        before = dict(getattr(self, "uptime_cache", None) or {}) if neutral_together_on() else {}  # (PERF192 row 3)
        self.uptime_rows, self.uptime_cache, self.uptime_floor = [], {}, {}
        self.uptime_groups: dict[frozenset[str], float] = {}  # (SEARCH54: effects read together -> their correction)
        for key in [k for k in self.play_notes if k.startswith("uptime:")]:
            del self.play_notes[key]
        effects = _part_time(self)
        if effects:
            on = _models_at_rest(self)
            on_stats = dict(self.build.stats)
            factor = 1.0
            flask_part = 1.0  # (FINALIZE11: the flask / charm slots' share of the factor)
            ratios = []
            left = {var: e for var, e in effects.items() if var not in known}  # (SEARCHB51: RATIOS_ONCE's are read already)
            together = _neutral_together(self, left, before, on_stats, on) if before else {}
            if side_engines.CURRENT is not None and on >= UPTIME_MIN_DPS:  # (PERF192 row 4: finalize's idle engines)
                self.side_ahead = side_engines.ahead(self, effects, on_stats, on, skip=frozenset(together) | frozenset(known))
            for var, (up, info) in sorted(effects.items()):
                if on < UPTIME_MIN_DPS:  # (SEARCH48: near-zero DPS, the ratios are noise: no weighing)
                    continue
                if var in known:  # (RATIOS_ONCE)
                    ratio, deltas = known[var]
                    off_stats = {**on_stats, **{k: number(on_stats.get(k)) + d for k, d in deltas.items()}}
                    self.ratios_reused = getattr(self, "ratios_reused", 0) + 1
                else:
                    ratio, deltas, off_stats = together.get(var) or _without(self, var, info, on_stats, on)
                self.uptime_cache[var] = (ratio, deltas)
                share = 1.0 if info.get("in_stats") else up + (1.0 - up) * bounded_ratio(ratio)  # (LEDGER_VAR: in PoB's stats)
                factor *= share
                if var.startswith(FLASK_VAR):
                    flask_part *= share
                if not info.get("in_stats"):
                    ratios.append(ratio)
                floors = _uptime_floor_rows(self, var, up, on_stats, off_stats, deltas)
                defence = "; ".join(f"{label} {a:,.4g} with it, {b:,.4g} without, {w:,.4g} "
                                    f"time-weighted (the floors are checked with "
                                    f"every part-time effect off)" for label, a, b, w in floors[:3])
                self.uptime_rows.append({"var": var, "label": info["label"], "uptime": up, "ratio": ratio, "factor": share,
                                         "defence": defence,
                                         # (SEARCH57: bounded_ratio; the row says when its ratio was not credited)
                                         "ratio_above_1": UPTIME_BOUND and ratio > 1.0})
                self.play_notes[f"uptime:{var}"] = {
                    "label": f"{info['label']}: up {up:.0%} of the fight, counted at that share",
                    "value": f"x{share:.3f}",
                    "basis": f"{on:,.0f} DPS with it, {on * ratio:,.0f} without; the effects are weighed as independent "
                             f"of each other" + (f". Defences: {defence}" if defence else ""),
                    "confidence": uptime_confidence(getattr(self, "conditions", None), var)}
            shared = _weigh_shared_flags(self, effects, on_stats, on)
            factor *= shared
            factor *= _weigh_or_groups(self, effects, on_stats, on)  # (SEARCH51: A48-14 / A48-16)
            objective.uptime_factor = capped_uptime_factor(factor, ratios)  # (SEARCH48: never past the best state)
            objective.flask_uptime_factor = flask_part * shared  # (FINALIZE11: the flask slots and their shared flags)
            objective.floor_deltas = self.floor_without({var: up for var, (up, _) in effects.items()}, on_stats)
        self.build.score = objective.score(self.build.stats)
        # (SEARCH52; RAMP2's ask, the manager 1 Dec 00:19) the last WEIGHED headline, for fight_ramp.real_fight: at its
        # evidence step objective.dps holds no part-time weighing yet (RAMP1's gap: 2b75e read 184,496 vs 140,630)
        self.build.weighed_dps = objective.dps(self.build.stats)
        self._ratios_at = _ratio_state(self) if effects else None  # (SEARCHB49, RATIOS_ONCE)
        if reuse:
            self._weigh_mark(effects, start_key, on if effects else None)

    def _weigh_key(self) -> tuple | None:
        """(PERF190, WEIGH_REUSE) What a weighing's reuse must find unchanged: the build's PoB code (items, tree, gems,
        configuration: a hash of exportXml) and settle_shape (the main choice, presses, the assumption mods' shapes).
        None for a stand-in without them."""
        import hashlib

        if not callable(getattr(self, "settle_shape", None)):
            return None
        xml = (self.build.call("exportXml") or {}).get("xml") or ""
        if weigh_inputs_on():
            xml = CALCULATED_ROWS.sub("", xml)
        return hashlib.blake2b(xml.encode("utf-8", "replace"), digest_size=16).hexdigest(), self.settle_shape()

    def _weigh_mark(self, effects: dict, start_key: tuple | None = None, on: float | None = None) -> None:
        """(PERF190, WEIGH_REUSE) Remember the weighing just made: its keys, score, DPS and each effect's uptime.
        (Round 3, WEIGH_KEYS) Its key at both ends, `start_key` taken before it switched anything: one build's exportXml
        reads differently after its effects were switched off and on again (a configuration box written out where it
        was left unset), and the next weighing may start from either form: POE2T35466's finish pass weighed the same
        build twice (each effect's ratio the same to 6 decimals) and the second key matched only the first's start."""
        objective = self.build.objective
        key = self._weigh_key() if any(not info.get("in_stats") for _, info in effects.values()) else None
        keys = [] if key is None else [key] + ([start_key] if start_key is not None and start_key != key else [])
        self._weigh_last = None if key is None else {
            "key": key, "keys": keys, "score": self.build.score, "dps": objective.dps(self.build.stats), "on": on,
            "ups": {var: up for var, (up, _) in effects.items()},
            "in_stats": {var for var, (_, info) in effects.items() if info.get("in_stats")},
            "state": (objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas)}
        self.weigh_reused = getattr(self, "weigh_reused", 0)

    def _weigh_reuse(self) -> bool:
        """(PERF190 round 2 row 2, WEIGH_REUSE) Keep the last weighing when the build is the same within noise since it:
        the same _weigh_key, the same part-time effects, the score (still under the last weighing's factors) and the DPS
        moved by under EPSILON, and every effect's uptime moved so little that its share u + (1 - u) x r moves by under
        EPSILON (|du| x |1 - r|, r its last ratio; the score doesn't hold the uptimes). The weighing's rows, notes, factors
        and floors stay as they are and the score is read again. THE USER's 19 Dec build: ~60 s a weighing (PERF189 /
        PERF190's POE2T35446 / 35452: the finish pass's conditions round weighs, then its "uptimes" step weighs the same
        state again). True when reused."""
        last = getattr(self, "_weigh_last", None)
        if not last:
            return False
        build, objective = self.build, self.build.objective
        now = (objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas)
        if now != last["state"] and not WEIGH_FACTORS:
            return False  # (something set the factors since: a restore, another weighing path)
        effects = _part_time(self)
        if set(effects) != set(last["ups"]):
            return False
        for var, (up, _) in effects.items():
            if var in last["in_stats"]:
                continue
            ratio = bounded_ratio((self.uptime_cache.get(var) or (1.0,))[0])
            if abs(up - last["ups"][var]) * abs(1.0 - ratio) >= EPSILON:
                return False
        # (round 3, WEIGH_FACTORS) the build read under the last weighing's own factors: follow_uptimes (each settle) puts
        # its estimate in between (the round's ratios, no shared-flag / either-or corrections), which is no change of
        # the build; a reuse puts the weighing's factors back
        at_rest = WEIGH_FACTORS and WEIGH_REST and last.get("on")
        if at_rest:  # (WEIGH_REST: the key first, the models brought to rest after it, as the weighing would)
            self._weigh_now = self._weigh_key()
            if self._weigh_now not in last.get("keys", [last["key"]]):
                return False
            objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = 1.0, 1.0, []
            on = _models_at_rest(self)
            objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = last["state"]
            if abs(on - last["on"]) > EPSILON * abs(last["on"]):
                objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = now
                return False
            score = objective.score(build.stats)
            dps = objective.dps(build.stats)
        else:
            objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = last["state"]
            score = objective.score(build.stats)
            dps = objective.dps(build.stats)
            if abs(score - last["score"]) >= EPSILON or abs(dps - last["dps"]) > EPSILON * abs(last["dps"]):
                objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = now
                return False
            self._weigh_now = self._weigh_key()
            if self._weigh_now not in (last.get("keys", [last["key"]]) if WEIGH_FACTORS else [last["key"]]):
                objective.uptime_factor, objective.flask_uptime_factor, objective.floor_deltas = now
                return False
        build.score = score
        build.weighed_dps = dps
        self.weigh_reused = getattr(self, "weigh_reused", 0) + 1
        return True

    def floor_without(self, live: dict, on_stats: dict | None) -> list[dict]:
        """The stats that change with every part-time effect off at once (the floors count an effect only at full uptime,
        the user, 9 Nov 2026: one recalculation, not one per effect, so two effects that each carry part of a floor
        can't hide each other). Cached per set of effects until the next conditions round (trials flip effects on and
        off: a one-entry cache recalculated at every flip); one effect reuses its own deltas (uptime_cache)."""
        names = frozenset(live)
        if not names:
            return []
        if len(names) == 1 and next(iter(names)) in self.uptime_cache:
            deltas = self.uptime_cache[next(iter(names))][1]
            return [deltas] if deltas else []
        if names not in self.uptime_floor:
            stats = dict(self.build.stats) if on_stats is None else on_stats
            effects = _part_time(self)
            infos = {var: effects[var][1] for var in names if var in effects}
            states = [_all_off(self, infos, stats)]
            # (POBAFIX3, the manager's 06:39 ruling: objective.NEGATED_BOX_LINES' note) a box the build reads negated:
            # the two mixed states too, so every benefit can be off and every cost on (one box alone needs neither: its
            # off state and the build as it is are the two; Objective.deficits reads each floor at its worst)
            maybe = [v for v in infos if v in NEGATED_BOX_LINES or v.startswith(FLASK_VAR)]
            negated = negated_boxes(infos, _floor_texts(self), FLASK_VAR) if maybe and len(infos) > 1 else set()
            if negated and len(negated) < len(infos):
                states.append(_all_off(self, {v: i for v, i in infos.items() if v not in negated}, stats))
                states.append(_all_off(self, {v: i for v, i in infos.items() if v in negated}, stats))
            self.uptime_floor[names] = [d for d in states if d]
        return list(self.uptime_floor[names])

    def choose_play(self) -> bool:
        """The play-style choices and fight weights (play_guide's spec): distance, standing still, Low Life."""
        held = play_choices(self) if play_once_on() else None  # (PERF192 row 3: play_settled)
        self.play_made = None
        moving = getattr(self.conditions, "moving", False)  # (choose_stationary's trial sets it off; choose_moving chooses)
        changed = skipped = False
        for name in PLAY_CHOICES:
            if fine_turns.play_made(self, name):  # (U330 C; OFF: none)
                skipped = True
                continue
            made = getattr(self, name)() or (name == "choose_moving" and self.conditions.moving != moving)
            changed = made or changed
            fine_turns.play_making(self, name, made)
        self.weigh_life()
        self.note_curse_reach()
        if held is not None and not skipped and play_choices(self) == held:
            self.play_made = (held, self.build.objective.dps(self.build.stats))
        return changed

    def note_curse_reach(self) -> None:
        """(SEARCH62, gems.CURSE_REACH) The play guide's note for curses the search skipped because their usable gem level
        can't curse the boss (Gems.curse_short: the cap, the boss's level, what the gem level that lifts it needs), so a
        player who wants one knows what's short. Only curses the build doesn't hold (a held one is the models' to read)."""
        self.play_notes.pop("curse_reach", None)
        short = getattr(self.gems, "curse_short", None) or {}
        if not short:
            return
        held = {g["name"] for group in self.build.groups() for g in group["gems"]}
        lines = [text for name, text in sorted(short.items()) if name not in held]
        if lines:
            self.play_notes["curse_reach"] = {
                "label": "Curses left out: their gem level can't curse the boss",
                "value": f"{len(lines)} curse(s)",
                "basis": "; ".join(lines),
                "confidence": "game data (the curse gems' level cap per gem level, read at PoB's level for this build)"}

    def choose_remnant_walk(self) -> bool:
        """(MECHC67, the manager 26 Nov 11:47; assumptions.TARGET_REMNANTS' note) For a moving build beyond reach of the
        Remnants its hits make at the boss, walking in for them (their recovery, for the walking time's DPS) or leaving
        them is a play strategy: both tried, the higher full score kept (defence floors included), ties to walking in;
        the play note gives both DPS. True if the choice changed."""
        from builder.search import assumptions as assumptions_module

        attr = getattr(assumptions_module, "TARGET_SKIP", None)
        if attr is None:
            return False
        objective = self.build.objective
        before = bool(getattr(objective, attr, False))
        self.play_notes.pop(attr, None)
        if not getattr(self.build, "target_walk_offered", False):
            if before:  # (no longer offered: back to the default)
                setattr(objective, attr, False)
                self.settle()
                return True
            return False
        kept, kept_dps = self.build.score, objective.dps(self.build.stats)
        setattr(objective, attr, not before)
        self.settle()
        trial, trial_dps = self.build.score, objective.dps(self.build.stats)
        better = trial > kept + EPSILON  # (ties keep the current choice)
        if not better:
            setattr(objective, attr, before)
            self.settle()
        chosen = (not before) if better else before
        walk_dps, skip_dps = (trial_dps, kept_dps) if before else (kept_dps, trial_dps)
        self.play_notes[attr] = {
            "label": ("Leave the Remnants made at the boss" if chosen else "Walk in for the Remnants made at the boss"),
            "value": f"{(skip_dps if chosen else walk_dps):,.0f} DPS",
            "basis": (f"walking in for them: {walk_dps:,.0f} DPS with their recovery; leaving them: {skip_dps:,.0f} DPS "
                      "without it (the search's choice on the full score, defence floors included; see 'Remnants made "
                      "at the boss: collected')"),
            "confidence": "theory"}
        return chosen != before

    def choose_remnant_press(self) -> bool:
        """(MECHR61 row 2; assumptions.REMNANT_READS' note) How often to press a Snap, Frost Bomb or Living Bomb kept
        outside Full DPS for its Infusions is a play strategy: each press takes the main skill's time, and the readers get
        the Infusions of the presses made. Each source the last pass charged (REMNANT_PRESS_OFFERED), one at a time: from
        its rate now, one step of assumptions.REMNANT_PARTS after another while the full score doesn't fall (the fewer
        presses on a tie), else upwards while it rises, each at its own settled reading. The play note gives the DPS never
        pressing it and at the kept rate. True if a choice changed."""
        from builder.search import assumptions as assumptions_module

        attr, parts = assumptions_module.REMNANT_PRESS, assumptions_module.REMNANT_PARTS
        build, objective = self.build, self.build.objective
        before = dict(getattr(objective, attr, None) or {})
        self.play_notes.pop(attr, None)
        offered = dict(getattr(build, assumptions_module.REMNANT_PRESS_OFFERED, None) or {})
        choice = {n: p for n, p in before.items() if n in offered}

        def settle_at(name: str, part: float) -> tuple[float, float]:
            # (settled to rest: the conditions' readers take a choice a pass behind, and an ailment Snap consumes comes back)
            choice[name] = part
            setattr(objective, attr, dict(choice))
            return self._guarded_rest(f"{name} pressed at {part:.0%} for its Infusions")

        if choice != before:  # (no longer read, or in Full DPS now: its choice goes)
            setattr(objective, attr, dict(choice))
            self.settle()
        said = []
        for name in sorted(offered):
            at = min(range(len(parts)), key=lambda i: abs(parts[i] - choice.get(name, parts[-1])))
            start = parts[at]
            tried = {at: settle_at(name, start)}
            best = here = at
            for step in (-1, 1):
                while 0 <= here + step < len(parts):
                    here += step
                    tried[here] = settle_at(name, parts[here])
                    if tried[here][0] < tried[best][0] - EPSILON or (step > 0 and tried[here][0] <= tried[best][0] + EPSILON):
                        break
                    best = here
                if best != at:
                    break
                here = at
            if 0 not in tried and parts[best] > 0:  # (the "without it" row)
                tried[0] = settle_at(name, parts[0])
                here = 0
            if here != best or choice.get(name, parts[-1]) != parts[best]:
                settle_at(name, parts[best])
            if parts[best] >= 1.0:  # (the default: no choice to keep)
                choice.pop(name, None)
                setattr(objective, attr, dict(choice))
            said.append((name, parts[best], tried[best][1], tried.get(0, tried[best])[1]))
        if said:
            self.play_notes[attr] = {
                "label": "; ".join((f"Press {n} for its Infusions" + ("" if p >= 1.0 else f" at {p:.0%} of the most you can"))
                                   if p > 0 else f"Don't press {n} for its Infusions" for n, p, _, _ in said),
                "value": "; ".join(f"{with_it:,.0f} DPS" for _, _, with_it, _ in said),
                "basis": "; ".join(f"{n}: never pressed {none:,.0f} DPS, as kept {with_it:,.0f} DPS" for n, _, with_it, none in said)
                         + " (each press takes time from the main skill; the search's choice on the full score, defence "
                           "floors included)",
                "confidence": "theory"}
        return choice != before

    def choose_communion_feed(self) -> bool:
        """(ITEMS11; flasks.COMMUNION_FEED's note) With Vile Communion and a Mana Flask (build.communion_offered), drinking
        the flask or feeding its charges to the amulet is a play strategy: both tried, the higher full score kept (defence
        floors included: feeding gives up the flask's Mana), ties to drinking; the play note gives both DPS. True if the
        choice changed."""
        from builder.search import flasks as flasks_module

        attr = flasks_module.COMMUNION_FEED
        objective = self.build.objective
        before = bool(getattr(objective, attr, False))
        self.play_notes.pop(attr, None)
        if not getattr(self.build, "communion_offered", False):
            if before:  # (no longer offered: back to drinking)
                setattr(objective, attr, False)
                self.settle()
                return True
            return False
        kept, kept_dps = self.build.score, objective.dps(self.build.stats)
        setattr(objective, attr, not before)
        self.settle()
        trial, trial_dps = self.build.score, objective.dps(self.build.stats)
        better = trial > kept + EPSILON  # (ties keep the current choice)
        if not better:
            setattr(objective, attr, before)
            self.settle()
        chosen = (not before) if better else before
        feed_dps, drink_dps = (trial_dps, kept_dps) if not before else (kept_dps, trial_dps)
        self.play_notes[attr] = {
            "label": ("Hold the Mana Flask at half for Vile Communion (don't drink it)" if chosen
                      else "Drink the Mana Flask (Vile Communion takes nothing)"),
            "value": f"{(feed_dps if chosen else drink_dps):,.0f} DPS",
            "basis": (f"feeding its charges to Vile Communion: {feed_dps:,.0f} DPS, no Mana from the flask; drinking it: "
                      f"{drink_dps:,.0f} DPS (the search's choice on the full score, defence floors included; see "
                      "'Vile Communion: Mana Flask charges for Chaos damage over time')"),
            "confidence": "theory"}
        return chosen != before

    def choose_free_drink(self) -> bool:
        """(U452; flasks.FREE_FLASK's note) Cradle of Blood needs no charges: drunk as each Bloodwell ends it gives the most of those, drunk
        every second it sets your "when you use a Flask" lines off that often. Where your Life costs fill it (build.bloodwell_seconds) both
        are tried, the higher full score kept, ties to the choice held. The play note gives both DPS. True if the choice changed."""
        from builder.search import flasks as flasks_module

        attr, objective = flasks_module.FREE_DRINK, self.build.objective
        before = bool(getattr(objective, attr, False))
        self.play_notes.pop(attr, None)
        if not number(getattr(self.build, "bloodwell_seconds", 0.0)):
            if before:  # (no Bloodwell to hold: every second is the way it is drunk then)
                setattr(objective, attr, False)
                self.settle()
                return True
            return False
        kept, kept_dps = self._guarded_rest("Cradle of Blood as it is drunk")
        setattr(objective, attr, not before)
        trial, trial_dps = self._guarded_rest("Cradle of Blood the other way")
        better = trial > kept + EPSILON
        if not better:
            setattr(objective, attr, before)
            self._guarded_rest("Cradle of Blood as it was")
        chosen = (not before) if better else before
        often_dps, held_dps = (kept_dps, trial_dps) if before else (trial_dps, kept_dps)
        self.play_notes[attr] = {
            "label": "Drink Cradle of Blood every second" if chosen else "Drink Cradle of Blood as each Bloodwell ends",
            "value": f"{(often_dps if chosen else held_dps):,.0f} DPS",
            "basis": (f"as each Bloodwell ends: {held_dps:,.0f} DPS; every second, for the lines that a drink sets off: {often_dps:,.0f} DPS "
                      "(the search's choice on the full score, defence floors included)"),
            "confidence": "theory"}
        return chosen != before

    def choose_pool_keep(self) -> bool:
        """(U425; mana_curve.SPENT's note) Where Mana both pays for the casts and takes part of each hit, or Life pays for them, and the
        casts take more than comes back (build.pool_keep_offered): spend the full pool on casts, or cast only as fast as it comes back and
        keep it full for the hits. Both tried, the higher full score kept (survival included), ties to the choice held. The play note gives
        both DPS. True if the choice changed."""
        from builder.search import mana_curve, models as models_module

        attr, objective = mana_curve.KEEP, self.build.objective
        before = bool(getattr(objective, attr, False))
        self.play_notes.pop(attr, None)
        sources = getattr(self.build, "recovery_sources", None) or {}
        pools = [name for name, key in (("Mana", models_module.MANA_MISSING), ("Life", models_module.LIFE_MISSING)) if key in sources]
        if not getattr(self.build, "pool_keep_offered", False) or not pools:
            if before:  # (no longer offered: back to casting freely)
                setattr(objective, attr, False)
                self.settle()
                return True
            return False
        pool = " and ".join(pools)
        kept, kept_dps = self._guarded_rest(f"{pool} as it is played")
        setattr(objective, attr, not before)
        trial, trial_dps = self._guarded_rest(f"{pool} the other way")
        better = trial > kept + EPSILON
        if not better:
            setattr(objective, attr, before)
            self._guarded_rest(f"{pool} as it was")
        chosen = (not before) if better else before
        full_dps, free_dps = (kept_dps, trial_dps) if before else (trial_dps, kept_dps)
        self.play_notes[attr] = {
            "label": (f"Cast only as fast as your {pool} comes back" if chosen else f"Spend your {pool} on casts from the start"),
            "value": f"{(full_dps if chosen else free_dps):,.0f} DPS",
            "basis": (f"casting freely: {free_dps:,.0f} DPS, and the {pool} spent protects you no more; only as fast as it comes back: "
                      f"{full_dps:,.0f} DPS with the full pool taking its part of each hit (the search's choice on the full score, "
                      "survival included)"),
            "confidence": "theory"}
        return chosen != before

    def choose_roll_pace(self) -> bool:
        """(R10 MAP4; THE USER 12 Dec: "if a build requires you to dodge roll you're going to do it more often") A build
        whose dodge-timed readers read it as relying on rolling (assumptions.roll_rate sets ROLL_PACE_OFFERED) rolls on
        purpose every models.DODGE_EVERY s (THE USER's default); rolling faster (assumptions.roll_paces: down to the roll's own duration, the manager 18:38) is a play
        strategy: each tried, the higher full score kept (defence floors included; the extra rolls charged as time away
        from the main skill, assumptions.roll_pace_charge), ties to the slower pace. The play note gives "without it /
        with it": the DPS at the default pace and at the chosen one. True if the choice changed."""
        from builder.search import assumptions as assumptions_module
        from builder.search import models as models_module

        attr = assumptions_module.ROLL_PACE
        objective = self.build.objective
        before = getattr(objective, attr, None)
        self.play_notes.pop(attr, None)

        def settle_at(pace) -> None:
            # (R10 MAP4 pass 16, probe POE2T24527 / 24528: a settle runs ONE models pass, read under the last pass's
            # mods, so one settle after a pace change still carries the previous pace (Fury of the Mountain + Cast on
            # Dodge: 10.6 DPS back at the default after trying 0.75 s, 12.5 at its own fixed point). Each pace is
            # settled until its score holds (ROLL_PACE_SETTLES at most), so the paces are compared, and the kept one
            # scored, each at its own reading, not in the order they were tried.)
            setattr(objective, attr, pace)
            last = None
            for _ in range(ROLL_PACE_SETTLES):
                self.settle()
                score = self.build.score
                if last is not None and abs(number(score) - number(last)) <= EPSILON:
                    break
                last = score

        if not getattr(self.build, assumptions_module.ROLL_PACE_OFFERED, False):
            if before is not None:  # (no longer offered: back to the default)
                settle_at(None)
                return True
            return False
        settle_at(None)
        best, best_score = None, self.build.score
        default_dps = objective.dps(self.build.stats)
        # (U426: rolling feeds Mountain's Wake alone: the default is to move only when the fight makes you)
        slams = assumptions_module.mountain_pace(self.build) > 0 and not assumptions_module.roll_fed(self.build, chosen=False)
        tried = [("moving only when the fight makes you" if slams else f"every {models_module.DODGE_EVERY:g} s (the default)")
                 + f": {default_dps:,.0f} DPS"]
        best_dps = default_dps
        paces = list(assumptions_module.roll_paces(self.build))
        # (MECHR43, assumptions.ROLL_PACE_NONE: not rolling on purpose is a play too, kept only when strictly better;
        # not with Cast on Dodge, a skill used by rolling)
        if not slams and not assumptions_module.roll_reliant(self.build, [], chosen=False):
            paces.append(assumptions_module.ROLL_PACE_NONE)
        for pace in paces:
            settle_at(pace)
            dps = objective.dps(self.build.stats)
            tried.append(("no rolls on purpose (only the fight's own)" if pace == assumptions_module.ROLL_PACE_NONE
                          else f"every {pace:g} s") + f": {dps:,.0f} DPS")
            if self.build.score > best_score + EPSILON:
                best, best_score, best_dps = pace, self.build.score, dps
        settle_at(best)
        if best == assumptions_module.ROLL_PACE_NONE:
            self.play_notes[attr] = {
                "label": "Don't dodge roll on purpose for the roll lines",
                "value": f"{best_dps:,.0f} DPS",
                "basis": ("the build's roll lines feed on its dodge rolls, but the time rolling on purpose takes from the "
                          "main skill costs more than they give: it rolls only for the fight (its dodged hits, the walk "
                          "between map packs); " + "; ".join(tried) + " (the search's choice on the full score, defence "
                          f"floors included). Without it (rolling every {models_module.DODGE_EVERY:g} s): "
                          f"{default_dps:,.0f} DPS; with it: {best_dps:,.0f} DPS"),
                "confidence": "theory"}
            return best != before
        if slams:
            self.play_notes[attr] = {
                "label": ("Don't move on purpose for Mountain's Wake" if best is None else
                          f"Move on purpose for Mountain's Wake: as long as a dodge roll, every {best:.3g} s"),
                "value": f"{best_dps:,.0f} DPS",
                "basis": ("Kaom's Roots bank Crushing Pressure while you stand and spend it in slams while you move, round the "
                          "boss by a roll or on foot; your main skill stops for it. " + "; ".join(tried) + " (the search's choice "
                          f"on the full score, defence floors included). Without it: {default_dps:,.0f} DPS; with it: "
                          f"{dps:,.0f} DPS"),
                "confidence": "theory"}
            return best != before
        shown = float(f"{assumptions_module.roll_pace(self.build):.3g}")  # (U415: no faster than the Stags' Attacks can use)
        self.play_notes[attr] = {
            "label": f"Dodge roll on purpose every {shown:g} s",
            "value": f"{best_dps:,.0f} DPS",
            "basis": ("the build's roll effects feed on (or are set by) its dodge rolls, so it rolls on purpose; "
                      + "; ".join(tried) + " (the search's choice on the full score, defence floors included; rolls "
                      "on purpose charged as time away from the main skill, except those that dodge the fight's own "
                      "hits or are the walk between map packs: AUDIT92 A67-260). Without it (the default pace): "
                      f"{default_dps:,.0f} DPS; with it: {best_dps:,.0f} DPS"),
            "confidence": "theory"}
        return best != before

    def choose_curse_lapse(self) -> bool:
        """Letting a hand-cast curse run out before each recast is a play strategy (MECH75's model, models.CURSE_LAPSE;
        the manager, 15 Nov 01:01): with Withering Hex ("Non-Cursed enemies you Curse have 5 Withered stacks inflicted on
        them") each recast that finds the boss uncursed applies its stacks, against some of the curse's uptime. Each
        curse conditions.curse_lapse_candidates offers (none without Withering Hex) is tried played so and kept up, one at
        a time, and the higher full score kept (defence floors included); the play note says which and both DPS.
        Returns True if the choice changed. (Before MECH75's model is on the branch: nothing to choose.)"""
        from builder.search import conditions as conditions_module, models as models_module

        candidates_of = getattr(conditions_module, "curse_lapse_candidates", None)
        attr = getattr(models_module, "CURSE_LAPSE", None)
        if candidates_of is None or attr is None:
            return False
        objective = self.build.objective
        before = set(getattr(objective, attr, None) or ())
        self.play_notes.pop("curse_lapse", None)
        texts = [line["text"] for line in self.build.call("sourceLines")["lines"]]
        names = candidates_of(self.build, texts)
        chosen = before & set(names)
        if chosen != before:  # (a curse no longer offered: Withering Hex or the curse is gone)
            setattr(objective, attr, set(chosen))
            self.settle()
        if not names:
            return chosen != before
        for name in sorted(names):
            kept = self.build.score
            trial = chosen ^ {name}
            setattr(objective, attr, set(trial))
            self.settle()
            if self.build.score > kept + EPSILON:
                chosen = trial
            else:
                setattr(objective, attr, set(chosen))
                self.settle()
        if chosen:
            played = objective.dps(self.build.stats)
            setattr(objective, attr, set())
            self.settle()
            kept_up = objective.dps(self.build.stats)
            setattr(objective, attr, set(chosen))
            self.settle()
            self.play_notes["curse_lapse"] = {
                "label": f"Let {', '.join(sorted(chosen))} run out before each recast",
                "value": f"{played:,.0f} DPS",
                "basis": f"Withering Hex: each recast lands on an uncursed boss and applies its Withered stacks; "
                         f"{played:,.0f} DPS played so, {kept_up:,.0f} keeping the curse up (the recast lands "
                         f"{getattr(models_module, 'CURSE_LAPSE_GAP', 0.5):g} s after it runs out: LOW, the player's timing)",
                "confidence": "theory"}
        return chosen != before

    def conditions_round(self) -> None:
        """A conditions round (_conditions_round), then the partial uptimes weighed (weigh_uptimes)."""
        self._conditions_round()
        self.weigh_uptimes()
        fine_turns.play_through(self)

    def _conditions_round(self) -> None:
        """Resolve, and choose the calculated skill and stat set again: which one scores best
        changes as the rest of the build grows (Explosive Spear's explosion overtakes its spear).
        Gems whose usage requirement lost its source go first (builder/search/usage.py)."""
        chosen = False
        if self.choose_play():
            self.gems.choose_active_skill()
            chosen = True
        if self.gems.drop_unusable():
            return  # it resolved, which chose the stat set again
        if not self.resolve():
            if CONDITIONS_CHOOSE_ONCE and chosen and getattr(self, "choose_once_on", False):
                return  # (PERF190 round 3: chosen just now, on the state the settle found unchanged)
            self.gems.choose_active_skill()

    # Blocks ------------------------------------------------------------------------------------

    def held_short(self) -> set[str]:
        """(SEARCHB41 row 1, HELD_LIMITS) The game limits finalize was handed meeting (self.held_limits) that the build
        is short of now."""
        held = getattr(self, "held_limits", None)
        if not held:
            return set()
        try:
            return {label for label, _, hard in self.build.objective.deficits(self.build.stats) if hard is True} & held
        except (AttributeError, TypeError):
            return set()

    def step(self, phase: str, fn, *args) -> bool:
        halves = getattr(self, "halves", None)
        if halves is not None:  # (MISSING6, U104)
            halves.before_step(phase)
        self.build.phase = phase
        turn_notes.had(self, phase)  # (U330 F; OFF)
        before, evals, started = self.build.score, self.build.evals, clock.now()
        stopped = False
        held = getattr(self, "held_limits", None)
        guard = (self.build.snapshot(), self.held_short()) if held else None  # (HELD_LIMITS: finalize only)
        try:
            with stage_log.stage(self.build, phase, self.deadline):  # (U330: a line for each stage; OFF)
                fn(*args)
            if guard is not None and (broken := self.held_short() - guard[1]):
                # (SEARCHB41 row 1, HELD_LIMITS) the step left the build short of a game limit finalize was handed
                # meeting: undone, whatever it gained (POE2T35494: finalize's gear step swapped the Body Armour's
                # "+32 to Dexterity" for "+60 to Spirit", +4.85, and the build went out at Dex 71 / 86)
                self.build.restore(guard[0])
                undone = self.__dict__.setdefault("held_undone", [])
                undone.append(f"{phase}: {', '.join(sorted(broken))}")
        except OutOfTime:
            stopped = True
            raise
        finally:
            now = clock.now()
            entry = self.timing.setdefault(phase, [0.0, 0, 0.0])
            entry[0] += now - started
            entry[1] += self.build.evals - evals
            # (a step the hard stop cut ends inside a trial: its score isn't the build's, which goes back to the last
            # boundary; counted, it showed as losses of ln 10-13 in steps that keep only gains, POE2T205)
            if not stopped:
                entry[2] += self.build.score - before
                self.task_steps += 1
            if self.deadline is not None and now > self.deadline:
                self.overrun[phase] = round(max(self.overrun.get(phase, 0.0), now - max(started, self.deadline)), 2)
        if coarse_fill.on() and one_part(self) is None:  # (SEARCHB34, the manager 19 Dec 04:58: a socket this step opened is refilled at once)
            coarse_fill.refill(self, phase)
        gained = self.build.score > before + EPSILON
        if halves is not None and halves.after_step(phase, clock.now() - started, self.build.evals - evals,
                                                    self.build.score != before):
            gained = False  # (MISSING6, U104: a reading of both sides was due, the true score fell, the step is undone)
        if self.deadline is not None and (self.boundary is None or self.build.score != before):
            self.boundary = self.build.snapshot()
            # The hard stop is armed once a step has finished: before that there is no boundary to go back to, and a
            # stop inside a fresh build's first gear round (it takes longer than a 60 s probe) handed on a half-done
            # state; all five of a gate run's lines then stuck at 15K with no main group (POE2T194, x0.09)
            self.build.stop_at = self.stop_at
        elif (STOP_REARM and self.deadline is not None and getattr(self, "stop_at", None) is not None
              and self.build.stop_at is None and getattr(self.build, "stopped", False)):
            # (PERF188 rows 1-2: the hard stop fires once (Build.tick clears it); a step that caught it with a broad
            # `except Exception` returned as if whole, and the rest of the task ran with no stop: POE2T35041's probe
            # task's ascendancy step ran 127.65 s past its deadline. Re-armed: past the stop already, the next
            # evaluation raises again, Search.run goes back to this boundary. A step that changed the score is re-armed
            # above.) POE2_SEARCH_STOP_REARM=0: as before
            self.build.stop_at = self.stop_at
            swallowed = self.__dict__.setdefault("stops_swallowed", {})
            swallowed[phase] = swallowed.get(phase, 0) + 1
        return gained

    def checkpoint(self) -> None:
        """A step's commit that leaves the build whole (the tree's kept passive): the hard stop goes back here, not to
        the step's start. A probe's tree step cut by the stop lost all it had allocated (POE2T225: 23 s, 1,740
        evaluations, gain 0; the five lines started round 1 at 7.8K and ended x0.46)."""
        keeping = getattr(self, "keeping", None)  # (U330: kept_stop's step; None with its switches off)
        if self.deadline is not None and self.build.stop_at is not None:
            self.boundary = self.build.snapshot()
            if keeping is not None:
                keeping[:] = [self.boundary]
        elif keeping is not None:
            keeping[:] = [self.build.snapshot()]

    def blocks(self, deadline: float) -> bool:
        """One pass over every block. Full sweeps (every support in every slot, every item, every
        ascendancy allocation) run every SWEEP_EVERY passes or after a kick touched that block;
        passes in between rescore shortlists."""
        resume = self.resume_step if PERSIST_LINES else None
        if resume is not None:  # (M1: the line's pass goes on where its last task stopped)
            sweep = self.resume_sweep
        else:
            sweep = (self.line_passes if PERSIST_LINES else self.passes) % SWEEP_EVERY == 0
            self.line_passes += 1
        self.resume_step, self.resume_sweep = None, sweep
        self.passes += 1
        full_gear = sweep or "gear" in self.kicked
        gear_deadline = deadline
        if full_gear and any(item is not None for item in self.build.equipped.values()):
            now = clock.now()
            gear_deadline = min(deadline, now + GEAR_SHARE * max(0.0, deadline - now))
        steps = [
            # (SEARCHB34: with the coarse pass on, the gear step records which slots a whole round visited)
            ("gear", functools.partial(Search.gear_visit_round, self) if coarse_fill.on() else self.gear.gear_round,
             (gear_deadline, full_gear)),
            # (ascendancy before supports: an ascendancy can grant a Remnant source (that build's: Into the Breach), and supports
            # swept before it scored all alike; a line's one pass of focus round 1 then ended support-less, POE2T220)
            ("ascendancy", self.tree.ascendancy_round, (deadline,)),  # (SEARCH37: the unlock trials' time)
            # (SEARCHB40: with the quick coarse pass, the line's first supports step re-chooses the main's quick picks)
            ("supports", functools.partial(coarse_fill.fine_supports, self) if coarse_fill.on() else
             self.gems.optimize_supports, (deadline, 12, sweep or "supports" in self.kicked)),
            ("tree rebuild", self.tree_rebuild, (deadline,)),
            ("tree", self.tree.grow, (deadline,)),
            ("attributes", self.tree.attributes_round, ()),
            ("jewels", self.jewels.jewel_round, (deadline, sweep or "gear" in self.kicked)),
            ("conditions", self.conditions_round, ()),
            ("press rates", self.press_round, (deadline,)),
            ("condition sources", self.sources.round, (deadline,)),
            ("persistent", self.gems.optimize_persistent, (deadline,)),
            ("granted metas", self.gems.granted_meta_round, (deadline,)),
            ("meta gems", self.gems.meta_round, (deadline,)),
            ("meta spells", self.gems.meta_spell_round, (deadline,)),
            ("totems", self.gems.totem_round, (deadline,)),
            ("weaver", self.gems.weaver_round, (deadline,)),  # (META1: Weaver's Trap)
            ("marks", self.gems.mark_round, (deadline,)),
            ("mirages", self.gems.mirage_round, (deadline,)),
            ("roar", self.gems.roar_round, (deadline,)),
            ("eclipse", eclipse_round, (self.gems, deadline)),  # (MISSING2 U14: only for a build that Ambushes)
            # (SEARCH56: OFF unless SIDE_PRESS; SYNERGY6: called through the class, so a stand-in search without the
            # method (test_search35) runs it switched off, as every other step)
            ("side presses", functools.partial(Search.side_press_round, self), (deadline,)),
            ("prune and regrow", self.tree.swap_round, (deadline,)),
        ]
        if STARVED_EARLY and STARVED_SOURCES and Search.reads_a_resource(self):
            # (SYNERGY8: before the supports step, only for a named main that consumes a resource; else as before)
            at = next(i for i, step in enumerate(steps) if step[0] == "supports")
            steps.insert(at, ("starved makers", functools.partial(Search.starved_round, self), (deadline,)))
        if quick_turn.on() and quick_turn.unpaid(self) is not None:  # (U330 B: before both, one batch and a settling or two)
            at = next(i for i, step in enumerate(steps) if step[0] in ("starved makers", "supports"))
            steps.insert(at, ("paid supports", lambda until: bool(quick_turn.paid_supports(self, until, [])), (deadline,)))
        if FILL_IN_SEARCH:  # (SEARCH35: after the supports step; off, the steps are as before)
            steps.insert(3, ("socket fill", self.socket_fill_round, (deadline,)))
        if gems_module.META_MAIN:  # (SEARCH38: after the meta spells; off, the steps are as before)
            at = next(i for i, step in enumerate(steps) if step[0] == "meta spells") + 1
            steps.insert(at, ("meta main spell", self.gems.meta_main_round, (deadline,)))
        if self.skeleton.swap:
            steps.insert(3, ("weapon sets", self.weapon_set_round, ()))
        if lowlife_bundle.BUNDLE:  # (LOWLIFE1, POE2_SEARCH_LOWLIFE_BUNDLE, OFF: Low Life pursued on purpose, after the
            # condition sources; SEARCH71's grant, r10/shared_functions.tsv)
            at = next(i for i, step in enumerate(steps) if step[0] == "condition sources") + 1
            steps.insert(at, ("low life bundle", functools.partial(lowlife_bundle.bundle_round, self), (deadline,)))
        rejudge = getattr(self.tree, "mana_first_rejudge", None)
        if tree_module.MANA_FIRST_REJUDGE and rejudge is not None:
            # (SEARCHB35, F42: tree.MANA_FIRST_REJUDGE's note) right after the gear, which may now meet a floor such a
            # passive was taken for: the build without each "taken from Mana before Life" passive, resolved (none
            # allocated: one allocatedNodes call). Off: the steps are as before
            steps.insert(1, ("mana first", rejudge, (deadline,)))
        # (SEARCHB18's hook c0f662435, landed by SEARCH69 on the manager's 9 Dec 01:39 note: POE2_SEARCH_EXTRA_GEAR_PASS,
        # OFF; off, `steps` itself comes back.) Guarded: gear.with_extra_gear_pass is SEARCH-B's (f5a13ceb1, searchb-r10),
        # not in t170, so until that lands the steps are exactly as before
        extra_gear_pass = getattr(gear_module, "with_extra_gear_pass", None)
        if extra_gear_pass is not None:
            steps = extra_gear_pass(steps, self.gear, deadline, sweep or "gear" in self.kicked)
        if fine_turns.on():  # (U330 C: the steps take turns, by what they gain a second)
            return fine_turns.lap(self, steps, deadline)
        improved = False
        finished = True
        limit = deadline  # (the steps' own stop; GEAR_FIRST_LAST moves it earlier)
        if resume is not None and resume in [phase for phase, _, _ in steps]:
            steps = steps[[phase for phase, _, _ in steps].index(resume):]
            empty = self.gear_census()["empty"] if GEAR_FIRST and resume != "gear" and self.gear.resume is not None else []
            if empty and GEAR_FIRST_LAST:  # (SEARCH37: the steps stop early; the gear may get the time kept back)
                now = clock.now()
                limit = max(now, deadline - GEAR_SHARE * max(0.0, deadline - now))
                steps = [(phase, fn, tuple(limit if a is deadline else a for a in args)) for phase, fn, args in steps]
            elif empty:
                now = clock.now()
                cut = min(deadline, now + GEAR_SHARE * max(0.0, deadline - now))
                if GEAR_FIRST_EMPTY:  # (SEARCH37: only the empty slots; the cut round waits for the next gear step)
                    steps.insert(0, ("gear", self.gear.gear_round, (cut, True, list(empty))))
                else:  # (SEARCH35: the cut round goes on first)
                    steps.insert(0, ("gear", self.gear.gear_round, (cut, True)))
            elif Search.empty_gear_first(self, resume):  # (SEARCH71: the line's empty slots, once per line)
                empty = self.gear_census()["empty"]
                now = clock.now()
                # (SEARCHB28, EMPTY_GEAR_SIZED: sized to the empty slots' measured visits; off, GEAR_SHARE as before)
                cut = gear_module.empty_round_cut(now, deadline, empty, getattr(self.gear, "visit_seconds", None),
                                                  GEAR_SHARE)
                steps.insert(0, ("gear", self.gear.gear_round, (cut, True, list(empty))))
                self.empty_gear_done = True
                empty = []  # (GEAR_FIRST_LAST's kept-back gear reads `empty`: not this rule's)
        gear_last = limit < deadline  # (GEAR_FIRST_LAST's kept-back time, before the task tail's)
        tail_at = None
        if TASK_TAIL and not getattr(self, "tail_done", True):
            start = getattr(self, "task_start", None)
            start = clock.now() if start is None else start
            tail_at = max(clock.now(), deadline - TASK_TAIL_SHARE * max(0.0, deadline - start))
            if tail_at < limit:
                cap = tail_at
                steps = [(phase, fn, tuple(min(a, cap) if isinstance(a, float) and a >= cap else a for a in args))
                         for phase, fn, args in steps]
                limit = tail_at
        ran: set[str] = set()
        for phase, fn, args in steps:
            if clock.now() > limit:
                finished = False
                self.resume_step = phase  # (M1: the next task of this line starts here)
                break
            self.current_step = phase
            if phase in ("meta gems", "meta spells") and "meta" in self.kicked:
                pass  # a meta kick took the group out: the meta round re-chooses it now, not at the next sweep
            elif phase in ("ascendancy", "condition sources", "low life bundle", "meta gems", "meta spells", "totems", "marks", "mirages", "roar", "eclipse", "side presses") and not sweep:
                continue
            if IDLE_SKIP and self.idle_skip(phase):
                continue
            ran.add(phase)
            gained = self.step(phase, fn, *args)
            if IDLE_SKIP and phase in IDLE_STEPS:
                entry = self.idle.setdefault(phase, [0, 0])
                entry[0] = 0 if gained else entry[0] + 1
            improved = gained or improved
        if tail_at is not None and not finished and clock.now() <= deadline:  # (TASK_TAIL: once per task)
            improved = self.task_tail(deadline, ran) or improved
        if gear_last and not finished and clock.now() <= deadline:  # (SEARCH37 GEAR_FIRST_LAST: the pass
            # didn't end in time, so it won't reach its gear step this task: the cut round goes on in the time kept back)
            self.current_step = "gear"
            only = (list(empty),) if GEAR_FIRST_LAST_EMPTY else ()  # (SEARCH40: last_empty, the empty slots alone)
            improved = self.step("gear", self.gear.gear_round, deadline, True, *only) or improved
        self.current_step = None
        self.kicked.clear()
        self.passes_done += finished
        return improved

    def gear_visit_round(self, deadline: float, full: bool = True) -> bool:
        """(SEARCHB34) The search's gear step (Gear.gear_round) with a visit record: the slots a whole round worked on,
        read from where it started and stopped (gear.resume), go to coarse_fill.mark_gear_round, so a coarse pick in a
        slot the fine pass visited counts as judged. The round itself is unchanged."""
        gear = self.gear
        before, slots, cut = getattr(gear, "resume", None), list(getattr(gear, "slots", None) or []), True
        try:  # (ITEMS29's Gear.last_round_visited, items-17 70ee160f3, when this branch has it: cleared so a round that
            gear.last_round_visited = None  # returns before its loop leaves no stale set)
        except AttributeError:
            pass
        try:
            gained = gear.gear_round(deadline, full)
            cut = False
            return gained
        finally:
            if full:
                coarse_fill.mark_gear_round(self, slots, before, getattr(gear, "resume", None), cut,
                                            exact=getattr(gear, "last_round_visited", None))

    def empty_gear_first(self, resume: str | None) -> bool:
        """(SEARCH71 EMPTY_GEAR_FIRST) Whether this resumed pass builds the empty gear slots first: the switch on, no
        POE2_SEARCH_GEAR_FIRST mode, the pass resuming past 'gear', not done yet on this line, and a gear slot empty."""
        if (not EMPTY_GEAR_FIRST or GEAR_FIRST or resume is None or resume == "gear"
                or getattr(self, "empty_gear_done", False)):
            return False
        return bool(self.gear_census()["empty"])

    def task_tail(self, deadline: float, ran: set[str]) -> bool:
        """(TASK_TAIL) The tail's steps this pass didn't reach, in the time the task kept back; once per task. The line's
        pass still resumes where it stopped (resume_step), so they run again in their place when it gets there."""
        self.tail_done = True
        calls = {"press rates": (self.press_round, (deadline,)), "prune and regrow": (self.tree.swap_round, (deadline,))}
        improved = False
        for phase in TASK_TAIL:
            if phase in ran or clock.now() > deadline:
                continue
            self.current_step = None  # (a hard stop inside the tail keeps the pass's own resume_step)
            fn, args = calls[phase]
            improved = self.step(f"{phase} (tail)", fn, *args) or improved
        return improved

    def late_sweep(self, deadline: float) -> list[str]:
        """(LATE_SWEEP) The sweep-only steps once more on the finished build (finalize_task); the steps that gained."""
        calls = {"ascendancy": (self.tree.ascendancy_round, (deadline,)),
                 "condition sources": (self.sources.round, (deadline,)),
                 "meta gems": (self.gems.meta_round, (deadline,)), "meta spells": (self.gems.meta_spell_round, (deadline,)),
                 "totems": (self.gems.totem_round, (deadline,)), "weaver": (self.gems.weaver_round, (deadline,)),
                 "marks": (self.gems.mark_round, (deadline,)),
                 "mirages": (self.gems.mirage_round, (deadline,)), "roar": (self.gems.roar_round, (deadline,)),
                 "eclipse": (eclipse_round, (self.gems, deadline))}  # (MISSING2 U14)
        gained = []
        for phase in SWEEP_ONLY:
            if clock.now() > deadline:
                break
            fn, args = calls[phase]
            if self.step(f"{phase} (late)", fn, *args):
                gained.append(phase)
        return gained

    def idle_skip(self, phase: str) -> bool:
        """(SEARCH35, IDLE_SKIP) Whether this pass skips a step that gained nothing in its last IDLE_AFTER runs on the
        line: skipped IDLE_RETRY - 1 times, then run again; a kick that touched it runs it now."""
        if not IDLE_SKIP or phase not in IDLE_STEPS:
            return False
        entry = self.idle.setdefault(phase, [0, 0])
        if entry[0] < IDLE_AFTER or phase in self.kicked or ("meta" in self.kicked and phase == "meta gems"):
            return False
        entry[1] += 1
        if entry[1] % IDLE_RETRY == 0:
            return False
        self.skipped[phase] = self.skipped.get(phase, 0) + 1
        return True

    def line_regrow(self, deadline: float) -> bool:
        """(SEARCH35, LINE_REGROW) The line's last task: its tree regrown on its gear under the floors (Tree.final_regrow's
        partial clears); kept only if no further from the request and higher (final_regrow's rule)."""
        self.weigh_uptimes()
        before = self.build.score
        self.line_regrow_rows = self.tree.final_regrow(deadline, clears=LINE_REGROW_CLEARS, reweigh=self.weigh_uptimes)
        return self.build.score > before + EPSILON

    def socket_fill_round(self, deadline: float) -> bool:
        """(SEARCH35, FILL_IN_SEARCH) The open-socket fill (Gems.fill_open, the main group) inside the search, once per
        main-group set the line holds with an open socket (fill_seen), the set it leaves counted as seen too."""
        if not FILL_IN_SEARCH:
            return False
        main = self.build.main_group()
        if main is None or not main.get("enabled", True):
            return False
        key = [main["index"], *(g["name"] for g in main["gems"])]
        if key in self.fill_seen or self.gems.socket_use(main, False)[2] <= 0:
            return False
        self.fill_seen.append(key)
        improved = self.gems.fill_open(min(deadline, clock.now() + FILL_SEARCH_SECONDS), kinds=("main",))
        after = self.build.main_group()
        if after is not None and (done := [after["index"], *(g["name"] for g in after["gems"])]) not in self.fill_seen:
            self.fill_seen.append(done)
        return improved

    def tree_rebuild(self, deadline: float) -> bool:
        """M2: once per line, from its second pass, clear the tree and regrow it against the build as it is now (the
        move Search.run makes at its second escalation); kept only if the build scores higher, else put back."""
        now = clock.now()
        if not TREE_REBUILD or LINE_REGROW or self.tree_rebuilt or self.line_passes < 2 or deadline - now < TREE_REBUILD_MIN:
            return False
        self.tree_rebuilt = True
        build = self.build
        snap, before = build.snapshot(), build.score
        self.tree.reset()
        self.tree.grow(min(deadline, now + TREE_REBUILD_SHARE * (deadline - now)))
        self.tree.attributes_round()
        self.resolve()  # (a cleared passive may have been a condition's source)
        if build.score > before + EPSILON:
            return True
        build.restore(snap)
        self.tree.candidates.clear()  # (what-ifs ranked on the cleared tree)
        self.tree.round += 1
        return False

    def weapon_set_rules(self) -> list[str]:
        """(SET_RULES) Make weapon set 2 play as the game plays it: a set-2-only persistent skill onto both sets (or off,
        where both sets don't beat it off: it does nothing while set 1 is held), then, with a side skill still on set 2
        alone, the main skill pinned to set 1 or set 2, the better by our full score, its play note saying so. Returns
        what it changed."""
        if not SET_RULES:
            return []
        build, changed = self.build, []
        for group in build.groups():
            if (not group["enabled"] or group["main"] or group["fromItem"] or not group["gems"]
                    or not set_two_only(group)):
                continue
            first = group["gems"][0]["name"]
            if "Persistent" not in self.gem_types(first):
                continue
            build.set_group(index=group["index"], set1=True, set2=True)
            both, short_both = self._rescore(), len(build.objective.deficits(build.stats))
            build.set_group(index=group["index"], enabled=False)
            off, short_off = self._rescore(), len(build.objective.deficits(build.stats))
            if short_both <= short_off and both > off + EPSILON:
                build.set_group(index=group["index"], enabled=True)
                changed.append(f"{first}: put on both weapon sets (a persistent skill on set 2 alone is off while you "
                               "hold set 1)")
            else:
                build.set_group(index=group["index"], set1=False, set2=True)  # (as it was, but switched off)
                changed.append(f"{first}: switched off (on set 2 alone it does nothing while you hold set 1, and on both "
                               "sets it doesn't pay)")
        groups = build.groups()
        main = next((g for g in groups if g["main"]), None)
        side_two = [g["gems"][0]["name"] for g in groups if g["enabled"] and not g["main"] and g["gems"]
                    and set_two_only(g)]
        self.play_notes.pop("weapon_sets", None)
        if main is not None and side_two:
            was = (main["set1"], main["set2"])
            trials = {}
            for pin in ((True, False), (False, True)):
                build.set_group(index=main["index"], set1=pin[0], set2=pin[1])
                trials[pin] = self._rescore()
            pin = max(trials, key=lambda k: (trials[k] + (EPSILON if k == (True, False) else 0.0)))  # (ties: set 1)
            build.set_group(index=main["index"], set1=pin[0], set2=pin[1])
            self._rescore()
            name = main["gems"][0]["name"] if main["gems"] else "the main skill"
            which = "Weapon Set I" if pin[0] else "Weapon Set II"
            self.play_notes["weapon_sets"] = {
                "label": f"Pin {name} to {which}", "value": ", ".join(side_two) + " on weapon set 2",
                "basis": (f"using {', '.join(side_two)} swaps to weapon set 2 by itself and nothing swaps back (RESEARCH71 "
                          f"R71-2): pinned to {which}, {name} runs from that set's weapon and passives, as scored"
                          + (" and swaps back by itself (swaps are instant)" if pin[0] else "")),
                "confidence": "theory"}
            if (pin[0], pin[1]) != tuple(was):
                changed.append(f"{name}: pinned to {which}")
        self.set_rule_changes = changed
        return changed

    def weapon_set_round(self) -> None:
        """Which skill groups weapon set 2 uses. Each other active group is tried on set 2 alone (PoB
        then calculates it with set 2's weapons and carries its buffs to the main skill) and stays
        there if the build scores better. Required skills set 1 can't use stay on set 2. Persistent
        skills never go there: their Spirit and buffs would come from the set not in use (the
        disabled-weapon-set grant, removed in 0.5.5). When the request makes weapon swap a must, the
        group that costs least goes there if none pays."""
        build = self.build
        must = WeaponSwap(self.ctx.request.weapon_swap) == WeaponSwap.MUST
        trials: list[tuple[float, int]] = []
        for group in build.groups():
            if not self.swappable(group):
                continue
            alone = not group["set1"]
            if alone and must and len(self.on_set_two()) == 1:
                continue  # the one skill that makes this a weapon-swap build stays there
            before = build.score
            build.set_group(index=group["index"], set1=alone, set2=True)
            if build.score > before + EPSILON:
                continue
            if not alone:
                trials.append((build.score - before, group["index"]))
            build.set_group(index=group["index"], set1=not alone, set2=True)
        if must and trials and not self.on_set_two():
            build.set_group(index=max(trials)[1], set1=False, set2=True)
        self.weapon_set_rules()  # (SEARCH46: R71-2's rules for what set 2 holds)

    def swappable(self, group: dict) -> bool:
        if group["main"] or group["fromItem"] or not group["enabled"] or not group["gems"]:
            return False
        first = group["gems"][0]
        if first["support"] or first["name"] in self.swap_locked:
            return False
        return "Persistent" not in self.gem_types(first["name"])

    def on_set_two(self) -> list[str]:
        return [g["gems"][0]["name"] for g in self.build.groups()
                if g["enabled"] and not g["fromItem"] and g["gems"] and not g["set1"]]

    def gear_census(self) -> dict:
        """Where the gear stands at a task's end (SEARCH20: the 14 Nov 2b75d gate's best build, 15,518, wore no boots,
        gloves, rings or belt): the gear slots still empty (flask and charm slots aside), the slot the next full gear
        round starts at, the divines spent and the budget weight."""
        empty = [s for s in self.gear.slots if not is_flask_slot(s) and s not in CHARM_SLOTS
                 and self.build.equipped.get(s) is None]
        return {"empty": empty, "resume": self.gear.resume, "spent": round(self.build.spent(), 1),
                "lam": self.gear.lam}

    @stage_log.timed("kick")
    def kick(self) -> None:
        self.kicks += 1
        self.build.phase = "kick"
        kind = self.rng.choice(["tree", "tree", "tree", "supports", "gear"] + (["meta"] if self.meta_kickable() else []))
        self.kicked.add(kind)
        self.kick_kinds[kind] = self.kick_kinds.get(kind, 0) + 1
        self.sources.forget()
        if kind == "meta":
            self.kick_meta()
        elif kind == "tree":
            self.tree.kick(self.rng.randint(*KICK_TREE_POINTS))
        elif kind == "gear":
            self.gear.kick()
        else:
            group = self.build.main_group()
            if group is None or group["fromItem"]:
                return
            names = [g["name"] for g in group["gems"]]
            removable = [i for i, n in enumerate(names) if i > 0 and n not in self.gems.required_supports]
            if removable:
                del names[self.rng.choice(removable)]
                self.build.set_group(index=group["index"], gems=Gems.gem_list(names, group["gems"]))
            self.gems.shortlist = None  # force a full sweep afterwards

    def meta_groups(self) -> list[dict]:
        """Meta groups a kick may take out: the meta round's own, or a seed's whose meta isn't required. Never one an
        item or notable grants (gear and the ascendancy round own those)."""
        from builder.search import models

        required = set(self.ctx.request.require.skills)
        return [g for g in self.build.groups() if g["enabled"] and not g["fromItem"] and g["gems"]
                and (g["label"] == META_LABEL or g["gems"][0]["name"] in models.META_GEMS)
                and g["gems"][0]["name"] not in required]

    def meta_kickable(self) -> bool:
        return bool(self.meta_groups())

    def kick_meta(self) -> None:
        """Slice 9: the meta round keeps the first meta group it finds for the rest of the search (it adds one only when
        the build has none), so a meta chosen early, before the gear and tree that feed another meta's Energy, was
        never revisited, nor was a seed's. This kick takes the group out; the meta steps then run in the same pass and
        choose again for the build as it is now (the run keeps the best build seen, so a worse choice is undone)."""
        for group in sorted(self.meta_groups(), key=lambda g: -g["index"]):
            self.build.remove_group(group["index"])
        self.gems.meta_shortlist = None

    def run(self, deadline: float, best: dict | None = None, escalate: bool = True,
            feasible_first: bool = False, weigh_floor: bool = False) -> None:
        """Block coordinate ascent until nothing improves, then kick; keep the best build seen.

        Requirements come first: after any pass that ends with a requirement still short and no
        closer than the pass before, its weight goes up (Objective.escalate); on the second raise
        the passive tree is cleared and regrown under the new weights, since a tree grown for damage
        rarely walks over to, say, the Mana nodes one swap at a time. `best` is a snapshot the result
        must not fall below (a seed's starting point). Nor does it end below the state it started from
        (a pass the deadline cuts short can stop inside a block), unless requirements were raised on
        the way: that trade of score for requirements is on purpose, and undoing it at every deadline
        kept gate 4's searches from ever reaching their resistance floors. `escalate` False keeps the
        weights as they are (finalize's short polish, where clearing the tree can only hurt).
        `feasible_first` (finalize): the score lets a build trade a small shortfall for enough damage,
        but the delivered build never ends further from feasible than it started."""
        from builder.pob.pool import Cancelled

        halves = getattr(self, "halves", None)
        if halves is not None:  # (MISSING6, U104: the start's score is on the true scale, as every later one)
            halves.start()
        start = self.build.snapshot()
        self.note_feasible()
        try:
            best, start = self._ascend(deadline, start, best, escalate)
        except Cancelled:
            # (UI10, 22 Dec) a Stop or an edit, raised inside a step as the hard stop below is: the trial under way goes back
            # to the last whole build (or a better one seen), which is what the next search goes on from
            quiet_build(self.build, self._back_to_whole)
            raise
        except OutOfTime:
            # Stopped inside a step, whose own bookkeeping (what's equipped, a trial under way) may not match the
            # engine: back to where the last step left the build, then the usual best-of below
            self.build.restore(self.boundary)  # (armed only once there is one)
            best, start = self._kept
            # (ARM_FIRST_STEP: a cut first step runs uncut the next time it comes first)
            self.first_cut = self.current_step if self.task_steps == 0 else None
            if self.current_step is not None:  # (M1: the line's next task runs the stopped step again)
                self.resume_step, self.current_step = self.current_step, None
        finally:
            self.build.stop_at = self.stop_at = None
            self.deadline, self.boundary = None, None
        if halves is not None:  # (MISSING6, U104: a stop can fall in a map pass: home on the boss side, both sides read)
            halves.home()
        if weigh_floor or (not feasible_first and fine_turns.shares_old(self)):  # (U330 C: every line chosen by the same reading)
            # (PARSE19: optimize_task's SEED_WEIGHED) the found build at its own part-time weighing before it is held to
            # the floor (the seed, weighed before its snapshot): its score carried the last conditions round's factor,
            # and PARSE4's split boxes make the factor depend on the build. A restore brings back the floor's weighing
            self.weigh_uptimes()
        kept = [snap for snap in (best, start) if snap is not None]
        if kept:
            top = max(kept, key=lambda snap: snap["score"])
            if top["score"] > self.build.score + EPSILON:
                if feasible_first:
                    self.build.restore(top)
                else:
                    fine_turns.better_weighed(self, top)  # (OFF: restored, as before)
        if feasible_first and kept:
            short = self.shortfall(self.build.stats)
            closest = min(kept, key=lambda snap: (round(self.shortfall(snap["stats"]), 6), -snap["score"]))
            if self.shortfall(closest["stats"]) < short - 1e-6:
                self.build.restore(closest)
        self.keep_feasible()
        self.ensure_required_items(after_search=True)  # (SEARCHD3: a required unique a round took out goes back)
        self.ensure_required_passives()
        self.resolve()

    def ensure_required_passives(self) -> bool:
        """A required main-tree passive that a step took out goes back, and is said (Tree.ensure_required). True if one had gone."""
        if not self.tree.ensure_required():
            return False
        lost = "a required passive had gone from the tree during the search; it was put back"
        if lost not in self.problems:
            self.problems.append(lost)
        # (its path back may cost more points than are free: SEARCH8, Defect C)
        self.tree.trim_to_budget()
        return True

    def _back_to_whole(self) -> None:
        """(UI10) The build where the last finished step left it (none yet: as it is), or the best kept one if that is better."""
        if self.boundary is not None:
            self.build.restore(self.boundary)
        kept = [snap for snap in self._kept if snap is not None]
        if kept and (top := max(kept, key=lambda snap: snap["score"]))["score"] > self.build.score + EPSILON:
            self.build.restore(top)

    def _ascend(self, deadline: float, start: dict | None, best: dict | None,
                escalate: bool) -> tuple[dict | None, dict | None]:
        """Search.run's loop: (best, start) as it leaves them; `self._kept` holds them for a stop (OutOfTime)."""
        self.deadline, self.boundary, self._kept = deadline, None, (best, start)
        self.task_start, self.tail_done = clock.now(), False  # (TASK_TAIL: the task's kept-back time, once a task)
        self.stop_at = deadline + max(STOP_GRACE_MIN, STOP_GRACE_SHARE * max(0.0, deadline - clock.now()))
        self.task_steps = 0
        if arm_first(self, start):
            self.boundary = start  # (ARM_FIRST_STEP: the build as the task got it; Search.run's snapshot)
            self.build.stop_at = self.stop_at
        self.first_cut = None  # (read once: the step it named runs uncut this time, or the line has moved past it)
        # (the line's last finished pass, carried across its tasks: Search.line_short; a task of its own without M1)
        last_short = self.line_short if PERSIST_LINES and self.line_short is not None else float("inf")
        halves = getattr(self, "halves", None)  # (MISSING6, U104: the passes take turns beside the boss and on the map;
        while clock.now() < deadline:           # everything between two passes happens on the boss side)
            if halves is not None:
                halves.before_pass()
            improved = self.blocks(deadline)
            if halves is not None:
                improved = halves.after_pass(improved)
            self.note_feasible()
            if self.resume_step is not None:  # (stopped mid-pass, Search.blocks: its next task goes on with it and
                break                         # compares at its end)
            objective = self.build.objective
            short = shortfall([{"amount": a, "hard": h} for _, a, h in objective.deficits(self.build.stats)])
            # (a pass that finishes at the deadline is still compared: else a line whose pass takes about a task never
            # raises a weight; the raise costs one recalculation. Past the deadline nothing else runs: no tree reset
            # (M2's tree rebuild regrows the tree once per line), no kick)
            late = clock.now() >= deadline or fine_turns.over(deadline)  # (U330 C: no turn fits any more)
            if escalate and short > 0 and short >= last_short - 1e-4 and objective.escalate(self.build.stats):
                self.escalations += 1
                start = None  # the search now trades score for requirements on purpose
                self._kept = (best, start)
                self.build.phase = "requirements"
                self.build.refresh()
                if best is not None:
                    best["score"] = objective.score(best["stats"]) if halves is None else halves.snap_score(best)
                if self.escalations == 2 and not late:
                    self.tree.reset()
                if halves is not None:
                    halves.changed()
                self.kicked.update({"gear", "supports"})
                last_short = self.line_short = short
                continue
            last_short = self.line_short = short
            if late:
                break
            if improved:
                continue
            if best is None or self.build.score > best["score"] + EPSILON:
                if best is not None:
                    self.kicks_kept += 1
                best = self.build.snapshot()
                self._kept = (best, start)
            elif self.build.score < best["score"]:
                self.build.restore(best)
            self.kick()
            if halves is not None:
                halves.changed()
        return best, start

    def required_damage_group(self, group: dict) -> bool:
        """(ROLES1, REQUIRED_DAMAGE_IN) A non-main group holding a skill the request REQUIRES (request.require.skills)
        whose skill deals damage (roles.DAMAGE / TRIGGER: its own types). THE USER (15 Dec ~23:15): "sandblast absolutely
        adds to DPS"; run1 (data/results/20261214-143729-run1.json) delivered THE USER's required Sandblast with
        fullDPS false, so its damage was 0 and every support trial in it read +0%. include_in_full_dps put it in and took
        it out again because the score fell: probe POE2T28902 (POE2T28105's build) joined at its keep-up rate (once per
        its 13 s duration, 0.08 uses/s) it charged 6.8% of the main's time and added next to nothing of its own (objective
        -3.8%). Out of Full DPS that time was never charged, while the condition rows counted its hits (an
        OVERCOUNT of a required skill used for free). A required skill is used (THE USER's request), so it is in Full DPS
        at the build's own use rate (the press model: its cooldown, duration or chosen rate; no source: 0) and its time
        is charged. POE2_SEARCH_REQUIRED_DAMAGE_IN=0: the old rule (only when the score rises)."""
        if not REQUIRED_DAMAGE_IN or group.get("main") or not group.get("enabled", True):
            return False
        from builder.search import roles as roles_mod

        request = getattr(getattr(self, "ctx", None), "request", None)
        required = set(getattr(getattr(request, "require", None), "skills", None) or ())
        if not required:
            return False
        names = {g["name"] for g in group.get("gems") or () if not g.get("support") and g.get("enabled", True)}
        if not names & required:
            return False
        gems = {**(getattr(self.build.ctx, "all_gems", None) or {}), **(getattr(self.build.ctx, "gems", None) or {})}
        found = roles_mod.group_roles({**group, "gems": [g for g in group["gems"] if g["name"] in required]}, gems)
        return roles_mod.DAMAGE in found or roles_mod.TRIGGER in found

    def include_in_full_dps(self) -> None:
        """Damaging non-main groups join Full DPS where they raise the goal (PoB counts only groups flagged for it)."""
        build = self.build
        self.play_notes.pop("pounce_hit", None)
        # (SEARCHB48 row 4) the MAIN group is always in Full DPS. A line whose main skill came from an item the build no longer
        # wears goes on with a side skill as its main group, and that group had no Full DPS flag: Full DPS read 0, dps() fell
        # back to the group's selected skill (a triggered Elemental Discharge, used nonstop), and the run delivered 2,126 DPS
        # that settles at 503 (POE2T37277, 37296: an OVERCOUNT)
        main = next((g for g in build.groups() if g["main"]), None)
        if main is not None and main["enabled"] and not main["fullDPS"]:
            build.set_group(index=main["index"], fullDPS=True)
        self.assumptions.rate_presses()  # (a seed's pressed groups may already be in Full DPS)
        ctx = getattr(build, "ctx", None)
        for group in build.groups():
            if group["main"] or (group["fromItem"] and not granted_minions(group, ctx)) or not group["enabled"]:
                continue  # (MISSING2 U5, MISSING5 A67-597: a granted permanent minion fights beside the main skill, no press)
            # Pounce is pressed once per Mark (about every 8 s), never nonstop, which is how Full DPS would count its slam:
            # it joins only once the Mark model has scaled its entry to that rate (Objective.entry_scales, MECH36), which
            # also brings in its carried wolves' hits; otherwise it's left out, labelled
            scales = getattr(build.objective, "entry_scales", None) or {}
            if (any(g["name"] in MARK_CARRIERS for g in group.get("gems") or [])
                    and not any(name in scales for name in MARK_CARRIERS)):
                self.play_notes["pounce_hit"] = {
                    "label": "Pounce's own hit: not counted*", "value": "0",
                    "basis": "the Mark model didn't rate Pounce's use here (another Mark is the one counted, or Pounce "
                             "can't be used), and PoB's Full DPS would count its slam as used nonstop; left out with its "
                             "wolves' hits (an undercount)",
                    "confidence": "theory"}
                if group["fullDPS"]:  # (a seed's PoB code may have it on)
                    build.set_group(index=group["index"], fullDPS=False)
                continue
            if group["fullDPS"]:
                continue
            before = build.objective.value(build.stats)
            build.set_group(index=group["index"], fullDPS=True)
            # a pressed skill counts at its real use, and takes its time from the main skill (MECH37: PoB counts it
            # used nonstop beside a nonstop main skill)
            self.assumptions.rate_presses()
            self.press_sync()  # (a chosen press rate is charged by press_model now, not Objective.press_busy)
            if self.required_damage_group(group):
                continue  # (ROLES1, REQUIRED_DAMAGE_IN: kept in Full DPS whatever it does to the score)
            if build.objective.value(build.stats) <= before * (1 + 1e-9):
                build.set_group(index=group["index"], fullDPS=False)
                self.assumptions.rate_presses()
                self.press_sync()

    def include_granted(self) -> bool:
        """(SEARCH25: AUDIT36 A36-14's safer form, an UNDERCOUNT) An item- or tree-granted skill the player presses
        beside the main skill (a Voltaic Staff's Lightning Bolt, a spear's Spear Throw) never joins Full DPS in the
        rounds (include_in_full_dps skips granted groups), so it counted 0. SEARCH23's A36-14 let it join in the rounds
        and offered it in every press round: gate POE2T2371 on 2b75c came out 100,077, floors short, against 361,003
        with all floors met without it (POE2T2372, same draws), so it was dropped. Now it is judged only on the finished
        build, here, once (finalize_task): each granted group pressed_group calls pressed goes into Full DPS, the press
        round rates it (fit_buttons first: a granted skill in Full DPS is a button, constraints.item_skill_used, so it
        comes out again over the request's cap), and it stays only if the build scores higher and meets every floor it
        met before; else the build goes back (by hand: groups' flags, scoring state, buttons probe, taps). POE2_SEARCH_GRANTED_PRESS=0 turns it off. True if one stayed."""
        build = self.build
        granted = getattr(build.ctx, "all_gems", None)
        if not GRANTED_PRESS or not build.objective.full or not granted:
            return False
        self.fold_twins()  # (SEARCHB46 row 3: never the second copy of a skill the build holds as its own group)
        kept = False
        # (SEARCH51; the manager 30 Nov: "search time is search strength") a trial that failed is not run again on an
        # unchanged build: the finish passes (finish_to_rest) call this on a build that often hasn't moved since, and
        # each trial is a full press round (~40 s: 2b75c's 0-s seed finalize spent 120 s per call, POE2T0131). Unchanged:
        # the same items, groups (flags and gems) and passives, and the score within GRANTED_RETRY_SCORE (each finish
        # pass settles the build again, which moves the score by slivers: an exact-score key never matched, POE2T0147)
        failed = self.__dict__.setdefault("granted_failed", {})
        state = granted_state(self)
        for group in build.groups():
            if group["main"] or not group["fromItem"] or not group["enabled"] or group["fullDPS"]:
                continue
            if not pressed_group({**group, "fullDPS": True}, build.ctx.gems, granted):
                continue
            tried = (group["index"], tuple(gem["name"] for gem in group["gems"]))
            if tried in failed and failed[tried][0] == state and abs(failed[tried][1] - build.score) <= GRANTED_RETRY_SCORE:
                continue
            # (put back by hand, not by a snapshot: the finished build's exported XML failed to reload in PoB in the test
            # build, Item.lua's slotModList nil, POE2T2388; so the groups' flags, the scoring state, the buttons probe's
            # findings and the raised-shield taps go back as they were)
            flags = {g["index"]: (g["enabled"], g["fullDPS"]) for g in build.groups()}
            saved, score, short = self._scoring_state(), build.score, self.shortfall(build.stats)
            own = own_damage(build.call("stats", fields=["SkillDPS"]).get("SkillDPS"))
            used = set(getattr(build, gems_module.USED_ITEM_SKILLS, None) or ())
            taps = getattr(build.objective, "raised_taps", None)
            whole = build.snapshot()
            try:
                build.set_group(index=group["index"], fullDPS=True)
                self.assumptions.rate_presses()
                self.press_sync()
                self.press_round(float("inf"))
                self._rescore()
            except OutOfTime:
                # (31 Dec 2026, an UNDERCOUNT) a stop in the middle of the trial left the skill in and its presses half chosen: the
                # score read as before, but a press that fills the flasks (Uhtred's Rite) was gone, so the next read of their charges
                # found the main skill's cost unpaid and the finished build at 0 damage
                build.restore(whole)
                raise
            joined = next((g["fullDPS"] for g in build.groups() if g["index"] == group["index"]), False)
            # (SEARCH27, POE2T4260: its own damage must rise, not only PoB's "Best Poison / Ignite DPS" pick. The Acrid
            # Wand's Decompose joined 2b75b's build for +8.7% (Best Poison DPS 2,144) while models' corpse note counted it
            # 0 uses a second on a lone boss: an OVERCOUNT)
            adds_own = rises(own, own_damage(build.call("stats", fields=["SkillDPS"]).get("SkillDPS")))
            if joined and adds_own and build.score > score + EPSILON and self.shortfall(build.stats) <= short + 1e-9:
                kept = True
                continue
            if joined and self.required_damage_group(group):
                kept = True  # (ROLES1, REQUIRED_DAMAGE_IN: a required skill's damage is never left out)
                continue
            for g in build.groups():
                if g["index"] in flags and (g["enabled"], g["fullDPS"]) != flags[g["index"]]:
                    enabled, full = flags[g["index"]]
                    build.set_group(index=g["index"], enabled=enabled, fullDPS=full)
            self._put_scoring_state(saved)
            setattr(build, gems_module.USED_ITEM_SKILLS, used)
            if taps is not None:
                build.objective.raised_taps = taps
            try:
                self.assumptions.rate_presses()
                self.press_sync()
                self._rescore()
            except OutOfTime:  # (the way back cut in the middle)
                build.restore(whole)
                raise
            failed[tried] = (state, score)  # (put back: the build the trial started from)
        return kept

    def note_feasible(self) -> None:
        """Remember the build if it meets every requirement and beats the best such build on the goal."""
        stats = self.build.stats
        if self.shortfall(stats) > 0:
            return
        value = self.build.objective.value(stats)
        halves = getattr(self, "halves", None)  # (MISSING6, U104: the kept one's own half, not this state's)
        kept = halves.snap_value if halves is not None else (lambda snap: self.build.objective.value(snap["stats"]))
        if self.feasible is None or value > kept(self.feasible) * (1 + 1e-9):
            self.feasible = self.build.snapshot()

    def keep_feasible(self) -> None:
        """A build that ends short of a requirement goes back to the best one seen that met them all. The score
        trades a small shortfall for enough damage, and the weights it trades with change as requirements escalate,
        so the best-scoring build can be short while the search passed through a feasible one (gate 4, 2b75c
        delivered 5 Cold resistance short). A requirement must never be broken for damage."""
        if self.feasible is not None and self.shortfall(self.build.stats) > 0:
            self.build.restore(self.feasible)

    def shortfall(self, stats: dict) -> float:
        """How far a build is from meeting every requirement (objective.shortfall)."""
        return shortfall([{"amount": a, "hard": h} for _, a, h in self.build.objective.deficits(stats)])

    # Results -----------------------------------------------------------------------------------

    def required_reading(self) -> dict | None:
        """(SEARCHB47 row 1; SEARCHB48) How the build uses the skills the request requires (trial_pick.reading: {"unused",
        "idle"}), None where it can't tell. The result page reads this answer (summary's "required_use"). The score the search
        climbs doesn't hold it: using a skill stays the search's choice."""
        from builder.request.constraints import meta_socketed
        from builder.search import required_use, trial_pick
        from builder.search.involvement import required_of
        from builder.search.skeletons import is_button

        required = required_of(getattr(getattr(self, "ctx", None), "request", None))
        # (a trial scored on its main skill alone counts no side skill's presses, so it can't tell: judged on Full DPS only)
        if not required or not getattr(self.build.objective, "full", False):
            return None
        gems = trial_pick.known_gems(self.ctx)
        final = {"skeleton": self.skeleton.as_dict(), "press_choices": press_choices(self.build),
                 "assumptions": list(getattr(getattr(self, "assumptions", None), "active", None) or [])}
        return trial_pick.reading(required, final, gems, is_button, meta_socketed(list(required), gems),
                                  required_use.evidence(self.build))

    def unused_required(self, reading: dict | None) -> list[dict]:
        """A deficit row for each required damage skill nothing uses, so a build that never uses one ranks behind every one
        that does, as a trial and finished. A skill only an item or passive grants joins Full DPS on the finished build
        alone (include_granted), so until that ran it isn't held against a trial."""
        from builder.search import trial_pick

        unused = (reading or {}).get("unused") if trial_pick.REQUIRED_USED else {}
        if unused and "granted_failed" not in self.__dict__:
            own = {g.get("name") for group in self.build.groups() if not group.get("fromItem") for g in group.get("gems") or ()}
            unused = {skill: why for skill, why in unused.items() if skill in own}
        return trial_pick.deficits(unused or {})

    def summary(self) -> dict:
        from builder.search import trial_pick

        build, reading, gone = self.build, self.required_reading(), self.main_missing()
        lone = self.sourceless()  # (U270: such a build ranks behind every one a player can have; Run.result refuses it)
        halves = getattr(self, "halves", None)
        return {
            "skeleton": self.skeleton.as_dict(), "label": self.skeleton.label, "score": build.score,
            "dps": build.objective.dps(build.stats), "main_dps": main_dps(build.stats),
            "value": build.objective.value(build.stats),
            # (MISSING6, U104: a balanced search's clear is its map side's; no such side: the state's own, x1)
            "clear": both_halves.shown(build.objective, 0.0, build.objective.clear(build.stats)["score"])[1],
            **({"halves": halves.report()} if halves is not None else {}),
            "goal": build.objective.goal.value,
            "deficits": [{"label": label, "amount": amount, "hard": hard}
                         for label, amount, hard in build.objective.deficits(build.stats)] + self.unused_required(reading)
                        + trial_pick.main_deficit(self.skeleton.main_skill, gone)
                        + [{"label": f"{granted_sources.LABEL}: {row['skill']}", "amount": 1.0, "hard": True} for row in lone],
            "required_use": reading, "main_missing": gone,  # (SEARCHB48)
            "evals": build.evals, "commits": build.commits, "seconds": clock.now() - build.started,
            "kicks": self.kicks, "kicks_kept": self.kicks_kept, "kick_kinds": dict(self.kick_kinds), "skipped": dict(self.skipped),
            "passes": self.passes, "passes_done": self.passes_done, "problems": self.problems, "reverts": build.reverts,
            "restore_drift": restore_drift(build), "over_budget": build.over_budget, "gear": self.gear_census(),
            "unloadable_gems": dict(getattr(build, "unloadable_gems", None) or {}),  # (SEARCH73, A67-105: Run's row)
            "recalc_failed": dict(getattr(build, "recalc_failed", None) or {}),  # (PARSE2: Build._recalc_failed, Run's row)
            "line": {"passes": self.line_passes, "resume": self.resume_step},  # (M1: the line's pass, where it goes on)
            **({"press_rest": {"reads": getattr(self, "rest_reads", 0), "settles": getattr(self, "rest_settles", 0),
                               "cycles": getattr(self, "rest_cycles", 0), "unsettled": getattr(self, "rest_unsettled", 0)}}
               if PRESS_REST else {}),  # (SEARCH61: the guarded trial reads' cost and what they met)
            "trials": {"unpaid": getattr(build, "trials_unpaid", 0), "cut": getattr(build, "trials_cut", 0),  # (SEARCHB49)
                       "settle": round(settle_price(build), 2)},
            "condition_sources": list(self.sources.kept),
            "escalations": self.escalations, "multipliers": dict(build.objective.multipliers),
            "overrun": dict(self.overrun), "support_census": dict(self.gems.census),
            **({"stops_swallowed": dict(self.stops_swallowed)} if getattr(self, "stops_swallowed", None) else {}),
            "main_gems": [g.get("name") for g in (build.main_group() or {}).get("gems", []) if g.get("name")],
            "timing": {k: {"seconds": round(v[0], 2), "evals": v[1], "gain": round(v[2], 4)} for k, v in self.timing.items()},
        }


def _models_at_rest(search: Any) -> float:
    """(SEARCH54; MECHB89's find via the manager 1 Dec 16:47) The models applied until the DPS moves by under UPKEEP_REST
    (at most UPKEEP_REST_PASSES times); the DPS then. The part-time effects' ratios are read from here: right after a
    load the first apply leaves the models still moving, and each effect's off reading, one apply later, carried that
    move as if the effect made it (67daeb5342: four effects all at x0.773, the product 0.567 where the build at rest
    reads 1.0036; 7609003c5b 0.150 where it reads 0.810: UNDERCOUNTS until the next weighing at rest)."""
    objective = search.build.objective
    last = objective.dps(search.build.stats)
    if last < UPTIME_MIN_DPS or getattr(search, "assumptions", None) is None or getattr(search, "weigh_plain", False):
        return last  # (not weighed: the callers' own check; or a stand-in with no models)
    _rest_passes(search, last, UPKEEP_REST_PASSES)
    return objective.dps(search.build.stats)


def _apply_to_rest(search: Any) -> None:
    """(SEARCH56; MECHC86's finding via the manager 2 Dec ~19:30) One apply, then more while the DPS still moves by over
    UPKEEP_REST (WITHOUT_REST; at most UPKEEP_REST_PASSES in all): an effect's off (and on-again) reading taken one apply
    after the switch carried the models' own settling as the effect's (67daeb5342's Intimidate, POE2T10268: one apply
    0.9341, at rest 0.9237: the off state settled 254,474 -> 253,101 over two more applies)."""
    objective = search.build.objective
    from builder.search import rest_skip  # (PERF186 row 2: a quiet apply certifies the next one as a repeat)

    if getattr(search, "weigh_plain", False):  # (U330, quick_turn.PLAIN's note)
        return
    rest_skip.apply(search.assumptions)
    if not WITHOUT_REST:
        return
    _rest_passes(search, objective.dps(search.build.stats), UPKEEP_REST_PASSES - 1)


def _rest_passes(search: Any, last: float, passes: int) -> None:
    """(SEARCH54 / SEARCH56's rest loop; SEARCH58's cycle guard) Up to `passes` more applies while the DPS moves by over
    UPKEEP_REST. With CYCLE_GUARD, a loop whose readings alternate (the third back within UPKEEP_REST of the first, the
    second apart) is two model states feeding each other, not a state settling: 68b6d904a1's press-fit state flipped
    Meteors x0.075 <-> x97.5 each apply (the ledger's main share <-> Walking Calamity's Glory <-> the Meteors scale,
    POE2T10289), and the loop stopped on whichever state its pass cap hit. The LOWER state is kept (one more apply when
    it ended on the higher: no overcount), and a play note names it and the values that flip (_note_cycle). The loop
    itself is the owners' to fix; this is the safety net."""
    objective = search.build.objective
    from builder.search import rest_skip

    seen = [(last, dict(search.build.stats))]
    for _ in range(passes):
        # (PERF186 row 2, the manager 18 Dec 06:23: exact, not approximate) the last apply was quiet (returned False,
        # no PoB write, every value the models keep as it found it) and nothing has run since: this apply would repeat
        # it and return False, the loop's own stop (builder/search/rest_skip.py's note). POE2_SEARCH_REST_SKIP=0: off.
        if rest_skip.repeat_is_noop(search.assumptions):
            return
        if not rest_skip.apply(search.assumptions):
            return
        now = objective.dps(search.build.stats)
        seen.append((now, dict(search.build.stats)))
        if abs(now - last) <= UPKEEP_REST * abs(last):
            return
        if CYCLE_GUARD and len(seen) >= 3 and alternating([r for r, _ in seen[-3:]]):
            if now > seen[-2][0]:
                search.assumptions.apply()  # (back to the lower state)
            _note_cycle(search, seen[-2], seen[-1], objective.dps(search.build.stats))
            return
        last = now


def alternating(readings: list[float]) -> bool:
    """(SEARCH58) Three readings a, b, c: c back within UPKEEP_REST of a while b is more than UPKEEP_REST from both."""
    a, b, c = readings
    return (abs(c - a) <= UPKEEP_REST * max(abs(a), 1e-12) and abs(b - a) > UPKEEP_REST * max(abs(a), abs(b))
            and abs(c - b) > UPKEEP_REST * max(abs(b), abs(c)))


def alternating_scores(scores: list[float]) -> bool:
    """(SEARCH61) Three scores (ln, so an absolute line: the rest test's UPKEEP_REST) a, b, c: c back within UPKEEP_REST of
    a while b is UPKEEP_REST or more from both. A cycle the DPS can't show: 69b25958d1 (POE2T11256) flips a hard deficit
    ('Skill costs: not enough Rage') on and off each settle at the same DPS, score -132.67 / -1,000,132.67."""
    a, b, c = scores
    return abs(c - a) < UPKEEP_REST and abs(b - a) >= UPKEEP_REST and abs(c - b) >= UPKEEP_REST


def _note_cycle(search: Any, one: tuple[float, dict], two: tuple[float, dict], kept: float) -> None:
    """(SEARCH58) The cycle guard's play note: the two readings, the one kept, and the stats that flip most."""
    (d1, s1), (d2, s2) = one, two
    flips = []
    for key in set(s1) | set(s2):
        a, b = s1.get(key), s2.get(key)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a != b:
            flips.append((abs(a - b) / max(abs(a), abs(b), 1e-12), key, a, b))
    names = lambda st: {e.get("name"): number(e.get("dps")) for e in st.get("SkillDPS") or [] if isinstance(e, dict)}
    n1, n2 = names(s1), names(s2)
    skills = sorted(((abs(n1.get(k, 0.0) - n2.get(k, 0.0)), k) for k in set(n1) | set(n2)), reverse=True)[:3]
    what = "; ".join(f"{k} {a:,.4g} / {b:,.4g}" for _, k, a, b in sorted(flips, reverse=True)[:4])
    what += "".join(f"; {k}'s DPS {n1.get(k, 0.0):,.0f} / {n2.get(k, 0.0):,.0f}" for d, k in skills if d > 0)
    search.settle_cycles = getattr(search, "settle_cycles", 0) + 1
    notes = getattr(search, "play_notes", None)
    if notes is not None:
        notes["settle_cycle"] = {
            "label": "The models alternate between two states: the lower one is counted*",
            "value": f"{min(d1, d2):,.0f} DPS kept (the other state {max(d1, d2):,.0f})",
            "basis": (f"each recalculation flipped the build between {d1:,.0f} and {d2:,.0f} DPS, so it never settles; the "
                      f"lower is kept (no overcount; now {kept:,.0f}). What flips: {what}"),
            "confidence": "LOW"}


def play_once_on() -> bool:
    """(PERF192 row 3) POE2_SEARCH_PLAY_ONCE ("0": as before): a finish pass makes its play choices once. Its conditions
    round makes them (choose_play), then the pass made them all again right after: THE USER's build, 114.7 then 99.7 CPU s,
    the same choices through the same states (POE2T37060)."""
    return os.environ.get("POE2_SEARCH_PLAY_ONCE", "1") != "0"


def play_choices(search: Any) -> dict:
    """The play choices held (play_state.read), without the readings that go with walking."""
    return {k: v for k, v in play_state.read(search).items() if k not in play_state.WALKING}


def play_settled(search: Any) -> bool:
    """(PERF192 row 3) The last choose_play tried every choice and kept each one it began with, the same choices are held now
    and the DPS has moved by under FINISH_REST since it ended (the finish passes' own "at rest"): it would choose the same."""
    made = getattr(search, "play_made", None)
    if not play_once_on() or made is None or play_choices(search) != made[0]:
        return False
    return abs(search.build.objective.dps(search.build.stats) - made[1]) <= FINISH_REST * abs(made[1])


def _ratio_state(search: Any) -> tuple | None:
    """(SEARCHB49, RATIOS_ONCE) What the part-time effects' readings were made on: the build's commits and restores, the search's
    choices (settle_shape) and the DPS with every effect on. None for a stand-in without them."""
    build = search.build
    if not RATIOS_ONCE or not callable(getattr(search, "settle_shape", None)) or getattr(build, "commits", None) is None:
        return None
    on = build.objective.dps(build.stats) / max(build.objective.uptime_factor, 1e-9)
    return build.commits, getattr(build, "restores", 0), search.settle_shape(), on


def _ratios_known(search: Any) -> dict[str, tuple[float, dict]]:
    """(SEARCHB49, RATIOS_ONCE) The readings follow_uptimes or the last weighing made, when nothing has changed since; {} otherwise."""
    at = getattr(search, "_ratios_at", None)
    now = _ratio_state(search) if at is not None else None
    if now is None or at[:3] != now[:3] or abs(at[3] - now[3]) > EPSILON * abs(at[3]):
        return {}
    return dict(search.uptime_cache)


def _without(search: Any, var: str, info: dict, on_stats: dict, on: float) -> tuple[float, dict, dict]:
    """One recalculation with a part-time effect off, then back on: (DPS without it / with it, the stats it changes
    (off - on), the stats without it). (Search.weigh_uptimes and follow_uptimes)"""
    made = (getattr(search, "side_ahead", None) or {}).get(("one", (var,)))
    if made is not None:  # (PERF192 row 4: this reading, made on an idle engine from this state)
        return made
    objective = search.build.objective
    _switch(search, {var: info.get("off", False)})
    _apply_to_rest(search)
    off_stats = dict(search.build.stats)
    _switch(search, {var: info["value"]})
    _apply_to_rest(search)
    # (SEARCH54) the effect is on again: where the build was not at rest, that reading, not the one from before the
    # effect was switched, is the state its ratio multiplies, so the models' own drift isn't read as the effect's
    again = objective.dps(search.build.stats)
    if abs(again - on) > UPKEEP_REST * abs(on) and again >= UPTIME_MIN_DPS:
        on_stats, on = search.build.stats, again
    deltas = {k: number(v) - number(on_stats.get(k)) for k, v in off_stats.items()
              if isinstance(v, (int, float)) and number(v) != number(on_stats.get(k))}
    return max(objective.dps(off_stats), 0.0) / on, deltas, off_stats


def neutral_together_on() -> bool:
    """(PERF192 row 3) POE2_SEARCH_NEUTRAL_TOGETHER ("0": as before): the part-time effects whose last reading left the DPS
    as it was (x1.0000) are read again TOGETHER, all off at once, and one by one only when that reading says something
    moved. THE USER's build: five of its eight effects read x1.0000 in all five weighings, 9-15 CPU s each time."""
    return os.environ.get("POE2_SEARCH_NEUTRAL_TOGETHER", "1") != "0"


# (a ratio this near 1 is "no effect on the DPS": POE2T37060's five neutral effects read 1.0000002 to 0.9999941, one number for
# all of them in a weighing, the models' own drift between two settles; the next effect up read 0.99987 and is read alone)
NEUTRAL = 2e-5


def _neutral_together(search: Any, effects: dict[str, tuple[float, dict]], before: dict[str, tuple[float, dict]],
                      on_stats: dict, on: float) -> dict[str, tuple[float, dict, dict]]:
    """{effect: _without's answer} for the effects that were neutral in the last weighing (`before`: its uptime_cache) and
    still are on THIS build: with all of them off at once the DPS stays, and each defence floor's stat moves by the sum of
    what they moved one by one. {}: something moved (or the set failed here before), so each is read alone. What one
    reading can't tell apart: two effects that now move the DPS by the same amount in opposite directions."""
    names = [var for var in sorted(effects) if var in before and abs(before[var][0] - 1.0) <= NEUTRAL]
    failed = search.__dict__.setdefault("neutral_failed", set())
    if len(names) < 2 or on < UPTIME_MIN_DPS or frozenset(names) in failed:
        return {}
    objective = search.build.objective
    off = _off_stats(search, {var: effects[var][1] for var in names})
    still = abs(max(objective.dps(off), 0.0) / on - 1.0) <= NEUTRAL
    for stat in {p.stat for p in objective.penalties} if still else ():
        moved = number(off.get(stat)) - number(on_stats.get(stat))
        if abs(moved - sum(number(before[var][1].get(stat)) for var in names)) > 1e-3 * max(1.0, abs(number(on_stats.get(stat)))):
            still = False
    if not still:
        failed.add(frozenset(names))
        return {}
    search.neutral_read = getattr(search, "neutral_read", 0) + len(names)
    return {var: (*before[var], {**on_stats, **{k: number(on_stats.get(k)) + d for k, d in before[var][1].items()}})
            for var in names}


# Support gems whose stats scale with the distance from you to the enemy, by their game text (gem_stat_descriptions.csd,
# build 26476662): choose_distance reads only the build's item and passive lines (sourceLines), so a ranged build with
# Lockdown was never tried at 2 m (COVE9). Found by scratch/search5/distance_supports.py: every English stat text in
# gem_stat_descriptions.csd naming a distance (32 stats) mapped to support gems through GrantedEffectStatSets /
# GrantedEffectStatSetsPerLevel and PoB's gems.json (24 supports). The other 19 of them measure distances between
# enemies, minions, Remnants or objects, or Knockback, not you to the boss (checked: their texts, listed in the script's
# output; second source: poe2db's Lockdown, Close Combat and Longshot pages give the same texts; UNVERIFIED that no
# later patch added another: rerun the script on a new game build).
SUPPORT_DISTANCE_TEXT = {
    "Lockdown": "Supported Skills have more Pin Buildup against enemies within 2 metres of you, scaling to no change "
                "at 12 metres",
    "Close Combat I": "Supported Skills deal more Attack Damage to enemies within 1 metre of you, scaling down to no "
                      "bonus at 3.5 metres or further",
    "Longshot I": "Supported Skills deal more Attack Damage to enemies further than 7 metres from you, scaling down to "
                  "no bonus at 3.5 metres or closer",
}
SUPPORT_DISTANCE_TEXT["Close Combat II"] = SUPPORT_DISTANCE_TEXT["Close Combat I"]
SUPPORT_DISTANCE_TEXT["Longshot II"] = SUPPORT_DISTANCE_TEXT["Longshot I"]


BEST_AILMENT = re.compile(r"^Best \w+ DPS$")  # (PoB's Full DPS ailment rows: the best skill's Ignite / Poison / Bleed)


def own_damage(entries: list[dict] | None) -> dict[str, float]:
    """PoB's SkillDPS rows a skill deals itself (name -> DPS above 0): not the "Best Ignite / Poison / Bleed DPS" rows,
    which take the best ailment of any Full DPS skill whatever that skill's own uses (SEARCH27)."""
    return {e.get("name") or "": float(e.get("dps") or 0.0) for e in entries or []
            if not BEST_AILMENT.match(e.get("name") or "") and float(e.get("dps") or 0.0) > 0}


def rises(before: dict[str, float], after: dict[str, float]) -> bool:
    """Whether some own-damage row is above its value before (a new row counts from 0)."""
    return any(dps > before.get(name, 0.0) * (1 + 1e-9) + 1e-9 for name, dps in after.items())


def support_distance_lines(groups: list[dict]) -> list[str]:
    """The distance texts (SUPPORT_DISTANCE_TEXT) of the support gems socketed in the build's enabled groups."""
    names = {g["name"] for grp in groups if grp.get("enabled", True) for g in grp["gems"]
             if g.get("enabled", True) and g.get("support")}
    return [f"{name}: {SUPPORT_DISTANCE_TEXT[name]}" for name in sorted(names) if name in SUPPORT_DISTANCE_TEXT]


FLASK_VAR = "flaskSlot:"  # a part-time flask or charm effect: "flaskSlot:<slot>:<item name>" (Search.part_time)
# (SEARCH48; MECH120's POE2T6817, an OVERCOUNT that can blow up a headline; the manager 29 Nov 13:20, TOP PRIORITY) With
# the main skill's DPS near 0 (Boyfist's Hammer of the Gods after a Glory press cap: FullDPS 9e-62), each effect's ratio
# r = D(off) / D(on) is ~1e70 and the product of (u + (1 - u) r) over two effects read 1.7e152 (headline 1.6e91), a state
# a search would KEEP. So: (1) below UPTIME_MIN_DPS the weighing is skipped (factor 1: the ratios are numerical noise
# there, and the near-zero headline stands, never raised); (2) the factor is capped at max(1, the largest ratio): the
# time-weighted headline never beats the best state measured (every effect on, or one off). When every effect's r <= 1
# (buffs) and _weigh_shared_flags' correction is <= 1 (it usually is: it puts back a lower all-off case, but that isn't
# guaranteed), the product is <= 1 and the cap can't bind; it binds where ratios above 1 multiply past the best one.
UPTIME_MIN_DPS = 1e-3  # (DPS: far below any build's real damage, far above PoB's float leftovers such as 9e-62)


def capped_uptime_factor(factor: float, ratios: list[float]) -> float:
    """weigh_uptimes' product capped at max(1, the largest ratio) (the block above); with UPTIME_BOUND, at 1."""
    if UPTIME_BOUND:
        return min(factor, 1.0)
    return min(factor, max([1.0, *ratios]))


def bounded_ratio(ratio: float) -> float:
    """(SEARCH57; TIME5's POE2T11046 via the manager 3 Dec, an OVERCOUNT the search chased) A part-time effect's
    without / with ratio as the weighing counts it. An effect up part of the fight can't lift DPS above its always-on
    reading, so each row's share up + (1 - up) x ratio lies between the ratio and 1: a ratio above 1 (the 'without' state
    reads MORE than the 'with' state) is counted as 1 and its row flagged. 68b6d904a1's press-fit state: Meteors (the main's
    damage) out of Full DPS, two chill rows read 249.18 / 213.22, factors 66.6 / 55.9 multiplied: headline 689,383 ->
    30,129,356, score 9.36 -> 13.14. A real effect that costs DPS while up is
    then read always on (MECHD28: such part-time effects exist: the Archon Buffs, KeywordPopups ElementalArchon "Cannot
    deal Non-Elemental Damage with Spells" and Ice / Flame / Lightning Archon's conversion and "Cannot deal" lines, cost a
    spell of another kind its damage while up; whether any is weighed through this path is not traced): a bounded undercount, never the overcount. (SEARCH58) The readings fed to the group corrections
    (_weigh_shared_flags' all-off, _weigh_or_groups' states, and the singles both take) are bounded the same way, so a
    group's expected value is an average of readings <= 1 and its correction can't lift another effect's weight.
    POE2_SEARCH_UPTIME_BOUND=0 = the old reading."""
    return min(ratio, 1.0) if UPTIME_BOUND else ratio


def _weigh_shared_flags(search: Any, effects: dict[str, tuple[float, dict]], on_stats: dict, on: float) -> float:
    """PoB sets UsingFlask while any flask slot is active and UsingCharm while any charm slot is (MECHC10), so with
    two part-time flasks (or charms) each one-off case above keeps the flag up, and the lines on it ("during any
    Flask Effect", "while you have an active Charm") counted whole. One more recalculation per such group, with the
    whole group off, puts the all-off case back (flasks.shared_flag_factor, which labels the slots as independent):
    the multiplier on weigh_uptimes' product, each slot's play note naming it."""
    if on < UPTIME_MIN_DPS:  # (SEARCH48: near-zero DPS, the ratios are noise)
        return 1.0
    slots = {var[len(FLASK_VAR):].split(":", 1)[0]: var for var in effects if var.startswith(FLASK_VAR)}
    factor = 1.0
    for flag, group in flasks.shared_flag_groups(slots).items():
        names = [slots[slot] for slot in group]
        if any(var not in search.uptime_cache for var in names):
            continue
        off = _off_stats(search, {var: effects[var][1] for var in names})  # (SEARCH51: the whole off stats)
        none_ratio = bounded_ratio(max(search.build.objective.dps(off), 0.0) / on)  # (SEARCH58: as the rows)
        share, note = flasks.shared_flag_factor([effects[var][0] for var in names],
                                                [bounded_ratio(search.uptime_cache[var][0]) for var in names], none_ratio)
        factor *= share
        search.__dict__.setdefault("uptime_groups", {})[frozenset(names)] = share
        for var in names:
            row = search.play_notes.get(f"uptime:{var}")
            if row is not None and note:
                row["basis"] += f". {flag}, shared with {len(names) - 1} other slot(s): {note}, x{share:.3f} on "                                     f"their product"
    return factor


def _weigh_or_groups(search: Any, effects: dict[str, tuple[float, dict]], on_stats: dict, on: float) -> float:
    """(SEARCH51; AUDIT48 A48-14 / A48-16, an OVERCOUNT: POE2T0452 x1.0945 on dfb6d407a3) Part-time config boxes PoB reads
    as EITHER / OR (one flag set by several boxes, or a varList tag over their flags: or_flags.linked_groups) were each
    weighed alone, so a line on the shared condition counted whole while two of them were part-time. Per linked group:
    the multiplier or_flags.group_factor gives (1.0 when the group's all-off reading matches its singles' product; else
    the exact average over its boxes' on / off states, each one recalculation), named in each box's play note."""
    from builder.search import or_flags

    if on < UPTIME_MIN_DPS:  # (SEARCH48: near-zero DPS, the ratios are noise)
        return 1.0
    boxes = [var for var, (_, info) in effects.items()
             if not var.startswith((FLASK_VAR, LEDGER_VAR)) and not info.get("in_stats") and var in search.uptime_cache]
    factor = 1.0
    for names in or_flags.linked_groups(sorted(boxes)):
        readings: dict[tuple[int, ...], float] = {}

        def ratio_off(off: tuple[int, ...], names: list[str] = names) -> float:
            if off not in readings:
                stats = _off_stats(search, {names[i]: effects[names[i]][1] for i in off})
                readings[off] = bounded_ratio(max(search.build.objective.dps(stats), 0.0) / on)  # (SEARCH58)
            return readings[off]

        share, note = or_flags.group_factor([effects[var][0] for var in names],
                                            [bounded_ratio(search.uptime_cache[var][0]) for var in names], ratio_off)
        factor *= share
        groups = search.__dict__.setdefault("uptime_groups", {})
        groups[frozenset(names)] = share * groups.get(frozenset(names), 1.0)
        if note:
            for var in names:
                row = search.play_notes.get(f"uptime:{var}")
                if row is not None:
                    row["basis"] += (f". Weighed with {', '.join(effects[v][1]['label'] for v in names if v != var)}: "
                                     f"{note}; x{share:.3f} on their product")
    return factor


def low_life_share(build: Any) -> tuple[float, str]:
    """(SEARCH51; AUDIT48 A48-12, an OVERCOUNT of the Low Life weight, ~3% on its carriers) The share of the damage the
    build deals to the boss while it is on Low Life. Low Life is 35% of the boss's maximum LIFE (KeywordPopups LowLife),
    and its Energy Shield goes first, so of the whole pool (Life + ES = 1) the Low Life part is 0.35 x s, s the Life's
    share (bosses.life_share_of_pool: the worst case 0.922). A build that Culls ends the fight at PoB's threshold c of
    the pool (CullMultiplier = 1 / (1 - c), c already 5% x s and the build's increased Culling Strike Threshold:
    bosses.cull_threshold), so that last part is never dealt: (0.35 s - c) / (1 - c), not 0.35. PoB's CullMultiplier is
    in both DPS readings, so the ratio of the two is the raw one and this share is the time weight's."""
    from builder.search import bosses

    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    life = bosses.life_share_of_pool(boss)
    from builder.search import packs

    if packs.MAP_ENEMY and packs.is_mapping_build(build):  # (R10 MAP3: the map monster PoB scores carries no Energy
        # Shield (packs.map_enemy_config, not a boss); map monsters' own ES not read (some have it: an overcount of the
        # Low Life share there, LOW-MEDIUM); the map's higher Cull, in PoB's CullMultiplier, is taken off below)
        life, boss = 1.0, "a map monster"
    mult = number((getattr(build, "stats", None) or {}).get("CullMultiplier"))  # (the objective's base fields carry it)
    cull = min(max(1.0 - 1.0 / mult, 0.0), 0.99) if mult > 1.0 else 0.0
    share = max(LOW_LIFE_SHARE * life - cull, 0.0) / (1.0 - cull)
    hit_how = ""
    if boss == "a map monster":  # (R10 MAP4, the manager 08:13: each map monster's OWN Low Life, by the hit's size)
        from builder.search import objective as objective_mod, recovery

        stats = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
        monster = packs.monster_life(number(stats.get(recovery.MAPPING_KEY)), stats)
        minion = objective_mod.per_second(stats, "Minion.") > objective_mod.per_second(stats)
        hit = number(stats.get(("Minion." if minion else "") + "AverageDamage"))
        if monster > 0 and hit > 0:
            share = packs.low_life_damage_share(hit / monster, LOW_LIFE_SHARE, cull)
            hit_how = (f"; each hit {hit:,.0f} against an average map monster's {monster:,.0f} Life ({hit / monster:.0%} "
                       f"of it): {share:.1%} of the damage lands on Low Life (a hit that kills from above 35% deals none "
                       "there)")
    how = (f"Low Life is 35% of {boss}'s Life, {life:.1%} of its Life + Energy Shield"
           + (f"; the build Culls at {cull:.1%} of the pool (PoB's CullMultiplier x{mult:.3f}), never dealt"
              if cull > 0 else "") + hit_how)
    return share, how


# (SEARCH51) Search.include_granted's retry: a granted skill's trial that failed runs again only when the build's items,
# groups or passives changed, or its score moved more than this (ln units: ~0.1% of DPS) since the failure
GRANTED_RETRY_SCORE = 0.001


def granted_state(search: Any) -> tuple:
    """(SEARCH51) The build's structure for include_granted's retry: each slot's item text, every group's flags and gems
    (name, level, quality, on), the allocated passives."""
    build = search.build
    items = tuple(sorted((slot, getattr(option, "raw", None)) for slot, option in build.equipped.items()
                         if option is not None))
    groups = tuple((g["index"], g["enabled"], g["fullDPS"],
                    tuple((x.get("name"), x.get("level"), x.get("quality"), x.get("enabled")) for x in g["gems"]))
                   for g in build.groups())
    tree = tuple(sorted(held_passive_ids(build)))  # (FIXUP10: an ascendancy change that grants a skill counts too)
    return items, groups, tree


# A ledger condition the fight holds for part of it (Assumptions.ledger_part_time: Adaptive Skin's elements the boss hit
# you with Recently, AUDIT25 A25-48): counted at its share inside PoB's stats (Multiplier:LedgerShare<id>, its `share:`
# lines), so its weighing factor is 1 ("in_stats": the share isn't counted twice); _switch turns it off through
# Assumptions.ledger_switch, and floor_without reads the floors with it off (they count an effect only at full uptime).
LEDGER_VAR = "ledger:"


def uptime_confidence(conditions: Any, var: str) -> str:
    """(SEARCH60; MECH132 via the manager 4 Dec: AUDIT57 quoted 2b75e's Freeze 42% / Chill 97% as 'theory', SEARCH's blanket
    label, not the models' own) a part-time effect's note carries its OWN model's confidence for the uptime, where the
    model gives one (conditions.uptime_confidence: var -> label, filled by the lane that owns the uptime), and says so
    where it doesn't; the weighing's own assumption (the effects independent of each other) is labelled apart."""
    own = (getattr(conditions, "uptime_confidence", None) or {}).get(var)
    uptime = f"the uptime {own} (its model's)" if own else "the uptime: its model gives no label (UNLABELLED)"
    return f"{uptime}; weighed as independent of the other part-time effects: theory"


def _part_time(search: Any) -> dict[str, tuple[float, dict]]:
    """The effects on for only part of the fight: var -> (share, info). The conditions' (conditions.uptimes, the active
    ones) and the flask and charm slots up between gear.FLASK_ON (7%) and gear.FLASK_WHOLE (99.5%) of the fight
    (Gear.part_time, FLASK_VAR; MECHC5's spec), switched through _switch. (A search without gear: the conditions' only.)"""
    conditions = search.conditions
    out = {var: (up, conditions.active[var]) for var, up in conditions.uptimes.items() if var in conditions.active}
    gear = getattr(search, "gear", None)
    for slot, (up, name) in (gear.part_time() if gear is not None else {}).items():
        out[f"{FLASK_VAR}{slot}:{name}"] = (up, {"label": f"{name} ({slot})", "value": True, "off": False})
    for name, up in sorted((getattr(getattr(search, "assumptions", None), "ledger_part_time", None) or {}).items()):
        if up > 0:
            out[f"{LEDGER_VAR}{name}"] = (up, {"label": f"{name} (a ledger condition, counted at its share)",
                                               "value": True, "off": False, "in_stats": True})
    from builder.search import missing6

    return missing6.weighed_between(getattr(search, "build", None), out)  # (MISSING6, U156: Consumed ailments, between the hits)


def _uptime_floor_rows(search: Any, var: str, up: float, on_stats: dict, off_stats: dict,
                       deltas: dict) -> list[tuple[str, float, float, float]]:
    """weigh_uptimes' defence rows for one part-time effect: (floor label, with it, without, time-weighted), the
    time-weighted figure u x with + (1 - u) x without. A flask slot PoB counts in its own regeneration while it's up
    (kept at full: Enduring Elixirs' Life flask, Melting Maelstrom's own Mana line; flasks.pob_counts_whole's note,
    MECHC25) holds PoB's whole flask recovery AND ours (Gear.recovery_stats, which doesn't follow the slot's flag) with
    it on, and ours alone with it off, so that weighting counted its recovery twice (MECHC25; SEARCH22). Its rows are:
    with it, PoB's alone (ours taken off); without, none from it (ours taken off too); time-weighted, ours alone (its
    recovery at the rate its charges allow: what the floors read) where ours moves the floor, else the weighting."""
    objective = search.build.objective
    plain = [(p.label, number(on_stats.get(p.stat)), number(on_stats.get(p.stat)) + deltas[p.stat])
             for p in objective.penalties if p.stat in deltas]
    ours, field = _pob_counted_flask(search, var, deltas)
    if ours <= 0:
        return [(label, a, b, up * a + (1 - up) * b) for label, a, b in plain]
    from builder.search.objective import with_boss_recovery, with_life_es

    def less_ours(stats: dict) -> dict:
        return with_life_es(with_boss_recovery({**stats, field: number(stats.get(field)) - ours}))

    up_stats, down_stats = less_ours(on_stats), less_ours(off_stats)
    rows = []
    for p in objective.penalties:
        if p.stat not in deltas:
            continue
        a, c, b = number(up_stats.get(p.stat)), number(down_stats.get(p.stat)), number(off_stats.get(p.stat))
        rows.append((p.label, a, c, b if abs(b - c) > 1e-9 else up * a + (1 - up) * c))
    return rows


def _pob_counted_flask(search: Any, var: str, deltas: dict) -> tuple[float, str]:
    """(our recovery a second, its field) for a part-time Life / Mana flask slot (FLASK_VAR) whose recovery PoB also adds
    to its own regeneration while the slot is on: the effect kept when the pool fills (the build's Enduring Elixirs
    flag for Life, flasks.Charges.life_effect_kept; the flask's own Mana line, flasks.KEPT_AT_FULL) and the slot's on /
    off recalculation moving that pool's RegenRecovery (measured, not read off the text alone). (0.0, "") otherwise."""
    gear = getattr(search, "gear", None)
    if gear is None or not var.startswith(FLASK_VAR):
        return 0.0, ""
    slot = var[len(FLASK_VAR):].split(":", 1)[0]
    pool, option = flasks.slot_pool(slot), search.build.equipped.get(slot)
    if pool not in flasks.RECOVERY_FIELDS or option is None or number(deltas.get(f"{pool}RegenRecovery")) >= 0:
        return 0.0, ""
    charges = getattr(gear, "charges", None)
    kept = (getattr(charges, "life_effect_kept", False) if pool == "Life"
            else flasks.KEPT_AT_FULL["Mana"] in (option.raw or "").lower())
    if not kept or charges is None:
        return 0.0, ""
    ours = flasks.recovery_per_second(gear.flask_info([option.raw])[0], charges, pool, option.raw)
    return ours, flasks.RECOVERY_FIELDS[pool]


def _switch(search: Any, values: dict[str, Any]) -> None:
    """Set part-time effects on or off: PoB config vars, and flask / charm slots (FLASK_VAR) through the slot's active
    flag (the item stays equipped; its recovery, Gear.recovery_stats, doesn't depend on the flag: _uptime_floor_rows)."""
    config = {}
    for var, value in values.items():
        if var.startswith(LEDGER_VAR):
            switch = getattr(search.assumptions, "ledger_switch", None)
            if switch is None:
                switch = search.assumptions.ledger_switch = {}
            switch[var[len(LEDGER_VAR):]] = bool(value)
        elif var.startswith(FLASK_VAR):
            slot = var[len(FLASK_VAR):].split(":", 1)[0]
            option = search.build.equipped.get(slot)
            if option is not None:
                search.build.equip(slot, option, active=bool(value))
        else:
            config[var] = value
    if config:
        search.build.set_config(config)


def _all_off(search: Any, infos: dict[str, dict], on_stats: dict) -> dict:
    """One recalculation with every given part-time effect off, then back on: the stats that change (off - on).
    The order the effects are switched in (a frozenset's, floor_without) can't change the result: each config var writes
    its own key and bridge.setConfig rebuilds the mod list once after all of them; each flask slot and ledger switch is
    its own key; and the stats are read after the last recalculation (SEARCH17, PERF12's open question)."""
    off_stats = _off_stats(search, infos)
    return {k: number(v) - number(on_stats.get(k)) for k, v in off_stats.items()
            if isinstance(v, (int, float)) and number(v) != number(on_stats.get(k))}


def _floor_texts(search: Any) -> list[str]:
    """The build's lines (the bridge's sourceLines), for floor_without's negated boxes."""
    return [line["text"] for line in search.build.call("sourceLines")["lines"]]


def _off_stats(search: Any, infos: dict[str, dict]) -> dict:
    """(SEARCH51) The whole stats with every given part-time effect off (then back on), for a DPS reading. _all_off's
    deltas keep only the NUMBERS that changed, so on top of the on-stats they keep the ON state's SkillDPS breakdown
    (PoB's per-skill rows, "Best Poison DPS" ...), which objective.dps reads: dfb6d407a3 with Bleeding off read 0.829
    that way against 0.940 from the real off stats (its Best Poison DPS falls 313,850 -> 261,632 through an "affected
    by Ailments" line; POE2T0148). The floors read numbers only and keep _all_off."""
    made = (getattr(search, "side_ahead", None) or {}).get(("off", tuple(sorted(infos))))
    if made is not None:  # (PERF192 row 4)
        return dict(made)
    settle = _apply_to_rest if OFF_REST else (lambda s: s.assumptions.apply())
    if plain := getattr(search, "weigh_plain", False):  # (U330: once, where an effect counts through the models alone)
        through = plain == "floors" and any(var.startswith(LEDGER_VAR) for var in infos)
        settle = (lambda s: s.assumptions.apply()) if through else (lambda s: None)
    _switch(search, {var: info.get("off", False) for var, info in infos.items()})
    settle(search)
    off_stats = dict(search.build.stats)
    _switch(search, {var: info["value"] for var, info in infos.items()})
    settle(search)  # (SEARCH57, MECHB96: back on AT REST, so nothing after this reads a state one apply behind)
    return off_stats


# A gate that compares code, not PC load (SEARCH19; the manager's 14 Nov 02:40 item): with the payload's "cpu_clock" set
# (Run's cpu_clock, gate4 --cpu), a worker's search time is its own processor time (time.process_time: the worker's Python
# and its in-process PoB, builder.pob.lua), so a busy PC stretches the run's wall time but not the work each task does.
# The search's deadlines and hard stop all read builder.clock.now, which this swaps in the worker process only.
CPU_CLOCK = "cpu_clock"

# (SPEED2, on loan from SEARCH; the manager's 10:40 ruling, 23 Nov; OFF by default: POE2_SEARCH_WORK_CLOCK=1, gate4 --work)
# Why two gates on one seed and one commit differ: a processor second buys a different amount of work on a loaded PC, so
# each task stops at a different point (2b75d: 118,027 and 97,593, SEARCHB6's gate-6327 / 6331; SPEED1 report 6b). On this
# clock a task's time is a fixed cost per engine call that reached Lua, so the same calls stop at the same point.
# The costs are each method's mean processor seconds per call (per what-if case for the delta methods), measured in
# --cpu 600 gates on 2b75b, c, d, e (seed 1, default switches; POE2T7842-7845, SPEED2's scratch fit_costs.py) and scaled by
# 1.024 so the Python time between calls is spread over them. The first table (two hooked profiles) charged 1.5-2.4x
# too much, unevenly (2b75d: supports got 2,127 evaluations against 27,911 on --cpu). LOW: they set how far a gate goes and
# each step's share, not any score.
WORK_CLOCK = os.environ.get("POE2_SEARCH_WORK_CLOCK", "0") == "1"
WORK_COST = {"setAssumptions": 0.0905, "setGroup": 0.089, "equip": 0.0672, "setConfig": 0.089, "useRates": 0.0071,
             "loadXml": 0.2912, "allocate": 0.0974, "monsterRates": 0.5919, "activeSkills": 0.00059,
             "removeGroup": 0.0885, "sourceLines": 0.0013, "minionSkillHit": 0.0127, "exportXml": 0.0284,
             "stats": 0.00013, "facts": 0.0018, "groups": 0.00047, "equipped": 0.0033, "frontier": 0.0086,
             "getConfig": 0.0002, "setAttributes": 0.0691, "setMonster": 0.0922, "syncMonsters": 0.0172,
             "attributeNodes": 0.00024, "setRates": 0.0079, "resetConfig": 0.087, "allocatedNodes": 0.0013,
             "jewelTraits": 0.0312, "newBuild": 0.0856, "applyPassiveCorrections": 0.0167, "setClass": 0.0488,
             "conqueredNodes": 0.00078, "chargeGain": 0.00069, "shockMagnitude": 0.00012, "setLevel": 0.0336,
             "gemRequirements": 0.00079, "flaskData": 0.0048, "supportCandidates": 0.0012, "pointBudget": 0.00012,
             "usageRules": 0.0067, "radiusJewels": 0.00051, "radiusModel": 0.00077, "cullSplit": 3e-05,
             "jewelSockets": 0.00031, "questOptions": 0.00057, "characterRunes": 0.00047, "summary": 0.00067,
             "unsupportedInBuild": 0.0, "cursesInflicted": 0.0}
WORK_COST_PER_CASE = {"itemDeltas": 0.0086, "nodeDeltas": 0.008, "gemDeltas": 0.0074, "timelessDeltas": 0.008}
WORK_COST_OTHER = 0.004751  # (any other method that reaches Lua: the median call)
WORK_READ = 0.0001  # (each clock reading, so a loop that calls no engine still reaches its deadline)


class WorkClock:
    """A worker's search time counted in work done, not seconds passed."""

    def __init__(self) -> None:
        self.spent = 0.0

    def now(self) -> float:
        self.spent += WORK_READ
        return self.spent

    def charge(self, method: str, cases: int) -> None:
        self.spent += (WORK_COST_PER_CASE[method] * cases if method in WORK_COST_PER_CASE
                       else WORK_COST.get(method, WORK_COST_OTHER))

    def watch(self, engine: Any) -> None:
        real = engine.call

        def call(method: str, **args: Any) -> Any:
            before = engine.lua.calls
            try:
                return real(method, **args)
            finally:
                if engine.lua.calls != before:  # (a read the engine's cache answered costs nothing)
                    self.charge(method, len(args.get("cases") or ()))

        engine.call = call


def use_cpu_clock(payload: dict, engine: Any = None) -> None:
    if not payload.get(CPU_CLOCK):
        return
    if WORK_CLOCK and engine is not None:
        if not isinstance(getattr(clock.now, "__self__", None), WorkClock):
            work = WorkClock()
            work.watch(engine)
            clock.now = work.now
        return
    if clock.now is not time.process_time:
        clock.now = time.process_time


# (PERF192; the manager 22 Dec 15:30: "on a loaded PC a player gets a worse build: a product fault") The finish's windows and its
# hard end count the time its worker got the processor (clock.WorkedClock), not the time that passed. On a busy PC the same
# steps then make the same choices and the finish takes longer, where before each step was cut at less work: run1fixed,
# one code and one state, 8% less DPS at 238 processor seconds in 548 s than at 377 in 694 (POE2T37163 / 37067: "unspent
# spirit" stopped at 8.7 processor seconds against 25.7). THE USER's rule: never a worse result for being on time.
# FINISH_SLOWEST: at most this many times the planned time (a third of a processor or more is a busy PC, less is a stuck
# one). A time budget (LOW), not a game number. POE2_FINALIZE_WORKED_CLOCK=0: the time that passed, as before.
FINISH_SLOWEST = 3.0


def finish_clock(payload: Any) -> contextlib.AbstractContextManager:
    """Every deadline inside it on the worked clock (a gate's own clocks, use_cpu_clock, count work already)."""
    if (os.environ.get("POE2_FINALIZE_WORKED_CLOCK", "1") == "0" or not isinstance(payload, dict) or payload.get(CPU_CLOCK)):
        return contextlib.nullcontext()
    return clock.worked(FINISH_SLOWEST)


def on_finish_clock(task: Any) -> Any:
    """A finish's task (engine, report, payload, ...) on finish_clock; its result says what the clock left out."""
    @functools.wraps(task)
    def run(engine: Any, report: Any, payload: dict, *args: Any, **kwargs: Any) -> Any:
        with finish_clock(payload) as worked:
            out = task(engine, report, payload, *args, **kwargs)
            if worked is not None and isinstance(out, dict):
                out["busy_seconds"] = round(worked.left_out(), 1)
            return out
    return run


# (PARSE19, the manager 18 Dec 11:09) a seeded / restarted task weighs its seed (or floor) at its own part-time weighing
# before the snapshot the search must not fall below, reads the seed's numbers then, and weighs the found build before
# that comparison (Search.run's weigh_floor). POE2_SEARCH_SEED_WEIGHED=0: as before (the seed unweighed, its numbers
# read at the end with the found build's factors)
SEED_WEIGHED = os.environ.get("POE2_SEARCH_SEED_WEIGHED", "1") != "0"


def seed_numbers(objective: Any, stats: dict) -> dict:
    """A seed's reported numbers under `objective` as it stands (its factors: call it at the seed's own weighing). (SEARCHB49)
    `short`: what it misses, as a result's own rows; `has`: its own figure for each floor among them; `full`: read on Full DPS."""
    found = objective.deficits(stats)
    labels = [label for label, _, _ in found]
    return {"dps": objective.dps(stats), "value": objective.value(stats), "score": objective.score(stats), "deficits": labels,
            "short": [{"label": label, "amount": amount, "hard": hard} for label, amount, hard in found],
            "has": {p.label: number(stats.get(p.stat)) for p in getattr(objective, "penalties", None) or () if p.label in labels},
            "full": bool(getattr(objective, "full", False))}


def optimize_task(engine: Any, report: Any, payload: dict, skeleton: dict, seconds: float, seed: int = 0,
                  state: dict | None = None, goal: str | None = None, full: bool = False, curses: bool = False,
                  last: bool = False, coarse: float = 0.0, coarse_probe: float = 0.0,
                  coarse_only: bool = False, half: str | None = None, quick: bool = False, drop: bool = False,
                  apart: list | None = None, offers: list | None = None, exchange: bool = False, rest: float = 0.0) -> dict:
    """`goal` overrides the request's (a balanced run's boss-DPS searches); the result's `value` is
    on that goal, so the run ranks results on its own goal from `dps` and `clear`. `full`: scored on PoB's Full
    DPS, as the delivered build is, the damaging non-main groups included (the run's focus stage). `half` (MISSING6,
    U104, POE2_BALANCED_MAP): the side, "boss" or "map", a balanced line's first pass works on; None: the map side is
    only read, once, at the task's end. `quick` (U330 B): the task is the setup's quick turn (quick_turn), no fine step.
    `drop` (U330 E): a new setup that isn't ready when half of the task is over ends there ("not_ready", probe_drop).
    `apart`, `offers`, `exchange` (U330 G, share_finds): which of its setup's engines this is, of how many; what the others
    found, tried first; and whether the task is only that. `rest` (U330 I, quick_waves): seconds for what a short quick turn left
    open on the build, before any fine step."""
    use_cpu_clock(payload, engine)
    deadline = clock.now() + seconds
    wall, left_out = time.perf_counter(), clock.paused()
    search = Search(engine, report, payload, skeleton, seed, goal=goal, full=full)
    search.weigh_plain = "floors" if quick_turn.plain_on() else False
    halves = both_halves.begin(search, half)
    start = floor = seed_start = None
    coarse_row, not_ready = None, False
    only = coarse_only and state is not None and coarse_fill.on()  # (SEARCHB38: run.py's coarse round)
    if state is not None:
        search.load(state)
        if halves is not None:
            halves.resume(state.get("halves"))
        if full:
            search.include_in_full_dps()
        if apart:
            share_finds.begin(search, apart)
        if only:
            # (SEARCHB38, THE USER 18 Dec: "a coarse pass that goes thru each part of the build and fills in everything
            # ... after that's done, then the fine pass starts") run.py's coarse round: this task runs ONLY the coarse
            # pass, pass after pass until the line is whole (or no pass gains, or its seconds end); no fine step
            from builder.pob.pool import Cancelled as _Cancelled

            try:
                coarse_row = coarse_fill.until_whole(search, deadline, "round")
            except _Cancelled:
                coarse_row = None
        elif coarse > 0 and coarse_fill.on():
            # (SEARCHB34, THE USER 18 Dec: coarse first, then fine) every open part of the line's build filled before the
            # fine pass's steps; before a restarted line's floor, so the floor it never falls below is the whole build
            coarse_row = coarse_fill.coarse_pass(search, min(deadline, clock.now() + coarse), "task")
        if state.get("restarted") and not only:
            # A line restarted from the best line's state (run.restart_behind) starts with a kick from its own rng:
            # the search is deterministic from a state until its first kick, which a 235 s round seldom reaches, so
            # copies did the same work (2b75b POE2T649 and POE2T654: all five round-3 tasks the same evals and DPS).
            # It never ends below the state it was given
            if SEED_WEIGHED:  # (PARSE19: the floor's score at its own part-time weighing, as Search.run compares it)
                search.weigh_uptimes()
            if halves is not None:
                halves.start()
            floor = search.build.snapshot()
            search.kick()
            if halves is not None:
                halves.changed()
    elif search.skeleton.seeded:
        # The search never ends below the PoB code it started from (PLAN.md §8, gate 4)
        search.setup_seed()
        search.settle_still()  # (SEARCH29: the start is the settled build, MECHC40's item (b))
        relevel_all(search, "seed")  # (SEARCH64; GEM69 / THE USER 4 Dec: the seed's gems at the highest payable level)
        if usable_gems.fit_seed(search):  # (MECHR63: a start that was usable as pasted stays usable)
            search.settle_still()
        if SEED_WEIGHED:
            # (PARSE19, the manager 18 Dec 11:09; focus.py's TRAIN185 fix) the seed at ITS OWN part-time weighing before
            # its snapshot: unweighed, its score (uptime_factor 1) was the floor Search.run held every weighed build to,
            # and its numbers were read after the search with the FOUND build's factors on the seed's stats
            search.weigh_uptimes()
        if halves is not None:
            halves.start()
        start = search.build.snapshot()
        if SEED_WEIGHED:
            seed_start = seed_numbers(search.build.objective, start["stats"])
            if clear := getattr(search.build.objective, "clear", None):
                seed_start["clear"] = clear(start["stats"])["score"]  # (SEARCHB49: Run.against_start ranks it on the run's goal)
            if reading := getattr(search, "required_reading", lambda: None)():  # (SEARCHB49: and the required skills it doesn't use)
                seed_start["short"] += search.unused_required(reading)
        getattr(search, "press_unpressed", list)()  # (AUDIT111 A67-576: `start` above is the build as delivered, and the floor of what follows)
    else:
        search.setup()
        if drop and probe_drop.late(deadline - seconds, seconds):  # (U330 E)
            only = not_ready = True
    if clock.now() > deadline:  # setup doesn't stop for the deadline: say so if it took the task's time
        search.overrun["setup"] = round(clock.now() - deadline, 2)
    from builder.pob.pool import Cancelled

    if quick or rest:
        only = only or quick
        try:
            coarse_row = quick_turn.run(search, deadline if quick else min(deadline, clock.now() + rest))
        except Cancelled:
            only = True
            search.build.report = None  # (as below: its state is what the run gets)
        if start is not None and start["score"] > search.build.score:  # (never below the PoB code it started from)
            search.build.restore(start)
    if offers:  # (U330 G)
        try:
            share_finds.take(search, offers, deadline if exchange else min(deadline, clock.now() + share_finds.window(seconds)))
        except Cancelled:
            search.build.report = None  # (as above)
            only = True
    only = only or exchange
    if not only:  # (SEARCHB38: a coarse-round task runs no fine step)
        try:
            if fine_turns.on():  # (U330 C: a step of the other skills' turns, for each line)
                search.gems.curse_task = True
            elif curses:  # (SEARCH29, the manager 19 Nov 06:50: the seeded curse trial once per RUN: run.py flags one task)
                search.gems.curse_task = True
                search.step("curses", search.gems.curse_round, deadline)
            regrow = LINE_REGROW and last  # (SEARCH35: the line's last focus task; run.py's `last`)
            jewels_module.last_task_round(search, last, seconds, deadline)  # (JEWEL10: POE2_SEARCH_JEWEL_LAST_TASK, OFF)
            # (SEARCHB34, COARSE_PROBES: a probe keeps `coarse_probe` seconds at its end to coarse-fill its line, so the
            # halving cut ranks whole builds; run.py sizes it from the last round's measured coarse seconds)
            probe_fill = coarse_probe if coarse_probe > 0 and coarse_fill.probes_on() else 0.0
            if halves is not None:  # (MISSING6, U104: the last reading ends by the deadline too)
                halves.start()
                deadline -= min(halves.reserve(), 0.2 * seconds)
            search.run(deadline - (LINE_REGROW_SHARE * seconds if regrow else 0.0) - probe_fill, best=start or floor,
                       weigh_floor=SEED_WEIGHED and (start or floor) is not None)
            if regrow:
                search.step("line regrow", search.line_regrow, deadline - probe_fill)
            if probe_fill:
                coarse_fill.count_passes(search, getattr(search, "passes_done", 0))  # (the passes ran before these picks)
                coarse_row = coarse_fill.coarse_pass(search, deadline, "probe")
        except Cancelled:
            # (UI10, 22 Dec) nobody reads this task's progress any more, and its report raises Cancelled again at every
            # evaluation: a put-back below then lost the task, and with it all it had found
            search.build.report = None
            kept = start or floor
            if halves is not None:
                halves.home()
            if kept is not None and kept["score"] > search.build.score:
                search.build.restore(kept)
            search.keep_feasible()
    if halves is not None:  # (MISSING6, U104: the result ranks on the true pair)
        halves.finish()
    coarse_fill.count_passes(search, getattr(search, "passes_done", 0))  # (SEARCHB34: the fine pass reached them)
    summary = search.summary()
    if coarse_row is not None:
        summary["coarse"] = coarse_row
    if not_ready:
        summary["not_ready"] = True
    if getattr(search, "line_regrow_rows", None) is not None:
        summary["line_regrow"] = search.line_regrow_rows
    # The task's wall time and what its clock left out as suspended (the queue's holds), to check the budget held
    summary["wall"] = round(time.perf_counter() - wall, 2)
    summary["ran"] = [round(time.time() - summary["wall"], 2), round(time.time(), 2)]  # when, across processes
    summary["left_out"] = round(clock.paused() - left_out, 2)
    if getattr(search, "radius_lost", None):  # (R10 REL1: the code's passives the 1.0 load dropped, 1.0.0 line 1514)
        summary["radius_lost"] = search.radius_lost
    if start is not None:
        if seed_start is None:  # (POE2_SEARCH_SEED_WEIGHED=0: as before, the found build's factors)
            seed_start = seed_numbers(search.build.objective, start["stats"])
        summary["seed_start"] = {**seed_start, "notes": search.seed_notes}
    summary["alt_advice"] = advice.task_field(search.build.objective)  # (ADVICE1: the best named-main rule-breaker)
    handed = search.state()
    if apart:
        handed["finds"] = share_finds.finds(search)
    if halves is not None:
        handed["halves"] = halves.carried()
        halves.close()
    return {**summary, "state": handed}


def apply_passive_corrections(build: Any, ctx: Any) -> dict | None:
    """The ledger's corrections for passive lines PoB ignores (translated lines, Ledger flags / multipliers, drops), put
    on the engine's tree (bridge applyPassiveCorrections: once per tree and node|entry, so a repeat call adds nothing).
    Every path that loads a build and scores it calls this (SEARCH63: gate4's references, own_config_dps, fresh_score
    and the baseline missed it, so they read none of the corrections a searched build gets). The bridge's answer
    ({applied, failed}) or None when the ledger has none. (OLD1, U278 (12)) With them its lines for tattooed Runes."""
    from builder.ledger.items import tattoo_corrections

    nodes = ctx.passive_corrections
    if not nodes:
        return None
    return build.call("applyPassiveCorrections", nodes=nodes, runes=tattoo_corrections())


def boss_config(request: Any) -> dict:
    """resetConfig's `boss` argument when the request names a boss (MECH50's presets, builder/search/bosses.py): {} for
    none, and while bosses.py isn't in this tree, so the bridge writes its own default (the Arbiter of Ash once 95eceb1
    lands, PoB's otherwise)."""
    name = getattr(request, "boss", None)
    if not name:
        # (R10 MAP2, the manager's 16:33 ruling) a mapping request naming no boss: its damage is scored against the MAP
        # MONSTERS (packs.map_enemy_config: their resistances / Armour / Evasion / Culling threshold at the area level,
        # not a boss); boss_stats carries the same level and juice
        from builder.search import packs, recovery

        stats = boss_stats(request)
        if packs.MAP_ENEMY and packs.active(stats):
            return {"boss": packs.map_enemy_config(stats[recovery.MAPPING_KEY], stats.get(packs.JUICE_KEY))}
        return {}
    try:
        from builder.search import bosses
    except ImportError:
        return {}
    from builder.search import boss_hits  # (its hits per damage type, MECHC6; resetConfig's default is the default's)

    return {"boss": bosses.config_vars(name), "bossHits": boss_hits.config_vars(name)}


def boss_stats(request: Any) -> dict:
    """The request's boss for the models that read it from the stats (boss_hits.boss_name's `_boss`: its hits per
    damage type, red-flash share): {} when it names none (they use the default preset)."""
    name = getattr(request, "boss", None)
    if name:
        return {"_boss": name}
    # (R10 MODEL22: recovery.MAPPING_KEY's note) a mapping request naming no boss: its Mind over Matter drain reads the
    # mapping damage profile at the request's level
    from builder.search import recovery

    if recovery.MOM_MAPPING_PROFILE and str(getattr(request, "objective", "") or "") in ("mapping", "Objective.MAPPING"):
        from builder.search import packs  # (R10 MAP1: the request's map juice, packs.JUICE)

        return {recovery.MAPPING_KEY: float(min(getattr(request, "level", 0) or 0, recovery.MAPPING_MAX_LEVEL)),
                packs.JUICE_KEY: packs.juice(getattr(request, "map_juice", None))[0]}
    return {}


MAX_EXTRA_POINTS = 2  # (R54-7: the Martyr of the First Edict's and Olroth's Boon's, one each)


MAIN_DPS_FIELDS = [p + f for p in ("", "Minion.") for f in ("CombinedDPS", "ShowAverage", "CullMultiplier",  # (main_dps's)
                                                            "ReservationDpsMultiplier", "TotalDPS", "AverageDamage",
                                                            "TotalDotDPS")]


def paste_readings(engine: Any, facts: dict, saved: str | None) -> dict[str, float]:
    """(SEARCHD4) PoB's DPS of each of the paste's other active skills as the main one (its group made main), only to
    order free_main_skills' candidates: the probes score them for real."""
    readings: dict[str, float] = {}
    for group in engine.call("groups")["groups"]:
        if group.get("enabled") is False:
            continue
        for position, active in enumerate(group.get("skills") or [], start=1):
            name = active.get("name")
            if not name or name == saved or name in readings:
                continue
            engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=position)
            readings[name] = main_dps(engine.call("stats", fields=MAIN_DPS_FIELDS))
    return readings


# (SEARCHD6) the one stat that doubles a skill's limit, skill_has_double_limit, sits only on Overabundance III (checked:
# GrantedEffectStatSets implicit / constant stats, GrantedEffectStatSetsPerLevel, Mods, PassiveSkills, game 26650308;
# no second source checked: UNVERIFIED); PoB's data has no such gem
DOUBLE_LIMIT_SUPPORTS = {"SupportIncreaseLimitPlayerThree"}


def temporary_minions(row: dict, types: set[str], reviving: dict[tuple, bool]) -> bool:
    """(SEARCHD8) Whether a gem count's skill summons Temporary minions, for Archon of Undeath's limit (KeywordPopups
    TemporaryMinion: "A Temporary Minion is a Minion that does not revive after it dies"; no skill type says it: checked,
    ActiveSkillType's rows): a minion skill whose minions PoB doesn't flag RevivingMinion (the game's
    is_resummoning_minion; Skeletal Warriors carry it, Raging Spirits, Raise Zombie, Manifest Rune, Wardbound Minions and
    Skyfall don't). Before: "CreatesMinion and not Persistent", which read Raging Spirits (a Persistent buff whose spirits
    don't revive) as not Temporary. A skill PoB lists no summon for keeps that older reading."""
    if not row.get("minion"):
        return False
    known = reviving.get((row.get("group"), row.get("name")))
    if known is not None:
        return not known
    return "CreatesMinion" in types and "Persistent" not in types


# (SEARCHD10; RESEARCH84 R84-3 via the manager's held note, 2 Dec) Minion skills read as Temporary (temporary_minions:
# PoB flags no revive) whose Temporary standing research rated below HIGH: the note carries it with a row at the limit
# without Archon of Undeath. Raging Spirits: MEDIUM-HIGH (the game: a Temporary Minion "does not revive after it dies";
# the skulls last 5 s and never revive; "Persistent" means toggled / reserving Spirit, not reviving; Odealo's 0.5.0
# Raging Spirits Lich guide counts them under the Temporary Minion limit mods and Archon of Undeath's doubling); not HIGH:
# no source shows the in-game limit going 10 -> 20. The limit binds only above ~1 Fire cast a second (2 skulls a cast,
# 5 s each).
TEMPORARY_BY_RESEARCH = {
    "Raging Spirits": "read as Temporary Minions (RESEARCH84 R84-3, MEDIUM-HIGH: they never revive; no source shows its "
                      "limit doubled in game); row: not Temporary, {cap} (its own limit)",
}


def gem_count_cap(row: dict, bond: bool = False, undeath: tuple[float, float] | None = None,
                  temporary: bool = False) -> tuple[int, str]:
    """(SEARCHD6) What a pasted gem count is held to (Search.fit_gem_counts), from bridge.gemCounts' row, with why:
    - a skill with its own instance-limit stat: a totem's, PoB's totem limit (its own stat and the build's lines); any
      other, that stat at the gem's level + PoB's AdditionalCooldownUses for it (its supports' base_limit_+, Overabundance
      I / II, and the build's "to Limit" lines) + "Temporary Minion Skills have +N to Limit" for a minion skill, doubled
      by Overabundance III;
    - a minion skill with no limit stat (Skeletal Warriors, Spectres: the game data carries none): the saved count is
      KEPT (UNVERIFIED how many the game allows; never cut on an unread limit);
    - any other skill: 1 (one instance; a saved count there stands for hits the player expects, which our models rate).
    (SEARCHD7; RESEARCH77 R76-8 via the manager 1 Dec 05:48: Overabundance III isn't the only Limit doubler) `bond`: the
    build holds Ancestral Bond, "Your Totem Limit is doubled" (passive_skill_stat_descriptions keystone_ancestral_bond;
    PoB's ModCache 9994 leaves the line unparsed, so its totem limit isn't doubled): a totem's limit x2. `undeath`:
    Archon of Undeath's (share of the fight it's up, the limit's factor while up), MECH-C's Assumptions.undeath_limit
    (models.UNDEATH_LIMIT_STAT: its gains from the build's Command skills / Offerings, no flat rate), for a `temporary`
    minion skill (KeywordPopups UndeadArchon: "Temporary Minion Skills have 100% more Limit of Minions summoned"; a
    Temporary minion "does not revive after it dies"): its limit mixed over the fight, (1 - up) x limit + up x limit x
    factor, rounded to the nearest whole minion (a count is whole)."""
    count = int(entry_count(row.get("count")))
    own = list(row.get("own") or [])
    if own:
        base = max(int(number(o["value"])) for o in own)
        name = max(own, key=lambda o: number(o["value"]))["id"]
        lines = int(number(row.get("limitLines")))
        if "totems_allowed" in name and number(row.get("totemLimit")) > 0:  # (PoB's totem limit: its own stat and the
            totems = int(number(row["totemLimit"]))                          # build's totem lines; base_limit_+ apart)
            return max((totems + lines) * (2 if bond else 1), 1), (
                f"its totem limit, {totems} ({name} {base} and the build's totem lines)"
                + (f", +{lines} from its supports and the build's 'to Limit' lines" if lines else "")
                + (", doubled (Ancestral Bond: 'Your Totem Limit is doubled')" if bond else ""))
        minion = int(number(row.get("minionLimitLines"))) if row.get("minion") else 0
        double = bool(set(row.get("supports") or []) & DOUBLE_LIMIT_SUPPORTS)
        cap = (base + lines + minion) * (2 if double else 1)
        parts = [f"{name} {base}"] + ([f"+{lines} from its supports and the build's 'to Limit' lines"
                                       + (" (may include cooldown uses: UNVERIFIED)" if row.get("cooldown") else "")]
                                      if lines else [])             + ([f"+{minion} to its minion limit"] if minion else []) + (["doubled (Overabundance III)"] if double else [])
        up, factor = undeath or (0.0, 1.0)
        if temporary and row.get("minion") and up > 0 and factor > 1:
            mixed = int(cap * (1 - up) + cap * factor * up + 0.5)
            parts.append(f"Archon of Undeath's {factor:g}x up {up:.0%} of the fight: {mixed} over the fight")
            if row.get("name") in TEMPORARY_BY_RESEARCH:  # (SEARCHD10: the reading's own confidence, with its row)
                parts.append(TEMPORARY_BY_RESEARCH[row["name"]].format(cap=cap))
            cap = mixed
        return max(cap, 1), "its limit: " + ", ".join(parts)
    if row.get("minion"):
        return count, "a minion skill whose limit the game data doesn't give: kept (UNVERIFIED)"
    return 1, "no limit lets more than one be active: one instance"


def seed_task(engine: Any, report: Any, payload: dict) -> dict:
    """The skeleton of the request's PoB code, or why it can't be one."""
    ctx = context_for(payload)
    found, notes = code_skeletons(engine, ctx, codes.decode(ctx.request.seed_code),
                                  free_main=list(payload.get("screen_shortlist") or []),
                                  screened_required=list(payload.get("screen_required") or []))  # (MAINRULE5)
    return {"skeleton": found[0].as_dict() if found else None, "others": [s.as_dict() for s in found[1:]],
            "notes": notes}


def code_skeleton(engine: Any, ctx: Context, xml: str, central: str | None = None) -> tuple[Skeleton | None, list[str]]:
    """(SEARCH45: seed_task's import path, shared with gate4.fair_reference, SPEED8 / COV63) a build's PoB XML loaded on
    `engine`: its skeleton (seed_skeleton) with the passive points it spends beyond the standard budget granted
    (import_points, up to MAX_EXTRA_POINTS), and the notes; (None, why) when the request rules it out. The first of
    code_skeletons' seeded starts. (MAINRULE3) `central`: the skill to set the build up around (gate4's reference: its own
    main, which the retired request.main_skill carried before MAINRULE2), else the request's / the code's."""
    found, notes = code_skeletons(engine, ctx, xml, central=central) if central else code_skeletons(engine, ctx, xml)
    return (found[0] if found else None), notes


def code_skeletons(engine: Any, ctx: Context, xml: str, free_main: list | None = None,
                   central: str | None = None, screened_required: list | None = None) -> tuple[list[Skeleton], list[str]]:
    """code_skeleton's import path with every seeded start (SEARCHD4: seed_skeletons, the re-plan's other start after
    the first), each with the import_points; ([], why) when the request rules the build out. `free_main` (seed_task's:
    the screen shortlist) adds the free choice of main skill when the request names none (SEARCHD4; THE USER 28 Nov);
    None (gate4's reference path) leaves it out."""
    extra = ctx.request.extra_passive_points
    engine.call("setExtraPoints", points=extra, weaponSetPoints=weapon_set_points(ctx.request))  # (GGG5)
    engine.call("loadXml", xml=xml)
    pasted_items.correct_loaded(engine.call, ctx.unique_gaps)  # (SEEDFIX1: the code's items as setup_seed reads them)
    facts = engine.call("facts", fields=[])
    found, notes = seed_skeletons(ctx, facts, central) if central else seed_skeletons(ctx, facts)  # (SEARCHD4: the re-plan's other seeded start after the first)
    if found and free_main is not None and not ctx.request.main_skill and not ctx.request.focus             and not getattr(getattr(ctx.request, "origin", None), "central_skill", None):  # (MAINRULE2: Continue)  # (SEARCHD4: a free
        readings = paste_readings(engine, facts, found[0].main_skill)  # choice; never in a focus run)
        free, said = free_main_skills(ctx, facts, found[0], readings, free_main,
                                      screened_required=screened_required)  # (MAINRULE5: each required damage skill)
        found, notes = found + free, notes + said
        engine.call("loadXml", xml=xml)  # (the readings moved the main group)
        pasted_items.correct_loaded(engine.call, ctx.unique_gaps)  # (SEEDFIX1)
    if found:  # (the manager 23 Nov 20:12: trimming a real character's tree makes it another build)
        budget = engine.call("pointBudget")
        over = budget["used"] - budget["passives"]
        if over > 0 and extra + over <= MAX_EXTRA_POINTS:
            found = [replace(s, import_points=over) for s in found]
            notes.append(f"uses {extra + over} passive point(s) beyond the standard budget (the Martyr of the First "
                         "Edict / Olroth's Boon, if this character has them)")
    return found, notes


# (FINALIZE3; the slow screen cut, UIBREAK3 F39 / BUILDTEST7 F5) a screen chunk cut by the run's share lost the setup in
# flight: POE2T20718 (f39's first chunk through a real 1-worker pool): a cut at 20 s returned NOTHING, the first setup
# taking 41 s (setup, gear round, supports); POE2T20716's first 107 s screened 0 of 593 on a loaded server, so the run
# went on to an extension. A cut after the setup's own build is scored keeps that reading (the starting weapon, the
# gear and supports as far as they got: a low reading, never a high one), marked "partial"; the usage check still
# decides (a blocked skill keeps no reading). POE2_SEARCH_SCREEN_PARTIAL=0: the in-flight setup is dropped (before)
SCREEN_PARTIAL = os.environ.get("POE2_SEARCH_SCREEN_PARTIAL", "1") != "0"


def screen_partial_entry(search: "Search", skeleton: dict, started: float) -> dict | None:
    """(FINALIZE3) The in-flight setup's screen entry after a cut (SCREEN_PARTIAL), or None: its usage check fails, or
    reading it needs PoB to score again (the pool's report raises on every call after a cancel)."""
    try:
        main = search.skeleton.main_skill
        blocked = [] if main in named_of(search.ctx.request) else search.usage.blockers(main)
        if main in GLORY_SKILLS or main in GLORY_MAIN_ONLY:
            blocked = [b for b in blocked if "glory" not in b.lower()]
        if blocked:
            return None
        from builder.search import screen_rank

        build = search.build
        return {"skeleton": skeleton, "dps": main_dps(build.stats), "value": build.objective.value(build.stats),
                "rank": screen_rank.rank_value(build.objective, build.stats, getattr(search.assumptions, "mods", None)),
                "score": build.score, "work": clock.now() - started, "partial": True,
                "minion": per_second(build.stats, "Minion."), "player": per_second(build.stats)}
    except Exception:  # (Cancelled included: a reading that needs PoB again is not taken)
        return None


def warm_task(engine: Any, report: Any, payload: dict) -> float:
    """(FINALIZE3) A worker's first-task cost paid before the skill screen's share starts: the search modules' imports and
    the payload's Context (context_for, cached per worker). POE2T20718: a fresh worker's first screen task sent its first
    progress after 16.8 s (no cancel check in that stretch; x2-4 on a loaded PC); in-process, with those done, the same
    setup's first check came within 0.3 s (POE2T20717). The seconds it took."""
    started = clock.now()
    from builder.search.context import context_for

    context_for(payload)
    return clock.now() - started


def charge_blocked_only(blocked: list[str]) -> bool:
    """(GEMR24, FREE_MAIN_FEEDERS) Every usage blocker is a charge the skill consumes (usage.Requirement "charges":
    "<n> <kind> charges per use"), so a feeder could lift it; off with the switch."""
    return bool(FREE_MAIN_FEEDERS and STARVED_SOURCES and blocked) and all(
        str(b).rstrip().endswith("charges per use") for b in blocked)


# (SEARCHB49; POE2T37298 / 37375, THE USER's Ice Shot request) The feeder trial's 60 s went to 25 of 211 screened setups, which took nearly
# half of the screen's time (about 12 s a setup without it); in the real run two such setups took 199 of its 298 s, and 7 of 211 got a
# reading. Most were buffs with no damage of their own (Mana Remnants, Grim Feast ...), which rose by the feeder's own damage, or
# spells that read an Infusion as a bonus and dealt damage without one (Fireball, Arc, Comet ...). Those rank as they stand; the
# trial stays for a skill that may deal damage and reads 0, and for every other starved state. The search's own feeder steps are unchanged.
# POE2_SEARCH_SCREEN_FEED_NEEDED=0: every starved setup, as before
SCREEN_FEED_NEEDED = os.environ.get("POE2_SEARCH_SCREEN_FEED_NEEDED", "1") != "0"


def screen_feed_pays(search: "Search", states: Any) -> bool:
    """(SCREEN_FEED_NEEDED's note) Whether a screened setup starved of `states` gets the feeder trial."""
    from builder.search import required_use

    stats = getattr(search.build, "stats", None)
    if not SCREEN_FEED_NEEDED or stats is None:  # (a stand-in build: as before)
        return True
    if main_dps(stats) > 0:
        return bool(set(states) - {"Infusion"})
    gem = (getattr(search.ctx, "any_gems", None) or search.ctx.gems).get(search.skeleton.main_skill)
    return required_use.may_deal_damage(gem)


def screen_feeder(search: "Search", seconds: float = None) -> dict:
    """(GEMR24, FREE_MAIN_FEEDERS) A screened setup whose main reads a state nothing in it makes (starved_reads: the
    setup's own main when the request names none) tries its best feeder (starved_finish, kept only if the score rises,
    up to FREE_MAIN_FEEDER_SECONDS), so it ranks fed rather than at ~0. {"fed": {states, kept, before_dps, dps}} when
    it fired, {} otherwise."""
    if not FREE_MAIN_FEEDERS or not STARVED_SOURCES:
        return {}
    try:
        states = Search.starved_reads(search)
        if not states:
            return {}
        if not screen_feed_pays(search, states):
            return {"not_fed": sorted(states)}
        search.starved_finish(clock.now() + (FREE_MAIN_FEEDER_SECONDS + (STARVED_CHAIN_SECONDS if STARVED_CHAINS else 0.0)
                                             if seconds is None else seconds))
    except Exception as error:  # (Cancelled goes up: the screen keeps its partial reading)
        from builder.pob.pool import Cancelled

        if isinstance(error, Cancelled):
            raise
        return {"fed": {"error": str(error)[:200]}}
    row = getattr(search, "starved_row", None) or {}
    if not row:
        return {}
    kept = [*filter(None, [(row.get("persistent") or {}).get("kept")]),
            *(g["gems"][0]["name"] for g in search.build.groups()
              if g.get("label") in (COMPLEMENT_LABEL, CHAIN_LABEL) and g.get("gems"))] if row.get("kept") else []
    return {"fed": {"states": sorted(row.get("states") or {}), "kept": kept,
                    "chains": row.get("chains") or [], "chain_kept": row.get("chain_kept"),
                    "before_dps": row.get("before_dps"), "dps": row.get("dps"), "cut": row.get("cut"),
                    "tried": dict((row.get("persistent") or {}).get("tried") or {}),
                    "ranked": [{k: r.get(k) for k in ("name", "ranked_dps", "skipped")} for r in row.get("ranked") or []]}}


SCREEN_LIGHT = os.environ.get("POE2_SEARCH_SCREEN_LIGHT", "1") != "0"


def screen_task(engine: Any, report: Any, payload: dict, skeletons: list[dict], seconds_each: float = 3.0,
                keep_build: bool = False) -> list[dict]:
    """Main-skill DPS with a starting weapon and greedy supports, no tree: a cheap shortlist. `keep_build`: the best
    damaging setup's entry carries its build ("build", SEARCHB46: what the run delivers if nothing later finishes)."""
    use_cpu_clock(payload, engine)
    from builder.pob.pool import Cancelled
    from builder.search.partial_build import keep_best

    results = []
    for skeleton in skeletons:
        started = clock.now()  # (SEARCH59: each entry's own clock seconds, "work": run.screen_cut's in-order share)
        search = Search(engine, report, payload, skeleton, 0)
        ready = False  # (FINALIZE3: the setup's own build is scored, so a cut after it keeps a reading)
        try:
            main = search.skeleton.main_skill
            # (SEARCHD7, AUDIT49 A49-6) the usage check reads the skill's OWN build, once set up with its weapon: before,
            # it ran before setup, on whatever the engine still held (the chunk's previous setup, or nothing), so a Combo
            # skill passed or failed by its neighbour (POE2T6173 / 6175: Tempest Bell passed after a Spear Stab setup,
            # failed on a fresh engine, and passes on its own Quarterstaff, whose Strike builds it)
            search.setup(quests=False)
            ready = True
            setup_took = {"setup": round(clock.now() - started, 2)} if probe_drop.on() else {}  # (U330 E)
            # (SEARCHB47 row 3; POE2T37276) on the real clock the screen's one gear step reads its what-ifs only: the real
            # trials of the best few took 13 of a setup's ~50 s, whatever `seconds_each` said, and moved no reading
            # (four of four skills). The search's own gear rounds make them
            light, reassume = keep_build and SCREEN_LIGHT, getattr(search.build, "reassume", None)
            if light:
                search.build.reassume = None
            try:
                with stage_log.stage(search.build, "screen: gear"):  # (U330; OFF)
                    search.gear.gear_round(clock.now() + seconds_each)
            finally:
                if light:
                    search.build.reassume = reassume
            blocked = [] if main in named_of(search.ctx.request) else search.usage.blockers(main)
            if main in GLORY_SKILLS or main in GLORY_MAIN_ONLY:  # (its uses are rated from the build's Glory: Assumptions.glory_main)
                blocked = [b for b in blocked if "glory" not in b.lower()]
            fed, supported = {}, False
            if blocked and charge_blocked_only(blocked):
                # (GEMR24, FREE_MAIN_FEEDERS: POE2T31361, Eviscerate stopped here, "1 frenzy charges per use", before
                # any feeder was tried) a main barred only for want of a charge it consumes tries its best feeder
                # first, then the check runs again on the fed build
                with stage_log.stage(search.build, "screen: supports"):
                    search.gems.optimize_supports(clock.now() + seconds_each, rounds=4)
                supported = True
                fed = screen_feeder(search)
                if fed:
                    blocked = search.usage.blockers(main)
                    if main in GLORY_SKILLS or main in GLORY_MAIN_ONLY:
                        blocked = [b for b in blocked if "glory" not in b.lower()]
            if blocked:  # PoB would calculate it at will; only a request that names it gets it anyway
                results.append({"skeleton": skeleton, "dps": 0.0, "value": 0.0, "score": float("-inf"),
                                "error": "can't be used at will: " + "; ".join(blocked), "work": clock.now() - started,
                                **fed})
                continue
            if not supported:
                with stage_log.stage(search.build, "screen: supports"):
                    search.gems.optimize_supports(clock.now() + seconds_each, rounds=4)
                fed = screen_feeder(search)
            minion_counts.screened(search, main)  # (SEARCHB50 row 14: a minion skill at the number its Spirit holds)
            build = search.build
            # (SEARCHD12) "rank": what the shortlist ranks by: the value without the added sources that don't follow the
            # main skill (screen_rank.MAIN_FREE: Guiding Palm's shrines ...), so a weapon's fixed damage can't out-rank
            # the main skills themselves
            from builder.search import screen_rank

            results.append({"skeleton": skeleton, "dps": main_dps(build.stats), "value": build.objective.value(build.stats),
                            "rank": screen_rank.rank_value(build.objective, build.stats,
                                                           getattr(search.assumptions, "mods", None)),
                            "score": build.score, "work": clock.now() - started, **fed, **setup_took,
                            # (SEARCHD12: a minion-damage request ranks by the minions' share: screen_rank.minion_rank)
                            "minion": per_second(build.stats, "Minion."), "player": per_second(build.stats)})
            if keep_build:
                keep_best(search, results)
        except Cancelled:
            if ready and SCREEN_PARTIAL and (entry := screen_partial_entry(search, skeleton, started)) is not None:
                results.append(entry)
                if keep_build:
                    keep_best(search, results)
            break
        except Exception as error:  # a skill PoB can't set up is simply not shortlisted
            results.append({"skeleton": skeleton, "dps": 0.0, "value": 0.0, "score": float("-inf"), "error": str(error)[:300],
                            "work": clock.now() - started})
    return results


def main_cost_cut(search: Any, main: str | None) -> float | None:
    """(FINALIZE7; POE2T20736, the manager 12 Dec 02:01 (2)) The cost cap's cut on the main skill as PoB holds it: the
    MANA_CAP_TAG DPS MORE line in the assumptions' mods (Assumptions.mana_cap: its casts slowed to what its pools pay),
    1 + value / 100: x0 means its costs can't be paid at all. None with no such line (no cap, or no main).
    (TRAIN179, AUDIT86 A67-183) Read through model10's shared Assumptions.held_cost_cut, the one reading every cost-cut
    reader takes (build.main_cost_cut), so a totem main held at 0 totems up (its TOTEM_COUNT_TAG line, no cap line)
    reads 0 here too. A main-name mismatch (the cut published for another skill than the named main,
    build.main_cost_cut_of) is said loudly: search.main_cost_cut_mismatch and a printed line, and the cut PoB holds on
    the build's main is returned, so the check can't pass silently on a name it doesn't find."""
    from builder.search import models
    from builder.search.assumptions import MANA_CAP_TAG

    if not main:
        return None
    mods = getattr(getattr(search, "assumptions", None), "mods", None) or []
    mine = [m for m in mods if isinstance(m, dict) and m.get("skill") == main
            and m.get("tag") in (MANA_CAP_TAG, models.TOTEM_COUNT_TAG)]
    build = getattr(search, "build", None)
    of = (getattr(build, "main_cost_cut_of", None) or (None, None)) if build is not None else (None, None)
    held = getattr(build, "main_cost_cut", None) if build is not None else None
    if of[0] is not None and of[0] != main:
        msg = (f"main_cost_cut: the cost cut is published for {of[0]!r}, not the named main {main!r} "
               f"(held x{number(held) if held is not None else 1.0:.3f}); the check reads the build's main's cut")
        search.main_cost_cut_mismatch = msg
        print("WARNING " + msg, flush=True)
        if not mine:
            return None if held is None else max(0.0, number(held))
    if not mine:
        return None
    return Assumptions.held_cost_cut(mods, main)


def restore_drift(build: Build) -> dict:
    """Restores and how far their scores came back from their snapshots' (Build.restore): drifted counts those off by
    more than EPSILON, sum and worst in ln units."""
    drifts = build.drifts
    return {"restores": build.restores, "drifted": len(drifts), "sum": round(sum(drifts), 4),
            "worst": round(min(drifts, key=lambda d: (d > 0, -abs(d))), 4) if drifts else 0.0}


REAPPLY_ROUNDS = 2  # settles of the finished, reloaded build
REAPPLY_TOLERANCE = 0.01  # a DPS move above 1% from the same state applied again is flagged
# (SEARCHD14; the manager 5 Dec 20:22 approving SEARCH64's finding; TRAIN174's ask 10 Dec 02:25) FOR TESTS ONLY:
# POE2_SEARCH_TEST_SKIP_FRESH=1 skips reapply_drift's fresh rescore of the exported code (fresh_score: 599 of finalize's
# 2,075 s on the whole-run smoke's 2b75c, probe POE2T17181), so a whole-run wiring test is shorter; the re-settles still
# run. Read when finalize runs (each worker reads its own env). Never set in a real run or a gate.
TEST_SKIP_FRESH_SWITCH = "POE2_SEARCH_TEST_SKIP_FRESH"  # (renamed from POE2_SEARCH_REAPPLY_FRESH: SEARCH65 owns that name)


# (SEARCH41; COV59's find via the manager 25 Nov 21:30, an OVERCOUNT in the gate reference) Flask recovery and flask /
# charm effects reach the score only through Gear.sync_flasks, which reads the search's own item record (build.equipped)
# that only setup_seed and the gear rounds fill. A build loaded from a code and scored straight away (gate4's
# fair_reference and refloor, fresh_score) had an empty record: its flasks and charms counted as PoB loaded them, on
# even where the flask model gives them no charges in the fight (COV59's calibration: b4 7.42M -> 7.23M once its 0-charge
# flasks and charms were off). adopt_code_items fills the record from the code's own items, as setup_seed's item loop
# does but without its bans, prices or budget (the build is scored as it stands), and syncs the flasks.
# POE2_FAIR_FLASKS=0: the old path (no record, no sync), for an A/B reading.
def adopt_code_items(search: "Search") -> list[str]:
    """Fill search.build.equipped from the loaded code's items and sync the flasks (see above). The slots adopted."""
    if os.environ.get("POE2_FAIR_FLASKS", "1") == "0":
        return []
    build, ctx = search.build, search.ctx
    fold_granted_twins(build)  # (GEM59, A51-20: an item-granted skill a code holds twice is one skill)
    raws = build.call("equipped")["slots"]
    kept: dict[str, ItemOption] = {}
    for item in build.call("facts", fields=[])["items"]:
        raw = raws.get(item["slot"])
        if raw is None:
            continue
        base = ctx.bases_by_name.get(item["base"]) or {}
        kept[item["slot"]] = ItemOption(item["name"], item["base"], item["type"], base.get("subType"), raw,
                                        item["rarity"] in ("UNIQUE", "RELIC"), 0.0, "yours (from the code)",
                                        (base.get("req") or {}).get("level") or 0, rare=item["rarity"] in ("RARE", "MAGIC"))
    build.equipped = kept
    search.gear.sync_flasks()
    return sorted(kept)


def replaced_cost_warnings(facts: dict, replaced: dict | None) -> dict:
    """(SEARCH49; b15's POE2T0574: delivered at 49,008,569 but infeasible on PoB's own "You do not have enough Mana to
    use: The Stars Answer, Comet, ..." with Pyromantic Pact) PoB's cost warning for a pool the build doesn't pay Skill
    costs from (MECHC51's build.cost_pools_replaced, as Objective._deficits skips it: objective.COST_REPLACED) is not a
    game limit: it moves from facts' warnings to `replaced_warnings`, with why. Other warnings stay."""
    if not replaced:
        return facts
    kept, moved = [], []
    for warning in facts.get("warnings") or []:
        pool = next((p for p in replaced if str(warning).startswith(f"You do not have enough {p} to use")), None)
        (moved if pool else kept).append(f"{warning} ({replaced[pool]})" if pool else warning)
    return {**facts, "warnings": kept, "replaced_warnings": moved} if moved else facts


def _virtual_state(build: Any) -> dict:
    """(R10 NEWS3, the manager 10 Dec 13:09 grant) master_at_arms.virtual_state: the 1.0 virtual class / ascendancy /
    nodes a loadXml clears (PoB's XML holds only the host class)."""
    from builder.preview import master_at_arms

    return master_at_arms.virtual_state(build)


def _put_virtual_state(build: Any, saved: dict | None) -> None:
    """(R10 NEWS3) master_at_arms.put_virtual_state, after a loadXml of the same build."""
    if saved:
        from builder.preview import master_at_arms

        master_at_arms.put_virtual_state(build, saved)


# (FINALIZE9; BUILDTEST9's bt44 F22 via the manager 12 Dec 11:06) the reload check compared every stat with EXACT
# equality, so a met build (bt44, Lich, 10,330: its code re-scored from scratch gave exactly the delivered 10,329.5) was
# INFEASIBLE on "FullDPS, Minion.CombinedDPS" alone, and the result kept neither value. Now a number counts as the same
# within SETTLE_NOTE_SHARE (0.5%, the re-settle note's tolerance, as the manager asked) of the larger of the two, and the
# result keeps both values of every field that differs at all (verify_values). Anything not a number stays exact.
# POE2_SEARCH_RELOAD_TOLERANCE=0: exact equality (before).
RELOAD_TOLERANCE = os.environ.get("POE2_SEARCH_RELOAD_TOLERANCE", "1") != "0"


def reload_same(a: Any, b: Any) -> bool:
    """(FINALIZE9) The reload check's comparison of one stat: equal, or two numbers within SETTLE_NOTE_SHARE of the
    larger (RELOAD_TOLERANCE on)."""
    if a == b:
        return True
    if not RELOAD_TOLERANCE or isinstance(a, bool) or isinstance(b, bool):
        return False
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return False
    return abs(a - b) <= SETTLE_NOTE_SHARE * max(abs(a), abs(b))


def reload_values(facts: dict, reloaded: dict) -> dict:
    """(FINALIZE9) Every RESULT_FIELDS stat whose delivered and reloaded values differ at all: [delivered, reloaded]."""
    return {k: [facts["stats"].get(k), reloaded["stats"].get(k)] for k in RESULT_FIELDS
            if facts["stats"].get(k) != reloaded["stats"].get(k)}


# (FINALIZE12; FINALIZE11's open item, the manager 15 Dec 21:40 (a)) the reload check compared the reloaded stats BEFORE
# restore_config put back the config inputs the reload dropped (PoB writes an input at its own default as a Placeholder,
# which loads as unset: SEARCH33), so a model reading such an input (the boss distance, a curse's range) read its
# fallback and the check flagged a difference the delivered build doesn't have: POE2T28104's FullDPS 175,952 delivered
# vs 152,966 reloaded (x0.87) while the same reloaded build, config restored and settled again, read 138,359 vs 138,409
# (reapply_drift, 0.04%). Now the inputs come back first (`config_before`), the reloaded stats are read on them, and the
# stats read before the restore stay in the result as "verify_before_restore" (with the inputs restored) when they
# differ. POE2_SEARCH_RELOAD_RESTORE_FIRST=0: compared before the restore (before)
RELOAD_RESTORE_FIRST = os.environ.get("POE2_SEARCH_RELOAD_RESTORE_FIRST", "1") != "0"


REQ_NOTES_FACT = "reqOverrideNotes"  # (ITEMS29; constraints' "Attribute requirements" check reads the same key)


def req_override_notes(build) -> list[str]:
    """(ITEMS29; ITEMS28's open (a)) Why the build's attribute requirement reads lower than PoB's: each requirement the
    search lowered (Build.req_overrides: Treefingers / melee / "no Attribute Requirements" / Way of the Stonefist's
    Gloves lines PoB doesn't read, Jarngreipr's Dexterity) as "<Attr> PoB's -> ours", then the readers' own notes
    (Assumptions.dex_req_overrides). [] when nothing is lowered."""
    overrides = getattr(build, "req_overrides", None) or {}
    if not overrides:
        return []
    lowered = ", ".join(f"{key[3:]} {float(at):g} -> {float(low):g}" for key, (at, low) in sorted(overrides.items()))
    return [f"requirement lowered by lines PoB doesn't read: {lowered}"] + list(getattr(build, "req_override_notes", None) or [])


def with_req_override_facts(facts: dict, build) -> dict:
    """(ITEMS29) The finished facts with the build's lowered attribute requirements (objective.with_req_overrides: only
    while PoB's number is the one they were computed from) and their notes (REQ_NOTES_FACT). Before, the result's
    "Attribute requirements" check read PoB's own ReqStr / ReqDex / ReqInt (bridge facts), so a build the search had
    accepted on a lowered need (Treefingers' main hand Strength: POE2T33056's 489 -> 157) was shown "short" there. Applied
    after the reload check (whose compared fields are PoB's both sides)."""
    from builder.search.objective import REQ_OVERRIDES_FIELD, with_req_overrides

    overrides = getattr(build, "req_overrides", None) or {}
    stats = dict(facts.get("stats") or {})
    if overrides:
        stats = with_req_overrides({**stats, REQ_OVERRIDES_FIELD: overrides})
        stats.pop(REQ_OVERRIDES_FIELD, None)
    return {**facts, "stats": stats, REQ_NOTES_FACT: req_override_notes(build)}


def req_override_rows(build) -> list[dict]:
    """(ITEMS29) One result row when the build's attribute requirement was lowered (req_override_notes)."""
    notes = req_override_notes(build)
    if not notes:
        return []
    return [{"label": "Attribute requirements lowered", "value": notes[0].split(": ", 1)[1],
             "confidence": "MEDIUM", "basis": "; ".join(notes[1:]) or notes[0]}]


def anoint_skip_rows(search) -> list[dict]:
    """(ITEMS29) One result row when the gear round's anoint screen left a notable out (gear.anoint_node_deltas: PoB's
    loaded tree has no such node), so the result says which anoints weren't tried."""
    skipped = list(dict.fromkeys(getattr(getattr(search, "gear", None), "anoint_skipped", None) or []))
    if not skipped:
        return []
    return [{"label": "Anoints not tried", "value": f"{len(skipped)} notable(s)", "confidence": "HIGH",
             "basis": "; ".join(skipped)}]


def coin_rows(build) -> list[dict]:
    """(ITEMS24) One row per Prospero's Coin worn (builder/search/coins.py guide_rows)."""
    from builder.search import coins

    return coins.guide_rows(build)


def squire_gear_rows(build) -> list[dict]:
    """(ITEMS22) One row per item bought for the Squire (Build.squire_gear): give it to your Squire in its Skills Panel.
    PoB's code doesn't hold it (the search adds its lines to the Squire's skills: bridge.setSquireGear)."""
    rows = []
    for slot, option in sorted((getattr(build, "squire_gear", None) or {}).items()):
        price = "SSF" if option.price is None else f"{option.price:g} div"
        yours = option.confidence == "owned"
        rows.append({"label": f"Squire's {slot}*", "value": f"{option.name if option.unique else option.base} "
                     f"({'yours' if yours else price})", "confidence": "MEDIUM-LOW",
                     "basis": ("the item you say your Squire wears" if yours else "bought for your Squire")
                     + ", set in its Skills Panel (its own gear slot; PoB's code doesn't hold it)"
                     + (": " + "; ".join(option.affixes) if option.affixes else "") + ". Its lines work on him: damage, "
                     "speed, Attributes and Life; the item's own Armour, Evasion and Energy Shield don't (the low side)"})
    return rows


def lost_inputs(before: dict, now: dict, defaults: dict) -> list[str]:
    """The Config inputs an exported code really lost: `before` (the search's), `now` (after the code was loaded), `defaults`
    (PoB's placeholders). Not lost: one the code left out because it stands at PoB's default. (SEARCHB50, FRESH1's D60) That is
    also an input at 0, "" or off with no placeholder: PoB saves an input only where it differs from its default, and that
    default is 0 / "" / off (ConfigTab.lua GetDefaultState, Save), so a missing one says the same. Rage at 0 made a build "not
    met"; an input whose placeholder isn't 0 (an enemy's resistance) is saved at 0, and counts when it is gone."""
    def same(key: str, value: Any) -> bool:
        got = now.get(key)
        if got is None:
            return defaults[key] == value if key in defaults else not value
        return got == value
    return sorted(k for k, v in before.items() if not same(k, v))


def reload_code(search: "Search", code: str, facts: dict,
                config_before: dict | None = None) -> tuple[dict, dict, list[str]]:
    """(finalize_task's reload check) The exported code loaded again in this engine, the search's assumptions put back,
    and every RESULT_FIELDS stat compared. What PoB itself warns about in the code, without the search's assumptions (a
    skill on weapon set 2 can be flagged only on a fresh load), joins the live build's warnings for the checks, and the
    joined list goes through replaced_cost_warnings again (SEARCH52; the manager 30 Nov 21:32: b15 stayed infeasible on
    PoB's "not enough Mana" under Pyromantic Pact, because the reloaded code's warnings brought the line back after
    1f2485f4's filter). Returns (facts with the joined warnings, the reloaded facts, the fields that differ)."""
    build = search.build
    virtual = _virtual_state(build)  # (R10 NEWS3: the exported code holds only the host class)
    build.call("loadXml", xml=codes.decode(code))
    _put_virtual_state(build, virtual)
    plain = build.call("facts", fields=[])["warnings"]
    search.assumptions.reinstall()
    reloaded = build.call("facts", fields=RESULT_FIELDS)
    lost_real: list[str] = []
    if RELOAD_RESTORE_FIRST and config_before is not None:  # (FINALIZE12: the dropped inputs back before comparing)
        unrestored = reloaded
        # (AUDIT96's NIT A67-314) only an input the code carried as a PoB Placeholder (at PoB's own default) is the
        # reload's artifact; any other input the code lost is a real difference: named in `mismatched` as "config X"
        try:  # (PoB's placeholder values: its defaults; POE2T28107: a name alone is in the list whatever was carried)
            defaults = build.call("configPlaceholders").get("values") or {}
        except Exception:  # (an older bridge without the call: every lost input named, the cautious reading)
            defaults = {}
        now = build.call("getConfig")["input"]
        lost_real = lost_inputs(config_before, now, defaults)
        restored = restore_config(build, config_before)
        if restored:
            reloaded = build.call("facts", fields=RESULT_FIELDS)
            before = reload_values(facts, unrestored)
            reloaded["restored_config"] = restored
            if before:
                reloaded["before_restore"] = before
    mismatched = [k for k in RESULT_FIELDS if not reload_same(facts["stats"].get(k), reloaded["stats"].get(k))]
    mismatched += [f"config input {k} (the exported code doesn't carry it)" for k in lost_real]  # (A67-314: an input the exported code doesn't carry)
    joined = {**facts, "warnings": list(dict.fromkeys([*facts["warnings"], *reloaded["warnings"], *plain]))}
    joined.pop("replaced_warnings", None)
    joined = replaced_cost_warnings(joined, getattr(build, "cost_pools_replaced", None))
    moved = list(dict.fromkeys([*(facts.get("replaced_warnings") or []), *(joined.get("replaced_warnings") or [])]))
    if moved:
        joined["replaced_warnings"] = moved
    return joined, reloaded, mismatched


def heartbeat(report: Any, build: "Build") -> Callable[[Any], None] | None:
    """(SEARCH51) A task's `report` for a side Search (fresh_score) run inside it: each progress the side Search's build
    would send goes out as the task's own build's progress (`build.progress()`, so the run's live view keeps showing the
    finished build), at the same once-a-second pace. Without it the side Search sent nothing, and the pool replaces a
    worker silent for TASK_SILENCE_LIMIT (180 s): f37472ec's settles to rest made fresh_score long enough on
    test_searchd1_engine's seed (2b75c) for the seed's finalize to be lost (POE2T0118 / 0119 / 0121). A cancel the
    parent sends meanwhile is left for the task's own next progress, as before: the side Search runs to its end."""
    if report is None:
        return None
    from builder.pob.pool import Cancelled

    def send(payload: Any) -> None:
        try:
            report(None if payload is None else build.progress())
        except Cancelled:
            pass  # (the pool's report raises on every later call: the task's own build stops at its next progress)
    return send


# (FINALIZE5; MODEL15 section 13 option (b), the manager 11 Dec 23:25 (3); BUILDTEST9's bt32, POE2T21256) the delivered
# press split is a PLAY the search chose (the objective's PRESS_CHOICES: each side skill's chosen uses per second, and the
# time share they leave the main), but the exported code doesn't hold it: fresh_score re-ran press_round from the default
# share and landed on another split (bt32: delivered 420 with Plague Bearer 0.0% / Poisonburst Arrow x1.000; fresh 149.6
# with 71.3% / x0.287), so the reapply check read a different play, not a different model. Now the result carries the
# delivered choices (result["press_choices"]) and fresh_score, given them, applies them after its own press round (each
# one whose skill the fresh build has a press row for; the rest named in fresh.press_dropped) and settles the build on
# them, so a re-score of the delivered build reproduces the delivered play. The play guide already reads the delivered
# search's own choices (it never re-runs press_round). POE2_SEARCH_FRESH_PRESS=0: fresh_score chooses its own (before)
FRESH_PRESS = os.environ.get("POE2_SEARCH_FRESH_PRESS", "1") != "0"
# (SEARCHB45) a snapshot carries the play and the conditions' record (Search.PLAY_FIELDS, CONDITION_FIELDS). 0: as before
CARRY_PLAY = os.environ.get("POE2_SEARCH_CARRY_PLAY", "1") != "0"
ARM_SETTLES = max(1, int(os.environ.get("POE2_SEARCH_ARM_SETTLES", "2")))  # (SEARCHB45: Search.settle_arm; 1: as before mid-search)


# (31 Dec 2026; the manager: "before a result is shown, the delivered code is read afresh once, always") The fresh score below
# makes every choice of the play again, 26 to 181 s, so past the run's time limit it was left out and the number shown stood
# unchecked (31 of 37 saved searches of SEEDS1). One of them showed 249,245 where its code reads 0. Now the time limit takes the
# choices alone: the code is loaded, the delivered play put on, the build settled and its flasks' charges read (fresh_score's
# `short`), at most FRESH_SHORT_SECONDS. What each part-time effect is worth comes from the finish's own weighing
# (weighed_readings), how long it is up is read afresh; a reading more than REAPPLY_TOLERANCE off is weighed for itself. It counts
# like the long one: the lowest reading is the one shown (run.unsettled_headline) and the one finished builds are compared by
# (run.shown_dps), so a build that doesn't hold gives way to one that does. POE2_SEARCH_FRESH_SHORT=0: left out (as before)
FRESH_SHORT = os.environ.get("POE2_SEARCH_FRESH_SHORT", "1") != "0"
FRESH_SHORT_SECONDS = 90.0  # (a time budget, not a game number: a code that takes longer stays unchecked, and the result says so)
WEIGHED_FIELDS = ("uptime_cache", "uptime_floor", "uptime_groups")


def weighed_readings(search: "Search") -> dict:
    """(FRESH_SHORT) The DPS and what the last weighing read of each part-time effect (Search.weigh_uptimes, weigh_life)."""
    objective = search.build.objective
    return {"dps": objective.dps(search.build.stats), "life_factor": getattr(objective, "life_factor", 1.0),
            **{k: copy.deepcopy(getattr(search, k, None) or {}) for k in WEIGHED_FIELDS}}


def read_afresh(search: "Search", score: Callable[[dict | None], float] | None, late: bool,
                out: dict | None = None) -> tuple[dict, bool]:
    """(FRESH_SHORT) reapply_drift with the code's fresh score: `score(None)` the long one, `score(weighed_readings)` the short
    one when it is `late` (past the run's time limit); None: no fresh score. Returns (the drift, True where the time limit left
    the number unchecked against its code)."""
    readings = weighed_readings(search) if score is not None and late and FRESH_SHORT else None  # (before the check moves the build)
    fresh = None if score is None or (late and readings is None) else (lambda: score(readings))
    drift = reapply_drift(search, fresh, out)
    return drift, score is not None and late and drift.get("fresh") is None


def apply_press_choices(search: "Search", press: dict, play: dict | None = None, weigh: bool = True) -> list[str]:
    """(FINALIZE5) Put the delivered press choices `press` on `search`'s objective (Search.press_sync keeps those whose
    skill has a press row here) and settle the build on them (to rest, DISTANCE_SETTLES at most), then the Life and
    uptime weighting, as finalize's last steps run. Returns the names it couldn't keep (no press row in this build).
    (SEARCHB44) `play`: the rest of the delivered play (play_state.of_xml), the boss distance first, put on with them.
    `weigh` False: settled alone."""
    build = search.build
    if play:
        play_state.put(search, {**play, "press": dict(press)})
    setattr(build.objective, PRESS_CHOICES, dict(press))
    search.press_sync()
    kept = press_choices(build)
    dropped = sorted(name for name in press if name not in kept)
    for _ in range(DISTANCE_SETTLES):
        if not search.settle():
            break
    if weigh:
        search.weigh_life()
        search.weigh_uptimes()
        if search.gems.refresh_infused():
            search.weigh_uptimes()
    return dropped


# (FINALIZE11; the manager 13 Dec 14:56 (1): BUILDTEST6's bt21, delivered 182,309 against its own code scored fresh
# 101,444, the same clear score both ways) every flask's and charm's uptime comes from the charge state Gear.charges, read
# by Gear.sync_flasks: in the gear round, and at a code's load (adopt_code_items). Its fight length (flasks.fight_length:
# the boss's pool / the build's DPS) is the DPS of THAT moment; the re-read at every weigh (CHARGE_SYNC) is off by default
# (SEARCH56: it moved builds, "to be explained"). So the fresh score kept the charges read at load, before its first
# settle (37,986 DPS: a 382 s fight, Melting Maelstrom's 69 s of effect 18% of it, x0.598), and the delivered build kept its
# last gear round's (82%): neither was read on the finished build (probes POE2T24180-24183, scratch/finalize11). Now the
# finished build's charges are read again once it has settled, and it settles again while that moves its flask uptimes
# (FINAL_CHARGE_ROUNDS at most), in finalize before its last weighing and in the fresh score at the same point, so both
# read the build as delivered. POE2_SEARCH_FINAL_CHARGES=0: as before.
FINAL_CHARGES = os.environ.get("POE2_SEARCH_FINAL_CHARGES", "1") != "0"
FINAL_CHARGE_ROUNDS = 3  # (LOW: a bound on PoB work, not a game number; each round one charge read + up to 4 settles)


def final_charges(search: Any) -> int:
    """(FINALIZE11: FINAL_CHARGES' note) Read the settled build's flask and charm charges again (Gear.sync_flasks) and
    settle while that moves a slot's uptime: the rounds that moved it (0: none, or the switch off / no gear)."""
    gear = getattr(search, "gear", None)
    if not FINAL_CHARGES or gear is None:
        return 0

    def shares() -> list:  # (each slot's uptime and recovery: bt16's Mana flask moved its recovery, 1.4 -> 20.7 a second)
        return [(r["slot"], round(float(r["uptime"]), 4), round(float(r.get("recovery") or 0.0), 2))
                for r in gear.flask_report()]

    moved = 0
    for _ in range(FINAL_CHARGE_ROUNDS):
        before = shares()
        gear.sync_flasks()
        if shares() == before:
            break
        moved += 1
        for _ in range(4):
            if not search.settle():
                break
    return moved


def short_score(fresh: "Search", short: dict, xml: str, press: dict | None, out: dict | None = None) -> float:
    """(FRESH_SHORT) fresh_score's end on the code `xml` just loaded: the delivered play put on and settled, the flasks' charges read; what
    each part-time effect is worth from `short` (weighed_readings of the finished build), or weighed here where the build moved."""
    build, play = fresh.build, play_state.of_xml(xml)
    build.stop_at = clock.now() + FRESH_SHORT_SECONDS
    for k in WEIGHED_FIELDS:
        setattr(fresh, k, copy.deepcopy(short[k]))
    build.objective.life_factor = short["life_factor"]
    fresh.press_dropped = apply_press_choices(fresh, press if press is not None else (play or {}).get("press") or {}, play or None,
                                              weigh=False)
    if out is not None:
        out["press_dropped"] = list(fresh.press_dropped)
    final_charges(fresh)
    if abs(build.objective.dps(build.stats) - short["dps"]) > REAPPLY_TOLERANCE * short["dps"]:
        fresh.weigh_life()
        fresh.weigh_uptimes()
        if fresh.gems.refresh_infused():
            fresh.weigh_uptimes()
    return build.objective.dps(build.stats)


def fresh_score(engine: Any, payload: dict, skeleton: dict, xml: str, report: Any = None,
                virtual: dict | None = None, press: dict | None = None, out: dict | None = None,
                keep: dict | None = None, short: dict | None = None) -> float:
    """The exported build scored from scratch the search's way, in a new Search on this engine: its code loaded, the boss
    preset's config, then the steps finalize_task runs on a finished build (gate4.fair_reference's, which scores the
    references the same way). Nothing of the finished search's state (its assumption mods, conditions, rates) is kept.
    `report`: where its progress goes (inside a pool task, heartbeat(...): the pool's silence limit). (FINALIZE8; AUDIT86
    pass 382's NIT) `out`: given, its "press_dropped" gets the delivered press choices the fresh build couldn't keep.
    `keep`: a dict given the side Search as keep["search"] (SEARCHB32's rescore_task reads its press_dropped).
    `short` (FRESH_SHORT; weighed_readings of the finished build): the delivered play put on straight away, nothing chosen again;
    OutOfTime past FRESH_SHORT_SECONDS."""
    fresh = Search(engine, report, payload, skeleton, 0, full=True)
    if keep is not None:
        keep["search"] = fresh
    fresh.distance_settles = DISTANCE_SETTLES
    fresh.gems.choice_settles = DISTANCE_SETTLES  # (SEARCH49: each stat-set option settled to rest too)
    build = fresh.build
    build.call("loadXml", xml=xml)
    _put_virtual_state(build, virtual)  # (R10 NEWS3: the code's virtual ascendancy, which the XML can't hold)
    # (SEARCH63; MECHB106's find via the manager 5 Dec 12:24) the ledger's passive corrections, as setup / setup_seed /
    # load give every searched build: without them a reference read none of the corrected tree lines the models count
    fresh.correct_passives()
    build.call("resetConfig", **boss_config(fresh.ctx.request))
    build.boss_stats = boss_stats(fresh.ctx.request)
    build.refresh()
    adopt_code_items(fresh)  # (SEARCH41: the flasks as the search scores them)
    if short is not None:
        return short_score(fresh, short, xml, press, out)
    for _ in range(4):
        if not fresh.settle():
            break
    fresh.conditions_round()
    fresh.choose_play()
    fresh.resolve()
    fresh.press_round(float("inf"))
    final_charges(fresh)  # (FINALIZE11: the finished build's charges, as finalize reads them)
    fresh.weigh_life()  # (SEARCH41: LIFE_AFTER_PRESS)
    fresh.weigh_uptimes()
    if fresh.gems.refresh_infused():
        fresh.weigh_uptimes()
    play = play_state.of_xml(xml) if FRESH_PRESS else None  # (SEARCHB44: the whole delivered play, from the code itself)
    if press is None and play:
        press = play.get("press") or {}
    if press is not None and FRESH_PRESS and (press != press_choices(build)  # (FINALIZE5: the delivered play)
                                              or (play and {**play, "press": press} != {"press": {}, **play_state.read(fresh)})):
        fresh.press_dropped = apply_press_choices(fresh, press, play) if play else apply_press_choices(fresh, press)
        if out is not None:
            out["press_dropped"] = list(fresh.press_dropped)
    return build.objective.dps(build.stats)


def rescore_task(engine: Any, report: Any, payload: dict, skeleton: dict, code: str, press: dict | None = None,
                 virtual: dict | None = None) -> dict:
    """(SEARCHB32, for UI13; the manager 12 Dec 12:24) A pool task: a SAVED result's code scored with today's search,
    as finalize's reload check scores a delivered build (fresh_score: the ledger's passive corrections on, SEARCH63; the
    boss config; finalize's steps on a finished build; then the delivered press choices, FINALIZE5). `virtual`: the
    result's 1.0 virtual ascendancy (result["virtual"], saved since this change; an older result's code scores on its
    host class alone: rescore_saved says so). Returns {dps, press_dropped, made_with}. Wrapper:
    builder.search.rescore.rescore_saved."""
    keep: dict = {}
    dps = fresh_score(engine, payload, skeleton, codes.decode(code), report, virtual=virtual, press=press, keep=keep)
    fresh = keep.get("search")
    return {"dps": float(dps or 0.0), "press_dropped": list(getattr(fresh, "press_dropped", None) or []),
            "made_with": made_with()}


def restore_config(build: Any, before: dict) -> list[str]:
    """(SEARCH33) Put back the config inputs a code reload dropped or changed (PoB exports an input at its own default as
    a Placeholder, which loads as unset): the names restored."""
    now = build.call("getConfig")["input"]
    lost = {k: v for k, v in before.items() if now.get(k) != v}
    if lost:
        build.set_config(lost)
    return sorted(lost)


def reapply_drift(search: Any, fresh: Callable[[], float] | None = None, fresh_out: dict | None = None) -> dict:
    """(SEARCH32; the manager's 09:35 ruling, 20 Nov) Does the delivered number hold when the same build is applied again?
    (1) the finished, reloaded build settled REAPPLY_ROUNDS more times (Search.settle) with nothing changed; (2) `fresh`:
    its exported code scored from scratch (fresh_score). Either moving more than REAPPLY_TOLERANCE off the delivered DPS is
    flagged: a model fed on its own last output or on state the search carried. 2b75b, Explosive Transmutation with The
    Covenant's Life Remnants as its only Remnant source (its rate read from the explosion's own last rate, 1 / (3 + 1 / r)
    per apply): searched 12,219, delivered 207, the same code scored fresh 28,581 (gates POE2T5406 / 5408, probes
    POE2T5412-5413, 5421). The delivered numbers are left as they are (this runs last). (FINALIZE8; AUDIT86 pass 382's
    NIT: fresh.press_dropped was never read) `fresh_out`: the dict `fresh` fills (fresh_score's `out`); when the fresh
    score ran, its "press_dropped" (the delivered press choices the fresh build couldn't keep) is returned as such."""
    build = search.build
    delivered = build.objective.dps(build.stats)
    after, again = [], None
    settle_started = clock.now()  # (FINALIZE7: the plain re-settles' cost, a required step's reading, "re-settle")
    try:
        for _ in range(REAPPLY_ROUNDS):
            search.settle()
            after.append(build.objective.dps(build.stats))
        settle_seconds = round(clock.now() - settle_started, 2)
        if fresh is not None:
            again = fresh()
    except Exception as error:  # (a check, never a reason to lose the finished build)
        return {"delivered": delivered, "after": after, "fresh": again, "flagged": False, "error": str(error)[:200]}
    seen = after + ([again] if again is not None else [])
    worst = max((abs(d / delivered - 1) if delivered > 0 else (1.0 if d > 0 else 0.0) for d in seen), default=0.0)
    out = {"delivered": delivered, "after": after, "fresh": again, "worst": worst, "flagged": worst > REAPPLY_TOLERANCE,
           "settle_seconds": settle_seconds}
    if again is not None and fresh_out is not None:
        out["press_dropped"] = list(fresh_out.get("press_dropped") or ())
    return out


def press_dropped_note(build: Any, drift: dict) -> bool:
    """(FINALIZE8; AUDIT86 pass 382's NIT) A "Not finished" row on `build` when the fresh re-score couldn't keep some of
    the delivered press choices (reapply_drift's "press_dropped"): its reading then plays those buttons its own way, so a
    gap between it and the delivered number may be the play, not a model. True if one was written."""
    names = (drift or {}).get("press_dropped") if isinstance(drift, dict) else None
    if not names:
        return False
    unfinished.note(build, "finalize", "reapply press choices", detail=(
        "the fresh re-score of the exported code had no press row for " + ", ".join(names) + ", so it could not keep "
        "the delivered press choice there and chose its own; the fresh reading plays those buttons differently"))
    return True


# (FINALIZE4; the manager's ruling 11 Dec 23:12: no guard that hides it, a VISIBLE note) POE2T20724 / 20726: the delivered
# Spark build read 65.68, then 218.45 and 63.93 on two plain re-settles (the Mana sustain row flipping x0 <-> x1, MODEL16's
# to fix at the root): the finish passes saw the same state each pass and called it at rest. When the reapply check's
# FIRST plain re-settle moves the delivered DPS by more than SETTLE_NOTE_SHARE, "Not finished" says so with both numbers.
# POE2_SEARCH_SETTLE_NOTE=0: no row (as before). 0.5%: the manager's.
SETTLE_NOTE = os.environ.get("POE2_SEARCH_SETTLE_NOTE", "1") != "0"
SETTLE_NOTE_SHARE = 0.005


def settle_note(build: Any, drift: dict) -> bool:
    """(FINALIZE4) A "Not finished" row on `build` when reapply_drift's first plain re-settle (drift["after"][0]) moved
    the delivered DPS by more than SETTLE_NOTE_SHARE; True if one was written. The delivered numbers are left as they
    are."""
    if not SETTLE_NOTE or not isinstance(drift, dict):
        return False
    delivered, after = number(drift.get("delivered")), drift.get("after") or []
    if delivered <= 0 or not after:
        return False
    first = number(after[0])
    if abs(first / delivered - 1.0) <= SETTLE_NOTE_SHARE:
        return False
    unfinished.note(build, "finalize", "settled reading", detail=(
        f"the delivered build is not at rest: its DPS reads {delivered:,.1f} as delivered and {first:,.1f} after one "
        f"more plain settle ({first / delivered - 1.0:+.1%}) with nothing changed, so a model alternates between two "
        "readings; which is right is UNVERIFIED (the delivered one is shown)"))
    return True


def uptime_drift(search: Any) -> dict:
    """(SEARCH55; the manager 1 Dec 22:01: "a reference can't end on an unsettled factor") The finished build's part-time
    uptime factor checked as reapply_drift checks a searched build: the build settled to rest (Search.settle, at most
    FINISH_PASSES x DISTANCE_SETTLES rounds) and its part-time effects weighed again from there (weigh_uptimes, models at
    rest), the DPS then against the delivered one; a move above REAPPLY_TOLERANCE is flagged. A searched build gets this
    from reapply_drift's fresh score; a reference (gate4.fair_reference) had no such check, and SEARCH54's POE2T0028 read
    7609003c5b's finished reference x1.085 HIGH on a stale factor (cached 0.9015, at rest 0.8338). The build is restored
    afterwards (Build.snapshot / restore), so the delivered reading and what follows it are unchanged."""
    build = search.build
    objective = build.objective
    delivered = objective.dps(build.stats)
    out = {"delivered": delivered, "factor": getattr(objective, "uptime_factor", 1.0), "settles": 0}
    snap = None
    try:
        snap = build.snapshot()
        for _ in range(FINISH_PASSES * DISTANCE_SETTLES):
            if not search.settle():
                break
            out["settles"] += 1
        search.weigh_uptimes()
        out["rest"], out["rest_factor"] = objective.dps(build.stats), objective.uptime_factor
    except Exception as error:  # (a check, never a reason to lose the reference's reading)
        out.update({"flagged": False, "error": f"{type(error).__name__}: {error}"[:200]})
    finally:
        if snap is not None:
            build.restore(snap)
    if "rest" in out:
        rest = out["rest"]
        out["worst"] = abs(rest / delivered - 1) if delivered > 0 else (1.0 if rest > 0 else 0.0)
        out["flagged"] = out["worst"] > REAPPLY_TOLERANCE
    return out


LINE_WORTH_SECONDS = 2.0  # (WIN1) the most the lines' worth may take, and what must be left before the hard end


def why_items_safe(gear: Any) -> tuple[dict, str | None]:
    """(hotfix 23 Nov) The per-slot "why this item" table and any error making it: an explanation never costs the run
    its build (SPEED2's POE2T7828: a KeyError here delivered 0 DPS and no code)."""
    try:
        return gear.why_items(), None
    except Exception as error:
        return {}, f"{type(error).__name__}: {error}"


# (SEARCH65; GEM74's find via the manager 6 Dec 00:02, POE2T10880: the relevel ran only inside the persistent step and
# finalize's polish got no time, so the main skill (Whirling Slash) was DELIVERED at gem level 1 though level 19 was paid
# for on that build, ~x2.4-2.6 DPS) The FINISHED build's relevel runs by default: GEM64's every-gem payable mode
# (Gems.relevel_added(every=True) -> Gems._relevel_paid: each skill gem, never a support, to the highest level the
# character level, attributes, costs, sustain, reservation and spare Spirit can pay; a payable level that scores worse
# past RELEVEL_TOLERANCE is not taken; a gem is never lowered), once, after the regrows and the gear polish (the last
# attribute / cost changes) and before the open-socket fill (whose supports are then tried on the delivered levels).
# THE USER's rule (4 Dec): every skill gem at the highest level the build can pay for. POE2_SEARCH_RELEVEL_FINISH=0 turns
# it off; the SEED pass stays behind POE2_SEARCH_RELEVEL_ALL (OFF until gated)
RELEVEL_FINISH = os.environ.get("POE2_SEARCH_RELEVEL_FINISH", "1") != "0"


def relevel_all(search: "Search", where: str, main_first: bool = False) -> bool:
    """(SEARCH64; GEM69's finding via the manager 5 Dec 18:11; THE USER 4 Dec ~12:20: "it should use the highest skill
    level that can be paid for, whether that cost is in mana, attributes, rage, whatever") With POE2_SEARCH_RELEVEL_ALL=1
    (gems.RELEVEL_ALL, OFF until gated) GEM64's relevel step (Gems.relevel_added -> Gems._relevel_paid: every skill gem in
    every player group at the highest level the character level, attributes, costs, sustain, reservation and Spirit can
    pay, kept only if it scores no worse) runs at the SEED (a seeded task's start, after settle_still, before the start
    snapshot the search never ends below) and on the FINISHED build (finalize_task, after the open-socket fill, before the
    play choices and the finish passes), not only inside the persistent step, which calls it only when it finds no other
    move (GEM69: GEM65's import arm kept the import's exact levels, no raised gem kept). OFF: nothing runs. True if the
    score rose.
    The step's notes (Gems.relevel_notes) carry `where` so the result says which pass kept each level."""
    finish = where == "finish" and RELEVEL_FINISH  # (SEARCH65: the finished build's pass on by default)
    if not gems_module.RELEVEL_ALL and not finish:
        return False
    gems = search.gems
    first = len(getattr(gems, "relevel_notes", []))
    try:
        raised = bool(gems.relevel_added(every=True, main_first=True) if main_first
                      else gems.relevel_added(every=True))
    finally:
        for note in getattr(gems, "relevel_notes", [])[first:]:
            note.setdefault("where", where)
    return raised


# (FINALIZE4, A67-167; the manager 11 Dec 22:14; THE USER's rule 4 Dec: every gem at the highest level the build can pay
# for) The finished build's relevel is NEVER cut by finalize's hard end (FINALIZE3's F41 cut it in every live run,
# POE2T20720-20722). Past the hard end it runs its least form: the main group's gems first, and without the uptime weigh
# before it (27-70 s on a loaded 1-worker server, FINALIZE3's traces; the trials still compare scores, on the uptimes
# weighed last, and the finish passes reweigh after). Its own cost was 3.6-39.5 s in those traces (one evaluation per gem
# with a higher usable level, a bisection only when that level can't be paid). POE2_SEARCH_RELEVEL_ALWAYS=0: the old cut.
RELEVEL_ALWAYS = os.environ.get("POE2_SEARCH_RELEVEL_ALWAYS", "1") != "0"


def finish_relevel(search: "Search", hard: "FinalizeClock", trace: list, owe: float = 0.0) -> None:
    """(SEARCH65 / GEM74; FINALIZE4) finalize's relevel of the finished build (RELEVEL_FINISH / RELEVEL_ALL), with its
    trace row (its own work and wall time). Past `hard`'s end it still runs (RELEVEL_ALWAYS), main group first, with no
    weigh before it, and its row says so; with RELEVEL_ALWAYS off it is cut there and said ("Not finished")."""
    from builder.pob.pool import Cancelled

    if not (RELEVEL_FINISH or gems_module.RELEVEL_ALL):  # (both off: nothing runs, nothing weighed)
        return
    build = search.build
    late = hard.past()
    if late and not RELEVEL_ALWAYS:  # (FINALIZE3, F41: the old cut)
        hard.cut(build, "gem levels", "the run's time limit came before the finished build's gems were raised to "
                 "their highest payable level: each keeps the level the search gave it", trace)
        return
    try:
        relevel_work, relevel_wall = clock.now(), time.perf_counter()
        late = late or hard.past(owe)  # (FINALIZE6: the light form when the full one leaves no room for the rest)
        if not late:
            search.weigh_uptimes()  # (the trials compare scores: the part-time effects weighed on the finished build)
        raised = relevel_all(search, "finish", main_first=late)
        # (SEARCH65; the manager 6 Dec 00:13) the row whether or not a level rose, with the pass's own time (it has no
        # deadline of its own): its cost shows in every finalize trace
        trace.append([f"gem levels ({'raised' if raised else 'none raised'}; "
                      + ("past the time limit: main first, not reweighed; " if late else "")
                      + f"{clock.now() - relevel_work:.1f} s work, {time.perf_counter() - relevel_wall:.1f} s wall)",
                      round(build.score, 4)])
    except Cancelled:  # (a trial cut mid-way puts its group back first: Gems._relevel_paid / Gems._quiet)
        pass


def ledger_first(build: Any) -> tuple[str, ...]:
    """(SEARCHB48: REQUIRED_PRESS's note) The required skills whose presses the time ledger pays before every other's."""
    return tuple(getattr(build, "ledger_first", None) or ())


def ledger_granted_uses(objective: Any, name: str) -> float | None:
    """(SEARCH71) The uses a second the player-time ledger grants the pressed skill `name` (models.TIME_USES in the
    objective's press_scales), or None where the ledger wrote none (not a pressed group, or POE2_LEDGER_USES=0)."""
    from builder.search import models as models_module

    scales = getattr(objective, "press_scales", None) or {}
    key = models_module.TIME_USES + name
    return number(scales[key]) if key in scales else None


# (SEARCHB29; POE2T21029 bt6, 300 s, 1 engine: DELIVERED 0 DPS) Tree.grow judges each commit before the uptimes are weighed
# again, and tree_pass_round weighs them only after the pass: 21029's "unspent points" pass spent 114 points and the
# weighed score fell from -68.57 to -1,000,066 (no damage: "PoB calculates no damage for Poisonburst Arrow with any setup
# tried"), kept to the end; 21026 / 21027 (bt3) fell the same way at that step (-80 -> -1,000,077 / -82 -> -1,000,039),
# 21026 back only at its ascendancy step. With the guard, a pass whose weighed score ends below where it started puts the
# build back as it was before the pass (its points then stay unspent: the "Not finished" row says why). Which passive
# zeroes the damage is NOT known (UNVERIFIED: for the tree's / the models' owners). POE2_SEARCH_TREE_PASS_GUARD=0: off.
TREE_PASS_GUARD = os.environ.get("POE2_SEARCH_TREE_PASS_GUARD", "1") != "0"


TREE_PASS_HALF_TRIES = 4  # (SEARCHB29: tree_pass_halves; LOW, a search-effort setting: each try is a grow and a weigh)
TREE_PASS_HALF_SECONDS = 20.0  # (SEARCHB29: the halves' window at least, past an undone pass that used the whole one; LOW)


def tree_pass_halves(search: "Search", deadline: float) -> str:
    """(SEARCHB29, TREE_PASS_GUARD) After an undone pass: spend a SHARE of the points left (half at first), the rest held
    back from Tree.grow (its points_left read less them), keep it when the weighed score doesn't fall, else put it back and
    try half that share; up to TREE_PASS_HALF_TRIES tries within the pass's deadline. 21030 (bt6) kept all 116 points
    unspent after its undone pass: Life, resistances and attributes all short. Returns the trace's words."""
    from builder.pob.pool import Cancelled

    build, tree = search.build, search.tree
    share, kept, tries = 0.5, 0, 0
    own = "points_left" in tree.__dict__
    plain = tree.points_left
    try:
        while tries < TREE_PASS_HALF_TRIES and deadline - clock.now() > 1.0:
            left = plain()
            spend = int(left * share)
            if spend < 1:
                break
            tries += 1
            before, snap, reserve = build.score, build.snapshot(), left - spend
            tree.points_left = lambda: plain() - reserve
            try:
                search.step("tree pass", tree.grow, deadline)
            except Cancelled:
                pass
            finally:
                if own:
                    tree.points_left = plain
                else:
                    del tree.points_left
            search.weigh_uptimes()
            if build.score < before - EPSILON:
                build.restore(snap)
                search.weigh_uptimes()
                share /= 2
            else:
                kept += left - plain()
    finally:
        if own:
            tree.points_left = plain
        elif "points_left" in tree.__dict__:
            del tree.points_left
    return f"; then {kept} of them spent in parts ({tries} tr{'ies' if tries != 1 else 'y'})" if tries else ""


def tree_pass_round(search: "Search", seconds: float, trace: list, label: str = "tree pass",
                    weigh_first: bool = True, room_end: float | None = None) -> bool:
    """(SEARCHT1) finalize's tree pass: Tree.grow on the finished build up to FINALIZE_TREE_PASSES times while it
    gains, within `seconds` (unspent points spent; with POE2_SEARCH_TREE_RECLAIM on, the dead and, with
    POE2_SEARCH_TREE_RECLAIM_LOW, the low-earning branches freed and regrown; Tree.reclaim keeps only a gain with no
    floor given up). The uptimes are weighed first and after each gain, as the final regrow's are. One trace row.
    (FINALIZE1) `label` names the row (finalize's point spend uses it too); `search.points_stop` says why points stayed
    unspent, for the "Not finished" row (spent_points_row): "time" (the window ran out) or "no gain".
    (SEARCHB30, AUDIT89 A67-192) `room_end`: the clock time finalize's room ends (spend_points_round's `room`); an undone
    pass's spend-in-parts never runs past it. search.tree_pass_undone is set when the guard undid a pass."""
    from builder.pob.pool import Cancelled

    build, tree = search.build, search.tree
    start, started, points = build.score, clock.now(), tree.points_left()
    deadline, passes, rows = started + seconds, 0, len(tree.__dict__.get("reclaim_rows", []))
    guard = None  # (SEARCHB29: TREE_PASS_GUARD's note) the weighed build before the pass
    try:
        if weigh_first:  # (FINALIZE4: the point spend runs right after finalize's own weigh: not again)
            search.weigh_uptimes()
        if TREE_PASS_GUARD and hasattr(build, "snapshot"):
            guard = (build.score, build.snapshot())
        for _ in range(FINALIZE_TREE_PASSES):
            if deadline - clock.now() <= 1.0:
                break
            passes += 1
            if not search.step("tree pass", tree.grow, deadline):
                break
            search.weigh_uptimes()
    except Cancelled:  # (no hard stop here: run() cleared Build.stop_at; Tree.grow watches its own deadline)
        pass
    search.points_stop = "time" if deadline - clock.now() <= 1.0 else "no gain"  # (FINALIZE1)
    undone = ""
    if guard is not None and build.score < guard[0] - EPSILON:  # (SEARCHB29: TREE_PASS_GUARD)
        lost = build.score
        build.restore(guard[1])
        search.weigh_uptimes()
        search.points_stop = "no gain"
        undone = f"; UNDONE: the weighed score fell {guard[0]:.4f} -> {lost:.4f}"
        search.tree_pass_undone = True  # (SEARCHB30, A67-194: the closer quick fill is guarded after this)
        halves_end = max(deadline, clock.now() + TREE_PASS_HALF_SECONDS)
        if room_end is not None:  # (SEARCHB30, A67-192: inside finalize's room, not 20 s past it)
            halves_end = min(halves_end, room_end)
        undone += tree_pass_halves(search, halves_end)
        if tree.points_left() > 0 and halves_end - clock.now() <= 1.0:
            search.points_stop = "time"  # (SEARCHB30, AUDIT89 A67-193: the halves stopped for time, not for no gain)
    kept = [r for r in tree.__dict__.get("reclaim_rows", [])[rows:] if r.get("kept")]
    trace.append([f"{label} ({passes} pass{'es' if passes != 1 else ''}, {clock.now() - started:.0f} s; points "
                  f"left {points} -> {tree.points_left()}; reclaims kept: "
                  + (", ".join(f"{r['tier']} {r['freed']}" for r in kept) or "none") + undone + ")",
                  round(build.score, 4)])
    return build.score > start + EPSILON


def polish_finished(search: "Search", seconds: float, trace: list) -> bool:
    """(SEARCHB10's hook, landed by SEARCH42 from branch searchb10-hooked 096af924; POE2_SEARCH_POLISH, OFF by default)
    The finished build's anoint / rune polish over every equipped slot (Gear.polish): the full gear round's per-slot
    work reaches only its first 1-2 slots in a gate (SPEED4, POE2T7890), and 2b75b's delivered Amulet had no anoint
    (Lasting Trauma x1.126, POE2T7898). Its own time past finalize's (gear.polish_seconds), the uptimes weighed first
    and after each kept change; finalize_task calls it after the final regrow, before the open sockets. A tree without
    SEARCH-B's Gear.polish (80c088c9) or with the switch off: nothing runs. True if it ran."""
    from builder.pob.pool import Cancelled
    from builder.search import gear as gear_module

    polish_on, polish_seconds = getattr(gear_module, "polish_on", None), getattr(gear_module, "polish_seconds", None)
    if polish_on is None or polish_seconds is None or not polish_on():
        return False
    try:
        search.weigh_uptimes()
        search.gear.polish(clock.now() + polish_seconds(seconds), reweigh=search.weigh_uptimes)
        trace.append(["gear polish", round(search.build.score, 4)])
    except Cancelled:
        pass
    return True


# (FINALIZE5; the manager's ruling 11 Dec 23:58 (2)) past finalize's hard end only the LIGHTER forms of the never-skipped
# steps run: one finish pass (finish_to_rest, FINALIZE3), the short filler list (Gear.bare_fill, FINALIZE3) and the press
# rates with their trials ended by the hard end (press_round's deadline: past it no rate is tried again, but press_sync,
# the bypass, upkeep and fit-trim guards still set the main's share; POE2T20727's late round took 16.4 s past the end).
# POE2_SEARCH_PRESS_HARD=0: the press rounds unbounded (before)
PRESS_HARD = os.environ.get("POE2_SEARCH_PRESS_HARD", "1") != "0"
# (FINALIZE5; the manager 11 Dec 00:44) the required steps (THE USER's rules) each get their LIGHT form's measured cost in
# the plan's reserve (tail_costs.STEPS), their full form only when time allows, and a hard stop at their window that
# keeps what they found (kept_stop): the open-socket fill and the granted presses here (light_end: past the hard end,
# only the light window); the gem relevel has its light form already (FINALIZE4: main first, not reweighed); unspent
# Spirit runs inside the point spend's planned window, bounded per round (_bounded); the uptime weigh is an overcount
# guard and is never cut (FINALIZE3), only reserved. POE2_SEARCH_LIGHT_FORMS=0: the steps as before. LOW: LIGHT_GRACE
LIGHT_FORMS = os.environ.get("POE2_SEARCH_LIGHT_FORMS", "1") != "0"
LIGHT_GRACE = 1.0
# (FINALIZE6; POE2T20730, bt3 300 s on 1 worker: finalize ended 92 s past its hard end. The open-socket fill (40 s) and
# the fillers' trials (80 s) ran their full forms right up to the hard end, so the finish pass started 1 s before it, ran
# a full pass (43 s) and then its capped last one (43 s), all past the end) "full form only when time allows" (the manager
# 11 Dec 00:44) means: a required step's full form ends by the hard end LESS the light forms of the required steps still
# to come (owed: tail_costs' light costs, run.finalize_costs_args `light`), and the finish's first pass is its capped last
# one when one more pass would end past the hard end (finish_to_rest's `ahead`). Nothing is skipped: a step with no room
# runs its light form. POE2_SEARCH_TAIL_LOOKAHEAD=0: each full form runs to the hard end (FINALIZE5)
TAIL_LOOKAHEAD = os.environ.get("POE2_SEARCH_TAIL_LOOKAHEAD", "1") != "0"
# (PERF186 row 3; the manager 18 Dec 09:19: "the search must honour the time THE USER gives it ... past --seconds is a
# broken promise", which replaces FINALIZE6's answer 2 of 12 Dec 00:51 for these steps) the light forms that ran past
# the hard end without a stop now end where the finish pass, the export and the re-settle still fit: the light support
# fills (FINALIZE12) and the filler fill's light forms (trade down, flask / charm fill, light gear). A filler fill cut
# there keeps what it reached when that scores no worse (kept_stop), then every slot left empty gets the short bare fill
# (gear.bare_fill(short=True): THE USER's no-empty-slot rule, its cheap form). Each cut is said under "Not finished".
# POE2T32783 (run1, 900 s, 3 workers): the fillers took 250 s from 74 s before the hard end, the late light supports
# 48 s more: the run ended 355 s past it. POE2_SEARCH_HARD_TAIL=0: FINALIZE6's light forms past the end (before).
HARD_TAIL = os.environ.get("POE2_SEARCH_HARD_TAIL", "1") != "0"
# (PERF187 row 1; the manager 18 Dec 14:30) the finish pass that always runs after the fills was reserved from the costs
# file's light reading (~77 s on 3 workers), which doesn't know the build: run1's pass took 98-184 s (PERF186's gate,
# POE2T32791 / 32793 / 32795), and POE2T32793's ran 63 s past the hard end. The pass's sub-steps (play, resolve, press rates,
# granted, life + uptimes, choices) already ran once in THIS finish before the fills, each timed there (own_clock); the pass's
# conditions round has no earlier row and reads like the choices row (measured, the same 8 runs: conditions / pre-fill
# choices 0.94-1.9, median ~1.0). So the reserve is the larger of the file's reading and OWN_PASS_MARGIN x (those rows +
# the choices row again). OWN_PASS_MARGIN is LOW: on PERF186's 4 tip runs the pass read 0.88-1.39x that sum (the 1.39 is
# POE2T32793, whose fillers moved the score 5.83 -> 10.85, a state the earlier rows never saw); the rest is bounded in
# the pass itself (OWN_PASS_STOPS). POE2_SEARCH_OWN_PASS=0: the file's reading alone (before).
OWN_PASS = os.environ.get("POE2_SEARCH_OWN_PASS", "1") != "0"
OWN_PASS_ROWS = ("play", "resolve", "press rates", "granted presses", "uptimes", "choices")
OWN_PASS_MARGIN = 1.2
# (PERF187 row 1) inside the finish passes, under HARD_TAIL, the searching sub-steps (press rates, granted presses, the
# stat-set / distance choices) end where the export, the re-settle and the pass's own uptime weigh still fit: a stop that
# keeps what they reached when it scores no worse (kept_stop), said under "Not finished". The reading sub-steps (settle,
# conditions, play, resolve, life, uptimes) always run: they make the delivered numbers exact. POE2T32793's pass spent
# 32 + 32 + 42 s in those three searches. POE2_SEARCH_OWN_PASS_STOPS=0: they run to their end (before).
OWN_PASS_STOPS = os.environ.get("POE2_SEARCH_OWN_PASS_STOPS", "1") != "0"


def own_rows(trace: list) -> dict[str, float]:
    """(PERF187 row 1) Each OWN_PASS_ROWS row's seconds in this finish's TimedTrace (its task clock, entry[2], the
    FinalizeClock's clock): the clock since the row before it. The last row of each name counts; "granted presses" has a
    row only when it gained or was cut (otherwise its seconds fall in "uptimes", the next row: the sum is the same)."""
    out: dict[str, float] = {}
    previous = 0.0
    for entry in trace:
        if not isinstance(entry, list) or len(entry) < 3 or not isinstance(entry[2], (int, float)):
            continue
        name = str(entry[0]).split(" (")[0].split(" [")[0].split(":")[0]
        if name in OWN_PASS_ROWS:
            out[name] = max(0.0, float(entry[2]) - previous)
        previous = float(entry[2])
    return out


def own_clock(seen: dict[str, float], name: str, call):
    """(PERF187 row 1) call(), its seconds (the task clock) added to seen[name]: the finish pass's sub-steps timed where
    they first run in finalize. Reading the trace rows instead charged a row-less step to the next row: POE2T33782's
    "play" row held ROLES5's charm advice (79.5 s; the pass's own play took 9.7 s) and reserved 182 s for an 83 s pass."""
    mark = clock.now()
    try:
        return call()
    finally:
        seen[name] = seen.get(name, 0.0) + clock.now() - mark


def own_pass_seconds(rows: dict[str, float]) -> float:
    """(PERF187 row 1) This build's own estimate of one finish pass: OWN_PASS_MARGIN x (its OWN_PASS_ROWS seconds + the
    choices row again, standing in for the pass's conditions round); 0 with no rows."""
    if not rows:
        return 0.0
    return OWN_PASS_MARGIN * (sum(rows.values()) + rows.get("choices", 0.0))
TAIL_ORDER = ("gem levels", "open sockets", "light supports", "play", "press rates", "granted presses", "uptimes", "choices", "fillers",
              "finish pass", "export", "re-settle")  # (FINALIZE6, the manager 12 Dec 01:19 / 01:41: the export, play,
# choices too; FINALIZE7, the manager 12 Dec 02:48 (3): the reapply check's plain re-settle comparison, required)
# (FINALIZE6; the manager 12 Dec 01:41 (2): the cheap fallback is acceptable AT the minimum workable time, but a longer run
# must give the fillers' full trials their time) the steps before the fillers also leave the trials' minimum
# (gear.FILLERS_MIN_SECONDS) before the hard end; light_end still gives each its own light window, so at the minimum
# workable time the trials are what gives way, as ruled
TRIALS_BEFORE = TAIL_ORDER[:TAIL_ORDER.index("fillers")]


EXPORT_ROWS = ("sync / meta notes", "play guide + export", "reload check", "recovery / checks' stats")
# (FINALIZE8; AUDIT86 pass 382's NIT, measured in POE2T20742) the guide guard's own row ("play guide: its re-score moved
# ...", guide_on_delivered: the guide and its put-back) and the budget guard's sit between those rows, so their time was
# left out of "export": its readings were 0.5 / 0.7 s where the guide's row took the guide's 10-13 s, and 9.5-11.3 s
# where the guide moved nothing, so the median reserved 0.6 s and POE2T20742's export (11.3 s) ended 10.7 s past it
EXPORT_PREFIXES = ("play guide", "budget guard")


def owed(light: dict, step: str) -> float:
    """(FINALIZE6) The light forms' seconds of the required steps after `step` in finalize's order (0: the switch off,
    or no costs given: a quick retry, the gates)."""
    if not TAIL_LOOKAHEAD or step not in TAIL_ORDER:
        return 0.0
    rest = sum(float(light.get(s, 0.0) or 0.0) for s in TAIL_ORDER[TAIL_ORDER.index(step) + 1:])
    # (FINALIZE6 (2): the fillers' trials' minimum, owed by the steps before them, when costs are given)
    return rest + (gear_module.FILLERS_MIN_SECONDS if light and step in TRIALS_BEFORE else 0.0)


def late_readings(search: "Search", hard: "FinalizeClock", build: Any, trace: list | None, seen: dict | None = None) -> None:
    """(PERF190 row 2, LATE_SKIPS) Past finalize's hard end, the finished-state steps' READINGS without their CHOICES:
    the play choices (choose_play: distance, standing still, moving, curse lapse, Remnant walk, Communion feed, roll pace)
    and the calculated skill's choice (choose_active_skill, in resolve and the conditions round) are not made again;
    what the build can't use still goes (drop_unusable: an overcount guard) and the conditions and assumptions still
    follow the build (Search.settle). The Low Life factor and the part-time uptimes are weighed by the step that follows
    each call (finalize's "uptimes", the pass's "life" / "uptimes"), so not here twice. A "Not finished" row says so
    (once). PERF189's POE2T35446 / PERF190's POE2T35452
    (THE USER's build, past a 300 s hard end): the pass's conditions step 148-162 s, play 43-45 s, resolve 20 s, almost
    all of it the choices' trials (each option settled up to 4 times)."""
    def clocked(name: str, fn):
        return own_clock(seen, name, fn) if seen is not None else fn()

    if not search.gems.drop_unusable():  # (it resolves when it takes something out)
        clocked("resolve", search.settle)
    search.note_curse_reach()  # (choose_play's play-guide note: a listing, no trial)
    if "finish choices" not in hard.cuts:
        hard.cut(build, "finish choices", "the run's time limit came before the play choices (distance, standing still, "
                 "moving, curse lapse, Remnant walk, Communion feed, roll pace) and the main skill's stat set were made "
                 "again in the finished state: the search's choices are kept, and the state's readings (conditions, "
                 "uptimes, Low Life, what the build can't use) ran in full", trace)
    elif trace is not None:
        trace.append(["readings (no choices: past the time limit)", round(getattr(build, "score", 0.0), 4)])


def kept_stop(search: "Search", end: float, phase: str, fn, *args) -> tuple[bool | None, bool]:
    """(FINALIZE5; the manager 11 Dec 00:44: every required step gets a hard stop at its window that keeps what it
    found) search.step(phase, fn, *args) under the build's hard stop at `end`. On the stop (OutOfTime: raised at an
    evaluation, after its score is set) the state it reached is KEPT when it scores no worse and moves no floor
    (gear.shortfall_of) than where the step began, else the step's start comes back (a trial cut half-way may read
    lower). The finish passes after it settle whatever it left. Returns (the step's gain or None when cut, cut).
    (U330 B / C) With the quick or the fine turns on it goes back to the last thing the step kept (Search.checkpoint: an item, a
    support, a passive), not to its start: one find and then a trial cut in the middle lost the find too. Up to 45
    cut steps in the logged searches of 30 Dec 2026, 219 s of turns, ended so with nothing."""
    from builder.search.gear import shortfall_of

    if fine_turns.on() or quick_turn.on():
        return _marked_stop(search, end, phase, fn, *args)
    build = search.build
    start = build.snapshot()
    base = (build.score, shortfall_of(build))
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    build.stop_at = end if armed is None else min(armed, end)
    try:
        return search.step(phase, fn, *args), False
    except OutOfTime:
        if build.score < base[0] - EPSILON or shortfall_of(build) > base[1] + 1e-9 or fine_turns.nothing_yet(search, base[0]):
            build.restore(start)
        elif KEPT_SETTLE and not kept_settles_back(search, base, armed, stopped):
            build.restore(start)  # (FINALIZE8: the kept state, settled, reads below where the step began)
        return None, True
    finally:
        build.stop_at, build.stopped = armed, stopped


def _marked_stop(search: "Search", end: float, phase: str, fn, *args) -> tuple[bool | None, bool]:
    """kept_stop with the marks its step makes as it goes: the state a stop reached stays only where it is better than the last of
    them (or the start), settled too."""
    from builder.search.gear import shortfall_of

    build = search.build
    start, base = build.snapshot(), (build.score, shortfall_of(build))
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    outer, marks = getattr(search, "keeping", None), []
    build.stop_at = end if armed is None else min(armed, end)
    search.keeping = marks

    def back() -> None:
        if marks and marks[0].get("score", -math.inf) >= base[0] - EPSILON:
            build.restore(marks[0])
            if build.score >= base[0] - EPSILON and shortfall_of(build) <= base[1] + 1e-9:
                return
        build.restore(start)
        if marks:  # (all of it undone: nothing for the step around it, and no play choice counts as made)
            marks.clear()
            fine_turns.play_through(search)

    try:
        gain = search.step(phase, fn, *args)
        if marks and outer is not None:  # (a step inside a step)
            outer[:] = marks
        return gain, False
    except OutOfTime:
        reached = build.score, shortfall_of(build)
        floor = max(base[0], marks[0].get("score", base[0])) if marks else base[0]
        if reached[0] < floor - EPSILON or reached[1] > base[1] + 1e-9 or fine_turns.nothing_yet(search, floor):
            back()
        elif KEPT_SETTLE and not kept_settles_back(search, (floor, base[1]), armed, stopped):
            back()
        if marks and outer is not None:
            outer[:] = marks
        return None, True
    finally:
        search.keeping = outer
        build.stop_at, build.stopped = armed, stopped


# (FINALIZE8; AUDIT86 pass 382's NIT on c7e3026ad) kept_stop kept the state a stop reached when it scored no worse than
# where the step began, but that state is cut mid-trial and unsettled: the finish passes after it settle it, possibly
# BELOW the start, and nothing compared back (an UNDERCOUNT risk). Now the kept state is settled (at most KEPT_SETTLES
# rounds, under the outer stop only) and compared again; below the start, or a floor moved, or the outer stop firing
# mid-settle, the step's start comes back. POE2_SEARCH_KEPT_SETTLE=0: kept unsettled (before). LOW: KEPT_SETTLES 2 (a
# settle is ~0.3 s on 1 worker: POE2T20741's 2 re-settles read 0.55 s)
KEPT_SETTLE = os.environ.get("POE2_SEARCH_KEPT_SETTLE", "1") != "0"
KEPT_SETTLES = 2


def kept_settles_back(search: "Search", base: tuple[float, float], armed: Any, stopped: bool) -> bool:
    """(FINALIZE8) kept_stop's kept state settled (Search.settle, at most KEPT_SETTLES rounds) with only the outer stop
    `armed` / `stopped` in force: True when it still scores no worse than `base` (score, shortfall) and moves no floor."""
    from builder.search.gear import shortfall_of

    build = search.build
    build.stop_at, build.stopped = armed, stopped
    try:
        if (fine_turns.on() or quick_turn.on()) and callable(getattr(getattr(search, "conditions", None), "sync", None)):
            # (U330, an OVERCOUNT) a stop inside a what-if that supposes a condition (Sources.worth) leaves it on in the Configuration
            # and in no record, so no settle takes it off: POE2T39933's Comet carried x1.2 from "condition sources" into its finish
            search.conditions.sync()
        for _ in range(KEPT_SETTLES):
            if not search.settle():
                break
            if fine_turns.falls_back(search, base[0]):  # (U330 C)
                return False
        score = build.objective.score(build.stats)
    except OutOfTime:
        return False
    build.score = score
    return score >= base[0] - EPSILON and shortfall_of(build) <= base[1] + 1e-9


def light_support_window(light: dict, tail: float) -> float | None:
    """(FINALIZE12 round 3 (4); the manager 15 Dec 23:10: "the light forms should shrink with the run, never starve the
    search"; THE USER's rule: the search uses its full time) The light support fill's seconds: its measured reading
    ("light supports") times the share of the required tail this run's reserve holds (run.required_tail_seconds, at
    most tail_costs.RESERVE_SHARE of the asked time, over the steps' full sum), at most LIGHT_SUPPORT_MAX_SECONDS. A
    300 s run at 3 workers reserves 150 of the 714 s tail (POE2T28105's readings): the fill gets 0.21 of its 115 s, 24 s,
    where the fixed cap let it run up to 300 s past the hard end. None without a reading (the fixed cap)."""
    from builder.search import tail_costs as costs_module

    reading = float(light.get("light supports", 0.0) or 0.0)
    total = sum(float(light.get(step, 0.0) or 0.0) for step in costs_module.STEPS)
    if reading <= 0.0 or total <= 0.0 or not tail:
        return None
    return min(gems_module.LIGHT_SUPPORT_MAX_SECONDS, reading * min(1.0, float(tail) / total))


def charm_feed_step(search: "Search", hard, trace: list) -> None:
    """(ROLES3, charm_feed's note) A build holding Cast on Charm Use whose charms spend 0 charges against the boss tries
    charms that fire, the meta's spell chosen again at the Energy each gives; kept only when the build scores higher.
    Stopped (Cancelled / PobError): the build as it was."""
    from builder.pob.engine import PobError  # (TRAIN185A: the except clause below names both)
    from builder.pob.pool import Cancelled
    from builder.search import charm_feed

    if not charm_feed.charm_feed_on() or not charm_feed.feed_groups(search.build):
        return
    build = search.build
    snap = build.snapshot()
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    build.stop_at, build.stopped = None, False
    try:
        rows = charm_feed.charm_feed_round(search, hard.clamp(clock.now() + charm_feed.CHARM_FEED_SECONDS))
    except (Cancelled, PobError) as error:
        build.restore(snap)
        trace.append([f"charm feed (stopped: {type(error).__name__}; the build as it was)", round(build.score, 4)])
        return
    finally:
        build.stop_at, build.stopped = armed, stopped
    if rows and not any(r.get("charm") for r in rows):  # (ROLES5: none tried, why)
        trace.append([f"charm feed (none tried: {rows[0].get('why') or 'no reason given'})", round(build.score, 4)])
    elif rows:
        kept = next((r for r in rows if r.get("kept")), None)
        trace.append([f"charm feed ({len([r for r in rows if r.get('charm')])} tried; "
                      f"{'kept ' + kept['charm'] + ' in ' + kept['slot'] if kept else 'none kept'})",
                      round(build.score, 4)])


# (PERF190 for TRAIN188) the charm advice step's three rounds and their own seconds, in the order they run
CHARM_ROUNDS = ("advice", "sources", "weakness")


def charm_window(hard, owe: float, name: str) -> float:
    """(PERF190 for TRAIN188; AUDIT106's FIX REQUEST 20 Dec 05:36) The end of `name`'s window in charm_advice_step: now
    + its own seconds, and, with a hard end, at most its share of the time left to hard.before(owe), shared with the rounds
    still to run after it by their own seconds (advice 180, sources 180, weakness 240 s): the advice alone used to take
    all of it to hard.before(owe), leaving ROLES8's two rounds nothing."""
    from builder.search import charm_feed

    own = {"advice": charm_feed.CHARM_ADVICE_SECONDS, "sources": charm_feed.CHARGE_SOURCE_SECONDS,
           "weakness": charm_feed.WEAKNESS_SECONDS}
    now = clock.now()
    end = hard.before(owe)
    if end == float("inf"):
        return now + own[name]
    rest = CHARM_ROUNDS[CHARM_ROUNDS.index(name):]
    share = own[name] / max(sum(own[r] for r in rest), 1e-9)
    return min(now + own[name], now + max(0.0, end - now) * share)


def charm_advice_step(search: "Search", hard, trace: list, owe: float = 0.0) -> None:
    """(ROLES5, charm_feed.charm_advice_round's note) For each charm slot holding your own, a required or a locked charm:
    the best charm on offer tried there for real and the build restored; a with it / without it row. Stopped
    (Cancelled / PobError): the build as it was, no rows. (PERF189, the manager 20 Dec 05:31) Its window ends where the
    steps after it still fit (`owe`: owed(light, "light supports"), the play step onwards with the finish), not at the
    hard end itself: POE2T35440's advice ran in "play" to 393 s of a 460 s hard end and the finish ran 116 s past it.
    It always writes its own trace row, so its seconds aren't read as the play step's (tail_costs)."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import charm_feed

    if not charm_feed.charm_advice_on():
        return
    build = search.build
    snap = build.snapshot()
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    build.stop_at, build.stopped = None, False
    try:
        # (PERF190 for TRAIN188, AUDIT106's FIX REQUEST 20 Dec 05:36: PERF189's window with ROLES8's two rounds) the
        # advice, the charge sources and the weakness charms share ONE window that ends where the steps after them still
        # fit (hard.before(owe)); each round gets its share of what is left, by its own seconds (charm_window), so a round
        # that ends early passes its time on and the last two always get theirs. No hard end: each its own seconds.
        rows = charm_feed.charm_advice_round(search, charm_window(hard, owe, "advice"))
        build.restore(snap)
        # (ROLES8: charm_feed.CHARGE_SOURCE_TRIES' note) the charm-charge sources the build could take, tried and restored
        sources = charm_feed.charge_source_round(search, charm_window(hard, owe, "sources"))
        build.restore(snap)
        # (ROLES8, THE USER 18 Dec: charms picked to shore up the build's biggest weaknesses; charm_feed.weakness_round)
        charm_feed.weakness_round(search, charm_window(hard, owe, "weakness"))
    except (Cancelled, PobError) as error:
        build.restore(snap)
        charm_feed._clear(build)  # (ROLES9: every trial attribute, the gain trial too)
        search.gems.charm_advice_rows = []
        search.gems.charge_source_rows = []
        search.gems.weakness_rows = []
        trace.append([f"charm advice (stopped: {type(error).__name__}; the build as it was)", round(build.score, 4)])
        return
    finally:
        build.stop_at, build.stopped = armed, stopped
    build.restore(snap)  # (advice only: whatever a try left, the build goes back as it was)
    timing = getattr(search, "charm_advice_timing", None) or {}  # (ROLES6: the ranking's and the tries' seconds)
    took = (f"; ranked in {timing.get('rank', 0.0):.0f} s, {timing.get('tried', 0)} tried in "
            f"{timing.get('tries', 0.0):.0f} s" if timing else "")
    # (ROLES7, the manager 18 Dec 13:29: always a trace row, so "none better" reads apart from "didn't run"; PERF189: and
    # where its window ended, the rest named on the build)
    seen = getattr(search, "charm_advice_trace", None) or {}
    cut = timing.get("cut") or next((r["slot"] for r in rows if "time ran out" in str(r.get("why", ""))), None)
    trace.append([f"charm advice ({len([r for r in rows if r.get('charm')])} slot(s) with a better charm{took}; "
                  f"{seen.get('ranked', 0)} ranked over {len(seen.get('slots') or [])} slot(s); charm charges "
                  f"{seen.get('charges', 0.0)}/s"
                  + (f"; its window ended at {cut}: the rest named on the build" if cut else "") + ")",
                  round(build.score, 4)])
    tried = [r for r in sources if "with" in r]
    late = [r["source"] for r in sources if "time ran out" in str(r.get("why", ""))]
    trace.append([f"charm-charge sources ({len(tried)} tried, {len([r for r in tried if r.get('kept')])} worth taking: "
                  + ("; ".join(f"{r['source']} {r['with']['score']} vs {r['without']['score']}" for r in tried) or "none")
                  + (f"; its window ended at {late[0]}: the rest named on the build" if late else "")
                  + ")", round(build.score, 4)])


def light_supports(search: "Search", trace: list, late: bool = False, hard: "FinalizeClock | None" = None,
                   owe: float = 0.0) -> dict[int, list[str]]:
    """(FINALIZE12, gems.LIGHT_SUPPORTS' note) Gems.light_fill on the build as it stands, run whatever the time left (the
    build's stop disarmed for it, as the light gear form runs; its seconds are the reserve's "light supports" reading),
    with its own trace row when it reached a group. A PoB refusal or a cancel ends it with the build as it was.
    (PERF186 row 3, HARD_TAIL) with `hard`, its window also ends `owe` seconds before the hard end (the required steps
    still to come); with none left, it doesn't run and the cut is said."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled

    if not gems_module.LIGHT_SUPPORTS:
        return {}
    build = search.build
    snap = build.snapshot()
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    build.stop_at, build.stopped = None, False
    try:
        window = getattr(search, "light_support_seconds", None)
        start = clock.now()
        end = start + (gems_module.LIGHT_SUPPORT_MAX_SECONDS if window is None else window)
        if HARD_TAIL and hard is not None and hard.end is not None:
            end = min(end, hard.before(owe))
            if end <= start:
                hard.cut(build, "light supports" + (" (late)" if late else ""), "the run's time limit came before the "
                         "light support fill; the open sockets stay as the full fill left them", trace)
                return {}
        if gems_module.ROLE_SEED_SPELL and getattr(search.gems, "granted_meta_groups", lambda: [])():
            # (ROLES1: POE2T28906 delivered Bijouborne's Cast on Charm Use with no spell, though on that finished build
            # granted_meta_round seeds Dominate and scores higher (probe POE2T28907): the round never ran on the
            # finished build. An empty granted meta gets its spell here, before its sockets are filled with supports)
            seeded = search.gems.granted_meta_round(start + (end - start) * gems_module.ROLE_SEED_SHARE, fill=False)
            trace.append([f"granted metas before the light supports ({'a spell kept' if seeded else 'none kept'}; "
                          f"unfed: {search.gems.unfed_held() or 'none'})",  # (ROLES10: the kept state's)
                          round(build.score, 4)])
        done = search.gems.light_fill(end)
    except (Cancelled, PobError) as error:
        build.restore(snap)
        trace.append([f"light supports{' (late)' if late else ''} (stopped: {type(error).__name__}; the build as it was)",
                      round(build.score, 4)])
        return {}
    finally:
        build.stop_at, build.stopped = armed, stopped
    if done:
        filled = sum(len(p) for p in done.values())
        trace.append([f"light supports{' (late)' if late else ''} ({len(done)} group(s), {filled} socket(s) filled)",
                      round(build.score, 4)])
    return done


def light_end(hard: "FinalizeClock", full_end: float, light: float, owe: float = 0.0) -> float:
    """(FINALIZE5) A required step's window: its full form's end inside the hard end when time allows, and never less
    than its LIGHT form's measured seconds (`light`) from now: past the hard end, only that. (FINALIZE6) `owe`: the light
    forms still to come (owed), kept before the hard end."""
    return max(min(hard.clamp(full_end), hard.before(owe)), clock.now() + max(0.0, light))


def press_end(hard: "FinalizeClock", owe: float = 0.0) -> float:
    """(FINALIZE5) The deadline of finalize's late press rounds: the hard end (PRESS_HARD), else none. (FINALIZE6)
    `owe`: less the light forms still to come; never before now (the round's guards run whatever its deadline)."""
    if not PRESS_HARD:
        return float("inf")
    return max(min(hard.clamp(float("inf")), hard.before(owe)), clock.now()) if owe > 0 else hard.clamp(float("inf"))


def press_first_on() -> bool:
    """(PERF192 row 2) POE2_FINALIZE_PRESS_FIRST, read at call time ("0": as before). ON since POE2T37063 / 37075 and 37066 / 37067: a private build +2.3% DPS, run1fixed +0.7% (with the
    other PERF192 finish switches, at rest)."""
    return os.environ.get("POE2_FINALIZE_PRESS_FIRST", "1") != "0"


def usable_first_on() -> bool:
    """(PERF192 row 2) POE2_FINALIZE_USABLE_FIRST, read at call time ("0": as before): the handed build is
    held to what the character can use (usable_gems.fit) BEFORE finalize's first press round, and again at the end as
    before. A private build came to finalize short of Dexterity (POE2T37063): every step for 956 s chose, distanced and
    weighed it with four side gems one level above what it can use, a hard shortfall; then the end's
    fit took those four a level down (-3.3% DPS, no shortfall left; the main skill's level never moved), one more
    whole weighing, and choices that were made for another build."""
    return os.environ.get("POE2_FINALIZE_USABLE_FIRST", "1") != "0"


def press_first_end(scoring: "FinalizeClock", polish_end: float, owe: float) -> float:
    """(PERF192 row 2) The end of finalize's FIRST press round, before anything measures the build. It was the polish's (50 s
    in, 0 s for a start), which passes before the round's own guards are done on a heavy build (fit_buttons' settle reads
    every part-time effect the line had no ratio for): a private build got no rate there, nor in the next round
    (past the hard end by then), so every step up to the granted presses measured, distanced and weighed a build that
    presses nothing (POE2T37060: 0 rates at 190 s and 786 s, then in 10 CPU s with no end x1.9 its DPS;
    POE2T32161 the same three times). With the switch on: the late rounds' own bound (press_end: the hard end less the
    required steps still to come; none for a start's score), never before the polish's; and the round goes past it until a
    skill has its rate (press_round's `sure`): on a busy PC it had passed at 145 s of a 300 s finish, before the first trial (no
    rate, about half its DPS delivered, POE2T37076). With no end at all (POE2T37087) the first skill's rate took 59 CPU s and
    gave x1.9 DPS, the other three 170 more and 1%: they wait for the later rounds."""
    return max(polish_end, press_end(scoring, owe)) if press_first_on() else polish_end


def cpu_share(cpu_started: float, wall_started: float) -> float:
    """(FINALIZE11; the manager 13 Dec 14:56 (2): "stop recording readings from loaded-PC runs") The processor seconds
    this worker's process used over the wall seconds since finalize started (PoB's LuaJIT runs in this process, on one
    thread): near 1 on a quiet PC, well under it when other work shares the cores. Rounded; 1.0 with no time passed."""
    took = time.perf_counter() - wall_started
    if took <= 0:
        return 1.0
    return round(max(0.0, time.process_time() - cpu_started) / took, 3)


SEED_LIST_SECONDS = 20.0  # (SEEDS1 part D) the most a Timeless jewel's list of best seeds may take at the finish
CUT_ROW = ": cut by the run's time limit"  # (FinalizeClock.cut's trace row: its step's name before it)


def tail_costs(trace: list, passes: int, hard_at: float | None = None) -> dict[str, float]:
    """(FINALIZE5, builder/search/tail_costs.py) The seconds finalize's required steps took (PERF192: on finalize's own clock,
    the rows' work column, as the windows they size count them), from its TimedTrace
    rows ([label, score, work, wall, evals], cumulative): the last "press rates" row, the "fillers" row and the "finish
    passes" row (per pass run there: `passes`), each less the row before it. (FINALIZE6) `hard_at`: the hard end on the
    rows' work column (FinalizeClock.end less TimedTrace's zero); a required step whose row STARTED at or past it ran
    its light form, and its reading is also given as "<step> (light)" (tail_costs.LIGHT)."""
    from builder.search import tail_costs as costs_module

    out: dict[str, float] = {}
    for i, row in enumerate(trace):
        if i == 0 or not isinstance(row, list) or len(row) < 4 or not isinstance(row[0], str):
            continue
        if row[0].endswith(CUT_ROW):  # (SEARCHB50, D65: a step the run's time limit cut read as a step that takes 0.1 s)
            continue
        took = max(0.0, float(row[2]) - float(trace[i - 1][2]))
        step = None
        if row[0] == "press rates":
            step = "press rates"
        elif row[0].startswith("fillers"):
            step = "fillers"
            if (bare := re.search(r"\bbare fill (\d+(?:\.\d+)?) s", row[0])):  # (FINALIZE6: the fallback fill's part)
                out["bare fill"] = float(bare.group(1))
            if (flask := re.search(r"\bflask fill (\(light\) )?(\d+(?:\.\d+)?) s", row[0])):  # (FINALIZE10: SEARCHB30's)
                out["flask fill" + (" (light)" if flask.group(1) else "")] = float(flask.group(2))
        elif row[0].startswith("finish passes") and passes > 0:
            step, took = "finish pass", took / passes
        elif row[0].startswith(("gem levels", "open sockets", "granted presses")):  # (the 00:44 ruling's steps)
            step = row[0].split(" (")[0]
        elif row[0] == "uptimes":
            step = "uptimes"
        elif row[0].startswith("quick point fill"):  # (A67-180: the closer's cost)
            out["quick fill"] = took
        elif row[0] in ("full dps", "weighed"):  # (A67-180: the opening steps before the spend)
            out["opening"] = out.get("opening", 0.0) + took
        elif row[0] == "blind spots (index built)":  # (FINALIZE6: the coverage audit's one-time index build)
            out["audit index"] = took
        elif row[0] == "why items":  # (FINALIZE7: the per-item explanations, made; a cut has its own row)
            out["why items"] = took
        elif row[0] in ("play", "resolve") or row[0].startswith("weapon sets"):  # (FINALIZE6 (3): one form)
            out["play"] = out.get("play", 0.0) + took
        elif row[0] == "choices" or row[0].startswith("choices ("):  # (FINALIZE6 (3): final_choices, one form)
            out["choices"] = took
        elif row[0] in EXPORT_ROWS or row[0].startswith(EXPORT_PREFIXES):  # (FINALIZE6: after the finish, one form)
            out["export"] = out.get("export", 0.0) + took
        elif row[0].startswith("light supports"):  # (FINALIZE12: the light support fill, both its runs; one form)
            out["light supports"] = out.get("light supports", 0.0) + took
        if step is None:
            continue
        out[step] = took
        late = hard_at is not None and len(trace[i - 1]) > 2 and float(trace[i - 1][2]) >= hard_at
        if late and step not in costs_module.ONE_FORM:
            out[step + costs_module.LIGHT] = took
    return out


class TimedTrace(list):
    """(SEARCH64; the manager 5 Dec 20:15, TRAIN168's question: why a 40-s work-clock run takes 80 min of wall) finalize's
    trace with each entry's cost since finalize_task started: [label, score, work s (the task's clock: CPU time under
    the work / cpu clock), wall s, PoB evaluations]. Gate events showed finalize's wall at 552 / 1,285 / 547 / 224 s
    against a ~60 s plan (SEARCHB18's POE2T10164 / 10165 / 10161 / 10159) with no step times; this says which step."""

    def __init__(self, build: Any, started: float, wall: float) -> None:
        super().__init__()
        self.build, self.started, self.wall, self.evals = build, started, wall, getattr(build, "evals", 0)

    def append(self, entry: list) -> None:
        super().append([*entry, round(clock.now() - self.started, 1), round(time.perf_counter() - self.wall, 1),
                        getattr(self.build, "evals", 0) - self.evals])
        stage_log.event("finish step", step=str(entry[0]), score=entry[1] if len(entry) > 1 else None,  # (U330; OFF)
                        line=getattr(self.build, "label", None), moved=stage_log.moved(self.build))


# (SEARCHT1; the manager's grant 9 Dec 17:59) finalize's tree pass: Tree.grow on the finished build, up to
# FINALIZE_TREE_PASSES times while it gains. It spends unspent passive points always (COV80's bt8 was delivered with ~40
# unspent: 84 passives at level 90) and, with POE2_SEARCH_TREE_RECLAIM on, frees and regrows the branches that no longer
# earn their points (Tree.reclaim; on all 10 of COV80's delivered 1.0 builds: median x2.05, no floor lost, POE2T17510 /
# 17513-17521). Its time is FINALIZE_TREE_SHARE of the run, at most FINALIZE_TREE_MAX: a time budget (LOW), the
# manager's numbers; run.py's plan reserves it (finalize runs on ONE worker: FINAL_REGROW's lesson) and passes it as
# finalize_task's `tree_pass`. POE2_SEARCH_FINALIZE_TREE=0 turns it off (no time reserved)
FINALIZE_TREE_SHARE = 0.2
FINALIZE_TREE_MAX = 150.0
FINALIZE_TREE_MIN = 15.0  # (Tree.RECLAIM_MIN_SECONDS: under it a reclaim trial isn't started)
FINALIZE_TREE_PASSES = 3


def finalize_tree_seconds(run_seconds: float, on: bool | None = None) -> float:
    """(SEARCHT1) The seconds finalize's tree pass gets on a run of `run_seconds`: 0 when POE2_SEARCH_FINALIZE_TREE is
    "0" or the share is under FINALIZE_TREE_MIN (a short run)."""
    on = os.environ.get("POE2_SEARCH_FINALIZE_TREE", "0") != "0" if on is None else on
    share = min(FINALIZE_TREE_MAX, FINALIZE_TREE_SHARE * max(0.0, run_seconds))
    return share if on and share >= FINALIZE_TREE_MIN else 0.0


# (FINALIZE1; BUILDTEST7 F2, 11 Dec 05:30) a delivered build never keeps unspent passive points for want of a step: the
# 1.0 bt3 request (Stormweaver Arc, ES 3000, 10 div; 1 worker, 300 s on the probe server) was delivered with ~110 unspent
# (summary allocated 0, BUILDTEST7_bt3-20261211-052302.json): the line's pass (gear -> ascendancy -> supports -> tree) ran
# out at 'ascendancy' every time, so Tree.grow never ran, and finalize spent only ascendancy points (spend_ascendancy);
# SEARCHT1's tree pass is OFF by default and gets 0 s under 75 s runs. So, when the tree pass reserves no time, run.py's
# plan reserves SPEND_POINTS_SHARE of the run (at least SPEND_POINTS_MIN, at most SPEND_POINTS_MAX: a time budget, LOW,
# sized from BUILDTEST7's switch-on A/B, whose tree pass spent 114 points in 22 s on the same 1-worker probe-server run,
# POE2T20657 / BUILDTEST7_bt3-20261211-054146.json), out of the search's time (THE USER's time rule: the run still ends
# near the seconds asked), and finalize_task spends the points first thing (`spend`): tree_pass_round's Tree.grow, before
# the supports sweep and the polish, so both run on the grown tree. Nothing is spent when no point is left, and then the
# window goes to the polish (no time lost). Points still unspent at delivery are a "Not finished" row ("N passive points
# unspent", spent_points_row), whatever the switch. POE2_SEARCH_SPEND_POINTS=0: the old plan and finalize (no reserve, no
# spend, no row)
SPEND_POINTS_SHARE = 0.1
SPEND_POINTS_MIN = 10.0
SPEND_POINTS_MAX = 45.0
# Points still unspent when the window ends may take up to this share of the polish's own window too (POE2T20700, bt3 on
# fe9ee62cd: the 30 s window spent 93 of 114 points, 21 left, while the polish's gear step then took 37 s for a loss of
# 0.71: unspent points are worth more than the polish of a pass that never reaches the tree). A time budget (LOW)
SPEND_POINTS_POLISH_SHARE = 0.5


def spend_points_on() -> bool:
    """(FINALIZE1) POE2_SEARCH_SPEND_POINTS, ON by default (a correctness fix): "0" gives the old finalize."""
    return os.environ.get("POE2_SEARCH_SPEND_POINTS", "1") != "0"


# (FINALIZE4; the manager 11 Dec 23:12 (c), THE USER's rule: every passive point spent) POE2T20723 (bt3 120 s, 1 loaded
# worker) left 114 points unspent: the spend's 16 s window and its 12 s borrow each went on tree_pass_round's opening
# uptime weigh (~16 s there; finalize had weighed them just before), so Tree.grow never ran a pass. Now the spend starts
# with Tree.quick_fill (one what-if batch of the nearest QUICK_FILL_RANK targets, then greedy commits, repeated on the next
# frontier), which runs whenever points are left, up to QUICK_FILL_CAP seconds whatever the window (the hard end
# included: the rule outranks the polish), and the grow passes after it refine within the window, without the extra weigh.
# Points still left are named ("Not finished", spent_points_row). POE2_SEARCH_QUICK_FILL=0: as before. LOW: both numbers
# are time / effort budgets.
QUICK_FILL = os.environ.get("POE2_SEARCH_QUICK_FILL", "1") != "0"
QUICK_FILL_RANK = 40
QUICK_FILL_CAP = 60.0


def spend_points_seconds(run_seconds: float, on: bool | None = None) -> float:
    """(FINALIZE1) The seconds run.py's plan reserves for finalize's point spend on a run of `run_seconds`: none when the
    switch is off or SEARCHT1's tree pass has its own (finalize_tree_seconds: it spends unspent points itself)."""
    on = spend_points_on() if on is None else on
    if not on or finalize_tree_seconds(run_seconds) > 0:
        return 0.0
    return min(SPEND_POINTS_MAX, max(SPEND_POINTS_MIN, SPEND_POINTS_SHARE * max(0.0, run_seconds)))


# (FINALIZE5; the manager's ruling 11 Dec 23:25: THE USER's two rules both hold, the hard end (time + max(30 s, 10%)) AND
# every point spent) the quick fill must NOT run past the hard end, so it runs FIRST in finalize, right after the switch
# to Full DPS and before the optional steps (the Full DPS press round and the uptime weigh took 17 + 15 s of POE2T20723's
# finalize on 1 loaded worker, which started with 16 s to its hard end), ending by the hard end under the build's hard
# stop (Build.stop_at; Tree.quick_fill keeps what it committed). The spend window later only refines (Tree.grow, on the
# weighed build). Points still left are named ("Not finished", spent_points_row). POE2_SEARCH_QUICK_FILL_FIRST=0: the
# FINALIZE4 order (the fill inside the spend window, up to QUICK_FILL_CAP past the hard end). LOW: the fill ranks on the
# loaded build's scoring (its uptimes not weighed again yet); grow re-ranks on the weighed build when it has time
QUICK_FILL_FIRST = os.environ.get("POE2_SEARCH_QUICK_FILL_FIRST", "1") != "0"
# (FINALIZE5; AUDIT86 A67-180, the manager REVISED 11 Dec 23:59) the better spend first while the time allows: when the
# plan's measured time leaves the tree spend room before the hard end (tree_spend_room: the hard end less the opening
# steps' measured cost, the required tail and the quick fill's own measured cost, at least TREE_SPEND_MIN), Tree.grow
# spends the points in its window first and the quick fill is the CLOSER, run after it with its measured cost kept back,
# so the points always get spent; with no such room (a slow worker), the quick fill alone runs first, as 60903738d (the
# 23:25 priority holds there). POE2_SEARCH_TREE_SPEND_FIRST=0: the quick fill always first (60903738d). LOW: a time
# budget
TREE_SPEND_FIRST = os.environ.get("POE2_SEARCH_TREE_SPEND_FIRST", "1") != "0"
TREE_SPEND_MIN = 5.0


def tree_spend_room(hard_end: float | None, tail: float, fill_cost: float, opening: float = 0.0) -> float:
    """(FINALIZE5, A67-180) The seconds the tree spend may take before the closer's and the tail's time (`hard_end` a
    clock time; None: no hard end, unbounded)."""
    if hard_end is None:
        return float("inf")
    return hard_end - clock.now() - max(0.0, opening) - max(0.0, tail) - max(0.0, fill_cost)


def tree_spend_first(search: "Search", spend: float, hard_end: float | None, tail: float, fill_cost: float,
                     opening: float) -> bool:
    """(FINALIZE5, A67-180) True: Tree.grow first, the quick fill closing; False: the quick fill alone, first."""
    return (TREE_SPEND_FIRST and spend > 1.0 and search.tree.points_left() > 0
            and min(spend, tree_spend_room(hard_end, tail, fill_cost, opening)) >= TREE_SPEND_MIN)


def quick_fill_round(search: "Search", end: float, trace: list) -> int | None:
    """(FINALIZE4 / FINALIZE5) Tree.quick_fill until `end` (the caller clamps it to the hard end), under the build's hard
    stop at `end` (no grace: the ruling is inside the hard end). Sets search.points_stop and search.quick_filled; returns
    the points spent (None: cancelled or nothing to spend)."""
    from builder.pob.pool import Cancelled

    points = search.tree.points_left()
    if points <= 0:
        return None
    build, started = search.build, clock.now()
    search.quick_filled = True
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    build.stop_at = end if armed is None else min(armed, end)
    spent = None
    try:
        spent = search.step("quick point fill", search.tree.quick_fill, end, QUICK_FILL_RANK)
    except (Cancelled, OutOfTime):
        spent = None
    finally:
        build.stop_at, build.stopped = armed, stopped
    left = search.tree.points_left()
    cut = getattr(search.tree, "quick_cut", False) or clock.now() >= end
    search.points_stop = None if left <= 0 else ("time" if cut else "no gain")
    trace.append([f"quick point fill ({clock.now() - started:.0f} s; points left {points} -> {left}"
                  + ("; ended by the run's time limit" if cut and left > 0 else "") + ")", round(build.score, 4)])
    return spent


def guarded_quick_fill(search: "Search", end: float, trace: list) -> int | None:
    """(SEARCHB30, AUDIT89 A67-194) The closer quick fill after TREE_PASS_GUARD undid a tree pass: Tree.quick_fill judges
    each commit unweighed, so it could spend the very points the guard just took back for falling (POE2T21029's 0 DPS).
    The build is weighed after it and put back when the weighed score fell below where it started (a weighed score: the
    undo and the halves weigh last). Only after an undo: the default path is unchanged. (BLOCK178 pass 4: quick_fill now
    resolves and judges each Mind over Matter-type step itself, tree.MANA_BEFORE_LIFE, so the cost cap's zero is caught
    step by step on every quick-fill path; this whole-fill undo stays for what the weighing alone moves.)"""
    build = search.build
    if not TREE_PASS_GUARD or not hasattr(build, "snapshot"):
        return quick_fill_round(search, end, trace)
    before, snap = build.score, build.snapshot()
    spent = quick_fill_round(search, end, trace)
    if not spent:
        return spent
    search.weigh_uptimes()
    if build.score < before - EPSILON:
        lost = build.score
        build.restore(snap)
        search.weigh_uptimes()
        search.points_stop = "no gain"
        trace.append([f"quick point fill UNDONE (after an undone tree pass): the weighed score fell {before:.4f} -> "
                      f"{lost:.4f}; points left {search.tree.points_left()}", round(build.score, 4)])
        return None
    return spent


def spend_points_round(search: "Search", seconds: float, trace: list, borrow: float = 0.0,
                       room: float = float("inf"), closer_end: float | None = None) -> float:
    """(FINALIZE1) finalize's point spend: Tree.grow (tree_pass_round) within `seconds` when any passive point is unspent,
    then, with points still unspent and the window used up, up to `borrow` more seconds (taken from the polish's window:
    SPEND_POINTS_POLISH_SHARE). Returns the seconds it used (0 when nothing was left to spend: the caller gives the window
    to the polish). (FINALIZE5) after finalize's first-step quick fill (search.quick_filled) it only refines.
    (FINALIZE5, A67-180) with TREE_SPEND_FIRST and no quick fill yet: Tree.grow first within min(seconds, `room`) (the
    borrow too), then the quick fill closes until `closer_end` (finalize: the hard end; None: QUICK_FILL_CAP from then)."""
    if (seconds <= 0 and not QUICK_FILL) or search.tree.points_left() <= 0:
        return 0.0
    started = clock.now()
    if QUICK_FILL and TREE_SPEND_FIRST and not getattr(search, "quick_filled", False):  # (FINALIZE5, A67-180)
        window = min(seconds, room)
        room_end = started + room if room != float("inf") else None
        if window > 1.0:
            tree_pass_round(search, window, trace, label="unspent points", weigh_first=False, room_end=room_end)
            more = min(borrow, room - (clock.now() - started))
            if more > 1.0 and getattr(search, "points_stop", None) == "time" and search.tree.points_left() > 0:
                tree_pass_round(search, more, trace, label="unspent points, from the polish's time", weigh_first=False,
                                room_end=room_end)
        if search.tree.points_left() > 0:  # (the closer: the points always get spent)
            end = (clock.now() + QUICK_FILL_CAP if closer_end is None
                   else min(closer_end, clock.now() + QUICK_FILL_CAP))
            if getattr(search, "tree_pass_undone", False):
                guarded_quick_fill(search, end, trace)
            else:
                quick_fill_round(search, end, trace)
        return max(0.0, clock.now() - started)
    if QUICK_FILL and not getattr(search, "quick_filled", False):  # (FINALIZE4: the cheap greedy spend first, always)
        spent = quick_fill_round(search, started + QUICK_FILL_CAP, trace)
        if spent is None or search.tree.points_left() <= 0 or seconds - (clock.now() - started) <= 1.0:
            return max(0.0, clock.now() - started)
        seconds -= clock.now() - started
    elif seconds <= 1.0:
        return 0.0
    tree_pass_round(search, seconds, trace, label="unspent points", weigh_first=not QUICK_FILL)
    if borrow > 1.0 and getattr(search, "points_stop", None) == "time" and search.tree.points_left() > 0:
        tree_pass_round(search, borrow, trace, label="unspent points, from the polish's time", weigh_first=not QUICK_FILL)
    return max(0.0, clock.now() - started)


def spent_points_row(search: "Search") -> dict | None:
    """(FINALIZE1) The "Not finished" row for passive points still unspent at delivery (None: all spent, or the switch
    off). Its detail says why: the spend's window ran out, no reachable passive raised the score, or finalize had no time
    for a spend (a short run or a retry)."""
    if not spend_points_on():
        return None
    try:
        left = int(search.tree.points_left())
    except Exception:  # (a reading error isn't a delivery's business here: no row rather than a failed finalize)
        return None
    if left <= 0:
        return None
    why = {"time": "time ran out while finalize was spending them",
           "no gain": "no passive within reach raised the score when finalize tried to spend them"}.get(
        getattr(search, "points_stop", None), "finalize had no time left to spend them")
    return unfinished.note(search, "passive tree", "the main tree", detail=(
        f"{left} passive point{'s' if left != 1 else ''} unspent: {why}; allocate them in game, or Continue"))


# (FINALIZE1) the same for unreserved Spirit (both bt3 results above: Spirit 200, 200 unreserved, no persistent skill):
# the persistent step comes after the tree in the line's pass (Search.blocks), so a pass that never gets past
# 'ascendancy' never tries one. What the point spend leaves of its window goes to Gems.optimize_persistent; Spirit still
# unreserved (over the request's spare Spirit floor) is a "Not finished" row when that try was cut or never ran
# (spent_spirit_row). The pass's phases before 'persistent', in Search.blocks' order (a test checks it)
BEFORE_PERSISTENT = ("gear", "ascendancy", "supports", "tree rebuild", "tree", "attributes", "jewels", "conditions",
                     "press rates", "condition sources")


def _spare_spirit(search: "Search") -> tuple[float, float]:
    """(FINALIZE1) (unreserved Spirit, the request's spare Spirit floor)."""
    floors = getattr(getattr(getattr(search.gems, "ctx", None), "request", None), "floors", None)
    return number(search.build.stats.get("SpiritUnreserved")), max(0.0, number(getattr(floors, "spare_spirit", 0) or 0))


LEFTOVER_GRACE = 2.0  # (FINALIZE1: the hard stop's slack past a leftover step's window, as Search.run's grace)
SPIRIT_ROUNDS = 6  # (Gems.optimize_persistent's own rounds)


def blind_spot_index_ready() -> bool:
    """(FINALIZE3) The coverage audit's index (coverage._build_index, cached per worker) is built already, so
    build_blind_spots costs little."""
    from builder.ledger import coverage

    return coverage._build_index.cache_info().currsize > 0


class FinalizeClock:
    """(FINALIZE3; F41, the manager's ruling 11 Dec 10:27 (a)) finalize_task's hard end (run.finalize_hard_seconds: the
    user's time + grace, as seconds left at dispatch; None: no hard end). Its untimed steps ask `past()` before they
    start, and the timed ones end by `clamp(their own end)`; a step cut by it is recorded with `cut` (a "Not finished"
    row on the build and a trace row), so partial beats empty and nothing is dropped unsaid. Overcount guards (the finish
    passes, the budget guards, the reload check) are never skipped: past the end they run their least form and say so."""

    STEP = "finalize"

    def __init__(self, hard_end: float | None) -> None:
        self.end = None if hard_end is None else clock.now() + max(0.0, hard_end)
        self.cuts: list[str] = []

    def past(self, ahead: float = 0.0) -> bool:
        """Past the hard end, or (FINALIZE6) within `ahead` seconds of it."""
        return self.end is not None and clock.now() + max(0.0, ahead) > self.end

    def before(self, owe: float) -> float:
        """(FINALIZE6) The hard end less `owe` seconds (inf: no hard end)."""
        return float("inf") if self.end is None else self.end - max(0.0, owe)

    def clamp(self, end: float) -> float:
        return end if self.end is None else min(end, self.end)

    def cut(self, build: Any, part: str, detail: str, trace: list | None = None) -> None:
        self.cuts.append(part)
        unfinished.note(build, self.STEP, part, detail=detail)
        if trace is not None:
            trace.append([f"{part}{CUT_ROW}", round(getattr(build, "score", 0.0), 4)])


# (PERF191 row 3; THE USER: "a run delivers what it promised, on time, and a partial result beats an empty one") THE
# TIME PROMISE. FinalizeClock's rule above runs every overcount guard past the hard end in its least form, and on THE
# USER's build (PERF190: finalize ~708-785 s on a 300 s hard end; PERF191's POE2T36110 on t188: 906.7 s) that least
# form is minutes long: one finish pass (358 s) and the play guide (75 s) start after the end. With the promise on,
# finalize keeps two MARKS: the handed build, weighed ("weighed"), and the finished passes' state. No pre-finish mark
# past the handed build: POE2T36116's pre-fill state read 9% more DPS than the finish pass then did, so a
# state the finish hasn't passed can read ~9% high on this build; the handed build is the floor THE USER's rule names
# ("never a worse state than its input"). Once the clock passes the hard end less the export after it (owed(light,
# "finish pass")), the step running is stopped (the build's persistent promise stop: every evaluation raises) and every
# step after it is skipped, each with a "Not finished" row "the finish ran out of time: <step> not done". The state
# delivered is the finished passes' state when they ended, else the handed build as finalize weighed it; then the
# per-apply cycle probe (FIXUP13's finish_cycle_probe) delivers the lowest phase of an alternating build. What is NOT
# guarded on the handed build: the finish pass's readings and choices made again on it (it is the search's reading,
# weighed), which its Not finished row says. OFF by default, FOR THE MANAGER'S RULING (POE2_FINALIZE_PROMISE=1: on).
PROMISE = os.environ.get("POE2_FINALIZE_PROMISE", "0") == "1"
# (PERF191 row 3) seconds past the hard end the promise still lets run before it stops (0: none). FOR THE MANAGER'S
# RULING with the default: run1fixed's finalize (POE2T36112) ends 93 s past its hard end with its finish passes at rest
# (134.7 s of them), so with no grace the promise there delivers the handed build (score 0.27 under the finished
# one); a private build (POE2T36110) runs 607 s past, which no small grace covers. A time budget, not a game rate.
PROMISE_GRACE = float(os.environ.get("POE2_FINALIZE_PROMISE_GRACE", "0") or 0.0)
PROMISE_FINISHED = "finished"  # (the mark finish_to_rest's state takes: it outranks every pre-finish mark)
# (PERF192 row 5) with the press rates chosen first (press_first_on), one more mark: the state after finalize's own play
# choices, press rates and exact weighing, before the fills and the finish pass. Taken when it scores above the handed
# build. PERF191 left it out because a pre-finish state can read above what the finish then reads; its number is
# labelled as one the finishing pass did not run on, as the handed build's is.
PROMISE_PRESSED = "press rates chosen and weighed"
# (the same choices before that weighing: the part-time effects at the last weighing's ratios, follow_uptimes; it stands only
# until an exact mark comes, whatever each reads)
PROMISE_PLAYED = "play choices and press rates made, not weighed again yet"
PROMISE_SEARCH_FIELDS = ("uptime_rows", "uptime_cache", "uptime_floor", "uptime_groups", "play_notes", "press_rows",
                         "_weigh_last")


class FinalizePromise:
    """(PERF191 row 3, PROMISE's note) finalize's marks and its stop past the hard end. Inert when PROMISE is off, with no
    hard end, or on a stand-in build without snapshots: run() then just calls."""

    def __init__(self, search: "Search", hard: FinalizeClock, owe: float = 0.0, trace: list | None = None) -> None:
        build = search.build
        self.search, self.trace = search, trace
        self.on = (PROMISE and hard.end is not None and callable(getattr(build, "snapshot", None))
                   and hasattr(build, "promise_end"))
        self.end = hard.before(owe) + max(0.0, PROMISE_GRACE) if self.on else float("inf")
        self.best: dict | None = None  # {"label", "score", "dps", "state", "exact"}
        self.weighed: dict | None = None  # (PERF192: the best exact mark, what a later exact one is compared with)
        self.fired: str | None = None  # (the step the promise stopped or first skipped)
        self.skipped: list[str] = []

    def _save(self) -> dict:
        search, build = self.search, self.search.build
        gems = getattr(search, "gems", None)
        out = {"snap": build.snapshot(), "fields": {}}
        if callable(getattr(gems, "owner_state", None)):
            out["conditions"] = gems.owner_state(getattr(search, "conditions", None))
            out["assumptions"] = gems.owner_state(getattr(search, "assumptions", None))
        for name in PROMISE_SEARCH_FIELDS:
            if hasattr(search, name):
                try:
                    out["fields"][name] = copy.deepcopy(getattr(search, name))
                except Exception:  # noqa: BLE001 (a field that can't be copied stays as it is)
                    pass
        return out

    def _put(self, state: dict) -> None:
        search = self.search
        gems = getattr(search, "gems", None)
        if "conditions" in state and callable(getattr(gems, "put_incumbent", None)):
            gems.put_incumbent(state)
        else:
            search.build.restore(state["snap"])
        for name, value in state["fields"].items():
            setattr(search, name, copy.deepcopy(value))

    def mark(self, label: str, exact: bool = True) -> None:
        """Keep the state as it stands as a candidate: the finished passes' state always; a pre-finish weighed state when
        it scores at least the best pre-finish one (ties to the later). (PERF192) `exact` False: a state whose part-time
        effects are at the last weighing's ratios; the next exact mark is never compared with its reading."""
        if not self.on or self.fired is not None:
            return
        build = self.search.build
        score = getattr(build, "score", 0.0)
        best = self.weighed if exact and self.best is not None and not self.best["exact"] else self.best
        if label != PROMISE_FINISHED and best is not None and (best["label"] == PROMISE_FINISHED
                                                               or score < best["score"] - EPSILON):
            self.best = best
            return
        self.best = {"label": label, "score": score, "dps": build.objective.dps(build.stats), "state": self._save(),
                     "exact": exact}
        if exact:
            self.weighed = self.best

    def due(self) -> bool:
        return self.on and (self.fired is not None or clock.now() > self.end)

    def go(self, name: str) -> bool:
        """Whether step `name` may start: False (and its row; the first one delivers the best mark) once the promise is
        due. Always True with the promise off."""
        if self.due():
            self._skip(name)
            return False
        return True

    @contextlib.contextmanager
    def stop(self, name: str):
        """The step's body under the promise stop: an OutOfTime past the promise's end is caught here and the best mark
        delivered; a body that returns past the end is put back the same way (the state past the end is unguarded)."""
        if not self.on:
            yield
            return
        build = self.search.build
        build.promise_end = self.end
        try:
            yield
        except OutOfTime:
            build.promise_end = None
            if clock.now() <= self.end:
                raise  # (another stop's: not the promise's)
            self._skip(name)
            return
        finally:
            build.promise_end = None
        if clock.now() > self.end:
            self._skip(name)

    def run(self, name: str, fn, default: Any = None) -> Any:
        """fn() under the promise (go + stop): `default` when skipped or stopped."""
        out = default
        if self.go(name):
            with self.stop(name):
                out = fn()
            if self.fired is not None and name in self.skipped:
                return default
        return out

    def _skip(self, name: str) -> None:
        build = self.search.build
        first = self.fired is None
        if first:
            self.fired = name
            self._deliver(name)
        if name not in self.skipped:
            self.skipped.append(name)
            unfinished.note(build, "finalize", f"the finish ran out of time: {name} not done", detail=(
                f"the run's time limit came {'during' if first else 'before'} {name}, so it was not done; the time "
                "promise (PERF191) delivered the best state finalize had weighed instead of running past the limit"))

    def _deliver(self, name: str) -> None:
        search, build, best = self.search, self.search.build, self.best
        finished = best is not None and best["label"] == PROMISE_FINISHED
        probe = None
        if best is not None:
            self._put(best["state"])
            probe = finish_cycle_probe(search)
        if not finished:  # (the finish never ran on it: its readings as the finish would say them)
            search.finish_passes = max(1, int(getattr(search, "finish_passes", 1) or 1))
            search.finish_at_rest = False
            search.finish_readings = [] if best is None else [best["dps"]]
            search.finish_cut, search.finish_note = True, None
            search.finish_cycle_note = finish_cycle_note(probe)
        if best is None:
            return  # (no mark yet: the state stands, as with the promise off)
        note = (f"the finish ran out of time at {name}: delivered the state {'weighed' if best['exact'] else 'kept'} at "
                f"'{best['label']}' (DPS "
                f"{best['dps']:,.0f}" + (f", {number(build.objective.dps(build.stats)):,.0f} after the per-apply cycle "
                                         "probe" if probe and probe['found'] != 'rest' else "") + ")"
                + ("" if finished else "; the finishing pass (its choices made again on this state) did not run, so "
                   "the number is the search's reading of it, " + ("weighed" if best["exact"] else "its part-time effects at "
                   "the last weighing's ratios") + ", not a finished one"))
        unfinished.note(build, "finalize", "the finish ran out of time", detail=note)
        if self.trace is not None:
            self.trace.append([note, round(getattr(build, "score", 0.0), 4)])


def _bounded(search: "Search", deadline: float, phase: str, fn, *args) -> bool | None:
    """(FINALIZE1) search.step(phase, fn, *args) under the build's hard stop at `deadline` + LEFTOVER_GRACE (POE2T20701:
    the persistent step, which watches its deadline only between rounds, took 57.6 s of a ~9 s window). A cut puts the
    build back as it was before the call and returns None; else the step's gain (True / False)."""
    build = search.build
    snap, stopped = build.snapshot(), getattr(build, "stopped", False)
    build.stop_at = deadline + LEFTOVER_GRACE
    try:
        return search.step(phase, fn, *args)
    except OutOfTime:
        build.restore(snap)
        return None
    finally:
        # (the stop fired only for this step: finalize's later steps keep their rescore trials, Build.stopped)
        build.stop_at, build.stopped = None, stopped


# (SEARCHB49; POE2T37298 / 37390, THE USER's Ice Shot request: 110 Spirit unspent) Spare Spirit costs nothing but the time to try: the step
# gets the time of SPIRIT_TRIALS real trials of this build (state.trial_price: 20 s there, in a window of 28) and SPIRIT_WHATIFS for
# its what-ifs, from what the finish has over its required steps. Where not even one trial fits, it starts none and says so
SPIRIT_TRIALS = 2.4  # (LOW, a search-effort setting: two trials, and the slack state.tries_end keeps)
SPIRIT_WHATIFS = 3.0


def spend_spirit_round(search: "Search", seconds: float, trace: list, room: float = 0.0) -> float:
    """(FINALIZE1) Unreserved Spirit over the spare floor: the persistent step (Gems.persistent_round, as
    Gems.optimize_persistent runs it, each round kept as it ends) within `seconds`, under the hard stop (_bounded). Sets
    search.spirit_stop: "time" (cut), "no gain" (it ran to its end) or "spent" (nothing to spend). `room`: the seconds it may take in
    all where `seconds` is too short for SPIRIT_TRIALS. Returns what it took past `seconds`."""
    from builder.pob.pool import Cancelled

    unreserved, floor = _spare_spirit(search)
    if unreserved <= floor:
        search.spirit_stop = "spent"
        return 0.0
    given, price = seconds, trial_price(search.build)
    seconds = max(seconds, min(SPIRIT_TRIALS * price + SPIRIT_WHATIFS, room))
    if seconds <= 1.0:
        return 0.0
    if price > seconds:
        search.spirit_stop = "time"
        trace.append([f"unspent spirit ({unreserved:.0f} unreserved; one trial takes {price:.0f} s here, it had {seconds:.0f} s: none started)",
                      round(search.build.score, 4)])
        return 0.0
    started = clock.now()
    deadline = started + seconds
    search.spirit_stop = "no gain"
    try:
        search.weigh_uptimes()
        for _ in range(SPIRIT_ROUNDS):
            if deadline - clock.now() <= 1.0:
                search.spirit_stop = "time"
                break
            # (SEARCHB49: no further try that leaves no time to put in what it found)
            gained = _bounded(search, deadline, "unspent spirit", search.gems.persistent_round, tries_end(search.build, deadline))
            if gained is None:
                search.spirit_stop = "time"
                break
            if not gained:
                if getattr(search.gems, "spirit_unpaid", False):
                    search.spirit_stop = "time"
                break
            search.weigh_uptimes()
    except Cancelled:
        search.spirit_stop = "time"
    trace.append([f"unspent spirit ({unreserved:.0f} -> {_spare_spirit(search)[0]:.0f} unreserved"
                  + (f"; a trial takes {trial_price(search.build):.0f} s here, stopped by the time" if search.spirit_stop == "time" else "") + ")",
                  round(search.build.score, 4)])
    return max(0.0, clock.now() - started - max(0.0, given))


def spent_spirit_row(search: "Search", line_resume: str | None) -> dict | None:
    """(FINALIZE1) The "Not finished" row for Spirit left unreserved over the spare floor when finalize's persistent try
    was cut, or never ran while the line's last pass stopped before its persistent step (`line_resume`). None otherwise
    (the try ran to its end: no persistent skill raised the score) or with the switch off."""
    if not spend_points_on():
        return None
    try:
        unreserved, floor = _spare_spirit(search)
    except Exception:
        return None
    stop = getattr(search, "spirit_stop", None)
    if unreserved <= floor or stop in ("spent", "no gain"):
        return None
    if stop is None and line_resume not in BEFORE_PERSISTENT + ("mana first",):  # (SEARCHB35: inserted after "gear")
        return None
    why = ("time ran out while finalize was trying persistent skills in it" if stop == "time" else
           "the search's last pass stopped before its persistent-skills step and finalize had no time to try them")
    return unfinished.note(search, "spirit", "persistent skills", detail=(
        f"{unreserved:,.0f} Spirit unreserved" + (f" (past the {floor:,.0f} you asked to keep spare)" if floor else "")
        + f": {why}; Continue can try them"))


def empty_jewel_sockets(search: "Search") -> list[int]:
    """(FINALIZE1) The allocated tree jewel sockets (Jewels.sockets: the tree's, an ascendancy notable's, Sinister ones)
    holding no jewel."""
    jewels = search.jewels
    return [s for s in jewels.sockets() if search.build.equipped.get(jewels.slot(s)) is None]


def spend_jewels_round(search: "Search", seconds: float, trace: list) -> None:
    """(FINALIZE1; THE USER 24 Nov: "a jewel with 2 mods is better than an empty jewel slot") each allocated jewel socket
    left empty (a socket the tree crossed on a path, or one a pass that stopped early never reached) gets Jewels.fill
    within `seconds` (a rare built for it, or a unique; kept only on a real gain, Jewels.fill's own rule). Sets
    search.jewels_stop: "time" (cut) or "no gain" (every empty socket tried)."""
    from builder.pob.pool import Cancelled

    empty = empty_jewel_sockets(search)
    if not empty:
        search.jewels_stop = "spent"
        return
    if seconds <= 1.0:
        return
    deadline, filled = clock.now() + seconds, 0
    search.jewels_stop = "no gain"
    try:
        for socket in empty:
            if deadline - clock.now() <= 1.0:
                search.jewels_stop = "time"
                break
            gained = _bounded(search, deadline, "empty jewel sockets", search.jewels.fill, socket, deadline, False)
            if gained is None:
                search.jewels_stop = "time"
                break
            if gained:
                filled += 1
                search.weigh_uptimes()
    except Cancelled:
        search.jewels_stop = "time"
    trace.append([f"empty jewel sockets ({filled} of {len(empty)} filled)", round(search.build.score, 4)])


def seed_lists(search: "Search", hard: "FinalizeClock", owe: float, assumptions: list, trace: list) -> list[dict]:
    """(SEEDS1 part D) The best seeds of each Timeless jewel for the finished build (SeedSearch.lists). The worn one's list is made whatever
    the time, for at most SEED_LIST_SECONDS: which seeds to look for is what such a build needs, and the finish runs to its end nearly
    always (POE2T39903: 160 s past it, this list cut). The other jewel's only while there is time, for as long again."""
    from builder.pob.pool import Cancelled

    build, seeds, found, ended = search.build, search.jewels.seeds(), [], None
    worn, by = bool(seeds.held()), hard.before(owe + seeds.listing(SEED_LIST_SECONDS))
    if not worn and clock.now() > by:
        return []
    try:
        most = SEED_LIST_SECONDS * (2 if worn and clock.now() <= by else 1)
        ended = _bounded(search, clock.now() + most, "the best seeds", lambda: search.jewels.seed_lists(by, found))
    except Cancelled:
        pass
    except Exception as error:  # noqa: BLE001 (a list beside the build: its failure is said, the build stands)
        assumptions.append({"label": "The best seeds for the Timeless jewel", "value": "not made", "confidence": "HIGH",
                            "basis": f"making the list failed: {error}"[:300]})
        return found
    if found:
        trace.append(["seed lists", round(build.score, 4)])
    left = [o.name for o in seeds.options().values() if o.name not in {x["jewel"] for x in found}]
    if worn and left and (ended is None or clock.now() > by):
        hard.cut(build, "the best seeds", f"no time was left to list the best {' and '.join(left)} seeds for this build", trace)
    return found


def last_seed(search: "Search", end: float, trace: list) -> None:
    """(SEEDS1 part D) A Timeless jewel's seed suits one tree, and the finish has changed the tree: the best seed for it once more, where
    the search over seeds runs and the worn jewel's seed is free to choose."""
    from builder.pob.pool import Cancelled

    jewels = search.jewels
    if not jewels.by_seed or not jewels.seeds().held():
        return
    end = min(clock.now() + SEED_LIST_SECONDS, end)
    try:
        better = _bounded(search, end, "last seed", jewels.seeds().reseed, jewels.seeds().choices(), end, search.weigh_uptimes)
    except Cancelled:
        return
    trace.append([f"last seed ({'another one' if better else 'the same'})", round(search.build.score, 4)])


def finalize_sweep_end(deadline: float, hard: "FinalizeClock", tail: float) -> float | None:
    """(SEARCHB48, FINALIZE_SWEEP_MAX's note) When finalize's support sweep is stopped; None: never (no hard end, or off)."""
    if FINALIZE_SWEEP_MAX <= 0 or hard.end is None:
        return None
    now = clock.now()
    return max(now + FINALIZE_SWEEP_MIN, min(max(deadline, now + FINALIZE_SWEEP_MAX), hard.before(tail)))


# (SEARCHB48 row 4) THE FINISH BUILDS THE BARE GEAR FIRST. A short run's best build can reach the finish with no real item on:
# THE USER's Ice Shot request on 3 engines (POE2T37275) handed over 10 slots of plain white bases, the finish spent 225 s of
# its 449 on one support sweep (+0.25 score), its gear came last, past the time limit, and the delivered build wore 10 items
# without one modifier, 6 requirements missed. THE USER, 14 Dec: "it's still using white items as legitimate options". So the
# slots that are empty or white when the finish starts get one quick rare each (coarse_fill.quick_gear: put on only when it
# reads no worse and breaks no game limit) before Spirit, jewels and the support sweep; the later steps improve on them. The
# time is the finish's own, never the tail's: at most BARE_GEAR_SECONDS a slot, inside what the hard end leaves once the
# required last steps are paid. A build whose gear is all real: no call, no change. POE2_SEARCH_FINISH_BARE_GEAR=0: as before.
FINISH_BARE_GEAR = os.environ.get("POE2_SEARCH_FINISH_BARE_GEAR", "1") != "0"
# (SEARCHB49; POE2T37390) The rares go on by what-if alone, so the build was handed on unsettled, and the next step's first real trials were
# all credited with the settle itself: three persistent skills, "+0.50 to +0.59" each on the Ice Shot build. It settles once here, and
# what follows is compared with a settled build. POE2_SEARCH_BARE_GEAR_SETTLED=0: as before
BARE_GEAR_SETTLED = os.environ.get("POE2_SEARCH_BARE_GEAR_SETTLED", "1") != "0"
# (SEARCHB50; POE2T37623, a Fireball request on a busy PC) 9 slots had no real item and the reserve for the last steps was longer than
# the whole finish, so this step got "no time for them here". Points, Spirit, supports and ascendancy were then chosen for 200 s on
# a build without gear, the fillers did the same slots past the time limit in 122 s, and the build missed every resistance. A slot
# without an item is the first thing to put right: it always gets its BARE_GEAR_SECONDS. POE2_SEARCH_BARE_GEAR_ALWAYS=0: as before
BARE_GEAR_ALWAYS = os.environ.get("POE2_SEARCH_BARE_GEAR_ALWAYS", "1") != "0"
BARE_GEAR_SECONDS = 6.0  # (LOW, a search-effort setting: quick_gear's 4 s to build a rare, and its what-if)


def last_look_step(search: "Search", half: str, hard: "FinalizeClock", owe: float, trace: list) -> None:
    """(SEARCHB50 rows 12 and 13: last_look's note) One half of the last look, "supports" or "passives", in its window: its own
    seconds inside what the hard end leaves once `owe` (the required steps after it) is paid, and never under last_look.LEAST."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import last_look

    if not last_look.on():
        return
    build, started = search.build, clock.now()
    most = last_look.SUPPORT_SECONDS if half == "supports" else last_look.TREE_SECONDS
    least = last_look.LEAST if half == "supports" else last_look.TREE_LEAST
    if turn_plan.on():  # (U330 A: none of its own past the hard end; the steps for what is empty run below)
        least = turn_plan.late_window(least, False)
    end = started + max(least, min(most, hard.before(owe) - started))
    snap, cut = build.snapshot(), False
    try:
        if half == "supports":
            bare_supports_round(search, trace, last=True)  # (SEARCHB51, A67-586: a skill still without one)
            if end <= started:  # (U330 A)
                return
            _, cut = kept_stop(search, end + LIGHT_GRACE, "last look: supports", last_look.main_supports, search, end)
            text = last_look.told_supports(getattr(search, "last_look_supports", None))
        else:
            gained: Any = end > started  # (U330 A: else only what is still open)
            if not gained and search.tree.points_left() <= 0:
                return
            while gained and not cut:
                gained, cut = kept_stop(search, end + LIGHT_GRACE, "last look: passives", last_look.dead_passives, search, end)
            text = last_look.told(getattr(search, "last_look_rows", None) or [], cut)
            if search.tree.points_left() > 0:  # (SEARCHB51, A67-587: whatever left them open)
                fill_end = clock.now() + min(QUICK_FILL_CAP, max(last_look.ROUND_SECONDS, 3 * last_look.quick_seconds(search.tree)))
                if getattr(search, "tree_pass_undone", False):  # (A67-639: the guard may have left them open on purpose)
                    search.weigh_uptimes()  # (guarded_quick_fill compares weighed scores)
                    guarded_quick_fill(search, fill_end, trace)
                else:
                    quick_fill_round(search, fill_end, trace)
    except Cancelled:  # (SEARCHB51: a Stop inside a trial leaves no half-tried build)
        if build.score < snap["score"] - EPSILON:
            quiet_build(build, lambda: build.restore(snap))
        return
    except PobError as error:  # (one refused trial never costs the finish)
        build.restore(snap)
        text = f"last look, {half} (stopped: {type(error).__name__}; the build as it was)"
    trace.append([text + (" (cut at its window)" if cut else ""), round(build.score, 4)])


def gap_step(search: "Search", hard: "FinalizeClock", owe: float, trace: list) -> bool:
    """(U306, gap.py's note) A build a little short of what the request asks trades one line of a rare for the missing stat, in the
    step's own seconds inside what the hard end leaves once `owe` is paid, never under gap.LEAST. True if the build changed."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import gap

    try:
        if not gap.ON or gap.wanted(search.gear) is None:
            return False
    except (AttributeError, KeyError, TypeError):  # (a stand-in search)
        return False
    build, started = search.build, clock.now()
    short = [label for label, _, kind in build.objective.deficits(build.stats) if kind is False]
    end = started + max(gap.LEAST, min(gap.SECONDS, hard.before(owe) - started))
    snap, rows = build.snapshot(), []
    try:
        _, cut = kept_stop(search, end + LIGHT_GRACE, "close the gap", lambda: rows.extend(gap.close(search.gear, end)) or bool(rows))
        changed = build.score > snap["score"] + EPSILON
        if changed:
            search.weigh_uptimes()
    except Cancelled:  # (a Stop inside a trial leaves no half-tried build)
        if build.score < snap["score"] - EPSILON:
            quiet_build(build, lambda: build.restore(snap))
        return False
    except PobError as error:  # (one refused trial never costs the finish)
        build.restore(snap)
        trace.append([f"close the gap (stopped: {type(error).__name__}; the build as it was)", round(build.score, 4)])
        return False
    still = [label for label, _, kind in build.objective.deficits(build.stats) if kind is False]
    trace.append([f"close the gap: {gap.told(rows if changed else [], short, still)}" + (" (cut at its window)" if cut else ""),
                  round(build.score, 4)])
    return changed


# (SEARCHB50; POE2T37639, a Fireball request) The empty gear slots took the support sweep's time, the open sockets' step then refused 23
# real trials as too dear, and the main skill went out with no support at all. So where that sweep didn't run or was cut and the main
# group has open sockets, they get one ranking and its best set at once (Gems.first_fill). POE2_SEARCH_BARE_SUPPORTS=0: as before
BARE_SUPPORTS = os.environ.get("POE2_SEARCH_BARE_SUPPORTS", "1") != "0"
BARE_SUPPORT_SECONDS = 20.0  # (LOW, a time budget: a ranking of 48 supports takes 1 to 5 s, a set put in and settled 3 to 8 s)


def bare_supports_round(search: "Search", trace: list, last: bool = False, swept: bool = False) -> bool:
    """(BARE_SUPPORTS' note) True if a set of supports stayed.

    (SEARCHB51, A67-586) A skill that holds NO support: its first set is put in and settled whatever the time (in POE2T37644 the window's
    stop threw it away while it settled, and the skill went out with five open sockets), and at the last look (`last`) all three sizes
    are. So it goes out without a support where no free support's what-if gains (of those it had time to rank, the likeliest first), or
    where the best set, the best two and the best one were each put in and read lower. `last`, `swept` (the support sweep ran to its end): for such a skill alone."""
    gems, build = search.gems, search.build
    if not BARE_SUPPORTS:
        return False
    try:
        group = gems.supports_group(build.groups(), False)
        if group is None or not group["enabled"] or gems.socket_use(group, False)[2] <= 0:
            return False
        bare = not any(g.get("support") for g in group["gems"])
    except (AttributeError, KeyError, TypeError):  # (a stand-in search without groups)
        return False
    if (last or swept) and not bare:
        return False
    started = clock.now()
    end = started + BARE_SUPPORT_SECONDS
    if bare:
        with unstopped(build):
            gained, cut = search.step("bare supports", gems.first_fill, end, 3 if last else 1), False
    else:
        gained, cut = kept_stop(search, end + LEFTOVER_GRACE, "bare supports", gems.first_fill, end)
    group = gems.supports_group(build.groups(), False)
    left = gems.socket_use(group, False)[2] if group is not None else 0
    names = [g["name"] for g in (group or {}).get("gems") or [] if not g.get("support")]
    trace.append([f"bare supports ({names[0] if names else 'the main skill'}, {left} socket(s) still open, {clock.now() - started:.0f} s"
                  + (", cut at its window)" if cut else ")"), round(build.score, 4)])
    return bool(gained)


def bare_gear_round(search: "Search", room: float, trace: list) -> float:
    """(SEARCHB48) One quick rare for each gear slot that is empty or holds a white item, within `room` seconds. Returns the
    seconds it took (0.0: nothing bare, the switch off, or no room)."""
    from builder.pob.pool import Cancelled

    if not FINISH_BARE_GEAR:
        return 0.0
    try:
        bare = coarse_fill.open_gear(search)
    except Exception:  # (a stand-in search without gear)
        return 0.0
    if not bare:
        return 0.0
    least = BARE_GEAR_SECONDS * len(bare) if BARE_GEAR_ALWAYS else 0.0
    if room < max(least, BARE_GEAR_SECONDS):
        if not least:
            trace.append([f"bare gear ({len(bare)} slot(s) with no real item: no time for them here)", round(search.build.score, 4)])
            return 0.0
        given, room = max(0.0, room), least
    else:
        given = math.inf
    started, filled = clock.now(), []
    end = started + min(room, BARE_GEAR_SECONDS * len(bare))

    def fill() -> bool:
        filled.extend(coarse_fill.quick_gear(search, end, bare))
        return bool(filled)

    try:
        kept_stop(search, end + LEFTOVER_GRACE, "bare gear", fill)
        if filled and BARE_GEAR_SETTLED:
            kept_stop(search, max(end, started + room) + LEFTOVER_GRACE, "bare gear", search.settle)
        search.weigh_uptimes()
    except Cancelled:
        pass
    left = len(coarse_fill.open_gear(search))
    took = clock.now() - started
    trace.append([f"bare gear ({len(bare)} slot(s) with no real item -> {left}, {took:.0f} s)", round(search.build.score, 4)])
    return min(took, given)  # (the windows after it move by the time there was for it; the rest comes out of theirs)


def spent_jewels_row(search: "Search") -> dict | None:
    """(FINALIZE1) The "Not finished" row for allocated jewel sockets still empty at delivery (None: none, or the switch
    off), with why: the fill's time ran out, finalize had no time to try them, or no jewel within the budget raised the
    score."""
    if not spend_points_on():
        return None
    try:
        empty = empty_jewel_sockets(search)
    except Exception:
        return None
    if not empty:
        return None
    why = {"time": "time ran out while finalize was filling them",
           "no gain": "no jewel the search built or priced within the budget raised the score in them"}.get(
        getattr(search, "jewels_stop", None), "finalize had no time left to fill them")
    n = len(empty)
    return unfinished.note(search, "jewels", "empty jewel sockets", detail=(
        f"{n} allocated jewel socket{'s' if n != 1 else ''} empty: {why}; Continue can try them again"
        ))


# (SEARCHB41 row 1; the manager 20 Dec: "finalize never delivers a build below a requirement it was handed meeting")
# POE2T35494 (run1fixed seed 2, quick coarse ON): finalize was handed Dex to spare and delivered it 15 short, Sandblast
# unusable; its gear step swapped the Body Armour's "+32 to Dexterity" for "+60 to Spirit" (timing "gear" +4.85). The
# score weighs an attribute shortfall like any other, and Search.run's feasible_first keeps only the TOTAL shortfall
# from growing, so with the build already short elsewhere (every arm: Chaos res) one game limit could be traded for
# another. Now each Search.step in finalize that leaves the build short of a game limit the handed build met is undone
# (Search.held_short). The limits: the game's own (objective._deficits' hard ones by label): attribute requirements and
# Spirit. POE2_FINALIZE_HELD_LIMITS=0: before.
HELD_LIMITS = os.environ.get("POE2_FINALIZE_HELD_LIMITS", "1") != "0"
HELD_LABELS = ("Str requirement", "Dex requirement", "Int requirement", "Spirit")


def ascendancy_trade(tree, before: set[int], after: set[int]) -> str:
    """(MISSING11 for AUDIT112's A67-645) Which ascendancy passives a pasted build got and gave up for the required ones, in
    words; "" with none changed."""
    def names(ids) -> str:
        held = [tree.ctx.nodes[i] for i in sorted(ids) if tree.ctx.nodes.get(i, {}).get("ascendancy")]
        return ", ".join(sorted({str(tree.ctx.node_as(n, tree.class_name, tree.ascendancy).get("name")) for n in held}))

    came, went = names(after - before), names(before - after)
    if not came and not went:
        return ""
    return ("for the required ascendancy passives: " + (f"took {came}" if came else "")
            + (("; " if came else "") + f"gave up {went}" if went else ""))


def one_part(search: Any) -> Any:
    """(UI10) The part a one-part run optimizes (request.focus), else None."""
    return getattr(getattr(getattr(search, "ctx", None), "request", None), "focus", None)


def held_parts(search: "Search") -> Any:
    """(UI10) The parts a one-part run's finish holds (focus.HeldParts), as they are now; None for any other run."""
    if (focus := one_part(search)) is None:
        return None
    from builder.search.focus import HeldParts

    return HeldParts(search, focus.model_dump(mode="json"))


def lost_sources(search: "Search", trace: list) -> None:
    """(OLD1, U300; AUDIT114's A67-689) A skill whose item the search replaced goes out before the finish begins, with a note."""
    if search.sourceless() and (gone := search.drop_sourceless(at_the_end=True)):
        search.settle()
        search.problems += gone
        trace.append([f"without a source ({len(gone)})", round(search.build.score, 4)])


@on_finish_clock
def finalize_task(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict, seconds: float,
                  regrow: float = 0.0, complement: float = 0.0, tree_pass: float = 0.0, spend: float = 0.0,
                  spend_fit: float | None = None, hard_end: float | None = None, tail: float = 0.0,
                  fill_cost: float = 0.0, opening: float = 0.0, light: dict | None = None,
                  fill: float = 0.0, score_only: bool = False) -> dict:
    """Switch to Full DPS, include damaging non-main groups in it, polish briefly, then export
    the build and reload the exported code to prove it reproduces the same numbers.

    (UI10, 22 Dec) `score_only`: what THIS build does (a run's starting build, web/start_check.py). The steps that settle its
    number (press rates, granted presses, uptimes, the final choices, the finish passes to rest) run in full, with no hard
    end; the ones that would make it another build (the fills, the trials of new gems and gear) and the explanations run as
    past the hard end, in their least form.

    (UI10, 22 Dec; the manager 03:25: "'Optimize this part only' must change only that part") The request of a one-part run
    (`request.focus`) leaves out every step that would improve the rest of the build (`whole` below), on both sides: the
    result and the build it started from. What stays: what settles the number, and what keeps the build legal, each change
    of another part noted with its reason (focus.HeldParts, "held_log")."""
    from builder.pob.pool import Cancelled

    use_cpu_clock(payload, engine)
    hard_end = 0.0 if score_only else hard_end
    hard = FinalizeClock(hard_end)  # (FINALIZE3, F41: the run's hard end; None from the run: no hard end)
    scoring = FinalizeClock(None) if score_only else hard  # (UI10: the clock of the steps that settle the number)
    started, wall = clock.now(), time.perf_counter()  # (SEARCH64: TimedTrace's zero, before the load)
    cpu_started = time.process_time()  # (FINALIZE11: the share of finalize's wall time this worker got the processor)
    polish_seconds, fill_seconds = finalize_windows(seconds, gems_module.FILL_SECONDS)  # (SEARCH65: FINALIZE_CLOCK)
    fill_seconds += max(0.0, float(fill or 0.0))  # (FINALIZE9: bt14, the main fill's planned extra, run.main_fill_extra_seconds)
    deadline = clock.now() + polish_seconds
    search = Search(engine, report, payload, skeleton, 1, full=True)
    # (MISSING6, U104) a balanced build's two sides: its polish stays beside the boss and is held to the true score
    halves = both_halves.begin(search, both_halves.BOSS, passes=False)
    search.distance_settles = DISTANCE_SETTLES  # (the finished build: its distance settled to rest)
    search.gems.choice_settles = DISTANCE_SETTLES  # (SEARCH49: and each stat-set option)
    search.weigh_reuse_on = True  # (PERF190 round 2 row 2: WEIGH_REUSE, finalize's repeated weighings of one state)
    search.choose_once_on = True  # (PERF190 round 3 row 1: CONDITIONS_CHOOSE_ONCE)
    search.weigh_plain = "floors" if quick_turn.plain_on() else False  # (U330: up to its "uptimes" step, which reads all anew)
    search.load(state)
    if halves is not None:
        halves.resume(state.get("halves"))
    if HELD_LIMITS:  # (SEARCHB41 row 1: the game limits the handed build meets; a finalize step never breaks one)
        try:
            short_now = {label for label, _, hard in search.build.objective.deficits(search.build.stats) if hard is True}
            search.held_limits = set(HELD_LABELS) - short_now
        except (AttributeError, TypeError):
            search.held_limits = set()
    line_resume = search.resume_step  # (FINALIZE1: where the line's last pass stopped, for spent_spirit_row)
    window = deadline  # (`spend`'s, once it begins)

    def hurry() -> None:
        """(UI10, 22 Dec) Stop was pressed during this finish: its hard end is now. The polish under way goes back to its
        last whole step (Build.stop_at, where it is armed), the improvement steps still to come are left out (their windows
        end now, as in a run stopped before its finish), and the required ones run in their least form, as past any hard
        end (the manager, 21 Dec 12:43: never without them)."""
        nonlocal deadline, window, regrow, tree_pass, spend
        now = clock.now()
        deadline, window = min(deadline, now), min(window, now)
        regrow = tree_pass = spend = 0.0
        if hard.end is not None:
            hard.end = min(hard.end, now)
        if getattr(search.build, "stop_at", None) is not None:
            search.build.stop_at = min(search.build.stop_at, now)

    with contextlib.suppress(AttributeError):  # (a stand-in's report)
        report.hurry = hurry
    search.resume_step, search.line_passes = None, 0  # (its polish starts a sweep pass, as before M1)
    turn_notes.close(search)  # (U330 F: the finish's own steps are no improving turns)
    search.tree_rebuilt = True  # (M2: no tree rebuild in finalize's short polish)
    build = search.build
    held = held_parts(search)  # (UI10: a one-part run's other parts; None: a whole build)
    whole = held is None
    if held:
        seconds = regrow = tree_pass = spend = complement = 0.0
    build.phase = "finalize"
    # The score after each finalize step (ln DPS-like), in the result: 2b75e's delivered build has come out 8-17% under
    # the best searching line in every gate run (2.60M -> 2.15M, POE2T650), and this tells a polish loss from a truer
    # number (Full DPS, exact uptimes)
    trace: list[list] = TimedTrace(build, started, wall)  # (SEARCH64: each entry with its work / wall seconds, evals)
    trace.append(["loaded", round(build.score, 4)])
    loaded_short = search.gems._shorts() if quick_turn.on() else {}  # (U330 B: misfits, below)
    lost_sources(search, trace)
    search.include_in_full_dps()
    # (FINALIZE5, A67-180: `tail`, `fill_cost`, `opening` are run.py's measured seconds, tail_costs; `light`: the
    # required steps' light forms' measured seconds, the manager 00:44)
    light = dict(light or {})
    seen: dict[str, float] = {}  # (PERF187 row 1: own_clock's readings of the finish pass's sub-steps, before the fills)
    search.light_support_seconds = light_support_window(light, tail)  # (FINALIZE12 round 3 (4))
    # (FINALIZE9: FINISH_CONFIRM) the steps before the finish leave it one pass (its slowest reading) and the confirm pass
    # (tail_costs.confirm_cost: the median); the finish's own look-ahead reads one pass
    one_pass = float(light.get("finish pass", 0.0) or 0.0)
    if FINISH_CONFIRM and one_pass:
        light["finish pass"] = one_pass + float(light.get("confirm pass", one_pass) or 0.0)
    grow_first = whole and spend_points_on() and tree_spend_first(search, spend, hard.end, tail, fill_cost, opening)
    if whole and QUICK_FILL and QUICK_FILL_FIRST and spend_points_on() and not grow_first:
        # (FINALIZE5: unspent passive points first, inside the hard end; the ruling 11 Dec 23:25)
        try:
            quick_fill_round(search, hard.clamp(clock.now() + QUICK_FILL_CAP), trace)
        except Cancelled:
            pass
    if usable_first_on() and usable_gems.fit(search):
        search.include_in_full_dps()
        trace.append(["usable gems, first", round(build.score, 4)])
    # The press rates on Full DPS (a pressed group's own damage counts now), then the groups again: one with no chosen
    # rate added nothing and stayed out
    # (PERF192 row 2: press_first_end's note; its end is the polish's own only with the switch off)
    if search.step("press rates", search.press_round, press_first_end(scoring, deadline, owed(light, "press rates")), None,
                   press_first_on()):
        search.include_in_full_dps()
    trace.append(["full dps", round(build.score, 4)])
    # A loaded state has no uptime weighting yet (objective.uptime_factor 1.0): 2b75e (POE2T653) loaded at 14.43 against
    # its searched 14.27, so the Full DPS supports sweep below ranked supports with every partial-uptime effect at full
    # uptime. Weigh them first; the polish's conditions rounds refresh them as before
    search.weigh_uptimes()
    trace.append(["weighed", round(build.score, 4)])
    if whole:
        quick_turn.misfits(search, trace, loaded_short)  # (U330 B; OFF)
    if halves is not None:
        halves.start()
        trace.append(["both halves read", round(build.score, 4)])
    # (PERF191 row 3, PROMISE: OFF by default) the handed build, weighed: the time promise's first mark
    promise = FinalizePromise(search, hard, owed(light, "finish pass"), trace)
    promise.mark("weighed")
    if whole and not score_only:  # (SQUIRE2: his gear, when no gear round of the run got to it; the polish keeps its own time)
        try:
            took: list[float | None] = []
            search.step("your Squire's gear", lambda: took.append(squire_gear.finish(search.gear, hard.clamp)))
            if took and took[0] is not None:
                deadline += took[0]
                trace.append([f"your Squire's gear ({took[0]:.0f} s)", round(build.score, 4)])
        except Cancelled:
            pass
    if whole and coarse_fill.on():  # (SEARCHB34: whatever the fine pass left open is filled before finalize's polish, its fine part)
        try:
            row = coarse_fill.coarse_pass(search, min(deadline, clock.now() + coarse_fill.FINAL_SHARE * polish_seconds),
                                          "finalize")
            trace.append([f"coarse fill ({row['seconds']:.0f} s; open before {row['before']}, after {row['after']})",
                          round(build.score, 4)])
            shed = coarse_fill.shed_side(search, min(deadline, clock.now() + coarse_fill.MIN_SHARE * polish_seconds))
            if shed:  # (POE2T33868: side supports that starved a cost-cut main come off)
                trace.append([f"coarse side supports off ({len(shed)} group(s))", round(build.score, 4)])
        except Cancelled:
            pass
    if whole and spend <= 0 and QUICK_FILL and not QUICK_FILL_FIRST and tree_pass <= 0 and spend_points_on():
        # (FINALIZE4: no window reserved (a retry, a run planned without it): the quick fill still spends the points)
        try:
            spend_points_round(search, 0.0, trace)
        except Cancelled:
            pass
    if spend > 0:  # (FINALIZE1: unspent passive points first, then unreserved Spirit with what is left of the window;
        window = clock.now() + spend  # the polish's deadline moved by the window: an unused part goes to the polish)
        try:
            spend_points_round(search, spend, trace, borrow=SPEND_POINTS_POLISH_SHARE * polish_seconds,
                               room=tree_spend_room(hard.end, tail, fill_cost),  # (FINALIZE5, A67-180)
                               closer_end=hard.end)
            # (SEARCHB48 row 4: the slots still bare get a real item first; the windows after it move by what it took, unless
            # Stop ended them meanwhile: `hurry`)
            planned = window
            took = bare_gear_round(search, tree_spend_room(hard.end, tail, fill_cost) - polish_seconds, trace)
            if window == planned:
                window += took
                deadline += took
            planned = window
            took = spend_spirit_round(search, window - clock.now(), trace, tree_spend_room(hard.end, tail, fill_cost) - polish_seconds)
            if window == planned:  # (SEARCHB49: what it took past its window, as the bare gear)
                window += took
                deadline += took
            spend_jewels_round(search, window - clock.now(), trace)
        except Cancelled:
            pass
        # (the polish gets only the part of the window that fit in the run's time, run.py's `spend_fit`: past it, an
        # overrun run's polish isn't lengthened; the points used it all the same)
        deadline += spend if spend_fit is None else min(spend, spend_fit)
    elif whole and not score_only:  # (no window reserved: the bare slots all the same; A67-643: not in a starting build)
        planned = deadline
        took = bare_gear_round(search, tree_spend_room(hard.end, tail, fill_cost) - polish_seconds, trace)
        if deadline == planned:
            deadline += took
    # The search's support shortlists were ranked on the main skill's DPS, which never counts a skill a support grants
    # (Deadly Resolve's slash): with them, finalize spent its polish on shortlist moves and its sweep came too late or
    # not at all. 2b75d, 8 Nov: the same build went 264,520 -> 575,512 on Close Combat II + Deadly Resolve when the
    # sweep ran (POE2T207) and stayed at 264,520 when it didn't (POE2T231-232). So supports are swept on Full DPS first.
    search.gems.shortlist = search.gems.meta_shortlist = None
    search.gems.granted_shortlists.clear()
    try:
        if not whole:
            raise Cancelled  # (UI10: a one-part run: no polish)
        search.conditions.choose_quests()
        swept = False
        if deadline - clock.now() >= FINALIZE_SWEEP_MIN:  # (a sweep isn't cut by the deadline: 12-25 s on gate 4)
            swept, before = True, build.snapshot()
            if halves is not None:  # (MISSING6, U104: a support that pays on the map isn't swept out for the boss's sake)
                halves.before_pass()
            sweep_end = finalize_sweep_end(deadline, hard, tail)
            if sweep_end is None:
                search.step("supports", search.gems.optimize_supports, deadline, 12, True)
            elif kept_stop(search, sweep_end, "supports", search.gems.optimize_supports, deadline, 12, True)[1]:
                swept = False
                trace.append([f"supports: stopped at its {FINALIZE_SWEEP_MAX:.0f} s or its window (what it found kept)",
                              round(build.score, 4)])
            if halves is not None:
                halves.home()
            # Never below where it started: the Full DPS sweep's kept moves ended 2-3% under it in four gate runs
            # (2b75b POE2T654/656/658/659: 13.2314 -> 13.2085, 13.0386 -> 13.0177, 13.2299 -> 13.2008, 13.3295 ->
            # 13.3112), and the polish didn't win it back in three
            if build.score < before["score"] - EPSILON:
                build.restore(before)  # (the snapshot carries the search's scoring state: Build.snapshot_state)
                trace.append(["supports restored", round(before["score"], 4)])
            trace.append(["supports", round(build.score, 4)])
        if not score_only:  # (A67-643)
            bare_supports_round(search, trace, swept=swept)
        search.run(deadline, escalate=False, feasible_first=True)
        coarse_fill.count_passes(search, getattr(search, "passes_done", 0))  # (SEARCHB34)
        trace.append(["polish", round(build.score, 4)])
        if undone := getattr(search, "held_undone", None):  # (SEARCHB41 row 1, HELD_LIMITS)
            trace.append(["steps undone for a game limit the handed build met: " + "; ".join(undone),
                          round(build.score, 4)])
    except Cancelled:
        pass
    if whole and LATE_SWEEP:  # (SEARCH42, OFF by default: the sweep-only steps once more on the finished build)
        try:
            search.weigh_uptimes()
            gained = search.late_sweep(clock.now() + min(LATE_SWEEP_SECONDS, seconds))
            trace.append(["late sweep" + (f" ({', '.join(gained)})" if gained else ""), round(build.score, 4)])
        except Cancelled:
            pass
    # (SEARCH40) a delivered build never keeps unspent ascendancy points: after the polish (whose passes may spend them),
    # before the final regrow (which then regrows on the spent allocation)
    try:
        if whole and not score_only and search.spend_ascendancy():  # (A67-655: a starting build stays as it was pasted)
            trace.append(["ascendancy points", round(build.score, 4)])
    except Cancelled:
        pass
    # (SEARCHB35, F42: tree.MANA_FIRST_REJUDGE's note) on the finished gear, the build without each "taken from Mana
    # before Life" passive, resolved, before the regrows (which then grow on what is kept); its own window
    # (MANA_FIRST_SECONDS, LOW), never past the run's hard end; no such passive: one allocatedNodes call
    if whole and tree_module.MANA_FIRST_REJUDGE:
        try:
            mana_rows = []
            search.step("mana first", lambda d: mana_rows.extend(search.tree.mana_first_rejudge(d)),
                        mana_first_end(hard, light, seconds))  # (PERF187: the required steps after it kept)
            if mana_rows:
                trace.append(["mana first " + ", ".join(f"{r['name']} {'dropped' if r['kept'] else 'kept'}"
                                                         for r in mana_rows), round(build.score, 4)])
        except (Cancelled, OutOfTime):
            pass
    # (SEARCH35; SEARCHB2's Tree.final_regrow, the manager's 17:48) the tree regrown on the finished gear, the floors
    # never given up: the uptimes weighed first (the floors' part-time deltas belong to the tree they were measured on:
    # SEARCHB1's regrow probe read every regrow short on Physical max hit without it), and after each variant. Its own
    # time (run.py FINAL_REGROW_SHARE, `regrow`), not finalize's polish
    regrow = search.jewels.final_round(regrow, trace) if whole else 0.0  # (JEWEL7, POE2_SEARCH_FINAL_JEWEL_ROUND: its share of `regrow`, OFF)
    regrow_rows: list[dict] = []
    from builder.search.run import FINAL_REGROW, joint_regrow_on

    joint = joint_regrow_on()
    share = regrow / max(1, int(joint) + int(FINAL_REGROW))  # (run.plan gives each regrow step that is on its time)
    # (SEARCH36; the manager's 11:50, SEARCHB3's joint move via SEARCHB4, its exact call) the tree and the gear regrown
    # together under the floors, just before the final regrow; OFF by default (POE2_SEARCH_JOINT_REGROW=1); its row has
    # final_regrow's keys and joins the same result list
    if joint and share > 0:
        try:
            search.weigh_uptimes()
            search.step("joint regrow", lambda d: regrow_rows.append(
                search.tree.joint_regrow(d, search.gear.gear_round, reweigh=search.weigh_uptimes)), clock.now() + share)
            trace.append(["joint regrow", round(build.score, 4)])
        except Cancelled:
            pass
    if FINAL_REGROW and share > 0:
        try:
            search.weigh_uptimes()
            regrow_rows += search.tree.final_regrow(clock.now() + share, reweigh=search.weigh_uptimes)
            trace.append(["final regrow", round(build.score, 4)])
        except Cancelled:
            pass
    if tree_pass > 0:  # (SEARCHT1: finalize's tree pass, FINALIZE_TREE_SHARE; after the regrows, on the finished gear)
        tree_pass_round(search, tree_pass, trace)
    if whole:
        last_seed(search, hard.before(owed(light, "gem levels")), trace)  # (SEEDS1: the tree stands now)
        polish_finished(search, seconds, trace)  # (SEARCHB10's hook: POE2_SEARCH_POLISH, OFF by default)
    # (SEARCH65 / GEM74: the finished build's gems at the highest payable level, RELEVEL_FINISH, before the fill;
    # FINALIZE4, A67-167: never cut by the hard end, RELEVEL_ALWAYS)
    if whole and not score_only:  # (SEARCHB51, A67-643: it ran past any time limit, so a starting build was read with levels it hasn't got)
        finish_relevel(search, hard, trace, owed(light, "gem levels"))
    if whole and not score_only:  # (SEARCHB50 row 12: the main skill's supports first, in a window of their own)
        last_look_step(search, "supports", hard, owed(light, "gem levels"), trace)
    if whole:
        quick_turn.last_paid(search, trace)  # (U330 B: a main skill that can't pay for its uses)
        quick_turn.last_sockets(search, trace, quick_turn.FIRST_SOCKETS)  # (U330 B: what is open first)
    # (SEARCH34; the user, 20 Nov: an empty support socket is a red flag to justify by score) every open socket of the
    # MAIN group gets real trials of its legal supports, and a support needing an exact count (Uhtred's Augury) the group
    # without it filled; empty stays only when it scores higher (Gems.fill_open). Its own FILL_SECONDS past whatever is
    # left (the manager's 06:58: "up to about 90 s extra" for the main group's fill), at most 1.5 x finalize's own time (a
    # short run's finalize stays short: a 600 s gate's is 60 s, so 90); what it can't try is said in the result
    try:
        # (SEARCH65: finalize_windows; FINALIZE3: ends by the hard end too: what it can't try is said per socket)
        if not whole:
            pass
        elif LIGHT_FORMS:  # (FINALIZE5: the light window at least, a hard stop that keeps what it found)
            end = light_end(hard, clock.now() + fill_seconds, turn_plan.late_window(  # (U330 A)
                light.get("open sockets", 0.0), not turn_plan.on() or bool(coarse_fill.open_sockets(search))),
                            owed(light, "open sockets"))  # (FINALIZE6: the rest's light forms kept)
            gained, cut = kept_stop(search, end + LIGHT_GRACE, "open sockets", search.gems.fill_open, end)
            trace.append(["open sockets" + (" (cut at its window: what it found kept)" if cut else ""),
                          round(build.score, 4)])
        elif search.step("open sockets", search.gems.fill_open, hard.clamp(clock.now() + fill_seconds)):
            trace.append(["open sockets", round(build.score, 4)])
    except Cancelled:
        pass
    if whole:
        light_supports(search, trace, hard=hard,  # (FINALIZE12: every socket the full fill's time didn't reach gets the light fill)
                       owe=owed(light, "light supports"))  # (PERF186 row 3: the required steps after it kept)
        quick_turn.last_sockets(search, trace)  # (U330 B)
        charm_feed_step(search, hard, trace)  # (ROLES3: charms that fire, for Cast on Charm Use's spell)
        charm_advice_step(search, hard, trace,  # (ROLES5: a better charm for a slot holding your own, as advice)
                          owe=owed(light, "light supports"))  # (PERF189: the steps after it, play onwards, kept)
    if search.weapon_set_rules():  # (SEARCH46, R71-2: a set-2 persistent skill on both sets or off; the main skill pinned)
        trace.append(["weapon sets: " + "; ".join(search.set_rule_changes), round(build.score, 4)])
        if held:
            held.look("; ".join(search.set_rule_changes))
    if whole and not score_only:  # (SEARCHB50 row 13: the tree again, on the gear and the supports the build ends with)
        last_look_step(search, "passives", hard, owed(light, "light supports"), trace)
        gap_step(search, hard, owed(light, "light supports"), trace)  # (U306)
    if promise.go("play"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("play"):
            if LATE_SKIPS and LATE_READINGS and scoring.past():  # (PERF190 row 2: the readings only, no choice made again: late_readings)
                late_readings(search, hard, build, trace, seen=seen)
            else:
                own_clock(seen, "play", search.choose_play)  # (PERF187: the pass's own sub-step, timed for its reserve)
                trace.append(["play", round(build.score, 4)])
                own_clock(seen, "resolve", search.resolve)
                trace.append(["resolve", round(build.score, 4)])
    # (SEARCH40: a Twister build's Whirlwind feeder press; A67-655: not in a starting build)
    if whole and not score_only and search.feeder_round(clock.now() + FEEDER_SECONDS):
        trace.append(["feeder press", round(build.score, 4)])
    if complement > 0:  # (SYNERGY6, COMPLEMENTS_AT_FINISH: its own share of the run, run.py's plan; the passes below rest it)
        try:
            search.complement_finish(hard.clamp(clock.now() + complement))  # (FINALIZE3: by the hard end too)
        except Cancelled:
            pass
        row = getattr(search, "complement_finish_row", None) or {}
        if row:
            trials = ", ".join(f"{t['name']} {number(t.get('dps')):,.0f}" for t in row["trials"])
            trace.append([f"complements at finish ({row['seconds']:.0f} s, {row['evaluations']} evaluations"
                          + (", cut" if row.get("cut") else "") + "; kept "
                          + (", ".join(g["gems"][0]["name"] for g in build.groups() if (g.get("label") or "")
                                       in (COMPLEMENT_LABEL, PAYOFF_LABEL, CHAIN_LABEL, SIDE_PRESS_LABEL) and g["gems"])
                             if row["kept"] else "nothing")
                          + f"; from {number(row['before_dps']):,.0f}; trials: {trials or 'none'}"
                          # (SYNERGY7: where the time went, and the ranked fallback)
                          + "; phases: " + (", ".join(f"{k} {v[0]:.0f} s / {v[1]}" for k, v in
                                                      (row.get("phases") or {}).items()) or "none")
                          + (f"; ranked fallback {fb['name']} {number(fb.get('dps')):,.0f}"
                             f" {'kept' if fb.get('kept') else 'not kept'}" if (fb := row.get("ranked_fallback")) else "")
                          + ")", round(build.score, 4)])
    if whole and STARVED_SOURCES and not (getattr(search, "complement_finish_row", None) or {}).get("kept"):
        # (SYNERGY8: a starved named main gets a maker of what it consumes, STARVED_SECONDS past the plan)
        try:
            # (TRAIN179b, at the merge with finalize-1: inside THE USER's hard end, leaving the required steps from
            # press rates on their measured light seconds; past it starved_finish returns at once)
            search.starved_finish(min(clock.now() + STARVED_SECONDS, hard.before(owed(light, "play"))))
        except Cancelled:
            pass
        if row := getattr(search, "starved_row", None) or {}:
            ranked = ", ".join(f"{r['name']} {number(r.get('ranked_dps')):,.0f}" if r.get("ranked_dps") is not None
                               else f"{r['name']} (skipped)" for r in row["ranked"])
            trace.append([f"starved main: {', '.join(row['states'])} ({row['seconds']:.0f} s, {row['evaluations']} "
                          "evaluations" + (", cut" if row.get("cut") else "") + "; kept "
                          + (", ".join([*filter(None, [(row.get("persistent") or {}).get("kept")]),
                                        *(g["gems"][0]["name"] for g in build.groups()
                                          if g.get("label") == COMPLEMENT_LABEL and g["gems"])])
                             if row["kept"] else "nothing")
                          + "".join(f"; persistent tried: " + ", ".join(f"{n} {s:.3f}" for n, s in tried.items())
                                    for tried in [(row.get("persistent") or {}).get("tried") or {}] if tried)
                          + f"; from {number(row['before_dps']):,.0f} to {number(row['dps']):,.0f}; ranked: "
                          + (ranked or "no maker the build can use") + ")", round(build.score, 4)])
    if whole and PARRY_GEAR_TRIAL and not (getattr(search, "starved_row", None) or {}).get("kept"):
        # (GEMR26: a starved main beside a Shield: a Parry-granting Buckler / Targe and its feeders, kept only if it wins)
        try:
            kept = search.parry_gear_finish(min(clock.now() + STARVED_SECONDS, hard.before(owed(light, "play"))))
        except Cancelled:
            kept = None
        if rows := getattr(search, "parry_gear_rows", None) or []:
            trace.append(["parry gear: " + "; ".join(
                f"{r['base']} with {', '.join(r.get('feeders') or []) or 'no feeder'}: {number(r.get('start_dps')):,.0f}"
                f" -> {number(r.get('dps')):,.0f} DPS" for r in rows) + ("; kept the best" if kept else "; kept nothing"),
                round(build.score, 4)])
    if whole and WAITING_SUPPORTS:
        # (GEMR23: a support that waits for a feeder, tried together with its best feeder; kept only if the pair wins)
        try:
            kept = search.waiting_support_finish(min(clock.now() + WAITING_SECONDS, hard.before(owed(light, "play"))))
        except Cancelled:
            kept = None
        if rows := getattr(search, "waiting_rows", None) or []:
            trace.append(["waiting supports: " + "; ".join(
                f"{r['support']} ({', '.join(r['states'])})" + (f" skipped: {r['skipped']}" if r.get("skipped") else
                f" with {', '.join(r.get('feeders') or []) or 'no feeder'}: {number(r.get('start_dps')):,.0f} -> "
                f"{number(r.get('dps')):,.0f} DPS") for r in rows) + ("; kept the best pair" if kept else "; kept nothing"),
                round(build.score, 4)])
    press_cut = False
    if promise.go("press rates"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("press rates"):
            rates_end = press_end(scoring, owed(light, "press rates"))
            own_clock(seen, "press rates", lambda: search.press_round(rates_end))  # (the finished build's rates and their play guide rows; FINALIZE5: hard end; FINALIZE6: less the rest)
            press_cut = clock.now() >= rates_end
            trace.append(["press rates", round(build.score, 4)])
    if promise.go("granted presses"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("granted presses"):
            if LIGHT_FORMS:  # (FINALIZE5: inside the hard end, or its light window past it; a hard stop that keeps what it found)
                end = light_end(scoring, float("inf"), turn_plan.late_window(light.get("granted presses", 0.0), False),  # (U330 A)
                                owed(light, "granted presses"))
                gained, cut = own_clock(seen, "granted presses",
                                        lambda: kept_stop(search, end + LIGHT_GRACE, "granted presses", search.include_granted))
                if gained or cut:
                    trace.append(["granted presses" + (" (cut at its window: what it found kept)" if cut else ""),
                                  round(build.score, 4)])
            elif own_clock(seen, "granted presses", search.include_granted):  # (SEARCH25, A36-14: a granted pressed skill, judged on the finished build only)
                trace.append(["granted presses", round(build.score, 4)])
    if press_first_on():  # (PERF192 row 5: a finish cut in the flask charges or the weighing keeps these choices)
        promise.mark(PROMISE_PLAYED, exact=False)
    if promise.go("flask charges"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("flask charges"):
            if charge_rounds := final_charges(search):  # (FINALIZE11: the finished build's flask / charm charges read again)
                trace.append([f"flask charges re-read ({charge_rounds} round(s) moved an uptime)", round(build.score, 4)])
    quick_turn.weigh_exactly(search)
    if promise.go("uptimes"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("uptimes"):
            own_clock(seen, "uptimes", search.weigh_life)  # (SEARCH41: the Low Life factor on the pressed build, LIFE_AFTER_PRESS)
            own_clock(seen, "uptimes", search.weigh_uptimes)  # exact for the finished build
            trace.append(["uptimes", round(build.score, 4)])
    if press_first_on():  # (PERF192 row 5; inert with the promise off or once it has fired)
        promise.mark(PROMISE_PRESSED)
    # (FINALIZE8; POE2T20742: unchanged choices wrote no row, so their ~10 s went into the "fillers" reading and
    # "choices" kept its DEFAULT: a row either way, so its cost is recorded)
    if promise.go("final choices"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("final choices"):
            final_choices, owe = turn_plan.last_choice(search, scoring, owed(light, "choices"))  # (U330 A; off: as it is, and 0)
            if LATE_SKIPS and scoring.past(owe):  # (PERF190 row 2: a search, not a guard; the passes below still read the state)
                hard.cut(build, "final choices", "the run's time limit came before the main skill's stat set and the boss "
                         "distance were chosen again in the finished state: the choices the search made are kept (a choice "
                         "is kept only when it scores higher, so the delivered number is not raised by this)", trace)
            elif own_clock(seen, "choices", final_choices):  # (SEARCH39: the stat set and the distance chosen again in the finished state)
                trace.append(["choices", round(build.score, 4)])
            else:
                trace.append(["choices (unchanged)", round(build.score, 4)])
    pass_rows = dict(seen) if OWN_PASS else {}
    if (own := own_pass_seconds(pass_rows)) > one_pass and TAIL_LOOKAHEAD and light:
        # (PERF187 row 1) the build's own pass cost, when above the file's: the fills and the late fills below leave it
        # (owed), and the finish's look-ahead reads it; a confirm pass still runs only if a slow one fits (unchanged)
        light["finish pass"] = max(float(light.get("finish pass", 0.0) or 0.0), own)
        light["confirm pass"] = max(float(light.get("confirm pass", 0.0) or 0.0), own)
        trace.append([f"finish pass reserve: this build's own {own:.0f} s over the costs file's {one_pass:.0f} s",
                      round(build.score, 4)])
        one_pass = own
    # (the user, 14 Nov: an empty slot gets the cheapest item that adds defence or movement speed, score, floors and
    # budget no worse: Gear.fill_empty)
    # (SEARCH70 lands SEARCHB16's hook f7c7a166b, never landed since 1 Dec: COV76's bt3 (d) delivered seven slots with a
    # cheap unique filler, "No rare was tried here on the finished build". With finalize's seconds, Gear.late_fill builds
    # a rare and scores every base and unique in each slot left empty or white, kept only if the exactly weighed score
    # rises (min(60 s, finalize's seconds); nothing runs when no slot is empty or white). POE2_SEARCH_LATE_FILL=0 = off)
    # (FINALIZE3, F41: the trials end by the hard end too, and past their window bare_fill tries a short list)
    def fill_empty() -> list[dict]:
        return search.gear.fill_empty(search.weigh_uptimes, seconds=seconds,  # (FINALIZE6: the finish pass's light form kept)
                                      # (FINALIZE6, 01:19: the trials also leave the fillers' own fallback fill, their light form)
                                      hard_end=None if hard.end is None else hard.before(
                                          owed(light, "fillers") + (float(light.get("fillers", 0.0) or 0.0) if TAIL_LOOKAHEAD
                                                                    else 0.0)))

    filled = None
    if whole and promise.go("fillers"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("fillers"):
            if HARD_TAIL and hard.end is not None:  # (PERF186 row 3: the light forms end where the short bare fill and the rest fit)
                filled_box: dict = {}
                _, fill_cut = kept_stop(search, hard.before(owed(light, "fillers") + float(light.get("bare fill", 0.0) or 0.0)),
                                        "fillers", lambda: filled_box.__setitem__("rows", fill_empty()))
                filled = filled_box.get("rows")
                if fill_cut:
                    hard.cut(build, "fillers", "the run's time limit stopped the filler fill's light forms (trade down, flask / "
                             "charm fill, light gear); what they reached is kept when it scores no worse, and every slot left "
                             "empty got the short bare fill (the cheapest item that fits, from a short list)", trace)
                    filled = search.gear.bare_fill(search.weigh_uptimes, short=True) or filled
            else:
                filled = fill_empty()
    if filled:
        cut = getattr(search.gear, "fillers_cut", None)  # (FINALIZE2, F41: the trials' window ended before these slots)
        parts = getattr(search.gear, "fill_seconds", None) or {}  # (FINALIZE3: where the step's time went)
        trace.append(["fillers" + (f" (trials' window ended: {', '.join(dict.fromkeys(cut))} got the bare fill)"
                                   if cut else "")
                      + (" [" + ", ".join(f"{k} {v:.1f} s" for k, v in parts.items()) + "]" if parts else ""),
                      round(build.score, 4)])
    if short := getattr(search.gear, "bare_short", None):  # (FINALIZE3, F41 (b))
        unfinished.note(build, "fillers", ", ".join(short), detail=(
            f"the time ran out before these slots' full fill: each got the best of only its {gear_module.BARE_SHORT} "
            "highest-level items, never left empty; a rare or a unique may do better there"))
    # The Infused factor read again in the finished build's state, after the last step that moves the conditions (the
    # manager's routing of MECH88's leftover, SEARCH28: measured where the skill was chosen, it went stale through the
    # play choices, presses and uptime weighing; 2b75e 0.273 -> 0.314), then the uptimes weighed on it
    if promise.go("infused"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("infused"):
            if search.gems.refresh_infused():
                search.weigh_uptimes()
                trace.append(["infused", round(build.score, 4)])

    # (SEARCH70; COV80's bt1 (c): the item-granted Lightning Bolt delivered with 5 empty sockets, "not tried as delivered
    # (finalize's fill never saw the group in this state)") the groups a step after the fill changed (weapon-set rules,
    # complements, presses, granted presses, fillers) get the fill now, LATE_FILL_SECONDS at most; the finish passes below
    # rest the result. POE2_SEARCH_LATE_SUPPORT_FILL=0 = the old finalize (POE2_SEARCH_LATE_FILL is SEARCHB16's gear one)
    if whole and promise.go("late fill"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("late fill"):
            if os.environ.get("POE2_SEARCH_LATE_SUPPORT_FILL", "1") != "0":
                try:
                    if search.step("late fill", lambda d: search.gems.fill_open(d, unseen=True),
                                   min(hard.clamp(clock.now() + late_support_fill_seconds(seconds)),  # (FINALIZE3: hard end)
                                       hard.before(owed(light, "fillers")))):  # (FINALIZE6: the finish pass's light form kept)
                        trace.append(["late fill", round(build.score, 4)])
                except Cancelled:
                    pass
                light_supports(search, trace, late=True, hard=hard,  # (FINALIZE12: and the groups the late fill's time didn't reach)
                               owe=owed(light, "fillers"))  # (PERF186 row 3: the finish pass, export and re-settle kept)
                quick_turn.last_sockets(search, trace)  # (U330 B)

    # (FINALIZE10; the manager 13 Dec 08:13, "a clock in the finish pass": first WHERE a pass's time goes. One pass took
    # 95-315 s on bt14 / bt11 against its 34-58 s readings; each sub-step's wall seconds, summed over the passes run here,
    # are named in the "finish passes" row, so the slow one can be bounded on data, not a guess)
    parts: dict[str, float] = {}

    def timed(name: str, call):
        mark = clock.now()
        try:
            with stage_log.stage(build, "finish pass: " + name):  # (U330; OFF)
                return call()
        finally:
            parts[name] = parts.get(name, 0.0) + clock.now() - mark

    stops = OWN_PASS_STOPS and HARD_TAIL and scoring.end is not None and TAIL_LOOKAHEAD and bool(light)
    pass_cut: list[str] = []
    # (SEARCHB45: deliver_at_rest's settles, read from the reapply check's own cost)
    rest_seconds = float(light.get("re-settle", 0.0) or 0.0) if DELIVER_AT_REST and TAIL_LOOKAHEAD else 0.0

    def pass_owe() -> float:  # (PERF187 row 1: the export and re-settle after the pass, and the pass's own uptime weigh)
        return owed(light, "finish pass") + float(pass_rows.get("uptimes", 0.0)) + rest_seconds

    def stopped(name: str, fn):  # (PERF187 row 1: OWN_PASS_STOPS)
        if not stops:
            return fn()
        gained, cut = kept_stop(search, hard.before(pass_owe()), "finish " + name, fn)
        if cut and name not in pass_cut:
            pass_cut.append(name)
        return gained

    def finished_pass() -> None:  # (SEARCH45: the finished-state scoring steps again, as gate4._score_finished's pass)
        for _ in range(DISTANCE_SETTLES):
            if not timed("settle", search.settle):
                break
        if LATE_SKIPS and LATE_READINGS and scoring.past():  # (PERF190 row 2: past the hard end, the pass's readings without its choices)
            timed("conditions", lambda: late_readings(search, hard, build, None))
        else:
            timed("conditions", search.conditions_round)
            if not play_settled(search):
                timed("play", search.choose_play)
            timed("resolve", search.resolve)
        # (FINALIZE5: past the hard end, no rate tried again; the guards run. PERF187: less the steps after it)
        timed("press rates", lambda: search.press_round(press_end(scoring, pass_owe() if stops else 0.0)))
        timed("granted", lambda: stopped("granted presses", search.include_granted))
        timed("life", search.weigh_life)
        timed("uptimes", search.weigh_uptimes)
        timed("choices", lambda: stopped("choices", search.final_choices))
        if timed("infused", search.gems.refresh_infused):
            timed("uptimes", search.weigh_uptimes)

    steps_clock, hard = hard, scoring  # (UI10: the state delivered is settled on the scoring clock, to the play guide)
    if promise.go("finish passes"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("finish passes"):
            finish_to_rest(search, finished_pass, done=1, hard=hard,  # (FINALIZE3: past the hard end, its capped last pass)
                           ahead=(one_pass + owed(light, "finish pass") + rest_seconds  # (SEARCHB45: deliver_at_rest after it)
                                  if TAIL_LOOKAHEAD else 0.0),  # (FINALIZE6: one pass and the export after it)
                           # (FINALIZE9, A67-219: the confirm pass runs only if a SLOW pass and the export still end by the hard end)
                           confirm_ahead=(float(light.get("confirm pass", one_pass) or 0.0) + owed(light, "finish pass") + rest_seconds
                                          if TAIL_LOOKAHEAD else 0.0))
    promise.mark(PROMISE_FINISHED)  # (PERF191 row 3: the guarded state; no mark once the promise has fired)
    if held:
        cap = getattr(search.ctx.request, "max_buttons", None)
        held.look("a gem the build can no longer use was taken out" + (
            f", or a skill over your cap of {cap} button{'s' if cap != 1 else ''} was switched off" if cap else ""))
    finish_here = max(0, int(getattr(search, "finish_passes", 1) or 1) - 1)  # (FINALIZE5: the passes run just now)
    if pass_cut:  # (PERF187 row 1: OWN_PASS_STOPS)
        hard.cut(build, "finish pass searches", "the run's time limit stopped the finishing pass's "
                 + " and ".join(pass_cut) + " search before its end; what it reached is kept when it scores no worse "
                 "(else the state before it), and the state's readings (conditions, play, uptimes) ran in full")
        # (no trace row here: the "finish passes" row below is read as the pass's cost from the row before it)
    if getattr(search, "finish_cut", False) and promise.fired is None:  # (PERF191: the promise's own row says it)
        hard.cut(build, "finish passes", f"the run's time limit ended the finishing passes at {search.finish_passes} "
                 "before they came to rest, so the lower of the last two states is delivered (the overcount guard held)")
    # (UI10; AUDIT107's A67-531) the steps the time limit cut before this build's number was final: it may read low
    score_cut = [] if score_only else (["press rates"] if press_cut else []) + list(dict.fromkeys(hard.cuts))
    trace.append([f"finish passes {search.finish_passes}" + ("" if search.finish_at_rest else " (NOT at rest: DPS "
                  + " -> ".join(f"{r:,.0f}" for r in search.finish_readings) + ")")
                  + (" [" + ", ".join(f"{k} {v:.1f} s" for k, v in parts.items() if v >= 0.05) + "]" if parts else ""),
                  round(build.score, 4)])
    if search.finish_note:  # (SEARCH46, the manager's interim ruling 28 Nov 03:45: the lower of the last two states)
        trace.append([search.finish_note, round(build.score, 4)])
    if getattr(search, "finish_cycle_note", None):  # (FIXUP13, A67-505: the delivered state's per-apply cycle)
        trace.append([search.finish_cycle_note, round(build.score, 4)])
    if getattr(search, "finish_confirmed", None):  # (FINALIZE9: one move up, then the confirm pass)
        trace.append([f"finish confirm pass: {search.finish_confirmed}", round(build.score, 4)])
    # (U306) the finish's own choices can leave it a little short again: once more, where a pass over the changed build still fits
    if whole and not score_only and promise.fired is None:
        from builder.search import gap  # (FIX6, 1 Jan 2027: it was missing, so a whole finish ended in a NameError here)

        after = one_pass + owed(light, "finish pass") + rest_seconds
        if not steps_clock.past(after + gap.LEAST) and gap_step(search, steps_clock, after, trace):
            finished_pass()
            trace.append(["finish pass after it", round(build.score, 4)])

    # (SEARCHD3) the regrows, presses and fillers after the polish run gear rounds too: anything required they took out goes
    # back here, so the headline below is scored with every required item worn
    # (TRAIN195) and so does a required passive: the finish's own steps take passives out too
    passive_back = search.ensure_required_passives()
    if passive_back:
        search.resolve()
    if search.ensure_required_items(after_search=True) or passive_back:
        search.weigh_uptimes()
        trace.append(["required put back", round(build.score, 4)])
        if held:
            held.look("something your request requires had gone and went back in")
    search.swap_notes()  # (SEARCHD3: what a required item on weapon set 2 adds, said plainly)
    search.gear.sync_flasks()
    if search.counted_charms():  # (SLOTS1 part 3: a required charm in a slot the belt counts)
        search.gear.sync_flasks()
        search.weigh_uptimes()
        trace.append(["required charm moved to a counted slot", round(build.score, 4)])
    if held:
        held.look("an item the build's passives don't allow was taken off, or a required charm moved to a slot the belt counts")
    if emptied := search.gear.empty_charm_trials() if whole else []:  # (SLOTS1: Sacred Flow / Magnum Opus value an empty charm slot)
        search.seed_notes.extend(emptied)  # (a charm only a build code put there: what was taken out of it, and why)
        trace.append(["charms off for empty-slot value", round(build.score, 4)])
    if usable_gems.fit(search):  # (SEARCHB46 row 6: a skill the build can't use never counts)
        search.weigh_uptimes()
        trace.append(["usable gems", round(build.score, 4)])
    search.gems.meta_candidates()  # the Meta gems the search can't propose yet, with why, for the result
    trace.append(["sync / meta notes", round(build.score, 4)])  # (SEARCH64: the steps' costs to here)
    budget_notes = search.gems.family_guard()  # (SEARCH71, R102-17: never two supports of one family on a skill)
    budget_notes += search.gems.budget_guard()  # (SEARCH71: an over-budget build gives back its priced supports first)
    if budget_notes:
        trace.append(["budget guard", round(build.score, 4)])
    rest = None
    # (PERF192 row 5: with deliver_late_on, a state the time promise delivers is settled too, at most DELIVER_LATE_ROUNDS)
    if promise.fired is None or deliver_late_on():  # (SEARCHB45: the state delivered settled to rest, before anything reads it)
        rest = deliver_at_rest(search, hard, owed(light, "finish pass"), rest_seconds / REAPPLY_ROUNDS,
                               parts.get("uptimes", 0.0) / max(1, finish_here))
        if rest is not None:
            trace.append([rest_row(rest), round(build.score, 4)])
            search.finish_note = rest_note(search.finish_note, rest)
    play, open_sockets = [], []  # (PERF191 row 3: no rows when the promise skips the guide)
    hard = steps_clock
    if promise.go("play guide"):  # (PERF191 row 3, PROMISE: OFF by default)
        with promise.stop("play guide"):
            play, open_sockets = guide_on_delivered(search, trace, hard)  # (FINALIZE6: the delivered state never changes here)
    if promise.fired is not None and not play:  # (PERF192 row 5: how to play it, in the rows that re-score nothing)
        search.guide_light = True
        try:
            play, open_sockets = _guide_rows(search)
        finally:
            search.guide_light = False
    facts = build.call("facts", fields=RESULT_FIELDS)
    facts = replaced_cost_warnings(facts, getattr(build, "cost_pools_replaced", None))
    xml = build.call("exportXml")["xml"]
    from builder.pob import tree10  # (GGG2, the manager 11 Dec 01:56: the 1.0-preview note in the PoB code too)

    if note := tree10.preview_note():
        xml = codes.with_note(xml, note)
    from builder.data import quest_nodes  # (QUEST1: a quest-locked passive is labelled in the PoB code's Notes too)

    if note := quest_nodes.note(facts.get("passives") or []):
        xml = codes.with_note(xml, note)
    xml = play_state.write(xml, play_state.read(search))  # (SEARCHB44: the delivered play, which PoB's XML can't hold)
    code = codes.encode(xml)
    # (PBEXPORT10, the manager 18 Dec 03:51) the code the user copies into PoB: without the tool-only item lines real PoB
    # can't read (codes.user_xml); `code` keeps them for the reload check, rescoring and continuing a search. (06:01) A
    # stand-in that replaced a real line in place gets that line back (ledger.replaced_line, carried at the replacement)
    # (MECHR60, FRESH_AUDIT B7) and with the quest rewards and endgame Boons as tree nodes too, where PoB v0.27.0 reads them
    from builder import ledger as ledger_lines
    from builder.pob import quest_rewards

    pob_code, pob_code_removed = codes.user_code(quest_rewards.for_user(build, xml), ledger_lines.replaced_line,
                                                 ledger_lines.added_beside)
    groups = build.groups()
    conditions = search.conditions.describe()
    quests, quest_notes = search.conditions.quests(), quest_choices.notes(build)
    equipped = dict(build.equipped)
    spent = build.spent()
    if held:  # (the last steps: the guards; `usable_notes`: SEARCHB46's, what the build's attributes don't allow)
        held.look("; ".join([*budget_notes, *(getattr(build, "usable_notes", None) or [])])
                  or "the build's attributes didn't allow a skill or support as it was")
    if broken := search.held_short():  # (SEARCHB41 row 1: a limit broken outside a step, said, never silent)
        why = (f"finalize left the build short of {', '.join(sorted(broken))}, which the search's build met; "
               "a finalize step outside the step guard did it (HELD_LIMITS)")
        if why not in search.problems:
            search.problems.append(why)
    summary = search.summary()

    # Reload the exported code in this engine and compare every stat (the assumptions aren't in
    # the code, so they're put back first, exactly as the search had them)
    assumptions = list(search.assumptions.active) + squire_gear_rows(build)  # (ITEMS22 / SQUIRE2: the Squire's own gear)
    assumptions += coin_rows(build)  # (ITEMS24: Prospero's Coins)
    assumptions += req_override_rows(build)  # (ITEMS29: why a lowered attribute requirement passed)
    assumptions += anoint_skip_rows(search)  # (ITEMS29: an anoint left out of the gear round's screen)
    config_before = dict(build.call("getConfig")["input"])
    trace.append(["play guide + export", round(build.score, 4)])  # (SEARCH64)
    facts, reloaded, mismatched = reload_code(search, code, facts, config_before)
    trace.append(["reload check", round(build.score, 4)])  # (SEARCH64)
    # the item-granted skills the build presses, for the button cap (constraints.item_skill_used; Search.fit_buttons)
    facts["pressedSkills"] = sorted(gems_module.pressed_item_skills(build))
    facts = with_req_override_facts(facts, build)  # (ITEMS29: the check reads the lowered need, and says why)
    facts["pressedCommands"] = gems_module.pressed_commands(build)  # (MECHD31, R102-49: each a button)
    # (R10 NEWS2; AUDIT69 A67-71) the presses 1.0 ascendancy nodes grant (no PoB group): buttons too, from the ONE list
    # (master_at_arms.granted_buttons: the Shadow's, the Infernal hounds' Command: Instability, Dreamer's Path)
    from builder.preview.master_at_arms import granted_buttons

    facts["grantedButtons"] = granted_buttons(build)
    # (SEARCH44, THE USER 27 Nov) and the flasks it drinks for their damage (Melting Maelstrom's pulses): buttons too
    facts["damageFlasks"] = gems_module.damage_flask_names(search.gems, search.assumptions)  # (SEARCH47: MECHC71's list too)
    # (SEARCH48; THE USER 29 Nov, "Free if needed anyway") a damage flask drunk anyway for its recovery: free, said why
    for row in search.damage_flask_rows():
        if row.get("free"):
            search.play_notes[f"flaskFree:{row['slot']}"] = {
                "label": f"{row['name']}: drunk for its recovery anyway, so not a button",
                "value": "free", "basis": f"{row['free']}; its damage comes along: {', '.join(row.get('why') or ())} "
                                          "(MEDIUM: read at the fight's steady rates)", "confidence": "modelled"}
    # Life / Mana recovery from kills, Remnants, charms and events (MECHC12), flask recovery, for the sustain and
    # recovery checks, and the request's boss (boss_hits.boss_name)
    facts["stats"].update(build.added_stats())
    with_life_es(with_boss_recovery(facts["stats"]))  # recovery against the boss, for the (optional) recovery floor and the report
    build.objective.prepare(facts["stats"])  # what the checks see: Darkness in maximum hit taken
    excluded, excluded_names = build.objective.excluded(build.stats)
    trace.append(["recovery / checks' stats", round(build.score, 4)])  # (FINALIZE3: POE2T20720's 122 s, where)
    blind_spots = build.call("unsupportedInBuild")["lines"]
    # and what the coverage audit finds beyond PoB's own gap list: no-op lines and unread gem stats
    # (FINALIZE6; POE2T20732: the audit's index build took 41.3 s from 17 s before the hard end: with TAIL_LOOKAHEAD it
    # is cut when its measured build time, tail_costs' "audit index", the slowest recent, won't end by the hard end)
    index_ready = blind_spot_index_ready()
    audit_ahead = float(light.get("audit index", 0.0) or 0.0) if TAIL_LOOKAHEAD else 0.0
    # (FINALIZE8; AUDIT86 pass 382's NIT: only fresh_ahead owed it) the optional steps here also leave the required steps
    # still to come, the reapply check's plain re-settle (owed(light, "export"); 0 with TAIL_LOOKAHEAD off)
    audit_ahead += owed(light, "export")
    # (FINALIZE7; POE2T20737: an index CUT here was labelled "(index built)" and recorded as a 0.0 s build, so the slowest
    # recent reading read 0 and the next run built it for 46.6 s from 13 s before the hard end, 35 s past it) the row
    # says "(index built)" only when it was built here
    index_built = False
    if hard.past(audit_ahead) and not index_ready:
        # (FINALIZE3, F41: POE2T20721's "blind spots" 107.8 s, the audit's one-time index build in this worker; a
        # disclosure, not a score check: past the hard end it is cut and said, PoB's own list above still given)
        hard.cut(build, "not-modeled list", "the run's time limit came before the coverage audit's check of this build's "
                 "lines (no-op lines, lines whose condition is off, gem stats PoB never reads); PoB's own list of lines "
                 "it doesn't parse is still given", trace)
    else:
        blind_spots += build_blind_spots(build.call("sourceLines")["lines"],
                                         [g["name"] for group in groups for g in group["gems"] if g.get("name")],
                                         config_on=set(search.conditions.active),
                                         stats=build.call("stats", fields=GATED_FIELDS))
        index_built = not index_ready
    # The tree as the exported code has it, checked against the game's allocation rules (bridge
    # treeCheck): every passive reachable from the class start or through a socketed jewel
    tree_check = reloaded["treeCheck"]
    trace.append(["blind spots" + (" (index built)" if index_built else ""), round(build.score, 4)])  # (FINALIZE3; FINALIZE6: its build timed)
    assumptions += search.jewels.radius_notes()  # the larger Time-Lost radius (custom model)
    assumptions += list(search.play_notes.values())  # standing still not counted, the Low Life weighting
    assumptions += skill_slot_notes(build.call("stats", fields=[SKILL_SLOTS, SKILL_SLOTS_POB]))  # (SEARCH39, R56-14)
    from builder.search.items10 import result_rows_10  # (R10 ITEMS1: 1.0's provisional / assumed item rows)
    from builder.search.ascendancy_nodes import names as ascendancy_node_names  # (UI7; BUILDTEST4)

    assumptions += result_rows_10(build, equipped, build.ctx.data.mods)
    if getattr(search, "finish_note", None):  # (SEARCH46: the finish did not settle; the lower state is shown)
        assumptions.append(finish_note_entry(search.finish_note))
    if (row := rest_entry(rest, getattr(search, "finish_note", None))) is not None:  # (SEARCHB45)
        assumptions.append(row)
    if getattr(search, "finish_cycle_note", None):  # (FIXUP13, A67-505)
        assumptions.append({"label": "The finish's models alternate", "value": search.finish_cycle_note,
                            "basis": "the delivered state was probed with the models applied again and moved; the lowest "
                                     "state seen is delivered (FINISH_CYCLE, AUDIT106 A67-505)", "confidence": "LOW"})
    trace.append(["notes / 1.0 item rows", round(build.score, 4)])  # (FINALIZE3)
    # (FINALIZE7; POE2T20738: the per-item explanations took 8.1 s from 5.4 s before the hard end, 3.9 s past it) with
    # TAIL_LOOKAHEAD cut when their measured cost (tail_costs' "why items", the slowest recent) won't end by the hard end
    why_ahead = float(light.get("why items", 0.0) or 0.0) if TAIL_LOOKAHEAD else 0.0
    why_ahead += owed(light, "export")  # (FINALIZE8: the required re-settle still to come)
    if hard.past(why_ahead):  # (FINALIZE3, F41: an explanation, not a check: past the hard end it is cut, said)
        why_items, why_items_error = {}, "not made: the run's time limit came first"
        hard.cut(build, "why each item", "the run's time limit came before the per-item explanations (what each item "
                 "adds, against a plain base and the next best) were made", trace)
    else:
        why_items, why_items_error = why_items_safe(search.gear)
        trace.append(["why items", round(build.score, 4)])  # (FINALIZE3: its cost in the trace)
    timeless_seeds = seed_lists(search, hard, owed(light, "export"), assumptions, trace)  # (SEEDS1 part D)
    line_worth: dict = {}  # (WIN1: what each line of a rare is worth here, for the price check; LINE_WORTH_SECONDS at most)
    if not hard.past(LINE_WORTH_SECONDS + owed(light, "export")):
        try:
            line_worth = search.gear.line_worths(clock.now() + LINE_WORTH_SECONDS)
        except Cancelled:
            raise
        except Exception as error:  # (an extra: it never costs the build)
            trace.append([f"line worths ({type(error).__name__})", round(build.score, 4)])
        else:
            trace.append([f"line worths ({len(line_worth)} items)", round(build.score, 4)])
    spent_points_row(search)  # (FINALIZE1: "N passive points unspent", a "Not finished" row, before the rows are read)
    coarse_lines: list[str] = []
    if whole and coarse_fill.on():  # (SEARCHB34: each coarse pick the fine pass never judged, and the safety net if it fired)
        if not hard.past(0.0):  # (POE2T33868: the main may have been cost-cut by a later step; once more, cheap)
            try:
                coarse_fill.shed_side(search, min(deadline, clock.now() + coarse_fill.MIN_SHARE * polish_seconds))
            except Cancelled:  # (the shed restores a group whose trial PoB refused; a cancel keeps what came off)
                pass
        if not turn_notes.on():  # (U330 F: one row a part, below, instead of one a pick)
            coarse_fill.unreached_notes(search)
        coarse_lines = coarse_fill.safety_net_notes(search, coarse_fill.open_sockets(search))
    if whole and turn_notes.on():
        turn_notes.notes(search)
    spent_spirit_row(search, line_resume)  # (FINALIZE1: "N Spirit unreserved", the same)
    spent_jewels_row(search)  # (FINALIZE1: "N allocated jewel sockets empty", the same)
    added = build.objective.added_report()
    if ADDED_SOURCES_ON:
        added = added_parts_complete(added, getattr(search.assumptions, "mods", None) or [],
                                     number(build.stats.get("LedgerAddedDPS")) if "LedgerAddedDPS" in build.stats
                                     else number(build.objective.added_dps))
    delivered_press = press_choices(build)  # (FINALIZE5: the delivered press split, FRESH_PRESS)
    headline = build.objective.dps(build.stats)  # (MISSING13 U275: what the lists by source add up to)
    result = {
        **summary, "facts": facts, "code": code, "pob_code": pob_code,
        "pob_code_removed": [f"{where}: {line} ({what})" for where, line, what in pob_code_removed],
        "groups": groups, "conditions": conditions, "quests": quests, "quest_notes": quest_notes,
        # (UI7; BUILDTEST4) the ascendancy passives taken, for the result view (the 1.0 virtual ones from their modules)
        "ascendancy_nodes": ascendancy_node_names(build, facts),
        "play_guide": play, "finalize_trace": trace, "finish_passes": getattr(search, "finish_passes", 1),
        "finish_at_rest": getattr(search, "finish_at_rest", True),
        "finish_note": getattr(search, "finish_note", None), "delivered_rest": rest,  # (SEARCHB45)
        "finish_cycle": getattr(search, "finish_cycle", None), "finalize_drift": restore_drift(build), "over_budget": build.over_budget,
        "unloadable_gems": dict(getattr(build, "unloadable_gems", None) or {}),  # (SEARCH73, A67-105: Run's row)
        "recalc_failed": dict(getattr(build, "recalc_failed", None) or {}),  # (PARSE2: Build._recalc_failed, Run's row)
        "floor_deltas": [dict(d) for d in build.objective.floor_deltas],  # the floors' part-time effects off (run.result)
        "added_dps": added,  # (each source of damage computed outside PoB, SEARCH14; SEARCH70: none left unlisted)
        "dps_sources": dps_sources(build.objective, build.stats, added, headline),  # (SEARCH70: the boss DPS by source)
        "involvement": involvement_report(build.objective, build.stats, headline),  # (SEARCH71: the named main's share)
        "alt_advice": advice.task_field(build.objective),  # (ADVICE1: the best named-main rule-breaker it saw)
        "main_cost_cut": main_cost_cut(search, facts.get("mainSkill")),  # (FINALIZE7: run.named_main_unpaid)
        "involvement_error": getattr(build, "involvement_error", None),  # (SEARCH71: a reading error, said)
        "budget_notes": budget_notes,  # (SEARCH71: supports given back to keep the budget)
        "held_log": held.rows if held else [],  # (UI10: a one-part run: what the finish changed outside the part, and why)
        "score_cut": score_cut,  # (UI10: the steps the time limit cut before the number was final; [] = scored in full)
        "swap_first": list(getattr(search, "swap_first", None) or []),  # (SLOTS1: a ticked item in swap, said first)
        "empty_slots": empty_slot_reasons(search.gear),  # (SEARCH71 / SEARCHB30: a slot left empty, why)
        "made_with": made_with(),  # (SEARCHB30: code version, rules, tree, game data, PoB data: a reload can tell)
        "pob_full_dps": facts["stats"].get("FullDPS"), "excluded_dps": excluded, "excluded_from": excluded_names,
        "clear_estimate": build.objective.clear(build.stats),
        "blind_spots": blind_spots,
        "gear": {slot: option.describe() for slot, option in equipped.items()}, "spent": spent,
        # (ITEMS22) the Squire's own items (Gear.squire_gear_round): apart from "gear", whose keys are your slots
        # (SQUIRE2) each with its text and card; `squire`: his skills, where his items go, what is missing
        "squire_gear": squire_gear.describe(build, getattr(search.ctx, "data", None)),
        "squire": squire_gear.panel(build, getattr(search.ctx, "request", None)),
        "coins": [{"lines": c["lines"], "note": c["note"]} for c in getattr(build, "coins", None) or []],  # (ITEMS24)
        "timeless_seeds": timeless_seeds,  # (SEEDS1 part D; run.py adds the links to the trade site)
        "why_items": why_items, "why_items_error": why_items_error,  # (SEARCHC1: what each item does for the build)
        "line_worth": line_worth,  # (WIN1: {slot: {line: its worth in score}})
        "assumptions": assumptions, "flasks": search.gear.flask_report(),
        "verified": not mismatched, "verify_mismatch": mismatched,
        "verify_values": reload_values(facts, reloaded),  # (FINALIZE9: both values of each field that differs)
        "tree_check": tree_check, "radius_jewels": reloaded["radiusJewels"], "left_out": {**search.jewels.left_out, **search.gems.left_out},
        "open_sockets": open_sockets, "final_regrow": regrow_rows,
        "free_supports": search.gems.free_notes(),  # (SEARCH36: a Purity / Impurity group's free supports, a plain note)
        "role_notes": search.gems.role_notes(),  # (ROLES1: unfed granted metas; groups no role reads, for THE USER)
        "corpse_pairs": list(getattr(search.gems, "corpse_pair_log", []))[-20:],  # (SEARCH72: the pair's trials)
        "gem_levels": search.gems.level_rows(),  # (GEM65: gems the relevel step left lower and curses short of the boss)
        "unfinished": unfinished.rows(build),  # (SEARCHD1 hook: the delivered build's rows, run.unfinished_rows)
        "coarse_fill": {"rows": list(getattr(search, "coarse_rows", None) or []), "safety_net": coarse_lines,
                        "parts": coarse_fill.state(search)} if coarse_fill.on() else None,  # (SEARCHB34)
        "press_choices": dict(delivered_press),  # (FINALIZE5: the delivered play, so a re-score can reproduce it)
        "tail_costs": {**tail_costs(trace, finish_here,  # (FINALIZE5: the required tail's measured seconds)
                                    hard_at=None if hard.end is None else hard.end - started),  # (FINALIZE6: light forms)
                       # (FINALIZE11: tail_costs.LOADED_SHARE: a run whose worker got too little of the processor is a
                       # loaded PC's run, and its readings aren't recorded)
                       "cpu share": cpu_share(cpu_started, wall)},
    }
    # The search's config inputs the reload dropped come back first, so the check below re-settles the build as delivered
    # (SEARCH33, probe POE2T5455): PoB writes an input equal to its own default as a Placeholder, so the chosen "Boss at
    # 2 m" (20, PoB's default) came back unset, the curse model read the 5 m fallback, Blasphemy's Despair left the boss,
    # and 8 of 9 combined-set gates were flagged UNSETTLED at exactly the play guide's "without" number (A0 22,607 ->
    # 18,722, its row "Boss at 2 m (at 5 m instead)")
    result["reload_restored_config"] = sorted({*restore_config(build, config_before),
                                               *(reloaded.get("restored_config") or ())})
    if reloaded.get("before_restore"):  # (FINALIZE12: the reload's stats before the dropped inputs came back)
        result["verify_before_restore"] = reloaded["before_restore"]
    # Last, after everything above has read the build: the same state applied again (SEARCH32, the manager's 09:35 ruling)
    # (SEARCH65: with FINALIZE_CLOCK on, the fresh score only when asked: reapply_fresh_on; SEARCHD14's tests-only
    # POE2_SEARCH_TEST_SKIP_FRESH=1 skips it too; R10 NEWS3: the delivered build's virtual ascendancy goes with it)
    virtual = _virtual_state(build)
    fresh_out: dict = {}  # (FINALIZE8: what the fresh score couldn't keep of the delivered play)
    # (SEARCHB32, UI13: the saved result carries it, so a re-score of the saved code, rescore.rescore_saved, puts the
    # 1.0 virtual ascendancy back as this check does; the PoB code holds only the host class)
    result["virtual"] = virtual
    fresh = None if os.environ.get(TEST_SKIP_FRESH_SWITCH, "0") == "1" or not reapply_fresh_on() else (
        lambda short: fresh_score(engine, payload, skeleton, codes.decode(code), heartbeat(report, build), virtual=virtual,
                                  press=delivered_press, out=fresh_out, short=short))  # (FINALIZE5: FRESH_PRESS; FINALIZE8: out)
    # (FINALIZE7; POE2T20739: the fresh score took 32.8 s from 10.4 s before the hard end, 22 s past it) with
    # TAIL_LOOKAHEAD cut when its measured cost (tail_costs' "reapply fresh", the slowest recent) won't end by the hard end
    fresh_ahead = float(light.get("reapply fresh", 0.0) or 0.0) if TAIL_LOOKAHEAD else 0.0
    fresh_ahead += owed(light, "export")  # (FINALIZE7: the re-settle runs first, required; FINALIZE8: one reading of it)
    late = fresh is not None and hard.past(fresh_ahead)  # (FINALIZE3, F41: 156-261 s in POE2T20708 / 20709; FRESH_SHORT)
    fresh_started = clock.now()
    delivered_state = build.snapshot() if halves is not None else None  # (MISSING6, U104: before the checks move it)
    result["reapply_drift"], unchecked = read_afresh(search, fresh, late, fresh_out)
    result["reapply_fresh_short"] = late and not unchecked
    if unchecked:  # (said, never silent)
        result["reapply_fresh_skipped"] = "the run's time limit"
        hard.cut(build, "reapply check", "the run's time limit came before the exported code was scored afresh, so the "
                 "delivered number is UNVERIFIED against a fresh load of its code (the same state settled again was "
                 "still checked)", trace)
        result["unfinished"] = unfinished.rows(build)
    settled = number((result["reapply_drift"] or {}).get("settle_seconds")) if isinstance(result["reapply_drift"], dict) else 0.0
    if isinstance(result.get("tail_costs"), dict) and "settle_seconds" in (result["reapply_drift"] or {}):
        result["tail_costs"]["re-settle"] = settled  # (FINALIZE7: the required plain re-settle comparison)
        if late:  # (FRESH_SHORT: always run, so its time is kept free with the re-settle's)
            result["tail_costs"]["re-settle"] = round(max(settled, clock.now() - fresh_started), 2)
        elif fresh is not None:  # (FINALIZE7: the fresh load's own cost, when it ran)
            result["tail_costs"]["reapply fresh"] = round(max(0.0, clock.now() - fresh_started - settled), 2)
    if settle_note(build, result["reapply_drift"]):  # (FINALIZE4: a delivered build that moves on one re-settle, said)
        result["unfinished"] = unfinished.rows(build)
    if press_dropped_note(build, result["reapply_drift"]):  # (FINALIZE8: the fresh reading's play, said)
        result["unfinished"] = unfinished.rows(build)
    trace.append(["reapply check", round(build.score, 4)])  # (SEARCH64)
    if halves is not None:  # (MISSING6, U104: the clear estimate from the map side; the last thing done with the build)
        result.update(halves.delivered(delivered_state, number(result.get("dps")), number(result.get("clear")),
                                       cut=hard.past(halves.cost or 0.0)))
        trace.append(["the map half read", round(build.score, 4)])
        halves.close()
    if (unpaid := getattr(build, "trials_unpaid", 0)) or getattr(build, "trials_cut", 0):  # (SEARCHB49, state.TRIAL_PRICED)
        trace.append([f"real trials: {unpaid} time(s) not started, too dear for the step's time; {getattr(build, 'trials_cut', 0)} cut at a step's end "
                      f"(priced at up to {getattr(build, 'trials_refused_at', 0.0):.1f} s when refused; a settle costs {settle_price(build):.1f} s at the end)", round(build.score, 4)])
    result["finalize_trace"] = [list(entry) for entry in trace]  # (a plain list: TimedTrace holds the build)
    return result


HEART_OF_ICE = "Heart of Ice"  # (SEARCH39: a sceptre's aura, ActiveSkills heart_of_ice; Search.choose_distance)


def added_parts_complete(parts: dict[str, float], mods: list[dict], total: float) -> dict[str, float]:
    """(SEARCH70; COV80's bt3 (k): 4,036 of 4,136 DPS from Guiding Palm's meteors while dps.added read {}) The added
    sources as the result lists them: Objective.added_report's named parts (a hand-kept list: Assumptions' set_added),
    and when those fall short of the build's own added total, each added derived input (models.added_input: name
    "Added<Source>", value the build's own DPS x 100) that no named part accounts for, under its own name."""
    from builder.search import involvement as involvement_module

    return involvement_module.complete_parts(parts, involvement_module.added_named(mods), total)


def to_headline(rows: list[dict], headline: float | None) -> list[dict]:
    """(MISSING13 U275; AUDIT113's A67-688) The rows by source brought to the headline: each DPS x headline / their sum. They hold each
    source at its own full DPS and not what the headline takes off all of them alike (Shocked and Armour Broken at their share of the
    fight, the Life and flask uptimes), so they added up to 1.17 to 1.69 times the headline in five of 15 results. Their shares stay.
    Without a headline, or with nothing to share, as they are."""
    total = sum(r["dps"] for r in rows if r["dps"] > 0)
    if headline is None or headline <= 0 or total <= 0:
        return rows
    return [{**r, "dps": r["dps"] * headline / total} for r in rows]


def dps_sources(objective: Any, stats: dict, added: dict[str, float], headline: float | None = None) -> list[dict]:
    """(SEARCH70; COV80's bt3 (k)) The boss DPS by source, largest first, each {name, dps, share}: PoB's Full DPS rows
    (SkillDPS, x their entry / press scales; on-death entries left out, as the headline leaves them) and each added
    source; outside Full DPS the main skill's own DPS. Shares of their sum (the headline's common factors: life,
    uptime, whole scale, apply to all alike); with `headline`, the boss DPS shown, the rows add up to it (to_headline)."""
    from builder.search import support_lead
    from builder.search.objective import main_dps

    rows: dict[str, float] = {}
    if getattr(objective, "full", False):
        for e, name, source, dps in support_lead.full_rows(objective, stats):
            shown = name or e.get("label") or "an unnamed skill"  # (FIXUP2 row 3, F41: the bridge's label, shown only)
            key = shown if source == name else f"{shown} ({source})"
            rows[key] = rows.get(key, 0.0) + dps
    else:
        scale = objective.main_entry_scale() if hasattr(objective, "main_entry_scale") else 1.0  # (SEARCH73)
        rows[str(stats.get("SkillName") or getattr(objective, "main_entry", None) or "main skill")] = main_dps(stats) * scale
    for name, dps in added.items():
        key = f"{name} (computed outside PoB)"
        rows[key] = rows.get(key, 0.0) + number(dps)
    shown = to_headline([{"name": n, "dps": v} for n, v in sorted(rows.items(), key=lambda x: -x[1]) if v > 0], headline)
    total = sum(r["dps"] for r in shown)
    return [{"name": r["name"], "dps": round(r["dps"], 1), "share": round(r["dps"] / total, 4) if total > 0 else 0.0} for r in shown]


def involvement_report(objective: Any, stats: dict, headline: float | None = None) -> dict | None:
    """(SEARCH71; THE USER 9 Dec) The named main's involved share of the boss DPS and each source's part
    (involvement.report), None with no main named. Never fails the finish: a reading error is a None and a note-free
    result (the check row then isn't written). `headline`: as in dps_sources."""
    try:
        rows = objective.involved_rows(stats)
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    rows = to_headline(rows, headline)
    from builder.search import involvement
    mains = involvement.mains_of(objective)  # (MAINRULE2: the required skills)
    # (MAINRULE2; THE USER 19 Dec: one list, flag + variant) "skills": the share table by skill (skill_table: each
    # required skill with what it triggers / primes, each skill the search added with its own part, the flags)
    return {**involvement.report(rows, mains), "main": (getattr(objective, "involvement", None) or {}).get("main"),
            "mains": mains, "skills": involvement.skill_table(rows, mains)}


def skill_slot_notes(stats: dict) -> list[dict]:
    """(SEARCH39; RESEARCH56 R56-14) PoB's skill-slot reading as a row where the count differs from it: Kalandra's Touch
    copying an Unset Ring's Skill Slot, which players report the game doesn't do."""
    ours, pob = number(stats.get(SKILL_SLOTS)), number(stats.get(SKILL_SLOTS_POB))
    if pob <= 0 or ours == pob:
        return []
    return [{"label": "Skill slots", "value": f"{ours:g} (PoB reads {pob:g})",
             "basis": "Kalandra's Touch copies the other ring's lines but not an Unset Ring's Skill Slot (forum reports "
                      "3970030, 3974217, 3787840; RESEARCH56 R56-14, MEDIUM-HIGH; no GGG statement): the count leaves "
                      f"the copy out. On PoB's reading the build would have {pob:g} slots",
             "confidence": "MEDIUM-HIGH"}]


__all__ = ["Search", "optimize_task", "screen_task", "finalize_task", "ItemOption"]


def named_of(request: Any) -> list[str]:
    """(MAINRULE2) The request's REQUIRED skills (involvement.required_of), [] with none: a required skill tried as the
    central skill meets no usage blocker in the screen (it is in the build whatever the screen decides)."""
    from builder.search import involvement

    return involvement.required_of(request)
