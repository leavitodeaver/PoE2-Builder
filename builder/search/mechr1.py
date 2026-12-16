"""1.0 mechanics that move damage and that nothing in the tool read (MECHR1, 16 Dec 2026; rows found by UI14's catalog
sweep, ledger/mechanics/catalog.yaml's "1.0 terms" section; PLAN_R10 rule 4: new mechanics in a module of one's own).

Each function reads one 1.0 line family from the build's item / tree line texts and returns (PoB mods, notes), as the
other R10 modules do; every one is on only under the 1.0 rules (builder.rules10.on()). Rates come from the build's own
sources (CLAUDE.md: no flat rates; no source = 0 with a note).
"""
from __future__ import annotations

import re

from builder import rules10
from builder.search.models import Skill, raw_mod

# --- Bow Rain Skills fire N% increased number of Projectiles (the 1.0 Artillery Bow / Obliterator Bow implicit, and
# Fairgraves' Curse; mod BowImplicitRainSkillArrows1, stat bow_rain_skills_number_of_arrows_+%; an UNDERCOUNT) ---------
# r10_mechb3.rain_projectiles reads the crossbows' "Rain Skills fire an additional Projectile" only (its regex wants
# "additional"). PoB has no INCREASED form of ProjectileCount (CalcOffence 1451-1453: BASE sum x MORE product; ModParser
# has no "increased number of projectiles" pattern), so the line is given as ProjectileCount MORE N on the main skill
# when it is a Bow Rain skill (SkillType Rain AND SkillType Bow: Rain of Arrows, Tornado Shot, Toxic Growth, Lightning
# Rod, Vine Arrow, Blazing Vortex in the 1.0 data). MORE equals INCREASED here because no other "increased number of
# Projectiles" stat exists to add with (checked: grep of every 1.0 PoB data file (Mods*, Uniques, Bases, Skills,
# StatDescriptions) for "(increased|reduced|more|less) number of Projectiles": only this stat, 16 Dec; RoA's own
# per-Frenzy multiplier is PoB's MORE already). What PoB then does with the count (Rain of Arrows' per-target hit rate
# cap, Tornado Shot's hits) is PoB's. The game rounds a projectile count to whole arrows somewhere: where is
# UNVERIFIED, so PoB's fractional count is kept (e.g. 3 x 1.5 = 4.5, not 4 or 5). Not read on a Rain SIDE skill (named).
BOW_RAIN_INCREASED = re.compile(r"^Bow Rain Skills fire (\d+(?:\.\d+)?)% (increased|reduced) number of Projectiles$",
                                re.I)
BOW_RAIN_ENTRY = "model-mechr1-bow-rain-projectiles"


def bow_rain_projectiles(texts: list[str], main: Skill | None, main_types: set[str]) -> tuple[list[dict], list[dict]]:
    """(MECHR1) ProjectileCount MORE N on a Bow Rain main skill for the build's "Bow Rain Skills fire N% increased /
    reduced number of Projectiles" lines, summed (see above). Off under the 0.5 rules (0.5 has no such line)."""
    if not rules10.on():
        return [], []
    pct = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
              for t in texts if (m := BOW_RAIN_INCREASED.match(t.strip())))
    if not pct or main is None:
        return [], []
    if not ("Rain" in main_types and "Bow" in main_types):
        return [], [{"label": f"Bow Rain Skills fire {pct:+g}% number of Projectiles: not the main skill's",
                     "value": 0, "confidence": "HIGH", "entry": BOW_RAIN_ENTRY,
                     "basis": f"{main.name} isn't a Bow Rain skill (SkillType Rain and Bow; a Rain side skill isn't read)"}]
    return [raw_mod("ProjectileCount", "MORE", pct, main.name, tag=BOW_RAIN_ENTRY)], [{
        "label": f"{main.name}: {pct:+g}% number of Projectiles (Bow Rain Skills line)", "value": f"x{1 + pct / 100:g}",
        "confidence": "MEDIUM", "entry": BOW_RAIN_ENTRY,
        "basis": ("1.0 bow implicit (Artillery / Obliterator Bow, Fairgraves' Curse): PoB has no increased form of "
                  "ProjectileCount, given as MORE (no other increased-number stat to add with); whole-arrow rounding "
                  "UNVERIFIED, PoB's fractional count kept")}]
