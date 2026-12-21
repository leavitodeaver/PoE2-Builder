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
    assert rate == pytest.approx(0.5)  # 538 Decay a second / the 1076 mark at level 20
    assert share == pytest.approx(0.2)
    assert "Soulrend" in how and "not a cap" in how
    assert "one 0.40 s press a fight" in row and "losing the Decay the remover eats" in row


def test_the_switch_and_a_level_1_mark():
    rate = persist_press.dreamers_wrath_press(1000.0, 41.0, 1, 0.4, 80.0, removers=("Soul Extraction",))[0]
    assert rate == pytest.approx(1.0)  # (41 at level 1)
    persist_press.REMOVER_CADENCE = False
    try:
        assert persist_press.dreamers_wrath_press(1000.0, 41.0, 1, 0.4, 80.0, removers=("Soul Extraction",))[0] == (
            pytest.approx(1 / 80))
    finally:
        persist_press.REMOVER_CADENCE = True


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
