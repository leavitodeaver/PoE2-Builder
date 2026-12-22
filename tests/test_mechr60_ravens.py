"""MECHR60 row 4 (FRESH_AUDIT C1): Spiraling Conspiracy's ravens start as every banked resource does (bank.CARRY_IN).
Engine-free."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bank, models


@pytest.fixture
def flock(monkeypatch):
    """raven_flock over a stand-in build: gem level 20 (a raven each 1.05 s), the boss in Presence, a 20 s fight."""
    level = {models.RAVEN_INTERVAL_STAT: 1050, models.RAVEN_POWER_STAT: 1}
    build = SimpleNamespace(ctx=None, objective=None, groups=lambda: [],
                            call=lambda what, **kw: {"skills": [{"name": models.RAVEN_SKILL, "levelStats": level}]})
    monkeypatch.setattr(assumptions.conditions_mod, "boss_in_presence",
                        lambda *a: {"_boss_in_presence": True, "_boss_presence_how": "in melee"})
    monkeypatch.setattr(assumptions.flasks_mod, "fight_length", lambda b: (20.0, "20 s"))
    monkeypatch.setattr(assumptions.packs_mod, "kill_stats", lambda *a: {})
    monkeypatch.setattr(assumptions, "mad_flight", lambda *a: (0.0, [], [], {}))
    return lambda: assumptions.raven_flock(build)


def test_the_flock_is_carried_in_by_default(flock):
    assert bank.CARRY_IN  # (the 30 Nov ruling's default: POE2_BANK_CARRY_IN unset)
    _, mods, notes = flock()
    assert [(m["name"], m["value"]) for m in mods] == [("Multiplier:MistRavenCount", pytest.approx(30.0))]
    assert "a full flock carried in" in notes[0]["basis"] and "from 0 9.5" in notes[0]["basis"]


def test_the_shared_switch_turns_it_off(flock, monkeypatch):
    monkeypatch.setattr(bank, "CARRY_IN", False)
    _, mods, notes = flock()
    assert mods[0]["value"] == pytest.approx(models.raven_mean(0.0, 1000 / 1050, 30.0, 20.0), abs=1e-3)  # 9.5
    assert "nothing carried in" in notes[0]["basis"] and "carried in full 30.0" in notes[0]["basis"]


def test_the_play_guides_carry_trial_names_the_ravens(flock, monkeypatch):
    seen = []
    monkeypatch.setattr(bank, "RECORD", seen)
    flock()
    assert [row[0] for row in seen] == ["ravens"] and seen[0][1] > seen[0][2]
