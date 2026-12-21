"""GEMR38 (FIXUP10 (3), an UNDERCOUNT up to x2.1): Duplicity's Shade retaliation reads its gem level's 1.0
baseMultiplier (DuplicityPlayer, game-27491293 act_dex.lua), not the level-9 card's fixed 125%."""
from types import SimpleNamespace

import pytest

from builder.preview import duplicity as dup


def test_the_table_is_the_game_files_rows():
    assert len(dup.DUPLICITY_MULT) == 40
    assert dup.DUPLICITY_MULT[0] == 0.65 and dup.DUPLICITY_MULT[8] == 1.25 and dup.DUPLICITY_MULT[19] == 2.65
    assert list(dup.DUPLICITY_MULT) == sorted(dup.DUPLICITY_MULT)


def test_the_retaliation_scales_with_the_gem_level():
    assert dup.retaliation_pct(9)[0] == pytest.approx(125.0)  # (the old card's level: unchanged)
    pct, how = dup.retaliation_pct(20)
    assert pct == pytest.approx(265.0) and "gem level 20" in how
    assert dup.retaliation_pct(45)[0] == pytest.approx(1176.0)  # (clamped to the table's 40)
    pct, how = dup.retaliation_pct(0)
    assert pct == dup.RETALIATION_PCT and "no gem level read" in how
    assert dup.retaliation(1000.0, 144.0, 0.5, 265.0) == pytest.approx(0.5 * 1000 * 265 / 144)
    assert dup.retaliation(1000.0, 144.0, 0.5) == pytest.approx(0.5 * 1000 * 125 / 144)  # (default kept)


def test_the_gem_level_is_pobs_then_the_socketed_gems():
    def build(rows, groups):
        def call(name, **_):
            return {"skills": rows} if name == "activeSkills" else {"groups": groups}
        return SimpleNamespace(call=call)

    groups = [{"index": 2, "gems": [{"name": "Duplicity", "level": 18}]}]
    assert dup.gem_level(build([{"name": "Duplicity", "gemLevel": 22}], groups)) == 22  # (PoB's, +levels applied)
    assert dup.gem_level(build([], groups)) == 18  # (the socketed gem's)
    assert dup.gem_level(build([], [])) == 0


def test_the_idle_play_names_the_level():
    line = dup.idle_play({"hits": 0.5, "speed": 2.0}, "Blade of Night", 0.10, 0.4, False, 0.05,
                         dup.retaliation_pct(20)[1])
    assert "265% at gem level 20" in line
