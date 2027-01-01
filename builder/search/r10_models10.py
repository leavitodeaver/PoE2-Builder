"""Models for 1.0 passive tree lines PoB can't read (R10 MODEL10; scratch/manager/r10/tree10read/MODELS.tsv, the
model-needed rows of CLAIMS.tsv that no other lane owns). Every line here is 1.0 text from GGG's 1.0.0 preview export
(data/ggg-tree/1.0.0-preview-73854d1, poe2-skilltree-export 73854d1; PoB tree "1_0"), so on the 0.5 tree nothing
matches and nothing changes. Labels: 1.0 PREVIEW (GGG 73854d1); recheck list scratch/manager/r10/recheck/MODEL10.md.

No flat rates (CLAUDE.md): each model reads the build's own sources; no source = 0 with a note.

Hooks (one line each, in shared code): conditions.break_amount_scale (CRIT_BREAK), preview.plunge / preview.buried
(blade_limit_bonus), assumptions' Heavy Drinker Guard (DRINKER_GUARD_10), assumptions.charm_slow_texts
(totem_slow_texts), preview.skills.skill_model (blade_presence_model, MODEL11). Ledger:
ledger/entries/tree10-models.yaml.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable

from builder.search.traced import Traced

PREVIEW = "1.0 PREVIEW (GGG 73854d1)"


def _num(value: Any) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


# --- crit-only Armour Break --------------------------------------------------------------------------------------------
# "Critical Hits Break 25% increased Armour" (4 nodes on the 1_0 tree; TREAD4 CLAIMS 439). The 0.5 line "Break N%
# increased Armour" (conditions.BREAK_INCREASED) raises the Armour every Break takes; this one only the Breaks of a
# Critical Hit. conditions.break_amount_scale applies one scale to the main skill's Breaks, so the crit-only increase
# enters it at the main skill's Critical Hit share (PoB's CritChance, the share of its hits that crit: MEDIUM, an average
# over hits). Its Freeze / Electrocute Breaks (conditions._armour_break_source's buildup form) aren't Critical Hits but
# share that one scale: an OVERCOUNT on those, labelled (small: a build breaking by Freeze rarely also crits for it).
# The other hitting groups' Breaks (break_amount_scale(lines, {}) gives none) take it at each one's own crit share in
# conditions.break_others (MECHR65, an UNDERCOUNT before).
CRIT_BREAK = re.compile(r"^Critical Hits Break (\d+(?:\.\d+)?)% (increased|reduced) Armour$", re.I)


def crit_break_increase(lines: Iterable[str], stats: dict, whose: str = "the main skill's") -> tuple[float, str]:
    """(the increase, in %, to add to the Break lines' increase; how) for CRIT_BREAK lines at the main skill's crit share
    (stats["CritChance"], PoB's); 0 without the line or without crits."""
    total = sum(_num(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in lines if (m := CRIT_BREAK.match((t or "").strip())))
    if not total:
        return 0.0, ""
    share = min(max(_num(stats.get("CritChance")) / 100, 0.0), 1.0)
    if share <= 0:
        return 0.0, (f"Critical Hits Break {total:+g}% Armour: {whose} hits don't crit (or aren't read here), so 0 "
                     f"({PREVIEW})")
    return total * share, (f"{total * share:+.1f}% increased from 'Critical Hits Break {total:+g}% Armour' x "
                           f"{whose} {share:.0%} crit chance (an average over its hits; its Freeze / Electrocute Breaks "
                           f"share it, an OVERCOUNT there; {PREVIEW})")


# --- Buried Blade Limit ------------------------------------------------------------------------------------------------
# "+3 to Buried Blade Limit" (1 node), "+1 to Buried Blade Limit" (2 small "Buried Blade Limit" nodes; TREAD4 CLAIMS 440).
# The limit is buried.BLADE_LIMIT 10 (poe2db Blade Plunge's Buried Blade block "Limit 10 active"; Rain of Steel's +10 on
# top) and Blade Plunge's own cap on the Blades a channel makes (plunge.LIMIT 10, the same "Limit 10 active": MEDIUM,
# read as one limit, the tree's wording "Buried Blade Limit" names no skill). Summed, added to both. A build with no
# Buried Blade maker gains nothing (no source: 0).
BLADE_LIMIT_LINE = re.compile(r"^\+(\d+) to Buried Blade Limit$", re.I)


def blade_limit_bonus(lines: Iterable[str]) -> int:
    """The build's summed '+N to Buried Blade Limit'."""
    return sum(int(m.group(1)) for t in lines if (m := BLADE_LIMIT_LINE.match((t or "").strip())))


def build_lines(build: Any) -> list[str]:
    """Every line of the build (bridge sourceLines, as the other preview models read them); [] without a build."""
    if build is None:
        return []
    try:
        return [e["text"] for e in build.call("sourceLines")["lines"]]
    except Exception:  # (a stand-in build in pure tests, or no bridge)
        return []


# --- Heavy Drinker (1.0 wording) ---------------------------------------------------------------------------------------
# 0.5: "... Guard for 4 seconds equal to 8% of the Life Recovery per Second they apply" (recovery.DRINKER_GUARD: 8% of
# the flask's recovery a second). 1.0 (TREAD4 CLAIMS 530): "... equal to 8% of the Life Recovery they apply": the whole
# recovery a use applies, not a second's (MEDIUM: "they apply" read as the flask use's total Life recovery,
# flasks.use_amount; whether recovery cut short by Full Life counts isn't said: the full amount, an upper reading).
DRINKER_GUARD_10 = re.compile(r"^Life Flasks applied to you grant Guard for (\d+(?:\.\d+)?) seconds equal to "
                              r"(\d+(?:\.\d+)?)% of the Life Recovery they apply$", re.I)


def drinker_amount(match: re.Match, total: float, length: float) -> tuple[float, str]:
    """(Guard a use, how) for a matched Heavy Drinker line (0.5 or 1.0 form): `total` the flask use's Life recovery,
    `length` its duration (s)."""
    pct = _num(match.group(2)) / 100
    if DRINKER_GUARD_10.match(match.string.strip()):
        return pct * total, (f"{match.group(2)}% of the {total:,.0f} Life a use applies (1.0 wording: the whole "
                             f"recovery, MEDIUM; {PREVIEW})")
    per_second = total / length if length > 0 else 0.0
    return pct * per_second, f"{match.group(2)}% of the Life recovery a second ({per_second:,.0f} over {length:.2g} s)"


# --- Slowing Potency while you have a Totem ----------------------------------------------------------------------------
# "50% reduced Slowing Potency of Debuffs on You while you have a Totem" (Warbringer-side notable with "Totems' Action
# Speed cannot be modified to below base value"; TREAD4 CLAIMS 552). Read as PoB reads every "while you have a Totem"
# line (Condition:HaveTotem, set when the main skill is a totem; the TREAD lanes' Shock / Chill / Ignite duration lines
# use the same): the plain "Slowing Potency of Debuffs on You" line (recovery.SLOW_POTENCY: the boss's Chill on you,
# Overencumbrance) when the main skill is a totem (PoB's TotemLife > 0, as conditions.totem_life_before_you), else the
# share a totem beside it is up (MISSING7 15: build.m7_side_totems). The first line (the totems' own action speed
# floor) is not read here (the totem's Slow at the boss: model-needed, MODELS.tsv).
TOTEM_SLOW_POTENCY = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Slowing Potency of Debuffs on You while you have "
                                r"a Totem$", re.I)


def totem_slow_texts(texts: list[str], have_totem: float) -> list[str]:
    """The build's lines with each TOTEM_SLOW_POTENCY line turned into the plain Slowing Potency line at `have_totem`
    (the share of the fight with a totem out: 1 for a totem main skill, else 0) of its value (dropped at 0)."""
    out = []
    for t in texts:
        if m := TOTEM_SLOW_POTENCY.match((t or "").strip()):
            if have_totem > 0:
                out.append(f"{_num(m.group(1)) * have_totem:g}% {m.group(2)} Slowing Potency of Debuffs on You")
            continue
        out.append(t)
    return out


def have_totem_share(build: Any) -> tuple[float, str]:
    """(share of the fight with a totem out, how): 1 when PoB's main skill is a totem (TotemLife > 0), else 0."""
    try:
        life = _num(build.call("stats", fields=["TotemLife"]).get("TotemLife"))
    except Exception:
        life = 0.0
    if life > 0:
        return 1.0, "the main skill is a totem (kept placed: PoB's 'while you have a Totem')"
    if side := getattr(build, "m7_side_totems", None):  # (MISSING7 15: a totem beside the main skill)
        return _num(side[0]), side[3]
    return 0.0, "the main skill isn't a totem and none beside it was read: 'while you have a Totem' 0"


# --- Impale 1.0 --------------------------------------------------------------------------------------------------------
# (CLAIMS 161, 176, 214, 348, 360, 486, 556: 13 nodes; MODELS.tsv "Impale 1.0") GGG's 1.0 tree lines, read beside the
# MECH76 / MECHBB1 Impale model (models.impale_model / impale_others / bridge DERIVED.impale and setImpale):
# - "N% Surpassing chance to extract an additional Impale": an Extracting hit takes 1 + N / 100 Impales on average (Surpassing:
#   whole hundreds certain, the rest a chance; KeywordPopups Surpassing, 1.0 PREVIEW), applied AFTER the 1.0 can't-extract cap
#   (bridge setImpale's LedgerImpaleExtractEach, read by DERIVED.impale and models.impale_parts alike). It moves DPS only
#   where Impales wait on the boss (the inflow above the Extractions: impale_others' strongest-first sum).
# - "You can apply +N Maximum Impales on targets": the limit, 20 under 1.0 (1.0.0 line 563; 60 before), on the stack count
#   below. The steady-state DPS sum doesn't read the limit (models.py's Impale note): it moves only the per-Impale lines.
# - Impales on the boss (the stack the per-Impale lines read): inflow above the Extractions: the limit (they never expire on
#   the boss); else inflow / Extractions (each waits ~1 / Extractions s for the next Extracting hit: Little's law, MEDIUM).
# - "N% increased Impale Magnitude per Impale you have extracted in the past 8 seconds, up to M%": N x Extractions a second
#   x 8, capped, as ImpaleEffect INC (a round behind for the other groups' fixed Impale sum, as the resolve's sources are).
# - "N% increased Magnitude of Poison you inflict per Impale on target": AilmentMagnitude INC (Poison) x the stack.
# - "N% increased Magnitude of Curses you inflict on targets per Impale on them up to M%": CurseEffect INC x the stack.
# Not read here: "20% reduced Life Regeneration Rate of targets per Impale Extracted" (no boss preset regenerates, R39-9:
# no-effect), the Necrotic Poison and Pinned Impale lines (their own uptimes: model-needed, MODELS.tsv).
IMPALE_SURPASS = re.compile(r"^(\d+(?:\.\d+)?)% Surpassing chance to extract an additional Impale$", re.I)
IMPALE_MAX = re.compile(r"^You can apply \+(\d+) Maximum Impales on targets$", re.I)
IMPALE_PER_EXTRACTED = re.compile(r"^(\d+(?:\.\d+)?)% increased Impale Magnitude per Impale you have extracted in the past "
                                  r"8 seconds, up to (\d+(?:\.\d+)?)%$", re.I)
POISON_PER_IMPALE = re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Poison you inflict per Impale on target$", re.I)
CURSE_PER_IMPALE = re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Curses you inflict on targets per Impale on them "
                              r"up to (\d+(?:\.\d+)?)%$", re.I)
IMPALE_EXTRA_FIELD = "LedgerImpaleExtraExtract"
# (MECHR1, the manager 16 Dec 05:08: Impale vs 1.0) PoB parses "... per Impale on Enemy" / "... for each Impale on Enemy"
# (ModParser 1571-1572) to the enemy's Multiplier:ImpaleStacks, which CalcPerform 3186-3191 fills with its own
# ImpaleStacksMax when nothing sets it: a flat 5 (CalcSetup 54, PoE1's base), in every fight, Impale or not: an
# OVERCOUNT for a build with fewer Impales on the boss (none at all: x5 from nothing). Our code set it nowhere (checked:
# grep ImpaleStacks over builder/ and engine/bridge.lua, 16 Dec). In 1.0 no line reaching a player is in that wording
# (checked: users of bleeding_effect_+%_per_impale_on_enemy and min/max_added_physical_damage_per_impaled_on_enemy in
# Mods / stat sets / PassiveSkills / BuffDefinitions, game 27404403: melee63 and mastery_channelling_6379 / 6380 (not on
# the 1.0 tree export), a monster's set and the buff champion_damage_against_impaled; no Mod row; 16 Dec): so latent,
# but an imported item could carry it. Where a line in PoB's wording is present, the multiplier is OVERRIDDEN with this
# model's Impales on the boss (impales_on_target: 0 with no Impale inflow).
POB_PER_IMPALE = re.compile(r"\b(?:per|for each) impale on enemy\b", re.I)
IMPALE_LIMIT_10, IMPALE_LIMIT_05, PAST_8S = 20.0, 60.0, 8.0


def _sum(pattern: re.Pattern, lines: Iterable[str]) -> float:
    return sum(_num(m.group(1)) for t in lines if (m := pattern.match((t or "").strip())))


def impale_extra_mods(lines: Iterable[str]) -> list[dict]:
    """The Surpassing extra-Extraction lines as the modifier bridge setImpale sums (LedgerImpaleExtractEach)."""
    from builder.search.models import raw_mod

    extra = _sum(IMPALE_SURPASS, lines)
    return [raw_mod(IMPALE_EXTRA_FIELD, "BASE", extra)] if extra > 0 else []


def impale_limit(lines: Iterable[str]) -> float:
    from builder import rules10

    return (IMPALE_LIMIT_10 if rules10.on() else IMPALE_LIMIT_05) + _sum(IMPALE_MAX, lines)


def impale_flow(main_row: dict | None, others: list) -> tuple[float, float]:
    """(Impales inflicted on the boss a second, Extractions a second) over the main skill and impale_others' sources,
    as impale_others counts them."""
    from builder.search import models

    inflow, capacity = 0.0, 0.0
    if main_row:
        m = models.impale_parts(main_row)
        inflow += m["hits"] * m["inflict"]
        capacity += m["hits"] * m["extract"]
    for _name, uses, row in others:
        o = models.impale_parts(row)
        speed = _num(row.get("speed"))
        hits = uses * (o["hits"] / speed if speed > 0 and o["hits"] > 0 else models.hit_fraction(row))
        if hits > 0:
            inflow += hits * o["inflict"]
            capacity += hits * o["extract"]
    return inflow, capacity


def impales_on_target(inflow: float, capacity: float, limit: float) -> float:
    """The average Impales on the boss (the note above)."""
    if inflow <= 0:
        return 0.0
    if capacity <= 0 or inflow >= capacity:
        return limit
    return min(limit, inflow / capacity)


def impale_stack_mods(lines: Iterable[str], inflow: float, capacity: float, held: float | None = None) -> tuple[list[dict], str]:
    """(mods, how) for the per-Impale and per-Extraction lines at the build's own Impale flow (the note above). `held`: the most a
    map monster holds on average before it dies (MISSING10 U162, missing10.impales_on_packs); None on a boss."""
    from builder.search.models import raw_mod

    lines = [(t or "").strip() for t in lines]
    limit = impale_limit(lines)
    stack = impales_on_target(inflow, capacity, limit)
    stack = stack if held is None else min(stack, held)
    pob = [raw_mod("Multiplier:ImpaleStacks", "OVERRIDE", stack, enemy=True)] if any(  # (MECHR1: POB_PER_IMPALE's note)
        POB_PER_IMPALE.search(t) for t in lines) else []
    if not any(p.match(t) for t in lines for p in (IMPALE_PER_EXTRACTED, POISON_PER_IMPALE, CURSE_PER_IMPALE)):
        return pob, (f"PoB's per-Impale-on-Enemy lines at {stack:.2f} Impales on the boss (not PoB's flat 5)" if pob
                     else "")
    extracted = min(inflow, capacity)
    mods, parts = list(pob), []
    for t in lines:
        if m := IMPALE_PER_EXTRACTED.match(t):
            v = min(_num(m.group(2)), _num(m.group(1)) * extracted * PAST_8S)
            if v > 0:
                mods.append(raw_mod("ImpaleEffect", "INC", v))
            parts.append(f"{v:g}% increased Impale Magnitude ({extracted:.2f} Extractions a second x 8 s x {m.group(1)}%, "
                         f"up to {m.group(2)}%)")
        elif m := POISON_PER_IMPALE.match(t):
            v = _num(m.group(1)) * stack
            if v > 0:
                mods.append(raw_mod("AilmentMagnitude", "INC", v, keywords=["Poison"]))
            parts.append(f"{v:.1f}% increased Poison Magnitude ({m.group(1)}% x {stack:.2f} Impales on the boss)")
        elif m := CURSE_PER_IMPALE.match(t):
            v = min(_num(m.group(2)), _num(m.group(1)) * stack)
            if v > 0:
                mods.append(raw_mod("CurseEffect", "INC", v))
            parts.append(f"{v:.1f}% increased Curse Magnitude ({m.group(1)}% x {stack:.2f} Impales on the boss, up to "
                         f"{m.group(2)}%)")
    how = (f"Impales on the boss {stack:.2f} ({inflow:.2f} inflicted a second, {capacity:.2f} Extractions a second, limit "
           f"{limit:g}: the limit while the inflow is at or above the Extractions, else inflow / Extractions; MEDIUM; "
           f"{PREVIEW}): " + "; ".join(parts))
    return mods, how


# (ITEMS12; the manager 13 Dec 05:11 (1): Penance's "You can apply +(10-15) Maximum Impales on targets") Graven Stakes
# (Penance's granted skill, 1.0 PoB data game 27335028 Skills/other.lua GravenStakesPlayer). Its Projectile set inflicts
# inflict_X_impales_on_hit_per_monster_power 1 (a Unique boss has 20 Power: 20 Impales a hit) and cannot_extract_impale;
# its Explosion set deals graven_stakes_explosion_hit_damage_+%_final_per_impale_on_attached_target 15 ("more" per Impale
# on the target the stake is in). Neither PoB (no SkillStatMap row for either stat) nor the tool read them (checked: grep of
# builder/, engine/, the overlay's SkillStatMap.lua and every branch head's diff from origin/main, 13 Dec), so the
# Explosion counted no Impales and Penance's limit moved nothing. Now: the Impales on the boss from impales_on_target over
# the build's flow (impale_flow) plus Graven Stakes' own 20 a use (its uses a second: the main skill's Speed, or its group's
# use rate), at the limit (impale_limit: 20 under 1.0 + the "+N Maximum Impales" lines), and the Explosion gets 15% more
# Hit damage per Impale, as Damage MORE (ModFlags Hit) on Graven Stakes' Explosion set ONLY, through the bridge's
# BridgeStatSet<label> tag (statSets [Explosion]). (ITEMS13: NOT by ModFlags Area: BOTH sets carry baseFlags area =
# true in the 1.0 PoB data, so ITEMS12's Area + Hit MORE also reached the Projectile set. Its probes' x7.5 / x13.2 for a
# x4 / x6.25 MORE are mostly the boss's Armour, not a double count: Penance's damage is all Physical, and a bigger hit
# loses a smaller share to Armour; an Armour of ~16.7x the raw hit gives x7.53 and x13.15 for x4 and x6.25, the probes'
# x7.53 and x13.18.) Both sets are one use (models.MULTI_SET_SKILLS). The first stake's ramp to the limit isn't read (a
# fight-start transient; MEDIUM).
GRAVEN_STAKES = "Graven Stakes"
GRAVEN_EXPLOSION = "Explosion"  # its stat set 2 label (1.0 PoB data, Skills/other.lua GravenStakesPlayer)
GRAVEN_PER_IMPALE = 15.0  # graven_stakes_explosion_hit_damage_+%_final_per_impale_on_attached_target
GRAVEN_IMPALES_A_HIT = 20.0  # inflict_X_impales_on_hit_per_monster_power 1 x a Unique's 20 Power (KeywordPopups Power)


def graven_stakes_mods(lines: Iterable[str], inflow: float, capacity: float, uses: float, extra: float = 0.0,
                       packs: bool = False) -> tuple[list[dict], str]:
    """(mods, how) for Graven Stakes' Explosion at the Impales on the boss (the note above); `uses` its uses a second, `extra` its
    extra Projectiles (MISSING10 U161: an Impale each), `packs` for a mapping request."""
    from builder.search.models import raw_mod

    if uses <= 0:
        return [], ""
    if packs:  # (MISSING10 U161, an OVERCOUNT: map monsters were read as holding a boss's Impales)
        return [], (f"Graven Stakes' Explosion on map packs: no bonus per Impale (it is {GRAVEN_PER_IMPALE:g}% more for each on the target "
                    "the stake is in, and a stake Pierces Normal and Magic monsters; a Rare it stays in isn't counted, LOW)")
    limit = impale_limit(lines)
    own = uses * (GRAVEN_IMPALES_A_HIT + max(extra, 0.0))
    stack = impales_on_target(inflow + own, capacity, limit)
    more = GRAVEN_PER_IMPALE * stack
    mods = [dict(raw_mod("Damage", "MORE", more, GRAVEN_STAKES, tag="GravenStakes", mod_flags=["Hit"]),
                 statSets=[GRAVEN_EXPLOSION])] if more > 0 else []
    added = _sum(IMPALE_MAX, [(t or "").strip() for t in lines])
    return mods, (f"Graven Stakes' Explosion: {GRAVEN_PER_IMPALE:g}% more per Impale on the boss x {stack:.1f} Impales "
                  f"(its stakes {own:.2f} Impales a second, {GRAVEN_IMPALES_A_HIT + max(extra, 0.0):g} a hit on a Unique, + the build's other {inflow:.2f}; "
                  f"{capacity:.2f} Extractions a second; limit {limit:g}"
                  + (f", {added:g} of it from 'Maximum Impales' lines" if added else "")
                  + f") = {more:.0f}% more (MEDIUM; PoB reads neither stat)")


# (ITEMS14; the manager 13 Dec 06:53 / 07:06 (2), RESEARCH112's answer (1), MEDIUM; an OVERCOUNT before) Load Graven
# Stakes can't Reload. Its stat set GravenStakesAmmoPlayer (game 27353744 GrantedEffectStatSets 1019) holds
# base_number_of_crossbow_bolts 5 and active_skill_cannot_manually_reload, and no bolt source of its own. Its text says
# "cannot be Reloaded manually", which alone would leave the Reload keyword's automatic path (on running out) and its
# passive path (after the skill is deactivated for its Reload time) open (KeywordPopups 1136). But every other holder of
# the stat reads it as no Reload at all (checked by RESEARCH112: every stat set holding it, GravenStakesAmmoPlayer,
# HailstormRoundsAmmo (player + 2 rogue exiles), SupportCombatReloadPlayer ("cannot Reload normally, instead loading bolts
# when you Dodge Roll"); the stat's own hidden description "Supported Crossbow Ammunition Skills cannot Reload"; poe2db's
# Load_Graven_Stakes page has the skill text only). So the headline takes it as never reloading. Its bolts come from
# Penance's "Inactive Ammunition Skills Overload a bolt every second" (OVERLOAD_LINE): while ANOTHER Ammunition skill is
# the one in use, it gains a bolt a second, up to 1.5x its bolts (KeywordPopups 314 Overload). Each bolt lasts
# k = 1 / (1 - the chance not to consume Ammunition) shots. A cycle of T s on the other skill (T <= 7.5 s with 5 bolts:
# no bolt is wasted) gives T bolts, fired in kT / F s at PoB's firing rate F. So Graven Stakes fires kF / (F + k) shots a
# second whatever T is, and is in use F' = k / (F + k) of the fight. The factor on the main skill is that rate over PoB's
# Speed (which assumes normal reloads). This is the play that feeds it, with the build's own second Ammunition skill (a
# side group, not triggered, typed CrossbowAmmoSkill / CrossbowSkill). With no second Ammunition skill nothing makes it
# inactive and nothing refills it, so the rate is 0 past the first clip (CLAUDE.md: no source means 0, with a note). The
# other skill's damage in its share of the fight isn't added to the headline (an UNDERCOUNT, said in the note). The
# rows: PoB's reading (normal reloads, x1) and the passive-reload reading (UNVERIFIED: the refill then also gets a full
# clip each time the skill has been inactive for its Reload time). The line's Overload on another main Ammunition skill:
# missing13.overload_factor (MISSING13, U240).
OVERLOAD_LINE = re.compile(r"^Inactive Ammunition Skills Overload a bolt every (?:second|(\d+(?:\.\d+)?) seconds)$", re.I)
GRAVEN_BOLTS = 5.0  # base_number_of_crossbow_bolts on GravenStakesAmmoPlayer
OVERLOAD_CAP = 1.5  # KeywordPopups Overload: "up to 1.5 times their maximum number of bolts"


def overload_interval(lines: Iterable[str]) -> float:
    """Seconds between Overloaded bolts from the build's lines (OVERLOAD_LINE; the shortest), 0 without one."""
    found = [float(m.group(1) or 1.0) for t in lines if (m := OVERLOAD_LINE.match((t or "").strip()))]
    return min(found) if found else 0.0


def graven_stakes_rate(firing: float, free: float, interval: float, second: bool) -> tuple[float, str]:
    """(Graven Stakes' shots a second, how) with no Reload (the note above). `firing`: PoB's firing rate; `free`: the chance
    not to consume Ammunition (%); `interval`: Penance's seconds a bolt (0: none); `second`: the build has another
    Ammunition skill to use while it refills."""
    if firing <= 0:
        return 0.0, "no firing rate read from PoB"
    if free >= 100:
        return firing, f"every shot consumes no Ammunition, so the stakes never run out: {firing:.2f} shots/s"
    if interval <= 0:
        return 0.0, "no line refills its bolts (it can't Reload): its first clip only"
    if not second:
        return 0.0, ("no other Ammunition skill to use while it refills: Penance's Overload refills only an INACTIVE "
                     "Ammunition skill, so past its first clip it fires nothing")
    k = 1.0 / (1.0 - free / 100.0)
    gain = 1.0 / interval
    rate = k * gain * firing / (firing + k * gain)
    return rate, (f"a bolt each {interval:g} s while another Ammunition skill is in use (up to "
                  f"{OVERLOAD_CAP * GRAVEN_BOLTS:g}), {k:.2f} shots a bolt ({free:g}% chance not to consume Ammunition), "
                  f"fired at PoB's {firing:.2f}/s: {rate:.2f} shots/s, in use {rate / firing:.0%} of the fight")


# --- Bloodwell (Cradle of Blood) ---------------------------------------------------------------------------------------
# (ITEMS14; RESEARCH112 13 Dec ~08:05, the manager 07:51 "then Cradle of Blood") Cradle of Blood (1.0 unique Anemic Flask):
# "Gains (2-5) Charges when you use a skill per 1% of maximum Life in that Skill's Upfront Cost", "(200-400)% increased
# maximum Charges", "Requires no charge to use", "Consumes all charges when used to grant Bloodwell for (8-12) seconds"
# (1.0 PoB data ModItemExclusive 39-40). Bloodwell (KeywordPopups, game 27353744): "Gain 1% of Damage as Extra Physical
# damage per 10 Flask charges consumed to grant it" (Misc BloodwellMagnitudePerChargesMultiplier 0.1). PoB reads only the
# maximum Charges (FlaskCharges INC); the rest: here.
# - Charges a second r: each skill use with an upfront Life cost gains g x floor(100 x cost / maximum Life) charges
#   (whole 1%s: the lower reading, UNVERIFIED), at the build's own uses: the main skill's (PoB's LifePerSecondCost /
#   LifeCost) and each other group's at its press rate (useRates lifeCost). No Life cost: 0 (CLAUDE.md: no flat rate).
# - The play: drink it as each Bloodwell ends (every D s; it needs no charges), so each drink consumes r x D charges, up to
#   the flask's maximum C, for a Bloodwell held all fight at min(rD, C) / 10 % (waiting to fill it gives the same average
#   where rD < C: C / 10 for D s every C / r s). As DamageGainAsPhysical BASE (PoB's "Gain N% of Damage as Extra
#   Physical Damage", ModCache). Not read: "increased Flask Charges gained" on these charges (UNVERIFIED whether it
#   applies: the lower reading); the first fill's ramp (MEDIUM).
LIFE_COST_CHARGES = re.compile(r"^Gains (\d+(?:\.\d+)?) Charges? when you use a skill per 1% of maximum Life in that "
                               r"Skill's Upfront Cost$", re.I)
BLOODWELL_LINE = re.compile(r"^Consumes all charges when used to grant Bloodwell for (\d+(?:\.\d+)?) seconds$", re.I)
BLOODWELL_PER_CHARGE = 0.1  # % of Damage as Extra Physical per charge consumed (Misc BloodwellMagnitudePerChargesMultiplier)


def bloodwell_gain(per_pct: float, uses: list[tuple[str, float, float]], life: float, cap: float,
                   duration: float, every: float = 0.0) -> tuple[float, str]:
    """(% of Damage as Extra Physical held, how) for Cradle of Blood (the note above). `uses`: (skill, uses a second, its
    upfront Life cost a use); `cap`: the flask's maximum charges; `duration`: Bloodwell's seconds; `every` (U452): seconds between two
    drinks where it is drunk more often than that (0: as each Bloodwell ends)."""
    if life <= 0 or duration <= 0 or per_pct <= 0:
        return 0.0, "no maximum Life or Bloodwell duration read"
    rate, parts = 0.0, []
    for name, per_second, cost in uses:
        steps = math.floor(100.0 * cost / life + 1e-9)
        got = per_second * per_pct * steps
        if got > 0:
            rate += got
            parts.append(f"{name} {per_second:.2f}/s x {cost:,.0f} Life ({steps:g}% of {life:,.0f}) x {per_pct:g}")
    if rate <= 0:
        return 0.0, "no skill of the build has an upfront Life cost of 1% of maximum Life or more: no charges, no Bloodwell"
    if cap <= 0:  # (AUDIT92 A67-289: no maximum charges read, nothing known to hold them: the lower reading, 0)
        return 0.0, f"{rate:.2f} charges a second, but the flask's maximum charges weren't read: 0 (the lower reading)"
    often = 0 < every < duration
    held = min(rate * (every if often else duration), cap)
    pct = held * BLOODWELL_PER_CHARGE
    return pct, (f"{rate:.2f} charges a second ({'; '.join(parts)}); "
                 + (f"drunk every {every:g} s, the newest Bloodwell counted: " if often else f"drunk as each {duration:g} s Bloodwell ends: ")
                 + f"{held:.0f} charges a drink (maximum {cap:.0f}) = {pct:.1f}% of Damage as Extra Physical all fight")


# --- Power Charge Remnants (Powertread) ---------------------------------------------------------------------------------
# (ITEMS13; the manager 13 Dec 05:11 / 05:20 (2), ITEMS12's design, ITEMS8's both-sides rule) Powertread's 1.0 line "20%
# chance when you spawn a Remnant for it to be a Power Charge Remnant instead" (1.0 PoB data ModItemExclusive
# UniquePowerChargeRemnantChance1, group RemnantBecomesPowerChargeRemnant; the 1.0 patch notes "Now grants 20% chance for
# Remnants to be Power Charge remnants instead"). PoB has no parse for it (no ModCache / ModParser entry: checked 13 Dec,
# grep of the 1.0 overlay's Data and the vendor PoB src), and the tool read nothing.
# - GAIN: one Power Charge per Power Charge Remnant collected (as Lingering Illusion's Remnants, which "grant you a Power
#   Charge on pickup"): the share x every Remnant the build collects a second (Assumptions.power_remnants: remnant_supply
#   over its sources, Lingering Illusion's own left out: they are Power Charge Remnants already, x remnant_multiplier),
#   read by the charge model a round behind (conditions: build.power_remnants).
# - LOSS ("instead"): each TYPE-specific Remnant effect at (1 - the share): Infusion Remnants (infusion_supply), Life /
#   Mana Remnants' own recovery (recovery.remnant_income, and their heal on allies), Sanguine Revelry's Rage, Into the
#   Breach's Flames, Wildwood's Blooms, Remnants of Kalguur's Ward. "When you collect a Remnant" lines (any Remnant: the
#   pickup lines, Khatal's Rejuvenation, Transmutation Explosion's) keep 100%: a Power Charge Remnant is still a Remnant
#   (KeywordPopups Remnant: "Walking over a Remnant collects it").
# Grim Feast's Grim Remnants (their stored Life's forced revives) at (1 - the share) too (ITEMS14, AUDIT92 A67-252:
# models.minion_alive_model). Not cut (an OVERCOUNT, labelled): Verisium / Runic Extraction Infusions (whether "you
# spawn" covers a Remnant an add leaves: UNVERIFIED). MEDIUM.
POWER_REMNANT = re.compile(r"^(\d+(?:\.\d+)?)% chance when you spawn a Remnant for it to be a Power Charge Remnant "
                           r"instead$", re.I)


def power_remnant_share(lines: Iterable[str]) -> float:
    """The chance each Remnant the build spawns is a Power Charge Remnant instead (POWER_REMNANT's note), at most 1."""
    return min(1.0, _sum(POWER_REMNANT, [(t or "").strip() for t in lines]) / 100.0)


def typed_remnant_keep(lines: Iterable[str]) -> tuple[float, str]:
    """(the share of a type-specific Remnant effect kept, how): 1 - power_remnant_share; (1.0, "") without the line."""
    share = power_remnant_share(lines)
    if share <= 0:
        return 1.0, ""
    return 1.0 - share, f"x{1 - share:.2f}: {share:.0%} of your Remnants are Power Charge Remnants instead (Powertread)"


# --- Power Leylines (Powertread's granted skill) -----------------------------------------------------------------------
# (ITEMS13; the manager 13 Dec 05:51: THE USER's Leylines ruling (15 Nov, conditions.LEYLINE_UPTIME: "assume you're
# trying to stand in them if you take the ability, so 75%", with inside / outside rows) extended to Power Leylines)
# PowerLeylinesPlayer (1.0 PoB data, Skills/other.lua): "While active, the earth offers its lifeforce to you, revealing
# areas of latent Power. Standing over the area for the full duration causes the energy to dissipate and grants you a Power
# Charge"; skill_leylines_lifetime_ms ("Power Leylines dissipate after standing over them for {0} seconds": 1000 at gem
# level 1, 900 at 9, 700 at 20), skill_leylines_respawn_time_ms 6000 ("reappear {0} seconds after dissipating"). PoB reads
# none of it (no SkillStatMap row; checked 13 Dec), nor did the tool (only coverage.py's ExtraSkill row).
# Rate: a leyline you stand by gives one Power Charge per (lifetime + respawn), for the 75% of the fight you're at it:
# 0.75 / (L + R) (MEDIUM-LOW: the lower reading, one leyline at hand; where they appear is the game's). Row, the upper
# reading (a fresh leyline always at hand, 75% of the fight on one): 0.75 / L. Row, never standing on one: 0.
POWER_LEYLINES = "Power Leylines"
POWER_LEYLINE_TEXT = "standing over the area for the full duration causes the energy to dissipate and grants you a power charge"
POWER_LEYLINE_LIFE_STAT, POWER_LEYLINE_RESPAWN_STAT = "skill_leylines_lifetime_ms", "skill_leylines_respawn_time_ms"
POWER_LEYLINE_LIFE, POWER_LEYLINE_RESPAWN = 0.9, 6.0  # (gem level 9, Powertread's; used when the level stats are missing)


def power_leyline_rate(level_stats: dict | None, standing: float) -> tuple[float, str]:
    """(Power Charges a second, how) from Power Leylines at its level's stats, `standing` the share of the fight at a
    leyline (conditions.LEYLINE_UPTIME, THE USER's ruling)."""
    level = level_stats or {}
    life = _num(level.get(POWER_LEYLINE_LIFE_STAT)) / 1000 or POWER_LEYLINE_LIFE
    respawn = _num(level.get(POWER_LEYLINE_RESPAWN_STAT)) / 1000 or POWER_LEYLINE_RESPAWN
    rate = standing / (life + respawn)
    return rate, (f"Power Leylines: one Power Charge each {life:g} s stood on a leyline, which reappears {respawn:g} s "
                  f"later: {standing:.0%} of the fight at one (THE USER's Leylines ruling, 75%) / {life + respawn:g} s = "
                  f"{rate:.3f}/s (MEDIUM-LOW: one leyline at hand). Rows: a fresh leyline always at hand "
                  f"{standing / life:.3f}/s; never standing on one: 0")


# --- Mana Flask removals ------------------------------------------------------------------------------------------------
# "Remove Ignite on you when you use a Mana Flask" (2 nodes), "Remove Shock on you when you use a Mana Flask" (1; TREAD3
# CLAIMS 323, TREAD4 542): each Mana Flask use ends the boss's Ignite / Shock on you, at the build's own Mana Flask uses
# a second (passive_models.flask_uses, the one flask-use reader the TREAD lanes' flask lines use too), into
# boss_hits.boss_ailments_on_you's removals (removed_length: uses evenly spaced, the lower reading; as Extinguishing
# Exhalation's Warcry removal, MECHC53). No Mana Flask: 0, said. Not read here: Ignite / Chill / Curse (see below),
# "Remove Poison on you when you use a Life Flask" (no pinnacle boss Poisons you: research #60 / #67, boss_hits'
# Command-removal note).
# (MODEL11) Ignite is NOT read here: MECHD34 ecca9a18f (mechd-t177, TRAIN177) reads "Remove Ignite on you when you use
# a Mana Flask" in assumptions.ignite_removals (boss_hits.REMOVE_IGNITE_ON_MANA_FLASK, Assumptions.mana_flask_uses);
# reading it here too counted each Mana Flask use twice once both land (an OVERCOUNT of the removal). Chill is also
# MECHD34's (b2ad68444, boss_hits.REMOVE_CHILL_ON_MANA_FLASK); the Curse line is models-ramp17's (Soul Mantle).
MANA_FLASK_REMOVES = re.compile(r"^Remove (Shock) on you when you use a Mana Flask$", re.I)


def flask_removals(removals: dict, lines: Iterable[str], flask_rates) -> dict:
    """`removals` ({ailment: (events a second, how)}) with the Mana Flask removal lines added at the build's Mana Flask
    uses (`flask_rates`: a callable giving passive_models.flask_uses' {"Life" / "Mana": (uses, how)}, read only when a
    line is there)."""
    kinds = {m.group(1).capitalize() for t in lines if (m := MANA_FLASK_REMOVES.match((t or "").strip()))}
    if not kinds or flask_rates is None:
        return removals
    try:
        uses, how = (flask_rates() or {}).get("Mana", (0.0, "no Mana Flask equipped"))
    except Exception as error:  # (a stand-in build without flasks)
        uses, how = 0.0, f"the Mana Flask's uses not read ({type(error).__name__})"
    out = dict(removals)
    for kind in sorted(kinds):
        rate, before = out.get(kind, (0.0, ""))
        mine = f"your next Mana Flask use ({_num(uses):.3f} a second: {how}; {PREVIEW})"
        out[kind] = (rate + max(_num(uses), 0.0), f"{before} or {mine}" if before else mine)
    return out


# --- Buried Blades in your Presence ------------------------------------------------------------------------------------
# GGG's 1.0 export (73854d1; checked: every node line holding "Buried Blade"): "12% increased Damage while a Buried Blade
# is in your Presence" (6 nodes), "35% increased Damage while at least 5 Buried Blades are in your Presence" (1), "35%
# increased Lightning Damage while at least 5 ..." (1), "2% increased Rage effect per Buried Blade in your Presence" (1),
# "2% increased Magnitude of Shock you inflict per Buried Blade in your Presence" (1) (TREAD2 CLAIMS 159 / 207 / 217,
# TREAD3 351, TREAD4 485). The Blades come from builder/preview/buried.blade_supply, the build's own makers (Earthrend,
# Rain of Steel, Blade Plunge) at their own use rates, within the build's Presence (PoB's PresenceRadius, metres x 10)
# with you taken to stand at the boss (buried.py's LOW reading); its `alive` is the average count, capped at the Buried
# Blade Limit (the tree's +N included). No maker in the build: 0, said.
# - "while a / at least N": the share of the fight with N or more Blades, the count read as Poisson around `alive`
#   (MEDIUM-LOW: Blade Plunge's Blades ramp up through a channel and all go at its release, a sawtooth, not random; at a
#   mean well above N both readings give ~1, near N they differ), 0 when N is above the limit. The line's value x that
#   share, as the plain PoB line (an average over the fight: increased Damage is linear in it).
# - "per Buried Blade": the value x `alive` (the average count, already capped at the limit).
# "Gain 1 Rage on Melee Hit while a Buried Blade is in your Presence" (3 nodes) is read further down, not by these two
# patterns: RAGE_WHILE_BLADE / rage_while_blade (MODEL11 771f4cfd3), called from conditions' Rage reader, scales the
# plain Rage gain by the same Blade presence share BLADES_WHILE uses.
BLADES_WHILE = re.compile(r"^(\d+(?:\.\d+)?)% increased (Damage|Lightning Damage) while (?:a|at least (\d+)) Buried Blades? "
                          r"(?:is|are) in your Presence$", re.I)
BLADES_PER = re.compile(r"^(\d+(?:\.\d+)?)% increased (Rage effect|Magnitude of Shock you inflict) per Buried Blade in your "
                        r"Presence$", re.I)
BLADE_TEXT = {"damage": "1% increased Damage", "lightning damage": "1% increased Lightning Damage",
              "rage effect": "1% increased Rage effect",
              "magnitude of shock you inflict": "1% increased Magnitude of Shock you inflict"}


def at_least_share(mean: float, count: int, limit: float) -> float:
    """The share of the fight with `count` or more Blades: P(N >= count), N Poisson around `mean` (the note above);
    0 when `count` is above the limit or nothing is alive."""
    import math

    if mean <= 0 or count > limit:
        return 0.0
    below = sum(math.exp(-mean) * mean ** k / math.factorial(k) for k in range(max(count, 0)))
    return min(max(1.0 - below, 0.0), 1.0)


def blade_presence_model(build: Any, main: Any, stats: dict, lines: list[str] | None = None
                         ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, 0.0) for the 'Buried Blades in your Presence' lines at the build's own Blades (the note above)."""
    from builder.search.models import line

    lines = [(t or "").strip() for t in (build_lines(build) if lines is None else lines)]
    found = [(m, "while") for t in lines if (m := BLADES_WHILE.match(t))] + \
            [(m, "per") for t in lines if (m := BLADES_PER.match(t))]
    if not found:
        return [], [], 0.0
    from builder.preview import ASTERISK, buried

    presence = _num(stats.get("PresenceRadius"))
    if presence <= 0 and build is not None:
        try:
            presence = _num(build.call("stats", fields=["PresenceRadius"]).get("PresenceRadius"))
        except Exception:
            presence = 0.0
    reach = presence / 10 if presence > 0 else buried.NEAR_YOU
    supply = buried.blade_supply(build, main, stats, reach=reach)
    alive = supply.alive
    totals: dict[tuple[str, str, int], float] = {}
    for m, kind in found:
        what = m.group(2).lower()
        count = int(m.group(3) or 1) if kind == "while" else 0
        totals[(kind, what, count)] = totals.get((kind, what, count), 0.0) + _num(m.group(1))
    mods, notes = [], []
    source = (f"the build's Buried Blades within its {reach:g} m Presence ({'PoB' if presence > 0 else 'no PresenceRadius'}"
              f"; you taken to stand at the boss, LOW): {supply.how()}; {alive:.2f} alive on average, Limit "
              f"{supply.limit:g}")
    for (kind, what, count), value in totals.items():
        text = BLADE_TEXT[what]
        if kind == "while":
            share = at_least_share(alive, count, supply.limit)
            scale = value * share
            label = (f"{value:g}% increased {m_title(what)} while "
                     + ("a Buried Blade is" if count <= 1 else f"at least {count} Buried Blades are") + " in your Presence")
            basis = (f"{source}; {count} or more on {share:.0%} of the fight (the count read as Poisson around the "
                     f"average, MEDIUM-LOW: Blade Plunge's are a sawtooth through its channel)")
            value_txt = f"{scale:.2f}% on average ({share:.0%} of the fight)"
        else:
            scale = value * alive
            label = f"{value:g}% increased {m_title(what)} per Buried Blade in your Presence"
            basis = f"{source}; {value:g}% x {alive:.2f} Blades"
            value_txt = f"{scale:.2f}%"
        if scale > 0:
            mods.append(line(text, scale))
        notes.append({"label": label + ASTERISK, "value": value_txt, "confidence": "LOW",
                      "basis": f"{basis}; {PREVIEW}{ASTERISK}",
                      "play": (f"Keep Buried Blades around you while you fight: without them 0, with them "
                               f"{value:g}%{' each' if kind == 'per' else ''}{ASTERISK}")})
    return mods, notes, 0.0


def m_title(what: str) -> str:
    return {"damage": "Damage", "lightning damage": "Lightning Damage", "rage effect": "Rage effect",
            "magnitude of shock you inflict": "Magnitude of Shock you inflict"}[what]


# --- Flask recovery shares (MODEL11) -----------------------------------------------------------------------------------
# "10% of Life Recovery from Flasks also applies to Mana" (TREAD3 CLAIMS 357), "30% of Mana Recovery from Flasks also
# applies to Life" (TREAD4 CLAIMS 493): the cov66 / MECHC79 Azmeri Brew reader (Assumptions.cross_flask_income: the
# source flask's own recovery a second, flasks.recovery_per_second own=True, at its own charges and dips) at N% of it,
# into the other pool's OnEventRecovery. Two lines of one direction add. No flask of the source pool: 0, said there.
CROSS_SHARE = re.compile(r"^(\d+(?:\.\d+)?)% of (Life|Mana) Recovery from Flasks also applies to (Life|Mana)$", re.I)


def cross_flask_shares(lines: Iterable[str]) -> dict[tuple[str, str], float]:
    """{(source pool, other pool): the summed share (0..)} of the CROSS_SHARE lines."""
    out: dict[tuple[str, str], float] = {}
    for t in lines:
        if (m := CROSS_SHARE.match((t or "").strip())) and m.group(2).lower() != m.group(3).lower():
            key = (m.group(2).capitalize(), m.group(3).capitalize())
            out[key] = out.get(key, 0.0) + _num(m.group(1)) / 100
    return out


# "Increases and Reductions to Mana Regeneration Rate also / apply to amount of Mana Recovered by Flasks" (TREAD4 CLAIMS
# 528; two lines in GGG's export and PoB's tree: the first half is PoB's leftover nil parse, ModCache, TREAD4 459ccb694
# kept Waveshaper's entry off it): the build's increased Mana Regeneration Rate (PoB's ManaRegenInc, the INC sum its
# regen uses) added to the Mana flask's recovery increase (flasks.Charges.mana_recovery_inc: recovery_per_second and
# use_amount read it). A Mana flask PoB already counts whole (flasks.pob_counts_whole) doesn't see it: an UNDERCOUNT there.
MANA_REGEN_FLASK = re.compile(r"^(?:Increases and Reductions to Mana Regeneration Rate also )?apply to amount of Mana "
                              r"Recovered by Flasks$", re.I)


def mana_regen_flask_inc(build: Any, lines: Iterable[str]) -> tuple[float, str]:
    """(the increase, in %, to add to the Mana flask's recovery, how); (0, "") without the line."""
    if not any(MANA_REGEN_FLASK.match((t or "").strip()) for t in lines):
        return 0.0, ""
    try:
        inc = _num(build.call("stats", fields=["ManaRegenInc"]).get("ManaRegenInc"))
    except Exception:
        inc = 0.0
    return inc, f"{inc:+g}% from the build's Mana Regeneration Rate increases ({PREVIEW})"


# "Gain 1 Rage on Melee Hit while a Buried Blade is in your Presence" (3 nodes, GGG's export 73854d1; in no CLAIMS.tsv
# row, a TREAD gap told to TREADM1). conditions._rage_gain read it as the plain "Gain 1 Rage on Melee Hit" (RAGE_SOURCE
# took the "while ..." clause as part of the event): every melee build with the nodes gained the Rage with no Blade at
# all, an OVERCOUNT (checked on model10 86081dea7: 2.00 gains a second for 2 hits a second, with or without Blades). Now
# the plain line's gain x the share of the fight with at least one Blade in the build's Presence (blade_presence_share,
# the same reading as blade_presence_model; stats["_blade_presence"], set by the resolver; unset: 0, said).
RAGE_WHILE_BLADE = re.compile(r"^(Gain \d+ Rage on .+?) while a Buried Blade is in your Presence$", re.I)
BLADE_PRESENCE_KEY = "_blade_presence"


def presence_reach(build: Any, stats: dict) -> tuple[float, bool]:
    """(the Presence radius in metres, whether PoB gave it); buried.NEAR_YOU (2 m) without it."""
    from builder.preview import buried

    presence = _num(stats.get("PresenceRadius"))
    if presence <= 0 and build is not None:
        try:
            presence = _num(build.call("stats", fields=["PresenceRadius"]).get("PresenceRadius"))
        except Exception:
            presence = 0.0
    return (presence / 10, True) if presence > 0 else (buried.NEAR_YOU, False)


def blade_presence_share(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """(the share of the fight with at least one of the build's Buried Blades in its Presence, how)."""
    from builder.preview import buried

    reach, _ = presence_reach(build, stats)
    supply = buried.blade_supply(build, main, stats, reach=reach)
    share = at_least_share(supply.alive, 1, supply.limit)
    return share, (f"{supply.alive:.2f} Buried Blades alive on average within your {reach:g} m Presence ({supply.how()}): "
                   f"one or more on {share:.0%} of the fight (Poisson, MEDIUM-LOW; you at the boss, LOW; {PREVIEW})")


def rage_while_blade(text: str, stats: dict, plain_gain) -> tuple[float, float, str] | None:
    """For a RAGE_WHILE_BLADE line: `plain_gain(the plain line)` x the Blade presence share; None for any other line."""
    m = RAGE_WHILE_BLADE.match((text or "").strip())
    if not m:
        return None
    got = plain_gain(m.group(1))
    if got is None:
        return 0.0, 0.0, "not a Rage gain this reader reads: 0"
    share, how = stats.get(BLADE_PRESENCE_KEY) or (0.0, "the build's Buried Blades weren't read: 0")
    return got[0] * share, got[1] * share, f"{got[2]}, x {share:.0%} with a Buried Blade in your Presence ({how})"


# "30% chance to gain a random Elemental Infusion when you use a Mana Flask" (1 node, TREAD3 CLAIMS 332): the chance x
# the build's own Mana Flask uses a second (passive_models.flask_uses, the one flask-use reader), each a Fire, Cold or
# Lightning Infusion at random (a third each, the average), into assumptions.infusion_supply as a self-driven source (no
# boss needed: supply["_self"]), with the build's "additional Infusion" chance on it as on every Infusion gained. Not a
# Remnant: the additional-Remnant lines don't apply. No Mana Flask: 0, said.
MANA_FLASK_INFUSION = re.compile(r"^(\d+(?:\.\d+)?)% chance to gain a random Elemental Infusion when you use a Mana Flask$",
                                 re.I)


def mana_flask_infusions(build: Any, lines: Iterable[str]) -> tuple[float, str]:
    """(random Elemental Infusions gained a second, how) from MANA_FLASK_INFUSION lines; (0, "") without one."""
    chance = min(_sum(MANA_FLASK_INFUSION, lines), 100.0) / 100
    if chance <= 0:
        return 0.0, ""
    from builder.search import passive_models

    try:
        uses, how = passive_models.flask_uses(build).get("Mana", (0.0, "no Mana Flask equipped"))
    except Exception as error:  # (a stand-in build without flasks)
        uses, how = 0.0, f"the Mana Flask's uses not read ({type(error).__name__})"
    rate = chance * max(_num(uses), 0.0)
    return rate, (f"{chance:.0%} x {_num(uses):.3f} Mana Flask uses a second ({how}): {rate:.3f} random Elemental "
                  f"Infusions a second, a third each element ({PREVIEW})")


# "Impales inflicted on targets Pinned by you have 50% increased Magnitude" (1 node, TREAD2 CLAIMS 255): an Impale's
# magnitude is set when it's inflicted, so the share of the build's Impales inflicted on a Pinned boss is read as the
# share of the fight the boss is Pinned (the resolver's Pinned box, build.enemy_shares["Pinned"], a round behind, as
# models.saitha_ignite_mods reads it; MEDIUM: Impales spread evenly over the fight), as ImpaleEffect INC x that share.
# No Pin: 0, said.
IMPALE_PINNED = re.compile(r"^Impales inflicted on targets Pinned by you have (\d+(?:\.\d+)?)% increased Magnitude$", re.I)


def impale_pinned_mods(lines: Iterable[str], build: Any) -> tuple[list[dict], str]:
    """(mods, how) for IMPALE_PINNED lines at the boss's Pinned share; ([], "") without the line."""
    from builder.search.models import raw_mod

    value = _sum(IMPALE_PINNED, lines)
    if value <= 0:
        return [], ""
    share = min(max(_num((getattr(build, "enemy_shares", None) or {}).get("Pinned")), 0.0), 1.0)
    how = (f"{value * share:.1f}% increased Impale Magnitude ({value:g}% on Pinned targets x the boss Pinned {share:.0%} "
           f"of the fight" + ("" if share > 0 else ": no Pin, 0") + f"; MEDIUM; {PREVIEW})")
    return ([raw_mod("ImpaleEffect", "INC", value * share)] if share > 0 else []), how


# "Gain 3 Rage when you summon a Totem" (1 node, TREAD3 CLAIMS 383): conditions._rage_gain matched it but read its event
# as unmodelled: 0, an UNDERCOUNT. Now: the amount x the build's totem placements a second (build.totem_placements,
# {summoner: placements a second} from Assumptions' totem block, MECHBB5: the totems the build keeps up, re-placed as they
# expire; a round behind), set by the resolver as stats["_totem_summons"]. Only a totem main skill sets placements: a
# totem pressed beside another main isn't read (0, an UNDERCOUNT, said). Not a Rage regen: each summon is a gain event.
TOTEM_SUMMON_RAGE = re.compile(r"^Gain (\d+(?:\.\d+)?) Rage when you summon a Totem$", re.I)
TOTEM_SUMMONS_KEY = "_totem_summons"


def totem_summons(build: Any) -> tuple[float, str]:
    """(totems summoned a second, how) from build.totem_placements; (0, why) without it."""
    placed = getattr(build, "totem_placements", None) or {}
    rate = sum(max(_num(v), 0.0) for v in placed.values())
    if rate <= 0:
        return 0.0, ("no totem placements read (the main skill isn't a totem, or the assumptions' first round): 0; a "
                     "totem pressed beside another main isn't read, an UNDERCOUNT")
    return rate, (", ".join(f"{name} {_num(v):.3f}/s" for name, v in placed.items())
                  + " placements (the totems kept up, re-placed as they expire; a round behind)")


def rage_on_totem_summon(text: str, stats: dict) -> tuple[float, float, str] | None:
    """For a TOTEM_SUMMON_RAGE line: (Rage a second, gains a second, how) at stats["_totem_summons"]; else None."""
    m = TOTEM_SUMMON_RAGE.match((text or "").strip())
    if not m:
        return None
    rate, how = stats.get(TOTEM_SUMMONS_KEY) or (0.0, "the build's totem summons weren't read: 0")
    amount = _num(m.group(1))
    return amount * rate, rate, f"{amount:g} Rage a totem summoned, {rate:.3f}/s ({how}; {PREVIEW})"


# "5% increased Magnitude of Bleeding for each time you have Hit an Enemy Recently, up to 50%" (1 node, TREAD2 CLAIMS 213;
# no PoB parse, no reader before: 0, an UNDERCOUNT): the main skill's hits in the past 4 s (KeywordPopups Recently) at
# its share of the fight (models.at_main_share; models.hits_per_second: a no-hit skill 0) x N%, up to the cap, as
# AilmentMagnitude INC (Bleeding; PoB's "Magnitude of Bleeding" form). (MECHR64, an UNDERCOUNT) "you have Hit" is every
# skill's: the build's other skills' hits too, by the Glory readers' rows (conditions.glory_rows, a round behind).
BLEED_PER_HIT = re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Bleeding for each time you have Hit an Enemy "
                           r"Recently, up to (\d+(?:\.\d+)?)%$", re.I)
RECENT_S = 4.0


def bleed_per_hit_model(build: Any, main: Any, stats: dict, lines: list[str] | None = None
                        ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, 0.0) for BLEED_PER_HIT lines at the main skill's own hits in the past 4 s."""
    from builder.search import models

    lines = [(t or "").strip() for t in (build_lines(build) if lines is None else lines)]
    found = [m for t in lines if (m := BLEED_PER_HIT.match(t))]
    if not found:
        return [], [], 0.0
    from builder.search import conditions

    side = [(r["name"], _num(r.get("hits"))) for r in conditions.glory_rows(build, main)] if build is not None else []
    hits = (models.hits_per_second(models.at_main_share(stats)) + sum(h for _n, h in side)) * RECENT_S
    total = sum(min(_num(m.group(2)), _num(m.group(1)) * hits) for m in found)
    mods = [models.raw_mod("AilmentMagnitude", "INC", total, keywords=["Bleed"])] if total > 0 else []
    return mods, [{"label": "Magnitude of Bleeding per Hit Recently*", "value": f"{total:.1f}%", "confidence": "MEDIUM",
                   "basis": (f"{hits:.1f} hits in the past 4 s from {getattr(main, 'name', 'the main skill')} (its share "
                             "of the fight)" + "".join(f", {n} {h:.2f}/s" for n, h in side) + " x "
                             + ", ".join(f"{m.group(1)}% up to {m.group(2)}%" for m in found) + f"; {PREVIEW}*"),
                   "play": "Keep hitting: the bonus counts your Hits in the past 4 seconds*"}], 0.0


# "Exposure you inflict does not expire on Enemies affected by an Elemental Ailment" (1 node, Aspect of the Sisters, TREAD4
# CLAIMS 516; no PoB parse, no reader before: 0, an UNDERCOUNT). Elemental Ailments are Ignite, Chill, Freeze, Shock and
# Electrocute (checked: KeywordPopups ElementalAilments, game 26650308; the "Ailments" popup lists Bleeding and Poison
# apart). The boss's share carrying any of them is A (conditions' own Ignited / Shocked / Chilled / Frozen / Electrocuted
# shares, taken as independent, as assumptions.elemental_ailment_share); the Exposure box's own share is E (its sources,
# 4 s each). With the line, Exposure lapses only when it would have expired AND the ailment run now on the boss (if any)
# began with no Exposure landing since. As renewal processes (MEDIUM):
# - Exposure lands at r = -ln(1 - E) / 4 a second (the rate that gives E with 4 s Exposures);
# - the ailments come at l = -ln(1 - A) / D a second, each lasting D = 4 s (the shortest default: Ignite, Freeze;
#   Shock / Chill last 8 s on a boss, Electrocute 5 s: the lower reading), so a run lasts L = A / ((1 - A) x l) on average
#   (A = 1: the whole fight);
# - the current run's age read as exponential with mean L, so no Exposure since it began has the chance 1 / (1 + r x L).
#     off = (1 - E) x ((1 - A) + A / (1 + r x L)),  up = 1 - off.
# An ailment on all fight keeps the first Exposure on all fight (up 1); no Exposure source (E = 0): nothing to keep.
# Leans UNDER where Exposure comes from the ailment itself (Exposure on Ignite / Shock: each run starts with it on).
EXPOSURE_S, AILMENT_RUN_S = 4.0, 4.0
EXPOSURE_KEPT = re.compile(r"^Exposure you inflict does not expire on Enemies affected by an Elemental Ailment$", re.I)


def exposure_kept(lines: Iterable[str], up: float, ailing: float, named: str = "") -> tuple[float, str]:
    """(the Exposure share with EXPOSURE_KEPT, how) from the box's share `up` and the boss's Elemental Ailment share
    `ailing`; (up, "") without the line or without either share."""
    if not any(EXPOSURE_KEPT.match((t or "").strip()) for t in lines):
        return up, ""
    e, a = min(max(_num(up), 0.0), 1.0), min(max(_num(ailing), 0.0), 1.0)
    if e <= 0 or a <= 0:
        return up, ""
    if e >= 1.0 or a >= 1.0:
        kept = 1.0
    else:
        r = -math.log(1.0 - e) / EXPOSURE_S
        run = a / ((1.0 - a) * (-math.log(1.0 - a) / AILMENT_RUN_S))
        kept = 1.0 - (1.0 - e) * ((1.0 - a) + a / (1.0 + r * run))
    return kept, (f"kept while the boss has an Elemental Ailment ({a:.0%} of the fight" + (f": {named}" if named else "")
                  + f"): {e:.0%} -> {kept:.0%} (MEDIUM; {PREVIEW})")


# "15% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 45%" (1 node, Necrosectomy, TREAD4
# CLAIMS 484; no PoB parse, no reader before: 0, an UNDERCOUNT). The Necrotic Poisons on the boss (1.0.0 line 548: Poison
# outside the Poison limit; RESEARCH101 R101-2, research/necrotic-poison-1-0-r101.md):
# - a build whose every Poison is Necrotic (models.all_poison_necrotic: Splinter of Lorrata's 1.0 line, a spear, so it
#   pairs with Impale): the main skill's Poisons on the boss, PoB's own count (PoisonStackPotential x PoisonStacksMax =
#   its ailmentStacks: hit chance x Poison chance x uses x the Poison duration, CalcOffence 5277; a count no limit cuts,
#   as models.necrotic_poison_model lifts the limit), as Assumptions.poison_base reads the Poisons held;
# - the other sources (one gas-cloud Poison at a time, Plague Bearer's nova, Quatl's Molt's Serpent Bearer) aren't read
#   here: 0, said (an UNDERCOUNT for an Impale build that also throws gas clouds; R101-2's list, UNVERIFIED as complete
#   until the 1.0 export).
# The bonus is fixed when each Impale is inflicted, read at the average count: N% x count, capped (MEDIUM; the cap taken at
# the mean leans a little OVER near it where the count swings), as ImpaleEffect INC.
IMPALE_PER_NECROTIC = re.compile(r"^(\d+(?:\.\d+)?)% increased Impale Magnitude per Necrotic Poison on target, up to a "
                                 r"maximum of (\d+(?:\.\d+)?)%$", re.I)


def necrotic_count(build: Any, texts: Iterable[str]) -> tuple[float, str]:
    """(Necrotic Poisons on the boss, how): see IMPALE_PER_NECROTIC's note."""
    from builder.search import models

    if not models.all_poison_necrotic(list(texts)):
        return 0.0, ("no Necrotic Poison read (only an every-Poison-Necrotic build's are: gas clouds, Plague Bearer and "
                     "Quatl's Molt aren't read here), 0")
    try:
        got = build.call("stats", fields=["PoisonStackPotential", "PoisonStacksMax"])
    except Exception:
        got = {}
    count = _num(got.get("PoisonStackPotential")) * _num(got.get("PoisonStacksMax"))
    return count, f"{count:.2f} of your Poisons on the boss, all Necrotic (PoB's stack count of the main skill)"


def impale_necrotic_mods(lines: Iterable[str], build: Any) -> tuple[list[dict], str]:
    """(mods, how) for IMPALE_PER_NECROTIC lines at the build's Necrotic Poisons on the boss; ([], "") without the line."""
    from builder.search.models import raw_mod

    lines = [(t or "").strip() for t in lines]
    found = [m for t in lines if (m := IMPALE_PER_NECROTIC.match(t))]
    if not found:
        return [], ""
    count, how = necrotic_count(build, lines)
    total = sum(min(_num(m.group(2)), _num(m.group(1)) * count) for m in found)
    text = (f"{total:.1f}% increased Impale Magnitude per Necrotic Poison ({how}; "
            + ", ".join(f"{m.group(1)}% each up to {m.group(2)}%" for m in found) + f"; MEDIUM; {PREVIEW})")
    return ([raw_mod("ImpaleEffect", "INC", total)] if total > 0 else []), text


# "25% increased Magnitude of Bleeding you inflict if you have consumed Bleeding Recently" (1 node, Strike True, TREAD3
# CLAIMS 350; no PoB parse, no reader before: 0, an UNDERCOUNT). From the build's own Bleed consumers, as conditions'
# consume resolver finds them (published as build.consume_stats, a round behind; MECH75 / MECH135):
# - the main skill when it consumes Bleeding (stats "_consumes" holds "Bleed": Blood Hunt by its type under 1.0; 1.0.0
#   line 1261 took the Haemocrystals stat off): each of its hits at its share of the fight (models.hits_per_second);
# - the skills beside it ("_side_consumes"["Bleed"]: (consumptions a second, how, confidence)), at their own rates;
# each consumption taken to find a Bleed (the resolver's own reading: an upper bound, MEDIUM). Consumed in the past 4 s
# (KeywordPopups Recently) with the chance 1 - exp(-R x 4), R the consumptions a second; the line as AilmentMagnitude INC
# (Bleed) x that share. No consumer: 0, said.
BLEED_CONSUMED = re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Bleeding you inflict if you have consumed Bleeding "
                            r"Recently$", re.I)


