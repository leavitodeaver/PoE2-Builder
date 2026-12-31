"""Passive tree block (PLAN.md §5.2.2).

- Grow: every reachable target (small nodes nearby, notables and keystones further out) is scored
  as its whole path from the current tree in one what-if; the best gain per point is allocated.
  Values are kept between steps and only the top few and the changed paths are rechecked (lazy
  greedy), with a full recheck every few allocations.
- Steiner pairs: during full rechecks, pairs of strong targets are scored as the union of their
  paths, so two notables behind shared travel nodes can win together.
- Prune and regrow: branches that give least per point are removed and the points regrown; the
  change is kept only if the build ends better.
- Attributes: each allocated attribute node's Str/Dex/Int is a decision of its own; with
  Pathfinder's Traveller's Wisdom also 5% increased Damage, defences or Cost Efficiency.
- Ascendancy: every connected allocation of the ascendancy's points is enumerated and scored
  (with one option per multiple-choice node).

Forbidden passives never appear as targets or on a path; required passives are never removed.
"""

from __future__ import annotations

import contextlib
import math
import os
import random
import re
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

from builder import rules10
from builder import clock
from builder.search import fine_turns  # (U330 C)
from builder.search.state import EPSILON, Build, OutOfTime

SMALL_REACH = 3
FAR_REACH = 9
TOP_RECHECK = 8
FULL_EVERY = 12
PAIR_POOL = 10
ASCENDANCY_POINTS = 8  # (all 4 sets; the build's own: level_ascendancy_points)


def level_ascendancy_points(build) -> int:
    """(GGG6 turn 2, the manager 07:53; an OVERCOUNT before for low-level requests) The ascendancy points the build's
    character level has reached: engine/bridge.lua BRIDGE_QUEST.ascendancyPoints (2 a set, sets at area level 22 / 38 /
    55 / 65) through pointBudget; ASCENDANCY_POINTS with no build or no answer."""
    call = getattr(build, "call", None)
    if not callable(call):
        return ASCENDANCY_POINTS
    try:
        got = call("pointBudget").get("ascendancy")
    except Exception:  # noqa: BLE001 (a fake build in a pure test)
        return ASCENDANCY_POINTS
    return int(got) if isinstance(got, (int, float)) else ASCENDANCY_POINTS
# Meta skills ascendancy notables grant that the search fills (Tree.fill_granted): Deadeye's Called Shots (a Mark) and
# Mirage Deadeye (a ranged Attack), Smith of Kitava's Fire Spell on Hit (a Fire spell, gems.granted_meta_round), Martial
# Artist's Hollow Form (the main melee Attack moved into it, gems.hollow_round).
GRANTED_METAS = ("Called Shots", "Mirage Deadeye", "Fire Spell on Hit", "Hollow Form")
ASCENDANCY_CASES = 1500  # most allocations scored exactly in one round
# (U330 B, behind quick_turn's switch) A round with a stop asks as many as it has time for. A Smith of Kitava's 1,000 and more took
# 12 to 18 s: every round of the improving tasks was stopped in the middle with nothing read, no point was spent, and the finish
# then made the whole round, 141 and 184 s in a search of 300 (POE2T39925, 30 Dec 2026). The strongest notables come first,
# as before (narrowed_allocations); what one what-if takes is read off the batch that ranks them
CASES_SHARE = 0.5  # of the time to the stop, for the allocations; the rest settles the best and tries the next (LOW)
CASES_LEAST = 40  # always asked (LOW)
STRENGTH, DEXTERITY, INTELLIGENCE = 1, 2, 3
GRANTS_SKILL = re.compile(r"Grants Skill: (?:Level \S+ )?(.+)$")
TRIALS = 2  # ascendancy allocations tried for real when they grant a skill an assumption uses
# (GGG3, BUILDTEST7 F7) when the round's best allocation loses on the real calculation, the next best few (by the what-if,
# each with a set of notables the lost ones don't all hold) are tried for real before giving up
FALLBACKS = 4
# (GGG3) an ascendancy node granting main-tree passive points (1.0: "Grants 1 Passive Skill Point", 5 nodes on the 1_0 tree;
# MECHR60: and Pathfinder's two Paths, 4 each)
GRANTS_POINTS = re.compile(r"^Grants (\d+) Passive Skill Points?$")
# Traveller's Wisdom: "Attribute Passive Skills can instead grant 5% increased Damage / Armour,
# Evasion and Energy Shield / Cost Efficiency" (bridge attribute options 4-6). It is worth nothing
# until the attribute nodes choose, so the ascendancy round tries it for real.
TRAVELLERS_WISDOM = "Traveller's Wisdom"
# (ITEMS25, the manager 17 Dec 08:20) an ascendancy notable whose worth is the Prospero's Coins it lets the build wear
# (the Assassin's Prospero's Blade: "You can equip up to 2 Prospero's Coins"; its own lines score ~nothing). A what-if
# can't see coins: they are chosen by the Gear tail (builder/search/coins.py), so the round tries the best allocation
# holding the node for real with the coin round run (coin_trial), and, while coins are worn, an allocation without the
# node is charged the coins' gain (they come off with it; before, its what-if kept them on: an OVERCOUNT of dropping it)
COIN_TRIAL_SECONDS = 120.0  # (a coin trial with no round deadline: the coin round's own limit; its first screen is ~321 recalcs)
COIN_SLOTS_LINE = re.compile(r"You can equip up to \d+ Prospero's Coins")
# (SEARCH37; THE USER, 23 Nov, on the Oracle build: "ascendancies are very powerful ... it should either do that or figure
# out a way to use the nodes it chooses to take") Ascendancy notables whose whole worth is the main-tree passives they let
# the tree take: they score 0 alone, so the round never chose them. Which (checked: every ascendancy node's lines in PoB's
# TreeData 0_5 tree.json against "allocat|paths not taken|without being connected|unlock", and every unlockConstraint:
# only Oracle's 197 nodes hang on an ascendancy node; RESEARCH49 R49-9 for Oracle's two; Pathfinder's two by the tree's
# text and PoB's ModCache AlternateClassStart only, game files UNVERIFIED): Oracle's The Unseen Path ("Walk the Paths Not
# Taken": 197 Oracle-only nodes, PoB's unlockConstraint) and Entwined Realities (non-keystone passives in Medium radius of
# allocated keystones without a connection: PoB's AllocateFromNodeRadius, offered by bridge.frontier at one point), and
# Pathfinder's Path of the Sorceress / Path of the Warrior (PoB's AlternateClassStart). Each gets a real trial: the best
# allocation holding it, then the tree's prune-and-regrow for UNLOCK_SHARE of the step's time (at most UNLOCK_SECONDS),
# kept only if it ends higher than the same regrow on the best allocation without it (a fair control: the regrow alone
# may gain). LOW: the two time numbers.
UNLOCK_LINE = re.compile(r"Walk the Paths Not Taken|can be allocated without being connected to your tree"
                         r"|Can Allocate Passive(?: Skill)?s from the \w+'s starting point", re.IGNORECASE)
UNLOCK_SHARE = 0.25
UNLOCK_SECONDS = 90.0
TRAVELLER_OPTIONS = (4, 5, 6)
# (BLOCK178, 12 Dec; TRAIN178's blocker, the hard-stop and jewel-unlock real-PoB tests) A passive that puts damage on Mana
# before Life (the Mind over Matter keystone, 1.0 "All Damage is taken from Mana before Life"; the "N% of Damage is taken
# from Mana before Life" notables; the per-type "N% of Lightning Damage ..." lines: PoB's DamageTakenFromManaBeforeLife /
# {Type}DamageTakenFromManaBeforeLife, ModCache) moves the Mana cost cap (recovery.mom_mana_drain, MODEL13), and the
# cap is re-read only at a resolve (Assumptions.mana_cap). So a grow commit read the passive's survival under the OLD cut:
# the hard-stop test's Explosive Spear took the keystone (13,597/s of hits on Mana, 42.5 regen after its "50% less Mana
# Recovery Rate", 1.76 hits/s against a 34 cost: no cast ever paid) at -85.3, and the next settle read it at NO damage
# (-1,000,090.97, POE2T22783). Such a commit is resolved first and kept only if the resolved score doesn't lose (the
# slot-restricting passives' rule above it), from a snapshot so the cut goes back with it.
MANA_BEFORE_LIFE = re.compile(r"taken from Mana before Life", re.I)
MANA_BEFORE_LIFE_JUDGED = os.environ.get("POE2_SEARCH_MANA_BEFORE_LIFE_JUDGED", "1") != "0"  # ("0": the old commit)
# (SEARCHB35, BUILDTEST12's F42, a x4.8 loss the score itself sees) BLOCK178's judge reads such a passive resolved when
# it is TAKEN, against the build of that moment; nothing judged it again. bt23 (Stormweaver Arc, main b370a0ec7,
# POE2T33821) kept the Mind Over Matter keystone 45918: 852.5 Mana/s of the boss's hits on Mana, regen halved, Arc held at
# x0.165 (1,469), while the same build without it scores 6,994 with every floor met (real PoB POE2T33823). A floor step
# keeps such a passive while it cuts the floors' penalty and leaves ANY damage (floor_step: "may trade damage, never
# all"), and Mind over Matter adds Mana to every max-hit pool, so a floor short at the time buys it; the gear that later
# meets the floor never gives it back. So each search pass (the "mana first" step) and the finish (before the regrows)
# try the build without each such passive (Tree.mana_first_rejudge): kept out only if no further from the request and
# higher. POE2_SEARCH_MANA_FIRST_REJUDGE=0: off.
MANA_FIRST_REJUDGE = os.environ.get("POE2_SEARCH_MANA_FIRST_REJUDGE", "1") != "0"
# (SEARCHB35 item 2b, the manager 19 Dec 10:05) the re-judge also tries the NON-keystone nodes whose lines worsen the cost
# cap (Tree.mana_first_nodes(minor=True): the Mana-to-Life conversion travel nodes, "N% less Mana Recovery" drawbacks,
# "reduced maximum Energy Shield" under Mind over Matter): the prune's what-ifs never re-read the cap, so one taken while
# it paid stays once it no longer pays. Each try costs two resolves, a floor repair and a grow, so at most this many a
# call (each pass, and the finish), the longest untried first, a lost one not again on an unchanged build. LOW (a search
# effort setting, not a game rate). 0: keystones and Mind over Matter lines only.
MANA_FIRST_MINOR = int(os.environ.get("POE2_SEARCH_MANA_FIRST_MINOR", "2"))
# (R10 MODEL21, AUDIT89 A67-187: BLOCK178 closed only the Mind over Matter lines) Any passive that moves the Mana economy
# the cost cap reads (Assumptions.mana_cap: Mana costs, Mana regeneration / recovery / leech / recoup, maximum Mana for
# the fight's starting pool) is also scored on the held cut until the next resolve. One that makes it WORSE (increased
# or more cost, reduced or less recovery / regeneration / maximum Mana, a "-N to maximum Mana") can start or deepen a
# cut: an OVERCOUNT, so it is always judged resolved; one that makes it better matters only while the cap binds now
# (build.cost_cap_paid under 1: an UNDERCOUNT of its gain), so it is judged resolved only then (otherwise the resolve buys
# nothing, and Mana regeneration notables are common). Removals likewise (recap_removed). The words: MANA_ECONOMY finds
# the line, MANA_WORSE its direction (LOW-MEDIUM: a line naming both reads as worse, the cautious side). 1.0 words a
# cost cut as "N% increased Mana Cost [Efficiency]" (better) and a cost rise "reduced ... Cost Efficiency" (worse): the
# Efficiency lines read the other way round (1.0 tree: 224 economy nodes, 17 Mind over Matter ones; ggg-tree
# 1.0.0-preview data.json, scratch/model21/cnt.py).
MANA_ECONOMY = re.compile(r"\bMana\b.*\b(Costs?|Recovery|Regeneration|Regenerated?|Leech(ed)?|Recoup(ed)?)\b"
                          r"|\b(Costs?|Leech(ed)?|Recoup(ed)?|Regenerat\w*|Recover\w*)\b.*\bMana\b|\bmaximum Mana\b",
                          re.I)
MANA_WORSE = re.compile(r"\b(increased|more)\b.*\bCosts?\b(?!\W*Efficiency)|\bCosts?\b(?!\W*Efficiency).*\b(increased|more)\b"
                        r"|\b(reduced|less)\b.*\bCosts?\W*Efficiency"
                        r"|\b(reduced|less)\b.*\b(Recovery|Regeneration|Leech|Recoup|maximum Mana)\b"
                        r"|^\s*-\d+(\.\d+)? to maximum Mana", re.I)
# (R10 MODEL22, AUDIT90 A67-214) a skill-cost line that names no Mana (1.0 tree, ggg-tree 1.0.0-preview data.json,
# scratch/model22/a214.py: 8 nodes cut costs, "N% increased Cost [Efficiency] [of Attacks]", "Storm and Plant Spells ...
# cost N% less", "Blue: Skills have N% less cost", the totem and Attribute ones; 9 raise the Life cost, "N% increased Life
# Cost of Skills", which the cost cap reads for a Life-cost main): judged as MANA_ECONOMY's lines (MANA_WORSE gives the
# direction). Not: Reservation lines (Spirit), Rage costs (no cost cap pool), "Damage with ... that cost Life" lines.
COST_ECONOMY = re.compile(r"^(?!.*\b(Reservation|Rage\W*cost|Damage with)\b).*\bCosts?\b", re.I | re.S)
MANA_ECONOMY_JUDGED = os.environ.get("POE2_SEARCH_MANA_ECONOMY_JUDGED", "1") != "0"  # ("0": BLOCK178's rule alone)
# (SEARCHB35 row 3: the same take-time mismatch for the other cost-pool lines; 1.0 tree tree-1_0-73854d1, every node's
# lines read with scratch/searchb35/costlines.py) lines the cost cap reads that MANA_WORSE missed, so they were judged
# resolved only while the cap binds:
# - a cost multiplied, not "increased": Eldritch Battery's "Mana Costs are Doubled" (57513);
# - a cost moved to the Life pool: Blood Magic's "Skill Mana Costs Converted to Life Costs" and "You have no Mana"
#   (51749), the 18 "N% of Skill / Spell Mana Cost(s) Converted to Life Cost(s)" nodes (Price of Freedom, Blood Rush,
#   Blood Transfusion, Tukohama's Brew, the "Life Costs" travel nodes), Blood Mage's Sanguimancy "Skills gain a Base
#   Life Cost equal to Base Mana Cost" (8415), an item's "Gain N% of Mana Cost as Extra Life Cost" (The Covenant):
#   whether it helps or hurts depends on which pool binds after it, so it is judged on the cautious side, always;
# - the build's OWN Life recovery cut ("Cannot Recover Life other than from Leech", Vaal Pact 33369; "50% less Life
#   Recovery from Flasks", Eternal Youth 33404), which the cap reads for a main that pays Life: judged while the build
#   has a Life cost (LifePerSecondCost > 0). Lines about enemies / targets / minions / allies are not the build's own.
# POE2_SEARCH_COST_POOL_JUDGED=0: as before.
COST_POOL_WORSE = re.compile(r"\bCosts?\b.*\b(Doubled|Tripled)\b|\bMana Costs?\b.*\bConverted to Life Costs?\b"
                             r"|\bBase Life Cost equal to\b|\bas Extra Life Cost\b|^\s*You have no Mana\b", re.I)
