"""U451: Blazing Glare (Solerai's Radiance) goes off at the hits you deal yourself too, and its Nova Blinds the boss."""
import math
from types import SimpleNamespace

import pytest

from builder.search import boss_hits, bosses, conditions, missing8 as m8
from builder.search.models import QP_TICK_10


def test_each_self_hit_comes_from_the_builds_own_rate():
    build = SimpleNamespace(ignite_self_damage=(150.0, 1.5), cost_damage=(90.0, 2.5), sprint_hurt=(40.0, 0.5), self_damage=20.0,
                            minion_died=(0.3, "x"), attack_self_uses=1.2, step_hits=0.4)
    line = "Take Physical Damage equal to 5% of your maximum Life when you use an Attack"
    rows, swarm = m8.own_hits(build, [line])
    assert [r for r, _ in rows] == pytest.approx([1.5, 2.0, 0.3, 1.2, 0.4]) and swarm == 0.5
    assert [r for r, _ in m8.own_hits(build, [])[0]] == pytest.approx([1.5, 2.0, 0.3, 0.4])  # (without Hiltless's line)
    # nothing that hurts you: nothing counted, and a rate without its damage counts nothing
    assert m8.own_hits(SimpleNamespace(), []) == ([], 0.0)
    assert m8.own_hits(SimpleNamespace(ignite_self_damage=(0.0, 2.0), minion_died=(1.0, "x"), self_damage=0.0), []) == ([], 0.0)


def test_one_nova_a_cooldown_however_many_hits():
    assert m8.glare_rate(m8.glare_phases(1.0), 1.0) == pytest.approx(0.5)
    assert m8.glare_rate(m8.glare_phases(1e6), 1.0) == pytest.approx(1.0, abs=1e-4)
    assert m8.glare_rate(m8.glare_phases(0.0), 1.0) == 0


def test_the_swarms_hits_come_in_bouts():
    # a swarm that hits you once a second over the fight does it in 30% of it: a Nova each 1.3 s there, not one each 2 s all fight
    phases = m8.glare_phases(0.0, 1.0)
    assert [p for p, _ in phases] == pytest.approx([1 - QP_TICK_10, QP_TICK_10])
    assert m8.glare_rate(phases, 1.0) == pytest.approx(QP_TICK_10 / (1 + QP_TICK_10))


def test_the_share_he_is_blinded_matches_a_played_fight():
    import random

    dice, hits, cooldown, lasts = random.Random(4), 0.25, 1.0, 4.0
    now = up = 0.0
    while now < 200_000:
        gap = cooldown + dice.expovariate(hits)
        up += min(gap, lasts)
        now += gap
    assert m8.glare_blinded([(1.0, hits)], cooldown, lasts) == pytest.approx(up / now, abs=0.01)
    assert m8.glare_blinded([(1.0, 1e6)], cooldown, lasts) == pytest.approx(1.0)
    assert m8.glare_blinded([(1.0, 0.0)], cooldown, lasts) == 0
    assert m8.glare_blinded([(1.0, hits)], 6.0, lasts) == pytest.approx(4 / 10)  # (a cooldown longer than the Blind)


class Worn:
    """A build that wears the belt: Path of Building's answers for its Nova."""

    def __init__(self, **kept):
        self.__dict__.update(kept)

    def groups(self):
        return [{"index": 3, "enabled": True, "skills": [{"name": m8.GLARE}]}]

    def call(self, name, **_):
        return {"useRates": {"rates": [{"cooldown": 1.0, "areaRadius": 30}]}, "setRates": {"sets": [{"AverageDamage": 1000.0}]}}[name]


@pytest.fixture
def slow_boss(monkeypatch):
    monkeypatch.setattr(boss_hits, "gain_hits", lambda _stats: (0.25, "0.25 landed hits/s"))
    monkeypatch.setattr(bosses, "hit_radius", lambda _stats: (0.5, ""))


def test_fireflower_beside_the_belt(slow_boss, monkeypatch):
    plain, lit = Worn(), Worn(ignite_self_damage=(200.0, 2.0))
    assert m8.blazing_glare(plain, {}, 2.0)[0] == pytest.approx(1000 / (4 + 1))
    dps, (note,) = m8.blazing_glare(lit, {}, 2.0)
    assert dps == pytest.approx(1000 / (1 / 2.25 + 1))
    assert "With the boss's hits alone: 0.20 Novas a second, 200 DPS" in note["basis"] and "each Ignite of yours" in note["play"]
    assert lit.glare_novas == (((1.0, 2.25),), 1.0)
    # past its reach nothing is hit, so nothing is Blinded; the old reading behind the switch
    assert m8.blazing_glare(lit, {}, 8.0)[0] == 0 and lit.glare_novas is None
    monkeypatch.setattr(m8, "GLARE_OWN", False)
    assert m8.blazing_glare(lit, {}, 2.0)[0] == pytest.approx(200) and m8.glare_blind(lit, 4.0) is None


class Listed:
    glare_novas = (((1.0, 0.25),), 1.0)

    def __init__(self, skills):
        self.skills = skills

    def call(self, name, **_):
        return {"groups": {"mainSocketGroup": 1}, "activeSkills": {"skills": self.skills}}[name]


def conds(skills, **kept):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = Listed(skills), "Spark"
    c.build.__dict__.update(kept)
    return c


def test_the_blinded_state_hears_of_it():
    glare = {"name": m8.GLARE, "group": 3, "levelStats": {conditions.BLIND_HIT_STATS[0]: 100}}
    spark = {"name": "Spark", "group": 1}
    rows = [{"index": 3, "name": m8.GLARE, "hits": 1.0, "how": "Path of Building's cooldown"}]
    want = (1 + (1 - math.exp(-0.25 * 3)) / 0.25) / (1 + 4)
    up, how = conds([spark, glare])._skill_blind({"Speed": 1}, {"Spell"}, [], rows)
    assert up == pytest.approx(want) and m8.GLARE in how  # (at the hits you take, not at Path of Building's one a cooldown)
    longer, _ = conds([spark, glare])._skill_blind({"Speed": 1}, {"Spell"}, ["50% increased Blind Duration"], rows)
    assert longer == pytest.approx((1 + (1 - math.exp(-0.25 * 5)) / 0.25) / 5)
    assert conds([spark, glare], glare_novas=None)._skill_blind({"Speed": 1}, {"Spell"}, [], rows) is None
    # beside another skill that Blinds: as independent
    other = {"name": "Frost Bomb", "group": 2, "levelStats": {conditions.BLIND_HIT_STATS[0]: 100}}
    both, _ = conds([spark, glare, other])._skill_blind(
        {"Speed": 1}, {"Spell"}, [], rows + [{"index": 2, "name": "Frost Bomb", "hits": 0.1, "how": ""}])
    assert both == pytest.approx(1 - (1 - want) * (1 - 0.4))
