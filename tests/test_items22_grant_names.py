"""ITEMS22 (16 Dec 2026; PARSE9's POE2T29790 / 29791): a unique's "Grants Skill" line grants something in PoB only when it
names the key PoB's ModParser builds gemIdLookup from: the gem's name, or its baseTypeName when the granted effect is
flagged fromItem (ModParser 2191-2197). Ashcaller wrote "Spirits of Ngamahu" (the baseTypeName; the gem is "Spirit of
Ngamahu", no fromItem) and PoB granted nothing. Every grant line in the tool's own unique data (preview/uniques.json,
tool_uniques.json) is held to that key here. Real-PoB sweep of every grant line the search sends: POE2T29328. Pure."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from builder.data import tool_uniques

ROOT = Path(__file__).resolve().parents[1]
GRANT = re.compile(r"^(?:\{[^}]*\})*Grants? Skill: (?:Level \S+ )?(.+?)\s*$", re.M)
# Lines the game words otherwise, read through the ledger's rewrite (ledger/entries/items-items12.yaml
# granted-items12-load-graven-stakes: corrected_raw adds "Grants Skill: Level N Graven Stakes")
LEDGER_REWRITTEN = {"Load Graven Stakes"}


def _pob_keys() -> set[str]:
    overlay = ROOT / "data" / "pob-data-1_0"
    current = (overlay / "current.txt").read_text(encoding="utf-8").strip() if (overlay / "current.txt").is_file() else ""
    data = overlay / current / "Data"
    if not current or not (data / "Gems.lua").is_file():
        pytest.skip("no PoB 1.0 data overlay")
    from_item = set()
    for f in (data / "Skills").glob("*.lua"):
        for m in re.finditer(r'^skills\["([^"]+)"\] = \{(.*?)^\}', f.read_text(encoding="utf-8"), re.S | re.M):
            if re.search(r"^\tfromItem = true", m.group(2), re.M):
                from_item.add(m.group(1))
    keys = set()
    gems = (data / "Gems.lua").read_text(encoding="utf-8")
    for m in re.finditer(r'\n\t\["[^"]+"\] = \{\n\t\tname = "([^"]+)",\n(?:\t\tbaseTypeName = "([^"]+)",\n)?(.*?)\n\t\}', gems, re.S):
        effect = re.search(r'grantedEffectId = "([^"]+)"', m.group(3))
        name, base = m.group(1), m.group(2)
        keys.add((base if effect and effect.group(1) in from_item and base else name).lower())
    return keys


def _grant_lines() -> dict[str, str]:
    found = {}
    preview = json.loads((ROOT / "builder" / "preview" / "uniques.json").read_text(encoding="utf-8"))
    rows = preview if isinstance(preview, list) else list(preview.get("uniques", preview.values()))
    for row in [r for r in rows if isinstance(r, dict)] + list(tool_uniques()):
        for key in ("raw", "raw_1_0"):
            for m in GRANT.finditer(row.get(key) or ""):
                found.setdefault(m.group(1), row.get("name"))
    return found


def test_every_tool_grant_names_a_pob_gem_key():
    keys = _pob_keys()
    lines = _grant_lines()
    assert lines, "no grant lines read"
    bad = {skill: name for skill, name in lines.items()
           if skill.lower().replace(" skill", "") not in keys and skill not in LEDGER_REWRITTEN}
    assert not bad, bad


def test_ashcaller_grants_the_spirit_gem():
    lines = _grant_lines()
    assert lines.get("Spirit of Ngamahu") == "Ashcaller" and "Spirits of Ngamahu" not in lines
    assert "spirit of ngamahu" in _pob_keys() and "spirits of ngamahu" not in _pob_keys()


def test_keelhaul_has_one_geyser_grant(monkeypatch):
    """AUDIT100 A67-397 (an OVERCOUNT): Keelhaul's 1.0 text carries ONE Geyser grant, UNIQUE_LINES_10's "Level (1-20)"
    (the level follows the item level live: ITEMS22 trade5.json), and an added grant of a skill the text already grants
    at another level isn't added again."""
    from builder.search import unique_lines10

    monkeypatch.delenv("POE2_RULES", raising=False)
    entry = next(u for u in json.loads((ROOT / "builder" / "data" / "tool_uniques.json").read_text(encoding="utf-8"))
                 ["uniques"] if u["name"] == "Keelhaul")
    raw = unique_lines10.unique_lines_10({"name": "Keelhaul", "raw": entry["raw_1_0"]})["raw"]
    assert [l for l in raw.splitlines() if "Geyser" in l and "Grants" in l] == ["Grants Skill: Level (1-20) Geyser"]
    doubled = unique_lines10.unique_lines_10({"name": "Keelhaul", "raw": entry["raw_1_0"] + "Grants Skill: Level 1 Geyser\n"})
    assert sum("Grants Skill" in l for l in doubled["raw"].splitlines()) == 1
