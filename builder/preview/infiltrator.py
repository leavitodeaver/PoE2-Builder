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


# Hazards (AUDIT68 A67-50: not only traps). A skill is a Hazard skill when the game data says so: its gem's "hazard" tag
# or PoB's SkillType Hazard (PoB's gem dump: Brambleslam, Caltrops, Conductive Runes, Ice Shards, Spearfield, Trail of
# Caltrops and the Hazard supports), or models.HAZARD_SKILLS (MECHB31: the game files' is_hazard stat sets); KeywordPopups
# "Hazard": objects created in the world, destroyed when traversed by an enemy; 1.0.0 lines 590 / 1727 (Conductive
# Runes a Hazard in 1.0). (checked: PoB gems.json tags, PoB SkillType 203, KeywordPopups 415, 1.0.0 lines 590-594 /
# 1323-1324 / 1727; AUDIT68's search.) The 1.0 trap skills: Null Trap's poe2db card carries the Hazard tag (8 Dec);
# every trap skill read as one (best judgment, RE-CHECK at 1.0: the other trap cards' tags weren't read).
# Rearm (1.0.0 lines 1323-1324: Rearm I 25%, Rearm II 35% chance to rearm after a trigger; 0.5's 20 / 30): one more
# detonation at that chance (a rearmed Hazard taken to rearm once: the lower reading; row: again and again, 1 / (1 - p)).
REARM_1_0 = {"Rearm I": 25.0, "Rearm II": 35.0}
REARM_0_5 = {"Rearm I": 20.0, "Rearm II": 30.0}


def _gem(build: Any, name: str) -> dict:
    from builder.preview import gem_rows

    gem = (getattr(build, "ctx", None) and build.ctx.gems.get(name)) or {}
    row = next((r for r in gem_rows() if r.get("name") == name), {})
    return {**row, **gem, "model": row.get("model") or {}}


def is_hazard(build: Any, name: str) -> bool:
    from builder.preview.traps import TRAP_TYPE
    from builder.search import models

    gem = _gem(build, name)
    tags = {str(t).lower() for t in gem.get("tags") or []}
    return ("hazard" in tags or "Hazard" in (gem.get("skillTypes") or []) or name in models.HAZARD_SKILLS
            or TRAP_TYPE in (gem.get("weaponTypes") or []))


def rearm_chance(group: dict) -> float:
    """The Rearm supports in a Hazard skill's group (1.0's numbers under the 1.0 rules), as a share, at most 1."""
    from builder import rules10

    table = REARM_1_0 if rules10.on() else REARM_0_5
    return min(1.0, sum(table.get(g.get("name"), 0.0) for g in group.get("gems") or []
                        if g.get("enabled", True)) / 100)


def recovery_ratio(build: Any, groups: list[dict]) -> tuple[float, str]:
    """The build's cooldown recovery (1 + increased), read off a trap group's PoB cooldown against its row's base
    (Expert Planning's 30% comes in through PoB's own line once the node is in the tree); 1.0 with none to read."""
    from builder.search import models

    for g in groups:
        for gem in g.get("gems") or []:
            base = models.number(_gem(build, gem.get("name")).get("model", {}).get("cooldown"))
            if base <= 0:
                continue
            row = next((r for r in build.call("useRates", indices=[g["index"]])["rates"]
                        if r.get("name") == gem.get("name")), None)
            now = models.number((row or {}).get("cooldown"))
            if now > 0:
                return base / now, f"{gem.get('name')}'s {now:.2f} s cooldown against its {base:g} s"
    return 1.0, "no cooldown to read it from: 1.0 (an UNDERCOUNT with Cooldown Recovery)"


def darts_per_use(uses: float, detonations: float, darts_on_boss: int = DART_ON_BOSS, recovery: float = 1.0) -> float:
    """Darts hitting the boss a main-skill use: one Dart Traps trigger a Hazard detonation, capped by Dart Traps' own
    0.4 s cooldown sped by the build's recovery (5 uses recovering one at a time: UNVERIFIED for 1.0)."""
    if uses <= 0:
        return 0.0
    triggers = min(max(0.0, detonations), max(1.0, recovery) / DART_COOLDOWN)
    return darts_on_boss * triggers / uses


