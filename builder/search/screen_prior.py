"""(SEARCHD9, 1 Dec; THE USER, 26 Nov, the adaptive-search rule: "you have all the mined data from the game ... weighting
the next pick seems like a solid strategy") How much damage the game's own tables give each skill of the open main-skill
screen, so a short run's share of the screen (screen_order) draws the big hitters earlier. An ORDER only: never a value a
build is judged by, never a filter.

    prior = (base damage of every stat set x its projectiles) / use time + damage over time per second

- spells: the stat sets' spell / secondary base damage at gem level LEVEL (GrantedEffectStatSetsPerLevel);
- attacks: the setup's weapon type at its best released base (average hit) x the set's damage multiplier, plus the set's
  own added attack damage; the attack's speed multiplier or own attack time;
- use time: cast time (or 1 / attack rate), plus the skill's own added time, never under its cooldown;
- the gem's other granted effects (GemEffects.AdditionalGrantedEffects: a crossbow skill's bolt, a totem's or a warcry's
  hit) count as the skill's own, the best effect taken;
- a skill whose damage these tables don't hold (a minion's hits are the monster's; a skill no gem grants) is UNKNOWN, not
  0: it ranks at the middle of the known ones. Stages, charges, corpse Life and the like aren't read (a rough order).
"""
from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any, Iterable

LEVEL = 20  # (a gem's natural maximum; for the order, not a value)
DAMAGE_TYPES = frozenset({"CreatesMinion", "Attack", "Spell", "Triggered", "Triggers", "Damage", "DamageOverTime",
                          "Warcry"})  # (with no damage read: unknown, not 0)
TABLES = ("GemEffects", "GrantedEffects", "GrantedEffectsPerLevel", "GrantedEffectStatSets",
          "GrantedEffectStatSetsPerLevel", "Stats")
UNARMED = (8.0, 1.4)  # (LOW, a stand-in hit and attack rate for a setup with no main-hand weapon; order only)


