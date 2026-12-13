"""Blade Vortex (NEWS1; 1.0.0 line 86 "New Skill: Blade Vortex."; poe2db 1.0, read 8 Dec 2026, provisional).

Card (level 13): Attack, AoE, Sustained, Physical, Duration, Channelling; 15.3 Mana a second; Attack Speed 160% of base;
Attack Damage 25%; Dagger. Channel to Extract Impales on enemies within 6 m, making orbiting blades (up to 50, 5 Hits
each); "Blades deal 100% more damage for each additional Impale Extracted"; 40% more Attack Speed while Dual Wielding.
(poe2db's second block, levels 1-2 with a 6 s cooldown and "Deals (2-50) to (3-75) Physical", is the 0.5 data's PoE1
leftover: never read, RESEARCH101 R101-20.)

Reading (best judgment, THE USER's 8 Dec rule; RE-CHECK at 1.0, scratch/manager/r10/recheck/NEWS1.md):
- the channel itself hits nothing; its 25% is each blade Hit's damage (PoB scores one such Hit a use);
- each use Extracts every Impale on the boss and makes one blade of 5 Hits, x n for n Impales Extracted (100% more per
  additional one); no Impale on the boss: no blade, nothing;
- so a use is worth, on average, 5 x I / u blade Hits of 25%, I the Impales a second the build's OTHER skills put on
  the boss (each group's useRates row at its use rate: models.impale_parts, as assumptions.impale reads them) and u
  Blade Vortex's uses a second: if I >= u each use Extracts I / u; if I < u, I / u of uses Extract one. Its own hits
  don't Impale (1.0.0 line 565: a hit that can Impale can't Extract; MECHBB1).
- the Extraction's stored damage itself is the general Impale model's (assumptions.impale: every Attack group's hits
  Extract), not counted here.
Rows: no Impale source 0; the blades lasting past the fight's pace (50 cap) not counted.

RECHECK2 P3 (11 Dec 2026; the installed 1.0 files, build 27312575, snapshot-27312575), what changed:
- GrantedEffectStatSets BladeVortexPlayer: blade_vortex_number_of_extractions_per_use_time 1 ("Hits one Impaled target per
  Attack time to create a blade; Removes an Impale from a Corpse instead if no target was Hit"); KeywordPopups Impale:
  "Each Extracting Hit Extracts a single Impale". So a use Extracts ONE Impale (one blade), not every Impale on the boss:
  blades a second = min(uses, Impales a second). The old reading (x I / u when I > u) was an OVERCOUNT. More than one
  Impale an Extraction (extract_up_to_X_additional_impale_stacks_on_hit: Maligaro's Perfection, Excision, a dagger
  implicit) and the "100% more for each additional Impale Extracted" with it: not counted (an UNDERCOUNT, a row).
- BladeVortexStormPlayer blade_vortex_maximum_number_of_hits_per_blade by gem level: 5 at L1-6, 6 at L7-12, 7 at L13-18,
  8 at L19-24 (5 + (level - 1) // 6, to 11 at L37-40); was a flat 5 (an UNDERCOUNT past level 6).
- The channel hit itself (its set's damage L1 8%, L10 15%, L20 21%) on the Impaled target each use: not counted (an
  UNDERCOUNT; the blade's own damage per Hit isn't read from the files here: the card's 25% kept, LOW).
RECHECK2B (AUDIT80 A80-17, 11 Dec): a blade Hit's damage is the skill's per-level Attack Damage (BladeVortexPlayer
BaseMultiplier: 8% at L1, 16% at L13, 21% at L20; the Blades set has none of its own, UseSetAttackMulti False, and PoB's
1.0 export gives the skill one per-level multiplier; poe2db 11 Dec agrees, 15-21% at L11-20). gems.json's
damage_by_level carries it; the card's 25% was an OVERCOUNT x1.56 at L13 (x1.19 at L20).
RECHECK2B (the manager's ruling, 11 Dec: the game files win, both readings written): attack speed 200% of base (the files'
AttackSpeedMultiplier 100 is a delta, PoB x (1 + 100 / 100); poe2db 11 Dec agrees), was the 8 Dec card's 160% (an
UNDERCOUNT x1.25); dual wielding 30% more (the files' constant), was the card's 40%.
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

BLADE_VORTEX = "Blade Vortex"
VORTEX_BLADE_HITS = 5  # (level 1-6; blade_hits(level) for the rest: RECHECK2 P3)
VORTEX_CARD_LEVEL = 13  # (poe2db's card level: the default when no gem level is read)
LABEL = f"Blade Vortex's blades from Extracted Impales{ASTERISK}"


def blade_hits(level: float | None) -> int:
    """Hits a blade at gem `level` (the 1.0 files: 5 + (level - 1) // 6)."""
    n = int(round(level or VORTEX_CARD_LEVEL))
    return VORTEX_BLADE_HITS + (max(n, 1) - 1) // 6


def damage_pct(level: float | None) -> float:
    """(RECHECK2B A80-17) a blade Hit's damage % at gem `level` (gems.json damage_by_level: the 1.0 files')."""
    from builder.preview.lua import _gems_file

    row = next(g for g in _gems_file()["gems"] if g.get("name") == BLADE_VORTEX)
    table = row["model"]["damage_by_level"]
    return float(table[min(max(int(round(level or VORTEX_CARD_LEVEL)), 1), len(table)) - 1])


def blade_hits_per_use(impales: float, uses: float, hits: int = VORTEX_BLADE_HITS) -> float:
    """Blade Hits (each of the skill's level damage) a use, on average: one Impale Extracted a use, so `hits` x min(1, Impales a second / uses)."""
    return hits * min(1.0, max(0.0, impales) / uses) if uses > 0 else 0.0


def _level(build: Any) -> float | None:
    try:
        groups = build.call("groups")["groups"]
    except Exception:
        return None
    return next((float(gem.get("level") or 0) or None for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == BLADE_VORTEX), None)


def impale_inflow(build: Any) -> tuple[float, list[str]]:
    """(Impales a second the build's other enabled groups put on the boss, how)."""
    from builder.search import conditions, models

    main_index = (build.main_group() or {}).get("index") if hasattr(build, "main_group") else None
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False and g.get("index") != main_index]
    if not groups:
        return 0.0, []
    choices = models.press_choices(build)
    total, parts = 0.0, []
    for rate in build.call("useRates", indices=[g["index"] for g in groups])["rates"]:
        if str(rate.get("name") or "") == BLADE_VORTEX:
            continue
        o = models.impale_parts(rate)
        if o["inflict"] <= 0:
            continue
        uses = models.number(rate.get("speed")) if rate.get("triggered") else conditions.skill_use_rate(rate, choices)[0]
        speed = models.number(rate.get("speed"))
        hits = uses * (o["hits"] / speed if speed > 0 and o["hits"] > 0
                       else min(models.number(rate.get("HitChance")) or 100.0, 100.0) / 100)
        if hits * o["inflict"] > 0:
            total += hits * o["inflict"]
            parts.append(f"{rate.get('name')} {hits * o['inflict']:.2f}/s")
    return total, parts


