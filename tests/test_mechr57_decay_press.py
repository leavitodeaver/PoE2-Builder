"""MECHR57 row 2 (AUDIT106 A67-511): Dreamer's Wrath's press rate with a Decay remover in the build follows the game's
'fully Decayed' indicator; without one it stays one press a fight, labelled an UNVERIFIED assumption. Pure: no PoB."""
import pytest

from builder.search import persist_press


def test_without_a_remover_one_press_a_fight_labelled_unverified():
    rate, share, how, row = persist_press.dreamers_wrath_press(1000.0, 1000.0, 20, 0.4, 80.0)
    assert rate == pytest.approx(1 / 80) and share == pytest.approx(0.4 / 80)
    assert "UNVERIFIED" in how and "A67-511" in how and "no Decay remover" in how
    assert "1076 Decay at gem level 20" in row and "with a Decay remover" in row


def test_with_a_remover_the_indicator_cadence_is_pressed_and_charged():
    rate, share, how, row = persist_press.dreamers_wrath_press(1000.0, 538.0, 20, 0.4, 80.0, removers=("Soulrend",))
    # 538 Decay a second fill the 1076 mark at level 20 in 2 s, after the 1 s of immunity the last press left (MECHR65)
    assert rate == pytest.approx(1 / 3)
    assert share == pytest.approx(0.4 / 3)
    assert "Soulrend" in how and "not a cap" in how and "1 s of immunity" in how
    assert "one 0.40 s press a fight" in row and "losing the Decay the remover eats" in row


def test_the_switch_and_a_level_1_mark():
    rate = persist_press.dreamers_wrath_press(1000.0, 41.0, 1, 0.4, 80.0, removers=("Soul Extraction",))[0]
    assert rate == pytest.approx(0.5)  # (41 at level 1: a second to fill, a second immune)
    persist_press.REMOVER_CADENCE = False
    try:
        assert persist_press.dreamers_wrath_press(1000.0, 41.0, 1, 0.4, 80.0, removers=("Soul Extraction",))[0] == (
            pytest.approx(1 / 80))
    finally:
        persist_press.REMOVER_CADENCE = True


def test_each_press_loses_the_decay_of_its_second_of_immunity(monkeypatch):
    """MECHR65, an OVERCOUNT: "Consuming a Debuff on an enemy causes the enemy to be immune to that Debuff for 1 second"."""
    kept, how = persist_press.decay_kept(1 / 3, ("Soulrend",))
    assert kept == pytest.approx(2 / 3) and "33% of the Decay inflicted is lost" in how
    # what the presses explode is one mark a press: 1076 / 3 s
    assert 538.0 * kept == pytest.approx(1076 / 3)
    # one press a fight, before the kill: nothing after it to lose
    assert persist_press.decay_kept(1 / 80, ()) == (1.0, "") and persist_press.decay_kept(0.0, ("Soulrend",)) == (1.0, "")
    monkeypatch.setattr(persist_press, "DECAY_IMMUNE", False)
    assert persist_press.decay_kept(1 / 3, ("Soulrend",)) == (1.0, "")
    assert persist_press.dreamers_wrath_press(1000.0, 538.0, 20, 0.4, 80.0, removers=("Soulrend",))[0] == pytest.approx(0.5)


class _B:
    def __init__(self, groups):
        self._g = groups

    def groups(self):
        return self._g


def test_decay_removers_read_from_enabled_groups_only():
    b = _B([{"enabled": True, "skills": [{"name": "Soul Extraction"}], "gems": []},
            {"enabled": False, "skills": [{"name": "Soulrend"}], "gems": []},
            {"enabled": True, "skills": [], "gems": [{"name": "Soulrend", "enabled": False}]}])
    assert persist_press.decay_removers(b) == ("Soul Extraction",)
    assert persist_press.decay_removers(_B([])) == ()
