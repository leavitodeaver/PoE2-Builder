"""ITEMS27 (RESEARCH126 C6): Maligaro's Extraction's level rises with the arm's item level; the Infiltrator model shows
level 1 / level 20 rows against the level PoB runs it at, and never calls the level fixed."""
from __future__ import annotations

from types import SimpleNamespace

from builder.preview import infiltrator


class _Build:
    def __init__(self, level):
        self.level = level

    def call(self, what, **_):
        assert what == "activeSkills"
        return {"skills": [{"name": "Maligaro's Extraction", "gemLevel": self.level}]}


def test_the_table_is_the_games_blades_row():
    assert len(infiltrator.MALIGARO_BLADES_MULT) == 20
    assert infiltrator.MALIGARO_BLADES_MULT[1] == 0.33 and infiltrator.MALIGARO_BLADES_MULT[20] == 1.03


def test_rows_level_1_and_20_against_the_run_level():
    rows = infiltrator.maligaro_level_rows(_Build(20), SimpleNamespace(name="Maligaro's Extraction"))
    assert [r["label"].split(" (row)")[0] for r in rows] == ["Maligaro's Extraction at level 1",
                                                             "Maligaro's Extraction at level 20"]
    assert rows[0]["value"] == "x0.32 Blades hit vs level 20" and rows[1]["value"] == "x1.00 Blades hit vs level 20"
    rows = infiltrator.maligaro_level_rows(_Build(18), None)
    assert rows[1]["value"] == "x1.11 Blades hit vs level 18"
    for r in rows:
        assert "fixed" not in r["basis"].replace("never fixed", "")


def test_no_skill_still_names_both_levels():
    rows = infiltrator.maligaro_level_rows(SimpleNamespace(), None)
    assert [r["value"] for r in rows] == ["level 1", "level 20"]
