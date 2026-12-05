"""MECH139: Vivid Stampede's Stag readers in conditions read the landings that reach the boss from the round's note
(MECHB110's 1d738e54, R92-8), on both the old note (no "landings": all 4) and the new."""
import pytest
from builder.search import conditions as c, models

GROUPS = [{"index": 1, "gems": [{"name": "Fireball"}]}, {"index": 4, "gems": [{"name": models.VIVID_STAMPEDE}]}]
OLD_NOTE = {"label": f"{models.VIVID_STAMPEDE}: 0.100 Stags a second, 4 landings each*", "value": "0.400 hits/s",
            "entry": models.VIVID_ENTRY}
NEW_NOTE = {"label": f"{models.VIVID_STAMPEDE}: 0.100 Stags a second, 2 landings each on the boss*",
            "value": "0.200 hits/s", "entry": models.VIVID_ENTRY, "stags": 0.1, "landings": 2}


def stag_row(speed):
    return {"name": models.VIVID_STAMPEDE, "speed": speed, "triggered": True, "HitChance": 100.0,
            "ShockChancePerHit": 50.0, "ShockEffectMod": 1.0, "ShockDuration": 4.0}


def test_the_note_is_found_among_the_rounds_notes():
    other = {"label": "Something else*", "entry": "x"}
    assert c.vivid_note([other, NEW_NOTE]) is NEW_NOTE
    assert c.vivid_note([other]) is None and c.vivid_note([]) is None


def test_reach_reads_the_note_and_falls_back_to_all_four():
    assert c.vivid_reach(None) == (4, [0, 1, 2, 3], "")
    assert c.vivid_reach(OLD_NOTE) == (4, [0, 1, 2, 3], "")  # (the old note: no "landings")
    count, leaps, how = c.vivid_reach(NEW_NOTE)
    assert (count, leaps) == (2, [0, 1]) and "LOW" in how  # (which leaps not said: the first, the lower reading)
    assert c.vivid_reach({**NEW_NOTE, "reach": [3, 4]})[:2] == (2, [2, 3])
    assert c.vivid_reach({**NEW_NOTE, "landings": 0})[:2] == (0, [])
    # the trigger rate is Stags x the landings counted: Stags back out of it
    assert c.vivid_stags(0.4, OLD_NOTE)[0] == pytest.approx(0.1)
    assert c.vivid_stags(0.2, NEW_NOTE)[0] == pytest.approx(0.1)
    assert c.vivid_stags(0.0, {**NEW_NOTE, "landings": 0})[0] == 0.0


def test_side_stag_shocks_count_stags_from_the_landings_that_reach():
    # old note: rate 0.4 landings/s = 0.1 Stags, 4 landings at 50%: 1 - 0.5^4 a Stag
    old = c.shock_others({4: stag_row(0.4)}, GROUPS, {models.VIVID_STAMPEDE}, 1, vivid=OLD_NOTE)[0]
    assert old[0][1] == pytest.approx(0.1) and old[0][2] == pytest.approx(1 - 0.5 ** 4)
    assert c.shock_others({4: stag_row(0.4)}, GROUPS, {models.VIVID_STAMPEDE}, 1)[0] == old  # (no note: the same)
    # new note: rate 0.2 = 0.1 Stags x 2 landings that reach: the same Stags (was 0.05 read as 4 a Stag), 1 - 0.5^2
    new, _, how = c.shock_others({4: stag_row(0.2)}, GROUPS, {models.VIVID_STAMPEDE}, 1, vivid=NEW_NOTE)
    assert new[0][1] == pytest.approx(0.1) and new[0][2] == pytest.approx(0.75)
    assert "2 landings at" in how and "reach the boss" in how


def test_the_morrigans_per_leap_shock_reads_only_the_leaps_that_reach():
    line = ["Stags have 20% more Shock Magnitude per leap"]
    assert c.stag_shock_scale(line)[0] == pytest.approx(1.6)  # (all 4: unchanged)
    assert c.stag_shock_scale(line, 1.0, 0.0, [0, 1])[0] == pytest.approx(1.2)  # (the first two)
    assert c.stag_shock_scale(line, 1.0, 0.0, [2, 3])[0] == pytest.approx(1.6)  # (the far two)
    assert c.stag_shock_scale(line, 1.0, 0.0, []) == (1.0, "")
    assert c.stag_shock_spread(1.0, 2) == pytest.approx(0.5) and c.stag_shock_spread(1.0) == pytest.approx(1.5)


def test_stag_ignites_count_one_burst_a_stag_over_the_landings_that_reach():
    others = [(models.VIVID_STAMPEDE, 0.4, 0.5, 4.0)]
    # no note / the old note: models.stag_burst's reading, unchanged
    stags, each, spread = models.stag_burst(0.4, 0.5)
    assert c.ignite_events(others) == [pytest.approx((stags, each, 4.0 + spread))]
    assert c.ignite_events(others, OLD_NOTE) == c.ignite_events(others)
    got = c.ignite_events([(models.VIVID_STAMPEDE, 0.2, 0.5, 4.0)], NEW_NOTE)[0]
    assert got[0] == pytest.approx(0.1) and got[1] == pytest.approx(0.75)
    # through ailment_uptime: the note rides on stats["_vivid"]
    stats = {"Speed": 0.0, "_ailment_others": {"Ignite": [(models.VIVID_STAMPEDE, 0.2, 0.5, 4.0)]}}
    assert c.ailment_uptime({**stats, "_vivid": NEW_NOTE}, "Ignite") > c.ailment_uptime(stats, "Ignite")


def test_a_stags_shocked_ground_counts_stags_from_the_note():
    stats = {"Speed": 0.25, "_sg_skill": (models.VIVID_STAMPEDE, 2000)}
    old = c.shocked_ground(stats, [])[0]  # (no note: 4 landings a Stag, as before)
    assert old > 0 and c.shocked_ground({**stats, "_vivid": OLD_NOTE}, [])[0] == pytest.approx(old)
    # the new note: 0.125 landings/s at 2 a Stag = 0.0625 Stags, the same ground as the old 0.25 at 4
    new, how = c.shocked_ground({**stats, "Speed": 0.125, "_vivid": NEW_NOTE}, [])
    assert new == pytest.approx(old) and "2 landings counted" in how
