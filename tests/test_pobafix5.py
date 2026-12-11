"""POBAFIX5 (10 Dec 2026): the PoB-readings audit's remaining rows and ENGINE2 / ENGINE2B's finds (pure tests)."""
import pytest


def test_penalty_lines_scale_volt_and_momentum_walk():
    """POBA4 rank 221 (UNDER) / ENGINE2B's 1.0 "increased" line (OVER): the build's Movement Speed Penalty lines scale
    the skill's in-action penalty, PoB's (1 + increased) x more; a bonus and no line leave it alone."""
    from builder.search import models

    reduced = "30% reduced Movement Speed Penalty from using Skills while moving"
    increased = "20% increased Movement Speed Penalty from using Skills while moving"
    less = "10% less Movement Speed Penalty from using Skills while moving"
    assert models.penalised_action_move(-70.0, [reduced])[0] == pytest.approx(-49.0)
    assert models.penalised_action_move(-70.0, [increased])[0] == pytest.approx(-84.0)
    assert models.penalised_action_move(-70.0, [reduced, less])[0] == pytest.approx(-70 * 0.7 * 0.9)
    assert models.penalised_action_move(-70.0, ["(10-15)% increased Movement Speed Penalty from using Skills "
                                                "while moving"])[0] == pytest.approx(-70.0)  # (a range isn't rolled)
    assert models.penalised_action_move(-70.0, ["60% increased Movement Speed Penalty from using Skills while "
                                                "moving", "100% increased Movement Speed Penalty from using Skills "
                                                "while moving"])[0] == pytest.approx(-100.0)  # (capped: standing)
    assert models.penalised_action_move(-70.0, []) == (-70.0, None)
    assert models.penalised_action_move(10.0, [reduced]) == (10.0, None)
    got, note = models.penalised_action_move(-70.0, [reduced],
                                             {"support_mobility_movement_speed_penalty_+%_final_while_performing_action": -25})
    assert got == pytest.approx(-70 * 0.7 * 0.75) and note["entry"] == models.ACTION_PENALTY_ENTRY
    # Plasma Blast's walk reads the same scale as before
    assert models.plasma_walk_speed(4.0, [reduced], {})[0] == pytest.approx(4.0 * (1 - 0.7 * 0.7))


def test_penalty_lines_reach_momentum_walk():
    """Momentum's 2 m in a use: a use of 2 / (BASE_RUN x 0.4) s walks 1.5 m at -70% (x0.30: off) and 2.55 m at -49%
    (30% reduced penalty, x0.51: on)."""
    from builder.search import models
    from builder.search.models import Skill
    from builder.search.usage import BASE_RUN

    bolt = Skill("Frostbolt", 1, attack=False)
    moving = {"UsableWhileMoving", "Projectile", "Spell"}
    stats = {"Speed": BASE_RUN * 0.4 / 2, "MovementSpeedMod": 1.0}
    off, _ = models.momentum_model(bolt, moving, ["Momentum"], stats, -70.0)
    move, _ = models.penalised_action_move(-70.0, ["30% reduced Movement Speed Penalty from using Skills while moving"])
    on, _ = models.momentum_model(bolt, moving, ["Momentum"], stats, move)
    assert off == [] and on[0]["value"] == pytest.approx(40.0)
    # the 1.0 "increased" line (PoB parses none of it): a use walking 2.2 m at -70% walks 1.17 m at -84%: off
    stats = {"Speed": BASE_RUN * 0.3 / 2.2, "MovementSpeedMod": 1.0}
    assert models.momentum_model(bolt, moving, ["Momentum"], stats, -70.0)[0][0]["value"] == pytest.approx(40.0)
    move, _ = models.penalised_action_move(-70.0, ["20% increased Movement Speed Penalty from using Skills while moving"])
    assert move == pytest.approx(-84.0) and models.momentum_model(bolt, moving, ["Momentum"], stats, move)[0] == []


def test_penalty_ledger_entry_takes_the_lines_before_no_effect():
    from builder.ledger import translate

    for line in ("20% increased Movement Speed Penalty from using Skills while moving",
                 "(10-15)% increased Movement Speed Penalty from using Skills while moving",
                 "15% reduced Movement Speed Penalty from using Skills while moving"):
        assert translate(line)[0].id == "model-pobafix5-action-move-penalty-lines", line
    # a conditional wording stays where it was
    assert translate("5% reduced Movement Speed Penalty from using Fire Skills while moving")[0].id == "no-effect-movement-speed"


