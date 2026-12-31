"""A build loaded in one engine, as the search sees it: what-ifs, commits, snapshots, and the
current score. Everything else in the search talks to PoB through this class, which also counts
evaluations and streams progress.
"""

from __future__ import annotations

import copy
import math
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from builder import clock
from builder.pob.engine import PobError
from builder.search import lived_hits  # (MISSING13, U272: the boss's attacks a build can stand in)
from builder.search import squire  # (SQUIRE2: his items as PoB should read them)
from builder.search import stage_log  # (U330: where a search's time goes; OFF)
from builder.search import traced  # (MISSING11, U182: a skill's readings that remember whose they are)
from builder.search.alloys import ALLOY_FIELD, alloy_key
from builder.search.context import Context, ItemOption
from builder.search.objective import (CLEAR_FIELDS, COST_CAP_DRAIN, COST_CAP_GAP, COST_CAP_PAID, MAIN_HIT_INCOME, COST_REPLACED, COST_WARNINGS, DRAIN_FLOW, EHP_FIELDS_PREFIXES, MAIN_COST_SHARE, POINTS_OVER,
                                      REQ_OVERRIDES_FIELD, TOTEM_PLACING_MANA, ES_OFFERED, PACK_EVERY, PACK_PLACE,
                                      Objective)

EPSILON = 1e-6  # smallest score gain worth committing
SKIP_UNLOADABLE = os.environ.get("POE2_SEARCH_SKIP_UNLOADABLE", "1") != "0"  # (SEARCH73: Build._skip_unloadable)
# (PARSE2) the bridge's recalc error text (engine/bridge.lua recalc) and Build._recalc_failed's switch / raised methods
RECALC_FAILED = "PoB's recalculation failed"
RECALC_AS_CANDIDATE = os.environ.get("POE2_SEARCH_RECALC_AS_CANDIDATE", "1") != "0"
RECALC_RAISED = ("loadXml", "newBuild")


class RecalcFailedAnswer(dict):
    """(PARSE2, AUDIT93 A67-300) Build.call's answer for a call PoB's failed recalculation refused: since A67-300 the
    bridge refuses READS too while a failed change stands (no successful recalculation since), so a reader's own key
    (activeSkills' "skills", useRates' "rates", ...) reads as an empty answer of the same kind, never a KeyError that
    would stop the run: no rows, every number 0 (.get gives None, which the readers' number() reads as 0)."""

    def __missing__(self, key):
        return RecalcFailedAnswer()


def recalc_failed_row(counts: dict[str, int]) -> str | None:
    """(PARSE2) The result's note on the changes PoB's calculation failed on (Build._recalc_failed): each was scored as
    an invalid candidate and left out. None when none was."""
    if not counts:
        return None
    total = sum(counts.values())
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
    return (f"PoB's calculation failed on {total} tried change{'s' if total != 1 else ''}; each was scored as invalid and "
            "left out (" + "; ".join(f"{n}x {why}" for why, n in top) + (", ..." if len(counts) > 3 else "") + ")")
# A what-if case whose gem PoB can't load: no damage at all, so it scores NO_DAMAGE_OFFSET below every real case
UNLOADABLE_RESULT = {"FullDPS": 0.0, "CombinedDPS": 0.0, "TotalDPS": 0.0, "SkillDPS": []}


def unloadable_row(skipped: dict[str, int]) -> str | None:
    """(SEARCH73; AUDIT74's A67-105 via the manager 10 Dec 19:01) The result's note naming the gems Build._skip_unloadable
    left untried (the whole run's: every task's and finalize's counts); None when none was skipped. A plain note, not an
    "assumptions" entry: nothing was assumed, a trial was left out."""
    if not skipped:
        return None
    from builder import preview

    names = preview.names()
    return ("Gems never tried: " + "; ".join(
        f"skipped: {name} (PoB can't load it yet: {'a 1.0 preview gem' if name in names else 'not in this PoB'}; "
        f"{count} trial(s) left out)" for name, count in sorted(skipped.items()))
        + ". The search never chose them, so the build may lack a support that would help.")


def merge_unloadable(into: dict[str, int], more: dict | None) -> dict[str, int]:
    """Add one result's unloadable_gems counts into `into` (returned)."""
    for name, count in (more or {}).items():
        into[name] = into.get(name, 0) + int(count)
    return into


def unloadable_case(case: dict, name: str) -> bool:
    """Whether a gemDeltas case asks PoB for the gem `name` (put in a slot, or one of a new group's gems)."""
    return case.get("gem") == name or name in (case.get("newGroup") or ())
UNKNOWN_GEM = re.compile(r"unknown gem (.+)$", re.M)  # (SEARCH72: the bridge's gemByName error, _preview_reinstall)
# (SEARCH57; GEM61's ask via the manager 3 Dec) The settle's own noise in score units: Search.settle calls a build at rest
# once its DPS moves under inner.UPKEEP_REST (0.1%), so two settles of one build can differ by up to that; the score is
# log1p(DPS) - penalty, so 0.1% of DPS is log1p(0.001) here. A keep-if-no-worse check finer than that decides on the
# settle's path (GEM61's POE2T10819: a level-5 Ferocious Roar -96.73023 -> -96.73038 once, not worse on a fresh resolve).
SETTLE_NOISE = math.log1p(0.001)
# Every Build.worse at SETTLE_NOISE instead of EPSILON: OPT-IN until gated (it changes what many steps keep);
# POE2_SEARCH_WORSE_NOISE=1 turns it on. Callers may pass their own tolerance (gems.relevel_added does)
WORSE_NOISE = os.environ.get("POE2_SEARCH_WORSE_NOISE", "0") == "1"
PROGRESS_INTERVAL = 1.0
DELTA_CHUNK = 150  # what-ifs per engine call

# (SEARCHB5, the manager's ruling 22 Nov: SEARCHB4's plan, on a loan of this path) A support our models value (GEM's
# gem_stat supports, the condition sources, the meta Energy supports, any support a model names) reads only its PoB part in
# a gem what-if (_scored adds the build's CURRENT model output to every case), often +0: on S2 Cadence and Blazing
# Critical read +0 and about +5% for real, Her Declaration +0 and +8.5%; the models also cut (Fist of Kalguur: what-if
# +0.90, real +0.025; POE2T6304 / 6295). With the switch on, gem_deltas gives the model-valued support cases (put in or
# taken out) and the best few by what-if a real trial: the group set, the conditions and models settled, scored, the group
# put back
GEM_RESCORE_SWITCH = "POE2_SEARCH_GEM_RESCORE"  # "1" on; OFF by default until its gate pair
RESCORE_GEMS = 4  # LOW, a search-effort setting: the best what-if support cases per call that get a real trial
MODEL_GEMS = 8  # LOW, the same: model-valued support cases per call that get one (the best by what-if first)
GEM_RESCORE_SECONDS = 15.0  # LOW, the same: the real trials' time per call (a trial took 0.9-3.9 s, POE2T6304)
GEM_RESCORE_SHARE = 0.1  # LOW, the same: the trials' share of a task's time so far (gate POE2T6312 without it: x0.77)


# (SEARCHB6; the manager's 08:30 23 Nov, after MECHB58's 65c921c0) Supports whose whole value lives in OUR models, which a
# PoB what-if reads as a loss: PoB adds no hit for a spell's Echo (it maps support_spell_echo_number_of_echo_cascades to
# RepeatCount and only averages modifiers, CalcOffence 3008 / 1229-1231), so Spell Echo reads as its 30% less cast speed
# and Zarokh's Refrain as no change, while models.spell_echo_model counts the Echoes as hits (Comet: PoB 188 -> 375).
# Without a real trial the support rounds never pick them and weakest_slot takes them out. The wide rescore
# (GEM_RESCORE_SWITCH) would, but it costs a timed run x0.41 (POE2T6316). This narrow one trials only these supports'
# cases, only on a group whose active skill has the types the model needs, and only within GEM_RESCORE_SHARE.
# Granted effect -> the active skill types the model needs (all of them). The supports that grant the stat (checked:
# support_spell_echo_number_of_echo_cascades, Stats row 17810, in GrantedEffectStatSets' constant and per-level stats,
# mapped through GrantedEffects' StatSet / AdditionalStatSets, game build 26650308: exactly SupportSpellEchoPlayer and
# SupportZarokhsRefrainPlayer; tests/test_searchb6_hooked.py rescans the tables; poe2db's support list, 23 Nov: only Spell
# Echo "Echo 1 times" and Zarokh's Refrain "Echo 3 times" make spells Echo, Echoing Cry being the warcry kind; its list
# page read truncated at the very end). Add a support here when a model gives
# it value PoB's what-if can't see.
MODEL_HOOKED_SUPPORTS: dict[str, tuple[str, ...]] = {
    "SupportSpellEchoPlayer": ("Spell", "Cascadable"),
    "SupportZarokhsRefrainPlayer": ("Spell", "Cascadable"),
}
# (SEARCH69; MECHBB4's named gap via the manager 9 Dec 05:37) Supports that trigger a spell OUR models add outside PoB
# (objective.set_added: Elemental Discharge's discharges, Static Shocks' pulses, Coursing Current's chains,
# Battershout's explosions): PoB's what-if adds no hit for the triggered spell, so it reads them as no change and the
# support rounds never give them a real trial (JUDGE, the wide path, is OFF). They join the hooked trials above, on a group
# whose active skill has the types listed (ANY_ACTIVE: any enabled active skill; PoB's own support rule has already
# decided the candidate). Kept apart from MODEL_HOOKED_SUPPORTS, whose test pins it to the Echo stat's supports
MODEL_ADDED_SUPPORTS: dict[str, tuple[str, ...]] = {
    "SupportElementalDischargePlayer": ("Spell", "Damage"),  # (sup_int.lua: Spell AND Damage)
    "SupportStaticShocksPlayer": ("*",),  # (Damage OR Attack OR CrossbowSkill: any its rule lets in)
    "SupportDeadlyCurrentPlayer": ("*",),  # (Coursing Current: skills which Hit)
    "SupportBattershoutPlayer": ("Warcry",),
    # (MISSING2 U12) its worth is Assumptions.mana_cap's cut, which a what-if doesn't run again: _hooked_picks asks for it
    # only while that cut binds (models.mana_cap_scale < 1): with every use paid it can add nothing
    "SupportAtmosphericManaPlayer": ("Persistent", "Buff"),
    # (MON1, U327: an UNDERCOUNT) a minion's Rage is Assumptions.minion_rage_supports' alone (PoB's Minion Rage box stays 0), so a
    # what-if read Rage I and II on a Spectre, a tamed beast or a Squire as no change, and Rage III as its 10% Attack Speed
    "SupportRagePlayer": ("Minion",), "SupportRagePlayerTwo": ("Minion",), "SupportRagePlayerThree": ("Minion",),
}
ANY_ACTIVE = ("*",)
# Of these, one real trial a group between them: a skill takes one of a family, and each gives at least what the one before
# gives (Rage on Melee Hit 3 / 5 / 5, the last with its Attack Speed)
MODEL_TIERS = {"SupportRagePlayer": ("Rage", 1), "SupportRagePlayerTwo": ("Rage", 2), "SupportRagePlayerThree": ("Rage", 3)}


def self_made(gem: dict | None) -> bool:
    """(OWN_SKILL_TAG's note) Whether a support brings a skill of its own, whose rate only a settled build has right."""
    return bool(gem) and bool(gem.get("support")) and OWN_SKILL_TAG in (gem.get("tags") or ())


HOOKED_SWITCH = "POE2_SEARCH_HOOKED_RESCORE"  # "0" off; ON by default (it does nothing for a build no hooked support fits)
HOOKED_GEMS = 3  # LOW, a search-effort setting: hooked support cases per call that get a real trial
# (SEARCHB50, FRESH1's D90) The other way round: a support that makes its skill WAIT (usage.requirements: Hit and Run's walk before
# each use, the Combo Finishers' Combo, Zerphi's Infamy's Glory ...). OUR models hold the skill to the uses the build can pay
# for; the what-if keeps those models' last word, so it sees the bonus and not the wait: Hit and Run read +18% on a bow it cut
# in half, and taking it out read -29% where the bow really gained +228%. The gem data says which they are (Build.capped_supports),
# no list of names. Each one the group holds is taken out for real, and the best put-ins the what-if likes are put in for real
CAPPED_GEMS = 2  # LOW, a search-effort setting: such put-ins per call that get a real trial
# (MISSING13, U254; R2 and GEMR35) And a support that brings a SKILL OF ITS OWN (Concussive Runes' wave, Runeforged Blades ...: the
# gem data's tag "grants_active_skill"). How often that skill really fires is OUR models' word, an entry's scale they hand the
# engine when the build settles; a what-if puts the support in with no such scale yet, so Path of Building's own rate stays: the
# wave read as if it fired nonstop, the best support of 10 of 18 builds by what-if, x1.4 to x12 on weak ones. Taking one out
# reads right (its scale is there). The best put-ins the what-if likes are put in for real, best first, until the best one left
# no longer beats a support whose number can be believed
OWN_SKILL_TAG = "grants_active_skill"
OWN_SKILL_GEMS = 3  # LOW, a search-effort setting: such put-ins per call that get a real trial


# (SEARCH42; the adaptive search's Phase 1 piece 1.1, THE USER's approval 27 Nov ~02:55: OUR models judge, never the
# quick check alone) The support screen's what-if holds our models' inputs frozen (_scored adds the build's CURRENT model
# output to every case): SPEED5 / SPEED7's Phase 0 (research/adaptive-search-data.md 0.6) read its ranking against our full
# score at -0.56 on 2b75e seed 2 (its top 12 take Spell Echo out: all lose x0.67-0.88 on ours), -0.53 on Ice Shot
# (example 16), 0.61 on Spark (example 14), and all 699 cases <= 0 on 2b75b where ours gives Bleed II x1.082. With
# POE2_SEARCH_JUDGE=1 a gem what-if also returns our models' inputs (models.MODEL_FIELDS), and a support case whose change
# MOVES one (judge_inputs_moved: a rate, chance, cost, duration, count or Life input past JUDGE_TOL; a damage-size input
# only when it turns on or off) gets a real trial on our full score (the group set, our models settled, scored, put back:
# _rescore_model_gems), with the JUDGE_TOP best by what-if. The cases the time guard cuts are counted (judge_log), never
# judged by the screen alone in silence. OFF until its gate set (3 seeds a build, 2b75b-e + examples 14 / 16)
JUDGE_SWITCH = "POE2_SEARCH_JUDGE"
JUDGE_TOP = 4  # LOW, a search-effort setting: the best what-if cases tried whatever the inputs say
JUDGE_TOL = 0.02  # LOW: a model input's relative move that flags a case (a rate / chance / cost input)
JUDGE_SECONDS = 60.0  # LOW, a search-effort setting: the trials' time per call
JUDGE_SHARE = 0.3  # LOW, the same: the trials' share of a task's time so far
JUDGE_SIZE_WORDS = ("DPS", "HitAverage", "Damage", "AverageHit")
# (JUDGE, the tree's keep / revert: SPEED5's 0.6, a node our models value at 0 stays allocated: 2b75e's Marked for
# Sickness, 2b75b's Dependable Ward) In these phases Build.worse first settles our models (judge_settle: Search.resolve)
# and keeps a commit only for a REAL gain on the settled score; a revert's removal (Build.allocate) is settled again, so
# the next node is judged against a settled score too. The tree step's code (tree.py, SEARCH-B's) is unchanged
JUDGE_KEEP_PHASES = ("tree", "tree rebuild")  # (inputs that scale with any damage support: on / off)
# (JUDGE, SEARCH44: the manager's option (iii), 27 Nov, from SEARCH43's calibration POE2T9305 / 9306) Most of the
# screen-vs-ours gap belongs to the SLOT (what removing its current support costs on our models), plus a per-gem part:
# ours ~ screen + a(slot) + b(gem). It fits 2b75e (81.5% of cases within 0.05 ln with a alone) and not 2b75b (28%). So
# each support screen first tries its FIT PROBES (every remove case: a(slot) = ours - screen; the JUDGE_TOP best by
# what-if; JUDGE_FIT_SAMPLE more spread over the what-if order) and adds their residuals to the build's fit tally
# (judge_fit). Once the tally holds JUDGE_FIT_MIN_N cases and at least JUDGE_FIT_SHARE of them fit within JUDGE_FIT_TOL,
# the rest of the flagged cases get a real trial only when screen + a + b is above -JUDGE_FIT_MARGIN (an unseen gem: above
# -JUDGE_FIT_MARGIN - JUDGE_UNSEEN_NET), and a flagged case left untried is scored at its PREDICTED ours (never its raw
# screen gain: 2b75e's 214 false gains); otherwise EVERY flagged case gets a real trial (2b75b's x2.10). Both within the
# time guards above; a time-cut case keeps its what-if and is counted. Off-line on 9306's rows the rule tries 11% of
# 2b75e's cases and keeps its one buried gain (SEARCH43's additive.py)
JUDGE_FIT_SAMPLE = 6  # LOW, a search-effort setting: probe cases beyond the remove cases and the top by what-if
JUDGE_FIT_MIN_N = 8  # LOW: fit cases the tally needs before the rule may be used (until then: every case)
JUDGE_FIT_TOL = 0.05  # LOW (ln of the score): a case "fits" when |ours - (screen + a)| is within this
JUDGE_FIT_SHARE = 0.6  # LOW: the fit share that allows the rule (data: 2b75e 0.815, 2b75b 0.28)
JUDGE_FIT_MARGIN = 0.05  # LOW (ln): a predicted loss smaller than this is still tried
JUDGE_UNSEEN_NET = 0.5  # LOW (ln): a gem with no real trial yet (b unknown) is tried down to -(margin + this)


