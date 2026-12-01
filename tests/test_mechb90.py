"""MECHB90: the minions' heals between the boss's hits (AUDIT51 A51-1) and one minion's Life walked hit by hit. Pure."""
import random

import pytest

from builder.search import bosses, models
from builder.search.models import Skill

ASH = "Arbiter of Ash"
SOFT = {"FireResist": 0, "ColdResist": 0, "LightningResist": 0, "ChaosResist": 0}
MELEE = {"melee": True, "range": 10}


def _simulate(life, shield, hits, heal, uses=400_000):
    rng, left, shell, deaths = random.Random(7), life, shield, 0
    for _ in range(uses):
        left = min(life, left + heal)
        x = rng.random()
        for p, d in hits:
            if x < p:
                took = min(shell, d)
                shell, left = shell - took, left - (d - took)
                break
            x -= p
        if left <= 1e-9:
            left, shell, deaths = life, shield, deaths + 1
    return deaths / uses


@pytest.mark.parametrize("life, shield, hits, heal", [
    (1.0, 0.0, ((0.3, 0.38), (0.1, 1.0)), 0.0),
    (1.0, 0.0, ((0.5, 0.38), (0.02, 1.0)), 0.12),
    (0.7, 0.3, ((0.4, 0.31), (0.2, 0.55)), 0.2),
    (1.0, 0.0, ((0.3, 0.62), (0.3, 0.2)), 0.1),
])
def test_the_life_walk_matches_a_simulation(life, shield, hits, heal):
    assert models.life_walk_deaths(life, shield, hits, heal) == pytest.approx(_simulate(life, shield, hits, heal), rel=0.08)


def test_the_life_walk_edges():
    assert models.life_walk_deaths(1.0, 0.0, ((0.25, 1.0),), 5.0) == pytest.approx(0.25)  # (a one-hit kill: heals don't help)
    assert models.life_walk_deaths(1.0, 0.0, ((1.0, 0.3),), 0.3) == 0.0  # (always healed back)
    assert models.life_walk_deaths(1.0, 0.0, (), 0.0) == 0.0
    # whole hits: a 0.6 hit kills on the second, not on 1 / 0.6
    assert models.life_walk_deaths(1.0, 0.0, ((1.0, 0.6),), 0.0) == pytest.approx(0.5, rel=0.02)


def test_the_clerics_heal_reads_the_level_and_the_casts():
    assert models.cleric_heal(1) == pytest.approx(776 / 60)  # (poe2db's 12.93)
    assert models.cleric_heal(79) == pytest.approx(136534 / 60) == models.cleric_heal(90)
    assert models.cleric_heal(2) == pytest.approx((776 + 1410) / 2 / 60)
    assert models.cleric_heal_share(1, 8, True) == pytest.approx((1 - 1.2 / 5) * 4 / 8)
    assert models.cleric_heal_share(2, 4, False, 0.25) == pytest.approx(0.5)
    assert models.cleric_heal_share(9, 2, False) == 1.0 and models.cleric_heal_share(0, 5, False) == 0.0
    sniper = Skill("Skeletal Sniper Minion", group=1, summon={"limit": 6, "persistent": True, "skeleton": True})
    cleric = Skill("Skeletal Cleric Minion", group=2, summon={"limit": 2, "persistent": True, "skeleton": True})
    rows = {cleric.name: {"minionLevel": 79.0}}
    heals = models.minion_heal_rates([sniper, cleric], rows, [])
    assert heals[sniper.name][0] == pytest.approx(min(1.0, 2 * 0.76 * 4 / 7) * 136534 / 60)
    assert heals[cleric.name][0] == pytest.approx(0.76 * 4 / 7 * 136534 / 60)  # (the other Cleric's only)
    alone = models.minion_heal_rates([cleric], rows, [])
    assert alone[cleric.name][0] > 0  # (two Clerics heal each other)
    one = Skill(cleric.name, group=2, summon={"limit": 1, "persistent": True, "skeleton": True})
    assert models.minion_heal_rates([one], rows, []) == {}
    assert models.minion_heal_rates([sniper], rows, []) == {}


def test_flask_lines_heal_the_minions_they_name():
    sniper = Skill("Skeletal Sniper Minion", group=1, summon={"limit": 6, "persistent": True})
    pet = Skill("Companion: Crag Leaper", group=2, summon={"limit": 1, "persistent": True})
    heals = models.minion_heal_rates([sniper, pet], {}, ["Grants 78% of Life Recovery to Minions"], (500.0, "x"))
    assert heals[sniper.name][0] == pytest.approx(390) == heals[pet.name][0]
    heals = models.minion_heal_rates([sniper, pet], {}, ["Life Recovery from your Flasks also applies to your Companions"],
                                     (500.0, "x"))
    assert heals == {pet.name: (500.0, "100% of your Life flask's 500/s (x)")}
    boon = Skill(models.ALCHEMISTS_BOON, group=3, level_stats={models.FLASK_TO_ALLIES_STAT: 34})
    assert models.minion_heal_rates([sniper, boon], {}, [], (500.0, "x"))[sniper.name][0] == pytest.approx(170)


def test_heals_cut_the_chip_deaths_not_the_one_hit_kills():
    plain = models.minion_boss_kills(SOFT, 6000, 0.0, MELEE, "x", ASH, player=1.0)
    healed = models.minion_boss_kills(SOFT, 6000, 2000.0, MELEE, "x", ASH, player=1.0)
    assert 0 <= healed[0] < plain[0] and "2,000 Life/s regained" in healed[1]
    one = models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, player=1.0)[0]
    assert models.minion_boss_kills(SOFT, 1.0, 1e6, MELEE, "x", ASH, player=1.0)[0] == pytest.approx(one)
    assert one <= 1 / bosses.USE_EVERY[ASH]
    stats = {models.MINION_BOSS_KILLS_STAT: {"Skeletal Sniper Minion": (0.05, "x", {0.0: 0.0, models.MINION_NO_HEAL: 0.2})}}
    sniper = Skill("Skeletal Sniper Minion", group=1, summon={"limit": 6, "persistent": True})
    _, notes = models.minion_alive_model([sniper, Skill("Spark", group=2)], Skill("Spark", group=2), stats)
    assert "without the heals" in notes[0]["basis"]
