"""R10 MECHBB4 (MECH-B2), engine-free. (TRAIN171: only the tests of the MECHBB4 fixes this train takes; its other
tests, of MECHBB4 commits not in this train, come with those commits.)"""
import pytest

from builder.search import models


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- TRAIN171's Flammability under 1.0 (probes POE2T14335 / 14336: Rolling Slam + 20-30 added Fire) ----
def test_flammability_stacks_on_pobs_own_hit_chance():
    from builder.search import conditions

    def read(speed, potential):
        return conditions.flammability_ignite_scale({"Speed": speed, "HitChance": 76, "IgniteDuration": 4,
                                                     "IgniteChancePerHit": 0.019798325456152,
                                                     "IgniteStackPotential": potential})[0]
    ten, five = read(0.3924375, 0.00083318139890495), read(0.45943902439024, 0.00097543188164482)
    assert ten > 1.0 and five > 1.0  # (a raise under both: was x0.96 / x1.08, the non-crit chance against PoB's)
    assert ten == pytest.approx(3.385, rel=0.01) and five == pytest.approx(3.791, rel=0.01)
    assert ten < five  # (1.0's Rolling Slam is slower: less stacking)


# ---- A65-121's risk (the manager 06:15): Hexblast's pick counts the curse's effect on the build's other damage ----
def test_a65_121_the_curses_uptime_counts_in_hexblasts_pick(rules10):
    import dataclasses
    curse = models.CurseUse("Vulnerability", 1.0, "x", False, 9.0, hexblast=True, delay=1.5)
    # put back by itself: early 0.35 / 1.5 = 0.233 detonations' worth a second against waiting 1 / 6.0 = 0.167
    assert models.hexblast_play(curse, 0.0)[2]
    # the curse raises other damage by hex_other detonations a second while on; waiting carries it 4.5 s of 6.0:
    # 0.167 + 0.75 x hex_other beats 0.233 above hex_other = 0.089
    assert models.hexblast_play(dataclasses.replace(curse, hex_other=0.08), 0.0)[2]
    cycle, value, early = models.hexblast_play(dataclasses.replace(curse, hex_other=0.1), 0.0)
    assert not early and value == 1.0 and cycle == pytest.approx(6.0)


# ---- A65-152's nit (the manager 06:15): Gas Grenade's 1.0 / 0.5 ratio at the build's gem level ----
@pytest.mark.parametrize("set_label, level, ratio", [
    ("Poison Cloud", 5, 232 / 218), ("Poison Cloud", 20, 779 / 612), ("Explosion", 5, 261 / 218),
    ("Poison Cloud", 12.5, (232 / 218 + 779 / 612) / 2), ("Poison Cloud", 1, 232 / 218), ("Poison Cloud", None, 779 / 612)])
def test_a65_152_gas_grenade_ratio_by_gem_level(rules10, set_label, level, ratio):
    from builder.search.models import Skill
    mods, notes = models.gem_damage_1_0(Skill(name="Gas Grenade", group=3, stat_set=set_label, gem_level=level))
    assert mods[0]["value"] == pytest.approx(100 * (ratio - 1), abs=0.01)
    assert "1.0.0 line 917" in notes[0]["basis"] and "LOW" in notes[0]["basis"]


# ---- TRAIN171's Eye of Winter item (the manager 06:15): 1.0's 20 base shards under the build's ProjectileCount MORE ----
def test_eye_of_winter_shards_cut_the_base_under_pobs_more(rules10):
    from builder.search.models import Skill
    eye = Skill(models.EYE, 1, spell=True, projectile_more=1.5)
    # PoB 45 = 30 base x 1.5 more: 1.0's 20 x 1.5 = 30 (not 45 - 10 = 35)
    assert models.eye_shard_rate(eye, 45.0) == pytest.approx(30.0)
    # 32 x 1.5 = 48 (a "+2" line and 1.5x more): (20 + 2) x 1.5 = 33
    assert models.eye_shard_rate(eye, 48.0) == pytest.approx(33.0)
    assert models.eye_shard_rate(Skill(models.EYE, 1, spell=True), 32.0) == pytest.approx(22.0)  # (no more: a flat 10)
    assert Skill.of({"name": models.EYE, "projectileMore": 1.5}).projectile_more == 1.5
    assert Skill.of({"name": models.EYE}).projectile_more == 1.0


def test_eye_of_winter_05_rules_keep_pobs_count(rules05):
    from builder.search.models import Skill
    assert models.eye_shard_rate(Skill(models.EYE, 1, spell=True, projectile_more=1.5), 45.0) == 45.0