def bleed_consumes(build: Any, stats: dict) -> tuple[float, str]:
    """(Bleed consumptions a second, how) from build.consume_stats (see BLEED_CONSUMED's note)."""
    from builder.search import models

    published = getattr(build, "consume_stats", None) or {}
    rate, parts = 0.0, []
    if "Bleed" in (published.get("_consumes") or {}):
        own = models.hits_per_second(models.at_main_share(stats))
        rate += own
        parts.append(f"the main skill's hits {own:.2f}/s")
    side = (published.get("_side_consumes") or {}).get("Bleed")
    if side and _num(side[0]) > 0:
        rate += _num(side[0])
        parts.append(f"{_num(side[0]):.2f}/s beside it ({side[1]})")
    if rate <= 0:
        return 0.0, "no Bleed consumer in the build (or the resolver's first round): 0"
    return rate, " + ".join(parts) + " (each taken to find a Bleed: an upper bound)"


def bleed_consumed_model(build: Any, main: Any, stats: dict, lines: list[str] | None = None
                         ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, 0.0) for BLEED_CONSUMED lines at the share of the fight a Bleed was consumed in the past 4 s."""
    import math as _math

    from builder.search import models

    lines = [(t or "").strip() for t in (build_lines(build) if lines is None else lines)]
    value = _sum(BLEED_CONSUMED, lines)
    if value <= 0:
        return [], [], 0.0
    rate, how = bleed_consumes(build, stats)
    share = 1.0 - _math.exp(-rate * RECENT_S)
    total = value * share
    mods = [models.raw_mod("AilmentMagnitude", "INC", total, keywords=["Bleed"])] if total > 0 else []
    return mods, [{"label": "Bleeding Magnitude after consuming Bleeding*", "value": f"{total:.1f}%",
                   "confidence": "MEDIUM",
                   "basis": (f"{value:g}% x a Bleed consumed in the past 4 s {share:.0%} of the fight ({rate:.2f} "
                             f"consumptions/s: {how}); {PREVIEW}*"),
                   "play": ("Consume Bleeding every few seconds (Blood Hunt or another consumer) to keep the bonus*"
                            if share > 0 else "No skill of the build consumes Bleeding: the line gives nothing*")}], 0.0


# "Remove Poison on you when you use a Life Flask" (Viridi's Boon's second line, TREAD2 CLAIMS 251; no PoB parse, no
# reader before). No pinnacle boss Poisons you (boss_hits' Poison note: RESEARCH13 #60 / RESEARCH14 #67, MEDIUM-HIGH), but
# the build can Poison itself: its own items' "+N% chance to be Poisoned" (boss_hits.self_ailments) and its reflected
# Poisons (recovery.reflected_poison), both summed into build.self_poison (Life lost a second). Each Life Flask use ends the
# Poison on you, so a Poison lasting L s (boss_hits.POISON_SECONDS x your SelfPoisonDuration) lasts E[min(L, T)] =
# (1 - exp(-f L)) / f on average, T the wait for the next use (Life Flask uses at f a second from
# passive_models.flask_uses, read as random in time: MEDIUM), so the Life lost to it x (1 - exp(-f L)) / (f L). No Life
# Flask: x1, said. Not cut here: the Fists of Stone "per Poison on you" bonuses (recovery.per_poison_lines read the
# Poisons without the removal: a small OVERCOUNT of those bonuses with both the node and that item, labelled).
LIFE_FLASK_POISON = re.compile(r"^Remove Poison on you when you use a Life Flask$", re.I)


def life_flask_poison_scale(lines: Iterable[str], flask_rates, length: float) -> tuple[float, str]:
    """(the factor on the Poison you take, how) for LIFE_FLASK_POISON at the build's Life Flask uses (`flask_rates`: a
    callable giving passive_models.flask_uses' {"Life": (uses, how)}); (1.0, "") without the line."""
    if not any(LIFE_FLASK_POISON.match((t or "").strip()) for t in lines):
        return 1.0, ""
    try:
        uses, how = (flask_rates() or {}).get("Life", (0.0, "no Life Flask equipped"))
    except Exception as error:  # (a stand-in build without flasks)
        uses, how = 0.0, f"the Life Flask's uses not read ({type(error).__name__})"
    f, length = max(_num(uses), 0.0), max(_num(length), 0.0)
    if f <= 0 or length <= 0:
        return 1.0, f"Poison on you removed on Life Flask use: no Life Flask use read ({how}), x1 ({PREVIEW})"
    scale = (1.0 - math.exp(-f * length)) / (f * length)
    return scale, (f"Poison on you removed on each Life Flask use ({f:.3f} a second: {how}): each {length:g} s Poison "
                   f"lasts {scale * length:.2f} s on average, x{scale:.2f} ({PREVIEW})")



