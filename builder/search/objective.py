"""The score a search maximizes: the log of the request's goal minus weighted feasibility deficits.

- The goal (request `objective`): boss DPS, a clear-speed estimate (mapping), or by default their
  geometric mean (balanced), so neither can be traded down to nothing (PLAN.md §5.5).
- Screening uses main-skill DPS (CombinedDPS per second, or the minion's for minion skills); finalists use
  Full DPS, which costs far more per what-if on real builds (PLAN.md Phase 0 findings).
- Request floors (life, resistances, max hit, ...) are layer 2 of the constraint compiler:
  normalized deficits that pull the search toward feasible builds without hiding them.
- Limits the game enforces (attribute requirements, Spirit) weigh more than request floors.
- Defence floors use pools and maximum hit taken, never TotalEHP (a known snapshot bug inflates
  it, PLAN.md "Engine accuracy"). Maximum hit taken includes Darkness (models.with_darkness),
  which PoB pools but doesn't spend.
- Skills the main skill triggers besides itself (spells in a meta gem, Elemental Expression) only
  count through Full DPS, so while a build has them (`extra`) the search scores Full DPS too.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Callable

from builder import rules10
from builder.request.schema import DefenceStyle, Objective as Goal
from builder.search import advice, boss_hits, djinn_main, flasks, involvement, recovery
from builder.search import recovery as recovery_module  # (boss_recovery has a local named recovery)
from builder.search.context import DEFENCE_LAYERS, Context
from builder.search.flasks import RECOVERY_FIELDS
from builder.search.models import (DAMAGE_TYPES, MAIN_SACRIFICED, MAIN_SHARE, MAIN_TIME, SIDE_DOT, entry_count, press_key,
                                   with_darkness)
from builder.search.traced import Traced

FLOOR_WEIGHT = 6.0
HARD_WEIGHT = 15.0
# Fixed costs of being short at all, so no amount of damage buys an infeasible build (e^3 is 20x
# DPS, e^8 about 3000x); the weights above still steer toward the smallest shortfall
FLOOR_OFFSET = 3.0
HARD_OFFSET = 8.0
# When a search settles with a requirement still short, that requirement's weight is multiplied
# by ESCALATION (up to MAX_MULTIPLIER) and the search goes on: a big gap (2,000 Mana) can need
# several moves that each lose DPS before the floor is met, which a fixed weight never pays for.
ESCALATION = 4.0
MAX_MULTIPLIER = 64.0
# (SEARCHB14; THE USER 30 Nov ~08:45, LANE_RULES 'DEFENCE / REQUEST FLOORS': "2 points away from meeting a resistance
# number or EHP value or mana value or whatever isn't a big deal, don't sacrifice large amounts of DPS to get those extra 2
# points. but coming up 1000 HP short of what was asked isn't acceptable either, so any trade-offs need to be weighted
# accordingly") GRADED FLOOR PRICING, behind POE2_SEARCH_GRADED_FLOORS=1 (OFF by default until gated on 3 seeds). Today a
# floor short at all costs FLOOR_OFFSET (e^3 = 20x DPS) and each unit of its gap FLOOR_WEIGHT x its escalation (up to 64x),
# so closing the last 2 points of a resistance is worth 20x DPS, and narrowing a floor that stays missed by 1.4 points of
# its size outweighs 8% DPS (MECHC77's Rite of Restoration on ea626b4bac). Graded: every floor deficit (a request floor, a
# soft floor, the other non-limit deficits) costs grade_cost(its gap) = GRADE_SCALE x gap ^ GRADE_POWER: no flat offset,
# no escalation; game limits (hard) are priced as before. The gap is the share of the floor (a percent floor's points:
# of max(floor, GRADE_PERCENT_SCALE), so 2 points of a 25% movement speed floor are "2 points", not 8%). The curve goes
# through two anchors read from THE USER's two examples; past a gap of 1 (the whole floor) it goes on straight.
GRADED_SWITCH = "POE2_SEARCH_GRADED_FLOORS"
# LOW: "a couple of points" of a 75-80 floor is ~2.5% of it; "isn't a big deal" read as closing it is worth at most 5% DPS
GRADE_SMALL = (0.025, math.log(1.05))
# LOW: "1000 HP short" read against a ~5,000 Life floor (THE USER named no floor) = 20%; "isn't acceptable" read as
# HARD_OFFSET's level, e^8 (~3,000x DPS), the price of breaking a game limit
GRADE_LARGE = (0.20, 8.0)
GRADE_POWER = math.log(GRADE_LARGE[1] / GRADE_SMALL[1]) / math.log(GRADE_LARGE[0] / GRADE_SMALL[0])  # (2.45)
GRADE_SCALE = GRADE_LARGE[1] / GRADE_LARGE[0] ** GRADE_POWER  # (412)
# MEDIUM: percent floors (resistances, movement speed, block, evade, recovery %) count their gap in points of at least the
# resistance cap's size: the user's "2 points" is points, whatever the floor
GRADE_PERCENT_SCALE = 75.0
# LOW: a request floor short by at most this share (GRADE_SMALL's gap: "a couple of points") is no shortfall in graded mode
GRADE_TOLERANCE = GRADE_SMALL[0]
PERCENT_FLOOR_STATS = {"FireResist", "ColdResist", "LightningResist", "ChaosResist", "MovementSpeedIncrease", "ItemRarityIncrease",
                       "EffectiveBlockChance", "EvadeChance", "BossRecoveryPercent"}


def graded() -> bool:
    """POE2_SEARCH_GRADED_FLOORS=1: floors priced by grade_cost (read at each call: workers inherit the setting)."""
    return os.environ.get(GRADED_SWITCH, "0") == "1"


def grade_cost(amount: float) -> float:
    """A floor's cost by the size of its gap (`amount`: the gap as a share of the floor), in log-DPS units: e.g. 0.01 ->
    0.005 (0.5% DPS), 0.025 -> 0.049 (5%), 0.05 -> 0.27 (31%), 0.10 -> 1.46 (4.3x), 0.20 -> 8 (3,000x)."""
    if amount <= 0.0:
        return 0.0
    if amount <= 1.0:
        return GRADE_SCALE * amount ** GRADE_POWER
    return GRADE_SCALE * (1.0 + GRADE_POWER * (amount - 1.0))
# (SEARCHB14; THE USER 30 Nov ~15:02, card "Gentler: DPS first") The DEFAULT survive-pinnacle-hits floor (a SOFT floor:
# unasked, every build gets it) is not priced like a floor typed into the request: when it can't be met, DPS comes first
# and the build gets only as close as it cheaply can (still delivered with the per-type warning). In graded mode a soft
# floor costs gentle_cost(gap) = GENTLE_WEIGHT x gap: straight, no offset, no escalation (its multiplier still drives the
# search's escalation restarts, as for every floor). LOW: GENTLE_WEIGHT 1.0, i.e. each point of the floor's size is worth
# 1% DPS: a defence costing 1% DPS for 2 points is taken, MECHC77's Rite of Restoration on ea626b4bac (15.3% -> 12.2%,
# +0.031, for -8% DPS = 0.077) is not; closing a whole 10% gap pays at most ~10% DPS.
GENTLE_WEIGHT = 1.0


def gentle_cost(amount: float) -> float:
    """The DEFAULT (soft) survive floor's cost in graded mode: GENTLE_WEIGHT x the gap's share of the floor."""
    return GENTLE_WEIGHT * max(0.0, amount)


def floor_cost(amount: float, hard: bool | None) -> float:
    """A non-limit deficit's graded cost: a soft floor (hard None) gentle_cost, every other floor grade_cost."""
    return gentle_cost(amount) if hard is None else grade_cost(amount)
# (SEARCHB17; the manager 2 Dec: "find why v2 loses 2b75e ... fix it inside THE USER's pricing (don't change the pricing
# rule: change how the search reaches it)") WHERE THE SEARCH STANDS FAR FROM A FLOOR, its in-search price is capped at
# today's own price (FLOOR_OFFSET + FLOOR_WEIGHT x the floor's escalation x the gap). Why: grade_cost is steep by design
# where it matters (its slope at a 20% gap is 98 per unit of the floor, at 50% 370, at 100% 1,009, against today's 6 x an
# escalation of 1-64), so in the search's first rounds, every floor still 30-100% short, ANY move that cost a sliver of
# one (a support that raises the Mana cost: the Skill cost sustain floor) lost hundreds of log-DPS units and was undone:
# SEARCHB14's 2b75e GRADED v2 gates (POE2T0228-0230, events-02NN.jsonl) all ended the 60 s probe round at 1,277 DPS with
# a shortfall of 15.4 and the supports step at gain 0.0 after 1,233 trials, against OFF's 9,191 DPS / 8.1 / +1.97 after
# 373 (0210 / 0212 / 0214), and reached the floors about a round later. The cap moves nothing THE USER priced: it takes
# over only past the gap where both prices already exceed e^3.9 = 49x DPS (grade_cost = FLOOR_OFFSET + FLOOR_WEIGHT x gap
# at a gap of 14.9%; 19.7% at an escalation of 4, 38.6% at 16), i.e. gaps no delivered build is traded for, and the results
# themselves (rank_key: the lines, the final pick) keep the pure curve. A soft floor's gentle_cost is always below it.
# POE2_SEARCH_GRADED_CAP=0 puts v2's uncapped in-search price back (the A/B arm).
GRADED_CAP_SWITCH = "POE2_SEARCH_GRADED_CAP"


def graded_cap() -> bool:
    return os.environ.get(GRADED_CAP_SWITCH, "1") != "0"


def search_floor_cost(amount: float, hard: bool | None, multiplier: float = 1.0, label: str | None = None) -> float:
    """A non-limit deficit's IN-SEARCH graded cost (the score and the play choices): floor_cost, capped for a request
    floor at today's escalated price, FLOOR_OFFSET + FLOOR_WEIGHT x multiplier x amount (SEARCHB17: see above). A HELD
    request floor (held_floors: SEARCHB18's coarse-to-fine search) costs at least today's full price."""
    price = floor_cost(amount, hard)
    if hard is False and amount > 0.0 and graded_cap():
        price = min(price, FLOOR_OFFSET + FLOOR_WEIGHT * multiplier * amount)
    if hard is False and amount > 0.0 and label is not None and label in held_floors():
        price = max(price, FLOOR_OFFSET + FLOOR_WEIGHT * multiplier * amount)
    return price


# (SEARCHB18; THE USER 3 Dec ~15:50: "coarse pass first ... then it can go thru in detail and figure out how to hit all the
# floors while pushing DPS even further"; builder/search/coarse.py) HELD FLOORS: the request floors a line has met (or its
# closing step closed) are held in the fine stage: the search prices any gap on them at today's full price (FLOOR_OFFSET +
# FLOOR_WEIGHT x escalation x gap, e^3 = 20x DPS for a sliver), not the graded curve's ~1% for a point, so the DPS push
# never trades a met floor back for a point of it. Floors not held keep the graded (capped) price. Set per task by
# coarse.wrapped in the worker (the labels as JSON in POE2_SEARCH_HELD_FLOORS); empty or unset: nothing held (every run
# without POE2_SEARCH_COARSE_FLOORS=1).
HELD_SWITCH = "POE2_SEARCH_HELD_FLOORS"
_held_cache: tuple[str, frozenset[str]] = ("", frozenset())


def held_floors() -> frozenset[str]:
    """The request-floor labels held at full price in this worker's current task (POE2_SEARCH_HELD_FLOORS)."""
    global _held_cache
    raw = os.environ.get(HELD_SWITCH, "")
    if raw != _held_cache[0]:
        try:
            labels = frozenset(str(x) for x in json.loads(raw)) if raw else frozenset()
        except ValueError:
            labels = frozenset()
        _held_cache = (raw, labels)
    return _held_cache[1]


# A build that deals NO damage scores below every build that deals any (SEARCHB3's 0.0 trap, the manager's ruling 22 Nov
# 05:35: "a build with 0 DPS must never outscore one with damage, in every step that compares scores"). Without it a
# 0-DPS build meeting every floor scored log1p(0) - 0 = 0.0, above a damaging build short on resistances (273 DPS,
# penalty 7.88: -2.27), so 2b75b's gear round swapped The Covenant (its Explosive Transmutation's Remnant source) for
# a resistance rare and ended at 0 DPS with 6 slots empty (POE2T6262-6264), and every Shrine Sceptre trial in its off
# hand read 0.0 (POE2T6270). Far above any penalty the weights reach (64 x 15 per unit of a hard deficit), so all
# 0-damage builds rank below all damaging ones, and among themselves still by their penalty. Search-time only: the
# delivered results rank by the shortfall first (rank_key), so the floors stay binding on what is delivered.
NO_DAMAGE_OFFSET = 1e6
MAIN_DPS_FIELDS = ["CombinedDPS", "Minion.CombinedDPS"]
# For a skill PoB shows per use (ShowAverage, the bridge's flag: Sunder, Earthquake, other slams) its CombinedDPS is the
# average damage per use (CalcOffence.lua 6265), blind to attack speed and DPS multipliers (COVD6: the Hymn's Aftershock
# moved it 0%); main_dps puts it per second from these (SEARCH7)
AVERAGE_FIELDS = ["ShowAverage", "TotalDPS", "AverageDamage", "TotalDotDPS", "CullMultiplier", "ReservationDpsMultiplier"]
BASE_FIELDS = [
    "FullDPS", *MAIN_DPS_FIELDS, "Life", "EnergyShield", "Mana", "Armour", "Evasion", "Spirit",
    "SpiritUnreserved", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
    *AVERAGE_FIELDS, *(f"Minion.{f}" for f in AVERAGE_FIELDS),
]
# What Darkness needs to join the maximum-hit pools
DARKNESS_FIELDS = ["Darkness", "Nightguard", "LowLifeRecoveryCap", "Life", "LifeUnreserved", "LowLifePercentage", *(f"{t}TotalHitPool" for t in DAMAGE_TYPES), *(f"{t}MaximumHitTaken" for t in DAMAGE_TYPES)]
# PoB's lists of skills whose cost a pool can't pay (reported as counts by the bridge): a skill
# you can't pay for can't be used, so each is a hard limit like attribute requirements
COST_WARNINGS = {
    "LifeCostWarningList": "Life", "ManaCostWarningList": "Mana", "ESCostWarningList": "Energy Shield",
    "WardCostWarningList": "Runic Ward", "RageCostWarningList": "Rage",
    "LifePercentCostPercentCostWarningList": "unreserved Life", "ManaPercentCostPercentCostWarningList": "unreserved Mana",
}
# PoB fills those lists only in its MAIN-mode output (Calcs.lua 533, buildOutput: the committed build), never in a
# what-if: every search what-if runs in CALCULATOR mode (getMiscCalculator), so before SEARCH9 a what-if never saw a cost
# it couldn't pay, and with fill_from_base it inherited the committed count, so a what-if that fixed it still showed it
# (MECHB12's 2b75b: Transmutation Explosion's Runic Ward cost with no Ward was seen only once committed). The bridge's
# setCostShort now fills the lists in a what-if too, from each skill's committed cost against the what-if's pools; the main skill's
# own cost against its pool is in every output (CalcOffence); this is PoB's own test (Calcs.lua 545-556: the pool, plus
# Energy Shield for Mana when Energy Shield protects it, under one use's cost) applied to it. Not applied while anything
# reserves Life or Mana (output {pool}ReservedPercent): PoB lets a skill that reserves from the pool pay its raw cost from
# the reserved share too, and the what-if can't read the main skill's own share, so there only PoB's list counts (on
# commit; never a deficit PoB wouldn't give). Pool -> its cost field, for COST_WARNINGS' keys.
MAIN_COST_POOLS = {
    "LifeCostWarningList": ("LifeUnreserved", "LifeCost"), "ManaCostWarningList": ("ManaUnreserved", "ManaCost"),
    "ESCostWarningList": ("EnergyShield", "ESCost"), "WardCostWarningList": ("Ward", "WardCost"),
    "RageCostWarningList": ("Rage", "RageCost"),
}
# (SEARCH69; COV78's bt01 F2 via the manager 9 Dec 05:37) PoB's "You cannot pay Life costs of skills while You have Energy
# Shield and have Eternal Life allocated" (Build.lua 2503): output.EternalLifeWarning, set in the same main-mode cost pass
# as the lists above (Calcs.lua 561: the EternalLife flag, a skill with a LifeCost > 0, EnergyShieldRecoveryCap > 0). A
# skill you can't pay for can't be used: a hard limit like COST_WARNINGS. bt01 (Lich, 400 div) ended INFEASIBLE on it:
# no step read it, so nothing removed the Life-cost source or Eternal Life. Seen on a commit (main mode), not in a what-if.
ETERNAL_LIFE_WARNING = "EternalLifeWarning"
MAIN_COST_FIELDS = sorted({f for pair in MAIN_COST_POOLS.values() for f in pair}
                          | {"EnergyShieldProtectsMana", "LifeReservedPercent", "ManaReservedPercent"})


def cost_short(stats: dict, field: str) -> float:
    """How many skills can't pay `field`'s pool: PoB's own list (committed builds) or, at least, the main skill's own
    cost against the pool, which a what-if also has."""
    listed = number(stats.get(field))
    if field not in MAIN_COST_POOLS:
        return listed
    pool, cost_field = MAIN_COST_POOLS[field]
    cost = number(stats.get(cost_field))
    if cost <= 0:
        return listed
    have = number(stats.get(pool))
    if cost_field == "ManaCost" and number(stats.get("EnergyShieldProtectsMana")):
        have += number(stats.get("EnergyShield"))
    if pool in ("LifeUnreserved", "ManaUnreserved") and number(stats.get(pool.replace("Unreserved", "ReservedPercent"))):
        return listed  # (a reserving pool: PoB's raw-cost pass, not modelled here)
    return max(listed, 1.0 if have < cost else 0.0)


def reservation_short(stats: dict) -> list[tuple[str, float, bool]]:
    """(SEARCH40; SPEED2's 2b75c, POE2T7853) Reservations past the pool: hard limits, like Spirit. PoB warns "Your
    unreserved Life is below 1" at LifeUnreserved <= 0 and "Your unreserved Mana is negative" at ManaUnreserved < 0
    (BuildDisplayStats.lua 162 / 164; LifeUnreserved = Life - reserved, CalcDefence.lua 344, so it can go negative).
    Before, no deficit read either (checked: objective._deficits' and state.py's limits; grep of builder/search for
    LifeUnreserved / ManaUnreserved: only cost_short, conditions' Clash share and two models read them, none as a limit),
    so a build reserving all its Life reached finalize, whose PoB-warnings check flagged the delivered build. Read only
    when the stats carry the field (a stand-in or a field-less what-if isn't flagged) and the pool exists. The amount is
    the shortfall to 1 Life / 0 Mana as a share of the pool."""
    found: list[tuple[str, float, bool]] = []
    for pool, label, least in (("Life", "Unreserved Life below 1", 1.0), ("Mana", "Unreserved Mana negative", 0.0)):
        if f"{pool}Unreserved" not in stats or number(stats.get(pool)) <= 0:
            continue
        left = number(stats.get(f"{pool}Unreserved"))
        short = left <= 0 if pool == "Life" else left < 0  # (PoB's own two tests)
        if short:
            found.append((label, (least - left) / number(stats.get(pool)), True))
    return found


# Passive (and ascendancy) points allocated beyond the level's budget (bridge setPointsOver, as PoB's "You have too many
# passive points allocated" counts them): a hard limit (SEARCH8, Defect C: gate 2b75b delivered a tree 19 points over)
POINTS_OVER = "PassivePointsOver"
# (SEARCH38) the build's skill slots and the gem groups using one (bridge setPointsOver): a group past the slots is a
# hard limit once a slot source can come and go (an Unset Ring swapped out). An imported or reference build is scored
# as it stands (groups_enforced False): it may list more groups than one character uses at once
SKILL_SLOTS = "LedgerSkillSlots"
SKILL_SLOTS_POB = "LedgerSkillSlotsPoB"  # (SEARCH39, R56-14) PoB's own count: Kalandra's Touch copying an Unset Ring's slot
GEM_GROUPS = "LedgerGemGroups"
# (SEARCH48; SEARCHD5's b07: a seeded line delivered 10 groups of 9, PoB "too many gem groups") PoB's own count (bridge:
# enabled groups with an enabled active gem no item or tree provides): a SEEDED line is held to the slots by it, now that
# seeds start within their slots (SEARCHD5's b3cc77d5); GEM_GROUPS also counts disabled groups, which a seed may carry
GEM_GROUPS_POB = "LedgerGemGroupsPoB"
# (SEARCH51; THE USER 30 Nov) the slots item- / tree-granted skills add, each filled by its own skill: in neither count
GRANTED_SLOTS = "LedgerGrantedSlots"
# Damage that only happens when enemies die (Fiery Death's explosions, Plague Burst, ...): PoB's
# Full DPS counts it as if it were sustained, but a single boss never triggers it
# (ledger/proposed/pob-full-dps-on-death-damage.yaml). Matched on gem descriptions.
ON_DEATH = re.compile(r"\b(?:explode|combust|burst)\w*\b[^.]*\bon death\b|\bwhen they die\b", re.I)
# Sustain: PoB's DPS assumes you can keep paying a skill's cost. Regeneration, leech, on-hit
# recovery and flasks (at the rate generated charges pay for in a boss fight, builder/search/
# flasks.py) must cover at least this share of the per-second cost; below it the build is short of
# a requirement-style floor. The bar sits under real endgame builds (a fifth to two thirds of
# their costs, without flasks) and above degenerate ones (0-4%).
SUSTAIN_FLOOR = 0.10
# The search's own per-second recovery fields, added to every result (Build.added_stats), never asked of PoB: flask
# recovery (flasks.RECOVERY_FIELDS) and Life / Mana from kills, Remnants, charms, events and what the build spends
# (recovery.FIELDS, MECHC12 / MECHC13; SEARCH12: before, nothing scored them, so a build paying its costs through
# Remnants or on-kill recovery read short of the sustain floor; the user's rule, 12 Nov)
# Energy Shield too (SEARCH19; the manager's 03:05 and 07:30 items, an UNDERCOUNT): every field recovery.FIELDS["EnergyShield"]
# lists counts in the recovery floor (RECOVERY_POOLS) as Life's do: its events (MECHC17: "Regenerate N% of maximum Energy
# Shield over 1 second when Stunned"), recoup of damage prevented (MECHC21: Scarred Faith) and, with MECHC23 (train 46),
# EnergyShieldFlaskRecovery: "Life Recovery from Flasks also applies to Energy Shield" (Shavronne's Satchel; AUDIT33 A33-1).
# Energy Shield's flask recovery reaches the floor through that field, not through flasks.RECOVERY_FIELDS (the search's own
# Life / Mana flask pseudo-stats)
ADDED_RECOVERY = {pool: (*((RECOVERY_FIELDS[pool],) if pool in RECOVERY_FIELDS else ()), *recovery.FIELDS.get(pool, ()))
                  for pool in ("Life", "Mana", "EnergyShield")}
