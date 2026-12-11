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
