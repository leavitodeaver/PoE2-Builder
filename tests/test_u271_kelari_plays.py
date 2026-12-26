"""MISSING13 U271 (AUDIT113's A67-684, an OVERCOUNT): Kelari's Brutality counted between Deception's uses, a play the guide
itself forbids. Now: Deception's runs kept whole with his other Commands between two runs, or all of them as they come up
with the run broken; the better one counts, all three readings are shown."""
import math
import random

import pytest

from builder.search import models

BY = {c.name: c for c in models.DJINN_COMMANDS}
DECEPTION, BRUTALITY, JUDGMENT = "Kelari's Deception", "Kelari's Brutality", "Kelari's Judgment"
BLADES = models.blades_on_boss(0.3)


def deception(damage=1000.0, cooldown=1.58, rate=2.5, clone=0.0):
    return BY[DECEPTION], {1: {"AverageDamage": damage, "Cooldown": cooldown, "CastRate": rate},
                           2: {"AverageDamage": clone, "CastRate": rate}}


def brutality(damage=100.0, cooldown=1.58, rate=2.5):
    return BY[BRUTALITY], {2: {"AverageDamage": damage, "Cooldown": cooldown, "CastRate": rate}}


def judgment(damage=100.0, cooldown=4.0, rate=5.0):
    return BY[JUDGMENT], {1: {"AverageDamage": damage, "Cooldown": cooldown, "CastRate": rate}}


def model(*rows, player=0.0):
    dps, mods, notes, presses = models.djinn_commands_model(list(rows), player)
    return dps, {n["label"].split(" (a djinn")[0]: n for n in notes}, presses, mods


def test_the_mean_bonus_of_a_run():
    assert models.sequence_bonus(1) == 1.0 and models.sequence_bonus(3) == pytest.approx(1.5)
    assert models.sequence_bonus(7) == pytest.approx((1 + 1.5 + 2 + 2.5 + 3 + 3.5 + 4) / 7)
    assert models.sequence_bonus(2.5) == pytest.approx((1 + 1.5 + 0.5 * 2) / 2.5)
    assert models.sequence_bonus(1e9) == pytest.approx(4.0) and models.sequence_bonus(math.inf) == 4.0
    got = [models.sequence_bonus(1 + n / 10) for n in range(300)]
    assert got == sorted(got) and models.sequence_bonus(0) == 1.0


@pytest.mark.parametrize("cooldown", [4.3, 5.0, 6.0, 8.0, 30.0])
def test_the_pause_between_two_runs_matches_the_runs_played_out(cooldown):
    # Deception's own play, use by use: just inside the last clone's life while a use is stored, else a full store
    now, stock, refill, uses = 0.0, 3, None, []
    while len(uses) < 6000:
        uses.append(now)
        stock, refill = stock - 1, refill if refill is not None else now + cooldown
        after = now + models.DECEPTION_SPACING * models.DECEPTION_CLONE
        while refill is not None and refill <= after:
            stock, refill = stock + 1, refill + cooldown if stock + 1 < 3 else None
        if stock >= 1:
            now = after
        else:
            now = refill + 2 * cooldown
            stock, refill = 3, None
    gaps = [b - a for a, b in zip(uses, uses[1:]) if b - a > models.DECEPTION_CLONE]
    cycle, pause = models.deception_pause(cooldown)
    assert pause == pytest.approx(sum(gaps) / len(gaps), rel=0.03)
    assert cycle == pytest.approx(uses[-1] / len(gaps), rel=0.03)


def test_a_run_within_the_clones_life_never_ends():
    assert models.deception_pause(1.58) == (math.inf, 0.0) and models.deception_pause(4.0) == (math.inf, 0.0)


def test_a_broken_run_keeps_its_clones_only_where_the_uses_come_in_time():
    assert models.deception_broken(1.58, 3) == pytest.approx((1.5, 1.0, 1.5))
    assert models.deception_broken(6.0, 3) == pytest.approx((1.5, 2 / 3, 3.5 / 3))  # (bonus x explosion: (1.5 + 2) / 3)
    # (never longer than the run would be by itself)
    mean, booms, both = models.deception_chain(6.0)
    long = models.deception_broken(6.0, 1e6)
    assert long[1] == pytest.approx(booms) and long[0] == pytest.approx(mean, rel=0.03) and long[2] == pytest.approx(both, rel=0.03)


def test_a_small_brutality_is_left_out_of_a_run_that_never_ends():
    # the audit's case in round numbers: following the guide, Brutality adds about nothing
    dps, notes, presses, _ = model(brutality(), deception())
    assert dps == pytest.approx(1000 * 4 / 1.58)
    assert BRUTALITY not in presses and notes[BRUTALITY]["value"] == 0
    assert "the run never ends" in notes[BRUTALITY]["basis"] and "UNVERIFIED, R60-10" in notes[BRUTALITY]["basis"]
    assert "leave his other Commands out" in notes[DECEPTION]["play"] and "Brutality before a run" not in notes[DECEPTION]["play"]


