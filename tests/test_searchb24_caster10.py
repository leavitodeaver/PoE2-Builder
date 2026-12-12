"""SEARCHB24: ITEMS1's 1.0 caster-weapon +Spell level rows (items10.mods_10; 1.0.0 lines 1382-1386) still fit SEARCH-B's
readers in rares.py: the game-family rule for skill levels (SKILL_LEVEL_GROUPS), the Aldur runes' "level" conversion
(ALDUR_SAME["level"]: a clamped 1.0 range outside it would make the affix unavailable to the Aldur route), and the prefix
type the offer sorts by. Skips until items10 (ITEMS1, r10-items) is in the tree. Pure (game data only, no PoB)."""
from __future__ import annotations

import pytest

items10 = pytest.importorskip("builder.search.items10")

from builder.search import rares  # noqa: E402


@pytest.fixture(scope="module")
def caster_rows():
    from builder.data import GameData

    try:
        mods = GameData().mods["Item"]
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    return mods


def _rows(mods):
    return [m for m in items10.mods_10(mods) if items10._GROUP.match(m.get("group") or "")]


def test_1_0_caster_level_rows_keep_their_game_family(caster_rows, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    rows = _rows(caster_rows)
    assert rows
    assert all(rares.exclusion_group(m["group"]) == rares.SKILL_LEVEL_FAMILY for m in rows)


def test_1_0_caster_level_rows_are_prefixes_on_staff_wand_focus(caster_rows, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    for m in _rows(caster_rows):
        weights = {k for k, v in zip(m.get("weightKey") or [], m.get("weightVal") or []) if v > 0}
        if weights & {"staff", "wand", "focus"}:
            assert m["type"] == "Prefix", m["id"]


def test_every_1_0_elemental_level_range_converts_under_each_aldur_rune(caster_rows, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    seen = 0
    for m in _rows(caster_rows):
        for line in rares.mod_lines(m):
            for element in ("Fire", "Cold", "Lightning"):
                if f"Level of all {element} Spell Skills" not in line:
                    continue
                seen += 1
                for target in rares.ALDUR_ELEMENTS:
                    out = rares.aldur_line(line, target)
                    assert out is not None, (m["id"], line, target)
                    if target != "Chaos":
                        assert out == line.replace(element, target)
    assert seen
