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

PREVIEW = "1.0 PREVIEW (GGG 73854d1)"


def _num(value: Any) -> float:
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
# The other hitting groups' Breaks (break_amount_scale(lines, {})) get none: their crit share isn't read, an UNDERCOUNT.
CRIT_BREAK = re.compile(r"^Critical Hits Break (\d+(?:\.\d+)?)% (increased|reduced) Armour$", re.I)


def crit_break_increase(lines: Iterable[str], stats: dict) -> tuple[float, str]:
    """(the increase, in %, to add to the Break lines' increase; how) for CRIT_BREAK lines at the main skill's crit share
    (stats["CritChance"], PoB's); 0 without the line or without crits."""
    total = sum(_num(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in lines if (m := CRIT_BREAK.match((t or "").strip())))
    if not total:
        return 0.0, ""
    share = min(max(_num(stats.get("CritChance")) / 100, 0.0), 1.0)
    if share <= 0:
        return 0.0, (f"Critical Hits Break {total:+g}% Armour: the main skill doesn't crit (or isn't read here), so 0 "
                     f"({PREVIEW})")
    return total * share, (f"{total * share:+.1f}% increased from 'Critical Hits Break {total:+g}% Armour' x the main "
                           f"skill's {share:.0%} crit chance (an average over its hits; its Freeze / Electrocute Breaks "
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
# Overencumbrance) when the main skill is a totem (PoB's TotemLife > 0, as conditions.totem_life_before_you), else 0
# (a totem pressed beside a non-totem main isn't read: an UNDERCOUNT, said). The first line (the totems' own action speed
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
    return 0.0, ("the main skill isn't a totem: 'while you have a Totem' 0 (a totem pressed beside it isn't read, an "
                 "UNDERCOUNT)")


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


def impale_stack_mods(lines: Iterable[str], inflow: float, capacity: float) -> tuple[list[dict], str]:
    """(mods, how) for the per-Impale and per-Extraction lines at the build's own Impale flow (the note above)."""
    from builder.search.models import raw_mod

    lines = [(t or "").strip() for t in lines]
    if not any(p.match(t) for t in lines for p in (IMPALE_PER_EXTRACTED, POISON_PER_IMPALE, CURSE_PER_IMPALE)):
        return [], ""
    limit = impale_limit(lines)
    stack = impales_on_target(inflow, capacity, limit)
    extracted = min(inflow, capacity)
    mods, parts = [], []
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


def graven_stakes_mods(lines: Iterable[str], inflow: float, capacity: float, uses: float) -> tuple[list[dict], str]:
    """(mods, how) for Graven Stakes' Explosion at the Impales on the boss (the note above); `uses` its uses a second."""
    from builder.search.models import raw_mod

    if uses <= 0:
        return [], ""
    limit = impale_limit(lines)
    own = uses * GRAVEN_IMPALES_A_HIT
    stack = impales_on_target(inflow + own, capacity, limit)
    more = GRAVEN_PER_IMPALE * stack
    mods = [dict(raw_mod("Damage", "MORE", more, GRAVEN_STAKES, tag="GravenStakes", mod_flags=["Hit"]),
                 statSets=[GRAVEN_EXPLOSION])] if more > 0 else []
    added = _sum(IMPALE_MAX, [(t or "").strip() for t in lines])
    return mods, (f"Graven Stakes' Explosion: {GRAVEN_PER_IMPALE:g}% more per Impale on the boss x {stack:.1f} Impales "
                  f"(its stakes {own:.2f} Impales a second, 20 a hit on a Unique, + the build's other {inflow:.2f}; "
                  f"{capacity:.2f} Extractions a second; limit {limit:g}"
                  + (f", {added:g} of it from 'Maximum Impales' lines" if added else "")
                  + f") = {more:.0f}% more (MEDIUM; PoB reads neither stat)")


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
# Not cut (an OVERCOUNT, labelled): Grim Feast's Grim Remnants (its stored Life), Verisium / Runic Extraction Infusions
# (whether "you spawn" covers a Remnant an add leaves: UNVERIFIED). MEDIUM.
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
# Not read here: "Gain 1 Rage on Melee Hit while a Buried Blade is in your Presence" (3 nodes; not in CLAIMS.tsv, a TREAD
# gap told to TREADM1): conditions' Rage model reads Rage gains from the lines' text, and a share-scaled gain needs a hook
# there (model-needed, MODELS.tsv).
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
# AilmentMagnitude INC (Bleeding; PoB's "Magnitude of Bleeding" form). The build's other skills' hits aren't counted (an
# UNDERCOUNT, small: the cap is reached at a few hits a second).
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
    hits = models.hits_per_second(models.at_main_share(stats)) * RECENT_S
    total = sum(min(_num(m.group(2)), _num(m.group(1)) * hits) for m in found)
    mods = [models.raw_mod("AilmentMagnitude", "INC", total, keywords=["Bleed"])] if total > 0 else []
    return mods, [{"label": "Magnitude of Bleeding per Hit Recently*", "value": f"{total:.1f}%", "confidence": "MEDIUM",
                   "basis": (f"{hits:.1f} hits in the past 4 s from {getattr(main, 'name', 'the main skill')} (its share "
                             f"of the fight; other skills' hits not counted) x "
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
