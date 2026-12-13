"""(UI9; the manager 22:50, THE USER 10 Dec: "apply the same rules for searching skills, supports, gear, whatever. every
search box") The text each picker entry can be found by besides its name, so "crit chance" finds the uniques, supports
and skills that give Critical Hit Chance, not only those named so.

- skills and supports: the gem's description (the game's ActiveSkills / GemEffects text, else PoB's), its tags, and the
  lines its stats show in game: every stat of its granted effect's stat sets (implicit, constant, per level; ignored
  ones out: builder.ledger.coverage.game_set_stats) put through the game's own English stat descriptions (.csd), a
  number's place shown as '#' ("Supported Skills have #% more Critical Hit Chance"). A stat with no description is
  hidden in game and isn't searched.
- uniques: every line of every version (PoB's unique text, its header lines out; 'Grants Skill: ...' kept).
- augments (runes, soul cores, idols, talismans...): every line they give in any slot (PoB's runes.json).

Compact: one string per name, lines joined by " · ", repeats dropped. (UI10; UIBREAK3 F35) Lines read as shown: real
numbers kept (a unique's "+(20-30)% to Fire Resistance", a rune's "+5 ...", so '+5' finds them), a description's
placeholder shown as '#' ('{0:+d}' as '+#'), the skill panel's 'Label@{0}' lines as 'Label: #', a description's
literal backslash-n as a space (they showed raw in the picker's 'why' line). Built once
per server and served by GET /api/search_text (separate from /api/options so the form's first draw doesn't wait for
the .csd reading).
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

SEP = " · "
# the files a gem's stats are described in, in the game's own order of lookup (a later one doesn't replace an earlier
# one's description of the same stat)
CSD_FILES = ("active_skill_gem_stat_descriptions.csd", "gem_stat_descriptions.csd", "skill_stat_descriptions.csd",
             "meta_gem_stat_descriptions.csd", "stat_descriptions.csd")

_BLOCK = re.compile(r"^description[^\n]*\n\t(\d+) ([^\n]+)\n\t(\d+)\n((?:\t\t[^\n]*\n)+)", re.M)
_QUOTED = re.compile(r'"([^"]*)"')
_PLACEHOLDER = re.compile(r"\{[^}]*\}")
_SIGNED = re.compile(r"\{\d*:\+d\}")  # (UI10; F35) a signed number's place: '+#'


_MARKUP = re.compile(r"\[([^\]|]*)\|([^\]]*)\]")
_WORD = re.compile(r"\[([^\]]*)\]")
# PoB's unique-text header lines (not lines the item gives)
_HEADER = re.compile(r"^(?!Grants Skill:)[A-Z][A-Za-z ]*:")  # "League: ...", "Variant: Pre", "Implicits: 1", "Armour: 500"...
# (UI10; AUDIT76's NIT) but 'Grants Skill: ...' is a line the item gives: a unique is found by its granted skill
# (UI11; UIBREAK3's F35 re-test) PoB's line modifiers in front of a unique's line ('{variant:1,2}', '{range:0.5}',
# '{tags:life,mana}', '{enchant}', '{base:2}', ...): not shown in game; left in, compact made each a '#'
_POB_PREFIX = re.compile(r"^(?:\{[a-z]+(?::[^}]*)?\})+")


def compact(line: str) -> str:
    """A line as shown (GGG's [Key|Shown] markup -> Shown): its numbers kept, a placeholder as '#' ('+#' signed), the
    skill panel's 'Label@{0}' as 'Label: #', a literal backslash-n (and a line break) as a space. (UI10; UIBREAK3 F35:
    the numbers were cut, '\\n' and '@' showed raw in the picker's 'why' line)"""
    text = _WORD.sub(lambda m: m.group(1), _MARKUP.sub(lambda m: m.group(2), line))
    text = text.replace("\\n", " ").replace("\n", " ")
    text = _SIGNED.sub("+#", text)
    text = _PLACEHOLDER.sub("#", text)
    if "@" in text:  # the skill panel's label@value
        label, _, value = text.partition("@")
        text = f"{label.strip()}: {value.strip()}" if value.strip() else label
    return re.sub(r"\s+", " ", text).strip(" ,.")


def read_templates(folder: Path) -> dict[str, str]:
    """stat id -> its first English description line (the shown text, markup kept: the page's matcher reads it)."""
    out: dict[str, str] = {}
    for name in CSD_FILES:
        path = folder / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        for match in _BLOCK.finditer(text):
            ids = match.group(2).split()
            first = _QUOTED.search(match.group(4))
            if not first:
                continue
            for stat in ids:
                out.setdefault(stat, first.group(1))
    return out


def _join(lines) -> str:
    seen: list[str] = []
    for line in lines:
        line = compact(line) if line else ""
        if line and line not in seen:
            seen.append(line)
    return SEP.join(seen)


def build(data, lore_index: dict, tables: Path | None) -> dict[str, dict[str, str]]:
    """{list key: {name: search text}} for skills, supports, uniques and augments."""
    from builder.ledger.coverage import game_set_stats

    templates = read_templates(tables.parent / "files" / "data" / "statdescriptions") if tables is not None else {}
    sets = game_set_stats(tables) if tables is not None else {}
    out: dict[str, dict[str, str]] = {"skills": {}, "supports": {}, "uniques": {}, "augments": {}}

    def gem_text(gem: dict) -> str:
        entry = lore_index.get("gem", {}).get(gem["name"].lower()) or {}
        stats = [s for _, ids in sets.get(gem.get("grantedEffectId") or "", []) for s in ids]
        lines = [entry.get("text") or gem.get("description") or "", entry.get("short") or "",
                 gem.get("tagString") or "", *(templates.get(s, "") for s in stats)]
        return _join(lines)

    by_name = {g["name"]: g for g in data.gems if g.get("name")}
    for key, names in (("skills", data.active_skills), ("supports", data.supports)):
        for name in names:
            gem = by_name.get(name)
            if gem:
                out[key][name] = gem_text(gem)
    raw = {}
    for unique in data.uniques:  # every version's lines (PoB's text: the name, the base, then headers and lines)
        if unique.get("name"):
            raw.setdefault(unique["name"], []).extend(
                _POB_PREFIX.sub("", ln.strip()) for ln in (unique.get("raw") or "").splitlines()[2:]
                if ln.strip() and not _HEADER.match(ln.strip()))
    for name in data.unique_names:
        out["uniques"][name] = _join(raw.get(name, []))
    runes = {r["name"]: r for r in data.runes if r.get("name")}
    for name in data.augments:
        rune = runes.get(name)
        if rune:
            out["augments"][name] = _join(_rune_lines(rune.get("slots") or {}))
    return {key: {k: v for k, v in names.items() if v} for key, names in out.items()}


def _rune_lines(node) -> list[str]:
    """Every line a rune gives in any slot (the digit-keyed strings of PoB's runes.json, bonded lines too)."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and key.isdigit():
                found.append(value)
            elif isinstance(value, dict):
                found.extend(_rune_lines(value))
    return found


_lock = threading.Lock()
_cache: dict[int, dict] = {}


def cached(data, lore_index: dict, tables: Path | None) -> dict[str, dict[str, str]]:
    with _lock:
        if id(data) not in _cache:
            _cache[id(data)] = build(data, lore_index, tables)
        return _cache[id(data)]
