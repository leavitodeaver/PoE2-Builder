"""1.0 changes to existing support gems (R10 GEMB1, the GEM2 lane; THE USER, 8 Dec 2026: "start building 1.0 changes in
now. I would like to stop relying on PoB entirely").

Each change is read from the 1.0.0 patch notes (scratch/manager/research/patchnotes/1.0.0.md, cited by line) and applies
only under the 1.0 rules (builder.rules10.on(), the default); POE2_RULES=0.5 keeps 0.5's reading. Every number is ONE
named constant here, so the 1.0 game-file export (11 Dec) replaces it in one place.

Why a remap: the bridge reads each support's stats from PoB's 0.5 data (vendored PoB bb52d6b368), so a support whose value,
wording or window 1.0 changed still arrives with 0.5's stat id and value. The functions below turn that 0.5 read into
1.0's line. WAITS-1.0-DATA for every row here: 1.0 may give these supports NEW stat ids (GrantedEffectStatSets
Support*Player rows, StatDescriptions gem_stat_descriptions); once the export lands, the ledger entries' `match:` and the
stat tables (models.RETREAT_STATS, PURSUIT_STATS) take the 1.0 ids and the remaps here go (a 1.0 id the tables don't
know reads 0: an UNDERCOUNT until then, said in each note).

This module imports models lazily (models imports it).
"""

from __future__ import annotations

import dataclasses
import math

from functools import cache

from builder import rules10
from builder.search.traced import Traced

# --- "Recently" (Pursuit III, 1.0.0 line 1316; Retreat III, line 1333) ------------------------------------------------
# KeywordPopups "Recently": "Recently refers to the past 4 seconds." (game 26650308, row 42; the 1.0 export re-checks it)
RECENTLY_SECONDS = 4.0
PURSUIT_III_MORE_1_0 = 35.0  # "Supported Skills deal 35% more Melee Damage if you have Damaged an Enemy with a Projectile
#                              Attack Hit Recently" (line 1316; was 30% in the last two seconds)
RETREAT_III_MORE_1_0 = 35.0  # "Supported Skills deal 35% more Projectile Damage if you have Damaged an Enemy with a Melee
#                              Hit Recently" (line 1333; was 30% in the last two seconds)
PURSUIT_III_STAT = ("support_advancing_assault_melee_damage_+%_final_if_projectile_attack_damage_hit_in_past_2_seconds")
RETREAT_III_STAT = "support_retreating_assault_projectile_damage_+%_final_if_melee_hit_in_past_2_seconds"
RECENTLY_10 = {PURSUIT_III_STAT: "PURSUIT_III_MORE_1_0", RETREAT_III_STAT: "RETREAT_III_MORE_1_0"}  # (FILLS below)


# --- the 11 Dec fill (support10_data): each constant above is the PROVISIONAL default; where the newest game export holds
# the 1.0 gem, its value is read from the export by the stat's meaning (one regex each), so the export fills them in one
# step. FILLS: {constant name: (gem name, stat-id regex)}.
FILLS = {
    "PURSUIT_III_MORE_1_0": ("Pursuit III", r"melee_damage_\+%_final"),
    "RETREAT_III_MORE_1_0": ("Retreat III", r"projectile_damage_\+%_final"),
    "PRACTICAL_MAGIC_I_MORE_1_0": ("Practical Magic I", r"spell_damage"),
    "RETALIATE_I_MORE_1_0": ("Retaliate I", r"attack_damage_\+%_final"),
    "RETALIATE_II_MORE_1_0": ("Retaliate II", r"attack_damage_\+%_final"),
}


@cache
def filled(constant: str) -> tuple[float, str]:
    """(value, source) of one constant above: the newest export's 1.0 value where it holds it, else the provisional."""
    from builder.search.support10_data import game_value, is_1_0_export

    default = float(globals()[constant])
    if constant not in FILLS:
        return default, "provisional"
    try:
        if not is_1_0_export():  # (a 0.5 export holds these gems with 0.5's values: never read from it)
            return default, "provisional (the newest export is 0.5's)"
        return game_value(*FILLS[constant], default)
    except (OSError, ValueError, KeyError):
        return default, "provisional (the export couldn't be read)"


def value(constant: str) -> float:
    return filled(constant)[0]


def recently_10(stat: str, more: float, window: float) -> tuple[float, float]:
    """(more %, window s) of a Pursuit / Retreat stat as read: Pursuit III's and Retreat III's two-second stats are 1.0's
    35% in "Recently" (4 s) under the 1.0 rules (lines 1316, 1333); everything else as read. Pursuit I / II and Retreat I /
    II (the 8 s stats) aren't in the notes: unchanged."""
    if rules10.on() and stat in RECENTLY_10 and more > 0:
        return value(RECENTLY_10[stat]), RECENTLY_SECONDS
    return more, window


