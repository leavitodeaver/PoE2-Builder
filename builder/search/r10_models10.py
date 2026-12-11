"""Models for 1.0 passive tree lines PoB can't read (R10 MODEL10; scratch/manager/r10/tree10read/MODELS.tsv, the
model-needed rows of CLAIMS.tsv that no other lane owns). Every line here is 1.0 text from GGG's 1.0.0 preview export
(data/ggg-tree/1.0.0-preview-73854d1, poe2-skilltree-export 73854d1; PoB tree "1_0"), so on the 0.5 tree nothing
matches and nothing changes. Labels: 1.0 PREVIEW (GGG 73854d1); recheck list scratch/manager/r10/recheck/MODEL10.md.

No flat rates (CLAUDE.md): each model reads the build's own sources; no source = 0 with a note.

Hooks (one line each, in shared code): conditions.break_amount_scale (CRIT_BREAK), preview.plunge / preview.buried
(blade_limit_bonus), assumptions' Heavy Drinker Guard (DRINKER_GUARD_10), assumptions.charm_slow_texts
(totem_slow_texts). Ledger: ledger/entries/tree10-models.yaml.
"""
from __future__ import annotations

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
