"""BANK4: the USABLE part of a boss's arrival gap (RESEARCH78's R78-4; the manager's 1 Dec 09:51 ruling): a gain that
needs a skill use (bank.Timed.play) runs only in it; a carried bank still decays over the whole gap; a passive timed gain
runs through a locked intro."""

import math

import pytest

from builder.search import bank, bosses


def test_usable_parts_per_boss():
    assert bank.arrival_gap("Arbiter of Divinity", "build")[0] == pytest.approx(5.0)
    assert bank.arrival_gap("Arbiter of Divinity", "arrival")[0] == pytest.approx(20.0)
    assert bank.arrival_gap("Arbiter of Divinity", "carry")[0] == pytest.approx(bank.load_seconds() + 20.0)
    s, why = bank.arrival_gap("Atziri, the Red Queen", "built")  # (the manager's 10:40 reversal: usable, lean a row)
    assert s == pytest.approx(43.0) and "leaned lock: 0 s" in why
    assert bank.leaned_seconds("Atziri, the Red Queen", 43.0) == 0.0
    assert bank.leaned_seconds("Arbiter of Divinity", 20.0) is None
    for name in ("The King in the Mists", "Zarokh, the Temporal", "Arbiter of Ash", "The Raven Trickster"):
        assert bank.arrival_gap(name, "build")[0] == bank.arrival_gap(name, "walk")[0] == bosses.ARRIVAL[name][0]
    assert math.isinf(bank.arrival_gap("Olroth, Origin of the Fall", "build")[0])
    g = bank.arrival_gaps({"_boss": "Arbiter of Divinity"})[0]
    assert (g.walk, g.usable, g.lock) == (20.0, 5.0, 15.0)
    assert bank.Gap(5.0, 8.0, "x", "y").usable == 8.0  # (the old four-field call: all usable)


def test_a_play_gain_waits_for_the_lock_a_passive_one_does_not():
    play = bank.Timed(1.0, 1.0, "cast at nothing", play=True)
    passive = bank.Timed(1.0, 1.0, "every second")
    assert bank.through(bank.RAGE, 0.0, 20.0, [play], 30.0, lock=15.0) == pytest.approx(5.0)
    assert bank.through(bank.RAGE, 0.0, 20.0, [passive], 30.0, lock=15.0) == pytest.approx(20.0)
    assert bank.through(bank.RAGE, 0.0, 20.0, [play], 30.0) == pytest.approx(20.0)


def test_fight_start_reads_the_usable_part_and_rows_the_open_intro():
    play = (bank.Timed(1.0, 1.0, "cast at nothing", play=True),)
    s = bank.fight_start(bank.RAGE, 30.0, play, full=0.0, stats={"_boss": "Atziri, the Red Queen"})
    assert s.value == pytest.approx(30.0)  # (built from 0 through her whole intro: usable in the headline)
    assert any("leaned locks" in label and v == 0.0 for label, v in s.rows)  # (R78-4's lean: a row)
    s = bank.fight_start(bank.RAGE, 30.0, play, full=0.0, stats={"_boss": "Arbiter of Divinity"})
    assert s.value == pytest.approx(5.0)
    worst = bank.fight_start(bank.RAGE, 30.0, play, full=0.0, stats={"_boss": bosses.WORST})
    assert worst.value == pytest.approx(2.0) and worst.gap.who == "The King in the Mists"  # (the King's 2 s, 10:40)
    assert any("usable through every intro" in label for label, _ in worst.rows)
    assert any("leaned locks" in label and v == 0.0 for label, v in worst.rows)  # (Atziri at 0 s usable: a row)
    # a CARRIED bank still decays over the whole gap: Rage 30 through Atziri's 5 + 43 s, nothing gained
    carried = bank.fight_start(bank.RAGE, 30.0, (), full=30.0, stats={"_boss": "Atziri, the Red Queen"})
    assert carried.value == 0.0


def test_a_passive_regeneration_still_runs_through_a_locked_intro():
    regen = (bank.Timed(1.0, None, "1 Rage/s regenerated"),)
    s = bank.fight_start(bank.RAGE, 30.0, regen, full=0.0, stats={"_boss": "Atziri, the Red Queen"})
    assert s.value == pytest.approx(30.0)
