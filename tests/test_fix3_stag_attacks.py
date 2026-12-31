"""FIX3, U415 (AUD1, an OVERCOUNT): Vivid Stampede lets out at most the 3 Vivid Wisps you hold at each Attack, and rolls made for it
beyond what those Attacks can release give nothing. Pure: no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models

BLADES = models.Skill("Blade Conduit", 1, attack=True)
STAMPEDE = models.Skill(models.VIVID_STAMPEDE, 3, attack=True)
NODE = ["Gain a Vivid Wisp when Vivid Stampede ends"]


def stags(main, rolls, rate, texts=(), **more):
    return next((n["stags"] for n in models.vivid_stampede_model(main, STAMPEDE, list(texts), rolls, rate, **more)[1] if "stags" in n), 0.0)


def test_a_slow_attack_releases_three_at_most():
    assert stags(BLADES, 1.15, 1 / 6.6) == pytest.approx(3 / 6.6)  # (build 0112: 0.53 counted before)
    assert stags(BLADES, 1.33, 0.1) == pytest.approx(0.30)  # (build 1530, Blade of Night)
    assert stags(BLADES, 0.5, 2.0) == pytest.approx(0.5 * 4.6 / 10)  # (a fast one: every Wisp, as before)
    assert "held to 3 Wisps an Attack" in models.vivid_stampede_model(BLADES, STAMPEDE, [], 1.15, 1 / 6.6)[1][0]["basis"]


def test_the_morrigans_wisp_counts_among_the_three():
    assert stags(BLADES, 5.0, 0.1, NODE) == pytest.approx(0.30)
    free = 1 / (2.0 + 1 / 0.1)
    assert stags(BLADES, 0.1, 0.1, NODE) == pytest.approx(0.046 + free)


def test_your_other_attacks_release_them_too():
    side = (("Lightning Spear", 0.2),)
    assert stags(BLADES, 1.33, 0.1, others=side) == pytest.approx(1.33 * 0.46)
    assert stags(models.Skill("Spark", 1, spell=True), 1.33, 3.0, others=side) == pytest.approx(0.6)
    assert stags(models.Skill("Spark", 1, spell=True), 1.33, 3.0) == 0.0


def test_the_rolls_worth_making():
    assert models.stampede_rolls(1 / 6.6, False) * 0.46 == pytest.approx(3 / 6.6)
    assert models.stampede_rolls(0.1, True) * 0.46 == pytest.approx(0.3 - 1 / 12)
    assert models.stampede_rolls(0.0, True) == 0.0


def pace_of(attacks, chosen=None, texts=()):
    build = SimpleNamespace(objective=SimpleNamespace(**{assumptions.ROLL_PACE: chosen}), groups=lambda: [])
    assumptions.note_stampede_pace(build, STAMPEDE, list(texts), attacks)
    return build


def test_no_roll_is_made_for_a_wisp_that_is_lost():
    slow = pace_of(1 / 6.6, chosen=0.75)
    assert assumptions.roll_pace(slow) == pytest.approx(6.6 * 0.46 / 3)  # (1.012 s, not 0.75)
    assert assumptions.roll_paces(slow) == [1.5, 1.012]
    assert assumptions.roll_pace(pace_of(1 / 20)) == pytest.approx(20 * 0.46 / 3)  # (slower than the 2 s default)
    assert assumptions.roll_paces(pace_of(1 / 20)) == []
    assert assumptions.roll_pace(pace_of(2.0, chosen=0.75)) == 0.75
    assert assumptions.roll_pace(pace_of(1 / 20, chosen=assumptions.ROLL_PACE_NONE)) == math.inf


def test_rolls_that_feed_another_line_keep_their_pace():
    line = "50% increased Evasion Rating if you've Dodge Rolled Recently"
    assert assumptions.roll_pace(pace_of(1 / 20, texts=[line])) == models.DODGE_EVERY


def test_the_switch(monkeypatch):
    monkeypatch.setattr(models, "STAG_ATTACKS", False)
    assert stags(BLADES, 1.15, 1 / 6.6) == pytest.approx(1.15 * 0.46)
    assert stags(models.Skill("Spark", 1, spell=True), 1.33, 3.0, others=(("Lightning Spear", 0.2),)) == 0.0
    assert assumptions.roll_pace(pace_of(1 / 20)) == models.DODGE_EVERY
