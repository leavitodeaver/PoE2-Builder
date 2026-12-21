"""MECHR52 row 3 (RESEARCH131 Q3): Sandblast's Sand Disk uses both weapons a tick while dual wielding
(mechr1.DISK_BOTH_HANDS). Pure: no PoB."""
import pytest

from builder.search import mechr1


def test_alternating_hands_read_both_weapons_a_tick():
    assert mechr1.disk_hands({"weapons": "alternate"}) == 2.0
    assert mechr1.disk_hands({"weapons": "both"}) == 1.0  # (PoB's hit already holds both hands)
    assert mechr1.disk_hands({"weapons": "main"}) == 1.0  # (one weapon)
    assert mechr1.disk_hands(None) == 1.0


def test_both_hands_double_the_disk_and_keep_the_one_hand_row():
    uses = 1 / 10.0
    one, _ = mechr1.sandblast_disk_model(uses, 10.0, 600.0, 0.0)
    both, note = mechr1.sandblast_disk_model(uses, 10.0, 600.0, 0.0, hands=2.0)
    assert both == pytest.approx(2 * one) == pytest.approx(2 * 600.0 / 0.15)
    assert "both weapons" in note["basis"] and f"{one:,.1f}" in note["basis"]


def test_what_the_press_counts_still_comes_off():
    uses = 1 / 10.0
    both, _ = mechr1.sandblast_disk_model(uses, 10.0, 600.0, 60.0, hands=2.0)
    assert both == pytest.approx(2 * 600.0 / 0.15 - 60.0)


def test_the_switch_puts_one_hand_back(monkeypatch):
    monkeypatch.setattr(mechr1, "DISK_BOTH_HANDS", False)
    assert mechr1.disk_hands({"weapons": "alternate"}) == 1.0
