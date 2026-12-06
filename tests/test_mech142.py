"""MECH142: Opening Move's Daze on a boss at full Life (conditions.opening_move_dazed, read in _dazed)."""
import pytest

from builder.search import conditions as c


def test_opening_move_dazed_window_plus_tail():
    up, how = c.opening_move_dazed(0.10, 100.0, 8.0)
    assert up == pytest.approx(0.18)
    assert "18%" in how


def test_opening_move_dazed_no_shield_is_the_opening_hit_only():
    up, how = c.opening_move_dazed(0.0, 80.0, 8.0)
    assert up == pytest.approx(0.1)
    assert "before your first hit" in how


def test_opening_move_dazed_caps_and_zero_fight():
    assert c.opening_move_dazed(0.5, 10.0, 8.0)[0] == 1.0
    assert c.opening_move_dazed(0.5, 0.0, 8.0)[0] == 0.0


def _stats(**extra):
    base = {"Speed": 2.0, "HitChance": 100.0, "_main_skill": "Leap Slam", "_enemy_full_life": (0.10, "x"),
            "_daze_fight_seconds": 100.0}
    base.update(extra)
    return base


def test_dazed_box_reads_opening_move_on_the_main_skill():
    got = c._dazed([], _stats(_daze={"opening": True}))
    assert got[0] is True and got[2] == pytest.approx(0.18)
    assert "Opening Move on Leap Slam" in got[1]


def test_dazed_box_reads_opening_move_on_a_side_skill():
    side = [{"name": "Shield Charge", "uses": 0.2, "types": [], "chance": 0.0, "cannot": False, "opening": True}]
    got = c._dazed([], _stats(_daze={}, _daze_others=side))
    assert got[2] == pytest.approx(0.18)
    assert "Shield Charge" in got[1]


def test_dazed_box_without_opening_move_unchanged():
    assert c._dazed([], _stats(_daze={})) == (0.0, "")


def test_opening_move_template_is_model_read():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "daze_on_hit_vs_enemies_at_full_life", "Opening Move") == (
        "model", "model-mech142-opening-move-daze")
