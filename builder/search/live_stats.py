"""(R10 REL10, patch 1.0.1, 23 Dec 2026) Numbers our models need that the game files hold, READ from the newest export
(data/game-<build>/, support10_data's reader) instead of typed in, so they are right on 1.0.0c's data and on 1.0.1's the
moment the export switches. Each call names the stat set (GrantedEffectStatSets Id), the stat and the number the code
held before: that `typed` number is the answer only when no export is there or it doesn't hold the stat set / stat.

For what the files don't hold (the notes alone say it), since_1_0_1(): the newest export is a build after 1.0.0c's last.
Nothing here is asked under 0.5's rules (every caller is a 1.0 model)."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from builder.search import support10_data

LAST_1_0_0_BUILD = 27491293  # (1.0.0c Hotfix 5, Steam 17 Dec 2026: the last build whose data is 1.0.0's)


def _folder() -> str | None:
    try:
        return str(support10_data.newest_game_dir())
    except (FileNotFoundError, OSError):
        return None


def build_number() -> int:
    """The newest export's game build (0: no export)."""
    folder = _folder()
    return int(re.sub(r"\D", "", folder.replace("\\", "/").rsplit("/", 1)[-1]) or 0) if folder else 0


def since_1_0_1() -> bool:
    """The newest export is of patch 1.0.1 or later (a build after LAST_1_0_0_BUILD)."""
    return build_number() > LAST_1_0_0_BUILD


@cache
def _sets(folder: str) -> dict[str, dict]:
    return {row["Id"]: row for row in support10_data._table(folder, "GrantedEffectStatSets")}


@cache
def _stat_ids(folder: str) -> list[str]:
    return [row["Id"] for row in support10_data._table(folder, "Stats")]


@cache
def _constants(folder: str, stat_set: str) -> dict[str, float] | None:
    """{stat id: value} of a stat set's constant stats and flags (1), or None when the export doesn't hold the set."""
    row = _sets(folder).get(stat_set)
    if row is None:
        return None
    ids = _stat_ids(folder)
    out = {ids[s]: float(v) for s, v in zip(row.get("ConstantStats") or [], row.get("ConstantStatsValues") or [])}
    for s in row.get("ImplicitStats") or []:
        out.setdefault(ids[s], 1.0)
    return out


@cache
def _series(folder: str, stat_set: str, stat: str) -> dict[int, float]:
    """{gem level: value} of a stat set's per-level stat, or of its BaseMultiplier / SpellCritChance column."""
    row = _sets(folder).get(stat_set)
    if row is None:
        return {}
    ids, out = _stat_ids(folder), {}
    for r in support10_data._levels(folder).get(row["_index"], []):
        if stat in ("BaseMultiplier", "SpellCritChance"):
            out[int(r["GemLevel"])] = float(r.get(stat) or 0)
            continue
        for key, vals in (("AdditionalStats", "AdditionalStatsValues"), ("FloatStats", "BaseResolvedValues")):
            for s, v in zip(r.get(key) or [], r.get(vals) or []):
                if ids[s] == stat:
                    out[int(r["GemLevel"])] = float(v)
    return out


def flag(stat_set: str, stat: str, typed: bool) -> bool:
    """Whether the stat set carries `stat` (constant, flag or per level); `typed` when the export doesn't hold the set."""
    folder = _folder()
    held = _constants(folder, stat_set) if folder else None
    if held is None:
        return typed
    return stat in held or bool(_series(folder, stat_set, stat))


def value(stat_set: str, stat: str, typed: float, level: float | None = None, gone: float | None = None) -> float:
    """The stat's value: its constant, else its per-level row at gem `level` (none: 20; past the table: its last).
    `gone` (MECHR67): the answer when the export holds the stat set but no longer this stat (a patch took it off the
    skill: 1.0.1's Cyclone lost its end animation). Without it that case answers `typed`, the OLD patch's number, as
    for a stat the reader misnames."""
    folder = _folder()
    held = _constants(folder, stat_set) if folder else None
    if held is None:
        return typed
    if stat in held:
        return held[stat]
    rows = _series(folder, stat_set, stat)
    if not rows:
        return typed if gone is None else gone
    want = max(int(round(level or 20)), min(rows))
    return rows[max(lv for lv in rows if lv <= want)]


def multipliers(stat_set: str, typed: tuple[float, ...]) -> tuple[float, ...]:
    """The skill's Attack Damage multiplier (1.0 = 100%) at gem levels 1..len(typed): 1 + BaseMultiplier / 10000,
    rounded to a whole percent as PoB's export rounds it; `typed` when any of those levels is missing."""
    folder = _folder()
    rows = _series(folder, stat_set, "BaseMultiplier") if folder else {}
    if not rows or any(lv not in rows for lv in range(1, len(typed) + 1)):
        return typed
    return tuple(round(1 + rows[lv] / 10000, 2) for lv in range(1, len(typed) + 1))


@cache
def _keywords(folder: str) -> dict[str, str]:
    return {row["Id"]: str(row.get("Definition") or "") for row in support10_data._table(folder, "KeywordPopups")}


def keyword_number(keyword: str, pattern: str, typed: float) -> float:
    """The number `pattern`'s first group finds in KeywordPopups `keyword`'s text; `typed` when it isn't there."""
    folder = _folder()
    try:
        m = re.search(pattern, _keywords(folder).get(keyword, "")) if folder else None
    except (FileNotFoundError, OSError):
        return typed
    return float(m.group(1)) if m else typed


@cache
def _skill_texts(folder: str) -> dict[str, tuple[str, str]]:
    return {row["Id"]: (str(row.get("Description") or ""), str(row.get("StatDescription") or ""))
            for row in support10_data._table(folder, "ActiveSkills")}


def skill_text(skill: str) -> str:
    """The skill's own description in the export (ActiveSkills Description, by its Id); "" when it isn't there."""
    folder = _folder()
    try:
        return _skill_texts(folder).get(skill, ("", ""))[0] if folder else ""
    except (FileNotFoundError, OSError):
        return ""


@cache
def _own_lines(folder: str, skill: str) -> dict[str, str]:
    path = Path(folder) / "files" / _skill_texts(folder).get(skill, ("", ""))[1].lower()
    if path.suffix != ".csd" or not path.is_file():
        return {}
    raw, out = path.read_bytes(), {}
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
    for m in re.finditer(r'(?m)^\s*description\s+\d+ (\S+)[^"]*"([^"]*)"', text):
        out.setdefault(m.group(1), m.group(2))
    return out


def skill_line(skill: str, stat_set: str, stat: str) -> str:
    """The English line the skill's own text file (ActiveSkills StatDescription) gives `stat`, while `stat_set` carries that
    stat; else ""."""
    folder = _folder()
    try:
        return _own_lines(folder, skill).get(stat, "") if folder and flag(stat_set, stat, False) else ""
    except (FileNotFoundError, OSError):
        return ""


def trap_limit() -> float:
    """The base Trap Limit: KeywordPopups Trap "Your Trap Limit is N" (5 in 1.0.0; 7 from 1.0.1, its notes)."""
    return keyword_number("Trap", r"Your Trap \[Limit\] is (\d+)", 5.0)


def blade_limit(typed: float = 10.0) -> float:
    """The base Limit of Buried Blades (base_maximum_number_of_blade_pillars_allowed on the player's Blade: 10 in 1.0.0;
    12 from 1.0.1, its notes)."""
    return value("TriggeredBladePillarPlayer", "base_maximum_number_of_blade_pillars_allowed", typed)