# --- gem_stat entries whose line 1.0 changed (models.gem_stat_model's hook) ---------------------------------------------
# Practical Magic I (line 1306): "Gain 15% more Spell damage for 8 seconds on Heavy Stunning an enemy" (was 30% increased).
# Practical Magic II (line 1307) "can no longer be obtained": an imported 0.5 copy (its stat reads 40) keeps 0.5's line,
# what a legacy copy does in 1.0 being unpublished (UNVERIFIED).
PRACTICAL_MAGIC_ENTRY = "support-practical-magic-spell-damage"
PRACTICAL_MAGIC_I_05 = 30.0  # (SupportPracticalMagicPlayer's stat value in 0.5: tells Practical Magic I from II's 40)
PRACTICAL_MAGIC_I_MORE_1_0 = 15.0
# Thrill of the Kill I / II (lines 1360-1361): "Gain 25% of Damage as Lightning Damage" (was for Attacks only). The value
# is unchanged; the line loses "with Attacks". (Line 1160, Electrocuting as well as Shock, is another queue's.)
THRILL_ENTRY = "support-thrill-of-the-kill-buff"
# Retaliate I / II (lines 1331-1332): "deal 35% (40%) more Attack Damage while you have Stun Buildup" (was up to 40%
# more, scaling with the Stun Bar's fill). In 0.5 both carry support_max_attack_damage_+%_final_from_current_poise 40;
# Retaliate II alone (of the two) also carries support_hit_damage_stun_multiplier_+%_final_from_current_poise (its "Hits
# Stun as though dealing more Damage" line; the ledger entry's share_stats now asks the bridge for it). Spar carries it
# too: Retaliate I beside Spar on one skill reads as II (40 for 35: a 5-point OVERCOUNT, LOW; no such pair expected).
RETALIATE_ENTRY = "support-retaliate-stun-bar-damage"
RETALIATE_I_MORE_1_0, RETALIATE_II_MORE_1_0 = 35.0, 40.0
RETALIATE_II_MARK = "support_hit_damage_stun_multiplier_+%_final_from_current_poise"
STUN_BUILDUP_SHARE = "stun_buildup_10"  # (models.SHARES / SKILLS_SHARES key)


def _changed(entry, **kw):
    raw = {**entry.raw, "_rules10": True, **kw.pop("raw", {})}
    return dataclasses.replace(entry, raw=raw, **kw)


def gem_stat_10(entry, skill, values: dict[str, float]):
    """(entry, values) for models.gem_stat_model: under the 1.0 rules, the entries above with 1.0's line, value and share;
    any other entry, and everything under 0.5's rules, as given."""
    if not rules10.on() or not values:
        return entry, values
    if entry.id == PRACTICAL_MAGIC_ENTRY:
        # (GAP4, 11 Dec) over PoB's 1.0 data the gem carries 1.0's own stat, ..._+%_final_buff_on_heavy_stunning (a MORE;
        # 27312575: Practical Magic 15, Practical Magic II 40): its 1.0 line with the value read, whatever the value
        final = {k: v for k, v in values.items() if "_final_" in k}
        if final:
            new = entry if entry.raw.get("_rules10") else _changed(
                entry, replace=("1% more Spell Damage",),
                title="Practical Magic, more Spell damage for 8 s on Heavy Stunning (1.0's stat; at the share of the "
                      "fight its Heavy Stuns keep it up)",
                notes=entry.notes + " 1.0: the gem's own 1.0 stat (a MORE), its value as read (27312575: 15; II 40).")
            return new, final
        if any(abs(v - PRACTICAL_MAGIC_I_05) > 1e-9 for v in values.values()):
            return entry, values  # (a legacy Practical Magic II: 0.5's line, see above)
        new = entry if entry.raw.get("_rules10") else _changed(
            entry, replace=("1% more Spell Damage",),
            title="Practical Magic I, 15% more Spell damage for 8 s on Heavy Stunning (1.0; at the share of the fight "
                  "its Heavy Stuns keep it up)",
            notes=(entry.notes + " 1.0 (1.0.0 line 1306): 15% MORE Spell damage (was 30% increased); the value is "
                   "support10.PRACTICAL_MAGIC_I_MORE_1_0 (provisional until the 1.0 export)."))
        return new, {k: value("PRACTICAL_MAGIC_I_MORE_1_0") for k in values}
    if entry.id == THRILL_ENTRY:
        new = entry if entry.raw.get("_rules10") else _changed(
            entry, replace=("Gain 1% of Damage as Extra Lightning Damage",),
            title="Thrill of the Kill I/II, Gain 25% of Damage as Lightning for 8 s on Culling (1.0: all damage, not "
                  "Attacks only; fed by culled adds; 0 against a lone boss)",
            notes=entry.notes + " 1.0 (1.0.0 lines 1360-1361): all Damage, no longer Attacks only.")
        return new, values
    if entry.id == RETALIATE_ENTRY:
        two = number(skill.support_stats.get(RETALIATE_II_MARK)) > 0
        new = entry if entry.raw.get("_rules10") else _changed(
            entry, raw={"share": STUN_BUILDUP_SHARE},
            title="Retaliate I/II, 35% / 40% more Attack Damage while you have Stun Buildup (1.0; at the share of the "
                  "fight your own Parries / raised shield keep buildup on your bar)",
            notes=(entry.notes + " 1.0 (1.0.0 lines 1331-1332): 35% (I) / 40% (II) more Attack Damage WHILE you have "
                   "any Stun Buildup (was up to 40%, scaling with the bar's fill); counted at "
                   "support10.stun_buildup_share."))
        more = value("RETALIATE_II_MORE_1_0") if two else value("RETALIATE_I_MORE_1_0")
        return new, {k: v if k.endswith("_is_nonzero") else more for k, v in values.items()}  # (U610: 1.0's own stat, 35 or 40 as read)
    return entry, values


