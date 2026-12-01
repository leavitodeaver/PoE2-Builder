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
    assert "x0 (the charge never fits)" in notes[0]["basis"]  # (MECHB86: the walk row is the build's, R78-1 (b))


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


# (MECHB86) The player's best play: the boss's telegraphed attacks dodged early in a charge, tanked late in it, keeping
# THE USER's 2 in 3 dodged; forced moves always rolled.
ASH = {"forced": 3.7 / 60, "attacks": 23.0 / 60, "dodge": 2 / 3, "preset": "Arbiter of Ash",
       "presets": [("Arbiter of Ash", 3.7 / 60, 23.0 / 60), ("Xesht, We That Are One", 12.0 / 60, 36.0 / 60)]}


def test_best_play_tanks_one_in_three_late_in_the_charge():
    factor, theta, tanked = models.plasma_best_play(8.14, 0.35, ASH["forced"], ASH["attacks"], 2 / 3)
    assert tanked == pytest.approx(1 / 3, abs=1e-6) and 0 < theta < 8.14
    m = ASH["forced"] + ASH["attacks"] * 2 / 3
    random = 1.35 * 8.14 / (math.expm1(m * 8.14) / m + 0.35 * 8.14)
    assert random < 0.3 < factor < 0.7
    # dodging every attack is the random reading at the full rate; no moves at all lose nothing
    m2 = ASH["forced"] + ASH["attacks"]
    assert models.plasma_best_play(8.14, 0.35, ASH["forced"], ASH["attacks"], 1.0)[0] == pytest.approx(
        1.35 * 8.14 / (math.expm1(m2 * 8.14) / m2 + 0.35 * 8.14))
    assert models.plasma_best_play(8.14, 0.35, 0.0, 0.0, 2 / 3)[0] == pytest.approx(1.0)


def test_the_headline_counts_held_charges_and_an_opening_shot_with_the_plays_as_rows():
    # (MECHB88: R79-2's whole charges per held window and A50-1's gap-gated opener replace MECHB86's "every held second
    # charges" and its ungated opener; tests/test_mechb88.py holds the new cases)
    raw = ASH["forced"] + ASH["attacks"] * 2 / 3
    thin = 0.8  # (the build slows the boss's actions: its Freeze share, stuns, Slows)
    parts = {**ASH, "forced": ASH["forced"] * thin, "attacks": ASH["attacks"] * thin, "raw": raw, "thin": thin,
             "thin_how": "test", "stopped": (0.2, "Frozen 20%"), "stops": [("Freeze", 0.2, 10.0)], "fight": 60.0,
             "walk": 1.11, "gap": (9.0, "test gap")}
    mods, notes = models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, 1 / 8.14, raw, "test",
                                             parts=parts)

    def poisson(m):
        return 1.35 * 8.14 / (math.expm1(m * 8.14) / m + 0.35 * 8.14)
    m = raw * thin
    # a 10 s Freeze holds one whole 8.14 s charge; 0.2 / 10 windows a second
    want = min(1.0, 0.8 * poisson(m / 0.8) + 1.35 * 8.14 * (0.2 / 10 + 1 / 60))
    assert notes[0]["value"] == f"x{want:.3f}" and mods[0]["hit_cut"] == pytest.approx(want)
    basis = notes[0]["basis"]
    chosen = models.plasma_best_play(8.14, 0.35, parts["forced"], parts["attacks"], 2 / 3)[0]
    assert f"x{chosen:.3f}" in basis and "releasing early fires nothing" in basis and "Xesht" in basis
    assert f"x{min(1.0, poisson(m) + 1.35 * 8.14 / 60):.3f}" in basis  # (no held charges row)
    assert f"x{0.8 * poisson(m / 0.8) + 1.35 * 8.14 * 0.2 / 10:.3f}" in basis  # (no opening shot row)
    assert "0% walked" in basis  # (1.11 m/s: under the 2 m escape in ~1 s)
    # the build's own rolls rule the moves (more than the boss's): the random reading at their rate, no chosen row
    plain = {**parts, "stopped": (0.0, ""), "stops": [], "fight": 0.0}
    mods, notes = models.plasma_charge_model(Skill("Plasma Blast", 1, attack=True), LEVEL, 1 / 8.14, raw * 2, "test",
                                             parts=plain)
    assert "your own dodge rolls rule the moves" in notes[0]["basis"] and "tanked" not in notes[0]["basis"]
    assert mods[0]["hit_cut"] == pytest.approx(poisson(raw * 2))


def test_the_walk_speed_reads_the_builds_penalty_reducers():
    speed, how = models.plasma_walk_speed(4.0, ["30% reduced Movement Speed Penalty from using Skills while moving",
                                                "Unrelated line"],
                                          {models.PLASMA_PENALTY_SUPPORTS[0]: -25})
    assert speed == pytest.approx(4.0 * (1 - 0.70 * 0.70 * 0.75)) and "30% reduced" in how
    assert models.plasma_walk_speed(4.0, [], {})[0] == pytest.approx(4.0 * 0.30)


def test_a_cooldown_capped_charge_is_read_from_the_cast_rate():
    # (MECHB86) b5c415b25e: Excise's 8 s Cooldown caps PoB's Speed (1 / 8.14 s); the charge is 1 / CastRate (2.6 s here)
    pb = Skill("Plasma Blast", 1, attack=True)
    mods, notes = models.channel_release_model(pb, LEVEL, 1 / 8.14, 1 / 8.14, cast_rate=1 / 2.6)
    assert mods == [] and notes[0]["value"] == "x1.000"  # (2.6 s x 1.35 = 3.51 s fits inside the 8.14 s use)
    assert "capped by its Cooldown" in notes[0]["basis"]
    moves = 1 / 3.16
    mods, notes = models.plasma_charge_model(pb, LEVEL, 1 / 8.14, moves, "test", cast_rate=1 / 2.6)
    charging = math.expm1(moves * 2.6) / moves
    # (MECHB88, R79-1) the Cooldown is spent at the channel's start and restarts at its end, a broken channel spends it
    # too: each broken try costs its charging time + 8.14 s, the shot 2.6 s + 8.14 s
    want = 8.14 / (charging + math.expm1(moves * 2.6) * 8.14 + 8.14)
    assert mods[0]["hit_cut"] == pytest.approx(want) and 0.3 < want < 0.4
    assert "restarts when it ends" in notes[0]["basis"]
    old = 8.14 / (8.14 + charging - 2.6)  # (MECHB86's reading: the Cooldown from the channel's start)
    assert f"x{old:.3f}" in notes[0]["basis"] and "MECHB86's reading" in notes[0]["basis"]
    # uncapped (no CastRate above Speed): as before, the charge is 1 / Speed
    plain = models.plasma_charge_model(pb, LEVEL, 1 / 2.6, moves, "test", cast_rate=1 / 2.6)[0][0]["hit_cut"]
    assert plain == pytest.approx(1.35 * 2.6 / (charging + 0.35 * 2.6))
