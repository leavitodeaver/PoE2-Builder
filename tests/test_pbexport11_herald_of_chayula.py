"""(PBEXPORT11, MAINRULE3's question, 20 Dec) In 1.0 Herald of Chayula is granted only (the Acolyte of Chayula's Herald
of the Dreamer), not a cut gem: the 1.0 export's SkillGems row has no crafting types / level and no UncutGems row names
it, and data10 reads it so (poe2db Herald_of_Chayula agrees: 'From' Herald of the Dreamer only). Pure (game data)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder import ROOT
from builder.pob import data10

GAME = ROOT / "data" / "game-27491293"


def _table(name: str) -> list:
    path = GAME / "tables" / f"{name}.json"
    if not path.is_file():
        pytest.skip(f"no {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_1_0_export_has_no_cut_herald_of_chayula():
    bases = _table("BaseItemTypes")
    herald = [i for i, row in enumerate(bases) if row.get("Name") == "Herald of Chayula"]
    ash = [i for i, row in enumerate(bases) if row.get("Id") == "Metadata/Items/Gems/SkillGemHeraldOfAsh"]
    assert herald and ash
    gems = {row["BaseItemType"]: row for row in _table("SkillGems")}
    assert gems[ash[0]]["CraftingTypes"] and gems[ash[0]]["CraftingLevel"]  # a cut gem, for contrast
    for index in herald:
        assert gems[index]["CraftingTypes"] == [] and gems[index]["CraftingLevel"] == 0
    assert not {row["BaseItemType"] for row in _table("UncutGems")} & set(herald)


def test_data10_reads_it_as_granted_only():
    live = GAME / "live.json"
    if not live.is_file():
        pytest.skip(f"no {live}")
    entry = json.loads(live.read_text(encoding="utf-8"))["gems"]["Herald of Chayula"]
    assert entry["status"].startswith("live")
    assert all(source.startswith("passive: Herald of the Dreamer") for source in entry["sources"])
    assert not data10.is_cut_gem(entry)
