"""U433: Plasma Blast's crossbow reload was read as a Cooldown that each broken charge spends again; from nine tenths on a charge
can't be broken in 1.0 (1.0.0 line 926). Pure."""
import math

import pytest

from builder import rules10
from builder.search import models
from builder.search.models import Skill

LEVEL = {models.CHANNEL_END_STAT_10: 35}
PB = Skill("Plasma Blast", 1, attack=True)
CHARGE, RELOAD = 3.544, 0.889
SPEED = 1 / (CHARGE + RELOAD)
ROW = {"castRate": 1 / CHARGE, "reloadTime": RELOAD, "speed": SPEED}


@pytest.fixture(params=[False, True], ids=["0.5", "1.0"])
def rules(request, monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: request.param)
    return request.param


def test_the_reload_is_read_from_the_shot_and_never_as_a_cooldown():
    assert models.charge_reload(ROW, SPEED) == pytest.approx(RELOAD)
    # two shots a clip on average: half a reload a shot
    assert models.charge_reload(ROW, 1 / (CHARGE + RELOAD / 2)) == pytest.approx(RELOAD / 2)
    # an 8 s Cooldown holds the shot, the reload is added after it (CalcOffence)
    assert models.charge_reload({**ROW, "cooldown": 8.0}, 1 / (8.0 + RELOAD)) == pytest.approx(RELOAD)
    assert models.charge_reload({"castRate": 1 / CHARGE}, 1 / CHARGE) == 0.0  # (no reload)
    assert models.charge_reload(None, SPEED) is None and models.charge_reload({}, SPEED) is None


def test_the_switch_gives_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "PLASMA_RELOAD", False)
    assert models.charge_reload(ROW, SPEED) is None


def test_a_shot_is_its_charge_its_end_and_its_reload():
    mods, notes = models.channel_release_model(PB, LEVEL, SPEED, SPEED, cast_rate=1 / CHARGE, reload=RELOAD)
    want = (CHARGE + RELOAD) / (1.35 * CHARGE + RELOAD)
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=1e-3) and mods[0]["hit_cut"] == pytest.approx(want)
    basis = notes[0]["basis"]
    assert "Cooldown" not in basis and "the crossbow's reload, 0.889 s" in basis and "and its reload" in notes[0]["label"]
    # the reload inside the 1.24 s fire animation: the old number, now a row
    assert f"running during the fire animation: x{(CHARGE + RELOAD) / (1.35 * CHARGE):.3f}" in basis


def test_a_broken_charge_costs_its_own_time_alone(rules):
    m = 0.316
    mods, notes = models.plasma_charge_model(PB, LEVEL, SPEED, m, "test", cast_rate=1 / CHARGE, reload=RELOAD)
    open_ = CHARGE * (0.9 if rules else 1.0)
    charging = math.expm1(m * open_) / m + CHARGE - open_
    use = 1.35 * CHARGE + RELOAD
    want = use / (charging + 0.35 * CHARGE + RELOAD)
    assert mods[0]["hit_cut"] == pytest.approx(want) and want == pytest.approx(0.710 if rules else 0.655, abs=2e-3)
    basis = notes[0]["basis"]
    assert "Cooldown" not in basis and "reloads (0.89 s" in basis
    assert ("1.0.0 line 926" in basis) == rules and ("Added Attack Time" in notes[0]["play"]) == rules
    if rules:  # (the row: 0.5's rule)
        broken = math.expm1(m * CHARGE) / m
        assert f"(0.5's rule): x{use / (broken + 0.35 * CHARGE + RELOAD):.3f}" in basis
    # before: the whole 4.43 s again for each broken charge
    old = models.plasma_charge_model(PB, LEVEL, SPEED, m, "test", cast_rate=1 / CHARGE)[0][0]["hit_cut"]
    assert old == pytest.approx(0.238, abs=2e-3)


def test_both_rules_together_give_the_shots_a_second(rules):
    # PoB's shots x the two factors = one shot each (charging + the animation + the reload)
    m = 0.316
    first = models.channel_release_model(PB, LEVEL, SPEED, SPEED, cast_rate=1 / CHARGE, reload=RELOAD)[0][0]["hit_cut"]
    second = models.plasma_charge_model(PB, LEVEL, SPEED, m, "test", cast_rate=1 / CHARGE, reload=RELOAD)[0][0]["hit_cut"]
    open_ = CHARGE * (0.9 if rules else 1.0)
    every = math.expm1(m * open_) / m + CHARGE - open_ + 0.35 * CHARGE + RELOAD
    assert 1 / (SPEED * first * second) == pytest.approx(every) and every == pytest.approx(7.99 if rules else 8.66, abs=0.02)


def test_a_real_cooldown_still_waits(rules):
    # Excise: 8 s, restarted when the channel ends and spent by a broken charge too (R79-1); the reload runs inside it
    m, speed = 0.316, 1 / (8.0 + RELOAD)
    mods, notes = models.channel_release_model(PB, LEVEL, speed, speed, cast_rate=1 / CHARGE, reload=RELOAD)
    assert mods == [] and "capped by its Cooldown" in notes[0]["basis"]
    mods, notes = models.plasma_charge_model(PB, LEVEL, speed, m, "test", cast_rate=1 / CHARGE, reload=RELOAD, cooldown=8.0)
    open_ = CHARGE * (0.9 if rules else 1.0)
    broken = math.expm1(m * open_)
    want = (8.0 + RELOAD) / (broken / m + CHARGE - open_ + broken * 8.0 + 8.0)
    assert mods[0]["hit_cut"] == pytest.approx(want) and "its Cooldown is 8.00 s" in notes[0]["basis"]


def test_no_moves_lose_nothing(rules):
    mods, notes = models.plasma_charge_model(PB, LEVEL, SPEED, 0.0, "none", cast_rate=1 / CHARGE, reload=RELOAD)
    assert mods == [] and notes[0]["value"] == "x1.000"


def test_a_hold_finishes_a_charge_that_is_nine_tenths_full():
    assert models.plasma_window_shots(4.0, 4.2, 6.5, 0.0, 0.0) == 0.0
    assert models.plasma_window_shots(4.0, 4.2, 6.5, 0.0, 0.0, 0.1) == 1.0


def test_the_tanking_row_counts_the_locked_part_as_tanked():
    plain = models.plasma_best_play(CHARGE, 0.35, 0.06, 0.38, 2 / 3)
    assert models.plasma_best_play(CHARGE, 0.35, 0.06, 0.38, 2 / 3, 0.0, 0.0) == plain
    factor, theta, tanked = models.plasma_best_play(CHARGE, 0.35, 0.06, 0.38, 2 / 3, 0.1, RELOAD)
    assert tanked == pytest.approx(1 / 3, abs=1e-6) and 0 < theta < 0.9 * CHARGE and plain[0] < factor < 1