def test_the_three_readings_stand_side_by_side():
    dps, notes, _, _ = model(brutality(), deception())
    plain = 100 * BLADES / 1.58
    rows = notes[DECEPTION]["basis"]
    assert f"{1000 * 4 / 1.58:,.1f} DPS" in rows  # (the runs kept whole: counted)
    assert f"{1000 * 1.5 / 1.58 + plain:,.1f} DPS" in rows  # (both, the run broken)
    assert f"{1000 * 4 / 1.58 + plain:,.1f} DPS" in rows  # (both, the run whole: the old headline)
    assert dps < 1000 * 4 / 1.58 + plain


def test_a_big_brutality_is_pressed_and_breaks_the_run():
    dps, notes, presses, _ = model(brutality(damage=5000.0), deception())
    whole = 5000 * BLADES / 1.58
    assert dps == pytest.approx(1000 * 1.5 / 1.58 + whole)
    assert presses[BRUTALITY][0] == pytest.approx(1 / 1.58) and presses[DECEPTION][0] == pytest.approx(1 / 1.58)
    assert "as they come up" in notes[DECEPTION]["play"] and "starting again" in notes[DECEPTION]["basis"]


def test_a_slow_command_leaves_a_longer_run():
    # Judgment every 15.8 s breaks a run of 10 uses, not of 3
    dps, _, presses, _ = model(judgment(damage=50000.0, cooldown=15.8), deception())
    assert JUDGMENT in presses
    assert dps == pytest.approx(1000 * models.sequence_bonus(10) / 1.58 + 50000 * 4.75 / 15.8)


def test_brutality_goes_between_two_runs_where_they_end():
    dps, notes, presses, _ = model(brutality(cooldown=5.0), deception(cooldown=5.0))
    cycle, pause = models.deception_pause(5.0)
    uses = 2 + pause // 5.0  # (two stored, and those that come back in the pause)
    assert 0 < uses < cycle / 5.0
    assert dps == pytest.approx(1000 * models.deception_factor(5.0)[0] / 5.0 + uses * 100 * BLADES / cycle)
    assert presses[BRUTALITY][0] == pytest.approx(uses / cycle)
    assert "between two runs" in notes[BRUTALITY]["basis"] and "Brutality before a run" in notes[DECEPTION]["play"]


def test_the_pause_holds_no_more_than_his_time_there():
    slow = brutality(cooldown=5.0, rate=1 / 9.0)  # (a 9 s cast: one fits, not five)
    cycle, pause = models.deception_pause(5.0)
    _, _, presses, _ = model(slow, deception(cooldown=5.0, damage=1e6))
    assert presses[BRUTALITY][0] * cycle * 9.0 <= pause + 1e-6


def test_deception_alone_and_other_djinns_are_as_before():
    fury = BY["Ruzhan's Fury"], {2: {"AverageDamage": 100.0, "Cooldown": 4.0, "CastRate": 1.0}}
    dps, notes, _, _ = model(deception(), fury)
    assert dps == pytest.approx(1000 * 4 / 1.58 + 2 * 100 / 4)
    assert "MISSING13 U271" not in notes[DECEPTION]["basis"] and "in runs" in notes[DECEPTION]["play"]
    # (a Brutality that is a net loss isn't pressed, so nothing breaks the run)
    dps, notes, _, _ = model(deception(damage=1e6), brutality(damage=0.001), player=500.0)
    assert "MISSING13 U271" not in notes[DECEPTION]["basis"]


def test_the_plays_never_fall_below_one_command_alone_nor_overfill_his_time():
    rng = random.Random(271)
    for _ in range(300):
        rows = [deception(rng.uniform(1, 1e4), rng.uniform(0.5, 9), rng.uniform(0.6, 5), rng.uniform(0, 1e4)),
                brutality(rng.uniform(1, 1e4), rng.uniform(0.5, 9), rng.uniform(0.6, 5))]
        if rng.random() < 0.5:
            rows.append(judgment(rng.uniform(1, 1e4), rng.uniform(1, 20), rng.uniform(1, 8)))
        player = rng.choice([0.0, 100.0])
        dps, notes, presses, _ = model(*rows, player=player)
        alone = max(model(r, player=player)[0] for r in rows)
        busy = sum(presses[n][0] * models.djinn_use_seconds(BY[n], dict(rows_hits(rows))[n]) for n in presses)
        assert alone - 1e-6 <= dps * (1 + 1e-9) and busy <= 1 + 1e-6, (rows, dps, alone, busy)
        if DECEPTION in presses and len(presses) > 1:
            assert "is counted" in notes[DECEPTION]["basis"]


def rows_hits(rows):
    return [(c.name, h) for c, h in rows]
