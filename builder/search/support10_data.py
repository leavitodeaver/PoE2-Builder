"""(R10 GEMB1) The 11 Dec fill for the GEM2 lane's 1.0 supports: read each support gem straight from the newest exported
game files (data/game-<build>/), so when REL1 exports the 1.0 client the supports' stats, require lists and texts fill
in one step, with no hand copy.

Tables read (the export's JSON, same shapes in 0.5 and 1.0 exports: builder/data/gamefiles.py):
- BaseItemTypes (the gem's Name) -> SkillGems (BaseItemType, GemEffects, attribute percents, Tier)
- GemEffects (GrantedEffect, SupportText) -> GrantedEffects (Id, IsSupport, Allowed / Excluded ActiveSkillTypes,
  StatSet) -> GrantedEffectStatSets (ConstantStats + Values) and GrantedEffectStatSetsPerLevel (its level-1 row's
  AdditionalStats + Values, FloatStats + Values)
- Stats (stat ids), ActiveSkillType (type names: the same names PoB's SkillType uses), SupportGemFamily via
  GemEffects' family where present
- files/data/statdescriptions/gem_stat_descriptions.csd (each stat's English text)
Nothing here guesses a number: a support the export doesn't hold is MISSING (check_catalog raises), never 0 in silence.
"""

from __future__ import annotations

import json
import re
import time
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "data"


class MissingSupports(LookupError):
    """1.0 supports the newest export doesn't hold (names listed): the 11 Dec fill isn't complete."""


def newest_game_dir(root: Path = ROOT) -> Path:
    """The newest data/game-<build> folder (the highest build number; legality.py's rule, by number not string).
    (GEMR37, SEARCHB37's profile POE2T35002) The glob is cached per root and the root folder's modification stamp
    (adding or removing a game-* folder changes it): the search called this ~11,000 times a task at ~3.8 ms each.
    The stamp itself is re-read at most every STAMP_SECONDS (a stat costs ~0.2 ms on Windows)."""
    key = str(root)
    now = time.monotonic()
    held = _STAMPS.get(key)
    if held is None or now - held[0] > STAMP_SECONDS:
        root = Path(root)
        held = (now, root.stat().st_mtime_ns if root.exists() else -1)
        _STAMPS[key] = held
    return _newest_game_dir(key, held[1])


STAMP_SECONDS = 5.0  # (GEMR37: how stale newest_game_dir may be after a new export lands; a search-effort setting)
_STAMPS: dict[str, tuple[float, int]] = {}


@cache
def _newest_game_dir(root: str, stamp: int) -> Path:
    found = [p for p in Path(root).glob("game-*") if p.is_dir() and p.name[5:].isdigit() and (p / "tables").is_dir()]
    if not found:
        raise FileNotFoundError(f"no data/game-<build> export under {root}")
    return max(found, key=lambda p: int(p.name[5:]))


@cache
def _table(folder: str, name: str) -> list[dict]:
    return json.loads((Path(folder) / "tables" / f"{name}.json").read_text(encoding="utf-8"))


@cache
def _descriptions(folder: str) -> dict[str, str]:
    """{stat id: its first English text} from gem_stat_descriptions.csd (single-stat blocks; others by their first)."""
    path = Path(folder) / "files" / "data" / "statdescriptions" / "gem_stat_descriptions.csd"
    if not path.exists():
        return {}
    raw = path.read_bytes()
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
    out: dict[str, str] = {}
    for block in text.split("description")[1:]:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        head = lines[0].split()
        if not head or not head[0].isdigit():
            continue
        stats = head[1:1 + int(head[0])]
        said = next((m.group(1) for ln in lines[1:] if (m := re.search(r'"(.*?)"', ln))), "")
        for stat in stats:
            out.setdefault(stat, said)
    return out


@cache
def _levels(folder: str) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for row in _table(folder, "GrantedEffectStatSetsPerLevel"):
        out.setdefault(row.get("StatSet"), []).append(row)
    return out


@cache
def _by_name(folder: str) -> dict[str, dict]:
    items = {row["_index"]: row for row in _table(folder, "BaseItemTypes")}
    out = {}
    for gem in _table(folder, "SkillGems"):
        item = items.get(gem.get("BaseItemType"))
        if item and item.get("Name"):
            out.setdefault(item["Name"], gem)
    return out


