"""The 1.0 rename alias table (R10 REL1): old (0.5) <-> new (1.0) names from builder/data/renames_1_0.yaml.

Every lane that keys a table on a skill / support / unique / node / base name matches BOTH names (R10_COMMON rule 5):
    from builder import renames10
    if renames10.same(name, "Mirage Archer"): ...          # true for "Mirage Archer" and "Projected Mirage"
    renames10.names("Ambush")                               # {"Ambush", "Find Weakness"}
    renames10.current("Mirage Archer")                      # "Projected Mirage" under 1.0 rules, the 0.5 name under POE2_RULES=0.5
Lookups ignore case and a trailing " Support". Unknown names come back as themselves.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from builder import rules10

TABLE_FILE = Path(__file__).parent / "data" / "renames_1_0.yaml"


def _key(name: str) -> str:
    text = " ".join(str(name).split()).casefold()
    if text.endswith(" support"):
        text = text[: -len(" support")]
    return text


@lru_cache(maxsize=1)
def entries() -> tuple[dict, ...]:
    """The rename rows (old, new, kind, line, ...), as written in the YAML."""
    data = yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))
    return tuple(data["renames"])


@lru_cache(maxsize=1)
def merged() -> tuple[dict, ...]:
    """Gems that stop dropping and copy another gem's benefit (not renames; never in the old<->new lookup)."""
    data = yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))
    return tuple(data.get("merged") or ())


@lru_cache(maxsize=1)
def _maps() -> tuple[dict, dict]:
    to_new: dict[str, str] = {}
    to_old: dict[str, str] = {}
    for row in entries():
        old_key, new_key = _key(row["old"]), _key(row["new"])
        if old_key in to_new or new_key in to_old:
            raise ValueError(f"renames_1_0.yaml: duplicate rename for {row['old']!r} / {row['new']!r}")
        to_new[old_key] = row["new"]
        to_old[new_key] = row["old"]
    return to_new, to_old


def new_name(old: str) -> str | None:
    """The 1.0 name of a renamed 0.5 name, else None."""
    return _maps()[0].get(_key(old))


def old_name(new: str) -> str | None:
    """The 0.5 name of a renamed 1.0 name, else None."""
    return _maps()[1].get(_key(new))


def names(name: str) -> set[str]:
    """The name with its other-patch twin (old and new), as written in the table; just {name} if never renamed."""
    out = {name}
    for other in (new_name(name), old_name(name)):
        if other:
            out.add(other)
    return out


def same(a: str, b: str) -> bool:
    """True if a and b name the same thing in 0.5 or 1.0 (case-insensitive)."""
    keys = {_key(n) for n in names(b)}
    return _key(a) in keys


def current(name: str) -> str:
    """The name under the rules in force: the 1.0 name (rules10.on()) or the 0.5 name (POE2_RULES=0.5)."""
    if rules10.on():
        return new_name(name) or name
    return old_name(name) or name
