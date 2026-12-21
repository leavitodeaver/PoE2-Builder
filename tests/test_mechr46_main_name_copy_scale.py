"""MECHR46 round 3 (the manager 19 Dec 16:29; real PoB POE2T34951, an UNDERCOUNT in Full DPS): a pressed side group
holding the MAIN skill's name wrote its ratio under the main's SkillDPS name, so press_scales {"Fireball": 0.0} cut the
main's own Full DPS entry to 0 (Objective.rescaled scales every entry of a name). Now the main's scale is the
damage-weighted mean of its own share and those side groups' (models.main_scale_with_copies). Pure."""
import pytest

from builder.search import models


def test_the_merge_weights_the_main_and_its_copies_by_damage():
    assert models.main_scale_with_copies(0.8, 100.0, []) == 0.8
    assert models.main_scale_with_copies(1.0, 100.0, [(0.0, 100.0)]) == pytest.approx(0.5)
    assert models.main_scale_with_copies(1.0, 300.0, [(0.2, 100.0)]) == pytest.approx((300 + 20) / 400)
    # (MECHR47, POE2T34961: a weight of 0 is a group dealing none, a main its cost cap holds at x0: the copy alone)
    assert models.main_scale_with_copies(1.0, 0.0, [(0.0, 100.0)]) == pytest.approx(0.0)
    assert models.main_scale_with_copies(1.0, 0.0, [(0.0, 0.0)]) == pytest.approx(0.5)  # (none read: equal weights)


def test_the_ledger_no_longer_zeroes_the_main_under_an_unpressed_copy_of_its_name():
    """POE2T34951's shape: the Fireball main (group 5) and a side Fireball (group 4) in Full DPS, unpressed (ratio 0).
    Before: scales["Fireball"] = 0 (the main's entry counted 0). Now: the main keeps its whole entry, the copy none:
    the mean over the two equal entries, 0.5, so the two entries sum to one main's damage."""
    main = {"index": 5, "name": "Fireball", "totalDPS": 105.3, "combinedDPS": 105.3}
    side = {"index": 4, "name": "Fireball", "totalDPS": 105.3, "combinedDPS": 105.3}
    spent = [{"rate": side, "ratio": 0.0, "time": 0.0, "weight": 105.3, "full": 105.3}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, side], main, spent, {}, [], asks)
    assert scales["Fireball"] == pytest.approx(0.5)
    assert scales[models.MAIN_SHARE] == pytest.approx(1.0)


def test_a_pressed_copy_counts_at_its_own_share_beside_the_main():
    main = {"index": 5, "name": "Fireball", "totalDPS": 100.0, "combinedDPS": 100.0}
    side = {"index": 4, "name": "Fireball", "totalDPS": 100.0, "combinedDPS": 100.0}
    spent = [{"rate": side, "ratio": 0.2, "time": 0.2, "weight": 100.0, "full": 100.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, side], main, spent, {}, [], asks)
    main_share = scales[models.MAIN_SHARE]
    assert 0.0 < main_share < 1.0
    assert scales["Fireball"] == pytest.approx((main_share + 0.2) / 2, rel=0.05)


def test_other_names_are_unchanged():
    main = {"index": 3, "name": "Glacial Lance", "totalDPS": 220_000.0, "combinedDPS": 220_000.0}
    side = {"index": 5, "name": "Elemental Sundering", "totalDPS": 1_529.0, "combinedDPS": 1_529.0}
    spent = [{"rate": side, "ratio": 1.0, "time": 1.0, "weight": 1_529.0, "full": 1_529.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, side], main, spent, {}, [], asks)
    assert "Glacial Lance" not in scales or scales["Glacial Lance"] != pytest.approx(0.5)


def test_the_copy_leaves_the_mains_ailment_entries_alone():
    """POE2T34952: the unpressed copy's Ignite share 0 under 'Best Ignite DPS from Fireball' cut the main's Ignite."""
    main = {"index": 5, "name": "Fireball", "totalDPS": 105.3, "combinedDPS": 105.3}
    side = {"index": 4, "name": "Fireball", "totalDPS": 105.3, "combinedDPS": 105.3,
            "stackPotential": {"Ignite": 0.5}}
    spent = [{"rate": side, "ratio": 0.0, "time": 0.0, "weight": 105.3, "full": 105.3}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, side], main, spent, {}, [], asks)
    assert scales.get(models.press_key("Best Ignite DPS", "Fireball"), 1.0) != pytest.approx(0.0)
