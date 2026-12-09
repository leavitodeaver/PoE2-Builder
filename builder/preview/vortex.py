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
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

BLADE_VORTEX = "Blade Vortex"
VORTEX_BLADE_HITS = 5  # (poe2db 1.0, 8 Dec, provisional: "5 Hits each")
LABEL = f"Blade Vortex's blades from Extracted Impales{ASTERISK}"


def blade_hits_per_use(impales: float, uses: float) -> float:
    """Blade Hits (of 25%, x their Impales) a use, on average: 5 x Impales a second / uses a second."""
    return VORTEX_BLADE_HITS * max(0.0, impales) / uses if uses > 0 else 0.0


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
    k = blade_hits_per_use(impales, uses)
    mod = models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), k)
    basis = (f"each use Extracts the Impales on the boss into a blade of {VORTEX_BLADE_HITS} Hits of its 25%, x the "
             f"Impales Extracted (100% more per additional one): the build's other skills Impale "
             f"{impales:.2f}/s ({'; '.join(parts) or 'no Impale source: no blade, 0'}) over {uses:.2f} uses/s = "
             f"{k:.2f} blade Hits' worth a use. RE-CHECK at 1.0: the channel taken to hit nothing itself and the 25% "
             f"as each blade Hit's; the Extraction's stored damage is the Impale model's{ASTERISK}")
    return [mod], [{"label": LABEL, "value": f"x{k:.2f}", "confidence": "LOW", "basis": basis,
                    "play": (f"Impale the boss with your other skills, then channel {main.name} beside it: every Impale "
                             f"it Extracts makes its blades stronger. Without Impales: no blades, 0{ASTERISK}")}]