# "Remove all Damaging Ailments on you when you place a Banner" (GAP4; 1.0 Reinforced Rallying, node banners12, which
# 1.0 reworked: PoB's 1.0 tree leaves the line unmatched, statmap_tree10_special; no entry read it: an UNDERCOUNT of the
# defence). Each placement of one of the build's Banners (conditions.Conditions.banner_placements: the same placements
# the Banner buffs and the Knight's Standards read, from the build's own Glory) ends the Damaging Ailments on you
# (KeywordPopups Damaging Ailment: Ignite, Bleed, Poison). Read where the tool has an ailment on you: the boss's Ignite
# (boss_hits.boss_ailments_on_you's removals, as the Warcry / Command / Mana Flask removals: banner_removals) and the
# build's own Poison on itself (build.self_poison, with the Life Flask removal's maths: banner_poison_scale). Bleed on you:
# no reader in the tool (no boss preset Bleeds you; UNVERIFIED for every preset: nothing to cut). No Banner: 0, said.
BANNER_AILMENTS = re.compile(r"^Remove all Damaging Ailments on you when you place a Banner$", re.I)


def _banner_uses(banner_rates) -> tuple[float, str]:
    try:
        uses, how = banner_rates()
    except Exception as error:  # (a stand-in build without groups)
        uses, how = 0.0, f"the Banner placements not read ({type(error).__name__})"
    return max(_num(uses), 0.0), how