LIFE_RECOVERY_WORSE = re.compile(r"^(?!.*\b(Enem(y|ies)|Targets?|Minions?|All(y|ies)|Companions?)\b)(?=.*\bLife\b)"
                                 r".*(\bCannot Recover Life\b|\b(reduced|less)\b.*\b(Recovery|Regeneration|Leech)\b)",
                                 re.I | re.S)
COST_POOL_JUDGED = os.environ.get("POE2_SEARCH_COST_POOL_JUDGED", "1") != "0"
# (SEARCHB35, the manager 19 Dec 10:05, item 2a) while Mind over Matter is held, its drain is the boss's damage that gets
# PAST Energy Shield, less what Energy Shield's recovery refills (recovery.mom_mana_drain: past_energy_shield), so a line
# that cuts the build's own Energy Shield or its recovery deepens the drain the cost cap takes off the Mana: Zealot's Oath
# 52 / Scarred Faith 49547 "Energy Shield does not Recharge", Scarred Faith's "You cannot Recover Energy Shield from
# Regeneration", Eternal Youth 33404 "Life Recharges instead of Energy Shield", "N% reduced / less Energy Shield
# Recharge Rate / Recovery / maximum Energy Shield", "N% reduced Armour, Evasion and Energy Shield" (Cooked 56776 and
# its travel nodes), "-N to maximum Energy Shield" (1.0 tree tree-1_0-73854d1,
# scratch/searchb35/eslines.py). Judged resolved while the build holds a Mind over Matter share (recovery.mom_shares on
# the scored stats), else they don't touch the cap. A BETTER Energy Shield line (more ES, faster recharge) shrinks the
# drain: its gain is unseen until the next resolve (an UNDERCOUNT of its value, not judged: every defence node would
# cost a resolve). Lines about enemies / targets / minions / allies are not the build's own.
ES_WORSE = re.compile(r"^(?!.*\b(Enem(y|ies)|Targets?|Minions?|All(y|ies)|Companions?)\b)(?=.*\bEnergy Shield\b)"
                      r".*(\bdoes not Recharge\b|\bcannot Recover Energy Shield\b|\bRecharges? instead of Energy Shield\b"
                      r"|\b(reduced|less)\b.*\b(Recharge|Recovery|Regeneration|Recoup|maximum Energy Shield)\b"
                      r"|\b(reduced|less)\b[\w ,]*\bEnergy Shield\s*$|^\s*-\d+(\.\d+)? to maximum Energy Shield)",
                      re.I | re.S)


def cost_cap_line(line: str, binding: bool, life_cost: bool, mom_held: bool = False) -> bool:
    """(SEARCHB35: one line's rule, Tree.mana_before_life's) the line moves the cost cap so that a commit holding it is
    judged resolved: it puts damage on Mana before Life (always); it worsens the Mana / cost economy (always) or betters
    it (while the cap binds: `binding`); it multiplies a cost or moves one to Life (COST_POOL_WORSE, always); it cuts the
    build's own Life recovery while the build pays Life (`life_cost`, LIFE_RECOVERY_WORSE); it cuts the build's own
    Energy Shield or its recovery while Mind over Matter is held (`mom_held`, ES_WORSE)."""
    line = line or ""
    if MANA_BEFORE_LIFE.search(line):
        return True
    if not MANA_ECONOMY_JUDGED:
        return False
    if (MANA_ECONOMY.search(line) or COST_ECONOMY.search(line)) and (binding or MANA_WORSE.search(line)):
        return True
    return COST_POOL_JUDGED and bool(COST_POOL_WORSE.search(line) or (life_cost and LIFE_RECOVERY_WORSE.search(line))
                                     or (mom_held and ES_WORSE.search(line)))


# (FINALIZE5; AUDIT86 A67-179, the manager 11 Dec 23:59) the quick fill keeps a node that isn't a loss, and the score is
# DPS and the floors only: a Keystone's trade-off or a node's drawback line costs it nothing there. Such a node is kept
# only for a real gain (costed_node). Keystones by their type; other nodes by their lines (DRAWBACK): a cautious text
# match, LOW (a false hit only makes the fill stricter: grow can still take the node on its score, and a point left is
# named in "Not finished"). POE2_SEARCH_QUICK_FILL_COSTED=0: as before
QUICK_FILL_COSTED = os.environ.get("POE2_SEARCH_QUICK_FILL_COSTED", "1") != "0"
DRAWBACK = re.compile(r"\b(cannot|can't|does not|do not|no longer|never|lose|loses|instead|removed)\b"
                      r"|\bless\b(?!.*\b(taken|cost|costs|reservation)\b)"
                      r"|\breduced\b(?!.*\b(taken|cost|costs|reservation)\b)"
                      r"|\bincreased\b.*\b(taken|cost|costs|reservation)\b"
                      r"|(^|\s)-\d")


def costed_node(candidate: "Candidate") -> bool:
    """(FINALIZE5, A67-179) A Keystone, or a node one of whose lines reads as a drawback (DRAWBACK)."""
    if candidate.kind == "Keystone":
        return True
    return any(DRAWBACK.search(line.lower()) for line in candidate.lines)


@dataclass
class Candidate:
    id: int
    path: tuple[int, ...]
    value: float = -math.inf  # score gain per point when last evaluated
    gain: float = -math.inf
    stamp: int = -1  # evaluation round; values from older rounds are stale
    socket: bool = False  # (JEWEL1) the target is an empty jewel socket: its what-if adds Tree.socket_value
    kind: str = ""  # (FINALIZE5, A67-179) the node's type (frontier's): "Keystone", "Notable", ...
    lines: tuple[str, ...] = ()  # (FINALIZE5) its lines, when the frontier was asked for them

    @property
    def cost(self) -> int:
        return len(self.path)


def rooted_subsets(root: int, adjacency: dict[int, list[int]], limit: int, free: frozenset[int] = frozenset(),
                   group: dict[int, object] | None = None) -> list[frozenset[int]]:
    """Every connected node set containing `root` with at most `limit` nodes besides it, each
    once (extension-set enumeration). (GGG3) `free` nodes cost no point (PoB's isFreeAllocate: bt5's probe POE2T20465 held
    a Weapon Mastery the old count took for a point, 7 of 8 spent) and are still taken once the points are gone; at most
    one free node per `group` key (default: the node itself)."""
    found: list[frozenset[int]] = []
    group = group or {}

    def extend(current: frozenset[int], extension: list[int], excluded: set[int]) -> None:
        found.append(current)
        full = len(current) - 1 - len(current & free) >= limit
        used = {group.get(n, n) for n in current & free}
        if full and not free:
            return
        extension = list(extension)
        excluded = set(excluded)
        while extension:
            node = extension.pop()
            if (full and node not in free) or (node in free and group.get(node, node) in used):
                excluded.add(node)  # (never allowed deeper in this branch either: full stays full, used stays used)
                continue
            grown = extension + [n for n in adjacency[node]
                                 if n not in current and n not in excluded and n not in extension and n != node]
            extend(current | {node}, grown, excluded)
            excluded.add(node)

    extend(frozenset([root]), list(adjacency[root]), set())
    return found


def ascendancy_choices(core: dict[int, list[int]], options: dict[int, list[int]], required: set[int],
                       banned: set[int]) -> tuple[dict[int, list[int]], dict[int, list[int]], set[int]]:
    """(GGG2; AUDIT78 A67-134 / A67-135) The ascendancy round's graph with the request's passives applied:
    - banned nodes leave `core` (with every link to them, so no allocation passes through them) and banned options leave
      their parent's `options` (A67-135: the round never read the bans; only the final check caught them);
    - a required choose-one OPTION (isMultipleChoiceOption: never in `core`, so allocations() could hold no subset with
      it and the round allocated NOTHING, A67-134) becomes its parent required, with the parent's options narrowed to
      the required ones;
    - (GGG5; THE USER, 11 Dec 2026, from play: a choose-one passive "must pick one" of its options; the manager 11:06) a
      choose-one parent (a key of `options`) left with NO option (all banned, or none in the data) leaves `core` as a
      banned node does, so no allocation holds it bare: allocations() would otherwise take it as a plain node (its
      empty option list is falsy) and PoB charges it a point with no option. A request requiring such a parent is
      refused before the search (constraints.choice_issues G3), so `required` never holds one here.
    Returns new (core, options, required); the arguments are left as they were."""
    options = {p: [o for o in opts if o not in banned] for p, opts in options.items() if p not in banned}
    bare = {p for p, opts in options.items() if not opts}
    gone = set(banned) | bare
    options = {p: opts for p, opts in options.items() if p not in bare}
    core = {i: [j for j in links if j not in gone] for i, links in core.items() if i not in gone}
    parent_of = {o: p for p, opts in options.items() for o in opts}
    picked = {i for i in required if i in parent_of}
    for option in picked:
        parent = parent_of[option]
        options[parent] = [o for o in options[parent] if o in picked]
    return core, options, (set(required) - picked) | {parent_of[o] for o in picked}


# (POE2T39948, 30 Dec 2026: a Master at Arms delivered with 0 of 8 ascendancy points spent) Three things about ascendancies whose passives
# grant skills or open others: warband_options, warbands, and a granted skill among what a lost try is blamed for. "0": as before
WARBANDS = "POE2_SEARCH_WARBANDS"


def warbands_on() -> bool:
    return os.environ.get(WARBANDS, "1") != "0"


def warband_options() -> frozenset[int]:
    """The options of "Lessons in War", put in before the passives they open: put in after them, Path of Building refused those, and an
    allocation of 8 points stood there with 5."""
    from builder.preview.master_at_arms import REAL_LESSONS

    return frozenset(REAL_LESSONS) if warbands_on() else frozenset()


def warbands(core: dict[int, list[int]], ctx: Callable[[], Any]) -> tuple[dict[int, list[int]], Callable[..., bool]]:
    """Master at Arms' "Lessons in War": each warband opens its own four passives alone, and the four "Select a Warband ..." places hold
    nothing. An allocation that mixes them, Brinerot with "Molten Offering", had its strangers dropped by Path of Building: 4 of 8
    points spent. (`core` without the empty places, whether a set of passives, with its picks where they are known, is one the game
    allows)."""
    if not warbands_on():
        return core, lambda *_: True
    from builder.preview.master_at_arms import LESSONS, REAL_FANS, REAL_LESSONS

    if not any(i in REAL_FANS for i in core):
        return core, lambda *_: True
    nodes = ctx().nodes
    empty = {i for i in core if i not in REAL_FANS and any("Select a Warband to reveal" in (s or "") for s in nodes[i].get("stats") or [])}
    core = {i: [j for j in core[i] if j not in empty] for i in core if i not in empty}
    band = {i: lesson for i, name in REAL_FANS.items() for lesson, names in LESSONS.items() if name in names}

    def fits(ids: Any, picks: Any = None) -> bool:
        bands = {band[i] for i in ids if i in band}
        if len(bands) > 1:
            return False
        chosen = {REAL_LESSONS[i] for i in picks or () if i in REAL_LESSONS}
        return not bands or not chosen or bands == chosen

    return core, fits


