"""Gems block: the main skill's supports, then persistent skills under the Spirit budget.

Supports are scored with PoB's accelerated gem path (bridge `gemDeltas`). Hard limits hold at the
source: at most SUPPORT_SLOTS supports, a lineage or global-benefit support in one skill only (three
with Solus Ipse; GLOBAL_BENEFIT_SUPPORTS), a normal one in any number, Kalguuran supports up to the character
level's limit (KALGUURAN_LIMITS), no two supports
of one family in a group (PoB would let one supersede the other), at most MAX_GEM_GROUPS non-item
groups, Spirit never over-reserved, and required supports never removed. Persistent skills are
not buttons, so they never touch the button cap.
"""

from __future__ import annotations

import copy
import contextlib
import os
import math
import re
from collections import Counter
from typing import Callable

from builder import clock, preview, rules10
from builder.pob.engine import PobError
from builder.search import minion_counts, state  # (SEARCHB46 row 4)
from builder.search import fine_turns  # (U330 C)
from builder.search import support_lead  # (SEARCHB51: whose supports the main support steps choose)
from builder.search.assumptions import INFUSED_ELEMENT, INFUSED_NOTE
from builder.search.context import GEM_LEVEL, GEM_QUALITY, SUPPORT_SLOTS, UNLISTED_10, gem_group_limit, gem_of, unlisted
from builder.search.objective import main_dps
from builder.search.state import EPSILON, SETTLE_NOISE, Build, snapshot_takebacks, takeback_snapshot
from builder.search.tree import GRANTED_METAS

PERSISTENT_LABEL = "auto: persistent"
BLASPHEMY_LABEL = "auto: blasphemy"
BLASPHEMY = "Blasphemy"
META_LABEL = "auto: meta"
WEAPON_MISFITS = "_weapon_misfits"  # (MISSING11 U167: weapon_fits' key in a round's usage dict)
MARK_LABEL = "auto: mark"
MIRAGE_LABEL = "auto: mirage"
ROAR_LABEL = "auto: roar"
CURSE_LABEL = "auto: curse"
# (SEARCH29; the manager's 18 Nov 20:25 YES to SEARCH28's design) A hand-cast curse whose damage comes from its supports:
# 2b75b's reference casts Despair with Impending Doom (Doom Blast), Doedre's Undoing (Witchtoads), Spell Echo, Burning
# Inscription and Abiding Hex: 70.6% of its fair 162,355 (probe POE2T4293), the supports 57% of it; a bare Despair
# adds 21,075. SEARCH23's trial filled supports one at a time by what-if and never found Impending Doom (a curse-effect
# support raises the bare curse at once; Doom Blast pays only once it is in), and took ~250 processor s a run (SEARCH28's
# set: lower). This trial seeds each curse with the CURSE-DAMAGE supports as one move (CURSE_DAMAGE: a support whose
# own description says it supports Curse skills and triggers, spawns, damages or erupts: the game's text, not a name
# list; today Decaying Hex, Doedre's Undoing, Hayoxi's Fulmination and Impending Doom, checked over every "Supports
# Curse" gem description in this game data),
# then fills the rest by what-if WITH the seed in (so a support feeding Doom Blast shows its worth), and keeps the
# group only if the build scores higher. Once per RUN (the manager 19 Nov 06:50: run.py flags the first focus task;
# per line measured lower), inside CURSE_SECONDS of the task's clock (my number: a search
# budget, not a game number). ON by default since its 3-run 2b75b set measured higher (SEARCH30, 19 Nov: C 25,568 /
# 31,478 / 22,959 against off 7,230 / 23,346 / 19,175, all floors met; gear 55b40650; the manager's 02:50 rule: on only
# when its 3-run set measures higher); POE2_SEARCH_CURSE_SEEDS=0 turns it off.
def curse_seeds_on(env=os.environ) -> bool:
    return env.get("POE2_SEARCH_CURSE_SEEDS", "1") != "0"


CURSE_SEEDS = curse_seeds_on()
CURSE_SECONDS = 45.0
CURSE_SCREEN_KEEP = 2  # curses (screened with every seed in) whose seed variants and fills are tried
# (MISSING13, U230) "trigger" in every form: Hayoxi's Fulmination says "triggering Annihilation" and was left out.
# (R2; MISSING13 U282) The curse step's supports are put in only when the budget has room for them beside the curse; its own fill asks
# already. Without it a build with 0.8 divines left took a support of 5.35, and no gear step could buy anything after that until the
# finish's budget guard. =0: as before
CURSE_SEEDS_PRICED = os.environ.get("POE2_SEARCH_CURSE_SEEDS_PRICED", "1") != "0"
# (MISSING13, U282; THE USER, 9 Dec: "Over budget: trade down, never give up") A support that costs money (a Lineage gem) has to earn
# it as an item does: with a budget its price weighs in at the gear steps' own weight (tier_ladder: score per divine, from the budget,
# up while the spending presses on it). Before, supports were chosen on the score alone, so one bought early kept its money whatever
# the gear could have done with it, and nothing took it back until the finish (Gems.budget_guard, only when over the budget). Now the
# rounds swap it for a cheaper one, or take it out, once its money is worth more elsewhere. No budget, or supports that cost
# nothing: no change. =0: as before
SUPPORT_MONEY = os.environ.get("POE2_SEARCH_SUPPORT_MONEY", "1") != "0"
CURSE_DAMAGE = re.compile(r"^Supports Curse.*\b(trigger\w*|spawns?|damag\w*|erupt\w*)\b", re.S | re.I)
# (SEARCH62; MECHB101 via the manager, 4 Dec 17:18) CURSES THAT CAN'T REACH THE BOSS. A curse gem under level 18 "does not
# apply to enemies above level N" (skill_curses_cannot_apply_to_targets_above_level, models.CURSE_LEVEL_STAT: 20 at gem
# level 1 to 78 at 17, 0 = no cap from 18) and the bosses score at level 82 (assumptions.enemy_level). Which curses carry it
# (checked: MECH100's search over every Stats.json id and stat-set row, models.py's curse comment; again here over every
# skill in the vendored PoB's Data/Skills holding SkillType.AppliesCurse or the stat: the six player curse gems Despair,
# Elemental Weakness, Enfeeble, Temporal Chains, Vulnerability and Repulsion carry it; Blasphemy, Cast Curse on Block, Hand
# of Chayula, the curse supports and the spectres' curse skills don't; the game's other four curse skills (Conductivity,
# Flammability, Hypothermia, Punishment: ActiveSkills 26650308) have no PoB gem the search could offer, and per MECH100
# no cap; patch notes: no hit, not evidence of absence). The models already give such a curse no share on the boss
# (models.curse_level_capped, MECH100 / MECH101), but the search's screens rank curses by PoB's what-if, which applies
# the curse anyway: Blasphemy's screen could pick a capped curse, its full rescore then read nothing and the step dropped
# Blasphemy without trying the next curse (spirit_round's SEARCH36 note); the screen also put Blasphemy and EVERY curse
# at the lowest level any of them could be used at, so one curse the attributes held low dragged every curse under the
# cap; the hand-cast curse trial and meta_round spent real trials on curses that land nothing. With
# CURSE_REACH (ON by default since SEARCH63, the manager's 16:24 5 Dec ruling: a correctness fix, a curse gem below the
# level that can curse the level-82 boss is a dead slot; POE2_SEARCH_CURSE_REACH=0 = the old screens): each curse is screened at its own usable level; a curse whose usable
# level can't reach the boss by the gem data's cap per level (the bridge's gemRequirements curseCap) is checked exactly at
# the level PoB gives it with the build's +levels (curse_reaches: the group put in, activeSkills levelStats read, taken
# out); one that can't reach is skipped in the Blasphemy screen, the hand-cast trial and meta_round's spell trials, and
# what its gem level needs (character level / attributes) is kept in Gems.curse_short for the play guide's note
# (Search.note_curse_reach). The models' cap still decides every score.
CURSE_REACH = os.environ.get("POE2_SEARCH_CURSE_REACH", "1") != "0"

# (SEARCH63; the manager 5 Dec 15:09, item 3 of SEARCH62's 2b75d seed spread) a PAIR of supports that pay only together:
# one whose text reads an enemy state ("more powerful Poisons against Bleeding Enemies", "more Damage against enemies with
# Broken Armour") and one that SETS it ("causing it to inflict Bleeding"). The one-move sweep sees each alone, where the
# reader reads nothing (no state) and the setter adds only its own lines, so from a group holding neither it may take
# neither (2b75d seed 1's lines: no Bleed III + Poison III; seed 2's best line 119,036 held both, UNVERIFIED as the cause
# until the skills swap POE2T11287 reads). With PAIR_SEED, when a full sweep's single moves keep nothing, up to PAIR_TRIALS
# such pairs go in together (free sockets first, then the weakest slots) and stay only on a real gain. OFF by default.
PAIR_SEED = os.environ.get("POE2_SEARCH_PAIR_SEED", "0") == "1"
PAIR_TRIALS = 3
# state: (a reader's words, a setter's words). Read from the gems' own descriptions (the game's text); a support whose
# state shows only in its stats isn't paired (a gap, said in the commit).
PAIR_STATES: dict[str, tuple[re.Pattern, re.Pattern]] = {
    state: (re.compile(reader, re.I), re.compile(setter, re.I)) for state, reader, setter in (
        ("Bleeding", r"\bBleeding (?:enem|target)", r"\binflicts? Bleeding|chance to (?:inflict |cause )?Bleed"),
        ("Poisoned", r"\bPoisoned (?:enem|target)", r"\binflicts? Poison|chance to Poison"),
        ("Ignited", r"\bIgnited (?:enem|target)|\bboth Ignited\b",
         r"more likely to Ignite|chance to Ignite|\binflicts? Ignite|causing (?:it|them) (?:and [^.]*)?to Ignite|\bIgnite\b[^.]*\benemies near"),
        ("Shocked", r"\bShocked (?:enem|target)", r"more likely to Shock|chance to Shock|\binflicts? Shock|create Shocked Ground"),
        ("Chilled", r"\bChilled (?:enem|target)", r"\binflicts? Chill|chance to Chill|Chilled Ground|leaving them Chilled"),
        ("Frozen", r"\bFrozen (?:enem|target)", r"more effective at Freezing|Contribute to Freeze|Freeze build ?up"),
        ("Blinded", r"\bBlinded (?:enem|target)", r"\bBlind on Hit|\bBlinding enemies|be Blinded"),
        ("Pinned", r"\bPinned (?:enem|target)", r"\bto Pin enemies"),
        ("Broken Armour", r"(?:with|against) (?:enemies with )?(?:Fully )?Broken Armour|Fully Armour Broken",
         r"\bBreaks? (?:the )?Armour|Break their Armour|Breaking Armour"),
    )}
# a setter's own text that rules it out ("preventing them from Breaking Armour themselves", "unable to Ignite enemies
# themselves", "cannot inflict Shock"): its matches inside such a clause don't count
PAIR_NOT_SETTER = re.compile(r"(?:prevent\w*|cannot|unable)[^.]*", re.I)


def pair_states(text: str) -> tuple[set[str], set[str]]:
    """(the states a support's description READS, the states it SETS) by PAIR_STATES; a setter phrase inside a
    'preventing ... / cannot ...' clause doesn't count."""
    reads = {state for state, (reader, _) in PAIR_STATES.items() if reader.search(text)}
    blocked = " ".join(m.group(0) for m in PAIR_NOT_SETTER.finditer(text))
    sets = {state for state, (_, setter) in PAIR_STATES.items() if len(setter.findall(text)) > len(setter.findall(blocked))}
    return reads, sets


def state_pairs(texts: dict[str, str], present: set[str], scores: dict[str, float] | None = None) -> list[tuple[str, str, str]]:
    """(reader, setter, state) for every support in `texts` (name -> description) that reads a state paired with one that
    sets it, neither in `present` (a pair with one half already in is a single move the sweep already scores) and not
    the same gem; best first by the two gems' what-if scores (`scores`; else by name)."""
    states = {name: pair_states(text or "") for name, text in texts.items()}
    found = []
    for reader, (reads, _) in states.items():
        if reader in present:
            continue
        for setter, (_, sets) in states.items():
            if setter == reader or setter in present:
                continue
            for state in sorted(reads & sets):
                found.append((reader, setter, state))
    scores = scores or {}
    return sorted(found, key=lambda p: (-(scores.get(p[0], 0.0) + scores.get(p[1], 0.0)), p))


def curse_cap(levels: list[dict], level: int | None) -> float:
    """(SEARCH62) The curse level cap at gem `level` from gemRequirements' rows (curseCap; 0 = none or no cap stat)."""
    row = next((r for r in levels or () if r.get("level") == level), None)
    try:
        return float((row or {}).get("curseCap") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def cap_reaches(cap: float, boss_level: float) -> bool:
    """(SEARCH62) A curse with level cap `cap` (0 = none) lands on a boss of `boss_level` (no boss level read: it lands)."""
    return cap <= 0 or boss_level <= 0 or boss_level <= cap


def curse_reach_level(levels: list[dict], boss_level: float) -> dict | None:
    """(SEARCH62) The lowest gemRequirements row whose curse reaches `boss_level`, or None when no row does."""
    return next((r for r in sorted(levels or (), key=lambda r: r.get("level") or 0)
                 if cap_reaches(curse_cap([r], r.get("level")), boss_level)), None)
# Groups the search adds whole: their skill and meta gems are raised as the attributes grow (relevel_added)
SWAP_TRIALS = 3  # (BEAST5) groups a companion is tried in place of per persistent round, cheapest to lose first (search time)
ADDED_LABELS = (PERSISTENT_LABEL, BLASPHEMY_LABEL, META_LABEL, MARK_LABEL, MIRAGE_LABEL, ROAR_LABEL, CURSE_LABEL)
# (SPEED1, the manager 23 Nov 07:30: proposal 3) The calculated skill's choice is remembered by the state it was asked in:
# PoB's XML (the groups' calculated skill, part and stat set, the Configuration tab), the search's scoring state outside
# the XML (Build.snapshot_state: the objective's weights, the assumptions, the uptimes), the condition resolver's active
# set, and the call's own arguments. A state asked again (a trial taken back, a revert: 2b75b POE2T7802 had 28-42% of
# setGroup / equip calls land on a state seen before) gets the build the first choice ended on, restored from its
# snapshot (~0.4 s), instead of every option scored and settled again (2.3 s a call, 18% of 2b75b's task time).
# "0" (default): off. "1": on. "check": the choice runs as before and, on a remembered state, is compared with the
# remembered end (choice and score): Gems.choice_memo counts hits, agreements and disagreements.
CHOICE_MEMO = os.environ.get("POE2_SEARCH_CHOICE_MEMO", "0")
CHOICE_MEMO_SIZE = 64  # remembered states (each a build snapshot), oldest dropped first
# (SETTLE1; FIXUP8's POE2T31705, the manager 17 Dec) The choice's INCUMBENT (the skill / part / stat set calculated when the
# choice starts, with the build just settled for it by Search.resolve) is scored in that state, not re-tried from the
# leftovers of the option tried before it; if it stays the choice, that state is put back as it was, not settled once
# more from the last trial's conditions. Before, a 2-CYCLE: Sword Slash's set 3 settled to {Bleeding on, 5 Frenzy, Hit
# Recently off, Blinded off}; the choice tried sets 1-4, came back to set 3 and settled it ONCE from set 4's leftovers to
# {0.1 Frenzy, Hit Recently on, Blinded on}; the next resolve flipped it back, so settle_still ran to its cap and the
# reported number was whichever half the cap landed on (MECHR7's 'Strike 236 -> 966', up to x4 either way).
# POE2_SEARCH_SETTLED_INCUMBENT=0: as before.
SETTLED_INCUMBENT = os.environ.get("POE2_SEARCH_SETTLED_INCUMBENT", "1") != "0"


def _held_key(gems: list[dict], label: str | None, index: int | None = None) -> tuple:
    """What a trial put in, for Gems._hold: the gems with their levels, the group's label, or the group they went into."""
    return label, index, tuple((g.get("name"), g.get("level"), g.get("quality")) for g in gems)


def _place_key(place: dict) -> tuple:
    return _held_key(place["gems"], place.get("label"), place.get("index"))


def canonical(value):
    """(CHOICE_MEMO) A value as plain JSON in a fixed order: dict keys of any type (the scoring state's uptime_floor has
    frozenset keys) and sets become sorted lists of their reprs; other objects their repr."""
    import json

    if isinstance(value, dict):
        return sorted(([k if isinstance(k, str) else json.dumps(canonical(k)), canonical(v)] for k, v in value.items()),
                      key=lambda kv: kv[0])
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(json.dumps(canonical(v)) for v in value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return repr(value)
GRANTED_SUPPORT_ROUNDS = 6  # support changes a granted meta group gets right after its spell (fill_granted_supports)
GRANTED_FILL_SECONDS = 60.0  # time a granted meta's fill (fill_granted) may take within one ascendancy trial
MIRAGE_TRIALS = 3  # ranged Attacks per Mirage tried for real (ranked by what PoB says each adds to Full DPS)
INFUSED_ROUNDS = 2  # times the Infused factor is measured again in its scored state (Gems._infused_in_scored_state, MECH88)
# (MECH88, MECH87's "upper estimate") The Infused cast is calculated and scaled down as "more Damage", so what reads its
# hit's size or chances (crit sizes for a meta skill's Energy, ailment chances) reads the Infused cast's, not a mix:
INFUSED_SCALED_NOTE = ("; the Infused cast is calculated and its damage scaled to that mix, so readers of its hit size and "
                       "chances (a meta skill's Energy per crit, ailment chances) read the Infused cast's: an upper "
                       "estimate, small at a small share (2b75e: x1.006 over the two casts' own worlds blended, MECH88's "
                       "POE2T4112; LOW)")
# How many skills may hold a copy of the same support (game files, KeywordPopups, 0.5): "Support Gems from the same
# Category cannot be socketed into the same skill simultaneously, but can be used across multiple skills"
# (SupportGemCategory; Gems.families keeps one per category in a group), and "You cannot use multiple copies of the exact
# same Lineage Support across multiple Skills, or for Supports that grant global benefits to persistent reservation
# Skills while active" (SupportGem). So a normal support may sit in every group; a lineage one (SupportGems.IsLineage, which
# PoB's isLineage matches for all 565 shared supports) and those below once per character. These 21 are the SupportGems
# rows whose last, unnamed column is true (exported 9 Nov, build 26476662): an inference that it is that flag, since
# they are exactly the persistent-buff supports. Solus Ipse (Grand Visage; Mods UniqueSupportGemLimit1, the one mod with
# lineage_support_gem_limit_+, searched over every Mods stat column; no passive has it) allows 2 more copies of each
# Lineage Support "in different Skills".
# The Kalguuran Support Gem limit (KeywordPopups KalguuranSupportGemLimit): "The number of Kalguuran Support Gems you can
# use is limited by your character level" (KALGUURAN_LIMITS), counted over every group. No SupportGems column marks them;
# the gem base items' BaseItemTypes tag "runeforged" marks 9 of the 637 supports (every BaseItemTypes row searched, 9 Nov,
# build 26476662), and two of those, Olroth's Conviction and Olroth's Hubris, are SupportGems.IsLineage (limited by the
# Lineage rule instead). The Kalguuran set is runeforged and not Lineage: the 7 poe2db lists, and the user (9 Nov: "I
# don't think olroth's hubris or conviction count for the kalguuran support limit ... it only lists 7 kalguuran
# supports"). (Before, MECH25 counted the Olroth's gems too.)
KALGUURAN_SUPPORTS = frozenset({
    "Concussive Runes", "Fist Of Kalguur", "Healing Runes", "Runeforged Blades", "Runic Extraction", "Runic Infusion",
    "Scouring Flame"})
KALGUURAN_LIMITS = ((80, 6), (65, 5), (45, 4), (33, 3), (17, 2), (1, 1))  # (character level from, Kalguuran supports)
GLOBAL_BENEFIT_SUPPORTS = frozenset({
    "Precision I", "Precision II", "Clarity I", "Clarity II", "Vitality I", "Vitality II", "Herbalism I", "Herbalism II",
    "Cannibalism I", "Cannibalism II", "Thornskin I", "Thornskin II", "Mysticism I", "Mysticism II", "Direstrike I",
    "Direstrike II", "Upwelling I", "Upwelling II", "Warm Blooded", "Cool Headed", "Strong Hearted",
    # (PBEXPORT7, the manager 14 Dec 03:39 via MAP4) flagged in 1.0's SupportGems (game-27353744: the last column, as the
    # pin test reads it); 1.0-only gems (not in PoB 0.5's sup_*.lua: checked), so nothing moves on 0.5
    "Puppet Master I", "Puppet Master II", "Atmospheric Mana"})
LINEAGE_COPIES = re.compile(r"You can Socket (an|\d+) additional cop(?:y|ies) of each Lineage Support Gem", re.I)
# (MISSING11, U181) real trials a round gives the supports that raise a group's own damage most, where a model counts that damage outside
# Full DPS (missing6.own_damage: Queen's Procession's swarm, the illusions' explosions): search effort, LOW
OWN_TRIALS = 3
# (a support that quickens cooldowns: Cooldown Recovery I / II, 30% / 40% in 27643583's stat sets, Atziri's Impatience 100%; PoB's Full
# DPS doesn't show what it adds to these, so own_rises ranks it as a third more hits: a rank only, its real trial decides)
COOLDOWN_QUICK, COOLDOWN_RANK = re.compile(r"increasing the rate at which those Cooldowns Recover", re.I), 1 / 3
# (a support that makes Attacks faster adds nothing to them: none is hit by your attacks' pace, though PoB's Full DPS reads them so. By
# the 27643583 texts of the supports with an attack or skill speed stat: Rapid Attacks, Cadence, Ferocity, Hit and Run, Rigwald's Ferocity, Rage III)
ATTACK_QUICK = re.compile(r"attack faster|(?:more|higher|granting them) attack speed|(?:significant|increased) skill speed", re.I)
OWN_LIGHT_TRIES = 5  # (the light fill's real trials for one of their sockets, each kept only for a gain: search effort, LOW)
META_TRIALS = 3  # spells per meta gem tried for real (trigger rates show only after a resolve)
# (SEARCH33) Support changes each side group gets per supports step (side_groups / optimize_supports), and how far the
# score must move before a side group whose last full sweep found nothing is swept again (a sweep is ~one what-if per
# offered support: ~200-300 a group)
SIDE_SUPPORT_ROUNDS = 4
# OFF by default until a gate set gives it a verdict (the manager's 19:58, 21 Nov: SEARCH33's ON lead came from the main
# group's supports, no delivered ON build kept a side support, and SEARCH34's pair was lost to the drop):
# POE2_SEARCH_SIDE_SUPPORTS=1 turns it on
SIDE_SUPPORTS = os.environ.get("POE2_SEARCH_SIDE_SUPPORTS", "0") == "1"
# (SEARCHB33 row 4; the manager's ask from FIXUP11's search33) Each pass on a group other than the main (meta, granted
# meta, side) takes a snapshot after its opening settle and goes back to it when the pass ends lower (EPSILON): a guard,
# so a pass never leaves the build below its start at rest. NOT the cause of search33's -100.09 -> -106.69: that start was
# read before any resolve; at rest the build was already infeasible (-1,000,108.76: the test's level-20 Elemental
# Weakness needs Str and Int the build lacks, real PoB POE2T33261) and the side pass lifted it to -105.78, no restore
# needed. The main group's own pass is unchanged (its rebuild keeps its own snapshot). POE2_SEARCH_SUPPORT_PASS_RESTORE=0:
# before.
SUPPORT_PASS_RESTORE = os.environ.get("POE2_SEARCH_SUPPORT_PASS_RESTORE", "1") != "0"
SIDE_RESWEEP = 0.05
# (SEARCH57; GEM61's ask) relevel_added keeps a raised gem unless the score fell past the settle's own noise
# (state.SETTLE_NOISE, 0.1% of DPS): its rule is "no worse", and a level-5 Ferocious Roar on a bare Furious Slam build was
# reverted on a -1.5e-4 path difference that a fresh resolve didn't repeat (GEM61's POE2T10818 / 10819). ON;
# POE2_SEARCH_RELEVEL_NOISE=0 keeps the old EPSILON check
RELEVEL_TOLERANCE = None if os.environ.get("POE2_SEARCH_RELEVEL_NOISE", "1") == "0" else SETTLE_NOISE
# (GEM64; THE USER 4 Dec ~12:20: "why is it picking level 3 skills? it should use the highest skill level that can be paid
# for, whether that cost is in mana, attributes, rage, whatever") relevel_added raises EVERY skill gem (not supports) in
# every player group, the imported / requested main and side skills and the spells in meta groups too, not only the
# groups the search added: each to the highest level the character level and Str / Dex / Int allow (usable_level), kept
# if it can be PAID (no new cost, sustain, attribute, reservation or Spirit deficit: the objective's own deficits, read
# from the build's pools and recovery) and scores no worse (RELEVEL_TOLERANCE); a level that can't be paid steps down
# (bisection) to the highest one that can. OFF until gated: POE2_SEARCH_RELEVEL_ALL=1
RELEVEL_ALL = os.environ.get("POE2_SEARCH_RELEVEL_ALL", "0") == "1"
# (FIX186B; TRAIN186A's FIX REQUEST 18 Dec 22:40, test_gems_the_search_added_are_raised_as_the_attributes_allow, an
# UNDERCOUNT of gem levels) A raise judged "worse" against the score from BEFORE its trial can be a settle drift, not the
# level: on parse-3's bare Furious Slam build (a Bear skill that spends Rage) the Rage -> Bear Endurance (PARSE17
# e96f224ff) -> Ferocious Roar's Endurance bypass -> Rage loop takes ~4 resolves to settle (DPS 79.57 -> 77.92), and at
# rest the build scores -96.598052 at roar level 1 AND 3 (probe POE2T33984); the relevel read level 3 one resolve on
# against the unsettled -96.5776 and kept level 1. So a "worse" raise is put back and the old level resolved the same
# way; if the old level scores no better (within RELEVEL_TOLERANCE), the drop was the settle's and the raise is kept.
# POE2_SEARCH_RELEVEL_SAME_SETTLE=0: as before
RELEVEL_SAME_SETTLE = os.environ.get("POE2_SEARCH_RELEVEL_SAME_SETTLE", "1") != "0"
# The objective's deficit labels that mean "this level can't be paid" (objective.Objective._deficits / deficits): a cost
# a pool can't pay (cost_short), the cost sustain floor, an attribute requirement, a reservation past its pool, Spirit
RELEVEL_PAY_LABELS = ("Skill costs", "Skill cost sustain", "Str requirement", "Dex requirement", "Int requirement",
                      "Spirit", "Life reserv", "Mana reserv", "unreserved")
# (GEM65; MECHB101 via the manager, 4 Dec 17:18) A curse's level has a THRESHOLD value: under the level whose cap
# (skill_curses_cannot_apply_to_targets_above_level, models.CURSE_LEVEL_STAT) reaches the boss's level it lands nothing on
# the boss (models.curse_level_capped), from it the whole curse. _relevel_paid reads the cap PoB gives each level it tries
# (assumptions.curse_level_caps, the build's +levels in it): a payable raise that still can't reach is not kept (it would
# cost for nothing), and a curse left under its reach says so in plain words for the play guide (the level it needs, and
# the attribute / character level / cost that stops it). The level that lifts the cap when no tried level showed it: the
# gemRequirements rows' curseCap where the bridge gives it (SEARCH62's s62-curse), else CURSE_FREE_LEVEL, the game's data:
# cap 0 (none) from gem level 18 on all six capped player curses (Despair, Elemental Weakness, Enfeeble, Repulsion,
# Temporal Chains, Vulnerability; GrantedEffectStatSetsPerLevel 26650308, MECH100; checked: models.py's CURSE_LEVEL_STAT
# comment, the stat's every stat-set row)
CURSE_FREE_LEVEL = 18


def cap_reaches(cap: float | None, boss_level: float) -> bool:
    """(SEARCH62 / GEM65: ONE reach rule for the curse reach check and the relevel step) A curse with level cap `cap`
    (0 or None = none) lands on a boss of `boss_level` (no boss level read: it lands)."""
    return not cap or cap <= 0 or boss_level <= 0 or boss_level <= cap
# (SEARCH57; SEARCHB17's find via the manager) build.score is log1p(DPS) - the floors' penalty (objective.score), so "the
# score moves 5%" is a move of log(1.05) in score units (DPS x1.05, or the same weight of penalty). The old test took 5% of
# the ABSOLUTE score: at a plain 12.0 (DPS ~160k) a side group was swept again only after DPS moved x1.82; at a penalised
# -92 only after x100+; near 0 after any move at all. The new reading changes what the search does, so it is OPT-IN
# until a 3-seed gate pair (the manager's ruling, 3 Dec): POE2_SEARCH_RESWEEP_LOG=1 turns it on; the default is the old one.
SIDE_RESWEEP_LOG = os.environ.get("POE2_SEARCH_RESWEEP_LOG", "0") == "1"


def side_unmoved(score: float, idle: float) -> bool:
    """True when the score has moved less than SIDE_RESWEEP since a side group's last idle sweep (in score units)."""
    if SIDE_RESWEEP_LOG:
        return abs(score - idle) <= math.log1p(SIDE_RESWEEP)
    return abs(score - idle) <= SIDE_RESWEEP * max(abs(idle), 1e-9)


# (SEARCH36; the manager's 03:05 22 Nov, RESEARCH46 R46-1 HIGH, the user's find) A group whose skills' Cost & Reservation
# multiplier is 0 as PoB applies it (the bridge's groups: reservationMultiplier; in the game files exactly Purity of Fire /
# Ice / Lightning and Impurity: checked by RESEARCH46 over all 8,350 GrantedEffects, second source the forum tests and
# PoB's data) reserves nothing for the Spirit its supports add, so the Spirit argument for leaving side groups bare
# (SIDE_SUPPORTS off) doesn't apply to it: free_groups are filled even with SIDE_SUPPORTS off, on every request (the
# user, 22 Nov: "that's not an exploit, that's just how the game is built. It might not be intended, but it's not an
# exploit"; whether it survives 1.0: UNVERIFIED). Their supports by score first (DPS), then, for a socket no support
# raises the score in, the support that raises a defence most and lowers nothing (FREE_DEFENCE_FIELDS); free_notes
# gives the result's plain note
FREE_DEFENCE_FIELDS = ("Life", "EnergyShield", "Mana", "Armour", "Evasion", "LifeRegenRecovery",
                       "EnergyShieldRegenRecovery", "ManaRegenRecovery", "PhysicalMaximumHitTaken", "FireMaximumHitTaken",
                       "ColdMaximumHitTaken", "LightningMaximumHitTaken", "ChaosMaximumHitTaken")
# (SEARCH36; the manager's 02:45 22 Nov, R45-6b) item_spirit_off: an item-granted group PoB reserves Spirit for is
# tried switched off, kept off if that scores higher. OFF until a gate measures it: POE2_SEARCH_ITEM_SPIRIT_OFF=1 turns
# it on. ITEM_SPIRIT_KEPT: the skill-amulet bases it never switches off (the manager: their skills reserve no Spirit in
# the game, the user's rule 21 Nov ~23:58 and MECH-C's c32508b3, while the supports socketed with them do; PoB's
# grantedSkillsHaveNoReservation sits on these three bases in its Data/Bases, checked by grep there; game files UNVERIFIED)
ITEM_SPIRIT_OFF = os.environ.get("POE2_SEARCH_ITEM_SPIRIT_OFF", "0") == "1"
ITEM_SPIRIT_KEPT = frozenset({"Absent Amulet", "Lament Amulet", "Portent Amulet"})
# (SEARCH34; the user, 20 Nov: "having empty support sockets is a HUGE loss in power", corrected: an empty socket is a red
# flag to justify by score, not automatically wrong: Uhtred's Augury, Spirit kept for the other Spirit skills, ...)
# fill_open gives each open socket of each fillable group REAL trials (commit + resolve, the score with every model) of
# its FILL_TRIALS best legal supports by what-if, a 0 or negative what-if included (a resolve-only effect never shows in
# it), FILL_SIDE_TRIALS for a side group; and for each support a group holds, the group without it and its open sockets
# filled (a support whose bonus needs a support count, Uhtred's Augury: "provided exactly two other supports",
# GemEffects UhtredAugurySupport). Empty stays only when it scores higher; open_sockets says why. The manager's 06:58
# ruling: the MAIN group only, given up to FILL_SECONDS of finalize's own (LOW, a time budget, no DPS assumption); what the
# budget leaves untried is said in the result, never dropped silently. Other groups wait (FILL_KINDS): a side group's
# what-ifs all read 0 (its buff or debuff shows only after a resolve), so nothing ranks its candidates yet
FILL_TRIALS = 4
FILL_SIDE_TRIALS = 2
# (SEARCHB49 row 2; THE USER's Ice Shot request, POE2T37298: Ice Shot delivered with one support, one that did nothing, and
# four empty sockets) A support sweep scores every legal support by what-if (about 200, 4 s on a slow build), then runs full
# trials of a few (condition sources, model-valued ones: 2-4 s each) before it puts the first one in. On a slow build every
# such step was cut there: 203 what-ifs and no gain in both its probes, the finish's support sweep and its open-socket fill.
# So a support step that finds the main group's sockets open fills them first, from ONE ranking of the free supports
# (Gems.first_fill): the whole set at once, kept only if the settled score rises, then smaller sets. The sweeps go on from
# there. (coarse_fill.quick_supports is the same idea in the coarse pass, a round of its own that is off by default; its order
# from the game data and its Spirit / attribute reading are used here.) POE2_SEARCH_FIRST_FILL=0: as before.
FIRST_FILL = os.environ.get("POE2_SEARCH_FIRST_FILL", "1") != "0"
# (SEARCHB49 row 2: Gems.next_persistent) how many of a round's persistent offers are really put in before it ends with nothing
# (LOW, a search-effort setting: each is a settle). POE2_SEARCH_PERSISTENT_TRIES=1: the best one alone, as before
PERSISTENT_TRIES = int(os.environ.get("POE2_SEARCH_PERSISTENT_TRIES", "3"))
# (SEARCHB49 row 2; POE2T37387) One persistent skill really put in took that build 38-51 s to settle, in a Spirit step of 33 s: 110 Spirit
# stayed unspent. Where fewer than SPIRIT_FILL_SETTLES real trials fit the step (state.trials_that_fit: what a settle of THIS build
# costs), the spare Spirit is first filled by what-ifs alone, skill by skill, and the whole set settled once: kept if it scores higher
# (Gems.first_spirit). With time enough the rounds go on as before, one skill and its settle at a time. POE2_SEARCH_SPIRIT_FILL=0: off
SPIRIT_FILL = os.environ.get("POE2_SEARCH_SPIRIT_FILL", "1") != "0"
SPIRIT_FILL_SETTLES = 4  # (LOW, a search-effort setting: about the skills a build's spare Spirit holds)
# (SEARCHB49; POE2T37390, THE USER's Ice Shot request) A round tries its offers for real (put in, resolved, read, taken back) and then put the
# winner in and resolved it all over again. There Grim Feast's trial took 20.7 s and won; putting it in was cut 8 s into the second
# 20 s, so the step ended with nothing. The winning trial's settled state is kept (Gems._hold) and put back from its snapshot, 0.5 s.
# POE2_SEARCH_KEEP_WINNER=0: resolved a second time, as before
KEEP_WINNER = os.environ.get("POE2_SEARCH_KEEP_WINNER", "1") != "0"
# (SEARCHB49 row 2; POE2T37397, an Ice Shot request) That search delivered a build with Ice Shot held to 36% of its attacks by
# its Mana cost, no requirement missed. One support swapped for one that moves the cost to Life: x2.7 the DPS, still none missed. A full sweep
# would rank that swap first (state.cap_factor), but the sweep never ended there. So a support step on a main its costs hold back
# first ranks the supports whose game text speaks of a cost, in every socket, and really tries the best two. POE2_SEARCH_COST_SWAP=0: off
COST_SWAP = os.environ.get("POE2_SEARCH_COST_SWAP", "1") != "0"
COST_SWAP_BELOW = 0.9  # (LOW, a search-effort setting: the share of its uses the main pays for, below which the step starts)
COST_SWAP_TRIALS = 2  # (LOW, a search-effort setting: each is a settle)
# (27 Dec, POE2T39636) The finish keeps 20 s for a sweep of every support (inner.finalize_sweep_end), and this step comes first in them. On a
# Spark build that paid for 58% of its casts the first try took 10 s and gave nothing, the second ran into the end, and the sweep never
# began (test_engine_items). So a second try starts only while this share of the step's time is unused; the ones left wait for the next step
COST_SWAP_SHARE = 0.4  # (LOW, a search-effort setting)
COST_WORDS = re.compile(r"(?<!at the )\bcosts?\b", re.I)
FIRST_FILL_PIECE = 48  # (what-ifs a batch: 1 s on that build, 5 s on a slow one)
FIRST_FILL_RANKING = 0.4  # (LOW, a time budget: no further batch once the ranking has had this much of the step's time)
FILL_SECONDS = 90.0
# (SEARCH35) POE2_SEARCH_FILL=0 turns the finalize fill off (FILL_KINDS empty), for a fill on / off gate set on one commit
FILL_KINDS = ("main",) if os.environ.get("POE2_SEARCH_FILL", "1") != "0" else ()
# (SEARCH40; the manager's 24 Nov 17:01 ruling on SEARCH39's step 3) With POE2_SEARCH_SIDE_FILL=1 the side groups join the
# finalize fill: fill_open's REAL trials (commit + resolve: a side group's buff or debuff counts only then), FILL_SIDE_TRIALS
# a socket, within the same fill time, each kept only if the score rises (Spirit counted: a support that leaves Spirit
# short is a hard limit in the score). ON by default since SEARCH41 (the manager, 26 Nov 04:50): SEARCH40's 2b75d gate set
# (--cpu 600 s, 3 seeds an arm) read ON median 41,294 vs OFF 29,584 (x1.40), the fill's own gain in each ON run +0.013 /
# +0.053 / +0.049 ln (kept only if the score rises), and seed 1's lower ON run parted from OFF in the first probe round,
# before finalize (the only place the switch acts): the --cpu clock's load noise, not the fill. "0" turns it off. The
# 21 Nov ruling that turned
# POE2_SEARCH_SIDE_SUPPORTS off rested on what-ifs that read 0, so it doesn't bind real trials
SIDE_FILL_SWITCH = "POE2_SEARCH_SIDE_FILL"


# (SEARCH69; COV76's bt1 / bt2 and COV78's bt01 via the manager 9 Dec 05:37, THE USER's red flag on empty sockets) The
# meta group (Cast on Dodge 1-3 open in all three build tests, "not tried: the fill covers the main group only") and each
# granted meta holding a spell join finalize's fill: fill_open's REAL trials (commit + resolve: a meta support's Energy
# or the triggered spell's damage counts only then), FILL_TRIALS a socket, each kept only if the score rises.
# POE2_SEARCH_META_FILL=0 leaves them out (the old reach)
META_FILL_SWITCH = "POE2_SEARCH_META_FILL"


def pob_error_line(error: BaseException) -> str:
    """(SEARCH72) The line of a PoB error that names what went wrong: the first line holding "error" or "unknown" (the
    bridge's own message), else the first line; the last line is the bridge dispatcher's frame (BUILDTEST3's run.py
    note)."""
    lines = [line.strip() for line in str(error).splitlines() if line.strip()]
    for line in lines:
        if "unknown" in line.lower() or "error" in line.lower():
            return line
    return lines[0] if lines else type(error).__name__


def fill_kinds() -> tuple[str, ...]:
    """The groups finalize's fill covers: FILL_KINDS, the side groups with SIDE_FILL_SWITCH on and the meta / granted
    meta groups with META_FILL_SWITCH on (read at call time)."""
    if not FILL_KINDS:
        return FILL_KINDS
    kinds = FILL_KINDS
    if os.environ.get(SIDE_FILL_SWITCH, "1") != "0":
        kinds += ("side",)
    if os.environ.get(META_FILL_SWITCH, "1") != "0":
        kinds += ("meta", "granted")
    return kinds


SIDE_GAP = ("not tried: a side group's support what-ifs all read 0 (its buff or debuff counts only after a resolve), so "
            "nothing ranks its candidates yet; the fill covers the main group only (the manager's 06:58)")
# (FIXUP9 on main read the 1.0 "exactly N" wording; ROLES8, PERF187's routed gap: the 1.0 game text (game-27491293 GemEffects: UhtredAugurySupport "as long as exactly two
# other Support Gems are Supporting the Skill", UhtredOmenSupport "exactly one other Support Gem", UhtredExodusSupport "no
# other Support Gems") matched nothing, so no 1.0 Uhtred group said why its sockets stay open) both wordings, 0.5 and 1.0
COUNT_RULE = re.compile(r"(?:provided|as long as) (?:exactly (\w+)|no) other support(?:s|\s+gems?)?\b", re.I)
# Moves per round of the main group's supports that get a real trial, the next when one turns out worse. The what-if
# doesn't resolve conditions: Exploit Weakness ("more Damage against enemies with Broken Armour but preventing them from
# Breaking Armour themselves", GemEffects) kept the armour break it takes away, ranked first at +0.20 every round, failed
# its trial every round, and with one trial a round no other support was ever tried: gate 4's 2b75d kept its starting
# supports all run (x1.91, POE2T351; x2.86 when gear made the armour break, POE2T350)
MAIN_TRIALS = 3
# A move whose trial failed is tried again once the score has moved this far (ln units: 10% of the goal) since it
# failed, with the group's gems unchanged. Keyed on the exact score, other steps' small changes cleared the memory every
# round, and Deliberation ("move slower while using them, but granting more damage", GemEffects) failed every round of
# gate 4's 2b75d (reverts supports 6-17 per task, POE2T358/359)
RETRY_MOVE = math.log(1.10)
# (SPEED9, the manager's 28 Nov ruling; THE USER's search order, 26 Nov: "weighting the next pick ... so long as it's not
# just picking the same things over and over") NO REPEATS in a supports round's real trials, OFF until gated: once a
# trial "A -> B" turns out worse on our score, the other moves that add B's family (support_family: the name without
# its tier I-IV) go to the END of the trial order, in their own order; never dropped. The memory is the group's, like
# `failed`: it holds while the group's gems are unchanged and the score is within RETRY_MOVE of where B lost. SPEED8's
# current-code probes (rel_rerank.py, research/adaptive-search-data.md "Offline"): our best swap comes at trial 2 instead
# of 7 on Spark (example 14; the screen's top 6 add Biting Frost I / II from three slots, all lose), the first non-loss
# at trial 2 instead of 5 on Ice Shot (example 16) and 12 instead of 16 on 2b75b; 2b75c / d / e unchanged. Keying on the
# slot taken out instead made Spark worse (7 -> 8). (SEARCH44's fitted b(gem) would tell a gem's loss from its slot's,
# 2b75e's Concentrated Area: +0.302 from one slot, -0.092 from another; it lives only inside one rescore call today)
NO_REPEAT_SWITCH = "POE2_SEARCH_NO_REPEAT"
# the main group's real trials this task: tried, lost, gained, the trial number of the first gain, and (ON) the trials
# the rule gave another move than the screen's next
NO_REPEAT_TALLY = {"trials": 0, "losses": 0, "gains": 0, "first_gain": None, "deferred": 0}
TIER = re.compile(r"\s+(?:I|II|III|IV)$")


def no_repeat_on(env=os.environ) -> bool:
    return env.get(NO_REPEAT_SWITCH, "0") == "1"


def support_family(name: str) -> str:
    """A support's family for the no-repeat rule: its name without the tier ("Biting Frost II" -> "Biting Frost")."""
    return TIER.sub("", name.strip())


def defer_lost(moves: list, lost) -> list:
    """(SPEED9) The trial order with every move that adds a family in `lost` moved to the end, both parts in their own
    order; nothing dropped. A move is (slot, gem name)."""
    if not lost:
        return list(moves)
    keep = [m for m in moves if support_family(m[1]) not in lost]
    return keep + [m for m in moves if support_family(m[1]) in lost]


META_GEMS_TRIED = 2  # meta gems tried, those the build feeds most Energy first
# A spell triggered less often than this can't pay through its own damage; what PoB counts of it besides (a buff it
# grants, at full) would be the only gain: such a meta group isn't kept (Profane Ritual at 0.0001 triggers/s gave +4%)
# (SEARCH38) meta_main_round: the main spell inside Cast on Critical / Elemental Ailment, fed by a skill you use
META_MAIN = os.environ.get("POE2_SEARCH_META_MAIN", "0") == "1"
META_FEEDER_LABEL = "auto: meta feeder"
META_MIN_RATE = 1 / 30
# Spells per meta gem the search tries. A meta gem's spells and supports share its sockets (SUPPORT_SLOTS): assumed, the
# cautious reading (PoB doesn't limit it); three spells leave two sockets for supports.
META_SPELLS_MAX = 3
ATTRIBUTES = {"str": "Str", "dex": "Dex", "int": "Int"}


def is_kalguuran(name: str) -> bool:
    return name.lower() in {n.lower() for n in KALGUURAN_SUPPORTS}  # (PoB writes "Fist Of Kalguur", the notes "of")


def kalguuran_limit(character_level: int) -> int:
    """How many Kalguuran supports a character of this level may use (KALGUURAN_LIMITS)."""
    return next((n for level, n in KALGUURAN_LIMITS if character_level >= level), 0)


def highest_usable_level(levels: list[dict], attributes: dict[str, float], character_level: int) -> int | None:
    """The highest gem level whose character level and Str/Dex/Int requirements (bridge
    `gemRequirements`) the build meets, or None. A level-20 Elemental Conflux needs character level
    90 and 157 Intelligence; offering only level 20 made every Spirit skill a requirement deficit."""
    best = None
    for entry in levels:
        if entry["levelRequirement"] <= character_level and all(
                entry[key] <= attributes.get(key, 0.0) for key in ATTRIBUTES):
            best = entry["level"] if best is None else max(best, entry["level"])
    return best
SHORTLIST = 40
SUPPORT_REBUILD = os.environ.get("POE2_SUPPORT_REBUILD", "1") != "0"  # rebuild_main on; POE2_SUPPORT_REBUILD=0 for an A/B run
REBUILD_SEEDS = 3  # rebuild_main: the sweep's best new supports each tried as the seed of a rebuilt set
REBUILD_POOL = 24  # and the sweep's best names the rebuild fills the other slots from
REBUILD_DRAW = 6  # each task draws its REBUILD_SEEDS seeds from the sweep's best REBUILD_DRAW new names with its own rng:
# with the top 3 for every task, 2b75b's five lines all ended on one Scouring Flame set (676K, POE2T649) and none found
# the Chaos Mastery line an earlier run reached (1.39M, POE2T638)
DISCOVERY_TRIALS = 3  # supports tried for real per round because they could turn a condition on
# (SEARCH47; the manager's ruling 29 Nov 03:30, from SEARCH46's settle audit: one-settle readings decided against the
# at-rest reading only in the support step, 2b75e 9 of 204 pairs (all Gems.discover's trial commits, some large),
# 2b75b 1 of 108, none in gear / tree / jewels / curses / marks / meta gems) the support step's real trials (discover's
# trial score, the tries' keep / revert) read the build at rest (Search._rest_rescore: the finish's rule). OFF by default
# until gates show it (POE2_SEARCH_SUPPORT_REST=1); its cost (reads, seconds) is in the support census ("rest").
SUPPORT_REST = os.environ.get("POE2_SEARCH_SUPPORT_REST", "0") == "1"
# (SEARCH68; MECHD22's find, the manager 9 Dec 00:42) A meta group's support trials read one settle against the build's
# score as the last step left it (SUPPORT_REST leaves meta groups out). The player-time ledger (Assumptions.main_time_only)
# reads time lines from the LAST models() pass, so after a commit that brought a new time line (a gear / ascendancy / meta
# step's, one resolve each) the baseline is a round behind and every one-settle trial meets a stale score: MECHD22's
# probes POE2T16801-16805 (Boneshatter's Cast on Dodge + catch-up lines) lost every trial and the round dropped its
# shortlist (the gap 0.011 score). With this switch the build is settled to rest (Search.settle_still) before a meta
# group's first supports round in each supports step and after each kept move there. "0" = the old reading.
META_SUPPORT_SETTLE_SWITCH = "POE2_SEARCH_META_SUPPORT_SETTLE"


# (ROLES15; PERF187's run1 proof POE2T33782, THE USER: "the search keeps the time asked") The supports step watches its
# deadline INSIDE a round, not only between rounds: one supports_round (a full sweep's what-if, the hooked rescore,
# discover's and the Energy scouts, up to MAIN_TRIALS / META_TRIALS real trials, PAIR_SEED's pairs) never looked at the
# clock, and optimize_supports settled each next group before its check. A task whose FIRST step is the supports step (a
# line resumed at "supports", Search.blocks) has no hard stop yet (Search.step arms Build.stop_at once a step has finished),
# so nothing cut it: round 4's three tasks ran 86-128 s past their 75 s deadline. Now no new trial, scout, pair or rescore
# starts past the window (Gems.support_deadline, set by optimize_supports / refill_main_supports / fill_granted_supports);
# what a round kept before that stays (the best found so far). "0" = the old checks only between rounds.
SUPPORT_DEADLINE_SWITCH = "POE2_SEARCH_SUPPORT_DEADLINE"


def support_deadline_on() -> bool:
    """(ROLES15) Read at call time, so a gate arm or a test sets it."""
    return os.environ.get(SUPPORT_DEADLINE_SWITCH, "1") != "0"


# (ROLES15) The what-if batch itself (Build.gem_deltas: one engine call, then the hooked rescore) can't be cut once begun:
# on run1's own late state (real PoB POE2T34848) a full sweep's 219 cases took ~24 s, so a 20 s window still ended 3.9 s
# late. So a batch starts only when it is expected to end inside the window: its cases x this process's seconds a case,
# a running mean of the batches timed so far (halfway to each new reading; a PoB worker process runs many tasks, so the
# reading carries across them). Before the first reading a batch runs.
WHATIF_SECONDS: list = [None]
# (ROLES15) The same for one real trial (commit + resolve, its keep or take-back) and one scout (discover's / the Energy
# scouts': no skill choice, so cheaper): run1's late state (POE2T34850's profile) spent ~30 s of a 40 s round in three
# real trials, a commit's resolve 4.3 s on average and the skill choice inside it 9.7 s, so a trial begun just inside the
# window ended up to ~20 s past it. Each starts only when its kind's reading fits what is left. The reading is a
# decaying HIGH-WATER mark (the larger of a new trial's seconds and TRIAL_DECAY x the reading), not a mean: the same
# state's trials took 3.6-22 s (POE2T34853-34854; the long ones choose the skill again inside the resolve), and a mean let
# a 20 s trial start with 13 s left. Stopping early costs no time: the pass's later steps (tree, jewels, ...) run to the
# same deadline.
TRIAL_SECONDS: dict = {"trial": None, "scout": None}
TRIAL_DECAY = 0.95  # (per trial: the long ones come back every round, POE2T34853-34854)
# (ROLES17, AUDIT106 A67-481, an UNDERCOUNT of support trials) the readings live as long as the worker process, which
# runs many tasks, and only a trial that RUNS moved them: one 22 s trial shut every later support trial, pair and rebuild
# out of any window with less than that left, on any build, for good. A window that turned a trial, a scout or a what-if
# batch away on its reading alone (its own time not yet up) and timed none of that kind itself now halves that reading as
# it closes, so a slow one costs a few short windows at most, then the next one is tried and timed again.
SKIP_DECAY = 0.5
TIMED: dict = {}  # ({kind: how many this process has timed}: support_window's "timed none of that kind itself")


def note_trial_seconds(kind: str, seconds: float) -> None:
    """(ROLES15) Fold one timed real trial ("trial") or scout ("scout") into TRIAL_SECONDS (a decaying high-water mark)."""
    if seconds < 0:
        return
    TIMED[kind] = TIMED.get(kind, 0) + 1
    held = TRIAL_SECONDS.get(kind)
    TRIAL_SECONDS[kind] = seconds if held is None else max(seconds, TRIAL_DECAY * held)


def note_whatif_seconds(cases: int, seconds: float) -> None:
    """(ROLES15) Fold one timed what-if batch into WHATIF_SECONDS."""
    if cases <= 0 or seconds < 0:
        return
    each = seconds / cases
    TIMED["whatif"] = TIMED.get("whatif", 0) + 1
    held = WHATIF_SECONDS[0]
    WHATIF_SECONDS[0] = each if held is None else 0.5 * (held + each)


def meta_support_settle_on() -> bool:
    """(SEARCH68) Read at call time, so a gate arm or a test sets it."""
    return os.environ.get(META_SUPPORT_SETTLE_SWITCH, "1") != "0"


# (SEARCH69; MECHD22's "+0.019 taken back", the manager 9 Dec 04:45) The small real gains MECHD22 saw "taken back" in a
# meta round (Fire Attunement / Boundless Energy +0.019) were Gems.discover's / energy_trials' SCOUTS: each is committed,
# read and always taken back by design, and its reading joins the round's options; the round then keeps its best one
# move (Living Lightning II +1.27) and the small gains stay on the shortlist for the next rounds. What WAS lost: a scout's
# real reading sat beside the move's what-if, and the higher of the two ranked it, so a scout that lost for real (Fiery
# Death: what-if +2.0, real -0.135) took one of the round's real trials again. With this switch a scouted move ranks on
# its real reading only, a scout that lost is remembered as failed (RETRY_MOVE), and the next rounds' scouts skip it.
WEAVER_TRAP = "Weaver's Trap"  # (META1: Gems.weaver_round)


def is_trap_gem(gem: dict) -> bool:
    """(META1) A trap skill gem Weaver's Trap can hold (not a Meta): the overlay's ThrowsTrap type, or the 1.0 preview
    rows' trap weapon / tag (builder/preview/gems.json carries no ThrowsTrap)."""
    types = set(gem.get("skillTypes") or [])
    return "Meta" not in types and not gem.get("support") and (
        "ThrowsTrap" in types or "TrapTool" in (gem.get("weaponTypes") or []) or "trap" in (gem.get("tags") or []))
# (SEARCH69) Totems whose spirits use a socketed Attack (Gems.attack_totem_round), with the weapon types the Attack must
# list (the gem's text: "Each warrior uses a socketed Mace Skill"); the excluded skill types are PoB's
# SupportAncestralWarriorTotemPlayer excludeSkillTypes (act_str.lua ~536)
# (MISSING6, O8) Mortar Cannon holds Grenade Skills (SupportMortarCannonPlayer's requireSkillTypes; a Cooldown is no bar
# there, GRENADE_TOTEM): before, no search tried it, and one named as the main got no Grenade. A second Grenade is tried in
# it too, up to GRENADES_MOST; missing6.cannon prices the cooldown it adds and the cannon's shared firing time
ATTACK_TOTEMS = {"Ancestral Warrior Totem": {"One Hand Mace", "Two Hand Mace"}, "Mortar Cannon": {"Crossbow"}}
GRENADE_TOTEM, GRENADES_MOST = "Mortar Cannon", 3
ATTACK_TOTEM_EXCLUDED = {"Meta", "HasUsageCondition", "Cooldown", "Channel", "Triggered", "Persistent", "UsedByProxy"}
ATTACK_TOTEM_TRIALS = 3  # Attacks tried for real, the what-if's best first
# (SEARCH70) totem_round also tries a main Mace Attack socketed in Ancestral Warrior Totem (Gems.attack_totem_proposal);
# "0" = the old round (only a named totem main gets its Attack)
ATTACK_TOTEM_PROPOSE_SWITCH = "POE2_SEARCH_ATTACK_TOTEM_PROPOSE"

SCOUT_REAL_SWITCH = "POE2_SEARCH_SCOUT_REAL"


def scout_real_on() -> bool:
    """(SEARCH69) Read at call time. "0" = the old ranking (a scout's reading beside the what-if, the higher wins)."""
    return os.environ.get(SCOUT_REAL_SWITCH, "1") != "0"


# (SEARCH70; BUILDTEST1's bt02 (Living Lightning II and Lightning Penetration on a no-Lightning Ice Nova) and COV80's bt3
# (Living Lightning II 0 on Frost Darts) via the manager 9 Dec 08:56: "rank on the corrected number, never keep a 0-score
# support when a scoring one exists") PoB's what-if counts Living Lightning's 1,533.8 entry that our models replace with 0
# after a resolve, so it ranks first; its real trial then reads 0, and supports_round KEPT a move that was "not worse",
# so a 0 filled an empty socket and the next round's failed memory (keyed by the group) was gone. With this switch a real
# trial into an EMPTY socket must gain (> EPSILON) to be kept: a 0 is a lost trial (remembered in `failed`) and the round
# goes on to its next move; a swap of a held support keeps the old rule (a tie may stay). And finalize's fill
# (fill_open) first takes out each support worth nothing (the group scores no lower without it: a dead support) and
# fills its socket from real trials; it goes back only if nothing scores higher; its fill tries past the what-if's best
# FILL_TRIALS while each batch finds nothing and time is left (up to FILL_MAX_TRIALS). "0" = the old rules
SUPPORT_STRICT_SWITCH = "POE2_SEARCH_SUPPORT_STRICT"
FILL_MAX_TRIALS = 12  # real trials one open socket may take in finalize's fill, in batches of its FILL_TRIALS (search effort, LOW)
# (FINALIZE12; THE USER 14 Dec ~15:10: "it didn't even bother with supports for a bunch of other skills"; the manager's
# FINALIZE12 brief (2)) data/results/20261214-143729-run1.json: finalize's fill spent its 251 s window on the main group, so
# SEVEN side groups (Sandblast, Cast on Charm Use, Raise Shield, Into the Breach, Tamed Companion, Blasphemy, Hand of
# Chayula) were delivered with 33 empty sockets, "the fill's time ran out: not tried N socket(s) at all". THE LIGHT SUPPORT
# FILL (Gems.light_fill), as FINALIZE11's light gear form: after the full fill, every open socket it didn't decide gets a
# cheap ranking of its legal supports and ONE real trial of the top pick (commit + resolve, so a side group's buff counts),
# kept when the build scores no lower and no shortfall grows. The ranking: a main / meta / granted group's one what-if batch;
# a side or free group's none (its what-ifs all read 0, SIDE_GAP; a batch costs one evaluation per legal support, ~0.36 s
# each in run1's fill: minutes over 33 sockets), so _side_ranked's order: the supports a model values past PoB first, then
# PoB's order. It runs whatever the time left (every socket reached), in its own trace rows "light supports", a required
# tail step whose measured seconds the reserve holds (tail_costs.STEPS). A pick that adds nothing is still a pick (it scored
# no lower: the brief's rule), and its real DPS change is said in the group's "Not finished" row. LOW: one trial a socket is
# a search-effort setting. POE2_SEARCH_LIGHT_SUPPORTS=0: off (before)
LIGHT_SUPPORTS = os.environ.get("POE2_SEARCH_LIGHT_SUPPORTS", "1") != "0"
# (FINALIZE12; the manager's ruling 15 Dec 21:40 (1): "up to 3 real trials per open socket (side groups too) ... A socket
# stays empty ONLY when every tried option scores lower, and its row says so with the numbers". POE2T28104 left 14 sockets
# open on ONE trial each (Amanamu's Tithe / Arbiter's Reach, -0.0% DPS, scored lower))
LIGHT_SUPPORT_TRIES = 3
# (FINALIZE12, the same ruling: "find why Amanamu's Tithe ranks first ... prefer a pick that costs nothing extra") A side
# group's what-ifs all read 0, so _side_ranked fell to PoB's order, which is alphabetical here: Amanamu's Tithe and
# Arbiter's Reach first, both LINEAGE supports, the only supports with a real price (context.gem_price: an ordinary gem is
# 0, "found"). WHY they scored lower is UNVERIFIED: the score has no money term (build.spent() only gates the budget),
# and PoB's entry for Amanamu's Tithe (vendor/PathOfBuilding-PoE2 sup_str.lua) has no cost multiplier, only
# chance_%_to_gain_abyssal_modifier_on_minion_death, so neither price nor Mana / Spirit cost explains a -0.0% DPS loss
# (a resolve's small move past EPSILON is one candidate); the open-socket reason now gives each trial's score change.
# Still, a pick that adds nothing should spend nothing (the manager: "prefer a pick that costs nothing extra"): among
# equal what-ifs and equal model flags, a light pick that costs nothing comes first (gem_cost, PoB's order kept within).
# POE2_SEARCH_LIGHT_FREE_FIRST=0: PoB's order (before)
LIGHT_FREE_FIRST = os.environ.get("POE2_SEARCH_LIGHT_FREE_FIRST", "1") != "0"
# (FINALIZE12 round 3 (2); the manager 15 Dec 23:10: "when Spirit is short, try supports that reserve no Spirit first,
# so the 3 trials don't all hit the same wall") POE2T28105: Cast on Charm Use (10 Spirit reserved, 2 spare) and Tamed
# Companion's light trials (Boundless Energy I / II, Energy Retention, Biting Frost II: PoB manaMultiplier 15-20) all
# scored -8.75 at +0.0% DPS. POE2T28108's per-support trace (scratch/finalize12/tools/probe_da.py, real PoB): the -8.75
# is NOT Spirit. Score 11.7883 -> 3.0383 = -8.75 exactly, with an Int requirement shortfall of 0.05 and Spirit unchanged
# (2 spare; Cast on Charm Use's reservation stayed 10 with each 15-20 multiplier, why UNVERIFIED); only Mysticism I
# (flat Spirit 15) hit Spirit there (reserved 10 -> 25, spare 2 -> -13). The Int wall (POE2T28109 + PoB's source): a
# support gem's own requirement is 0 in PoB; CalcSetup's "Support Gems" requirement is 5 Str / Dex / Int per socketed
# red / green / blue support over every group (PoB CalcSetup "Support Gems"; the game's own rule not checked here:
# UNVERIFIED), so a blue support that takes 5 x the blue total past the build's Int grows "Int requirement". So the
# light fill now tries first the supports that hit neither wall (Gems._reservation_adders): no flat Spirit cost on a
# Spirit-reserving group, and its colour's support total with it (bridge.supportReservation) within the build's
# attribute. It reorders only; the others are still tried after them. POE2_SEARCH_LIGHT_SPIRIT_AWARE=0: off (before)
LIGHT_SPIRIT_AWARE = os.environ.get("POE2_SEARCH_LIGHT_SPIRIT_AWARE", "1") != "0"
# (ROLES4, POE2T28929, THE USER's run1: an UNDERFILL) a support's flat Spirit cost is a wall wherever it passes the build's
# spare Spirit, not only on a group that already reserves Spirit. POE2_LIGHT_SPIRIT_ANY=0: before.
LIGHT_SPIRIT_ANY = os.environ.get("POE2_LIGHT_SPIRIT_ANY", "1") != "0"
# (FINALIZE12; THE USER via the manager, 15 Dec 23:25: no skill is pure utility, "it still needs a full set of supports":
# every group ends with every socket filled, never one left empty while any support fits) When none of a socket's
# LIGHT_SUPPORT_TRIES trials scores no lower, the light fill puts in the best-scoring tried pick that grows no shortfall
# (a hard limit such as Spirit: such a pick doesn't fit), else the first of the remaining legal supports, in the same
# order, that grows none (within the fill's window). A socket stays empty only when no legal support fits; its row
# names the picks put in at a lower score with their numbers. POE2_SEARCH_LIGHT_FULL_SET=0: the score rule alone (before)
LIGHT_FULL_SET = os.environ.get("POE2_SEARCH_LIGHT_FULL_SET", "1") != "0"
# (ROLES2, AUDIT97 A67-316) LIGHT_FULL_SET's forced pick: a free support before a priced one (the score has no money
# term), then the best score; the fallback past the ranked trials keeps the best fit of up to LIGHT_SUPPORT_TRIES more
# trials after the first that fits, not the first. "0": before (the best score among the ranked fits; the first fit)
LIGHT_FORCED_BEST = os.environ.get("POE2_SEARCH_LIGHT_FORCED_BEST", "1") != "0"
# (FINALIZE12, A/B POE2T28103: the ON arm's finalize ran 50+ min on one core and was stopped (no result). light_fill's
# per-group loop re-read the open count after each kept pick; a pick that doesn't take a socket (the group as set holds
# the same gems: PoB or set_group drops it) left the count as it was, so the same pick was "kept" again without end, with
# the build's stop disarmed. Now a pick must take a socket (else it is undone, named, and the group stops), a group gets at
# most its open count of picks, and the whole fill has this cap of wall seconds (LOW, a safety bound, not a rate: what
# it leaves open is said per group, as before)
LIGHT_SUPPORT_MAX_SECONDS = float(os.environ.get("POE2_SEARCH_LIGHT_SUPPORT_MAX_SECONDS", "300"))
# (ROLES1; THE USER via the manager, 15 Dec ~23:15: "sounds like you need to re-evaluate what's considered a damaging
# skill"; builder/search/roles.py) A side / free group's light supports are ranked by the group's ROLE (Gems.light_role):
# its damage (a what-if batch on the score while its damage or its triggered spell is in Full DPS), its defence (a what-if
# batch on these fields, the summed relative rise; Block added to FREE_DEFENCE_FIELDS for a blocking skill), or its buff
# (the supports whose text names the group's own keywords first). A batch covers at most ROLE_WHATIF_MAX options, the
# most relevant first (~0.36 s an option in run1's fill; LOW, a search-effort cap). POE2_SEARCH_ROLES=0: FINALIZE12's order
ROLE_WHATIF_MAX = 20  # (POE2T28909: 40 a socket took the light window; now 20 once a group)
# (ROLES16, THE USER 19 Dec on SEARCHB37's "every legal support lowers the score: each adds Mana cost": an UNDERCOUNT of
# side-group fills) role_ranked's damage batch (Build.gem_deltas) ends its real model trials with Search.settle, a
# different settle route from the commit's resolve that a pick is then read with. On SEARCHB37's f9 state (POE2T34859)
# the batch left the survive floors 0.55 of score lower than the commit's settle reads the SAME build: a no-change commit
# of Sword Slash's group read -0.5499, the very figure every side pick was refused at ("the score fell"); no pick's Mana
# moved the score (the main's Mana cut held x1.0 through every side pick). Now the ranking is a pure read: the build, its
# conditions and assumptions are put back as they were before the batch (put_incumbent's state).
# POE2_ROLE_RANK_RESTORE=0: before.
ROLE_RANK_RESTORE = os.environ.get("POE2_ROLE_RANK_RESTORE", "1") != "0"
# (ROLES1; Gems.seed_unfed_spell's note) a granted meta whose Energy reads 0 still gets the best-fitting spell, so a later
# round can see what feeding it is worth. POE2_SEARCH_ROLE_SEED_SPELL=0: left empty (before)
ROLE_SEED_SPELL = os.environ.get("POE2_SEARCH_ROLE_SEED_SPELL", "1") != "0"
# (ROLES1; POE2T28908) the share of the light supports' window the finished build's granted-meta round may take (no
# support sweeps there: the light fill fills its sockets). Its full sweeps took the whole window and left 21 sockets of
# four groups untried. LOW, a search-effort share
ROLE_SEED_SHARE = 0.25
ROLE_DEFENCE_FIELDS = FREE_DEFENCE_FIELDS + ("BlockChance", "SpellBlockChance")


# (SEARCH70; MECHD24's mana-cap headline, mechd-r10 908f91395, via the manager 9 Dec 08:56) With the cost cut in the
# headline, a gem level's gain is no longer monotonic on a Mana-starved build: a higher level's cost cuts the main
# skill's paid share, so the top level can score LOWER than the gem's own while a level between scores no lower.
# _relevel_paid stopped at the first "worse" (and never looked below a worse top). With this switch the bisection goes on
# past a worse level: the highest level in (own, top) that is paid and scores no lower than the gem's own is kept (the
# levels that score no lower form one interval from the own level up when the gain rises then falls). "0" = the old stop
RELEVEL_NONMONO_SWITCH = "POE2_SEARCH_RELEVEL_NONMONO"


def relevel_nonmono_on() -> bool:
    """(SEARCH70) Read at call time; "0" = the old bisection (a worse level ends it)."""
    return os.environ.get(RELEVEL_NONMONO_SWITCH, "1") != "0"


# (SEARCH71; COV80 bt6 (aa): delivered at 40.01 of 40 divine, the relaxation 'raise the budget to 40.01': gear 39.997 +
# a 0.017-div Doedre's Undoing, a real overrun of 0.014, not a rounding) A build that ends over its budget gives back its
# priced supports first: Gems.budget_guard takes out the one whose removal costs the least score (real trials), one at a
# time, until the budget holds or none is left. An overrun still left is gear's (SEARCHB24's trade-down): said in the
# result. POE2_SEARCH_BUDGET_GUARD=0: old.
BUDGET_GUARD = os.environ.get("POE2_SEARCH_BUDGET_GUARD", "1") != "0"
BUDGET_GUARD_MAX = 4
# (SEARCH72) undead minions tried for real with Sacrifice for a corpse main (Gems.corpse_pair_option): search effort, LOW
CORPSE_PAIR_TRIALS = 3  # (supports taken out at most; LOW, a search-effort setting)


# (FINALIZE1; BUILDTEST7 F3, 11 Dec: bt3's Arc and bt4's Earthquake delivered with 5 empty support sockets, each support
# "+17.5% (it costs: Movement speed)", while on the DELIVERED build Elemental Focus is +16.7% DPS with every shortfall
# unchanged (POE2T20659; bt4's Heavy Swing +27%, POE2T20661). finalize's fill judged the group BEFORE Gear.fill_empty put
# the filler boots in, and the late fill (fill_open(unseen=True)) retried only groups whose GEMS changed, so the verdict
# read on the build before stood as the reason.) Now each fill-log entry keeps the gear it was judged on (fill_stamp); the
# late fill retries a group whose gear changed since, and open_sockets never states a verdict read on other gear.
# POE2_SEARCH_FILL_STALE=0: the old fill log
def fill_stale_on() -> bool:
    """(FINALIZE1) POE2_SEARCH_FILL_STALE, ON by default (a correctness fix): "0" gives the old fill log."""
    return os.environ.get("POE2_SEARCH_FILL_STALE", "1") != "0"


def entry_levels(build: Any, names: list[str]) -> dict[str, int]:
    """(SEARCHB50) {skill gem: the level it goes in at} (Gems.entry_level), one engine call for the names not read yet."""
    known = build.__dict__.setdefault("_entry_levels", {})
    if missing := [n for n in dict.fromkeys(names) if n not in known]:
        try:
            found = build.call("gemRequirements", names=missing, maxLevel=GEM_LEVEL)["gems"]
        except (KeyError, TypeError, AttributeError):  # (a stand-in build without the call)
            found = {}
        character = getattr(getattr(build, "ctx", None), "level", None)
        for name in missing:
            rows = found.get(name) or []
            fits = [r["level"] for r in rows if character is None or r["levelRequirement"] <= character]
            known[name] = max(fits, default=1) if rows else GEM_LEVEL
    return {n: known[n] for n in names}


def entry_level(build: Any, name: str) -> int:
    """entry_levels for one gem."""
    return entry_levels(build, [name])[name]


def support_strict_on() -> bool:
    """(SEARCH70) Read at call time; "0" = the old rules (a tie kept in an empty socket, no dead-support pass)."""
    return os.environ.get(SUPPORT_STRICT_SWITCH, "1") != "0"


# The item-granted skills a probe found the build's score uses beyond the main skill, Full DPS and chosen press rates
# (Search.fit_buttons sets it on the build: e.g. a staff's Unleash Empowering the main spell, a Sigil of Power): pressed
# skills, so buttons (THE USER, 14 Nov: "Count it if used"; AUDIT32 A32-1)
USED_ITEM_SKILLS = "used_item_skills"
ITEM_PRESSES = "item_presses"  # (models.ITEM_PRESSES, MECHC21: {skill: (uses a second, how)}, set by Assumptions)


# (SEARCH44; THE USER, 27 Nov ~10:45: "melting maelstrom should probably count as an active button press since it directly
# contributes to damage ... if there are any [other flasks], they should count toward the number of buttons as well";
# memory poe2-build-priorities: damage flasks are buttons, flasks drunk only for recovery stay free) A flask whose DAMAGE
# the build counts is one button, named "Flask: <name>", in Gems.buttons (the search's cap) and in the result's
# constraints.player_buttons (facts "damageFlasks"). Found by the damage model's derived input with a value above 0 in the
# build's assumptions: Melting Maelstrom's pulses (models.maelstrom_inputs, fn "maelstrom"; its model reads only a flask
# slot that is switched on, the bridge's flaskOff). Which other flasks add damage is MECH-C's list (MECHC70), to be added
# here as it lands: until then only Maelstrom is matched. (MECHD27: stale; MECH-C's list landed as flasks.damage_flasks_of
# (SEARCH47, damage_flask_buttons below): a flask's own damage line, Blood of the Warrior's Rage, and the build lines a
# drink turns on ("during any Flask Effect": the ring prefixes SpellDamage / CastSpeedDuringManaFlaskEffect1-6 and
# others). Checked: every flask-domain Mods row with a damage-dealing stat (26650308): Melting Maelstrom's nova
# (UniqueFlaskDealChaosDamageNova1), two self-damage rows, and PhysicalDamageOnFlaskUseUniqueFlask9 /
# IncreasedDamageOverTimeDuringFlaskEffectUnique__1, which no unique in PoB's Data/Uniques carries (UNVERIFIED in game:
# poe2db not checked).)
DAMAGE_FLASK_INPUTS = {"maelstrom": "Melting Maelstrom"}  # (a derived input's fn: the flask it is the damage of)
DAMAGE_FLASK_PREFIX = "Flask: "


def damage_flask_buttons(mods: list[dict] | None, rows: list[dict] | None = None) -> list[str]:
    """The damage flasks the build counts, as buttons: the assumptions' DAMAGE_FLASK_INPUTS derived inputs above 0, and
    (SEARCH47) MECH-C's flasks.damage_flasks_of rows (`rows`: equipped, pressed, switched-on flasks whose drink adds
    damage: their own line, Blood of the Warrior's Rage, or a build line it turns on, "during any Flask Effect"). A
    row's flask that a derived input models is decided by that input alone (Melting Maelstrom with no Mana spent deals
    nothing: 2b75b, where damage_flasks_of lists it with no measured number); a row measured at no DPS is free; an
    unmeasured one counts (MECHC71's rule, the manager 27 Nov)."""
    names, modelled = [], set()
    for mod in mods or ():
        if mod.get("kind") == "Derived" and mod.get("fn") in DAMAGE_FLASK_INPUTS:
            modelled.add(DAMAGE_FLASK_INPUTS[mod["fn"]])
            if (mod.get("value") or 0) > 0:
                name = DAMAGE_FLASK_PREFIX + DAMAGE_FLASK_INPUTS[mod["fn"]]
                if name not in names:
                    names.append(name)
    for row in rows or ():
        dps = row.get("dps")
        # (MECHC86 / SEARCH55; THE USER, 29 Nov ~08:45, LANE_RULES "OWN-LINE DAMAGE FLASKS ALWAYS COUNT AS BUTTONS": a
        # flask whose OWN line deals damage or adds Rage (Melting Maelstrom, Blood of the Warrior) counts whenever the build
        # picks it, whatever it measures and whatever its recovery: MECH-C's damage_flasks rows mark it "own")
        own = bool(row.get("own"))
        if not row.get("name"):
            continue
        if not own and (row["name"] in modelled or (isinstance(dps, (int, float)) and dps <= 0)):
            continue
        if row.get("counts") is False and not own:
            continue  # (SEARCH48: drunk anyway for its recovery, flask_recovery_need: free; never an own-line flask)
        name = DAMAGE_FLASK_PREFIX + str(row["name"])
        if name not in names:
            names.append(name)
    return names


# (SEARCH48; THE USER, 29 Nov ~05:05, card "Free if needed anyway": "a flask drunk anyway for recovery is free even if it
# turns on a damage line; it counts only when drunk for the damage") A damage flask whose damage is a build line its
# drink switches on ("during any Flask Effect": damage_flasks_of's "turns on '...'" reasons) is free when the build's own
# recovery rows need its recovery: with the flask's slot off (its recovery gone, PoB's and ours), either
#  - a pool's skill costs are no longer fully paid by the build's other recovery (objective.SUSTAIN_POOLS' share below
#    RECOVERY_NEED_SHARE) and the flask raised that share: the pool runs down, so the player drinks it to pay costs; or
#  - the request sets a recovery floor (floors.recovery, "Recovery vs boss damage %") and the build's recovery against
#    the boss falls below it without the flask, and the flask raised it.
# MEDIUM: "needed" is read at the fight's steady rates (the drink rate the charges allow), not hit by hit; with no
# recovery floor in the request a Life flask the costs don't need is NOT counted as needed (the user's 7 Nov default:
# recovery is optional, off by default), so it stays a button. A flask's OWN damage line (Melting Maelstrom's pulses,
# Blood of the Warrior's Rage) always counts (THE USER 29 Nov ~08:45: ALWAYS_BUTTON_FLASKS below). With no recovery
# floor, a Life flask the costs don't need keeps counting (THE USER, the same answer).
RECOVERY_NEED_SHARE = 1.0  # (all of a pool's per-second cost: below it, the pool runs down without the flask)
# (THE USER, 29 Nov ~08:45, answering SEARCH48's Q1: Melting Maelstrom and Blood of the Warrior ALWAYS count as a button
# whenever picked, "you don't pick that flask for it's life recovery, that an ancillary effect") Never exempt, by name as
# well as by their own lines (flasks.DAMAGE_OWN: the Mana-spent pulses, the Rage lines), whatever reasons a row lists.
ALWAYS_BUTTON_FLASKS = ("Melting Maelstrom", "Blood of the Warrior")


def drunk_for_build_lines(row: dict) -> bool:
    """A damage-flask row whose every reason is a build line its drink turns on (no own damage line of the flask), and
    not one of ALWAYS_BUTTON_FLASKS: only such a row may be free as drunk anyway for its recovery."""
    why = [str(w) for w in row.get("why") or ()]
    name = str(row.get("name") or "")
    if any(always in name for always in ALWAYS_BUTTON_FLASKS):
        return False
    return bool(why) and all(w.startswith("turns on '") for w in why)


def flask_recovery_need(on: dict, off: dict, recovery_floor: float | None = None) -> str | None:
    """Why the build needs a flask's recovery anyway (the block above), from its stats with the flask (`on`) and with
    its slot off (`off`); None: not needed (its drink is for the damage line)."""
    from builder.search.objective import SUSTAIN_POOLS, boss_recovery, hit_recovery_rates, number

    def share(stats: dict, pool: str) -> float | None:
        cost_field, fields = SUSTAIN_POOLS[pool]
        cost = number(stats.get(cost_field))
        if cost <= 0:
            return None
        return (sum(number(stats.get(f)) for f in fields) + hit_recovery_rates(stats)[pool]) / cost

    for pool in SUSTAIN_POOLS:
        with_it, without = share(on, pool), share(off, pool)
        if with_it is not None and without is not None and without < RECOVERY_NEED_SHARE and without < with_it - 1e-9:
            return (f"its recovery pays the {pool} costs: covered {min(with_it, 9.99):.0%} with it, {without:.0%} "
                    "without it")
    if recovery_floor is not None:
        with_it = min(boss_recovery(on, rows=False)["share"] * 100, 1000.0)
        without = min(boss_recovery(off, rows=False)["share"] * 100, 1000.0)
        if without < recovery_floor and without < with_it - 1e-9:
            return (f"the recovery floor needs it: recovery vs the boss {with_it:.0f}% with it, {without:.0f}% without "
                    f"(floor {recovery_floor:g}%)")
    return None


def damage_flask_names(gems, assumptions=None) -> list[str]:
    """The damage flasks' buttons (damage_flask_buttons) from the assumptions (`assumptions`, else the Gems' own) and
    (SEARCH47) the rows its search hands over (Gems.damage_flask_rows: flasks.damage_flasks_of on the search; None for
    a Gems without a search, or a stand-in)."""
    rows_of = getattr(gems, "damage_flask_rows", None)
    assumptions = assumptions if assumptions is not None else getattr(gems, "assumptions", None)
    return damage_flask_buttons(getattr(assumptions, "mods", None), rows_of() if callable(rows_of) else None)


def pressed_commands(build) -> list[str]:
    """(MECHD31; RESEARCH102 R102-49, HIGH: every minion Command is its own player skill on its own skill-bar slot) The
    Commands the build presses, each one button (constraints.player_buttons' "pressedCommands"): build.item_presses'
    "Command: <minion>" entries (the minion Command models, models.command_press_time) and the djinns' Commands
    (models.DJINN_COMMANDS names, djinn_commands_model), at a rate above 0. Two copies of one minion gem share one Command
    (one entry: UNVERIFIED, R102-49's note)."""
    from builder.search import models

    djinn = {d.name for d in getattr(models, "DJINN_COMMANDS", ())}
    out = []
    for name, entry in (getattr(build, ITEM_PRESSES, None) or {}).items():
        rate = entry[0] if isinstance(entry, (tuple, list)) else entry
        if (str(name).startswith("Command: ") or name in djinn) and isinstance(rate, (int, float)) and rate > 0:
            out.append(str(name))
    return sorted(set(out))


def pressed_item_skills(build) -> set[str]:
    """The skills the build presses for their effect, by name, for the button cap's item-granted skills
    (constraints.item_skill_used): the search's chosen press rates above 0, build.item_presses' rates above 0 (Bastion of
    Light's Raise Shield taps while objective.raised_taps is on, MECHC21) and the item skills Search.fit_buttons' probe
    found the score uses."""
    from builder.search.models import press_choices

    names = {name for name, rate in press_choices(build).items() if rate > 0}
    for name, entry in (getattr(build, ITEM_PRESSES, None) or {}).items():
        rate = entry[0] if isinstance(entry, (tuple, list)) else entry
        if isinstance(rate, (int, float)) and rate > 0:
            names.add(name)
    return names | set(getattr(build, USED_ITEM_SKILLS, None) or ())



# (GEM60) a stat set its own model gives no use (Gems.never_sets) is not a choice; False only for a probe's or a test's
# before arm
NEVER_SETS = True


def minion_rank_stats(build) -> dict:
    """(SEARCH56) The stats meta_round ranks the Energy metas on, with the minion inputs Assumptions.models gives the
    scorer: (MECHB12, A25-2) Minion Pact's Kills read the minions' Life (build.minion_lives; without it minion_deaths took
    none, an UNDERCOUNT; SEARCH9); (SEARCH51; MECHB82's 20749e8f) their regeneration between casts (without it the old
    Minion Pact count, an OVERCOUNT); Life-flask guard (minion_deathless); and (SEARCH56; MECHB94's find) the boss's
    hits killing Reviving minions (build.minion_boss_kills, MECH-B's 83187bee / MECHB87: the scorer reads them, this
    ranking didn't, an UNDERCOUNT of the deaths Cast on Minion Death ranks on)."""
    from builder.search import models

    return {**build.call("stats", fields=models.MODEL_FIELDS), "_minion_lives": getattr(build, "minion_lives", {}),
            "_minion_regens": getattr(build, "minion_regens", {}),
            models.MINION_DEATHLESS_STAT: getattr(build, "minion_deathless", None),
            models.MINION_BOSS_KILLS_STAT: getattr(build, "minion_boss_kills", None)}



# (SEARCH71; BUILDTEST1's bt03-H2 / bt06-L1: The Dark Defiler's Skeletal Warrior and Adonia's Ego's Power Siphon, item-
# granted MAIN skills, were delivered with no supports and no open-socket row, 2 of 6 requests) An item-granted main
# group's supports are the player's to fill, as every other granted group's already are (side_groups, SEARCH33; checked:
# the reference 2b75d holds Boundless Energy II and three more in Mjolner's granted Thundergod's Wrath, 2b75b supports in
# its granted groups; used_supports' note): supports_group returns it, so the main supports round, the fill and
# open_sockets reach it. POE2_SEARCH_GRANTED_MAIN_SUPPORTS=0: old (None for it).
GRANTED_MAIN_SUPPORTS = os.environ.get("POE2_SEARCH_GRANTED_MAIN_SUPPORTS", "1") != "0"


def granted_main(group: dict, meta: bool) -> bool:
    """The main group an item grants (fromItem, main, not a meta group): its supports are the player's (switch above)."""
    return GRANTED_MAIN_SUPPORTS and not meta and bool(group.get("main")) and bool(group.get("fromItem"))         and group.get("label") != META_LABEL

class Gems:
    def __init__(self, build: Build) -> None:
        self.build = build
        self.ctx = build.ctx
        # (PREVIEW1, a hook on loan from SEARCH) the 1.0 preview gems into this engine's PoB, when the request asks
        # for them (builder/preview: off by default; once per engine)
        preview.install(build.engine, self.ctx.request)
        self.required_supports = set(self.ctx.compiled.request.require.supports)
        self.item_spirit_offs: list[int] = []  # (SEARCH36, item_spirit_off) the item groups it switched off
        self.corpse_pair_log: list[dict] = []  # (SEARCH72, corpse_pair_option) each Sacrifice + undead minion trial
        self.shortlist: list[str] | None = None  # best supports at the last full sweep
        self.census: dict = {}  # the main group's last supports round (supports_round)
        # (SEARCH47) the search's damage-flask rows for the button count (flasks.damage_flasks_of; Search sets it)
        self.damage_flask_rows: Callable[[], list[dict]] | None = None
        self.rest_score: Callable[[str], float] | None = None  # (SUPPORT_REST: Search's rest reading, set by Search)
        self.rest_cost = {"reads": 0, "seconds": 0.0}
        self.failed: dict[int, tuple[tuple, dict]] = {}  # group -> (its gems, {failed move: the score it failed at})
        self.checkpoint = None  # marks a kept support move as where the hard stop goes back to (set by the search)
        self.sweeps = 0  # the main group's full sweeps so far, with how many cases the largest scored (census)
        self.swept_cases = 0
        self.swept_ranking: list[str] = []  # the main group's last full sweep: names best first (rebuild_main's pool)
        self.rebuilt = False  # rebuild_main ran this task
        self.curses_tried = False  # (SEARCH29) curse_round's trial ran on this line (the line's state)
        # (SEARCH29, the manager 19 Nov 06:50) only the one task a run flags runs the trial (optimize_task's `curses`):
        # once per line (2b75b's set: lower, C 14,762 / 16,172 short) took every line's gear time
        self.curse_task = False
        # (SEARCH62, CURSE_REACH) {curse: why it can't reach the boss and what its gem level needs}, for the play guide
        self.curse_short: dict[str, str] = {}
        self._boss_level: int | None = None
        self.rng = None  # the task's random.Random (set by the search): which seeds rebuild_main tries; None: the top ones
        self.meta_shortlist: list[str] | None = None  # the same for the meta group's
        self.granted_shortlists: dict[int, list[str]] = {}  # and for each item- or notable-granted meta group's
        # (SEARCH33) side groups (side_groups) whose last full sweep found no gain: index -> (gems, score then)
        self.side_idle: dict[int, tuple[tuple, float]] = {}
        self.side_names: dict[int, str] = {}  # side group index -> its first gem's name when its shortlist was kept
        self.conditions = None  # the condition resolver, when supports should be tried with it
        self.assumptions = None
        self.resolve = None  # re-resolves conditions and assumptions after a trial commit
        # Set during a scouting trial (discover, energy_trials) and its take-back: a condition the trial flips doesn't
        # choose the main skill again (Search.resolve). Its score only ranks the move; the move then gets a real trial
        # with the full choice, and the take-back puts back the gems the skill was chosen for. 2b75b's probe: Poisoned
        # flipped with each Poison II trial, and the choices took 8.8 s of the supports step's 19.5 s (MECH31, POE2T406)
        self.scouting = False
        self.settle = None  # the same without choosing the calculated skill again (choose_active_skill)
        self.settle_still = None  # (SEARCH68) resolves until nothing moves (Search.settle_still): META_SUPPORT_SETTLE
        self.support_deadline: float | None = None  # (ROLES15) the supports window supports_round watches inside a round
        self.choice_settles = 1  # (SEARCH49) settles per stat-set / part option: inner.DISTANCE_SETTLES where final
        self._requirements: dict[str, list[dict]] = {}  # gem -> requirements per level (gemRequirements)
        self.relevel_notes: list[dict] = []  # (GEM64, RELEVEL_ALL) each skill gem relevel_added tried: levels, kept, why
        self.usage = None  # usage requirements (builder/search/usage.py), set by the search
        self.left_out: dict[str, str] = {}  # meta gem -> why the search doesn't propose it (said in the result)
        self.fill_log: dict[tuple, dict] = {}  # (SEARCH34) (group, its gems after the fill) -> what fill_open tried
        self.role_log: dict[int, str] = {}  # (ROLES1) group index -> the role its light supports were ranked by
        self.unfed_metas: dict[int, dict] = {}  # (ROLES1) group index -> a seeded spell its Energy doesn't trigger yet
        # (SPEED9, NO_REPEAT_SWITCH) group -> (its gems, {family lost: the score it lost at}); the main group's trial tally
        self.lost: dict[int, tuple[tuple, dict]] = {}
        self.no_repeat = dict(NO_REPEAT_TALLY)

    # Helpers ---------------------------------------------------------------------------------

    def families(self, name: str) -> set[str]:
        gem = self.ctx.gems.get(name) or (self.ctx.any_gems.get(name) if name in UNLISTED_10 else None) or {}
        return set(gem.get("families") or [])

    def family_clashes(self, group: dict) -> list[tuple[str, str, str]]:
        """(SEARCH71; RESEARCH102 R102-17, HIGH: two supports of one family on a skill are 'an invalid Support Gem
        combination', 1.0 line 1246, PoB CalcSetup 601) [(support, support, family)] for each pair of the group's
        supports sharing a family."""
        sups = [g["name"] for g in group["gems"] if g.get("support")]
        out = []
        for i, a in enumerate(sups):
            for b in sups[i + 1:]:
                shared = self.families(a) & self.families(b)
                if shared:
                    out.append((a, b, sorted(shared)[0]))
        return out

    def family_guard(self) -> list[str]:
        """(SEARCH71, R102-17) Before delivery: a group holding two supports of one family keeps the one whose removal
        of the other scores higher (real trials); a required support stays. Returns a plain note per support taken out.
        Under both rule sets (the family table is the game's)."""
        build, notes = self.build, []
        for _ in range(8):
            clash = next(((g, c) for g in build.groups() for c in self.family_clashes(g)), None)
            if clash is None:
                break
            group, (a, b, family) = clash
            required = self.required_supports if group["main"] else set()
            names = [g["name"] for g in group["gems"]]
            best = None
            for out in (a, b):
                if out in required and not {a, b} <= set(required):
                    continue
                snap = build.snapshot()
                self.commit(group["index"], [n for n in names if n != out], group)
                if best is None or build.score > best[0]:
                    best = (build.score, out)
                build.restore(snap)
            out = best[1] if best else b
            self.commit(group["index"], [n for n in names if n != out], group)
            notes.append(f"{out} taken out of {names[0]}'s group: it shares the {family} family with "
                         f"{a if out == b else b}, and two supports of one family on a skill are an invalid combination")
        return notes

    def copies_allowed(self, name: str) -> int | None:
        """How many skills may hold support `name` at once (GLOBAL_BENEFIT_SUPPORTS); None for no limit."""
        if name in GLOBAL_BENEFIT_SUPPORTS:
            return 1
        if (self.ctx.gems.get(name) or {}).get("lineage"):
            return 1 + self.lineage_bonus()
        return None

    def lineage_bonus(self) -> int:
        """Additional copies of each Lineage Support the build's items allow (Solus Ipse: 2)."""
        bonus = 0
        for option in self.build.equipped.values():
            for m in LINEAGE_COPIES.finditer(getattr(option, "raw", "") or ""):
                bonus += 1 if m.group(1).lower() == "an" else int(m.group(1))
        return bonus

    def used_supports(self, groups: list[dict], except_group: int) -> set[str]:
        """The supports group `except_group` can't take because other groups hold as many copies as the game allows
        (copies_allowed: lineage supports and the global-benefit ones). A normal support may sit in every group.
        (an item's or notable's group counts too: the supports in it are the player's gems, socketed with the granted
        skill; leaving them out let gate 4's 2b75b hold Rakiata's Flow, a lineage support, in two groups)"""
        held = Counter(g["name"] for group in groups if group["index"] != except_group
                       for g in group["gems"] if g["support"])
        blocked = {name for name, count in held.items()
                   if (limit := self.copies_allowed(name)) is not None and count >= limit}
        # The Kalguuran limit counts every group, this one too: at the limit no other Kalguuran support may come in (a
        # swap of one for another within this group is blocked as well, the cautious side)
        here = {g["name"] for group in groups if group["index"] == except_group for g in group["gems"] if g["support"]}
        kalguuran = sum(n for name, n in held.items() if is_kalguuran(name)) + sum(map(is_kalguuran, here))
        if kalguuran >= kalguuran_limit(self.ctx.level):
            blocked |= {name for name in KALGUURAN_SUPPORTS if name not in here}
        from builder.search import missing9

        return blocked | missing9.unpaid_copies(self, held, here)

    def budget_left(self) -> float:
        """Divines left to spend, never below 0 (A67-590: with a required item dearer than the whole budget it was negative, and
        no gem fitted, not even the ones that cost nothing)."""
        return max(0.0, self.ctx.budget - self.build.spent())

    def donors(self, groups: list[dict], index: int) -> dict[str, dict]:
        """The limited supports (copies_allowed) other groups hold up to their limit that could move into group
        `index`, each with the group holding it (the player's own groups and the granted ones alike)."""
        blocked = self.used_supports(groups, index)  # (any other support can simply be socketed here too)
        if not blocked:
            return {}
        offered = set(self.build.call("supportCandidates", group=index)["names"])
        from builder.search import pins  # (UI2: a support pinned to its skill never moves)

        return {g["name"]: group for group in groups if group["index"] != index
                for g in group["gems"] if g["support"] and g["name"] in blocked and g["name"] in offered
                and self.ctx.allowed_gem(g["name"]) and g["name"] not in pins.pinned_in(self.ctx, group)
                # (SEARCHB51, A67-638: a support the request asks for stays on the main skill, whichever group leads)
                and not (group.get("main") and g["name"] in (getattr(self, "required_supports", None) or ()))}

    def release(self, group: dict, name: str) -> None:
        """Take support `name` out of `group`, its other gems as they were (the actives at their levels)."""
        gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} if not g["support"] else {"name": g["name"]}
                for g in group["gems"] if g["name"] != name]
        self.build.set_group(index=group["index"], gems=gems)

    # (SEARCHB25; the manager's GRANT 10 Dec 08:27, recorded in r10/shared_functions.tsv) Skill-type bans on worn items
    # (builder/search/skill_bans.py: The Empty Roar's warcries, The Wailing Wall's shield skills, Tyranny's Grip's and
    # the Ceremonial Halberd's projectile attacks): no pick of a banned type while the item is worn (allowed), and a held
    # one comes out (drop_banned). POE2_SEARCH_SKILL_BANS=0: the old reading.
    def worn_bans(self) -> frozenset:
        """The skill-type bans in the build's applied lines (sourceLines; read once per commit)."""
        from builder.search import skill_bans

        if not skill_bans.on():
            return frozenset()
        commits = getattr(self.build, "commits", None)
        cached = self.__dict__.get("_worn_bans")
        if cached is None or cached[0] != commits:
            texts = self.build._build_texts() if callable(getattr(self.build, "_build_texts", None)) else []
            cached = self._worn_bans = (commits, skill_bans.bans_in(texts))
        return cached[1]

    def allowed(self, name: str) -> bool:
        """The request allows the gem (Context.allowed_gem) and no worn item bans its skill type (SEARCHB25)."""
        from builder.search.skill_bans import banned

        if not self.ctx.allowed_gem(name):
            return False
        bans = self.worn_bans()
        return not bans or not banned((self.ctx.gems.get(name) or {}).get("skillTypes"), bans)

    def drop_banned(self) -> bool:
        """(SEARCHB25) Take out every group, but the main one and item-granted ones, whose active skill a worn item bans.
        The main skill itself stays: the gear search doesn't offer
        a ban on it (Gear.allowed), and PoB scores it 0 if one is worn anyway (a required unique: reported by PoB)."""
        from builder.search.skill_bans import banned

        bans = self.worn_bans()
        if not bans:
            return False
        build = self.build
        main = build.main_group()
        changed = False
        while True:
            hit = next((g for g in build.groups() if (main is None or g["index"] != main["index"]) and not g["fromItem"]
                        and g["gems"] and not g["gems"][0]["support"]
                        and banned((self.ctx.gems.get(g["gems"][0]["name"]) or {}).get("skillTypes"), bans)), None)
            if hit is None:
                break
            build.remove_group(hit["index"])
            changed = True
            main = build.main_group()
        return changed

    def affordable(self, name: str, freed: float, left: float) -> bool:
        priced = self.ctx.gem_price(name)
        return priced is not None and (priced[0] or 0.0) <= max(0.0, left + freed)  # (A67-590: a free one always fits)

    def blockers(self, name: str, stats: dict | None) -> list[str]:
        return [] if self.usage is None else [str(b) for b in self.usage.blockers(name, stats)]

    def usable(self, name: str, stats: dict | None = None) -> bool:
        """Can the build use this gem at the rate PoB calculates (builder/search/usage.py)?"""
        return self.usage is None or self.usage.usable(name, stats)

    def usage_stats(self) -> dict | None:
        from builder.search.usage import FIELDS

        return self.build.call("stats", fields=FIELDS) if self.usage is not None else None

    def gem_cost(self, name: str) -> float:
        priced = self.ctx.gem_price(name)
        return (priced[0] or 0.0) if priced else 0.0

    def money(self, price: float) -> float:
        """(U282, SUPPORT_MONEY) What `price` divines have to earn, as score: the weight the gear steps buy at (Search sets
        `money_weight`). 0 without a budget."""
        weight = getattr(self, "money_weight", None)
        return weight() * price if SUPPORT_MONEY and price and callable(weight) else 0.0

    def owes(self, *names: str) -> float:
        """(U282) What the money for these gems has to earn, as score."""
        return self.money(sum(self.gem_cost(n) for n in names)) if self.money(1.0) else 0.0

    def worth(self) -> float:
        """(U282) The build's score less what the money spent has to earn: what two support sets of different prices compare on."""
        weighs = self.money(1.0)
        return self.build.score - weighs * self.build.spent() if weighs else self.build.score

    @staticmethod
    def gem_list(names: list[str], current: list[dict] | None = None) -> list[dict]:
        """The main group's gems for set_group: the main skill at GEM_LEVEL / GEM_QUALITY, the supports by name. (SEARCH45,
        SPEED8's no-change re-commit, x0.87-1.01 on imported builds) a gem the group already holds (`current`: the
        group's gems as `groups` reads them) keeps its own level, quality and skill id: re-setting an IMPORTED build's
        group put its main gem at 20 / 20 (example 14's quality-23 Spark lost quality, an undercount; 2b75d's level-19
        gem scored as 20, an OVERCOUNT) and could pick another gem of the same name. Only a gem the search puts in
        itself takes the defaults; the search never changes an imported gem's level or quality."""
        held: dict[str, list[dict]] = {}
        for gem in current or ():
            if gem.get("name"):
                held.setdefault(gem["name"], []).append(gem)

        def one(name: str, main: bool) -> dict:
            mine = held.get(name)
            if not mine:
                return {"name": name, "level": GEM_LEVEL, "quality": GEM_QUALITY} if main else {"name": name}
            gem = mine.pop(0)
            out = {"name": name}
            for key in ("level", "quality", "skillId"):
                if gem.get(key) is not None:
                    out[key] = gem[key]
            return out

        main, *supports = names
        return [one(main, True)] + [one(n, False) for n in supports]

    # Supports ----------------------------------------------------------------------------------

    def candidates(self, group_index: int, groups: list[dict]) -> list[str]:
        names = self.build.call("supportCandidates", group=group_index)["names"]
        used = self.used_supports(groups, group_index)
        from builder.search import pins  # (UI5: a support banned from a skill in this group is no candidate for it)
        group = next((g for g in groups if g["index"] == group_index), None)
        used = used | (pins.banned_in(self.ctx, group) if group is not None else set())
        return [n for n in names if self.ctx.allowed_gem(n) and n not in used and self.ctx.gem_price(n) is not None]

    def named_unlisted(self, group_index: int, groups: list[dict], named) -> set[str]:
        """(MISSING10) The supports of `named` (the request's own) that nobody lists in the league (context.UNLISTED_10) and that can
        go in this group: `candidates` offers none of them, a request that names one still gets it."""
        named = set(unlisted(named)) - set(self.ctx.compiled.filters.forbidden_gems)
        if not named:
            return set()
        from builder.search import pins

        group = next((g for g in groups if g["index"] == group_index), None)
        out = self.used_supports(groups, group_index) | (pins.banned_in(self.ctx, group) if group is not None else set())
        return named & set(self.build.call("supportCandidates", group=group_index)["names"]) - out

    def add_required_supports(self) -> list[str]:
        """Put required supports into the main group. Returns those that can't support it."""
        if not self.required_supports:
            return []
        group = self.build.main_group()
        if group is None or (group["fromItem"] and not granted_main(group, False)):
            return sorted(self.required_supports)
        names = [g["name"] for g in group["gems"]]
        compatible = set(self.candidates(group["index"], self.build.groups()))
        if unlisted(self.required_supports):
            compatible |= self.named_unlisted(group["index"], self.build.groups(), self.required_supports)
        missing = []
        for name in sorted(self.required_supports):
            if name in names:
                continue
            taken = set().union(*(self.families(n) for n in names[1:])) if len(names) > 1 else set()
            if self.families(name) & taken:  # (SEARCH71, R102-17: never two supports of one family)
                missing.append(name)
                continue
            if name in compatible and len(names) - 1 < SUPPORT_SLOTS:
                names.append(name)
            else:
                missing.append(name)
        if len(names) != len(group["gems"]):
            self.build.set_group(index=group["index"], gems=self.gem_list(names, group["gems"]))
        return missing

    def supports_group(self, groups: list[dict], meta: bool, index: int | None = None) -> dict | None:
        """The group a supports round fills: the main skill's, or the meta group (its supports go on the triggered spell,
        by PoB's support rules through `supportCandidates`), or with `index` that granted meta group. None for any other
        group a passive or item grants. (SEARCHB51, support_lead) Where the main group deals next to nothing and another of the
        player's groups most of the damage, the main skill's steps work on that one."""
        if index is not None:
            return next((g for g in groups if g["index"] == index), None)
        group = next((g for g in groups if (g["label"] == META_LABEL if meta else g["main"])), None)
        if not meta and (lead := Gems.support_leader(self, groups, group)) is not None:
            return lead
        if group is None or (group["fromItem"] and not self.hollow_main(group, meta) and not granted_main(group, meta)):
            return None
        return group

    def support_leader(self, groups: list[dict], main: dict | None) -> dict | None:
        """(SEARCHB51, support_lead.leader) The group that takes the main group's place in the support steps, None: none does. When that
        changes, the ranking and the rebuild so far were the other group's: they start again. `hold_main` (a one-part run on the
        main group, focus.steps): never another."""
        lead = None
        if not getattr(self, "hold_main", False):
            lead = support_lead.leader(getattr(self, "build", None), groups, main,
                                       lambda: [g for g in Gems.other_groups(self, groups) if not g["main"]])
        key = lead["gems"][0]["name"] if lead is not None else None
        if key != getattr(self, "lead_key", key):
            self.shortlist, self.swept_ranking, self.rebuilt = None, [], False
        self.lead_key = key
        return lead

    def required_in(self, group: dict, meta: bool) -> set[str]:
        """The supports the request asks for that no step takes out of this group: the main group's, also where it is filled as a side
        one behind the group that leads (A67-638), and the leading group's own; none in any other group."""
        return set() if meta and not group.get("main") else set(self.required_supports)

    @staticmethod
    def as_side(group: dict, meta: bool) -> bool:
        """(SEARCHB51, A67-640 / 641) Whether a group is counted and ranked as a side group is: its spells beside the first gem take sockets
        (the cautious reading), and a damage only our models count ranks its supports. Every group but the main one, so also the one that
        leads the main support steps."""
        return meta or not group.get("main", True)

    def other_groups(self, groups: list[dict]) -> list[dict]:
        """The enabled groups, the main one too, whose supports are the player's and no meta step fills (side_groups' note)."""
        filled = {g["index"] for g in Gems.filled_granted_groups(self, groups)}
        return [g for g in groups if g["enabled"] and g["gems"] and g["label"] != META_LABEL
                and g["index"] not in filled and not g["gems"][0]["support"] and self.settable_group(g)]

    @staticmethod
    def hollow_main(group: dict, meta: bool) -> bool:
        """The main group is the Hollow Form group a notable grants (fromItem) holding the moved main Attack
        (hollow_round): its supports are the player's to fill (the manager's ruling, 12 Nov 2026, COVC5)."""
        from builder.search.models import HOLLOW_FORM

        return not meta and any(x["name"] == HOLLOW_FORM for x in group["gems"])

    def _shortlist(self, meta: bool, index: int | None) -> list[str] | None:
        if index is not None:
            return self.granted_shortlists.get(index)
        return self.meta_shortlist if meta else self.shortlist

    def _set_shortlist(self, meta: bool, index: int | None, value: list[str] | None) -> None:
        if index is not None:
            if value is None:
                self.granted_shortlists.pop(index, None)
            else:
                self.granted_shortlists[index] = value
        elif meta:
            self.meta_shortlist = value
        else:
            self.shortlist = value

    def support_late(self, kind: str | None = None) -> bool:
        """(ROLES15, SUPPORT_DEADLINE_SWITCH) Whether the supports window (support_deadline) has passed, or with `kind`
        ("trial" / "scout") whether one more of that kind, at its reading (TRIAL_SECONDS), would end past it: no new
        trial, scout, pair or what-if round starts then. No reading of the kind yet: only the window's end counts."""
        end = getattr(self, "support_deadline", None)
        if end is None or not support_deadline_on():
            return False
        need, now = (TRIAL_SECONDS.get(kind) or 0.0) if kind else 0.0, clock.now()
        if need > 0 and now <= end < now + need:
            self._turned_away().add(kind)
        return now + need > end

    def _turned_away(self) -> set:
        """(ROLES17, A67-481: SKIP_DECAY's note) the kinds of work this window turned away on their reading alone."""
        if getattr(self, "support_turned_away", None) is None:
            self.support_turned_away = set()
        return self.support_turned_away

    @contextlib.contextmanager
    def support_window(self, deadline: float):
        """(ROLES15) support_deadline = `deadline` (the earlier of it and an outer window) while the block runs; the
        build's gem_trial_deadline (the what-if's real rescore, Build._rescore_model_gems) follows it. Both back after."""
        outer = getattr(self, "support_deadline", None)
        build = getattr(self, "build", None)
        end = deadline if outer is None else min(outer, deadline)
        held, set_build = None, False
        self.support_deadline, before = end, dict(TIMED)
        if build is not None and support_deadline_on():
            held = getattr(build, "gem_trial_deadline", None)
            try:
                build.gem_trial_deadline = end
                set_build = True
            except AttributeError:  # (a stand-in build that takes no new attribute)
                pass
        try:
            yield end
        finally:
            self.support_deadline = outer
            if set_build:
                build.gem_trial_deadline = held
            for kind in self._turned_away():  # (ROLES17, A67-481: SKIP_DECAY's note)
                if TIMED.get(kind) != before.get(kind):
                    continue
                if kind == "whatif":
                    WHATIF_SECONDS[0] = None if WHATIF_SECONDS[0] is None else WHATIF_SECONDS[0] * SKIP_DECAY
                elif TRIAL_SECONDS.get(kind) is not None:
                    TRIAL_SECONDS[kind] *= SKIP_DECAY
            self.support_turned_away = set()

    def whatif_wont_fit(self, cases: int) -> bool:
        """(ROLES15) Whether a what-if batch of `cases` (one engine call, not cut once begun) is expected to end past the
        supports window: its cases x the seconds a case took in this process's earlier batches (WHATIF_SECONDS). No
        reading yet, or no window: it runs."""
        end = getattr(self, "support_deadline", None)
        each = WHATIF_SECONDS[0]
        if end is None or each is None or not support_deadline_on():
            return False
        now = clock.now()
        if now <= end < now + cases * each:
            self._turned_away().add("whatif")
        return now + cases * each > end

    def supports_round(self, full_sweep: bool = False, meta: bool = False, granted: int | None = None) -> bool:
        """Improve one group's supports by one change: the main skill's, with `meta` the meta group's, or with `granted`
        the meta group of that index an item or notable grants (the socketed spell's supports, as in the player's: the
        reference 2b75d has Boundless Energy II and three others in Mjolner's Thundergod's Wrath). A full sweep tries
        every candidate in every slot; otherwise only the weakest slot (or an empty one) is retried, against the
        shortlist from the last sweep (each group keeps its own)."""
        build = self.build
        groups = build.groups()
        from builder.search import missing6

        meta = meta or granted is not None
        group = self.supports_group(groups, meta, granted)
        if group is None:
            return False  # none, or a skill a passive or item grants: its group isn't the player's to fill
        if self.support_late():
            return False  # (ROLES15: past the supports window no new round starts)
        index = group["index"]
        names = [g["name"] for g in group["gems"]]
        first = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(names))  # the actives come first
        supports = names[first:]
        from builder.search import pins  # (UI2: a support pinned to this group's skill keeps its slot)

        required = Gems.required_in(self, group, meta) | pins.pinned_in(self.ctx, group)
        side = Gems.as_side(group, meta)  # (SEARCHB51: also the group that leads in the main one's place)
        shortlist = self._shortlist(meta, granted)
        stats = self.usage_stats()
        offered = self.candidates(index, groups)
        candidates = [c for c in offered if self.usable(c, stats)]
        if not full_sweep and shortlist is not None:
            candidates = [c for c in shortlist if c in set(candidates)]
        # A full sweep of the main group also tries the limited supports (copies_allowed: lineage and global-benefit
        # ones) other groups hold up to their limit: a trial moves the gem, and the build's net score decides. Any other
        # support is a candidate anyway (it may sit in every group). 2b75d, 9 Nov, when every support was wrongly limited
        # to one copy: Exploit Weakness sat in Thundergod's Wrath's group, so Resonating Shield never got it (POE2T280)
        donors = self.donors(groups, index) if full_sweep and not meta else {}
        candidates += [c for c in donors if c not in set(candidates) and self.usable(c, stats)]
        left = self.budget_left()

        # (a meta gem's spells take its sockets too: assumed, the cautious reading; see META_SPELLS_MAX. So does the main
        # spell in a totem meta)
        from builder.search.models import TOTEM_METAS

        totem = any(n in TOTEM_METAS for n in names)
        # Hollow Form's moved Attack takes one of its sockets like a totem's spell: UNVERIFIED, the cautious reading
        # (the manager's ruling, 12 Nov 2026, COVC5), until the game's socket rule for it is known
        hollow = self.hollow_main(group, meta)
        used = len(names) - 1 if side or totem or hollow else len(supports)
        slots: list[int] = []
        if used < SUPPORT_SLOTS:
            slots.append(len(names) + 1)  # append into an empty socket
        replaceable = [i + first + 1 for i, name in enumerate(supports) if name not in required]
        if full_sweep or used >= SUPPORT_SLOTS:
            if full_sweep:
                slots += replaceable
            elif replaceable:
                slots.append(self.weakest_slot(index, replaceable))
                if getattr(self, "hurting", None) == slots[-1] and self.take_out(index, slots[-1], group):
                    return True  # (its open socket is the next round's to fill)

        cases, moves = [], []
        owed: dict[tuple[int, str], float] = {}  # (U282: what each move's money has to earn; a swap for a cheaper support is below 0)
        for slot in slots:
            current = names[slot - 1] if slot <= len(names) else None
            others = [n for i, n in enumerate(supports) if i + first + 1 != slot]
            taken = set().union(*(self.families(n) for n in others)) if others else set()
            freed = self.gem_cost(current) if current else 0.0
            for candidate in candidates:
                if candidate in names or (self.families(candidate) & taken):
                    continue
                if candidate not in donors and not self.affordable(candidate, freed, left):
                    continue
                cases.append({"group": index, "slot": slot, "gem": candidate})
                moves.append((slot, candidate))
                if owes := self.money((0.0 if candidate in donors else self.gem_cost(candidate)) - freed):
                    owed[moves[-1]] = owes
        if not meta:
            # The main group's last round, for reading a run (the "task" event's `supports`): what each filter left and
            # the best what-if against the score now. Gate 4's 2b75b lines sat at 15,004 with no support (POE2T206)
            blocked = [c for c in offered if c not in set(candidates)]
            if full_sweep or shortlist is None:
                self.sweeps += 1
                self.swept_cases = max(self.swept_cases, len(cases))
            self.census = {"sweeps": self.sweeps, "swept_cases": self.swept_cases, "offered": len(offered), "usable": len(candidates), "cases": len(cases),
                           "slots": len(slots), "full": bool(full_sweep or shortlist is None),
                           "blocked": blocked[:6], "blockers": sorted({b for c in blocked[:20] for b in self.blockers(c, stats)})}
            if SUPPORT_REST:
                self.census["rest"] = dict(self.rest_cost)
        if not cases:
            return False
        if self.whatif_wont_fit(len(cases)):
            return False  # (ROLES15: the batch can't be cut once begun; it wouldn't end inside the window)
        whatif_start = clock.now()
        scored = build.gem_deltas(cases)
        note_whatif_seconds(len(cases), clock.now() - whatif_start)
        told = max(s for s, _ in scored) - min(s for s, _ in scored)  # (by the build's score alone: a price ranks nothing)
        if owed:
            scored = [(s - owed.get(m, 0.0), read) for (s, read), m in zip(scored, moves)]
        if not meta:
            top = max(range(len(scored)), key=lambda i: scored[i][0])
            self.census.update(best=moves[top][1], best_gain=round(scored[top][0] - build.score, 4))
            # Each lineage support's best what-if gain in the last full sweep (for reading a run: 2b75d's round-2
            # basins, MECH40, where some tasks never took Styrn's Ferocity / Dialla's Desire)
            if full_sweep or shortlist is None:
                lineage: dict[str, float] = {}
                for (s, _), (_, name) in zip(scored, moves):
                    if (self.ctx.gems.get(name) or {}).get("lineage"):
                        lineage[name] = max(lineage.get(name, -math.inf), s - build.score)
                self.swept_lineage = {n: round(v, 4) for n, v in sorted(lineage.items(), key=lambda x: -x[1])[:6]}
            self.census["lineage"] = getattr(self, "swept_lineage", {})
        if full_sweep or shortlist is None:
            ranked = sorted(zip(scored, moves), key=lambda x: -x[0][0])
            seen: list[str] = []
            for _, (_, name) in ranked:
                if name not in seen:
                    seen.append(name)
            # A sweep where no support changes the score ranks nothing: on gate 4's 2b75b the first sweep of a line ran
            # before the ascendancy step took Into the Breach (that build's Remnant source), every support
            # scored exactly 0, and the shortlist kept was the alphabet's first names, so the line stayed at 15K with no
            # support until the next sweep (POE2T206, 216). Then no shortlist is kept, and the next round sweeps again
            spread = told if ranked else 0.0
            # (MISSING11, U181: for a group whose own damage no what-if reads, this order says nothing: every candidate again next round)
            blind = side and missing6.own_damage(build, group) is not None and not self.own_followed(group)
            self._set_shortlist(meta, granted, seen[:SHORTLIST] if spread > EPSILON and not blind else None)
            if not meta and spread > EPSILON:
                self.swept_ranking = [n for n in seen if n not in names]
        options = [(s, m) for (s, _), m in zip(scored, moves)]
        before = build.score
        if self.support_late():
            return False  # (ROLES15: the what-if's ranking is kept above; no scout or real trial starts past the window)
        # a move that failed with the group's gems as they are isn't tried again until the score has moved RETRY_MOVE
        key = tuple(names)
        failed = self.failed[index][1] if self.failed.get(index, (None,))[0] == key else {}
        self.failed[index] = (key, failed)
        real_scouts = scout_real_on()
        skip = {m for m in failed if abs(before - failed[m]) <= RETRY_MOVE} if real_scouts else set()
        scouted = self.discover(index, names, options, group, skip=skip)
        if side and full_sweep:
            scouted += self.energy_trials(index, names, options + scouted, group, skip=skip)
        if side:
            tried = {m for _, m in scouted}
            scouted += self.own_trials(index, names, group, cases, moves, skip | tried) or []  # (MISSING11, U181)
        if owed:
            scouted = [(s - owed.get(m, 0.0), m) for s, m in scouted]
        if real_scouts and scouted:
            # (SEARCH69, SCOUT_REAL) a scouted move's real reading replaces its what-if, and a scout that lost is
            # remembered as failed: MECHD22's meta probe (POE2T16805) scouted Fiery Death at -0.135 real, then spent
            # one of the round's META_TRIALS real trials on it again because its what-if (+2.0) still ranked first
            real = {m for _, m in scouted}
            options = [(s, m) for s, m in options if m not in real]
            for s, m in scouted:
                if not s > before + EPSILON:
                    failed[m] = before
        options += scouted
        # The what-if can't see a meta group's trigger rate (models.energy_model works it out after a resolve), so there
        # the next best moves get a real trial too when the first turns out worse
        ranked = sorted(options, key=lambda x: -x[0])
        tries = [m for i, (s, m) in enumerate(ranked) if s > before + EPSILON and m not in (x for _, x in ranked[:i])]
        tries = [m for m in tries if m not in failed or abs(before - failed[m]) > RETRY_MOVE]
        snap = None
        # (a moved support's what-if still counts it in the group it leaves, so when that trial fails the next move gets one)
        trials = META_TRIALS if meta else MAIN_TRIALS
        repeat = self._no_repeat_memory(index, key, before) if no_repeat_on() else None
        # (SPEED9) the main group's trial tally, switch on or off (a reading aid: it changes no move): in the census, so
        # the task event's `supports` says how many trials lost before the first gain, in both arms of a gate pair
        tally = None if meta else self.__dict__.setdefault("no_repeat", dict(NO_REPEAT_TALLY))
        if tally is not None:
            self.census["no_repeat"] = tally
        order = list(tries)
        strict = support_strict_on()
        base = None  # (SUPPORT_REST: the build before the trials, at rest, the keep / revert's baseline)
        for _ in range(min(trials, len(order))):
            if self.support_late("trial"):
                break  # (ROLES15: what the round kept so far stays; no new trial that would end past the window)
            trial_start = clock.now()
            if repeat is not None:  # (SPEED9) the families that lost at this state go last, before each trial
                deferred = defer_lost(order, repeat)
                if tally is not None:
                    tally["deferred"] += deferred[0] != order[0]  # (a trial the rule gave another move)
                order = deferred
            move = order.pop(0)
            if tally is not None:
                tally["trials"] += 1
            if base is None:
                base = self.trial_score("support base") if self.resting() and not meta else before
            snap = snap or build.snapshot()
            donor = donors.get(move[1])
            if donor is not None:
                self.release(donor, move[1])
            self.commit(index, self.with_move(names, move), group)
            if self.resting() and not meta:
                self.trial_score("support keep")
            # (SEARCH70, SUPPORT_STRICT) a support put into an empty socket must gain: a 0 there is a dead support
            least = base + owed.get(move, 0.0)  # (U282)
            empty_tie = (strict and move[0] > len(names) and not build.score > least + EPSILON)
            if not build.worse(least) and not empty_tie:
                if tally is not None and build.score > least + EPSILON:
                    tally["gains"] += 1
                    tally["first_gain"] = tally["first_gain"] or tally["trials"]
                # The support a move takes out was in the group during the sweep, so it was never ranked: it joins the
                # shortlist, for the next round's weakest slot. 2b75d, 9 Nov: finalize's sweep put Deadly Resolve in
                # Exploit Weakness's slot, and Exploit Weakness never came back for Heft's (261,304, POE2T285; with both,
                # 581,508, POE2T286)
                out, kept = (names[move[0] - 1] if move[0] <= len(names) else None), self._shortlist(meta, granted)
                if out and kept is not None and out not in kept:
                    self._set_shortlist(meta, granted, [*kept, out])
                note_trial_seconds("trial", clock.now() - trial_start)
                return build.score > least + EPSILON
            failed[move] = before
            if repeat is not None:
                repeat[support_family(move[1])] = before
            if tally is not None:
                tally["losses"] += 1
            if donor is not None:
                build.restore(snap)  # (both groups back as they were)
            else:
                self.take_back(index, names, group, before, snap)
            note_trial_seconds("trial", clock.now() - trial_start)
        if tries:
            self._set_shortlist(meta, granted, None)
        if PAIR_SEED and not meta and (full_sweep or shortlist is None) and not self.support_late():
            best: dict[str, float] = {}
            for score, (_, name) in options:
                best[name] = max(best.get(name, -math.inf), score)
            return self.pair_round(index, names, group, [i + first + 1 for i, n in enumerate(supports) if n not in required],
                                   SUPPORT_SLOTS - used, candidates, best)
        return False

    def pair_round(self, index: int, names: list[str], group: dict | None, replaceable: list[int], free: int,
                   candidates: list[str], scores: dict[str, float]) -> bool:
        """(PAIR_SEED) After a full sweep kept no single move: up to PAIR_TRIALS reader + setter pairs (state_pairs, from
        the gems' descriptions) put in together, into free sockets first and then the weakest replaceable slots; a pair
        stays only if the build (at rest with SUPPORT_REST) scores more than before. True if one stayed."""
        build = self.build
        texts = {c: (self.ctx.gems.get(c) or {}).get("description") or "" for c in candidates}
        pairs = state_pairs(texts, set(names), scores)
        tally = self.__dict__.setdefault("pair_tally", {"rounds": 0, "trials": 0, "kept": 0, "last": None})
        tally["rounds"] += 1
        if not pairs:
            return False
        appended = max(0, min(free, 2))
        if len(replaceable) < 2 - appended:
            return False
        out: list[int] = []
        slots = list(replaceable)
        for _ in range(2 - appended):  # the weakest slots, read once for every pair
            slot = self.weakest_slot(index, slots)
            out.append(slot)
            slots.remove(slot)
        left = self.budget_left() + sum(self.gem_cost(names[s - 1]) for s in out)
        kept_others = [n for i, n in enumerate(names) if i + 1 not in out]
        before, snap, base = build.score, None, None
        for reader, setter, state in pairs[:PAIR_TRIALS]:
            if self.support_late("trial"):
                break  # (ROLES15)
            taken = set().union(*(self.families(n) for n in kept_others)) if kept_others else set()
            if (self.families(reader) | self.families(setter)) & taken or self.families(reader) & self.families(setter):
                continue
            if self.gem_cost(reader) + self.gem_cost(setter) > left + EPSILON:
                continue
            new = list(names)
            for slot, gem in zip(out, (reader, setter)):
                new[slot - 1] = gem
            new += [reader, setter][len(out):]
            tally["trials"] += 1
            if base is None:
                base = self.trial_score("support base") if self.resting() else before
            snap = snap or build.snapshot()
            trial_start = clock.now()
            self.commit(index, new, group)
            if self.resting():
                self.trial_score("support pair")
            tally["last"] = {"pair": [reader, setter], "state": state, "base": round(base, 4), "score": round(build.score, 4)}
            if build.score > base + self.owes(*new) - self.owes(*names) + EPSILON:  # (U282)
                tally["kept"] += 1
                note_trial_seconds("trial", clock.now() - trial_start)
                return True
            self.take_back(index, names, group, before, snap)
            note_trial_seconds("trial", clock.now() - trial_start)
        return False

    def _no_repeat_memory(self, index: int, key: tuple, score: float) -> dict:
        """(SPEED9, NO_REPEAT_SWITCH) Group `index`'s lost families at this state, {family: the score it lost at}, kept
        in self.lost and filled in by supports_round: empty again once the group's gems differ from `key`; a family
        that lost more than RETRY_MOVE from `score` is forgotten (its moves come back in the screen's order)."""
        lost = self.__dict__.setdefault("lost", {})
        held = lost[index][1] if lost.get(index, (None,))[0] == key else {}
        held = {f: s for f, s in held.items() if abs(score - s) <= RETRY_MOVE}
        lost[index] = (key, held)
        return held

    def resting(self) -> bool:
        """(SUPPORT_REST) Whether the support step reads its trials at rest (the switch on and a search to read it)."""
        return SUPPORT_REST and callable(getattr(self, "rest_score", None))

    def trial_score(self, label: str) -> float:
        """A support trial's score: the build's score after its commit (one settle), or with SUPPORT_REST the build read
        at rest (Search._rest_rescore), which then becomes build.score; the reads and seconds are counted (rest_cost)."""
        if not self.resting():
            return self.build.score
        start = clock.now()
        score = self.rest_score(label)
        self.build.score = score
        self.rest_cost["reads"] += 1
        self.rest_cost["seconds"] = round(self.rest_cost["seconds"] + clock.now() - start, 3)
        return score

    @staticmethod
    def with_move(names: list[str], move: tuple[int, str]) -> list[str]:
        slot, name = move
        new = list(names)
        if slot > len(new):
            new.append(name)
        else:
            new[slot - 1] = name
        return new

    def commit(self, index: int, names: list[str], group: dict | None = None, resolve: bool = True) -> None:
        """Set a group's gems. The main group's skill goes in at GEM_LEVEL (gem_list), or at its own level / quality when
        the group already holds it (SEARCH45: an imported build's gem); a meta group (`group` given, not
        the main one) keeps the levels its meta gem and spell were chosen at (usable_level)."""
        if group is None or group["main"]:
            # (SEARCH45) the gems the group holds keep their own level / quality (gem_list: an imported build's)
            held = group if group is not None else next((g for g in self.build.groups() if g["index"] == index), None)
            gems = self.gem_list(names, (held or {}).get("gems"))
        else:
            # (FINALIZE12, POE2T28105: Sword Slash, Weapon 1's Default Attack, has four granted effects of that name
            # (player_melee_1hsword / _sword_shield / _sword_sword / _2hsword); rebuilt by name, setGroup could take
            # another one, PoB's CalcSetup then found no group for the weapon's own and made a bare one, so a support
            # put in "didn't take a socket" (bb94dd783's guard). The held skills keep their own granted effect: skillId)
            kept = {g["name"]: {"name": g["name"], "level": g["level"], "quality": g["quality"],
                                **({"skillId": g["skillId"]} if g.get("skillId") else {})}
                    for g in group["gems"] if not g["support"]}
            gems = [kept.get(n) or {"name": n} for n in names]
        self.build.set_group(index=index, gems=gems)
        if not resolve:
            return  # (SEARCH34: a step of a greedy fill the what-if ranks; its last set is committed with the resolve)
        if self.resolve is not None:
            self.resolve()  # a condition the support turns on can also change the stat set chosen
        elif self.conditions is not None:
            self.conditions.resolve()

    def take_back(self, index: int, names: list[str], group: dict | None, before: float, snap: dict) -> None:
        """Undo a trial move. Setting the old gems again can leave the build below where it was (the main gem goes back
        in at GEM_LEVEL, conditions re-resolve with the trial's sources gone): then the snapshot from before the trial
        goes back, and the build's reverts count it under "support take-back"."""
        self.commit(index, names, group)
        if self.build.score < before - EPSILON:
            self.build.reverts["support take-back"] = self.build.reverts.get("support take-back", 0) + 1
            self.build.restore(snap)

    def discover(self, index: int, names: list[str], options: list[tuple[float, tuple[int, str]]],
                 group: dict | None = None, skip: set | None = None) -> list:
        """A support that is the build's first source of a condition (exposure, onslaught, a
        charge, enough shock chance) is worth more than its what-if shows: the condition only
        turns on once the support is in. The strongest few such supports are tried for real."""
        if self.conditions is None:
            return []
        best: dict[str, tuple[float, tuple[int, str]]] = {}
        for score, move in options:
            if skip and move in skip:
                continue  # (SCOUT_REAL) already lost for real at this state
            if move[1] not in best or score > best[move[1]][0]:
                best[move[1]] = (score, move)
        sources = sorted(((s, m) for name, (s, m) in best.items()
                          if self.conditions.would_enable((self.ctx.gems.get(name) or {}).get("description") or "")),
                         key=lambda x: -x[0])
        found = []
        before, snap = self.build.score, None
        # (MISSING6, U132) a support that only works on the monsters beside your target (Wildfire, Electromagnetism): a what-if reads 0
        # for it, so on a map or Balanced request it gets a real trial too
        from builder.search import missing6, squire

        main_one = group is None or group.get("main")
        packs = missing6.pack_scouts(self.build) & set(best) if main_one and best else set()
        tries = sources[:DISCOVERY_TRIALS]
        # (SQUIRE2: and the supports that give a companion ancestral spirits, which are in our model of its fight alone)
        packs |= squire.spirit_scouts(group) & set(best)
        tries += [best[name] for name in sorted(packs) if best[name] not in tries]
        for _, move in tries:
            if self.support_late("scout"):
                break  # (ROLES15: the scouts read so far still rank)
            snap = snap or self.build.snapshot()
            self.scouting = True
            scout_start = clock.now()
            try:
                self.commit(index, self.with_move(names, move), group)
                main = group is None or group.get("main")  # (a meta group's discover stays one settle: 0 flips there)
                found.append((self.trial_score("support discover") if main else self.build.score, move))
                self.take_back(index, names, group, before, snap)
            finally:
                self.scouting = False
            note_trial_seconds("scout", clock.now() - scout_start)
        return found

    def energy_trials(self, index: int, names: list[str], options: list[tuple[float, tuple[int, str]]],
                      group: dict, skip: set | None = None) -> list:
        """A support that changes the meta skill's Energy (models.META_SUPPORTS: Boundless Energy, Energy Retention) adds
        nothing a what-if sees: the trigger rate is the Energy model's, which runs on a resolve. Each one's best move is
        tried for real."""
        from builder.search import models

        best: dict[str, tuple[float, tuple[int, str]]] = {}
        for score, move in options:
            if skip and move in skip:
                continue  # (SCOUT_REAL) already lost for real at this state
            if move[1] in models.META_SUPPORTS and (move[1] not in best or score > best[move[1]][0]):
                best[move[1]] = (score, move)
        found, before, snap = [], self.build.score, None
        for _, move in best.values():
            if self.support_late("scout"):
                break  # (ROLES15)
            snap = snap or self.build.snapshot()
            self.scouting = True
            scout_start = clock.now()
            try:
                self.commit(index, self.with_move(names, move), group)
                found.append((self.build.score, move))
                self.take_back(index, names, group, before, snap)
            finally:
                self.scouting = False
            note_trial_seconds("scout", clock.now() - scout_start)
        return found

    def drop_unusable(self) -> bool:
        """Take out what the build can't use at the rate PoB calculates (builder/search/usage.py):
        a main-group support whose usage requirement lost its source (required supports stay), or a
        persistent skill gated the same way. First (SEARCHB25), any group a worn item's skill-type ban kills (drop_banned)."""
        banned_out = self.drop_banned()
        if banned_out and self.usage is None and self.resolve is not None:
            self.resolve()
        if self.usage is None:
            return banned_out
        build = self.build
        changed = banned_out
        group = build.main_group()
        if group is not None and (not group["fromItem"] or granted_main(group, False)):
            names = [g["name"] for g in group["gems"]]
            stats = self.usage_stats()
            keep = names[:1] + [n for n in names[1:] if n in self.required_supports or self.usable(n, stats)]
            if len(keep) != len(names):
                self.commit(group["index"], keep)
                changed = True
        group = self.supports_group(build.groups(), meta=True)
        if group is not None:
            names = [g["name"] for g in group["gems"]]
            stats = self.usage_stats()
            keep = [g["name"] for g in group["gems"] if not g["support"] or self.usable(g["name"], stats)]
            if len(keep) != len(names):
                self.commit(group["index"], keep, group)
                changed = True
        while True:
            gated = next((g for g in build.groups() if g["label"] == PERSISTENT_LABEL and g["gems"]
                          and not self.usable(g["gems"][0]["name"])), None)
            if gated is None:
                break
            build.remove_group(gated["index"])
            changed = True
        if changed and self.resolve is not None:
            self.resolve()
        return changed

    def weakest_slot(self, index: int, slots: list[int]) -> int:
        """The support slot whose gem adds least (by disabling each one)."""
        cases = [{"group": index, "slot": s, "remove": True} for s in slots]
        self.hurting = None
        group = next((g for g in self.build.groups() if g["index"] == index), None)
        rises = self.own_rises(group, cases) if group is not None else None
        if rises is not None:  # (MISSING11, U181: the one its own damage misses least)
            return max(zip(rises, slots), key=lambda x: x[0])[1]
        held = [g["name"] for g in group["gems"]] if group is not None else []
        scored = [score + self.owes(*held[s - 1:s])  # (U282: and its money comes back)
                  for (score, _), s in zip(self.build.gem_deltas(cases), slots)]
        score, slot = max(zip(scored, slots), key=lambda x: x[0])
        self.hurting = slot if score > self.build.score + EPSILON else None  # (SEARCHB50: supports_round takes it out)
        return slot

    def take_out(self, index: int, slot: int, group: dict) -> bool:
        """(SEARCHB50, FRESH1's D90) The support in `slot` out for good when the build scores higher without it. The what-ifs for a
        gem in its place keep our models as they stand with it (Hit and Run's walk still charged), so a swap never showed it.
        (U282) One that costs money goes too when its money is worth more than it adds."""
        build, names = self.build, [g["name"] for g in group["gems"]]
        before, snap = build.score, build.snapshot()
        least = before - self.owes(names[slot - 1])
        self.commit(index, names[:slot - 1] + names[slot:], group)
        if build.score > least + EPSILON and not build.worse(least):
            return True
        self.take_back(index, names, group, before, snap)
        return False

    def rebuild_main(self, deadline: float) -> bool:
        """Once per task, after the main group's first full sweep: rebuild its supports around each of the sweep's top
        REBUILD_SEEDS new names (with the task's rng, REBUILD_SEEDS drawn from the top REBUILD_DRAW; that one in, then the open slots filled greedily from the sweep's top REBUILD_POOL),
        and keep the best rebuild if it beats the group as it is. One-swap moves can't leave a set whose better
        alternative differs in several supports at once: gate 4's 2b75d (POE2T645) had three of five round-2 tasks
        stuck on Concentrated Area / Heavy Swing / Deliberation (169K), where Styrn's Ferocity alone scored -0.047 ln,
        while two reached Styrn's Ferocity + Close Combat + Deadly Resolve (406-420K): three supports apart."""
        build = self.build
        if not SUPPORT_REBUILD or self.rebuilt or not self.swept_ranking or clock.now() > deadline:
            return False
        if self.support_late("trial"):
            # (ROLES15: each seed's fill commits with a full resolve; on run1's late state (POE2T34852's timeline) a rebuild
            # begun 0.6 s inside the deadline ended 24 s past it. Not marked done: a later supports step can run it)
            return False
        self.rebuilt = True
        from builder.search.models import TOTEM_METAS

        group = self.supports_group(build.groups(), False)
        if group is None:
            return False
        index = group["index"]
        names = [g["name"] for g in group["gems"]]
        if any(n in TOTEM_METAS for n in names):
            return False
        first = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(names))
        actives = names[:first]
        # Hollow Form's moved Attack takes one of its sockets, as in supports_round (UNVERIFIED, COVC5's cautious reading)
        cap = SUPPORT_SLOTS - (first - 1 if self.hollow_main(group, False) or Gems.as_side(group, False) else 0)
        kept = [n for n in names[first:] if n in self.required_supports]
        # (not a limited support another group holds: candidates() leaves those out; a sweep's donor moves rank them)
        offered = set(self.candidates(index, build.groups()))
        pool = [n for n in self.swept_ranking[:REBUILD_POOL] if n in offered] + [n for n in names[first:] if n not in kept]
        free = self.budget_left() + sum(self.gem_cost(n) for n in names[first:])  # the budget with no supports in
        before, snap = build.score, build.snapshot()
        before -= self.owes(*names[first:])  # (U282: each set's score less what its money has to earn)
        best_score, best_names = before, names
        seeds = [n for n in pool if n not in names]
        if self.rng is not None and len(seeds) > REBUILD_SEEDS:
            drawn = seeds[:REBUILD_DRAW]
            seeds = [n for n in drawn if n in set(self.rng.sample(drawn, REBUILD_SEEDS))]
        for seed in seeds[:REBUILD_SEEDS]:
            if clock.now() > deadline or self.support_late("trial"):
                break
            if not self.affordable(seed, 0.0, free - sum(self.gem_cost(n) for n in kept)):
                continue
            current = actives + kept + [seed]
            while len(current) - first < cap and clock.now() < deadline and not self.support_late("trial"):
                taken = set().union(*(self.families(n) for n in current[first:]))
                spend = sum(self.gem_cost(n) for n in current[first:])
                options = [n for n in dict.fromkeys(pool) if n not in current and not (self.families(n) & taken)
                           and self.affordable(n, 0.0, free - spend)]
                if not options:
                    break
                self.commit(index, current, group)
                scored = build.gem_deltas([{"group": index, "slot": len(current) + 1, "gem": n} for n in options])
                current = current + [max((sc - self.owes(n), n) for (sc, _), n in zip(scored, options))[1]]
            self.commit(index, current, group)
            earned = build.score - self.owes(*current[first:])
            if earned > best_score + EPSILON:
                best_score, best_names = earned, current
        if best_names is names:
            build.restore(snap)
            return False
        self.commit(index, best_names, group)
        # (a resolve can move the score: keep it only if still better)
        if build.score - self.owes(*best_names[first:]) <= before + EPSILON:
            build.restore(snap)
            return False
        return True

    def optimize_supports(self, deadline: float, rounds: int = 12, allow_sweep: bool = True) -> bool:
        """Weakest-slot moves against the shortlist; once those run out (and if allowed), one
        full sweep of every candidate in every slot. The main group first, then the meta group's, then each granted
        meta group holding a spell, then (SEARCH33) each side group (side_groups), SIDE_SUPPORT_ROUNDS changes each."""

        with self.support_window(deadline):
            return self._optimize_supports(deadline, rounds, allow_sweep)

    def _optimize_supports(self, deadline: float, rounds: int, allow_sweep: bool) -> bool:
        improved = FIRST_FILL and Gems.first_fill(self, deadline)
        improved = Gems.cost_swap(self, deadline) or improved
        granted = [g["index"] for g in self.filled_granted_groups()]
        side = self.side_fill_groups() if SIDE_SUPPORTS else self.free_groups()
        for meta, index in fine_turns.waiting_first(self, [  # (U330 C; off: in this order)
                (False, None), (True, None), *((True, i) for i in granted), *((True, g["index"]) for g in side)]):
            if support_deadline_on() and clock.now() > deadline:
                break  # (ROLES15: the next group's settle and snapshot don't start past the deadline)
            fine_turns.visited(self, meta, index)
            if not meta and index is None and fine_turns.main_rests(self):
                continue
            is_side = index is not None and index not in granted
            if is_side:
                group = next(g for g in side if g["index"] == index)
                key, idle = tuple(x["name"] for x in group["gems"]), self.side_idle.get(index)
                if self.side_names.get(index) != key[0]:  # (a group removed before it moves the indexes after it)
                    self._set_shortlist(True, index, None)
                    self.side_names[index] = key[0]
            sweep = self._shortlist(meta, index) is None
            if is_side:
                if sweep and idle is not None and idle[0] == key and side_unmoved(self.build.score, idle[1]):
                    continue  # its last full sweep found nothing, and neither its gems nor the score have moved since
            settle_meta = meta and callable(self.settle_still) and meta_support_settle_on()
            if settle_meta:  # (SEARCH68: the trials' baseline at rest, not a round behind a new time line)
                self.settle_still()
            pass_start = (self.worth(), self.build.snapshot()) if (  # (SEARCHB33: SUPPORT_PASS_RESTORE's note)
                meta and SUPPORT_PASS_RESTORE and callable(getattr(getattr(self, "build", None), "snapshot", None))) else None
            for _ in range(SIDE_SUPPORT_ROUNDS if is_side else rounds):
                if clock.now() > deadline:
                    break
                if not self.supports_round(full_sweep=sweep, meta=meta, granted=index):
                    if sweep and is_side:
                        self.side_idle[index] = (key, self.build.score)
                    if sweep and not meta and index is None:
                        fine_turns.main_idle(self, self.build.score)
                    if sweep or not allow_sweep:
                        break
                    sweep = True
                    continue
                improved = True
                sweep = False
                if settle_meta:  # (SEARCH68: a kept support can bring its own time line: the next trial's baseline at rest)
                    self.settle_still()
                # A kept move is where the hard stop goes back to, as the tree's kept passives are: a probe's supports
                # step the stop cut went back to the step's start, the main group with no support at all (gate 4's
                # 2b75d, two of five probe lines at 897 DPS, POE2T358)
                if self.checkpoint is not None:
                    self.checkpoint()
            if pass_start is not None and self.worth() < pass_start[0] - EPSILON:
                self.build.restore(pass_start[1])  # (SEARCHB33: the pass ended below its start)
                self.pass_restored = [*(getattr(self, "pass_restored", None) or []), (index, round(pass_start[0], 4))]
                if self.checkpoint is not None:
                    self.checkpoint()
            if not meta and index is None and self.rebuild_main(deadline):
                improved = True
                if self.checkpoint is not None:
                    self.checkpoint()
                for _ in range(rounds):  # then one-swap moves from the rebuilt set, against the sweep's shortlist
                    if clock.now() > deadline or not self.supports_round():
                        break
                    if self.checkpoint is not None:
                        self.checkpoint()
        return improved

    def first_fill(self, deadline: float, sure: int = 0) -> bool:
        """(SEARCHB49, FIRST_FILL's note) The main group's open sockets filled from one what-if ranking of the supports that
        cost nothing: the best of each family that raises the score, all at once, kept when the settled build scores higher;
        else the best two, else the best one. A whole ranking is the next rounds' shortlist; one the time cuts has had the
        likeliest supports first (coarse_fill.quick_prior). True if one set stayed.
        (SEARCHB51, A67-586) `sure`: so many of the sets (the whole one, the best two, the best one) are put in and settled whatever
        the time, for a skill that holds no support at all: the window used to throw the first set away while it settled. A set of
        supports whose damage a model counts (missing6.own_damage) is ranked by that damage, as supports_round does (U181)."""
        from builder.search import coarse_fill

        build, started = getattr(self, "build", None), clock.now()
        if not callable(getattr(build, "groups", None)):
            return False  # (a stand-in build without them: as before)
        groups = build.groups()
        group = self.supports_group(groups, False, None)
        if group is None or not group["enabled"] or (started > deadline and not sure):
            return False
        index = group["index"]
        names, first, open_ = self.socket_use(group, False)
        options = [c for c in self._fill_options(index, names, first, groups) if self.gem_cost(c) <= 0] if open_ > 0 else []
        if not options:
            return False
        data = self._role_gems()
        options.sort(key=lambda c: tuple(-x for x in coarse_fill.quick_prior(group, data, c)))
        too_dear = set(self._reservation_adders(group, options))  # (more Spirit, or an attribute the build lacks: a sweep's to try)
        held, build._gem_trial = getattr(build, "_gem_trial", False), True  # (what-ifs alone: Build.gem_deltas' own full trials wait)
        scored: list[tuple[float, str]] = []
        try:
            while len(scored) < len(options) and (
                    not scored or clock.now() - started < FIRST_FILL_RANKING * (deadline - started)):
                piece = options[len(scored):len(scored) + FIRST_FILL_PIECE]
                cases = [{"group": index, "slot": len(names) + 1, "gem": c} for c in piece]
                rises = self.own_rises(group, cases, standing=True)  # (A67-642: batches that can be compared)
                scored += [(s, c) for (s, _), c in zip(build.gem_deltas(cases), piece)] if rises is None else [
                    (build.score + rise, c) for rise, c in zip(rises, piece)]
        finally:
            build._gem_trial = held
        ranked = sorted(scored, key=lambda x: -x[0])
        if len(scored) == len(options) and ranked[0][0] - ranked[-1][0] > EPSILON:
            self._set_shortlist(False, None, [c for _, c in ranked[:SHORTLIST]])
        picks: list[str] = []
        taken: set[str] = set()
        for score, name in ranked:
            if len(picks) >= open_ or not score > build.score + EPSILON:
                break
            if name not in too_dear and not self.families(name) & taken:
                picks.append(name)
                taken |= self.families(name)
        before = build.score
        for tried, size in enumerate(dict.fromkeys(n for n in (len(picks), 2, 1) if n <= len(picks))):
            if not size or (tried >= sure and clock.now() > deadline):
                break
            with state.unstopped(build) if tried < sure else contextlib.nullcontext():
                snap = build.snapshot()
                self.commit(index, names + picks[:size], group)
                if build.score > before + EPSILON and not build.worse(before):
                    if self.checkpoint is not None:
                        self.checkpoint()
                    return True
                self.take_back(index, names, group, before, snap)
        return False

    def cost_swap(self, deadline: float) -> bool:
        """(SEARCHB49, COST_SWAP's note) On a main its costs hold back: the supports that speak of a cost ranked by what-if in the open
        socket, or in place of each support not required; the best ones really put in, best first, until one scores higher. Once for
        a set of supports and a share paid. True if one stayed."""
        from builder.search.models import mana_cap_scale

        build = getattr(self, "build", None)
        if not COST_SWAP or not callable(getattr(build, "groups", None)) or clock.now() > deadline:
            return False
        paid = mana_cap_scale(build)
        if paid >= COST_SWAP_BELOW:
            return False
        groups = build.groups()
        group = self.supports_group(groups, False, None)
        if group is None or not group["enabled"] or not group.get("main", True):  # (the share paid is the main skill's)
            return False
        index = group["index"]
        names, first, open_ = self.socket_use(group, False)
        key = (tuple(names), round(paid, 2))
        if getattr(self, "cost_swapped", None) == key:
            return False
        self.cost_swapped, started = key, clock.now()
        gems, waited = self.ctx.gems, getattr(self, "cost_waited", None)  # (COST_SWAP_SHARE: (the set and share, those tried for it))
        tried = set(waited[1]) if waited and waited[0] == key else set()
        options = [c for c in self._fill_options(index, names, first, groups)
                   if c not in tried and COST_WORDS.search((gems.get(c) or {}).get("description") or "")]
        slots = [len(names) + 1] if open_ > 0 else [n for n, g in enumerate(group["gems"], start=1)
                                                    if g["support"] and g["name"] not in self.required_supports]
        cases = [{"group": index, "slot": s, "gem": c} for c in options for s in slots]
        if not cases:
            return False
        held, build._gem_trial = getattr(build, "_gem_trial", False), True  # (what-ifs alone, as first_fill's)
        try:
            scored = build.gem_deltas(cases)
        finally:
            build._gem_trial = held
        best: dict[str, tuple[float, int]] = {}
        for (score, _), case in zip(scored, cases):
            if score > build.score + EPSILON and score > best.get(case["gem"], (-math.inf, 0))[0]:
                best[case["gem"]] = (score, case["slot"])
        before = build.score
        for nth, (name, (_, slot)) in enumerate(sorted(best.items(), key=lambda kv: -kv[1][0])[:COST_SWAP_TRIALS - len(tried)]):
            if clock.now() > deadline:
                break
            if nth and clock.now() - started > COST_SWAP_SHARE * (deadline - started):
                self.cost_swapped, self.cost_waited = None, (key, tried)  # (the next support step goes on with the ones left)
                break
            tried.add(name)
            snap = build.snapshot()
            self.commit(index, [*names[:slot - 1], name, *names[slot:]], group)
            if build.score > before + EPSILON and not build.worse(before):
                if self.checkpoint is not None:
                    self.checkpoint()
                return True
            self.take_back(index, names, group, before, snap)
        return False

    # Open sockets (SEARCH34) -------------------------------------------------------------------

    def fill_targets(self, side: bool | None = None) -> list[tuple[bool, int | None, str]]:
        """The groups supports_round fills, as (meta, index, kind): the main group, the meta group, each granted meta
        holding a spell, and with `side` the side groups (side_groups; filled only with SIDE_SUPPORTS on)."""
        targets: list[tuple[bool, int | None, str]] = [(False, None, "main"), (True, None, "meta")]
        granted = [g["index"] for g in self.filled_granted_groups()]
        # (SEARCHB51: another group leads the main support steps: the main group's sockets are filled all the same, after its)
        behind = next((g["index"] for g in self.side_groups() if g["main"]), None)
        targets += [(True, behind, "main")] if behind is not None else []
        granted_in = {*granted, behind}
        targets += [(True, i, "granted") for i in granted]
        free = {g["index"] for g in self.free_groups()}
        if SIDE_SUPPORTS if side is None else side:
            targets += [(True, g["index"], "free" if g["index"] in free else "side") for g in self.side_fill_groups()
                        if g["index"] not in granted_in]
        else:
            targets += [(True, i, "free") for i in sorted(free) if i not in granted]
        return targets

    def socket_use(self, group: dict, meta: bool) -> tuple[list[str], int, int]:
        """A group's gem names, the position of its first support, and its open sockets, as supports_round counts them
        (a meta group's spells, a totem meta's spell and Hollow Form's moved Attack take sockets: the cautious reading)."""
        from builder.search.models import TOTEM_METAS

        names = [g["name"] for g in group["gems"]]
        first = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(names))
        totem = any(n in TOTEM_METAS for n in names)
        used = len(names) - 1 if Gems.as_side(group, meta) or totem or self.hollow_main(group, meta) else len(names) - first
        return names, first, max(0, SUPPORT_SLOTS - used)

    def count_rule(self, name: str) -> str | None:
        """A support whose bonus needs an exact support count, by its game text (Uhtred's Augury: "provided exactly two
        other supports are used with the supported Skill"): that text, else None."""
        m = COUNT_RULE.search((self.ctx.gems.get(name) or {}).get("description") or "")
        return m.group(0) if m else None

    def _fill_options(self, index: int, names: list[str], first: int, groups: list[dict]) -> list[str]:
        """The legal supports one more socket of group `index` could take: offered, allowed, priced, usable, not held,
        no family clash, affordable."""
        stats = self.usage_stats()
        taken = set().union(*(self.families(n) for n in names[first:])) if names[first:] else set()
        left = self.budget_left()
        return [c for c in self.candidates(index, groups) if self.usable(c, stats) and c not in names
                and not (self.families(c) & taken) and self.affordable(c, 0.0, left)]

    def _shorts(self) -> dict[str, float]:
        """(SEARCH70) The build's shortfalls by label (objective.deficits: floors and hard limits), the largest each."""
        out: dict[str, float] = {}
        try:
            for label, amount, _ in self.build.objective.deficits(self.build.stats):
                out[label] = max(out.get(label, 0.0), float(amount))
        except (AttributeError, TypeError):  # (a stand-in build without deficits)
            pass
        return out

    def _spirit_short(self) -> bool:
        return any(label == "Spirit" for label, _, _ in self.build.objective.deficits(self.build.stats))

    def fill_stamp(self) -> int:
        """(FINALIZE1) The gear a fill verdict was read on: every equipped item's slot and text (flasks and charms too)."""
        equipped = getattr(self.build, "equipped", None) or {}
        return hash(tuple(sorted((slot, getattr(o, "raw", None) or getattr(o, "name", None) or "")
                                 for slot, o in equipped.items() if o is not None)))

    def fill_stale(self, entry: dict | None) -> bool:
        """(FINALIZE1) A fill-log entry read on other gear than the build wears now (the switch on)."""
        return bool(entry) and fill_stale_on() and "stamp" in entry and entry["stamp"] != Gems.fill_stamp(self)

    def fill_open(self, deadline: float, kinds: tuple[str, ...] | None = None, unseen: bool = False) -> bool:
        """(SEARCH34) Real trials for every open socket of the groups of `kinds` (FILL_KINDS; comment at FILL_TRIALS).
        Records, per group, what was tried and why a socket stays empty (self.fill_log, read by open_sockets).
        (SEARCH70) `unseen`: only the groups whose gems as they stand the fill hasn't seen (a later step changed them).
        (U330 B) With the quick turn on, the finish (no `kinds` named) looks at the groups with a socket open alone, and fills it:
        it went through every skill from the main one down, 21 to 29 s in most finishes, and ran out of time before it came to
        the skill with five open sockets (Comet, POE2T39939)."""
        from builder.search import quick_turn

        build = self.build
        improved = False
        open_only = kinds is None and quick_turn.on()
        kinds = fill_kinds() if kinds is None else kinds
        for meta, index, kind in self.fill_targets(side=True if "side" in kinds else None):  # (SEARCH40: side fill)
            if kind not in kinds and not (kind == "free" and kinds):  # (a free group whenever the fill is on)
                continue
            group = self.supports_group(build.groups(), meta, index)
            if group is None or not group["enabled"]:
                continue
            index = group["index"]
            if open_only and self.socket_use(group, meta)[2] <= 0:
                continue
            seen = self.fill_log.get((index, tuple(g["name"] for g in group["gems"])))
            if unseen and seen is not None and not Gems.fill_stale(self, seen):  # (FINALIZE1: a stale verdict is retried)
                continue
            entry: dict = {"kind": kind, "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
            # (the group without each support it holds first, while its sockets are still open: filled first, a group
            # holding Uhtred's Augury would keep it with four others, its levels gone)
            # (SEARCH72; BUILDTEST3's bt14: a PoB error in one group's fill ended the whole finalize) an error ends this
            # group's fill only: the build goes back to how it stood before the group, the entry says why
            snap = build.snapshot()
            try:
                if open_only:  # (an exact count, as Uhtred's Augury asks for one, is why a socket stays open: tried without it first)
                    gained = any(self.count_rule(g["name"]) for g in group["gems"]) and self._fill_without_each(index, meta, entry, deadline)
                    improved |= self._fill_sockets(index, meta, kind, entry, deadline) or gained
                else:
                    held = (index, tuple(g["name"] for g in group["gems"]), round(build.score, 6))
                    gained = (getattr(self, "dead_checked", None) != held  # (SEARCHB50, last_look: just checked on this very build)
                              and self._fill_dead(index, meta, kind, entry, deadline))  # (SEARCH70: dead supports out first)
                    gained |= self._fill_without_each(index, meta, entry, deadline)
                    gained |= self._fill_sockets(index, meta, kind, entry, deadline)
                    improved |= gained
            except PobError as error:
                build.restore(snap)
                entry["error"] = pob_error_line(error)
            group = next(g for g in build.groups() if g["index"] == index)
            entry["stamp"] = Gems.fill_stamp(self)  # (FINALIZE1: the gear this verdict was read on)
            self.fill_log[(index, tuple(g["name"] for g in group["gems"]))] = entry
        return improved

    def light_fill(self, deadline: float | None = None) -> dict[int, list[str]]:
        """(FINALIZE12, LIGHT_SUPPORTS' note) Every open socket of a fillable group the full fill didn't decide (its
        fill_log entry cut by the time, stale, or none for the group as it stands) gets the best pick by a cheap ranking:
        ONE what-if batch over its legal supports (a side group's _side_ranked order), its top LIGHT_SUPPORT_TRIES
        committed for real, the first kept when the build scores no lower and no shortfall grows (Spirit included). The
        group's fill_log entry is carried to its new gems with "light" = the picks. Returns {group index: picks}.
        (FINALIZE12, LIGHT_SUPPORT_MAX_SECONDS' note) A kept pick must take a socket (else it is undone and named:
        "light_stuck"); a group gets at most its open count of picks; past `deadline` no further socket is tried
        ("light_cut").
        (LIGHT_FULL_SET's note) When no trial scores no lower, the best tried pick that grows no shortfall goes in
        anyway, else the first further legal support that grows none ("light_forced": pick -> its score change); a
        socket stays empty ("light_none") only when no legal support tried fits."""
        from builder.search import roles as roles_mod

        build = self.build
        done: dict[int, list[str]] = {}
        if not LIGHT_SUPPORTS:
            return done
        kinds = fill_kinds()
        for meta, index, kind in self.fill_targets(side=True if "side" in kinds else None):
            if kind not in kinds and not (kind == "free" and kinds):
                continue
            group = self.supports_group(build.groups(), meta, index)
            if group is None or not group["enabled"]:
                continue
            index = group["index"]
            names, first, open_ = self.socket_use(group, meta)
            entry = self.fill_log.get((index, tuple(names)))
            if open_ <= 0 or (entry is not None and not entry.get("cut") and not Gems.fill_stale(self, entry)):
                continue  # (no socket open, or the full fill judged the group as it stands)
            picks: list[str] = []
            none = False  # (the last socket tried kept nothing: no pick scored no lower / with LIGHT_FULL_SET none fit)
            tried: dict[str, float] = {}
            scores: dict[str, float] = {}  # (FINALIZE12: each trial's score change, for the row's numbers)
            forced: dict[str, float] = {}  # (LIGHT_FULL_SET: picks put in though they scored lower, their score change)
            walls: dict[str, list[str]] = {}  # (each tried pick's grown shortfalls: why it didn't fit)
            stuck = None  # (a pick that didn't take a socket)
            cut = False  # (the deadline came first)
            role_order = None  # (ROLES1: the group's role ranking, made once)
            for _ in range(open_):
                if open_ <= 0:
                    break
                if deadline is not None and clock.now() > deadline:
                    cut = True
                    break
                options = self._fill_options(index, names, first, build.groups())
                if not options:
                    break
                role = self.light_role(group) if kind in ("side", "free") else None
                if role is not None:  # (ROLES1: the group's role's own ranking; roles.py)
                    # (POE2T28909: a batch every socket took the light window, 313 s with 20 sockets untried; ranked
                    # once a group, the order reused for its later sockets)
                    if role_order is None:
                        role_order = self.role_ranked(group, role, len(names) + 1, options)
                    known = set(options)
                    order = [c for c in role_order if c in known] + [c for c in options if c not in set(role_order)]
                    ranked = order[:OWN_LIGHT_TRIES if role == roles_mod.OWN else LIGHT_SUPPORT_TRIES]
                    self.__dict__.setdefault("role_log", {})[index] = role
                elif kind in ("side", "free"):  # (no what-if: a side group's all read 0, SIDE_GAP; models' supports first)
                    adds = self._reservation_adders(group, options) if LIGHT_SPIRIT_AWARE else set()
                    if LIGHT_FREE_FIRST or adds:  # (FINALIZE12: free before priced, then no added reservation first)
                        options = sorted(options, key=lambda c: (LIGHT_FREE_FIRST and self.gem_cost(c) > 0.0, c in adds))
                    order = self._side_ranked(options, [(0.0, {})] * len(options), len(options))
                    ranked = order[:LIGHT_SUPPORT_TRIES]
                else:  # (the main / meta / granted groups' what-ifs rank: one batch)
                    scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": c} for c in options])
                    order = [c for _, c in sorted(zip((s for s, _ in scored), options), key=lambda x: -x[0])]
                    ranked = order[:LIGHT_SUPPORT_TRIES]
                before, snap, shorts = build.score, build.snapshot(), self._shorts()
                dps_before = build.objective.dps(build.stats)
                kept = None
                was_forced = False  # (LIGHT_FULL_SET: the pick went in though it scored lower)
                fits: list[tuple[float, str]] = []  # (FINALIZE12, LIGHT_FULL_SET: the tried picks that grow no shortfall)

                def grows(c: str) -> bool:  # (and records which shortfalls the pick grew, for the row)
                    grown = sorted(k for k, v in self._shorts().items() if v > shorts.get(k, 0.0) + 1e-9)
                    if grown:
                        walls[c] = grown
                    return bool(grown)

                for c in ranked:
                    self.commit(index, names + [c], group)
                    tried[c] = (round(build.objective.dps(build.stats) / dps_before - 1, 4) if dps_before > 0 else 0.0)
                    scores[c] = round(build.score - before, 6)
                    if not grows(c):
                        # (MISSING11, U181: a group ranked by its own damage: one that adds nothing would take the next one's socket)
                        if build.score >= before - EPSILON and (role != roles_mod.OWN or build.score > before + EPSILON):
                            kept = c
                            break
                        fits.append((build.score, c))
                    build.restore(snap)
                if kept is None and LIGHT_FULL_SET:
                    # (THE USER via the manager, 15 Dec 23:25: "it still needs a full set of supports": never leave a
                    # socket empty while any support fits) the best tried pick that grows no shortfall, else the first
                    # of the rest, in the same order, that grows none
                    if not fits:
                        # (ROLES2, AUDIT97 A67-316: the best fit of the rest, not the first: after the first that fits,
                        # at most LIGHT_SUPPORT_TRIES more trials (the light window's budget), stopping at one scoring
                        # no lower, as the ranked trials do)
                        more = None
                        for c in order[len(ranked):]:
                            if deadline is not None and clock.now() > deadline:
                                break
                            if more is not None and (not LIGHT_FORCED_BEST or more >= LIGHT_SUPPORT_TRIES):
                                break
                            self.commit(index, names + [c], group)
                            tried[c] = (round(build.objective.dps(build.stats) / dps_before - 1, 4)
                                        if dps_before > 0 else 0.0)
                            scores[c] = round(build.score - before, 6)
                            fitted = not grows(c)
                            build.restore(snap)
                            if more is not None:
                                more += 1
                            if fitted:
                                fits.append((before + scores[c], c))
                                more = more or 0
                                if scores[c] >= -EPSILON:
                                    break
                    if fits:
                        at = {c: n for n, (_, c) in enumerate(fits)}
                        # (ROLES2, AUDIT97 A67-316: the score has no money term, so a priced pick over a free one that
                        # scores a hair lower spends money spend_leftover could use: free first, then the best score;
                        # a tie: the earlier in the order)
                        key = ((lambda x: (LIGHT_FORCED_BEST and self.gem_cost(x[1]) > 0.0, -x[0], at[x[1]]))
                               if LIGHT_FORCED_BEST else (lambda x: (-x[0], at[x[1]])))
                        kept = min(fits, key=key)[1]
                        self.commit(index, names + [kept], group)
                        was_forced = build.score < before - EPSILON or not LIGHT_FORCED_BEST
                if kept is None:
                    none = True
                    break
                group_now = next(g for g in build.groups() if g["index"] == index)
                names_now, first_now, open_now = self.socket_use(group_now, meta)
                if open_now >= open_ or kept not in names_now:  # (the pick didn't take a socket: undone, the group ends)
                    build.restore(snap)
                    stuck = kept
                    break
                if was_forced:  # (ROLES2, AUDIT97 A67-317: named only once it took its socket, never when undone)
                    forced[kept] = scores[kept]
                picks.append(kept)
                group, names, first, open_ = group_now, names_now, first_now, open_now
            if picks and self.checkpoint is not None:
                self.checkpoint()
            new = dict(entry) if entry is not None else {"kind": kind, "tried": {}, "spirit": [], "dropped": {},
                                                          "cut": True, "untried": []}
            new.update(light=picks, light_tried=tried, light_scores=scores, light_forced=forced, light_walls=walls,
                       stamp=Gems.fill_stamp(self))
            if none:
                new["light_none"] = True  # (no pick scored no lower: said in open_sockets)
            if stuck is not None:
                new["light_stuck"] = stuck  # (FINALIZE12: the pick the group didn't take, undone)
            if cut:
                new["light_cut"] = True
            self.fill_log[(index, tuple(names))] = new
            done[index] = picks
            if picks:
                from builder.search import unfinished

                unfinished.note(self, "supports", f"{names[0]}'s group", len(picks), len(picks) + open_, "sockets", (
                    "the full support fill's time ran out before this group; the light fill put in "
                    + ", ".join(f"{p} ({tried.get(p, 0.0):+.1%} DPS on its real trial)" for p in picks)
                    + ", each the top of a cheap ranking, kept because the build scored no lower"
                    + ("" if not forced else "; " + ", ".join(
                        f"{p} went in though the score fell {-v:.4g}" for p, v in forced.items())
                       + " (every group ends with every socket filled while a support fits: THE USER, 15 Dec)")
                    + "; a full fill may do better"))
        return done

    def _fill_sockets(self, index: int, meta: bool, kind: str, entry: dict, deadline: float) -> bool:
        """One open socket at a time: real trials of its best legal supports by what-if, the best kept if it scores
        higher; `entry` keeps the last socket's trials (the reason it stays open)."""
        build = self.build
        # (SEARCH69: a meta / granted meta group gets the main group's FILL_TRIALS: its what-ifs rank by the triggered
        # spell's damage, and probe POE2T16928's 2 trials went to the two what-if over-reads, Fiery Death / Mana Flare)
        trials = FILL_SIDE_TRIALS if kind in ("side", "free") else FILL_TRIALS
        improved = False
        while True:
            group = next(g for g in build.groups() if g["index"] == index)
            names, first, open_ = self.socket_use(group, meta)
            if open_ <= 0:
                break
            if clock.now() > deadline:
                entry["cut"] = True
                entry["untried_sockets"] = open_
                break
            options = self._fill_options(index, names, first, build.groups())
            entry["tried"], entry["spirit"] = {}, []
            if not options:
                break
            scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": c} for c in options])
            # (SEARCH70, SUPPORT_STRICT) the whole what-if order: past its best `trials`, further batches while none of
            # the tried scores higher and time is left, up to FILL_MAX_TRIALS (the what-if over-reads a support our
            # models zero, Living Lightning's PoB entry: its best few can all be dead)
            cap = max(trials, FILL_MAX_TRIALS) if support_strict_on() else trials
            ranked = [c for _, c in sorted(zip((s for s, _ in scored), options), key=lambda x: -x[0])][:cap]
            if kind == "side":
                ranked = self._side_ranked(options, scored, cap)
            if kind == "side" or not group.get("main", True):  # (SEARCHB51, A67-641: also the group that leads the main steps)
                own = self.own_rises(group, [{"group": index, "slot": len(names) + 1, "gem": c} for c in options])
                if own is not None:  # (MISSING11, U181)
                    ranked = [c for _, c in sorted(zip(own, options), key=lambda x: -x[0])][:cap]
            entry["legal"] = len(options)
            before, snap = build.score, build.snapshot()
            dps_before = build.objective.dps(build.stats)
            short_before = self._spirit_short()
            short_now = self._shorts()  # (SEARCH70: what a trial that adds DPS yet scores lower costs, by name)
            entry["costs"] = {}
            best, best_score = None, before
            for i, c in enumerate(ranked):
                if i > 0 and i % trials == 0 and best is not None:
                    break  # (a batch found a gain: the next batch isn't needed)
                if clock.now() > deadline:
                    entry["cut"] = True
                    entry["untried"] = ranked[i:]
                    break
                self.commit(index, names + [c], group)
                dps = build.objective.dps(build.stats)
                entry["tried"][c] = round(dps / dps_before - 1, 4) if dps_before > 0 else 0.0
                if not short_before and self._spirit_short() and dps > dps_before:
                    entry["spirit"].append(c)  # (it adds damage but reserves more Spirit than is left)
                if dps > dps_before and build.score <= before + EPSILON:
                    # (SEARCH70; SEARCH69's park item 4: "Bleed III +168.9% DPS but scored lower than empty", unsaid why)
                    worse = [label for label, amount in self._shorts().items() if amount > short_now.get(label, 0.0) + 1e-9]
                    if worse:
                        entry["costs"][c] = worse
                if build.score > best_score + EPSILON:
                    best, best_score = c, build.score
                build.restore(snap)
            defence = False
            if best is None and kind == "free":
                best = self._free_defence_pick(index, names, group, options, before, snap, deadline)
                defence = best is not None
            if best is None:
                break
            self.commit(index, names + [best], group)
            # (a resolve can move the score: keep it only if still higher; a free group's defence pick only if no lower)
            if build.score < before - EPSILON if defence else build.score <= before + EPSILON:
                build.restore(snap)
                break
            improved = True
            if self.checkpoint is not None:
                self.checkpoint()
        return improved

    def _fill_dead(self, index: int, meta: bool, kind: str, entry: dict, deadline: float) -> bool:
        """(SEARCH70, SUPPORT_STRICT) Each support the group holds (not a required one) taken out for real: when the
        group scores no lower without it (a dead support: Living Lightning II on a skill with no Lightning hit), its
        socket is filled by _fill_sockets' real trials. A fill that scores higher is kept; a removal that scores higher
        on its own is kept too (the support cost score); else the dead support goes back, named in entry["dead"] with
        what was tried (dead_support_rows). The build is whole on return."""
        if not support_strict_on():
            return False
        build = self.build
        group = next(g for g in build.groups() if g["index"] == index)
        names, first, _ = self.socket_use(group, meta)
        required = Gems.required_in(self, group, meta)
        improved = False
        for out in [n for n in names[first:] if n not in required]:
            if clock.now() > deadline:
                entry["cut"] = True
                break
            group = next(g for g in build.groups() if g["index"] == index)
            names = [g["name"] for g in group["gems"]]
            if out not in names:
                continue
            before, snap = build.score, build.snapshot()
            self.commit(index, [n for n in names if n != out], group)
            if build.score < before - EPSILON:
                build.restore(snap)  # (it pays: stays)
                continue
            alone = build.score
            sub: dict = {"kind": kind, "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
            self._fill_sockets(index, meta, kind, sub, deadline)
            if build.score > before + EPSILON:
                held = next(g for g in build.groups() if g["index"] == index)
                entry.setdefault("dead", {})[out] = {
                    "replaced": [g["name"] for g in held["gems"] if g["support"] and g["name"] not in names]
                    or (["(left empty: the group scores higher without it)"] if alone > before + EPSILON else []),
                    "tried": sub["tried"]}
                improved = True
                if self.checkpoint is not None:
                    self.checkpoint()
                continue
            build.restore(snap)
            entry.setdefault("dead", {})[out] = {"replaced": [], "tried": sub["tried"], "cut": sub["cut"]}
        return improved

    def budget_guard(self) -> list[str]:
        """(SEARCH71, BUDGET_GUARD) While the build is over its budget, take out the priced support (not a required one)
        whose removal scores highest, a support that alone covers the overrun first; each removal real (commit, score).
        Returns a plain note per support taken out, and one for an overrun left (gear's)."""
        if not BUDGET_GUARD:
            return []
        from builder.search import missing9

        build, notes = self.build, []
        for _ in range(BUDGET_GUARD_MAX):
            over = build.spent() - self.ctx.budget
            if over <= 1e-9:
                break
            best = None
            groups = build.groups()
            copies = Counter(g["name"] for group in groups for g in group["gems"] if g["support"])
            for group in groups:
                names = [g["name"] for g in group["gems"]]
                required = self.required_supports if group["main"] else set()
                for gem in group["gems"]:
                    cost = 0.0
                    if gem["support"] and gem["name"] not in required:  # (A67-610: an owned one's copies beyond the owned)
                        cost = self.gem_cost(gem["name"]) or missing9.extra_copy_cost(self.ctx, gem["name"], copies[gem["name"]])
                    if cost <= 0:
                        continue
                    snap = build.snapshot()
                    self.commit(group["index"], [n for n in names if n != gem["name"]], group)
                    key = (cost >= over - 1e-9, build.score)
                    build.restore(snap)
                    if best is None or key > best[0]:
                        best = (key, group["index"], gem["name"], cost)
            squire = missing9.squire_group(build, self.ctx, groups)  # (A67-610: his copy of your weapon is money spent too)
            if squire:
                snap = build.snapshot()
                build.remove_group(squire[0])
                key = (squire[1] >= over - 1e-9, build.score)
                build.restore(snap)
                if best is None or key > best[0]:
                    best = (key, squire[0], missing9.SQUIRE, squire[1])
            if best is None:
                break
            _, index, name, cost = best
            if name == missing9.SQUIRE:
                before = build.score
                build.remove_group(index)
                notes.append(f"{name} taken out: his copy of your weapon costs {cost:.2f} divine and the build was over its budget "
                             f"(score {before:.4f} -> {build.score:.4f})")
                continue
            group = next(g for g in build.groups() if g["index"] == index)
            before = build.score
            self.commit(index, [g["name"] for g in group["gems"] if g["name"] != name], group)
            notes.append(f"{name} ({cost:.2f} divine) taken out to keep the build within its budget (score "
                         f"{before:.4f} -> {build.score:.4f})")
        over = build.spent() - self.ctx.budget
        if over > 1e-9:
            notes.append(f"WARNING: the build is {over:.2f} divine over its budget after its priced supports were given "
                         f"back: the overrun is {missing9.overrun_of(build, self.ctx)}")
        return notes

    def dead_support_rows(self) -> list[dict]:
        """(SEARCH70) The play guide's WARNING row for each support the fill found worth nothing that stayed (nothing
        legal it tried scored higher): its socket is held by a support that adds no score."""
        from builder.search import play_guide

        rows = []
        dps = max(self.build.objective.dps(self.build.stats), 0.0)  # (SEARCH71: the fields every play-guide row carries)
        for (index, gems), entry in self.fill_log.items():
            group = next((g for g in self.build.groups() if g["index"] == index), None)
            if group is None or tuple(g["name"] for g in group["gems"]) != gems:
                continue  # (a later step changed the group: the reading is not the delivered one's)
            stale = Gems.fill_stale(self, entry)
            for name, dead in (entry.get("dead") or {}).items():
                if dead.get("replaced") or name not in gems:
                    continue
                if stale:
                    # (FINALIZE3; AUDIT79 A67-147: as FINALIZE1's F3 for open sockets, a verdict read on other gear is
                    # never stated as the delivered build's: the row says it wasn't rechecked)
                    rows.append({"var": f"dead_support:{index}:{name}",
                                 "label": f"{gems[0]}: {name} not rechecked as delivered (WARNING)",
                                 "kind": play_guide.BUILD, "counted": False,
                                 "play": f"the fill found {name} added nothing on the gear the build wore then; a later "
                                         "step changed the gear and the late fill didn't try this group again (its time "
                                         f"ran out, or it is off), so whether {name} adds anything as delivered is "
                                         "unchecked. Try the build without it, or another support in its socket",
                                 "dps_with": dps, "dps_without": dps, "change": 0.0, "confidence": "theory"})
                    continue
                tried = sorted(dead["tried"].items(), key=lambda x: -x[1])
                rows.append({"var": f"dead_support:{index}:{name}",
                             "label": f"{gems[0]}: {name} adds nothing (WARNING)", "kind": play_guide.BUILD,
                             "counted": False,
                             "play": f"the build scores no lower without {name}; "
                                     + (f"none of the {len(tried)} supports tried in its socket scored higher: "
                                        + ", ".join(f"{n} {v:+.1%}" for n, v in tried) + " DPS" if tried else
                                        "no other legal support was left to try")
                                     + (" (the fill's time ran out)" if dead.get("cut") else "")
                                     + ". Any support you own that the search couldn't price or offer is worth trying here",
                             # (SEARCH71: report.checklist reads these on every row; without them a delivered build
                             # with a dead support crashed at the result, POE2T16947 KeyError 'dps_without')
                             "dps_with": dps, "dps_without": dps, "change": 0.0, "confidence": "theory"})
        return rows

    def _reservation_adders(self, group: dict, options: list[str]) -> set[str]:
        """(FINALIZE12 round 3 (2), LIGHT_SPIRIT_AWARE) For a group whose skill reserves Spirit, the options that would
        add to its reservation (a Cost & Reservation multiplier or a flat Spirit cost: bridge.supportReservation); an
        empty set for a group that reserves none, or when PoB can't say."""
        # (POE2T28108, the per-support trace on POE2T28105's build: Boundless Energy I / Biting Frost II / Energy
        # Retention left Spirit at 2 spare and the reservation as it was (Cast on Charm Use 10, Tamed Companion 43: a
        # Cost & Reservation multiplier didn't move it); their -8.75 was an "Int requirement" shortfall (0.05): Int
        # supports past the build's Int. Only Mysticism I's flat 15 Spirit hit Spirit (2 -> -13). So the walls are a flat
        # Spirit cost on a reserving group, and PoB's "Support Gems" requirement (5 per socketed support of the
        # colour, this one added: bridge.supportReservation's reqStr / reqDex / reqInt) above the build's attribute)
        try:
            costs = self.build.call("supportReservation", names=list(options)).get("supports") or {}
            have = self.build.call("stats", fields=["Str", "Dex", "Int", "SpiritUnreserved"])
        except Exception:  # noqa: BLE001 (an older bridge, or a stand-in: no reordering)
            return set()
        reserving = any(float(x.get("spiritReserved") or 0) > 0 for x in group.get("skills") or ())
        walls = set()
        for c, v in costs.items():
            flat = float(v.get("spiritFlat") or 0)
            if reserving and flat > 0:
                walls.add(c)
            elif LIGHT_SPIRIT_ANY and flat > float(have.get("SpiritUnreserved") or 0):
                # (ROLES4, POE2T28929: Into the Breach reserves no Spirit, so Mysticism I / II, Atmospheric Mana and
                # Clarity I, each a flat Spirit cost, were ranked first, every trial short of Spirit: 5 sockets empty)
                walls.add(c)
            elif any(float(v.get("req" + a) or 0) > float(have.get(a) or 0) for a in ("Str", "Dex", "Int")):
                walls.add(c)
        return walls

    def _side_ranked(self, options: list[str], scored: list[tuple[float, dict]], trials: int) -> list[str]:
        """(SEARCH40; SIDE_FILL_SWITCH) A side group's real trials: its what-ifs mostly read 0 (probe POE2T7507 on 2b75d:
        196 options for Mace Strike and Raise Shield, none nonzero; on Blasphemy + Temporal Chains only Heightened Curse,
        +0.0007, whose real trial gained +0.021 ln), so the best what-if first, then, among equal what-ifs, the supports a
        model may value past PoB (build.model_gem: an effect only a resolve shows), then the rest in PoB's order."""
        model = getattr(self.build, "model_gem", None)
        keyed = [(-round(score, 6), 0 if model is not None and model(c) else 1, n, c)
                 for n, ((score, _), c) in enumerate(zip(scored, options))]
        return [c for *_, c in sorted(keyed)][:trials]

    def _role_gems(self) -> dict[str, dict]:
        """Every gem's data, granted skills too (Context.all_gems; Context.gems leaves out item-granted Cast on Charm Use)."""
        ctx = getattr(self, "ctx", None)
        gems = dict(getattr(ctx, "gems", None) or {})
        return {**(getattr(ctx, "all_gems", None) or {}), **gems}

    def light_role(self, group: dict) -> str | None:
        """(ROLES1; roles.py) The role a side / free group's light supports are ranked by, from the build as it stands:
        "damage" when its own damage, or the spell it triggers, is counted in Full DPS (its supports' what-ifs read that
        damage); else "defence" for a group whose skill defends (Raise Shield's Block); else "buff" (its effect shows only
        after a resolve: a curse, a mark, an aura, a Remnant, a trigger meta with nothing counted yet, a damage skill the
        build doesn't count). A group no role reads is NOT pure utility (THE USER, 15 Dec ~23:30: only THE USER's answer
        makes it so): ranked like a buff, named in role_candidates for the hand-back. None: POE2_SEARCH_ROLES=0."""
        from builder.search import roles as roles_mod

        if not roles_mod.ROLES_ON:
            return None
        from builder.search import missing6

        if missing6.own_damage(self.build, group) is not None:  # (MISSING11, U181)
            return roles_mod.OWN
        found = roles_mod.group_roles(group, self._role_gems())
        # (POE2T28906: Sword Slash sat in Full DPS pressed 0 times, "no source, 0", so its what-ifs read 0: a group whose
        # pressed skills the press model scales all to 0 isn't counted, and goes to its next role)
        scales = getattr(getattr(self.build, "objective", None), "press_scales", None) or {}
        actives = [g["name"] for g in group.get("gems") or () if not g.get("support")]
        pressed = [scales[n] for n in actives if n in scales]
        counted = not pressed or any(float(v or 0) > 0 for v in pressed)
        if group.get("fullDPS") and counted and (roles_mod.DAMAGE in found or roles_mod.TRIGGER in found):
            return roles_mod.DAMAGE
        if Gems.own_followed(self, group):  # (MISSING11, U182: a model adds its damage, and the what-ifs read it)
            return roles_mod.DAMAGE
        if roles_mod.DEFENCE in found:
            return roles_mod.DEFENCE
        return roles_mod.BUFF

    def role_ranked(self, group: dict, role: str, slot: int, options: list[str]) -> list[str]:
        """(ROLES1) `options` for group `group`'s next socket (`slot`), best first by its role:
        - damage: one what-if batch on the build's score (the group's damage is in Full DPS, so it reads it);
        - defence: one what-if batch on the defence fields (ROLE_DEFENCE_FIELDS), the summed relative rise;
        - buff: the supports whose text names the group's own keywords first (roles.relevance; its what-ifs read 0).
        The batches cover at most ROLE_WHATIF_MAX options, the most relevant first (a search-effort cap, LOW). Ties keep
        FINALIZE12's order: no Spirit / attribute wall first, free before priced, a modelled support first, PoB's order."""
        from builder.search import roles as roles_mod

        gems = self._role_gems()
        adds = self._reservation_adders(group, options) if LIGHT_SPIRIT_AWARE else set()
        model = getattr(self.build, "model_gem", None)
        rel = {c: roles_mod.relevance(group, gems, c) for c in options}
        pre = sorted(options, key=lambda c: (c in adds, -rel[c], LIGHT_FREE_FIRST and self.gem_cost(c) > 0.0,
                                             0 if model is not None and model(c) else 1))
        value = {c: 0.0 for c in options}
        batch = pre[:ROLE_WHATIF_MAX]
        index = group["index"]
        saved = Gems.rank_state(self) if ROLE_RANK_RESTORE and batch and role in (roles_mod.DAMAGE, roles_mod.DEFENCE) else None
        try:
            if role == roles_mod.OWN:  # (MISSING11, U181: every option, for no text says which one raises its damage)
                rises = self.own_rises(group, [{"group": index, "slot": slot, "gem": c} for c in pre])
                value.update(zip(pre, rises or ()))
            elif role == roles_mod.DAMAGE and batch:
                scored = self.build.gem_deltas([{"group": index, "slot": slot, "gem": c} for c in batch])
                value.update({c: s - self.build.score for (s, _), c in zip(scored, batch)})
            elif role == roles_mod.DEFENCE and batch:
                base = {k: float(v or 0) for k, v in self.build.call("stats", fields=list(ROLE_DEFENCE_FIELDS)).items()}
                out = self.build.call("gemDeltas", cases=[{"group": index, "slot": slot, "gem": c} for c in batch],
                                      fields=list(ROLE_DEFENCE_FIELDS), fullDPS=self.build.objective.full,
                                      skipEHP=True)["results"]
                for c, r in zip(batch, out):
                    value[c] = sum((float(r.get(k) or 0) - b) / max(abs(b), 1.0) for k, b in base.items() if k in r)
        except Exception:  # noqa: BLE001 (a stand-in build or an older bridge: the relevance order alone)
            pass
        finally:
            if saved is not None:  # (ROLES16: ROLE_RANK_RESTORE)
                Gems.put_incumbent(self, saved)
        pos = {c: n for n, c in enumerate(pre)}
        return sorted(options, key=lambda c: (c in adds, -round(value[c], 9), pos[c]))

    def own_followed(self, group: dict) -> bool:
        """(MISSING11, U182) Whether an added source follows this group's skills (traced.py), so a what-if on its gems reads that damage."""
        from builder.search import traced

        return group.get("index") in traced.groups(getattr(getattr(self, "assumptions", None), "mods", None))

    def own_rises(self, group: dict, cases: list[dict], standing: bool = False) -> list[float] | None:
        """(MISSING11, U181) For a group whose damage a model counts outside Full DPS (missing6.own_damage), what each gem what-if of
        `cases` (all on this group) adds to that damage, as a share of the batch's middle one (most supports add nothing); None for any
        other group. Read from the rows of its own skills in PoB's Full DPS (not what a support explodes on its own: Concussive
        Runes), with the group counted there for the batch only. Where its cooldown sets how often it hits, a support
        that quickens it ranks at COOLDOWN_RANK (PoB's Full DPS takes the use rate from the attack speed). For ranking: a
        support still needs a real trial to go in. The build is as it was on return (the group's tick put back).
        (SEARCHB51, A67-642) `standing`: as a share of the damage of the group as it stands (one more case, its first gem put in its own
        place), for a caller that compares one batch with another or asks which cases raise it at all."""
        from builder.search import missing6, models

        own = missing6.own_damage(self.build, group)
        if own is None or not cases:
            return None
        if self.own_followed(group):  # (U182: the what-ifs themselves read that damage now, cooldowns and all)
            return [score - self.build.score for score, _ in self.build.gem_deltas(cases)]
        call, index, ticked = self.build.call, group["index"], bool(group.get("fullDPS"))
        if standing:
            head = group["gems"][0]
            cases = [{"group": index, "slot": 1, "gem": head["name"], **({"level": head["level"]} if head.get("level") else {})}, *cases]

        read: list[float] = []
        try:
            if not ticked:
                call("setGroup", index=index, fullDPS=True, fields=[])
            for start in range(0, len(cases), 50):
                for r in call("gemDeltas", cases=cases[start:start + 50], fields=["FullDPS", "SkillDPS"], fullDPS=True,
                              skipEHP=True)["results"]:
                    read.append(sum(float(e.get("dps") or 0) * models.entry_count(e.get("count")) for e in r.get("SkillDPS") or ()
                                    if (e.get("name") or "") in own["skills"]))
        finally:
            if not ticked:
                call("setGroup", index=index, fullDPS=False, fields=[])
        now = 0.0
        if standing:
            now, read, cases = read[0], read[1:], cases[1:]
        dealt = sorted(v for v in read if v > 0)
        if not dealt:
            return [0.0] * len(cases)
        base = now if now > 0 else dealt[len(dealt) // 2]
        held = [g["name"] for g in group["gems"]]

        def recovery(name: str | None) -> float:
            return self.cooldown_recovery(name) if own["cooldown"] and name else 0.0

        texts = self._role_gems()

        def quick(name: str | None) -> bool:
            return bool(name and ATTACK_QUICK.search((texts.get(name) or {}).get("description") or ""))

        return [(0.0 if quick(case.get("gem")) else value / base - 1) + recovery(case.get("gem"))
                - recovery(held[case["slot"] - 1] if case["slot"] <= len(held) else None)
                for value, case in zip(read, cases)]

    def cooldown_recovery(self, name: str) -> float:
        """What a support that quickens cooldowns by its game text is ranked at (COOLDOWN_RANK); 0 for another."""
        return COOLDOWN_RANK if COOLDOWN_QUICK.search((self._role_gems().get(name) or {}).get("description") or "") else 0.0

    def own_trials(self, index: int, names: list[str], group: dict, cases: list[dict], moves: list[tuple[int, str]],
                   skip: set | None = None) -> list | None:
        """(MISSING11, U181) The OWN_TRIALS moves that raise such a group's own damage most (own_rises), each tried for real, as
        energy_trials does: (its real score, the move). None for any other group."""
        rises = self.own_rises(group, cases)
        if rises is None:
            return None
        best: dict[str, tuple[float, tuple[int, str]]] = {}
        for rise, move in zip(rises, moves):
            if not (skip and move in skip) and (move[1] not in best or rise > best[move[1]][0]):
                best[move[1]] = (rise, move)
        found, before, snap = [], self.build.score, None
        for _, move in sorted(best.values(), key=lambda x: -x[0])[:OWN_TRIALS]:
            if self.support_late("scout"):
                break
            snap = snap or self.build.snapshot()
            self.scouting = True
            scout_start = clock.now()
            try:
                self.commit(index, self.with_move(names, move), group)
                found.append((self.build.score, move))
                self.take_back(index, names, group, before, snap)
            finally:
                self.scouting = False
            note_trial_seconds("scout", clock.now() - scout_start)
        return found

    def rank_state(self) -> dict | None:
        """(ROLES16: ROLE_RANK_RESTORE) The build's state before a ranking batch, as put_incumbent takes it back (the
        build's snapshot, the conditions' and assumptions' own attributes); None for a stand-in build with no snapshot."""
        if not callable(getattr(self.build, "snapshot", None)):
            return None
        return {"snap": self.build.snapshot(), "conditions": Gems.owner_state(getattr(self, "conditions", None)),
                "assumptions": Gems.owner_state(getattr(self, "assumptions", None))}

    def role_candidates(self) -> list[dict]:
        """(ROLES1) The enabled non-main groups no role reads (roles.candidates): THE USER's question-card candidates,
        each with what was checked. Never marked pure utility here."""
        from builder.search import roles as roles_mod

        return roles_mod.candidates(self.build.groups(), self._role_gems())

    def _defence(self) -> dict[str, float]:
        stats = self.build.call("stats", fields=list(FREE_DEFENCE_FIELDS))
        return {k: float(stats.get(k) or 0) for k in FREE_DEFENCE_FIELDS}

    def _free_defence_pick(self, index: int, names: list[str], group: dict, options: list[str], before: float,
                           snap: dict, deadline: float) -> str | None:
        """(SEARCH36) For a free group's socket that no support raises the score in: the support that raises defence
        most (FREE_DEFENCE_FIELDS, summed relative rise), lowering no defence field and not the score; None if none.
        The build is back at `snap` on return."""
        build = self.build
        base = self._defence()
        best, best_rise = None, 0.0
        for c in options:
            if clock.now() > deadline:
                break
            self.commit(index, names + [c], group)
            if build.score >= before - EPSILON:
                now = self._defence()
                if all(now[k] >= base[k] - 1e-6 for k in base):
                    rise = sum((now[k] - base[k]) / max(abs(base[k]), 1.0) for k in base)
                    if rise > best_rise + 1e-9:
                        best, best_rise = c, rise
            build.restore(snap)
        return best

    def zero_groups(self) -> list[dict]:
        """(SEARCH36; FREE_DEFENCE_FIELDS' comment) The side groups whose every skill has a 0 Cost & Reservation
        multiplier as PoB applies it (Purity of Fire / Ice / Lightning, Impurity)."""
        return [g for g in self.side_groups() if g["skills"]
                and all(isinstance(x.get("reservationMultiplier"), (int, float)) and abs(x["reservationMultiplier"]) < 1e-9
                        for x in g["skills"])]

    def free_groups(self) -> list[dict]:
        """The zero-multiplier groups whose supports cost no Spirit, filled on every request: 0.5 only. 1.0 (ITEMS1;
        1.0.0 line 1752, the user 8 Dec: "Retire it with 1.0"): "Fixed a bug where support gems that applied additional
        spirit reservation to the skill they supported would have that additional reservation ignored when socketed into
        a Purity skill": none are free (Impurity too: RESEARCH101 R101-8, MEDIUM: one 0% multiplier serves all four)."""
        return [] if rules10.on() else self.zero_groups()

    def side_fill_groups(self) -> list[dict]:
        """The side groups SIDE_SUPPORTS fills: all of them. Under 1.0 a Purity / Impurity group is filled like any other,
        its supports paying their Spirit: the bridge reserves it (bridge.lua installPurityCharge, BRIDGE_RULES10)."""
        return self.side_groups()

    def free_notes(self) -> list[str]:
        """(SEARCH36) A plain note for each free group holding a support that adds Spirit (the user, 22 Nov: "that's not
        an exploit, that's just how the game is built"). 1.0: a note for each Purity / Impurity group instead
        (free_groups, side_fill_groups)."""
        notes = []
        if rules10.on():
            for g in self.zero_groups():
                supports = [x["name"] for x in g["gems"] if x["support"]]
                if supports and any(float(x.get("extraSpirit") or 0) > 0 for x in g["skills"]):
                    # (RESEARCH101 R101-65, the manager 22:31: MEDIUM-LOW, RE-CHECK at 1.0) the bridge charges the
                    # supports' Spirit after reservation efficiency (spiritReserved); the full-Spirit reading is the
                    # other row, with its size
                    full = sum(float(x.get("extraSpirit") or 0) for x in g["skills"])
                    charged = sum(float(x.get("spiritReserved") or 0) for x in g["skills"])
                    other = (f"; other reading (efficiency not applied to it): {full:g} Spirit, {full - charged:g} less "
                             "spare Spirit" if full > charged else "")
                    notes.append(f"{g['gems'][0]['name']}: {', '.join(supports)} pay their Spirit, {charged:g} after "
                                 "reservation efficiency (1.0 charges supports' Spirit in a Purity / Impurity skill: "
                                 "1.0.0 line 1752; Impurity: MEDIUM; efficiency on it: MEDIUM-LOW, RESEARCH101 R101-65, "
                                 f"RE-CHECK at 1.0{other})")
            return notes
        for g in self.free_groups():
            supports = [x["name"] for x in g["gems"] if x["support"]]
            if supports and any(float(x.get("extraSpirit") or 0) > 0 for x in g["skills"]):
                notes.append(f"{g['gems'][0]['name']}: {', '.join(supports)} cost no Spirit (Purity / Impurity's 0% cost "
                             "multiplier makes supports in it free; recheck at 1.0)")
        return notes

    def _fill_without_each(self, index: int, meta: bool, entry: dict, deadline: float) -> bool:
        """For a group with open sockets, each support it holds taken out and the open sockets filled greedily by what-if,
        scored for real; kept only if higher. A support whose bonus needs a support count (count_rule: Uhtred's Augury)
        is why a group can stay below its sockets; this tries the other side of that choice (2b75b: the 5-support sets
        beat the Uhtred's Augury set by 26-34%, SEARCH33's POE2T5475 / 5477)."""
        build = self.build
        group = next(g for g in build.groups() if g["index"] == index)
        names, first, open_ = self.socket_use(group, meta)
        if open_ <= 0:
            return False
        before, snap = build.score, build.snapshot()
        dps_before = build.objective.dps(build.stats)
        best_score, best_names = before, None
        required = Gems.required_in(self, group, meta)
        outs = [n for n in names[first:] if n not in required]
        for i, out in enumerate(outs):
            if clock.now() > deadline:
                entry["cut"] = True
                entry["undropped"] = outs[i:]
                break
            # (greedy by what-if, each step set WITHOUT the resolve and only the last set committed with it: a commit +
            # resolve per step took 163-293 s a build (POE2T5503), and one what-if round for every socket at once missed
            # how the supports interact (-18% / -21% on the two Uhtred's builds where the greedy set won +6% / +16%,
            # POE2T5507))
            current = [n for n in names if n != out]
            self.commit(index, current, group, resolve=False)
            while len(current) - first < len(names) - first - 1 + open_ + 1:
                options = [c for c in self._fill_options(index, current, first, build.groups()) if c != out]
                if not options:
                    break
                scored = build.gem_deltas([{"group": index, "slot": len(current) + 1, "gem": c} for c in options])
                current = current + [max(zip((sc for sc, _ in scored), options))[1]]
                self.commit(index, current, group, resolve=False)
            self.commit(index, current, group)
            entry["dropped"][out] = {"with": current[first:], "dps": round(build.objective.dps(build.stats) / dps_before - 1, 4)
                                     if dps_before > 0 else 0.0}
            if build.score > best_score + EPSILON:
                best_score, best_names = build.score, current
            build.restore(snap)
        if best_names is None:
            return False
        self.commit(index, best_names, group)
        if build.score <= before + EPSILON:
            build.restore(snap)
            return False
        if self.checkpoint is not None:
            self.checkpoint()
        return True

    def open_sockets(self) -> list[dict]:
        """(SEARCH34) Every open support socket in the delivered build's fillable groups, with why it is open: a WARNING
        (the user's rule: a red flag to justify by score). Reasons: a support whose bonus needs an exact support count
        (count_rule: Uhtred's Augury); every support that adds damage reserves more Spirit than is left after the build's
        other Spirit skills; no legal support left to try; or "no legal support helps", with each tried support's real
        DPS change; or the fill never saw the group as it is (time, or a later step changed it)."""
        build = self.build
        log = self.fill_log
        out = []
        for meta, index, kind in self.fill_targets(side=True):
            group = self.supports_group(build.groups(), meta, index)
            if group is None or not group["enabled"]:
                continue
            names, first, open_ = self.socket_use(group, meta)
            if open_ <= 0:
                continue
            entry = log.get((group["index"], tuple(names)))
            reasons = []
            kinds = fill_kinds()  # (SEARCH40: the side fill's switch)
            if kind not in kinds and not (kind == "free" and kinds):
                out.append({"group": group["index"], "kind": kind, "skill": names[0], "supports": names[first:],
                            "open": open_, "reasons": [SIDE_GAP if kind == "side" else
                                                       "not tried: the fill is off (POE2_SEARCH_FILL=0)" if not FILL_KINDS else
                                                       "not tried: the fill covers the main group only (the manager's 06:58)"]})
                continue
            for n in names[first:]:
                if (rule := self.count_rule(n)):
                    dropped = (entry or {}).get("dropped", {}).get(n)
                    reasons.append(f"{n}: its levels need its exact support count ({rule})"
                                   + (f"; without it, filled with {', '.join(dropped['with'])}: {dropped['dps']:+.1%} DPS"
                                      if dropped else ""))
            if entry is None:
                reasons.append("not tried as delivered (finalize's fill never saw the group in this state)")
            elif Gems.fill_stale(self, entry):
                # (FINALIZE1, BUILDTEST7 F3: the verdict was read on other gear; never stated as this build's reason)
                reasons.append("not tried as delivered: a later step changed the gear after the fill tried this group, "
                               "and the late fill didn't try it again (its time ran out, or it is off)")
            else:
                if entry.get("error"):  # (SEARCH72: a PoB error ended this group's fill; the build kept as it was)
                    reasons.append(f"PoB refused a trial ({entry['error']}): this group's fill stopped there")
                if entry["spirit"]:
                    reasons.append("Spirit: " + ", ".join(entry["spirit"]) + " add damage but reserve more Spirit than is "
                                   "left after the build's other Spirit skills")
                tried = sorted(entry["tried"].items(), key=lambda x: -x[1])
                if tried:
                    # (SEARCH70; COV80 (h): "no legal support helps" was said after the what-if's best 4 of many)
                    legal = entry.get("legal")
                    reasons.append(f"none of the {len(tried)} supports tried"
                                   + (f" (the what-if's best of {legal} legal)" if legal and legal > len(tried) else "")
                                   + " scored higher than empty: " + ", ".join(
                                       f"{n} {v:+.1%}" + (f" (it costs: {', '.join(entry['costs'][n])})"
                                                          if n in (entry.get("costs") or {}) else "") for n, v in tried)
                                   + " DPS")
                elif not entry["cut"]:
                    reasons.append("no legal support left to try (offered, allowed, priced, usable, affordable, no clash)")
                if "light" in entry:  # (FINALIZE12: the light fill reached the group after the full fill's time ran out)
                    light_tried = sorted((entry.get("light_tried") or {}).items(), key=lambda x: -x[1])
                    if entry.get("light_stuck"):  # (FINALIZE12: a pick the group didn't take, undone)
                        end = (f"its pick {entry['light_stuck']} didn't take a socket when set in the group (undone), "
                               "so the light fill stopped there")
                    elif entry.get("light_cut"):
                        end = "its time window ran out before this socket"
                    elif entry.get("light_none") or not entry["light"]:
                        scores = entry.get("light_scores") or {}
                        walls = entry.get("light_walls") or {}
                        end = (("found no further support that fits: each one tried grows a shortfall"
                                if LIGHT_FULL_SET else "found no further support that scores no lower than empty")
                               + (": tried " + ", ".join(
                                   f"{n} {v:+.1%} DPS" + (f" (score {scores[n]:+.4f}"
                                                          + (f", it costs {self.gem_cost(n):.2f} divine" if
                                                             self.gem_cost(n) > 0 else "")
                                                          + (f", short of {', '.join(walls[n])}" if n in walls else "")
                                                          + ")" if n in scores else "")
                                   for n, v in light_tried) if light_tried else ""))
                    else:
                        end = "found no legal support left to try"
                    reasons.append("the full fill's time ran out; the light fill (one ranking and up to "
                                   f"{LIGHT_SUPPORT_TRIES} real trials a socket) "
                                   + (f"put in {', '.join(entry['light'])} and " if entry["light"] else "")
                                   + ("".join(f"(it put in {n} though the score fell {-v:.4g}: no pick scored no lower, "
                                              "and a socket stays filled while a support fits) "
                                              for n, v in (entry.get("light_forced") or {}).items()))
                                   + end)
                elif entry["cut"]:
                    reasons.append("the fill's time ran out: not tried "  # (FINALIZE9: its window scales now)
                                   + "; ".join(x for x in (
                                       ("supports " + ", ".join(entry.get("untried") or [])) if entry.get("untried") else "",
                                       (f"{entry['untried_sockets']} socket(s) at all") if entry.get("untried_sockets") else "",
                                       ("the group without " + ", ".join(entry.get("undropped") or []))
                                       if entry.get("undropped") else "") if x)
                                   or "finalize's time ran out")
            out.append({"group": group["index"], "kind": kind, "skill": names[0], "supports": names[first:],
                        "open": open_, "reasons": reasons})
        return out

    def open_socket_rows(self, sockets: list[dict]) -> list[dict]:
        """The play guide's row for each group with an open support socket (open_sockets): a warning, no DPS moved."""
        from builder.search import play_guide

        dps = max(self.build.objective.dps(self.build.stats), 0.0)
        return [{"var": f"open_sockets:{o['group']}", "label": f"{o['skill']}: {o['open']} empty support socket"
                 f"{'s' if o['open'] > 1 else ''} (WARNING)", "kind": play_guide.BUILD, "counted": False,
                 "play": "left empty because " + "; ".join(o["reasons"]) + ". Any support you own that the search "
                         "couldn't price or offer is worth trying here",
                 "dps_with": dps, "dps_without": dps, "change": 0.0, "confidence": "theory"} for o in sockets]

    # Main active skill -------------------------------------------------------------------------

    @staticmethod
    def active_options(group: dict) -> list[tuple[int, int | None, int | None, str | None]]:
        """(skill, skill part, stat set, the stat set's label) for every choice in the group."""
        options = []
        for i, skill in enumerate(group["skills"], start=1):
            parts = list(range(1, len(skill["parts"]) + 1)) or [None]
            labels = skill.get("statSets") or []
            # (SEARCH35; MECHB53's POE2T4809 / 4810, RESEARCH45 R45-8 / R45-9) a stat set whose own stats carry
            # base_deal_no_damage (bridge noDamageSets; a minion skill's never) deals no damage in the game, but PoB
            # scores it ("Load Hailstorm Rounds" with the crossbow's damage, chosen over Hailstorm Rounds): never a
            # choice. Per SET: a multi-set skill's later sets (Rolling Slam's slams, Tempest Bell's) stay
            no_damage = set(skill.get("noDamageSets") or [])
            stat_sets = [n for n in range(1, len(labels) + 1) if n not in no_damage] if labels else [None]
            if labels and not stat_sets:
                continue
            options += [(i, part, s, labels[s - 1] if s else None) for part in parts for s in stat_sets]
        return options

    @staticmethod
    def on_no_damage_set(group: dict) -> bool:
        """(SEARCH35) Whether the group's calculated skill is on a stat set that deals no damage (bridge noDamageSets)."""
        skills = group.get("skills") or []
        index = group.get("mainActiveSkill") or 1
        if not 0 < index <= len(skills):
            return False
        skill = skills[index - 1]
        current = skill.get("statSet") or 1
        return current in (skill.get("noDamageSets") or [])

    def never_sets(self, group: dict) -> set[tuple[int, str]]:
        """(GEM60; MECH128's finding on test_engine_models' meta-group build) {(skill, stat set label)} of the group's
        calculated skill that the build's own set model says no use makes: a "set_shares" entry of 0 in the assumptions'
        notes (GEM22's per-set uses a use, written from the build's sources, e.g. models.stun_set_model's Shockwave with
        no Heavy Stun primer, a gated set with no Infusion, Falling Thunder's Projectiles with no Power Charge). Such a set
        is not a way to play: before, it stayed a choice that its model only cut on the boss DPS ("kept 10% under ...
        so the search keeps" the plain set), and the clear score still counted its area (the Shockwave hitting 2.55
        targets vs 1: balanced value 32.27 vs 23.19 at x0.255), so the search rested on it (an OVERCOUNT of the clear
        half). Only notes whose labels all belong to the calculated skill's sets are read (the models write them for
        the main skill only)."""
        from builder.search.models import number

        skills = group.get("skills") or []
        index = group.get("mainActiveSkill") or 1
        if not 0 < index <= len(skills) or getattr(self, "assumptions", None) is None:
            return set()
        labels = set(skills[index - 1].get("statSets") or [])
        never: set[tuple[int, str]] = set()
        from builder.preview.skills import HELPER_SKILLS  # (MECHR15: Shadow Assault's hidden Shade Dash, POE2T31225)
        from builder.search.follow_ups import FOLLOWS  # (MECHR64: Embrace The Fall, only after its throw)

        from builder.search.models import TOTEM_BUILT_IN

        names = {s.get("name") for s in skills}
        held = names | {g.get("name") for g in group.get("gems") or []}  # (MECHR64: a support's hidden skill: Shade Explosion)
        for i, skill in enumerate(skills, start=1):
            parent = HELPER_SKILLS.get(skill.get("name") or "") or FOLLOWS.get(skill.get("name") or "")
            if parent and parent in held:
                never |= {(i, label) for label in skill.get("statSets") or [None]}
            # (MECHR16 row 3; real PoB POE2T31244, an OVERCOUNT x1/up) a totem placer (PoB's TotalDPS 0) whose built-in
            # skill is in the group: its uses ARE the built-in's, whose Full DPS entry holds the damage. As the
            # calculated skill (Full DPS kept it on a tie) every main-keyed totem line (models.totem_count_model's
            # "Totems up", the Mana cap, the reach) went on the placer's name and missed the entry: Shockwave Totem at
            # 0.52 totems up scored PoB's whole Shockwave Slam 146.6. The Ballistae already chose their bolts.
            built_in = TOTEM_BUILT_IN.get(skill.get("name") or "")
            if built_in and built_in in names:
                never |= {(i, label) for label in skill.get("statSets") or [None]}
        for note in getattr(self.assumptions, "active", None) or []:
            # (MECHR14) a note's "set_never": labels of the calculated skill's sets whose condition the build can't meet
            # (mechr1.charged_set_note: charged Blades with no beam maker); a list, not set_shares, so GEM22's
            # strongest_ailment_model (which takes the first set_shares note) doesn't read it
            gone = note.get("set_never") if isinstance(note, dict) else None
            if gone and set(gone) <= labels:
                never |= {(index, label) for label in gone}
            shares = note.get("set_shares") if isinstance(note, dict) else None
            if not shares or not set(shares) <= labels:
                continue
            # (SEARCH56 / SEARCH57's review) only a share READ as 0: a missing / None share is unknown, the set stays a choice
            never |= {(index, label) for label, share in shares.items() if share is not None and number(share) <= 0}
        return never

    def choice_parts(self, settle: bool, assume: tuple[str, ...]) -> dict | None:
        """(CHOICE_MEMO) The state choose_active_skill reads, part by part; None when it can't be read whole."""
        build = self.build
        if build.snapshot_state is None:
            return None
        try:
            return {"xml": build.call("exportXml")["xml"], "config": build.call("getConfig")["input"],
                    "scoring": build.snapshot_state[0](),
                    # (the resolver's and the assumptions' own state outside the XML and the scoring state: the active
                    # conditions, the distance and movement choices, ... ; a test showed `active` moving across a choice)
                    "conditions": self.plain_state(self.conditions), "assumptions": self.plain_state(self.assumptions),
                    # (the objective whole: its weights move at each escalation, and the choice is the best score)
                    "objective": {k: v for k, v in vars(build.objective).items() if not k.startswith("_")},
                    "call": [settle, list(assume), self.scouting, bool(getattr(self, "settled_choice", False))]}
        except Exception:
            return None

    @staticmethod
    def plain_state(owner) -> dict | None:
        """(CHOICE_MEMO) An object's attributes that are plain data (JSON-able as they are), deep-copied: what a
        remembered choice keys on and puts back; references to other objects (the build, the context) are left out."""
        import copy
        import json

        if owner is None:
            return None
        out = {}
        for k, v in vars(owner).items():
            try:
                json.dumps(v, sort_keys=True)
            except (TypeError, ValueError):
                continue
            out[k] = copy.deepcopy(v)
        return out

    def choice_key(self, settle: bool, assume: tuple[str, ...]) -> str | None:
        """(CHOICE_MEMO) choice_parts as a digest."""
        import hashlib
        import json

        parts = self.choice_parts(settle, assume)
        if parts is None:
            return None
        try:
            text = json.dumps(canonical(parts))
        except (TypeError, ValueError, RecursionError):
            return None  # (an unreadable state: the choice runs as without the memo)
        return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).hexdigest()

    def choose_active_skill(self, settle: bool = True, assume: tuple[str, ...] = ()) -> None:
        """The calculated skill's choice (_choose_active_skill), remembered by state under CHOICE_MEMO."""
        if CHOICE_MEMO not in ("1", "check") or self.build.main_group() is None:
            self._choose_active_skill(settle, assume)
            return
        memo = self.__dict__.setdefault("_choices", {})
        stats = self.__dict__.setdefault("choice_memo", {"asked": 0, "hits": 0, "agree": 0, "disagree": 0,
                                                         "unkeyed": 0, "seconds_saved": 0.0, "differences": []})
        stats["asked"] += 1
        key = self.choice_key(settle, assume)
        if key is None:
            stats["unkeyed"] += 1
            self._choose_active_skill(settle, assume)
            return
        if key in memo and CHOICE_MEMO == "1":
            started = clock.now()
            stats["hits"] += 1
            snap, seconds = memo[key]
            for owner, saved in ((self.conditions, snap.get("conditions")), (self.assumptions, snap.get("assumptions"))):
                for k, v in (saved or {}).items():
                    setattr(owner, k, copy.deepcopy(v))
            self.build.restore(snap)
            stats["seconds_saved"] += max(seconds - (clock.now() - started), 0.0)
            return
        started = clock.now()
        self._choose_active_skill(settle, assume)
        seconds = clock.now() - started
        group = self.build.main_group() or {}
        # (the calculated skill, and each skill's part and stat set: bridge.groups keeps them per skill)
        end = (group.get("mainActiveSkill"), *((k.get("part"), k.get("statSet")) for k in group.get("skills") or []))
        if key in memo:  # (check: the choice ran; compare it with the remembered end)
            stats["hits"] += 1
            snap, _ = memo[key]
            was = snap.get("choice")
            if tuple(was or ()) == end and abs(snap["score"] - self.build.score) <= EPSILON:
                stats["agree"] += 1
            else:
                stats["disagree"] += 1
                if len(stats["differences"]) < 20:
                    stats["differences"].append({"was": repr(was), "now": repr(end), "score_was": snap["score"],
                                                 "score_now": self.build.score})
            return
        snap = self.build.snapshot()
        snap["choice"] = end
        snap["conditions"], snap["assumptions"] = self.plain_state(self.conditions), self.plain_state(self.assumptions)
        memo[key] = (snap, seconds)
        while len(memo) > CHOICE_MEMO_SIZE:
            memo.pop(next(iter(memo)))

    def settled_incumbent(self, group: dict, options: list[tuple], assume: tuple[str, ...]) -> dict | None:
        """(SETTLED_INCUMBENT) The option calculated now, when Search.resolve has just settled the build for it
        (self.settled_choice): settled up to choice_settles - 1 more rounds (the rounds each other option's trial gets),
        then its choice key, main DPS and a snapshot of that state (the build's, the conditions' and the assumptions'
        own). None (every option tried as before) when the switch is off, the call isn't resolve's, the option is no
        longer a choice (or not allowed, or an Infused set: its factor is measured in its trial) or the assumptions carry
        an Infused factor."""
        if not SETTLED_INCUMBENT or not getattr(self, "settled_choice", False) or assume:
            return None
        skills = group.get("skills") or []
        index = group.get("mainActiveSkill") or 1
        if not 0 < index <= len(skills):
            return None
        skill = skills[index - 1]
        part = (skill.get("part") or 1) if skill.get("parts") else None
        stat_set = (skill.get("statSet") or 1) if skill.get("statSets") else None
        option = next((o for o in options if (o[0], o[1], o[2]) == (index, part, stat_set)), None)
        assumptions = self.assumptions
        if (option is None or INFUSED_ELEMENT.search(option[3] or "")
                or (assumptions is not None and getattr(assumptions, "infused", None) is not None)
                or (self.conditions is not None and not self.conditions.allows(option[3], assume))):
            return None
        for _ in range(max(1, getattr(self, "choice_settles", 1)) - 1):
            if not self.settle():
                break
        build = self.build
        snap = build.snapshot()
        return {"option": (index, part, stat_set), "key": build.objective.choice_key(build.stats),
                "dps": main_dps(build.stats), "snap": snap,
                "conditions": self.owner_state(self.conditions), "assumptions": self.owner_state(assumptions)}

    def put_incumbent(self, incumbent: dict) -> None:
        """(SETTLED_INCUMBENT) Put settled_incumbent's saved state back: the build (Build.restore), THEN the conditions'
        and assumptions' own attributes. (SETTLE1, POE2T31917 on Shield Charge bt3: the other order let Build.restore's
        after_load hook Conditions.sync rebuild the active set from PoB's config, which drops a condition held at 0, here
        multiplierRage 0.0; the next resolve wrote it again, so every round 'moved' and ended on the same state.)"""
        self.build.restore(incumbent["snap"])
        for owner, saved in ((self.conditions, incumbent["conditions"]), (self.assumptions, incumbent["assumptions"])):
            for k, v in (saved or {}).items():
                setattr(owner, k, copy.deepcopy(v))

    @staticmethod
    def owner_state(owner) -> dict | None:
        """(SETTLED_INCUMBENT) plain_state's attributes plus those holding sets (Conditions.switched_off), deep-copied."""
        import json

        if owner is None:
            return None

        def plain(o):
            if isinstance(o, (set, frozenset)):
                return sorted(map(repr, o))
            raise TypeError(type(o).__name__)

        out = {}
        for k, v in vars(owner).items():
            try:
                json.dumps(v, default=plain)
            except (TypeError, ValueError):
                continue
            out[k] = copy.deepcopy(v)
        return out

    def named_options(self, group: dict, options: list[tuple]) -> list[tuple]:
        """(SEARCH72; MECHBB5's glory1 via SEARCH71's POE2T16960: Starborn Onslaught named, and the main group delivered
        with Armour Explosion, the triggered support's skill, as PoB's calculated skill: Full DPS's "keep the current
        skill" rule kept it, since it dealt 65.5 DPS, so the ledger, the play guide and dps.main all read Armour
        Explosion) The options of the skill the request NAMES (involvement.is_main on the group's skill names) whose stat
        set deals damage (not in the skill's noDamageSets): the calculated skill is the named main whenever the group
        holds it and it deals damage of its own. [] (no change) when no main is named, the group doesn't hold it, or its
        every set deals none (a named meta or buff: its triggered spell stays a choice). POE2_SEARCH_NAMED_CALC=0: old."""
        from builder.search import involvement

        request = getattr(getattr(self, "ctx", None), "request", None)
        mains = list(getattr(request, "main_skills", None) or []) or [getattr(request, "main_skill", None)]
        main = next((m for m in mains if m), None)  # (MAINRULE1: any named main the group holds)
        if not main or os.environ.get("POE2_SEARCH_NAMED_CALC", "1") == "0":
            return []
        skills = group.get("skills") or []
        out = []
        for option in options:
            skill = skills[option[0] - 1] if 0 < option[0] <= len(skills) else {}
            if any(involvement.is_main(m, skill.get("name")) for m in mains if m)                     and option[2] not in (skill.get("noDamageSets") or ()):
                out.append(option)
        # (a named Meta gem's own skill deals nothing: the spell it triggers is the damage, so the choice stays free)
        types = getattr(getattr(self, "ctx", None), "skill_types", None)
        if out and types is not None and "Meta" in set(types(skills[out[0][0] - 1].get("name")) or ()):
            return []
        # (MECHR16 row 3; real PoB POE2T31247, an OVERCOUNT x1/up) a named totem placer whose built-in skill is in the
        # group (models.TOTEM_BUILT_IN): its uses are the built-in's, which holds the damage and takes the main-keyed
        # totem lines (Gems.never_sets' note). The Ballistae already landed there (their placers deal no damage).
        from builder.search.models import TOTEM_BUILT_IN

        names = {s.get("name") for s in skills}
        built = {TOTEM_BUILT_IN.get(skills[o[0] - 1].get("name") or "") for o in out}
        if out and None not in built and built <= names:
            return [o for o in options if skills[o[0] - 1].get("name") in built
                    and o[2] not in (skills[o[0] - 1].get("noDamageSets") or ())]
        return out

    def pressed_options(self, group: dict, options: list[tuple]) -> list[tuple]:
        """(MISSING11, U194; an OVERCOUNT that also hid the true state) `options` without the skills a support brings, where the group's own gem
        has a skill that deals damage: you press the gem's skill, and the support's (Armour Implosion's Implosion) only follows it. On Full
        DPS both count whichever is the calculated one, but the skill costs are read off the calculated one, and a triggered skill costs
        nothing: a build that could pay no Mana for Furious Slam was calculated as Implosion, the shortfall gone and Furious
        Slam's damage counted unpaid (POE2T38706: 14,302 DPS with Mana short 1.0, against 8,238 with none), and its Bear form's Armour
        gone too (2,444 to 0). A group whose own gem deals no damage keeps every choice. (checked: the 104 skills the support gems of PoB's
        Gems.lua and game-27643583's skill files bring: 100 triggered, the other 4 Living Lightning's bolts, which the lightning itself uses)"""
        skills = group.get("skills") or []
        types = getattr(getattr(self, "ctx", None), "skill_types", None)
        if types is None:  # (a stand-in)
            return options
        # (U305) nor one the gem's own pressed skill sets off (follow_ups.own_seconds): a build scored as Freezing Explosion paid
        # neither Mana nor time for the Shattering Palm strikes that make it
        from builder.search.follow_ups import own_seconds

        hits = {skills[o[0] - 1].get("name") for o in options if 0 < o[0] <= len(skills)
                and o[2] not in (skills[o[0] - 1].get("noDamageSets") or ())}
        second = {n for n, maker in own_seconds(getattr(self, "build", None), group.get("index")).items() if maker in hits}
        own = [o for o in options if 0 < o[0] <= len(skills) and not skills[o[0] - 1].get("fromSupport")
               and skills[o[0] - 1].get("name") not in second]
        if len(own) == len(options) or not any(
                {"Attack", "Damage", "DamageOverTime"} & set(types(skills[o[0] - 1].get("name")) or ()) for o in own):
            return options
        return own

    def _choose_active_skill(self, settle: bool = True, assume: tuple[str, ...] = ()) -> None:
        """Pick which of the main group's skills, skill parts and stat sets PoB calculates (e.g. the
        triggered skill a persistent gem grants, or Explosive Spear's explosion). Each option is
        scored with conditions and assumptions settled for it, since a stat set can be a condition's
        source (the Frenzy-Charged explosion ignites). A stat set that needs a condition
        (conditions.STAT_SET_NEEDS) is a choice only while the resolver has evidence for it, or
        while a what-if `assume`s it (settle=False leaves the config as it is)."""
        build = self.build
        group = build.main_group()
        if group is None:
            return
        options = self.active_options(group)
        named_options = getattr(self, "named_options", None)  # (a stand-in gems object without it: the old choice)
        named = named_options(group, options) if named_options is not None else []
        never_sets = getattr(self, "never_sets", None)  # (a stand-in gems object without it: the old behaviour)
        never = (never_sets(group) if NEVER_SETS and not assume and never_sets is not None  # (a what-if keeps every set)
                 else set())
        if named:
            options = named
        elif build.objective.full:
            # On Full DPS every skill counts whichever is calculated, so the score barely moves between them and the
            # choice drifted to a buff or a support-granted skill: gate 2b75b delivered Explosive Transmutation's buff
            # (MECHC8, 15:20) and Living Lightning (15:34, its plain DPS 0) as the main skill, not Transmutation
            # Explosion (SEARCH7, Defect B). The skill the search chose on its own DPS stays; only its parts and stat
            # sets are chosen here (a calculated skill with no DPS of its own may still change)
            skills = group["skills"]
            pressed = getattr(self, "pressed_options", None)  # (a stand-in gems object without it: the old choice)
            options = pressed(group, options) if pressed is not None else options  # (MISSING11, U194)
            index = group.get("mainActiveSkill") or 1
            current = skills[index - 1]["name"] if 0 < index <= len(skills) else None
            # (MECHR16 row 3, POE2T31246) not a set never_sets rules out: a current skill that is no choice (a totem
            # placer beside its built-in skill) left the options to itself, and never_sets then had nothing left
            kept = [o for o in options if skills[o[0] - 1]["name"] == current and (o[0], o[3]) not in never]
            if kept and main_dps(build.stats) > 0:
                options = kept
        if never:
            left = [o for o in options if (o[0], o[3]) not in never]
            if left and len(left) < len(options):
                options = left
        index_now = group.get("mainActiveSkill") or 1
        if len(options) == 1 and (self.on_no_damage_set(group) or (options[0][0] != index_now and bool(
                0 < index_now <= len(group["skills"]) and group["skills"][index_now - 1].get("fromSupport")))  # (MISSING11, U194)
                                  or (options[0][0] != index_now and any(i == index_now for i, _label in never))):
            # (MECHR16) or the one choice left is another skill than the calculated one, which never_sets ruled out
            # (SEARCH35) the calculated set deals no damage and one choice is left: it becomes the calculated one
            active, part, stat_set, _ = options[0]
            build.set_group(index=group["index"], mainActiveSkill=active, skillPart=part, statSet=stat_set)
            if settle:
                self.settle()
            return
        if len(options) <= 1:
            return
        settle_fn = self.settle if settle else None
        assumptions = self.assumptions
        # (SETTLED_INCUMBENT) the option calculated now, scored and saved in the state the build was settled to for it
        incumbent_of = getattr(self, "settled_incumbent", None)  # (a stand-in gems object without it: as before)
        incumbent = incumbent_of(group, options, assume) if settle_fn is not None and incumbent_of else None
        if assumptions is not None:
            assumptions.infused, assumptions.infused_skipped = None, {}
        best = None
        plain: dict[int, float] = {}  # each skill's plain cast's main-skill DPS, for its Infused sets
        plain_set: dict[int, tuple] = {}  # and its (part, stat set), to put back on a skill left on an Infused trial
        tried: list[dict] = []
        for active, part, stat_set, label in options:
            if incumbent is not None and (active, part, stat_set) == incumbent["option"]:
                # (SETTLED_INCUMBENT) no trial from another option's leftovers: its key is its own settled state's
                if active not in plain:
                    plain[active], plain_set[active] = incumbent["dps"], (part, stat_set)
                if best is None or incumbent["key"] > best[0]:
                    best = (incumbent["key"], active, part, stat_set, None)
                continue
            infused = None
            element = INFUSED_ELEMENT.search(label or "")
            if element is not None:
                # An Infused set (Elemental Infusions): a choice only with that element's Infusions coming in, at the
                # share of casts they cover (Assumptions.infusion_share); its damage counts as plain + share x the gain
                if settle_fn is None or assumptions is None or active not in plain:
                    continue
                if self.conditions is not None and not self.conditions.allows(label.replace(element.group(0), ""), assume):
                    continue  # (whatever else the set needs, e.g. Frenzy-Charged)
                element = element.group(1).capitalize()
                # (Snap consumes an ailment on the boss: each at its real share of the fight, MECH36; before, only one
                # up 90% of it counted, MECH31's leftover cut-off)
                ailments = ({var: getattr(self.conditions, "uptimes", {}).get(var, 1.0) for var in self.conditions.active}
                            if self.conditions else {})
                # (any supply at all first, on the plain cast's numbers: a build without a source pays no evaluation for
                # the set; the share itself is read on the Infused cast, whose casts per second differ)
                share, basis = assumptions.infusion_share(element, ailments)
                if share <= 0:
                    assumptions.infused_skipped[label] = INFUSED_NOTE + f" ({basis})"
                    continue
                build.set_group(index=group["index"], mainActiveSkill=active, skillPart=part, statSet=stat_set)
                settle_fn()
                share, basis = assumptions.infusion_share(element, ailments)
                raw = main_dps(build.stats)
                # The plain cast's DPS read again in THIS settled state, the stat set switched with nothing re-settled:
                # the Infused trial's settle can turn a box on that the plain cast's own settle left off, and a factor
                # of two states pins the skill to the other state's damage (2b75e, MECH87's POE2T4106: the plain cast
                # read with Shocked off, the Infused one with it on, factor 0.201 instead of 0.367 and Shock counted
                # below zero, fair 116,065 instead of 176,021; MECH88)
                before_part, before_set = plain_set[active]
                build.set_group(index=group["index"], mainActiveSkill=active, skillPart=before_part, statSet=before_set)
                base = main_dps(build.stats)
                build.set_group(index=group["index"], mainActiveSkill=active, skillPart=part, statSet=stat_set)
                factor = (base + share * (raw - base)) / raw if raw > 0 else 1.0
                infused = {"label": label, "factor": factor, "share": share, "basis": basis + INFUSED_SCALED_NOTE,
                           # (the two casts' (skill part, stat set), for the factor measured again after the flow's last
                           # state change: refresh_infused, SEARCH28)
                           "skill": active, "plain": [before_part, before_set], "set": [part, stat_set]}
                assumptions.infused = infused
            elif self.conditions is not None and not self.conditions.allows(label, assume):
                continue
            else:
                build.set_group(index=group["index"], mainActiveSkill=active, skillPart=part, statSet=stat_set)
            if settle_fn is not None:
                # (SEARCH49; MECHC75's Titan, POE2T0565 / 0566) each option settled to rest, up to self.choice_settles
                # rounds (inner.DISTANCE_SETTLES where the choice is final, 1 mid-search, as the distance's
                # SEARCH41 rule): one settle scores an option on the numbers the option tried before it left behind
                # (the fight length and the models that read a round behind): the Aftershock set read 'Skill cost
                # sustain: Life' short 1.12 on the Impact set's 243 s fight, key 1.84 against its own 8.54
                for _ in range(max(1, getattr(self, "choice_settles", 1))):
                    if not settle_fn():
                        break
            if infused is None and active not in plain:
                plain[active], plain_set[active] = main_dps(build.stats), (part, stat_set)
            # (SEARCH39: damage, then the hard shortfall, then DPS against the floors at their base weight:
            # Objective.choice_key)
            key = build.objective.choice_key(build.stats)
            if best is None or key > best[0]:
                best = (key, active, part, stat_set, infused)
            if infused is not None:
                tried.append(infused)
                assumptions.infused = None
        if best is None:
            best = (None, *options[0][:3], None)
        if incumbent is not None and tuple(best[1:4]) == incumbent["option"]:
            # (SETTLED_INCUMBENT) it stays: its settled state back as it was (the trials' leftovers gone with it)
            self.put_incumbent(incumbent)
            return
        if assumptions is not None:
            assumptions.infused = best[4]
            for infused in tried:
                if infused is not best[4]:
                    assumptions.infused_skipped[infused["label"]] = (
                        f"scores lower than another cast with {infused['share']:.0%} of casts Infused ({infused['basis']})")
        # A skill with an Infused set that isn't the calculated one goes back to its plain cast: the stat set stays on
        # the skill (from this choice's trial or an earlier choice) when another becomes the calculated one, and Full
        # DPS counted it as Infused at every cast (2b75e, POE2T244: Mana Flare chosen, Ice Nova left Cold-Infused with no
        # source, 2,267,697 delivered against 741,063 plain)
        for skill, (part, stat_set) in plain_set.items():
            labels = group["skills"][skill - 1].get("statSets") or []
            if skill != best[1] and any(INFUSED_ELEMENT.search(label) for label in labels):
                build.set_group(index=group["index"], mainActiveSkill=skill, skillPart=part, statSet=stat_set)
        build.set_group(index=group["index"], mainActiveSkill=best[1], skillPart=best[2], statSet=best[3])
        if settle_fn is not None:
            for _ in range(max(1, getattr(self, "choice_settles", 1))):  # (SEARCH49: to rest where final, as above)
                if not settle_fn():
                    break
            if best[4] is not None and best[1] in plain_set:
                self._infused_in_scored_state(group, best, plain_set[best[1]], settle_fn)

    def _infused_in_scored_state(self, group: dict, best: tuple, plain: tuple, settle_fn) -> None:
        """The Infused factor measured again in the state it's scored in (MECH88): the trial's settle resolved the
        conditions for a cast Infused EVERY time (bigger hits: more Freeze / Shock, Comet's triggers), but the factor is
        applied where only `share` of casts are, and there the conditions settle lower, which moves the two sets' ratio
        (2b75e, POE2T4113 / 4114: plain / Infused 0.257 in the trial, 0.296 in the scored state). So: the factor taken
        off (assumptions re-applied, nothing re-settled), both sets read in that state, and the new factor installed,
        until it moves under 1% (at most INFUSED_ROUNDS). The factor is applied BEFORE each settle: a settle resolves the
        conditions from the stats it finds, so one right after the unscaled reads would settle the all-Infused world."""
        build, assumptions, infused = self.build, self.assumptions, best[4]
        for _ in range(INFUSED_ROUNDS):
            assumptions.infused = infused
            assumptions.apply()
            settle_fn()  # (the scaled world's conditions)
            assumptions.infused = None
            assumptions.apply()
            raw = main_dps(build.stats)  # (the Infused set is the calculated one)
            build.set_group(index=group["index"], mainActiveSkill=best[1], skillPart=plain[0], statSet=plain[1])
            base = main_dps(build.stats)
            build.set_group(index=group["index"], mainActiveSkill=best[1], skillPart=best[2], statSet=best[3])
            old, share = infused["factor"], infused["share"]
            infused["factor"] = (base + share * (raw - base)) / raw if raw > 0 else 1.0
            if abs(infused["factor"] - old) <= 0.01 * max(old, 1e-9):
                break
        assumptions.infused = infused
        assumptions.apply()
        settle_fn()

    def refresh_infused(self) -> bool:
        """The Infused factor measured again in the finished build's state (SEARCH28; the manager's routing of MECH88's
        leftover): choose_active_skill measures it where the skill is chosen, but finalize's later steps (play choices,
        press rates, granted presses, uptime weighing, fillers) move the conditions again, and a factor read in an
        earlier state pins the skill to that state's damage (2b75e: 0.273 measured, 0.314 at the flow's end, MECH88).
        Runs _infused_in_scored_state on the calculated skill if it is still the Infused set chosen. Returns True if the
        factor moved."""
        build, assumptions = self.build, self.assumptions
        infused = getattr(assumptions, "infused", None) if assumptions is not None else None
        group = build.main_group()
        if not infused or self.settle is None or group is None or "plain" not in infused or "set" not in infused:
            return False
        active = group.get("mainActiveSkill") or 1
        if active != infused.get("skill"):
            return False
        old = infused["factor"]
        best = (None, active, infused["set"][0], infused["set"][1], infused)
        self._infused_in_scored_state(group, best, tuple(infused["plain"]), self.settle)
        return abs(infused["factor"] - old) > 1e-9

    # Persistent skills -------------------------------------------------------------------------

    def entry_level(self, name: str) -> int:
        """(SEARCHB50, FRESH1's D40, an OVERCOUNT below character level 90) The level a skill gem goes in at: the highest the
        character's LEVEL allows, at most GEM_LEVEL. (The attributes come from the tree and the gear, which aren't there yet
        when a build is set up: an attribute short is a requirement the search has to meet, as before.) Every skill went in at
        level 20, which needs character level 90: at 30 a skill hit for x5 of what that character can use, and the search
        ranked skills and supports on it."""
        return entry_level(self.build, name)

    def usable_level(self, name: str) -> int | None:
        """The highest level of this gem the build's attributes and character level allow."""
        if name not in self._requirements:
            self._requirements.update(self.build.call("gemRequirements", names=[name], maxLevel=GEM_LEVEL)["gems"])
        stats = self.build.stats
        attributes = {key: float(stats.get(field) or 0.0) for key, field in ATTRIBUTES.items()}
        return highest_usable_level(self._requirements[name], attributes, self.ctx.level)

    def persistent_gem(self, name: str) -> list[dict]:
        return [{"name": name, "level": self.usable_level(name) or GEM_LEVEL, "quality": GEM_QUALITY}]

    def persistent_round(self, until: float | None = None) -> bool:
        """Add the best persistent skill that fits in spare Spirit, raise one to a higher gem level
        the attributes now allow, or drop one that doesn't pay. Each is offered at the highest gem
        level the build can use. (SEARCHB49; POE2T37298: 110 Spirit left, the step cut after 21 s of full trials with
        nothing added) `until`: no further full trial starts past it, the best what-ifs being tried first, and the round
        goes on with the best it has read by then."""
        build = self.build
        self._held, self.spirit_unpaid = None, False
        late = lambda: until is not None and clock.now() > until
        groups = build.groups()
        own = [g for g in groups if g["label"] == PERSISTENT_LABEL]
        player_groups = [g for g in groups if not g["fromItem"]]
        present = {g["name"] for group in groups for g in group["gems"]}
        spare_floor = max(0, self.ctx.request.floors.spare_spirit or 0)
        left = self.budget_left()

        best = None
        also: list[tuple] = []  # (SEARCHB49, PERSISTENT_TRIES: every add that read a gain, for when the best one's gain isn't real)
        # No Spirit at all (Embrace the Darkness: "You have no Spirit"): nothing new can fit
        more = None if late() else minion_counts.offer(self, spare_floor, takeback_snapshot)  # (SEARCHB50 row 14)
        costs: dict[str, float] = {}
        if len(player_groups) < gem_group_limit(self.build) and build.stats.get("Spirit"):
            if more is None and self.first_spirit(until, spare_floor):  # (SEARCHB49, SPIRIT_FILL)
                return True
            names = self.persistent_names(present, left)
            scored = build.gem_deltas([{"newGroup": [n], "level": self.usable_level(n), "quality": GEM_QUALITY}
                                       for n in names], skip_ehp=False)
            offers = list(zip(scored, names))
            for (score, stats), name in sorted(offers, key=lambda o: -o[0][0]) if until is not None else offers:
                spirit = stats.get("SpiritUnreserved")
                if not (isinstance(spirit, (int, float)) and spirit >= spare_floor):
                    continue
                if (self.assumptions is not None and self.assumptions.relevant(name) and not late()
                        and (until is None or state.trials_that_fit(build, until - clock.now(), gems=True) != 0)):  # (SEARCHB49)
                    score = self.trial_new_group(name)  # its effect only shows once assumptions update
                if score > build.score + EPSILON:
                    costs[name] = max(0.0, float(build.stats.get("SpiritUnreserved") or 0.0) - spirit)
                    also.append((score, "add", name))
                    if best is None or score > best[0]:
                        best = also[-1]
            curse = None if late() else self.blasphemy_option(present, left, spare_floor)
            if curse is not None and curse[0] > build.score + EPSILON and (best is None or curse[0] > best[0]):
                also.append(best := (curse[0], "curse", curse[1]))
            option = None if late() else getattr(self, "corpse_pair_option", None)  # (a stand-in gems object without it: none)
            pair = option(groups, present, left, spare_floor) if option is not None else None  # (SEARCH72)
            if pair is not None and pair[0] > build.score + EPSILON and (best is None or pair[0] > best[0]):
                best = (pair[0], "corpse", pair[1])
            soul = self.soul_crystal_option(groups)  # (BEAST4, on loan: His Grave Command's Bound Undead)
            if soul is not None and soul > build.score + EPSILON and (best is None or soul > best[0]):
                best = (soul, "soul", None)
        elif build.stats.get("Spirit"):  # (BEAST5, on loan: the slots are full, a companion in place of a group)
            swap = self.companion_swap_option(player_groups, present, left)
            if swap is not None and swap[0] > build.score + EPSILON:
                best = (swap[0], "swap", swap[1:])
        cursed = [g for g in groups if g["label"] == BLASPHEMY_LABEL]
        if own or cursed:
            # (a Blasphemy group goes as a whole: its Curse alone would be a button; disabling the Curse frees its Spirit)
            scored = build.gem_deltas([{"group": g["index"], "slot": 1, "remove": True} for g in own]
                                      + [{"group": g["index"], "slot": 2, "remove": True} for g in cursed], skip_ehp=False)
            for (score, _), group in zip(scored, own + cursed):
                if score > build.score + EPSILON and (best is None or score > best[0]):
                    best = (score, "remove", group["index"])
        if more is not None:  # (SEARCHB50 row 14: against what the best other skill brings for each point of its Spirit)
            spent = costs.get(best[2], 0.0) if best is not None and best[1] == "add" else None
            rival = 0.0 if best is None else (best[0] - build.score) / (more["each"] if spent is None else max(spent, 1e-9))
            if more["worth"] >= rival and minion_counts.take(self, more, rival, spare_floor, takeback_snapshot):
                return True
        if best is None:  # (SEARCHB46 row 4: then more of the persistent minions the build has, with the Spirit left)
            return minion_counts.fill(self, spare_floor, takeback_snapshot) or self.relevel_added()
        before = build.score
        if best[1] == "swap":
            return self.commit_companion_swap(*best[2], before)
        snap = takeback_snapshot(build)  # (SEARCH66: an exact take-back)
        if best[1] == "corpse":
            kept = self.commit_corpse_pair(best[2], before, snap)
            return kept
        if best[1] in ("add", "curse", "soul"):
            from builder.search import models

            gems, label = ((self.persistent_gem(best[2]), PERSISTENT_LABEL) if best[1] == "add"
                           else (self.soul_crystal_gem(), models.SOUL_CRYSTAL_LABEL)
                           if best[1] == "soul" else (self.blasphemy_gems(best[2]), BLASPHEMY_LABEL))
            added = None
            if not self._put_held(_held_key(gems, label)):
                if until is not None and not state.can_resolve(build):  # (SEARCHB49: it would be cut half-way, and nothing kept)
                    self.spirit_unpaid = True
                    return False
                added = build.set_group(gems=gems, label=label)
                if self.resolve is not None:
                    self.resolve()
            # (SEARCH36; the manager's 08:45 22 Nov, MECH100's probe POE2T6419) kept only if the full rescore is HIGHER: a
            # Blasphemy curse's what-if gained (-65.016 vs -65.212) before its gem-level cap was read, the rescore gave
            # exactly nothing, and the group stayed and took spare Spirit
            if build.worse(before) or build.score <= before + EPSILON:
                if snap is not None or added is None:
                    build.restore(snap)
                    return self.next_persistent(also, best, before, snap, until)
                build.remove_group(added["index"])
                if self.resolve is not None:
                    self.resolve()
                return False
        else:
            removed = next(g for g in own + cursed if g["index"] == best[2])
            build.remove_group(best[2])
            if self.resolve is not None:
                self.resolve()  # its what-if can't see a condition it was the source of go
            if build.worse(before):
                if snap is not None:
                    build.restore(snap)
                    return False
                build.set_group(gems=[{"name": g["name"], "level": g["level"], "quality": g["quality"]}
                                      for g in removed["gems"]], label=removed["label"])
                if self.resolve is not None:
                    self.resolve()
                return False
        return build.score > before + EPSILON

    def persistent_names(self, present: set[str], left: float) -> list[str]:
        """The persistent skills the build may still take: affordable, usable, allowed, at a level its attributes reach."""
        fit: dict = {}
        names = [n for n in self.ctx.persistent_candidates
                 if (n not in present or self.another_beast(n)) and self.affordable(n, 0.0, left) and self.usable(n)
                 and self.allowed(n) and self.weapon_fits(n, fit)]  # (SEARCHB25: a worn skill-type ban; MISSING11 U167)
        # (BEAST5: a Companion past the build's limit can't be summoned; the room is read only when a Companion-
        # creating gem is on offer: a round with none never reaches the companion code, AUDIT53 A53-22)
        if any(self.creates_companion(n) for n in names) and not self.companion_room():
            names = [n for n in names if not self.creates_companion(n)]
        missing = [n for n in names if n not in self._requirements]
        if missing:
            self._requirements.update(self.build.call("gemRequirements", names=missing, maxLevel=GEM_LEVEL)["gems"])
        return [n for n in names if self.usable_level(n)]

    def first_spirit(self, until: float | None, spare_floor: float) -> bool:
        """(SEARCHB49, SPIRIT_FILL's note) The spare Spirit filled from what-ifs, the most gain for its Spirit first, each skill read
        again on the build with the ones before it; then one settle, and the set stays only if the build scores higher. Companions and
        skills a model values (their effect shows only once settled) are the rounds' to try. True if the set stayed."""
        build = self.build
        if not SPIRIT_FILL or until is None:
            return False
        room = state.trials_that_fit(build, until - clock.now(), gems=True)
        if (room is None or room >= SPIRIT_FILL_SETTLES) and not getattr(self, "quick_round", False):  # (U330 B: always in its turn)
            return False
        before, snap = build.score, takeback_snapshot(build)
        if snap is None:
            return False
        offers, added = None, []
        while clock.now() < until:
            groups = build.groups()
            if len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(build):
                break
            here = {g["name"] for group in groups for g in group["gems"]}
            names = [n for n in self.persistent_names(here, self.budget_left()) if (offers is None or n in offers)
                     and not self.creates_companion(n) and not (self.assumptions is not None and self.assumptions.relevant(n))]
            if not names:
                break
            now, spare = build.score, build.stats.get("SpiritUnreserved") or 0.0
            scored = build.gem_deltas([{"newGroup": [n], "level": self.usable_level(n), "quality": GEM_QUALITY} for n in names], skip_ehp=False)
            offers = {}  # name -> (gain per Spirit, gain)
            for (score, stats), name in zip(scored, names):
                spirit = stats.get("SpiritUnreserved")
                if isinstance(spirit, (int, float)) and spirit >= spare_floor and score > now + EPSILON:
                    offers[name] = ((score - now) / max(1.0, spare - spirit), score - now)
            if not offers:
                break
            name = max(offers, key=lambda n: offers[n])
            build.set_group(gems=self.persistent_gem(name), label=PERSISTENT_LABEL)
            added.append(name)
            del offers[name]
            if build.score <= now + EPSILON:  # (its gain wasn't there once it was in: what is in so far is settled below)
                break
        if not added:
            return False
        if not state.can_resolve(build):  # (what the set really gives can't be read before the step's end)
            self.spirit_unpaid = True
            build.restore(snap)
            return False
        if self.resolve is not None:
            self.resolve()
        if build.score > before + EPSILON and not build.worse(before):
            return True
        build.restore(snap)
        return False

    def next_persistent(self, offers: list[tuple], failed: tuple, before: float, snap: Any, until: float | None) -> bool:
        """(SEARCHB49; THE USER's Ice Shot request, POE2T37298: 110 Spirit unspent) The best persistent skill's what-if promised a gain
        its full rescore didn't have: the next best ones, put in and rescored the same way, until one's gain is real. Before, the
        round ended with nothing, and so did every later round: the same false offer came first each time. At most
        PERSISTENT_TRIES a round, the failed one included; with `until`, only while a settle fits what is left."""
        build = self.build
        for score, kind, name in sorted((o for o in offers if o is not failed), key=lambda o: -o[0])[:max(0, PERSISTENT_TRIES - 1)]:
            gems, label = (self.persistent_gem(name), PERSISTENT_LABEL) if kind == "add" else (self.blasphemy_gems(name), BLASPHEMY_LABEL)
            if not self._put_held(_held_key(gems, label)):
                if until is not None and not state.can_resolve(build):
                    self.spirit_unpaid = True
                    continue  # (one further down may be the trial already made)
                build.set_group(gems=gems, label=label)
                if self.resolve is not None:
                    self.resolve()
            if not build.worse(before) and build.score > before + EPSILON:
                return True
            build.restore(snap)
        return False

    def curse_candidates(self, present: set[str], left: float) -> list[str]:
        """Curses (AppliesCurse spells) Blasphemy can turn into auras."""
        return [n for n, gem in self.ctx.gems.items() if not gem["support"] and "AppliesCurse" in gem["skillTypes"]
                and "Meta" not in gem["skillTypes"] and n not in present and self.allowed(n)
                and self.ctx.gem_price(n) is not None and self.affordable(n, 0.0, left) and self.usable(n)
                and self.usable_level(n)]

    def boss_level(self) -> int:
        """(SEARCH62) The level the boss is scored at (assumptions.enemy_level), read once per Gems."""
        if self._boss_level is None:
            from builder.search.assumptions import enemy_level

            try:
                self._boss_level = int(enemy_level(self.build) or 0)
            except (AttributeError, KeyError, TypeError, ValueError):
                self._boss_level = 0
        return self._boss_level

    def curse_reaches(self, name: str, gems: list[dict] | None = None, label: str = CURSE_LABEL) -> bool:
        """(SEARCH62, CURSE_REACH) Whether curse gem `name` at its usable level lands on the boss. A gem with no level
        cap in its data, or whose usable level's cap already reaches, does at once; else the group `gems` (default: the
        curse alone at its usable level) is put in, the cap read at the level PoB gives it with the build's +levels
        (activeSkills levelStats, assumptions.curse_level_caps), and taken out, the build's stats and score as they
        were. A curse that can't reach gets its shortfall in self.curse_short."""
        level = self.usable_level(name)
        rows = self._requirements.get(name) or []
        boss = self.boss_level()
        if level is None or not any(curse_cap([r], r.get("level")) > 0 for r in rows) or boss <= 0:
            return True
        if cap_reaches(curse_cap(rows, level), boss):
            self.curse_short.pop(name, None)
            return True
        from builder.search.assumptions import curse_level_caps

        build = self.build
        stats, score = build.stats, build.score
        group = build.set_group(gems=gems or [{"name": name, "level": level, "quality": GEM_QUALITY}], label=label)
        try:
            caps = curse_level_caps([s for s in build.call("activeSkills", levelStats=[name])["skills"]
                                     if s.get("name") == name])
        finally:
            build.remove_group(group["index"])
            build.stats, build.score = stats, score
        cap = float(caps.get(name, 0.0) or 0.0)
        if cap_reaches(cap, boss):
            self.curse_short.pop(name, None)
            return True
        need = curse_reach_level(rows, boss)
        have = {key: float(build.stats.get(field) or 0.0) for key, field in ATTRIBUTES.items()}
        if need is None:
            short = "no level of the gem the search can use reaches it"
        else:
            parts = [f"character level {need['levelRequirement']} (the build is {self.ctx.level})"
                     if need["levelRequirement"] > self.ctx.level else ""]
            parts += [f"{need[key]:g} {key.capitalize()} (the build has {have.get(key, 0.0):g})"
                      for key in ATTRIBUTES if need.get(key, 0) > have.get(key, 0.0)]
            short = (f"gem level {need['level']} lifts the cap, which needs "
                     + ", ".join(p for p in parts if p)) if any(parts) else f"gem level {need['level']} lifts the cap"
        self.curse_short[name] = (f"{name} at gem level {level} can't curse enemies above level {cap:g} "
                                  f"(skill_curses_cannot_apply_to_targets_above_level) and the boss is level {boss}: "
                                  f"{short}")
        return False

    def curse_damage_supports(self) -> list[str]:
        """Supports whose own text says they support Curse skills and trigger or spawn something (CURSE_DAMAGE)."""
        return sorted(n for n, gem in self.ctx.gems.items() if gem.get("support")
                      and CURSE_DAMAGE.search(gem.get("description") or "") and self.allowed(n)
                      and self.ctx.gem_price(n) is not None and self.usable(n))

    def priced_seeds(self, seeds: list[str], beside: float = 0.0) -> tuple[list[str], list[str]]:
        """(R2) The curse step's seeds the budget has room for one by one, and those that fit together; `beside`: what the curse they
        support costs. CURSE_SEEDS_PRICED off: all."""
        if not CURSE_SEEDS_PRICED:
            return seeds, seeds[:SUPPORT_SLOTS]
        left, together = self.budget_left() - beside, []
        seeds = [n for n in seeds if self.affordable(n, 0.0, left)]
        for name in seeds:
            if len(together) < SUPPORT_SLOTS and self.affordable(name, 0.0, left):
                together.append(name)
                left -= self.gem_cost(name)
        return seeds, together

    def seed_sets(self, seeds: list[str], beside: float = 0.0) -> list[list[str]]:
        """(U330 B) The sets of seeds the curse step tries together. As it was: one, all that fit the budget (priced_seeds). With
        the quick turn on, never two of one family, which the game doesn't let into one skill: Doedre's Undoing stood beside
        Hayoxi's Fulmination and Imminent Doom beside Impending Doom until the finish took two of them out and delivered their
        sockets open (Comet, 30 Dec 2026). The first of each family, then one more set for each seed left out, in its rival's
        place."""
        from builder.search import quick_turn

        if not quick_turn.on():
            return [self.priced_seeds(seeds, beside)[1]]

        def pack(order: list[str]) -> list[str]:
            out: list[str] = []
            taken: set[str] = set()
            left = self.budget_left() - beside
            for name in order:
                if len(out) < SUPPORT_SLOTS and not self.families(name) & taken and (
                        not CURSE_SEEDS_PRICED or self.affordable(name, 0.0, left)):
                    out.append(name)
                    taken |= self.families(name)
                    left -= self.gem_cost(name)
            return out

        sets = [first := pack(seeds)]
        held = set().union(*(self.families(n) for n in first)) if first else set()
        for name in seeds:
            if name not in first and self.families(name) & held and (other := pack([name, *first])) not in sets:
                sets.append(other)
        return sets

    def curse_round(self, deadline: float) -> bool:
        """(SEARCH29) A hand-cast curse seeded with its curse-damage supports (CURSE_SEEDS' note), kept only if higher."""
        build = self.build
        if (not CURSE_SEEDS or not self.curse_task or self.curses_tried or clock.now() > deadline
                or build.main_group() is None):
            return False
        groups = build.groups()
        if (any(g["label"] == CURSE_LABEL for g in groups)
                or len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(self.build)):
            return False
        # (SEARCH49; b15's POE2T0573: Hayoxi's Fulmination, a Lineage support, in the main group AND the seeded curse
        # group, so PoB refused the build) the seeds are put straight into the new group, so those other groups already
        # hold up to the game's limit (used_supports: Lineage, global-benefit and Kalguuran supports) stay out; the fill
        # below already asked candidates(), which leaves them out
        blocked = self.used_supports(groups, except_group=-1)
        seeds = [n for n in self.curse_damage_supports() if n not in blocked]
        if not seeds:
            self.curses_tried = True
            return False
        if not self.priced_seeds(seeds)[0]:
            return False  # (not marked as tried: a later task may have the money)
        stop = min(deadline, clock.now() + CURSE_SECONDS)
        present = {g["name"] for group in groups for g in group["gems"]}
        held = self.blasphemy_held(groups)
        cap = self.ctx.request.max_buttons
        before = build.score
        # (SEARCH66: each trial's remove + undo + resolve left the build where that settle landed, not where it was:
        # negscan's curses step, 67 tasks NEGATIVE, -4.06 ln each on 2b75e; with a snapshot each trial ends restored)
        snap = takeback_snapshot(build)

        def trial(gems: list[dict], fill: bool) -> tuple[float | None, list[dict]]:
            """Commit the group, fill its supports by what-if with fullDPS on (PoB counts a support's damage only
            then), read the settled score with the curse models' own flag, less what the group's money has to earn, undo.
            (score or None over the cap, gems)."""
            undo = self.release_curse(held.get(gems[0]["name"]), gems[0]["name"])
            index = build.set_group(gems=gems, label=CURSE_LABEL)["index"]
            build.set_group(index=index, fullDPS=True)
            while fill and clock.now() < stop and len(gems) - 1 < SUPPORT_SLOTS:
                names = [g["name"] for g in gems]
                taken = set().union(*(self.families(n) for n in names[1:])) if len(names) > 1 else set()
                options = [n for n in self.candidates(index, build.groups()) if self.usable(n)
                           and not (self.families(n) & taken) and self.affordable(n, 0.0, self.budget_left())]
                if not options:
                    break
                scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": n} for n in options])
                top, name = max((sc - self.owes(n), n) for (sc, _), n in zip(scored, options))
                if top <= build.score + EPSILON:
                    break
                gems = gems + [{"name": name}]
                build.set_group(index=index, gems=gems)
            build.set_group(index=index, fullDPS=False)
            if self.resolve is not None:
                self.resolve()
            score = build.score - self.owes(*(g["name"] for g in gems)) if cap is None or len(self.buttons()) <= cap else None
            if snap is not None:
                build.restore(snap)
                return score, gems
            build.remove_group(index)
            undo()
            if self.resolve is not None:
                self.resolve()
            return score, gems

        cut = False
        screened = []
        read = fine_turns.trials_read(self, "curse", before)  # (U330 C: what earlier turns read on this build)
        for curse in self.curse_candidates(present - set(held), self.budget_left()):
            if clock.now() > stop and curse not in read:
                cut = True
                break
            head = {"name": curse, "level": self.usable_level(curse) or GEM_LEVEL, "quality": GEM_QUALITY}
            if CURSE_REACH and curse not in held and not self.curse_reaches(curse, [head]):
                continue  # (SEARCH62: its usable level can't curse the boss; a trial would land nothing)
            together = self.seed_sets(seeds, self.gem_cost(curse))[0]
            if not together:
                continue
            if curse not in read:
                score, _ = trial([head] + [{"name": n} for n in together], False)
                read[curse] = None if score is None else score - before
            if read[curse] is not None:
                screened.append((before + read[curse], curse, head))
        best: tuple[float, list[dict]] | None = None
        for _, curse, head in sorted(screened, key=lambda x: -x[0])[:CURSE_SCREEN_KEEP]:
            single = self.priced_seeds(seeds, self.gem_cost(curse))[0]
            variants = self.seed_sets(seeds, self.gem_cost(curse)) + ([[n] for n in single] if len(single) > 1 else [])
            for variant in variants:
                key = " + ".join([curse, *variant, "filled"])
                if key in read:
                    gain, gems = read[key]
                elif clock.now() > stop:
                    cut = True
                    break
                else:
                    score, gems = trial([head] + [{"name": n} for n in variant], True)
                    gain = None if score is None else score - before
                    if clock.now() <= stop or len(gems) > SUPPORT_SLOTS:  # (else the clock stopped its fill: read again)
                        read[key] = gain, gems
                    elif fine_turns.on():
                        cut = True
                if gain is not None and gain > EPSILON and (best is None or before + gain > best[0]):
                    best = (before + gain, gems)
        self.curses_tried = not cut  # (a trial the time box cut runs again on the line's next task)
        if best is None:
            return False
        undo = self.release_curse(held.get(best[1][0]["name"]), best[1][0]["name"])
        build.set_group(gems=best[1], label=CURSE_LABEL)
        if self.resolve is not None:
            self.resolve()
        if build.score - self.owes(*(g["name"] for g in best[1])) <= before + EPSILON:  # (a resolve can move the score: keep it only if still better)
            if snap is not None:
                build.restore(snap)
                return False
            build.remove_group(next(g for g in build.groups() if g["label"] == CURSE_LABEL)["index"])
            undo()
            if self.resolve is not None:
                self.resolve()
            return False
        return True

    @staticmethod
    def blasphemy_held(groups: list[dict]) -> dict[str, int]:
        """(SEARCH32) Curses that only a Blasphemy group holds: {curse: that group's index}. The seeded trial used to skip
        every curse already in the build, so a Despair on Blasphemy was never tried hand-cast with its curse-damage
        supports: on 2b75b's delivered I2 (61,550, POE2T5429) the reference's hand-cast Despair group (Impending Doom,
        Spell Echo, Burning Inscription, Doedre's Undoing, Abiding Hex) reads 140,711, and 163,684 with Blasphemy off
        (one Despair on the boss either way; Blasphemy's Spirit freed)."""
        where: dict[str, set[int]] = {}
        aura: set[int] = set()
        for group in groups:
            for gem in group["gems"]:
                where.setdefault(gem["name"], set()).add(group["index"])
                if gem["name"] == BLASPHEMY:
                    aura.add(group["index"])
        return {name: next(iter(found)) for name, found in where.items()
                if name != BLASPHEMY and len(found) == 1 and found <= aura}

    def release_curse(self, index: int | None, curse: str) -> Callable[[], None]:
        """Take `curse` out of the Blasphemy group `index` (the group switched off when only Blasphemy is left), for a
        hand-cast trial of it; returns the undo. A no-op for a curse no Blasphemy group holds."""
        build = self.build
        group = next((g for g in build.groups() if g["index"] == index), None) if index is not None else None
        if group is None:
            return lambda: None
        old = [{k: g[k] for k in ("name", "level", "quality") if k in g} for g in group["gems"]]
        enabled = group.get("enabled", True)
        rest = [g for g in old if g["name"] != curse]
        if all(g["name"] == BLASPHEMY for g in rest):
            build.set_group(index=index, enabled=False)
        else:
            build.set_group(index=index, gems=rest)

        def undo() -> None:
            build.set_group(index=index, gems=old, enabled=enabled)

        return undo

    def blasphemy_gems(self, curse: str) -> list[dict]:
        return [{"name": BLASPHEMY, "level": self.usable_level(BLASPHEMY) or GEM_LEVEL, "quality": GEM_QUALITY},
                {"name": curse, "level": self.usable_level(curse) or GEM_LEVEL, "quality": GEM_QUALITY}]

    def corpse_main(self, groups: list[dict]) -> str | None:
        """(SEARCH72) The main group's skill that needs a corpse each use (models.CORPSE_TYPES, not CORPSE_OPTIONAL), or
        None."""
        from builder.search import models

        main = next((g for g in groups if g.get("main")), None)
        for gem in (main or {}).get("gems") or []:
            types = set((self.ctx.gems.get(gem["name"]) or {}).get("skillTypes") or [])
            if not gem.get("support") and models.CORPSE_TYPES & types and gem["name"] not in models.CORPSE_OPTIONAL:
                return gem["name"]
        return None

    def corpse_pair_option(self, groups: list[dict], present: set[str], left: float,
                           spare_floor: float) -> tuple[float, tuple[str, str]] | None:
        """(SEARCH72; BUILDTEST3's bt14 via the manager 10 Dec 03:16, ruled 05:17 on THE USER's skill-synergy rule) A main
        that needs a corpse each use (Detonate Dead) on a build with no corpse supply (corpse_offered: no Sacrifice, no
        killable adds) scores 0 on a lone boss. The one player source the models know is Sacrifice (models.CORPSE_SOURCES;
        checked there, AUDIT27 A27-15), which lets the corpse skill use a living undead Reviving minion (models.
        sacrifice_corpses, RESEARCH26 R26-68): useless alone, so the pair is ONE candidate: Sacrifice + a persistent
        undead minion (the game data's CreatesUndeadMinion + Persistent: the Skeletal minions, Summon Spectre; the
        bridge's `undead` reads the same type), each offered (bans, price, budget) and usable, two groups' room left.
        The models read the pair only after a resolve, so each is a REAL trial (commit both, resolve, read, take back),
        the minions in what-if Full DPS order, CORPSE_PAIR_TRIALS of them; the pair is ranked by the whole build's score
        (the main's gain: the named-main floor holds). (score, (Sacrifice, minion)) of the best that leaves spare Spirit
        at the floor, or None. POE2_SEARCH_CORPSE_PAIR=0: never tried."""
        from builder.search import models

        build = self.build
        if os.environ.get("POE2_SEARCH_CORPSE_PAIR", "1") == "0" or self.corpse_main(groups) is None:
            return None
        sacrifice = models.SACRIFICE
        if sacrifice in present or self.corpse_offered(present):
            return None
        if len([g for g in groups if not g["fromItem"]]) + 2 > gem_group_limit(build):
            return None
        usage = self.usage_stats()
        if not (self._offered(sacrifice, left, usage) and self.usable_level(sacrifice)):
            return None
        minions = [n for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                   and {"CreatesUndeadMinion", "Persistent"} <= set(gem.get("skillTypes") or ())
                   and self._offered(n, left, usage) and self.usable_level(n)]
        if not minions:
            return None
        if len(minions) > CORPSE_PAIR_TRIALS:
            scored = build.gem_deltas([{"newGroup": [n], "level": self.usable_level(n), "quality": GEM_QUALITY}
                                       for n in minions], skip_ehp=True)
            minions = [n for _, n in sorted(zip([sc for sc, _ in scored], minions), reverse=True)[:CORPSE_PAIR_TRIALS]]
        best = None
        for minion in minions:
            score, spirit = self.trial_corpse_pair(sacrifice, minion)
            self.__dict__.setdefault("corpse_pair_log", []).append(
                {"pair": [sacrifice, minion], "score": round(score, 4), "spirit": spirit})
            if spirit is not None and spirit >= spare_floor and (best is None or score > best[0]):
                best = (score, (sacrifice, minion))
        return best

    def trial_corpse_pair(self, sacrifice: str, minion: str) -> tuple[float, float | None]:
        """(SEARCH72) Both groups added for real, resolved and read, then taken back: (score, unreserved Spirit)."""
        build = self.build
        snap = takeback_snapshot(build)
        added = [build.set_group(gems=self.persistent_gem(n), label=PERSISTENT_LABEL) for n in (sacrifice, minion)]
        if self.resolve is not None:
            self.resolve()
        score, spirit = build.score, build.stats.get("SpiritUnreserved")
        if snap is not None:
            build.restore(snap)
        else:
            for group in reversed(added):
                build.remove_group(group["index"])
            if self.resolve is not None:
                self.resolve()
        return score, (spirit if isinstance(spirit, (int, float)) else None)

    def commit_corpse_pair(self, pair: tuple[str, str], before: float, snap) -> bool:
        """(SEARCH72) The pair committed, kept only if the full rescore is HIGHER (as an added persistent group)."""
        build = self.build
        added = [build.set_group(gems=self.persistent_gem(n), label=PERSISTENT_LABEL) for n in pair]
        if self.resolve is not None:
            self.resolve()
        if build.worse(before) or build.score <= before + EPSILON:
            if snap is not None:
                build.restore(snap)
            else:
                for group in reversed(added):
                    build.remove_group(group["index"])
                if self.resolve is not None:
                    self.resolve()
            return False
        self.__dict__.setdefault("corpse_pair_log", []).append({"pair": list(pair), "kept": True, "score": round(build.score, 4),
                                     "before": round(before, 4)})
        return True

    def blasphemy_option(self, present: set[str], left: float, spare_floor: float) -> tuple[float, str] | None:
        """Slice 7: the best Curse in Blasphemy, which PoB prices (60 Spirit per socketed Curse, the support's less Curse
        effect: -50% at gem level 1 to -41% at 20, as the game files): an aura, so no button and always on the boss.
        One Curse: an enemy carries one unless the build raises the limit. (score, curse) or None."""
        if BLASPHEMY in present or not self._offered(BLASPHEMY, left, None) or not self.usable_level(BLASPHEMY):
            return None
        curses = self.curse_candidates(present, left)
        if not curses:
            return None
        if CURSE_REACH:  # (SEARCH62) each gem at its own usable level, as blasphemy_gems puts them in
            cases = [{"newGroup": [BLASPHEMY, n], "levels": [self.usable_level(BLASPHEMY), self.usable_level(n)],
                      "level": self.usable_level(n), "quality": GEM_QUALITY} for n in curses]
        else:
            level = min(self.usable_level(BLASPHEMY), *(self.usable_level(n) for n in curses))
            cases = [{"newGroup": [BLASPHEMY, n], "level": level, "quality": GEM_QUALITY} for n in curses]
        scored = self.build.gem_deltas(cases, skip_ehp=False)
        best = None
        ranked = []
        for (score, stats), name in zip(scored, curses):
            spirit = stats.get("SpiritUnreserved")
            if isinstance(spirit, (int, float)) and spirit >= spare_floor:
                ranked.append((score, name))
                if best is None or score > best[0]:
                    best = (score, name)
        if CURSE_REACH:  # (SEARCH62) the best curse that lands on the boss; one that can't reach is skipped
            best = None
            for score, name in sorted(ranked, key=lambda x: -x[0]):
                if score <= self.build.score + EPSILON:
                    break
                if self.curse_reaches(name, self.blasphemy_gems(name), BLASPHEMY_LABEL):
                    best = (score, name)
                    break
        if best is not None and self.assumptions is not None and self.assumptions.relevant(best[1]):
            added = self.build.set_group(gems=self.blasphemy_gems(best[1]), label=BLASPHEMY_LABEL)
            if self.resolve is not None:
                self.resolve()
            best = (self.build.score, best[1])
            self.build.remove_group(added["index"])
            if self.resolve is not None:
                self.resolve()
        return best

    def relevel_added(self, every: bool | None = None, main_first: bool = False, only: int | None = None) -> bool:
        """(`every`: GEM64's every-gem payable mode, RELEVEL_ALL when None; SEARCH65: the finished build's relevel asks
        for it, inner.RELEVEL_FINISH) Raise every skill and meta gem the search added (persistent skills, Blasphemy and its Curse, meta gems and their
        spells, Marks, Mirages, the roar, a totem meta in the main group) to the highest gem level the attributes and
        character level allow now: each went in at the level usable then, and a Ferocious Roar added at level 5 on a bare
        build was too weak to break the boss's Armour. Supports keep theirs. One group at a time, kept if the build
        scores no worse and the spare Spirit floor still holds.
        (FINALIZE4, A67-167) `main_first`: the main group's gems first, then the rest in their order (finalize's relevel
        past the run's hard time limit: the main's level lands first). `only` (UI10): that group alone, by PoB's index."""
        from builder.search import models

        build = self.build
        spare_floor = max(0, self.ctx.request.floors.spare_spirit or 0)
        improved = False
        every = RELEVEL_ALL if every is None else every
        groups = build.groups()
        if main_first:
            groups = [g for g in groups if g.get("main")] + [g for g in groups if not g.get("main")]
        for group in groups if only is None else [g for g in groups if g["index"] == only]:
            if group["fromItem"]:
                if not (group["gems"] and (group["gems"][0]["name"] in GRANTED_METAS
                                           or group["gems"][0]["name"] in models.META_GEMS)):
                    continue
                raise_ = [i for i, g in enumerate(group["gems"]) if i and not g["support"]]  # (not the granted gem)
            elif group["label"] in ADDED_LABELS or every:
                raise_ = [i for i, g in enumerate(group["gems"]) if not g["support"]]
            elif group["main"]:
                raise_ = [i for i, g in enumerate(group["gems"]) if g["name"] in models.TOTEM_METAS]
            else:
                continue
            if every:  # (GEM64) one gem at a time, at the highest level the build can pay for
                improved = self._relevel_paid(group, raise_, spare_floor) or improved
                continue
            old = [{"name": g["name"], "level": g["level"], "quality": g["quality"], "enabled": g["enabled"]}
                   for g in group["gems"]]
            new = [dict(g) for g in old]
            for i in raise_:
                level = self.usable_level(new[i]["name"]) if new[i]["name"] in self.ctx.gems else None
                if level and level > new[i]["level"]:
                    new[i]["level"] = level
            if new == old:
                continue
            before, spirit_before = build.score, build.stats.get("SpiritUnreserved")
            build.set_group(index=group["index"], gems=new)
            if self.resolve is not None:
                self.resolve()
            spirit = build.stats.get("SpiritUnreserved")
            short = (isinstance(spirit, (int, float)) and isinstance(spirit_before, (int, float))
                     and spirit < spare_floor and spirit < spirit_before)
            if build.worse(before, tolerance=RELEVEL_TOLERANCE) or short:
                trial_score = build.score
                build.set_group(index=group["index"], gems=old)
                if self.resolve is not None:
                    self.resolve()
                if short or not self._drift_not_level(trial_score):
                    continue
                build.set_group(index=group["index"], gems=new)  # (RELEVEL_SAME_SETTLE: the settle's drop, not the level's)
                self.resolve()
            improved = improved or build.score > before + EPSILON
        return improved

    def _drift_not_level(self, trial_score: float) -> bool:
        """(RELEVEL_SAME_SETTLE) After a raise judged worse was put back and the old level resolved as its trial was: True
        if the old level scores no better than the raise did (within RELEVEL_TOLERANCE), i.e. the drop came from the
        build still settling, not from the level."""
        if not RELEVEL_SAME_SETTLE or self.resolve is None:
            return False
        tolerance = EPSILON if RELEVEL_TOLERANCE is None else RELEVEL_TOLERANCE
        return trial_score >= self.build.score - tolerance

    def _quiet(self, action: Callable[[], None]) -> None:
        """(SEARCH65; AUDIT62 A62-32) Run `action` (a put-back) with the build's progress report and its stop time held
        off: a cancelled task's report raises Cancelled at every later evaluation and a passed stop_at raises OutOfTime,
        so a put-back after either must not report. Both are restored after."""
        build = self.build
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

    def _relevel_paid(self, group: dict, raise_: list[int], spare_floor: float) -> bool:
        """(GEM64, RELEVEL_ALL) Each skill gem of `group` (indices `raise_`) at the highest level the build can PAY for:
        usable_level's (character level, Str / Dex / Int) first; if that level brings a deficit in RELEVEL_PAY_LABELS
        (a cost a pool can't pay, the sustain floor, an attribute, a reservation) or takes spare Spirit under the floor,
        the highest payable level between the gem's own and it (bisection, each tried for real); a payable level that
        scores worse (past RELEVEL_TOLERANCE) is not taken. Every decision is noted in self.relevel_notes (gem, levels,
        kept or why not). True if the score rose."""
        build = self.build
        improved = False
        index = group["index"]
        for i in raise_:
            gems = build.groups()
            current = next((g for g in gems if g["index"] == index), None)
            if current is None or i >= len(current["gems"]):
                return improved
            gem = current["gems"][i]
            name, have = gem["name"], gem["level"]
            top = self.usable_level(name) if name in self.ctx.gems else None
            if not top or top <= have:
                row = self._curse_row(name, have, top or have, {})
                if row:  # (GEM65) a curse its attributes / level hold under the boss's reach
                    self.relevel_notes.append({"group": index, "gem": name, "from": have, "usable": top or have,
                                               "kept": have, "why": "at its usable level", "row": row})
                continue
            old = [{"name": g["name"], "level": g["level"], "quality": g["quality"], "enabled": g["enabled"]}
                   for g in current["gems"]]
            before, spirit_before = build.score, build.stats.get("SpiritUnreserved")
            known = {label: amount for label, amount, _ in build.objective.deficits(build.stats)}
            tried: dict[int, tuple[str, str, float | None]] = {have: ("paid", "", self._curse_cap(name))}

            def trial(level: int) -> tuple[str, str]:
                """Commit `level`; ("paid" | "unpaid" | "worse", why). Left committed."""
                state, why = judge(level)
                tried[level] = (state, why, self._curse_cap(name))
                return state, why

            def judge(level: int) -> tuple[str, str]:
                new = [dict(g) for g in old]
                new[i]["level"] = level
                build.set_group(index=index, gems=new)
                if self.resolve is not None:
                    self.resolve()
                spirit = build.stats.get("SpiritUnreserved")
                if (isinstance(spirit, (int, float)) and isinstance(spirit_before, (int, float))
                        and spirit < spare_floor and spirit < spirit_before):
                    return "unpaid", f"spare Spirit {spirit:g} under the floor {spare_floor:g}"
                fresh = [(label, amount) for label, amount, _ in build.objective.deficits(build.stats)
                         if amount > known.get(label, 0.0) + 1e-9]
                unpaid = [label for label, _ in fresh if label.startswith(RELEVEL_PAY_LABELS)]
                if unpaid:
                    return "unpaid", ", ".join(unpaid)
                if build.worse(before, tolerance=RELEVEL_TOLERANCE):
                    return "worse", (", ".join(label for label, _ in fresh) or "no new deficit: the score itself fell") \
                        + f" ({before:.5f} -> {build.score:.5f})"
                return "paid", ""

            def put_back() -> None:
                build.set_group(index=index, gems=old)
                if self.resolve is not None:
                    self.resolve()

            try:
                state, why = trial(top)
                kept, low, high = (top if state == "paid" else None), have, top
                whys = [f"level {top}: {state}{': ' + why if why else ''}"]
                nonmono = relevel_nonmono_on()

                def back_or_keep(level: int, state: str) -> bool:
                    """(PARSE21; FIX186B's uncovered RELEVEL_NONMONO branch, an UNDERCOUNT of gem levels) Put trial
                    `level` back; a "worse" one whose old level then settles no better (RELEVEL_SAME_SETTLE, as
                    _drift_not_level) is re-committed and judged paid: True. Else False (left put back)."""
                    trial_score = build.score
                    put_back()
                    if state != "worse" or not self._drift_not_level(trial_score):
                        return False
                    new = [dict(g) for g in old]
                    new[i]["level"] = level
                    build.set_group(index=index, gems=new)
                    self.resolve()
                    tried[level] = ("paid", "", self._curse_cap(name))
                    whys.append(f"level {have} settles as low ({build.score:.5f}): level {level}'s drop was the "
                                "settle's")
                    return True

                if state == "unpaid" or (state == "worse" and nonmono):
                    if back_or_keep(top, state):
                        kept = top
                    else:
                        high = top - 1
                        while low < high:  # the highest payable level in (have, top)
                            mid = (low + high + 1) // 2
                            state, why = trial(mid)
                            whys.append(f"level {mid}: {state}{': ' + why if why else ''}")
                            if state == "paid" or back_or_keep(mid, state):
                                kept, low = mid, mid
                            else:
                                high = mid - 1
                                if state == "worse" and not nonmono:
                                    break  # (paid but worse: lower levels are not tried further)
                        if kept is not None and kept != mid:
                            new = [dict(g) for g in old]
                            new[i]["level"] = kept
                            build.set_group(index=index, gems=new)
                            if self.resolve is not None:
                                self.resolve()
                elif state == "worse":
                    trial_score = build.score
                    put_back()
                    if self._drift_not_level(trial_score):  # (RELEVEL_SAME_SETTLE: the settle's drop, not the level's)
                        new = [dict(g) for g in old]
                        new[i]["level"] = top
                        build.set_group(index=index, gems=new)
                        self.resolve()
                        kept = top
                        tried[top] = ("paid", "", self._curse_cap(name))
                        whys.append(f"level {have} settles as low ({build.score:.5f}): the drop was the settle's")
                boss = self._curse_boss_level()
                if kept is not None and not cap_reaches(tried.get(kept, ("", "", None))[2], boss):
                    # (GEM65) a raise that still can't curse the boss lands nothing on it: not kept
                    put_back()
                    whys.append(f"level {kept} still can't curse the boss (level {boss}): not kept")
                    kept = None
                note = {"group": index, "gem": name, "from": have, "usable": top, "kept": kept or have,
                        "why": "; ".join(whys)}
                row = self._curse_row(name, kept or have, top, tried)
                if not row and (kept or have) < top:  # (GEM65; ruling 2) a gem left lower says what stopped it
                    state, why = next(((s[0], s[1]) for lv, s in sorted(tried.items())
                                       if lv > (kept or have) and s[0] != "paid"), ("", ""))
                    row = (f"{name} at gem level {kept or have}, not {top}: level {(kept or have) + 1}+ "
                           + ("can't be paid" if state == "unpaid" else "scores lower") + (f" ({why})" if why else ""))
                if row:
                    note["row"] = row
                self.relevel_notes.append(note)
            except BaseException:
                # (SEARCH65; AUDIT62 A62-32) a cancel (pool.Cancelled from Build.tick's report once the parent cancels,
                # raised again at every later report) or a stop (OutOfTime) inside a trial would leave this gem at the
                # TRIAL level, maybe unpaid or worse, and the build delivered with it: the group goes back to its
                # levels before the pass with the report hook and the stop time held off (so set_group and resolve
                # run in full), then the exception goes on
                self._quiet(put_back)
                raise
            if kept is not None:
                improved = improved or build.score > before + EPSILON
        return improved

    def _curse_cap(self, name: str) -> float | None:
        """(GEM65) The level cap PoB's levelStats give curse `name` at its level in the build now (build.curse_level_caps,
        read with each score by assumptions.curse_level_caps: the build's +levels in it); None for a gem with no cap stat."""
        caps = getattr(self.build, "curse_level_caps", None) or {}
        cap = caps.get(name)
        return float(cap) if isinstance(cap, (int, float)) else None

    def _curse_boss_level(self) -> int:
        """(GEM65) The boss level the curse cap is judged against (build.curse_boss_level: assumptions.enemy_level, read
        while any curse carries a cap; 0 = none read, which caps nothing)."""
        level = getattr(self.build, "curse_boss_level", 0)
        return int(level) if isinstance(level, (int, float)) else 0

    def _curse_row(self, name: str, level: int, top: int, tried: dict) -> str:
        """(GEM65) For a curse whose gem `level` can't curse the boss: a plain play-guide row naming the level it needs and
        what stops it (the attribute / character level short at that level, or the cost a tried level couldn't pay); ""
        when `name` isn't capped or reaches."""
        boss = self._curse_boss_level()
        cap = tried[level][2] if level in tried else self._curse_cap(name)
        if cap is None or cap_reaches(cap, boss):
            return ""
        # The lowest level known to reach: a tried one PoB showed reaching, or the data's (the bridge's curseCap rows,
        # else CURSE_FREE_LEVEL) when it lies above every tried level PoB showed capped (the build's +levels can move it)
        reach = [lv for lv, s in tried.items() if s[2] is not None and cap_reaches(s[2], boss)]
        capped = max([lv for lv, s in tried.items() if s[2] is not None and not cap_reaches(s[2], boss)] + [level])
        rows = self._requirements.get(name) or []
        data, source = next((r["level"] for r in sorted(rows, key=lambda r: r.get("level") or 0)
                             if r.get("curseCap") is not None and cap_reaches(r["curseCap"], boss)), None), ""
        if data is None:
            data, source = CURSE_FREE_LEVEL, " (the gem data lifts the cap at 18)"
        needs = min(reach + ([data] if data > capped else []), default=None)
        if needs is None:
            needs, source = capped + 1, ""
        elif needs != data:
            source = ""
        if needs > top:
            short = self._level_short(name, needs)
        else:
            stop = next((s[1] for lv, s in sorted(tried.items()) if lv >= needs and s[0] != "paid"), "")
            short = f"level {needs}+ can't be paid ({stop})" if stop else f"level {needs} not tried"
        return (f"{name} can't curse the boss (level {boss}): at gem level {level} it can't curse enemies above level "
                f"{cap:g}. It needs gem level {needs}{source}: {short}")

    def _level_short(self, name: str, level: int) -> str:
        """(GEM65) What the build lacks to use gem `name` at `level` (gemRequirements: character level, Str / Dex / Int)."""
        row = next((r for r in self._requirements.get(name) or [] if r.get("level") == level), None)
        if row is None:
            return f"gem level {level} is past the levels offered"
        stats, parts = self.build.stats, []
        if (row.get("levelRequirement") or 0) > self.ctx.level:
            parts.append(f"character level {self.ctx.level} of {row['levelRequirement']}")
        for key, field in ATTRIBUTES.items():
            have, need = float(stats.get(field) or 0.0), float(row.get(key) or 0.0)
            if need > have:
                parts.append(f"{field} short by {need - have:g} ({have:g} of {need:g})")
        return ", ".join(parts) or "its requirements are met"

    def level_rows(self) -> list[str]:
        """(GEM65; the manager's 13:19 ruling 2) The relevel step's plain rows for the build as delivered: each skill gem
        it left under its usable level, with the cost / line that stopped it, and each curse that can't reach the boss.
        The newest note per gem, kept only while that gem still sits in its group at that level."""
        now = {(g["index"], x["name"]): x["level"] for g in self.build.groups() for x in g["gems"]}
        rows: dict[tuple, str] = {}
        for note in self.relevel_notes:
            key = (note["group"], note["gem"])
            rows.pop(key, None)
            if note.get("row") and now.get(key) == note["kept"]:
                rows[key] = note["row"]
        # (SEARCH69; COV78's bt01 F3 via the manager 9 Dec 05:37: Tamed Companion 7 and Cast on Dodge 12 at 400 divines, and
        # nothing said why) every other player skill gem under GEM_LEVEL gets a row naming what holds it: the next
        # level's attribute or character level (the build's Dex 50 there), else the relevel's own choice
        young = []  # (SEARCHB46 row 6: gems only the character's level holds: one row for them all)
        for group in self.build.groups():
            if group.get("fromItem"):
                continue
            for gem in group["gems"]:
                key = (group["index"], gem["name"])
                if (gem.get("support") or key in rows or gem["level"] >= GEM_LEVEL
                        or gem["name"] not in (getattr(getattr(self, "ctx", None), "gems", None) or {})):
                    continue
                try:
                    row = self.held_row(gem["name"], gem["level"])
                except Exception:  # (a reading aid: never stops the result)
                    row = None
                if row and row.partition(" needs ")[2].startswith("character level "):
                    young.append(f"{gem['name']} {gem['level']}")
                elif row:
                    rows[key] = row
        if young:
            rows[(None, "")] = (f"{', '.join(dict.fromkeys(young))}: the highest a level {self.ctx.level} character can use")
        return [*dict.fromkeys(rows.values()), *(getattr(self.build, "usable_notes", None) or [])]

    def held_row(self, name: str, level: int) -> str | None:
        """(SEARCH69) Why skill gem `name` sits at `level` under GEM_LEVEL: the next level's requirement the build doesn't
        meet (attributes, character level), or, when it could be used higher, that the higher levels weren't kept."""
        usable = self.usable_level(name)
        levels = {e["level"]: e for e in self._requirements.get(name) or []}
        if usable is not None and usable > level:
            return (f"{name} at level {level} (it could be used at {usable}): the relevel step kept the lower level "
                    "(a higher one cost more than it gave, or wasn't paid for)")
        entry = levels.get(level + 1)
        if entry is None:
            return None
        stats = self.build.stats
        short = [f"{field} {entry[key]:.0f} (the build has {float(stats.get(field) or 0):.0f})"
                 for key, field in ATTRIBUTES.items() if entry[key] > float(stats.get(field) or 0)]
        if entry["levelRequirement"] > self.ctx.level:
            short.append(f"character level {entry['levelRequirement']} (the build is {self.ctx.level})")
        if not short:
            return None
        return f"{name} at level {level}: level {level + 1} needs " + " and ".join(short)

    def soul_crystal_option(self, groups: list[dict]) -> float | None:
        """(BEAST4, on loan from SEARCH; the manager's 2 Dec 08:38 job) With POE2_SEARCH_COMPANIONS on, a build that
        wields The Unborn Lich (His Grave Command among its enabled skills) and has no Soul Crystal group yet: the score
        of adding one (models.SOUL_CRYSTAL_NOTE: the Tamed Companion gem under SOUL_CRYSTAL_LABEL, its Bound Undead
        chosen in the resolve, no Spirit), tried for real. None otherwise. The slot is checked by the caller."""
        from builder.search import models

        if not models.companions_on() or models.soul_crystal_groups(groups):
            return None
        if not models.has_grave_command(self.build.call("sourceLines")["lines"]):
            return None
        if not self.companion_room():  # (BEAST5: a Bound Undead is a Companion too; no room, no offer)
            return None
        return self.trial_new_group(models.SOUL_CRYSTAL_GEM, models.SOUL_CRYSTAL_LABEL)

    def soul_crystal_gem(self) -> list[dict]:
        """(BEAST4) The Soul Crystal on PoB's Tamed Companion gem at GEM_LEVEL: the crystal is not the Tame Beast gem, so
        its Dexterity requirement doesn't apply; its own level (the captured Undead's / His Grave Command's): UNVERIFIED."""
        from builder.search import models

        return [{"name": models.SOUL_CRYSTAL_GEM, "level": GEM_LEVEL, "quality": GEM_QUALITY}]

    def swappable_groups(self, player_groups: list[dict]) -> list[dict]:
        """(BEAST5, on loan; the manager's ruling of 2 Dec ~09:06: "an import is a seed, not a cage", THE USER) The groups
        a companion may take the slot of: any skill-slot group (search-added or imported) EXCEPT the main skill's group,
        a group holding a skill or support the request requires or the named main skill, a group holding a gem of a
        mechanic the request requires (kept whole: dropping it could lose the mechanic), and a companion group itself
        (beasts don't replace each other, THE USER 1 Dec). Item-granted groups take no slot and are never in
        player_groups."""
        from builder.search import models

        request = self.ctx.request
        kept = set(request.require.skills) | set(request.require.supports) | ({request.main_skill} - {None})
        from builder.request.mechanics_catalog import tags_for  # (UI6: a curated entry = any of its raw names)

        mechanics = set().union(*(tags_for(m) for m in request.require.mechanics))
        out = []
        for g in player_groups:
            names = [x["name"] for x in g["gems"]]
            if g.get("main") or kept & set(names) or g["label"] == models.SOUL_CRYSTAL_LABEL:
                continue
            if any(s.get("id") in models.BEAST_GEM_IDS for s in g.get("skills") or []):
                continue
            if mechanics and any(mechanics & {t.lower() for t in (self.ctx.gems.get(n) or {}).get("tags") or []}
                                 | mechanics & {t.lower() for t in (self.ctx.gems.get(n) or {}).get("skillTypes") or []}
                                 for n in names):
                continue
            out.append(g)
        return out

    def creates_companion(self, name: str) -> bool:
        """(BEAST5) The gem summons a Companion that counts toward the limit (the game's Companion / CreatesCompanion
        skill types, as the bridge's `companion` flag; models.COMPANION_FREE excepted)."""
        from builder.search import models

        types = ((getattr(self.ctx, "gems", None) or {}).get(name) or {}).get("skillTypes") or []
        return ("Companion" in types or "CreatesCompanion" in types) and name not in models.COMPANION_FREE

    def another_beast(self, name: str) -> bool:
        """(BEAST6; RESEARCH84 R84-7, HIGH: patch 0.3.0 "You can still have multiple copies of Spectres or Tamed Beasts,
        but only one of each kind of monster"; the Tamed Companion gem has no "only one" flag) With POE2_SEARCH_COMPANIONS
        on, a build that already holds a Tamed Companion gem may take another where its Companion limit has room (two with
        Trusted Kinship / Yriel's Fostering, any with Sylvan's Effigy: models.companion_limit); the new group's species is
        one no other group holds (Assumptions.choose_monsters). Its own Spirit, as any gem."""
        from builder.search import models

        return name == models.SOUL_CRYSTAL_GEM and models.companions_on() and self.companion_room()

    def companion_room(self, without: int | None = None) -> bool:
        """(BEAST5; MECHB33's limit, models.companion_limit) True if the build can summon one more Companion: its enabled
        Companion groups (not counting group `without`, the one a swap would take out) are fewer than its limit (one,
        two with Trusted Kinship / Yriel's Fostering, any with Sylvan's Effigy). A Companion past the limit can't be
        summoned in the game, but PoB counts its monster's own buffs (MECHB33's labelled overcount): 5d0da43606 (main
        Summon Infernal Hound, a Companion; no raiser) took a beast for +3.2% from them (POE2T10359 / 10360)."""
        from builder.search import models

        build = self.build
        if not callable(getattr(build, "call", None)):  # (fail-safe: a build that can't be read is not restricted)
            return True
        enabled = {g["index"] for g in build.groups() if g.get("enabled", True)}
        held = {s["group"] for s in build.call("activeSkills")["skills"]
                if s.get("companion") and not s.get("disabled") and s.get("group") in enabled
                and s.get("name") not in models.COMPANION_FREE and s["group"] != without}
        limit, _ = models.companion_limit([e["text"] for e in build.call("sourceLines")["lines"]])
        return len(held) < limit

    def companion_offers(self, present: set[str], left: float) -> list[tuple[str, str]]:
        """(BEAST5) The companion groups a swap may bring in: the Tamed Companion gem (a persistent candidate the build
        can use, afford and doesn't hold yet) under PERSISTENT_LABEL (so it counts in Full DPS: models.added_companion_
        groups), and His Grave Command's Soul Crystal under its label where soul_crystal_option would offer one."""
        from builder.search import models

        name, offers = models.SOUL_CRYSTAL_GEM, []
        if (name in self.ctx.persistent_candidates and (name not in present or self.another_beast(name))
                and self.affordable(name, 0.0, left)
                and self.usable(name) and self.usable_level(name)):
            offers.append((name, PERSISTENT_LABEL))
        groups = self.build.groups()
        if (not models.soul_crystal_groups(groups)
                and models.has_grave_command(self.build.call("sourceLines")["lines"])):
            offers.append((name, models.SOUL_CRYSTAL_LABEL))
        return offers

    def companion_swap_option(self, player_groups: list[dict], present: set[str],
                              left: float) -> tuple[float, int, str, str] | None:
        """(BEAST5, on loan from SEARCH; the manager's ruling of 2 Dec ~09:06) With POE2_SEARCH_COMPANIONS on and every
        skill slot full: a companion group (companion_offers) in place of one swappable group with Companion room once
        it is out (companion_room), each pair tried FOR REAL
        (remove, add, resolve, read, restore: the companion's beast and mods are chosen in the resolve, and Spirit the
        removed group reserved comes free). A pair counts only if the companion scores above the build with that group
        taken out and the slot left empty (its own gain, not the removal's). The groups are tried in the order of their
        remove what-if (cheapest to lose first), at most SWAP_TRIALS of them (a search-time budget, not a game rate).
        (best score, the group's index, gem, label) or None. Kept only on a better score than now, by the caller's keep
        test (commit_companion_swap)."""
        from builder.search import models

        if not models.companions_on():
            return None
        offers = self.companion_offers(present, left)
        swappable = self.swappable_groups(player_groups)
        if not offers or not swappable:
            return None
        build = self.build
        whatifs = build.gem_deltas([{"group": g["index"], "slot": 1, "remove": True} for g in swappable],
                                   skip_ehp=False)
        order = [g for _, g in sorted(zip((s for s, _ in whatifs), swappable), key=lambda t: -t[0])
                 if self.companion_room(without=g["index"])][:SWAP_TRIALS]
        if not order:
            return None
        snap, best = build.snapshot(), None
        for group in order:
            build.remove_group(group["index"])
            if self.resolve is not None:
                self.resolve()
            emptied, freed = build.score, build.snapshot()  # (the slot freed, nothing in it yet)
            for name, label in offers:
                build.set_group(gems=self.persistent_gem(name) if label == PERSISTENT_LABEL else self.soul_crystal_gem(),
                                label=label)
                if self.resolve is not None:
                    self.resolve()
                # (2b75c, POE2T10370: a swap "won" by taking out a Spirit-reserving group, the hard Spirit and slot
                # penalties falling, while the beast added nothing; the round then cycled. The companion must pay over
                # the group taken out alone, not ride on its removal: removing a group is other moves' business)
                if build.score > emptied + EPSILON and (best is None or build.score > best[0]):
                    best = (build.score, group["index"], name, label)
                build.restore(freed)
            build.restore(snap)  # (exact: the snapshot carries the search's state; a resolve after it drifted)
        return best

    def commit_companion_swap(self, index: int, name: str, label: str, before: float) -> bool:
        """(BEAST5) The chosen swap committed, kept only if the full rescore is HIGHER (the persistent round's keep test:
        SEARCH36), else the build restored."""
        build = self.build
        snap = build.snapshot()
        build.remove_group(index)
        build.set_group(gems=self.persistent_gem(name) if label == PERSISTENT_LABEL else self.soul_crystal_gem(),
                        label=label)
        if self.resolve is not None:
            self.resolve()
        if build.worse(before) or build.score <= before + EPSILON:
            build.restore(snap)
            if self.resolve is not None:
                self.resolve()
            return False
        return True

    def trial_new_group(self, name: str, label: str = PERSISTENT_LABEL) -> float:
        """Score adding a persistent skill for real: commit, resolve, read, undo."""
        from builder.search import models

        build = self.build
        gems = self.soul_crystal_gem() if label == models.SOUL_CRYSTAL_LABEL else self.persistent_gem(name)
        snap = takeback_snapshot(build)  # (SEARCH66: the trial ends restored, not re-settled from its own state)
        base = build.score
        added = build.set_group(gems=gems, label=label)
        if self.resolve is not None:
            self.resolve()
        score = build.score
        if snap is not None:
            self._hold(_held_key(gems, label), base, score)
            build.restore(snap)
            return score
        build.remove_group(added["index"])
        if self.resolve is not None:
            self.resolve()
        return score

    def _hold(self, key: tuple, base: float, score: float | None) -> None:
        """(SEARCHB49, KEEP_WINNER) A trial is settled and about to be taken back: its whole state is kept when it is the round's best so
        far. A round clears it at its start, and nothing else is put in between its trials and its pick, so the build it began
        from is the one the pick goes into."""
        held = getattr(self, "_held", None)
        if KEEP_WINNER and score is not None and score > max(base, held["score"] if held else base) + EPSILON:
            self._held = {"key": key, "score": score, "snap": self.build.snapshot()}

    def _put_held(self, key: tuple) -> bool:
        """The kept trial's state put back when it is this very pick; False: it has to be put in and resolved."""
        held = getattr(self, "_held", None)
        if held is None or held["key"] != key:
            return False
        self._held = None
        self.build.restore(held["snap"])
        self.held_puts = getattr(self, "held_puts", 0) + 1
        return True

    def optimize_persistent(self, deadline: float, rounds: int = 6) -> bool:

        improved = self.item_spirit_off(deadline) if ITEM_SPIRIT_OFF else False

        def again() -> bool:
            gained = False
            for _ in range(rounds):  # (SEARCHB49: no further try that leaves no time to put in what it found)
                now = clock.now()
                if now > deadline or not self.persistent_round(state.tries_end(self.build, deadline)):
                    break
                gained = True
            return gained
        return minion_counts.refit(self, again, takeback_snapshot) or improved  # (SEARCHB46 row 4)

    def item_spirit_off(self, deadline: float) -> bool:
        """(SEARCH36; the manager's 02:45 22 Nov, R45-6b) An item-granted group PoB reserves Spirit for (a unique's
        Herald) reserves it in PoB whenever the group is enabled, in the game only while the player switches it on: each
        such group (not the main one, not on an ITEM_SPIRIT_KEPT amulet base) is switched off for real, and the best off
        that scores higher is kept (its freed Spirit is then the persistent rounds' to spend). One group per call."""
        build = self.build
        before, snap = build.score, build.snapshot()
        best: tuple[float, int] | None = None
        for g in build.groups():
            if clock.now() > deadline:
                break
            if not g["fromItem"] or not g["enabled"] or g["main"] or g["label"] == META_LABEL:
                continue
            if not any(float(s.get("spiritReserved") or 0) > 0 for s in g["skills"]):
                continue
            item = build.equipped.get(g.get("slot")) if g.get("slot") else None
            if item is not None and item.base in ITEM_SPIRIT_KEPT:
                continue
            build.set_group(index=g["index"], enabled=False)
            if self.resolve is not None:
                self.resolve()
            if build.score > before + EPSILON and (best is None or build.score > best[0]):
                best = (build.score, g["index"])
            build.restore(snap)
        if best is None:
            return False
        build.set_group(index=best[1], enabled=False)
        if self.resolve is not None:
            self.resolve()
        if build.score <= before + EPSILON:
            build.restore(snap)
            return False
        self.item_spirit_offs.append(best[1])
        return True

    # Meta gems the search picks by itself (PLAN.md "Meta-gem set-ups", first slice) -------------------------------

    def meta_round(self, deadline: float) -> bool:
        """Try a meta gem that gains Energy from what the build already does (crits, ailments, blocks, melee hits:
        models.META_GEMS), with one spell it triggers, and keep the best that pays. The meta gems the build feeds
        most Energy are screened first; their spells by what PoB says each adds to Full DPS in the group (a self-cast rate,
        so only a ranking); the best META_TRIALS spells of each get a real trial, since the trigger rate (models.energy_model)
        shows only after a resolve. The group's supports come after, in the supports step (optimize_supports, meta=True).
        More spells come in meta_spell_round. An Invocation is a button: offered only while the cap has room."""

        from builder.search import models

        self._held = None  # (SEARCHB49, KEEP_WINNER)
        build = self.build
        groups = build.groups()
        if any(g["label"] == META_LABEL for g in groups) or len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(self.build):
            return False
        present = {g["name"] for group in groups for g in group["gems"]}
        skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
        granted = {g["index"] for g in groups if g["fromItem"]}
        if any(s.energy and s.group not in granted for s in skills):
            return False  # the build has one already (required, or from a seed); an item's or notable's doesn't count
        main_group = build.main_group()
        main = next((s for s in skills if main_group and s.group == main_group["index"] and not s.triggered), None)
        if main is None:
            return False
        # (the minion inputs as the scorer reads them: minion_rank_stats)
        stats = minion_rank_stats(build)
        # (Cast on Minion Death; MECHR4, an OVERCOUNT before: the main's Sacrifice / Minion Pact uses at its share of
        # the fight, assumptions.minion_death_share, not over the whole fight)
        from builder.search.assumptions import minion_death_share

        stats["_minion_deaths"] = models.minion_deaths(skills, main, {**stats, **minion_death_share(build, main)})
        # (SEARCH18; MECH67's note: this ranking read a flat 20 Power, an UNDERCOUNT for a build with Power lines) the
        # boss's Power and the roll distance from the build's own lines, as Assumptions.models gives the Energy models
        texts = [e["text"] for e in build.call("sourceLines")["lines"]]
        stats["_boss_power"] = models.boss_power(
            texts, stats, models.number(build.call("getConfig")["input"].get("enemyDistance")) or None, bool(main.attack))
        stats["_dodge_roll"] = models.dodge_roll(texts, stats)
        stats[models.IGNITE_STANDING] = getattr(build, "ignite_standing", None)  # (FIX2, U339)
        left, usage = self.budget_left(), self.usage_stats()
        metas = []
        for name in self.meta_candidates():
            if name in present or not self._offered(name, left, usage):
                continue
            gain = models.energy_gain(name, stats, main.name, main)[0] * (1 + models.gem_energy(name, None) / 100)
            if gain > 0:
                metas.append((gain, name))
        metas = [name for _, name in sorted(metas, reverse=True)[:META_GEMS_TRIED]]
        if not metas:
            return False
        spells = self.meta_spells(present, left, usage)
        before = build.score
        best: tuple[float, list[dict]] | None = None
        read = fine_turns.trials_read(self, "meta", before)  # (U330 C: what earlier turns read on this build)

        def trials(meta: str, ranked: list) -> None:
            nonlocal best
            for _, spell in ranked[:META_TRIALS]:
                key = f"{meta} + {spell}"
                if key in read:
                    gain, gems = read[key] if spell not in present else (None, [])
                elif clock.now() > deadline:
                    break
                else:
                    levels = [self.usable_level(n) for n in (meta, spell)]
                    if None in levels:
                        continue
                    gems = [{"name": n, "level": level, "quality": GEM_QUALITY} for n, level in zip((meta, spell), levels)]
                    score = self.trial_meta(gems)
                    gain = None if score is None else score - before
                    read[key] = gain, gems
                if gain is not None and gain > EPSILON and (best is None or before + gain > best[0]):
                    best = (before + gain, gems)

        for meta in metas:
            if meta in read:
                trials(meta, read[meta])
                continue
            if clock.now() > deadline:
                break
            levels = entry_levels(build, [meta, *spells])
            cases = [{"newGroup": [meta, n], "level": min(levels[meta], levels[n]), "quality": GEM_QUALITY, "fullDPS": True} for n in spells]
            if not cases:
                break
            full = []
            for start in range(0, len(cases), 50):
                full += build.call("gemDeltas", cases=cases[start:start + 50], fields=["FullDPS"], fullDPS=True,
                                   skipEHP=True)["results"]
            ranked = sorted(zip((float(r.get("FullDPS") or 0) for r in full), spells), reverse=True)
            if CURSE_REACH:  # (SEARCH62) a curse whose usable level can't reach the boss takes no trial: the next does
                kept = []
                for value, spell in ranked:
                    if len(kept) >= META_TRIALS:
                        break
                    levels = [self.usable_level(n) for n in (meta, spell)]
                    if ("AppliesCurse" in ((self.ctx.gems.get(spell) or {}).get("skillTypes") or ()) and None not in levels
                            and not self.curse_reaches(spell, [{"name": n, "level": level, "quality": GEM_QUALITY}
                                                               for n, level in zip((meta, spell), levels)], META_LABEL)):
                        continue
                    kept.append((value, spell))
                ranked = kept
            read[meta] = ranked[:META_TRIALS]
            trials(meta, ranked)
        if best is None:
            return False
        read[" + ".join(g["name"] for g in best[1])] = None, best[1]  # (put in now: where it doesn't hold, not again)
        snap = takeback_snapshot(build)  # (SEARCH66: an exact take-back)
        added = None
        if not self._put_held(_held_key(best[1], META_LABEL)):
            added = build.set_group(gems=best[1], label=META_LABEL, fullDPS=True)
            if self.resolve is not None:
                self.resolve()
        self.meta_shortlist = None  # a new group: its supports get a full sweep
        if build.worse(before):
            if snap is not None or added is None:
                build.restore(snap)
                return False
            build.remove_group(added["index"])
            if self.resolve is not None:
                self.resolve()
            return False
        return build.score > before + EPSILON

    def meta_main_round(self, deadline: float) -> bool:
        """(SEARCH38, the manager's 17:21 23 Nov from MECHB59) The main spell triggered INSIDE a Cast on Critical / Cast on
        Elemental Ailment group, fed by a skill the player uses in another group (models.energy_feed). meta_round can't
        reach this shape: it adds [meta, side spell] beside an untriggered main skill. With no side skill that hits, the
        search picks one as the feeder on purpose (the main spell stops being a button, the feeder takes its place). Each
        pair gets a real trial (commit, resolve, read, undo); kept only if higher. POE2_SEARCH_META_MAIN=1 (OFF until a
        gate of at least 3 seeds per arm measures it)."""
        if not META_MAIN:
            return False
        from builder.search import models

        build = self.build
        group = build.main_group()
        if group is None or group["fromItem"]:
            return False
        actives = [g for g in group["gems"] if not g["support"]]
        types = set((self.ctx.gems.get(actives[0]["name"]) or {}).get("skillTypes") or []) if len(actives) == 1 else set()
        if not {"Spell", "Triggerable"} <= types or {"Meta", "Persistent"} & types:
            return False
        groups = build.groups()
        present = {g["name"] for grp in groups for g in grp["gems"]}
        left, usage = self.budget_left(), self.usage_stats()
        metas = [n for n in self.meta_candidates() if n not in present and self._offered(n, left, usage)
                 and (models.META_GEMS.get(n) or {}).get("gain") in models.FEED_KINDS][:META_GEMS_TRIED]
        if not metas:
            return False
        feeders: list[str | None] = [None] if self.has_feeder(group, groups) else self.feeder_options(present, left, usage)
        before = build.score
        best: tuple[float, str, str | None] | None = None
        for meta in metas:
            for feeder in feeders:
                if clock.now() > deadline:
                    break
                score = self.trial_meta_main(group, meta, feeder)
                if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                    best = (score, meta, feeder)
        if best is None:
            return False
        snap = build.snapshot()
        self.apply_meta_main(group, best[1], best[2])
        if build.worse(before):
            build.restore(snap)
            if self.resolve is not None and not snapshot_takebacks():  # (SEARCH66: a restore is the state)
                self.resolve()
            return False
        return build.score > before + EPSILON

    def has_feeder(self, main_group: dict, groups: list[dict]) -> bool:
        """Whether another enabled group holds a skill the player uses that can hit (the models' feeders decide its rate)."""
        for group in groups:
            if group["index"] == main_group["index"] or not group["enabled"]:
                continue
            for gem in group["gems"]:
                types = set((self.ctx.gems.get(gem["name"]) or {}).get("skillTypes") or [])
                if not gem["support"] and types & {"Attack", "Spell"} and not types & {"Meta", "Persistent"}:
                    return True
        return False

    def feeder_options(self, present: set[str], left: float, usage: dict | None) -> list[str]:
        """The spells that add most Full DPS as a group of their own (PoB's what-if, only a ranking): META_TRIALS of them."""
        if len([g for g in self.build.groups() if not g["fromItem"]]) >= gem_group_limit(self.build):
            return []
        spells = self.meta_spells(present, left, usage)
        if not spells:
            return []
        levels = entry_levels(self.build, spells)
        cases = [{"newGroup": [n], "level": levels[n], "quality": GEM_QUALITY, "fullDPS": True} for n in spells]
        full = []
        for start in range(0, len(cases), 50):
            full += self.build.call("gemDeltas", cases=cases[start:start + 50], fields=["FullDPS"], fullDPS=True,
                                    skipEHP=True)["results"]
        ranked = sorted(zip((float(r.get("FullDPS") or 0) for r in full), spells), reverse=True)
        return [name for _, name in ranked[:META_TRIALS]]

    def apply_meta_main(self, group: dict, meta: str, feeder: str | None) -> bool:
        """Put `meta` in the main group around the main spell, and `feeder` in a group of its own. False if unusable."""
        level = self.usable_level(meta)
        feeder_level = self.usable_level(feeder) if feeder else None
        if level is None or (feeder and feeder_level is None):
            return False
        kept = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
        self.build.set_group(index=group["index"], gems=[{"name": meta, "level": level, "quality": GEM_QUALITY}, *kept])
        if feeder:
            self.build.set_group(gems=[{"name": feeder, "level": feeder_level, "quality": GEM_QUALITY}],
                                 label=META_FEEDER_LABEL)
        self.choose_active_skill()
        if self.resolve is not None:
            self.resolve()
        return True

    def trial_meta_main(self, group: dict, meta: str, feeder: str | None) -> float | None:
        """The score with the main spell inside `meta`, then put back. None unless the meta really triggers it at
        META_MIN_RATE or more (the Energy model's rate, from the feeder)."""
        build = self.build
        spell = next(g["name"] for g in group["gems"] if not g["support"])
        snap = build.snapshot()
        score = None
        if self.apply_meta_main(group, meta, feeder):
            triggered = any(s["name"] == spell and s.get("group") == group["index"] and s.get("triggered")
                            for s in build.call("activeSkills")["skills"])
            rates = [m["value"] for m in (self.assumptions.mods if self.assumptions is not None else [])
                     if m.get("kind") == "SkillData" and m.get("skill") == spell and m.get("key") == "triggerRate"]
            if triggered and rates and max(rates) >= META_MIN_RATE:
                score = build.score
        build.restore(snap)
        if self.resolve is not None and not snapshot_takebacks():  # (SEARCH66: a restore is the state; no re-settle)
            self.resolve()
        return score

    def granted_meta_groups(self) -> list[dict]:
        """Groups an item grants holding only a meta skill with an Energy model (Mjolner's Thundergod's Wrath, Svalinn's
        Cast on Block, a Dueling Wand's Spellslinger), which trigger nothing until a spell is socketed in them, or
        Forgotten Warden's Spirit Vessel, whose companion does nothing until a shapeshift skill is."""
        from builder.search import models

        return [g for g in self.build.groups() if g["fromItem"] and g["enabled"] and g["gems"]
                and g["gems"][0]["name"] in models.GRANTED_FILLED and not any(not x["support"] for x in g["gems"][1:])]

    def filled_granted_groups(self, groups: list[dict] | None = None) -> list[dict]:
        """Groups an item or notable grants whose Energy meta holds a spell: their supports are the player's to choose."""
        from builder.search import models

        return [g for g in (self.build.groups() if groups is None else groups) if g.get("fromItem") and g["enabled"] and g["gems"]
                and g["gems"][0]["name"] in models.GRANTED_FILLED and any(not x["support"] for x in g["gems"][1:])]

    def side_groups(self) -> list[dict]:
        """(SEARCH33) The build's other enabled groups whose supports are the player's and no other round fills: the
        persistent buffs (Withering Presence), the Blasphemy and hand-cast curse groups, and skills a notable or an item
        grants (Into the Breach, Wildwood's Gifts, Archon of Chayula; their supports are the player's gems, socketed with
        the granted skill: used_supports' note). Until now only the main group, the meta group and a granted meta holding
        a spell were ever filled (callers of supports_round), so every other group stayed bare: 2b75b's delivered I2 had
        Wildwood's Gifts, Blasphemy + Despair and Archon of Chayula with no support, where its reference supports each
        buff (SEARCH32's diff_ref.out). Each is filled by what-if like a granted meta's (supports_round with its index:
        its active gems take sockets, the cautious reading), kept only when the build scores higher."""
        groups = self.build.groups()
        # (SEARCHB51, support_lead) the group that leads the main support steps isn't one of them, and the main group then is
        main = next((g for g in groups if g["main"]), None)
        lead = Gems.support_leader(self, groups, main) if main is not None else None
        return [g for g in Gems.other_groups(self, groups) if (not g["main"] if lead is None else g["index"] != lead["index"])]

    def settable_group(self, group: dict) -> bool:
        """(SEARCH72; BUILDTEST3's bt14 via the manager 10 Dec 03:16) Every active gem of `group` is a gem PoB knows,
        so the bridge's setGroup can write the group back. PoB makes some groups itself from an item mod, with a skill
        no gem grants ("On Kill Monster Explosion": Data/Skills/other.lua, CalcSetup 1978-1990): the side fill's commit
        on it raised "setGroup: unknown gem On Kill Monster Explosion" and lost the whole finalize (POE2T16243 /
        16245). Such a group's supports aren't the player's to fill (it has no sockets), so the fill leaves it out.
        Known: by the gem's granted effect id when the group carries it, else by name (context.gem_of; a stand-in
        context with no gem data at all keeps every group, as before)."""
        ctx = getattr(self, "ctx", None)
        if not (getattr(ctx, "all_gems", None) or getattr(ctx, "gems_by_skill_id", None)):
            return True
        return all(gem_of(ctx, gem.get("name"), gem.get("skillId")) for gem in group["gems"]
                   if not gem.get("support"))

    def refill_main_supports(self, deadline: float, rounds: int = GRANTED_SUPPORT_ROUNDS) -> bool:
        """A sweep of the main group's supports, then weakest-slot rounds, so an item taken off for the meta it granted
        (gear.granted_meta_trials' reverse trial) is judged with the main group refilled: 2b75b's main group was left 2-3
        supports while a rare Absent Amulet's Cast on Dodge held 4 (MECH15)."""
        improved, sweep = False, True
        with self.support_window(deadline):
            for _ in range(rounds):
                if clock.now() > deadline or not self.supports_round(full_sweep=sweep):
                    break
                improved, sweep = True, False
        return improved

    def fill_granted_supports(self, index: int, deadline: float, rounds: int = GRANTED_SUPPORT_ROUNDS) -> bool:
        """A sweep of supports for the granted group `index`, then weakest-slot rounds, so a unique tried for its
        granted meta (gear.granted_meta_trials) is judged with its spell supported."""
        self.granted_shortlists.pop(index, None)
        improved, sweep = False, True
        with self.support_window(deadline):
            for _ in range(rounds):
                if clock.now() > deadline or not self.supports_round(full_sweep=sweep, granted=index):
                    break
                improved, sweep = True, False
        return improved

    def granted_meta_round(self, deadline: float, fill: bool = True, only: set[int] | None = None) -> bool:
        """Slice 8: a spell in each empty meta group an item grants, the best of the META_TRIALS spells PoB's what-if
        ranks first, kept if the build scores better (the trigger rate, models.energy_model, shows only after a resolve).
        The group counts in Full DPS while it holds a spell. Spirit Vessel's group gets its shapeshift skills instead
        (spirit_vessel_round)."""
        from builder.search import models

        build = self.build
        improved = False
        for group in self.granted_meta_groups():
            if only is not None and group["index"] not in only:  # (ROLES3: charm_feed's spell re-choice, its group)
                continue
            if clock.now() > deadline:
                break
            if group["gems"][0]["name"] in models.socket_companions():  # (META1: the 1.0 companions too)
                improved = self.spirit_vessel_round(group, deadline) or improved
                continue
            spells = self.meta_spells({g["name"] for grp in build.groups() for g in grp["gems"]}, self.budget_left(),
                                      self.usage_stats())
            if not spells:
                break
            index, names = group["index"], [g["name"] for g in group["gems"]]
            before = build.score
            build.set_group(index=index, fullDPS=True)  # (first: PoB's what-if counts a spell in it only then)
            full = build.call("gemDeltas", cases=[{"group": index, "slot": len(names) + 1, "gem": n} for n in spells],
                              fields=["FullDPS"], fullDPS=True, skipEHP=True)["results"]
            ranked = sorted(zip((float(r.get("FullDPS") or 0) for r in full), spells), reverse=True)
            best: tuple[float, dict] | None = None
            for _, spell in ranked[:META_TRIALS]:
                if clock.now() > deadline:
                    break
                level = self.usable_level(spell)
                if level is None:
                    continue
                gem = {"name": spell, "level": level, "quality": GEM_QUALITY}
                score = self.trial_meta_spell(group, names, 2, gem)
                if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                    best = (score, gem)
            if best is None:
                if ROLE_SEED_SPELL and self.seed_unfed_spell(group, names, ranked, before):
                    if fill:  # (ROLES1: its supports chosen with the spell in; the light fill's call leaves them to it)
                        self.fill_granted_supports(index, deadline)
                    continue
                build.set_group(index=index, fullDPS=group["fullDPS"])
                continue
            self.set_meta_gems(group, names, 2, best[1])
            if build.worse(before):
                self.set_meta_gems(group, names)
                build.set_group(index=index, fullDPS=group["fullDPS"])
                continue
            if fill:
                self.fill_granted_supports(index, deadline)
            improved = improved or build.score > before + EPSILON
        return improved

    def seed_unfed_spell(self, group: dict, names: list[str], ranked: list[tuple[float, str]], before: float) -> str | None:
        """(ROLES1, ROLE_SEED_SPELL) A granted meta group none of whose spell trials is triggered at META_MIN_RATE (its
        Energy source reads 0 in this build) gets the spell PoB's what-if ranks first that fits: the build scores no lower
        and no shortfall grows. Kept with a note (unfed_metas) naming its Energy reading and how the build could feed it.
        Why: run1 / POE2T28105 delivered Bijouborne's Cast on Charm Use with no spell (probe POE2T28903: Detonate Living,
        Lightning Warp, Firestorm, Snap each triggered at rate 0; POE2T28904: the five charms gain 0 charges a second
        against a boss: no passive, charm mod, kill or Bounty source), and an empty meta can never show the gear or tree
        round what a charge source would be worth, so none was ever taken (THE USER, 15 Dec ~23:15: "cast on charm use
        can [add to DPS] as well, it entirely depends on what skill you socket into it"). The spell's damage counts at
        the build's own trigger rate (0 until a source is there: no flat rate). None: nothing fits."""
        from builder.search import models

        build = self.build
        shorts = self._shorts()
        meta = group["gems"][0]["name"]
        for _, spell in ranked[:META_TRIALS]:
            level = self.usable_level(spell)
            if level is None:
                continue
            snap = build.snapshot()
            self.set_meta_gems(group, names, 2, {"name": spell, "level": level, "quality": GEM_QUALITY})
            grown = [k for k, v in self._shorts().items() if v > shorts.get(k, 0.0) + 1e-9]
            if build.score >= before - EPSILON and not grown:
                try:
                    _, how = models.energy_gain(meta, build.stats, getattr(self.ctx.request, "main_skill", None) or "")
                except Exception as error:  # noqa: BLE001 (a stand-in: no Energy reading)
                    how = f"its Energy reading failed ({type(error).__name__})"
                self.unfed_metas[group["index"]] = {"meta": meta, "spell": spell, "energy": how}
                return spell
            build.restore(snap)
        return None

    def _unfed_now(self, index: int, row: dict) -> tuple[str, float] | None:
        """(ROLES7) (the spell an unfed_metas group holds now, its trigger rate in build.trigger_rates); the seeded
        spell at 0 when the group or the rates can't be read. (ROLES10) None when the group no longer holds the row's
        meta with a spell: a later kept trial put another item in the slot (POE2T34242: the note named Barrier
        Invocation holding Snap beside the kept amulet's empty Cast on Minion Death group, same index)."""
        from builder.search.charm_feed import spell_of, spell_rate

        spell = row.get("spell")
        try:
            groups = self.build.groups()
        except Exception:  # noqa: BLE001 (a stand-in build with no groups)
            return spell, spell_rate(self.build, spell)
        group = next((g for g in groups if g.get("index") == index), None)
        if group is None or not group.get("gems") or group["gems"][0].get("name") != row.get("meta"):
            return None
        spell = spell_of(group)
        if not spell:
            return None
        return spell, spell_rate(self.build, spell)

    def unfed_held(self) -> list[str]:
        """(ROLES10, the manager 19 Dec 05:36 (3)) The unfed metas the build's groups still hold with a spell (_unfed_now),
        sorted: what a trace names. A row a later kept trial replaced (another item in the slot) isn't listed."""
        return sorted(row["meta"] for index, row in getattr(self, "unfed_metas", {}).items()
                      if self._unfed_now(index, row) is not None)

    def role_notes(self) -> list[str]:
        """(ROLES1) Plain result notes: each granted meta holding a spell its Energy doesn't trigger yet (unfed_metas),
        and each group no combat role reads (role_candidates: a question for THE USER, never marked utility)."""
        from builder.search.charm_feed import advice_notes, feed_notes, source_notes, weakness_notes

        notes = feed_notes(getattr(self, "charm_feed_rows", None))  # (ROLES3: the charm fill's with / without rows)
        notes += advice_notes(getattr(self, "charm_advice_rows", None))  # (ROLES5: a better charm for your own slot)
        notes += source_notes(getattr(self, "charge_source_rows", None))  # (ROLES8: a charm-charge source tried)
        notes += weakness_notes(getattr(self, "weakness_rows", None))  # (ROLES8: a charm for the biggest weakness)
        for index, row in getattr(self, "unfed_metas", {}).items():
            # (ROLES7, POE2T33382: the row is written when the spell is seeded, at the Energy read THEN; later rounds
            # (a charm that now fires through "taken as", a gear pick) can feed it, and the note said "0 times" beside
            # the trigger note's 0.027/s. The spell the group holds NOW, at the build's final trigger rate)
            now = self._unfed_now(index, row)
            if now is None:  # (ROLES10: the group holds another meta, or no spell, now)
                continue
            spell, rate = now
            if rate > 0:
                notes.append(f"{row['meta']}: holds {spell}, triggered {rate:.3f} times a second in this build (its "
                             f"Energy at the build's own rate; seeded while it read 0: {row['energy']}). More of its "
                             f"Energy (for Cast on Charm Use: charm charges, from passives, charm mods, kills or Bounty) "
                             f"makes it count more (ROLES1)")
                continue
            notes.append(f"{row['meta']}: holds {spell}, the spell that adds most once it triggers, but it triggers "
                         f"0 times in this build ({row['energy']}). It counts at the build's own trigger rate; a source "
                         f"of its Energy (for Cast on Charm Use: charm charges, from passives, charm mods, kills or "
                         f"Bounty) makes it count (ROLES1)")
        for row in self.role_candidates():
            notes.append(f"{', '.join(row['skills'])}: no combat role read from its game data ({'; '.join(row['checked'])}); "
                         "scored by the whole build with a full set of supports, never treated as utility (a question "
                         "for THE USER)")
        # (ROLES11: the stored notes keep their tags for the auditors; the page drops them, report.display)
        return notes

    def spirit_vessel_round(self, group: dict, deadline: float) -> bool:
        """Spirit Vessel (Forgotten Warden): its companion uses copies of the Bear, Werewolf and Wyvern skills socketed
        with it, 20% more damage per different one (engine/bridge.lua installSpiritVessel), so they go in one at a time,
        the best of the META_TRIALS PoB's what-if ranks first, while the build scores better; then its supports. The
        socketed skills aren't yours to use (nor buttons: buttons()). The group counts in Full DPS while it holds one.
        (META1, R10 1.0) The same round fills a Demon Magus group with Spells and a Keeper of the Flame group with
        Quarterstaff skills (models.socket_companions / companion_uses: engine/bridge.lua installSocketCompanions)."""
        from builder.search import models

        build = self.build
        index, start, full = group["index"], build.score, group["fullDPS"]
        companion = group["gems"][0]["name"]
        if companion in self.ctx.compiled.filters.forbidden_gems:
            return False
        build.set_group(index=index, fullDPS=True)  # (first: PoB's what-if counts the companion only then)
        added = False
        from builder.search import squire_gear  # (SQUIRE2: a Squire with nothing in his hand is given a plain weapon first)

        armed = squire_gear.arm(self, companion, deadline)
        while clock.now() < deadline:
            group = next(g for g in build.groups() if g["index"] == index)
            gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
            at = next((i for i, g in enumerate(group["gems"]) if g["support"]), len(gems)) + 1  # after the skills
            present = {g["name"] for grp in build.groups() for g in grp["gems"]}
            left, usage = self.budget_left(), self.usage_stats()
            skills = [n for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                      and models.companion_uses(companion, gem) and self._offered(n, left, usage, held=False)]
            if len(gems) - 1 >= SUPPORT_SLOTS or not skills:
                break
            before = build.score
            scored = build.gem_deltas([{"group": index, "slot": at, "gem": n} for n in skills])
            best: tuple[float, list[dict]] | None = None
            for _, name in sorted(zip((s for s, _ in scored), skills), reverse=True)[:META_TRIALS]:
                level = self.usable_level(name)
                if level is None or clock.now() > deadline:
                    continue
                trial = gems[:at - 1] + [{"name": name, "level": level, "quality": GEM_QUALITY}] + gems[at - 1:]
                self._set_vessel(index, trial)
                if build.score > before + EPSILON and (best is None or build.score > best[0]):
                    best = (build.score, trial)
                self._set_vessel(index, gems)
            if best is None:
                break
            self._set_vessel(index, best[1])
            if build.worse(before):
                self._set_vessel(index, gems)
                break
            added = True
        if not added:
            if armed:
                build.set_squire_gear(squire_gear.WEAPON, None)
            build.set_group(index=index, fullDPS=full)
            return False
        self.fill_granted_supports(index, deadline)
        return build.score > start + EPSILON

    def _set_vessel(self, index: int, gems: list[dict]) -> None:
        self.build.set_group(index=index, gems=gems)
        if self.resolve is not None:
            self.resolve()

    def meta_spell_round(self, deadline: float) -> bool:
        """One more spell in the meta group (slice 3). Every spell in the group triggers once per round and a round costs all
        their Energy, so a spell pays only if its damage per Energy beats what it takes from the others; that shows only
        after a resolve (models.energy_model), so the best META_TRIALS spells by PoB's what-if get a real trial."""

        build = self.build
        group = self.supports_group(build.groups(), meta=True)
        if group is None or len(group["gems"]) - 1 >= SUPPORT_SLOTS:
            return False
        actives = [g for g in group["gems"] if not g["support"]]
        if len(actives) - 1 >= META_SPELLS_MAX:
            return False
        present = {g["name"] for grp in build.groups() for g in grp["gems"]}
        spells = self.meta_spells(present, self.budget_left(), self.usage_stats())
        if not spells:
            return False
        index, names = group["index"], [g["name"] for g in group["gems"]]
        at = len(actives) + 1  # after the group's spells, before its supports
        scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": n} for n in spells])
        ranked = sorted(zip((s for s, _ in scored), spells), reverse=True)
        before = build.score
        best: tuple[float, dict] | None = None
        for _, spell in ranked[:META_TRIALS]:
            if clock.now() > deadline:
                break
            level = self.usable_level(spell)
            if level is None:
                continue
            gem = {"name": spell, "level": level, "quality": GEM_QUALITY}
            score = self.trial_meta_spell(group, names, at, gem)
            if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                best = (score, gem)
        if best is None:
            return False
        self.set_meta_gems(group, names, at, best[1])
        if build.worse(before):
            self.set_meta_gems(group, names)
            return False
        return build.score > before + EPSILON

    def meta_spells(self, present: set[str], left: float, usage: dict | None) -> list[str]:
        """Spells a meta skill can trigger that the build doesn't use yet (one that needs corpses only with a corpse
        supply: models.corpse_model). A skill that still works without corpses (models.CORPSE_OPTIONAL: Unearth's bone
        spikes hit with none, "Raise spikes of bone from the earth in front of you, damaging enemies", ActiveSkills
        unearth) is always offered (SEARCH16: it was filtered as a corpse skill, so a build with no corpse supply never
        got Unearth; its Bone Constructs from corpses and dead Reviving minions are the models' to count, AUDIT28 A28-5)."""
        from builder.search import models

        corpses = self.corpse_offered(present)
        return [n for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                and {"Spell", "Triggerable"} <= set(gem["skillTypes"]) and not {"Meta", "Persistent"} & set(gem["skillTypes"])
                and not (models.CORPSE_TYPES & set(gem["skillTypes"]) and n not in models.CORPSE_OPTIONAL and not corpses)
                and self._offered(n, left, usage)]

    def corpse_offered(self, present: set[str]) -> bool:
        """Whether a corpse skill is offered: the build has a corpse supply. Before SEARCH14 this called
        models.corpse_supply(present) with no stats, so it read none of the supply (an UNDERCOUNT, MECHB19's routing): not
        the request's boss's killed adds (bosses.kill_stats, which corpse_supply reads from the stats), and not the build's
        own sources (models.CORPSE_SOURCES: Sacrifice's undead Reviving minions), so a Sacrifice build was kept from corpse
        skills. An own source's rate needs the models' minion deaths (Assumptions.models), which this filter doesn't have:
        with one present the skill is offered and the trial rates it (models.corpse_model: no deaths, no uses, no gain)."""
        from builder.search import bosses, models

        if any(name in present for name in models.CORPSE_SOURCES):
            return True
        from builder.request.constraints import mapping_packs  # (R10 MAP1: map packs give corpses at any clear speed)

        if mapping_packs(getattr(self.ctx, "request", None)):
            return True
        boss = getattr(getattr(self.ctx, "request", None), "boss", None) or bosses.DEFAULT
        return models.corpse_supply(present, bosses.kill_stats(boss)) > 0

    def set_meta_gems(self, group: dict, names: list[str], at: int | None = None, spell: dict | None = None) -> None:
        """The meta group's gems as `names` (their levels kept), with `spell` inserted at position `at` (1-based)."""
        kept = {g["name"]: {"name": g["name"], "level": g["level"], "quality": g["quality"]}
                for g in group["gems"] if not g["support"]}
        gems = [kept.get(n) or {"name": n} for n in names]
        if spell is not None:
            gems.insert(at - 1, spell)
        self.build.set_group(index=group["index"], gems=gems)
        if self.resolve is not None:
            self.resolve()

    def trial_meta_spell(self, group: dict, names: list[str], at: int, spell: dict) -> float | None:
        """Score the meta group with one more spell for real, then put it back. None when the new spell isn't triggered at
        META_MIN_RATE or more (see trial_meta)."""
        build = self.build
        snap = takeback_snapshot(build)  # (SEARCH66: the trial ends restored)
        self.set_meta_gems(group, names, at, spell)
        rates = [m["value"] for m in (self.assumptions.mods if self.assumptions is not None else [])
                 if m.get("kind") == "SkillData" and m.get("skill") == spell["name"] and m.get("key") == "triggerRate"]
        triggered = any(s["name"] == spell["name"] and s.get("group") == group["index"] and s.get("triggered")
                        for s in build.call("activeSkills")["skills"])
        score = build.score if triggered and rates and max(rates) >= META_MIN_RATE else None
        if snap is not None:
            build.restore(snap)
            return score
        self.set_meta_gems(group, names)
        return score

    def meta_candidates(self) -> list[str]:
        """Every Meta gem in the gem data, not a hand-kept list: those the meta round can propose (an Energy model; an
        Invocation only while the button cap has room, since you press it), while the others go into left_out with the
        reason, said in the result."""
        from builder.search import models

        cap = self.ctx.request.max_buttons
        room = cap is None or len(self.buttons()) < cap
        names = []
        for name, gem in self.ctx.gems.items():
            if "Meta" not in gem["skillTypes"] or not self.allowed(name) or name in {*models.TOTEM_METAS, *models.MIRAGE_METAS}:
                continue  # (a totem meta is the totem round's, a Mirage the mirage round's)
            modeled, why = models.meta_handling(name)
            if not modeled:
                self.left_out[name] = why
            elif models.META_GEMS[name].get("invocation") and not room:
                self.left_out[name] = f"an Invocation is a button you press, and the build's {cap} buttons are all taken"
            else:
                self.left_out.pop(name, None)
                names.append(name)
        return names

    def totem_round(self, deadline: float) -> bool:
        """Socket the main spell in a totem meta (models.TOTEM_METAS: Spell Totem) and keep it if the build scores better,
        with models.totem_model pricing how many totems its charges keep up. You press the totem instead of the spell, so
        the buttons don't change. The totem's sockets hold the spell and its supports (assumed, as for every meta gem): the
        weakest support goes when all are taken."""

        from builder.search import models

        build = self.build
        group = build.main_group()
        if group is None or group["fromItem"] or clock.now() > deadline:
            return False
        names = [g["name"] for g in group["gems"]]
        if any(n in models.TOTEM_METAS for n in names):
            return False
        active = [g["name"] for g in group["gems"] if not g["support"]]
        if active and active[0] in ATTACK_TOTEMS:
            return self.attack_totem_round(group, deadline)
        if len(active) != 1 or active[0] not in self.ctx.gems:
            return False
        if os.environ.get(ATTACK_TOTEM_PROPOSE_SWITCH, "1") != "0" and self.attack_totem_proposal(group, deadline):
            return True
        types = set(self.ctx.gems[active[0]]["skillTypes"])
        left, usage = self.budget_left(), self.usage_stats()
        before = build.score
        old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
        improved = False
        for totem in models.TOTEM_METAS:
            if totem not in self.ctx.gems or not self.allowed(totem):
                continue
            # (Spell Totem's support part in the game data: a Totemable Spell, not a Cooldown, Triggered, Persistent, Meta or
            # conditional skill)
            if not {"Spell", "Totemable"} <= types or types & {"Cooldown", "Triggered", "Persistent", "Meta", "HasUsageCondition"}:
                self.left_out[totem] = f"{active[0]} isn't a Spell a totem can use (Totemable, no Cooldown)"
                continue
            level = self.usable_level(totem)
            if level is None or not self._offered(totem, left, usage):
                self.left_out[totem] = ("not usable: it needs the build to make Power or Endurance Charges (3 per totem), "
                                        "or it isn't affordable or its attributes aren't met")
                continue
            gems = [dict(g) for g in old]
            supports = [i for i, g in enumerate(group["gems"]) if g["support"] and g["name"] not in self.required_supports]
            if len(old) - 1 >= SUPPORT_SLOTS and supports:
                weakest = self.weakest_slot(group["index"], [i + 1 for i in supports])
                del gems[weakest - 1]
            build.set_group(index=group["index"], gems=[{"name": totem, "level": level, "quality": GEM_QUALITY}, *gems])
            if self.resolve is not None:
                self.resolve()
            if build.score > before + EPSILON:
                self.left_out.pop(totem, None)
                self.shortlist = None  # (the spell is the totem's now: its supports get a full sweep)
                improved = True
                break
            self.left_out[totem] = f"tried with {active[0]}: the build scored no better with it"
            build.set_group(index=group["index"], gems=old)
            if self.resolve is not None:
                self.resolve()
        return improved

    def weaver_round(self, deadline: float) -> bool:
        """(META1, R10 1.0) Put Weaver's Trap in front of the main trap group and keep it if the build scores better.
        PoB prices the group right once it exists (probe POE2T24420): each socketed trap at its throw's cooldown rate
        with the hidden support's +10% cooldown speed (level 20), the socketed throws at 70% of their base costs
        (bridge.installWeaverTrapCost), and the Weaver's own Throw set deals no damage (SEARCH35's noDamageSets, so the
        chooser keeps a socketed trap as the calculated skill: POE2T24424). One press throws them all (no new button).
        The Weaver takes a socket: the weakest support goes when all are taken (as totem_round)."""
        build = self.build
        group = build.main_group()
        if group is None or group["fromItem"] or clock.now() > deadline:
            return False
        if WEAVER_TRAP not in self.ctx.gems or not self.allowed(WEAVER_TRAP):
            return False
        names = [g["name"] for g in group["gems"]]
        if WEAVER_TRAP in names:
            return self.weaver_merge(group, deadline)  # (META2: the other trap groups into it)
        active = [n for n, g in zip(names, group["gems"]) if not g["support"]]
        if not active or not all(is_trap_gem(self.ctx.gems.get(n) or {}) for n in active):
            return False
        level = self.usable_level(WEAVER_TRAP)
        if level is None or not self._offered(WEAVER_TRAP, self.budget_left(), self.usage_stats()):
            self.left_out[WEAVER_TRAP] = "not usable: not affordable, its attributes aren't met, or no weapon for it"
            return False
        before = build.score
        old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
        gems = [dict(g) for g in old]
        supports = [i for i, g in enumerate(group["gems"]) if g["support"] and g["name"] not in self.required_supports]
        if len(old) - len(active) >= SUPPORT_SLOTS and supports:
            del gems[self.weakest_slot(group["index"], [i + 1 for i in supports]) - 1]
        build.set_group(index=group["index"], gems=[{"name": WEAVER_TRAP, "level": level, "quality": GEM_QUALITY}, *gems])
        if self.resolve is not None:
            self.resolve()
        if build.score > before + EPSILON:
            self.left_out.pop(WEAVER_TRAP, None)
            self.shortlist = None
            self.weaver_merge(build.main_group() or group, deadline)
            return True
        self.left_out[WEAVER_TRAP] = f"tried with {', '.join(active)}: the build scored no better with it"
        build.set_group(index=group["index"], gems=old)
        if self.resolve is not None:
            self.resolve()
        return False

    def weaver_merge(self, group: dict, deadline: float) -> bool:
        """(META2, R10 1.0; META1's hand-back 4 (d)) With Weaver's Trap in front of the main traps, try each other trap
        group of the build (enabled, not an item's or a notable's, every active gem a trap) moved into it: its traps
        join the Weaver's socketed traps and its group goes. One press then throws them all with the hidden support's
        cooldown speed; they lose their own group's supports and share the Weaver's. A meta gem's skills and supports
        share its sockets (SUPPORT_SLOTS, the project's assumption for every meta gem), so a support goes for each
        socket past the limit, the weakest first. Kept, one group at a time, only if the build scores better."""
        build = self.build
        improved = False
        tried: set[tuple[str, ...]] = set()
        while clock.now() <= deadline:
            main = build.main_group()
            if main is None or WEAVER_TRAP not in [g["name"] for g in main["gems"]]:
                break
            held = {g["name"] for g in main["gems"]}
            other = next((g for g in build.groups() if g["index"] != main["index"] and g.get("enabled", True)
                          and not g.get("fromItem") and g["gems"] and WEAVER_TRAP not in [x["name"] for x in g["gems"]]
                          and tuple(x["name"] for x in g["gems"]) not in tried
                          and all(is_trap_gem(self.ctx.gems.get(x["name"]) or {})
                                  for x in g["gems"] if not x["support"])
                          and any(not x["support"] and x["name"] not in held for x in g["gems"])), None)
            if other is None:
                break
            tried.add(tuple(x["name"] for x in other["gems"]))
            moved = [{"name": x["name"], "level": x["level"], "quality": x["quality"]} for x in other["gems"]
                     if not x["support"] and x["name"] not in held]
            gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
            actives = [i for i, g in enumerate(main["gems"]) if not g["support"]]
            supports = [i for i, g in enumerate(main["gems"]) if g["support"] and g["name"] not in self.required_supports]
            over = len(gems) - 1 + len(moved) - SUPPORT_SLOTS  # (the Weaver itself takes no socket)
            drop: set[int] = set()
            while over > 0 and supports:
                worst = self.weakest_slot(main["index"], [i + 1 for i in supports]) - 1
                drop.add(worst)
                supports.remove(worst)
                over -= 1
            if over > 0:
                self.left_out.setdefault(WEAVER_TRAP, f"no socket left in it for {', '.join(m['name'] for m in moved)}")
                continue
            last = max(actives)
            kept = [g for i, g in enumerate(gems) if i not in drop]
            at = sum(1 for i in range(last + 1) if i not in drop)
            before, snap = build.score, build.snapshot()
            build.set_group(index=main["index"], gems=[*kept[:at], *moved, *kept[at:]])
            build.remove_group(other["index"])
            if self.resolve is not None:
                self.resolve()
            if build.score > before + EPSILON:
                improved = True
                self.shortlist = None
                continue
            build.restore(snap)
        return improved

    def attack_totem_round(self, group: dict, deadline: float) -> bool:
        """(SEARCH69; COV76's bt2 via the manager 9 Dec 05:37) A main group led by a totem whose spirits use a SOCKETED
        Attack (ATTACK_TOTEMS: Ancestral Warrior Totem, "Each warrior uses a socketed Mace Skill once") holds that Attack:
        without one the totem deals nothing (bt2: the named main read 0 DPS with 5 empty sockets, FEASIBLE). The Attacks
        it can hold are PoB's SupportAncestralWarriorTotemPlayer rule (Attack AND Totemable; not Meta, HasUsageCondition,
        Cooldown, Channel, Triggered or Persistent; vendor act_str.lua ~531-536) with a Mace among their weapon types (the
        gem's text). Ranked by a what-if, the best ATTACK_TOTEM_TRIALS tried for real (the calculated skill chosen
        again each time); the best kept if the build scores better. A group that holds an Attack already is left as it
        is. The Attack takes one of the totem's sockets (assumed, as for every meta gem): the weakest support
        goes when all are taken."""
        build = self.build
        if clock.now() > deadline:
            return False
        totem = next(g["name"] for g in group["gems"] if not g["support"])
        held = [g["name"] for g in group["gems"][1:] if not g["support"]]
        if held and (totem != GRENADE_TOTEM or len(held) >= GRENADES_MOST):
            return False  # (it holds an Attack: kept; the supports step and finalize work on it from here)
        left, usage = self.budget_left(), self.usage_stats()
        candidates = [n for n in self.attack_totem_attacks(totem) if n not in held and self._offered(n, left, usage)]
        if not candidates:
            self.left_out[totem] = f"no Attack {totem} can use is affordable and usable here"
            return False
        index = group["index"]
        base = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
        supports = [i for i, g in enumerate(base) if i > 0 and g["name"] not in self.required_supports
                    and (self.ctx.gems.get(g["name"]) or {}).get("support")]
        if len(base) - 1 >= SUPPORT_SLOTS and supports:
            del base[supports[-1]]  # (room for the Attack: the last support, the round's cheapest guess)
        slot = len(group["gems"]) + 1  # (the what-if appends it; the order in a group changes no number but the calculated skill)
        scored = build.gem_deltas([{"group": index, "slot": slot, "gem": n} for n in candidates])
        order = [n for _, n in sorted(zip((s for s, _ in scored), candidates), key=lambda x: -x[0])]
        before, snap, best = build.score, build.snapshot(), None
        for name in order[:ATTACK_TOTEM_TRIALS]:
            if clock.now() > deadline:
                break
            level = self.usable_level(name) or GEM_LEVEL
            build.set_group(index=index, gems=[base[0], {"name": name, "level": level, "quality": GEM_QUALITY}, *base[1:]])
            if self.resolve is not None:
                self.resolve()
            self.choose_active_skill()
            if build.score > (best[0] if best else before) + EPSILON:
                best = (build.score, build.snapshot(), name)
            build.restore(snap)
        if best is None:
            self.left_out[totem] = f"tried {', '.join(order[:ATTACK_TOTEM_TRIALS])} in it: the build scored no better"
            return False
        build.restore(best[1])
        self.left_out.pop(totem, None)
        self.shortlist = None  # (the group changed: its supports get a full sweep)
        return True

    def attack_totem_proposal(self, group: dict, deadline: float) -> bool:
        """(SEARCH70; SEARCH69's park item 5) A main Mace Attack that a totem of ATTACK_TOTEMS can use (attack_totem_attacks:
        PoB's SupportAncestralWarriorTotemPlayer rule and a Mace weapon type) is tried socketed in that totem, the totem
        leading the group (as totem_round tries a Spell in Spell Totem): the player presses the totem instead of the
        Attack, so the buttons don't change. Kept only if the build scores higher (the calculated skill chosen again);
        else the build goes back. The Attack takes one of the totem's sockets (assumed, as for every meta gem): the
        weakest support goes when all are taken."""
        build = self.build
        attack = next(g["name"] for g in group["gems"] if not g["support"])
        left, usage = self.budget_left(), self.usage_stats()
        before, snap = build.score, None
        for totem in ATTACK_TOTEMS:
            if clock.now() > deadline:
                break
            if totem not in self.ctx.gems or not self.ctx.allowed_gem(totem) or attack not in self.attack_totem_attacks(totem):
                continue
            level = self.usable_level(totem)
            if level is None or not self._offered(totem, left, usage):
                self.left_out[totem] = "not usable here (attributes, level or budget)"
                continue
            snap = snap or build.snapshot()
            gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
            supports = [i for i, g in enumerate(group["gems"]) if g["support"] and g["name"] not in self.required_supports]
            if len(gems) - 1 >= SUPPORT_SLOTS and supports:
                del gems[self.weakest_slot(group["index"], [i + 1 for i in supports]) - 1]
            build.set_group(index=group["index"], gems=[{"name": totem, "level": level, "quality": GEM_QUALITY}, *gems])
            if self.resolve is not None:
                self.resolve()
            self.choose_active_skill()
            if build.score > before + EPSILON:
                self.left_out.pop(totem, None)
                self.shortlist = None  # (the Attack is the totem's now: its supports get a full sweep)
                return True
            self.left_out[totem] = f"tried with {attack} socketed in it: the build scored no better"
            build.restore(snap)
        return False

    def attack_totem_attacks(self, totem: str) -> list[str]:
        """The Attack gems ATTACK_TOTEMS[totem] can hold (attack_totem_round's rule)."""
        weapons = ATTACK_TOTEMS[totem]
        needs, bars = (({"Grenade"}, ATTACK_TOTEM_EXCLUDED - {"Cooldown"}) if totem == GRENADE_TOTEM else
                       ({"Attack", "Totemable"}, ATTACK_TOTEM_EXCLUDED))
        out = []
        for name, gem in self.ctx.gems.items():
            types = set(gem.get("skillTypes") or [])
            if gem.get("support") or not needs <= types or types & bars:
                continue
            if weapons and not set(gem.get("weaponTypes") or []) & weapons:
                continue
            out.append(name)
        return sorted(out)

    def mark_round(self, deadline: float) -> bool:
        """Add a Mark (slice 6) and keep it if the build scores better, models.mark_model pricing what consumption on a boss
        leaves of it: cast by you (a button), socketed in Pounce or Hand of Chayula (the meta is the button), or in a Called
        Shots group the build has (automatic; the Deadeye notable is tried by the ascendancy round, tree.granted_trial). Only Marks the
        model gives something on this build: Sniper's with crits, Voltaic / Freezing when the main skill can Electrocute /
        Freeze; Bloodhound's adds nothing PoB counts. Any button must fit the cap."""
        from builder.search import missing6, models

        self._held = None  # (SEARCHB49, KEEP_WINNER)
        build = self.build
        if clock.now() > deadline or self.build.main_group() is None:
            return False
        groups = [g for g in build.groups() if g["enabled"]]
        held = {g["name"] for grp in groups for g in grp["gems"] if g["name"] in models.MARKS or g["name"] == "Pounce"}
        # (MISSING6 U91; an UNDERCOUNT) an enemy carries one Mark, but each KIND of Mark has its own (KeywordPopups Mark;
        # number_of_marks_allowed_per_type 1): where the fight brings adds, or on a map, a second kind goes on those
        # (missing4.buff_on_adds, missing6.blood_on_deaths), cast by you. At most two kinds
        second = bool(held)
        if second and (len(held & set(models.MARKS)) > 1 or not missing6.others_to_mark(build)):
            return False
        player_groups = [g for g in build.groups() if not g["fromItem"]]
        stats = build.call("stats", fields=["CritChance", "FreezeBuildupAvg", "ElectrocuteBuildupAvg"])
        gives = {"Sniper's Mark": models.number(stats.get("CritChance")) > 0,
                 **{m: models.number(stats.get(f"{a}BuildupAvg")) > 0 for m, a in models.MARK_BUFFS.items()}}
        left, usage = self.budget_left(), self.usage_stats()
        cap = self.ctx.request.max_buttons
        before = build.score
        # (PoB gives a group a notable grants a source, so it reads as fromItem)
        called = next((g for g in groups if g["gems"] and g["gems"][0]["name"] == "Called Shots"), None)
        best: tuple[float, dict] | None = None
        tried: list[str] = []
        for mark in models.MARKS:
            if mark in held:
                continue
            level = self.usable_level(mark)
            if not gives.get(mark):
                self.left_out[mark] = ("Bloodhound's Mark adds nothing PoB counts to the main skill" if mark not in gives
                                       else "the model gives it nothing on this build (no crits, or the main skill can't "
                                            "inflict its ailment)")
                continue
            if level is None or not self._offered(mark, left, usage):
                self.left_out[mark] = "not usable: not affordable, or its attributes aren't met"
                continue
            # (MISSING11 U167: a Pounce or Hand of Chayula no weapon of the build can use isn't offered: _offered)
            gem = {"name": mark, "level": level, "quality": GEM_QUALITY}
            placements: list[dict] = []
            if called is not None and not second:
                placements.append({"index": called["index"],
                                   "gems": [{"name": g["name"], "level": g["level"], "quality": g["quality"]}
                                            for g in called["gems"]] + [gem]})
            if len(player_groups) < gem_group_limit(self.build):
                placements.append({"gems": [gem]})
                for meta in () if second else ("Pounce", "Hand of Chayula"):
                    meta_level = self.usable_level(meta)
                    if meta_level is not None and self._offered(meta, left, usage):
                        placements.append({"gems": [{"name": meta, "level": meta_level, "quality": GEM_QUALITY}, gem]})
            for place in placements:
                if clock.now() > deadline:
                    break
                score = self.trial_mark(place, cap)
                if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                    best = (score, place)
            tried.append(mark)
        # Pounce with no Mark gem in it triggers its own Predator's Mark (MECH34: models.PREDATORS_MARK prices it)
        pounce_level = None if second else self.usable_level("Pounce")
        if (len(player_groups) < gem_group_limit(self.build) and clock.now() <= deadline and pounce_level is not None
                and self._offered("Pounce", left, usage)):
            place = {"gems": [{"name": "Pounce", "level": pounce_level, "quality": GEM_QUALITY}]}
            score = self.trial_mark(place, cap)
            if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                best = (score, place)
            tried.append("Pounce")
        chosen = best[1]["gems"][-1]["name"] if best else None
        for mark in tried:
            if mark != chosen:
                self.left_out[mark] = "tried: the build scored no better with it (or it needed a button over the cap)"
        if best is None:
            return False
        place = best[1]
        if not self._put_held(_place_key(place)):
            if "index" in place:
                build.set_group(index=place["index"], gems=place["gems"])
            else:
                build.set_group(gems=place["gems"], label=MARK_LABEL)
            if self.resolve is not None:
                self.resolve()
        self.left_out.pop(place["gems"][-1]["name"], None)
        return build.score > before + EPSILON

    def mirage_round(self, deadline: float) -> bool:
        """Slice 7: a ranged Attack for a Mirage, kept if the build scores better, models.mirage_model pricing the share
        of time the Mirage is up (one per 10 s). In a Mirage Deadeye group the build has (the notable's; the ascendancy
        round tries it, tree.granted_trial), else in a new Mirage Archer group (60 Spirit, within the spare-Spirit floor; persistent, so no button).
        The Attacks are ones the build doesn't use, ranked by what PoB adds to Full DPS (it counts the Attack as always
        on, so only a ranking); the best MIRAGE_TRIALS get a real trial."""
        from builder.search import models

        self._held = None  # (SEARCHB49, KEEP_WINNER)
        build = self.build
        if clock.now() > deadline or build.main_group() is None:
            return False
        groups = [g for g in build.groups() if g["enabled"]]
        skills = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
        metas = {s.name: s for s in skills if s.name in models.MIRAGE_METAS}
        if any(s.attack and s.name not in models.MIRAGE_METAS and s.group == m.group for m in metas.values() for s in skills):
            return False  # a Mirage has its Attack already
        present = {g["name"] for grp in groups for g in grp["gems"]}
        left, usage = self.budget_left(), self.usage_stats()
        deadeye = next((g for g in groups if any(x["name"] == "Mirage Deadeye" for x in g["gems"])), None)
        # (R10 GAP5) the gem as the active data names it: 1.0's "Projected Mirage" (models.MIRAGE_ARCHER_NAMES)
        archer = next((n for n in models.MIRAGE_ARCHER_NAMES if n in self.ctx.gems), models.MIRAGE_ARCHER_NAMES[0])
        if deadeye is None and (len([g for g in build.groups() if not g["fromItem"]]) >= gem_group_limit(self.build)
                                or present & set(models.MIRAGE_ARCHER_NAMES) or not self._offered(archer, left, usage)
                                or self.usable_level(archer) is None):
            return False
        meta = "Mirage Deadeye" if deadeye is not None else archer
        attacks = [n for n, gem in self.ctx.gems.items() if not gem["support"] and n not in present
                   and "Attack" in gem["skillTypes"] and ({"RangedAttack", "CrossbowAmmoSkill"} & set(gem["skillTypes"]))
                   and not {"Meta", "Persistent", "Triggered"} & set(gem["skillTypes"]) and self._offered(n, left, usage)]
        if not attacks:
            return False
        spare_floor = max(0, self.ctx.request.floors.spare_spirit or 0)
        levels = entry_levels(self.build, [meta, *attacks])
        cases = [{"newGroup": [meta, n], "level": min(levels[meta], levels[n]), "quality": GEM_QUALITY, "fullDPS": True} for n in attacks]
        full = []
        for start in range(0, len(cases), 50):
            full += build.call("gemDeltas", cases=cases[start:start + 50], fields=["FullDPS", "SpiritUnreserved"],
                               fullDPS=True, skipEHP=True)["results"]
        base = models.number(build.stats.get("FullDPS"))
        ranked = sorted(((float(r.get("FullDPS") or 0), n) for r, n in zip(full, attacks)
                         if float(r.get("FullDPS") or 0) > base
                         and (deadeye is not None or models.number(r.get("SpiritUnreserved")) >= spare_floor)), reverse=True)
        before = build.score
        best: tuple[float, dict] | None = None
        for _, name in ranked[:MIRAGE_TRIALS]:
            if clock.now() > deadline:
                break
            level = self.usable_level(name)
            if level is None:
                continue
            gem = {"name": name, "level": level, "quality": GEM_QUALITY}
            if deadeye is not None:
                place = {"index": deadeye["index"], "gems": [{"name": g["name"], "level": g["level"], "quality": g["quality"]}
                                                             for g in deadeye["gems"]] + [gem]}
            else:
                place = {"gems": [{"name": meta, "level": self.usable_level(meta), "quality": GEM_QUALITY}, gem],
                         "label": MIRAGE_LABEL}
            score = self.trial_mark(place, self.ctx.request.max_buttons)
            if score is not None and score > before + EPSILON and (best is None or score > best[0]):
                best = (score, place)
        if best is None:
            self.left_out[meta] = "tried: no ranged Attack in a Mirage scored better (or none fits the Spirit left)"
            return False
        place = best[1]
        if not self._put_held(_place_key(place)):
            if "index" in place:
                build.set_group(index=place["index"], gems=place["gems"])
            else:
                build.set_group(gems=place["gems"], label=MIRAGE_LABEL)
            if self.resolve is not None:
                self.resolve()
        self.left_out.pop(meta, None)
        return build.score > before + EPSILON

    def fill_granted(self, skill: str) -> bool:
        """Fill the group of a meta skill a notable grants (tree.GRANTED_METAS) with what it uses: a Mark in Called Shots,
        a ranged Attack in Mirage Deadeye, a spell (with supports) in an Energy meta such as Fire Spell on Hit. For the
        ascendancy round's trial of the notable."""
        from builder.search import models

        deadline = clock.now() + GRANTED_FILL_SECONDS
        if skill == "Called Shots":
            return self.mark_round(deadline)
        if skill in models.META_GEMS:
            return self.granted_meta_round(deadline)
        if skill == models.HOLLOW_FORM:
            return self.hollow_round(deadline)
        return self.mirage_round(deadline)

    def hollow_round(self, deadline: float) -> bool:
        """Slice 8: move the main skill (a melee Attack) and its supports into the Hollow Form group the notable grants,
        so you channel Hollow Form and its images use it (models.hollow_model prices the images its Power Charges add),
        the old group switched off. Kept if the build scores better within the button cap; undone otherwise."""
        from builder.search import models

        build = self.build
        main = build.main_group()
        if clock.now() > deadline or main is None or main["fromItem"]:
            return False
        hollow = next((g for g in build.groups() if g["enabled"] and g["fromItem"]
                       and any(x["name"] == models.HOLLOW_FORM for x in g["gems"])), None)
        if hollow is None or len(hollow["gems"]) > 1:
            return False  # (no group, or it holds something already)
        attack = next((g for g in main["gems"] if g.get("enabled", True) and g["name"] in self.ctx.gems
                       and not self.ctx.gems[g["name"]]["support"]), None)
        types = set(self.ctx.gems[attack["name"]]["skillTypes"]) if attack else set()
        if attack is None or not {"Attack", "Melee"} <= types or types & models.HOLLOW_EXCLUDES:
            self.left_out[models.HOLLOW_FORM] = "the main skill isn't a melee Attack Hollow Form can use"
            return False
        before, snap = build.score, build.snapshot()
        moved = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]
                 if g.get("enabled", True)]
        keep = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in hollow["gems"]]
        build.set_group(index=main["index"], enabled=False)
        build.set_group(index=hollow["index"], gems=keep + moved, main=True, mainActiveSkill=2)
        if self.resolve is not None:
            self.resolve()
        # The new group starts on the Attack's default part and stat set: choose again, so a multi-part Attack is
        # scored at its best part in Hollow Form (the manager's ruling, 12 Nov 2026, COVC5)
        self.choose_active_skill()
        cap = self.ctx.request.max_buttons
        if build.score <= before + EPSILON or (cap is not None and len(self.buttons()) > cap):
            build.restore(snap)
            if self.resolve is not None:
                self.resolve()
            self.left_out[models.HOLLOW_FORM] = "tried: the main skill in Hollow Form scored no better (or went over the cap)"
            return False
        self.left_out.pop(models.HOLLOW_FORM, None)
        return True

    def roar_round(self, deadline: float) -> bool:
        """Slice 7: Ferocious Roar on its own (its Rage, models.roar_model, and its Armour Break,
        conditions.Conditions.roar_evidence; PoB reads neither), kept if the build scores better and its button fits the
        cap. Only for an Attack main skill; PoB disables it without a Talisman. A Warcry socketed in it isn't proposed:
        the search doesn't use Warcries yet."""
        from builder.search import models

        self._held = None  # (SEARCHB49, KEEP_WINNER)
        build = self.build
        name = models.FEROCIOUS_ROAR  # (its Talisman: _offered)
        if (clock.now() > deadline or build.main_group() is None or self.conditions is None
                or "Attack" not in self.conditions.main_types):
            return False
        if any(g["name"] == name for grp in build.groups() for g in grp["gems"]):
            return False
        if len([g for g in build.groups() if not g["fromItem"]]) >= gem_group_limit(self.build):
            return False
        level = self.usable_level(name)
        if level is None or not self._offered(name, self.budget_left(), self.usage_stats()):
            self.left_out[name] = "not usable: not affordable, its attributes aren't met, or no weapon for it"
            return False
        before = build.score
        place = {"gems": [{"name": name, "level": level, "quality": GEM_QUALITY}], "label": ROAR_LABEL}
        score = self.trial_mark(place, self.ctx.request.max_buttons)
        if score is None or score <= before + EPSILON:
            self.left_out[name] = ("tried: its button doesn't fit the cap" if score is None
                                   else "tried: no gain (no Talisman, or its Rage and Armour Break don't pay for the time it takes)")
            return False
        if not self._put_held(_place_key(place)):
            build.set_group(gems=place["gems"], label=ROAR_LABEL)
            if self.resolve is not None:
                self.resolve()
        self.left_out.pop(name, None)
        return build.score > before + EPSILON

    def trial_mark(self, place: dict, cap: int | None) -> float | None:
        """Score a Mark placement for real (commit, resolve, read, undo); None if its buttons go over the cap."""
        build = self.build
        snap = takeback_snapshot(build)  # (SEARCH66: the trial ends restored, not re-settled from its own state)
        base = build.score
        if "index" in place:
            old = next(g for g in build.groups() if g["index"] == place["index"])
            old_gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in old["gems"]]
            build.set_group(index=place["index"], gems=place["gems"])
        else:
            added = build.set_group(gems=place["gems"], label=place.get("label", MARK_LABEL))
        if self.resolve is not None:
            self.resolve()
        score = build.score if cap is None or len(self.buttons()) <= cap else None
        if snap is not None:
            self._hold(_place_key(place), base, score)
            build.restore(snap)
            return score
        if "index" in place:
            build.set_group(index=place["index"], gems=old_gems)
        else:
            build.remove_group(added["index"])
        if self.resolve is not None:
            self.resolve()
        return score

    def buttons(self) -> list[str]:
        """The skills the build makes the player press (constraints.player_buttons' rule on the current groups): not
        persistent, meta-triggered, triggered or item-granted; an Invocation is one, and so is a pressed meta a passive
        or item grants (Hollow Form)."""
        from builder.request.constraints import item_skill_used, presses

        names: list[str] = []
        pressed = pressed_item_skills(self.build)  # (an item-granted skill the build uses is one: item_skill_used)
        for group in self.build.groups():
            if not group["enabled"]:
                continue
            known = self.ctx.any_gems
            gems = [known[g["name"]] for g in group["gems"] if g.get("enabled", True) and g["name"] in known]
            by_meta = any("Meta" in g["skillTypes"] for g in gems if not g["support"])
            used = len([g for g in gems if not g["support"]]) > 1  # (a granted meta with nothing in it isn't pressed)
            for gem in gems:
                if group["fromItem"] and not item_skill_used(group, gem, used, pressed):
                    continue
                if presses(gem) and not (by_meta and "Meta" not in gem["skillTypes"]) and gem["name"] not in names:
                    names.append(gem["name"])
        # (MECHD31, R102-49: each Command the build presses is a button of its own, gem minions too; one already named
        # by an item-granted group isn't counted twice)
        names += [c for c in pressed_commands(self.build) if c not in names]
        # (SEARCH44, THE USER 27 Nov: a flask the build drinks for its damage is a button: damage_flask_buttons)
        # (R10 NEWS2, the manager's grant 10 Dec 00:37; AUDIT69 A67-71) and a press a 1.0 ascendancy node grants (no PoB
        # group): the ONE list, master_at_arms.granted_buttons (the Shadow's Bloodstalker, Assassin's Mark, Izaro's
        # Prototype; the Infernal hounds' Command: Instability; Dreamer's Path)
        from builder.preview.master_at_arms import granted_buttons

        return names + damage_flask_names(self) + [n for n in granted_buttons(self.build) if n not in names]

    def damage_flask_names(self) -> list[str]:
        return damage_flask_names(self)

    def trial_meta(self, gems: list[dict]) -> float | None:
        """Score a meta group for real: commit, resolve, read, undo. None when PoB doesn't let the meta trigger the spell
        (it would count the spell as cast by hand) or the Energy model gives it no triggers."""
        build = self.build
        snap = takeback_snapshot(build)  # (SEARCH66: the trial ends restored, not re-settled from its own state)
        base = build.score
        added = build.set_group(gems=gems, label=META_LABEL, fullDPS=True)
        if self.resolve is not None:
            self.resolve()
        triggered = any(s["name"] == gems[1]["name"] and s.get("group") == added["index"] and s.get("triggered")
                        for s in build.call("activeSkills")["skills"])
        # (and the Energy model gives it a rate: a spell that never fires must not pay through anything PoB counts of it)
        rates = [m["value"] for m in (self.assumptions.mods if self.assumptions is not None else [])
                 if m.get("kind") == "SkillData" and m.get("skill") == gems[1]["name"] and m.get("key") == "triggerRate"]
        triggered = triggered and bool(rates) and max(rates) >= META_MIN_RATE
        score = build.score if triggered else None
        if snap is not None:
            self._hold(_held_key(gems, META_LABEL), base, score)
            build.restore(snap)
            return score
        build.remove_group(added["index"])
        if self.resolve is not None:
            self.resolve()
        return score

    def _offered(self, name: str, left: float, usage: dict | None, held: bool = True) -> bool:
        """Can the build put this gem in now? `held`: with a weapon it holds (weapon_fits); False for a skill something else
        uses (a companion's socketed skill: models.companion_uses has its own weapon rule)."""
        return (name in self.ctx.gems and self.allowed(name) and self.ctx.gem_price(name) is not None
                and self.affordable(name, 0.0, left) and self.usable(name, usage)
                and (not held or self.weapon_fits(name, usage)))

    def weapon_fits(self, name: str, seen: dict | None = None) -> bool:
        """(MISSING11 U167; an OVERCOUNT) Can one of the build's weapons use this skill (either weapon set, Hollow Palm's or
        Facebreaker's empty hands, the Feral keystone: bridge weaponMisfits)? PoB disables a skill the weapon can't use, but
        what its group brings beside it still counted a little: the Mark round put Pounce (needs a Talisman) and Hand of
        Chayula (needs a Quarterstaff) in builds holding neither. `seen`: a round's own dict, which keeps the bridge's
        answer (one call a round; the weapons don't change inside one). A gem with no weapon list always fits."""
        gem = self.ctx.gems.get(name) or {}
        if gem.get("support") or not gem.get("weaponTypes"):
            return True
        misfits = (seen or {}).get(WEAPON_MISFITS)
        if misfits is None:
            misfits = frozenset(self.build.call("weaponMisfits")["names"])
            if seen is not None:
                seen[WEAPON_MISFITS] = misfits
        return name not in misfits