def detonations(build: Any, main: Any, stats: dict) -> tuple[float, list[str], list[dict]]:
    """(Hazard detonations a second, how, groups): every enabled Hazard skill, main and side, at its own use rate x the
    Hazards a use sets off on the boss (the main's: models.hazards_on_boss; a side skill's: one, a lower bound) x (1 +
    its Rearm chance)."""
    from builder.search import conditions, models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    total, parts = 0.0, []
    for g in groups:
        for gem in g.get("gems") or []:
            name = gem.get("name")
            if not gem.get("enabled", True) or not is_hazard(build, name):
                continue
            rearm = rearm_chance(g)
            if name == main.name:
                rate = models.number(models.at_main_share(stats).get("Speed"))
                per, _ = models.hazards_on_boss(main, stats)
            else:
                row = next((r for r in build.call("useRates", indices=[g["index"]])["rates"] if r.get("name") == name),
                           None)
                rate = (models.number(row.get("speed")) if row and row.get("triggered") else
                        conditions.skill_use_rate(row, models.press_choices(build))[0] if row else 0.0)
                per = 1.0
            each = rate * per * (1 + rearm)
            if each > 0:
                total += each
                parts.append(f"{name} {each:.3f}/s" + (f" (x{1 + rearm:.2f} Rearm)" if rearm else ""))
    return total, parts, groups


def labyrinth_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for The Lord's Labyrinth's Dart Traps (see above)."""
    from builder.search import models

    label = f"The Lord's Labyrinth's Dart Traps (Infiltrator, provisional){ASTERISK}"
    gem = _gem(build, main.name)
    if "Attack" not in (gem.get("skillTypes") or []):
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Dart Traps are Attacks scored against the main skill's own Attack Damage; {main.name} "
                               f"isn't an Attack: 0 (row: an Attack main with the build's Hazards){ASTERISK}")}]
    own = models.number(gem["model"].get("damage_pct")) or 100 * models.number(
        build.call("stats", fields=["LedgerBaseMultiplier"]).get("LedgerBaseMultiplier"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    total, parts, groups = detonations(build, main, stats)
    recovery, rec_how = recovery_ratio(build, groups)
    darts = darts_per_use(uses, total, recovery=recovery)
    k = darts * DART_PCT / own if own > 0 else 0.0
    if k <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Dart Traps fire when one of the build's Hazards detonates, and {main.name}'s build "
                               f"uses no Hazard skill (traps, Caltrops, Spearfield, Conductive Runes, Ice Shards, "
                               f"Brambles ...): 0. Row: a Hazard skill beside it fires them{ASTERISK}"),
                     "play": (f"Add a Hazard skill (a trap, Caltrops, Spearfield ...) beside {main.name}: each "
                              f"detonation fires Dart Traps{ASTERISK}")}]
    every = darts_per_use(uses, total, DART_PROJECTILES, recovery) * DART_PCT / own
    return ([models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * k, main.name), 1 + darts)],
            [{"label": label, "value": f"x{1 + k:.2f}", "confidence": "LOW",
              "basis": (f"each detonation of the build's Hazards ({'; '.join(parts)}: {total:.3f}/s) Triggers Dart "
                        f"Traps, at most {recovery / DART_COOLDOWN:.2f} a second (its 0.4 s cooldown x {recovery:.2f} "
                        f"recovery: {rec_how}): {darts:.2f} dart(s) on the boss a {main.name} use, one of its 4 (the "
                        f"Projectile group rule), each {DART_PCT:g}% against {main.name}'s {own:g}% (the same weapon and "
                        f"modifiers taken to apply, LOW): x{1 + k:.2f}. Rows: all 4 darts x{1 + every:.2f}; a side "
                        f"Hazard skill's use taken to set off one Hazard on the boss (a lower bound); its Poison and "
                        f"Maim not counted (an UNDERCOUNT). Provisional (fan wiki); every trap taken as a Hazard: "
                        f"RE-CHECK at 1.0{ASTERISK}"),
              "play": (f"Keep the boss on your Hazards ({', '.join(p.split(' ')[0] for p in parts)}): each detonation "
                       f"fires Dart Traps around it{ASTERISK}")}])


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
