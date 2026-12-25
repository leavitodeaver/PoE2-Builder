"""The 1.0 rename alias table (R10 REL1): old (0.5) <-> new (1.0) names from builder/data/renames_1_0.yaml.

Every lane that keys a table on a skill / support / unique / node / base name matches BOTH names (R10_COMMON rule 5):
    from builder import renames10
    if renames10.same(name, "Mirage Archer"): ...          # true for "Mirage Archer" and "Projected Mirage"
    renames10.names("Ambush")                               # {"Ambush", "Find Weakness"}
    renames10.current("Mirage Archer")                      # "Projected Mirage" under 1.0 rules, the 0.5 name under POE2_RULES=0.5
Lookups ignore case and a trailing " Support". Unknown names come back as themselves.

same() / names() are for tables keyed by what a gem DOES, so a rename the table flags `behaviour: changed` (the crossbow
pair, Ambush, Blind I / II, Thrill of the Kill, the reworked uniques, ...; AUDIT65 A65-7) is NOT merged: a behaviour table
must not carry a 0.5 model to such a row, the owning lane re-models it from the 1.0 line. Gem identity (imports, offers,
exclusion lists) passes behaviour=False. new_name() / old_name() / current() are always identity.
A rename flagged `category: changed` (Eternal Flame III -> Inferno, line 1243) left its old support category: a
legality table (one support per category, exclusion lists) asks category_changed() and never merges across it.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from builder import rules10

TABLE_FILE = Path(__file__).parent / "data" / "renames_1_0.yaml"


@lru_cache(maxsize=65536)  # (PERF193: the same few thousand names, 415,000 times in a 40 s piece of a search)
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
def deleted() -> dict[str, dict]:
    """Gems the 1.0 login deletes (Catharsis, Volatility): name -> row (line, text). Never renames."""
    data = yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))
    return {row["name"]: row for row in data.get("deleted") or ()}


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


@lru_cache(maxsize=1)
def _changed() -> frozenset[str]:
    return frozenset(k for row in entries() if row.get("behaviour") == "changed"
                     for k in (_key(row["old"]), _key(row["new"])))


def behaviour_changed(name: str) -> dict | None:
    """The rename row if `name` (either side) is a rename flagged behaviour: changed, else None."""
    key = _key(name)
    if key not in _changed():
        return None
    return next(row for row in entries() if key in (_key(row["old"]), _key(row["new"])))


def category_changed(name: str) -> dict | None:
    """The rename row if `name` (either side) is a rename flagged category: changed (its support category / family moved
    with the name), else None."""
    key = _key(name)
    return next((row for row in entries() if row.get("category") == "changed"
                 and key in (_key(row["old"]), _key(row["new"]))), None)


def names(name: str, behaviour: bool = True) -> set[str]:
    """The name with its other-patch twin (old and new), as written in the table; just {name} if never renamed, and
    (behaviour=True, the default) if the rename changed what it does. behaviour=False: gem identity (imports)."""
    out = {name}
    if behaviour and _key(name) in _changed():
        return out
    for other in (new_name(name), old_name(name)):
        if other:
            out.add(other)
    return out


def same(a: str, b: str, behaviour: bool = True) -> bool:
    """True if a and b name the same thing in 0.5 or 1.0 (case-insensitive). behaviour=True (the default): a rename
    flagged behaviour: changed is not the same thing; behaviour=False: gem identity (imports)."""
    keys = {_key(n) for n in names(b, behaviour)}
    return _key(a) in keys


def current(name: str) -> str:
    """The name under the rules in force: the 1.0 name (rules10.on()) or the 0.5 name (POE2_RULES=0.5)."""
    if rules10.on():
        return new_name(name) or name
    return old_name(name) or name


# --- item bases (GAP4) ---------------------------------------------------------------------------------------------------
# 1.0 renames 62 item bases (builder/data/base_renames_1_0.json, written by tools/base_renames_10.py from the two exports'
# BaseItemTypes, keyed on the base's Id). Not in the alias table above on purpose: 1.0 SWAPS names (Enlightened Robe <->
# Arcane Raiment, Greatbow <-> Double Limb Bow, the traps and foci) and moves an old name to another base (Falchion), so
# same() / names() would merge two different bases. base_name_10 maps one way, once: a 0.5 base name to the 1.0 name of the
# same base. Applied only where the name meets PoB's data, under the 1.0 rules with PoB's 1.0 data active
# (models.pob_data_05() False): 0.5, and 1.0 rules over PoB's 0.5 data, keep the 0.5 names that data holds.
BASE_TABLE_FILE = Path(__file__).parent / "data" / "base_renames_1_0.json"


@lru_cache(maxsize=1)
def base_renames() -> dict[str, str]:
    """{0.5 base name: 1.0 base name} (the table above)."""
    import json

    doc = json.loads(BASE_TABLE_FILE.read_text(encoding="utf-8"))
    return {old: row["new"] for old, row in doc["renames"].items()}


def base_names_10() -> bool:
    """Whether base names are 1.0's: the 1.0 rules with PoB's 1.0 data active."""
    from builder.search import models

    return rules10.on() and not models.pob_data_05()


def base_name_10(name: str) -> str:
    """`name` (a base) as the active PoB data names it: its 1.0 name under base_names_10(), else as given. A name the
    table doesn't hold (unchanged, new in 1.0, or already 1.0's) comes back as itself."""
    if not name or not base_names_10():
        return name
    return base_renames().get(name, name)
