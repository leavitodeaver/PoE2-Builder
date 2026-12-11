"""POBAFIX4 (the PoB-readings audit's remaining rows, scratch/manager/pobaudit/OPEN_10DEC.tsv; 10 Dec 2026): models for
PoB readings found wrong in that audit that no other module owns.

Crit-only ailment Magnitude (POBA4 rank 647, an OVERCOUNT; the same misreading found by meaning in its two twins):
"N% increased Magnitude of Poison / Bleeding / Damaging Ailments you inflict with Critical Hits". PoB parses each to
AilmentMagnitude INC under Condition:CriticalStrike (ModCache 3958 / 2361 / 2363), and every damaging ailment's dotCfg
carries CriticalStrike = true (CalcOffence 5214), so ONE MagnitudeEffect (5352) scales the ailments of crits and
non-crits alike: the line counted on every Poison / Bleed / Ignite. The game: only the ailments a Critical Hit inflicts.
Our layer takes it back off the non-crit part: AilmentMagnitude INC -N x the share of the ailment's base damage PoB
gives the non-crits, (1 - p) / ((1 - p) + p x M), with p the chance PoB uses for a crit-made ailment (Poison, every
stack dealing damage: the crit chance c; Bleed / Ignite, the strongest only: 1 - (1 - c)^StackPotential, PoB's own
ailmentCritChance, 5351) and M PoB's CritMultiplier (a crit's ailment base over a non-crit's: MEDIUM, PoB's crit
source damage is the hit's at its crit multiplier). Taken back per ailment (KeywordFlag Poison / Bleed / Ignite), as wide
as PoB's add. The game's stats (checked: Stats ids holding critical with an ailment effect / magnitude, their Mods /
PassiveSkills users, game 26650308): critical_hit_poison_effect_+% (HandWrapsUniqueAllDamageCanPoison1),
critical_hit_bleeding_effect_+% (passives bleed2 / bleed3 / bleed7 / physical17 / physical34),
critical_hit_damaging_ailment_effect_+% (JewelCriticalAilmentEffect, its radius twin, two hand-wrap mods),
critical_hit_ignite_effect_+% (no carrier in 26650308; PoB has no ModCache line for it: read here too, it reads the
same). Not read here: the Assassin's "N% more Effect of Poison you inflict with Critical Hits"
(ascendancy_assasin_critical_hit_poison_effect_+%_final, no PoB parse) and the non-damaging ailments' crit lines
(EnemyShockMagnitude / Chill, not this misreading's path): named, open.
"""

from __future__ import annotations

import re

CRIT_MAGNITUDE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Magnitude of (Poison|Bleeding|Ignite|Damaging Ailments) "
                            r"you inflict with Critical Hits$", re.I)
CRIT_AILMENTS = {"poison": ("Poison",), "bleeding": ("Bleed",), "ignite": ("Ignite",),
                 "damaging ailments": ("Bleed", "Poison", "Ignite")}
CRIT_FIELDS = ("CritChance", "CritMultiplier", "BleedStackPotential", "IgniteStackPotential")
CRIT_TAG = "POBAFIX4CritMagnitude"


def crit_magnitude_readers(texts: list[str]) -> bool:
    return any(CRIT_MAGNITUDE.match(t.strip()) for t in texts)


def noncrit_share(ailment: str, stats: dict) -> float:
    """The share of `ailment`'s base damage PoB gives the non-crit hits (see above)."""
    c = min(max(float(stats.get("CritChance") or 0.0), 0.0), 100.0) / 100
    mult = max(float(stats.get("CritMultiplier") or 1.0), 1.0)
    p = c if ailment == "Poison" else 1 - (1 - c) ** max(float(stats.get(f"{ailment}StackPotential") or 1.0), 1.0)
    return (1 - p) / ((1 - p) + p * mult) if p < 1 else 0.0


def crit_magnitude_lines(texts: list[str], stats: dict) -> tuple[list, list]:
    """(mods, notes): the build's crit-only ailment Magnitude lines taken back off the non-crit ailments (see above)."""
    from builder.search import models

    per: dict[str, float] = {}
    for t in texts:
        if m := CRIT_MAGNITUDE.match(t.strip()):
            value = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
            for ailment in CRIT_AILMENTS[m.group(3).lower()]:
                per[ailment] = per.get(ailment, 0.0) + value
    mods, notes = [], []
    for ailment, value in per.items():
        share = noncrit_share(ailment, stats)
        if value == 0 or share <= 0:
            continue
        mods.append(models.raw_mod("AilmentMagnitude", "INC", -value * share, keywords=[ailment], tag=CRIT_TAG))
        notes.append({"label": f"{ailment} Magnitude \"with Critical Hits\" only on crits*",
                      "value": f"{value * (1 - share):+.1f}% on average (PoB: {value:+g}% on every {ailment})",
                      "confidence": "MEDIUM",
                      "basis": (f"PoB applies it to every {ailment} (one Magnitude for crits and non-crits, CalcOffence "
                                f"5214 / 5352); the non-crits make {share:.0%} of its base damage at "
                                f"{float(stats.get('CritChance') or 0.0):.1f}% crit chance and x{float(stats.get('CritMultiplier') or 1.0):.2f} "
                                "on a crit, so it is taken off that part (POBAFIX4, POBA4 rank 647)"),
                      "play": (f"Only {ailment}s your Critical Hits inflict get it: more crit chance gives it more "
                               f"(here {1 - share:.0%} of the {ailment} damage).")})
    return mods, notes
