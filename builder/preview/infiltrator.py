"""The Infiltrator's nodes (NEWS1; 1.0.0 line 82), PROVISIONAL: the fan wiki's list (infiltrator.json; RESEARCH101 R101-10,
LOW-MEDIUM): replace from the 11 Dec PassiveSkills (or GGG's official text, RESEARCH102).

Not allocatable in PoB 0.5 (no Shadow class or ascendancy in its tree). Each model below switches on for a node the
build has: facts' passives whose ascendancy is "Infiltrator" (the bridge lists ascendancy nodes there; allocatedNodes
leaves them out). Lines PoB parses itself (infiltrator.json pob_text) are PoB's once the node is in the tree; these
models cover what PoB can't:
- Dissimulation, Deceptive Coin: +1 Shade Limit each (stealth.py's Shades repeating the Ambush; limit 3 -> 5);
- Expert Planning: +1 Cooldown Use: one more throw a Contingency Plan refresh (contingency.py);
- The Lord's Labyrinth: Dart Traps each time the build's Hazards detonate (labyrinth_model below);
- the rest (Maligaro's Workshop, Cadigan's Forge, The Grand Heist, Perfect Crime's Scapegoat Shades, Stolen Sight's
  more Accuracy / Evasion) unscored, each named in a note (UNDERCOUNTS; RE-CHECK at 1.0).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from builder.preview import ASTERISK

HERE = Path(__file__).parent
INFILTRATOR = "Infiltrator"
DISSIMULATION, DECEPTIVE_COIN = "Dissimulation", "Deceptive Coin"
EXPERT_PLANNING = "Expert Planning"
LORDS_LABYRINTH = "The Lord's Labyrinth"
# Dart Traps (poe2db 1.0, read 8 Dec 2026, provisional: level 18, Attack, 120% Attack Damage, cooldown 0.40 s with 5
# uses, 4 projectiles in a circle, Poison and Maim)
DART_PCT = 120.0
DART_COOLDOWN = 0.40
DART_PROJECTILES = 4
DART_ON_BOSS = 1  # (the Projectile group rule: one of a group hits one target unless the skill says otherwise; row: 4)
NOT_SCORED = ("Maligaro's Workshop", "Cadigan's Forge", "The Grand Heist", "Perfect Crime", "Stolen Sight")


def nodes() -> list[dict]:
    return json.loads((HERE / "infiltrator.json").read_text(encoding="utf-8"))["nodes"]


def allocated(build: Any) -> frozenset[str]:
    """The Infiltrator nodes the build has (facts' passives, ascendancy 'Infiltrator')."""
    try:
        passives = build.call("facts", fields=[]).get("passives") or []
    except Exception:  # (a stand-in build without the read: none)
        return frozenset()
    return frozenset(str(p.get("name")) for p in passives if p.get("ascendancy") == INFILTRATOR)


def shade_limit_bonus(build: Any) -> int:
    """+1 Shade Limit for each of Dissimulation and Deceptive Coin the build has."""
    have = allocated(build)
    return int(DISSIMULATION in have) + int(DECEPTIVE_COIN in have)


def extra_cooldown_uses(build: Any) -> int:
    """Expert Planning's +1 Cooldown Use (non-Instant skills: every trap skill here)."""
    return int(EXPERT_PLANNING in allocated(build))


def darts_per_use(uses: float, side_detonations: float, darts_on_boss: int = DART_ON_BOSS) -> float:
    """Darts hitting the boss a main-skill use: one Dart Traps trigger a detonation (the main's and its side traps'),
    capped by Dart Traps' own 0.4 s cooldown (5 uses, one at a time: 2.5 a second sustained)."""
    if uses <= 0:
        return 0.0
    triggers = min(uses + max(0.0, side_detonations), 1 / DART_COOLDOWN)
    return darts_on_boss * triggers / uses


def _trap_row(build: Any, name: str) -> dict:
    from builder.preview import gem_rows

    gem = (getattr(build, "ctx", None) and build.ctx.gems.get(name)) or {}
    row = next((r for r in gem_rows() if r.get("name") == name), {})
    return {**row, **({"weaponTypes": gem.get("weaponTypes")} if gem.get("weaponTypes") else {})}


def labyrinth_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for The Lord's Labyrinth's Dart Traps (infiltrator.json's reading)."""
    from builder.preview.traps import TRAP_TYPE
    from builder.search import conditions, models

    label = f"The Lord's Labyrinth's Dart Traps (Infiltrator, provisional){ASTERISK}"
    row = _trap_row(build, main.name)
    if TRAP_TYPE not in (row.get("weaponTypes") or []):
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Dart Traps fire when the build's Hazards (its traps) detonate, scored against a trap "
                               f"main skill's own damage; {main.name} isn't one: 0{ASTERISK}")}]
    own = models.number((row.get("model") or {}).get("damage_pct"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    side, parts = 0.0, []
    for g in groups:
        for gem in g.get("gems") or []:
            name = gem.get("name")
            if name == main.name or TRAP_TYPE not in (_trap_row(build, name).get("weaponTypes") or []):
                continue
            rate = next((r for r in build.call("useRates", indices=[g["index"]])["rates"] if r.get("name") == name), None)
            each = conditions.skill_use_rate(rate, models.press_choices(build))[0] if rate else 0.0
            side += each
            parts.append(f"{name} {each:.3f}/s")
    darts = darts_per_use(uses, side)
    k = darts * DART_PCT / own if own > 0 else 0.0
    if k <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": f"no detonation read ({main.name} {uses:.3f} uses/s): 0{ASTERISK}"}]
    every = darts_per_use(uses, side, DART_PROJECTILES) * DART_PCT / own
    return ([models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * k, main.name), 1 + darts)],
            [{"label": label, "value": f"x{1 + k:.2f}", "confidence": "LOW",
              "basis": (f"each detonation of the build's traps ({main.name} {uses:.3f}/s"
                        + (f"; {'; '.join(parts)}" if parts else "") + f") Triggers Dart Traps (at most "
                        f"{1 / DART_COOLDOWN:g} a second: its 0.4 s cooldown): {darts:.2f} dart(s) on the boss a use, "
                        f"one of its 4 (the Projectile group rule), each {DART_PCT:g}% against {main.name}'s {own:g}% "
                        f"(the same weapon and modifiers taken to apply, LOW): x{1 + k:.2f}. Rows: all 4 darts "
                        f"x{1 + every:.2f}; its Poison and Maim not counted (an UNDERCOUNT). Provisional (fan wiki); "
                        f"traps taken as Hazards: RE-CHECK at 1.0{ASTERISK}"),
              "play": (f"Throw {main.name} under the boss: each detonation fires Dart Traps around it{ASTERISK}")}])


def infiltrator_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's Infiltrator nodes: Dart Traps, and a note naming what isn't scored."""
    if main is None:
        return [], []
    have = allocated(build)
    if not have:
        return [], []
    mods, notes = [], []
    if LORDS_LABYRINTH in have:
        mods, notes = labyrinth_model(build, main, stats)
    unscored = [n for n in NOT_SCORED if n in have]
    if unscored:
        notes.append({"label": f"Infiltrator nodes not scored (provisional){ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"{', '.join(unscored)}: no numbers or definitions to score (infiltrator.json says "
                                f"what each would do; UNDERCOUNTS). The node list is the fan wiki's: replace from the "
                                f"11 Dec PassiveSkills{ASTERISK}")})
    return mods, notes