def vortex_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    from builder.search import models

    if main is None or main.name != BLADE_VORTEX:
        return [], []
    uses = models.number(models.at_main_share(stats).get("Speed"))
    impales, parts = impale_inflow(build)
    level = _level(build)
    hits = blade_hits(level)
    k = blade_hits_per_use(impales, uses, hits)
    mod = models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), k)
    basis = (f"each use Extracts one Impale from the boss into a blade of {hits} Hits (gem level "
             f"{level or VORTEX_CARD_LEVEL:g}) at the skill's level damage ({damage_pct(level):g}%; the 1.0 game files: one Extraction a use, one Impale an "
             f"Extracting Hit): the build's other skills Impale {impales:.2f}/s "
             f"({'; '.join(parts) or 'no Impale source: no blade, 0'}) over {uses:.2f} uses/s = {k:.2f} blade Hits' "
             f"worth a use. Not counted (UNDERCOUNTS): the channel's own hit on the Impaled target, extra Impales an "
             f"Extraction (and their 100% more); the Extraction's stored "
             f"damage is the Impale model's{ASTERISK}")
    return [mod], [{"label": LABEL, "value": f"x{k:.2f}", "confidence": "LOW", "basis": basis,
                    "play": (f"Impale the boss with your other skills, then channel {main.name} beside it: every Impale "
                             f"it Extracts makes its blades stronger. Without Impales: no blades, 0{ASTERISK}")}]