ADDED_RECOVERY_FIELDS = {f for fields in ADDED_RECOVERY.values() for f in fields}
SUSTAIN_POOLS = {
    "Mana": ("ManaPerSecondCost", ("ManaRegenRecovery", "ManaLeechRate", "ManaOnHitRate", *ADDED_RECOVERY["Mana"])),
    "Life": ("LifePerSecondCost", ("LifeRegenRecovery", "LifeLeechRate", "LifeOnHitRate", *ADDED_RECOVERY["Life"])),
}
# Recoup counts too (the user, 12 Nov ~18:20: "regen is not the only source of recovery, not by a longshot ... that
# applies for health and mana too"; SEARCH9): each pool's Recoup of the boss's hits that land, at the defence pace the
# damage it recoups is read at, and PoB's Life / Mana gained on Block at the boss's blocked hits (hit_recovery_rates). Kills,
# Remnants, charms, Warcry / Heavy Stun / Ignite / Shock events (and, with MECHC13, charges, Glory, Combo, corpses and
# Offerings spent) count through recovery.FIELDS (ADDED_RECOVERY, SEARCH12). Sources still left out of the sustain share,
# named in its result (never a silent rejection): the event lines recovery.EVENT_UNREAD names, recovery-rate modifiers
# on recovery.py's amounts (it takes them as written, MEDIUM), and Energy Shield paying a cost; Runic Ward-cost skills
# are held to what Ward recovery pays for by Assumptions.ward_paid instead (MECHB13). (checked: recovery.py's FIELDS and
# EVENT_UNREAD on the commit this runs on; the list follows them; UNVERIFIED that recovery.py's inventory is whole:
# MECHC11's scratch/mechc11/recovery_inventory.md is its source.)
_SPENT = "LifeOnConsumeRecovery" in recovery.ALL_FIELDS  # (MECHC13's spent / consumed sources)
SUSTAIN_LEFT_OUT = ("recovery on " + ", ".join(
    [*recovery.EVENT_UNREAD, *([] if _SPENT else ["charges, Glory, Combo or corpses consumed, Offerings created"])])
    + "; Life Recharge (Eternal Youth, Tetzlapokal's Desire: counted in the recovery floor, objective.life_recharge, "
    "not here: paying a Life cost likely resets its delay, \"Further loss of Life resets this delay\", so a Life "
    "cost paid more often than about every 4 s leaves it little to pay with; MEDIUM-LOW)"
    + "; recovery-rate modifiers on those per-event amounts; and Energy Shield paying a cost (Runic Ward: "
    "Assumptions.ward_paid holds Ward-cost skills to what Ward recovery, Remnants of Kalguur's included, pays for)")
# Recovery against a boss (the request's optional recovery floor; always reported): the boss's damage per second after
# mitigation is its hits that land (one every enemySkillTime, PoB's boss preset, less evade and block, which the
# red-flash share ignores: boss_hits.py), less Deflection's expected share (LOW against red-flash hits), times what each
# takes after mitigation ({Type}TakenHit); recovery is each pool's regeneration, leech, on-hit recovery, flask recovery
# (at the rate a boss fight refills them) and recoup (its % of the damage that pool's recoup takes back, per damage
# type) and gains on Block (SEARCH9), less the skill costs paid from that pool. Mana counts only up to the share of damage Mind over Matter sends to
# it. Energy Shield recharge counts at the share of the fight it runs between the boss's landed hits (es_recharge,
# SEARCH13; AUDIT3 #15, AUDIT26: before, none, an UNDERCOUNT for every high-avoidance Energy Shield build).
RECOVERY_POOLS = {
    "Life": (("LifeRegenRecovery", "LifeLeechRate", "LifeOnHitRate", *ADDED_RECOVERY["Life"]), "LifePerSecondCost"),
    "EnergyShield": (("EnergyShieldRegenRecovery", "EnergyShieldLeechRate", "EnergyShieldOnHitRate",
                      *ADDED_RECOVERY["EnergyShield"]), None),
    "Mana": (("ManaRegenRecovery", "ManaLeechRate", "ManaOnHitRate", *ADDED_RECOVERY["Mana"]), "ManaPerSecondCost"),
}
RECOVERY_DAMAGE_TYPES = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
# The build's own damage over time (MECHC9): PoB's TotalBuildDegen, its "Lose / take N per second" lines after the
# damage-over-time taken modifiers, with Heartbound Loop's damage on Minion Death in it (models.heartbound_damage's
# degen line, MECH-B's rate). Before, boss_recovery read none of it (checked: builder/ and the bridge read no BuildDegen
# or NetLifeRegen), so recovery had to outpace the boss's hits only: an overcount of the share recovered for a build
# that hurts itself. Counted as incoming beside the boss's hits.
BUILD_DEGEN = "TotalBuildDegen"
RECOVERY_INPUTS = sorted({f for fields, cost in RECOVERY_POOLS.values() for f in (*fields, cost) if f}
                         - ADDED_RECOVERY_FIELDS
                         | {f"{t}TakenHit" for t in RECOVERY_DAMAGE_TYPES} | {BUILD_DEGEN}
                         | {f"{t}{p}Recoup" for t in ("", *RECOVERY_DAMAGE_TYPES) for p in RECOVERY_POOLS}
                         | {f"{p}OnBlock" for p in RECOVERY_POOLS}
                         | {"enemySkillTime", "EvadeChance", "EffectiveBlockChance", "sharedMindOverMatter",
                            # (R10 MODEL21, A67-186) PoB's per-type Mind over Matter (recovery.mom_shares)
                            *(f"{t}MindOverMatter" for t in RECOVERY_DAMAGE_TYPES),
                            "DeflectChance", "DeflectEffect"}
                         | {"EnergyShieldRecharge", "EnergyShieldRechargeDelay", "IgniteAvoidChance", "SelfIgniteDuration",
                            "AilmentThreshold", "Life"}  # (es_recharge, and the Ignites boss_hits.es_dot reads)
                         | set(boss_hits.DOT_LENGTH_FIELDS)  # (POBAFIX2: es_dot's Bleed / Corrupted Blood lengths)
                         | {"LifeRecharge", "LifeRechargeDelay", "EnergyShield", "PhysicalTakenDotMult",
                            "FireTakenDotMult", "ChaosTakenDotMult", "BleedAvoidChance",  # (own_loss; es_dot)
                            "EverlastingSacrifice"}  # (MECHC36, the bridge's: recovery.full_es_share never full with it)
                         | {f"{t}{f}" for t in RECOVERY_DAMAGE_TYPES for f in ("BuildDegen", "EnergyShieldBypass")}
                         | set(boss_hits.BIGGEST_FIELDS))  # (the biggest-hit row: Armour against a bigger hit)
# (LIFE_RESERVED_SECONDS isn't a PoB field: Build.added_stats gives it)


def boss_taken(stats: dict, every: float | None = None) -> tuple[dict[str, float], float, float]:
    """The boss's damage per second after mitigation by type, its landed hits per second and the Deflection factor, with
    one damaging use every `every` seconds (default: PoB's enemySkillTime, the defence cadence)."""
    every = every or number(stats.get("enemySkillTime")) or 0.7
    hits = boss_hits.land_share(stats) / every  # (red-flash hits land whatever the evade and block, MECHC5)
    # Deflection (KeywordPopups "Deflect": prevents DeflectEffect%, 40% by default, of a Deflected Hit's damage): PoB puts
    # it in {Type}TakenHit only at a 100% chance, so below that it's the expected share here. Kept against the red-flash
    # hits too (#78: no game text either way, LOW); `no_deflect_share` is the figure without it (MECHC5)
    chance = min(max(number(stats.get("DeflectChance")), 0.0), 100) / 100
    deflect = 1 - chance * min(max(number(stats.get("DeflectEffect")), 0.0), 100) / 100 if chance < 1 else 1.0
    # each type at its full hit size in PoB, weighted by its share of the boss's hits (MECHC6, boss_hits.type_shares)
    # (MECHD33: a part moved by "taken as" weighted by its source type's share, boss_hits.taken_weights)
    weights = boss_hits.taken_weights(stats)
    taken = {t: max(number(stats.get(f"{t}TakenHit")), 0.0) * weights[t] * hits * deflect for t in RECOVERY_DAMAGE_TYPES}
    return taken, hits, deflect


def recoup(stats: dict, taken: dict[str, float], pool: str) -> float:
    """What `pool` recoups per second of the damage `taken` (per type, per second): PoB's per-type {Type}{pool}Recoup and
    its untyped {pool}Recoup ("N% of Damage taken Recouped as Life", CalcDefence.lua 1857: 19 Life, 12 Mana and 3 Energy
    Shield lines in ModCache, before SEARCH9 left out of boss_recovery: an UNDERCOUNT), each already times the pool's
    recovery rate. Recoup returns over 4 or 8 s; in a steady fight the per-second figure is the share of what's taken."""
    typed = sum(taken[t] * number(stats.get(f"{t}{pool}Recoup")) for t in RECOVERY_DAMAGE_TYPES)
    return (typed + sum(taken.values()) * number(stats.get(f"{pool}Recoup"))) / 100


def benefit_every(stats: dict, stand: bool = True) -> float:
    """Seconds between the boss's damaging uses as a "when hit" BENEFIT reads them (MECHD4's bosses.benefit_skill_time,
    the manager's 16:50 ruling: defences read the faster rate, PoB's enemySkillTime; `stand`: there)."""
    from builder.search import bosses
    return bosses.benefit_skill_time(stats, stand)


def on_block(stats: dict, pool: str, every: float | None = None) -> float:
    """What `pool` gains per second from PoB's {pool}OnBlock (per Block: "Recover N Life when you Block", "N Mana gained
    when you Block", CalcDefence.lua 1949-1956; PoB itself counts it as LifeWhenHit x BlockChance in its EHP, 3262) times
    the boss's blocked hits per second (boss_hits.block_share: blockable hits, after evasion)."""
    per = number(stats.get(f"{pool}OnBlock"))
    if per <= 0:
        return 0.0
    every = every or number(stats.get("enemySkillTime")) or 0.7
    return per * boss_hits.block_share(stats) / every


# (FIX3, U423; AUD1, an OVERCOUNT of x1.3 to x2.4 where Mana recoup pays for the casts) "Recover ... a percentage of the damage you took
# over 8 seconds" (KeywordPopups Recoup): no hit, no Mana. What it brings FOR COSTS was read at the defence cadence, every strike of
# the fastest boss at the worst sizes of all of them (enemySkillTime 0.51 s), all fight long: 689 Mana a second on a build (real-search
# 0099) with 4,300 Life and Energy Shield that would be dead within two seconds of it. It is a gain "when hit", so it follows
# their two rules: ONE real boss, the one that gives the least (boss_hits.gain_floor; on a map the packs' own hits), and no more
# hits than the build lives through over the fight (lived_hits, U272: the player who pays that way stands in as many as that, none
# of them dodged). The damage taken for survival and what it recoups there stay at the defence cadence (boss_recovery). With Mind over
# Matter, and for Life costs, the hits take from the pool too: there one boss's hits are read whole, what they take and what they
# give back (Assumptions.mana_cap, recovery.mom_hit_reading). POE2_RECOUP_LIVED=0: the defence cadence, as before.
RECOUP_LIVED = os.environ.get("POE2_RECOUP_LIVED", "1") != "0"


def cost_recoup(stats: dict, pool: str) -> tuple[float, str]:
    """(what `pool` recoups a second for the costs, whose hits; "" where they are the defence cadence's) (the note above)."""
    from builder.search import lived_hits, recovery

    if not any(number(stats.get(f"{t}{pool}Recoup")) for t in ("", *RECOVERY_DAMAGE_TYPES)):
        return 0.0, ""
    every_hit = recoup(stats, boss_taken(stats)[0], pool)
    if not RECOUP_LIVED or every_hit <= 0:
        return every_hit, ""
    if recovery.MOM_MAPPING_PROFILE and number(stats.get(recovery.MAPPING_KEY)) > 0:  # (a map: its packs' hits)
        read, _, _, how = recovery.mapping_hit_reading(stats)
        return (recoup(read, boss_taken(read)[0], pool), "the map's own hits") if how else (every_hit, "")
    rate, how = every_hit, ""
    if boss_hits._worst() is not None and boss_hits.boss_name(stats) == boss_hits._worst():  # (as gain_floor: one real boss)
        rate, name = min((recoup(read, boss_taken(read)[0], pool), name) for name, read in boss_hits.real_readings(stats))
        how = f"every attack of {name}, the real boss that gives the least"
    if stats.get(lived_hits.FIELD) is not None:
        most = recoup(stats, boss_taken(stats, lived_hits.capped(number(stats.get("enemySkillTime")) or 0.7, stats))[0], pool)
        if most < rate:
            rate, how = most, "the hits you live through over the fight"
    return (rate, how) if rate < every_hit * (1 - 1e-9) else (every_hit, "")


def hit_recovery_rates(stats: dict, defence: bool = False) -> dict[str, float]:
    """Life and Mana recovered per second from the boss's hits: what the sustain share counts beside regeneration, leech,
    on-hit recovery and flasks. Recoup takes back a share of the damage of the hits you stand in (cost_recoup; `defence`: of every
    hit of the defence cadence, for a reader that sets the same hits' damage against it, AUDIT25 A25-60); gains on Block are a
    "when hit" benefit, at the benefit pace."""
    every = benefit_every(stats)
    back = {pool: recoup(stats, boss_taken(stats)[0], pool) if defence else cost_recoup(stats, pool)[0] for pool in SUSTAIN_POOLS}
    return {pool: back[pool] + on_block(stats, pool, every) for pool in SUSTAIN_POOLS}


# The build's own damage on itself (SEARCH15; AUDIT28 A28-2, an OVERCOUNT): "Further loss of Energy Shield resets this
# delay, interrupting Recharge" (KeywordPopups ESRecharge; LifeRecharge says the same of Life), so the build's own damage
# stops recharge as the boss's hits do. Two kinds:
#   - damage over time it deals itself (PoB's {Type}BuildDegen, after the damage-over-time taken modifiers; the part
#     Energy Shield takes is 1 - {Type}EnergyShieldBypass, as PoB splits it, CalcDefence 3970-3984; the rest is Life's):
#     a steady loss, so the pool it touches never starts recharging while it runs: recharge 0 (a build that keeps it
#     on all fight; a degen the player can turn off isn't followed);
#   - Heartbound Loop's "Physical Damage taken on Minion Death" (models.heartbound_damage, MECHC9): one loss per minion
#     death, at the build's minion-death rate (Build.added_stats' SelfDamageEvents, per second). It reaches PoB as
#     Physical degen (SelfDamagePerSecond x PhysicalTakenDotMult of PhysicalBuildDegen), which is taken out of the steady
#     part here and counted as events, a second Poisson stream beside the boss's landed hits.
#   - Fireflower's "Take N Fire Damage when you Ignite an Enemy" (models.ignite_self_damage, MECHB25): one loss per
#     Ignite, at the main skill's Ignite rate. It reaches PoB as Fire degen (SelfFireDamagePerSecond x FireTakenDotMult of
#     FireBuildDegen), taken out of the steady part the same way, its Ignites added to SelfDamageEvents (SEARCH21: read
#     as steady Fire degen, it held a Fireflower build's recharge at 0).
SELF_EVENTS, SELF_PER_SECOND, SELF_FIRE_PER_SECOND = "SelfDamageEvents", "SelfDamagePerSecond", "SelfFireDamagePerSecond"
SELF_DAMAGE = {"Physical": SELF_PER_SECOND, "Fire": SELF_FIRE_PER_SECOND}  # the per-event damage in each type's degen


# Bleeding your own item inflicts on you (MECHC32; the manager's 09:09 ruling, item 3): Coat of Red's Bleed
# (boss_hits.self_bleed, per second before your damage-over-time modifiers) reaches here through Build.added_stats, not
# PoB, because "Damage from Bleeding bypasses Energy Shield" (KeywordPopups Bleeding) and PoB has no Life-only damage over
# time (its Physical degen would let Energy Shield take it and stop ES Recharge). Counted as Life's own steady loss (it
# stops Life Recharge, never ES Recharge) at PoB's PhysicalTakenDotMult, and as incoming in the recovery share.
# (MECHC35) The Poison your own item's "+N% chance to be Poisoned" brings (boss_hits.self_ailments) the same way: "Damage
# from Poison bypasses Energy Shield" (KeywordPopups Poison), Chaos damage over time at PoB's ChaosTakenDotMult.
SELF_BLEED_PER_SECOND = "SelfBleedPerSecond"
SELF_POISON_PER_SECOND = "SelfPoisonPerSecond"


# (MECHD22; the manager 9 Dec 01:37, MECH-C's close reopened) The Heartstopper keystone (tree 0_5 node "Heartstopper":
# "Take 50% less Damage over Time if you've started taking Damage over Time in the past second" / "Take 50% more Damage
# over Time if you haven't started taking Damage over Time in the past second"). PoB applies neither: its ModParser reads
# PoE1's Heartstopper wording only (3357-3364), and ModCache 9586-9588 leaves the condition as unparsed text. Your damage
# over time taken is counted here (self_bleed_taken, boss_ignite_taken), so before this it read 1x. Reading: each DoT is
# (1 - less) in its first second and (1 + more) after, so over a DoT of length L the mean is
# ((1 - less) min(1, L) + (1 + more) max(0, L - 1)) / L: a 5 s Bleed 1.3x, a 4 s Ignite 1.25x, a 2 s Poison 1.0x. The
# lengths are the base ones on you (boss_hits' BLEED_SECONDS / POISON_SECONDS / IGNITE_SECONDS; a flask cutting a Bleed
# short isn't read here, an overcount of the more side, small). Overlapping DoTs: one already running means a new one
# doesn't "start" your DoT, so a near-constant DoT sits at (1 + more) (a row, 1.5x). MEDIUM-LOW.
HEARTSTOPPER_LESS, HEARTSTOPPER_MORE = "HeartstopperDotLess", "HeartstopperDotMore"


def heartstopper_scale(stats: dict, seconds: float) -> float:
    """The mean damage-over-time-taken factor Heartstopper gives a DoT of `seconds` (the note above); 1 without it."""
    less, more = number(stats.get(HEARTSTOPPER_LESS)), number(stats.get(HEARTSTOPPER_MORE))
    if (less <= 0 and more <= 0) or seconds <= 0:
        return 1.0
    return ((1 - less / 100) * min(1.0, seconds) + (1 + more / 100) * max(0.0, seconds - 1)) / seconds


# (MECHD30; AUDIT66 A66-55, an OVERCOUNT of survival where DoTs overlap) The keystone's condition is about YOU ("if
# you've started taking Damage over Time in the past second"): while any DoT is already running, a new Bleed / Ignite /
# Poison doesn't start your DoT. So each DoT's factor is read over the build's own DoTs together, as one Poisson process
# (each source's own uptime model: boss_hits' 1 - exp(-rate x length)): type i with uptime u_i and length L_i has
# rho_i = -ln(1 - u_i) and starts lambda_i = rho_i / L_i a second; you take no DoT e^-rho of the time (rho = sum rho_i);
# a DoT-taking stretch starts at each start that finds none running, and its first second is "fresh" (every DoT is at
# least 1 s long: Bleed 5, Ignite 4, Poison 2). Per application of type i, its own time inside a fresh second is
# e^-rho min(1, L_i) (it opened the stretch) + Lambda e^-rho g(L_i) (it came in during one: Lambda = sum lambda_j,
# g(L) = integral_0^1 min(L, 1 - u) du = 1/2 for L >= 1), so its fresh share q_i is that / L_i and its factor
# (1 - less) q_i + (1 + more) (1 - q_i). Alone (Lambda -> 0): the old 1 / L reading; near-constant DoT: (1 + more). Rows:
# each alone (the old headline), constant. MEDIUM-LOW (the Poisson starts, each source's own reading).
HEARTSTOPPER_KIND = {"Bleed": "HeartstopperBleed", "Poison": "HeartstopperPoison", "Ignite": "HeartstopperIgnite"}