def support_row(name: str, folder: Path | None = None) -> dict | None:
    """The support gem `name` as the export holds it, or None: {name, grantedEffectId, stats {id: value} (constant +
    level-1 additional + float), texts {id: text}, require / exclude (ActiveSkillType names, the game's order and its
    AND / OR / NOT tokens), supportText, tier, reqStr / reqDex / reqInt (percent), build}."""
    folder = str(folder or newest_game_dir())
    gem = _by_name(folder).get(name)
    if gem is None:  # (GAP4) a 0.5 name the 1.0 export holds under its new name (renames_1_0.yaml: identity renames)
        from builder import renames10

        gem = _by_name(folder).get(renames10.new_name(name) or "")
    if gem is None:
        return None
    effects, granted = _table(folder, "GemEffects"), _table(folder, "GrantedEffects")
    sets, stats = _table(folder, "GrantedEffectStatSets"), _table(folder, "Stats")
    kinds = {row["_index"]: row["Id"] for row in _table(folder, "ActiveSkillType")}
    for index in gem.get("GemEffects") or []:
        effect = effects[index]
        ge = granted[effect["GrantedEffect"]] if effect.get("GrantedEffect") is not None else None
        if not ge or not ge.get("IsSupport"):
            continue
        values: dict[str, float] = {}
        statset = sets[ge["StatSet"]] if ge.get("StatSet") is not None else {}
        for stat, value in zip(statset.get("ConstantStats") or [], statset.get("ConstantStatsValues") or []):
            values[stats[stat]["Id"]] = value
        levels = _levels(folder).get(ge.get("StatSet"), [])
        first = min(levels, key=lambda r: r.get("GemLevel") or 0) if levels else {}
        for key, vals in (("AdditionalStats", "AdditionalStatsValues"), ("FloatStats", "FloatStatsValues")):
            for stat, value in zip(first.get(key) or [], first.get(vals) or []):
                values.setdefault(stats[stat]["Id"], value)
        texts = _descriptions(folder)
        return {"name": name, "grantedEffectId": ge["Id"], "stats": values,
                "texts": {s: texts.get(s, "") for s in values},
                "require": [kinds.get(t, str(t)) for t in ge.get("AllowedActiveSkillTypes") or []],
                "exclude": [kinds.get(t, str(t)) for t in ge.get("ExcludedActiveSkillTypes") or []],
                "supportText": effect.get("SupportText") or "", "tier": gem.get("Tier"),
                "reqStr": gem.get("StrengthRequirementPercent", 0), "reqDex": gem.get("DexterityRequirementPercent", 0),
                "reqInt": gem.get("IntelligenceRequirementPercent", 0), "build": Path(folder).name}
    return None


def catalog_names() -> list[str]:
    """The GEM2 lane's 67 new 1.0 supports (builder/preview/supports_gem2.json's catalog)."""
    from builder.preview import _gem2_file

    return [row["name"] for row in _gem2_file()["catalog"]]


def fill(names: list[str] | None = None, folder: Path | None = None) -> dict[str, dict | None]:
    """{name: support_row or None} for the catalog (or `names`) from the newest export."""
    return {name: support_row(name, folder) for name in (names or catalog_names())}


def check_catalog(names: list[str] | None = None, folder: Path | None = None) -> dict[str, dict]:
    """The filled rows, or MissingSupports naming every support the export doesn't hold (loud, never a silent 0)."""
    got = fill(names, folder)
    missing = sorted(n for n, row in got.items() if row is None)
    if missing:
        raise MissingSupports(f"{len(missing)} of {len(got)} 1.0 supports are not in "
                              f"{Path(folder or newest_game_dir()).name}: {', '.join(missing)}")
    return got  # type: ignore[return-value]


def is_1_0_export(folder: Path | None = None) -> bool:
    """Whether the newest export holds 1.0 content: any of the catalog's new supports is in it. (GEMR37) Cached per
    folder: an export folder's tables don't change under a running process."""
    return _is_1_0_export(str(folder or newest_game_dir()))


@cache
def _is_1_0_export(folder: str) -> bool:
    return any(row is not None for row in fill(folder=Path(folder)).values())


# --- the 1.0 rows, filled: support10's constants and the preview layer's install rows ---------------------------------
def game_value(name: str, pattern: str, default: float, folder: Path | None = None) -> tuple[float, str]:
    """(value, source) of support `name`'s stat matching `pattern` (a regex over stat ids, by meaning) in the newest
    export; `default` (the provisional constant) with 'provisional' when the gem or the stat isn't there. Exactly one
    matching stat is required: two make it ambiguous, said, and the default stands."""
    try:
        row = support_row(name, folder)
    except FileNotFoundError:
        row = None
    if row is None:
        return default, "provisional (not in the newest export)"
    hits = [(s, v) for s, v in row["stats"].items() if re.search(pattern, s)]
    if len(hits) != 1:
        return default, (f"provisional ({row['build']}: {len(hits)} stats match {pattern!r}: "
                         f"{', '.join(s for s, _ in hits) or 'none'})")
    return float(hits[0][1]), f"{row['build']} {hits[0][0]}"


