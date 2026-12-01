"""GEM58: Voltaic Barrier's wall Hits enemies caught between its pylons every 250 ms for its duration, one wall at a
time (voltaic_barrier_damage_interval_ms; PoB scores one hit a use): hits a use = the time a wall stands / the interval
x the share of it the boss stays in it; the "crossing only" row is PoB's one hit a use (RESEARCH78 asked)."""
import pytest

from builder.search import models


def _wall(uses, duration=6.0, stay=1.0, fissures=0.0, main=False):
    return models.voltaic_wall_model(uses, duration, 0.25, stay, stay * 0.8, "stay", fissures, 100.0, "how", main=main)


def test_a_wall_kept_up_hits_four_times_a_second_while_the_boss_stays_in_it():
    factor, notes = _wall(1 / 6)  # one wall every 6 s, 6 s each: always up
    assert factor == pytest.approx(24.0)  # 6 s / 0.25 s, x1 stay
    assert notes[0]["entry"] == models.VOLTAIC_WALL_ENTRY and notes[0]["confidence"] == "LOW"
    assert "UNVERIFIED" in notes[0]["basis"] and "crossing only" in notes[0]["basis"]
    # its DPS: 100 a hit x 4 hits a second, all fight
    assert 100.0 * (1 / 6) * factor == pytest.approx(400.0)


def test_a_new_wall_replaces_the_old_one_so_faster_uses_add_no_hits():
    slow, _ = _wall(1 / 6)
    fast, _ = _wall(1.0)  # a use a second: each wall stands 1 s before the next replaces it (Limit 1)
    assert fast == pytest.approx(4.0)
    assert 1.0 * fast == pytest.approx((1 / 6) * slow)  # the same hits a second


def test_the_boss_walking_out_cuts_the_hits_and_extra_fissures_are_a_row_only():
    factor, notes = _wall(1 / 12, stay=0.5, fissures=3)  # a wall every 12 s, up half the fight; the boss in it half
    assert factor == pytest.approx(12.0)  # 6 s / 0.25 x 0.5
    assert "upper bound x48.00" in notes[0]["basis"]  # Kaom's Madness: 4 walls, UNVERIFIED


def test_no_use_no_change():
    assert _wall(0.0) == (1.0, [])


def test_a_no_damage_skill_in_a_full_dps_group_is_used_as_the_build_uses_it():
    # (GEM58, POE2T1274 341f0687f9) a hand-cast curse in a Full DPS group: no damage for Full DPS to count at PoB's rate
    from builder.search.models import Skill
    main = Skill("Volcano", 1, spell=True)
    ew = Skill("Elemental Weakness", 2, spell=True)
    row = {"index": 2, "name": "Elemental Weakness", "speed": 3.21, "duration": 7.62, "_press": None, "TotalDPS": 0.0,
           models.IN_FULL_DPS: True}
    assert models._skill_rate(ew, {}, main, {2: row})[0] == pytest.approx(1 / 7.62)  # once per its duration
    assert models._skill_rate(ew, {}, main, {2: {**row, "TotalDPS": 50.0}})[0] == 3.21  # it deals damage: PoB's rate
