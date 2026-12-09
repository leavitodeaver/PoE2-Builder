"""GEM72 (5 Dec 2026): pure tests (no PoB engine)."""
import math

import pytest

from builder.search import conditions, models
from builder.search.models import Skill


def _share(sd, r, d):
    return math.erf(math.degrees(math.asin(r / d)) / (sd * math.sqrt(2)))


def test_shotgun_fragments_count_at_the_builds_own_distance():
    """R95-21 (RESEARCH96): the fragments that land are counted at PoB's enemyDistance (the build's one distance), not a
    fixed 2 m: at the 5 m ranged stand only a third of Fragmentation Rounds' 10 reach a 0.4 m boss."""
    frag = Skill("Fragmentation Rounds", group=1, attack=True)
    radius = models.bosses.hit_radius({})[0]
    at5 = {"ProjectileCount": 10, "_config": {"enemyDistance": 50}}
    hits, why = models._shotgun_count(frag, at5, frag)
    assert hits == pytest.approx(10 * _share(8.0, radius, 5.0))
    assert hits < 6 and "from 5 m" in why and "enemyDistance" in why
    # rows: point-blank and close range named
    assert "from 1 m (point-blank" in why and "from 2 m (close range)" in why
    at2 = {"ProjectileCount": 10, "_config": {"enemyDistance": 20}}
    assert models._shotgun_count(frag, at2, frag)[0] == pytest.approx(10 * _share(8.0, radius, 2.0))
    # the search's choice when no config, else the main skill's natural stand (close range for a shotgun main)
    chosen = {"ProjectileCount": 10, "_distance_choice": (6.5, "just beyond a 'further than 6m' line")}
    assert models._shotgun_count(frag, chosen, frag)[0] == pytest.approx(10 * _share(8.0, radius, 6.5))
    plain = {"ProjectileCount": 10}
    assert models._shotgun_count(frag, plain, frag)[0] == pytest.approx(
        10 * _share(8.0, radius, conditions.natural_distance(set(), "Fragmentation Rounds")))


def test_shotgun_shares_read_the_config_distance_through_gem_stat_model():
    assert {"shotgun_fragments", "shotgun_fragment_count"} <= models.CONFIG_SHARES
    shards = Skill("Galvanic Shards", group=1, attack=True)
    far = {"ProjectileCount": 8, "_config": {"enemyDistance": 50}}
    near = {"ProjectileCount": 8, "_config": {"enemyDistance": 20}}
    assert models.shotgun_fragments_share(shards, far, shards)[0] < models.shotgun_fragments_share(shards, near, shards)[0]
    assert "from 5 m" in models.shotgun_fragment_count_share(shards, far, shards)[1]


def test_ancestral_warrior_totem_uses_its_socketed_attack_every_150_percent_of_its_time():
    """R95-19 (RESEARCH96, HIGH): one warrior (one use) per 1.5 x the attack time a totem: Speed MORE x1/1.5 on the
    totem group's Attack, that group only; nothing without the totem; off when the entry is forbidden."""
    totem = Skill(models.ANCESTRAL_WARRIOR_TOTEM, group=3, attack=True, melee=True)
    slam = Skill("Boneshatter", group=3, attack=True, melee=True)
    mine = Skill("Boneshatter", group=1, attack=True, melee=True)
    mods, notes = models.ancestral_warrior_idle_model([totem, slam, mine])
    assert len(mods) == 1 and mods[0]["group"] == 3 and mods[0]["name"] == "Speed" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(100 * (1 / 1.5 - 1), abs=0.01)
    assert "150%" in notes[0]["label"] and notes[0]["value"] == "x0.667"
    assert models.ancestral_warrior_idle_model([mine]) == ([], [])
    assert models.ancestral_warrior_idle_model([totem, slam], {models.AWT_ENTRY}) == ([], [])
    # the totem's own stats win where the bridge gives them
    import dataclasses
    odd = dataclasses.replace(totem, level_stats={models.AWT_IDLE_STAT: 100})
    assert models.ancestral_warrior_idle_model([odd, slam])[0][0]["value"] == pytest.approx(-50, abs=0.01)
    # wired into gem_stat_model's chain
    got = models.gem_stat_model([totem, slam], stats={}, main=slam)[0]
    assert [m for m in got if m.get("tag") == models.AWT_ENTRY] == mods


def test_molten_fissure_branches_count_per_fissure_upheavals_extras_included(monkeypatch):
    """R95-18 (RESEARCH95, MEDIUM): EACH Fissure branches, Upheaval's extras too: Upheaval I (2 Fissures a use) with 2
    branches each = 6 lines a use, all under a melee boss while the Limit doesn't bind (R94-3's headline: a Fissure and
    its branches one Limit entry)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHBB5: 0.5 pinned; 1.0 lines 871 / 872 in test_r10_mechbb5)
    hit = 1000.0
    one = models.molten_aftershock_model([("Volcanic Fissure", 0.1, 1.0, 8.0, 8.0, hit, 1.0)], [("Earthquake", 1.0)],
                                         branches={"Volcanic Fissure": (2.0, 1.0)})[0][0]["value"]
    two = models.molten_aftershock_model([("Volcanic Fissure", 0.1, 2.0, 8.0, 8.0, hit, 1.0)], [("Earthquake", 1.0)],
                                         branches={"Volcanic Fissure": (2.0, 1.0)})[0][0]["value"]
    # 0.1 uses/s x 8 s = 0.8 casts lying: x 1 Fissure x 3 lines = 2.4; x 2 Fissures x 3 = 4.8: twice, every Fissure branching
    assert two == pytest.approx(2 * one)
    bare = models.molten_aftershock_model([("Volcanic Fissure", 0.1, 1.0, 8.0, 8.0, hit, 1.0)], [("Earthquake", 1.0)])[0][0]["value"]
    assert one == pytest.approx(3 * bare)  # (1 Fissure + its 2 branches under the boss)
