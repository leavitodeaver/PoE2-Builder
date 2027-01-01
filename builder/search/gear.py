"""Gear block (PLAN.md §5.2.3–4): normal bases, uniques, rares built affix by affix, and the runes,
Soul Cores and Idols in their sockets; flasks and charms (normal, magic or unique) the same way, with
their slots switched on only while a boss fight sustains them (builder/search/flasks.py).

Each slot compares every affordable option with item what-ifs (bridge `itemDeltas`): normal bases
(found, not bought), allowed and priced uniques, and in full rounds a rare built for the slot
(builder/search/rares.py). The winner's sockets are then filled. Budget holds at the source: nothing
is proposed that doesn't fit the divine cap with everything else already bought, and unpriced items
are never treated as free. When the cap binds, a budget weight λ (score per divine) makes each
choice weigh its price, so the money goes where it buys the most (a Lagrangian, adjusted after every
full round). Required uniques are equipped first and locked; armour pieces only carry the defence
layers the requested style allows.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import time
import random
import re
from collections.abc import Callable
from dataclasses import dataclass

from builder import clock, rules10
from builder.search import alloys, anoints, cultivated, desecrated, essences, influence, rares
from builder.search import bloodforged  # (ITEMS22: the Conquerors league's Bloodforged suffixes)
from builder.search import coins  # (ITEMS24: Prospero's Coins)
from builder.search import unfinished  # (SEARCHD1 hook: the "Not finished" record)
from builder.search import required_items  # (SEARCHD3: why a required unique has no slot)
from builder.search import wildwood10  # (R10 UNIQ10: the charm slots Pragmatism's Wildwood Empowerment fills)
from builder.search import pool_uniques  # (ITEMS19: Grip of Kulemak's pool lines, chosen per build)
from builder.search import tier_ladder  # (ITEMS30: cheaper modifier tiers and the money's weight, with a budget)
from builder.search.context import ARMOUR_SLOTS, JEWELLERY_SLOTS, SLOT_TYPE, ItemOption, implicit_variant, implicit_variants
from builder.search.flasks import (
    CHARM_SLOTS, FLASK_SLOTS, RECOVERY_FIELDS, Charges, charges_per_second, is_flask_slot,
    recovery_per_second, slot_pool,
    uptime,
)
from builder.search.rares import (
    MAGIC_LIMIT, RUNE_KEEP, SCREEN_KEEP, Affix, AffixPools, RuneCatalog, magic_price, magic_text, rare_price, rare_text,
    NOT_IN_SEALED, exclusion_group, held_keys, is_elemental_resistance, socket_count, socket_limit, unique_text, with_runes, FLUX_NAMES, fluxed,
    ALDUR_RUNES, AldurConverter, aldur_weapon, CATALYSTS, CATALYST_TYPES, catalysable, CATALYSTS_PER_20, CATALYST_QUALITY,
    catalyst_matches, catalysed_text, catalyst_quality, implicit_tags, aldur_implicit_row, mod_lines, roll,
    INHERENT_SKILL,
)
from builder.search.objective import NO_DAMAGE_OFFSET, POINTS_OVER, Goal, deficit_shortfall, goal_value
from builder.search.state import EPSILON, TRIAL_PRICED, Build, trials_that_fit
from builder.search.conditions import FULL_UPTIME, SWITCH_ON

# A flask or charm slot is switched on from SWITCH_ON (7%) of a boss fight, the conditions' number (the user, 9 Nov:
# "if something isn't active at least 7% of the time, it's basically worthless"; AUDIT19's A19-7), and counts whole
# only from FULL_UPTIME (99.5%), like every other part-time effect; between the two it counts at its share (part_time,
# Search.weigh_uptimes; floors are checked with it off). Before, it counted whole from flasks.ACTIVE_UPTIME (90%):
# an overcount of up to x1.11 on what it adds, and a 90% charm met a defence floor (AUDIT19's A19-1, WRONG). One
# number each, no stay-on band: the conditions' 5% stay-on band needs the slot's previous state, which isn't kept here
FLASK_ON = SWITCH_ON
FLASK_WHOLE = FULL_UPTIME
from builder.search.models import GRANTED_FILLED, mana_cap_scale

# A unique's line granting a meta skill with an Energy model (Mjolner: "Grants Skill: Level (1-20) Thundergod's Wrath"),
# or Forgotten Warden's Spirit Vessel
GRANTS_META = re.compile(r"Grants Skill: (?:Level \S+ )?(?:%s)\s*$" % "|".join(re.escape(n) for n in GRANTED_FILLED), re.M)

BASES_PER_SUBTYPE = 3  # normal armour/jewellery bases kept per sub-type, highest level first
# (SEARCHB14, AUDIT49 A49-1, a correctness fix: ON by default) every ring and belt base is kept, as amulets are; "0" turns
# it off (the gate's control arm)
SWITCH_ALL_JEWELLERY = "POE2_SEARCH_ALL_JEWELLERY_BASES"


def all_jewellery_bases() -> bool:
    """POE2_SEARCH_ALL_JEWELLERY_BASES (ON by default; read at call time)."""
    return os.environ.get(SWITCH_ALL_JEWELLERY, "1").strip() != "0"
SHORTLIST = 6  # options per slot rescored between full rounds
ANOINT_KEEP = 8  # notables per anoint the node screen passes to real item what-ifs (anointed)
UNKNOWN_NODE = re.compile(r"unknown passive node (\d+)")  # (ITEMS29: bridge nodeById's error; _anoint_node_deltas)
TRIAL_SHARE = 0.5  # of a fresh full round's time the source-item trials may take (SEARCH21: they took all of it)
REQUIREMENT_FIT_SECONDS = 30.0  # tree re-routing a granted-meta unique's trial may take (fit_requirements)
# On since 11 Nov (the user: "Turn on, fix the search"; the variants are real items, so the search offers them). Off from
# 8 Nov (MECH15) to 11 Nov: then every 2b75b gate run kept Cast on Dodge with 2-3 supports left in its main group,
# caused by e4767b1's "each support once per character" rule, which 58f03f3 (9 Nov) dropped. GEAR4's on/off gates
# (11 Nov): 2b75b x7.15 on vs x5.86 off, 2b75e x22.38 vs x17.05, 2b75d x1.48 on vs x1.77/x2.24 off; 2b75d's x1.48 is
# also what its off-runs reach since 14571fb (MECH40: the round-2 support basin), so its loss isn't the trials alone.
# POE2_VARIANT_TRIALS=0 turns them off for a run.
VARIANT_META_TRIALS = os.environ.get("POE2_VARIANT_TRIALS", "1") != "0"
VARIANT_TRIALS = 2  # a variant base's non-meta variants (Archmage, a herald, ...) tried for real per slot and full round
AFFIX_LIMIT = {"Prefix": 3, "Suffix": 3}
# Equipment restrictions on the build's own lines (COV-B, COVB3). PoB ignores both lines (ModCache: no modifier), so
# without this a build taking the passive could wear what the game won't let it use:
#   Smith's Masterwork (Smith of Kitava): "Can only use a Normal Body Armour"
#   "Can't use Helmets": PoE1 data kept for safety, which no PoE2 build can carry. PoB-PoE2's LegionPassives.lua keeps
#   PoE1's Maraketh Timeless keystone Dance with Death (maraketh_keystone_2) with it, but PoE2 has no jewel that conquers
#   for the Maraketh, and PoE2's own Dance with Death (passive_keystone_dance_with_death) is "25% more Skill Speed while
#   Off Hand is empty and you have a One-Handed Martial Weapon equipped in your Main Hand", with no helmet line (checked:
#   PassiveSkills / KeywordPopups DanceWithDeath; coverage.NO_JEWEL_FACTIONS; poe2db Timeless_Jewel lists keystones only
#   for Heroic Tragedy and Undying Hate; AUDIT26 A26-4). Matched by line, so it moves no build.
#   (SLOTS1, 11 Dec) The Bringer of Rain (Helmet): "Can't use Body Armour": its ONE owner is ITEM_SLOT_RESTRICTIONS below
#   (SEARCHB25, on main; TRAIN178 dropped SLOTS1's second copy here, which ignored SEARCHB25's switch).
# Matched by line, from every allocated passive and equipped item (Build sourceLines), not by passive name.
SLOT_RESTRICTIONS = {
    "Can only use a Normal Body Armour": ("Body Armour", "normal"),
    "Can't use Helmets": ("Helmet", "empty"),
}
# (SEARCHB25; POBA4's redo ranks 534 / 535, routed by the manager 10 Dec 04:21: the search bought a Body Armour beside
# The Bringer of Rain and a second ring beside Thief's Torment: wasted budget, and a delivered item the game won't use)
# Equipment restrictions an ITEM carries. PoB reads both (ModCache "DisablesItem": its calculation drops the disabled
# slot's item), so the score was right, but the gear round still bought and kept the dead item. The game's slot-disabling
# stats (checked: game 26650308 Stats ids matching disable_*slot / cannot_use_* / *disable_other_ring, and every Mods.json
# and PassiveSkills.json row carrying one: disable_chest_slot on UniqueDisableChestSlot1 / DisableChestSlot = "Can't use
# Body Armour"; local_ring_disable_other_ring on UniqueDisablesOtherRingSlot1 / DisablesOtherRingSlot = "Can't use other
# Rings"; cannot_use_non_normal_body_armour on Smith's Masterwork (above); disable_ring_slot_1/2/3, disable_mainhand_slot,
# disable_offhand_slot, virtual_disable_helmet_slot, cannot_use_shield_gloves_or_quiver on no mod or passive row; PoB's
# uniques.json: The Bringer of Rain (Helmet) and Thief's Torment (Ring) are the uniques with these lines; ModCache the
# same two wordings). "Cannot use Charms" (Oasis) is already kept: PoB's CharmLimit OVERRIDE 0 reaches charm_limit, and
# the round skips charm slots past it. Only while the item is equipped and PoB applies its line (sourceLines).
SWITCH_ITEM_SLOT_RULES = "POE2_SEARCH_ITEM_SLOT_RULES"  # ON by default (a correctness fix); "0" is the gate's control arm
ITEM_SLOT_RESTRICTIONS = {"Can't use Body Armour": ("Body Armour", "empty")}
# "Can't use other Rings": every ring slot but the one holding it. PoB disables only Ring 1 <-> Ring 2 (its ModCache tags
# SlotNumber 1 / 2), not a third ring (Unfurled Finger); the game text says "other Rings", so a third one is left empty
# too (MEDIUM: the game's text over PoB's two-slot reading; UNVERIFIED in game)
OTHER_RINGS = "Can't use other Rings"
_LINE_TAGS = re.compile(r"^(\{[^}]*\})+")


def item_slot_rules_on() -> bool:
    """POE2_SEARCH_ITEM_SLOT_RULES (ON by default; read at call time)."""
    return os.environ.get(SWITCH_ITEM_SLOT_RULES, "1").strip() != "0"


def item_lines(raw: str) -> set[str]:
    """An item text's lines without PoB's leading {variant:..}{range:..} tags."""
    return {_LINE_TAGS.sub("", line).strip() for line in (raw or "").splitlines()}


def item_rules(texts: set[str], equipped: dict, slots) -> dict[str, str]:
    """(SEARCHB25) slot -> "empty" from the equipped items' own restriction lines (ITEM_SLOT_RESTRICTIONS, OTHER_RINGS).
    `texts` are the build's applied lines (sourceLines), so a line PoB doesn't apply (an unselected variant's, a hidden
    ring's) restricts nothing."""
    rules = {slot: "empty" for line, (slot, _) in ITEM_SLOT_RESTRICTIONS.items() if line in texts}
    if OTHER_RINGS in texts:
        holders = {s for s, o in equipped.items() if s.startswith("Ring ") and not s.endswith("Swap")
                   and o is not None and OTHER_RINGS in item_lines(o.raw)}
        for s in slots if holders else ():  # (two holders: each is the other's "other Ring", so neither may stay)
            if s.startswith("Ring ") and not s.endswith("Swap") and (s not in holders or len(holders) > 1):
                rules[s] = "empty"
    return rules


def restricts_slots(option) -> bool:
    """Whether an item carries an equipment restriction line (ITEM_SLOT_RESTRICTIONS, OTHER_RINGS)."""
    lines = item_lines(getattr(option, "raw", "") or "")
    return OTHER_RINGS in lines or any(line in lines for line in ITEM_SLOT_RESTRICTIONS)
GRANTED_SKILL = re.compile(r"^Grants Skill: (?:Level \S+ )?")
# Any line granting a skill, the skill's name in group 1 (a unique's raw keeps PoB's {variant:..}{range:..} tags in front)
GRANTED_NAME = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$", re.M)
# Switch for the source-item trials (assumption_trials): POE2_SOURCE_TRIALS=0 turns them off for a run
SOURCE_TRIALS = os.environ.get("POE2_SOURCE_TRIALS", "1") != "0"
AFFIX_ALLOWED = re.compile(r"^([+-]\d+) (Prefix|Suffix) Modifiers? allowed\s*$", re.M)


def affix_limits(base: dict, limits: dict[str, int] = AFFIX_LIMIT) -> dict[str, int]:
    """A rare's prefix and suffix limits on this base: its implicit's "-1 Prefix Modifier allowed" (Absent, Lament and
    Twisted Amulets), "+1 Prefix ..." (Dusk Ring), ... (an Absent Amulet's rare holds 2 and 2; the search had built 3 and 3)."""
    limits = dict(limits)
    for m in AFFIX_ALLOWED.finditer(base.get("implicit") or ""):
        limits[m.group(2)] = max(0, limits[m.group(2)] + int(m.group(1)))
    return limits


# (SLOTS1) a line that pays for EMPTY charm slots: Sacred Flow (Shaman), Magnum Opus (anoint); PoB's EmptyCharms
EMPTY_CHARM_LINE = re.compile(r"empty Charm slot", re.I)
CAPPED_FLASKS = "capped_flasks"  # (SEARCH44: build attribute {slot: raw}: a damage flask switched off for the button cap)


# (R10 ITEMS6) The Feral keystone (KeywordPopups Feral, game-27335028: "Shapeshifting Skills may be used with any Martial
# Melee Weapon / Cannot Dual Wield"; on Dreadroar, Fellflight, Nighthowl): an item line that is the keystone's name alone,
# variant tags allowed. Dual Wielding (KeywordPopups DualWield): "using two Martial Weapons, one in each hand"; the off-hand
# weapon classes the game rules let a skeleton hold (game_rules.yaml off_hand) that are Martial Weapons (KeywordPopups
# MartialWeapon: Axes, Claws, Daggers, Flails, Maces, Spears, Swords; Talismans, Bows, Crossbows, Quarterstaves are
# two-handed or ranged). Sceptres, Wands, Foci, Shields and Quivers aren't Martial Weapons.
FERAL_LINE = re.compile(r"^(?:\{[^}]*\})*Feral\s*$", re.M)
DUAL_WIELD_TYPES = frozenset({"One Hand Mace", "One Hand Sword", "One Hand Axe", "Claw", "Dagger", "Spear", "Flail"})
# (PARSE14) "Can only be wielded in the Main Hand" (Echo of Kalandra's IterExsiliumMainHandOnly; also the rows
# UniqueCanOnlyBeWieldedInMainHand1 and Domhan's UniqueDomhanXesht5): PoB 1.0 parses nothing of it (GAP1's overlay sweep,
# "PoB parses nothing"), so an off hand that takes the item's type (Giant's Blood's Two Hand Sword pairs, game_rules.yaml
# off_hand.passive_exceptions) could hold it and be scored with it: an illegal build, an OVERCOUNT. Such an item is no
# choice for an off-hand slot ("Weapon 2", "Weapon 2 Swap"). Variant tags allowed, as FERAL_LINE.
# (checked: git grep of parse-3 and the open tips over builder / engine / ledger for "wielded in the Main Hand": no reader.)
MAIN_HAND_ONLY_LINE = re.compile(r"^(?:\{[^}]*\})*Can only be wielded in the Main Hand\s*$", re.M | re.I)


@dataclass(frozen=True)
class SlotSpec:
    type: str
    sub_type: str | None = None  # "" means "no sub-type" (caster staves); None means any
    also: tuple[str, ...] = ()  # more item types the slot takes (an off-hand weapon: Sceptre, Dagger, ...)
    # No uniques in this slot: Lord of the Wilds lets a Talisman hold "a non-Unique Sceptre" (game_rules.yaml
    # off_hand.passive_exceptions non_unique)
    non_unique: bool = False
    # Only these bases (non-unique): the main skill comes from a base's implicit only some bases of the type carry
    # (a Withered Wand's Chaos Bolt: skeletons "bases:<type>", Context.granting_bases)
    bases: tuple[str, ...] = ()

    @property
    def types(self) -> tuple[str, ...]:
        return (self.type, *self.also)


def extra_ring_passive(ctx, ascendancy: str) -> str | None:
    """The ascendancy passive that adds a ring slot (Ritualist's Unfurled Finger), if any."""
    for node in ctx.data.tree["nodes"]:
        if node.get("ascendancy") == ascendancy and "+1 Ring Slot" in (node.get("stats") or []):
            return node.get("name")
    return None


OWNED = "owned"  # an ItemOption's confidence for the user's own item: price 0, never counted in the budget


def owned_option(option: ItemOption) -> ItemOption:
    """A required unique the user owns (request.owned_uniques): the same item at price 0; its market price is read
    again for the report (run.py)."""
    market = getattr(option, "market", None) if option.confidence == OWNED else option.price  # (A67-610: a further copy's price)
    return dataclasses.replace(option, price=0.0, confidence=OWNED, market=market)


def owned_counts(ctx) -> dict[str, int]:
    """(UI5) Copies of each unique the user owns: one per request.owned_uniques entry."""
    counts: dict[str, int] = {}
    for name in getattr(ctx.request, "owned_uniques", None) or []:
        counts[name] = counts.get(name, 0) + 1
    return counts


def required_copies(ctx, extra: list[str] | tuple = ()) -> dict[str, int]:
    """(UI5; THE USER 10 Dec: "if I own two of something and want them both used in a build, then I'll add another")
    copies of each required unique: how often require.uniques lists it (at least one for the weapon unique and the
    skeleton's extra uniques). The rule table (builder/request/legal.py) stops more than the slots or a 'Limited to'
    line allow."""
    counts: dict[str, int] = {}
    for name in ctx.compiled.request.require.uniques:
        counts[name] = counts.get(name, 0) + 1
    for name in list(extra) + ([ctx.request.weapon_unique] if getattr(ctx.request, "weapon_unique", None) else []):
        counts[name] = max(counts.get(name, 0), 1)
    return counts


def is_normal(option: ItemOption) -> bool:
    """A Normal-rarity item (a plain base, with or without augments in its sockets)."""
    first = option.raw.split("\n", 1)[0].strip()
    return not option.unique and not option.rare and (first.lower() == "rarity: normal" or not first.startswith("Rarity:"))


RESIST_SWAP_ATTEMPTS = 4  # slot pairs one resist_swap_round tries (two rare builds each; LOW, a search-effort setting)
# The slots resist_swap_round moves resistances into, in order (LOW: SEARCHB1's references put theirs on boots, shield
# and helmet; Weapon 1, the damage slot, never takes them)
RESIST_RECEIVERS = ("Boots", "Helmet", "Body Armour", "Weapon 2", "Belt", "Gloves", "Amulet", "Ring 1", "Ring 2", "Ring 3")
SWITCH_QUICK_FILL = "POE2_SEARCH_QUICK_FILL"  # "1": a full round's quick pick for every empty slot first (OFF by default)
SWITCH_RESIST_SWAP = "POE2_SEARCH_RESIST_SWAP"  # "1": gear_round's full rounds try resist_swap_round (OFF by default)
# (SEARCHB10) Of a full round's time, the share its slot loop leaves for resist_swap_round when the switch is on (LOW, a
# search-effort setting: SEARCHB2's probe POE2T6234 spent 21 s on 4 pairs). Without it the round never ran in a gate:
# at gate budgets every full round runs out inside its slot loop (each task of POE2T8410 / 8412 / 8416 / 8421 ended with
# gear.resume set), so resist_swap_round came after the deadline and tried no pair (8421 = 8406 and 8416 = 8415 task by
# task: the same DPS, gear seconds and evaluations).
RESIST_SWAP_SHARE = 0.3


def resist_swap_split(now: float, deadline: float) -> tuple[float, float]:
    """(the slot loop's deadline, resist_swap_round's) for a full gear round starting at `now`: with
    POE2_SEARCH_RESIST_SWAP=1 the slot loop stops RESIST_SWAP_SHARE of the round's time early, so the swap round gets
    that time even when the loop is cut; otherwise both are `deadline`, as before."""
    if os.environ.get(SWITCH_RESIST_SWAP, "0") != "1":
        return deadline, deadline
    return now + (1.0 - RESIST_SWAP_SHARE) * max(0.0, deadline - now), deadline


# (SEARCHB10; the manager, 26 Nov 01:33) The same starvation for ALL of a full gear round's round-level work after its slot
# loop: character_rune_round (Runic Meridians' character rune sockets), granted_meta_trials and purity_trials each stop
# at the round's deadline, and at gate budgets the slot loop spends it. "1": the slot loop stops ROUND_SHARE of the round's
# time early and that work gets the round's own end (OFF by default).
SWITCH_ROUND_SHARE = "POE2_SEARCH_ROUND_SHARE"
ROUND_SHARE = 0.3  # (LOW, a search-effort setting, as RESIST_SWAP_SHARE)
# A diagnostic: a file path; each full gear round appends one JSON line (the time its round-level work found left)
SWITCH_ROUND_LOG = "POE2_SEARCH_ROUND_LOG"
# (SEARCHB28; the manager 11 Dec 10:28: measure per-slot visit times and the round budget on a real run) A diagnostic: a
# file path; EVERY gear round (full, partial or narrow) appends one JSON line: the time it was given, the source-item
# trials' seconds, and each slot's visit in order (seconds, the score gained) or "skipped" past the deadline. Never read
# by the search.
SWITCH_SLOT_LOG = "POE2_SEARCH_SLOT_LOG"
# (SEARCHB10; the manager, 26 Nov 05:34, SPEED4's research/speed-starved-rounds.md ranked item 0) The full gear round's
# per-slot work (anoints, rune sockets) reaches only its first 1-2 slots in a gate (POE2T7890: 7 full rounds, none past
# its second slot), and finalize runs no gear round, so the delivered 2b75b build's Amulet had no anoint: Lasting Trauma
# x1.126 re-scored the gate's way (POE2T7898). "1": Gear.polish runs once on the finished build (finalize's hook).
SWITCH_POLISH = "POE2_SEARCH_POLISH"
POLISH_SECONDS = 60.0  # (LOW, a search-effort setting) the polish's own time past finalize's, at most POLISH_FINALIZE_RATIO x it
POLISH_FINALIZE_RATIO = 1.0
# The slots the polish visits first: the anoint slot (SPEED4's x1.126 was the Amulet's), then the others in Gear.slots order
POLISH_FIRST = ("Amulet",)


def polish_on() -> bool:
    """POE2_SEARCH_POLISH (OFF by default; read at call time, so a gate arm sets it per run)."""
    return os.environ.get(SWITCH_POLISH, "0").strip() == "1"


# (SEARCHB11; the manager 27 Nov 08:30, a CORRECTNESS fix, default ON; THE USER: our mechanics judge every keep / drop)
# The anoint screen's node what-ifs and Gear.anointed's item what-ifs skip model steps a committed build's score applies:
# on 2b75e's delivered build (TRAIN 154+) both read Marked for Sickness x1.100, The Noble Wolf x1.067 and Decrepifying
# Curse x1.061 where the full score gives x1.000 (the build's Freezing Mark is never applied; POE2T8491 / 8498), so a
# worthless notable could be picked over a real gain (Lasting Trauma x1.110 won there only by x1.110 > x1.100). So each
# anoint step CONFIRMS its best ANOINT_CONFIRM_TRIES candidates (by what-if) with the score a commit gets (Gear.confirmed:
# put, settle, the caller's reweigh; everything put back after) and takes the best confirmed gain, or none. "0" turns it off.
# Which commit score (SEARCHB12, POE2T8501 on 2b75e, 464,558.1): inside the polish (finalize) the confirm reweighs after each
# put (Gear.reweigh = Search.weigh_uptimes), which equals a fresh fair scoring exactly for all four tried (Lasting Trauma
# x1.110, Wasting x1.088, Marked for Sickness / The Noble Wolf x1.000). In gear_round there is no reweigh (gear.py gets none
# from the search): a commit there scores put + settle, whose between-rounds uptime estimate (Search.follow_uptimes) reads
# the two gated notables x1.004 (+0.0036), not x1.100: the confirm then scores an anoint exactly as the round's own commit
# of it would, and the delivered build is scored fully at finalize. A residual possible OVERCOUNT in-search only (a gated
# notable can still be taken when no real gain beats the base); exact everywhere once the search hands gear its reweigh.
SWITCH_ANOINT_CONFIRM = "POE2_SEARCH_ANOINT_CONFIRM"
ANOINT_CONFIRM_TRIES = 3  # (LOW, a search-effort setting) full scores per anoint step, plus one for the step's base


def anoint_confirm_on() -> bool:
    """POE2_SEARCH_ANOINT_CONFIRM (ON by default; read at call time)."""
    return os.environ.get(SWITCH_ANOINT_CONFIRM, "1").strip() != "0"


def polish_seconds(finalize_seconds: float) -> float:
    """The polish's own time for a finalize of `finalize_seconds` (finalize's hook: clock.now() + this)."""
    return min(POLISH_SECONDS, POLISH_FINALIZE_RATIO * max(0.0, finalize_seconds))


def round_split(now: float, deadline: float) -> tuple[float, float, float]:
    """(the slot loop's deadline, the round-level work's, resist_swap_round's) for a full gear round starting at `now`.
    POE2_SEARCH_ROUND_SHARE=1 leaves ROUND_SHARE of the round to all the round-level work; POE2_SEARCH_RESIST_SWAP=1
    alone leaves RESIST_SWAP_SHARE to the swap round only (resist_swap_split); both off: all three are `deadline`."""
    loop, swap = resist_swap_split(now, deadline)
    if os.environ.get(SWITCH_ROUND_SHARE, "0") != "1":
        return loop, loop, swap
    loop = min(loop, now + (1.0 - ROUND_SHARE) * max(0.0, deadline - now))
    return loop, deadline, deadline


def tail_ends(start: float, end: float, now: float, tail: float, swap: float) -> tuple[float, float]:
    """(the round-level work's deadline, resist_swap_round's) once the slot loop is over, at `now`. The slot loop can run
    past its own deadline by a whole slot step (a rare build, a settle: up to ~9.5 s on 2b75b, POE2T8446), so a share
    taken only off the loop's deadline can still leave nothing; with a switch on, its work gets at least its share of
    the round's time from where it really starts. Both switches off: unchanged."""
    span = max(0.0, end - start)
    if os.environ.get(SWITCH_RESIST_SWAP, "0") == "1":
        swap = max(swap, now + RESIST_SWAP_SHARE * span)
    if os.environ.get(SWITCH_ROUND_SHARE, "0") == "1":
        tail = max(tail, now + ROUND_SHARE * span)
    return tail, swap


def round_log(path: str, row: dict) -> None:
    """One JSON line (POE2_SEARCH_ROUND_LOG; a diagnostic, never read by the search). Workers append side by side."""
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        pass
# (SEARCHC1) "0": a socket no rune scored for stays empty, as before (Gear.fill_sockets; ON by default: THE USER 23 Nov,
# never an empty rune socket; a filler never lowers the score)
SWITCH_FILL_SOCKETS = "POE2_SEARCH_FILL_SOCKETS"


def squire_in(groups: list[dict]) -> bool:
    """(ITEMS22) An enabled group holds Summon Squire and a skill it uses (state.Build.squire_weapon_price's test)."""
    for group in groups:
        gems = [g for g in group.get("gems") or [] if g.get("enabled", True)]
        if (group.get("enabled", True) and any(g["name"] == "Summon Squire" for g in gems)
                and any(not g["support"] and g["name"] != "Summon Squire" for g in gems)):
            return True
    return False


def fill_sockets_enabled() -> bool:
    return os.environ.get(SWITCH_FILL_SOCKETS, "1") != "0"


# (SEARCHC1; THE USER 23 Nov: "it's usually within a budget to go for gear with more sockets") A rare or normal item
# also tries one more socket than an Artificer's Orb gives (a natural drop) and two more (that copy corrupted), each priced
# by its route (Gear.extra_socket_trial). DEFAULT ON since SEARCHC7 (the manager, 26 Nov 03:50, by the gate-noise rule):
# --work gate 2b75e, 505 s, seeds 1-3 on 73ed55fd (POE2T7709-7711 vs the shared OFF arm POE2T7697 / 7699 / 7701): ON
# 1,367,511 / 1,135,059 / 1,336,070 (median 1,336,070, spread x1.20) vs OFF 1,024,745 / 1,019,241 / 955,848 (median
# 1,019,241, spread x1.07): x1.31, the worst ON above the best OFF, 0 illegal rares. "0" turns it off
SWITCH_EXTRA_SOCKETS = "POE2_SEARCH_EXTRA_SOCKETS"
# The natural extra socket's price (RESEARCH51 R51-5, 16 paired trade searches, LOW-MEDIUM; the manager 05:40): mostly a
# FLAT premium (+0.1 div common mods, +0.3-1 div good boots / gloves / triple-res bodies, +1-2.5 div better mod sets; the
# Oracle staff x1.7): max(the item + NATURAL_SOCKET_FLAT, the item x NATURAL_SOCKET_PREMIUM)
NATURAL_SOCKET_PREMIUM = 2.0
NATURAL_SOCKET_FLAT = 1.0
EXTRA_SOCKET_FLOOR = 0.01
# A Vaal Orb's chance to add the socket (MEDIUM-LOW, R50-1 3: four outcomes about equally likely, wiki and guide summaries,
# no file gives the weights); one corruption per item, so a miss costs the copy (the upper bound: no resale counted)
CORRUPT_SOCKET_CHANCE = 0.25


# (SEARCHC1) "1": a rare also tries the Void Flux route (Gear.flux_trial). OFF by default until gated
SWITCH_FLUX = "POE2_SEARCH_FLUX"


def flux_enabled() -> bool:
    return os.environ.get(SWITCH_FLUX, "0") == "1"


# (SEARCHC2) "1": a rare weapon also tries the Aldur rune routes (Gear.aldur_trial: Passion / Breath / Ire / Betrayal of
# Aldur turn every elemental damage modifier into the target element, tier for tier). OFF by default until gated
SWITCH_ALDUR = "POE2_SEARCH_ALDUR"


def aldur_enabled() -> bool:
    return os.environ.get(SWITCH_ALDUR, "0") == "1"


# (SEARCHC2) A rare Ring / Amulet also tries catalyst quality (Gear.catalyst_trial). DEFAULT ON since SEARCHC7 (the
# manager, 26 Nov 03:50, by the gate-noise rule): --work gate 2b75e, 505 s, seeds 1-3 on 73ed55fd (POE2T7703-7705 vs the
# shared OFF arm POE2T7697 / 7699 / 7701): ON 1,830,589 / 1,371,536 / 1,339,520 (median 1,371,536, spread x1.37) vs OFF
# 1,024,745 / 1,019,241 / 955,848 (median 1,019,241, spread x1.07): x1.35, the worst ON above the best OFF, 0 illegal
# rares. "0" turns it off
SWITCH_CATALYST = "POE2_SEARCH_CATALYST"


def catalyst_enabled() -> bool:
    return os.environ.get(SWITCH_CATALYST, "1") != "0"


# (SEARCHB20) Catalyst quality on a non-jewellery base that allows it (rares.catalysable: Grasping Mail), OFF until
# measured; "1" turns it on. The trial is the Ring / Amulet one without the Essence of the Breach route (poe2db: that
# Essence works on Rings and Amulets). The body armour keeps its defence quality beside the catalyst's (SEARCHB22; RESEARCH96
# R96-2 (c), HIGH: the implicit is mod ItemCanHaveBaseAndCatalystQuality, stat item_can_have_catalyst_quality_in_addition_
# to_base_quality; poe2db Grasping_Mail the same); SEARCHB20's Quality-0 reading (an UNDERCOUNT) is a row.
SWITCH_CATALYST_BODY = "POE2_SEARCH_CATALYST_BODY"


def catalyst_body_enabled() -> bool:
    return os.environ.get(SWITCH_CATALYST_BODY, "0") == "1"


# (SEARCHC3; R55-12) The Breach Ring quality route: game mod EssenceBreach, local_maximum_quality_+ 20, a Level 1 prefix
BREACH_ESSENCE = "Essence of the Breach"
BREACH_ESSENCE_QUALITY = 20
BREACH_ANNULS = 3  # Orbs of Annulment to take its line off a 3-mod ring, the most it needs (R55-12)
QUALITY_CAP_10 = 50  # (ITEMS1; 1.0.0 line 1556) the hard cap on an item's own quality in 1.0 (catalyst_trial)
BREACH_INFUSER = "Vaal Catalysing Infuser"  # (75%: a labelled row only, its step and corruption chance UNVERIFIED)


# (SEARCHC3) "1": a rare with a full suffix side also tries Serle's Triumph and a fourth suffix (Gear.serle_trial). OFF
# by default until gated
SWITCH_SERLE = "POE2_SEARCH_SERLE"
SERLE = "Serle's Triumph"
# The orbs that can fill its slot and their minimum modifier level (R50 / R55-6, poe2wiki via search: MEDIUM)
SERLE_EXALTS = (("Exalted Orb", 0), ("Greater Exalted Orb", 35), ("Perfect Exalted Orb", 50))


def serle_loop(share: float, per_try: float, others: list, market: float, prices: dict) -> tuple[float, str] | None:
    """The expected cost of landing one chosen suffix at `share` a try, `per_try` div a try (Gear.serle_trial): a miss is
    cleared by an Orb of Annulment, plain (any of the item's modifiers) or with Omen of Dextral Annulment (a suffix only),
    the cheaper; with m others it can hit, it takes a wanted one m / (m + 1) of the time: a fresh copy (`market`)."""
    annul = prices.get(influence.ANNUL)
    if share <= 0 or annul is None:
        return None
    tries = 1 / share
    clears = [(annul, len(others), "an Orb of Annulment")]
    omen = prices.get(influence.ANNULMENT["Suffix"])
    if omen is not None:
        clears.append((annul + omen, sum(1 for a in others if a.type == "Suffix"),
                       f"an Orb of Annulment + {influence.ANNULMENT['Suffix']}"))
    return min((tries * per_try + (tries - 1) * (clear + m / (m + 1) * market), f"each miss cleared by {how}")
               for clear, m, how in clears)


def serle_enabled() -> bool:
    return os.environ.get(SWITCH_SERLE, "0") == "1"


# (SEARCHC3; THE USER 23 Nov: "craft your own with the '60% increased augment' mod") "1": rare Gloves / Boots also try
# Essence of Horror's "60% increased effect of Socketed Augment Items" (Gear.augment_effect_trial). OFF by default until
# gated. The mod's game id; Gloves and Boots only (checked by R50-5: game EssenceMods' one row for this mod; poe2db's
# Essence of Horror page; the 0.4.0 note; trade 23 Nov: 0 helmets / body armours listed with the stat)
SWITCH_AUGMENT_EFFECT = "POE2_SEARCH_AUGMENT_EFFECT"
AUGMENT_EFFECT_MOD = "EssenceLocalRuneAndSoulCoreEffect1"
AUGMENT_EFFECT_TYPES = ("Gloves", "Boots")
HORROR = "Essence of Horror"
OMEN_SUFFIX = essences.OMENS["Suffix"]


# (SEARCHC4) The same stat on weapons: Sovereign Alloy's suffix, "(20-30)% increased effect of Socketed Augment Items"
# (game Mods AlloyEffectOfSocketedAugments1, local_socketed_items_effect_+%, family 3894 like Horror's; its classes are
# alloys.ALLOYS'). Its roll can't be chosen, so it is scored at the middle (25, MEDIUM) with rows at 20 and 30.
AUGMENT_EFFECT_ALLOY_MOD = "AlloyEffectOfSocketedAugments1"
AUGMENT_EFFECT_ALLOY_ROLL = 0.5


# (SEARCHC4; R51-10 #5) "1": a rare whose base grants a skill also tries Perfect Flux ("Upgrades the Skills on an item to
# Level 20", game id CurrencyUpgradeInherentTo20, drop level 75). OFF by default until gated. (SEARCHC8) A UNIQUE with a
# granted skill below level 20 is offered it too (the gear round's full rounds, Gear.perfect_flux_trial): THE USER, 27 Nov
# ~01:55, "perfect flux works on any non-corrupted/non-sanctified item, I know for a fact" (memory
# poe2-crafting-market-rules); never on a Corrupted or Sanctified item, rare or unique.
SWITCH_PERFECT_FLUX = "POE2_SEARCH_PERFECT_FLUX"
PERFECT_FLUX = "Perfect Flux"
PERFECT_FLUX_LEVEL = 20
GRANTED_SKILL_LINE = re.compile(r"^((?:\{[^}]*\})*)Grants Skill: Level (\d+) (.+)$", re.M)  # (a ledger tag may lead it)
SEALED_LINE = re.compile(r"^(?:Corrupted|Sanctified)\s*$", re.M)


# (SEARCHC8; the manager 27 Nov 07:54, RESEARCH69 R69-7) "1": a finished rare (its crafts, quality, runes and anoint
# done) also tries a Vaal Orb's corruption enchant, each one its base can get (rares.corruption_enchants), judged by the
# full score (Gear.corrupt_enchant_trial). OFF by default until gated. Priced as copies corrupted until one gives that
# enchant: (the copy + a Vaal Orb) / (CORRUPT_ENCHANT_SHARE / the base's eligible enchants), the upper bound (a miss's
# resale not counted; a listed enchanted copy may cost less, but no trade source reads rares with enchants: R69-7 (d)).
SWITCH_CORRUPT_ENCHANT = "POE2_SEARCH_CORRUPT_ENCHANT"
CORRUPT_ENCHANT_ROUTE = "Corruption enchant"
# A Vaal Orb's chance to give an enchant on a rare (LOW-MEDIUM, R69-7 (a): no file gives the outcome weights; maxroll's
# four equally likely outcomes, nothing / 1-3 affixes rerolled / an enchant / a special outcome): 1 in 4 where a special
# outcome exists (an extra socket: bases with a socketLimit; wand / staff quality), 1 in 3 elsewhere (rings, amulets,
# belts, quivers)
CORRUPT_ENCHANT_SHARE = 0.25
CORRUPT_ENCHANT_SHARE_PLAIN = 1 / 3
CORRUPT_ENCHANT_SPECIAL_TYPES = frozenset({"Wand", "Staff"})
CORRUPT_ENCHANT_ROLL = 0.5  # its roll can't be chosen: the middle of its range (MEDIUM)


# (SEARCHC9; RESEARCH70 R70-7, the manager's ruling in SEARCHC9's brief, 28 Nov) "1": a unique that "Can be modified
# while Corrupted" (Glimpse of Chaos) also tries ONE of its special corruption enchants (rares.special_corruption_enchants:
# Area of Effect, Cooldown Recovery, Curse Magnitudes, Gain 5-8% of Damage as Extra Chaos, Meta Skill Energy, Presence
# Area, Skill Effect Duration, Warcry Speed), judged by the full score (Gear.glimpse_enchant_trial). BOUGHT, never a craft
# plan (RESEARCH71 R71-3, the manager 28 Nov): priced by the enchant price job's Glimpse rows, UNPRICED (labelled) where
# it has none; the craft alternative shows as rows only. OFF by default until gated.
SWITCH_GLIMPSE_ENCHANT = "POE2_SEARCH_GLIMPSE_ENCHANT"
GLIMPSE_ENCHANT_ROUTE = "Special corruption enchant"
MODIFIABLE_WHILE_CORRUPTED = re.compile(r"^(?:\{[^}]*\})*Can be modified while Corrupted\s*$", re.M)


def glimpse_enchant_enabled() -> bool:
    return os.environ.get(SWITCH_GLIMPSE_ENCHANT, "0") == "1"


def corrupt_enchant_enabled() -> bool:
    return os.environ.get(SWITCH_CORRUPT_ENCHANT, "0") == "1"


def corrupt_enchant_share(base: dict) -> float:
    """A Vaal Orb's chance to give an enchant on a rare of this base (CORRUPT_ENCHANT_SHARE's note)."""
    special = bool(base.get("socketLimit")) or base.get("type") in CORRUPT_ENCHANT_SPECIAL_TYPES
    return CORRUPT_ENCHANT_SHARE if special else CORRUPT_ENCHANT_SHARE_PLAIN


# (SEARCHB23) Gear.deltas takes a flask / charm slot's current item's uptime share out of the objective's factor
# (Gear.own_share): ON by default as a correction (SEARCH65's ITEM_TRIAL_SETTLE precedent); "0" = the old double count
SWITCH_FLASK_OWN_SHARE = "POE2_SEARCH_FLASK_OWN_SHARE"

# (SEARCHC4; R51-10 #4, R52-5) "1": a rare also tries Astrid's Creativity ("Can have 1 additional Crafted Modifier") with
# two Alloys. An item holds one crafted modifier (0.5.0 notes), and the 0.5.0 notes call the Alloys' lines "crafted", so
# the rune is what lets a second Alloy line stay. OFF by default until gated.
SWITCH_ASTRID = "POE2_SEARCH_ASTRID"
ASTRID = "Astrid's Creativity"
ASTRID_KEEP = 3  # Alloy lines (best by a what-if with nothing lost) whose pairs are scored: a search-effort setting


def astrid_enabled() -> bool:
    return os.environ.get(SWITCH_ASTRID, "0") == "1"


def perfect_flux_enabled() -> bool:
    return os.environ.get(SWITCH_PERFECT_FLUX, "0") == "1"


def augment_effect_enabled() -> bool:
    return os.environ.get(SWITCH_AUGMENT_EFFECT, "0") == "1"


def augment_effect_source(base: dict) -> tuple[str, str] | None:
    """(the material, its mod id) that gives this base the augment-effect suffix; None when neither takes it."""
    if base["type"] in AUGMENT_EFFECT_TYPES:
        return HORROR, AUGMENT_EFFECT_MOD
    row = alloys.ALLOYS.get(AUGMENT_EFFECT_ALLOY_MOD)
    return (row[0], AUGMENT_EFFECT_ALLOY_MOD) if row and alloys.item_class(base) in row[1] else None


# Seconds Gear.fill_empty gives each filler item's socket fill (LOW: a search-effort setting; a fill is 1-3 what-if calls)
FILL_EMPTY_SOCKET_SECONDS = 20.0

# (FINALIZE11; the manager 13 Dec 14:56 (3), BUILDTEST10's F31: THE USER's own Benevolence request, POE2T16293, delivered
# white "Unset Ring" x2, a plain Utility Belt and white Boots / Amulet, resistances 16 / 26 / 32 of 75) the last gear round
# was cut before the Helmet ("each kept the item it had"), late_fill's full rounds got no time ("time ran out before real
# items were built and scored for this slot"), and the filler trials and bare_fill fill EMPTY slots only, so a WHITE slot
# no full round reached stayed white. The gear round's LIGHT form: each gear slot late_fill didn't decide that is still
# empty or white (late_slots) gets one rare built in LIGHT_RARE_SECONDS (Gear.build_rare: its base and affix screens, then
# affix by affix on the full score, floor penalties in it, so a missing resistance ranks; cut, it keeps the affixes it has:
# partial beats empty), no sockets or anoints; put on when its what-if scores no lower and adds no game-limit shortfall,
# kept when the budget holds after the put; one uptime weigh after the last. It runs whatever the time left, as the flask
# fill's light form does (every slot reached), so its seconds are in the fillers' reading. A slot it fills keeps a "Not
# finished" row naming the light rare (Continue builds a full one). LOW: 8 s a slot is a time budget. POE2_SEARCH_LIGHT_GEAR=0:
# as before (late_fill's slots past its window stay as they were)
LIGHT_GEAR = os.environ.get("POE2_SEARCH_LIGHT_GEAR", "1") != "0"
LIGHT_RARE_SECONDS = 8.0

# (SEARCHB49; an Ice Shot request, POE2T37298: next to no DPS on a plain white bow, quiver, amulet, rings and belt, though the
# bare gear step had 145 s) build_rare scores every base of the slot (a bow: 36), then every affix alone (24), then adds the
# best affix again and again. With a few seconds a slot the clock ran out after the two rankings and before the first affix, so
# it returned NOTHING and the slot stayed white; or it stopped at one or two lines (FRESH1's D103: 29 of 61 delivered rares).
# The rankings already say what each affix is worth: when the clock cuts the fill, whole items are now put together from them
# and scored in one what-if call (Gear.ranked_fill). A fill that ends in its time is unchanged. =0: as before
RANKED_FILL_ON = os.environ.get("POE2_SEARCH_RANKED_FILL", "1") != "0"

# (FINALIZE12; THE USER 14 Dec ~15:00: "it's still using white items as legitimate options"; the manager's FINALIZE12 brief
# (1a) and THE USER's trade-down rule (memory poe2-build-priorities: over budget, trade down: lower tiers, shift mods between
# slots)) data/results/20261214-143729-run1.json spent 4.999 of 5 div on four rares (Shield 4.15), so light_gear's rares
# for the white Amulet / Rings / Boots had no money (build_rare screens every affix by price within left_for: none fit)
# and the whites were delivered. TRADE DOWN: after light_gear, while a gear slot is still white or empty, the dearest
# priced rare not locked (a donor) is rebuilt on its own base with at most (1 - share) of its price to spend (build_rare
# again: the cheaper tiers and affixes, its floors' stats still ranked), and the money freed builds a light rare in each
# white slot (even shares of what is left, each put only when its own what-if scores no lower and adds no game-limit
# shortfall). The whole change is kept only when the WHOLE build, weighed, scores higher, no further from its floors, no
# game limit added, within the budget; else the build goes back as it was. Shares tried in TRADE_DOWN_SHARES order, over
# at most TRADE_DOWN_DONORS donors, the first kept try per donor ends that donor. The rebuilt donor carries no sockets or
# anoints (a light rare: the keep test reads that loss). LOW: the shares and counts are search-effort settings.
# POE2_SEARCH_TRADE_DOWN=0: off (before: the whites stay)
TRADE_DOWN = os.environ.get("POE2_SEARCH_TRADE_DOWN", "1") != "0"
TRADE_DOWN_SHARES = (0.5, 0.25)
TRADE_DOWN_DONORS = 2
# (FINALIZE12 round 3 (3); the manager 15 Dec 23:10: "trade-down should leave money for white flasks / charms ... your
# pick, labelled") POE2T28105: trade_down's even shares spent all but 0.02 div, then the flask fill put a white Ultimate
# Mana Flask in Flask 2 and no magic one fit the 0.02 left. The flask fill comes after trade_down, so trade_down keeps
# FLASK_RESERVE_DIV back for each flask / charm slot still empty or white (Gear.flask_reserve) before it shares the money
# out. LOW: 0.05 div a slot, a labelled guess at a magic flask / charm's price (POE2T28105's magic Flask 1 cost 0.01;
# the magic price model prices one by its affixes); what the flasks don't use is left for spend_leftover.
# POE2_SEARCH_FLASK_RESERVE_DIV=0: none (before)
FLASK_RESERVE_DIV = float(os.environ.get("POE2_SEARCH_FLASK_RESERVE_DIV", "0.05"))

# (FINALIZE12; the manager's brief (1b): 20261214-145322-run2 / 150351-run3, "one part" runs from run1's result, labelled
# run1's white Rings / Boots / Mana flask "yours (from your PoB code)" and counted run1's four rares (4.999 div) at 0, so
# the Amulet part spent 4.36 div more on a 5 div budget) A seed item's label and price by its real origin:
# - a WHITE (Normal) gear item is nobody's choice: SEED_WHITE, price 0, filled like an empty slot (late_slots / light_gear
#   / trade_down reach it; a focus run leaves it unlocked, focus.lock_all);
# - with request.origin (a Continue / one-part run), every other non-unique item is the tool's own from that result:
#   KEPT_PREFIX + the result's name, at the price that result gave it (its own label after it); not in origin.items (a
#   request made before them): said, not counted;
# - else the user's own PoB code: SEED_YOURS, price 0, as before.
# POE2_SEARCH_SEED_ORIGIN=0: every non-unique seed item SEED_YOURS at 0 (before).
SEED_ORIGIN = os.environ.get("POE2_SEARCH_SEED_ORIGIN", "1") != "0"
# (FINALIZE12; the manager's ruling (2), 15 Dec 21:40: "a white flask or charm is a white item too: same rule (a magic one
# where it scores higher, within budget)") POE2T28104 delivered a white Ultimate Life Flask (the flask fill's plain base,
# after light_gear and trade_down had run). With this switch: a seed's white flask / charm is SEED_WHITE too, and after
# the flask fill each white flask / charm slot gets light_gear's one build (build_rare's magic form), put on when it scores
# no lower and adds no game-limit shortfall, kept within the budget. POE2_SEARCH_LIGHT_FLASKS=0: off (before)
LIGHT_FLASKS = os.environ.get("POE2_SEARCH_LIGHT_FLASKS", "1") != "0"
# (FINALIZE12; the manager's ruling (6), 15 Dec 21:40: "spend leftover budget on upgrading the light rares (the biggest
# gain per divine first). The budget number is the only limit") POE2T28104 spent 4.00 of 5 div: trade_down freed 2.40 and
# its light rares cost 1.36. Gear.spend_leftover, last in fill_empty: each light rare / magic item the fill put in this
# finalize (light_gear, trade_down, the white flasks' pass) is built again with all the money left plus its own price
# (left_for), each upgrade's what-if gain per divine of its extra price ranked, and the best put on in that order while
# the budget holds, each one kept when the build scores higher with no game limit added. POE2_SEARCH_SPEND_LEFTOVER=0:
# off (before)
SPEND_LEFTOVER = os.environ.get("POE2_SEARCH_SPEND_LEFTOVER", "1") != "0"
SEED_YOURS = "yours (from your PoB code)"
SEED_WHITE = "a white base from the starting build: not counted as yours, filled like an empty slot"
KEPT_PREFIX = "kept from your earlier result"
SEED_LABELS = (SEED_YOURS, SEED_WHITE, KEPT_PREFIX)  # (run.result keeps these: no price-model relabel)


def seed_item_label(slot: str, base: str, rarity: str, origin) -> tuple[float, str]:
    """(FINALIZE12, SEED_ORIGIN's note) A non-unique seed item's (price, confidence). `origin`: request.origin or None."""
    if not SEED_ORIGIN:
        return 0.0, SEED_YOURS
    if (rarity or "").upper() == "NORMAL" and (LIGHT_FLASKS or (not is_flask_slot(slot) and slot not in CHARM_SLOTS)):
        return 0.0, SEED_WHITE
    if origin is None:
        return 0.0, SEED_YOURS
    result = getattr(origin, "result", None) or "(unnamed)"
    entry = (getattr(origin, "items", None) or {}).get(slot) or {}
    if entry.get("owned"):  # (the user's own there: setup_owned puts it back as theirs)
        return 0.0, OWNED
    if entry and entry.get("base") == base and entry.get("price") is not None:
        label = entry.get("confidence")
        if str(label or "").startswith((SEED_YOURS, KEPT_PREFIX)):  # (UI10, AUDIT107: it grew by a "kept from" a run)
            return float(entry["price"]), label
        return float(entry["price"]), f"{KEPT_PREFIX} {result}" + (f" ({label})" if label else "")
    return 0.0, f"{KEPT_PREFIX} {result} (its price there isn't known: not counted in the budget)"


# (SEARCHB16; the manager 1 Dec 17:08: a white item in a delivered build is an empty slot in disguise) "0" turns Gear.late_fill
# off: before the filler pass, each gear slot the search left empty or white gets a full gear round's work on that slot alone
# (a rare built, every unique and base scored, sockets, anoints), kept only if the exactly weighed score rises. It runs only
# with the time finalize hands it (fill_empty's `seconds`: at most LATE_FILL_SECONDS and LATE_FILL_RATIO x finalize's own)
SWITCH_LATE_FILL = "POE2_SEARCH_LATE_FILL"
LATE_FILL_SECONDS = 60.0  # (LOW, a search-effort setting, as POLISH_SECONDS)
# (FINALIZE5) Gear.late_fill's hard stop at its window (POE2_SEARCH_LATE_FILL_HARD=0: none); its slack past the window
LATE_FILL_HARD = os.environ.get("POE2_SEARCH_LATE_FILL_HARD", "1") != "0"
LATE_FILL_GRACE = 1.0
LATE_FILL_RATIO = 1.0  # (LOW, a search-effort setting, as POLISH_FINALIZE_RATIO)


# (SEARCH71; COV80's bt6 (y) / bt8 (cc): a level-92 CI build delivered WEARING 2 OF ITS 10 ITEMS, resistances -12 / -7 / 12:
# the filler pass puts only an item that raises the score or adds defence / movement, so a slot where none did stayed EMPTY)
# The manager's rule (9 Dec): a delivered build never has an empty gear slot. After the filler pass, each gear slot still
# empty (not a flask / charm slot, not one the skeleton keeps empty, not locked) gets the best-scoring item it can still
# afford that adds no game-limit shortfall (an attribute requirement it can't meet); a slot nothing fits keeps its reason
# (Gear.empty_left, said in the result). POE2_SEARCH_NO_EMPTY_SLOT=0: old.
NO_EMPTY_SLOT = os.environ.get("POE2_SEARCH_NO_EMPTY_SLOT", "1") != "0"
# (FINALIZE2; UIBREAK3's F41 via the manager 11 Dec 07:28, THE USER's time rule: a run keeps near the time asked) the filler
# pass's scored trials and their socketing had no window: a 120 s bt3 run on 1 worker (POE2T20708) reached finalize with 9
# empty slots and its "fillers" step took 410 s. After late_fill, the trials get max(FILLERS_MIN_SECONDS, finalize's
# seconds x FILLERS_RATIO); slots past it skip the trials and get bare_fill's one best affordable item (never empty:
# partial beats empty), said in Gear.fillers_cut. Time budgets (LOW). POE2_SEARCH_FILLERS_BOUND=0: no window (before)
FILLERS_BOUND = os.environ.get("POE2_SEARCH_FILLERS_BOUND", "1") != "0"
FILLERS_MIN_SECONDS = 20.0
FILLERS_RATIO = 1.0
# (FINALIZE3; F41 (b), the manager's ruling 11 Dec 10:27) past the trials' window (or finalize's hard end), bare_fill
# scores a SHORT list per slot instead of every candidate: POE2T20709's "fillers" step took 734 s with the trials' window
# already ended, bare_fill's what-if batches over every base and unique being most of it. The list: the BARE_SHORT
# candidates with the highest item level (the higher bases carry more defence), cheapest first among equals. A slot is
# still never left empty for it (partial beats empty); the row says the short list was used. A time budget (LOW).
# POE2_SEARCH_BARE_SHORT=0: every candidate (before)
BARE_SHORT = 6
BARE_SHORT_FALLBACK = os.environ.get("POE2_SEARCH_BARE_SHORT_FALLBACK", "1") != "0"  # (FINALIZE4, A67-166: bare_fill)
# (SEARCHB29; the manager 12 Dec 06:08, job 2: BUILDTEST6's "no flasks on any of 15 results" (btlaskcount.py: every result's
# flasks []), and the manager 11 Dec 11:13: "the finishing pass that fills empty slots skips FLASK slots on purpose") After
# bare_fill, each EMPTY flask slot and each empty charm slot the belt allows (late_slots' rule) gets the best-scoring
# flask / charm it can afford (one what-if batch, price-adjusted), kept only when the weighed score doesn't fall, no game
# limit is added, no floor gets further and the budget holds; else the next best, up to FLASK_FILL_TRIES. Why: finalize calls
# fill_empty without late_fill's `rescore`, so late_slots(flasks=False) left the flask slots out, the filler pass and
# bare_fill skip them, and only a gear round could fill them, which short runs never reach (SEARCHB28's slot logs). A
# delivered build with no Life or Mana flask isn't a playable one. The keep test is the fillers' one-weigh reading, which
# reads a flask's part-time effects a little high (POE2T10103: x1.04 there, x0.989 settled): a flask kept on it may cost
# ~1% of the score where the settled reading would have refused it (MEDIUM-LOW; said in the filler row).
# POE2_SEARCH_FLASK_FILL=0: off (before).
FLASK_FILL = os.environ.get("POE2_SEARCH_FLASK_FILL", "1") != "0"
FLASK_FILL_TRIES = 2  # (LOW, a search-effort setting: each try is a put, settle and weigh)
# (FINALIZE10; the manager 13 Dec 08:13: "bound its weighs by the reserve / cut tries past the hard end") the flask
# fill was finalize's largest unbounded cost on t179: 52-208 s (POE2T24157 bt14 112.5 s over 3 slots; bt11 seeds 0 / 4 / 5
# 52.1 / 72.4 / 89.4 s, 159.7 / 207.9 s on a loaded PC), each slot a what-if batch over EVERY candidate plus a put,
# settle and uptime weigh (~20 s) even past its window. Started past the window it now runs its light form
# (flask_fill's note): bare_short_list's BARE_SHORT candidates per slot and ONE weigh for all the slots; failing that,
# the old one try per slot. The keep test on the group is the same checks once, plus each flask's own what-if score not
# lower (a flask that lowers the score can't ride on another's gain; its part-time effects are judged unweighed there,
# MEDIUM-LOW, as the one-weigh reading already is). A time budget (LOW). POE2_SEARCH_FLASK_LIGHT=0: as before
FLASK_LIGHT = os.environ.get("POE2_SEARCH_FLASK_LIGHT", "1") != "0"


def hard_count(deficits) -> int:
    """How many game-limit deficits (hard True) a deficits list holds."""
    return sum(1 for d in deficits if d[2] is True)


def bare_short_list(options: list) -> list:
    """(FINALIZE3, F41 (b)) bare_fill's short list: the BARE_SHORT options with the highest item level, cheapest first
    among equals, then by name (a fixed order)."""
    return sorted(options, key=lambda o: (-(o.level or 0), o.price or 0.0, o.name))[:BARE_SHORT]


# (SEARCHB28; the manager 11 Dec 10:28: every slot visited within a run) THE LATE FILL'S ORDER SCREEN GETS A SHARE OF ITS
# WINDOW, not all of it. Gear.late_order screened EVERY late slot (late_screen: two what-if batches each) before the first
# real try, and on a short run that took the whole window: POE2T21000 (bt9, 300 s, 1 engine) and POE2T21003 (bt6) noted
# every late slot (5 and 8 of them, in late_order's sorted order) "time ran out before real items were built" with no
# late-fill visit in their slot logs, as POE2T17098 did (bt6: its Mana flask slot listed first, never tried). With the
# switch, the screen runs only until LATE_SCREEN_SHARE of the window is gone, the slots in their fallback order (empty
# before white, then the slots' own order); the slots it didn't reach follow the screened ones in that same order. The
# keep test stays late_fill's. LATE_SCREEN_SHARE = 0.25 (LOW, a search-effort setting). POE2_SEARCH_LATE_SCREEN_CAP: ON by
# default (the late fill did nothing in 3 of 3 short runs); "0" the old full screen.
SWITCH_LATE_SCREEN_CAP = "POE2_SEARCH_LATE_SCREEN_CAP"
LATE_SCREEN_SHARE = 0.25


# (SEARCHB29; the manager 11 Dec 12:24 (SEARCHB28's Q2) and 12 Dec 06:08, job 3) THE LATE FILL'S WEIGH, ONE REWEIGH. Its
# weigh() was reweigh, settle, reweigh (SEARCHB16's drift guard, POE2T10103), once at the start and once after each slot's
# try; on short runs that ate the window: POE2T21015 (bt6) 22.7 of 26 s on the starting weigh alone, so no slot was tried;
# POE2T21026 (bt3, 300 s, 1 engine) 8.1 s of 26. SEARCHB28's 09e9d926f logs both readings (slot log "late_weighs": [first
# reading after one reweigh, full reading, seconds of each part]). With the switch, weigh() is the one reweigh: the
# settle + second reweigh (~3.9 s a weigh in 21026) is skipped. The keep test, the rescore (flasks / charms) and every
# other caller are unchanged. Evidence (SEARCHB29.report.md): 4 logged pairs on 2 builds (POE2T21026 bt3, 21028 bt6), the
# first reading within 0.0024 of the full one (log-score units), no keep decision flipped; the skipped half took 3.9 /
# 3.9 / 10.9 / 8.5 s (21028's starting weigh 17.6 s of its 26 s window). ON by default (a small sample, MEDIUM: the
# full weigh stays one switch away). POE2_SEARCH_LATE_WEIGH_ONCE: "0" off (the full weigh), else on.
SWITCH_LATE_WEIGH_ONCE = "POE2_SEARCH_LATE_WEIGH_ONCE"


def late_weigh_once_on() -> bool:
    """POE2_SEARCH_LATE_WEIGH_ONCE (ON by default; read at call time)."""
    return os.environ.get(SWITCH_LATE_WEIGH_ONCE, "1").strip() != "0"


def late_screen_cap_on() -> bool:
    """POE2_SEARCH_LATE_SCREEN_CAP (ON by default; read at call time)."""
    return os.environ.get(SWITCH_LATE_SCREEN_CAP, "1").strip() != "0"


def late_fill_on() -> bool:
    """POE2_SEARCH_LATE_FILL (ON by default; read at call time)."""
    return os.environ.get(SWITCH_LATE_FILL, "1").strip() != "0"


# (SEARCHB21; the manager 5 Dec 17:02) EITHER-SLOT FLASKS, POE2_SEARCH_EITHER_SLOT_FLASKS (OFF until MECHC96's flask pool
# read by BASE lands and a gate set measures it). Waistgate's "Life and Mana Flasks can be equipped in either slot" (stat
# on the unique belt, Mods UniqueLifeManaFlaskAnySlot1; PoB's Data/Uniques/belt.lua; its ItemsTab only lets a Life Flask
# into Flask 1 and a Mana Flask into Flask 2, but CalcPerform's mergeFlasks reads each flask by its base, not its slot,
# and keeps one buff per base) lets a build carry two Life or two Mana flasks: Lavianga's Spirits (constant Mana flask
# effect) beside Melting Maelstrom (a damage Mana flask) is the DPS pair it opens. With the switch on and the line on an
# equipped item, each flask slot's offer is BOTH pools (the slot's own candidates first, then the other slot's, one copy
# of each item text), so a full round can try either flask in either slot. Our own flask code read the pool from the
# slot (flasks.FLASK_SLOTS) until MECHC96: with the switch off nothing changes.
# ON BY DEFAULT (SEARCHB24, the manager 9 Dec 01:39: "switch ON if your own probes show it is correct and doesn't lose DPS
# on the gate builds"): MECHC96's pool-by-base read (a43aa62d) is in t170, PoB's slot check takes either flask while the
# line is worn (bridge, ad14ab2a9); probes POE2T12909 (OFF) / 12910 (ON), 2b75d s2 with Waistgate worn: the ON offer holds
# both pools in each slot (a Mana flask tried in Flask 1) and no slot's best score moved (no loss); a build without the line
# is untouched (either_slot_flasks needs it), and a swap is kept only on a gain. POE2_SEARCH_EITHER_SLOT_FLASKS=0: the old
# reading.
SWITCH_EITHER_SLOT_FLASKS = "POE2_SEARCH_EITHER_SLOT_FLASKS"
EITHER_SLOT_LINE = re.compile(r"^Life and Mana Flasks can be equipped in either slot$", re.I | re.M)


def either_slot_flasks_on() -> bool:
    """POE2_SEARCH_EITHER_SLOT_FLASKS (ON by default since SEARCHB24; =0 off; read at call time)."""
    return os.environ.get(SWITCH_EITHER_SLOT_FLASKS, "1").strip() != "0"


def either_slot_flasks(equipped: dict) -> bool:
    """Whether a flask slot takes either pool: the switch on and an equipped item (Waistgate) carries the line."""
    if not either_slot_flasks_on():
        return False
    return any(option is not None and slot not in FLASK_SLOTS and EITHER_SLOT_LINE.search(getattr(option, "raw", "") or "")
               for slot, option in (equipped or {}).items())


def flask_slot_pool(slot: str, raw: str | None) -> str | None:
    """(SEARCHB22; MECHC96 routed gear.py's readers to SEARCH-B) The pool of the flask `raw` in `slot`: its BASE's through
    MECHC96's flasks.slot_pool(slot, raw) (a43aa62d: with Waistgate's line a Mana flask may sit in Flask 1), the slot's own
    pool where that isn't in the tree yet (the old answer, which is also every build's answer without the line)."""
    try:
        return slot_pool(slot, raw)
    except TypeError:  # (flasks.slot_pool before a43aa62d takes the slot alone)
        return slot_pool(slot)


def either_slot_options(slot: str, pools: list[list]) -> list:
    """`slot`'s offer when either pool fits: its own pool's candidates first, then the other's, each item text once.
    `pools`: each flask slot's own candidates, in FLASK_SLOTS order."""
    own = list(FLASK_SLOTS).index(slot)
    out, seen = [], set()
    for option in [*pools[own], *(o for i, pool in enumerate(pools) if i != own for o in pool)]:
        if option.raw not in seen:
            seen.add(option.raw)
            out.append(option)
    return out


# (SEARCHB18; the manager 3 Dec 20:05, from JEWEL14 / AUDIT57) THE EXTRA PARTIAL GEAR PASS, POE2_SEARCH_EXTRA_GEAR_PASS (OFF
# until gated): JEWEL13's POE2_SEARCH_JEWEL_SOCKET_UNIQUES (217cadca) made 2b75e about x5 stronger (median x5.16, OFF 299,407 /
# 230,527 / 58,403 -> ON 1,189,974 / 652,846 / 1,688,576; AUDIT57 found those builds real), NOT through jewels (no ON build wore a
# jewel-socketed unique) but because its trial first ran ONE partial gear round (Gear.gear_round(full=False): the shortlisted
# options and built rares rescored in every slot) in each FULL jewel round and kept its gains: 138-148 score points per ON gate
# against 6-7 OFF, mostly in the first full jewel round. Here that pass alone: in a pass whose jewel round is full (a sweep, or
# the gear kicked), one partial gear round right after the jewels step, the hard-stop checkpoint off meanwhile as JEWEL13's
# (a slot's swap taken back mid-round must not be what a hard stop keeps). Why it pays (reasoned, UNVERIFIED): the pass's gear
# step runs FIRST, before the supports, the tree and the jewels move; a second rescore after them re-buys items for the build
# they left (a tree that moved Life or resistances, a support that changed which stats pay). Differences from JEWEL13's ON:
# it runs whether or not any jewel-socketed unique is a trial candidate (JEWEL13's ran only then), and after the whole jewel
# round rather than inside it. Off: the step list is unchanged (no step added).
SWITCH_EXTRA_GEAR_PASS = "POE2_SEARCH_EXTRA_GEAR_PASS"


def extra_gear_pass_on() -> bool:
    """POE2_SEARCH_EXTRA_GEAR_PASS (OFF by default; read at call time, so a gate arm sets it per run)."""
    return os.environ.get(SWITCH_EXTRA_GEAR_PASS, "0").strip() == "1"


def extra_gear_round(gear: "Gear", deadline: float) -> bool:
    """One partial gear round with the hard-stop checkpoint off (JEWEL13's trial_gear_round)."""
    if clock.now() > deadline:
        return False
    hook = getattr(gear, "checkpoint", None)
    gear.checkpoint = None
    try:
        return gear.gear_round(deadline, full=False)
    finally:
        gear.checkpoint = hook


def with_extra_gear_pass(steps: list[tuple], gear: "Gear", deadline: float, full: bool) -> list[tuple]:
    """(Search.blocks' hook) The pass's steps with the extra partial gear round right after "jewels" when the switch is on
    and the jewel round is full; else `steps` itself, unchanged."""
    if close_gap_on():  # (SEARCHB24: the close-the-gap step at the pass's end, POE2_SEARCH_CLOSE_GAP)
        steps = [*steps, ("close gap", gear.close_gap, (deadline,))]
    if not full or not extra_gear_pass_on():
        return steps
    names = [step[0] for step in steps]
    at = names.index("jewels") + 1 if "jewels" in names else len(steps)
    return [*steps[:at], ("extra gear pass", lambda d: extra_gear_round(gear, d), (deadline,)), *steps[at:]]


# (SEARCHB24; THE USER's adaptive-search rule, the manager 16:49: "relevance-weighted, never a fixed order") The full gear
# round's SLOT ORDER. Before: the slots' fixed order (weapons, armour, then Amulet / Rings / Belt, flasks, charms), a cut
# round resuming where it stopped, so on a short round the jewellery came last and was never reached (SEARCHT1's bt9: a
# caster's +1 Spell levels / 38% Spell rings and +3 Projectile amulet never searched, gear x3.9 lost; SEARCHD13's
# POE2T17165: bt02's Staff line cut at Helmet in its one full round, 7 slots bare in all 5 tasks). With the switch on:
#   - order: EMPTY slots first, then slots no full round has measured since they were last skipped, then the rest by the
#     score each one's last visit gained (most first); ties keep the slots' own order;
#   - a SLICE of the slot loop's time per slot: each slot's own work (its rare, sockets, anoint, trials) ends by
#     now + SLOT_SLICE x (the loop's time left / the slots left), so one slot's rare can't take the whole round; the
#     slot loop itself still stops at its deadline, and the slots it skips are marked unmeasured, so they go first next.
# SLOT_SLICE = 2 (LOW, a search-effort setting: a slot may take twice its even share when the ones before it were quick).
# Off: the fixed order and the resume rotation, every slot's work up to the loop's deadline, exactly as before.
SWITCH_SLOT_ORDER = "POE2_SEARCH_SLOT_ORDER"
SLOT_SLICE = 2.0


def slot_order_on() -> bool:
    """POE2_SEARCH_SLOT_ORDER (OFF until gated; read at call time)."""
    return os.environ.get(SWITCH_SLOT_ORDER, "0").strip() == "1"


# (SEARCHB27; the manager 11 Dec 05:41, GGG2's flask follow-up) RESERVED TIME FOR THE EMPTY FLASK AND CHARM SLOTS. They
# come last in the slot list, and a full gear round that runs out of time stops at the slot it reached: all 6 saved bt runs
# of SEARCHB26 stopped before "Body Armour / Ring 1 and the slots after it", and BUILDTEST7's bt5 / bt6 (300 s, 1 engine)
# before "Weapon 2" (POE2T17091 again on t177: no flask, Mana paid x0.53, while a Flask 2 visit alone keeps a magic Mana
# flask for x1.79 DPS, POE2T17089). With the switch on, a full round's other slots stop early by the time the EMPTY, usable
# flask / charm slots need (each slot's last measured visit, FLASK_VISIT_GUESS before one), at most FLASK_RESERVE_MAX of
# the slot loop's time; those slots keep the loop's whole deadline, so a cut round reaches them (the round still resumes
# at the first slot it cut). A filled slot gets no reserve (the normal rotation upgrades it). FLASK_VISIT_GUESS = 45 s:
# one Flask 2 visit on bt6 with 1 engine took 46 s (POE2T17093: real trials 34 s, the magic-flask craft 30 s of it);
# FLASK_RESERVE_MAX = 0.3 (both LOW, search-effort settings, as ROUND_SHARE). Before (948b5795e) a flat 10% of the loop,
# too little for one visit. POE2_SEARCH_FLASK_RESERVE: OFF until gated ("1" on).
SWITCH_FLASK_RESERVE = "POE2_SEARCH_FLASK_RESERVE"
FLASK_VISIT_GUESS = 45.0
FLASK_RESERVE_MAX = 0.3


# (SEARCHB27; the manager 08:31, BUILDTEST7 F4a) THE COST-CUT BUILD'S MANA FLASK FIRST IN THE LATE FILL. In a short run the
# full gear round gets almost no time (bt6, 300 s, 1 engine: each full round's slot loop 5.7-5.9 s for every slot,
# POE2T17096's round log), so the flask slots, last, are never reached, and the late fill (Gear.late_fill, at most
# LATE_FILL_SECONDS) put them after every gear slot (late_order: "their rolled affixes raised no score", read while the
# screen was blind to them: SEARCHB26 / 0eac92859). A build whose main skill is cut to what its Mana pays
# (mana_cap_scale < 1, Assumptions' Mana cap) gains most from a Mana flask: bt6 x1.79 (a magic Mana flask, POE2T17089),
# bt9 x1.44 (Uhtred's Chalice, POE2T17088), bt02 x1.015 (cap 0.94, POE2T17090); one visit ~46 s with 1 engine (POE2T17093).
# With the switch, such a build's EMPTY Mana flask slot (flasks.FLASK_SLOTS' "Mana" slot) goes first in late_order; the
# keep test stays late_fill's. The build decides: no cut, no change. POE2_SEARCH_LATE_FLASK_FIRST: OFF until gated.
SWITCH_LATE_FLASK_FIRST = "POE2_SEARCH_LATE_FLASK_FIRST"


def cost_cut_flask_slots(build) -> list[str]:
    """The empty Mana flask slot(s) of a build whose main skill's use is cut to what its Mana pays (LATE_FLASK_FIRST)."""
    if os.environ.get(SWITCH_LATE_FLASK_FIRST, "0").strip() != "1":
        return []
    try:
        cut = mana_cap_scale(build) < 1.0 - 1e-9
    except (TypeError, ValueError):
        return []
    if not cut:
        return []
    return [s for s, pool in FLASK_SLOTS.items() if pool == "Mana" and s not in getattr(build, "locked_slots", ())
            and (getattr(build, "equipped", None) or {}).get(s) is None]


def flask_reserve_on() -> bool:
    """POE2_SEARCH_FLASK_RESERVE (OFF until gated; read at call time)."""
    return os.environ.get(SWITCH_FLASK_RESERVE, "0").strip() == "1"


def reserve_cut(start: float, deadline: float, open_slots: list[str], visits: dict[str, float] | None = None) -> float:
    """The slot loop's deadline for the slots that are NOT flask / charm slots: early by the visit time `open_slots` (the
    empty, usable flask / charm slots) need (`visits`: each one's last measured seconds; FLASK_VISIT_GUESS without one),
    at most FLASK_RESERVE_MAX of the loop's time (flask_reserve_on); else `deadline`."""
    if not flask_reserve_on() or not open_slots:
        return deadline
    need = sum((visits or {}).get(s, FLASK_VISIT_GUESS) for s in open_slots)
    return deadline - min(need, FLASK_RESERVE_MAX * max(0.0, deadline - start))


# (SEARCHB28; the manager 11 Dec 10:28: size the round from the measured visit cost so EVERY slot gets visited) THE EMPTY
# SLOTS' ROUND SIZED TO THEIR VISITS. A line's once-per-line round over its EMPTY gear slots (inner's EMPTY_GEAR_FIRST, the
# narrow gear_round) had GEAR_SHARE (0.4) of the task, and one slot's visit costs more than a whole share: the slot logs of
# POE2T21000 / 21003 / 21004 / 21005 (300 s, 1 engine) and 21002 (600 s, 3 engines) read 7-26 s a visit, so the round
# reached 1-2 of its 6-8 empty slots (bt6: Helmet and Body Armour; Gloves, Boots, Amulet, Rings, Belt empty to finalize,
# where bt6's Life / resistance / movement speed floors were short). With the switch, the round's end is its empty slots'
# visit time (each slot's last measured visit on this line, else the line's mean visit, else EMPTY_VISIT_GUESS), never
# less than the old share and at most EMPTY_GEAR_MAX_SHARE of the task's time left. EMPTY_VISIT_GUESS = 10 s (the measured
# visits' middle), EMPTY_GEAR_MAX_SHARE = 0.75 (both LOW, search-effort settings): the rest of the pass keeps a quarter (the
# narrow round on every task, not once, lost 2b75e ~x0.5, POE2T7435 / 7436). POE2_SEARCH_EMPTY_GEAR_SIZED: OFF until
# gated ("1" on); off, the old share and no extra clock read.
SWITCH_EMPTY_GEAR_SIZED = "POE2_SEARCH_EMPTY_GEAR_SIZED"
EMPTY_VISIT_GUESS = 10.0
EMPTY_GEAR_MAX_SHARE = 0.75


def empty_gear_sized_on() -> bool:
    """POE2_SEARCH_EMPTY_GEAR_SIZED (OFF until gated; read at call time)."""
    return os.environ.get(SWITCH_EMPTY_GEAR_SIZED, "0").strip() == "1"


def empty_round_cut(now: float, deadline: float, slots: list[str], visits: dict[str, float] | None,
                    share: float) -> float:
    """The empty slots' round's end: `share` of the time left (the old cut), or with EMPTY_GEAR_SIZED the slots' visit
    time (`visits`: slot -> its last measured seconds; the mean of them, else EMPTY_VISIT_GUESS, for a slot without one),
    at least the old cut, at most EMPTY_GEAR_MAX_SHARE of the time left; never past `deadline`."""
    span = max(0.0, deadline - now)
    if not empty_gear_sized_on():
        return min(deadline, now + share * span)
    known = [v for v in (visits or {}).values() if v > 0]
    guess = sum(known) / len(known) if known else EMPTY_VISIT_GUESS
    need = sum((visits or {}).get(s, guess) for s in slots)
    return min(deadline, now + min(max(share * span, need), EMPTY_GEAR_MAX_SHARE * span))


def adaptive_order(slots: list[str], empty: Callable[[str], bool], gains: dict[str, float]) -> list[str]:
    """`slots` empty first, then unmeasured (no entry in `gains`), then by measured gain (most first); stable."""
    def key(item: tuple[int, str]) -> tuple[int, int, float, int]:
        i, slot = item
        gain = gains.get(slot)
        return (0 if empty(slot) else 1, 0 if gain is None else 1, -(gain or 0.0), i)
    return [slot for _, slot in sorted(enumerate(slots), key=key)]


def placeholder(option) -> bool:
    """(SEARCHB25) An empty slot or one holding only a plain Normal base (the skeleton's white weapon): unsearched, so the
    adaptive order puts it with the empty slots."""
    return option is None or (isinstance(getattr(option, "raw", None), str) and is_normal(option))


def slot_end(now: float, deadline: float, left: int) -> float:
    """One slot's share of the slot loop's time left (SLOT_SLICE even shares), never past `deadline`."""
    return min(deadline, now + SLOT_SLICE * max(0.0, deadline - now) / max(1, left))


# (SEARCHB24; the manager's K1, 12:42 / 20:29; THE USER 12:00: "it should be looking for the cheapest option that meets the
# search criteria- if the only thing a search returns is out of the budget range, it needs to lower its standards slightly,
# or drop one mod in favor of another from another item") FLOORS FIRST: keep budget back for the empty gear slots while
# the build is short of its floors. Before: a slot could spend everything left (left_for), and the budget weight λ is 0
# until a full round ends, so the first slots took it all (POE2T17165: bt02's Staff line spent 148.4 of 150 div on its
# first slots, 7 slots bare, 8 floors missed). With the switch on, while the build has a shortfall (a floor or a game
# limit short) and other gear slots are EMPTY, a gear slot may spend at most FLOORS_FIRST_SHARES even shares of what's
# left (left / (1 + the other empty gear slots)). Its rare then steps its affixes down a tier or takes cheaper ones
# (build_rare already drops a forced affix to its lower tier and screens every affix by price within left_for), and
# the money left buys the other slots the floors' stats. Once the floors are met or every gear slot holds something, the
# cap lifts and λ trades money between slots as before. Flasks and charms aren't capped and don't count as empty slots.
# FLOORS_FIRST_SHARES = 2 (LOW, a search-effort setting). Off: left_for as before.
# CLOSED BY GATES (the manager's ruling 10 Dec 08:27): stays OFF; no more runs on it. It starves the damage slot: bt02
# POE2T17043 853 and POE2T17046 (with SLOT_ORDER) 648 vs OFF POE2T17042 6,746 (a 28-div junk Sceptre vs OFF's 99.9-div
# Cold wand; OFF met every floor at 150 div with ~0.1-div uniques in the other slots).
SWITCH_FLOORS_FIRST = "POE2_SEARCH_FLOORS_FIRST"
FLOORS_FIRST_SHARES = 2.0


def floors_first_on() -> bool:
    """POE2_SEARCH_FLOORS_FIRST (OFF until gated; read at call time)."""
    return os.environ.get(SWITCH_FLOORS_FIRST, "0").strip() == "1"


# (SEARCHB24; the manager's ruling 21:40 on THE USER's rule: "drop one mod in favor of another from another item ... there's
# almost always a way to hit your requirements by shifting mods around") CLOSE THE GAP: when the build is short of its
# request floors by a little (shortfall at most CLOSE_GAP_MAX, no game limit short: SEARCHB24's Desecrated runs ended
# 0.013-0.021 short on ~1% Cold resistance and delivered a feasible task of a quarter of their DPS or less),
# each rare in a gear slot is rebuilt with one affix carrying each missing stat forced in (build_rare's `required`: the
# best such affix, its lower tier if the money left needs it, then the rest by value), tried on the build for real, and
# put back. The try that meets EVERY floor with the best score is kept: the mod swapped for the missing stat is the one
# with the least DPS lost. Floors whose stat no affix line names (GAP_LINES) make the step stand aside (nothing guessed).
# It runs at the end of each pass (with_extra_gear_pass appends it: Search.blocks' SEARCHB18 hook). CLOSE_GAP_MAX = 0.2
# (LOW: "a little"; a 0.2 shortfall is ~20% of one floor). Off: no step added.
SWITCH_CLOSE_GAP = "POE2_SEARCH_CLOSE_GAP"
CLOSE_GAP_MAX = 0.2
_RES = r"^\+.*% to (?:.*\b{0}\b.*|all Elemental) Resistances?$"
GAP_LINES = {
    "Fire resistance": re.compile(_RES.format("Fire")),
    "Cold resistance": re.compile(_RES.format("Cold")),
    "Lightning resistance": re.compile(_RES.format("Lightning")),
    "Chaos resistance": re.compile(r"^\+.*% to .*\bChaos\b.* Resistances?$"),
    "Life + Energy shield": re.compile(r"to maximum (?:Life|Energy Shield)$|increased (?:maximum )?Energy Shield$"),
    "Life": re.compile(r"to maximum Life$"),
    "Mana": re.compile(r"to maximum Mana$"),  # (U306)
    "Energy shield": re.compile(r"to maximum Energy Shield$|increased (?:maximum )?Energy Shield$"),
    "Physical max hit": re.compile(r"to maximum (?:Life|Energy Shield)$|to Armour$|increased Armour"),
    "Movement speed (% increased)": re.compile(r"increased Movement Speed$"),
    "Item rarity (% increased)": re.compile(r"^\d+% increased Rarity of Items found$"),  # (REQ1: the item rarity floor)
}


def close_gap_on() -> bool:
    """POE2_SEARCH_CLOSE_GAP (OFF until gated; read at call time)."""
    return os.environ.get(SWITCH_CLOSE_GAP, "0").strip() == "1"


def gap_rules(deficits: list[tuple[str, float, bool | None]]) -> list[Callable] | None:
    """One `required` rule per request floor short (an affix with a line carrying its stat); None when a game limit is
    short or a floor's stat isn't in GAP_LINES (the step then stands aside)."""
    rules = []
    for label, _, hard in deficits:
        if hard is True:
            return None
        if hard is None:  # (a soft floor: not this step's)
            continue
        pattern = GAP_LINES.get(label)
        if pattern is None:
            return None
        rules.append(lambda a, p=pattern: any(p.search(line) for line in a.lines))
    return rules or None


def extra_sockets_enabled() -> bool:
    return os.environ.get(SWITCH_EXTRA_SOCKETS, "1") != "0"


def only_fillers(option: ItemOption | None) -> bool:
    """(SEARCHC1) every rune it holds past its bound ones is a filler (Gear.fill_sockets), none chosen by score."""
    return bool(option is not None and option.filler_runes
                and len(option.runes) - len(option.bound) == len(option.filler_runes))


SWITCH_PURITY = "POE2_SEARCH_PURITY_TRIALS"  # "1": full rounds try Shrine Sceptres for real (purity_trials; OFF by default)
# The skills whose Cost & Reservation Multiplier is 0%, so every support in their group reserves no Spirit (RESEARCH46
# R46-1, HIGH: GrantedEffectsPerLevel ReservationMultiplier 0 at all 40 levels on PurityOfFirePlayer, PurityOfIcePlayer,
# PurityOfLightningPlayer and ImpurityPlayer; checked by RESEARCH46 on every GrantedEffects row with per-level rows, 8,350
# effects, and the five forum threads, the newest 2026; NOT the other sceptre skills: Discipline, Malice, Heart of Ice,
# Fulmination and Skeletal Warrior are 100%). All four come only on Shrine Sceptres (ItemInherentSkills, R46-2)
FREE_SUPPORT_SKILLS = ("Purity of Fire", "Purity of Ice", "Purity of Lightning", "Impurity")
FREE_SUPPORT_LINE = re.compile(r"Grants Skill: (?:Level \S+ )?(%s)\s*$" % "|".join(FREE_SUPPORT_SKILLS), re.M)
RESIST_LINE = re.compile(r"^\+?[\d.()\-]+%? to (.+?) Resistances?$")
RESIST_ELEMENTS = ("Fire", "Cold", "Lightning", "Chaos")


def resist_kinds(line: str) -> frozenset[str]:
    """The resistances an affix line raises ("+30% to Fire Resistance", "+12% to Fire and Cold Resistances", "+10% to
    all Elemental Resistances"); empty for anything else (a Maximum, a penetration, an enemy's)."""
    m = RESIST_LINE.match(line.strip())
    if not m or "Maximum" in line:
        return frozenset()
    named = m.group(1)
    if named == "all Elemental":
        return frozenset(RESIST_ELEMENTS[:3])
    words = set(named.replace(",", " ").split())
    if not words <= set(RESIST_ELEMENTS) | {"and"}:
        return frozenset()
    return frozenset(e for e in RESIST_ELEMENTS if e in words)


def explicit_lines(raw: str) -> list[str]:
    """An item text's explicit modifier lines: after its "Implicits: N" lines, the tagged ones ({rune}, {enchant}...)
    kept out."""
    lines = raw.splitlines()
    at = next((i for i, line in enumerate(lines) if line.startswith("Implicits:")), None)
    if at is None:
        return []
    count = int(lines[at].split(":")[1].strip() or 0)
    return [line for line in lines[at + 1 + count:] if line and not line.startswith("{")]


def resist_lines(raw: str) -> list[frozenset[str]]:
    """The resistances each explicit line of an item text raises, one entry a resistance line."""
    return [k for k in (resist_kinds(line) for line in explicit_lines(raw)) if k]


def resist_rule(kinds: frozenset[str]) -> Callable[[Affix], bool]:
    """An affix raising at least these resistances (a hybrid or all-elemental one counts for any it covers)."""
    return lambda affix: any(kinds <= resist_kinds(line) for line in affix.lines)


def requires(required) -> list:
    """build_rare's `required`: none, one rule, or a list of them."""
    if required is None:
        return []
    return list(required) if isinstance(required, (list, tuple)) else [required]


def is_rare_text(raw: str) -> bool:
    return any(line.strip() == "Rarity: RARE" for line in raw.splitlines()[:2])


def is_unique_text(raw: str) -> bool:
    return any(line.strip() == "Rarity: UNIQUE" for line in raw.splitlines()[:2])


def shortfall_of(build: Build) -> float:
    """objective.shortfall over the build's deficits (a game limit counts ten times a floor; soft floors are no
    shortfall: objective.soft_cost's note; SEARCHB14: graded mode's tolerance)."""
    return deficit_shortfall(build.objective.deficits(build.stats))


def anoint_node_deltas(gear, keys: list[tuple[str, int]], over: dict) -> tuple[list, list[tuple[str, int]]]:
    """(ITEMS29; PARSE19's robustness note via the manager 18 Dec 11:43) Gear.anoint_screen's node what-ifs, one batch. A
    notable PoB's loaded tree doesn't hold (bridge nodeById: "unknown passive node N"; seen when the tool's tree and
    PoB's differed, POE2T32866's Stars Aligned 2486) failed the WHOLE batch, so the gear round lost every anoint. Such
    a notable is left out with a note (gear.anoint_skipped, a result row: inner.anoint_skip_rows) and the batch asked
    again without it;
    any other error is raised as before. A failed batch changes nothing in PoB (nodeDeltas builds each case's override
    and allocates nothing)."""
    skipped = getattr(gear, "anoint_skipped", None)
    if skipped is None:
        skipped = gear.anoint_skipped = []
    while True:
        try:
            return gear.build.node_deltas([{"add": [i], "extra": dict(over)} for _, i in keys]), keys
        except Exception as error:  # noqa: BLE001 (re-raised unless it names one of the batch's nodes)
            found = UNKNOWN_NODE.search(str(error))
            bad = int(found.group(1)) if found else None
            if bad is None or not any(i == bad for _, i in keys):
                raise
            for name, i in keys:
                if i == bad:
                    skipped.append(f"anoint {name} (node {i}) skipped: PoB's loaded tree has no such node")
            keys = [(name, i) for name, i in keys if i != bad]
            if not keys:
                return [], keys


def without_line(raw: str, line: str) -> str | None:
    """(WIN1) An item's text without one of its lines; None when the line isn't in it word for word."""
    lines = raw.splitlines()
    for at, own in enumerate(lines):
        if re.sub(r"^(?:\{[^}]*\})+", "", own).strip() == line:
            return "\n".join(lines[:at] + lines[at + 1:])
    return None


class Gear:
    money = 0.0  # (ITEMS30: the money's weight when no floor is short; 0 = no budget)

    def __init__(self, build: Build, weapon: SlotSpec | None, offhand: SlotSpec | None, rng: random.Random,
                 swap: tuple[SlotSpec | None, SlotSpec | None] = (None, None)) -> None:
        """`swap` is weapon set 2's main hand and off hand (weapon swap), if the skeleton has one."""
        self.build = build
        self.ctx = build.ctx
        self.rng = rng
        # (ITEMS10, TRAINFIX_12DEC (1)) the 1.0 preview content, its item BASES too (preview/uniques.json 'bases':
        # Featherweight Boots, Chronal Sceptre, Destroyer Mitts), into this engine's PoB before any item is tried. The
        # context offers the preview uniques on those bases (preview.add_uniques); a PoB without the base parsed the item
        # with no base and itemDeltas crashed (CalcSetup 1229 'attempt to index field base', searchc1's socket fill:
        # Gear built without Gems, which installed it before). Idempotent (a Lua guard per engine).
        engine = getattr(build, "engine", None)
        if getattr(engine, "lua", None) is not None:  # (a pure test's stand-in engine has no Lua: nothing to install)
            from builder import preview

            preview.install(engine, getattr(self.ctx, "request", None))
        self.slots: dict[str, SlotSpec] = {}
        self.resume: str | None = None  # the slot a full round stopped at (Search.blocks caps its time)
        for slot, spec in zip(("Weapon 1", "Weapon 2", "Weapon 1 Swap", "Weapon 2 Swap"), (weapon, offhand, *swap)):
            if spec:
                self.slots[slot] = spec
        for slot in ARMOUR_SLOTS + JEWELLERY_SLOTS:
            self.slots[slot] = SlotSpec(SLOT_TYPE[slot])
        # After the belt, which sets how many charms count
        for slot, pool in FLASK_SLOTS.items():
            self.slots[slot] = SlotSpec("Flask", pool)
        for slot in CHARM_SLOTS:
            self.slots[slot] = SlotSpec("Charm")
        self._options: dict[str, list[ItemOption]] = {}
        self.shortlist: dict[str, list[str]] = {}
        self.pools = AffixPools(self.ctx)
        # (UI5) market prices: an owned augment's free copies are RuneCatalog.price's own count (one per owned entry)
        self.runes = RuneCatalog(self.ctx, getattr(self.ctx, "augment_market", None) or self.ctx.augment_prices)
        owned = getattr(self.ctx, "owned_counts", None)
        self.runes.owned = dict(owned["augments"]) if owned else {}
        self.runes.worn = lambda: self.build.equipped
        # (SEARCHD3) required augments: a socket refill keeps one the item holds, as a socket-bound rune (Gear.socketed)
        self.kept_runes = frozenset(self.ctx.compiled.request.require.augments)
        self.rares: dict[str, ItemOption] = {}  # the last rare built for each slot
        self.rare_tried: set[str] = set()  # empty slots a partial round built a rare for since the last full round
        self.variant_failed: dict[tuple[str, str, str], float] = {}  # (slot, base, variant line) -> score its trial failed at
        # budget weight: score per divine (ITEMS30, D98: above 0 from the start with a budget; tier_ladder.weigh sets `lam`
        # from `money`, the weight when no floor is short)
        self.money = tier_ladder.start_weight(self.ctx.budget) if tier_ladder.on(self.ctx.request.budget) else 0.0
        self.lam = self.money
        self.magic_pools = {kind: AffixPools(self.ctx, kind) for kind in ("Flask", "Charm")}
        self.charges = Charges()  # charge generation of the committed build (sync_flasks)
        self._flask_info: dict[str, dict] = {}  # item text -> PoB's flask/charm numbers
        self.resolve = None  # re-resolves conditions after a commit (set by the search)
        self._anoint_screen: list[str] | None = None  # this full round's anointable notables, best first
        self.reweigh: Callable[[], None] | None = None  # (the polish's part-time reweigh while it runs: Gear.confirmed)
        self.confirm_rows: list[dict] = []  # (SEARCHB11) one row per confirmed anoint step: for probes and tests
        self.pick_groups: dict[str, tuple[str, ...]] = {}  # (SLOTS1) slot -> the mod groups its picked rare must carry
        self.pick_mins: dict[str, dict[str, float]] = {}  # (SLOTS2) slot -> {group: its minimum} (PickMod.min)
        self.held_rows: dict[str, dict] = {}  # (U270) slot -> the Bloodforged row its rare must carry (hold_suffixes)
        self.apply_picks()

    def apply_picks(self) -> None:
        """(SLOTS1; THE USER 11 Dec: "click on a slot, add whatever piece of gear you want in that slot") The request's
        base / rare picks (CompiledRequest.picks["rares"]): that slot takes only a non-unique of the picked base (any base
        of the slot when only mods are given), and every rare built for it carries the picked mod groups (_build_rare);
        the slot's plain bases are no candidates when mods are picked (candidates). Unique picks: Gear.setup."""
        picks = getattr(self.ctx.compiled, "picks", None) or {}
        for slot, rare in (picks.get("rares") or {}).items():
            spec = self.slots.get(slot)
            if spec is None:
                continue
            bases = (rare["base"],) if rare.get("base") else spec.bases
            self.slots[slot] = dataclasses.replace(spec, non_unique=True, bases=bases)
            self._options.pop(slot, None)
            if rare.get("groups"):
                self.pick_groups[slot] = tuple(rare["groups"])
                self.pick_mins[slot] = dict(rare.get("mins") or {})

    def hold_suffixes(self, rows: dict[str, dict]) -> None:
        """(MISSING13, U270) A required skill that only a rare's Bloodforged suffix gives (granted_sources.suffix_slots): that
        slot takes only a non-unique base that can roll the suffix, and every rare built for it carries it (_build_rare), whatever
        the suffix scores; its plain bases are no candidates."""
        for slot, row in rows.items():
            if (spec := self.slots.get(slot)) is not None:
                self.slots[slot] = dataclasses.replace(spec, non_unique=True)
                self._options.pop(slot, None)
                self.held_rows[slot] = row

    def held_row(self, slot: str) -> dict | None:
        """The suffix row this slot's own item must carry (not the Squire's item in his copy of the slot)."""
        return None if getattr(self, "_squire_slot", None) == slot else getattr(self, "held_rows", {}).get(slot)

    def takes_row(self, base_name: str, row: dict | None) -> bool:
        return row is None or bool(rares.pool_tags(self.ctx.bases_by_name[base_name]) & set(row["tags"]))

    def put_suffixes(self, slots: list[str] | None = None) -> list[str]:
        """(U270) Each held suffix on its slot's item, a rare with that suffix alone to start from (the gear rounds build the
        rest around it): the skill has to be there before the build is set up around it. Returns problems."""
        problems = []
        for slot in slots if slots is not None else list(self.held_rows):
            row, worn = self.held_rows[slot], self.build.equipped.get(slot)
            bases = [o for o in self.options(slot) if not o.unique and self.takes_row(o.base, row)]
            if slot in self.build.locked_slots or not bases:
                problems.append(f"no item in {slot} can carry the Bloodforged suffix \"{row['lines'][-1]}\", which a required skill "
                                "comes from" + (f": {worn.name} is there" if worn is not None else ""))
                continue
            option = next((o for o in bases if worn is not None and o.base == worn.base), None) or max(bases, key=lambda o: o.level)
            base, affix = self.ctx.bases_by_name[option.base], self.suffix_affix(row)
            level = max(self.pools.item_level, bloodforged.LEVEL)
            self.put(slot, self.bloodforged_option(slot, base, option, level, [affix], len(bloodforged.pool(rares.pool_tags(base), level))))
        return problems

    def suffix_affix(self, row: dict) -> Affix:
        return Affix(row["id"], row["group"], "Suffix", 1, tuple(roll(line, self.pools.roll) for line in bloodforged.lines(row)),
                     level=bloodforged.LEVEL)

    def pick_rules(self, slot: str) -> list[Callable[[Affix], bool]]:
        """(SLOTS1) One build_rare rule per picked mod group of this slot. (SLOTS2) A group with a minimum (PickMod.min)
        takes only an affix whose range reaches it on its first number; the rule's `lift` then rolls that number up to
        the minimum (an affix rolled below it isn't the user's item)."""
        from builder.request.slot_picks import lift_line, lines_value, mod_by_id, mod_top

        rules = []
        for group in self.pick_groups.get(slot, ()):
            g, low = rares.exclusion_group(group), self.pick_mins.get(slot, {}).get(group)
            # (ITEMS17) the picked PoB group itself: its game family's other groups are other lines
            def mine(a: Affix, g=g, group=group) -> bool:
                return a.pob_group == group if a.pob_group else a.group == g

            if low is None:
                rules.append(mine)
                continue

            def reaches(a: Affix, mine=mine, low=low) -> bool:
                mod = mod_by_id(self.ctx.data, a.id)
                top = mod_top(mod) if mod is not None else lines_value(a.lines)
                return mine(a) and top is not None and top >= low - 1e-9

            def lift(a: Affix, low=low) -> Affix:
                at = next((i for i, line in enumerate(a.lines) if lines_value([line]) is not None), None)
                if at is None or lines_value(a.lines) >= low - 1e-9:
                    return a
                return dataclasses.replace(a, lines=(*a.lines[:at], lift_line(a.lines[at], low), *a.lines[at + 1:]))
            reaches.lift = lift
            rules.append(reaches)
        return rules

    fill_granted = None  # fills an item's granted meta group with a spell (gems.granted_meta_round); set by the search
    refill_main = None  # refills the main group's supports (gems.refill_main_supports); set by the search
    fit_requirements = None  # re-routes the tree to new gear's attribute requirements (tree.fit_requirements); set by the search
    relevant_skill = None  # would a granted skill change an assumption (Assumptions.relevant)? set by the search
    purity_rows: list  # (purity_trials) one row per Shrine Sceptre tried: before / after / kept
    fill_group = None  # fills an item-granted group's supports (gems.fill_granted_supports(index, deadline)); set by the search
    buttons = None  # the skills the build makes the player press (gems.buttons); set by the search (ROLES10)

    def flask_rate(self, pool: str) -> tuple[float, float]:
        """(charges generated per second, maximum charges) of the equipped flask for this pool, for
        supports that consume its charges on use (builder/search/usage.py)."""
        for slot in FLASK_SLOTS:  # (SEARCHB22: the flask's base pool, flask_slot_pool)
            option = self.build.equipped.get(slot)
            if option is not None and flask_slot_pool(slot, option.raw) == pool:
                info = self.flask_info([option.raw])[0]
                return charges_per_second(info, self.charges, pool), float(info.get("chargesMax") or 0)
        return 0.0, 0.0

    def settle(self) -> None:
        """After a commit: an item's what-if can't see a condition it switches on or off."""
        if self.resolve is not None:
            self.resolve()

    # Options ---------------------------------------------------------------------------------

    def options(self, slot: str) -> list[ItemOption]:
        if getattr(self, "_squire_slot", None) == slot:  # (SQUIRE2: what HE may wear there)
            from builder.search import squire_gear

            return squire_gear.options_for(self, slot)
        if slot in FLASK_SLOTS and either_slot_flasks(self.build.equipped):  # (SEARCHB21: Waistgate; switch, OFF)
            return either_slot_options(slot, [self.options_by_pool(s) for s in FLASK_SLOTS])
        return self.options_by_pool(slot)

    def options_by_pool(self, slot: str) -> list[ItemOption]:
        """The slot's own candidates (a flask slot: its own pool, Life in Flask 1 and Mana in Flask 2)."""
        if slot not in self._options:
            spec = self.slots[slot]
            options = [o for t in spec.types for o in self.ctx.item_options.get(t, [])]
            if spec.sub_type is not None:
                options = [o for o in options if (o.sub_type or "") == spec.sub_type]
            if spec.non_unique:
                options = [o for o in options if not o.unique]
            if spec.bases:
                options = [o for o in options if not o.unique and o.base in spec.bases]
            if not slot.startswith("Weapon") and spec.type != "Charm":
                # Normal armour and jewellery bases differ little within a sub-type: keep the top few
                # A variant base (Absent, Lament, Portent Amulet) is kept apart: as a plain item it carries no implicit
                # and fewer affixes, and it took all three amulet places (Solar's Spirit, Stellar's attributes never
                # offered). Its variants are tried in full rounds (granted_meta_trials).
                bases: dict[str | None, list[ItemOption]] = {}
                variant: list[ItemOption] = []
                for option in sorted((o for o in options if not o.unique), key=lambda o: -o.level):
                    if implicit_variants((self.ctx.bases_by_name.get(option.base) or {}).get("implicit")):
                        variant.append(option)
                    else:
                        bases.setdefault(option.sub_type, []).append(option)
                # An amulet's implicit differs in kind, not size (Solar's Spirit, Stellar's attributes, Gold's rarity),
                # and a level sort cut Solar (30) on a tie with Pearlescent: every amulet base is kept (about 19)
                # (SEARCHB14, AUDIT49 A49-1) rings and belts too: they have no PoB subType, so the cut kept only Biostatic /
                # Oneiric / Unset rings and Fine / Utility / Heavy belts, never Prismatic / Ruby / Pearl / Kinetic rings
                # or Invoking / Plate belts (every rare ring in 149 gate4 exports was Oneiric or Biostatic)
                every = ("Amulet", "Ring", "Belt") if all_jewellery_bases() else ("Amulet",)
                keep = None if spec.type in every else BASES_PER_SUBTYPE
                kept = variant + [o for group in bases.values() for o in group[:keep]]
                options = kept + [o for o in options if o.unique]
            self._options[slot] = options
        rule = self.restriction(slot)
        if rule is not None:
            return [o for o in self._options[slot] if self.allowed(slot, o, rule)]
        if self.kept_types():  # (SEARCHB25) an item banning the main or a required skill's type isn't offered
            return [o for o in self._options[slot] if not self.bans_kept_skill(o)]
        return self._options[slot]

    def add_ring_slot(self) -> None:
        """A third ring slot (from an ascendancy passive). PoB ignores it until the passive is
        allocated, and the passive is worth nothing to the ascendancy round with the slot empty,
        so the slot starts with a free normal ring; the gear round upgrades it once it counts."""
        slots = list(self.slots.items())
        at = next(i for i, (slot, _) in enumerate(slots) if slot == "Ring 2") + 1
        self.slots = dict(slots[:at] + [("Ring 3", SlotSpec("Ring"))] + slots[at:])
        self.apply_picks()  # (SLOTS1: a pick for Ring 3)

    def setup(self, extra_uniques: list[str] = (), grants: tuple[str, ...] = ()) -> list[str]:
        """Equip required uniques (locked) and a starting base in each weapon slot; the gear round
        fills the rest by score. `grants`: the skill the setup's own unique is there for (Context.unique_option). Returns
        problems (a required unique that fits no slot)."""
        build = self.build
        problems = self.setup_owned()
        problems += self.setup_unique_picks()
        wanted = list(self.ctx.compiled.request.require.uniques) + list(extra_uniques)
        if self.ctx.request.weapon_unique:
            wanted.insert(0, self.ctx.request.weapon_unique)
        copies = required_copies(self.ctx, extra_uniques)  # (UI5: a unique listed twice = two copies, each placed)
        pasted: dict[str, int] = {}
        for s in build.locked_slots:
            if build.equipped.get(s) is not None:
                pasted[build.equipped[s].name] = pasted.get(build.equipped[s].name, 0) + 1
        owned = dict(owned_counts(self.ctx))
        picks = getattr(self.ctx.compiled, "picks", None) or {}
        for slot, name in (picks.get("uniques") or {}).items():  # (SLOTS2, AUDIT82 A67-155) an owned pick worn free
            worn = build.equipped.get(slot)  # spends one owned copy, so a second required copy is priced
            if (picks.get("owned") or {}).get(slot) and worn is not None and worn.name == name and owned.get(name, 0) > 0:
                owned[name] -= 1
        for name in dict.fromkeys(wanted):
            option = self.ctx.unique_option(name, *grants)
            if option is not None and option.type == "Jewel":
                continue  # (SEARCHD3: a passive-tree socket, Search.ensure_required_items)
            for _ in range(copies.get(name, 1) - pasted.get(name, 0)):  # (the user's own copies are in already)
                slot = self.slot_for(option) if option else None
                if slot is None:
                    problems.append(required_items.no_slot(self, name, option))  # (SEARCHD3: the reason, in the game's terms)
                    break
                put = option
                if owned.get(name, 0) > 0:  # (UI5: each owned entry frees one copy)
                    owned[name] -= 1
                    put = owned_option(option)
                self.put(slot, put)
                build.locked_slots.add(slot)
        for slot in self.slots:
            if slot in build.locked_slots or not (slot.startswith("Weapon") or slot == "Ring 3"):
                continue
            bases = [o for o in self.options(slot) if not o.unique]
            if bases:
                build.equip(slot, max(bases, key=lambda o: o.level))
        return problems

    def setup_unique_picks(self) -> list[str]:
        """(SLOTS1) Each unique picked for a slot (CompiledRequest.picks["uniques"]) equipped in THAT slot and LOCKED (no
        gear round, finalize or end check replaces it; Search.ensure_picks puts it back if anything took it out); priced
        0 when the pick says the user owns it. Returns problems: a slot this setup lacks or whose hand holds another type."""
        build, problems = self.build, []
        picks = getattr(self.ctx.compiled, "picks", None) or {}
        for slot, name in (picks.get("uniques") or {}).items():
            option = self.ctx.unique_option(name)
            spec = self.slots.get(slot)
            if option is None:
                problems.append(f"your pick {name} for {slot} isn't a unique the game data has a base for")
                continue
            if spec is None or option.type not in spec.types:
                problems.append(f"your pick {name} ({option.type}) for {slot}: this setup's {slot} "
                                + ("doesn't exist (no weapon swap here)" if spec is None
                                   else f"holds a {' / '.join(spec.types)}"))
                continue
            if (picks.get("owned") or {}).get(slot):
                option = owned_option(option)
            self.put(slot, option)
            build.locked_slots.add(slot)
        return problems

    def setup_owned(self) -> list[str]:
        """The user's own pasted items (request.owned_items, read by builder/request/owned.py at compile time): each
        equipped as pasted in its slot, LOCKED (no gear round replaces it) and priced 0, so the budget never counts it
        (OWNED). Returns problems: a slot this skeleton doesn't have, or a main / off hand it doesn't hold.
        (SQUIRE2) And what your Squire wears, on him (squire_gear.setup)."""
        from builder.search import squire_gear

        squire_gear.setup(self)
        build, problems = self.build, []
        for read in getattr(self.ctx.compiled, "owned", None) or []:
            spec = self.slots.get(read.slot)
            if spec is None:
                problems.append(f"your {read.name} needs {read.slot}, which this skeleton doesn't have")
                continue
            if read.type not in spec.types or (spec.sub_type is not None and (read.sub_type or "") != spec.sub_type):
                problems.append(f"your {read.name} ({read.type}) doesn't fit this skeleton's {read.slot} "
                                f"({' / '.join(spec.types)})")
                continue
            price, confidence, beyond = 0.0, OWNED, None
            picks = getattr(self.ctx.compiled, "picks", None) or {}
            if getattr(read, "picked", False) and not (picks.get("owned") or {}).get(read.slot, True):
                price, confidence = self.paste_price(read)  # (SLOTS1: the 'owned' box unticked: priced from the market)
                if confidence.startswith("unpriced"):
                    problems.append(f"your pasted {read.name or read.base} ({read.slot}) has no market price: counted free")
                elif price > self.ctx.budget + 1e-9:  # (MISSING9 O10; THE USER 24 Dec: dearer than the whole budget is owned)
                    price, confidence, beyond = 0.0, OWNED, price
            option = ItemOption(read.name, read.base, read.type, read.sub_type, read.text, read.unique, price, confidence,
                                read.level, rare=read.rarity in ("RARE", "MAGIC"), beyond=beyond)
            if confidence == OWNED and read.slot == "Weapon 1":  # (A67-610: Summon Squire holds a copy of it, which you'd buy)
                option = dataclasses.replace(option, market=beyond if beyond is not None else self.paste_price(read)[0] or None)
            self.put(read.slot, option)
            build.locked_slots.add(read.slot)
        return problems

    def paste_price(self, read) -> tuple[float, str]:
        """(SLOTS1; THE USER 11 Dec 15:16) A pasted item the user doesn't own, priced from the market: a unique at its
        market price; a rare by the rare price model (a magic item by the magic one) from its affixes as read against its
        base's pool (slot_picks.paste_affixes); a Normal item 0. (price, confidence)."""
        from builder.request.slot_picks import mods_by_id, paste_affixes

        if read.unique:
            found = self.ctx.market_price(read.name) or (None, "no market entry")  # (ITEMS30: dearer than the budget isn't free)
            return (found[0], f"market ({found[1]})") if found[0] is not None else (0.0, f"unpriced: {found[1]}")
        rarity = str(read.rarity or "").upper()
        if rarity not in ("RARE", "MAGIC") or read.base not in self.ctx.bases_by_name:
            return 0.0, "a Normal item (priced 0)" if rarity not in ("RARE", "MAGIC") else "unpriced: base unknown"
        pools = self.magic_pools.get(read.type, self.pools)  # (SLOTS2: a pasted flask / charm reads its own pool)
        affixes = paste_affixes(pools.pool(read.base), read.text,
                                mods_by_id(self.ctx.data, read.type if read.type in self.magic_pools else "Item"))
        if rarity == "MAGIC":
            return magic_price(read.slot, affixes), f"the magic price model ({len(affixes)} affixes read)"
        return rare_price(read.slot, affixes), f"the rare price model ({len(affixes)} affixes read)"

    def empty_charm_trials(self) -> list[str]:
        """(SLOTS1; the manager 11 Dec 15:16: the end must compare 'leave the slot empty' where an empty slot has value)
        Sacred Flow ("+40 to Spirit for each of your empty Charm slots") and Magnum Opus ("... increased Effect per empty
        Charm slot") pay for EMPTY charm slots (PoB: EmptyCharms). The gear round never offers 'empty' (it takes a charm
        only over the slot's current score, so it never fills one at a loss), but a charm a build code seeded stays. With
        such a line on the build, each unlocked charm (last slot first) is taken off for real and kept off when the score
        rises with no new hard shortfall; else put back. Returns what it took off."""
        build = self.build
        if not any(EMPTY_CHARM_LINE.search(t) for t in build._build_texts()):
            return []
        notes = []
        picked = set((getattr(self.ctx.compiled, "picks", None) or {}).get("rares") or {})
        for slot in reversed(CHARM_SLOTS):
            current = build.equipped.get(slot)
            if current is None or slot in build.locked_slots or slot in picked:  # (SLOTS2, A67-171: a base / mods
                continue  # charm pick isn't locked, but it is the user's choice: never taken off)
            before, hard = build.score, hard_count(build.objective.deficits(build.stats))
            self.put(slot, None)
            self.settle()
            if self.reweigh is not None:
                self.reweigh()
            if build.score > before + EPSILON and hard_count(build.objective.deficits(build.stats)) <= hard:
                notes.append(f"{slot}: {current.name} off (the empty charm slot is worth more)")
                continue
            self.put(slot, current)
            self.settle()
            if self.reweigh is not None:
                self.reweigh()
        return notes

    def slot_for(self, option: ItemOption) -> str | None:
        for slot, spec in self.slots.items():
            if slot in self.build.locked_slots or option.type not in spec.types or (spec.non_unique and option.unique)                     or (spec.bases and (option.unique or option.base not in spec.bases)):
                continue
            if spec.sub_type is not None and (option.sub_type or "") != spec.sub_type:
                continue
            if slot.startswith("Weapon 2") and MAIN_HAND_ONLY_LINE.search(getattr(option, "raw", "") or ""):
                continue  # (PARSE14: a required main-hand-only unique never goes in an off hand)
            return slot
        return None

    def left_for(self, slot: str) -> float:
        """Divines this slot may spend: the budget minus everything else already bought, never below 0 (A67-590: with a
        required item dearer than the whole budget it was negative, and nothing fitted, not even what costs nothing)."""
        if getattr(self, "_squire_slot", None) == slot:  # (ITEMS22: the Squire's own item in place of its own)
            from builder.search import squire_gear  # (SQUIRE2: or in place of the copy of your weapon he holds)

            return squire_gear.gear_left(self, slot)
        current = self.build.equipped.get(slot)
        left = max(0.0, self.ctx.budget - self.build.spent() + ((current.price or 0.0) if current else 0.0))
        caps = getattr(self, "left_caps", None)  # (FINALIZE12, trade_down: a slot held to a share of the money)
        if caps and slot in caps:
            left = min(left, caps[slot])
        if floors_first_on():  # (SEARCHB24, K1: keep budget back for the empty gear slots while floors are short)
            left = min(left, self.floors_first_cap(slot, left))
        return left

    def gear_slot(self, slot: str) -> bool:
        """A slot that holds an item (not a flask or charm slot)."""
        return not is_flask_slot(slot) and slot not in CHARM_SLOTS

    def floors_first_cap(self, slot: str, left: float) -> float:
        """(SEARCHB24, K1) What `slot` may spend under POE2_SEARCH_FLOORS_FIRST: FLOORS_FIRST_SHARES even shares of `left`
        while the build is short of a floor and other gear slots are empty; else `left` (no cap)."""
        build = self.build
        if left <= 0.0 or left == float("inf") or not self.gear_slot(slot):
            return left
        # (weapon set 2 is optional: an empty swap slot never holds money back; a slot a rule leaves "empty" neither)
        empty = sum(1 for s in self.slots if s != slot and self.gear_slot(s) and s not in build.locked_slots
                    and not s.endswith("Swap") and build.equipped.get(s) is None and self.restriction(s) != "empty")
        if not empty or not getattr(build, "stats", None) or shortfall_of(build) <= 0.0:
            return left
        return FLOORS_FIRST_SHARES * left / (1 + empty)

    def candidates(self, slot: str) -> list[ItemOption]:
        if slot in self.pick_groups or self.held_row(slot) is not None:  # (SLOTS1: a plain base lacks the picked mods; the
            return []  # round adds the built rare)
        build = self.build
        current = build.equipped.get(slot)
        left = self.left_for(slot)
        others = {o.name for s, o in build.equipped.items() if s != slot and o.unique}
        return [o for o in self.options(slot)
                if (o.price or 0.0) <= left + 1e-9 and o != current and not (o.unique and o.name in others)]

    def adjusted(self, score: float, option: ItemOption | None) -> float:
        return score - self.lam * ((option.price or 0.0) if option else 0.0)

    # What-ifs and commits ----------------------------------------------------------------------

    def deltas(self, slot: str, raws: list[str]) -> list[tuple[float, dict]]:
        """Item what-ifs for one slot; a flask or charm is scored with its slot on only if a boss
        fight sustains its effect, and with the flask recovery it would bring."""
        if getattr(self, "_squire_slot", None) == slot:  # (ITEMS22: the Squire's own item, squire_gear_round)
            return self.build.squire_gear_deltas(slot, raws)
        cases = [{"slot": slot, "raw": raw} for raw in raws]
        if not is_flask_slot(slot):
            return self.build.item_deltas(cases)
        own = self.own_share(slot)
        shares = []
        for case, raw, info in zip(cases, raws, self.flask_info(raws)):
            shares.append(self.share(slot, info, raw))
            case["active"] = shares[-1] >= FLASK_ON
            case["extra"] = self.recovery_stats({slot: info}, {slot: raw})
        # An effect up only part of the fight: scored on and off and blended as weigh_uptimes counts it once equipped:
        # the value (DPS) at its share, u x on + (1 - u) x off, and the floors of the worse case (objective.deficits:
        # the build as it is or with its part-time effects off), so the floors never read the slot on alone. Before
        # (to SEARCH22), d_off + ln(u e^(d_on - d_off) + 1 - u) blended the on case's floors in at u: with a part-time
        # Enduring Elixirs Life flask (or Melting Maelstrom) the on case's recovery is PoB's whole flask recovery plus
        # ours (flasks.pob_counts_whole's note, MECHC25), so a short recovery floor read that doubled figure at its
        # share (a ranking OVERCOUNT). A ranking estimate: once equipped, Search.follow_uptimes weighs it exactly
        part = [i for i, up in enumerate(shares) if FLASK_ON <= up < FLASK_WHOLE]
        scored = self.build.item_deltas(cases + [{**cases[i], "active": False} for i in part])
        out = scored[:len(cases)]
        objective = self.build.objective
        # (SEARCHB23; AUDIT64 A64-5) the slot's own share comes out of the DAMAGE term only: the cases are scored with
        # the objective's uptime_factor (which only objective.dps multiplies) divided by it, so each goal's value follows
        # (BOSS: DPS; MAPPING: the clear score, untouched; BALANCED: sqrt(DPS x clear)). Before, the whole value was
        # divided: a false gain of ~+0.12 / +0.06 log-score on MAPPING / BALANCED
        # A part-time case blends the DAMAGE at its share (u x on + (1 - u) x off) and then takes the goal's value with
        # the on state's clear score, as weigh_uptimes weighs the settled build (the factor is on DPS only); BOSS's value
        # is its DPS, so that blend is the old one. (Before, the goal VALUE was blended: on BALANCED sqrt(DPS x clear)
        # averaged, not the DPS inside it: the current item read under its settled score.)
        factor = getattr(objective, "uptime_factor", 1.0)
        flask_part = getattr(objective, "flask_uptime_factor", 1.0)  # (FINALIZE11: flasks.FIGHT_FLASK_ONCE)
        goal = getattr(objective, "goal", Goal.BOSS)
        try:
            if own < 1.0:
                objective.uptime_factor = factor / own
                objective.flask_uptime_factor = flask_part / own
                out = [(objective.score(stats), stats) for _, stats in out]
            for i, (_, off_stats) in zip(part, scored[len(cases):]):
                _, stats = out[i]
                up = shares[i]
                if goal == Goal.BOSS:
                    value = up * max(objective.value(stats), 0.0) + (1.0 - up) * max(objective.value(off_stats), 0.0)
                else:
                    blended = up * max(objective.dps(stats), 0.0) + (1.0 - up) * max(objective.dps(off_stats), 0.0)
                    half = getattr(objective, "half", None) or (1.0, 1.0)  # (MISSING6, U104: as Objective.value)
                    value = goal_value(goal, blended * half[0], objective.clear(stats)["score"] * half[1])
                penalty = max(objective.penalty(stats), objective.penalty(off_stats))
                out[i] = ((math.log1p(value) if value > 0.0 else -NO_DAMAGE_OFFSET) - penalty, stats)  # (Objective.score's rule)
        finally:
            if own < 1.0:
                objective.uptime_factor = factor
                objective.flask_uptime_factor = flask_part
        return out

    def own_share(self, slot: str) -> float:  # (FLASK_OWN_SHARE; =0: 1.0, the old double count)
        """(SEARCHB23; the manager's 04:09 check for SEARCH65's blind spot in SEARCH-B's paths) The part of the objective's
        uptime factor that belongs to the item NOW in this flask / charm slot: Search.weigh_uptimes / follow_uptimes
        multiply objective.uptime_factor by up + (1 - up) x ratio for each part-time slot ("flaskSlot:<slot>:<name>",
        its ratio from the round's uptime_cache). A group correction naming it (uptime_groups: shared flags, either /
        or boxes) stays in the factor: a what-if can't rebuild it for the item put back, so taking it out would read
        the current item above itself; a candidate keeps it (LOW: a small, labelled carry-over). Every item
        what-if in the slot replaces that item, so its share must come out: before, deltas() kept it in the factor
        (objective.value multiplies by it) and then blended the candidate's own on / off share in again, so a part-time
        DPS flask's what-if of ITSELF read ln(share) under the settled score and every candidate there carried the old
        item's share (an UNDERCOUNT of every flask-slot change; the same shape as Build.item_deltas' Alloy factor,
        replaced per slot). 1.0 when the slot's item is weighed full or off, or with no search state. The penalties
        are left as the what-if reads them (floor_deltas: the floors with every part-time effect off; UNVERIFIED that
        they match the settled floors for this slot)."""
        search = getattr(getattr(self, "resolve", None), "__self__", None)
        cache = getattr(search, "uptime_cache", None) or {}
        if not cache or os.environ.get(SWITCH_FLASK_OWN_SHARE, "1") == "0":
            return 1.0
        option = (getattr(self.build, "equipped", None) or {}).get(slot)
        if option is None:
            return 1.0
        from builder.search.inner import FLASK_VAR, bounded_ratio  # (inner imports this module)

        var = f"{FLASK_VAR}{slot}:{option.name}"
        if var not in cache:
            return 1.0
        up = self.share(slot, self.flask_info([option.raw])[0], option.raw)
        if not FLASK_ON <= up < FLASK_WHOLE:
            return 1.0
        share = up + (1.0 - up) * bounded_ratio(cache[var][0])
        return share if share > 0.0 else 1.0

    def put(self, slot: str, option: ItemOption | None) -> float:
        """Equip (or empty) a slot; a flask or charm slot is switched on only if its effect is sustained."""
        if not is_flask_slot(slot):
            result = self.build.equip(slot, option)
            if option is not None and len(option.runes) > len(option.filler_runes):
                result = self.evict_fillers(slot, option, result)
            return result
        info = self.flask_info([option.raw])[0] if option else {}
        self.build.extra_stats = self.recovery_stats({slot: info}, {slot: option.raw} if option else None)
        return self.build.equip(slot, option, active=option is not None and self.counts(slot, info, option.raw))

    def evict_fillers(self, slot: str, option: ItemOption, result: float) -> float:
        """(SEARCHC1; the manager's ruling, 23 Nov 05:00: a filler never holds a per-character limit a scoring pick
        wants) after `option` is equipped, each limit group its scoring runes take past the limit gives up fillers of
        that group in the other items (their sockets are re-filled while they hold only fillers: only_fillers)."""
        build = self.build
        scored = [n for n in option.runes if n not in {f for f, _ in option.filler_runes}]
        for group in {g[0] for n in scored if (g := self.runes.limit(n))}:
            cap = next(g[1] for n in scored if (g := self.runes.limit(n)) and g[0] == group)
            held = [(s, n) for s, o in build.equipped.items() if o is not None for n in o.runes
                    if (self.runes.limit(n) or ("",))[0] == group]
            over = len(held) - cap
            for other_slot, other in list(build.equipped.items()):
                if over <= 0:
                    break
                if other_slot == slot or other is None:
                    continue
                for name, why in list(other.filler_runes):
                    if over > 0 and (self.runes.limit(name) or ("",))[0] == group:
                        runes = list(other.runes)
                        runes.remove(name)
                        fillers = list(other.filler_runes)
                        fillers.remove((name, why))  # (one of them)
                        price = None if other.price is None else other.price - (self.runes.price(name, other_slot) or 0.0)
                        other = dataclasses.replace(other, raw=with_runes(other.raw, runes), runes=tuple(runes),
                                                    filler_runes=tuple(fillers), price=price)
                        result = build.equip(other_slot, other)
                        over -= 1
        return result

    # Restrictions from the build's own lines (SLOT_RESTRICTIONS; COV-B) ---------------------------

    def restriction(self, slot: str) -> str | None:
        """"normal" (only a Normal item), "empty" (nothing) or None, from the build's current lines. Read once per
        commit (Build._build_texts caches sourceLines by commit)."""
        if getattr(self, "_squire_slot", None) == slot:  # (ITEMS22: your lines don't restrict the Squire's item)
            return None
        commits = getattr(self.build, "commits", None)
        cached = self.__dict__.get("_restrictions")
        if cached is None or cached[0] != commits:
            texts = set(self.build._build_texts())
            rules: dict[str, str] = {}
            for line, (restricted, rule) in SLOT_RESTRICTIONS.items():
                if line in texts:
                    rules[restricted] = "empty" if rule == "empty" or rules.get(restricted) == "empty" else rule
            if item_slot_rules_on():  # (SEARCHB25: an equipped item's own "Can't use ..." line)
                rules.update(item_rules(texts, getattr(self.build, "equipped", None) or {}, self.slots))
            cached = self._restrictions = (commits, rules)
        return cached[1].get(slot)

    def kept_types(self) -> list[frozenset[str]]:
        """(SEARCHB25; skill_bans.py) The skill types of the main skill and the request's required skills, which no item
        the gear search offers may ban (The Empty Roar for a build requiring a warcry, Tyranny's Grip or a Ceremonial
        Halberd for a projectile-attack main skill). Read once per commit."""
        from builder.search import skill_bans

        if not skill_bans.on():
            return []
        build = self.build
        commits = getattr(build, "commits", None)
        cached = self.__dict__.get("_kept_types")
        if cached is None or cached[0] != commits:
            gems = getattr(self.ctx, "gems", None) or {}
            names = list(getattr(getattr(getattr(self.ctx, "request", None), "require", None), "skills", None) or [])
            main = build.main_group() if callable(getattr(build, "main_group", None)) else None
            if main and main.get("gems") and not main["gems"][0].get("support"):
                names.insert(0, main["gems"][0]["name"])
            types = [frozenset(gems[n].get("skillTypes") or ()) for n in dict.fromkeys(names) if n in gems]
            cached = self._kept_types = (commits, types)
        return cached[1]

    def bans_kept_skill(self, option) -> bool:
        """(SEARCHB25) Whether the item bans the type of the main or a required skill (kept_types)."""
        from builder.search.skill_bans import banned, item_bans

        kept = self.kept_types()
        if not kept or option is None:
            return False
        bans = item_bans(getattr(option, "raw", "") or "")
        return bool(bans) and any(banned(types, bans) for types in kept)

    def dual_wields(self) -> bool:
        """(R10 ITEMS6) The skeleton holds a martial weapon in an off hand (FERAL_DUAL_WIELD's types): dual wielding."""
        for slot in ("Weapon 2", "Weapon 2 Swap"):
            spec = self.slots.get(slot)
            if spec is not None and ({spec.type, *spec.also} & DUAL_WIELD_TYPES):
                return True
        return False

    def allowed(self, slot: str, option: ItemOption | None, rule: str | None = None) -> bool:
        if option is None:
            return True
        if self.bans_kept_skill(option):  # (SEARCHB25: a skill-type ban on the main or a required skill)
            return False
        # (R10 ITEMS6; the manager 12 Dec 07:33) Feral's "Cannot Dual Wield": an item carrying the keystone is no choice for
        # a skeleton that dual wields (before, the gear rounds could put Dreadroar / Fellflight / Nighthowl beside two
        # weapons, an illegal build scored with both)
        if FERAL_LINE.search(getattr(option, "raw", "") or "") and self.dual_wields():
            return False
        if slot.startswith("Weapon 2") and MAIN_HAND_ONLY_LINE.search(getattr(option, "raw", "") or ""):
            return False  # (PARSE14: "Can only be wielded in the Main Hand": no off hand)
        rule = rule or self.restriction(slot)
        if rule == "empty":
            return False
        if rule == "normal":
            return is_normal(option)
        return True

    def enforce_restrictions(self) -> list[str]:
        """Take off what the build can't use now (a passive that restricts the slot was allocated): the best Normal
        item for a "normal" slot (its runes kept if it has them), nothing for an "empty" one. A locked slot (a
        required unique) is left as it is and reported. Returns what it changed or couldn't."""
        build = self.build
        notes = []
        for slot in list(self.slots):
            current = build.equipped.get(slot)
            rule = self.restriction(slot) if current is not None else None
            if rule is None or self.allowed(slot, current, rule):
                continue
            if slot in build.locked_slots:
                notes.append(f"{slot}: a required item the build's passives don't allow ({rule})")
                continue
            replacement = None
            if rule == "normal":
                bases = [o for o in self.options(slot) if (o.price or 0.0) <= self.left_for(slot) + 1e-9]
                if bases:
                    scored = self.deltas(slot, [o.raw for o in bases])
                    replacement = max(zip((s for s, _ in scored), bases), key=lambda x: x[0])[1]
            self.put(slot, replacement)
            self.rares.pop(slot, None)
            notes.append(f"{slot}: {current.name} off ({rule})")
        if notes:
            self.settle()
        return notes

    # Flasks and charms -----------------------------------------------------------------------

    def flask_info(self, raws: list[str]) -> list[dict]:
        missing = [raw for raw in dict.fromkeys(raws) if raw not in self._flask_info]
        if missing:
            for raw, info in zip(missing, self.build.call("flaskData", raws=missing)["results"]):
                self._flask_info[raw] = info
        return [self._flask_info[raw] for raw in raws]

    def share(self, slot: str, info: dict, raw: str) -> float:
        """The item's effect's share of a boss fight (flasks.uptime: generated charges, Life / Mana filling up)."""
        return uptime(info, self.charges, flask_slot_pool(slot, raw), raw)  # (SEARCHB22: the base's pool)

    def counts(self, slot: str, info: dict, raw: str) -> bool:
        """Whether the slot is switched on: its effect is up at least FLASK_ON (7%) of a boss fight. Up from FLASK_WHOLE
        (99.5%) it counts whole; between the two it counts at its share of the fight (part_time, Search.weigh_uptimes:
        MECHC5's spec; AUDIT19's A19-1 / A19-7). A damage flask the button cap switched off stays off (CAPPED_FLASKS)."""
        if (getattr(self.build, CAPPED_FLASKS, None) or {}).get(slot) == raw:
            return False
        return self.share(slot, info, raw) >= FLASK_ON

    def damage_flask_slots(self) -> list[str]:
        """(SEARCH44, THE USER 27 Nov: a damage flask is a button) The switched-on flask slots holding a flask the build
        drinks for its damage: a Melting Maelstrom (models.MAELSTROM's line; gems.DAMAGE_FLASK_INPUTS)."""
        from builder.search.models import MAELSTROM

        data = self.build.call("chargeGain")
        return [slot for slot in FLASK_SLOTS if (option := self.build.equipped.get(slot)) is not None
                and data["active"].get(slot) and any(MAELSTROM.match(re.sub(r"^(\{[^}]*\})+", "", line.strip()))
                                                     for line in option.raw.splitlines())]

    def cap_flask(self, slot: str, off: bool) -> None:
        """(SEARCH44) Switch a damage flask's slot off for the button cap and keep it off (CAPPED_FLASKS), or let it back
        on; then the flasks are synced (sync_flasks)."""
        capped = dict(getattr(self.build, CAPPED_FLASKS, None) or {})
        option = self.build.equipped.get(slot)
        if off and option is not None:
            capped[slot] = option.raw
        else:
            capped.pop(slot, None)
        setattr(self.build, CAPPED_FLASKS, capped)
        self.sync_flasks()

    def part_time(self) -> dict[str, tuple[float, str]]:
        """Equipped flask and charm slots switched on whose effect is up only part of the fight: slot -> (share, name)."""
        out = {}
        for slot in [*FLASK_SLOTS, *CHARM_SLOTS]:
            option = self.build.equipped.get(slot)
            if option is not None:
                up = self.share(slot, self.flask_info([option.raw])[0], option.raw)
                if FLASK_ON <= up < FLASK_WHOLE:
                    out[slot] = (up, option.name)
        return out

    def recovery_stats(self, replace: dict[str, dict] | None = None, raws: dict[str, str] | None = None) -> dict:
        """Flask recovery per second (the sustain floor's flask share), with `replace`d slots (`raws`: their texts).
        Each flask's own text goes to recovery_per_second (SEARCH22, MECHC25's item): its own "Effect is not removed
        when Unreserved Mana is Filled" (Melting Maelstrom) is how flasks.pob_counts_whole knows PoB counts that flask's
        whole recovery up the whole fight; without the text ours was added on top of PoB's (an OVERCOUNT of Mana
        recovery in the sustain and recovery floors; Enduring Elixirs' Life case reads the build's flag, not the text)."""
        replace, raws = replace or {}, raws or {}
        totals = {field: 0.0 for field in RECOVERY_FIELDS.values()}
        for slot in FLASK_SLOTS:
            if slot in replace:
                info, raw = replace[slot], raws.get(slot, "")
            else:
                option = self.build.equipped.get(slot)
                info = self.flask_info([option.raw])[0] if option else None
                raw = option.raw if option else ""
            pool = flask_slot_pool(slot, raw)  # (SEARCHB22: the flask's base pool; the slot's without MECHC96's reader)
            if info:
                totals[RECOVERY_FIELDS[pool]] += recovery_per_second(info, self.charges, pool, raw)
        return totals

    def sync_flasks(self) -> None:
        """After the build changed elsewhere (passives, other gear): re-read charge generation, switch
        flask and charm slots on or off to match it, and refresh flask recovery. First, an item the build's passives
        no longer let it use comes off (enforce_restrictions)."""
        self.enforce_restrictions()
        build = self.build
        # (Charges.of: with the request's boss preset's add kills, which give flasks and charms charges on the King /
        # Atziri presets, MECHC9; from_bridge alone counted none)
        self.charges = Charges.of(build)
        data = build.call("chargeGain")
        changed = False
        for slot in [*FLASK_SLOTS, *CHARM_SLOTS]:
            option = build.equipped.get(slot)
            if option is not None and self.counts(slot, self.flask_info([option.raw])[0], option.raw) != data["active"].get(slot):
                build.equip(slot, option, active=not data["active"].get(slot))
                changed = True
        extra = self.recovery_stats()
        if changed or extra != build.extra_stats:
            build.extra_stats = extra
            build.refresh()

    def flask_report(self) -> list[dict]:
        """Each equipped flask and charm: uptime in a boss fight, whether its effect counted, recovery."""
        rows = []
        for slot in [*FLASK_SLOTS, *CHARM_SLOTS]:
            option = self.build.equipped.get(slot)
            if option is None:
                continue
            info, pool = self.flask_info([option.raw])[0], flask_slot_pool(slot, option.raw)  # (SEARCHB22)
            share = uptime(info, self.charges, pool, option.raw)
            # (MECHC34 via the manager 22:08: the row reads the flask's text as its score does, Gear.recovery_stats)
            rows.append({"slot": slot, "name": option.name, "pool": pool, "uptime": share,
                         "counted": self.counts(slot, info, option.raw),
                         "part_time": FLASK_ON <= share < FLASK_WHOLE,  # counted at its share (weigh_uptimes)
                         "recovery": recovery_per_second(info, self.charges, pool, option.raw) if pool else 0.0,
                         "full_pool": self.full_pool_reason(info, pool, option.raw, share)})
        return rows

    def full_pool_reason(self, info: dict, pool: str | None, raw: str, share: float) -> str | None:
        """How Life (Mana) filling up ends a flask's effect, when that, not its charges, sets its uptime (MECHC4's
        flasks.full_pool_cap; None while that isn't in this tree, or when the cap doesn't bind)."""
        from builder.search import flasks

        cap_of = getattr(flasks, "full_pool_cap", None)
        cap = cap_of(info, self.charges, pool, raw) if cap_of is not None else None
        return cap[1] if cap is not None and cap[0] < 1.0 and abs(cap[0] - share) < 1e-9 else None

    # Rares -----------------------------------------------------------------------------------

    def build_rare(self, slot: str, deadline: float,
                   required: Callable[[Affix], bool] | list[Callable[[Affix], bool]] | None = None,
                   base_name: str | None = None, variant: int | None = None) -> ItemOption | None:
        """_build_rare's item, with Perfect Flux on its granted skill when that pays (SEARCHC4, OFF by default)."""
        # (SEARCHB49, state.TRIAL_PRICED) the slot's end holds for the real trials its what-ifs ask for too
        build = getattr(self, "build", None)
        ends = getattr(build, "item_trial_deadline", None)
        if TRIAL_PRICED and build is not None:
            build.item_trial_deadline = deadline if ends is None else min(ends, deadline)
        try:
            option = self._build_rare(slot, deadline, required, base_name, variant)
        finally:
            if TRIAL_PRICED and build is not None:
                build.item_trial_deadline = ends
        if option is not None and self.pick_mins.get(slot):  # (SLOTS2) a trial that dropped a picked mod or its minimum
            from builder.request.slot_picks import meets_pick  # (a flux, an element transform) isn't the user's item

            if not meets_pick(self.ctx, option.raw, {"groups": self.pick_groups[slot], "mins": self.pick_mins.get(slot)}):
                return None
        if option is None or not perfect_flux_enabled():
            return option
        return self.perfect_flux_trial(slot, option, deadline) or option

    def perfect_flux_trial(self, slot: str, option: ItemOption, deadline: float) -> ItemOption | None:
        """(SEARCHC4, POE2_SEARCH_PERFECT_FLUX=1) The rare `option` with its base's granted skill at level 20, kept when
        the score after the Flux's price beats it. Deterministic. PoB scores a granted skill at the highest level the
        character meets (test_item_grants), so a character who can't use level 20 gains nothing and the Flux isn't bought.
        (SEARCHC8) A unique too: every skill it grants below level 20 (THE USER, 27 Nov: any item not Corrupted or
        Sanctified). Never a Corrupted or Sanctified item."""
        if (not option.rare and not option.unique) or clock.now() > deadline or SEALED_LINE.search(option.raw):
            return None
        if option.rare and not option.unique:
            implicit = (self.ctx.bases_by_name.get(option.base) or {}).get("implicit") or ""
            if not any(INHERENT_SKILL.match(re.sub(r"^(?:\{[^}]*\})*", "", line.strip())) for line in implicit.splitlines()):
                return None
        if not any(int(m.group(2)) < PERFECT_FLUX_LEVEL for m in GRANTED_SKILL_LINE.finditer(option.raw)):
            return None
        flux = 0.0 if self.ctx.ssf else self.ctx.payload.get("perfect_flux_price")
        if flux is None or (option.price or 0.0) + flux > self.left_for(slot) + 1e-9:
            return None
        raw = GRANTED_SKILL_LINE.sub(lambda m: f"{m.group(1)}Grants Skill: Level {PERFECT_FLUX_LEVEL} {m.group(3)}", option.raw)
        build = self.build
        key = alloys.alloy_key(raw)
        if option.alloy:  # (the item's DPS factor follows its new text, as in the what-if below)
            if getattr(build, "alloy_raws", None) is None:
                build.alloy_raws = {}
            build.alloy_raws[key] = option.alloy_scale
        (before, _), (after, _) = self.deltas(slot, [option.raw, raw])
        if after - self.lam * flux <= before + EPSILON:
            if option.alloy:
                build.alloy_raws.pop(key, None)
            return None
        note = (f"{PERFECT_FLUX} ({flux:.3g} div): sets the item's granted skill to level {PERFECT_FLUX_LEVEL} "
                f"(deterministic, R51-10). The character must meet that level's requirements"
                + (". On a unique: any item that isn't Corrupted or Sanctified takes it (THE USER, 27 Nov); use it "
                   "BEFORE any corruption" if option.unique else ""))
        return dataclasses.replace(option, raw=raw, price=None if option.price is None else option.price + flux,
                                   craft_route=(*option.craft_route, note))

    def drop_variant(self, slot: str, base: dict, level: int) -> dict:
        """(ITEMS22) A base the game drops in several versions under one name (items10.DROP_VARIANTS_10: Tournament Mail's
        Fire / Cold / Lightning Resistance, Two-Stone Ring's pairs, Runeforged Sacrificial Regalia's per-Corrupted-Item
        lines) with the version that scores best for the build, bare, in one what-if batch; PoB's own row on a tie."""
        from builder.search.items10 import drop_variants_10

        texts = drop_variants_10(base)
        if len(texts) < 2:
            return base
        cases = [{**base, "implicit": t} for t in texts]
        scored = self.deltas(slot, [rare_text(slot, c, level, []) for c in cases])
        own = base.get("implicit") or ""
        best = max(range(len(cases)), key=lambda k: (scored[k][0], texts[k] == own))
        return base if texts[best] == own else cases[best]

    def _build_rare(self, slot: str, deadline: float,
                    required: Callable[[Affix], bool] | list[Callable[[Affix], bool]] | None = None,
                    base_name: str | None = None, variant: int | None = None) -> ItemOption | None:
        """The best rare for this slot within its budget, affix by affix (for a flask or charm, the
        best magic item: one prefix and one suffix). With `required`, the rare starts from the best
        affix that passes it (a condition's source, builder/search/sources.py), on the best base
        that can roll one; with a list of them, one affix for each, on a base that can roll them all. With `variant`, the base's implicit is that variant's (Absent Amulet's Cast on Critical)."""
        if self.restriction(slot) is not None:  # a rare isn't a Normal item; an unusable slot takes nothing
            return None
        if slot in self.pick_groups and getattr(self, "_squire_slot", None) != slot:  # (SLOTS1) the picked mod groups
            required = [*requires(required), *self.pick_rules(slot)]
        bases = [o for o in self.options(slot) if not o.unique and (base_name is None or o.base == base_name)]
        if not bases or clock.now() > deadline:
            return None
        magic, held_suffix = is_flask_slot(slot), self.held_row(slot)
        scored = self.deltas(slot, [o.raw for o in bases])
        base = None
        for _, option in sorted(zip((s for s, _ in scored), bases), key=lambda x: -x[0]):
            candidate = self.ctx.bases_by_name[option.base]
            if not self.takes_row(option.base, held_suffix):  # (U270)
                continue
            pools = self.magic_pools[candidate["type"]] if magic else self.pools
            if required is None or all(any(r(a) for a in pools.pool(candidate["name"])) for r in requires(required)):
                base_option, base = option, candidate
                break
        if base is None:
            return None
        if variant is not None:
            base = {**base, "implicit": implicit_variant(base.get("implicit"), variant)}
        limits = MAGIC_LIMIT if magic else affix_limits(base)
        text, price_of = (magic_text, magic_price) if magic else (rare_text, rare_price)
        pool = pools.pool(base["name"])
        if not pool:
            return None
        left = self.left_for(slot)
        level = pools.item_level
        if variant is None and not magic:
            base = self.drop_variant(slot, base, level)

        # Score each affix alone, keep the best few of each kind
        scored = self.deltas(slot, [text(slot, base, level, [a]) for a in pool])
        ranked = sorted(zip((s for s, _ in scored), pool), key=lambda x: -x[0])
        shortlist = []
        for kind in limits:
            shortlist += [a for _, a in ranked if a.type == kind][:SCREEN_KEEP]

        chosen: list = []
        for rule in requires(required):  # (several for resist_swap_round: each its own affix, within the limits)
            groups = held_keys(chosen)
            counts = {kind: sum(1 for a in chosen if a.type == kind) for kind in limits}
            forced = next((a for _, a in ranked if rule(a) and a.group not in groups
                           and counts.get(a.type, 0) < limits.get(a.type, 0)), None)
            if forced is None:
                return None
            while price_of(slot, chosen + [forced]) > left + 1e-9 and forced.lower is not None and rule(forced.lower):
                forced = forced.lower  # (SLOTS2: the cheaper tier only while it passes the rule: a pick's minimum)
            if getattr(rule, "lift", None) is not None:
                forced = rule.lift(forced)  # (SLOTS2: a picked mod's first number rolled up to the user's minimum)
            if price_of(slot, chosen + [forced]) > left + 1e-9:
                return None
            chosen.append(forced)
        current = self.deltas(slot, [text(slot, base, level, chosen)])[0][0]
        paid = not magic and getattr(pools, "last_tier", 0) > 0  # (ITEMS30, D98: with a budget, tiers 3 and 4 too)
        held, pick, lines = len(chosen), tier_ladder.fitting if paid else tier_ladder.plain, shortlist
        cut = False  # (SEARCHD1 hook: True when the deadline, not the affixes, ended the fill)
        while clock.now() < deadline:
            groups = held_keys(chosen)
            counts = {kind: sum(1 for a in chosen if a.type == kind) for kind in limits}
            options = [c for a in lines if a.group not in groups and counts[a.type] < limits[a.type]
                       for c in pick(pools.choices(a, chosen), lambda c: price_of(slot, chosen + [c]) <= left + 1e-9)]
            if not options:
                break
            scored = self.deltas(slot, [text(slot, base, level, chosen + [a]) for a in options])
            best_value, best = max(((s - self.lam * price_of(slot, chosen + [a]), a)
                                    for (s, _), a in zip(scored, options)), key=lambda x: x[0])
            if best_value <= current - self.lam * price_of(slot, chosen) + EPSILON:
                if pick is tier_ladder.fitting:  # (ITEMS30: no line is worth tier 1's or 2's price: tiers 3 and 4 of
                    worth = {a.group for (s, _), a in zip(scored, options) if s > current + EPSILON}  # those that gain)
                    pick, lines = tier_ladder.deeper, [a for a in shortlist if a.group in worth]
                    continue
                break
            chosen.append(best)
            current = best_value + self.lam * price_of(slot, chosen)
        else:
            cut = True
        ranked_filled = False
        if cut and RANKED_FILL_ON and sum(1 for _ in chosen) < sum(limits.values()):
            filled, value = self.ranked_fill(slot, base, level, pools, limits, ranked, chosen, current, left, text, price_of,
                                             utility=not magic)
            if filled is not None:
                chosen, current, ranked_filled = filled, value, True
        # (SEARCHB49; THE USER 14 Dec: "it's still using white items as legitimate options") nothing scores in this slot: a slot
        # that is empty or white still gets a rare of useful lines that cost no score, never a white item (POE2T37377: the belt)
        worn = getattr(self.build, "equipped", {}).get(slot)  # (never `held`: ITEMS30's count of forced lines, tier_mix's)
        if (not chosen and RANKED_FILL_ON and not magic and required is None and base_name is None
                and getattr(self, "_squire_slot", None) != slot and (worn is None or is_normal(worn))):
            chosen, current = self.fill_utility(slot, base, level, pools, limits, [], current, left, deadline)
            ranked_filled = bool(chosen)
        if not chosen and held_suffix is None:
            return None
        # (SEARCHD1 hook) the rare keeps the affixes it has either way; a cut one is said in the result, a finished one
        # clears its slot's row
        if getattr(self, "_squire_slot", None) == slot:  # (ITEMS22: the Squire's item isn't the slot's own: no row)
            pass
        elif cut and len(chosen) < sum(limits.values()):
            unfinished.note(self, "gear", slot, len(chosen), sum(limits.values()), "affixes",
                            "the item built for this slot stopped adding affixes when time ran out; the slot keeps the "
                            "best item found")
        else:
            unfinished.done(self, "gear", slot)
        utility: list = []
        if not magic and not ranked_filled:  # (SEARCHB5; THE USER 23 Nov: no empty affix slots)
            utility, current = self.fill_utility(slot, base, level, pools, limits, chosen, current, left, deadline)
            chosen = chosen + utility
        if paid:  # (ITEMS30, D98: the best tiers for the money, line by line)
            chosen, current = self.tier_mix(slot, base, level, pools, chosen, held, current, left, deadline)
            utility = chosen[len(chosen) - len(utility):]
        if held_suffix is not None:  # (U270: this item is worn for its suffix; no other craft is tried on it: an UNDERCOUNT)
            return self.bloodforged_trial(slot, base, base_option, level, limits, chosen, current, deadline, held_suffix)
        if not magic and aldur_enabled() and aldur_weapon(base):  # (SEARCHC2: an Aldur rune's element transform)
            transformed = self.aldur_trial(slot, base, base_option, level, pools, limits, shortlist, chosen, current,
                                           left, deadline)
            if transformed is not None:
                return transformed
        if not magic and flux_enabled():  # (SEARCHC1: the rare's elemental resistances turned to chaos by a Void Flux)
            fluxed = self.flux_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline)
            if fluxed is not None:
                return fluxed
        if not magic and influence.enabled():  # (SEARCH30: an influence rune and the affixes it lets roll, influence.py)
            influenced = self.influence_trial(slot, base, base_option, level, pools, limits, chosen, current, left,
                                              deadline)
            if influenced is not None:
                return influenced
        if not magic and (desecrated.enabled() or desecrated.breach_enabled()):  # (SEARCH30 / 31: one Desecrated affix)
            desecrated_option = self.desecrated_trial(slot, base, base_option, level, pools, limits, chosen, current,
                                                      left, deadline)
            if desecrated_option is not None:
                return desecrated_option
        if not magic and bloodforged.enabled() and math.isinf(self.ctx.budget):  # (ITEMS22: one Bloodforged suffix)
            blooded = self.bloodforged_trial(slot, base, base_option, level, limits, chosen, current, deadline)
            if blooded is not None:
                return blooded
        augmented = []  # (one augment an item: the Alloys' lower reading, kept for the Perfect Essences too)
        if not magic and alloys.enabled():  # (SEARCH29: an Alloy in place of a random modifier, builder/search/alloys.py)
            alloyed = self.alloy_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline)
            if alloyed is not None:
                augmented.append(alloyed)
        if not magic and essences.enabled():  # (SEARCHB1: a Perfect Essence, the same way, builder/search/essences.py)
            essenced = self.essence_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline)
            if essenced is not None:
                augmented.append(essenced)
        if len(augmented) > 1:  # (both beat the plain rare: the better after prices; each carries its DPS factor)
            scored = self.deltas(slot, [o.raw for o in augmented])
            return augmented[max(range(len(augmented)), key=lambda i: (self.adjusted(scored[i][0], augmented[i]), -i))]
        if augmented:
            return augmented[0]
        if not magic and catalyst_enabled() and (base["type"] in CATALYST_TYPES or (
                catalyst_body_enabled() and catalysable(base))):  # (SEARCHC2: catalyst quality; SEARCHB20: Grasping Mail)
            catalysed = self.catalyst_trial(slot, base, base_option, level, chosen, current, left, deadline)
            if catalysed is not None:
                return catalysed
        if not magic and augment_effect_enabled() and augment_effect_source(base):  # (SEARCHC3 / 4: Horror, the Alloy)
            effect = self.augment_effect_trial(slot, base, base_option, level, pools, chosen, left, deadline)
            if effect is not None:
                if serle_enabled() and SERLE not in effect.bound:  # (said where the pair wasn't the better route)
                    effect = dataclasses.replace(effect, craft_route=(*effect.craft_route, (
                        f"Not tried: {SERLE} on this item as well. The search takes the {effect.alloy} route first on "
                        f"this item, so a fourth suffix beside it is an open upgrade it hasn't priced")))
                return effect
        if not magic and serle_enabled():  # (SEARCHC3: Serle's Triumph and a fourth suffix)
            serle = self.serle_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline)
            if serle is not None:
                return serle
        if not magic and astrid_enabled():  # (SEARCHC4: Astrid's Creativity and two Alloys)
            astrid = self.astrid_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline)
            if astrid is not None:
                return astrid
        price = None if self.ctx.ssf else price_of(slot, chosen)
        confidence = "ssf" if self.ctx.ssf else "estimate (magic)" if magic else "estimate (uncalibrated)"
        return ItemOption(f"{'Magic' if magic else 'Rare'} {base['type']}", base["name"], base["type"],
                          base.get("subType"), text(slot, base, level, chosen), False, price, confidence,
                          base_option.level, rare=True, affixes=tuple(line for a in chosen for line in a.lines),
                          utility=tuple(line for a in utility for line in a.lines))

    def tier_mix(self, slot: str, base: dict, level: int, pools, chosen: list, held: int, current: float, left: float,
                 deadline: float) -> tuple[list, float]:
        """(ITEMS30, FRESH1 D98) The rare's lines `chosen` (score `current`) at the tiers that are the best value for
        money: each line past the first `held` (forced ones) is scored once at each of its other tiers, the mixes are
        ranked by the sum of those gains less the money's weight (tier_ladder.best_mix), and the best few are scored
        whole. Returns (the lines, their score); unchanged when none beats it. Two what-if calls."""
        if clock.now() > deadline or not chosen:
            return chosen, current
        options = [[a] if i < held else tier_ladder.stand_ins(a, pools.tiers_of(base["name"], a), chosen[:i] + chosen[i + 1:])
                   or [a] for i, a in enumerate(chosen)]
        swaps = [(i, k) for i, row in enumerate(options) for k, a in enumerate(row) if a != chosen[i]]
        if not swaps:
            return chosen, current
        scored = self.deltas(slot, [rare_text(slot, base, level, [*chosen[:i], options[i][k], *chosen[i + 1:]])
                                    for i, k in swaps])
        gains = [[0.0] * len(row) for row in options]
        for (i, k), (score, _) in zip(swaps, scored):
            gains[i][k] = score - current
        mixes = [m for m in tier_ladder.best_mix(chosen, options, gains, lambda mix: rare_price(slot, mix), left, self.lam,
                                                 pools.top_cap) if m != chosen]
        if not mixes:
            return chosen, current
        whole = [s for s, _ in self.deltas(slot, [rare_text(slot, base, level, m) for m in mixes])]
        best = max(range(len(mixes)), key=lambda k: whole[k] - self.lam * rare_price(slot, mixes[k]))
        if whole[best] - self.lam * rare_price(slot, mixes[best]) <= current - self.lam * rare_price(slot, chosen) + EPSILON:
            return chosen, current
        return mixes[best], whole[best]

    # (SEARCHB5; THE USER 23 Nov: "having empty mods on an item is stupid and wasteful") the utility classes an empty affix
    # slot is filled from, first match first: movement speed (the default 25% floor; boots roll it), the defences, the
    # resistances (they free other slots), then anything else the base rolls (quality of life)
    UTILITY_CLASSES = (
        ("movement speed", re.compile(r"increased Movement Speed", re.I)),
        ("defence", re.compile(r"maximum (Life|Energy Shield)|increased (Armour|Evasion|Energy Shield)|to (Armour|Evasion"
                               r" Rating)|Life Regeneration|Ward", re.I)),
        ("resistance", re.compile(r"Resistances?\b", re.I)),
        ("quality of life", re.compile(r".")),
    )

    def ranked_fill(self, slot: str, base: dict, level: int, pools, limits: dict, ranked: list, chosen: list, current: float,
                    left: float, text: Callable, price_of: Callable, utility: bool = True) -> tuple[list | None, float]:
        """(SEARCHB49; RANKED_FILL_ON's note) The affixes for a rare whose time ran out before its affix-by-affix fill ended,
        from the ranking already made (`ranked`: [(the item's score with that affix alone, affix)]): (the whole item's
        affixes, its score), (None, current) when no whole item beats what was `chosen`. Two whole items are put together,
        the best tiers and the next tiers down (cheaper, so more lines fit the money), each line only where its own gain is
        worth its price; each also with its empty places filled by the useful classes (UTILITY_CLASSES), among lines that
        don't lower the score. One what-if call reads them all, so the pick is a scored whole item, never a guess."""
        bare = current if not chosen else self.deltas(slot, [text(slot, base, level, [])])[0][0]
        plans: list[list] = []

        def fits(taken: list, a) -> bool:
            return (a.group not in held_keys(taken) and sum(1 for x in taken if x.type == a.type) < limits.get(a.type, 0)
                    and a in pools.choices(a, taken) and price_of(slot, taken + [a]) <= left + 1e-9)

        for low in (False, True):
            taken = list(chosen)
            for score, affix in ranked:
                if score <= bare + EPSILON:
                    break
                tiers = [affix.lower] if low and affix.lower is not None else pools.choices(affix, taken)
                a = next((x for x in tiers if fits(taken, x)), None)
                if a is not None and score - bare > self.lam * (price_of(slot, taken + [a]) - price_of(slot, taken) if taken
                                                                else price_of(slot, [a])):
                    taken.append(a)
            plans.append(taken)
            if not utility:
                continue
            full = list(taken)
            spare = [(s, x) for s, a in ranked if s >= bare - EPSILON for x in (a.lower or a,)]
            for _, pattern in self.UTILITY_CLASSES:
                for _, a in spare:
                    if any(pattern.search(line) for line in a.lines) and fits(full, a):
                        full.append(a)
            plans.append(full)
        found = []
        for plan in plans:
            if len(plan) > len(chosen) and plan not in found:
                found.append(plan)
        if not found:
            return None, current
        scored = self.deltas(slot, [text(slot, base, level, plan) for plan in found])
        # (a tie goes to the fuller item: the lines cost nothing the score sees; THE USER: no empty affix places)
        value, _, best, score = max((s - self.lam * price_of(slot, plan), len(plan), i, s) for i, (plan, (s, _)) in enumerate(zip(found, scored)))
        now = current - (self.lam * price_of(slot, chosen) if chosen else 0.0)
        if value < now - EPSILON:
            return None, current
        return found[best], score

    def fill_utility(self, slot: str, base: dict, level: int, pools, limits: dict, chosen: list, current: float,
                     left: float, deadline: float) -> tuple[list, float]:
        """The affixes for every prefix / suffix slot the scoring affixes left empty (a bought rare has those slots
        filled anyway). The candidates the base rolls (no group taken, the tier-1 cap kept, within the budget at the rare
        model's price: a fuller item costs more there, x1.05 a low-tier affix, x4 a tier-1) are scored once, each alone
        on the item; then each empty slot in turn takes the first UTILITY_CLASSES class with any candidate that doesn't
        lower the item's score, its best by that what-if. One what-if call for the lot (a rare is built many times a run),
        and the full item is checked once: if the fills together lower its score, none is kept. Returns (the fills,
        the item's score with them: `current` when none is kept; SEARCHB6: build_rare scored it again before)."""
        if clock.now() > deadline:
            if len(chosen) < sum(limits.values()) and getattr(self, "_squire_slot", None) != slot:  # (SEARCHD1 hook)
                unfinished.note(self, "gear", slot, len(chosen), sum(limits.values()), "affixes",
                                "time ran out before its empty affix slots were filled; the item keeps the affixes it has")
            return [], current
        groups = held_keys(chosen)
        counts = {kind: sum(1 for a in chosen if a.type == kind) for kind in limits}
        if all(counts[kind] >= limits[kind] for kind in limits):
            return [], current
        options = [c for a in pools.pool(base["name"]) if counts.get(a.type, 0) < limits.get(a.type, 0)
                   and a.group not in groups and not a.influence and not a.desecrated and not a.crafted
                   # (ITEMS30, D98) with a budget, at its lowest tier: tier_mix raises it where that pays
                   for c in (tier_ladder.lowest if getattr(pools, "last_tier", 0) > 0 else tier_ladder.plain)(
                       pools.choices(a, chosen), lambda c: rare_price(slot, chosen + [c]) <= left + 1e-9)]
        if not options:
            return [], current
        scored = [s for s, _ in self.deltas(slot, [rare_text(slot, base, level, chosen + [a]) for a in options])]
        added: list = []
        while True:
            taken = chosen + added
            used = held_keys(taken)
            have = {kind: sum(1 for a in taken if a.type == kind) for kind in limits}
            open_ones = [(s, a) for s, a in zip(scored, options) if a.group not in used and have[a.type] < limits[a.type]
                         and s >= current - EPSILON and rare_price(slot, taken + [a]) <= left + 1e-9
                         and (not a.top or a in pools.choices(a, taken))]
            pick = None
            for _, pattern in self.UTILITY_CLASSES:
                fitting = [(s, a) for s, a in open_ones if any(pattern.search(line) for line in a.lines)]
                if fitting:
                    pick = max(fitting, key=lambda x: (x[0], -rare_price(slot, taken + [x[1]])))[1]
                    break
            if pick is None:
                break
            added.append(pick)
        if not added:
            return [], current
        full = self.deltas(slot, [rare_text(slot, base, level, chosen + added)])[0][0]
        return ([], current) if full < current - EPSILON else (added, full)

    def flux_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict, chosen: list,
                   current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC1, POE2_SEARCH_FLUX=1; THE USER 23 Nov: cheap triple-resistance boots + a Void Flux = the chaos
        resistance the build needs on one item, movement speed kept) the rare `chosen` (score `current`) bought with
        elemental resistance affixes and turned by a Void Flux (rares.void_fluxed: every Fire / Cold / Lightning
        resistance line to its chaos equivalent, poe2db's table). Tried: the rare as it is fluxed (if it has elemental
        resistances), and the rare with 1, 2, 3... of its open suffixes given the best elemental resistance affixes (a
        different element each, as bought) and then fluxed: converted chaos mods coexist (R50-4), which no plain rare can
        roll. Priced as the input rare (the rare price model) + 1 Void Flux (exchange); kept when it beats the plain rare
        after prices. Deterministic: no odds. Not for a Corrupted item (none is built here). (SEARCHC2) Blazing / Chilling /
        Crackling Flux the same way, each priced from the exchange (rares.flux_line)."""
        prices = self.ctx.payload.get("flux_prices") or {}
        if clock.now() > deadline:
            return None
        groups = held_keys(chosen)
        open_suffixes = limits.get("Suffix", 0) - sum(1 for a in chosen if a.type == "Suffix")
        extras = []  # the best affix of each elemental resistance group the base rolls, best tier first
        for affix in pools.pool(base["name"]):
            if is_elemental_resistance(affix) and affix.type == "Suffix" and affix.group not in groups:
                pick = next(iter(pools.choices(affix, chosen)), None)
                if pick is not None and pick.group not in held_keys(extras):
                    extras.append(pick)
        # 1.0 (ITEMS1, 1.0.0 line 1392; rares._one_flux_10): a Flux changes ONE line, so an item with more than one
        # line to change is a random pick (not offered): at most one bought extra
        most = 1 if rules10.on() else min(open_suffixes, len(extras))
        trials = [list(chosen)] + [list(chosen) + extras[:k] for k in range(1, min(most, open_suffixes, len(extras)) + 1)]
        cases = []  # (target, flux price, bought, fluxed)
        # (SEARCHC2) the three elemental Fluxes too, behind the same switch: all of an item's other elemental
        # resistances into one element (poe2db: same numbers, the element word changed: rares.flux_line)
        for target, name in FLUX_NAMES.items():
            flux = 0.0 if self.ctx.ssf else prices.get(name)
            if flux is None:
                continue
            for bought in trials:
                out = fluxed(bought, target)
                if out is not None and rare_price(slot, bought) + flux <= left + 1e-9:
                    cases.append((target, flux, bought, out))
        if not cases:
            return None
        scored = self.deltas(slot, [rare_text(slot, base, level, out) for *_, out in cases])
        plain = current - self.lam * rare_price(slot, chosen)
        best = max(((s - self.lam * (rare_price(slot, bought) + flux), target, flux, bought, out)
                    for (s, _), (target, flux, bought, out) in zip(scored, cases)), key=lambda x: x[0])
        if best[0] <= plain + EPSILON:
            return None
        _, target, flux, bought, out = best
        name = FLUX_NAMES[target]
        price = None if self.ctx.ssf else rare_price(slot, bought) + flux
        if rules10.on():  # 1.0.0 line 1392: one line per Flux, no duplicate of the converted type (rares._one_flux_10)
            into = ("its one Fire / Cold / Lightning resistance line into chaos resistance (poe2db's tier map, R50-4; "
                    "1.0: a Flux changes a single modifier)" if target == "Chaos" else
                    f"its one other elemental resistance line into {target} resistance (same numbers; 1.0: a Flux "
                    "changes a single modifier)")
        else:
            into = ("every Fire / Cold / Lightning resistance into chaos resistance (poe2db's tier map, R50-4 HIGH)"
                    if target == "Chaos" else f"every other elemental resistance into {target} resistance (same "
                                              "numbers; poe2db's table, SEARCHC2)")
        note = (f"{name}: buy the rare with {sum(1 for a in bought if is_elemental_resistance(a))} elemental "
                f"resistance affix(es) ({rare_price(slot, bought):.3g} div, the rare price model), then use a {name} "
                f"({flux:.3g} div) to turn {into} (deterministic). A Fractured modifier is not transformed (0.5.1 Hotfix 8): buy a copy with none among the lines it must change")
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          rare_text(slot, base, level, out), False, price,
                          "ssf" if self.ctx.ssf else f"estimate (craft route: {name})", base_option.level, rare=True,
                          affixes=tuple(line for a in out for line in a.lines), craft_route=(note,))

    def catalyst_tags(self) -> dict[str, tuple[str, ...]]:
        if getattr(self, "_catalyst_tags", None) is None:
            self._catalyst_tags = {m["id"]: tuple(m.get("modTags") or ()) for m in self.ctx.data.mods.get("Item", [])}
        return self._catalyst_tags

    def catalyst_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, chosen: list, current: float,
                       left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC2, POE2_SEARCH_CATALYST=1; R51-10 #3) The rare Ring / Amulet `chosen` (score `current`) with its
        maximum quality (20%, or a Breach Ring's 40 / 45: rares.catalyst_quality) of one catalyst: every catalyst whose tag one of its affixes carries is scored (rares.catalysed_text:
        PoB scales the matching lines), priced as the rare + CATALYSTS_PER_20 per 20% x the catalyst (exchange); the best
        kept when it beats the plain rare after prices. Deterministic (a catalyst adds 1% quality each, R52-5)."""
        prices = self.ctx.payload.get("catalyst_prices") or {}
        if clock.now() > deadline or not chosen or (not prices and not self.ctx.ssf):
            return None
        tags = self.catalyst_tags()
        own = implicit_tags(base["name"])  # (SEARCHC3: a catalyst scales the implicit too, Lazuli Ring trade search)
        names = [n for n in CATALYSTS if (self.ctx.ssf or n in prices)
                 and (any(catalyst_matches(n, a, tags) for a in chosen)
                      or any(set(CATALYSTS[n][1]) & set(t) for t in own))]
        plain_text = rare_text(slot, base, level, chosen)
        top = catalyst_quality(base)  # (20, or the ring's own maximum: Breach Ring 40, Refined Breach Ring 45)
        # (SEARCHC3; R55-12, the manager 23 Nov 17:52) The Essence of the Breach route, +20 more: the quality stays after
        # the Essence's prefix is removed, so the finished item keeps all its affixes. (SEARCHC4, the manager's YES) Plain
        # Rings and Amulets too (40%; poe2db: the Essence works on Rings and Amulets), Breach Rings 60 / 65.
        # Materials: the Essence + BREACH_ANNULS Orbs of Annulment (the line off a 3-mod item, early: at most 3 tries)
        extra = (self.ctx.payload.get("breach_quality_prices") or {}).get(BREACH_ESSENCE)
        annul = self.ctx.influence_prices.get(influence.ANNUL)
        routes = [(top, 0.0)]
        jewellery = base["type"] in CATALYST_TYPES  # (SEARCHB20: the Essence route is the Ring / Amulet one)
        if jewellery and rules10.on():
            # 1.0 (ITEMS1; 1.0.0 line 1395): "Essence of the Breach now applies +20% to Maximum Quality as a Fractured
            # Modifier": the line can't be annulled off any more, so it keeps one prefix slot for good and no Annulment
            # is bought; offered only when the rare leaves a prefix free for it
            free = sum(1 for a in chosen if a.type == "Prefix") < affix_limits(base).get("Prefix", 3)
            if free and (self.ctx.ssf or extra is not None):
                routes.append((top + BREACH_ESSENCE_QUALITY, 0.0 if self.ctx.ssf else extra))
        elif jewellery and (self.ctx.ssf or (extra is not None and annul is not None)):
            routes.append((top + BREACH_ESSENCE_QUALITY, 0.0 if self.ctx.ssf else extra + BREACH_ANNULS * annul))
        if rules10.on():
            # 1.0.0 line 1556: "The hard cap on item quality is now 50% (previously 40%) ... this cap only applies to
            # quality on the item itself" (ITEMS1): a route above it stops at it (the cheaper route kept on a tie).
            # UNVERIFIED that it binds catalyst quality: 0.5's live Breach Rings showed +60 / +75 under a 40% cap
            # (research breach-ring-quality-route-r55.md); the notes' plain words are the headline (RESEARCH asked)
            capped = {}
            for quality, steps in routes:
                quality = min(quality, QUALITY_CAP_10)
                capped[quality] = min(steps, capped.get(quality, steps))
            routes = sorted(capped.items())
        cases = []
        for name in names:
            for quality, steps in routes:
                cost = 0.0 if self.ctx.ssf else CATALYSTS_PER_20 * quality / CATALYST_QUALITY * prices[name] + steps
                if rare_price(slot, chosen) + cost <= left + 1e-9:
                    cases.append((name, cost, quality))
        if not cases:
            return None
        texts = [catalysed_text(plain_text, chosen, tags, n, q, own) for n, _, q in cases]
        scored = self.deltas(slot, texts)
        plain = current - self.lam * rare_price(slot, chosen)
        # (ties go to the cheaper case: quality no line feels never wins on a tie)
        value, _, name, cost, quality = max(((s - self.lam * (rare_price(slot, chosen) + c), -c, n, c, q)
                                             for (s, _), (n, c, q) in zip(scored, cases)), key=lambda x: x[:2])
        if value <= plain + EPSILON:
            return None
        raised = sum(1 for a in chosen if catalyst_matches(name, a, tags)) \
            + sum(1 for t in own if set(CATALYSTS[name][1]) & set(t))
        count = CATALYSTS_PER_20 * quality // CATALYST_QUALITY
        note = (f"{name} x{count}: {quality}% quality raises the {raised} modifier"
                f"{'s' if raised != 1 else ''} with its tag ({'/'.join(CATALYSTS[name][1])}) by {quality}% "
                f"({cost:.3g} div; {CATALYSTS_PER_20} per {CATALYST_QUALITY}% is LOW-MEDIUM and UNVERIFIED, R52-5)")
        rows: tuple[str, ...] = ()
        if quality > top and rules10.on():
            note += (f". Order: on a Rare {base['name']} with a prefix free, use {BREACH_ESSENCE}: in 1.0 its "
                     f"+{BREACH_ESSENCE_QUALITY}% to Maximum Quality line is a Fractured prefix (1.0.0 line 1395) that "
                     f"stays on the item (it takes that prefix slot for good); then the catalysts up to {quality}%. Don't "
                     f"use Omen of Catalysing Exaltation afterwards (it consumes the quality)")
            if top > CATALYST_QUALITY:
                note += ". The ring base's own price is UNVERIFIED (not on the exchange)"
        elif quality > top:
            infuser = (self.ctx.payload.get("breach_quality_prices") or {}).get(BREACH_INFUSER)
            whittle = [self.ctx.influence_prices.get(n) for n in ("Omen of Whittling", influence.CHAOS)]
            note += (f". Order: on a Rare {base['name']} with few modifiers, use {BREACH_ESSENCE} (its prefix raises the "
                     f"maximum by {BREACH_ESSENCE_QUALITY}), add the catalysts up to {quality}%, remove the Essence's line "
                     f"with Orbs of Annulment (at most {BREACH_ANNULS} on a 3-mod {base['type'].lower()}; the quality "
                     f"stays, R55-12 HIGH), then craft the rest, so no affix slot is lost. Don't use Omen of Catalysing "
                     f"Exaltation afterwards (it consumes the quality)")
            if top > CATALYST_QUALITY:
                note += ". The ring base's own price is UNVERIFIED (not on the exchange)"
            if None not in whittle:
                rows += (f"Row: removing the line from a finished ring instead: Omen of Whittling + Chaos Orb, "
                         f"{sum(whittle):.3g} div (MEDIUM)",)
            if quality == 65 and infuser is not None:
                rows += (f"Row, NOT counted: 75% with {BREACH_INFUSER} ({infuser:.3g} div each) while the Essence's line "
                         f"is still on; its step per use and its chance to corrupt the ring are UNVERIFIED",)
        if not jewellery:
            rows += ("Both qualities apply (R96-2 (c), HIGH: item_can_have_catalyst_quality_in_addition_to_base_quality): "
                     "its defence quality stays beside the catalyst's. Row (the old reading, lower): the defence quality "
                     "lost when catalysed",)
        price = None if self.ctx.ssf else rare_price(slot, chosen) + cost
        final = catalysed_text(plain_text, chosen, tags, name, quality, own)
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          final, False, price,
                          "ssf" if self.ctx.ssf else "estimate (craft route: catalysts)", base_option.level, rare=True,
                          affixes=tuple(line for a in chosen for line in a.lines), craft_route=(note, *rows))

    ALDUR_KEEP = 6  # converted affixes of each kind (by a what-if alone) the Aldur route's greedy fill tries (a budget)

    def aldur_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                    shortlist: list, chosen: list, current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC2, POE2_SEARCH_ALDUR=1; THE USER 23 Nov: "the breath/ire/passion/betrayal of aldur augments that change
        a weapon's elemental types around") The rare weapon built for an Aldur rune: affixes picked as they roll on the
        base (their own groups and spawn tags, so added Fire, Cold and Lightning may sit side by side), scored as the
        rune leaves them (rares.AldurConverter: poe2db's 78-row table, tier for tier; the implicit untouched, UNVERIFIED),
        the rune socket-bound in one socket. For each rune: the converted affixes screened alone, the best ALDUR_KEEP of
        each kind plus the plain shortlist's affixes the rune leaves alone, then a greedy fill while the score after
        prices rises. Priced as the rare bought with the SOURCE affixes (the rare price model) + the rune (exchange).
        Kept when it beats the plain rare with its best ordinary rune in that socket (the rune takes it for good). PoB
        ignores the rune's transform line (R51-10 HIGH), so this rewrite is what scores it; the rune's Bonded line
        counts only with an unlock (PoB's own switch)."""
        if clock.now() > deadline or socket_count(base, False) < 1:
            return None
        converters = self.__dict__.setdefault("_aldur_converters", {})
        if pools.roll not in converters:
            converters[pools.roll] = AldurConverter(self.ctx, pools.roll)
        converter = converters[pools.roll]
        used = self.runes_used(slot)
        pool = pools.pool(base["name"])
        ssf = self.ctx.ssf
        best = None  # (value, rune, bought, converted, price)
        for target, rune in ALDUR_RUNES.items():
            rune_price = 0.0 if ssf else self.runes.price(rune, slot)
            if rune_price is None or clock.now() > deadline \
                    or rune in self.ctx.compiled.filters.forbidden_augments \
                    or ((limit := self.runes.limit(rune)) and used.get(limit[0], 0) >= limit[1]):
                continue
            convert = {a.id: converter.convert(a, target) for a in pool}
            changed = [a for a in pool if convert[a.id] is not None and convert[a.id] is not a]
            if not changed:
                continue
            screen = self.deltas(slot, [rare_text(slot, base, level, [convert[a.id]], runes=[rune]) for a in changed])
            ranked = [a for _, a in sorted(zip((s for s, _ in screen), changed), key=lambda x: -x[0])]
            trial = [a for kind in limits for a in [x for x in ranked if x.type == kind][:self.ALDUR_KEEP]]
            trial += [a for a in shortlist if convert.get(a.id) is a]  # (affixes the rune leaves as they are)

            def text(affixes, convert=convert, rune=rune):
                return rare_text(slot, base, level, [convert[a.id] for a in affixes], runes=[rune])

            def cost(affixes, rune_price=rune_price):
                return rare_price(slot, affixes) + rune_price

            picked: list = []
            value = None
            while clock.now() < deadline:
                groups = held_keys(picked)
                counts = {kind: sum(1 for a in picked if a.type == kind) for kind in limits}
                options = [c for a in trial if a.group not in groups and counts.get(a.type, 0) < limits.get(a.type, 0)
                           for c in pools.choices(a, picked) if convert.get(c.id) is not None
                           and cost(picked + [c]) <= left + 1e-9]
                if not options:
                    break
                scored = self.deltas(slot, [text(picked + [c]) for c in options])
                gain, pick = max(((s - self.lam * cost(picked + [c]), c) for (s, _), c in zip(scored, options)),
                                 key=lambda x: x[0])
                if value is not None and gain <= value + EPSILON:
                    break
                picked, value = picked + [pick], gain
            if value is not None and (best is None or value > best[0]):
                best = (value, rune, picked, [convert[a.id] for a in picked], cost(picked), target)
        if best is None:
            return None
        value, rune, bought, converted, price, target = best
        # (THE USER 23 Nov: no empty affix slots) SEARCHB5's fill on the SOURCE affixes (what the bought rare rolls),
        # each fill then converted like the rest; kept when the converted item with the rune scores no worse after prices
        rune_price = price - rare_price(slot, bought)
        source = self.deltas(slot, [rare_text(slot, base, level, bought)])[0][0]
        utility, _ = self.fill_utility(slot, base, level, pools, limits, bought, source, left - rune_price, deadline)
        utility = [a for a in utility if converters[pools.roll].convert(a, target) is not None]
        if utility and clock.now() < deadline:
            filled = converted + [converters[pools.roll].convert(a, target) for a in utility]
            s = self.deltas(slot, [rare_text(slot, base, level, filled, runes=[rune])])[0][0]
            filled_price = rare_price(slot, bought + utility) + rune_price
            if s - self.lam * filled_price >= value - EPSILON:
                bought, converted, price = bought + utility, filled, filled_price
                value = s - self.lam * filled_price
        desecration = None  # (ITEMS27: one Desecrated affix on the Aldur rare, transformed by the rune too)
        if desecrated.enabled() or desecrated.breach_enabled():
            extra = self.aldur_desecrated(slot, base, level, pools, limits, bought, converted, rune, target, value,
                                          rune_price, left, deadline)
            if extra is not None:
                bought, converted, price, value, steps, affix = extra
                desecration = (affix, steps)
        plain = current - self.lam * rare_price(slot, chosen)
        others = [n for n in self.runes.candidates(base, False) if self.runes.price(n, slot) is not None
                  and not ((limit := self.runes.limit(n)) and used.get(limit[0], 0) >= limit[1])
                  and rare_price(slot, chosen) + self.runes.price(n, slot) <= left + 1e-9]
        if others and clock.now() < deadline:
            socketed = self.deltas(slot, [rare_text(slot, base, level, chosen, runes=[n]) for n in others])
            plain = max([plain] + [s - self.lam * (rare_price(slot, chosen) + self.runes.price(n, slot))
                                   for (s, _), n in zip(socketed, others)])
        if value <= plain + EPSILON:
            return None
        moved = sum(1 for a, c in zip(bought, converted) if c is not a)
        note = (f"{rune}: buy the rare with these affixes ({rare_price(slot, bought):.3g} div, the rare price model; "
                f"{moved} of them in an element the rune transforms), then socket {rune} first "
                f"({0.0 if ssf else self.runes.price(rune, slot):.3g} div, socket-bound): every such damage modifier becomes "
                f"its equivalent, tier for tier (deterministic; poe2db's 78-row table). Modifiers added after socketing "
                f"are not transformed. The base's implicit is assumed untouched (UNVERIFIED, R52-5, R55-4). A Fractured modifier is not transformed (0.5.1 Hotfix 8): buy a copy with none among the lines it must change")
        implicit = aldur_implicit_row(base["name"], target)
        steps: tuple = ()
        if desecration is not None:
            affix, steps = desecration
            plain_bought = [a for a in bought if a is not affix]
            note = (f"{rune} + one Desecrated modifier ({affix.desecrated}, {affix.type}): buy the rare with the other "
                    f"affixes and that slot open ({rare_price(slot, plain_bought):.3g} div), Desecrate and reveal "
                    f"'{' / '.join(affix.lines)}' (the steps below; MEDIUM with a lord Omen, LOW without: desecrated.py), "
                    f"then socket {rune} ({0.0 if ssf else rune_price:.3g} div, socket-bound): it transforms every "
                    f"modifier in an element it changes, the Desecrated one too (the rune's text 'all ... modifiers on "
                    f"the item'; the game's Converted* Chaos twins of Desecrated rows; MEDIUM-HIGH, no live listing "
                    f"read: UNVERIFIED), tier for tier. A Fractured modifier is not transformed (0.5.1 Hotfix 8). The "
                    f"base's implicit is assumed untouched (UNVERIFIED, R52-5, R55-4)")
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          rare_text(slot, base, level, converted, runes=[rune]), False, None if ssf else price,
                          "ssf" if ssf else (f"estimate (craft route: Desecration + {rune})" if desecration is not None
                                             else f"estimate (craft route: {rune})"), base_option.level, rare=True,
                          affixes=tuple(line for a in converted for line in a.lines), runes=(rune,), bound=(rune,),
                          craft_route=(note, *steps, *implicit))

    def aldur_desecrated(self, slot: str, base: dict, level: int, pools, limits: dict, bought: list, converted: list,
                         rune: str, target: str, value: float, rune_price: float, left: float, deadline: float):
        """(ITEMS27; the manager 18 Dec 00:26, an UNDERCOUNT) The Aldur rare with ONE Desecrated affix too, converted by
        the rune like the rest: (bought, converted, price, value, steps, affix) when it beats `value` after prices, else
        None. Legal (MEDIUM-HIGH): the rune "Transforms all <E> modifiers on the item" (game ModRunes text), no exception
        but Fractured ones (0.5.1 Hotfix 8); the game holds weight-0 Chaos twins of Desecrated rows that only Betrayal
        of Aldur can make (ConvertedAbyssChaosPenetration, ConvertedAbyssModQuarterstaffChaosAndAilment1), and poe2db's
        current equivalence table lists those rows (75 / 76). No live listing with both was read (UNVERIFIED). Route:
        Desecrate and reveal first (desecrated.craft_price, on the rare with that slot open), then socket the rune.
        Placed where its side has room or in place of each modifier of its side, as desecrated_trial does."""
        if desecrated.family(base["type"]) is None or clock.now() > deadline:
            return None
        converter = self.__dict__.get("_aldur_converters", {}).get(pools.roll)
        routes = [r for r, on in (("bone", desecrated.enabled()), ("breach", desecrated.breach_enabled())) if on]
        if converter is None or not routes:
            return None
        ssf = self.ctx.ssf
        prices = self.ctx.desecration_prices if not ssf else {m: 0.0 for m in desecrated.MATERIALS}
        groups = held_keys(bought)
        raw = value + self.lam * (rare_price(slot, bought) + rune_price)  # (the Aldur rare's score before prices)
        trials = []  # (bought, converted, price, steps, the Desecrated affix)
        for route in routes:
            pool = self.desecrated_pools(route)
            fresh = [a for a in pool.pool(base["name"]) if a.group not in groups and a.type in limits
                     and converter.convert(a, target) is not None]
            if not fresh or clock.now() > deadline:
                continue
            screen = self.deltas(slot, [rare_text(slot, base, level, converted + [converter.convert(a, target)],
                                                  runes=[rune]) for a in fresh])
            top = [a for s, a in sorted(((s, a) for (s, _), a in zip(screen, fresh)), key=lambda x: -x[0])
                   if s > raw + EPSILON][:self.DESECRATED_KEEP]
            for a in top:
                for c in pool.choices(a, bought):
                    out = converter.convert(c, target)
                    if out is None:
                        continue
                    if sum(1 for x in bought if x.type == c.type) < limits[c.type]:
                        variants = [(list(bought), list(converted))]
                    else:
                        variants = [([x for x in bought if x is not b], [y for x, y in zip(bought, converted) if x is not b])
                                    for b in bought if b.type == c.type]
                    for kept, kept_out in variants:
                        price, steps = desecrated.craft_price(
                            base["type"], rare_price(slot, kept), c, *self.desecration_counts(base, pools, c, kept, route),
                            prices, route)
                        if price is not None and price + rune_price <= left + 1e-9:
                            trials.append((kept + [c], kept_out + [out], price + rune_price, steps, c))
        if not trials or clock.now() > deadline:
            return None
        scored = self.deltas(slot, [rare_text(slot, base, level, t[1], runes=[rune]) for t in trials])
        best, i = max(((s - self.lam * t[2], i) for i, ((s, _), t) in enumerate(zip(scored, trials))), key=lambda x: x[0])
        if best <= value + EPSILON:
            return None
        kept, kept_out, price, steps, affix = trials[i]
        return kept, kept_out, price, best, steps, affix

    def serle_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict, chosen: list,
                    current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC3, POE2_SEARCH_SERLE=1; R51-10 #3, R52-5, R55-6; the manager 23 Nov 14:26) The rare with a full suffix
        side, Serle's Triumph ("+1 Suffix Modifier allowed", socket-bound, limit 1, rares only, never Corrupted /
        Sanctified) and a fourth suffix. Two routes, the score picks:
        - RANDOM FILL (R55-6): one Exalted, Greater or Perfect Exalted Orb, keep what lands. Valued as the Alloys are (the
          manager, 18 Nov): DPS at the mean over every suffix row still open, the floors at the worst (the item shown).
        - TARGETED: repeat until a chosen suffix at its tier or better lands; a miss is cleared by an Orb of Annulment
          (with or without Omen of Dextral Annulment, the cheaper), which takes a wanted modifier m / (m + 1) of the time,
          counted as a fresh copy of the rare with its rune.
        With the prefixes full the Exalt can only land on the open suffix, so no Omen of Dextral Exaltation is priced
        (R55-6: a reading of the affix rules, UNVERIFIED for this slot; the Omen version is a row). With a prefix open the
        Omen is priced in. Odds: equal weight per modifier row (LOW; R33-23). The rune costs the socket: kept only when it
        beats the plain rare with its best ordinary rune there, after prices."""
        suffixes = sum(1 for a in chosen if a.type == "Suffix")
        if clock.now() > deadline or socket_count(base, False) < 1 or not limits.get("Suffix") \
                or suffixes < limits["Suffix"] or SERLE in self.ctx.compiled.filters.forbidden_augments:
            return None
        ssf = self.ctx.ssf
        rune_price = 0.0 if ssf else self.runes.price(SERLE, slot)
        used = self.runes_used(slot)
        limit = self.runes.limit(SERLE)
        names = self.runes.candidates(base, False)
        if rune_price is None or SERLE not in names or (limit and used.get(limit[0], 0) >= limit[1]):
            return None
        prices = {m: 0.0 for m in influence.MATERIALS} if ssf else self.ctx.influence_prices
        orbs = {n: 0.0 for n, _ in SERLE_EXALTS} if ssf else (self.ctx.payload.get("serle_prices") or {})
        exalts = [(n, floor, orbs[n]) for n, floor in SERLE_EXALTS if n in orbs]
        omen_price = prices.get(influence.EXALTATION["Suffix"])
        prefixes_full = sum(1 for a in chosen if a.type == "Prefix") >= limits.get("Prefix", 0)
        if not exalts or (not prefixes_full and omen_price is None):
            return None
        omen = 0.0 if prefixes_full else omen_price
        market = rare_price(slot, chosen) + rune_price
        build, objective = self.build, self.build.objective

        def text(extra) -> str:
            return rare_text(slot, base, level, chosen + [extra], runes=[SERLE])

        # What each open suffix row does: the top row of each group first; a group whose top row moves nothing has
        # lower tiers that move nothing either (lower tiers of a group never score higher: AffixPools.pool)
        rows = pools.side_outcomes(base["name"], "Suffix", chosen)
        if not rows:
            return None
        bare = self.deltas(slot, [rare_text(slot, base, level, chosen, runes=[SERLE])])[0][0]
        # (ITEMS17) per PoB group, not per exclusion key: one game family spans several PoB groups, whose lines differ
        def own(a: Affix) -> str:
            return a.pob_group or a.group

        tops: dict[str, Affix] = {}
        for affix, _ in rows:
            if own(affix) not in tops or affix.level > tops[own(affix)].level:
                tops[own(affix)] = affix
        heads = list(tops.values())
        read: dict[str, tuple[float, dict]] = {}
        for affix, (s, stats) in zip(heads, self.deltas(slot, [text(a) for a in heads])):
            read[affix.id] = (s, self.without_registered(text(affix), stats))
        moved = {own(a) for a in heads if abs(read[a.id][0] - bare) > EPSILON}
        rest = [a for a, _ in rows if a.id not in read and own(a) in moved]
        if rest and clock.now() < deadline:
            for affix, (s, stats) in zip(rest, self.deltas(slot, [text(a) for a in rest])):
                read[affix.id] = (s, self.without_registered(text(affix), stats))
        for affix, _ in rows:
            read.setdefault(affix.id, read[tops[own(affix)].id])

        fill = None  # (value, orb, price, the worst row, scale, the rows, their DPS)
        for orb, floor, orb_price in exalts:
            price = market + orb_price + omen
            if price > left + 1e-9:
                continue
            landed = pools.side_outcomes(base["name"], "Suffix", chosen, floor)
            scored = [(objective.score(read[a.id][1]), n) for n, (a, _) in enumerate(landed)]
            worst = min(scored)[1]
            dps = [objective.dps(read[a.id][1]) for a, _ in landed]
            weights = [w for _, w in landed]
            mean = sum(d * w for d, w in zip(dps, weights)) / sum(weights)
            scale = mean / dps[worst] if dps[worst] > 0 else 1.0
            stats = dict(read[landed[worst][0].id][1])
            stats[alloys.ALLOY_FIELD] = build.alloy_product(slot) * scale
            value = objective.score(stats) - self.lam * price
            if fill is None or value > fill[0]:
                fill = (value, orb, price, landed[worst][0], scale, landed, dps)

        aimed = None  # (value, affix, price, orb, share, how, the Omen version's price)
        for group_affix in pools.pool(base["name"]):
            if group_affix.type != "Suffix" or group_affix.group in held_keys(chosen) or group_affix.influence \
                    or group_affix.desecrated or group_affix.crafted:
                continue
            for option in pools.choices(group_affix, chosen):
                if option.id not in read:
                    continue
                for orb, floor, orb_price in exalts:
                    share = pools.exalt_share(base["name"], option, chosen, floor)
                    found = serle_loop(share, orb_price + omen, chosen, market, prices)
                    if found is None or market + found[0] > left + 1e-9:
                        continue
                    value = read[option.id][0] - self.lam * (market + found[0])
                    if aimed is None or value > aimed[0]:
                        row = None if omen or omen_price is None else \
                            serle_loop(share, orb_price + omen_price, chosen, market, prices)
                        aimed = (value, option, market + found[0], orb, share, found[1], row and market + row[0])
        plain = current - self.lam * rare_price(slot, chosen)
        others = [n for n in names if n != SERLE and self.runes.price(n, slot) is not None
                  and not ((lim := self.runes.limit(n)) and used.get(lim[0], 0) >= lim[1])
                  and rare_price(slot, chosen) + self.runes.price(n, slot) <= left + 1e-9]
        if others and clock.now() < deadline:
            socketed = self.deltas(slot, [rare_text(slot, base, level, chosen, runes=[n]) for n in others])
            plain = max([plain] + [s - self.lam * (rare_price(slot, chosen) + self.runes.price(n, slot))
                                   for (s, _), n in zip(socketed, others)])
        best_value = max([r[0] for r in (fill, aimed) if r is not None], default=None)
        if best_value is None or best_value <= plain + EPSILON:
            return None
        head = (f"{SERLE}: buy the rare at its full suffixes ({rare_price(slot, chosen):.3g} div, the rare price model), "
                f"socket {SERLE} ({rune_price:.3g} div, socket-bound: it takes this socket's rune), then ")
        tail = ("Odds: equal weight per modifier row (LOW). Do all this before any corruption: "
                f"{SERLE} can't go in a Corrupted or Sanctified item")
        side = ("the prefixes are full, so no Omen of Dextral Exaltation is priced (UNVERIFIED for this slot, R55-6)"
                if prefixes_full else f"a prefix is open, so Omen of Dextral Exaltation ({omen:.3g} div) is priced in")
        if aimed is not None and (fill is None or aimed[0] > fill[0]):
            _, affix, price, orb, share, how, row = aimed
            note = (f"{head}aim for \"{'; '.join(affix.lines)}\" or a better tier: {orb} each try, about {share:.1%} a try, "
                    f"{how}, {price - market:.3g} div expected; {side}. {tail}")
            rows_text = () if row is None else (f"Row: with Omen of Dextral Exaltation on every try: {row:.3g} div",)
            if fill is not None:
                rows_text += (f"Row: one {fill[1]} and keep what lands instead: {fill[2]:.3g} div",)
            affixes = chosen + [affix]
            return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                              rare_text(slot, base, level, affixes, runes=[SERLE]), False, None if ssf else price,
                              "ssf" if ssf else f"estimate (craft route: {SERLE}, targeted)", base_option.level, rare=True,
                              affixes=tuple(line for a in affixes for line in a.lines), runes=(SERLE,), bound=(SERLE,),
                              craft_route=(note, *rows_text))
        _, orb, price, affix, scale, landed, dps = fill
        typical = alloys.typical(dps)
        note = (f"{head}one {orb} and keep what lands: {len(landed)} possible suffixes; {side}. The build shows the worst "
                f"outcome for the floors, DPS at the mean. {tail}")
        report = (f"{SERLE} + one {orb}: a random fourth suffix ({len(landed)} outcomes); the floors read the worst (shown), "
                  f"DPS the mean (x{scale:.3f} of the worst's) (the manager's ruling, 18 Nov)",
                  f"Typical outcome: \"{'; '.join(landed[typical][0].lines)}\" (DPS {dps[typical]:,.0f})",
                  f"Worst case: \"{'; '.join(affix.lines)}\"")
        rows_text = () if aimed is None else (f"Row: aim for \"{'; '.join(aimed[1].lines)}\" instead: {aimed[2]:.3g} div",)
        affixes = chosen + [affix]
        option = ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                            rare_text(slot, base, level, affixes, runes=[SERLE]), False, None if ssf else price,
                            "ssf" if ssf else f"estimate (craft route: {SERLE}, random fill)", base_option.level, rare=True,
                            affixes=tuple(line for a in affixes for line in a.lines), runes=(SERLE,), bound=(SERLE,),
                            craft_route=(note, *rows_text), alloy=SERLE, alloy_scale=scale, alloy_report=report,
                            augment="serle_fill")
        if not hasattr(build, "alloy_raws") or build.alloy_raws is None:
            build.alloy_raws = {}
        build.alloy_raws[alloys.alloy_key(option.raw)] = scale
        return option

    def augment_effect_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, chosen: list,
                             left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC3, POE2_SEARCH_AUGMENT_EFFECT=1; THE USER 23 Nov; R50-5, R51-8) Rare Gloves / Boots with Essence of
        Horror's suffix, "60% increased effect of Socketed Augment Items" (every number of every socketed augment line
        x1.6, floored; PoB scales them). The essence removes a random modifier first, or a random suffix with Omen of
        Dextral Crystallisation, so each is scored over which modifier is lost, by the Alloys' ruling (the manager, 18 Nov:
        DPS at the mean, the floors at the worst outcome; the item shown is the worst). The value is all in the runes, so
        both sides are scored with their sockets filled, and the route is kept when it beats the plain rare as filled,
        after prices. Priced as the rare + the essence (+ the Omen). (SEARCHC4) Weapons take the same suffix from Sovereign
        Alloy (20-30%: augment_effect_source). The new suffix must fit whichever modifier is lost: with the suffixes full,
        the route without an Omen starts from the rare made with its least useful suffix left out (alloys.py's rule)."""
        source = augment_effect_source(base)
        if source is None or clock.now() > deadline or socket_count(base, False) < 1 or not chosen:
            return None
        material, mod_id = source
        mod = next((m for m in self.ctx.data.mods.get("Item", []) if m["id"] == mod_id), None)
        if mod is None or mod.get("level", 0) > level or exclusion_group(mod["group"]) in held_keys(chosen):
            return None
        ssf = self.ctx.ssf
        prices = self.ctx.payload.get("augment_effect_prices") or {}
        essence = 0.0 if ssf else (prices.get(HORROR) if material == HORROR else self.ctx.alloy_prices.get(material))
        room = affix_limits(base).get("Suffix", 0)
        if essence is None or room < 1:
            return None
        build = self.build
        objective = build.objective
        affix = pools.affix(mod, mod["group"], mod["type"], 1, 1, (0.0, 0.0))
        if material != HORROR:  # (the Alloy's roll can't be chosen: the middle, with rows at its two ends)
            affix = dataclasses.replace(affix, lines=tuple(roll(x, AUGMENT_EFFECT_ALLOY_ROLL) for x in mod_lines(mod)))
        plain = ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                           rare_text(slot, base, level, chosen), False, None if ssf else rare_price(slot, chosen),
                           "ssf" if ssf else "estimate (uncalibrated)", base_option.level, rare=True,
                           affixes=tuple(line for a in chosen for line in a.lines))
        plain_filled = self.socketed(slot, plain, deadline, trial=True)
        plain_value = self.adjusted(self.deltas(slot, [plain_filled.raw])[0][0], plain_filled)
        suffixes = [a for a in chosen if a.type == "Suffix"]
        open_rare = list(chosen)
        if len(suffixes) >= room:  # (no free suffix: a lost prefix would leave one suffix too many)
            cuts = [[a for a in chosen if a is not out] for out in suffixes]
            cut_scores = self.deltas(slot, [rare_text(slot, base, level, c) for c in cuts])
            open_rare = cuts[max(range(len(cuts)), key=lambda n: (cut_scores[n][0], -n))]
        trials = [(None, essence, open_rare, False)] if open_rare else []
        # (the Crystallisation Omens name Perfect and Corrupted Essences, so the Alloy route takes none)
        omen = None if material != HORROR else 0.0 if ssf else prices.get(OMEN_SUFFIX)
        if omen is not None and suffixes:
            trials.append(("Suffix", essence + omen, list(chosen), False))
        # (SEARCHC4; the manager's item 4) Serle's Triumph first: its extra suffix slot holds the new line, so a full rare
        # needs no suffix left out. It takes a socket for good, so the pair needs two: a copy that dropped with the extra
        # socket when the base's usual count is one, priced as extra_socket_trial's "natural" route. Whether the Essence
        # treats Serle's slot as open is a reading of the affix rules (UNVERIFIED), said in the route.
        serle_price = 0.0 if ssf else self.runes.price(SERLE, slot)
        usual = socket_count(base, False)
        serle_limit = self.runes.limit(SERLE)
        pair_sockets = max(usual, 2)
        if serle_enabled() and len(suffixes) >= room and serle_price is not None \
                and pair_sockets <= socket_limit(base) - 1 \
                and SERLE not in self.ctx.compiled.filters.forbidden_augments \
                and SERLE in self.runes.candidates(base, False) \
                and not (serle_limit and self.runes_used(slot).get(serle_limit[0], 0) >= serle_limit[1]):
            item = rare_price(slot, chosen) + essence
            premium = 0.0 if ssf or usual >= 2 else \
                max(item * NATURAL_SOCKET_PREMIUM, item + NATURAL_SOCKET_FLAT) - item
            trials.append((None, essence + serle_price + premium, list(chosen), True))
        best = None  # (value, option)
        for side, cost, kept, with_serle in trials:
            held = (SERLE,) if with_serle else ()
            bought = rare_price(slot, kept)
            price = bought + cost
            if price > left + 1e-9 or clock.now() > deadline:
                continue
            losable = [a for a in kept if side is None or a.type == side]
            outcomes = [[a for a in kept if a is not lost] + [affix] for lost in losable]
            texts = [rare_text(slot, base, level, o) for o in outcomes]
            # The runes for the worst outcome: found with the plain rare's runes, then refilled on it
            first = [with_runes(t, [*held, *plain_filled.runes][:pair_sockets if with_serle else None]) for t in texts]
            screened = [s for s, _ in self.deltas(slot, first)]
            at = min(range(len(first)), key=lambda n: (screened[n], n))
            shell = dataclasses.replace(plain, raw=texts[at], price=None if ssf else price, runes=held, bound=held,
                                        sockets=pair_sockets if with_serle else plain.sockets,
                                        affixes=tuple(line for a in outcomes[at] for line in a.lines))
            filled = self.socketed(slot, shell, deadline, trial=True)
            if len(filled.runes) <= len(held):  # (nothing for the line to raise but a rune with no number)
                continue
            with_them = [with_runes(t, list(filled.runes)) for t in texts]
            scored = [(objective.score(bare), bare) for bare in
                      (self.without_registered(t, stats) for t, (_, stats) in zip(with_them, self.deltas(slot, with_them)))]
            dps = [objective.dps(stats) for _, stats in scored]
            worst = min(range(len(scored)), key=lambda n: (scored[n][0], n))
            scale = alloys.mean_scale(dps, worst)
            stats = dict(scored[worst][1])
            stats[alloys.ALLOY_FIELD] = build.alloy_product(slot) * scale
            value = objective.score(stats) - self.lam * (filled.price or 0.0)
            if value <= plain_value + EPSILON or (best is not None and value <= best[0]):
                continue
            typical = alloys.typical(dps)
            lost = lambda n: "; ".join(losable[n].lines)  # noqa: E731
            how = f" with {OMEN_SUFFIX} (a suffix only)" if side else ""
            rolls: tuple[str, ...] = ()
            if material != HORROR:  # (the same outcome at the roll's two ends)
                ends = [dataclasses.replace(affix, lines=tuple(roll(x, r) for x in mod_lines(mod))) for r in (0.0, 1.0)]
                end_texts = [with_runes(rare_text(slot, base, level, [a for a in outcomes[worst] if a is not affix] + [e]),
                                        list(filled.runes)) for e in ends]
                end_dps = [objective.dps(self.without_registered(t, st))
                           for t, (_, st) in zip(end_texts, self.deltas(slot, end_texts))]
                rolls = (f"Row: the Alloy's roll is random; scored at the middle ({affix.lines[0]}). Worst outcome's DPS "
                         f"at the lowest roll {end_dps[0]:,.0f}, at the highest {end_dps[1]:,.0f} (MEDIUM)",)
            report = (f"{material}{how}: removes a random modifier ({len(losable)} outcomes) and adds "
                      f"\"{'; '.join(affix.lines)}\"; the floors read the worst outcome (shown in the build), DPS the mean "
                      f"over all {len(losable)} (x{scale:.3f} of the worst's) (the manager's ruling, 18 Nov)",
                      f"Typical outcome: loses \"{lost(typical)}\" (DPS {dps[typical]:,.0f})",
                      f"Worst case: loses \"{lost(worst)}\" (DPS {dps[worst]:,.0f}; mean {sum(dps) / len(dps):,.0f})",
                      *rolls)
            scaling = "x1.6" if material == HORROR else "raised by the Alloy's 20-30%"
            note = (f"{material}{how}: buy the rare ({bought:.3g} div, the rare price model), use the "
                    f"{'essence' if material == HORROR else 'Alloy'} ({cost:.3g} div with any Omen): every socketed "
                    f"augment's numbers {scaling}, rounded down (R51-8). Socket the runes after it. A +1 or a line with "
                    f"no number gains nothing")
            if with_serle:
                note += (f". {SERLE} goes in first (socket-bound, {serle_price:.3g} div) so its extra suffix slot holds the "
                         f"new line; this needs a {pair_sockets}-socket copy (priced in). Whether the {material} treats "
                         f"that slot as open is UNVERIFIED. Do all this before any corruption")
            best = (value, ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                                      with_runes(texts[worst], list(held)) if with_serle else texts[worst],
                                      False, None if ssf else price,
                                      "ssf" if ssf else f"estimate (craft route: {material})", base_option.level,
                                      rare=True, affixes=tuple(line for a in outcomes[worst] for line in a.lines),
                                      alloy=material, alloy_scale=scale, alloy_report=report,
                                      augment="essence" if material == HORROR else "alloy", runes=held, bound=held,
                                      sockets=pair_sockets if with_serle else 0, craft_route=(note,)))
        if best is None:
            return None
        option = best[1]
        if not hasattr(build, "alloy_raws") or build.alloy_raws is None:
            build.alloy_raws = {}
        build.alloy_raws[alloys.alloy_key(option.raw)] = option.alloy_scale
        return option

    def astrid_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict, chosen: list,
                     current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCHC4, POE2_SEARCH_ASTRID=1) The rare with Astrid's Creativity in a socket and two Alloy lines. Each Alloy
        removes a random modifier, and the second may remove the first's line (the text says "a random modifier"; LOW,
        no source settles it), so every sequence of the two removals is an outcome. By the Alloys' ruling (the manager,
        18 Nov): DPS at the mean over the sequences, the floors at the worst (the item shown). Each line needs a free
        slot of its own side, so a full side starts from the rare with its least useful modifiers left out. Then the
        socket takes the build's best ordinary rune in Astrid's place (SEARCHC5; AUDIT38 F2: Astrid's isn't socket-bound,
        SoulCores IsSocketBound false, poe2db "can be replaced by other Augment items", and 8 listings hold both crafted
        lines with another augment socketed; before, the route kept Astrid's there, a LOW guess that cost the rune).
        Kept only when it beats the plain rare with its best ordinary rune there, after prices. Priced as the rare + the
        rune + both Alloys + the rune that replaces it."""
        if clock.now() > deadline or socket_count(base, False) < 1 or not chosen \
                or ASTRID in self.ctx.compiled.filters.forbidden_augments:
            return None
        ssf = self.ctx.ssf
        rune_price = 0.0 if ssf else self.runes.price(ASTRID, slot)
        used = self.runes_used(slot)
        limit = self.runes.limit(ASTRID)
        names = self.runes.candidates(base, False)
        if rune_price is None or ASTRID not in names or (limit and used.get(limit[0], 0) >= limit[1]):
            return None
        groups = held_keys(chosen)
        rows = [(name, pools.affix(mod, mod["group"], mod["type"], 1, 1, (0.0, 0.0)), 0.0 if ssf else self.ctx.alloy_prices[name])
                for name, mod in alloys.rows_for(base, level, self.alloy_mods)
                if mod["type"] in limits and exclusion_group(mod["group"]) not in groups
                and (ssf or name in self.ctx.alloy_prices)]
        if len(rows) < 2:
            return None
        # (each line screened alone, an item the game can hold: chosen + a line can be one modifier over the limit)
        screen = self.deltas(slot, [rare_text(slot, base, level, [r[1]], runes=[ASTRID]) for r in rows])
        ranked = [r for _, _, r in sorted(((s, -n, r) for n, ((s, _), r) in enumerate(zip(screen, rows))),
                                          key=lambda x: x[:2], reverse=True)][:ASTRID_KEEP]
        plain = current - self.lam * rare_price(slot, chosen)
        others = [n for n in names if n != ASTRID and self.runes.price(n, slot) is not None
                  and not ((lim := self.runes.limit(n)) and used.get(lim[0], 0) >= lim[1])
                  and rare_price(slot, chosen) + self.runes.price(n, slot) <= left + 1e-9]
        swap: list[str] = []  # (the rune that replaces Astrid's: the best ordinary one on the plain rare)
        # (POBA3F sweep; 1.0.0 line 1423: "The Astrid's Creativity Rune is now Socket-Bound", items10.RUNE_FLAGS_10) in
        # 1.0 it can't be replaced: it stays in the socket and no rune takes its place (0.5: replaced, AUDIT38 F2)
        bound = ASTRID in self.runes.socket_bound
        if others:  # (the plain rare with its best rune: the item to beat, 0.5 or 1.0)
            socketed = self.deltas(slot, [rare_text(slot, base, level, chosen, runes=[n]) for n in others])
            values = [s - self.lam * (rare_price(slot, chosen) + self.runes.price(n, slot)) for (s, _), n in zip(socketed, others)]
            at = max(range(len(others)), key=lambda n: (values[n], -n))
            swap = [] if bound else [others[at]]
            plain = max(plain, values[at])
        swap_price = self.runes.total(swap, slot) if not ssf else 0.0  # (UI6: per copy, A67-104)
        build, objective = self.build, self.build.objective
        best = None  # (value, price, kept, first, second, worst outcome, scale, dps, the sequences' outcomes)
        for i, (name_a, first, cost_a) in enumerate(ranked):
            for name_b, second, cost_b in ranked[i + 1:]:
                if second.group in first.keys or clock.now() > deadline:  # (ITEMS18, A67-336: by game family)
                    continue
                kept = list(chosen)
                for side in {first.type, second.type}:
                    extra = sum(1 for a in (first, second) if a.type == side)
                    while sum(1 for a in kept if a.type == side) + extra > limits[side]:
                        cuts = [[a for a in kept if a is not out] for out in kept if out.type == side]
                        if not cuts:
                            break
                        cut_scores = self.deltas(slot, [rare_text(slot, base, level, c, runes=[ASTRID]) for c in cuts])
                        kept = cuts[max(range(len(cuts)), key=lambda n: (cut_scores[n][0], -n))]
                if len(kept) < 2 or any(sum(1 for a in kept if a.type == s)
                                        + sum(1 for a in (first, second) if a.type == s) > limits[s] for s in limits):
                    continue
                price = rare_price(slot, kept) + rune_price + cost_a + cost_b + swap_price
                if price > left + 1e-9:
                    continue
                sequences = []  # one outcome per (first removal, second removal): the second may take the first's line
                for lost in kept:
                    after = [a for a in kept if a is not lost] + [first]
                    sequences += [[a for a in after if a is not gone] + [second] for gone in after]
                unique: dict[tuple, list] = {}
                for outcome in sequences:
                    unique.setdefault(tuple(sorted(a.id for a in outcome)), outcome)
                keys = list(unique)
                texts = [rare_text(slot, base, level, unique[k], runes=[ASTRID] if bound else swap) for k in keys]
                read = [self.without_registered(t, st) for t, (_, st) in zip(texts, self.deltas(slot, texts))]
                scores = [objective.score(st) for st in read]
                each = {k: objective.dps(st) for k, st in zip(keys, read)}
                dps = [each[tuple(sorted(a.id for a in o))] for o in sequences]
                at = min(range(len(keys)), key=lambda n: (scores[n], n))
                worst_dps = each[keys[at]]
                mean = sum(dps) / len(dps)
                scale = mean / worst_dps if worst_dps > 0 else 1.0
                stats = dict(read[at])
                stats[alloys.ALLOY_FIELD] = build.alloy_product(slot) * scale
                value = objective.score(stats) - self.lam * price
                if value > plain + EPSILON and (best is None or value > best[0]):
                    best = (value, price, kept, (name_a, first), (name_b, second), unique[keys[at]], scale, worst_dps, mean,
                            len(sequences))
        if best is None:
            return None
        _, price, kept, (name_a, first), (name_b, second), worst, scale, worst_dps, mean, count = best
        raw = rare_text(slot, base, level, worst, runes=[ASTRID] if bound else swap)
        report = (f"{ASTRID} with {name_a} and {name_b}: each removes a random modifier ({count} sequences; the second may "
                  f"remove the first's line, LOW); the floors read the worst outcome (shown in the build), DPS the mean "
                  f"(x{scale:.3f} of the worst's) (the manager's ruling, 18 Nov)",
                  f"Worst outcome DPS {worst_dps:,.0f}; mean {mean:,.0f}",)
        in_place = (f"{ASTRID} stays in the socket (socket-bound in 1.0, 1.0.0 line 1423)" if bound else
                    f"then socket {swap[0]} in its place ({swap_price:.3g} div; {ASTRID} isn't socket-bound: it is "
                    f"replaced, and both crafted lines stay, as on 8 listed items, AUDIT38 F2)" if swap else
                    f"then replace it with any augment (nothing here scores; {ASTRID} isn't socket-bound, AUDIT38 F2)")
        note = (f"{ASTRID}: buy the rare ({rare_price(slot, kept):.3g} div, the rare price model), socket {ASTRID} "
                f"({rune_price:.3g} div), use {name_a} (\"{'; '.join(first.lines)}\") and {name_b} "
                f"(\"{'; '.join(second.lines)}\"), {in_place}. That the rune allows two Alloy lines reads the 0.5.0 notes, "
                f"which call Alloy lines crafted (MEDIUM); the order and odds of the removals are LOW. Not on a Corrupted or "
                f"Sanctified item (0.5.4)")
        option = ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"), raw, False,
                            None if ssf else price, "ssf" if ssf else f"estimate (craft route: {ASTRID})", base_option.level,
                            rare=True, affixes=tuple(line for a in worst for line in a.lines), runes=tuple([ASTRID] if bound else swap), bound=(ASTRID,) if bound else (),
                            alloy=ASTRID, alloy_scale=scale, alloy_report=report, augment="alloy", craft_route=(note,))
        if getattr(build, "alloy_raws", None) is None:
            build.alloy_raws = {}
        build.alloy_raws[alloys.alloy_key(raw)] = scale
        return option

    ALLOY_KEEP = 2  # Alloy candidates (by a what-if with no modifier lost) whose outcomes are all scored

    @property
    def alloy_mods(self) -> dict[str, dict]:
        if getattr(self, "_alloy_mods", None) is None:
            self._alloy_mods = {m["id"]: m for m in self.ctx.data.mods.get("Item", []) if m["id"] in alloys.ALLOYS}
        return self._alloy_mods

    def alloy_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                    chosen: list, current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCH29) The rare with an Alloy, if it beats the plain rare `chosen` (score `current`) after prices. An Alloy
        removes a random modifier, so the rare it goes on (`kept`: `chosen`, or `chosen` less one modifier of the Alloy
        mod's own type when that type is full, so whichever is lost it fits) has len(kept) outcomes: kept - one + the
        Alloy mod. THE MANAGER'S RULING (18 Nov 20:25): DPS at the mean over the outcomes, the floors at the worst. So the
        item equipped is the worst outcome (the lowest full score) and its alloy_scale is the mean DPS / its DPS
        (alloys.ALLOY_FIELD). Price: the plain rare's (kept) + the Alloy's (no price: no offer; self-found: no price)."""
        return self.augment_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline,
                                  alloys.rows_for(base, level, self.alloy_mods), self.ctx.alloy_prices, "alloy")

    @property
    def essence_mods(self) -> dict[str, dict]:
        if getattr(self, "_essence_mods", None) is None:
            self._essence_mods = {m["id"]: m for m in self.ctx.data.mods.get("Item", []) if m["id"] in essences.essence_map()}
        return self._essence_mods

    def essence_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                      chosen: list, current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCHB1, G1) The rare with a Perfect Essence (builder/search/essences.py): the Alloys' trial and ruling, as a
        Perfect Essence too removes a random modifier and adds a guaranteed one (the 0.3.0 notes)."""
        return self.augment_trial(slot, base, base_option, level, pools, limits, chosen, current, left, deadline,
                                  essences.rows_for(base, level, self.essence_mods), self.ctx.essence_prices, "essence")

    def without_registered(self, raw: str, stats: dict) -> dict:
        """An item what-if's stats with the DPS factor state.item_deltas gave the item for being a registered augmented
        item (build.alloy_raws, or an equipped item with an augment, by alloy_keys' text) taken back out: the other
        slots' product stays. The same lookup item_deltas makes."""
        build = self.build
        raws = {**(getattr(build, "alloy_raws", None) or {}),
                **{alloys.alloy_key(o.raw): o.alloy_scale for o in (getattr(build, "equipped", None) or {}).values()
                   if getattr(o, "alloy", "")}}
        factor = raws.get(alloys.alloy_key(raw or ""), 1.0)
        if factor == 1.0 or not factor or alloys.ALLOY_FIELD not in stats:
            return stats
        return {**stats, alloys.ALLOY_FIELD: stats[alloys.ALLOY_FIELD] / factor}

    def augment_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                      chosen: list, current: float, left: float, deadline: float, rows: list, prices: dict,
                      kind: str) -> ItemOption | None:
        """An augment that removes a random modifier and adds a guaranteed one (an Alloy or a Perfect Essence: `kind`),
        tried on the plain rare `chosen` as alloy_trial says; `rows` are (its name, its PoB mod row), `prices` its
        divine prices by name."""
        if not rows or clock.now() > deadline:
            return None
        build, ssf = self.build, self.ctx.ssf
        objective = build.objective
        plain = current - self.lam * rare_price(slot, chosen)
        groups = held_keys(chosen)
        trials = []  # (alloy, its Affix, kept, price, the side an Omen limits the loss to (None: any modifier))
        for alloy, mod in rows:
            cost = None if ssf else prices.get(alloy)
            if (cost is None and not ssf) or exclusion_group(mod["group"]) in groups or mod["type"] not in limits:
                continue
            affix = pools.affix(mod, mod["group"], mod["type"], 1, 1, (0.0, 0.0))
            if sum(1 for a in chosen if a.type == mod["type"]) < limits[mod["type"]]:
                kepts = [list(chosen)]
            else:  # (a full side: a rare made with that slot open, one of its modifiers left out)
                kepts = [[a for a in chosen if a is not out] for out in chosen if out.type == mod["type"]]
            for kept in kepts:
                if not kept:
                    continue
                price = rare_price(slot, kept) + (cost or 0.0)
                if price <= left + 1e-9:
                    trials.append((alloy, affix, kept, price, None))
                # (R43-7) Omen of Sinistral / Dextral Crystallisation: the essence removes a prefix only / a suffix only
                # (game ids OmenOnPerfectEssencePrefix / ...Suffix); each side with a modifier to lose, the Omen priced.
                # (ITEMS1) Alloys too: 1.0.0 line 1412, "Omen of Sinistral Crystallisation and Omen of Dextral
                # Crystallisation now state that they also work with Alloys, this is purely a descriptive change" (so
                # 0.5 as well: both rules). The Omens' prices are in the essence feed (essences.payload_prices)
                omen_prices = prices if kind == "essence" else (getattr(self.ctx, "essence_prices", None) or {})
                for side, omen in essences.OMENS.items():
                    omen_cost = None if ssf else omen_prices.get(omen)
                    if (omen_cost is None and not ssf) or not any(a.type == side for a in kept):
                        continue
                    if price + (omen_cost or 0.0) <= left + 1e-9:
                        trials.append((alloy, affix, kept, price + (omen_cost or 0.0), side))
        if not trials:
            return None
        screened = self.deltas(slot, [rare_text(slot, base, level, kept + [affix]) for _, affix, kept, _, _ in trials])
        # (ties go to the cheaper trial: an Omen that changes nothing never wins on a tie)
        ranked = sorted(((s - self.lam * t[3], -t[3], -i) for i, ((s, _), t) in enumerate(zip(screened, trials))),
                        reverse=True)
        best = None  # (value, option)
        for upper, _, i in ranked[:self.ALLOY_KEEP]:
            i = -i
            if upper <= plain + EPSILON or clock.now() > deadline:
                break  # (losing a modifier never scores above keeping it: the screen is an upper bound, MEDIUM)
            alloy, affix, kept, price, side = trials[i]
            losable = [a for a in kept if side is None or a.type == side]
            outcomes = [[a for a in kept if a is not lost] + [affix] for lost in losable]
            texts = [rare_text(slot, base, level, o) for o in outcomes]
            # (SEARCHB1) an outcome whose text is an augmented item already registered (a rare rebuilt with the same
            # augment: build.alloy_raws, or the slot's equipped one) gets that item's DPS factor in its what-if
            # (state.item_deltas), which inflated the mean (an OVERCOUNT; POE2T6212: 128 DPS read for a 103 DPS
            # outcome): each outcome is read without it
            scored = [(objective.score(bare), bare) for bare in
                      (self.without_registered(text, stats) for text, (_, stats) in zip(texts, self.deltas(slot, texts)))]
            dps = [objective.dps(stats) for _, stats in scored]
            worst = min(range(len(scored)), key=lambda n: (scored[n][0], n))
            scale = alloys.mean_scale(dps, worst)
            stats = dict(scored[worst][1])
            stats[alloys.ALLOY_FIELD] = build.alloy_product(slot) * scale
            value = objective.score(stats) - self.lam * price
            if value > plain + EPSILON and (best is None or value > best[0]):
                typical = alloys.typical(dps)
                lost = lambda n: "; ".join(losable[n].lines)
                omen = f" with {essences.OMENS[side]} (a {side.lower()} only)" if side else ""
                report = (f"{alloy}{omen}: removes a random modifier ({len(losable)} outcomes) and adds "
                          f"\"{'; '.join(affix.lines)}\"; the floors read the worst outcome (shown in the build), DPS the "
                          f"mean over all {len(losable)} (x{scale:.3f} of the worst's) (the manager's ruling, 18 Nov)",
                          f"Typical outcome: loses \"{lost(typical)}\" (DPS {dps[typical]:,.0f})",
                          f"Worst case: loses \"{lost(worst)}\" (DPS {dps[worst]:,.0f}; mean {sum(dps) / len(dps):,.0f})")
                text = rare_text(slot, base, level, outcomes[worst])
                option = ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"), text, False,
                                    None if ssf else price,
                                    "ssf" if ssf else "estimate (uncalibrated) + " + ("Alloy" if kind == "alloy" else "Essence"),
                                    base_option.level, rare=True, affixes=tuple(l for a in outcomes[worst] for l in a.lines),
                                    alloy=alloy, alloy_scale=scale, alloy_report=report, augment=kind)
                best = (value, option)
        if best is None:
            return None
        option = best[1]
        if not hasattr(build, "alloy_raws") or build.alloy_raws is None:
            build.alloy_raws = {}
        build.alloy_raws[alloys.alloy_key(option.raw)] = option.alloy_scale
        return option

    INFLUENCE_KEEP = 2  # influence affixes (by a screen what-if) fully tried each round (SEARCH30; a search budget)

    @property
    def influence_tags(self) -> dict[str, str]:
        if getattr(self, "_influence_tags", None) is None:
            self._influence_tags = influence.rune_tags(self.ctx.data.runes)
        return self._influence_tags

    def runes_used(self, slot: str) -> dict[str, int]:
        """Per-character augment limits taken by the other equipped items: limit group -> count."""
        used: dict[str, int] = {}
        for other_slot, other in self.build.equipped.items():
            if other_slot != slot and other is not None:
                for name in other.runes:
                    if limit := self.runes.limit(name):
                        used[limit[0]] = used.get(limit[0], 0) + 1
        return used

    def influence_price(self, slot: str, affixes: list, rune: str, rune_price: float | None, prices: dict[str, float]
                        ) -> tuple[float | None, list[str], str]:
        """A rare with these affixes and an influence rune: (price, steps, how): the deterministic craft route, the trade
        samples a cross-check row (influence.price; SEARCH31, the user 19 Nov ~22:12)."""
        ordinary = [a for a in affixes if not a.influence]
        return influence.price(rune, rare_price(slot, ordinary), rare_price(slot, affixes), rune_price, prices, affixes)

    def influence_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                        chosen: list, current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCH30) The rare with an influence rune socketed first and the affixes its tag lets roll, if it beats the
        plain rare `chosen` (score `current`) after prices, the plain rare given its best rune in the socket the
        influence rune takes (both fill any other sockets alike later). Each round screens every influence affix the
        rare can still take (added, as if there were room), then tries the best INFLUENCE_KEEP added where its kind has
        room or in place of each modifier of its kind, priced by the craft route (influence.py); greedy while it gains."""
        if clock.now() > deadline or socket_count(base, False) < 1:
            return None
        tags = self.influence_tags
        used = self.runes_used(slot)
        runes = [n for n in self.runes.candidates(base, False) if n in tags
                 and not ((limit := self.runes.limit(n)) and used.get(limit[0], 0) >= limit[1])]
        if not runes:
            return None
        ssf = self.ctx.ssf
        prices = {m: 0.0 for m in influence.MATERIALS} if ssf else self.ctx.influence_prices
        plain = current - self.lam * rare_price(slot, chosen)
        best = None  # (value, rune, affixes, price, steps)
        for rune in runes:
            tag = tags[rune]
            wide = [a for a in pools.pool(base["name"], (tag,)) if a.influence == tag]
            rune_price = self.runes.price(rune, slot)
            if not wide or rune_price is None:
                continue
            picked, value, priced = list(chosen), None, None
            while clock.now() < deadline:
                groups = held_keys(picked)
                fresh = [c for a in wide if a.group not in groups for c in pools.choices(a, picked)[:1]]
                if not fresh:
                    break
                floor = self.deltas(slot, [rare_text(slot, base, level, picked, runes=[rune])])[0][0]
                screen = self.deltas(slot, [rare_text(slot, base, level, picked + [a], runes=[rune]) for a in fresh])
                top = [a for s, a in sorted(((s, a) for (s, _), a in zip(screen, fresh)), key=lambda x: -x[0])
                       if s > floor + EPSILON][:self.INFLUENCE_KEEP]
                trials = []  # (affixes, price, steps, how)
                for a in top:
                    for c in pools.choices(a, picked):
                        if sum(1 for x in picked if x.type == c.type) < limits.get(c.type, 0):
                            variants = [picked + [c]]
                        else:
                            variants = [[x for x in picked if x is not out] + [c] for out in picked if out.type == c.type]
                        for v in variants:
                            price, steps, how = self.influence_price(slot, v, rune, rune_price, prices)
                            if price is not None and price <= left + 1e-9:
                                trials.append((v, price, steps, how))
                if not trials:
                    break
                scored = self.deltas(slot, [rare_text(slot, base, level, v, runes=[rune]) for v, *_ in trials])
                gain, i = max(((s - self.lam * t[1], i) for i, ((s, _), t) in enumerate(zip(scored, trials))),
                              key=lambda x: x[0])
                if gain <= (plain if value is None else value) + EPSILON:
                    break
                picked, value, priced = trials[i][0], gain, trials[i][1:]
            if value is not None and (best is None or value > best[0]):
                best = (value, rune, picked, *priced)
        if best is None:
            return None
        value, rune, picked, price, steps, how = best
        # The plain rare with its best ordinary rune in that socket (the influence rune takes it for good)
        others = [n for n in self.runes.candidates(base, False) if n not in tags and self.runes.price(n, slot) is not None
                  and not ((limit := self.runes.limit(n)) and used.get(limit[0], 0) >= limit[1])
                  and rare_price(slot, chosen) + self.runes.price(n, slot) <= left + 1e-9]
        if others and clock.now() < deadline:
            socketed = self.deltas(slot, [rare_text(slot, base, level, chosen, runes=[n]) for n in others])
            plain = max([plain] + [s - self.lam * (rare_price(slot, chosen) + self.runes.price(n, slot))
                                   for (s, _), n in zip(socketed, others)])
        if value <= plain + EPSILON:
            return None
        names = [a for a in picked if a.influence]
        note = (f"{rune} socketed first (socket-bound) lets {len(names)} influence modifier{'s' if len(names) != 1 else ''}"
                f" roll; priced by the user's Chaos-spam route (the landed mod kept safe by Omens of Whittling / Erasure,"
                f" or fractured where nothing protects it: R35-17; LOW odds)")
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          rare_text(slot, base, level, picked, runes=[rune]), False, None if ssf else price,
                          "ssf" if ssf else f"estimate ({how})", base_option.level,
                          rare=True, affixes=tuple(line for a in picked for line in a.lines), runes=(rune,),
                          bound=(rune,), craft_route=(note, *steps))

    DESECRATED_KEEP = 3  # Desecrated affixes (by a screen what-if) fully tried (SEARCH30; a search budget)

    def desecrated_pools(self, route: str = "bone") -> AffixPools:
        pools = self.__dict__.setdefault("_desecrated_pools", {})
        if route not in pools:
            pools[route] = AffixPools(self.ctx, "Desecrated", route)
        return pools[route]

    def desecration_counts(self, base: dict, pools, affix, kept: list, route: str) -> tuple[int, int, int]:
        """The reveal's draw (desecrated.routes, RESEARCH34 R33-20) for `affix` on a rare holding `kept`: (its lord's rows,
        every row the bone gives, the ordinary rows) on its side. The side's ordinary rows (equal weights: 1 / side_odds
        of any of its affixes; groups already on the item are still counted, the lower reading) + the Desecrated rows the
        bone can give whose group the item doesn't hold (an Altered Collarbone: its Breach rows and the lord rows, R33-22)."""
        ordinary = {}
        for a in pools.pool(base["name"]):
            if a.side_odds > 0:
                ordinary[a.type] = round(1 / a.side_odds)
        held = held_keys(kept)  # (ITEMS18: the rows the reveal can offer: none sharing a held family)
        drawn = self.desecrated_pools(route).pool(base["name"])
        if route == "breach":
            drawn = drawn + self.desecrated_pools("bone").pool(base["name"])
        side = [a for a in drawn if a.type == affix.type and a.group not in held]
        return (sum(1 for a in side if a.desecrated == affix.desecrated) if route == "bone" else 0, len(side),
                ordinary.get(affix.type, 0))

    def desecrated_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, pools, limits: dict,
                         chosen: list, current: float, left: float, deadline: float) -> ItemOption | None:
        """(SEARCH30) The rare with one Desecrated affix, added where its side has room or in place of each modifier of
        its side, if it beats the plain rare `chosen` (score `current`) after the craft route's price (desecrated.py).
        Each switched-on route ("bone": a lord row; "breach": an Altered Collarbone's Breach row on jewellery, SEARCH31)
        screens its affixes added; its best DESECRATED_KEEP get every placement; the best of all wins."""
        kind = desecrated.family(base["type"])
        if kind is None or clock.now() > deadline:
            return None
        routes = [r for r, on in (("bone", desecrated.enabled()), ("breach", desecrated.breach_enabled())) if on]
        groups = held_keys(chosen)
        ssf = self.ctx.ssf
        prices = self.ctx.desecration_prices if not ssf else {m: 0.0 for m in desecrated.MATERIALS}

        def counts(affix, kept, route) -> tuple[int, int, int]:
            return self.desecration_counts(base, pools, affix, kept, route)

        plain = current - self.lam * rare_price(slot, chosen)
        trials = []  # (affixes, the Desecrated affix, price, steps)
        for route in routes:
            fresh = [a for a in self.desecrated_pools(route).pool(base["name"]) if a.group not in groups and a.type in limits]
            if not fresh or clock.now() > deadline:
                continue
            screen = self.deltas(slot, [rare_text(slot, base, level, chosen + [a]) for a in fresh])
            top = [a for s, a in sorted(((s, a) for (s, _), a in zip(screen, fresh)), key=lambda x: -x[0])
                   if s > current + EPSILON][:self.DESECRATED_KEEP]
            for a in top:
                for c in self.desecrated_pools(route).choices(a, chosen):
                    if sum(1 for x in chosen if x.type == c.type) < limits[c.type]:
                        variants = [list(chosen)]
                    else:
                        variants = [[x for x in chosen if x is not out] for out in chosen if out.type == c.type]
                    for kept in variants:
                        market = rare_price(slot, kept)
                        price, steps = desecrated.craft_price(base["type"], market, c, *counts(c, kept, route), prices,
                                                              route)
                        if price is not None and price <= left + 1e-9:
                            trials.append((kept + [c], c, price, steps))
        if not trials or clock.now() > deadline:
            return None
        scored = self.deltas(slot, [rare_text(slot, base, level, t[0]) for t in trials])
        value, i = max(((s - self.lam * t[2], i) for i, ((s, _), t) in enumerate(zip(scored, trials))), key=lambda x: x[0])
        if value <= plain + EPSILON:
            return None
        affixes, affix, price, steps = trials[i]
        note = (f"one Desecrated modifier ({affix.desecrated}, {affix.type}); priced by the cheapest repeat-until-hit craft "
                f"route (MEDIUM with a lord Omen, LOW without: desecrated.py)")
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          rare_text(slot, base, level, affixes), False, None if ssf else price,
                          "ssf" if ssf else "estimate (craft route: Desecration)", base_option.level, rare=True,
                          affixes=tuple(line for a in affixes for line in a.lines), craft_route=(note, *steps))

    BLOODFORGED_KEEP = 3  # Bloodforged rows (by a screen what-if) fully tried (ITEMS22; a search budget)

    def bloodforged_trial(self, slot: str, base: dict, base_option: ItemOption, level: int, limits: dict,
                          chosen: list, current: float, deadline: float, held: dict | None = None) -> ItemOption | None:
        """(ITEMS22) The rare with one Bloodforged suffix (bloodforged.py: a Bloodvial's Bloodmark in place of a suffix,
        Reforged), in place of each suffix or where the suffixes have room, if it beats the plain rare `chosen` (score
        `current`). Only without a budget cap or in SSF (the caller): no Bloodvial / Reforge price exists, so the item is
        priced at the plain rare's market price, a lower bound, labelled "price unknown". `held` (U270): the item must carry this
        row, so the best rare with it comes back whatever it scores (and with a budget too: the request named its skill)."""
        level = level if held is None else max(level, bloodforged.LEVEL)  # (a held suffix's item is one that can carry it)
        rows = bloodforged.pool(rares.pool_tags(base), level)
        vial = bloodforged.vial(base["type"], desecrated.family(base["type"]))
        if not rows or vial is None or "Suffix" not in limits or (held is None and clock.now() > deadline):
            return None
        if held is None:
            fresh = [self.suffix_affix(r) for r in rows if bloodforged.lines(r)]
            if not fresh:
                return None
            screen = self.deltas(slot, [rare_text(slot, base, level, chosen + [a]) for a in fresh])
            top = [a for s, a in sorted(((s, a) for (s, _), a in zip(screen, fresh)), key=lambda x: -x[0])
                   if s > current + EPSILON][:self.BLOODFORGED_KEEP]
        else:
            top = [self.suffix_affix(held)]
            chosen = [x for x in chosen if x.group != top[0].group]
        trials = []
        for a in top:
            if sum(1 for x in chosen if x.type == "Suffix") < limits["Suffix"]:
                variants = [list(chosen)]
            else:
                variants = [[x for x in chosen if x is not out] for out in chosen if out.type == "Suffix"]
            trials += [kept + [a] for kept in variants if a.group not in held_keys(kept)]
        if not trials or (held is None and clock.now() > deadline):
            return None
        scored = self.deltas(slot, [rare_text(slot, base, level, t) for t in trials])
        value, i = max(((s, i) for i, (s, _) in enumerate(scored)), key=lambda x: x[0])
        if held is None and value <= current + EPSILON:
            return None
        return self.bloodforged_option(slot, base, base_option, level, trials[i], len(rows))

    def bloodforged_option(self, slot: str, base: dict, base_option: ItemOption, level: int, affixes: list, count: int) -> ItemOption:
        """The rare whose last affix is its Bloodforged suffix, one of the `count` its base can roll, with its price and route."""
        affix, vial = affixes[-1], bloodforged.vial(base["type"], desecrated.family(base["type"]))
        ssf = self.ctx.ssf
        stand_in = (f"; \"Grants Skill: Level {bloodforged.GRANT_LEVEL} ...\" is a stand-in so PoB builds the skill (the "
                    f"game gives no level; assumed {bloodforged.GRANT_LEVEL})" if any(
                        line.startswith("Grants Skill: Level") for line in affix.lines) else "")
        note = (f"one Bloodforged suffix ({affix.lines[0]}): a {vial} Bloodmarks a suffix, then Reforging turns it into one "
                f"of this base's {count} Bloodforged suffixes at random (fractured, one per item); a miss can't be "
                f"marked again, so 1 in {count} rares hits{stand_in}{bloodforged.unscored_note(affix.lines)}")
        steps = (f"buy or craft the rare without this suffix (its other affixes as listed), {count} copies on average",
                 f"apply a {vial} on a suffix, then Reforge the item; repeat on a fresh rare until it rolls this one")
        return ItemOption(f"Rare {base['type']}", base["name"], base["type"], base.get("subType"),
                          rare_text(slot, base, level, affixes), False, None if ssf else rare_price(slot, affixes[:-1]),
                          "ssf" if ssf else f"price unknown (the plain rare's market price only: {count} tries of "
                          f"the rare + a {vial} + the Reforge aren't priced; Bloodforged craft)", base_option.level,
                          rare=True, affixes=tuple(line for a in affixes for line in a.lines), craft_route=(note, *steps))

    def socketed(self, slot: str, option: ItemOption, deadline: float, trial: bool = False) -> ItemOption:
        """The option with its sockets filled by the runes that score best (its socket-bound runes stay: SEARCH30).
        Its socket count: the option's own (`sockets`, an extra-socket route's) or the base's. With
        POE2_SEARCH_EXTRA_SOCKETS=1, then the extra-socket routes are tried (extra_socket_trial; `trial` is that call)."""
        build = self.build
        given = option  # (returned as it came when there's no time or nothing to fill)
        if only_fillers(option):  # (SEARCHC1) filled again from scratch: the build may want a scoring rune there now
            cost = self.runes.total([n for n, _ in option.filler_runes], slot, option.bound)  # (UI6: per copy, A67-104)
            option = dataclasses.replace(option, raw=with_runes(option.raw, list(option.bound)), runes=option.bound,
                                         filler_runes=(), price=None if option.price is None else option.price - cost)
        base = self.ctx.bases_by_name.get(option.base)
        count = option.sockets or (socket_count(base, option.unique, unique_text(self.ctx, option)) if base else 0)
        bound = list(option.bound) + [r for r in option.runes if r in self.kept_runes and r not in option.bound]
        if count <= len(bound) or clock.now() > deadline:
            return given
        raw = with_runes(option.raw, bound)
        left = max(0.0, self.left_for(slot) - (option.price or 0.0))  # (A67-590: the dear item itself takes free runes)
        names = [n for n in self.runes.candidates(base, option.unique, option.raw)
                 if (self.runes.price(n, slot) or 0.0) <= left]
        if not names:
            return given
        his = getattr(self, "_squire_slot", None) == slot  # (SQUIRE2: his item, scored on him, limits by his own items)
        what_if = self.deltas if his else lambda slot, raws: build.item_deltas([{"slot": slot, "raw": r} for r in raws])
        scored = what_if(slot, [with_runes(raw, bound + [n]) for n in names])
        top = [n for _, n in sorted(zip((s for s, _ in scored), names), key=lambda x: -x[0])[:RUNE_KEEP]]
        chosen: list[str] = list(bound)
        current = what_if(slot, [raw])[0][0]
        used: dict[str, int] = {}  # per-character augment limits, across every other item
        scored_used: dict[str, int] = {}  # (SEARCHC1) the same without other items' fillers: a scoring pick may take
        # the limit a filler holds elsewhere (Gear.put then evicts that filler: the manager's ruling, 23 Nov 05:00)
        for other_slot, other in (build.squire_gear if his else build.equipped).items():
            if other_slot != slot:
                fillers = [n for n, _ in other.filler_runes]
                for name in other.runes:
                    if limit := self.runes.limit(name):
                        used[limit[0]] = used.get(limit[0], 0) + 1
                        if name in fillers:
                            fillers.remove(name)
                        else:
                            scored_used[limit[0]] = scored_used.get(limit[0], 0) + 1

        def within(counts: dict[str, int], name: str) -> bool:
            limit = self.runes.limit(name)
            if not limit:
                return True
            taken = counts.get(limit[0], 0) + sum(1 for n in chosen if (self.runes.limit(n) or ("",))[0] == limit[0])
            return taken < limit[1]

        def within_limit(name: str) -> bool:  # (a scoring pick)
            return within(scored_used, name)

        def filler_within_limit(name: str) -> bool:  # (a filler: every augment in the build counts)
            return within(used, name)

        top = [n for n in top if within_limit(n)]
        for _ in range(count - len(bound)):
            spend = self.runes.total(chosen[len(bound):], slot, chosen[:len(bound)])  # (UI6: per copy, A67-104)
            options = [n for n in top if spend + (self.runes.price(n, slot, chosen) or 0.0) <= left + 1e-9 and within_limit(n)]
            if not options:
                break
            scored = what_if(slot, [with_runes(raw, chosen + [n]) for n in options])
            best_value, best = max(((s - self.lam * (self.runes.price(n, slot, chosen) or 0.0), n)
                                    for (s, _), n in zip(scored, options)), key=lambda x: x[0])
            if best_value <= current + EPSILON:
                break
            chosen.append(best)
            current = best_value + self.lam * (self.runes.price(best, slot, chosen[:-1]) or 0.0)
        fillers: list[tuple[str, str]] = []
        if len(chosen) < count and fill_sockets_enabled() and not his:  # (SEARCHC1: never an empty socket; to `chosen`)
            fillers = self.fill_sockets(slot, base, raw, chosen, len(bound), count, current, left, names,
                                        filler_within_limit, deadline)
        if len(chosen) == len(bound):
            filled = option
        else:
            price = option.price if option.price is None else                 option.price + self.runes.total(chosen[len(bound):], slot, chosen[:len(bound)])
            filled = dataclasses.replace(option, raw=with_runes(raw, chosen), runes=tuple(chosen), price=price,
                                         filler_runes=tuple(fillers))
        if not trial and not option.sockets and extra_sockets_enabled() and not his:
            return self.extra_socket_trial(slot, filled, base, count, deadline)
        return filled

    # (SEARCHC1; THE USER 23 Nov ~01:15: "it's usually within a budget to go for gear with more sockets, which is a great
    # way to free up resistance on other pieces or add quality of life runes (reduced curse duration, item rarity, cost
    # efficiency, the 'emergent' augments, etc.)"; a delivered build with an empty rune socket is a defect) the classes a
    # socket no rune scored for is filled from, first match first, as SEARCHB5's affix fill (Gear.UTILITY_CLASSES):
    # movement speed (the default 25% floor), defence (the build's maximum hit taken), resistances, then quality of life
    # in the user's order. Each read from the candidate's what-if stats where PoB has the stat, else its own lines.
    FILL_QOL = (
        ("quality of life: curses and debuffs on you", re.compile(r"(?:Curses?|Debuffs?)\b.*\bon you\b", re.I)),
        ("quality of life: item rarity", re.compile(r"Rarity of Items", re.I)),
        ("quality of life: cost efficiency", re.compile(r"(?:Cost|Reservation) Efficiency", re.I)),
        ("quality of life: flask and charm sustain", re.compile(r"\b(?:Flasks?|Charms?)\b", re.I)),
    )
    # Never a filler (RESEARCH50 R50-2, HIGH: game SoulCores.Limit / SoulCoreLimits, PoB limitId): an Ancient Augment
    # (16 of them, the 4 Emergent Runes among them: ONE per character in total, "You may not have more than one Augment
    # of this type socketed at a time", so a filler would take the slot a scoring one elsewhere needs) and a Legacy rune
    # (one per character, made from a unique with Aldur's Legacy, not on the exchange)
    FILL_SKIP_GROUPS = frozenset({"AncientAugment", "AldursLegacyLimit1"})
    # (the manager's ruling, 23 Nov 05:00: the user named "the emergent augments" as quality-of-life ideas) the exception: a
    # filler MAY be ONE Emergent rune when the build holds no other Ancient Augment anywhere (fill_sockets' limit check
    # counts every augment, fillers included), never two; a scoring pick elsewhere still takes the slot (socketed ignores
    # other items' fillers for scoring picks, and Gear.put evicts the filler). The last quality-of-life class but one
    FILL_ANCIENT_OK = frozenset({"Emergent Instinct", "Emergent Possibility", "Emergent Protection", "Emergent Vigour"})
    FILL_MOVEMENT = re.compile(r"^\d+% increased Movement Speed$")
    FILL_HIT_TYPES = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
    FILL_RESISTS = ("FireResist", "ColdResist", "LightningResist", "ChaosResist")

    def fill_sockets(self, slot: str, base: dict, raw: str, chosen: list[str], bound: int, count: int, current: float,
                     left: float, names: list[str], within_limit: Callable[[str], bool],
                     deadline: float) -> list[tuple[str, str]]:
        """Augments for the sockets the scoring fill left empty, one socket at a time, appended to `chosen` (which
        `within_limit` reads, so the per-character limits hold); returns [(name, why)]. Every affordable candidate within
        its limit is scored on the item (one what-if call a socket); only those that don't lower the score qualify (a
        rune with a drawback the build feels stays out). Of those, the first class that has any (_fill_pick): movement
        speed, defence, resistance, then quality of life. None qualifies (nothing affordable, or every one lowers the
        score): the socket stays empty (the item's runes are fewer than its sockets)."""
        from builder.ledger.items import rune_lines

        build = self.build
        fillers: list[tuple[str, str]] = []
        names = [n for n in names if ((self.runes.limit(n) or ("",))[0] not in self.FILL_SKIP_GROUPS
                                      or n in self.FILL_ANCIENT_OK)
                 # (SEARCHC2) never a socket-bound augment: it can't be swapped ("the player's choice; swap it freely"
                 # would be false) and its effect is a craft step (a shard's anoint, an influence rune's affixes), not QoL
                 and n not in getattr(self.runes, "socket_bound", frozenset())]
        lines = {n: rune_lines([n], base) for n in names}
        before = build.item_deltas([{"slot": slot, "raw": with_runes(raw, chosen)}])[0][1]
        while len(chosen) < count and clock.now() <= deadline:
            spend = self.runes.total(chosen[bound:], slot, chosen[:bound])  # (UI6: per copy, A67-104)
            options = [n for n in names if within_limit(n) and spend + (self.runes.price(n, slot, chosen) or 0.0) <= left + 1e-9]
            if not options:
                break
            scored = build.item_deltas([{"slot": slot, "raw": with_runes(raw, chosen + [n])} for n in options])
            fit = [(stats, n) for (s, stats), n in zip(scored, options) if s >= current - EPSILON]
            pick = self._fill_pick(fit, before, lines)
            if pick is None:
                break
            chosen.append(pick[0])
            fillers.append(pick)
            before = next(stats for stats, n in fit if n == pick[0])
        if len(chosen) < count and clock.now() > deadline:  # (SEARCHD1 hook: the item keeps the runes it has)
            unfinished.note(self, "runes", slot, len(chosen), count, "sockets filled",
                            "time ran out before its empty rune sockets were tried")
        else:
            unfinished.done(self, "runes", slot)
        return fillers

    def extra_socket_trial(self, slot: str, filled: ItemOption, base: dict | None, count: int,
                           deadline: float) -> ItemOption:
        """(SEARCHC1, POE2_SEARCH_EXTRA_SOCKETS=1) the item with more sockets than an Artificer's Orb gives, if its runes
        pay for the route (RESEARCH50 R50-1, HIGH: PoB's socketLimit is the corrupted maximum; uncorrupted drops reach
        socketLimit - 1, patch 0.3.0 "a very low chance of generating with 3 Sockets in high tier Maps", trade 10,000+
        such rares; rares.socket_count gives socketLimit - 2):
        - "natural": socketLimit - 1, a copy that dropped with the extra socket, priced at the higher of the item x
          NATURAL_SOCKET_PREMIUM and the item + NATURAL_SOCKET_FLAT (R51-5, LOW-MEDIUM);
        - "corrupted": socketLimit, that copy Vaal-corrupted for the socket: (the copy + a Vaal Orb) / CORRUPT_SOCKET_CHANCE
          (MEDIUM-LOW odds; the upper bound, no resale of a miss). The item is Corrupted after: no rune NOT_IN_SEALED can
          go in (RuneCatalog.candidates reads the line). Its bound runes go in BEFORE the Vaal Orb, so one of them may be
          NOT_IN_SEALED (SEARCHC7; before, such an item never got the route: an UNDERCOUNT): 0.5.4 blocks only socketing
          INTO a Corrupted item ("can no longer be socketed into Augment Sockets on Corrupted or Sanctified items"), and
          the user's listing (24 Nov, memory mod-coexistence-rules) is a corrupted staff holding Passion of Aldur;
          legality.check reads the route's order the same way. The route's note says the order.
        Rares and normal items only (a unique's own sockets: own_sockets; its corruption is cultivated.py's); not in SSF
        (nothing is priced) nor for an unpriced item. Each route's sockets are filled from scratch (socketed with the
        route's count) and the route is kept when its score, less lam x its extra price, beats the item as filled."""
        if (base is None or filled.unique or self.ctx.ssf or filled.price is None or clock.now() > deadline
                or not (limit := socket_limit(base)) or count != max(limit - 2, 0) or count < 1):
            return filled  # (MISSING1 U17: `limit` with the base's "+N to maximum Sockets")
        build = self.build
        rune_cost = self.runes.total(filled.runes[len(filled.bound):], slot, filled.runes[:len(filled.bound)])
        item_price = filled.price - rune_cost  # (the item alone, its bound runes in it)
        vaal = (self.ctx.payload.get("cultivation_prices") or {}).get("vaal")
        natural = max(item_price * NATURAL_SOCKET_PREMIUM, item_price + NATURAL_SOCKET_FLAT)
        routes = [("natural", limit - 1, natural,
                   f"buy a copy that dropped with {limit - 1} sockets (one more than an Artificer's Orb "
                   f"gives; priced at the item x{NATURAL_SOCKET_PREMIUM:g} or + {NATURAL_SOCKET_FLAT:g} div, the higher: "
                   f"R51-5's trade pairs, LOW-MEDIUM)")]
        if vaal is not None:
            sealed = [n for n in filled.bound if n in NOT_IN_SEALED]
            routes.append(("corrupted", limit, (natural + vaal) / CORRUPT_SOCKET_CHANCE,
                           f"that {limit - 1}-socket copy corrupted with a Vaal Orb for one more socket "
                           f"(about {CORRUPT_SOCKET_CHANCE:.0%} a try, MEDIUM-LOW; a miss costs the copy: "
                           f"(copy + Vaal Orb) / {CORRUPT_SOCKET_CHANCE:g})"
                           + (f". Socket {', '.join(sealed)} BEFORE the Vaal Orb: it can't go into a Corrupted item "
                              f"(0.5.4)" if sealed else "")))
        best, best_value = filled, self.adjusted(build.item_deltas([{"slot": slot, "raw": filled.raw}])[0][0], filled)
        for route, sockets, price, note in routes:
            if clock.now() > deadline or price > self.left_for(slot) + 1e-9:
                continue
            pre = tuple(filled.bound)
            raw = with_runes(filled.raw, list(pre))
            if route == "corrupted":
                pre, moved_cost, order = self.before_vaal(filled)  # (SEARCHC9: a quality-cap rune first)
                price, note = price + moved_cost, note + order
                if price > self.left_for(slot) + 1e-9:
                    continue
                raw = with_runes(filled.raw, list(pre)).rstrip() + "\nCorrupted"
                if filled.alloy:  # (SEARCHC4) the "Corrupted" line changes the text its DPS factor is registered under
                    if getattr(build, "alloy_raws", None) is None:
                        build.alloy_raws = {}
                    build.alloy_raws[alloys.alloy_key(raw)] = filled.alloy_scale
                    note += f". Use the {filled.alloy} BEFORE the Vaal Orb: a Corrupted item can't be changed"
            bare = dataclasses.replace(filled, raw=raw, runes=pre, bound=pre, filler_runes=(), price=price, sockets=sockets,
                                       craft_route=(*filled.craft_route, f"Sockets ({route}): {note}"))
            trial = self.socketed(slot, bare, deadline, trial=True)
            value = self.adjusted(build.item_deltas([{"slot": slot, "raw": trial.raw}])[0][0], trial)
            if value > best_value + EPSILON:
                best, best_value = trial, value
        return best

    def before_vaal(self, option: ItemOption) -> tuple[tuple[str, ...], float, str]:
        """(SEARCHC9; the manager 28 Nov 07:37) The runes a corrupting route socket BEFORE its Vaal Orb: the item's bound
        runes, plus any of its other runes whose line raises the quality cap (rares.rune_quality_caps: Legacy of Serle's
        Grit), so the copy is filled to that quality with Whetstones while it can still change and keeps it Corrupted
        (a rune socketed before corruption stays: memory mod-coexistence-rules). They stay bound on the Corrupted copy (its
        runes are fixed from then on). Returns (those runes, the moved runes' price, the route's note on the order)."""
        from builder.search.rares import rune_quality_caps

        caps = rune_quality_caps()
        moved = tuple(n for n in option.runes[len(option.bound):] if n in caps and n not in option.bound)
        if not moved:
            return tuple(option.bound), 0.0, ""
        cost = self.runes.total(moved, None, option.bound)  # (UI6: per copy, A67-104)
        cap = max(caps[n] for n in moved)
        return ((*option.bound, *moved), cost,
                f". Socket {', '.join(moved)} and fill the Quality to {cap}% with Whetstones BEFORE the Vaal Orb "
                f"(a Corrupted item's quality can't be changed)")

    def corrupt_enchant_trial(self, slot: str, target: ItemOption | None, deadline: float) -> ItemOption | None:
        """(SEARCHC8, POE2_SEARCH_CORRUPT_ENCHANT=1) The slot's finished rare with a Vaal Orb's corruption enchant, when
        one beats it after the route's price (the gear round's full rounds, last: craft first, corrupt last, R69-7 (c)).
        Every enchant its base can get (rares.corruption_enchants) is scored on the item in one what-if batch, at the
        middle of its range (CORRUPT_ENCHANT_ROLL); the best after its price is then built for real: the item with its
        bound runes, the enchant and "Corrupted", its other sockets filled again (socketed: no rune the game bars from a
        Corrupted item goes in after), kept when it beats the item as it is. Price: (the copy + a Vaal Orb) / its chance a
        try, corrupt_enchant_share / the base's eligible enchants (each equally likely: HIGH), plus the runes; a miss
        costs the copy (no resale counted: the upper bound); or, where the trade job priced the enchant (payload
        "corrupt_enchant_prices", builder/report/enchant_prices.py), buying a copy with it: the item + its premium; the
        cheaper of the two. Rares only (a unique's corruption is cultivated.py's), not a
        flask or charm, not in SSF or for an unpriced item, never on an item already Corrupted or Sanctified (one Vaal
        Orb an item: an extra-socket corrupted copy keeps its socket; which of the two pays more for one item is not
        compared, an open UNDERCOUNT said in SEARCHC8's report). The Architect's Orb's second enchant (50 / 50 or the item
        is destroyed) and the Orbs of Sacrifice's upgrades (they remove an affix) are not offered (R69-7: rows only).
        A trial that found nothing isn't repeated for the same item until the score has moved RETRY_MOVE."""
        from builder.search.gems import RETRY_MOVE
        from builder.search.rares import corruption_enchants, with_enchant

        if (target is None or not target.rare or target.unique or self.ctx.ssf or target.price is None
                or is_flask_slot(slot) or slot in CHARM_SLOTS or clock.now() > deadline or SEALED_LINE.search(target.raw)):
            return target
        base = self.ctx.bases_by_name.get(target.base)
        vaal = (self.ctx.payload.get("cultivation_prices") or {}).get("vaal")
        if base is None or vaal is None:
            return target
        build = self.build
        failed = self.__dict__.setdefault("_enchant_failed", {})
        key = (slot, target.raw)
        if key in failed and abs(build.score - failed[key]) <= RETRY_MOVE:
            return target
        pool = corruption_enchants(self.ctx, base)
        if not pool:
            failed[key] = build.score
            return target
        outcome = corrupt_enchant_share(base)
        share = outcome / len(pool)
        rune_cost = self.runes.total(target.runes[len(target.bound):], slot, target.runes[:len(target.bound)])
        item_price = target.price - rune_cost  # (the item alone, its bound runes in it)
        tries = (item_price + vaal) / share
        # (SEARCHC8; THE USER 28 Nov: trade prices) the trade job's reading (builder/report/enchant_prices.py: enchanted
        # vs plain Corrupted rares of the class, cheapest listings) is shown beside the tries cost as a ROW, NOT used as
        # the price: its first run (28 Nov 01:50) put every premium at 0-1 div because the cheapest listings are junk
        # rares, so "the item + that premium" would price a good rare with the enchant at about the item alone, an
        # OVERCOUNT of how cheap it is. The tries cost stays the price until a package-matched premium exists
        from builder.report.shopping import trade_category

        market = self.ctx.payload.get("corrupt_enchant_prices") or {}
        category = trade_category(base)
        rows = [market.get(f"{category}|{mod['id']}") or {} for mod in pool]
        buys = [None if row.get("premium") is None else item_price + row["premium"] for row in rows]
        prices = [tries for _ in buys]
        if min(prices) + rune_cost > self.left_for(slot) + 1e-9:
            failed[key] = build.score
            return target
        enchants = [[roll(line, CORRUPT_ENCHANT_ROLL) for line in mod_lines(mod)] for mod in pool]
        raws = [with_enchant(target.raw, lines) for lines in enchants]
        if target.alloy:  # (SEARCHC4) the item's DPS factor follows its new text
            if getattr(build, "alloy_raws", None) is None:
                build.alloy_raws = {}
            for raw in raws:
                build.alloy_raws[alloys.alloy_key(raw)] = target.alloy_scale
        scored = self.deltas(slot, [target.raw] + raws)
        current = self.adjusted(scored[0][0], target)
        value, at = max((s - self.lam * (prices[i] + rune_cost), i) for i, (s, _) in enumerate(scored[1:]))
        if value <= current + EPSILON:
            failed[key] = build.score
            return target
        lines, price, buy, row = enchants[at], prices[at], buys[at], rows[at]
        sealed = [n for n in target.bound if n in NOT_IN_SEALED]
        odds = (f"About {outcome:.0%} of Vaal Orbs on a rare give an enchant (LOW-MEDIUM, R69-7 / R70-9) and each of "
                f"this base's {len(pool)} is equally likely (HIGH), so {share:.1%} a try; a miss costs the copy (it can "
                f"wreck the affixes): (copy + Vaal Orb) / {share:.3g} = {tries:.3g} div, the upper bound")
        if buy is None:
            market_note = "no trade price for this enchant (the enchant price job hasn't priced it)"
        else:
            enchanted, plain = row.get("enchanted") or {}, row.get("plain") or {}
            market_note = (f"a row only, not the price: the enchant's trade premium at the cheap end is {row['premium']:.3g} "
                           f"div (median of the 5 cheapest Corrupted rares of the class with it, {enchanted.get('listed')} "
                           f"listed, {enchanted.get('price'):.3g} div, vs without it, {plain.get('listed')} listed, "
                           f"{plain.get('price'):.3g} div: cheapest listings, not package-matched, junk affixes, LOW); a copy with this item's affixes and the "
                           f"enchant may ask far more")
        matched = market.get(f"package|{category}|{pool[at]['id']}") or {}
        if matched.get("premium") is not None:  # (SEARCHC9: the package-matched reading, also a row only)
            e, p = matched.get("enchanted") or {}, matched.get("plain") or {}
            market_note += (f"; package-matched (a row only, not the price): {matched['premium']:.3g} div on rares with "
                            f"{' + '.join(matched.get('package') or [])} (tier {matched.get('tier')} floors), "
                            f"{e.get('listed')} listed with it at {e.get('price'):.3g} div vs {p.get('listed')} without "
                            f"at {p.get('price'):.3g} div (MEDIUM-LOW: one package, cheapest 5)")
        how = "made by Vaal Orb tries"
        note = (f"{CORRUPT_ENCHANT_ROUTE}: {' / '.join(lines)} (rolled at the middle of its range, MEDIUM), priced as "
                f"{how}. Made: a Vaal Orb, the LAST step (every craft, the quality, the anoint and the runes first). "
                f"{odds}. Bought: {market_note}"
                + (f". Socket {', '.join(sealed)} BEFORE the Vaal Orb: it can't go into a Corrupted item (0.5.4)"
                   if sealed else ""))
        pre, moved_cost, order = self.before_vaal(target)  # (SEARCHC9: a quality-cap rune and its Whetstones first)
        price, note = price + moved_cost, note + order
        raw = with_enchant(with_runes(target.raw, list(pre)), lines)
        if target.alloy:
            build.alloy_raws[alloys.alloy_key(raw)] = target.alloy_scale
        bare = dataclasses.replace(target, raw=raw, runes=pre, bound=pre, filler_runes=(), price=price,
                                   craft_route=(*target.craft_route, note))
        trial = self.socketed(slot, bare, deadline, trial=True)
        if self.adjusted(self.deltas(slot, [trial.raw])[0][0], trial) <= current + EPSILON:
            failed[key] = build.score
            return target
        return trial

    def glimpse_enchant_trial(self, slot: str, target: ItemOption | None, deadline: float) -> ItemOption | None:
        """(SEARCHC9, POE2_SEARCH_GLIMPSE_ENCHANT=1) A unique that "Can be modified while Corrupted" (Glimpse of Chaos,
        R70-7) BOUGHT with ONE of its special corruption enchants (rares.special_corruption_enchants), when one beats
        the item as it is by the full score after its price. RESEARCH71 R71-3 (the manager 28 Nov): the Glimpse with
        none is the base case; one with 1-2 is a trade-priced LOW upgrade, never a craft plan, never 8. Each enchant is
        scored in one what-if batch at the middle of its range (CORRUPT_ENCHANT_ROLL); its price is the item + the
        enchant price job's premium for a Glimpse with it (payload "corrupt_enchant_prices", rows "glimpse|<mod>"), or
        the item alone, labelled UNPRICED, where the job hasn't priced it. The note shows the craft alternative's two
        rows, with the enchant and if a Vaal Orb turns the helmet into another (scored as a plain base: the Glimpse
        lost), and our LOW odds assumption with where it came from. One line only (the manager: 1-2 a LOW upgrade; a
        second isn't offered: an open UNDERCOUNT); an item already holding one is left as it is. A trial that found
        nothing isn't repeated until the score has moved RETRY_MOVE."""
        from builder.search.gems import RETRY_MOVE
        from builder.search.rares import special_corruption_enchants, with_enchant, CORRUPT_ENCHANT_TAG

        if (target is None or not target.unique or clock.now() > deadline
                or not MODIFIABLE_WHILE_CORRUPTED.search(target.raw)):
            return target
        pool = special_corruption_enchants(self.ctx)
        if not pool:
            return target
        enchants = [[roll(line, CORRUPT_ENCHANT_ROLL) for line in mod_lines(mod)] for mod in pool]
        held = {line.split(CORRUPT_ENCHANT_TAG, 1)[1].strip() for line in target.raw.splitlines() if CORRUPT_ENCHANT_TAG in line}
        stems = [re.sub(r"[\d.]+", "#", line) for lines in enchants for line in lines]
        if any(re.sub(r"[\d.]+", "#", h) in stems for h in held):
            return target
        build = self.build
        failed = self.__dict__.setdefault("_glimpse_failed", {})
        key = (slot, target.raw)
        if key in failed and abs(build.score - failed[key]) <= RETRY_MOVE:
            return target
        raws = [with_enchant(target.raw, lines) for lines in enchants]
        lost = f"Rarity: Normal\n{target.base}"  # (the transform row: the Glimpse's lines gone, a plain base in their place)
        scored = self.deltas(slot, [target.raw, lost] + raws)
        current = self.adjusted(scored[0][0], target)
        market = self.ctx.payload.get("corrupt_enchant_prices") or {}
        rows = [market.get(f"glimpse|{mod['id']}") or {} for mod in pool]
        premiums = [row.get("premium") for row in rows]
        value, at = max((self.adjusted(s, target) - self.lam * (premiums[i] or 0.0), i)
                        for i, (s, _) in enumerate(scored[2:]))
        if value <= current + EPSILON:
            failed[key] = build.score
            return target
        row, premium = rows[at], premiums[at]
        price = target.price
        if premium is None:
            bought = ("no trade price for it yet (the enchant price job hasn't priced a Glimpse of Chaos with it): "
                      "UNPRICED, the item's own price only, LOW")
        else:
            price = None if target.price is None else target.price + premium
            e, p = row.get("enchanted") or {}, row.get("plain") or {}
            bought = (f"priced at the item + {premium:.3g} div: the trade premium of a Glimpse of Chaos with it (median "
                      f"of the 5 cheapest, {e.get('listed')} listed, {e.get('price'):.3g} div) over one with none of the "
                      f"{len(pool)} ({p.get('listed')} listed, {p.get('price'):.3g} div), LOW")
        base = self.ctx.bases_by_name.get(target.base) or {}
        outcome = corrupt_enchant_share(base)
        share = outcome / len(pool)
        gain, loss = scored[2 + at][0] - scored[0][0], scored[1][0] - scored[0][0]
        note = (f"{GLIMPSE_ENCHANT_ROUTE}: {' / '.join(enchants[at])} (rolled at the middle of its range, MEDIUM). "
                f"BOUGHT, not crafted (RESEARCH71 R71-3): a Glimpse of Chaos that already has it, {bought}. "
                f"Crafting it yourself with another Vaal Orb is NOT a plan: a Vaal Orb on it gives one of its {len(pool)} "
                f"special enchants OR turns it into a random unique / rare helmet keeping at most 2 of them (R71-3, "
                f"MEDIUM); no source gives the odds. The ~{share:.1%} a try shown here is our ASSUMPTION, LOW: "
                f"R70-9's ~{outcome:.0%} of Vaal outcomes being an enchant (maxroll's equal outcomes on rares) x 1 in "
                f"{len(pool)} enchants. Rows for one more Vaal Orb: with the enchant, score {gain:+.4g} vs the Glimpse "
                f"as it is; if it turns into another helmet, the Glimpse is lost: score {loss:+.4g} (scored as a plain "
                f"{target.base}: its lines gone; the new helmet's lines unknown, LOW)")
        return dataclasses.replace(target, raw=raws[at], price=price, craft_route=(*target.craft_route, note))

    def _fill_pick(self, fit: list[tuple[dict, str]], before: dict, lines: dict[str, list[str]]) -> tuple[str, str] | None:
        """(name, why) of the filler to use among `fit` (what-if stats, name), by FILL classes (fill_sockets)."""
        ancient = [n for _, n in fit if n in self.FILL_ANCIENT_OK]  # (only in their own class, next to last)
        fit = [(st, n) for st, n in fit if n not in self.FILL_ANCIENT_OK]
        if not fit and not ancient:
            return None
        price = lambda n: self.runes.price(n) or 0.0  # noqa: E731
        value = lambda stats, key: float(stats.get(key) or 0.0)  # noqa: E731
        if "MovementSpeedMod" in before:
            moving = [(value(st, "MovementSpeedMod"), n) for st, n in fit
                      if value(st, "MovementSpeedMod") > value(before, "MovementSpeedMod") + 1e-9]
        else:
            moving = [(1.0, n) for st, n in fit if any(self.FILL_MOVEMENT.match(l) for l in lines.get(n, []))]
        if moving:
            return max(moving, key=lambda x: (x[0], -price(x[1])))[1], "movement speed"

        def hits(st: dict) -> float:  # the maximum hit taken, summed over the five damage types
            return sum(value(st, f"{t}MaximumHitTaken") for t in self.FILL_HIT_TYPES)

        def pool(st: dict) -> float:
            return value(st, "Life") + value(st, "EnergyShield")
        gains = [(hits(st) - hits(before), pool(st) - pool(before), n) for st, n in fit]
        gains = [g for g in gains if g[0] > 1e-9 or g[1] > 1e-9]
        if gains:  # the cheapest within 10% of the best gain (maximum hit first, else Life + ES)
            at = 0 if max(g[0] for g in gains) > 1e-9 else 1
            best = max(g[at] for g in gains)
            near = [g for g in gains if g[at] >= 0.9 * best]
            return min(near, key=lambda g: (price(g[2]), -g[0], -g[1]))[2], "defence"
        resisting = [(st, n) for st, n in fit if any(value(st, k) > value(before, k) + 1e-9 for k in self.FILL_RESISTS)]
        if resisting:
            best = min(resisting, key=lambda x: (-sum(value(x[0], k) for k in self.FILL_RESISTS), price(x[1])))
            return best[1], "resistance"
        for why, pattern in self.FILL_QOL:
            hit = [n for _, n in fit if any(pattern.search(l) for l in lines.get(n, []))]
            if hit:
                return min(hit, key=price), why
        if ancient:
            return min(ancient, key=price), "quality of life: an Emergent augment (the build's one Ancient Augment)"
        return min((n for _, n in fit), key=price), "quality of life: the cheapest that doesn't lower the score"

    # Anoints ---------------------------------------------------------------------------------

    def anoint_recipes(self) -> dict[str, tuple[int, tuple[str, str, str]]]:
        """Anointable notable name -> (node id, its three emotions). (OLD1, U278 (5)) Two names stand for two notables each in
        the 1.0 tree (Devastation, Strike True): the one with the higher id, which bridge.sharedNotable grants."""
        by_id = anoints.recipes(str(self.ctx.data.tree.get("treeVersion", "")))
        out: dict[str, tuple[int, tuple[str, str, str]]] = {}
        for i, r in by_id.items():
            name = self.ctx.nodes[i]["name"] if i in self.ctx.nodes else None
            if name is not None and name not in anoints.LEFT_OUT and (name not in out or i > out[name][0]):
                out[name] = (i, r)
        return out

    def anoint_cost(self, name: str) -> float:
        """A notable's three emotions in divines (0 when unpriced: SSF, or no price data)."""
        entry = self.anoint_recipes().get(name)
        return (anoints.cost(entry[1], self.ctx.emotion_prices) or 0.0) if entry else 0.0

    def anoint_screen(self) -> list[str]:
        """Every anointable notable the tree hasn't allocated, best first by a node what-if (allocating it without a
        path is what an anoint does) less its price, keeping only gains: once per full round, shared by every
        anointable slot. A notable an equipped item already anoints screens at no gain; anointed() adds the slot's
        own back."""
        if self._anoint_screen is None:
            recipes = self.anoint_recipes()
            allocated = {n["id"] for n in self.build.call("allocatedNodes")["nodes"]}
            banned = self.ctx.compiled.filters.forbidden_passives
            keys = [(name, i) for name, (i, _) in recipes.items() if i not in allocated and name not in banned]
            # An anoint allocates its notable WITHOUT a passive point, but a node what-if counts the added node as
            # allocated (bridge setPointsOver: pointsOver over env.allocNodes), so on a tree with all its points spent
            # every notable read one point over the level's budget, a hard deficit (~ -22.8 on 2b75b's and 2b75e's
            # delivered builds, SPEED4's POE2T7899, SEARCHB10's POE2T8476), and the screen kept nothing. Each what-if
            # keeps the build's own PassivePointsOver ("extra": applied after PoB's stats, Build._scored)
            over = {POINTS_OVER: (self.build.stats or {}).get(POINTS_OVER) or 0}
            scored, keys = anoint_node_deltas(self, keys, over)
            ranked = sorted(((s - self.lam * self.anoint_cost(name), name) for (s, _), (name, _) in zip(scored, keys)),
                            key=lambda x: -x[0])
            self._anoint_screen = [name for value, name in ranked if value > self.build.score + EPSILON]
        return self._anoint_screen

    def anointed(self, slot: str, option: ItemOption, deadline: float) -> ItemOption:
        """The option with the anoints that score best, chosen one at a time (Strugglescream takes 4); its old anoints
        are kept only if still best. Never a notable the tree allocated or another item anoints (a second grant of one
        passive gives nothing: UNVERIFIED for anoints, treated as no gain)."""
        cap = anoints.capacity(option)
        if cap == 0 or clock.now() > deadline or not self.anoint_recipes():
            return option
        build = self.build
        others = {n for s, o in build.equipped.items() if s != slot for n in o.anoints}
        pool = [name for name in option.anoints if name not in others]
        pool += [name for name in self.anoint_screen() if name not in others and name not in pool][:ANOINT_KEEP * cap]
        if not pool:
            return option
        raw = anoints.strip(option.raw)
        bare = option.price if option.price is None else option.price - sum(self.anoint_cost(n) for n in option.anoints)
        left = max(0.0, self.left_for(slot) - (bare or 0.0))  # (A67-590)
        chosen: list[str] = []
        current = build.item_deltas([{"slot": slot, "raw": raw}])[0][0]
        confirm = anoint_confirm_on()

        def version(names: list[str]) -> ItemOption:
            return dataclasses.replace(option, raw=anoints.with_anoints(raw, names), anoints=tuple(names), price=(
                bare if bare is None else bare + sum(self.anoint_cost(n) for n in names)))

        for _ in range(cap):
            spend = sum(self.anoint_cost(n) for n in chosen)
            options = [n for n in pool if n not in chosen and spend + self.anoint_cost(n) <= left + 1e-9]
            if not options or clock.now() > deadline:
                break
            scored = build.item_deltas([{"slot": slot, "raw": anoints.with_anoints(raw, chosen + [n])} for n in options])
            ranked = sorted(((s - self.lam * self.anoint_cost(n), n) for (s, _), n in zip(scored, options)),
                            key=lambda x: -x[0])
            best_value, best = ranked[0]
            if best_value <= current + EPSILON:
                break
            if confirm:
                # (SEARCHB11) the what-if's top few that beat the step's base, each re-scored as a commit
                tries = [n for value, n in ranked if value > current + EPSILON][:ANOINT_CONFIRM_TRIES]
                found = self.confirmed(slot, [version(chosen)] + [version(chosen + [n]) for n in tries])
                base_full, fulls = found[0], found[1:]
                row = {"slot": slot, "chosen": list(chosen), "base": round(base_full, 4),
                       "tried": {n: round(f, 4) for n, f in zip(tries, fulls)},
                       "what_if": {n: round(v, 4) for v, n in ranked[:len(tries)]}, "picked": None}
                self.confirm_rows.append(row)
                gains = [(f, n) for f, n in zip(fulls, tries) if f > base_full + EPSILON]
                if not gains:
                    break
                best = max(gains, key=lambda x: x[0])[1]
                row["picked"] = best
                best_value = dict((n, v) for v, n in ranked)[best]
            chosen.append(best)
            current = best_value + self.lam * self.anoint_cost(best)
        if tuple(chosen) == option.anoints:
            return option
        price = bare if bare is None else bare + sum(self.anoint_cost(n) for n in chosen)
        return dataclasses.replace(option, raw=anoints.with_anoints(raw, chosen), anoints=tuple(chosen), price=price)

    def confirmed(self, slot: str, versions: list[ItemOption]) -> list[float]:
        """(SEARCHB11) Each version of a slot's item scored as a commit scores it (put, settle, and the polish's reweigh
        while it runs: the score our models give the committed build, not a what-if), adjusted for its price; the build
        is put back exactly as it was after (every slot a put changed: put can evict fillers elsewhere, evict_fillers)."""
        build = self.build
        before = dict(build.equipped)
        out = []
        for version in versions:
            self.put(slot, version)
            self.settle()
            if self.reweigh is not None:
                self.reweigh()
            out.append(self.adjusted(build.score, version))
        for other in set(build.equipped) | set(before):
            if build.equipped.get(other) is not before.get(other):
                build.equip(other, before.get(other))
        self.settle()
        if self.reweigh is not None:
            self.reweigh()
        return out

    def shard_trial(self, slot: str, option: ItemOption | None, deadline: float) -> ItemOption | None:
        """A helmet with a Raven-Touched Shard (anoints.SHARD) in a socket, scored with the best anoint it allows.
        Alone the shard's "Raven-Touched" line scores nothing, so socketed() never picks it. It goes into a free
        socket or replaces the last rune chosen (the greedy fill's weakest), and is kept only if shard + anoint +
        their prices beat the helmet as it is. The catalog gives level 60 and its price (RuneCatalog.candidates);
        a Corrupted or Sanctified helmet takes none; one per character (its limit)."""
        if (option is None or option.type != "Helmet" or clock.now() > deadline or anoints.capacity(option) > 0):
            return option
        trial = self.shard_version(slot, option)
        if trial is None or (trial.price is not None and trial.price > self.left_for(slot) + 1e-9):
            return option
        anointed = self.anointed(slot, trial, deadline)
        if not anointed.anoints:
            return option
        (old, _), (new_score, _) = self.deltas(slot, [option.raw, anointed.raw])
        return anointed if self.adjusted(new_score, anointed) > self.adjusted(old, option) + EPSILON else option

    def shard_version(self, slot: str, option: ItemOption) -> ItemOption | None:
        """(SEARCHB8, JEWEL2's ask) The item with a Raven-Touched Shard (anoints.SHARD) in a free socket or in place of its
        last rune (the greedy fill's weakest), priced with the shard's catalog price less the dropped rune's; None when it
        can't take one: it holds one already, it is Corrupted or Sanctified (anoints.SEALED), its base takes no shard
        (RuneCatalog.candidates: helmets, level 60), the character's shard limit is used elsewhere, or the rune it would
        replace is socket-bound (SEARCH30). Shared by shard_trial and Jewels.shard_helmet; the budget is the caller's."""
        if anoints.SHARD in option.runes or anoints.SEALED.search(option.raw):
            return None
        base = self.ctx.bases_by_name.get(option.base)
        count = socket_count(base, option.unique, unique_text(self.ctx, option)) if base else 0
        if count == 0 or anoints.SHARD not in self.runes.candidates(base, option.unique, option.raw):
            return None
        limit = self.runes.limit(anoints.SHARD)
        if limit and sum(1 for s, o in self.build.equipped.items() if s != slot and o is not None
                         for n in o.runes if (self.runes.limit(n) or ("",))[0] == limit[0]) >= limit[1]:
            return None
        runes = list(option.runes)
        dropped = runes[count - 1:] if len(runes) >= count else []
        if any(n in option.bound for n in dropped):  # (SEARCH30: a socket-bound influence rune is never replaced)
            return None
        new = runes[:count - 1] + [anoints.SHARD] if dropped else runes + [anoints.SHARD]
        price = option.price
        if price is not None:
            price += (self.runes.price(anoints.SHARD, slot) or 0.0) - sum(self.runes.price(n, slot) or 0.0 for n in dropped)
        return dataclasses.replace(option, raw=with_runes(option.raw, new), runes=tuple(new), price=price)

    def commit_anoints(self, slot: str, option: ItemOption, deadline: float) -> bool:
        """Re-anoint an item the round doesn't otherwise change (a required unique); kept only if it scores better."""
        anointed = self.anointed(slot, option, deadline)
        if anointed is option:
            return False
        before = self.build.score
        self.put(slot, anointed)
        self.settle()
        if self.adjusted(self.build.score, anointed) < self.adjusted(before, option) - EPSILON and self.build.worse(before):
            self.put(slot, option)
            self.settle()
            return False
        return self.build.score > before + EPSILON

    # Rounds ----------------------------------------------------------------------------------

    def gear_round(self, deadline: float, full: bool = True, only: list[str] | None = None) -> bool:
        """Best affordable item per slot. A full round scores every option, builds a rare and
        fills sockets, and remembers the top few per slot; other rounds rescore only those.
        With `only` (SEARCH37, the narrow gear-first: the slots still empty when a task resumes its pass), the round
        does a full round's work on those slots alone and leaves the round's own state alone: the cut full round's
        resume slot, the source-item trials, the rune / meta / Purity trials after the slots and the lambda update all
        wait for the next full round (on 2b75e seed 1 a whole cut round, ~100 s a task, crowded out supports:
        POE2T7423)."""
        build = self.build
        improved = False
        self.sync_flasks()
        slot_log = os.environ.get(SWITCH_SLOT_LOG)  # (SEARCHB28: the diagnostic slot log)
        sized = empty_gear_sized_on()  # (SEARCHB28: EMPTY_GEAR_SIZED reads each slot's visit seconds)
        visit_seconds = self.__dict__.setdefault("visit_seconds", {}) if sized else None
        # (off: no extra clock read, so the search's own timing calls are exactly as before)
        log_start, log_rows, log_trials = (clock.now() if slot_log else 0.0), [], 0.0
        log_quick = log_trials_gain = 0.0
        log_given = round(deadline - log_start, 2) if slot_log and deadline is not None else None
        slots = list(self.slots)
        ordered = slot_order_on()  # (SEARCHB24: the adaptive slot order and per-slot time slice)
        whole = full and only is None  # (the round-level work: only a full round over every slot)
        if only is not None:
            slots = [s for s in slots if s in only]
        if whole:  # a full round that ran out of time last task goes on from the slot it stopped at
            self._anoint_screen = None
            self.rare_tried.clear()
            # The source-item trials run when a full round starts, not again when a cut round goes on (they ran then),
            # and take at most TRIAL_SHARE of its time: each trial settles the build and may re-route the tree for up
            # to REQUIREMENT_FIT_SECONDS, and on 2b75d they took the whole share, so the slot loop never reached a
            # slot and six slots stayed empty through round 2 (SEARCH21)
            if self.resume is None:
                if os.environ.get(SWITCH_QUICK_FILL, "0") == "1":
                    improved = self.quick_fill(deadline) or improved
                now = clock.now()
                if slot_log:
                    log_quick, trials_from = now - log_start, build.score
                improved = self.assumption_trials(min(deadline, now + TRIAL_SHARE * max(0.0, deadline - now))) or improved
                if slot_log:
                    log_trials, log_trials_gain = clock.now() - now, build.score - trials_from
            if not ordered:
                start = slots.index(self.resume) if self.resume in slots else 0
                slots = slots[start:] + slots[:start]
            self.resume = None
        gains = self.__dict__.setdefault("slot_gains", {})  # (SEARCHB24) slot -> the score its last visit gained
        if ordered:  # (SEARCHB24: POE2_SEARCH_SLOT_ORDER; the skipped slots were marked unmeasured, so no rotation)
            # (SEARCHB25) a slot holding only a plain Normal base counts as empty: the skeleton puts a white weapon in
            # Weapon 1, so "empty first" sent a caster's damage slot LAST, after every empty slot's time slice; its rare
            # was never built and the budget went unspent (POE2T17045 bt9: a Dueling Wand, 3.4 of 60 div spent, x0.51;
            # POE2T17046 bt02: a Dark Staff, 18.8 of 150 div, x0.10)
            slots = adaptive_order(slots, lambda s: placeholder(build.equipped.get(s)) and self.gear_slot(s)
                                   and s not in build.locked_slots and not s.endswith("Swap"), gains)
        if whole:  # (SQUIRE2: his gear first, in the part of the time his share of the damage earns)
            improved = self.squire_gear_round(deadline, first=True) or improved
        swap_deadline = tail_deadline = deadline  # (SEARCHB10: the round-level work's own ends, past the slot loop's)
        round_start, round_end = clock.now(), deadline
        if whole:
            deadline, tail_deadline, swap_deadline = round_split(round_start, deadline)
        loop_deadline = deadline  # (SEARCHB24: the slot loop's own end; `deadline` below is one slot's when ordered)
        # (SEARCHB27: FLASK_RESERVE's note) the other slots' end when the flask / charm slots keep a reserved slice
        # (ITEMS29; SEARCHB34's ask, 18 Dec ~17:30, for coarse_fill.mark_gear_round) the slots this round's loop visited,
        # exactly: the round's own `visited` set itself (filled as the loop goes, so it holds whatever the round reached
        # when it returns or a stop cuts it, inside a slot or under SLOT_ORDER); empty until the loop starts
        self.last_round_visited = set()
        visits = self.__dict__.setdefault("flask_visits", {})  # (SEARCHB27) flask / charm slot -> its last visit's seconds
        open_flasks = [s for s in slots if is_flask_slot(s) and s not in build.locked_slots
                       and build.equipped.get(s) is None
                       and not (s in CHARM_SLOTS and CHARM_SLOTS.index(s) >= self.charges.charm_limit)]
        gear_deadline = reserve_cut(round_start, loop_deadline, open_flasks, visits) if whole else loop_deadline
        flask_started: tuple[str, float] | None = None
        visited: set[str] = set()  # (SEARCHB27: the slots this round's loop worked on, for the round log)
        self.last_round_visited = visited  # (ITEMS29: the same set, for SEARCHB34's coarse pass)
        visit: tuple[str, float] | None = None  # (SEARCHB24) the slot in progress and the score it started at
        slot_mark: tuple[str, float, float] | None = None  # (SEARCHB28: the slot log's slot in progress)
        for at, slot in enumerate(slots):
            if slot_mark is not None:  # (set only with the slot log or EMPTY_GEAR_SIZED)
                spent = clock.now() - slot_mark[1]
                log_rows.append([slot_mark[0], round(spent, 2), round(build.score - slot_mark[2], 4)])
                if visit_seconds is not None:
                    visit_seconds[slot_mark[0]] = round(spent, 2)
                slot_mark = None
            if visit is not None:  # (SEARCHB24) the previous slot's gain, measured when its visit ends
                gains[visit[0]] = max(0.0, build.score - visit[1])
                visit = None
            if flask_started is not None:  # (SEARCHB27) the previous flask / charm slot's visit, for the next reserve
                visits[flask_started[0]] = clock.now() - flask_started[1]
                flask_started = None
            cut_at = loop_deadline if is_flask_slot(slot) else gear_deadline
            deadline = cut_at
            if clock.now() > deadline:
                if slot_log:
                    log_rows.append([slot, "skipped"])
                if ordered:
                    gains.pop(slot, None)  # (SEARCHB24: skipped this round: unmeasured, so it goes first next round)
                if whole and self.resume is None:
                    self.resume = slot
                    # (SEARCHD1 hook: each slot keeps its item; the next whole round starts here)
                    unfinished.note(self, "gear round", f"{slot} and the slots after it", detail=(
                        "the last full gear round ran out of time before these slots; each kept the item it had"
                        + ("; the flask and charm slots still had their reserved time" if gear_deadline < loop_deadline
                           else "")))
                continue
            if ordered:
                deadline = slot_end(clock.now(), cut_at, len(slots) - at)
                visit = (slot, build.score)
            if slot in build.locked_slots:
                if full and (locked := build.equipped.get(slot)) is not None:  # a required unique is still anointed
                    improved = self.commit_anoints(slot, locked, deadline) or improved
                continue
            if slot in CHARM_SLOTS and CHARM_SLOTS.index(slot) >= wildwood10.charm_slots(  # (R10 UNIQ10: Pragmatism's
                    build, self.charges.charm_limit):  # Wildwood charms give bonuses, unused)
                if build.equipped.get(slot) is not None:  # the belt changed: a charm PoB no longer counts
                    self.put(slot, None)
                continue
            visited.add(slot)
            if full:  # (ITEMS30, D98: once a slot, so a visit compares with one weight; not in a partial round, which a jewel
                tier_ladder.weigh(self)  # trial runs between its own before and after: jewels.item_socket_trial)
            if slot_log or sized:
                slot_mark = (slot, clock.now(), build.score)
            if whole and is_flask_slot(slot):
                flask_started = (slot, clock.now())
            options = self.candidates(slot)
            if not full and slot in self.shortlist:
                shortlisted = set(self.shortlist[slot])
                options = [o for o in options if o.name in shortlisted]
            if full or (slot not in self.rares and slot not in self.rare_tried and build.equipped.get(slot) is None
                        and not is_flask_slot(slot) and slot not in CHARM_SLOTS):
                # (a partial round builds one for an empty gear slot no full round has reached yet: it rescored only
                # uniques and plain bases there, and gained 0 in all five round-2 lines of 2b75d, SEARCH21)
                self.rare_tried.add(slot)
                rare = self.build_rare(slot, deadline)
                if rare is not None:
                    self.rares[slot] = rare
            rare = self.rares.get(slot)
            if (rare is not None and rare != build.equipped.get(slot) and (rare.price or 0.0) <= self.left_for(slot) + 1e-9
                    and self.allowed(slot, rare)):
                options.append(rare)
            # (SEARCHB27, AUDIT78 A67-142) no extra flask / charm real trial starts past the slot's own deadline
            saved_limit = getattr(build, "item_trial_deadline", None)
            build.item_trial_deadline = deadline
            try:
                scored = self.deltas(slot, [o.raw for o in options])
            finally:
                build.item_trial_deadline = saved_limit
            current = build.equipped.get(slot)
            current_value = self.adjusted(build.score, current)
            ranked = sorted(((self.adjusted(s, o), o) for (s, _), o in zip(scored, options)), key=lambda x: -x[0])
            if full or slot not in self.shortlist:
                self.shortlist[slot] = [o.name for _, o in ranked[:SHORTLIST] if not o.rare]
            choice = None
            if ranked and ranked[0][0] > current_value + EPSILON:
                choice = ranked[0][1]
            if full:
                # Sockets, on the new choice or on what's there now
                target = choice or current
                if target is not None and (tuple(target.runes) == tuple(target.bound)  # (bound runes: SEARCH30)
                                           or only_fillers(target)):  # (SEARCHC1: fillers are re-chosen every full round)
                    filled = self.socketed(slot, target, deadline)
                    if filled is not target:
                        choice = filled
                target = choice or current
                if target is not None:
                    anointed = self.anointed(slot, target, deadline)
                    if anointed is not target:
                        choice = anointed
                    target = choice or current
                    shard = self.shard_trial(slot, target, deadline)
                    if shard is not target:
                        choice = shard
                    target = choice or current
                    if perfect_flux_enabled() and target is not None and target.unique:  # (SEARCHC8: before corruption)
                        fluxed = self.perfect_flux_trial(slot, target, deadline)
                        if fluxed is not None:
                            choice = fluxed
                    target = choice or current  # CULT: a Vaal Cultivation Orb craft of this unique (cultivated.trial)
                    grown = cultivated.trial(self, slot, target, deadline)
                    if grown is not target:
                        choice = grown
                    target = choice or current  # (ITEMS19: Grip of Kulemak with the pool lines the build wants)
                    pooled = pool_uniques.trial(self, slot, target, deadline)
                    if pooled is not target:
                        choice = pooled
                    target = choice or current
                    if glimpse_enchant_enabled():  # (SEARCHC9: a modifiable-while-Corrupted unique's special enchant)
                        glimpsed = self.glimpse_enchant_trial(slot, target, deadline)
                        if glimpsed is not target:
                            choice = glimpsed
                    target = choice or current
                    if corrupt_enchant_enabled():  # (SEARCHC8: a rare's corruption enchant, the last step)
                        enchanted = self.corrupt_enchant_trial(slot, target, deadline)
                        if enchanted is not target:
                            choice = enchanted
            if choice is None:
                continue
            before, previous = build.score, current
            self.put(slot, choice)
            self.settle()
            if self.adjusted(build.score, choice) < self.adjusted(before, previous) - EPSILON and build.worse(before):
                self.put(slot, previous)
                self.settle()
                continue
            if item_slot_rules_on() and restricts_slots(choice):  # (SEARCHB25) the slots it disables come off now
                self.enforce_restrictions()
            improved = improved or build.score > before + EPSILON
            if build.score > before + EPSILON and (checkpoint := getattr(self, "checkpoint", None)) is not None:
                checkpoint()  # (SEARCHD1 hook, F1: a hard stop later in the round keeps this slot's kept item)
        if slot_mark is not None:
            spent = clock.now() - slot_mark[1]
            log_rows.append([slot_mark[0], round(spent, 2), round(build.score - slot_mark[2], 4)])
            if visit_seconds is not None:
                visit_seconds[slot_mark[0]] = round(spent, 2)
        if flask_started is not None:  # (SEARCHB27) the last flask / charm slot's visit
            visits[flask_started[0]] = clock.now() - flask_started[1]
        if visit is not None:  # (SEARCHB24) the last slot's gain
            gains[visit[0]] = max(0.0, build.score - visit[1])
        deadline = loop_deadline
        tail_start = clock.now()
        if whole:
            tail_deadline, swap_deadline = tail_ends(round_start, round_end, tail_start, tail_deadline, swap_deadline)
        if whole:
            improved = self.character_rune_round(tail_deadline) or improved
        if whole:
            improved = self.squire_gear_round(tail_deadline) or improved  # (ITEMS22: the Squire's own gloves)
        if whole:
            improved = coins.coin_round(self, tail_deadline) or improved  # (ITEMS24: Prospero's Coins)
        if whole and os.environ.get(SWITCH_RESIST_SWAP, "0") == "1":
            self.resist_swap_rows = self.resist_swap_round(swap_deadline)  # (kept for probes: one row per pair tried)
            improved = any(row["kept"] for row in self.resist_swap_rows) or improved
        if whole and self.fill_granted is not None:
            improved = self.granted_meta_trials(tail_deadline) or improved
        if whole and os.environ.get(SWITCH_PURITY, "0") == "1":
            improved = self.purity_trials(tail_deadline) or improved
        if whole and (log := os.environ.get(SWITCH_ROUND_LOG)):
            round_log(log, {"pid": os.getpid(), "round": round(round_end - round_start, 2),
                            "left": round(tail_deadline - tail_start, 2), "cut": self.resume is not None,
                            "tail": round(clock.now() - tail_start, 2), "runes": bool(getattr(build, "character_runes", None)),
                            "granted": self.fill_granted is not None, "purity": os.environ.get(SWITCH_PURITY, "0") == "1",
                            "share": os.environ.get(SWITCH_ROUND_SHARE, "0") == "1",
                            # (SEARCHB27: the flask reserve's reading) the slot loop's time, the reserve, the empty usable
                            # flask / charm slots, which of them were visited and each one's last visit's seconds
                            "loop": round(loop_deadline - round_start, 2), "reserve": round(loop_deadline - gear_deadline, 2),
                            "open_flasks": open_flasks, "flask_visited": sorted(s for s in visited if is_flask_slot(s)),
                            "flask_visits": {k: round(v, 1) for k, v in visits.items()}})
        if whole:
            self.update_lambda()
            if self.resume is None:  # (SEARCHD1 hook: a whole round that reached every slot)
                unfinished.done(self, "gear round")
        if slot_log:  # (SEARCHB28: the diagnostic slot log; never read by the search)
            loop_span = round(loop_deadline - round_start, 2) if loop_deadline is not None else None
            round_log(slot_log, {"pid": os.getpid(), "wall": round(time.time(), 1), "phase": getattr(build, "phase", None),
                                 "full": full, "only": only, "whole": whole, "given": log_given,
                                 "trials": round(log_trials, 2), "trials_gain": round(log_trials_gain, 4),
                                 "quick_fill": round(log_quick, 2), "loop": loop_span,
                                 "took": round(clock.now() - log_start, 2), "resume_next": self.resume, "slots": log_rows})
        return improved

    # Close the gap (SEARCHB24; POE2_SEARCH_CLOSE_GAP: the note at SWITCH_CLOSE_GAP) ------------------------------

    def close_gap(self, deadline: float, asked: bool = False) -> bool:
        """A build a little short of its request floors: each rare's rebuild with the missing stats forced in, tried for
        real; the try meeting every floor with the best score is kept. True if one was kept. `asked`: whatever the switch
        (U306, gap.close: the finish's own step)."""
        build = self.build
        if not (asked or close_gap_on()) or clock.now() > deadline or not getattr(build, "stats", None):
            return False
        short = shortfall_of(build)
        if not 0.0 < short <= CLOSE_GAP_MAX:
            return False
        rules = gap_rules(build.objective.deficits(build.stats))
        if rules is None:
            return False
        best: tuple[float, str, ItemOption] | None = None
        for slot in self.slots:
            current = build.equipped.get(slot)
            if (clock.now() > deadline or current is None or not current.rare or current.unique
                    or slot in build.locked_slots or not self.gear_slot(slot)):
                continue
            option = self.build_rare(slot, deadline, required=rules if len(rules) > 1 else rules[0])
            if option is None or option == current or not self.allowed(slot, option):
                continue
            self.put(slot, option)
            self.settle()
            if shortfall_of(build) <= 0.0 and (best is None or build.score > best[0]):
                best = (build.score, slot, option)
            self.put(slot, current)
            self.settle()
        if best is None:
            return False
        previous = build.equipped.get(best[1])
        self.put(best[1], best[2])
        self.settle()
        if shortfall_of(build) > 0.0:  # (the settled build disagrees with the try: the old item back)
            self.put(best[1], previous)
            self.settle()
            return False
        return True

    # A quick pick for every empty slot before the deep work (SEARCHB2; the manager's 19:08 item) ----------------

    def quick_fill(self, deadline: float) -> bool:
        """Each empty gear slot gets the best affordable item of its options by one what-if batch (bases and uniques,
        no rare built), if it beats the slot empty. A full round runs the source-item trials first (up to TRIAL_SHARE
        of its time) and the slots after them in order, so on a short round the last slots stayed empty (SEARCH35: 4-6
        on 2b75b: Gloves, Boots, Amulet, Rings, Belt); probe POE2T6242: the trials took 63 s and 122 s of two 240 s
        rounds on a fresh 2b75b search. The deep per-slot work replaces these picks as it reaches them."""
        build = self.build
        improved = False
        for slot in self.slots:
            if (clock.now() > deadline or slot in build.locked_slots or build.equipped.get(slot) is not None
                    or is_flask_slot(slot) or slot in CHARM_SLOTS):
                continue
            options = [o for o in self.candidates(slot) if self.allowed(slot, o)]
            if not options:
                continue
            scored = self.deltas(slot, [o.raw for o in options])
            best_value, best = max(((self.adjusted(s, o), o) for (s, _), o in zip(scored, options)), key=lambda x: x[0])
            if best_value <= build.score + EPSILON:
                continue
            before = build.score
            self.put(slot, best)
            self.settle()
            if build.worse(before):
                self.put(slot, None)
                self.settle()
                continue
            improved = True
        return improved

    # Resistances moved off an offence slot (SEARCHB2, SEARCHB1's G5) --------------------------------

    def resist_swap_round(self, deadline: float, attempts: int = 0) -> list[dict]:
        """A two-slot move one slot's rebuild can't make: with the resistance floors met only just, a rare holding
        resistances (2b75d's and 2b75b's gloves: three each) can't drop one for damage until another slot has the
        spare, and no slot rebuilds for a spare it doesn't need yet. So slot B (a rare, plain or empty gear slot) is
        rebuilt with its own resistance affixes and as many of rare A's as it holds forced in (build_rare's
        `required`, one affix each), then A is rebuilt with only the rest forced, free to take damage instead. Kept only if the score rises and the build is no further from the request (its
        shortfall), else everything goes back. At most `attempts` pairs (RESIST_SWAP_ATTEMPTS when 0): A by its
        resistance count, B in RESIST_RECEIVERS' order. Returns one row per pair tried."""
        build = self.build
        attempts = attempts or RESIST_SWAP_ATTEMPTS
        equipped = build.call("equipped")["slots"]
        gear_slots = [s for s in self.slots if not is_flask_slot(s) and s not in CHARM_SLOTS
                      and s not in build.locked_slots and self.restriction(s) is None]
        holders = sorted(((len(resist_lines(equipped.get(s) or "")), s) for s in gear_slots
                          if is_rare_text(equipped.get(s) or "") and resist_lines(equipped.get(s) or "")),
                         key=lambda x: -x[0])
        receivers = [s for s in gear_slots if not is_unique_text(equipped.get(s) or "") and s != "Weapon 1"]
        # B: the armour slots first, where SEARCHB1's references carry their resistances (G5: boots, shield, helmet)
        receivers.sort(key=lambda s: RESIST_RECEIVERS.index(s) if s in RESIST_RECEIVERS else len(RESIST_RECEIVERS))
        rows: list[dict] = []
        for _, a in holders:
            moving = resist_lines(equipped.get(a) or "")
            for b in receivers:
                if b == a or len(rows) >= attempts or clock.now() > deadline:
                    continue
                own = resist_lines(equipped.get(b) or "")
                # (B's own resistances' groups are taken: A's other kinds go first. POE2T6234: 2b75d's boots hold
                # Lightning, the gloves' first, so "Lightning first" placed nothing there)
                covered = frozenset().union(*own) if own else frozenset()
                moving = sorted(resist_lines(equipped.get(a) or ""), key=lambda k: k <= covered)
                snap, before, short = build.snapshot(), build.score, shortfall_of(build)
                rows.append({"from": a, "to": b, "kept": False})
                # B keeps its own resistances and takes as many of A's as its affixes hold (the most first; a rule
                # build_rare can't place, past the slot's suffixes or with no base rolling it, ends the list there)
                rare_b, moved = None, len(moving)
                while moved > 0 and rare_b is None and clock.now() < deadline:
                    rare_b = self.build_rare(b, deadline, required=[resist_rule(k) for k in own + moving[:moved]])
                    if rare_b is None:
                        moved -= 1
                if rare_b is None:
                    rows[-1]["why"] = "the slot holds none of them beside its own"
                    continue
                rows[-1]["moved"] = [sorted(k) for k in moving[:moved]]
                self.put(b, rare_b)
                self.settle()
                rare_a = self.build_rare(a, deadline, required=[resist_rule(k) for k in moving[moved:]] or None)
                if rare_a is not None:
                    self.put(a, rare_a)
                    self.settle()
                after = shortfall_of(build)
                rows[-1].update(score=round(build.score, 4), before=round(before, 4), shortfall=round(after, 4))
                if build.score > before + EPSILON and after <= short + EPSILON:
                    rows[-1]["kept"] = True
                    self.rares[b] = rare_b
                    if rare_a is not None:
                        self.rares[a] = rare_a
                    break
                build.restore(snap)
        return rows

    # Martial Artist's Runic Meridians (PATCH_CHECK H5-4, an UNDERCOUNT; SEARCH22): "Can tattoo Runes onto your body,
    # gaining additional Rune-only sockets: 1 Helmet socket, 2 Body Armour sockets, 1 Gloves socket, 1 Boots socket"
    # (PoB tree 0_5 node 39552; flag SocketRunesOnCharacter). PoB calculates the runes in its five character rune slots,
    # but nothing chose them, so they stayed empty. Each full round tries every rune PoB lists for a slot (its
    # canSocketInChakraSlots runes of that slot's type or "armour": the game files' SoulCores.CanSocketInMartialArtistSlots,
    # 199 of 313 rows) that the character's level allows, the request doesn't forbid, has a price within the budget and
    # keeps per-character augment limits, and keeps the best that raises the score. Without the passive, a rune left
    # in a slot is taken out (PoB doesn't count it, and it would cost).
    def squire_gear_round(self, deadline: float, first: bool = False) -> bool:
        """(ITEMS22; the manager 16 Dec 23:03; SQUIRE2, U144: his weapon, body armour, helmet, boots, gloves and shield, not
        his gloves alone) The Squire's own gear, chosen on his damage after its price (builder/search/squire_gear.py). Without
        a Squire, his items come off. `first`: before your own slots, for squire_gear.first_share of the time to `deadline`.
        POE2_SEARCH_SQUIRE_GEAR=0 switches it off."""
        build = self.build
        if (not rules10.on() or os.environ.get("POE2_SEARCH_SQUIRE_GEAR", "1") != "1"
                or not hasattr(build, "squire_gear") or clock.now() > deadline):
            return False
        from builder.search import squire_gear

        if first:
            share = squire_gear.first_share(self)
            if share <= 0:
                return False
            now = clock.now()
            deadline = now + share * max(0.0, deadline - now)
        return squire_gear.round_(self, deadline)

    def character_rune_round(self, deadline: float) -> bool:
        build = self.build
        if not hasattr(build, "character_runes"):
            return False
        info = build.call("characterRunes")
        improved = False
        if not info.get("active"):
            for slot in list(build.character_runes):
                build.set_character_rune(slot, "None", None)
            return False
        forbidden = self.ctx.compiled.filters.forbidden_augments
        for entry in info.get("slots") or []:
            if clock.now() > deadline:
                break
            slot, current = entry["slot"], entry.get("rune") or "None"
            current_price = build.character_runes.get(slot, (None, 0.0))[1]
            left = max(0.0, self.ctx.budget - build.spent() + current_price)  # (A67-590)
            used: dict[str, int] = {}  # per-character augment limits, across items and the other rune slots
            for other in build.equipped.values():
                for name in other.runes:
                    if limit := self.runes.limit(name):
                        used[limit[0]] = used.get(limit[0], 0) + 1
            for other_slot, (name, _) in build.character_runes.items():
                if other_slot != slot and (limit := self.runes.limit(name)):
                    used[limit[0]] = used.get(limit[0], 0) + 1
            names = []
            for rune in entry.get("runes") or []:
                name, price = rune["name"], self.runes.price(rune["name"])
                limit = self.runes.limit(name)
                if (name == current or name in forbidden or (rune.get("level") or 0) > self.ctx.level or price is None
                        or price > left + 1e-9 or (limit and used.get(limit[0], 0) >= limit[1])):
                    continue
                # (ITEMS1) 1.0.0 line 1398: Legacy runes no longer go in the Runic Meridian tattoos; 1404 / 1424: the
                # disabled Legacy of Kingsguard and Vision Runes are offered nowhere
                if rares.legacy_rune_10(name) or rares.unobtainable_10(name):
                    continue
                names.append(name)
            if not names:
                continue
            scored = build.character_rune_deltas([{"slot": slot, "rune": n} for n in names])
            current_value = build.score - self.lam * current_price
            best = max(((s - self.lam * (self.runes.price(n) or 0.0), n) for (s, _), n in zip(scored, names)),
                       key=lambda x: (x[0], x[1]))
            if best[0] <= current_value + EPSILON:
                continue
            before = build.score
            build.set_character_rune(slot, best[1], self.runes.price(best[1]))
            self.settle()
            if build.worse(before):
                build.set_character_rune(slot, current, current_price if current != "None" else None)
                self.settle()
                continue
            improved = improved or build.score > before + EPSILON
        return improved

    # The user's answer (14 Nov ~20:03, SEARCH22 item 3: "Fill with cheapest useful"): a slot no item raised the score in
    # stays empty (2b75d's Boots: every boots item scored exactly the empty slot's score once the floors were met, probes
    # POE2T2290-2291), which no player would wear. A last pass puts in each empty gear slot the cheapest item that adds
    # defence or movement speed (FILLER_GAINS), kept only if the score, every floor and the budget are no worse.
    # Flask and charm slots aren't filled (their uptime and charges change other slots' effects: not a free choice).
    FILLER_GAINS = ("EnergyShield", "Armour", "Evasion", "Life", "EffectiveMovementSpeedMod")

    def polish(self, deadline: float, reweigh: Callable[[], None] | None = None) -> list[dict]:
        """The finished build's per-slot polish (POE2_SEARCH_POLISH; finalize's hook): every equipped slot the full gear
        round's slot loop never reached gets what that loop would have given it there: its rune fill (only where its
        sockets hold bound runes or fillers, as the full round), then its anoints (Gear.anointed: the node screen and a
        what-if per kept anoint; a locked unique: commit_anoints). Each change is committed, settled and kept only if
        the score rises (and the build is no worse); prices stay within the request's budget (left_for: no budget,
        no limit). The Amulet first. Returns one row per slot changed: slot, before, after, kept, what."""
        build = self.build
        rows: list[dict] = []
        self._anoint_screen = None  # (the anointable notables screened on the finished build, not a round's old one)
        # (SEARCHB11: Gear.confirmed scores each anoint as the polish's own keep check does; SEARCHB12: the search's own
        # reweigh, which inner.py sets for the gear round (SEARCH45's 4099287d), is put back after, never cleared)
        before = getattr(self, "reweigh", None)
        self.reweigh = reweigh if reweigh is not None else before
        try:
            return Gear._polish(self, deadline, reweigh, build, rows)
        finally:
            self.reweigh = before

    def _polish(self, deadline: float, reweigh: Callable[[], None] | None, build, rows: list[dict]) -> list[dict]:
        order = [s for s in POLISH_FIRST if s in self.slots] + [s for s in self.slots if s not in POLISH_FIRST]
        for slot in order:
            if clock.now() > deadline:
                unfinished.note(self, "gear polish", f"{slot} and the slots after it", detail=(
                    "the finished build's anoint / rune polish ran out of time before these slots"))
                break
            if is_flask_slot(slot) or slot in CHARM_SLOTS:
                continue
            current = build.equipped.get(slot)
            if current is None:
                continue
            before = build.score
            if slot in build.locked_slots:
                if self.commit_anoints(slot, current, deadline):
                    rows.append({"slot": slot, "before": round(before, 4), "after": round(build.score, 4),
                                 "kept": True, "what": "anoints (locked)"})
                continue
            choice, what = None, []
            if tuple(current.runes) == tuple(current.bound) or only_fillers(current):
                filled = self.socketed(slot, current, deadline)
                if filled is not current:
                    choice, what = filled, ["runes"]
            target = choice or current
            anointed = self.anointed(slot, target, deadline)
            if anointed is not target:
                choice, what = anointed, what + ["anoints"]
            if choice is None:
                continue
            self.put(slot, choice)
            self.settle()
            if reweigh is not None:
                reweigh()
            kept = build.score > before + EPSILON
            if not kept:
                self.put(slot, current)
                self.settle()
                if reweigh is not None:
                    reweigh()
            rows.append({"slot": slot, "before": round(before, 4), "after": round(build.score, 4), "kept": kept,
                         "what": "+".join(what), "anoints": list(choice.anoints) if kept else []})
        self.polish_rows = rows
        return rows

    def late_slots(self, flasks: bool = False) -> list[str]:
        """The gear slots a finished build leaves empty or white: none locked, none the build's own lines restrict (a
        Normal-only slot's white item is the rule's: SLOT_RESTRICTIONS). With `flasks` (SEARCHB16; the manager 1 Dec 20:55),
        also each EMPTY flask slot and each empty charm slot the belt allows (CHARM_SLOTS[:charm_limit]): in 164 delivered
        builds since 25 Nov every flask / charm slot was empty but 24 (POE2T10101 / 10102: a plain Mana flask in an empty
        Flask 2 read x1.028 on one 2b75d build)."""
        build = self.build
        gear = [s for s in self.slots if s not in build.locked_slots and not is_flask_slot(s) and s not in CHARM_SLOTS
                and self.restriction(s) is None and ((o := build.equipped.get(s)) is None or is_normal(o))]
        if not flasks:
            # (SEARCHB27: LATE_FLASK_FIRST's note) finalize calls fill_empty without the gate's rescore, so flasks=False
            # there: the cost-cut build's empty Mana flask slot joins anyway with the switch on (POE2T17097 tried none)
            return gear + [s for s in cost_cut_flask_slots(build) if s in self.slots]
        allowed = [*FLASK_SLOTS, *CHARM_SLOTS[:wildwood10.charm_slots(build, self.charges.charm_limit)]]  # (R10 UNIQ10:
        # with Pragmatism's Wildwood Empowerment the build's charm slots, though Pragmatism makes charm_limit 0)
        return gear + [s for s in allowed if s in self.slots and s not in build.locked_slots and build.equipped.get(s) is None]

    def late_order(self, slots: list[str], until: float | None = None) -> list[str]:
        """(SEARCHB16; the manager 1 Dec 19:46: make the shares honest) late_fill's slots, the one most likely to pay first:
        a slot's round can overrun its share (gear_round's rare and its trials don't all stop at the deadline: 0242's Ring
        2 took 62 s of 30 on the probe server, POE2T0292, and the Belt got no try), so the time left goes to the best bets.
        Expected gain (late_screen): the best of the slot's plain bases and uniques AND of each affix alone on its best
        base (what a rare can bring: a plain-base screen alone put 0242's empty Belt ahead of its white Ring 2, the Belt's
        round took 46 s for nothing and the ring, x2.01 on its own, got no try: POE2T10106), minus the build's score now.
        Flask and charm slots always come after every gear slot (their rolled affixes raised no score on 4 builds, a plain
        Mana flask x1.028 on one: POE2T10101 / 10102). On a tie an empty slot before a white, then the slots' own order.
        Only an estimate; the keep test stays late_fill's.
        `until` (SEARCHB28, LATE_SCREEN_CAP): the screen stops once the clock passes it; the slots it didn't screen follow
        the screened ones, empty before white, then in their own order."""
        build = self.build
        gear = [s for s in slots if not is_flask_slot(s)]
        flasks = [s for s in slots if is_flask_slot(s)]  # (after the gear, in their own order: never screened)
        first = [s for s in flasks if s in cost_cut_flask_slots(build)]  # (SEARCHB27: LATE_FLASK_FIRST's note)
        if first:
            flasks = [s for s in flasks if s not in first]
        if len(gear) < 2:
            return first + gear + flasks
        empty = {s for s in gear if build.equipped.get(s) is None}
        gains: dict[str, float] = {}
        capped = until is not None and late_screen_cap_on()
        for slot in sorted(gear, key=lambda s: (s not in empty, gear.index(s))) if capped else gear:
            if capped and clock.now() >= until:
                break
            gains[slot] = self.late_screen(slot) - build.score
        screened = sorted(gains, key=lambda s: (-gains[s], s not in empty, gear.index(s)))
        rest = sorted((s for s in gear if s not in gains), key=lambda s: (s not in empty, gear.index(s)))
        return first + screened + rest + flasks

    def late_screen(self, slot: str) -> float:
        """late_order's estimate for one slot: the best price-adjusted what-if of its plain bases and uniques, and of each
        affix (magic pools for a flask / charm) alone on the best plain base. Two what-if batches; no rare built."""
        build = self.build
        options = [o for o in self.candidates(slot) if self.allowed(slot, o)]
        scored = self.deltas(slot, [o.raw for o in options]) if options else []
        best = max((self.adjusted(s, o) for (s, _), o in zip(scored, options)), default=build.score)
        plain = [(s, o) for (s, _), o in zip(scored, options) if not o.unique and o.base in self.ctx.bases_by_name]
        if plain and self.restriction(slot) is None:
            base = self.ctx.bases_by_name[max(plain, key=lambda x: x[0])[1].base]
            magic = is_flask_slot(slot)
            pools = self.magic_pools.get(base.get("type")) if magic else self.pools
            pool = pools.pool(base["name"]) if pools is not None else []
            text = magic_text if magic else rare_text
            if pool:
                one = self.deltas(slot, [text(slot, base, pools.item_level, [a]) for a in pool])
                best = max(best, max(s for s, _ in one))
        return best

    def late_fill(self, deadline: float, reweigh: Callable[[], None] | None = None,
                  rescore: Callable[[], object] | None = None) -> list[dict]:
        """(FINALIZE5; the manager 11 Dec 23:58 / 00:44: a hard stop at its window that keeps what it found) _late_fill
        under the build's hard stop at `deadline` + LATE_FILL_GRACE: POE2T20729's late fill took 71.3 s with ~38 s left
        (its slots' gear rounds and weighs watch the end only between slots). On the stop, the slot being tried goes back
        as it was (its snapshot), every slot already decided is kept, and the slots not reached are named ("Not
        finished"); self.late_cut says so. POE2_SEARCH_LATE_FILL_HARD=0: no stop (before)."""
        build = self.build
        if not LATE_FILL_HARD or not hasattr(build, "snapshot"):
            return self._late_fill(deadline, reweigh, rescore)
        from builder.search.state import OutOfTime

        self.late_cut, self._late_at = False, None
        start = build.snapshot()
        armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
        end = deadline + LATE_FILL_GRACE
        build.stop_at = end if armed is None else min(armed, end)
        try:
            return self._late_fill(deadline, reweigh, rescore)
        except OutOfTime:
            at = self._late_at  # (slot, its snapshot, the slots from it on) or None: cut before the first slot
            build.restore(at[1] if at else start)
            self.late_cut = True
            for left in (at[2] if at else []):
                unfinished.note(self, "gear", left, detail=(
                    "time ran out before real items were built and scored for this slot on the finished build"))
            return self.late_rows
        finally:
            build.stop_at, build.stopped = armed, stopped

    def _late_fill(self, deadline: float, reweigh: Callable[[], None] | None = None,
                  rescore: Callable[[], object] | None = None) -> list[dict]:
        """(SEARCHB16) Each slot of late_slots gets a full gear round's work on it alone (gear_round's `only` form), then is
        kept only if the exact score rises, the build is no further from the request and the budget holds; else the build
        goes back as it was. Why: gate lines end with slots no gear round reached (2b75b POE2T0242: Ring 2 and Belt empty,
        resume Helmet) or last tried on a much weaker build (POE2T8469 / 8494 / 8495 / 8514: Boots), and the filler pass put
        the cheapest plain base there without building one rare. Returns a row per slot tried (self.late_rows); a slot the
        time didn't reach is noted as not finished.
        THE KEEP TEST'S SCORE (SEARCHB16, the manager 1 Dec 20:55; POE2T10103): put + settle + one weigh_uptimes reads high
        after a commit (2b75d 234220's plain Mana flask x1.0399 there, x0.9890 after one more settle + weigh, x1.0000 by
        the gate's finished pass and by a fresh scoring of the exported code: every part-time effect's OFF reading took
        the models' own drift after the change, x1.0245, SEARCH54's fault (a)). So the build is weighed the same way
        before and after each slot by reweigh, settle, reweigh (the drift gone: x0.9890 there), and a change that passes
        that is kept only when `rescore` (finalize's finished pass to rest: the gate's own scoring) agrees, the build as it
        stood read the same way, once. Empty flask / charm slots are tried only with `rescore` (their part-time effects
        are what the one-weigh reading gets wrong)."""
        build, rows = self.build, []
        self.late_rows = rows

        weighs: list[list] = []  # (SEARCHB28, the slot log: each weigh's first and full readings and their seconds)
        log_weighs = bool(os.environ.get(SWITCH_SLOT_LOG))

        once = late_weigh_once_on()  # (SEARCHB29: LATE_WEIGH_ONCE's note)

        def weigh() -> None:  # (the cheap reading: one more settle and weigh past the drifting first one)
            if reweigh is not None:
                t0 = clock.now() if log_weighs else 0.0
                reweigh()
                if log_weighs:
                    first, t1 = build.score, clock.now()
                if once:
                    if log_weighs:
                        weighs.append([round(first, 6), None, round(t1 - t0, 2), 0.0])
                    return
                self.settle()
                reweigh()
                if log_weighs:
                    weighs.append([round(first, 6), round(build.score, 6), round(t1 - t0, 2), round(clock.now() - t1, 2)])

        def ok(base: tuple[float, float, float]) -> bool:
            return (build.score > base[0] + EPSILON and shortfall_of(build) <= base[1] + 1e-9
                    and build.spent() <= max(self.ctx.budget, base[2]) + 1e-9)

        slot_log = os.environ.get(SWITCH_SLOT_LOG)  # (SEARCHB28: the diagnostic slot log)
        log_start = clock.now() if slot_log else 0.0
        # (the starting score read as each slot's cheap after-score is; FINALIZE3, F41: not when the deadline has
        # already passed, POE2T20721's 85.5 s "late fill" with no slot tried: the loop below only notes the slots.
        # POE2T20722's 94.9 s left after that was late_order's screen of every slot's candidates: skipped too)
        in_time = clock.now() < deadline or os.environ.get("POE2_SEARCH_FINALIZE_HARD", "1") == "0"
        if in_time:
            weigh()
        final = None  # (the gate's reading of the build as it stands, taken once a cheap gain needs it; kept until a keep)
        log_weighed = clock.now() if slot_log else 0.0
        screen_from = clock.now()  # (SEARCHB28, LATE_SCREEN_CAP: the order screen's share of the window left)
        slots = self.late_slots(flasks=rescore is not None)
        slots = (self.late_order(slots, until=screen_from + LATE_SCREEN_SHARE * max(0.0, deadline - screen_from))
                 if in_time else slots)
        if slot_log:  # (SEARCHB28: the late fill's window and what its weigh and its order screen took of it)
            round_log(slot_log, {"pid": os.getpid(), "wall": round(time.time(), 1), "late_fill": True,
                                 "given": round(deadline - log_start, 2), "weigh": round(log_weighed - log_start, 2),
                                 "order": round(clock.now() - log_weighed, 2), "slots": slots})
        for i, slot in enumerate(slots):
            now = clock.now()
            if now >= deadline:
                for left in slots[i:]:
                    unfinished.note(self, "gear", left, detail=(
                        "time ran out before real items were built and scored for this slot on the finished build"))
                break
            was = build.equipped.get(slot)
            snap = build.snapshot()
            self._late_at = (slot, snap, slots[i:])  # (FINALIZE5: where a hard stop puts the build back to)
            cheap = (build.score, shortfall_of(build), build.spent())
            if was is not None:
                # A white item comes off first: gear_round scores its candidates bare against what the slot holds, and
                # socketing only its pick, so a white base holding a chosen rune beat every bare rare (8514's Grand
                # Cuisses with Uromoti's Soul Core: tried in 2.2 s, nothing taken; POE2T0292). Against an empty slot the
                # pick gets its sockets and anoints, then the exact score below decides against the white as it was
                self.put(slot, None)
                self.settle()
            # (its share of the time left: a gear slot shares only with the gear slots left, never the flask / charm slots
            # after it: with 0242's three flask / charm slots counted, Ring 2's share was ~7 s, too short for the rare's
            # affix loop to start, and the slot got nothing, POE2T10108)
            left = [s for s in slots[i:] if is_flask_slot(s) == is_flask_slot(slot)]
            self.gear_round(now + (deadline - now) / len(left), full=True, only=[slot])
            found = build.equipped.get(slot)
            if found is not None or was is not None:
                weigh()
            # (kept: a new item, or the slot left empty where that beats the white: 8469's Grand Cuisses read 10.1851 worn
            # and 10.1993 off, POE2T0296; the filler pass may then put a cheaper item there on its own checks)
            kept = found is not was and ok(cheap)
            checked = None
            if kept and rescore is not None:
                # The cheap reading passed: the gate's own scoring decides, the change against the build as it stood, both
                # read by `rescore` (only now: a finished pass costs ~20-30 s on the probe server, POE2T10104)
                changed = build.snapshot()
                if final is None:
                    build.restore(snap)
                    rescore()
                    final = (build.score, shortfall_of(build), build.spent())
                    snap = build.snapshot()
                    build.restore(changed)
                rescore()
                kept = ok(final)
                checked = round(final[0], 4)
                if kept:
                    final = (build.score, shortfall_of(build), build.spent())
            rows.append({"slot": slot, "was": was.name if was else None, "tried": found.name if found else None,
                         "before": round(cheap[0], 4), "after": round(build.score, 4), "kept": kept,
                         "gate_before": checked, "seconds": round(clock.now() - now, 2)})
            if not kept and (found is not None or was is not None):
                build.restore(snap)
            self._late_at = None  # (FINALIZE5: this slot decided)
        if log_weighs:  # (SEARCHB28: the weighs in order, with the rows' keep decisions, for the cheaper-weigh question)
            round_log(os.environ[SWITCH_SLOT_LOG], {"pid": os.getpid(), "wall": round(time.time(), 1),
                                                    "late_weighs": weighs, "rows": rows})
        return rows

    def fill_empty(self, reweigh: Callable[[], None] | None = None, seconds: float | None = None,
                   rescore: Callable[[], object] | None = None, hard_end: float | None = None) -> list[dict]:
        """The filler pass: returns {slot, name, price, ...} for each slot filled (play_guide's filler rows, filler_rows).
        `reweigh` refreshes the part-time weighing after a put (Search.weigh_uptimes), so the check reads the exact score.
        `seconds`: finalize's own time; with it, late_fill's real tries run first (SEARCHB16), and only the slots no real
        item raised the score in are filled here. `rescore`: the gate's finished scoring, late_fill's keep test (its note).
        `hard_end`: (FINALIZE3, F41) finalize's hard end (a clock time): late_fill and the trials end by it too."""
        from builder.search.objective import number

        build, objective = self.build, self.build.objective
        self.late_rows = []
        self.light_rows = []  # (FINALIZE11: light_gear's rows)
        self.fill_seconds = {}  # (FINALIZE3: each part's seconds, finalize's "fillers" trace row)
        mark = clock.now()
        if seconds and late_fill_on():
            late_end = clock.now() + min(LATE_FILL_SECONDS, LATE_FILL_RATIO * seconds)
            self.late_fill(late_end if hard_end is None else min(late_end, hard_end), reweigh, rescore)
        tried = {row["slot"] for row in self.late_rows}
        self.fill_seconds["late fill"], mark = clock.now() - mark, clock.now()
        if LIGHT_GEAR and seconds is not None:  # (FINALIZE11: the gear round's light form, every slot late_fill left)
            self.light_gear(reweigh, skip=tried)
            if self.light_rows:
                self.fill_seconds["light gear"], mark = clock.now() - mark, clock.now()
        self.trade_rows = []
        if TRADE_DOWN and seconds is not None and self.white_slots():  # (FINALIZE12: fund the whites by trading down)
            self.trade_down(reweigh)
            if self.trade_rows:
                self.fill_seconds["trade down"], mark = clock.now() - mark, clock.now()
        filled = []
        # (FINALIZE2, F41) the scored trials' window; None: unbounded (the switch off, or no finalize seconds given)
        stop = (clock.now() + max(FILLERS_MIN_SECONDS, FILLERS_RATIO * seconds)
                if FILLERS_BOUND and seconds is not None else None)
        if hard_end is not None:  # (FINALIZE3, F41: and by finalize's hard end)
            stop = hard_end if stop is None else min(stop, hard_end)
        self.fillers_cut = []
        for slot in self.slots:
            if build.equipped.get(slot) is not None or slot in build.locked_slots or is_flask_slot(slot):
                continue
            if stop is not None and clock.now() > stop:
                self.fillers_cut.append(slot)  # (bare_fill gives it its best affordable item)
                continue
            options = [o for o in self.candidates(slot) if self.allowed(slot, o)]
            if not options:
                continue
            base_stats, before, spent = dict(build.stats), build.score, build.spent()
            base_dps = objective.dps(base_stats)
            weight = objective._weight(objective.deficits(base_stats))
            useful = []
            for option, (score, stats) in zip(options, self.deltas(slot, [o.raw for o in options])):
                gains = [number(stats.get(f)) - number(base_stats.get(f)) for f in self.FILLER_GAINS]
                # (SEARCHB16: an item that raises the score is no filler: the best of them first, then the cheapest useful.
                # The delivered 2b75b builds' "fillers" raised the score x1.012-1.018 with only the cheapest tried)
                raised = self.adjusted(score, option) - before
                raised = raised if raised > EPSILON else 0.0
                if (score >= before - EPSILON and (raised or any(g > 1e-9 for g in gains))
                        and objective._weight(objective.deficits(stats)) <= weight + 1e-12):
                    useful.append((-raised, option.price or 0.0, -sum(g > 1e-9 for g in gains), option.name, option))
            for *_, option in sorted(useful, key=lambda u: u[:4]):
                if stop is not None and clock.now() > stop:
                    self.fillers_cut.append(slot)
                    break
                self.put(slot, option)
                self.settle()
                if reweigh is not None:
                    reweigh()
                if (build.score >= before - EPSILON and build.spent() <= max(self.ctx.budget, spent) + 1e-9
                        and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12):
                    # (SEARCHC1, on loan: the manager 23 Nov 05:00) its sockets filled too, kept on the same checks
                    socket_end = clock.now() + FILL_EMPTY_SOCKET_SECONDS
                    if stop is not None:  # (FINALIZE2, F41: inside the trials' window; past it the item stays unsocketed)
                        socket_end = min(socket_end, stop)
                    socketed = (self.socketed(slot, option, socket_end)
                                if isinstance(option, ItemOption) and clock.now() < socket_end else option)
                    if socketed is not option:
                        self.put(slot, socketed)
                        self.settle()
                        if reweigh is not None:
                            reweigh()
                        if (build.score >= before - EPSILON and build.spent() <= max(self.ctx.budget, spent) + 1e-9
                                and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12):
                            option = socketed
                        else:
                            self.put(slot, option)
                            self.settle()
                            if reweigh is not None:
                                reweigh()
                    filled.append({"slot": slot, "name": option.name, "price": option.price or 0.0, "tried": slot in tried,
                                   "raised": build.score > before + EPSILON, "dps_without": base_dps,
                                   "dps_with": objective.dps(build.stats)})
                    break
                self.put(slot, None)  # (worse once committed: the next one)
                self.settle()
                if reweigh is not None:
                    reweigh()
        self.fill_seconds["trials"], mark = clock.now() - mark, clock.now()
        if NO_EMPTY_SLOT:  # (FINALIZE3, F41 (b): past the trials' window, a short list)
            filled += self.bare_fill(reweigh, short=stop is not None and clock.now() > stop)
            self.fill_seconds["bare fill"] = clock.now() - mark
        if FLASK_FILL:
            mark = clock.now()
            filled += self.flask_fill(reweigh, stop)
            self.fill_seconds["flask fill" + (" (light)" if getattr(self, "flask_light", False) else "")] = (
                clock.now() - mark)  # (SEARCHB30, A67-195: in the "fillers" row; FINALIZE10: its light form named)
        self.light_flask_rows = []
        if LIGHT_FLASKS and seconds is not None and (whites := self.white_flask_slots()):
            # (FINALIZE12; the manager's ruling (2), 15 Dec 21:40: a white flask or charm is a white item too: a magic
            # one where it scores higher, within budget) after the flask fill, which can put a plain base in
            mark, gear_rows = clock.now(), self.light_rows
            self.light_flask_rows = self.light_gear(reweigh, slots=whites)
            self.light_rows = gear_rows
            self.fill_seconds["light flasks"] = clock.now() - mark
        self.leftover_rows = []
        if SPEND_LEFTOVER and seconds is not None and self.light_slots():  # (FINALIZE12, ruling (6): the money left)
            if stop is not None and clock.now() > stop and self.ctx.budget - self.build.spent() > 1e-6:
                # (FINALIZE12 round 3 (4): an optional polish; it shrinks with the run: past the fillers' window, said)
                unfinished.note(self, "gear", "the money left", detail=(
                    f"{self.ctx.budget - self.build.spent():.2f} divine of the budget is unspent: the run's time for "
                    "the fill ran out before the light items were upgraded with it; a longer run spends it"))
                self.fillers = filled
                return filled
            mark = clock.now()
            self.spend_leftover(reweigh)
            if self.leftover_rows:
                self.fill_seconds["leftover"] = clock.now() - mark
        self.fillers = filled
        return filled

    def light_gear(self, reweigh: Callable[[], None] | None = None, skip: set[str] | frozenset = frozenset(),
                   slots: list[str] | None = None) -> list[dict]:
        """(FINALIZE11, LIGHT_GEAR's note) Each gear slot of late_slots not in `skip` (late_fill decided those) gets one
        rare built in LIGHT_RARE_SECONDS, put on when its what-if scores no lower (price-adjusted) and adds no game-limit
        shortfall, kept when the budget holds after the put; one `reweigh` after the last put. Rows in self.light_rows:
        {slot, was, tried, before, after, kept}. (FINALIZE12, LIGHT_FLASKS) `slots`: these slots instead (the white
        flasks / charms: a magic item each, build_rare's flask form)."""
        build, objective = self.build, self.build.objective
        rows: list[dict] = []
        self.light_rows = rows
        put_any = False
        flasks = slots is not None
        for slot in (slots if flasks else [s for s in self.late_slots() if not is_flask_slot(s) and s not in skip]):
            was = build.equipped.get(slot)
            before, spent = build.score, build.spent()
            hard = hard_count(objective.deficits(build.stats))
            option = self.build_rare(slot, clock.now() + LIGHT_RARE_SECONDS)
            row = {"slot": slot, "was": was.name if was is not None else None, "tried": option.name if option else None,
                   "before": round(before, 4), "after": None, "kept": False}
            rows.append(row)
            if option is None:
                if was is None or is_normal(was):  # (FINALIZE12, the manager's ruling (3): the row says why it stays)
                    left = self.left_for(slot)
                    part = getattr(getattr(self.ctx, "request", None), "focus", None) is not None
                    unfinished.note(self, "gear", slot, detail=(
                        f"no {'magic item' if flasks else 'rare'} could be built within the {left:.2f} divine of the "
                        "budget left for this slot, so it stays " + ("white" if was is not None else "empty") + (
                            "; this one-part run keeps the items outside its part as they are, so only money left "
                            "over can pay for it: a full run (which may rebuild a dearer item cheaper) or a bigger "
                            "budget fills it" if part else "; a bigger budget fills it")))
                continue
            score, stats = self.deltas(slot, [option.raw])[0]
            row["after"] = round(self.adjusted(score, option), 4)
            if self.adjusted(score, option) < before - EPSILON or hard_count(objective.deficits(stats)) > hard:
                continue
            self.put(slot, option)
            self.settle()
            if build.spent() > max(self.ctx.budget, spent) + 1e-9 or hard_count(objective.deficits(build.stats)) > hard:
                self.put(slot, was)
                self.settle()
                continue
            row["kept"], put_any = True, True
            affixes = len(getattr(option, "affixes", None) or ())
            unfinished.note(self, "gear", slot, detail=(
                ("its flask / charm was a white base; it got a light magic one instead" if flasks else
                 "time ran out before a full gear round reached this slot; it got a light rare instead")
                + (f" ({affixes} affixes)" if affixes else "") + f", built in {LIGHT_RARE_SECONDS:.0f} s"
                + ("" if flasks else " with no sockets or anoints")))
        if put_any and reweigh is not None:
            reweigh()
        return rows

    def flask_reserve(self) -> float:
        """(FINALIZE12, FLASK_RESERVE_DIV's note) The money trade_down keeps back: FLASK_RESERVE_DIV for each flask /
        charm slot the belt allows that is empty or holds a white item, none locked."""
        if FLASK_RESERVE_DIV <= 0.0:
            return 0.0
        try:
            empty = [s for s in self.late_slots(flasks=True) if is_flask_slot(s) or s in CHARM_SLOTS]
            whites = self.white_flask_slots()
        except AttributeError:  # (a stand-in without the flask slots' rules)
            return 0.0
        return FLASK_RESERVE_DIV * len(set(empty) | set(whites))

    def light_slots(self) -> list[str]:
        """(FINALIZE12, SPEND_LEFTOVER) The slots whose light item this finalize's fill put on and kept."""
        out = [r["slot"] for r in (getattr(self, "light_rows", None) or []) if r.get("kept")]
        out += [x for r in (getattr(self, "trade_rows", None) or []) if r.get("kept") for x in r.get("filled") or ()]
        out += [r["slot"] for r in (getattr(self, "light_flask_rows", None) or []) if r.get("kept")]
        return [x for x in dict.fromkeys(out) if x not in self.build.locked_slots]

    def spend_leftover(self, reweigh: Callable[[], None] | None = None) -> list[dict]:
        """(FINALIZE12, SPEND_LEFTOVER's note) Upgrade the light items with the money left, the biggest gain per divine
        first. Rows in self.leftover_rows: {slot, was, was_price, to, price, gain, per_divine, kept}."""
        build, objective = self.build, self.build.objective
        rows: list[dict] = []
        self.leftover_rows = rows
        if (not SPEND_LEFTOVER or self.ctx.ssf or not math.isfinite(self.ctx.budget)
                or self.ctx.budget - build.spent() <= 1e-6):
            return rows
        if reweigh is not None:
            reweigh()  # (both sides of each upgrade read on the same weighing: A67-313's rule)
        hard = hard_count(objective.deficits(build.stats))
        offers = []
        for slot in self.light_slots():
            old = build.equipped.get(slot)
            option = self.build_rare(slot, clock.now() + LIGHT_RARE_SECONDS)
            extra = (option.price or 0.0) - ((old.price or 0.0) if old is not None else 0.0) if option else 0.0
            if option is None or extra <= 1e-9:
                continue
            score, stats = self.deltas(slot, [option.raw])[0]
            gain = self.adjusted(score, option) - build.score
            if gain <= EPSILON or hard_count(objective.deficits(stats)) > hard:
                continue
            offers.append((gain / extra, slot, option, old, gain))
        for per_divine, slot, option, old, gain in sorted(offers, key=lambda x: -x[0]):
            row = {"slot": slot, "was": old.name if old else None, "was_price": round((old.price or 0.0) if old else 0.0, 4),
                   "to": option.name, "price": round(option.price or 0.0, 4), "gain": round(gain, 6),
                   "per_divine": round(per_divine, 6), "kept": False}
            rows.append(row)
            if build.spent() - ((old.price or 0.0) if old else 0.0) + (option.price or 0.0) > self.ctx.budget + 1e-9:
                continue  # (an earlier upgrade took the money)
            before, snap = build.score, build.snapshot()
            self.put(slot, option)
            self.settle()
            if reweigh is not None:
                reweigh()
            if (build.score <= before + EPSILON or build.spent() > self.ctx.budget + 1e-9
                    or hard_count(objective.deficits(build.stats)) > hard):
                build.restore(snap)
                continue
            row["kept"] = True
            prev = next((r["detail"] for r in unfinished.rows(self) if r["step"] == "gear" and r["part"] == slot), None)
            upgrade = (f"upgraded with the budget left over ({row['was_price']:.2f} -> {row['price']:.2f} divine, the "
                       "best gain per divine first)")
            unfinished.note(self, "gear", slot, detail=(f"{prev}; then {upgrade}" if prev else
                                                         f"a light item built late, {upgrade}"))
        return rows

    def white_flask_slots(self) -> list[str]:
        """(FINALIZE12, LIGHT_FLASKS) The flask / charm slots holding a white (Normal) item, none locked."""
        build = self.build
        return [s for s in self.slots if (is_flask_slot(s) or s in CHARM_SLOTS) and s not in build.locked_slots
                and (o := build.equipped.get(s)) is not None and is_normal(o)]

    def white_slots(self) -> list[str]:
        """(FINALIZE12) The gear slots (no flask / charm) late_slots still finds white or empty."""
        return [s for s in self.late_slots() if not is_flask_slot(s) and s not in CHARM_SLOTS]

    def trade_donors(self, whites: list[str]) -> list[str]:
        """(FINALIZE12, TRADE_DOWN's note) The priced rares a trade-down may rebuild cheaper, dearest first: not locked,
        not owned, not a unique, not a flask / charm, not a white slot, no slot rule on it; at most TRADE_DOWN_DONORS."""
        build = self.build
        donors = [(s, o) for s, o in build.equipped.items()
                  if o is not None and s not in whites and s not in build.locked_slots and self.gear_slot(s)
                  and o.rare and not o.unique and (o.price or 0.0) > 0.0 and o.confidence != OWNED
                  and self.restriction(s) is None]
        return [s for s, _ in sorted(donors, key=lambda x: (-(x[1].price or 0.0), x[0]))][:TRADE_DOWN_DONORS]

    def trade_down(self, reweigh: Callable[[], None] | None = None) -> list[dict]:
        """(FINALIZE12, TRADE_DOWN's note) Fund rares for the white / empty gear slots by rebuilding a dear rare cheaper.
        Rows in self.trade_rows: {donor, share, was, rebuilt, freed, filled, before, after, kept}."""
        build, objective = self.build, self.build.objective
        rows: list[dict] = []
        self.trade_rows = rows
        if not TRADE_DOWN or self.ctx.ssf or not math.isfinite(self.ctx.budget) or not hasattr(build, "snapshot"):
            return rows
        donors = self.trade_donors(self.white_slots())
        reserve = self.flask_reserve()  # (FINALIZE12 round 3 (3): money kept for the flasks / charms still to fill)
        if donors and reweigh is not None:
            # (FINALIZE12; AUDIT96's NIT A67-313: `before` was read at whatever weighing light_gear left while `after` is
            # read right after reweigh(), so a trade could be kept or refused partly on the reweigh's own move: one
            # reweigh first, so both sides are read on the same weighing; each try's snapshot holds it)
            reweigh()
        for donor in donors:
            for share in TRADE_DOWN_SHARES:
                whites = self.white_slots()
                if not whites:
                    return rows
                old = build.equipped.get(donor)
                snap = build.snapshot()
                before = (build.score, shortfall_of(build), hard_count(objective.deficits(build.stats)))
                row = {"donor": donor, "share": share, "was": old.name, "was_price": round(old.price or 0.0, 4),
                       "rebuilt": None, "freed": 0.0, "filled": [], "before": round(before[0], 4), "after": None,
                       "kept": False}
                rows.append(row)
                self.left_caps = {donor: (old.price or 0.0) * (1.0 - share)}
                try:
                    cheaper = self.build_rare(donor, clock.now() + LIGHT_RARE_SECONDS, base_name=old.base)
                finally:
                    self.left_caps = {}
                if cheaper is None or (cheaper.price or 0.0) >= (old.price or 0.0) - 1e-9:
                    continue
                self.put(donor, cheaper)
                self.settle()
                row["rebuilt"], row["freed"] = cheaper.name, round((old.price or 0.0) - (cheaper.price or 0.0), 4)
                for i, slot in enumerate(whites):
                    self.left_caps = {slot: max(0.0, self.ctx.budget - build.spent() - reserve) / (len(whites) - i)}
                    try:
                        option = self.build_rare(slot, clock.now() + LIGHT_RARE_SECONDS)
                    finally:
                        self.left_caps = {}
                    if option is None:
                        continue
                    score, stats = self.deltas(slot, [option.raw])[0]
                    if (self.adjusted(score, option) < build.score - EPSILON
                            or hard_count(objective.deficits(stats)) > hard_count(objective.deficits(build.stats))):
                        continue
                    self.put(slot, option)
                    self.settle()
                    row["filled"].append(slot)
                if not row["filled"]:
                    build.restore(snap)
                    continue
                if reweigh is not None:
                    reweigh()
                row["after"] = round(build.score, 4)
                kept = (build.score > before[0] + EPSILON and shortfall_of(build) <= before[1] + 1e-9
                        and hard_count(objective.deficits(build.stats)) <= before[2]
                        and build.spent() <= self.ctx.budget + 1e-9)
                if not kept:
                    build.restore(snap)
                    continue
                row["kept"] = True
                for slot in row["filled"]:
                    option = build.equipped.get(slot)
                    affixes = len(getattr(option, "affixes", None) or ())
                    unfinished.note(self, "gear", slot, detail=(
                        f"no money was left for this slot, so {donor}'s rare was rebuilt cheaper ({row['freed']:.2f} "
                        f"divine freed) and this slot got a light rare" + (f" ({affixes} affixes)" if affixes else "")
                        + f", built in {LIGHT_RARE_SECONDS:.0f} s with no sockets or anoints; the whole build scores "
                        "higher this way"))
                unfinished.note(self, "gear", donor, detail=(
                    f"rebuilt cheaper ({old.name} {old.price or 0.0:.2f} -> {cheaper.price or 0.0:.2f} divine, no "
                    f"sockets or anoints) to pay for rares in {', '.join(row['filled'])} (the whole build scores higher)"))
                break
        return rows

    def bare_fill(self, reweigh: Callable[[], None] | None = None, short: bool = False) -> list[dict]:
        """(SEARCH71, NO_EMPTY_SLOT) Each gear slot fill_empty left empty gets the best-scoring item it can afford that
        adds no game-limit shortfall, its score kept or not (a bare base beats an empty slot: the manager's rule, 9 Dec);
        self.empty_left {slot: reason} for a slot nothing fits. `short` (FINALIZE3, F41 (b)): the time ran out, so only
        bare_short_list's candidates are scored (self.bare_short: the slots it was used for)."""
        from builder.search.objective import number

        build, objective = self.build, self.build.objective
        self.empty_left: dict[str, str] = {}
        self.bare_short: list[str] = []
        short = short and os.environ.get("POE2_SEARCH_BARE_SHORT", "1") != "0"
        # (FINALIZE3, F41: POE2T20719's "fillers" took 538 s with the short list, 7 slots x a ~70 s uptime reweigh: past
        # the window the keep test reads only game limits and the budget, which the part-time weighing doesn't move, so
        # the reweigh runs once after the last slot; the finish passes weigh the build again after it)
        weigh, reweigh = reweigh, (None if short else reweigh)
        put_any = False
        out = []
        for slot in self.slots:
            if build.equipped.get(slot) is not None or slot in build.locked_slots or is_flask_slot(slot):
                continue
            if self.restriction(slot) == "empty":
                continue  # (the skeleton keeps it empty: a two-handed weapon's off hand, ...)
            options = [o for o in self.candidates(slot) if self.allowed(slot, o)]
            if not options:
                self.empty_left[slot] = (f"no item for it is within the budget left ({self.left_for(slot):.2f} divine) "
                                         "and allowed by the request")
                continue
            rest: list = []
            if short and len(options) > BARE_SHORT:
                listed = bare_short_list(options)
                rest = [o for o in options if o not in listed]
                options = listed
                self.bare_short.append(slot)
            before, base_stats, spent = build.score, dict(build.stats), build.spent()
            hard = hard_count(objective.deficits(base_stats))

            def rank(options: list) -> list:
                mark = clock.now()
                scored = self.deltas(slot, [o.raw for o in options])
                times = getattr(self, "fill_seconds", None)
                if isinstance(times, dict):  # (FINALIZE3: the what-ifs' share of the step, in finalize's trace)
                    times["bare what-ifs"] = times.get("bare what-ifs", 0.0) + clock.now() - mark
                return sorted(((self.adjusted(score, o), -(o.price or 0.0), o.name, o)
                               for o, (score, stats) in zip(options, scored)
                               if hard_count(objective.deficits(stats)) <= hard), key=lambda r: r[:3], reverse=True)

            ranked = rank(options)
            if not ranked and rest and BARE_SHORT_FALLBACK:
                # (FINALIZE4; AUDIT82 A67-166, BUILDTEST6's bt12, POE2T20615: gloves and boots left EMPTY because every
                # base of the 6-item short list (the highest item levels) needed Str / Dex the build lacked, Str 7,
                # Dex 17, Int 316; the short list is taken before any attribute check) the rest of the slot's list is
                # scored in one more what-if batch before the slot is left empty: partial beats empty.
                # POE2_SEARCH_BARE_SHORT_FALLBACK=0: as before
                options = options + rest
                self.bare_short.remove(slot)
                self.bare_fallback = getattr(self, "bare_fallback", []) + [slot]
                ranked = rank(rest)
            if not ranked:
                self.empty_left[slot] = (f"every one of the {len(options)} items "
                                         + ("of the short list the time left (the highest item levels) "
                                            if slot in self.bare_short else "")
                                         + "it could take adds a game-limit shortfall (an attribute requirement the "
                                         "build can't meet)")
                continue
            option = ranked[0][3]
            self.put(slot, option)
            put_any = True
            self.settle()
            if reweigh is not None:
                reweigh()
            if hard_count(objective.deficits(build.stats)) > hard or build.spent() > max(self.ctx.budget, spent) + 1e-9:
                self.put(slot, None)
                self.settle()
                if reweigh is not None:
                    reweigh()
                self.empty_left[slot] = f"{option.name}, the best item it could take, failed the budget or a game limit"
                continue
            out.append({"slot": slot, "name": option.name, "price": option.price or 0.0, "tried": False,
                        "raised": build.score > before + EPSILON, "dps_without": objective.dps(base_stats),
                        "dps_with": objective.dps(build.stats), "bare": True,
                        **({"short": len(options)} if slot in self.bare_short else {})})
        if short and weigh is not None and put_any:
            mark = clock.now()
            weigh()
            if isinstance(getattr(self, "fill_seconds", None), dict):
                self.fill_seconds["bare reweigh"] = clock.now() - mark
        return out

    def flask_fill(self, reweigh: Callable[[], None] | None = None, stop: float | None = None) -> list[dict]:
        """(SEARCHB29, FLASK_FILL's note) Each empty flask slot and each empty charm slot the belt allows gets the
        best-scoring flask / charm it can afford, kept on the fillers' checks (the score not lower, no game limit added, no
        floor further, the budget held); filler rows with "flask": True. self.flask_left {slot: reason} for a slot left
        empty. Past `stop` (fill_empty's trial window; SEARCHB30, AUDIT89 A67-195) each slot gets ONE try, not
        FLASK_FILL_TRIES: bounded, never skipped (a skipped slot is BUILDTEST6's empty flasks again).

        (FINALIZE10, FLASK_LIGHT's note) Already past `stop` when it starts, it runs its LIGHT form: each slot scores
        only bare_short_list's candidates, the best of each is put on, and ONE uptime weigh then judges them together
        on the same checks (each one's own what-if score not lower than the build it goes on, the earlier slots' picks
        already on: AUDIT92 A67-273); if they fail together, they come off and each
        slot gets its one try as before, so no slot is left empty by the light form."""
        build, objective = self.build, self.build.objective
        self.flask_left: dict[str, str] = {}
        self.flask_short: list[str] = []
        light = FLASK_LIGHT and stop is not None and clock.now() > stop
        self.flask_light = light
        allowed = [*FLASK_SLOTS, *CHARM_SLOTS[:wildwood10.charm_slots(build, self.charges.charm_limit)]]
        out = []
        short: dict[str, int] = {}

        def ranked_for(slot: str) -> tuple[list, int] | None:
            """The slot's candidates ranked (adjusted score, -price, name, option, raw what-if score) and how many there
            were, or None (the slot needs nothing, or has no candidate: flask_left says why)."""
            if slot not in self.slots or slot in build.locked_slots or build.equipped.get(slot) is not None:
                return None
            # (POE2T21028, bt6 with Waistgate: an Ultimate Mana Flask in BOTH flask slots, kept on an equal score: PoB
            # keeps one buff per base, CalcPerform mergeFlasks, SEARCHB21's note, so the second adds nothing) a base
            # another flask / charm slot already holds is not offered
            worn = {getattr(o, "base", None) or getattr(o, "name", None) for s, o in build.equipped.items()
                    if o is not None and s != slot and s in allowed}
            options = [o for o in self.candidates(slot) if self.allowed(slot, o)
                       and (getattr(o, "base", None) or o.name) not in worn]
            if not options:
                self.flask_left[slot] = (f"no flask or charm for it is within the budget left "
                                         f"({self.left_for(slot):.2f} divine) and allowed by the request")
                return None
            if (light or (stop is not None and clock.now() > stop)) and len(options) > BARE_SHORT:  # (past the window)
                options = bare_short_list(options)
                self.flask_short.append(slot)
                short[slot] = len(options)  # (FINALIZE11, AUDIT92 A67-275: the row says so, as the bare fill's do)
            hard = hard_count(objective.deficits(build.stats))
            ranked = sorted(((self.adjusted(score, o), -(o.price or 0.0), o.name, o, score)
                             for o, (score, stats) in zip(options, self.deltas(slot, [o.raw for o in options]))
                             if hard_count(objective.deficits(stats)) <= hard), key=lambda r: r[:3], reverse=True)
            return ranked, len(options)

        def one_slot(slot: str, ranked: list, count: int, tries: int) -> None:
            """The per-slot form: up to `tries` of `ranked`, each a put, settle and weigh, kept on the checks."""
            before, base_stats, spent = build.score, dict(build.stats), build.spent()
            hard = hard_count(objective.deficits(base_stats))
            weight = objective._weight(objective.deficits(base_stats))
            kept, tried = None, 0
            for *_, option, _raw in ranked[:tries]:
                self.put(slot, option)
                self.settle()
                if reweigh is not None:
                    reweigh()
                if (build.score >= before - EPSILON and hard_count(objective.deficits(build.stats)) <= hard
                        and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
                        and build.spent() <= max(self.ctx.budget, spent) + 1e-9):
                    kept = option
                    break
                self.put(slot, None)
                self.settle()
                if reweigh is not None:
                    reweigh()
                tried += 1
                if stop is not None and clock.now() > stop:  # (FINALIZE11, AUDIT92 NIT A67-276: a slot begun inside
                    break  # the window stops at the window's end, not one slot's full tries past it)
            if kept is None:
                self.flask_left[slot] = (f"none of the {tried} best of its {count} "
                                         "flasks / charms kept the score, the floors and the budget" if ranked else
                                         f"every one of its {count} flasks / charms adds a game-limit shortfall")
                return
            out.append({"slot": slot, "name": kept.name, "price": kept.price or 0.0, "tried": False,
                        "raised": build.score > before + EPSILON, "dps_without": objective.dps(base_stats),
                        "dps_with": objective.dps(build.stats), "flask": True,
                        **({"short": short[slot]} if slot in short else {})})

        if not light:
            for slot in allowed:
                if (got := ranked_for(slot)) is None:
                    continue
                tries = 1 if stop is not None and clock.now() > stop else FLASK_FILL_TRIES
                one_slot(slot, *got, tries)
            return out

        # the light form: the best of each slot's short list on together, one weigh for all
        before, base_stats, spent = build.score, dict(build.stats), build.spent()
        hard = hard_count(objective.deficits(base_stats))
        weight = objective._weight(objective.deficits(base_stats))
        # (FINALIZE11, AUDIT92 A67-273) each slot is ranked on the build that already holds the earlier slots' picks,
        # so its own what-if is judged against THAT build's score, not the no-flask start: a pick that lowers the
        # score is never put, however much an earlier slot gained. (A67-274) each row's own DPS step: the DPS just
        # before its put and just after it (`steps`), the group's real weighed gain then shared out in proportion.
        put: list[tuple[str, list, int]] = []
        steps: list[tuple[float, float]] = []
        dropped: list[tuple[str, list, int]] = []  # (a falling-back group gives these their one real try too)
        for slot in allowed:
            own_base, own_dps = build.score, objective.dps(build.stats)
            if (got := ranked_for(slot)) is None:
                continue
            ranked, count = got
            if not ranked:
                self.flask_left[slot] = f"every one of its {count} flasks / charms adds a game-limit shortfall"
                continue
            if ranked[0][4] < own_base - EPSILON:
                self.flask_left[slot] = (f"the best of its {count} flasks / charms lowers the score on the build the "
                                         "earlier slots' picks are on (its own what-if)")
                dropped.append((slot, ranked, count))
                continue
            self.put(slot, ranked[0][3])
            self.settle()
            put.append((slot, ranked, count))
            steps.append((own_dps, objective.dps(build.stats)))
        if not put:
            for slot, ranked, count in dropped:  # (alone on the start build: its one real try)
                self.flask_left.pop(slot, None)
                one_slot(slot, ranked, count, 1)
            return out
        if reweigh is not None:
            reweigh()
        together = (build.score >= before - EPSILON and hard_count(objective.deficits(build.stats)) <= hard
                    and objective._weight(objective.deficits(build.stats)) <= weight + 1e-12
                    and build.spent() <= max(self.ctx.budget, spent) + 1e-9)
        if together:
            start, total = objective.dps(base_stats), objective.dps(build.stats) - objective.dps(base_stats)
            gains = [max(w - wo, 0.0) for wo, w in steps]
            whole = sum(gains)
            at = start
            for (slot, ranked, _), gain in zip(put, gains):
                option = ranked[0][3]
                share = total * (gain / whole if whole > 0.0 else 1.0 / len(put))
                out.append({"slot": slot, "name": option.name, "price": option.price or 0.0, "tried": False,
                            "raised": build.score > before + EPSILON and (gain > 0.0 or whole <= 0.0),
                            "dps_without": at, "dps_with": at + share, "flask": True, "together": len(put),
                            **({"short": short[slot]} if slot in short else {})})
                at += share
            return out
        for slot, _, _ in put:  # (they failed together: off again, and each slot its one try, as before)
            self.put(slot, None)
        self.settle()
        if reweigh is not None:
            reweigh()
        self.flask_light = "fell back"
        for slot, ranked, count in sorted([*put, *dropped], key=lambda r: allowed.index(r[0])):
            self.flask_left.pop(slot, None)
            one_slot(slot, ranked, count, 1)
        return out

    def filler_rows(self) -> list[dict]:
        """The play guide's row for each filler (fill_empty) and each white item the real tries left in (late_fill): what
        was tried there, never "no item raised the score" for a slot no real item was built for."""
        from builder.search import play_guide

        dps = max(self.build.objective.dps(self.build.stats), 0.0)  # (a kept white moves no DPS: the same both ways)
        rows = []
        for f in getattr(self, "fillers", []):
            without, with_ = max(f["dps_without"], 0.0), max(f["dps_with"], 0.0)
            change = with_ / without - 1.0 if without > 0.0 else 0.0
            cheapest = (f"{f['name']} is the cheapest item ({f['price']:g} divine) that adds defence or movement speed, put "
                        f"in only because the score, every floor and the budget stay as they are: swap it for anything you like")
            if f.get("flask"):  # (SEARCHB29: flask_fill's)
                play = (f"{f['name']} ({f['price']:g} divine) is the best-scoring flask or charm for a slot the search had "
                        "left empty, kept because the score, every floor and the budget stay as they are or better (one "
                        "weigh: a flask's part-time effects read a little high there, MEDIUM-LOW); no magic one was built")
                if f.get("together", 1) > 1:  # (FINALIZE11, AUDIT92 A67-274)
                    play += (f". It was kept with {f['together'] - 1} other flask / charm slot(s) on one weigh: its DPS "
                             "here is its share of their weighed gain, in proportion to its own unweighed step (LOW)")
            elif f["raised"]:
                play = f"{f['name']} ({f['price']:g} divine) raised the score in a slot the search had left empty"
            elif f["tried"]:
                play = f"no item raised the score here (a rare was built, every base and unique scored); {cheapest}"
            else:
                play = f"no plain base or unique raised the score here; {cheapest}"
            if not f["tried"] and not f.get("flask"):
                play += ". No rare was tried here on the finished build: this slot may have room for a better item"
            if f.get("short"):  # (FINALIZE3, F41 (b))
                play += (f". The time ran out before this slot's full fill: only the {f['short']} highest-level items "
                         "it could take were scored")
            rows.append({"var": f"filler:{f['slot']}", "label": f"{f['slot']}: {f['name']} is a filler", "kind": play_guide.BUILD,
                         "counted": False, "play": play, "dps_with": with_, "dps_without": without, "change": change,
                         "confidence": "theory"})
        for row in getattr(self, "late_rows", []):
            option = self.build.equipped.get(row["slot"])
            if row["kept"] or row["was"] is None or option is None or option.name != row["was"] or not is_normal(option):
                continue
            rows.append({"var": f"white:{row['slot']}", "label": f"{row['slot']}: {option.name} is a plain white item",
                         "kind": play_guide.BUILD, "counted": False,
                         "play": (f"a rare was built and every unique and base scored for this slot on the finished build; "
                                  f"none raised the score over the plain {option.name}"),
                         "dps_with": dps, "dps_without": dps, "change": 0.0, "confidence": "theory"})
        return rows

    WHY_DPS = 0.005  # (LOW, a wording threshold only) a DPS change under 0.5% is reported as "no DPS change"

    def why_items(self) -> dict[str, dict]:
        """(SEARCHC1; the user asked why The Vertex was chosen) for each equipped item, what it does for the build: the
        DPS and every floor with it and with the same base plain (no affixes, sockets or anoints: what the item's own
        lines and runes give), the best other candidate the gear rounds shortlisted for the slot, rescored now, and the
        main reason in words. Item what-ifs (PoB, plus the models' real-trial rescore where Build.item_deltas wires one):
        MEDIUM. Flasks and charms have their own report (flask_report). {slot: row}."""
        from builder.search.context import normal_item

        build = self.build
        objective = build.objective
        rows: dict[str, dict] = {}
        for slot, option in sorted(build.equipped.items()):
            if option is None or slot not in self.slots or is_flask_slot(slot) or slot in CHARM_SLOTS or option.raw is None:
                # (hotfix 23 Nov, SPEED2's POE2T7828: a jewel's slot isn't one of the gear rounds', so candidates() raised
                # KeyError 'Jewel N' and finalize lost the whole build)
                continue
            base = self.ctx.bases_by_name.get(option.base)
            plain = normal_item(base) if base else None
            others = [o for o in self.candidates(slot) if o.name in set(self.shortlist.get(slot) or ())
                      and o.name != option.name][:SHORTLIST]
            cases = [{"slot": slot, "raw": option.raw}] + ([{"slot": slot, "raw": plain}] if plain else [])
            cases += [{"slot": slot, "raw": o.raw} for o in others]
            try:
                scored = build.item_deltas(cases)
            except Exception as e:  # (never lose the result for its explanation)
                rows[slot] = {"item": option.name, "reason": f"not worked out ({type(e).__name__})"}
                continue
            (score, stats), rest = scored[0], scored[1:]
            row: dict = {"item": option.name, "base": option.base, "dps_with": round(objective.dps(stats), 1)}
            floors = []
            if plain:
                plain_score, plain_stats = rest[0]
                rest = rest[1:]
                row["without_is"] = f"a plain {option.base} (no affixes, sockets or anoints)"
                row["dps_without"] = round(objective.dps(plain_stats), 1)
                row["dps_change"] = (row["dps_with"] / row["dps_without"] - 1.0) if row["dps_without"] > 0 else None
                for penalty in objective.penalties:
                    have, lack = float(stats.get(penalty.stat) or 0.0), float(plain_stats.get(penalty.stat) or 0.0)
                    if abs(have - lack) > 1e-9:
                        floors.append({"label": penalty.label, "with": round(have, 2), "without": round(lack, 2),
                                       "floor": penalty.floor, "held": have >= penalty.floor > lack})
                row["floors"] = floors
            if rest:
                best = max(zip(rest, others), key=lambda x: self.adjusted(x[0][0], x[1]))
                (other_score, other_stats), other = best
                row["runner_up"] = {"name": other.name, "price": other.price, "dps": round(objective.dps(other_stats), 1),
                                    "score_vs_chosen": round(self.adjusted(other_score, other) - self.adjusted(score, option), 4)}
            held = [f for f in floors if f["held"]]
            change = row.get("dps_change")
            if held:
                reason = "holds the " + ", ".join(f"{f['label']} floor ({f['with']:g} with it, {f['without']:g} without, "
                                                  f"floor {f['floor']:g})" for f in held)
                if change is not None and abs(change) >= self.WHY_DPS:
                    reason += f"; {change:+.1%} DPS"
            elif change is not None and abs(change) >= self.WHY_DPS:
                reason = f"{change:+.1%} DPS over a plain {option.base}"
            elif floors:
                reason = "no DPS change; it raises " + ", ".join(f["label"] for f in floors) + " (each floor met either way)"
            else:
                reason = "no DPS or floor change over a plain base: a filler or a base pick (its price, its sockets)"
            if option.filler_runes:
                reason += "; its socket filler" + ("s" if len(option.filler_runes) > 1 else "") + " " + ", ".join(
                    f"{name} ({why})" for name, why in option.filler_runes) + " are the player's choice"
            row["reason"] = reason
            rows[slot] = row
        return rows

    def line_worths(self, until: float) -> dict[str, dict[str, float]]:
        """(WIN1) What each line of the bought rares and jewels is worth to the build: the score with the item less the score
        without that line. {slot: {line: worth}}; a slot not reached before `until` is missing. The price check asks sellers for
        the lines that matter (market/check.py). Path of Building's own what-ifs, without the models' real trials: MEDIUM, a
        line that works through a model alone may read 0."""
        found: dict[str, dict[str, float]] = {}
        for slot, option in sorted(self.build.equipped.items()):
            if clock.now() > until:
                break
            if option is None or option.unique or not option.raw or not option.affixes or option.confidence == "owned":
                continue
            lines = [(line, less) for line in dict.fromkeys(option.affixes) if (less := without_line(option.raw, line)) is not None]
            if lines:
                scored = self.build._deltas("itemDeltas", [{"slot": slot, "raw": raw} for raw in (option.raw, *(less for _, less in lines))])
                found[slot] = {line: round(scored[0][0] - score, 6) for (line, _), (score, _) in zip(lines, scored[1:])}
        return found

    def assumption_trials(self, deadline: float) -> bool:
        """A unique (or a rare on a base whose implicit grants it: source_bases) granting a skill an assumption counts (Assumptions.relevant: a Remnant source while Explosive
        Transmutation's explosion is in the build, e.g. The Hollow Mask's Wildwood's Gifts) is tried for real: equipped,
        settled (the assumptions re-applied and the main group's calculated skill chosen again), kept if the build scores
        better. A plain item what-if sees neither: PoB makes an item's granted skill only in its main calculation (CalcSetup
        env.mode == "MAIN", variant_options' note), and the explosion's trigger rate is a modifier the assumptions set from the committed build (SEARCH3: the Shaman ET
        builds of POE2T733 scored 0 with The Hollow Mask in their options). Run first in a full round, so a 60 s probe
        reaches it before its skeleton is ranked."""
        if not SOURCE_TRIALS or self.relevant_skill is None:
            return False
        build = self.build
        improved = False
        for slot in self.slots:
            if slot in build.locked_slots or is_flask_slot(slot) or clock.now() > deadline:
                continue
            current = build.equipped.get(slot)
            for option in [o for o in self.candidates(slot) if o.unique] + self.source_bases(slot, current, deadline):
                if clock.now() > deadline:
                    continue
                granted = [m.group(1) for m in GRANTED_NAME.finditer(option.raw)]
                if not any(self.relevant_skill(name) for name in granted):
                    continue
                if current is not None and current.raw and any(name in current.raw for name in granted):
                    continue  # (the slot already holds an item granting it)
                if trials_that_fit(build, deadline - clock.now()) == 0:  # (SEARCHB49, state.TRIAL_PRICED: it can't end in its share)
                    build.trials_unpaid = getattr(build, "trials_unpaid", 0) + 1
                    continue
                snap, before = build.snapshot(), build.score
                self.put(slot, option)
                self.settle()
                if self.fit_requirements is not None:
                    self.fit_requirements(min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS))
                if build.score > before + EPSILON and self.adjusted(build.score, option) > self.adjusted(before, current):
                    improved, current = True, option
                    continue
                build.restore(snap)
                self.settle()
        return improved

    def source_bases(self, slot: str, current: ItemOption | None, deadline: float) -> list[ItemOption]:
        """For assumption_trials: a rare on each ordinary base whose implicit grants a skill an assumption counts (A12-5:
        Lament Amulet's Mana Remnants, Lingering Illusion and Siphon Elements variants), one per such variant, built for
        the slot. Its bare base scores nothing for the source, so the rare builder's own base ranking never picks it."""
        options = []
        for base in self.options(slot):
            if base.unique or clock.now() > deadline:
                continue
            implicit = (self.ctx.bases_by_name.get(base.base) or {}).get("implicit") or ""
            variants = implicit_variants(implicit) or [(None, implicit)]
            for variant, line in variants:
                names = [m.group(1) for m in GRANTED_NAME.finditer(line)]
                if not any(self.relevant_skill(n) for n in names) or clock.now() > deadline:
                    continue
                if current is not None and current.base == base.base and all(n in current.raw for n in names):
                    continue  # (that variant is on already)
                option = self.build_rare(slot, deadline, base_name=base.base, variant=variant)
                if option is not None and self.allowed(slot, option):
                    options.append(option)
        return options

    def granted_meta_trials(self, deadline: float) -> bool:
        """Slice 8: a unique granting a meta skill (GRANTS_META: Mjolner's Thundergod's Wrath, Svalinn's Cast on Block,
        Forgotten Warden's Spirit Vessel), or
        a rare on a base whose implicit grants one (a Dueling Wand's Spellslinger),
        scores only its other lines until a spell is socketed in its group, so each one the build can afford is tried for
        real: equipped, its group filled (fill_granted: gems.granted_meta_round), kept if the build scores better.
        The tree is re-routed to the unique's attribute requirements first (fit_requirements): on 2b75d a tree tuned to
        the old weapon left Mjolner 54-90% short of Strength or Intelligence, a hard deficit that sank every trial."""
        build = self.build
        improved = False
        for slot in self.slots:
            if slot in build.locked_slots or clock.now() > deadline:
                continue
            current = build.equipped.get(slot)
            if current is not None and GRANTS_META.search(current.raw) and self.reverse_meta_trial(slot, deadline):
                improved, current = True, build.equipped.get(slot)
            options = [o for o in self.candidates(slot) if o.unique]
            plain: dict[int, tuple[str, str, str]] = {}  # the non-meta variants' rares (variant_options) -> their key
            if VARIANT_META_TRIALS:
                for option, key in self.variant_options(slot, current, deadline):
                    options.append(option)
                    plain[id(option)] = key
            # A base whose implicit grants one (a Dueling Wand's Spellslinger): a rare on it, built for the slot. Its
            # bare base scores nothing for the meta, so the rare builder's own base ranking never picks it. A base
            # whose implicit is one of several variants (Absent Amulet: Cast on Elemental Ailment, on Critical, on
            # Dodge): a rare for each variant granting one. Its other variants (Archmage, Trinity, and Lament and
            # Portent Amulet's heralds, banners, Blink, Sacrifice, ...) come from variant_options.
            for base in self.options(slot):
                if base.unique or clock.now() > deadline:
                    continue
                implicit = (self.ctx.bases_by_name.get(base.base) or {}).get("implicit") or ""
                variants = implicit_variants(implicit)
                if variants and not VARIANT_META_TRIALS:
                    continue
                if variants:
                    for variant, line in variants:
                        if (GRANTS_META.search(line) and clock.now() < deadline
                                and not (current is not None and current.base == base.base and line in current.raw)):
                            if option := self.build_rare(slot, deadline, base_name=base.base, variant=variant):
                                options.append(option)
                elif GRANTS_META.search(base.raw) and not (current is not None and current.base == base.base):
                    options.append(self.build_rare(slot, deadline, base_name=base.base) or base)
            for option in options:
                if ((current is not None and (option.name == current.name if option.unique else option.raw == current.raw))
                        or not (GRANTS_META.search(option.raw) or id(option) in plain) or clock.now() > deadline):
                    continue
                snap = build.snapshot()
                before = build.score
                pressed = len(self.buttons()) if self.buttons is not None else None
                self.put(slot, option)
                self.settle()
                if self.fit_requirements is not None:
                    self.fit_requirements(min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS))
                self.fill_granted(deadline)
                if self.meta_trial_kept(before, pressed):
                    improved, current = True, option
                    continue
                if id(option) in plain:
                    self.variant_failed[plain[id(option)]] = before
                build.restore(snap)
                self.settle()
        return improved

    def meta_trial_kept(self, before: float, pressed: int | None) -> bool:
        """Is a granted-meta trial kept? A higher score (EPSILON) wins as before, but (ROLES10; AUDIT106 A67-469, FIX186D
        POE2T34221) within SETTLE_NOISE, the settle's own noise (two settles of one build differ by up to it), the
        player's button count decides: a trial that makes the player press fewer skills is kept, and one that adds a
        press must beat the kept item by more than the noise. Run t186's empty Amulet: every Lament variant read 0
        Energy (no source in the build) and their rares differed by noise only (POE2T34240: Cast on Minion Death 0.00017
        under Barrier Invocation; POE2T34241: Reaper's Invocation 0.00017 over Cast on Minion Death), so an Invocation (a
        button) was kept over Cast on Minion Death (triggered: none), a button for nothing against THE USER's button cap.
        A trial lower by more than the noise is never kept for a button. Without the buttons hook, the score alone."""
        from builder.search.state import SETTLE_NOISE

        score = self.build.score
        if pressed is None or self.buttons is None:
            return score > before + EPSILON
        now = len(self.buttons())
        if now < pressed:
            return score >= before - SETTLE_NOISE
        return score > before + (SETTLE_NOISE if now > pressed else EPSILON)

    def purity_trials(self, deadline: float) -> bool:
        """Shrine Sceptres, tried for real where a slot takes a Sceptre (the manager, 03:05; RESEARCH46): their Purity
        (or Impurity) has a 0% Cost & Reservation Multiplier, so every Spirit-costly support in its group is free, DPS
        ones included (Precision, Direstrike, Mysticism, Upwelling, Her Declaration). A plain what-if sees only the
        sceptre's own lines, its group empty, so its free supports never show and the slot's ranking never picks it.
        Each option: a rare built on each Shrine Sceptre base (one per Purity; a normal drop base, level 26) and each
        Purity unique the build can afford (the Guiding Palms, Sacred Flame, Palm of the Dreamer: candidates, priced as
        usual). Equipped, settled, the tree re-routed to its requirements (fit_requirements), its granted group's
        supports filled (fill_supports), kept if the build scores higher, else put back."""
        build = self.build
        improved = False
        if "purity_rows" not in vars(self):
            self.purity_rows = []
        if rules10.on():
            # 1.0 (ITEMS1; 1.0.0 line 1752): "Fixed a bug where support gems that applied additional spirit reservation
            # to the skill they supported would have that additional reservation ignored when socketed into a Purity
            # skill": the free supports this trial exists for are gone, and PoB (its 0 multiplier on the whole skill,
            # bridge.lua's reservationMultiplier) still makes them free: an OVERCOUNT if tried. Off in 1.0 until the
            # engine reserves a Purity group's support Spirit (the rest of the retirement: gems.free_groups)
            return False
        for slot, spec in self.slots.items():
            if "Sceptre" not in spec.types or slot in build.locked_slots or clock.now() > deadline:
                continue
            current = build.equipped.get(slot)
            options = [o for o in self.candidates(slot) if o.unique and FREE_SUPPORT_LINE.search(o.raw)]
            for base in self.options(slot):
                if (base.unique or not FREE_SUPPORT_LINE.search(base.raw) or clock.now() > deadline
                        or (current is not None and not current.unique and current.base == base.base)):
                    continue
                options.append(self.build_rare(slot, deadline, base_name=base.base) or base)
            for option in options:
                if clock.now() > deadline or (current is not None and option.raw == current.raw):
                    continue
                if not self.allowed(slot, option) or (option.price or 0.0) > self.left_for(slot) + 1e-9:
                    continue
                snap, before = build.snapshot(), build.score
                self.put(slot, option)
                self.settle()
                if self.fit_requirements is not None:
                    self.fit_requirements(min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS))
                self.fill_supports(FREE_SUPPORT_LINE.search(option.raw).group(1), deadline)
                kept = build.score > before + EPSILON and self.adjusted(build.score, option) > self.adjusted(before, current)
                self.purity_rows.append({"slot": slot, "option": option.name, "base": option.base, "unique": option.unique,
                                         "before": round(before, 4), "after": round(build.score, 4), "kept": kept})
                if kept:
                    improved, current = True, option
                    continue
                build.restore(snap)
                self.settle()
        return improved

    def fill_supports(self, skill: str, deadline: float) -> bool:
        """The supports of each enabled group an item grants with `skill` first, filled by the search's support round
        (fill_group: gems.fill_granted_supports). Without the hook, nothing is filled (the trial judges the bare item)."""
        if self.fill_group is None:
            return False
        improved = False
        for group in self.build.groups():
            if (group["fromItem"] and group["enabled"] and group["gems"] and group["gems"][0]["name"] == skill
                    and clock.now() < deadline):
                improved = self.fill_group(group["index"], min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS)) or improved
        return improved

    def variant_options(self, slot: str, current: ItemOption | None, deadline: float) -> list[tuple[ItemOption, tuple[str, str, str]]]:
        """A rare for each of the VARIANT_TRIALS non-meta variants of the slot's variant bases (Absent Amulet's
        Archmage, Trinity, Rhoa Mount, Eternal Rage; Lament Amulet's 37: heralds, banners, Berserk, ...; Portent
        Amulet's Blink, Sacrifice, Mirage Archer, ...) whose skill, added to the build as a gem group at the item's
        assumed level (granted_rolls.ENDGAME_LEVEL), scores best above the build: what the granted skill adds. (A bare
        item's what-if can't rank them: PoB makes an item's granted-skill group only in its main calculation, CalcSetup
        env.mode == "MAIN", so a what-if never sees the skill.) A skill the build already uses, or a banned one, isn't
        offered (a second copy of a buff doesn't stack: an assumption, not checked for every skill). Every one is a
        socketable gem too (SkillGems, game files 26476662: all 51); the item's copy needs no gem group of the 9
        (MAX_GEM_GROUPS). A variant whose trial failed isn't tried again until the score has moved RETRY_MOVE. The
        what-if can't see a skill only a resolve or a custom model counts (Sacrifice's corpses): those rank low."""
        from builder.search.gems import RETRY_MOVE
        from builder.search.granted_rolls import ENDGAME_LEVEL

        build = self.build
        present = {g["name"] for group in build.groups() for g in group["gems"]}
        forbidden = self.ctx.compiled.filters.forbidden_gems
        cases: dict[str, tuple[str, int, tuple[str, str, str]]] = {}  # skill -> (base, variant, key), first base wins
        for base in self.options(slot):
            data = self.ctx.bases_by_name.get(base.base) or {}
            if base.unique:
                continue
            for variant, line in implicit_variants(data.get("implicit")):
                skill = GRANTED_SKILL.sub("", line).strip()
                key = (slot, base.base, line)
                if (GRANTS_META.search(line) or skill in present or skill in forbidden or skill in cases
                        or skill not in self.ctx.any_gems
                        or (current is not None and current.base == base.base and skill in current.raw)
                        or (key in self.variant_failed and abs(build.score - self.variant_failed[key]) <= RETRY_MOVE)):
                    continue
                cases[skill] = (base.base, variant, key)
        if not cases or clock.now() > deadline:
            return []
        skills = list(cases)
        scored = build.gem_deltas([{"newGroup": [n], "level": ENDGAME_LEVEL, "quality": 0} for n in skills],
                                  skip_ehp=False)
        ranked = sorted(((score, *cases[n]) for (score, _), n in zip(scored, skills) if score > build.score + EPSILON),
                        reverse=True)
        found = []
        for _, name, variant, key in ranked[:VARIANT_TRIALS]:
            if clock.now() > deadline:
                break
            if option := self.build_rare(slot, deadline, base_name=name, variant=variant):
                found.append((option, key))
        return found

    def reverse_meta_trial(self, slot: str, deadline: float) -> bool:
        """The reverse of a granted-meta trial: the slot's meta-granting item off for the best plain rare, the tree
        re-routed to it and the main group's supports refilled (refill_main), kept if the build scores better. A meta
        group kept early takes supports the main group then lacks (2b75b: a rare Absent Amulet's Cast on Dodge with 4
        supports, the main group left 2-3), and nothing else asked whether the build does better without it. (ROLES10,
        the manager 19 Dec 05:36) The button rule of the forward trials (meta_trial_kept): a plain rare within the
        settle's noise that takes a press away (an Invocation's) is kept; one that adds a press needs more than it."""
        build = self.build
        option = self.build_rare(slot, deadline)
        if option is None or GRANTS_META.search(option.raw) or clock.now() > deadline:
            return False
        snap, before = build.snapshot(), build.score
        pressed = len(self.buttons()) if self.buttons is not None else None
        self.put(slot, option)
        self.settle()
        if self.fit_requirements is not None:
            self.fit_requirements(min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS))
        if self.refill_main is not None:
            self.refill_main(min(deadline, clock.now() + REQUIREMENT_FIT_SECONDS))
        if self.meta_trial_kept(before, pressed):
            return True
        build.restore(snap)
        self.settle()
        return False

    def update_lambda(self) -> None:
        """Raise the budget weight while spending presses on the cap; relax it when there's room."""
        budget = self.ctx.budget
        if budget == float("inf"):
            return
        if tier_ladder.on(self.ctx.request.budget):  # (ITEMS30, D98: measured against the budget, and never 0)
            self.money = tier_ladder.next_weight(self.money, self.build.spent(), budget)
            tier_ladder.weigh(self)

    def kick(self) -> None:
        slots = [s for s in self.slots if s not in self.build.locked_slots]
        if not slots:
            return
        slot = self.rng.choice(slots)
        options = self.candidates(slot)
        if options:
            self.put(slot, self.rng.choice(options))
