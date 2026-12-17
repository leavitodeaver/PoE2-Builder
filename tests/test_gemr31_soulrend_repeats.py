"""GEMR31 (RESEARCH125 B6(a); MECHR26 row 176): Soulrend Repeats 2 times (3 projectiles a use) at 5% longer use time a
Repeat (KeywordPopups Repeat); PoB reads neither."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, r10_gemr1


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(r10_gemr1.rules10, "on", lambda: True)


def test_soulrend_three_projectiles_in_110_percent_time():
    mods, notes = r10_gemr1.soulrend_repeats(SimpleNamespace(name="Soulrend", triggered=False))
    dps = next(m for m in mods if m["name"] == "DPS")
    speed = next(m for m in mods if m["name"] == "Speed")
    assert dps["type"] == "MORE" and dps["value"] == pytest.approx(200.0) and dps[models.HIT_CUT_PER_USE] == 3
    assert speed["type"] == "MORE" and (1 + speed["value"] / 100) == pytest.approx(1 / 1.10)
    assert notes[0]["value"] == f"x{3 / 1.1:.3f} hit DPS"


def test_triggered_or_other_skills_unchanged():
    mods, notes = r10_gemr1.soulrend_repeats(SimpleNamespace(name="Soulrend", triggered=True))
    assert mods == [] and "doesn't Repeat" in notes[0]["basis"]
    assert r10_gemr1.soulrend_repeats(SimpleNamespace(name="Spark", triggered=False)) == ([], [])
    assert r10_gemr1.soulrend_repeats(SimpleNamespace(name="Soulrend", triggered=False),
                                      frozenset({r10_gemr1.SOULREND_ENTRY})) == ([], [])


def test_soulrend_data_still_repeats_twice():
    import pathlib
    lua = pathlib.Path(__file__).resolve().parents[1] / "data/pob-data-1_0/game-27464856/Data/Skills/act_int.lua"
    if not lua.exists():
        pytest.skip("no 1.0 overlay here")
    text = lua.read_text(encoding="utf-8")
    block = text[text.index('skills["SoulrendPlayer"]'):]
    block = block[:block.index("\nskills[")]
    assert '{ "active_skill_base_number_of_rapid_fire_repeats", 2 }' in block
