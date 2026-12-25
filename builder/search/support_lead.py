"""(SEARCHB51, SEARCHB50's last finding) Whose supports the main support steps choose.

A search plans a build round one skill, its main group, and that group's supports get the time: the sweep, the rebuild, the first fill, the
open sockets, the last look. But the build may live off another gem. THE USER's Ice Shot request was delivered from a set-up built round
Skeletal Cleric, which deals no damage; Ice Shot, pressed beside it, dealt 87 to 99% of the DPS (the finish of POE2T37640) and went out with
one to three supports, while each of those steps tried its supports on the Cleric, where none of them could move the score.

So where the main group deals next to nothing and one other group of the player's deals most of the damage, those steps work on that group
(Gems.supports_group), and the main group takes its turn among the side groups. The rule reads the build as it stands: a main skill that
deals its share keeps its place, and one that comes to deal damage gets it back.

The damage of a group: PoB's Full DPS rows as the headline counts them (inner.dps_sources), each under the skill that deals it, and what our
own models add, under the skill they name as its owner (Objective.added_owners) or the one the source is named after.
POE2_SEARCH_SUPPORT_LEAD=0: the main group always, as before."""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from typing import Any

SILENT = 0.05  # (LOW, a search-effort setting: the main group's share of the damage up to which it "deals next to nothing")
MOST = 0.5  # (LOW, a search-effort setting: the share from which another group "deals most of the damage")


def on() -> bool:
    return os.environ.get("POE2_SEARCH_SUPPORT_LEAD", "1") != "0"


def full_rows(objective: Any, stats: dict) -> Iterator[tuple[dict, str | None, str | None, float]]:
    """(PoB's Full DPS row, its name, the skill dealing it, its DPS as the headline counts it): the entry and press scales on it, what the
    main skill's busy time takes off, no on-death entry."""
    from builder.search.models import number, press_key
    from builder.search.objective import busy_back, entry_count, pooled_dot_change

    scales = getattr(objective, "entry_scales", None) or {}
    presses = getattr(objective, "press_scales", None) or {}
    on_death = getattr(objective, "on_death", None) or set()
    for e in stats.get("SkillDPS") or []:
        name, source = e.get("name"), e.get("source") or e.get("name")
        if name in on_death or source in on_death:
            continue
        dps = number(e.get("dps")) * entry_count(e.get("count")) * scales.get(name, 1.0) * presses.get(
            press_key(name, e.get("source")), 1.0) - busy_back(objective, e)  # (MECHR50 row 1: dps()'s busy)
        dps += pooled_dot_change(objective, stats, e)  # (ROLES18: a held skill's plain DoT, as dps() takes it off)
        yield e, name, source, dps


def _key(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _names(group: dict) -> set[str]:
    return {_key(s.get("name")) for s in group.get("skills") or ()} | {
        _key(g.get("name")) for g in group.get("gems") or () if not g.get("support")} - {""}


def owner(groups: list[dict], *names: Any, loose: bool = False) -> int | None:
    """The index of the enabled group one of whose skills has one of these names, the main group first; `loose`: a source named after a
    skill ("Queens Procession Swarm")."""
    ordered = sorted((g for g in groups if g.get("enabled", True)), key=lambda g: not g.get("main"))
    for name in filter(None, map(_key, names)):
        for group in ordered:
            if name in _names(group):
                return group["index"]
    if loose:
        for name in filter(None, map(_key, names)):
            for group in ordered:
                if any(own and own in name for own in _names(group)):
                    return group["index"]
    return None


def dealt(build: Any, groups: list[dict]) -> dict[int | None, float]:
    """{group index: the DPS its skills deal}, None's what no group could be named for. {} outside Full DPS."""
    from builder.search.models import number

    objective, stats = getattr(build, "objective", None), getattr(build, "stats", None)
    if not stats or not getattr(objective, "full", False):
        return {}
    out: dict[int | None, float] = {}
    for _, name, source, dps in full_rows(objective, stats):
        if dps > 0:
            index = owner(groups, source, name)
            out[index] = out.get(index, 0.0) + dps
    owners = getattr(objective, "added_owners", None) or {}
    for part, dps in (objective.added_report() if callable(getattr(objective, "added_report", None)) else {}).items():
        who = {k: max(number(v), 0.0) for k, v in (owners.get(part) or {}).items()}
        whole = sum(who.values())
        for skill, share in ({k: v / whole for k, v in who.items()} if whole > 0 else {part: 1.0}).items():
            index = owner(groups, skill, loose=True)
            out[index] = out.get(index, 0.0) + max(number(dps), 0.0) * share
    return out


def leader(build: Any, groups: list[dict], main: dict | None, others: Callable[[], list[dict]]) -> dict | None:
    """The group of `others` (the player's to fill) that deals most of the damage while `main` deals next to nothing; None: `main` keeps
    its place."""
    if not on() or main is None:
        return None
    by = dealt(build, groups)
    total = sum(by.values())
    if total <= 0 or by.get(main["index"], 0.0) > SILENT * total:
        return None
    best = max(others(), key=lambda g: by.get(g["index"], 0.0), default=None)
    return best if best is not None and by.get(best["index"], 0.0) >= MOST * total else None