def test_light_radius_area_below_50():
    """ENGINE2: PoB reads "Light Radius also apply to Area of Effect at N%" only at 50; at 38% (the search's middle roll)
    N% of the Light Radius increase becomes increased Area of Effect; at 50 PoB's reading stands."""
    from builder.ledger import translate
    from builder.search import pobafix4

    line = "Increases and Reductions to Light Radius also apply to Area of Effect at 38% of their value"
    mods, notes = pobafix4.light_area_lines([line], 1.30)
    assert mods[0]["name"] == "AreaOfEffect" and mods[0]["value"] == pytest.approx(11.4)
    assert notes[0]["entry"] == pobafix4.LIGHT_AREA_ENTRY
    assert pobafix4.light_area_lines([line.replace("38%", "50%")], 1.30) == ([], [])
    assert pobafix4.light_area_lines([line], 1.0) == ([], [])
    assert pobafix4.light_area_lines([line], 0.8)[0][0]["value"] == pytest.approx(-7.6)  # (reductions apply too)
    assert translate(line)[0].id == pobafix4.LIGHT_AREA_ENTRY


def test_mhacha_stale_two_feathers_read_as_the_games_three():
    """ENGINE2 F3: PoB's 0.5 tree prints The Mhacha's Gift's stat 2 without add_one ("up to 2"); the game (and GGG's
    0.5.5h / 1.0 trees) say 3. Both readers take 3; a 3 is read as written."""
    from builder.search import models

    assert models.mhacha_feathers(2) == 3.0 and models.mhacha_feathers(3) == 3.0 and models.mhacha_feathers(1) == 1.0
    lines = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3",
             "Dodging can expend up to 2 Owl Feathers, granting Primal Bounty 100% more"]
    assert models.primal_empowerment(lines, 0.0)[0] == 3.0


def test_chill_hit_damage_taken_only_at_the_hits_share():
    """POBA4 rank 543: PoB adds CurrentChill as damage taken whenever the boss is Chilled; the line needs your Hits'
    Chill. Box 80%, hits 20%: 30 x (1 - 0.2 / 0.8) = 22.5 taken back while Chilled (30 x 20% weighed)."""
    from builder.search import pobafix4

    line = "Enemies Chilled by your Hits increase damage taken by Chill Magnitude"
    mods, notes = pobafix4.chill_hit_lines([line], 30.0, (0.8, 0.2))
    assert mods[0]["name"] == "DamageTaken" and mods[0]["value"] == pytest.approx(-22.5)
    assert mods[0]["enemy"] and mods[0]["enemyCondition"] == "Chilled"
    assert notes[0]["entry"] == pobafix4.CHILL_HIT_ENTRY
    assert pobafix4.chill_hit_lines([line], 30.0, (0.5, 0.5))[0] == []  # (every Chill from your hits: PoB's)
    assert pobafix4.chill_hit_lines([line], 30.0, None) == ([], [])
    assert pobafix4.chill_hit_lines(["Enemies Chilled by your Hits have damage taken increased by Chill Effect"], 30.0,
                                    (1.0, 0.0))[0][0]["value"] == pytest.approx(-30.0)
    assert pobafix4.chill_hit_lines(["30% increased Cold Damage"], 30.0, (1.0, 0.0)) == ([], [])


def test_projectile_block_at_the_boss_projectile_attack_share():
    """POBA4 rank 93: EffectiveProjectileBlockChance counts on the boss's projectile attacks (Olroth 19%); the worst
    case (no table row) takes the lowest share (0); without the field, EffectiveBlockChance as before."""
    from builder.search import boss_hits, pobafix4

    stats = {"EvadeChance": 10, "EffectiveBlockChance": 30, "EffectiveProjectileBlockChance": 50,
             "_boss": "Olroth, Origin of the Fall"}
    share = pobafix4.ATTACK_SHARE["Olroth, Origin of the Fall"][1]
    assert boss_hits.evade_block(stats) == (pytest.approx(0.1), pytest.approx(0.3 + share * 0.2))
    assert boss_hits.evade_block({**stats, "_boss": "Nobody"})[1] == pytest.approx(0.3)
    assert boss_hits.evade_block({k: v for k, v in stats.items() if k != "EffectiveProjectileBlockChance"})[1] == \
        pytest.approx(0.3)
    assert boss_hits.evade_block({**stats, "EffectiveProjectileBlockChance": 30})[1] == pytest.approx(0.3)