@cache
def _support_levels(folder: str, name: str) -> dict[int, dict[str, float]]:
    """{gem level: {stat id: value}} (constant + that level's additional / float stats) of support `name`'s granted
    effect in the export at `folder`; {} when it isn't there."""
    row = support_row(name, Path(folder))
    if row is None:
        return {}
    granted = {g["Id"]: g for g in _table(folder, "GrantedEffects")}
    ge = granted.get(row["grantedEffectId"]) or {}
    sets, stats = _table(folder, "GrantedEffectStatSets"), _table(folder, "Stats")
    statset = sets[ge["StatSet"]] if ge.get("StatSet") is not None else {}
    const = {stats[s]["Id"]: v for s, v in zip(statset.get("ConstantStats") or [], statset.get("ConstantStatsValues") or [])}
    out: dict[int, dict[str, float]] = {}
    for level_row in _levels(folder).get(ge.get("StatSet"), []):
        values = dict(const)
        for key, vals in (("AdditionalStats", "AdditionalStatsValues"), ("FloatStats", "FloatStatsValues")):
            for stat, value in zip(level_row.get(key) or [], level_row.get(vals) or []):
                values[stats[stat]["Id"]] = value
        out[int(level_row.get("GemLevel") or 0)] = values
    return out


def support_level_stats(name: str, level: float, folder: Path | None = None) -> tuple[dict[str, float], str]:
    """({stat id: value}, source) of support `name` at gem `level` (rounded, held within the levels the export lists) in
    the newest export, or ({}, why) when it doesn't hold the gem (GAP4: Vanguard's 1.0 table by level)."""
    try:
        folder = str(folder or newest_game_dir())
        table = _support_levels(folder, name)
    except (FileNotFoundError, OSError, KeyError, IndexError, ValueError):
        return {}, "the export couldn't be read"
    if not table:
        return {}, f"{name} isn't in {Path(folder).name}"
    want = min(max(int(round(level or 1)), min(table)), max(table))
    at = max((lv for lv in table if lv <= want), default=min(table))
    return table[at], f"{Path(folder).name} {name} level {at}"


def preview_row(row: dict) -> dict:
    """A support_row as a preview gem row (builder/preview/gems.json's shape): every stat PoB's data maps is scored by
    PoB itself; the rest wait for our models (named in not_modelled)."""
    slug = re.sub(r"[^A-Za-z0-9]", "", row["name"])
    reqs = {"str": row["reqStr"], "dex": row["reqDex"], "int": row["reqInt"]}
    return {"name": row["name"], "grantedEffectId": f"Export{row['grantedEffectId']}",
            "id": f"Metadata/Items/Gems/Export/SupportGem{slug}", "gemType": "Support", "support": True,
            "tags": ["support"], "tagString": "Support", "skillTypes": [], "families": [slug],
            "reqStr": reqs["str"], "reqDex": reqs["dex"], "reqInt": reqs["int"], "tier": row.get("tier") or 1,
            "description": row["supportText"] + " (1.0, from the game export)",
            "model": {"manaMultiplier": 0, "requireSkillTypes": row["require"], "excludeSkillTypes": row["exclude"],
                      "constantStats": [[s, v] for s, v in row["stats"].items()]},
            "assumptions": [f"read from {row['build']} (support10_data.support_row); cost multiplier not read: 100%"],
            "not_modelled": [f"{s}: {t or '(no text)'}" for s, t in row["texts"].items()],
            "sources": [f"game export {row['build']}: GrantedEffects {row['grantedEffectId']}"],
            "confidence": "HIGH (game files); effects PoB doesn't map: not counted"}


@cache
def pob_skill_types() -> frozenset[str]:
    """PoB's SkillType names (its Data/Global.lua `SkillType = { Name = N, ... }`), so an export row whose require /
    exclude list names a type PoB lacks is never installed (the preview installer stops on an unknown type, which
    would take every preview gem down with it)."""
    from builder.pob.engine import POB_DIR

    text = (Path(POB_DIR) / "src" / "Data" / "Global.lua").read_text(encoding="utf-8", errors="replace")
    body = text[text.index("SkillType = {"):]
    body = body[:body.index("}")]
    return frozenset(re.findall(r"^\s*(\w+)\s*=\s*\d+", body, re.M))


@cache
def export_rows() -> tuple[dict, ...]:
    """Preview rows for the catalog's supports the newest export holds and the GEM2 rows don't install by hand (on the
    0.5 exports: none). A row naming a skill type PoB lacks is left out (said in check_catalog's caller's note)."""
    from builder.preview import _gem2_file

    try:
        folder = newest_game_dir()
    except FileNotFoundError:
        return ()
    by_hand = {row["name"] for row in _gem2_file()["gems"]}
    known = pob_skill_types()
    out = []
    for name in catalog_names():
        if name in by_hand:
            continue
        row = support_row(name, folder)
        if row is None or not set(row["require"]) | set(row["exclude"]) <= known:
            continue
        out.append(preview_row(row))
    return tuple(out)