@lru_cache(maxsize=1)
def effects() -> dict[str, dict]:
    """{granted effect id: {"cast", "cooldown", "speed", "attack_time", "sets": [(multiplier, {stat: value}, implicit
    stats)], "more": [additional effect ids]}} at LEVEL for every gem's effects; {} without extracted game tables."""
    root = Path(__file__).resolve().parents[2] / "data"
    folder = next((f / "tables" for f in sorted(root.glob("game-*"), reverse=True)
                   if all((f / "tables" / f"{t}.json").exists() for t in TABLES)), None)
    if folder is None:
        return {}
    t = {name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8")) for name in TABLES}
    stats, granted = [r["Id"] for r in t["Stats"]], t["GrantedEffects"]

    def at_level(rows: Iterable[dict], owner: str, level: str) -> dict[int, dict]:
        out: dict[int, dict] = {}
        for r in rows:
            if r[level] <= LEVEL and (r[owner] not in out or out[r[owner]][level] < r[level]):
                out[r[owner]] = r
        return out

    per_level = at_level(t["GrantedEffectsPerLevel"], "GrantedEffect", "Level")
    set_level = at_level(t["GrantedEffectStatSetsPerLevel"], "StatSet", "GemLevel")
    out: dict[str, dict] = {}

    def read(i: int) -> str | None:
        if not 0 <= i < len(granted):
            return None
        g = granted[i]
        if g["Id"] in out:
            return g["Id"]
        sets = []
        for j in [g["StatSet"], *(g["AdditionalStatSets"] or [])]:
            if j is None:
                continue
            row, leveled = t["GrantedEffectStatSets"][j], set_level.get(j) or {}
            values: dict[str, float] = {}
            for keys, numbers in ((row["ConstantStats"], row["ConstantStatsValues"]),
                                  (leveled.get("AdditionalStats") or [], leveled.get("AdditionalStatsValues") or []),
                                  (leveled.get("FloatStats") or [], leveled.get("BaseResolvedValues") or [])):
                for k, v in zip(keys, numbers):
                    values[stats[k]] = values.get(stats[k], 0) + v
            sets.append((leveled.get("BaseMultiplier") or 0, values, {stats[k] for k in row["ImplicitStats"]}))
        p = per_level.get(i) or {}
        out[g["Id"]] = {"cast": g["CastTime"], "cooldown": p.get("Cooldown") or 0, "speed": p.get("AttackSpeedMultiplier") or 0,
                        "attack_time": p.get("AttackTime") or 0, "sets": sets, "more": []}
        return g["Id"]

    for gem in t["GemEffects"]:
        own = read(gem["GrantedEffect"]) if gem.get("GrantedEffect") is not None else None
        if own:
            more = [read(j) for j in gem.get("AdditionalGrantedEffects") or []]
            out[own]["more"] = sorted({*out[own]["more"], *(m for m in more if m and m != own)})
    return out


def weapon_bases(bases: Iterable[dict]) -> dict[str, tuple[float, float]]:
    """{weapon type: (average hit, attacks per second)} of its best released base."""
    out: dict[str, tuple[float, float]] = {}
    for base in bases or []:
        w = base.get("weapon")
        if not w or base.get("hidden"):
            continue
        hit = sum((w.get(k + "Min", 0) + w.get(k + "Max", 0)) / 2
                  for k in ("Physical", "Fire", "Cold", "Lightning", "Chaos"))
        old = out.get(base["type"], (0.0, 0.0))
        if hit * w["AttackRateBase"] > old[0] * old[1]:
            out[base["type"]] = (hit, w["AttackRateBase"])
    return out


def base_damage(values: dict, kinds: tuple[str, ...]) -> float:
    """The average base damage a stat set holds for these kinds ("spell", "secondary", "attack"), every type added."""
    return sum(v for k, v in values.items()
               if any(k.startswith((f"{kind}_minimum_base_", f"{kind}_maximum_base_")) for kind in kinds)) / 2


def effect_damage(effect: dict, attack: bool, weapon: tuple[float, float]) -> float:
    """One granted effect's damage per second by its tables (see the module's text)."""
    hit = dot = added = 0.0
    for i, (multiplier, values, implicit) in enumerate(effect["sets"]):
        if attack:
            own = base_damage(values, ("attack",))
            one = (weapon[0] + own) * (1 + multiplier / 10000) if multiplier or i == 0 else own
        else:
            one = base_damage(values, ("spell", "secondary"))
        if "base_deal_no_damage" in implicit:
            one = 0.0
        hit += one * max(1, values.get("base_number_of_projectiles") or 1)
        dot += sum(v for k, v in values.items()
                   if k.startswith("base_") and k.endswith("_damage_to_deal_per_minute")) / 60
        added += (values.get("total_cast_time_+_ms") or 0) + (values.get("total_attack_time_+_ms") or 0)
    if attack:
        seconds = effect["attack_time"] / 1000 or 1 / (weapon[1] * max(0.1, 1 + effect["speed"] / 100))
    else:
        seconds = effect["cast"] / 1000
    return hit / max(seconds + added / 1000, effect["cooldown"] / 1000, 0.05) + dot


def damage(gem: dict | None, weapon: tuple[float, float]) -> float | None:
    """A gem's prior with this weapon; None when the tables don't give its damage (unknown, not 0)."""
    effect = effects().get((gem or {}).get("grantedEffectId") or "")
    if not gem or effect is None:
        return None
    types = set(gem.get("skillTypes") or [])
    attack = "Attack" in types or gem.get("gemType") == "Attack"
    best = max(effect_damage(e, attack, weapon) for e in [effect, *(effects()[m] for m in effect["more"])])
    if best > 0:
        return best
    return None if attack or any(t in DAMAGE_TYPES or "Totem" in t for t in types) else 0.0


def ranks(ctx: Any, setups: list, skill_of, weapon_of) -> list[float]:
    """Each setup's place among the setups by its prior, 0..1 (1 = the most damage); the unknown at the middle of the
    known. All 0 without game tables."""
    if not effects():
        return [0.0] * len(setups)
    weapons = weapon_bases(getattr(ctx.data, "bases", None) or [])
    gems, every = getattr(ctx, "gems", None) or {}, getattr(ctx, "any_gems", None) or {}
    raw = [damage(gems.get(skill_of(s)) or every.get(skill_of(s)), weapons.get(weapon_of(s)) or UNARMED) for s in setups]
    known = [v for v in raw if v]
    middle = median(known) if known else 0.0
    values = [middle if v is None else v for v in raw]
    ordered = sorted(values)
    return [(bisect_left(ordered, v) + bisect_right(ordered, v) - 1) / 2 / max(len(values) - 1, 1) if v > 0 else 0.0
            for v in values]