def banner_removals(removals: dict, lines: Iterable[str], banner_rates) -> dict:
    """`removals` ({ailment: (events a second, how)}) with BANNER_AILMENTS' Ignite removal added at the build's Banner
    placements (`banner_rates`: a callable giving (placements a second, how), read only when the line is there)."""
    if banner_rates is None or not any(BANNER_AILMENTS.match((t or "").strip()) for t in lines):
        return removals
    uses, how = _banner_uses(banner_rates)
    out = dict(removals)
    rate, before = out.get("Ignite", (0.0, ""))
    mine = f"your next Banner placed ({uses:.3f} a second: {how}; {PREVIEW})"
    out["Ignite"] = (rate + uses, f"{before} or {mine}" if before else mine)
    return out


def banner_poison_scale(lines: Iterable[str], banner_rates, length: float) -> tuple[float, str]:
    """(the factor on the Poison you take, how) for BANNER_AILMENTS at the build's Banner placements, the Life Flask
    removal's maths (life_flask_poison_scale); (1.0, "") without the line."""
    if banner_rates is None or not any(BANNER_AILMENTS.match((t or "").strip()) for t in lines):
        return 1.0, ""
    f, how = _banner_uses(banner_rates)
    length = max(_num(length), 0.0)
    if f <= 0 or length <= 0:
        return 1.0, f"Poison on you removed when you place a Banner: no Banner placed ({how}), x1 ({PREVIEW})"
    scale = (1.0 - math.exp(-f * length)) / (f * length)
    return scale, (f"Poison on you removed each time you place a Banner ({f:.3f} a second: {how}): each {length:g} s "
                   f"Poison lasts {scale * length:.2f} s on average, x{scale:.2f} ({PREVIEW})")

# "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed" (1 node,
# Rhythm of Ice, TREAD4 CLAIMS 497; no PoB parse, no reader before: an UNDERCOUNT). 1.0.0 line 566: a Unique's Freeze
# takes 3 Consumes to remove (models.CONSUMES_UNIQUE_10; "There are also methods available for increasing the number":
# this is one). The chance is N% x the boss's Power (KeywordPopups Power: "Unique monsters always have 20 Power",
# RESEARCH57 R57-3; models.boss_power with the build's Power lines, Redblade's doubling etc.), Surpassing (whole hundreds
# certain, the rest a chance: the Impale line's reading), so on average chance / 100 more Consumes: +1 at 20 Power. Read in
# models.consumes_to_remove (its Freeze, where the caller passes the stats; Frostfire's caller doesn't: 3, an UNDERCOUNT
# there, said).
FREEZE_EXTRA_CONSUME = re.compile(r"^(\d+(?:\.\d+)?)% Surpassing chance per monster Power for Freeze you inflict to be "
                                  r"Consumable \+1 time before being removed$", re.I)