def heartstopper_together(dots: dict[str, tuple[float, float]], less: float, more: float) -> dict[str, float]:
    """{kind: Heartstopper's mean factor on that DoT} for `dots` {kind: (its uptime on you, its length s)} taken together
    (the note above); kinds with no uptime are left out."""
    rho_of = {k: -math.log(1 - min(max(u, 0.0), 0.999)) for k, (u, L) in dots.items() if u > 0 and L > 0}
    if not rho_of:
        return {}
    rho = sum(rho_of.values())
    starts = sum(r / dots[k][1] for k, r in rho_of.items())
    idle = math.exp(-rho)
    out = {}
    for k in rho_of:
        length = dots[k][1]
        g = 0.5 if length >= 1 else length - length * length / 2
        fresh = min(1.0, (idle * min(1.0, length) + starts * idle * g) / length)
        out[k] = (1 - less / 100) * fresh + (1 + more / 100) * (1 - fresh)
    return out


def _heart(stats: dict, kind: str, seconds: float) -> float:
    """The factor read together (HEARTSTOPPER_KIND) where the assumptions set it, else the DoT alone (heartstopper_scale)."""
    key = HEARTSTOPPER_KIND[kind]
    return number(stats[key]) if key in stats and number(stats.get(key)) > 0 else heartstopper_scale(stats, seconds)


def self_bleed_taken(stats: dict) -> float:
    """Life lost a second to the Bleed and Poison your own items inflict on you (the comments above), after your DoT
    modifiers (and Heartstopper's, heartstopper_scale)."""
    from builder.search import boss_hits

    bleed = max(number(stats.get(SELF_BLEED_PER_SECOND)), 0.0)
    poison = max(number(stats.get(SELF_POISON_PER_SECOND)), 0.0)
    if bleed <= 0 and poison <= 0:
        return 0.0
    return (bleed * (number(stats.get("PhysicalTakenDotMult")) if "PhysicalTakenDotMult" in stats else 1.0)
            * _heart(stats, "Bleed", boss_hits.BLEED_SECONDS)
            + poison * (number(stats.get("ChaosTakenDotMult")) if "ChaosTakenDotMult" in stats else 1.0)
            * _heart(stats, "Poison", boss_hits.poison_seconds()))


# (MECHC37) The boss's Ignites on you (boss_hits.boss_ailments_on_you, every build; plus the extra a "+N% chance to be
# Ignited" line brings, boss_hits.self_ailments): Fire damage a second at the share of the fight you're Ignited, before
# your damage-over-time modifiers, through Build.added_stats. Incoming damage for the recovery share at PoB's
# FireTakenDotMult; NOT PoB's Fire degen, which own_loss reads as a steady loss holding Recharge at 0 all fight (the
# Ignite's hold on Recharge is boss_hits.es_dot's, per Igniting hit).
BOSS_IGNITE_PER_SECOND = "BossIgnitePerSecond"
BOSS_IGNITED_SHARE = "BossIgnitedShare"  # (R10 MODEL21: the share of the fight you're Ignited, boss_ailments_on_you's)


def boss_ignite_taken(stats: dict) -> float:
    """Fire damage a second the boss's Ignites deal you on average, after your damage-over-time modifiers."""
    from builder.search import boss_hits

    burn = max(number(stats.get(BOSS_IGNITE_PER_SECOND)), 0.0)
    if burn <= 0:
        return 0.0
    return (burn * (number(stats.get("FireTakenDotMult")) if "FireTakenDotMult" in stats else 1.0)
            * _heart(stats, "Ignite", boss_hits.ignite_seconds()))  # (MECHD22: Heartstopper; MECHD30: together)


# (MECHC35; COV38's sweep, an UNDERCOUNT) Decree of Loyalty's "Damage over Time cannot bypass your Energy Shield" (PoB
# parses it to nothing): with Energy Shield, your own Bleed and Poison (which "bypass Energy Shield", KeywordPopups) and
# your own damage over time land on Energy Shield instead of Life (no bypass for them), Build.added_stats' flag.
DOT_HITS_ES = "DotCannotBypassEnergyShield"
# (MECHC37; COV40's routed OVERCOUNT) The Black Doubt's "Damage over Time bypasses your Energy Shield": the reverse, your
# own damage over time all on Life (boss_hits.es_dot drops the boss's Ignites / Corrupted Blood from the Recharge wait).
DOT_BYPASSES_ES = "DotBypassesEnergyShield"