def number(value) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


# --- Retaliate's 1.0 share: the share of the fight with Stun Buildup on your bar ----------------------------------------
# KeywordPopups HeavyStunPlayer (game 26650308): players "can receive Heavy Stun buildup where specifically mentioned while
# taking specific actions (such as raising their Shield, Parrying with a Buckler, or riding a mount). A player's stun bar
# only empties when they are not taking these actions or Heavily Stunned." After the action the bar waits 2 s, then
# empties 50% of the bar a second (PoB Data/Misc.lua characterConstants poise_decay_delay_ms 2000 / poise_decay_%_per_
# second 50: recovery.HEAVY_DECAY_DELAY / HEAVY_DECAY_PER_SECOND, MECHC30's). So the build's own buildup sources are its
# actions; a player who takes Retaliate plays to feed it (CLAUDE.md's rate rule), and each source is read from the build:
# - a main Resonating Shield channel (recovery.ACTIVE_BLOCK_CHANNELS): the bar never decays during the channel; buildup is
#   on it all fight but for the Heavy-Stunned share (recovery.channel_heavy_stun, where the bridge gave its fields; else
#   1.0, said);
# - Parry (or Refutation's parries, models.PARRY_SKILLS) in the build: a parry each telegraphed boss hit, one every
#   models.PARRY_EVERY s (the user's fair 5 s, MEDIUM); each parried hit not evaded ("Evasion instead grants an equal
#   chance to avoid this Heavy Stun buildup") leaves buildup b for 2 s + b / 50% a second: up min(1, (2 + b / 0.5) /
#   PARRY_EVERY) x (1 - Evade) of the fight; b from recovery.heavy_buildups at the parry threshold where the bridge gave
#   its fields, else 0 (the lower reading: the 2 s delay alone);
# - Refutation's blocks during its buff (GEMB1 turn 2, the manager's item 3): the buff isn't an action, but the bar waits
#   2 s after a hit and the boss's blocked hits come closer than that, so it holds buildup from the first blocked hit
#   to the buff's end + 2 s (recovery.py's REFUTATION note, MECHC). Cast on its cooldown, which doesn't recover during
#   the buff: a cycle of buff + cooldown (the Skill's cooldown; none read: the buff alone, the upper reading, said).
#   The first blocked hit comes after every / blockable s on average (the boss's hits, boss_hits.shares; Evasion
#   avoids the buildup). Up min(1, (max(0, buff - wait) + 2 s) / cycle) of the fight.
# - Raise Shield taps: a labelled GAP (not read: an UNDERCOUNT). Taps are a play models.raised_plan (MECH-C's) chooses
#   for its own lines; a tap rate chosen to feed Retaliate is the owner's to add: FOR MECH-C (raised_plan).
# The sources overlap in time, so the largest is taken (the lower reading). No source: 0. UNVERIFIED: whether 1.0 lets
# players take Stun Buildup from ordinary hits (the notes don't say; the 1.0 KeywordPopups row settles it: RESEARCH).
SHIELD_RAISE_SKILLS = ("Raise Shield",)
REFUTATION = "Refutation"


