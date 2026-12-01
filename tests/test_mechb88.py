"""MECHB88: Plasma Blast's Excise Cooldown spent at the channel's start and restarted at its end (R79-1), whole charges
per held window (R79-2) and the opening shot gated by the arrival gap (AUDIT50 A50-1). Pure."""
import math

import pytest

from builder.search import models
from builder.search.models import Skill

LEVEL = {models.CHANNEL_END_STAT: 35}
PB = Skill("Plasma Blast", 1, attack=True)


def test_a_held_window_gives_only_whole_charges():
    # R79-2: a 4 s window gives 1 shot from zero for a 2.85 s charge (a 3.85 s cycle), 2 for a 1.5 s charge (2.03 s)
    assert models.plasma_window_shots(4.0, 2.85, 2.85 * 1.35, 0.0, 0.0) == 1.0
    assert models.plasma_window_shots(4.0, 1.5, 1.5 * 1.35, 0.0, 0.0) == 2.0
    assert models.plasma_window_shots(2.0, 2.85, 2.85 * 1.35, 0.0, 0.0) == 0.0  # (the charge doesn't fit)
    assert models.plasma_window_shots(0.5, 0.4, 0.54, 0.0, 0.0) == 1.0
    # an 8 s Cooldown: one shot a window at most; still waiting at the start (uniform over 8 s) leaves 1.15 s of 8 s
    ready = models.plasma_window_shots(4.0, 2.85, 2.85 + 8.0, 8.0, 0.0)
    waited = models.plasma_window_shots(4.0, 2.85, 2.85 + 8.0, 8.0, 1.0)
    assert ready == 1.0 and waited == pytest.approx((4.0 - 2.85) / 8.0, abs=0.01)
    assert models.plasma_window_shots(4.0, 2.85, 10.85, 8.0, 0.5) == pytest.approx((1 + waited) / 2)


def _parts(**more):
    parts = {"forced": 0.1, "attacks": 0.3, "dodge": 2 / 3, "raw": 0.3, "thin": 1.0, "thin_how": "",
             "stopped": (0.0, ""), "stops": [], "fight": 60.0, "walk": 0.0, "gap": None, "preset": "Test",
             "presets": []}
    return {**parts, **more}


def test_the_excise_cooldown_restarts_at_the_end_and_a_break_spends_it():
    m = 0.1 + 0.3 * 2 / 3
    mods, notes = models.plasma_charge_model(PB, LEVEL, 1 / 8.14, m, "test", parts=_parts(), cast_rate=1 / 2.85)
    broken = math.expm1(m * 2.85)
    want = 8.14 / (broken / m + broken * 8.14 + 8.14)
    assert mods[0]["hit_cut"] == pytest.approx(want)
    basis = notes[0]["basis"]
    refunded = 8.14 / (broken / m + 8.14)
    assert f"a broken channel refunds its Cooldown (R79-1 leans it doesn't, MEDIUM): x{refunded:.3f}" in basis
    # no moves at all: still one shot per charge + Cooldown (2.85 + 8.14 s), not PoB's one per 8.14 s
    mods, notes = models.plasma_charge_model(PB, LEVEL, 1 / 8.14, 0.0, "none", cast_rate=1 / 2.85)
    assert mods[0]["hit_cut"] == pytest.approx(8.14 / (2.85 + 8.14))


def test_held_windows_count_whole_charges_and_the_sum_is_capped():
    m = 0.1 + 0.3 * 2 / 3
    stopped = 0.3
    plain = _parts(stopped=(stopped, "Frozen 30%"), stops=[("Freeze", stopped, 4.0)])
    mods, notes = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test", parts=plain)
    free = m / (1 - stopped)
    cycle = math.expm1(free * 2.85) / free + 0.35 * 2.85
    want = 1.35 * 2.85 * ((1 - stopped) / cycle + stopped / 4.0 * 1)  # (one whole 2.85 s charge in each 4 s window)
    assert mods[0]["hit_cut"] == pytest.approx(want)
    assert "Freeze 30.0% in 4.00 s windows (1 whole shot(s) each" in notes[0]["basis"]
    # Light Stuns' 0.5 s windows hold no charge
    light = _parts(stopped=(stopped, "stunned 30%"), stops=[("Light Stun", stopped, 0.5)])
    mods, _ = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test", parts=light)
    assert mods[0]["hit_cut"] == pytest.approx(1.35 * 2.85 * (1 - stopped) / cycle)
    # a held fight never beats one shot per unbroken cycle
    mods, _ = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test",
                                         parts=_parts(stopped=(0.95, "x"), stops=[("Freeze", 0.95, 4.0)]))
    assert mods[0]["hit_cut"] <= 1.0 + 1e-9


def test_the_opening_shot_needs_the_arrival_gap_to_hold_the_whole_charge():
    m = 0.1 + 0.3 * 2 / 3
    cycle = math.expm1(m * 2.85) / m + 0.35 * 2.85
    short = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test", parts=_parts(gap=(2.0, "the King's 2 s")))
    assert short[0][0]["hit_cut"] == pytest.approx(1.35 * 2.85 / cycle)  # (2 s < 2.85 s: no opener, A50-1)
    held = 1.35 * 2.85 / cycle + 1.35 * 2.85 / 60
    assert "no opening shot: the usable arrival gap (2.00 s" in short[1][0]["basis"]
    assert f"a full charge held longer than the 2.00 s arrival gap for an opening shot (UNVERIFIED" in short[1][0]["basis"]
    assert f"x{held:.3f}" in short[1][0]["basis"]
    long = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test", parts=_parts(gap=(math.inf, "player-paced")))
    assert long[0][0]["hit_cut"] == pytest.approx(held)
    # no gap read (BANK's arrival_gap not on the base): no opener, a row
    none = models.plasma_charge_model(PB, LEVEL, 1 / 2.85, m, "test", parts=_parts())
    assert none[0][0]["hit_cut"] == pytest.approx(1.35 * 2.85 / cycle) and "arrival gap not read" in none[1][0]["basis"]