def freeze_extra_consumes(texts: Iterable[str], stats: dict | None = None) -> tuple[float, str]:
    """(more Consumes a Freeze takes on average, how) from FREEZE_EXTRA_CONSUME lines at the boss's Power; (0, "")
    without the line."""
    texts = [(t or "").strip() for t in texts or ()]
    per = _sum(FREEZE_EXTRA_CONSUME, texts)
    if per <= 0:
        return 0.0, ""
    from builder.search import models

    try:
        power, basis = models.boss_power(texts, stats or {})
    except Exception:
        power, basis = float(models.BOSS_POWER), ""
    chance = per * power
    return chance / 100.0, (f"{per:g}% Surpassing chance per Power x the boss's Power {power:g}"
                            + (f" ({basis})" if basis else "") + f" = {chance:g}%: +{chance / 100:.2f} Consumes ({PREVIEW})")


# "Mana Flasks gain 0.5 charges per Second while they have less than 10 charges" (The Cup Runneth Over, TREAD2 CLAIMS 259;
# no PoB parse, no reader before: 0, an UNDERCOUNT). The extra only flows while the flask holds under 10. Read for a flask
# drunk as soon as it holds a use (charge-limited: it climbs from 0 to its charges a use C, then is drunk): it takes
# min(10, C) / (g + e) s below 10 and max(0, C - 10) / g s above, g its other charge gain a second, e the line's; so its
# charges a second become C / (that time) (with g = 0 and C > 10: it stops at 10, no use: the gain stays g). A flask held
# back by the dips below full (uses_per_second's cap) sits at full and gains nothing from it: the cap there is unchanged.
# The 0.5 is taken unscaled by "increased Flask Charges gained" (the lower reading; UNVERIFIED whether they apply).
# Its other line ("Mana Flask Effects are not removed when Unreserved Mana is Filled if used while on Low Mana") isn't
# read here (MODELS.tsv).
MANA_LOW_CHARGES = re.compile(r"^Mana Flasks gain (\d+(?:\.\d+)?) charges per Second while they have less than (\d+) "
                              r"charges$", re.I)


def mana_low_charges(texts: Iterable[str]) -> tuple[float, float]:
    """(charges a second the MANA_LOW_CHARGES lines add, the charge count they need to be under); (0, 0) without."""
    found = [m for t in texts or () if (m := MANA_LOW_CHARGES.match((t or "").strip()))]
    if not found:
        return 0.0, 0.0
    return sum(_num(m.group(1)) for m in found), max(_num(m.group(2)) for m in found)


def low_charge_rate(base: float, per_use: float, extra: float, below: float) -> float:
    """The flask's charges a second with `extra` a second while under `below` charges (MANA_LOW_CHARGES's note)."""
    g, c = max(_num(base), 0.0), max(_num(per_use), 0.0)
    if extra <= 0 or below <= 0 or c <= 0:
        return g
    low = min(below, c) / (g + extra)
    if c > below and g <= 0:
        return g
    high = max(0.0, c - below) / g if c > below else 0.0
    return max(g, c / (low + high))


# --- Fragment Skills (R10 MODEL13, 1.0: ~55 nodes) ------------------------------------------------------------------------
# 1.0 KeywordPopups "Fragment" (data/snapshot-27312575, build 27312575): "Fragments are the Projectiles from Fragment
# skills. They fly a short distance when fired, and Detonate to deal damage in an area. If multiple Fragments are fired at
# the same time, only one of them can damage a single enemy. Fragment skills are Triggered skills ...". The Fragment
# skills are the ActiveSkills typed Fragment (checked: recheck_lookup.py type Fragment on the 1.0 snapshot, 14 ids):
# every "Ice Fragments" (ice_fragments_attack / _with_cooldown / _spell, triggered_ice_fragments_attack_on_hit, the
# Frozen Spite / From the Grave / Splintering Ice ones), Haemocrystals, Bloodmoon Crystals and Flesh Chunks (4 ids);
# Fragmentation Rounds, Shockburst Shards and Incendiary Shot are NOT typed Fragment. PoB 0.23.1 knows "Ice Fragments"
# (EscapeShot / Shred / Ice-Tipped Arrows / Fragments of the Past / Freezing Salvo children: their rows read PoB's own
# TotalDPS) and "Haemocrystals" (scored 0 by PoB, by models.haemocrystals_model instead); Bloodmoon Crystals and Flesh
# Chunks aren't in PoB 0.23.1's skill data. (PARSE8, 16 Dec, on the 1.0 overlay game-27404403: both have rows now.
# "Flesh Chunks" is three skills of one name, all typed Fragment with a 1.5 s fuse (base_skill_detonation_time 1500):
# TriggeredSupportGougePlayer (the Gouge support: "carve Flesh Chunks from targets when inflicting Bleeding"),
# TriggeredSupportDismemberPlayer (Dismember I / II: from targets they Dismember) and TriggeredFleshChunksOnKillPlayer
# (attack_trigger_on_kill_%), so the lines are tagged to it like Ice Fragments (real PoB POE2T29771). "Bloodmoon
# Crystals" (Shattered Moon) has a row but PoB maps no damage to it: parse7_lines.blood_moon_model scores it and reads
# these lines itself (fragment_sums / fragment_area_inc with its 1.5 s fuse), so it isn't tagged here: no double read.)
# PoB has no Fragment skill type or "Fragment Skills" text (checked: ModParser.lua, no "fragment"), so each line is
# written as a PoB modifier tagged to each Fragment skill NAME (models.raw_mod's SkillName tag; "Ice Fragments" is a
# hidden skill, so PoB's "<skill> has" text form can't name it). Stats (1.0 PassiveSkills; Mods JewelFragmentDamage):
#   fragment_skill_damage_+% (10 / 12, Congelation 50; jewel 10-15)        -> Damage INC on the rows
#   fragment_skill_area_of_effect_+% (8)                                     -> AreaOfEffect INC
#   fragment_skill_hit_damage_freeze_multiplier_+% (15 / 25 / 35)            -> EnemyFreezeBuildup INC
#   fragment_skill_detonation_time_+% (-10 / +10, Congelation +30, Avalanche -30) -> DetonationTime INC: a Fragment skill
#     is Triggered (its rate is its trigger's), so its fuse only delays the damage: 0 DPS change (said), except through
#   fragment_skill_area_of_effect_+%_per_second_of_detonation_time (Glaciated 10): Area INC = 10 x the skill's own fuse
#     in seconds (1.0 base_skill_detonation_time: Ice Fragments 2.5 s on every PoB-known variant, Haemocrystals 1.5 s,
#     x (1 + the build's Detonation Time lines)); continuous seconds (UNVERIFIED whether whole seconds: a row);
#   ice_fragment_%_chance_to_explode_twice (Shattering Claws 20): a second Detonation, read as a second hit on the boss
#     (MEDIUM; Damage MORE x(1 + chance)); the stat id says ICE Fragments, the text "Fragments": headline Ice Fragments
#     only, the text's reading (Haemocrystals too) a row (the two sources disagree; both written);
#   fragment_skills_fire_X_additional_projectiles (Avalanche 1), ..._if_no_fragments_triggered_recently (Hoarfrost 3):
#     "only one of them can damage a single enemy" (the Fragment popup): +0 on a single boss (said; adds only).
FRAGMENT_SKILLS = ("Ice Fragments", "Haemocrystals", "Flesh Chunks")  # (the PoB-known Fragment skill names; above)
FRAGMENT_SKILLS_OWN_MODEL = ("Bloodmoon Crystals",)  # (PoB row without damage: parse7_lines.blood_moon_model reads them)
FRAGMENT_FUSE_S = {"Ice Fragments": 2.5, "Haemocrystals": 1.5, "Flesh Chunks": 1.5,
                   "Bloodmoon Crystals": 1.5}  # (1.0 GrantedEffectStatSets base_skill_detonation_time)
FRAG_DAMAGE = re.compile(r"^Fragment Skills deal (\d+(?:\.\d+)?)% (increased|reduced) Damage$", re.I)
FRAG_AREA = re.compile(r"^Fragment Skills have (\d+(?:\.\d+)?)% (increased|reduced) Area of Effect$", re.I)
FRAG_FREEZE = re.compile(r"^Fragment Skills have (\d+(?:\.\d+)?)% (increased|reduced) Freeze Buildup$", re.I)
FRAG_FUSE = re.compile(r"^Fragment Skills have (\d+(?:\.\d+)?)% (increased|reduced) Detonation Time$", re.I)
FRAG_AREA_PER_FUSE = re.compile(r"^Fragment Skills have (\d+(?:\.\d+)?)% (increased|reduced) Area of Effect per second "
                                r"of Detonation Time$", re.I)
FRAG_TWICE = re.compile(r"^Fragments have a (\d+(?:\.\d+)?)% chance to Detonate a second time$", re.I)
FRAG_PROJ = re.compile(r"^Fragment Skills fire (\d+) additional Projectiles?(?: if no Fragments have been triggered "
                       r"Recently)?$", re.I)
FRAGMENT_LINES = (FRAG_DAMAGE, FRAG_AREA, FRAG_FREEZE, FRAG_FUSE, FRAG_AREA_PER_FUSE, FRAG_TWICE, FRAG_PROJ)


def _signed(pattern: re.Pattern, lines: Iterable[str]) -> float:
    """Sum of an '(N)% (increased|reduced)' pattern, reduced negative."""
    return sum(_num(m.group(1)) * (-1 if m.group(2).lower() == "reduced" else 1)
               for t in lines if (m := pattern.match((t or "").strip())))


def fragment_sums(lines: Iterable[str]) -> dict:
    """The build's Fragment lines summed: damage / area / freeze / fuse / area_per_s (INC %), twice (chance %),
    projectiles (count, read as 0 on a boss)."""
    lines = [t for t in lines if t]
    return {"damage": _signed(FRAG_DAMAGE, lines), "area": _signed(FRAG_AREA, lines), "freeze": _signed(FRAG_FREEZE, lines),
            "fuse": _signed(FRAG_FUSE, lines), "area_per_s": _signed(FRAG_AREA_PER_FUSE, lines),
            "twice": min(100.0, _sum(FRAG_TWICE, lines)), "projectiles": _sum(FRAG_PROJ, lines)}


def fragment_fuse(name: str, fuse_inc: float) -> float:
    """The Fragment skill's Detonation Time (s): its 1.0 base x (1 + the build's Detonation Time lines)."""
    return FRAGMENT_FUSE_S.get(name, 0.0) * max(1 + fuse_inc / 100, 0.0)


def fragment_area_inc(name: str, sums: dict, whole: bool = False) -> float:
    """Area INC on one Fragment skill: its plain Area lines + the per-second-of-Detonation-Time lines x its fuse."""
    fuse = fragment_fuse(name, sums.get("fuse", 0.0))
    return sums.get("area", 0.0) + sums.get("area_per_s", 0.0) * (math.floor(fuse + 1e-9) if whole else fuse)