def stun_buildup_share(skill, stats: dict, main=None, prev: float = 0.0) -> tuple[float, str, str]:
    from builder.search import boss_hits, missing7, models, recovery

    skills = stats.get("_skills") or []
    names = {s.name for s in skills}
    if missing7.cannot_block(stats.get("_texts") or ()):  # (MISSING7 2: every source below is a Blocked hit)
        return 0.0, f"no Stun Buildup on your bar: {missing7.CANNOT_BLOCK_HOW}", ""
    play = ("Keep Stun Buildup on your bar: Parry the boss's hits (or channel a raised shield) with the supported skill's "
            "build; the bonus lasts while any buildup remains (2 s after the action, then 50% of the bar a second).")
    readings, parts = [], []
    fields = "StunThreshold" in stats
    if main is not None and main.name in recovery.ACTIVE_BLOCK_CHANNELS:
        if fields:
            stunned, _, how = recovery.channel_heavy_stun(stats)
            readings.append(1.0 - stunned)
            parts.append(f"{main.name} channelled: buildup on the bar all fight but the {stunned:.0%} Heavily Stunned")
        else:
            readings.append(1.0)
            parts.append(f"{main.name} channelled: buildup on the bar all fight (its Heavy-Stunned share not reported)")
    if names & set(models.PARRY_SKILLS) or models.parries_made(skills, stats):  # (MECHR4: the dual-sword Parry too)
        from builder.search import r10_gemr1

        def parried(st: dict) -> tuple[float, float, float, float]:
            bars = 0.0
            if fields:
                # (GEMR35, PARSE21: one hit-mix reader) each parried hit's own buildup, capped at a full bar per hit
                buildups, _ = r10_gemr1.hit_mix(st, recovery.PARRY_STUN_THRESHOLD)
                bars = min(1.0, sum(w * min(1.0, b) for w, b in buildups))
            evade = boss_hits.evade_block(st)[0]
            hold = recovery.HEAVY_DECAY_DELAY + bars / recovery.HEAVY_DECAY_PER_SECOND
            return min(1.0, hold / models.PARRY_EVERY) * (1 - evade), bars, evade, hold

        # (GEMR37) a gain: on the worst-case pinnacle the lowest real preset's reading (r10_gemr1.floor_on_worst)
        (share, bars, evade, hold), where = r10_gemr1.floor_on_worst(stats, parried)
        readings.append(share)
        parts.append(f"a parry every {models.PARRY_EVERY:g} s leaves buildup {hold:.1f} s (2 s delay + {bars:.0%} of the "
                     f"bar at 50%/s" + ("" if fields else ", its size not reported: the lower reading") + ")"
                     + (f", less {evade:.0%} Evasion's chance to avoid it" if evade > 0 else "")
                     + (f" ({where})" if where else ""))
    refute = next((s for s in skills if s.name == REFUTATION), None)
    if refute is not None:
        buff = recovery.REFUTATION_BUFF_SECONDS
        unavoidable, evadable = boss_hits.shares(stats)
        every = number(stats.get("enemySkillTime")) or 0.7
        blocked = max(1 - unavoidable - evadable, 0.0) * (1 - boss_hits.evade_block(stats)[0]) / every
        if blocked > 0:
            wait = 1 / blocked
            cooldown = number(refute.cooldown)
            cycle = buff + cooldown if cooldown > 0 else buff
            hold = max(0.0, buff - wait) + recovery.HEAVY_DECAY_DELAY
            readings.append(min(1.0, hold / cycle))
            parts.append(f"Refutation's blocks in its {buff:g} s buff: buildup from the first blocked hit (~{wait:.1f} s "
                         f"in) to 2 s after it ends, a cast every {cycle:g} s"
                         + ("" if cooldown > 0 else " (no cooldown read: the buff alone, the upper reading)"))
    gaps = sorted(names & set(SHIELD_RAISE_SKILLS))
    gap = f"; not read (an UNDERCOUNT for them): {', '.join(gaps)}" if gaps else ""
    if not readings:
        return 0.0, ("no buildup source of the build's: players take Stun Buildup only while Parrying, raising a Shield "
                     "or channelling one (KeywordPopups HeavyStunPlayer); 0" + gap), play
    share = max(readings)
    return share, (f"buildup on your bar {share:.0%} of the fight ({'; '.join(parts)}; the largest source taken, the "
                   f"lower reading){gap}"), play + f" Headline: {share:.0%} of the fight; without a source: 0."
