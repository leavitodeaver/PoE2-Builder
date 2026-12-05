"""COVP3: the coverage lane's gem-stat models and ledger entries (engine-free)."""

import math

from builder.search import models
from builder.search.models import Skill


def test_caltrops_limit_reads_the_quality_line_on_top_of_twenty():
    assert models.caltrops_allowed({}) == 20.0
    assert models.caltrops_allowed({"maximum_caltrops_allowed": 5}) == 25.0
    # 3 projectiles, a roll every 1 s: 9 a second asked, held to the Limit / 8 s
    low = models.trail_of_caltrops_model(100.0, 3, 0.0, every=1.0)[0]
    high = models.trail_of_caltrops_model(100.0, 3, 0.0, every=1.0, allowed=25.0)[0]
    assert math.isclose(low, 100 * 20 / 8) and math.isclose(high, 100 * 25 / 8)
    # a slow roller isn't capped: the Limit changes nothing
    assert models.trail_of_caltrops_model(100.0, 1, 0.0, every=4.0, allowed=25.0)[0] == \
        models.trail_of_caltrops_model(100.0, 1, 0.0, every=4.0)[0]


def _volcano(limit):
    main = Skill("Volcano", spell=True)
    sets = [{"label": "Eruption", "AverageDamage": 100.0, "Speed": 1.25},
            {"label": "Projectiles", "AverageDamage": 20.0, "ProjectileCount": 5, "AreaOfEffectRadius": 6, "Speed": 2}]
    return models.volcano_channel_model(main, "Eruption", sets, cast_rate=1.25, lifetime=8.0, boss_radius=0.5,
                                        limit=limit)


def test_volcano_limit_lets_each_volcano_spray_longer():
    one, two = _volcano(1.0), _volcano(2.0)
    spray = lambda r: sum(m["value"] for m in r[0] if m["name"] == "DPS" and m["value"] > 0)
    assert spray(two) > spray(one) > 0
    assert math.isclose(spray(two), 2 * spray(one), rel_tol=1e-3)  # 4 s -> 8 s of sprays (its whole duration)
    assert "Limit 2" in two[1][0]["basis"] and "Limit 1" in one[1][0]["basis"]
    assert spray(_volcano(5.0)) == spray(two)  # held to its 8 s duration


def test_frost_bomb_detonations_held_to_limit_per_fuse():
    bomb = Skill("Frost Bomb", spell=True)
    mods, notes = models.fuse_limit_model(bomb, 0.25, 6.8, 1.0)  # Long Fuse II: one cast every 4 s, a 6.8 s fuse
    factor = (1 / 6.8) / 0.25
    assert math.isclose(mods[0]["value"], 100 * (factor - 1), abs_tol=1e-2) and math.isclose(mods[0]["hit_cut"], factor)
    assert notes[0]["entry"] == models.FROST_BOMB_LIMIT_ENTRY
    assert models.fuse_limit_model(bomb, 1 / 6, 4.0, 1.0) == ([], [])  # its 6 s cooldown vs a 4 s fuse: free
    assert models.fuse_limit_model(bomb, 0.25, 6.8, 2.0) == ([], [])  # Limit 2 lifts it
    assert models.fuse_limit_model(Skill("Spark", spell=True), 5.0, 4.0, 1.0) == ([], [])
    assert models.fuse_limit_model(bomb, 0.25, 6.8, 1.0, {models.FROST_BOMB_LIMIT_ENTRY}) == ([], [])


def test_covp3_records():
    from builder.ledger import coverage, entries

    ids = {e.id for e in entries()}
    assert {"model-covp3-caltrops-limit", "model-covp3-volcano-limit", "model-covp3-frost-bomb-limit",
            "gem-covp3-conductive-runes-limit"} <= ids
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "maximum_caltrops_allowed", "Caltrops")
    assert coverage.stat_covered(covered, "rune_hazard_base_number_of_runes_allowed", "Conductive Runes")
