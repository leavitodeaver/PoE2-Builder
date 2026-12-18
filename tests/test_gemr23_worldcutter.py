"""GEMR23: Worldcutter's 1.0 Stages (r10_gemr1.worldcutter_for). PoB scores one 1-Stage Strike at the weapon's rate; the
game's 150% more Damage per additional Stage up to 3, over its own 2.67 s Attack time (read as the whole channel, MEDIUM;
the row reads it as each Stage), the release's end 37% of it. Pure: stand-ins, no PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gemr1 as g

LEVEL = {"world_cutter_damage_+%_final_per_additional_stage": 150, "sword_slam_maximum_number_of_stages": 3,
         "channel_end_duration_as_%_of_use_time": 37, "base_minimum_channel_time_ms": 100}


def _for(monkeypatch, *, time=1.3745, speed=1.0, name="Worldcutter", forbidden=frozenset()):
    monkeypatch.setattr(g.rules10, "on", lambda: True)
    main = SimpleNamespace(name=name, level_stats=dict(LEVEL), speed_mult=speed, base_attack_time=2666, triggered=False)
    build = SimpleNamespace(call=lambda what, **kw: {"Time": time, "Speed": 1 / time if time else 0.0})
    return g.worldcutter_for(SimpleNamespace(build=build), main, forbidden)


def test_whole_channel_reading_holds_to_three_stages():
    stages, value = g.worldcutter_plan(2.666, 1.5, 3, 0.37, 0.1, True)
    # 3 Stages: x4 a hit over 2.666 / 3 x 3 + 0.37 x 2.666 = 3.652 s
    assert stages == 3 and value == pytest.approx(4 / (2.666 * 1.37))


def test_per_stage_reading_is_the_lower_row():
    stages, value = g.worldcutter_plan(2.666, 1.5, 3, 0.37, 0.1, False)
    assert stages == 3 and value == pytest.approx(4 / (2.666 * 3.37))


def test_the_mods_and_the_note(monkeypatch):
    mods, notes = _for(monkeypatch)
    damage = next(m for m in mods if m["name"] == "Damage")
    dps = next(m for m in mods if m["name"] == "DPS")
    assert damage["type"] == "MORE" and damage["value"] == pytest.approx(300)
    # PoB's 1.3745 s a 1-Stage use -> a 3.652 s release
    assert dps["value"] == pytest.approx(100 * (1.3745 / (2.666 * 1.37) - 1), abs=1e-3)
    gain = 4 * 1.3745 / (2.666 * 1.37)
    assert notes[0]["value"] == f"x{gain:.3f}" and "each Stage, 3 Stages" in notes[0]["basis"]
    assert notes[0]["label"].startswith("Worldcutter: 3 Stages")


def test_attack_speed_shortens_its_own_attack_time(monkeypatch):
    slow = float(_for(monkeypatch)[1][0]["value"][1:])
    fast = float(_for(monkeypatch, speed=1.5)[1][0]["value"][1:])
    assert fast == pytest.approx(slow * 1.5, rel=1e-3)


@pytest.mark.parametrize("change", [dict(name="Cleave"), dict(forbidden={g.WORLDCUTTER_ENTRY}), dict(time=0.0)])
def test_nothing_for_another_skill_a_forbidden_entry_or_no_time(monkeypatch, change):
    assert _for(monkeypatch, **change) == ([], [])
