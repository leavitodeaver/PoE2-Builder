"""(SEARCHB49; AUDIT110 A67-563) Which skill deals PoB's damage over time.

PoB's Full DPS keeps every skill's plain damage over time in one row with no skill's name, "Full DoT DPS" (Calcs.lua
mergeFullDPSPass: each pass's TotalDot). The share table and the required-skill rule split that row the way the hits are
split, so a skill with no hit of its own (Contagion, Tornado, Profane Ritual) was credited 0 as soon as anything else hit, and
a request that required it failed however well it was played.

`read` asks PoB for each Full DPS skill's own TotalDot (bridge.useRates: the skill calculated as the main one, as its Full DPS
pass is; `minionDot` its minion's) and puts the parts on the objective, where involvement.entry_rows gives each skill its own
row. The parts hold only for the state they were read in: `parts_for` checks the row they add up to."""
from __future__ import annotations

from typing import Any

POOL = "Full DoT DPS"  # (objective.POOLED_DOT)
SAME = 0.01  # (the row may have moved by a hundredth since the parts were read)
UNREAD = 0.02  # (more of the row than this with no owner found: a skill credited 0 isn't judged by it)


def _number(value: Any) -> float:
    try:
        got = float(value)
    except (TypeError, ValueError):
        return 0.0
    return got if got == got else 0.0


def pool(stats: dict) -> float:
    """PoB's one row for every skill's plain damage over time (0 with none)."""
    return sum(max(_number(e.get("dps")), 0.0) for e in (stats or {}).get("SkillDPS") or []
               if isinstance(e, dict) and e.get("name") == POOL)


def read(build: Any) -> dict:
    """{"pool": the row, "parts": {skill: its own damage over time in it}, "unread": the part with no owner found}, also put on
    build.objective.dot_split. Never more than the row; a PoB error leaves the whole row unread."""
    total = pool(getattr(build, "stats", None) or {})
    found: dict = {"pool": total, "parts": {}, "unread": total}
    if total > 0:
        try:
            asked = [(g["index"], n) for g in build.groups() if g.get("enabled") and g.get("fullDPS")
                     for n, _ in enumerate(g.get("skills") or [], 1)]
            rows = build.call("useRates", indices=[i for i, _ in asked], actives=[n for _, n in asked])["rates"] if asked else []
        except Exception:  # noqa: BLE001  (a reading: without it nothing is judged by this row)
            rows = []
        parts: dict[str, float] = {}
        for row in rows or []:
            dot = max(_number(row.get("totalDot")), 0.0) + max(_number(row.get("minionDot")), 0.0)
            if dot > 0 and row.get("name"):
                parts[row["name"]] = parts.get(row["name"], 0.0) + dot
        whole = sum(parts.values())
        if whole > total:
            parts = {k: v * total / whole for k, v in parts.items()}
        found = {"pool": total, "parts": parts, "unread": max(total - whole, 0.0)}
    build.objective.dot_split = found
    return found


def judged(found: dict | None) -> bool:
    """Whether every skill's part of the row is known (True with no such row), so that a 0 is a 0."""
    return found is None or found["unread"] <= UNREAD * found["pool"]


def parts_for(objective: Any, stats: dict, entry: dict) -> dict[str, float] | None:
    """{skill: its damage over time in `entry` (PoB's row) at the time the fight leaves it}, "" for the part with no owner
    found; None where the parts weren't read or belong to another state. The main skill's and the pressed side skills' cuts are
    the ones Objective.dps makes on the whole row (pooled_main_dot, models.SIDE_DOT)."""
    split = getattr(objective, "dot_split", None)
    raw = max(_number(entry.get("dps")), 0.0)
    if not split or not split.get("parts") or raw <= 0 or abs(split["pool"] - raw) > SAME * raw:
        return None
    from builder.search import objective as objective_mod
    from builder.search.models import SIDE_DOT

    presses = getattr(objective, "press_scales", None) or {}
    main = getattr(objective, "main_entry", None)
    out = {}
    for skill, dot in split["parts"].items():
        cut = _number(presses.get(SIDE_DOT + skill)) if objective_mod.POOLED_DOT_SIDE else 0.0
        if skill == main and objective_mod.POOLED_DOT_MAIN and callable(getattr(objective, "pooled_main_dot", None)):
            cut += _number(objective.pooled_main_dot(stats, entry))
        out[skill] = max(dot + cut, 0.0)
    if split["unread"] > UNREAD * raw:
        out[""] = split["unread"]
    return out
