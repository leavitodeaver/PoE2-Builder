"""U339 (FIX1's open point): every Runemastered version of Waistgate, Eventide Petals and Runeseeker's Call is offered with its own lines."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.search import base_variants

BASES = {"Heavy Belt", "Runemastered Heavy Belt", "Veridical Chain", "Runemastered Veridical Chain", "Runic Fork", "Runemastered Runic Fork"}
HEAD = "Base Variant: Regular Base\nBase Variant: Runemastered\nSelected Base Variant: 1\n"
TEXTS = {
    "Waistgate": "Rarity: UNIQUE\nWaistgate\nHeavy Belt\nCharm Slots: 2\n" + HEAD
    + "{base:2}Runemastered Heavy Belt\n{base:1}Heavy Belt\nLevelReq: 50\nImplicits: 3\n{base:1,2}{range:0.5}Has (1-3) Charm Slot\n"
      "{base:1,2}{range:0.5}(20-30)% increased Stun Threshold\n{base:2}{range:1}Flasks gain (0.5-1) charges per Second\n"
      "{range:0.5}+(50-80) to maximum Life\nLife and Mana Flasks can be equipped in either slot",
    "Eventide Petals": "Rarity: UNIQUE\nEventide Petals\nVeridical Chain\n" + HEAD
    + "{base:1}Veridical Chain\n{base:2}Runemastered Veridical Chain\nLevelReq: 55\nImplicits: 3\n"
      "{range:0.5}Grants Skill: Level (1-20) Midnight Zenith\n{base:1}{range:0.5}+(30-40) to maximum Runic Ward\n"
      "{tags:runic_ward}{base:2}{range:1}(15-20)% increased maximum Runic Ward\n{range:0.5}(30-50)% increased Critical Hit Chance",
    "Runeseeker's Call": "Rarity: UNIQUE\nRuneseeker's Call\nRunic Fork\n" + HEAD
    + "{base:1}Runic Fork\n{base:2}Runemastered Runic Fork\nQuality: 20\nLevelReq: 65\nImplicits: 2\n"
      "{range:0.5}Grants Skill: Level (1-20) The Stars Answer\n{tags:runic_ward}{base:2}+300 to maximum Runic Ward\n"
      "Only Runes can be Socketed in this item",
}
OWN = {  # {unique: each version's own line, in the game's order}
    "Waistgate": ["Life Recovery from Flasks also applies to Runic Ward", "increased Runic Ward Regeneration Rate",
                  "Runic Ward recovery can Overflow maximum Runic Ward", "Flasks gain (0.5-1) charges per Second"],
    "Eventide Petals": ["+(2-3)% to Maximum Cold Resistance", "+(1-2) to Level of all Cold Skills", "increased maximum Runic Ward"],
    "Runeseeker's Call": ["to fire 2 additional Projectiles", "increased Mana Regeneration Rate", "+300 to maximum Runic Ward"],
}


def copies(name):
    raw = TEXTS[name]
    return base_variants.offered_copies({"name": name, "base": raw.split("\n")[2], "raw": raw}, BASES)


@pytest.mark.parametrize("name", list(TEXTS))
def test_each_version_is_offered_with_its_own_line_alone(name):
    got = copies(name)
    assert len(got) == len(OWN[name]) == base_variants.ANVIL_VERSIONS[(name, got[0]["base"])]
    for i, copy in enumerate(got):
        assert [own in copy["raw"] for own in OWN[name]] == [j == i for j in range(len(got))], copy["row"]
        lines = copy["raw"].split("\n")
        at = next(k for k, line in enumerate(lines) if line.startswith("Implicits: "))
        count = int(lines[at].split(": ")[1])
        first = {"Waistgate": "Life", "Eventide Petals": "Critical", "Runeseeker's Call": "Only Runes"}[name]  # the first line that is no implicit
        assert first in lines[at + 1 + count] and first not in "".join(lines[at + 1:at + 1 + count]).replace("Life Recovery", "")
        assert "Selected Base Variant: 2" in lines and copy["versions"] == len(got) and copy["anvil"]
    assert len({c["row"] for c in got}) == len(got)


def test_the_amulet_keeps_its_flat_runic_ward_once():
    """Two versions have the line on their own row; the third keeps the plain amulet's (U348: an upgrade keeps the old base's line)."""
    active = lambda raw: "\n".join(line for line in raw.split("\n") if "{base:1}" not in line)
    for copy in copies("Eventide Petals"):
        assert active(copy["raw"]).count("+(30-40) to maximum Runic Ward") == 1, copy["row"]


def test_every_versions_line_stands_at_its_middle_roll():
    assert not any("{range:1}" in c["raw"] for name in TEXTS for c in copies(name))


def test_the_rows_are_the_games():
    """The ids and the stats behind the lines, where the game's tables are on this PC."""
    tables = Path(__file__).resolve().parents[1] / "data" / "game-27643583" / "tables"
    if not (tables / "BaseItemTypes.json").exists() or not (tables / "Mods.json").exists():
        pytest.skip("no game tables 27643583")
    bases = {b["Id"].split("/")[-1]: b for b in json.loads((tables / "BaseItemTypes.json").read_text(encoding="utf-8"))}
    mods = json.loads((tables / "Mods.json").read_text(encoding="utf-8"))
    for name in TEXTS:
        spec = base_variants.ROWS[name]
        stem = spec["rows"][0]["id"][:-1]
        assert sorted(i for i in bases if i.startswith(stem)) == [r["id"] for r in spec["rows"]]
        for row in spec["rows"]:
            assert bases[row["id"]]["Name"] == spec["base"]
            own = [mods[m]["Id"] for m in bases[row["id"]]["Implicit_Mods"]]
            assert len([m for m in own if "Verisium" in m]) == 1, own