class Tree:
    socket_value: Callable[[], float] | None = None  # (JEWEL2: class defaults, for a Tree made without __init__)
    fill_socket: Callable[[int, float], bool] | None = None
    anchored: dict[int, set[int]] = {}  # (SEARCHB8: the same; only ever replaced, never changed in place)
    required_ascendancy: set[str] | frozenset[str] = frozenset()  # (MECHR61: the same, as the next two)
    class_name: str | None = None
    ascendancy: str | None = None
    # (ITEMS25) deadline -> True when the coins changed: the search's coin round (coins.coin_round on its Gear; set by the
    # search only when coins may be offered, no budget cap); None: no coin trial
    coin_round: Callable[[float], bool] | None = None

    def restricting(self, adjacency: dict[int, list[int]]) -> dict[int, str]:
        """The nodes here whose lines restrict an equipment slot (gear.SLOT_RESTRICTIONS), with that slot."""
        from builder.search.gear import SLOT_RESTRICTIONS

        nodes, conquered = self.ctx.nodes, self.conquered_lines()
        return {i: SLOT_RESTRICTIONS[line][0] for i in adjacency
                for line in (conquered[i] if i in conquered else nodes.get(i, {}).get("stats") or [])
                if line in SLOT_RESTRICTIONS}

    def mana_before_life(self, ids) -> set[int]:
        """(BLOCK178: MANA_BEFORE_LIFE's note) the nodes here whose lines put damage on Mana before Life; (R10 MODEL21,
        A67-187: MANA_ECONOMY's note) with the nodes that move the Mana economy the cost cap reads, a worse one always,
        a better one while the cap binds now."""
        nodes, conquered = self.ctx.nodes, self.conquered_lines()
        # (R10 MODEL22, AUDIT90 A67-213) a cap of exactly 0 (the main held at x0: the hardest-binding case) binds too
        cap = getattr(getattr(self, "build", None), "cost_cap_paid", None)
        binding = MANA_ECONOMY_JUDGED and cap is not None and cap < 1.0
        life_cost = Tree.pays_life(self)  # (SEARCHB35 row 3: cost_cap_line's Life recovery lines)
        mom_held = Tree.holds_mom(self)  # (SEARCHB35 item 2a: ES_WORSE's note)
        out = set()
        for i in ids:
            for line in (conquered[i] if i in conquered else nodes.get(i, {}).get("stats") or []):
                if cost_cap_line(line, binding, life_cost, mom_held):
                    out.add(i)
                    break
        return out

    def pays_life(self) -> bool:
        """(SEARCHB35 row 3) the build pays a Life cost now (PoB's LifePerSecondCost on the scored stats)."""
        stats = getattr(getattr(self, "build", None), "stats", None) or {}
        try:
            return float(stats.get("LifePerSecondCost") or 0.0) > 0.0
        except (TypeError, ValueError):
            return False

    def holds_mom(self) -> bool:
        """(SEARCHB35 item 2a: ES_WORSE's note) the build holds a Mind over Matter share now (recovery.mom_shares on the
        scored stats: PoB's sharedMindOverMatter / {Type}MindOverMatter)."""
        from builder.search import recovery

        stats = getattr(getattr(self, "build", None), "stats", None) or {}
        try:
            return max(recovery.mom_shares(stats).values()) > 0.0
        except (TypeError, ValueError):
            return False

    def conquered_lines(self) -> dict[int, list[str]]:
        """The lines of the nodes a socketed Timeless jewel conquered (bridge conqueredNodes: PoB replaces a conquered
        keystone by the jewel's keystone; ctx.nodes has the raw tree's lines; "Can't use Helmets" is PoE1 Maraketh data no
        PoE2 jewel grants: gear.SLOT_RESTRICTIONS). Read once per commit."""
        commits = getattr(self.build, "commits", None)
        cached = self.__dict__.get("_conquered")
        if cached is None or cached[0] != commits:
            found = self.build.call("conqueredNodes").get("nodes") or []
            cached = self._conquered = (commits, {int(n["id"]): list(n.get("lines") or []) for n in found})
        return cached[1]

    def __init__(self, build: Build, rng: random.Random) -> None:
        self.build = build
        self.ctx = build.ctx
        self.rng = rng
        self.attribute = STRENGTH
        self.candidates: dict[int, Candidate] = {}
        self.round = 0
        self.allocations_since_full = FULL_EVERY
        self.required: set[int] = set()
        self.required_names: set[str] = set(self.ctx.compiled.request.require.passives)
        # (MECHR61) required ascendancy passives whose name a main-tree passive has too (the Assassin's Marked for Death
        # grants Assassin's Mark, the main tree's doesn't): only the ascendancy round looks for these
        self.required_ascendancy: set[str] = set()
        self.class_name: str | None = None  # the skeleton's, set by the search: names follow it (Context.node_as)
        self.ascendancy: str | None = None
        self.resolve = None  # re-resolves conditions and assumptions (set by the search)
        self.unravelling_option: int | None = None  # (R10 TREE1) The Unravelling's 1.0 option the search chose
        self.checkpoint = None  # marks a kept passive as where the hard stop goes back to (set by the search)
        self.relevant_skill = None  # does granting this skill change an assumption?
        # Takes off gear the build's passives no longer allow (Gear.enforce_restrictions; set by the search): an
        # ascendancy allocation with a restricting notable (Smith's Masterwork) is scored with its slot made legal
        self.enforce = None
        # Fills the group of a meta skill a notable grants (GRANTED_METAS) with what it uses; set by the search
        self.fill_granted = None
        # Nodes kept as a condition's source (builder/search/sources.py): a what-if removing one
        # can't see the condition go, so pruning leaves them alone until a reset or kick
        self.sources: set[int] = set()
        # (JEWEL1, the tree's jewel-socket valuation, on loan from SEARCH-B) What one more filled jewel socket adds to the
        # score (Jewels.socket_value), and filling a socket the tree just took (Jewels.fill_new_socket); both set by Jewels.
        # A socket's what-if counts only its travel nodes (an empty socket gives nothing), so the tree never reached for
        # sockets it would fill: with POE2_SEARCH_JEWEL_SOCKETS on, sockets join the frontier at the notables' reach and
        # their what-if adds this value; a taken socket is filled at once and kept only if the build really gains
        self.socket_value: Callable[[], float] | None = None
        self.fill_socket: Callable[[int, float], bool] | None = None
        # (SEARCHB8) {allocated ascendancy node: the main-tree passives that hang off it alone} for the current
        # ascendancy round (path_anchored)
        self.anchored: dict[int, set[int]] = {}

    @staticmethod
    def jewel_sockets_enabled() -> bool:
        """(JEWEL1) Jewel sockets valued at the jewel they would hold, in grow: POE2_SEARCH_JEWEL_SOCKETS, OFF by default
        (read at call time, so a gate arm sets it per run)."""
        return os.environ.get("POE2_SEARCH_JEWEL_SOCKETS", "0") not in ("", "0", "false", "off")

    def sockets_valued(self) -> bool:
        return self.socket_value is not None and self.fill_socket is not None and self.jewel_sockets_enabled()

    # Setup -------------------------------------------------------------------------------------

    def choose_default_attribute(self, main_skill: str) -> None:
        gem = self.ctx.gems.get(main_skill) or {}
        reqs = {STRENGTH: gem.get("reqStr") or 0, DEXTERITY: gem.get("reqDex") or 0, INTELLIGENCE: gem.get("reqInt") or 0}
        self.attribute = max(reqs, key=lambda a: (reqs[a], -a))

    @property
    def forbidden(self) -> set[int]:
        return self.ctx.forbidden_nodes(self.class_name, self.ascendancy)

    def require_source(self, name: str, ascendancy: str | None) -> None:
        """(MECHR61) The passive that grants a required skill, kept as a required passive is; `ascendancy`: its own."""
        shared = ascendancy is not None and any(n.get("name") == name and not n.get("ascendancy")
                                                for n in self.ctx.nodes.values())
        (self.required_ascendancy if shared else self.required_names).add(name)

    def allocate_required(self, class_name: str) -> list[str]:
        """Allocate required main-tree passives (with their paths), by the names this class sees.
        Returns names not found."""
        names = sorted(self.required_names)
        distances = self.ctx.main_tree_distances(class_name)
        missing = []
        for name in names:
            ids = [i for i, n in self.ctx.nodes.items()
                   if self.ctx.node_as(n, class_name, self.ascendancy).get("name") == name and not n.get("ascendancy")]
            if not ids:
                continue  # an ascendancy passive: the ascendancy round handles it
            reachable = [i for i in ids if i in distances]
            if not reachable:
                missing.append(name)
                continue
            target = min(reachable, key=lambda i: distances[i])
            if self.forbidden and len(reachable) > 1:  # (A67-662: rather one the bans leave a way to)
                held = self.allocated()
                target = min(reachable, key=lambda i: (i not in held and not self.way_round(i, held), distances[i]))
            self.reach([target])
            self.required.add(target)
        # Their paths stay too: removing a branch that cuts a required node off is never proposed
        return missing

    def allocated(self) -> set[int]:
        """The allocated passives of the main tree (allocatedNodes names no ascendancy passive)."""
        return {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}

    def way_round(self, target: int, held: set[int]) -> list[int]:
        """(A67-662) The shortest way from `held` (the class start with it) to `target`, in order, over no passive the request bans; []
        where there is none. Path of Building's own rules for a path: not through a class start, an ascendancy or a picture, nor
        (MISSING13, U233: the ban was broken and 7 to 12 points more spent, POE2T37535) through a passive still locked, such as
        those the Oracle alone can take: Path of Building joined a way laid through one by its own short one, over the ban."""
        banned = (self.forbidden - {target}) | set(self.build.call("lockedPassives")["ids"])
        nodes = self.ctx.nodes
        start = next((c["startNode"] for c in self.ctx.data.tree["classes"] if c["name"] == self.class_name), None)
        from_: dict[int, int | None] = {i: None for i in sorted(held | {start} - {None}) if i in nodes}
        queue = deque(from_)
        while queue:
            node = queue.popleft()
            if node == target:
                way = []
                while from_[node] is not None:
                    way.append(node)
                    node = from_[node]
                return way[::-1]
            for other in nodes[node]["linked"]:
                seen = nodes.get(other)
                if (seen is None or other in from_ or other in banned or seen.get("ascendancy")
                        or seen.get("type") in ("ClassStart", "AscendClassStart", "OnlyImage", "Mastery")):
                    continue
                from_[other] = node
                queue.append(other)
        return []

    def reach(self, targets: list[int]) -> None:
        """Allocate `targets` with their paths, Path of Building's shortest. (A67-662, AUDIT112 25 Dec: the request not kept) Where such a
        path takes a passive the request bans, all of it comes off and the shortest way without one goes in (POE2T37533: 16 points over
        a banned passive, 20 round it). No way round: the short one stays, and the build's checks say the ban is broken."""
        banned = self.forbidden - set(targets)
        before = self.allocated() if banned else set()
        self.build.allocate(add=targets, attribute=self.attribute)
        if not banned or not (taken := self.allocated() - before) & banned:
            return
        self.build.allocate(remove=sorted(taken))
        for target in targets:
            held = self.allocated()
            self.build.allocate(add=[target] if target in held else self.way_round(target, held) or [target], attribute=self.attribute)

    def allocate_required_ascendancy(self) -> list[str]:
        """(MISSING11, U193: an UNDERCOUNT of what the search finds) The required passives on the ascendancy (asked for, or the
        source of a required skill), each with its shortest path, at the start of a line. Before, the ascendancy round took
        them: a line's pass runs it after its gear step, so a line whose gear took all its time didn't hold them, no shortfall
        said so, and the lines were compared, and their supports and items chosen, without them (POE2T38692: Devotion to the
        King, whose Queen's Procession was 71% of the finished build's damage, came in at the finish). The other points stay
        for the round, which re-chooses all but these. A choose-one passive on the way takes its best option by a what-if.
        (AUDIT112, A67-644) Of free passives behind the same one ("Select 1 free Weapon Mastery": free_nodes' group) one is
        held: a held one that isn't required gives way, a second required one stays out.
        Returns the names on this ascendancy that didn't fit the points left (the round trades others for them)."""
        if not self.required_names and not self.required_ascendancy:
            return []
        build, nodes = self.build, self.ctx.nodes
        seen = getattr(self.ctx, "node_as", None) or (lambda node, *_: node)
        # (a name the main tree has too was taken there, allocate_required; the round alone reads it for the ascendancy)
        main = {n.get("name") for n in (seen(n, self.class_name, self.ascendancy) for n in nodes.values() if not n.get("ascendancy"))}
        wanted = (set(self.required_names) - main) | set(self.required_ascendancy)
        if not any(n.get("ascendancy") and seen(n, self.class_name, self.ascendancy).get("name") in wanted for n in nodes.values()):
            return []
        facts = build.call("facts", fields=[])
        start, adjacency = self.ctx.ascendancy_graph(facts.get("ascendClassName"))
        if start is None:
            return []
        adjacency = relinked_10(adjacency, nodes)
        name = {i: seen(nodes[i], self.class_name, self.ascendancy).get("name") for i in adjacency}
        held = {p["id"] for p in facts["passives"] if p["id"] in adjacency}
        missing = {i for i in adjacency if name[i] in wanted and i not in held}
        if not missing:
            return []
        options = {i: [j for j in adjacency[i] if nodes[j].get("isMultipleChoiceOption")]
                   for i in adjacency if nodes[i].get("isMultipleChoice")}
        core = {i: [j for j in adjacency[i] if not nodes[j].get("isMultipleChoiceOption")]
                for i in adjacency if not nodes[i].get("isMultipleChoiceOption")}
        barred = (self.forbidden & set(adjacency)) | removed_10(adjacency, nodes)
        core, options, targets = ascendancy_choices(core, options, missing, barred)
        (free, sets), points, left = self.free_nodes(core), self.ascendancy_points(), []
        ways = {i: self.path_from(start, i, core) if i in core else [] for i in targets}
        for target in sorted(targets, key=lambda i: (len(ways[i]), i)):
            path = [i for i in ways[target] if i not in held]
            picking = [i for i in dict.fromkeys([*path, target]) if options.get(i) and not held & set(options[i])]
            if target in held and not picking:
                continue  # (on an earlier one's path)
            paid = sum(1 for i in held | set(path)
                       if i != start and i not in free and not nodes[i].get("isMultipleChoiceOption"))
            if (not path and target not in held) or paid > points or needs_waking_10(held | set(path), nodes):
                left.append(name[target])
                continue
            beside = {i for i in held if i != target and target in free and sets.get(i) == sets[target]}  # (A67-644)
            if any(name[i] in wanted for i in beside):
                left.append(name[target])
                continue
            if beside:
                build.allocate(remove=sorted(beside))
                held -= beside
            picks: list[int] = []
            for parent in picking:
                choices = options[parent]
                if len(choices) > 1:
                    scored = build.node_deltas([{"add": [*path, *picks, o], "remove": []} for o in choices])
                    choices = [max(zip((s for s, _ in scored), choices), key=lambda x: x[0])[1]]
                picks.append(choices[0])
            order = self.bfs_order(start, held | set(path) | set(picks) | {start}, adjacency)
            build.allocate(add=[i for i in order if i not in held])
            held |= set(path) | set(picks)
            self.round += 1
            if self.enforce is not None and self.restricting({i: [] for i in (*path, *picks)}):
                self.enforce()  # (a required "Can only use a Normal Body Armour": the gear obeys it from the start)
        return left

    def ensure_required(self) -> bool:
        """Put back a required main-tree passive the build no longer has (with its path). The search's deficits don't
        list required passives (only the delivered build's checks do), so one lost on the way went unseen: gate 4's
        2b75d delivered a build without its required Chaos Inoculation once each replica kept its own line (run.py).
        True if one had to go back."""
        allocated = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
        names = {self.ctx.node_as(self.ctx.nodes[i], self.class_name, self.ascendancy).get("name")
                 for i in allocated if i in self.ctx.nodes}
        wanted = {n for n in self.required_names
                  if any(not node.get("ascendancy") and node.get("name") == n for node in self.ctx.nodes.values())}
        if self.required <= allocated and wanted <= names:
            return False
        self.allocate_required(self.class_name)
        return True

    # Grow --------------------------------------------------------------------------------------

    def points_left(self) -> int:
        budget = self.build.call("pointBudget")
        return budget["passives"] - budget["used"]

    def quick_fill(self, deadline: float, rank: int = 40) -> int:
        """(FINALIZE4; the manager 11 Dec 23:12, THE USER's rule: every passive point spent) A cheap greedy spend of the
        unspent points, for finalize: the frontier's `rank` nearest targets (fewest points first) scored in ONE what-if
        batch, then committed best value first without re-ranking, each kept unless the build scores worse (a target
        that gains nothing but costs nothing is kept: a point spent beats a point left), until the points or the
        deadline run out; then the next frontier the same way. grow's full re-ranking is the refinement after it
        (POE2T20723: grow's opening evaluation of the whole frontier never finished in its 16 s on 1 loaded worker,
        114 points left). No jewel socket (its fill is grow's) and no slot-restricting node (grow's enforce step).
        Returns the points spent.

        (FINALIZE5; the manager 11 Dec 23:25: inside the run's hard end) under the build's hard stop (Build.stop_at, set
        by the caller), an OutOfTime ends the fill and keeps what it committed (partial beats empty): raised inside the
        what-if batch, nothing was committed; raised by a commit's own recalculation (Build.tick runs after the score is
        set, and clears stop_at), that node is still checked and taken back if the build scores worse. self.quick_cut
        says the stop fired."""
        from builder.search.state import OutOfTime

        start, began = self.points_left(), clock.now()
        rejected: set[int] = set()
        self.quick_cut = False
        while clock.now() < deadline:
            left = self.points_left()
            if left <= 0:
                break
            candidates = [c for c in self.frontier(left, lines=QUICK_FILL_COSTED)
                          if c.id not in rejected and not c.socket]
            if self.enforce is not None and candidates:
                restricting = set(self.restricting({c.id for c in candidates}))
                candidates = [c for c in candidates if c.id not in restricting]
            if not candidates:
                break
            pool = sorted(candidates, key=lambda c: (c.cost, c.id))[:rank]
            try:
                self.evaluate(pool)
            except OutOfTime:
                self.quick_cut = True
                break
            took = False
            for c in sorted(pool, key=lambda c: (-c.value, c.cost, c.id)):
                left = self.points_left()
                if left <= 0 or clock.now() >= deadline:
                    break
                if c.cost > left:
                    continue
                before = self.build.score
                allocated = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
                # (BLOCK178 pass 4; AUDIT89 A67-194, the manager 10:44: MANA_BEFORE_LIFE's note) a step whose path holds
                # a "taken from Mana before Life" passive moves the Mana cost cap, re-read only at a resolve: it is
                # resolved before it is judged and, lost, put back from a snapshot (the cut with it), so the fill keeps
                # every payable step and drops only the ones that zero the main (before: no check here; SEARCHB30's
                # guarded_quick_fill could only undo the whole fill)
                mana_first = (self.mana_before_life((set(c.path) | {c.id}) - allocated)
                              if getattr(self, "resolve", None) is not None and MANA_BEFORE_LIFE_JUDGED else set())
                snap = self.build.snapshot() if mana_first else None
                try:
                    self.build.allocate(add=[c.id], attribute=self.attribute)
                except OutOfTime:  # (FINALIZE5: committed and scored; stop_at is cleared, so the take-back runs)
                    self.quick_cut = True
                self.round += 1
                unjudged = False
                if snap is not None:
                    try:
                        self.resolve()
                    except OutOfTime:  # (the stop fired inside the resolve: the cut wasn't read, so not kept)
                        self.quick_cut = unjudged = True
                # (FINALIZE5, A67-179) a Keystone, or a node with a drawback line, only for a REAL gain: the score
                # reads no defence or play cost (Bulwark, Glancing Blows, Iron Reflexes, Energy Shield does not
                # Recharge), so "not a loss" would take it for nothing
                costed = QUICK_FILL_COSTED and costed_node(c)
                if unjudged or self.build.worse(before) or (costed and self.build.score <= before + EPSILON):
                    if snap is not None:
                        self.build.restore(snap)
                    else:
                        added = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]} - allocated
                        self.build.allocate(remove=sorted(added))
                    rejected.add(c.id)
                    if self.quick_cut:
                        break
                    continue
                took = True
                if self.checkpoint is not None:
                    self.checkpoint()
                if self.quick_cut:
                    break
            if not took or self.quick_cut:
                break
        spent = start - self.points_left()
        if spent > 0:  # (SEARCHB51, A67-587: what a point costs here, for the last look's own fill)
            self.quick_rate = (clock.now() - began) / spent
        return spent

    def frontier(self, limit: int, lines: bool = False) -> list[Candidate]:
        reach = min(FAR_REACH, limit)
        by_type = {"Notable": reach, "Keystone": reach}
        sockets = self.sockets_valued()
        if sockets:
            by_type["Socket"] = reach
        nodes = self.build.call("frontier", maxDistance=min(SMALL_REACH, limit), maxDistanceByType=by_type,
                                **({"sockets": True} if sockets else {}), **({"lines": True} if lines else {}))["nodes"]
        forbidden = self.forbidden
        current: dict[int, Candidate] = {}
        for node in nodes:
            path = tuple(node["path"])
            if node["id"] in forbidden or forbidden.intersection(path) or len(path) > limit:
                continue
            known = self.candidates.get(node["id"])
            if known is None or known.path != path:
                known = Candidate(node["id"], path, socket=sockets and node.get("type") == "Socket")
            known.kind = str(node.get("type") or "")
            if lines:
                known.lines = tuple(str(x) for x in (node.get("lines") or ()))
            current[node["id"]] = known
        self.candidates = current
        return list(current.values())

    def evaluate(self, candidates: list[Candidate]) -> None:
        cases = [{"add": [c.id], "addPaths": True, "attribute": self.attribute} for c in candidates]
        jewel = self.socket_value() if self.sockets_valued() and any(c.socket for c in candidates) else 0.0
        for candidate, (score, _) in zip(candidates, self.build.node_deltas(cases)):
            candidate.gain = score - self.build.score + (jewel if candidate.socket else 0.0)
            candidate.value = candidate.gain / max(candidate.cost, 1)
            candidate.stamp = self.round

    def best_pair(self, candidates: list[Candidate], left: int) -> tuple[float, list[int]] | None:
        pool = sorted((c for c in candidates if c.stamp == self.round), key=lambda c: -c.value)[:PAIR_POOL]
        cases, pairs = [], []
        for i, a in enumerate(pool):
            for b in pool[i + 1:]:
                cost = len(set(a.path) | set(b.path))
                if cost <= left and cost < a.cost + b.cost:  # only pairs that share travel nodes
                    cases.append({"add": [a.id, b.id], "addPaths": True, "attribute": self.attribute})
                    pairs.append(([a.id, b.id], cost))
        best = None
        for (score, _), (ids, cost) in zip(self.build.node_deltas(cases), pairs):
            value = (score - self.build.score) / cost
            if best is None or value > best[0]:
                best = (value, ids)
        return best

    def grow(self, deadline: float) -> bool:
        """Spend free points on the best value per point until none is left or nothing gains."""
        improved = False
        retried_full = False
        rejected: set[int] = set()  # targets whose commit lost what their what-if promised
        while clock.now() < deadline:
            left = self.points_left()
            if left <= 0:
                break
            candidates = [c for c in self.frontier(left) if c.id not in rejected]
            if not candidates:
                break
            full = self.allocations_since_full >= FULL_EVERY
            if full:
                self.evaluate(candidates)
                self.allocations_since_full = 0
            else:
                self.evaluate([c for c in candidates if c.stamp < 0])
                stale = sorted((c for c in candidates if c.stamp != self.round), key=lambda c: -c.value)
                batch = TOP_RECHECK
                while stale:
                    self.evaluate(stale[:batch])
                    stale = stale[batch:]
                    fresh_best = max((c.value for c in candidates if c.stamp == self.round), default=-math.inf)
                    if not stale or fresh_best >= stale[0].value:
                        break
                    batch *= 2
            fresh = [c for c in candidates if c.stamp == self.round]
            best = max(fresh, key=lambda c: c.value)
            choice, value = [best.id], best.value
            if full:
                pair = self.best_pair(candidates, left)
                if pair and pair[0] > value:
                    value, choice = pair
            if value <= EPSILON:
                if full or retried_full:
                    break
                retried_full = True  # stale values may hide a gain; recheck everything once
                self.allocations_since_full = FULL_EVERY
                continue
            before = self.build.score
            allocated = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
            # A node restricting an equipment slot (SLOT_RESTRICTIONS: Smith of Kitava's Smith's Masterwork; the PoE1
            # "Can't use Helmets" no PoE2 jewel grants) was ranked by a what-if with today's helmet on: its commit is judged with the slot
            # made legal (Gear.enforce_restrictions), and a loss puts the build back, gear included (SEARCH6)
            restricting = (set(self.restricting({c.id for c in candidates} | set(self.conquered_lines()))) - allocated
                           if self.enforce is not None else set())  # (the frontier and conquered nodes: grow takes no ascendancy)
            snap = self.build.snapshot() if restricting else None
            # (BLOCK178: MANA_BEFORE_LIFE's note) a passive on the way that moves the Mana cost cap: judged resolved
            on_path = set(choice).union(*(self.candidates[i].path for i in choice if i in self.candidates))
            mana_first = (self.mana_before_life(on_path - allocated)
                          if self.resolve is not None and MANA_BEFORE_LIFE_JUDGED else set())
            if mana_first and snap is None:
                snap = self.build.snapshot()
            socket_ids = [c.id for c in fresh if c.socket and c.id in choice] if self.sockets_valued() else []
            socket_snap = self.build.snapshot() if socket_ids else None
            self.build.allocate(add=choice, attribute=self.attribute)
            self.round += 1
            self.allocations_since_full += 1
            added = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]} - allocated if snap is not None else set()
            if restricting & added:
                self.enforce()
                if self.resolve is not None:
                    self.resolve()
                # (its real gain per point must also beat the next best candidate's what-if, which it was ranked over)
                runner_up = max((c.value for c in fresh if c.id not in choice), default=EPSILON)
                if self.build.worse(before) or (self.build.score - before) / max(len(added), 1) < runner_up:
                    self.build.restore(snap)
                    for node_id in choice:
                        self.candidates.pop(node_id, None)
                    rejected.update(choice)
                    self.allocations_since_full = FULL_EVERY
                    continue
            elif mana_first:  # (BLOCK178: MANA_BEFORE_LIFE's note) the cost cap re-read; a loss goes back whole
                self.resolve()
                if self.build.worse(before):
                    self.build.restore(snap)
                    for node_id in choice:
                        self.candidates.pop(node_id, None)
                    rejected.update(choice)
                    self.allocations_since_full = FULL_EVERY
                    continue
            if socket_snap is not None:
                # (JEWEL1) its value was the jewel it would hold: fill it now, and keep it only for a real gain
                for socket in socket_ids:
                    self.fill_socket(socket, deadline)
                if self.build.score <= before + EPSILON:
                    self.build.restore(socket_snap)
                    for node_id in choice:
                        self.candidates.pop(node_id, None)
                    rejected.update(choice)
                    self.allocations_since_full = FULL_EVERY
                    continue
            if self.build.worse(before):
                added = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]} - allocated
                self.build.allocate(remove=sorted(added))
                for node_id in choice:
                    self.candidates.pop(node_id, None)
                rejected.update(choice)
                self.allocations_since_full = FULL_EVERY
                continue
            improved = improved or self.build.score > before + EPSILON
            if self.checkpoint is not None:
                self.checkpoint()
        return improved

    # Prune and regrow ---------------------------------------------------------------------------

    def protected(self) -> set[int]:
        return set(self.required) | self.sources

    def held(self) -> set[int]:
        """The protected passives of the main tree that are allocated now (allocatedNodes names no ascendancy passive)."""
        protected = self.protected()
        return protected and protected & {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}

    def take_out(self, branch) -> bool:
        """`branch` off the tree. (TRAIN195) A protected passive it cut off goes back, by its shortest path: `branches` judges one
        branch at a time, and most callers take several from one ranking (the finish's last look all at once), so where two paths
        lead to a required passive each of them may go, and both together cut it off (POE2T38618: a build delivered without its
        required Chaos Inoculation). True if one had to go back."""
        held = self.held()
        self.build.allocate(remove=sorted(branch))
        lost = held - self.held() if held else held
        if lost:
            self.reach(sorted(lost))
        return bool(lost)

    def branches(self) -> list[frozenset[int]]:
        protected = self.protected()
        seen: set[frozenset[int]] = set()
        branches = []
        for node in self.build.call("allocatedNodes")["nodes"]:
            branch = frozenset([node["id"], *node["depends"]])
            if branch & protected or branch in seen:
                continue
            seen.add(branch)
            branches.append(branch)
        return branches

    def weakest_branches(self) -> list[tuple[float, frozenset[int]]]:
        branches = self.branches()
        scored = self.build.node_deltas([{"remove": sorted(b)} for b in branches])
        ranked = [((self.build.score - score) / len(b), b) for (score, _), b in zip(scored, branches)]
        ranked.sort(key=lambda x: x[0])
        return ranked

    def swap_round(self, deadline: float, attempts: int = 4) -> bool:
        """Remove a weak branch and regrow its points; keep the change only if it pays."""
        for loss, branch in fine_turns.untried(self, self.weakest_branches(), attempts):  # (U330 C; off: the weakest ones)
            if clock.now() > deadline:
                break
            fine_turns.began(self, branch)
            snap = self.build.snapshot()
            before = self.build.score
            self.remove_branch(branch)
            self.grow(deadline)
            if self.resolve is not None:
                self.resolve()  # the branch may have been a condition's source
            if self.build.score > before + EPSILON:
                return True
            self.build.restore(snap)
            self.round += 1
        return False

    def fit_requirements(self, deadline: float, attempts: int = 4) -> None:
        """New gear's attribute requirements: re-pick the attribute passives, then while one is still short trade the
        weakest branches for points grown under the deficit's penalty. For a gear trial (gear.granted_meta_trials),
        which keeps or restores the whole build itself, so nothing here is checked for gain."""
        self.attributes_round()
        for _ in range(attempts):
            if clock.now() > deadline or not any(label.endswith(" requirement") for label, _, hard
                                                 in self.build.objective.deficits(self.build.stats) if hard):
                return
            branches = self.weakest_branches()
            if not branches:
                return
            self.remove_branch(branches[0][1])
            self.grow(deadline)
            self.attributes_round()

    def trim_to_budget(self) -> int:
        """Remove the weakest branches until the tree fits the level's points (points_left); the number of passives
        removed."""
        trimmed = 0
        while (need := -self.points_left()) > 0:
            ranked = self.weakest_branches()
            if not ranked:
                break
            # The weakest branches per point that fit in what's over, apart from each other, until it's covered (the
            # weakest per point alone can be a whole arm: SEARCH8's seed test lost 112 passives for 19 over); only
            # when none fits, the smallest
            removed: set[int] = set()
            for _, branch in ranked:
                if len(branch) <= need - len(removed) and not branch & removed:
                    removed |= branch
                    self.remove_branch(branch)
                if len(removed) >= need:
                    break
            if not removed:
                branch = min(ranked, key=lambda r: (len(r[1]), r[0]))[1]
                removed = set(branch)
                self.remove_branch(branch)
            trimmed += len(removed)
        return trimmed

    def remove_branch(self, branch: frozenset[int]) -> bool:
        """take_out, and what a changed tree needs. True if a protected passive had to go back."""
        back = self.take_out(branch)
        self.round += 1
        self.allocations_since_full = FULL_EVERY
        self.recap_removed(branch)
        return back

    def recap_removed(self, removed) -> None:
        """(BLOCK178 pass 3, the manager 08:35 after AUDIT89 pass 385: MANA_BEFORE_LIFE's note) a removal that took out
        a "taken from Mana before Life" passive moved the Mana cost cap, which is re-read only at a resolve: resolved
        here, so whatever judges the removal next (a regrow's keep rule, a jewel unlock's, trim_to_budget's next
        what-ifs, the next grow's `before`) reads the cut the build now has, not the one it had with the passive."""
        if getattr(self, "resolve", None) is not None and MANA_BEFORE_LIFE_JUDGED and removed and self.mana_before_life(removed):
            self.resolve()

    def mana_first_branch(self, node_id: int, allocated: list[dict]) -> frozenset[int]:
        """(SEARCHB35: MANA_FIRST_REJUDGE's note) the passives that go with `node_id` when it is dropped: the largest
        allocated branch holding it (the node and what hangs off it: PoB's depends) in which every other passive is a
        plain travel node (type Normal) and none is protected; at least the node itself."""
        protected = self.protected()
        best = frozenset([node_id])
        kinds = {n["id"]: n.get("type") for n in allocated}
        for node in allocated:
            branch = frozenset([node["id"], *node["depends"]])
            if node_id not in branch or branch & protected or len(branch) <= len(best):
                continue
            if all(kinds.get(i) == "Normal" for i in branch - {node_id}):
                best = branch
        return best

    def mana_first_rejudge(self, deadline: float) -> list[dict]:
        """(SEARCHB35, F42: MANA_FIRST_REJUDGE's note) each allocated passive that puts damage on Mana before Life is
        dropped (with its travel nodes), the freed points spent again (floors repaired to the shortfall the build had,
        grow, attributes) and the build resolved; kept only if no further from the request and scoring higher, else the
        build goes back. One row per try: {"node", "name", "points", "score", "gain", "shortfall", "kept"}. (Row 3 and
        item 2: the keystones whose lines worsen the cost cap too, then up to MANA_FIRST_MINOR other such nodes.)"""
        from builder.search.state import OutOfTime

        rows: list[dict] = []
        if not MANA_FIRST_REJUDGE or self.resolve is None:
            return rows
        tried: set[int] = set()
        minors = 0
        while clock.now() < deadline:
            allocated = self.build.call("allocatedNodes")["nodes"]
            names = {n["id"]: n.get("name") for n in allocated}
            types = {n["id"]: n.get("type") for n in allocated}
            # (a try that lost on this same build, the allocation and the score unchanged since, isn't run again: each
            # pass calls this, and only a change elsewhere, gear above all, can make the drop pay)
            seen = self.__dict__.setdefault("mana_first_seen", {})
            state = (frozenset(names), round(self.build.score, 6))
            open_ = {i for i in names if i not in tried and i not in self.protected() and seen.get(i) != state}
            ids = sorted(self.mana_first_nodes(open_, types))
            # (SEARCHB35 item 2b: MANA_FIRST_MINOR's note) then the other drawback nodes, the longest untried first, at
            # most MANA_FIRST_MINOR a call
            if not ids and minors < MANA_FIRST_MINOR:
                last = self.__dict__.setdefault("mana_first_last", {})
                ids = sorted(self.mana_first_nodes(open_, types, minor=True), key=lambda i: (last.get(i, -1), i))
                if ids:
                    minors += 1
                    last[ids[0]] = self.round
            if not ids:
                break
            node_id = ids[0]
            tried.add(node_id)
            branch = self.mana_first_branch(node_id, allocated)
            snap = self.build.snapshot()
            best_score, best_short = self.build.score, self.shortfall()
            lost = self.__dict__.setdefault("mana_first_lost", set())
            had = node_id in lost
            lost.add(node_id)  # (floor_step leaves it out for this try: the try is the build without it)
            try:
                self.build.allocate(remove=sorted(branch))
                # (PoB deallocates what hung off it too: the points the try really freed)
                freed = len(names) - len(self.build.call("allocatedNodes")["nodes"])
                self.round += 1
                self.allocations_since_full = FULL_EVERY
                self.resolve()
                self.repair_floors(deadline, best_short)
                self.grow(deadline)
                self.attributes_round()
                self.resolve()
            except OutOfTime:
                self.build.restore(snap)
                self.candidates.clear()
                raise
            finally:
                if not had:
                    lost.discard(node_id)
            score, short = self.build.score, self.shortfall()
            kept = self.points_left() >= 0 and short <= best_short + EPSILON and score > best_score + EPSILON
            rows.append({"node": node_id, "name": names.get(node_id), "points": freed,
                         "score": round(score, 4), "gain": round(score - best_score, 4), "shortfall": round(short, 4),
                         "kept": kept})
            if not kept:
                self.build.restore(snap)
                self.candidates.clear()
                self.round += 1
                self.allocations_since_full = FULL_EVERY
                seen[node_id] = state
        return rows

    def mana_first_nodes(self, ids, types: dict | None = None, minor: bool = False) -> set[int]:
        """(SEARCHB35) the nodes here whose lines put damage on Mana before Life (MANA_BEFORE_LIFE: the keystone, the
        "N% of Damage is taken from Mana before Life" notables, the per-type lines), conquered lines read as PoB holds
        them; (row 3) with the KEYSTONES (`types`: id -> PoB node type) whose lines worsen the cost cap whatever binds
        (cost_cap_line with binding off: Eldritch Battery, Blood Magic; Vaal Pact / Eternal Youth while the build pays
        Life; Zealot's Oath / Scarred Faith / Eternal Youth while Mind over Matter is held). `minor`: instead the OTHER
        nodes whose lines worsen it (small drawbacks, "N% of Mana Costs Converted to Life Costs" travel nodes, "reduced
        maximum Energy Shield" under Mind over Matter), which mana_first_rejudge tries a few a call (MANA_FIRST_MINOR)."""
        nodes, conquered = self.ctx.nodes, self.conquered_lines()
        life_cost, mom_held = Tree.pays_life(self), Tree.holds_mom(self)
        out = set()
        for i in ids:
            lines = conquered[i] if i in conquered else nodes.get(i, {}).get("stats") or []
            if any(MANA_BEFORE_LIFE.search(line or "") for line in lines):
                major = True
            elif COST_POOL_JUDGED and any(cost_cap_line(line, False, life_cost, mom_held) for line in lines):
                major = (types or {}).get(i) == "Keystone"
            else:
                continue
            if major != minor:
                out.add(i)
        return out

    def reset(self) -> None:
        """Clear every passive that can go (required ones and their paths stay), to regrow."""
        self.sources.clear()
        cleared: set[int] = set()
        while True:
            branches = self.branches()
            if not branches:
                break
            gone = max(branches, key=len)
            self.build.allocate(remove=sorted(gone))
            cleared |= gone
        self.round += 1
        self.candidates.clear()
        self.allocations_since_full = FULL_EVERY
        self.recap_removed(cleared)  # (BLOCK178 pass 3: recap_removed's note)

    def kick(self, size: int) -> None:
        """Remove random branches worth about `size` points (iterated local search)."""
        self.sources.clear()
        removed = 0
        kicked: set[int] = set()
        branches = self.branches()
        self.rng.shuffle(branches)
        for branch in branches:
            if removed >= size:
                break
            if len(branch) <= size - removed + 3:
                self.take_out(branch)
                removed += len(branch)
                kicked |= branch
                branches = [b for b in branches if not (b & branch)]
        self.round += 1
        self.allocations_since_full = FULL_EVERY
        self.recap_removed(kicked)  # (BLOCK178 pass 3: recap_removed's note)

    # Final regrow on the finished gear (SEARCHB2) -------------------------------------------------

    def shortfall(self) -> float:
        """How far the build is from meeting the request (objective.shortfall: a game limit counts ten times a floor)."""
        from builder.search.objective import deficit_shortfall  # (soft floors are no shortfall; SEARCHB14's tolerance)

        return deficit_shortfall(self.build.objective.deficits(self.build.stats))

    def floor_step(self, deadline: float) -> bool:
        """Allocate the target (with its path) that cuts the build's penalty for the request's floors and game limits
        most per point, if any cuts it. Grow ranks by score per point, where one point that buys a few % of a floor is
        worth less than one that buys damage until the floor is nearly met (its FLOOR_OFFSET is paid only at zero): so
        from an empty tree it spends the points on damage and ends short (G0b's controls, SEARCHB1). This ranks by the
        penalty alone."""
        left = self.points_left()
        if left <= 0 or clock.now() > deadline:
            return False
        mana_lost = self.__dict__.setdefault("mana_first_lost", set())  # (BLOCK178: floor steps a resolve took back)
        candidates = [c for c in self.frontier(left) if c.id not in mana_lost]
        if not candidates:
            return False
        objective = self.build.objective
        before = objective.penalty(self.build.stats)
        cases = [{"add": [c.id], "addPaths": True, "attribute": self.attribute} for c in candidates]
        best, best_value = None, EPSILON
        for candidate, (_, stats) in zip(candidates, self.build.node_deltas(cases)):
            value = (before - objective.penalty(stats)) / max(candidate.cost, 1)
            if value > best_value:
                best, best_value = candidate, value
        if best is None:
            return False
        # (BLOCK178: MANA_BEFORE_LIFE's note) a passive that moves the Mana cost cap is judged resolved: kept only if
        # the floors' penalty still falls and the build keeps some damage (a floor step may trade damage, never all)
        mana_first = (self.mana_before_life(set(best.path) | {best.id})
                      if self.resolve is not None and MANA_BEFORE_LIFE_JUDGED else set())
        if mana_first:
            mana_first -= {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
        snap = self.build.snapshot() if mana_first else None
        had_damage = snap is not None and objective.value(self.build.stats) > 0.0
        self.build.allocate(add=[best.id], attribute=self.attribute)
        self.round += 1
        self.allocations_since_full = FULL_EVERY
        if snap is not None:
            self.resolve()
            if (objective.penalty(self.build.stats) >= before - EPSILON
                    or (had_damage and not objective.value(self.build.stats) > 0.0)):
                self.build.restore(snap)
                mana_lost.add(best.id)
                return self.floor_step(deadline)  # (the next best, without it)
        return True

    def repair_floors(self, deadline: float, target: float, trades: int = 12) -> None:
        """Bring the shortfall back to `target` (the build's before a regrow): free points go to floor_step; with none
        left, the weakest branch (by score per point, so never one a floor leans on more than its damage) is traded
        for them, at most `trades` times."""
        for _ in range(trades * 4):
            if clock.now() > deadline or self.shortfall() <= target + EPSILON:
                return
            if self.floor_step(deadline):
                continue
            if trades <= 0:
                return
            trades -= 1
            branches = self.weakest_branches()
            if not branches:
                return
            self.remove_branch(branches[0][1])
            if not self.floor_step(deadline):
                return

    def regrow_variant(self, deadline: float, clear: str, target: float) -> None:
        """One regrow of the tree: `clear` "all" (Tree.reset) or "weak:<points>" (the weakest branches per point, about
        that many points), then grow, the floors repaired to `target`, grow again into what's left, and the attribute
        choices; the conditions re-resolved (a cleared passive may have been a condition's source)."""
        self.clear_variant(clear)
        self.grow(deadline)
        self.repair_floors(deadline, target)
        self.grow(deadline)
        self.attributes_round()
        if self.resolve is not None:
            self.resolve()

    def clear_variant(self, clear: str) -> None:
        """regrow_variant's clear: "all" (Tree.reset) or "weak:<points>" (the weakest branches per point, about that many
        points)."""
        if clear == "all":
            self.reset()
            return
        size = int(clear.split(":")[1])
        removed: set[int] = set()
        for _, branch in self.weakest_branches():
            if len(removed) >= size:
                break
            if not branch & removed and len(branch) <= size - len(removed) + 3:
                self.remove_branch(branch)
                removed |= branch
        self.candidates.clear()

    @contextlib.contextmanager
    def offence_only(self):
        """The build scored with the user's soft floors off (resistances, Life, max hit, the defence style) and the game's
        hard limits kept (the deficits Objective flags hard: attribute requirements, skill costs, passive points,
        Spirit), so a grow inside ranks passives by damage alone. The real score comes back after, and the candidates'
        values (measured on the other score) are dropped. A search move only: whatever it builds is judged on the
        real score (joint_regrow's keep rule), so no floor is relaxed in a delivered build."""
        objective = self.build.objective
        objective.penalty = lambda stats: objective._weight([d for d in objective.deficits(stats) if d[2]])
        try:
            self.build.refresh()
            self.candidates.clear()
            yield
        finally:
            del objective.penalty
            self.build.refresh()
            self.candidates.clear()
            self.round += 1
            self.allocations_since_full = FULL_EVERY

    SWITCH_JOINT = "POE2_SEARCH_JOINT_REGROW"  # "1": the search's call site runs joint_regrow (OFF by default)

    @classmethod
    def joint_enabled(cls) -> bool:
        """POE2_SEARCH_JOINT_REGROW=1 turns the joint tree + gear move on (OFF by default, until a gate pair measures
        it: the manager, 22 Nov). Read at call time, so a probe or a gate arm can set it per run."""
        return os.environ.get(cls.SWITCH_JOINT, "0") == "1"

    SWITCH_UNLOCK = "POE2_SEARCH_ASCEND_UNLOCK"  # ascendancy_round runs unlock_trial; "0" turns it off (ON by default)
    # (SEARCH66; JEWEL15's gate POE2T0372, 2b75d seed 1: two of its three lines logged ascendancy "reverts": 2 with step
    # gains of -9.98 and -20.46 ln, i.e. builds left with failed floors) ascendancy_round took a losing commit back by
    # re-allocating the old nodes and resolving again (no snapshot unless the build had a Path node or a slot-restricting
    # notable), which doesn't give the build back: the conditions, the models' carried values and the press / uptime
    # state the settle reads from them land elsewhere. With this switch every such take-back restores a snapshot (as the
    # Path-node case always did). "0" turns it off (ON by default: a correctness fix).
    SWITCH_SNAPSHOT = "POE2_SEARCH_ASCEND_SNAPSHOT"

    @classmethod
    def snapshot_reverts(cls) -> bool:
        """(SEARCH66) ascendancy_round's take-backs restore a snapshot; read at call time, so a gate arm can set it."""
        return os.environ.get(cls.SWITCH_SNAPSHOT, "1") != "0"

    @classmethod
    def unlock_enabled(cls) -> bool:
        """The ascendancy unlock trials, ON by default since SEARCH41 (the manager, 26 Nov 04:50, on SEARCH40's gate set:
        2b75d --cpu 600 s on ab930ee8, 3 seeds an arm, ON 154,478 (PASS) / 65,105 / 23,787 vs OFF 77,332 / 29,584 / 21,797,
        median x2.20, ON higher on every seed pair); POE2_SEARCH_ASCEND_UNLOCK=0 turns them off. Read at call time, so a
        gate arm can set it per run."""
        return os.environ.get(cls.SWITCH_UNLOCK, "1") != "0"

    JOINT_GEAR_SHARE = 0.6  # of a joint_regrow's time its gear round may take (LOW, a search-effort setting)

    def joint_regrow(self, deadline: float, gear_round: Callable[[float, bool], bool], clear: str = "weak:30",
                     reweigh: Callable[[], None] | None = None) -> dict:
        """The joint tree + gear move (SEARCHB2's design, Step 2(c); SEARCHB1's G0b: the reference trees trimmed to the
        budget keep x2.03 / x2.09 but meet ES, Lightning resistance and Physical max hit with ITEMS; each block alone
        holds the other fixed, so with a floor miss costing >= 3.0 in the score neither takes the first step). One
        all-or-nothing trial from a snapshot:
        1. clear `clear` (clear_variant) and grow for damage (offence_only: the soft floors off, the hard limits on);
        2. a full gear round (`gear_round`, the search's Gear.gear_round) on that tree, on the real score, whose floor
           penalty now ranks the items that close the floors first, for up to JOINT_GEAR_SHARE of the time;
        3. the floors repaired back to the shortfall the build had before (repair_floors), grow, attributes, resolve;
        4. kept only if no further from the request (the shortfall) and scoring higher (final_regrow's rule).
        Returns {"clear", "score", "gain", "shortfall", "kept", "seconds"} like final_regrow's rows."""
        build = self.build
        started = clock.now()
        best_score, best_short = build.score, self.shortfall()
        snap = build.snapshot()
        self.clear_variant(clear)
        with self.offence_only():
            self.grow(deadline)
        now = clock.now()
        gear_round(min(deadline, now + self.JOINT_GEAR_SHARE * max(0.0, deadline - now)), True)
        self.repair_floors(deadline, best_short)
        self.grow(deadline)
        self.attributes_round()
        if self.resolve is not None:
            self.resolve()
        if reweigh is not None:
            reweigh()
        score, short = build.score, self.shortfall()
        kept = self.points_left() >= 0 and short <= best_short + EPSILON and score > best_score + EPSILON
        row = {"clear": f"joint {clear}", "score": round(score, 4), "gain": round(score - best_score, 4),
               "shortfall": round(short, 4), "kept": kept}
        if not kept:
            build.restore(snap)
            self.candidates.clear()
            self.round += 1
            self.allocations_since_full = FULL_EVERY
        row["seconds"] = round(clock.now() - started, 1)
        return row

    FINAL_CLEARS = ("all", "weak:30", "weak:15", "weak:8")
    SWAP_MIN_GAIN = 1e-3  # (ln units: 0.1% of the score's DPS) a final swap gaining less ends the swaps

    def final_regrow(self, deadline: float, clears: tuple[str, ...] = FINAL_CLEARS,
                     reweigh: Callable[[], None] | None = None) -> list[dict]:
        """A last regrow of the tree on the finished gear (SEARCHB1's G0b: the search's own grower, regrowing the
        delivered tree on the delivered gear, read x1.52 on 2b75d and x2.50 on 2b75b: the tree was grown against
        earlier gear and never rebuilt for the final one; but both regrows missed the Physical max hit floor).

        Each clear in `clears` is tried from the best build so far (regrow_variant). A variant is kept only if it is
        no further from the request than the best (the shortfall, the delivered results' rank: objective.rank_key) and
        scores higher; else the build goes back. Then the prune-and-regrow swaps run until none pays. The floors and the
        user's bans are never relaxed: a variant short on anything the best build meets is never kept.
        `reweigh` (the search's weigh_uptimes) is called after each variant, before it is judged: the floors are read
        with the part-time effects off (objective.floor_deltas), and those deltas belong to the tree they were measured
        on (SEARCHB1's G0b probe regrew before they were set and read every regrow as short on Phys max hit).
        Returns one row per try: {"clear", "score", "gain" (over the best before it), "shortfall", "kept", "seconds"
        (the try's clock time, its restore included: SEARCH35 sizes the clears by it)}."""
        build = self.build
        best_score, best_short = build.score, self.shortfall()
        rows: list[dict] = []
        for clear in clears:
            if clock.now() > deadline:
                break
            started = clock.now()
            snap = build.snapshot()
            self.regrow_variant(deadline, clear, best_short)
            if reweigh is not None:
                reweigh()
            score, short = build.score, self.shortfall()
            kept = (self.points_left() >= 0 and short <= best_short + EPSILON and score > best_score + EPSILON)
            rows.append({"clear": clear, "score": round(score, 4), "gain": round(score - best_score, 4),
                         "shortfall": round(short, 4), "kept": kept})
            if kept:
                best_score, best_short = score, short
            else:
                build.restore(snap)
                self.candidates.clear()
                self.round += 1
                self.allocations_since_full = FULL_EVERY
            rows[-1]["seconds"] = round(clock.now() - started, 1)
        while clock.now() < deadline:
            started = clock.now()
            snap = build.snapshot()
            if not self.swap_round(deadline):
                break
            if reweigh is not None:
                reweigh()
            if self.shortfall() > best_short + EPSILON or build.score < best_score + self.SWAP_MIN_GAIN:
                # (swap_round keeps any higher score: a floor given up for it goes back, and so does a gain too small
                # to be worth another round: probe POE2T6221, 2b75d, swapped to its deadline on gains under 0.01%)
                if build.score < best_score - EPSILON or self.shortfall() > best_short + EPSILON:
                    build.restore(snap)
                    self.candidates.clear()
                else:
                    best_score = build.score
                break
            rows.append({"clear": "swap", "score": round(build.score, 4), "gain": round(build.score - best_score, 4),
                         "shortfall": round(self.shortfall(), 4), "kept": True, "seconds": round(clock.now() - started, 1)})
            best_score = build.score
        return rows

    # Attribute nodes ---------------------------------------------------------------------------

    def has_passive(self, name: str) -> bool:
        return any(p["name"] == name for p in self.build.call("facts", fields=[])["passives"])

    def attributes_round(self) -> bool:
        nodes = self.build.call("attributeNodes")["nodes"]
        if not nodes:
            return False
        options = (STRENGTH, DEXTERITY, INTELLIGENCE)
        if self.has_passive(TRAVELLERS_WISDOM):
            options += TRAVELLER_OPTIONS
        cases, keys = [], []
        for node in nodes:
            for attribute in options:
                if attribute != node["attribute"]:
                    cases.append({"switch": [node["id"], attribute]})
                    keys.append((node["id"], attribute))
        best: dict[int, tuple[float, int]] = {}
        for (score, _), (node_id, attribute) in zip(self.build.node_deltas(cases), keys):
            gain = score - self.build.score
            if gain > EPSILON and gain > best.get(node_id, (0.0, 0))[0]:
                best[node_id] = (gain, attribute)
        chosen = {n["id"]: n["attribute"] for n in nodes}
        improved = False
        # Each switch was scored alone; together they can break an attribute requirement (all 29
        # Dexterity passives taking Traveller's Damage at once), so fall back to the best half
        ranked = sorted(best.items(), key=lambda item: -item[1][0])
        while ranked:
            before = self.build.score
            self.build.set_attributes({node_id: attribute for node_id, (_, attribute) in ranked})
            if self.build.score >= before - EPSILON:
                improved = self.build.score > before + EPSILON
                chosen.update({node_id: attribute for node_id, (_, attribute) in ranked})
                break
            self.build.set_attributes({node_id: chosen[node_id] for node_id, _ in ranked})
            ranked = ranked[:len(ranked) // 2]
        counts = Counter(a for a in chosen.values() if a in (STRENGTH, DEXTERITY, INTELLIGENCE))
        if counts:  # new paths take the most common attribute (Traveller's choices aren't one)
            self.attribute = counts.most_common(1)[0][0]
        return improved

    # Ascendancy --------------------------------------------------------------------------------

    def ascendancy_round(self, deadline: float | None = None) -> bool:
        """_ascendancy_round, then (R10 TREE1, 1.0.0 lines 787-790) The Unravelling's option picked by the build."""
        changed = self._ascendancy_round(deadline)
        from builder.preview import master_at_arms  # (R10 NEWD1: the 1.0 Master at Arms' choice points)

        changed = master_at_arms.choose(self) or changed
        from builder.preview import knight, new_nodes  # (R10 NEWD2: the 1.0 Knight; 1.0 nodes on PoB's ascendancies)

        changed = knight.choose(self) or changed
        changed = new_nodes.choose(self) or changed
        from builder.preview import shadow  # (R10 NEWS2: the 1.0 Assassin / Infiltrator's nodes and choices)

        changed = shadow.choose(self) or changed
        changed = self.unravelling_choice() or changed
        return self.coins_for_held_node(deadline) or changed

    def coins_for_held_node(self, deadline: float | None = None) -> bool:
        """(ITEMS25) With a coin node held (COIN_SLOTS_LINE: a required Prospero's Blade, or one the round kept) and no
        coins on, the coin round runs now: before, only a whole Gear pass's tail ran it, and a 240 s search ended with
        the node and no coins (POE2T31660). True when coins went on."""
        build = self.build
        if self.coin_round is None or getattr(build, "coins", None) or not hasattr(build, "coins"):
            return False
        held = {p.get("id") for p in build.call("facts", fields=[]).get("passives") or []}
        nodes = self.ctx.nodes
        if not any(COIN_SLOTS_LINE.search(line or "") for i in held for line in (nodes.get(i) or {}).get("stats") or []):
            return False
        return bool(self.coin_round(deadline if deadline is not None else clock.now() + COIN_TRIAL_SECONDS))

    def ascendancy_spent(self, ids) -> int:
        """(RECHECK2, AUDIT83 A80-29) The ascendancy points `ids` cost: a choose-one OPTION node (isMultipleChoiceOption)
        is the choice of its parent's point, not a point of its own (gap-3's checks count the same way)."""
        nodes = self.ctx.nodes
        return sum(1 for i in ids if not (nodes.get(i) or {}).get("isMultipleChoiceOption"))

    def ascendancy_points(self) -> int:
        """(R10 NEWD2) The points PoB's ascendancy round may spend: ASCENDANCY_POINTS less the 1.0 virtual nodes the build
        holds (builder/preview/new_nodes.py: nodes 1.0 adds to an ascendancy PoB 0.5 has, a point each)."""
        from builder.preview import new_nodes

        build = getattr(self, "build", None)
        total = level_ascendancy_points(build)  # (GGG6: the sets the character's level has reached)
        if not getattr(build, "new_nodes", None):  # (a Tree with no build: all 8)
            return total
        ascendancy = self.build.call("facts", fields=[]).get("ascendClassName")
        return total - new_nodes.points(self.build, ascendancy)

    def unravelling_choice(self) -> bool:
        """(R10 TREE1; 1.0.0 lines 787-790, UNDER / NEW) Under 1.0 The Unravelling is "a multi-choice Passive with 4
        options": with it allocated, each option is scored on the build (its own skills, ailments and models, through
        resolve) and the best kept: a play choice, like an attribute passive's. Option 1 is the 0.5 node (a random
        element every 2 s); 2-4 make Chaos damage build Freeze / Ignite / Shock all fight (MECH148's
        conditions.unravelling_10_mods reads the option's line). Ties keep the option in force. True when it changed."""
        build = self.build
        if not rules10.on():
            return False
        held = {p.get("name") for p in build.call("facts", fields=[])["passives"]}
        if UNRAVELLING not in held:
            return False
        state = build.call("unravellingOption")
        if not state.get("applies"):
            return False  # (a 1.0 tree's own options are ordinary multiple-choice nodes)
        current = state["option"]
        scores = {}
        for option in range(1, state["count"] + 1):
            build.call("unravellingOption", option=option)
            if self.resolve is not None:
                self.resolve()
            build.refresh()
            scores[option] = build.score
        best = max(scores, key=lambda k: (scores[k] > scores[current] + EPSILON, scores[k]))
        if scores[best] <= scores[current] + EPSILON:
            best = current
        build.call("unravellingOption", option=best)
        if self.resolve is not None:
            self.resolve()
        build.refresh()
        self.unravelling_option = best
        return best != current

    def _ascendancy_round(self, deadline: float | None = None) -> bool:
        """Score every full allocation of the ascendancy points and keep the best. Large
        ascendancies are first narrowed to their strongest notables (each scored alone), then
        enumerated exactly within that set. With a deadline, a notable that unlocks main-tree passives (UNLOCK_LINE)
        gets a real trial with the tree regrown (unlock_trial)."""
        build = self.build
        facts = build.call("facts", fields=[])
        ascendancy = facts["ascendClassName"]
        start, adjacency = self.ctx.ascendancy_graph(ascendancy)
        if start is None:
            return False
        nodes = self.ctx.nodes
        adjacency = relinked_10(adjacency, nodes)  # (R10 TREE1, 1.0.0 lines 787 / 792: Unravelling via Waking Dream)
        current = sorted(p["id"] for p in facts["passives"] if p["id"] in adjacency and p["id"] != start)
        options = {i: [j for j in adjacency[i] if nodes[j].get("isMultipleChoiceOption")]
                   for i in adjacency if nodes[i].get("isMultipleChoice")}
        core = {i: [j for j in adjacency[i] if not nodes[j].get("isMultipleChoiceOption")]
                for i in adjacency if not nodes[i].get("isMultipleChoiceOption")}
        # (MECHR61: by the names this ascendancy sees, as allocate_required: Abyssal Lich's own passives on the Lich's nodes)
        wanted = set(self.required_names) | set(self.required_ascendancy)
        seen = getattr(self.ctx, "node_as", None) or (lambda node, *_: node)  # (a stand-in context names nodes itself)
        required = {i for i in adjacency if seen(nodes[i], self.class_name, self.ascendancy).get("name") in wanted}
        core, options, required = ascendancy_choices(core, options, required, self.forbidden & set(adjacency))
        self.anchored = self.path_anchored(facts, adjacency)

        allocations = self.narrowed_allocations(start, core, options, required, adjacency, current)
        # A notable restricting an equipment slot (SLOT_RESTRICTIONS: Smith's Masterwork's "Can only use a Normal Body
        # Armour"): not offered when that slot holds a required item (unless the request requires the notable too)
        restricting = self.restricting(adjacency)
        locked = {i for i, slot in restricting.items() if slot in build.locked_slots and i not in required}
        allocations = [ids for ids in allocations if not locked & set(ids)]
        gone = removed_10(adjacency, nodes)  # (R10 TREE1, 1.0.0 lines 750 / 763 / 792)
        allocations = [ids for ids in allocations if not gone & set(ids) and not needs_waking_10(ids, nodes)]
        if not allocations:
            return False
        scored = list(build.node_deltas([{"add": ids, "remove": self.removal(current, ids)} for ids in allocations]))
        previous = self.bfs_order(start, set(current) | {start}, adjacency)
        # ... and its what-if is scored with today's gear still on (a rare body armour: an overcount until the next gear
        # round swaps it): the best few such allocations are scored for real with the slot made legal instead
        held = {i for i in restricting if i in current}  # (already allocated: the gear obeys it already)
        quick = getattr(self, "quick_round", False)  # (U330 B, quick_turn: the what-ifs alone, no trial for real)
        if quick and restricting:
            allocations, scored = zip(*[(ids, s) for ids, s in zip(allocations, scored) if not (set(restricting) - held) & set(ids)]
                                      or [(allocations[0], scored[0])])
            allocations, scored = list(allocations), list(scored)
        elif restricting and self.enforce is not None:
            fresh = [k for k, ids in enumerate(allocations) if (set(restricting) - held) & set(ids)]
            trial = sorted(fresh, key=lambda k: -scored[k][0])[:TRIALS]
            snap = build.snapshot()
            for k in trial:
                self.swap(current, allocations[k])
                self.enforce()
                if self.resolve is not None:
                    self.resolve()
                scored[k] = (build.score, scored[k][1])
                build.restore(snap)
            scored = [(-math.inf, x) if k in set(fresh) - set(trial) else (s, x) for k, (s, x) in enumerate(scored)]
        # (GGG3, bt5) a node granting a main-tree point is worth what one more main-tree point adds (point_value); a what-if
        # can't see it (the point isn't spent until the tree grows), so it scored 0 and a full allocation never beat the held
        # 7-point one; and on a tie the allocation spending more points wins ("every ascendancy node used")
        # (PERF188: this ascendancy's own nodes, the only ones an allocation here can hold, so every bonus is the same.
        # Read from every ascendancy, a class with no point node paid point_value's frontier what-ifs in each round for a
        # bonus of 0 on all its allocations. Point nodes today: Oracle and Pathfinder (PoB 0_5 tree.json), + Master at
        # Arms (data/pob-tree-1_0/tree.json); checked with GRANTS_POINTS over both files)
        extra = self.granted_points_bonus(current, {i: nodes[i] for i in adjacency if i in nodes})
        coin_nodes = {i for i in adjacency if any(COIN_SLOTS_LINE.search(line or "") for line in nodes[i].get("stats") or [])}
        worn = sum(max(0.0, float(c.get("gain") or 0.0)) for c in getattr(build, "coins", None) or []) if coin_nodes else 0.0
        if worn > 0:  # (ITEMS25: COIN_SLOTS_LINE's note: the coins come off with the node)
            points_extra = extra
            extra = lambda ids: points_extra(ids) - (0.0 if coin_nodes & set(ids) else worn)
        scored = [(s + extra(ids), x) for (s, x), ids in zip(scored, allocations)]
        free_ids = self.free_nodes(core)[0]
        spent = lambda ids: sum(1 for i in ids if not nodes[i].get("isMultipleChoiceOption") and i not in free_ids)
        # (GGG4, A67-149's NIT) a tie within EPSILON, not only an exact float tie, goes to the allocation spending more
        top = max((s for s, _ in scored), default=-math.inf)
        best_score, best_ids = max(((s, ids) for (s, _), ids in zip(scored, allocations) if s >= top - EPSILON),
                                   key=lambda x: (spent(x[1]), x[0]))
        # Nodes granting a skill an assumption depends on (e.g. a Remnant source) only show their
        # worth once the assumption updates: try the best few such allocations for real
        if self.resolve is not None and self.relevant_skill is not None and not quick:
            granting = {i for i in adjacency for line in (nodes[i].get("stats") or [])
                        if (m := GRANTS_SKILL.match(line)) and self.relevant_skill(m.group(1).strip())}
            if granting:
                ranked = sorted(((s, ids) for (s, _), ids in zip(scored, allocations) if granting & set(ids)),
                                key=lambda x: -x[0])
                for _, ids in ranked[:TRIALS]:
                    snap = build.snapshot() if self.anchored or self.snapshot_reverts() else None
                    self.swap(current, ids)
                    self.resolve()
                    if build.score + extra(ids) > best_score:
                        best_score, best_ids = build.score + extra(ids), ids
                    if snap is not None:
                        build.restore(snap)  # (a re-add would leave the passives under a Path node behind)
                        continue
                    build.allocate(remove=ids, add=previous)
                    self.resolve()
        # A notable granting a meta skill adds nothing until its group holds what it uses (PLAN.md meta slice 8)
        if self.fill_granted is not None and not quick and not required - set(current) - {start}:
            for node in adjacency:
                skill = next((m.group(1).strip() for line in (nodes[node].get("stats") or [])
                              if (m := GRANTS_SKILL.match(line)) and m.group(1).strip() in GRANTED_METAS), None)
                if skill is None or node in current or node in best_ids:
                    continue
                if self.granted_trial(skill, max(best_score, build.score),
                                      self.narrowed_allocations(start, core, options, required | {node}, adjacency, current),
                                      current):
                    return True
        missing_required = bool(required - set(current) - {start})
        # (RECHECK2, 11 Dec) a build over its point budget (1.0 virtual nodes now hold a point: ascendancy_points() < the
        # points PoB has spent) must take the best in-budget allocation even when it scores lower: before, the 8-point
        # allocation outscored every 7-point one and was kept, so the build scored 8 real points + the virtual node, one
        # point more than the game gives (an OVERCOUNT; test_new_nodes' Loyal Pack test, failing on f83ca7c19)
        # (A80-29: options left out of the count: an in-budget Chayula holding an option isn't "over")
        over = self.ascendancy_spent(current) > self.ascendancy_points() and bool(getattr(build, "new_nodes", None))
        traveller = next((i for i in adjacency if nodes[i].get("name") == TRAVELLERS_WISDOM), None)
        if traveller is not None and traveller not in current and traveller not in best_ids:
            with_traveller = [(s, ids) for (s, _), ids in zip(scored, allocations) if traveller in ids]
            if with_traveller and not missing_required and self.traveller_trial(
                    max(with_traveller, key=lambda x: x[0])[1], current):
                return True
        # (ITEMS25: COIN_SLOTS_LINE's note) the best allocation holding a coin node, for real with the coin round
        if (coin_nodes and self.coin_round is not None and not missing_required and not over
                and not coin_nodes & (set(current) | set(best_ids))):
            holding = [(s, ids) for (s, _), ids in zip(scored, allocations) if coin_nodes & set(ids)]
            if holding and self.coin_trial(max(holding, key=lambda x: x[0])[1], current, best_score, deadline):
                return True
        # (SEARCH37: notables whose worth is what they unlock; behind its switch, the manager 23 Nov 15:45)
        if deadline is not None and not missing_required and self.unlock_enabled():
            for node in sorted(adjacency):
                if node in current or node in best_ids or clock.now() > deadline:
                    continue
                if not any(UNLOCK_LINE.search(line) for line in (nodes[node].get("stats") or [])):
                    continue
                holding = self.narrowed_allocations(start, core, options, required | {node}, adjacency, current)
                holding = [ids for ids in holding if node in ids and not locked & set(ids)]
                if not holding:
                    continue
                ids = max(zip((s for s, _ in build.node_deltas([{"add": a, "remove": self.removal(current, a)}
                                                                for a in holding])),
                              holding), key=lambda x: x[0])[1]
                if self.unlock_trial(ids, best_ids, current, deadline):
                    return True
        # (GGG3, bt5) points left unspent with an allocation spending more that scores no worse: take it
        spends_more = spent(best_ids) > spent(current) and best_score >= build.score - EPSILON
        if sorted(best_ids) == current or (best_score <= build.score + EPSILON and not missing_required and not over
                                           and not spends_more):
            return False
        before = build.score
        # (GGG3; BUILDTEST7 F7, the manager 08:30: "never deliver unspent ascendancy points while a positive or neutral
        # option is in reach") when an allocation loses on the real calculation, the next candidates are tried: first
        # those the what-if says gain, then (points left unspent) those spending more that it says lose nothing. Skipped:
        # one holding every notable of an allocation that lost, or every notable all the lost ones share (the likely
        # culprit: bt10's Inevitability). At most FALLBACKS tries after the first (each a real resolve).
        tries = [(best_score, best_ids)]
        if not missing_required and not over:  # (RECHECK2: over its budget, the best in-budget one is taken as it is)
            ranked = sorted(zip((s for s, _ in scored), allocations), key=lambda x: -x[0])
            gaining = [(s, ids) for s, ids in ranked if s > before + EPSILON]
            neutral = [(s, ids) for s, ids in ranked
                       if before - EPSILON <= s <= before + EPSILON and spent(ids) > spent(current)]
            tries += [(s, ids) for s, ids in gaining + neutral if ids is not best_ids and sorted(ids) != current]
        lost_sets: list[set[int]] = []
        tried = 0
        # (GGG4, AUDIT79 A67-150) a notable every try holds (a choose-one parent, Manifold Master, a free hub like
        # Smith's Masterwork) can't be told apart as the culprit: it is left out of the lost sets, so two losses don't
        # skip every later try
        # (warbands_on) and a passive that grants a skill, whatever its kind: what-ifs give it nothing, and settled the skill can take
        # the main skill's time. Master at Arms' "Redblade" (its thrown weapon: -17% on Boneshatter) is an option, no notable: every
        # try held it, all five lost, and 0 of 8 points were spent
        tells = {i for i in adjacency if any(GRANTS_SKILL.match(line or "") for line in nodes[i].get("stats") or [])} if warbands_on() else set()
        notables_of = lambda ids: {i for i in ids if i in tells or nodes[i].get("type") in ("Notable", "Keystone")} or set(ids)
        everywhere = set.intersection(*(notables_of(ids) for _, ids in tries))
        # (GGG6, bt23) each real try is a resolve, and the search's resolve does not settle in one pass (bt23's delivered
        # build, nothing changed: 9.781 -> 9.515 -> 9.5135 -> 9.5131), so a try was judged against a score one resolve
        # less settled than its own and read as a loss (Heavy Snows + Refracted Infusion: 9.600 against 9.781, but 9.598
        # against the settled 9.513, DPS 18,642 -> 20,012). The tries are judged against the build resolved once more as
        # it is (`settled`); the what-ifs keep `before`, the footing they were scored on. Under SEARCH66's snapshot take-back
        # (its switch, ON by default) a round that keeps nothing still gives the build back exactly (`origin`, the state
        # before this settle); with the switch off, the old take-back as it was (no settle)
        settled, origin = before, None
        if self.resolve is not None and self.snapshot_reverts():
            origin = build.snapshot()
            self.resolve()
            settled = build.score
        # (GGG6, BUILDTEST6 bt23 Stormweaver Arc, the manager 13 Dec 17:34) after a loss, the next try is the one holding
        # the FEWEST notables of the tries that lost (ties: the order above, gains first, then by the what-if). Before,
        # the tries went in what-if order: bt23's top five all held Tempest Caller, Force of Will or Constant Gale (each
        # broke Arc's costs or its damage share once resolved), so FALLBACKS ran out on near copies and 0 of 8 points
        # were spent, while an allocation without them (Heavy Snows, Shaper of Winter, Storm's Recollection, what-if
        # level) was never tried
        pending = list(tries)
        while pending:
            suspects = set().union(*lost_sets) if lost_sets else set()
            pick = min(range(len(pending)), key=lambda k: (len(notables_of(pending[k][1]) & suspects), k))
            promised, ids = pending.pop(pick)
            notables = notables_of(ids)
            if lost_sets:
                common = set.intersection(*lost_sets)
                if tried > FALLBACKS or any(lost and lost <= notables for lost in lost_sets) or (common and common <= notables):
                    continue
            tried += 1
            bonus = extra(ids)
            restricts = self.enforce is not None and bool(set(restricting) & set(ids))
            snap = build.snapshot() if restricts or self.anchored or self.snapshot_reverts() else None
            self.swap(current, ids)
            if restricts:
                self.enforce()
            if self.resolve is not None:
                self.resolve()
            self.round += 1
            if missing_required or over:  # (RECHECK2, 21d415923: over its budget, never reverted for scoring worse)
                return True
            if promised <= before + EPSILON:
                lost = build.score + bonus < settled - EPSILON  # (a spend-only change: no gain was promised)
            else:
                lost = build.worse(settled - bonus)
            if not lost:
                return build.score + bonus > settled + EPSILON or spent(ids) > spent(current)
            if snap is not None:
                build.restore(snap)  # (the gear the restriction took off comes back too)
            else:
                build.allocate(remove=ids, add=previous)
                if self.resolve is not None:
                    self.resolve()
            lost_sets.append(notables - everywhere)
        if origin is not None:
            build.restore(origin)  # (GGG6: nothing kept: the build as it was before the settle)
        return False

    def granted_points_bonus(self, current: list[int], nodes: dict) -> Callable[[list[int]], float]:
        """(GGG3, bt5) ids -> the score the main-tree points its nodes grant add beyond `current`'s (GRANTS_POINTS), each
        worth point_value(). 0 for every allocation when no ascendancy node grants points."""
        grants = {i: int(m.group(1)) for i, n in nodes.items() if n.get("ascendancy")
                  for line in (n.get("stats") or []) if (m := GRANTS_POINTS.match(line))}
        if not grants:
            return lambda ids: 0.0
        value = self.point_value(max(grants.values()))
        held = sum(grants.get(i, 0) for i in current)
        return lambda ids: value * (sum(grants.get(i, 0) for i in ids) - held)

    def point_value(self, points: int = 1) -> float:
        """(GGG3) What one more main-tree point adds to the score: the best gain per point the build can reach NOW with
        `points` points, at least 0. It is the build's own next point, not a flat number. An estimate (MEDIUM: a
        what-if per frontier node, the best one's gain per point times the points, not their real sum).
        (GGG4, AUDIT79 A67-149) The frontier is evaluated afresh at the current build: GGG3's max over the kept
        candidates held the node grow() had just allocated (its loop breaks on no points left without refreshing them)
        and older rounds' values, so a point node was worth the LAST pick's value per point, not the next one's. With
        no build to ask (a stand-in): the unallocated candidates of the newest evaluation."""
        try:
            fresh = self.frontier(max(1, points))
            if fresh:
                self.evaluate(fresh)
            values = [c.value for c in fresh if math.isfinite(c.value)]
        except OutOfTime:
            raise  # (PERF188: the hard stop fires once; swallowed here, the rest of the task ran with none)
        except Exception:
            kept = [c for c in getattr(self, "candidates", {}).values() if c.stamp >= 0 and math.isfinite(c.value)]
            allocated = set()
            try:
                allocated = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
            except Exception:
                pass
            newest = max((c.stamp for c in kept), default=-1)
            values = [c.value for c in kept if c.stamp == newest and c.id not in allocated]
        return max(0.0, max(values, default=0.0))

    def path_anchored(self, facts: dict, adjacency: dict[int, list[int]]) -> dict[int, set[int]]:
        """(SEARCHB8; PREVIEW3's lead, 23 Nov) {allocated ascendancy node: the allocated main-tree passives reachable only
        through it}. Pathfinder's Path of the Sorceress / Path of the Warrior ("Can Allocate Passive Skills from the
        <class>'s starting point") link straight onto main-tree passives, and PoB paths across that link
        (PassiveSpec.lua 1449), so its DeallocNode drops the passives hanging off such a node with it, while a what-if
        that removes the node alone (bridge.nodeDeltas' removeNodes) keeps them. Read from the tree's links: a passive
        stays if the class start or another such node still reaches it through allocated main-tree passives."""
        nodes = self.ctx.nodes
        held = {p["id"] for p in facts["passives"]}
        main = {i for i in held if i in nodes and not nodes[i].get("ascendancy")}
        links = {i: [j for j in nodes[i].get("linked") or () if j in main] for i in held if i in adjacency}
        links = {i: js for i, js in links.items() if js}
        if not links:
            return {}
        start = next((c["startNode"] for c in self.ctx.data.tree["classes"] if c["name"] == facts.get("className")), None)

        def reach(seeds: set[int]) -> set[int]:
            seen = {i for i in seeds if i in main}
            queue = deque(seen | ({start} if start in seeds else set()))
            while queue:
                for j in nodes.get(queue.popleft(), {}).get("linked") or ():
                    if j in main and j not in seen:
                        seen.add(j)
                        queue.append(j)
            return seen

        anchored = {}
        for node, ends in links.items():
            kept = reach({start, *(j for other, js in links.items() if other != node for j in js)})
            lost = reach(set(ends)) - kept
            if lost:
                anchored[node] = lost
        return anchored

    def removal(self, current: list[int], ids: list[int]) -> list[int]:
        """What a what-if moving the ascendancy from `current` to `ids` takes off: the current ascendancy nodes, and the
        main-tree passives hanging off any of them `ids` drops (path_anchored; the commit's DeallocNode drops those)."""
        gone = set().union(*(lost for node, lost in self.anchored.items() if node not in ids))
        return sorted(set(current) | gone) if gone else current

    def swap(self, current: list[int], ids: list[int]) -> None:
        """Commit the ascendancy allocation `ids` in place of `current`. With passives hanging off an ascendancy node
        (path_anchored), only the nodes that change move: taking every current node off would drop the passives under a
        Path node `ids` keeps (DeallocNode), and re-adding the node brings none of them back. The dropped nodes go first
        (bridge.allocate removes before it adds), through DeallocNode, which takes their passives with them: adding a
        sibling option first would take the old option off with PoB's DeallocSingleNode (PassiveSpec.lua 945-960),
        which leaves its passives allocated with no route. A kept node's route is kept whole: Pathfinder's ascendancy
        graph is a tree (24 nodes, 23 links, build 26650308's PoB tree), so each node has one route."""
        if not self.anchored:
            self.build.allocate(remove=current, add=ids)
            return
        self.build.allocate(remove=[i for i in current if i not in ids], add=[i for i in ids if i not in current])

    def narrowed_allocations(self, start: int, core: dict[int, list[int]], options: dict[int, list[int]],
                             required: set[int], adjacency: dict[int, list[int]], current: list[int]) -> list[list[int]]:
        """allocations(), narrowed to the strongest notables when there are more than ASCENDANCY_CASES (or, U330, than the
        time to the round's stop allows)."""
        allocations = self.allocations(start, core, options, required, adjacency)
        most, until = ASCENDANCY_CASES, self.cases_until()
        if len(allocations) > (most if until is None else CASES_LEAST):
            began, asked = clock.now(), self.build.evals if until is not None else 0
            ranked = self.rank_notables(start, core, options, required, adjacency, current)
            if until is not None:
                each = (clock.now() - began) / max(1, self.build.evals - asked)
                most = min(most, max(CASES_LEAST, int((until - clock.now()) / max(each, 1e-6))))
        if len(allocations) > most:
            for keep in range(len(ranked), 0, -1):
                allowed = {start} | required
                for notable in ranked[:keep]:
                    allowed |= set(self.path_from(start, notable, core))
                for node in list(required):
                    allowed |= set(self.path_from(start, node, core))
                narrowed = {i: [j for j in core[i] if j in allowed] for i in core if i in allowed}
                allocations = self.allocations(start, narrowed, options, required, adjacency)
                if len(allocations) <= most:
                    break
        return allocations

    def cases_until(self) -> float | None:
        """(U330 B) By when an ascendancy round's allocations must be read: CASES_SHARE of the time to the stop it runs under;
        None without the quick turn's switch or without a stop."""
        from builder.search import quick_turn

        stop = getattr(self.build, "stop_at", None)
        if stop is None or not quick_turn.on():
            return None
        now = clock.now()
        return now + CASES_SHARE * max(0.0, stop - now)

    def granted_trial(self, skill: str, beat: float, allocations: list[list[int]], current: list[int]) -> bool:
        """Take the best allocation with the notable granting this meta skill, fill the skill's group (fill_granted:
        the marks round for Called Shots, the mirages round for Mirage Deadeye), and keep it only if the build ends
        better than `beat` (the best allocation without it, or the build as it is)."""
        if not allocations:
            return False
        build = self.build
        ids = max(zip((s for s, _ in build.node_deltas([{"add": a, "remove": self.removal(current, a)}
                                                        for a in allocations])),
                      allocations), key=lambda x: x[0])[1]
        snap = build.snapshot()
        self.swap(current, ids)
        if self.resolve is not None:
            self.resolve()
        self.fill_granted(skill)
        if build.score > beat + EPSILON:
            self.round += 1
            return True
        build.restore(snap)
        return False

    def unlock_trial(self, ids: list[int], control: list[int], current: list[int], deadline: float) -> bool:
        """(SEARCH37) Take the ascendancy allocation `ids` (it holds a notable that unlocks main-tree passives), regrow the
        tree for UNLOCK_SHARE of the time left (at most UNLOCK_SECONDS), and keep it only if it ends higher than the
        build did and than the same regrow on `control` (the best allocation without it); a control that ends higher
        than the build is kept instead (the regrow's own gain)."""
        build = self.build
        snap, before = build.snapshot(), build.score
        now = clock.now()
        spend = min(UNLOCK_SECONDS, UNLOCK_SHARE * max(0.0, deadline - now))
        if spend <= 0:
            return False
        self.swap(current, ids)
        if self.resolve is not None:
            self.resolve()
        self.regrow_until(now + spend)
        trial = build.score
        if trial <= before + EPSILON:
            build.restore(snap)
            return False
        won = build.snapshot()
        build.restore(snap)
        if sorted(control) != current:
            self.swap(current, control)
            if self.resolve is not None:
                self.resolve()
        self.regrow_until(clock.now() + spend)
        self.round += 1
        if build.score >= trial:
            if build.score > before + EPSILON:
                return True
            build.restore(snap)
            return False
        build.restore(won)
        return True

    def regrow_until(self, stop: float) -> None:
        """(SEARCH37, unlock_trial) Spend free points, then prune-and-regrow while it pays, until `stop`."""
        self.grow(stop)
        while clock.now() < stop and self.swap_round(stop):
            pass

    def coin_trial(self, ids: list[int], current: list[int], beat: float, deadline: float | None) -> bool:
        """(ITEMS25) Take the ascendancy allocation `ids` (it holds a coin node, COIN_SLOTS_LINE), resolve, run the coin
        round (the coins chosen and worn on it), and keep it only if the build ends above both `beat` (the round's best
        allocation without it, by the what-if) and the build as it was; else everything goes back (the snapshot carries
        the coins too)."""
        build = self.build
        snap, before = build.snapshot(), build.score
        self.swap(current, ids)
        if self.resolve is not None:
            self.resolve()
        self.coin_round(deadline if deadline is not None else clock.now() + COIN_TRIAL_SECONDS)
        self.round += 1
        if build.score > max(beat, before) + EPSILON:
            return True
        build.restore(snap)
        return False

    def traveller_trial(self, ids: list[int], current: list[int]) -> bool:
        """Take an ascendancy allocation with Traveller's Wisdom, let the attribute passives choose,
        and keep it only if the build ends better."""
        build = self.build
        snap = build.snapshot()
        before = build.score
        self.swap(current, ids)
        if self.resolve is not None:
            self.resolve()
        self.attributes_round()
        self.round += 1
        if build.score > before + EPSILON:
            return True
        build.restore(snap)
        return False

    def allocations(self, start: int, core: dict[int, list[int]], options: dict[int, list[int]],
                    required: set[int], adjacency: dict[int, list[int]]) -> list[list[int]]:
        """Every maximal connected allocation within `core` that holds the required nodes, with
        each multiple-choice node's options expanded, in allocation order."""
        points = self.ascendancy_points()  # (R10 NEWD2: fewer when the build holds 1.0 virtual nodes)
        free, group = self.free_nodes(core)
        core, fits = warbands(core, lambda: self.ctx)
        subsets = [s for s in rooted_subsets(start, core, points, free, group) if required <= s and fits(s)]

        # (GGG4, AUDIT79 A67-148) only PAID nodes make an allocation non-maximal: a free node is optional (each group
        # both ways, taken or not), never forced. ea30f56b6 counted a reachable free node as room to grow, so every
        # Smith of Kitava allocation held Smith's Masterwork (restricting the body armour: with a locked body armour
        # every allocation was filtered and no point was spent). A free node still counts as the way to a paid one.
        def grows(s: frozenset[int]) -> bool:
            if len(s) - 1 - len(s & free) >= points:
                return False
            used = {group.get(n, n) for n in s & free}
            for n in {n for i in s for n in core[i]} - s:
                if n not in free:
                    return True
                if group.get(n, n) not in used and any(m not in s and m not in free for m in core[n]):
                    return True
            return False

        # Points are free here, so only allocations that can't take another node are worth scoring
        maximal = [s for s in subsets if not grows(s)]
        allocations = []
        for subset in maximal or subsets:
            parents = [i for i in subset if options.get(i)]
            for picks in product(*(options[p] for p in parents)):
                if fits(subset, picks):
                    allocations.append(self.bfs_order(start, subset | set(picks), adjacency))
        return allocations

    def free_nodes(self, core: dict[int, list[int]]) -> tuple[frozenset[int], dict[int, object]]:
        """(GGG3) (the nodes of `core` PoB allocates for no point, {free node: its group}): bridge.freeNodes, read once per
        Context (a stand-in or a recorded build without the read: none, as before). A free node's group is the set of
        its non-free neighbours: Master at Arms' 7 Weapon Masteries share Manifold Master, so the round takes ONE of
        them ("Select 1 free Weapon Mastery for each Weapon Set": the tool scores the main skill's set only, its
        master_at_arms model; the other sets' Masteries an undercount it already states)."""
        cache = getattr(getattr(self, "ctx", None), "__dict__", None)  # (a bare stand-in Tree: no context, none free)
        ids = cache.get("_free_nodes") if isinstance(cache, dict) else None
        if ids is None:
            try:
                ids = frozenset(int(i) for i in self.build.call("freeNodes").get("ids") or [])
            except Exception:
                ids = frozenset()
            if isinstance(cache, dict):
                cache["_free_nodes"] = ids
        free = frozenset(i for i in core if i in ids)
        group = {i: frozenset(j for j in core[i] if j not in free) for i in free}
        return free, group

    def rank_notables(self, start: int, core: dict[int, list[int]], options: dict[int, list[int]],
                      required: set[int], adjacency: dict[int, list[int]], current: list[int]) -> list[int]:
        """Notables by what each adds alone (with its path, best option), strongest first."""
        cases, keys = [], []
        for node in core:
            if node == start or self.ctx.nodes[node]["type"] != "Notable" or node in required:
                continue
            path = set(self.path_from(start, node, core))
            for pick in options.get(node) or [None]:
                members = path | required | ({pick} if pick else set())
                cases.append({"add": self.bfs_order(start, members, adjacency), "remove": current})
                keys.append(node)
        best: dict[int, float] = {}
        for (score, _), node in zip(self.build.node_deltas(cases), keys):
            best[node] = max(best.get(node, -math.inf), score)
        return sorted(best, key=lambda n: -best[n])

    @staticmethod
    def path_from(start: int, target: int, adjacency: dict[int, list[int]]) -> list[int]:
        """Shortest path from start to target (excluding start)."""
        parents = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == target:
                break
            for other in adjacency[node]:
                if other not in parents:
                    parents[other] = node
                    queue.append(other)
        if target not in parents:
            return []
        path = []
        while target != start:
            path.append(target)
            target = parents[target]
        return path[::-1]

    @staticmethod
    def bfs_order(start: int, members: set[int], adjacency: dict[int, list[int]]) -> list[int]:
        order, seen, queue, first = [], {start}, deque([start]), warband_options()
        while queue:
            node = queue.popleft()
            for other in sorted(adjacency[node], key=lambda i: i not in first) if first else adjacency[node]:
                if other in members and other not in seen:
                    seen.add(other)
                    order.append(other)
                    queue.append(other)
        return order


# (R10 TREE1; the manager's 8 Dec loan of this one change in SEARCH-B's tree.py; AUDIT67: ONE list for every lane) The
# ascendancy passives 1.0 removes, never allocated under the 1.0 rules while the tree data is still 0.5's (the 1.0 tree
# simply lacks them). From the notes' own lines (0.5 tree.json node ids):
# - line 750 "The Gore Spike Ascendancy Passive Skill has been removed": Gore Spike (Blood Mage, 52703);
# - line 763 "The Bringer of Flame, Grinning Immolation and Seething Body Ascendancy Passive Skills have been removed"
#   (Infernalist: 18158, 34419, 10694);
# - line 792 "The Inner Turmoil Ascendancy Passive Skill has been removed" (Acolyte of Chayula, 18826).
# (checked: 1.0.0.md grep -i "has been removed|have been removed|no longer exists|been replaced" and every "Ascendancy" line
# with remov / replac / renam / no longer: only 750, 763, 792 remove an ascendancy passive; 781 renames Ruzhan's Trap to
# Ruzhan's Gambit (not removed: REL1's alias table); 839 removes main-tree crit sources (the 1.0 tree data's).)
REMOVED_ASCENDANCY_10 = frozenset({"Gore Spike", "Bringer of Flame", "Grinning Immolation", "Seething Body", "Inner Turmoil"})


def removed_10(adjacency, nodes) -> set[int]:
    """(R10 TREE1, 1.0.0 lines 750 / 763 / 792) The ascendancy nodes of `adjacency` 1.0 removed (none under 0.5 rules)."""
    if not rules10.on():
        return set()
    return {i for i in adjacency if nodes[i].get("name") in REMOVED_ASCENDANCY_10}


# (R10 TREE1; 1.0.0 lines 787 / 792) The Unravelling "now requires Waking Dream", and Inner Turmoil, its only way in on
# the 0.5 tree (Volatility -> Inner Turmoil -> Chaos Damage -> Unravelling), "has been removed". Until the 1.0 tree (11
# Dec): the Chaos Damage passive before The Unravelling hangs off Waking Dream instead (engine/bridge.lua does the same to
# PoB's links; the same 4 points from the start as in 0.5; best judgment, RE-CHECK at the 1.0 tree export), and every
# removed node is cut from the graph, so no allocation reaches it (a held one is still taken off by removal()).
UNRAVELLING, WAKING_DREAM, INNER_TURMOIL = "Unravelling", "Waking Dream", "Inner Turmoil"


def relinked_10(adjacency: dict[int, list[int]], nodes: dict) -> dict[int, list[int]]:
    """The ascendancy graph under the 1.0 rules (note above); `adjacency` itself under 0.5 or on a tree not 0.5-shaped."""
    if not rules10.on():
        return adjacency
    gone = removed_10(adjacency, nodes)
    out = {i: [j for j in js if j not in gone] for i, js in adjacency.items()}
    for i in gone:
        out[i] = []
    by = {nodes[i].get("name"): i for i in adjacency}
    unr, turmoil, waking = by.get(UNRAVELLING), by.get(INNER_TURMOIL), by.get(WAKING_DREAM)
    if None in (unr, turmoil, waking) or nodes[unr].get("isMultipleChoice"):
        return out
    chaos = next((j for j in adjacency[unr] if j in adjacency[turmoil]), None)
    if chaos is not None:
        out[chaos] = out[chaos] + [waking]
        out[waking] = out[waking] + [chaos]
    return out


def needs_waking_10(ids, nodes: dict) -> bool:
    """(1.0.0 line 787, "now requires Waking Dream") An allocation holding The Unravelling without Waking Dream (1.0)."""
    if not rules10.on():
        return False
    names = {nodes[i].get("name") for i in ids if i in nodes}
    return UNRAVELLING in names and WAKING_DREAM not in names