def own_loss(stats: dict) -> dict[str, float]:
    """The build's own steady loss per second on each pool ({"EnergyShield": ..., "Life": ...}), without the per-event
    Heartbound damage (own_events)."""
    es = number(stats.get("EnergyShield")) > 0
    held = es and number(stats.get(DOT_HITS_ES)) > 0
    out = {"EnergyShield": self_bleed_taken(stats) if held else 0.0, "Life": 0.0 if held else self_bleed_taken(stats)}
    for t in RECOVERY_DAMAGE_TYPES:
        degen = max(number(stats.get(f"{t}BuildDegen")), 0.0)
        if t in SELF_DAMAGE:
            dot = number(stats.get(f"{t}TakenDotMult")) if f"{t}TakenDotMult" in stats else 1.0
            degen = max(degen - max(number(stats.get(SELF_DAMAGE[t])), 0.0) * dot, 0.0)
        bypass = (0.0 if held else min(max(number(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100) / 100) if es else 1.0
        if es and not held and number(stats.get(DOT_BYPASSES_ES)) > 0:
            bypass = 1.0
        out["EnergyShield"] += degen * (1 - bypass)
        out["Life"] += degen * bypass
    return out


def own_events(stats: dict) -> float:
    """The build's own damage events per second (Heartbound Loop's minion deaths, Fireflower's Ignites; 0 without
    their damage)."""
    own = any(number(stats.get(key)) > 0 for key in SELF_DAMAGE.values())
    return max(number(stats.get(SELF_EVENTS)), 0.0) if own else 0.0


def life_cost_events(stats: dict) -> float:
    """Life costs paid per second, as events that reset Life Recharge's delay (MECHC19, SEARCH17; MEDIUM-LOW, a labelled
    assumption): "Further loss of Life resets this delay, interrupting Recharge" (KeywordPopups LifeRecharge) names no
    exemption, and MECHC19 found no text that calls a cost anything but Life lost (checked: KeywordPopups, whose
    Sacrifice calls sacrificing "loss of a resource ... that does not count as taking damage"; UNVERIFIED beyond that:
    not tested in game, no second source). PoB's LifePerSecondCost is the main
    skill's Life cost x its use rate (CalcOffence: Cost x useSpeed), so the events come at its use rate (Speed); with no
    use rate PoB still charges a cost per second, which is taken as a steady loss (inf: recharge never starts)."""
    if number(stats.get("LifePerSecondCost")) <= 0:
        return 0.0
    speed = number(stats.get("Speed"))
    return speed if speed > 0 else float("inf")


def recharge_share(stats: dict, hits: float, delay: float, steady: float = 0.0, events: float = 0.0,
                   starts: float = 0.0, period: float = 0.0, random_rate: float = 0.0) -> float:
    """The share of the fight a recharge with this `delay` runs: the boss's landed hits (`hits` per second, a Poisson
    stream; a share p of them leave damage over time on you for D seconds, boss_hits.es_dot) and the build's own damage
    events (own_events, r per second, another Poisson stream) each reset it. With L = hits + r, after each event it runs
    for E[max(0, gap - T)] = e^(-L T) / L, T the delay (plus D after a hit with damage over time), so the share is
    (hits / L) (plain e^(-L delay) + sum p e^(-L (delay + D))) + (r / L) e^(-L delay) (exact for Poisson streams; a new
    hit while an older damage over time still burns isn't followed, as in boss_hits.recharge_wait). 0 under a `steady`
    own loss on the pool (own_loss). `events`: more of the build's own resets per second, counted with r (Life costs,
    life_cost_events; inf: steady). `starts`: uses a second that start the recharge at once after a reset (Energy Shield
    only: flasks.ES_STARTS_FIELD, MECHC23's Bitterbloom / Nascent Hope), so each e^(-L x) wait term is
    flasks.recharge_start_wait(L, x, starts) (plain e^(-L x) with none). (COVU2) `period` / `random_rate`: Energy Shield
    Recharge starts on their own clock (Jiquani's evenly spaced, Quipolatl's random), each wait then flasks.start_wait."""
    if steady > 0 or events == float("inf"):
        return 0.0
    rate = own_events(stats) + max(events, 0.0)
    total = hits + rate
    if total <= 0:
        return 1.0
    dots = boss_hits.es_dot(stats, land=hits) if hits > 0 else []
    plain = max(1.0 - sum(p for p, _, _ in dots), 0.0)
    def wait(x: float) -> float:
        if period > 0 or random_rate > 0:  # (COVU2: starts on their own clock, flasks.start_wait)
            return flasks.start_wait(total, x, starts, period, random_rate)
        return flasks.recharge_start_wait(total, x, starts) if starts > 0 else math.exp(-total * x)

    boss = plain * wait(delay) + sum(p * wait(delay + d) for p, d, _ in dots)
    return (hits * boss + rate * wait(delay)) / total


def es_recharge(stats: dict, hits: float, events: float = 0.0) -> tuple[float, float]:
    """(Energy Shield recharged per second against the boss, the share of the fight recharge runs). SEARCH13 (AUDIT3 #15,
    AUDIT26: an UNDERCOUNT for every high-avoidance Energy Shield build): recharge_share at PoB's
    EnergyShieldRechargeDelay, reset by the boss's landed hits (`hits` per second, boss_taken's: after evade and block,
    red-flash hits always land) and their damage over time, and by the build's own damage (SEARCH15, A28-2: own_loss /
    own_events). Times PoB's EnergyShieldRecharge (per second, after its recovery-rate modifiers). MEDIUM: the boss's
    misses by timing aren't counted, and recharge refills only what was lost (boss_recovery caps it at the incoming
    damage). (ROLES18) `events`: the build's uses a second that cost Energy Shield, each resetting it as Life costs do."""
    recharge = number(stats.get("EnergyShieldRecharge"))
    if recharge <= 0:
        return 0.0, 0.0
    delay = max(number(stats.get("EnergyShieldRechargeDelay")) or 4.0, 0.0)
    starts = number(stats.get(flasks.ES_STARTS_FIELD))
    share = recharge_share(stats, hits, delay, own_loss(stats)["EnergyShield"] + regen_steady_loss(stats, "EnergyShield"),
                           events=events, starts=starts,
                           period=number(stats.get(flasks.ES_PERIODIC_START_FIELD)),
                           random_rate=number(stats.get(flasks.ES_RANDOM_START_FIELD)))  # (COVU2: Jiquani's / Quipolatl's)
    if (window := number(stats.get(flasks.ES_UNBROKEN_FIELD))) > 0:  # (COVU2: Prayers for Rain, flasks.ES_UNBROKEN)
        share = flasks.recharge_unbroken_share(share, hits + own_events(stats), window)
    return recharge * share, share


def life_recharge(stats: dict, hits: float) -> tuple[float, float]:
    """(Life recharged per second against the boss, the share of the fight it runs). SEARCH15 (AUDIT28 A28-3, an
    UNDERCOUNT): PoB's LifeRecharge (Eternal Youth; the bridge's setLifeRecharge adds Tetzlapokal's Desire's "Life
    Recharges", which PoB parses to nothing) at the Energy Shield Recharge delay (LifeRechargeDelay), reset by the same
    landed hits and own damage events as Energy Shield Recharge and stopped by a steady own loss of Life; the main
    skill's Life costs reset it too (life_cost_events, MEDIUM-LOW: MECHC19's reading of the game text). MEDIUM: a hit
    Energy Shield takes in full doesn't reset Life's delay in the game, but it also takes no Life to recharge, so the
    shared share is kept (a lower bound)."""
    recharge = number(stats.get("LifeRecharge"))
    if recharge <= 0:
        return 0.0, 0.0
    delay = max(number(stats.get("LifeRechargeDelay")) or 4.0, 0.0)
    share = recharge_share(stats, hits, delay, own_loss(stats)["Life"] + regen_steady_loss(stats, "Life"),
                           life_cost_events(stats))  # (FIXUP4: regen_steady_loss)
    return recharge * share, share


# Widow's Reign (MECHC32; RESEARCH26 R26-40 (a), SETTLED MEDIUM, plans5-five-in-game-checks-r26.md: "Life that would be lost
# by taking Damage is instead Reserved until you take no Damage to Life for 3 seconds", Mod UniqueLifeLossReservesLife1;
# poe2wiki: the reserved Life isn't given back when the reservation ends, "Modifiers to Life Recovery Rate have no effect
# on the reservation"; forum 3908703: "while your life is 'reserved' like this you cannot heal that life in any way"). So
# while Life damage comes within the window, regeneration, leech, flasks and recoup refill no Life; they work only after a
# gap of the window with no Life damage. Before, nothing read it (PoB's DamageInsteadReservesLife flag only resizes its
# EHP pool, CalcDefence 2872): an OVERCOUNT of Life recovery for any build wearing it. The share of the fight past such a
# gap: e^(-landed hits a second x window) (hits evenly random, LOW-MEDIUM; every landed hit taken to reach Life, an
# undercount of the open share where Energy Shield takes whole hits), 0 under the build's own steady Life loss (it never
# stops). Its window comes from the line (Assumptions.models: build.life_reserved_seconds, Build.added_stats).
LIFE_RESERVED_SECONDS = "LifeReservedOnDamageSeconds"


def life_reserved_open(stats: dict, hits: float) -> float | None:
    """Share of the fight Life recovery works under Widow's Reign (the comment above); None without the line."""
    window = number(stats.get(LIFE_RESERVED_SECONDS))
    if window <= 0:
        return None
    if own_loss(stats)["Life"] > 0:
        return 0.0
    return math.exp(-max(hits, 0.0) * window)


# (MECHD35, AUDIT78 A67-139) the 1.0 Corrupted Blood reading is LOW (each hit inflicts the half-Life cap) and moves every
# build fought against a preset with it, the default worst-case pinnacle included (the Fell Serpent's 1 of 11 skills):
# boss_recovery's "no_blood_share" is the share without it (the 0.5 rules' reading has no such Life loss either), shown
# beside the headline in the Recovery row (run.recovery_text). NO_BLOOD in the stats turns the Life loss off.
NO_BLOOD = "_no_corrupted_blood"


def corrupted_blood_taken(stats: dict, taken: dict[str, float], hits: float) -> tuple[float, str]:
    """(MECHD34) The extra Life lost a second to the boss's Corrupted Blood under 1.0 (boss_hits.corrupted_blood_loss_10),
    its Life damage the boss's damage after mitigation x each type's share reaching Life (boss_hits.life_reach's
    headline; all of it without Energy Shield)."""
    boss_on = not stats.get(NO_BLOOD) and bool(boss_hits.corrupted_blood(boss_hits.boss_name(stats)))
    own = number(stats.get(boss_hits.SELF_CB_FIELD)) > 0  # (R10 GEMR5: Silas' Hunger's, kept in the NO_BLOOD row)
    if not boss_hits._rules10() or not (boss_on or own):
        return 0.0, ""
    life_taken = sum(v * boss_hits.life_reach(stats, t)[0] for t, v in taken.items() if v > 0)
    return boss_hits.corrupted_blood_loss_10(stats, hits, life_taken, boss=boss_on)


def nonhit_split(stats: dict, own: float) -> tuple[float, float]:
    """(MODEL15, ruling 4) (the non-hit loss a second that lands on Energy Shield, that bypasses it): the build's own
    degen and Bleed `own` (boss_recovery's) split as own_loss splits them (each type's Energy Shield bypass, Decree of
    Loyalty, The Black Doubt; all on Life where own_loss reads none of it: Heartbound's per-event damage, LOW), and the
    boss's Ignites (boss_ignite_taken) as Fire damage over time: Energy Shield first but for its Fire bypass (all on Life
    under The Black Doubt). Without Energy Shield, all on Life."""
    ignite = boss_ignite_taken(stats)
    if number(stats.get("EnergyShield")) <= 0:
        return 0.0, own + ignite
    split = own_loss(stats)
    total = split["EnergyShield"] + split["Life"]
    own_es = own * split["EnergyShield"] / total if total > 0 else 0.0
    bypass = 1.0 if number(stats.get(DOT_BYPASSES_ES)) > 0 else (
        min(max(number(stats.get("FireEnergyShieldBypass")), 0.0), 100.0) / 100)
    return own_es + ignite * (1 - bypass), (own - own_es) + ignite * bypass


NEGATIVE_REGEN_POOLS = ("Life", "EnergyShield")


def negative_regen(stats: dict) -> dict[str, float]:
    """(FIXUP3) {pool: the loss a second} where PoB's <pool>RegenRecovery is NEGATIVE: a "Lose N Life per second" line
    lands there (real PoB POE2T30319: LifeRegenRecovery -303, TotalBuildDegen empty). It is the build's own loss, not a
    recovery: readers weigh it as incoming and sum the pool's recovery from max(regen, 0)."""
    return {pool: max(-number(stats.get(f"{pool}RegenRecovery")), 0.0) for pool in NEGATIVE_REGEN_POOLS}


def without_negative_regen(stats: dict) -> dict:
    """`stats` with each negative <pool>RegenRecovery at 0 (its loss read by negative_regen); the same dict if none. The
    loss is kept under NEGATIVE_REGEN_KEY, so Recharge still sees it (regen_steady_loss)."""
    if not any(number(stats.get(f"{pool}RegenRecovery")) < 0 for pool in NEGATIVE_REGEN_POOLS):
        return stats
    return {**stats, NEGATIVE_REGEN_KEY: negative_regen(stats),
            **{f"{pool}RegenRecovery": 0.0 for pool in NEGATIVE_REGEN_POOLS
               if number(stats.get(f"{pool}RegenRecovery")) < 0}}


# (FIXUP4, AUDIT99 A67-382 widened; an OVERCOUNT) Recharge under a steady regeneration loss. KeywordPopups 253 (Energy
# Shield Recharge, game 27404403) and LifeRecharge: "Further loss of Energy Shield [Life] resets this delay, interrupting
# Recharge". A NET negative <pool>RegenRecovery (a "Lose N per second" line PoB nets with the pool's regeneration) is a
# continual loss of that pool, so on the text Recharge never starts: a steady own loss for recharge_share (share 0), as
# own_loss's degens already are. Before, own_loss held only the degens, so es_recharge / life_recharge ran Recharge
# under such a line (boss_recovery, full_es_share, self_drain read them). MEDIUM-HIGH (RESEARCH116 E4, 16 Dec: YES, a
# steady drain stops Recharge, spending included; the game's opt-out stats spending_ / sacrificing_energy_shield_does_
# not_interrupt_recharge show that by default they do; ES Regeneration itself isn't interrupted). Not tested in game.
# POE2_SEARCH_REGEN_STOPS_RECHARGE=0: the old reading.
NEGATIVE_REGEN_KEY = "_negative_regen"


def regen_steady_loss(stats: dict, pool: str) -> float:
    """The pool's steady loss a second from a net negative regeneration (raw, or kept by without_negative_regen), for
    Recharge (the note above); 0 under POE2_SEARCH_REGEN_STOPS_RECHARGE=0."""
    if os.environ.get("POE2_SEARCH_REGEN_STOPS_RECHARGE", "1").strip() == "0":
        return 0.0
    kept = stats.get(NEGATIVE_REGEN_KEY)
    return max(negative_regen(stats).get(pool, 0.0), number((kept or {}).get(pool)) if isinstance(kept, dict) else 0.0)


# (MISSING5, AUDIT112 A67-596: an OVERCOUNT) Energy Shield a button hands out in one amount, whatever the build can hold (Self
# Sacrifice, missing2.self_sacrifice): 5,000 Life and 40 maximum Energy Shield read 494 Energy Shield a second as recovery.
# A pool that is full takes nothing in, so the amount counts up to what leaves Energy Shield a second: each landed hit of the
# boss takes the smaller of the hit's part on Energy Shield (after its bypass) and maximum Energy Shield, plus the damage
# over time that lands on it, less what the build's other Energy Shield recovery already refills. No Energy Shield, no hit
# and no loss: 0. The field is no recovery.FIELDS row, so no reader takes the full amount for recovery.
# Caveats checked: a second hit sooner than the refill isn't followed (the pool is taken as full again at each hit: the
# generous side, LOW); a mapping request's pack hits are the same stats (packs.with_map_packs), a boss preset's hits its own.
ES_OFFERED = "EnergyShieldOffered"
# (MISSING8, U100: an OVERCOUNT) The same bound for EVERY source of Energy Shield (regeneration, leech, on hit, Recoup, on Block,
# the added sources such as Demon Stitcher's per Spell cast, Recharge), not Self Sacrifice's alone: with 40 maximum Energy Shield
# a build that gains 2,500 a second read all of it against the boss's damage, though each hit takes 40 off it at most.
# boss_recovery's Energy Shield parts (with Recharge) together now count up to es_leaves; past it the pool is full. A pool
# larger than each hit is unchanged. Caveats checked: "Excess Life Recovery ... is applied to Energy Shield" (Zealot's Oath,
# excess Leech) goes INTO this pool and is held the same way; no line found lets Energy Shield recovery pass its maximum
# (checked: every stat description of 27643583 with "overflow" / "excess": Life, Mana and Runic Ward have one, Energy Shield
# none, and KeywordPopups Overflow; UNVERIFIED by a second source); a steady loss of Energy Shield makes room too.
ES_LOSS_KEPT = "_energy_shield_loss"  # (self_drain hands boss_recovery the negative regeneration it took out)


def es_hit_loss(stats: dict, taken: dict[str, float], hits: float) -> float:
    """What the boss's landed hits take off Energy Shield a second: each hit its part after the bypass, at most the pool."""
    most = number(stats.get("EnergyShield"))
    if most <= 0:
        return 0.0
    weights = boss_hits.taken_weights(stats)
    return sum(min(value * (1 - min(max(number(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100.0) / 100),
                   max(hits, 0.0) * weights[t] * most) for t, value in taken.items() if value > 0)


def es_leaves(stats: dict, taken: dict[str, float], hits: float) -> float:
    """What leaves Energy Shield a second (ES_OFFERED's and ES_LOSS_KEPT's notes): the hits, and the damage over time on it."""
    if number(stats.get("EnergyShield")) <= 0:
        return 0.0
    return (es_hit_loss(stats, taken, hits) + nonhit_split(stats, own_nonhit_loss(stats))[0]
            + max(number(stats.get(ES_LOSS_KEPT)), 0.0))


def es_offered(stats: dict, taken: dict[str, float], hits: float, others: float) -> float:
    """What of ES_OFFERED counts a second, `others` the Energy Shield a second that comes back without it."""
    offered = number(stats.get(ES_OFFERED))
    if offered <= 0 or number(stats.get("EnergyShield")) <= 0:
        return 0.0
    return max(min(offered, es_leaves(stats, taken, hits) - others), 0.0)


def es_offered_counted(stats: dict) -> float:
    """(ES_OFFERED's note) what of a button's Energy Shield counts a second, beside the build's other recovery."""
    if number(stats.get(ES_OFFERED)) <= 0:
        return 0.0
    stats = without_negative_regen(stats)
    taken, hits, _ = boss_taken(stats)
    others = (sum(number(stats.get(f)) for f in RECOVERY_POOLS["EnergyShield"][0]) + recoup(stats, taken, "EnergyShield")
              + on_block(stats, "EnergyShield") + es_recharge(stats, hits)[0])
    return es_offered(stats, taken, hits, others)


def boss_recovery(stats: dict, rows: bool = True) -> dict:
    """Recovery per second against a boss, the boss's damage per second after mitigation, and the share recovered.
    `rows` False: without the report's two extra readings (no_deflect_share stays the share, no biggest_share), which
    with_boss_recovery doesn't read: SEARCHB6's profile (POE2T6325) found them ~28% of the profiled processor time
    (cProfile inflates Python calls), run at every score (boss_hits.biggest_reading's mean_hits rebuilds every real
    preset's hit tables for the worst-case pinnacle)."""
    # (FIXUP3, an OVERCOUNT of the recovery share; the manager 16 Dec 08:46) a NEGATIVE regeneration ("Lose N Life per
    # second") was summed into its pool's recovery and the pool clamped at 0, so with no other recovery in that pool it
    # was counted neither as a loss nor as negative recovery: now it is the build's own loss (incoming) and the pool's
    # sum reads max(regen, 0) (negative_regen; self_drain reads it the same way)
    raw = stats  # (the further readings below re-read the negative regen themselves)
    negative = negative_regen(stats)
    stats = without_negative_regen(stats)
    taken, hits, deflect = boss_taken(stats)
    own = own_nonhit_loss(stats) + sum(negative.values())  # (MECHC32: your own item's Bleed)
    incoming = sum(taken.values()) + own + boss_ignite_taken(stats)  # (MECHC37: the boss's Ignites on you)
    blood, blood_how = corrupted_blood_taken(stats, taken, hits)  # (MECHD34: 1.0's Corrupted Blood on you)
    incoming += blood
    reins, reins_how = reins_taken(stats, taken, own + boss_ignite_taken(stats), blood)  # (ITEMS11: Reins of the Lord)
    incoming += reins
    parts = {}
    es_room = math.inf  # (MISSING8, U100: ES_LOSS_KEPT's note; stats without the pool keep their reading)
    if "EnergyShield" in stats:
        es_room = es_leaves(stats, taken, hits) + negative["EnergyShield"]
    # (R10 MODEL14, the manager's 11:12 ruling) Mana recovery counts only up to the damage Mind over Matter puts on Mana:
    # the boss's hits PAST Energy Shield (recovery.mom_mana_drain, the same figure the Mana cost cap takes off; PoB's
    # order, CalcDefence 588-620) + MoM x the non-hit loss (own degen, your items' Bleed, the boss's Ignites; PoB puts
    # degens through Energy Shield first too, CalcDefence 3938-3950: split since MODEL15, below).
    # Before: MoM x ALL landed hits, also those Energy Shield took (an OVERCOUNT of the Mana drain, so of Mana's part).
    # (MODEL15, the manager's ruling 4 of 11 Dec 13:21: YES) the non-hit loss now goes through Energy Shield first as
    # the hits do (recovery.past_energy_shield's `nonhit`, one shared function: CalcDefence 3938-3950), so only what
    # bypasses Energy Shield or what its recovery doesn't refill reaches Mind over Matter (before: MoM x all of it)
    # (R10 MODEL16, A67-163: recovery.mom_mana_drain's note) the one shared drain, and only the cost the cap lets the
    # build pay (cost_paid: Mind over Matter's draw first, the casts from what is left, the cap's order); before,
    # the FULL cost came off first and Mana's part was then capped at the drain: the same Mana spent twice
    mom_drain = recovery_module.mom_mana_drain(stats)[0]
    unpaid = 1.0 - (min(max(number(stats.get(COST_CAP_PAID)), 0.0), 1.0) if COST_CAP_PAID in stats else 1.0)
    for pool, (fields, cost) in RECOVERY_POOLS.items():
        back = recoup(stats, taken, pool) + on_block(stats, pool)
        # (R10 MODEL17: MAIN_HIT_INCOME's note) the main's own hits' part at the share of its uses the cap lets it pay
        unmade = unpaid * sum(number(stats.get(f"{MAIN_HIT_INCOME}:{f}")) for f in fields) if unpaid > 0 else 0.0
        net = sum(number(stats.get(f)) for f in fields) + back - unmade - (cost_paid(stats, pool) if cost else 0.0)
        if pool == "Life" and net < 0:
            # (MISSING5, A67-596's second half: an OVERCOUNT) Life Sacrificed past what the pool gets back is Life lost: before,
            # the sum stopped at 0 and the rest (250 a second Sacrificed against 200 regenerated: 50) was charged nowhere
            incoming += min(-net, max(-number(stats.get("LifeSacrificed")), 0.0))
        if pool == "EnergyShield" and ES_OFFERED in stats:
            net += es_offered(stats, taken, hits, net + es_recharge(stats, hits)[0])
        net = max(net, 0.0)
        if pool == "Mana":
            net = min(net, mom_drain)
        if pool == "EnergyShield":  # (MISSING8, U100: a full Energy Shield takes nothing in)
            net = min(net, es_room)
        parts[pool] = net
    recharged, recharging = es_recharge(stats, hits)
    if recharged > 0:  # (it refills only what was lost: at most the incoming damage, and what left Energy Shield)
        parts["Energy Shield recharge"] = min(recharged, incoming, max(es_room - parts["EnergyShield"], 0.0))
    life_back, life_share = life_recharge(stats, hits)
    if life_back > 0:  # (the two recharges together refill at most the incoming damage)
        parts["Life recharge"] = min(life_back, max(incoming - parts.get("Energy Shield recharge", 0.0), 0.0))
    reserved = life_reserved_open(stats, hits)  # (MECHC32: Widow's Reign, Life recovery only after a damage-free window)
    if reserved is not None:
        for key in ("Life", "Life recharge"):
            if key in parts:
                parts[key] *= reserved
    recovery = sum(parts.values())
    share = recovery / incoming if incoming > 0 else float("inf")
    result = {"recovery": recovery, "incoming": incoming, "share": share, "parts": parts, "hits": hits,
              "deflect": 1 - deflect, "no_deflect_share": share, "own_degen": own, "recharging": recharging,
              "life_recharging": life_share, "life_reserved_open": reserved, "corrupted_blood": blood,
              "corrupted_blood_how": blood_how, "reins_blood": reins, "reins_blood_how": reins_how,
              "recharge_stopped": [name for pool, name, field in (("EnergyShield", "Energy Shield", "EnergyShieldRecharge"),
                                                                  ("Life", "Life", "LifeRecharge"))
                                   if number(stats.get(field)) > 0 and own_loss(stats)[pool] > 0]}
    if rows and deflect < 1 and not stats.get("_biggest"):
        bare = boss_recovery({**raw, "DeflectChance": 0, "_biggest": True})
        result["no_deflect_share"] = bare["share"]
    # (MECHC32; the manager's 03:28 ruling) the share with every landed hit at its type's biggest ordinary hit, a harsh
    # bound beside the headline's average hit (boss_hits.biggest_reading; None when no type's biggest differs)
    if rows and not stats.get("_biggest") and (big := boss_hits.biggest_reading(raw)) is not None:
        result["biggest_share"] = boss_recovery(big)["share"]
    if rows and blood > 0:  # (MECHD35, A67-139: the reading without 1.0's Corrupted Blood, beside the headline)
        result["no_blood_share"] = boss_recovery({**raw, NO_BLOOD: True}, rows=False)["share"]
    return result


def life_hit_loss(stats: dict, taken: dict[str, float]) -> float:
    """The boss's hit damage a second that reaches Life: each type's damage after mitigation x its share reaching Life
    (boss_hits.life_reach's headline; all of it without Energy Shield)."""
    return sum(v * boss_hits.life_reach(stats, t)[0] for t, v in taken.items() if v > 0)


def reins_taken(stats: dict, taken: dict[str, float], dot: float, boss_extra: float) -> tuple[float, str]:
    """(ITEMS11) The extra Life lost a second with Reins of the Lord's "Losing Life causes you to gain that much Corrupted
    Blood" (boss_hits.reins_extra_loss, at its worst): the boss's hits reaching Life + `dot` (your own damage over time
    and the boss's Ignites), `boss_extra` the boss's own Corrupted Blood's part (one pool)."""
    if not number(stats.get(boss_hits.CB_GAIN_FIELD)):
        return 0.0, ""
    hit = life_hit_loss(stats, taken)
    return boss_hits.reins_extra_loss(stats, hit + max(dot, 0.0), hit, boss_extra)


def with_life_es(stats: dict) -> dict:
    """LifePlusEnergyShield: maximum Life + maximum Energy Shield, the Life + ES floor's stat (Floors.life_es)."""
    stats["LifePlusEnergyShield"] = number(stats.get("Life")) + number(stats.get("EnergyShield"))
    return stats


# (SEARCH68; COV78's Jarngreipr, the manager 9 Dec 00:34) A model that lowers an attribute requirement PoB can't
# (models.dex_satisfied_requirements: Jarngreipr as Way of the Stonefist transforms it) computes it at a models() pass,
# from the build's sources then. Laid over later readings as it is, a what-if or commit that RAISES the requirement (a new
# gem, a heavier weapon) would read as met: a build that can't use its gear or gems. So the build carries
# {"ReqStr" / "ReqDex" / "ReqInt": (PoB's number it was computed from, the lowered need)} (Build.req_overrides, through
# added_stats under this key), and a reading takes the lowered need only while PoB's own number still equals the one it
# was computed from; otherwise PoB's stands until the next resolve recomputes it (never an unmet requirement read as met).
REQ_OVERRIDES_FIELD = "_req_overrides"
REQ_MATCH = 0.5  # (attribute requirements are whole numbers: "the same number" within rounding)


def with_req_overrides(stats: dict) -> dict:
    for key, pair in (stats.get(REQ_OVERRIDES_FIELD) or {}).items():
        at, lowered = number(pair[0]), number(pair[1])
        if key in stats and abs(number(stats.get(key)) - at) <= REQ_MATCH and lowered < number(stats.get(key)):
            stats[key] = lowered
    return stats


def with_movement(stats: dict) -> dict:
    """MovementSpeedIncrease: the movement speed floor's stat (Floors.movement_speed, THE USER 23 Nov): increased movement
    speed net of armour penalties, (PoB's MovementSpeedMod - 1) x 100; not the fight's Chill- / action-speed-adjusted
    EffectiveMovementSpeedMod. Nothing without the field."""
    if "MovementSpeedMod" in stats:
        stats["MovementSpeedIncrease"] = round((number(stats.get("MovementSpeedMod")) - 1.0) * 100.0, 2)
    return stats


def with_boss_recovery(stats: dict) -> dict:
    """BossRecoveryPercent: the recovery floor's stat (capped at 1000%, also when the boss's hits never land)."""
    stats["BossRecoveryPercent"] = min(boss_recovery(stats, rows=False)["share"] * 100, 1000.0)  # (the share alone)
    return stats


# What PoB is asked for (the flask fields are the search's own, added by Build.extra_stats)
SUSTAIN_FIELDS = sorted({f for cost, recovery in SUSTAIN_POOLS.values() for f in (cost, *recovery)}
                        - ADDED_RECOVERY_FIELDS | set(RECOVERY_INPUTS))  # (recoup reads the boss's hits)
# Clear speed (PLAN.md §5.5). PoB doesn't model it, so this is an estimate, labelled approximate in
# the result: the monster life a build clears per second in a typical map pack. One use reaches
# part of the pack (area, projectiles, chain, pierce, fork); killing what it reaches takes the hits
# its damage needs plus one use's own time; then the build walks to the next pack. While damage is
# the limit this is hit DPS x targets; once each use kills what it reaches, use speed and movement
# speed set the pace. The constants are guesses (confidence: low): they mostly decide where more
# damage stops paying off for clearing.
PACK_SIZE = 8  # monsters in a pack
PACK_RADIUS = 40.0  # PoB units (10 per metre): the circle a pack stands in
# An average pack member: level 80 base life is 31,065 (PoB's monster life table), x1.75 for a
# pack of five normal, two magic (x2) and one rare (x5) monster, and +30% from map modifiers
MONSTER_LIFE = 70_000.0
TRAVEL_SECONDS = 2.0  # walking to the next pack at base movement speed
PIERCE_VALUE = 0.5  # a pierce only finds the enemies standing behind the first
FORK_VALUE = 1.0  # a fork's two projectiles leave at an angle; count one new target
CLEAR_PARTS = ["AreaOfEffectRadius", "ProjectileCount", "ChainMax", "PierceCount", "ForkCountMax", "Speed"]
CLEAR_FIELDS = [*CLEAR_PARTS, *(f"Minion.{f}" for f in CLEAR_PARTS), "EffectiveMovementSpeedMod",
                "LedgerUseShare",  # (R10 MAP4, A67-246: the cap's share of the main's uses, packs.use_share)
                "LedgerCostShare"]  # (MECHR45: the cost caps' own share, packs.FULL_PACE_HITS)


# (SEARCH48; SEARCHD5's b15 hand-back, the manager 29 Nov ~18:30: what still blocks b15's free-main result) A pool that
# pays no Skill cost: Pyromantic Pact's "Gain Infernal Flame instead of spending Mana for Skill costs" (MECHC51 sets
# build.cost_pools_replaced = {pool: why} from the line, recovery.PACT_NO_MANA; Build.added_stats publishes it as
# COST_REPLACED + pool = 1). Before, nothing read it: every b15 start carried a hard "Skill costs: not enough Mana" and
# a Mana sustain share for costs Mana never pays. The cost check skips that pool's warnings (COST_REPLACED_FIELDS: its
# flat and its %-of-unreserved costs, both Skill costs) and sustain skips its share. Infernal Flame's own price (the
# self-hit at its maximum, recovery.pact_self_hit) is counted where MECHC51 put it, not here.
COST_REPLACED = "CostPoolReplaced"
COST_REPLACED_FIELDS = {"Mana": ("ManaCostWarningList", "ManaPercentCostPercentCostWarningList"),
                        "Life": ("LifeCostWarningList", "LifePercentCostPercentCostWarningList")}


def cost_replaced(stats: dict, pool: str) -> bool:
    """Whether `pool` pays no Skill cost in this build (COST_REPLACED's note)."""
    return number(stats.get(COST_REPLACED + pool)) > 0


# (POBAFIX3; THE MANAGER'S RULING, 10 Dec 06:39, binding, granted from SEARCH: r10/shared_functions.tsv) "in the FLOORS
# (sustain / recovery / defence), a line gated by a part-time state adds NO BENEFIT whichever way the gate points ('while
# X' or 'while NOT X'), and every part-time COST counts ... The headline (DPS) keeps weighing each box at its share."
# The floors were read with every part-time box OFF (Search.floor_without), and for a box PoB also reads NEGATED (its
# Condition tag with neg = true) the off state turns those lines ON: The Black Doubt's "While not on Full Life, Sacrifice
# 10% of maximum Mana per Second to Recover that much Life" (ModParser 2565) gave the Life floors its Life all fight. Now
# each floor is read at its WORST over the states (Objective.deficits, as run.floors_at_full_uptime already did): the
# build as it is (every box on: a negated line's benefit off, a "while X" cost on), every box off (a "while X" benefit
# off, a negated cost on: "Cannot Regenerate Mana if you haven't dealt a Critical Hit Recently"), and, when the build holds
# a negated line on some of its part-time boxes but not all, the two mixed states (Search.floor_without: the negated
# boxes on and the rest off, every benefit off; the reverse, every cost on). Over those four states every pairing of a
# "while X" line and a negated line on two boxes meets its floor in the state the ruling asks for (benefit + benefit:
# the first mixed state; cost + cost: the second; "while X" cost + negated benefit: as it is; "while X" benefit +
# negated cost: all off). Left (LOW, said): ONE box carrying a "while X" line and a "while not X" line on the same floor
# whose wanted states conflict (a "while on Full Life" cost beside a "while not on Full Life" benefit) reads the worse
# of its two states, neither of which has the cost without the benefit.
# The lines, by the box they negate: PoB's negated Condition patterns (ModParser 1797-2083, 2565, 4407-4409, 5129, 5162,
# 5253, 5698, 3182, 1879; ModCache's 37 data lines over 12 conditions, POBAFIX3's report (a)), for the boxes the search
# can make part-time (conditions.CONDITIONS with a share; the flask slots). (checked: every `neg = true` Condition /
# ActorCondition tag in ModParser.lua and ModCache.lua, v0.23.1; boxes PoB negates that the search never makes part-time:
# LowLife / LowMana (weigh_life's choice), StunnedRecently, KilledRecently, AttackedRecently, Cursed, Blinded,
# HaveIronReflexes and the other keystone flags; the one enemy-side negation, "against enemies that are affected by no
# elemental ailments" (ModParser 2157), is DPS only.) Our own text readers of negated lines ("Deflected no Hits Recently",
# recovery.deflect_rested_row) are rows already kept out of the floors.
NEGATED_BOX_LINES = {
    "conditionFullLife": re.compile(r"\b(?:while|when) (?:you are )?not on full life\b", re.I),
    "conditionFullEnergyShield": re.compile(r"\b(?:while|when) (?:you are )?not on full energy shield\b", re.I),
    "conditionHaveEnergyShield": re.compile(r"\b(?:while|if) you have no energy shield\b", re.I),
    "conditionBeenHitRecently": re.compile(r"\bhave ?(?:n[o']t|not) been hit (?:by an attack )?recently\b"
                                           r"|\btaken no damage from hits recently\b|\bhaven't taken damage recently\b", re.I),
    "conditionCritRecently": re.compile(r"\bhaven't (?:crit|dealt a critical hit) recently\b", re.I),
    "conditionSkillCritRecently": re.compile(r"\bhaven't (?:crit|dealt a critical hit) recently\b", re.I),
    "conditionBlockedRecently": re.compile(r"\b(?:haven't|have not) blocked recently\b", re.I),
    "conditionGainedPowerChargeRecently": re.compile(r"\bhaven't gained a power charge recently\b", re.I),
    "conditionConsumedCorpseRecently": re.compile(r"\bhave ?(?:n[o']t|not) consumed a corpse recently\b", re.I),
    "conditionShocked": re.compile(r"\bwhile not ignited, frozen or shocked\b", re.I),
    "conditionIgnited": re.compile(r"\bwhile not ignited, frozen or shocked\b", re.I),
}
NEGATED_FLASK_LINE = re.compile(r"\bwhile under no flask effects\b", re.I)  # (PoB's UsingFlask, ModParser 1879)


def negated_boxes(names, texts: list[str], flask_prefix: str = "flaskSlot:") -> set[str]:
    """The part-time effects among `names` whose OFF state turns on a line the build holds (NEGATED_BOX_LINES' note):
    a box PoB reads negated, or a flask slot when the build holds "while under no flask effects"."""
    lowered = [str(t) for t in texts or ()]
    flaskless = any(NEGATED_FLASK_LINE.search(t) for t in lowered)
    return {name for name in names
            if (name in NEGATED_BOX_LINES and any(NEGATED_BOX_LINES[name].search(t) for t in lowered))
            or (flaskless and str(name).startswith(flask_prefix))}


def penalty_deficits(penalties: list, stats: dict) -> list[tuple[str, float, bool | None]]:
    """Objective._deficits' floors part: (label, normalized deficit, hard) of each floor (a constraints.Penalty) that `stats`
    miss. Its own function since a finished build's saved stats are judged by an edited request's floors too, with no
    Objective at hand (UI10: known_build.judged)."""
    found: list[tuple[str, float, bool | None]] = []
    for penalty in penalties:
        size = penalty.floor
        if penalty.stat in PERCENT_FLOOR_STATS and graded():  # (SEARCHB14: a percent floor's gap in points)
            size = max(size, GRADE_PERCENT_SCALE)
        amount = max(0.0, penalty.floor - number(stats.get(penalty.stat))) / max(size, 1.0)
        if amount > 0:
            found.append((penalty.label, amount, None if getattr(penalty, "soft", False) else False))
        # A resistance floor above the maximum can't be met by any amount of resistance, so it counts as fully short
        # on top: else a modifier that trades maximum for resistance wins every single-item trial. 2b75e, 9 Nov:
        # a Rune of the Prism (+20% to all Elemental Resistances, -10% to all Maximum) held fire at a 70% maximum
        # under the 72% floor from the first result to the last; taking it out alone cost 20% (POE2T294)
        top = maximum_resist(stats, penalty.stat)
        if top is not None and top < penalty.floor:
            found.append((f"Maximum {penalty.label}", 1.0 + (penalty.floor - top) / max(penalty.floor, 1.0), False))
    return found


def worst_deficits(judge: Callable[[dict], list], stats: dict, deltas: list[dict]) -> list[tuple[str, float, bool | None]]:
    """`judge(stats)`'s shortfalls, each at its worst over the build as it is and the build without the effects it keeps up
    for part of the fight only (Objective.floor_deltas; POBAFIX3, Objective.deficits' note)."""
    if not deltas:
        return judge(stats)
    return worst_per_floor(judge(stats), [judge({**stats, **{k: number(stats.get(k)) + d for k, d in off.items()}})
                                          for off in deltas])


def worst_per_floor(found: list[tuple[str, float, bool | None]],
                    others: list[list[tuple[str, float, bool | None]]]) -> list[tuple[str, float, bool | None]]:
    """Each floor at its worst over the states (NEGATED_BOX_LINES' note): one entry per label, the largest shortfall."""
    worst: dict[str, tuple[str, float, bool | None]] = {}
    for entries in (found, *others):
        for entry in entries:
            if entry[0] not in worst or entry[1] > worst[entry[0]][1]:
                worst[entry[0]] = entry
    return list(worst.values())


# (MECHBB4; COV76's bt2 (c), MECH-C's hook granted) The share of the main skill's per-second cost (PoB's cost x Speed)
# the build really pays: a totem main re-places its totems only as they expire (models.totems_kept, totem_cost_share;
# Build.added_stats publishes it below 1). Absent: 1.
MAIN_COST_SHARE = "MainCostShare"
# (MECHBB4) the Mana a second a main the totem USES (Shockwave Totem's slam) costs the player in placing the totems it
# keeps up (Assumptions.mana_cap: the summoner's cost a placement x the placements a second): PoB's main skill holds none
TOTEM_PLACING_MANA = "TotemPlacingManaPerSecond"
# (R10 MODEL16, AUDIT82 A67-163) the share of the main's costs the Mana cost cap lets the build pay (Assumptions.
# cost_scale: its casts slowed to what its pools pay, a DPS MORE line, so PoB's cost fields stay at the full pace;
# Build.added_stats publishes it below 1). Absent: 1.
COST_CAP_PAID = "CostCapPaidShare"
# (SEARCHB29; the manager 12 Dec 06:08, job 1: "when a NAMED main is held unpayable by the cost cap (x0; MODEL17-19's
# held_cost_cut), steer the gear / passive / support search toward making it payable (Mana, cost reduction, recovery)
# instead of delivering a failed request") The cost cap's GAP on a named main it holds at x0 (Assumptions.mana_cap,
# assumptions.payable_gap: the binding pool's (spend - income) / spend, >= 1 there; Build.added_stats publishes it, absent
# otherwise). Why: at x0 the cap's DPS line is "100% less", so every change that raises the pool's income or cuts the cost
# but doesn't yet cover the whole spend scored the SAME (the main's DPS stays 0): the score was flat and no gear, passive
# or support step could see a way toward paying the main. The gap gives that slope: a SOFT floor (hard None: it costs the
# score as soft floors do, never makes a build infeasible, never counts in a shortfall), log1p(gap) so a -4,556/s income
# (FINALIZE7's Arc under Mind over Matter) doesn't swamp every other floor. Gone once the main is paid at all (x > 0):
# from there its own DPS is the slope. POE2_SEARCH_PAYABLE_STEER=0: off (no field published, no floor).
COST_CAP_GAP = "CostCapGapShare"
# (SEARCHB35, BUILDTEST12's F43) what the boss's damage takes a second from the Mana / Life that pays the main's costs, as
# the cost cap reads it (Assumptions.mana_cap: Mind over Matter's hits on Mana, recovery.mom_cost_drain's bound, the
# damage over time in full; MODEL24's Life drain for a Life-cost main), as f"{COST_CAP_DRAIN}:{pool}" (Build.added_stats;
# absent: none). sustain reads it off the pool's recovery: before, 'Skill costs sustained' read bt23's 52.1 Mana regen
# against 91.7 cost (57%, ok) while the cap, after 38.3/s of Mind over Matter's hits, held Arc to x0.165 (POE2T33821)
COST_CAP_DRAIN = "CostCapDrain"
# (MISSING11, U205, an OVERCOUNT of every change that brings Mana) That drain is what the hits FIND in the pool (recovery.mom_cost_drain:
# at most what comes in), so it grows with the income. sustain took it as fixed: where the hits take all the Mana, a what-if's extra Mana
# read as reaching the skills whole. On the gloom swarm's build Clarity I lifted the sustain floor by itself (+6.0), was kept, came back as
# +0.0 once settled, and every support after it "grew" the same shortfall (Mana again), so its sockets stayed empty (POE2T38740). Now the
# drain's own inputs go with it, as f"{COST_CAP_DRAIN}:{pool}:{name}" (DRAIN_FLOW's order; Assumptions.mana_cap), and sustain asks the same
# function again at the income it reads. "read": the recovery it was made at, summed as sustain sums it. Absent: the drain as it stands
DRAIN_FLOW = ("read", "drain", "income", "cost", "hits", "steady", "burst", "lit")
PAYABLE_LABEL = "Skill costs: the named main skill's pools pay none of its uses"
# (R10 MODEL17, assumptions.COST_CUT_READERS) the part of each recovery field a second the main's own hits make
# (build.recovery_main_hits, recovery.MAIN_HIT_TAGS: read at the full pace, which the cost cap's cost_pace needs), as
# f"{MAIN_HIT_INCOME}:{field}", published only while the cap pays below 1: boss_recovery keeps only the paid share of it
# (a main held at x0 makes none of it: FINALIZE7's Arc and its Life Remnants)
MAIN_HIT_INCOME = "MainHitIncome"


def own_nonhit_loss(stats: dict) -> float:
    """The build's own loss a second that isn't a boss hit: its degen (TotalBuildDegen) + its own items' Bleed
    (self_bleed_taken; MECHC32), boss_recovery's `own` (the boss's Ignites are nonhit_split's)."""
    return max(number(stats.get(BUILD_DEGEN)), 0.0) + self_bleed_taken(stats)


def cost_paid(stats: dict, pool: str) -> float:
    """(R10 MODEL16, A67-163: recovery.mom_mana_drain's note) a pool's skill cost a second the build really pays: PoB's
    cost field x MAIN_COST_SHARE (+ TOTEM_PLACING_MANA for Mana), x the share the cost cap lets it pay (COST_CAP_PAID),
    the cap having taken Mind over Matter's drain off first. boss_recovery and recovery.black_doubt_cap net this."""
    field = {"Mana": "ManaPerSecondCost", "Life": "LifePerSecondCost"}.get(pool)
    if field is None:
        return 0.0
    share = number(stats.get(MAIN_COST_SHARE)) if MAIN_COST_SHARE in stats else 1.0
    capped = min(max(number(stats.get(COST_CAP_PAID)), 0.0), 1.0) if COST_CAP_PAID in stats else 1.0
    return (max(number(stats.get(field)), 0.0) * share
            + (number(stats.get(TOTEM_PLACING_MANA)) if pool == "Mana" else 0.0)) * capped


def cost_drain(stats: dict, pool: str, back: float) -> float:
    """What the boss's damage takes a second from the `pool` that pays the costs, at the recovery `back` (DRAIN_FLOW's note)."""
    rest = max(number(stats.get(f"{COST_CAP_DRAIN}:{pool}")), 0.0)
    if rest <= 0 or f"{COST_CAP_DRAIN}:{pool}:read" not in stats:
        return rest
    flow = {name: number(stats.get(f"{COST_CAP_DRAIN}:{pool}:{name}")) for name in DRAIN_FLOW}
    if abs(back - flow["read"]) < 1e-9:
        return rest
    from builder.search import recovery

    return recovery.mom_cost_drain(flow["drain"], flow["income"] + back - flow["read"], flow["cost"], flow["hits"], flow["steady"],
                                   burst=(flow["burst"], flow["lit"]) if flow["lit"] > 0 else None)[0]


def sacrifice_yields(stats: dict, pool: str) -> float:
    """(U820: mana_curve.STANDS' note) The Life a second that your skills Sacrifice and your skill costs still get: what has come back since
    the last cast pays the next one, and a Sacrifice takes from the rest ("cannot reduce you below 1 Life", KeywordPopups Sacrifice)."""
    from builder.search import mana_curve

    return max(-number(stats.get("LifeSacrificed")), 0.0) if pool == "Life" and mana_curve.STANDS else 0.0


def sustain(stats: dict) -> tuple[float, str | None]:
    """The lowest share of a pool's per-second skill cost that recovery covers (1.0 = all), and
    the pool. A pool that pays no Skill cost (cost_replaced) is left out. (MECHBB4) The cost x MAIN_COST_SHARE."""
    worst, pool_name = 1.0, None
    back = hit_recovery_rates(stats)
    paid = number(stats.get(MAIN_COST_SHARE)) if MAIN_COST_SHARE in stats else 1.0
    for pool, (cost_field, recovery_fields) in SUSTAIN_POOLS.items():
        cost = number(stats.get(cost_field)) * paid + (number(stats.get(TOTEM_PLACING_MANA)) if pool == "Mana" else 0.0)
        if cost > 0 and not cost_replaced(stats, pool):
            # (SEARCHB35, F43: COST_CAP_DRAIN's note) less what the boss's damage takes from the pool, as the cap reads
            income = sum(number(stats.get(f)) for f in recovery_fields) + back[pool] + sacrifice_yields(stats, pool)
            share = max(income - cost_drain(stats, pool, income), 0.0) / cost
            if share < worst:
                worst, pool_name = share, pool
    return worst, pool_name


# (SEARCH73; TRAIN176B's 19147 via the manager 10 Dec 20:59: "any cost the build can't pay") A per-second cost the build
# can't keep up. PoB's cost check (Calcs.lua 545-560; cost_short here) reads one use's cost (LifeCost, ManaCost ...)
# against the pool; a channelled skill's cost is per second (LifePerSecondCost, CalcOffence 6217), which no PoB check
# reads. 19147's 2b75d delivered Resonating Shield (channelled) with The Covenant ("Skills Gain 100% of Mana Cost as
# Extra Life Cost") on Chaos Inoculation (KeywordPopups: "Maximum Life is 1"): 91 Life a second from 1 Life, no Life
# recovery, and PoB warned nothing (POE2T16997, real PoB: every per-use cost 0, warnings []). The rule: the main skill's
# per-second cost from a pool (x MAIN_COST_SHARE) is unpayable when the pool's unreserved amount plus what the build
# regains in it in one second (the sustain fields and hit recovery) is under it: a hard limit, like PoB's per-use
# warning. The one-second window is an ASSUMPTION (MEDIUM-LOW: how often a channel takes its cost isn't in the data);
# the game rule for a Life cost above current Life is UNVERIFIED in the game's own words (checked: KeywordPopups for
# Chaos Inoculation / Blood Magic, the patch-notes archive 0.1.0-1.0.0 for "life cost" / "enough life", poe2db's Chaos
# Inoculation / The Covenant / Blood Magic pages: none says; poe2wiki refused the fetch); PoB's own per-use rule (a cost
# above the pool can't be used) is the model applied. Energy Shield paying a cost (ESPerSecondCost) is not read here
# (Energy Shield protects Mana adds Energy Shield to Mana's pool, as cost_short does). Only the MAIN skill's costs are in
# a what-if's output: a side skill's per-second cost isn't checked. POE2_SEARCH_UNPAYABLE_COST=0: off.
UNPAYABLE_COST = os.environ.get("POE2_SEARCH_UNPAYABLE_COST", "1") != "0"
# (AUDIT75 A67-115 via the manager 10 Dec 22:03) PoB fills the per-second cost for ordinary per-use skills too (one use's
# cost x uses a second, CalcOffence 6183-6217): a build whose every use is affordable (200 Mana, 30 regen, 20 a use at 12
# uses a second) isn't unpayable, only unsustained, which the sustain score already weighs. So a pool whose PER-USE cost
# is above 0 is skipped: PoB's per-use check (cost_short) covers it; this guard is for costs that check can't see (a
# channelled skill's, per second only: 19147's LifeCost 0 / LifePerSecondCost 91).
UNPAYABLE_POOLS = {"Life": ("LifePerSecondCost", "LifeUnreserved", "LifeCost"),
                   "Mana": ("ManaPerSecondCost", "ManaUnreserved", "ManaCost")}


def unpayable_per_second(stats: dict) -> list[tuple[str, float]]:
    """[(pool, shortfall share of the cost)] for each pool whose main-skill per-second cost one second of the pool and
    its recovery can't pay (UNPAYABLE_POOLS' note). Read only when the stats carry both fields."""
    if not UNPAYABLE_COST:
        return []
    paid = number(stats.get(MAIN_COST_SHARE)) if MAIN_COST_SHARE in stats else 1.0
    back = None
    out = []
    for pool, (cost_field, pool_field, use_field) in UNPAYABLE_POOLS.items():
        if cost_field not in stats or pool_field not in stats or cost_replaced(stats, pool):
            continue
        if number(stats.get(use_field)) > 0:
            continue  # (A67-115: a per-use cost: PoB's per-use check and the sustain score cover it)
        cost = number(stats.get(cost_field)) * paid
        if cost <= 0:
            continue
        have = number(stats.get(pool_field))
        if pool == "Mana" and number(stats.get("EnergyShieldProtectsMana")):
            have += number(stats.get("EnergyShield"))
        if back is None:
            back = hit_recovery_rates(stats)
        regained = sum(number(stats.get(f)) for f in SUSTAIN_POOLS[pool][1]) + back[pool] + sacrifice_yields(stats, pool)
        if have + regained < cost:
            out.append((pool, (cost - have - regained) / cost))
    return out


# (FIXUP3; PARSE6's question via the manager 16 Dec 07:22: an OVERCOUNT of viability) A build that hurts ITSELF faster
# than it recovers dies with no boss in the room: PARSE6's Hand of Weeping Black probe character took -303 Life a second
# from its own item at 1,024 EHP and its score didn't drop. Before, the only floor reading the build's own loss was the
# recovery floor (BossRecoveryPercent), OFF unless the request sets it (schema.recovery: None by default), so nothing
# weighed it (checked: every deficit in Objective._deficits; boss_recovery's readers in builder/search: gems.py's
# what-if, run.py's report, inner.py's report; git grep of own_loss / own_nonhit_loss over every local lane tip: only
# parse-3 and meta-1 read them, neither in a floor). The rule: the build's own non-hit loss a second
# (own_nonhit_loss: PoB's TotalBuildDegen, its own items' Bleed, the per-event self damage averaged in it; and a
# NEGATIVE Life / Energy Shield regeneration, where PoB puts a "Lose N Life per second" line) against its
# recovery from EVERY source boss_recovery counts (regeneration, leech, on-hit, the added recovery: flasks, Remnants and
# the other on-kill / on-use gains Build.added_stats gives, Energy Shield / Life recharge where the own loss lets them
# run, Mind over Matter's Mana; less what Life costs take: memory recovery-every-source), with the boss's hits taken out,
# so only the build's own damage is weighed. Energy Shield's recovery covers only the loss on Energy Shield; what it
# can't hold spills to Life. Short = the share of the own loss left over, a request-style floor (hard False: priced,
# reported in the result's deficits, never a silent rejection). Not counted (UNVERIFIED whether the game applies them
# to damage over time): Recoup of the build's own damage over time; a source that would cover the gap and isn't modelled
# leaves the shortfall REPORTED (the label), not dropped. POE2_SEARCH_SELF_DRAIN=0: off.
# (MISSING8, U101: an OVERCOUNT of viability) Life the build SACRIFICES a second (LifeSacrificed: Extraction, Sacrificial
# Offering, Guatelitzi's Ablation, Demon Stitcher, Citaqualotl's Thesis, Blood Sacrifice, Self Sacrifice) is weighed too: no
# cost check reads it (it is no Life cost), so a build that Sacrificed 2,500 Life a second and got 500 back passed. It can't
# kill ("cannot reduce you below 1 Life", KeywordPopups Sacrifice), but at 1 Life the next hit does, and there is nothing left
# to Sacrifice, so the skill stops giving what it gives. Not counted: the Life you start with (it pays the first uses).
SELF_DRAIN = os.environ.get("POE2_SEARCH_SELF_DRAIN", "1") != "0"
SELF_DRAIN_LABEL = ("Self-damage: the build loses more Life / Energy Shield a second to its own damage and sacrifices than it "
                    "recovers")


def self_drain(stats: dict) -> tuple[float, dict]:
    """(share of the build's own non-hit loss a second its recovery can't cover, the reading) with no boss hit landing
    (SELF_DRAIN's note). (0.0, {}) without an own loss or with the switch off."""
    degen = own_nonhit_loss(stats)
    # (real PoB POE2T30319: "Lose 303 Life per second" is LifeRegenRecovery -303, TotalBuildDegen empty) a negative
    # regeneration is the build's own loss too; boss_recovery's pool sum clamps it at 0, so it is taken out of the sum
    # here and weighed as loss on its own pool
    negative = negative_regen(stats)
    sacrificed = max(-number(stats.get("LifeSacrificed")), 0.0)  # (MISSING8, U101)
    own = degen + sum(negative.values()) + sacrificed
    if not SELF_DRAIN or own <= 0:
        return 0.0, {}
    calm = {**without_negative_regen(stats), **{f"{t}TakenHit": 0.0 for t in RECOVERY_DAMAGE_TYPES},
            ES_LOSS_KEPT: negative["EnergyShield"], "LifeSacrificed": 0.0}
    parts = boss_recovery(calm, rows=False)["parts"]
    es_all, life_all = nonhit_split(calm, degen)
    es_boss, life_boss = nonhit_split(calm, 0.0)  # (the boss's Ignites on you: not the build's own damage)
    es_loss = max(es_all - es_boss, 0.0) + negative["EnergyShield"]
    life_loss = max(life_all - life_boss, 0.0) + negative["Life"] + sacrificed
    es_back = parts.get("EnergyShield", 0.0) + min(parts.get("Energy Shield recharge", 0.0), es_loss)
    life_back = (parts.get("Life", 0.0) + min(parts.get("Life recharge", 0.0), life_loss)
                 + parts.get("Mana", 0.0))  # (Mind over Matter: its Mana part is already capped at the drain)
    left = life_loss + max(es_loss - es_back, 0.0) - life_back
    # (U413) a Dark Pact on your own Life takes a share of what you HAVE: it settles at what the recovery leaves and can't outrun it (the
    # Life it keeps you short of comes off the biggest hit you survive, models.MAIN_LIFE_MISSING)
    left -= min(max(left, 0.0), number(stats.get(MAIN_SACRIFICED)))
    reading = {"own": own, "on_es": es_loss, "on_life": life_loss, "es_back": es_back, "life_back": life_back,
               "net": -left}
    return (min(left / own, 1.0) if left > 0 else 0.0), reading


# Fields only an EHP pass fills in; gem what-ifs skip that pass and keep the build's values
EHP_FIELDS_PREFIXES = ("PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken",
                       "LightningMaximumHitTaken", "ChaosMaximumHitTaken")


def number(value: object) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182: a skill's reading keeps where it came from)
        return value
    if isinstance(value, (int, float)):
        return float(value)
    if value in ("inf", "-inf"):
        return float(value)
    return 0.0


def per_second(stats: dict, prefix: str = "") -> float:
    """The main skill's (or with prefix "Minion.", the minion's) CombinedDPS, per second. For a ShowAverage skill PoB
    builds CombinedDPS as (AverageDamage [+ per-use Impale]) x cull x the boss's Life-reservation multiplier, with no
    damage over time (CalcOffence.lua 6265-6470); per second it is what PoB builds for every other skill, TotalDPS (=
    AverageDamage x use rate x DPS multiplier) plus TotalDotDPS, under the same cull and reservation multipliers. Impale
    stays per use, as PoB's Full DPS has it (Calcs.lua harvests ImpaleDPS as it is)."""
    combined = number(stats.get(prefix + "CombinedDPS"))
    # (R10 MECH148: a ShowAverage skill that doesn't Hit has no per-use damage left, CombinedDPS 0 by the bridge's
    # setNoHitDamage: its damage over time is still counted)
    if number(stats.get(prefix + "ShowAverage")) != 1 or (combined <= 0 and not number(stats.get(prefix + "LedgerNoHit"))):
        return combined
    scale = max(number(stats.get(prefix + "CullMultiplier")), 1.0) * (number(stats.get(prefix + "ReservationDpsMultiplier")) or 1.0)
    hits = number(stats.get(prefix + "TotalDPS")) - number(stats.get(prefix + "AverageDamage"))
    return max(combined + scale * (hits + number(stats.get(prefix + "TotalDotDPS"))), 0.0)


CULL_ENTRY = "Full Culling DPS"  # PoB's Full DPS entry for Culling Strike (Calcs.lua 479-482), x Objective.cull_scale
# (MECHR10, the manager 19:55 item 1; an OVERCOUNT in Full DPS, how finalists are scored) PoB's Full DPS puts a skill's
# hits in its own named entry (out.TotalDPS) and EVERY skill's plain damage over time in one pooled, unnamed "Full DoT
# DPS" entry (Calcs.lua mergePass: out.TotalDot x dotScale; 462-476). The player-time ledger (models.player_time_ledger)
# scales the main skill by its NAME (press_scales[main]: the time the pressed Full DPS groups leave it, + the objective's
# busy given back, which dps() takes off main_dps, DoT included), so the main's own plain DoT kept its whole rate while
# the presses took the time: real PoB POE2T30186, Incinerate (all DoT) with Fireball pressed at 2/s held 0% of the
# fight by the ledger yet kept 12.4 of its 110.8. Now the main's own PLAIN DoT (PoB's TotalDot, at most the entry;
# TotalDotDPS also holds its ailments, which have their own entries) takes the ledger's time in the pooled entry too:
# - a DoT with a duration is up min(1, Duration x uses x s) of the fight at the ledger's share s (the bridge's
#   DERIVED.owndot already added TotalDot x (min(1, Duration x uses) - 1) at PoB's full rate, so only the difference
#   is added; Assumptions publishes Duration x uses x its use-cut share as objective.main_dot_reach, a round behind);
# - one with none (a channel: Incinerate) is up only while used: linear in s;
# - plus the give-back on the named entry (the objective's busy and the deducted presses, scale - s).
# Outside Full DPS, dps() cuts the main's whole per_second (its DoT too) linearly by MAIN_TIME: for a DoT with a
# duration that is an UNDERCOUNT where the presses leave it enough uses to stay up (MECHR11: Objective.main_dot_time).
# (MECHR11) The pressed side groups' plain DoT in the entry takes their granted uses the same way (models.SIDE_DOT,
# Objective.pooled_side_dot); the main's and theirs together never take more than the entry.
# POE2_SEARCH_POOLED_DOT_MAIN=0: the main's off; POE2_SEARCH_POOLED_DOT_SIDE=0: the side groups' off.
POOLED_DOT = "Full DoT DPS"
POOLED_DOT_MAIN = os.environ.get("POE2_SEARCH_POOLED_DOT_MAIN", "1") != "0"
POOLED_DOT_SIDE = os.environ.get("POE2_SEARCH_POOLED_DOT_SIDE", "1") != "0"
MAIN_DOT_TIME = os.environ.get("POE2_SEARCH_MAIN_DOT_TIME", "1") != "0"  # (MECHR11: Objective.main_dot_time; =0 off)


# (MECHR50 row 1; REFBUILD3 M-O0, an OVERCOUNT of the main's SHARE, not of the headline) The player-time ledger gives
# the main skill's press scale back the objective's busy (models._player_time_ledger: own = base + objective + paid),
# because Objective.dps takes main_dps x busy off Full DPS again: the headline nets to the main's own share. The
# by-source readers (inner.dps_sources, involvement.entry_rows: the share table and the named-main involvement floor)
# applied the scale but never took the busy off, so the main's entries read x(1 + busy): Tear Through Reality x1.133 at
# the press round and x1.507 after a finish pass on a private build (real PoB POE2T35601: busy 0.1331 = press_busy;
# Full DPS + what is rescaled - main_dps x busy + what is added = the headline; the main's entries, Ignite and hits,
# add up to main_dps). Now each of the main's Full DPS entries (its own name, or its source: its
# ailments) shows its scaled DPS less its raw DPS x busy, as dps() counts it. Switch: POE2_SOURCES_BUSY_OFF=0.
SOURCES_BUSY_OFF = os.environ.get("POE2_SOURCES_BUSY_OFF", "1") != "0"
# (U222, an OVERCOUNT of up to x2, for a main counted more than once; an UNDERCOUNT for one a model cuts) What is taken off again is
# what was given back. The ledger's give-back is a scale on the main's entry, so it grows with the entry's own scale (entry_scales: ten
# minions x10, a model's cut x0.5) and count; what dps() took off was main_dps x busy, one minion's, uncut. POE2T38588 (Cackling
# Companions, x10, beside a pressed Ritual Sacrifice, busy 1.0): the entry read 574 without the press and 1,090 with it, x1.9 =
# (10 x 2 - 1) / 10. Now each own entry gives up its raw DPS x busy x its count and scale. Where both are 1, nothing moves.
# POE2_BUSY_OWN_SCALE=0: as before.
BUSY_OWN_SCALE = os.environ.get("POE2_BUSY_OWN_SCALE", "1") != "0"


def own_entry(objective, entry: dict) -> bool:
    """Whether a Full DPS `entry` is the main skill's own: by its name, or an ailment's by its source."""
    main = getattr(objective, "main_entry", None)
    return bool(main) and (entry.get("source") == main or (entry.get("name") == main and not entry.get("source")))


def own_scale(objective, entry: dict) -> float:
    """What a model multiplies `entry` by beside the ledger's press scale (entry_scales; 1 with none, or BUSY_OWN_SCALE off)."""
    scales = (getattr(objective, "entry_scales", None) or {}) if BUSY_OWN_SCALE else {}
    return max(number(scales.get(entry.get("name"), 1.0)), 0.0)


def busy_off(objective, stats: dict, busy: float) -> float:
    """What the objective's `busy` share of the fight takes off Full DPS: the main skill's DPS x busy, each of its own entries at its
    count, scale and moving cut, as Objective.rescaled counts them (BUSY_OWN_SCALE's note)."""
    off = main_dps(stats) * busy
    if busy <= 0 or not BUSY_OWN_SCALE:
        return off
    moving = getattr(objective, "moving_scales", None) or {}
    for e in stats.get("SkillDPS") or []:
        if own_entry(objective, e):
            whole = entry_count(e.get("count")) * own_scale(objective, e) * moving.get((e.get("name"), e.get("source")), 1.0)
            off += number(e.get("dps")) * busy * (whole - 1.0)
    return off


def pooled_dot_change(objective, stats: dict, entry: dict) -> float:
    """(ROLES18, an OVERCOUNT in the shares, not in the headline) What the player-time ledger changes in PoB's pooled "Full DoT
    DPS" `entry` (POOLED_DOT's note): the main's plain DoT and the pressed side groups', together never more than the entry
    holds; 0 for any other entry. dps() took it off, but the by-source readers (inner.dps_sources, involvement.entry_rows)
    showed the entry whole: Fireball beside a Flame Wall its Mana pays 1 of 1,000 presses for (POE2T37501), 32.8 DPS listed
    of a 35.1 total that doesn't hold it, so the main skill's share read about half and the unpaid wall's the other half."""
    if entry.get("name") != POOLED_DOT or not getattr(objective, "press_scales", None):
        return 0.0
    main = Objective.pooled_main_dot(objective, stats, entry) if POOLED_DOT_MAIN else 0.0
    side = Objective.pooled_side_dot(objective) if POOLED_DOT_SIDE else 0.0
    return max(main + side, -number(entry.get("dps")) * entry_count(entry.get("count"))) if side < 0 else main


def busy_back(objective, entry: dict) -> float:
    """(MECHR50 row 1: SOURCES_BUSY_OFF's note) What dps() takes off a Full DPS `entry` for the objective's busy: its raw
    DPS x busy x its count and scale (U222) where it is the main skill's own entry (own_entry), else 0."""
    if not SOURCES_BUSY_OFF or not getattr(objective, "full", False) or not own_entry(objective, entry):
        return 0.0
    busy = objective.busy() if callable(getattr(objective, "busy", None)) else 0.0
    return number(entry.get("dps")) * entry_count(entry.get("count")) * own_scale(objective, entry) * max(number(busy), 0.0)


def nothing_counted(stats: dict) -> bool:
    """(SEARCHB48; the manager, 22 Dec 20:18: "a build whose sources are empty scores 0"; an OVERCOUNT) PoB's Full DPS was
    read and holds nothing: no skill the build counts deals damage. The main group's selected skill took its place until
    then, whatever that was: POE2T37277 delivered 2,126 DPS, an Elemental Discharge PoB rates as used nonstop and our model
    at 0, with no damage source listed. PoB writes the field for every committed build, 0 included (Calcs.lua 526-530); a
    what-if on a build with nothing in Full DPS has no such field (Calcs.lua 100-104, 136), and the main skill's own DPS
    stands in there: what Full DPS would read once the change is made, as the main group is always in it
    (Search.include_in_full_dps)."""
    return stats.get("FullDPS") is not None and number(stats["FullDPS"]) <= 0


def main_dps(stats: dict) -> float:
    return max(per_second(stats), per_second(stats, "Minion."))


CLEAR_PRESS_TIME = os.environ.get("POE2_CLEAR_PRESS_TIME", "1") != "0"  # (MECHR67, D42: Objective.clear_damage)
USE_SHARE = "LedgerUseShare"  # (the bridge's share of the main's uses its cost cap / Combo cuts leave: [0, 1], nil 1)


def use_share(stats: dict, prefix: str = "") -> float:
    """(R10 MAP4; AUDIT91 A67-246 / AUDIT92 A67-259) The share of PoB's uses a second the main skill really makes under
    the search's cuts on its USES (the cost cap, Assumptions.mana_cap; the Combo / walking share): the bridge's
    LedgerUseShare. The cap reaches the clear's damage already (a "DPS" MORE line PoB holds), but PoB's Speed stays
    uncut, so a capped build's time a use read too short and its clear score high. A minion main ("Minion." prefix) isn't
    capped (Assumptions.mana_cap's docstring): 1; nil (no cut) reads 1."""
    value = (stats or {}).get(USE_SHARE)
    if prefix or value is None:
        return 1.0
    return min(max(number(value), 1e-6), 1.0)


def clear_estimate(stats: dict, damage: float) -> dict:
    """Clear speed from a build's damage per target and the main skill's reach (module constants):
    the score (monster life cleared per second) and the parts behind it."""
    # A minion skill's reach and speed are the minion's; movement is always the player's
    prefix = "Minion." if per_second(stats, "Minion.") > per_second(stats) else ""

    def part(field: str) -> float:
        return max(number(stats.get(prefix + field)), 0.0)

    # (PARSE17 row 1090: Dagger projectiles chaining from Bleeding targets, models.BLEED_CHAIN_FIELD; a player main only)
    bleed_chains = 0.0 if prefix else max(number(stats.get("LedgerBleedChains")), 0.0)
    # (PARSE18 row 2: the main's conditional chains, Cobra Lash from Stealth / Shockchain Arrow on a Shocked target,
    # models.COND_CHAIN_FIELD; a player main only)
    # (MISSING11 U175: below 0 where the scored part's own projectiles and chains reach more than a use does; a use reaches one)
    bleed_chains += 0.0 if prefix else number(stats.get("LedgerCondChains"))
    area = 1.0 + (PACK_SIZE - 1) * (part("AreaOfEffectRadius") / PACK_RADIUS) ** 2
    per_projectile = max(1.0 + part("ChainMax") + bleed_chains + PIERCE_VALUE * min(part("PierceCount"), PACK_SIZE)
                         + FORK_VALUE * part("ForkCountMax"), 1.0 / (max(part("ProjectileCount"), 1.0) * area))
    reach = max(part("ProjectileCount"), 1.0) * per_projectile * area
    # Reaching more enemies than the pack holds is worth less and less: 1 at a reach of 1, rising
    # at first one for one, approaching PACK_SIZE
    span = PACK_SIZE - 1
    targets = 1.0 + span * -math.expm1(-(min(reach, 1e6) - 1.0) / span)
    speed = (part("Speed") or 1.0) * use_share(stats, prefix)  # skills PoB gives no use rate count as one use per second
    movement = number(stats.get("EffectiveMovementSpeedMod")) or 1.0
    # (MISSING6, O9: totems placed pack by pack, missing6.totem_packs; no key where nothing is placed)
    place, every = (0.0 if prefix else max(number(stats.get(k)), 0.0) for k in (PACK_PLACE, PACK_EVERY))
    placed = {"pack_place": place, "pack_every": every} if place > 0 or every > 0 else {}
    return {"score": clear_score(damage, targets, speed, movement, place, every), "targets": targets,
            "uses_per_second": speed, "movement_speed": movement, "damage": damage, **placed}


# (MISSING6, O9; an OVERCOUNT) A totem can't move, so a totem main raises it again as it clears: the player's seconds that
# takes a pack, and the least seconds from one pack to the next where the totem has a cooldown (Mortar Cannon). Before, a
# totem main cleared as if its totems walked with it.
PACK_PLACE, PACK_EVERY = "LedgerPackPlaceSeconds", "LedgerPackEverySeconds"


def pack_wait(seconds: float, place: float, every: float) -> float:
    """The seconds a pack's fight + walk (`seconds`) grows by for `place` s of placing and at least `every` s a pack."""
    return max(place, every - seconds, 0.0)


def clear_score(damage: float, targets: float, speed: float, movement: float, place: float = 0.0,
                every: float = 0.0) -> float:
    """clear_estimate's score from its own parts: monster life cleared a second (0 without damage)."""
    if damage <= 0:
        return 0.0
    seconds = PACK_SIZE / targets * (MONSTER_LIFE / damage + 1.0 / speed) + TRAVEL_SECONDS / max(movement, 0.1)
    return MONSTER_LIFE * PACK_SIZE / (seconds + pack_wait(seconds, place, every))


def settled_clear(estimate: dict | None, headline: float, delivered: float | None) -> dict:
    """(MECHR67, FRESHFIX1 D46; an OVERCOUNT) The clear estimate at the SAME reading the headline DPS shows. When the
    delivered number isn't steady the result shows the lower DPS (run.unsettled_headline: `headline` the lower one,
    `delivered` the other, None when it is steady), while its clear score stayed at the higher: its damage is taken down
    by the same ratio and the score worked out again from its own parts, marked "unsettled" with the "delivered_score".
    Unchanged when the number is steady."""
    out = dict(estimate or {})
    if not out or delivered is None or not (0 <= number(headline) < number(delivered)):
        return out
    damage = number(out.get("damage")) * number(headline) / number(delivered)
    score = clear_score(damage, max(number(out.get("targets")), 1.0), number(out.get("uses_per_second")) or 1.0,
                        number(out.get("movement_speed")) or 1.0, number(out.get("pack_place")),
                        number(out.get("pack_every")))
    return {**out, "damage": damage, "score": score, "delivered_score": out.get("score"), "unsettled": True}


def goal_value(goal: str, dps: float, clear: float) -> float:
    """A goal's value from boss DPS and the clear score: what a search maximizes, and what results
    from searches run on different goals are ranked by.
    DEFENCE PAST THE FLOORS IS WORTH 0 (the manager's ruling 10 Dec 10:23 on THE USER's standing 'DPS first' rule:
    defence is floors; boss-hit / defence modelling is secondary): no goal reads Armour, Evasion, Life or the like, and
    defence enters the score only through deficits (Objective.penalty: request floors, the soft survive floor). A build
    meeting every floor gains nothing from more defence, and there is no defence tie-break (SEARCHT2's bt15: +12% Armour
    scored exactly 0 with every floor met, as intended)."""
    if goal == Goal.BOSS:
        return dps
    if goal == Goal.MAPPING:
        return clear
    return math.sqrt(max(dps, 0.0) * max(clear, 0.0))


# (SEARCH29) The bridge's sum of the separately computed damage sources from the stats' own output (engine/bridge.lua
# committedAddedDPS / derivedCalc): every scoring read asks for it, so a commit and a what-if of the same build agree
ADDED_FIELD = "LedgerAddedDPS"
# (SEARCHB33; the manager 18 Dec 04:30 from MECHR35) A CLEAR-ONLY added source: damage a model credits only while clearing
# map packs (From the Ashes / Cracklecreep's Ignite spreading to the pack members one use didn't reach: a lone boss has no
# other enemy, so its boss value is 0). Given as plain added DPS (LedgerAddedDPS) it also reached dps(), the per-monster /
# boss DPS row and the boss part of a balanced score. A model puts its value on its note under CLEAR_ADDED_NOTE (DPS a
# target, as the clear score's damage reads it) and NOT in its added DPS; Assumptions.models pops it at each resolve into
# Objective.set_clear_added, which clear_damage alone adds (with its own life / uptime / map-Rare scale, as the other added
# sources). Fixed at the resolve for a what-if (as models.added_input's fixed sources: no bridge field follows it).
CLEAR_ADDED_NOTE = "clear_added"


def pop_clear_added(notes) -> dict[str, float]:
    """(SEARCHB33) Pop CLEAR_ADDED_NOTE off each note dict in `notes`: {note label: summed value} (the note stays, minus
    the key, so the result shows its row as before)."""
    out: dict[str, float] = {}
    for note in notes or ():
        if isinstance(note, dict) and CLEAR_ADDED_NOTE in note:
            value = number(note.pop(CLEAR_ADDED_NOTE))
            name = str(note.get("label") or "clear-only source")
            out[name] = out.get(name, 0.0) + value
    return out


def alloy_scale(stats: dict) -> float:
    """(SEARCH29) The equipped Alloy items' mean-outcome DPS factor (builder/search/alloys.py; 1.0 without one)."""
    from builder.search.alloys import ALLOY_FIELD

    value = stats.get(ALLOY_FIELD)
    return number(value) if value is not None and number(value) > 0 else 1.0


# (SEARCH73; SEARCHD14's Finding A, an OVERCOUNT in the ranking) The models that replace PoB's flat rate for a triggered
# damage skill cut that skill's Full DPS entry (entry_scales: magma_spray's Magma Spray, side_trigger_cuts' Volcanic
# Eruption / Steps and Combust, child_entry_cuts ...) and add their own DPS (added). Before, only the Full DPS branch read
# the cuts (rescaled), so a main whose OWN entry is cut was ranked outside Full DPS (the probe stage, the main-DPS focus
# rounds, the screens) at PoB's rate plus the model's added DPS: Magma Barrier 2,077 searched vs 0 in Full DPS, Ancestral
# Cry 147 vs 0 (SEARCHD14's replays POE2T17186-17197). Now the main-skill branch scales the main's DPS by its own entry's
# cut, as Full DPS does every entry of that name (entry_scales is per SkillDPS name, so the main's copy is cut alike
# there). The main's entry name is the calculated main skill's (the bridge's summary mainSkill: the active effect's
# granted effect, the name PoB's SkillDPS rows carry), set at each resolve (Assumptions) into main_entry.
# POE2_SEARCH_MAIN_ENTRY_CUT ("0" = off, as before). The placed-skill / wall models cut a main by a DPS MORE instead
# and set no entry scale for the main's name (checked: voltaic_wall, placed_skills, side_sparks, side_delayed_landing,
# side_toxic_impacts, mark_model's Pounce slam (guarded "is not main"), Manifest Rune (needs an Attack main): each
# sets entry_scales only for a group that isn't the main, by code read), so nothing is cut twice. A model that scales a
# side copy whose name the main shares cuts the main too: the same as Full DPS (entry_scales is by name).
MAIN_ENTRY_CUT_SWITCH = "POE2_SEARCH_MAIN_ENTRY_CUT"


# (SEARCH73; SEARCHD14's POE2T19000 via the manager 10 Dec 13:26) Full DPS minus the cuts that take ALL of it (an entry
# scaled to 0: 262.365 - 262.365) leaves a float residue (~3e-13), not 0, so NO_DAMAGE_OFFSET missed it: Ancestral Cry's
# build read -43.70 in Full DPS and -1,000,043.70 in the main-skill score (whose cut is an exact x0) on the same state.
# The offset is intended in both (a 0-damage build ranks below every damaging one: the 22 Nov ruling); a remainder
# under ZERO_RESIDUE of PoB's Full DPS is that residue and reads 0.
ZERO_RESIDUE = 1e-9


def no_residue(value: float, scale: float) -> float:
    """max(value, 0), with a remainder under ZERO_RESIDUE x `scale` (PoB's Full DPS) read as 0 (a float residue)."""
    return value if value > ZERO_RESIDUE * max(abs(number(scale)), 1.0) else 0.0


def main_entry_cut_on() -> bool:
    return os.environ.get(MAIN_ENTRY_CUT_SWITCH, "1") != "0"


class Objective:
    def __init__(self, ctx: Context, full: bool = False, multipliers: dict[str, float] | None = None,
                 goal: str | None = None) -> None:
        self.ctx = ctx
        self.base_full = full  # finalists: Full DPS throughout
        self.extra = False  # the build has triggered damage outside the main skill (see module doc)
        self.added_dps = 0.0  # damage a custom model computes outside PoB (Melting Maelstrom's pulses), set at each resolve
        # each such source by name (SEARCH14; MECHB20 sums several in the bridge's LedgerAddedDPS: Melting Maelstrom's pulses,
        # Eternal Hunt): set_added keeps added_dps their sum, which every score reads; the parts are for the report
        self.added_parts: dict[str, float] = {}
        self.added_named: list[tuple[str, float]] = []  # (SEARCH71: the added inputs by source, involvement.added_named)
        # (SEARCHB33) the clear-only added sources by note label (CLEAR_ADDED_NOTE's note), set at each resolve
        self.clear_added: dict[str, float] = {}
        # (SEARCHB31) {added source: {the skill that deals it: DPS}} where one added source is several skills' damage
        # (the djinn Commands, by djinn: models.djinn_owners): the involvement check weighs each owner's part
        self.added_owners: dict[str, dict[str, float]] = {}
        # Full DPS entries (SkillDPS, by name) counted x this, set at each resolve: Pounce's slam at its real use, its
        # carried wolves (models.mark_model, MECH36)
        self.entry_scales: dict[str, float] = {}
        # (SEARCHB38, REFBUILD1's POE2T35207, an OVERCOUNT) walking while using skills (Search.choose_moving) is one PoB
        # box for the whole build, so a skill that can't be used while moving got every "while moving" line too. Each Full
        # DPS entry of such a skill is put back to its standing reading: {(entry name, source): standing / walking}, and
        # the main-skill score's the same for a main that can't move (moving_main). Set by choose_moving only.
        self.moving_scales: dict[tuple, float] = {}
        self.moving_main = 1.0
        # (SEARCH73) the calculated main skill's SkillDPS name, set at each resolve: main_entry_scale reads its cut
        self.main_entry: str | None = None
        self.main_gem_count = 1.0  # (MECHR61: Assumptions.minion_counts; the main's minions PoB's entry is multiplied by)
        # and pressed non-main skills at their real use, the main skill at the time they leave it (models.press_model,
        # set by Assumptions.rate_presses; MECH37)
        self.press_scales: dict[str, float] = {}
        # Gains on the whole build's damage, by source (SEARCH12; MECH60's routed undercount): a model whose gain scales
        # every damage entry alike (Doomgate's Enemies are Culled on Block: the fight ends sooner for all of it) puts it
        # here, not on each press_scales entry, so main-skill-only scoring counts it too. Product of the values, in both
        # modes (dps); a model sets its own key each refresh and the refresh that rebuilds press_scales clears it
        self.whole_scales: dict[str, float] = {}
        # The scale on PoB's Culling Strike gain against the boss (SEARCH13; MECH57's conditions.cull_window_scale: the
        # time a Cull really saves, hit by hit, over PoB's whole-window price; 1.0 = PoB's), set by Assumptions.cull_window
        # at each resolve. Counted on each scored build's own Culling multiplier, in both modes: in Full DPS on its "Full
        # Culling DPS" entry; outside it on the main skill, whose CombinedDPS PoB builds x CullMultiplier (per_second), as
        # 1 + (CullMultiplier - 1) x scale over CullMultiplier. Before, the scale reached Full DPS only (press_scales), so
        # main-skill screening ranked a hit Cull at PoB's whole price above what the delivered number counts (an OVERCOUNT
        # in the ranking). A candidate without a Cull has CullMultiplier 1 and Full Culling DPS 0, so it loses nothing.
        self.cull_scale = 1.0
        # The press rates the search chose for side skills with no cooldown or duration (models.PRESS_CHOICES; MECH55, the
        # user's "search picks the rate", 12 Nov; Search.press_round) and the main skill's time those presses take that
        # press_scales doesn't already charge (Search.press_sync: every choice outside Full DPS, where press_scales isn't
        # read; in Full DPS, a chosen skill that isn't a pressed Full DPS group, e.g. a Mark or a consumer pressed for its
        # side effect)
        self.press_choices: dict[str, float] = {}
        self.press_busy = 0.0
        # and the time pressing Glory skills takes for the Glory shares counted (Assumptions.glory_uses_capped, SEARCH15)
        self.glory_busy = 0.0
        # (SEARCH41) the time casting the side skills kept up only for what they give other skills (Search.upkeep_round:
        # Thunderstorm's Drenched / Overgrown), and their uses a second ({skill: uses/s}, the interface for the models
        # that read such a skill's uptime)
        self.upkeep_busy = 0.0
        self.upkeep_rates: dict[str, float] = {}
        # The boss's Low Life share of the fight (Search.weigh_life): 1 / (0.65 + 0.35 / (DPS on Low Life / DPS above it)),
        # set at each conditions round from one extra recalculation; 1 for a build with no Low Life lines
        self.life_factor = 1.0
        # Effects the build keeps up for part of the fight (conditions.MIN_UPTIME .. FULL_UPTIME; Search.weigh_uptimes): the
        # product over them of (u + (1 - u) x DPS without it / DPS with all on), refreshed each conditions round
        self.uptime_factor = 1.0
        self.flask_uptime_factor = 1.0  # (FINALIZE11: the flask / charm slots' part of uptime_factor, flasks.fight_length)
        # and the stats that change with all such effects off at once (off - on; Search.floor_without): the floors count
        # an effect only at full uptime, so a defence that leans on them counts only with them off (deficits takes the worst)
        self.floor_deltas: list[dict[str, float]] = []
        self.multipliers: dict[str, float] = dict(multipliers or {})  # requirement label -> weight factor
        # every floor, the soft ones included (Penalty.soft: the DEFAULT survive floor, a deficit with hard None: scored,
        # never a shortfall; the manager's ruling 23 Nov)
        self.penalties = [*ctx.compiled.penalties, *getattr(ctx.compiled, "soft_penalties", [])]
        self.style = DefenceStyle(ctx.request.defence)
        # The request's goal unless overridden: balanced runs some searches on boss DPS (run.py)
        self.goal = Goal(goal or ctx.request.objective)
        # (MISSING6, U104: both_halves) (what turns this state's DPS into the boss side's, this state's clear into the map
        # side's), from the last time both sides were read; None: one state gives both halves, as before
        self.half: tuple[float, float] | None = None
        # Clear fields in every mode, so a boss result can still show its clear estimate
        fields = set(BASE_FIELDS) | set(DARKNESS_FIELDS) | set(COST_WARNINGS) | {ETERNAL_LIFE_WARNING} | set(MAIN_COST_FIELDS) | set(SUSTAIN_FIELDS) | set(CLEAR_FIELDS) | {POINTS_OVER, SKILL_SLOTS, GEM_GROUPS, GEM_GROUPS_POB, ADDED_FIELD}
        if any(p.stat == "BossRecoveryPercent" for p in self.penalties):
            fields |= set(RECOVERY_INPUTS)
        fields |= {"Missing" + p.stat for p in self.penalties if p.stat in RESIST_FIELDS}  # (maximum_resist)
        if any(p.stat == "MovementSpeedIncrease" for p in self.penalties):
            fields.add("MovementSpeedMod")  # (with_movement)
        self._fields = sorted(fields | {p.stat for p in self.penalties}
                              - {"BossRecoveryPercent", "LifePlusEnergyShield", "MovementSpeedIncrease"})
        # (MISSING6, U85; an UNDERCOUNT to 0) a skill that keeps minions fights all the time; only its minions burst when they
        # die: Werewolf Pack ("Werewolves explode dealing Cold Damage on death") lost its wolves' whole damage on a boss
        self.on_death = {name for name, gem in ctx.gems.items() if ON_DEATH.search(gem.get("description") or "")
                         and not {"CreatesMinion", "CreatesCompanion", "Companion"} & set(gem.get("skillTypes") or [])}
        # Points over the budget a screen may use without the hard deficit (Jewels.unlock_round: a socket's path is
        # opened past a full tree to price what it unlocks; the real trial frees the points first). 0 otherwise
        self.points_slack = 0.0
        self.groups_enforced = not getattr(ctx.request, "seed_code", None)
        # (SEARCH51; MECHC81's POE2T0791-0797, the manager 30 Nov 18:11) a REFERENCE is a real character's build, scored
        # as it stands: the skill-slot count never hard-fails it (gate4.fair_reference sets False; its output says the
        # count). SEARCH48's seeded-line rule read groups_enforced False as "an imported build", and fair_reference sets
        # False for every reference: 2b75b's read 11 groups of 9, a hard shortfall, 255,587 -> 173,366
        self.slots_hard = True
        # (SEARCH71; THE USER 9 Dec: a NAMED main must be involved in the majority of the damage) {"main", "weights",
        # "main_gems"} set at each resolve (Assumptions.involvement_round; involvement.classify), None with no main named:
        # _deficits then holds the involved share above involvement.INVOLVED_SHARE as a request floor
        self.involvement: dict | None = None

    @property
    def full(self) -> bool:
        return self.base_full or self.extra

    @property
    def fields(self) -> list[str]:
        # (TotalDot: MECHR10, pooled_main_dot; MECHR11, main_dot_time outside Full DPS)
        return self._fields + ["SkillDPS", "TotalDot"] if self.full else self._fields + ["TotalDot"]

    @staticmethod
    def prepare(stats: dict) -> dict:
        """Corrections to PoB's stats that every score and check sees (Darkness in max hit, recovery against a boss)."""
        # (R10 MAP1: packs.py's note) a mapping request's enemy hits are the map packs at its own clear, for every reader
        from builder.search import packs

        return with_movement(with_life_es(with_boss_recovery(with_darkness(with_req_overrides(
            packs.with_map_packs(recovery_module.with_leech_now(stats)))))))  # (FIX2, U356)

    def set_added(self, parts: dict[str, float]) -> None:
        """The build's damage computed outside PoB, by source (Assumptions.models at each resolve): added_dps is their sum
        (what dps reads for the build; a what-if reads the bridge's own sum, LedgerAddedDPS), added_parts each one."""
        self.added_parts = {name: float(value) for name, value in parts.items() if number(value) > 0}
        self.added_dps = sum(self.added_parts.values())

    def set_clear_added(self, parts: dict[str, float]) -> None:
        """(SEARCHB33) The build's clear-only added sources, by source (CLEAR_ADDED_NOTE's note): clear_damage adds their
        sum, dps() never does. Positive parts only; a resolve with none clears the last one's."""
        self.clear_added = {name: float(number(value)) for name, value in (parts or {}).items() if number(value) > 0}

    def clear_added_dps(self) -> float:
        """(SEARCHB33) The sum of the clear-only added sources (0 with none)."""
        return sum(number(v) for v in (getattr(self, "clear_added", None) or {}).values())

    def added_report(self) -> dict[str, float]:
        """Each added source's DPS for the result; a sum set without its parts shows as one entry."""
        if self.added_parts:
            return dict(self.added_parts)
        return {"computed outside PoB": self.added_dps} if number(self.added_dps) > 0 else {}

    def dps(self, stats: dict) -> float:
        """Single-target boss DPS."""
        # (the added sources from the stats' own output, the bridge's LedgerAddedDPS, for a what-if and, since SEARCH29, for
        # the committed build too (MECHC40's item (a): both computed the same way); added_dps, the last resolve's sum, only
        # for stats read without the field)
        added = number(stats[ADDED_FIELD]) if ADDED_FIELD in stats else self.added_dps
        if self.full:
            full = number(stats.get("FullDPS"))
            if full > 0:
                full = no_residue(full + self.rescaled(stats) - self.excluded(stats)[0] - busy_off(self, stats, self.busy()), full)
            if stats.get("FullDPS") is not None:  # (SEARCHB48: a Full DPS of 0 stands, PoB's own or once what can't hit
                # a lone boss is off: nothing_counted's note)
                return (full + added) * self.life_factor * self.uptime_factor * self.whole() * alloy_scale(stats)
        main = main_dps(stats) * self.main_cull(stats) * self.main_entry_scale() * self.walk_main()
        share = Objective.main_time(self)
        if MAIN_DOT_TIME:  # (MECHR11 row 2: a main DoT with a duration stays up on fewer uses)
            added += self.main_dot_time(stats, share) * self.main_cull(stats) * self.main_entry_scale()
        return (main * share + added) * self.life_factor * self.uptime_factor * self.whole() * alloy_scale(stats)

    def boss_loss(self, stats: dict, beside: float = 0.0) -> dict:
        """(FIX3, U505; models.BLOOD_LOSS's note) What the boss loses a second while the build fights, as dps() counts it before
        the factors on the whole of it (its Life, uptime and whole-fight gains, which any added damage meets later too):
        {"all": Full DPS at the entries' real scales + the damage added beside PoB less `beside`, "hits": the part of Full
        DPS that is hits, "scales": {(entry name, source): what is left of it}, "main": the main skill's hits' own}. Full DPS
        in both modes, as the boss loses it all; without one the main skill's."""
        added = max((number(stats[ADDED_FIELD]) if ADDED_FIELD in stats else number(self.added_dps)) - beside, 0.0)
        busy, cull = self.busy(), number(getattr(self, "cull_scale", 1.0))
        moving = getattr(self, "moving_scales", None) or {}
        scales, hits = {}, 0.0
        for e in stats.get("SkillDPS") or []:
            name, source = e.get("name"), e.get("source")
            walk, own = moving.get((name, source), 1.0), own_scale(self, e)
            scale = (number(self.entry_scales.get(name, 1.0)) * number(self.press_scales.get(press_key(name, source), 1.0))
                     * (max(cull, 0.0) if name == CULL_ENTRY else 1.0) * walk - (busy * own * walk if own_entry(self, e) else 0.0))
            scales[name, source] = 0.0 if name in self.on_death or (source or name) in self.on_death else max(scale, 0.0)
            if not source and name != POOLED_DOT:
                hits += number(e.get("dps")) * entry_count(e.get("count")) * scales[name, source]
        full = number(stats.get("FullDPS"))
        if full > 0:
            full = no_residue(full + self.rescaled(stats) - self.excluded(stats)[0] - busy_off(self, stats, busy), full)
        elif stats.get("FullDPS") is None:
            full = main_dps(stats) * self.main_entry_scale() * Objective.main_time(self)
        return {"all": full + added, "hits": min(hits, full), "scales": scales,
                "main": scales.get((getattr(self, "main_entry", None), None))}

    def main_time(self) -> float:
        """The main skill's share of the fight outside Full DPS. (TIME1) The player-time ledger's (models.MAIN_TIME: its
        time lines added, the pressed side skills and the busy already in it), else the busy alone as before."""
        time = (getattr(self, "press_scales", None) or {}).get(MAIN_TIME)
        return number(time) if time is not None else 1.0 - Objective.busy(self)

    def main_dot_time(self, stats: dict, share: float) -> float:
        """(MECHR11 row 2; MECHR10's named gap (b), an UNDERCOUNT outside Full DPS) dps() cuts the main's whole per_second
        by its time `share` (the ledger's MAIN_TIME = its own share s + the give-back, or 1 - busy), its plain DoT too,
        while DERIVED.owndot already put that DoT at u(1) = min(1, Duration x uses x its use-cut share) in the added
        sources. A DoT with a duration is up u(s) = min(1, reach x s) at the time s the ledger leaves (pooled_main_dot's
        rule, MECHR10): so the DoT should read TotalDot x (u(s) + give-back), and it read TotalDot x (s + give-back) +
        TotalDot x (u(1) - 1). Returns what to add AFTER the x share: TotalDot x (u(s) - s - u(1) + 1) (>= 0; at a share
        of 0 it gives back owndot's cut, so a main never used reads 0, not below: probe POE2T30193's -4.19). 0 for a DoT
        with no duration (linear: the cut is right), a minion main or no DoT."""
        reach = getattr(self, "main_dot_reach", None)
        share = max(number(share), 0.0)
        if reach is None or per_second(stats, "Minion.") > per_second(stats):
            return 0.0
        dot = max(number(stats.get("TotalDot")), 0.0)
        if dot <= 0:
            return 0.0
        time = (self.press_scales or {}).get(MAIN_SHARE)
        s = min(max(number(time), 0.0), share) if time is not None else share  # (the ledger's own time for the main)
        reach = max(number(reach), 0.0)

        def up(x: float) -> float:
            return min(1.0, reach * x)

        return max(dot * (up(s) - s - up(1.0) + 1.0), 0.0)

    def main_cull(self, stats: dict) -> float:
        """The main skill's DPS x this counts its Culling gain at cull_scale: (1 + (m - 1) x scale) / m, m its own
        CullMultiplier (the minion's where the minion's DPS is the main one; 1.0 with no Cull or a scale of 1)."""
        scale = number(getattr(self, "cull_scale", 1.0))
        if scale == 1.0:
            return 1.0
        prefix = "Minion." if per_second(stats, "Minion.") > per_second(stats) else ""
        m = number(stats.get(prefix + "CullMultiplier"))
        return (1.0 + (m - 1.0) * max(scale, 0.0)) / m if m > 1.0 else 1.0

    def main_entry_scale(self) -> float:
        """(SEARCH73) The cut a model put on the main skill's own Full DPS entry (entry_scales[main_entry]), for the
        main-skill score; 1.0 with none, no main_entry or the switch off."""
        name = getattr(self, "main_entry", None)
        if not name or not main_entry_cut_on():
            return 1.0
        scale = max(number((getattr(self, "entry_scales", None) or {}).get(name, 1.0)), 0.0)
        # (MECHR61) a pasted minion gem's own count: PoB multiplies the Full DPS entry by it, not the minion's own DPS
        return scale * max(number(getattr(self, "main_gem_count", 1.0)), 1.0)

    def walk_main(self) -> float:
        """(SEARCHB38) The main-skill score's moving cut (moving_main: standing / walking for a main that can't be used while
        moving; 1.0 otherwise)."""
        return max(number(getattr(self, "moving_main", 1.0)), 0.0)

    def whole(self) -> float:
        """The product of whole_scales (1.0 with none): the gains a model counts on all of the build's damage."""
        return math.prod(max(number(v), 0.0) for v in (getattr(self, "whole_scales", None) or {}).values())

    def busy(self) -> float:
        """The main skill's share of the fight lost to chosen presses not charged in press_scales (press_busy), to
        pressing Glory skills for the shares counted from them (glory_busy) and to casting the side skills kept up for
        their effects (upkeep_busy, Search.upkeep_round), 0-1."""
        return min(max(number(getattr(self, "press_busy", 0.0)) + number(getattr(self, "glory_busy", 0.0))
                       + number(getattr(self, "upkeep_busy", 0.0)), 0.0), 1.0)

    def rescaled(self, stats: dict) -> float:
        """What entry_scales and press_scales add to Full DPS: each named entry's damage x (its scale - 1)."""
        cull = number(getattr(self, "cull_scale", 1.0))
        moving = getattr(self, "moving_scales", None) or {}
        if not self.entry_scales and not self.press_scales and cull == 1.0 and not moving:
            return 0.0
        total = 0.0
        for e in stats.get("SkillDPS") or []:
            name, press = e.get("name"), press_key(e.get("name"), e.get("source"))
            own = max(cull, 0.0) if name == CULL_ENTRY else 1.0
            walk = moving.get((name, e.get("source")), 1.0) if moving else 1.0
            if name in self.entry_scales or press in self.press_scales or own != 1.0 or walk != 1.0:
                total += number(e.get("dps")) * entry_count(e.get("count")) * (
                    self.entry_scales.get(name, 1.0) * self.press_scales.get(press, 1.0) * own * walk - 1)
            total += pooled_dot_change(self, stats, e)
        return total

    def pooled_side_dot(self) -> float:
        """(MECHR11, models.SIDE_DOT's note) The pressed side groups' plain DoT change in PoB's pooled "Full DoT DPS"
        entry: the sum of the ledger's SIDE_DOT keys (<= 0; 0 with none)."""
        return sum(min(number(v), 0.0) for k, v in (self.press_scales or {}).items()
                   if isinstance(k, str) and k.startswith(SIDE_DOT))

    def pooled_main_dot(self, stats: dict, entry: dict) -> float:
        """(MECHR10, POOLED_DOT's note) What the player-time ledger's scale on the main skill changes in PoB's pooled
        "Full DoT DPS" entry: the main's own plain damage over time (its TotalDotDPS, at most the entry) x (scale - 1);
        0 with no main entry or no scale for it."""
        main = getattr(self, "main_entry", None)
        press = self.press_scales or {}
        scale = press.get(main) if main else None
        if scale is None:
            return 0.0
        scale = max(number(scale), 0.0)
        # (the main's PLAIN DoT: TotalDotDPS also holds its ailments, which have their own entries and press scales)
        own = min(max(number(stats.get("TotalDot")), 0.0), number(entry.get("dps")) * entry_count(entry.get("count")))
        if own <= 0:
            return 0.0
        share = min(max(number(press.get(MAIN_SHARE, scale)), 0.0), scale)  # (the ledger's own time for the main)
        back = scale - share  # (the objective's busy and the deducted presses given back, as on the named entry)
        reach = getattr(self, "main_dot_reach", None)  # (None: no duration read; a number, 0 included: Duration x uses)

        def up(x: float) -> float:  # (a DoT with a duration: up min(1, Duration x uses x x); none: x)
            return min(1.0, max(number(reach), 0.0) * x) if reach is not None else x

        return own * (up(share) + back - up(1.0))

    def clear_damage(self, stats: dict) -> float:
        """Damage per target while clearing: like boss DPS, and what a death sets off counts, through our models at the
        packs' kills (MISSING6: PoB's own on-death entries are out, as in dps()). (R10 MAP4; the manager 13 Dec 08:13, AUDIT92 A67-261's older gap)
        With dps()'s added sources (models' damage computed outside PoB, LedgerAddedDPS), its part-time effects' uptime_factor and its Low Life weight (life_factor: on a mapping request
        each map monster's own Low Life, inner.low_life_share), and the map Rares' credit.
        (MECHR67, FRESHFIX1 D42; an OVERCOUNT) And with the time the side skills' presses take off the main skill, as
        dps() takes it: before, a mapping search saw every curse, totem and banner press as free (the same build at 0% and
        80% of its time on presses had one clear score). While clearing you press them pack after pack, so the same share
        of the time is read (MEDIUM: no data on how often a player re-presses them between packs). CLEAR_PRESS_TIME off:
        as before."""
        added = number(stats[ADDED_FIELD]) if ADDED_FIELD in stats else number(getattr(self, "added_dps", 0.0))
        added += Objective.clear_added_dps(self)  # (SEARCHB33: the clear-only sources, CLEAR_ADDED_NOTE; never in dps())
        scale = (number(getattr(self, "life_factor", 1.0)) * number(getattr(self, "uptime_factor", 1.0))
                 * self.map_rares())
        if self.full:
            full = number(stats.get("FullDPS"))
            if full > 0:
                busy = busy_off(self, stats, Objective.busy(self)) if CLEAR_PRESS_TIME else 0.0
                # (MISSING6, U85; an OVERCOUNT) PoB's own on-death entries out here too: Fiery Death's is our model's now
                # (assumptions.fiery_death, in the added sources, at the packs' kills), so a map counted it twice; Blood
                # Boil's and Bursting Plague's bursts are models as well; Infernal Cry's Combust is an entry of its own
                # name, cut to the kills that feed it (kept)
                if rules10.on() and getattr(self, "on_death", None):
                    busy += Objective.excluded(self, stats)[0]
                return (no_residue(full + self.rescaled(stats) - busy, full) + added) * scale
            if nothing_counted(stats):
                return added * scale
        share = Objective.main_time(self) if CLEAR_PRESS_TIME else 1.0
        if CLEAR_PRESS_TIME and MAIN_DOT_TIME and getattr(self, "main_dot_reach", None) is not None:  # (as dps())
            added += Objective.main_dot_time(self, stats, share) * self.main_entry_scale()
        return (main_dps(stats) * self.main_entry_scale() * Objective.walk_main(self) * share + added) * scale

    def map_rares(self) -> float:
        """(R10 MAP4; AUDIT92 A67-261) The map Rares' "against Rare or Unique" credit (packs.rare_credit's whole_scales
        entry) on the CLEAR damage too: before, it scaled only dps(), so a mapping search's clear score never saw it
        while the report row showed it. Only that entry: the other whole_scales are the boss fight's (added /
        life_factor / uptime_factor are clear_damage's own since MAP4 pass 15)."""
        from builder.search import packs

        return max(number((getattr(self, "whole_scales", None) or {}).get(packs.RARE_CREDIT_KEY, 1.0)), 0.0)

    def clear(self, stats: dict) -> dict:
        """The clear-speed estimate and its parts (clear_estimate); with clear-only added sources, "clear_added" names
        them (SEARCHB33)."""
        out = clear_estimate(stats, self.clear_damage(stats))
        if getattr(self, "clear_added", None):
            out["clear_added"] = dict(self.clear_added)
        return out

    def value(self, stats: dict) -> float:
        """What this search maximizes, before penalties."""
        if self.goal == Goal.BOSS:
            return self.dps(stats)
        half = getattr(self, "half", None)
        if half:  # (MISSING6, U104: each half from its own side)
            return goal_value(self.goal, self.dps(stats) * half[0], self.clear(stats)["score"] * half[1])
        return goal_value(self.goal, self.dps(stats), self.clear(stats)["score"])

    def excluded(self, stats: dict) -> tuple[float, list[str]]:
        """Full DPS that comes from on-death effects, and their names."""
        amount, names = 0.0, []
        for entry in stats.get("SkillDPS") or []:
            source = entry.get("source") or entry.get("name")
            if entry.get("name") in self.on_death or source in self.on_death:
                amount += number(entry.get("dps")) * entry_count(entry.get("count"))
                names.append(entry["name"] if source == entry.get("name") else f"{entry['name']} from {source}")
        return amount, names

    def deficits(self, stats: dict) -> list[tuple[str, float, bool | None]]:
        """(label, normalized deficit, hard) for everything currently short: the worst of the build as it is and the
        build without the effects it keeps up for only part of the fight (floor_deltas: all of them off at once, and the
        mixed states for negated boxes), each floor at its worst (POBAFIX3, the manager's 06:39 ruling: NEGATED_BOX_LINES'
        note; before, the whole state with the larger weight, so a part-time COST in the live state hid behind a heavier
        shortfall with the boxes off, and a negated box's benefit counted in the off state).
        `hard`: True a game limit, False a request floor, None a SOFT floor (Penalty.soft: the note at soft_cost)."""
        found = worst_deficits(self._deficits, stats, self.floor_deltas)
        self._found_for = (stats, found)  # (ADVICE1: advice.note reads it for the same stats, no second read)
        return found

    def soft_deficits(self, stats: dict) -> list[tuple[str, float, None]]:
        """The soft floors short (deficits' entries with hard None)."""
        return [d for d in self.deficits(stats) if d[2] is None]

    def _weight(self, deficits: list[tuple[str, float, bool | None]]) -> float:
        if graded():  # (SEARCHB14: floors by grade_cost, no offset, no escalation; game limits as before)
            total = sum(HARD_WEIGHT * self.multipliers.get(label, 1.0) * amount if hard
                        else search_floor_cost(amount, hard, self.multipliers.get(label, 1.0), label)
                        for label, amount, hard in deficits)
            return total + (HARD_OFFSET if any(hard for _, _, hard in deficits) else 0.0)
        total = sum((HARD_WEIGHT if hard else FLOOR_WEIGHT) * self.multipliers.get(label, 1.0) * amount
                    for label, amount, hard in deficits)
        if any(hard for _, _, hard in deficits):
            total += HARD_OFFSET
        if any(hard is False for _, _, hard in deficits):
            total += FLOOR_OFFSET
        if any(hard is None for _, _, hard in deficits):  # (a soft floor short: its own fixed cost, soft_cost's note)
            total += FLOOR_OFFSET
        return total

    def floors_cost(self, stats: dict) -> float:
        """(ITEMS30) The request floors' part of `penalty`: what the floors `stats` miss cost the score."""
        return self._weight([d for d in self.deficits(stats) if d[2] is not True])

    def _deficits(self, stats: dict) -> list[tuple[str, float, bool]]:
        found = penalty_deficits(self.penalties, stats)
        for attribute in ("Str", "Dex", "Int"):
            need = number(stats.get("Req" + attribute))
            have = number(stats.get(attribute))
            if have < need:
                found.append((f"{attribute} requirement", (need - have) / max(need, 1.0), True))
        skipped = {f for pool, fields in COST_REPLACED_FIELDS.items() if cost_replaced(stats, pool) for f in fields}
        for field, pool in COST_WARNINGS.items():
            if field in skipped:
                continue  # (SEARCH48: that pool pays no Skill cost, Pyromantic Pact: COST_REPLACED)
            count = cost_short(stats, field)
            if count > 0:
                found.append((f"Skill costs: not enough {pool}", count, True))
        if number(stats.get(ETERNAL_LIFE_WARNING)) > 0:
            found.append(("Skill costs: Life costs can't be paid with Eternal Life and Energy Shield", 1.0, True))
        for pool, short in unpayable_per_second(stats):  # (SEARCH73: a per-second cost the pool can't keep up)
            found.append((f"Skill costs: the main skill's {pool} cost a second is more than the build has", short, True))
        if (drain := self_drain(stats)[0]) > 0:  # (FIXUP3: the build's own damage outruns its recovery, SELF_DRAIN)
            found.append((SELF_DRAIN_LABEL, drain, False))
        over = number(stats.get(POINTS_OVER)) - self.points_slack
        if over > 0:
            found.append(("Passive points over the level's budget", over, True))
        slots = number(stats.get(SKILL_SLOTS))
        groups = number(stats.get(GEM_GROUPS)) if self.groups_enforced else number(stats.get(GEM_GROUPS_POB))
        if slots > 0 and groups > slots and getattr(self, "slots_hard", True):  # (SEARCH48: a seeded line by PoB's count)
            found.append(("Skill groups over the build's skill slots", groups - slots, True))
        if (gap := number(stats.get(COST_CAP_GAP))) > 0:  # (SEARCHB29: COST_CAP_GAP's note)
            found.append((PAYABLE_LABEL, math.log1p(gap), None))
        share, pool = sustain(stats)
        if share < SUSTAIN_FLOOR:
            found.append((f"Skill cost sustain: {pool}", (SUSTAIN_FLOOR - share) / SUSTAIN_FLOOR, False))
        unreserved = number(stats.get("SpiritUnreserved"))
        if unreserved < 0:
            found.append(("Spirit", -unreserved / max(number(stats.get("Spirit")), 1.0), True))
        found += reservation_short(stats)
        short = Objective.involved_short(self, stats) if getattr(self, "involvement", None) else 0.0
        if short > 0:  # (SEARCH71: the named main's share of the damage, a request floor)
            found.append((involvement.LABEL, short, False))
        if self.style != DefenceStyle.ANY:
            layers = DEFENCE_LAYERS[self.style]
            values = {name: number(stats.get(name)) for name in ("Armour", "Evasion", "EnergyShield")}
            biggest = max(values.values())
            for name, value in values.items():
                if name in layers:
                    short = 1.0 if biggest <= 0 else max(0.0, 0.1 * biggest - value) / biggest
                    if short > 0:
                        found.append((f"Defence style: {name}", short, False))
                elif biggest > 0 and value >= 0.1 * biggest:
                    found.append((f"Defence style: no {name}", (value - 0.1 * biggest) / biggest + 0.05, False))
        return found

    def involved_rows(self, stats: dict) -> list[dict] | None:
        """(SEARCH71) The boss DPS by source with the named main's part of each (involvement.entry_rows); None with no
        main named or the switch off."""
        inv = getattr(self, "involvement", None)
        if not inv or not involvement.NAMED_MAIN_SHARE:
            return None
        # (the added sources as dps() counts them: the stats' own total when they carry it, split as the last resolve's
        # parts; else the last resolve's)
        total = number(stats[ADDED_FIELD]) if ADDED_FIELD in stats else number(getattr(self, "added_dps", 0.0))
        parts = {k: number(v) for k, v in (getattr(self, "added_parts", None) or {}).items() if number(v) > 0}
        # (SEARCH71; bt8 POE2T16957) the parts named as the result names them: an added input no set_added part
        # carries (Living Lightning's) under its own source, not "computed outside PoB" (counted 0 for the main)
        parts = involvement.complete_parts(parts, getattr(self, "added_named", None) or [], total)
        whole = sum(parts.values())
        added = ({k: v * total / whole for k, v in parts.items()} if whole > 0 else
                 {"computed outside PoB": total}) if total > 0 else {}
        owners = getattr(self, "added_owners", None) or {}
        per = inv.get("per") or {inv["main"]: inv}
        if any(map(djinn_main.command, per)):  # (SEARCHB49: a required Command is credited with its own part)
            owners = djinn_main.with_commands(owners, getattr(getattr(self, "assumed", None), "active", None))
        # (MAINRULE1: several named mains) the rows read once per main, joined: each row's weight per main
        primed = inv.get("primed") or []  # (MAINRULE4 row 1: involvement.primed_uptimes)
        return involvement.combine({m: involvement.entry_rows(self, stats, added, m, p.get("weights") or {},
                                                              p.get("main_gems") or (), owners=owners, primed=primed)
                                    for m, p in per.items()})

    def named_mains(self) -> list[str]:
        """(MAINRULE1) The named mains the involvement reads (one or several), [] with none."""
        return involvement.mains_of(self)

    def involved_short(self, stats: dict) -> float:
        """(SEARCH71; MAINRULE1) The named-main floor's normalized shortfall (involvement.floor_short: each named main
        must out-damage every skill not named; 0 when met, no main named, or no damage)."""
        # (MAINRULE2; THE USER 19 Dec, the later ruling: no share requirement of any kind) 0 unless the A/B switch
        # POE2_SEARCH_MAIN_RULE=half|outdamage puts an older floor back (the required skills as the named mains)
        if not involvement.floor_on():
            return 0.0
        rows = Objective.involved_rows(self, stats)
        return involvement.floor_short(rows, Objective.named_mains(self)) if rows else 0.0

    def penalty(self, stats: dict) -> float:
        return self._weight(self.deficits(stats))

    def escalate(self, stats: dict) -> bool:
        """Raise the weight of every requirement still short. False once all are at the cap."""
        raised = False
        # (SEARCHB14) In graded mode a floor's multiplier still rises (and is still capped), so the search's escalation
        # step still fires for it (inner._ascend: the gear and supports kicked, the tree reset the 2nd time: a fresh look
        # aimed at the requirements), but _weight / choice_key / rank_key never apply it to a floor: its price stays
        # grade_cost. (Variant 1 skipped floors here: on 2b75e s1, POE2T0211, the search then met the floors ~8 minutes
        # later than OFF and at 125,119 against OFF's 308,684.)
        for label, _, _ in self.deficits(stats):
            current = self.multipliers.get(label, 1.0)
            if current < MAX_MULTIPLIER:
                self.multipliers[label] = min(current * ESCALATION, MAX_MULTIPLIER)
                raised = True
        return raised

    def choice_key(self, stats: dict) -> tuple[bool, float, float]:
        """(SEARCH39, the manager's 24 Nov item 1) What a CHOICE between ways to play the same build compares (the boss
        distance, the main skill's stat set and part): any damage first (NO_DAMAGE_OFFSET's rule), then the smallest
        hard shortfall (game limits: points, attributes, Spirit, costs, skill slots; unweighted), then DPS against the
        request and soft floors at their BASE weights (FLOOR_OFFSET + FLOOR_WEIGHT x the amount, no escalation: as
        rank_key charges soft floors), so meeting a floor still counts (e^3 = 20x DPS) but a sliver of one doesn't.
        Before, the choice compared score, whose floor weights the search escalates (up to MAX_MULTIPLIER = 64x) to push
        a build toward its floors over many moves, so a play choice could turn on an escalated sliver of a floor. (Example
        build 16's Arrow-over-Shards pick, MECHC57's POE2T7107-7111, was a STALE choice, not this: Search.final_choices.)"""
        found = self.deficits(stats)
        hard = round(sum(amount for _, amount, h in found if h is True), 4)
        rest = [amount for _, amount, h in found if h is not True]
        floors = (FLOOR_WEIGHT * sum(rest) + (FLOOR_OFFSET if any(h is False for _, _, h in found) else 0.0)
                  + (FLOOR_OFFSET if any(h is None for _, _, h in found) else 0.0))
        if graded():  # (SEARCHB14: grade_cost)
            floors = sum(search_floor_cost(amount, h, 1.0, label) for label, amount, h in found if h is not True)
        value = self.value(stats)
        if not value > 0.0:
            return False, -hard, -NO_DAMAGE_OFFSET - floors
        return True, -hard, math.log1p(value) - floors

    def score(self, stats: dict) -> float:
        value = self.value(stats)
        if not value > 0.0:  # (NO_DAMAGE_OFFSET: a build with no damage never outscores one with any; NaN counts as none)
            return -NO_DAMAGE_OFFSET - self.penalty(stats)
        penalty = self.penalty(stats)
        if advice.ON and getattr(self, "involvement", None):  # (ADVICE1: the best named-main rule-breaker, watched only)
            advice.note(self, stats, value)
        return math.log1p(value) - penalty


RESIST_FIELDS = {"FireResist", "ColdResist", "LightningResist", "ChaosResist"}


def maximum_resist(stats: dict, stat: str) -> float | None:
    """The maximum of a resistance (PoB: Missing<X>Resist is maximum - resistance), or None for any other stat or when
    the build's stats don't have it."""
    if stat not in RESIST_FIELDS or ("Missing" + stat) not in stats:
        return None
    return number(stats.get(stat)) + number(stats.get("Missing" + stat))


def shortfall(deficits: list[dict]) -> float:
    """How far a result is from feasible, for ranking results whose scores used different weights:
    game limits count ten times a request floor; soft floors (hard None: soft_cost's note) not at all.
    (SEARCHB14) With POE2_SEARCH_GRADED_FLOORS=1 a request floor counts only past GRADE_TOLERANCE of its size ("a couple
    of points": THE USER, "isn't a big deal"): the search's keep-the-feasible-build steps (keep_feasible, the lines'
    ranking, the final regrow's keep test) then never undo a trade the graded score made for a gap that small. The
    result's own checks still name the gap (a request floor not met stays a failed check)."""
    tolerance = GRADE_TOLERANCE if graded() else 0.0
    return sum(d["amount"] * 10.0 if d["hard"] else max(0.0, d["amount"] - tolerance)
               for d in deficits if d["hard"] is not None)


def deficit_shortfall(deficits: list[tuple[str, float, bool | None]]) -> float:
    """shortfall over Objective.deficits' (label, amount, hard) tuples."""
    return shortfall([{"amount": amount, "hard": hard} for _, amount, hard in deficits])


# (SEARCHB6; the manager's ruling 23 Nov on THE USER's survive default: "should still STRIVE to make the build tanky
# enough to survive endgame maps and pinnacle fights", with an exception for builds that kill "faster than they can
# retaliate") A SOFT floor (Penalty.soft: the default survive floor; a deficit with hard None) costs the score as a
# floor does (FLOOR_OFFSET + FLOOR_WEIGHT x its escalation x the amount: e^3 = 20x DPS for being short at all), so the
# search strives for it; but it never counts in a shortfall, so it never makes a build infeasible, keep_feasible never
# trades it away, and a build that can't meet it is delivered with a warning (constraints.soft_check). Ranking results
# (rank_key) charges it at its base weight after feasibility.


def soft_cost(deficits: list[dict]) -> float:
    """A result's soft floors' cost at their base weight (no escalation: results' weights differ), in log-value units."""
    soft = [d["amount"] for d in deficits if d.get("hard", False) is None]
    if graded():  # (SEARCHB14: grade_cost)
        return sum(gentle_cost(amount) for amount in soft)
    return FLOOR_OFFSET + FLOOR_WEIGHT * sum(soft) if soft else 0.0


def rank_key(result: dict) -> tuple[float, float]:
    """Feasibility first (smallest shortfall), then the request's goal (boss DPS, clear or both).
    (SEARCHB14) With POE2_SEARCH_GRADED_FLOORS=1 only game limits rank first; every floor (request and soft) is priced by
    grade_cost against the goal: a result a couple of points short of a floor can outrank one that meets it with far less
    DPS, and one far short (grade_cost(0.2) = e^8) never outranks one that meets it."""
    # (log1p is monotonic: with no soft floor short, results rank exactly as by -value before)
    value = number(result.get("value", result["dps"]))
    if graded():
        limits = sum(d["amount"] * 10.0 for d in result["deficits"] if d["hard"])
        floors = sum(floor_cost(d["amount"], d["hard"]) for d in result["deficits"] if not d["hard"])
        return round(limits, 6), floors - math.log1p(max(value, 0.0))
    return round(shortfall(result["deficits"]), 6), soft_cost(result["deficits"]) - math.log1p(max(value, 0.0))