def uptime_whatif_enabled() -> bool:
    """(MECH118, on loan from SEARCH: the manager 27 Nov 19:41) POE2_UPTIME_WHATIF ("1" on; OFF by default, the manager's
    ruling 28 Nov 12:42: it changes which candidates get a trial, so it is gated, 3 seeds an arm, before any default-on):
    a support what-if (gem_deltas) scores its part-time effects at the shares its own stats give (Build.uptime_whatif:
    Conditions.whatif_factor), not the shares the last conditions round froze."""
    return os.environ.get("POE2_UPTIME_WHATIF", "0") == "1"


# (SEARCH66; scratch/SEARCH66/negscan.py over 109 gates, 979 tasks: steps that keep only gains ended tasks NEGATIVE where
# a losing commit was taken back by hand (re-equip / re-add a group) after a settle had run in between: the settle then
# runs from the trial's state and doesn't land where the build was. Jewels 15 tasks, -40.2 ln (2b75e); persistent 26
# tasks, -7.4 ln; the ascendancy's own case is Tree.SWITCH_SNAPSHOT.) With this switch those take-backs restore a
# snapshot taken before the commit. "0" turns it off (ON by default: a correctness fix).
TAKEBACK_SWITCH = "POE2_SEARCH_SNAPSHOT_TAKEBACK"


def snapshot_takebacks() -> bool:
    """(SEARCH66) A losing commit is taken back by restoring a snapshot; read at call time (a gate arm sets it)."""
    return os.environ.get(TAKEBACK_SWITCH, "1") != "0"


def takeback_snapshot(build: Any) -> Any:
    """(SEARCH66) The snapshot a take-back restores: with the switch on and a build that carries the search's scoring
    state (Build.snapshot_state, as _item_trial_snapshot); None otherwise (the old hand-made take-back)."""
    if snapshot_takebacks() and getattr(build, "snapshot_state", None) is not None:
        return build.snapshot()
    return None


def judge_enabled() -> bool:
    """The switch, read at call time (a gate arm sets it per run)."""
    return os.environ.get(JUDGE_SWITCH, "0") == "1"


def judge_fields() -> list[str]:
    """Our models' inputs a judged what-if returns (models.MODEL_FIELDS, less FullDPS: the fight's length only)."""
    from builder.search.models import MODEL_FIELDS

    return [f for f in MODEL_FIELDS if f != "FullDPS"]


def judge_inputs_moved(base: dict, stats: dict, fields: list[str]) -> list[str]:
    """The model inputs a what-if's stats move from the build's: turned on or off, or (not a damage-size input) moved
    past JUDGE_TOL of the larger. Non-numbers are compared as they are."""
    moved = []
    for field in fields:
        a, b = base.get(field), stats.get(field)
        if a == b:
            continue
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a or 0, b or 0)):
            moved.append(field)
            continue
        a, b = float(a or 0), float(b or 0)
        if (a == 0) != (b == 0):
            moved.append(field)
        elif not any(w in field for w in JUDGE_SIZE_WORDS) and abs(b - a) > JUDGE_TOL * max(abs(a), abs(b)):
            moved.append(field)
    return moved


def hooked_rescore_enabled() -> bool:
    return os.environ.get(HOOKED_SWITCH, "1") == "1"


# (SEARCH40; SEARCH39's item 2, the manager's 24 Nov 12:53 ruling: a close-calls real trial, OFF until a gate) An item
# what-if keeps the assumption mods of the last resolve: 10 of Tempest Bell's 29 moved on the real swap (the boss's Shock /
# Chill / Light Stun, the DPS factors, Glory shares; POE2T7490: what-if -0.94 ln, -0.41 for Ice Shot vs the real swap).
# _rescore_model_items re-scores only candidates whose TEXT a model reads (or a jewel holder). With the switch on, the best
# CLOSE_CALLS_TOP of the rest whose what-if lies within CLOSE_CALLS_LN of the current score (above or below: where the stale
# models can flip a decision) get the same real trial (equip, re-apply the models, score, put back). Time-guarded like
# the gem rescore (CLOSE_CALLS_SECONDS a call, CLOSE_CALLS_SHARE of a task's time so far, none after the hard stop)
# (SEARCH65; SEARCHB22's find via the manager 6 Dec 03:26, POE2T12909 / 12910 rounds 3-4: after a settle, a what-if
# re-equipping the item ALREADY in Flask 1 scored -0.02593 below the settled score, so the gear step couldn't see a change
# worth under ~2.6% there) An item what-if a model reads gets a real trial (_rescore_model_items, _rescore_close_calls):
# it re-applied the ASSUMPTIONS only (reassume = Assumptions.apply), not the conditions, the press sync or the uptime
# weights the build was settled with (Search.settle), and afterwards put the old score back by hand, leaving PoB and the
# models in that re-applied state: every later what-if read it against the settled score. Now a trial settles as the
# build was settled (gem_settle = Search.settle, as the gem trials do), and after the trials the build is settled again
# and, if its score moved, its snapshot from before the trials is restored (as _rescore_model_gems does). =0: the old
# reassume path (still with the snapshot restore)
ITEM_TRIAL_SETTLE = os.environ.get("POE2_SEARCH_ITEM_TRIAL_SETTLE", "1") != "0"
CLOSE_CALLS_SWITCH = "POE2_SEARCH_CLOSE_CALLS"  # "1" on; OFF by default until its gate set
CLOSE_CALLS_TOP = 2  # LOW, a search-effort setting (the manager: "the best 1-2 candidates")
CLOSE_CALLS_LN = 1.0  # LOW, the same: the observed what-if gaps were 0.41-0.94 ln (POE2T7490)
CLOSE_CALLS_SECONDS = 15.0  # LOW, the same as GEM_RESCORE_SECONDS
CLOSE_CALLS_SHARE = 0.1  # LOW, the same as GEM_RESCORE_SHARE


def close_calls_enabled() -> bool:
    """The switch, read at call time (a gate arm sets it per run)."""
    return os.environ.get(CLOSE_CALLS_SWITCH, "0") == "1"


def gem_rescore_enabled() -> bool:
    """The switch, read at call time (a gate arm sets it per run)."""
    return os.environ.get(GEM_RESCORE_SWITCH, "0") == "1"


_MODEL_SOURCE: list[str] = []  # the models, conditions and assumptions modules' source, read once a process


def _model_named_supports(ctx: Context) -> set[str]:
    """The supports model_valued_supports names without the live condition check."""
    import inspect

    from builder.ledger import gem_stat_entries
    from builder.search import assumptions as assumptions_module
    from builder.search import conditions as conditions_module
    from builder.search import models

    named: set[str] = set(models.META_SUPPORTS)
    for entry in gem_stat_entries():
        if entry.raw.get("support"):
            skills = entry.raw.get("skill") or []
            named.update([skills] if isinstance(skills, str) else skills)
    if not _MODEL_SOURCE:
        _MODEL_SOURCE.append("".join(inspect.getsource(m) for m in (models, conditions_module, assumptions_module)))
    text = _MODEL_SOURCE[0]
    for name, gem in ctx.gems.items():
        effect = gem.get("grantedEffectId")
        if gem.get("support") and (f'"{name}"' in text or (effect and f'"{effect}"' in text)):
            named.add(name)
    named.add("")  # (never empty once read)
    return named


def model_valued_supports(ctx: Context, conditions: Any = None) -> Callable[[str], bool]:
    """Whether our models may value a support gem past its PoB part: GEM's gem_stat support entries (the ledger), the meta
    Energy supports (models.META_SUPPORTS), any support whose name or granted effect id the models, conditions or
    assumptions code names (a support-name constant such as CADENCE_SUPPORTS, conditions.HER_DECLARATION; also a name in
    a comment there: a wider net costs only a trial), and, live, a support whose description could turn on a condition
    that is off now or raise a charge count (conditions.would_enable, as Gems.discover). LABELLED: a search-effort net,
    not a list of every model; the RESCORE_GEMS best what-ifs are tried whatever it says."""
    named: set[str] = set()

    def valued(name: str) -> bool:
        if not named:  # (once, at the first rescore: the scan reads the three modules' source)
            named.update(_model_named_supports(ctx))
        if name in named:
            return True
        if conditions is None:
            return False
        return bool(conditions.would_enable((ctx.gems.get(name) or {}).get("description") or ""))

    return valued


class OutOfTime(Exception):
    """Raised once, at the first evaluation after `Build.stop_at`: a search step that doesn't watch
    the deadline itself (or watches it only between long trials) stops there. Search.run catches it
    and keeps the best build it holds, so a task ends on time with what it has."""


def ascendancy_passive_ids(build: Any) -> set[int]:
    """(FIXUP10; ITEMS25's allocatedNodes class) The allocated ASCENDANCY passives' ids. bridge.allocatedNodes is the tree
    search's removable list and leaves them out on purpose (`not node.ascendancyName`), so a reader that means "every
    passive the build holds" adds these from the facts' passives (every allocNodes entry, each with its ascendancy).
    The ascendancy's start node is no passive anyone picks or bans: left out like allocatedNodes leaves the class start."""
    return {p["id"] for p in build.call("facts", fields=[]).get("passives") or []
            if p.get("ascendancy") and p.get("type") != "AscendClassStart"}


def held_passive_ids(build: Any) -> set[int]:
    """(FIXUP10) Every passive the build holds that a point or an ascendancy point bought: the tree search's removable list
    (bridge.allocatedNodes: no class start, no item-granted passive) plus the ascendancy passives. For a ban check and for
    the 'did the structure change' snapshots (focus.fingerprint, inner.granted_state), which were blind to an ascendancy
    change."""
    return {n["id"] for n in build.call("allocatedNodes")["nodes"]} | ascendancy_passive_ids(build)


OVER_TRACES = 5

# (SEARCH56) Build.snapshot / restore carry the values the models set on the build object (Build.carried): ON by default;
# POE2_SEARCH_CARRY=0 for the before arm of a gate pair (the old snapshot: XML + scoring state only)
CARRY = os.environ.get("POE2_SEARCH_CARRY", "1") != "0"


def _carry_copy(value: Any) -> Any:
    """A deep copy for Build.carried (plain numbers, strings and containers of them on every build read so far); a value
    deepcopy can't take is copied one level, else kept as it is."""
    if isinstance(value, (int, float, str, bool, type(None))):
        return value
    try:
        return copy.deepcopy(value)
    except Exception:  # noqa: BLE001 (a copy, never a reason to lose the state)
        try:
            return copy.copy(value)
        except Exception:  # noqa: BLE001
            return value



# (SEARCHB49 row 2; THE USER's Ice Shot request, POE2T37298 / 37376) What a real trial costs. An item what-if a damage model
# reads gets up to three real trials (the item put on, the whole build settled, the old item back, settled again), "always
# tried" whatever the step's time. They were 1-4 s each when that was written. On this build ONE took 47-59 s (under the
# profiler) where the slot's whole time was 4 s: the bare gear step's 60 s went on the amulet, and the rings, belt, bow and
# quiver stayed plain white. So a trial is priced first, from the build's last settles (each trial needs one, the put-back
# one more), and doesn't start when it can't end before the step's own end; one that starts with no price known, or takes
# longer than its price, is cut there and the build put straight back from its snapshot. Either way the what-if stands, as
# for every case that gets no trial. The same price is asked before the support trials and the advice's. A step with no end
# of its own, and a build that hasn't settled yet, are as before. POE2_SEARCH_TRIAL_PRICED=0: as before
TRIAL_PRICED = os.environ.get("POE2_SEARCH_TRIAL_PRICED", "1") != "0"
SETTLES_KEPT = 4  # (the last settles whose middle one is the price: a settle's time depends on what changed)
TRIAL_GRACE = 5.0  # (LOW, a time bound: how far past its step's end a trial already begun may run before it is cut)


def note_settle(build: Any, seconds: float, changed: bool = True) -> None:
    """One settle's seconds, for settle_price. One that changed nothing says nothing of a trial's (POE2T37390: four of 0.3-3.7 s, inside
    the skill choice, hid the 12 s one before them), so it is kept only until one that did."""
    log = getattr(build, "settle_log", None)
    if log is not None and (changed or not log):
        log.append(max(0.0, seconds))
        del log[:-SETTLES_KEPT]


def note_trial(build: Any, seconds: float) -> None:
    """One whole resolve's seconds (the settle, then the main group's skill chosen again: Search.resolve), for trial_price."""
    log = getattr(build, "trial_log", None)
    if log is not None:
        log.append(max(0.0, seconds))
        del log[:-SETTLES_KEPT]