def fragment_mods(lines: Iterable[str], skills: Iterable[Any] = ()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's Fragment lines (comment above): PoB modifiers tagged to each Fragment skill name;
    `skills` the build's active skills (names), for the note only. ([], []) without a Fragment line."""
    from builder.search.models import raw_mod

    lines = [t for t in lines if t]
    if not any(p.match(t.strip()) for t in lines for p in FRAGMENT_LINES):
        return [], []
    s = fragment_sums(lines)
    mods: list[dict] = []
    for name in FRAGMENT_SKILLS:
        if s["damage"]:
            mods.append(raw_mod("Damage", "INC", s["damage"], skill=name))
        if (area := fragment_area_inc(name, s)):
            mods.append(raw_mod("AreaOfEffect", "INC", area, skill=name))
        if s["freeze"]:
            mods.append(raw_mod("EnemyFreezeBuildup", "INC", s["freeze"], skill=name))
        if s["fuse"]:
            mods.append(raw_mod("DetonationTime", "INC", s["fuse"], skill=name))
    if s["twice"] > 0:
        mods.append(raw_mod("Damage", "MORE", s["twice"], skill="Ice Fragments"))
    names = {getattr(k, "name", k) for k in skills or ()}
    have = [n for n in FRAGMENT_SKILLS if n in names]
    parts = [f"{s['damage']:+g}% Damage" if s["damage"] else "",
             f"{s['freeze']:+g}% Freeze Buildup" if s["freeze"] else "",
             f"{s['fuse']:+g}% Detonation Time (a Triggered Fragment's fuse only delays its damage: 0 DPS)"
             if s["fuse"] else "",
             ("Area " + ", ".join(f"{n} {fragment_area_inc(n, s):+.1f}% (fuse {fragment_fuse(n, s['fuse']):.2f} s)"
                                  for n in FRAGMENT_SKILLS)) if s["area"] or s["area_per_s"] else "",
             f"Ice Fragments x{1 + s['twice'] / 100:.2f} (a {s['twice']:g}% chance to Detonate a second time, read as a "
             f"second hit, MEDIUM)" if s["twice"] else "",
             f"+{s['projectiles']:g} Fragment Projectiles: +0 on a single boss (\"only one of them can damage a single "
             f"enemy\": the 1.0 Fragment popup)" if s["projectiles"] else ""]
    rows = []
    if s["area_per_s"]:
        rows.append("Area per WHOLE second of Detonation Time: " + ", ".join(
            f"{n} {fragment_area_inc(n, s, whole=True):+.1f}%" for n in FRAGMENT_SKILLS))
    if s["twice"]:
        rows.append(f"if the second Detonation can't hit the same boss: x1.00; if it reaches every Fragment (the text "
                    f"says 'Fragments', the stat id ice_fragment_): Haemocrystals x{1 + s['twice'] / 100:.2f} too")
    note = {"label": "Fragment Skills (1.0 tree / jewel lines)*", "value": "; ".join(p for p in parts if p),
            "confidence": "MEDIUM",
            "basis": (f"PoB modifiers tagged to {' and '.join(FRAGMENT_SKILLS)} (the Fragment skills PoB knows; "
                      f"{', '.join(FRAGMENT_SKILLS_OWN_MODEL)}: PoB scores no damage, its own model reads these "
                      "lines). "
                      + (f"This build's Fragment rows: {', '.join(have)}. " if have else
                         "No Fragment skill among this build's active skills: these lines move nothing here. ")
                      + "Haemocrystals reads them in its own model. " + " | ".join(rows)
                      + (" | " if rows else "") + "1.0 data 27312575 (KeywordPopups Fragment, PassiveSkills)"),
            "play": ("Fragment lines only scale Triggered Fragment skills (Ice Fragments, Haemocrystals, Bloodmoon "
                     "Crystals, Flesh Chunks): take them only with one of those in the build.")}
    return mods, [note]


# --- Boosted Skills (R10 MODEL13, 1.0: 20 boosted_skills nodes) -----------------------------------------------------------
# 1.0 KeywordPopups "Boosted" (data/snapshot-27312575): "Boosted Skills are ... Ancestrally Boosted, Holyflame Boosted,
# Lunaris Boosted, Vampirically Boosted, Runically Boosted. Skills can have multiple different boosts at the same time.
# Boosted skills are considered Empowered." So "Boosted" is exactly those five boosts (a Wind skill "boosted by Elemental
# Ground Surfaces" is not one of them: not counted here, checked against that list). b = the share of the main skill's
# uses that carry any boost, from each source the build has, at its own rate (no flat rate, CLAUDE.md; no source = 0):
#   "Your Strikes are Vampirically / Holyflame Boosted once every T seconds" (Sword / Mace implicits 6 / 8 s, Master at
#     Arms' Determination 6 s, the Assassin coin 6 s) and "Strikes are Ancestrally Boosted, no more than once every T
#     seconds" (Spear implicit 6 s): a Strike main at u uses a second gets min(1, 1 / (T u)) ("once every") or 1 if
#     T u <= 1 else 1 / (T u + 0.5) ("no more than once": the next boost waits for the first use after T, MECHB34's
#     reading); separate lines read as separate timers (UNVERIFIED: one shared timer is a row);
#   "Your next Strike Skill is Vampirically Boosted after using a Life Flask" (Vial of Tainted Blood): min(1, the Life
#     Flask's uses a second (passive_models.flask_uses) / u) for a Strike main;
#   "Strike skills which create Bells are Ancestrally Boosted" (unique): 1 for a Strike main whose name holds "Bell";
#   PoB's own Ancestral Boost uptimes (Fist of War, Ancestral Empowerment: AncestralEmpowermentUptimeRatio /
#     CombinedUptimeRatio / FistOfWarUptimeRatio), PoB's reading (models.ancestral_boost_model's corrections, the Kaom
#     embodiment and the Shapeshift unique, aren't read here: an UNDERCOUNT where they apply, said);
#   Runic boosts: Assumptions.kalguur_boost's share for the main (build.kalguur_boosted, a round behind);
#   (MECHR1) "Ambushing Strikes are Lunaris Boosted" (Dagger implicit): the Ambush share (main_boosted_share);
#   Guided Hand, the totem / Fire Infusion / Kaom's Blessing
#     boosts: not read (0 here, an UNDERCOUNT for builds using them, said in the note).
# Sources combine as independent (a use with two boosts counts once): b = 1 - prod(1 - s_i) (MEDIUM).
# Effects: "Boosted Skills deal N% increased Damage" / "have N% increased Area of Effect": Damage / AreaOfEffect INC b x N on
# the main skill (exact for Damage: damage is linear in the summed increase); "Boosted Skills have a N% chance to
# Intimidate on hit": the conditions resolver's generic debuff reader read it as N% on EVERY hit (an OVERCOUNT before);
# now N x b% (boosted_debuff_text); "Skills gain N Glory when you use a Boosted Skill": read by models.glory_plan at the
# main's uses x b (MECHR32, models.GLORY_BOOSTED; BOOSTED_UNREAD keeps it only for this note's "Boosted" row);
# "Gain Onslaught for N seconds on Killing Blow with Boosted Skills": the conditions resolver's Onslaught reader, its kills
# at b (MECHR32, conditions.BOOSTED_KILL; it counted every kill before, an OVERCOUNT; kills need adds or mapping packs);
# "N% increased effect of Intimidate inflicted by Boosted Skills": mechr1.boosted_intimidate_mods (MECHR33), at the share
# of the fight the boss carries a Boosted Skill's Intimidate (conditions.boosted_intimidate_up).
BOOST_EVERY = re.compile(r"^Your Strikes are (Vampirically|Holyflame) Boosted once every (\d+(?:\.\d+)?) seconds$", re.I)
BOOST_NO_MORE = re.compile(r"^Strikes are Ancestrally Boosted, no more than once every (\d+(?:\.\d+)?) seconds$", re.I)
BOOST_FLASK = re.compile(r"^Your next Strike Skill is Vampirically Boosted after using a Life Flask$", re.I)
BOOST_BELL = re.compile(r"^Strike skills which create Bells are Ancestrally Boosted$", re.I)
BOOST_UNREAD = re.compile(r"^(The next Attack you use within \d+ seconds after Heavy "
                          r"Stunning a Rare or Unique Enemy is Ancestrally Boosted|.*\bare Ancestrally Boosted when you "
                          r"Warcry|Your next \d+ Fire Spells are Ancestrally Boosted.*)$", re.I)
BOOSTED_DAMAGE = re.compile(r"^Boosted Skills deal (\d+(?:\.\d+)?)% (increased|reduced) Damage$", re.I)
BOOSTED_AREA = re.compile(r"^Boosted Skills have (\d+(?:\.\d+)?)% (increased|reduced) Area of Effect$", re.I)
BOOSTED_INTIMIDATE = re.compile(r"^Boosted Skills have a (\d+(?:\.\d+)?)% chance to Intimidate on hit$", re.I)
BOOSTED_UNREAD = re.compile(r"^(\d+(?:\.\d+)?% increased effect of Intimidate inflicted by Boosted Skills|Skills gain \d+ "
                            r"Glory when you use a Boosted Skill|Gain Onslaught for \d+ seconds on Killing Blow with "
                            r"Boosted Skills)$", re.I)
BOOSTED_LINES = (BOOSTED_DAMAGE, BOOSTED_AREA, BOOSTED_INTIMIDATE, BOOSTED_UNREAD)
BOOSTED_KEY = "_boosted_share"
ANCESTRAL_RATIOS = ("AncestralEmpowermentUptimeRatio", "AncestralEmpowermentCombinedUptimeRatio", "FistOfWarUptimeRatio")


def boosted_lines(lines: Iterable[str]) -> bool:
    return any(p.match((t or "").strip()) for t in lines for p in BOOSTED_LINES)


# (R10 MODEL20; the manager 12 Dec 08:52, from GAP4: "Ngamahu's Fire and Ancestral Inferno are not modelled") Two 1.0
# supports that Ancestrally Boost Fire Spells (overlay game-27335028 sup_str.lua 10197 / 10229; requireSkillTypes Hit AND
# Spell AND Fire, excludeSkillTypes UsedByProxy / Triggered / Persistent: "Fire Spells you cast yourself"):
# - Ngamahu's Fire (Lineage): spells_consume_x_endurance_charges_to_become_ancestrally_boosted 1, "consume an Endurance
#   Charge if possible to provide a powerful Ancestral Boost": the supported spell is an Endurance Charge consumer in the
#   charge model (conditions' consumers, as Potential's Power Charges), and its boosted share is the charges reaching it
#   over its casts (conditions.charges_reaching; THE USER's no-flat-rates rule: no charge source, 0);
# - Ancestral Inferno: support_infernal_ancestors_spells_have_ancestral_boost_when_cast_interval_ms 6000, "providing a
#   powerful Ancestral Boost every few seconds": one boosted cast every 6 s, min(1, 1 / (6 x casts a second)).
# What the boost gives a spell: KeywordPopups AncestralBoost (game 27335028): "Other Ancestrally Boosted Skills have 30%
# more damage and 25% increased area of effect" (Strikes get the Echo instead; these supports take spells only), and a
# Boosted skill counts for the 1.0 Boosted lines (KeywordPopups Boosted: "considered Empowered"; main_boosted_share).
# PoB maps neither stat (checked: the overlay's SkillStatMap and Skills/*.lua hold them on the two supports only) and
# applies Ancestral Boost's 30% only through its own Fist of War uptime (CalcOffence 3351-3700), so the 30% more / 25%
# area here come at the supports' share alone (PoB's own uptime stays PoB's). MEDIUM (the share's reading of "if
# possible": a charge when one is held, the charge model's flow).
NGAMAHUS_FIRE, ANCESTRAL_INFERNO = "Ngamahu's Fire", "Ancestral Inferno"
INFERNO_EVERY = 6.0  # (support_infernal_ancestors_spells_have_ancestral_boost_when_cast_interval_ms 6000)
ANCESTRAL_SPELL_MORE, ANCESTRAL_SPELL_AREA = 30.0, 25.0
BOOST_SUPPORT_ENTRY = "model-model20-ancestral-boost-supports"


# (MECHR5; an UNDERCOUNT before: no reader) Ashcaller (Searing Wand; 1.0 Mods UniqueBoostXFireSpellsOnCollectingFireInfusion1,
# stat next_X_fire_spells_are_ancestrally_boosted_after_gaining_a_fire_infusion; its only source in Mods / PassiveSkills /
# GrantedEffectStatSets of game 27404403, checked by scan 16 Dec): "The next (2-3) Fire Spells you cast after gaining a
# Fire Infusion are Ancestrally Boosted". Read on the same main Fire Spells the two supports take (boost_support_skill:
# the boost's 30% more / 25% area, boost_support_mods), at the build's own Fire Infusions gained a second
# (Conditions.evidence publishes build.fire_infusion_boost from its _infusion_supply, a round behind; none: 0): boosted
# casts = min(casts, N x gains); a gain before the N are cast is taken to restart the count (the remaining_ stat), so
# clustered gains boost fewer (LOW: gains taken as evenly spread). Verisium "Any" Infusions not counted as Fire gains
# (UNVERIFIED: the lower reading). Not read (named): its "Ancestral Boost has (15-25)% increased effect on your skills
# per summoned Spirit of Ngamahu" (an UNDERCOUNT with Spirits up), its cast-by-yourself wording on totems (taken as the
# main's own casts).
ASHCALLER_BOOST = re.compile(r"^The next (\d+) Fire Spells? you cast after gaining a Fire Infusion (?:are|is) "
                             r"Ancestrally Boosted$", re.I)


def ashcaller_share(spells: float, gains: float, casts: float, how: str = "") -> tuple[float, str]:
    """(share of the main Fire Spell's casts Boosted, how) of Ashcaller's line (ASHCALLER_BOOST's note)."""
    n, g, u = max(_num(spells), 0.0), max(_num(gains), 0.0), max(_num(casts), 0.0)
    s = min(1.0, n * g / u) if u > 0 else 0.0
    return s, (f"Ashcaller: the next {n:g} Fire Spells after each Fire Infusion gained, {g:.3f} gains/s"
               f"{' (' + how + ')' if how else ''} of {u:.2f} casts/s: {s:.0%}"
               + ("" if g > 0 else " (no Fire Infusion source: 0, no flat rate)"))


def boost_support_skill(types: Iterable[str]) -> bool:
    """Whether a skill of these types can take Ngamahu's Fire / Ancestral Inferno (their 1.0 require / exclude types)."""
    t = set(types or ())
    # ("Hit" or "Damage": the gem data's static types carry "Damage" where PoB's run-time skill holds SkillType.Hit, e.g.
    # Fireball's on the 1.0 overlay, POE2T21293)
    return ({"Spell", "Fire"} <= t and bool(t & {"Hit", "Damage"})
            and not t & {"UsedByProxy", "Triggered", "Persistent"})


def boost_support_shares(build, main_name: str | None, uses: float) -> list[tuple[float, str]]:
    """[(share of the main's casts Ancestrally Boosted, how)] from Ngamahu's Fire / Ancestral Inferno in the main's group
    (see above); `uses` its casts a second."""
    from builder.search import conditions
    from builder.search.context import skill_types_of

    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    if not main_name or not group or not boost_support_skill(skill_types_of(build.ctx, main_name)):
        return []
    names = {g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)}
    u, out = max(_num(uses), 0.0), []
    if ANCESTRAL_INFERNO in names:
        s = min(1.0, 1 / (INFERNO_EVERY * u)) if u > 0 else 0.0
        out.append((s, f"Ancestral Inferno: one cast every {INFERNO_EVERY:g} s at {u:.2f} casts/s: {s:.0%}"))
    if NGAMAHUS_FIRE in names:
        got, how = conditions.charges_reaching(build, "Endurance", main_name)
        s = min(1.0, max(_num(got), 0.0) / u) if u > 0 else 0.0
        out.append((s, f"Ngamahu's Fire: an Endurance Charge a boosted cast, {_num(got):.3f}/s reaching it ({how}) of "
                       f"{u:.2f} casts/s: {s:.0%}"))
    ash = getattr(build, "fire_infusion_boost", None)  # (MECHR5: Ashcaller, ASHCALLER_BOOST's note)
    if ash and _num(ash[0]) > 0:
        out.append(ashcaller_share(ash[0], ash[1], u, ash[2] if len(ash) > 2 else ""))
    return out


