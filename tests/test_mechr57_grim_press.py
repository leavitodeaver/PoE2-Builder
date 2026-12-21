"""MECHR57 row 3: Grim Feast's Grim Resurrection is a button and its presses are charged, at the build's own forced Grim
revives (models.GRIM_PRESSES), held to its 1 s cooldown. Pure: no PoB."""
import math

import pytest

from builder.search import models, persist_press


class _B:
    def __init__(self, groups=(), rows=None):
        self._g = list(groups)
        self._rows = rows

    def groups(self):
        return self._g

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": self._rows or []}


def test_one_press_a_revive_at_the_game_cast_time_without_a_row():
    rate, share, how = persist_press.grim_resurrection_press(_B(), 0.25)
    assert rate == pytest.approx(0.25) and share == pytest.approx(0.25 * 0.4)
    assert "0.4 s cast" in how and "0.250 forced revives" in how


def test_held_to_its_cooldown_and_none_without_revives():
    rate, share, how = persist_press.grim_resurrection_press(_B(), 3.0)
    assert rate == pytest.approx(1.0) and "1 s cooldown" in how
    assert persist_press.grim_resurrection_press(_B(), 0.0) == (0.0, 0.0, "")


def test_the_cast_time_from_pobs_row():
    group = {"index": 5, "enabled": True, "skills": [{"name": "Grim Feast"}, {"id": "GrimFeastResummonPlayer",
                                                                               "name": "Grim Resurrection"}]}
    row = {"index": 5, "name": "Grim Resurrection", "speed": 1.0, "cooldown": 1.0, "castRate": 4.0, "repeats": 1}
    rate, share, _how = persist_press.grim_resurrection_press(_B([group], [row]), 0.5)
    assert rate == pytest.approx(0.5) and share == pytest.approx(0.5 * 0.25)


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(persist_press, "PERSIST_PRESS", False)
    assert persist_press.grim_resurrection_press(_B(), 0.5)[0] == 0.0


def test_a_cooldown_skill_a_model_presses_counts_per_8_s_at_its_presses():
    main = models.Skill("Raise Zombie", 1, True, False, False, False, False, 1.0, None, 1.0)
    grim = models.Skill("Grim Resurrection", 2, True, False, False, False, False, 0.4, 1.0, 1.0)
    periods = models.pressed_periods([main, grim], main, {"Grim Resurrection": (0.05, "persist_press")})
    assert periods["Grim Resurrection"] == pytest.approx(20.0)
    mods, _ = models.different_skills_counts([main, grim], main, set(), None, periods)
    spells = next(m for m in mods if m.get("name") == "DifferentNonInstantSpells8s")
    assert models.number(spells.get("value")) / models.UNIT == 1.0  # (once each 20 s: not per 8 s)
    fast = models.pressed_periods([main, grim], main, {"Grim Resurrection": (2.0, "persist_press")})
    assert fast["Grim Resurrection"] == pytest.approx(1.0)  # (never sooner than its cooldown)
    assert models.pressed_periods([main, grim], main, {}) == {}  # (no model press: its cooldown cycle, as before)
    assert not math.isinf(models.use_every(grim, {}))