def _middle(log: list[float]) -> float:
    """The middle time (the upper of two): one slow settle doesn't set the price. By the mean, a 14 s one among three of about 1 s
    refused 28 real trials that fitted, and the finish of an Ice Shot request ended at two thirds of its DPS
    (POE2T37392 / 37396)."""
    return sorted(log)[len(log) // 2]


def settle_price(build: Any) -> float:
    """What a settle of this build costs now: the middle one of its last SETTLES_KEPT, in seconds (0.0: none measured)."""
    log = getattr(build, "settle_log", None)
    return _middle(log) if TRIAL_PRICED and log else 0.0


def trial_price(build: Any) -> float:
    """What a gem trial costs now: the middle one of the last whole resolves (POE2T37390: 20 s where the settle in it took 12); a settle's
    price until one was made (0.0: neither measured)."""
    log = getattr(build, "trial_log", None)
    return _middle(log) if TRIAL_PRICED and log else settle_price(build)


def trials_that_fit(build: Any, seconds: float, gems: bool = False) -> int | None:
    """How many real trials end within `seconds` (None: not known, or no end). An item trial is a settle, and one more puts the build back;
    `gems`: a gem trial, a whole resolve, taken back from its snapshot (Gems.trial_new_group)."""
    price = trial_price(build) if gems else settle_price(build)
    if price <= 0 or not math.isfinite(seconds):
        return None
    fit = max(0, int(seconds / price) - (0 if gems else 1))
    if not fit:  # (AUDIT110 A67-571: the finish says what the refused ones were priced at, not only today's price)
        build.trials_refused_at = max(price, getattr(build, "trials_refused_at", 0.0))
    return fit


def tries_end(build: Any, deadline: float) -> float:
    """When a step ending at `deadline` stops trying, so what it found can still be put in: a trial's price before the end; the middle of the
    time left where no price is known."""
    now, price = clock.now(), trial_price(build)
    return max(now, deadline - 1.2 * price) if price > 0 else now + 0.5 * max(0.0, deadline - now)


def can_resolve(build: Any) -> bool:
    """Whether one more whole resolve ends before the step's hard stop (Build.stop_at); True where either isn't known."""
    price, stop = trial_price(build), getattr(build, "stop_at", None)
    return price <= 0 or stop is None or clock.now() + price <= stop


def first_trial_fits(build: Any, limit: float) -> bool:
    """(AUDIT110 A67-569) May a call that gives its real trials `limit` seconds (15 s and a share of the task) start? Where one trial
    costs more than that, the first still runs if it ends before the step does, as it did before trials were priced: a skill only our
    models value would stand on its quick score on every build whose settle takes over 7.5 s (THE USER's own: about 12 s)."""
    if trials_that_fit(build, limit) != 0:
        return True
    ends = [e for e in (getattr(build, "gem_trial_deadline", None), getattr(build, "stop_at", None)) if e is not None]
    return not ends or trials_that_fit(build, min(ends) - clock.now()) != 0


def _trial_settle(build: Any) -> None:
    """(SEARCH65, ITEM_TRIAL_SETTLE) An item trial's models and conditions read as the build's own settle reads them
    (gem_settle = Search.settle); the assumptions alone (reassume) without one or with the switch off."""
    settle = getattr(build, "gem_settle", None)
    if ITEM_TRIAL_SETTLE and settle is not None:
        settle()
    else:
        build.reassume()


def _item_trial_snapshot(build: Any) -> dict | None:
    """(SEARCH65) The build's snapshot before item trials, when it carries the search's scoring state to restore."""
    return build.snapshot() if getattr(build, "snapshot_state", None) is not None else None


def quiet_build(build: Any, action: Callable[[], Any]) -> None:
    """(SEARCH67; AUDIT63 A63-6, as SEARCH65's Gems._quiet in c1349781) Run `action` (a put-back) with the build's progress
    report and its stop time held off: a cancelled task's report raises Cancelled at every later evaluation (Build.tick)
    and a passed stop_at raises OutOfTime, so a put-back after either must not report. Both are restored after."""
    saved = (getattr(build, "report", None), getattr(build, "stop_at", None))
    try:
        if hasattr(build, "report"):
            build.report = None
        if hasattr(build, "stop_at"):
            build.stop_at = None
        action()
    finally:
        if hasattr(build, "report"):
            build.report = saved[0]
        if hasattr(build, "stop_at"):
            build.stop_at = saved[1]


@contextmanager
def unstopped(build: Any) -> Iterator[None]:
    """(SEARCHB51, A67-586 / A67-587) The build's hard stop held off while a piece of work of known size ends: one set of supports put in and
    settled, the open passive points spent. Its report stays: THE USER's Stop still ends it."""
    armed = getattr(build, "stop_at", None)
    if armed is not None:
        build.stop_at = None
    try:
        yield
    finally:
        if armed is not None:
            build.stop_at = armed


def _after_item_trials(build: Any, before: tuple[float, dict], snap: dict | None) -> None:
    """(SEARCH65) After item trials, the old items back: the build settled again (_trial_settle). With a snapshot, read
    again, and if its score moved from before the trials (a settle that doesn't land where the build was) the snapshot
    is restored, so every later what-if reads the settled state the build's score belongs to. Without one (a build with
    no search state), its numbers from before are put back, as before.
    (SEARCH67; AUDIT63 A63-6) A cancel or a passed stop time (or any error) inside the settle or the read restores the
    snapshot quietly (quiet_build) before the exception goes on: the build is left in the settled state it had before
    the trials, never in a half-settled trial state that a later `except Cancelled: pass` would deliver."""
    try:
        _trial_settle(build)
        if snap is None:
            build.score, build.stats = before
            return
        build.refresh()
    except BaseException:
        if snap is None:
            build.score, build.stats = before
        else:
            build.item_rescore_restores = getattr(build, "item_rescore_restores", 0) + 1
            quiet_build(build, lambda: build.restore(snap))
        raise
    if abs(build.score - before[0]) > EPSILON:
        build.item_rescore_restores = getattr(build, "item_rescore_restores", 0) + 1
        build.restore(snap)

# (SEARCH71) _rescore_model_items' capped-pool trials: an item line naming a pool the cost cut reads.
# POE2_SEARCH_CAPPED_POOL_TRIALS=0: old (no trial for them).
CAPPED_POOL_TRIALS = os.environ.get("POE2_SEARCH_CAPPED_POOL_TRIALS", "1") != "0"
# (SEARCHB26; GGG2 via the manager 11 Dec 03:48: no search result had ANY flask) A flask / charm what-if (Gear.deltas)
# carries the slot's on / off state ("active") and the search's own flask recovery ("extra": Gear.recovery_stats,
# FlaskManaRecoveryRate / FlaskLifeRecoveryRate), which Gear.put sets on a commit. The real trial below equipped the raw
# alone: the flask read with no recovery, so a Mana flask on a Mana-capped build never lifted the cut. bt9 (POE2T17071:
# Essence Drain at x0.519 of its use rate): the screen read every Mana flask -0.00044 (never tried), while put + settle +
# the gate's finished scoring read an Ultimate Mana Flask x1.284 DPS (score -10.365 -> -8.223), Transcendent x1.261,
# Gargantuan x1.169. With the switch the trial equips the case as Gear.put would (its "active", its "extra" merged into
# extra_stats for the trial) and puts the old item back with its own on / off state. POE2_SEARCH_FLASK_TRIALS=0: old.
FLASK_TRIALS = os.environ.get("POE2_SEARCH_FLASK_TRIALS", "1") != "0"
POOL_LINE = re.compile(r"\bmana\b|\blife\b|energy shield|\bcosts?\b", re.I)
# (SEARCHB27; the manager 11 Dec 05:41: "every unique flask reads exactly +0.00000 on the screen") The real trials went to
# the RESCORE_TOP best cases BY WHAT-IF. On a build whose main skill is cut to what its pools pay (mana_cap_scale < 1) the
# what-if can't see the cut move (it re-runs only at a resolve), so every Mana flask, plain and unique, read exactly the
# current score, and the top 3 were simply the first 3 in the list: the plain bases, offered before the uniques. The
# uniques never got a trial and kept that +0 (POE2T17081, bt9 Flask 2: what-if +0 for all six; the trials gave Ultimate /
# Transcendent / Gargantuan +2.23 / +2.08 / +1.46 and the three uniques stayed +0; forced in, Uhtred's Chalice x1.440 DPS,
# Melting Maelstrom x1.191, Lavianga's Spirits x1.045, POE2T17076). With the switch a call's flask / charm cases
# (Gear.deltas' cases carry "active", their part-time off copies too) get a trial each, up to FLASK_RESCORE_TOP; other
# cases keep RESCORE_TOP. A flask slot offers a few bases and uniques, so the cost is a few more trials per flask slot
# visit, only where a model reads the item or the pool cut is on. POE2_SEARCH_FLASK_RESCORE_ALL=0: old.
FLASK_RESCORE_ALL = os.environ.get("POE2_SEARCH_FLASK_RESCORE_ALL", "1") != "0"
FLASK_RESCORE_TOP = 16  # (LOW, a search-effort bound: a flask / charm slot's candidates plus their off copies)
# (SEARCHB27; the manager's Q2 ruling) Any slot: up to TIED_TOP cases whose what-if TIES with the last of the RESCORE_TOP
# trials (within TIE_LN) also get a trial, as the extra flask trials do (none started past the slot's deadline). Before,
# list order decided which of them was tried. Measured on the gear slots (tools: scratch/searchb27/tieprobe.py): bt9
# POE2T17088 0 of 10 slots; bt6 POE2T17089 1 of 10 (Boots, 2 at the cut); bt02 POE2T17090 4 of 10 (Body Armour 14, Gloves
# 3, Boots 31, Ring 1 4 at the cut, mostly at the base score: the what-if sees nothing of them). Each trial costs a
# settle (~9 s on bt9), and before its deadline a slot's trials take time the later slots lose, so OFF until gated
# ("1" on); TIED_TOP = 3 (LOW, a search-effort bound).
TIED_TRIALS = os.environ.get("POE2_SEARCH_TIED_TRIALS", "0") == "1"
# (SEARCHB47 row 1; THE USER's Ice Shot request, POE2T37276) A main skill whose Mana (or Life) can't pay its full pace is
# held to the share it pays by a DPS line PoB keeps through every what-if (Assumptions.mana_cap; Ice Shot under a required
# Mind Over Matter: x0.199). So a support that costs less, or moves the cost to Life, read no gain at all, one that costs
# more read its whole damage, lost its real trial, and used up the round's few: 230 what-ifs and 32 s of supports left Ice
# Shot at the 7.2 DPS it started with, Lightning Arrow at 5.3. Each support what-if of a capped main is now read at the
# share its OWN cost and recovery would pay (`cap_factor`). It only orders the moves: a support still stays in on its
# settled score. (MISSING13, U258) So is every item, passive and rune what-if since 26 Dec. POE2_SEARCH_CAPPED_WHATIF=0: before.
CAPPED_WHATIF = os.environ.get("POE2_SEARCH_CAPPED_WHATIF", "1") != "0"
# (MISSING13, U259: Build._kept_alive) POE2_SEARCH_MINION_LIFE_WHATIF=0: before
MINION_LIFE_WHATIF = os.environ.get("POE2_SEARCH_MINION_LIFE_WHATIF", "1") != "0"
MINION_POOL = ("Minion.Life", "Minion.EnergyShield")
CAPPED_MIN = 0.01  # (LOW: a main held under one use in a hundred gives no figure to scale; COST_CAP_GAP steers those)


def cap_factor(cut: float, now: dict, case: dict) -> float:
    """What a what-if's main-skill damage is to be multiplied by: the share of its costs the case would pay over the share
    held now (`cut`). Both by objective.sustain (each pool's recovery over its cost a second); what `cut` holds beside
    that (the starting pool spread over the fight, the boss's damage on the pool) is kept as it is. 1 where `sustain` reads
    no cost short now: then the cut comes from something it doesn't hold."""
    from builder.search.objective import sustain

    paid = sustain(now)[0]
    return min(max(sustain(case)[0] + cut - paid, 0.0), 1.0) / cut if paid < 1.0 else 1.0


TIE_LN = 1e-9
TIED_TOP = 3


OFFHAND_SLOTS = ("Weapon 2", "Weapon 2 Swap")  # (FIXUP3: Build.offhand_follow)

class Build:
    def __init__(self, engine: Any, ctx: Context, objective: Objective, report: Callable | None = None,
                 label: str = "") -> None:
        self.engine = engine
        self.ctx = ctx
        self.objective = objective
        self.report = report
        self.label = label
        self.stats: dict = {}
        self.score = -math.inf
        self.evals = 0
        # (COV34, the manager 15:45) Way of the Stonefist: None = not read since the tree last changed (call)
        self._stonefist: bool | None = None
        self.commits = 0
        self.started = clock.now()
        self.phase = "setup"
        self._last_report = 0.0
        # What the search put in each item slot, for prices and the result
        self.equipped: dict[str, ItemOption] = {}
        self.alloy_raws: dict[str, float] = {}  # (SEARCH29) the Alloy rares Gear made: alloys.alloy_key(raw) -> alloy_scale
        self.locked_slots: set[str] = set()
        self.reverts: dict[str, int] = {}  # phase -> commits undone because the score fell
        self.after_load: list = []  # called after every reload, before the score is refreshed
        # The scoring state that lives outside PoB's XML (the objective's weights and factors, the assumed mods, the
        # uptime weights): the search registers a (get, put) pair, and every snapshot keeps it, every restore puts it
        # back before the after_load hooks. Without it a restore gave back the XML under the current weights, not the
        # snapshot's score: finalize's supports guard ended 0.021-0.033 ln under its snapshot in POE2T730-732 (SEARCH2)
        self.snapshot_state: tuple[Callable[[], Any], Callable[[Any], None]] | None = None
        # Restore drift: a restore's score minus its snapshot's (count of restores, those off by more than EPSILON,
        # their sum and the worst), in the task events: a search must get back the score it kept
        self.restores = 0
        self.drifts: list[float] = []
        # Where a commit first took the tree over the level's points (SEARCH8, Defect C: which step leaks), the calling
        # functions innermost last, at most OVER_TRACES of them
        self.over_budget: list[str] = []
        # Stats PoB doesn't calculate, added to every result before scoring (flask recovery per
        # second, builder/search/flasks.py); what-if cases may override them with an "extra" entry
        self.extra_stats: dict = {}
        # Runes in character rune slots (Martial Artist's Runic Meridians; bridge.characterRunes): slot -> (rune, price)
        self.character_runes: dict[str, tuple[str, float]] = {}
        # (ITEMS22) Summon Squire's OWN items (gear.squire_gear_round; bridge.setSquireGear): slot -> ItemOption. PoB's XML
        # doesn't hold them: call() puts them back in the bridge after every loadXml
        self.squire_gear: dict[str, ItemOption] = {}
        # (ITEMS24) Prospero's Coins worn (builder/search/coins.py: coin_round): [{"mod", "lines", "gain", "note"}], their
        # lines PoB's custom modifier lines; call() puts them back after every loadXml / resetConfig
        self.coins: list[dict] = []
        # The request's boss for models reading it from the stats ({"_boss": name}; inner.boss_stats), on every result
        self.boss_stats: dict = {}
        # (MISSING6, U104: both_halves) a balanced search's side ("boss" / "map"; None between two) and the call that goes
        # back to one; both None: one state, as before
        self.enemy_side: str | None = None
        self.enter_side: Callable[[str], None] | None = None
        # Life / Mana recovery a second from the sources PoB gives per event or not at all (kills, Remnants, charms,
        # Warcry / Heavy Stun / Ignite / Shock events, charges and Glory spent: recovery.FIELDS), set by
        # Assumptions.life_mana_income on every refresh (MECHC12); merged into every result like extra_stats so the
        # sustain and recovery checks count them (SEARCH12; the user's rule, 12 Nov: every recovery source counts)
        self.recovery_sources: dict = {}
        # The what-if limit: re-scoring item moves a model reads (set by the search; see item_deltas)
        self.reassume: Callable[[], Any] | None = None  # re-applies the custom models to the current build
        self.rescored = 0  # item candidates re-scored with a real trial
        self.close_rescored = 0  # (SEARCH40) of those, the close calls (CLOSE_CALLS_SWITCH)
        self.close_seconds = 0.0  # (SEARCH40) the close calls' time so far (CLOSE_CALLS_SHARE)
        # (SEARCHB5) The support what-ifs' real trials (gem_deltas, GEM_RESCORE_SWITCH): `model_gem(name)` says whether a
        # model values the gem, `gem_settle()` settles the conditions and models after a change (Search.settle); both set
        # by the search. Counts and the last trials (gem, what-if, real) for reading a run
        self.model_gem: Callable[[str], bool] | None = None
        self.gem_settle: Callable[[], Any] | None = None
        self.gem_rescored = 0
        self.gem_rescore_restores = 0
        self.item_rescore_restores = 0  # (SEARCH65) item trials after which the build's snapshot was put back
        self.gem_rescore_log: list[dict] = []
        self.gem_rescore_seconds = 0.0  # the trials' time so far (GEM_RESCORE_SHARE)
        self.judge_seconds = 0.0  # (JUDGE) the judge's trials' time so far (JUDGE_SHARE)
        self.judge_log: list[dict] = []  # (JUDGE) one row a support screen: cases, flagged, tried, cut, seconds
        self.judge_settle: Callable[[], Any] | None = None  # (JUDGE) the search's settle (Search.resolve)
        self.judge_keeps = {"judged": 0, "reverted": 0, "seconds": 0.0}  # (JUDGE) the tree's keep / revert
        self.judge_fit = {"n": 0, "fit": 0}  # (JUDGE, SEARCH44) this build's slot-offset fit tally (JUDGE_FIT_*)
        self._gem_trial = False
        # (MECH118, on loan from SEARCH) the part-time effects' shares in a support what-if (uptime_whatif_enabled):
        # `uptime_whatif(stats)` the uptime factor's change, `uptime_whatif_fields()` the PoB fields it reads; set by
        # the search (Search.__init__: Conditions.whatif_factor / whatif_fields)
        self.uptime_whatif: Callable[[dict], float] | None = None
        self.uptime_whatif_fields: Callable[[], list[str]] | None = None
        self._uptime_reweigh = False
        self.stopped = False  # the hard stop has fired (tick): no rescore trials in the wrap-up after it
        self._model_texts: tuple[int, list[str]] = (-1, [])
        # The hard stop (Search.run sets it a little past the task's deadline): every step used to
        # finish its own trials first, so a 600 s gate run took about 966 s (MECH15's runs, 8 Nov)
        self.stop_at: float | None = None
        self.item_trial_deadline: float | None = None  # (SEARCHB27, A67-142: _rescore_model_items' extra trials)
        self.settle_log: list[float] = []  # (SEARCHB49, TRIAL_PRICED: the last settles' seconds)
        self.trial_log: list[float] = []  # (SEARCHB49: the last whole resolves' seconds)
        self.trials_unpaid = self.trials_cut = 0  # (SEARCHB49: real trials left out for their price / cut at their step's end)
        self.trials_refused_at = 0.0  # (and the highest price one was left out at)
        # (PERF191 row 3, inner.PROMISE) finalize's time promise: past it EVERY evaluation raises OutOfTime (not once, as
        # stop_at), so a step that catches one stop and goes on still ends; the promise clears it and delivers its mark
        self.promise_end: float | None = None
        self.gem_trial_deadline: float | None = None  # (ROLES15: the supports window, Gems.support_window)

    def judging_keeps(self) -> bool:
        """(JUDGE) Whether this phase's keep / revert is judged on the settled score (JUDGE_KEEP_PHASES)."""
        return (judge_enabled() and self.phase in JUDGE_KEEP_PHASES and self.judge_settle is not None
                and not getattr(self, "_gem_trial", False))

    def _judge_settle(self) -> None:
        started = clock.now()
        try:
            self.judge_settle()
        finally:
            self.judge_keeps["seconds"] += clock.now() - started

    def worse(self, before: float, tolerance: float | None = None) -> bool:
        """After a commit a what-if said would gain: True (and counted) if it lost instead. (JUDGE, in its phases: our
        models settled first, and True unless the settled score really gained.) A loss is one past `tolerance` (default
        EPSILON, or SETTLE_NOISE with WORSE_NOISE on: SEARCH57)."""
        if self.judging_keeps():
            self._judge_settle()
            self.judge_keeps["judged"] += 1
            if self.score <= before + EPSILON:
                self.judge_keeps["reverted"] += 1
                self.reverts[self.phase] = self.reverts.get(self.phase, 0) + 1
                return True
            return False
        if tolerance is None:
            tolerance = SETTLE_NOISE if WORSE_NOISE else EPSILON
        if self.score < before - tolerance:
            self.reverts[self.phase] = self.reverts.get(self.phase, 0) + 1
            return True
        return False

    # Engine access -----------------------------------------------------------------------------

    def call(self, method: str, **kwargs: Any) -> Any:
        # Way of the Stonefist (COV34; the manager 15:45 allowed COV-A this hook): with the Martial Artist notable
        # allocated, equipped gloves are Fists of Stone with transformed mods (builder/search/stonefist.py), so the
        # Gloves item of an "equip" or "itemDeltas" call goes to PoB transformed; allocating or removing the notable
        # re-equips the gloves the other way. The item bought stays the plain one (self.equipped keeps it).
        if method in ("loadXml", "newBuild", "setClass"):
            self._stonefist = None
        if method in ("loadXml", "newBuild"):  # (FIXUP4, AUDIT99 A67-384: the bridge's stash starts empty too)
            self.__dict__["offhand_set_aside"] = {}
        if method in ("equip", "itemDeltas") and self._has_stonefist():
            from builder.search import stonefist

            kwargs = stonefist.item_kwargs(method, kwargs, self.ctx.data.mods)
        try:
            result = self._dispatch(method, kwargs)
        except PobError as error:
            if RECALC_FAILED in str(error) and RECALC_AS_CANDIDATE:
                return self._recalc_failed(method, kwargs, error)
            if self._preview_reinstall(error):
                try:
                    result = self._dispatch(method, kwargs)
                except PobError as again:
                    result = self._skip_unloadable(method, kwargs, again)
            else:
                result = self._skip_unloadable(method, kwargs, error)
        if method == "useRates":  # (MISSING11, U182: each skill's readings remember whose they are)
            result = traced.rows(result, kwargs)
        elif method == "setRates":  # (and each of a skill's stat sets)
            result = traced.sets(result, kwargs)
        elif method == "minionSkillHit":  # (and a minion's other skills)
            result = traced.minion(result, kwargs)
        elif method == "stats":  # (and the build's own output)
            result = traced.output(result)
            if (lived := getattr(self, "lived_uses", None)) is not None and "enemySkillTime" in result:
                result = {**result, lived_hits.FIELD: lived}  # (MISSING13, U272: it goes where the boss's pace goes)
        if method == "loadXml" and getattr(self, "squire_gear", None):  # (ITEMS22: the bridge's load cleared them)
            for slot, option in sorted(self.squire_gear.items()):
                self._dispatch("setSquireGear", {"slot": slot, "raw": squire.his_item(option.raw), "fields": []})
        if method in ("loadXml", "resetConfig") and getattr(self, "coins", None):  # (ITEMS24: they reset customMods)
            from builder.search import coins

            self._dispatch("setConfig", {"vars": {"customMods": coins.custom_text(self.coins)}, "fields": []})
        if method == "allocate" and self._stonefist_toggled(kwargs):
            gloves = self.equipped.get("Gloves") if hasattr(self, "equipped") else None
            if gloves is not None and gloves.raw:
                result = self.call("equip", slot="Gloves", raw=gloves.raw, fields=kwargs.get("fields") or [])
        return result

    def _dispatch(self, method: str, kwargs: dict) -> Any:
        """The engine call itself (R10 NEWD1's 1.0 Duelist / Master at Arms detour when it applies)."""
        if method in ("setClass", "newBuild", "loadXml") or getattr(self, "virtual_ascendancy", None) is not None:
            # (R10 NEWD1) the 1.0 Duelist / Master at Arms: PoB 0.5 has neither; builder/preview/master_at_arms.py
            # sends a Mercenary (the same start) and reads the Duelist back, its nodes applied by the tool
            from builder.preview import master_at_arms

            kwargs = master_at_arms.before_call(self, method, kwargs)
            return master_at_arms.after_call(self, method, self.engine.call(method, **kwargs))
        return self.engine.call(method, **kwargs)

    def _recalc_failed(self, method: str, kwargs: dict, error: BaseException) -> dict:
        """(PARSE2; the manager 13 Dec 16:37: "a wrong number is worse than a stopped call", and a raised recalculation
        is THAT CANDIDATE failing, never the run) PoB's calculation failed after this change (the bridge's recalc raises
        what PoB's OnFrame used to swallow, leaving the last good numbers). Counted in self.recalc_failed ({reason: n},
        the result's note: recalc_failed_row) and answered as a candidate with no damage (every asked field 0), so a
        trial rejects it and puts its old state back, as for any worse candidate. An equip is already undone by the
        bridge (the old item back, PoB's numbers good); any other change stays in PoB until the caller undoes it (a
        caller that keeps it reads 0 from then on: the lower reading, never a wrong number). (AUDIT93 A67-300) The bridge
        now refuses every read while such a change stands (BRIDGE_STALE: before, stats / outputAll answered the last good
        build's numbers for it), so a read lands here too: RecalcFailedAnswer, empty for the reader's own keys.
        POE2_SEARCH_RECALC_AS_CANDIDATE=0: raised as before."""
        text = str(error)
        reason = text[text.find(RECALC_FAILED) + len(RECALC_FAILED):]
        reason = re.sub(r"^\s*\([^)]*\)\s*:?", "", reason)  # (the bridge's "(its numbers stayed ...):")
        reason = re.sub(r"\^\d", "", reason).split("\n")
        reason = next((line.strip() for line in reason if line.strip() and not line.strip().startswith("Error")), "?")[:160]
        key = f"{method}: {reason}"
        counts = self.__dict__.setdefault("recalc_failed", {})
        counts[key] = counts.get(key, 0) + 1
        # (a load, or a new group whose index the answer would have named: no candidate answer stands in; raised,
        # counted)
        if method in RECALC_RAISED or (method == "setGroup" and kwargs.get("index") is None):
            raise error
        fields = kwargs.get("fields") or getattr(getattr(self, "objective", None), "fields", None) or []
        stats = {f: 0.0 for f in fields}
        return RecalcFailedAnswer({"seconds": 0.0, "stats": stats, "recalcFailed": reason, "results": [],
                                   "group": kwargs.get("index")})

    def _skip_unloadable(self, method: str, kwargs: dict, error: BaseException) -> Any:
        """(SEARCH73; FASTA2's POE2T17783 / 17784 via the manager 10 Dec 14:59: "finalize must never ask PoB for a gem PoB
        can't load") A what-if batch (gemDeltas) that fails on "unknown gem <name>" after the preview reinstall (or
        with the preview off) is sent again without that gem's cases, as often as names fail. Each dropped case reads
        UNLOADABLE_RESULT (no damage: NO_DAMAGE_OFFSET, so no step ever picks it) and is counted in
        self.unloadable_gems ({name: cases}). Any other method or error: raised as before (a commit of an unknown gem
        stays an error). POE2_SEARCH_SKIP_UNLOADABLE=0: off."""
        cases = list(kwargs.get("cases") or [])
        if method != "gemDeltas" or not SKIP_UNLOADABLE or not cases:
            raise error
        dropped: dict[int, str] = {}
        while True:
            match = UNKNOWN_GEM.search(str(error))
            name = match.group(1).strip() if match else None
            hit = [i for i, case in enumerate(cases) if i not in dropped and name is not None and unloadable_case(case, name)]
            if not hit:
                raise error
            for i in hit:
                dropped[i] = name
            counts = self.__dict__.setdefault("unloadable_gems", {})
            counts[name] = counts.get(name, 0) + len(hit)
            kept = [case for i, case in enumerate(cases) if i not in dropped]
            try:
                result = (self._dispatch(method, {**kwargs, "cases": kept}) if kept
                          else {"results": []})
                break
            except PobError as again:
                error = again
        results = iter(result.get("results") or [])
        result = dict(result)
        result["results"] = [dict(UNLOADABLE_RESULT, unloadableGem=dropped[i]) if i in dropped else next(results)
                             for i in range(len(cases))]
        return result

    def _preview_reinstall(self, error: BaseException) -> bool:
        """(SEARCH72; FASTA2's POE2T17783 / 17784 via the manager 10 Dec 07:33: finalize's "gemDeltas: unknown gem Abundant
        Remnants I", a 1.0 preview support the context offers but this engine's PoB didn't have: why the install hadn't
        run there is UNVERIFIED) When a call fails on "unknown gem <name>" for a preview gem (preview.names()), the
        preview content is installed into this engine again (preview.install; its Lua guard is per engine) and the call
        retried once. Any other error, a gem that isn't a preview one, or a second failure: raised as before."""
        from builder import preview

        match = UNKNOWN_GEM.search(str(error))
        if not match or getattr(self, "_preview_retried", False) or match.group(1).strip() not in preview.names():
            return False
        self._preview_retried = True
        request = getattr(getattr(self, "ctx", None), "request", None)
        if not preview.on(request):
            return False
        self.engine.lua.run("PREVIEW_1_0_INSTALLED = nil", "preview_1_0_reset")
        preview.install(self.engine, request)
        self.preview_reinstalls = getattr(self, "preview_reinstalls", 0) + 1
        return True

    def _has_stonefist(self) -> bool:
        """Whether the tree has Way of the Stonefist allocated (read from PoB once per tree change)."""
        if self._stonefist is None:
            from builder.search import stonefist

            passives = self.engine.call("facts", fields=[]).get("passives") or []
            self._stonefist = any(p.get("name") == stonefist.NOTABLE and p.get("ascendancy") for p in passives)
        return self._stonefist

    def _stonefist_toggled(self, kwargs: dict) -> bool:
        """An allocation that adds or removes the notable (then read again)."""
        from builder.search import stonefist

        node = stonefist.node_id(self.ctx.data.tree)
        if node is None or node not in set(kwargs.get("add") or []) | set(kwargs.get("remove") or []):
            return False
        before = self._stonefist
        self._stonefist = None
        return before is None or before != self._has_stonefist()

    def _committed(self, result: dict) -> float:
        self.commits += 1
        before = (self.__dict__.get("stats") or {}).get(POINTS_OVER) or 0
        if ((result["stats"].get(POINTS_OVER) or 0) > 0 >= before and len(self.over_budget) < OVER_TRACES
                and not getattr(self.objective, "points_slack", 0)):  # (a screen allowed past the budget: not a leak)
            import traceback

            frames = traceback.extract_stack(limit=8)[:-1]
            self.over_budget.append(f"{self.phase}: +{result['stats'][POINTS_OVER]:g} via "
                                    + " < ".join(f"{f.name}:{f.lineno}" for f in reversed(frames)))
        # (MISSING11, U182: scored on plain numbers, as a what-if is; kept with where each came from, for the models that read them)
        read = traced.plain(result["stats"])
        self.stats = self.objective.prepare({**read, **self.added_stats()})
        self.score = self.objective.score(self.stats)
        for key, value in traced.output({k: self.stats[k] for k in read if k in self.stats}).items():
            self.stats[key] = value
        if getattr(self.objective, "alt_recorder", None) is not None:  # (ADVICE1: a new best rule-breaker's setup)
            from builder.search import advice

            advice.on_commit(self)
        if stage_log.open_stages:  # (U330: OFF, always empty)
            stage_log.committed(self)
        self.tick()
        return self.score

    def refresh(self) -> float:
        return self._committed({"stats": self.call("stats", fields=self.objective.fields)})

    def set_objective(self, objective: Objective) -> None:
        self.objective = objective
        self.refresh()

    def tick(self, force: bool = False) -> None:
        """Stream progress about once a second; also where a cancelled task stops."""
        now = clock.now()
        if self.stop_at is not None and now > self.stop_at:
            self.stop_at = None  # once: what the search does next to wrap up runs to its end
            self.stopped = True
            raise OutOfTime()
        if getattr(self, "promise_end", None) is not None and now > self.promise_end:  # (PERF191 row 3: persistent)
            self.stopped = True
            raise OutOfTime()
        if self.report is None:
            return
        if force or now - self._last_report >= PROGRESS_INTERVAL:
            self._last_report = now
            self.report(self.progress())
        else:
            self.report(None)

    def progress(self) -> dict:
        elapsed = clock.now() - self.started
        return {
            "skeleton": self.label, "phase": self.phase, "score": self.score,
            **self._shown(),
            "value": self.objective.value(self.stats), "evals": self.evals,
            "evals_per_second": self.evals / elapsed if elapsed > 0 else 0.0,
            "deficits": [label for label, _, _ in self.objective.deficits(self.stats)],
        }

    def _shown(self) -> dict:
        """The DPS and clear a progress row shows: (MISSING6, U104) on a balanced search's map side the boss DPS, on its boss
        side the map's clear, each by the other side's half (Objective.half; none: the state's own numbers)."""
        dps, clear = self.objective.dps(self.stats), self.objective.clear(self.stats)["score"]
        half = getattr(self.objective, "half", None)
        return {"dps": dps * half[0], "clear": clear * half[1]} if half else {"dps": dps, "clear": clear}

    # What-ifs ----------------------------------------------------------------------------------

    def _scored(self, results: list[dict], fill_from_base: bool = False,
                extras: list[dict | None] | None = None, method: str = "",
                cases: list[dict] | None = None) -> list[tuple[float, dict]]:
        self.evals += len(results)
        watch = getattr(self.objective, "alt_recorder", None) is not None and cases is not None  # (GEMR35)
        offset = getattr(self, "_alt_offset", 0)  # (GEMR36: the chunk's first case index in its batch)
        scored = []
        for index, stats in enumerate(results):
            if cases is not None:
                setattr(self.objective, "alt_case", offset + index)  # (GEMR36: advice.CASE_FIELD)
            stats.update(self.added_stats())
            if extras and extras[index]:
                stats.update(extras[index])
            if fill_from_base:
                # A clear field the what-if lacks is gone (a support that stops chaining), not skipped
                for key, value in self.stats.items():
                    if key in COST_WARNINGS:
                        continue  # (a what-if has its own: the bridge's setCostShort, objective.cost_short; SEARCH9)
                    if key == "FullDPS" and not (value or 0) > 0:
                        continue  # (SEARCHB48: a base with nothing in Full DPS; objective.nothing_counted's note)
                    if (key not in stats and key not in CLEAR_FIELDS) or key.startswith(EHP_FIELDS_PREFIXES):
                        stats[key] = value
            self.objective.prepare(stats)
            if getattr(self, "_uptime_reweigh", False):  # (MECH118: the shares this what-if's own stats give)
                factor = self.uptime_whatif(stats)
                if factor != 1.0:
                    kept = self.objective.uptime_factor
                    self.objective.uptime_factor = kept * factor
                    try:
                        scored.append((self.objective.score(stats), stats))
                    finally:
                        self.objective.uptime_factor = kept
                    if watch:
                        self._advice_whatif(method, cases[index], stats)
                    continue
            scored.append((self.objective.score(stats), stats))
            if watch:  # (GEMR35: a new best rule-breaker read as a what-if: its setup and the case tried)
                self._advice_whatif(method, cases[index], stats)
        if cases is not None:
            setattr(self.objective, "alt_case", None)
        self.tick()
        return scored

    def _deltas(self, method: str, cases: list[dict], fill_from_base: bool = False, **kwargs: Any) -> list[tuple[float, dict]]:
        """Run what-ifs in chunks, so progress (and cancellation) keeps flowing on slow builds."""
        scored: list[tuple[float, dict]] = []
        extras = [case.get("extra") for case in cases]
        cases = [{k: v for k, v in case.items() if k != "extra"} for case in cases]
        from builder.search import advice

        advice.batch_begin(self.objective)  # (GEMR36: this batch's trial candidates; a recorder made in it starts empty)
        minion = self._minion_now()  # (MISSING13, U259)
        for start in range(0, len(cases), DELTA_CHUNK):
            fields = self.objective.fields
            if method == "gemDeltas" and judge_enabled() and not self._gem_trial:  # (JUDGE: our models' inputs too)
                fields = sorted(set(fields) | set(judge_fields()))
            if getattr(self, "_uptime_reweigh", False):  # (MECH118: the uptime functions' inputs)
                fields = sorted(set(fields) | set(self.uptime_whatif_fields()))
            if minion:
                fields = sorted(set(fields) | set(MINION_POOL))
            result = self.call(method, cases=cases[start:start + DELTA_CHUNK], fields=fields,
                               fullDPS=self.objective.full, **kwargs)
            # (GEMR35) a batch what-if carries the build's CURRENT model output, not the case's (SEARCHB5's note: a
            # support the models cut reads too high), so the alternative advice doesn't watch it (advice.BATCH_FLAG)
            setattr(self.objective, "alt_batch", True)
            self._alt_offset = start
            try:
                read = self._scored(result["results"], fill_from_base, extras[start:start + DELTA_CHUNK],
                                    method, cases[start:start + DELTA_CHUNK])
                scored += self._kept_alive(self._uncapped(read), minion)
            finally:
                setattr(self.objective, "alt_batch", False)
                self._alt_offset = 0
        self._alt_picks = None
        if getattr(self.objective, "alt_recorder", None) is not None:
            picks = advice.batch_picks(self.objective, self._alt_current_dps())
            found = [(i, scored[i], dps, slot) for i, dps, slot in picks if 0 <= i < len(scored)]
            if method in advice.TRIAL_METHODS:
                self._alt_picks = (method, found)  # (gem_deltas / item_deltas try them: _alt_trials)
            else:
                advice.batch_untried(self.objective, len(found))  # (a tree / rune / squire case: TRIALS' note)
        return scored

    def _uncapped(self, scored: list[tuple[float, dict]]) -> list[tuple[float, dict]]:
        """(SEARCHB47, CAPPED_WHATIF) What-ifs of a main its costs hold back, each read at the pace it would pay. (MISSING13, U258;
        A67-679, AUDIT112 26 Dec) Of every kind: it was the supports' alone, so on a build short of Mana an item, a passive or a rune
        with 30% more speed read its whole x1.26 to x1.29 and gave nothing once settled, one with more Mana regeneration read +0."""
        from builder.search.models import mana_cap_scale

        cut = mana_cap_scale(self) if CAPPED_WHATIF else 1.0
        if not CAPPED_MIN < cut < 1.0 - 1e-9:
            return scored
        return self._main_times(scored, lambda stats: cap_factor(cut, self.stats, stats))

    def _main_times(self, scored: list[tuple[float, dict]], factor: Callable) -> list[tuple[float, dict]]:
        """The what-ifs' scores with the main skill's damage x `factor`(a what-if's stats)."""
        from builder.search.objective import main_dps

        out = []
        for score, stats in scored:
            value = self.objective.value(stats)
            if value > 0:
                main = min(max(main_dps(stats), 0.0), value) if self.objective.goal.value == "boss" else value
                score += math.log1p(max(value + main * (factor(stats) - 1.0), 0.0)) - math.log1p(value)
            out.append((score, stats))
        return out

    def _minion_now(self) -> tuple[float, float, float] | None:
        """(MISSING13, U259) (the share of the fight the main skill's own minion is alive, how the boss's kills of it follow its
        Life, its Life + Energy Shield now) at the last settle; None without a minion the boss kills."""
        from builder.search import models

        slope = getattr(self, "minion_life_slope", None) if MINION_LIFE_WHATIF else None
        alive = models.number(models.copy_get(getattr(self, "minion_alive", None) or {}, slope[0], slope[1], 1.0)) if slope else 1.0
        if not slope or not slope[2] or not 0.0 < alive < 1.0:
            return None
        now = self.call("stats", fields=list(MINION_POOL)) or {}
        pool = sum(models.number(now.get(k)) for k in MINION_POOL)
        return (alive, slope[2], pool) if pool > 0 else None

    def _kept_alive(self, scored: list[tuple[float, dict]], minion: tuple[float, float, float] | None) -> list[tuple[float, dict]]:
        """(MISSING13, U259; A67-680, AUDIT112 26 Dec) What-ifs of a main skill whose minion the boss kills, each at the share of
        the fight the minion would be alive with the case's own Life: that share is a line PoB keeps through every what-if, so 60%
        more minion Life read x1.00 and was x1.16 once settled."""
        if minion is None:
            return scored
        from builder.search import missing13, models

        alive, slope, pool = minion

        def factor(stats: dict) -> float:
            then = sum(models.number(stats.get(k)) for k in MINION_POOL)
            return missing13.alive_at(alive, slope, then / pool) / alive if then > 0 else 1.0
        return self._main_times(scored, factor)

    def _alt_current_dps(self) -> float:
        """(GEMR36) The build's boss DPS as the advice watch reads it (advice.reading_dps)."""
        from builder.search import advice

        try:
            return advice.reading_dps(self.objective, self.stats, self.objective.value(self.stats))
        except Exception:  # noqa: BLE001 (no reading: no bound, every candidate is tried)
            return 0.0

    def _alt_trials(self, cases: list[dict], scored: list[tuple[float, dict]]) -> None:
        """(GEMR36; advice.TRIALS' note, the MANAGER DECISION 19 Dec) The batch just scored left its best rule-breaking
        case per pattern (Build._deltas: self._alt_picks): each gets ONE real trial: the case made on the build (a gem in
        its group's slot / a new group / an item in its slot), settled as the build is (gem_settle), scored, so the
        advice watch reads the settled reading (advice.note, Objective.score) and its setup (_advice_whatif); then the
        build put back and settled again, its snapshot restored if its score moved. Changes no case's score (the
        search's own choices are as before) and nothing in the build."""
        from builder.search import advice

        picks, self._alt_picks = getattr(self, "_alt_picks", None), None
        if not picks or not picks[1]:
            return
        method, found = picks
        if (getattr(self, "_gem_trial", False) or getattr(self, "_alt_trial", False) or getattr(self, "stopped", False)
                or getattr(self, "gem_settle", None) is None):
            advice.batch_untried(self.objective, len(found), "time")
            return
        rec = getattr(self.objective, "alt_recorder", None)
        started = clock.now()
        left = advice.TRIAL_SHARE * (started - self.started) - (rec.batch_trial_seconds if rec is not None else 0.0)
        limit = min(advice.TRIAL_SECONDS, left)
        if left <= 0 or not first_trial_fits(self, limit):  # (SEARCHB49: or one can't end in this step)
            advice.batch_untried(self.objective, len(found), "time")
            return
        runs = []
        for i, held, dps, slot in found:
            case = cases[i]
            if scored[i] is not held:
                advice.batch_untried(self.objective, 1, "rescored")
                continue  # (already re-scored for real by the gem / item trials: the watch read that reading)
            if method == "itemDeltas" and (case.get("extra") or "active" in case or not case.get("slot")):
                advice.batch_untried(self.objective)  # (an Alloy factor / a flask switch: a plain equip isn't the case)
                continue
            runs.append((case, dps, slot))
        if not runs:
            return
        before = self.score
        snap = self.snapshot()
        groups = {g["index"]: g for g in self.groups()} if method == "gemDeltas" else {}
        current = self.call("equipped")["slots"] if method == "itemDeltas" else {}
        self._alt_trial = True
        tried = False
        begun = clock.now()  # (POE2T34800: the snapshot ate an early task's few seconds, so no trial ever ran; the
        # first trial always runs once the budget let the call start, and the per-call cap counts from here)
        try:
            for n, (case, dps, slot) in enumerate(runs):
                now = clock.now()
                if (n and now - begun > limit) or (self.stop_at is not None
                                                   and now > self.stop_at - advice.TRIAL_SECONDS):
                    advice.batch_untried(self.objective, len(runs) - n, "time")
                    break
                tried = True
                try:
                    self._alt_trial_one(method, case, groups, current)
                except OutOfTime:
                    raise
                except Exception:  # noqa: BLE001 (a trial PoB refuses: no reading, the build put back below)
                    pass
                advice.batch_tried(self.objective, slot, dps, 0.0)
        finally:
            self._alt_trial = False
            try:
                if tried:
                    self.gem_settle()
                    self.refresh()
                    if abs(self.score - before) > EPSILON:
                        self.restore(snap)
            finally:
                if rec is not None:  # (the snapshot and the settle back count too)
                    rec.batch_trial_seconds += clock.now() - started

    def _alt_trial_one(self, method: str, case: dict, groups: dict[int, dict], current: dict) -> None:
        """(GEMR36) One batch case made on the build, settled, scored (watched) and undone (the caller settles again)."""
        def read() -> None:
            self.gem_settle()
            stats = self.objective.prepare({**self.call("stats", fields=self.objective.fields), **self.added_stats()})
            self.objective.score(stats)
            self._advice_whatif(method, case, stats)

        if method == "gemDeltas":
            if case.get("newGroup"):
                levels = case.get("levels") or []
                gems = [{"name": n, **({"level": levels[k]} if k < len(levels) and levels[k] else
                                       {"level": case["level"]} if case.get("level") else {})}
                        for k, n in enumerate(case["newGroup"])]
                made = self.call("setGroup", gems=gems, fields=[], **({"fullDPS": True} if case.get("fullDPS") else {}))
                index = (made.get("group") or {}).get("index")
                try:
                    read()
                finally:
                    if index is not None:
                        self.call("removeGroup", index=index, fields=[])
                return
            group = groups[case["group"]]
            self.call("setGroup", index=group["index"], gems=self._trial_gems(group, case), fields=[])
            try:
                read()
            finally:
                self.call("setGroup", index=group["index"], gems=self._group_gems(group), fields=[])
            return
        old = current.get(case["slot"])
        self.call("equip", slot=case["slot"], raw=case.get("raw"), fields=[])
        try:
            read()
        finally:
            self.call("equip", slot=case["slot"], raw=old, fields=[])

    def _advice_whatif(self, method: str, case: dict | None, stats: dict) -> None:
        """(GEMR35) advice.on_whatif for a what-if just scored (the alternative advice's setup snapshot)."""
        if getattr(self.objective, "alt_recorder", None) is None:
            return
        from builder.search import advice

        advice.on_whatif(self, method, case, stats)

    def node_deltas(self, cases: list[dict]) -> list[tuple[float, dict]]:
        return self._deltas("nodeDeltas", cases)

    def gem_deltas(self, cases: list[dict], skip_ehp: bool = True) -> list[tuple[float, dict]]:
        self._uptime_reweigh = bool(getattr(self, "uptime_whatif", None) is not None
                                    and getattr(self, "uptime_whatif_fields", None) is not None
                                    and not getattr(self, "_gem_trial", False) and uptime_whatif_enabled())
        try:
            scored = self._deltas("gemDeltas", cases, fill_from_base=skip_ehp, skipEHP=skip_ehp)
        finally:
            self._uptime_reweigh = False
        if cases and self.model_gem is not None and self.gem_settle is not None and not self._gem_trial:
            if judge_enabled():
                scored = self._rescore_model_gems(cases, scored, judge=True)
            elif gem_rescore_enabled():
                scored = self._rescore_model_gems(cases, scored)
            elif hooked_rescore_enabled():
                scored = self._rescore_model_gems(cases, scored, hooked=True)
        Build._alt_trials(self, cases, scored)  # (GEMR36: the best rule-breaking case per pattern, one real trial)
        return scored

    def _hooked_picks(self, cases: list[dict], groups: dict[int, dict], support: dict[int, str],
                      scored: list[tuple[float, dict]]) -> list[int]:
        """The cases a MODEL_HOOKED_SUPPORTS support is put in or taken out of a group whose enabled active skill has the
        types its model needs: for each (support, group), its best put-in case by what-if and its take-out case; at most
        HOOKED_GEMS, put-ins first."""
        def fits(name: str, group: dict) -> bool:
            effect = (self.ctx.gems.get(name) or {}).get("grantedEffectId") or ""
            need = MODEL_HOOKED_SUPPORTS.get(effect) or MODEL_ADDED_SUPPORTS.get(effect)
            if not need:
                return False
            if effect == "SupportAtmosphericManaPlayer":  # (MISSING2 U12)
                from builder.search.models import mana_cap_scale

                if mana_cap_scale(self) >= 1.0 - 1e-9 and not any(
                        g["enabled"] and g["name"] == name for g in group["gems"]):
                    return False
            actives = [self.ctx.gems.get(g["name"]) or {} for g in group["gems"] if g["enabled"] and not g["support"]]
            if need == ANY_ACTIVE:
                return bool(actives)
            return any(set(need) <= set(a.get("skillTypes") or ()) for a in actives)

        adds: dict[tuple[str, int], tuple[tuple[int, float], int]] = {}
        removes: list[int] = []
        capped = Build.capped_supports(self)
        waits: dict[tuple[str, int], int] = {}
        own: dict[tuple[str, int], int] = {}  # (OWN_SKILL_TAG's note)
        out: list[int] = []
        for i, name in support.items():
            group = groups[cases[i]["group"]]
            if name in capped or self_made(self.ctx.gems.get(name)) and not cases[i].get("remove"):
                key, asked = (name, group["index"]), waits if name in capped else own
                if cases[i].get("remove"):
                    out.append(i)
                elif scored[i][0] > getattr(self, "score", -math.inf) and (key not in asked or scored[i][0] > scored[asked[key]][0]):
                    asked[key] = i
                if name in capped:
                    continue
            if not fits(name, group):
                continue
            if cases[i].get("remove"):
                removes.append(i)
            else:
                family, tier = MODEL_TIERS.get((self.ctx.gems.get(name) or {}).get("grantedEffectId") or "", (name, 0))
                key, worth = (family, group["index"]), (tier, scored[i][0])
                if key not in adds or worth > adds[key][0]:
                    adds[key] = (worth, i)
        best = sorted(waits.values(), key=lambda i: -scored[i][0])[:CAPPED_GEMS]
        hooked = [*(i for _, i in adds.values()), *removes][:HOOKED_GEMS]
        made = sorted((i for i in own.values() if i not in hooked), key=lambda i: -scored[i][0])[:OWN_SKILL_GEMS]
        return [*out, *best, *hooked, *made]

    def capped_supports(self) -> set[str]:
        """The supports that make the skills they support wait for something (CAPPED_GEMS' note), by the gem data's own usage rules."""
        found = self.__dict__.get("_capped_supports")
        if found is None:
            from builder.search import usage

            gems = self.ctx.gems
            try:
                rules = usage.usage_rules(self)
            except Exception:  # (a stand-in build without the bridge: none)
                return set()
            found = self.__dict__["_capped_supports"] = {
                name for name, rule in rules.items() if (gems.get(name) or {}).get("support")
                and any(need.kind not in ("placed banner", "fury") for need in usage.requirements(name, rule))}
        return found

    def _support_cases(self, cases: list[dict], groups: dict[int, dict]) -> dict[int, str]:
        """{case index: the support it puts in or takes out} for the cases that change one support slot of a group."""
        found = {}
        for i, case in enumerate(cases):
            group = groups.get(case.get("group")) if "newGroup" not in case else None
            slot = case.get("slot")
            if group is None or not isinstance(slot, int) or not 1 <= slot <= len(group["gems"]) + 1:
                continue
            if case.get("remove"):
                if slot <= len(group["gems"]) and group["gems"][slot - 1]["support"]:
                    found[i] = group["gems"][slot - 1]["name"]
            elif case.get("gem") and (self.ctx.gems.get(case["gem"]) or {}).get("support"):
                found[i] = case["gem"]
        return found

    @staticmethod
    def _group_gems(group: dict) -> list[dict]:
        """A group's gems as setGroup takes them, exactly as they are (level, quality, on or off, the granted effect)."""
        return [{"name": g["name"], "level": g["level"], "quality": g["quality"], "enabled": g["enabled"],
                 **({"skillId": g["skillId"]} if g.get("skillId") else {})} for g in group["gems"]]

    @classmethod
    def _trial_gems(cls, group: dict, case: dict) -> list[dict]:
        """The group's gems with the case's change, as gemDeltas makes it (a gem put in an existing slot keeps that slot's
        quality, a new slot's has none, a removed one is disabled; the case's level, else the gem's own default)."""
        gems = cls._group_gems(group)
        slot = case["slot"]
        level = {"level": case["level"]} if case.get("level") else {}
        if case.get("remove"):
            gems[slot - 1]["enabled"] = False
        elif slot == len(gems) + 1:
            gems.append({"name": case["gem"], **level})
        else:
            gems[slot - 1] = {"name": case["gem"], "quality": gems[slot - 1]["quality"], **level}
        return gems

    @staticmethod
    def _judge_slot(case: dict, group: dict) -> tuple:
        """(JUDGE, SEARCH44) A case's slot as the support it holds now: (group, slot, that support or None: a new slot)."""
        slot = case["slot"]
        return group["index"], slot, group["gems"][slot - 1]["name"] if slot <= len(group["gems"]) else None

    def _judge_tally(self) -> dict:
        """(JUDGE, SEARCH44) This build's fit tally (made on first use for a Build made without __init__)."""
        return self.__dict__.setdefault("judge_fit", {"n": 0, "fit": 0})

    def _judge_learn(self, fit: dict, case: dict, group: dict, gem: str, whatif: float, real: float) -> None:
        """(JUDGE, SEARCH44) One real trial's lesson (both as score - the build's score): a remove case gives its slot's
        a = ours - screen; any other case's residual after a (0 for a new slot) counts into the build's fit tally, and the
        first one of a gem is its b. A case in a slot with no remove case tried teaches nothing."""
        key = self._judge_slot(case, group)
        if case.get("remove"):
            fit["a"][key] = real - whatif
            return
        offset = 0.0 if key[2] is None else fit["a"].get(key)
        if offset is None:
            return
        residual = real - whatif - offset
        tally = self._judge_tally()
        tally["n"] += 1
        tally["fit"] += abs(residual) <= JUDGE_FIT_TOL
        fit["b"].setdefault(gem, residual)

    def _judge_predict(self, fit: dict, case: dict, group: dict, gem: str, whatif: float) -> float | None:
        """(JUDGE, SEARCH44) Past the fit probes: None = give this case a real trial; a number = leave it untried, scored
        at that predicted ours (screen + a + b). The mode is set once a screen: the rule only when the build's tally
        holds JUDGE_FIT_MIN_N cases and JUDGE_FIT_SHARE of them fit; else every case is tried. A case whose slot has
        no a is always tried."""
        if fit["mode"] is None:
            tally = self._judge_tally()
            fits = tally["n"] >= JUDGE_FIT_MIN_N and tally["fit"] >= JUDGE_FIT_SHARE * tally["n"]
            fit["mode"] = "rule" if fits else "every"
        if fit["mode"] != "rule" or case.get("remove"):
            return None
        key = self._judge_slot(case, group)
        offset = 0.0 if key[2] is None else fit["a"].get(key)
        if offset is None:
            return None
        unseen = gem not in fit["b"]
        predicted = whatif + offset + fit["b"].get(gem, 0.0)
        floor = -JUDGE_FIT_MARGIN - (JUDGE_UNSEEN_NET if unseen else 0.0)
        return None if predicted > floor else predicted

    def _rescore_model_gems(self, cases: list[dict], scored: list[tuple[float, dict]],
                            hooked: bool = False, judge: bool = False) -> list[tuple[float, dict]]:
        """The RESCORE_GEMS best support cases by what-if, and the model-valued ones (at most MODEL_GEMS more, the best by
        what-if first), get a real trial: the group set with the change, the conditions and models settled (gem_settle),
        scored, and the group put back as it was. `remove` cases too (weakest_slot read a model-valued support as free to
        take out). At most GEM_RESCORE_SECONDS of trials a call, none in the last GEM_RESCORE_SECONDS before the hard
        stop; a trial PoB refuses keeps its what-if. The build ends where it began: settled again after the last put-back,
        and the snapshot restored if the score moved. `hooked` (SEARCHB6): only the MODEL_HOOKED_SUPPORTS cases
        (_hooked_picks), with the same time guards."""
        groups = {g["index"]: g for g in self.groups()}
        support = every = self._support_cases(cases, groups)
        if hooked:
            support = {i: support[i] for i in self._hooked_picks(cases, groups, support, scored)}
        if not support:
            return scored
        # (the time guards, gate POE2T6312: with only the per-call cap the trials took 2b75d's probe tasks' tree time and
        # ran 35-100 s past each task's end, 182,059 vs 235,907 off) none once the hard stop has fired (its wrap-up runs
        # with no stop), and all of a task's trials within GEM_RESCORE_SHARE of its time so far
        started = clock.now()
        by_whatif = sorted(support, key=lambda i: -scored[i][0])
        judged: dict = {}
        if judge:  # (JUDGE: the JUDGE_TOP best by what-if, then every case moving a model input, best what-if first)
            fields = judge_fields()
            base = self.call("stats", fields=fields)
            moves = {i: judge_inputs_moved(base, scored[i][1], fields) for i in by_whatif}
            flagged = {i: f for i, f in moves.items() if f}
            picks = by_whatif[:JUDGE_TOP] + [i for i in by_whatif[JUDGE_TOP:] if i in flagged]
            model = [i for i in picks if i in flagged]
            # (SEARCH44, option (iii)) the fit probes first: every remove case (its slot's a), the top by what-if, a spread
            # sample of the other flagged cases; then the rest of `picks` as the build's fit tally decides (_judge_next)
            removes = [i for i in by_whatif if cases[i].get("remove")]
            rest = [i for i in picks[JUDGE_TOP:] if i not in removes]
            step = max(1, len(rest) // (JUDGE_FIT_SAMPLE + 1))
            sample = rest[step - 1::step][:JUDGE_FIT_SAMPLE] if rest else []
            probes = list(dict.fromkeys(removes + by_whatif[:JUDGE_TOP] + sample))
            fit = {"a": {}, "b": {}, "probes": len(probes), "mode": None, "skipped": {},
                   "later": [i for i in picks if i not in probes]}
            picks = probes + fit["later"]
            moved: dict[str, int] = {}
            for found in flagged.values():
                for field in found:
                    moved[field] = moved.get(field, 0) + 1
            judged = {"phase": self.phase, "cases": len(support), "flagged": len(flagged), "picks": len(picks),
                      "tried": 0, "seconds": 0.0, "moved": dict(sorted(moved.items(), key=lambda kv: -kv[1])[:8])}
            left = JUDGE_SHARE * (started - self.started) - self.judge_seconds
            limit = min(JUDGE_SECONDS, left)
            if self.stopped or left <= 0:
                judged["cut"] = len(picks)
                self.judge_log.append(judged)
                return scored
        else:
            left = GEM_RESCORE_SHARE * (started - self.started) - self.gem_rescore_seconds
            if self.stopped or left <= 0:
                return scored
            limit = min(GEM_RESCORE_SECONDS, left)
            if not first_trial_fits(self, limit):  # (SEARCHB49, TRIAL_PRICED: one trial can't end in this step)
                self.trials_unpaid += 1
                return scored
            picks = by_whatif[:RESCORE_GEMS] if not hooked else list(support)
            model = [] if hooked else [i for i in by_whatif if i not in picks and self.model_gem(support[i])][:MODEL_GEMS]
            picks += model
        before = self.score
        snap = self.snapshot()
        self._gem_trial = True
        doubted = {j for j, name in every.items() if not cases[j].get("remove") and self_made(self.ctx.gems.get(name))}
        try:
            for n, i in enumerate(picks):
                now = clock.now()
                if now - started > limit or (self.stop_at is not None
                                                           and now > self.stop_at - GEM_RESCORE_SECONDS):
                    break
                if getattr(self, "gem_trial_deadline", None) is not None and now > self.gem_trial_deadline:
                    break  # (ROLES15: the supports window, Gems.support_window; no hard stop arms a task's first step)
                case, group = cases[i], groups[cases[i]["group"]]
                whatif = scored[i][0]
                alone = hooked and not case.get("remove") and self_made(self.ctx.gems.get(support[i]))
                if alone and whatif <= max((s[0] for j, s in enumerate(scored) if j not in doubted), default=-math.inf):
                    continue  # (OWN_SKILL_TAG: a support whose number can be believed is better already)
                if judge and n >= fit["probes"]:  # (SEARCH44: past the probes, the fit tally decides)
                    predicted = self._judge_predict(fit, case, group, support[i], whatif - before)
                    if predicted is not None:
                        fit["skipped"][i] = predicted
                        continue
                row: dict = {"gem": support[i], "remove": bool(case.get("remove")), "model": i in model,
                             "whatif": round(whatif - before, 4)}
                if judge:  # (JUDGE: the inputs this case moved, for calibrating judge_inputs_moved on real trials)
                    row["moved"] = flagged.get(i, [])
                    # (SEARCH43: and the slot, with the support it replaces: 7605 / 7606 showed the screen-vs-ours gap
                    # belongs mostly to the slot's current support, not to the gem put in or the inputs moved)
                    slot = case["slot"]
                    row.update({"group": group["index"], "slot": slot,
                                "replaced": group["gems"][slot - 1]["name"] if slot <= len(group["gems"]) else None})
                try:
                    self.call("setGroup", index=group["index"], gems=self._trial_gems(group, case), fields=[])
                    self.gem_settle()
                    stats = self.objective.prepare({**self.call("stats", fields=self.objective.fields),
                                                    **self.added_stats()})
                    scored[i] = (self.objective.score(stats), stats)
                    self._advice_whatif("gemDeltas", case, stats)  # (GEMR35: the trial group is set right now)
                    self.gem_rescored += 1
                    if alone:
                        doubted -= {j for j, name in every.items() if name == support[i] and cases[j]["group"] == case["group"]}
                    if hooked and scored[i][0] < whatif and not case.get("remove") and (
                            alone or support[i] in Build.capped_supports(self)):
                        for j, name in every.items():  # (the wait is the support's, whatever socket it goes in)
                            if j != i and name == support[i] and cases[j]["group"] == case["group"] and not cases[j].get("remove"):
                                scored[j] = (scored[j][0] - (whatif - scored[i][0]), scored[j][1])
                    if judge:
                        judged["tried"] += 1
                    row["real"] = round(scored[i][0] - before, 4)
                    if judge:
                        self._judge_learn(fit, case, group, support[i], whatif - before, scored[i][0] - before)
                except OutOfTime:
                    raise
                except Exception as error:  # (a trial PoB refuses: its what-if stays)
                    row["error"] = repr(error)[:160]
                finally:
                    self.call("setGroup", index=group["index"], gems=self._group_gems(group), fields=[])
                self.gem_rescore_log.append(row)
                del self.gem_rescore_log[:-200]
        finally:
            self._gem_trial = False
            self.gem_settle()
            self.refresh()
            if abs(self.score - before) > EPSILON:
                self.gem_rescore_restores += 1
                self.restore(snap)
            if judge:
                self.judge_seconds += clock.now() - started
                judged["seconds"] = round(clock.now() - started, 2)
                # (SEARCH44) a case the rule left untried is scored at its PREDICTED ours, never its raw screen gain
                for i, predicted in fit["skipped"].items():
                    self.gem_rescore_log.append({"gem": support[i], "remove": False, "model": True,
                                                 "whatif": round(scored[i][0] - before, 4),
                                                 "predicted": round(predicted, 4)})
                    scored[i] = (before + predicted, scored[i][1])
                del self.gem_rescore_log[:-200]
                judged["skipped"] = len(fit["skipped"])
                judged["cut"] = judged["picks"] - judged["tried"] - judged["skipped"]
                tally = self._judge_tally()
                judged["fit"] = {"mode": fit["mode"] or "probes only", "n": tally["n"],
                                 "share": round(tally["fit"] / tally["n"], 3) if tally["n"] else None,
                                 "slots": len(fit["a"])}
                self.judge_log.append(judged)
                del self.judge_log[:-500]
            else:
                self.gem_rescore_seconds += clock.now() - started
        return scored

    def item_deltas(self, cases: list[dict]) -> list[tuple[float, dict]]:
        # (SEARCH29) an item what-if replaces its slot's Alloy factor: the others' product x the candidate's own
        # (alloy_raws: the Alloy rares Gear made, by text; any other item 1.0). Nothing without an Alloy anywhere
        raws = {**(getattr(self, "alloy_raws", None) or {}),
                **{alloy_key(o.raw): o.alloy_scale for o in (getattr(self, "equipped", None) or {}).values()
                   if getattr(o, "alloy", "")}}
        if raws or self.alloy_product() != 1.0:
            cases = [{**case, "extra": {**(case.get("extra") or {}), ALLOY_FIELD: self.alloy_product(case.get("slot"))
                                        * raws.get(alloy_key(case.get("raw") or ""), 1.0)}} for case in cases]
        scored = self._deltas("itemDeltas", cases)
        if self.reassume is not None and cases:
            plain = list(scored)
            scored = self._rescore_model_items(cases, scored)
            if close_calls_enabled():  # (SEARCH40) the cases it didn't re-score: a new tuple is a re-scored case
                scored = self._rescore_close_calls(cases, scored, {i for i, s in enumerate(scored) if s is not plain[i]})
        Build._alt_trials(self, cases, scored)  # (GEMR36: the best rule-breaking case per pattern, one real trial)
        return scored

    def _rescore_close_calls(self, cases: list[dict], scored: list[tuple[float, dict]],
                             done: set[int]) -> list[tuple[float, dict]]:
        """(SEARCH40; CLOSE_CALLS_SWITCH's comment) The best CLOSE_CALLS_TOP cases not yet re-scored whose what-if is
        within CLOSE_CALLS_LN of the current score get a real trial: equip, re-apply the models, score, put back."""
        # (a case carrying an Alloy factor isn't tried: a plain equip doesn't carry the factor, so its real score would
        # be the wrong one)
        close = [i for i in range(len(cases)) if i not in done and not cases[i].get("extra")
                 and abs(scored[i][0] - self.score) <= CLOSE_CALLS_LN]
        if not close:
            return scored
        started = clock.now()
        left = CLOSE_CALLS_SHARE * (started - self.started) - self.close_seconds
        if self.stopped or left <= 0:
            return scored
        limit = min(CLOSE_CALLS_SECONDS, left)
        if not first_trial_fits(self, limit):  # (SEARCHB49, TRIAL_PRICED)
            self.trials_unpaid += 1
            return scored
        best = sorted(close, key=lambda i: -scored[i][0])[:CLOSE_CALLS_TOP]
        current = self.call("equipped")["slots"]
        before = (self.score, dict(self.stats))
        snap = _item_trial_snapshot(self)  # (SEARCH65: _after_item_trials)
        tried = 0
        equipped_once = False
        try:
            for i in best:
                now = clock.now()
                if now - started > limit or (self.stop_at is not None and now > self.stop_at - CLOSE_CALLS_SECONDS):
                    break
                case = cases[i]
                old = current.get(case["slot"])
                equipped_once = True  # (SEARCH67, A63-6: a cancel in the first trial still settles / restores below)
                self.call("equip", slot=case["slot"], raw=case.get("raw"), fields=[])
                try:
                    _trial_settle(self)  # (SEARCH65: as the build was settled, ITEM_TRIAL_SETTLE)
                    stats = self.objective.prepare({**self.call("stats", fields=self.objective.fields),
                                                    **self.added_stats()})
                    scored[i] = (self.objective.score(stats), stats)
                    self._advice_whatif("itemDeltas", case, stats)  # (GEMR35)
                finally:
                    self.call("equip", slot=case["slot"], raw=old, fields=[])
                tried += 1
                self.rescored += 1
                self.close_rescored += 1
        finally:
            if tried or equipped_once:
                _after_item_trials(self, before, snap)  # (SEARCH65: settled and, if moved, the snapshot back)
            self.close_seconds += clock.now() - started
        return scored

    RESCORE_TOP = 3  # model-read candidates per what-if call that get a real trial

    def _build_texts(self) -> list[str]:
        if self._model_texts[0] != self.commits:
            self._model_texts = (self.commits, [l["text"] for l in self.call("sourceLines")["lines"]])
        return self._model_texts[1]

    def _rescore_model_items(self, cases: list[dict], scored: list[tuple[float, dict]]) -> list[tuple[float, dict]]:
        """(SEARCHB49, TRIAL_PRICED's note) _model_item_trials, cut TRIAL_GRACE past the step's own end when it has one
        (item_trial_deadline) and no nearer stop is set: the trials made by then count, the other what-ifs stand."""
        end, begun = getattr(self, "item_trial_deadline", None), clock.now()
        armed, stopped = getattr(self, "stop_at", None), getattr(self, "stopped", False)
        cut_at = max(end, begun) + TRIAL_GRACE if TRIAL_PRICED and end is not None else math.inf
        if not math.isfinite(cut_at) or (armed is not None and armed <= cut_at):
            return self._model_item_trials(cases, scored)
        self.stop_at, after = cut_at, (armed, stopped)
        try:
            return self._model_item_trials(cases, scored)
        except OutOfTime:
            now = clock.now()
            note_settle(self, now - begun)
            if any(t is not None and now > t for t in (armed, getattr(self, "promise_end", None))):  # (the task's own end came too)
                after = (None if armed is not None and now > armed else armed, True)
                raise
            self.trials_cut = getattr(self, "trials_cut", 0) + 1
            return scored
        finally:
            self.stop_at, self.stopped = after

    def _model_item_trials(self, cases: list[dict], scored: list[tuple[float, dict]]) -> list[tuple[float, dict]]:
        """A plain item what-if can't see a custom model that reads item lines (a resistance ring's count, Melting
        Maelstrom, model inputs on items). The best few candidates such a model reads, or that replace an item it reads,
        are re-scored with a real trial: equip, re-apply the models, score, then the old item and models back."""
        from builder.search.models import item_read_by_models

        texts = self._build_texts()
        current = self.call("equipped")["slots"]
        on_stats = getattr(self, "models_on_stats", False)
        # (JEWEL2, on loan: this function only) A what-if replacing an item that holds jewels (Tabula Rasa, a socketed ring,
        # Cadigan's gloves): PoB drops the jewels, but the models keep what they read from them at the last resolve, so the
        # candidate is re-scored for real. Probe POE2T7946: up to +0.086 ln too high without it; POE2T7947: the gap closes.
        # Any jewel counts, model-read or not: the lines that moved there ("Debuffs on you expire faster", "Cooldown Recovery
        # Rate") are read by the assumptions, which item_read_by_models doesn't see. Cost: within RESCORE_TOP real trials
        holders = {s.split(" Jewel Socket ")[0] for s in current if " Jewel Socket " in s}
        # (SEARCH71; MECHD30 via the manager 9 Dec 15:17) a build whose main skill's use is CUT to what its pools pay
        # (Assumptions.mana_cap, build.mana_cap_scale < 1: the hand-cast headline) re-runs that cut only at a resolve, so
        # an item that pays the pool (Mana / Life / Energy Shield: maximum, regeneration, leech, cost) read the OLD cut in
        # a what-if: the items that fix sustain undervalued. Such an item (or one replacing such) gets a real trial.
        from builder.search.models import mana_cap_scale  # (FIXUP7: a cap of 0 is capped)

        capped = CAPPED_POOL_TRIALS and mana_cap_scale(self) < 1.0 - 1e-9
        # (MISSING11 U176: on a map, an item whose line only the map models read: Fork chances, Splash, Reckoning)
        from builder.search import missing6, missing11

        mapped = missing6.clears(self)
        touched = [i for i, case in enumerate(cases)
                   if on_stats or item_read_by_models(case.get("raw") or "", texts)
                   or (mapped and (missing11.map_line(case.get("raw")) or missing11.map_line(current.get(case["slot"]))))
                   or item_read_by_models(current.get(case["slot"]) or "", texts) or case["slot"] in holders
                   or (capped and (POOL_LINE.search(case.get("raw") or "")
                                   or POOL_LINE.search(current.get(case["slot"]) or "")))]
        if not touched:
            return scored
        # (SEARCHB27; AUDIT78 A67-142) the RESCORE_TOP best cases first, always tried (the old set); then the call's other
        # flask / charm cases (FLASK_RESCORE_ALL), each started only while the slot's deadline (item_trial_deadline, set
        # by Gear.deltas' caller; else the hard stop) hasn't passed: a slot reached just before its deadline no longer
        # runs up to FLASK_RESCORE_TOP trials (~9 s each on bt9) past it
        ranked = sorted(touched, key=lambda i: -scored[i][0])
        guaranteed = ranked[:self.RESCORE_TOP]
        # (SEARCHB27; the manager's Q2 ruling 05:58 / 08:31) then up to TIED_TOP cases TIED with the last of those on the
        # what-if (the quick score can't order them, so list order chose the trial): TIED_TRIALS' note; same deadline rule
        cut = scored[guaranteed[-1]][0] if TIED_TRIALS and len(guaranteed) == self.RESCORE_TOP else None
        tied = [i for i in ranked[len(guaranteed):] if cut is not None and abs(scored[i][0] - cut) <= TIE_LN][:TIED_TOP]
        flasks_left = ([i for i in ranked if "active" in cases[i] and i not in set(guaranteed) and i not in set(tied)]
                       if FLASK_RESCORE_ALL else [])
        extra = (tied + flasks_left)[:max(0, FLASK_RESCORE_TOP - len(guaranteed))]
        best = guaranteed + extra
        limit = getattr(self, "item_trial_deadline", None)
        limit = limit if limit is not None else getattr(self, "stop_at", None)
        room = trials_that_fit(self, limit - clock.now()) if limit is not None else None  # (SEARCHB49, TRIAL_PRICED)
        if room is not None and room < len(best):
            self.trials_unpaid += len(best) - room
            best, guaranteed = best[:room], guaranteed[:room]
            if not best:
                return scored
        go_on = True  # (whether the next trial runs: decided at the put-back, so a skipped recalc is never left over)
        before = (self.score, dict(self.stats))
        snap = _item_trial_snapshot(self)  # (SEARCH65: _after_item_trials)
        flask_cases = FLASK_TRIALS and any("active" in cases[i] for i in best)  # (SEARCHB26: FLASK_TRIALS' note)
        was_on = (self.call("chargeGain").get("active") or {}) if flask_cases else {}
        saved_extra, cut = self.extra_stats, False
        try:
            for n, i in enumerate(best):
                if not go_on:
                    break
                case = cases[i]
                old = current.get(case["slot"])
                flask = flask_cases and "active" in case
                if flask:
                    self.extra_stats = {**saved_extra, **(case.get("extra") or {})}
                self.call("equip", slot=case["slot"], raw=case.get("raw"), fields=[],
                          **({"active": bool(case["active"])} if flask else {}))
                try:
                    _trial_settle(self)  # (SEARCH65: as the build was settled, ITEM_TRIAL_SETTLE)
                    stats = self.objective.prepare({**self.call("stats", fields=self.objective.fields),
                                                    **self.added_stats(), **own_factor(case)})
                    scored[i] = (self.objective.score(stats), stats)
                    self._advice_whatif("itemDeltas", case, stats)  # (GEMR35)
                finally:
                    self.extra_stats = saved_extra
                    go_on = n + 1 < len(best) and (n + 1 < len(guaranteed) or limit is None or clock.now() <= limit)
                    # (PERF23: between two trials the old item goes back without a recalculation of its own: the next
                    # trial's equip is the very next engine call and recalculates the whole build; the last one as before)
                    self.call("equip", slot=case["slot"], raw=old, fields=[],
                              **({"recalc": False} if go_on else {}),
                              **({"active": bool(was_on.get(case["slot"]))} if flask and old is not None else {}))
                self.rescored += 1
        except OutOfTime:
            cut = TRIAL_PRICED and snap is not None
            raise
        finally:
            if cut:  # (SEARCHB49: not a settle more, as long as the one just cut: the snapshot straight back)
                self.item_rescore_restores = getattr(self, "item_rescore_restores", 0) + 1
                quiet_build(self, lambda: self.restore(snap))
            else:
                _after_item_trials(self, before, snap)
        return scored

    # Commits -----------------------------------------------------------------------------------

    def allocate(self, add: list[int] = (), remove: list[int] = (), attribute: int = 1) -> float:
        score = self._committed(self.call("allocate", add=list(add), remove=list(remove), attribute=attribute,
                                          fields=self.objective.fields))
        if remove and not add and self.judging_keeps():  # (JUDGE: a revert's removal settled, the next judged on it)
            self._judge_settle()
            score = self.score
        return score

    def set_attributes(self, choices: dict[int, int]) -> float:
        return self._committed(self.call("setAttributes", choices={str(k): v for k, v in choices.items()},
                                         fields=self.objective.fields))

    def set_group(self, **kwargs: Any) -> dict:
        from builder.search import pins  # (UI2, a hook on loan from SEARCH: pinned supports stay in their skill's group)

        kwargs = pins.guard(self, kwargs)
        result = self.call("setGroup", fields=self.objective.fields, **kwargs)
        self._committed(result)
        return result["group"]

    def remove_group(self, index: int) -> float:
        return self._committed(self.call("removeGroup", index=index, fields=self.objective.fields))

    def equip(self, slot: str, option: ItemOption | None, active: bool | None = None) -> float:
        """`active` switches a flask or charm slot on or off (None leaves it as it is)."""
        extra = {} if active is None else {"active": active}
        result = self.call("equip", slot=slot, raw=option.raw if option else None, fields=self.objective.fields, **extra)
        if option is None:
            self.equipped.pop(slot, None)
        else:
            self.equipped[slot] = option
        self.offhand_follow(slot, result)
        return self._committed(result)

    def offhand_follow(self, slot: str, result: dict | None) -> None:
        """(FIXUP3: bridge offhandRule's note) keep `equipped` in step with the bridge: an off hand the held weapon can't
        hold (a Shield beside a two-hander) was set aside ("cleared": out of the build, kept in offhand_set_aside), one
        set aside came back ("restored"). An explicit equip into an off-hand slot replaces what was set aside there."""
        if not isinstance(result, dict):
            return  # (a test's stand-in reply; the bridge's is always an object)
        aside = self.__dict__.setdefault("offhand_set_aside", {})
        if slot in OFFHAND_SLOTS:
            aside.pop(slot, None)
        for name in result.get("cleared") or {}:
            option = self.equipped.pop(name, None)
            if option is not None:
                aside[name] = option
        for name in result.get("restored") or {}:
            option = aside.pop(name, None)
            if option is not None:
                self.equipped[name] = option

    def character_rune_deltas(self, cases: list[dict]) -> list[tuple[float, dict]]:
        """What-if runes in character rune slots: cases {slot, rune} (bridge.characterRuneDeltas)."""
        return self._deltas("characterRuneDeltas", cases)

    def set_character_rune(self, slot: str, rune: str, price: float | None) -> float:
        """Commit a rune ("None" empties it) into a character rune slot (bridge.setCharacterRune)."""
        result = self.call("setCharacterRune", slot=slot, rune=rune, fields=self.objective.fields)
        if rune == "None":
            self.character_runes.pop(slot, None)
        else:
            self.character_runes[slot] = (rune, price or 0.0)
        return self._committed(result)

    def squire_gear_deltas(self, slot: str, raws: list[str]) -> list[tuple[float, dict]]:
        """(ITEMS22) What-if items for the Squire's own `slot` (bridge.squireGearDeltas)."""
        return self._deltas("squireGearDeltas", [{"slot": slot, "raw": squire.his_item(raw)} for raw in raws])

    def set_squire_gear(self, slot: str, option: ItemOption | None) -> float:
        """(ITEMS22) Commit the Squire's own item in `slot` (None takes it off; bridge.setSquireGear)."""
        result = self.call("setSquireGear", slot=slot, raw=squire.his_item(option.raw) if option else None,
                           fields=self.objective.fields)
        if option is None:
            self.squire_gear.pop(slot, None)
        else:
            self.squire_gear[slot] = option
        return self._committed(result)

    def set_coins(self, chosen: list[dict]) -> float:
        """(ITEMS24) Wear these Prospero's Coins (coins.choose's rows; [] takes them off): their lines as PoB's custom
        modifier lines. The search's builds have no custom lines of their own (a pasted build's own text is PoB's
        customModsList, which ConfigTab reads first: UNVERIFIED that both apply, so coins aren't offered there)."""
        from builder.search import coins

        self.coins = [dict(c) for c in chosen]
        # (ITEMS29) each coin's lines through the ledger (coins.pob_lines), PoB's own parse deciding which are unread
        # (bridge.parseLines, remembered per line: the parse depends on the words only)
        known = self.__dict__.setdefault("_coin_parsed", {})
        fresh = sorted({line for c in self.coins for line in c["lines"] if line not in known})
        if fresh:
            for r in self.call("parseLines", lines=fresh).get("results") or []:
                known[r["line"]] = bool(r.get("supported"))
        for c in self.coins:
            c["pob_lines"] = coins.pob_lines(c["lines"], [known.get(line, True) for line in c["lines"]])
        text = coins.custom_text(self.coins)
        return self._committed(self.call("setConfig", vars={"customMods": text or "nil"}, fields=self.objective.fields))

    def set_config(self, values: dict[str, Any]) -> float:
        return self._committed(self.call("setConfig", vars=values, fields=self.objective.fields))

    def added_stats(self) -> dict:
        """The stats the search adds to every PoB result before scoring: the recovery sources (MECHC12's fields), the
        search's own flask recovery (extra_stats, which a what-if's "extra" entry may override after this) and the
        request's boss. With Heartbound Loop's damage on Minion Death (Assumptions.models: build.self_damage, per second,
        at build.minion_died's rate), that rate and damage, for the recharge shares (objective.own_events, SEARCH15)."""
        # With Fireflower's Fire damage per Ignite (build.ignite_self_damage = (per second, Ignites per second), MECHB25),
        # that too: each Ignite is one more event and its damage leaves the steady Fire loss (SEARCH21)
        own = {}
        damage = getattr(self, "self_damage", 0.0) or 0.0
        burn, ignites = getattr(self, "ignite_self_damage", None) or (0.0, 0.0)
        # (MECHC37: Scold's Bridle's Physical damage per paid use, build.cost_damage = (per second, uses per second))
        cost, cost_events = getattr(self, "cost_damage", None) or (0.0, 0.0)
        if damage > 0 or burn > 0 or cost > 0:
            died = getattr(self, "minion_died", None)
            events = ((float(died[0]) if damage > 0 and died else 0.0) + (max(float(ignites), 0.0) if burn > 0 else 0.0)
                      + (max(float(cost_events), 0.0) if cost > 0 else 0.0))
            own = {"SelfDamagePerSecond": damage + cost, "SelfFireDamagePerSecond": burn, "SelfDamageEvents": events}
        # (MECHC32, a MECH-C hook: Widow's Reign's window, objective.life_reserved_open)
        if (held := getattr(self, "life_reserved_seconds", 0.0) or 0.0) > 0:
            own["LifeReservedOnDamageSeconds"] = held
        # (MECHC32, a MECH-C hook: the Bleed your own item inflicts on you, Life only: objective.self_bleed_taken)
        if (bleed := getattr(self, "self_bleed", 0.0) or 0.0) > 0:
            own["SelfBleedPerSecond"] = bleed
        # (MECHC35, the same hook: the Poison your own item's "+N% chance to be Poisoned" brings, Life only)
        if (poison := getattr(self, "self_poison", 0.0) or 0.0) > 0:
            own["SelfPoisonPerSecond"] = poison
        # (MECHC37, the same hook: the boss's Ignites on you, objective.boss_ignite_taken; not PoB's degen)
        if (ignite := getattr(self, "boss_ignite", 0.0) or 0.0) > 0:
            own["BossIgnitePerSecond"] = ignite
            own["BossIgnitedShare"] = getattr(self, "boss_ignited", 0.0) or 0.0  # (R10 MODEL21: recovery.mom_cost_drain)
        # (MECHC37: "N% increased Chance to be afflicted by Ailments when Hit", boss_hits.afflicted_scale)
        if (afflicted := getattr(self, "afflicted_inc", 0.0) or 0.0) != 0:
            own["SelfAilmentChanceInc"] = afflicted
        own.update(getattr(self, "blood_lines", None) or {})  # (MECHD34: boss_hits.blood_lines, 1.0's Corrupted Blood)
        if (blind := getattr(self, "blind_kept", None)) is not None:  # (PARSE13: Solerai, boss_hits.BLIND_KEPT)
            own["BlindKeptDamagingAilments"] = blind
        if (petrified := getattr(self, "petrified_uptime", 0.0) or 0.0) > 0:  # (ITEMS11: Reins of the Lord, a round behind)
            own["PetrifiedBloodUptime"] = petrified
        # (MECHC37: The Black Doubt's "Damage over Time bypasses your Energy Shield", objective.DOT_BYPASSES_ES)
        if getattr(self, "dot_bypasses_es", False):
            own["DotBypassesEnergyShield"] = 1
        # (MECHD22: the Heartstopper keystone's two lines, objective.heartstopper_scale)
        if (heart := getattr(self, "heartstopper", None)):
            own["HeartstopperDotLess"], own["HeartstopperDotMore"] = heart[0], heart[1]
            for kind, factor in (heart[2] if len(heart) > 2 else {}).items():  # (MECHD30, A66-55: the DoTs together)
                own[f"Heartstopper{kind}"] = factor
        # (MECHC35: Decree of Loyalty's "Damage over Time cannot bypass your Energy Shield", objective.DOT_HITS_ES)
        if getattr(self, "dot_hits_es", False):
            own["DotCannotBypassEnergyShield"] = 1
        # (MECHBB4, a MECH-C hook granted: a totem main re-placing its totems as they expire pays its cost at that rate,
        # objective.MAIN_COST_SHARE)
        if (share := getattr(self, "main_cost_share", 1.0)) is not None and share < 1.0:
            own[MAIN_COST_SHARE] = share
        # (R10 MODEL16, A67-163: the share of the main's costs the Mana cost cap lets it pay, objective.COST_CAP_PAID)
        if (capped := getattr(self, "cost_cap_paid", 1.0)) is not None and capped < 1.0:
            own[COST_CAP_PAID] = capped
            # (R10 MODEL17: objective.MAIN_HIT_INCOME, the main's own hits' recovery, of which only the paid share is made)
            for name, amount in (getattr(self, "recovery_main_hits", None) or {}).items():
                own[f"{MAIN_HIT_INCOME}:{name}"] = float(amount)
        # (SEARCHB29: objective.COST_CAP_GAP; SEARCHB30, A67-191: AFTER the MainHitIncome loop, which belongs to every
        # capped main, not only the x0 named one the gap is published for)
        if (gap := getattr(self, "cost_cap_gap", 0.0) or 0.0) > 0:
            own[COST_CAP_GAP] = float(gap)
        # (SEARCHB35, F43: objective.COST_CAP_DRAIN) what the boss's damage takes from each pool that pays the costs
        for pool_name, drained in (getattr(self, "cost_cap_drain", None) or {}).items():
            if float(drained or 0.0) > 0:
                own[f"{COST_CAP_DRAIN}:{pool_name}"] = float(drained)
                for name, amount in zip(DRAIN_FLOW, (getattr(self, "cost_cap_drain_flow", None) or {}).get(pool_name) or ()):
                    own[f"{COST_CAP_DRAIN}:{pool_name}:{name}"] = float(amount)  # (MISSING11, U205: objective.DRAIN_FLOW)
        # (MISSING5, A67-596: objective.ES_OFFERED) Self Sacrifice's Energy Shield a second, at the uses the income holds
        if (offered := (getattr(self, "self_sacrifice_in", None) or (0.0, 0.0))[1]) > 0:
            own[ES_OFFERED] = float(offered)
        if (placing := getattr(self, "totem_placing_spend", 0.0) or 0.0) > 0:  # (MECHBB4: objective.TOTEM_PLACING_MANA)
            own[TOTEM_PLACING_MANA] = placing
        # (SEARCH29: the equipped Alloy rares' mean-outcome DPS factor, alloys.py; none: no field)
        if (scale := alloy_product(getattr(self, "equipped", None))) != 1.0:
            own[ALLOY_FIELD] = scale
        # (PARSE17 row 1090: models.BLEED_CHAIN_FIELD; PARSE18 row 2: models.COND_CHAIN_FIELD; MISSING11 U175: below 0 where
        # PoB's scored part reaches more than a use of the skill does)
        from builder.search import packs

        own.update(packs.own_chains(self))
        for key, name in ((PACK_PLACE, "pack_place"), (PACK_EVERY, "pack_every")):  # (MISSING6, O9: a totem main's placing)
            if (seconds := getattr(self, name, 0.0) or 0.0) > 0:
                own[key] = float(seconds)
        # (SEARCH48: a pool that pays no Skill cost, MECHC51's build.cost_pools_replaced: objective.COST_REPLACED)
        for pool in getattr(self, "cost_pools_replaced", None) or {}:
            own[COST_REPLACED + pool] = 1
        # (SEARCH68; COV78's Jarngreipr via the manager 9 Dec 00:34) a model's lowered attribute requirement
        # (build.req_overrides = {"ReqStr": (PoB's ReqStr it was computed from, the lowered need)}): Objective.prepare
        # applies it only while PoB's own requirement still reads that number (objective.with_req_overrides)
        if overrides := getattr(self, "req_overrides", None):
            own[REQ_OVERRIDES_FIELD] = {k: tuple(v) for k, v in overrides.items()}
        if (lived := getattr(self, "lived_uses", None)) is not None:  # (MISSING13, U272: lived_hits' note)
            own[lived_hits.FIELD] = lived
        return {**self.recovery_sources, **self.extra_stats, **self.boss_stats, **own}

    def alloy_product(self, skip: str | None = None) -> float:
        """The product of the equipped items' alloy_scale (every slot but `skip`)."""
        return alloy_product(getattr(self, "equipped", None), skip)

    # Snapshots ---------------------------------------------------------------------------------

    # (SEARCH56; TIME4's d7e729d7 for bypass_round, the manager's 12:51 ruling: one fix point) Build.__init__'s own fields
    # (the engine, the search's hooks, counters, clocks, caches tied to the build object) plus what restore sets itself:
    # never carried. Every OTHER attribute is a value a model set on the build during an apply pass (~106 on 2b75d:
    # kills, side_rows, trigger_rates, orb_presses, ...), several read again before the next apply sets them
    # ("round-behind"): a restore used to keep the rejected trial's. tests/test_search56_carried pins this list to __init__.
    OWN_FIELDS = frozenset({
        "engine", "ctx", "objective", "report", "label", "stats", "score", "evals", "_stonefist", "commits", "started",
        "phase", "_last_report", "equipped", "alloy_raws", "locked_slots", "reverts", "after_load", "snapshot_state",
        "restores", "item_rescore_restores", "drifts", "over_budget", "extra_stats", "character_runes", "squire_gear", "coins", "boss_stats", "recovery_sources",
        "enemy_side", "enter_side",
        "reassume", "rescored", "close_rescored", "close_seconds", "model_gem", "gem_settle", "gem_rescored",
        "gem_rescore_restores", "gem_rescore_log", "gem_rescore_seconds", "judge_seconds", "judge_log", "judge_settle",
        "judge_keeps", "judge_fit", "_gem_trial", "uptime_whatif", "uptime_whatif_fields", "_uptime_reweigh", "stopped",
        "_model_texts", "stop_at", "item_trial_deadline", "promise_end", "gem_trial_deadline", "settle_log", "trial_log", "trials_unpaid", "trials_cut",
        "trials_refused_at"})
    # Set later but not model values: restore's own field, and flasks.fight_length's cache keyed on the PoB state (kept
    # across a restore: an entry for another state is never read for this one)
    CARRY_SKIP = frozenset({"recovery_main_hits", "_stock_fights"})

    def carried(self) -> dict:
        """(SEARCH56) The values the models carry on the build object (every attribute outside OWN_FIELDS / CARRY_SKIP),
        deep-copied: a nested container changed in place later can't reach the copy (d7e729d7's one-level copy could)."""
        skip = self.OWN_FIELDS | self.CARRY_SKIP
        return {k: _carry_copy(v) for k, v in vars(self).items() if k not in skip}

    def put_carried(self, carried: dict) -> None:
        """(SEARCH56) Put carried()'s values back, and drop a carried value set since (the saved state had none: its
        reader's default, as before its first apply)."""
        skip = self.OWN_FIELDS | self.CARRY_SKIP
        for k in [k for k in vars(self) if k not in skip and k not in carried]:
            delattr(self, k)
        for k, v in carried.items():
            setattr(self, k, _carry_copy(v))

    def snapshot(self) -> dict:
        snap = {"xml": self.call("exportXml")["xml"], "equipped": dict(self.equipped), "score": self.score,
                "stats": dict(self.stats), "extra_stats": dict(self.extra_stats),
                "recovery_sources": dict(self.recovery_sources), "character_runes": dict(self.character_runes),
                "squire_gear": dict(self.squire_gear),  # (ITEMS22: not in the XML)
                "coins": [dict(c) for c in getattr(self, "coins", None) or []],  # (ITEMS24)
                # (SEARCH50; MECHB78's note, the manager 29 Nov ~19:08) the main skill's own share of each recovery
                # source (MECHC74: Assumptions.life_mana_income sets it beside recovery_sources): kept with them, so a
                # restored state reads its own, not the last trial's (models.main_hit_income's clamp only bounded it)
                "recovery_main_hits": dict(getattr(self, "recovery_main_hits", None) or {}),
                "config": dict(self.call("getConfig")["input"])}
        if CARRY:
            snap["carried"] = self.carried()
        else:  # (R10 NEWS3, the manager 10 Dec 13:26: the 1.0 virtual class / ascendancy / nodes PoB's XML lacks)
            from builder.preview import master_at_arms

            snap["virtual"] = master_at_arms.virtual_state(self)
        if self.snapshot_state is not None:
            snap["search"] = self.snapshot_state[0]()
        if getattr(self, "enter_side", None) is not None:  # (MISSING6, U104: whose numbers these are, both_halves)
            snap["side"], snap["half"] = self.enemy_side, self.objective.half
        return snap

    def restore(self, snap: dict) -> None:
        if snap.get("side") is not None and getattr(self, "enter_side", None) is not None:
            if snap["side"] != self.enemy_side:  # (MISSING6, U104: first back to that side's enemy, request and caches)
                self.enter_side(snap["side"])
            self.objective.half = snap["half"]
        self.squire_gear = dict(snap.get("squire_gear") or {})  # (ITEMS22: call() re-applies them after the load)
        self.coins = [dict(c) for c in snap.get("coins") or []]  # (ITEMS24: call() re-applies them after the load)
        self.call("loadXml", xml=snap["xml"])
        if snap.get("virtual"):  # (R10 NEWS3: POE2_SEARCH_CARRY=0's snapshot; with CARRY on, carried() keeps them)
            from builder.preview import master_at_arms

            master_at_arms.put_virtual_state(self, snap["virtual"])
        # (SEARCH33, probes POE2T5484-5486) PoB writes a config input at its own default as a Placeholder, which loads as
        # unset: the search's "Boss at 2 m" (enemyDistance 20, PoB's default) came back unset after every restore,
        # conditions.sync dropped the distance choice for the 5 m natural one, and Blasphemy's Despair left the boss for
        # every trial after the first taken back (each support trial on 2b75b read x0.82: the 3-support main-group trap
        # and much of the seed spread). The inputs the reload dropped or changed go back before the hooks run
        if snap.get("config") is not None:
            now = self.call("getConfig")["input"]
            lost = {k: v for k, v in snap["config"].items() if now.get(k) != v}
            if lost:
                self.call("setConfig", vars=lost, fields=[])
        self.equipped = dict(snap["equipped"])
        self.extra_stats = dict(snap.get("extra_stats") or {})
        self.recovery_sources = dict(snap.get("recovery_sources") or {})
        self.recovery_main_hits = dict(snap.get("recovery_main_hits") or {})  # (SEARCH50: with recovery_sources)
        self.character_runes = dict(snap.get("character_runes") or {})  # (the XML carries the slots' runes)
        if "carried" in snap:  # (SEARCH56: before the scoring state, whose BUILD_FIELDS then win as before)
            self.put_carried(snap["carried"])
        if self.snapshot_state is not None and "search" in snap:
            self.snapshot_state[1](snap["search"])
        for hook in self.after_load:
            hook()
        self.refresh()
        self.restores += 1
        drift = self.score - snap["score"]
        if abs(drift) > EPSILON and math.isfinite(drift):
            self.drifts.append(drift)

    # Facts -------------------------------------------------------------------------------------

    def groups(self) -> list[dict]:
        return self.call("groups")["groups"]

    def main_group(self) -> dict | None:
        result = self.call("groups")
        index = result["mainSocketGroup"]
        return result["groups"][index - 1] if 0 < index <= len(result["groups"]) else None

    def spent(self) -> float:
        """Divines spent on items, runes in character rune slots and priced gems."""
        total = sum(option.price or 0.0 for option in self.equipped.values())
        total += sum(price or 0.0 for _, price in self.character_runes.values())
        total += sum(option.price or 0.0 for option in (getattr(self, "squire_gear", None) or {}).values())  # (ITEMS22)
        gem_copies: dict[str, int] = {}
        groups = self.groups()
        total += self.squire_weapon_price(groups)
        for group in groups:
            for gem in group["gems"]:
                priced = self.ctx.gem_price(gem["name"]) if gem["support"] else None
                if priced:
                    total += priced[0] or 0.0
                if gem["support"]:
                    gem_copies[gem["name"]] = gem_copies.get(gem["name"], 0) + 1
        return total + self.owned_extra(gem_copies)

    def squire_weapon_price(self, groups: list[dict]) -> float:
        """(META2; AUDIT93 A67-294, an OVERCOUNT on budgeted requests) Summon Squire wields a COPY of your main-hand
        weapon in the bridge (engine/bridge.lua installSocketCompanions; models.COMPANION_ASSUMED), a second weapon you
        buy: its price is charged again while an enabled Squire group holds a skill and the weapon is one it may wield
        (models.SQUIRE_WEAPONS; a Quarterstaff is PoB's Staff / Warstaff), as the bridge decides. (RESEARCH113, the
        manager 17:03: the Squire has its OWN gear, so pricing a weapon for it is right; the copy of yours is a stand-in
        until he has a weapon of his own: squire_gear.round_, SQUIRE2.) (AUDIT93 A67-301) wherever Summon Squire
        sits in the group (an imported group in another order), as the bridge copies the weapon wherever it sits."""
        from builder.search import missing9, models

        if (getattr(self, "squire_gear", None) or {}).get("Weapon 1"):  # (SQUIRE2: he holds his own, priced in spent())
            return 0.0
        option = self.equipped.get("Weapon 1")
        if option is None or not (price := missing9.copy_price(self, option)):  # (A67-610: an owned weapon frees ONE copy, yours)
            return 0.0
        kind = option.type if option.type != "Staff" or option.sub_type == "Warstaff" else None
        if kind not in models.SQUIRE_WEAPONS:
            return 0.0
        for group in groups:
            gems = [g for g in group.get("gems") or [] if g.get("enabled", True)]
            if (group.get("enabled", True) and any(g["name"] == "Summon Squire" for g in gems)
                    and any(not g["support"] and g["name"] != "Summon Squire" for g in gems)):
                return float(price)
        return 0.0

    def owned_extra(self, gem_copies: dict[str, int]) -> float:
        """(UI5; THE USER 10 Dec: an 'owned' entry frees ONE copy) the market price of the gem copies the build uses
        beyond the owned entries (an owned gem is priced 0 wherever the search weighs it, Context.gem_price). Augments:
        an item's price already holds each rune at what RuneCatalog.price charged it (0 only for the owned copies), so
        only the character rune slots, priced from Context.augment_prices, are counted here."""
        owned = getattr(self.ctx, "owned_counts", None)
        if not owned or not (owned["gems"] or owned["augments"]):
            return 0.0
        extra = 0.0
        for name, have in owned["gems"].items():
            beyond = gem_copies.get(name, 0) - have
            market = self.ctx.gem_price(name, owned=False) if beyond > 0 else None
            if market and market[0]:
                extra += beyond * market[0]
        if owned["augments"]:
            in_items: dict[str, int] = {}
            for option in self.equipped.values():
                for rune in getattr(option, "runes", None) or ():
                    in_items[rune] = in_items.get(rune, 0) + 1
            market = getattr(self.ctx, "augment_market", {}) or {}
            free_left = {n: max(have - in_items.get(n, 0), 0) for n, have in owned["augments"].items()}
            for rune, price in self.character_runes.values():
                if rune in free_left and not price:  # (priced 0 as owned: free only while an owned copy is left)
                    if free_left[rune] > 0:
                        free_left[rune] -= 1
                    else:
                        extra += market.get(rune) or 0.0
        return extra


def own_factor(case: dict) -> dict:
    """(MISSING13, U232; E0, 25 Dec, real PoB POE2T38811) The DPS factor of the item a real trial wears (item_deltas put it on
    the case: the other slots' product x the tried item's own). added_stats() reads the EQUIPPED options, and during a trial the
    slot still holds the option it replaces: a plain item kept the replaced Alloy (Essence, Serle, Astrid, augment) item's
    factor, and an Alloy item lost its own. No factor on the case: nothing (no such item is on and none is tried)."""
    factor = (case.get("extra") or {}).get(ALLOY_FIELD)
    return {} if factor is None else {ALLOY_FIELD: factor}


def alloy_product(equipped: dict | None, skip: str | None = None) -> float:
    """(SEARCH29) The product of the equipped items' alloy_scale (alloys.py), every slot but `skip`."""
    scale = 1.0
    for slot, option in (equipped or {}).items():
        if slot != skip:
            scale *= getattr(option, "alloy_scale", 1.0) or 1.0
    return scale