def boost_support_mods(main_name: str | None, shares: list[tuple[float, str]],
                       forbidden: Iterable[str] = ()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Ancestral Boost's 30% more Damage and 25% increased Area at the supports' share (see above)."""
    from builder.search.models import raw_mod

    if not main_name or not shares or BOOST_SUPPORT_ENTRY in set(forbidden or ()):
        return [], []
    a = 1.0 - math.prod(1.0 - min(max(_num(x), 0.0), 1.0) for x, _ in shares)
    how = "; ".join(h for _, h in shares)
    if a <= 0:
        return [], [{"label": f"{main_name}: Ancestral Boost from its supports*", "value": "x1.000",
                     "confidence": "MEDIUM", "entry": BOOST_SUPPORT_ENTRY,
                     "basis": f"{how}: no cast Boosted (no source: 0, no flat rate)", "play": ""}]
    mods = [raw_mod("Damage", "MORE", ANCESTRAL_SPELL_MORE * a, skill=main_name, tag=BOOST_SUPPORT_ENTRY),
            raw_mod("AreaOfEffect", "INC", ANCESTRAL_SPELL_AREA * a, skill=main_name, tag=BOOST_SUPPORT_ENTRY)]
    return mods, [{"label": f"{main_name}: Ancestral Boost from its supports*",
                   "value": f"x{1 + ANCESTRAL_SPELL_MORE / 100 * a:.3f} Damage", "confidence": "MEDIUM",
                   "entry": BOOST_SUPPORT_ENTRY,
                   "basis": (f"{how} -> {a:.0%} of its casts Ancestrally Boosted: {ANCESTRAL_SPELL_MORE:g}% more Damage and "
                             f"{ANCESTRAL_SPELL_AREA:g}% increased Area of Effect on those (KeywordPopups AncestralBoost, "
                             "1.0; PoB maps neither support stat) = x"
                             f"{1 + ANCESTRAL_SPELL_MORE / 100 * a:.3f} Damage, +{ANCESTRAL_SPELL_AREA * a:.1f}% Area. "
                             "The same share counts for the 1.0 Boosted lines"),
                   "play": f"Cast {main_name} with its Ancestral Boost support"
                           + (" and keep Endurance Charges coming for Ngamahu's Fire" if any(
                               h.startswith("Ngamahu") for _, h in shares) else "")}]


def boosted_share(lines: Iterable[str], main_name: str | None, main_types: Iterable[str], uses: float,
                  flask_uses: float = 0.0, ancestral_ratio: float = 0.0, runic: float = 0.0,
                  flask_how: str = "", strike: bool | None = None,
                  supports: list[tuple[float, str]] | None = None) -> tuple[float, str]:
    """(b, how): the share of the main skill's uses that are Boosted (the comment above). `uses` the main's uses a
    second (PoB Speed), `flask_uses` the Life Flask's uses a second, `ancestral_ratio` PoB's Ancestral Boost uptime (0-1),
    `runic` the main's Runic share, `strike` whether the main is a Strike (PoB's gem tag "strike", as
    preview.master_at_arms reads it; None: the Strike type in `main_types`, under PoB's name MeleeSingleTarget or the
    game's Strike: context.STRIKE_TYPES, FIXUP2)."""
    from builder.search.context import has_strike_type

    lines = [(t or "").strip() for t in lines if t]
    types = set(main_types or ())
    strike = has_strike_type(types) if strike is None else bool(strike)  # (FIXUP2: the Strike type is PoB's MeleeSingleTarget)
    u = max(_num(uses), 0.0)
    parts, shares, unread = [], [], []
    for t in lines:
        if (m := BOOST_EVERY.match(t)) or (n := BOOST_NO_MORE.match(t)):
            every = _num(m.group(2)) if m else _num(n.group(1))
            kind = m.group(1) if m else "Ancestrally"
            if not strike or u <= 0 or every <= 0:
                parts.append(f"{kind} once every {every:g} s: 0 (the main skill isn't a Strike)")
                continue
            s = min(1.0, 1 / (every * u)) if m else (1.0 if every * u <= 1 else 1 / (every * u + 0.5))
            shares.append(s)
            parts.append(f"{kind} once every {every:g} s at {u:.2f} Strikes/s: {s:.0%}")
        elif BOOST_FLASK.match(t):
            if not strike or u <= 0:
                parts.append("Vampiric after a Life Flask: 0 (the main skill isn't a Strike)")
                continue
            s = min(1.0, max(_num(flask_uses), 0.0) / u)
            shares.append(s)
            parts.append(f"Vampiric after each Life Flask use ({_num(flask_uses):.3f}/s{': ' + flask_how if flask_how else ''}): "
                         f"{s:.0%}")
        elif BOOST_BELL.match(t):
            s = 1.0 if strike and "bell" in (main_name or "").lower() else 0.0
            shares.append(s)
            parts.append(f"Ancestral on Bell-making Strikes: {s:.0%}")
        elif BOOST_UNREAD.match(t):
            unread.append(t)
    if ancestral_ratio > 0:
        shares.append(min(1.0, ancestral_ratio))
        parts.append(f"PoB's Ancestral Boost uptime {ancestral_ratio:.0%}")
    if runic > 0:
        shares.append(min(1.0, runic))
        parts.append(f"Runic {runic:.0%} (kalguur_boost)")
    for s, h in supports or ():  # (R10 MODEL20: Ngamahu's Fire / Ancestral Inferno, boost_support_shares)
        shares.append(min(max(_num(s), 0.0), 1.0))
        parts.append(h)
    b = 1.0 - math.prod(1.0 - s for s in shares) if shares else 0.0
    how = (("; ".join(parts) + f" -> {b:.0%} of {main_name or 'the main skill'}'s uses Boosted (independent sources)")
           if parts else f"no Boost source for {main_name or 'the main skill'}: 0")
    if unread:
        how += f"; not read (0, an UNDERCOUNT): {'; '.join(unread)}"
    return b, how


def main_boosted_share(build, main_name: str | None, lines: Iterable[str], attack: bool | None = None) -> tuple[float, str]:
    """(R10 MODEL16, AUDIT82 A67-173) THE share of the main skill's uses that are Boosted, read from the build: the ONE
    function every 1.0 Boosted reader calls (Assumptions.models' Boosted Damage / Area lines and Rakiata's Flow, and
    Conditions' MECHD34 "Boosted Skills have N% chance to ..." reading via _boosted_share). boosted_share above over the
    build's own sources: the 1.0 tree's timer lines PoB doesn't parse (BOOST_EVERY / BOOST_NO_MORE / BOOST_FLASK at the
    Life Flask's uses / BOOST_BELL), PoB's Ancestral Boost uptime as the max over ALL of conditions.BOOSTED_FIELDS (MECHD34's
    six: Ancestral Call and PoB's BoostedAttackUptimeRatio too; before, MODEL13 read three), and Kalguur's Runic share.
    `attack`: whether the main is an Attack (None: its skill types); a Strike is an Attack with PoB's gem tag "strike"."""
    from builder.search import conditions, passive_models
    from builder.search.context import is_strike, skill_types_of

    if not main_name:
        return 0.0, "no main skill: 0"
    lines = [t for t in lines if t]
    types = list(skill_types_of(build.ctx, main_name))
    attack = ("Attack" in types) if attack is None else bool(attack)
    seen = build.call("stats", fields=["Speed", *conditions.BOOSTED_FIELDS])
    flask = (0.0, "")
    if any(BOOST_FLASK.match(t.strip()) for t in lines):
        try:
            flask = passive_models.flask_uses(build).get("Life", (0.0, "no Life Flask equipped"))
        except Exception as error:  # (a stand-in build without flasks)
            flask = (0.0, f"the Life Flask's uses not read ({type(error).__name__})")
    ratio = max(min(max(_num(seen.get(k)), 0.0), 100.0) for k in conditions.BOOSTED_FIELDS) / 100
    return boosted_share(lines, main_name, types, _num(seen.get("Speed")), _num(flask[0]), ratio,
                         _num((getattr(build, "kalguur_boosted", None) or {}).get(main_name)), flask[1],
                         strike=attack and is_strike(build.ctx, main_name),  # (FIXUP2: tag or type, granted Strikes too)
                         supports=boost_support_shares(build, main_name, _num(seen.get("Speed"))) + (
                             # (ITEMS15: Feasting Blade played ON, its Blood Harvest share, a round behind; Strikes only:
                             # assumptions.feasting_blade sets it 0 for any other main)
                             [(harvest, f"Vampiric in Blood Harvest (Feasting Blade): {harvest:.0%}")]
                             if (harvest := _num(getattr(build, "blood_harvest", 0.0))) > 0 else []) + (
                             # (MECHR1: "Ambushing Strikes are Lunaris Boosted" at the Ambush share, stealth.ambush_model's,
                             # a round behind; Strikes only)
                             [(lunaris, f"Lunaris on Ambushing Strikes: {lunaris:.0%}")]
                             if attack and is_strike(build.ctx, main_name)  # (TRAIN185: FIXUP2 took `tags` out; tag or type)
                             and any(t.strip() == "Ambushing Strikes are Lunaris Boosted" for t in lines)
                             and (lunaris := _num((getattr(build, "ambush_share", None) or (0.0,))[0])) > 0 else [])
                         + _silas_share(build, main_name)  # (R10 GEMR5: Silas' Hunger, every Strike use)
                         + _vampirism_share(build, main_name, _num(seen.get("Speed")))  # (R10 GEMR6: Vampirism)
                         + _channel_share(build, main_name, _num(seen.get("Speed"))))  # (MISSING10 U152)


def _silas_share(build, main_name: str | None) -> list[tuple[float, str]]:
    """(R10 GEMR5) r10_gemr1.silas_hunger_share: [(1.0, how)] for a Silas' Hunger Strike main, else []."""
    from builder.search import r10_gemr1

    try:
        return r10_gemr1.silas_hunger_share(build, main_name)
    except Exception:  # (a stand-in build in a unit test)
        return []


def _vampirism_share(build, main_name: str | None, uses: float) -> list[tuple[float, str]]:
    """(R10 GEMR6) r10_gemr1.vampirism_share: the Vampirism support's once-every-6-s share on a Strike main, else []."""
    from builder.search import r10_gemr1

    try:
        return r10_gemr1.vampirism_share(build, main_name, uses)
    except Exception:  # (a stand-in build in a unit test)
        return []


def _channel_share(build, main_name: str | None, uses: float) -> list[tuple[float, str]]:
    """(MISSING10 U152) missing10.channel_boost: Ancestral Call on a channelled Strike, which PoB leaves out, else []."""
    from builder.search import missing10

    try:
        return missing10.channel_boost(build, main_name, uses)
    except Exception:  # (a stand-in build in a unit test)
        return []


def boosted_mods(lines: Iterable[str], main_name: str | None, b: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Boosted Damage / Area lines on the main skill at its Boosted share b."""
    from builder.search.models import raw_mod

    lines = [t for t in lines if t]
    if not boosted_lines(lines) or not main_name:
        return [], []
    damage, area = _signed(BOOSTED_DAMAGE, lines), _signed(BOOSTED_AREA, lines)
    mods = ([raw_mod("Damage", "INC", damage * b, skill=main_name)] if damage and b > 0 else []) + (
        [raw_mod("AreaOfEffect", "INC", area * b, skill=main_name)] if area and b > 0 else [])
    glory = [t.strip() for t in lines if BOOSTED_UNREAD.match(t.strip()) and "glory" in t.lower()]  # (MECHR32)
    onslaught = [t.strip() for t in lines if BOOSTED_UNREAD.match(t.strip()) and "onslaught" in t.lower()]
    intimidate = [t.strip() for t in lines if BOOSTED_UNREAD.match(t.strip()) and "intimidate" in t.lower()]  # (MECHR33)
    unread = [t.strip() for t in lines if BOOSTED_UNREAD.match(t.strip()) and t.strip() not in glory + onslaught
              + intimidate]
    value = (f"{damage * b:+.1f}% Damage" if damage else "") + (" / " if damage and area else "") + (
        f"{area * b:+.1f}% Area" if area else "")
    note = {"label": "Boosted Skills (1.0 tree lines)*", "value": value or f"{b:.0%} Boosted",
            "confidence": "MEDIUM",
            "basis": (f"{how}. Lines at that share: {damage:+g}% Damage, {area:+g}% Area of Effect on Boosted uses"
                      + (f"; not read yet (0, an UNDERCOUNT): {'; '.join(unread)}" if unread else "")
                      + (f"; read in the Glory note at this share (models.GLORY_BOOSTED): {'; '.join(glory)}" if glory
                         else "")
                      + (f"; read in the Onslaught uptime, its kills at this share (conditions.BOOSTED_KILL): "
                         f"{'; '.join(onslaught)}" if onslaught else "")
                      + (f"; read in the Boosted Intimidate note (mechr1.boosted_intimidate_mods): {'; '.join(intimidate)}"
                         if intimidate else "")
                      + ". 1.0 data 27312575 (KeywordPopups Boosted: Ancestral, Holyflame, Lunaris, Vampiric, Runic)"),
            "play": ("Boosted lines pay only with a Boost source for the main skill (a Sword / Mace / Spear implicit, "
                     "Master at Arms, Vial of Tainted Blood with Life Flask use, Fist of War / Ancestral Empowerment, "
                     f"Runic Slams): without one x1.000; here {b:.0%} of uses are Boosted.")}
    return mods, [note]


def boosted_debuff_text(text: str, stats: dict) -> str:
    """BOOSTED_INTIMIDATE's line as the plain chance at the Boosted share (stats[BOOSTED_KEY] = (b, how)), for the
    conditions resolver's debuff reader; any other line unchanged."""
    m = BOOSTED_INTIMIDATE.match((text or "").strip())
    if not m:
        return text
    b = min(max(_num((stats.get(BOOSTED_KEY) or (0.0, ""))[0]), 0.0), 1.0)
    return f"{_num(m.group(1)) * b:.4g}% chance to Intimidate on hit"


# --- Readied / Ready Stance (R10 MODEL13, 1.0: 18 nodes) --------------------------------------------------------------------
# 1.0 KeywordPopups "ReadyStance" (data/snapshot-27312575): "Some Sword Skills can be held down to enter a Channelled Ready
# Stance after the Skill ends. Many Sword Skills have more powerful effects if used while in Ready Stance ... Blood Stance
# or Sand Stance ... count as Ready Stance. Using a Skill normally breaks you out of Ready Stance, but Warcries and Marks
# maintain Ready Stance when used. Ready Stance can be Channelled indefinitely, but you move more slowly." "Readied" in the
# line texts is Ready Stance (the stat ids say _if_used_from_readied; there is no separate Readied popup). The skills that
# enter it are the ActiveSkills typed EntersReadiedStance (checked: ActiveSkillType on the 1.0 snapshot: Bloodied Blade,
# Sand Scour, Gladiator's Prowess; ReadiedStance types only the Ready Stance skill itself, RequiresReadiedStance none).
# Each entry serves ONE following non-Warcry, non-Mark use (that use breaks it). So, from the build's own skills:
#   e = the build's Ready Stance entries a second = the entering skills' uses a second (buried._uses: the main's own
#       share or the group's rate; the player holds after each, a play strategy); r = the share of the MAIN skill's uses
#       made from Ready Stance = 1 if the main is itself an entering skill (each use ends in the stance, the next use comes
#       from it; the hold's time isn't charged, said), else min(1, e / the main's uses a second);
#   "Skills used while Readied have N% increased Critical Damage Bonus / Bleeding Magnitude / Area of Effect", "... Gain N%
#       of Damage as Extra Physical Damage": the plain PoB line on the main skill at r (models.line scaled by r: an
#       average over its uses, linear in each line);
#   "N% increased Damage if you have used a skill from Ready Stance Recently": every skill at the share of the fight with a
#       Ready-Stance use in the past 4 s, min(1, 4 x e') (evenly spaced; e' = the uses made from it a second: min(e, the
#       main's uses), or the main's uses when it enters the stance itself; random spacing 1 - exp(-4 e') a row);
#   "Sword Skills used from Ready Stance have N% chance to be Echoed": the Echo popup: "The Echo deals 50% less damage ...
#       part of the same Skill use": a Sword main (PoB's gem tag "sword") x(1 + 0.5 x N% x r) more damage (MEDIUM);
#   "Skills used while Readied have N% increased amount Leeched" and the Movement Speed Penalty lines: not read here (no
#       DPS; Leech recovery while Readied an UNDERCOUNT of recovery, said).
READY_ENTERS = ("Bloodied Blade", "Sand Scour", "Gladiator's Prowess")
READY_RECENT = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Damage if you have used a skill from Ready Stance "
                          r"Recently$", re.I)
READIED_PLAIN = {  # (pattern, the PoB line it becomes at magnitude 1)
    "crit": (re.compile(r"^Skills used while Readied have (\d+(?:\.\d+)?)% (increased|reduced) Critical Damage Bonus$",
                        re.I), "1% increased Critical Damage Bonus"),
    "bleed": (re.compile(r"^Skills used while Readied have (\d+(?:\.\d+)?)% (increased|reduced) Bleeding Magnitude$", re.I),
              "1% increased Magnitude of Bleeding you inflict"),
    "area": (re.compile(r"^Skills used while Readied have (\d+(?:\.\d+)?)% (increased|reduced) Area of Effect$", re.I),
             "1% increased Area of Effect"),
}
READIED_PHYS = re.compile(r"^Skills used while Readied Gain (\d+(?:\.\d+)?)% of Damage as Extra Physical Damage$", re.I)
READIED_ECHO = re.compile(r"^Sword Skills used from Ready Stance have (\d+(?:\.\d+)?)% chance to be Echoed$", re.I)
READIED_UNREAD = re.compile(r"^(Skills used while Readied have \d+(?:\.\d+)?% (increased|reduced) amount Leeched|"
                            r"\d+(?:\.\d+)?% (increased|reduced) Movement Speed Penalty while Readied)$", re.I)
ECHO_LESS = 0.5  # (KeywordPopups Echo: "The Echo deals 50% less damage")
RECENT_READY_S = 4.0


def readied_lines(lines: Iterable[str]) -> bool:
    pats = [READY_RECENT, READIED_PHYS, READIED_ECHO, READIED_UNREAD] + [p for p, _ in READIED_PLAIN.values()]
    return any(p.match((t or "").strip()) for t in lines for p in pats)


# (MECHR39; MECHPLAN1's row, an OVERCOUNT) A main that enters Ready Stance itself loses the stance to every other skill
# used between its uses: KeywordPopups ReadyStance (game 27491293, row 698): "Using a Skill normally breaks you out of
# Ready Stance, but Warcries and Marks maintain Ready Stance when used"; Parry is a Skill (row 473: "Parry is a Skill
# granted by Bucklers, Targes and dual wielded Swords"), and only the Runeforged Soaring Targe's "Maintain Ready Stance
# when you Parry" (TargeImplicitRemainReadiedVerisium1) keeps it then. Each such use costs ONE Readied use (the main's
# next use comes from no stance and ends in it again): r = max(0, 1 - B / u), B the breaking uses a second from the build's
# own rates (Assumptions.ready_stance_breaks: the parry plan's Parries, the time ledger's pressed side skills that aren't
# Warcries, Marks or stance-entering skills). Triggered skills aren't counted (whether a triggered use breaks the stance
# is UNVERIFIED; the player doesn't use them). Was: r = 1 whatever the build pressed.
MAINTAIN_ON_PARRY = re.compile(r"^Maintain Ready Stance when you Parry$", re.I)


def readied_share(main_name: str | None, main_uses: float, entering: dict[str, tuple[float, str]],
                  breaks: tuple[float, str] | None = None) -> tuple[float, float, str]:
    """(r, e', how): r the share of the main skill's uses made from Ready Stance, e' the uses made from it a second;
    `entering` {entering skill: (uses a second, how)} of the build's READY_ENTERS skills; `breaks` (MECHR39) (other skill
    uses a second that break the stance, how), for a main that enters it itself."""
    u = max(_num(main_uses), 0.0)
    if main_name in READY_ENTERS:
        b, b_how = (max(_num(breaks[0]), 0.0), breaks[1]) if breaks else (0.0, "")
        r = max(0.0, 1.0 - b / u) if u > 0 else 0.0
        how = (f"{main_name} enters Ready Stance itself: each use ends in it and the next use comes from it "
               f"({u:.2f}/s; the hold's time not charged)")
        if b > 0:
            how += (f"; {b:.2f} other skill uses a second break it ({b_how}: each costs one Readied use; KeywordPopups "
                    f"ReadyStance), so {r:.0%} Readied; with none of them: 100%")
        elif b_how:
            how += f"; nothing breaks it ({b_how})"
        return r, u * r, how
    have = {n: (max(_num(v), 0.0), h) for n, (v, h) in (entering or {}).items() if _num(v) > 0}
    e = sum(v for v, _ in have.values())
    if e <= 0 or u <= 0:
        # (MECHR47, REFBUILD1 row (e)) an entering skill IN the build at 0 uses is said so (THE USER's Gladiator's
        # Prowess with no Frenzy Charges was reported as no such skill)
        # (buried._uses: a skill not in the build comes back with no how, so only those with one are named)
        idle = [f"{n} in the build, 0 uses ({h})" for n, (v, h) in (entering or {}).items() if _num(v) <= 0 and h]
        none = ("; ".join(idle) + ": 0") if idle else (
            "no skill that enters Ready Stance (Bloodied Blade, Sand Scour, Gladiator's Prowess) in the build: 0")
        return 0.0, 0.0, (none if e <= 0 else f"the main skill's uses not read: 0")
    r = min(1.0, e / u)
    used = min(e, u)
    return r, used, (", ".join(f"{n} {v:.2f}/s ({h})" for n, (v, h) in have.items())
                     + f": {e:.2f} Ready Stance entries/s for {main_name}'s {u:.2f} uses/s -> {r:.0%} of them Readied")


def readied_mods(lines: Iterable[str], main_name: str | None, r: float, used: float, how: str,
                 sword: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the Readied lines (comment above)."""
    from builder.search.models import line, raw_mod

    lines = [(t or "").strip() for t in lines if t]
    if not readied_lines(lines) or not main_name:
        return [], []
    mods: list[dict] = []
    parts = []
    recent = _signed(READY_RECENT, lines)
    up = min(1.0, RECENT_READY_S * used)
    if recent and up > 0:
        mods.append(line("1% increased Damage", recent * up))
    if recent:
        parts.append(f"{recent * up:+.1f}% Damage ({recent:+g}% x a Ready-Stance use in the past 4 s {up:.0%} of the "
                     f"fight; random spacing {1 - math.exp(-RECENT_READY_S * used):.0%})")
    for key, (pat, text) in READIED_PLAIN.items():
        if (v := _signed(pat, lines)) and r > 0:
            mods.append(line(text, v * r, skill=main_name))
        if v:
            parts.append(f"{text.replace('1%', f'{v * r:+.1f}%')} ({v:+g}% x {r:.0%} Readied)")
    if (v := _sum(READIED_PHYS, lines)):
        if r > 0:
            mods.append(line("Gain 1% of Damage as Extra Physical Damage", v * r, skill=main_name))
        parts.append(f"{v * r:.1f}% of Damage as Extra Physical ({v:g}% x {r:.0%})")
    if (c := min(100.0, _sum(READIED_ECHO, lines))):
        factor = 1 + ECHO_LESS * c / 100 * r if sword else 1.0
        if factor > 1:
            mods.append(raw_mod("Damage", "MORE", 100 * (factor - 1), skill=main_name))
        parts.append(f"Echo x{factor:.3f}" + ("" if sword else " (the main skill isn't a Sword skill)"))
    unread = [t for t in lines if READIED_UNREAD.match(t)]
    note = {"label": "Readied / Ready Stance (1.0 tree lines)*", "value": "; ".join(parts) or "no effect",
            "confidence": "MEDIUM",
            "basis": (how + (f"; no DPS from: {'; '.join(unread)} (the Leech: missing7.recovery_lines_mods)" if unread else "")
                      + ". 1.0 data 27312575 (KeywordPopups ReadyStance / Echo, ActiveSkillType EntersReadiedStance)"),
            "play": ("Readied lines need a skill that enters Ready Stance (Bloodied Blade, Sand Scour, Gladiator's "
                     "Prowess): hold it after it ends, then use the main skill from the stance. Without one: x1.000; "
                     f"here {r:.0%} of the main skill's uses are Readied.")}
    return mods, [note]


# (R10 MODEL14; GEMMAP1's model-needed 1.0 gems, the manager 11:12) Premeditation and Potential: two 1.0 supports whose one
# stat PoB's 1.0 export maps to nothing (data/pob-data-1_0/game-27312575: sup_str.lua SupportEmpoweredDamagePlayer,
# sup_int.lua SupportPotentialPlayer; no SkillStatMap entry), so each counted 0. Both live in 1.0 (checked: poe2db's
# current pages carry no removal / engraving note, read 11 Dec 2026; no patch note removes either; the 1.0 SkillGems
# rows are CraftingTypes [] like Leverage / First Blood, which are live, so that column decides nothing).
# - Premeditation (support_empowered_damage_+%_final 15; "Skills Empowered by Supported Skills deal 15% more Damage";
#   requireSkillTypes EmpowersOtherSkill): the main skill's uses Empowered by a Premeditation-supported skill, at the
#   build's own rate (Assumptions.empowered_uses with that support: Warcries at PoB's Empower count, Unleash one per use,
#   Mana Tempest at its storm's uptime, others one per use, LOW), as a share s of its uses: Damage x (1 + 15% x s).
#   No such Empowerer, or the main skill isn't what it Empowers: x1, said.
# - Potential (skill_consume_power_charge_to_gain_critical_strike_chance_+%_final 40, skill_cannot_generate_power_charges;
#   "Supported Skills will consume a Power Charge on use if possible, and will be much more likely to Critically Hit if
#   they do"): the supported skill joins the build's Power Charge consumers (conditions: PoB adds
#   SkillConsumesPowerChargesOnUse at run time, the gem data lacks it, as Creeping Chill's), and the share s of its uses
#   that find a charge is the charge model's flow to it (conditions.charges_reaching, a round behind): Critical Hit
#   chance x (1 + 40% x s), on the main skill. No Power Charge source: 0 (no flat rate). "Supported Skills cannot
#   generate Power Charges": read by conditions' NO_GEN_STATS (GEMR21) for a Potential-supported MAIN skill (its hits
#   feed no Power Charge line); a supported side skill's hits aren't split out by the charge model (unchanged).
PREMEDITATION = "Premeditation"
PREMEDITATION_STAT = "support_empowered_damage_+%_final"
PREMEDITATION_MORE = 15.0  # (the 1.0 gem's constant; read from PoB's supportStats when it gives it)
POTENTIAL = "Potential"
POTENTIAL_STAT = "skill_consume_power_charge_to_gain_critical_strike_chance_+%_final"
POTENTIAL_MORE = 40.0


def premeditation_mods(main_name: str | None, empowered: float, uses: float, more: float,
                       how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Premeditation (the comment above): Damage MORE more x the Empowered share of the main's uses."""
    from builder.search.models import raw_mod

    if not main_name:
        return [], []
    share = min(max(empowered / uses, 0.0), 1.0) if uses > 0 else 0.0
    value = more * share
    mods = [raw_mod("Damage", "MORE", value, skill=main_name)] if value > 0 else []
    return mods, [{"label": "Premeditation: more damage on Empowered uses (1.0 gem)*",
                   "value": f"x{1 + value / 100:.3f} ({more:g}% x {share:.0%} of the main skill's uses Empowered)",
                   "confidence": "MEDIUM" if share > 0 else "LOW",
                   "basis": how + ". 1.0 data 27312575 (SupportEmpoweredDamagePlayer; PoB maps no stat for it)",
                   "play": ("Premeditation goes on a skill that Empowers others (a Warcry, Unleash, Mana Tempest ...): "
                            "use it before the main skill. Without an Empowered use: x1.000.")}]


def potential_mods(main_name: str | None, reached: float, asks: float, more: float,
                   how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Potential on the main skill (the comment above): CritChance MORE more x the share of its uses
    that consume a Power Charge (reached / asks, the charge model's flow)."""
    from builder.search.models import raw_mod

    if not main_name:
        return [], []
    share = min(max(reached / asks, 0.0), 1.0) if asks > 0 else 0.0
    value = more * share
    mods = [raw_mod("CritChance", "MORE", value, skill=main_name)] if value > 0 else []
    return mods, [{"label": "Potential: more Critical Hit chance on uses that consume a Power Charge (1.0 gem)*",
                   "value": f"x{1 + value / 100:.3f} Critical Hit chance ({more:g}% x {share:.0%} of uses)",
                   "confidence": "MEDIUM" if share > 0 else "LOW",
                   "basis": (how + "; 'Supported Skills cannot generate Power Charges': the supported main skill's own hits feed no Power "
                             "Charge line (the charge model's NO_GEN_STATS). 1.0 data 27312575 "
                             "(SupportPotentialPlayer; PoB maps no stat for it)"),
                   "play": ("Potential spends a Power Charge each use: the build needs a Power Charge source other than "
                            "the supported skill. Without charges: x1.000.")}]


# (R10 MODEL14; RECHECK row 35, MODEL10_SHAPES 7) Sand / Blood Stance buffs, from the REAL 1.0 data (snapshot-27312575):
# - Tree (PassiveSkills): duelist34 Champion of Sarn "Gain Champion of Sarn for 8 seconds when you enter a Sand Stance"
#   (gain_skilled_gladiator_for_x_ms_when_enterring_sand_stance 8000); duelist35 Champion of Theopolis "... Champion of
#   Theopolis for 8 seconds when you enter a Blood Stance" (..._blood_stance 8000); duelist32 Master of the Arena "When you
#   have both ... become a Master of the Arena for 20 seconds instead" (gain_gladiators_prowess_... 20000). (checked: the
#   three stats' ids over PassiveSkills and Mods: these three nodes only, no Mods row; scratch/model13/scan_passives.py.)
# - KeywordPopups: SandGladiator "your Skill Speed increased by 10% and your Evasion Rating by 30%"; BloodGladiator
#   "Bleeding you inflict deals Damage 10% faster and your Armour increased by 30%"; MasterGladiator "gained by having both
#   ..., removing both. Bleeding 15% faster, Skill Speed increased by 15%, Armour and Evasion increased by 30%. You cannot
#   gain [either] while this Buff is active". ReadyStance: Blood / Sand Stance "count as Ready Stance".
# - Entering (skills-1-0-GAME.md, ActiveSkills): Sand Scour enters Sand Stance "if an enemy was Heavy Stunned or a Frenzy
#   Charge was Consumed"; Bloodied Blade Blood Stance "if it Consumed Parried or expended a Frenzy Charge"; Gladiator's
#   Prowess "Consumes a Frenzy Charge if possible to ... automatically enter Blood and Sand Stance" (also Blood on a blood
#   explosion, Sand on a Heavy Stun). All three SkillConsumesFrenzyChargesOnUse (PoB's 1.0 export), so the charge model
#   rates the Frenzy Charges reaching each (conditions.charges_reaching, a round behind): entries a second = the skill's
#   uses x the share that finds a charge (the player holds the skill after each such use: the play guide). NOT read: the
#   Heavy Stun, Parried and blood-explosion routes (an UNDERCOUNT of the entries; said). No Frenzy source: 0 (no flat rate).
# - Uptime (entries evenly spaced, MEDIUM; MODEL13's Readied convention): a Champion buff alone min(1, 8 s x entries).
#   With Master of the Arena and both entry rates a, b > 0: cycles of 20 s of Master, then the wait W for both again,
#   W = E[max(X, Y)], X ~ U(0, 1/a), Y ~ U(0, 1/b) (the next entry of each at a random phase); held together once both have
#   come (MEDIUM-LOW where an entry comes less often than every 8 s: the first may lapse first). Master's share 20 / (20 + W);
#   in the wait, the first-come buff is up W - E[X] (Sarn) / W - E[Y] (Theopolis) of it.
# - Effects (PoB parses each): Skill Speed INC 10 x Sarn + 15 x Master; Evasion INC 30 x (Sarn + Master); Armour INC
#   30 x (Theopolis + Master); BleedFaster INC 10 x Theopolis + 15 x Master; fight averages (MEDIUM).
STANCE_SARN = re.compile(r"^Gain Champion of Sarn for (\d+(?:\.\d+)?) seconds when you enter a Sand Stance$", re.I)
STANCE_THEOPOLIS = re.compile(r"^Gain Champion of Theopolis for (\d+(?:\.\d+)?) seconds when you enter a Blood Stance$", re.I)
STANCE_MASTER = re.compile(r"^When you have both Champion of (?:Sarn|Theopolis) and Champion of (?:Sarn|Theopolis) become "
                           r"a Master of the Arena for (\d+(?:\.\d+)?) seconds instead$", re.I)
STANCE_ENTERS = {"Sand Scour": ("Sand",), "Bloodied Blade": ("Blood",), "Gladiator's Prowess": ("Sand", "Blood")}
SARN = {"speed": 10.0, "evasion": 30.0}
THEOPOLIS = {"bleed": 10.0, "armour": 30.0}
MASTER = {"speed": 15.0, "evasion": 30.0, "armour": 30.0, "bleed": 15.0}


def stance_lines(lines: Iterable[str]) -> bool:
    return any(p.match((t or "").strip()) for t in lines for p in (STANCE_SARN, STANCE_THEOPOLIS))


# (MECHR26, row 3; MECHR25's named UNDERCOUNT) the Parried route into Blood Stance: Bloodied Blade "Holding down the Skill
# places you in ... Blood Stance if it Consumed Parried or expended a Frenzy Charge"; Gladiator's Prowess "Hitting a
# Parried target Consumes the Debuff to cause an explosion of gore ... Gain Blood Stance if you caused a blood explosion"
# (the 1.0 overlay game-27464856 act_str.lua descriptions; RESEARCH124 Z1's ways into Blood Stance). An entering tuple's
# optional 4th element is the skill's Parried consumes a second (mechr1.with_parried_consumes: the parry plan's share of
# its hits, Build.consume_gains, a round behind): the uses that spend NO Frenzy Charge enter Blood Stance at the share of
# its uses that consume Parried (independent of the charge, MEDIUM). Sand Scour has no Parried route.
STANCE_PARRIED = ("Bloodied Blade", "Gladiator's Prowess")


def stance_entries(entering: dict[str, tuple]) -> tuple[float, float, str]:
    """(Sand Stance entries a second, Blood Stance entries a second, how) from {entering skill: (uses a second, Frenzy
    Charges reaching it a second, how[, Heavy Stuns it lands a second or None[, its Parried consumes a second]])}
    (STANCE_ENTERS' skills; the comments above).
    (GEMR12, 16 Dec; an UNDERCOUNT before) The fourth value, the Heavy Stun route: Sand Scour enters Sand Stance "if an
    enemy was Heavy Stunned or a Frenzy Charge was Consumed"; Gladiator's Prowess gains "Sand Stance if you Heavy Stunned an
    enemy with this Skill" (Blood and Sand on a Frenzy Charge) (the 1.0 overlay's act_str.lua descriptions; both skills'
    hits are Crushing Blows, models.crushing_blow_skills). A use enters when it spends a charge OR Heavy Stuns, the two
    taken as independent over its uses (MEDIUM): u x (1 - (1 - f / u)(1 - h / u)); the Heavy Stun route gives Sand only
    (r10_gemr1.stance_heavy_stuns rates it from the build's own Heavy Stuns). Absent or None: no Heavy Stun route read.
    (MECHR26 row 3) The fifth value, the Parried route into Blood Stance (STANCE_PARRIED's note; mechr1.
    with_parried_consumes): the uses that spend no Frenzy Charge enter Blood Stance at the share of its uses that consume
    Parried. (TRAIN186 merge: GEMR12 and MECHR26 each used the 4th place; the Heavy Stun route keeps it, the Parried
    consumes come 5th.)"""
    sand = blood = 0.0
    parts = []
    heavy_read = parried_read = False
    for name, entry in (entering or {}).items():
        uses, frenzy, how = entry[:3]
        heavy_v = entry[3] if len(entry) > 3 else None
        heavy = _num(heavy_v) if heavy_v is not None else 0.0
        heavy_read = heavy_read or heavy_v is not None
        consumed = _num(entry[4]) if len(entry) > 4 and name in STANCE_PARRIED else 0.0
        if name in STANCE_PARRIED and len(entry) > 4:
            parried_read = True
        if name not in STANCE_ENTERS or _num(uses) <= 0:
            continue
        u = _num(uses)
        n = min(max(_num(frenzy), 0.0), u)
        h = min(max(heavy, 0.0), u)
        if "Sand" in STANCE_ENTERS[name]:
            sand += u * (1 - (1 - n / u) * (1 - h / u))
        if "Blood" in STANCE_ENTERS[name]:
            blood += n
        parts.append(f"{name}: {n:.3f} of its {u:.2f} uses/s spend a Frenzy Charge ({how})"
                     + (f", {h:.3f}/s Heavy Stun the boss (Sand Stance)" if heavy_v is not None
                        and "Sand" in STANCE_ENTERS[name] else ""))
        if consumed > 0:
            extra = (u - n) * min(consumed / u, 1.0)
            blood += extra
            parts.append(f"{name}: {extra:.3f}/s more Blood Stance from Consuming Parried on the uses with no Frenzy "
                         f"Charge ({consumed:.3f} Parried consumed a second: the parry plan's share of its hits)")
    if heavy_read and parried_read:
        missing = "a SIDE skill's Parried route"
    elif heavy_read:
        missing = "the Parried / blood-explosion entries"
    elif parried_read:
        missing = "the Heavy Stun entries and a SIDE skill's Parried route"
    else:
        missing = "the Heavy Stun / Parried / blood-explosion entries"
    return sand, blood, ("; ".join(parts) or "no skill that enters Sand / Blood Stance (Sand Scour, Bloodied Blade, "
                                              "Gladiator's Prowess) in the build") + f"; not read: {missing} (an undercount)"


def stance_uptimes(sand: float, blood: float, sarn_s: float, theo_s: float, master_s: float
                   ) -> tuple[float, float, float, str]:
    """(Champion of Sarn's share of the fight, Champion of Theopolis', Master of the Arena's, how) (the comment above);
    a duration 0 = that node not taken."""
    a, b = max(_num(sand), 0.0), max(_num(blood), 0.0)
    us = min(1.0, sarn_s * a) if sarn_s > 0 else 0.0
    ub = min(1.0, theo_s * b) if theo_s > 0 else 0.0
    if master_s <= 0 or sarn_s <= 0 or theo_s <= 0 or a <= 0 or b <= 0:
        return us, ub, 0.0, f"Sarn {us:.0%}, Theopolis {ub:.0%} of the fight ({a:.3f} Sand / {b:.3f} Blood entries/s)"
    p, q = sorted((1 / a, 1 / b))
    wait = q / 2 + p * p / (6 * q)  # (E[max] of U(0, p) and U(0, q), p <= q)
    m = master_s / (master_s + wait)
    rest = 1 - m
    us_w = max(wait - 0.5 / a, 0.0) / wait if wait > 0 else 0.0
    ub_w = max(wait - 0.5 / b, 0.0) / wait if wait > 0 else 0.0
    lapse = " (an entry less often than every 8 s: the first buff may lapse before the second, MEDIUM-LOW)" if q > min(
        sarn_s, theo_s) else ""
    return rest * us_w, rest * ub_w, m, (
        f"Master of the Arena {m:.0%} of the fight ({master_s:g} s, then {wait:.1f} s on average to hold both again{lapse}); "
        f"in the waits Sarn {rest * us_w:.0%}, Theopolis {rest * ub_w:.0%} ({a:.3f} Sand / {b:.3f} Blood entries/s)")


def stance_mods(lines: Iterable[str], sand: float, blood: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the three Champion / Master nodes (the comment above)."""
    from builder.search.models import line, raw_mod

    lines = [(t or "").strip() for t in lines if t]
    if not stance_lines(lines):
        return [], []
    grab = lambda pat: max((float(m.group(1)) for t in lines if (m := pat.match(t))), default=0.0)  # noqa: E731
    sarn_s, theo_s, master_s = grab(STANCE_SARN), grab(STANCE_THEOPOLIS), grab(STANCE_MASTER)
    us, ub, um, up_how = stance_uptimes(sand, blood, sarn_s, theo_s, master_s)
    speed = SARN["speed"] * us + MASTER["speed"] * um
    evasion = SARN["evasion"] * us + MASTER["evasion"] * um
    armour = THEOPOLIS["armour"] * ub + MASTER["armour"] * um
    bleed = THEOPOLIS["bleed"] * ub + MASTER["bleed"] * um
    mods = []
    if speed > 0:
        mods.append(line("1% increased Skill Speed", speed))
    if evasion > 0:
        mods.append(line("1% increased Evasion Rating", evasion))
    if armour > 0:
        mods.append(line("1% increased Armour", armour))
    if bleed > 0:
        mods.append(raw_mod("BleedFaster", "INC", bleed))
    return mods, [{"label": "Champion of Sarn / Theopolis, Master of the Arena (1.0 tree)*",
                   "value": (f"+{speed:.1f}% Skill Speed, +{evasion:.1f}% Evasion, +{armour:.1f}% Armour, Bleeding "
                             f"{bleed:.1f}% faster (fight averages)"),
                   "confidence": "MEDIUM" if (sand > 0 or blood > 0) else "LOW",
                   "basis": f"{how}; {up_how}. 1.0 data 27312575 (KeywordPopups SandGladiator / BloodGladiator / "
                            "MasterGladiator; PassiveSkills duelist32 / 34 / 35)",
                   "play": ("Use Sand Scour / Bloodied Blade / Gladiator's Prowess with a Frenzy Charge and hold it "
                            "to enter Sand / Blood Stance. Without a Frenzy Charge source: no Stance entries counted, "
                            "+0.")}]


# --- Feasting Blade (R10 ITEMS15, the manager 13 Dec 16:55) ----------------------------------------------------------------
# Sable Edge's "Grants Skill: Level N Feasting Blade" (1.0 game 27353744 and its PoB overlay, Skills/other.lua
# BloodHarvestReservationPlayer; BuffDefinitions blood_harvest_reservation / blood_harvest; KeywordPopups BloodHarvest,
# VampiricBoost): while it is active and you aren't in Blood Harvest, Leech gains Blood Tithe instead of restoring Life;
# at X Tithe (skill_grants_lose_all_blood_tithe_when_at_x_to_gain_blood_harvest: 10000 - 100 x level, 9,900 at 1, 8,100 at
# 19, 6,000 at 40) all Tithe goes for Blood Harvest, base_skill_effect_duration 10 s at every level: you are Blood-Soaked
# and your Strike skills are Vampirically Boosted, 30% more Physical damage and Leech 30% of Physical damage as Life. It
# reserves no Spirit (GrantedEffectsPerLevel Reservation empty) and is a Persistent buff: switching it off is free, so the
# search plays it ON or OFF, whichever scores higher (assumptions.Assumptions.feasting_blade; OFF the safe fallback).
# ON, from the build's own leech (no flat rate): Tithe a second T = the Life a second its Leech restores against the boss
# (ITEMS16, AUDIT94 A67-302 and the manager's ruling 13 Dec 17:46: recovery.leech_kept, the tool's own reading after the
# boss's Leech resistance and the one-instance rule; the resistance alone, before that rule, a labelled row; a Tithe of 1
# per Life restored, and the resistance cutting it, UNVERIFIED in game);
# a cycle is X / T to fill plus D in Harvest, so the Harvest share h = D / (D + X / T); no Leech, never: h = 0. Leech
# restores Life only in the window: every reader of PoB's LifeLeechRate sees h x the window's rate (engine/bridge.lua
# setLeechWindow), the window's rate PoB's own LifeLeechRate with a Strike main's Vampiric Boost at full
# (vampiric_boost_mods: its leech and cap rules, not a sum of ours: PoB turns 18% Leech of ~850 Physical a second into
# 15 Life a second on one build, POE2T26026); the share is taken of the ON pass's own rate before the window, which holds
# its 30h% more Physical already (A67-304: the boost once); the tool's Leech readers (recovery.leech_rows) take their
# cuts on that raw rate, then the share (A67-303). A Strike main gets 30h% more Physical (MORE; exact for the average) and
# counts h as Boosted. Its Leech outside the window still runs (it fills Tithe), so PoB's "Leeching" box keeps its share
# (UNVERIFIED that Tithe-filling Leech counts as Leeching; Sable Edge also keeps Leech at full Life).
# Not modelled: Blood-Soaked (Blood Stance effects; an UNDERCOUNT for skills that have them); increased Skill Effect
# Duration on the granted buff (UNVERIFIED that it reaches it: 10 s used).
FEASTING_BLADE = "Feasting Blade"
FEASTING_LINE = re.compile(r"^(?:\{[^}]*\})*Grants? Skill: Level (\d+) Feasting Blade\s*$", re.I)
HARVEST_SECONDS = 10.0
VAMPIRIC_MORE_PHYS, VAMPIRIC_LEECH_PHYS = 30.0, 30.0
FEASTING_ENTRY = "model-items15-feasting-blade"


def tithe_needed(level: int) -> float:
    """skill_grants_lose_all_blood_tithe_when_at_x_to_gain_blood_harvest at a gem level (the data's 10000 - 100 x level,
    levels 1-40)."""
    return 10000.0 - 100.0 * min(max(int(level), 1), 40)


def feasting_level(lines: Iterable[str]) -> int | None:
    """The highest Feasting Blade level the build's lines grant, or None."""
    levels = [int(m.group(1)) for t in lines if (m := FEASTING_LINE.match((t or "").strip()))]
    return max(levels) if levels else None


def blood_harvest_share(tithe_rate: float, level: int, seconds: float = HARVEST_SECONDS) -> tuple[float, str]:
    """(h, how): the share of the fight in Blood Harvest at `tithe_rate` Tithe a second (see above)."""
    need, t = tithe_needed(level), max(_num(tithe_rate), 0.0)
    if t <= 0:
        return 0.0, f"no Life Leech, so no Blood Tithe: never in Blood Harvest (level {level}: {need:,.0f} Tithe)"
    fill = need / t
    h = seconds / (seconds + fill)
    return h, (f"{t:,.1f} Tithe a second (the Life your Leech restores against the boss) fills level {level}'s "
               f"{need:,.0f} in "
               f"{fill:.1f} s, then {seconds:g} s of Blood Harvest: {h:.1%} of the fight")


def vampiric_boost_mods(skill: str, share: float) -> list[dict]:
    """Vampiric Boost on `skill` at `share` of its uses (1.0: the Blood Harvest window itself, PoB's reading of the
    window's Leech): 30% more Physical damage (MORE, exact for the average) and 30% of Physical damage Leeched as Life
    (PoB's PhysicalDamageLifeLeech BASE, the mod its "Leech N% of Physical Damage as Life" lines give)."""
    from builder.search.models import raw_mod

    s = min(max(_num(share), 0.0), 1.0)
    return [raw_mod("PhysicalDamage", "MORE", VAMPIRIC_MORE_PHYS * s, skill=skill, tag=FEASTING_ENTRY),
            raw_mod("PhysicalDamageLifeLeech", "BASE", VAMPIRIC_LEECH_PHYS * s, skill=skill, tag=FEASTING_ENTRY)]
