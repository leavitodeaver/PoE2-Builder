"""MECHB85: Plasma Blast's charge broken by the fight's moves (models.plasma_charge_model). Pure."""
import math

import pytest

from builder.search import models
from builder.search.models import Skill

LEVEL = {models.CHANNEL_END_STAT: 35}


def test_a_charge_longer_than_the_move_gap_loses_most_shots():
    # GEM55's carrier: an 8.15 s charge against a move every 3.16 s (Arbiter of Ash, the fewest moves)
    speed, moves = 1 / 8.15, 1 / 3.16
    mods, notes = models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, speed, moves, "test")
    charging = math.expm1(moves * 8.15) / moves
    want = 1.35 * 8.15 / (charging + 0.35 * 8.15)
    assert notes[0]["value"] == f"x{want:.3f}" and want < 0.3
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=1e-3) and mods[0]["hit_cut"] == pytest.approx(want)
    assert "x0 (the charge never fits)" in notes[0]["basis"] and "x1.000" in notes[0]["basis"]


def test_a_short_charge_loses_little_and_no_moves_lose_nothing():
    mods, notes = models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, 1 / 1.0, 1 / 3.16, "test")
    assert 0.8 < float(notes[0]["value"][1:]) < 1.0
    mods, notes = models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, 1.0, 0.0, "none")
    assert mods == [] and notes[0]["value"] == "x1.000"


def test_only_a_self_used_plasma_blast_main_is_cut():
    for skill in (Skill("Plasma Blast", 1, attack=True, triggered=True), Skill("Plasma Blast", 1, attack=True, by_totem=True),
                  Skill("Snipe", 1, attack=True), None):
        assert models.plasma_charge_model(skill, LEVEL, 0.2, 0.3, "test") == ([], [])
    assert models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, 0.2, 0.3, "test",
                                      {models.PLASMA_CHARGE_ENTRY}) == ([], [])


def test_cast_on_block_counts_every_blockable_hit_while_the_shield_is_raised():
    stats = {"EvadeChance": 20.0, "EffectiveBlockChance": 40.0, "enemySkillTime": 2.0}
    plain, how = models.energy_gain("Cast on Block", stats, "Arc")
    raised, how_raised = models.energy_gain("Cast on Block", {**stats, "_raised_share": 1.0}, "Arc")
    assert raised == pytest.approx(plain / (0.8 * 0.4)) and "raised 100%" in how_raised and "raised" not in how
    half, _ = models.energy_gain("Cast on Block", {**stats, "_raised_share": 0.5}, "Arc")
    assert half == pytest.approx((plain + raised) / 2)
    # no Block chance at all: a raised shield still Blocks every Blockable hit
    none, _ = models.energy_gain("Cast on Block", {**stats, "EffectiveBlockChance": 0.0, "_raised_share": 1.0}, "Arc")
    assert none == pytest.approx(raised)
